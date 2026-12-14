"""tools/check_10s_vs_1m.py - 10 s capture vs NinjaTrader's own 1-minute bars (owner 12-13, PAPER-NT8 #622)."""
import datetime as dt

import pandas as pd

from tools import check_10s_vs_1m as C


def _ten(t_end, o, h, l, c, v, rt):
    return {"time": t_end, "open": o, "high": h, "low": l, "close": c, "volume": v, "delta": 0,
            "buy_vol": v, "sell_vol": 0, "tick_count": 1, "rt": rt}


def test_matching_minute_is_exact_and_a_bad_one_is_flagged_by_class():
    m0 = 1_790_000_040                                    # a minute start (divisible by 60)
    rows = [_ten(m0 + 10 * (i + 1), 100, 101 if i == 2 else 100, 99 if i == 4 else 100, 100.25, 10, 4)
            for i in range(6)]                            # END-stamped, all inside minute m0
    rows += [_ten(m0 + 60 + 10 * (i + 1), 100, 100, 100, 100, 10, 1) for i in range(6)]
    d10 = pd.DataFrame(rows)
    ref = pd.DataFrame([{"time": m0, "open": 100, "high": 101, "low": 99, "close": 100.25, "volume": 60},
                        {"time": m0 + 60, "open": 100, "high": 100.5, "low": 100, "close": 100, "volume": 61}])
    summ, bad = C.compare(d10, ref)
    assert summ["tick_backfill"]["ohlc_exact"] == 1.0 and summ["tick_backfill"]["vol_exact"] == 1.0
    assert summ["live"]["ohlc_exact"] == 0.0 and summ["live"]["ohlc_off_gt_1_tick"] == 1
    assert list(bad["time"]) == [m0 + 60]


def test_reference_requests_split_at_the_roll():
    def contract(sym, d):
        return f"{sym} 12-26" if d < dt.date(2026, 9, 10) else f"{sym} 03-27"
    now = dt.datetime(2026, 9, 20, 12, tzinfo=C.ET)
    segs = list(C._segments("ES", "2026-09-07", now, contract))
    assert [(s[0].isoformat(), s[1]) for s in segs] == [("2026-09-07", "ES 12-26"), ("2026-09-10", "ES 03-27"),
                                                       ("2026-09-14", "ES 03-27")]
    assert segs[0][3] == dt.datetime(2026, 9, 9, 17, tzinfo=C.ET)      # Wednesday close, before the roll day
