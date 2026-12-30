"""Shadow paper trading — the always-on runner re-runs the two crowned strategies on
each day's fresh intraday data and logs the trades the engine WOULD have taken.

Nothing here ever touches real money or a broker; this is a pure "would-have-traded"
shadow log written to Firestore (users/{uid}/paper_trades + users/{uid}/paper_reports)
plus a per-uid state doc (users/{uid}/meta/paper_state) that gates the once-a-day run.

Data flow per leg:
  1. Load the leg's master CSV (augur_uploads/*.csv) via find_master/load_master_arrays,
     sliced from ~150 calendar days before "today" (warm-up headroom for ema_len=390 on
     1m ENGU-Q) up to whatever the master already has.
  2. Read the NinjaTrader AddOn's live 10s CSV (C:\\EdgeLog\\ohlc_addon\\NQ_10s.csv,
     fallback C:\\EdgeLog\\ohlc\\NQ_10s.csv), resample to the leg's timeframe, filter to
     RTH (09:30-16:00 America/New_York), and keep only bars strictly AFTER the master's
     last bar — i.e. only the fresh tail the master doesn't have yet.
  3. Append that tail to the loaded arrays IN MEMORY (the master file on disk is never
     touched) and hand the combined arrays to run_backtest(..., return_trades=True).
  4. Trades with an entry date on/after PAPER_START are the "paper" trades; anything
     from the warm-up history before that is discarded.

Everything here is exception-proof by design (try/except around every stage) — a data
hiccup must never take down the runner's watch loop.
"""
import json
import os
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd

from augur_engine.data import find_master, load_master_arrays
from augur_engine.engine import run_backtest
from augur_engine.keel_share import shared_learning
from .util import json_safe
from . import paper_exitday as _xd
from . import live_safety as _ls
from . import paper_leg_params as _plp

# ── crowned legs ─────────────────────────────────────────────────────────────────
# First trading day shadow trades are logged for. Anything with an entry before this
# (e.g. the warm-up history the engine needs to even start emitting signals) is dropped.
PAPER_START = "2026-08-11"

# ── roll-splice artifact marks (ROLL_AUDIT.md, "Urgent (live/paper)" item 1; 4.5.4) ──
# The September 2026 contract roll landed an in-bar Sep->Dec splice inside the 09-14
# 11:30 ET bar; every leg re-reads the unadjusted master every night, so the fake trades
# it produced (a 09-14 NOISE-family long, a 09-16 ORB long, a 09-16 ORB_R6 long) are
# re-upserted forever until the master tail itself is repaired. The owner call was to
# KEEP them (never delete a paper trade) but mark them, in a way that survives the
# nightly re-upsert. ROLL_ARTIFACTS below is the committed flag list this file checks on
# every trade doc it writes; the file itself carries the ROLL_AUDIT citation and the
# recorded P&L for each entry, matched to Firestore on 2026-09-26 by tools/mark_roll_artifacts.py.
ROLL_ARTIFACTS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "tools", "data", "paper_roll_artifacts.json")


def _load_roll_artifacts(path=None, part="entries"):
    """{(leg, entry_unix): entry-dict} from the committed roll-splice flag list.

    Matched purely on (leg, entry_unix) -- NOT on recorded_pnl_usd -- so the mark stays
    even if a data refresh changes the recomputed P&L of the trade. Never raises: a
    missing or unparsable file just means nothing gets flagged, not a broken nightly run.
    """
    out = {}
    try:
        with open(path or ROLL_ARTIFACTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        for e in data.get(part) or []:
            leg, eu = e.get("leg"), e.get("entry_unix")
            if leg is not None and eu is not None:
                out[(leg, int(eu))] = e
    except Exception:
        pass
    return out


# Loaded once at import time, same as every other static config in this file -- a
# runner restart is what picks up an edit, exactly like every other constant here.
ROLL_ARTIFACTS = _load_roll_artifacts()
# Same file, two more lists (owner yes to question 24, 2026-12-27). "cleared": a trade that LOST its mark; the doc is
# written with merge=True, so dropping the entry alone would leave the old mark standing. "sizes": trades whose
# 1% risk size had read a contract switch as a market move; the nightly replay makes the wrong size again every time.
ROLL_CLEARED = _load_roll_artifacts(part="cleared")
SIZE_FIXES = _load_roll_artifacts(part="sizes")


def _with_size_fixes(key, trades):
    """The leg's trades with the corrected sizes of SIZE_FIXES. Points stay, dollars follow the size. The input is not
    changed; a trade that is not on the list comes back as the same object."""
    out = []
    for t in trades:
        fix = SIZE_FIXES.get((key, int(t["entry_dt"].timestamp())))
        size = float(t.get("size") or 0.0)
        if fix and size > 0:
            new = float(fix["size"])
            t = dict(t, size=new, pnl_usd=float(t["pnl_usd"]) * new / size)
        out.append(t)
    return out

# MANUAL EXITS (2026-10-09, MANAGER #135). When the live NinjaTrader trade behind a shadow row was closed
# by a person rather than by the strategy (10-08: a feed flap disabled NOISE, its short missed the 15:55 ET
# close and was bought back by hand the next morning), the row keeps the ENGINE's numbers and carries the
# story as `manual_exit`. Same committed-list pattern and (leg, entry_unix) key as ROLL_ARTIFACTS.
MANUAL_EXITS_PATH = os.path.join(os.path.dirname(ROLL_ARTIFACTS_PATH), "paper_manual_exits.json")
MANUAL_EXITS = _load_roll_artifacts(MANUAL_EXITS_PATH)

# ── BACKFILL vs FORWARD (owner 2026-08-16: "are you just assuming they were live
#    from the get go?") ────────────────────────────────────────────────────────────
# No, and the board must not imply it. run_shadow re-runs the WHOLE window since
# PAPER_START against master data every night, so the day a leg is added it instantly
# produces trades going back to PAPER_START. Those trades are a BACKTEST -- nothing
# watched them happen -- and showing them beside a leg that has genuinely been running
# since 2026-08-11 makes a config added this morning look like a fortnight of evidence.
#
# So every leg carries the date its CURRENT config went on the board, and any trade
# before it is stamped backfill=True. This is not bookkeeping pedantry: a gated leg is
# judged against a pre-registered claim with a date on it, and a claim you can test on
# data that already existed when you wrote it is not a forward test.
#
# ORB is in here at 08-16 too. Its trades predate that, but its CONFIG does not -- the
# leg was swapped off the retired look-ahead #125 cut on 2026-08-16, so its Aug-11 and
# Aug-12 trades were produced by a config that was not on the board when they happened.
LEG_LIVE_FROM = {
    "ENGUQ":     "2026-08-17",   # config swapped RTH #149 -> ETH #226
    "ENGUQ_L50": "2026-08-18",   # leg added: #226 config + shallow limit 0.50 ATR (#249)
    "ENGUQ_ER":  "2026-08-21",   # #265 efficiency-gated config REPLACES the #226 raw leg
    "ENGUQ_ER_H": "2026-08-21",  # its crowned hybrid (logistic@0.55), gated overlay
    "NOISE":     "2026-08-11",   # genuinely forward since PAPER_START
    # ORB legs were swapped #230 -> #234 on the EVENING of 2026-08-21, after that session had
    # closed and after its nightly shadow run. A 2026-08-21 trade therefore was not watched
    # under this config, so the first FORWARD session is the next trading day, 2026-08-24.
    "ORB":       "2026-08-24",   # config swapped #230 -> #234 (crown followed into paper)
    # Crowned by the owner on 2026-09-05 and added the same day. The swap happened DURING
    # the 09-05 session, so that session was not watched under this config end to end; the
    # first fully forward session is the next trading day.
    "ORB_R6":    "2026-09-08",   # leg added: run #314 takes the ORB crown from #234
    # Added on Sunday 2026-09-27 with the market closed, so the next session is watched end to end.
    "ORB_257":   "2026-09-28",   # run #257 (owner-starred, most ORB money) beside ORB_R6 and the ORB control
    # Added on the evening of 2026-09-30, after that session and its nightly run, so 10-01 is the first
    # session watched end to end.
    "ORB_239":   "2026-10-01",   # run #239 (#234 with breakeven 0.8R) - owner Q6: SHADOW FIRST for BOOK #463
    # DIP forward shadows (owner GO via MANAGER 2026-10-02; pre-registered docs/DIP_FORWARD.md). Added on
    # Friday 2026-10-02, so Monday 10-05 is the first session counted. Nothing earlier is forward evidence.
    "DIP_ES_452": "2026-10-05",  # run #452 (NQDIP_1_3 on ES), frozen - the fresh lockbox DIP is parked for
    "DIP_NQ_433": "2026-10-05",  # run #433 (NQDIP_1_2 on NQ), frozen
    "ORB_H":     "2026-08-24",   # gate re-based on #234 (its own crowned rf@0.45, re-calibrated)
    "NOISE_225": "2026-08-16",   # leg added
    "NOISE_H":   "2026-08-16",   # gate added; the pre-registered claim starts here
    "NOISE_H_RF": "2026-08-16",  # owner's pick, added the same day
    "NOISE_SBS": "2026-08-21",   # leg added the day the owner crowned run #241; retired 08-23
    "NOISE_304": "2026-09-06",      # the crown moved to run #304; leg added the same day
    "NOISE_422": "2026-09-28",      # leg added: BOOK #449 adopted over #366 (re-run #463); its NOISE leg is run #422
    "NOISE_SBS_V90": "2026-08-23",  # leg added the day the owner crowned run #243
    "NOISE_SBS_V90_H": "2026-08-24",  # its run-#243 gate overlay (et@0.50), forward test only
    "NOISE_SBS_V90_T": "2026-08-24",  # its run-#243 size TILT (xgb/tier), forward test only
    "NOISE_SBS_V90_K": "2026-09-08",
    "ENGUQ_309_K": "2026-09-08",
    "NOISE_SBS_V90_K6": "2026-09-08", # KEEL v6 (v5 schedule + fast-distrust ledger) on the same crown, forward test only
    "NOISE_SBS_V90_K7": "2026-09-08", # KEEL v7 (v6 + shade when wrong) on the same crown, forward test only
    "NOISE_SBS_V90_K8": "2026-09-08", # KEEL v8 (symmetric shade, 50-trade fast window) on the same crown, forward test only
    "NOISE_SBS_V90_K9": "2026-09-08", # KEEL v9 (v8-100 x compression 1.5x) on the same crown, forward test only
    "NOISE_SBS_V90_C15": "2026-09-08", # raw x compression 1.5x, NO model - the attribution control for K9
    "TTM_299": "2026-09-09",  # TTM Squeeze crown (run 299) as the book diversifier leg, 3 ES in BOOK 336
    "TTM_299_T": "2026-09-10", # the same leg with the VALIDATED deep-squeeze size tilt (run 340) - TTM_299 is its control
    "TTM_299_SS": "2026-09-10", # the same leg again with the VALIDATED structural stop (run 353) - TTM_299_T is its control
    "TTM_299_SSOF2": "2026-09-10", # the same leg with BOTH later validated changes (runs 368 + 364) - TTM_299_SS is its control
    "TTM_299_SSO": "2026-09-24",  # the open-bar tilt ALONE (run 368) - one half of the combined leg, for attribution
    "TTM_299_SSF2": "2026-09-24", # the later fade ALONE (run 364) - the other half; the four TTM legs now form a 2x2
    "TTM_299_SSL": "2026-09-24",  # the structural stop at the LOOSER verification length (run 352) - 41 trades a year
    "TTM_299_SSOF2R": "2026-09-28",  # run 369 with the ROLL GUARD, at 369s own cell - shadow beside TTM_299_SSOF2
    "TTM_299_SSOF2R5": "2026-09-28", # the ROLL GUARD at run 428s crowned cell (entry cutoff 5) - the STAGED book leg
    "TTM_458_KEEL": "2026-09-29",    # SHADOW: roll-safe TTM #458 (3/4/7) x KEEL v12 frozen at 2025-07-01 (owner via MANAGER 09-28)
    "NOISE_SBS_V90_C15G": "2026-09-09", # raw x compression 1.5x on the VALIDATED gate (30m / len 16 / ratio 1.15, run 333) - owner ask 2026-09-08
    "NOISE_555_K12": "2026-11-23",  # run #555 set 1 (NOISE #422 x frozen v12 fixed tilts) x KEEL v12 - the NT leg N5
    "NOISE_545_K12": "2026-11-23",  # run #545 set 1 (CT304H KFX: squeeze 2.75x x Friday 2.0x) x KEEL v12 - the NT leg N6
    "NOISE_SBS_V90_K12": "2026-09-09", # KEEL v12 = v11 x HALF SIZE before the FOMC statement (the Fed's own calendar)
    "ORB_R6_C15FE": "2026-09-09",     # ORB crown x compression x Friday x FOMC-morning 0.5x (the event hole is not NOISE-only)
    "ENGUQ_309_CDE2": "2026-09-09",   # + the pre-08:30 CPI/payrolls window (ETH only - an RTH leg has no such bars)
    "ENGUQ_309_CDE": "2026-09-09",    # ENGU-Q crown x depth-graded compression x FOMC-morning 0.5x
    "NOISE_SBS_V90_K11": "2026-09-08", # KEEL v11 = v10 x 1.5 Friday (a-priori day tilt) on the same crown, forward test only
    "ORB_R6_C15F": "2026-09-08",      # ORB crown x compression 1.5x x Friday 1.5x (LB $102k -> $123k at DD +1.8%, 8/10 WF years)
    "ENGUQ_309_CD": "2026-09-08",     # ENGU-Q crown x DEPTH-graded compression (2x when ratio<0.85, 1.5x on): LB $110k -> $115k at DD 10% BETTER
    "ORB_R6_C15": "2026-09-08",       # the ORB crown x compression 1.5x, no model (the tilt travels: LB $87k -> $102k at identical DD)
    "ENGUQ_309_C15": "2026-09-08",    # the ENGU-Q crown x compression 1.5x, no model (LB $86k -> $110k at better DD)
    "ENGUQ_309_K9": "2026-09-08",     # KEEL v9 on the ENGU-Q crown (WF $576k vs $471k at BETTER DD; LB = the tilt alone)      # KEEL overlay on the ENGU-Q crown, forward test only (added 09-06)  # KEEL overlay on the same crown, forward test only (added 09-06, a Sunday)
    # The ETF dip book (run #332) shadow leg. STOCKS account, daily bars, seven ETF legs
    # pooled into one row -- see api/etf_book_shadow.py. Everything before this date is a
    # backtest re-run of a book validated on 2026-09-08, not forward evidence.
    "ETFBOOK_332": "2026-09-09",
    # Round 62 forward shadow arms: judged ONLY on bars after the owner's GO (2026-09-29),
    # so the first counted session is 2026-09-30. Nothing earlier is evidence for these two.
    "ENGUQ_335_S1": "2026-09-30",
    "ENGUQ_335_S2": "2026-09-30",
    "ENGUQ_335_VC": "2026-09-08",  # run #335's OWN best cell, forward test beside the crown (owner: "go for all")
    "ENGUQ_335": "2026-09-08",  # NEW FAMILY CROWN (owner 2026-09-08: "crown R2 once the validate
                                # passes, swap the paper leg"); #309 below stays as the control
    "ENGUQ_309": "2026-09-05",  # NEW FAMILY CROWN (owner: "crown #309 and swap the paper
    # leg to it"); ENGUQ_ER / ENGUQ_ER_H / ENGUQ_L50 keep their own dates unchanged --
    # this is an addition, not a swap-in-place.
}

# NQ contract multiplier ($/point) — same value augur_engine/book.py's _MULT table and
# tools/t5_runboard.py / tools/book_smoke.py use for NQ.
_NQ_MULT = 20.0
# NQ round-trip cost in POINTS — same value tools/t5_runboard.py's leg_trades() and
# tools/book_smoke.py use for both the ORB and ENGU-Q NQ legs (commission+slippage,
# see ORB.md: "cost_pts = 0.533 (NQ, mult 20)").
# ES contract multiplier and round-trip cost in points - the house ES convention
# (tools/orb_hunt4.py, tools/ttmsqz_round6_parts.py, BOOK run 336).
_ES_MULT = 50.0
_ES_COST_PTS = 0.363
_NQ_COST_PTS = 0.533
# ENGU-Q #335 family (owner decision 2026-10-05 12:40 MST, MANAGER inbox #74, option (a)): these legs
# trade the overnight session, and BOOK #463 charges ENGU-Q its 24-hour cost of 0.783 points a round
# trip on the roll-corrected master db_adj_eth. The paper legs used 0.533 on the no-adjust master, so
# around every contract roll they took trades #463 never would (GUARD r1 dry run: 1 of 13 matched).
# Both now follow #463. Every leg is rebuilt from its master each night, so the whole forward record
# restates in one go (one board note). Live NinjaTrader orders are unchanged: the NT strategy trades
# its own single-contract chart, which already behaves like the roll-corrected master.
# WATCH at the December roll (~2026-12-10): the 10s tail must still pass _capture_tail_contract_check.
_ENGUQ_COST_PTS = 0.783
_ENGUQ_MASTER = "db_adj_eth"

# ORB leg params: ORB_125 is defined inline in tools/t5_runboard.py (line ~26), a
# top-level research SCRIPT that runs full 16yr backtests as a side effect of being
# imported — not safe to import from. Copied here verbatim instead (source: tools/
# t5_runboard.py ORB_125) MINUS partial_exit_R/trail_bars: t5_runboard.py actually
# runs this dict against ORB_3_1.py (the richer partial/trailing-stop version), but
# this leg is pinned to ORB_3_0.py — the deliberately-stripped "5 knob" deployable
# (see that file's own docstring) whose run_backtest() has no partial_exit_R or
# trail_bars parameter at all (TypeError if passed); the other knobs are identical.
# RETIRED 2026-08-16: this was run #125's no-trail cut, whose volume filter is the
# LOOK-AHEAD one (2026-08-11 audit) -- the shadow numbers it produced were never
# live-achievable, so forward-testing it measured nothing you could ever trade. Kept only
# as a named reference for old reports that cite it.
ORB_125_RETIRED = dict(or_bars=1, trade_mode="Both", stop_frac=0.75, vol_filter=1.25,
                       breakout_buf=0.0, target_R=0.0, flat_eod=True)

# RETIRED 2026-08-21: run #230 (ORB-40) was the crown from 2026-08-13 to 2026-08-21 and the
# paper ORB config from 2026-08-16 to 2026-08-21. Kept only so old daily reports resolve.
ORB_230 = dict(or_bars=2, trade_mode="First-candle dir", stop_frac=2.0, atr_filter=0.7,
               vpace_filter=0.7, close_confirm=True, breakout_buf=0.25, trail_bars=3,
               target_R=5.5, partial_exit_R=3.0, flat_eod=True, skip_holidays=True)

# The current ORB crown: run #234 (ORB-42), ORB_3_6_C2.py. Same entry machinery as #230
# (OR 2, first-candle direction, CLOSE-CONFIRMED, buf 0.25, stop 2.0, v-pace 0.7, ATR 0.7)
# with the SIMPLER exit: ride to 5.5R with breakeven at 1.0R, partial and trail OFF. Two
# fewer knobs than #230 and better on every axis ($389,874 vs $348,129; DD $29,142 vs
# $35,474; lockbox $88,943 PF 1.45 vs $64,575 PF 1.31; WF 7/8 both). PASS 6/6, ES transfer
# PASS. The open Auto-Validate of the same space (run #264, 353 configs) could not find it
# and its own pick FAILED the lockbox, which is the point of pinning. Owner crowned it as
# the baseline 2026-08-21 and asked for paper to follow. Params copied from run #234.
ORB_234 = dict(or_bars=2, trade_mode="First-candle dir", stop_frac=2.0, atr_filter=0.7,
               vpace_filter=0.7, close_confirm=True, breakout_buf=0.25, trail_bars=0,
               target_R=5.5, partial_exit_R=0.0, be_after_R=1.0, flat_eod=True,
               skip_holidays=True)

# THE ORB CROWN as of 2026-09-05 (owner: "if 314 is best crown it"). Run #314, validated
# from ORB_3_6_R6.py: PASS on all seven checks, walk-forward 7 of 8 folds, lockbox $92,102
# at PF 1.561, and the ES transfer leg 1.019 PASS -- the leg runs #294/#297/#298 never ran.
#
# WHY IT TOOK THE CROWN, and it is NOT the headline number: it makes about 5% LESS money
# than #234 over the last five years ($319,297 vs $336,961). It wins on RISK. Annualised
# MAR 2.79 vs 2.37 over five years and 3.19 vs 2.38 over three, on a $22,925 drawdown
# against $28,502, with a worst rolling twelve months of +$19,036 against -$8,200.
#
# DO NOT justify it on EV R. Its EV R does read higher (0.249 vs 0.211 over five years) but
# tools/orb_pick.py showed EV R is gameable across this exact knob: the breakeven sets the
# average loss, which is EV R's denominator, so an earlier trigger scratches trades and
# inflates EV R while LOSING money (be 0.10 reads EV R 0.559 on $235,084 of net). The
# defensible claim is the drawdown, not the expectancy.
#
# COST OF THE CHOICE, stated so the paper board is read correctly: it trades LESS than the
# outgoing crown -- 152 trades a year against 166, 59% of sessions against 65%, and a
# longest drought of 28 calendar days against 13. Silence is expected behaviour here.
ORB_314 = dict(or_bars=2, trade_mode="First-candle dir", stop_frac=2.5, atr_filter=0.75,
               vpace_filter=0.8, close_confirm=True, breakout_buf=0.25, trail_bars=0,
               target_R=5.0, partial_exit_R=0.0, be_after_R=0.5, flat_eod=True,
               skip_holidays=True)

# RUN #257 (added 2026-09-27, owner via MANAGER: "stage as much as you can"). The ORB configuration
# with the most money: most walk-forward money in the family ($339,110 against #234's $310,678) and
# the most money by calendar year (+$26,507 over #234, ahead in the four biggest years), starred by
# the owner. It is #234 with three knobs moved one way - hold the trade open wider and gate it less:
# stop 2.5x the range, breakout buffer 0.30, volatility filter 0.50. FORWARD EVIDENCE ONLY: it is NOT
# the crown (that stays #314) and not in any book figure.
#
# Two findings travel with it. (a) Run #421 re-fitted this region inside every walk-forward fold and
# PASSED, earning more than #314's region under the same test - but the cell it crowned lost $33k
# against #257's own cell in the lockbox, so the leg runs #257 FROZEN, never a re-tuned cell.
# (b) Its volatility filter at 0.50 has not removed a trade since July 2021 (round 59), so on today's
# tape it behaves as #266 (filter off); expect it to trade on days the 0.70/0.75 legs sit out.
#
# Reproduced to the cent before this was written, through ORB_3_6_E1.py with exactly these params on
# run #257's window and master: 2,751 trades, $416,381.84; lockbox 171 trades, 4,570.232 points
# ($91,404.64) at PF 1.501873 - run #257's stored figures.
ORB_257 = dict(or_bars=2, trade_mode="First-candle dir", stop_frac=2.5, atr_filter=0.5,
               vpace_filter=0.7, close_confirm=True, breakout_buf=0.30, trail_bars=0,
               target_R=5.5, partial_exit_R=0.0, be_after_R=1.0, flat_eod=True,
               skip_holidays=True)

# RUN #239 (added 2026-09-30, owner's Q6 call via MANAGER: SHADOW FIRST). The ORB control #234 with ONE
# change - the breakeven trigger moves from 1.0 to 0.8 of the risk. ORB round 63 found it is the only ORB
# leg that clears the pre-registered bar inside the adopted BOOK #463 (walk-forward ROC at a $30k daily-
# valued drawdown 101.9 vs 94.0 %/yr, lockbox 158.7 vs 155.5, Sortino better in both), and the Frontier
# lane reproduced that to the cent as run #478. BOOK #463 keeps #234 until this shadow reads; the Frontier
# lane runs the matching book shadow line off this leg. FORWARD EVIDENCE ONLY - no orders, not the crown,
# not in any book figure. ORB (#234) is its exact matched control: same entries, only the breakeven differs.
#
# Reproduced to the cent before this was written, through ORB_3_6_BE08.py with exactly these params on run
# #239's window and master: 2,607 trades, $394,864.38; lockbox 178 trades, 4,713.376 points ($94,267.52)
# at PF 1.494888 - run #239's stored figures.
ORB_239 = dict(ORB_234, be_after_R=0.8)

# DIP FORWARD SHADOWS (added 2026-10-02, owner GO via MANAGER on TV's proposal; bar pre-registered in
# docs/DIP_FORWARD.md before any forward trade). DIP is parked for ROC (owner 2026-09-29) "until new data or a
# fresh lockbox exists"; the ES/NQ lockboxes to 2026-08-24 are read, so these legs BUILD the fresh lockbox.
# Each is its run's frozen champion, nothing re-fitted. The files size themselves ($100k notional in whole
# micros) and return DOLLARS with their costs inside (cost_pts 0, mult 1), remove contract-roll offsets
# themselves at the true switch bar (they must run on the NO-ADJUST master - the default lookup), and hold
# for days with no stop. NO ORDERS: not on NinjaTrader, not on Webull, not in any book figure.
# Reproduced to the cent through the engine on each run's own window before this was written.
DIP_ES_452 = dict(cap_hold=4, cap_mult=1.0, cap_q=0.25, cost_bps=2.0, cost_pts_rt=0.783, dbl_n=4,
                  gap_atr=1.0, gap_hold=2, ibs_exit=0.9, ibs_hold=8, ibs_thr=0.1, notional=100000,
                  pb_ema=5, pb_hold=13, rsi_exit=4, rsi_len=2, rsi_thr=25, streak_hold=5, streak_n=2,
                  trend_len=300, use_cap=True, use_dbl=True, use_gapdn=True, use_ibs=True, use_pb=True,
                  use_rsi=True, use_streak=False)
DIP_NQ_433 = dict(cap_hold=7, cap_mult=1.5, cap_q=0.4, cost_bps=2.0, cost_pts_rt=0.783, dbl_n=3,
                  notional=100000, pb_ema=5, pb_hold=9, rsi_exit=6, rsi_len=2, rsi_thr=20, trend_len=300,
                  use_cap=True, use_dbl=True, use_pb=True, use_rsi=True)

# ENGU-Q leg params: NQ_DEPLOY_PARAMS_149 is a clean module-level constant in
# augur_strategies/ENGUQ_1M_1_0.py — import it directly.
from augur_strategies import ENGUQ_1M_1_0 as _enguq  # noqa: E402
ENGUQ_149 = dict(_enguq.NQ_DEPLOY_PARAMS_149)

# ENGU-Q ETH -- the config run #226 certified, and the one this leg should have been
# testing all along (owner 2026-08-17: "ENGUQ is suppose to be ETH right?").
#
# BACKTESTING_STACK.md, 2026-08-13, in its own words: #226 is "formally certified as the
# PRIMARY DEPLOYMENT CANDIDATE" and "the only ENGU-Q variant whose backtest matches live
# behaviour", because the RTH champion "loses $178,340 to a real 24h stop; ETH manages the
# night". The RTH leg's numbers assume a position can sit through the overnight session
# with no stop -- which is not a thing you can actually trade. The same entry names the
# remaining gate before adoption as "paper-forward leg", i.e. exactly this.
#
# The params are the frozen clock-scaled #149 transfer (time lookbacks x3.54 for the 24h
# tape: ema 390->1380, tl 48->170, atr 30->106), copied from run #226's best_params.
ENGUQ_226_ETH = dict(ema_len=1380, tl_len=170, atr_len=106, buf_atr=0.9, vol_mult=0.8,
                     stop_mult=1.0, trail_frac=2.5, regime_len=0, min_brk=1.3,
                     breakeven_R=1.5, act_R=2.5)

# ENGU-Q ETH + SHALLOW LIMIT 0.50 ATR -- run #249 (ENGU-Q-27), owner-adopted 2026-08-18.
#
# Identical to ENGUQ_226_ETH in every knob; the ONLY difference is limit_atr=0.5, which
# replaces the signal-bar-close fill with a resting limit 0.5 x ATR below that close,
# scanned up to 10 bars, gap-honest (a bar that opens through the limit fills at the open,
# never at an untouchable price), and NO TRADE if it never fills.
#
# Why this leg exists: auto-validate #249 returned checks 5/5 with the lockbox HELD and the
# ML gate agreeing (LOCKBOX HELD). Full window 2,924 trades / $513,008 / PF 1.401 vs the
# #226 control's 2,843 / $434,721 / PF 1.332. Profit factor is scale-invariant, so a PF that
# rises with limit depth (1.332 -> 1.358 at 0.20 -> 1.401 at 0.50) is a genuine trade-quality
# improvement, not leverage. Lockbox PF 1.674 vs 1.493.
#
# HONEST CAVEATS, both recorded so the forward test is read correctly:
#   (a) Entering lower against the SAME swing-low stop widens per-trade risk, so drawdown
#       scales with profit: net/DD 8.32 vs the control's 8.62. This buys quality, not a
#       better risk-adjusted ratio, and it FAILS the pre-registered net/DD >= 9.50 bar.
#   (b) The validate report's lockbox is graded by a warm-start reload that carries no open
#       position or pending limit across the boundary, so it takes trades the continuous run
#       had blocked (222 vs 198). Continuous, entry-sliced lockbox is $126,069 / PF 1.674;
#       the report's more conservative $112,088 / PF 1.554 also passes.
#
# A resting limit is also the most executable entry this project has tested -- you place the
# order and wait, rather than needing a fill at a bar's closing print.
ENGUQ_LIM50 = dict(ENGUQ_226_ETH, limit_atr=0.5)

# ENGU-Q ETH + EFFICIENCY GATE -- run #265 (ENGU-Q-28), owner-adopted to paper 2026-08-21
# ("replace the old enguq"). Identical to ENGUQ_226_ETH in every knob; the ONLY addition is
# a momentum-quality floor: the Kaufman efficiency ratio of the last 60 one-minute closes
# (net move divided by path length) must be at least 0.25 on the signal bar. Signals that
# fire out of churn are skipped; nothing about stop, trail or exit changes.
#
# Why it replaced #226 rather than running beside it: #265 is the first confirmation gate
# in this project's history to survive a pre-registered bar. Validate #265: checks 5/5,
# walk-forward 8/8 (the first ENGU-Q variant ever to hold every fold), lockbox HELD at
# $135,983 / PF 2.29 on the report basis ($146,231 / PF 2.65 continuous, entry-sliced).
# Full window vs the #226 control: trades 2,843 -> 1,336, net $434,721 -> $486,413,
# PF 1.332 -> 1.597, and the top-10 concentration FALLS 0.78 -> 0.70. The PF gain holds
# in all four eras and wins 96.4% of 5,000 paired block bootstraps.
#
# Caveats, so the forward test is read correctly: only ~67-83 lockbox trades; the plateau
# is ONE-SIDED (er_th 0.30 collapses the lockbox -- never raise the floor); and it pairs
# better with the raw entry than with the limit-0.50 entry, so this leg is the RAW entry.
ENGUQ_ER25 = dict(ENGUQ_226_ETH, er_len=60, er_th=0.25, limit_atr=0.0)

# Its crowned hybrid gate. Run #265 crowned logistic@0.55 by the standing pre-registered
# rule (net dollars within 80%-of-best MAR, pre-lockbox only). HONEST READ of the card:
# the ML overlay did NOT beat ungated on the held-out year (gated recovery 5.69 vs ungated
# 5.86; gated 48 trades / PF 2.69 vs ungated 67 / PF 2.65) -- the card says "LOCKBOX
# FAILED" for that reason. So this leg is a pre-registered forward TEST of the crowned
# hybrid, not a crown: the claim is that from 2026-08-21 ENGUQ_ER_H beats its exact
# control ENGUQ_ER on recovery factor. If it does not, the overlay adds nothing to an
# already-gated signal and should be dropped. The rf hybrid on the same card (LB PF 5.80
# on 22 trades) was NOT chosen: its PRE-lockbox row is worse than ungated (PF 1.27 vs
# 1.56), so picking it would be hindsight, exactly the NOISE_H mistake documented above.
# size_norm / recycle_factor calibrated by tools/paper_gate_calibrate.py on 2026-08-21.
ENGUQ_ER_GATE = {"mode": "hybrid", "model": "logistic", "threshold": 0.55,
                 "size_norm": 1.697185, "recycle_factor": 1.877809, "source_run": 265}

# ENGU-Q ETH -- run #309, the NEW FAMILY CROWN (owner, 2026-09-05: "crown #309 and swap
# the paper leg to it"). Same strategy file as the efficiency-gated leg above
# (ENGUQ_1M_ETH_ER_1_0.py) but a DIFFERENT cell in that file's search space -- er_th=0.0,
# i.e. the efficiency gate is OFF here. This is not the #265 config with one knob
# changed; it is a distinct champion out of the same file's parameter space, picked by
# the family's EV R / R-YR yardstick (memory `edgelog-round6-evr-ryr`).
#
# Params are run #309's own best_params, read straight from its Firestore run doc
# (users/{uid}/runs/309) and independently re-derived, not copied on faith: run through
# augur_engine.engine.run_backtest over 2010-06-07..2026-06-30 (NQ 1m ETH,
# db_noadj_eth, cost 0.533, mult 20) this exact dict returns n=1,604 / PF 1.655 /
# net $591,267 -- matching the run doc's own validate.total_trades=1604. The run doc's
# validate.verdict is PASS: checks 6/6 (plateau, wfe, sample, consistency, pbo, luck),
# WF folds_held 6 of 8, lockbox pass=true (reload 112 trades, PF 1.541). flags.gate says
# "UNGATED WINS PRE-LOCKBOX -- no gate earns its keep" -- consistent with running this
# leg with no ML gate.
#
# THE EVIDENCE the crown decision was made on (tools/continuous_lb_check.py, ONE
# continuous backtest over the same window/costs, trades sliced by ENTRY time --
# reproduced here 2026-09-05, do not substitute other numbers):
#   selection (->2025-06-30): n=1,505 / PF 1.661 / net $505,756 / DD $44,403 /
#     EV R 0.439 / R per YR 43.9
#   held-out year (2025-06-30->2026-06-30): n=99 / PF 1.620 / net $85,511 /
#     EV R 0.407 / R per YR 40.4
#   top-10 share of selection net: 53% (ex-top-10 it still nets $235,741); longest
#     hold 282 days; reload-vs-continuous lockbox trade count 112 vs 99 (a real but
#     modest divergence -- every ENGU-Q config on this engine shows some of this, see
#     ENGUQ.md section 1.0).
# Against the outgoing crown, run #226 (frozen ETH, identical window/costs): selection
# n=2,655 / PF 1.303 / EV R 0.227 / R per YR 40.0; held-out n=188 / PF 1.493 /
# EV R 0.364 / R per YR 68.5; top-10 share 80%; ex-top-10 nets only $67,297.
#
# WHY THE OWNER CROWNED IT: #309 wins selection EV R, selection R/YR and held-out EV R,
# and it is far less tail-dependent than #226 (53% vs 80% of net sitting in its best ten
# trades).
#
# THE HONEST MARK AGAINST IT -- stated plainly, not buried: #309 LOSES on held-out
# R/YR (40.4 vs #226's 68.5) because it trades about half as often (99 lockbox entries
# vs 188). That is the one number in this comparison that argues against the swap.
# #226 is not deleted or reinstated as a running leg over this -- it stays the
# documented control everywhere it is cited (its own run doc, LEG_SOURCE["ENGUQ"]
# below) even though it has not been an active nightly paper leg since 2026-08-21 (see
# that entry's caveat). See ENGUQ.md's CROWN CHANGE 2026-09-05 section for the full
# writeup.
ENGUQ_309 = dict(buf_atr=0.3, tl_len=206, trail_frac=2.5, ema_len=220, atr_len=52,
                 act_R=1.5, breakeven_R=3.0, limit_atr=0.55, er_len=100, stop_mult=1.3,
                 regime_len=10, min_brk=1.6, vol_mult=1.1, er_th=0.0)

# ENGU-Q ETH -- run #335, THE FAMILY CROWN SINCE 2026-09-08 (owner: "crown R2 once the
# validate passes, swap the paper leg"). R2 = augur_strategies/ENGUQ_1M_ETH_R2_1_0.py, a
# sibling of the #309 file whose trading logic is untouched; its DEFAULT_PARAMS are the
# #309 configuration above with the two risk knobs corrected -- breakeven 3.0 R -> 2.0 R
# and stop 1.3 -> 1.0 ATR -- so this dict is derived from ENGUQ_309 on purpose: any drift
# between the two rows on the paper board is those two knobs and nothing else.
#
# Measured continuously, sliced by ENTRY time (tools/queue_guard.py, same window, costs and
# split as ENGUQ_309 above):
#   selection 2010-06-07..2025-06-30  n=1,830  PF 1.714  net $522,613  DD $38,687  EV R 0.505  R/YR 61.7
#   held-out year                     n=  118  PF 1.675  net $ 88,380  DD $41,534  EV R 0.487  R/YR 57.5
# vs #309: selection PF 1.661 / $505,756 / EV R 0.439 / R/YR 43.9, held-out PF 1.620 /
# $85,511 / EV R 0.407 / R/YR 40.4 -- R2 wins every read; top-10 share 52% vs 53%; longest
# hold 142 days vs 282. Certified by Auto-Validate run #335 (PASS, checks 6/6, WF folds
# held 8/8, WFE 1.41, DSR 0.997, plateau HIGH GROUND 24/24, PBO 0.385, lockbox held).
#
# THE HONEST NOTE: #335 searched the WHOLE file (every knob open except the two fenced
# ones) and its own best cell is a different configuration (ema_len 1340, trail_frac 4.0,
# breakeven_R 1.0, vol_mult 0.0, limit_atr 0.1) whose held-out year is WEAKER than these
# defaults ($49,812 at PF 1.455 vs $88,380 at PF 1.675, entry-sliced both). This leg trades
# the R2 DEFAULTS the owner compared and chose; the run certifies the landscape. If the
# owner wants #335's own cell on the board instead, that is a one-line change here.
# NinjaTrader FOLLOWS THIS CROWN since 2026-09-08 21:41 (owner: "go for all"): EdgeLogENGUQ1m
# runs exactly these knobs (RegimeLen dll deployed the same night); the nightly reconcile
# against this leg is the parity check for the port's limit-entry / ER / regime paths.
ENGUQ_335 = dict(ENGUQ_309, breakeven_R=2.0, stop_mult=1.0)

# Run #335's OWN selected cell (validate.champion) -- what the Auto-Validate picked when it
# searched the whole R2 file (every knob open except the two fenced ones). A DIFFERENT
# configuration from the R2 defaults the crown trades: whole window 1,344 trades / PF 1.82 /
# $541k, entry-sliced held-out year 128 trades / PF 1.455 / $49,812 / DD $47,779 -- weaker
# than ENGUQ_335's $88,380 / PF 1.675 on the same tape, and it carries the early breakeven
# (1.0 R) that memory `edgelog-evr-gameable-by-breakeven` warns about. Owner 2026-09-08
# evening ("go for all"): it rides beside the crown as a FORWARD TEST so both cells are
# judged on the same live tape from here on. NOT the crown; ENGUQ_335 is its control.
ENGUQ_335_VC = dict(buf_atr=0.4, tl_len=238, trail_frac=4.0, ema_len=1340, atr_len=28,
                    act_R=2.5, breakeven_R=1.0, limit_atr=0.1, er_len=100, stop_mult=1.2,
                    regime_len=5, min_brk=1.4, vol_mult=0.0, er_th=0.0)

# ROUND 62 FORWARD SHADOW ARMS (owner GO 2026-09-29 via MANAGER; bar in
# ENGUQ_R62_FORWARD_PREREG.md, committed before the first shadow bar). Same fourteen knobs as
# the live crown; the ONLY difference is that a signal is taken only when the SIGNAL BAR's own
# clock time falls inside the window. Exits, stops, trailing and the hold are untouched, so a
# 15:55 signal still runs for weeks. NO ORDERS: neither arm has a NinjaTrader row and neither
# reaches the Webull book, where ENGU-Q is paper-only by the owner's 2026-09-28 decision.
#   S1 = the PRE-REGISTERED arm, the US cash session, fixed on mechanism.
#   S2 = EXPLORATORY and labelled: the window a volume-only rule picks, written down AFTER the
#        round-62 plateau had been read, so it cannot be adopted on its own evidence.
# Control for both = ENGUQ_335. Primary test is day-one survival, not money -- see the prereg.
# One documented consequence of gating the SIGNAL bar, verified 2026-09-29: the resting limit
# scans forward in BARS, not clock minutes, so a signal late in a session can fill after the
# session gap (one case in 2025: a Friday 16:5x signal filled Sunday 18:00 ET). That is the
# parent's behaviour, not something the window introduced. phantom_safe is deliberately NOT
# set here, and no longer needs to be: run_shadow forces it True for every ENGU-Q-family arm
# (api/live_safety.py, 2026-11-18), so the S1/S2 windows and the ENGUQ_335 control still share
# one setting -- they share True now instead of sharing False, which is what the prereg's
# byte-comparability actually requires. A shadow read appends a fresh tail to the master, so
# these arms had the same phantom-entry exposure the live leg did.
ENGUQ_335_S1 = dict(ENGUQ_335, sess_from=930, sess_to=1600)
ENGUQ_335_S2 = dict(ENGUQ_335, sess_from=800, sess_to=1700)

# NOISE leg params: the validated config (see NOISE_1_0.py docstring) + the
# researched bandwidth stop. NOISE is execution-CLEAN (close signal -> next-open
# fill), so unlike ORB its shadow numbers are live-achievable.
NOISE_FROZEN = dict(lookback=14, band_mult_long=1.5, band_mult_short=1.5,
                    exit_mode="vwap", side="Both", window="all_day",
                    flat_eod=True, skip_holidays=False,
                    stop_mode="bandwidth", stop_k=1.0)

# The NOISE config two consecutive auto-validates actually crowned (#202 NOISE-1 and
# #225 NOISE-6 landed on the identical dict). NOISE_FROZEN above is NOT this config --
# it was assembled by hand from round-12 research and never crowned. Both are on the
# board on purpose; see LEG_SOURCE and NOISE.md.
NOISE_225 = dict(lookback=44, band_mult_long=0.75, band_mult_short=1.5,
                 exit_mode="vwap", side="Both", window="all_day",
                 flat_eod=True, skip_holidays=False,
                 stop_mode="bandwidth", stop_k=1.75)

# The CROWNED NOISE config since 2026-08-21: run #241 (NOISE_1_1_SBS.py, "Short Veto",
# PASS 6/6; #253 is its archived identical repeat). It is the NOISE_225 champion core
# plus ONE causal filter -- no short entries on any day whose PRIOR session closed in
# the bottom 20% of that session's own high-to-low range (daytype_lo 0.20, the strategy
# file's pinned default). Crowned by the owner on the 2026-08-21 combination-study
# recommendation: the filter is the best SINGLE change and no stacked combination
# clears the pre-registered bar. Params are run #241's pinned dict, expressed against
# NOISE_1_0.py (the same base file every other NOISE leg runs, which keeps the
# reconcile tooling's one-vocabulary mapping intact). NOISE_225 above stays on the
# board untouched as the matched RAW control -- the filter is the only difference.
NOISE_241_SBS = dict(NOISE_225, daytype_mode="skip_bot_short",
                     daytype_lo=0.20, daytype_hi=0.80)

# The CROWNED NOISE config since 2026-08-23: run #243 (NOISE_1_1_SBS_V90.py, "Short
# Veto + Wild10", PASS 6/6; #252 is its archived identical repeat). It is run #241's
# config plus ONE more causal filter -- no entries at all on any day whose PRIOR
# session's (high-low)/close percentile, ranked against the trailing 252 sessions,
# is 90 or higher (vol_skip_pct=90; needs 60 reference sessions before it activates).
# Crowned by the owner on 2026-08-23 for the RISK profile, not the money: ~2% less
# total profit than #241 buys ~41% less drawdown ($22,096 vs $31,191), a better PF
# (1.39 vs 1.29), an equal-or-better lockbox, and the family's best ES transfer
# (1.116). Recorded caveat, accepted as a bounded risk: the volatility filter's
# standalone gains concentrate in its ten best avoided trades, so if that benefit
# decays this config degrades toward #241's profile. Params expressed against
# NOISE_1_0.py like every other NOISE leg; NOISE_225 stays the matched RAW control.
NOISE_243_SBS_V90 = dict(NOISE_241_SBS, vol_skip_pct=90.0)

# THE NOISE CROWN SINCE 2026-09-05 -- run #304, one step from #243 in two knobs: the
# volatility skip loosens 90 -> 95 and the noise lookback shortens 44 -> 40 sessions.
# Everything else is identical, so #243 is a genuine matched control for it.
#
# Why it took the crown, measured on ONE CONTINUOUS run sliced by ENTRY time
# (tools/continuous_lb_check.py), not on a warm-start reload:
#                       selection 2010-06-07..2025-02-11        held-out 2025-02-11..2026-08-12
#   #304   n=4,424  PF 1.379  $331,132  DD $16,917  MAR 1.33 | n=409  PF 1.330  $82,123  EV R 0.205  R/YR 56.1
#   #243   n=4,054  PF 1.420  $320,130  DD $18,425  MAR 1.18 | n=375  PF 1.272  $60,615  EV R 0.170  R/YR 42.6
# It wins the held-out year on every read -- profit factor, dollars, expectancy per trade
# and R / YR (56 against 43) -- and it does that on MORE trades, not fewer, with a smaller
# drawdown. The one thing #243 keeps is per-trade quality on the selection window
# (PF 1.420 vs 1.379, EV R 0.267 vs 0.241): #304 takes 370 more trades at slightly lower
# quality and ends up with more total edge. Both are equally broad-based -- deleting the ten
# best trades costs 22% of #304's selection net and 23% of #243's -- and both hold nothing
# overnight (longest hold 0 days), so neither carries the runaway-hold risk that the ENGU-Q
# 24h configs do.
NOISE_304_NBHD = dict(NOISE_243_SBS_V90, vol_skip_pct=95.0, lookback=40)

# THE BOOK'S NOISE LEG from 2026-09-28 (owner adopted BOOK #449 over #366 via MANAGER; #449's re-run on the fixed
# TTM files is run #463). Run #422 = NOISE_1_8_CT304H.py: the NOISE crown #304's core, frozen and written
# out literally inside the file, with the trades decided while the HOURLY squeeze is compressed (length 20,
# Bollinger width under 1.15 x Keltner) sized 1.75 contracts and every other trade one. The file folds the
# size into each trade's points and declares it (trade_sizes / size_cost_pts), so this leg sets
# size_contract: the row then shows the one-contract move and the real size, and the money is unchanged.
# NOISE_304 stays running as its matched control - only the size tilt differs.
NOISE_422 = dict(tilt_mult=1.75, gate_len=20, gate_ratio=1.15)

# 2026-11-22 (owner): two NinjaTrader paper legs, each a validated champion set 1 with KEEL v12 on top.
# Read from the run docs (Firestore users/<uid>/runs/555 and /545, best_params = plateau_pick, n_combos 27 / 270):
#   #555 = NOISE_1_8_CT304H_FT.py (NOISE #422 core x the FROZEN v12 fixed tilts, no model)
#   #545 = NOISE_1_8_CT304H_KFX.py (the same core, squeeze tilt + Friday tilt as plain rules)
# Both runs carry a gate_validate.keel row at version v12 (ml_keel.VALIDATE_VERSION): keel_walk over the
# FILE'S OWN trades, whose points already hold the file's size. These legs reproduce exactly that: the keel
# gate sizes the folded trades (P = the sized points, as the run's row did), then the size_contract unfold
# in run_shadow turns each row back into the one-contract move at size = file size x KEEL size.
NOISE_555 = dict(tilt_mult=1.75, gate_len=16, gate_ratio=1.15)
NOISE_545 = dict(tilt_mult=2.75, gate_len=16, gate_ratio=1.15, fri_mult=2.0)

# ── ML gate configs (api/paper_gate.py) ──────────────────────────────────────────
# The gate is an OVERLAY: the strategy picks its trades exactly as it always has, and a
# second model trained only on trades that had already finished decides which to keep
# ("cut") and, in "hybrid" mode, how big to trade the survivors. Read paper_gate.py's
# docstring for the leak rules -- they are the whole reason this is safe to forward-test.
#
# `size_norm` is the FROZEN size divisor. It is not a guess: tools/paper_gate_calibrate.py
# recomputed each gate against its source run's own window and lockbox boundary and
# reproduced that run's stored hybrid row exactly (ORB_H 1946 survivors / max size 1.78 vs
# run #230's kept_pre 1946 / max_size 1.78; NOISE_H 2206 / 1.80 vs run #225's 2206 / 1.8).
# Re-run that tool if a leg's base params, model, or cut-off ever change.
#
# `history_from` makes these legs load their FULL master history rather than the 150-day
# warm-up the raw legs use. That is deliberate and it costs ~90s a day: a gate trained on
# 150 days is a different model from the one the validate crowned, and forward-testing a
# different model than the one under test would answer a question nobody asked.

# ORB — the evidence-backed one. Run #234 (the crown since 2026-08-21) crowned rf@0.45 by
# the same pre-registered net-dollars/80%-MAR-floor rule on PRE-lockbox data only, exactly
# as #230 had, and it HELD its one look at the lockbox: the rf HYBRID row posts held-out
# PF 1.569 vs ungated 1.453, 5,393 vs 4,447 pts, drawdown -1,169 vs -1,286 pts. That is
# best on both halves of the boundary again, the pattern the #230 gate had, reproduced on
# the new base. size_norm / recycle_factor were RE-CALIBRATED for #234 by
# tools/paper_gate_calibrate.py on 2026-08-21 (the divisor is specific to base params +
# model + cut-off, so the #230 numbers could not be carried over).
ORB_GATE = {"mode": "hybrid", "model": "rf", "threshold": 0.45,
            "size_norm": 1.172525, "recycle_factor": 1.213687, "source_run": 234}

# NOISE — the HONEST-TEST one. Read this before trusting the leg.
#
# Run #225's crowned gate was logistic@0.55 and it FAILED its lockbox outright (gated
# recovery 0.44 vs ungated 1.50). Among the hybrid rows, `tree` at the same floor posted by
# far the best held-out year -- PF 1.240 vs ungated 1.128, $3,117 vs $2,286, drawdown -1,079
# vs -1,521 -- but its PRE-lockbox recovery (5.96) was the WORST of the five. The selection
# rule only ever sees pre-lockbox data, so tree would never have been crowned; its lockbox
# win is visible only in hindsight.
#
# So this leg is NOT a crown and must never be described as one. It is a pre-registered
# forward test of a hindsight-generated hypothesis, which is the one legitimate way to
# settle a result like this: the claim is written down BEFORE the data exists, and paper
# trading costs nothing but compute. THE CLAIM, stated so it can fail: from 2026-08-16
# forward, NOISE_H should beat its matched raw control NOISE_225 on recovery factor. If it
# does not, the pre-lockbox ranking was right and the lockbox row was noise.
NOISE_GATE = {"mode": "hybrid", "model": "tree", "threshold": 0.55,
              "size_norm": 1.468647, "recycle_factor": 2.098733, "source_run": 225}

# NOISE, rf — the OWNER's pick (2026-08-16), and on the evidence it is the better-grounded
# of the two. Worth spelling out because it reverses the reasoning above.
#
# Judge the five hybrids ONLY on the years the selection rule is allowed to see (run #231,
# pre-lockbox recovery; ungated scores 14.23):
#     logistic 24.08 ✓   rf 19.72 ✓   xgb 12.47 ✗   et 11.94 ✗   tree 5.96 ✗
# Only logistic and rf beat "just take every trade". TREE DOES NOT EVEN CLEAR THAT BAR --
# it is the worst of the five on the legitimate criterion, which is the other half of why
# NOISE_H is a test rather than a crown.
#
# Now the held-out year (hindsight, never a basis for choosing; ungated recovery 1.79):
#     tree 3.05   rf 1.69   xgb 1.43   logistic 0.51   et negative
# logistic wins before the boundary and collapses after it. tree does the reverse. rf is
# 2nd on BOTH sides -- the only variant that is neither a pre-lockbox darling that died nor
# a hindsight favourite that never earned its place.
#
# Being honest about rf's weakness: out of sample it does NOT beat ungated. Recovery 1.69 vs
# 1.79, on less than half the money (1,405 vs 2,943 pts). What it does do is halve the
# drawdown (831 vs 1,640) for roughly the same risk-adjusted return -- a RISK REDUCER, not a
# money maker, and the same shape the ENGU-Q gate showed. That makes it a sizing-up lever
# rather than an edge, and the forward test should be read that way.
NOISE_GATE_RF = {"mode": "hybrid", "model": "rf", "threshold": 0.55,
                 "size_norm": 1.338251, "recycle_factor": 3.850308, "source_run": 231}

# NOISE crown (#243) + its own gate — FORWARD EVIDENCE ONLY. Read this before citing it.
#
# The owner asked (2026-08-24) for the run-#243 HYBRID added to paper: on the report its
# risk/reward beats RAW (the xgb tab he read: MAR 22.6 vs 15.03, Sharpe 1.42 vs 1.34,
# PF 1.44 vs 1.37, REDEPLOY WF+LB $488k vs $349k). Two honesty notes on that:
#
#   1. THE MODEL IS et, NOT xgb. Run #243's own gate_validate.chosen — the model the
#      standing pre-registered net-dollars/80%-MAR-floor rule picked on PRE-lockbox data
#      only — is `et` (extra-trees) at the 0.50 floor. The xgb tab the owner read is a
#      different hybrid on the same card, and on the years the rule is allowed to see
#      xgb does not even clear ungated (recovery 12.16 vs 17.38); its lockbox slice is
#      the worst of the five (PF 1.016, $130). Cherry-picking it by eye would be exactly
#      the hindsight selection this project bans, so this leg runs the doc's choice: et.
#
#   2. THE GATE FAMILY IS CLOSED FOR BACKTEST ADOPTION. Run #243's card itself says
#      "LOCKBOX FAILED — gate lost to ungated out-of-sample (pre-lockbox win was likely
#      fit)", the same verdict as #225/#231, and the pre-registered #219 test before
#      them. In-sample hybrid outperformance is precisely the pattern that has already
#      failed its lockbox twice. Forward paper testing is the ONE legitimate new-evidence
#      path left for a gated NOISE, so this leg exists to gather that evidence — it must
#      never be adopted, crowned, or reported as validated off backtest numbers.
#
# THE CLAIM, stated so it can fail: from 2026-08-24 forward, NOISE_SBS_V90_H should beat
# its matched raw control NOISE_SBS_V90 on recovery factor. If it does not, the lockbox
# verdict was right and the in-sample hybrid shine was fit.
#
# size_norm / recycle_factor frozen by tools/paper_gate_calibrate.py on 2026-08-24
# against run #243's own window (2010-06-07..2026-08-12, lockbox from 2025-02-11).
# The calibration reproduced the run's stored et hybrid row exactly: 2,613 pre-lockbox
# survivors vs chosen.pre num_trades 2613; 2,983 kept over the full window vs the et
# hybrid row's n_trades 2983; max size after norm 1.38 vs the row's max_size 1.38.
NOISE_243_GATE = {"mode": "hybrid", "model": "et", "threshold": 0.50,
                  "size_norm": 1.232698, "recycle_factor": 1.484747, "source_run": 243}

# NOISE crown (#243) + size TILT — FORWARD EVIDENCE ONLY, same discipline as the hybrid.
#
# A TILT skips nothing: every trade the crown takes is taken, and only the SIZE moves
# with the model's score (tier rule: 0.5x under a 45% score, 1x from 45 to 55%, 2x over
# 55%; normalised to mean 1 over the source run's pre-lockbox trades, capped 3x — the
# report's mean_weight_matched_pre_lockbox_cap3 rule, reimplemented in api/paper_gate.py's
# TILT mode 2026-08-24).
#
# MODEL/SCHEME CHOICE, stated so nobody re-litigates it: picked by the family's STANDING
# pre-registered selection metric for tilts — PRE-lockbox recovery — on which run #243's
# ten tilt rows rank xgb/tier first (18.82). NOT et/tier: that row is first only on raw
# pre-lockbox PnL, and it also happens to be the lockbox winner, so choosing it would
# read as lockbox-informed selection.
#
# THE MECHANISM IS PRE-REGISTERED DEAD FOR BACKTEST ADOPTION: the 2026-08-10 gate-as-
# size-tilt test ran 0/12 clear of the pre-registered bar on causal scores, and the
# earlier "beats the cut" result was leak-driven. This leg exists to gather FORWARD
# evidence only, and must never be crowned or adopted off backtest numbers.
#
# THE CLAIM, stated so it can fail: from 2026-08-24 forward, NOISE_SBS_V90_T should beat
# its matched raw control NOISE_SBS_V90 on recovery factor. If it does not, the 0/12
# verdict stands and the tilt stays dead.
#
# size_norm frozen by tools/paper_gate_calibrate.py on 2026-08-24 against run #243's own
# window. A tilt has no recycle factor: nothing is skipped, so nothing is respent.
# The calibration reproduced the run's stored xgb/tier tilt row: 4,054 pre-lockbox
# trades vs the row's kept_pre 4054, max size after norm 1.885 vs the row's 1.89.
NOISE_243_TILT = {"mode": "tilt", "model": "xgb", "scheme": "tier",
                  "size_norm": 1.060804, "source_run": 243}

# KEEL (augur_engine/ml_keel.py, 2026-09-06 - owner: "create your own ML"). The skill-gated
# expectancy tilt: every trade is taken; a logistic + ExtraTrees stack scores expectancy,
# and the slope of the size tilt is EARNED from the overlay's own out-of-sample dollar
# ledger (no skill -> size 1 = the raw leg). No size_norm, no recycle - mean-1 by
# construction. NOISE is the one family where an ML overlay has statistically real
# backtest evidence (t=3.0 across 15 years for the et@0.50 cut), so it is the right place
# for KEEL's first forward test. Backtest read on run #243's window: pre-lockbox
# +$54,829 / MAR 1.22 -> 1.63 with drawdown DOWN; lockbox -$4,735 (a year the ledger
# read as no-skill, so it mostly stood down). FORWARD EVIDENCE ONLY, never crownable.
# THE CLAIM, stated so it can fail: from 2026-09-08 forward, NOISE_SBS_V90_K should beat
# its matched raw control NOISE_SBS_V90 on MAR (annualised net / max drawdown).
NOISE_243_KEEL = {"mode": "keel", "model": "keel", "version": "v4", "source_run": 243}
# KEEL v6 (2026-09-07). v5's steeper schedule (slope 1.5, floor 0.75, ceiling 2, trust from ledger
# t 0.5 to 1.0) plus a FAST-DISTRUST ledger: the same dollar statistic over the last 100 resolved
# trades can only cut trust (clip((t100+0.5)/1)). v5 alone was retired before its first session:
# in run #304's lockbox its slow ledger kept sizing 2x after skill faded (DD -44.7k vs raw -24.5k).
# v6 on the runs' own stretches: #243 WF +$113k at DD -23.1k vs -18.4k, lockbox +$5.7k at raw's
# DD (MAR 2.00 vs 1.83); #304 WF +$49k at DD better than raw, lockbox -$2.7k at DD -28.4k vs
# -24.5k. NOISE ONLY. FORWARD EVIDENCE ONLY. THE CLAIM, stated so it can fail: from 2026-09-08,
# NOISE_SBS_V90_K6 beats NOISE_SBS_V90 on net dollars with drawdown within 20% of the control's,
# and beats NOISE_SBS_V90_K on net dollars.
NOISE_243_KEEL6 = {"mode": "keel", "model": "keel", "version": "v6", "source_run": 243}
# KEEL v7 (2026-09-07) = v6 + SHADE WHEN WRONG: when the 100-trade fast ledger says the model is
# confidently wrong (t < -1), v6 stands down to 1.0; v7 leans against the score instead,
# size = clip(1 - 0.5 z, 0.75, 1.25), on ~10% of trades. Read on the runs' own stretches:
# walk-forward unchanged, lockbox up on BOTH NOISE runs with drawdown better on both (#243
# $69,575 / DD -21.0k vs raw -22.1k; #304 $79,414 / DD -25.3k). Runs beside K6 as a forward
# A/B: "stand down" vs "lean against". THE CLAIM: from 2026-09-08 K7 beats NOISE_SBS_V90 on
# net at drawdown no worse than the control's, and beats K6 on net. FORWARD EVIDENCE ONLY.
NOISE_243_KEEL7 = {"mode": "keel", "model": "keel", "version": "v7", "source_run": 243}
# KEEL v8 (2026-09-07) = SYMMETRIC shade: fast window 50, shade from t < -0.5, lean 1.0, bounds
# 0.5x-1.5x - lean against a wrong model as hard as v5 leans with a right one. Read on the runs'
# own stretches: #304 lockbox $103,078 vs raw $82,123 at identical DD (MAR 2.81 vs 2.24); #243
# lockbox $59,576 vs $60,615 at DD -19.9k vs -22.1k; walk-forward +34% / +10%. Third rung of the
# forward ladder beside K6 (stand down) and K7 (mild lean). THE CLAIM: from 2026-09-08 K8 beats
# NOISE_SBS_V90 on net at drawdown no worse than the control's, and beats K7. FORWARD EVIDENCE ONLY.
NOISE_243_KEEL8 = {"mode": "keel", "model": "keel", "version": "v8", "source_run": 243}
# KEEL v9 (2026-09-07) = v8 with the 100-trade fast window, times the TTM round-6 compression
# tilt: 1.5x on trades entered while the 60m Bollinger/Keltner state is compressed (sq60_on).
# The multiplier is an a-priori rule from that study (coiled-hour trades earn 2-3x EV R,
# lockbox-repeated on NOISE x2 + ORB), not fitted here. Read on the runs' own stretches:
# #243 WF $480,796 vs raw $303,685 (DD -21.3k vs -18.4k), LB $101,242 vs $60,615 at BETTER DD;
# #304 WF $434,115 vs $316,495, LB $100,820 vs $82,123 at DD -29.6k vs -24.5k. 2x was more money
# but +43% lockbox DD on #304, so 1.5x. NOISE_SBS_V90_C15 (raw x compression, no model) is the
# attribution control: if K9 does not beat C15 forward, the model adds nothing on top of the
# compression tilt. THE CLAIM: from 2026-09-08 K9 beats NOISE_SBS_V90 on net at drawdown within
# 25% of the control's, and beats C15 on net. FORWARD EVIDENCE ONLY.
# 2026-09-08, before the leg's first session was processed: the NOISE K9 leg runs v10 = v9 with the
# 50-trade fast window, chosen on year-by-year consistency (WF t 3.41 vs 3.00 on #243, 2.93 vs 2.11
# on #304, WF drawdown better on both). Lockbox: #304 $121,069 vs raw $82,123 at DD within 3%;
# #243 $70,527 vs $60,615 at better DD. ENGUQ_309_K9 stays at v9 (window untested there).
NOISE_243_KEEL9 = {"mode": "keel", "model": "keel", "version": "v10", "source_run": 243}
NOISE_243_COMP15 = {"mode": "comp", "model": "compression", "mult": 1.5, "source_run": 243}
# THE VALIDATED GATE (owner ask 2026-09-08: add the second paper leg on 30/16/1.15). Run 333 put the
# 1.5x tilt through Auto-Validate with the size fixed and the gate in an 8-cell fence: PASS 6/6 (WF 8/8,
# PBO 0.22) AND it cleared the pre-registered bar (LB $82,436 PF 1.60 vs raw $60,001 at LB DD +13%,
# ann. MAR 1.60 vs 1.34) on the 30-minute check, length 16, ratio 1.15 - the same gate run 321 chose as
# a filter. C15 (hourly 60/20/1.0) stays as the a-priori control. Same mult, same trades, same file;
# only which higher-timeframe bar is read. THE CLAIM: from 2026-09-09 C15G beats NOISE_SBS_V90 on net at
# drawdown within 25% of it, and the C15G-vs-C15 spread says whether the validated gate beats the
# a-priori one forward. FORWARD EVIDENCE ONLY.
# TTM SQUEEZE run 299 - THE BOOK DIVERSIFIER LEG (owner adopted 2026-09-08 on BOOK run 336 vs 337).
# ES 30-minute Carter squeeze fire taken only while the HOURLY squeeze is still on (TTMSQZ_3_0 with the
# ES30N neighbourhood wrapper: mechanism frozen, four robust knobs at run 299's chosen cell). Alone it
# earns ~2,900 dollars a year on one contract (about 20 trades a year) - too small to trade by itself.
# Its daily profits are UNCORRELATED with both crowns (0.060 to ORB, 0.003 to ENGU-Q), so three ES
# contracts on the baseline book lifted annualised MAR 1.75 -> 2.03 at IDENTICAL whole-run drawdown
# and a lockbox drawdown 21% lower (BOOK 336 vs 337, 8 of 8 slices both). THE CLAIM: this leg beats
# the ORB + ENGU-Q baseline on net at drawdown no worse than it. Reported per ONE contract.
# SINCE 2026-09-09 THIS LEG IS THE CONTROL, NOT THE BOOK LEG: the owner swapped the book to the
# tilted version below, and TTM_299 keeps running unchanged as its exact matched control.
# FORWARD EVIDENCE ONLY.
TTM_299 = dict(kc_mult=1.5, stop_atr=1.5, eod_cutoff=1, gate_len=20)

# THE SAME CELL, SIZED. Run #340 (TTMSQZ_3_0_ES30T.py, 2026-09-09) put the round-8 deep-squeeze size
# tilt through a fenced Auto-Validate on run #299 own four knobs and admissible set, with the
# multiplier fixed at 1.5 and the deep threshold fixed at 0.85 a priori. It PASSED all six gates
# (plateau, walk-forward, sample, consistency, overfit, luck; walk-forward efficiency 1.09, overfit
# probability 0.37, 69 trades per knob) and the search re-crowned run #299 EXACT cell, so the only
# difference between this leg and TTM_299 is size: the 188 of 359 trades entered while the hourly
# squeeze is deep carry 1.5 contracts. It also cleared the bar written before it ran: lockbox $6,948
# at profit factor 2.38 against $4,992 at 2.22, whole run $69,884 at drawdown $4,549 against $51,709
# at $3,740, annualised MAR 0.96 against 0.86. BOOK run #341 then measured it in the book: 4.9 percent
# more money at an IDENTICAL whole-run drawdown and a 3 percent bigger lockbox, missing the shop's
# plus-5-percent MAR clause by 0.15 of a percent. THE CLAIM: from 2026-09-10 this leg beats TTM_299 on
# net without a materially worse drawdown, per contract. THIS IS NOW THE BOOK LEG (owner swapped it in
# on 2026-09-09, knowing the book bar was missed by a hair); TTM_299 stays as the matched control.
TTM_299_T = dict(TTM_299)

# THE SAME TRADES AGAIN, PROTECTED DIFFERENTLY. Run #353 (TTMSQZ_3_0_ES30SS20.py, 2026-09-09) moved
# the protective stop from 1.5 ATR to the FAR SIDE OF THE SQUEEZE RANGE - the level that says the
# setup was simply wrong - keeping everything else, the tilt included. It PASSED all six gates and
# cleared every clause of the bar written before it ran: whole run $101,017 at profit factor 2.91
# and annualised MAR 1.450 against the book leg's 0.957, lockbox $16,977 at 6.72 against $6,948 at
# 2.38, at a drawdown of $4,338 against $4,549 - LOWER, in the whole run and in the lockbox alike.
# The first attempt (run #352) passed the gates and MISSED the same bar by letting the search walk
# to a looser verification length, so this file pins that knob at the incumbent's own value of 20.
# The gap-stress read (tools/ttmsqz_r13_gap_stress.py) then corrected the obvious worry: a stop 76
# percent wider does NOT concentrate the tail here - the ATR legs stop on 10.6 percent of trades and
# take 43 to 44 percent of their gross losses there, this one stops on 13.2 percent and takes 6.8
# percent, and the leg is flat at every session close so it carries no overnight gap risk at all.
# gate_len is pinned inside the strategy file; stop_atr is gone because the structural stop makes it
# inert. THE CLAIM: from 2026-09-10 this leg beats TTM_299_T on net without a worse drawdown, per
# contract. FORWARD EVIDENCE ONLY - the book figure still carries TTM_299_T, and a BOOK run against
# it is queued.
TTM_299_SS = dict(kc_mult=1.5, eod_cutoff=1)

# THE SAME TRADES AGAIN, SIZED AND HELD DIFFERENTLY. Two further single changes each cleared a bar
# written before it ran, within an hour of each other on 2026-09-09:
#   run #368  1.5 contracts on the SESSION OPEN-BAR entry. The mechanical question was whether this
#             leg should skip the noisy first bars the way it already skips the last; the answer was
#             inverted - the 87 of 357 trades that fill on the first bar an entry can happen average
#             $805 against $115 for the other 270, and blocking that one bar removes $70,053 of a
#             $101,017 leg. That is the overnight gap releasing into an hour that is still coiled.
#   run #364  the momentum-fade exit waits for a SECOND fading bar. Better on every base measured -
#             with and without the tilt, with the ATR stop and with the structural one.
# Run #369 then put both in one leg and PASSED all six gates with an overfit probability of 0.099,
# the lowest this family has recorded, clearing a bar set against the BETTER PARENT rather than the
# incumbent. They compose better than either alone for a legible reason: the tilt buys money with
# drawdown ($4,338 -> $5,330) and the later fade gives most of it back ($4,634) while keeping the
# money. Against the leg the book carries: $135,884 vs $101,017, annualised MAR 1.826 vs 1.450,
# lockbox $22,739 at profit factor 9.89 vs $16,977 at 6.72, lockbox drawdown $1,978 vs $2,003.
# NOTE FOR ANY LIVE PORT: the deep-squeeze tilt and the open-bar tilt MULTIPLY, so this leg trades a
# 1.0 / 1.5 / 2.25 contract ladder. Round 11's whole-contract answer covered one tilt, not two.
TTM_299_SSOF2 = dict(TTM_299_SS)

# THE TWO HALVES, SEPARATELY (added 2026-09-24). The combined leg bundles two changes, so a forward
# result on it cannot say which one earned it. With the open-bar tilt alone (run #368) and the later
# fade alone (run #364) running beside the leg with neither (TTM_299_SS) and the leg with both
# (TTM_299_SSOF2), the four legs are a complete two-by-two on the same trades. Both halves passed
# their own validates and cleared bars written before they ran. The verification length is pinned at
# 20 inside both files, so the params are the same shape as TTM_299_SS. FORWARD EVIDENCE ONLY.
TTM_299_SSO = dict(TTM_299_SS)
TTM_299_SSF2 = dict(TTM_299_SS)

# THE FAST LEG (added 2026-09-24). Run #352 is the structural-stop file with the verification length
# left free; its search walked to 16 and it PASSED every gate but missed its bar on drawdown ($7,143
# against a $5,004 cap), so it was never the book leg and is not one now. It is here for a different
# reason: it trades 665 times in 16 years against 357, and its lockbox holds 40 trades against 15 or
# 16 for every other leg in the family. At the rate the family has fired forward so far - one trade in
# its first ten sessions - that is the only way to get a forward read on the structural stop inside a
# year. Config reproduced to the dollar before this was written: kc 1.5, entry cutoff 1, length 16 ->
# 665 trades, $109,651, PF 2.00, lockbox $22,404 at PF 2.93. FORWARD EVIDENCE ONLY.
TTM_299_SSL = dict(kc_mult=1.5, eod_cutoff=1, gate_len=16)

# THE ROLL GUARD (added 2026-09-28, owner via MANAGER 2026-09-27: 'stage as much as you can'). The roll
# audit (ROLL_AUDIT.md 3.3) found the squeeze, ATR, hourly check and open-bar tilt read each ES contract
# switch as an opening gap, so fake squeezes fired 0-2 days after some rolls. TTMSQZ_3_0_ES30SSOF2R.py
# removes every true switch from the price series and runs run 369 unchanged. Two cells, both shadows:
#   TTM_299_SSOF2R  - run 369s own cell (entry cutoff 1): 355 trades / $121,491 / PF 2.789, the audit to
#                     the dollar. The matched control for TTM_299_SSOF2 - they differ ONLY in the guard.
#   TTM_299_SSOF2R5 - run 428s crowned cell (cutoff 5): 246 / $119,588 / PF 3.46. Run 428 PASSED 6/6 with
#                     overfit probability 0.036. Staged as the book leg at 3/4/7 and NOT adopted: inside
#                     BOOK #463 it held the drawdown but earned less (run #468, 2026-09-28).
# Forward, the two guarded legs trade exactly like 369 until a switch falls inside a lookback window -
# the next is the December 2026 roll, and the switch table must carry it before then (its raw rows end
# 2026-06; later rows are estimates and the file ignores them). FORWARD EVIDENCE ONLY.
TTM_299_SSOF2R = dict(kc_mult=1.5, eod_cutoff=1)
TTM_299_SSOF2R5 = dict(kc_mult=1.5, eod_cutoff=5)

# SHADOW TTM KEEL (added 2026-09-28, owner via MANAGER inbox #17). The roll-safe TTM #458 leg - already
# sized 3 / 4 / 7 whole ES contracts by TTMSQZ_3_0_ES30SSOF2R347.py - with Custom ML's KEEL v12 sizing on
# top, frozen exactly as Custom ML scored it and Frontier judged it (#28): causal KEEL walk on the trades
# before 2025-07-01, every trade from then on scored by that frozen state (api/paper_gate.py keel_frozen).
# Owner yardstick on the export: WF 32.9 vs 29.1 %/yr at a $30k drawdown, Sortino 2.73 vs 2.40; lockbox 12
# trades only. The adopted BOOK #463 does NOT change; Frontier reads this leg for a shadow book line.
# Carry it at WEIGHT 1.0 - the file already holds the 3/4/7 contracts. FORWARD EVIDENCE ONLY.
TTM_458 = dict(kc_mult=1.5, eod_cutoff=5)
TTM_458_KEEL_GATE = {"mode": "keel_frozen", "model": "keel", "version": "v12", "seed": 42,
                     "freeze_from": "2025-07-01", "source_run": 458}

NOISE_243_COMP15G = {"mode": "comp", "model": "compression", "mult": 1.5,
                     "gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15, "source_run": 243}
# KEEL v11 (2026-09-08) = v10 x 1.5 on Friday entries. Same structural scan that found the
# compression tilt: Friday has the highest EV R on both NOISE runs in both walk-forward and
# lockbox; the tilt helps 9 of 10 WF years on both (t 4.35 / 3.76). On top of v10: #243 WF
# $523,751 at DD -19.8k (v10 -22.2k), LB $86,074 vs $70,527 at DD -19.9k (raw -22.1k); #304 WF
# $490,614 at DD -16.6k (raw -16.9k), LB $139,016 vs $121,069 at DD -26.9k (raw -24.5k). NOISE
# only (fails ENGU-Q's lockbox; costs ORB WF drawdown). THE CLAIM: from 2026-09-08 K11 beats
# NOISE_SBS_V90 on net at drawdown within 25% of the control's, and beats K9. FORWARD EVIDENCE ONLY.
NOISE_243_KEEL11 = {"mode": "keel", "model": "keel", "version": "v11", "source_run": 243}
# THE TILT TRAVELS (2026-09-07). Read on the crowns' own WF / lockbox stretches, no model:
#   ORB #314    LB $87,132 -> $101,788 at IDENTICAL DD (MAR 3.80 -> 4.44); WF +13% at DD +14%.
#   ENGU-Q #309 LB $85,511 -> $109,921 at BETTER DD (MAR 1.75 -> 2.32); WF +13% at DD +10%.
#   NOISE #304  LB $82,123 -> $101,578 at BETTER DD.
# KEEL on top: helps ENGU-Q in WF (v9 $576k vs $471k at DD -41k vs -44k), HURTS ORB (v8/v9 DD
# -40k/-47k vs -29k) - ORB gets the tilt alone. Same 1.5x, same feature, same cap, no per-family
# fitting. FORWARD EVIDENCE ONLY; controls are the raw crown legs ORB_R6 and ENGUQ_309.
ORB_314_COMP15 = {"mode": "comp", "model": "compression", "mult": 1.5, "source_run": 314}
ENGUQ_309_COMP15 = {"mode": "comp", "model": "compression", "mult": 1.5, "source_run": 309}
ENGUQ_309_KEEL9 = {"mode": "keel", "model": "keel", "version": "v9", "source_run": 309}
# Cross-family round 2 (2026-09-08, agent scan of calendar/hour/side/depth stacks on the ORB and
# ENGU-Q crowns, selected on walk-forward only):
#   ORB: compression x Friday 1.5x is the one stack that clears WF, LB and the DD band - LB
#   $101,788 -> $123,072 at DD +1.8%, yearly t 2.04 (8/10). First-30-min and short-side tilts are
#   real edges on ORB but cost +49% / +57% lockbox DD - not adopted.
#   ENGU-Q: depth-graded compression (2x when sq60_ratio < 0.85, 1.5x when merely on, 1x off) beats
#   the flat 1.5x - LB $109,921 -> $115,182 at DD -47.3k -> -42.4k (BETTER), WF $534k -> $575k.
#   Friday does NOT travel to ENGU-Q (LB net falls). On NOISE depth is marginal (+2% WF, t 2.3) so
#   the NOISE legs keep the flat 1.5x. FORWARD EVIDENCE ONLY; controls = ORB_R6 / ENGUQ_309 / the C15 legs.
# THE EVENT HOLE (2026-09-09). The first NEW-INFORMATION lever in this study: the Fed's own
# published FOMC calendar (tools/data/fomc_dates.txt, now carried forward to 2027-12-08, so the
# tilt fires live). Trades entered on a scheduled decision day BEFORE the 14:00 ET statement are
# the worst bucket found anywhere in the work, and NOT only on NOISE:
#   NOISE #243  WF EV R -0.484 vs +0.308 baseline     NOISE #304  -0.426 vs +0.281
#   ORB   #314  EV R -0.257 vs +0.211 (a breakout)    ENGU-Q #309 -0.499 vs +0.444 (continuation)
# Negative in IS, walk-forward AND lockbox on both NOISE runs (6 of 6 stretches), negative in 8 of
# 9 walk-forward years on both, median trade negative, worst single trade only 13% of the hole.
# Against 4,000 random day-calendars of the same size the real one lands in the bottom 0.10%
# (z -2.71 / -2.58). Placebos all LOSE money, as they must: the morning BEFORE a decision day, a
# random matched day-set, and an every-morning shrink of the same dollar size. So: HALF SIZE, never
# a cut. On top of v11 it is better net on 4 of 4 NOISE stretches with drawdown never worse on any.
# FORWARD EVIDENCE ONLY; controls are K11 / ORB_R6_C15F / ENGUQ_309_CD, each identical but for this.
FOMC_HALF = {"mult": 0.5, "cut_hour": 14}
NOISE_243_KEEL12 = {"mode": "keel", "model": "keel", "version": "v12", "source_run": 243}
NOISE_555_KEEL12 = {"mode": "keel", "model": "keel", "version": "v12", "source_run": 555}
NOISE_545_KEEL12 = {"mode": "keel", "model": "keel", "version": "v12", "source_run": 545}
ORB_314_COMP15FE = {"mode": "comp", "model": "compression", "mult": 1.5, "dow": {"4": 1.5},
                    "event": FOMC_HALF, "source_run": 314}
ENGUQ_309_COMPDE = {"mode": "comp", "model": "compression", "mult": 1.5, "deep": 2.0, "thr": 0.85,
                    "event": FOMC_HALF, "source_run": 309}
# THE 24-HOUR HALF OF THE EVENT HOLE (2026-09-09). Second new-information pull: the BLS release
# calendar (tools/data/bls_dates.txt - Employment Situation and CPI, both 08:30 ET, scraped from
# bls.gov 2010-2026). The pre-registered guess for the RTH legs was WRONG and is recorded as such:
# the session BEFORE an 08:30 release is the BEST bucket on both NOISE runs, not the worst, and a
# 1.5x payrolls-day size-up fails every control (uniform re-scaling earns MORE in #243's
# walk-forward; 17.6% of random Friday sets match it there; and its whole lockbox gain is ONE
# trade, 62% of the total, on a bucket whose median trade LOSES). So nothing ships for RTH.
# What DOES hold is the mechanism, on the only leg that trades the window: on ENGU-Q's 24-hour tape
# the hours BEFORE 08:30 on a release day run EV R -0.278 (n=38) against a +0.440 baseline, the
# same sign and size as its FOMC pre-statement bucket (-0.499, n=30), while the SAME day after
# 08:30 is +0.504, above baseline. An RTH leg has no bars before 08:30 at all, which is exactly why
# "the session before" was the wrong translation. n=38 is small; this leg is how it gets tested.
# FORWARD EVIDENCE ONLY; ENGUQ_309_CDE is the exact ablation control (identical but for this).
ENGUQ_309_COMPDE2 = {"mode": "comp", "model": "compression", "mult": 1.5, "deep": 2.0, "thr": 0.85,
                     "event": dict(FOMC_HALF, bls=True), "source_run": 309}
ORB_314_COMP15F = {"mode": "comp", "model": "compression", "mult": 1.5, "dow": {"4": 1.5}, "source_run": 314}
ENGUQ_309_COMPD = {"mode": "comp", "model": "compression", "mult": 1.5, "deep": 2.0, "thr": 0.85, "source_run": 309}
# KEEL on the ENGU-Q crown (#309). Second forward test, chosen because the ENGU-Q lockbox
# year was KEEL's best read (run #265 window: +$15,410, MAR 5.83 -> 7.22, drawdown down)
# while its pre-lockbox stretch was neutral - exactly the "stands down until it has earned
# it" behaviour to watch forward. ENGUQ_309 is the exact control. FORWARD EVIDENCE ONLY.
ENGUQ_309_KEEL = {"mode": "keel", "model": "keel", "version": "v4", "source_run": 309}

# Full-history load date for the gated legs (the masters begin here).
_GATE_HISTORY_FROM = "2010-06-07"

# PROVENANCE — where each leg's config actually came from (owner 2026-08-15: "i dont
# know which config or past run it got it from"). This is the AUTHORITATIVE record; it
# is written into every daily report's legs block so the board can show it, and it is
# what tools/nt_config_reconcile.py's mapping is checked against.
#
# Keep it honest: `run` is the Past-Runs number the params came from, or None when the
# config was never crowned by a run (NOISE's stop came out of a hand-run sweep, not an
# auto-validate). `caveat` is the one thing you would want to know before trusting the
# leg's numbers -- leave it None rather than inventing reassurance.
LEG_SOURCE = {
    "ETFBOOK_332": {
        "run": 332, "run_label": "#332 (BOOK-13, ETF-only sub-book)",
        "strategy_file": "ETFDIP_DBL7_1_0.py / ETFDIP_RSI2_1_0.py / ETFDIP_PB20_1_0.py",
        "picked": "2026-09-09",
        "note": "The ROUND-25 weak-edge book through the house BOOK scorer: run #332 PASSED "
                "(whole n=1,676 / $832,313 / PF 1.72 / DD $73,194, raw net-to-DD 11.4 against "
                "pre-registered gates of PF >= 1.25 and net/DD >= 8, 8 of 8 slices held, "
                "lockbox 137 trades +$85,335 at PF 1.67). This leg is its ETF-ONLY sub-book: "
                "the seven legs r25's own pre-registered inclusion rule selects (PF >= 1.40, "
                "net > 0, n >= 100) -- GLD/DBL7, TLT/DBL7, IWM/RSI2-both, QQQ/DBL7, QQQ/RSI2, "
                "QQQ/RSI2-both, QQQ/PB20 -- at $100,000 notional per trade and $20 a round "
                "trip. The NQDIP leg of #332 is NOT here: it is NQ futures and this is a "
                "stocks-account book. SHADOW ONLY -- nothing is ever sent to a broker.",
        "caveat": "RETIRED FROM PAPER 2026-09-09, before it wrote a single row -- all seven "
                  "legs were validated individually that day (runs #354-#359) and 6 of 6 "
                  "FAILED, every one on walk-forward efficiency (0.050-0.332 against 0.5), "
                  "with not one crown matching the cell this leg carried. Provenance stays "
                  "here so any report naming the key still resolves. BOOK.md section 10d. "
                  "The three honest marks that were already on it, unchanged: (a) The lockbox "
                  "year took a $61,419 drawdown against its $85,335 gain (the 2025 spring "
                  "selloff) and that is most of the book's whole-window max drawdown; "
                  "annualised MAR is only 0.71 at this notional. (b) Three of the seven legs "
                  "are QQQ variants, so the book is more correlated than seven names suggests. "
                  "(c) Prices are Yahoo TOTAL-RETURN daily bars frozen as master files "
                  "(csv_files ids 52-56); Yahoo re-scales that whole series on every dividend, "
                  "so the live tape will not match the study tick for tick. This leg APPENDS "
                  "only and logs the divergence rather than rewriting history.",
    },
    "ORB": {
        "run": 234, "run_label": "#234 (ORB-42)", "strategy_file": "ORB_3_6_C2.py",
        "picked": "2026-08-21",
        "note": "The standing ORB crown, crowned as the baseline by the owner on 2026-08-21: "
                "the #230 CLOSE-CONFIRMED entry (OR 2 bars, first-candle direction) with the "
                "simpler ride-to-5.5R exit protected by breakeven at 1R. PASS on all six "
                "checks, lockbox HELD (PF 1.45 over 178 trades, 2025-08-13..2026-08-13), "
                "ES transfer PASS, and its six one-knob neighbours all PASS too.",
        "caveat": "Replaced the #230 leg on 2026-08-21. ORB paper numbers from 2026-08-16 "
                  "to 2026-08-21 measured #230 (same entries, partial+trail exit); before "
                  "2026-08-16 they measured the look-ahead #125. Compare across the "
                  "switches with that in mind.",
    },
    "ORB_R6": {
        "run": 314, "run_label": "#314 (ORB_3_6_R6)", "strategy_file": "ORB_3_6_R6.py",
        "picked": "2026-09-05",
        "note": "THE ORB CROWN from 2026-09-05. The #234 entry unchanged (opening range 2 "
                "bars, first-candle direction, close-confirmed, buffer 0.25) with a re-tuned "
                "exit: stop 2.5x the range, target 5.0R, breakeven armed at 0.5R. Validate "
                "#314 PASS on all seven checks, walk-forward 7 of 8, lockbox $92,102 at PF "
                "1.561, ES transfer 1.019 PASS. It leads every window this project measures "
                "on annualised MAR: 2.79 vs #234's 2.37 over five years, 3.19 vs 2.38 over "
                "three, on a $22,925 drawdown against $28,502.",
        "caveat": "It makes about 5% LESS money than #234 over five years -- the crown was "
                  "taken on RISK, not return. It also trades less: 152 a year against 166, "
                  "59% of sessions against 65%, longest drought 28 calendar days against 13, "
                  "so long silences are expected. Its walk-forward efficiency is 3.15 against "
                  "#234's 4.65, which is the strongest argument against it. And do NOT quote "
                  "its EV R as evidence: the breakeven sets the average loss, EV R's own "
                  "denominator, so EV R is not safe to compare across that knob (see "
                  "tools/orb_pick.py).",
    },
    "ORB_257": {
        "run": 257, "run_label": "#257 (ORB_3_6_E1) the most-money ORB, owner-starred",
        "strategy_file": "ORB_3_6_E1.py", "picked": "2026-09-27",
        "note": "The ORB configuration that earns the most money: #234's entry with a wider stop "
                "(2.5x the range), a bigger breakout buffer (0.30) and a looser volatility filter "
                "(0.50). Most walk-forward money in the family ($339,110 against #234's $310,678) "
                "and $26,507 more than #234 by calendar year, ahead in the four biggest years. "
                "Validate #257 PASS, walk-forward 7 of 8, lockbox $91,405 at PF 1.50. Run #421 "
                "re-fitted its region inside every fold and it held up better than #314's region "
                "under the same test. Runs beside ORB_R6 (the crown) and ORB (#234, the control) "
                "for a three-way forward read. Reported per one contract; not in the book figure.",
        "caveat": "Forward evidence only - #314 stays the crown until the owner decides. Its "
                  "drawdown is about 12% deeper than #234's ($32,505 against $29,142). Its "
                  "volatility filter has not removed a trade since July 2021, so it trades on "
                  "days the tighter-filtered legs sit out. The leg is the FROZEN #257 cell, not "
                  "run #421's re-tuned pick, which lost $33k against it in the lockbox.",
    },
    "ORB_239": {
        "run": 239, "run_label": "#239 (ORB_3_6_BE08) the control with breakeven at 0.8R",
        "strategy_file": "ORB_3_6_BE08.py", "picked": "2026-09-30",
        "note": "The ORB control #234 with only the breakeven trigger moved from 1.0 to 0.8 of the "
                "risk. The only ORB leg that clears the pre-registered bar inside BOOK #463 (ORB round "
                "63; Frontier run #478 to the cent): walk-forward ROC at a $30k daily-valued drawdown "
                "101.9 vs 94.0 %/yr, lockbox 158.7 vs 155.5. Owner's call: shadow first - BOOK #463 "
                "keeps #234 until this reads. ORB (#234) is the exact matched control. Reported per one "
                "contract; not in the book figure.",
        "caveat": "Forward evidence only. The book gain is small (+$1,235 by calendar year over "
                  "fifteen years) and mostly a slightly shallower drawdown, so expect it to track the "
                  "ORB leg closely; they differ only on trades that reach 0.8R and then come back. "
                  "#239's own walk-forward figure is an in-sample replay (pinned card); a re-fitted "
                  "Auto-Validate of its region was queued 2026-09-30.",
    },
    "DIP_ES_452": {
        "run": 452, "run_label": "#452 (NQDIP_1_3) DIP on ES, true rolls",
        "strategy_file": "NQDIP_1_3.py", "picked": "2026-10-02",
        "note": "Forward SHADOW to give the parked DIP family a fresh lockbox (owner 2026-09-29: parked for "
                "ROC until new data or a fresh lockbox). Run #452's frozen champion: the seven DIP 1.1 dip "
                "rules on ES, long only, held for days, no stop, $100k notional in whole micros, roll offsets "
                "removed at the true switch bar. Judged by docs/DIP_FORWARD.md at 50 closed trades or 9 months.",
        "caveat": "Forward evidence only, no orders. P&L is in DOLLARS at the file's own size, so the points "
                  "column carries dollars too (exit prices are the real ones). A trade counts on the day it "
                  "closes; the bar values open trades daily from the file's own marks.",
    },
    "DIP_NQ_433": {
        "run": 433, "run_label": "#433 (NQDIP_1_2) DIP on NQ, true rolls",
        "strategy_file": "NQDIP_1_2.py", "picked": "2026-10-02",
        "note": "Forward SHADOW beside DIP on ES, same purpose and bar (docs/DIP_FORWARD.md). Run #433's frozen "
                "champion: the four DIP dip rules on NQ, $100k notional in whole micros.",
        "caveat": "Forward evidence only, no orders. P&L is in DOLLARS at the file's own size. Its walk-forward "
                  "is the better of the two at matched drawdown, but its lockbox read was concentrated.",
    },
    "ENGUQ": {
        "run": 226, "run_label": "#226 (ENGU-Q ETH FROZEN)",
        "strategy_file": "ENGUQ_1M_ETH_FROZEN_1_0.py",
        "picked": "2026-08-17",
        "note": "The 24-hour (ETH) config, certified 2026-08-13 as the PRIMARY DEPLOYMENT "
                "CANDIDATE and the only ENGU-Q variant whose backtest matches live "
                "behaviour. Frozen clock-scaled #149 transfer (time lookbacks x3.54 for the "
                "24h tape). PASS 5/5, walk-forward 7/8, full window 2,843 trades / $434,721 "
                "/ PF 1.33.",
        "caveat": "RETIRED FROM PAPER 2026-08-21 -- replaced by the #265 efficiency-gated "
                  "config (ENGUQ_ER). Still the certified standalone crown; kept here so "
                  "older daily reports resolve. Replaced the RTH #149 leg on 2026-08-17. That leg's numbers assumed a "
                  "position could sit through the overnight session with no stop -- the RTH "
                  "champion gives back $178,340 once a real 24h stop is priced in. Every "
                  "ENGU-Q paper number before this date was measuring that.",
    },
    "ENGUQ_ER": {
        "run": 265, "run_label": "#265 (ENGU-Q ETH EFFICIENCY 0.25)",
        "strategy_file": "ENGUQ_1M_ETH_ER25_1_0.py",
        "picked": "2026-08-21",
        "note": "The #226 ETH config plus a momentum-quality floor: the last hour's Kaufman "
                "efficiency ratio must reach 0.25 at the signal. Validate #265: checks 5/5, "
                "walk-forward 8/8, lockbox HELD $135,983 / PF 2.29. Full window 1,336 trades "
                "/ $486,413 / PF 1.60 vs the #226 control's 2,843 / $434,721 / PF 1.33.",
        "caveat": "REPLACED the #226 raw leg on 2026-08-21 (owner). Few lockbox trades (67-83); "
                  "one-sided plateau -- a 0.30 floor collapses the lockbox, so never raise it; "
                  "pairs better with the raw entry than with the limit entry. The ENGUQ_L50 "
                  "leg lost its matched control when #226 left the board; read it against "
                  "this row knowing the two differ in BOTH entry and gate.",
    },
    "ENGUQ_ER_H": {
        "run": 265, "run_label": "#265 hybrid (logistic@0.55)",
        "strategy_file": "ENGUQ_1M_ETH_ER25_1_0.py",
        "picked": "2026-08-21",
        "note": "The same #265 config with its crowned ML hybrid overlay: logistic model, "
                "0.55 cut-off, survivors sized by score. Pre-lockbox the hybrid beat ungated "
                "(PF 1.65 vs 1.56).",
        "caveat": "A forward TEST, not a crown. On the held-out year the overlay did NOT beat "
                  "ungated (recovery 5.69 vs 5.86) and the card says LOCKBOX FAILED for that "
                  "reason. The claim to falsify: from 2026-08-21 this row beats ENGUQ_ER on "
                  "recovery factor. ENGUQ_ER is its exact control -- one backtest, two rows.",
    },
    "ENGUQ_L50": {
        "run": 249, "run_label": "#249 (ENGU-Q ETH LIMIT 0.50)",
        "strategy_file": "ENGUQ_1M_ETH_LIM50_1_0.py",
        "picked": "2026-08-18",
        "note": "The #226 ETH config with a resting limit entry 0.5 x ATR below the signal "
                "close (10-bar gap-honest fill window, no fill = no trade). Auto-validate "
                "#249: checks 5/5, lockbox HELD, ML gate LOCKBOX HELD, adversarial mild "
                "drift PASS. Full window 2,924 trades / $513,008 / PF 1.401; lockbox "
                "$112,088 / PF 1.554 on the report basis, $126,069 / PF 1.674 continuous.",
        "caveat": "ADDED alongside the #226 leg, which is deliberately kept as the matched "
                  "control -- same config, same tape, only the entry differs, so the forward "
                  "test isolates the limit entry. Two caveats on the numbers: entering lower "
                  "against the same stop widens risk, so net/DD is 8.32 vs the control's 8.62 "
                  "and this FAILS the pre-registered net/DD >= 9.50 bar; and the validate's "
                  "lockbox comes from a warm-start reload that takes trades continuous "
                  "operation had blocked (222 vs 198), so the report understates it.",
    },
    # Kept so older daily reports that cite the RTH leg still resolve.
    "ENGUQ_RTH_RETIRED": {
        "run": 149, "run_label": "#149 (ENGU-Q RTH)", "strategy_file": "ENGUQ_1M_1_0.py",
        "picked": "2026-07-14",
        "note": "NQ_DEPLOY_PARAMS_149 imported directly from the strategy file, plus the "
                "later breakeven_R=1.5 addition. Pine port reconciled against TradingView "
                "2026-07-14 (84.5% of matched trades exact).",
        "caveat": "RETIRED 2026-08-17 -- assumes no overnight stop; superseded by #226 ETH.",
    },
    "NOISE": {
        "run": None, "run_label": "no crowned run", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-08",
        "note": "Round-12 frozen defaults (lookback 14, symmetric 1.5 bands, vwap exit) plus "
                "the bandwidth stop k=1.0 that won the 25-variant exit sweep. Assembled by "
                "hand from research, never crowned by an auto-validate run.",
        "caveat": "Auto-validate #225 (NOISE-6) later crowned a DIFFERENT config -- lookback 44, "
                  "asymmetric 0.75/1.5 bands, stop_k 1.75 -- on a fresh 18-month lockbox. This "
                  "leg is not that config. It is now on the board as its own leg, NOISE_225.",
    },
    "NOISE_225": {
        "run": 225, "run_label": "#225 (NOISE-6)", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-16",
        "note": "The config two consecutive auto-validates crowned (#202 NOISE-1 and #225 "
                "NOISE-6 landed on the identical dict): lookback 44, asymmetric 0.75/1.5 "
                "bands, bandwidth stop k=1.75. Lockbox PASS, PF 1.08 over 424 trades.",
        "caveat": "Added as the matched RAW control for NOISE_H -- same params, same backtest, "
                  "gate off. Comparing NOISE_H against the older NOISE leg instead would "
                  "confound the gate with a params change.",
    },
    "NOISE_SBS": {
        "run": 241, "run_label": "#241 (Short Veto)", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-21",
        "note": "Held the NOISE crown 2026-08-21 to 2026-08-23. The champion core (lookback 44, "
                "asymmetric 0.75/1.5 bands, vwap exit, bandwidth stop k=1.75) plus one causal "
                "filter: no short entries the day after the prior session closed in the bottom "
                "20% of its own range. Run #241 (pinned file NOISE_1_1_SBS.py) validated it "
                "PASS 6/6; the 2026-08-21 combination study then found no filter stack beats "
                "it, which is what that crown decision cited.",
        "caveat": "RETIRED FROM PAPER 2026-08-23 -- the owner moved the crown to run #243 "
                  "(this filter plus the wildest-days skip) and the NOISE_SBS_V90 leg "
                  "replaced this one. Provenance stays here so its two days of nightly "
                  "history still resolve. Historical caveats carried: NOISE_225 was its "
                  "matched RAW control, and the "
                  "NOISE lockbox is SPENT (read many times), so lockbox numbers are "
                  "confirmatory only.",
    },
    "NOISE_304": {
        "run": 304, "run_label": "#304 (neighbourhood re-search)",
        "strategy_file": "NOISE_1_1_NBHD.py", "picked": "2026-09-05",
        "note": "THE CROWNED NOISE CONFIG since 2026-09-05, and the first NOISE crown to come "
                "out of a real neighbourhood search rather than a pinned card: run #304 "
                "evaluated 495 configurations, passed 6 of 6 checks and held 8 of 8 "
                "walk-forward folds. It is #243 with two knobs moved one step -- volatility "
                "skip 90 -> 95, lookback 44 -> 40 sessions. Graded continuously and sliced by "
                "entry time it beats #243 on the held-out year on every read (409 trades / "
                "PF 1.330 / $82,123 / EV R 0.205 / R per year 56.1, against 375 / 1.272 / "
                "$60,615 / 0.170 / 42.6) on a smaller drawdown, and its edge is broad -- "
                "deleting its ten best trades costs 22% of its selection-window net. What "
                "#243 keeps is per-trade quality before the lockbox (PF 1.420 vs 1.379); #304 "
                "takes 370 more trades at slightly lower quality for more total edge. #243 "
                "stays on the board as its matched control.",
    },
    "NOISE_422": {
        "run": 422, "run_label": "#422 (NOISE #304 x hourly-compression size tilt 1.75)",
        "strategy_file": "NOISE_1_8_CT304H.py", "picked": "2026-09-28",
        "note": "The NOISE leg of the ADOPTED BOOK #449 (FRONTIER), adopted over #366 on 2026-09-28 (owner via "
                "MANAGER). The #304 crown's trades, every one kept; those decided while the hourly squeeze "
                "is compressed trade 1.75 contracts. In the book (run #463, fixed TTM files) it replaces "
                "#304: pre-lockbox / lockbox ROC at a $30k worst drawdown valued daily "
                "60.3 / 164.8 against #366's re-run (#460) "
                "57.1 / 151.7.",
        "caveat": "A size tilt, not a new entry rule: on the new frontier yardstick it must keep beating "
                  "its raw twin (NOISE_304) forward on ROC at matched drawdown and on Sortino. NinjaTrader's "
                  "NOISE strategy has no size tilt, so the tilt is paper-only until it is added.",
    },
    "NOISE_SBS_V90": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10)", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-23",
        "note": "THE CROWNED NOISE CONFIG since 2026-08-23. Run #241's config plus one more "
                "causal filter: no entries at all on a day whose prior session's range "
                "percentile (vs the trailing 252 sessions) is 90 or higher. Run #243 (pinned "
                "file NOISE_1_1_SBS_V90.py) validated it PASS 6/6. The owner crowned it for "
                "the risk profile: ~2% less total profit than #241 buys ~41% less drawdown "
                "($22,096 vs $31,191), a better PF (1.39 vs 1.29), an equal-or-better "
                "lockbox, and the family's best ES transfer (1.116).",
        "caveat": "NOISE_225 is its matched RAW control -- identical settings, filters off, so "
                  "any difference between the two rows is the filters and nothing else. "
                  "Recorded caveat, accepted as a bounded risk: the volatility filter's "
                  "standalone gains concentrate in its ten best avoided trades, so if that "
                  "benefit decays this config degrades toward run #241's profile. The NOISE "
                  "lockbox is SPENT (read many times), so lockbox numbers are confirmatory "
                  "only -- this forward test and the walk-forward folds are the real judges. "
                  "NinjaTrader does NOT carry either filter yet: EdgeLogNOISE has both knobs "
                  "(default OFF) and keeps running the baseline-plus-gate config until they "
                  "are flipped on after an NT restart.",
    },
    "NOISE_SBS_V90_H": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + et hybrid gate",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-08-24",
        "note": "The crowned #243 config (champion core + short veto + wildest-10% skip) "
                "with run #243's OWN chosen gate in HYBRID mode: an extra-trees model at "
                "the 0.50 floor, trades under it skipped, survivors sized by score. The "
                "model is the one run #243's gate_validate.chosen records — picked by the "
                "pre-registered net-dollars/80%-MAR-floor rule on pre-lockbox data — NOT "
                "the xgb tab the owner read on the report; on the years the rule may see, "
                "xgb does not clear ungated and its lockbox slice is the worst of five. "
                "Added at owner ask 2026-08-24.",
        "caveat": "THE GATE FAMILY IS CLOSED FOR BACKTEST ADOPTION — two lockbox failures "
                  "(#219, and the #225/#231 verdict), and run #243's own card says "
                  "LOCKBOX FAILED (gate lost to ungated out-of-sample). This leg exists "
                  "to gather FORWARD evidence only and must never be crowned or adopted "
                  "off backtest numbers. The claim to falsify: from 2026-08-24 it beats "
                  "its matched raw control NOISE_SBS_V90 on recovery factor. NOISE_SBS_V90 "
                  "is its exact control — identical file and params, gate off.",
    },
    "ENGUQ_309_K": {
        "run": 309, "run_label": "#309 ENGU-Q ETH crown + KEEL skill-gated tilt",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-06",
        "note": "The #309 crown with KEEL (augur_engine/ml_keel.py): every trade is taken, "
                "size 0.5x-2x from a logistic + ExtraTrees expectancy stack whose slope is "
                "earned from its own out-of-sample dollar ledger. Added 2026-09-06 beside the "
                "NOISE test; ENGUQ_309 is its exact control.",
    },
    "NOISE_SBS_V90_K9": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v10 (v9, 50-trade fast window)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-07",
        "note": "The crowned #243 config with KEEL v10: the v8 rule with a 50-trade fast ledger, "
                "then 1.5x size on trades entered while the 60-minute Bollinger/Keltner state is "
                "compressed (the TTM round-6 keeper), capped at 3x. Window 50 chosen 2026-09-08 on "
                "year-by-year consistency (WF t 3.4 / 2.9 on the two NOISE runs). Crown lockbox "
                "read $121k vs raw $82k at drawdown within 3%. NOISE_SBS_V90 is the exact control "
                "and NOISE_SBS_V90_C15 is the no-model compression control.",
    },
    "NOISE_555_K12": {
        "run": 555, "run_label": "#555 set 1 (NOISE #422 x frozen v12 fixed tilts) + KEEL v12",
        "strategy_file": "NOISE_1_8_CT304H_FT.py", "picked": "2026-11-22",
        "note": "Run #555's champion (set 1: gate_len 16, gate_ratio 1.15, tilt_mult 1.75) with the KEEL v12 "
                "overlay the run's own gate_validate.keel row scored (version v12; WF+LB $69,884, lockbox "
                "$12,438 on 316 trades). Traded on NinjaTrader Sim101 as EdgeLogNOISE555K (signals N5), sized "
                "by api/gate_live.py /keel. Added 2026-11-22; NOISE_545_K12 is the alternative.",
        "caveat": "The run's verdict is UNGATED WINS PRE-LOCKBOX for the ML gates; the KEEL row is not "
                  "crownable on its own. The file's fixed tilts and KEEL v12's own Friday / compression / FOMC "
                  "tilts both apply - exactly as the run's KEEL row measured it. Forward evidence only.",
    },
    "NOISE_545_K12": {
        "run": 545, "run_label": "#545 set 1 (CT304H KFX: squeeze 2.75x x Friday 2.0x) + KEEL v12",
        "strategy_file": "NOISE_1_8_CT304H_KFX.py", "picked": "2026-11-22",
        "note": "Run #545's champion (set 1: gate_len 16, gate_ratio 1.15, tilt_mult 2.75, fri_mult 2.0) with "
                "the KEEL v12 overlay of the run's gate_validate.keel row (WF+LB $86,355, lockbox $13,893 on "
                "314 trades). Traded on NinjaTrader Sim101 as EdgeLogNOISE545K (signals N6), sized by "
                "api/gate_live.py /keel. Added 2026-11-22 beside NOISE_555_K12.",
        "caveat": "Same as NOISE_555_K12: KEEL v12's Friday 1.5x multiplies the file's own Friday 2.0x. "
                  "Forward evidence only.",
    },
    "NOISE_SBS_V90_K12": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v12 (v11 x FOMC-morning 0.5x)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-09",
        "note": "KEEL v11 with one thing added: half size on trades entered on a scheduled FOMC "
                "decision day before the 14:00 ET statement, off the Fed's own published calendar. "
                "That bucket loses money in every stretch of both NOISE runs and in 8 of 9 "
                "walk-forward years, and the real calendar beats 99.9% of random calendars of the "
                "same size. Read on the run's own stretches: walk-forward $532,376 vs $523,751 at "
                "identical drawdown, lockbox $90,746 vs $86,074 at drawdown slightly better. "
                "Added 2026-09-09; NOISE_SBS_V90 is the raw control and K11 the ablation control.",
        "caveat": "The bucket split is post-hoc - the pre-registered story had the sign backwards "
                  "(the post-statement afternoon is the GOOD half). Priced with a permutation test "
                  "and three placebos, but it is 2.3% of trades, so the portfolio-level yearly t is "
                  "only 1.57 / 2.00 and forward data is the real test.",
    },
    "ORB_R6_C15FE": {
        "run": 314, "run_label": "#314 ORB crown + compression x Friday x FOMC-morning 0.5x",
        "strategy_file": "ORB_3_6_R6.py", "picked": "2026-09-09",
        "note": "ORB_R6_C15F with half size before the FOMC statement, no model. Added 2026-09-09; "
                "ORB_R6_C15F is the exact ablation control.",
        "caveat": "NOT SUPPORTED ON ORB's OWN STRETCHES - corrected the same day it was added. The "
                  "-0.257 EV R that motivated it was a FULL-HISTORY read; split by stretch the "
                  "in-sample bucket is POSITIVE (+0.082), the walk-forward has 21 trades and the "
                  "lockbox 4, with one trade at 152% of the lockbox bucket. tools/tilt_guard.py "
                  "FAILS it: 13.2% of random calendars do as well, and it is under-powered in both "
                  "stretches. Kept only as a forward test against its exact control. v12 is "
                  "validated on NOISE only.",
    },
    "ENGUQ_309_CDE2": {
        "run": 309, "run_label": "#309 ENGU-Q crown + depth compression x FOMC and CPI/payrolls pre-release 0.5x",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-09",
        "note": "ENGUQ_309_CDE with the half-size window widened from the FOMC statement to include "
                "the hours before the 08:30 CPI and payrolls releases, off the BLS calendar. Only a "
                "24-hour leg can carry this - an RTH leg has no bars before 08:30. On this leg that "
                "window runs EV R -0.278 against a +0.440 baseline, the same sign as its FOMC "
                "pre-statement bucket, while the same day after 08:30 is +0.504, above baseline. "
                "Added 2026-09-09; ENGUQ_309_CDE is the exact ablation control.",
        "caveat": "GUARD-FAILED, and the reason is recorded here rather than buried. The -0.278 EV R "
                  "that motivated it was FULL-HISTORY; by stretch the in-sample bucket is POSITIVE "
                  "(+0.656), the walk-forward is 25 trades and the lockbox 5. tools/tilt_guard.py "
                  "fails it: 8.9% of random calendars and 14.4% of random overnight-window sets do "
                  "as well. The money it adds is real but tiny (+$1,239 walk-forward, +$1,539 "
                  "lockbox) at slightly better drawdown, so it is kept purely as a forward test "
                  "against its exact control. The RTH translation was tested and REJECTED outright.",
    },
    "ENGUQ_309_CDE": {
        "run": 309, "run_label": "#309 ENGU-Q crown + depth-graded compression x FOMC-morning 0.5x",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-09",
        "note": "ENGUQ_309_CD with half size before the FOMC statement, no model. Added 2026-09-09; "
                "ENGUQ_309_CD is the exact ablation control.",
        "caveat": "NOT SUPPORTED ON ENGU-Q's OWN STRETCHES - corrected the same day it was added. "
                  "The -0.499 EV R was a FULL-HISTORY read; by stretch the walk-forward bucket is 20 "
                  "trades and the LOCKBOX HAS NONE. tools/tilt_guard.py FAILS it: it loses to flat "
                  "leverage in the walk-forward and 17.1% of random calendars do as well. Forward "
                  "test only. v12 is validated on NOISE only.",
    },
    "NOISE_SBS_V90_K11": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v11 (v10 x 1.5 Friday)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-08",
        "caveat": "THE FRIDAY BLOCK GUARD-FAILED 2026-09-09, and the reason is subtle enough to state "
                  "in full. Friday genuinely IS the best weekday - rank 1 of 5 on both NOISE runs, by "
                  "$18k and $20k - and on RAW sizing it is the only weekday that adds money without "
                  "adding much drawdown. But ALL FIVE weekdays make money at 1.5x on raw, which is the "
                  "signature of leverage, and STACKED INSIDE the overlay it fails: on the crown run it "
                  "costs 13.6% more walk-forward drawdown and 13.9% more lockbox drawdown for 10% more "
                  "money, and on the paper run 11.3% of random day-sets of the same size do as well. "
                  "The problem is not Friday, it is 1.5x ON TOP of sizes that already hit the 3.0 cap "
                  "on 171 trades. A smaller multiplier inside the overlay is the obvious follow-up and "
                  "must be fenced, not tuned. The v12 FOMC block sits ABOVE this and passes on its own.",
        "note": "The crowned #243 config with KEEL v11: v10 (50-trade fast ledger, symmetric shade, "
                "1.5x on coiled-hour entries) times 1.5x on Friday entries, an a-priori day tilt "
                "found by the same scan that found compression and robust in 9 of 10 walk-forward "
                "years on both NOISE runs. Crown lockbox read $139k vs raw $82k at drawdown within "
                "10%. Added 2026-09-08; NOISE_SBS_V90 is the exact control.",
    },
    "ORB_R6_C15F": {
        "run": 314, "run_label": "#314 ORB crown + compression 1.5x x Friday 1.5x (no model)",
        "strategy_file": "ORB_3_6_R6.py", "picked": "2026-09-08",
        "caveat": "The Friday half GUARD-FAILED 2026-09-09 as a stacked tilt - see NOISE_243_KEEL11. "
                  "Friday really is the best weekday, rank 1 of 5 on both NOISE runs, but stacking "
                  "1.5x on top of an already-tilted book is where it turns into leverage. Forward "
                  "test only; ORB_R6_C15 is the compression-only control that isolates it.",
        "note": "The ORB crown with the compression tilt and a 1.5x Friday tilt stacked, no model. "
                "The one calendar/hour/side stack that clears walk-forward, lockbox and the drawdown "
                "band on ORB: lockbox $123k vs $102k for compression alone at drawdown +1.8%, 8 of "
                "10 walk-forward years helped. Added 2026-09-08; ORB_R6 is the raw control and "
                "ORB_R6_C15 the compression-only control.",
    },
    "ENGUQ_309_CD": {
        "run": 309, "run_label": "#309 ENGU-Q crown + depth-graded compression (no model)",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-08",
        "note": "The ENGU-Q crown with the compression tilt graded by squeeze depth: 2x when the "
                "60-minute Bollinger/Keltner ratio is under 0.85, 1.5x when merely compressed, 1x "
                "otherwise, no model. Added 2026-09-08; ENGUQ_309 is the raw control and "
                "ENGUQ_309_C15 the flat compression control.",
        "caveat": "GUARD-FAILED 2026-09-09. Under the SHIFT null - which keeps the squeeze's own run "
                  "lengths and firing rate and only breaks its alignment with the trades - 5.0% of "
                  "re-aimed versions of the same condition do as well, so the condition's SHAPE is "
                  "doing much of the work rather than where it points. The depth increment's lockbox "
                  "bucket is 7 trades with ONE at 92% of it. Forward test only.",
    },
    "ORB_R6_C15": {
        "run": 314, "run_label": "#314 ORB crown + compression tilt 1.5x (no model)",
        "strategy_file": "ORB_3_6_R6.py", "picked": "2026-09-07",
        "note": "The ORB crown with only the TTM round-6 compression tilt: 1.5x on trades entered "
                "while the 60-minute squeeze is on, no model. KEEL is NOT stacked on ORB (it hurts "
                "there). Added 2026-09-07; ORB_R6 is the exact control.",
        "caveat": "GUARD-FAILED 2026-09-09 and the 'travels' claim is withdrawn for ORB. The lockbox "
                  "read that sold it ($102k vs $87k at identical drawdown) rests on 21 trades with ONE "
                  "at 52% of the bucket. In the WALK-FORWARD, where there are 167 tagged trades, the "
                  "tilt earns +$36,745 but takes 13.6% MORE drawdown and exposure-matched flat leverage "
                  "beats it on MAR (1.17 vs 1.15). On ORB this is leverage. Forward test only.",
    },
    "ENGUQ_309_C15": {
        "run": 309, "run_label": "#309 ENGU-Q crown + compression tilt 1.5x (no model)",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-07",
        "note": "The ENGU-Q crown with only the compression tilt: 1.5x on coiled-hour entries, no "
                "model. Lockbox read $110k vs raw $86k at better drawdown. Added 2026-09-07; "
                "ENGUQ_309 is the exact control.",
    },
    "ENGUQ_309_K9": {
        "run": 309, "run_label": "#309 ENGU-Q crown + KEEL v9 (v8 x compression 1.5x)",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py", "picked": "2026-09-07",
        "note": "The ENGU-Q crown with KEEL v9. Walk-forward read $576k vs raw $471k at better "
                "drawdown; in the lockbox the model stood down so it equals the tilt alone. Added "
                "2026-09-07 beside ENGUQ_309_C15 (the no-model control) and ENGUQ_309_K (v4).",
    },
    "NOISE_SBS_V90_C15": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + compression tilt 1.5x (no model)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-07",
        "note": "The crowned #243 config with only the TTM round-6 compression tilt: 1.5x on trades "
                "entered while the 60-minute squeeze is on, 1.0 otherwise, no model anywhere. The "
                "attribution control for K9. Added 2026-09-07; NOISE_SBS_V90 is the exact control.",
    },
    "TTM_299_SSOF2": {
        "run": 459, "run_label": "#459 (TTM-ES30SSOF2) the book leg plus the open-bar tilt and the later fade",
        "strategy_file": "TTMSQZ_3_0_ES30SSOF2.py", "picked": "2026-09-09",
        "note": "Two validated single changes in one leg: 1.5 contracts on the session open-bar entry "
                "(run #368) and the momentum-fade exit waiting for a second fading bar (run #364). Run "
                "#369 passed all six gates with an overfit probability of 0.099 - the lowest this family "
                "has recorded - and cleared a bar set against the better parent rather than the incumbent. "
                "TTM_299_SS is the exact matched control. Reported per one contract; the deep-squeeze and "
                "open-bar tilts multiply, so the leg trades a 1.0 / 1.5 / 2.25 ladder. Run #369 was voided on "
                "2026-09-27 (impossible entry-bar stop exits); the same file with the stop fixed is run #459, "
                "the TTM leg of BOOK #463.",
    },
    "TTM_458_KEEL": {
        "run": 458, "run_label": "#458 (TTM-ES30SSOF2R347) roll-safe TTM at 3/4/7 x KEEL v12 frozen - SHADOW",
        "strategy_file": "TTMSQZ_3_0_ES30SSOF2R347.py", "picked": "2026-09-28",
        "note": "Roll-safe TTM run 458, already sized 3 / 4 / 7 whole ES contracts, with Custom ML KEEL v12 "
                "sizing frozen at 2025-07-01 - the config Frontier judged beside the adopted book. The book "
                "(#463) does not carry it; this is a shadow for forward evidence. Reported at its own contracts.",
    },
    "TTM_299_SSOF2R": {
        "run": 369, "run_label": "#369 cell with the roll guard (TTM-ES30SSOF2R)",
        "strategy_file": "TTMSQZ_3_0_ES30SSOF2R.py", "picked": "2026-09-27",
        "note": "Run 369 unchanged, on a price series with every true ES contract switch removed, so a "
                "roll is no longer read as an opening gap. On the validate window it is the roll audit "
                "figure to the dollar: 355 trades, $121,491, PF 2.79, lockbox unchanged. TTM_299_SSOF2 is "
                "the exact matched control. Reported per one contract; not in the book figure.",
    },
    "TTM_299_SSOF2R5": {
        "run": 428, "run_label": "#428 (TTM-ES30SSOF2R) roll-guarded book leg, entry cutoff 5",
        "strategy_file": "TTMSQZ_3_0_ES30SSOF2R.py", "picked": "2026-09-27",
        "note": "The roll-guarded leg at the cell its own validate crowned: no entries in the last five "
                "bars. Run 428 passed all six gates with an overfit probability of 0.036, the lowest in "
                "this family. Same trades as run #572. Since 2026-12-27 it is the TTM leg of the book the "
                "page shows (owner yes); the nightly book line stays on TTM_299_SSOF2. Reported per one contract.",
    },
    "TTM_299_SSO": {
        "run": 368, "run_label": "#368 (TTM-ES30SSO) the structural-stop leg with the open-bar tilt only",
        "strategy_file": "TTMSQZ_3_0_ES30SSO.py", "picked": "2026-09-24",
        "note": "One half of the combined book leg: 1.5 contracts on the session open-bar entry, where "
                "the overnight gap releases into an hour that is still coiled. Run #368 passed all six "
                "gates and cleared the bar written before it ran. It runs beside TTM_299_SS (neither "
                "change), TTM_299_SSF2 (the other half) and TTM_299_SSOF2 (both) so a forward result "
                "can be attributed. Reported per one contract; not in the book figure.",
    },
    "TTM_299_SSF2": {
        "run": 364, "run_label": "#364 (TTM-ES30SSF2) the structural-stop leg leaving on the second fading bar",
        "strategy_file": "TTMSQZ_3_0_ES30SSF2.py", "picked": "2026-09-24",
        "note": "The other half of the combined book leg: the momentum-fade exit waits for a second "
                "fading bar. Better on every base measured, and round 16a showed two bars is a sharp "
                "peak - three or more gives the drawdown back. Run #364 passed all six gates and "
                "cleared the bar written before it ran. Completes the two-by-two with TTM_299_SS, "
                "TTM_299_SSO and TTM_299_SSOF2. Reported per one contract; not in the book figure.",
    },
    "TTM_299_SSL": {
        "run": 352, "run_label": "#352 (TTM-ES30SS) the structural stop at verification length 16",
        "strategy_file": "TTMSQZ_3_0_ES30SS.py", "picked": "2026-09-24",
        "note": "The structural-stop file with the verification length at 16 instead of 20. It passed "
                "every gate and missed its bar on drawdown, so it is NOT a book candidate. It is here "
                "because it trades 41 times a year against 22 and its lockbox holds 40 trades against "
                "15 or 16 for every other TTM leg, so it gives a forward read on the structural stop in "
                "half the time. Reported per one contract; not in the book figure.",
    },
    "TTM_299_SS": {
        "run": 353, "run_label": "#353 (TTM-ES30SS20) the tilted ES 30m leg with the structural stop",
        "strategy_file": "TTMSQZ_3_0_ES30SS20.py", "picked": "2026-09-09",
        "note": "Run #340's leg with one change: the protective stop is the far side of the squeeze "
                "range rather than 1.5 ATR, which is the level that says the setup was wrong rather "
                "than a volatility multiple. Run #353 PASSED all six gates and cleared every clause "
                "of its pre-registered bar, at a LOWER drawdown than the leg it challenges in both "
                "the whole run and the lockbox. The verification length is pinned at 20 inside the "
                "file because the first attempt's search walked to a looser value and missed the bar. "
                "TTM_299_T is the exact matched control. Reported per one contract; not in the book "
                "figure until its BOOK run says so.",
    },
    "TTM_299_T": {
        "run": 340, "run_label": "#340 (TTM-ES30T) hourly-verified ES 30m squeeze, 1.5x on deep squeezes",
        "strategy_file": "TTMSQZ_3_0_ES30T.py", "picked": "2026-09-09",
        "note": "The run #299 crowned cell with one change that is not a trading rule: every "
                "trade is still taken, but the ones entered while the verifying hourly squeeze "
                "is DEEP (band-to-channel ratio at or under 0.85, the house threshold from the "
                "KEEL overlay) are sized 1.5. Run #340 PASSED all six gates and cleared the bar "
                "written before it ran; the search re-crowned the same cell, so TTM_299 is an "
                "exact matched control. Reported per one contract; carried at weight 3 in the book "
                "figure since the owner swapped it in on 2026-09-09 (BOOK run #341: 4.9 percent more "
                "money at an identical drawdown, a 3 percent bigger lockbox, and a book MAR clause "
                "missed by 0.15 of a percent, overridden knowingly).",
    },
    "TTM_299": {
        "run": 299, "run_label": "#299 (TTM-ES30N) hourly-verified ES 30m squeeze",
        "strategy_file": "TTMSQZ_3_0_ES30N.py", "picked": "2026-09-08",
        "note": "The TTM Squeeze family crown, adopted as a BOOK LEG (not a standalone) after BOOK "
                "run 336 vs 337: three ES contracts on the ORB 234 + ENGU-Q 309 baseline raised annualised "
                "MAR 16 percent at identical drawdown, every slice improved. Run 299 PASSED every gate on a "
                "4-knob fenced neighbourhood (WF 6/8, PBO 0.24, lockbox PF 2.27); daily profits uncorrelated "
                "with both crowns. Reported per one contract; BOOK 336 weight is 3. ES 30m RTH; the 30-minute "
                "master ends 2026-06-30 and the tail is rebuilt nightly from the NinjaTrader ES 10s file.",
    },
    "NOISE_SBS_V90_C15G": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + compression tilt 1.5x on the validated gate (run 333)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-08",
        "note": "The crowned #243 config with the TTM compression tilt on the gate Auto-Validate crowned "
                "twice (run 321 as a filter, run 333 as this 1.5x tilt, PASS 6/6 and pre-registered bar "
                "cleared): 1.5x on trades entered while the 30-minute squeeze is at or under ratio 1.15, "
                "length 16; 1.0 otherwise; no model. Added 2026-09-08 at the owner request; NOISE_SBS_V90 "
                "is the raw control and NOISE_SBS_V90_C15 (hourly gate) the a-priori control.",
    },
    "NOISE_SBS_V90_K8": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v8 (symmetric shade, fast 50)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-07",
        "note": "The crowned #243 config with KEEL v8: the K7 rule made symmetric - a 50-trade "
                "fast ledger, shade from t below -0.5, lean 1.0 against the score within 0.5x to "
                "1.5x. Lockbox read on the NOISE crown $103k vs raw $82k at identical drawdown. "
                "Added 2026-09-07 as the third rung of the forward ladder; NOISE_SBS_V90 is the "
                "exact control.",
    },
    "NOISE_SBS_V90_K7": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v7 (fast distrust + shade when wrong)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-07",
        "note": "The crowned #243 config with KEEL v7: v6 plus a shade rule - when the 100-trade "
                "fast ledger says the model is confidently wrong, size leans against the score "
                "(0.75x to 1.25x) instead of resting at 1.0. Lockbox read better than v6 on both "
                "NOISE runs at lower drawdown. Added 2026-09-07 beside K6 as a forward A/B; "
                "NOISE_SBS_V90 is the exact control.",
    },
    "NOISE_SBS_V90_K6": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL v6 (steeper schedule + fast distrust)",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-07",
        "note": "The crowned #243 config with KEEL v6: same model as the K leg, steeper size "
                "schedule (slope 1.5, floor 0.75x, ceiling 2x, trust from ledger t 0.5 to 1.0) "
                "plus a 100-trade fast-distrust ledger that can only cut size back to 1.0. "
                "Walk-forward +37% net on #243 with lockbox at raw's drawdown. Added 2026-09-07 "
                "beside the K leg (replacing the never-traded v5 leg); NOISE_SBS_V90 is the "
                "exact control.",
    },
    "NOISE_SBS_V90_K": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + KEEL skill-gated tilt",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-09-06",
        "note": "The crowned #243 config with KEEL (augur_engine/ml_keel.py): every trade is "
                "taken; a logistic + ExtraTrees stack scores each trade's expectancy and the "
                "size tilt's slope is earned from the overlay's own out-of-sample dollar "
                "ledger - no demonstrated skill, size 1.0. Bounds 0.5x-2x, mean-1 by "
                "construction, no cut-off. Added 2026-09-06 as the first forward test of the "
                "new overlay; NOISE_SBS_V90 is its exact control.",
    },
    "NOISE_SBS_V90_T": {
        "run": 243, "run_label": "#243 (Short Veto + Wild10) + xgb/tier size tilt",
        "strategy_file": "NOISE_1_0.py", "picked": "2026-08-24",
        "note": "The crowned #243 config with run #243's size-TILT construct: every trade "
                "is taken, and an xgb model's score only sets the SIZE (0.5x under 45%, 1x "
                "45-55%, 2x over 55%, mean-1 normalised, capped 3x). xgb/tier was picked by "
                "the standing pre-registered tilt selection metric — pre-lockbox recovery, "
                "where it ranks first of the ten tilt rows (18.82) — NOT et/tier, which "
                "leads only on raw pre-lockbox PnL and also wins the lockbox, so choosing "
                "it would read as lockbox-informed selection. Added at owner ask 2026-08-24 "
                "beside the hybrid leg.",
        "caveat": "THE TILT MECHANISM IS PRE-REGISTERED DEAD FOR BACKTEST ADOPTION — the "
                  "2026-08-10 test ran 0/12 clear of the bar on causal scores. This leg "
                  "exists to gather FORWARD evidence only and must never be crowned or "
                  "adopted off backtest numbers. The claim to falsify: from 2026-08-24 it "
                  "beats its matched raw control NOISE_SBS_V90 on recovery factor. "
                  "NOISE_SBS_V90 is its exact control — identical file and params, tilt "
                  "off; the tilt takes the identical trade list at different sizes.",
    },
    "ORB_H": {
        "run": 234, "run_label": "#234 (ORB-42) + rf hybrid gate", "strategy_file": "ORB_3_6_C2.py",
        "picked": "2026-08-21",
        "note": "The ORB leg with the run #234 ML gate switched on in HYBRID mode: trades "
                "scoring under 45% are skipped and the survivors are sized by score. Crowned "
                "on pre-lockbox data by the pre-registered rule and then HELD its one look at "
                "the lockbox (held-out PF 1.569 vs 1.453 ungated, drawdown -1,169 vs -1,286 "
                "pts). Size divisor re-calibrated for this base on 2026-08-21.",
        "caveat": "Its matched RAW control is the ORB leg -- identical strategy file and params, "
                  "gate off -- so any difference between the two rows is the gate and nothing else. "
                  "Re-based from #230 on 2026-08-21; earlier ORB_H rows measured the #230 gate.",
    },
    "NOISE_H_RF": {
        "run": 231, "run_label": "#231 (NOISE-7) + rf hybrid gate", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-16",
        "note": "The owner's pick, and the better-grounded of the two NOISE gates. On the years "
                "the selection rule is ALLOWED to see, rf recovery 19.72 beats ungated 14.23 -- "
                "one of only two hybrids that clear that bar, and tree is not one of them. It is "
                "also 2nd of five on BOTH sides of the lockbox boundary: the only variant that is "
                "neither a pre-lockbox darling that collapsed nor a hindsight favourite.",
        "caveat": "It does NOT beat ungated out of sample -- recovery 1.69 vs 1.79, on less than "
                  "half the money (1,405 vs 2,943 pts). What it does is HALVE the drawdown (831 "
                  "vs 1,640) at about the same risk-adjusted return. Read it as a risk reducer "
                  "and a sizing-up lever, not as an edge.",
    },
    "NOISE_H": {
        "run": 225, "run_label": "#225 (NOISE-6) + tree hybrid gate", "strategy_file": "NOISE_1_0.py",
        "picked": "2026-08-16",
        "note": "Run #225's crowned config with a tree hybrid gate at the crowned 0.55 floor. In "
                "that run's held-out year this row was the standout: PF 1.240 vs 1.128 ungated, "
                "$3,117 vs $2,286, drawdown -1,079 vs -1,521.",
        "caveat": "NOT A CROWN, and it must not be reported as one. Its PRE-lockbox recovery "
                  "(5.96) was the WORST of the five hybrids, so the selection rule -- which only "
                  "sees pre-lockbox data -- would never have picked it; the lockbox win is "
                  "hindsight. #225's actual crowned gate (logistic@0.55) FAILED its lockbox. This "
                  "leg is a pre-registered forward test: it should beat NOISE_225 on recovery "
                  "from 2026-08-16 on, and if it does not, the lockbox row was noise.",
    },
    "ENGUQ_335_S1": {
        "run": 335, "run_label": "#335 crown knobs, entry window 09:30-16:00 ET (round 62, arm S1)",
        "strategy_file": "ENGUQ_1M_ETH_R62_1_0.py",
        "picked": "2026-09-29",
        "note": "FORWARD SHADOW, NO ORDERS. The round-62 idea: ENGU-Q reads the imbalance of "
                "buyers and sellers, and outside the US cash session there is not enough size on "
                "the tape for that imbalance to mean anything. One gate, on the SIGNAL bar only; "
                "exits, stops, trailing and the hold are the crown's, unchanged. On history "
                "(ADJ_NQ_1m_ETH, drawdown valued daily) it lifted ROC at a $30k drawdown from "
                "26.8 to 33.2 walk-forward and 44.4 to 62.6 in the sealed year, cut the "
                "walk-forward drawdown 28%, and took the sealed year's one-trade dependency from "
                "-$16,283 to -$2,567. Day-one survival was 36-39% for gated entries against "
                "11-15% for the entries removed, in all four eras with no drift.",
        "caveat": "Round 62 FAILED two of its six pre-registered clauses (walk-forward Sortino "
                  "3.59 vs 3.66, and the sealed year is still negative without its biggest "
                  "trade), so no validate was queued and this is NOT a candidate. It rides "
                  "forward only. The bar is in ENGUQ_R62_FORWARD_PREREG.md: day-one survival "
                  "must beat the removed entries by 15+ points, read ONLY at 60 and 150 gated "
                  "entries. Control = ENGUQ_335. NinjaTrader does not run this cell.",
    },
    "ENGUQ_335_S2": {
        "run": 335, "run_label": "#335 crown knobs, entry window 08:00-17:00 ET (round 62, arm S2)",
        "strategy_file": "ENGUQ_1M_ETH_R62_1_0.py",
        "picked": "2026-09-29",
        "note": "FORWARD SHADOW, NO ORDERS. The same gate as ENGUQ_335_S1 over a wider window - "
                "the one a purely mechanical rule selects, taking every hour whose median "
                "one-minute volume is at or above the tape's own median, which lands on hours "
                "08 through 16 ET. On history this is the only window that clears round 62's "
                "failing clause (forward net survives deleting its biggest trade, +$773).",
        "caveat": "EXPLORATORY AND CANNOT BE ADOPTED ON ITS OWN EVIDENCE. The volume rule was "
                  "written down AFTER the round-62 plateau table had been read, so choosing this "
                  "window on that history would be picking the bar after seeing the answer. It "
                  "rides to answer one question: does the wider window behave like the cash "
                  "session or not? If S1 fails and this passes, that is evidence the plateau was "
                  "noise, NOT a pass. Control = ENGUQ_335. NinjaTrader does not run this cell.",
    },
    "ENGUQ_335_VC": {
        "run": 335, "run_label": "#335 validate pick (its own best cell, not the R2 defaults)",
        "strategy_file": "ENGUQ_1M_ETH_R2_1_0.py",
        "picked": "2026-09-08",
        "note": "FORWARD TEST beside the crown (owner 2026-09-08 evening: \"go for all\"). This is "
                "run #335's validate.champion -- the cell the Auto-Validate selected when it "
                "searched the whole R2 file: buf_atr 0.4, tl_len 238, trail_frac 4.0, ema_len 1340, "
                "atr_len 28, act_R 2.5, breakeven_R 1.0, limit_atr 0.1, er_len 100, stop_mult 1.2, "
                "regime_len 5, min_brk 1.4, vol_mult 0.0, er_th 0.0. Run doc reads: IS (first 75%) "
                "870 trades / PF 2.26; whole window 1,344 trades / PF 1.82 / $541k / DD $66.6k; "
                "entry-sliced held-out year 128 trades / PF 1.455 / $49,812 / DD $47,779. The "
                "PASS verdict (6/6, WF 8/8, lockbox held, PBO 0.385) belongs to this cell.",
        "caveat": "Weaker held-out year than the crown's R2 defaults on the same tape ($49,812 at "
                  "PF 1.455 vs $88,380 at PF 1.675), 16.8% win rate, and an early 1.0 R breakeven "
                  "(memory: an early breakeven flatters EV R while losing money). That is why it "
                  "is a forward test and not the crown -- ENGUQ_335 is its control; judge them on "
                  "the same forward tape. NinjaTrader does not run this cell.",
    },
    "ENGUQ_335": {
        "run": 335, "run_label": "#335 (ENGU-Q ETH, R2 = #309 with breakeven 2.0 R / stop 1.0)",
        "strategy_file": "ENGUQ_1M_ETH_R2_1_0.py",
        "picked": "2026-09-08",
        "note": "THE FAMILY CROWN since 2026-09-08, replacing #309 (owner: \"crown R2 once the "
                "validate passes, swap the paper leg\"). R2 is the #309 configuration with two "
                "risk knobs corrected -- breakeven 3.0 R -> 2.0 R, stop 1.3 -> 1.0 ATR -- in a "
                "sibling file whose trading logic is byte-identical. Measured continuously "
                "over 2010-06-07..2026-06-30, NQ 1m ETH, cost 0.533, mult 20 (tools/"
                "queue_guard.py, entry-sliced): selection n=1,830 / PF 1.714 / net $522,613 / "
                "DD $38,687 / EV R 0.505 / R per YR 61.7; held-out year n=118 / PF 1.675 / "
                "net $88,380 / DD $41,534 / EV R 0.487 / R per YR 57.5; top-10 share 52% "
                "(#309: 53%); longest hold 142 days (#309: 282). Beats #309 on every read. "
                "Auto-Validate run #335: verdict PASS (checks 6/6: plateau, wfe, sample, "
                "consistency, pbo, luck; WF folds_held 8 of 8, WFE 1.405, DSR 0.997; plateau "
                "HIGH GROUND 24/24; PBO 0.385 = some overfit risk; lockbox pass=true, 129 "
                "trades / PF 1.53). No ML gate on this leg.",
        "caveat": "SAID PLAINLY: run #335 searched the whole file (every knob open except the "
                  "two fenced ones) and its own best cell is a DIFFERENT configuration "
                  "(ema_len 1340, trail_frac 4.0, breakeven_R 1.0, vol_mult 0.0, limit_atr "
                  "0.1) whose entry-sliced held-out year is weaker than these defaults "
                  "($49,812 at PF 1.455 vs $88,380 at PF 1.675). This leg trades the R2 "
                  "DEFAULTS the owner compared; the run certifies the landscape, not that "
                  "cell. PBO 0.385 is the one soft check. #309 stays running directly beside "
                  "it as the matched control (LEG_SOURCE[\"ENGUQ_309\"]). NinjaTrader was "
                  "swapped to these exact knobs at 21:41 the same night (owner: go for all; "
                  "RegimeLen dll deployed) -- the port's limit-entry / ER / regime code had never "
                  "run live before, so the nightly reconcile against this leg is its parity "
                  "check from 2026-09-09. See ENGUQ.md CROWN CHANGE 2026-09-08.",
    },
    "ENGUQ_309": {
        "run": 309, "run_label": "#309 (ENGU-Q ETH, EV R / R-YR crown)",
        "strategy_file": "ENGUQ_1M_ETH_ER_1_0.py",
        "picked": "2026-09-05",
        "note": "THE NEW FAMILY CROWN, replacing #226 (owner, 2026-09-05: \"crown #309 and "
                "swap the paper leg to it\"). Same strategy file as ENGUQ_ER but a different "
                "cell of its search space (er_th=0.0, gate off). Measured continuously over "
                "2010-06-07..2026-06-30, NQ 1m ETH, cost 0.533, mult 20 (tools/"
                "continuous_lb_check.py): selection n=1,505 / PF 1.661 / net $505,756 / "
                "DD $44,403 / EV R 0.439 / R per YR 43.9; held-out year n=99 / PF 1.620 / "
                "net $85,511 / EV R 0.407 / R per YR 40.4; top-10 share of selection net "
                "53% (ex-top-10 still nets $235,741); longest hold 282 days. Whole-window "
                "parity: n=1,604 / PF 1.655 / net $591,267, matching the run doc's own "
                "validate.total_trades=1604. Run doc verdict PASS (checks 6/6: plateau, "
                "wfe, sample, consistency, pbo, luck; WF folds_held 6 of 8; lockbox "
                "pass=true, reload 112 trades / PF 1.541). flags.gate: \"UNGATED WINS "
                "PRE-LOCKBOX -- no gate earns its keep\", so this leg runs with no ML gate.",
        "caveat": "THE HONEST MARK AGAINST IT: #309 loses to #226 on held-out R per YR "
                  "(40.4 vs 68.5) because it trades about half as often (99 lockbox "
                  "entries vs 188) -- say this plainly whenever the swap is cited. #226 "
                  "is the outgoing family crown, not deleted or reinstated as a running "
                  "leg -- see LEG_SOURCE[\"ENGUQ\"]. The #265 pair (ENGUQ_ER/ENGUQ_ER_H) "
                  "and ENGUQ_L50 are UNTOUCHED by this crown move: ENGUQ_ER/ENGUQ_ER_H is "
                  "the outgoing paper control and ENGUQ_L50 is its own active "
                  "pre-registered hybrid test, deliberately left running; the owner can "
                  "retire either on request. See ENGUQ.md's CROWN CHANGE 2026-09-05 "
                  "section for the full writeup.",
    },
}

PAPER_LEGS = [
    # ORB: the engine's touch-entry volume filter is LOOK-AHEAD (2026-08-11 audit,
    # see PAPER_TRADING.md) — these shadow numbers are NOT live-achievable. Kept as
    # a flagged reference line; the live candidate is the NT-side ORB V2 chase.
    # history_from matches ORB_H's window so the two legs are the SAME backtest with the
    # gate off/on. Verified 2026-08-16: the 150-day window and the full history produce a
    # bit-identical trade set here, so this changes no number today -- it just stops a
    # future warm-up difference from quietly turning the control into a different
    # experiment. Costs about a second.
    {"key": "ORB", "strategy": "ORB_3_6_C2.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_234, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB"]},
    # ADDED 2026-09-05 (owner: "if 314 is best crown it"). The NEW ORB crown -- see ORB_314's
    # comment block above for why it took the crown on RISK rather than on money, and ORB.md's
    # CROWN CHANGE 2026-09-05 section for the writeup. This is an ADDITION, not a swap in
    # place: the #234 leg immediately above and its gated twin ORB_H are DELIBERATELY left
    # running as the matched control, exactly as the ENGU-Q crown swap left #265 in place.
    # Same file, same instrument, same window, same costs -- the EXIT is the only difference,
    # so any gap between the two rows is the exit and nothing else. No ML gate on this leg:
    # ORB_H's gate was calibrated on #234 and re-basing it is a separate decision.
    {"key": "ORB_R6", "strategy": "ORB_3_6_R6.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_314, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB_R6"]},
    # ADDED 2026-09-27 (owner via MANAGER). Run #257, the most-money ORB, as a third forward
    # read beside the crown (ORB_R6) and the control (ORB). Same instrument, window and costs;
    # the params above reproduce run #257 to the cent. No ML gate. See ORB_257's comment block.
    {"key": "ORB_257", "strategy": "ORB_3_6_E1.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_257, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB_257"]},
    # ADDED 2026-09-30 (owner Q6 via MANAGER: shadow first). Run #239 beside its exact control ORB (#234):
    # same file family, instrument, window and costs; only the breakeven trigger differs. No ML gate.
    {"key": "ORB_239", "strategy": "ORB_3_6_BE08.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_239, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB_239"]},
    # ADDED 2026-10-02 (owner GO via MANAGER; docs/DIP_FORWARD.md). DIP forward shadows - NO ORDERS. The files
    # return dollars with costs inside (cost 0, mult 1) and their real exit price at index 5 (px_tuple6).
    # Full history so the 300-session trend filter and every position match the validated run exactly.
    {"key": "DIP_ES_452", "strategy": "NQDIP_1_3.py", "instrument": "ES", "timeframe": "5m",
     "session": "rth", "params": DIP_ES_452, "cost_pts": 0.0, "mult": 1.0, "px_tuple6": True,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["DIP_ES_452"]},
    {"key": "DIP_NQ_433", "strategy": "NQDIP_1_2.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": DIP_NQ_433, "cost_pts": 0.0, "mult": 1.0, "px_tuple6": True,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["DIP_NQ_433"]},
    # ADDED 2026-09-08 (owner: "crown R2 once the validate passes, swap the paper leg").
    # THE ENGU-Q family crown -- see ENGUQ_335's comment block above and ENGUQ.md's
    # CROWN CHANGE 2026-09-08 section. An ADDITION, not a swap-in-place: the #309 row
    # directly below keeps running as the matched control (same lineage, same window,
    # only the breakeven and stop differ). No ML gate on this leg.
    {"key": "ENGUQ_335", "strategy": "ENGUQ_1M_ETH_R2_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_335,
     "cost_pts": _ENGUQ_COST_PTS, "master_source": _ENGUQ_MASTER, "mult": _NQ_MULT,
     "source": LEG_SOURCE["ENGUQ_335"]},
    # ADDED 2026-09-08 evening (owner: "go for all"): run #335's own selected cell as a
    # FORWARD TEST beside the crown -- see ENGUQ_335_VC's comment block. Control = ENGUQ_335.
    # ADDED 2026-09-29 (owner GO via MANAGER on round 62 option (a)): the cash-session entry
    # gate as a NO-ORDER forward shadow beside the crown. Control = ENGUQ_335. Bar written
    # first, in ENGUQ_R62_FORWARD_PREREG.md. Neither arm carries a NinjaTrader row.
    {"key": "ENGUQ_335_S1", "strategy": "ENGUQ_1M_ETH_R62_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_335_S1,
     "cost_pts": _ENGUQ_COST_PTS, "master_source": _ENGUQ_MASTER, "mult": _NQ_MULT,
     "source": LEG_SOURCE["ENGUQ_335_S1"]},
    {"key": "ENGUQ_335_S2", "strategy": "ENGUQ_1M_ETH_R62_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_335_S2,
     "cost_pts": _ENGUQ_COST_PTS, "master_source": _ENGUQ_MASTER, "mult": _NQ_MULT,
     "source": LEG_SOURCE["ENGUQ_335_S2"]},
    {"key": "ENGUQ_335_VC", "strategy": "ENGUQ_1M_ETH_R2_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_335_VC,
     "cost_pts": _ENGUQ_COST_PTS, "master_source": _ENGUQ_MASTER, "mult": _NQ_MULT,
     "source": LEG_SOURCE["ENGUQ_335_VC"]},
    # ADDED 2026-09-05 (owner: "crown #309 and swap the paper leg to it"). The NEW
    # ENGU-Q family crown -- see ENGUQ_309's own comment block above for the full
    # evidence and ENGUQ.md's CROWN CHANGE 2026-09-05 section for the writeup. This is
    # an ADDITION, not a swap-in-place: the #265 efficiency-gated pair immediately below
    # (ENGUQ_ER_H, which emits its own control as ENGUQ_ER) and the ENGUQ_L50 leg further
    # down are DELIBERATELY left untouched -- ENGUQ_ER/ENGUQ_ER_H is the outgoing paper
    # control (the config #309 is replacing as the crown) and ENGUQ_L50 is its own,
    # unrelated, active pre-registered hybrid test. The owner can retire either on
    # request; nothing here does it automatically. No ML gate on this leg.
    {"key": "ENGUQ_309", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT, "source": LEG_SOURCE["ENGUQ_309"]},
    # ADDED 2026-09-06: the crown with KEEL (see ENGUQ_309_KEEL). FORWARD EVIDENCE ONLY.
    {"key": "ENGUQ_309_K", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_KEEL, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["ENGUQ_309_K"]},
    # ETH since 2026-08-17: the RTH leg was forward-testing the variant this project's own
    # docs had already deprecated as not live-realistic. See ENGUQ_226_ETH above.
    # RETIRED FROM PAPER 2026-08-21 (owner: "replace the old enguq"): the #226 raw leg is
    # superseded by the #265 efficiency-gated pair below. Provenance stays in LEG_SOURCE.
    # #265 raw + its crowned hybrid: ONE backtest, two rows. ENGUQ_ER_H applies the logistic
    # overlay; emit_ungated_as publishes the same backtest's pre-gate trades as ENGUQ_ER, so
    # the raw row is the gated row's exact control and nothing is confounded.
    {"key": "ENGUQ_ER_H", "strategy": "ENGUQ_1M_ETH_ER25_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_ER25,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_ER_GATE, "history_from": _GATE_HISTORY_FROM,
     "emit_ungated_as": "ENGUQ_ER", "source": LEG_SOURCE["ENGUQ_ER_H"]},
    # ADOPTED 2026-08-18 (owner: "lets go with the .50"). Runs ALONGSIDE the #226 leg above,
    # not instead of it: that leg is the matched control -- identical config, identical tape,
    # the entry is the only difference -- so this pair forward-tests the shallow limit itself
    # rather than just tracking a new number. See LEG_SOURCE["ENGUQ_L50"] for the caveats.
    {"key": "ENGUQ_L50", "strategy": "ENGUQ_1M_ETH_LIM50_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_LIM50,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT, "source": LEG_SOURCE["ENGUQ_L50"]},
    # RETIRED 2026-08-16 (owner: "remove the old noise raw"). This was NOISE_FROZEN -- the
    # hand-assembled round-12 config that was never crowned by any auto-validate. Three
    # consecutive validates (#202, #225, #231) all landed on the NOISE_225 dict instead, and
    # as of tonight NinjaTrader runs that config too, so this leg was measuring a variant
    # nothing else in the system uses. Its provenance block stays in LEG_SOURCE so old daily
    # reports that reference it still resolve.

    # RETIRED 2026-08-23: the NOISE_SBS leg (run #241, added 2026-08-21) came off the
    # board when the owner moved the crown to run #243 -- the crown leg tracks the
    # crown, exactly as the ENGU-Q raw leg was replaced on 2026-08-21. Its provenance
    # block stays in LEG_SOURCE so its two days of nightly history still resolve.
    #
    # ADDED 2026-08-23, the day the owner crowned run #243 ("Short Veto + Wild10").
    # The crowned NOISE config: champion core + skip short entries the day after a
    # weak close + skip ALL entries the day after a top-decile volatility session.
    # Runs the same base file as every other NOISE leg; NOISE_225 below (emitted by
    # NOISE_H) is its matched RAW control -- the two filters are the only difference.
    # No gate: the crown is the RAW config. history_from matches the gated legs so
    # all four NOISE rows are computed over the identical window.
    # THE CROWN, MOVED HERE 2026-09-05. #243 below stays as the matched control -- one
    # backtest apart in two knobs, so any gap between the two rows is those two knobs and
    # nothing else. Its gate and tilt overlays keep running against #243 as their control,
    # which is why that leg is not retired.
    {"key": "NOISE_304", "strategy": "NOISE_1_1_NBHD.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": NOISE_304_NBHD, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["NOISE_304"]},
    # ADDED 2026-09-28 (owner adopted BOOK #449 over #366). The book's NOISE leg: run #422, the #304 core with
    # the hourly-compression size tilt at 1.75x. NOISE_304 above is its matched control. No ML gate.
    {"key": "NOISE_422", "strategy": "NOISE_1_8_CT304H.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": NOISE_422, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "size_contract": True, "book_weight": 1.0,
     "source": LEG_SOURCE["NOISE_422"]},

    {"key": "NOISE_SBS_V90", "strategy": "NOISE_1_0.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": NOISE_243_SBS_V90, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["NOISE_SBS_V90"]},

    # ADDED 2026-08-24 (owner: add the run-243 hybrid to paper). The crown config above
    # with run #243's own chosen gate (et@0.50, hybrid) as an overlay. The raw
    # NOISE_SBS_V90 leg above is its matched control -- identical file and params, gate
    # off, same full-history window -- so any difference between the two rows is the
    # gate and nothing else. FORWARD EVIDENCE ONLY: the gate family is closed for
    # backtest adoption (see NOISE_243_GATE's block).
    {"key": "NOISE_SBS_V90_H", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_GATE, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_H"]},
    # ADDED 2026-08-24 beside the hybrid: the same crown with run #243's size TILT
    # (xgb/tier -- picked by the standing pre-registered tilt metric, pre-lockbox
    # recovery). A tilt takes EVERY trade the raw crown takes and only resizes it, so
    # NOISE_SBS_V90 is again the exact control. FORWARD EVIDENCE ONLY: the tilt
    # mechanism was pre-registered dead for backtest adoption on 2026-08-10 (0/12).
    {"key": "NOISE_SBS_V90_T", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_TILT, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_T"]},
    # ADDED 2026-09-06: the same crown with KEEL, the skill-gated expectancy tilt (see
    # NOISE_243_KEEL's block). Takes every trade the raw crown takes; NOISE_SBS_V90 is the
    # exact control. FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K"]},
    # ADDED 2026-09-07: KEEL v6, steeper schedule + fast distrust (see NOISE_243_KEEL6). FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K6", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL6, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K6"]},
    # ADDED 2026-09-07: KEEL v7 = v6 + shade when wrong (see NOISE_243_KEEL7). FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K7", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL7, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K7"]},
    # ADDED 2026-09-07: KEEL v8 = symmetric shade, fast 50 (see NOISE_243_KEEL8). FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K8", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL8, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K8"]},
    # ADDED 2026-09-07: KEEL v9 = v8-100 x compression 1.5x, and its no-model control. FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K9", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL9, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K9"]},
    {"key": "NOISE_SBS_V90_C15", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_COMP15, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_C15"]},
    # ADDED 2026-09-08 (owner: "continue with all" on the BOOK-336 adoption): the TTM diversifier leg,
    # the first ES leg and the first 30-minute leg in the paper book. One contract here. It carried the
    # book figure at weight 3 for one day and became the CONTROL on 2026-09-09, when the owner swapped
    # the book onto the tilted leg below. FORWARD EVIDENCE ONLY.
    {"key": "TTM_299", "strategy": "TTMSQZ_3_0_ES30N.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299"]},
    # ADDED 2026-09-09: the validated deep-squeeze tilt (run 340) beside the untilted TTM leg, which is
    # its exact matched control. THE BOOK LEG since the owner swapped it in the same day, at weight 3.
    # FORWARD EVIDENCE ONLY.
    {"key": "TTM_299_T", "strategy": "TTMSQZ_3_0_ES30T.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_T,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299_T"]},
    # THE BOOK LEG since 2026-09-09, at weight 3, after BOOK run #371 cleared every clause of the canonical
    # bar. Both later validated changes in one leg (runs 368 + 364, combined as run 369); TTM_299_SS stays
    # beside it as the exact matched control.
    {"key": "TTM_299_SSOF2", "strategy": "TTMSQZ_3_0_ES30SSOF2.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSOF2,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True, "book_weight": 3.0,
     "source": LEG_SOURCE["TTM_299_SSOF2"]},
    # The validated structural stop - the book leg for a few hours on 2026-09-09, now the control:
    # same trades and same tilt as TTM_299_T, which stays beside it as the exact matched control -
    # only the protective stop differs. Leg validate #353, stress read, and BOOK run #361 all clear.
    {"key": "TTM_299_SS", "strategy": "TTMSQZ_3_0_ES30SS20.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SS,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299_SS"]},
    # ADDED 2026-09-24: the two halves of the combined leg, each alone, so the four structural-stop legs
    # form a complete two-by-two, plus the fast leg (run 352) for evidence speed. FORWARD EVIDENCE ONLY -
    # none of the three is in the book figure.
    {"key": "TTM_299_SSO", "strategy": "TTMSQZ_3_0_ES30SSO.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSO,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299_SSO"]},
    {"key": "TTM_299_SSF2", "strategy": "TTMSQZ_3_0_ES30SSF2.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSF2,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299_SSF2"]},
    {"key": "TTM_299_SSL", "strategy": "TTMSQZ_3_0_ES30SS.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSL,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True,
     "source": LEG_SOURCE["TTM_299_SSL"]},
    # ADDED 2026-09-28: the roll-guarded leg at 369s cell (its matched control is TTM_299_SSOF2) and at
    # 428s crowned cell (the STAGED book leg). FORWARD EVIDENCE ONLY.
    {"key": "TTM_299_SSOF2R", "strategy": "TTMSQZ_3_0_ES30SSOF2R.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSOF2R,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True, "contract_px": True, "size_contract": True,
     "source": LEG_SOURCE["TTM_299_SSOF2R"]},
    {"key": "TTM_299_SSOF2R5", "strategy": "TTMSQZ_3_0_ES30SSOF2R.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_299_SSOF2R5,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True, "contract_px": True, "size_contract": True,
     "source": LEG_SOURCE["TTM_299_SSOF2R5"]},
    # SHADOW TTM KEEL (2026-09-28): see TTM_458_KEEL_GATE. Full history so the frozen KEEL state is built
    # on the same pre-2025-07-01 trades Custom ML scored.
    {"key": "TTM_458_KEEL", "strategy": "TTMSQZ_3_0_ES30SSOF2R347.py", "instrument": "ES",
     "timeframe": "30m", "session": "rth", "params": TTM_458,
     "cost_pts": _ES_COST_PTS, "mult": _ES_MULT, "px_tuple6": True, "contract_px": True, "book_weight": 1.0,
     "gate": TTM_458_KEEL_GATE, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["TTM_458_KEEL"]},
    # ADDED 2026-09-08 (owner): the validated-gate tilt leg beside C15. FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_C15G", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_COMP15G, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_C15G"]},
    # ADDED 2026-09-09: the FOMC pre-statement half-size tilt, one leg per family beside its exact
    # ablation control (see FOMC_HALF). FORWARD EVIDENCE ONLY.
    # ADDED 2026-11-22 (owner): the NinjaTrader KEEL legs. gate + size_contract = KEEL v12 over the file's
    # folded trades, then unfolded (run_shadow). nt_keel: api/gate_live.py /keel serves their live size.
    {"key": "NOISE_555_K12", "strategy": "NOISE_1_8_CT304H_FT.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_555,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT, "size_contract": True, "nt_keel": True,
     "gate": NOISE_555_KEEL12, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_555_K12"]},
    {"key": "NOISE_545_K12", "strategy": "NOISE_1_8_CT304H_KFX.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_545,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT, "size_contract": True, "nt_keel": True,
     "gate": NOISE_545_KEEL12, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_545_K12"]},
    {"key": "NOISE_SBS_V90_K12", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL12, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K12"]},
    {"key": "ORB_R6_C15FE", "strategy": "ORB_3_6_R6.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_314, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ORB_314_COMP15FE, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["ORB_R6_C15FE"]},
    {"key": "ENGUQ_309_CDE2", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_COMPDE2, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["ENGUQ_309_CDE2"]},
    {"key": "ENGUQ_309_CDE", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_COMPDE, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["ENGUQ_309_CDE"]},
    # ADDED 2026-09-08: KEEL v11 = v10 x 1.5 Friday (see NOISE_243_KEEL11). FORWARD EVIDENCE ONLY.
    {"key": "NOISE_SBS_V90_K11", "strategy": "NOISE_1_0.py", "instrument": "NQ",
     "timeframe": "5m", "session": "rth", "params": NOISE_243_SBS_V90,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_243_KEEL11, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_SBS_V90_K11"]},
    # ADDED 2026-09-07: the compression tilt travels - ORB and ENGU-Q crowns, no model. FORWARD EVIDENCE ONLY.
    {"key": "ORB_R6_C15F", "strategy": "ORB_3_6_R6.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_314, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ORB_314_COMP15F, "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB_R6_C15F"]},
    {"key": "ENGUQ_309_CD", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_COMPD, "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ENGUQ_309_CD"]},
    {"key": "ORB_R6_C15", "strategy": "ORB_3_6_R6.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_314, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ORB_314_COMP15, "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ORB_R6_C15"]},
    {"key": "ENGUQ_309_C15", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_COMP15, "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ENGUQ_309_C15"]},
    {"key": "ENGUQ_309_K9", "strategy": "ENGUQ_1M_ETH_ER_1_0.py", "instrument": "NQ",
     "timeframe": "1m", "session": "eth", "params": ENGUQ_309,
     "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ENGUQ_309_KEEL9, "history_from": _GATE_HISTORY_FROM, "source": LEG_SOURCE["ENGUQ_309_K9"]},

    # RETIRED 2026-09-09, the same day it was added and before it ever wrote a row (owner:
    # "retire the ETF legs from the shadow book"). ETFBOOK_332 pooled the seven ETF dip legs
    # of run #332/#338 into one shadow row. On 2026-09-09 all seven were put through
    # leg-level Auto-Validate for the first time (runs #354-#359, six jobs because two of
    # them differ only in a bool the search always explores) and SIX OF SIX FAILED -- every
    # one on walk-forward efficiency, 0.050 to 0.332 against a bar of 0.5, and not one crown
    # was the cell this leg carried. They are not noise cells (t 2.41-5.57, every p < 0.02,
    # causal and plateau clean on all six); they are real in-sample edges that do not survive
    # being re-fitted forward, which is precisely what a forward test is for and precisely
    # why there is no point spending one on them. See BOOK.md section 10d.
    #
    # Its provenance block stays in LEG_SOURCE, the way every other retirement here does, so
    # any report that names the key still resolves. The runner hook in api/runner.py is left
    # in place on purpose: api/etf_book_shadow.maybe_nightly_update now checks THIS list and
    # no-ops when the leg is absent, so registration is the single switch and re-adding the
    # entry above turns the whole path back on with nothing else to remember.

    # ── gated legs (api/paper_gate.py) ──────────────────────────────────────────
    # ORB_H needs no companion: the raw ORB leg above already runs the identical
    # strategy file and params with the gate off, so it IS the matched control.
    {"key": "ORB_H", "strategy": "ORB_3_6_C2.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": ORB_234, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": ORB_GATE, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["ORB_H"]},
    # NOISE_H runs DIFFERENT params from the raw NOISE leg, so it carries its own control:
    # emit_ungated_as publishes the same backtest's pre-gate trades as leg NOISE_225 at no
    # extra cost. One backtest, two rows, nothing confounded.
    {"key": "NOISE_H", "strategy": "NOISE_1_0.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": NOISE_225, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_GATE, "history_from": _GATE_HISTORY_FROM,
     "emit_ungated_as": "NOISE_225", "source": LEG_SOURCE["NOISE_H"]},
    # Owner's pick. Shares NOISE_225 as its control (already emitted by NOISE_H above), so both
    # NOISE gates are scored against the SAME raw baseline and therefore against each other.
    # Costs ~178s/day -- an rf walk over 5,633 trades is the most expensive leg on the board.
    {"key": "NOISE_H_RF", "strategy": "NOISE_1_0.py", "instrument": "NQ", "timeframe": "5m",
     "session": "rth", "params": NOISE_225, "cost_pts": _NQ_COST_PTS, "mult": _NQ_MULT,
     "gate": NOISE_GATE_RF, "history_from": _GATE_HISTORY_FROM,
     "source": LEG_SOURCE["NOISE_H_RF"]},
]

# ── Layer 1: the NT demo account whose fills we mirror into the daily report ────
from api import nt_account as _nt_account   # noqa: E402
PAPER_LIVE_ACCOUNT = _nt_account.paper_account()   # api/nt_account.py

# Are the NinjaScript strategies actually enabled on charts? While this is False the
# Layer 3 reconcile does not treat "the engine signalled and the demo did not trade" as
# a divergence, because that is exactly what is expected.
#
# TRUE since 2026-08-13. PAPER_TRADING.md said the strategies were not enabled; the fills
# say otherwise. DEMO7240108 has been trading NQ on exact 5-minute boundaries with zero
# commission and sequential order ids since 2026-08-11 - machine-generated, on the 5m
# chart, which is NOISE. Nobody updated the doc when the chart was enabled, which is
# precisely the kind of drift this reconcile exists to catch.
NT_STRATEGIES_ENABLED = True
_FILLS_CSV = r"C:\EdgeLog\fills.csv"
_INST_MULT = {"NQ": 20.0, "MNQ": 2.0, "ES": 50.0, "MES": 5.0}

# ── fresh 10s tick source ────────────────────────────────────────────────────────
_ADDON_10S = r"C:\EdgeLog\ohlc_addon\NQ_10s.csv"
_FALLBACK_10S = r"C:\EdgeLog\ohlc\NQ_10s.csv"

_WARMUP_DAYS = 150          # calendar days before "today" (ema_len=390 on 1m headroom)
_STALE_MINUTES = 30         # 10s file is "stale" if its last bar is this far before close
_CHECK_INTERVAL_S = 60.0    # internal throttle for maybe_run_eod


def _log(msg):
    print(f"[paper] {msg}")


# ── fresh-tail builder ───────────────────────────────────────────────────────────
def _ticks_path(instrument="NQ"):
    """Pick the FRESHEST 10s file, not merely the first one that exists.

    This preferred _ADDON_10S purely on existence, which is how a stale file won:
    the NinjaScript OHLC export stopped writing on 2026-08-13 (it only runs while its
    chart is open, and NinjaTrader was restarted repeatedly), so the addon file froze a
    day behind while the watch-folder copy at _FALLBACK_10S kept up to 2026-08-14. The
    runner went on reading the frozen file and every leg reported "10s data looks stale"
    -- with a fresher file sitting right next to it. Compare last-modified and take the
    newer; if only one exists that one wins by default.
    """
    # The two NQ paths are the pattern; another instrument (ES for the TTM leg, 2026-09-08)
    # swaps the symbol in the file name. NinjaTrader writes ES_10s.csv beside NQ_10s.csv.
    cands = [p.replace("NQ_10s", "%s_10s" % str(instrument or "NQ").upper())
             for p in (_ADDON_10S, _FALLBACK_10S)]
    have = [p for p in cands if os.path.exists(p)]
    if not have:
        return cands[0]            # canonical path for the "missing" warning
    if len(have) == 1:
        return have[0]
    # 2026-09-09: modification time is not freshness. Both ES files were rewritten in the same
    # minute by a restart, the tie went to the addon copy -- which holds 47 days of bars against
    # the watch-folder copy 66, because the addon only writes while its chart is open -- and the
    # TTM leg rebuilt half a tail (284 bars instead of 617) with a two-month hole in front of it.
    # Rank on what actually matters: the LAST BAR each file carries, then how much history it has.
    def _rank(path):
        try:
            with open(path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 4096))
                tail = fh.read().decode("utf-8", "replace").strip().splitlines()
            last = int(float(tail[-1].split(",")[0])) if tail else 0
        except (OSError, ValueError, IndexError):
            return (0, 0)
        return (last, size)
    return max(have, key=_rank)


def _load_fresh_ticks(instrument="NQ"):
    """Read the live 10s OHLC+delta CSV. Returns (DataFrame|None, path)."""
    path = _ticks_path(instrument)
    if not os.path.exists(path):
        return None, path
    try:
        df = pd.read_csv(path, usecols=["time", "open", "high", "low", "close", "volume"])
    except Exception as e:
        _log(f"failed reading {path}: {type(e).__name__}: {e}")
        return None, path
    if df.empty:
        return None, path
    df["time"] = df["time"].astype("int64")
    return df, path


def _resample(df, tf_minutes, stamp="end"):
    """10s rows -> OHLCV bars of tf_minutes, bar time = bar-START unix (the masters'
    convention). Bars with no rows are simply absent (groupby only emits buckets that
    have data).

    `stamp` says what a 10s row's `time` means. NinjaTrader's OHLC export stamps every
    row at the bar's END (default "end"; the row stamped 09:30:00 covers 09:29:50-09:30:00),
    so the row is bucketed by `time - 1`: a row stamped exactly on an N-minute boundary
    belongs to the bar that just closed, not the one opening. Read as bar START the old
    way, every rebuilt N-minute bar took the previous 10 s as its open and lost its last
    10 s to the next bar -- against the Databento 5m masters (July-Sept 2026) that mis-set
    the open or close on 3,307 of 3,659 NQ bars and 1,883 of 3,653 ES bars; read as bar
    end, 136 and 19 remain (roll days). Measured by tools/diag_10s_stamp.py. The shift
    lives HERE, not in the callers, so the paper tail, the candle window (api/bars.py) and
    the LIVE gate bouncer (api/gate_live.py) all rebuild the same bars; pass
    stamp="start" only for a source whose rows are stamped at the bar open.
    """
    if stamp not in ("end", "start"):
        raise ValueError(f"stamp must be 'end' or 'start', got {stamp!r}")
    sec = int(tf_minutes) * 60
    t = df["time"] - 1 if stamp == "end" else df["time"]
    key = (t // sec) * sec
    g = df.groupby(key.values, sort=True)
    out = pd.DataFrame({
        "time": g["open"].first().index.values,
        "open": g["open"].first().values,
        "high": g["high"].max().values,
        "low": g["low"].min().values,
        "close": g["close"].last().values,
        "volume": g["volume"].sum().values,
    })
    return out


def _filter_rth(bars, session="rth"):
    """Trim the fresh tail to a leg's own session.

    RTH keeps 09:30-16:00 New York; ETH keeps everything. That distinction is the whole
    point of an ETH leg: it exists to trade the overnight tape, so applying the day window
    to it would silently delete the very bars it was validated on and leave a leg claiming
    to be 24-hour while only ever seeing the day session.

    Signature keeps the default so the other callers (api/bars.py, api/gate_live.py) are
    unaffected -- they are RTH by construction.

    Returns (filtered bars DataFrame, tz-aware US/Eastern Timestamp Series aligned to it)."""
    et = pd.to_datetime(bars["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    if str(session).lower() != "rth":
        return bars.reset_index(drop=True), et.reset_index(drop=True)
    tod = et.dt.hour * 60 + et.dt.minute
    mask = (tod >= 9 * 60 + 30) & (tod < 16 * 60)
    return bars[mask].reset_index(drop=True), et[mask].reset_index(drop=True)


def _append_fresh(arrays, bars):
    """Append fresh bars (DataFrame: time/open/high/low/close/volume) to a loaded
    master `arrays` dict, IN MEMORY ONLY. Returns (new arrays dict, n bars appended)."""
    if bars is None or bars.empty:
        return arrays, 0
    new_index = pd.DatetimeIndex(
        pd.to_datetime(bars["time"], unit="s", utc=True).dt.tz_convert("US/Eastern"))
    combined_index = arrays["index"].append(new_index)
    o = np.concatenate([np.asarray(arrays["open"], float), bars["open"].values.astype(float)])
    h = np.concatenate([np.asarray(arrays["high"], float), bars["high"].values.astype(float)])
    l = np.concatenate([np.asarray(arrays["low"], float), bars["low"].values.astype(float)])
    c = np.concatenate([np.asarray(arrays["close"], float), bars["close"].values.astype(float)])
    v_old = arrays.get("volume")
    if v_old is not None:
        v = np.concatenate([np.asarray(v_old, float), bars["volume"].values.astype(float)])
    else:
        v = None
    day_id = pd.factorize(pd.Series(combined_index).dt.date)[0].astype("int64")
    out = dict(arrays)
    out.update(open=o, high=h, low=l, close=c, volume=v, day_id=day_id, index=combined_index)
    return out, len(bars)


# ── contract-continuity guard on the NT capture tail (ROLL_AUDIT 4.5.5, 6.6) ────────────
# 2026-09-15: the NT chart capture was still on the Sep contract while the master had
# already spliced to Dec (it picks whichever of the two 10s files has the LATER last bar --
# see _ticks_path above -- and that file happened to be the Sep one). The tail got appended
# after the master's last bar anyway, a fake ~293-point NQ drop (ROLL_AUDIT 4.5.5). The NT
# add-on does not label its rows with a contract name yet (ROLL_AUDIT 6.4 proposes adding
# one to tools/EdgeLogOHLCAddon.cs); until it does, this is a PRICE-CONTINUITY test, not a
# label check -- if a future capture file DOES carry a contract column, add that check ahead
# of this one and only fall through to price continuity when it's absent.
_CONTRACT_GAP_OVERLAP_PTS = {"NQ": 5.0, "ES": 1.5}       # normal cross-feed noise (ROLL_AUDIT
                                                          # 2.6/6.8 test 2: today's NQ/ES gap
                                                          # between feeds runs well under this)
_CONTRACT_GAP_NOOVERLAP_PTS = {"NQ": 50.0, "ES": 15.0}   # looser: one bar's own intrabar range
                                                          # adds noise a median-over-many-bars
                                                          # wouldn't have. Still far below a
                                                          # roll offset (about 293 NQ / 68 ES
                                                          # points, ROLL_AUDIT 6.3) and above a
                                                          # normal 1-5m bar move.
# Review finding (minor, 2026-09-26): the no-overlap gap is often measured ACROSS a session
# break (yesterday's RTH close vs. today's RTH open), where a real overnight NQ/ES move
# routinely clears the same-session threshold above and would wrongly refuse a legitimate
# tail. Use a looser threshold there -- still comfortably below a real roll offset (about
# 293 NQ / 68 ES points, ROLL_AUDIT 6.3) -- and log which one applied.
_CONTRACT_GAP_NOOVERLAP_SESSION_PTS = {"NQ": 150.0, "ES": 40.0}

# Review finding (major, 2026-09-26): a median taken over EVERY shared bar is dominated by
# weeks of agreeing history and misses a short recent mismatch -- the 09-15 shape was 20-odd
# RTH days agreeing and only the LAST day on a different contract, and the guard as written
# read that as "1635 overlapping bar(s), median gap 0.00 pts, ok" and would have appended the
# fake ~293-pt drop it exists to stop. The reverse also failed: a capture back-loaded onto the
# new contract while the master is still on the old one for its OLDER bars drags the median to
# ~295 and refuses a correct tail for weeks. What decides whether the tail CONTINUES the
# master is only the most recent shared bars, so restrict the comparison to the shared bars
# inside the master's own FINAL session, falling back to the last _CONTRACT_CHECK_RECENT_BARS
# shared timestamps when that session has no overlap at all (e.g. a capture that skips the
# master's last session entirely).
_CONTRACT_CHECK_RECENT_BARS = 24


def _capture_tail_contract_check(arrays, bars, bars_et, instrument="NQ"):
    """Is `bars` (the resampled NT capture, RTH-filtered, BEFORE the 'only after the
    master's last bar' cut) on the same contract as `arrays` (the loaded master)?

    Returns (ok, reason). ok=False means "refuse this tail, looks like a different
    contract" -- the caller does not append it, it does not raise, and it logs `reason`.

    * If `bars` and the master's own index share any timestamps (both feeds already cover
      that time -- true whenever the master was refreshed today, or on a slow capture-vs-
      master race), compare closes on the MOST RECENT shared bars only (the master's own
      final session, or the last _CONTRACT_CHECK_RECENT_BARS shared timestamps if that
      session has no overlap): refuse if the median absolute difference exceeds
      _CONTRACT_GAP_OVERLAP_PTS[instrument]. A long run of agreeing history further back
      must not paper over a recent mismatch, and a long run of OLD mismatched history must
      not block a tail that agrees now.
    * If there is no overlap, compare the first capture bar strictly after the master's
      last bar (its OPEN, the natural "gap from the prior close") against the master's own
      last close: refuse if that gap exceeds _CONTRACT_GAP_NOOVERLAP_PTS[instrument] when
      the two bars are in the same session, or the looser
      _CONTRACT_GAP_NOOVERLAP_SESSION_PTS[instrument] when they cross a session break (an
      overnight gap is expected to be larger than an intra-session one).
    * Nothing to compare (empty master or empty capture) -> ok, nothing to refuse.
    """
    inst = str(instrument or "NQ").upper()
    ov_th = _CONTRACT_GAP_OVERLAP_PTS.get(inst, _CONTRACT_GAP_OVERLAP_PTS["NQ"])
    no_ov_th = _CONTRACT_GAP_NOOVERLAP_PTS.get(inst, _CONTRACT_GAP_NOOVERLAP_PTS["NQ"])
    no_ov_session_th = _CONTRACT_GAP_NOOVERLAP_SESSION_PTS.get(
        inst, _CONTRACT_GAP_NOOVERLAP_SESSION_PTS["NQ"])
    master_idx_in = None if arrays is None else arrays.get("index")
    if bars is None or not len(bars) or master_idx_in is None or not len(master_idx_in):
        return True, "nothing to compare (empty master or empty capture)"

    master_idx = pd.DatetimeIndex(arrays["index"])
    master_close = pd.Series(np.asarray(arrays["close"], float), index=master_idx)
    master_close = master_close[~master_close.index.duplicated(keep="last")]
    last_master_time = master_close.index.max()
    last_master_close = float(master_close.iloc[-1])

    cap = bars.copy()
    cap.index = pd.DatetimeIndex(bars_et)

    shared = cap.index.intersection(master_close.index).sort_values()
    if len(shared):
        last_session_date = last_master_time.date()
        recent = shared[shared.date == last_session_date]
        window_desc = "master's final session"
        if not len(recent):
            recent = shared[-_CONTRACT_CHECK_RECENT_BARS:]
            window_desc = f"last {len(recent)} shared bar(s)"
        diff = (cap.loc[recent, "close"].astype(float) - master_close.loc[recent]).abs()
        med = float(diff.median())
        if med > ov_th:
            return False, (
                f"{inst} capture/master close mismatch on {len(recent)} of {len(shared)} "
                f"overlapping bar(s) ({window_desc}), median {med:.2f} pts "
                f"(> {ov_th} pt threshold) -- looks like a different contract than the "
                f"master, refusing the tail")
        return True, (f"{len(recent)} of {len(shared)} overlapping bar(s) ({window_desc}), "
                       f"median gap {med:.2f} pts, ok")

    first_after = cap[cap.index > last_master_time]
    if not len(first_after):
        return True, "no bars after the master's last bar"
    first_open = float(first_after["open"].iloc[0])
    gap = abs(first_open - last_master_close)
    same_session = first_after.index[0].date() == last_master_time.date()
    th = no_ov_th if same_session else no_ov_session_th
    session_desc = "same session" if same_session else "across a session break"
    if gap > th:
        return False, (
            f"{inst} capture has no time overlap with the master; its first bar "
            f"({first_after.index[0]}) opens {gap:.2f} pts from the master's last close "
            f"(> {th} pt threshold, {session_desc}) -- looks like a different contract, "
            f"refusing the tail")
    return True, f"no overlap ({session_desc}); first-bar gap {gap:.2f} pts, ok"


# ── STOP LADDER (2026-10-31, stop-loss overlay row 6) ─────────────────────────────
# A strategy file that names `return_levels` in its run_backtest signature (ENGUQ_1M_ETH_R2_1_0.py,
# NOISE_1_0.py and its NBHD / CT304 / CT304H wrappers; ORB_3_6.py since 09-29) reports, per trade,
# the stop it actually held: the initial stop and -- for ENGU-Q -- every bar the stop moved
# (breakeven, trail). run_shadow asks for it on a PER-CALL copy of the params (the leg's own
# params dict is never touched, the file's defaults never change), and _extract_trades hangs it on
# the trade as stop_px / target_px / stops = [{t, px, reason}] so the NT8 paper chart can draw
# where the stop was. LOGGING ONLY: no trade, size or money changes (the files hold the result
# byte-identical with the flag on -- tests/test_noise_resting_levels.py, test_enguq_stop_ladder.py);
# a trade whose file logs no stop simply carries none of the three keys ("stop not logged").
_LEVELS_ACCEPTS = {}


def _leg_accepts_return_levels(strategy):
    """True iff the strategy file's run_backtest explicitly names `return_levels` (a bare
    **kwargs does not count -- the api/cloud_signal.py reflection rule). Never raises."""
    if strategy in _LEVELS_ACCEPTS:
        return _LEVELS_ACCEPTS[strategy]
    ok = False
    try:
        import inspect
        from augur_engine.strategies import load_strategy
        mod = load_strategy(strategy)
        ok = "return_levels" in inspect.signature(mod.run_backtest).parameters
    except Exception:
        ok = False
    _LEVELS_ACCEPTS[strategy] = ok
    return ok


def _levels_by_entry(res, raw):
    """res["levels"] (one row per res["trades"] entry, same order) -> {entry bar: row}; {} when
    the engine returned none or the rows do not line up (never guess which stop is whose)."""
    lv = (res or {}).get("levels")
    if not isinstance(lv, (list, tuple)) or len(lv) != len(raw):
        return {}
    out = {}
    for t, row in zip(raw, lv):
        if isinstance(row, dict) and row.get("stop") is not None:
            out[int(t[0])] = row
    return out


def _stop_fields(lv, idx, n):
    """One levels row -> the three trade-record keys. Bar numbers become the bar's own ET
    time (ISO); a step past the arrays (never expected) is dropped rather than guessed."""
    def _t(bar):
        try:
            bar = int(bar)
            return pd.Timestamp(idx[bar]).isoformat() if 0 <= bar < n else None
        except (TypeError, ValueError, IndexError):
            return None
    steps = lv.get("steps")
    if not isinstance(steps, list) or not steps:
        steps = [{"bar": lv.get("entry_bar"), "px": lv.get("stop"), "reason": "initial"}]
    stops = []
    for s in steps:
        t = _t(s.get("bar"))
        if t is None or s.get("px") is None:
            continue
        stops.append({"t": t, "px": float(s["px"]), "reason": str(s.get("reason") or "")})
    out = {"stop_px": float(lv["stop"]), "target_px": lv.get("target"), "stops": stops}
    if lv.get("steps_dropped"):
        out["stops_dropped"] = int(lv["steps_dropped"])
    return out


# EXIT REASON (2026-11-26, NT-check chips). The paper ledger reads `exit_reason` off each
# paper_trades row (index.html tagFor: /^EOD/, /signal/, BREAKER, KILL) and no row ever carried
# one. The strategy tuples hold no reason, so it is DERIVED from what the row already holds:
# the exit price on the last logged stop = a stop, on the target = the target, an exit at or
# after 15:55 ET on the entry day = the end-of-day flat, anything else = the strategy's own exit.
# A held position (`open`) has none. `exit_reason_src` says it was derived, not logged.
_TICK = 0.25
_EOD_FLAT = (15, 55)


def _exit_reason(entry_dt, exit_dt, exit_px, stop_fields=None, is_open=False):
    if is_open or exit_dt is None:
        return None
    sf = stop_fields or {}
    try:
        xp = float(exit_px) if exit_px is not None else None
    except (TypeError, ValueError):
        xp = None
    stops = sf.get("stops") or []
    if xp is not None and stops and stops[-1].get("px") is not None             and abs(float(stops[-1]["px"]) - xp) <= _TICK + 1e-9:
        why = str(stops[-1].get("reason") or "").strip()
        return "stop" + (f" ({why})" if why and why != "initial" else "")
    tgt = sf.get("target_px")
    if xp is not None and tgt is not None and abs(float(tgt) - xp) <= _TICK + 1e-9:
        return "target"
    try:
        same_day = pd.Timestamp(exit_dt).date() == pd.Timestamp(entry_dt).date()
        hm = (pd.Timestamp(exit_dt).hour, pd.Timestamp(exit_dt).minute)
    except Exception:
        return "signal exit"
    if same_day and hm >= _EOD_FLAT:
        return "EOD flat"
    return "signal exit"


def _contract_prices(leg, arrays, trades):
    """A leg marked `contract_px`: its file shifts the bars itself to take the contract switches out (roll_offsets) and
    hands back entry, exit and stops on that shifted series, so an August trade read 131.5 ES points too high on the
    board (S10, 2026-12-27). Put them back on the prices of the contract held: the shift of the trade's ENTRY bar comes
    off every price of the trade, so its points, money and stop distance stay what they are."""
    if not leg.get("contract_px") or not trades:
        return trades
    from augur_engine.strategies import load_strategy
    idx = pd.DatetimeIndex(arrays["index"])
    add = load_strategy(leg["strategy"]).roll_offsets(idx)
    at = {t: float(a) for t, a in zip(idx, add)}
    out = []
    for t in trades:
        a = at[t["entry_dt"]]
        t = dict(t)
        for k in ("entry_px", "exit_px", "stop_px", "target_px"):
            if t.get(k) is not None:
                t[k] = float(t[k]) - a
        if t.get("stops"):
            t["stops"] = [dict(s, px=float(s["px"]) - a) for s in t["stops"]]
        out.append(t)
    return out


# ── trade conversion (mirrors augur_engine/reconcile.py edgelog_blotter) ─────────
def _extract_trades(leg, arrays, sized, key=None, levels=None):
    """(trade tuple, size multiplier) pairs -> plain dicts.

    `levels` (optional): {entry bar: engine levels row} from _levels_by_entry; a trade with a
    row gains stop_px / target_px / stops (STOP LADDER above), one without gains nothing.

    `sized` is a list of ((entry_bar, exit_bar, pnl_pts, side, entry_px), size). Size is
    1.0 for every raw leg and for a gate running in "cut" mode; only a HYBRID gate ever
    hands back anything else. It scales the money, never the prices: `pnl_usd` is the
    sized result (what the leg actually earns) while `pnl_pts` stays the one-lot move, so
    a sized row can still be reconciled against a chart tick for tick.
    """
    mult = float(leg.get("mult") or 20.0)
    idx = arrays["index"]
    O = arrays["open"]
    out = []
    for t, size in sized:
        eb, xb, pnl_pts = int(t[0]), int(t[1]), float(t[2])
        side = int(t[3]) if len(t) >= 4 else 0
        entry_px = float(t[4]) if len(t) >= 5 else float(O[eb])
        exit_px = (entry_px + side * pnl_pts) if side else None
        raw_pts = None
        # A TTM leg returns its real exit price at index 5. Rebuilding it from pnl_pts is wrong
        # there, because pnl_pts is the SIZED move net of cost (1.5 or 2.25 contracts on a tilted
        # trade) - found 2026-09-27; the money was always right, the displayed exit price was not.
        if leg.get("px_tuple6") and len(t) >= 6 and side:
            exit_px = float(t[5])
            raw_pts = side * (exit_px - entry_px)
        entry_dt = pd.Timestamp(idx[eb])
        exit_dt = pd.Timestamp(idx[xb])
        lv = (levels or {}).get(eb)
        _sf = _stop_fields(lv, idx, len(idx)) if lv else {}
        _open = _xd.is_open(leg, idx, xb)
        out.append({
            "leg": key or leg["key"], "strategy": leg["strategy"], "side": side,
            "entry_dt": entry_dt, "exit_dt": exit_dt,
            "entry_px": entry_px, "exit_px": exit_px,
            "size": float(size),
            "pnl_pts": pnl_pts, "pnl_usd": pnl_pts * mult * float(size),
            "raw_pts": raw_pts,
            # Still held when the data ends? The strategy files close such a position at the LAST bar,
            # so this is a mark, not a result, and it counts on no day (api/paper_exitday.py).
            "open": _open,
            # STOP LADDER (see above): stop_px / target_px / stops, only when the engine logged one
            **_sf,
            # EXIT REASON (see _exit_reason): derived, None while held
            "exit_reason": _exit_reason(entry_dt, exit_dt, exit_px, _sf, _open),
        })
    return out


# ── per-leg shadow run ────────────────────────────────────────────────────────────
def cut_arrays(arrays, end):
    """The price arrays up to and including `end` (a tz-aware time); every per-bar entry is cut alike. The bars are in
    time order. The fingerprint names the cut window, so no saved result of the uncut one is taken for it."""
    n = int((arrays["index"] <= end).sum())
    size = len(arrays["index"])
    if n == size:
        return arrays
    out = {k: (v[:n] if k != "meta" and hasattr(v, "__len__") and not isinstance(v, (str, dict)) and len(v) == size else v)
           for k, v in arrays.items()}
    if out.get("fingerprint"):
        out["fingerprint"] = f"{out['fingerprint']}|to {n}"
    return out


def run_shadow(leg, today, *, as_of=False):
    """Re-run one crowned leg on master + fresh-tail data. Never raises.

    today: a date (or anything pandas.Timestamp can parse) — the trading day this
    shadow run is being produced for; only used to size the warm-up window and the
    staleness check (today's close, 13:00 ET on short days).

    as_of: a missed day made up later (board 417). The data stops at 17:00 New York of `today`, the end of that
    day's session, so the day reads as it did that evening and not with what came after it.

    Returns {trades, ungated_trades, gate, bars_appended, data_fresh_thru, warnings}.
    `trades` only includes trades whose entry date is >= PAPER_START. `ungated_trades` is
    populated only for a gated leg that declares `emit_ungated_as` (its matched control),
    and `gate` is the gate summary or None.
    """
    # A leg may declare its OWN data path. The ETF dip book (api/etf_book_shadow.py) is the
    # first: it runs on daily ETF bars pulled from Yahoo, not on the NQ master + 10s tail
    # everything below assumes. It returns this function's exact contract, so every write
    # after this point -- _emit, _prune, the report block, the PAPER tab -- is unchanged.
    if leg.get("runner") == "etf_book":
        try:
            from . import etf_book_shadow
            return etf_book_shadow.run_shadow_leg(leg, today)
        except Exception as e:
            msg = f"exception routing {leg.get('key')} to etf_book_shadow: {type(e).__name__}: {e}"
            _log(msg)
            return {"trades": [], "ungated_trades": [], "gate": None, "bars_appended": 0,
                    "data_fresh_thru": None, "warnings": [msg], "ran_ok": False}

    warnings = []
    trades_out = []
    ungated_out = []
    gate_info = None
    bars_appended = 0
    data_fresh_thru = None
    ran_ok = False
    try:
        today_d = pd.Timestamp(today).date()

        # master_source names a roll-corrected master explicitly (find_master never returns one
        # unless asked); legs without it keep the default no-adjust master.
        master = find_master(leg["instrument"], leg["timeframe"], leg.get("session", "rth"),
                             source=leg.get("master_source"))
        if master is None:
            warnings.append(
                f"no master for {leg['instrument']} {leg['timeframe']} {leg.get('session')}")
            return {"trades": [], "ungated_trades": [], "gate": None, "bars_appended": 0,
                   "data_fresh_thru": None, "warnings": warnings, "ran_ok": False}

        # A gated leg loads its FULL history (history_from) instead of the 150-day warm-up:
        # the gate model must be the one the validate crowned, and a model trained on 150
        # days is a different model. Raw legs are unaffected.
        # The start never moves past PAPER_START - _WARMUP_DAYS (12-24): with a rolling start the replay stops reaching the
        # first August trades and _prune deletes them (two of ENGUQ_335_VC on 28 December 2026; ENGUQ_335, _S1, _S2,
        # ENGUQ_309 and TTM_299_SSL from 4 January 2027; the other TTM_299 legs from 18 January).
        date_from = (leg.get("history_from")
                     or (min(pd.Timestamp(today_d), pd.Timestamp(PAPER_START))
                         - pd.Timedelta(days=_WARMUP_DAYS)).strftime("%Y-%m-%d"))
        arrays = load_master_arrays(master, date_from=date_from, date_to=None)
        day_end = pd.Timestamp(f"{today_d} 17:00", tz="US/Eastern")
        if as_of:
            arrays = cut_arrays(arrays, day_end)

        ticks_df, ticks_path = _load_fresh_ticks(leg.get("instrument") or "NQ")
        if as_of and ticks_df is not None:
            ticks_df = ticks_df[ticks_df["time"] <= int(day_end.timestamp())].reset_index(drop=True)
            ticks_df = ticks_df if len(ticks_df) else None
        if ticks_df is None:
            warnings.append(f"10s data file missing/empty: {ticks_path}")
        else:
            last_tick_unix = int(ticks_df["time"].iloc[-1])
            data_fresh_thru = last_tick_unix
            from .capture_health import rth_close
            close_et = pd.Timestamp(f"{today_d} {rth_close(today_d)}", tz="US/Eastern")
            last_tick_et = pd.Timestamp(last_tick_unix, unit="s", tz="UTC").tz_convert("US/Eastern")
            if last_tick_et < close_et - pd.Timedelta(minutes=_STALE_MINUTES):
                warnings.append(
                    f"10s data looks stale: last bar {last_tick_et} "
                    f"(more than {_STALE_MINUTES}m before {close_et} close)")

            # "1m" / "5m" / "30m" -> minutes (the TTM leg is the first 30-minute leg)
            _digits = "".join(ch for ch in str(leg["timeframe"]) if ch.isdigit())
            tf_min = int(_digits) if _digits else 1
            # NinjaTrader stamps every 10s row at the bar's END; _resample reads it that way by
            # default (stamp="end") since v73.622 -- the shift used to sit here alone, which left
            # the live gate and the candle window rebuilding shifted bars. Do NOT pre-shift.
            bars = _resample(ticks_df, tf_min)
            bars, bars_et = _filter_rth(bars, leg.get("session", "rth"))
            last_master_time = arrays["index"][-1] if len(arrays["index"]) else None
            if last_master_time is not None and len(bars):
                # Refuse a capture tail on a different contract from the master BEFORE
                # cutting it down to "only bars after the master's last one" -- the check
                # itself needs whatever overlap exists (ROLL_AUDIT 4.5.5, 6.6).
                ok, reason = _capture_tail_contract_check(
                    arrays, bars, bars_et, leg.get("instrument") or "NQ")
                if not ok:
                    warnings.append(f"capture tail refused: {reason}")
                    _log(f"run_shadow({leg.get('key')}): capture tail refused: {reason}")
                    bars = bars.iloc[0:0]
                else:
                    keep = (bars_et > last_master_time).values
                    bars = bars[keep].reset_index(drop=True)
            if len(bars):
                arrays, bars_appended = _append_fresh(arrays, bars)

        if bars_appended == 0:
            warnings.append("zero fresh bars appended")

        # STOP LADDER: ask a file that names return_levels for its stops, on a per-call copy
        params = leg["params"]
        if _leg_accepts_return_levels(leg["strategy"]):
            params = dict(params, return_levels=True)
        # LIVE SAFETY (2026-11-18, api/live_safety.py): run_shadow appends a fresh capture
        # tail to the master, so this reads a GROWING window exactly like the live leg and
        # carries the same phantom-entry exposure. Every ENGU-Q-family arm here is forced
        # safe TOGETHER, which is what keeps the S1/S2 windows byte-comparable with their
        # ENGUQ_335 control. Recorded as AMENDMENT 1 (2026-11-18) in
        # ENGUQ_R62_FORWARD_PREREG.md -- the arms must share the flag, and they now share
        # True instead of sharing False; see that amendment for what it does to the counts.
        params = _ls.force_phantom_safe(leg["strategy"], params, caller="paper.run_shadow",
                                        leg_key=leg.get("key"), log=_log)
        res = run_backtest(leg["strategy"], arrays=arrays, params=params,
                           cost_pts=leg.get("cost_pts", 0.0), return_trades=True)
        raw = list((res or {}).get("trades") or [])
        levels = _levels_by_entry(res, raw)
        paper_start = pd.Timestamp(PAPER_START).date()

        if leg.get("gate"):
            from . import paper_gate
            t_gate = time.time()
            sized, gate_info = paper_gate.apply_gate(arrays, raw, leg["gate"])
            gate_info["seconds"] = round(time.time() - t_gate, 1)
            if leg.get("size_contract") and (res or {}).get("trade_sizes") is not None:
                # GATE ON A SELF-SIZING FILE (2026-11-22, NOISE_555_K12 / NOISE_545_K12): the gate
                # sized the FOLDED trades (its ledger learns the file's sized points, as the run's
                # gate_validate.keel row did). Unfold like the branch below: pnl_pts = one-contract
                # move, size = file size x gate size. pnl_usd is unchanged to the cent.
                sized = unfold_gate_sizes(raw, res["trade_sizes"], sized)
            for w in (gate_info.get("warnings") or []):
                warnings.append(f"gate: {w}")
            # The matched RAW control, free: same backtest, same bars, gate off. Only
            # emitted when the leg asks for it (ORB_H's control is the standalone ORB leg).
            if leg.get("emit_ungated_as"):
                ung = _extract_trades(leg, arrays, [(t, 1.0) for t in raw],
                                      key=leg["emit_ungated_as"], levels=levels)
                ungated_out = [t for t in ung if t["entry_dt"].date() >= paper_start]
        elif leg.get("size_contract") and (res or {}).get("trade_sizes") is not None:
            # A file that sizes its own trades (NOISE_1_8_CT304H.py) folds the size into the points
            # (s*raw - (s-1)*cost, then the engine takes the cost once more = s*(raw-cost)) and
            # declares the sizes. Undo the fold so pnl_pts is the one-contract move and size is the
            # real size - pnl_usd = pnl_pts * mult * size is unchanged to the cent.
            sizes = [float(x) for x in res["trade_sizes"]]
            if len(sizes) != len(raw) or not all(x > 0 for x in sizes):
                raise ValueError(f"trade_sizes has {len(sizes)} entries for {len(raw)} trades")
            sized = [((t[0], t[1], float(t[2]) / x) + tuple(t[3:]), x) for t, x in zip(raw, sizes)]
        else:
            sized = [(t, 1.0) for t in raw]

        trades = _contract_prices(leg, arrays, _extract_trades(leg, arrays, sized, levels=levels))
        trades_out = [t for t in trades if t["entry_dt"].date() >= paper_start]
        ran_ok = True          # the backtest completed; its trade list is authoritative
    except Exception as e:
        msg = f"exception in run_shadow({leg.get('key')}): {type(e).__name__}: {e}"
        warnings.append(msg)
        _log(msg)

    return {"trades": trades_out, "ungated_trades": ungated_out, "gate": gate_info,
           "bars_appended": bars_appended, "data_fresh_thru": data_fresh_thru,
           "warnings": warnings, "ran_ok": ran_ok}


def unfold_gate_sizes(raw, trade_sizes, sized):
    """(trade, gate_w) pairs on folded trades -> (one-contract trade, file_size x gate_w). Matched on
    the trade's (entry, exit) bars because apply_gate re-sorts by entry. Raises on a mismatch."""
    sizes = [float(x) for x in trade_sizes]
    if len(sizes) != len(raw) or not all(x > 0 for x in sizes):
        raise ValueError(f"trade_sizes has {len(sizes)} entries for {len(raw)} trades")
    by_bars = {(int(t[0]), int(t[1])): x for t, x in zip(raw, sizes)}
    out = []
    for t, w in sized:
        x = by_bars[(int(t[0]), int(t[1]))]
        out.append(((t[0], t[1], float(t[2]) / x) + tuple(t[3:]), float(w) * x))
    return out


# ── Layer 1: today's demo-account fills, mirrored into the daily report ──────────
def collect_live_fills(target_date):
    """Read C:\\EdgeLog\\fills.csv and return the PAPER demo account's fills for
    target_date, plus a best-effort day-net. Attribution to individual strategies
    is deliberately NOT attempted here (fills carry no strategy name — that's the
    reconcile layer's job, by time+price). Never raises."""
    out = {"account": PAPER_LIVE_ACCOUNT, "n_fills": 0, "fills": [],
           "day_net_usd": None, "flat_eod": True, "warnings": []}
    try:
        if not os.path.exists(_FILLS_CSV):
            out["warnings"].append("fills.csv missing")
            return out
        date_s = target_date.isoformat()
        pos = {}      # instrument root -> signed qty
        cash = {}     # instrument root -> signed cash flow in points*qty*mult
        with open(_FILLS_CSV, encoding="utf-8-sig") as f:
            header = f.readline()
            for line in f:
                parts = line.strip().split(",")
                if len(parts) < 9 or parts[2] != PAPER_LIVE_ACCOUNT:
                    continue
                if not parts[1].startswith(date_s):
                    continue
                inst = parts[3]
                root = inst.split(" ")[0].upper()
                action = parts[4].upper()
                try:
                    qty = float(parts[5]); px = float(parts[6])
                except ValueError:
                    continue
                side = 1 if action.startswith("BUY") else -1
                mult = _INST_MULT.get(root, 1.0)
                pos[root] = pos.get(root, 0.0) + side * qty
                cash[root] = cash.get(root, 0.0) - side * qty * px * mult
                out["fills"].append({"time": parts[1], "instrument": inst,
                                     "action": action, "qty": qty, "price": px})
        out["n_fills"] = len(out["fills"])
        open_roots = [r for r, q in pos.items() if abs(q) > 1e-9]
        out["flat_eod"] = not open_roots
        if out["n_fills"]:
            if open_roots:
                out["warnings"].append(
                    "position still open in " + ",".join(open_roots)
                    + " - day net excludes it")
                out["day_net_usd"] = sum(v for r, v in cash.items() if r not in open_roots)
            else:
                out["day_net_usd"] = sum(cash.values())
    except Exception as e:
        out["warnings"].append(f"live-fills read failed: {type(e).__name__}: {e}")
    return out


# ── once-a-day EOD driver ─────────────────────────────────────────────────────────
_last_check_ts = 0.0


def _last_completed_trading_day(et_now, force=False):
    """The most recent trading day whose EOD (16:10 ET) has passed. With force=True,
    returns today's date regardless of time-of-day (manual/smoke-test trigger)."""
    d = et_now.date()
    if force:
        return d
    if et_now.weekday() < 5 and (et_now.hour, et_now.minute) >= (16, 10):
        candidate = d
    else:
        candidate = d - timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate -= timedelta(days=1)
    return candidate


def _et_now():
    try:
        from zoneinfo import ZoneInfo
        return pd.Timestamp.now(tz=ZoneInfo("America/New_York"))
    except Exception:
        return pd.Timestamp.now(tz="US/Eastern")


def maybe_run_eod(q, *, force=False, dry_run=False):
    """Cheap, throttled, exception-proof hook for the runner's watch loop. Actually
    runs the shadow legs at most once per trading day, after 16:10 ET, skipping
    weekends — plus a startup catch-up if the last run is older than the most recent
    completed trading day. No-ops in well under 1ms outside its 60s check window."""
    global _last_check_ts
    now_wall = time.time()
    if not force and (now_wall - _last_check_ts) < _CHECK_INTERVAL_S:
        return None
    _last_check_ts = now_wall
    try:
        return _run_eod_check(q, force=force, dry_run=dry_run)
    except Exception as e:
        _log(f"maybe_run_eod error: {type(e).__name__}: {e}")
        return None


EOD_GAP_DAYS = 10
_gap_checked = {}   # uid -> target day already gap-checked in this process (caps reads at ~8/day)


def _missing_report_days(db, uid, target_date, days=EOD_GAP_DAYS):
    """Weekdays in the `days` before target_date (oldest first) that have no paper_reports doc.
    Never earlier than PAPER_START. A market holiday gets a (flat) report once, then never again."""
    out = []
    col = db.collection("users").document(uid).collection("paper_reports")
    for k in range(days, 0, -1):
        d = target_date - timedelta(days=k)
        if d.weekday() >= 5 or d.isoformat() < str(PAPER_START)[:10]:
            continue
        try:
            snap, _pc = _pc_doc(db, uid, "paper_reports", d.isoformat(), col, kind="held")
            if not _pc:
                _note_reads_other(1)
            if not getattr(snap, "exists", False):
                out.append(d)
        except Exception:
            continue
    return out


_HOLD_FROM_AZ = (4, 0)     # Arizona: a pass takes 1 to 2 hours, so one begun later would run into 06:00
_hold_said = set()         # target days whose wait was logged in this process


def missed_pass_waits(et_now, target_date):
    """True while a MISSED pass (an earlier day's) must wait for today's 16:10 ET pass: weekdays from 04:00
    Arizona on (WORK_RULES rule 15, owner 2026-12-28; board 417). 8 of the last 24 passes ran in the working day
    and held the main loop for over an hour. At 16:10 ET the target becomes today, and the gap fill runs the
    missed day first. Nothing about a pass changes but its hour."""
    if et_now.weekday() >= 5 or target_date >= et_now.date():
        return False
    az = et_now.tz_convert("America/Phoenix")
    return (az.hour, az.minute) >= _HOLD_FROM_AZ


def _run_eod_check(q, *, force=False, dry_run=False):
    et_now = _et_now()
    # No weekday/time-of-day early return here: _last_completed_trading_day already
    # excludes today until 16:10 ET has passed, and the per-uid last_run_date guard
    # below makes the call a no-op when that day was run. This is what lets a Monday-
    # morning restart still catch up a Friday the PC was off for at Friday's close.
    target_date = _last_completed_trading_day(et_now, force=force)
    target_date_s = target_date.isoformat()
    if not force and not dry_run and missed_pass_waits(et_now, target_date):
        if target_date_s not in _hold_said:
            _hold_said.add(target_date_s)
            for uid in list(getattr(q, "allow", None) or []):
                if str((_get_state(q.db, uid) or {}).get("last_run_date") or "") < target_date_s:
                    _log(f"uid={uid} the pass of {target_date_s} was missed - it runs at 16:10 ET, before today's")
        return None

    reports = {}
    for uid in list(getattr(q, "allow", None) or []):
        try:
            # GAP FILL (2026-11-26, MANAGER): the catch-up used to run only the latest completed
            # day, so a day the PC was off (11-19..11-23) never got a paper_reports doc and its NT
            # fills were never compared. Before the target day, re-run any of the last
            # EOD_GAP_DAYS weekdays with no report doc (one doc read each, once per trading day).
            if not dry_run and _gap_checked.get(uid) != target_date_s:
                _gap_checked[uid] = target_date_s
                for gd in _missing_report_days(q.db, uid, target_date):
                    try:
                        _run_one_uid(q, uid, gd, dry_run=False, as_of=True)
                        _log(f"uid={uid} gap-filled {gd.isoformat()}")
                    except Exception as e:
                        _log(f"uid={uid} gap {gd.isoformat()} failed: {type(e).__name__}: {e}")
            already_ran = False
            if not force and not dry_run:
                state = _get_state(q.db, uid)
                last_run = (state or {}).get("last_run_date")
                if last_run and str(last_run) >= target_date_s:
                    already_ran = True
            if already_ran:
                continue

            report = _run_one_uid(q, uid, target_date, dry_run=dry_run)
            reports[uid] = report

            if not dry_run:
                _set_state(q.db, uid, {"last_run_date": target_date_s,
                                       "paper_start": PAPER_START})
        except Exception as e:
            _log(f"uid {uid} skipped: {type(e).__name__}: {e}")
    return {"date": target_date_s, "reports": reports}


def _note_reads_other(n=1):
    """Account a Firestore read here under runner.py's read-quota meter, bucket
    'other' (2026-09-08). Both call sites that use this (_get_state's paper_state
    .get(), and _prune's per-leg .stream() below) run on a TIMER -- maybe_run_eod's
    own 60s-throttled check, itself gated to actually fire at most once per trading
    day per uid -- not a one-shot boot read, so they were invisible to the `[reads]`
    meter before this. See api/runner.py's _note_reads docstring for the general
    minimum-charge-per-query rule (max(1, n) here covers _prune's query; a plain
    single-document .get() is always exactly 1, which the default n=1 already is).
    Lazy import: api.runner imports this module (`from . import paper as _paper`),
    not the other way around, so importing at call time avoids a circular import at
    module load; never raises if runner.py isn't importable (e.g. a test exercising
    this module standalone with a fake `db`/`q`)."""
    fn = _runner_note_reads()
    if fn is not None:
        try:
            fn("other", max(1, int(n or 0)))
        except Exception:
            pass


def _runner_note_reads():
    """Find the LIVE runner module's _note_reads without importing api.runner afresh:
    the runner runs as `python -m api.runner`, so it is sys.modules['__main__'], and a
    bare `from api.runner import ...` would load a SECOND copy of runner.py with its
    own _ReadMeter -- reads counted into a meter nobody prints (review, 2026-09-08).
    '__main__' first, then an already-imported 'api.runner'; never import."""
    import sys
    for name in ("__main__", "api.runner"):
        m = sys.modules.get(name)
        fn = getattr(m, "_note_reads", None) if m is not None else None
        if callable(fn):
            return fn
    return None


def _pc_doc(db, uid, name, doc_id, col=None, kind="live"):
    """(snapshot, from_pc): the PC's own copy of users/{uid}/<name>/<doc_id> when it is current and
    held there, else the Firestore read this replaces (api/fs_local.doc_get)."""
    try:
        from api import fs_local
        return fs_local.doc_get(db, uid, name, doc_id, kind=kind, tag="paper:" + name)
    except Exception:
        col = col if col is not None else db.collection("users").document(uid).collection(name)
        return col.document(doc_id).get(), False


def _get_state(db, uid):
    try:
        doc, _pc = _pc_doc(db, uid, "meta", "paper_state")
        if not _pc:
            _note_reads_other(1)
        return doc.to_dict() if doc.exists else None
    except Exception:
        return None


def _set_state(db, uid, patch):
    try:
        db.collection("users").document(uid).collection("meta").document("paper_state").set(
            patch, merge=True)
    except Exception as e:
        _log(f"state write failed for uid: {type(e).__name__}: {e}")


def rerun_legs(q, keys, target_date, *, dry_run=False):
    """Recompute JUST these legs for every allowed uid and merge them into the day's report.

    Exists for a leg whose data only becomes available AFTER the 16:10 EOD pass -- today the
    ETF dip book, whose daily Yahoo bar is not trusted until 16:15 ET (api/etf_book_shadow.py
    MIN_ET_FOR_TODAY). Re-running the WHOLE board a second time each evening would cost
    minutes of CPU to refresh one row, so this runs the named legs only and writes their
    blocks with merge=True. It deliberately does NOT touch `blend`, `live`, `reconcile` or
    `gate_live`: those were computed by the full pass and re-deriving them from a partial
    run would overwrite good data with a thinner version of itself."""
    out = {}
    for uid in list(getattr(q, "allow", None) or []):
        try:
            out[uid] = _run_one_uid(q, uid, target_date, dry_run=dry_run, only_legs=keys)
        except Exception as e:
            _log(f"rerun_legs uid skipped: {type(e).__name__}: {e}")
    return out


def trade_doc_ids(key, trades):
    """The document id of every trade, in list order: pt_<leg>_<entry unix>, and -2, -3 ... behind it for further trades
    of the leg with the SAME entry. DIP holds up to four trades at once, one per entry rule, and they shared one id until
    12-28: 42 calculated, 27 saved (board 420). The strategy file does not say which rule a trade came from and is frozen
    for its forward test, so the number follows the exit: first out = the old id, and a trade that closes later never
    moves an earlier one. The dash keeps "all before the last _ is the leg" true for readers of the id."""
    same = {}
    for i, t in enumerate(trades):
        same.setdefault(int(t["entry_dt"].timestamp()), []).append(i)
    out = [None] * len(trades)
    for u, ix in same.items():
        ix.sort(key=lambda i: (bool(trades[i].get("open")), trades[i]["exit_dt"], float(trades[i].get("exit_px") or 0.0),
                               float(trades[i].get("pnl_usd") or 0.0)))
        for n, i in enumerate(ix, 1):
            out[i] = f"pt_{key}_{u}" + (f"-{n}" if n > 1 else "")
    return out


@shared_learning()      # KEEL lines with the very same learning do it once per pass (board 417)
def _run_one_uid(q, uid, target_date, *, dry_run=False, only_legs=None, as_of=False):
    """Run both legs for one uid, upsert trades + write the daily report doc.
    Returns the report dict (also written to Firestore unless dry_run).

    only_legs: run just these leg keys and MERGE their blocks into the existing report doc
    (see rerun_legs). None = the full nightly pass, which is what the runner's EOD hook
    does."""
    leg_reports = {}
    leg_days = {}        # leg key -> that leg's closed pnl by close day (api/paper_exitday.py)
    _ok_days = {}        # the same, only for legs whose backtest COMPLETED - the re-merge reads this
    total_pnl = 0.0
    batch = None
    pending = 0
    firestore = None
    if not dry_run:
        from firebase_admin import firestore as _fs
        firestore = _fs
        batch = q.db.batch()

    def _emit(leg, key, trades):
        """Upsert one leg's trade docs and return (trade_ids, todays_trades, pnl).

        Shared by a leg and its companion control row (a gated leg's `emit_ungated_as`),
        so both are written by identical code -- the point of a matched control is that
        nothing differs except the one thing under test.
        """
        nonlocal batch, pending
        trades = _with_size_fixes(key, trades)
        trade_ids = []
        todays_trades = []      # the trade dicts behind trade_ids, for Layer 3
        # EXIT-DAY MONEY (owner GO 2026-10-02, api/paper_exitday.py): the day's pnl is the trades that
        # CLOSED on target_date; trade_ids / todays_trades stay ENTRY-day (they are the day's SIGNALS,
        # which is what the reconcile compares against NinjaTrader's fills).
        _by_day, _n_by_day, _open_n, _open_pnl = _xd.bucket(trades)
        leg_pnl = _by_day.get(target_date.isoformat(), 0.0)
        leg_days[key] = {"by_day": _by_day, "n_closed": _n_by_day.get(target_date.isoformat(), 0),
                         "open_n": _open_n, "open_pnl": _open_pnl}
        for t, doc_id in zip(trades, trade_doc_ids(key, trades)):
            entry_unix = int(t["entry_dt"].timestamp())
            exit_unix = int(t["exit_dt"].timestamp())
            # run_shadow re-scans the WHOLE window since PAPER_START every day, so this
            # loop sees every trade ever, not just today's. Two consequences, both handled
            # here (bug found 2026-08-12: ORB's single Aug-11 trade was being re-reported
            # as a fresh signal each day, and every trade carried the RUN's date, which
            # collapsed the cumulative curve onto one x-point):
            #   • the trade doc is stamped with the TRADE's own date (upsert is idempotent
            #     on doc_id, so re-scanning simply refreshes it), and
            #   • the daily report counts only trades that actually happened THAT day.
            t_date = t["entry_dt"].date()
            is_today = (t_date == target_date)
            # Did this trade happen while this config was actually on the board?
            _lf = LEG_LIVE_FROM.get(key)
            is_backfill = bool(_lf and t_date < pd.Timestamp(_lf).date())
            if is_today:
                trade_ids.append(doc_id)
                todays_trades.append({
                    "side": t["side"], "entryIso": t["entry_dt"].isoformat(),
                    "exitIso": t["exit_dt"].isoformat(),
                    "entry_px": t["entry_px"], "exit_px": t["exit_px"],
                    "pnl_usd": t["pnl_usd"],
                    "raw_pts": t.get("raw_pts"),
                    # SIZE RIDES ALONG (2026-08-26). It was being dropped here, so the
                    # reconcile could never answer "did the contracts that reached the
                    # broker match the size the strategy intended" -- the one question
                    # that catches a gate whose sizing dies somewhere in the handoff.
                    # _extract_trades already carries it; only this projection lost it.
                    "size": t.get("size"),
                })
            if not dry_run and not as_of:
                doc = json_safe({
                    "leg": key, "strategy": leg["strategy"],
                    "side": t["side"], "entryTime": entry_unix, "exitTime": exit_unix,
                    "entryIso": t["entry_dt"].isoformat(), "exitIso": t["exit_dt"].isoformat(),
                    "entry_px": t["entry_px"], "exit_px": t["exit_px"],
                    "size": t.get("size", 1.0),
                    "pnl_pts": t["pnl_pts"], "pnl_usd": t["pnl_usd"],
                    # backfill = this config was not on the board when the trade happened,
                    # so the row is a backtest result, not something forward-observed.
                    "backfill": is_backfill, "live_from": _lf,
                    "layer": "shadow", "run_date": t_date.isoformat(),
                    "flags": leg.get("flags") or [],
                    # STOP LADDER (2026-10-31): where the stop was, when the file logs it --
                    # stop_px (initial), target_px (None for ENGU-Q / NOISE), stops [{t, px, reason}].
                    # Absent on a trade whose strategy logs no stop: the board says "not logged".
                    **{k: t[k] for k in ("stop_px", "target_px", "stops", "stops_dropped") if k in t},
                    # EXIT REASON (2026-11-26): the ledger's exit column / chart note read this field
                    "exit_reason": t.get("exit_reason"),
                    "exit_reason_src": "derived" if t.get("exit_reason") else None,
                    # run_date above stays the ENTRY date. These three say where the money counts:
                    # open (still held, a mark), exit_date (ET calendar date of the exit) and close_day
                    # (the report day it counts on; a weekend exit rolls to Monday; None while open).
                    **_xd.trade_fields(t),
                })
                # Roll-splice artifact mark (see ROLL_ARTIFACTS above). Matched on
                # (leg, entry_unix) only -- NOT on this run's recomputed pnl_usd -- so the
                # mark survives a data refresh that moves the number. Applied on every
                # nightly re-upsert, merge=True below, so it is re-asserted forever as
                # long as the entry stays in tools/data/paper_roll_artifacts.json; a
                # viewer can never lose the flag by the doc happening to get rewritten.
                _art = ROLL_ARTIFACTS.get((key, entry_unix))
                if _art:
                    doc["roll_artifact"] = True
                    doc["roll_note"] = _art.get("reason") or "2026-09 contract roll splice (ROLL_AUDIT 4.5.4)"
                _clr = ROLL_CLEARED.get((key, entry_unix))
                if _clr and not _art:
                    doc["roll_artifact"], doc["roll_note"] = False, None
                    doc["switch_note"] = _clr.get("note")
                _fix = SIZE_FIXES.get((key, entry_unix))
                if _fix:
                    doc["size_was"], doc["switch_note"] = _fix.get("size_was"), _fix.get("note")
                _man = MANUAL_EXITS.get((key, entry_unix))
                if _man:
                    doc["manual_exit"] = _man.get("note") or "closed by hand in NinjaTrader"
                doc["createdAt"] = firestore.SERVER_TIMESTAMP
                batch.set(q.db.collection("users").document(uid)
                         .collection("paper_trades").document(doc_id), doc, merge=True)
                pending += 1
                if pending >= 400:
                    batch.commit(); batch = q.db.batch(); pending = 0
        return trade_ids, todays_trades, leg_pnl

    def _prune(key, trades, ran_ok):
        """Delete trade docs this leg no longer produces. Returns the number removed.

        WHY (found 2026-08-16). Trade docs are upserted by doc_id, which refreshes a trade
        that still exists but can never remove one that stopped existing. So when the ORB
        leg was swapped off the retired look-ahead #125 config on 2026-08-16, its four
        ORB_3_0.py trades stayed in the collection and kept being drawn: the leg read
        "6 trades, -$566" when its actual config produced two. The curve was a blend of two
        different strategies, and every comparison against it was meaningless -- which
        matters far more now that gated legs are scored AGAINST their raw control.

        Bounded and guarded on purpose:
          * only runs when the backtest actually COMPLETED (ran_ok) -- a leg that failed to
            load its master returns no trades, and pruning on that would delete real history;
          * only touches docs at/after PAPER_START, which is the only span run_shadow
            rebuilds, so nothing outside the forward test is reachable;
          * keys on ENTRY time, which is stable -- only an in-progress trade's EXIT moves as
            new bars arrive.
        """
        nonlocal batch, pending
        if dry_run or as_of or not ran_ok:
            return 0
        keep = {int(t["entry_dt"].timestamp()) for t in trades}
        keep_ids = set(trade_doc_ids(key, trades))
        start_unix = int(pd.Timestamp(PAPER_START).timestamp())
        removed = 0
        try:
            _lc = None
            try:                                     # the PC holds every paper trade (kept live)
                from api import fs_local
                _lc = fs_local.coll(q.db, uid, "paper_trades", tag="prune:" + str(key), backstop=21600.0)
            except Exception:
                _lc = None
            docs = None
            if _lc is not None:
                try:
                    docs = list(_lc.where("leg", "==", key).stream())
                except Exception:
                    docs = None
            if docs is None:
                docs = list(q.db.collection("users").document(uid).collection("paper_trades")
                           .where("leg", "==", key).stream())
                _note_reads_other(len(docs))
            for d in docs:
                t = d.to_dict() or {}
                et = t.get("entryTime")
                # a numbered place (board 420) whose trade is gone goes too, though another trade has its entry
                numbered = "-" in d.id.rsplit("_", 1)[-1]
                if et is None or int(et) < start_unix or (int(et) in keep and (d.id in keep_ids or not numbered)):
                    continue
                batch.delete(d.reference)
                removed += 1
                pending += 1
                if pending >= 400:
                    batch.commit(); batch = q.db.batch(); pending = 0
                _log(f"uid={uid} leg={key} PRUNED stale trade {d.id} "
                     f"({t.get('entryIso')}, strategy={t.get('strategy')}) - the current "
                     f"config no longer produces it")
        except Exception as e:
            _log(f"uid={uid} leg={key} prune skipped: {type(e).__name__}: {e}")
        return removed

    _legs_to_run = ([lg for lg in PAPER_LEGS if lg["key"] in set(only_legs)]
                    if only_legs else PAPER_LEGS)
    for leg in _legs_to_run:
        # as_of = a missed day made up later: only its REPORT is written. Its trade list ends with that day, so writing
        # or pruning trades from it would set back or delete later ones; every trade is written by the newest day's pass.
        r = run_shadow(leg, target_date, as_of=True) if as_of else run_shadow(leg, target_date)

        # A gated leg's matched control is written FIRST so the board reads control-then-
        # test, and so a failure writing the test never leaves the control missing.
        _companion = leg.get("emit_ungated_as")
        if _companion and r.get("ungated_trades"):
            c_ids, c_today, c_pnl = _emit(leg, _companion, r["ungated_trades"])
            c_pruned = _prune(_companion, r["ungated_trades"], r.get("ran_ok"))
            leg_reports[_companion] = {
                "pruned": c_pruned,
                "n_signals": len(c_ids), "n_since_start": len(r["ungated_trades"]),
                "trade_ids": c_ids, "pnl_usd": c_pnl, "_trades": c_today,
                "n_closed": leg_days[_companion]["n_closed"], "open_n": leg_days[_companion]["open_n"],
                "open_pnl_usd": leg_days[_companion]["open_pnl"],
                "bars_appended": r["bars_appended"], "data_fresh_thru": r["data_fresh_thru"],
                "warnings": [], "flags": leg.get("flags") or [],
                "source": LEG_SOURCE.get(_companion) or {},
                "params": dict(leg.get("params") or {}),
                "strategy_file": leg["strategy"], "timeframe": leg.get("timeframe"),
                "gate": None, "control_for": leg["key"],
            }
            total_pnl += c_pnl

        trade_ids, todays_trades, leg_pnl = _emit(leg, leg["key"], r["trades"])
        n_pruned = _prune(leg["key"], r["trades"], r.get("ran_ok"))
        if r.get("ran_ok"):
            _ok_days[leg["key"]] = leg_days[leg["key"]]["by_day"]
            if _companion and _companion in leg_days:
                _ok_days[_companion] = leg_days[_companion]["by_day"]
        leg_reports[leg["key"]] = {
            "pruned": n_pruned,
            # n_signals / pnl_usd are THIS DAY only; n_since_start is the running total
            # so the cumulative view is still available without conflating the two.
            "n_signals": len(trade_ids), "n_since_start": len(r["trades"]),
            "trade_ids": trade_ids, "pnl_usd": leg_pnl,
            # pnl_usd is the money of trades that CLOSED this day; n_signals counts trades that ENTERED.
            # open_pnl_usd is the unrealised mark of trades still held at this run - on no day yet.
            "n_closed": leg_days[leg["key"]]["n_closed"], "open_n": leg_days[leg["key"]]["open_n"],
            "open_pnl_usd": leg_days[leg["key"]]["open_pnl"],
            # Layer 3 reads this and strips it before the doc is written - it is the
            # same data as trade_ids, just resolved, and Firestore does not need both.
            "_trades": todays_trades,
            "bars_appended": r["bars_appended"], "data_fresh_thru": r["data_fresh_thru"],
            "warnings": r["warnings"], "flags": leg.get("flags") or [],
            # Provenance travels WITH the numbers (owner 2026-08-15: "i dont know which
            # config or past run it got it from"). Writing both the source block and the
            # exact params means a report is self-describing forever -- you can read an
            # old report and know precisely which config produced it, even after this
            # file has moved on to a different one.
            "source": leg.get("source") or {},
            "params": dict(leg.get("params") or {}),
            # owner 10-31: the run's parameter SET this leg trades (None = not in the report's grid) and
            # its model variant word (raw / keel / hybrid / tilt / comp) -- api/paper_leg_params.py
            "params_cell": _plp.params_cell_of(leg["key"]), "model_variant": _plp.variant_of(leg),
            "strategy_file": leg["strategy"], "timeframe": leg.get("timeframe"),
            # The gate's own summary (model, cut-off, how many it refused, average size
            # it traded) rides with the leg for the same reason the params do: so a row
            # on the board can always answer "what exactly produced this number".
            "gate": r.get("gate"),
            "control_leg": _companion or ("ORB" if leg["key"] == "ORB_H" else None),
        }
        total_pnl += leg_pnl
        if r["warnings"]:
            for w in r["warnings"]:
                _log(f"uid={uid} leg={leg['key']} {w}")

    if not dry_run and pending:
        batch.commit()

    # PARTIAL PASS (only_legs): merge these leg blocks into the day's existing report and
    # stop. Everything below re-derives whole-board fields from the legs that just ran, and
    # a partial run would write a thinner version of them over the full pass's good data.
    if only_legs:
        for _blk in leg_reports.values():
            _blk.pop("_trades", None)
        partial = {"legs": leg_reports, "run_date": target_date.isoformat()}
        if not dry_run:
            doc = json_safe(dict(partial))
            doc["generatedAt"] = firestore.SERVER_TIMESTAMP
            q.db.collection("users").document(uid).collection("paper_reports").document(
                target_date.isoformat()).set(doc, merge=True)
            _log(f"uid={uid} {target_date.isoformat()}: partial pass "
                 + ", ".join(f"{k}:{v['n_signals']}" for k, v in leg_reports.items()))
        return partial

    # blend stays the owner's 1:1 ORB+ENGU-Q baseline — NOISE is reported as its own
    # leg but does NOT join the blend until the owner adds it to the book.
    blend_pnl = sum(leg_reports[k]["pnl_usd"] for k in ("ORB", "ENGUQ") if k in leg_reports)
    # THE BOOK: ORB 234 + ENGU-Q 309, one NQ contract each, plus THREE ES contracts of the TTM leg.
    # Legs report per ONE contract; the weight is applied here only.
    #
    # SWAPPED TO THE TILTED TTM LEG 2026-09-09 (owner: "swap the book leg to the tilted config").
    # The evidence for the swap is leg-level first and book-level second. Leg: run #340 put the
    # deep-squeeze size tilt through a fenced Auto-Validate on run #299's own four knobs and passed
    # all six gates, then cleared the bar written before it ran - lockbox $6,948 at profit factor
    # 2.38 against $4,992 at 2.22. The search re-crowned run #299's exact cell, so the two legs take
    # the SAME trades and differ only in size. Book: BOOK run #341 against #336 - $1,174,222 against
    # $1,119,697, up 4.9 percent, at an IDENTICAL whole-run drawdown of $34,329, lockbox $199,035
    # against $193,170. It missed the shop's plus-5-percent MAR clause by 0.15 of a percent, which
    # the owner overrode knowingly; round 10 also showed that clause cannot bind on this leg at all
    # (the book's worst stretch is Feb-Mar 2020 and the TTM leg took zero trades in it).
    #
    # TTM_299 keeps running as its own leg - the exact matched control - it is simply no longer the
    # one the book counts. One-day seam: the TTM leg's first forward session is 2026-09-10, so on
    # 2026-09-09 this figure carries the two NQ legs only.
    #
    # SWAPPED AGAIN TO THE STRUCTURAL-STOP LEG 2026-09-09 (owner: "swap it"), a few hours after the
    # tilt swap above, because the evidence arrived in one afternoon and it is complete:
    #   LEG   - run #353 passed all six gates and cleared every clause of its pre-registered bar, at
    #           a LOWER drawdown than the leg it challenged, in the whole run ($4,338 vs $4,549) and
    #           in the lockbox ($2,003 vs $4,053). Its first attempt, run #352, passed the gates and
    #           MISSED the bar by letting the search walk to a looser verification length - so the
    #           file pins that knob at the incumbent's own value.
    #   TAIL  - the stop is ~76% wider per contract, so the obvious worry was a fatter tail. The
    #           stress read found the opposite: the ATR legs stop on 10.6% of trades and carry 43-44%
    #           of gross losses there, this one stops on 13.2% and carries 6.8%. It survives 10 points
    #           of slippage on every stop fill and stop losses scaled 6x. Overnight gap risk is zero -
    #           the leg is flat at every session close.
    #   BOOK  - run #361 in this exact book: annualised MAR 3.034 vs 2.810 (x1.0795, bar x1.05),
    #           lockbox $229,124 vs $199,035, and the LOCKBOX DRAWDOWN $22,226 vs $27,209 - 18% lower.
    #           8 of 8 slices. The whole-run drawdown is identical to the dollar, which is the inert
    #           clause behaving as round 10 said it would; BOOK.md section 10 is why it is not a gate.
    # TTM_299_T stays running as the exact matched control, exactly as TTM_299 does for it.
    # SWAPPED A THIRD TIME 2026-09-09 (owner: "swap it once the book run clears" - it cleared). The leg is
    # now the combined one: the structural stop, the deep-squeeze tilt, PLUS 1.5 contracts on the session
    # open-bar entry (run #368) and the momentum-fade exit waiting for a second fading bar (run #364),
    # validated together as run #369 with an overfit probability of 0.099 - the lowest this family has
    # recorded. BOOK run #371 against #361: annualised MAR 3.276 against 3.034, x1.0798 on a x1.05 bar;
    # lockbox $246,409 against $229,124, up 7.5 percent; LOCKBOX DRAWDOWN IDENTICAL at $22,226; 8 of 8
    # slices. Whole-run drawdown x1.0025, reported as a check rather than a gate per BOOK.md section 10.
    # TTM_299_SS stays beside it as the exact matched control, as TTM_299_T does for that.
    # ADOPTED BOOK #449 (FRONTIER) from 2026-09-28, owner via MANAGER; its re-run on the fixed TTM files is
    # run #463. Until today this figure still read BOOK #371 (ORB 234 + ENGU-Q 309 + 3 ES of TTM 369) - it
    # never followed the #366 adoption of 2026-09-09. It now carries #463's four legs at #463's weights:
    # ORB #234, the ENGU-Q crown #335, three ES of the combined TTM leg (#369, re-validated fixed as #459)
    # and NOISE #422 (the #304 core with the hourly size tilt). The staged #397 flip was dropped.
    # BOOK.md section 10n has the evidence: pre-lockbox / lockbox ROC at a $30k worst drawdown valued daily
    # 60.3 / 164.8 %/yr against #366's re-run (#460) 57.1 / 151.7.
    # EXIT-DAY (owner GO 2026-10-02): every leg's pnl_usd below is the money of trades that CLOSED on the
    # day, so this figure, the two shadow books and the VT line are all exit-day. Same weights, same legs.
    _BOOK = {"ORB": 1.0, "ENGUQ_335": 1.0, "TTM_299_SSOF2": 3.0, "NOISE_422": 1.0}
    book_pnl = sum(leg_reports[k]["pnl_usd"] * w for k, w in _BOOK.items() if k in leg_reports)
    # THE PAGE'S BOOK (owner yes 2026-12-25, question 25): the board shows the book with the TTM leg as run #572 tested it -
    # no entry in the last 5 bars (TTM_299_SSOF2R5, the same trades as #572). The `book` line above is NOT moved: the monthly
    # guard (docs/GUARD_R1_PREREG.md) and the lines measured against it (NOTTM, VT, the shadows) are locked on TTM_299_SSOF2.
    _BOOK_PAGE = {"ORB": 1.0, "ENGUQ_335": 1.0, "TTM_299_SSOF2R5": 3.0, "NOISE_422": 1.0}
    book_block = {"pnl_usd": book_pnl, "weights": _BOOK, "source_run": 463,
                  "name": "BOOK #449 (fixed-TTM re-run #463): ORB 234 + ENGU-Q 335 + 3 ES of TTM 369/459 + NOISE 422",
                  # A leg that is missing or whose shadow run raised counts $0 above; say so here rather
                  # than let the book figure quietly omit it (09-30 review).
                  "missing": [k for k in _BOOK if k not in leg_reports],
                  "failed": [k for k in _BOOK if any(str(w).startswith("exception in run_shadow")
                                                     for w in (leg_reports.get(k) or {}).get("warnings") or [])]}
    # SHADOW BOOK from 2026-09-29 (owner "shadow TTM KEEL" via MANAGER, 2026-09-28): the adopted #463 with its TTM
    # leg swapped for TTM_458_KEEL (roll-safe TTM #458 at its own 3/4/7 x KEEL v12 frozen at 2025-07-01). Reported
    # beside the book every night, NEVER the book figure; Custom ML pre-registers the bar it is judged on. Backtest
    # read (MANAGER #28): ROC at a $30k worst drawdown valued daily, walk-forward 118.5 vs #463's 93.3 and lockbox
    # 187.7 vs 164.8 - but the lockbox is 12 TTM trades and KEEL v12 was designed after that year was visible.
    _BOOK_SHADOW = {"ORB": 1.0, "ENGUQ_335": 1.0, "TTM_458_KEEL": 1.0, "NOISE_422": 1.0}
    shadow_block = {"pnl_usd": sum(leg_reports[k]["pnl_usd"] * w for k, w in _BOOK_SHADOW.items() if k in leg_reports),
                    "weights": _BOOK_SHADOW, "base_run": 463,
                    "missing": [k for k in _BOOK_SHADOW if k not in leg_reports],
                    "name": "SHADOW: #463 with TTM #458 KEEL in place of 3 ES of TTM 369/459"}
    # SHADOW VT from 2026-09-30 (owner GO via MANAGER, 2026-09-29): #463 sized by its own volatility (book round
    # 62 V2) - see api/book_shadow.py. (The agreement-tilt line AG ran 09-30..10-01; retired, owner GO via MANAGER
    # #48.) Fail-soft: an error string replaces the number, and the adopted book figure is never touched.
    try:
        from . import book_shadow as _bs
        vt_block = _bs.vt_block(book_pnl, target_date)
    except Exception as e:
        vt_block = {"error": f"{type(e).__name__}: {e}"}
        _log(f"uid={uid} book_shadow_vt failed: {type(e).__name__}: {e}")
    report = {
        "legs": leg_reports,
        "blend": {"pnl_usd": blend_pnl},
        "book": book_block,
        "book_page": {"pnl_usd": sum(leg_reports[k]["pnl_usd"] * w for k, w in _BOOK_PAGE.items() if k in leg_reports),
                      "weights": _BOOK_PAGE, "source_run": 463,
                      "missing": [k for k in _BOOK_PAGE if k not in leg_reports],
                      "failed": [k for k in _BOOK_PAGE if any(str(w).startswith("exception in run_shadow")
                                                              for w in (leg_reports.get(k) or {}).get("warnings") or [])],
                      "name": "BOOK #463 as the page shows it: TTM with run #572's 5-bar cutoff"},
        "book_shadow": shadow_block,
        "book_shadow_vt": vt_block,
        "live": collect_live_fills(target_date),   # Layer 1: NT demo fills, unattributed
        "status": "runner_done",
        "run_date": target_date.isoformat(),
    }
    # Weighted-sum SHADOW books over existing paper legs, each pre-registered (api/book_shadow.py SUM_SHADOWS).
    try:
        from . import book_shadow as _bs
        report.update(_bs.sum_blocks(leg_reports))
    except Exception as e:
        _log(f"uid={uid} book sum shadows failed: {type(e).__name__}: {e}")
    # CAPTURE HEALTH (2026-09-30): did the NinjaTrader 10-second export capture the day, and with its
    # buy/sell split filled in? Reads only the day's rows of NQ_10s / ES_10s (api/capture_health.py).
    # Fail-soft: it costs the report nothing if it breaks.
    try:
        from . import capture_health as _ch
        report["capture_health"] = _ch.capture_health(target_date)
        if report["capture_health"].get("warning"):
            _log(f"uid={uid} CAPTURE {target_date.isoformat()}: {report['capture_health']['warning']}")
    except Exception as e:
        report["capture_health"] = {"error": f"{type(e).__name__}: {e}"}
    # Layer 3: three-way reconcile (api/paper_reconcile.py). live_expected reflects
    # whether the NinjaScript strategies are actually enabled on charts - while they are
    # not, "shadow signal with no live fill" is the designed state, and reporting it as a
    # divergence every single day is how a status field becomes wallpaper.
    try:
        from . import paper_reconcile
        report["reconcile"] = paper_reconcile.run(
            target_date, report, live_expected=NT_STRATEGIES_ENABLED)
        _v = report["reconcile"].get("verdict") or {}
        for _p in (_v.get("problems") or []):
            _log(f"uid={uid} RECONCILE {target_date.isoformat()}: {_p}")
        _line = paper_reconcile.push_line(target_date, report["reconcile"])
        if _line:
            from . import ntfy_push
            ntfy_push.push(_line, title="NinjaTrader fills check", log=_log)
    except Exception as e:
        report["reconcile"] = {"ok": None, "error": f"{type(e).__name__}: {e}"}

    # Layer 4: did the LIVE ML gate do its job today? (api/gate_audit.py). The reconcile
    # above asks whether the DEMO took the trades the engine expected; this asks the
    # question nobody could answer on 2026-08-24 - was the gate even consulted, and did
    # its answer survive the trip into the order. Same containment as the reconcile: a
    # reader that breaks must cost the report nothing. `report` is passed only so the
    # audit can set the live gate beside the shadow gate's own numbers for the day.
    try:
        from . import gate_audit
        report["gate_live"] = gate_audit.audit(target_date.isoformat(), report=report)
        for _p in (report["gate_live"].get("complaints") or []):
            _log(f"uid={uid} GATE {target_date.isoformat()}: {_p}")
    except Exception as e:
        report["gate_live"] = {"ok": None, "error": f"{type(e).__name__}: {e}"}

    # _trades was only ever a hand-off to the reconcile; it is redundant with trade_ids
    # and would bloat every report doc against the 1 MiB cap.
    for _blk in report["legs"].values():
        _blk.pop("_trades", None)

    if not dry_run:
        report_doc = json_safe(dict(report))
        report_doc["generatedAt"] = firestore.SERVER_TIMESTAMP
        q.db.collection("users").document(uid).collection("paper_reports").document(
            target_date.isoformat()).set(report_doc, merge=True)
        _leg_summary = ", ".join(f"{k}:{v['n_signals']}" for k, v in leg_reports.items())
        _log(f"uid={uid} {target_date.isoformat()}: blend ${total_pnl:,.0f} ({_leg_summary})")
        # EXIT-DAY RE-MERGE (api/paper_exitday.py): a trade that closed after the 16:10 report of its
        # day is not in that day's doc yet. Rebuild the previous days' per-leg, blend and book money
        # from the same full trade list and merge just those fields, so no trade is left out of the
        # day it closed on and none is counted twice. Fail-soft: it must never cost the report.
        try:
            for _day, _pl in _xd.remerge_prior_days(q.db, uid, target_date, _ok_days, log=_log,
                                                    note_reads=_note_reads_other):
                _bk = (_pl.get("book") or {}).get("pnl_usd")
                _log(f"uid={uid} {_day}: exit-day re-merge" + (f" (book ${_bk:,.0f})" if _bk is not None else ""))
        except Exception as e:
            _log(f"uid={uid} exit-day re-merge failed: {type(e).__name__}: {e}")
        if as_of:                                    # no trade was written: the packed list stays as it is
            return report
        # ONE COMPACT COPY OF EVERY TRADE for the board (api/paper_bundle.py): it reads these few documents
        # instead of the newest 500 trade docs, so "All" covers every trade at about 1 read per 1,200 trades.
        # Fail-soft: a bundle problem costs the report nothing, the board falls back to its direct read.
        try:
            from . import paper_bundle as _pb
            _pb.write_bundle(q.db, uid, log=_log, note_reads=_note_reads_other)
        except Exception as e:
            _log(f"uid={uid} paper bundle failed: {type(e).__name__}: {e}")
        # SEAT-TEST cadence (STRATEGY-BEATING, 2026-10-04): one inbox line when a forward shadow reaches
        # 50, 100, ... closed trades. Reads the bundle just written; fail-soft.
        try:
            from . import shadow_seat_count as _ssc
            _ssc.run_from_bundle(q.db, uid, day=target_date.isoformat(), log=_log, dry_run=dry_run)
        except Exception as e:
            _log(f"uid={uid} shadow seat count failed: {type(e).__name__}: {e}")

    return report
