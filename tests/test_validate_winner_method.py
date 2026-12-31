"""An Auto-Validate reads the prices a plain play of its winner reads (board 414, run #269: 1,918 trades in the test, 1,920 in
the trade list). The method question is asked with empty settings before the search; when the winner's own settings give
another answer the validate is done again with that one."""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]

from test_run_excursions_contract_switch import LEVEL, MASTER, O, _load, tape  # noqa: E402,F401
from augur_engine import rolls as R  # noqa: E402
from augur_engine.engine import run_backtest  # noqa: E402

MARKET = dict(instrument="NQ", timeframe="60m", session="eth", source="db_noadj_eth")
JOB = dict(MARKET, cost_pts=0.0, min_trades=1, n_trials=2, wf_folds=3, seed=1, lockbox_months=9, warm_days=20,
           compute_pills=False, auto_expand=False, workers=1)
WINDOW = {"windows": {"optimize": ["2024-08-01", "2025-12-26"]}}


def _file(tmp_path, default):
    """Empty settings give `flat` = default (a price level: raw prices); the search only knows flat = 0 (no level)."""
    p = tmp_path / "LEVELFILE_1_0.py"
    s = LEVEL.replace("flat=0.0, knob", "flat=%r, knob" % default)
    assert s != LEVEL or default == 0.0
    s = s.replace("a + 40", "a + 2").replace("int(a) + 40", "int(a) + 2")      # short trades: none is held over a switch
    a = 'DEFAULT_PARAMS = {'
    assert s.count(a) == 1
    p.write_text(s.replace(a, a + '"flat": {"type": "float", "min": 0.0, "max": 0.0, "step": 1.0, "default": 0.0}, '),
                 encoding="utf-8")
    return str(p)


@pytest.fixture
def counted(monkeypatch):
    """The settings every single validate inside a call was asked with."""
    import augur_engine.validate as V
    seen = []
    plain = V.run_validate.__wrapped__

    def one(*a, **k):
        seen.append(R.asked_settings())
        return plain(*a, **k)
    R._CLASS_CACHE.clear()
    return V._one_method_per_run(one), seen


def _full(r):
    g = r["validate"]["gate_bakeoff"]["ungated_full"]
    return g["num_trades"], g["total_pnl"]


def test_the_test_and_the_plain_play_count_the_same_trades(tape, tmp_path, counted):  # noqa: F811
    run, seen = counted
    p = _file(tmp_path, float(np.median(O)))
    r = run(p, **JOB)
    own = r["best_params"]
    assert own["flat"] == 0.0 and seen == [{}, own] and r["method_params"] == own and r["validate"]["price_method"] == dict(
        rounds=2, note=None, asked=own, want=["difference"] * 2, have=["difference"] * 2, first=["raw"] * 2)
    plain = run_backtest(p, arrays=_load(), params=own, return_trades=True)
    assert plain["_meta"]["roll_stamp"]["signal_method"] == "difference"
    n, net = _full(r)
    assert n == plain["num_trades"] > 200 and net == pytest.approx(plain["total_pnl"], abs=0.06)
    with R.one_method():                                       # what the test read before the repair: the jump is in
        old = run_backtest(p, arrays=_load(), params=own, return_trades=True)
    assert old["_meta"]["roll_stamp"]["signal_method"] != "difference"


def test_a_run_whose_answers_agree_is_played_once_and_says_nothing(tape, tmp_path, counted):  # noqa: F811
    run, seen = counted
    r = run(_file(tmp_path, 0.0), **JOB)
    assert seen == [{}] and "method_params" not in r and "price_method" not in r["validate"]


@pytest.mark.parametrize("name", ["NQDIP_1_2.py"])
def test_a_file_that_takes_the_jump_out_itself_is_left_alone(tape, name):  # noqa: F811
    from augur_engine.strategies import load_strategy
    from augur_engine.validate import _one_method_per_run
    calls = []
    fake = _one_method_per_run(lambda s, **k: (calls.append(R.asked_settings()), {"best_params": {"stop_pts": 5.0}, "validate": WINDOW})[1])
    out = fake(name, **MARKET)
    assert calls == [{}] and "method_params" not in out
    mod = load_strategy(name)
    with R.one_method({"stop_pts": 5.0}):
        plan = R.plan_for(mod, _load(), mod.__file__, {})
    assert plan["kind"] == "roll-aware strategy" and not plan["adjust"]


def _fake(best, refuse_from=99):
    """A validate that only picks a winner; best(asked settings) -> the winner's settings."""
    from augur_engine.validate import _one_method_per_run
    seen = []

    def one(strategy, **k):
        seen.append(R.asked_settings())
        if len(seen) >= refuse_from:
            raise R.RollGuardError("a searched setting held a trade over a contract switch")
        return {"best_params": best(seen[-1]), "validate": dict(WINDOW), "round": len(seen)}
    return _one_method_per_run(one), seen


def test_a_run_that_never_settles_says_so(tape, tmp_path, monkeypatch):  # noqa: F811
    import augur_engine.validate as V
    ask = {0.0: ["ratio"] * 2, 1.0: ["difference"] * 2}
    monkeypatch.setattr(V, "_price_methods", lambda s, p, kw, to: ask[p["k"]] if p else ["raw"] * 2)
    run, seen = _fake(lambda asked: {"k": 1.0 - asked.get("k", 0.0)})      # every round picks the other one
    out = run("x.py", **MARKET)
    assert len(seen) == V._METHOD_ROUNDS and out["validate"]["price_method"]["note"] == "not settled"
    assert out["validate"]["price_method"]["rounds"] == V._METHOD_ROUNDS and out["method_params"] == seen[-1]


def test_a_refused_second_round_keeps_the_finished_one(tape, tmp_path):  # noqa: F811
    p = _file(tmp_path, float(np.median(O)))
    run, seen = _fake(lambda asked: {"flat": 0.0}, refuse_from=2)
    out = run(p, **MARKET)
    pm = out["validate"]["price_method"]
    assert seen == [{}, {"flat": 0.0}] and out["round"] == 1 and "method_params" not in out
    assert pm["note"] == "second round refused" and pm["rounds"] == 1 and "contract switch" in pm["error"]
    assert pm["have"] == ["raw", "raw"] and pm["want"] == ["difference", "difference"]


def test_a_winner_that_reads_raw_does_not_put_the_jump_back(tape, tmp_path):  # noqa: F811
    run, seen = _fake(lambda asked: {"flat": float(np.median(O))})
    out = run(_file(tmp_path, 0.0), **MARKET)
    assert seen == [{}] and out["validate"]["price_method"]["note"] == "winner reads raw" and "method_params" not in out


def test_two_windows_with_two_methods_are_named(monkeypatch):
    import augur_engine.validate as V
    monkeypatch.setattr(V, "_price_methods", lambda *a: ["difference", "raw"])
    run, seen = _fake(lambda asked: {"k": 1.0})
    assert run("x.py", **MARKET)["validate"]["price_method"]["note"] == "two windows, two methods" and seen == [{}]


def test_a_winner_the_guard_refuses_is_named(tape, tmp_path):  # noqa: F811
    p = _file(tmp_path, 0.0)
    s = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write('ROLL_SIGNAL = "difference"\n' + s)
    run, seen = _fake(lambda asked: {"flat": float(np.median(O))})
    out = run(p, **MARKET)
    assert seen == [{}] and out["validate"]["price_method"]["note"] == "winner refused"


def test_the_luck_line_is_measured_the_way_the_run_was():
    """The runner measures it after the validate, so it must be inside the same question as curve, stamp and trade list."""
    import re
    src = open(os.path.join(ROOT, "api", "runner.py"), encoding="utf-8").read()
    assert re.search(r'_method_as_the_run\(job, result\.get\("method_params"\)\):\s+_ls = luck_seat\.for_run', src)


def test_folds_in_worker_processes_get_the_same_method(tape, tmp_path, monkeypatch):  # noqa: F811
    from augur_engine import wf_pool as W
    p, own = _file(tmp_path, float(np.median(O))), {"flat": 0.0, "knob": 1.0}
    got = []
    for asked in (None, own):
        monkeypatch.setattr(W, "_W", {})
        W.init_worker(p, MASTER, None, None, None, 0.0, "eth", 20, asked)
        got.append(W._W["ev"].roll_stamp["signal_method"])
    assert got == [None, "difference"] and R.asked_settings() == {}


def test_the_parent_hands_its_settings_to_the_pool(monkeypatch):
    """The pool starts on its own thread, where the parent's one_method is not seen."""
    import augur_engine.auto as A
    seen = []

    def boot(*a, **k):
        seen.append(R.asked_settings())
        raise RuntimeError("enough")
    monkeypatch.setattr(A, "_boot_wf_pool", boot)
    with R.one_method({"flat": 3.0}), pytest.raises(Exception):
        A._run_folds_parallel("x.py", None, None, None, None, 0.0, "eth", {}, {}, [], 1, 1, 1, [(0, 0, 1, 1, 2)], 2, None, 1)
    assert seen == [{"flat": 3.0}]


def test_no_store_mixes_the_two_price_methods(tape, tmp_path, monkeypatch):  # noqa: F811
    from augur_engine import resume_ckpt as C, trial_cache as TC
    from augur_engine.strategies import load_strategy
    import augur_engine.data as D
    p = _file(tmp_path, 0.0)
    ctx = lambda: TC.build_ctx(load_strategy(p), dict(_load(), fingerprint="f"), master=MASTER)["roll_guard"]
    plain = ctx()
    with R.one_method():
        assert ctx() == plain                                  # stored results stay valid
    with R.one_method({"flat": 3.0}):
        assert ctx() != plain
    monkeypatch.setenv("AUGUR_RESUME", "1")
    monkeypatch.setattr(D, "UPLOADS", str(tmp_path))
    monkeypatch.setattr(C, "_window_fp", lambda *a: "f")
    (tmp_path / MASTER["filename"]).write_text("x")
    key = lambda: C.call_key(p, dict(MARKET, master=MASTER))
    plain = key()
    with R.one_method():
        assert plain and key() == plain
    with R.one_method({"flat": 3.0}):
        assert key() and key() != plain
