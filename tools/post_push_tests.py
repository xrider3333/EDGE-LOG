"""SHIP = B (OWNER 10-29): the full test tiers, run AFTER a `wt.py ship --fast` push landed.

    python tools/post_push_tests.py <worktree> <sha> [--label NAME]

Checks <sha> out into a fresh detached worktree (so later commits in the shipped worktree cannot
change what is tested), waits while tools/quiet.py says quiet, runs the pre-push test tiers there
(tools/hook_tests.py prelock - the same tiers and stamps the hook uses), then removes it.
It also runs the PAGE TESTS there (the 'index' gates of tools/wt.py, which --fast skips) that have not yet run to
their end on this index.html, one after the other, 30 minutes at most. A failure phones the owner (api/ntfy_push, high) and posts to MANAGER's inbox, so the lane fixes
forward at once. Never raises; exit code = the tiers' (0 pass, 1 fail, 2 could not run).
Launched detached by wt.py ship --fast; log C:/EdgeLog/post_push/<label>_<sha8>.log.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))


def log(s):
    print(time.strftime('%H:%M:%S ') + s, flush=True)


def _git(*args, cwd=None):
    return subprocess.run(['git'] + list(args), cwd=cwd, capture_output=True, text=True,
                          encoding='utf-8', errors='replace')


def alert(label, sha, tail, root):
    """Phone + MANAGER inbox. Each one is best-effort and logged; neither may raise."""
    msg = ('post-push tests FAILED on %s (%s) - main has the push; fix forward now. %s'
           % (sha[:8], label, tail[-300:].replace('\n', ' | ')))
    try:
        from api import ntfy_push
        note = ntfy_push.plain('Ship tests', 'CHECK NOW', None,
                               'tests failed after push %s (%s)' % (sha[:8], label),
                               'the lane fixes forward', priority='high')
        log('phone push: %r' % (ntfy_push.send(note),))
    except Exception as e:
        log('phone push failed: %s: %s' % (type(e).__name__, e))
    try:
        r = subprocess.run([sys.executable, os.path.join(root, 'tools', 'chat_inbox.py'), 'post',
                            '--from', 'TBIS', 'MANAGER', msg], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=60)
        log('inbox: ' + (r.stdout or r.stderr or '').strip()[-200:])
    except Exception as e:
        log('inbox post failed: %s: %s' % (type(e).__name__, e))


AFTER_HOUR, AFTER_MIN = 14, 5   # MST, market days: 14:05 (owner 12-02 no heavy Python before 14:00; MANAGER 12-10 GO)
LOCK = os.path.join(os.environ.get('EDGELOG_HOME') or r'C:\EdgeLog', 'state', 'post_push.lock')


def _is_market_day(t):
    """A US equity session day (weekends and NYSE/Nasdaq holidays are not); a calendar that cannot load
    = weekday (the safe side: waiting on a holiday costs a few hours, running on a session day costs RAM)."""
    import datetime
    d = datetime.date(t.tm_year, t.tm_mon, t.tm_mday)
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if root not in sys.path:
            sys.path.insert(0, root)
        from api import market_calendar
        return bool(market_calendar.is_session(d))
    except Exception:
        return d.weekday() < 5


def wait_for_window(now=time.localtime, sleep=time.sleep, market_day=_is_market_day):
    """Market day before 14:05 local (MST): wait. Weekends and market holidays run at once.
    Returns the seconds it waited (0 = none)."""
    waited = 0
    while True:
        t = now()
        if not market_day(t) or (t.tm_hour, t.tm_min) >= (AFTER_HOUR, AFTER_MIN):
            return waited
        if waited == 0:
            log('market day before %02d:%02d - full tiers wait' % (AFTER_HOUR, AFTER_MIN))
        sleep(60)
        waited += 60


def hold_one_at_a_time(path=LOCK, sleep=time.sleep):
    """One post-push run on this machine at a time: an OS lock on an open handle (dropped when the
    process ends, by any route). Returns the handle to keep."""
    import msvcrt
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fh = open(path, 'a+')
    said = False
    while True:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return fh
        except OSError:
            if not said:
                log('another post-push run holds the slot - waiting')
                said = True
            sleep(30)


# The test machinery itself. A queued run whose sha predates a fix to any of these on main tests
# the OLD machinery and fails for nothing (MANAGER #145: eight 30-min red runs on 10-30, all the
# same pre-fix hook test, all older than DISC's 03dc84e1).
TEST_INFRA = ('tools/githooks/', 'tools/hook_tests.py', 'tools/post_push_tests.py',
              'tests/conftest.py', 'tests/test_hook_tests.py')


def superseded_by(sha, cwd):
    """The newest main commit touching TEST_INFRA that <sha> does not contain, or None."""
    _git('fetch', '-q', 'origin', cwd=cwd)
    r = _git('log', '-1', '--format=%h %s', sha + '..origin/main', '--', *TEST_INFRA, cwd=cwd)
    return (r.stdout or '').strip() or None


# ============================================== OWNER HARD RULE 11-25: no check over 5 min, ever
CHECK_CAP_S = 300               # every shard is killed at 5:00 wall clock
SHARD_TARGET_S = 200.0          # bin-pack shards to ~200 s of measured test time (head-room)
STATE = os.path.join(os.environ.get('EDGELOG_HOME') or r'C:\EdgeLog', 'state')

_FILES_PY = """
import json, os, sys
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import hook_tests as h
root = os.getcwd()
files = set()
for t in h.tiers(root, h.changed_files(root), log=lambda *a: None):
    files |= set(t.files)
secs = {}
try:
    for st in h.load_stamps(h.stamp_path(root)):
        secs.update(st.get('secs') or {})
except Exception:
    pass
print(json.dumps({'files': sorted(files), 'secs': secs}))
"""


def test_plan(tmp, env):
    """The files the tiers would run on this push, plus each file's last measured seconds."""
    import json
    r = subprocess.run([sys.executable, '-c', _FILES_PY], cwd=tmp, env=env, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=120)
    line = (r.stdout or '').strip().splitlines()[-1:] or ['']
    d = json.loads(line[0])
    return d['files'], d['secs']


UNTIMED_S = 20.0                # a file never timed: 458 untimed files at the old 5 s median
MAX_FILES = 12                  #   packed 40 to a shard and every shard died at 5:00 (11-30)
TIMES = os.path.join(STATE, 'post_push_test_secs.json')


def load_times(path=TIMES):
    import json
    try:
        with open(path, encoding='utf-8') as fh:
            return {k: float(v) for k, v in json.load(fh).items()}
    except Exception:
        return {}


def save_times(upd, path=TIMES):
    """Merge measured seconds into the machine-wide timing file (atomic replace)."""
    import json
    if not upd:
        return
    try:
        cur = load_times(path)
        cur.update(upd)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(cur, fh, indent=0, sort_keys=True)
        os.replace(tmp, path)
    except Exception as e:
        log('timing file not saved: %s' % e)


def make_shards(files, secs, target=SHARD_TARGET_S, max_files=MAX_FILES, untimed=UNTIMED_S):
    """Greedy bin-pack, longest file first: each shard's known time stays under `target` and it
    holds at most `max_files` files. A file never timed counts as `untimed` seconds. One file
    alone over the target still gets its own shard (the 5-min kill reports it SLOW)."""
    if not files:
        return []
    cost = {f: float(secs.get(f, untimed)) for f in files}
    shards = []                                     # [secs, [files]]
    for f in sorted(files, key=lambda f: -cost[f]):
        fits = [b for b in shards if b[0] + cost[f] <= target and len(b[1]) < max_files]
        if fits:
            best = min(fits, key=lambda b: b[0])
            best[0] += cost[f]
            best[1].append(f)
        else:
            shards.append([cost[f], [f]])
    return [sorted(b[1]) for b in shards]


def collect_ids(tmp, rel, env=None, run=subprocess.run):
    """Test ids in one file (pytest --collect-only -q), [] on any trouble. Light: no test runs."""
    try:
        r = run([sys.executable, '-m', 'pytest', '--collect-only', '-q', '-p', 'no:cacheprovider',
                 rel], cwd=tmp, env=env, capture_output=True, text=True, encoding='utf-8',
                errors='replace', timeout=120)
        return [l.strip() for l in (r.stdout or '').splitlines() if '::' in l and ' ' not in l.strip()]
    except Exception:
        return []


def split_slow_files(files, secs, tmp, env=None, target=SHARD_TARGET_S, collect=None):
    """A file whose known time is over `target` cannot fit one shard: replace it by its test ids,
    each costed at an equal share, so make_shards spreads them. A file that will not split (one
    test, or collection failed) stays whole and is reported SLOW if it still overruns."""
    collect = collect or (lambda rel: collect_ids(tmp, rel, env))
    out, cost = [], dict(secs)
    for f in files:
        # a file's time is at least the sum of its own pieces' measured times: a run that split it
        # and lost a piece to the cap can leave the file total under target, and the next run would
        # then run it whole and die again (12-09: 2268ea05 ran keel_state / noise_decision_log whole)
        pre = f + '::'
        t = max(float(secs.get(f, 0.0)), sum(float(v) for k, v in secs.items() if k.startswith(pre)))
        ids = collect(f) if t > target else []
        if len(ids) > 1:
            # a piece with its own measured time is costed at that (a 111 s test must not be
            # packed as 'one fourteenth of the file'); the rest share what is left of the file
            known = {i: float(secs[i]) for i in ids if secs.get(i) is not None}
            rest = [i for i in ids if i not in known]
            share = (max(t - sum(known.values()), 0.0) / len(rest)) if rest else 0.0
            for i in ids:
                cost[i] = known.get(i, share if known else t / len(ids))
            out.extend(ids)
            log('splitting %s (%.0f s) into %d test ids' % (f, t, len(ids)))
        else:
            out.append(f)
    return out, cost


def kill_tree(pid):
    try:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True, timeout=30)
    except Exception:
        pass


def _junit_secs(path, ids=False):
    """Seconds per test FILE from a junit xml; with ids=True, per test ID (file::[Class::]name)
    instead - split_slow_files costs each piece of a split file by its own measured time."""
    try:
        import xml.etree.ElementTree as ET
        out = {}
        for tc in ET.parse(path).getroot().iter('testcase'):
            f = (tc.get('file') or '').replace('\\', '/')
            if f:
                k = f
                if ids:
                    cls = (tc.get('classname') or '').split('.')[-1]
                    k = f + '::' + (cls + '::' if cls[:4] == 'Test' else '') + (tc.get('name') or '')
                out[k] = out.get(k, 0.0) + float(tc.get('time') or 0)
        return out
    except Exception:
        return {}


def run_shards(tmp, shards, env, par, cap=CHECK_CAP_S, popen=subprocess.Popen, clock=time.time,
               sleep=time.sleep, kill=None, learned=None):
    """Run the shards `par` at a time, each its own pytest process killed (whole tree) at `cap`
    seconds. A killed shard of several files is split in four and re-run ONCE (each piece again
    capped at `cap`); a piece that still dies is SLOW. Measured seconds go into `learned`
    (killed files are charged cap/n each so the next run packs them apart).
    Returns [(shard, status, tail)] with status 'pass' | 'fail' | 'SLOW'."""
    import tempfile
    kill = kill or kill_tree
    learned = {} if learned is None else learned
    todo, live, out = [(sh, 0) for sh in shards], [], []
    while todo or live:
        while todo and len(live) < par:
            sh, depth = todo.pop(0)
            fh = tempfile.TemporaryFile(mode='w+', encoding='utf-8', errors='replace')
            junit = os.path.join(tempfile.gettempdir(), 'edgelog_pp_%d_%d.xml'
                                 % (os.getpid(), len(out) + len(live) + len(todo) + id(sh) % 9973))
            pr = popen([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                        '-o', 'junit_family=xunit1', '--junitxml=' + junit] + sh,
                       cwd=tmp, env=env, stdout=fh, stderr=subprocess.STDOUT)
            live.append((sh, depth, pr, fh, clock(), junit))
        sleep(2)
        for item in list(live):
            sh, depth, pr, fh, t0, junit = item
            rc = pr.poll()
            if rc is None and clock() - t0 < cap:
                continue
            if rc is None:
                kill(pr.pid)
                status = 'SLOW'
                for f in sh:
                    k = f.split('::')[0]
                    if '::' in f:                       # a piece: ADD its share, like a passing piece adds its time
                        learned[k] = learned.get(k, 0.0) + float(cap) / len(sh)
                    else:
                        learned[k] = max(learned.get(k, 0.0), float(cap) / len(sh))
                    if '::' in f:                       # the piece itself, so the next split packs it alone
                        learned[f] = max(learned.get(f, 0.0), float(cap) / len(sh))
            else:
                status = 'pass' if rc in (0, 5) else 'fail'      # 5 = no tests collected
                js = _junit_secs(junit)
                if any('::' in f for f in sh):          # a piece of a split file: add the pieces up
                    for k, v in js.items():
                        learned[k] = learned.get(k, 0.0) + v
                else:
                    learned.update(js)
                learned.update(_junit_secs(junit, ids=True))     # and every test id's own time
            try:
                os.remove(junit)
            except Exception:
                pass
            try:
                fh.seek(0)
                tail = fh.read()[-2500:]
                fh.close()
            except Exception:
                tail = ''
            live.remove(item)
            if status == 'SLOW' and depth == 0 and len(sh) > 1:
                k = min(4, len(sh))
                for i in range(k):
                    todo.append((sh[i::k], 1))
                log('shard of %d file(s) hit %d s - re-running it as %d smaller shards'
                    % (len(sh), cap, k))
                continue
            out.append((sh, status, tail))
            log('shard of %d file(s): %s in %.0f s%s' % (len(sh), status, clock() - t0,
                ': ' + ' '.join(sh) if status != 'pass' else ''))
    return out


# ------------------------------------------------------------------------------- THE PAGE TESTS
# 2026-12-24 (MANAGER): `wt.py ship --fast` runs only the start-up test and the tiers here are pytest, so
# nothing ran the page tests any more: PAPER, 1E and the statement import were red on main unseen.
# They run here, one at a time (each starts its own headless Chrome), for every page they have not yet run on.
PAGE_DONE = os.path.join(STATE, 'post_push_page_done.json')
PAGE_BUDGET_S = 1800                  # no further page test starts after 30 minutes: the slot is one for all lanes
PAGE_AGAIN_S = 60                     # a failed one is repeated a minute later, not on the same busy second
PAGE_TOO_LONG = ('home', 'webull')    # over 5 minutes each on 12-24: named in the log, not started (no check over 5 minutes)
_PAGE_PY = """
import json, os, sys
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import wt
print(json.dumps([[g.key, g.script, list(g.args), g.prefix] for g in wt.GATES if g.trigger == 'index' and not g.slow]))
"""


def load_page_done(path=None):
    """{test key: the mark of the page it last ran to its end on} - see page_plan."""
    import json
    try:
        with open(path or PAGE_DONE, encoding='utf-8') as fh:
            d = json.load(fh)
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except Exception:
        return {}                                      # unreadable = nothing counts as done: they run again


def save_page_done(key, mark, path=None):
    """One test ran to its end on this page. Atomic; the caller holds the one machine-wide slot."""
    import json
    path = path or PAGE_DONE
    try:
        d = load_page_done(path)
        d[key] = mark
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, indent=0, sort_keys=True)
        os.replace(tmp, path)
    except Exception as e:
        log('page test mark not saved: %s' % e)


def page_plan(tmp, sha, env=None, done=None):
    """[[key, script, args, prefix, mark]] of the page tests this machine still owes the page in <sha>.
    mark = the git blobs of index.html and of the test's own script; a test is owed until it ran to its end on
    exactly that mark. The push's own base says nothing here: a run that was cut, skipped or out of time leaves
    its tests owed, and the next push of any lane runs them, also one that changes no page file.
    A plan that cannot be read raises - it must not look like 'nothing to do'."""
    import json
    done = load_page_done() if done is None else done

    def blob(path):
        r = _git('rev-parse', '%s:%s' % (sha, path), cwd=tmp)
        if r.returncode != 0 or not (r.stdout or '').strip():
            raise RuntimeError('page tests: no %s in %s: %s' % (path, sha[:8], (r.stderr or '').strip()[:200]))
        return r.stdout.strip()
    page = blob('index.html')
    r = subprocess.run([sys.executable, '-c', _PAGE_PY], cwd=tmp, env=env, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=60)
    if r.returncode != 0:
        raise RuntimeError('page tests: the list in tools/wt.py cannot be read: ' + (r.stderr or '')[-300:])
    plan = [g + [page + ':' + blob(g[1])] for g in json.loads(r.stdout.strip().splitlines()[-1])]
    plan = [g for g in plan if done.get(g[0]) != g[4]]
    out = [g[0] for g in plan if g[0] in PAGE_TOO_LONG]
    if out:
        log('page tests NOT run, each needs more than 5 minutes: ' + ', '.join(out))
    return [g for g in plan if g[0] not in PAGE_TOO_LONG]


def run_page_test(tmp, script, args, env, cap=CHECK_CAP_S, kill=None):
    """-> (exit code or None when killed at `cap` seconds, the output)."""
    import tempfile
    with tempfile.TemporaryFile(mode='w+', encoding='utf-8', errors='replace') as fh:
        pr = subprocess.Popen([sys.executable, os.path.join(tmp, *script.split('/'))] + list(args), cwd=tmp, env=env,
                              stdout=fh, stderr=subprocess.STDOUT)
        try:
            rc = pr.wait(timeout=cap)
        except subprocess.TimeoutExpired:
            (kill or kill_tree)(pr.pid)
            rc = None
        fh.seek(0)
        return rc, fh.read()


def page_tests(tmp, plan, env, run=run_page_test, budget=PAGE_BUDGET_S, clock=time.time, sleep=time.sleep, mark_done=None):
    """Run the plan one by one. Every test speaks 0 pass / 1 fail / 2 no verdict; any other exit is a crash = fail.
    A fail is repeated once, a minute later (a busy PC can make one fail), and counts only when it fails twice.
    Killed at the cap or no verdict = SLOW / NONE; after a first fail the words say so. Exit 0 without the test's own
    verdict line is no pass either. After `budget` seconds no further test starts: LATE, still owed to this page.
    Ran to its end (pass / fail / SLOW) -> mark_done(key, mark); NONE and LATE stay owed.
    -> [(key, 'pass' | 'fail' | 'SLOW' | 'NONE' | 'LATE', the lines that say why)]"""
    out, start = [], clock()
    for key, script, args, prefix, mark in plan:
        if clock() - start >= budget:
            out.append((key, 'LATE', 'not started: the %d minutes for the page tests were used up' % (budget // 60)))
            continue
        for go in (1, 2):
            t0 = clock()
            rc, txt = run(tmp, script, args, env)
            lines = [ln for ln in (txt or '').splitlines() if ln.strip()]
            said = [i for i, ln in enumerate(lines) if ln.startswith(prefix)] if prefix else ([0] if lines else [])
            st = 'SLOW' if rc is None else 'NONE' if rc == 2 or (rc == 0 and not said) else 'pass' if rc == 0 else 'fail'
            log('page test %s: %s in %.0f s%s' % (key, st, clock() - t0, ' (second try)' if go == 2 else ''))
            if st != 'fail' or go == 2:
                break
            sleep(PAGE_AGAIN_S)
        why = lines[said[-1]:][:6] if said and st == 'fail' and prefix else lines[-6:]
        if go == 2 and st in ('SLOW', 'NONE'):
            why = ['the first try FAILED, the second gave no verdict'] + why
        out.append((key, st, '' if st == 'pass' else '\n'.join(ln[:300] for ln in why)))
        if mark_done and st in ('pass', 'fail', 'SLOW'):
            mark_done(key, mark)
    return out


def tell_open(label, sha, page, root, post=None):
    """One line to MANAGER's inbox, no phone: page tests that ended without a pass and without a fail.
    A test that grows past the cap must not disappear in a log."""
    odd = [(key, st, why) for key, st, why in page if st in ('SLOW', 'NONE', 'LATE')]
    if not odd:
        return None
    word = {'SLOW': 'killed at %d s, make it faster' % CHECK_CAP_S, 'NONE': 'no verdict, runs again after the next push',
            'LATE': 'not started, time used up, runs after the next push'}
    note = 'page tests without a verdict after push %s (%s): %s' % (sha[:8], label, '; '.join(
        '%s %s (%s%s)' % (key, st, word[st], ', the first try FAILED' if why.startswith('the first try FAILED') else '')
        for key, st, why in odd))
    log(note)
    post = post or (lambda n: subprocess.run([sys.executable, os.path.join(root, 'tools', 'chat_inbox.py'), 'post',
                                              '--from', 'TBIS', 'MANAGER', n], capture_output=True, timeout=60))
    try:
        post(note[:1500])
    except Exception as e:
        log('inbox post failed: %s: %s' % (type(e).__name__, e))
    return note


def lane_file(label):
    return os.path.join(STATE, 'post_push_lane_%s.pid'
                        % ''.join(c if c.isalnum() else '_' for c in label))


def take_lane(label, sha, pf=None, kill=None):
    """NO STACKING: a new push cancels the older post-push run for the same lane. Kills the
    process tree recorded for this lane (if alive) and records this one."""
    pf = pf or lane_file(label)
    kill = kill or kill_tree
    os.makedirs(os.path.dirname(pf), exist_ok=True)
    try:
        old = int(open(pf).read().split()[0])
        if old != os.getpid():
            log('cancelling the older post-push run for lane %s (pid %d)' % (label, old))
            kill(old)
    except Exception:
        pass
    with open(pf, 'w') as fh:
        fh.write('%d %s' % (os.getpid(), sha))
    return pf


def still_mine(pf):
    try:
        return int(open(pf).read().split()[0]) == os.getpid()
    except Exception:
        return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('worktree')
    ap.add_argument('sha')
    ap.add_argument('--label', default=None)
    ap.add_argument('--base', default=None,
                    help="main before the push (default <sha>~1); the tiers cover base..sha")
    a = ap.parse_args(argv)
    label = a.label or os.path.basename(os.path.abspath(a.worktree))
    root = _git('rev-parse', '--show-toplevel', cwd=a.worktree).stdout.strip() or a.worktree
    try:
        import quiet as quiet_mode
        quiet_mode.wait_while_quiet('post-push tests', log=log)
    except Exception as e:
        log('quiet check skipped: %s' % e)
    pf = take_lane(label, a.sha)
    wait_for_window()
    _slot = hold_one_at_a_time()  # noqa: F841 - held until exit; max 1 suite machine-wide
    if not still_mine(pf):
        log('SKIP: a newer push for lane %s took over while this one waited' % label)
        return 0
    newer = superseded_by(a.sha, a.worktree)
    if newer:
        log('SKIP: %s predates a test-machinery fix on main (%s) - its tiers would test the old '
            'machinery; the next push runs on the fixed one' % (a.sha[:8], newer))
        return 0
    tmp = os.path.join(os.environ.get('EDGELOG_WT_ROOT') or os.path.join(
        os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'EdgeLog-worktrees'),
        '_postpush_%s' % a.sha[:8])
    if os.path.isdir(tmp):
        _git('worktree', 'remove', '--force', tmp, cwd=a.worktree)
        shutil.rmtree(tmp, ignore_errors=True)
    r = _git('worktree', 'add', '--detach', tmp, a.sha, cwd=a.worktree)
    if r.returncode != 0:
        log('could not check out %s: %s' % (a.sha[:8], (r.stderr or '').strip()))
        alert(label, a.sha, 'checkout failed: ' + (r.stderr or ''), a.worktree)
        return 2
    t0 = time.time()
    try:
        env = dict(os.environ, EDGELOG_DIFF_BASE=a.base or (a.sha + '~1'))
        log('tiers cover %s..%s' % (env['EDGELOG_DIFF_BASE'][:12], a.sha[:8]))
        files, secs = test_plan(tmp, env)
        secs.update(load_times())          # machine-wide timings beat the fresh worktree's empty stamps
        par = max(1, min(6, (os.cpu_count() or 4) // 3))
        files, secs = split_slow_files(files, secs, tmp, env)
        shards = make_shards(files, secs, max_files=MAX_FILES * 4)
        log('%d test file(s) in %d shard(s), %d at a time, %d s cap each'
            % (len(files), len(shards), par, CHECK_CAP_S))
        learned = {}
        res = run_shards(tmp, shards, env, par, learned=learned)
        save_times(learned)
        bad = [r for r in res if r[1] == 'fail']
        slow = [r for r in res if r[1] == 'SLOW']
        out = ''.join('\n[%s] %s\n%s' % (st, ' '.join(sh), tail[-800:]) for sh, st, tail in bad)
        if slow:
            note = ('post-push SLOW on %s (%s): %d shard(s) killed at %d s - split these tests: %s'
                    % (a.sha[:8], label, len(slow), CHECK_CAP_S,
                       ' | '.join(' '.join(sh) for sh, _, _ in slow)))
            log(note)
            try:
                subprocess.run([sys.executable, os.path.join(a.worktree, 'tools', 'chat_inbox.py'),
                                'post', '--from', 'TBIS', 'MANAGER', note[:1500]],
                               capture_output=True, timeout=60)
            except Exception:
                pass
        rc = 1 if bad else 0
        try:
            plan = page_plan(tmp, a.sha, env)
            if plan:
                log('page tests owed to this page: ' + ', '.join(g[0] for g in plan))
                try:                                   # the shards may have taken an hour: ask again
                    import quiet as quiet_mode
                    quiet_mode.wait_while_quiet('page tests', log=log)
                except Exception as e:
                    log('quiet check skipped: %s' % e)
            page = page_tests(tmp, plan, env, mark_done=save_page_done)
        except Exception as e:                         # its own guard: a failed shard's words stay in `out`
            page = [('list', 'fail', '%s: %s' % (type(e).__name__, e))]
        for key, st, why in page:
            if st != 'pass':
                log('page test %s: %s\n%s' % (key, st, why))
        tell_open(label, a.sha, page, a.worktree)
        red = [(key, why) for key, st, why in page if st == 'fail']
        if red:
            rc = 1
            same = _git('diff', '--quiet', env['EDGELOG_DIFF_BASE'], a.sha, '--', 'index.html', cwd=tmp).returncode == 0
            out += ''.join('\n[page test %s] %s' % (key, why[:400]) for key, why in red)
            out += '\n(this push left index.html alone: an earlier push changed it)' if same else ''
    except Exception as e:
        out, rc = '%s: %s' % (type(e).__name__, e), 2
    log('shards exit %s in %.0f s' % (rc, time.time() - t0))
    if rc != 0:
        alert(label, a.sha, out, a.worktree)
    _git('worktree', 'remove', '--force', tmp, cwd=a.worktree)
    shutil.rmtree(tmp, ignore_errors=True)
    return rc


if __name__ == '__main__':
    sys.exit(main())
