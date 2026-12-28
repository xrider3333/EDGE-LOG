"""The coarse masters (2m-60m): repairing a partial last bar, and when they refresh.

TWO THINGS ARE COVERED, both from the same 2026-09-30 owner GO via MANAGER.

1. REPAIRING A LAST ROW SAVED MID-BUCKET. A resampled master written while the market is
   open stores a bucket built from only the parent bars that had arrived. Nothing ever went
   back for it, so the partial bar was permanent. NOADJ_NQ_15m_RTH carried one from
   2026-06-30 10:45 ET - volume 5,270 against the parent's 16,244, because only 6 of its 15
   one-minute bars existed - and it failed the reproduction check on every run since, which
   correctly refused to append anything. That master stood still for three months.

   The repair must stay narrow: only the LAST row, and only when that row is provably a
   PREFIX of its own bucket. Anything else still stops the run, because a master we cannot
   rebuild from its parent is a master we do not understand.

2. WHEN THE REFRESH RUNS. Once an ET day after 17:25 (just behind the 17:20 refresh and
   push), plus once at runner start. Not every 30 minutes: nothing reads a 30m or 60m bar
   intraday, and rebuilding them each pass would rewrite millions of rows for no reader.
"""
import json
import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import augur_refresh  # noqa: E402
from tools import refresh_resampled_masters as rrm  # noqa: E402


def _parent(n=15, t0=1782830700, step=60):
    """A gap-free run of parent bars whose low keeps falling, so a prefix bucket and the
    full bucket genuinely differ on low, close and volume (as the real one did)."""
    rows = []
    for i in range(n):
        rows.append(dict(time=t0 + i * step, open=100.0 - i * 0.25, high=101.0 - i * 0.2,
                         low=99.0 - i * 0.5, close=100.5 - i * 0.3, volume=1000 + i))
    return pd.DataFrame(rows)


def _bucket_row(seg, t):
    b = rrm._bucket_from(seg)
    return pd.DataFrame([dict(time=t, **b)])


# ------------------------------------------------------------------ 1. the repair

def test_a_last_row_saved_mid_bucket_is_rebuilt_from_the_full_window():
    p = _parent()
    t = int(p["time"].iloc[0])
    existing = _bucket_row(p.iloc[:6], t)                 # saved after only 6 of 15 bars
    full = pd.concat([_bucket_row(p, t), _bucket_row(p, t + 900)], ignore_index=True)
    check = existing.merge(full, on="time", how="left", suffixes=("_old", "_new"))

    repaired, note = rrm.repair_partial_last_row(existing, full, p, check)
    assert repaired is not None, "a provable partial must be repairable"
    assert float(repaired["volume"].iloc[-1]) == pytest.approx(float(p["volume"].sum()))
    assert float(repaired["low"].iloc[-1]) == pytest.approx(float(p["low"].min()))
    assert float(repaired["close"].iloc[-1]) == pytest.approx(float(p["close"].iloc[-1]))


def test_the_repair_says_what_it_did_in_plain_english():
    """It must never be silent - a row rewritten without a word in the report is exactly
    the kind of thing nobody finds again."""
    p = _parent()
    t = int(p["time"].iloc[0])
    existing = _bucket_row(p.iloc[:6], t)
    full = pd.concat([_bucket_row(p, t), _bucket_row(p, t + 900)], ignore_index=True)
    check = existing.merge(full, on="time", how="left", suffixes=("_old", "_new"))
    _, note = rrm.repair_partial_last_row(existing, full, p, check)
    assert "6 of its 15 parent bars" in note
    assert "No earlier row was touched" in note


def test_a_wrong_row_that_is_NOT_a_prefix_is_refused():
    """Corruption must still stop the run. Only a row that looks exactly like an interrupted
    bucket is repairable; anything else means we cannot rebuild this master."""
    p = _parent()
    t = int(p["time"].iloc[0])
    existing = _bucket_row(p.iloc[:6], t)
    existing.loc[0, "high"] = 9999.0                      # not any prefix of this window
    full = pd.concat([_bucket_row(p, t), _bucket_row(p, t + 900)], ignore_index=True)
    check = existing.merge(full, on="time", how="left", suffixes=("_old", "_new"))
    repaired, note = rrm.repair_partial_last_row(existing, full, p, check)
    assert repaired is None and note is None


def test_history_is_never_rewritten_only_the_last_row():
    """If an EARLIER row is also disputed the file is not a mid-bucket save, and the strict
    check must win - repairing the tail would hide the real problem."""
    p = _parent(n=30)
    t0, t1 = int(p["time"].iloc[0]), int(p["time"].iloc[15])
    existing = pd.concat([_bucket_row(p.iloc[:15], t0), _bucket_row(p.iloc[15:21], t1)],
                         ignore_index=True)
    existing.loc[0, "close"] = 1.0                        # an earlier row is wrong too
    full = pd.concat([_bucket_row(p.iloc[:15], t0), _bucket_row(p.iloc[15:], t1),
                      _bucket_row(p.iloc[15:], t1 + 900)], ignore_index=True)
    check = existing.merge(full, on="time", how="left", suffixes=("_old", "_new"))
    assert rrm.repair_partial_last_row(existing, full, p, check)[0] is None


def test_the_real_nq_15m_row_is_the_case_this_was_written_for():
    """The numbers from the live master, so the fixture cannot drift away from the bug.

    The full bucket is read from the 1m parent, not fixed: a parent repair moves it. On
    2026-10-14 the 10:50 bar (a Yahoo zero-volume bar) was replaced from NinjaTrader, so
    the full bucket went 16,244 -> 17,243 in the 1m, 5m and 15m alike."""
    up = os.path.join(ROOT, "augur_uploads", "NOADJ_NQ_15m_RTH.csv")
    if not os.path.exists(up):
        pytest.skip("no NQ 15m master in this checkout")
    m = pd.read_csv(up)
    t0 = 1782830700
    row = m[m["time"] == t0]
    if not len(row):
        pytest.skip("the 2026-06-30 10:45 bucket is not this master's tail any more")
    full = 16244.0
    parent = os.path.join(ROOT, "augur_uploads", "NOADJ_NQ_1m_RTH.csv")
    if os.path.exists(parent):
        p = pd.read_csv(parent, usecols=["time", "volume"])
        full = float(p.loc[(p["time"] >= t0) & (p["time"] < t0 + 900), "volume"].sum())
    assert float(row["volume"].iloc[0]) in (5270.0, full), (
        "either the unrepaired partial or the full bucket of the 1m parent - nothing else")


# --------------------------------------------------------------- 2. when it runs

def test_not_due_before_the_evening_cutoff(tmp_path):
    """Nothing reads a 30m bar intraday, so a midday pass must not rebuild them."""
    st = str(tmp_path / "state.json")
    for t in ("2026-09-30 09:35", "2026-09-30 13:00", "2026-09-30 16:14"):
        assert not augur_refresh.coarse_refresh_due(pd.Timestamp(t, tz="US/Eastern"), st)


def test_due_after_the_cutoff_when_it_has_not_run_today(tmp_path):
    st = str(tmp_path / "state.json")
    assert augur_refresh.coarse_refresh_due(pd.Timestamp("2026-09-30 17:26", tz="US/Eastern"), st)


def test_it_runs_once_a_day_not_once_a_pass(tmp_path):
    """The runner calls the refresh every pass; the second call of the evening must be a
    no-op, or a 30-minute cadence would rewrite millions of rows for no reader."""
    st = str(tmp_path / "state.json")
    evening = pd.Timestamp("2026-09-30 17:30", tz="US/Eastern")
    assert augur_refresh.coarse_refresh_due(evening, st)
    augur_refresh._mark_coarse_done(evening, st)
    assert not augur_refresh.coarse_refresh_due(evening, st)
    assert not augur_refresh.coarse_refresh_due(
        pd.Timestamp("2026-09-30 22:00", tz="US/Eastern"), st)
    # ...but the NEXT evening it is due again
    assert augur_refresh.coarse_refresh_due(
        pd.Timestamp("2026-10-01 17:30", tz="US/Eastern"), st)


def test_an_unreadable_state_file_means_not_run_today(tmp_path):
    """Failing to read the marker must cost one extra refresh, never skip one."""
    bad = tmp_path / "state.json"
    bad.write_text("{not json", encoding="utf-8")
    assert augur_refresh.coarse_refresh_due(
        pd.Timestamp("2026-09-30 17:30", tz="US/Eastern"), str(bad))


def test_the_marker_records_the_ET_day(tmp_path):
    st = str(tmp_path / "state.json")
    augur_refresh._mark_coarse_done(pd.Timestamp("2026-09-30 23:30", tz="US/Eastern"), st)
    assert json.load(open(st, encoding="utf-8"))["last_et_date"] == "2026-09-30"


def test_the_runner_forces_it_at_startup_only(monkeypatch):
    """`force` bypasses the day gate, which is how a freshly restarted fleet stops serving a
    stale coarse master. Every other pass goes through the gate."""
    calls = []
    monkeypatch.setattr(augur_refresh, "coarse_refresh_due", lambda *a, **k: calls.append("gated") or False)
    assert augur_refresh.run_coarse_refresh(force=False) == []
    assert calls == ["gated"], "a normal pass must consult the once-a-day gate"


def test_the_runner_calls_the_coarse_refresh_after_the_yahoo_one():
    """Order matters: the coarse masters are resampled FROM the 1m/5m parents, so refreshing
    them first would bake yesterday's tail into today's 30m bars."""
    src = open(os.path.join(ROOT, "api", "runner.py"), encoding="utf-8").read()
    i_yahoo = src.index("changes = run_auto_refresh()")
    i_coarse = src.index("run_coarse_refresh(force=")
    assert i_yahoo < i_coarse


# ----------------------------------------------- 3. after-close slots (owner 12-17)

def test_after_close_slots_fire_once_each_on_weekdays():
    """16:15 ET and 17:10 ET on a weekday, each once; nothing on a weekend or before the close."""
    T = lambda s: pd.Timestamp(s, tz="US/Eastern")
    assert augur_refresh.after_close_slot_due(T("2026-12-17 16:14")) is None
    k1 = augur_refresh.after_close_slot_due(T("2026-12-17 16:15"))
    assert k1 == ("2026-12-17", (16, 15))
    assert augur_refresh.after_close_slot_due(T("2026-12-17 16:40"), {k1}) is None
    k2 = augur_refresh.after_close_slot_due(T("2026-12-17 17:10"), {k1})
    assert k2 == ("2026-12-17", (17, 10))
    assert augur_refresh.after_close_slot_due(T("2026-12-17 23:00"), {k1, k2}) is None
    assert augur_refresh.after_close_slot_due(T("2026-12-19 16:30")) is None          # Saturday
    assert augur_refresh.after_close_slots_passed(T("2026-12-17 16:30")) == {k1}
    assert augur_refresh.after_close_slots_passed(T("2026-12-17 10:00")) == set()


def test_the_first_after_close_slot_makes_the_coarse_masters_due(tmp_path):
    """The 16:15 ET slot is pointless unless the once-a-day gate is open at 16:15 ET."""
    st = str(tmp_path / "state.json")
    h, m = augur_refresh.AFTER_CLOSE_SLOTS_ET[0]
    assert augur_refresh.coarse_refresh_due(pd.Timestamp("2026-12-17 %02d:%02d" % (h, m), tz="US/Eastern"), st)


def test_a_chain_that_pulled_before_the_slot_does_not_use_up_the_day(tmp_path, monkeypatch):
    """The gate and the marker are judged on the time the PULL started (the runner passes it): a timed pass that pulled
    at 16:05 ET and finished after 16:15 would otherwise leave the 16:15 ET refresh with nothing due."""
    import subprocess
    import types
    T = lambda s: pd.Timestamp(s, tz="US/Eastern")
    st = str(tmp_path / "state.json")
    monkeypatch.setattr(augur_refresh, "_et_now", lambda: T("2026-12-17 16:20"))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    augur_refresh.run_coarse_refresh(force=True, now=T("2026-12-17 16:05"), state_path=st)
    assert augur_refresh.coarse_refresh_due(T("2026-12-17 16:20"), st)
    augur_refresh.run_coarse_refresh(now=T("2026-12-17 16:15"), state_path=st)
    assert not augur_refresh.coarse_refresh_due(T("2026-12-17 16:40"), st)


def test_the_1m_and_5m_are_topped_up_before_the_coarse_masters_are_built(tmp_path, monkeypatch):
    """12-21 and 12-22: the top-up sat only in the adjusted rebuild, after this step. The 2m-60m masters ended in the
    morning, were marked done and stayed like that until the next runner start."""
    import subprocess
    import types
    now, st, calls, rc = pd.Timestamp("2026-12-28 16:15", tz="US/Eastern"), str(tmp_path / "state.json"), [], {"top": 0}

    said = "  A.csv: no Yahoo data\n1 master(s) were NOT written:\n   A.csv - no Yahoo data\nDone."

    def run(cmd, **k):
        name = os.path.basename(cmd[1])
        calls.append(" ".join([name] + [c for c in cmd[2:] if c != "--apply"]))
        if rc["top"] == "hang" and "yahoo" in name:
            raise subprocess.TimeoutExpired(cmd, 900)
        return types.SimpleNamespace(returncode=rc["top"] if "yahoo" in name else 0, stdout=said if "yahoo" in name else "", stderr="")
    monkeypatch.setattr(subprocess, "run", run)
    top, build, twins = "refresh_noadj_yahoo.py", "refresh_resampled_masters.py", "build_adjusted_masters.py"
    adj = dict(now=now, state_path=str(tmp_path / "adj.json"), force=True)
    for bad in (1, "hang"):                       # parents not topped up: built anyway, but not the day's refresh
        rc["top"] = bad
        lines = augur_refresh.run_coarse_refresh(now=now, state_path=st)
        assert "FAILED" in lines[0] and "top-up" in lines[0] and ("  A.csv - no Yahoo data" in lines) == (bad == 1)
        assert augur_refresh.coarse_refresh_due(now, st)
        augur_refresh.run_adjusted_refresh(**adj)
        assert calls[-1] == twins                 # it tries the top-up again
    augur_refresh._mark_coarse_done(pd.Timestamp("2026-12-27 16:20", tz="US/Eastern"), st)
    rc["top"] = 0
    calls.clear()
    assert augur_refresh.run_coarse_refresh(now=now, state_path=st) == []
    augur_refresh.run_adjusted_refresh(**adj)
    assert calls == [top, build, twins + " --no-refresh"]      # one top-up a pass
    assert not augur_refresh.coarse_refresh_due(now, st)
    monkeypatch.setattr(augur_refresh, "_TOPPED_UP", [augur_refresh.time.time() - 3600])
    augur_refresh.run_adjusted_refresh(**adj)
    assert calls[-1] == twins                     # an hour later: again


def test_a_bar_held_back_by_the_top_up_is_said_even_when_it_ends_well(monkeypatch):
    """12-09, 12-10 and 12-14: the contract-switch guard held NQ 5m, exit code 0, and nothing was said."""
    import subprocess
    import types
    said = {"rc": 0, "out": "  NQ_5m.csv: REFUSED an in-bar contract switch. 26,487 to 26,766\n    held back 2026-12-14 onwards"}
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: types.SimpleNamespace(returncode=said["rc"], stdout=said["out"], stderr=""))
    assert augur_refresh._top_up_parents() == (0, ["NQ_5m.csv: REFUSED an in-bar contract switch. 26,487 to 26,766"])
    said.update(rc=1, out="yfinance not installed: No module named 'yfinance'")
    rc, lines = augur_refresh._top_up_parents()
    assert rc == 1 and "FAILED" in lines[0] and "yfinance not installed" in lines[-1]


def test_the_after_close_watch_fires_once_retries_when_busy_and_survives_an_error(monkeypatch):
    """12-18: the slot check sat on the main loop behind the paper end-of-day pass and came 52 min late."""
    T = pd.Timestamp("2026-12-18 16:15", tz="US/Eastern")
    monkeypatch.setattr(augur_refresh, "_et_now", lambda: T)
    answers = [RuntimeError("boom"), False, True, True]
    calls, pushed, fired = [], [], set()

    def start(tag):
        calls.append(tag)
        r = answers.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    augur_refresh.after_close_watch(start, fired, lambda: pushed.append(1), log=lambda *_: None,
                                    sleep=lambda s: None, passes=6)
    assert calls == ["after-close"] * 3            # error, busy, started - then nothing more to fire
    assert fired == {("2026-12-18", (16, 15))} and pushed == [1]


def test_the_runner_watches_the_slots_outside_its_main_loop():
    src = open(os.path.join(ROOT, "api", "runner.py"), encoding="utf-8").read()
    assert "target=after_close_watch" in src
    assert "after_close_slot_due(" not in src


def test_adjusted_twins_are_rebuilt_when_a_later_pass_finished_the_coarse_masters(tmp_path):
    """12-18: pass 1 failed on NQ 2m, the twins were built from old parents and marked done; pass 2 fixed the parents."""
    T = lambda s: pd.Timestamp(s, tz="US/Eastern")
    co, ad = str(tmp_path / "c.json"), str(tmp_path / "a.json")
    now = T("2026-12-18 17:30")
    augur_refresh._mark_coarse_done(T("2026-12-18 17:07"), ad)
    assert not augur_refresh.adjusted_refresh_due(now, ad, co)         # no coarse marker: nothing newer
    augur_refresh._mark_coarse_done(T("2026-12-18 17:07"), co)
    assert not augur_refresh.adjusted_refresh_due(now, ad, co)         # same pass: done
    augur_refresh._mark_coarse_done(T("2026-12-18 17:21"), co)
    assert augur_refresh.adjusted_refresh_due(now, ad, co)
    augur_refresh._mark_coarse_done(T("2026-12-18 17:21"), ad)
    assert not augur_refresh.adjusted_refresh_due(now, ad, co)


@pytest.mark.parametrize("rc, out, want", [
    (0, "  A.csv: +5 bars -> 9 total\n  B.csv: REFUSED an in-bar contract switch. 2026-12-14\nDone.",
     ["B.csv: REFUSED an in-bar contract switch. 2026-12-14"]),
    (0, "  A.csv: +5 bars -> 9 total\nDone.", []),
    (1, "yfinance not installed: No module named 'yfinance'\n", ["FAILED", "yfinance not installed: No module named 'yfinance'"]),
])
def test_the_top_up_passes_on_a_refused_switch_and_a_missing_yfinance(monkeypatch, rc, out, want):
    import subprocess
    import types
    monkeypatch.setattr(augur_refresh, "_TOPPED_UP", [0.0])
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=rc, stdout=out, stderr=""))
    code, lines = augur_refresh._top_up_parents()
    assert code == rc and len(lines) == len(want)
    assert lines == want if rc == 0 else ("FAILED" in lines[0] and lines[-1].strip() == want[-1])
