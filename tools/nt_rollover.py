r"""Quarterly futures ROLL for the NinjaTrader paper strategies -- unattended.

WHY THIS EXISTS (2026-09-15). NinjaTrader asked the owner "rolling over futures will update
the expiry instrument list and windows using the open workspaces". Clicking Yes moved the
charts it had open, and with them EdgeLogNOISE (restarted live on MNQ 12-26 at 06:18), but
EdgeLogENGUQ1m stayed on NQ 09-26 -- a contract that expires that Friday, with most of the
volume already gone to December. Nothing on this box noticed. Owner: "roll the strategies
after close. make that automatic so it dont happen again".

WHAT A ROLL IS HERE. A strategy's contract lives in three places, and all three have to
move together (the map is from tools/nt_reconfig.py, learned the hard way on 2026-08-16):
  * the WORKSPACE chart series each strategy is hosted on (<Instrument>/<Label>) -- at boot
    the chart recreates the strategy on the chart's instrument, so this is the real lever;
  * Strategies.Userdata in NinjaTrader.sqlite (<InstrumentOrInstrumentList>) -- the master
    record NinjaTrader deserializes;
  * Strategy2Instrument -- the contract of a strategy added in the STRATEGIES TAB. Such a row has no chart
    and no <InstrumentOrInstrumentList> in its Userdata: this table is the only place. Until 2026-12-24
    the tool never looked here, so on 2026-12-10 it said "ROLLED OFFLINE to 03-27" while NOISE and
    ENGU-Q stayed on December (they started on it the next morning and were added again by hand).
    A row makes a roll due only in the workspace NinjaTrader opens; a roll then moves the rows of every
    workspace and reads all of them back.
Every other chart in the workspace on an old contract moves too, the same thing
NinjaTrader's own roll dialog does.

WHEN IT ACTS -- all of these, or it changes nothing:
  1. a roll is DUE: something references a quarterly NQ/MNQ/ES/MES contract older than the
     front month, where the front month flips 8 days before the 3rd-Friday expiry (the CME
     equity roll date, and the same rule the OHLC capture add-on already uses);
  2. the market is SHUT: inside the 17:00-18:00 ET daily halt (Mon-Thu), or from Friday's
     17:00 ET close to Sunday 17:30 ET -- ENGU-Q trades the 24h tape, so "after the 16:00
     cash close" is not flat time for it;
  3. nothing is OPEN: no position and no working order on any of those roots, in any account.
     A roll that finds a position DEFERS and pages; it never closes anything.

NIGHT MODE (2026-10-07). NinjaTrader is closed from the end-of-day close (tools/nt_night.py) to the
morning start, which covers the weekday halt window. When the night-mode record shows a CLEAN close
on a FLAT account and NinjaTrader has not run since (night_flat_offline), the roll edits the closed
workspace and database right away and does not relaunch: the morning start loads the new contract,
and the 09:25 New York readiness check confirms the strategies run. A night closed with a position
open defers exactly like an open position does.

HOW. Pause the recover watchdog (C:\EdgeLog\nt_recover.PAUSE) so it cannot relaunch
NinjaTrader mid-edit -> ask NinjaTrader for a CLEAN exit through the bridge (that saves the
workspace, so a roll made by hand in the UI earlier is kept) -> back up the workspace and the
database -> edit -> un-pause -> run nt_recover.ps1 (log in, connect, enable the roster) ->
verify every running strategy is Realtime on the new contract -> page the result.

Run:  python tools/nt_rollover.py                # report only: what is due, would it act
      python tools/nt_rollover.py --apply        # act (the scheduled task runs this)
      python tools/nt_rollover.py --apply --ignore-window   # owner-directed, market shut
"""
import argparse
import datetime as dt
import glob
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from zoneinfo import ZoneInfo

# Make api/ importable when this script is run as `python tools/nt_rollover.py` from the
# repo root (same pattern as tools/nt_cloud_watchdog.py reaching api.nt_heartbeat).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api import ntfy_push  # noqa: E402  (see sys.path insert above)

ET = ZoneInfo("America/New_York")
ROOTS = ("NQ", "MNQ", "ES", "MES")
QUARTERS = (3, 6, 9, 12)
NT_HOME = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8")
WORKSPACES = os.path.join(NT_HOME, "workspaces")
NT_DB = os.path.join(NT_HOME, "db", "NinjaTrader.sqlite")
BRIDGE = "http://127.0.0.1:8391"
EDGELOG = r"C:\EdgeLog"
PAUSE_FILE = os.path.join(EDGELOG, "nt_recover.PAUSE")
RECOVER = os.path.join(EDGELOG, "nt_recover.ps1")
LOG_PATH = os.path.join(EDGELOG, "nt_rollover.log")
BACKUP_ROOT = os.path.join(EDGELOG, "_ntbackup")
TICKS_EPOCH = dt.datetime(1, 1, 1)
CONTRACT_RE = re.compile(r"\b(" + "|".join(ROOTS) + r") (\d{2})-(\d{2})\b")


# ── contract calendar ──────────────────────────────────────────────────────────────
def third_friday(year, month):
    d = dt.date(year, month, 15)                     # the 15th..21st holds the 3rd Friday
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def roll_date(year, month):
    """First day the NEXT quarterly contract is the front month."""
    return third_friday(year, month) - dt.timedelta(days=8)


def front_month(today):
    """(year, month) of the contract to trade on `today` (a date, New York)."""
    y = today.year
    for _ in range(3):
        for m in QUARTERS:
            if today < roll_date(y, m):
                return (y, m)
        y += 1
    raise AssertionError("unreachable")


def label(root, ym):
    return f"{root} {ym[1]:02d}-{ym[0] % 100:02d}"


def parse_contract(text):
    """'NQ 09-26' -> ('NQ', (2026, 9)); None for anything that is not a quarterly contract."""
    m = CONTRACT_RE.search(text or "")
    if not m or int(m.group(2)) not in QUARTERS:
        return None
    return m.group(1), (2000 + int(m.group(3)), int(m.group(2)))


def stale_contracts(text, target):
    """Every distinct old quarterly contract in `text` that should become `target`.
    Never rolls BACKWARD: a contract already at or beyond the front month is left alone."""
    out = set()
    for m in CONTRACT_RE.finditer(text or ""):
        c = parse_contract(m.group(0))
        if c and c[1] < target:
            out.add(m.group(0))
    return sorted(out)


# ── when it is safe ────────────────────────────────────────────────────────────────
def market_shut(now_et):
    """Inside the CME equity-index halt, or the weekend. Minutes are kept clear of both
    edges: the watchdog needs time to bring strategies back before the 18:00 reopen."""
    wd, t = now_et.weekday(), now_et.time()
    halt = dt.time(17, 1) <= t <= dt.time(17, 40)
    if wd <= 3:                                        # Mon-Thu: the daily halt only
        return halt
    if wd == 4:                                        # Friday: from the weekly close
        return t >= dt.time(17, 1)
    if wd == 5:
        return True
    return t <= dt.time(17, 30)                        # Sunday, before the 18:00 open


# ── plumbing ───────────────────────────────────────────────────────────────────────
def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def page(title, msg):
    # api/ntfy_push.py owns the topic/token/server plumbing (WEBULL_GO_LIVE.md 1.10).
    ntfy_push.push(msg, title=title, priority="high", timeout=8, log=log)


def bridge(path, post=False, timeout=8):
    req = urllib.request.Request(BRIDGE + path, data=b"" if post else None,
                                 method="POST" if post else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def bridge_up():
    try:
        bridge("/health", timeout=4)
        return True
    except Exception:
        return False


def nt_running():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "@(Get-Process NinjaTrader -ErrorAction SilentlyContinue).Count"],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    return out not in ("", "0")


def workspace_files():
    return [p for p in glob.glob(os.path.join(WORKSPACES, "*.xml"))
            if os.path.basename(p) != "_Workspaces.xml"]


def read_db_copy():
    """Read NinjaTrader's database from a COPY: it is open (and locked) while NT runs."""
    tmp = os.path.join(tempfile.gettempdir(), "nt_rollover_db.sqlite")
    shutil.copy2(NT_DB, tmp)
    return tmp


def master_ids(con, root):
    """ALL master-instrument ids named `root`: NinjaTrader's database carries duplicates
    (two MNQ masters on this box), and only one of them holds the contract rows."""
    return [r[0] for r in con.execute("SELECT Id FROM MasterInstruments WHERE Name=?", (root,))]


def instrument_id(con, root, ym):
    """Instruments.Id for a contract. Expiry is .NET ticks of the 1st of the contract month."""
    mids = master_ids(con, root)
    ticks = int((dt.datetime(ym[0], ym[1], 1) - TICKS_EPOCH).total_seconds()) * 10_000_000
    for mid in mids:
        row = con.execute("SELECT Id FROM Instruments WHERE MasterInstrument=? AND Expiry=?",
                          (mid, ticks)).fetchone()
        if row:
            return row[0]
    return None


def db_strategies(path):
    """[(id, name, userdata_text)] for the live (non-terminal) strategy records."""
    con = sqlite3.connect(path)
    con.text_factory = bytes
    try:
        rows = con.execute("SELECT Id, Name, Userdata FROM Strategies WHERE IsTerminal=0").fetchall()
        return [(r[0], r[1].decode(errors="replace"), (r[2] or b"").decode("utf-16-le", errors="replace"))
                for r in rows]
    finally:
        con.close()


def plain(name):
    return {"EdgeLogENGUQ1m": "ENGU-Q"}.get(name, name.replace("EdgeLog", ""))


def active_workspace():
    """Name of the workspace NinjaTrader opens at its next start; "" when it cannot be read."""
    try:
        s = open(os.path.join(WORKSPACES, "_Workspaces.xml"), encoding="utf-8", errors="replace").read()
    except OSError:
        s = ""
    m = re.search(r"<ActiveWorkspace>([^<]+)</ActiveWorkspace>", s)
    if not m:
        log("the open workspace cannot be read: rows of the Strategies tab do not count for 'is a roll due'")
    return html.unescape(m.group(1).strip()) if m else ""


def contract_of_expiry(ticks):
    d = TICKS_EPOCH + dt.timedelta(microseconds=ticks // 10)
    return d.year, d.month


def stale_rows(con, target_ym, workspace=None):
    """[(strategy id, name, root, old ym, old instrument id)]: strategies whose contract in Strategy2Instrument is an
    old quarterly one, stored in `workspace` or (None) in any. Leftover rows of a workspace NinjaTrader does not open
    must never start a roll of their own, so the survey asks for the open one only."""
    text = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else (b or "")
    out = []
    for sid, name, ws, root, expiry, iid in con.execute(
            "SELECT s.Id, s.Name, s.Workspace, m.Name, i.Expiry, i.Id FROM Strategies s "
            "JOIN Strategy2Instrument x ON x.Strategy = s.Id JOIN Instruments i ON i.Id = x.Instrument "
            "JOIN MasterInstruments m ON m.Id = i.MasterInstrument WHERE s.IsTerminal = 0 ORDER BY s.Id"):
        ym = contract_of_expiry(expiry or 0)
        if workspace in (None, text(ws)) and text(root) in ROOTS and ym[1] in QUARTERS and ym < target_ym:
            out.append((sid, text(name), text(root), ym, iid))
    return out


# ── what is due ────────────────────────────────────────────────────────────────────
def survey(target_ym, all_rows=False):
    """Every stale contract this box still references, by where it lives. `all_rows`: the read-back after a roll,
    rows of every workspace."""
    found = {"workspace": {}, "db": {}, "rows": {}, "live": {}}
    for ws in workspace_files():
        s = open(ws, encoding="utf-8", newline="").read()
        tags = "".join(re.findall(r"<(?:Instrument|Label)>[^<]*</(?:Instrument|Label)>", s))
        st = stale_contracts(tags, target_ym)
        if st:
            found["workspace"][os.path.basename(ws)] = st
    for sid, name, ud in db_strategies(read_db_copy()):
        insts = re.findall(r"&lt;InstrumentOrInstrumentList&gt;([^&]*)", ud)
        st = stale_contracts(" ".join(insts), target_ym)
        if st:
            found["db"][name] = st
    con = sqlite3.connect(read_db_copy())
    try:
        for sid, name, root, ym, _ in stale_rows(con, target_ym, None if all_rows else active_workspace()):
            found["rows"].setdefault(name, []).append(label(root, ym))
    finally:
        con.close()
    if bridge_up():
        for x in bridge("/strategies").get("strategies", []):
            st = stale_contracts(x.get("instrument", ""), target_ym)
            if st:
                found["live"][x.get("name")] = st
    return found


ADDON_HEARTBEAT = os.path.join(EDGELOG, "addon_heartbeat.json")


def night_flat_offline(state=None, running=None, heartbeat_utc=None):
    """NIGHT MODE (2026-10-07, api/nt_night_mode.py). NinjaTrader is closed from the end-of-day close
    to the morning start, which covers every roll window on a weekday, so "bridge down -> cannot prove
    flat -> defer" would defer every roll forever. When the night-mode record proves the account was
    FLAT with no working order at a CLEAN close (tools/nt_night.py only closes cleanly when it read flat
    on every account, the real one included) and NinjaTrader has not run since, nothing can have been
    opened - so the roll may edit the closed files now and leave the start to the morning.
    -> (ok, why). `running` / `heartbeat_utc` are test seams."""
    try:
        from api import nt_night_mode as nm
    except Exception as e:
        return False, "night mode unreadable (%s)" % type(e).__name__
    st = nm.read_state() if state is None else state
    a = nm.active(st)
    if not a:
        return False, "night mode is not on"
    if a.get("how") not in ("clean", "clean-then-killed") or a.get("flat") is not True:
        held = a.get("position")
        return False, ("NinjaTrader was closed for the night with %s open" % ", ".join(held) if held else
                       "NinjaTrader was closed for the night without a flat check (%s)" % (a.get("how") or "?"))
    if (nt_running() if running is None else running):
        return False, "NinjaTrader is running again"
    closed = nm.to_local(a.get("closed_at") or a.get("since"))
    if heartbeat_utc is None:
        try:
            heartbeat_utc = json.load(open(ADDON_HEARTBEAT, encoding="utf-8")).get("ts_utc")
        except Exception:
            heartbeat_utc = None
    hb = nm.to_local(dt.datetime.strptime(heartbeat_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
                     ) if heartbeat_utc else None
    if hb is not None and closed is not None and hb > closed + dt.timedelta(minutes=3):
        return False, "NinjaTrader ran after the night-mode close (add-on heartbeat %s)" % hb.strftime("%m-%d %H:%M")
    return True, "closed flat at %s" % (closed.strftime("%m-%d %H:%M") if closed else "?")


def open_exposure():
    """Positions or working orders on any rolled root, in any account. None = could not tell."""
    if not bridge_up():
        return None
    bad = []
    for p in bridge("/positions").get("positions", []):
        if (parse_contract(p.get("instrument", "")) or ("",))[0] in ROOTS:
            bad.append(f"position {p.get('account')} {p.get('instrument')} {p.get('side')} {p.get('qty')}")
    for o in bridge("/orders").get("orders", []):
        if (parse_contract(o.get("instrument", "")) or ("",))[0] in ROOTS:
            bad.append(f"working order {o.get('account')} {o.get('instrument')} {o.get('name')} {o.get('state')}")
    for x in bridge("/strategies").get("strategies", []):
        if not str(x.get("position", "Flat")).startswith("Flat"):
            bad.append(f"strategy {x.get('name')} holds {x.get('position')}")
    return bad


# ── the edit ───────────────────────────────────────────────────────────────────────
def roll_text_tags(s, target_ym):
    """Replace old contracts inside <Instrument>/<Label> elements only. Returns (new, n)."""
    n = 0

    def fix(m):
        nonlocal n
        inner = m.group(2)
        c = parse_contract(inner)
        if not c or c[1] >= target_ym:
            return m.group(0)
        old = label(c[0], c[1])
        n += 1
        return m.group(1) + inner.replace(old, label(c[0], target_ym)) + m.group(3)

    out = re.sub(r"(<(?:Instrument|Label)>)([^<]*)(</(?:Instrument|Label)>)", fix, s)
    return out, n


def roll_userdata(ud, target_ym):
    n = 0

    def fix(m):
        nonlocal n
        c = parse_contract(m.group(2))
        if not c or c[1] >= target_ym:
            return m.group(0)
        n += 1
        return m.group(1) + m.group(2).replace(label(c[0], c[1]), label(c[0], target_ym))

    out = re.sub(r"(&lt;InstrumentOrInstrumentList&gt;)([^&]*)", fix, ud)
    return out, n


def apply_edits(target_ym, backup_dir):
    """Edit the closed files. -> names of the strategies that moved, on a chart or in the Strategies tab (each once)."""
    moved = []
    for ws in workspace_files():
        s = open(ws, encoding="utf-8", newline="").read()
        s2, n = roll_text_tags(s, target_ym)
        if n:
            shutil.copy2(ws, os.path.join(backup_dir, os.path.basename(ws)))
            open(ws, "w", encoding="utf-8", newline="").write(s2)
            log(f"workspace {os.path.basename(ws)}: {n} chart/instrument tag(s) rolled")
    shutil.copy2(NT_DB, os.path.join(backup_dir, "NinjaTrader.sqlite"))
    con = sqlite3.connect(NT_DB)
    try:
        con.text_factory = bytes
        rows = con.execute("SELECT Id, Name, Userdata FROM Strategies WHERE IsTerminal=0").fetchall()
        con.text_factory = str
        for sid, name, raw in rows:
            ud = (raw or b"").decode("utf-16-le", errors="strict") if raw else ""
            ud2, n = roll_userdata(ud, target_ym)
            if not n:
                continue
            insts = [parse_contract(x) for x in re.findall(r"&lt;InstrumentOrInstrumentList&gt;([^&]*)", ud)]
            con.execute("UPDATE Strategies SET Userdata=? WHERE Id=?", (ud2.encode("utf-16-le"), sid))
            for c in {c for c in insts if c and c[1] < target_ym}:
                old_id, new_id = instrument_id(con, c[0], c[1]), instrument_id(con, c[0], target_ym)
                if not (old_id and new_id):
                    raise SystemExit(f"no instrument row for {label(c[0], c[1])} or "
                                     f"{label(c[0], target_ym)} - refusing a half roll")
                con.execute("UPDATE Strategy2Instrument SET Instrument=? WHERE Strategy=? AND Instrument=?",
                            (new_id, sid, old_id))
            name = name.decode(errors="replace") if isinstance(name, bytes) else name
            log(f"db: {name} -> {n} instrument field(s) rolled")
            if name not in moved:
                moved.append(name)
        for sid, name, root, ym, old_id in stale_rows(con, target_ym):
            new_id = instrument_id(con, root, target_ym)
            if not new_id:
                raise SystemExit(f"no instrument row for {label(root, target_ym)} - refusing a half roll")
            con.execute("UPDATE Strategy2Instrument SET Instrument=? WHERE Strategy=? AND Instrument=?",
                        (new_id, sid, old_id))
            log(f"db: {name} (Strategies tab row {sid}) {label(root, ym)} -> {label(root, target_ym)}")
            if name not in moved:
                moved.append(name)
        con.commit()
    finally:
        con.close()
    return moved


def stop_nt_cleanly():
    try:
        bridge("/shutdown", post=True, timeout=8)
        log("asked NinjaTrader for a clean exit (saves the workspace)")
    except Exception as e:
        log(f"clean exit request failed ({type(e).__name__}) -- will force")
    for _ in range(45):
        if not nt_running():
            log("NinjaTrader exited")
            return
        time.sleep(2)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Stop-Process -Name NinjaTrader -Force -ErrorAction SilentlyContinue"],
                   capture_output=True, timeout=60)
    time.sleep(6)
    log("NinjaTrader did not exit in 90s -- force-stopped (workspace NOT saved by NT)")


def relaunch_and_verify(target_ym):
    r = subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", RECOVER],
                       capture_output=True, text=True, timeout=900)
    tail = (r.stdout or "").strip().splitlines()[-1:] or ["(no output)"]
    log(f"nt_recover exit {r.returncode}: {tail[0]}")
    deadline = time.time() + 300
    last = []
    while time.time() < deadline:
        try:
            last = bridge("/strategies").get("strategies", [])
            if last and all(x.get("state") == "Realtime" for x in last):
                break
        except Exception:
            pass
        time.sleep(15)
    bad = []
    for x in last:
        c = parse_contract(x.get("instrument", ""))
        if x.get("state") != "Realtime":
            bad.append(f"{x.get('name')} is {x.get('state')}")
        if c and c[1] != target_ym:
            bad.append(f"{x.get('name')} still on {x.get('instrument')}")
    if not last:
        bad.append("no strategies reported by the bridge")
    return bad, last


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="act; without it, report only")
    ap.add_argument("--ignore-window", action="store_true",
                    help="skip the market-shut check (owner-directed; the flat check still applies)")
    a = ap.parse_args()

    now = dt.datetime.now(ET)
    target = front_month(now.date())
    found = survey(target)
    stale = {k: v for k, v in found.items() if v}
    if not stale:
        print(f"{now:%Y-%m-%d %H:%M} ET  front month {target[1]:02d}-{target[0] % 100:02d}: nothing to roll")
        return 0
    log(f"=== roll due -> {target[1]:02d}-{target[0] % 100:02d}: {json.dumps(stale)}")
    if not a.apply:
        log("report only (no --apply)")
        return 0
    try:
        return roll(a, now, target, found)
    except Exception as e:                              # a hung bridge or restart: a due roll never ends without a note
        if not getattr(e, "paged", False):
            log(f"ROLL STOPPED ({type(e).__name__}: {e})")
            page("NT roll needs attention", f"The roll to {target[1]:02d}-{target[0] % 100:02d} stopped with "
                 f"{type(e).__name__}. Check that NinjaTrader runs and which contract the strategies show.")
        raise


def roll(a, now, target, found):
    """The due roll itself: window, flat check, edit, restart, read-back. Returns the exit code."""
    if not (a.ignore_window or market_shut(now)):
        log("market open -- waiting for the halt/weekend window")
        return 0

    exposure = open_exposure()
    offline = False
    if exposure is None:
        offline, why = night_flat_offline()
        if offline:
            exposure = []
            log(f"NinjaTrader is closed for night mode and was flat at a clean close ({why}) -- rolling the "
                "closed files now; the morning start loads the new contract")
        elif why != "night mode is not on":
            log(f"night mode: {why} -- not rolling")
            page("NT roll deferred", f"A futures roll is due but {why}. Nothing was changed; the roll "
                 "waits for a flat close (or roll by hand).")
            return 3
        else:
            log("bridge down -- cannot prove nothing is open; not rolling")
            page("NT roll deferred", "A futures roll is due but the NinjaTrader bridge is down, so "
                 "flat could not be checked. Will retry at the next window.")
            return 3
    if exposure:
        log("NOT FLAT -- deferring: " + "; ".join(exposure))
        page("NT roll deferred", "A futures roll is due but something is open: "
             + "; ".join(exposure) + ". Nothing was changed; retrying at the next window.")
        return 3

    probe = sqlite3.connect(read_db_copy())
    try:
        # every row the edit will move, in every workspace: one missing contract must stop the roll BEFORE the charts change
        roots = sorted({parse_contract(c)[0] for v in survey(target, all_rows=True).values() for cs in v.values() for c in cs})
        missing = [label(r, target) for r in roots if instrument_id(probe, r, target) is None]
    finally:
        probe.close()
    if missing:
        log(f"target contract rows missing in NinjaTrader's database: {missing} -- not rolling")
        page("NT roll blocked", f"NinjaTrader has no instrument row for {missing}. Open "
             "NinjaTrader's Instruments window once so it downloads them.")
        return 4

    backup_dir = os.path.join(BACKUP_ROOT, f"rollover-{dt.datetime.now():%Y%m%d-%H%M%S}")
    os.makedirs(backup_dir, exist_ok=True)
    open(PAUSE_FILE, "w", encoding="utf-8").write(f"nt_rollover {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n")
    try:
        if not offline:
            stop_nt_cleanly()
        try:
            moved = apply_edits(target, backup_dir)
        except BaseException as e:
            log(f"ROLL STOPPED HALF WAY ({type(e).__name__}: {e}); backups in {backup_dir}")
            page("NT roll needs attention", "The roll stopped half way: charts may be on the new contract, strategies "
                 f"on the old one. It tries again at the next window. Backups: {backup_dir}")
            e.paged = True
            raise
        log(f"backups in {backup_dir}")
    finally:
        try:
            os.remove(PAUSE_FILE)
        except FileNotFoundError:
            pass
    if offline:
        # Night mode keeps NinjaTrader closed until the morning start, so there is nothing to relaunch:
        # confirm the closed files no longer name an old contract, and let 05:45 load them.
        left = {k: v for k, v in survey(target, all_rows=True).items() if v}
        tgt = f"{target[1]:02d}-{target[0] % 100:02d}"
        if left:
            log("OFFLINE ROLL NEEDS ATTENTION: still stale " + json.dumps(left))
            page("NT roll needs attention", f"Offline roll to {tgt} left old contracts behind: {json.dumps(left)}. "
                 f"Backups: {backup_dir}")
            return 1
        who = ", ".join(plain(n) for n in ([x for x in found["rows"] if x in moved] or moved)) or "charts only, no strategy"
        log(f"ROLLED OFFLINE to {tgt}: {who} (NinjaTrader closed for night mode; the morning start loads it)")
        page("NT futures rolled", f"Rolled to {tgt} while NinjaTrader was closed for the night: {who}. It starts on the "
             "new contract at the morning start; the 09:25 New York check confirms the strategies run.")
        return 0
    bad, live = relaunch_and_verify(target)
    try:
        left = survey(target, all_rows=True)            # the bridge shows only what is in its list; the files show every row
        bad += [f"{plain(n)} still on {', '.join(v)} in the database" for k in ("db", "rows") for n, v in left[k].items()]
    except Exception as e:                              # a bridge that hangs after the restart must not cost the note
        bad.append(f"could not read the contracts back ({type(e).__name__})")
    summary = ", ".join(f"{x.get('name')} {x.get('state')} {x.get('instrument')}" for x in live)
    if bad:
        log("ROLL NEEDS ATTENTION: " + "; ".join(bad))
        page("NT roll needs attention", "; ".join(bad) + f". Backups: {backup_dir}")
        return 1
    log(f"ROLLED: {summary}")
    page("NT futures rolled", f"Now on {target[1]:02d}-{target[0] % 100:02d}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
