"""PC HEARTBEAT (board 205, owner GO 12-01: "make the alerts simpler to understand if possible").

WHY. Several phone alerts only fire because the owner's PC was off (it is off every night, and
sometimes in the day): the PICK6 signal file the PC writes, the PC's after-close NQ upload, the
order-flow split of the NinjaTrader bars, the ledger pull. Each one paged on its own, often HIGH,
for what is really one fact: the PC is off.

HOW.
  * PC side: tools/pc_heartbeat.py runs every 5 minutes (a PC scheduled task) and writes a small
    alive stamp to the box (<box home>/pc_heartbeat/stamp.json, {"epoch", "at"}) with the same ssh
    pattern as tools/push_nq_master_to_box.py. It also keeps a LOCAL copy
    (<EDGELOG_HOME>/pc_heartbeat/local.json) with the recent OFF GAPS it saw on wake-up (its last
    stamp older than STALE_SEC), so PC-side checks (api/delta_alarm.py, the ledger pull in
    tools/webull_freshness_pc.py) can tell "the PC was off" from a real fault.
  * Box side: every PC-dependent alert asks pc_off(): the stamp is older than STALE_SEC (15 min).
    When it is, the alert is NOT sent; skip(job, ...) records the job in
    <box home>/pc_heartbeat/gate.json instead.
  * The box freshness monitor (tools/webull_freshness.py, every few minutes) calls step(): it
    sends ONE quiet note "PC is off since HH:MM - N jobs skipped: ..." once a job was skipped, and
    later ONE "PC is back" note. No HIGH page while the PC is off. A night where nothing depended
    on the PC sends nothing at all.
  * No stamp file at all (the heartbeat is not installed yet) = "not off": every alert behaves
    exactly as before.

Phone text is api/ntfy_push.simple(): three plain lines. Never raises.
"""
import json
import os
import time

STALE_SEC = 15 * 60          # stamp older than this = the PC is off
GRACE_SEC = 45 * 60          # PC-side: bars / jobs this soon after a wake are not judged
GAPS_KEEP = 20
AREA = "PC"


def box_home(home=None):
    return home or os.environ.get("EDGELOG_HOME") or os.path.expanduser("~/edgelog")


def paths(home=None):
    d = os.path.join(box_home(home), "pc_heartbeat")
    return {"dir": d, "stamp": os.path.join(d, "stamp.json"), "gate": os.path.join(d, "gate.json"),
            "local": os.path.join(d, "local.json")}


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _write(path, doc):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.tmp%d" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def stamp_epoch(home=None):
    d = _read(paths(home)["stamp"])
    try:
        return float(d["epoch"]) if d else None
    except (KeyError, TypeError, ValueError):
        return None


def is_off(stamp, now):
    """True when the stamp is older than STALE_SEC. No stamp (not installed) = False."""
    return stamp is not None and (now - stamp) > STALE_SEC


def pc_off(home=None, now=None):
    return is_off(stamp_epoch(home), time.time() if now is None else now)


def skip(job, affects=None, back_action=None, home=None, now=None):
    """If the PC is off: record `job` (plain words, e.g. "PICK6 signal") in the gate file and
    return True -- the caller sends NO alert of its own. Otherwise False (alert as usual).
    affects: what trading loses (None = trading OK). back_action: what the owner does once the PC
    is back (None = nothing). Never raises."""
    try:
        now = time.time() if now is None else now
        st = stamp_epoch(home)
        if not is_off(st, now):
            return False
        p = paths(home)["gate"]
        g = _read(p) or {}
        if g.get("off_since") != st:                  # a new off episode
            g = {"off_since": st, "jobs": [], "off_sent": False}
        if not any(j.get("job") == job for j in g["jobs"]):
            g["jobs"].append({"job": job, "affects": affects, "back_action": back_action,
                              "at": now})
        _write(p, g)
        return True
    except Exception:
        return False


def _hhmm(ts, now):
    from api import ntfy_push
    return ntfy_push.hhmm(ts, now=now)


def _jobs_words(jobs):
    names = [j.get("job") for j in jobs if j.get("job")]
    return ", ".join(names)


def off_note(since, jobs, now):
    from api import ntfy_push
    n = len(jobs)
    affects = next((j["affects"] for j in jobs if j.get("affects")), None)
    return ntfy_push.simple(
        "PC is off",
        "PC is off since %s - %d job%s skipped: %s" % (_hhmm(since, now), n, "" if n == 1 else "s",
                                                     _jobs_words(jobs)),
        trading=affects, you="turn the PC on" if affects else "nothing", priority="low")


def back_note(jobs, now):
    from api import ntfy_push
    n = len(jobs)
    act = next((j["back_action"] for j in jobs if j.get("back_action")), None)
    return ntfy_push.simple(
        "PC is back",
        "PC is back at %s - %d job%s skipped while it was off" % (_hhmm(now, now), n,
                                                                "" if n == 1 else "s"),
        trading=None, you=act or "nothing", priority="low")


def step(home=None, now=None):
    """Box monitor pass -> [note] (0, 1 or 2 simple() notes). Sends the off note once per episode
    (only when a job was skipped) and the back note once when the stamp is fresh again."""
    out = []
    try:
        now = time.time() if now is None else now
        p = paths(home)["gate"]
        g = _read(p)
        if not g:
            return out
        st = stamp_epoch(home)
        off = is_off(st, now)
        jobs = g.get("jobs") or []
        if off and g.get("off_since") == st:
            if jobs and not g.get("off_sent"):
                out.append(off_note(g["off_since"], jobs, now))
                g["off_sent"] = True
                _write(p, g)
            return out
        # the PC is back (or a newer off episode started with no skipped job yet)
        if g.get("off_sent"):
            out.append(back_note(jobs, now))
        try:
            os.remove(p)
        except OSError:
            pass
    except Exception:
        pass
    return out


# -- PC side: local stamp + the off gaps seen on wake ------------------------------------------
def pc_local_path(home=None):
    home = home or os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
    return os.path.join(home, "pc_heartbeat", "local.json")


def record_local(now=None, path=None):
    """Write the local stamp; when the previous one is older than STALE_SEC, keep that stretch
    as an off gap {"off_since", "back_at"}. Returns the doc."""
    now = time.time() if now is None else now
    path = path or pc_local_path()
    d = _read(path) or {}
    gaps = [g for g in (d.get("gaps") or []) if isinstance(g, dict)]
    prev = d.get("epoch")
    try:
        prev = float(prev) if prev is not None else None
    except (TypeError, ValueError):
        prev = None
    if prev is not None and now - prev > STALE_SEC:
        gaps.append({"off_since": prev, "back_at": now})
    doc = {"epoch": now, "gaps": gaps[-GAPS_KEEP:]}
    _write(path, doc)
    return doc


def local_gaps(path=None):
    d = _read(path or pc_local_path()) or {}
    out = []
    for g in d.get("gaps") or []:
        try:
            out.append((float(g["off_since"]), float(g["back_at"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def covered_fn(gaps=None, grace_sec=GRACE_SEC, path=None):
    """f(epoch) -> True inside a recorded PC-off gap or its first `grace_sec` after the wake."""
    gaps = local_gaps(path) if gaps is None else gaps
    return lambda ts: any(a <= ts <= b + grace_sec for a, b in gaps)


def recently_back(now=None, within=GRACE_SEC, gaps=None, path=None):
    """True when the PC came back from an off gap less than `within` seconds ago."""
    now = time.time() if now is None else now
    gaps = local_gaps(path) if gaps is None else gaps
    return any(0 <= now - b <= within for _a, b in gaps)
