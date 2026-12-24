"""Stop distances in a run's stored trade list are on REAL contract prices (12-23, S3's finding on run #304).

The engine shows a percent-logic file ratio-adjusted prices and re-prices its trades to raw - not its return_levels
rows. tools/run_trades_series.py stored those rows as they came: #304's 2016 stops were 16 pct too wide."""
import os
import sys
import textwrap

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

from test_roll_calendar_guard import _arrays  # noqa: E402
from tools import run_trades_series as T  # noqa: E402

PCT_LEVELS = textwrap.dedent('''
    STRATEGY_NAME = "percent file with a stop at 0.5 pct"
    def run_backtest(open_, high, low, close, return_trades=False, return_levels=False, pct=0.00043, **kw):
        trades, lv = [], []
        for a in range(0, len(close) - 77, 78):
            if (high[a] - low[a]) / close[a] > pct:
                e = float(close[a])
                trades.append((a, a + 77, float(close[a + 77] - close[a]), 1, e)[:%d])
                lv.append({"entry_bar": a, "side": 1, "entry": e, "stop": e * 0.995, "risk": e * 0.005})
        res = dict(total_pnl=sum(t[2] for t in trades), num_trades=len(trades), win_rate=0.0, profit_factor=1.0,
                   max_drawdown=0.0)
        if return_trades:
            res["trades"] = trades
            if return_levels:
                res["levels"] = lv
        return res
''')


def _run(tmp_path, width, start=0):
    from augur_engine.strategies import load_strategy
    p = tmp_path / ("PCTSTOP_%d.py" % width)
    p.write_text(PCT_LEVELS % width, encoding="utf-8")
    mod, arr = load_strategy(str(p)), _arrays("db_noadj_rth")
    n = len(arr["close"])
    om = T._evaluator(mod, arr, 0.0, 0)(start, n, {"return_levels": True}, keep_trades=True)
    return mod, arr, [({"fold": 1, "te_s": start, "te_e": n}, om)]


@pytest.mark.parametrize("width,start", [(5, 0), (5, 78 * 3), (4, 0)])
def test_ratio_file_stops_come_back_on_real_prices(tmp_path, width, start):
    mod, arr, raw = _run(tmp_path, width, start)
    seen = raw[0][1]["levels"][0]["entry"]
    assert abs(seen - float(arr["close"][start])) > 1.0          # the file really saw scaled prices
    basis, tally = T.stop_basis(mod, arr), {}
    assert basis["method"] == "ratio"
    trades, src = T._trades_from(raw, arr["index"], False, True, basis=basis, tally=tally)
    want = [0.005 * float(arr["close"][start + int(t[0])]) for t in raw[0][1]["trades"]]
    assert src == "stop" and tally["untied"] == 0 and len(trades) > 10
    assert [t["r"] for t in trades] == pytest.approx(want, abs=1e-5)


def test_a_stop_that_does_not_tie_to_its_own_bar_is_left_out(tmp_path):
    mod, arr, raw = _run(tmp_path, 5)
    rawb = dict(T.stop_basis(mod, arr), method="raw", k=None)     # the conversion missing: scaled rows, raw trades
    tally = {}
    trades, src = T._trades_from(raw, arr["index"], False, True, basis=rawb, tally=tally)
    kept = [t["r"] for t in trades if t["r"] is not None]
    # only trades after the last switch (factor 1) are on real prices already
    assert tally["untied"] >= 1 and len(kept) + tally["untied"] == len(trades)
    lone, src = T._trades_from(raw, arr["index"], False, True)    # no basis at all: nothing can be tied
    assert src is None and all(t["r"] is None for t in lone)


def test_real_risks_bar_range_and_difference_basis():
    lv = [{"entry": 110.0, "risk": 4.0}, {"entry": 125.0, "risk": 4.0}]
    basis = {"method": "difference", "k": None, "c": [10.0, 10.0], "low": [99.0, 99.0], "high": [101.0, 101.0]}
    assert T.real_risks(lv, [(0, 1, 2.0, 1), (1, 1, 2.0, 1)], [4.0, 4.0], basis) == ([4.0, None], 1)
    assert T.real_risks(lv, [(0, 1, 2.0, 1, 100.0), (1, 1, 2.0, 1, 100.0)], [4.0, 4.0], basis) == ([4.0, None], 1)
    assert T.real_risks(None, [], None, basis) == (None, 0)


def test_filled_values_are_marked_and_untied_overlay_is_refused():
    assert T.row_ranges([0, 1, 2, 5, 7, 8]) == "0-2,5,7-8" and T.row_ranges([]) == ""
    tr = {"e": [1, 2, 3], "x": [2, 3, 4], "s": [1, 1, 1], "p": [1.0, 2.0, 3.0], "z": [1, 1, 1], "f": [1, 1, 1]}
    pl = {"run": 1, "trades": dict(tr, r=[7.0, None, None]), "risk_n": 1}
    cur = [{"e": e, "s": 1, "r": 5.0} for e in (1, 2, 3)]
    T.apply_current_stops(pl, cur, "current X.py")
    assert pl["trades"]["r"] == [7.0, 5.0, 5.0]
    assert pl["risk_filled"] == {"n": 2, "rows": "1-2", "source": "current X.py"}
    pl2 = {"run": 1, "trades": dict(tr, r=[None] * 3), "risk_n": 0}
    with pytest.raises(T.Refused, match="none ties"):
        T.apply_overlay_stops(pl2, {"trades": dict(tr, r=[None] * 3), "risk_untied": 3})


TAPE = r"C:\EdgeLog\_research_cache\split_qa\presplice_20261012\NOADJ_NQ_5m_RTH.csv"


@pytest.mark.skipif(not os.path.exists(TAPE), reason="run #304's own tape is only on the Razer")
def test_run_304_first_stops_are_the_real_ones():
    """Fold 1 of run #304 on the run's own tape. The record holds 17.052282 and 27.874216 for the first two trades."""
    from augur_engine.data import load_master_arrays
    from augur_engine.strategies import load_strategy
    mod = load_strategy("NOISE_1_1_NBHD.py")
    arr = load_master_arrays({"filename": TAPE, "instrument": "NQ", "timeframe": "5m", "session": "rth",
                              "source": "db_noadj_rth"}, date_from="2010-06-07", date_to="2025-02-10")
    a, b = 115879, 137606
    p = dict(lookback=48, band_mult_long=0.75, band_mult_short=1.75, stop_k=2.0, vol_skip_pct=90.0, return_levels=True)
    om = T._evaluator(mod, arr, 0.533, 0)(a, b, p, keep_trades=True)
    basis = T.stop_basis(mod, arr) if hasattr(T, "stop_basis") else None
    args = {"basis": basis} if basis else {}
    trades, _ = T._trades_from([({"fold": 1, "te_s": a, "te_e": b}, om)], arr["index"], False, True, **args)
    assert len(trades) == 289
    assert [t["r"] for t in trades[:2]] == pytest.approx([14.730402, 24.078795], abs=1e-4)


def test_as_if_rows_put_field_6_on_real_prices(monkeypatch):
    """tools/book_asif_series.py: a NOISE as-if trade before a contract switch showed its stop on scaled prices."""
    import book_asif_series as b
    from augur_engine import rolls
    monkeypatch.setattr(b, "WINDOW_FROM", "2016-02-29")
    arr = _arrays("db_noadj_rth")
    c = arr["close"]
    last = len(c) - 1
    kc = rolls.ratio_factors(rolls.epoch_seconds(arr["index"]), c, "NQ", 300)[1]
    early, late = 0, last - 77
    assert abs(kc[early] - 1.0) > 0.001 and kc[late] == 1.0
    tr = [(i, i + 5, -21.0, 1, float(c[i]), 0.0, 20.0 * float(kc[i])) for i in (early, late)]
    st = {"index": arr["index"], "last": last, "close": c, "sized": [(t, 1.0) for t in tr], "mult": 20.0, "weight": 1.0,
          "days_idx": arr["index"].tz_localize(None).values.astype("datetime64[D]"), "signal_method": "ratio"}
    spec = {"strategy": "X.py", "instrument": "NQ", "timeframe": "5m", "cost_pts": 0.5, "pnl_units": "points"}
    rows = b.trade_rows(spec, st)
    assert [r["risk_pts"] for r in rows] == [20.0, 20.0] and rows[0]["risk_src"] == "stop"
    assert rows[0]["stop"] == pytest.approx(float(c[early]) - 20.0, abs=0.01)
    rows = b.trade_rows(spec, dict(st, close=None))               # no factors: no stop shown rather than a scaled one
    assert [r["stop"] for r in rows] == [None, None]
    rows = b.trade_rows(spec, dict(st, signal_method="difference"))
    assert rows[1]["risk_pts"] == 20.0


def test_rows_already_on_real_prices_are_not_converted_twice():
    basis = {"method": "ratio", "k": [1.1], "c": None, "low": [99.0], "high": [101.0]}
    assert T.real_risks([{"entry": 100.0, "risk": 4.0}], [(0, 1, 2.0, 1, 100.0)], [4.0], basis) == ([4.0], 0)
    got, bad = T.real_risks([{"entry": 110.0, "risk": 4.4}], [(0, 1, 2.0, 1, 100.0)], [4.4], basis)
    assert got == pytest.approx([4.0]) and bad == 0


def test_a_trade_that_is_itself_still_scaled_gets_no_stop():
    # S3 12-23: row and trade agree with each other at 110, but the bar really traded 99-101
    basis = {"method": "ratio", "k": [1.1], "c": None, "low": [99.0], "high": [101.0]}
    assert T.real_risks([{"entry": 110.0, "risk": 4.4}], [(0, 1, 2.0, 1, 110.0)], [4.4], basis) == ([None], 1)


def test_the_stop_decides_only_for_the_file_that_leaves_out_its_multiplier():
    # ENGUQ_1M_ETH_R2_1_0: stop = entry - stop_mult x risk, the row's risk is without stop_mult. Everywhere else the
    # row's risk stands: dollars (MISC_BTCEXPAND) or the file's own size folded in (NOISE_1_1_SBS_V90*)
    raw = {"method": "raw", "k": None, "c": None, "low": [99.0], "high": [101.0]}
    row, tr = [{"entry": 100.0, "stop": 87.0, "risk": 10.0}], [(0, 1, 2.0, 1, 100.0)]
    assert T.real_risks(row, tr, [10.0], dict(raw, stop_decides=True)) == ([13.0], 0)
    assert T.real_risks(row, tr, [10.0], raw) == ([10.0], 0)
    from augur_engine.strategies import load_strategy
    arr = {k: np.array([100.0, 100.0]) for k in ("open", "high", "low", "close")}
    assert T.stop_basis(load_strategy("ENGUQ_1M_ETH_R2_1_0.py"), arr)["stop_decides"] is True
    assert T.stop_basis(load_strategy("NOISE_1_1_SBS_V90_MT.py"), arr)["stop_decides"] is False
