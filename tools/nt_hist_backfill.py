"""Order-flow back-fill for the 10-second capture through NinjaTrader's EdgeLogHistFetch add-on (PAPER-NT8, 2026-10-08).

The capture (C:\\EdgeLog\\ohlc\\<SYM>_10s.csv) has its buy/sell split only while NinjaTrader runs. Hours it was
not running come back as rt=3 rows (prices and volume, no split). Tick Replay on the chart used to refill them,
but no market-day start has loaded any Tick Replay history since 10-04. The add-on
(tools/nt/EdgeLogHistFetch.cs, AddOns folder) fetches the ticks itself; this script is its other half:

  queue   find runs of no-split rows in the last 3 days and drop one request file per run into
          C:\\EdgeLog\\nt_hist\\queue (idempotent: a run already requested is not requested again).
          With adds_up=True (night mode, after the close) also the rows whose buy + sell is not their volume, 5 days
          back: the recorder's backup line counts every trade twice. Not from the sweep: a whole day session is a big
          request, and the sweep's requests run while the strategies trade.
  merge   every finished request whose file has not been merged yet -> tools/repair_10s_from_replay.py
          --master <capture> --sidecar <file> (the existing, guarded merge: never deletes, backs up first)
  deep    the ONE-OFF fill of OLDER holes (owner 12-13, PAPER-NT8 #622): the same holes over the WHOLE capture,
          newest first, at most --max new requests per call; stops at NinjaTrader's tick-history floor once a deep
          request for a full stretch comes back empty (see tick_floor). The sweep calls it after queue + merge.
  bars    queue a plain history pull, e.g. two 2020 ES minute sessions for the TBIS lane
  status  what is queued, running, done, failed; 'depth' = the oldest stretch history did / did not fill

Run by the NT8 sweep every 30 minutes (queue + merge); safe to run by hand any time.
  python tools/nt_hist_backfill.py                      # queue + merge
  python tools/nt_hist_backfill.py --dry-run            # print what it would queue / merge
  python tools/nt_hist_backfill.py bars --instrument "ES 03-20" --period Minute --from 2020-02-28T14:30:00Z \\
         --to 2020-02-28T21:00:00Z --out C:\\EdgeLog\\nt_hist\\out\\ES_0320_1m_20200228.csv
"""
import argparse
import csv
import datetime as dt
import glob
import json
import os
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EL = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
ET = ZoneInfo("America/New_York")
SYMS = ("NQ", "ES")
ADDS_UP_REACH_DAYS = 5    # Friday's rows on the evening after a Monday holiday
REACH_DAYS = 3            # how far back to look for holes (NinjaTrader tick history is kept for days, not months)
MIN_RUN_ROWS = 6          # ignore a run shorter than a minute
JOIN_GAP_SEC = 1800       # rows closer than 30 min belong to one run
GAP_EDGE_SEC = 600        # a gap is asked for with ten minutes before and after it: the merge compares them with our bars
# Every tick request names the full-session template. NinjaTrader's DEFAULT for NQ is 'EDGELOG RTH 0930-1600', so
# without this every NQ back-fill came back with 0 rows (2026-10-15: all NQ nights since 10-08; ES's default is ETH).
ETH_HOURS = "CME US Index Futures ETH"
NAME_TAG = "_eth"         # new request names: holes the RTH-only requests left open are asked for again, once


def qdir():
    return os.path.join(EL, "nt_hist", "queue")


def _tool(name):
    """A module of tools/. The folder goes on the search path once: this runs for each of 50,000 rows."""
    if name not in sys.modules:
        p = os.path.join(ROOT, "tools")
        if p not in sys.path:
            sys.path.insert(0, p)
        __import__(name)
    return sys.modules[name]


def front_contract(root, day):
    R = _tool("nt_rollover")
    return R.label(root, R.front_month(day))


def pieces(sym, first, last, kind, now_ts):
    """[(from, to, contract)] of one hole. The recorder takes the new contract after the close of the switch day, so the
    session belongs to the contract of the day before it and a hole across that 18:00 New York is asked for in two parts.
    Ten minutes more on both sides: the merge judges an answer by the bars it shares with ours. The end is a bar's end, else
    the answer closes with a bar of one second."""
    con = lambda t: front_contract(sym, dt.datetime.fromtimestamp(t - 18 * 3600, ET).date())
    frm, to = first - 10, min(last + GAP_EDGE_SEC, now_ts // 10 * 10)
    a, b = con(frm), con(last)
    if a == b:
        return [(frm, frm - GAP_EDGE_SEC, to, a)]
    cut = int(dt.datetime.combine(dt.datetime.fromtimestamp(frm, ET).date(), dt.time(18), ET).timestamp())
    while con(cut) == a:
        cut = int(dt.datetime.combine(dt.datetime.fromtimestamp(cut, ET).date() + dt.timedelta(days=1), dt.time(18), ET).timestamp())
    return [(frm, frm - GAP_EDGE_SEC, cut - 3600, a), (cut, cut, to, b)]


def _iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


MISSING_GAP_SEC = 300     # rows more than 5 min apart inside CME hours = bars missing altogether (NT was off)


def _session_bars(a, b):
    """10 s bar ENDS strictly between a and b that fall in CME trading hours (Sun 18:00 - Fri 17:00 ET,
    daily 17:00-18:00 halt excluded)."""
    cme_open = _tool("nt8_freshness_sweep").cme_open
    n, t = 0, a + 60
    while t < b:                                    # minute steps: cheap, a gap is at most a few days
        if cme_open(dt.datetime.fromtimestamp(t, ET)):
            n += 6
        t += 60
    return n


def _miscounted(r, t, vol, flow):
    return _tool("repair_10s_from_replay").miscounted(t, vol, flow, int(float(r.get("rt") or 0)))


def holes(path, now_ts, reach_days=REACH_DAYS, with_kind=False, adds_up=False):
    """[(first_end, last_end, n_rows)] holes in the capture: runs of rows that traded but carry no buy/sell
    split, and spans inside CME hours with no rows at all (NinjaTrader off: night mode, sleep, a dead feed).
    For a missing span first/last are the rows either side of it; n_rows is the number of missing bars.
    with_kind=True adds a 4th field: 'run' (rows there, no split) or 'gap' (no rows - may be a holiday).
    adds_up=True takes rows whose split is not their volume as well."""
    lo = now_ts - reach_days * 86400
    runs, cur, prev = [], None, None
    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                try:
                    t = int(float(r["time"]))
                    if t < lo:
                        continue
                    vol = float(r.get("volume") or 0)
                    flow = float(r.get("buy_vol") or 0) + float(r.get("sell_vol") or 0)
                    bad = vol > 0 and (flow == 0 or (adds_up and _miscounted(r, t, vol, flow)))
                except (TypeError, ValueError, KeyError):
                    continue
                if prev is not None and t - prev > MISSING_GAP_SEC:
                    miss = _session_bars(prev, t)
                    if miss >= MIN_RUN_ROWS:
                        if cur:
                            runs.append(tuple(cur))
                            cur = None
                        runs.append((prev, t, miss, "gap"))
                prev = t
                if bad:
                    if cur and t - cur[1] <= JOIN_GAP_SEC:
                        cur[1], cur[2] = t, cur[2] + 1
                    else:
                        if cur:
                            runs.append(tuple(cur))
                        cur = [t, t, 1, "run"]
    except OSError:
        return []
    if cur:
        runs.append(tuple(cur))
    return [r if with_kind else r[:3] for r in runs if r[2] >= MIN_RUN_ROWS]


# The add-on renames <name>.req -> .req.running -> .req.done | .req.failed. Until 2026-10-15 only '.done' / '.failed'
# were looked for, so a finished request was never seen and every sweep pass re-queued every hole still open
# (one NQ night ran 33 times).
FINISHED_EXTS = (".req.done", ".req.failed", ".done", ".failed")


def _already(name):
    return any(os.path.exists(os.path.join(qdir(), name + ext)) for ext in (".req", ".req.running") + FINISHED_EXTS)


def write_req(name, fields):
    os.makedirs(qdir(), exist_ok=True)
    tmp = os.path.join(qdir(), name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for k, v in fields.items():
            f.write(f"{k}={v}\n")
    os.replace(tmp, os.path.join(qdir(), name + ".req"))


def _refused(sym, frm, to, ohlc_dir):
    """Every hour of the stretch was refused before: asking again gives the same answer. The 3-day window moves, so without
    this one night was asked for again under a new name at every pass (26 names for the night of 20 December)."""
    no = set(_tool("repair_10s_from_replay").refused_hours(ohlc_dir)["hours"].get(sym, []))
    return bool(no) and all(h in no for h in range(frm // 3600, (to - 2) // 3600 + 1))


def requeue_stuck(now_ts=None, log=print):
    """Only with NinjaTrader closed: a request it was working on stays '.running' for ever. Put back in the queue, once: a
    request that never ends would hold up all the others each morning."""
    now_ts = now_ts or int(dt.datetime.now(dt.timezone.utc).timestamp())
    back = []
    for p in glob.glob(os.path.join(qdir(), "*.req.running")):
        once = p[:-len(".req.running")] + ".back"
        if (_read_req(p).get("from", "") >= _iso(now_ts - (ADDS_UP_REACH_DAYS + 2) * 86400)    # older ones: no ticks left
                and not os.path.exists(once)):
            open(once, "w").close()
            os.replace(p, p[:-len(".running")])
            back.append(os.path.basename(p)[:-len(".req.running")])
            log(f"{back[-1]}: NinjaTrader was closed over it - back in the queue")
    return back


def queue(now_ts=None, ohlc_dir=None, dry_run=False, log=print, adds_up=False):
    now_ts = now_ts or int(dt.datetime.now(dt.timezone.utc).timestamp())
    ohlc_dir = ohlc_dir or os.path.join(EL, "ohlc")
    made = []
    for sym in SYMS:
        for first, last, n, kind in holes(os.path.join(ohlc_dir, f"{sym}_10s.csv"), now_ts,
                                          ADDS_UP_REACH_DAYS if adds_up else REACH_DAYS, with_kind=True, adds_up=adds_up):
            if kind == "gap" and now_ts - last < GAP_EDGE_SEC:
                continue                                            # no bars of ours after it yet: the next pass asks
            for at, frm, to, contract in pieces(sym, first, last, kind, now_ts):       # rows are END-stamped: from first - 10
                name = f"{sym}_{dt.datetime.fromtimestamp(at, dt.timezone.utc):%Y%m%dT%H%M}_{n}{NAME_TAG}"
                if _already(name) or _refused(sym, at, min(to, last), ohlc_dir):
                    continue
                fields = {"instrument": contract, "kind": "ticks10s", "from": _iso(frm), "to": _iso(to), "hours": ETH_HOURS,
                          "out": os.path.join(ohlc_dir, "replay", f"{name}_backfill.csv"), "sym": sym}
                log(("would queue " if dry_run else "queued ") + f"{name}: {contract} {fields['from']}..{fields['to']} ({n} rows)")
                if not dry_run:
                    write_req(name, fields)
                made.append(name)
    return made


DEEP_TAG = "_deep"
DEEP_PER_CALL = 6         # new deep requests per call; the add-on takes one per 30 s, the sweep calls every 30 min
DEEP_SINCE = "2026-06-23" # first day of the 10 s capture
EMPTY_MIN_ROWS = 360      # an empty answer for a stretch of an hour+ of traded bars = past the history floor


def _result_rows(path):
    """Rows the add-on wrote for a finished request ('# result=done N rows ...'); None when unknown/failed."""
    try:
        for line in open(path, encoding="utf-8", errors="replace"):
            if line.startswith("# result=done"):
                return int(line.split("done", 1)[1].split()[0])
    except (OSError, ValueError, IndexError):
        pass
    return None


def tick_floor():
    """(floor_ts, oldest_filled_ts) over finished DEEP requests. floor_ts = start of the SECOND newest stretch of
    EMPTY_MIN_ROWS+ traded bars that NinjaTrader returned nothing for (two, so one odd empty answer - a wrong
    contract in a roll week, a hiccup - cannot cut the fill short): deep stops queuing at or before it. Only a
    stretch the capture saw TRADE counts (runs of no-split rows); a '_gap_' request (no rows at all) may be a
    holiday and never counts."""
    empties, filled = [], None
    for p in glob.glob(os.path.join(qdir(), "*" + DEEP_TAG + ".req.done")):
        d = _read_req(p)
        try:
            n_req = int(os.path.basename(p).split("_")[2])         # <SYM>_<from>_<rows>_deep.req.done
        except (IndexError, ValueError):
            n_req = 0
        got = _result_rows(p)
        try:
            frm = int(dt.datetime.strptime(d.get("from", ""), "%Y-%m-%dT%H:%M:%SZ")
                      .replace(tzinfo=dt.timezone.utc).timestamp())
        except ValueError:
            continue
        if got == 0 and n_req >= EMPTY_MIN_ROWS and "_gap_" not in os.path.basename(p):
            empties.append(frm)
        elif got:
            filled = frm if filled is None else min(filled, frm)
    empties.sort(reverse=True)
    return (empties[1] if len(empties) >= 2 else None), filled


def deep(now_ts=None, ohlc_dir=None, since=DEEP_SINCE, max_new=DEEP_PER_CALL, dry_run=False, log=print):
    """One-off fill of holes OLDER than REACH_DAYS (queue() covers the recent ones), newest first, a few per call
    so a start-up never meets a wall of requests. Read-only history: the add-on never touches an order or account."""
    now_ts = now_ts or int(dt.datetime.now(dt.timezone.utc).timestamp())
    ohlc_dir = ohlc_dir or os.path.join(EL, "ohlc")
    since_ts = int(dt.datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=ET).timestamp())
    reach = max(1, (now_ts - since_ts) // 86400 + 1)
    recent = now_ts - REACH_DAYS * 86400
    floor, _ = tick_floor()
    cands = []
    for sym in SYMS:
        for first, last, n, kind in holes(os.path.join(ohlc_dir, f"{sym}_10s.csv"), now_ts, reach_days=reach,
                                          with_kind=True):
            if first >= recent or last < since_ts:
                continue
            if floor is not None and first <= floor:
                continue                                    # past NinjaTrader's tick history: cannot be filled
            cands.append((first, last, n, sym, kind))
    # Never let deep requests pile up while NinjaTrader is off (night mode, weekend): the sweep calls every 30 min,
    # so without this cap a weekend would leave hundreds waiting for the Monday start.
    pending = len(glob.glob(os.path.join(qdir(), "*" + DEEP_TAG + ".req"))) + \
        len(glob.glob(os.path.join(qdir(), "*" + DEEP_TAG + ".req.running")))
    room = max(0, max_new - pending)
    made = []
    for first, last, n, sym, kind in sorted(cands, key=lambda c: -c[0]):
        if len(made) >= room:
            break
        # a 'gap' (no rows at all) may be a holiday or early close the plain CME clock does not know: it is asked
        # for too, but an empty answer to it never counts towards the history floor
        for at, frm, to, contract in pieces(sym, first, last, kind, now_ts):
            name = f"{sym}_{dt.datetime.fromtimestamp(at, dt.timezone.utc):%Y%m%dT%H%M}_{n}{'_gap' if kind == 'gap' else ''}{DEEP_TAG}"
            if _already(name) or _refused(sym, at, min(to, last), ohlc_dir):
                continue
            fields = {"instrument": contract, "kind": "ticks10s", "from": _iso(frm), "to": _iso(to),
                      "hours": ETH_HOURS, "out": os.path.join(ohlc_dir, "replay", f"{name}_backfill.csv"), "sym": sym}
            log(("would queue " if dry_run else "queued ") + f"{name}: {contract} {fields['from']}..{fields['to']} ({n} rows)")
            if not dry_run:
                write_req(name, fields)
            made.append(name)
    left = len(cands) - len(made)
    if floor is not None:
        log(f"deep: tick-history floor {_iso(floor)} - older stretches are left as they are (no ticks to rebuild from)")
    log(f"deep: {len(made)} queued ({pending} already waiting), {left} stretch(es) not yet asked for")
    return made


def _read_req(path):
    d = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
    return d


def merge(ohlc_dir=None, dry_run=False, log=print, run=None, stop=lambda: False):
    """Merge each finished ticks10s request once (state: nt_hist\\merged.json). stop() true: the rest waits for the next run."""
    ohlc_dir = ohlc_dir or os.path.join(EL, "ohlc")
    state_p = os.path.join(EL, "nt_hist", "merged.json")
    try:
        merged = set(json.load(open(state_p, encoding="utf-8")))
    except Exception:
        merged = set()
    def keep(name):
        """At once, not at the end: a pass that is cut off or breaks does not merge the same answers again."""
        merged.add(name)
        try:
            merged.update(json.load(open(state_p, encoding="utf-8")))         # what another pass has merged meanwhile
        except Exception:
            pass
        try:
            os.makedirs(os.path.dirname(state_p), exist_ok=True)
            with open(state_p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(sorted(merged), f, indent=1)
            os.replace(state_p + ".tmp", state_p)
        except OSError as e:                          # two passes at once: this answer is merged again, that changes nothing
            log(f"{name}: merged, but not written down ({type(e).__name__})")

    if run is None:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import repair_10s_from_replay as RP
        run = RP.main
    done = []
    for p in sorted(glob.glob(os.path.join(qdir(), "*.done"))):
        name = os.path.basename(p)[:-5]
        d = _read_req(p)
        if name in merged or d.get("kind") != "ticks10s" or not os.path.exists(d.get("out", "")):
            continue
        master = os.path.join(ohlc_dir, f"{d.get('sym', name[:2])}_10s.csv")
        log(("would merge " if dry_run else "merging ") + f"{name} -> {master}")
        if dry_run:
            continue
        if stop():
            log("no more time - the rest is merged by the next sweep")
            break
        try:
            rc = run(["--master", master, "--sidecar", d["out"]])
        except Exception as e:                        # one bad answer must not hold up the ones after it
            rc = f"{type(e).__name__}: {e}"
        if rc == 0:
            keep(name)
            done.append(name)
        elif rc == 4:
            keep(name)                                # final: NinjaTrader gave the same wrong hour again two days later
            log(f"{name}: NOT merged - the answer is from another hour or contract, the stretch stays as it is")
        else:
            log(f"merge of {name} returned {rc} - left for the next run")
    return done


def status():
    out = {}
    for p in glob.glob(os.path.join(qdir(), "*")):
        for ext in (".req.running", ".req", ".done", ".failed"):
            if p.endswith(ext):
                out.setdefault(ext.lstrip("."), []).append(os.path.basename(p))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "queue", "merge", "bars", "status", "deep"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max", type=int, default=DEEP_PER_CALL, help="deep: new requests per call")
    ap.add_argument("--since", default=DEEP_SINCE, help="deep: oldest day to look at (ET date)")
    ap.add_argument("--instrument")
    ap.add_argument("--period", default="Minute")
    ap.add_argument("--value", default="1")
    ap.add_argument("--from", dest="frm")
    ap.add_argument("--to")
    ap.add_argument("--out")
    # MANAGER #251 (12-04): a bars request with no hours= takes NinjaTrader's NQ default (RTH), so the 06-07 Sunday
    # and the 11-27 overnight hole pulls came back with 0 rows. Full session unless asked otherwise.
    ap.add_argument("--hours", default=ETH_HOURS, help="NT trading-hours template (default: the ETH one)")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        st = status()
        floor, filled = tick_floor()
        st["depth"] = {"oldest_filled_from": _iso(filled) if filled else None,
                       "newest_empty_from": _iso(floor) if floor else None}
        print(json.dumps(st, indent=1))
        return 0
    if a.cmd == "deep":
        deep(dry_run=a.dry_run, max_new=a.max, since=a.since)
        return 0
    if a.cmd == "bars":
        if not (a.instrument and a.frm and a.to and a.out):
            print("bars needs --instrument --from --to --out", file=sys.stderr)
            return 2
        name = "bars_" + a.instrument.replace(" ", "_") + "_" + a.frm.replace(":", "").replace("-", "")[:13]
        write_req(name, {"instrument": a.instrument, "kind": "bars", "period": a.period, "value": a.value,
                         "from": a.frm, "to": a.to, "hours": a.hours, "out": a.out})
        print("queued", name)
        return 0
    if a.cmd in ("run", "queue"):
        queue(dry_run=a.dry_run)
    if a.cmd in ("run", "merge"):
        merge(dry_run=a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
