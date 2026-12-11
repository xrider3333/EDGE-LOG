"""Board 278, the roll check MANAGER asked for alongside the clock check.

The paper (alphaXiv 2610.21846) is about equities and has no roll defect. Ours is the failure
this lane actually hit, logged 2026-12-04 (ROLL-STEP AUDIT): on an unadjusted tape a position
HELD across a contract switch books the switch step as profit, and a switch-day GAP in the bars
silently drops entries. `augur_engine.rolls` already guards the first. The second had no test.

No network, no master file: the roll table is 8.5 kB and the bar series here are synthetic.
"""
import numpy as np
import pandas as pd
import pytest

import augur_engine.rolls as R

ROOT = "NQ"
TF = 60


def _switch():
    """The last switch in the table that is a real contract change with a known instant."""
    sw = [s for s in R.real_switches(ROOT) if s.get("switch_sec")]
    assert sw, "no real NQ switches in the roll table"
    return sw[-1]


# ── half 1: a position held across a switch (already guarded — this pins it) ─────────────

def test_a_trade_held_across_a_switch_is_flagged():
    s = _switch()
    inst = int(s["switch_sec"])
    times = np.arange(inst - 600, inst + 600, TF, dtype="int64")
    held = int(np.searchsorted(times, inst - 300))
    out = int(np.searchsorted(times, inst + 300))
    flags = R.crossing_trades(times, ROOT, TF, [held], [out])
    assert bool(flags[0]), f"a trade open across {s['switch_et']} was not flagged"


def test_a_trade_that_closes_before_the_switch_is_not_flagged():
    """The guard must not cry wolf, or a lane learns to ignore it."""
    s = _switch()
    inst = int(s["switch_sec"])
    times = np.arange(inst - 1200, inst + 600, TF, dtype="int64")
    a = int(np.searchsorted(times, inst - 900))
    b = int(np.searchsorted(times, inst - 600))
    assert not bool(R.crossing_trades(times, ROOT, TF, [a], [b])[0])


def test_every_real_switch_carries_an_instant_and_a_status():
    """A switch with no instant cannot be guarded against at all, and an undeclared status hides
    whether its offset is measured or estimated (the 2026 tail rests on two estimates)."""
    for s in R.real_switches(ROOT):
        assert s.get("switch_sec"), f"switch with no instant: {s}"
        assert s.get("status") in {"exact", "measured", "estimated"}, s


# ── half 2: the switch-day signal gap (the new check) ────────────────────────────────────

def session_bar_counts(times, tf_seconds=TF):
    """Bars per ET session (18:00 ET boundary), for a 24-hour futures series."""
    idx = pd.to_datetime(pd.Series(np.asarray(times, dtype="int64")), unit="s", utc=True) \
            .dt.tz_convert("US/Eastern")
    sess = (idx - pd.Timedelta(hours=18)).dt.date
    return sess.value_counts().sort_index()


def thin_sessions(times, tf_seconds=TF, frac=0.90):
    """Sessions holding less than `frac` of the FULLEST session's bars. A switch day that lands in
    this list is a SIGNAL GAP: the strategy saw fewer bars than it will see live, so entries the
    live system would take are simply missing from the backtest, and nothing in the summary says
    so. This is the half the held-position guard does not cover."""
    c = session_bar_counts(times, tf_seconds)
    if c.empty:
        return []
    # The reference is the fullest session, not the modal one: a detector asked to find holes
    # must not take a holed session as its own yardstick, and over a two-session window the mode
    # is ambiguous and silently picks the SHORT one (this is why the first version of this test
    # failed on a planted hole).
    full = int(c.max())
    return [str(d) for d, n in c.items() if n < frac * full]


def _two_clean_sessions(inst):
    """1,380 one-minute bars on each of two consecutive ET sessions around `inst`."""
    open0 = pd.Timestamp(inst, unit="s", tz="UTC").tz_convert("US/Eastern").normalize() \
        - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
    out = []
    for d in (0, 1):
        start = open0 + pd.Timedelta(days=d)
        out.append(np.arange(int(start.timestamp()),
                             int(start.timestamp()) + 1380 * TF, TF, dtype="int64"))
    return np.concatenate(out)


def test_the_gap_detector_sees_a_planted_switch_day_gap():
    """Fails before it passes: a clean two-session series is quiet, and the same series with a
    369-bar hole (the size of the 2026-08-05 overnight hole that moved the ENGU-Q forward by
    853.8 pts) is flagged."""
    inst = int(_switch()["switch_sec"])
    clean = _two_clean_sessions(inst)
    assert thin_sessions(clean) == [], "a clean series was flagged"

    holed = np.concatenate([clean[:400], clean[400 + 369:]])
    flagged = thin_sessions(holed)
    assert flagged, "a 369-bar session hole was NOT flagged"


def test_the_gap_detector_is_not_tripped_by_a_normal_half_day():
    """A half session is short by design. The detector is for holes, so a caller must be able to
    tell the two apart — this pins that a half day IS reported, so the caller excludes it by
    calendar rather than the threshold hiding real holes."""
    inst = int(_switch()["switch_sec"])
    clean = _two_clean_sessions(inst)
    half = np.concatenate([clean[:1380], clean[1380:1380 + 690]])
    assert len(thin_sessions(half)) == 1, "a half day should be visible, to be excluded by calendar"


@pytest.mark.parametrize("season,day", [("winter", "2026-01-14"), ("summer", "2026-07-15")])
def test_session_boundary_holds_in_both_seasons(season, day):
    """The 18:00 ET session boundary is a wall-clock rule, so it must survive the DST change —
    the clock defect and the roll check meet here."""
    start = pd.Timestamp(f"{day} 18:00", tz="US/Eastern")
    times = np.arange(int(start.timestamp()), int(start.timestamp()) + 1380 * TF, TF, dtype="int64")
    c = session_bar_counts(times)
    assert len(c) == 1, f"{season}: one session split into {len(c)}"
    assert int(c.iloc[0]) == 1380
