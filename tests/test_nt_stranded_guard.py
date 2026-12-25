"""tools/nt_stranded_guard.py: the 11-04 stranded-trade loss must page within a minute and get closed."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import nt_stranded_guard as G   # noqa: E402

PHX = G.PHX
NOISE_POS = {"account": "DEMO7240108", "instrument": "MNQ 12-26", "side": "Long", "qty": 11, "avg_price": 28676}
ENGUQ_POS = {"account": "DEMO7240108", "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 28750.5}
ENGUQ_RT = {"account": "DEMO7240108", "name": "EdgeLogENGUQ1m", "state": "Realtime", "position": "Long 1"}
MIDDAY = dt.datetime(2026, 11, 4, 12, 40, tzinfo=PHX)


def test_11_04_both_legs_disabled_is_stranded():
    s, m = G.find_stranded([NOISE_POS, ENGUQ_POS], [])
    assert len(s) == 2 and m == []


def test_a_running_strategy_that_says_flat_does_not_own_the_position():
    s, m = G.find_stranded([NOISE_POS], [dict(ENGUQ_RT, name="EdgeLogNOISE", position="Flat 0")])
    assert len(s) == 1


def test_a_managed_leg_is_not_stranded_and_real_account_is_ignored():
    s, m = G.find_stranded([ENGUQ_POS, dict(NOISE_POS, account="1810769")], [ENGUQ_RT])
    assert s == [] and len(m) == 1


def test_push_after_40_s_once():
    s, _ = G.find_stranded([NOISE_POS], [])
    acts, st = G.decide(s, [], {}, 1000.0, now_mst=MIDDAY)
    assert acts == []
    acts, st = G.decide(s, [], st, 1041.0, now_mst=MIDDAY)
    assert [a[0] for a in acts] == ["push"] and "STRANDED long 11 MNQ" in acts[0][1]
    acts, st = G.decide(s, [], st, 1100.0, now_mst=MIDDAY)
    assert acts == []


def test_protective_flatten_at_100_pts_against_with_fresh_price():
    s, _ = G.find_stranded([NOISE_POS], [])
    acts, _ = G.decide(s, [], {}, 0.0, price=28576.0, price_age=20, now_mst=MIDDAY)
    assert acts[-1][0] == "flatten" and "protective stop" in acts[-1][1]
    acts, _ = G.decide(s, [], {}, 0.0, price=28600.0, price_age=20, now_mst=MIDDAY)
    assert acts == []
    acts, _ = G.decide(s, [], {}, 0.0, price=28000.0, price_age=600, now_mst=MIDDAY)     # stale price: no stop
    assert acts == []


def test_flat_at_the_close_window():
    s, _ = G.find_stranded([NOISE_POS], [])
    acts, _ = G.decide(s, [], {}, 0.0, now_mst=dt.datetime(2026, 11, 4, 13, 56, tzinfo=PHX))
    assert acts[-1] == ("flatten", "flat at the close (13:55 MST) - stranded position with no working stop")
    acts, _ = G.decide(s, [], {}, 0.0, now_mst=dt.datetime(2026, 11, 7, 13, 56, tzinfo=PHX))     # Saturday
    assert acts == []


def test_never_flattens_under_a_managed_leg_pushes_instead_once():
    s, m = G.find_stranded([NOISE_POS, ENGUQ_POS], [ENGUQ_RT])
    close = dt.datetime(2026, 11, 4, 13, 56, tzinfo=PHX)
    acts, st = G.decide(s, m, {}, 0.0, now_mst=close)
    assert [a[0] for a in acts] == ["push"] and "cannot close" in acts[0][1]
    acts, st = G.decide(s, m, st, 20.0, now_mst=close)
    assert acts == []


def test_short_adverse_points():
    assert G.adverse_pts({"side": "Short", "avg_price": 100}, 150) == 50


def test_11_19_rejected_flatten_stops_after_two_and_alerts_once():
    """No market data: NT rejects every close, the bridge still says ok. Two tries, one alert, then quiet."""
    pos = [{"account": "Sim101", "instrument": "MNQ 12-26", "side": "Short", "qty": 11, "avg_price": 26781.8}]
    mst = dt.datetime(2026, 11, 19, 13, 56)
    state, kinds = {}, []
    for i in range(6):
        acts, state = G.decide(pos, False, state, 1000.0 + 20 * i, now_mst=mst)
        kinds.append([a[1] for a in acts if a[0] == "push"] + [a[0] for a in acts if a[0] == "flatten"])
    flat = sum(k.count("flatten") for k in kinds)
    alerts = [a for k in kinds for a in k if "NOT filling" in a]
    assert flat == 2 and len(alerts) == 1
    assert "flatten" not in kinds[2] and all(k == [] for k in kinds[3:])


def test_11_19_no_tick_with_position_alerts_once():
    pos = [{"account": "Sim101", "instrument": "MNQ 12-26", "side": "Short", "qty": 11}]
    thu = dt.datetime(2026, 11, 19, 13, 4)
    push, st = G.no_tick_alert(pos, {"MNQ": 200}, {}, 10000.0, thu)
    assert push is None                                           # under 5 min
    push, st = G.no_tick_alert(pos, {"MNQ": 340}, {}, 10000.0, thu)
    assert push and "NO PRICE DATA" in push[0] and "MNQ 12-26" in push[1]
    again, _ = G.no_tick_alert(pos, {"MNQ": 400}, st, 10060.0, thu)
    assert again is None                                          # same outage: once
    assert G.no_tick_alert([], {"MNQ": 999}, {}, 1.0, thu)[0] is None
    assert G.no_tick_alert(pos, {"MNQ": 999}, {}, 1.0, dt.datetime(2026, 11, 19, 15, 30))[0] is None  # daily pause
    assert G.no_tick_alert(pos, {"MNQ": 999}, {}, 1.0, dt.datetime(2026, 11, 21, 12, 0))[0] is None   # Saturday
def test_flatten_409_pushes_failed_never_sent(monkeypatch):
    """Bridge answers 409 / ok:false (close rejected): the guard pushes 'flatten FAILED', not 'SENT'."""
    import types
    pushes = []
    fake = types.SimpleNamespace(push=lambda text, title="", priority="": pushes.append(title))
    monkeypatch.setitem(sys.modules, "api.ntfy_push", fake)
    import api
    monkeypatch.setattr(api, "ntfy_push", fake, raising=False)
    pos = {"positions": [{"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Short", "qty": 11, "avg_price": 1.0}]}
    monkeypatch.setattr(G, "_get", lambda p: pos if p == "/positions" else {"orders": []} if p == "/orders" else {"strategies": []})
    monkeypatch.setattr(G, "_post", lambda p: {"ok": False, "rejected": ["MNQ 12-26: close Rejected - stop kept"]})
    monkeypatch.setattr(G, "_load", lambda: {})
    monkeypatch.setattr(G, "_save", lambda d: None)
    monkeypatch.setattr(G, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(G, "last_price", lambda *a, **k: (None, None))
    monkeypatch.setattr(G, "in_close_window", lambda m: True)
    monkeypatch.setattr(G.os, "system", lambda c: 0)
    G.run_once()
    assert any("flatten FAILED" in t for t in pushes) and not any("SENT" in t for t in pushes)


# 12-03: the 11:40 protective flatten closed NQ 1 + MNQ 11 whose own stops were still resting
def test_working_stop_means_alert_not_flatten():
    from tools import nt_stranded_guard as G
    p = {"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Long", "qty": 11, "avg_price": 27685.89}
    stop = {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "Sell", "type": "StopMarket",
            "state": "Accepted", "qty": 11, "filled": 0}
    acts, _ = G.decide([p], [], {}, 1000.0, price=27578.0, price_age=5, orders=[stop])
    assert not [a for a in acts if a[0] == "flatten"]
    assert any("STOP HELD" in a[1] for a in acts if a[0] == "push")
    acts2, _ = G.decide([p], [], {}, 1000.0, price=27578.0, price_age=5, orders=[])
    assert [a for a in acts2 if a[0] == "flatten"]


def test_short_stop_or_partial_qty_does_not_count():
    from tools import nt_stranded_guard as G
    p = {"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Long", "qty": 11}
    small = {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "Sell", "type": "StopMarket",
             "state": "Accepted", "qty": 5, "filled": 0}
    wrong = dict(small, qty=11, action="Buy")
    assert not G.has_working_stop(p, [small]) and not G.has_working_stop(p, [wrong])


def test_crossed_unfilled_stop_is_naked_and_alert_is_once():
    from tools import nt_stranded_guard as G
    p = {"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Long", "qty": 11, "avg_price": 27685.89}
    stop = {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "Sell", "type": "StopMarket",
            "state": "Accepted", "qty": 11, "filled": 0, "stop": 27411.75}
    assert not G.has_working_stop(p, [stop], price=27400.0)   # crossed, not filled
    acts, st = G.decide([p], [], {}, 1000.0, price=27578.0, price_age=5, orders=[stop])
    assert any("STOP HELD" in a[1] for a in acts if a[0] == "push")
    # a stale-price poll, then another breach: no second alert
    _, st = G.decide([p], [], st, 1020.0, price=None, price_age=None, orders=[stop])
    acts3, _ = G.decide([p], [], st, 1040.0, price=27570.0, price_age=5, orders=[stop])
    assert not any("STOP HELD" in a[1] for a in acts3 if a[0] == "push")


def test_replay_1203_1140_says_alert_not_flatten_and_close_window_too():
    import datetime as dt
    from tools import nt_stranded_guard as G
    nq = {"account": G.DEMO, "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 26526.5}
    mnq = {"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Long", "qty": 11, "avg_price": 27685.89}
    o = [{"account": G.DEMO, "instrument": "NQ 12-26", "action": "Sell", "type": "StopMarket", "state": "Accepted",
          "qty": 1, "filled": 0, "stop": 26997.75},
         {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "Sell", "type": "StopMarket", "state": "Accepted",
          "qty": 11, "filled": 0, "stop": 27411.75}]
    acts, _ = G.decide([nq, mnq], [], {}, 1000.0, price=27582.8, price_age=5, orders=o)
    assert not [a for a in acts if a[0] == "flatten"]
    close = dt.datetime(2026, 12, 3, 13, 56, tzinfo=G.PHX)
    acts, _ = G.decide([nq, mnq], [], {}, 1000.0, price=27582.8, price_age=5, now_mst=close, orders=o)
    assert not [a for a in acts if a[0] == "flatten"]
    acts, _ = G.decide([nq], [], {}, 1000.0, price=27582.8, price_age=5, now_mst=close, orders=[])
    assert [a for a in acts if a[0] == "flatten"]


def test_no_price_note_is_quiet_in_a_halt_and_loud_outside_one():
    pos = [{"account": "Sim101", "instrument": "NQ 12-26", "side": "Long", "qty": 1}]

    def fires(*t):
        return G.no_tick_alert(pos, {"NQ": 1200}, {}, 10000.0, dt.datetime(*t, tzinfo=PHX))[0] is not None
    assert not fires(2026, 11, 27, 11, 19)          # stock half day, 13:19 New York: it paged that day
    assert not fires(2027, 1, 18, 11, 6)            # stocks closed, futures stopped at 13:00
    assert not fires(2026, 12, 24, 17, 0) and not fires(2026, 12, 25, 9, 0)
    assert fires(2027, 1, 18, 10, 30) and fires(2027, 1, 18, 16, 10)          # before the halt; after the evening open
    assert fires(2026, 12, 28, 9, 0) and fires(2026, 11, 19, 16, 10)
    assert not fires(2026, 11, 19, 16, 2)           # first minutes of the evening: the last price is an hour old
    assert fires(2026, 7, 15, 13, 30) and not fires(2026, 7, 15, 14, 30) and fires(2026, 7, 15, 15, 30)   # summer clock


def test_a_broken_no_price_check_never_costs_the_flatten(monkeypatch, tmp_path):
    done = []
    monkeypatch.setattr(G, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(G, "SNAPSHOT", str(tmp_path / "p.json"))
    monkeypatch.setattr(G, "_get", lambda p: {"/positions": {"positions": [NOISE_POS]}, "/strategies": {"strategies": []}}.get(p, {}))
    monkeypatch.setattr(G, "decide", lambda *a, **k: ([("flatten", "stranded")], {"x": {"first": 1}}))
    monkeypatch.setattr(G, "_post", lambda p: done.append(p) or {"ok": True})
    monkeypatch.setattr(G, "no_tick_alert", lambda *a: 1 / 0)
    from api import ntfy_push
    monkeypatch.setattr(ntfy_push, "push", lambda *a, **k: True)
    assert G.run_once() == 0
    assert len(done) == 1 and done[0].startswith("/flatten") and "x" in G._load()


SHORT_MNQ = {"account": G.DEMO, "instrument": "MNQ 12-26", "side": "Short", "qty": 11, "avg_price": 26781.75}


def _passes(price_age, seconds, start=1000.0, state=None, orders=(), mst=dt.datetime(2026, 11, 19, 12, 0), pos=(SHORT_MNQ,)):
    """The guard every 20 s on a short that is 150 points under water. price_age(t) = age of its price at second t."""
    state, out = dict(state or {}), []
    for t in range(0, seconds, 20):
        age = price_age(t)
        acts, state = G.decide(list(pos), [], state, start + t, price=None if age is None else 26931.75, price_age=age,
                               now_mst=mst + dt.timedelta(seconds=t), orders=orders)
        out += [(t,) + a for a in acts]
    return [a[0] for a in out if a[1] == "flatten"], [a for a in out if a[1] == "push"], state


def test_refused_closes_are_tried_again_when_prices_are_back():
    """Until 2026-12-24 two refused closes were the end, also when prices came back a minute later. Close window, no price
    for the first two minutes: the next try comes with the first fresh price, inside the window."""
    close = dt.datetime(2026, 11, 19, 13, 55)
    flat, notes, _ = _passes(lambda t: None if t < 130 else 5, 300, mst=close)
    assert flat == [0, 20, 140, 260]
    assert len([n for n in notes if "NOT filling" in n[2]]) == 1
    flat, _, _ = _passes(lambda t: None, 300, mst=close)
    assert flat == [0, 20]                                             # no prices: a third close would be refused too


def test_retries_keep_a_pause_and_an_hourly_limit():
    flat, notes, _ = _passes(lambda t: 5, 2 * 3600)
    assert flat[:2] == [0, 20] and all(b - a >= G.RETRY_PAUSE_SEC for a, b in zip(flat[1:], flat[2:]))
    for t in flat:
        assert len([x for x in flat if t <= x < t + 3600]) <= G.RETRY_PER_HOUR
    assert len(flat) == 2 * G.RETRY_PER_HOUR and len([n for n in notes if "NOT filling" in n[2]]) == 1
    # a pass that does not see the position (the bridge restarts) must not start the count again
    first, _, st = _passes(lambda t: 5, 60)
    _, st = G.decide([], [], st, 1070.0, price=26931.75, price_age=5)
    again, _, _ = _passes(lambda t: 5, 60, start=1080.0, state=st)
    assert first == [0, 20] and again == []


def test_no_retry_on_an_old_price_or_over_a_trade_with_its_own_stop():
    _, _, st = _passes(lambda t: 5, 40)
    assert _passes(lambda t: G.RETRY_PRICE_AGE_SEC + 10, 600, start=2000.0, state=st)[0] == []        # fresh enough to judge, not to retry
    assert _passes(lambda t: 5, 600, start=2000.0, state=st)[0] != []
    nq = {"account": G.DEMO, "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 26900.0}
    stop = {"account": G.DEMO, "instrument": "NQ 12-26", "action": "Sell", "type": "StopMarket", "state": "Accepted",
            "qty": 1, "filled": 0, "stop": 26500.0}
    assert _passes(lambda t: 5, 600, start=2000.0, state=st, orders=[stop], pos=(SHORT_MNQ, nq))[0] == []
    own = dict(stop, instrument="MNQ 12-26", action="BuyToCover", qty=11, stop=27000.0)
    assert _passes(lambda t: 5, 600, start=2000.0, state=st, orders=[own])[0] == []


def test_a_refused_retry_is_a_log_line_and_the_count_is_saved_first(monkeypatch, tmp_path, capsys):
    notes, order = [], []
    monkeypatch.setattr(G, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(G, "SNAPSHOT", str(tmp_path / "p.json"))
    monkeypatch.setattr(G, "_get", lambda p: {"/positions": {"positions": [SHORT_MNQ]}, "/orders": {"orders": []},
                                              "/strategies": {"strategies": []}}[p])
    monkeypatch.setattr(G, "last_price", lambda *a, **k: (26931.75, 5))
    monkeypatch.setattr(G, "_post", lambda p: order.append(G._load()["tries|" + G.key_of(SHORT_MNQ)]["n"]) or {"ok": False, "rejected": ["x"]})
    monkeypatch.setattr(G.os, "system", lambda c: 0)
    from api import ntfy_push
    monkeypatch.setattr(ntfy_push, "push", lambda *a, **k: notes.append(k.get("title")) or True)
    clock = [5000.0]
    monkeypatch.setattr(G.time, "time", lambda: clock[0])
    for t in (0, 20, 40, 200):
        clock[0] = 5000.0 + t
        G.run_once()
    assert order == [1, 2, 3]                                          # the count is on disk before the close goes out
    assert len([n for n in notes if "FAILED" in n]) == 2 and "trying again" in capsys.readouterr().out


def _managed(seconds, orders, state=None, start=1000.0, price_age=5):
    pos = dict(NOISE_POS, account=G.DEMO, leg="EdgeLogNOISE")
    state, out = dict(state or {}), []
    for t in range(0, seconds, 20):
        acts, state = G.decide([], [pos], state, start + t, price=28000.0, price_age=price_age, now_mst=MIDDAY, orders=orders(t))
        out += [(t,) + a for a in acts]
    return out, state


STOP_MNQ = {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "Sell", "type": "StopMarket", "state": "Accepted",
            "qty": 11, "filled": 0, "stop": 28400.0}


def test_a_running_strategy_without_a_stop_is_one_note_and_never_a_close():
    out, _ = _managed(1800, lambda t: [])                              # 676 points under water: still no close
    assert [a[:2] for a in out] == [(360, "push")]
    assert "NO STOP on long 11 MNQ" in out[0][2] and "EdgeLogNOISE is running" in out[0][3]


def test_the_normal_first_five_minutes_stay_quiet():
    assert _managed(1800, lambda t: [STOP_MNQ] if t >= 300 else [])[0] == []
    out, _ = _managed(1800, lambda t: [dict(STOP_MNQ, qty=5)])         # a stop for part of the trade is not a stop for the trade
    assert len(out) == 1
    out, _ = _managed(2400, lambda t: [STOP_MNQ] if 300 <= t < 900 else [])
    assert [a[0] for a in out] == [1260]                               # the stop goes away again: a new six minutes


def test_an_unreadable_order_list_is_not_a_missing_stop():
    assert _managed(1800, lambda t: None)[0] == []
    out, _ = _managed(1800, lambda t: [] if t < 200 else None if t < 500 else [])
    assert [a[0] for a in out] == [500]                                # the clock goes on, the note waits for a readable list


def test_a_note_says_when_the_guards_own_price_is_old():
    s, _ = G.find_stranded([dict(NOISE_POS, account=G.DEMO)], [])

    def text(age):
        _, st = G.decide(s, [], {}, 1000.0, price=28676.0, price_age=age, now_mst=MIDDAY)
        return G.decide(s, [], st, 1041.0, price=28676.0, price_age=age, now_mst=MIDDAY)[0][0][2]
    assert "price" not in text(20) and "price" not in text(120)
    assert "NQ price is 10 min old" in text(600) and "no NQ price" in text(None)
    assert "NQ price is 10 min old" in _managed(400, lambda t: [], price_age=600)[0][0][3]
