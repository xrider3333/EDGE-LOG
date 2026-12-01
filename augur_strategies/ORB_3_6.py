"""
OPENING RANGE BREAKOUT 3.6 — the LEGAL base (3.4) + the breakeven-after-R lever.

WHY THIS FILE EXISTS (2026-08-17 hunt): item H (be_after_R) was the single biggest
drawdown lever ever found on ORB — run #154 cut the whole-run DD by 33% (−$40,233 →
−$26,763) and lifted MAR 14.1 → 21.5 on the SAME trades. But it was only ever coded
into the touch-entry ORB_3_0_BE family, whose results the 2026-08-11 look-ahead audit
voided. The crowned legal champion (run #230, ORB_3_4_C221) carries a $35,474 drawdown
and has NEVER been offered this lever, because ORB_3_4.py doesn't have the knob.

This file is ORB_3_4.py byte-for-byte (same session scaffolding, same legal v-pace /
ATR-regime / holiday gates, same close-confirm entry, same partial+trail scale-out,
same pessimistic stop-first + gap-through fills) with ONE addition:

    be_after_R  → once a bar CLOSES at or beyond entry + be_after_R × initial-risk,
                  the stop moves to ENTRY (breakeven) starting from the NEXT bar.

LIVE-LEGAL BY CONSTRUCTION, same argument as the base: the arm decision reads only a
FINISHED bar's close, and the moved stop takes effect on the following bar — exactly
how you'd move a resting stop after a bar closes. Nothing on any fill bar is read
before it exists. (This mirrors ORB_3_0_BE's semantics: "breakeven armed on bar CLOSE
... acting from the next bar".)

Interaction rules (kept deliberately simple):
  * BE arms off the ORIGINAL entry/risk, independent of the partial.
  * The stop only ever moves in the favorable direction: stop = max(stop, entry) long,
    min(stop, entry) short. The N-bar trail (when active) still ratchets on top — BE
    is a floor under the trail, not a replacement.
  * be_after_R = 0 → OFF → byte-identical behaviour to ORB_3_4.py (asserted in the
    __main__ smoke test).

Knobs = 3.4's twelve + be_after_R.

LIVE-ENGINE ADDITION (2026-09-26, WEBULL_PAPER_TODO.md item 15): `session_in_progress`
(runtime-only, not a DEFAULT_PARAMS knob, default False) exempts the LAST session from
the skip_holidays length test. On the live engine the last session is today's, still
being built bar by bar, so it reads as a false half day until it is nearly over -- by
which point a morning entry has already aged past api/cloud_signal.py's freshness
window and is silently dropped as "late". False reproduces every existing backtest
bit-for-bit; api/cloud_signal.py sets it True only when the last session is today's AND
the market calendar does not list today as a real early close.

LIVE-ENGINE ADDITION (2026-09-29, resting ORB stops, design section 2): `return_levels`
(runtime-only, not a DEFAULT_PARAMS knob, default False) adds out["levels"], one dict per
trade in the same order as the pnl list (and as out["trades"] when return_trades is on):
the entry, the initial stop, the target, the breakeven trigger and the bar at whose CLOSE
breakeven armed -- so the stop in force from the next bar is known. It only RECORDS values
the walk already computes; no price, branch or trade changes, and False (every backtest,
sweep and validate) leaves the result byte-identical. api/cloud_signal.py sets it for the
live ORB_R6 leg only, to rest Webull stops at the engine's own levels.
"""
import numpy as np

STRATEGY_NAME = 'ORB 3.6 · legal base + breakeven'
DESCRIPTION   = ("The legal ORB base (close-confirm capable, v-pace/ATR-regime gates, "
                 "partial+trail scale-out) plus ONE new lever: move the stop to entry "
                 "once a bar CLOSES beyond be_after_R x risk. Armed on a finished bar, "
                 "acts from the next bar - live-legal. be_after_R=0 reproduces ORB_3_4 "
                 "exactly. Built to offer run #230's champion the -33%-DD lever the "
                 "old (voided) touch-entry family proved out.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m"}
_AUGUR_PARENT = "ORB_3_4.py"

DEFAULT_PARAMS = {
    "or_bars": {
        "default": 2, "min": 1, "max": 12, "step": 1, "type": "int",
        "label": "Opening range (bars)",
        "tooltip": "Opening-range length in BARS. On 5-min data: 1=5min, 2=10min, 3=15min.",
    },
    "trade_mode": {
        "default": "First-candle dir", "type": "str",
        "options": ["Both", "First-candle dir", "Long Only", "Short Only"],
        "label": "Direction",
        "tooltip": "Both = trade either break. First-candle dir = only the way the "
                   "opening-range candle closed (the grail hunt's sole aggregate survivor).",
    },
    "stop_frac": {
        "default": 2.0, "min": 0.5, "max": 2.5, "step": 0.25, "type": "float",
        "label": "Stop (× range width)",
        "tooltip": "Stop distance from entry as a multiple of the opening-range width. "
                   "FLOOR is 0.5 on purpose: below that the exact-stop-fill assumption "
                   "inflates PF.",
    },
    "vpace_filter": {
        "default": 0.7, "min": 0.0, "max": 1.4, "step": 0.1, "type": "float",
        "label": "Volume-pace gate (× trailing norm)",
        "tooltip": "Require the session's volume SO FAR (bars before this one) to be at "
                   "least this multiple of the same-length prefix averaged over the prior "
                   "20 sessions. LIVE-LEGAL: the fill bar's own volume is never read. 0=off.",
    },
    "breakout_buf": {
        "default": 0.25, "min": 0.0, "max": 0.5, "step": 0.05, "type": "float",
        "label": "Breakout buffer (× range)",
        "tooltip": "Require price to clear the range edge by this fraction of the range "
                   "width before entering. 0 = trade the touch.",
    },
    "close_confirm": {
        "default": True, "type": "bool",
        "label": "Close-confirmed entry (skip false wicks)",
        "tooltip": "ON (default) = only enter when a bar CLOSES beyond the edge, filling at "
                   "that close - the live-legal entry the grail hunt certified. OFF = touch "
                   "entry (models a resting stop; legal fill, but pairs with intrabar "
                   "quantities in ways the audit flagged - keep ON unless researching).",
    },
    "partial_exit_R": {
        "default": 3.0, "min": 0.0, "max": 6.0, "step": 0.5, "type": "float",
        "label": "Partial exit / lot-1 TP (× risk, 0=off)",
        "tooltip": "Exit HALF at this R-multiple of initial risk. Remaining half trails / "
                   "rides. 0 = single lot.",
    },
    "trail_bars": {
        "default": 3, "min": 0, "max": 20, "step": 1, "type": "int",
        "label": "Trailing stop / lot-2 (bars, 0=off)",
        "tooltip": "Trail the stop to the rolling N-bar low/high (prior bars only). If a "
                   "partial is set, activates after it fires. 0 = fixed stop.",
    },
    # ── THE new lever ─────────────────────────────────────────────────────────
    "be_after_R": {
        "default": 0.0, "min": 0.0, "max": 4.0, "step": 0.1, "type": "float",
        "label": "Breakeven after (× risk, 0=off)",
        "tooltip": "Once a bar CLOSES at/beyond entry + this multiple of initial risk, "
                   "move the stop to ENTRY from the next bar on. The voided touch-entry "
                   "study found a robust 0.9-1.3R plateau (DD −33%); this re-asks that "
                   "question on the legal base. 0 = off (= ORB_3_4 exactly).",
    },
    # ── Inherited 3.0/3.4 knobs ───────────────────────────────────────────────
    "atr_filter": {
        "default": 0.7, "min": 0.0, "max": 1.5, "step": 0.1, "type": "float",
        "label": "Vol-regime filter (× trailing median, 0=off)",
        "tooltip": "Skip a session when its recent 5-session avg range is BELOW this "
                   "multiple of the trailing 60-session median session range. Trailing-only.",
    },
    "target_R": {
        "default": 5.5, "min": 0.0, "max": 8.0, "step": 0.5, "type": "float",
        "label": "Runner target (× risk, 0=EOD/trail only)",
        "tooltip": "Optional hard take-profit for the runner at this multiple of initial "
                   "risk. 0 = ride to trail-out / close.",
    },
    "flat_eod": {
        "default": True, "type": "bool",
        "label": "Flat by session close",
        "tooltip": "Always exit at each session's last bar (no overnight). Keep ON.",
    },
    "skip_holidays": {
        "default": True, "type": "bool",
        "label": "Skip holiday half-days",
        "tooltip": "Skip early-close sessions, detected by session LENGTH. Calendar-known.",
    },
}

# `session_in_progress` is a RUNTIME flag, not a sweepable knob (same convention as
# `day_id`/`return_trades` below) -- it is deliberately left out of DEFAULT_PARAMS so no
# grid search or validate ever varies it. Default False -> byte-identical to every
# existing backtest (see the __main__ smoke test). See run_backtest's skip_holidays
# block for what it does. `return_levels` (2026-09-29) is runtime-only for the same reason
# -- see the docstring and _levels_row below.

PARAM_GRID_PRESETS = {
    # THE hypothesis test: hold run #230's champion FIXED, sweep ONLY the new lever.
    # 9 combos incl. the be=0 control (= the champion itself, bit-identical).
    "Short  (BE scan on the #230 champion)": {
        "or_bars": [2], "trade_mode": ["First-candle dir"], "stop_frac": [2.0],
        "vpace_filter": [0.7], "breakout_buf": [0.25], "close_confirm": [True],
        "partial_exit_R": [3.0], "trail_bars": [3], "target_R": [5.5],
        "atr_filter": [0.7], "flat_eod": [True], "skip_holidays": [True],
        "be_after_R": [0.0, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0],
    },
    # Adds modest base breadth around the BE scan for an auto search.
    "Medium (BE + nearby base)": {
        "or_bars": [2, 3], "trade_mode": ["First-candle dir"], "stop_frac": [1.5, 2.0],
        "vpace_filter": [0.7], "breakout_buf": [0.25], "close_confirm": [True],
        "partial_exit_R": [2.5, 3.0], "trail_bars": [3, 5], "target_R": [5.5],
        "atr_filter": [0.7], "flat_eod": [True], "skip_holidays": [True],
        "be_after_R": [0.0, 0.8, 1.0, 1.2, 1.5],
    },
}


def _levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R):
    """One out["levels"] entry (return_levels -- see the docstring). Bar numbers are
    absolute indices into the arrays this call was handed. The initial stop is rebuilt
    with the very expression the entry used (entry -/+ risk), so it is the same float.
    be_bar is the bar at whose CLOSE breakeven armed (the stop is `be_stop` from the NEXT
    bar), or None. `trail`/`partial` say the stop can also move in ways not listed here
    (off on the live ORB #314 leg); a consumer must not rest orders from such a row."""
    def _fin(x):
        x = float(x)
        return x if np.isfinite(x) else None
    be_trigger = _fin(be_lvl)
    return {
        "entry_bar": int(i + ek), "side": int(pos), "entry": float(entry), "risk": float(risk),
        "stop": float(entry - risk) if pos > 0 else float(entry + risk),
        "target": _fin(tgt), "be_trigger": be_trigger,
        "be_stop": float(entry) if be_trigger is not None else None,
        "be_bar": int(i + be_k) if be_k >= 0 else None,
        "trail": bool(trail_bars > 0), "partial": bool(partial_exit_R > 0),
    }


def run_backtest(
    opens, highs, lows, closes,
    volumes=None,
    or_bars: int = 2, trade_mode: str = "First-candle dir",
    stop_frac: float = 2.0, vol_filter: float = 0.0, vpace_filter: float = 0.7,
    breakout_buf: float = 0.25, close_confirm: bool = True,
    partial_exit_R: float = 3.0, trail_bars: int = 3, be_after_R: float = 0.0,
    atr_filter: float = 0.7, target_R: float = 5.5,
    flat_eod: bool = True, skip_holidays: bool = True,
    session_in_progress: bool = False,
    day_id=None,
    return_trades: bool = False, _stop_event=None, _pause_event=None,
    return_levels: bool = False,
):
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float);  c = np.asarray(closes, float)
    v = np.asarray(volumes, float) if volumes is not None else None
    n = len(c)
    if n < 10:
        return None
    did = np.asarray(day_id) if (day_id is not None and len(day_id) == n) else None
    if did is None:
        return None

    allow_long  = trade_mode in ("Both", "First-candle dir", "Long Only")
    allow_short = trade_mode in ("Both", "First-candle dir", "Short Only")

    # ── Session boundaries ────────────────────────────────────────────────────
    _sess_bounds = []
    _a = 0
    while _a < n:
        _b = _a
        while _b < n and did[_b] == did[_a]:
            _b += 1
        _sess_bounds.append((_a, _b)); _a = _b

    # ── Half-day / holiday skip (skip_holidays) ───────────────────────────────
    # LIVE opt-in (session_in_progress, default False): a live engine hands this
    # function today's session while it is still being built bar by bar, so the LAST
    # session in `_sess_bounds` is short of the median for a reason that has nothing to
    # do with a holiday. session_in_progress=False (every existing backtest, every
    # sweep/validate call) reproduces the exact behaviour above, unconditionally. The
    # caller (api/cloud_signal.py) sets it True only when the last session is today's
    # AND the market calendar does not list today as a recognised early close -- on a
    # real half day this stays False and the length test still fires exactly as before.
    _holiday_start = set()
    if skip_holidays and len(_sess_bounds) > 4:
        _lens = np.array([b - a for a, b in _sess_bounds], float)
        _half = 0.70 * np.median(_lens)
        _last_sess_idx = len(_sess_bounds) - 1
        for _si, (a, b) in enumerate(_sess_bounds):
            if (b - a) < _half:
                if session_in_progress and _si == _last_sess_idx:
                    continue          # exempt: this is the in-progress final session
                _holiday_start.add(a)

    # ── Vol-regime filter (atr_filter > 0): trailing-only, no look-ahead ──────
    _allow_start = {}
    if atr_filter > 0 and len(_sess_bounds) > 6:
        _srng = np.array([h[a:b].max() - l[a:b].min() for a, b in _sess_bounds], float)
        for _si, (a, b) in enumerate(_sess_bounds):
            if _si < 6:
                continue                          # warm-up → allow
            _recent = _srng[max(0, _si - 5):_si].mean()
            _ref    = np.median(_srng[max(0, _si - 60):_si])
            if _ref > 0 and _recent < atr_filter * _ref:
                _allow_start[a] = False

    # ── V-PACE filter (legal): prior bars vs prior-20-session prefix norm ─────
    _pace_ord, _pace_ref = {}, None
    if vpace_filter > 0 and v is not None and len(_sess_bounds) > 21:
        _pace_ord = {a: si for si, (a, b) in enumerate(_sess_bounds)}
        _K = max(b - a for a, b in _sess_bounds)
        _pref = np.full((len(_sess_bounds), _K + 1), np.nan)
        for _si, (a, b) in enumerate(_sess_bounds):
            _cs = np.cumsum(np.asarray(v[a:b], dtype=float))
            _pref[_si, 1:(b - a) + 1] = _cs / np.arange(1, (b - a) + 1)
        _pace_ref = np.full_like(_pref, np.nan)
        for _si in range(20, len(_sess_bounds)):
            _pace_ref[_si, :] = np.nanmean(_pref[_si - 20:_si, :], axis=0)

    pnl_list, trade_log = [], []
    levels_log = []                      # return_levels only -- parallel to pnl_list
    i = 0
    while i < n:
        if _stop_event is not None and _stop_event.is_set():
            break
        j = i
        while j < n and did[j] == did[i]:
            j += 1
        m = j - i
        if i in _holiday_start:                  # half-day / holiday skip
            i = j; continue
        if _allow_start.get(i, True) is False:   # vol-regime filter skipped this session
            i = j; continue
        if m > or_bars and or_bars >= 1:
            so, sh, sl, sc = o[i:j], h[i:j], l[i:j], c[i:j]
            sv = v[i:j] if v is not None else None
            or_hi = sh[:or_bars].max()
            or_lo = sl[:or_bars].min()
            rng   = or_hi - or_lo
            if rng > 0:
                or_dir = 1 if sc[or_bars - 1] >= so[0] else -1
                buf    = breakout_buf * rng
                up_lvl = or_hi + buf
                dn_lvl = or_lo - buf
                long_ok  = allow_long  and (trade_mode != "First-candle dir" or or_dir > 0)
                short_ok = allow_short and (trade_mode != "First-candle dir" or or_dir < 0)

                pos = 0; entry = 0.0; stop = 0.0; tgt = 0.0; risk = 0.0
                ptgt = 0.0; p_done = False; p_pnl = 0.0; ek = -1
                be_armed = False; be_lvl = np.nan
                be_k = -1                        # bar whose close armed breakeven (return_levels)
                for k in range(or_bars, m):
                    if pos == 0:
                        if close_confirm:
                            up = sc[k] >= up_lvl
                            dn = sc[k] <= dn_lvl
                        else:
                            up = sh[k] >= up_lvl
                            dn = sl[k] <= dn_lvl
                        if not (up or dn):
                            continue
                        # LEGAL v-pace gate — inputs closed BEFORE this bar.
                        if vpace_filter > 0 and _pace_ref is not None and sv is not None and k > 0:
                            _si2 = _pace_ord.get(i)
                            if _si2 is not None and k < _pace_ref.shape[1]:
                                _rf = _pace_ref[_si2, k]
                                if _rf == _rf and _rf > 0 and sv[:k].mean() < vpace_filter * _rf:
                                    continue
                        # legacy look-ahead filter — OFF, kept only for 3.1 parity by hand.
                        if vol_filter > 0 and sv is not None and k > 0:
                            mv = sv[:k].mean()
                            if mv > 0 and sv[k] < vol_filter * mv:
                                continue
                        if long_ok and up:
                            entry = sc[k] if close_confirm else (max(up_lvl, so[k]) if so[k] > up_lvl else up_lvl)
                            risk  = stop_frac * rng
                            stop  = entry - risk
                            tgt   = entry + target_R * risk if target_R > 0 else np.inf
                            ptgt  = entry + partial_exit_R * risk if partial_exit_R > 0 else np.inf
                            be_lvl = entry + be_after_R * risk if be_after_R > 0 else np.nan
                            pos = 1; ek = k; p_done = False; p_pnl = 0.0; be_armed = False; be_k = -1; continue
                        elif short_ok and dn:
                            entry = sc[k] if close_confirm else (min(dn_lvl, so[k]) if so[k] < dn_lvl else dn_lvl)
                            risk  = stop_frac * rng
                            stop  = entry + risk
                            tgt   = entry - target_R * risk if target_R > 0 else -np.inf
                            ptgt  = entry - partial_exit_R * risk if partial_exit_R > 0 else -np.inf
                            be_lvl = entry - be_after_R * risk if be_after_R > 0 else np.nan
                            pos = -1; ek = k; p_done = False; p_pnl = 0.0; be_armed = False; be_k = -1; continue
                    else:
                        # ── BREAKEVEN (the 3.6 lever): armed on a PRIOR bar's close,
                        #    applied here — i.e. from the bar AFTER the arming close.
                        #    Legal: only finished bars are read.
                        if be_armed:
                            stop = max(stop, entry) if pos > 0 else min(stop, entry)
                        # ── Trailing stop: prior bars' extremes only (excludes k).
                        if trail_bars > 0 and (partial_exit_R == 0 or p_done):
                            ts = max(ek, k - trail_bars)
                            if pos > 0:
                                trail_low = sl[ts:k].min() if k > ts else sl[ek]
                                stop = max(stop, trail_low)   # only move up
                            else:
                                trail_high = sh[ts:k].max() if k > ts else sh[ek]
                                stop = min(stop, trail_high)  # only move down

                        if pos > 0:
                            if sl[k] <= stop:                       # stop first (pessimistic)
                                ex_px = so[k] if so[k] < stop else stop   # gap-through
                                raw   = ex_px - entry
                                pnl   = (p_pnl * 0.5 + raw * 0.5) if p_done else raw
                                pnl_list.append(pnl)
                                if return_trades: trade_log.append((i + ek, i + k, pnl, 1, entry, None, float(risk)))
                                if return_levels: levels_log.append(_levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R))
                                pos = 0; break
                            # arm BE off this bar's CLOSE — takes effect next bar.
                            # (checked before the partial's `continue` so a partial-fire
                            #  bar can still arm; ordering is state-neutral this bar.)
                            if be_after_R > 0 and not be_armed and sc[k] >= be_lvl:
                                be_armed = True; be_k = k
                            if not p_done and partial_exit_R > 0 and sh[k] >= ptgt:
                                p_pnl = ptgt - entry; p_done = True; continue
                            if target_R > 0 and sh[k] >= tgt:
                                raw = tgt - entry
                                pnl = (p_pnl * 0.5 + raw * 0.5) if p_done else raw
                                pnl_list.append(pnl)
                                if return_trades: trade_log.append((i + ek, i + k, pnl, 1, entry, None, float(risk)))
                                if return_levels: levels_log.append(_levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R))
                                pos = 0; break
                        else:
                            if sh[k] >= stop:
                                ex_px = so[k] if so[k] > stop else stop   # gap-through
                                raw   = entry - ex_px
                                pnl   = (p_pnl * 0.5 + raw * 0.5) if p_done else raw
                                pnl_list.append(pnl)
                                if return_trades: trade_log.append((i + ek, i + k, pnl, -1, entry, None, float(risk)))
                                if return_levels: levels_log.append(_levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R))
                                pos = 0; break
                            if be_after_R > 0 and not be_armed and sc[k] <= be_lvl:
                                be_armed = True; be_k = k
                            if not p_done and partial_exit_R > 0 and sl[k] <= ptgt:
                                p_pnl = entry - ptgt; p_done = True; continue
                            if target_R > 0 and sl[k] <= tgt:
                                raw = entry - tgt
                                pnl = (p_pnl * 0.5 + raw * 0.5) if p_done else raw
                                pnl_list.append(pnl)
                                if return_trades: trade_log.append((i + ek, i + k, pnl, -1, entry, None, float(risk)))
                                if return_levels: levels_log.append(_levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R))
                                pos = 0; break
                if pos != 0:                                        # EOD flat
                    raw = (sc[-1] - entry) if pos > 0 else (entry - sc[-1])
                    pnl = (p_pnl * 0.5 + raw * 0.5) if p_done else raw
                    pnl_list.append(pnl)
                    if return_trades: trade_log.append((i + ek, j - 1, pnl, 1 if pos > 0 else -1, entry, None, float(risk)))
                    if return_levels: levels_log.append(_levels_row(i, ek, pos, entry, risk, tgt, be_lvl, be_k, trail_bars, partial_exit_R))
        i = j

    if not pnl_list:
        return None
    pnls = np.array(pnl_list, float)
    wins = pnls[pnls > 0]; losses = pnls[pnls < 0]
    gw = float(wins.sum()); gl = float(-losses.sum())
    cum = np.cumsum(pnls); peak = np.maximum.accumulate(cum)
    out = {
        "total_pnl": float(pnls.sum()), "num_trades": int(len(pnls)),
        "win_rate": float(100.0 * len(wins) / len(pnls)) if len(pnls) else 0.0,
        "profit_factor": (gw / gl) if gl > 1e-9 else (float("inf") if gw > 0 else 0.0),
        "max_drawdown": float((cum - peak).min()) if len(cum) else 0.0,
        "avg_pnl": float(pnls.mean()), "wins": int(len(wins)), "losses": int(len(losses)),
    }
    if return_trades:
        out["trades"] = trade_log
    if return_levels:
        out["levels"] = levels_log
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Smoke test: (1) be_after_R=0 must be BIT-IDENTICAL to ORB_3_4.py on the #230
# champion params; (2) be_after_R>0 must actually change results.
# Run:  python augur_strategies/ORB_3_6.py
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import os, sys
    import importlib.util as ilu
    import pandas as pd

    ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    MASTER  = os.path.join(ROOT, "augur_uploads", "NOADJ_NQ_5m_RTH.csv")
    if not os.path.exists(MASTER):
        print("NQ master not found at", MASTER); sys.exit(1)

    df  = pd.read_csv(MASTER)
    dt  = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    df["day_id"] = pd.factorize(dt.dt.date)[0]
    df = df.sort_values("time").reset_index(drop=True)

    spec = ilu.spec_from_file_location("_orb34", os.path.join(ROOT, "augur_strategies", "ORB_3_4.py"))
    base = ilu.module_from_spec(spec); spec.loader.exec_module(base)

    C230 = dict(or_bars=2, trade_mode="First-candle dir", stop_frac=2.0, breakout_buf=0.25,
                close_confirm=True, partial_exit_R=3.0, trail_bars=3, target_R=5.5,
                atr_filter=0.7, vpace_filter=0.7, flat_eod=True, skip_holidays=True)
    args = (df["open"].values, df["high"].values, df["low"].values, df["close"].values)
    kw = dict(volumes=df["volume"].values, day_id=df["day_id"].values, return_trades=True)

    r0 = base.run_backtest(*args, **kw, **C230)
    r1 = run_backtest(*args, **kw, **C230, be_after_R=0.0)
    same = (r0["num_trades"] == r1["num_trades"]
            and abs(r0["total_pnl"] - r1["total_pnl"]) < 1e-9)
    print("be=0 parity vs ORB_3_4: %s  (n %d vs %d, pnl %.4f vs %.4f)" % (
        "PASS" if same else "FAIL", r0["num_trades"], r1["num_trades"],
        r0["total_pnl"], r1["total_pnl"]))

    r2 = run_backtest(*args, **kw, **C230, be_after_R=1.0)
    print("be=1.0 changes results: %s  (pnl %.1f -> %.1f, DD %.1f -> %.1f)" % (
        "PASS" if abs(r2["total_pnl"] - r1["total_pnl"]) > 1e-9 else "FAIL",
        r1["total_pnl"], r2["total_pnl"], r1["max_drawdown"], r2["max_drawdown"]))
    sys.exit(0 if same else 1)
