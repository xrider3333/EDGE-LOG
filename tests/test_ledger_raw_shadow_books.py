"""The paper ledgers' raw shadow books (index.html BKA_RAW_BOOKS, board 319).

A raw one-leg SHADOW book gets its leg one row in the ledgers' one strategy list. These checks pin what keeps that row
harmless: the book is on the publish list, its legs can only ever be SHADOW (no executor leg, so no order can come from
the row), and the page lists them with the main rows - before the ML legs - so they carry no ML tag and no book chip.
"""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from api import books_toggle as bt

sys.path.insert(0, os.path.join(ROOT, "tools"))
import book_asif_series as asif  # noqa: E402
import book_legs_publish as pub  # noqa: E402

BOOK_TABLE = r"C:/EdgeLog/manager/open_board/book_legs.json"


def _html():
    return open(os.path.join(ROOT, "index.html"), encoding="utf-8").read().replace("\r\n", "\n")


def _raw_books():
    m = re.search(r"\nconst BKA_RAW_BOOKS=\[([^\]]*)\];", _html())
    assert m, "BKA_RAW_BOOKS not in index.html"
    return re.findall(r"'([^']+)'", m.group(1))


def test_raw_books_are_named_and_published():
    keys = _raw_books()
    assert keys and len(keys) == len(set(keys))
    assert keys == ["616_nopick", "616", "556_raw", "562", "561", "524", "511"]      # the judged no-pick row first, then its comparison; #524 left the books 12-30 (board 442); PICK6 #511 last (board 327)
    for k in keys:
        assert k in pub.SHADOW_BOOKS, "%s is not on the publish list (tools/book_legs_publish.py SHADOW_BOOKS)" % k
        # the ML shadow books have their own rule on the page (the _keel / _gate / _hybrid key); a raw book is none of them
        assert not re.search(r"^\d+_(keel|gate|hybrid)$", k, re.I), k


def test_panel_lists_raw_book_legs_with_the_main_rows():
    html = _html()
    fn = re.search(r"\nfunction bkaPanelBooks\(B\)\{(.*?)\n  return out;\}", html, re.S)
    assert fn, "bkaPanelBooks not found"
    body = fn.group(1)
    assert "const out={chips:[],ml:[],raw:[]};" in body
    assert "BKA_RAW_BOOKS.forEach(k=>{if(has(k))out.raw.push(k);});" in body      # 'has' also drops a gold book
    raw = "(PB.raw||[]).forEach(k=>{(B.books[k].legs||[]).forEach(l=>{const id=String((l&&l.id)||'');if(!id||firstLeg[id])return;firstLeg[id]=l;mainIds.push(id);});});"
    assert html.count(raw) == 1
    # main rows, and before the ML legs: a leg a raw book and an ML book both hold is one row, without the ML tag
    ml = html.index("  PB.ml.forEach(k=>{(B.books[k].legs||[]).forEach(")
    chips = html.index("  PB.chips.forEach(c=>{(B.books[c.key].legs||[]).forEach(")
    assert chips < html.index(raw) < ml


def test_raw_book_legs_are_shadow_only_and_have_an_as_if_spec():
    if not os.path.exists(BOOK_TABLE):
        pytest.skip("book_legs.json not on this machine")
    books = json.load(open(BOOK_TABLE, encoding="utf-8"))["books"]
    for k in _raw_books():
        if k not in books:
            continue                      # not in this machine's table: the page then lists nothing for it
        legs = books[k]["legs"]
        assert len(legs) == 1, "%s: a raw shadow book is one leg" % k
        for leg in legs:
            c = bt.BOOK_LEG_CLASS[leg["id"]]
            # 'grey' = NQ futures with no QQQ executor (#524): even less than SHADOW, never an order
            assert (c["cls"], c["max"]) in (("shadow", "SHADOW"), ("grey", "OFF")) and c["exec_leg"] is None, (k, leg["id"], c)
            assert leg["id"] in asif.LEG_SPECS, "%s has no as-if spec (tools/book_asif_series.py LEG_SPECS)" % leg["id"]


def test_no_pick_night_fade_is_its_own_file_and_shadow_only():
    spec = asif.LEG_SPECS["NIGHTFADE_nopick"]
    assert spec["strategy"] == "MISC_NIGHTFADE_1_1.py" and spec["params"] == {"entry_min": 360} and spec["size_is_share"] is True
    assert spec["run"] == 616                                       # market and cost come from run #616; no run of its own
    assert os.path.exists(os.path.join(ROOT, "augur_strategies", spec["strategy"]))
    c = bt.BOOK_LEG_CLASS["NIGHTFADE_nopick"]
    assert c["cls"] == "shadow" and c["max"] == "SHADOW" and c["exec_leg"] is None
    assert "616_nopick" in pub.SHADOW_BOOKS
    html = _html()
    # its row reads 'NIGHT FADE #<run number shown> no-pick', not a second row of that run ending in 'raw'
    assert "\nconst BKA_NOPICK={NIGHTFADE_nopick:616};" in html
    assert "if(Object.prototype.hasOwnProperty.call(BKA_NOPICK,id)){" in html and "label:fam0+' #'+runShown(run0)+' no-pick'" in html


def test_night_fade_616_is_the_champion_as_if():
    spec = asif.LEG_SPECS["NIGHTFADE616"]
    assert spec["run"] == 616
    c = bt.BOOK_LEG_CLASS["NIGHTFADE616"]
    assert c["exec_leg"] is None and c["cls"] == "shadow"
