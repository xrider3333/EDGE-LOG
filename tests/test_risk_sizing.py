"""augur_engine/risk_sizing.py - RISK-% sizing (board 132, owner 11-22). Hand-computed fixture.

Fixture: NQ point value $20, cost 0.5 pts, start $30,000, 1 % risk.
  T1 enters t=1 (nothing banked): equity 30,000 -> risk $300 / (15 pts x $20) = 1.0 -> +10 gross x 20 x 1 - 0.5 x 20 x 1 = +190
  T2 enters t=3 (T1 banked):      equity 30,190 -> $301.90 / (7 x 20) = 2.156 -> 2.1 MNQ steps -> -20 x 20 x 2.1 - 21 = -861
  T3 enters t=3.5, T2 STILL OPEN: equity 30,190 -> $301.90 / (100 x 20) = 0.151 -> 0.1 -> +5 x 20 x 0.1 - 1 = +9
  T4 enters t=7:                  equity 29,338 -> $293.38 / (400 x 20) = 0.037 -> 0 -> SKIPPED
  T5 no stop. size_chain given a stand-in of 20.5 pts: $293.38 / (20.5 x 20) = 0.716 -> 0.7 -> +3 x 20 x 0.7 - 7 = +35.
     sizing_table gives none (owner question 13 D, 12-24): with T5 in the list it has no RISK column.
  net -627, taken 4, skipped 1, max 2.1 contracts, worst fall $861 from the $30,190 high = 2.852 %.
FIXED 1: +190, -410, +90, +30, +50 = -50."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from augur_engine import risk_sizing as RS  # noqa: E402

TR = [
    {"e": 1.0, "x": 2.0, "p": 9.5, "z": 1, "r": 15.0, "d": "2024-01-02"},
    {"e": 3.0, "x": 4.0, "p": -20.5, "z": 1, "r": 7.0, "d": "2024-01-03"},
    {"e": 3.5, "x": 6.0, "p": 4.5, "z": 1, "r": 100.0, "d": "2024-01-04"},
    {"e": 7.0, "x": 8.0, "p": 1.5, "z": 1, "r": 400.0, "d": "2024-01-04"},
    {"e": 9.0, "x": 10.0, "p": 2.5, "z": 1, "r": None, "d": "2024-01-05"},
]
DAYS = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]


def test_contracts_floor_to_micro_and_cap():
    assert RS.contracts_for(30_000, 0.01, 15, 20) == 1.0
    assert RS.contracts_for(30_190, 0.01, 7, 20) == 2.1
    assert RS.contracts_for(29_338, 0.01, 400, 20) == 0.0
    assert RS.contracts_for(30_000, 0.03, 0.5, 20) == 10.0          # 90 -> owner cap 10
    assert RS.contracts_for(-5, 0.01, 10, 20) == 0.0
    assert RS.contracts_for(30_000, 0.01, None, 20) == 0.0


def test_worst_loss_pts():
    assert RS.worst_loss_pts([1, -2, -6, 3]) == 6.0
    assert RS.worst_loss_pts([1, 2]) is None


def test_median_loss_pts():
    assert RS.median_loss_pts([1, -2, -6, 3]) == 4.0
    assert RS.median_loss_pts([1, 2]) is None


def test_one_pct_hand_computed():
    fb = RS.median_loss_pts([t["p"] for t in TR])
    assert fb == 20.5
    s = RS.size_chain(TR, point_value=20, cost_pts=0.5, pct=0.01, fallback_risk=fb)
    usd = dict((d, 0.0) for d in DAYS)
    for d, u in s["rows"]:
        usd[d] += u
    assert [round(x, 6) for x in s and [u for _, u in s["rows"]]] == [190.0, -861.0, 9.0, 35.0]
    assert s["taken"] == 4 and s["skipped"] == 1 and s["max_c"] == 2.1 and s["risk_fallback_n"] == 1
    r = RS.read_chain(s, DAYS)
    assert r["net"] == -627.0 and r["end_equity"] == 29_373.0
    assert r["eq"] == [30_000.0, 30_190.0, 29_329.0, 29_338.0, 29_373.0]
    assert r["max_dd_usd"] == 861.0
    assert r["dd_pct"] == pytest.approx(100 * 861 / 30_190, abs=0.01)
    assert r["ruin"] is False and r["trades"] == 4 and r["skipped"] == 1 and r["max_contracts"] == 2.1


def test_fixed_one_contract():
    s = RS.size_chain(TR, point_value=20, cost_pts=0.5, pct=None)
    assert [round(u, 6) for _, u in s["rows"]] == [190.0, -410.0, 90.0, 30.0, 50.0]
    assert s["skipped"] == 0 and s["max_c"] == 1.0


def test_table_columns_and_risk_src():
    t = RS.sizing_table(TR[:4], DAYS, point_value=20, cost_pts=0.5)
    assert set(t["cols"]) == {"fixed", "r1", "r2", "r3"}
    assert t["risk_src"] == "trade" and t["risk_missing_n"] == 0 and t["fallback_risk_pts"] is None
    assert t["cols"]["fixed"]["net"] == -100.0 and t["cols"]["r1"]["net"] == -662.0
    assert t["cols"]["r1"]["risk_fallback_n"] == 0
    for k in ("net", "end_equity", "dd_pct", "roc30", "dd5", "sortino", "trades", "skipped", "max_contracts", "ruin"):
        assert k in t["cols"]["r3"]


def test_one_missing_stop_leaves_only_fixed():
    t = RS.sizing_table(TR, DAYS, point_value=20, cost_pts=0.5)                 # T5 has no stop
    assert set(t["cols"]) == {"fixed"} and t["cols"]["fixed"]["net"] == -50.0   # Fixed position is untouched
    assert t["risk_src"] == "mixed" and t["risk_missing_n"] == 1 and t["fallback_risk_pts"] is None
    none = RS.sizing_table([dict(x, r=None) for x in TR], DAYS, point_value=20, cost_pts=0.5)
    assert set(none["cols"]) == {"fixed"} and none["risk_src"] == "none" and none["risk_missing_n"] == 5
    zero = RS.sizing_table([dict(TR[0], r=0.0)] + TR[1:4], DAYS, point_value=20, cost_pts=0.5)
    assert set(zero["cols"]) == {"fixed"} and zero["risk_missing_n"] == 1       # a stop of 0 points is no stop


def test_trades_id_names_the_list():
    cols = {k: [t[k] for t in TR] for k in ("e", "x", "p", "z", "r")}
    a = RS.trades_id(cols)
    assert len(a) == 19 and a[12] == "-" and a == RS.trades_id(dict(cols, d=["any"] * 5, f=[1] * 5))        # days and folds do not count
    assert a == RS.trades_id({k: [None if v is None else float(v) for v in vs] for k, vs in cols.items()})   # 1 == 1.0
    for k in ("e", "x", "p", "z", "r"):
        b = RS.trades_id(dict(cols, **{k: [3.25] + cols[k][1:]}))
        assert a != b and RS.same_trades(a, b) == (k in "rz"), k                # only sizes or stops differ = the same trades
    one = dict(cols, z=[1] * 5)
    assert RS.trades_id(one) == RS.trades_id(dict(one, z=[None] * 5)) == RS.trades_id({k: v for k, v in one.items() if k != "z"})   # no size = 1
    assert a != RS.trades_id(dict(cols, r=cols["r"][:4] + [12.0]))              # a stop filled in later = another list
    assert not RS.same_trades(None, a) and not RS.same_trades(a, "")


def test_size_column_divides_out_the_files_own_size():
    # NOISE tilt: p is 1.5 x the per-contract net; per contract it is the same trade as a z=1 one
    a = RS.size_chain([dict(TR[0], p=9.5 * 1.5, z=1.5)], point_value=20, cost_pts=0.5, pct=0.01)
    assert [u for _, u in a["rows"]] == [190.0]


def test_ruin_flag_and_no_trades_at_zero_equity():
    tr = [{"e": 1, "x": 2, "p": -1000.0, "z": 1, "r": 1.0, "d": "2024-01-02"},
          {"e": 3, "x": 4, "p": 5.0, "z": 1, "r": 1.0, "d": "2024-01-03"}]
    r = RS.read_chain(RS.size_chain(tr, point_value=20, cost_pts=0.0, pct=None), DAYS)
    assert r["ruin"] is True and r["min_equity"] == 10_000.0
    s = RS.size_chain([dict(tr[0], p=-2000.0)] + tr[1:], point_value=20, cost_pts=0.0, pct=0.01)
    assert s["taken"] == 1 and s["skipped"] == 1                   # equity -10,000 takes nothing


# ── board 249 (12-04): a SAME-BAR trade (exit time = entry time) is passed by the exit pointer before it is sized ──
# It used to be lost from the compounding equity for good; it is now banked the moment it is sized.
# Hand-computed, start $30,000, NQ $20, no cost, 1 %:
#   T0 enters t=1 and exits t=1 (same bar): equity 30,000 -> $300 / (10 x 20) = 1.5 -> +100 x 20 x 1.5 = +3,000
#   T1 enters t=2: equity 33,000 (T0 banked) -> $330 / 200 = 1.65 -> 1.6 -> +10 x 20 x 1.6 = +320  (the old chain: 1.5, +300)
SAME_BAR = [{"e": 1.0, "x": 1.0, "p": 100.0, "z": 1, "r": 10.0, "d": "2024-01-02"},
            {"e": 2.0, "x": 3.0, "p": 10.0, "z": 1, "r": 10.0, "d": "2024-01-03"}]


def test_same_bar_trade_is_banked_once_sized():
    s = RS.size_chain(SAME_BAR, point_value=20, cost_pts=0.0, pct=0.01)
    assert [round(u, 6) for _, u in s["rows"]] == [3000.0, 320.0]
    assert s["taken"] == 2 and s["max_c"] == 1.6 and s["min_equity"] == 30_000.0
    # FIXED is untouched (no compounding)
    f = RS.size_chain(SAME_BAR, point_value=20, cost_pts=0.0, pct=None)
    assert [round(u, 6) for _, u in f["rows"]] == [2000.0, 200.0]


def _reporting_read(rows, days, start, compound):
    """C:/EdgeLog/REPORTING.md section 1: ROC %/yr (Fixed position: average yearly net / start; Fixed 1% risk: compound
    growth) and DD % = deepest fall from a running equity high over that high, with its dates - the tearsheet Sizing card."""
    import datetime as dt
    acc = {}
    for d, u in rows:
        acc[d] = acc.get(d, 0.0) + u
    ds = sorted(set(days) | set(acc))
    e = pk = start
    pkd, dd, a, z = ds[0], 0.0, None, None
    for d in ds:
        e += acc.get(d, 0.0)
        if e > pk:
            pk, pkd = e, d
        f = (pk - e) / pk
        if f > dd:
            dd, a, z = f, pkd, d
    yrs = (dt.date.fromisoformat(ds[-1]) - dt.date.fromisoformat(ds[0])).days / 365.25
    roc = ((e / start) ** (1 / yrs) - 1) * 100 if compound else (e - start) / yrs / start * 100
    return round(roc, 2), round(dd * 100, 2), a, z


def test_run_485_pinned_both_sizings():
    """Run #485 (NOISE_1_1_NBHD, QQQ 5m, every trade with its real stop), walk-forward chain, $100k start: the numbers
    the tearsheet Sizing card shows since v94.13 (board 249). 7 of its 1,273 trades are same-bar trades."""
    import json
    fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "run485_wf_series.json")
    P = json.load(open(fx, encoding="utf-8"))
    T = P["trades"]
    tr = [{k: T[k][i] for k in ("e", "x", "p", "z", "r", "d")} for i in range(len(T["e"]))]
    assert len(tr) == 1273 and sum(1 for t in tr if t["x"] <= t["e"]) == 7
    kw = dict(point_value=P["mult"], cost_pts=P["cost_pts"], start=100_000.0,
              max_contracts=P["sizing"]["max_contracts_cap"], micro=P["sizing"]["micro"], fallback_risk=None)
    fixed = RS.size_chain(tr, pct=None, **kw)
    assert _reporting_read(fixed["rows"], P["daily_d"], 100_000.0, False) == (48.84, 7.13, "2020-07-07", "2020-09-02")
    one = RS.size_chain(tr, pct=0.01, **kw)
    assert one["taken"] == 1273 and one["skipped"] == 0
    assert _reporting_read(one["rows"], P["daily_d"], 100_000.0, True) == (17.59, 12.1, "2023-08-29", "2024-01-05")
