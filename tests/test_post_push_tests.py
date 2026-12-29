"""Which process a post-push run may end, and which checkouts it may remove (12-27). Real processes are ended in one test only, all of them its own."""
import json
import os
import subprocess
import sys
import time
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import post_push_tests as P  # noqa: E402

RUN = [100.5, ['python', 'post_push_tests.py', 'C:/wt', 'abc']]


def _take(tmp_path, monkeypatch, entry, now):
    """The numbers take_lane ends when the lane file holds <entry> and number 4711 is <now>."""
    pf, ended = tmp_path / 'lane.pid', []
    pf.write_text(entry)
    monkeypatch.setattr(P, 'run_seen', lambda pid: now if pid == 4711 else [1.0, ['me']], raising=False)
    P.take_lane('x', 'newsha', pf=str(pf), kill=ended.append)
    first, second = pf.read_text().split('\n')
    assert first.split() == [str(os.getpid()), 'newsha'] and json.loads(second) == [1.0, ['me']]
    assert P.still_mine(str(pf))
    return ended


@pytest.mark.parametrize('now', [
    None,                                            # the run has ended, nobody has its number
    [900.0, ['chrome.exe', '--type=renderer']],      # another program has it
    [900.0, RUN[1]],                                 # the same command, started at another time
    [RUN[0], ['claude.exe']],                        # the same second, another program
])
def test_a_number_that_is_not_the_stored_run_any_more_is_left_alone(tmp_path, monkeypatch, now):
    assert _take(tmp_path, monkeypatch, '4711 oldsha\n' + json.dumps(RUN), now) == []


def test_an_old_entry_without_start_time_ends_nothing(tmp_path, monkeypatch):
    assert _take(tmp_path, monkeypatch, '4711 oldsha', RUN) == []


def test_the_stored_run_itself_is_ended(tmp_path, monkeypatch):
    assert _take(tmp_path, monkeypatch, '4711 oldsha\n' + json.dumps(RUN), RUN) == [4711]


def test_another_process_reads_the_same_start_time_and_command_line():
    code = 'import sys, json; sys.path.insert(0, %r); import post_push_tests as P; print(json.dumps(P.run_seen(%d)))' % (
        os.path.dirname(P.__file__), os.getpid())
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    assert json.loads(r.stdout) == P.run_seen(os.getpid()) and P.run_seen(os.getpid())


def test_only_what_the_run_started_goes_with_it(monkeypatch):
    # number: (parent's number, start). 30 began before 20: its real parent was an earlier 20, long gone. 31 is 30's.
    table = {10: (1, 100.0), 20: (10, 200.0), 21: (20, 201.0), 30: (20, 150.0), 31: (30, 300.0)}
    ended = []

    class Proc:
        def __init__(self, pid):
            self.pid = pid

        def ppid(self):
            return table[self.pid][0]

        def create_time(self):
            return table[self.pid][1]

        def children(self, recursive=False):         # psutil itself compares each one with the FIRST process only
            return [Proc(n) for n in table if n != self.pid]

        def kill(self):
            ended.append(self.pid)
    monkeypatch.setitem(sys.modules, 'psutil', types.SimpleNamespace(Process=Proc, Error=ValueError))
    monkeypatch.setattr(P.subprocess, 'run', lambda *a, **k: ended.append('taskkill /T'))
    P.kill_tree(10)
    assert ended == [10, 20, 21]
    del ended[:]
    P.kill_tree(10, start=99.0)
    assert ended == []


def test_real_processes_only_the_own_tree_ends():
    """The same with real processes: a program of the same name and command line beside the tree stays, whatever is asked."""
    psutil = pytest.importorskip('psutil')
    leaf = 'import time; time.sleep(60)'
    tree = 'import subprocess, sys, time; subprocess.Popen([sys.executable, "-c", %r]); time.sleep(60)' % leaf
    run = [subprocess.Popen([sys.executable, '-c', c]) for c in (tree, tree, leaf)]
    own, twin, single = [psutil.Process(p.pid) for p in run]

    def has_leaf(p):
        return [c for c in p.children(recursive=True) if leaf == c.cmdline()[-1]]
    try:
        end = time.time() + 40
        while not (has_leaf(own) and has_leaf(twin)) and time.time() < end:
            time.sleep(0.1)
        mine, others = [own] + own.children(recursive=True), [twin, single] + twin.children(recursive=True)
        assert has_leaf(own) and has_leaf(twin)
        P.kill_tree(own.pid, start=own.create_time() - 1)          # another start time: nothing ends
        time.sleep(0.5)
        assert all(q.is_running() for q in mine + others)
        P.kill_tree(own.pid, start=own.create_time())
        gone, left = psutil.wait_procs(mine, timeout=10)
        assert not left and all(q.is_running() for q in others)
    finally:
        for q in run:
            try:
                kids = psutil.Process(q.pid).children(recursive=True)
            except psutil.Error:
                kids = []
            for x in kids + [q]:
                try:
                    x.kill()
                except (psutil.Error, OSError):
                    pass


# main() in its own process on a throwaway repository and its own state folder. The run is stopped (Ctrl-C) where it would
# pick its tests; the process table is a fake one.
STOPPED_RUN = r"""
import os, sys
sys.modules['quiet'] = None
sys.path.insert(0, sys.argv[1])
import post_push_tests as P
P.alert = lambda *a: print('ALERT', a)
P.wait_for_window = lambda *a, **k: 0
P.superseded_by = lambda *a: None
P.process_places = lambda: [sys.argv[4] + ' python -m pytest']
def stop(tmp, env):
    print('CHECKOUT', os.path.isdir(tmp))
    raise KeyboardInterrupt
P.test_plan = stop
try:
    P.main([sys.argv[2], sys.argv[3], '--label', 'x'])
except KeyboardInterrupt:
    print('STOPPED')
"""


def test_a_stopped_run_leaves_no_checkout_and_the_next_one_removes_only_finished_ones(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    repo, wts = tmp_path / 'repo', tmp_path / 'wts'
    repo.mkdir(), wts.mkdir()
    env.update(EDGELOG_HOME=str(tmp_path / 'home'), EDGELOG_WT_ROOT=str(wts))

    def g(*a, cwd=repo):
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-C', str(cwd)] + list(a),
                              env=env, check=True, capture_output=True, text=True).stdout.strip()
    g('init', '-q')
    shas = []
    for i in range(8):
        (repo / 'f.txt').write_text('v%d' % i)
        g('add', '-A'), g('commit', '-qm', 'c%d' % i)
        shas.append(g('rev-parse', 'HEAD'))

    def checkout(i, *more, name=None):
        p = wts / (name or '_postpush_' + shas[i][:8])
        g('worktree', 'add', *more, str(p), shas[i])
        return p
    done = checkout(0, '--detach')
    half = checkout(1, '--detach')                     # stopped while git was still making it
    g('worktree', 'lock', '--reason', 'initializing', str(half))
    (half / 'f.txt').unlink()
    used = checkout(2, '--detach')
    moved = checkout(3, '--detach')
    g('commit', '-q', '--allow-empty', '-m', 'work', cwd=moved)
    edited = checkout(4, '--detach')
    (edited / 'f.txt').write_text('work')
    locked = checkout(5, '--detach')
    g('worktree', 'lock', '--reason', 'mine', str(locked))
    lane = checkout(6, '-b', 'session/lane', name='lane')
    foreign = wts / '_postpush_0badc0de'               # git does not know it: not ours
    foreign.mkdir()
    r = subprocess.run([sys.executable, '-c', STOPPED_RUN, os.path.dirname(P.__file__), str(repo), shas[7], str(used)],
                       env=env, capture_output=True, text=True, timeout=120)
    assert 'CHECKOUT True' in r.stdout and 'STOPPED' in r.stdout and 'ALERT' not in r.stdout, r.stdout + r.stderr
    left = sorted(n for n in os.listdir(str(wts)))
    assert left == sorted(p.name for p in (used, moved, edited, locked, lane, foreign)), (done, half, r.stdout)
    assert (edited / 'f.txt').read_text() == 'work'
