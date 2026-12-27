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
