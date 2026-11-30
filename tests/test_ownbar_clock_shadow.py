"""board 203 clock-close SHADOW: api/ownbar.fold_clock_bar, the streamer's shadow record and
tools/ownbar_clock_gate.compare. Shadow only - nothing here feeds a decision."""
import importlib.util
import json
import os
import types

import api.ownbar as ob
from api import webull_stream as ws

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = 1796067600  # a 5m boundary (bar start)


def _m(px, vol=100.0):
    return {"open": px, "high": px + 0.05, "low": px - 0.05, "close": px, "volume": vol}


FULL = {B + 60 * k: _m(600.0 + k) for k in range(5)}


def test_alive_folds_the_five_minutes():
    bar, why = ob.fold_clock_bar(FULL, B, B + 300.3, B + 299.9, True, B - 1000)
    assert why == "ok" and bar["open"] == 600.0 and bar["close"] == 604.0
    assert bar["high"] == 604.05 and bar["low"] == 599.95 and bar["volume"] == 500.0


def test_quiet_minute_is_carried_flat():
    m = dict(FULL)
    del m[B + 240]                       # no print in the 5th minute, stream alive (quotes)
    bar, why = ob.fold_clock_bar(m, B, B + 300.3, B + 300.1, True, B - 1000)
    assert why == "ok" and bar["close"] == 603.0 and bar["volume"] == 400.0


def test_dead_stream_refuses():
    bar, why = ob.fold_clock_bar(FULL, B, B + 300.3, B + 297.0, True, B - 1000)
    assert bar is None and why.startswith("stream dead")
    assert ob.fold_clock_bar(FULL, B, B + 300.3, None, True, B - 1000)[0] is None
    assert ob.fold_clock_bar(FULL, B, B + 300.3, B + 300, False, B - 1000)[1] == "stream not connected"


def test_reconnect_inside_bar_refuses():
    assert ob.fold_clock_bar(FULL, B, B + 300.3, B + 300, True, B + 10)[0] is None


def test_stalled_trade_topic_refuses():
    bar, why = ob.fold_clock_bar(FULL, B, B + 300.3, B + 300.2, True, B - 1000,
                                 last_price=604.0, quote_mid=604.50, quote_spread=0.01)
    assert bar is None and why.startswith("trade topic stalled")
    bar, _ = ob.fold_clock_bar(FULL, B, B + 300.3, B + 300.2, True, B - 1000,
                               last_price=604.0, quote_mid=604.005, quote_spread=0.01)
    assert bar is not None


def test_first_minute_without_print_refuses():
    m = dict(FULL)
    del m[B]
    assert ob.fold_clock_bar(m, B, B + 300.3, B + 300, True, B - 1000)[0] is None


def test_gap_bucket_edges():
    assert ws._ob_gap_bucket(0.1) == ob.gap_bucket(0.1) == "<0.5"
    assert ws._ob_gap_bucket(2.02) == ob.gap_bucket(2.02) == "<3"
    assert ws._ob_gap_bucket(12) == ob.gap_bucket(12) == ">=10"


def test_streamer_shadow_record_written_once_per_bar(tmp_path):
    s = ws.WebullBarStreamer.__new__(ws.WebullBarStreamer)
    import threading
    s._lock = threading.Lock()
    s._last_message_epoch = B + 300.1
    s._last_trade = types.SimpleNamespace(price=604.0)
    s._last_quote = types.SimpleNamespace(bid=603.99, ask=604.01)
    s._gap_hist, s._gap_max, s._symbol_seen = {"<0.5": 3}, 1.2, {"QQQ": 9}
    s._clock_shadow_done = None
    s._client = object()
    s._last_connect_epoch = B - 1000
    s._last_print_wall = B + 299.0
    s.handoff_home = str(tmp_path)
    s.log = lambda *_: None
    s.own_minutes = lambda bs: dict(FULL)
    s._clock_shadow_pass(B + 300.3, B, B + 300, {"ok": False, "reason": "stream stale"})
    s._clock_shadow_pass(B + 300.9, B, B + 300, {"ok": True, "reason": "ok"})
    rows = [json.loads(x) for x in open(ob.clock_shadow_path(str(tmp_path)))]
    assert len(rows) == 1
    r = rows[0]
    assert r["clock_ok"] and not r["own_ok"] and r["print_gaps"] == {"<0.5": 3}
    assert r["symbols_seen"] == {"QQQ": 9} and s._gap_hist == {}


def test_gate_compare_counts_mismatch_and_rescue():
    sp = importlib.util.spec_from_file_location("_gate", os.path.join(ROOT, "tools", "ownbar_clock_gate.py"))
    g = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(g)
    bar = ob.fold_clock_bar(FULL, B, B + 300.3, B + 300, True, B - 1000)[0]
    recs = [{"bar_start": B, "clock_ok": True, "clock_bar": bar, "own_ok": False},
            {"bar_start": B + 300, "clock_ok": True, "clock_bar": dict(bar, close=bar["close"] + 0.05),
             "own_ok": True},
            {"bar_start": B + 600, "clock_ok": False, "clock_reason": "stream dead: x", "own_ok": False}]
    rest = {B: dict(bar), B + 300: dict(bar)}
    days, mism = g.compare(recs, rest)
    s = list(days.values())[0]
    assert s["bars"] == 3 and s["clock_ok"] == 2 and s["rescued"] == 1 and s["mismatch"] == 1
    assert len(mism) == 1 and mism[0]["bar_start"] == B + 300


def test_quiet_tape_fallbacks_do_not_page():
    import api.cloud_signal_stream as css
    q = css._quiet_tape_fallback
    assert q("last 1m bar not confirmed closed (no print at/after the boundary, builder not rolled)")
    assert q("stream stale: last QQQ print 2.02s old (limit 2s)")
    assert not q("stream stale: last QQQ print 6.41s old (limit 2s)")
    assert not q("stream not connected")
    assert not q("no QQQ trade print seen")
    assert not q("stream (re)connected inside this bar -- partial")
