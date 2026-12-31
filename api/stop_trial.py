"""STOPTEST (board 460, 2026-12-31): proves the stop watch on the real tape with one paper share.

WHY. The stop watch (api/order_speed.py StopWatch, api/qqq_exec.py _stop_watch_step) has been on
since 2026-12-18 and no stop was touched since, so it has never sent an order. This trial buys ONE
QQQ share on Webull PAPER, puts the stop STOP_AWAY below the fill, and lets the same live tape, the
same watch, the same wake and the same gateway sell it; then the same once as a short.

ONLY ON PAPER. begin and every send ask the adapter's effective mode; anything but PAPER sends
nothing. (With real money the gateway refuses the leg as well: it is never in live_legs.)

STARTED BY A FILE: <OUT_DIR>/STOP_TRIAL holding today's date (YYYY-MM-DD). Without it, or with any
other date, nothing here runs. Remove the file to stop: an open share is then sold at once.

NEVER IN THE WAY OF A STRATEGY
  * starts only when no strategy holds, sends, re-sends or awaits anything, 10:00 to 15:20;
  * lives inside ONE 5-minute bar: opens 20 to 60 s after a bar's close and is sold at the latest
    210 s after it, so it is flat a minute before the next bar on which ORB or NOISE can act;
  * its share is the leg STOPTEST in the gateway's books: the gateway clamps a close to what that
    leg holds, so it can never sell a strategy's share;
  * no lot in state["legs"], no row in orders.csv / trades.csv / broker_orders.csv: its own record is
    <OUT_DIR>/stop_trial.csv.

ENDS ITSELF: MAX_TRIES tries a day; once both sides are proven, or from 15:31, one look at Webull
that nothing is left over (a phone note if it is). A share left by any fault is also seen by the
book's own reconcile and by its after-hours sell, like any strategy's."""
import os
import time

from . import webull_orders

LEG = "STOPTEST"
STOP_AWAY = 0.10
MAX_TRIES = 4
CLOSE_TRIES = 3
FILL_WAIT_S = 20.0
START_AT, LAST_START, END_AT, CHECK_AT = "10:00", "15:20", "15:30", "15:31"
OPEN_FROM_S, OPEN_TO_S, OUT_BY_S = 20.0, 60.0, 210.0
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


def _undecided(adapter, sid):
    """True while Webull's answer on this order is not known: it may still fill, so it is never
    sent a second time."""
    if _qe()._send_inflight_future() is not None:
        return True
    coid = webull_orders._sanitize_client_order_id(sid)
    return any(str(c).startswith(coid) for c in (adapter.status() or {}).get("pending_parts") or [])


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
    qe._say(state, "stop_trial", qe._phone_day(None), ntfy_push.plain(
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
    log(f"[qqq-exec] STOPTEST close {lot['close_id']} ({why}): ok={rec.get('ok')} "
        f"{rec.get('reason') or rec.get('error') or ''}")


def watch_item(state):
    """The open test share's level for StopWatch.arm, or None. Never raises: a fault here must
    not take the strategies' stops off the watch."""
    try:
        lot = (state.get("stop_trial") or {}).get("lot") or {}
        if lot.get("phase") != "open":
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
        _close(state, t, _qe()._get_broker_adapter(log=log), "stop touched", log, hit=hit)
    except Exception as e:
        log(f"[qqq-exec] STOPTEST stop close failed: {type(e).__name__}: {e}")


def _manage(state, t, adapter, nowdt, go, log):
    """Move the one open test share on. `go` False: it must be sold now."""
    qe = _qe()
    lot = t["lot"]
    wall = time.time()
    late = (not go or _bar_pos(nowdt) >= OUT_BY_S or wall - lot["opened_at"] >= OUT_BY_S
            or nowdt.strftime("%H:%M") >= END_AT)
    if lot["phase"] == "opening":
        out = {}
        px, _note = qe._query_broker_fill(adapter, lot["open_id"], log=log, outcome=out)
        if px is not None:
            sign = 1 if lot["side"] == "long" else -1
            lot.update(phase="open", entry_px=px, stop_px=round(px - sign * STOP_AWAY, 2),
                       from_epoch=time.time())
        elif out.get("final"):
            return _row(state, t, lot, "not proven", f"the opening order is {out.get('status')}", log)
        elif late or wall - lot["at"] > FILL_WAIT_S:
            return _close(state, t, adapter, "no answer on the opening order", log)
    if lot["phase"] == "open":
        if late:
            _close(state, t, adapter, "time is up, stop not touched", log)
        return
    if lot["phase"] != "closing":
        return
    px, unknown = None, bool(lot.get("close_id")) and _undecided(adapter, lot["close_id"])
    if lot["sent_ok"] or unknown:
        px, _note = qe._query_broker_fill(adapter, lot["close_id"], log=log, outcome={})
        unknown = unknown and _undecided(adapter, lot["close_id"])
    left = _qty((adapter.status() or {}).get("broker_sent_positions"))
    if px is not None and left == 0:
        lot["exit_px"] = px
        fast = lot.get("touch_to_send_s")
        proven = fast is not None and fast <= PROVEN_S and lot["closes"] == 1
        if proven:
            t["proven"].append(lot["side"])
        return _row(state, t, lot, "PROVEN" if proven else "not proven",
                    lot["why"] if proven or fast is None else f"{lot['why']}, but not in one order "
                    f"within {PROVEN_S:g} s", log)
    if unknown:                                  # never a second order beside an open question
        if wall - lot["at"] > 60 and not lot.get("told"):
            lot["told"] = True
            _alert(state, "Webull has not answered the sale of the paper test share", log)
        return
    if wall - lot["at"] <= FILL_WAIT_S and lot["sent_ok"]:
        return                                   # its fill is still on the way
    if left == 0:
        return _row(state, t, lot, "not proven", lot["why"] + ", no fill price", log)
    if wall - lot["at"] < 2.0:
        return
    if lot["closes"] < CLOSE_TRIES:
        return _close(state, t, adapter, "close again", log)
    if not lot.get("told"):
        lot["told"] = True
        _alert(state, "the paper test share could not be sold; the book sells it after the close", log)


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


def step(state, cfg, nowdt, kill=False, quiet=False, log=print):
    """One pass, from tick() in the session. Never raises."""
    try:
        qe = _qe()
        day = nowdt.strftime("%Y-%m-%d")
        have = state.get("stop_trial") or {}
        go = wanted(qe.OUT_DIR, day)
        if not go and not have.get("lot") and (have.get("day") != day or not have.get("tries")
                                               or have.get("ended")):
            return
        adapter = qe._get_broker_adapter(log=log)
        if adapter.effective_mode()[0] != webull_orders.MODE_PAPER:
            if go and have.get("refused") != day:
                state["stop_trial"] = dict(have, refused=day)
                log("[qqq-exec] STOPTEST refused: the account mode is not paper")
            return
        t = _t(state, day)
        if t["ended"]:
            return
        if t["lot"]:
            return _manage(state, t, adapter, nowdt, go and not kill, log)
        left = _qty((adapter.status() or {}).get("broker_sent_positions"))
        if left:
            # an opening order without an answer was filled after all: sell that one share
            t["lot"] = {"id": f"qxSTOPTEST{nowdt.strftime('%y%m%d%H%M%S')}X",
                        "side": "long" if left > 0 else "short", "phase": "closing", "closes": 0,
                        "sent_ok": False, "at": 0.0, "opened_at": time.time(),
                        "why": "late fill of the opening order"}
            return _manage(state, t, adapter, nowdt, False, log)
        hhmm = nowdt.strftime("%H:%M")
        todo = [s for s in ("long", "short") if s not in t["proven"]]
        if t["tries"] and (not todo or not go or t["tries"] >= MAX_TRIES or hhmm >= CHECK_AT):
            if not quiet and time.time() - float(state.get("_last_broker_send_at") or 0) > 15:
                _finish(state, t, adapter, log)
            return
        if (kill or not go or not todo or not START_AT <= hhmm < LAST_START
                or not OPEN_FROM_S <= _bar_pos(nowdt) <= OPEN_TO_S or not qe._stop_watch_on(cfg)):
            return
        why = _clear(state, adapter)
        if why:
            if t.get("waits") != why:
                t["waits"] = why
                log(f"[qqq-exec] STOPTEST waits: {why}")
            return
        t["waits"] = None
        t["tries"] += 1
        tid = f"qxSTOPTEST{nowdt.strftime('%y%m%d%H%M%S')}{todo[0][0].upper()}"
        lot = t["lot"] = {"id": tid, "side": todo[0], "open_id": tid + "O", "phase": "opening",
                          "opened_at": time.time(), "at": time.time()}
        qe.save_state(state, log=log)            # on disk before the order leaves
        rec = _send(state, adapter, lot, "OPEN", lot["open_id"], log)
        lot["at"] = time.time()
        if not rec.get("ok") and not (rec.get("sent") or rec.get("outcome") == "UNKNOWN"):
            _row(state, t, lot, "not proven", f"not opened: {rec.get('reason') or rec.get('error')}", log)
    except Exception as e:
        log(f"[qqq-exec] STOPTEST step failed (non-fatal): {type(e).__name__}: {e}")
