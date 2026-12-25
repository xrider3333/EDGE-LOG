"""BOOKS card, books 30 to 50 without ENGU-Q #335 (12-24, question 18). Two lines of booksCardHtml:
1. the chip "ENGU-Q provisional" stands only beside a book that still lists an ENGU-Q leg. Its old [A] rows keep the word
   "provisional" in their label for good, so the label alone would keep the chip after the leg has left.
2. the comparison rows WITH ENGU-Q (variant C_with_ENGUQ_for_comparison) are drawn in "details", like the rows without it.
The page's own function runs in headless Chrome on a made-up book table, once with the leg and once without it."""
import json
import os
import re
import subprocess
import tempfile

import pytest

from tools import webull_board_probe as wbp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _row(variant, sizing, roc, label=''):
    return {'variant': variant, 'sizing': sizing, 'k': 0.6, 'limit_pct': 30, 'verdict': 'inside', 'label': label,
            'wf_roc_pct_yr': roc, 'wf_dd_pct': 23.9, 'lb_roc_pct': 1, 'lb_dd_pct': 2, 'fwd_roc_pct_yr': 3, 'fwd_dd_pct': 4}


def _legs(*ids):
    return [{'id': i, 'name': i, 'weight': 1, 'share_pct': 50, 'instrument': 'NQ'} for i in ids]


A = _row('A_as_published', 'Fixed position', 11.1, 'Book 30 [A] as published, ENGU-Q provisional, tape fill pending')
WITH = {'row': '30', 'legs': _legs('ORB546', 'ENGUQ335'), 'sizings': [
    _row('B_rule_applied', 'Fixed position', 22.2), A, _row('C_rule_applied_no_ENGUQ', 'Fixed position', 33.3)]}
WITHOUT = {'row': '30', 'legs': _legs('ORB546'), 'sizings': [
    _row('B_rule_applied', 'Fixed position', 33.3), A, _row('C_with_ENGUQ_for_comparison', 'Fixed position', 44.4)]}


def _js():
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    a = s.index('const BOOKS_GATES=')
    b = s.index('// BOOK sidebar (board 113)', a)
    c = s.index('function booksCardHtml(QE){')
    return s[a:b] + '\n' + s[c:s.index('\nfunction booksWrite(', c)]


@pytest.fixture(scope='module')
def cards():
    chrome = wbp.find_chrome()
    if not chrome:
        pytest.skip('Chrome not installed')
    html = ('<!DOCTYPE html><html><body><pre id="o"></pre><script>' + _js() + ';var S=' + json.dumps([WITH, WITHOUT])
            + ';document.getElementById("o").textContent="RES:"+btoa(unescape(encodeURIComponent(JSON.stringify(S.map(b=>{'
            + 'window._bookLegs={books:{"30_nogold_ml":b}};return booksCardHtml(null);})))))+":END";</script></body></html>')
    d = tempfile.mkdtemp(prefix='bookcard_')
    p = os.path.join(d, 't.html')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(html)
    out = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox',
                          '--user-data-dir=' + os.path.join(d, 'prof'), '--dump-dom', 'file:///' + p.replace(os.sep, '/')],
                         capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120).stdout
    m = re.search(r'RES:(\S*?):END', out or '')
    assert m, 'the page function gave no card: ' + (out or '')[-300:]
    import base64
    return json.loads(base64.b64decode(m.group(1)).decode('utf-8'))


def test_chip_only_while_the_book_lists_enguq(cards):
    with_leg, without_leg = cards
    assert 'ENGU-Q provisional' in with_leg
    assert 'ENGU-Q provisional' not in without_leg
    assert '<b>Book 30</b>' in with_leg and '<b>Book 30</b>' in without_leg


def test_comparison_rows_with_enguq_are_drawn_in_details(cards):
    with_leg, without_leg = cards
    head, details = without_leg.split('<summary>details</summary>')
    assert '[C] with ENGU-Q, for comparison' in details and '44.4%' in details
    assert '44.4%' not in head and '33.3%' in head
    assert '[C] without ENGU-Q' not in without_leg
    # the table of today keeps its own comparison row
    assert '[C] without ENGU-Q' in with_leg and '[C] with ENGU-Q, for comparison' not in with_leg
