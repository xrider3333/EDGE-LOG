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
