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
    one = [1.0] * 49 + [None]                                    # 98 %: enough until 12-24, not any more
    assert "stops on only 49 of 50 trades: 1 missing" in S.stop_check(_payload(p, one))
    with pytest.raises(S.Refused, match="1 of 50 trades have no stop"):
        S.Book(S.chain([_payload(p, one)])[0], S.chain([_payload(p, one)])[1], 1.0, 0.0)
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
    # board 293 fine grid: 0.1 steps to 4 %, then 0.5 steps to 20 %
    assert S.GRID[0] == 0.1 and S.GRID[9] == 1.0 and S.GRID[39] == 4.0 and S.GRID[40] == 4.5 and S.GRID[-1] == 20.0
    assert len(S.GRID) == 72
    assert all(b > a for a, b in zip(S.GRID, S.GRID[1:]))


def test_safe_cross_interpolates_and_caps():
    rows = [{"risk_pct": x, "dd": d} for x, d in [(0.5, 10.0), (1.0, 18.0), (1.5, 26.0), (2.0, 34.0)]]
    key = lambda r: r["dd"]  # noqa: E731
    assert S.safe_cross(rows, key, 20, 5.0) == 1.12               # 1.0 + (20 - 18) / (26 - 18) x 0.5 = 1.125
    assert S.safe_cross(rows, key, 30, 5.0) == 1.75
    assert S.safe_cross(rows, key, 30, 1.6) == 1.6                # half the growth-optimal binds
    assert S.safe_cross(rows, key, 5, 5.0) == 0.25                # crosses before the first grid point: from (0, 0)
    assert S.safe_cross(rows, key, 50, 5.0) == 2.0                # never crosses: the grid's last risk
    assert S.safe_cross(rows, key, 20, None) is None              # no positive growth: nothing is safe


def test_markers_carry_safe_sizes():
    p, r = _coin(110, 90)
    res = S.sweep(*S.chain([_payload(p, r)]), sims=30)
    m = res["markers"]
    half = m["growth_optimal"] / 2.0
    assert m["half_growth_optimal"] == half
    for k in ("safe_real_20", "safe_bad_20", "safe_real_30", "safe_bad_30"):
        assert m[k] is not None and 0 < m[k] <= half + 1e-9, k
    assert m["safe_real_20"] <= m["safe_real_30"] and m["safe_bad_20"] <= m["safe_bad_30"]
    # interpolated, so it sits between the grid point that held and the one that broke the limit
    rows = res["rows"]
    if m["safe_real_20"] < half:
        lo = max(x["risk_pct"] for x in rows if x["max_dd_pct"] <= 20)
        assert lo <= m["safe_real_20"] <= lo + 0.5


def test_stops_line_and_not_eligible(tmp_path, monkeypatch):
    p, _ = _coin(30, 20)
    r = [2.0] * 25 + [4.0] * 25
    si = S.stop_info([_payload(p, r)])
    assert si == {"with": 50, "n": 50, "median_pts": 3.0}
    assert S.stops_line(si) == "Stops: real per-trade stop on 50 of 50 trades (median 3.00 pts)"
    assert "none recorded" in S.stops_line(S.stop_info([_payload(p, [None] * 50, risk_n=0)]))
    # no stop in the trades: refused, never a curve
    (tmp_path / "8_wf.json").write_text(json.dumps(_payload(p, [None] * 50, risk_n=0, risk_source="median")))
    with pytest.raises(S.Refused, match="no real stop in the trades"):
        S.run_id(8, "all", sims=0, folder=str(tmp_path), write=False)
    import tools.fs_mirror as M
    orig = S.store
    monkeypatch.setattr(S, "stored", lambda rid, db=None: None)

    def stored(strategy):
        seen = {}
        pl = dict(_payload(p, [None] * 50, risk_n=0, risk_source="median"), strategy=strategy)
        (tmp_path / "8_wf.json").write_text(json.dumps(pl))
        S.store = lambda rid, doc, db=None, log=print: seen.setdefault("doc", doc) and "store"
        try:
            assert S.post_series(8, folder=str(tmp_path), sims=0, log=lambda *a: None) == "store"
        finally:
            S.store = orig
        return seen["doc"]
    # owner 12-11: 'not eligible' ONLY for a file whose code has no stop (the stopless list) ...
    d = stored("NQDIP_1_0.py")
    assert d["state"] == "refused" and d["why"] == "no stop - not eligible" and d["stops"]["with"] == 0
    assert "st" not in d and d["strategy"] == "NQDIP_1_0.py"
    # ... a file with a stop it does not report yet is pending, never 'no stop'
    d = stored("ENGUQ_1M_ETH_1_0.py")
    assert d["why"] == "Stop not recorded yet - sizing pending" and "st" not in d
    assert M.UID


def _doc(**of):
    """A built table made from the lists of these names, every part marked with the name it came from."""
    st = {k: {"n": 5, "src": v} for k, v in of.items()}
    if len(of) == 2:
        st["both"] = {"n": 10, "src": "both"}
    n = 5 * len(of)
    return dict({"state": "built", "of": of, "st": st, "stops": {"with": n, "n": n, "median_pts": 3.0}}, **({"lb_at": {"x": 1}} if len(of) == 2 else {}))


def _src(d):
    return d and {k: v["src"] for k, v in d["st"].items()}


def test_rank():
    d = _doc(wf="t1-s1", lb="t2-s2")
    assert [S.rank(d, "wf", {"wf": i}) for i in ("t1-s1", "t1-", "t1-s9", "t9-s1", "t9-", None, "?")] == [2, 2, 0, 0, 0, 1, 1]
    assert S.rank(dict(d, of={}), "wf", {"wf": "t1-s1"}) == 1                         # a table without a name: cannot be told
    assert S.rank(dict(d, state="refused"), "wf", {}) == 0 == S.rank(None, "wf", {}) == S.rank(_doc(lb="a-b"), "wf", {})
    assert S.rank(dict(d, stops={"with": 9, "n": 10}), "wf", {"wf": "t1-s1"}) == 0    # a stand-in stop in it
    assert S.rank(dict(d, stops=None), "wf", {"wf": "t1-s1"}) == 0


def test_settle_part_by_part():
    old = _doc(wf="t1-s1", lb="t2-s2")
    ids = lambda wf=None, lb=None: {"wf": wf, "lb": lb}
    one = _doc(wf="t1-s1")
    # right in every part: the stored one stays whole, the fresh one comes first when it covers as much
    assert S.settle(old, _doc(wf="t1-s1", lb="t2-s2"), ids("t1-s1", "t2-s2")) is old
    new = _doc(wf="t1-s1", lb="t2-s2")
    assert S.settle(old, new, ids("t1-s1", "t2-s2"), fresh=True) is new
    assert S.settle(old, one, ids("t1-s1", "t2-"), fresh=True) is old                 # the saved lockbox list misses stops
    assert S.settle(old, _doc(lb="t2-s2"), ids(None, "t2-s2"), fresh=True) is old     # no walk-forward file on this PC
    assert S.settle(old, None, ids("t1-", "t2-")) is old
    assert S.settle(one, old, ids("t1-s1", "t2-s2")) is old and S.settle(None, one, ids()) is one
    # one list changed: only its part goes, and with it what was worked out over both
    for lb, new in (("t2-s7", _doc(lb="t2-s7")), ("t3-s3", _doc(lb="t3-s3"))):
        for wf in (None, "t1-"):
            got = S.settle(old, new, ids(wf, lb), fresh=True)
            assert _src(got) == {"wf": "t1-s1", "lb": lb} == got["of"] and "lb_at" not in got
            assert got["stops"] == {"with": 10, "n": 10, "median_pts": None}
    got = S.settle(old, None, ids("t1-", "t9-"))
    assert _src(got) == {"wf": "t1-s1"} and got["stops"]["n"] == 5 and "lb_at" not in got
    assert _src(S.settle(old, _doc(wf="t5-s5"), ids("t5-s5", "t2-s2"))) == {"wf": "t5-s5", "lb": "t2-s2"}
    # another copy never gets in, not even with a part nobody can check
    assert S.settle(one, _doc(wf="t8-s8", lb="t2-s2"), ids("t1-s1", None)) is one
    assert S.settle(one, _doc(wf="t8-s8", lb="t2-s2"), ids("t1-s1", "?")) is one
    assert S.settle(one, _doc(wf="t8-s8", lb="t2-s2"), ids("?", None)) is not None and _src(S.settle(one, _doc(wf="t8-s8"), ids("?"))) == {"wf": "t1-s1"}
    # what is proven beats what cannot be told; a walk-forward list without a table of its own = no table
    bare = {k: v for k, v in one.items() if k != "of"}
    assert S.settle(bare, one, ids("t1-s1")) is one and S.settle(bare, _doc(wf="t9-s9"), ids("t1-s1")) is bare
    assert S.settle(old, None, ids("t9-", "t2-")) is None and S.settle(None, _doc(lb="t2-s2"), ids("t9-", "t2-s2")) is None
    assert S.settle(None, None, ids()) is None
    # put together: the other fields come from the new table when it has a part in it, and a part without a name gets none
    got = S.settle(dict(old, of={}, tool="old", built_at=1), dict(_doc(lb="t2-s2"), tool="new", built_at=2), ids("t1-", "t2-s2"), fresh=True)
    assert got["of"] == {"lb": "t2-s2"} and set(got["st"]) == {"wf", "lb"} and (got["tool"], got["built_at"]) == ("new", 2)
    assert S.settle(dict(old, tool="old"), None, ids("t1-", "t9-"))["tool"] == "old"
    # and it gives way to a table with ALL as soon as one is proven in both parts
    assert S.settle(got, old, ids("t1-s1", "t2-s2")) is old and S.settle(dict(got, of=old["of"]), old, ids("t1-s1", "t2-s2")) is old
    assert S.settle(dict(got, of=old["of"]), old, ids("t1-s1", None)) is not old


def test_list_name():
    from augur_engine.risk_sizing import trades_id
    d = _payload([5.0, -1.0, 2.0], [2.0, 3.0, 4.0])
    i = trades_id(d["trades"])
    assert S.list_name(d) == i == S.list_name(dict(d, trades_id="old"))
    for r in ([5.0, None, 1.0], [5.0, 0, 1.0], [None] * 3):
        t = dict(d["trades"], r=r)
        assert S.list_name(dict(d, risk_n=sum(1 for v in r if v), trades=t)) == i.split("-")[0] + "-"
    assert S.list_name({"trades": {k: v for k, v in d["trades"].items() if k != "r"}}) == i.split("-")[0] + "-"
    assert S.list_name(dict(d, risk_source="median")) == i.split("-")[0] + "-"                             # stops that are not the strategy's own
    assert S.list_name({"trades_id": "ab-cd", "t_chunks": 2, "n_trades": 9, "risk_n": 9}) == "ab-cd"      # saved in parts
    assert S.list_name({"trades_id": "ab-cd", "t_chunks": 2, "n_trades": 9, "risk_n": 8}) == "ab-"
    assert S.list_name({"t_chunks": 2, "n_trades": 9}) == "?" and S.list_name(None) is None is S.list_name({})
    assert S.list_name({"trades": {"e": [], "x": [], "p": [], "r": []}}).endswith("-")                    # an empty list is a list


def test_post_series_on_the_pc_store(tmp_path, monkeypatch):
    """The publish step with a real store: no part that is right is lost, no part of other trades stays."""
    import tools.fs_mirror as M
    from augur_engine.risk_sizing import trades_id
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setenv("EDGELOG_FS_MIRROR", "1")
    assert M.db_path() == str(tmp_path / "m.db")          # never the real store
    M.connect().close()
    p, r = _coin(30, 20)
    f, said = tmp_path / "s", []
    f.mkdir()

    def save(**pl):
        for k in ("wf", "lb"):
            q = f / ("8_%s.json" % k)
            if k in pl:
                q.write_text(json.dumps(pl[k]))
            elif q.exists():
                q.unlink()

    def none(pl):
        return dict(pl, risk_n=0, risk_source="median", trades=dict(pl["trades"], r=[None] * len(pl["trades"]["p"])))

    def post(old):
        con = M.connect()
        try:
            if old:
                M.put(con, "runs/8/series/sizing", old, "test", merge=False)
            how = S.post_series(8, folder=str(f), sims=0, log=lambda *a: said.append(a[0]))
            return how, M.get(con, "runs/8/series/sizing")
        finally:
            con.close()
    wf, lb = _payload(p, r, z=[2] * len(p)), _payload(p[:24], r[:24])
    save(wf=wf, lb=lb)
    how, full = post(None)
    assert how == "store", said
    assert set(full["st"]) == {"wf", "lb", "both"} and full["of"] == {"wf": trades_id(wf["trades"]), "lb": trades_id(lb["trades"])}
    size1 = none(dict(wf, trades=dict(wf["trades"], z=[1] * len(p))))                 # saved with size 1 throughout, as six real runs
    for pl in (dict(wf=none(wf), lb=none(lb)), dict(wf=wf, lb=none(lb)), dict(wf=none(wf), lb=lb), dict(lb=lb), dict(wf=size1, lb=lb), dict(wf=wf)):
        save(**pl)
        assert post(full) == ("kept", full), pl.keys()
    save(wf=wf)                                                                      # a run with one list, worked out again: the new table is stored
    k = full["st"]["wf"]["n"]
    one = dict({q: v for q, v in full.items() if q != "lb_at"}, st={"wf": full["st"]["wf"]}, of={"wf": full["of"]["wf"]}, stops={"with": k, "n": k}, tool="older tool")
    how, got = post(one)
    assert how == "store" and set(got["st"]) == {"wf"} and got["tool"] == S.TOOL
    local = f / "8_sizing.json"
    assert local.exists()
    local.unlink()
    short = _payload(p[:24], [None] + r[1:24])
    save(lb=short)                                                                   # a new run: the lockbox comes first and misses a stop
    assert post({"state": "refused"})[1]["state"] == "refused"
    wide = _payload(p[:24], [r[0] * 2] + r[1:24])
    for pl in (dict(lb=wide), dict(wf=none(wf), lb=wide)):                           # the lockbox list has another stop: its part alone is new
        save(**pl)
        got = post(full)[1]
        assert got["st"]["wf"] == full["st"]["wf"] and got["of"]["lb"] == trades_id(wide["trades"]) and set(got["st"]) == {"wf", "lb"}
        assert not local.exists()                                                   # the local file holds whole new tables only
    p2 = [p[0] + 1.0] + p[1:]
    save(wf=wf, lb=none(_payload(p2[:24], r[:24])))
    assert post(full)[1]["st"] == {"wf": full["st"]["wf"]}
    save(wf=none(_payload(p2, r)), lb=none(lb))
    assert post(full)[1]["state"] == "refused"
    save(wf=none(wf), lb=none(_payload(p2[:24], r[:24])))                            # nothing new at all, one part of the old one goes
    how, got = post(full)
    assert how == "store" and got["st"] == {"wf": full["st"]["wf"]}
    save(wf=none(wf), lb=none(lb))
    assert post(dict(full, stops=dict(full["stops"], **{"with": full["stops"]["n"] - 1})))[1]["state"] == "refused"   # a stand-in stop in it


def test_stored_reads_firestore_without_a_pc_store(monkeypatch):
    import types
    import tools.fs_mirror as M
    monkeypatch.setattr(M, "enabled", lambda: False)

    class _D:
        def __getattr__(self, k):
            return (lambda *a: types.SimpleNamespace(exists=True, to_dict=lambda: {"state": "built"})) if k == "get" else (lambda *a: self)
    assert S.stored(8, _D()) == {"state": "built"} and S.stored(8) is None


def test_stopless_list_is_read_in_the_code():
    # every listed file exists, none takes return_levels, and the list carries the board 293 'no stop in code' set
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = S.stopless_files()
    for fn in ("NQDIP_1_0.py", "NQDIP_1_3.py", "TTIBS_1_0.py", "TTIBS_1_3.py", "MISC_EODREV_1_2.py",
               "MISC_OHABIT_1_0.py", "MISC_AUCHABIT_1_0.py", "MISC_SMALLLEGS_1_1.py", "MISC_BTCSWING_1_0.py",
               "MISC_DEFROT_1_0.py"):
        assert fn in files
    for fn in files:
        src = open(os.path.join(root, "augur_strategies", fn), encoding="utf-8").read()
        assert "return_levels" not in src, fn
    for fn in ("ENGUQ_1M_ETH_1_0.py", "TTMSQZ_3_0_ES30SS.py", "MISC_BTCEXPAND24_1_0.py"):
        assert fn not in files and S.stop_label(fn) == S.NOT_RECORDED
    assert S.stop_label("NQDIP_1_2") == S.NOT_ELIGIBLE and S.stop_label(None) == S.NOT_RECORDED
    # 12-23: the two kinds are kept apart, and only for listed files; files left out on purpose stay out
    with open(S.STOPLESS_JSON, encoding="utf-8") as fh:
        kinds = json.load(fh)["kinds"]
    assert set(kinds) <= set(files) and set(kinds.values()) == {"time_exit", "opposite_signal"}
    assert kinds["MISC_EXPCAL_1_0.py"] == "time_exit" and kinds["EMAX_1_0.py"] == "opposite_signal"
    assert "FLAWLESS_1_0.py" not in files    # v2 / v3 carry a real stop
    for fn in ("SUPERTREND_3_0.py", "PMAX_1_0.py"):    # a trailing line that can slip or that price can sit past
        assert kinds[fn] == "opposite_signal"


def test_compact_doc_and_lb_at(tmp_path):
    p, r = _coin(110, 90)
    (tmp_path / "5_wf.json").write_text(json.dumps(_payload(p, r)))
    (tmp_path / "5_lb.json").write_text(json.dumps(_payload(p[:60], r[:60])))
    out = S.run_id(5, "all", sims=20, folder=str(tmp_path), write=True)
    md = (tmp_path / "5_sizing.md").read_text()
    assert "Stops: real per-trade stop on 260 of 260 trades (median 1.00 pts)" in md
    assert "Safe risk/trade: DD 20 % ->" in md
    wm = out["stretches"]["wf"]["markers"]
    la = out["lb_at"]
    for k in ("safe_bad_20", "safe_real_20", "safe_bad_30", "safe_real_30"):
        assert la[k]["risk_pct"] == wm[k]
        one = S.sweep(*S.chain([_payload(p[:60], r[:60])]), grid=(wm[k],), sims=0)["rows"][0]
        assert la[k]["lb_cagr"] == one["cagr"] and la[k]["lb_max_dd_pct"] == one["max_dd_pct"]
    doc = S.compact(out)
    assert doc["state"] == "built" and set(doc["st"]) == {"wf", "lb", "both"}
    from augur_engine.risk_sizing import trades_id
    assert doc["of"] == {"wf": trades_id(_payload(p, r)["trades"]), "lb": trades_id(_payload(p[:60], r[:60])["trades"])}
    w = doc["st"]["wf"]
    assert w["x_dd"][0] == 0.1 and w["x_dd"][-1] == 3.0 and len(w["x_dd"]) == len(w["dd_real"]) == len(w["dd_bad"]) == 30
    assert w["x_g"][-1] == 16.0 and len(w["g_mc"]) == len(w["x_g"]) == 64
    assert w["safe_bad_20"] == wm["safe_bad_20"] and w["go"] == wm["growth_optimal"]
    assert w["r1"]["roc"] == S.row_at(out["stretches"]["wf"], 1.0)["cagr"]
    assert doc["lb_at"]["safe_bad_20"]["risk"] == wm["safe_bad_20"]
    assert len(json.dumps(doc)) < 20000                         # small: the page reads it per run


def test_store_goes_to_the_pc_store_first(tmp_path, monkeypatch):
    import tools.fs_mirror as M
    calls = []
    monkeypatch.setattr(M, "enabled", lambda: True)
    monkeypatch.setattr(M, "db_path", lambda: str(tmp_path / "mirror.db"))
    (tmp_path / "mirror.db").write_text("")

    class _Con:
        def close(self):
            calls.append("close")
    monkeypatch.setattr(M, "connect", lambda *a, **k: _Con())
    monkeypatch.setattr(M, "put", lambda con, path, data, sender, merge=True: calls.append((path, sender, merge)))
    assert S.store(575, {"v": 1}, log=lambda *a: None) == "store"
    assert calls[0] == ("runs/575/series/sizing", "sizing_sweep", False) and calls[-1] == "close"
    monkeypatch.setattr(M, "enabled", lambda: False)
    assert S.store(575, {"v": 1}, log=lambda *a: None) is None    # no store, no client: local json only


def test_oos_check_reads_wf_choice_on_lb():
    p, r = _coin(110, 90)
    wf = S.sweep(*S.chain([_payload(p, r)]), sims=20)
    lb = S.sweep(*S.chain([_payload(p[:60], r[:60])]), sims=20)
    oc = S.oos_check(wf, lb)
    g = wf["markers"]["growth_optimal"]
    assert oc["growth_optimal"]["risk_pct"] == g
    assert oc["growth_optimal"]["lb_cagr"] == S.row_at(lb, g)["cagr"]
