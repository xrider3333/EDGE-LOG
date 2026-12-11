"""roll_guard.cleared_by_minutes (TBIS 2026-12-10): a suspect 5m bar whose 1-minute tape moves
step by step is a real move (NQ 12-10 09:30 ET, +181.5 in expiry week); one minute that jumps by
the carry, a gap of that size between minutes, or a missing minute keeps the refusal."""
import pandas as pd

from augur_engine.roll_guard import cleared_by_minutes

T0 = 1796913000          # 2026-12-10 09:30 ET
# the master's real minutes, 09:30-09:34 ET 2026-12-10 (open, close)
REAL = [(26588.00, 26704.75), (26705.25, 26726.75), (26729.25, 26770.50),
        (26770.75, 26778.00), (26779.25, 26769.50)]
HIT = dict(time=T0, open=26588.00, close=26769.50, body=181.5, body_floor=120.0)


def _mins(rows, t0=T0):
    return pd.DataFrame({"time": [t0 + 60 * i for i in range(len(rows))],
                         "open": [r[0] for r in rows], "close": [r[1] for r in rows]})


def test_steady_minutes_clear_the_12_10_open_bar():
    assert cleared_by_minutes(HIT, _mins(REAL), 300) is True


def test_one_minute_that_jumps_by_the_carry_keeps_the_refusal():
    rows = [(26588.0, 26590.0), (26590.0, 26591.0), (26591.0, 26765.0),
            (26765.0, 26768.0), (26768.0, 26769.5)]
    assert cleared_by_minutes(HIT, _mins(rows), 300) is False


def test_a_gap_between_two_minutes_keeps_the_refusal():
    rows = [(26588.0, 26590.0), (26590.0, 26591.0), (26760.0, 26765.0),
            (26765.0, 26768.0), (26768.0, 26769.5)]
    assert cleared_by_minutes(HIT, _mins(rows), 300) is False


def test_a_missing_minute_keeps_the_refusal():
    m = _mins(REAL).drop(index=2)
    assert cleared_by_minutes(HIT, m, 300) is False


def test_minutes_of_another_bar_or_nothing_keep_the_refusal():
    assert cleared_by_minutes(HIT, _mins(REAL, t0=T0 + 300), 300) is False
    assert cleared_by_minutes(HIT, None, 300) is False
    assert cleared_by_minutes(HIT, _mins(REAL), 60) is False      # a 1m bar has no minutes to read


def test_minutes_on_another_price_level_keep_the_refusal():
    shifted = [(o + 239.0, c + 239.0) for o, c in REAL]
    assert cleared_by_minutes(HIT, _mins(shifted), 300) is False
