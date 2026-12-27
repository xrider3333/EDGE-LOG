"""Question 25 (owner yes 2026-12-25): the as-if ledger shows TTM at run #572's settings and DISC at each trade's own stop,
and the paper page's book carries the 5-bar TTM leg while the locked nightly `book` line stays on the old one."""
import io
import os
import re
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import augur_engine.book  # noqa: E402,F401  (this tree's engine first: the tool puts the shared checkout on the path)
import book_asif_series as B  # noqa: E402


def _state(levels, field6=None):
    t = (3, 5, -10.0, 1, 100.0) + ((None, field6) if field6 is not None else ())
    idx = np.array(["2026-07-01T10:0%d" % i for i in range(8)], dtype="datetime64[m]")
    st = {"index": idx, "days_idx": idx.astype("datetime64[D]"), "sess_idx": None, "last": 7, "mult": 20.0, "weight": 1.0,
          "sized": [(t, 1.0)], "close": np.full(8, 100.0)}
    st["levels"] = {id(t): levels} if levels else None
    return st


def _row(st):
    return B.trade_rows({"instrument": "NQ", "timeframe": "1m", "cost_pts": 0.783, "strategy": "X.py"}, st)[0]


def test_a_stop_row_gives_the_trade_its_own_risk():
    r = _row(_state({"risk": 34.5, "stop": 65.5}))
    assert (r["stop"], r["risk_pts"], r["risk_usd"], r["risk_src"]) == (65.5, 34.5, 690.0, "stop")


def test_no_stop_row_or_an_empty_one_shows_no_stop():
    for lv in (None, {"risk": None}, {"risk": float("nan")}):
        assert _row(_state(lv))["stop"] is None


def test_field_six_still_wins_over_a_stop_row():
    assert _row(_state({"risk": 34.5}, field6=12.0))["risk_pts"] == 12.0


def test_only_the_two_disc_legs_ask_for_stop_rows():
    assert sorted(k for k, v in B.LEG_SPECS.items() if v.get("ask_stops")) == ["DISC525_hybrid", "DISC559_cut"]


def test_ttm_leg_is_run_572_on_real_contract_prices():
    s = B.LEG_SPECS["TTMx3"]
    assert (s["params_run"], s["source"], s["weight"]) == (572, "db_noadj_rth", 3.0)


def test_page_book_has_the_five_bar_leg_and_the_locked_line_does_not():
    from api import paper as P
    src = io.open(os.path.join(ROOT, "api", "paper.py"), encoding="utf-8").read()
    w = {n: eval(re.search(r"^    %s = (\{[^}]*\})" % n, src, re.M).group(1)) for n in ("_BOOK", "_BOOK_PAGE")}
    assert w["_BOOK_PAGE"] == {"ORB": 1.0, "ENGUQ_335": 1.0, "TTM_299_SSOF2R5": 3.0, "NOISE_422": 1.0}
    assert w["_BOOK"] == {"ORB": 1.0, "ENGUQ_335": 1.0, "TTM_299_SSOF2": 3.0, "NOISE_422": 1.0}
    assert P.TTM_299_SSOF2R5 == dict(kc_mult=1.5, eod_cutoff=5)
