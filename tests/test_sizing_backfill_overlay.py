"""Board 293 (owner 12-12: "fix the desktop code so that it can run those in the future") - the 12 runs the desktop
refused in the 12-11 size-chart backfill.

Pins, with no Firestore and no market data:
  * the LEVELS OVERLAY: return_levels on / off gives IDENTICAL trades on the real strategy files (ENGU-Q 1m ETH, its
    COOLDOWN wrapper, NOISE 1.0), the overlay's trades must equal the pinned ones before a stop is taken
    (overlay_parity / apply_overlay_stops), the overlay checkout carries today's file + its wrapper parent, and
    fill_missing_stops tries the overlay first and the current-file pass second;
  * #443: a PINNED backfill_wf_oos that predates 'db_adj_eth' is taught today's source -> session map;
  * NOISE #362 / #344: trades whose own params set no stop make the sizing 'no stop - not eligible', with the folds;
  * the LB refusal names the sessions the dated backups lack;
  * tools/sizing_backfill.py: run lists, a refused sizing doc replaced only by a sized one, re-reading a stopless WF."""
import json
import os
import subprocess
import sys
import types

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import run_trades_series as R  # noqa: E402
from tools import sizing_sweep as S  # noqa: E402
from tools import sizing_backfill as BF  # noqa: E402
from tools import run_is_series as IS  # noqa: E402


# ── return_levels on / off: the trades never move ─────────────────────────────────────────────────────────────
def _bars(n=6000, seed=7):
    rng = np.random.default_rng(seed)
    c = 15000 + np.cumsum(rng.normal(0.05, 4.0, n))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.5, n)
    h = np.maximum(o, c) + np.abs(rng.normal(0, 2.0, n))
    l = np.minimum(o, c) - np.abs(rng.normal(0, 2.0, n))
    v = rng.integers(50, 500, n).astype(float)
    return o, h, l, c, v


def _load(name):
    from augur_engine.strategies import load_strategy
    return load_strategy(name)


@pytest.mark.parametrize("name,params", [
    ("ENGUQ_1M_ETH_1_0.py", dict(tl_len=50, vol_mult=0.5, ema_len=100, atr_len=14, buf_atr=0.1, min_brk=0.3,
                                 act_R=1.0, trail_frac=1.5, breakeven_R=1.0)),
    ("ENGUQ_1M_ETH_COOLDOWN_1_0.py", dict(tl_len=50, vol_mult=0.5, ema_len=100, atr_len=14, buf_atr=0.1,
                                          min_brk=0.3, act_R=1.0, trail_frac=1.5, cooldown_bars=5)),
])
def test_levels_on_off_trades_identical_enguq(name, params):
    mod = _load(name)
    if not R._wants_levels(mod):
        pytest.skip("%s has no return_levels in this checkout" % name)
    o, h, l, c, v = _bars()
    off = mod.run_backtest(o, h, l, c, volumes=v, return_trades=True, **params)
    on = mod.run_backtest(o, h, l, c, volumes=v, return_trades=True, return_levels=True, **params)
    assert off and on and off["num_trades"] > 5
    assert [tuple(t) for t in off["trades"]] == [tuple(t) for t in on["trades"]]
    assert off["total_pnl"] == on["total_pnl"]
    rk = R.risk_from_levels(on.get("levels"), len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk and all(x is not None and x > 0 for x in rk)


def test_levels_on_off_trades_identical_noise():
    import pandas as pd
    mod = _load("NOISE_1_0.py")
    if not R._wants_levels(mod):
        pytest.skip("NOISE_1_0 has no return_levels in this checkout")
    idx = pd.date_range("2024-01-02 09:30", periods=78 * 60, freq="5min", tz="US/Eastern")
    idx = idx[(idx.hour * 60 + idx.minute >= 570) & (idx.hour * 60 + idx.minute < 960)][:78 * 40]
    o, h, l, c, v = _bars(len(idx), seed=11)
    did = pd.factorize(idx.date)[0]
    kw = dict(volumes=v, day_id=did, lookback=5, stop_mode="bandwidth", stop_k=1.0)
    off = mod.run_backtest(o, h, l, c, return_trades=True, **kw)
    on = mod.run_backtest(o, h, l, c, return_trades=True, return_levels=True, **kw)
    assert off and on and off["num_trades"] > 3
    assert [tuple(t) for t in off["trades"]] == [tuple(t) for t in on["trades"]]


# ── parity + stop take-over ───────────────────────────────────────────────────────────────────────────────────
def _cols(n, r=None):
    return {"e": [1000 + 60 * i for i in range(n)], "x": [1030 + 60 * i for i in range(n)], "s": [1] * n,
            "p": [1.5 if i % 2 else -1.0 for i in range(n)], "z": [1] * n, "r": list(r or [None] * n),
            "f": [1 + i // 5 for i in range(n)], "d": ["2024-01-02"] * n}


def test_overlay_parity_identical_and_each_difference():
    a = _cols(10)
    assert R.overlay_parity(a, _cols(10, [5.0] * 10)) is None          # stops differ - trades do not
    assert "9 trades on the overlay vs 10" in R.overlay_parity(a, {k: v[:9] for k, v in _cols(10).items()})
    for k, val in (("e", 1), ("x", 7), ("s", -1), ("f", 9)):
        b = _cols(10)
        b[k][3] = val
        assert "1 of 10 trades differ (first #3" in R.overlay_parity(a, b)
    b = _cols(10)
    b["p"][4] += 0.01
    assert "1 of 10" in R.overlay_parity(a, b)


def test_apply_overlay_stops_takes_r_only_on_identical_trades():
    pl = {"run": 335, "engine_root": "C:/x/replay_wt/ad0c21d3", "trades": _cols(10), "risk_n": 0,
          "risk_source": "median"}
    ovl = {"trades": _cols(10, [8.0] * 9 + [None]), "params_filled": {"cooldown_bars": 0}}
    info = R.apply_overlay_stops(pl, ovl, ["ENGUQ_1M_ETH_R2_1_0.py"], "C:/x/replay_wt/ad0c21d3_lv")
    assert pl["risk_source"] == "stop" and pl["risk_n"] == 9 and pl["trades"]["r"][:2] == [8.0, 8.0]
    assert info["via"] == "pinned_overlay" and info["matched"] == 10 and info["median_fallback"] == 1
    assert info["params_filled"] == {"cooldown_bars": 0} and "ad0c21d3" in info["source"]
    pl2 = {"run": 1, "trades": _cols(10), "risk_n": 0, "risk_source": "median"}
    bad = _cols(10, [8.0] * 10)
    bad["p"][0] = 99.0
    with pytest.raises(R.Refused, match="trades changed"):
        R.apply_overlay_stops(pl2, {"trades": bad})
    assert pl2["risk_source"] == "median" and all(v is None for v in pl2["trades"]["r"])


def test_apply_overlay_stops_takes_sizes_only_when_the_pin_has_none():
    pl = {"run": 1, "trades": _cols(4), "risk_n": 0}
    o = _cols(4, [3.0] * 4)
    o["z"] = [1, 1.5, 1, 1.5]
    info = R.apply_overlay_stops(pl, {"trades": o})
    assert pl["trades"]["z"] == [1, 1.5, 1, 1.5] and info["sizes_from_overlay"] == 2


def test_fill_missing_stops_overlay_first_then_current_file(monkeypatch):
    calls = []
    pl = {"run": 7, "engine_root": "C:/x/pin", "trades": _cols(4), "risk_n": 0}

    def ovl_ok(doc, payload, log=None):
        calls.append("overlay")
        return {"via": "pinned_overlay"}
    monkeypatch.setattr(R, "levels_from_overlay", ovl_ok)
    monkeypatch.setattr(R, "current_file_stops", lambda *a, **k: calls.append("current") or ([], "X.py"))
    assert R.fill_missing_stops({}, pl, log=lambda *a: None) == {"via": "pinned_overlay"} and calls == ["overlay"]

    def ovl_no(doc, payload, log=None):
        calls.append("overlay")
        raise R.Refused("levels overlay: trades changed")

    def cur_no(doc, payload, log=None):
        calls.append("current")
        raise R.Refused("current-file stop pass: tape x: 5085953 bars, doc expects 5086313")
    calls.clear()
    monkeypatch.setattr(R, "levels_from_overlay", ovl_no)
    monkeypatch.setattr(R, "current_file_stops", cur_no)
    with pytest.raises(R.Refused) as ei:
        R.fill_missing_stops({}, pl, log=lambda *a: None)
    assert calls == ["overlay", "current"] and "trades changed" in str(ei.value) and "5085953" in str(ei.value)
    # a payload with no pinned checkout (today's code) skips the overlay
    calls.clear()
    pl3 = {"run": 7, "trades": _cols(4), "risk_n": 0}
    with pytest.raises(R.Refused):
        R.fill_missing_stops({}, pl3, log=lambda *a: None)
    assert calls == ["current"]


def test_strategy_family_files_follows_a_wrapper_to_its_parent(tmp_path):
    (tmp_path / "BASE.py").write_text("def run_backtest(*a, return_levels=False, **k): pass\n")
    (tmp_path / "MID.py").write_text('_SRC = "BASE.py"\n')
    (tmp_path / "W.py").write_text('"""see OTHER.py for history"""\n_SRC = _os.path.join(d, "MID.py")\n'
                                   '_AUGUR_PARENT = "MID.py"\nX = "MISSING.py"\n')
    (tmp_path / "OTHER.py").write_text("")
    assert R.strategy_family_files("W.py", str(tmp_path)) == ["W.py", "MID.py", "BASE.py"]
    assert R.strategy_family_files("NOPE.py", str(tmp_path)) == []


def _git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_ensure_overlay_root_is_the_pin_plus_todays_files(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "augur_engine").mkdir(parents=True)
    (repo / "augur_strategies").mkdir()
    (repo / "augur_engine" / "__init__.py").write_text("")
    (repo / "augur_strategies" / "S.py").write_text("OLD = 1\n")
    _git("init", "-q", cwd=repo)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".", cwd=repo)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "pin", cwd=repo)
    sha = _git("rev-parse", "HEAD", cwd=repo)
    wt = tmp_path / "wt"
    monkeypatch.setattr(R, "REPLAY_WT", str(wt))
    pin = R.ensure_pinned_root(sha, git_dir=str(repo), log=lambda *a: None)
    today = tmp_path / "today"
    today.mkdir()
    (today / "S.py").write_text('NEW = 1\n_SRC = "P.py"\n')
    (today / "P.py").write_text("PARENT = 1\n")
    root, files = R.ensure_overlay_root(pin, "S.py", strat_dir=str(today), git_dir=str(repo), log=lambda *a: None)
    assert os.path.basename(root) == sha[:8] + "_lv" and files == ["S.py", "P.py"]
    assert open(os.path.join(root, "augur_strategies", "S.py")).read() == 'NEW = 1\n_SRC = "P.py"\n'
    assert open(os.path.join(pin, "augur_strategies", "S.py")).read() == "OLD = 1\n"     # the pin is untouched
    (today / "S.py").write_text("NEWER = 1\n")                                            # refreshed on reuse
    R.ensure_overlay_root(pin, "S.py", strat_dir=str(today), git_dir=str(repo), log=lambda *a: None)
    assert open(os.path.join(root, "augur_strategies", "S.py")).read() == "NEWER = 1\n"


def test_replay_wt_and_tape_dirs_come_from_env():
    code = ("import os,sys; sys.path.insert(0, %r); os.environ['EDGELOG_REPLAY_WT']='D:/x/wt'; "
            "os.environ['EDGELOG_TAPE_DIRS']='D:/t1' + os.pathsep + 'D:/t2'; "
            "from tools import run_trades_series as R; print(R.REPLAY_WT, R.TAPE_DIRS[:2])" % ROOT)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout
    assert "D:/x/wt" in out and "('D:/t1', 'D:/t2')" in out


# ── #443: a pinned module that never knew db_adj_eth ──────────────────────────────────────────────────────────
def test_source_session_is_todays_map_and_teaches_only_gaps():
    from tools import backfill_wf_oos as B
    assert R.SOURCE_SESSION == B.SESSION
    old = types.SimpleNamespace(SESSION={"db_noadj_rth": "rth", "db_noadj_eth": "eth", "yahoo_adj": "weird"})
    R.teach_sources(old)
    assert old.SESSION["db_adj_eth"] == "eth" and old.SESSION["yahoo_adj"] == "weird"
    R.teach_sources(types.SimpleNamespace())                     # a module without the map: nothing to do


# ── NOISE #362 / #344: the run's own params turned the stop off ───────────────────────────────────────────────
def _sz_payload(r, f, rs="stop", matched=None):
    n = len(r)
    pl = {"run": 362, "risk_source": rs, "risk_n": sum(1 for v in r if v),
          "trades": {"p": [1.0] * n, "r": list(r), "f": list(f)}}
    if matched is not None:
        pl["risk_match"] = {"matched": matched}
    return pl


def test_stop_check_says_the_runs_settings_set_no_stop_with_the_folds():
    r = [None] * 10 + [5.0] * 20 + [None] * 10
    f = [1] * 10 + [2] * 10 + [3] * 10 + [4] * 10
    why = S.stop_check(_sz_payload(r, f))
    assert "stops on only 20 of 40" in why and S.SET_NONE_TAG in why and "folds 1, 4 have none" in why
    doc = S.refused_doc(362, "run #362 wf: %s - %s" % (S.NO_STOP_TAG, why), {"with": 20, "n": 40}, "NOISE_1_0.py")
    assert doc["why"] == S.NOT_ELIGIBLE                         # the page prints 'No stop - not eligible.'
    # stops from the current file: only the MATCHED trades say 'none'; unmatched ones stay 'not recorded'
    why2 = S.stop_check(_sz_payload(r, f, "stop_from_current_file", matched=39))
    assert S.SET_NONE_TAG in why2
    why3 = S.stop_check(_sz_payload(r, f, "stop_from_current_file", matched=25))
    assert S.SET_NONE_TAG not in why3 and "stops on only 20 of 40 trades: 20 missing" in why3
    assert S.refused_doc(1, "x: %s - %s" % (S.NO_STOP_TAG, why3), None, "NOISE_1_0.py")["why"] == S.NOT_RECORDED


# ── LB: name the sessions the dated backups lack ──────────────────────────────────────────────────────────────
def test_gap_diagnosis_names_the_sessions_and_todays_extra_trade():
    gap = {"b1": ["2026-06-19", "2026-07-03"], "b2": ["2026-06-19", "2026-07-03"]}
    d = IS.gap_diagnosis(gap, (252, ["2026-06-18", "2026-06-19"]), 251, {"filename": "NOADJ_NQ_15m_RTH.csv"}, False)
    assert "2026-06-19, 2026-07-03" in d and "none of the 2 dated backup" in d
    assert "252 LB trades vs the run's 251 (1 enter on those sessions)" in d and "--allow-gap-tape" in d
    assert IS.gap_diagnosis({}, None, 1, {}, False) == ""
    d2 = IS.gap_diagnosis(gap, (149, ["2025-07-01"] * 149), 128, {"filename": "NOADJ_NQ_1m_ETH.csv"}, False)
    assert "(0 enter on those sessions)" in d2 and "gap does not explain" in d2 and "--allow-gap-tape" not in d2
    assert "no gappy backup reproduces" in IS.gap_diagnosis(gap, None, 251, {"filename": "x"}, True)


# ── tools/sizing_backfill.py ──────────────────────────────────────────────────────────────────────────────────
def test_load_runs_ids_and_pack_json(tmp_path):
    assert [r["run"] for r in BF.load_runs("335, 443")] == ["335", "443"]
    p = tmp_path / "runs.json"
    p.write_text(json.dumps({"runs": [{"run": "335", "fam": "ENGU-Q", "cls": "build", "strategy": "X.py"},
                                      {"run": 492, "cls": "SWEEP"}]}))
    rs = BF.load_runs(str(p))
    assert rs[0] == {"run": "335", "cls": "BUILD", "fam": "ENGU-Q", "strategy": "X.py"} and rs[1]["cls"] == "SWEEP"
    p.write_text("[362, 344]")
    assert [r["run"] for r in BF.load_runs(str(p))] == ["362", "344"]


def test_decide_store_replaces_only_refused_by_sized():
    sized, refused = {"state": "sized"}, {"state": "refused"}
    assert BF.decide_store(None, sized, False) == "add"
    assert BF.decide_store(refused, sized, False) == "keep"          # default: add only
    assert BF.decide_store(refused, sized, True) == "replace"
    assert BF.decide_store(refused, refused, True) == "keep"
    assert BF.decide_store({"v": 1, "stretches": {}}, sized, True) == "keep"   # a sized doc is never replaced
    # ... unless the new one was made from the lists SAVED for the run now and the old one was not (12-24)
    a, b = {"state": "built", "of": {"wf": "aaa"}}, {"state": "built", "of": {"wf": "bbb"}}
    asked = []

    def saved(**ids):
        return lambda: asked.append(1) or ids
    assert BF.decide_store(a, b, False, saved(wf="bbb")) == "replace"
    assert BF.decide_store(a, dict(a), False, saved(wf="aaa")) == "keep" and len(asked) == 1       # same list: not even asked
    assert BF.decide_store(a, b, False, saved(wf="aaa")) == "keep"             # b comes from an OLDER copy of the list
    assert BF.decide_store(a, b, False, saved(wf=None)) == "keep" == BF.decide_store(a, b, False)   # not known
    assert BF.decide_store({"state": "built"}, b, False, saved(wf="bbb")) == "replace"              # an old doc names no list
    both = {"state": "built", "of": {"wf": "aaa", "lb": "ccc"}, "st": {"wf": {}, "lb": {}}}
    assert BF.decide_store(both, dict(b, st={"wf": {}}), False, saved(wf="bbb", lb="ccc")) == "keep"   # narrower
    assert BF.decide_store(both, {"state": "built", "of": {"wf": "bbb", "lb": "ccc"}, "st": {"wf": {}, "lb": {}}}, False,
                           saved(wf="bbb", lb="ddd")) == "keep"                # one of its two lists is not the saved one
    # a doc from another copy of a saved list replaces nothing, whatever the reason (12-24 review)
    wf_only = {"state": "built", "of": {"wf": "t1-s1"}, "st": {"wf": {}}}
    wide = {"state": "built", "of": {"wf": "t2-s1", "lb": "t3-s3"}, "st": {"wf": {}, "lb": {}, "both": {}}}
    assert BF.decide_store(wf_only, wide, False, saved(wf="t1-s1", lb=None)) == "keep"
    assert BF.decide_store(wf_only, dict(wide, of={"wf": "t1-s1", "lb": "t3-s3"}), False, saved(wf="t1-s1", lb=None)) == "replace"
    assert BF.decide_store(wf_only, wide, False, saved(wf="t2-", lb="t3-")) == "replace"      # the saved lists miss stops: same trades
    assert BF.decide_store(wf_only, wide, False, saved(wf="t1-", lb="t3-")) == "keep"
    one = {"state": "built", "of": {"wf": "t2-s1"}, "st": {"wf": {}}}
    assert [BF.decide_store(refused, one, True, saved(wf=w)) for w in ("t2-", "t2-s1", "t2-s9", "t1-", None)] == [
        "replace", "replace", "keep", "keep", "replace"]


def test_list_name():
    from augur_engine.risk_sizing import trades_id
    tr = {"e": [1, 2], "x": [2, 3], "p": [1.0, -1.0], "z": [1, 1], "r": [5.0, 6.0]}
    assert BF.list_name({"trades": tr}) == trades_id(tr) == BF.list_name({"trades": tr, "trades_id": "old"})
    for r in ([5.0, None], [5.0, 0], [5.0], []):
        assert BF.list_name({"trades": dict(tr, r=r)}) == trades_id(tr).split("-")[0] + "-"
    assert BF.list_name({"trades_id": "ab-cd", "t_chunks": 2, "n_trades": 9, "risk_n": 9}) == "ab-cd"      # saved in parts
    assert BF.list_name({"trades_id": "ab-cd", "t_chunks": 2, "n_trades": 9, "risk_n": 8}) == "ab-"
    assert [BF.list_name(d) for d in (None, {}, {"trades": {"p": []}}, {"t_chunks": 2})] == [None] * 4


def _pl(p, r):
    """A tiny walk-forward list as the tools save it."""
    n = len(p)
    d = ["2024-01-%02d" % (2 + i) for i in range(n)]
    return {"v": 1, "strategy": "NOISE_1_1.py", "instrument": "NQ", "mult": 20.0, "cost_pts": 0.5, "n_trades": n,
            "risk_n": sum(1 for v in r if v), "risk_source": "stop", "daily": {"d": d, "p": [0.0] * n, "n": [1] * n},
            "trades": {"e": [1704200000 + 86400 * i for i in range(n)], "x": [1704200600 + 86400 * i for i in range(n)],
                       "s": [1] * n, "p": p, "z": [1] * n, "r": r, "f": [1] * n, "d": d}}


def test_backfill_checks_the_saved_list_not_its_own_output(tmp_path, monkeypatch):
    """main() makes OUT/series the series folder of everything it starts. The saved list must still come from the folder that
    was set before (12-24 review: a right table was replaced by one made from an older copy of the list)."""
    from tools import fs_mirror as M
    from tools import sizing_sweep as S
    a, b = _pl([5.0, -3.0, 4.0, 6.0], [2.0, 2.0, 2.0, 2.0]), _pl([5.0, -3.0, 4.0, 1.0], [2.0, 2.0, 2.0, 2.0])
    saved, out = tmp_path / "saved", tmp_path / "o"
    for d in (saved, out / "series"):
        d.mkdir(parents=True)
    (saved / "7_wf.json").write_text(json.dumps(a), encoding="utf-8")
    first = S.compact(S.run_id(7, "all", sims=0, folder=str(saved), write=False))
    docs = {"runs/7/series/sizing": first}
    monkeypatch.setenv("EDGELOG_RUN_SERIES_DIR", str(saved))
    monkeypatch.setattr(BF, "preflight", lambda a: [])
    monkeypatch.setattr(M, "connect", lambda *a: types.SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(M, "get", lambda con, path: docs.get(path))
    monkeypatch.setattr(M, "put", lambda con, path, doc, who, merge=True: docs.__setitem__(path, doc))

    def go(pl, n):
        os.environ["EDGELOG_RUN_SERIES_DIR"] = str(saved)
        (out / "series" / "7_wf.json").write_text(json.dumps(pl), encoding="utf-8")
        if (out / "results.jsonl").exists():
            (out / "results.jsonl").unlink()
        assert BF.main(["--runs", "7", "--out", str(out), "--sweep-only"]) == 0
        return json.loads((out / "results.jsonl").read_text().splitlines()[-1])["sizing"]["store"]
    assert go(b, 1) == "exists - left alone" and docs["runs/7/series/sizing"] is first
    (saved / "7_wf.json").write_text(json.dumps(b), encoding="utf-8")                       # now the list saved is the new one
    assert go(b, 2).startswith("REPLACED") and docs["runs/7/series/sizing"]["of"] != first["of"]


def test_store_firestore_reads_the_saved_lists():
    """The Firestore side: sizing is there, so the names of the saved walk-forward and lockbox lists decide."""
    reads, a, b = [], _pl([5.0, -3.0], [2.0, 2.0]), _pl([5.0, -1.0], [2.0, 2.0])
    na, nb = BF.list_name(a), BF.list_name(b)
    docs = {"wf": a, "sizing": {"state": "built", "of": {"wf": "old-old"}, "st": {"wf": {}}}}

    class _Doc:
        def __init__(self, k):
            self.k = k

        def collection(self, k):
            return self

        def document(self, k):
            return _Doc(k)

        def create(self, doc):
            if self.k in docs:
                raise RuntimeError("409 Document already exists")
            docs[self.k] = doc

        def get(self):
            reads.append(self.k)
            return types.SimpleNamespace(exists=self.k in docs, to_dict=lambda: docs[self.k])

        def set(self, doc):
            docs[self.k] = doc
    st = BF.Store(None, False)
    st.kind, st.db = "firestore", _Doc("")
    doc = {"state": "built", "of": {"wf": nb}, "st": {"wf": {}}}
    assert st.put(7, doc) == "exists - left alone" and reads == ["sizing", "wf", "lb"]
    assert st.put(7, dict(doc, of={"wf": na})).startswith("REPLACED") and docs["sizing"]["of"] == {"wf": na}
    docs.pop("sizing")
    assert st.put(7, doc).startswith("ADDED") and len(reads) == 6


def test_store_reads_the_saved_lists_names_on_the_pc(tmp_path, monkeypatch):
    """The names come from the PC store (lockbox list) and the walk-forward file; a doc made from them replaces an older
    one, a doc made from another copy does not."""
    from tools import fs_mirror as M
    docs = {"runs/7/series/lb": {"trades_id": "ccc"}, "runs/7/series/sizing": {"state": "built", "of": {"wf": "old", "lb": "ccc"}}}
    monkeypatch.setattr(M, "connect", lambda *a: types.SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(M, "get", lambda con, path: docs.get(path))
    monkeypatch.setattr(M, "put", lambda con, path, doc, who, merge=True: docs.__setitem__(path, doc))
    st = BF.Store("pc", False, str(tmp_path))
    new = {"state": "built", "of": {"wf": "bbb", "lb": "ccc"}}
    assert st.saved_ids(7) == {"wf": None, "lb": "ccc"} and st.put(7, new) == "exists - left alone"
    (tmp_path / "7_wf.json").write_text(json.dumps({"trades_id": "bbb"}), encoding="utf-8")
    assert st.put(7, dict(new, of={"wf": "zzz", "lb": "ccc"})) == "exists - left alone"
    assert st.put(7, new).startswith("REPLACED") and docs["runs/7/series/sizing"] == new


def test_wf_needs_stops(tmp_path):
    p = tmp_path / "335_wf.json"
    p.write_text(json.dumps({"engine_root": "D:/wt/ad0c21d3", "risk_n": 0, "trades": {"r": [None, None]}}))
    assert BF.wf_needs_stops(str(p))
    p.write_text(json.dumps({"engine_root": "D:/wt/ad0c21d3", "risk_n": 2, "trades": {"r": [1.0, 2.0]}}))
    assert not BF.wf_needs_stops(str(p))
    p.write_text(json.dumps({"engine_root": None, "risk_n": 0, "trades": {"r": [None]}}))
    assert not BF.wf_needs_stops(str(p))
    assert not BF.wf_needs_stops(str(tmp_path / "nope.json"))


def test_sweep_only_replays_nothing(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(BF, "preflight", lambda a: [])
    monkeypatch.setattr(BF, "step", lambda *a, **k: calls.append(a) or (0, "", 0))
    monkeypatch.setattr(BF, "sweep", lambda S_, rid, ser: (None, "no series", "x"))
    rc = BF.main(["--runs", "1,2", "--out", str(tmp_path / "o"), "--sweep-only", "--no-store"])
    assert rc == 0 and calls == []
    lines = [json.loads(x) for x in open(tmp_path / "o" / "results.jsonl")]
    assert [x["wf"]["state"] for x in lines] == ["none (sweep only)"] * 2
