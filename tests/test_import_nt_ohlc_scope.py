"""tools/import_nt_ohlc.py imports only the NinjaTrader capture (MANAGER #152, 2026-10-10)."""
from tools import import_nt_ohlc as I


def test_only_files_with_the_order_flow_columns_are_ours():
    nt = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt".split(",")
    qqq_cache = "time,open,high,low,close,volume".split(",")
    assert I.is_nt_capture(nt)
    assert not I.is_nt_capture(qqq_cache)


def test_a_backfilled_row_replaces_a_no_split_master_row_and_nothing_else():
    """Owner 12-13 (PAPER-NT8 #622): the capture is repaired after the fact; the master must take the repair."""
    import pandas as pd
    cols = ["time", "open", "high", "low", "close", "volume", "delta", "buy_vol", "sell_vol", "tick_count", "rt"]
    cur = pd.DataFrame([[10, 1, 1, 1, 1, 5, 0, 0, 0, 0, 3],      # no split -> replaced
                        [20, 1, 1, 1, 1, 5, 1, 3, 2, 4, 1],      # live, split -> kept
                        [30, 1, 1, 1, 1, 0, 0, 0, 0, 0, 3]],     # no trades -> kept
                       columns=cols)
    new = pd.DataFrame([[10, 2, 2, 2, 2, 5, 1, 3, 2, 4, 4],
                        [20, 9, 9, 9, 9, 5, 1, 3, 2, 4, 4],
                        [30, 2, 2, 2, 2, 0, 0, 0, 0, 0, 4],
                        [40, 2, 2, 2, 2, 5, 1, 3, 2, 4, 4]],     # missing bar -> added
                       columns=cols)
    merged, up = I.merge_prefer_split(cur, new)
    assert up == 1
    assert list(merged["time"]) == [10, 20, 30, 40]
    assert list(merged["rt"]) == [4, 1, 3, 4]
    assert list(merged["open"]) == [2, 1, 1, 2]
    assert list(merged.columns) == cols


def test_a_recounted_row_replaces_a_master_row_that_was_counted_twice():
    """The night repair corrects the capture; the master had taken the wrong row 15 minutes after it was written."""
    import pandas as pd
    cols = ["time", "open", "high", "low", "close", "volume", "delta", "buy_vol", "sell_vol", "tick_count", "rt"]
    s = I.RP.ADDS_UP_SINCE
    twice, good = [1, 1, 1, 1, 20, 0, 20, 20, 30, 1], [2, 2, 2, 2, 20, 6, 13, 7, 21, 4]
    cur = pd.DataFrame([[s - 10] + twice, [s] + twice, [s + 10] + twice, [s + 20] + good, [s + 30, 1, 1, 1, 1, 20, 0, 0, 0, 0, 3]],
                       columns=cols)
    new = pd.DataFrame([[s - 10] + good, [s] + good, [s + 10] + twice, [s + 20] + twice, [s + 30] + twice], columns=cols)
    merged, up = I.merge_prefer_split(cur, new)
    # before the start: untouched / recounted / both wrong: the old row / a good row never gives way / no split: anything is better
    assert list(merged["rt"]) == [1, 4, 1, 4, 1] and up == 2
