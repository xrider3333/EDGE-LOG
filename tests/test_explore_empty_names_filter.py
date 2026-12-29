"""EXPLORE's empty board names the control that empties it (owner 2026-12-27; found by tools/chart_sweep/labels.py)."""
import json
import os
import subprocess

import pytest

HTML = open(os.path.join(os.path.dirname(__file__), '..', 'index.html'), encoding='utf-8').read()


def _node():
    pw = pytest.importorskip('playwright')
    exe = os.path.join(os.path.dirname(pw.__file__), 'driver', 'node.exe' if os.name == 'nt' else 'node')
    if not os.path.exists(exe):
        pytest.skip('no node beside playwright')
    return exe


def _say(filt, none=False, cols=(), out=5):
    a = HTML.index('const _reEmptyNote=()=>{')
    src = HTML[a:HTML.index("+'</div>';};", a) + len("+'</div>';};")]
    js = ("const _reShown=0,_reTotal=5,_reFamGone='',_reScopeOut=0,_reScopeNm='ALL',_reSOnNm='DISCOVERED',_reNoDate=[],_reHideBk=false,_reEsc=x=>x,"
          "_reFiltOut=%d,_reFilt=%s,_reFamNone=%s,_reColFKeys=%s,_reColDef={pf:{nm:'PF'}},_reFacets=[{k:'fam',cap:'STRATEGY TYPE'},{k:'study',cap:'STUDY'}];"
          "%s;console.log(_reEmptyNote());" % (out, json.dumps(filt), json.dumps(none), json.dumps(list(cols)), src))
    r = subprocess.run([_node(), '-e', js], capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert not r.returncode, r.stderr[:500]
    return r.stdout


def test_nothing_picked_names_strategy():
    assert 'nothing is picked on STRATEGY' in _say({'fam': ['~none']}, none=True)


def test_each_filter_in_force_is_named():
    t = _say({'fam': ['ORB'], 'study': ['x']}, cols=['pf'])
    assert 'held back by STRATEGY and STUDY and the column filter PF' in t


def test_no_named_filter_keeps_the_old_words():
    assert '5 are held back by the filters.' in _say({})
