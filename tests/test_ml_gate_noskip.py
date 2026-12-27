"""gate_validate's lockbox label (2026-12-24): a gate that skipped no lockbox trade is the plain
strategy. The RUN PAGE shows "NO TRADE SKIPPED" for it (window.gateLbState in index.html), from the two
stored trade counts alone. New runs also SAVE these words since 2026-12-27 (owner's yes of 12-25); records
stored before that keep their old words, the page shows both the same way."""
import os

import numpy as np
import pandas as pd

import augur_engine.ml_gate as G

LB = "2020-01-21"


def _run(monkeypatch, lb_prob, lb_trades=True):
    """200 trades, one a bar step; losers before the lockbox score low, so the gate earns its keep.
    lb_prob(i, pnl) = the score of lockbox trade i."""
    n = 2400
    idx = pd.date_range("2020-01-01", periods=n, freq="15min")
    c = np.full(n, 1000.0)
    arrays = {"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": np.full(n, 1000.0),
              "day_id": pd.factorize(pd.Series(idx).dt.date)[0].astype("int64"), "index": idx}
    trades = [(int(e), int(e) + 6, 10.0 if k % 3 else -12.0) for k, e in enumerate(range(50, n - 10, 12))]
    door = pd.Timestamp(LB)
    if not lb_trades:
        trades = [t for t in trades if idx[t[0]] < door]
    prob = np.array([(0.9 if p > 0 else 0.1) if idx[e] < door else lb_prob(k, p)
                     for k, (e, _, p) in enumerate(trades)], float)
    monkeypatch.setattr(G, "gate_trades", lambda a, T, **k: {"prob": prob, "summary": {"model_impl": "stub"}})
    return G.gate_validate(arrays, trades, gates=("logistic",), thresholds=(0.5,), min_kept=1,
                           min_keep_frac=0.0, lb_from=LB, keel=False)


def test_the_page_can_tell_a_gate_that_skips_nothing_from_the_two_counts(monkeypatch):
    lb = _run(monkeypatch, lambda k, p: 0.9)["lockbox"]
    assert lb["gated"]["num_trades"] == lb["ungated"]["num_trades"] > 0
    assert lb["gated_rec"] == lb["ungated_rec"]               # a tie, stored as before
    page = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()
    helper = page[page.index("window.gateLbState=function(LB)"):][:700]
    assert "g===u" in helper and "NO TRADE SKIPPED" in helper and "NO LOCKBOX TRADE" in helper
    assert page.count("gateLbState(") >= 7                    # every place that shows the gate's lockbox word


def test_a_new_run_saves_no_trade_skipped(monkeypatch):
    gv = _run(monkeypatch, lambda k, p: 0.9)
    lb = gv["lockbox"]
    assert gv["gate_earns_pre"] and lb["skipped"] == 0 and lb["helped"] is False
    assert gv["verdict"].startswith("NO TRADE SKIPPED") and "HELD" not in gv["verdict"]


def test_a_new_run_without_lockbox_trades_says_so(monkeypatch):
    gv = _run(monkeypatch, lambda k, p: 0.9, lb_trades=False)
    lb = gv["lockbox"]
    assert lb["ungated"]["num_trades"] == lb["gated"]["num_trades"] == 0
    assert lb["skipped"] == 0 and lb["helped"] is False and gv["verdict"].startswith("NO LOCKBOX TRADE")


def test_a_gate_that_skips_losers_still_holds(monkeypatch):
    gv = _run(monkeypatch, lambda k, p: 0.9 if p > 0 else 0.1)
    assert gv["lockbox"]["gated"]["num_trades"] < gv["lockbox"]["ungated"]["num_trades"] and gv["lockbox"]["helped"] is True
    assert gv["verdict"].startswith("LOCKBOX HELD")


def test_a_gate_that_skips_winners_still_fails(monkeypatch):
    gv = _run(monkeypatch, lambda k, p: 0.1 if (p > 0 and k % 2) else 0.9)
    assert gv["lockbox"]["gated"]["num_trades"] < gv["lockbox"]["ungated"]["num_trades"] and gv["lockbox"]["helped"] is False
    assert gv["verdict"].startswith("LOCKBOX FAILED")
