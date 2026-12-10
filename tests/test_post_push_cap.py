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

