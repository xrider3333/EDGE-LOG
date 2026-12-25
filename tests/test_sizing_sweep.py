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


def test_post_series_keeps_a_right_table(tmp_path, monkeypatch):
    """12-24 review: a publish step must not wipe a table that has every stop of the same trades (its stops came from a second
    replay), nor a complete walk-forward because the lockbox list misses a stop."""
    from augur_engine.risk_sizing import same_trades, trades_id
    p, r = _coin(30, 20)
    q, rq = p[:24], r[:24]
    box = {}
    monkeypatch.setattr(S, "stored", lambda rid, db=None: box.get("doc"))
    monkeypatch.setattr(S, "store", lambda rid, doc, db=None, log=print: box.__setitem__("doc", doc) or "store")

    def save(wf, lb):
        (tmp_path / "8_wf.json").write_text(json.dumps(wf))
        (tmp_path / "8_lb.json").write_text(json.dumps(lb))

    def none(pl):
        return dict(pl, risk_n=0, risk_source="median", trades=dict(pl["trades"], r=[None] * len(pl["trades"]["p"])))

    def post():
        return S.post_series(8, folder=str(tmp_path), sims=0, log=lambda *a: None)
    wf, lb = _payload(p, r), _payload(q, rq)
    save(wf, lb)
    assert post() == "store" and set(box["doc"]["st"]) == {"wf", "lb", "both"}
    full = json.loads(json.dumps(box["doc"]))
    # the saved lists lose their stops: the table stays, named or not, and gets the names of the lists it stands for
    for old in (full, {k: v for k, v in full.items() if k != "of"}):
        for a, b in ((none(wf), none(lb)), (wf, none(lb)), (none(wf), lb)):
            box["doc"] = json.loads(json.dumps(old))
            save(a, b)
            assert post() in ("store", "kept") and box["doc"]["st"] == full["st"]
            assert same_trades(box["doc"]["of"]["wf"], trades_id(a["trades"])) and same_trades(box["doc"]["of"]["lb"], trades_id(b["trades"]))
    # other trades in a list: the table goes; the complete walk-forward keeps its own part
    p2 = [p[0] + 1.0] + p[1:]
    for old in (full, {k: v for k, v in full.items() if k != "of"}):
        box["doc"] = json.loads(json.dumps(old))
        save(none(_payload(p2, r)), none(lb))
        post()
        assert box["doc"]["state"] == "refused"
        box["doc"] = json.loads(json.dumps(old))
        save(wf, none(_payload([q[0] + 1.0] + q[1:], rq)))
        post()
        assert box["doc"]["state"] == "built" and box["doc"]["st"] == {"wf": full["st"]["wf"]}
        box["doc"] = json.loads(json.dumps(old))
        save(_payload(p, [v * 2 for v in r]), none(lb))                       # the walk-forward list has other stops now
        post()
        assert set(box["doc"]["st"]) == {"wf"} and box["doc"]["st"]["wf"] != full["st"]["wf"]
    # a table that itself misses a stop never stays
    box["doc"] = dict(full, stops=dict(full["stops"], **{"with": full["stops"]["n"] - 1}))
    save(none(wf), none(lb))
    post()
    assert box["doc"]["state"] == "refused"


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
