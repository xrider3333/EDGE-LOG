"""Board 267 (owner 12-09): the Book tab leads with the r252e books - ROC %/yr and DD % peak-to-trough, both sizings,
no $ figures (REPORTING.md hard gate). The r252e '_nogold_ml' books must not be folded away as twins of the older books."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _card():
    s = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    a = s.index("function booksCardHtml(QE){")
    return s[a:s.index("\nfunction booksWrite(", a)]


def test_r252e_books_lead_and_raw_twins_fold_into_them():
    c = _card()
    assert "data-bkr252e" in c and "_isR=k=>" in c
    assert "const t=_rSig[_sig(b)]" in c            # a raw twin folds INTO the r252e book
    assert "_restHead" not in c and "_dups" not in c  # the old fold that hid the r252e books is gone


def test_both_sizings_fixed_1pct_first_with_lockbox_and_forward():
    c = _card()
    assert "z.sizing==='Fixed 1% risk'?0:1" in c
    for f in ("wf_roc_pct_yr", "wf_dd_pct", "lb_roc_pct", "lb_dd_pct", "fwd_roc_pct_yr", "fwd_dd_pct"):
        assert f in c


def test_no_dollar_figures_on_the_book_tab():
    c = _card()
    assert "usd_per_year" not in c and "toLocaleString('en-US')" not in c
    assert not re.search(r"'\$'\s*\+", c)


def test_crlf_kept():
    raw = open(os.path.join(ROOT, "index.html"), "rb").read()
    assert raw.count(b"\n") == raw.count(b"\r\n")
