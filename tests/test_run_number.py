"""tools/run_number.py: rule A keeps the original number, rule B lets the newest win, everything else is refused."""
import importlib.util
import os

import pytest

spec = importlib.util.spec_from_file_location("run_number", os.path.join(os.path.dirname(__file__), "..", "tools", "run_number.py"))
rn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rn)


def run(av=1, net=100, **kw):
    d = dict(strategy="A.py", instrument="NQ", timeframe="5m", date_from="2016", date_to="2026", best_params={"x": 1},
             best_trades=50, best_pnl_usd=net, scope="Auto-Validate 2" if av == 2 else "Auto-Validate",
             validate={"verdict": "PASS", "windows": {"lockbox_months": 12}})
    d.update(kw)
    return d


def plan(runs, legs=()):
    return rn.Plan(lambda n: runs.get(n), legs)


def test_missing_av2_takes_the_original_number_and_both_stay():
    p = plan({1: run(), 9: run(av=2, net=7, date_to="2027")})
    p.fill(9, 1)
    assert p.changes() == {9: {"label_id": 1}}


def test_exact_repeat_is_hidden_behind_the_original():
    p = plan({1: run(archived=True, superseded_by=9), 9: run(label_id=1)})
    p.fill(9, 1)
    assert p.changes() == {1: {"superseded_by": None, "archived": False}, 9: {"archived": True, "superseded_by": 1}}


def test_new_search_wins_and_a_chain_points_at_the_newest():
    p = plan({1: run(archived=True, superseded_by=5), 5: run(net=5, label_id=1), 9: run(net=9)})
    p.replace(9, 1, 5)
    assert p.changes() == {1: {"superseded_by": 9}, 5: {"archived": True, "superseded_by": 9, "label_id": None}}


@pytest.mark.parametrize("op,new,old,extra", [
    ("fill", 9, 1, {"net": 9}),                       # another result is not missing data
    ("fill", 9, 1, {"strategy": "B.py"}),
    ("replace", 9, 1, {}),                            # an exact repeat never takes the number
    ("replace", 9, 1, {"strategy": "B.py", "net": 9}),
    ("replace", 9, 1, {"av": 2, "net": 9}),
    ("replace", 9, 1, {"instrument": "ES", "net": 9}),
])
def test_wrong_kind_is_refused(op, new, old, extra):
    with pytest.raises(rn.Refused):
        getattr(plan({1: run(), 9: run(**extra)}), op)(new, old)


def test_a_run_in_use_is_not_hidden():
    with pytest.raises(rn.Refused):
        plan({1: run(starred=True), 9: run(net=9)}).replace(9, 1)
    with pytest.raises(rn.Refused):
        plan({1: run(), 9: run(net=9)}, legs=[1]).replace(9, 1)


def test_one_av2_per_number_and_a_repeat_of_an_av2_takes_its_shown_number():
    runs = {1: run(), 8: run(av=2, net=7), 9: run(av=2, net=8), 10: run(av=2, net=7)}
    p = plan(runs)
    p.fill(8, 1)
    with pytest.raises(rn.Refused):
        p.fill(9, 1)
    p.fill(10, 8)
    assert p.changes() == {8: {"label_id": 1}, 10: {"archived": True, "superseded_by": 8, "label_id": 1}}


def test_the_first_of_a_pair_gives_the_number_also_when_it_was_the_av2():
    p = plan({3: run(av=2), 4: run()})
    with pytest.raises(rn.Refused):
        p.fill(3, 4)
    p.fill(4, 3)
    assert p.changes() == {4: {"label_id": 3}}


def test_versions_of_one_strategy_replace_each_other_and_book_legs_are_known():
    p = plan({1: run(strategy="DISC_OPENLONGS_1_0.py"), 9: run(strategy="DISC_OPENLONGS_1_1.py", net=9)})
    p.replace(9, 1)
    assert p.changes()[1] == {"archived": True, "superseded_by": 9}
    assert {300, 335, 421, 528, 546, 572, 616} <= rn.leg_runs()


def test_a_day_more_of_data_with_the_same_trades_is_the_same_run():
    p = plan({1: run(date_to="2026-12-10"), 9: run(date_to="2026-12-11")})
    p.fill(9, 1)
    assert p.changes() == {9: {"archived": True, "superseded_by": 1, "label_id": 1}}


def test_the_same_trades_on_other_data_are_no_repeat():
    p = plan({1: run(source_name="ES 30m adj"), 9: run(source_name="ES 30m no-adj")})
    with pytest.raises(rn.Refused):
        p.fill(9, 1)


# --- the runner's automatic step: a finished AV2 takes its AV1's number (MANAGER 27 December) ---
def r(n, **kw):
    return dict(run(**kw), id=n, source_name=kw.get("source_name", "tape"))


def test_auto_av2_takes_the_number_of_its_only_av1():
    assert rn.auto_label(r(9, av=2, net=7), [r(1)]) == (1, None)


def test_auto_does_nothing_for_an_av1_or_without_an_av1():
    assert rn.auto_label(r(9), [r(1)]) == (None, None)
    assert rn.auto_label(r(9, av=2), [r(1, instrument="ES"), r(2, archived=True)]) == (None, None)


@pytest.mark.parametrize("runs,why", [
    ([r(1), r(2, net=5)], "2 AV1 runs fit"),
    ([r(1, source_name="other")], "other prices"),
    ([r(1), r(5, av=2, net=3, label_id=1)], "already has an AV2"),
    ([r(1, label_id=4)], "itself is shown under"),
])
def test_auto_leaves_an_uncertain_pair_alone_and_says_why(runs, why):
    n, w = rn.auto_label(r(9, av=2, net=7), runs)
    assert n is None and why in w


class _Snap:
    def __init__(self, d):
        self.id, self.d = str(d["id"]), d

    def to_dict(self):
        return dict(self.d)


class _Q:
    def __init__(self, runs):
        self.runs = runs

    def __getattr__(self, k):
        return lambda *a, **kw: self

    def stream(self):
        if self.runs is None:
            raise RuntimeError("no quota")
        return [_Snap(d) for d in self.runs]


@pytest.mark.parametrize("runs,label,posted", [([r(1)], 1, 0), ([r(1), r(2)], None, 1), (None, None, 0)])
def test_runner_step_writes_label_undo_and_line_and_never_fails(runs, label, posted, tmp_path, monkeypatch):
    import json
    from api import runner as R
    from tools import chat_inbox, run_number
    posts = []
    monkeypatch.setattr(run_number, "BACKUPS", str(tmp_path))
    monkeypatch.setattr(chat_inbox, "post", lambda *a, **k: posts.append(a))
    me = type("X", (), {"db": _Q(runs)})()
    doc = r(9, av=2, net=7)
    R_cls = next(c for c in vars(R).values() if isinstance(c, type) and hasattr(c, "_pair_av2"))
    R_cls._pair_av2(me, "u", 9, doc, log=lambda *_: None)
    assert doc.get("label_id") == label and len(posts) == posted
    files = list(tmp_path.iterdir())
    assert len(files) == (1 if label else 0)
    if label:
        assert json.loads(files[0].read_text()) == {"9": {"label_id": [None, 1]}}
