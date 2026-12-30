"""PICK6 #511: the six 15:30 entries go on the wire together (2026-12-30; one after another the
last one left 1.65 s late). Only the sending changed: the pair rule, the 15:31 look, the exits
and the restart are judged on the same entry dicts as before."""
import datetime as dt
import json
import threading
import time as _t

import pytest

from api import eodrev_exec as ex
from api import webull_orders as wo
from test_eodrev_exec import ET, CancelAd, _clock_day, _filled, _sig

T = "EODREV-20261116-"


def _wrap(ad, before=None, answer=None):
    orig = ad.place_stock_order

    def place(**k):
        if before:
            before(k)
        rec = orig(**k)
        return answer(k, rec) if answer else rec
    ad.place_stock_order = place
    return ad


def _refuse(*sids):
    return lambda k, rec: (dict(rec, ok=False, reason="417 refused")
                           if k["signal_id"][len(T):] in sids else rec)


def test_six_entries_are_in_flight_together_at_1530(tmp_path, monkeypatch):
    gate = threading.Barrier(6, timeout=5)       # broken unless all six are out at once
    ad = _wrap(CancelAd(), before=lambda k: k["intent"] == "OPEN" and gate.wait())
    rec, ad, sends, _, notes = _clock_day(tmp_path, monkeypatch, _filled, ad=ad)
    opens = [(t, sid) for t, sid, _ in sends if sid.endswith("-O")]
    assert not gate.broken and len(opens) == 6 and {t for t, _ in opens} == {"15:30:00"}
    assert [e["leg"][-2:] for e in rec["entries"]] == ["L1", "L2", "L3", "S1", "S2", "S3"]
    assert rec["entries"][0]["open_spread"]["n"] == 6 and not notes


def test_the_orders_themselves_are_the_old_ones(tmp_path, monkeypatch):
    _, ad, _, _, _ = _clock_day(tmp_path, monkeypatch, _filled)
    got = {k["signal_id"][len(T):]: k for k in ad.sent if k["intent"] == "OPEN"}
    assert sorted(got) == ["L1-O", "L2-O", "L3-O", "S1-O", "S2-O", "S3-O"]
    assert got["L1-O"] == {"leg": "EODREV_L1", "signal_id": T + "L1-O", "symbol": "AAPL",
                           "side": "BUY", "qty": 14, "intent": "OPEN", "order_type": "MARKET",
                           "tif": "DAY", "wire_unlocked": True}
    assert got["S1-O"]["side"] == "SHORT" and got["S1-O"]["symbol"] == "JPM"


def test_one_slow_entry_holds_up_no_other(tmp_path, monkeypatch):
    others, seen = threading.Semaphore(0), []

    def before(k):
        if k["intent"] != "OPEN":
            return
        if k["signal_id"] == T + "L1-O":          # L1 comes back only after the five others left
            for _ in range(5):
                assert others.acquire(timeout=5)
            seen.append("L1 last")
        else:
            others.release()
    rec, _, _, _, _ = _clock_day(tmp_path, monkeypatch, _filled, ad=_wrap(CancelAd(), before))
    assert seen == ["L1 last"] and all(e["open_ok"] for e in rec["entries"])


def test_an_entry_that_raises_is_refused_and_the_others_stand(tmp_path, monkeypatch):
    def before(k):
        if k["signal_id"] == T + "S2-O":
            raise RuntimeError("boom")
    rec, ad, sends, _, notes = _clock_day(tmp_path, monkeypatch, _filled,
                                          ad=_wrap(CancelAd(), before))
    assert rec["one_sided"]["refused"] == ["EODREV_S2"]
    assert rec["one_sided"]["unwound"] == ["EODREV_L2"] and len(notes) == 1
    assert sum(1 for _, sid, _ in sends if sid.endswith("-X")) == 4


def test_the_partner_is_taken_back_no_sooner_than_before(tmp_path, monkeypatch):
    ad = _wrap(CancelAd(), answer=_refuse("S3-O"))
    rec, ad, sends, looks, _ = _clock_day(tmp_path, monkeypatch, _filled, ad=ad)
    assert [(t, s[len(T):]) for t, s, _ in sends if s.endswith("-UW")] == [("15:30:02", "L3-UW")]
    assert [t for t, s in looks if s == T + "L3-O"][0] == "15:30:02"


def test_no_refusal_no_wait(tmp_path, monkeypatch):
    _, _, _, looks, _ = _clock_day(tmp_path, monkeypatch, _filled)
    assert min(t for t, _ in looks) == "15:31:00"


def test_the_basket_is_on_disk_before_the_partner_is_touched(tmp_path, monkeypatch):
    held = []
    ad = _wrap(CancelAd(), answer=_refuse("S1-O"))
    orig = ad.cancel_order

    def cancel(sid):
        held.append(json.load(open(ex.paths(str(tmp_path))["state"]))["open_basket"])
        return orig(sid)
    ad.cancel_order = cancel
    _clock_day(tmp_path, monkeypatch, _filled, ad=ad)
    assert [e["open_ok"] for e in held[0]["entries"]] == [True, True, True, False, True, True]


@pytest.mark.parametrize("bad", [None, "S2"])
def test_real_adapter_books_all_six_and_sends_each_once(tmp_path, monkeypatch, bad):
    """The real OrderAdapter behind run_day, Webull's client replaced: six orders overlap on
    the wire, each goes out once, and the books hold exactly what was accepted."""
    from unittest.mock import MagicMock
    cfg = wo.load_config("__no_such_file__")
    cfg["mode"] = "PAPER"
    cfg["rails"].update(session_start="00:00", session_end="23:59", max_shares_per_leg=2000,
                        max_total_position_shares=100000, one_open_position_per_leg=True)
    for k in ("state_path", "paper_keys_path", "live_keys_path", "arm_live_file", "kill_file"):
        cfg[k] = str(tmp_path / k)
    with open(cfg["paper_keys_path"], "w") as f:
        json.dump({"app_key": "AK", "app_secret": "AS"}, f)
    client, lock, live, ids = MagicMock(), threading.Lock(), {"now": 0, "peak": 0}, []
    client.account_v2.get_account_list.return_value.json.return_value = {
        "data": [{"account_id": "ACCT1", "account_class": "INDIVIDUAL_MARGIN"}]}

    class Refused(Exception):
        status_code = 417
        http_status = 417

    def place(acct, orders):
        o = orders[0]
        with lock:
            ids.append(o["client_order_id"])
            live["now"] += 1
            live["peak"] = max(live["peak"], live["now"])
        _t.sleep(0.25)
        with lock:
            live["now"] -= 1
        if bad and o["client_order_id"] == f"{T}{bad}-O":
            raise Refused("HTTP Status: 417 refused")
        r = MagicMock()
        r.json.return_value = {"status": "SUBMITTED"}
        return r
    client.order_v3.place_order.side_effect = place
    ad = wo.OrderAdapter(config=cfg, log=lambda *a, **k: None)
    monkeypatch.setattr(ad, "_build_client", lambda mode: client)
    monkeypatch.setattr(wo, "_definite_refusal", lambda e: isinstance(e, Refused))
    plan = ex.plan_entries(_sig(str(tmp_path)), dict(ex.DEFAULTS), dt.date(2026, 11, 16))
    ex._warm(ad)
    entries = ex._open_all(ad, plan, dt.date(2026, 11, 16), lambda *a: None)
    assert live["peak"] >= 2 and sorted(ids) == sorted(set(ids)) and len(ids) == 6
    ok = {e["leg"] for e in entries if e["open_ok"]}
    assert len(ok) == (5 if bad else 6)
    sent = {leg: p["qty"] for leg, p in ad._state["broker_sent_positions"].items() if p["qty"]}
    assert sent == {e["leg"]: e["qty"] * (1 if e["side"] == "long" else -1)
                    for e in entries if e["leg"] in ok}
    assert set(json.load(open(cfg["state_path"]))["open_legs"]) == ok
    again = ex._open_all(ad, plan, dt.date(2026, 11, 16), lambda *a: None)
    assert len(ids) == 6 and all(e["open_rec"].get("duplicate") for e in again)  # never twice
