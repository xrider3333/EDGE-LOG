"""tools/sizing_sweep.py - the risk-per-trade leverage curve (owner 12-11).

Pins: the growth-optimal risk of a known coin-flip edge (Kelly f = p - q), the refusal on runs with no real stop,
bit-for-bit agreement with augur_engine.risk_sizing (the run series' r1 / r2 / r3 columns), the recommended-risk
rule (MC 95th-pct DD under the limit, capped at half the growth-optimal), and the gain-to-recover arithmetic."""
import datetime as dt
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from augur_engine.risk_sizing import read_chain, size_chain  # noqa: E402
from tools import sizing_sweep as S  # noqa: E402


def _payload(p, r, *, mult=1.0, cost=0.0, overlap=False, risk_n=None, risk_source="stop", z=None, seed=None):
    """One trade per weekday from 2015-01-05; entry 10:00 UTC, exit 15:00 (or the NEXT day's 12:00 when overlap)."""
    n = len(p)
    d0 = dt.date(2015, 1, 5)
    days, d = [], d0
    while len(days) < n + 2:
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)
    e, x, dd = [], [], []
    for i in range(n):
        ts = dt.datetime.combine(days[i], dt.time(10), tzinfo=dt.timezone.utc).timestamp()
        if overlap and i % 3 == 0:
            xt = dt.datetime.combine(days[i + 1], dt.time(12), tzinfo=dt.timezone.utc).timestamp()
            xd = days[i + 1]
        elif overlap and i % 7 == 0:
            xt, xd = ts, days[i]                     # same-bar trade (exit == entry)
        else:
            xt, xd = ts + 5 * 3600, days[i]
        e.append(int(ts))
        x.append(int(xt))
        dd.append(xd.isoformat())
    return {"run": 1, "mult": mult, "cost_pts": cost, "risk_source": risk_source,
            "risk_n": (sum(1 for v in r if v) if risk_n is None else risk_n),
            "trades": {"e": e, "x": x, "s": [1] * n, "p": list(p), "z": (z or [1] * n), "r": list(r),
                       "f": [1] * n, "d": dd},
            "daily": {"d": [d.isoformat() for d in days[:n + 1]]}}


def _coin(n_win=550, n_loss=450, seed=3):
    rng = np.random.default_rng(seed)
    p = np.array([1.0] * n_win + [-1.0] * n_loss)
    rng.shuffle(p)
    return p.tolist(), [1.0] * len(p)


def test_coin_flip_growth_optimal_is_kelly():
    # +1R / -1R at 55 / 45: Kelly f = p - q = 10 % risk per trade; trades never overlap, so the order is irrelevant
    p, r = _coin()
    pl = _payload(p, r)
    cols, days, mult, cost = S.chain([pl])
    res = S.sweep(cols, days, mult, cost, sims=0)
    assert res["markers"]["growth_optimal"] == 10.0
    by = {row["risk_pct"]: row["cagr"] for row in res["rows"]}
    assert by[10.0] > by[9.0] and by[10.0] > by[11.0]          # the hump peaks at f*
    assert by[20.0] < by[5.0]                                   # over-betting gives growth back
    assert by[1.0] < by[2.0] < by[5.0]


def test_coin_flip_mc_order_free_when_no_overlap():
    p, r = _coin(110, 90)
    pl = _payload(p, r)
    cols, days, mult, cost = S.chain([pl])
    res = S.sweep(cols, days, mult, cost, grid=(5.0,), sims=50)
    row = res["rows"][0]
    # end equity is a product of (1 + f x outcome) up to micro rounding: every reshuffle ends within a hair
    assert abs(row["mc"]["cagr_p50"] - row["cagr"]) < 0.3
    assert abs(row["mc"]["cagr_p5"] - row["cagr"]) < 0.3


def test_refuses_without_real_stop():
    p, _ = _coin(30, 20)
    pl = _payload(p, [None] * 50, risk_n=0, risk_source="median")
    assert "median" in S.stop_check(pl)
    pl2 = _payload(p, [None] * 50, risk_n=0, risk_source=None)
    assert S.stop_check(pl2)
    part = [1.0] * 40 + [None] * 10                              # 80 % coverage
    assert "only 40 of 50" in S.stop_check(_payload(p, part))
    assert S.stop_check(_payload(p, [1.0] * 50)) is None


def test_run_id_refuses_and_writes_nothing(tmp_path):
    p, _ = _coin(30, 20)
    pl = _payload(p, [None] * 50, risk_n=0, risk_source="median")
    (tmp_path / "9_wf.json").write_text(json.dumps(pl))
    with pytest.raises(S.Refused):
        S.run_id(9, "wf", sims=0, folder=str(tmp_path))
    assert not (tmp_path / "9_sizing.json").exists()
    assert S.main(["9", "--stretch", "wf", "--sims", "0", "--folder", str(tmp_path)]) == 2


@pytest.mark.parametrize("pct", [0.01, 0.02, 0.03, 0.07])
def test_agrees_with_risk_sizing_size_chain(pct):
    # overlapping + same-bar trades, varied stops, cost, a tilt column, the 10-contract cap and micro rounding
    rng = np.random.default_rng(7)
    n = 400
    p = np.round(rng.normal(0.6, 12.0, n), 3).tolist()
    r = np.round(rng.uniform(4.0, 40.0, n), 3).tolist()
    z = [1.0 if i % 5 else 2.0 for i in range(n)]
    pl = _payload(p, r, mult=20.0, cost=0.783, overlap=True, z=z)
    cols, days, mult, cost = S.chain([pl])
    trades = [{k: cols[k][i] for k in ("e", "x", "p", "z", "r", "d")} for i in range(n)]
    ref = read_chain(size_chain(trades, point_value=mult, cost_pts=cost, pct=pct, start=30_000.0,
                                max_contracts=10.0, micro=0.1), days, 30_000.0)
    res = S.sweep(cols, days, mult, cost, grid=(pct * 100,), sims=0, start=30_000.0, cap=10.0)
    row = res["rows"][0]
    assert abs(row["end_equity"] - ref["end_equity"]) < 0.01
    assert row["trades"] == ref["trades"] and row["skipped"] == ref["skipped"]
    assert row["max_contracts"] == ref["max_contracts"]
    assert row["ruin"] == ref["ruin"]
    assert abs(row["max_dd_pct"] - ref["dd_pct"]) < 0.01


@pytest.mark.parametrize("rid", ["575", "555", "557"])
def test_agrees_with_stored_r1_column(rid):
    p = os.path.join(S.SERIES_DIR, "%s_wf.json" % rid)
    if not os.path.exists(p):
        pytest.skip("no local series for #%s" % rid)
    pl = json.load(open(p, encoding="utf-8"))
    if S.stop_check(pl) or "sizing" not in pl:
        pytest.skip("#%s has no stops / no sizing block" % rid)
    sz = pl["sizing"]
    cols, days, mult, cost = S.chain([pl])
    res = S.sweep(cols, days, mult, cost, grid=(1.0, 2.0, 3.0), sims=0, start=sz["start"],
                  cap=sz["max_contracts_cap"])
    n = len(cols["p"])
    trades = [{k: cols[k][i] for k in ("e", "x", "p", "z", "r", "d")} for i in range(n)]
    # a block built before board 249 (12-04, same-bar banking) is stale: then today's size_chain is the reference
    fresh = pl.get("built_at", "") >= "2026-12-04T21:20"
    for row, k in zip(res["rows"], ("r1", "r2", "r3")):
        c = sz["cols"][k]
        if not fresh:
            c = read_chain(size_chain(trades, point_value=mult, cost_pts=cost, pct=c["pct"], start=sz["start"],
                                      max_contracts=sz["max_contracts_cap"], micro=sz["micro"]),
                           pl["daily"]["d"], sz["start"])
        assert abs(row["end_equity"] - c["end_equity"]) < 0.01, k
        assert row["trades"] == c["trades"] and row["skipped"] == c["skipped"], k
        assert abs(row["max_dd_pct"] - c["dd_pct"]) < 0.01, k


def _rows(pairs):
    return [{"risk_pct": p, "cagr": 1.0, "max_dd_pct": 1.0, "mc": {"dd_p95": d, "cagr_p50": 1.0}} for p, d in pairs]


def test_recommend_rule():
    rows = _rows([(0.5, 5), (1.0, 12), (2.0, 19), (3.0, 25), (4.0, 31), (6.0, 50)])
    assert S.recommend(rows, 20, 8.0) == 2.0                    # DD binds
    assert S.recommend(rows, 30, 8.0) == 3.0
    assert S.recommend(rows, 30, 4.0) == 2.0                    # half of growth-optimal binds
    assert S.recommend(rows, 3, 8.0) is None                    # nothing inside the limit
    assert S.recommend(rows, 20, None) is None                  # no positive growth anywhere


def test_recover_gain():
    assert S.recover_gain(50.0) == 100.0
    assert S.recover_gain(20.0) == 25.0
    assert S.recover_gain(0.0) == 0.0
    assert S.recover_gain(100.0) is None


def test_grid():
    assert S.GRID[0] == 0.25 and S.GRID[19] == 5.0 and S.GRID[20] == 6.0 and S.GRID[-1] == 20.0
    assert len(S.GRID) == 35


def test_oos_check_reads_wf_choice_on_lb():
    p, r = _coin(110, 90)
    wf = S.sweep(*S.chain([_payload(p, r)]), sims=20)
    lb = S.sweep(*S.chain([_payload(p[:60], r[:60])]), sims=20)
    oc = S.oos_check(wf, lb)
    g = wf["markers"]["growth_optimal"]
    assert oc["growth_optimal"]["risk_pct"] == g
    assert oc["growth_optimal"]["lb_cagr"] == S.row_at(lb, g)["cagr"]
