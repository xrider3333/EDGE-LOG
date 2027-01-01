"""SOBER 1.0 (board 489): the file against a plain bar-by-bar re-write of its rules on made-up bars; no look-ahead; scale does not matter."""
import math
import numpy as np
import pandas as pd
import pytest
from augur_strategies import SOBER_1_0 as S

A = dict(); B = dict(trail_k=0.0); C = dict(trail_k=0.0, stop_k=3.0, max_trades=1, day_ema=5)


def tape(days=70, seed=3, short=(40,)):
    """5-minute 24-hour bars with trends, a closed hour, two missing bars and one short day."""
    g = np.random.default_rng(seed); t = pd.date_range("2024-01-02 00:00", periods=days * 288, freq="5min"); m = t.hour * 60 + t.minute
    d = (t.normalize() - t[0].normalize()).days; keep = (t.dayofweek < 5) & ~((m >= 1020) & (m < 1080)) & ~(np.isin(d, short) & (m >= 795) & (m < 1080))
    t = t[keep]; m = np.asarray(m)[keep]; n = len(t); busy = np.where((m >= 570) & (m < 960), 3.0, 1.0)
    drift = np.repeat(g.normal(0, .35, n // 12 + 1), 12)[:n]; c = 15000 * np.exp(np.cumsum((g.normal(0, 1, n) + drift) * busy * 2.5e-4)); c = np.round(c * 4) / 4
    o = np.r_[c[0], c[:-1]] + np.round(g.normal(0, 1, n)) * .25; h = np.maximum(o, c) + np.round(g.exponential(4, n) * busy) * .25; l = np.minimum(o, c) - np.round(g.exponential(4, n) * busy) * .25
    k = np.ones(n, bool); k[[5000, 9000]] = False
    return pd.DatetimeIndex(t[k]).tz_localize("America/New_York", ambiguous=True, nonexistent="shift_forward"), o[k], h[k], l[k], c[k]


def plain(ix, o, h, l, c, ema_len=50, brk=8, er_min=.4, er_len=10, mult=1.0, stop_k=2.0, trail_k=3.5, max_trades=0, day_ema=0):
    t = [x.tz_localize(None) for x in ix]; n = len(c); mi = [x.hour * 60 + x.minute for x in t]; da = [x.date() for x in t]; ema = [c[0]]; atr = [h[0] - l[0]]
    for i in range(1, n):
        ema.append(ema[-1] + (c[i] - ema[-1]) * 2 / (ema_len + 1)); r = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])); atr.append(atr[-1] + (r - atr[-1]) / 14)
    days = []; hist = {}; op = {}; cl = {}
    for i in range(n):
        if mi[i] == 570: days.append(da[i]); op[da[i]] = o[i]
        if 570 <= mi[i] < 960 and da[i] in op: cl[da[i]] = c[i]; hist[da[i], mi[i]] = abs(c[i] / op[da[i]] - 1)
    tr = {}; e = None
    for k, d in enumerate(days):
        if k: tr[d] = 0 if k - 1 < day_ema or e is None else int(cl[days[k - 1]] > e) - int(cl[days[k - 1]] < e)
        e = cl[d] if e is None else e + (cl[d] - e) * 2 / ((day_ema or 1) + 1)
    out = []; pos = None; cnt = {}
    for i in range(n):
        if pos:                                              # exits first, then this bar's close may signal
            s, px, lvl, best, a, e0 = pos; ex = None
            if mi[i] >= 955: ex = o[i]
            elif i > e0 and s * (o[i] - lvl) <= 0: ex = o[i]
            elif (s > 0 and l[i] <= lvl) or (s < 0 and h[i] >= lvl): ex = lvl
            elif i + 1 == n or da[i + 1] != da[i] or mi[i + 1] >= 1080: ex = c[i]
            if ex is not None: out.append((e0, i, s, px, ex)); pos = None
            elif trail_k: best = max(best, h[i]) if s > 0 else min(best, l[i]); lvl = (max if s > 0 else min)(lvl, best - s * trail_k * a); pos = (s, px, lvl, best, a, e0)
        if pos or not 575 <= mi[i] <= 895 or da[i] not in op or i < 60 or i + 1 == n or da[i + 1] != da[i]: continue
        k = days.index(da[i]); v = [hist[x, mi[i]] for x in days[max(0, k - 14):k] if (x, mi[i]) in hist]
        if k < 14 and len(v) < 12 or len(v) < 12: continue
        w = mult * sum(v) / len(v); b4 = cl[days[k - 1]]; path = sum(abs(c[j] - c[j - 1]) for j in range(i - er_len + 1, i + 1)); er = abs(c[i] - c[i - er_len]) / path if path else 0
        up = c[i] > ema[i] > ema[i - 1] and c[i] > max(h[i - brk:i]) and er > er_min and c[i] > max(op[da[i]], b4) * (1 + w)
        dn = c[i] < ema[i] < ema[i - 1] and c[i] < min(l[i - brk:i]) and er > er_min and c[i] < min(op[da[i]], b4) * (1 - w); s = int(up) - int(dn)
        if not s or (max_trades and cnt.get(da[i], 0) >= max_trades) or (day_ema and tr.get(da[i], 0) != s): continue
        cnt[da[i]] = cnt.get(da[i], 0) + 1; pos = (s, o[i + 1], o[i + 1] - s * stop_k * atr[i], o[i + 1], atr[i], i + 1)
    return out


@pytest.mark.parametrize("kw", [A, B, C])
@pytest.mark.parametrize("seed", [3, 8])
def test_same_as_plain_rewrite(kw, seed):
    ix, o, h, l, c = tape(seed=seed); got = S.run_backtest(o, h, l, c, index=ix, return_trades=True, **kw)["trades"]; want = plain(ix, o, h, l, c, **kw)
    assert len(got) == len(want) >= 8 and [(t[0], t[1], t[3]) for t in got] == [w[:3] for w in want]
    assert np.allclose([[t[4], t[5]] for t in got], [w[3:] for w in want], atol=1e-6)


@pytest.mark.parametrize("kw", [A, C])
def test_future_bars_do_not_change_the_past(kw):
    ix, o, h, l, c = tape(); full = S.run_backtest(o, h, l, c, index=ix, return_trades=True, **kw)["trades"]
    for t in full[::4]:
        for cut, upto in ((t[0], False), (t[1], True)):      # everything after the entry's open / the exit bar made up
            g = np.random.default_rng(t[0]); O, H, L, K = (x.copy() for x in (o, h, l, c)); f = np.exp(np.cumsum(g.normal(0, 2e-3, len(c) - cut - 1)))
            for x in (O, H, L, K): x[cut + 1:] *= f
            if not upto: H[cut] = max(O[cut], H[cut] * 1.01); L[cut] *= .99; K[cut] *= 1.003
            new = S.run_backtest(O, H, L, K, index=ix, return_trades=True, **kw)["trades"]; got = [x for x in new if x[0] <= t[0]]
            assert [(x[0], x[3], round(x[4], 6), round(x[6], 6)) for x in got] == [(x[0], x[3], round(x[4], 6), round(x[6], 6)) for x in full if x[0] <= t[0]]
            if upto: assert math.isclose(got[-1][5], t[5], rel_tol=1e-12) and got[-1][1] == t[1]


def test_levels_rows_are_the_first_stops_and_change_nothing():
    ix, o, h, l, c = tape(); a = S.run_backtest(o, h, l, c, index=ix, return_trades=True); b = S.run_backtest(o, h, l, c, index=ix, return_trades=True, return_levels=True)
    assert "levels" not in a and a["trades"] == b["trades"] and len(b["levels"]) == len(b["trades"])
    for t, r in zip(b["trades"], b["levels"]):
        assert (r["entry_bar"], r["side"], r["entry"]) == (t[0], t[3], t[4]) and math.isclose(abs(r["entry"] - r["stop"]), t[6]) and math.isclose(r["risk"], t[6])


def test_scale_flat_at_1555_and_times():
    ix, o, h, l, c = tape(); a = S.run_backtest(o, h, l, c, index=ix, return_trades=True)["trades"]; b = S.run_backtest(2 * o, 2 * h, 2 * l, 2 * c, index=ix, return_trades=True)["trades"]
    assert [x[:2] for x in a] == [x[:2] for x in b] and np.allclose([x[2] * 2 for x in a], [x[2] for x in b])
    for x in a:
        e, q = ix[x[0]], ix[x[1]]; assert e.date() == q.date() and 580 <= e.hour * 60 + e.minute <= 900 and q.hour * 60 + q.minute <= 955
    assert all(p[1] < r[0] for p, r in zip(a, a[1:]))          # one position at a time
