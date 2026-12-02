"""Readers of strategy trade tuples must survive extra fields.

WHY (2026-12-02). Board 202 (11-30: dfd7ab7a NOISE, ccbcad59 ENGU-Q, ed754d9a ORB) widened the trade
tuples from 5 fields to 6-7 (exit px, entry-stop distance; log only). Every reader that unpacked
`(entry_bar, exit_bar, pnl, side, entry_px)` straight from a tuple broke: the QQQ paper blotter
(tools/qqq_paper.run_leg) failed every sync from 11-30 evening and the runner republished the stale
last-good blotter for two days. cloud_signal was fixed in 6481fc49; this pins the rest.

  T1  qqq_paper.run_leg books the same blotter rows from 5-, 6- and 7-field tuples.
  T2  no tools/ or api/ reader unpacks a raw trade tuple into exactly five names again.
"""
import os
import re
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _arrays(n=40):
    idx = pd.date_range("2026-11-02 09:30", periods=n, freq="5min", tz="America/New_York")
    close = np.linspace(500.0, 510.0, n)
    return {"index": idx, "open": close.copy(), "high": close + 0.5, "low": close - 0.5, "close": close,
            "volume": np.full(n, 1000.0), "day_id": np.zeros(n, dtype=np.int64),
            "meta": {"instrument": "QQQ", "source": "yahoo_rth", "name": "test"}}


BASE = [(3, 9, 1.25, 1, 501.0), (12, 20, -0.75, -1, 503.5), (25, 39, 2.0, 1, 506.0)]


@pytest.mark.parametrize("extra", [(), (507.0,), (507.0, 1.5)])
def test_qqq_paper_run_leg_reads_first_five_fields(monkeypatch, extra):
    import tools.qqq_paper as qp
    wide = [t + extra for t in BASE]
    monkeypatch.setattr(qp, "engine_run_backtest", lambda *a, **k: {"trades": list(wide)})
    cfg = {"strategy": "X.py", "params": {}, "gap_skip": False, "gate": None}
    rows, meta = qp.run_leg("LEG", cfg, _arrays())
    assert meta["raw_trades"] == 3 and len(rows) == 3
    monkeypatch.setattr(qp, "engine_run_backtest", lambda *a, **k: {"trades": list(BASE)})
    ref, _ = qp.run_leg("LEG", cfg, _arrays())
    assert rows == ref
    assert [r["side"] for r in rows] == ["long", "short", "long"]
    assert rows[1]["exit_px"] == round(503.5 + (-0.75) * -1, 4)
    assert rows[-1]["still_open_at_data_end"] is True


# A tuple unpacked into exactly five names, straight from a trade list / trade variable, with no slice.
_FOR5 = re.compile(r"for\s+\(?\s*\w+\s*,\s*\w+\s*,\s*\w+\s*,\s*\w+\s*,\s*\w+\s*\)?\s+in\s+"
                   r"(?!\(tuple\(t\)\[:5\])[^\n]*\btrades?\w*\b")
_EQ5 = re.compile(r"^\s*\(?\w+\s*,\s*\w+\s*,\s*\w+\s*,\s*\w+\s*,\s*\w+\s*\)?\s*=\s*(t|tr|trade)\s*$", re.M)
# readers whose 5 names are NOT a strategy trade tuple (signal rows: entry_ts, exit_ts, side, entry_px, exit_px)
_NOT_TRADE_TUPLES = {"api/cloud_signal_stream.py"}


def _py_files():
    for top in ("tools", "api"):
        for dp, dn, fn in os.walk(os.path.join(ROOT, top)):
            dn[:] = [d for d in dn if d not in ("data", "__pycache__")]
            for f in fn:
                if f.endswith(".py"):
                    yield os.path.join(dp, f)


def test_no_reader_unpacks_a_trade_tuple_into_five_names():
    bad = []
    for p in _py_files():
        rel = os.path.relpath(p, ROOT).replace("\\", "/")
        if rel in _NOT_TRADE_TUPLES:
            continue
        try:
            src = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        for rx in (_FOR5, _EQ5):
            for m in rx.finditer(src):
                line = src.count("\n", 0, m.start()) + 1
                text = m.group(0).strip()
                if "ts" in text.split(" in ")[0] and "entry_ts" in text:
                    continue                      # timestamp signal rows, not trade tuples
                bad.append("%s:%d  %s" % (rel, line, text[:110]))
    assert not bad, "read tuple(t)[:5] - board 202 tuples carry 6-7 fields:\n" + "\n".join(bad)
