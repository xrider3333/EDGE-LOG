"""The entry-timing check prices its random trades in the same units as the file's own results (2026-12-24).

A file that reports dollars used to be compared with random trades in points, so it read 100 % on every run
(49 judged runs). Now: dollars are priced through the file's own trades, a file that does not trade its chart
gets no answer, and a file that names no units must look like points."""
import types

import numpy as np
import pytest

from augur_engine import analytics as A

N = 6000


def _tape(seed=3, drift=0.02):
    rng = np.random.default_rng(seed)
    c = 1000 + np.cumsum(rng.normal(drift, 1.0, N))
    return c, c + 0.6, c - 0.6


def _trades(c, entries, hold=20, side=1, money=None, cost=0.0, prices=True):
    out = []
    for e in entries:
        ep, xp = float(c[e]), float(c[e + hold])
        pts = side * (xp - ep)
        pnl = pts - cost if money is None else money / ep * pts - cost
        out.append((int(e), int(e + hold), pnl, side) + ((ep, xp) if prices else ()))
    return out


RANDOM = np.random.default_rng(11).integers(0, N - 50, 200)


def _good(c, hold=20, n=200):
    mv = c[hold:] - c[:-hold]
    return np.sort(np.argsort(mv)[-n:])


def test_points_result_is_what_it_was():
    c, h, l = _tape()
    t = _trades(c, RANDOM, cost=0.5)
    r = A.causal_entry_test(t, c, cost_pts=0.5)
    rng = np.random.RandomState(42)                      # the old formula, written out
    nulls = [np.sum(c[e + 20] - c[e]) - 200 * 0.5 for e in (rng.randint(0, N - 21, size=200) for _ in range(1000))]
    assert r["null_median_pts"] == round(float(np.median(nulls)), 1)
    assert r["percentile"] == round(float((np.array(nulls) < sum(x[2] for x in t)).mean()) * 100, 1)


def test_dollar_file_without_skill_no_longer_reads_100():
    c, h, l = _tape()
    t = _trades(c, RANDOM, money=100000, cost=20.0)
    assert A.causal_entry_test(t, c)["percentile"] == 100.0             # the old reading: dollars against points
    r = A.causal_entry_test(t, c, units="usd")
    p = A.causal_entry_test(_trades(c, RANDOM), c)["percentile"]
    assert r["percentile"] == pytest.approx(p, abs=3.0) and r["percentile"] < 95
    assert r["real_total_pts"] == pytest.approx(sum(x[2] for x in t), abs=0.1)


def test_dollar_file_with_skill_still_shows_it():
    c, h, l = _tape()
    assert A.causal_entry_test(_trades(c, _good(c), money=100000, cost=20.0), c, units="usd")["percentile"] == 100.0


@pytest.mark.parametrize("kind", ["share", "points"])
def test_both_ways_of_sizing_are_recognised(kind):
    c, h, l = _tape(drift=0.5)                                           # price rises fourfold, so the two differ
    t = _trades(c, RANDOM, money=100000, cost=20.0) if kind == "share" else \
        [(a, b, 20 * p - 10, s, e, x) for a, b, p, s, e, x in _trades(c, RANDOM)]
    k, slope, icpt = A._usd_price_link(t)
    assert (k, round(slope), round(icpt)) == ((kind, 100000, -20) if kind == "share" else (kind, 20, -10))


def test_a_basket_of_other_stocks_gets_no_answer():
    c, h, l = _tape()
    rng = np.random.default_rng(5)
    t = [x[:2] + (float(rng.normal(50, 400)),) + x[3:] for x in _trades(c, RANDOM)]
    assert A.causal_entry_test(t, c, units="usd") is None
    assert A.causal_entry_test(_trades(c, RANDOM, money=100000, prices=False), c, units="usd") is None


def test_a_file_that_names_no_units_must_look_like_points():
    c, h, l = _tape()
    pts, usd = _trades(c, RANDOM, cost=0.5), _trades(c, RANDOM, money=100000)
    assert A.causal_entry_test(pts, c, cost_pts=0.5, units=None, highs=h, lows=l) == A.causal_entry_test(pts, c, cost_pts=0.5)
    assert A.causal_entry_test(usd, c, units=None, highs=h, lows=l) is None
    assert A.causal_entry_test(pts, c, units=None) is None               # nothing to check against
    nq = [x[:2] + (20 * x[2],) + x[3:] for x in pts]                     # NQ dollars, 20 a point
    assert A.causal_entry_test(nq, c, units=None, highs=h, lows=l) is None


@pytest.mark.parametrize("dollars", [2, 5])
def test_small_dollar_multipliers_are_found(dollars):
    """Micro NQ and micro ES dollars stay far under ten times the range, so only the scale gives them away."""
    c, h, l = _tape()
    t = [x[:2] + (dollars * x[2],) + x[3:] for x in _trades(c, RANDOM, cost=0.5)]
    assert A.causal_entry_test(t, c, units=None, highs=h, lows=l) is None


def test_fixed_money_in_a_dear_market_is_found():
    c, h, l = _tape(drift=0.5)                                           # price rises fourfold, middle about 2,500
    t = _trades(c, RANDOM, money=5 * float(np.median(c[RANDOM])))
    assert A.causal_entry_test(t, c, units=None, highs=h, lows=l) is None


def test_no_scale_when_results_do_not_follow_the_chart():
    c, h, l = _tape()
    rng = np.random.default_rng(5)
    t = [x[:2] + (float(rng.normal(0, 1)),) + x[3:] for x in _trades(c, RANDOM)]
    assert A.causal_entry_test(t, c, units=None, highs=h, lows=l) is not None


def test_units_come_from_the_file():
    m = types.ModuleType("m")
    assert A.strategy_pnl_units(m) is None
    m.PNL_UNITS = "USD"
    assert A.strategy_pnl_units(m) == "usd"
    m.PNL_UNITS = "bananas"
    assert A.strategy_pnl_units(m) is None


def test_run_pills_hands_the_units_on():
    c, h, l = _tape()
    arr = {"open": c, "high": h, "low": l, "close": c, "volume": np.full(N, 1.0)}
    t = _trades(c, RANDOM, money=100000, cost=20.0)
    kw = dict(champ_trades=t, include_feature_select=False)
    assert "causal" not in A.run_pills(arr, **kw) or A.run_pills(arr, **kw)["causal"] is None
    assert A.run_pills(arr, pnl_units="usd", **kw)["causal"]["percentile"] < 95


@pytest.mark.parametrize("dollars", [2, 5])
def test_dollars_are_found_behind_a_near_stop_and_target(dollars):
    """Out at 4 points either way: the result hardly follows the chart, only the range gives the dollars away."""
    c, h, l = _tape()
    t = []
    for e in RANDOM:
        mv = c[e + 1:e + 21] - c[e]
        hit = np.flatnonzero(np.abs(mv) >= 4.0)
        k = int(hit[0]) if len(hit) else 19
        t.append((int(e), int(e + 1 + k), float(np.clip(mv[k], -4.0, 4.0)), 1))
    assert A.causal_entry_test(t, c, units=None, highs=h, lows=l) is not None
    assert A.causal_entry_test([x[:2] + (dollars * x[2],) + x[3:] for x in t], c, units=None, highs=h, lows=l) is None


def test_a_file_with_its_own_sizes_reads_like_one_contract():
    c, h, l = _tape()
    one = _trades(c, RANDOM, cost=0.5)
    big = [x[:2] + (3.0 * x[2],) + x[3:] for x in one]                   # engine contract: size x (points - cost)
    kw = dict(cost_pts=0.5, units=None, highs=h, lows=l)
    assert A.causal_entry_test(big, c, sizes=[3.0] * len(big), **kw)["percentile"] == A.causal_entry_test(one, c, **kw)["percentile"]
    assert A.causal_entry_test(big, c, **kw) is None                     # sizes not handed back: no line


@pytest.mark.parametrize("sizes", [[None] * 5, "none inside", "zero inside"])
def test_unusable_sizes_count_as_one_contract(sizes):
    c, h, l = _tape()
    t = _trades(c, RANDOM, cost=0.5)
    if sizes == "none inside":
        sizes = [1.0] * (len(t) - 1) + [None]
    elif sizes == "zero inside":
        sizes = [1.0] * (len(t) - 1) + [0.0]
    kw = dict(cost_pts=0.5, units=None, highs=h, lows=l)
    assert A.causal_entry_test(t, c, sizes=sizes, **kw)["percentile"] == A.causal_entry_test(t, c, **kw)["percentile"]
