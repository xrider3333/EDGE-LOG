"""tools/nt_stranded_guard.py: the 11-04 stranded-trade loss must page within a minute and get closed."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import nt_stranded_guard as G   # noqa: E402

PHX = G.PHX
REAL_TO_CLOSE, REAL_PHONE_ENV = G._to_close, G._phone_env


@pytest.fixture(autouse=True)
def _no_real_phone(monkeypatch):
    monkeypatch.setattr(G, "_phone_env", lambda: None)
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    monkeypatch.setattr(G, "LOCAL_SIM", True)                           # conftest.py names the old demo account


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
        acts, state = G.decide(pos, False, state, 1000.0 + 20 * i, now_mst=mst + dt.timedelta(seconds=20 * i))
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
    flat, notes, _ = _passes(lambda t: 5, 2 * 3600, mst=dt.datetime(2026, 11, 19, 9, 0))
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
    midday = dt.datetime(2026, 11, 19, 12, 0, tzinfo=G.PHX)

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return midday + dt.timedelta(seconds=clock[0] - 5000.0)
    monkeypatch.setattr(G.dt, "datetime", Clock)

    def passes(*times):
        for t in times:
            clock[0] = 5000.0 + t
            G.run_once()
    passes(0, 20, 40, 200)
    assert order == [1, 2, 3]                                          # the count is on disk before the close goes out
    assert len([n for n in notes if "FAILED" in n]) == 2 and "trying again" in capsys.readouterr().out
    # another kind of answer is told, once: part of it filled, or the trade turned round
    monkeypatch.setattr(G, "_post", lambda p: order.append(0) or {"ok": False, "rejected": ["MNQ: close PARTIAL 4/11 - stop resized to 7"]})
    passes(340, 480)
    assert len(order) == 5 and len([n for n in notes if "FAILED" in n]) == 3
    # a close that filled is marked, so that the next trade at the same price starts its own count
    keep = G._post
    monkeypatch.setattr(G, "_post", lambda p: {"ok": True, "flattened": 1, "filled": ["MNQ"], "rejected": [], "not_flat_after": []})
    before = G._load()
    passes(3700)
    assert G._load()["tries|" + G.key_of(SHORT_MNQ)].get("ok") is True
    G._save(before), monkeypatch.setattr(G, "_post", keep)
    # the count cannot be saved: no retry without a limit
    monkeypatch.setattr(G, "_save", lambda d: False)
    passes(620, 760)
    assert len(order) == 5 and "could not be saved" in capsys.readouterr().out


def test_a_broken_state_file_does_not_stop_the_guard(monkeypatch, tmp_path):
    f = tmp_path / "s.json"
    monkeypatch.setattr(G, "STATE", str(f))
    for text, want in (("[]", {}), ("", {}), ('{"a": 1, "b": {"n": 2}}', {"b": {"n": 2}})):
        f.write_text(text)
        assert G._load() == want
    assert G._save({"c": {"n": 1}}) is True and G._load() == {"c": {"n": 1}} and not (tmp_path / "s.json.tmp").exists()
    monkeypatch.setattr(G, "STATE", str(tmp_path / "no" / "s.json"))
    assert G._save({}) is False


WINTER, SUMMER = dt.datetime(2026, 11, 19, 13, 55), dt.datetime(2027, 6, 16, 12, 55)


def test_a_close_refused_at_1355_stays_due_until_the_market_shuts():
    """2026-11-19: no prices from 12:58 to 14:08. The window ended at 14:00, so the next close would have gone out a day later."""
    late = 13 * 60                                                      # prices back at 14:08
    flat, notes, _ = _passes(lambda t: None if t < late else 5, 7200, mst=WINTER)
    assert flat[:3] == [0, 20, late] and all(b - a >= 120 for a, b in zip(flat[1:], flat[2:]))
    text = [n for n in notes if "NOT filling" in n[2]]
    assert len(text) == 1 and "then until 14:55 MST" in text[0][3] and "Do not wait for the guard" in text[0][3]
    # 20 points under water only: the close was due at 13:55, so it is still due; the same trade at 14:08 without that is left alone
    pos = dict(SHORT_MNQ, avg_price=26911.75)
    flat, _, _ = _passes(lambda t: None if t < late else 5, 7200, mst=WINTER, pos=(pos,))
    assert flat[2] == late and flat[-1] < 3600 and len(flat) <= G.RETRY_PER_HOUR
    assert _passes(lambda t: 5, 1200, mst=WINTER + dt.timedelta(minutes=13), pos=(pos,))[0] == []
    # summer: the cash close is 13:00 in Arizona, the same trade is due until 13:55; Saturday: nothing
    flat, notes, _ = _passes(lambda t: None if t < late else 5, 7200, mst=SUMMER, pos=(pos,))
    text = [n for n in notes if "NOT filling" in n[2]][0][3]
    assert flat[:3] == [0, 20, late] and flat[-1] < 3600 and "At 12:55 MST" in text and "then until 13:55 MST" in text
    st = {"tries|" + G.key_of(pos): {"n": 2, "times": [1000.0]}, "bare|" + G.key_of(pos): {"since": 0.0, "last": 1000.0}}
    assert not G.close_still_due([pos], st, 1000.0, dt.datetime(2026, 11, 21, 14, 10))
    # 130 points against at 13:55 (the refused closes say "protective stop"), 60 against when prices are back: due all the same
    st, out = {}, []
    for t in range(0, 1200, 20):
        acts, st = G.decide([SHORT_MNQ], [], st, 5000.0 + t, price=26841.75 if t >= late else 26911.75, price_age=5 if t >= late else 30 + t,
                            now_mst=WINTER + dt.timedelta(seconds=t), orders=[])
        out += [(t, a[1][:10]) for a in acts if a[0] == "flatten"]
    assert out[:3] == [(0, "protective"), (20, "protective"), (late, "flat at th")]


def test_the_1355_window_has_two_tries_of_its_own():
    """Closes refused from 13:20 on use up the hour; the window must still get its two, with or without a price."""
    start = dt.datetime(2026, 11, 19, 13, 20)
    for age in (lambda t: 5, lambda t: 5 if t < 2000 else None):
        flat, _, _ = _passes(age, 2400, mst=start)
        assert len([t for t in flat if t < 2100]) == G.RETRY_PER_HOUR
        assert [t for t in flat if t >= 2100] == [2100, 2120]
    nq = {"account": G.DEMO, "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 26900.0}
    stop = {"account": G.DEMO, "instrument": "NQ 12-26", "action": "Sell", "type": "StopMarket", "state": "Accepted",
            "qty": 1, "filled": 0, "stop": 26500.0}
    flat, notes, _ = _passes(lambda t: 5, 6000, mst=start, pos=(SHORT_MNQ, nq), orders=[stop])
    told = [n[0] for n in notes if "cannot close" in n[2]]              # another trade has its stop: notes, no close
    assert flat == [] and told == [0, 3600]                             # 150 points at 13:20, and an hour on


DUE = dict(SHORT_MNQ, avg_price=26911.75)                               # 20 points under water: only the refused 13:55 close speaks
OWN = {"account": G.DEMO, "instrument": "MNQ 12-26", "action": "BuyToCover", "type": "StopMarket", "state": "Accepted",
       "qty": 11, "filled": 0, "stop": 27000.0}
NQ_B = {"account": G.DEMO, "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 26900.0}
NQ_STOP = dict(OWN, instrument="NQ 12-26", action="Sell", qty=1, stop=26500.0)


def _late(look, seconds=1800, fills=()):
    """DUE refused at 13:55:00 and 13:55:20; prices back at 14:08. look(t) = (stranded, managed, orders) at second t after 13:55."""
    st, out = {}, []
    for t in range(0, seconds, 20):
        s, m, orders = look(t)
        acts, st = G.decide(s, m, st, 1000.0 + t, price=26931.75, price_age=5 if t >= 780 else 700 + t,
                            now_mst=WINTER + dt.timedelta(seconds=t), orders=orders)
        out += [t for a in acts if a[0] == "flatten"]
    return out


def test_one_poll_that_misses_a_stop_or_a_strategy_closes_nothing_late():
    """A person puts a stop in at 14:06 and changes it at 14:20: one poll sees no working order. Two minutes without one do count."""
    def own(gap):
        return lambda t: ([DUE], [], [OWN] if t >= 660 and t not in gap else [])
    assert _late(lambda t: ([DUE], [], []))[:3] == [0, 20, 780]
    assert _late(own([1500])) == [0, 20] and _late(own([1500, 1520, 1540])) == [0, 20]
    assert _late(own(range(1500, 1800)))[2] == 1620
    ran = dict(DUE, leg="NOISE")
    assert _late(lambda t: ([], [ran], [OWN]) if 420 <= t < 1500 else ([DUE], [], []))[2:3] == [1620]
    # one poll at 13:56 that sees the strategy or a stop being sent does not end it
    assert _late(lambda t: ([], [ran], []) if t == 60 else ([DUE], [], []))[2] == 780
    assert _late(lambda t: ([DUE], [], [OWN] if t == 60 else []))[2] == 780
    # a second trade whose own stop is missing for one poll: the bridge would close both
    assert _late(lambda t: ([DUE] + ([NQ_B] if t >= 900 else []), [], [NQ_STOP] if t >= 900 and t != 1500 else []))[:4] == [0, 20, 780]


def test_the_rest_of_a_part_filled_close_keeps_count_and_clock():
    rest = dict(DUE, qty=5)
    out = _late(lambda t: ([DUE if t <= 780 else rest], [], []))
    assert out[:4] == [0, 20, 780, 900]                                 # due like the whole was, with the same pause
    # a person closes a part by hand while another trade has its own stop: no fresh "first two" over that stop
    out = _late(lambda t: ([DUE if t < 1500 else rest] + ([NQ_B] if t >= 760 else []), [], [NQ_STOP] if t >= 760 else []))
    assert out == [0, 20]
    assert G.part_of(rest, G.key_of(DUE)) and not G.part_of(DUE, G.key_of(rest)) and not G.part_of(rest, G.key_of(dict(DUE, side="Long")))


def test_the_strategy_back_after_a_part_fill_ends_the_old_clock_too():
    """Reader X4: the close of 14:08:00 fills 7 of 11, the strategy is back at 14:08:20 and one poll misses it at 14:10:00."""
    rest, ran = dict(DUE, qty=4), dict(DUE, qty=4, leg="NOISE")
    def look(t):
        if t <= 780:
            return [DUE], [], []
        return ([], [ran], []) if t != 900 and t < 1500 else ([rest], [], [])
    assert _late(look)[:4] == [0, 20, 780, 1620]                        # 1500 + the two minutes, not 900


def test_an_already_flat_answer_does_not_free_the_count_for_later_closes():
    """The bridge says ok ("already flat") while the trade is there; the closes after it are refused; one poll misses the trade."""
    def run(miss):
        st, out = {}, []
        for t in range(0, 1300, 20):
            acts, st = G.decide([] if t == miss else [DUE], [], st, 1000.0 + t, price=26931.75, price_age=5 if t >= 780 else 700 + t,
                                now_mst=WINTER + dt.timedelta(seconds=t), orders=[])
            out += [t for a in acts if a[0] == "flatten"]
            if t == 0:
                st["tries|" + G.key_of(DUE)]["ok"] = True
        return out
    assert run(120)[:3] == [0, 20, 780] and run(420)[:3] == [0, 20, 780]


def test_owner_1203_a_trade_with_its_own_stop_is_never_closed_with_another():
    """Owner 2026-12-03: a position held by its stop is never closed by us. The bridge can only close the whole account, so a
    trade without a stop beside it is a note, from the first close on: at 100 points and at 13:55."""
    noon = dt.datetime(2026, 11, 19, 10, 0)
    flat, notes, _ = _passes(lambda t: 5, 1200, mst=noon, pos=(SHORT_MNQ, NQ_B), orders=[NQ_STOP])
    text = [n[3] for n in notes if "cannot close" in n[2]]
    assert flat == [] and len(text) == 1 and "another trade without a strategy has its own working stop" in text[0]
    flat, notes, _ = _passes(lambda t: 5, 3600, mst=WINTER, pos=(DUE, NQ_B), orders=[NQ_STOP])
    assert flat == [] and len([n for n in notes if "cannot close" in n[2]]) == 1
    # its stop is gone, or no order protects either: the two closes of before
    assert _passes(lambda t: 5, 40, mst=noon, pos=(SHORT_MNQ, NQ_B))[0] == [0, 20]
    # the loss goes to and fro over 100 points and grows: one note an hour, not one per point
    st, n = {}, 0
    for i in range(170):
        acts, st = G.decide([SHORT_MNQ, NQ_B], [], st, 1000.0 + 20 * i, price=26876.75 + (i % 2) * 10 + i / 10, price_age=5,
                            now_mst=noon, orders=[NQ_STOP])
        n += len([a for a in acts if "cannot close" in a[1]])
        assert not [a for a in acts if a[0] == "flatten"]
    assert n == 1


def test_the_cannot_close_note_belongs_to_a_trade():
    """Reader X5: a second trade that was held back within the hour of the first one's note got none, and its first note had
    promised a close at 100 points."""
    other = dict(SHORT_MNQ, avg_price=26700.0)
    st, told = {}, []
    for t in range(0, 3 * 3600, 20):
        gone = 400 <= t < 600                                           # nothing open for a while, then the other trade
        s = [] if gone else [SHORT_MNQ if t < 400 else other, NQ_B]
        acts, st = G.decide(s, [], st, 1000.0 + t, price=26931.75, price_age=5, now_mst=dt.datetime(2026, 11, 19, 9, 0), orders=[NQ_STOP])
        assert not [a for a in acts if a[0] == "flatten"]
        told += [(t, "26700" in a[2]) for a in acts if "cannot close" in a[1]]
    assert told == [(0, False), (600, True), (4200, True), (7800, True)]          # one each, then one an hour while it lasts
    # 150 points at 13:50, 20 points at 13:55: another reason, another note
    st, told = {}, []
    for t in range(0, 600, 20):
        acts, st = G.decide([DUE, NQ_B], [], st, 1000.0 + t, price=27061.75 if t < 60 else 26931.75, price_age=5,
                            now_mst=WINTER + dt.timedelta(seconds=t - 300), orders=[NQ_STOP])
        told += [(t, a[2][:10]) for a in acts if "cannot close" in a[1]]
    assert told == [(0, "protective"), (300, "flat at th")]
    # a poll that sees no trade at all does not bring the same note again
    st, told = {}, 0
    for t in range(0, 3000, 20):
        acts, st = G.decide([] if t % 300 == 100 else [SHORT_MNQ, NQ_B], [], st, 1000.0 + t, price=26931.75, price_age=5,
                            now_mst=dt.datetime(2026, 11, 19, 9, 0), orders=[NQ_STOP])
        told += len([a for a in acts if "cannot close" in a[1]])
    assert told == 1


def test_2026_11_19_a_stop_that_was_crossed_without_a_fill_holds_nothing_back():
    """19 November: no prices drove the simulator, the stop was crossed and never filled. Such a stop protects nothing: the closes
    go out at 13:55, are refused, and come again when prices are back at 14:08, also with a second trade in the account."""
    dead = dict(NQ_STOP, stop=26950.0)                                  # a long's stop above the price of 26,931.75
    flat, notes, _ = _passes(lambda t: 700 if t < 780 else 5, 1200, mst=WINTER, pos=(DUE, NQ_B), orders=[dead])
    assert flat[:3] == [0, 20, 780] and not [n for n in notes if "cannot close" in n[2]]
    flat, _, _ = _passes(lambda t: 700 if t < 780 else 5, 1200, mst=WINTER, pos=(DUE,))
    assert flat[:3] == [0, 20, 780]


def test_a_count_ends_when_the_close_filled_and_the_trade_is_gone():
    _, _, st = _passes(lambda t: 5, 40)
    k = "tries|" + G.key_of(SHORT_MNQ)
    _, still = G.decide([SHORT_MNQ], [], {k: dict(st[k], ok=True)}, 1060.0, price=26781.75, price_age=5)
    assert still[k]["n"] == 2                                          # answered "closed" and still there: the count stays
    _, gone = G.decide([], [], {k: dict(st[k], ok=True)}, 1060.0, price=26781.75, price_age=5)
    assert k not in gone and _passes(lambda t: 100, 40, start=1080.0, state=gone)[0] == [0, 20]


def test_a_retry_that_closed_one_of_two_trades_is_told():
    assert G.plain_refusal({"ok": False, "filled": [], "rejected": ["NQ: close Rejected"], "not_flat_after": ["NQ"]})
    assert not G.plain_refusal({"ok": False, "filled": ["MNQ"], "rejected": ["NQ: close Rejected"], "not_flat_after": ["NQ"]})


def test_two_trades_share_one_count_and_an_old_count_goes():
    nq = {"account": G.DEMO, "instrument": "NQ 12-26", "side": "Short", "qty": 1, "avg_price": 26800.0}
    flat, _, st = _passes(lambda t: 5, 3600, mst=dt.datetime(2026, 11, 19, 9, 0), pos=(nq, SHORT_MNQ))
    assert len(flat) == G.RETRY_PER_HOUR
    # one of the two is gone, the other keeps the count
    assert _passes(lambda t: 5, 60, start=1000.0 + 700, state=_passes(lambda t: 5, 700, mst=dt.datetime(2026, 11, 19, 9, 0),
                                                                    pos=(nq, SHORT_MNQ))[2], pos=(SHORT_MNQ,))[0] == []
    _, gone = G.decide([], [], st, 1000.0 + 3 * 3600, price=26931.75, price_age=5)
    assert gone == {}


def _managed(seconds, orders, state=None, start=1000.0, price_age=5, mst=None):
    pos = dict(NOISE_POS, account=G.DEMO, leg="EdgeLogNOISE")
    state, out = dict(state or {}), []
    for t in range(0, seconds, 20):
        acts, state = G.decide([], [pos], state, start + t, price=28000.0, price_age=price_age, orders=orders(t),
                               now_mst=MIDDAY if mst is None else mst + dt.timedelta(seconds=t))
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
    # a strategy's trade without a stop stays open in the 13:55 window too
    out, _ = _managed(1800, lambda t: [], mst=dt.datetime(2026, 11, 19, 13, 40))
    assert [a[:2] for a in out] == [(360, "push")]
    out, _ = _managed(1800, lambda t: [dict(STOP_MNQ, qty=5)])         # a stop for part of the trade is not a stop for the trade
    assert len(out) == 1
    out, _ = _managed(2400, lambda t: [STOP_MNQ] if 300 <= t < 900 else [])
    assert [a[0] for a in out] == [1260]                               # the stop goes away again: a new six minutes
    # a stop that comes and goes: the same trade is told once an hour, not every six minutes
    out, _ = _managed(2 * 3600, lambda t: [STOP_MNQ] if t % 480 < 20 else [])
    assert 2 <= len(out) <= 3 and all(b[0] - a[0] >= G.NOSTOP_AGAIN_SEC for a, b in zip(out, out[1:]))


def test_time_nobody_looked_is_not_time_without_a_stop():
    _, st = _managed(20, lambda t: [])                                 # 21:59, then NinjaTrader is off for the night
    out, _ = _managed(600, lambda t: [], state=st, start=1000.0 + 8 * 3600)
    assert [a[0] for a in out] == [360] and "for 6 min" in out[0][3]


def test_a_strategy_that_flickers_does_not_start_the_six_minutes_again():
    state, notes = {}, 0
    pos = dict(SHORT_MNQ, leg="NOISE")
    for t in range(0, 1200, 20):
        off = t % 300 == 280                                            # every fifth minute one poll does not see it running
        acts, state = G.decide([SHORT_MNQ] if off else [], [] if off else [pos], state, 1000.0 + t, price=26790.0, price_age=5,
                               now_mst=dt.datetime(2026, 11, 19, 10, 0) + dt.timedelta(seconds=t), orders=[])
        notes += sum(a[0] == "push" and "NO STOP" in a[1] for a in acts)
    assert notes == 1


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


# ── board 347 b (2026-12-29): the close in New York time, and NOISE's own trade in the last minute ─────────────────────
def test_the_close_window_follows_new_york_and_half_days():
    def opens(y, m, d):
        day = dt.datetime(y, m, d, 9, 0)
        hits = [t for t in range(0, 8 * 60) if G.in_close_window(day + dt.timedelta(minutes=t))]
        return [f"{9 + t // 60}:{t % 60:02d}" for t in (hits[0], hits[-1])] if hits else None
    assert opens(2026, 12, 30) == ["13:55", "13:59"]                    # winter
    assert opens(2027, 3, 12) == ["13:55", "13:59"] and opens(2027, 3, 15) == ["12:55", "12:59"]    # clocks change on the 14th
    assert opens(2026, 11, 27) == ["10:55", "10:59"]                    # half day, 13:00 New York
    assert opens(2026, 12, 25) is None and opens(2027, 1, 2) is None    # holiday, Saturday
    assert G.retry_end(dt.datetime(2026, 11, 27, 11, 0)) == (11, 10)    # futures shut at 13:15 New York
    assert G.window_label(dt.datetime(2027, 6, 16, 9, 0)) == "12:55 MST"


LAST = dt.datetime(2026, 12, 30, 13, 59)                                # the last minute before the cash close
NP = {"account": G.DEMO, "instrument": "MNQ 03-27", "side": "Long", "qty": 3, "avg_price": 27160.25}
NS = {"account": G.DEMO, "order_id": "s", "instrument": "MNQ 03-27", "action": "Sell", "type": "StopMarket", "state": "Accepted",
      "qty": 3, "filled": 0, "stop": 27000.0}
SAVED = {"inPos": True, "dir": 1, "qty": 3, "avg": 27160.25, "stop": 27000.0, "instrument": "MNQ 03-27"}
NQP = {"account": G.DEMO, "instrument": "NQ 03-27", "side": "Long", "qty": 1, "avg_price": 26988.25}
RUNS = {"account": G.DEMO, "name": "EdgeLogNOISE", "state": "Realtime", "position": "Long 3"}


def _last(pos=(NP,), strat=(), orders=(NS,), saved=SAVED, price=27200.0, age=5, start=-120, stop=200, base=LAST, state=None):
    """The guard every 20 s from `start` to `stop` seconds after 15:59:00. Each argument may be a function of the second."""
    st, out = dict(state or {}), []
    at = lambda v, t: v(t) if callable(v) else v
    for t in range(start, stop, 20):
        a, st = G.noise_close(list(at(pos, t)), at(strat, t) if at(strat, t) is None else list(at(strat, t)), at(orders, t) if at(orders, t) is None else list(at(orders, t)),
                              at(saved, t), at(price, t), at(age, t), base + dt.timedelta(seconds=t), st, 1000.0 + t)
        out += [(t,) + x for x in a]
    return [x[0] for x in out if x[1] == "noise_close"], [x for x in out if x[1] == "push"]


def test_noise_down_in_the_last_minute_its_own_trade_goes_out_and_not_a_second_earlier_or_later():
    assert _last() [0] == [0, 20, 40]                                   # the sender counts, see below
    short = dict(NP, side="Short")
    assert _last(pos=(short,), orders=(dict(NS, action="BuyToCover", stop=27400.0),), saved=dict(SAVED, dir=-1))[0] == [0, 20, 40]
    assert _last(base=dt.datetime(2027, 6, 16, 12, 59))[0] == [0, 20, 40]            # summer
    assert _last(base=dt.datetime(2027, 6, 16, 13, 59)) == ([], [])
    assert _last(base=dt.datetime(2026, 11, 27, 10, 59))[0] == [0, 20, 40]           # half day
    assert _last(base=dt.datetime(2026, 12, 25, 13, 59)) == ([], [])                 # holiday
    assert _last(base=dt.datetime(2026, 12, 30, 11, 0)) == ([], [])                  # midday: the stop is the protection


def test_any_doubt_sells_nothing_and_says_so_once():
    real = {"account": "1810769", "instrument": "MNQ 03-27", "side": "Long", "qty": 3, "avg_price": 27160.25}
    for kw, word in ((dict(pos=(NP, NQP), orders=(NS,)), "only open trade"),
                     (dict(saved=dict(SAVED, inPos=False)), "says flat"),           # 2026-11-04
                     (dict(saved=None), "cannot be read"), (dict(saved=dict(SAVED, qty=11)), "does not match"),
                     (dict(saved=dict(SAVED, dir=-1)), "does not match"), (dict(saved=dict(SAVED, avg=27161.0)), "does not match"),
                     (dict(saved=dict(SAVED, instrument="MNQ 12-26")), "does not match"), (dict(saved=dict(SAVED, qty="x")), "does not match"),
                     (dict(orders=None), "orders cannot be read"),
                     (dict(orders=(NS, dict(NS, instrument="NQ 03-27", action="Buy", type="Limit"))), "another order"),
                     (dict(orders=(NS, dict(NS, type="Market", stop=0))), "another order"),          # our own sale, still on its way
                     (dict(strat=lambda t: None), "cannot be read"),
                     (dict(price=None, age=None), "no fresh price"), (dict(age=600), "no fresh price")):     # 2026-11-19
        sold, notes = _last(**kw)
        assert sold == [] and len(notes) == 1 and word in notes[0][3], (kw, notes)
        assert notes[0][0] == 60                                        # after the close, not before: it may still clear up
    assert _last(pos=(real,)) == ([], []) and _last(pos=(NQP,)) == ([], []) and _last(pos=()) == ([], [])
    assert _last(orders=()) == ([], [])                                 # no stop: the other rule closes it


def test_noise_that_runs_or_starts_again_is_never_sold_under():
    for state in ("Realtime", "Transition", "Historical", "DataLoaded", "Configure"):
        sold, notes = _last(strat=(dict(RUNS, state=state),))
        assert sold == [] and [n[0] for n in notes] == [80] and "did not sell it" in notes[0][3]     # still open 20 s after the close
    # one poll without NOISE is not "down"; off since 15:58:40 it is after 40 s
    assert _last(strat=lambda t: () if t == 20 else (RUNS,))[0] == []
    assert _last(strat=lambda t: (RUNS,) if t < -20 else ())[0] == [20, 40]
    assert _last(strat=lambda t: (RUNS,) if t < -20 else (), pos=lambda t: (NP,) if t < 40 else ())[1] == []      # no early note
    # an unreadable list neither proves that NOISE is off nor forgets that it was
    assert _last(strat=lambda t: None if t < 40 else (), start=0)[0] == [] and _last(strat=lambda t: None if t == 20 else ())[0] == [0, 40]
    assert _last(start=0)[0] == [40]                                    # the guard itself has just started


def _send(monkeypatch, tmp_path, get, post):
    told, sent = [], []
    monkeypatch.setattr(G, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(G, "read_noise_state", lambda path=None: SAVED)
    monkeypatch.setattr(G, "last_price", lambda *a, **k: (27200.0, 5))
    monkeypatch.setattr(G, "_tell", lambda title, text: told.append(title))
    monkeypatch.setattr(G, "_get", lambda path: get(path, len(sent)))
    monkeypatch.setattr(G, "_to_close", lambda m: 30.0)
    def p(path):
        sent.append(path)
        return post()
    monkeypatch.setattr(G, "_post", p)
    return told, sent


def _bridge(pos=(NP,), after=(), strat=(), strat_after=(), orders=(NS,), orders_after=(), row="Configure"):
    def get(path, n):
        now = strat_after if n else strat
        return {"/positions": {"positions": list(after if n else pos)}, "/strategies": {} if now is None else {"strategies": list(now)},
                "/strategy/params?name=EdgeLogNOISE": {"account": G.DEMO, "state": row},
                "/orders": {"orders": list(orders_after if n else orders)}}[path]
    return get


def test_the_sender_looks_again_counts_first_and_checks_the_result(monkeypatch, tmp_path):
    k = "noisesold|" + G.key_of(NP)
    ok = lambda: {"ok": True, "flattened": 1, "filled": ["MNQ 03-27"], "rejected": [], "not_flat_after": []}
    told, sent = _send(monkeypatch, tmp_path, _bridge(), ok)
    st = {}
    G.send_noise_close(NP, st, 5.0)
    assert sent == [f"/flatten?account={G.DEMO}"] and st[k]["n"] == G._load()[k]["n"] == G.NOISE_TRIES and "SOLD" in told[0]
    # the watchdog hands the trade back between the two looks; ENGU-Q buys between them; the trade is another one now
    for kw in (dict(strat=(dict(RUNS, state="Transition"),)), dict(pos=(NP, NQP)), dict(pos=(dict(NP, qty=2),)), dict(pos=()),
               dict(strat=None), dict(row="Realtime")):
        told, sent = _send(monkeypatch, tmp_path, _bridge(**kw), ok)
        st = {}
        G.send_noise_close(NP, st, 5.0)
        assert sent == [] and told == [] and st == {}
    # stop still there, trade turned round, NOISE back during the sale: a person, and no second sale
    for kw in (dict(orders_after=(NS,)), dict(after=(dict(NP, side="Short"),)), dict(strat_after=(RUNS,))):
        told, sent = _send(monkeypatch, tmp_path, _bridge(**kw), ok)
        st = {}
        G.send_noise_close(NP, st, 5.0)
        assert len(sent) == 1 and "LOOK" in told[0] and st[k]["n"] == G.NOISE_TRIES


def test_a_slow_pass_sells_nothing_after_the_close(monkeypatch, tmp_path):
    for left, want in ((59.0, 1), (2.0, 1), (1.0, 0), (-3.0, 0), (61.0, 0), (None, 0)):
        told, sent = _send(monkeypatch, tmp_path, _bridge(), lambda: {"ok": True, "filled": ["MNQ 03-27"]})
        monkeypatch.setattr(G, "_to_close", lambda m: left)
        G.send_noise_close(NP, {}, 5.0)
        assert len(sent) == want, left


def test_a_sale_that_is_still_on_its_way_is_never_followed_by_a_second(monkeypatch, tmp_path):
    k = "noisesold|" + G.key_of(NP)
    for state, after, n, look in (("CancelPending", (NP,), 2, 1), ("Working", (NP,), 2, 1), ("Submitted", (NP,), 2, 1),
                                  ("Rejected", (), 2, 1),               # "refused", yet the trade is gone: its stop is an open order now
                                  ("Cancelled", (NP,), 1, 0), ("Rejected", (NP,), 1, 0)):
        res = {"ok": False, "flattened": 0, "filled": [], "rejected": [f"MNQ 03-27: close {state} - stop kept"], "not_flat_after": []}
        told, sent = _send(monkeypatch, tmp_path, _bridge(after=after, orders_after=(NS,)), lambda: res)
        st = {}
        G.send_noise_close(NP, st, 5.0)
        assert len(sent) == 1 and st[k]["n"] == n and len([t for t in told if "LOOK" in t]) == look, state


def test_the_disk_says_no_other_sale_while_one_is_out_and_the_clock_is_read_again(monkeypatch, tmp_path):
    import types
    k, on_disk = "noisesold|" + G.key_of(NP), []
    def post():
        on_disk.append(G._load()[k]["n"])
        return {"ok": False, "filled": [], "rejected": ["MNQ 03-27: close Rejected - stop kept"], "not_flat_after": []}
    told, sent = _send(monkeypatch, tmp_path, _bridge(after=(NP,), orders_after=(NS,)), post)
    st = {}
    G.send_noise_close(NP, st, 5.0)
    assert on_disk == [G.NOISE_TRIES] and st[k]["n"] == 1
    # a strategies list that cannot be read after the sale: not "SOLD"
    told, sent = _send(monkeypatch, tmp_path, _bridge(strat_after=None), lambda: {"ok": True, "filled": ["MNQ 03-27"]})
    G.send_noise_close(NP, {}, 5.0)
    assert len(told) == 1 and "LOOK" in told[0]
    # the real clock, read at the sale and not at the start of the pass
    real = REAL_TO_CLOSE
    for sec, want in ((0, 1), (55, 1), (59, 0)):
        told, sent = _send(monkeypatch, tmp_path, _bridge(), lambda: {"ok": True, "filled": ["MNQ 03-27"]})
        monkeypatch.setattr(G, "_to_close", real)
        now = types.SimpleNamespace(now=lambda tz=None: LAST.replace(second=sec, tzinfo=PHX))
        monkeypatch.setattr(G, "dt", types.SimpleNamespace(datetime=now, timedelta=dt.timedelta))
        G.send_noise_close(NP, {}, 5.0)
        assert len(sent) == want, sec


def test_only_ninjatraders_own_simulator(monkeypatch):
    monkeypatch.setattr(G, "LOCAL_SIM", False)
    sold, notes = _last()
    assert sold == [] and len(notes) == 1 and "own simulator" in notes[0][3]


def test_the_phone_address_is_loaded_for_a_note(monkeypatch, tmp_path):
    from tools import nt_readiness
    f = tmp_path / "ntfy.env"
    f.write_text("NTFY_TOPIC=only-a-test\n")
    monkeypatch.setattr(nt_readiness, "NTFY_ENV_PATH", str(f))
    monkeypatch.setenv("NTFY_TOPIC", "x")                               # so that it is put back afterwards
    monkeypatch.delenv("NTFY_TOPIC")
    REAL_PHONE_ENV()
    assert os.environ.get("NTFY_TOPIC") == "only-a-test"


def test_a_note_goes_to_phone_and_inbox_and_a_failed_one_is_a_log_line(monkeypatch, capsys):
    import types
    import api
    for back, want in ((True, 0), (False, 1)):
        got, posts = [], []
        fake = types.SimpleNamespace(push=lambda text, title="", priority="": got.append(title) or back)
        monkeypatch.setitem(sys.modules, "api.ntfy_push", fake)
        monkeypatch.setattr(api, "ntfy_push", fake, raising=False)
        monkeypatch.setattr(G.os, "system", lambda c: posts.append(c) or 0)
        capsys.readouterr()
        G._tell("title", 'said "x" & 5%')
        out = capsys.readouterr().out
        assert got == ["title"] and len(posts) == 1 and "PAPER-NT8" in posts[0] and "&" not in posts[0] and "%" not in posts[0]
        assert out.startswith("PUSH title") and len([ln for ln in out.splitlines() if ln.startswith("push failed")]) == want


def test_a_broken_check_keeps_its_count_and_says_so_once(monkeypatch, tmp_path):
    told, sent = _send(monkeypatch, tmp_path, _bridge(), lambda: {"ok": True})
    k, notes = "noisesold|" + G.key_of(NP), []
    monkeypatch.setattr(G, "save_snapshot", lambda *a, **kw: None)
    monkeypatch.setattr(G, "_phone", lambda title, text: notes.append(title))
    monkeypatch.setattr(G.os, "system", lambda c: 0)
    def broken(*a):
        raise KeyError("x")
    monkeypatch.setattr(G, "noise_close", broken)
    G._save({k: {"n": 2, "at": G.time.time()}})
    G.run_once()
    G.run_once()
    assert G._load()[k]["n"] == 2 and sent == [] and len([t for t in notes if "is broken" in t]) == 1


def test_a_refused_sale_gets_one_more_and_an_unclear_one_none(monkeypatch, tmp_path):
    k = "noisesold|" + G.key_of(NP)
    no = lambda: {"ok": False, "flattened": 0, "filled": [], "rejected": ["MNQ 03-27: close Rejected - stop kept"], "not_flat_after": []}
    told, sent = _send(monkeypatch, tmp_path, _bridge(after=(NP,), orders_after=(NS,)), no)
    st = {}
    G.send_noise_close(NP, st, 5.0)
    assert st[k]["n"] == 1 and told == []
    monkeypatch.setattr(G, "_get", lambda path: _bridge()(path, 0))
    G.send_noise_close(NP, st, 25.0)
    assert st[k]["n"] == 2 and len(sent) == 2
    monkeypatch.undo()
    monkeypatch.setattr(G, "LOCAL_SIM", True)
    monkeypatch.setattr(G, "_phone_env", lambda: None)
    sold, notes = _last(state=st)
    assert sold == [] and len(notes) == 1 and "did not fill it" in notes[0][3]
    def gone():
        raise TimeoutError()
    told, sent = _send(monkeypatch, tmp_path, _bridge(), gone)
    st = {}
    G.send_noise_close(NP, st, 5.0)
    assert st[k]["n"] == G.NOISE_TRIES and "UNCLEAR" in told[0]
    part = lambda: {"ok": False, "flattened": 0, "filled": [], "rejected": ["MNQ 03-27: close PARTIAL 1/3 - stop resized to 2"], "not_flat_after": []}
    told, sent = _send(monkeypatch, tmp_path, _bridge(after=(dict(NP, qty=2),)), part)
    st = {}
    G.send_noise_close(NP, st, 5.0)
    assert "LOOK" in told[0] and st[k]["n"] == G.NOISE_TRIES
    told, sent = _send(monkeypatch, tmp_path, _bridge(), no)
    monkeypatch.setattr(G, "STATE", str(tmp_path / "no" / "s.json"))    # the count cannot be saved: nothing is sent
    G.send_noise_close(NP, {}, 5.0)
    assert sent == []


def test_whole_passes_through_the_last_minutes(monkeypatch, tmp_path):
    """run_once every 20 s from 15:55 to 16:04 with a stand-in bridge that keeps an account. Who sells, when, how often."""
    import types
    monkeypatch.setattr(G, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(G, "last_price", lambda *a, **k: (27200.0, 5))
    monkeypatch.setattr(G, "read_noise_state", lambda path=None: SAVED)
    monkeypatch.setattr(G.os, "system", lambda c: 0)

    def run(orders=(NS,), fills=True, pos=(NP,)):
        acc = {"pos": list(pos), "orders": list(orders)}
        sales, notes, clock = [], [], {"t": 0}
        def get(path):
            if path.startswith("/strategy/params"):
                raise OSError("row not readable")
            return {"/positions": {"positions": list(acc["pos"])}, "/orders": {"orders": list(acc["orders"])}, "/strategies": {"strategies": []}}[path]
        def post(path):
            sales.append(clock["t"])
            if not fills:
                return {"ok": False, "filled": [], "rejected": ["MNQ 03-27: close Rejected - stop kept"], "not_flat_after": []}
            acc.update(pos=[], orders=[])
            return {"ok": True, "filled": ["MNQ 03-27"], "rejected": [], "not_flat_after": []}
        at = lambda tz=None: (dt.datetime(2026, 12, 30, 13, 55) + dt.timedelta(seconds=clock["t"])).replace(tzinfo=PHX)
        monkeypatch.setattr(G, "STATE", str(tmp_path / f"s{G.time.perf_counter_ns()}.json"))
        monkeypatch.setattr(G, "_get", get)
        monkeypatch.setattr(G, "_post", post)
        monkeypatch.setattr(G, "_phone", lambda title, text: notes.append((clock["t"], title)))
        monkeypatch.setattr(G, "dt", types.SimpleNamespace(datetime=types.SimpleNamespace(now=at), timedelta=dt.timedelta))
        monkeypatch.setattr(G, "time", types.SimpleNamespace(time=lambda: 5000.0 + clock["t"]))
        for t in range(5, 540, 20):
            clock["t"] = t
            G.run_once()
        return sales, notes

    real_time = G.time
    sales, notes = run()                                                # its stop works: 15:59:05, once, and it is told
    assert sales == [245] and len([n for n in notes if "SOLD" in n[1]]) == 1 and not [n for n in notes if "stays open" in n[1]]
    monkeypatch.setattr(G, "time", real_time)
    sales, notes = run(fills=False)                                     # refused: two tries, then one note after the close
    assert sales == [245, 265] and [n[0] for n in notes if "stays open" in n[1]] == [305]
    monkeypatch.setattr(G, "time", real_time)
    assert run(orders=())[0] == [5]                                     # no stop: the older rule at 15:55, and only that one
    monkeypatch.setattr(G, "time", real_time)
    sales, notes = run(pos=(NP, NQP))                                   # ENGU-Q's trade beside it: nothing is sold
    assert sales == [] and len([n for n in notes if "stays open" in n[1]]) == 1
