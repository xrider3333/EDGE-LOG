"""COMBINED ORDERS (2026-12-15, OWNER GO via MANAGER) -- api.webull_orders' half.

Several legs acting on one signal (NOISE #382 / NOISE555 / NOISE545) used to send one order each,
one after another (~1 s apart at Webull: 2026-12-09 10:30 ET filled :01 / :02 / :03).
place_stock_orders_combined sends ONE order for a same-direction burst and books every leg as if
it had sent its own: each leg keeps its own signal id / client_order_id, record, order part and
books; a lookup of a leg id asks Webull for the combined order and answers for the leg alone
(allocate_fill: pro rata, one share at a time, ties to the earlier leg).

FakeClient (tests/test_webull_orders_never_guesses.py's, copied -- no test module imports
another) scripts Webull: place_order behaviours in order ("ack" = SUBMITTED, "filled" = FILLED,
or an exception to raise) and get_order_detail answers per client_order_id. No SDK, network or
credentials; tests/conftest.py makes the order path's own waits instant.
"""
import json
from unittest.mock import MagicMock

import pytest

from api import webull_orders as WO

NOOP = lambda *a, **k: None  # noqa: E731
REFUSED_417 = "ServerException: HTTP Status: 417, Code: OPENAPI_TEST_REFUSAL, Msg: no"


class _Resp:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


def od(status, filled, px=None):
    d = {"status": status, "filled_quantity": str(filled)}
    if px is not None:
        d["filled_price"] = str(px)
    return d


class FakeClient:
    def __init__(self):
        self.place = []
        self.detail = {}
        self.sent = []
        self.detail_calls = []
        self.account_v2 = MagicMock()
        self.account_v2.get_account_list.return_value.json.return_value = {
            "data": [{"account_id": "ACCT1", "account_class": "INDIVIDUAL_MARGIN"}]}
        self.account_v2.get_account_position.side_effect = lambda acct: _Resp({"data": []})
        self.order_v3 = MagicMock()
        self.order_v3.place_order.side_effect = self._place
        self.order_v3.get_order_detail.side_effect = self._detail

    def _place(self, account_id, orders):
        o = orders[0]
        self.sent.append((o["client_order_id"], o["side"], int(o["quantity"])))
        b = self.place.pop(0) if self.place else "ack"
        if isinstance(b, Exception):
            raise b
        filled = b == "filled"
        return _Resp({"client_order_id": o["client_order_id"], "orders": [{
            "client_order_id": o["client_order_id"],
            "status": "FILLED" if filled else "SUBMITTED",
            "quantity": o["quantity"],
            "filled_quantity": o["quantity"] if filled else "0",
            "filled_price": "500.0" if filled else None}]})

    def _detail(self, account_id, coid):
        self.detail_calls.append(coid)
        answers = self.detail.get(coid) or self.detail.get("*") or [RuntimeError("ORDER_NOT_FOUND")]
        a = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(a, Exception):
            raise a
        return _Resp({"client_order_id": coid, "orders": [dict(a, client_order_id=coid)]})


def _adapter(tmp_path, monkeypatch, **rails):
    cfg = WO.load_config("__no_such_file__")
    cfg["mode"] = "PAPER"
    cfg["rails"].update(session_start="00:00", session_end="23:59",
                        max_shares_per_leg=100, max_total_position_shares=500)
    cfg["rails"].update(rails)
    for k, name in (("state_path", "state.json"), ("paper_keys_path", "paper_keys.json"),
                    ("live_keys_path", "live_keys.json"), ("arm_live_file", "ARM_LIVE"),
                    ("kill_file", "KILL")):
        cfg[k] = str(tmp_path / name)
    with open(cfg["paper_keys_path"], "w", encoding="utf-8") as f:
        json.dump({"app_key": "AK", "app_secret": "AS"}, f)
    adapter = WO.OrderAdapter(config=cfg, log=NOOP)
    fake = FakeClient()
    monkeypatch.setattr(adapter, "_build_client", lambda mode: fake)
    return adapter, fake


def _seed(adapter, leg, qty):
    adapter._state.setdefault("broker_sent_positions", {})[leg] = {
        "symbol": "QQQ", "qty": qty, "account_id": "ACCT1"}
    adapter._state.setdefault("believed_positions", {})[leg] = {"symbol": "QQQ", "qty": qty}
    adapter._state.setdefault("open_legs", {})[leg] = True


def _sent(adapter, leg):
    return (adapter._state.get("broker_sent_positions") or {}).get(leg, {}).get("qty", 0)


def _believed(adapter, leg):
    return (adapter._state.get("believed_positions") or {}).get(leg, {}).get("qty", 0)


LEGS = (("NOISE", 10), ("NOISE555", 4), ("NOISE545", 14))


def _reqs(side="BUY", intent="OPEN", legs=LEGS, tag="O"):
    return [{"leg": leg, "signal_id": f"qx{leg}T1{tag}", "side": side, "qty": q,
             "intent": intent} for leg, q in legs]


def _combined(adapter, reqs, **kw):
    return adapter.place_stock_orders_combined(reqs, symbol="QQQ", **kw)


# -- allocation ---------------------------------------------------------------------------

def test_allocate_fill_full_and_exact_pro_rata():
    assert WO.allocate_fill([10, 4, 14], 28) == [10, 4, 14]
    assert WO.allocate_fill([10, 4, 14], 14) == [5, 2, 7]
    assert WO.allocate_fill([10, 10, 10], 15) == [5, 5, 5]
    assert WO.allocate_fill([10, 4, 14], 0) == [0, 0, 0]
    assert WO.allocate_fill([10, 4, 14], 99) == [10, 4, 14]      # never past a leg's qty


def test_allocate_fill_remainder_goes_to_the_earlier_leg():
    assert WO.allocate_fill([10, 10, 10], 16) == [6, 5, 5]
    assert WO.allocate_fill([10, 10, 10], 17) == [6, 6, 5]
    assert WO.allocate_fill([5, 5], 1) == [1, 0]


def test_allocate_fill_is_monotone_and_close_to_pro_rata():
    for qtys in ([10, 4, 14], [6] * 7, [1, 2, 3], [13, 7], [10, 5, 5, 1]):
        prev = [0] * len(qtys)
        tot = sum(qtys)
        for f in range(tot + 1):
            a = WO.allocate_fill(qtys, f)
            assert sum(a) == f
            assert all(x >= p for x, p in zip(a, prev)), (qtys, f, prev, a)   # never takes back
            assert all(abs(x - f * q / tot) < 1.0 + 1e-9 for x, q in zip(a, qtys)), (qtys, f, a)
            prev = a


def test_allocate_fill_reads_bad_input_as_nothing():
    assert WO.allocate_fill([10, 4], None) == [0, 0]
    assert WO.allocate_fill([10, 4], "x") == [0, 0]
    assert WO.allocate_fill([10, 4], -3) == [0, 0]
    assert WO.allocate_fill([10, 4], "7.0") == [5, 2]


def test_combined_id_is_deterministic_32_alnum_and_never_a_leg_shape():
    a = WO._combined_client_order_id(["qxA", "qxB"])
    assert a == WO._combined_client_order_id(["qxA", "qxB"]) and len(a) == 32
    assert a.isalnum() and a.startswith("qc")
    assert a != WO._combined_client_order_id(["qxB", "qxA"])


# -- the full path ------------------------------------------------------------------------

def test_three_legs_one_order_each_booked_as_its_own(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    fake.place = ["filled"]
    recs = _combined(adapter, _reqs())
    combo = WO._combined_client_order_id([f"qx{leg}T1O" for leg, _q in LEGS])
    assert fake.sent == [(combo, "BUY", 28)]                       # ONE order for 28
    for (leg, q), rec in zip(LEGS, recs):
        assert rec["ok"] is True and rec["sent"] is True and rec["mode"] == "PAPER"
        assert rec["leg"] == leg and rec["qty"] == q
        assert rec["client_order_id"] == f"qx{leg}T1O"             # the leg's own id, as always
        assert rec["combined"]["client_order_id"] == combo and rec["combined"]["qty"] == 28
        assert len(rec["parts"]) == 1 and rec["parts"][0]["client_order_id"] == f"qx{leg}T1O"
        assert (_sent(adapter, leg), _believed(adapter, leg)) == (q, q)
        part = adapter._state["order_parts"][f"qx{leg}T1O"]
        assert (part["booked"], part["pending"], part["combo"]) == (q, False, combo)
        assert part.get("final_status") == "FILLED"
        # the ack, rewritten for the leg: its id, its qty, its fill
        fields = WO.order_status_fields(rec["response"], rec["client_order_id"])
        assert (fields["status"], fields["filled_quantity"]) == ("FILLED", str(q))
    assert adapter._state["combo_orders"][combo]["legs"] == [[f"qx{leg}T1O", q] for leg, q in LEGS]
    assert set(adapter._state["open_legs"]) == {"NOISE", "NOISE555", "NOISE545"}


def test_a_repeat_of_the_same_burst_sends_nothing(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _combined(adapter, _reqs())
    again = _combined(adapter, _reqs())
    assert len(fake.sent) == 1 and all(r["duplicate"] for r in again)


def test_order_status_of_a_leg_answers_for_the_leg_alone(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _combined(adapter, _reqs())
    combo = adapter._state["orders"]["qxNOISET1O"]["combined"]["client_order_id"]
    fake.detail[combo] = [dict(od("PARTIAL_FILLED", 14, 501.25), quantity="28",
                               fees=[{"type": "SEC", "actual_value": "0.28"}])]
    got = {}
    for leg, q in LEGS:
        res = adapter.order_status(f"qx{leg}T1O")
        assert res["ok"] and res["combined_order_id"] == combo
        f = WO.order_status_fields(res["response"], f"qx{leg}T1O")
        assert WO._order_item(res["response"], f"qx{leg}T1O")["client_order_id"] == f"qx{leg}T1O"
        assert f["filled_price"] == "501.25"                        # the same average price
        got[leg] = (f["status"], f["filled_quantity"], WO.fees_total(f))
    # fees shared by filled shares: 0.28 over 14 filled = 0.02 a share
    assert got == {"NOISE": ("PARTIAL_FILLED", "5", 0.1), "NOISE555": ("PARTIAL_FILLED", "2", 0.04),
                   "NOISE545": ("PARTIAL_FILLED", "7", 0.14)}
    assert set(fake.detail_calls) == {combo}                        # Webull only ever asked for it


def test_a_dead_partial_fill_is_shared_pro_rata_by_every_booking_path(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    legs = (("NOISE", 10), ("NOISE555", 10), ("NOISE545", 10))
    _combined(adapter, _reqs(legs=legs))
    combo = adapter._state["orders"]["qxNOISET1O"]["combined"]["client_order_id"]
    fake.detail[combo] = [od("CANCELLED", 16)]
    # fill capture's hook, fed what order_status says for each leg
    for leg, _q in legs:
        f = WO.order_status_fields(adapter.order_status(f"qx{leg}T1O")["response"], f"qx{leg}T1O")
        adapter.apply_order_outcome(f"qx{leg}T1O", f["status"], f["filled_quantity"])
    assert [_sent(adapter, leg) for leg, _q in legs] == [6, 5, 5]
    assert [_believed(adapter, leg) for leg, _q in legs] == [6, 5, 5]


def test_the_pending_pass_settles_each_leg_from_the_one_order(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    fake.place = [RuntimeError("Read timed out")]
    combo = WO._combined_client_order_id([f"qx{leg}T1O" for leg, _q in LEGS])
    fake.detail[combo] = [RuntimeError("not visible yet")]
    recs = _combined(adapter, _reqs())
    for rec in recs:
        assert rec["ok"] is False and rec["sent"] is True and rec["outcome"] == "UNKNOWN"
        assert rec["parts"][0]["outcome"] == "UNKNOWN"
        assert adapter._state["order_parts"][rec["client_order_id"]]["pending"] is True
    assert [_sent(adapter, leg) for leg, _q in LEGS] == [0, 0, 0]
    fake.detail[combo] = [od("CANCELLED", 21)]
    for _ in LEGS:                                   # one PENDING lookup per reconcile pass
        adapter._resolve_pending(fake)
    assert [_sent(adapter, leg) for leg, _q in LEGS] == WO.allocate_fill([10, 4, 14], 21)
    events = adapter.take_part_events()
    assert sorted(e["leg"] for e in events) == sorted(leg for leg, _q in LEGS)
    assert all(not p["pending"] for p in adapter._state["order_parts"].values())


def test_a_raised_send_that_webull_shows_filled_is_ok_for_every_leg(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    fake.place = [RuntimeError("Read timed out")]
    combo = WO._combined_client_order_id([f"qx{leg}T1O" for leg, _q in LEGS])
    fake.detail[combo] = [od("FILLED", 28)]
    recs = _combined(adapter, _reqs())
    assert all(r["ok"] and r["parts"][0]["resolved_by_lookup"] == "FILLED" for r in recs)
    assert [_sent(adapter, leg) for leg, _q in LEGS] == [10, 4, 14]
    assert len(fake.sent) == 1


def test_a_raised_send_webull_shows_dead_part_filled_books_each_share(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    fake.place = [RuntimeError("Read timed out")]
    combo = WO._combined_client_order_id([f"qx{leg}T1O" for leg, _q in LEGS])
    fake.detail[combo] = [od("CANCELLED", 14)]
    recs = _combined(adapter, _reqs())
    assert [r["parts"][0]["outcome"] for r in recs] == ["CANCELLED"] * 3
    assert [r["parts"][0]["filled"] for r in recs] == [5, 2, 7]
    assert [_sent(adapter, leg) for leg, _q in LEGS] == [5, 2, 7]


def test_a_4xx_refuses_every_leg_and_moves_no_book(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    fake.place = [RuntimeError(REFUSED_417)]
    recs = _combined(adapter, _reqs())
    for rec in recs:
        assert rec["ok"] is False and rec["sent"] is True and rec["http_status"] == 417
        assert "OPENAPI_TEST_REFUSAL" in rec["error"] and rec.get("outcome") is None
        assert adapter._state["order_parts"][rec["client_order_id"]]["pending"] is False
    assert [_sent(adapter, leg) for leg, _q in LEGS] == [0, 0, 0]
    assert fake.detail_calls == []                                  # a 4xx is a definite answer


def test_a_blocked_leg_gets_its_own_record_and_the_rest_combine(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _seed(adapter, "NOISE555", 4)                                    # one_open_position_per_leg
    recs = _combined(adapter, _reqs())
    assert recs[1]["mode"] == "BLOCKED" and "one_open_position_per_leg" in recs[1]["reason"]
    assert "combined" not in recs[1]
    combo = WO._combined_client_order_id(["qxNOISET1O", "qxNOISE545T1O"])
    assert fake.sent == [(combo, "BUY", 24)]
    assert recs[0]["ok"] and recs[2]["ok"] and _sent(adapter, "NOISE555") == 4


def test_only_one_leg_left_goes_alone_under_its_own_id(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _seed(adapter, "NOISE555", 4)
    _seed(adapter, "NOISE545", 14)
    recs = _combined(adapter, _reqs())
    assert fake.sent == [("qxNOISET1O", "BUY", 10)]
    assert recs[0]["ok"] and "combined" not in recs[0]
    assert not adapter._state.get("combo_orders")


def test_the_total_cap_counts_the_legs_before_it(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch, max_total_position_shares=25)
    recs = _combined(adapter, _reqs(legs=(("NOISE", 10), ("NOISE555", 10), ("NOISE545", 10))))
    assert [r["mode"] for r in recs] == ["PAPER", "PAPER", "BLOCKED"]
    assert "exceeds max_total_position_shares" in recs[2]["reason"]
    assert [s[1:] for s in fake.sent] == [("BUY", 20)]


def test_opposite_sides_are_never_netted(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    reqs = [{"leg": "NOISE", "signal_id": "qxA", "side": "BUY", "qty": 10, "intent": "OPEN"},
            {"leg": "ORB", "signal_id": "qxB", "side": "SHORT", "qty": 10, "intent": "OPEN"}]
    recs = _combined(adapter, reqs)
    assert [s[0] for s in fake.sent] == ["qxA", "qxB"]             # two orders, their own ids
    assert all("combined" not in r for r in recs)


def test_a_total_that_would_cross_zero_goes_one_at_a_time(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _seed(adapter, "NOISE", 10)                    # account long 10
    reqs = [{"leg": "NOISE", "signal_id": "qxNC", "side": "SELL", "qty": 10, "intent": "CLOSE"},
            {"leg": "ORB", "signal_id": "qxOO", "side": "SHORT", "qty": 10, "intent": "OPEN"}]
    recs = _combined(adapter, reqs)
    assert fake.sent == [("qxNC", "SELL", 10), ("qxOO", "SHORT", 10)]
    assert all(r["ok"] and "combined" not in r for r in recs)
    assert (_sent(adapter, "NOISE"), _sent(adapter, "ORB")) == (0, -10)


def test_closes_combine_and_each_is_clamped_to_its_own_held(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    for leg, q in LEGS:
        _seed(adapter, leg, q)
    legs = (("NOISE", 10), ("NOISE555", 6), ("NOISE545", 14))       # NOISE555 asks 6, holds 4
    recs = _combined(adapter, _reqs(side="SELL", intent="CLOSE", legs=legs, tag="C"))
    assert [s[1:] for s in fake.sent] == [("SELL", 28)]
    assert recs[1]["qty"] == 4 and recs[1]["qty_requested"] == 6
    assert [_sent(adapter, leg) for leg, _q in LEGS] == [0, 0, 0]
    assert adapter._state.get("open_legs") == {}


def test_a_close_with_nothing_held_is_left_out(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _seed(adapter, "NOISE", 10)
    _seed(adapter, "NOISE545", 14)
    recs = _combined(adapter, _reqs(side="SELL", intent="CLOSE", tag="C"))
    assert recs[1].get("nothing_to_close") is True and recs[1]["sent"] is False
    assert [s[1:] for s in fake.sent] == [("SELL", 24)]


def test_an_error_before_the_send_falls_back_to_single_sends(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    monkeypatch.setattr(adapter, "_combined_send",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    recs = _combined(adapter, _reqs())
    assert [s[0] for s in fake.sent] == [f"qx{leg}T1O" for leg, _q in LEGS]
    assert all(r["ok"] for r in recs)


def test_an_error_after_the_cache_never_resends(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    monkeypatch.setattr(adapter, "_send_combined",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("late boom")))
    recs = _combined(adapter, _reqs())
    assert fake.sent == []
    assert all(r["ok"] is False and r["sent"] is True and "late boom" in r["error"] for r in recs)
    again = _combined(adapter, _reqs())
    assert fake.sent == [] and all(r["duplicate"] for r in again)


def test_off_mode_records_each_leg_alone(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    adapter.cfg["mode"] = "OFF"
    recs = _combined(adapter, _reqs())
    assert fake.sent == [] and [r["mode"] for r in recs] == ["OFF"] * 3
    assert not adapter._state.get("combo_orders")


def test_the_combined_id_is_known_to_the_boot_sweep(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _combined(adapter, _reqs())
    combo = adapter._state["orders"]["qxNOISET1O"]["combined"]["client_order_id"]
    monkeypatch.setattr(adapter, "open_orders", lambda *a, **k: [
        {"client_order_id": combo, "symbol": "QQQ", "side": "BUY", "order_type": "MARKET",
         "status": "SUBMITTED"}])
    out = adapter.boot_sweep()
    assert out["unknown"] == [] and fake.order_v3.cancel_order.call_count == 0


def test_combined_records_are_pruned_with_their_parts(tmp_path, monkeypatch):
    adapter, fake = _adapter(tmp_path, monkeypatch)
    _combined(adapter, _reqs())
    for p in adapter._state["order_parts"].values():
        p["ts"] = 1.0
    for c in adapter._state["combo_orders"].values():
        c["ts"] = 1.0
    adapter._prune_parts()
    assert adapter._state["combo_orders"] == {} and adapter._state["order_parts"] == {}


@pytest.mark.parametrize("st,filled,want", [("FILLED", None, ("FILLED", 4.0)),
                                            ("SUBMITTED", 0, ("SUBMITTED", 0.0)),
                                            ("PARTIAL_FILLED", 27, ("FILLED", 4.0)),
                                            ("REJECTED", 0, ("REJECTED", 0.0)),
                                            ("NOT_FOUND", None, ("NOT_FOUND", None))])
def test_leg_answer(st, filled, want):
    legs = [["a", 10], ["b", 4], ["c", 14]]
    got = WO._leg_answer({"status": st, "filled": filled}, legs, 1)
    assert (got["status"], got["filled"]) == want
    assert WO._leg_answer(None, legs, 1) is None
