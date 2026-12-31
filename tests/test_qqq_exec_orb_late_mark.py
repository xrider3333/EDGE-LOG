"""Board 453: an ORB entry sent more than 60 s after its signal bar is LATE -- judged and
counted, never excused as a breakout-level design gap. Prices are the real November rows."""
import pytest

from api import qqq_exec as qe

NOOP = lambda *a, **k: None  # noqa: E731


def _verdict(monkeypatch, tid, ts, bt, wb, prev_close, minute, intent="OPEN", buy=True, orders=()):
    ep = qe._et_epoch(ts)
    m = int(ep // 60 * 60)
    monkeypatch.setattr(qe, "_broker_order_for", lambda t, i, b: {"ts_et": ts})
    bars = {m - 60: (prev_close,) * 4, m: minute}
    edge = round((bt - wb) if buy else (wb - bt), 4)
    s = {"bt": bt, "wb": wb, "fs": "ok", "why": "", "edge": edge, "dsg": 0.0, "slp": edge, "unx": 0.0}
    v = qe._fill_verdict({"leg": "ORB", "trade_id": tid}, intent, s, None, {},
                         {"bars": bars, "orders": [("ORB", ep, a) for a in orders]})
    return dict(s, **v)


# (trade id, sent, backtest, fill, close of the minute before, send minute o/h/l/c, buy, ok, hatch)
NOV = [
    ("ORB_R6-20261103T144000Z-L", "2026-11-03 09:50:12", 686.94, 686.30, 686.45,
     (686.505, 686.56, 685.65, 685.704), True, False, False),
    ("ORB_R6-20261104T144000Z-L", "2026-11-04 09:50:10", 697.59, 697.40, 697.915,
     (697.92, 697.92, 696.38, 696.88), True, True, False),
    ("ORB_R6-20261105T144000Z-S", "2026-11-05 09:50:08", 671.10, 669.80, 669.5999,
     (669.61, 671.2, 669.4, 669.585), False, False, True),
    ("ORB_R6-20261109T144000Z-L", "2026-11-09 09:50:08", 670.5474, 672.00, 671.9933,
     (671.9112, 672.0, 671.3028, 671.685), True, False, True),
]


@pytest.mark.parametrize("tid,ts,bt,wb,prev,minute,buy,ok,hatch", NOV)
@pytest.mark.parametrize("orders", [(), (308.0,)])
def test_the_four_november_orders_are_late_and_judged(monkeypatch, tid, ts, bt, wb, prev, minute,
                                                      buy, ok, hatch, orders):
    v = _verdict(monkeypatch, tid, ts, bt, wb, prev, minute, buy=buy, orders=orders)
    assert v["orb_breakout_gap_design"] is False
    assert 305 <= v["late_order_s"] <= 315
    # the on-time band even when the ledger knows the 308 s: that band would be about $1.79
    assert v["parity_band_c"] == pytest.approx(qe.parity_band_ps(None), abs=1e-4)
    assert v["parity_ok"] is ok and v["hatch_worse"] is hatch


@pytest.mark.parametrize("tid,ts,bt,wb,minute,buy", [
    ("ORB_R6-20261125T144000Z-S", "2026-11-25 09:45:00", 608.67, 608.59,
     (608.625, 610.03, 607.76, 609.9), False),
    ("ORB_R6-20261218T144000Z-L", "2026-12-18 09:45:00", 667.83, 667.87,
     (667.845, 667.96, 666.93, 667.32), True)])
def test_on_time_orders_stay_as_they_were(monkeypatch, tid, ts, bt, wb, minute, buy):
    v = _verdict(monkeypatch, tid, ts, bt, wb, bt, minute, buy=buy)
    assert "late_order_s" not in v and v["orb_breakout_gap_design"] is False
    assert v["parity_ok"] is True and v["hatch_worse"] is False


def test_sixty_seconds_is_the_limit(monkeypatch):
    tid = "ORB_R6-20261105T144000Z-S"
    minute = (671.0, 671.5, 669.0, 670.0)
    at = _verdict(monkeypatch, tid, "2026-11-05 09:46:00", 671.10, 669.80, 670.0, minute, buy=False)
    assert "late_order_s" not in at and at["orb_breakout_gap_design"] is True
    over = _verdict(monkeypatch, tid, "2026-11-05 09:46:01", 671.10, 669.80, 670.0, minute, buy=False)
    assert over["late_order_s"] == 61 and over["orb_breakout_gap_design"] is False
    assert over["hatch_worse"] is True


@pytest.mark.parametrize("tid", ["", "x", "ORB_R6-20261399T144000Z-L"])
def test_unreadable_trade_id_keeps_todays_reading(monkeypatch, tid):
    v = _verdict(monkeypatch, tid, "2026-11-05 09:50:08", 671.10, 669.80, 669.5999,
                 (669.61, 671.2, 669.4, 669.585), buy=False)
    assert "late_order_s" not in v
    if tid:
        assert v["orb_breakout_gap_design"] is True


def test_an_exit_is_never_a_late_entry(monkeypatch):
    v = _verdict(monkeypatch, "ORB_R6-20261105T144000Z-S", "2026-11-05 15:59:02", 647.83, 648.05,
                 647.8, (647.9, 648.3, 647.5, 648.0), intent="CLOSE")
    assert "late_order_s" not in v


def test_off_tape_late_fill_is_still_not_judged(monkeypatch):
    v = _verdict(monkeypatch, "ORB_R6-20261105T144000Z-S", "2026-11-05 09:50:08", 671.10, 660.0,
                 669.5999, (669.61, 671.2, 669.4, 669.585), buy=False)
    assert v["off_tape"] is True and v["parity_ok"] is None and v["late_order_s"] == 308


def test_the_row_is_flagged_and_says_late(monkeypatch):
    en = _verdict(monkeypatch, *NOV[2][:6], buy=False)
    none = {"bt": None, "wb": None, "edge": None, "dsg": 0.0, "slp": 0.0, "unx": 0.0,
            "why": "nofill", "fs": ""}
    monkeypatch.setattr(qe, "_side_parity", lambda r, i, b, e: dict(en if i == "OPEN" else none))
    monkeypatch.setattr(qe, "_fill_verdict", lambda *a, **k: {})
    out = qe._broker_trade_parity({"trade_id": NOV[2][0], "leg": "ORB", "shares": "10"}, {}, log=NOOP)
    assert out["broker_parity_ok"] is False and out["fill_parity_hatch"] is True
    assert out["fill_parity_orb_design"] is False
    assert out["broker_parity_note"].startswith("LATE ORDER, sent 308 s after its bar closed -- FLAGGED")
    parts = qe._pack_side(out["fp"]["en"]).split("|")
    assert len(parts) == 12 and parts[9] == "0" and parts[11] == "0"
