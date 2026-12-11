"""NinjaTrader → EDGELOG trade sync (runs on THIS PC inside the runner).

The NinjaScript AddOn (tools/EdgeLogExport.cs) appends every account fill to a CSV
(default C:\\EdgeLog\\fills.csv). This module reads that file, pairs the fills into
round-trip trades with FIFO position tracking, computes P&L *identically* to the
EDGELOG web app, and writes each completed trade to users/{uid}/trades — so the
journal fills in automatically, even with the browser closed and on the iPad.

Idempotent by construction: a round-trip's Firestore doc id is derived from the
ExecutionId of the fill that closed it, so re-reading the whole CSV every poll never
creates duplicates. A small local state file remembers which trades were already
written so we only touch Firestore for genuinely new/changed trades.

The P&L math, symbol handling and trade-doc schema mirror index.html exactly:
  calcPnl: gross = isFut ? ((exit-entry)*dir / ts) * tv * size : (exit-entry)*dir*size
  PRESETS: per-symbol {tv: tick value, ts: tick size}
  getBase: strip non-letters, first 3, upper.
"""
import os
import csv
import json
import time
import sqlite3
import hashlib
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal, ROUND_HALF_UP

# The AddOn's fills.csv timestamp follows NinjaTrader's *display* time-zone setting, which
# the user can change (observed: some fills logged UTC, later ones logged Pacific) — so it is
# NOT reliable. The local NinjaTrader.sqlite `Executions.Time` (.NET ticks) is stored in
# absolute UTC regardless of that setting, so we prefer it (matched by ExecutionId) and only
# fall back to the CSV time when a fill isn't in the DB yet. Times are then converted to New
# York session time for the journal (handles EST/EDT).
# EXCHANGE CLOCK - REFUSE AT IMPORT, NEVER FALL BACK (board 278 finding 4A, owner GO 2026-12-11).
# This used to be a try/except that set the zone to None when zoneinfo was unavailable, and every
# use site below then had a branch returning a UTC time instead. A missing tz database therefore
# did not fail: it silently returned UTC, 4 or 5 hours off, by a margin that changes with the
# season. In the live path that dated a 20:00 ET after-hours fill (01:00 UTC) on the WRONG day.
# Source: the clock defect of alphaXiv 2610.21846 (defect 4) crossed with its defect 5 (a missing
# input falling back to a neutral-looking value). zoneinfo ships with 3.9+ and this repo runs
# 3.13, so this import cannot fail in a working install - and if it ever does, stopping is the
# only safe answer.
#
# The `_NY is None` / `is not None` guards further down are NOT removed here, deliberately: the
# zone can no longer be None, so each is a dead branch, and sweeping ~20 of them through the live
# order path would be a far larger diff than the fix needs. They are a tidy-up, not a defect.
from zoneinfo import ZoneInfo

_NY = ZoneInfo("America/New_York")   # never None: see the banner above

# Local NinjaTrader execution DB (override with EDGELOG_NT_DB). Standard install location.
NT_DB = os.environ.get(
    "EDGELOG_NT_DB",
    os.path.expanduser(r"~\Documents\NinjaTrader 8\db\NinjaTrader.sqlite"))


def _to_ny(dt):
    """Treat a naive UTC datetime as UTC and convert to America/New_York."""
    if dt is None or _NY is None:
        return dt
    return dt.replace(tzinfo=timezone.utc).astimezone(_NY)


def _exec_utc_by_id(db_path=NT_DB):
    """Map ExecutionId -> naive UTC datetime from NinjaTrader.sqlite (absolute-UTC ticks).
    Opened read-only so it works even while NinjaTrader has the DB open. Best-effort: any
    problem (missing/locked DB) returns {} and callers fall back to the CSV timestamp."""
    out = {}
    if not db_path or not os.path.exists(db_path):
        return out
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True, timeout=2)
        try:
            for eid, ticks in con.execute("SELECT ExecutionId, Time FROM Executions"):
                if eid is None or ticks is None:
                    continue
                try:
                    out[str(eid)] = datetime(1, 1, 1) + timedelta(microseconds=int(ticks) // 10)
                except Exception:
                    continue
        finally:
            con.close()
    except Exception:
        return {}
    return out


def enrich_utc_from_db(fills, db_path=NT_DB):
    """Override each fill's dt with the DB's absolute-UTC time (matched by ExecutionId).
    Leaves fills not present in the DB (e.g. web/mobile trades) untouched."""
    times = _exec_utc_by_id(db_path)
    if not times:
        return fills
    for f in fills:
        u = times.get(str(f.get("exec_id") or ""))
        if u is not None:
            f["dt"] = u
    return fills


# tick value (tv) / tick size (ts) per instrument — copied verbatim from index.html
PRESETS = {
    "ES": (12.50, 0.25), "MES": (1.25, 0.25), "NQ": (5.00, 0.25), "MNQ": (0.50, 0.25),
    "CL": (10.00, 0.01), "GC": (10.00, 0.10), "SI": (25.00, 0.005), "ZB": (31.25, 0.03125),
    "RTY": (5.00, 0.10), "YM": (5.00, 1.00), "MGC": (1.00, 0.10), "MCL": (1.00, 0.01),
    "ZN": (15.625, 0.015625), "ZC": (12.50, 0.25), "NG": (10.00, 0.001),   # ZN: 1/64 of a $1,000 point (ZB's 1/32 is $31.25)
}

# All-in broker fee per contract, PER SIDE (exchange + clearing + NFA + commission).
# Validated against the account's Cash History: CME micros = $0.95/side, i.e. $1.90 per
# 1-lot round-trip, with ZERO variance across 74 fills. The desktop AddOn reports $0
# commission at fill time (fees only settle overnight), so we apply this fixed schedule at
# sync time — no post-close broker export needed. If a symbol isn't listed, we fall back to
# whatever commission the fill carried. Update these if the broker's fee schedule changes
# (re-derive from a fresh Cash History export).
FEE_PER_SIDE = {
    "MES": 0.95, "MNQ": 0.95, "MGC": 0.95, "MCL": 0.95, "M2K": 0.95, "MYM": 0.95, "MBT": 0.95,
}

# The NFA assessment fee dropped from $0.02 to $0.01 per side sometime between the
# 2026-06-30 and 2026-07-10 fills (confirmed line-by-line in the account's Cash History),
# so a 1-lot round-trip costs $1.88 from July onward instead of $1.90. Without this the
# journal drifts 2c per trade against the broker.
NFA_CUT_DATE = date(2026, 7, 1)
NFA_CUT_DELTA = 0.01


def fee_per_side(sym, when=None):
    """All-in per-contract, per-side fee for `sym` on the date of `when` (a datetime)."""
    base = FEE_PER_SIDE.get(sym)
    if base is None:
        return None
    if when is not None and when.date() >= NFA_CUT_DATE:
        return round(base - NFA_CUT_DELTA, 2)
    return base

DEFAULT_FILLS = r"C:\EdgeLog\fills.csv"

# Accounts whose fills must NEVER reach the journal: NinjaTrader sim/demo/replay
# accounts (incl. the paper-trading system's DEMO port target). The AddOn records
# every account's fills; the journal is real-money only.
import re as _re
SIM_ACCOUNT_RE = _re.compile(r"^(sim|backtest|playback|demo)", _re.I)


def _state_path(fills_path):
    d = os.path.dirname(fills_path) or "."
    return os.path.join(d, ".edgelog_sync_state.json")


def _addon_heartbeat(fills_path):
    """(age_secs, version, accts) of the AddOn's heartbeat, (None, None, None) when absent/bad.

    tools/EdgeLogExport.cs v2.1 overwrites addon_heartbeat.json (next to fills.csv)
    every ~60s sweep with {"ts_utc","accounts","seen","version","accts":{name:{cash,realized}}};
    ts_utc is UTC "%Y-%m-%d %H:%M:%S". Its age tells the UI whether the NinjaTrader capture is
    actually alive, independent of how quiet fills.csv is; accts carries each account's cash
    balance and realized day P&L for web/mobile-fill reconciliation. Fully defensive: a
    missing/garbled file must never break the trade sync."""
    age = version = accts = None
    try:
        p = os.path.join(os.path.dirname(fills_path) or ".", "addon_heartbeat.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                hb = json.load(fh)
            version = hb.get("version") or None
            accts = hb.get("accts") if isinstance(hb.get("accts"), dict) else None
            try:
                ts = datetime.strptime(str(hb.get("ts_utc", "")), "%Y-%m-%d %H:%M:%S")
                age = max(0, int(time.time() - ts.replace(tzinfo=timezone.utc).timestamp()))
            except Exception:
                age = None
    except Exception:
        age = version = accts = None
    return age, version, accts


def get_base(sym):
    """'ES 03-26' -> 'ES', 'M2K 03-26' -> 'M2K'. The contract root is the first
    whitespace-delimited token (digits kept, so micros like M2K/M6E survive and match
    PRESETS / FEE_PER_SIDE)."""
    tok = str(sym or "").strip().split()
    return tok[0].upper() if tok else ""


def is_fut(sym):
    return sym in PRESETS


def _r2(x):
    """x to the cent, a half-cent rounded away from zero (one ZN tick, $15.625, settles as $15.63) - JavaScript's
    toFixed(2) on the same double, so the sync and the page agree to the cent (Python's round() would give 15.62)."""
    return float(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calc_pnl(sym, side, entry, exit_, size, fees):
    """Return (gross, net). side is 'LONG' or 'SHORT'. Mirrors index.html calcPnl: gross to the cent, net = that gross
    less fees."""
    d = 1 if side == "LONG" else -1
    if is_fut(sym):
        tv, ts = PRESETS[sym]
        gross = (((exit_ - entry) * d) / ts) * tv * size
    else:
        gross = (exit_ - entry) * d * size
    gross = _r2(gross)
    return gross, _r2(gross - (fees or 0.0))


def _parse_dt(s):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S %p"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    # last resort: ISO-ish prefix
    try:
        return datetime.fromisoformat(s[:19])
    except Exception:
        return None


def parse_fills(path):
    """Read the AddOn's fills.csv into a list of fill dicts, in file order."""
    fills = []
    if not os.path.exists(path):
        return fills
    with open(path, "r", encoding="utf-8", newline="") as f:
        rdr = csv.DictReader(f)
        # normalise header keys (lower, strip)
        for i, raw in enumerate(rdr):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            dt = _parse_dt(row.get("time"))
            try:
                price = float(row.get("price") or 0)
                qty = int(float(row.get("qty") or 0))
            except ValueError:
                continue
            if qty <= 0 or price <= 0 or dt is None:
                continue
            try:
                comm = float(row.get("commission") or 0)
            except ValueError:
                comm = 0.0
            fills.append({
                "exec_id": row.get("executionid") or f"row{i}",
                "dt": dt,
                "account": row.get("account") or "",
                "instrument": row.get("instrument") or "",
                "action": (row.get("action") or "").upper(),
                "qty": qty,
                "price": price,
                "commission": comm,
                "order_id": row.get("orderid") or "",
                # Added 2026-08-13 (EdgeLogExport.cs). Empty on every row written before
                # that and on manual fills, so treat "" as "unknown", never as a strategy.
                "signal": row.get("signalname") or "",
                "_i": i,
            })
    return fills


def _split_crossings(grp):
    """Split any fill that crosses through flat into two fills — one that closes the
    open position to exactly flat, and one that opens the remainder in the new
    direction — so a single overshooting fill (a position FLIP) becomes a clean
    close + new open. The commission rides with the closing half; the opening half
    gets 0 so it isn't double-counted. Fills that don't cross flat pass through
    unchanged. Assumes grp is already time-sorted."""
    out = []
    pos = 0
    for f in grp:
        delta = f["qty"] if f["action"] == "BUY" else -f["qty"]
        crosses = pos != 0 and (delta > 0) != (pos > 0) and abs(delta) > abs(pos)
        if crosses:
            close_qty = abs(pos)
            open_qty = abs(delta) - close_qty
            out.append({**f, "qty": close_qty})
            out.append({**f, "qty": open_qty, "commission": 0.0, "fee": 0.0,
                        "exec_id": (f.get("exec_id") or "") + "_flip"})
        else:
            out.append(f)
        pos += delta
    return out


def load_fill_tags(path=None):
    """{exec_id: {"tag", "leg", "note"}} from fill_tags.json next to fills.csv. A tagged CLOSING fill
    marks its round trip statsExcluded (still in P&L and balance, out of win rate / stats)."""
    path = path or os.path.join(os.path.dirname(DEFAULT_FILLS), "fill_tags.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


FILL_TAGS = load_fill_tags()


def build_trades(fills):
    """FIFO position tracking → round-trip trades, per (account, instrument).
    Mirrors the scale-in / scale-out pairing in index.html's importPDF.
    A trade opens when the position leaves flat and closes when it returns to flat.
    Returns trade dicts shaped for the EDGELOG journal."""
    groups = {}
    for f in fills:
        groups.setdefault((f["account"], f["instrument"]), []).append(f)

    trades = []
    for (account, instrument), grp in groups.items():
        grp.sort(key=lambda f: (f["dt"], f["_i"]))
        grp = _split_crossings(grp)
        sym = get_base(instrument)
        pos = 0
        entry_qty = entry_notional = 0.0
        exit_qty = exit_notional = 0.0
        entry_dt = exit_dt = None
        entry_side = None
        entry_oid = ""
        entry_signal = ""      # strategy attribution, see parse_fills
        exit_signal = ""       # the closing fill's name ('Close' = a hand / bridge flatten)
        comm_acc = 0.0           # commissions accumulated for the open round-trip
        close_exec_id = ""
        used_trace = False       # board 210: a fill adopted from the NT8 trace is in this round trip

        for f in grp:
            delta = f["qty"] if f["action"] == "BUY" else -f["qty"]
            new_pos = pos + delta
            comm_acc += f["commission"]
            adding = pos == 0 or (delta > 0) == (pos > 0)
            if pos == 0:
                used_trace = False
            if f.get("trace"):
                used_trace = True
            if adding:
                if pos == 0:
                    entry_side = "LONG" if f["action"] == "BUY" else "SHORT"
                    entry_oid = f["order_id"]
                    entry_signal = f.get("signal") or ""
                    entry_dt = f["dt"]
                    entry_qty = abs(delta)
                    entry_notional = f["price"] * abs(delta)
                    exit_qty = exit_notional = 0.0
                    exit_dt = None
                    comm_acc = f["commission"]
                else:
                    entry_qty += abs(delta)
                    entry_notional += f["price"] * abs(delta)
            else:  # reducing
                closing = min(abs(delta), abs(pos))
                exit_qty += closing
                exit_notional += f["price"] * closing
                exit_dt = f["dt"]
                close_exec_id = f["exec_id"]
                exit_signal = f.get("signal") or ""

            if pos != 0 and new_pos == 0:
                avg_entry = entry_notional / entry_qty if entry_qty else 0.0
                avg_exit = exit_notional / exit_qty if exit_qty else 0.0
                # Fees: apply the fixed broker schedule (per contract x 2 sides) when known —
                # the AddOn's live commission is $0 until overnight settlement. Fall back to
                # the fill's reported commission for symbols not in the schedule.
                _side = fee_per_side(sym, entry_dt)
                fees = round(_side * entry_qty * 2, 2) if _side is not None else round(comm_acc, 2)
                gross, net = calc_pnl(sym, entry_side, avg_entry, avg_exit, entry_qty, fees)
                dur = None
                dur_sec = None
                if entry_dt and exit_dt:
                    dur_sec = max(0, int((exit_dt - entry_dt).total_seconds()))
                    dur = max(0, dur_sec // 60)
                e_ny = _to_ny(entry_dt)
                x_ny = _to_ny(exit_dt)
                trades.append({
                    "doc_id": "nt_" + _safe_id(close_exec_id or f"{account}{instrument}{entry_dt}{avg_exit}"),
                    "date": e_ny.strftime("%Y-%m-%d"),
                    "symbol": sym,
                    "type": entry_side,
                    "entry": round(avg_entry, 4),
                    "exit": round(avg_exit, 4),
                    "size": int(entry_qty),
                    "fees": fees,
                    "grossPnl": gross,
                    "pnl": net,
                    "setup": "—", "grade": "—", "timeframe": "—",
                    "notes": "", "chartUrl": "",
                    "durationMins": dur,
                    "durationSecs": dur_sec,
                    "entryTime": e_ny.strftime("%H:%M"),
                    "exitTime": x_ny.strftime("%H:%M") if x_ny else None,
                    "orderId": entry_oid or "",
                    "signal": entry_signal,
                    # The closing fill's name (2026-10-09). 'Close' is NinjaTrader's own account-level
                    # close -- a hand or bridge flatten -- so the board can say 'closed by hand'.
                    "exit_signal": exit_signal,
                    "source": "NinjaTrader",
                    "assetType": "futures" if is_fut(sym) else "stock",
                    "account": account,
                    "broker": "NinjaTrader",
                    "ntExecId": close_exec_id,
                })
                if used_trace:
                    trades[-1]["_trace"] = True
                tagged = FILL_TAGS.get(close_exec_id) if close_exec_id else None
                if tagged:
                    trades[-1]["fillTag"] = tagged.get("tag", "")
                    trades[-1]["fillTagNote"] = tagged.get("note", "")
                    if tagged.get("tag") == "NT_OFF_GAP":
                        # 255: a Sim101 stop that filled THROUGH its price on relaunch after NT was off.
                        # A real strategy exit, so it stays in stats; both prices are kept so paper P&L
                        # can be read as filled and as a broker-held stop would have filled.
                        trades[-1]["gapStopPrice"] = tagged.get("stop_price")
                        trades[-1]["gapFillPrice"] = tagged.get("fill_price")
                    else:
                        # 12-03: a watchdog flatten is not a strategy exit - keep its P&L, leave it out of metrics
                        trades[-1]["statsExcluded"] = True
                pos = 0
                entry_qty = entry_notional = exit_qty = exit_notional = 0.0
                entry_dt = exit_dt = None
                entry_side = None
                entry_oid = ""; entry_signal = ""
                comm_acc = 0.0
                continue
            pos = new_pos
    return trades


def _safe_id(s):
    """Firestore doc ids can't contain / and a few specials; keep it short + stable."""
    s = str(s)
    cleaned = "".join(c if (c.isalnum() or c in "-_") else "-" for c in s)
    return cleaned[:200] or hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def _trade_hash(t):
    """Content hash so we only re-write a trade doc when something actually changed."""
    key = json.dumps({k: t.get(k) for k in
                      ("date", "symbol", "type", "entry", "exit", "size", "fees", "pnl")},
                     sort_keys=True, default=str)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


# Fields the OWNER edits in the web journal. A sync seeds them on a brand-new trade only: a
# merge write overwrites every key it carries, so sending the blank defaults again for a doc
# that already exists wiped notes, chart links, setups and grades whenever the state file was
# reset or a hashed field (fees, prices) changed - it fired on 2026-08-05 with the NFA fee cut
# (review 2026-09-30 #5). createdAt is likewise kept from the first write.
OWNER_FIELDS = ("setup", "grade", "timeframe", "notes", "chartUrl", "createdAt")


def owner_safe(db, col, items):
    """items: [(doc_id, doc)] about to be merge-written. Returns them with OWNER_FIELDS dropped
    from every doc that already exists (one batched get_all; each id is one billed read)."""
    if not items:
        return items
    exists = set()
    refs = [col.document(i) for i, _ in items]
    for k in range(0, len(refs), 300):
        chunk = refs[k:k + 300]
        exists.update(s.id for s in db.get_all(chunk) if s.exists)
        _note_reads(len(chunk))
    return [(i, {f: v for f, v in d.items() if f not in OWNER_FIELDS} if i in exists else d)
            for i, d in items]


def _note_reads(n):
    """Count reads into the LIVE runner's [reads] meter (bucket 'other'); the runner runs as
    __main__, so look it up instead of importing a second copy. Never raises."""
    import sys
    for name in ("__main__", "api.runner"):
        m = sys.modules.get(name)
        fn = getattr(m, "_note_reads", None) if m is not None else None
        if callable(fn):
            try:
                fn("other", max(1, int(n)))
            except Exception:
                pass
            return


def sync_trades(db, uid, fills_path=DEFAULT_FILLS, log=print):
    """Read fills, build round-trips, upsert new/changed ones to users/{uid}/trades.
    Writes a status doc to users/{uid}/meta/nt_sync. Returns a summary dict."""
    from firebase_admin import firestore

    # local cursor: doc_id -> content hash already written, so steady-state writes 0 docs.
    sp = _state_path(fills_path)
    try:
        state = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    except Exception:
        state = {}
    if not isinstance(state, dict):
        state = {}
    written = state.get("written", {})

    all_fills = parse_fills(fills_path)
    # board 210: live fills NinjaTrader dropped (expired token) recovered from its trace file
    tstate = {"trace_maps": state.get("trace_maps") or {}}
    trace_fills, tinfo = merge_trace_fills(all_fills, fills_path, tstate, log)
    fills = [f for f in all_fills + trace_fills if not SIM_ACCOUNT_RE.match(str(f.get("account") or ""))]
    enrich_utc_from_db(fills)   # prefer NinjaTrader.sqlite's absolute-UTC execution times
    trades = build_trades(fills)
    covered = dict(state.get("trace_covered") or {})

    col = db.collection("users").document(uid).collection("trades")
    added = updated = 0
    batch = db.batch()
    pending = 0
    todo = []
    for t in trades:
        h = _trade_hash(t)
        prev = written.get(t["doc_id"])
        if prev == h:
            continue  # unchanged — skip the write
        if t.get("_trace") and prev is None:
            # board 210: never double a trade REAL already holds (e.g. an imported broker CSV)
            if t["doc_id"] in covered:
                continue
            try:
                dup = trace_trade_covered(col, t)
            except Exception as e:
                log(f"  [nt-sync] trace trade {t['doc_id']} waits: duplicate check failed: {type(e).__name__}: {e}")
                continue
            if dup:
                covered[t["doc_id"]] = dup
                log(f"  [nt-sync] trace trade {t['doc_id']} not written: REAL already has it as {dup}")
                continue
        doc = {k: v for k, v in t.items() if k != "doc_id" and not k.startswith("_")}
        doc["createdAt"] = firestore.SERVER_TIMESTAMP
        doc["ntSync"] = True
        if t.get("_trace"):
            doc["ntTrace"] = True   # rebuilt from the NT8 trace: NinjaTrader dropped the fill
        todo.append((t["doc_id"], doc, h, prev))
    safe = dict(owner_safe(db, col, [(i, d) for i, d, _h, _p in todo]))
    for doc_id, _doc, h, prev in todo:
        batch.set(col.document(doc_id), safe[doc_id], merge=True)
        written[doc_id] = h
        if prev is None:
            added += 1
        else:
            updated += 1
        pending += 1
        if pending >= 400:               # Firestore batch cap is 500
            batch.commit(); batch = db.batch(); pending = 0
    if pending:
        batch.commit()
    # THE WEBSITE'S TRADES INDEX (2026-11-19). The page no longer listens to all 108 trade
    #   documents - it reads meta/trades_index instead, 3 reads instead of 108 every time a tab
    #   opens or a listener re-attaches. The index only knows what it is told, so every path that
    #   writes a trade says so here, AFTER the real write. It never raises: the trade is already
    #   saved and the page falls back to the collection if the index is missing or stale.
    if todo:
        try:
            from api import trades_index as _tix
            _tix.note(db, uid, [i for i, _d, _h, _p in todo])
        except Exception as _e:
            print('[nt-sync] trades index not updated: %s: %s' % (type(_e).__name__, _e))

    # how many round-trips are still open (position not back to flat) — informational
    open_positions = _count_open(fills)

    now = time.time()
    prev_meta = state.get("last_meta", 0) if isinstance(state, dict) else 0
    # Only touch the Firestore heartbeat doc when something changed or ~every 5 min. Writing
    # it every cycle (20s) would burn ~4k writes/day of the free-tier quota for nothing.
    write_meta = bool(added or updated) or (now - float(prev_meta or 0) > 300)

    state = {"written": written, "last_sync": now,
             "total_trades": len(trades), "fills": len(fills),
             "last_meta": now if write_meta else prev_meta,
             "trace_maps": tstate.get("trace_maps") or {}, "trace_covered": covered}
    try:
        json.dump(state, open(sp, "w", encoding="utf-8"))
    except Exception:
        pass

    # status doc the web subscribes to (meta/nt_sync) so the UI can show last-sync info
    if write_meta:
        # AddOn v2.1 liveness (read here, not every 20s cycle — meta writes are throttled)
        addon_alive_secs, addon_version, addon_accts = _addon_heartbeat(fills_path)
        try:
            db.collection("users").document(uid).collection("meta").document("nt_sync").set({
                "last_sync": now,
                "total_trades": len(trades),
                "fills": len(fills),
                "open_positions": open_positions,
                "last_added": added,
                "last_updated": updated,
                "fills_path": fills_path,
                "file_present": os.path.exists(fills_path),
                "addon_alive_secs": addon_alive_secs,   # age of addon_heartbeat.json (None = missing)
                "addon_version": addon_version,
                "addon_accounts": addon_accts,   # {account: {cash, realized}} for web/mobile-fill recon
                # board 210: fills recovered from the NT8 trace (NinjaTrader dropped them) and live
                #   fills still dropped because no name is known for their contract/account yet
                "trace_fills": tinfo.get("trace_fills", 0),
                "trace_unmapped": tinfo.get("trace_unmapped", 0),
            })
        except Exception as e:
            log(f"  [nt-sync] status write failed: {e}")

    if added or updated:
        log(f"  [nt-sync] {added} new, {updated} updated -> users/{uid}/trades "
            f"({len(trades)} round-trips, {open_positions} open)")
    return {"added": added, "updated": updated, "total": len(trades),
            "open_positions": open_positions, "fills": len(fills),
            "file_present": os.path.exists(fills_path),
            "trace_adopted": tinfo.get("trace_adopted", 0), "trace_unmapped": tinfo.get("trace_unmapped", 0)}


# ---------------------------------------------------------------------------------------------
# NT8 TRACE FALLBACK (board 210, 2026-12-01, MANAGER GO).
#   When NinjaTrader's live Tradovate sign-in token has lapsed, NinjaTrader cannot name a fill's
#   contract (trace: GetContractSymbol1 resp='Expired Access Token', then "Could not find symbol
#   for contract id '4470324'") and silently DROPS the fill: it never reaches NinjaTrader.sqlite,
#   the AddOn never writes it to fills.csv, and the trade never reaches REAL. That lost the
#   11-19 and 11-30 real MNQ trades. NinjaTrader still logs the broker's raw execution report in
#   its trace file, so this reads the trace (READ-ONLY - never logs in, never touches NinjaTrader)
#   and adopts any LIVE execution the AddOn never wrote:
#     * names come from what the AddOn DID write: a trace report whose `name` equals a fills.csv
#       ExecutionId teaches contractId -> instrument (live or sim - contract ids are broker-wide,
#       and the paper box's daily MNQ fills keep it fresh across a roll) and accountId -> account
#       (live reports only). The maps are kept in the sync state so they outlive trace clean-up.
#     * a fill is adopted only once it is TRACE_SETTLE_SECS old (the AddOn writes a fill it CAN
#       name within a second) and only from TRACE_FROM on (everything earlier was checked by hand
#       on 12-01: 11-19 is on REAL from the broker CSV, 11-30 was rebuilt from this same trace).
#     * adopted fills are APPENDED to fills_trace.csv next to fills.csv (same columns, UTC times)
#       so a fill survives NinjaTrader rotating its trace files; fills.csv always wins on the
#       same ExecutionId, and the trade's doc id is the closing ExecutionId either way.
#     * a trade built from a trace fill is written only if REAL has no trade with the same date,
#       symbol, size, entry and exit already (an owner-imported broker CSV), checked once.
# ---------------------------------------------------------------------------------------------
NT_TRACE_DIR = os.environ.get(
    "EDGELOG_NT_TRACE", os.path.expanduser(r"~\Documents\NinjaTrader 8\trace"))
TRACE_FROM = datetime(2026, 12, 1)       # naive UTC; earlier dropped fills were recovered by hand
TRACE_SETTLE_SECS = 180
TRACE_DAYS = 14                          # trace files touched in the last N days are scanned
TRACE_COLS = ["ExecutionId", "Time", "Account", "Instrument", "Action", "Qty", "Price",
              "Commission", "OrderId", "SignalName"]
_TRACE_HDR = _re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d:\d+ \(([^)]*)\) "
                         r"Tradovate\.Adapter\.ProcessExecutionReportEntity data='(\{.*)$")
_TRACE_CACHE = {}                        # path -> ((size, mtime_ns), [reports])


def _trace_path(fills_path):
    return os.path.join(os.path.dirname(fills_path) or ".", "fills_trace.csv")


def parse_trace_text(text):
    """Every Tradovate execution report with execType 'Trade' in one trace file's text, as
    [{label, name, accountId, contractId, ts, action, qty, price, orderId}] - one per `name`
    (NinjaTrader logs each report twice). A block cut off mid-write is skipped."""
    out, seen = [], set()
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        m = _TRACE_HDR.match(lines[i].rstrip("\r"))
        if not m:
            i += 1
            continue
        buf = [m.group(2)]
        j = i + 1
        while not buf[-1].rstrip().endswith("}'") and j < len(lines) and j - i < 80:
            buf.append(lines[j].rstrip("\r"))
            j += 1
        i = j
        body = "\n".join(buf).rstrip()
        if not body.endswith("}'"):
            continue
        try:
            d = json.loads(body[:-1])
        except Exception:
            continue
        if not isinstance(d, dict) or d.get("execType") != "Trade":
            continue
        name = str(d.get("name") or "")
        if not name or name in seen:
            continue
        try:
            ts = datetime.strptime(str(d.get("timestamp"))[:19], "%Y-%m-%dT%H:%M:%S")
            qty = int(d.get("lastQty") or 0)
            price = float(d.get("lastPx") or 0)
        except Exception:
            continue
        if qty <= 0 or price <= 0:
            continue
        seen.add(name)
        out.append({"label": m.group(1), "name": name, "accountId": str(d.get("accountId") or ""),
                    "contractId": str(d.get("contractId") or ""), "ts": ts,
                    "action": str(d.get("action") or "").upper(), "qty": qty, "price": price,
                    "orderId": str(d.get("orderId") or "")})
    return out


def read_trace_reports(trace_dir=None, days=None, now=None):
    """Trade reports from the trace files modified in the last `days` days. Each file is
    re-read only when its size or mtime changed. Best-effort: any problem returns what it has."""
    trace_dir = trace_dir or NT_TRACE_DIR
    days = TRACE_DAYS if days is None else days
    out = []
    if not trace_dir or not os.path.isdir(trace_dir):
        return out
    cutoff = (now or time.time()) - days * 86400
    try:
        names = sorted(n for n in os.listdir(trace_dir) if n.startswith("trace.") and n.endswith(".txt"))
    except Exception:
        return out
    for n in names:
        p = os.path.join(trace_dir, n)
        try:
            st = os.stat(p)
        except Exception:
            continue
        if st.st_mtime < cutoff:
            continue
        key = (st.st_size, st.st_mtime_ns)
        hit = _TRACE_CACHE.get(p)
        if hit and hit[0] == key:
            out.extend(hit[1])
            continue
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except Exception:
            continue
        reps = parse_trace_text(text) if "ProcessExecutionReportEntity" in text else []
        _TRACE_CACHE[p] = (key, reps)
        out.extend(reps)
    return out


def learn_trace_maps(reports, csv_fills, maps=None):
    """contractId -> instrument and accountId -> account, from trace reports the AddOn DID write
    (report name == fills.csv ExecutionId). Live and sim teach contracts; only live teaches the
    account. Returns the (updated) maps dict {'contract': {...}, 'account': {...}}."""
    maps = maps if isinstance(maps, dict) else {}
    cmap = dict(maps.get("contract") or {})
    amap = dict(maps.get("account") or {})
    by_id = {str(f.get("exec_id") or ""): f for f in csv_fills}
    for r in reports:
        f = by_id.get(r["name"])
        if not f:
            continue
        if r["contractId"] and f.get("instrument"):
            cmap[r["contractId"]] = f["instrument"]
        if r["label"] == "Live" and r["accountId"] and f.get("account"):
            amap[r["accountId"]] = f["account"]
    return {"contract": cmap, "account": amap}


def trace_candidates(reports, known_ids, maps, now_utc=None, since=None, settle=None):
    """Live trade reports that no fills file holds yet. Returns (rows, unmapped): rows are
    fills_trace.csv dicts ready to append; unmapped are reports whose contract or account has
    never been seen named (left alone and counted, so the gap stays visible)."""
    now_utc = now_utc or datetime.now(timezone.utc).replace(tzinfo=None)
    since = TRACE_FROM if since is None else since
    settle = TRACE_SETTLE_SECS if settle is None else settle
    cmap = (maps or {}).get("contract") or {}
    amap = (maps or {}).get("account") or {}
    rows, unmapped = [], []
    for r in sorted(reports, key=lambda r: (r["ts"], r["name"])):
        if r["label"] != "Live" or r["name"] in known_ids:
            continue
        if r["ts"] < since or (now_utc - r["ts"]).total_seconds() < settle:
            continue
        inst, acct = cmap.get(r["contractId"]), amap.get(r["accountId"])
        if not inst or not acct or SIM_ACCOUNT_RE.match(acct):
            unmapped.append(r)
            continue
        if r["action"] not in ("BUY", "SELL"):
            continue
        rows.append({"ExecutionId": r["name"], "Time": r["ts"].strftime("%Y-%m-%d %H:%M:%S"),
                     "Account": acct, "Instrument": inst, "Action": r["action"],
                     "Qty": str(r["qty"]), "Price": repr(r["price"]), "Commission": "0",
                     "OrderId": r["orderId"], "SignalName": ""})
    return rows, unmapped


def _append_trace_rows(path, rows):
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TRACE_COLS, lineterminator="\n")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow(r)


def merge_trace_fills(csv_fills, fills_path, state, log=print, trace_dir=None, now_utc=None):
    """csv_fills: parse_fills(fills.csv), ALL accounts. Adopts new dropped live fills from the
    trace into fills_trace.csv, then returns (extra_fills, info): the fills_trace.csv fills that
    fills.csv does not hold (tagged trace=True), and counts for the status doc. Never raises."""
    info = {"trace_adopted": 0, "trace_unmapped": 0, "trace_fills": 0}
    try:
        tpath = _trace_path(fills_path)
        side = parse_fills(tpath)
        known = {str(f.get("exec_id") or "") for f in csv_fills} | {str(f.get("exec_id") or "") for f in side}
        reports = read_trace_reports(trace_dir)
        maps = learn_trace_maps(reports, csv_fills, state.get("trace_maps"))
        state["trace_maps"] = maps
        rows, unmapped = trace_candidates(reports, known, maps, now_utc=now_utc)
        info["trace_unmapped"] = len(unmapped)
        if unmapped:
            log("  [nt-sync] NT8 trace: %d live fill(s) NinjaTrader dropped and no contract/account "
                "name is known for them yet (e.g. %s contract %s)"
                % (len(unmapped), unmapped[0]["ts"], unmapped[0]["contractId"]))
        if rows:
            _append_trace_rows(tpath, rows)
            info["trace_adopted"] = len(rows)
            log("  [nt-sync] NT8 trace: adopted %d live fill(s) NinjaTrader could not name -> %s"
                % (len(rows), tpath))
            side = parse_fills(tpath)
        csv_ids = {str(f.get("exec_id") or "") for f in csv_fills}
        extra = []
        for k, f in enumerate(side):
            if str(f.get("exec_id") or "") in csv_ids:
                continue
            f["_i"] = 1000000 + k
            f["trace"] = True
            extra.append(f)
        info["trace_fills"] = len(extra)
        return extra, info
    except Exception as e:
        log("  [nt-sync] NT8 trace fallback skipped: %s: %s" % (type(e).__name__, e))
        return [], info


def _same_trade(a, b):
    try:
        return (str(a.get("date")) == str(b.get("date")) and str(a.get("symbol")) == str(b.get("symbol"))
                and int(a.get("size") or 0) == int(b.get("size") or 0)
                and round(float(a.get("entry")), 2) == round(float(b.get("entry")), 2)
                and round(float(a.get("exit")), 2) == round(float(b.get("exit")), 2))
    except Exception:
        return False


def trace_trade_covered(col, t):
    """True when REAL already has this trace-built trade under another doc id (e.g. an imported
    broker CSV). One small query on the trade's date. Raises on a read problem - the caller
    then waits for the next cycle rather than risk a duplicate."""
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter as _FF
        q = col.where(filter=_FF("date", "==", t["date"]))
    except ImportError:
        q = col.where("date", "==", t["date"])
    snaps = list(q.stream())
    _note_reads(len(snaps))
    for s in snaps:
        if s.id == t["doc_id"]:
            continue
        d = s.to_dict() or {}
        if _same_trade(d, t):
            return s.id
    return None


def _count_open(fills):
    groups = {}
    for f in fills:
        groups.setdefault((f["account"], f["instrument"]), []).append(f)
    open_n = 0
    for grp in groups.values():
        grp.sort(key=lambda f: (f["dt"], f["_i"]))
        pos = 0
        for f in grp:
            pos += f["qty"] if f["action"] == "BUY" else -f["qty"]
        if pos != 0:
            open_n += 1
    return open_n
