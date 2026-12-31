"""BOOKS card, books 30 to 50 without ENGU-Q #335 (12-24, question 18). booksCardHtml:
1. the chip "ENGU-Q provisional" stands only beside a book that still lists an ENGU-Q leg. Its old [A] rows keep the word
   "provisional" in their label for good, so the label alone would keep the chip after the leg has left.
2. once the leg has left, the comparison rows WITH ENGU-Q (variant C_with_ENGUQ_for_comparison) are drawn in "details", and the
   old [A] rows say that they hold it.
While a book still lists the leg the card stays as it was, so the page may ship before or after the book file changes.
The page's own function runs in headless Chrome on a made-up book table: with the leg, without it, and a book that never had it."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from tools import webull_board_probe as wbp


def _row(variant, sizing, roc, label=''):
    return {'variant': variant, 'sizing': sizing, 'k': 0.6, 'limit_pct': 30, 'verdict': 'inside', 'label': label,
            'wf_roc_pct_yr': roc, 'wf_dd_pct': 23.9, 'lb_roc_pct': 1, 'lb_dd_pct': 2, 'fwd_roc_pct_yr': 3, 'fwd_dd_pct': 4}


def _legs(*ids):
    return [{'id': i, 'name': i, 'weight': 1, 'share_pct': 50, 'instrument': 'NQ'} for i in ids]


A = _row('A_as_published', 'Fixed position', 11.1, 'Book 30 [A] as published, ENGU-Q provisional, tape fill pending')
WITH = {'row': '30', 'legs': _legs('ORB546', 'ENGUQ335'), 'sizings': [
    _row('B_rule_applied', 'Fixed position', 22.2), A, _row('C_rule_applied_no_ENGUQ', 'Fixed position', 33.3),
    _row('C_with_ENGUQ_for_comparison', '1% risk rule', 55.5)]}
WITHOUT = {'row': '30', 'legs': _legs('ORB546'), 'sizings': [
    _row('B_rule_applied', 'Fixed position', 33.3), A, _row('C_with_ENGUQ_for_comparison', 'Fixed position', 44.4)]}
NEVER = {'row': '25', 'legs': _legs('ORB546'), 'sizings': [
    _row('B_rule_applied', 'Fixed position', 22.2), _row('A_as_published', 'Fixed position', 11.1, 'Book 25 [A] as published')]}
SETTLED = {'row': '30', 'legs': _legs('ORB546', 'ENGUQ335'), 'sizings': [_row('B_rule_applied', 'Fixed position', 22.2)]}


def _js():
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()

    def cut(a, b, start=0):
        i = s.index('\n' + a, start) + 1
        return s[i:s.index('\n' + b, i)]
    # the card takes its names from the page's own helpers, so they come along: run numbers and shown names, then the leg names
    return '\n'.join([
        'let runHistory=[],metaStrats=[],APREF={};',
        cut('const PAPER_LEG_PARAMS=', ''),
        cut('window.cfgCellReal=', ''),
        cut('window.MISC_NAMES=', '// a chart line switched off is remembered'),
        cut('function _famText(t)', 'function '),
        cut('const BOOKS_GATES=', '// ONE renderer for NT8 PAPER'),
        cut('const BKA_CHAMP_CELL=', 'function bkaLegLabel(id)'),
        cut('function bkaLegLabel(id)', ''),
        cut('function bkaInBookOn(id){', 'function bkaLeg(id){'),       # a leg's Webull replacement line (board 456), asked by bkaLeg
        cut('function bkaLeg(id){', ''),
        cut('function booksCardHtml(QE){', 'function booksWrite(')])


@pytest.fixture(scope='module')
def cards():
    chrome = wbp.find_chrome()
    if not chrome:
        pytest.skip('Chrome not installed')
    html = ('<!DOCTYPE html><html><body><pre id="o"></pre><script>' + _js() + ';var S=' + json.dumps([WITH, WITHOUT, NEVER, SETTLED])
            + ';document.getElementById("o").textContent="RES:"+btoa(unescape(encodeURIComponent(JSON.stringify(S.map(b=>{'
            + 'window._bookLegs={books:{"30_nogold_ml":b}};return booksCardHtml(null);})))))+":END";</script></body></html>')
    d = tempfile.mkdtemp(prefix='bookcard_')
    try:
        p = os.path.join(d, 't.html')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(html)
        out = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox',
                              '--user-data-dir=' + os.path.join(d, 'prof'), '--dump-dom', 'file:///' + p.replace(os.sep, '/')],
                             capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120).stdout
    finally:
        shutil.rmtree(d, ignore_errors=True)
    m = re.search(r'RES:(\S*?):END', out or '')
    assert m, 'the page function gave no card: ' + (out or '')[-300:]
    import base64
    return json.loads(base64.b64decode(m.group(1)).decode('utf-8'))


def test_chip_only_while_the_book_lists_enguq(cards):
    with_leg, without_leg, never, settled = cards
    assert 'ENGU-Q provisional' in with_leg
    for c in (without_leg, never, settled):
        assert 'ENGU-Q provisional' not in c
    assert '<b>Book 30</b>' in with_leg and '<b>Book 30</b>' in without_leg


def test_after_the_leg_has_left_details_show_the_rows_with_it(cards):
    head, details = cards[1].split('<summary>details</summary>')
    assert '[C] with ENGU-Q, orders of its live program, for comparison' in details and '44.4%' in details
    assert '44.4%' not in head and '33.3%' in head
    assert '[A] as published, with ENGU-Q<' in details
    assert '[C] without ENGU-Q' not in details


def test_card_stays_as_it_was_while_the_leg_is_listed_or_was_never_there(cards):
    with_leg, _, never, _ = cards
    assert '[C] without ENGU-Q' in with_leg and '33.3%' in with_leg
    assert '[C] with ENGU-Q' not in with_leg and '55.5%' not in with_leg
    assert '>[A] as published<' in with_leg and '>[A] as published<' in never
