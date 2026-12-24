# refresh_noadj_yahoo.py — keep the NON-ADJUSTED masters current for FREE using
# Yahoo =F, no Databento needed. Verified: Yahoo NQ=F/ES=F are RAW front-month
# (non-adjusted — they carry roll gaps), and align with the Databento non-adj
# masters at the seam (ES penny-perfect, NQ ~11pt). So appending Yahoo's recent
# bars extends the non-adj series cleanly.
#
# Yahoo intraday history limits: 5m ~60 days, 1m ~7 days. So this keeps the masters
# CURRENT (recent tail); it cannot backfill deep history (use Databento/TV for that).
# Roll gaps Yahoo carries are CORRECT for a non-adjusted series (they live overnight
# between sessions and don't affect intraday-flat strategies like ORB).
#
# MUST NEVER save a still-forming bar. yf.Ticker(...).history() returns the CURRENT,
# in-progress bar as its last row, and this script only ever appends bars past the
# master's last timestamp -- so a partial bar saved once stays wrong forever (every
# later run only sees timestamps after it and skips it). This bit on 2026-09-24: a run
# at ~15:07 ET saved the NQ 5m bar stamped 15:05 ET with Yahoo's still-forming
# close 30742.00/volume 1708, against Yahoo's own final 30738.75/2502 once that bar
# closed -- the only bad bar among 458 Yahoo-sourced bars in 60 days, fixed by hand
# after the fact. _drop_unclosed() below keeps only bars whose full interval (bar
# start + timeframe + a safety margin) has already elapsed as of "now".
#
# MUST NEVER SAVE A BAR THAT SPANS A CONTRACT SWITCH either. Yahoo's continuous
# front-month series changes contract whenever it likes, including mid-session, and it
# does not mark the change. Twice in 2026 the change landed INSIDE one bar, so the bar
# opened on the expiring contract and closed on the next one (2026-06-15 03:30 ET and
# 2026-09-14 11:30 ET; ROLL_AUDIT.md section 2.7). A bar like that is two contracts
# glued together: it books fake profit for anything holding through it and trips fake
# stops. augur_engine/roll_guard.py recognises one and this script then STOPS appending
# at the last clean bar and says so, rather than storing it. The next quarterly roll is
# December 2026, expiry 2026-12-18.
#
# Run:  python tools/refresh_noadj_yahoo.py
import os, sqlite3, sys, time
import pandas as pd, numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from augur_engine import roll_guard
from augur_engine.master_write import write_master_csv, first_spike
UP   = os.path.join(ROOT, "augur_uploads")
DB   = os.path.join(ROOT, "optimizer_history.db")
YTK  = {"NQ": "NQ=F", "ES": "ES=F"}
YINT = {"5m": "5m", "1m": "1m"}
TF_SECONDS = {"5m": 300, "1m": 60}
YAHOO_SETTLE_S = 15 * 60   # Yahoo's CME futures feed runs ~10 min behind; 15 min is safe
# HOW FAR BACK A REFRESH MAY CORRECT A BAR IT ALREADY HAS. Yahoo under-reports a bar it has
# already CLOSED - 10-07 15:55 was appended at volume 2,645 against a true 14,755, well past
# the settle margin - so a clock guard cannot catch it and only re-reading the bar can. Kept
# small on purpose: the append-only rule exists because a freely restating feed could rewrite
# years from one bad pull, so only the last few days are correctable and settled history is
# not. The 5m pull already asks for 60 days, so this costs no extra request.
RESTATE_WINDOW_S = 3 * 24 * 60 * 60
# HOW LONG A REGISTRY WRITE WAITS FOR ANOTHER WRITER. sqlite's default is 5 s. On 2026-10-14 the
# 17:22 ET pre-push run hit "database is locked" on NQ 1m RTH's row update, the exception ended
# the whole loop, and NQ 5m RTH - the master the box's KEEL build reads - went out at 13:00 ET.
REGISTRY_BUSY_MS = 120_000


def _bar_secs_of(tf):
    return {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600}.get(tf, 60)


def _connect(db):
    conn = sqlite3.connect(db, timeout=REGISTRY_BUSY_MS / 1000)
    conn.execute(f"PRAGMA busy_timeout = {REGISTRY_BUSY_MS}")
    return conn


def _to_tv(h):
    """yfinance intraday frame -> TV frame (time unix s + OHLCV), UTC seconds."""
    idx = h.index
    idx = idx.tz_convert("UTC") if idx.tz is not None else idx.tz_localize("UTC")
    out = pd.DataFrame({
        "time": (idx.view("int64") // 1_000_000_000),
        "open": h["Open"].values, "high": h["High"].values,
        "low": h["Low"].values, "close": h["Close"].values,
        "volume": h["Volume"].fillna(0).astype("int64").values,
    })
    return out.dropna(subset=["open"]).reset_index(drop=True)


def _drop_unclosed(df, tf, now_s, margin_s=None):
    """Drop bars from a TV-format frame (`_to_tv`'s output; `time` = bar START, unix
    seconds) that cannot have fully closed yet as of `now_s`. Yahoo's history() always
    hands back the still-forming current bar as its last row; keeping it would poison
    a non-adjusted master forever, since later runs only append bars past it (see the
    2026-09-24 header note above). A bar closes at time + tf_seconds; margin_s (default
    YAHOO_SETTLE_S) is extra slack for Yahoo's own lag: its CME futures prices are
    delayed about 10 minutes, so a bar can still be filling there well after its
    nominal close. A skipped bar is not lost - the next run appends it."""
    tf_s = TF_SECONDS[tf]
    if margin_s is None:
        margin_s = YAHOO_SETTLE_S
    if not len(df):
        return df
    return df[df["time"] + tf_s + margin_s <= now_s].reset_index(drop=True)


def _rth(df):
    et = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    mins = et.dt.hour * 60 + et.dt.minute
    return df[(mins >= 9*60+30) & (mins < 16*60) & (et.dt.dayofweek < 5)].reset_index(drop=True)


_BAR_COLS = ("open", "high", "low", "close", "volume")


def _restatements(cur, fresh):
    """[(time, column, was, now)] where the feed now disagrees with a bar we already hold.

    Compared on the bar's own values rather than on a hash, so the print names the field that
    moved - almost always volume, which is what gave the defect away.
    """
    out = []
    if not len(fresh) or not len(cur):
        return out
    have = cur.set_index("time")
    for row in fresh.itertuples(index=False):
        t = int(getattr(row, "time"))
        if t not in have.index:
            continue
        old = have.loc[t]
        for col in _BAR_COLS:
            if col not in fresh.columns or col not in cur.columns:
                continue
            a, b = old[col], getattr(row, col)
            try:
                if float(a) == float(b):
                    continue
            except Exception:
                continue
            out.append((t, col, a, b))
    return out


def _nt_rows(cur):
    """Times of the bars a NinjaTrader splice or repair wrote (`source` nt_hist_*).

    MANAGER #67 (2026-10-14): NT prices are the reference the order-flow gates check against, and
    Yahoo's NQ=F prints wander by up to a couple of points between pulls - so a Yahoo restatement
    must never write over an NT bar, however recent."""
    if "source" not in cur.columns:
        return cur["time"].iloc[:0]
    return cur.loc[cur["source"].astype(str).str.startswith("nt_"), "time"]


def _apply_restatements(cur, fresh):
    """`cur` with the overlapping bars taken from `fresh`. Row count and order are unchanged.

    Only the bar columns move. `source` is left as it was: the row is still the same bar from the
    same feed, and rewriting its provenance would hide that it was ever corrected.
    """
    if not len(fresh):
        return cur
    out = cur.set_index("time")
    f = fresh.set_index("time")
    common = out.index.intersection(f.index)
    if not len(common):
        return cur
    for col in _BAR_COLS:
        if col in out.columns and col in f.columns:
            out.loc[common, col] = f.loc[common, col].values
    return out.reset_index()[list(cur.columns)]


def main(now_s=None):
    try:
        import yfinance as yf
    except Exception as e:
        print("yfinance not installed:", e)
        return 1                                     # nothing topped up: the caller must not count this as the day's refresh
    if now_s is None:
        now_s = int(time.time())
    conn = _connect(DB)
    masters = conn.execute(
        "SELECT id,filename,instrument,timeframe,session,rows FROM csv_files "
        "WHERE is_master=1 AND source LIKE 'db_noadj%'").fetchall()
    failures = []        # (filename, reason) - named at the end and in the exit code
    for mid, fn, inst, tf, sess, known_rows in masters:
        if inst not in YTK or tf not in YINT:
            print(f"  skip {fn} (no Yahoo support for {inst} {tf})"); continue
        p = os.path.join(UP, fn)
        cur = pd.read_csv(p)
        last = int(cur["time"].max())
        try:
            h = yf.Ticker(YTK[inst]).history(period="60d" if tf == "5m" else "7d",
                                             interval=YINT[tf])
        except Exception as e:
            print(f"  {fn}: Yahoo pull failed: {str(e)[:50]}")
            failures.append((fn, "Yahoo pull failed: %s" % type(e).__name__)); continue
        if h is None or not len(h):
            # yfinance returns an empty table when Yahoo refuses the request. Seven days of NQ / ES are never empty.
            print(f"  {fn}: no Yahoo data")
            failures.append((fn, "no Yahoo data")); continue
        new = _to_tv(h)
        n_before = len(new)
        new = _drop_unclosed(new, tf, now_s)
        n_skipped = n_before - len(new)
        if n_skipped:
            print(f"  {fn}: skipped {n_skipped} unfinished bar(s) (still forming)")
        if str(sess).lower() == "rth":
            new = _rth(new)
        # TWO JOBS FROM ONE PULL: append what is past the seam, and correct what the feed has
        #   restated inside the recent window. Everything older than the window is untouchable -
        #   see RESTATE_WINDOW_S for why that line exists at all.
        restate_from = now_s - RESTATE_WINDOW_S
        fresh = new[(new["time"] <= last) & (new["time"] >= restate_from)]
        fresh = fresh[~fresh["time"].isin(_nt_rows(cur))]   # NinjaTrader bars are never restated
        new = new[new["time"] > last]                       # only bars past the seam
        restated = _restatements(cur, fresh)
        if len(restated):
            # NEVER SILENT. An unannounced write to a master is what let the 2026-09-29
            #   truncation look fine for a day.
            for _t, _col, _was, _now in restated[:6]:
                print(f"  {fn}: RESTATED {pd.to_datetime(_t,unit='s')} {_col} {_was} -> {_now}")
            if len(restated) > 6:
                print(f"  {fn}: ... and {len(restated)-6} more restated value(s)")
            cur = _apply_restatements(cur, fresh)
        if not len(new) and not len(restated):
            print(f"  {fn}: already current (last {pd.to_datetime(last,unit='s')})"); continue
        # Refuse a bar that spans a contract switch. Everything from the suspect bar
        # onwards is held back, not lost: the next run sees it again, once a human has
        # either confirmed the roll or cleared the false alarm.
        new_all = new
        new, hit = roll_guard.split_tv_frame(new, after_time=last, root=inst)
        # A >1m bar the guard suspects is checked against Yahoo's own 1-minute tape: steady
        # minutes = a real move (12-09 / 12-10 09:30 ET), cleared and the scan goes on.
        _mins = None
        for _ in range(20):
            if hit is None or tf == "1m":
                break
            if _mins is None:
                try:
                    _mins = _to_tv(yf.Ticker(YTK[inst]).history(period="7d", interval="1m"))
                except Exception as e:
                    print(f"  {fn}: 1-minute cross-check pull failed: {str(e)[:50]}")
                    break
            if not roll_guard.cleared_by_minutes(hit, _mins, _bar_secs_of(tf)):
                break
            print(f"  {fn}: CLEARED a suspect roll bar by the 1-minute tape (no step reaches "
                  f"{hit['body_floor']:.0f} pts): " + roll_guard.describe(hit))
            new, hit = roll_guard.split_tv_frame(new_all, after_time=hit["time"], root=inst)
        if hit is not None:
            alert = roll_guard.write_alert(fn, tf, hit)
            print(f"  {fn}: REFUSED an in-bar contract switch. " + roll_guard.describe(hit))
            print(f"    held back {hit['et_date']} onwards"
                  + (f"; alert written to {alert}" if alert else ""))
            if not len(new):
                continue
        # Refuse a bar that jumps more than SPIKE_PCT after a hole in the feed (the
        # 2026-10-30 15:03 NQ print). Held back like the roll guard: the next run sees it
        # again, and a clean source (tools/repair_master_window.py) fills the hole.
        _bar_s = {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600}.get(tf, 60)
        new = new.sort_values("time").reset_index(drop=True)
        _sp = first_spike(new, prev_time=last, prev_close=float(cur.loc[cur["time"].idxmax(), "close"]),
                          bar_s=_bar_s)
        if _sp is not None:
            _r = new.loc[_sp]
            print(f"  {fn}: REFUSED a bar that jumps after a feed hole: "
                  f"{pd.to_datetime(int(_r['time']), unit='s', utc=True).tz_convert('US/Eastern')} "
                  f"open {_r['open']}. Held back from there; repair the hole from a clean source.")
            failures.append((fn, "spike after a feed hole at %d" % int(_r["time"])))
            new = new.loc[:_sp - 1]
            if not len(new):
                continue
        merged = (pd.concat([cur, new], ignore_index=True)
                    .drop_duplicates(subset="time").sort_values("time").reset_index(drop=True))
        # ATOMIC, and refuses to lose rows. A bare to_csv here truncated NOADJ_NQ_5m_ETH
        # to 625,491 of 1,144,508 rows on 2026-09-29 - a valid CSV that just stopped early,
        # which the next refresh then appended to and blessed in the registry.
        # ONE FAILURE MUST NOT COST THE OTHERS (MANAGER review 2026-09-30, finding 7).
        # os.replace onto a master a backtest has open raises PermissionError, and the
        # guard raises when a write would lose rows. Before this, either one ended the
        # whole loop - and NQ 5m RTH, the master pushed to the box for the live KEEL
        # sizing, sorts late enough to be a likely casualty.
        try:
            # known_rows is the registry's count: the last size a COMPLETE write recorded.
            # Without it, appending to a file some other process left short reads as growth.
            write_master_csv(merged, p, known_rows=known_rows)
        except Exception as _we:
            failures.append((fn, "%s: %s" % (type(_we).__name__, _we)))
            print(f"  {fn}: NOT WRITTEN - {type(_we).__name__}: {_we}. "
                  f"Carrying on with the next master.")
            continue
        d1 = str(pd.to_datetime(merged["time"].max(), unit="s", utc=True).tz_convert("US/Eastern").date())
        # Same rule for the registry row: a locked database costs this master's row count,
        # never the masters after it. The file is already written; the next run's append
        # brings the count back in line (the guard compares against the larger of the two).
        try:
            conn.execute("UPDATE csv_files SET rows=?, date_to=? WHERE id=?", (len(merged), d1, mid))
            conn.commit()
        except sqlite3.Error as _re:
            failures.append((fn, "file written, registry row NOT updated - %s: %s"
                             % (type(_re).__name__, _re)))
            print(f"  {fn}: written, but the registry row was NOT updated - {type(_re).__name__}: "
                  f"{_re}. Carrying on with the next master.")
            continue
        print(f"  {fn}: +{len(new):,} bars -> {len(merged):,} total, now through {d1}")
    conn.close()
    if failures:
        print("%d master(s) were NOT written:" % len(failures))
        for fn, why in failures:
            print("   %s - %s" % (fn, why))
    print("Done. Non-adj masters extended from Yahoo (free, raw front-month).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main() or 0)
