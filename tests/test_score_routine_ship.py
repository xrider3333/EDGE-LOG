"""The score routine ships with --fast and must recognise what both kinds of ship print.

12-19: the full ship is stopped by a page gate that has nothing to do with scores, so ten scored
trades were never published. The switch to --fast only works if its 'pushed' line is understood.
"""
import os
import re

from tools import score_routine as sr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(name):
    with open(os.path.join(ROOT, 'tools', name), encoding='utf-8') as f:
        return f.read()


def test_pushed_line_of_both_ships_is_recognised():
    assert sr.PUSHED.search('x\npushed: 1a2b3c4d EOD scores')
    assert sr.PUSHED.search('x\npushed (verified on main): 1a2b3c4d EOD scores')
    assert not sr.PUSHED.search('FAST: push rejected (main moved) - again')
    assert not sr.PUSHED.search('paper render gate FAILED - not pushing')


def test_fast_ship_still_prints_the_line_the_routine_looks_for():
    line = re.search(r"safe_print\('(pushed \(verified on main\): )' \+ head\)", _src('wt.py'))
    assert line and sr.PUSHED.search(line.group(1))


def test_the_routine_ships_fast_without_a_post_push_run():
    s = _src('score_routine.py')
    assert "'ship', name, '--fast'" in s and "'EDGELOG_NO_POST_PUSH': '1'" in s
    assert "os.environ.get('EDGELOG_NO_POST_PUSH') == '1'" in _src('wt.py')
