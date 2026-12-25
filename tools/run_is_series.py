"""tools/run_is_series.py -- the IS daily P&L series of a run (owner 12-01, board 214 "Tearsheet migration", decision 4).

The walk-forward series (tools/run_trades_series.py) only covers WF days, so the tearsheet's daily bars were empty over IS.
This replays the run's CROWNED config (best_params) on the IS stretch - the optimize window start to validate.windows.wf_split
- with the run's own cost and warm-up, and keeps the series only when it reproduces the run's own IS figure for that config
(validate.gate_bakeoff.ungated_is: trade count exactly, net within a cent). A run that does not reproduce gets nothing.

Stored at users/<uid>/runs/<id>/series/is (one small doc: daily {d, p, n} in dollars, plus verify), and locally at
C:/EdgeLog/run_series/<id>_is.json. The run doc is read from the PC store (no Firestore read).

    python tools/run_is_series.py 511 555 [--write] [--skip-built]
    python tools/run_is_series.py --all [--write] [--skip-built]   # every validated run in the PC store

Heavy: one backtest per run. Run it after 14:00 MST on the Razer (owner rule 12-02), or on the desktop.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import run_trades_series as T  # noqa: E402
from augur_engine.risk_sizing import trades_id  # noqa: E402

TOOL = "tools/run_is_series.py v4"
# --allow-gap-tape / EDGELOG_LB_ALLOW_GAP_TAPE=1 (board 293, 12-12): an LB replay may use a dated backup that LACKS
# sessions today's master has (default: refused, TBIS 12-04), tried only after every complete tape failed and kept
# only when it reproduces the run's own lockbox figure to the cent - the run validated on that same gappy tape. The
# payload names the sessions (gap_sessions). Never for the forward stretch.
ALLOW_GAP = os.environ.get("EDGELOG_LB_ALLOW_GAP_TAPE") == "1"


def _say(*a):
    print(*a, flush=True)


def store_doc(rid):
    from tools import fs_mirror as M
    con = M.connect()
    try:
        return M.get(con, "runs/%s" % rid)
    finally:
        con.close()


def store_ids():
    from tools import fs_mirror as M
    con = M.connect()
    try:
        rows = M.ls(con, "runs", fields=["validate.wf_ran"], limit=100000)  # -> [(id, data)]
    finally:
        con.close()
    out = []
    for r in rows or []:
        rid = r[0] if isinstance(r, (tuple, list)) else (r.get("id") if isinstance(r, dict) else None)
        try:
            out.append(int(rid))
        except (TypeError, ValueError):
            pass
    return sorted(set(out))


def run_end(doc, eth=False):
    """The last session the run's validate actually SAW (YYYY-MM-DD, or None): the earliest of its date_to /
    date_to_pinned / data.date_to / lockbox end, cut further to the session of data_fp.last_ts when the tape the run loaded
    stopped earlier. The LB / IS replays cut the tape here and the forward starts the day after.
    12-11: #575 has date_to 2026-12-10, but the master it validated on (03:13) ended 2026-12-04 (data_fp hash
    0ff4b1b36a72e79b = today's master cut at 12-04); the 12-07..12-10 sessions filled in later added 3 LB trades
    (242 vs 239) and the LB replay refused on every tape."""
    win = (doc.get("validate") or {}).get("windows") or {}
    lb = win.get("lockbox") or []
    ends = [doc.get("date_to_pinned"), doc.get("date_to"), (doc.get("data") or {}).get("date_to"),
            lb[1] if len(lb) > 1 else None]
    ends = [str(x)[:10] for x in ends if x]
    end = min(ends) if ends else None             # the earliest of them: never replay past any of the run's ends
    lt = (doc.get("data_fp") or {}).get("last_ts")
    if lt:
        try:
            import pandas as pd
            seen = T.session_day(pd.Timestamp(int(lt), unit="s", tz="UTC"), eth)
            end = min(end, seen) if end else seen
        except (TypeError, ValueError):
            pass
    return end


def _edge(doc, day, tz, at="midnight"):
    """A stretch boundary on the replay's clock. On a run whose windows were cut at the ETH session roll
    (validate.windows.cut_rule == 'eth_session_18et') a session dated D runs from 18:00 ET of D-1 to 18:00 ET of D,
    so a stretch ENDING on D ends at 18:00 ET of D (at='end') and one STARTING on D starts at 18:00 ET of D-1
    (at='start'). Otherwise both are midnight of D (end: midnight after D). 12-04: #569 (BTC 24H) lost the trade
    that entered 2019-06-11 06:15 ET, inside the IS session dated 2019-06-11, to a midnight edge."""
    import pandas as pd
    d = str(day)[:10]
    eth = ((doc.get("validate") or {}).get("windows") or {}).get("cut_rule") == "eth_session_18et"
    if eth and at == "end":
        t = pd.Timestamp(d + " 18:00", tz="US/Eastern")
    elif eth and at == "start":
        t = pd.Timestamp(d + " 18:00", tz="US/Eastern") - pd.Timedelta(days=1)
    elif at == "end":
        t = pd.Timestamp(d) + pd.Timedelta(days=1)
    else:
        t = pd.Timestamp(d)
    if t.tzinfo is None:
        return t.tz_localize(tz) if tz is not None else t
    return t.tz_convert(tz) if tz is not None else t.tz_convert("US/Eastern").tz_localize(None)


def build_is(doc, log=_say):
    """-> payload dict, or raises T.Refused(why)."""
    import pandas as pd
    from tools import backfill_wf_oos as B
    from augur_engine.strategies import load_strategy
    from augur_engine.data import find_master
    V = doc.get("validate") or {}
    G = V.get("gate_bakeoff") or {}
    U = G.get("ungated_is") or {}
    if U.get("num_trades") is None or U.get("total_pnl") is None:
        raise T.Refused("no gate_bakeoff.ungated_is on the run - nothing to check an IS replay against")
    win = V.get("windows") or {}
    if not win.get("wf_split"):
        raise T.Refused("no validate.windows.wf_split")
    bp = doc.get("best_params")
    if not isinstance(bp, dict) or not bp:
        raise T.Refused("no best_params on the run")
    plan, reason = B.rebuild_plan(doc)
    if reason:
        raise T.Refused(reason)
    plan.setdefault("timestamp", doc.get("timestamp"))
    mult = float(doc.get("multiplier") or 0.0)
    if mult <= 0:
        raise T.Refused("no multiplier on the doc")
    mod = load_strategy(plan["strategy"])
    master = find_master(plan["instrument"], plan["timeframe"], plan["session"], plan["source"])
    if master is None:
        raise T.Refused("no master for %s %s %s %s" % (plan["instrument"], plan["timeframe"], plan["session"], plan["source"]))
    eth = str(plan["session"]).lower() == "eth"
    want_n, want_p = int(U["num_trades"]), float(U["total_pnl"])
    primary = plan.get("warm_days")
    if primary is None:
        primary = 300 if str(plan.get("timestamp") or "")[:10] >= T.WARM_STARTS_FROM else 0
    primary = int(primary or 0)
    tried = []
    for kind, path in T.candidate_tapes(master, None):
        from augur_engine.data import load_master_arrays
        try:
            arrays = load_master_arrays(dict(master, filename=os.path.abspath(path)),
                                        date_from=plan["date_from"], date_to=plan["date_to"])
        except Exception as e:
            tried.append("%s: load failed %s" % (kind, e))
            continue
        idx = pd.DatetimeIndex(arrays["index"])
        n = len(arrays["close"])
        sp = pd.Timestamp(win["wf_split"])
        if idx.tz is not None and sp.tzinfo is None:
            sp = sp.tz_localize(idx.tz)
        ws = int(idx.searchsorted(sp))
        if not (0 < ws < n):
            tried.append("%s: wf_split outside the tape" % kind)
            continue
        # EXACT first: ungated_is is ml_gate's slice of the validate's own whole-window backtest
        #   (engine.run_backtest, cold, the optimize start to the run's date_to - LB included), a trade
        #   counted in IS when it ENTERS before the gate's WF edge (gate_bakeoff.wf_range[0], else wf_split).
        attempts = []
        try:
            from augur_engine.engine import run_backtest as _RB
            o0 = (win.get("optimize") or [plan["date_from"]])[0]
            dto = run_end(doc, eth) or plan["date_to"]      # the run's own end, not the tape's (12-11 #575)
            m2 = dict(master, filename=os.path.abspath(path))
            T.fresh_plans()           # this run's own settings pick the signal method, not an earlier run's
            fa = load_master_arrays(m2, date_from=o0, date_to=dto)
            with T.one_method(T.method_settings(mod, fa, doc, bp)):
                full = _RB(plan["strategy"], instrument=plan["instrument"], timeframe=plan["timeframe"],
                           session=plan["session"], source=plan["source"], master=m2, params=dict(bp),
                           cost_pts=plan["cost_pts"], date_from=o0, date_to=dto, return_trades=True)
            fidx = pd.DatetimeIndex(fa["index"])
            # ml_gate's IS edge is wf_from = the FIRST WF fold's start BAR (validate.wf_oos.folds[0].a, a bar
            #   index into this same optimize-window array), not the wf_range date, which drops its time of day
            #   (12-04: #569 BTC 24H, fold 1 starts 2019-06-11 19:10 ET; a midnight edge lost a 06:15 trade).
            wf0 = (G.get("wf_range") or [win["wf_split"]])[0]
            fa0 = (((V.get("wf_oos") or {}).get("folds") or [{}])[0] or {}).get("a")
            if isinstance(fa0, int) and 0 < fa0 < len(fidx):
                fe = int(fa0)
            else:
                fe = int(fidx.searchsorted(_edge(doc, wf0, fidx.tz)))
            ftr = sorted([t for t in ((full or {}).get("trades") or []) if len(t) >= 3], key=lambda t: int(t[0]))
            attempts.append(("engine whole window, cold", "cold", fidx, len(fidx), [t for t in ftr if int(t[0]) < fe]))
        except Exception as e:
            tried.append("%s: engine backtest failed %s: %s" % (kind, type(e).__name__, str(e)[:120]))
        # fallback: the series tool's evaluator on the optimize window, sliced by entry, then cut at wf_split
        hit = bool(attempts) and len(attempts[0][4]) == want_n and \
            abs(sum(float(t[2]) for t in attempts[0][4]) - want_p) * mult <= 0.01
        for wd in ([] if hit else [primary, 0 if primary else 300]):
            ev = T._evaluator(mod, arrays, plan["cost_pts"], wd)
            if ev is None:
                continue
            for how, b in (("entry < wf_split", n), ("cut at wf_split", ws)):
                om = ev(0, b, dict(bp), keep_trades=True, warm=True) if wd else ev(0, b, dict(bp), keep_trades=True)
                attempts.append(("%s, %s" % (("warm %d" % wd) if wd else "cold", how), ("warm %d" % wd) if wd else "cold",
                                 idx, n, [t for t in list((om or {}).get("trades") or []) if int(t[0]) < ws]))
                if attempts[-1][4] and len(attempts[-1][4]) == want_n:
                    break
        for how, arm, aidx, an, cand in attempts:
            got = sum(float(t[2]) for t in cand)
            log("  %s tape, %s: %d trades $%.3f | run %d trades $%.3f" % (kind, how, len(cand), got * mult,
                                                                        want_n, want_p * mult))
            if len(cand) != want_n or abs(got - want_p) * mult > 0.01:
                continue
            tl, idx, n, wd = cand, aidx, an, (0 if arm == "cold" else int(arm.split()[1]))
            days, usd = [], []
            for t in tl:
                xt = pd.Timestamp(idx[min(int(t[1]), n - 1)])
                days.append(T.session_day(xt, eth))
                usd.append(float(t[2]) * mult)
            f0 = days[0] if days else str(idx[0].date())
            f1 = max(str((sp - pd.Timedelta(days=1)).date()), max(days) if days else "")
            daily = T.daily_from_trades(days, usd, min(f0, f1), f1)
            return {"v": 1, "run": int(doc.get("id")), "tool": TOOL,
                    "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "what": "crowned config (best_params) on IS, the optimize start to wf_split",
                    "tape": None if kind == "today" else path, "arm": ("warm %d" % wd) if wd else "cold",
                    "mult": mult, "from": daily["d"][0] if daily["d"] else None, "to": daily["d"][-1] if daily["d"] else None,
                    "n_trades": len(tl),
                    "verify": {"against": "validate.gate_bakeoff.ungated_is", "trades": want_n,
                               "replay_usd": round(got * mult, 2), "doc_usd": round(want_p * mult, 2)},
                    "daily": daily}
        tried.append("%s (%s): replay did not reproduce ungated_is" % (kind, path))
    raise T.Refused("no tape reproduces the IS figure | " + " | ".join(tried[-4:]))


def window_g(doc, s):
    """Ruling g (MANAGER 12-04, board 249 audit): the stretches are ET calendar days that never share a day. LB = trades
    ENTERED from the day after lockbox_from (the WF range ends on that day) to date_to; forward = trades entered after
    date_to. The replay itself is still checked against the run's own lockbox first; this only sets the reported
    window. Trades entered before day 1 are dropped and counted in s['window']."""
    import datetime as _d
    from zoneinfo import ZoneInfo
    V = doc.get("validate") or {}
    G = V.get("gate_bakeoff") or {}
    lb0 = str(G.get("lockbox_from") or ((V.get("windows") or {}).get("lockbox") or [""])[0])[:10]
    dto = str(s.get("run_end") or doc.get("date_to") or (doc.get("data") or {}).get("date_to") or s.get("to") or "")[:10]
    one = _d.timedelta(days=1)
    if s.get("stretch") == "lb":
        first, last = _d.date.fromisoformat(lb0) + one, dto
    else:
        first, last = _d.date.fromisoformat(dto) + one, s.get("to") or dto
    et = ZoneInfo("US/Eastern")
    t = s["trades"]
    keep = [i for i, e in enumerate(t["e"]) if _d.datetime.fromtimestamp(int(e), et).date() >= first]
    dropped = len(t["e"]) - len(keep)
    usd_drop = sum(float(t["p"][i]) for i in range(len(t["e"])) if i not in set(keep)) * float(s.get("mult") or 1)
    s["trades"] = {k: [v[i] for i in keep] for k, v in t.items()}
    T2 = s["trades"]
    last = max([str(last)] + list(T2["d"]))
    s["daily"] = T.daily_from_trades(T2["d"], [float(x) * float(s.get("mult") or 1) for x in T2["p"]], str(first), last)
    s["from"], s["to"] = s["daily"]["d"][0] if s["daily"]["d"] else str(first), s["daily"]["d"][-1] if s["daily"]["d"] else last
    s["n_trades"] = len(keep)
    if "trades_id" in s:
        s["trades_id"] = trades_id(T2)       # the name of the list as it is saved, not of the replay before the filter
    if "risk_n" in s:
        s["risk_n"] = sum(1 for r in T2.get("r") or [] if r is not None)
        if not s["risk_n"]:
            s["risk_src"] = None
    s["window"] = {"rule": "g", "first_day": str(first), "entered_before_dropped": dropped,
                   "dropped_usd": round(usd_drop, 2)}
    return s


def build_fwd(doc, log=_say):
    """FORWARD series (board 249): the same crowned-config replay as build_lb, run to the end of the tape. Its LB
    slice must still reproduce ungated_lockbox (count exactly; net within a cent, the trade the run's date_to cut
    short excepted), then the forward series = trades entering after date_to. A trade still open on the tape's
    last bar is left out (its exit is not known)."""
    # The LB check inside the forward replay compares only the trade COUNT when a lockbox trade is cut by date_to, so
    #   forward is built only when the plain LB replay verifies to the cent first (12-04: #442 LB refused, Fwd passed).
    try:
        build_lb(doc, lambda *a: None)
    except T.Refused as e:
        raise T.Refused("the LB replay does not verify, so no forward is built: %s" % str(e)[:200])
    return build_lb(doc, log, fwd=True)


def stops_by_trade(trades, risks):
    """{(entry_bar, exit_bar): [risk, ...]} in trade order. Keyed on BOTH bars, a list per key: a file whose legs can
    fill on the same bar (DISC_OPENLONGS: CBU and ENGU at 09:31) used to collapse to one entry-bar key, so the later
    leg's stop was handed to both (board 249, 12-11)."""
    out = {}
    for t, r in zip(trades, risks):
        out.setdefault((int(t[0]), int(t[1])), []).append(r)
    return out


def take_stop(rmap, t):
    """The next unused stop for engine trade `t` (same entry and exit bar, in order), else None."""
    q = rmap.get((int(t[0]), int(t[1])))
    return q.pop(0) if q else None


def build_lb(doc, log=_say, fwd=False):
    """LB series (board 249, owner 12-04: every result in Fixed position AND Fixed 1% risk): the crowned config's
    trades that ENTER on or after the lockbox start, from the validate's own whole-window engine backtest, checked
    against gate_bakeoff.ungated_lockbox (count exactly, net within a cent), each with its stop (risk points, from
    the strategy's return_levels, matched by entry bar) so the page can size it. -> payload, or raises T.Refused."""
    import pandas as pd
    from tools import backfill_wf_oos as B
    from augur_engine.strategies import load_strategy
    from augur_engine.data import find_master, load_master_arrays
    from augur_engine.engine import run_backtest as _RB
    V = doc.get("validate") or {}
    G = V.get("gate_bakeoff") or {}
    U = G.get("ungated_lockbox") or {}
    if U.get("num_trades") is None or U.get("total_pnl") is None:
        raise T.Refused("no gate_bakeoff.ungated_lockbox on the run - nothing to check an LB replay against")
    win = V.get("windows") or {}
    lb0 = G.get("lockbox_from") or (win.get("lockbox") or [None])[0]
    if not lb0:
        raise T.Refused("no lockbox start on the run")
    bp = doc.get("best_params")
    if not isinstance(bp, dict) or not bp:
        raise T.Refused("no best_params on the run")
    plan, reason = B.rebuild_plan(doc)
    if reason:
        raise T.Refused(reason)
    mult = float(doc.get("multiplier") or 0.0)
    if mult <= 0:
        raise T.Refused("no multiplier on the doc")
    mod = load_strategy(plan["strategy"])
    master = find_master(plan["instrument"], plan["timeframe"], plan["session"], plan["source"])
    if master is None:
        raise T.Refused("no master for %s %s %s %s" % (plan["instrument"], plan["timeframe"], plan["session"], plan["source"]))
    eth = str(plan["session"]).lower() == "eth"
    want_n, want_p = int(U["num_trades"]), float(U["total_pnl"])
    o0 = (win.get("optimize") or [plan["date_from"]])[0]
    dto = run_end(doc, eth) or plan["date_to"]    # LB cut / forward start = the last session the run SAW (12-11 #575)
    tried = []
    ends = []                 # fwd: tapes that stop by the run's date_to (e.g. the Bitstamp BTC masters end 2026-06-30)
    today_days = None
    gap_of = {}               # backup path -> sessions of the stretch it lacks (today's master has them)
    today_read = None         # (today's LB trade count, entry dates) for the refusal's diagnosis
    cands = list(T.candidate_tapes(master, None))
    ci = 0
    while ci < len(cands):
        kind, path = cands[ci]
        ci += 1
        m2 = dict(master, filename=os.path.abspath(path))
        try:
            if kind != "today" and path not in gap_of:
                if today_days is None:
                    ta = load_master_arrays(master, date_from=lb0, date_to=(None if fwd else dto))
                    today_days = set(pd.DatetimeIndex(ta["index"]).date)
                ba = load_master_arrays(m2, date_from=lb0, date_to=(None if fwd else dto))
                gone = sorted(today_days - set(pd.DatetimeIndex(ba["index"]).date))
                if gone:
                    gap_of[path] = [str(g) for g in gone]
                    tried.append("%s (%s): tape lacks %d session(s) of the stretch, e.g. %s" % (
                        kind, path, len(gone), ", ".join(str(g) for g in gone[:3])))
                    if ALLOW_GAP and not fwd:
                        cands.append(("gap backup", path))      # after every complete tape
                    continue
            T.fresh_plans()           # this run's own settings pick the signal method, not an earlier run's
            fa = load_master_arrays(m2, date_from=o0, date_to=(None if fwd else dto))
            ask = T.method_settings(mod, fa, doc, bp)
            with T.one_method(ask):
                full = _RB(plan["strategy"], instrument=plan["instrument"], timeframe=plan["timeframe"],
                           session=plan["session"], source=plan["source"], master=m2, params=dict(bp),
                           cost_pts=plan["cost_pts"], date_from=o0, date_to=(None if fwd else dto), return_trades=True)
        except Exception as e:
            tried.append("%s: engine backtest failed %s: %s" % (kind, type(e).__name__, str(e)[:120]))
            continue
        idx = pd.DatetimeIndex(fa["index"])
        n = len(idx)
        edge = _edge(doc, lb0, idx.tz)          # ml_gate: lockbox_from as a date, midnight (v64.69)
        le = int(idx.searchsorted(edge))
        cut = _edge(doc, dto, idx.tz, "end")
        fe = int(idx.searchsorted(cut)) if fwd else n
        if fwd and fe >= n:
            tried.append("%s (%s): tape ends by the run's date_to - no forward bars" % (kind, path))
            ends.append(str(idx[n - 1].date()) if n else "?")
            continue
        raw = [t for t in ((full or {}).get("trades") or []) if len(t) >= 3]
        sizes = (full or {}).get("trade_sizes")
        sizes = sizes if isinstance(sizes, list) and len(sizes) == len(raw) else None
        lbk = sorted([k for k, t in enumerate(raw) if le <= int(t[0]) < fe], key=lambda k: int(raw[k][0]))
        cutk = [k for k in lbk if int(raw[k][1]) >= fe]          # fwd only: LB trades the run's date_to closed early
        got = sum(float(raw[k][2]) for k in lbk if k not in cutk)
        wantp = want_p if not cutk else None
        log("  %s tape, engine whole window%s, entry >= %s: %d trades $%.3f | run %d trades $%.3f%s" % (
            kind, " to tape end" if fwd else "", str(lb0)[:10], len(lbk), got * mult, want_n, want_p * mult,
            (" (%d cut by date_to, net not compared)" % len(cutk)) if cutk else ""))
        if kind == "today":
            today_read = (len(lbk), [str(pd.Timestamp(idx[min(int(raw[k][0]), n - 1)]).date()) for k in lbk])
        if len(lbk) != want_n or (wantp is not None and abs(got - wantp) * mult > 0.01):
            tried.append("%s (%s): replay did not reproduce ungated_lockbox" % (kind, path))
            continue
        n_open = 0
        if fwd:
            keep = sorted([k for k, t in enumerate(raw) if int(t[0]) >= fe], key=lambda k: int(raw[k][0]))
            n_open = sum(1 for k in keep if int(raw[k][1]) >= n - 1)
            keep = [k for k in keep if int(raw[k][1]) < n - 1]
            edge = idx[fe]
            lb_days = max(1.0, (cut - pd.Timestamp(idx[le])).days)
            exp = want_n / lb_days * max(0.0, (pd.Timestamp(idx[n - 1]) - cut).days)
            if len(keep) + n_open == 0 and exp >= 5:
                raise T.Refused("0 forward trades where the LB pace says ~%d: the strategy's own inputs likely end at "
                                "date_to (a pinned side panel?) - not a real flat stretch" % round(exp))
        else:
            keep = lbk
        # stops: the strategy's own return_levels on the SAME bars and params, matched to the engine trades by entry bar
        rmap, rsrc, zmap = {}, None, {}
        if T._wants_levels(mod):
            try:
                pa = T.planned(mod, fa, ask)     # the levels rows on the prices the trades ran on
                with T.one_method(ask):          # an evaluator asks once more when the plan is raw
                    ev = T._evaluator(mod, pa, plan["cost_pts"], 0)
                om = ev(0, n, dict(bp, return_levels=True), keep_trades=True) if ev is not None else None
                tl = list((om or {}).get("trades") or [])
                rk = T.risk_from_levels((om or {}).get("levels"), len(tl), [t[0] for t in tl])
                # board 293: a file that reports its own size only with return_levels (TTM's 1.5x tilt) - read it here,
                # before the stops: a refused stop must not cost the size
                zs = (om or {}).get("trade_sizes")
                if sizes is None and isinstance(zs, list) and len(zs) == len(tl):
                    zmap = stops_by_trade(tl, zs)
                basis = T.stop_basis(mod, fa, log, params=ask, seen=pa)
                why = T.same_prices(((full or {}).get("_meta") or {}).get("roll_stamp"), basis)
                if why:
                    raise ValueError(why)
                rk, bad = T.real_risks((om or {}).get("levels"), tl, rk, basis)
                if bad:
                    log("  %d stop(s) left out: they do not tie to their trade's entry bar on real prices" % bad)
                if rk:
                    rmap = stops_by_trade(tl, rk)
                    rsrc = "stop"
            except Exception as e:
                log("  stops not read: %s: %s" % (type(e).__name__, str(e)[:160]))
        E, X, P, Z, R, D = [], [], [], [], [], []
        for k in keep:
            t = raw[k]
            et, xt = pd.Timestamp(idx[min(int(t[0]), n - 1)]), pd.Timestamp(idx[min(int(t[1]), n - 1)])
            E.append(int(et.timestamp()))
            X.append(int(xt.timestamp()))
            P.append(round(float(t[2]), 6))
            zk = take_stop(zmap, t) if zmap else None
            Z.append(float(sizes[k]) if sizes and sizes[k] else (float(zk) if zk else 1))
            R.append(take_stop(rmap, t))
            D.append(T.session_day(xt, eth))
        days_from = str(edge.date())
        f1 = max([str(pd.Timestamp(idx[n - 1] if fwd else dto).date())] + D)
        daily = T.daily_from_trades(D, [p * mult for p in P], days_from, f1)
        n_r = sum(1 for r in R if r is not None)
        gap_note = ({"gap_sessions": gap_of[path],
                     "gap_note": "the run's own tape lacked these sessions (today's master has them); this tape "
                                 "reproduces the run's lockbox to the cent"} if kind == "gap backup" else {})
        return window_g(doc, dict(gap_note, **{"v": 1, "run": int(doc.get("id")), "tool": TOOL, "stretch": "fwd" if fwd else "lb",
                "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "what": ("crowned config (best_params) after the run's date_to, to the tape's last bar (open trades left out)"
                         if fwd else "crowned config (best_params) on LB: trades entering on or after the lockbox start"),
                "open_left_out": n_open, "tape_end": str(idx[n - 1]), "run_end": str(dto)[:10],
                "tape": None if kind == "today" else path, "arm": "cold", "mult": mult, "cost_pts": plan["cost_pts"],
                "from": daily["d"][0] if daily["d"] else None, "to": daily["d"][-1] if daily["d"] else None,
                "n_trades": len(keep), "risk_src": rsrc if n_r else None, "risk_n": n_r,
                "verify": {"against": "validate.gate_bakeoff.ungated_lockbox", "trades": want_n,
                           "replay_usd": round(got * mult, 2), "doc_usd": round(want_p * mult, 2),
                           "cut_by_date_to": len(cutk)},
                "trades": {"e": E, "x": X, "p": P, "z": Z, "r": R, "d": D},
                "trades_id": trades_id({"e": E, "x": X, "p": P, "z": Z, "r": R}),
                "sizing": {"max_contracts_cap": 10.0, "micro": 0.1},
                "daily": daily}))
    if fwd and ends and len(ends) == len(tried):
        raise T.Refused("price data ends %s, at the run's end date: no forward bars to replay yet" % max(ends))
    diag = gap_diagnosis(gap_of, today_read, want_n, master, ALLOW_GAP and not fwd)
    raise T.Refused("no tape reproduces the LB figure%s%s | " % (" with forward bars" if fwd else "", diag)
                    + " | ".join(tried[-4:]))


def gap_diagnosis(gap_of, today_read, want_n, master, tried_gap):
    """' - <why>' for an LB refusal where dated backups lack sessions today's master has (board 293, 12-12: NOISE
    #362 / #344 and the ENGU-Q 1m ETH runs; every backup lacks 2026-06-19 (+ 07-03 / 06-07) - the sessions were filled
    into the master after those copies, so the run's own tape most likely lacked them too). '' when no backup did."""
    if not gap_of:
        return ""
    common = sorted(set.intersection(*[set(v) for v in gap_of.values()]))
    miss = common or sorted(set().union(*[set(v) for v in gap_of.values()]))
    out = " - session(s) %s: on today's master (%s) but on %s of the %d dated backup(s)" % (
        ", ".join(miss[:6]), master.get("filename"), "none" if common else "not all", len(gap_of))
    hit = None
    if today_read is not None:
        n_today, days = today_read
        hit = sum(1 for d in days if d in set(miss))
        out += "; today's master gives %d LB trades vs the run's %d (%d enter on those sessions)" % (n_today, want_n,
                                                                                                    hit)
        if hit == 0 and n_today != want_n:
            # 12-12: #335 149 vs 128, #362 252 vs 251 with no trade on the gap sessions - the gap is not the cause;
            #   the LB replays TODAY's code, so a strategy file changed since the run (or data inside the stretch) is
            return out + ("; the gap does not explain the difference - the LB replay runs today's code, so the "
                          "strategy file or bars inside the stretch changed since the run (a pinned LB replay would be "
                          "needed)")
    if tried_gap:
        out += "; no gappy backup reproduces the run either"
    else:
        out += ("; the run's own tape likely lacked them - rerun with --allow-gap-tape to try the backups without "
                "them (kept only if one reproduces the run's lockbox to the cent)")
    return out


def publish(db, rid, payload, log=_say, doc_name="is"):
    T._run_ref(db, rid).collection("series").document(doc_name).set(payload)
    try:
        from tools import fs_mirror as M
        M.record("runs/%s/series/%s" % (rid, doc_name), payload)
    except Exception:
        pass
    log("  published users/<uid>/runs/%s/series/%s" % (rid, doc_name))
    if doc_name in ("is", "lb", "fwd"):   # a built series retires any earlier refusal note (12-04 audit: 566-571 kept stale notes)
        try:
            T._run_ref(db, rid).collection("series").document(doc_name + "_status").delete()
            from tools import fs_mirror as M
            con = M.connect()
            try:
                M.record_many(con, [("runs/%s/series/%s_status" % (rid, doc_name), "delete", None)])
            finally:
                con.close()
        except Exception as e:
            log("  old status not removed: %s" % e)


def _why(db, rid, st, reason):
    """series/<stretch>_status = why this stretch has no series (the Sizing card shows it on its dash)."""
    if db is None:
        return
    try:      # a refused stretch has no valid series: take down one an earlier build left (e.g. on a gappy backup tape)
        T._run_ref(db, rid).collection("series").document(st).delete()
        from tools import fs_mirror as M
        con = M.connect()
        try:
            M.record_many(con, [("runs/%s/series/%s" % (rid, st), "delete", None)])
        finally:
            con.close()
    except Exception as e:
        _say("  old series not removed: %s" % e)
    try:
        publish(db, rid, {"v": 1, "stretch": st, "reason": str(reason)[:300], "tool": TOOL,
                          "at": dt.datetime.now(dt.timezone.utc).isoformat()}, doc_name="%s_status" % st)
    except Exception as e:
        _say("  status not written: %s" % e)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run_is_series.py")
    ap.add_argument("runs", nargs="*", type=int)
    ap.add_argument("--all", action="store_true", help="every validated run in the PC store, newest first")
    ap.add_argument("--write", action="store_true", help="publish to Firestore (default: local json only)")
    ap.add_argument("--skip-built", action="store_true", help="skip runs whose local <id>_<stretch>.json exists")
    ap.add_argument("--allow-gap-tape", action="store_true",
                    help="LB: also try dated backups lacking sessions today's master has (kept only if one reproduces "
                         "the run's lockbox to the cent; the payload names the sessions)")
    ap.add_argument("--stretch", choices=["is", "lb", "fwd", "both", "lbfwd"], default="is",
                    help="is = IS days (series/is); lb = LB trades with stops (series/lb, board 249); fwd = after date_to (series/fwd); both = is+lb; lbfwd = lb+fwd")
    a = ap.parse_args(argv)
    global ALLOW_GAP
    ALLOW_GAP = ALLOW_GAP or a.allow_gap_tape
    T._setup_data_env()
    runs = list(a.runs)
    if a.all:
        runs += [r for r in sorted(store_ids(), reverse=True) if r not in runs]
    db = T._db() if a.write else None
    os.makedirs(T.OUT_DIR, exist_ok=True)
    stretches = {"both": ["is", "lb"], "lbfwd": ["lb", "fwd"]}.get(a.stretch, [a.stretch])
    need = {"is": "ungated_is", "lb": "ungated_lockbox", "fwd": "ungated_lockbox"}
    build = {"is": build_is, "lb": build_lb, "fwd": build_fwd}
    tally = {st: {"built": [], "refused": {}, "skipped": [], "failed": {}} for st in stretches}
    for rid in runs:
        doc = None
        for st in stretches:
            ty = tally[st]
            p = os.path.join(T.OUT_DIR, "%s_%s.json" % (rid, st))
            if a.skip_built and os.path.exists(p):
                ty["skipped"].append(rid)
                continue
            if doc is None:
                doc = store_doc(rid) or {}
                doc.setdefault("id", rid)
            if not doc.get("validate"):
                ty["refused"][rid] = "not in the PC store"
                continue
            if not ((doc.get("validate") or {}).get("gate_bakeoff") or {}).get(need[st]):
                ty["skipped"].append(rid)
                continue
            t0 = time.time()
            _say("#%s [%s] %s %s %s" % (rid, st, doc.get("strategy"), doc.get("instrument"), doc.get("timeframe")))
            try:
                pay = build[st](doc)
            except T.Refused as e:
                _say("  REFUSED: %s" % e)
                ty["refused"][rid] = str(e)[:300]
                _why(db, rid, st, str(e))
                continue
            except Exception as e:
                _say("  FAILED %s: %s" % (type(e).__name__, e))
                ty["failed"][rid] = "%s: %s" % (type(e).__name__, e)
                _why(db, rid, st, ("source file missing: %s" % e) if isinstance(e, FileNotFoundError)
                     else "%s: %s" % (type(e).__name__, e))
                continue
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(pay, f, separators=(",", ":"))
            os.replace(p + ".tmp", p)
            _say("  VERIFIED %d trades $%.2f, %d days%s, %.0f s" % (
                pay["n_trades"], pay["verify"]["replay_usd"], len(pay["daily"]["d"]),
                (", %d with a stop" % pay.get("risk_n", 0)) if st in ("lb", "fwd") else "", time.time() - t0))
            if db is not None:
                publish(db, rid, pay, doc_name=st)
                if st == "lb":            # board 293: the lockbox joins the "Size it can carry" read
                    T.post_sizing(rid, db)
            ty["built"].append(rid)
    for st in stretches:
        ty = tally[st]
        _say("%sDONE built %d refused %d failed %d skipped %d" % (st.upper(), len(ty["built"]), len(ty["refused"]),
                                                                 len(ty["failed"]), len(ty["skipped"])))
        json.dump(ty, open(os.path.join(T.OUT_DIR, "_%s_result.json" % st), "w", encoding="utf-8"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
