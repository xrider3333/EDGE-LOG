"""REAL 1-SHARE TEST (board 460, 2026-12-31): one QQQ share bought and sold, then one sold short and
bought back, with real money by the real-money copy (api/live_copy.py), before any strategy may trade there.

RUNS ONLY in the copy, with the order mode LIVE (so the owner's ARM_LIVE exists), with
rails.live_legs = ["REALTEST"] and nothing else, and with a file <OUT_DIR>/REAL_TEST holding
today's date. All of these are made by the owner. ORB opens nothing while it is not in live_legs
(live_copy.block_entries).

ORDER OF EVENTS
  1. 10:00 to 11:00 New York, 20 to 60 s after a bar's close: reads the real account (0 QQQ held),
     today's balance and buying power, and fresh prices. Anything missing = no order, asked again.
  2. "bought" is saved on disk BEFORE the buy order goes out: ONE try, also after a restart.
  3. HOLD_S after the fill it sells. Before EVERY sale Webull's own position is read: a share somebody
     else closed (the owner, the kill sale) is never closed again. While an order has no final
     answer nothing more is sent. A 0 counts only when Webull says it twice, 30 s apart.
  4. reads the account again: 0 QQQ left, then one phone note with both prices.
  5. Only when that ended clean ("bought and sold", 0 left): the same steps with a short, again ONE
     try, in a later 5-minute bar of the same hour. A refused short ends the test with a note why.
  With the KILL file the share is left to the copy's own kill sale (kill_from_broker)."""
import os
import threading
import time

from . import live_copy, webull_orders

LEG = "REALTEST"
FILE = "REAL_TEST"
START_AT, LAST_START = "10:00", "11:00"
OPEN_FROM_S, OPEN_TO_S = 20, 60
SELL_FROM_S, SELL_TO_S = 20, 240
HOLD_S = 120.0                               # long enough for one restart of the copy while holding
PARTS = ("long", "short")
GOOD = {"long": "bought and sold", "short": "sold short and bought back"}
BALANCE_MAX_AGE_S = 180.0
ASK_FAST_S, ASK_EVERY_S = 30.0, 30.0
SILENT_S = 60.0
LOOK_EVERY_S = 10.0
KILL_AFTER_S = 30.0
ERRORS_S = 150.0                         # two errors within this time ring
BY_HAND = "close QQQ in the Webull app"
FILL_WAIT_S = 30.0
COLS = ["ts_et", "part", "result", "entry_px", "exit_px", "buy_ack_s", "sell_ack_s", "sales", "open_id",
        "close_id"]
COUNT_EVERY_S, COUNT_FOR_S = 2.1, 100.0      # Webull allows 2 account reads in 2 s: one is left for the program
COUNT_COLS = ["ts_et", "part", "order", "order_id", "answer_s", "seen_after_send_s", "seen_after_answer_s", "reads",
              "failed"]


def _qe():
    from . import qqq_exec
    return qqq_exec


def _tell(state, key, problem, priority, log):
    live_copy._tell(state, f"test_{key}", problem, priority, log)


def wanted(out_dir, day):
    try:
        with open(os.path.join(out_dir, FILE), encoding="utf-8-sig") as f:
            return f.read(32).strip() == day
    except (OSError, UnicodeDecodeError):
        return False


def _sign(t):
    return -1 if t.get("part") == "short" else 1


def _booked(adapter):
    """The test's shares in the adapter's own books (negative = short)."""
    p = ((adapter.status() or {}).get("broker_sent_positions") or {}).get(LEG) or {}
    return int(round(float(p.get("qty", 0) or 0)))


def _undecided(adapter):
    """True while an order of the test has no final answer from Webull."""
    if _qe()._send_inflight_future() is not None:
        return True
    parts = adapter._state.get("order_parts") or {}
    return any(c == "unreadable" or (parts.get(c) or {}).get("leg") == LEG
               for c in adapter._unanswered_orders(adapter._state))


def _at_webull(adapter, log):
    """QQQ shares in the real account now, None = not readable."""
    qe = _qe()
    broker = (qe._positions_with_timeout(adapter, log=log) or {}).get("broker")
    return None if broker is None else float(broker.get(qe.BROKER_SYMBOL, 0.0) or 0.0)


def _not_ready(state, cfg, adapter, log):
    """None when the buy may go out, else why not. The account is read last."""
    qe = _qe()
    if webull_orders.live_legs(adapter.cfg) != {LEG}:
        return f"live_legs is not exactly {LEG}"
    if not webull_orders.live_stock_last4(adapter.cfg):
        return "the account is not pinned"
    if state.get("legs") or state.get("_broker_resend") or state.get("_broker_fill_capture"):
        return "a strategy trade is open or on its way"
    if state.get("breaker_tripped") or state.get("_broker_lease_ok") is False:
        return "entries are blocked"
    st = adapter.status() or {}
    if st.get("halted") or st.get("pending_parts") or st.get("open_legs") or _undecided(adapter):
        return "the order gateway is not idle"
    for book in ("believed_positions", "broker_sent_positions"):
        if any(abs(float((p or {}).get("qty", 0) or 0)) > 1e-9 for p in (st.get(book) or {}).values()):
            return "the gateway's books are not flat"
    s = qe._qqq_stream_instance()
    if s is None or not s.is_fresh():
        return "prices are old"
    eq = state.get("equity") or {}
    if time.time() - float(eq.get("_epoch") or 0) > BALANCE_MAX_AGE_S:
        return "the balance was not read just now"
    why = qe._live_open_refusal(cfg, state, LEG, 1, (s.last_trade() or {}).get("price"))
    if why:
        return why
    at = _at_webull(adapter, log)
    if at is None:
        return "the real account could not be read"
    return None if abs(at) < 1e-9 else "the real account already holds QQQ"


def count_delay(read, shows, sent, clock=time.monotonic, sleep=time.sleep):
    """Reads the account until it shows the order: (seconds since `sent` at which the first answer that shows it was
    asked for, or None, reads, failed ones). `shows` = a count -> bool."""
    reads = failed = 0
    while clock() - sent < COUNT_FOR_S:
        at, reads = clock(), reads + 1
        try:
            if shows(read()):
                return at - sent, reads, failed
        except Exception:
            failed += 1
        sleep(max(0.0, COUNT_EVERY_S - (clock() - at)))
    return None, reads, failed


def _spawn(work):
    threading.Thread(target=work, name="real-test-count", daemon=True).start()


def _measure(adapter, t, intent, sid, sent, log):
    """How long until the real account shows this order (MANAGER, 1 January): one line in share_delay.csv. It fills
    between the sending and Webull's answer, so both times are written. On a thread of its own, decides nothing."""
    answered, way, part, qe = time.monotonic() - sent, _sign(t), t["part"], _qe()

    def work():
        try:
            held = (lambda q: q * way >= 1 - 1e-9) if intent == "OPEN" else (lambda q: q * way < 1 - 1e-9)
            seen, reads, failed = count_delay(lambda: live_copy._read_account(adapter), held, sent)
            qe._append_csv(os.path.join(qe.OUT_DIR, "share_delay.csv"), COUNT_COLS, {
                "ts_et": qe._now_et().strftime("%Y-%m-%d %H:%M:%S"), "part": part, "order": intent, "order_id": sid,
                "answer_s": round(answered, 2), "seen_after_send_s": "never" if seen is None else round(seen, 2),
                "seen_after_answer_s": "never" if seen is None else round(seen - answered, 2), "reads": reads,
                "failed": failed}, 200)
            log(f"[live-copy] REAL TEST {part} {intent}: the account showed it "
                + (f"{seen:.1f} s after the sending" if seen is not None else f"not within {COUNT_FOR_S:g} s"))
        except Exception as e:
            log(f"[live-copy] REAL TEST: the delay was not written: {type(e).__name__}: {e}")
    try:
        _spawn(work)
    except Exception as e:
        log(f"[live-copy] REAL TEST: the delay is not measured: {type(e).__name__}: {e}")


def _send(state, adapter, t, intent, sid, log):
    qe, sent = _qe(), time.monotonic()
    if adapter.effective_mode()[0] != webull_orders.MODE_LIVE:
        return {"ok": False, "sent": False, "reason": "the order mode is not LIVE any more"}
    rec = qe._place_stock_order_with_timeout(
        adapter, leg=LEG, signal_id=sid, symbol=qe.BROKER_SYMBOL,
        side=qe._broker_side(t["part"], intent), qty=1, intent=intent,
        mode=webull_orders.MODE_LIVE, log=log)
    state["_reconcile_due"] = True
    state["_last_broker_send_at"] = time.time()
    if rec.get("sent"):
        _measure(adapter, t, intent, sid, sent, log)
    return rec


def _ask(adapter, t, sid, log):
    """Webull's fill price of one order, or None; its answer goes into the adapter's books."""
    wall = time.time()
    if wall - t["at"] > ASK_FAST_S and wall - float(t.get("asked") or 0) < ASK_EVERY_S:
        return None
    t["asked"] = wall
    return _qe()._query_broker_fill(adapter, sid, log=log, outcome={})[0]


def _end(state, t, result, log):
    qe = _qe()
    t.update(phase="done", result=result, ended=time.time())
    row = {"ts_et": qe._now_et().strftime("%Y-%m-%d %H:%M:%S"), "result": result}
    row.update({k: t.get(k, "") for k in COLS if k not in row})
    qe._append_csv(os.path.join(qe.OUT_DIR, "real_test.csv"), COLS, row, 200)
    log(f"[live-copy] REAL TEST ended: {result}")


def _buy(state, cfg, t, adapter, nowdt, log):
    why = _not_ready(state, cfg, adapter, log)
    if why:
        if t.get("waits") != why:
            t["waits"] = why
            log(f"[live-copy] REAL TEST waits: {why}")
        return
    qe = _qe()
    t.update(phase="opening", at=time.time(), sales=0,
             open_id=f"qxREALTEST{nowdt.strftime('%y%m%d')}{t['part'][0].upper()}O")
    if not qe.save_state(state, log=log):        # not on disk = a restart could buy twice
        t["phase"] = "failed"
        return _tell(state, "save", "the test could not save its state, nothing was bought", "high", log)
    t0 = time.time()
    rec = _send(state, adapter, t, "OPEN", t["open_id"], log)
    t["why"] = "" if rec.get("ok") else str(rec.get("reason") or rec.get("error") or "")[:120]
    t["buy_ack_s"] = round(time.time() - t0, 3)
    log(f"[live-copy] REAL TEST {t['part']} open sent={rec.get('sent')} ok={rec.get('ok')} "
        f"{rec.get('reason') or rec.get('error') or ''}")


def _sell(state, t, adapter, log):
    """Send the sale, if Webull's own position shows the share."""
    wall = time.time()
    if wall - float(t.get("looked") or 0) < LOOK_EVERY_S * min(6, max(1, t["sales"])):
        return
    t["looked"] = wall
    at = _at_webull(adapter, log)
    if at is None:
        if wall - t["held_at"] > HOLD_S + SILENT_S:
            _tell(state, "unread", "the real account cannot be read and 1 share may be open, look in "
                                   "the Webull app", "urgent", log)
        return
    if at * _sign(t) >= 1 - 1e-9:
        t.pop("zero_at", None)
    elif not live_copy.sure_zero(t, wall):
        return
    else:
        if not _booked(adapter) or adapter.apply_unacked_close_fill(LEG, 1):
            t.update(phase="closing", gone=True, at=wall)
        return
    if t["sales"]:
        _tell(state, "refused", "Webull did not take the closing order of the test share, it is sent again",
              "urgent", log)
    t["sales"] += 1
    t.update(phase="closing", close_id=f"{t['open_id'][:-1]}C{t['sales']}", at=time.time(), asked=0.0)
    if not _qe().save_state(state, log=log):
        log("[live-copy] REAL TEST: the state could not be saved before the sale -- sold anyway")
    t0 = time.time()
    rec = _send(state, adapter, t, "CLOSE", t["close_id"], log)
    t["sell_ack_s"], t["sent_ok"] = round(time.time() - t0, 3), bool(rec.get("ok"))
    log(f"[live-copy] REAL TEST {t['part']} close {t['sales']} sent={rec.get('sent')} ok={rec.get('ok')} "
        f"{rec.get('reason') or rec.get('error') or ''}")


def _manage(state, t, adapter, nowdt, kill, log):
    wall = time.time()
    pos = nowdt.minute % 5 * 60 + nowdt.second
    if kill:                                 # kill_from_broker sells what Webull holds
        t["kill_last"] = wall
    may_sell = (SELL_FROM_S <= pos <= SELL_TO_S
                and wall - float(t.get("kill_last") or 0) >= KILL_AFTER_S)
    if t["phase"] == "opening":
        px = _ask(adapter, t, t["open_id"], log)
        if _undecided(adapter):
            if wall - t["at"] > SILENT_S:
                _tell(state, "silent", "Webull has not answered the test order, look in "
                                       "the Webull app", "urgent", log)
            return
        if not _booked(adapter):
            return _finish(state, t, adapter, "no share was opened", log)
        if px is None and wall - t["at"] < FILL_WAIT_S:
            return
        t.update(phase="held", looked=0.0, entry_px=px if px is not None else "", held_at=wall)
        return
    if t["phase"] == "held":
        if wall - t["held_at"] >= HOLD_S and may_sell:
            _sell(state, t, adapter, log)
        return
    px = None
    if t.get("exit_px") in (None, "") and not t.get("gone"):
        px = _ask(adapter, t, t["close_id"], log)
        if px is not None:
            t["exit_px"] = px
    if _undecided(adapter):
        if wall - t["at"] > SILENT_S:
            _tell(state, "silent_sale", "Webull has not answered the closing order of the test, look in "
                                        "the Webull app", "urgent", log)
        return
    if not _booked(adapter):
        if t.get("exit_px") in (None, "") and not t.get("gone") and wall - t["at"] < FILL_WAIT_S:
            return
        return _finish(state, t, adapter, GOOD[t["part"]], log)
    if may_sell:
        _sell(state, t, adapter, log)


def _finish(state, t, adapter, result, log):
    """The last look: the real account must show 0 QQQ, twice."""
    wall = time.time()
    if wall - float(t.get("looked_end") or 0) < LOOK_EVERY_S:
        return
    t["looked_end"] = wall
    at = _at_webull(adapter, log)
    if at is None:
        if wall - t["at"] > SILENT_S:
            _tell(state, "unread", "the real account cannot be read after the test, look in the "
                                   "Webull app", "urgent", log)
        return
    if abs(at) > 1e-9:
        t.pop("zero_at", None)
        if wall - t["at"] > FILL_WAIT_S:
            _tell(state, "left", "the real account still shows QQQ after the test, look in the Webull "
                                 "app", "urgent", log)
        return
    if not live_copy.sure_zero(t, wall):
        return
    if t.get("gone"):
        result = "somebody else closed the share"
    _end(state, t, result, log)
    good = result == GOOD[t["part"]]
    _tell(state, f"done_{t['part']}", f"{t['part']} test {'clean' if good else 'over'}, {result}"
          + (f" ({t['why']})" if t.get("why") and not good else "") + ", nothing left",
          "default" if good else "high", log)


def _again(state, t, adapter, log):
    """"Somebody else closed the share" can be a wrong 0 of Webull: the account is read on for BACK_S. A share there
    again, twice, and nothing sent since = still the test's own: booked again and sold."""
    wall = time.time()
    if wall - float(t.get("looked") or 0) < LOOK_EVERY_S:
        return
    t["looked"], at = wall, _at_webull(adapter, log)
    if at is None or at * _sign(t) < 1 - 1e-9:
        return t.pop("back_at", None) and None
    if wall - t.setdefault("back_at", wall) < LOOK_EVERY_S or not live_copy.book_again(adapter, LEG, _sign(t)):
        return
    for key in ("gone", "zero_at", "back_at", "looked_end", "exit_px"):
        t.pop(key, None)
    t.update(phase="held", held_at=wall - HOLD_S)
    _tell(state, "back", "Webull shows the test share again, its 0 before was wrong; the test sells it now, do not "
                         "sell it by hand", "urgent", log)


def step(state, cfg, nowdt, kill=False, quiet=False, log=print):
    """One pass, from the copy's tick in the session. Never raises."""
    t = {}
    try:
        qe = _qe()
        t = state.get("real_test") or {}
        busy = t.get("phase") in ("opening", "held", "closing")
        day = nowdt.strftime("%Y-%m-%d")
        if not live_copy.is_copy() or (not busy and not wanted(qe.OUT_DIR, day)):
            return
        if quiet or qe._outside_regular_hours(nowdt):
            return
        adapter = qe._get_broker_adapter(log=log)
        if adapter.effective_mode()[0] != webull_orders.MODE_LIVE:
            if busy:
                _tell(state, "mode", "real orders are off while the test share may be open, look in "
                                     "the Webull app", "urgent", log)
            return
        if busy:
            _manage(state, t, adapter, nowdt, kill, log)
            if time.time() - float(t.get("error_at") or 0) > ERRORS_S:
                t["errors"] = 0              # a pass between two looks proves nothing
            return
        if kill:
            return
        if t.get("phase") == "done" and t.get("gone") and time.time() - t["ended"] <= live_copy.BACK_S:
            return _again(state, t, adapter, log)
        if t.get("phase"):                       # ONE try of each part, ever
            if not (t["phase"] == "done" and t.get("part") == "long" and t.get("day") == day
                    and t.get("result") == GOOD["long"] and time.time() - t["ended"] >= SILENT_S):
                return
            state["real_test_long"], state["real_test"] = t, {"day": day, "part": "short"}
        pos = nowdt.minute % 5 * 60 + nowdt.second
        if START_AT <= nowdt.strftime("%H:%M") < LAST_START and OPEN_FROM_S <= pos <= OPEN_TO_S:
            t = state.setdefault("real_test", {"day": day, "part": "long"})
            _buy(state, cfg, t, adapter, nowdt, log)
    except Exception as e:
        log(f"[live-copy] REAL TEST step failed: {type(e).__name__}: {e}")
        if t.get("phase") in ("opening", "held", "closing"):
            t["errors"], t["error_at"] = int(t.get("errors") or 0) + 1, time.time()
            if t["errors"] >= 2:
                _tell(state, "error", "the test runs into errors and 1 share may be open, " + BY_HAND,
                      "urgent", log)
