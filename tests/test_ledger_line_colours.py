"""The paper ledgers' chart line colours are FIXED PER LEG (index.html BKA_SLOT_PIN, board 319, 12-20).

Before, the colour slot was dealt over the whole book table's legs in id order, so one new leg (NIGHTFADE616, v97.64)
re-dealt eight other lines. Now each leg id owns its slot: adding a leg changes nobody else. These checks pin that the
24 legs of the table before the Night fade keep exactly the slot the old dealing gave them, that the two Night-fade
rows differ from each other and from the eight lines that had moved, and that the page reads the pin."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK_TABLE = r"C:/EdgeLog/manager/open_board/book_legs.json"
MOVED_IN_9764 = ("NOISE398", "NOISE422", "NOISE561_keel", "NOISE562_keel", "OPUS58c", "ORB314_gate", "ORB421", "TTMx3")
NEW = ("NIGHTFADE616", "NIGHTFADE_nopick")
# followed on WEBULL PAPER only since 12-30 (boards 455, 456; meta/book_asif_x): each owns its slot, nobody else moved
WEBULL_ONLY = {"ORB550_keel": 2, "ORB493_keel": 6, "ORB575_keel": 3, "GAPGO529_keel": 5, "OHABIT563": 1, "WB_ORB234_keel": 4}


def _html():
    return open(os.path.join(ROOT, "index.html"), encoding="utf-8").read().replace("\r\n", "\n")


def _pins():
    m = re.search(r"\nconst BKA_SLOT_PIN=\{(.*?)\};", _html(), re.S)
    assert m, "BKA_SLOT_PIN not in index.html"
    pins = {k: int(v) for k, v in re.findall(r"(\w+):(\d+)", m.group(1))}
    assert len(pins) == len(re.findall(r"\w+:\d+", m.group(1)))          # no id twice
    return pins


def _fnv(s):
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def _old_deal(ids, n=8):
    """index.html bkaColorSlot over a whole universe: sorted ids, hash slot, linear probing, a fresh round every n."""
    out, used, cnt = {}, {}, 0
    for u in sorted(set(ids)):
        if cnt >= n:
            used, cnt = {}, 0
        s = _fnv(u) % n
        while used.get(s):
            s = (s + 1) % n
        used[s] = 1
        cnt += 1
        out[u] = s
    return out


def test_the_24_older_legs_keep_the_slot_the_old_dealing_gave_them():
    pins = _pins()
    old = {k: v for k, v in pins.items() if k not in NEW and k not in WEBULL_ONLY}
    assert len(old) == 24
    assert _old_deal(old) == old              # exactly the colours of the page before v97.64
    assert all(0 <= v < 8 for v in pins.values())
    for k in MOVED_IN_9764:
        assert k in old


def test_night_fade_rows_take_slots_of_their_own():
    pins = _pins()
    moved = {pins[k] for k in MOVED_IN_9764}
    assert pins["NIGHTFADE616"] != pins["NIGHTFADE_nopick"]
    assert pins["NIGHTFADE616"] not in moved and pins["NIGHTFADE_nopick"] not in moved


def test_the_webull_only_lines_have_their_own_slots():
    pins = _pins()
    assert {k: pins.get(k) for k in WEBULL_ONLY} == WEBULL_ONLY
    assert len(set(WEBULL_ONLY.values())) == len(WEBULL_ONLY)          # no two of them alike


def test_the_page_reads_the_pin_and_falls_back_to_the_ids_own_hash():
    html = _html()
    assert html.count("const s=Object.prototype.hasOwnProperty.call(BKA_SLOT_PIN,id)?BKA_SLOT_PIN[id]:bkaColorSlot(id,[]);") == 1
    assert "function bkaColorSlot(id,universe,n){" in html            # the old dealing stays as a pure helper (render probe)
    # nothing else asks for a slot from the whole universe any more
    assert "bkaColorSlot(id,bkaUniverse())" not in html


def test_every_published_leg_has_a_pinned_colour():
    if not os.path.exists(BOOK_TABLE):
        pytest.skip("book_legs.json not on this machine")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import book_legs_publish as pub
    finally:
        sys.path.pop(0)
    books = pub.pick_books(json.load(open(BOOK_TABLE, encoding="utf-8"))["books"])
    ids = {str(l["id"]) for b in books.values() for l in (b.get("legs") or []) if l.get("id")}
    pins = _pins()
    assert ids <= set(pins), "published legs with no fixed colour (add them to BKA_SLOT_PIN): %s" % sorted(ids - set(pins))
