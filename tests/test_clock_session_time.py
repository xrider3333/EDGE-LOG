"""Board 278, defect 4 of alphaXiv 2610.21846: the clock is UTC, the market is New York.

The paper's own gap was that this defect had a shared helper and a written rule but NO test.
These are the tests for our stack. They need no network and no master file.
"""
import pathlib
import re

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Board 278 finding 4A, FIXED 2026-12-11 (owner GO): these seven modules used to set the zone to
# None when zoneinfo was unavailable and then fall back to UTC at every use site. They now refuse
# at import. The fence below is the regression test: the sentinel must not come back anywhere.
CLOCK_MODULES = [
    "tools/box_deploy.py",
    "tools/qqq_reprice.py",
    "api/qqq_exec.py",
    "api/webull_orders.py",
    "api/webull_sync.py",
    "api/nt_sync.py",
    "api/etf_book_shadow.py",
]


def _code_lines(p):
    return [l for l in p.read_text(encoding="utf-8", errors="replace").split("\n")
            if not l.lstrip().startswith("#")]


def test_no_module_carries_a_none_timezone_sentinel():
    """`_NY = None` is the whole defect: it turns a missing tz database into a silent 4-5 hour
    error whose size changes with the season. Nowhere in tools/ or api/ may set it."""
    bad = []
    for p in sorted(list((ROOT / "tools").glob("*.py")) + list((ROOT / "api").glob("*.py"))):
        if any("_NY = None" in l for l in _code_lines(p)):
            bad.append(p.relative_to(ROOT).as_posix())
    assert not bad, f"timezone sentinel is back in: {bad}"


@pytest.mark.parametrize("mod", CLOCK_MODULES)
def test_each_clock_module_refuses_at_import_instead_of_falling_back(mod):
    """The zone must be bound unconditionally, so a broken install fails at import rather than
    trading on UTC."""
    lines = _code_lines(ROOT / mod)
    assert any(l.strip().startswith("from zoneinfo import ZoneInfo") for l in lines), mod
    binds = [l for l in lines if "_NY = ZoneInfo(" in l]
    assert len(binds) == 1, f"{mod}: expected one unconditional bind, got {binds}"
    assert binds[0].startswith("_NY = ZoneInfo("), f"{mod}: bind is indented (still in a try): {binds[0]!r}"


def test_the_master_loader_converts_in_exactly_one_place():
    """The paper's lesson: convert to the exchange's time zone once, in one shared function."""
    src = (ROOT / "augur_engine" / "data.py").read_text(encoding="utf-8")
    convs = re.findall(r"tz_convert\(([^)]*)\)", src)
    assert len(convs) == 1, f"expected one tz_convert in augur_engine/data.py, found {convs}"
    assert "Eastern" in convs[0] or "New_York" in convs[0], convs[0]


def test_no_naive_utc_clock_in_the_engine():
    """`utcfromtimestamp` returns a naive datetime that LOOKS like a wall clock. It must not
    appear anywhere a bar time or a session edge is decided."""
    bad = [p.relative_to(ROOT).as_posix()
           for p in (ROOT / "augur_engine").glob("*.py")
           if "utcfromtimestamp" in p.read_text(encoding="utf-8", errors="replace")]
    assert not bad, f"naive UTC clock in the engine: {bad}"


@pytest.mark.parametrize("day,label", [("2026-01-14", "winter"), ("2026-07-15", "summer")])
@pytest.mark.parametrize("hhmm", ["09:30", "16:00", "15:30"])
def test_rth_edges_resolve_to_new_york_in_both_seasons(day, label, hhmm):
    """One winter day and one summer day in every time-dependent test (the paper's check 6).
    A hard-coded offset passes one season and fails the other; this asserts both."""
    want = pd.Timestamp(f"{day} {hhmm}", tz="US/Eastern")
    epoch = int(want.timestamp())
    # exactly the expression augur_engine/data.py:280 uses
    got = pd.to_datetime(pd.Series([epoch]), unit="s", utc=True).dt.tz_convert("US/Eastern")[0]
    assert got.strftime("%H:%M") == hhmm, f"{label} {day}: {epoch} -> {got}"
    assert got.date() == want.date()


@pytest.mark.parametrize("day,label", [("2026-01-11", "winter"), ("2026-07-12", "summer")])
def test_eth_session_opens_at_1800_et_in_both_seasons(day, label):
    """The NQ ETH session opens 18:00 ET on a Sunday in both seasons. The UTC hour differs
    (23:00 in winter, 22:00 in summer), which is precisely the trap."""
    want = pd.Timestamp(f"{day} 18:00", tz="US/Eastern")
    utc_hour = want.tz_convert("UTC").hour
    assert utc_hour == (23 if label == "winter" else 22), utc_hour
    got = pd.to_datetime(pd.Series([int(want.timestamp())]), unit="s", utc=True) \
            .dt.tz_convert("US/Eastern")[0]
    assert got.strftime("%H:%M") == "18:00"
