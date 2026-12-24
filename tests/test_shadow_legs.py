"""tests/test_shadow_legs.py -- the Webull paper book's SHADOW LEGS (OWNER DECISION 2026-09-28,
via MANAGER): ENGU-Q #335 moved off the live book, NOISE #422 plain / + KEEL v12 fixed tilts /
+ KEEL v12 learned, and the DIP #424 pair, all logging would-be trades from the box's own bars
into <home>/cloud_signal/shadow/ -- no orders, no effect on the live legs. ENGU-Q is a TRACKER
again by OWNER DECISION 2026-10-09 ~20:20 MST (MANAGER #113), after a few hours back on
CROWN_LEGS in code that day (never deployed). DIP #424 at a fixed 1.245x joins the LIVE legs as
DIP_424 from 2026-10-13 (OWNER GO 2026-10-10, MANAGER #115) while its shadow pair stays.

COVERS:
  1. The dicts: CROWN_LEGS is ORB_R6 + NOISE_382 + DIP_424 exactly; SHADOW_LEGS is ENGUQ_335
     first, the three #422 keys, then the DIP #424 pair (2026-10-09), none colliding with a live
     key; ENGUQ_335 is a shadow leg with its phantom-safe cfg unchanged and NO live_since (the
     live DIP_424 is the one leg carrying one).
  2. The live step's events, state.json and signals.csv are byte-identical with and without
     the shadow run beside it (emitted_at -- the wall clock -- aside), over one synthetic
     session with every real leg (the live DIP_424 shares its probe memo with the shadow DIP
     pair, and that changes nothing either way).
  3. Shadow events land ONLY in the shadow store; the live store gains no shadow row, no
     shadow leg state and no heartbeat from the shadow run.
  4. api/qqq_exec.py's engine reader consumes the live ledger only -- a shadow ENGU-Q ENTRY
     is never read -- and the live step writes no ENGUQ_335 row and never fetches 1m itself,
     with the box's stale legs.ENGUQ_335 record (pre-09-28, an exit "owed") left untouched in
     the LIVE state.json: unused, never an EXIT.
  5. No ntfy push from a shadow leg: run_shadow_step on a cloud host, fetch tick, NOISE_422_KEEL
     with no state, a stale/missing everything -- nothing sent.
  6. Fetch discipline: on a fetch tick of cloud_signal_thread, 5m and 1m are each fetched
     exactly once (5m by the live step, 1m by the shadow run); the shadow run is skipped on a
     non-fetch tick; a failing shadow run never breaks the live tick, and logs rate-limited.
  7. api/cloud_signal_stream.py stays live-legs-only.
  8. tools/keel_live_state.py's nightly default builds the learned legs only (NOISE_382, then
     the shadow NOISE_422_KEEL and DIP_424K -- not DIP_424F's constant size).
  9. tools/shadow_legs_report.py's arithmetic, and tools/pull_box_ledgers.py copies the
     shadow store.
The three #422 variants' sizes on a synthetic series: tests/test_noise_422_shadow.py.
"""
import csv
import datetime
import json
import os
import sys
import threading
import types

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
TESTS = os.path.dirname(os.path.abspath(__file__))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import api.cloud_signal as cs                       # noqa: E402
from api import cloud_signal_stream as css          # noqa: E402
from api import qqq_exec as qe                      # noqa: E402
from api.paper import ENGUQ_335                     # noqa: E402
import test_noise_422_shadow as T422               # noqa: E402  (synthetic 5m series + KEEL state)
import tools.keel_live_state as kls                 # noqa: E402
import tools.pull_box_ledgers as pbl                # noqa: E402
import tools.shadow_legs_report as rpt              # noqa: E402

QUIET = lambda *a, **k: None   # noqa: E731
SHADOW_KEYS = ["ENGUQ_335",                      # first: a tracker again, 2026-10-09 (MANAGER #113)
               "NOISE_422_PLAIN", "NOISE_422_FIXED", "NOISE_422_KEEL",
               "DIP_424K", "DIP_424F"]          # DIP #424 appended 2026-10-09 (MANAGER #108)
LIVE_KEYS = ["ORB_R6", "NOISE_382", "NOISE_555", "NOISE_545",
             "DIP_424"]                          # live from 2026-10-13 (MANAGER #115)


# ── 1. the dicts ─────────────────────────────────────────────────────────────────────────
def test_live_and_shadow_leg_sets():
    assert list(cs.CROWN_LEGS) == LIVE_KEYS
    assert list(cs.SHADOW_LEGS) == SHADOW_KEYS
    assert not set(cs.CROWN_LEGS) & set(cs.SHADOW_LEGS), "a trade id carries the leg key"
    assert all(cfg.get("shadow") is True for cfg in cs.SHADOW_LEGS.values())
    assert not any(cfg.get("shadow") for cfg in cs.CROWN_LEGS.values())
    # ENGUQ_335 (1m) is the only leg on a timeframe no live leg reads: the shadow run fetches it
    assert cs.shadow_only_timeframes() == ["1m"]


def test_enguq_335_is_a_tracker_with_its_phantom_safe_cfg_unchanged():
    """OWNER DECISION 2026-10-09 ~20:20 MST (MANAGER #113): a no-order shadow leg, first of them,
    key for key the cfg it had live (and as a shadow leg 2026-09-28..10-09) plus "shadow" --
    phantom_safe kept, no eod_flat / decide_at_close / keel, and NO live_since (the box's shadow
    state for this key must simply continue: tests/test_cloud_signal_live_since.py)."""
    assert "ENGUQ_335" not in cs.CROWN_LEGS
    assert list(cs.SHADOW_LEGS)[0] == "ENGUQ_335"
    leg = cs.SHADOW_LEGS["ENGUQ_335"]
    assert leg["strategy"] == "ENGUQ_1M_ETH_R2_1_0.py" and leg["timeframe"] == "1m"
    assert leg["params"] == dict(ENGUQ_335, phantom_safe=True)
    assert leg["params"]["phantom_safe"] is True
    assert leg["max_entry_age_sec"] == 11 * 60
    assert leg["warmup_sessions"] == cs.DEFAULT_WARMUP_SESSIONS
    assert "caveat" in leg and "keel" not in leg and not leg.get("decide_at_close")
    assert not leg.get("eod_flat") and leg["shadow"] is True
    assert "live_since" not in leg and not hasattr(cs, "ENGUQ_LIVE_SINCE")
    assert set(leg) == {"strategy", "timeframe", "params", "max_entry_age_sec",
                        "warmup_sessions", "caveat", "shadow"}
    assert qe.ENGINE_LEG_MAP["ENGUQ_335"] == "ENGUQ", "kept so an old live row still resolves"
    carrying = {k: cfg["live_since"] for k, cfg in list(cs.CROWN_LEGS.items())
                + list(cs.SHADOW_LEGS.items()) if cfg.get("live_since")}
    assert carrying == {"DIP_424": "2026-10-12"}, "only the live DIP leg carries live_since"


def test_shadow_paths_share_the_bars_and_nothing_else(tmp_path):
    live = cs._paths(home=str(tmp_path))
    sp = cs.shadow_paths(live)
    assert sp["ohlc_dir"] == live["ohlc_dir"] and sp["home"] == live["home"]
    for k in ("state_dir", "signals_path", "state_path", "heartbeat_path"):
        assert sp[k] != live[k] and sp[k].startswith(os.path.join(live["state_dir"], "shadow")), k


# ── a home with synthetic 5m (all sessions) and 1m (the last few) bars ───────────────────
def _synthetic_1m(days, seed=11, price=700.0):
    rng = np.random.RandomState(seed)
    rows, p = [], price
    for d in days:
        start = pd.Timestamp(f"{d} 09:30:00", tz=cs.TZ)
        for b in range(390):
            o = p
            c = p + rng.normal(0, 0.08)
            h, l = max(o, c) + abs(rng.normal(0, 0.03)), min(o, c) - abs(rng.normal(0, 0.03))
            rows.append((int((start + pd.Timedelta(minutes=b)).tz_convert("UTC").timestamp()),
                         o, h, l, c, 1000.0))
            p = c
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])


def _synthetic_1d(n_before=440, seed=13):
    """QQQ_1d.csv rows (epoch schema, stamped 00:00 ET like yfinance's) for the DIP #424 legs,
    which need >= trend_len + 30 = 430 daily sessions: `n_before` real sessions BEFORE the 5m
    tape as a gentle random walk, then every session of the tape up to the day before its
    last, each 5m session aggregated exactly (so the 5m/1d scale check reads 0 bp) -- a
    calendar session the tape skips (a half day) repeats the previous close."""
    import datetime as _dtm
    from api import market_calendar as mc
    first, last = T422._DAYS[0], T422._DAYS[-2]
    before, d = [], first - _dtm.timedelta(days=1)
    while len(before) < n_before:
        if mc.is_session(d):
            before.append(d)
        d -= _dtm.timedelta(days=1)
    rng = np.random.RandomState(seed)
    ep = T422._EPOCH
    day = pd.to_datetime(ep["time"], unit="s", utc=True).dt.tz_convert(cs.TZ).dt.date
    agg = {d: (g["open"].iloc[0], g["high"].max(), g["low"].min(), g["close"].iloc[-1])
           for d, g in ep.groupby(day, sort=True)}
    rows, c = [], float(ep["open"].iloc[0]) * 0.8

    def stamp(d):
        return int(pd.Timestamp(d.isoformat(), tz=cs.TZ).tz_convert("UTC").timestamp())
    for d in before[::-1]:
        o = c * (1 + rng.normal(0, 0.003))
        c = o * (1 + rng.normal(0.0005, 0.009))
        rows.append((stamp(d), o, max(o, c) * 1.003, min(o, c) * 0.997, c, 1e6))
    d = first
    while d <= last:
        if d in agg:
            rows.append((stamp(d),) + tuple(float(x) for x in agg[d]) + (1e6,))
            c = float(agg[d][3])
        elif mc.is_session(d):
            rows.append((stamp(d), c, c, c, c, 1e6))
        d += _dtm.timedelta(days=1)
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])


def _make_home(root):
    paths = cs._paths(home=str(root))
    os.makedirs(paths["ohlc_dir"], exist_ok=True)
    T422._EPOCH.to_csv(os.path.join(paths["ohlc_dir"], "QQQ_5m.csv"), index=False)
    _synthetic_1m(T422._DAYS[-4:]).to_csv(os.path.join(paths["ohlc_dir"], "QQQ_1m.csv"), index=False)
    # the DIP #424 legs' daily history (2026-10-09): without it they never SEED (not ready)
    _synthetic_1d().to_csv(os.path.join(paths["ohlc_dir"], "QQQ_1d.csv"), index=False)
    return paths


def _live_legs(home):
    """The SHIPPED live legs, NOISE_382's KEEL pointed at this test home (no state there --
    it scores 1.0, and fetch here is patched so no push can be sent). DIP_424 as shipped but
    with its live_since moved to the synthetic tape's first session (its shipped 2026-10-13 is
    also a date gate, and the tape ends 2026-09-25): it reads the synthetic QQQ_1d.csv
    _make_home writes and SEEDs like its shadow pair."""
    return {"ORB_R6": dict(cs.CROWN_LEGS["ORB_R6"]),
            "NOISE_382": dict(cs.CROWN_LEGS["NOISE_382"],
                              keel=dict(version="v12", **cs.keel_paths("NOISE_382", "v12", home=home))),
            "NOISE_555": dict(cs.CROWN_LEGS["NOISE_555"],
                              keel=dict(version="v12", **cs.keel_paths("NOISE_555", "v12", home=home))),
            "NOISE_545": dict(cs.CROWN_LEGS["NOISE_545"],
                              keel=dict(version="v12", **cs.keel_paths("NOISE_545", "v12", home=home))),
            "DIP_424": dict(cs.CROWN_LEGS["DIP_424"], live_since=str(T422._DAYS[0]))}


def _shadow_legs(home):
    """The SHIPPED shadow legs, NOISE_422_KEEL on a real fitted state in this test home and
    ENGU-Q on a 3-session window (the synthetic 1m tape is short)."""
    legs = {k: dict(v) for k, v in cs.SHADOW_LEGS.items()}
    legs["NOISE_422_KEEL"]["keel"] = T422._write_keel_state(home)
    legs["ENGUQ_335"]["warmup_sessions"] = 3
    return legs


@pytest.fixture
def offline(monkeypatch):
    """No network anywhere: fetch_and_merge reads the on-disk cache back (as a fetch that
    merged nothing new would) and counts calls per timeframe; every real fetcher raises."""
    calls = []

    def fake_fetch(tf, paths=None, log=print):
        calls.append(tf)
        return cs.historical_bars(tf, paths), "webull", True

    def boom(*a, **k):
        raise AssertionError("network touched")
    monkeypatch.setattr(cs, "fetch_and_merge", fake_fetch)
    monkeypatch.setattr(cs, "_fetch_webull", boom)
    monkeypatch.setattr(cs.qp, "_fetch_yf", boom)
    monkeypatch.setattr(cs, "_fetch_yf_daily", boom)
    monkeypatch.setattr(cs, "_maybe_refresh_daily_cache", lambda *a, **k: None)
    return calls


def _ticks(n=30):
    yield pd.Timestamp(f"{T422._DAYS[-2]} 17:00", tz=cs.TZ).to_pydatetime()
    for b in range(1, n + 1):
        yield (pd.Timestamp(f"{T422._DAYS[-1]} 09:30", tz=cs.TZ)
               + pd.Timedelta(minutes=5 * b, seconds=10)).to_pydatetime()


def _strip_clock(events):
    return [{k: v for k, v in e.items() if k != "emitted_at"} for e in events]


def _ledger_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _drive(root, with_shadow):
    paths = _make_home(root)
    home = paths["home"]
    live, shadow = _live_legs(home), _shadow_legs(home)
    live_events, shadow_events = [], []
    for now in _ticks():
        live_events += cs.step(now=now, legs=live, paths=paths, fetch=True)
        if with_shadow:
            shadow_events += cs.run_shadow_step(now=now, fetch=True, live_legs=live,
                                                shadow_legs=shadow, live_paths=paths, log=QUIET)
    return paths, live_events, shadow_events


# ── 2 + 3. byte-identical live outputs; shadow rows only in the shadow store ─────────────
def test_live_step_is_byte_identical_with_and_without_the_shadow_run(tmp_path, offline):
    a_paths, a_live, a_shadow = _drive(tmp_path / "with", with_shadow=True)
    n_calls_with = len(offline)
    b_paths, b_live, _ = _drive(tmp_path / "without", with_shadow=False)

    assert a_live and _strip_clock(a_live) == _strip_clock(b_live)
    with open(a_paths["state_path"], "rb") as fa, open(b_paths["state_path"], "rb") as fb:
        assert fa.read() == fb.read(), "live state.json must not change by one byte"
    rows_a, rows_b = _ledger_rows(a_paths["signals_path"]), _ledger_rows(b_paths["signals_path"])
    assert _strip_clock(rows_a) == _strip_clock(rows_b)

    # 3. the shadow run wrote ONLY the shadow store
    assert {r["leg"] for r in rows_a} == set(LIVE_KEYS)
    assert set(json.load(open(a_paths["state_path"], encoding="utf-8"))["legs"]) == set(LIVE_KEYS)
    assert not os.path.exists(a_paths["heartbeat_path"]), "the shadow run never writes the live heartbeat"
    sp = cs.shadow_paths(a_paths)
    shadow_rows = _ledger_rows(sp["signals_path"])
    assert {r["leg"] for r in shadow_rows} == set(SHADOW_KEYS), "every shadow leg at least SEEDs"
    assert set(json.load(open(sp["state_path"], encoding="utf-8"))["legs"]) == set(SHADOW_KEYS)
    hb = json.load(open(sp["heartbeat_path"], encoding="utf-8"))
    assert hb["ok"] is True and "shadow event(s)" in hb["note"]
    assert [r for r in shadow_rows if r["event"] == "ENTRY"], "the #422 legs trade the session"
    assert all(r["bar_source"] == "webull" for r in shadow_rows if r["event"] != "SEED")
    assert len(a_shadow) == len(shadow_rows), "run_shadow_step returns what it wrote"
    # fetch discipline inside the drive: the live step fetched 5m, the shadow run 1m only
    assert n_calls_with == 2 * len(list(_ticks()))
    assert offline[:n_calls_with].count("1m") == offline[:n_calls_with].count("5m")


# ── 4. qqq_exec reads the live ledger only; ENGU-Q writes no live row ────────────────────
def test_qqq_exec_reader_ignores_the_shadow_ledger(tmp_path, monkeypatch):
    """An ENGUQ_335 row in the SHADOW ledger (a tracker's would-be trade) never becomes an
    order, though ENGUQ_335 still maps to an exec leg -- the reader opens the live ledger only."""
    live = cs._paths(home=str(tmp_path))
    monkeypatch.setattr(cs, "DEFAULT_PATHS", live)
    now = pd.Timestamp("2026-09-29 10:00:30", tz=cs.TZ).to_pydatetime()
    row = {"emitted_at": now.isoformat(), "event": "ENTRY", "side": "long",
           "ref_time": "2026-09-29T10:00:00-04:00", "ref_price": 700.0, "shares": 10,
           "size": 1.0, "bar_source": "webull"}
    cs._append_signals([dict(row, leg="ORB_R6", trade_id="ORB_R6-20260929T140000Z-L")], live)
    sp = cs.shadow_paths()
    assert sp["state_dir"].startswith(str(tmp_path))
    cs._append_signals([dict(row, leg="ENGUQ_335", trade_id="ENGUQ_335-20260929T140000Z-L"),
                        dict(row, leg="NOISE_422_KEEL", trade_id="NOISE_422_KEEL-20260929T140000Z-L")],
                       sp)
    state = {"engine_cursor": 0}
    got = qe._consume_engine_signals(state, {}, now.replace(tzinfo=None), log=QUIET)
    assert [e["leg"] for e in got] == ["ORB_R6"]
    assert state["engine_cursor"] == 1, "the cursor counts the LIVE ledger's rows only"
    # the reader's only ledger path is the live one
    assert qe._cs_module().DEFAULT_PATHS["signals_path"] == live["signals_path"] != sp["signals_path"]


# legs.ENGUQ_335 as the box's LIVE state.json still holds it (from before 2026-09-28): the 09-28
# 12:32 long with its exit "owed" (exit_emitted False) -- the record a live ENGU-Q would have
# turned into a stale EXIT. A tracker leaves it unused.
_BOX_LIVE_ENGUQ = {
    "trades": {"ENGUQ_335-20260928T163200Z-L": {
        "entry_time": "2026-09-28T12:32:00-04:00", "side": "long", "entry_px": 738.0295,
        "shares": 135, "exit_emitted": False, "exit_time": None, "exit_px": None,
        "skipped": None, "size": 1.0, "keel_size": ""}},
    "seeded": True, "key_format": cs.TRADE_KEY_FORMAT,
    "last_bar_epoch": int(pd.Timestamp("2026-09-28 15:59", tz=cs.TZ).tz_convert("UTC").timestamp()),
    "asof": "2026-09-28T15:59:00-04:00"}


def test_live_step_writes_no_enguq_row(tmp_path, offline):
    """ENGUQ_335 is off CROWN_LEGS (a tracker, 2026-10-09 ~20:20 MST): the SHIPPED live step
    (ORB_R6, NOISE_382 and, from 2026-10-13, DIP_424 -- its live_since is also a date gate, so
    on this synthetic tape, which ends 2026-09-25, it does nothing and writes no state)
    (default legs) never emits an ENGU-Q row, however much 1m history sits in the cache, and
    never fetches 1m itself -- also on the EOD SETTLE step (post_close). The box's stale
    legs.ENGUQ_335 record in the LIVE state.json is never read, changed or acted on: no EXIT
    for its owed 09-28 exit."""
    paths = _make_home(tmp_path)
    os.makedirs(paths["state_dir"], exist_ok=True)
    with open(paths["state_path"], "w", encoding="utf-8") as f:
        json.dump({"legs": {"ENGUQ_335": _BOX_LIVE_ENGUQ}}, f)
    events = []
    for now in _ticks(6):
        events += cs.step(now=now, paths=paths, fetch=True)
    close = pd.Timestamp(f"{T422._DAYS[-1]} 16:00:35", tz=cs.TZ).to_pydatetime()
    events += cs.step(now=close, paths=paths, fetch=True, post_close=True)
    assert events and {e["leg"] for e in events} <= set(LIVE_KEYS)
    rows = _ledger_rows(paths["signals_path"])
    assert rows and not [r for r in rows if r["leg"].startswith("ENGUQ")], "no ENGU-Q row in the LIVE ledger"
    legs = json.load(open(paths["state_path"], encoding="utf-8"))["legs"]
    assert legs["ENGUQ_335"] == _BOX_LIVE_ENGUQ, "the stale live record is simply unused"
    assert str(T422._DAYS[-1]) < cs.DIP_424_LIVE_SINCE
    assert set(legs) == {"ENGUQ_335"} | (set(LIVE_KEYS) - {"DIP_424"}), \
        "DIP_424 is idle before its live_since (no state at all)"
    assert set(offline) == {"5m"}


# ── 5. no push from a shadow leg ─────────────────────────────────────────────────────────
def test_no_push_from_shadow_legs_even_with_keel_state_missing_on_a_cloud_host(tmp_path, offline,
                                                                            monkeypatch):
    sent = []
    monkeypatch.setattr(cs, "_keel_ntfy_push", lambda msg, title, log=print: sent.append(msg))
    monkeypatch.setattr(cs, "_is_cloud_host", lambda: True)
    monkeypatch.setenv("NTFY_TOPIC", "never-used-in-tests")
    paths = _make_home(tmp_path)
    shadow = {k: dict(v) for k, v in cs.SHADOW_LEGS.items()}
    # NOISE_422_KEEL with NO state (the first session after deploy), in this test home
    shadow["NOISE_422_KEEL"]["keel"] = dict(version="v12", **cs.keel_paths("NOISE_422_KEEL", "v12",
                                                                           home=paths["home"]))
    shadow["ENGUQ_335"]["warmup_sessions"] = 3
    seen_fetch = []
    real_step = cs.step

    def spy_step(*a, **k):
        seen_fetch.append(k.get("fetch"))
        return real_step(*a, **k)
    monkeypatch.setattr(cs, "step", spy_step)
    events = []
    for now in _ticks(12):
        events += cs.run_shadow_step(now=now, fetch=True, live_legs=_live_legs(paths["home"]),
                                     shadow_legs=shadow, live_paths=paths, log=QUIET)
    assert seen_fetch and set(seen_fetch) == {False}, "the shadow step never fetches"
    keel_entries = [e for e in events if e["leg"] == "NOISE_422_KEEL" and e["event"] == "ENTRY"]
    # KEEL FIXED-TILT FALLBACK (2026-10-11): no state -> v12's fixed tilts alone (was 1.0)
    assert keel_entries and all(e["keel_size"] == e["keel_fixed_size"]
                                and e["keel_branch"] == "fallback-fixed" for e in keel_entries)
    assert sent == []
    st = json.load(open(cs.shadow_paths(paths)["state_path"], encoding="utf-8"))
    assert "keel_alerts" not in st and not any("keel_alert" in v for v in st["legs"].values())
    # and _push_allowed itself: a shadow cfg is never allowed, a live one only live+cloud
    assert cs._push_allowed({"shadow": True}, True) is False
    assert cs._push_allowed({}, True) is True and cs._push_allowed({}, False) is False


# ── 6. the thread: fetch once per timeframe, shadow on fetch ticks only, never raises ────
def _stub_strategy():
    mod = types.ModuleType("shadow_test_stub")
    mod.DEFAULT_PARAMS = {}
    mod.run_backtest = lambda *a, return_trades=False, **k: {"trades": [], "num_trades": 0,
                                                              "total_pnl": 0.0}
    return mod


def _run_thread(tmp_path, monkeypatch, iterations, clock):
    """cloud_signal_thread for `iterations` loop passes with stub legs (live 5m; shadow 5m +
    1m), a counting fetch, and `clock()` as the wall clock the fetch throttle reads."""
    paths = _make_home(tmp_path)
    monkeypatch.setattr(cs, "DEFAULT_PATHS", paths)
    stub = _stub_strategy()
    monkeypatch.setattr(cs, "CROWN_LEGS", {"LIVE5": {"strategy": stub, "timeframe": "5m", "params": {}}})
    monkeypatch.setattr(cs, "SHADOW_LEGS", {
        "SH5": {"strategy": stub, "timeframe": "5m", "params": {}, "shadow": True},
        "SH1": {"strategy": stub, "timeframe": "1m", "params": {}, "shadow": True}})
    monkeypatch.setattr(cs, "log_history_windows", lambda *a, **k: None)
    # One fixed ordinary moment, never the real clock: past 13:00 ET on the half day of 2026-12-24 the thread rightly
    # stopped stepping and nothing was fetched; in the last seconds before a 5m close it holds its fetch as well.
    fixed = pd.Timestamp("2026-09-29 10:03:00", tz=cs.TZ).to_pydatetime()

    class FixedDT(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)
    monkeypatch.setattr(cs, "_dt", types.SimpleNamespace(
        datetime=FixedDT, timedelta=datetime.timedelta, time=datetime.time, date=datetime.date))
    monkeypatch.setattr(cs._time, "time", clock)
    stop = threading.Event()
    left = [iterations]

    def fake_sleep(seconds):
        left[0] -= 1
        if left[0] <= 0:
            stop.set()
    monkeypatch.setattr(cs._time, "sleep", fake_sleep)
    logs = []
    cs.cloud_signal_thread(stop=stop, log=logs.append)
    return paths, logs


def test_thread_fetches_5m_and_1m_exactly_once_per_fetch_tick(tmp_path, offline, monkeypatch):
    shadow_calls = []
    real = cs.run_shadow_step
    monkeypatch.setattr(cs, "run_shadow_step",
                        lambda **k: shadow_calls.append(k.get("fetch")) or real(**k))
    t = [1000.0]
    paths, logs = _run_thread(tmp_path, monkeypatch, 1, lambda: t[0])
    assert sorted(offline) == ["1m", "5m"], offline
    assert shadow_calls == [True]
    hb = json.load(open(paths["heartbeat_path"], encoding="utf-8"))
    assert hb["ok"] is True
    assert json.load(open(cs.shadow_paths(paths)["heartbeat_path"], encoding="utf-8"))["ok"] is True


def test_thread_skips_the_shadow_run_on_a_non_fetch_tick(tmp_path, offline, monkeypatch):
    shadow_calls = []
    monkeypatch.setattr(cs, "run_shadow_step", lambda **k: shadow_calls.append(1) or [])
    # a frozen clock: the second pass is inside THREAD_STEP_SEC of the first -> fetch=False
    paths, _logs = _run_thread(tmp_path, monkeypatch, 2, lambda: 5000.0)
    assert offline == ["5m"], "one fetch tick, then a fast tick with no fetch"
    assert shadow_calls == [1]


def test_a_failing_shadow_run_never_breaks_the_live_tick_and_logs_rate_limited(tmp_path, offline,
                                                                              monkeypatch):
    def boom(**k):
        raise RuntimeError("synthetic shadow failure")
    monkeypatch.setattr(cs, "run_shadow_step", boom)
    monkeypatch.setattr(cs, "_SHADOW_ERR", {"last_logged": 0.0, "suppressed": 0})
    t = [10_000.0]

    def clock():
        t[0] += 31.0           # every pass is a fetch tick
        return t[0]
    paths, logs = _run_thread(tmp_path, monkeypatch, 3, clock)
    hb = json.load(open(paths["heartbeat_path"], encoding="utf-8"))
    assert hb["ok"] is True, "the live heartbeat stays ok"
    fails = [m for m in logs if "shadow step failed" in m]
    assert len(fails) == 1, fails              # 3 failures, one line (rate limit)
    assert cs._SHADOW_ERR["suppressed"] == 2
    sh = json.load(open(cs.shadow_paths(paths)["heartbeat_path"], encoding="utf-8"))
    assert sh["ok"] is False and "synthetic shadow failure" in sh["note"]


# ── 7. the stream module stays live-only ─────────────────────────────────────────────────
def test_stream_wrapper_steps_the_live_legs_only(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(cs, "step", lambda **k: seen.append(k.get("legs")) or [])
    now = pd.Timestamp("2026-09-29 10:03:00", tz=cs.TZ).to_pydatetime()   # outside the window
    css.run_stream_aware_step(now=now, fetch=False, paths=cs._paths(home=str(tmp_path)), log=QUIET)
    assert seen and set(seen[0]) == set(cs.CROWN_LEGS)
    assert not set(seen[0]) & set(cs.SHADOW_LEGS)


# ── 8. the nightly KEEL build ────────────────────────────────────────────────────────────
def test_keel_live_state_builds_the_learned_legs_only():
    assert [l["leg_key"] for l in kls.resolve_legs()] == ["NOISE_382", "NOISE_555", "NOISE_545", "NOISE_422_KEEL", "DIP_424K"]


# ── 9. the report tool and the backup copy ──────────────────────────────────────────────
def _rows(leg, trades):
    out = []
    for i, (side, e_px, x_px, size, keel) in enumerate(trades):
        tid = f"{leg}-20260929T14{i:02d}00Z-{'L' if side == 'long' else 'S'}"
        base = {"leg": leg, "side": side, "shares": 10, "trade_id": tid, "bar_source": "webull",
                "size": size, "keel_size": "" if keel is None else keel}
        out.append(dict(base, event="ENTRY", ref_time=f"2026-09-29T10:{i:02d}:00-04:00",
                        ref_price=e_px, emitted_at="x", reason=""))
        if x_px is not None:
            out.append(dict(base, event="EXIT", ref_time=f"2026-09-29T11:{i:02d}:00-04:00",
                            ref_price=x_px, emitted_at="x", reason="strategy_exit"))
    return out


def test_shadow_legs_report_numbers(tmp_path, capsys):
    live = cs._paths(home=str(tmp_path))
    sp = cs.shadow_paths(live)
    cs._append_signals([{"leg": "NOISE_382", "event": "SEED"}]
                       + _rows("NOISE_382", [("long", 700.0, 701.0, 2.0, 0.5),     # +20 (plain +40)
                                             ("short", 700.0, 702.0, 1.0, 1.0)]),  # -20
                       live)
    cs._append_signals(_rows("NOISE_422_FIXED", [("long", 700.0, 700.5, 2.5, 1.5),    # +12.5
                                                 ("long", 700.0, 699.0, 1.0, 1.0),     # -10
                                                 ("short", 700.0, None, 1.0, 1.0)])    # open
                       + _rows("ENGUQ_335", [("short", 700.0, 699.0, 1.0, None)]), sp)   # +10
    rep = rpt.build_report(str(tmp_path))
    L = rep["legs"]
    assert L["NOISE_382 (live primary)"] == {"trades": 2, "open": 0, "net_usd": 0.0, "win_rate": 0.5,
                                             "largest_win_usd": 20.0, "largest_loss_usd": -20.0,
                                             "avg_size": 1.5, "seeded": 0}
    assert L[rpt.PRIMARY_PLAIN]["net_usd"] == 20.0     # 1 x 10 x 4.0 - 20: KEEL divided back out
    f = L["NOISE_422_FIXED"]
    assert (f["trades"], f["open"], f["net_usd"]) == (2, 1, 2.5)
    assert f["largest_win_usd"] == 12.5 and f["largest_loss_usd"] == -10.0
    assert L["ENGUQ_335"]["net_usd"] == 10.0 and L["NOISE_422_PLAIN"]["trades"] == 0
    assert list(L)[2:] == SHADOW_KEYS, "every shadow leg, in SHADOW_LEGS order (ENGU-Q first)"
    assert rep["keel"]["NOISE_422_KEEL"]["data_through"] is None
    assert rpt.main(["--home", str(tmp_path)]) == 0
    assert "NOISE_422_FIXED" in capsys.readouterr().out


def test_shadow_legs_report_pairs_dip_slots_and_prices_the_fractional_size(tmp_path):
    """DIP #424: three mechanisms entered on ONE 09:30 bar are three trades (paired by their
    slot ids), one still open; DIP_424F's 1.245 is priced exactly (base 10 x 1.245)."""
    from api import trade_id as tid
    sp = cs.shadow_paths(cs._paths(home=str(tmp_path)))
    t_in = "2026-10-08T09:30:00-04:00"
    rows = []
    for slot, x_px in (("RSI", 702.0), ("DBL", 699.0), ("PB", None)):
        i = tid.make("DIP_424F", t_in, "long", slot=slot)
        base = {"leg": "DIP_424F", "side": "long", "shares": 142, "trade_id": i,
                "bar_source": "webull", "size": "1.245", "keel_size": "1.245", "emitted_at": "x"}
        rows.append(dict(base, event="ENTRY", ref_time=t_in, ref_price=700.0,
                         reason=f"slot={slot}; decided at the 2026-10-07 close"))
        if x_px is not None:
            rows.append(dict(base, event="EXIT", ref_time="2026-10-09T09:30:00-04:00",
                             ref_price=x_px, reason=f"strategy_exit; slot={slot}"))
    cs._append_signals(rows, sp)
    rep = rpt.build_report(str(tmp_path))
    d = rep["legs"]["DIP_424F"]
    assert (d["trades"], d["open"], d["seeded"]) == (2, 1, 0)
    assert d["net_usd"] == 12.45 and d["avg_size"] == 1.245
    assert (d["largest_win_usd"], d["largest_loss_usd"]) == (24.9, -12.45)
    assert rep["legs"]["DIP_424K"]["trades"] == 0, "every shadow leg is listed, traded or not"
    assert list(rep["legs"])[-2:] == ["DIP_424K", "DIP_424F"]
    assert set(rep["keel"]) == {"NOISE_382", "NOISE_555", "NOISE_545", "NOISE_422_KEEL", "DIP_424K"}


def test_read_rows_missing_file_is_empty_unless_strict(tmp_path):
    """The report reads a missing ledger as no rows; qqq_exec's shadow_trades block asks for
    strict=True so it can say the ledger could not be read."""
    missing = str(tmp_path / "nope" / "signals.csv")
    assert rpt.read_rows(missing) == []
    with pytest.raises(OSError):
        rpt.read_rows(missing, strict=True)
    os.makedirs(tmp_path / "adir")
    assert rpt.read_rows(str(tmp_path / "adir")) == []
    with pytest.raises(OSError):
        rpt.read_rows(str(tmp_path / "adir"), strict=True)


def test_pull_box_ledgers_copies_the_shadow_store_and_the_new_keel_summary():
    for rel in ("cloud_signal/shadow/signals.csv", "cloud_signal/shadow/state.json",
                "cloud_signal/shadow/heartbeat.json",
                "cloud_signal/keel/NOISE_422_KEEL_v12_summary.json",
                "cloud_signal/keel/NOISE_382_v12_summary.json", "cloud_signal/signals.csv",
                "cloud_signal/keel/DIP_424K_v12_summary.json"):
        assert rel in pbl.FILES, rel
    # every learned KEEL leg's summary is backed up and read by the report
    learned = [l["leg_key"] for l in kls.resolve_legs()]
    assert list(rpt.KEEL_SUMMARY_LEGS) == learned
    assert all(f"cloud_signal/keel/{k}_v12_summary.json" in pbl.FILES for k in learned)


def test_qqq_exec_still_knows_enguq_s_bar_width_for_old_rows():
    """ENGUQ_335 is off CROWN_LEGS (a tracker), but an old ENGUQ order row keeps its after-close
    latency (and a leftover ENGUQ lot could still be marked): the timeframe lookup falls back to
    SHADOW_LEGS. NOISE and ORB still resolve to their live keys."""
    assert qe._engine_key_for_leg("ENGUQ", cs) == "ENGUQ_335"
    assert qe._leg_timeframe_seconds("ENGUQ") == 60
    assert qe._engine_leg_cfg(cs, "ENGUQ_335") is cs.SHADOW_LEGS["ENGUQ_335"]
    assert qe._engine_leg_cfg(cs, "NOISE_382") is cs.CROWN_LEGS["NOISE_382"]
    assert qe._engine_leg_cfg(cs, None) is None
    assert qe._leg_timeframe_seconds("NOISE") == qe._leg_timeframe_seconds("ORB") == 300
