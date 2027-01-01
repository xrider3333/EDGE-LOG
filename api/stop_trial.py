"""STOPTEST (board 460, 2026-12-31): proves the stop watch on the real tape with one paper share.

WHY. The stop watch (api/order_speed.py StopWatch, api/qqq_exec.py _stop_watch_step) has been on
since 2026-12-18 and no stop was touched since, so it has never sent an order. This trial buys ONE
QQQ share on Webull PAPER, puts the stop STOP_AWAY below the fill, and lets the same live tape, the
same watch, the same wake and the same gateway sell it; then the same once as a short.

ONLY ON PAPER. begin and every send ask the adapter's effective mode; anything but PAPER sends
nothing. (With real money the gateway refuses the leg as well: it is never in live_legs.)

STARTED BY A FILE: <OUT_DIR>/STOP_TRIAL holding today's date (YYYY-MM-DD). Without it, or with any
other date, nothing here runs. Remove the file to stop: an open share is then sold at the next pass.

KILL DRILL (2027-01-01): the same file with "YYYY-MM-DD KILL" buys one paper share, once, in a bar that
starts 15:35 to 15:45, without a stop, and waits for the KILL file. With KILL the trial sells NOTHING:
the book's own kill sale (kill_from_broker) has to, and only that counts as proven. Without a KILL
file it sells its share itself 210 s after the bar's start, as always.

NEVER IN THE WAY OF A STRATEGY
  * starts only when no strategy holds, sends, re-sends or awaits anything, 10:00 to 15:20;
  * lives inside ONE 5-minute bar: opens 20 to 60 s after a bar's close and is sold at the latest
    210 s after it, so it is flat a minute before the next bar on which ORB or NOISE can act.
    Only a refusal or a missing answer of Webull can make it longer: a refused sale is sent again
    with a growing gap, never in the last 60 or first 20 s of a bar (SELL_FROM_S, SELL_TO_S);
  * sends a sale again only after Webull's own position still shows the share;
  * with the KILL file it sends at most in the first KILL_OWN_S seconds, then leaves the share to
    the book's own kill sale (kill_from_broker) until that has read Webull flat;
  * does nothing outside regular hours (the after-hours sale has the share then) and starts nothing
    in the last 40 minutes of a session, half days included;
  * asks and sends nothing while the book is quiet (the seconds around a bar's close);
  * its share is the leg STOPTEST in the gateway's books: the gateway clamps a close to what that
    leg holds, so it can never sell a strategy's share;
  * no lot in state["legs"], no row in orders.csv / trades.csv / broker_orders.csv: its own record is
    <OUT_DIR>/stop_trial.csv.

ENDS ITSELF: MAX_TRIES tries a day; once both sides are proven, or from 15:31, one look at Webull
that nothing is left over (a phone note if it is). It never ends while an order of its own has no
final answer from Webull, and sells a share that turns up after the end. A share left by any fault is also seen by the
book's own reconcile and by its after-hours sell, like any strategy's."""
import os
import time
from datetime import timedelta

from . import webull_orders

LEG = "STOPTEST"
STOP_AWAY = 0.10
MAX_TRIES = 4
TELL_AFTER, GAP_MAX_S = 3, 60.0          # refused sales: a phone note, the longest gap
ASK_FAST_S, ASK_EVERY_S = 30.0, 30.0     # no answer: ask at every pass, later only this often
SELL_FROM_S, SELL_TO_S = 20.0, 240.0
KILL_OWN_S, KILL_AFTER_S, LOOK_EVERY_S = 15.0, 30.0, 10.0
MIN_LEFT = timedelta(minutes=40)
FILL_WAIT_S = 20.0
START_AT, LAST_START, END_AT, CHECK_AT = "10:00", "15:20", "15:30", "15:31"
OPEN_FROM_S, OPEN_TO_S, OUT_BY_S = 20.0, 60.0, 210.0
DRILL_AT, DRILL_LAST, DRILL_LEFT = "15:35", "15:50", timedelta(minutes=9)
PROVEN_S = 1.0
COLS = ["ts_et", "try", "side", "result", "entry_px", "stop_px", "touch_px", "touch_to_send_s",
        "touch_to_ack_s", "exit_px", "why", "open_id", "close_id"]


def _qe():
    from . import qqq_exec
    return qqq_exec


def wanted(out_dir, day):
    """True when the start file holds this day's date. Never raises."""
    try:
        with open(os.path.join(out_dir, "STOP_TRIAL"), encoding="utf-8-sig") as f:
            return f.read(32).strip() == day
    except (OSError, UnicodeDecodeError):
        return False


def _bar_pos(nowdt):
    """Seconds since the last 5-minute close, on the tick's own New York clock."""
    return nowdt.minute % 5 * 60 + nowdt.second


def _t(state, day):
    t = state.get("stop_trial")
    if not isinstance(t, dict) or (t.get("day") != day and not t.get("lot")):
        t = state["stop_trial"] = {"day": day, "tries": 0, "proven": [], "lot": None, "ended": False}
    return t


def _qty(book, leg=LEG):
    p = (book or {}).get(leg) or {}
    return int(round(float(p.get("qty", 0) or 0)))


def _undecided(adapter):
    """True while an order of the test has no final answer from Webull (accepted counts as none):
    it may still fill or be rejected, so nothing is sold, repeated or ended on it."""
    if _qe()._send_inflight_future() is not None:
        return True
    parts = adapter._state.get("order_parts") or {}
    return any(c == "unreadable" or (parts.get(c) or {}).get("leg") == LEG
               for c in adapter._unanswered_orders(adapter._state))


def _ask(adapter, lot, sid, log):
    """Webull's fill price of one test order, or None; its answer goes into the books. Every pass
    at first, every ASK_EVERY_S once it has kept silent for ASK_FAST_S: one look can take 4 s."""
    wall = time.time()
    if wall - lot["at"] > ASK_FAST_S and wall - float(lot.get("asked") or 0) < ASK_EVERY_S:
        return None
    lot["asked"] = wall
    return _qe()._query_broker_fill(adapter, sid, log=log, outcome={})[0]


def _clear(state, adapter):
    """None when no strategy holds, sends or awaits anything, else what stands in the way."""
    qe = _qe()
    if state.get("legs"):
        return "a strategy holds a position"
    for key in ("_broker_resend", "_broker_fill_capture"):
        if state.get(key):
            return f"{key} is not empty"
    if state.get("breaker_tripped") or state.get("_broker_lease_ok") is False:
        return "entries are blocked"
    if qe._send_inflight_future() is not None:
        return "an order is on its way"
    st = adapter.status() or {}
    if st.get("halted"):
        return "orders are on hold"
    if st.get("pending_parts") or st.get("open_legs"):
        return "the gateway awaits an order"
    if _undecided(adapter):
        return "an earlier test order has no final answer from Webull"
    for book in ("believed_positions", "broker_sent_positions"):
        if any(abs(float((p or {}).get("qty", 0) or 0)) > 1e-9 for p in (st.get(book) or {}).values()):
            return "the gateway's books are not flat"
    streamer = qe._qqq_stream_instance()
    if streamer is None or not streamer.is_fresh():
        return "no live prices"
    return None


def _send(state, adapter, lot, intent, sid, log):
    """One order of one share through the book's own bounded send. Paper or nothing."""
    qe = _qe()
    if adapter.effective_mode()[0] != webull_orders.MODE_PAPER:
        return {"ok": False, "sent": False, "reason": "not the paper account"}
    rec = qe._place_stock_order_with_timeout(
        adapter, leg=LEG, signal_id=sid, symbol=qe.BROKER_SYMBOL,
        side=qe._broker_side(lot["side"], intent), qty=1, intent=intent,
        mode=webull_orders.MODE_PAPER, log=log)
    state["_reconcile_due"] = True               # as after every order of the book
    state["_last_broker_send_at"] = time.time()
    return rec


def _alert(state, problem, log):
    qe = _qe()
    from . import ntfy_push
    qe._say(state, "stop_trial", f"{qe._phone_day(None)} {problem}", ntfy_push.plain(
        qe.PHONE_AREA, "CHECK NOW", "not affected (paper test share)", problem,
        "ask Claude", priority="high"), log=log)


def _row(state, t, lot, result, why, log):
    qe = _qe()
    row = {"ts_et": qe._now_et().strftime("%Y-%m-%d %H:%M:%S"), "try": t["tries"],
           "side": lot["side"], "result": result, "why": why}
    row.update({k: lot.get(k, "") for k in ("entry_px", "stop_px", "touch_px", "touch_to_send_s",
                                            "touch_to_ack_s", "exit_px", "open_id", "close_id")})
    qe._append_csv(os.path.join(qe.OUT_DIR, "stop_trial.csv"), COLS, row, 500)
    log(f"[qqq-exec] STOPTEST {lot['side']} try {t['tries']}: {result} ({why})")
    t["lot"] = None


def _close(state, t, adapter, why, log, hit=None):
    lot = t["lot"]
    lot["closes"] = int(lot.get("closes") or 0) + 1
    lot["close_id"] = f"{lot['id']}C{lot['closes']}"
    lot.setdefault("why", why)
    t0 = time.time()
    rec = _send(state, adapter, lot, "CLOSE", lot["close_id"], log)
    if hit is not None:
        lot["touch_px"] = hit["px"]
        lot["touch_to_send_s"] = round(t0 - hit["at"], 3)
        lot["touch_to_ack_s"] = round(time.time() - hit["at"], 3)
    lot["phase"], lot["at"], lot["sent_ok"] = "closing", time.time(), bool(rec.get("ok"))
    lot["asked"] = 0.0
    log(f"[qqq-exec] STOPTEST close {lot['close_id']} ({why}): ok={rec.get('ok')} "
        f"{rec.get('reason') or rec.get('error') or ''}")


def watch_item(state):
    """The open test share's level for StopWatch.arm, or None. Never raises: a fault here must
    not take the strategies' stops off the watch."""
    try:
        lot = (state.get("stop_trial") or {}).get("lot") or {}
        if lot.get("phase") != "open" or lot.get("drill"):
            return None
        return {"leg": LEG, "trade_id": lot["id"], "long": lot["side"] == "long",
                "stop": float(lot["stop_px"]), "target": None,
                "from_epoch": float(lot["from_epoch"])}
    except Exception:
        return None


def on_hit(state, hit, log=print):
    """The watch saw the test share's stop: sell it now. Called by _stop_watch_step. Never raises."""
    try:
        t = state.get("stop_trial") or {}
        lot = t.get("lot") or {}
        if lot.get("phase") != "open" or lot.get("id") != hit.get("trade_id"):
            return
        if lot.get("kill_at") is not None:       # KILL: see _sell
            return
        _close(state, t, _qe()._get_broker_adapter(log=log), "stop touched", log, hit=hit)
    except Exception as e:
        log(f"[qqq-exec] STOPTEST stop close failed: {type(e).__name__}: {e}")


def _tell(state, lot, problem, log):
    """One phone note per test share and phase."""
    if lot.get("told") != lot["phase"]:
        lot["told"] = lot["phase"]
        _alert(state, problem, log)


def _share_there(adapter, log):
    """Webull's own account against the books: True = the test share is there, False = it is
    gone, None = not readable or neither."""
    qe = _qe()
    broker = (qe._positions_with_timeout(adapter, log=log) or {}).get("broker")
    if broker is None:
        return None
    books = (adapter.status() or {}).get("broker_sent_positions") or {}
    at = float(broker.get(qe.BROKER_SYMBOL, 0.0) or 0.0)
    book = qe._ah_account_net({"broker_sent_positions": books})
    if abs(at - book) < 1e-6:
        return True
    return False if abs(at - (book - _qty(books))) < 1e-6 else None


def _sell(state, t, adapter, why, log):
    """A timed or repeated sale. After a refusal or a KILL, or for a share left over, Webull's position is read first: a
    share somebody else sold is booked as sold, never sold again."""
    lot, wall = t["lot"], time.time()
    seen = lot.get("kill_at")
    if seen is not None:
        kb = state.get("_kill_broker") or {}
        if lot["kill_on"]:
            if not kb.get("confirmed") and (lot.get("drill") or wall - seen > KILL_OWN_S):
                return                           # kill_from_broker sells what Webull holds
        elif wall - lot["kill_last"] < KILL_AFTER_S:
            return                               # its last order may still be on the way
    if lot.get("closes") or lot.get("check") or (seen is not None and wall - seen > KILL_OWN_S):
        if wall - float(lot.get("looked") or 0) < LOOK_EVERY_S and lot.get("look") is None:
            return
        lot["looked"], lot["look"] = wall, _share_there(adapter, log)
        if lot["look"] is None:
            return _tell(state, lot, "Webull's position could not be matched with the paper test "
                                     "share, so it is not sold again yet", log)
        if lot["look"] is False:
            left = _qty((adapter.status() or {}).get("broker_sent_positions"))
            if not adapter.apply_unacked_close_fill(LEG, abs(left)):
                return                           # the books are busy: looked at again
            kb = state.get("_kill_broker") or {}
            if lot.get("drill") and lot["kill_on"] and kb.get("confirmed") and kb.get("sent") and not lot.get("closes"):
                return _row(state, t, lot, "PROVEN", "the KILL file sold the share", log)
            return _row(state, t, lot, "not proven", "the share was already sold at Webull", log)
    return _close(state, t, adapter, why, log)


def _manage(state, t, adapter, nowdt, go, log):
    """Move the one open test share on, never while the book is quiet. `go` False: sell it now."""
    lot = t["lot"]
    wall = time.time()
    late = (not go or _bar_pos(nowdt) >= OUT_BY_S or wall - lot["opened_at"] >= OUT_BY_S
            or (nowdt.strftime("%H:%M") >= END_AT and not lot.get("drill")))
    may_sell = SELL_FROM_S <= _bar_pos(nowdt) <= SELL_TO_S
    if lot["phase"] == "opening":
        px = _ask(adapter, lot, lot["open_id"], log)
        if _undecided(adapter):                  # it may still fill: a sale now would be refused
            if wall - lot["at"] > 60:
                _tell(state, lot, "Webull has not answered the opening order of the paper test", log)
            return
        if not _qty((adapter.status() or {}).get("broker_sent_positions")):
            return _row(state, t, lot, "not proven", "the opening order did not fill", log)
        if px is None and not late:
            return                               # filled, its price is asked again
        if px is not None:
            sign = 1 if lot["side"] == "long" else -1
            lot.update(entry_px=px, stop_px=round(px - sign * STOP_AWAY, 2), from_epoch=time.time())
            if not late:
                lot["phase"] = "open"
        if late and may_sell:
            _sell(state, t, adapter, "filled too late to be watched", log)
        return
    if lot["phase"] == "open":
        if late and may_sell:
            _sell(state, t, adapter, "time is up, no KILL file" if lot.get("drill") else
                  "time is up, stop not touched", log)
        return
    if lot["phase"] != "closing":
        return
    px = None
    if lot.get("close_id") and (lot["sent_ok"] or _undecided(adapter)):
        px = _ask(adapter, lot, lot["close_id"], log)
    if _undecided(adapter):                      # never a second order beside an open question
        if wall - lot["at"] > 60:
            _tell(state, lot, "Webull has not answered the sale of the paper test share", log)
        return
    if not _qty((adapter.status() or {}).get("broker_sent_positions")):
        if px is None:
            if lot["sent_ok"] and wall - lot["at"] <= FILL_WAIT_S:
                return                           # sold, its price is asked again
            return _row(state, t, lot, "not proven", lot["why"] + ", no fill price", log)
        lot["exit_px"] = px
        fast = lot.get("touch_to_send_s")
        proven = fast is not None and fast <= PROVEN_S and lot["closes"] == 1
        if proven:
            t["proven"].append(lot["side"])
        return _row(state, t, lot, "PROVEN" if proven else "not proven",
                    lot["why"] if proven or fast is None else f"{lot['why']}, but not in one order "
                    f"within {PROVEN_S:g} s", log)
    # the share is still there: refused, or rejected after it was accepted
    if lot["closes"] >= TELL_AFTER:
        _tell(state, lot, f"Webull refused the sale of the paper test share {lot['closes']} times; "
                          f"it is tried again until it is sold", log)
    if may_sell and wall - lot["at"] >= min(GAP_MAX_S, 2.0 ** min(lot["closes"], 10)):
        _sell(state, t, adapter, "close again", log)


def _finish(state, t, adapter, log):
    """One look at Webull: nothing of the trial is left."""
    qe = _qe()
    info = qe._positions_with_timeout(adapter, log=log)
    broker = (info or {}).get("broker")
    if broker is None:
        t["reads"] = int(t.get("reads") or 0) + 1
        if t["reads"] < 5:
            return
        _alert(state, "Webull could not be read after the paper test", log)
        t["ended"] = True
        return
    st = adapter.status() or {}
    book = sum(float((p or {}).get("qty", 0) or 0) for p in (st.get("broker_sent_positions") or {}).values()
               if str((p or {}).get("symbol") or "").upper() == qe.BROKER_SYMBOL)
    at = float(broker.get(qe.BROKER_SYMBOL, 0.0) or 0.0)
    clean = _qty(st.get("broker_sent_positions")) == 0 and abs(at - book) < 1e-6
    t["ended"], t["clean"] = True, clean
    log(f"[qqq-exec] STOPTEST ended: proven {t['proven'] or 'none'}, {t['tries']} tries, "
        f"{'nothing left over' if clean else f'Webull {at:g} QQQ, books {book:g}'}")
    if not clean:
        _alert(state, "after the paper test Webull and the books do not agree", log)


def _begin(state, t, adapter, nowdt, side, drill, log):
    """Open the one test share, if nothing stands in the way."""
    qe = _qe()
    why = _clear(state, adapter)
    if why:
        if t.get("waits") != why:
            t["waits"] = why
            log(f"[qqq-exec] STOPTEST waits: {why}")
        return
    t["waits"] = None
    t["tries"] += 1
    tid = f"qxSTOPTEST{nowdt.strftime('%y%m%d%H%M%S')}{side[0].upper()}"
    lot = t["lot"] = {"id": tid, "side": side, "open_id": tid + "O", "phase": "opening",
                      "opened_at": time.time(), "at": time.time()}
    if drill:
        t["drilled"], t["ended"], lot["drill"] = True, False, True       # one try; the look at the end comes again
    qe.save_state(state, log=log)                # on disk before the order leaves
    rec = _send(state, adapter, lot, "OPEN", lot["open_id"], log)
    lot["at"] = time.time()
    if not rec.get("ok") and not (rec.get("sent") or rec.get("outcome") == "UNKNOWN"
                                  or _undecided(adapter)):
        _row(state, t, lot, "not proven", f"not opened: {rec.get('reason') or rec.get('error')}", log)


def step(state, cfg, nowdt, kill=False, quiet=False, log=print):
    """One pass, from tick() in the session. Never raises."""
    try:
        qe = _qe()
        day = nowdt.strftime("%Y-%m-%d")
        have = state.get("stop_trial") or {}
        go, drill = wanted(qe.OUT_DIR, day), wanted(qe.OUT_DIR, day + " KILL")
        if not go and not drill and not have.get("lot") and (have.get("day") != day or not have.get("tries")):
            return
        adapter = qe._get_broker_adapter(log=log)
        if adapter.effective_mode()[0] != webull_orders.MODE_PAPER:
            if go and have.get("refused") != day:
                state["stop_trial"] = dict(have, refused=day)
                log("[qqq-exec] STOPTEST refused: the account mode is not paper")
            if have.get("lot"):
                _tell(state, have["lot"], "the account is not on paper any more and the paper test "
                                          "share is still open there", log)
            return
        if have.get("lot"):                      # before the quiet return: _sell counts from here
            if kill:
                have["lot"].setdefault("kill_at", time.time())
                have["lot"]["kill_last"] = time.time()
            have["lot"]["kill_on"] = bool(kill)
        if qe._outside_regular_hours(nowdt):     # the after-hours sale has the share alone
            return
        if quiet:                                # the seconds around a bar's close
            return
        t = _t(state, day)
        if t["lot"]:
            return _manage(state, t, adapter, nowdt, (drill if t["lot"].get("drill") else go) and not kill, log)
        if _undecided(adapter) and t["tries"]:
            return                               # not over: its last order may still change the books
        left = _qty((adapter.status() or {}).get("broker_sent_positions"))
        if left:
            # a test share nobody follows, also after the end: sell that one share
            t["ended"] = False
            t["lot"] = {"id": f"qxSTOPTEST{nowdt.strftime('%y%m%d%H%M%S')}X",
                        "side": "long" if left > 0 else "short", "phase": "closing", "closes": 0,
                        "sent_ok": False, "at": 0.0, "opened_at": time.time(),
                        "why": "a share left over", "check": True,
                        "kill_on": bool(kill)}
            if kill:                             # how long already is not known: not our seconds
                t["lot"].update(kill_at=0.0, kill_last=time.time())
            return _manage(state, t, adapter, nowdt, False, log)
        hhmm = nowdt.strftime("%H:%M")
        if (drill and not kill and not t.get("drilled") and DRILL_AT <= hhmm < DRILL_LAST
                and OPEN_FROM_S <= _bar_pos(nowdt) <= OPEN_TO_S
                and not qe._market_closed_for_orders(nowdt + DRILL_LEFT)):
            return _begin(state, t, adapter, nowdt, "long", True, log)
        if t["ended"]:
            return
        todo = [s for s in ("long", "short") if s not in t["proven"]]
        if t["tries"] and (not todo or not go or t["tries"] >= MAX_TRIES or hhmm >= CHECK_AT):
            if time.time() - float(state.get("_last_broker_send_at") or 0) > 15:
                _finish(state, t, adapter, log)
            return
        if (kill or not go or not todo or not START_AT <= hhmm < LAST_START
                or not OPEN_FROM_S <= _bar_pos(nowdt) <= OPEN_TO_S or not qe._stop_watch_on(cfg)
                or qe._market_closed_for_orders(nowdt + MIN_LEFT)):
            return
        _begin(state, t, adapter, nowdt, todo[0], False, log)
    except Exception as e:
        log(f"[qqq-exec] STOPTEST step failed (non-fatal): {type(e).__name__}: {e}")
