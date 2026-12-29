"""A push hook hands GIT_DIR to its test run; no test may reach the pushing repository through it (12-29)."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import wt  # noqa: E402

VARS = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX', 'GIT_COMMON_DIR')


def _git(cwd, *a, **k):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', str(cwd)] + list(a),
                          capture_output=True, text=True, encoding='utf-8', **k)


@pytest.fixture
def lane(tmp_path):
    """shared checkout with one commit <- worktree lane, as at a push."""
    shared = tmp_path / 'shared'
    shared.mkdir()
    _git(shared, 'init', '-q', '-b', 'main', check=True)
    _git(shared, 'commit', '-q', '--allow-empty', '-m', 'real', check=True)
    _git(shared, 'worktree', 'add', '-q', str(tmp_path / 'lane'), '-b', 'lane', check=True)
    return shared


def _state(shared):
    return (_git(shared, 'config', '--get', 'core.bare').stdout.strip(),
            _git(shared, '--git-dir', str(shared / '.git'), 'log', '--format=%s', 'lane').stdout.split())


def test_a_test_run_started_by_a_hook_leaves_the_pushing_repository_alone(lane, tmp_path):
    inner = tmp_path / 'inner'
    (inner / 'work').mkdir(parents=True)
    with open(os.path.join(ROOT, 'tests', 'conftest.py'), encoding='utf-8') as f:
        top = f.read().split('"""Guard rails')[0]             # the lines that run before anything else
    (inner / 'conftest.py').write_text(top, encoding='utf-8')
    (inner / 'test_inner.py').write_text(
        "import subprocess\n\n\ndef test_throwaway():\n"
        "    for a in (['init', '-q'], ['commit', '-q', '--allow-empty', '-m', 'stray']):\n"
        "        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t'] + a, cwd=%r)\n"
        % str(inner / 'work'), encoding='utf-8')
    env = dict(os.environ, GIT_DIR=str(lane / '.git' / 'worktrees' / 'lane'), GIT_PREFIX='')
    p = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', str(inner)], cwd=str(inner),
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert p.returncode == 0, p.stdout[-800:] + p.stderr[-400:]
    assert _state(lane) == ('false', ['real'])


def test_the_hook_clears_the_variables_before_its_tests():
    with open(os.path.join(ROOT, 'tools', 'githooks', 'pre-push'), encoding='utf-8') as f:
        lines = [s.strip() for s in f]
    clear = [i for i, s in enumerate(lines) if s.startswith('unset ') and set(VARS) <= set(s.split())]
    run = [i for i, s in enumerate(lines) if 'hook_tests.py" hook' in s and not s.startswith('#')]
    assert len(clear) == 1 and len(run) == 1 and clear[0] < run[0]


def test_ship_says_plainly_that_the_shared_setting_is_wrong(lane):
    wt.refuse_if_bare(str(lane))                              # false: no word
    _git(lane, 'config', 'core.bare', 'true', check=True)
    with pytest.raises(SystemExit, match='core.bare is true'):
        wt.refuse_if_bare(str(lane))
