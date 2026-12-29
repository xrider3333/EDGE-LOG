"""tools/wt.py: work that is not on main is never lost without a word, and a changelog entry stands once (12-27)."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import wt  # noqa: E402


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """origin <- shared (on main) <- worktree 'lane' (session/lane), and g(folder, *git arguments)."""
    for k in [k for k in os.environ if k.upper().startswith('GIT_')]:
        monkeypatch.delenv(k)                          # a hook's variables would aim git at the real repository
    for k, v in (('GIT_AUTHOR_NAME', 't'), ('GIT_AUTHOR_EMAIL', 't@example.com'), ('GIT_COMMITTER_NAME', 't'),
                 ('GIT_COMMITTER_EMAIL', 't@example.com'), ('EDGELOG_WT_ROOT', str(tmp_path / 'wts'))):
        monkeypatch.setenv(k, v)

    def g(cwd, *a):
        return subprocess.run(['git', '-C', str(cwd)] + list(a), check=True, capture_output=True, text=True,
                              encoding='utf-8').stdout.strip()
    origin, shared = tmp_path / 'origin.git', tmp_path / 'shared'
    g(tmp_path, 'init', '-q', '--bare', '-b', 'main', str(origin))
    g(tmp_path, 'init', '-q', '-b', 'main', str(shared))
    g(shared, 'remote', 'add', 'origin', str(origin))
    _page(shared, '98.74', ('98.74', 'fourth'), ('98.73', 'third'))
    (shared / 'alpha.txt').write_text('a1\n')
    g(shared, 'add', '-A'), g(shared, 'commit', '-qm', 'base'), g(shared, 'push', '-q', 'origin', 'main')
    monkeypatch.setattr(wt, 'repo_root', lambda: str(shared))
    wt.cmd_new('lane')
    g.shared, g.lane = shared, tmp_path / 'wts' / 'lane'
    return g


def _page(folder, version, *entries):
    (folder / 'index.html').write_text(
        "const VERSION='%s';\n%sconst CHANGELOG=[%s];\n" % (version, '// other code\n' * 9, ',\n'.join(
            "{v:'%s',date:'2026-12-27',notes:['%s']}" % e for e in entries)), encoding='utf-8')


def _entries(folder):
    text = (folder / 'index.html').read_text(encoding='utf-8')
    return wt.read_version(text), wt.re.findall(r"\{v:'([\d.]+)',date:'2026-12-27',notes:\['(.*?)'\]\}", text)


def test_an_entry_renumbered_in_a_later_commit_stands_once(repo):
    """As TTM #572 on 12-27: the entry in one commit, its new number in the next, and main moved on meanwhile."""
    base = [('98.74', 'fourth'), ('98.73', 'third')]
    _page(repo.lane, '98.74', ('98.75', 'TTM #572'), *base)
    repo(repo.lane, 'commit', '-qam', 'the row')
    _page(repo.lane, '98.74', ('98.78', 'TTM #572'), *base)
    repo(repo.lane, 'commit', '-qam', 'its number')
    _page(repo.shared, '98.80', ('98.80', 'chart'), *base)
    repo(repo.shared, 'commit', '-qam', 'another lane'), repo(repo.shared, 'push', '-q', 'origin', 'main')
    repo(repo.lane, 'fetch', '-q', 'origin')
    w = str(repo.lane)
    assert wt.rebase_onto_main(w, ['git', '-C', w, 'rebase', 'origin/main']) is None
    wt.realign_version(w)
    assert _entries(repo.lane) == ('98.81', [('98.81', 'TTM #572'), ('98.80', 'chart')] + base)
    assert repo(repo.lane, 'status', '--porcelain') == ''


def test_two_new_entries_with_different_words_both_stay(repo):
    f = repo.lane / 'index.html'
    f.write_text("<<<<<<< HEAD\nconst CHANGELOG=[{v:'2.1',notes:['theirs']},\n=======\n"
                 "const CHANGELOG=[{v:'2.1',notes:['mine']},\n>>>>>>> x\n{v:'2.0',notes:['old']}];\n", encoding='utf-8')
    assert wt.resolve_version_changelog_conflict(str(f))
    assert f.read_text(encoding='utf-8') == ("const CHANGELOG=[{v:'2.1',notes:['mine']},\n{v:'2.1',notes:['theirs']},\n"
                                             "{v:'2.0',notes:['old']}];\n")


def test_drop_names_the_commits_that_are_not_on_main_and_keeps_them(repo):
    (repo.lane / 'alpha.txt').write_text('a2\n')
    repo(repo.lane, 'commit', '-qam', 'three hours of work')
    with pytest.raises(SystemExit) as e:
        wt.cmd_drop('lane')
    assert 'three hours of work' in str(e.value) and '--discard-unshipped' in str(e.value)
    assert repo.lane.is_dir() and repo(repo.shared, 'log', '-1', '--format=%s', 'session/lane') == 'three hours of work'
    repo(repo.lane, 'checkout', '-q', '--detach', 'origin/main')     # only the branch holds the work now
    with pytest.raises(SystemExit):
        wt.cmd_drop('lane')
    wt.cmd_drop('lane', discard_unshipped=True)
    assert not repo.lane.exists() and not repo(repo.shared, 'branch', '--list', 'session/lane')


def test_drop_after_a_ship_goes_through_without_the_switch(repo):
    (repo.lane / 'alpha.txt').write_text('a2\n')
    repo(repo.lane, 'commit', '-qam', 'shipped work')
    repo(repo.lane, 'push', '-q', 'origin', 'HEAD:main')
    wt.cmd_drop('lane')
    assert not repo.lane.exists()


def test_the_score_routine_may_still_throw_its_own_folder_away():
    with open(os.path.join(ROOT, 'tools', 'score_routine.py'), encoding='utf-8') as fh:
        body = fh.read().split('def discard(', 1)[1].split('\ndef ', 1)[0]
    assert "'drop', name, '--discard-unshipped'" in body


def test_the_first_changed_file_of_the_list_keeps_its_whole_name(repo, monkeypatch, capsys):
    (repo.lane / 'alpha.txt').write_text('a2\n')
    repo(repo.lane, 'commit', '-qam', 'new alpha'), repo(repo.lane, 'push', '-q', 'origin', 'HEAD:main')
    repo(repo.shared, 'fetch', '-q', 'origin')
    (repo.shared / 'alpha.txt').write_text('a2\n')                   # the same words, not committed: safe to clear
    monkeypatch.setattr(wt, '_parse_ff_blockers', lambda text: ([], []))      # git's message names nothing
    assert wt._clear_ff_blockers(str(repo.shared))
    assert 'cleared: alpha.txt' in capsys.readouterr().out
