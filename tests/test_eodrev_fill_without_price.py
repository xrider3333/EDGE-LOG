"""PICK6 #511: a fill Webull reports WITHOUT a price is still a fill (old fault, 2026-12-30):
it counted as 0 shares, was never sold, and nobody was told."""
from types import SimpleNamespace

import _webull_stand_in as W
from _webull_stand_in import at
from api import eodrev_exec as ex


def _go(tmp_path, monkeypatch, **kw):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, **kw)
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock)
    return wb, rec, notes


def _sold(wb):
    return {x: q for t, x, _, q in wb.taken if x.endswith("-X") and t == "15:59:50"}


def test_all_six_are_sold_at_the_normal_time(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, no_price=True)
    assert len(_sold(wb)) == 6 and wb.held() == {} and notes == []
    assert all(e["filled_qty"] == e["qty"] == e["exit_filled"] for e in rec["entries"])


def test_a_part_fill_sells_only_the_part(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, no_price=True, fill={"L1-O": 5})
    assert _sold(wb)["L1-X"] == 5 and wb.held() == {}


def test_a_refused_entry_takes_its_unpriced_partner_back(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, no_price=True, send={"S1-O": "refused"})
    assert [x for _, x, _, _ in wb.taken if x.endswith("-UW")] == ["L1-UW"] and wb.held() == {}


def test_filled_without_a_number_is_the_whole_order(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, no_count=True)
    assert len(_sold(wb)) == 6 and wb.held() == {}


def test_working_without_a_number_is_said_and_not_guessed(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, no_count=True, fill={"L1-O": 5})
    assert "L1-X" not in _sold(wb) and wb.held() == {"AAPL": 5}
    assert any("AAPL" in n and "check the account" in n for n in notes)


def test_price_is_the_average_of_the_priced_parts():
    parts = {"a": {"status": "FILLED", "filled": 3, "price": 10.0},
             "b": {"status": "FILLED", "filled": 2, "price": None}}
    ad = SimpleNamespace(effective_mode=lambda: ("PAPER", ""), _client=lambda m: None,
                         _account_id=lambda m, c: "A", _lookup_order=lambda c, a, k, detail: parts[k])
    ans = ex.lookup(ad, {"parts": [{"client_order_id": "a"}, {"client_order_id": "b"}]})
    assert ans == {"status": "FILLED", "filled": 5.0, "price": 10.0}
