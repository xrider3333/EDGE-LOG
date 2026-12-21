"""Luck test against every try of a run's family seat (board 334). A WARNING ONLY: nothing here feeds a
verdict, a gate or the deflated Sharpe.

A SEAT is one strategy family on the instruments that compete for the same place in the book. The table
(luck_seats.json) holds, per seat, how many no-edge tries its search is worth: r_min (the least it can count
as), n95 (its count at the 95% level) and tries (every recorded setting). Method: the largest |Z| of tries with
no edge, drawn from a normal with the tries' real weekly correlations (Zwetzich 2026, SSRN 7730618).

for_run() re-reads the crowned settings up to the table's data_to and compares their weekly Sharpe with the
Sharpe the luckiest no-edge try would need at each count:
  passes  - beats the need even at every recorded try
  fails   - misses it even at r_min
  depends - in between (mid_ok says which side of n95 it is on)

REFRESH. tries is counted from the PC store at validate time (the larger of that and the table's count).
r_min / n95 / weeks move only when the correlation job (CML_R7, art_test.py) is run again on the desktop:
  python tools/luck_seat.py build <result_art.json>"""
import json
import math
import os
import sqlite3
from statistics import NormalDist

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "luck_seats.json")
ANCHOR = "2010-06-07"          # weeks are cut from this Monday, as in the job that built the table
MIN_WEEKS = 52
_WEEKS_YEAR = 365.25 / 7


def load_table(path=TABLE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def seat_of(table, family, instrument):
    """The seat's row, or None: a family or market with no row prints nothing."""
    row = (table.get("seats") or {}).get(str(family or ""))
    return row if row and str(instrument or "") in row["instruments"] else None


def z_needed(n, level=0.95):
    """|Z| the best of n independent no-edge tries stays under with probability `level`."""
    return -NormalDist().inv_cdf(-math.expm1(math.log(level) / max(float(n), 1.0)) / 2.0)


def weekly_sharpe(days, pnls, first, last):
    """(yearly Sharpe, weeks) of P&L booked on `days` (day numbers since 1970) over the whole weeks inside
    first..last (day numbers). None when it cannot be read."""
    import numpy as np
    a = int(np.datetime64(ANCHOR, "D").astype(int))
    w0, w1 = -((a - int(first)) // 7), (int(last) + 1 - a) // 7
    n = w1 - w0
    if n < MIN_WEEKS:
        return None
    k = (np.asarray(days, int) - a) // 7 - w0
    p = np.asarray(pnls, float)
    ok = (k >= 0) & (k < n)
    w = np.bincount(k[ok], weights=p[ok], minlength=n)
    sd = w.std(ddof=1)
    return (float(w.mean() / sd * math.sqrt(_WEEKS_YEAR)), n) if sd > 0 else None


def tries_in_store(family, instruments, db=None):
    """Recorded settings of the seat in the PC store, or None when there is no readable store here."""
    db = db or os.environ.get("EDGELOG_FS_MIRROR_DB") or os.path.join(
        os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog", "fs_mirror", "mirror.db")
    if not os.path.exists(db):
        return None
    con = None
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True, timeout=10)
        q = ("SELECT SUM(json_extract(data,'$.n_evaluated')) FROM docs WHERE coll='runs' "
             "AND json_extract(data,'$.famKey')=? AND json_extract(data,'$.instrument') IN (%s)"
             % ",".join("?" * len(instruments)))
        n = con.execute(q, [family] + list(instruments)).fetchone()[0]
        return int(n) if n else None
    except (sqlite3.Error, ValueError, TypeError):
        return None
    finally:
        if con is not None:
            con.close()


def reading(table, family, row, sharpe, weeks, tries=None):
    """The block saved as validate.luck_seat."""
    years = weeks / _WEEKS_YEAR
    n = max(int(tries or 0), int(row["tries"]))
    need = [z_needed(c) / math.sqrt(years) for c in (row["r_min"], row["n95"], n)]
    word = "passes" if sharpe >= need[2] else "fails" if sharpe < need[0] else "depends"
    return {"reading": word, "mid_ok": bool(sharpe >= need[1]), "sharpe": round(sharpe, 4),
            "need_low": round(need[0], 4), "need_mid": round(need[1], 4), "need_high": round(need[2], 4),
            "tries": n, "tries_from": "store" if tries and n == int(tries) else "table",
            "r_min": row["r_min"], "n95": row["n95"], "weeks": int(weeks), "family": family,
            "data_to": table["data_to"], "built": table["built"], "method": table["method"], "warning_only": True}


def for_run(strategy, params, family, instrument, master, cost_pts, date_from=None, date_to=None,
            own_tries=0, table=None):
    """The luck_seat block for one validated run, or None when its seat has no row / it cannot be read."""
    table = table or load_table()
    row = seat_of(table, family, instrument)
    if row is None or not params or not master:
        return None
    import numpy as np
    import pandas as pd
    from .auto import make_slice_evaluator
    from .data import load_master_arrays
    end = min(str(date_to or table["data_to"])[:10], table["data_to"])
    arr = load_master_arrays(master, str(date_from)[:10] if date_from else None, end)
    ix = pd.DatetimeIndex(arr["index"])
    ix = (ix.tz_convert("America/New_York") if ix.tz is not None else ix).tz_localize(None)
    day = ix.normalize().values.astype("datetime64[D]").astype(int)
    r = make_slice_evaluator(strategy, arr, float(cost_pts or 0))(0, len(day), params, keep_trades=True)
    trades = (r or {}).get("trades")
    if not trades:
        return None
    first = int(np.datetime64(str(date_from)[:10], "D").astype(int)) if date_from else int(day[0])
    last = int(np.datetime64(end, "D").astype(int))
    got = weekly_sharpe([day[min(int(t[1]), len(day) - 1)] for t in trades], [t[2] for t in trades],
                        max(first, int(day[0]) - 6), last)
    if got is None:
        return None
    n = tries_in_store(family, row["instruments"])
    return reading(table, family, row, got[0], got[1], (n + int(own_tries or 0)) if n else None)
