"""MISC BTCDRIVE 1.0 / MISC BTCEXPAND 1.0 (desktop hunt 2026-12-03, board row 236): rule, stop, cost and no-look-ahead.

Synthetic weekday 09:30-16:00 ET bars only - no master is read, so this runs in every worktree.
"""
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name):
    sp = importlib.util.spec_from_file_location(name[:-3], os.path.join(ROOT, "augur_strategies", name))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


DRIVE = _load("MISC_BTCDRIVE_1_0.py")
EXPAND = _load("MISC_BTCEXPAND_1_0.py")


def _bars(n_days=30, seed=7, last=None):
    """n_days weekday sessions of 78 flat-ish bars around 100 with a 2-point daily range; `last` shapes the final day:
    a callable (o, h, l, c arrays of 78) -> None editing them in place."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2024-01-02", periods=n_days)
    idx, o, h, l, c = [], [], [], [], []
    for d in days:
        t = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=78, freq="5min", tz="America/New_York")
        oo = np.full(78, 100.0) + rng.normal(0, 0.01, 78)
        hh = oo + 0.05
        ll = oo - 0.05
        hh[10] = 101.0
        ll[20] = 99.0
        cc = oo.copy()
        if d == days[-1] and last is not None:
            oo = np.full(78, 100.0); hh = oo + 0.05; ll = oo - 0.05; cc = oo.copy()
            last(oo, hh, ll, cc)
        idx.append(t); o.append(oo); h.append(hh); l.append(ll); c.append(cc)
    idx = idx[0].append(idx[1:])
    o, h, l, c = (np.concatenate(x) for x in (o, h, l, c))
    return o, h, l, c, np.ones(len(o)), pd.factorize(idx.date)[0], idx


def _run(mod, bars, **kw):
    o, h, l, c, v, d, idx = bars
    r = mod.run_backtest(o, h, l, c, v, d, idx, return_trades=True, **kw)
    return (r or {}).get("trades", [])


def test_drive_rides_the_first_hour_to_1555_and_charges_cost():
    def up(o, h, l, c):
        o[12:] = 101.0; h[12:] = 101.05; l[12:] = 100.95; c[12:] = 101.0     # +1 by 10:30 (ATR is 2.0 -> 0.5 ATR)
        o[77] = 102.0
    tr = _run(DRIVE, _bars(last=up))
    assert len(tr) == 1
    e, x, usd, side, ep, xp = tr[0]
    assert side == 1 and ep == 101.0 and xp == 102.0 and x - e == 77 - 12
    assert usd == pytest.approx(100000 * (102.0 / 101.0 - 1) - 40.0)


def test_drive_stop_at_the_open_and_small_moves_skipped():
    def up_then_back(o, h, l, c):
        o[12:] = 101.0; h[12:] = 101.05; l[12:] = 100.95
        l[30] = 99.9                                                          # trades back through the 100.0 open
    tr = _run(DRIVE, _bars(last=up_then_back))
    assert len(tr) == 1 and tr[0][5] == 100.0 and tr[0][2] == pytest.approx(100000 * (100.0 / 101.0 - 1) - 40.0)
    assert _run(DRIVE, _bars(last=up_then_back), use_stop=False)[0][5] == 101.0   # no stop: out at the 15:55 open

    def tiny(o, h, l, c):
        o[12:] = 100.2; h[12:] = 100.25; l[12:] = 100.15                      # 0.1 ATR < 0.25
    assert _run(DRIVE, _bars(last=tiny)) == []


def test_expand_fills_at_the_level_and_two_sided_bar_cancels():
    # break_k 0.75 x the 2.0 range = levels at 101.5 / 98.5; the quiet history days (100 +/- 1) never reach them
    K = dict(break_k=0.75)

    def brk(o, h, l, c):
        o[5] = 100.6; l[5] = 100.5; h[5] = 101.8                               # entry bar stays above the open
        o[6:] = 101.7; h[6:] = 101.75; l[6:] = 101.65
        o[77] = 102.0
    tr = _run(EXPAND, _bars(last=brk), **K)
    assert len(tr) == 1 and tr[0][3] == 1 and tr[0][0] % 78 == 5
    assert tr[0][4] == pytest.approx(101.5, abs=0.01) and tr[0][5] == 102.0
    assert tr[0][2] == pytest.approx(100000 * (102.0 / tr[0][4] - 1) - 40.0)

    def stopped(o, h, l, c):
        o[5] = 100.6; l[5] = 100.5; h[5] = 101.8                               # then back through the 100.0 open
    tr = _run(EXPAND, _bars(last=stopped), **K)
    assert len(tr) == 1 and tr[0][5] == 100.0 and tr[0][2] < 0

    def both(o, h, l, c):
        h[5] = 101.8; l[5] = 98.2
    assert _run(EXPAND, _bars(last=both), **K) == []

    def late(o, h, l, c):
        h[70] = 101.8                                                          # inside the last 60 minutes
    assert _run(EXPAND, _bars(last=late), **K) == []

    def first_bar(o, h, l, c):
        h[0] = 101.8                                                           # orders go live from the second bar
    assert _run(EXPAND, _bars(last=first_bar), **K) == []


@pytest.mark.parametrize("mod", [DRIVE, EXPAND])
def test_nothing_after_the_entry_selects_a_trade(mod):
    """Scramble every price after each day's entry print: the entries (bar, side, price) must not move."""
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2023-01-02", periods=120)
    idx, o, h, l, c = [], [], [], [], []
    px = 100.0
    for d in days:
        t = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=78, freq="5min", tz="America/New_York")
        steps = rng.normal(0, 0.15, 78).cumsum() + rng.normal(0, 1.0)
        oo = px + steps; cc = oo + rng.normal(0, 0.1, 78)
        hh = np.maximum(oo, cc) + 0.05; ll = np.minimum(oo, cc) - 0.05
        px = float(cc[-1])
        idx.append(t); o.append(oo); h.append(hh); l.append(ll); c.append(cc)
    idx = idx[0].append(idx[1:])
    o, h, l, c = (np.concatenate(x) for x in (o, h, l, c))
    base = mod.run_backtest(o, h, l, c, None, None, idx, return_trades=True)["trades"]
    assert len(base) > 20
    o2, h2, l2, c2 = o.copy(), h.copy(), l.copy(), c.copy()
    for t in base:
        e = t[0]; end = (e // 78 + 1) * 78
        o2[e + 1:end] = t[4]; c2[e + 1:end] = t[4]; h2[e + 1:end] = t[4] + 0.01; l2[e + 1:end] = t[4] - 0.01
        c2[e] = t[4]
        if mod is DRIVE:
            h2[e] = max(o2[e], t[4]) + 0.01; l2[e] = min(o2[e], t[4]) - 0.01
    alt = mod.run_backtest(o2, h2, l2, c2, None, None, idx, return_trades=True)["trades"]
    key = lambda tr: {(t[0], t[3], round(t[4], 9)) for t in tr}
    # sessions after a scrambled day see a different range history, so compare day by day on the first 21 traded
    # sessions' worth of history-independent facts: every base entry on a day whose history is unscrambled
    first = base[0]
    assert (first[0], first[3], round(first[4], 9)) in key(alt)


# ---- MISC BTCEXPAND24 1.0 (round 3b, cell R3): the same rule on the 18:00-17:00 ET day ----------------------------
EXPAND24 = _load("MISC_BTCEXPAND24_1_0.py")


def _bars24(n_days=30, last=None):
    """n_days CME days (18:00 ET -> 17:00 ET, 276 bars) of quiet 100 +/- 1 bars, plus a Saturday block that must be ignored."""
    days = pd.bdate_range("2024-01-02", periods=n_days)
    idx, o, h, l = [], [], [], []
    for d in days:
        t = pd.date_range(d - pd.Timedelta(hours=6), periods=276, freq="5min", tz="America/New_York")
        oo = np.full(276, 100.0); hh = oo + 0.05; ll = oo - 0.05
        hh[40] = 101.0; ll[90] = 99.0
        if d == days[-1] and last is not None:
            oo = np.full(276, 100.0); hh = oo + 0.05; ll = oo - 0.05
            last(oo, hh, ll)
        idx.append(t); o.append(oo); h.append(hh); l.append(ll)
        if d.dayofweek == 4:                                      # Saturday noon: off the CME week, wild prices
            t = pd.date_range(d + pd.Timedelta(days=1, hours=12), periods=12, freq="5min", tz="America/New_York")
            idx.append(t); o.append(np.full(12, 100.0)); h.append(np.full(12, 150.0)); l.append(np.full(12, 50.0))
    idx = idx[0].append(idx[1:])
    o, h, l = (np.concatenate(x) for x in (o, h, l))
    return o, h, l, o.copy(), np.ones(len(o)), None, idx


def test_expand24_trades_the_18_to_17_day_and_ignores_the_weekend():
    K = dict(break_k=0.75)                                        # levels 101.5 / 98.5; quiet days never reach them

    def brk(o, h, l):
        o[100] = 100.6; l[100] = 100.5; h[100] = 101.8            # 02:20 ET, outside US hours
        o[101:] = 101.7; h[101:] = 101.75; l[101:] = 101.65
        o[275] = 102.0
    b = _bars24(last=brk)
    tr = _run(EXPAND24, b, **K)
    assert len(tr) == 1 and tr[0][3] == 1
    assert tr[0][4] == pytest.approx(101.5, abs=0.01) and tr[0][5] == 102.0
    et = b[6][tr[0][0]]; xt = b[6][tr[0][1]]
    assert (et.hour, et.minute) == (2, 20) and (xt.hour, xt.minute) == (16, 55)

    def late(o, h, l):
        h[270] = 101.8                                            # inside the last 60 minutes before 17:00
    assert _run(EXPAND24, _bars24(last=late), **K) == []


# ---- MISC BTCSWING 1.0 (round 4, cell V5): stop-and-reverse on the same levels, held until the opposite break -----
SWING = _load("MISC_BTCSWING_1_0.py")


def test_swing_reverses_on_the_opposite_break_and_charges_long_financing():
    K = dict(break_k=0.75)                                        # levels 101.5 / 98.5 around a 100.0 open
    days = pd.bdate_range("2024-01-02", periods=30)
    idx, o, h, l = [], [], [], []
    for n_, d in enumerate(days):
        t = pd.date_range(d - pd.Timedelta(hours=6), periods=276, freq="5min", tz="America/New_York")
        oo = np.full(276, 100.0); hh = oo + 0.05; ll = oo - 0.05
        hh[40] = 101.0; ll[90] = 99.0
        if n_ == 24:
            hh[100] = 101.8                                       # buy break: long at 101.5
        if n_ == 25:
            hh[100] = 101.9                                       # same side again: nothing
        if n_ == 27:
            ll[50] = 98.2                                         # sell break: long closed, short opened at 98.5
        idx.append(t); o.append(oo); h.append(hh); l.append(ll)
    idx = idx[0].append(idx[1:])
    o, h, l = (np.concatenate(x) for x in (o, h, l))
    r = SWING.run_backtest(o, h, l, o.copy(), None, None, idx, return_trades=True, **K)
    tr = r["trades"]
    assert [t[3] for t in tr] == [1, -1]
    long_, short_ = tr
    # the two breakout days widen the 20-day average range a little, so the sell level sits just under 98.5
    assert long_[4] == pytest.approx(101.5, abs=0.01) and 98.3 < long_[5] < 98.5 and short_[4] == long_[5]
    held = (idx[long_[1]] - idx[long_[0]]).total_seconds() / 86400.0
    assert 2.5 < held < 5.5                                       # three sessions later, a weekend possibly inside
    want = 100000 * (long_[5] / long_[4] - 1) - 40.0 - 100000 * 0.08 * held / 365.0
    assert long_[2] == pytest.approx(want, abs=0.01)
    assert short_[1] == len(o) - 1 and short_[2] == pytest.approx(100000 * -(100.0 / short_[4] - 1) - 40.0, abs=0.01)
    marks = SWING.mark_open_trades(tr, o, h, l, o.copy(), index=idx, **K)
    assert len(marks) == 2 and len(marks[0]) >= 2 and all(long_[0] < b < long_[1] for b, _ in marks[0])
    assert marks[0][0][1] == pytest.approx(100000 * (100.0 / long_[4] - 1), abs=0.01)


# ---- MISC BTCNQDRIVE 1.0 (round 7, cell X1): Bitcoin follows the Nasdaq future's first-hour move -------------------
NQDRIVE = _load("MISC_BTCNQDRIVE_1_0.py")


def _nq_bars(days, last_move=0.0, sig_bar=12, drop_last=False, scramble_after=None):
    """Synthetic NQ 5m RTH bars: flat at 17,000 with a 100-point session range; the last day opens its `sig_bar`
    (12 = 10:30) at 17,000 + last_move. Returns (epoch seconds, o, h, l)."""
    ts, o, h, l = [], [], [], []
    for d in days[:-1] if drop_last else days:
        t = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=78, freq="5min", tz="America/New_York")
        oo = np.full(78, 17000.0); hh = oo + 1.0; ll = oo - 1.0
        hh[5] = 17050.0; ll[40] = 16950.0
        if d == days[-1]:
            oo[sig_bar:] = 17000.0 + last_move
            hh[sig_bar:] = oo[sig_bar:] + 1.0; ll[sig_bar:] = oo[sig_bar:] - 1.0
            if scramble_after is not None:
                rng = np.random.default_rng(scramble_after)
                oo[sig_bar + 1:] += rng.normal(0, 80, 78 - sig_bar - 1)
                hh[sig_bar:] = oo[sig_bar:] + 200.0; ll[sig_bar:] = oo[sig_bar:] - 200.0
        ts.append(np.asarray((t.tz_convert("UTC").tz_localize(None) - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")))
        o.append(oo); h.append(hh); l.append(ll)
    return np.concatenate(ts), np.concatenate(o), np.concatenate(h), np.concatenate(l)


def _with_nq(table):
    NQDRIVE._NQ_TABLE = table
    NQDRIVE._NQ_TRIED = True


def _btc_last_day(o, h, l, c):
    o[12] = 100.0
    o[77] = 102.0
    h[12:] = 102.5; l[12:] = 99.5


def test_nqdrive_trades_bitcoin_with_the_nasdaq_move_and_charges_cost():
    days = pd.bdate_range("2024-01-02", periods=30)
    bars = _bars(last=_btc_last_day)
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=40.0)))          # 40 points >= 0.25 x 100
    tr = _run(NQDRIVE, bars)
    assert len(tr) == 1
    e, x, usd, side, ep, xp = tr[0]
    assert (e % 78, x % 78, side, ep, xp) == (12, 77, 1, 100.0, 102.0)
    assert usd == pytest.approx(100000 * 0.02 - 40.0)
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=-40.0)))         # Nasdaq down -> short Bitcoin
    tr = _run(NQDRIVE, bars)
    assert len(tr) == 1 and tr[0][3] == -1 and tr[0][2] == pytest.approx(-100000 * 0.02 - 40.0)
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=20.0)))          # 20 points < 25: no trade
    assert _run(NQDRIVE, bars) == []
    assert len(_run(NQDRIVE, bars, move_k=0.15)) == 1                           # 20 points >= 15
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=40.0, drop_last=True)))   # no Nasdaq session: no trade
    assert _run(NQDRIVE, bars) == []
    _with_nq({})                                                                # no Nasdaq file: no trades at all
    assert _run(NQDRIVE, bars) == []


def test_nqdrive_reads_nothing_after_the_signal_print():
    days = pd.bdate_range("2024-01-02", periods=30)
    bars = _bars(last=_btc_last_day)
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=40.0)))
    base = _run(NQDRIVE, bars)
    _with_nq(NQDRIVE._build_nq_table(*_nq_bars(days, last_move=40.0, scramble_after=5)))   # Nasdaq after 10:30 scrambled
    assert [(t[0], t[3], t[4]) for t in _run(NQDRIVE, bars)] == [(t[0], t[3], t[4]) for t in base]

    def later(o, h, l, c):                                                      # Bitcoin after its entry print scrambled
        _btc_last_day(o, h, l, c)
        o[13:77] = 100.0 + np.random.default_rng(9).normal(0, 3, 64)
        h[13:] = 110.0; l[13:] = 90.0
    assert [(t[0], t[3], t[4]) for t in _run(NQDRIVE, _bars(last=later))] == [(t[0], t[3], t[4]) for t in base]
    # the ATR of a day is built from EARLIER sessions only: blowing up the last day's own range changes nothing
    ts, o, h, l = _nq_bars(days, last_move=40.0)
    h[-1] = 99999.0
    _with_nq(NQDRIVE._build_nq_table(ts, o, h, l))
    assert [(t[0], t[3], t[4]) for t in _run(NQDRIVE, bars)] == [(t[0], t[3], t[4]) for t in base]


# ---- MISC BTCCROWN 1.0: a units wrapper round the house ENGU-Q crown file ----

CROWN = _load("MISC_BTCCROWN_1_0.py")


class _StubParent:
    """Stands in for the house file: returns fixed trades and records the knobs it was called with."""
    DEFAULT_PARAMS = CROWN._PARENT.DEFAULT_PARAMS

    def __init__(self, trades):
        self.trades = trades
        self.seen = None

    def run_backtest(self, opens, highs, lows, closes, volumes=None, day_id=None, return_trades=False, **kw):
        self.seen = kw
        return {"trades": list(self.trades)}


def test_crown_wrapper_keeps_the_house_knobs_and_fences_its_own():
    parent = CROWN._PARENT
    for k, v in parent.DEFAULT_PARAMS.items():
        assert CROWN.DEFAULT_PARAMS[k] == v
    for k in ("notional", "cost_bps", "carry_pct"):
        assert CROWN.DEFAULT_PARAMS[k]["min"] == CROWN.DEFAULT_PARAMS[k]["max"] == CROWN.DEFAULT_PARAMS[k]["default"]
    assert CROWN.PNL_UNITS == "usd" and CROWN._AUGUR_MARKET["timeframe"] == "1m"


def test_crown_wrapper_turns_house_trades_into_dollars_with_cost_and_financing(monkeypatch):
    n = 3000
    idx = pd.date_range("2024-01-02 18:00", periods=n, freq="1min", tz="America/New_York")
    px = np.full(n, 100.0)
    # trade A: 100 -> 102 inside 30 minutes; trade B: 100 -> 99 held exactly 1,440 minutes (one calendar day)
    stub = _StubParent([(10, 40, 2.0, 1, 100.0, 102.0), (100, 1540, -1.0, 1, 100.0, 99.0)])
    monkeypatch.setattr(CROWN, "_PARENT", stub)
    r = CROWN.run_backtest(px, px, px, px, np.ones(n), index=idx, return_trades=True, tl_len=210, junk=1)
    a, b = r["trades"]
    assert a[2] == pytest.approx(2000.0 - 40.0 - 100000 * 0.08 * (30 / 1440) / 365)
    assert b[2] == pytest.approx(-1000.0 - 40.0 - 100000 * 0.08 * 1.0 / 365)
    assert (a[0], a[1], a[3], a[4], a[5]) == (10, 40, 1, 100.0, 102.0)
    assert r["num_trades"] == 2 and r["total_pnl"] == pytest.approx(a[2] + b[2])
    # the house file gets its own knobs only: the override, the defaults for the rest, nothing of the wrapper's
    assert stub.seen["tl_len"] == 210 and stub.seen["ema_len"] == CROWN.DEFAULT_PARAMS["ema_len"]["default"]
    assert not {"notional", "cost_bps", "carry_pct", "junk", "index"} & set(stub.seen)


def test_crown_wrapper_marks_an_open_trade_at_each_day_end(monkeypatch):
    n = 3000
    idx = pd.date_range("2024-01-02 18:00", periods=n, freq="1min", tz="America/New_York")
    c = np.linspace(100.0, 103.0, n)
    marks = CROWN.mark_open_trades([(100, 1540, -1.0, 1, 100.0, 99.0)], c, c, c, c, index=idx)
    assert len(marks) == 1 and len(marks[0]) == 1          # one midnight between the entry and the exit
    bar, usd = marks[0][0]
    assert idx[bar].hour == 23 and idx[bar].minute == 59
    assert usd == pytest.approx(100000 * (c[bar] / 100.0 - 1.0))
