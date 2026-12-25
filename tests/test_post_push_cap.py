"""OWNER HARD RULE 11-25: no check over 5 min - shards, a 5-min kill, no stacking per lane."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import post_push_tests as P  # noqa: E402


def test_shards_stay_under_target_and_cover_every_file():
    secs = {'a': 150, 'b': 120, 'c': 90, 'd': 30, 'e': 30}
    files = list(secs) + ['new']                       # 'new' untimed -> median
    sh = P.make_shards(files, secs, target=200)
    assert sorted(f for s in sh for f in s) == sorted(files)
    for s in sh:
        assert sum(secs.get(f, P.UNTIMED_S) for f in s) <= 200 or len(s) == 1


def test_one_huge_file_gets_its_own_shard():
    sh = P.make_shards(['big', 'x'], {'big': 900, 'x': 1}, target=200)
    assert ['big'] in sh


class _Proc:
    def __init__(self, rc_after, clock, pid):
        self.rc_after, self.clock, self.pid, self.t0 = rc_after, clock, pid, clock[0]

    def poll(self):
        if self.rc_after is None:
            return None
        return self.rc_after[1] if self.clock[0] - self.t0 >= self.rc_after[0] else None


def test_shard_over_cap_is_killed_and_reported_slow():
    clock = [0.0]
    plan = {'ok.py': (10, 0), 'bad.py': (10, 1), 'hang.py': None}
    killed = []

    def popen(cmd, **kw):
        return _Proc(plan[cmd[-1]], clock, pid=len(killed) + 100)

    def sleep(s):
        clock[0] += 5
    res = P.run_shards('.', [['ok.py'], ['bad.py'], ['hang.py']], {}, par=3, cap=300, popen=popen,
                       clock=lambda: clock[0], sleep=sleep, kill=killed.append)
    st = {s[0][0]: s[1] for s in res}
    assert st == {'ok.py': 'pass', 'bad.py': 'fail', 'hang.py': 'SLOW'}
    assert len(killed) == 1 and clock[0] <= 310


def _page(answers, plan=(('a', 'tools/a.py', [], 'A:'), ('b', 'tools/b.py', [], None))):
    """page_tests with canned answers: {script: [(exit code, output), ...]}; -> (result, the scripts run, in order)."""
    seen = []

    def run(tmp, script, args, env):
        seen.append(script)
        q = answers[script]
        return q.pop(0) if len(q) > 1 else q[0]
    return P.page_tests('T', plan, {}, run=run), seen


def test_page_tests_all_run_one_by_one_and_pass():
    res, seen = _page({'tools/a.py': [(0, 'A: PASS')], 'tools/b.py': [(0, 'B is fine')]})
    assert [(k, s) for k, s, _ in res] == [('a', 'pass'), ('b', 'pass')] and seen == ['tools/a.py', 'tools/b.py']


def test_page_test_that_fails_twice_is_red_and_says_why_and_the_next_still_runs():
    res, seen = _page({'tools/a.py': [(1, 'noise\nA: FAIL\n  - the hero is gone')], 'tools/b.py': [(0, 'B is fine')]})
    assert res[0] == ('a', 'fail', 'A: FAIL\n  - the hero is gone') and res[1][1] == 'pass'
    assert seen == ['tools/a.py', 'tools/a.py', 'tools/b.py']


def test_page_test_that_fails_once_is_no_alarm():
    res, seen = _page({'tools/a.py': [(1, 'A: FAIL'), (0, 'A: PASS')], 'tools/b.py': [(0, 'B is fine')]})
    assert [s for _, s, _ in res] == ['pass', 'pass'] and seen.count('tools/a.py') == 2


def test_page_test_without_a_verdict_is_neither_pass_nor_alarm():
    res, _ = _page({'tools/a.py': [(0, 'started, no verdict line')], 'tools/b.py': [(2, 'no Chrome')]})
    assert [s for _, s, _ in res] == ['NONE', 'NONE']
    res, _ = _page({'tools/a.py': [(None, 'A: half')], 'tools/b.py': [(3221226091, 'crash')]})
    assert [s for _, s, _ in res] == ['SLOW', 'fail']


def _repo(tmp_path):
    import subprocess

    def g(*a):
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-C', str(tmp_path)] + list(a),
                              check=True, capture_output=True, text=True).stdout.strip()
    g('init', '-q')
    (tmp_path / 'tools').mkdir()
    (tmp_path / 'tools' / 'wt.py').write_text(
        "class G:\n    def __init__(s, *a): s.key, s.script, s.args, s.prefix, s.trigger, s.slow = a\n"
        "GATES = [G('one', 'tools/one.py', (), 'ONE:', 'index', False), G('boot', 'tools/boot.py', (), None, 'always', False),\n"
        "         G('one-selftest', 'tools/one.py', ('--selftest',), 'S:', ('tools/one.py',), True)]\n")
    (tmp_path / 'index.html').write_text('v1')
    (tmp_path / 'notes.md').write_text('v1')
    g('add', '-A'), g('commit', '-qm', 'base')
    return g


def test_page_plan_only_when_the_page_changed(tmp_path):
    g = _repo(tmp_path)
    base = g('rev-parse', 'HEAD')
    (tmp_path / 'notes.md').write_text('v2')
    g('commit', '-qam', 'notes')
    notes = g('rev-parse', 'HEAD')
    (tmp_path / 'index.html').write_text('v2')
    g('commit', '-qam', 'page')
    page = g('rev-parse', 'HEAD')
    assert P.page_plan(str(tmp_path), base, notes) == []
    assert P.page_plan(str(tmp_path), notes, page) == [['one', 'tools/one.py', [], 'ONE:']]
    assert P.page_plan(str(tmp_path), base, page) == [['one', 'tools/one.py', [], 'ONE:']]


def test_page_plan_that_cannot_be_read_is_no_empty_plan(tmp_path):
    import pytest
    g = _repo(tmp_path)
    with pytest.raises(RuntimeError):
        P.page_plan(str(tmp_path), 'f' * 40, 'HEAD')
    (tmp_path / 'index.html').write_text('v2')
    (tmp_path / 'tools' / 'wt.py').write_text('GATES = broken')
    g('commit', '-qam', 'page')
    with pytest.raises(RuntimeError):
        P.page_plan(str(tmp_path), 'HEAD~1', 'HEAD')


def test_page_test_is_killed_at_its_cap(tmp_path):
    (tmp_path / 'tools').mkdir()
    (tmp_path / 'tools' / 'hang.py').write_text("import time\nprint('H: on it', flush=True)\ntime.sleep(60)\n")
    (tmp_path / 'tools' / 'ok.py').write_text("print('O: PASS')\n")
    rc, txt = P.run_page_test(str(tmp_path), 'tools/hang.py', [], None, cap=3)
    assert rc is None and 'H: on it' in txt
    assert P.run_page_test(str(tmp_path), 'tools/ok.py', [], None, cap=30) == (0, 'O: PASS\n')


def test_the_real_list_holds_the_page_tests_and_no_self_test():
    import wt
    keys = [g.key for g in wt.GATES if g.trigger == 'index' and not g.slow]
    assert {'studies', 'paper', 'report', 'rtsprobe', 'axes', 'importtz', 'header', 'home'} <= set(keys)
    assert not any('selftest' in k for k in keys) and 'boot' not in keys
    assert set(P.PAGE_TOO_LONG) <= set(keys)               # a renamed one would be started again without a word


def test_page_tests_over_five_minutes_are_named_not_run(tmp_path, monkeypatch):
    g = _repo(tmp_path)
    (tmp_path / 'index.html').write_text('v2')
    g('commit', '-qam', 'page')
    said = []
    monkeypatch.setattr(P, 'log', said.append)
    monkeypatch.setattr(P, 'PAGE_TOO_LONG', ('one',))
    assert P.page_plan(str(tmp_path), 'HEAD~1', 'HEAD') == [] and 'NOT run' in said[-1] and 'one' in said[-1]


def test_new_push_cancels_older_run_for_same_lane(tmp_path):
    pf = str(tmp_path / 'lane.pid')
    open(pf, 'w').write('999999 oldsha')
    killed = []
    P.take_lane('wbcalm', 'newsha', pf=pf, kill=killed.append)
    assert killed == [999999]
    assert P.still_mine(pf)
    open(pf, 'w').write('424242 newer')
    assert not P.still_mine(pf)


def test_untimed_files_are_capped_per_shard():
    files = ['t%03d.py' % i for i in range(458)]
    sh = P.make_shards(files, {})
    assert all(len(s) <= P.MAX_FILES for s in sh)
    assert sorted(f for s in sh for f in s) == files


def test_slow_multi_file_shard_is_split_and_rerun_once_and_learned():
    clock = [0.0]
    learned = {}

    def popen(cmd, **kw):
        files = [c for c in cmd if c.endswith('.py')]
        return _Proc(None if 'hang.py' in files else (10, 0), clock, pid=1)

    def sleep(s):
        clock[0] += 5
    res = P.run_shards('.', [['a.py', 'b.py', 'c.py', 'hang.py']], {}, par=4, cap=300,
                       popen=popen, clock=lambda: clock[0], sleep=sleep, kill=lambda pid: None,
                       learned=learned)
    st = {tuple(s[0]): s[1] for s in res}
    assert st[('hang.py',)] == 'SLOW'
    assert sum(1 for v in st.values() if v == 'pass') == 3
    assert learned['hang.py'] >= 75


def test_slow_file_is_split_by_test_id_and_spread():
    ids = ['tests/slow.py::t%d' % i for i in range(30)]
    files, cost = P.split_slow_files(['tests/slow.py', 'tests/quick.py'],
                                     {'tests/slow.py': 900.0, 'tests/quick.py': 3.0}, '.',
                                     collect=lambda rel: ids if rel == 'tests/slow.py' else [])
    assert 'tests/slow.py' not in files and set(ids) <= set(files) and 'tests/quick.py' in files
    sh = P.make_shards(files, cost, max_files=P.MAX_FILES * 4)
    assert len([s for s in sh if any('slow.py' in f for f in s)]) >= 4


def test_unsplittable_slow_file_stays_whole():
    files, _ = P.split_slow_files(['tests/one.py'], {'tests/one.py': 700.0}, '.',
                                  collect=lambda rel: ['tests/one.py::only'])
    assert files == ['tests/one.py']


def test_split_pieces_cost_their_own_measured_time():
    """12-09: test_noise_decision_log.py (300 s) was split into 14 ids costed 21 s each, so its one
    111 s test was packed with others and the shard died at 5:00. Known per-id times win."""
    ids = ['tests/n.py::slow'] + ['tests/n.py::t%d' % i for i in range(13)]
    files, cost = P.split_slow_files(['tests/n.py'], {'tests/n.py': 300.0, 'tests/n.py::slow': 111.0}, '.',
                                     collect=lambda rel: ids)
    assert cost['tests/n.py::slow'] == 111.0
    assert abs(cost['tests/n.py::t0'] - (300.0 - 111.0) / 13) < 1e-9
    sh = P.make_shards(files, cost, target=120.0, max_files=P.MAX_FILES * 4)
    assert ['tests/n.py::slow'] in sh


def test_junit_ids_keyed_by_test_id(tmp_path):
    x = tmp_path / 'j.xml'
    x.write_text('<testsuites><testsuite>'
                 '<testcase file="tests/a.py" classname="tests.a" name="test_x[1]" time="2.5"/>'
                 '<testcase file="tests/a.py" classname="tests.a.TestK" name="test_y" time="1.0"/>'
                 '</testsuite></testsuites>')
    assert P._junit_secs(str(x)) == {'tests/a.py': 3.5}
    assert P._junit_secs(str(x), ids=True) == {'tests/a.py::test_x[1]': 2.5, 'tests/a.py::TestK::test_y': 1.0}


def test_file_time_never_below_its_pieces_sum():
    """A file whose learned total fell under target is still split when its pieces' own times add
    up over it (the 2268ea05 flip-flop: split run -> low total -> whole run -> killed)."""
    ids = ['tests/k.py::a', 'tests/k.py::b', 'tests/k.py::c']
    secs = {'tests/k.py': 150.0, 'tests/k.py::a': 120.0, 'tests/k.py::b': 110.0}
    files, cost = P.split_slow_files(['tests/k.py'], secs, '.', collect=lambda rel: ids)
    assert files == ids and cost['tests/k.py::a'] == 120.0


def test_killed_piece_adds_to_the_file_total():
    import itertools
    t = itertools.count(0, 50)

    class Pr:
        def __init__(self, a):
            self.pid, self.a = 1, a

        def poll(self):
            return None if any('hang' in x for x in self.a) else 0
    learned = {'x': 0}
    P.run_shards('.', [['tests/f.py::hang'], ['tests/f.py::ok']], {}, 2, cap=100,
                 popen=lambda a, **k: Pr(a), clock=lambda: next(t), sleep=lambda s: None,
                 kill=lambda pid: None, learned=learned)
    assert learned['tests/f.py'] >= 100 and learned['tests/f.py::hang'] >= 100

