"""board 258: one stored config id per row of a run (tools/config_ids.py) and the page reads only the stored id."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import config_ids as C  # noqa: E402


def _blk(net, dd, n=100):
    return {'total_pnl': net, 'max_drawdown': -dd, 'num_trades': n}


def _doc():
    cands = [{'params': {'a': 1}, 'is_pnl': 50, 'wf_rng': _blk(100, 10), 'equity': {'final': 500}, 'crowned': True},
             {'params': {'a': 2}, 'is_pnl': 40, 'wf_rng': _blk(300, 10)}]
    hyb = {'model': 'logistic', 'wf_rng': _blk(200, 10, 50)}
    gv = {'wf_range': ['2016-01-01', '2016-12-31'], 'ungated_wf': _blk(100, 20, 100), 'ungated_pre': {'total_pnl': 500},
          'candidates': [{'model': 'logistic', 'threshold': 0.5, 'wf_rng': _blk(150, 10)}],
          'tilts': [], 'hybrids': [hyb], 'keel': {'version': 'v12', 'wf_rng': _blk(50, 100)}}
    pts = [{'a': 2, 'pnl': 40}, {'a': 1, 'pnl': 50}, {'a': 3, 'pnl': 10}]
    return {'id': 999, 'multiplier': 20, 'selection': {'candidates': cands}, 'gate_validate': gv, 'points': pts}


def test_rank_unique_and_ordered():
    st = C.stamp(_doc())
    ks = sorted(r['k'] for r in st['rows'])
    assert ks == list(range(1, len(st['rows']) + 1))        # one id per row, no gaps, no repeats
    assert st['basis'] == 'wf_rng' and st['n_ranked'] == 7   # 2 raw + 1 gate + 3 hybrid sizes + 1 keel
    by = {(r['kind'], r['i']): r for r in st['rows']}
    assert by[('raw', 1)]['k'] == 1                           # best ROC30
    assert by[('keel', 0)]['k'] == 7                          # worst ROC30
    # HR / HD share the one-lot hybrid's ROC30 (scaled copies) and break the tie by net, higher net first
    h = sorted((by[(k, 0)] for k in ('hr', 'hybrid', 'hd')), key=lambda r: r['k'])
    assert h[0]['roc30'] == h[1]['roc30'] == h[2]['roc30']
    assert [x['net'] for x in h] == sorted((x['net'] for x in h), reverse=True)


def test_grid_only_has_no_id():
    st = C.stamp(_doc())
    assert st['grid'] == {'1': 3, '2': 1, '3': None} or st['grid']['3'] is None
    assert st['n_grid_only'] == 1


def test_history_maps_old_labels():
    d = _doc()
    st = C.stamp(d)
    h = C.history_entry(d, st)['map']
    assert h['999.2 raw'] == '999.%d' % [r for r in st['rows'] if r['kind'] == 'raw' and r['i'] == 1][0]['k']


def test_page_reads_stored_ids_only():
    html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    assert "'config_ids'" in html.split('const RUN_CFG_FIELDS=')[1].split('];')[0]
    mtx = html.split('const _mtxCfgId=')[1].split('let _mtxDocNow')[0]
    assert 'cfgStoredId' in mtx and 'cfgMlCell' not in mtx and 'cfgSetOfParams' not in mtx
    assert re.search(r'^const PAPER_CFG_IDS=\{.*\};\r?$', html, flags=re.M)


def test_paper_keel_leg_maps_to_keel_row():
    html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    import json
    m = json.loads(re.search(r'^const PAPER_CFG_IDS=(\{.*\});\r?$', html, flags=re.M).group(1))
    if '382' in m:   # NOISE_382 = the keel on set 2 -> the keel row's id, not the raw set's
        assert m['382'].get('keel') and m['382'].get('base') == 2
