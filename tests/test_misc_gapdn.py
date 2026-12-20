"""MISC_GAPDN_1_0 / MISC_GAPDN_1_0R (chat 34 super dive 2026-12-19, prereg superdive1219-gapdn.md): the defaults are the
pre-registered primary and the search space is fenced; the plugin gate lets both files through; no panel -> no trades
and a foreign panel is refused; on a synthetic panel the rule is exactly the written one (gap floors, price / dollar
volume / ATR floors, the short-sale-restriction split between the two files, the ATR buy stop, measured costs by
period and dollar-volume tier, equal dollars a name, one basket a session, a stop row per trade); nothing after the
09:35 fill selects a name; and, when the pinned panel is on this machine, the engine contract holds on an IN-SAMPLE
2025 SPY clock (09:35 entry, last-bar exit, same session, truncating the tail leaves every earlier trade identical).
No test reads a result after 2025-06-30."""
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "augur_strategies", "MISC_GAPDN_1_0.py")
VARIANT = os.path.join(REPO, "augur_strategies", "MISC_GAPDN_1_0R.py")
REQUIRED_KEYS = {"total_pnl", "num_trades", "win_rate", "profit_factor", "max_drawdown", "avg_pnl", "wins", "losses"}


def _fresh(name, path=PLUGIN):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _clock(days, bars=78):
    """A SPY-like 5m RTH master (09:30 .. 15:55 bars, US/Eastern) over the given days. Only its clock matters to the
    plugin; prices are a seeded walk."""
    days = pd.DatetimeIndex(days)
    idx = pd.DatetimeIndex([d + pd.Timedelta(minutes=570 + 5 * j) for d in days for j in range(bars)]).tz_localize(
        "US/Eastern")
    rng = np.random.default_rng(34)
    close = 600 + rng.normal(0, 0.1, len(idx)).cumsum()
    return {"open": close + rng.normal(0, 0.02, len(idx)), "high": close + 0.05, "low": close - 0.05, "close": close,
            "volume": np.full(len(idx), 1000.0), "day_id": np.repeat(np.arange(len(days)), bars).astype("int64"),
            "index": idx, "meta": {"name": "SPY", "roll_mode": "none"}}


def _run(mod, arr, **kw):
    return mod.run_backtest(arr["open"], arr["high"], arr["low"], arr["close"], arr["volume"], arr["day_id"],
                            index=arr["index"], return_trades=True, **kw)


#            pc     atrp   adv    p930   p935   mx935  close
NAMES = {
    "A": (100.0, 0.020, 2e8, 95.0, 94.0, 95.0, 92.0),      # gap -5% = 2.5 ATR; high +1.06% < 2% stop; falls 2.13%
    "B": (50.0, 0.010, 6e7, 48.0, 48.0, 48.6, 49.0),       # gap -4% = 4 ATR; high +1.25% >= 1% stop -> stopped
    "C": (100.0, 0.030, 2e9, 96.0, 96.0, 96.0, 90.0),      # gap -4% = 1.33 ATR: under the 2 ATR floor
    "D": (100.0, 0.010, 5e8, 97.5, 97.0, 97.0, 90.0),      # gap -2.5%: under the 3% floor
    "E": (100.0, 0.020, 3e8, 88.0, 88.0, 88.5, 85.0),      # gap -12%: short-sale restricted
    "F": (9.0, 0.020, 3e8, 8.5, 8.5, 8.5, 8.0),            # prior close under $10
    "G": (100.0, 0.020, 4e7, 95.0, 95.0, 95.0, 90.0),      # dollar volume under $50M
    "H": (100.0, 0.004, 3e8, 95.0, 95.0, 95.0, 90.0),      # ATR% under 0.5%
    "I": (100.0, 0.020, 3e8, 95.0, np.nan, 95.0, 90.0),    # no entry print
}


def _synthetic(mod, dates=(20170306, 20230306), full=(True, True), names=NAMES):
    """Put a panel of the same names on every given date into the module's cache."""
    cols = list(zip(*names.values()))
    arr = {k: np.tile(np.array(c, float), (len(dates), 1))
           for k, c in zip(("pc", "atrp", "adv", "p930", "p935", "mx935", "close"), cols)}
    p = mod._prepare(dates=np.array(dates, np.int64), full=np.array(full, bool), **arr)
    mod._CACHE["panel"] = p
    return p


def _days(dates):
    return [pd.Timestamp(str(d)) for d in dates]


def test_defaults_are_the_prereg_primary_and_the_space_is_fenced():
    mod = _fresh("misc_gapdn_space")
    assert {k: v["default"] for k, v in mod.DEFAULT_PARAMS.items()} == {"stop_atr": 1.0, "gap_atr": 2.0, "gap_min_pct": 3.0}
    from augur_engine.auto import _auto_space_from_params
    assert _auto_space_from_params(mod.DEFAULT_PARAMS) == {
        "stop_atr": ("float", 0.5, 3.0, 0.5), "gap_atr": ("float", 1.5, 3.0, 0.5), "gap_min_pct": ("float", 2.0, 5.0, 1.0)}
    for v in mod.DEFAULT_PARAMS.values():         # fenced: auto-expand has no room, and no knob is pinned
        assert (v["hard_min"], v["hard_max"]) == (v["min"], v["max"]) and v["max"] > v["min"]
    assert (mod.PRICE_MIN, mod.ADV_MIN, mod.ATR_MIN, mod.RESTRICT, mod.NOTIONAL) == (10.0, 50e6, 0.005, 0.10, 100000.0)
    assert (mod.ENTRY_MINUTE, mod.LAST_MINUTE, mod.PNL_UNITS) == (575, 950, "usd")
    var = _fresh("misc_gapdn_space_r", VARIANT)   # the variant searches the same space and never the restricted flag
    assert var.DEFAULT_PARAMS == mod.DEFAULT_PARAMS and "restricted_in" not in var.DEFAULT_PARAMS
    assert var._AUGUR_PARENT == "MISC_GAPDN_1_0.py" and var._AUGUR_MARKET == mod._AUGUR_MARKET


@pytest.mark.parametrize("path", [PLUGIN, VARIANT])
def test_plugin_gate_lets_it_through(path):
    from augur_engine import plugin_gate as G
    with open(path, "rb") as f:
        src = G.lf_bytes(f.read()).decode("utf-8")
    assert G.MARKER_RX.search(src).group(1) == "claude"
    assert G.lookahead_check(src) == []
    G.gate_plugin(path)                                            # raises PluginGateError on a refusal


def test_no_panel_no_trades_and_a_foreign_panel_is_refused(tmp_path):
    arr = _clock(_days((20170306, 20170307)))
    mod = _fresh("misc_gapdn_nopanel")
    mod.PANEL_PATHS = (str(tmp_path / "absent.npz"),)
    assert _run(mod, arr) is None
    bad = tmp_path / "foreign.npz"
    np.savez(bad, dates=np.array([20170306]))
    mod2 = _fresh("misc_gapdn_foreign")
    mod2.PANEL_PATHS = (str(tmp_path / "absent.npz"), str(bad))    # the first copy found is the one checked
    with pytest.raises(RuntimeError, match="not the pinned build"):
        _run(mod2, arr)


def test_the_rule_on_a_synthetic_panel():
    mod = _fresh("misc_gapdn_rule")
    _synthetic(mod)
    arr = _clock(_days((20170306, 20230306)))
    r = _run(mod, arr, return_levels=True)
    assert REQUIRED_KEYS <= set(r) and r["num_trades"] == 2
    idx = arr["index"]
    half = {20170306: (7e-4, 9e-4), 20230306: (13e-4, 20e-4)}      # A is $100-250M, B is under $100M, by period
    for t, lv in zip(r["trades"], r["levels"]):
        e, x = idx[t[0]], idx[t[1]]
        assert (e.hour * 60 + e.minute, x.hour * 60 + x.minute) == (575, 955) and e.normalize() == x.normalize()
        assert t[3] == -1 and lv["entry_bar"] == t[0] and lv["side"] == -1 and lv["risk_units"] == "usd"
        ha, hb = half[e.year * 10000 + e.month * 100 + e.day]
        a = (1 - 92.0 / 94.0) - ha - 1.5e-4                         # A: held to the close
        b = -0.010 - hb - 1.5e-4 - 5e-4                             # B: stopped 1 ATR above the entry
        assert t[2] == pytest.approx(1e5 * (a + b) / 2, abs=1e-6)   # equal dollars a name, only A and B qualify
        assert lv["risk"] == pytest.approx(1e5 * (0.020 + 0.010) / 2, abs=1e-6)
        assert lv["stop"] == pytest.approx(lv["entry"] * (1 + lv["risk"] / 1e5)) and lv["stop"] > lv["entry"]
    off = _run(mod, arr)
    assert "levels" not in off and repr(off["trades"]) == repr(r["trades"])
    # a 2 ATR stop: B's high (+1.25%) no longer reaches it, so B is held to the close and loses 49/48 - 1
    r2 = _run(mod, arr, stop_atr=2.0)
    a = (1 - 92.0 / 94.0) - 7e-4 - 1.5e-4
    b = (1 - 49.0 / 48.0) - 9e-4 - 1.5e-4
    assert r2["trades"][0][2] == pytest.approx(1e5 * (a + b) / 2, abs=1e-6)
    # looser gap floors bring C (1.33 ATR) and D (-2.5%) in; nothing brings F, G, H or I in
    dd, _net, _risk, n = mod._daily(mod._CACHE["panel"], 1.0, 1.0, 2.0, False)
    assert list(n) == [4, 4]
    dd, _net, _risk, n = mod._daily(mod._CACHE["panel"], 1.0, 0.0, 0.0, True)
    assert list(n) == [5, 5]


def test_restricted_names_are_the_only_difference_between_the_two_files():
    mod = _fresh("misc_gapdn_parent")
    var = _fresh("misc_gapdn_variant", VARIANT)
    _synthetic(mod); _synthetic(var._p)
    arr = _clock(_days((20170306, 20230306)))
    a = _run(mod, arr, return_levels=True); b = _run(var, arr, return_levels=True)
    assert repr(_run(mod, arr, restricted_in=True, return_levels=True)) == repr(b)
    assert [t[:2] for t in a["trades"]] == [t[:2] for t in b["trades"]] and len(b["levels"]) == len(b["trades"])
    e17 = (1 - 85.0 / 88.0) - 5e-4 - 1.5e-4                         # E: $250M-1B, 2017 -> 5 bp; its high stays under the stop
    a17 = (1 - 92.0 / 94.0) - 7e-4 - 1.5e-4
    b17 = -0.010 - 9e-4 - 1.5e-4 - 5e-4
    assert b["trades"][0][2] == pytest.approx(1e5 * (a17 + b17 + e17) / 3, abs=1e-6)
    assert b["trades"][0][2] != pytest.approx(a["trades"][0][2])
    assert b["levels"][0]["risk"] == pytest.approx(1e5 * (0.020 + 0.010 + 0.020) / 3, abs=1e-6)


def test_sessions_that_cannot_trade():
    mod = _fresh("misc_gapdn_sessions")
    _synthetic(mod, dates=(20170306, 20170307, 20170308), full=(True, False, True))
    arr = _clock(_days((20170306, 20170307, 20170308)))
    r = _run(mod, arr)
    assert [arr["index"][t[0]].day for t in r["trades"]] == [6, 8]           # the half session never trades
    short = {k: (v[:78 + 78 + 60] if k != "meta" else v) for k, v in arr.items()}
    r = _run(mod, short)                                                      # the last session's close is not in yet
    assert [short["index"][t[0]].day for t in r["trades"]] == [6]
    half = _clock(_days((20170306,)), bars=42)                                # a clock that ends 12:55
    assert _run(mod, half) is None
    assert _run(mod, arr, stop_atr=0.0) is None and _run(mod, arr, gap_atr=-1.0) is None


def test_nothing_after_the_fill_selects_a_name():
    """Scrambling every outcome field (the high after the entry, the close) must leave which sessions trade, how many
    names each takes and each basket's risk unchanged."""
    mod = _fresh("misc_gapdn_noselect")
    rng = np.random.default_rng(1219)
    n, m = 40, 12
    dates = np.array([int(d.strftime("%Y%m%d")) for d in pd.bdate_range("2018-01-02", periods=n)], np.int64)
    pc = rng.uniform(8, 120, (n, m)); atrp = rng.uniform(0.003, 0.05, (n, m)); adv = rng.uniform(2e7, 3e9, (n, m))
    p930 = pc * (1 + rng.normal(-0.04, 0.05, (n, m))); p935 = p930 * (1 + rng.normal(0, 0.01, (n, m)))
    base = dict(dates=dates, full=np.ones(n, bool), pc=pc, atrp=atrp, adv=adv, p930=p930, p935=p935)
    out = []
    for seed in (1, 2):
        g = np.random.default_rng(seed)
        mx = p935 * (1 + np.abs(g.normal(0, 0.03, (n, m)))); cl = p935 * (1 + g.normal(0, 0.04, (n, m)))
        p = mod._prepare(mx935=mx, close=cl, **base)
        out.append([mod._daily(p, 1.0, 2.0, 3.0, rin) for rin in (False, True)])
    for (d1, net1, risk1, n1), (d2, net2, risk2, n2) in zip(out[0], out[1]):
        assert len(d1) >= 10 and np.array_equal(d1, d2) and np.array_equal(n1, n2) and np.allclose(risk1, risk2)
        assert not np.allclose(net1, net2)                                    # control: the outcomes did change


@pytest.fixture(scope="module")
def loaded():
    mod = _fresh("misc_gapdn_loaded")
    return mod, mod._panel()


def test_engine_contract_on_an_in_sample_2025_clock(loaded):
    mod, p = loaded
    if p is None:
        pytest.skip("pinned panel not on this machine")
    from augur_engine import run_backtest
    days = pd.bdate_range("2025-03-03", "2025-03-31")
    arr = _clock(days)
    for params in (dict(), dict(stop_atr=2.0, gap_atr=1.5, gap_min_pct=2.0)):
        r = run_backtest(mod, arrays=arr, params=dict(params, return_levels=True), return_trades=True)
        assert REQUIRED_KEYS <= set(r)
        cfg = {"stop_atr": 1.0, "gap_atr": 2.0, "gap_min_pct": 3.0, **params}
        dd, net, risk, _n = mod._daily(p, restricted_in=False, **cfg)
        want = {int(d): (v, k) for d, v, k in zip(dd, net, risk) if 20250303 <= d <= 20250331}
        idx = arr["index"]
        tr = r["trades"]
        assert len(tr) == len(want) == r["num_trades"] >= 3 and len(r["levels"]) == len(tr)
        for t, lv in zip(tr, r["levels"]):
            e, x = idx[t[0]], idx[t[1]]
            assert (e.hour * 60 + e.minute, x.hour * 60 + x.minute) == (575, 955) and x.normalize() == e.normalize()
            v, k = want[e.year * 10000 + e.month * 100 + e.day]
            assert t[2] == v and lv["risk"] == k > 0 and lv["entry_bar"] == t[0]
        assert abs(r["total_pnl"] - sum(v for v, _ in want.values())) < 1e-6
        cut = int((arr["day_id"] < len(days) - 3).sum())     # remove the last 3 sessions: earlier trades stay identical
        short = {k: (v[:cut] if k in ("open", "high", "low", "close", "volume", "day_id", "index") else v)
                 for k, v in arr.items()}
        r2 = run_backtest(mod, arrays=short, params=params, return_trades=True)
        assert {(t[0], t[1], t[2]) for t in r2["trades"]} == {(t[0], t[1], t[2]) for t in tr if t[1] < cut}


def test_the_panel_tool_and_the_plugin_pin_the_same_file():
    spec = importlib.util.spec_from_file_location("misc_gapdn_panel_tool", os.path.join(REPO, "tools", "misc_gapdn_panel.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    mod = _fresh("misc_gapdn_pin")
    assert tool.PIN == mod.PANEL_SHA256 and len(tool.PIN) == 64
    assert os.path.normcase(os.path.normpath(tool.OUT)) == os.path.normcase(os.path.normpath(mod.PANEL_PATHS[0]))
