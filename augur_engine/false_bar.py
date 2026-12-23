"""False 10-second bars in the NinjaTrader capture: find them, and rebuild them.

WHAT (owner spotted one on the MES chart, 2026-12-20: 12-15 09:40:30 ET). When the export indicator is reloaded
(chart reload, reconnect, NinjaTrader restart) the bar that is forming at that second is closed with the high, low and
volume of the whole session so far. Open, close and the indicator's own trade counts stay right. The capture log has a
'data loaded' line inside the 10 seconds of such a bar. 28 bars in 2026-06-24..12-18 (12 ES, 16 NQ). A false wick can
trigger a false stop in anything that resamples the capture.

HOW IT IS TOLD FROM NEWS. A real burst is backed by trades the indicator counted. A false bar has a volume its own trade
count cannot carry (more than VOL_PER_TRADE contracts per counted trade), far above its neighbours, over a range far
above its neighbours. With no trades counted at all (tick-dead sessions, 08-14..08-21) real bars do reach 95x the usual
volume, so the bar must be DEAD_VOL_X times its neighbours instead. When the 1-minute bar of the same contract is there it
decides: a 10 s bar cannot hold more volume than its own minute, nor trade outside it. Minute present: the loose bars are
tested against it. Minute missing (at import it usually is, for the newest bars): only the strict bars count.

REBUILD. From the 1-minute master when it covers the minute on the same contract: volume = the minute less the other five
10 s bars (or a tick rebuild that agrees with it); high = the minute's high when none of the other five reached it, otherwise only the bar's own open / close are
certain (same for low). Without the minute: open / close only, volume = the trades counted. Never invents a wick.
"""
import numpy as np
import pandas as pd

VOL_PER_TRADE = 10
VOL_X, RANGE_X = 60, 8            # strict: no minute to check against
LOOSE_VOL_X, LOOSE_RANGE_X = 8, 3 # loose: only together with the minute's own bar
MINUTE_VOL_X = 1.5                # ... whose volume the 10 s bar must exceed by this much
DEAD_VOL_X, DEAD_RANGE_X = 1000, 20
WINDOW = 121                      # bars; centred, so the newest bar is judged on the 60 before it
MAX_GAP = {"NQ": 1.0, "ES": 0.5}  # capture close less 1m close, points: more = another contract, the minute is no use


def _num(s):
    return pd.to_numeric(s, errors="coerce").fillna(0.0).astype(float)


def flag(df, inst="", one_min=None, period=10):
    """Boolean array: the rows of a capture frame (sorted by time) that are false bars. `period`: the bar size in
    seconds (10, or 1 for the 1-second capture, board 336); the thresholds are ratios to the neighbours, so they hold."""
    if not len(df):
        return np.zeros(0, bool)
    rng, vol, tc = (df["high"] - df["low"]).astype(float), _num(df["volume"]), _num(df["tick_count"])
    r0 = rng.rolling(WINDOW, center=True, min_periods=20).median().clip(lower=0.25)
    v0 = vol.rolling(WINDOW, center=True, min_periods=20).median().clip(lower=1.0)
    odd = vol > VOL_PER_TRADE * tc                                  # the counted trades cannot carry the volume
    strict = (((tc > 0) & odd & (vol > VOL_X * v0) & (rng > RANGE_X * r0))
              | ((tc <= 0) & (vol > DEAD_VOL_X * v0) & (rng > DEAD_RANGE_X * r0))).to_numpy()
    if one_min is None or not len(one_min):
        return strict
    loose = (odd & (vol > LOOSE_VOL_X * v0) & (rng > LOOSE_RANGE_X * r0)).to_numpy()
    m1 = one_min.drop_duplicates("time").set_index("time")
    for i in np.flatnonzero(strict | loose):
        m, peers, gap_o, gap_c = _minute(df, i, m1, period)
        if m is None or min(gap_o, gap_c) > MAX_GAP.get(inst, 0.5):
            continue                                                # no minute, or another contract: the strict rule stands
        strict[i] = (float(vol.iloc[i]) > MINUTE_VOL_X * float(m.volume)
                     and (df["high"].iloc[i] > m.high or df["low"].iloc[i] < m.low))
    return strict


def _minute(df, i, m1, period=10):
    """(1m bar, the minute's other bars, open gap, close gap) for row i; 1m bar None when missing or empty."""
    t = int(df["time"].iloc[i])
    k = (t - 1) // 60 * 60                                          # the capture is stamped at bar END
    n = 60 // period
    near = df.iloc[max(0, i - n):i + n + 1]
    peers = near[((near["time"] - 1) // 60 * 60 == k) & (near["time"] != t)].drop_duplicates("time")
    if k not in m1.index or float(m1.loc[k].volume) <= 0:
        return None, peers, None, None
    m = m1.loc[k]
    whole = pd.concat([peers, df.iloc[[i]]]).sort_values("time")
    return m, peers, abs(float(whole["open"].iloc[0]) - m.open), abs(float(whole["close"].iloc[-1]) - m.close)


def rebuild(df, inst="", one_min=None, ticks=None, period=10):
    """(fixed copy, [what changed]). `one_min`: start-stamped 1m bars of the same feed; `ticks`: {time: row} of tick
    rebuilds - used whole when their volume agrees with the minute, otherwise only their range."""
    hit = np.flatnonzero(flag(df, inst, one_min, period))
    if not len(hit):
        return df, []
    out, log = df.copy(), []
    for c in ("high", "low", "volume"):
        out[c] = out[c].astype(float)
    t = df["time"].astype("int64").to_numpy()
    m1 = one_min.drop_duplicates("time").set_index("time") if one_min is not None and len(one_min) else None
    for i in hit:
        b = df.iloc[i]
        hi, lo = max(b.open, b.close), min(b.open, b.close)
        flow = float(b.buy_vol) + float(b.sell_vol)
        n = 60 // period
        near = df.iloc[max(0, i - n):i + n + 1]
        src, vol, hi_max, lo_min = "open/close only", flow or float(near["volume"].median()), None, None
        q = (ticks or {}).get(int(t[i]))
        m, peers, gap_o, gap_c = _minute(df, i, m1, period) if m1 is not None else (None, None, None, None)
        tol = MAX_GAP.get(inst, 0.5)
        # 10 s: all five other bars must be there. 1 s: a second with no trade writes no row, so the minute's other
        # seconds are whatever the capture holds (a capture hole then leaves too much volume, never a false wick).
        full = m is not None and (len(peers) == n - 1 if period >= 10 else 0 < len(peers) <= n - 1)
        left = float(m.volume) - float(peers["volume"].sum()) if full else 0.0
        if left > 0 and min(gap_o, gap_c) <= tol:
            src, vol = ("1m less the other five bars" if period >= 10 else "1m less the other 1 s bars"), left
            if q is not None:
                hi, lo = max(hi, float(q["high"])), min(lo, float(q["low"]))
                if abs(float(q["volume"]) - left) <= max(5, 0.10 * left):
                    src = "ticks, volume agrees with 1m"
            if not src.startswith("ticks"):
                certain = max(gap_o, gap_c) <= tol                  # the minute matches at both ends: its extremes are ours
                if certain and peers["high"].max() < m.high:
                    hi = max(hi, float(m.high))
                elif hi < m.high:
                    hi_max = float(m.high)
                if certain and peers["low"].min() > m.low:
                    lo = min(lo, float(m.low))
                elif lo > m.low:
                    lo_min = float(m.low)
        j = out.index[i]
        out.loc[j, ["high", "low", "volume"]] = [hi, lo, vol]
        log.append({"time": int(t[i]), "open": float(b.open), "close": float(b.close),
                    "before": [float(b.high), float(b.low), float(b.volume)], "after": [float(hi), float(lo), float(vol)],
                    "high_could_be": hi_max, "low_could_be": lo_min, "flow": flow, "source": src})
    if pd.api.types.is_integer_dtype(df["volume"]):
        out["volume"] = out["volume"].round().astype("int64")       # the file keeps whole contracts
    return out, log
