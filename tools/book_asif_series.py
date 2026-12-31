r"""tools/book_asif_series.py -- AS-IF daily P&L for every leg of every book config (owner 11-21, v91.71).

WHY. The owner wants every book in the book table (C:/EdgeLog/manager/open_board/book_legs.json) as a dropdown on the
NT8 PAPER and WEBULL PAPER ledgers, each leg with a switch that draws "how it would have done" on the paper chart.
Most legs are not traded anywhere (no paper, no box shadow), so their as-if series is a SIMULATION: the leg's pinned
champion parameters (the run number the book table names), the repo engine and that run's own cost, on current data,
over the paper window. Never the account.

WHAT IT DOES
  1. reads the book table, dedupes the legs (19 distinct ids across 24 books on 11-21);
  2. for each leg resolves its spec (strategy file, champion params, instrument / timeframe / session / source, cost,
     multiplier, book weight) from LEG_SPECS + the cached run docs (C:/EdgeLog/_anatomy_cache/runs, luckbar/runs,
     bookshadow_rundocs.json; a missing one is read from Firestore ONCE and cached);
  3. runs it through augur_engine.book._leg_trades (the code path a BOOK job uses) from WARM days before the window,
     keeps the trades that CLOSED on or after WINDOW_FROM, stamps them on the New York session day, and writes
       {d: [dates], p: [usd a day], n: [trades a day]}
     A trade whose exit is the master's LAST bar may still be open: it is left out of the days and reported as
     last_bar_usd (it lands on its real day on a later run);
  4. writes C:/EdgeLog/shadow_asif/book_asif.json and publishes Firestore users/<uid>/meta/book_asif (the page reads it).
A leg that cannot be simulated (no strategy file, no data, the run doc missing) gets {"reason": "..."} instead of a
series, and the page shows that reason.

INCREMENTAL. Each leg is cached under C:/EdgeLog/shadow_asif/cache/<ID>.json keyed by its spec + the master's last bar;
an unchanged leg is not re-run. A run with nothing new does not publish (a book-table change or --force does).
The page may also ask for legs it has no series for (meta/book_asif_req, written when a switch is flipped on a leg the
doc does not carry); those are built on the next run.

    python tools/book_asif_series.py               # build what changed, publish
    python tools/book_asif_series.py --no-publish  # local file only (book_asif.local.json)
    python tools/book_asif_series.py --force       # rebuild every leg
    python tools/book_asif_series.py --legs NOISE422,ORB234
    python tools/book_asif_series.py --panels-only # just re-pull the stale PICK6 / OPUS86a / GLDNIGHT panels

PANELS. Every run (the 30-min scheduled one too) first re-pulls an extension panel (tools/asif_ext_panels.py) whose
last day is before the SPY 5m stock master's last COMPLETED session, once per panel per master day
(C:/EdgeLog/shadow_asif/panel_refresh.json); the new panel's sha changes that leg's cache key, so it rebuilds.
--no-panel-refresh skips it. SIZES: a trade's per-trade size (a gate's multiplier, a file's own size such as NOISE's
tilt) is applied in the NQ series and the qqq block. ML: see ML_LEGS (the leak guard).

Run from anywhere: started as a program, the engine and its master registry are imported from the SHARED checkout (the worktree registry
trap). Read-only on the registry; never touches optimizer_history.db writes, orders or api/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import traceback

SHARED = r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Run as a program: the shared checkout's augur_engine + registry first. Imported (a test, another tool): the engine of the tree
# this file lies in. Until 12-27 an import put the shared checkout first too, so every test loaded after it in the same process
# tested the shared engine and not the worktree's own.
ENGINE_ROOT = SHARED if __name__ == "__main__" else HERE
sys.path.insert(0, ENGINE_ROOT)

BOOK_TABLE = r"C:/EdgeLog/manager/open_board/book_legs.json"
OUT_DIR = os.environ.get("EDGELOG_BOOK_ASIF_DIR", r"C:\EdgeLog\shadow_asif")
RUNS_CACHE = r"C:\EdgeLog\_anatomy_cache\runs"
LUCK_CACHE = r"C:\EdgeLog\_anatomy_cache\luckbar\runs"
EXTRA_CACHE = r"C:\EdgeLog\_anatomy_cache\bookshadow_rundocs.json"
UID = "IO0K35JpLIcH9YK4C0pMNYUzZOM2"
# the paper window: NT8 PAPER starts 2026-08-11, WEBULL PAPER earlier legs from the summer; the page clips to each
# board's own first ledger day, so the series starts early enough for both
WINDOW_FROM = "2026-06-01"
WARM_DAYS = 330                      # NOISE's 104-day lookback, EODREV's 180-day beta, ENGU-Q's 1340-bar EMA
MIN_REAL_LOSERS = 5                  # sweep 4: fewer real (beyond-cost) losers than this -> no risk unit
SCHEMA = 6                           # 2 = 11-21 owner-review fixes (PICK6 paper size, NOISE398 #528, unit check); 3 = the qqq block (v91.74); 4 = per-trade sizes in the qqq block + ML guard + panel ext; 5 = per-trade risk_pts / risk_usd (11-22); 6 = sweep 4 risk fixes

# Book-table leg id -> which run's champion it is, and anything the run doc does not say. `run` is the run the book
# table names (the label); `params_run` (if set) is the run whose champion is replayed (NOISE398 = #528's PASS pick);
# `weight` is the book's size (TTMx3 = 3 ES, OPUS58c_h = half size); `paper_usd_per_side` sizes a dollars leg to the
# paper account (PICK6 trades $10k a side on Webull paper, api/eodrev_exec.py usd_per_side; the plugin is $100k a
# side); `params` pins a config when the run stored no champion (only where every knob of the file is pinned anyway).
# 11-21 owner review: every leg's cost_pts / mult is checked against how its strategy reports P&L (unit_check): a
# "points" file needs the run's cost and the contract multiplier, a "usd" file charges its own cost inside and must
# run at job cost 0, mult 1.
# Side-panel legs: the plugin's pinned panel ends 2026-06-30 (runs #511 / #526 / #541 reproduce from it). `panel_ext`
# names the plugin's PANEL_EXT_ENV hook and a fresher panel; sessions after the pinned end are scored on that panel
# alone (augur_strategies/MISC_*: unset = the pinned behaviour byte for byte). Panels: tools/asif_ext_panels.py
# eodrev / auchabit / gldnight (fresh Alpaca pulls from a fixed start; re-run them to move the series forward -
# refresh_ext_panels() below does that once per new stock-master day).
_PANEL_EXT = {
    "PICK6": ("MISC_EODREV_1_2_PANEL_EXT", r"C:/EdgeLog/alpaca_cache/eodrev_panel/eodrev_u100_panel_asif.npz"),
    "OPUS86a": ("MISC_AUCHABIT_1_0_PANEL_EXT", r"C:/EdgeLog/alpaca_cache/auchabit_panel/auchabit_panel_asif.npz"),
    "GLDNIGHT": ("MISC_GLDNIGHT_1_0_PANEL_EXT", r"C:/EdgeLog/alpaca_cache/gldnight_panel/gldnight_panel_asif.npz"),
    "OPUS107a": ("MISC_DEFROT_1_0_PANEL_EXT", r"C:/EdgeLog/alpaca_cache/defrot_panel/defrot_panel_asif.npz"),
}
_PANEL_BUILD = {"PICK6": "eodrev", "OPUS86a": "auchabit", "GLDNIGHT": "gldnight",   # tools/asif_ext_panels.py <what>
                "OPUS107a": "defrot"}
_PANEL_TODAY = {"OPUS107a"}         # built from 5m bars only: takes TODAY as soon as the SPY master holds it (no daily bars to wait for)
PANEL_STAMP = os.path.join(OUT_DIR, "panel_refresh.json")
PANEL_BUILD_TIMEOUT = 20 * 60

# ── ML LEGS (owner promise 11-21, MANAGER): a book leg whose strategy scores trades with a TRAINED MODEL ──
ML_LEGS = {}
"""Registry of book legs whose strategy loads a trained model file, for legs whose run doc / strategy file do not say
so themselves. leg_id -> {"model_path": str, "sha256": "<hex, >= 12 chars: the artifact pinned to the leg's run>",
"trained_through": "YYYY-MM-DD"}. Empty on 11-21: no current book leg loads a model (grep of augur_strategies for
joblib / .pkl / MODEL_PATH / trained_through finds only research panels, never a fitted model).

A leg is an ML leg when ANY of these says so (first wins for each field):
  1. the run doc: model_path, model_sha256 (the pin), model_trained_through / trained_through;
  2. ML_LEGS[leg_id] (this dict);
  3. the strategy file's module constants: MODEL_PATH, MODEL_SHA256, TRAINED_THROUGH, ML = True / USES_MODEL = True.
LEAK GUARD (ml_guard): the series is REFUSED, with the reason on the page, when the model path or its pin is missing,
the file on disk does not hash to the pin, the training end is unknown, or the training end is on or after
WINDOW_FROM (a model that saw the as-if window would draw an in-sample line). A passing leg replays with the EXACT
pinned file: its path is handed to the strategy in MODEL_ENV, set only while that leg replays.
A `gate` block in LEG_SPECS (augur_engine.book's ML gate, api/paper_gate.apply_gate) is not a stored model: it refits
walk-forward on the leg's own earlier trades inside the replay, so it needs no pin; its per-trade size is applied."""
MODEL_ENV = "EDGELOG_ASIF_MODEL_PATH"
TRADES_PER_DOC = 2500                 # board 147: ~200 bytes a row -> ~0.5 MB a doc, under Firestore's 1 MiB
_EXPCAL_ONLY = {"cost_pts": 0.533, "point_value": 20}
_EXPCAL_FROM = ("the file's only config (every knob pinned: NQ 0.533 pts a round trip at $20 a point, charged inside "
                "the file); run #543 stored no champion")
SIZE_NORM_525 = 1.586155   # board 170: mean raw hybrid weight over the 1,376 survivors of 3,948 trades 2010-06-07..2026-09-02 (pre-ledger; max size 1.89x = run #525)
# ENGU-Q #335: the books trade the LAST walk-forward setting (validate fold 8), not the champion the run saved.
_ENGUQ335_FOLD8 = {"buf_atr": 0.45, "tl_len": 102, "trail_frac": 2.5, "ema_len": 700, "atr_len": 44, "act_R": 2.5,
                   "breakeven_R": 2.5, "limit_atr": 0.5, "er_len": 20, "stop_mult": 1.1, "regime_len": 5, "min_brk": 0.9,
                   "vol_mult": 1.2, "er_th": 0.05}
LEG_SPECS = {
    "ENGUQ335":  {"run": 335, "force_params": True, "params": _ENGUQ335_FOLD8,
                  "params_from": "run #335 walk-forward fold 8, the setting the books hold (tl_len 102); the run's own champion "
                                 "(tl_len 238) was replayed until 2026-12-24",
                  "note": "0.533 points, fills at a touch, held over contract switches; the books charge 1.44, need one tick "
                          "through and sell at the switch"},
    "NOISE422":  {"run": 422},
    "ORB234":    {"run": 234, "note": "book seat = run #547 walk-forward of the #234 exit; the #234 champion is replayed"},
    "TTMx3":     {"run": 459, "params_run": 572, "source": "db_noadj_rth", "weight": 3.0, "ask_stops": True,
                  "note": "3 ES at run #572's champion: no entry in the last 5 bars of the day (the 1-bar cutoff of #459 was "
                          "replayed until 2026-12-27)"},
    "NOISE406":  {"run": 406},
    "NOISE304":  {"run": 304},
    "NOISE398":  {"run": 398, "params_run": 528,
                  "note": "#398's file with engine PASS run #528's champion (gate_len 16; #398's own pick was 20)"},
    "NOISE382":  {"run": 382},
    "ORB546":    {"run": 546},
    "ORB314":    {"run": 314},
    "ORB421":    {"run": 421, "note": "= #257 seat"},
    "TTIBS300":  {"run": 300},
    # owner 12-30 (board 445): the noon part ranks each day against 250 earlier ones and makes no trade before 370 FULL sessions; WARM_DAYS
    # (330 calendar days, ~226 sessions) never woke it up. "late" = these trades were worked out afterwards, nobody saw them on the day.
    "OPUS55a":   {"run": 524, "note": "up to 2 NQ = one 1-NQ trade tuple per leg trade, legs can overlap; weight 1",
                  "warm_from": "2024-06-03", "late": {"at": "12:00", "to": "2026-12-30"}},
    "OPUS107a":  {"run": 518},
    "OPUS58c":   {"run": 543, "params": _EXPCAL_ONLY, "params_from": _EXPCAL_FROM},
    "OPUS58c_h": {"run": 543, "weight": 0.5, "note": "half size", "params": _EXPCAL_ONLY,
                  "params_from": _EXPCAL_FROM},
    "OPUS86a":   {"run": 526, "paper_usd_per_side": 10000.0, "size": "$10k a side (paper size)",
                  "note": "MANAGER GO 12-15 (owner flag): sized to the Webull paper account like PICK6 - the #526 champion is $100k "
                          "a side (x2 in 40_nogold = $200k), so the as-if runs at 0.1x; cost stays charged inside the file"},
    "PICK6":     {"run": 511, "paper_usd_per_side": 10000.0, "size": "$10k a side (paper size)",
                  "note": "Webull paper PICK6 trades $10k a side (api/eodrev_exec.py); the #511 champion is $100k a "
                          "side, so the as-if runs at 0.1x",
                  "stale_fix": "re-run python tools/asif_ext_panels.py eodrev"},
    "GLDNIGHT":  {"run": 541, "note": "$100k a trade = the file's pinned notional; cost charged inside the file"},
    # ── board 142 ML legs (11-22, MANAGER GO): the raw leg + a gate block; nothing stored, nothing leaks ──
    # fixed tilts = v12's a-priori sizes (no model); KEEL = the continuous causal walk seeded from 2010 (owner 11-22:
    # behave as live - learn from all earlier trades, keep learning as each closes; paper_gate modes comp / keel).
    "NOISE422_fixed": {"run": 422, "label": "NOISE #422 fixed tilts",
                       "note": "v12 fixed tilts, no model: compression 1.5x, Friday 1.5x, cap 3, 0.5x before FOMC",
                       "gate": {"mode": "comp", "mult": 1.5, "dow": {"4": 1.5},
                                "event": {"mult": 0.5, "cut_hour": 14}}},
    "NOISE382_fixed": {"run": 382, "label": "NOISE #382 fixed tilts",
                       "note": "v12 fixed tilts, no model: compression 1.5x, Friday 1.5x, cap 3, 0.5x before FOMC",
                       "gate": {"mode": "comp", "mult": 1.5, "dow": {"4": 1.5},
                                "event": {"mult": 0.5, "cut_hour": 14}}},
    "NOISE422_keel":  {"run": 422, "label": "NOISE #422 KEEL",
                       "note": "KEEL v12 causal walk from 2010: each trade sized only from trades already closed, keeps learning (owner 11-22)",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    # ML gates whose standalone ROC@30k beats raw (test 111; owner 11-22): causal gate_trades walk seeded from 2010,
    # refit every 25 closed trades - live-like learning, no stored model. ENGU-Q #335 hybrid rf is LEFT OUT: worse than raw.
    "ORB234_gate":    {"run": 234, "label": "ORB #234.x gate", "warm_from": "2010-06-07",
                       "note": "hybrid rf gate at 0.45 (ORB_H's recipe on its own seat), causal refit every 25 trades",
                       "gate": {"mode": "hybrid", "model": "rf", "threshold": 0.45}},
    "ORB314_gate":    {"run": 314, "label": "ORB #314.x gate", "warm_from": "2010-06-07",
                       "note": "hybrid tree gate at 0.45, size x1.2785 (WF drawdown match, 09-27), causal refit every 25 trades",
                       "gate": {"mode": "hybrid", "model": "tree", "threshold": 0.45, "recycle_factor": 1.2785}},
    "NOISE382_keel":  {"run": 382, "label": "NOISE #382.2 KEEL",
                       "note": "the live Webull stack: KEEL v12 causal walk from 2010, keeps learning as trades close (owner 11-22)",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    # board 170 (owner 11-22): ML shadows of the new paper legs, history back to the ledger start
    "NOISE555_keel":  {"run": 555, "label": "NOISE #555.1 keel",
                       "note": "run #555 set 1 (FT 16/1.15/1.75) + KEEL v12 causal walk from 2010, keeps learning as trades close",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    "NOISE545_keel":  {"run": 545, "label": "NOISE #545.1 keel",
                       "note": "run #545 set 1 (KFX 16/1.15/tilt 2.75/Friday 2.0) + KEEL v12 causal walk from 2010, keeps learning",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    # board t123 (owner GO 11-29 'Yes, shadow 562'): run #562 FTL at the cell the last 6 WF folds chose (band_mult_long
    # 0.875); the whole-window crown is 0.75 = #555 itself, so the params are FORCED over the run's champion
    "NOISE562":       {"run": 562, "label": "NOISE #562 FTL", "force_params": True,
                       "params": {"gate_len": 16, "gate_ratio": 1.15, "tilt_mult": 1.75, "band_mult_long": 0.875},
                       "params_from": "board t123: last-6-fold cell (not best_params)",
                       "note": "run #562 FTL 16/1.15/1.75, band_mult_long 0.875, 1 NQ, no ML"},
    "NOISE562_keel":  {"run": 562, "label": "NOISE #562 keel", "force_params": True,
                       "params": {"gate_len": 16, "gate_ratio": 1.15, "tilt_mult": 1.75, "band_mult_long": 0.875},
                       "params_from": "board t123: last-6-fold cell (not best_params)",
                       "note": "run #562 FTL (band_mult_long 0.875) + KEEL v12 causal walk from 2010, same shape as NOISE555_keel",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    # board t124 (owner GO 11-29 'shadow 561 too'): run #561 FTC, params FORCED (reentry_confirm 1, pa_mode peak_age, pa_n 14)
    "NOISE561":       {"run": 561, "label": "NOISE #561 FTC", "force_params": True,
                       "params": {"gate_len": 16, "gate_ratio": 1.15, "tilt_mult": 1.75, "reentry_confirm": 1, "pa_mode": "peak_age", "pa_n": 14},
                       "params_from": "board t124: owner GO 11-29 cell",
                       "note": "run #561 FTC 16/1.15/1.75, reentry_confirm 1, peak_age 14, 1 NQ, no ML"},
    "NOISE561_keel":  {"run": 561, "label": "NOISE #561 keel", "force_params": True,
                       "params": {"gate_len": 16, "gate_ratio": 1.15, "tilt_mult": 1.75, "reentry_confirm": 1, "pa_mode": "peak_age", "pa_n": 14},
                       "params_from": "board t124: owner GO 11-29 cell",
                       "note": "run #561 FTC (reentry_confirm 1, peak_age 14) + KEEL v12 causal walk from 2010, same shape as NOISE555_keel",
                       "warm_from": "2010-06-07",
                       "gate": {"mode": "keel", "version": "v12"}},
    # board 180 / t118 (11-26): DISC #559 open-longs, causal logistic CUT 0.55 (cut + model picked in-sample on #525) - provisional book leg
    "DISC559_cut": {"run": 559, "label": "DISC #559 logistic cut 0.55",
                    "note": "provisional: #559 champion + logistic CUT gate 0.55, causal refit from 2010; gate picked in-sample on #525",
                    "warm_from": "2010-06-07", "ask_stops": True,
                    "gate": {"mode": "cut", "model": "logistic", "threshold": 0.55}},
    "DISC525_hybrid": {"run": 525, "label": "DISC #525 HR logistic",
                       "note": "research, selection in-sample: #525.1 champion (window_min 30) + hybrid logistic gate at 0.55, "
                               "size clip(1+4(p-0.5),0.25,3) / size_norm (mean 1 over pre-09-03 survivors), causal refit every 25 trades from 2010",
                       "warm_from": "2010-06-07", "ask_stops": True,
                       "gate": {"mode": "hybrid", "model": "logistic", "threshold": 0.55, "size_norm": SIZE_NORM_525}},
    # board 177 (owner 11-23): raw champion, no model; run #556 itself graded FAIL (lockbox -$14.7k)
    "ENGUQ556":       {"run": 556, "label": "ENGU-Q #556 champion",
                       "note": "run #556 champion (VS sizing file: 0.25 to 4 NQ by stop distance), no gate; the run graded FAIL - "
                               "record only. 1 % risk not final: its resting limit orders use hindsight"},
    # board 319 (owner 12-20 "your call" -> MANAGER: shadow only): the night-map survivor at run #616's (AV1) champion.
    # Run #615 (AV2) chose wide_k 1.25 / stop_k 0.75 / hold_min 120 - noted, not run. Review rule: prereg
    # hunt1219-nightmap-shadow (6dca7af740a9): entries from 2026-12-21 count; 60 trades or 2027-03-31.
    "NIGHTFADE616":   {"run": 616, "label": "Night fade #616",
                       "note": "run #616 champion: NQ 06:00 ET fade on wide nights (wide 1.0, stop 0.625 x 20-night range, out after "
                               "90 min), 1 NQ, no ML; both validates WEAK - record only. AV2 #615 chose wide 1.25 / stop 0.75 / 120 min"},
    # board 319 (MANAGER 12-20 under the owner's "your call": shadow only): the NO-PICK night fade. All 100 settings of the
    # 1.0 file's grid trade as one blended position, equal risk each (MISC_NIGHTFADE_1_1.py; test NFGRID, prereg cmlhunt1220,
    # re-read at NOISE #422's true size in cmlhunt1220d). No run of its own: market, data source and cost come from run #616.
    # This is the JUDGED row of the review (prereg hunt1219-nightmap-shadow-nopick); NIGHTFADE616 stays beside it as the comparison.
    "NIGHTFADE_nopick": {"run": 616, "strategy": "MISC_NIGHTFADE_1_1.py", "params": {"entry_min": 360},
                         "params_from": "pinned: 06:00 ET; the 100 settings are constants of the file (no run of its own, "
                                        "market and cost from run #616)",
                         "size_is_share": True, "label": "Night fade no-pick",
                         "note": "all 100 settings of the #616 / #615 search grid at once (wide 5 x stop 5 x hold 4), equal risk "
                                 "each: size = the share of the settings in the trade (0.2 to 1 NQ), exit = their blend, stop = "
                                 "their average stop; no setting picked, no ML - record only"},
}
SOURCE_MAP = {   # a run doc's source_name -> (session, registry source)
    "rth - no-adj": ("rth", "db_noadj_rth"), "eth - no-adj": ("eth", "db_noadj_eth"),
    "rth - back-adjusted": ("rth", "db_adj_rth"), "eth - back-adjusted": ("eth", "db_adj_eth"),
    "eth - forward-adjusted": ("eth", "db_fadj_eth"), "rth - forward-adjusted": ("rth", "db_fadj_rth"),
    "(alpaca rth)": ("rth", "alpaca_split_rth"),
}
MULT = {"NQ": 20.0, "ES": 50.0, "YM": 5.0, "RTY": 50.0, "ZN": 1000.0, "MNQ": 2.0, "MES": 5.0}
STOCKS = {"SPY", "QQQ", "GLD", "IWM", "DIA"}


def _now_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, default=str)
    os.replace(tmp, p)


def _db():
    import firebase_admin
    from firebase_admin import credentials, firestore
    cred = os.path.join(SHARED, "serviceAccount.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(cred))
    return firestore.client()


# ── run docs ─────────────────────────────────────────────────────────────────────────────────────────────
_EXTRA = None


def run_doc(rid, allow_fetch=True):
    """The run's doc (strategy, source_name, cost_pts, multiplier, champion) from the local caches, else Firestore once."""
    global _EXTRA
    for d in (RUNS_CACHE, LUCK_CACHE):
        p = os.path.join(d, "%d.json" % rid)
        if os.path.exists(p):
            doc = _load_json(p)
            if isinstance(doc, dict) and doc.get("strategy"):
                return doc
    if _EXTRA is None:
        _EXTRA = _load_json(EXTRA_CACHE, {}) or {}
    doc = _EXTRA.get(str(rid))
    if isinstance(doc, dict) and doc.get("strategy"):
        return doc
    if not allow_fetch:
        return None
    sys.path.insert(0, ENGINE_ROOT)
    import tools.runboard_watch as rw   # noqa: E402  (UID, real_client, run_ref)
    snap = rw.run_ref(rw.real_client(), rid).get(field_paths=[
        "id", "strategy", "scope", "best_params", "instrument", "timeframe", "session", "source_name", "cost_pts",
        "multiplier", "date_from", "date_to", "validate.champion"])
    doc = snap.to_dict() if getattr(snap, "exists", False) else None
    _EXTRA[str(rid)] = doc
    _write_json(EXTRA_CACHE, _EXTRA)
    return doc


def _session_source(doc):
    sn = str(doc.get("source_name") or "").lower()
    for k, v in SOURCE_MAP.items():
        if k in sn:
            return v
    return (str(doc.get("session") or "rth").lower(), None)


def leg_spec(leg_id, book_leg):
    """{strategy, params, instrument, timeframe, session, source, cost_pts, mult, weight, run} or raise ValueError(why)."""
    s = LEG_SPECS.get(leg_id)
    if not s:
        raise ValueError("no replay spec for this leg yet (add it to LEG_SPECS in tools/book_asif_series.py)")
    prun = int(s.get("params_run") or s["run"])
    doc = run_doc(prun)
    if not doc:
        raise ValueError("run #%d doc not found" % prun)
    champ = ((doc.get("validate") or {}).get("champion")) or doc.get("best_params") or {}
    if not isinstance(champ, dict):
        champ = {}
    if s.get("strategy"):
        # a file with no run of its own (the no-pick night fade): the named run gives the market, the data source and the
        # cost; the values are the ones pinned here and nothing of that run's champion is carried over
        champ, params_from = dict(s.get("params") or {}), s.get("params_from") or "pinned in LEG_SPECS (no run of its own)"
    elif s.get("force_params") and s.get("params"):
        champ, params_from = dict(champ, **s["params"]), s.get("params_from") or "forced in LEG_SPECS"
    elif champ:
        params_from = "champion of run #%d" % prun
    elif s.get("params"):
        champ, params_from = dict(s["params"]), s.get("params_from") or "pinned in LEG_SPECS"
    else:
        params_from = "strategy defaults (the run stored no champion)"
    inst = str(doc.get("instrument") or "").upper()
    sess, src = _session_source(doc)
    src = s.get("source") or src            # the same bars on real contract prices (#572 ran on the back-adjusted file)
    mult = doc.get("multiplier")
    try:
        mult = float(mult) if mult and float(mult) > 0 else None
    except (TypeError, ValueError):
        mult = None
    if mult is None:
        mult = MULT.get(inst, 1.0)
    weight = float(s["weight"]) if "weight" in s else size_weight((book_leg or {}).get("size"), s, champ)
    spec = {"run": s["run"], "params_run": prun, "strategy": s.get("strategy") or doc["strategy"], "params": dict(champ),
            "instrument": inst, "timeframe": doc.get("timeframe") or "5m", "session": sess, "source": src,
            "cost_pts": float(doc.get("cost_pts") or 0), "mult": mult, "weight": weight,
            "params_from": params_from, "note": s.get("note", ""), "size": s.get("size") or "",
            "stale_fix": s.get("stale_fix", "")}
    if s.get("gate"):
        spec["gate"] = dict(s["gate"])
    if s.get("size_is_share"):   # the file's per-trade size = the share of its settings in the trade (see trade_rows)
        spec["size_is_share"] = True
    if s.get("ask_stops"):       # the file hands out each trade's stop only when asked (return_levels), not in field 6
        spec["ask_stops"] = True
    if s.get("warm_from"):       # KEEL legs: the pre-freeze state is built on the leg's whole trade history
        spec["warm_from"] = s["warm_from"]
    if s.get("late"):            # trades a repair added after the fact: marked in the rows
        spec["late"] = dict(s["late"])
    if leg_id in _PANEL_EXT:
        spec["panel_ext"] = panel_ext_info(*_PANEL_EXT[leg_id])
    spec["pnl_units"] = strategy_pnl_units(spec["strategy"])
    bad = unit_check(spec, spec["pnl_units"])
    if bad:
        raise ValueError("cost / mult do not fit the strategy's P&L units (%s): %s" % (spec["pnl_units"], bad))
    ml = ml_guard(leg_id, spec, doc)            # raises ValueError("ML leak guard: ...") on a refused model
    if ml:
        spec["ml"] = ml
    return spec


def panel_ext_info(env, path):
    """{env, path, sha12, end} of a side-panel leg's as-if extension panel; {} when the file is not on this machine
    (the leg then runs on the pinned panel alone and stops at its end, as before)."""
    if not os.path.exists(path):
        return {}
    import numpy as np
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()[:12]
    with np.load(path, allow_pickle=False) as z:
        end = str(int(z["dates"][-1]))
    return {"env": env, "path": path, "sha12": sha, "end": "%s-%s-%s" % (end[:4], end[4:6], end[6:])}


def side_file_end(spec):
    """YYYY-MM-DD of the last day in the strategy's own pinned side file (its PANEL_PATH constant) when no newer panel is
    handed to it, else None. 12-24: DEFROT #518's file ended 2026-06-30, so the leg made no trade after it while the page
    said its data ran to December."""
    import ast
    import re
    if (spec.get("panel_ext") or {}).get("path"):        # a newer panel is in use: its own end counts (build_leg)
        return None
    p = _strategy_path(spec.get("strategy"))
    if not p:
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        m = re.search(r"^PANEL_PATH\s*=\s*(r?[\"'].+?[\"'])\s*(?:#.*)?$", f.read(), re.M)
    if not m:
        return None
    try:                                                 # an unreadable side file must never stop the build of the other legs
        path = ast.literal_eval(m.group(1))
        if not os.path.exists(path):
            return None
        import numpy as np
        with np.load(path, allow_pickle=False) as z:
            end = str(int(z["dates"][-1]))
        return "%s-%s-%s" % (end[:4], end[4:6], end[6:])
    except Exception:
        return None


def side_end_fields(spec, data_end):
    """data_end (and own_end) for a leg that reads only its pinned side file. own_end = by design there is no newer file, so
    stale_alarm stays quiet. A leg that should have a newer panel (spec holds "panel_ext", {} when that file is missing) gets
    the true data_end but no own_end: its missing panel must alarm."""
    side = side_file_end(spec)
    if not side or side >= data_end[:10]:
        return {}
    return {"data_end": side} if "panel_ext" in spec else {"data_end": side, "own_end": side}


# ── the ML leak guard (see ML_LEGS) ──────────────────────────────────────────────────────────────────────
def _strategy_path(strategy):
    for root in (HERE, SHARED):
        p = os.path.join(root, "augur_strategies", os.path.basename(str(strategy)))
        if os.path.exists(p):
            return p
    return None


def strategy_ml_markers(strategy):
    """The file's ML module constants (MODEL_PATH, MODEL_SHA256, TRAINED_THROUGH, ML, USES_MODEL) read from its
    source text as literals - the file is never imported for this."""
    import ast
    import re
    p = _strategy_path(strategy)
    if not p:
        return {}
    with open(p, encoding="utf-8", errors="replace") as f:
        src = f.read()
    out = {}
    for m in re.finditer(r"^(MODEL_PATH|MODEL_SHA256|TRAINED_THROUGH|ML|USES_MODEL)\s*=\s*(.+?)\s*(?:#.*)?$", src, re.M):
        try:
            out[m.group(1)] = ast.literal_eval(m.group(2))
        except Exception:
            out[m.group(1)] = m.group(2)
    return out


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sidecar_trained_through(path):
    """trained_through from a JSON sidecar next to the model (<path>.json or <stem>.meta.json); the pickle itself is
    never unpickled to read it."""
    stem = os.path.splitext(path)[0]
    for side in (path + ".json", stem + ".meta.json", stem + ".json"):
        d = _load_json(side)
        if isinstance(d, dict) and d.get("trained_through"):
            return str(d["trained_through"])
    return None


def ml_guard(leg_id, spec, doc, registry=None):
    """None for a leg with no trained model; else {model_path, sha12, trained_through, from} for a model that passes
    the leak guard; raises ValueError('ML leak guard: ...') when the series must be refused (see ML_LEGS)."""
    reg = (ML_LEGS if registry is None else registry).get(leg_id) or {}
    doc = doc or {}
    mk = strategy_ml_markers(spec.get("strategy"))
    flagged = bool(reg or doc.get("model_path") or doc.get("model_sha256") or mk.get("MODEL_PATH")
                   or mk.get("ML") is True or mk.get("USES_MODEL") is True)
    if not flagged:
        return None
    run = spec.get("params_run") or spec.get("run")

    def first(*pairs):
        for v, where in pairs:
            if v:
                return str(v), where
        return None, None
    path, path_from = first((doc.get("model_path"), "run #%s doc" % run), (reg.get("model_path"), "ML_LEGS"),
                            (mk.get("MODEL_PATH"), "the strategy file"))
    pin, pin_from = first((doc.get("model_sha256"), "run #%s doc" % run), (reg.get("sha256"), "ML_LEGS"),
                          (mk.get("MODEL_SHA256"), "the strategy file"))
    if not path:
        raise ValueError("ML leak guard: the strategy uses a trained model but no model file is named (run doc "
                         "model_path, ML_LEGS or the file's MODEL_PATH)")
    if not pin or len(pin) < 12:
        raise ValueError("ML leak guard: model %s is not pinned to run #%s (no model_sha256 on the run doc, in "
                         "ML_LEGS or in the file) - cannot prove the replay uses the run's own model"
                         % (os.path.basename(path), run))
    if not os.path.exists(path):
        raise ValueError("ML leak guard: pinned model %s is not on this machine" % path)
    sha = _sha256_file(path)
    if not sha.startswith(pin.lower()):
        raise ValueError("ML leak guard: model %s hashes %s, run #%s pins %s - not the run's model"
                         % (os.path.basename(path), sha[:12], run, pin[:12]))
    tt, tt_from = first((doc.get("model_trained_through") or doc.get("trained_through"), "run #%s doc" % run),
                        (reg.get("trained_through"), "ML_LEGS"), (mk.get("TRAINED_THROUGH"), "the strategy file"),
                        (_sidecar_trained_through(path), "the model's sidecar json"))
    if not tt:
        raise ValueError("ML leak guard: the training end of model %s is unknown - refused (an unknown end may "
                         "overlap the as-if window from %s)" % (os.path.basename(path), WINDOW_FROM))
    if str(tt)[:10] >= WINDOW_FROM:
        raise ValueError("ML leak guard: model %s was trained through %s, on or after the as-if window start %s - "
                         "its as-if line would be in-sample" % (os.path.basename(path), str(tt)[:10], WINDOW_FROM))
    return {"model_path": path, "sha12": sha[:12], "trained_through": str(tt)[:10],
            "from": "path: %s; pin: %s; training end: %s" % (path_from, pin_from, tt_from)}


def strategy_pnl_units(strategy):
    """The file's PNL_UNITS constant ("points" when absent) read from its source text, None if no file."""
    import re
    for root in (HERE, SHARED):
        p = os.path.join(root, "augur_strategies", os.path.basename(str(strategy)))
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                m = re.search(r"""^PNL_UNITS\s*=\s*["']([A-Za-z]+)["']""", f.read(), re.M)
            return m.group(1).lower() if m else "points"
    return None


def unit_check(spec, units):
    """'' when cost_pts / mult fit how the strategy reports P&L, else what is wrong."""
    if units is None:
        return "strategy file not found"
    bad = []
    if units == "usd":
        if spec["cost_pts"] != 0:
            bad.append("job cost_pts %s on a dollars file (it charges its own cost; must be 0)" % spec["cost_pts"])
        if spec["mult"] != 1.0:
            bad.append("mult %s on a dollars file (must be 1)" % spec["mult"])
        return "; ".join(bad)
    if not spec["cost_pts"] > 0:
        bad.append("cost_pts 0 on a points file (no cost charged)")
    want = MULT.get(spec["instrument"])
    if want is not None and spec["mult"] != want:
        bad.append("mult %s on a points %s file (the contract is %s)" % (spec["mult"], spec["instrument"], want))
    return "; ".join(bad)


def size_weight(book_size, s, params):
    """The weight the book row's size implies: 'x N' / 'N ES' -> N, 'half' -> 0.5, a paper dollars size -> it over
    the file's notional; anything else (1 NQ; up to 2 NQ = per-tuple contracts; $100k = the pinned notional) -> 1."""
    import re
    if s.get("paper_usd_per_side"):
        return float(s["paper_usd_per_side"]) / float((params or {}).get("notional") or 100000)
    t = str(book_size or "").lower()
    if "half" in t:
        return 0.5
    m = re.search(r"\bx\s*(\d+(?:\.\d+)?)\b", t) or re.search(r"^\s*(\d+(?:\.\d+)?)\s*(?:es|ym|rty)\b", t)
    return float(m.group(1)) if m else 1.0


def leg_kind(book_leg, spec=None):
    ins = str((book_leg or {}).get("instrument") or (spec or {}).get("instrument") or "").upper()
    if "STOCK" in ins or "ETF" in ins or ins in STOCKS or (spec and spec.get("instrument") in STOCKS):
        return "stock"
    return "futures"


# ── QQQ conversion for WEBULL PAPER (owner 11-21: "the configs, while tested on EL with NQ futures, should be webull/QQQ
# compatible", v91.74) ──────────────────────────────────────────────────────────────────────────────────────────────
# The Webull box (api/qqq_exec.py) trades QQQ SHARES, never contracts. Its sizing rule is size_mode "fixed" (the default,
# api/qqq_exec.py:328; the else branch of _open_lot, ~:9530): a lot is cfg["shares"][exec_leg] shares (DEFAULT_CONFIG
# :279 = 5 each; the box's config.json, C:/EdgeLog/qqq_exec/config.json, sets ORB / ENGUQ / NOISE = 10), one lot per
# signal whatever the NQ quantity. Every fill pays slippage_per_share (:323, $0.01) against us on entry AND exit
# (_apply_slippage, :8679). Its old NinjaTrader mirror priced QQQ as NQ / (NQ:QQQ ratio calibrated each day, :7617).
# So one NQ trade, as the box would have traded it:
#     QQQ $ = gross NQ points x (QQQ close / NQ close on the entry day) x shares - 2 x slippage x shares
# gross = the replay's net points + the run's cost_pts (the NQ cost is not a QQQ cost; Webull charges no commission,
# the SEC / TAF sell fees are under a cent at this size, docs/WEBULL_LIVE_RUNBOOK.md section 5). The box trades no SPY,
# so an ES leg maps to QQQ through the QQQ-on-ES daily beta (SPY daily as a fallback): gross ES points / ES close x beta x QQQ close x shares.
# A leg the box does not trade is sized like the box's 1-NQ lot (its ORB / NOISE / ENGUQ share count) x the book weight.
# Stock legs (PICK6, GLDNIGHT, OPUS86a) are already dollars at paper size and stay as they are.
QQQ_EXEC_CFG = r"C:\EdgeLog\qqq_exec\config.json"
EXEC_DEFAULT_SHARES = {"ORB": 5, "ENGUQ": 5, "NOISE": 5}      # api/qqq_exec.py DEFAULT_CONFIG["shares"]
EXEC_DEFAULT_SLIP = 0.01                                       # api/qqq_exec.py DEFAULT_CONFIG["slippage_per_share"]
EXEC_DEFAULT_MAX = 10                                          # api/qqq_exec.py DEFAULT_CONFIG["max_shares_per_leg"]
QQQ_DAILY_FILES = (   # priority order; a 5m file gives the close of each ET day's last RTH bar
    (r"C:\EdgeLog\qqq_bars\QQQ_ext_alpaca_5m.csv", "5m"),
    (r"C:\EdgeLog\ohlc\QQQ_5m.csv", "5m"),
    (r"C:\EdgeLog\alpaca_cache\etf_daily\QQQ_1Day_raw.csv", "1d"),
)
SPY_DAILY = r"C:\EdgeLog\alpaca_cache\etf_daily\SPY_1Day_raw.csv"
QQQ_DAILY_RAW = r"C:\EdgeLog\alpaca_cache\etf_daily\QQQ_1Day_raw.csv"
BETA_DAYS = 252


def exec_leg_for(leg_id):
    """The box's exec leg a book leg rides on (the ENGINE_LEG_MAP families), None when the box does not trade it."""
    u = str(leg_id or "").upper()
    for fam in ("ORB", "ENGUQ", "NOISE"):
        if u.startswith(fam):
            return fam
    return None


def exec_sizing(cfg_path=QQQ_EXEC_CFG):
    """{shares: {leg: n}, slip, src}: the box executor's fixed share table and slippage, its config over code defaults."""
    shares, slip, src = dict(EXEC_DEFAULT_SHARES), EXEC_DEFAULT_SLIP, "api/qqq_exec.py DEFAULT_CONFIG"
    mx = EXEC_DEFAULT_MAX
    cfg = _load_json(cfg_path) if cfg_path else None
    if isinstance(cfg, dict):
        for k, v in (cfg.get("shares") or {}).items():
            try:
                shares[k] = int(v)
            except (TypeError, ValueError):
                pass
        if cfg.get("slippage_per_share") is not None:
            slip = float(cfg["slippage_per_share"])
        try:
            mx = int(cfg.get("max_shares_per_leg", mx) or 0)
        except (TypeError, ValueError):
            pass
        src = "qqq_exec/config.json over api/qqq_exec.py DEFAULT_CONFIG"
    return {"shares": shares, "slip": slip, "src": src, "max": mx}


def box_sized_shares(base, size, cap):
    """The box's PAPER lot for a signal carrying a per-trade size (api/qqq_exec.py _open_lot, size_mode "fixed"):
    size 1 -> the base lot; else max(1, round(base x size)) (_sized_shares), CLAMPED to max_shares_per_leg (the
    SIZED branch clamps, it does not refuse). Returns (shares, clamped?)."""
    base = int(base)
    if base <= 0:
        return 0, False
    s = float(size)
    if abs(s - 1.0) < 1e-12:
        return base, False
    want = max(1, int(round(base * s)))
    if cap and want > cap:
        return int(cap), True
    return want, False


def qqq_shares(leg_id, weight, sizing):
    """(shares a 1-contract trade, how): the box's lot for its own legs, else the box's 1-NQ lot x the book weight."""
    fam = exec_leg_for(leg_id)
    if fam and fam in sizing["shares"]:
        return int(sizing["shares"][fam]), "the box's %s lot" % fam
    lots = sorted(int(sizing["shares"][k]) for k in ("ORB", "NOISE", "ENGUQ") if k in sizing["shares"])
    base = lots[len(lots) // 2] if lots else 10
    w = float(weight or 1)
    return int(round(base * w)), "not on the box: the box's 1-NQ lot (%d sh) x %g" % (base, w)


def qqq_trade_usd(gross_pts, ref_px, qqq_px, shares, slip, beta=1.0):
    """One trade in QQQ dollars: gross points x (QQQ / ref close) x beta x shares - slippage on both sides x shares."""
    return float(gross_pts) * (float(qqq_px) / float(ref_px)) * float(beta) * shares - 2.0 * float(slip) * shares


def _daily_close_csv(path, kind):
    """{YYYY-MM-DD: close} from a daily csv (date,...,close) or a 5m csv (epoch time: last bar starting 09:30-15:55 ET)."""
    import csv
    out = {}
    if not os.path.exists(path):
        return out
    try:
        from zoneinfo import ZoneInfo
        ny = ZoneInfo("America/New_York")
    except Exception:
        ny = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            try:
                c = float(row.get("close") or "nan")
                if not c > 0:
                    continue
                if kind == "1d":
                    out[str(row["date"])[:10]] = c
                    continue
                t = float(row["time"])
                if t < 1.0e9 or ny is None:
                    continue
                x = dt.datetime.fromtimestamp(t, ny)
                if not (dt.time(9, 30) <= x.time() < dt.time(16, 0)):
                    continue
                out[x.date().isoformat()] = c          # time-ordered rows: the day's last RTH bar wins
            except Exception:
                continue
    return out


def _beta(y, x, days=BETA_DAYS):
    """OLS beta of y's daily returns on x's over their last `days` shared days (None if under 20)."""
    ds = sorted(set(y) & set(x))[-(days + 1):]
    ry = [y[ds[i]] / y[ds[i - 1]] - 1 for i in range(1, len(ds))]
    rx = [x[ds[i]] / x[ds[i - 1]] - 1 for i in range(1, len(ds))]
    if len(rx) < 20:
        return None
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    vx = sum((a - mx) ** 2 for a in rx)
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / vx if vx else None


def _et_days(index):
    import pandas as pd
    di = pd.DatetimeIndex(index)
    if di.tz is not None:
        di = di.tz_convert("America/New_York").tz_localize(None)
    return list(di.normalize().strftime("%Y-%m-%d"))


_QREFS = None


def qqq_refs():
    """{qqq, NQ, ES: {day: close}, beta_es, beta_src, sizing} - built once a run."""
    global _QREFS
    if _QREFS is not None:
        return _QREFS
    qqq = {}
    for path, kind in reversed(QQQ_DAILY_FILES):    # lowest priority first, so the better file overwrites
        qqq.update(_daily_close_csv(path, kind))
    refs = {"qqq": qqq, "sizing": exec_sizing()}
    from augur_engine.data import find_master, load_master_arrays
    start = (dt.date.fromisoformat(WINDOW_FROM) - dt.timedelta(days=WARM_DAYS + 10)).isoformat()
    for inst in ("NQ", "ES"):
        m = find_master(inst, "5m", "rth", "db_noadj_rth") or find_master(inst, "5m", "rth", None)
        d = {}
        if m is not None:
            arr = load_master_arrays(m, date_from=start)
            for day, c in zip(_et_days(arr["index"]), arr["close"]):
                d[day] = float(c)                     # the day's last RTH bar wins
        refs[inst] = d
    # the beta that maps an ES leg to QQQ: QQQ's daily returns on ES's (the ES RTH master's last bar each day), the last
    # BETA_DAYS shared days - the same closes the conversion uses, so it covers the as-if window; SPY as the fallback
    b, both, what = _beta(qqq, refs["ES"]), sorted(set(qqq) & set(refs["ES"])), "ES RTH no-adj"
    if not b:
        spy, qd = _daily_close_csv(SPY_DAILY, "1d"), _daily_close_csv(QQQ_DAILY_RAW, "1d")
        b, both, what = _beta(qd, spy), sorted(set(qd) & set(spy)), "SPY, Alpaca raw"
    refs["beta_es"] = round(b, 3) if b else None
    refs["beta_src"] = "QQQ on %s daily returns, %d days to %s" % (what, min(BETA_DAYS, max(len(both) - 1, 0)),
                                                                   both[-1] if both else "?")
    _QREFS = refs
    return refs


def _on_or_before(dmap, day, keys_sorted):
    import bisect
    if day in dmap:
        return dmap[day]
    i = bisect.bisect_right(keys_sorted, day) - 1
    return dmap[keys_sorted[i]] if i >= 0 else None


def size_cost_units(spec, units, cost, prm):
    """The cost a size-folding file used in its fold, in the file's P&L units: its _COST_PTS constant (NOISE CT304 /
    CT304H = 0.533, the run's cost) when the file has one, else the run's cost (points) or the file's cost x
    point_value (dollars)."""
    import re
    p = _strategy_path(spec.get("strategy")) if spec.get("strategy") else None
    if p:
        with open(p, encoding="utf-8", errors="replace") as f:
            m = re.search(r"^_COST_PTS\s*=\s*([0-9.]+)", f.read(), re.M)
        if m:
            c = float(m.group(1))
            return c * float(prm.get("point_value") or 1) if units == "usd" else c
    return float(cost) * float(prm.get("point_value") or 1) if units == "usd" else float(cost)


def qqq_block(spec, st, refs=None, per_trade=None):
    """The leg's as-if in QQQ dollars as the Webull box would have traded it: {d, p, n, net, trades, shares, rule, ...};
    {reason} when it cannot be converted; {same: True, rule} for a stock leg (already dollars)."""
    import numpy as np
    inst, leg_id = spec["instrument"], spec.get("_leg_id")
    if inst in STOCKS or leg_kind({}, spec) == "stock" or (inst not in MULT and spec.get("pnl_units") == "usd"):
        return {"same": True, "rule": "stock leg: already dollars at paper size, unchanged on Webull"}
    if inst not in ("NQ", "ES", "MNQ", "MES"):
        return {"reason": "no QQQ map for %s (the box trades QQQ only; NQ and ES legs convert)" % inst}
    refs = refs or qqq_refs()
    sz = refs["sizing"]
    root = "NQ" if inst in ("NQ", "MNQ") else "ES"
    beta = 1.0
    if root == "ES":
        beta = refs.get("beta_es")
        if not beta:
            return {"reason": "no QQQ-on-ES beta (the QQQ / ES daily closes are missing)"}
    units = spec.get("pnl_units") or "points"
    prm = spec.get("params") or {}
    if units == "usd":
        pv = float(prm.get("point_value") or 0)
        if not pv:
            return {"reason": "a dollars file with no point_value: its points cannot be recovered"}
        cost = float(prm.get("cost_pts") or 0)
        to_pts = lambda x: float(x) / pv + cost          # noqa: E731
    else:
        cost = float(spec.get("cost_pts") or 0)
        to_pts = lambda x: float(x) + cost               # noqa: E731
    per, how = qqq_shares(leg_id, spec.get("weight"), sz)
    q, r = refs["qqq"], refs[root]
    if not q or not r:
        return {"reason": "no %s daily closes for the QQQ ratio" % ("QQQ" if not q else root)}
    qk, rk = sorted(q), sorted(r)
    sess_idx, last, days_idx = st.get("sess_idx"), st.get("last"), st.get("days_idx")

    def dayf(i):
        return str(np.datetime_as_string(sess_idx[i], unit="D")) if sess_idx is not None else str(days_idx[i])

    # PER-TRADE SIZE (11-21 asifml). Two sources, multiplied: the gate's size (`sized`, 1.0 ungated) and the file's
    # own size (st["file_sizes"], NOISE CT304 / CT304H tilt: run_backtest's trade_sizes). The file FOLDS its size into
    # t[2] as s x raw - (s - 1) x its cost, the engine then charges its cost once, so one contract's raw move is
    # (t[2] + (s - 1) x file cost + engine cost) / s (= t[2] / s + cost when the two costs agree, NOISE CT304 / CT304H);
    # the box trades that per share and carries the size in its share count.
    fsz = st.get("file_sizes") or {}
    fcost = size_cost_units(spec, units, cost, prm)
    ecost = float(spec.get("cost_pts") or 0)           # the engine's own cost, charged once a trade (0 on a $ file)
    cap = int(sz.get("max") or 0)
    days, lb_usd, lb_n, miss, seen, n_sized, n_clamp = {}, 0.0, 0, 0, set(), 0, 0
    for t, size in st.get("sized") or []:
        ei, xi = min(int(t[0]), last), min(int(t[1]), last)
        ed = dayf(ei)
        qp, rp = _on_or_before(q, ed, qk), _on_or_before(r, ed, rk)
        if not qp or not rp:
            miss += 1
            continue
        fs = float(fsz.get(id(t), 1.0) or 1.0)
        tot = float(size) * fs
        n, clamped = box_sized_shares(per, tot, cap)
        if n <= 0:
            continue
        one = (float(t[2]) + (fs - 1.0) * fcost + ecost) / fs - ecost if fs != 1.0 else float(t[2])
        usd = qqq_trade_usd(to_pts(one), rp, qp, n, sz["slip"], beta)
        if per_trade is not None:
            # k = QQQ $ per share for ONE point of the leg's instrument at the ENTRY-day close ratio (x beta on ES): the
            # risk conversion uses this, never the trade's own result (sweep 4, item 2: no look-ahead)
            per_trade[id(t)] = {"sh": int(n), "usd": round(usd, 2), "_k": (float(qp) / float(rp)) * float(beta)}
        if xi >= last:
            lb_usd += usd
            lb_n += 1
            continue
        d = dayf(xi)
        if d < WINDOW_FROM:
            continue
        seen.add(n)
        n_sized += int(abs(tot - 1.0) > 1e-12)
        n_clamp += int(clamped)
        a = days.setdefault(d, [0.0, 0])
        a[0] += usd
        a[1] += 1
    ds = sorted(days)
    ratio = ("x (QQQ close / NQ close on the entry day)" if root == "NQ"
             else "/ ES close on the entry day x beta %.3f (%s) x QQQ close" % (beta, refs.get("beta_src")))
    rule = ("QQQ $ = gross %s points (net + %s cost %g pts) %s x %d sh - 2 x $%g slippage x sh. Shares: %s (%s). "
            "No Webull commission; SEC / TAF under a cent at this size." % (
                inst, "the file's" if units == "usd" else "the run's", cost, ratio, per, sz["slip"], how, sz["src"]))
    out = {"d": ds, "p": [round(days[x][0], 2) for x in ds], "n": [int(days[x][1]) for x in ds],
           "net": round(sum(days[x][0] for x in ds), 2), "trades": int(sum(days[x][1] for x in ds)),
           "shares": per, "rule": rule, "exec_leg": exec_leg_for(leg_id),
           "via": "QQQ-on-ES beta" if root == "ES" else "QQQ/NQ ratio", "qqq_data_end": qk[-1],
           "last_bar_usd": round(lb_usd, 2), "last_bar_n": lb_n}
    if root == "ES":
        out["beta"] = beta
    if len(seen) > 1:
        out["shares_range"] = [min(seen), max(seen)]
    if n_sized:
        out["sized"] = ("%d trade(s) carry a per-trade size: the box lot x size (round, min 1)%s; points per contract "
                        "unfolded from the file's size at %g cost" % (
                            n_sized, ", %d clamped to max_shares_per_leg %d" % (n_clamp, cap) if n_clamp else "",
                            fcost))
    if miss:
        out["skipped"] = "%d trade(s) with no QQQ or %s close on or before the entry day" % (miss, root)
    return out


# ── one leg ──────────────────────────────────────────────────────────────────────────────────────────────
def master_end(spec):
    from augur_engine.data import find_master
    m = find_master(spec["instrument"], spec["timeframe"], spec["session"], spec["source"])
    if m is None and spec["source"]:
        m = find_master(spec["instrument"], spec["timeframe"], spec["session"], None)
    if m is None:
        return None, None
    return m, str(m.get("date_to") or "")


def simulate(spec, date_to=None):
    """Closed trades by New York session day from WINDOW_FROM: (days {d: [usd, n]}, info)."""
    import numpy as np
    from augur_engine.book import _leg_trades
    warm = spec.get("warm_from") or (dt.date.fromisoformat(WINDOW_FROM) - dt.timedelta(days=WARM_DAYS)).isoformat()
    leg = {k: spec[k] for k in ("strategy", "params", "instrument", "timeframe", "session", "source", "cost_pts",
                                "mult", "weight")}
    if spec.get("gate"):
        leg["gate"] = spec["gate"]
    if spec.get("ask_stops"):
        leg["params"] = dict(leg["params"] or {}, return_levels=True)   # logging only: same trades, plus a stop row each
    with leg_env(spec):                                 # panel / model env vars: this leg's replay only
        _out, info = _leg_trades(leg, warm, date_to, keep_state=True)
    st = info.get("_state") or {}
    st["signal_method"] = (info.get("roll_stamp") or {}).get("signal_method")
    sess_idx, last = st.get("sess_idx"), st.get("last")
    fsz = st.get("file_sizes") or {}
    days, last_bar_usd, last_bar_n, n_sized = {}, 0.0, 0, 0
    entries = set()
    for t, size in st.get("sized") or []:
        i = min(int(t[1]), last)
        # size = the gate's per-trade size (1.0 ungated); a file's own size (NOISE tilt) is already folded into t[2]
        usd = float(t[2]) * float(st["mult"]) * float(st["weight"]) * float(size)
        if i >= last:                       # exits on the master's last bar: may still be open
            last_bar_usd += usd
            last_bar_n += 1
            continue
        d = str(np.datetime_as_string(sess_idx[i], unit="D")) if sess_idx is not None else str(st["days_idx"][i])
        if d < WINDOW_FROM:
            continue
        n_sized += int(abs(float(size) * float(fsz.get(id(t), 1.0) or 1.0) - 1.0) > 1e-12)
        a = days.setdefault(d, [0.0, 0])
        a[0] += usd
        a[1] += 1
        entries.add(int(t[0]))              # one trade = one entry bar; partial exits of it share the entry (count-trades rule)
    last_day = None
    try:
        last_day = str(np.datetime_as_string(sess_idx[last], unit="D")) if sess_idx is not None else None
    except Exception:
        pass
    pq = {}
    try:
        qb = qqq_block(spec, st, per_trade=pq)
    except Exception as e:
        qb = {"reason": "QQQ conversion failed: %s: %s" % (type(e).__name__, str(e)[:200])}
    out = {"master": info.get("master"), "last_bar_usd": round(last_bar_usd, 2), "last_bar_n": last_bar_n,
           "data_end": last_day, "qqq": qb, "last_bar_at": bar_end(st.get("index"), last, spec.get("timeframe"))}
    try:
        out["tr"] = mark_late(trade_rows(spec, st, pq), spec.get("late"))
    except Exception as e:                   # a reporting extra must never fail the series
        out["tr_error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
    if n_sized:
        out["sized"] = ("%d trade(s) carry a per-trade size (%s); applied" % (
            n_sized, "the file's own size, folded into its P&L" if fsz else "the gate's size multiplier"))
    if info.get("gate"):
        out["gate"] = info["gate"]
    out["n_trades"] = len(entries)
    return days, out


def mark_late(rows, late):
    """rows entered at `at` (New York) up to and including day `to` get late = 1: worked out afterwards (board 445)."""
    for r in rows if late else []:
        if r["et"][11:16] == late["at"] and r["et"][:10] <= late["to"]:
            r["late"] = 1
    return rows


def bar_end(idx, i, timeframe):
    """board 451: when bar i ENDED, New York time with offset ("2026-12-30T10:50:00-05:00"), or None when that is not known"""
    import pandas as pd
    m = re.fullmatch(r"(\d+)m", str(timeframe or ""))
    if idx is None or i is None or not m:
        return None
    try:
        t = pd.Timestamp(idx[i])
        t = t.tz_localize("America/New_York") if t.tzinfo is None else t.tz_convert("America/New_York")
        return (t + pd.Timedelta(minutes=int(m.group(1)))).isoformat(timespec="seconds")
    except Exception:
        return None


def _ts(idx, i):
    import pandas as pd
    t = pd.Timestamp(idx[i])
    if t.tzinfo is not None:
        t = t.tz_convert("America/New_York")
    return t.strftime("%Y-%m-%dT%H:%M")


def stop_factors(spec, st):
    """12-23 (run #304's stops): the engine shows a percent-logic file ratio-adjusted prices and puts the trade's entry
    and points back on raw prices, but not its field 6 (|entry - stop|). -> per-bar factors to divide field 6 by, or None
    when the file saw unscaled distances (raw and difference-adjusted signals). Raises when a ratio leg has no factors:
    its stops must then not be shown."""
    if st.get("signal_method") != "ratio":
        return None
    from augur_engine import rolls
    root = rolls.roll_root(spec.get("instrument"))
    if root is None or st.get("close") is None:
        raise ValueError("ratio-adjusted leg without a contract root or closes")
    t = rolls.epoch_seconds(st["index"])
    return rolls.ratio_factors(t, st["close"], root, rolls.tf_seconds_of({"timeframe": spec.get("timeframe")}, t))[1]


def trade_rows(spec, st, pq=None):
    """Board 147 (11-22): every as-if trade of the leg from WINDOW_FROM, one row each, for the ledger trade table.
    Fields: et / xt = entry / exit bar time (New York, minute), d = exit NY session day, side ("long" / "short"),
    ep = entry price, xp = exit price (reconstructed: entry +/- the gross points a contract moved; null when the file
    reports dollars), size = contracts (gate size x the file's own size), pnl = $ at the leg's book size (what the daily
    series sums), open = true when it exits on the master's last bar (may still be open), stop = the entry stop when the file logs one (field 6; board 202), else null, risk_pts / risk_usd / risk_src = the worst-loss risk unit (per contract; owner 11-30 board 202), q = {sh, usd, risk_usd} the QQQ terms the Webull box would have traded (absent when no QQQ map)."""
    import numpy as np
    idx, last, sess_idx = st.get("index"), st.get("last"), st.get("sess_idx")
    if idx is None:
        return []
    fsz = st.get("file_sizes") or {}
    units = spec.get("pnl_units") or "points"
    ecost = float(spec.get("cost_pts") or 0)
    # per-trade RISK for the page's RISK n % sizing (MANAGER 11-22). The engine's rule (augur_engine/risk_sizing.py): the
    # trade's own |entry - initial stop| when the strategy exposes it, else the MEDIAN LOSING TRADE per contract. The book
    # replay does not return stop levels, so every leg takes the median-loss unit, measured CAUSALLY on the leg's own
    # warm-up trades that exited BEFORE WINDOW_FROM (never on the shown trades). risk_usd = $ one size unit (contract,
    # or share for a stock file in $) loses at that risk.
    # owner 11-30 (board 202): a leg with no stop is sized off its WORST backtest loss, not the median one. The median made TTM #459's
    # unit 7.67 ES points (~$1.00 a QQQ share against the live legs' ~$8 stops), so 1 % of the account already bought past the 10-NQ cap
    # and that one leg carried the whole sized view at every RISK %. Same causal warm-up trades as before.
    from augur_engine.risk_sizing import worst_loss_pts
    mult = float(st["mult"])
    # sweep 4 item 1: a loser no bigger than the round-trip cost is a flat trade that paid its fee (closed at entry);
    # counting those made ENGU-Q #335's unit = cost only ($10.66) and sized shadows to the cap. They are left out; with
    # fewer than MIN_REAL_LOSERS real losers the unit stays null and the page shows the leg fixed (no stop).
    cost_floor = (ecost if units != "usd" else float((spec.get("params") or {}).get("cost_pts") or 0) *
                  float((spec.get("params") or {}).get("point_value") or 0)) + 1e-9
    hist = []
    for t, size in st.get("sized") or []:
        xi = min(int(t[1]), last)
        d = str(np.datetime_as_string(sess_idx[xi], unit="D")) if sess_idx is not None else str(st["days_idx"][xi])
        if d >= WINDOW_FROM:
            continue
        fs = float(fsz.get(id(t), 1.0) or 1.0)
        hist.append((float(t[2]) + (fs - 1.0) * ecost) / fs if units != "usd" else float(t[2]) / fs)
    real = [x for x in hist if x < -cost_floor]
    r_unit = worst_loss_pts(real) if len(real) >= MIN_REAL_LOSERS else None
    risk_pts = round(r_unit, 4) if (r_unit and units != "usd") else None
    risk_usd = (round(r_unit * mult, 2) if units != "usd" else round(r_unit, 2)) if r_unit else None
    share = bool(spec.get("size_is_share"))      # the file's size = the share of its settings in the trade (no-pick night fade)
    fold_cost = size_cost_units(spec, units, ecost, spec.get("params") or {}) if (share or fsz) else ecost
    rows = []
    try:
        kc, stops_ok = stop_factors(spec, st), True
    except Exception as e:                    # no factor = no stop (the worst-loss unit stands in), never a scaled one
        kc, stops_ok = None, False
        print("  %s: stops left out, no price factors (%s: %s)" % (spec.get("strategy"), type(e).__name__, str(e)[:120]))
    for t, size in st.get("sized") or []:
        ei, xi = min(int(t[0]), last), min(int(t[1]), last)
        d = str(np.datetime_as_string(sess_idx[xi], unit="D")) if sess_idx is not None else str(st["days_idx"][xi])
        if d < WINDOW_FROM:
            continue
        fs = float(fsz.get(id(t), 1.0) or 1.0)
        side = t[3] if len(t) > 3 else None
        sg = 1 if str(side).lower() in ("1", "long", "buy", "1.0") else (-1 if side is not None else None)
        ep = float(t[4]) if len(t) > 4 and t[4] is not None else None
        xp = None
        if ep is not None and sg is not None and units != "usd":
            # a sized file folds s x raw - (s - 1) x its own cost and the engine then charges its cost once, so one
            # contract's net points are (t[2] + (s - 1) x file cost + engine cost) / s - engine cost (the qqq block's
            # unfold): the exit price comes back exactly. Until 12-24 only the share files were unfolded this way; the
            # others read cost x (1 - 1 / s) off (0.18 NQ points on a 1.5 x NOISE trade).
            one = (float(t[2]) + (fs - 1.0) * fold_cost + ecost) / fs - ecost
            xp = round(ep + sg * (one + ecost), 2)
        r = {"et": _ts(idx, ei), "xt": _ts(idx, xi), "d": d, "side": "long" if sg == 1 else ("short" if sg == -1 else None),
             "ep": None if ep is None else round(ep, 2), "xp": xp, "size": round(float(size) * fs * float(st["weight"]), 3),
             "pnl": round(float(t[2]) * float(st["mult"]) * float(st["weight"]) * float(size), 2), "stop": None,
             "risk_pts": risk_pts, "risk_usd": risk_usd, "risk_src": "worst_loss" if risk_usd else None}
        # board 202 (11-30): a file that logs its tested entry stop (field 6, e.g. TTM #459's structural stop) sizes off it
        t_rp = None
        sdist = t[6] if len(t) > 6 and stops_ok else None     # |entry - stop| in points, field 6
        if sdist is None and stops_ok and (st.get("levels") or {}).get(id(t)):
            sdist = st["levels"][id(t)].get("risk")           # ...or the file's own stop row (spec ask_stops: DISC, 12-27)
            sdist = float(sdist) if sdist is not None and np.isfinite(float(sdist)) else None
        if sdist is not None and kc is not None:
            sdist = float(sdist) / float(kc[ei])              # ...back on real contract prices
        if sdist is not None and ep is not None and sg is not None and units != "usd" and float(sdist) > 1e-9:
            t_rp = float(sdist)
            r.update(stop=round(ep - sg * t_rp, 2), risk_pts=round(t_rp, 4), risk_usd=round(t_rp * mult, 2), risk_src="stop")
            if share and fs > 0:
                # the risk unit buys this trade's SHARE of the full position, not a whole one: a trade that holds s of the
                # settings gets s x the full size, so each setting carries the same slice of the risk on every night. One
                # contract of it therefore stands for stop / s of risk. `stop` above stays the real average stop level.
                t_rp = t_rp / fs
                r.update(risk_pts=round(t_rp, 4), risk_usd=round(t_rp * mult, 2))
        if xi >= last:
            r["open"] = True
        if pq and id(t) in pq:
            q = dict(pq[id(t)])
            k = q.pop("_k", None)
            # QQQ terms: $ one SHARE loses at the risk unit = risk points x the entry-day QQQ / NQ (or ES x beta) ratio
            if (t_rp or risk_pts) and k:
                q["risk_usd"] = round((t_rp or risk_pts) * k, 4)
            r["q"] = q
        rows.append(r)
    return rows


class leg_env:
    """Sets one leg's replay env vars (side-panel extension, pinned ML model) for the `with` block only and restores
    whatever was there before - another leg never sees them."""

    def __init__(self, spec):
        self.set = {}
        ext = spec.get("panel_ext") or {}
        if ext.get("env") and ext.get("path"):
            self.set[ext["env"]] = ext["path"]
        ml = spec.get("ml") or {}
        if ml.get("model_path"):
            self.set[MODEL_ENV] = ml["model_path"]
        self.prev = {}

    def __enter__(self):
        for k, v in self.set.items():
            self.prev[k] = os.environ.get(k)
            os.environ[k] = v
        return self

    def __exit__(self, *exc):
        for k, v in self.prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return False


def spec_key(spec, mend):
    blob = json.dumps({"s": spec, "end": mend, "w": WINDOW_FROM, "v": SCHEMA}, sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:16]


def build_leg(leg_id, book_leg, force=False, say=print):
    rec = {"id": leg_id, "name": book_leg.get("name") or leg_id, "run": book_leg.get("run") or "",
           "instrument": book_leg.get("instrument") or "", "size": book_leg.get("size") or "",
           "usd_per_year": book_leg.get("usd_per_year"), "src": "replay"}
    if leg_id in INTRADAY:
        rec["intraday"] = True
    try:
        spec = leg_spec(leg_id, book_leg)
    except Exception as e:
        rec.update(kind=leg_kind(book_leg), reason=str(e))
        return rec, False
    rec["kind"] = leg_kind(book_leg, spec)
    rec.update(strategy=spec["strategy"], params_run=spec["params_run"], cost_pts=spec["cost_pts"], mult=spec["mult"],
               weight=spec["weight"], params_from=spec["params_from"], tf=spec["timeframe"], session=spec["session"],
               pnl_units=spec["pnl_units"], params=spec["params"])
    if spec.get("size"):
        rec["size"] = spec["size"]
    if spec.get("note"):
        rec["note"] = spec["note"]
    m, mend = master_end(spec)
    if m is None:
        rec["reason"] = "no %s %s %s master in the registry" % (spec["instrument"], spec["timeframe"], spec["session"].upper())
        return rec, False
    # A 2m-60m file already holds the day's first bars after a morning start: its row count belongs to the key, or the
    # leg keeps that part of the day until tomorrow. (Not for the 1m / 5m legs: a second full replay a day costs ~45 min.)
    key = spec_key(spec, "%s %s" % (mend, m.get("rows")) if spec["timeframe"] in ("2m", "15m", "30m", "60m") else mend)
    cpath = os.path.join(OUT_DIR, "cache", "%s.json" % leg_id)
    cached = _load_json(cpath)
    if not force and isinstance(cached, dict) and cached.get("key") == key and "series" in cached:
        rec.update(cached["series"])
        return rec, False
    t0 = time.time()
    try:
        days, info = simulate(dict(spec, _leg_id=leg_id))
    except Exception as e:
        rec["reason"] = "replay failed: %s: %s" % (type(e).__name__, str(e)[:240])
        say("  %s FAILED %s" % (leg_id, rec["reason"]))
        traceback.print_exc()
        return rec, True
    ds = sorted(days)
    series = {"d": ds, "p": [round(days[d][0], 2) for d in ds], "n": [int(days[d][1]) for d in ds],
              "net": round(sum(days[d][0] for d in ds), 2), "trades": int(info.get("n_trades", sum(days[d][1] for d in ds))),
              "exits": int(sum(days[d][1] for d in ds)),
              "data_end": info.get("data_end") or mend[:10], "master": info.get("master"),
              "last_bar_usd": info.get("last_bar_usd"), "last_bar_n": info.get("last_bar_n"),
              "built_at": _now_utc(), "secs": round(time.time() - t0, 1), "qqq": info.get("qqq")}
    ext = spec.get("panel_ext") or {}
    if ext:
        series["panel_ext"] = "%s (sha %s, to %s)" % (os.path.basename(ext["path"]), ext["sha12"], ext["end"])
        series["data_end"] = min(series["data_end"][:10], ext["end"])
    else:                       # a pinned side file with no newer one: the leg's data ends where that file ends
        series.update(side_end_fields(spec, series["data_end"]))
    if info.get("last_bar_at") and series["data_end"][:10] == str(info.get("data_end"))[:10]:   # a panel that ends earlier: not known
        series["last_bar_at"] = info["last_bar_at"]
    for k in ("sized", "gate", "tr", "tr_error"):
        if info.get(k):
            series[k] = info[k]
    if spec.get("ml"):
        series["ml"] = "model %s (sha %s) trained through %s, before the window from %s (%s)" % (
            os.path.basename(spec["ml"]["model_path"]), spec["ml"]["sha12"], spec["ml"]["trained_through"],
            WINDOW_FROM, spec["ml"]["from"])
    if not ds:
        series["empty"] = "no trades closed since %s" % WINDOW_FROM
    try:
        lag = (dt.date.today() - dt.date.fromisoformat(series["data_end"][:10])).days
    except Exception:
        lag = None
    if lag is not None and lag > 7:
        series["stale"] = ("the strategy's own price file ends %s, so this series stops there" % series["own_end"]
                           if series.get("own_end") else
                           "the %s %s master ends %s, so this series stops there (the data needs a refresh)" % (
                               spec["instrument"], spec["timeframe"], series["data_end"][:10]))
        if spec.get("stale_fix"):
            series["stale"] += "; " + spec["stale_fix"]
    rec.update(series)
    _write_json(cpath, {"key": key, "series": series})
    say("  %-10s %s  %3d trades  net %+10.2f  data to %s  (%.1fs)" % (
        leg_id, spec["strategy"], series["trades"], series["net"], series["data_end"], series["secs"]))
    return rec, True


# ── KEEL sizes: saved once (owner 12-30, board 440) ──
# KEEL learns from every older trade each time the line is replayed: one trade of 2010 more or less changed 60 of 165 sizes of #545
# since June, so a finished trade could change its size and its money weeks later. From now on the size a trade was first PUBLISHED with
# stays. The replay and its cache keep the raw sizes; only the rows, the daily sums and the QQQ block that go to the page are put back.
KEEL_SIZES = os.path.join(OUT_DIR, "keel_sizes.json")


def is_keel(leg_id):
    return ((LEG_SPECS.get(leg_id) or {}).get("gate") or {}).get("mode") == "keel"


def _ny_today():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")


def _row_key(r):
    return "%s|%s" % (r.get("et"), r.get("side"))


def _one_contract(rec, r):
    """$ of one contract of a row at its own prices, cost off; None when the row or the leg does not say"""
    try:
        return ((float(r["xp"]) - float(r["ep"])) * (1 if r["side"] == "long" else -1) - float(rec["cost_pts"])) * \
            float(rec["mult"]) * float(rec.get("weight") or 1)
    except (KeyError, TypeError, ValueError):
        return None


def _exact_size(rec, r):
    """the size of a row before it was rounded to 3 decimals, read back from its money; the rounded one when that says nothing"""
    one = _one_contract(rec, r)
    if one and abs(one) >= 200:
        x = float(r["pnl"]) / one
        if abs(x - float(r["size"])) <= 0.0006:
            return round(x, 8)
    return float(r["size"])


def keep_keel_sizes(rec, saved, shown, today, cap):
    """(record as it may be published, {key: entry} to save once it IS published).
    rec = the replayed leg, saved = this leg's entries of KEEL_SIZES or None (nothing saved yet), shown = its published record.
    A trade keeps its saved size; one without an entry that the page already shows keeps the shown size; a new one keeps today's.
    late = the size was not saved on the day the trade was entered. Uses neither numpy nor pandas (the half-hour round has none)."""
    rows = rec.get("tr")
    if not rows:
        return rec, {}
    seen = {_row_key(r): r for r in (shown or {}).get("tr") or []}
    new, out, d_usd, d_q, lb, lbq = {}, [], {}, {}, 0.0, 0.0
    q0 = rec.get("qqq") if isinstance(rec.get("qqq"), dict) else {}
    for r in rows:
        k = _row_key(r)
        e = (saved or {}).get(k) or new.get(k)
        if e is None:
            if k in seen:
                e = {"s": seen[k]["size"], "x": _exact_size(shown, seen[k]), "late": 1 if saved is None else int(bool(seen[k].get("late")))}
            else:
                e = {"s": r["size"], "x": _exact_size(rec, r), "late": int(str(r["et"])[:10] != today)}
            sh = ((seen[k] if k in seen else r).get("q") or {}).get("sh")
            if sh:                       # the QQQ shares too: a size on the edge of a rounding must not move by one share
                e["sh"] = sh
            e["on"] = today
            new[k] = e
        r = {a: b for a, b in r.items() if a != "late"}
        if abs(float(e["s"]) - float(r["size"])) > 1e-9 and float(r["size"]) > 0:
            x, one = float(e.get("x") or e["s"]), _one_contract(rec, r)
            pnl = round(one * x if one is not None else float(r["pnl"]) * x / float(r["size"]), 2)
            dp, dq = pnl - float(r["pnl"]), 0.0
            r.update(size=e["s"], pnl=pnl)
            if r.get("q") and q0.get("shares") and r["q"].get("sh"):
                n = e.get("sh") or box_sized_shares(q0["shares"], x, cap)[0]
                usd = round(float(r["q"]["usd"]) / r["q"]["sh"] * n, 2)
                dq = usd - float(r["q"]["usd"])
                r["q"] = dict(r["q"], sh=n, usd=usd)        # risk_usd there is $ a share, risk_usd here $ a contract: both stay
            if r.get("open"):
                lb, lbq = lb + dp, lbq + dq
            else:
                d_usd[r["d"]] = d_usd.get(r["d"], 0.0) + dp
                d_q[r["d"]] = d_q.get(r["d"], 0.0) + dq
        if e.get("late"):
            r["late"] = 1
        out.append(r)
    res = dict(rec, tr=out)
    if d_usd or lb:
        _put_back(res, d_usd, lb)
        if q0.get("d") is not None:
            q = dict(q0)
            _put_back(q, d_q, lbq)
            sh = sorted({r["q"]["sh"] for r in out if r.get("q") and not r.get("open")})
            q.pop("shares_range", None)
            if len(sh) > 1:
                q["shares_range"] = [sh[0], sh[-1]]
            res["qqq"] = q
    return res, new


def _put_back(s, by_day, last_bar):
    """the daily sums of a series after some of its trades got their saved size back"""
    s["p"] = [round(float(p) + by_day.get(d, 0.0), 2) for d, p in zip(s["d"], s["p"])]
    s["net"] = round(float(s["net"]) + sum(by_day.values()), 2)
    if last_bar:
        s["last_bar_usd"] = round(float(s.get("last_bar_usd") or 0) + last_bar, 2)


# ── ES to QQQ factor: kept per closed trade (MANAGER 12-30) ──
# An ES line is turned into QQQ dollars with a beta that is worked out anew every day (the last 252 days). 1.424 became 1.422 and five
# finished trades of TTMx3 would have changed by cents. A closed trade keeps the factor it was first PUBLISHED with; an open one keeps
# today's until it closes. Futures points and dollars never use the factor. The replay and its cache keep today's factor.
ES_FACTORS = os.path.join(OUT_DIR, "es_factors.json")
KEPT_FACTOR = {"TTMx3"}

# board 451: the lines the half-hour rounds rebuild during the market day. The page takes "to HH:MM" from these; the others are built once
# after the close (NIGHTFADE: once in the morning, its night ends 07:30 New York).
INTRADAY = {"NOISE422", "NOISE382", "NOISE304", "NOISE398", "NOISE562", "NOISE561", "ORB546", "ORB421", "ORB234", "OPUS55a", "ENGUQ335",
            "ENGUQ556", "TTMx3", "OPUS58c", "OPUS58c_h", "NOISE382_keel", "NOISE545_keel",
            "NOISE555_keel", "NOISE561_keel", "NOISE562_keel", "ORB234_gate", "ORB314_gate"}


def keep_es_factor(rec, saved, shown, today, slip):
    """(record as it may be published, {key: entry} to save once it IS published). An entry is the factor `b` with the money it gave
    (usd, ru = risk a share), so that rounding cannot move a cent. If the points or shares of a trade change, its money follows them,
    at the kept factor. Uses neither numpy nor pandas (the half-hour round has none)."""
    q0 = rec.get("qqq") if isinstance(rec.get("qqq"), dict) else {}
    now = q0.get("beta")
    if not rec.get("tr") or not now or q0.get("d") is None:
        return rec, {}
    was = ((shown or {}).get("qqq") or {}).get("beta")
    seen = {_row_key(r): r for r in (shown or {}).get("tr") or [] if r.get("q") and not r.get("open")}
    new, out, d_q = {}, [], {}
    for r in rec["tr"]:
        q, k = r.get("q"), _row_key(r)
        if not q or r.get("open"):
            out.append(r)
            continue
        e = (saved or {}).get(k)
        if e is None:
            b, x = (was, seen[k]["q"]) if was and k in seen else (now, q)
            e = new[k] = {"b": b, "usd": x["usd"], "ru": x.get("risk_usd"), "on": today}
        f, c = float(e["b"]) / float(now), 2.0 * float(slip) * q["sh"]
        usd = round((float(q["usd"]) + c) * f - c, 2)
        if abs(usd - float(e["usd"])) < 0.0151:
            usd = e["usd"]
        q2 = dict(q, usd=usd)
        if q.get("risk_usd") is not None:
            ru = round(float(q["risk_usd"]) * f, 4)
            q2["risk_usd"] = e["ru"] if e.get("ru") is not None and abs(ru - float(e["ru"])) < 0.00025 else ru
        d_q[r["d"]] = d_q.get(r["d"], 0.0) + usd - float(q["usd"])
        out.append(dict(r, q=q2))
    q1 = dict(q0, rule=str(q0.get("rule") or "") + " A closed trade keeps the beta it was first published with.")
    if any(abs(x) > 1e-9 for x in d_q.values()):
        _put_back(q1, d_q, 0.0)
        q1["net"] = round(sum(q1["p"]), 2)
    return dict(rec, tr=out, qqq=q1), new


def save_keel_sizes(new, path=None):
    """adds entries, never changes one that is there. An unreadable file stops the save (and the next publish), it is never replaced."""
    if not any(new.values()):
        return
    path = path or KEEL_SIZES
    have = load_keel_sizes(path)
    if path == ES_FACTORS:
        have["what"] = "ES to QQQ factor (b) each closed trade was first published with, and the QQQ money it gave"
    for leg, es in new.items():
        have["legs"].setdefault(leg, {}).update({k: e for k, e in es.items() if k not in have["legs"].get(leg, {})})
    _write_json(path, have)


def load_keel_sizes(path=None):
    path = path or KEEL_SIZES
    if not os.path.exists(path):
        return {"v": 1, "what": "size each KEEL trade was first published with; late = 1: worked out afterwards, not on the day", "legs": {}}
    with open(path, encoding="utf-8") as f:
        have = json.load(f)
    if not isinstance(have.get("legs"), dict):
        raise ValueError("%s is damaged" % path)
    return have


# ── the whole table ──────────────────────────────────────────────────────────────────────────────────────
def _gold_book(books, key):
    """owner 11-22: no gold books (tools/book_legs_publish.py drop_gold_books) - a book with a '<key>_nogold' twin or a GLDNIGHT leg."""
    if str(key).endswith("_nogold"):
        return False
    return (str(key) + "_nogold" in books) or any((l or {}).get("id") == "GLDNIGHT" for l in (books.get(key) or {}).get("legs") or [])


def distinct_legs(table):
    legs = {}
    books = table.get("books") or {}
    for _k, b in books.items():
        if _gold_book(books, _k):
            continue
        for l in b.get("legs") or []:
            if l.get("id") and l["id"] not in legs:
                legs[l["id"]] = l
    return legs


def requested_legs(db):
    try:
        snap = db.collection("users").document(UID).collection("meta").document("book_asif_req").get()
        d = snap.to_dict() if snap.exists else None
        return [str(x) for x in ((d or {}).get("legs") or [])]
    except Exception:
        return []


# ── nightly refresh of the side-panel extension panels ───────────────────────────────────────────────────
STOCK_MASTER_SYMBOLS = "SPY,GLD,QQQ"   # the 5m alpaca_split_rth masters the stock panels and PICK6 clock read


def stock_master_end():
    """The last session (YYYY-MM-DD) of the SPY 5m RTH stock master (alpaca_split_rth) - the clock PICK6 runs on and
    the stocks the three panels are pulled with; None when not registered."""
    from augur_engine.data import find_master
    m = find_master("SPY", "5m", "rth", "alpaca_split_rth")
    return str(m.get("date_to") or "")[:10] or None if m else None


def _last_completed_session_et(now=None):
    """Yesterday in New York: the panel builders pull daily bars of COMPLETED sessions only (before midnight ET)."""
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(ZoneInfo("America/New_York"))
    return (now.date() - dt.timedelta(days=1)).isoformat()


STOCK_CLOSE_READY_ET = (16, 20)   # 12-17 owner: the stock masters take TODAY's session once it is closed
                                  # (16:00 ET) and the free Alpaca plan can serve its last bar (15 min delay)


def _stock_session_ready_today(now=None):
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    now = (now or dt.datetime.now(ny)).astimezone(ny)
    return now.weekday() < 5 and (now.hour, now.minute) >= STOCK_CLOSE_READY_ET


def _last_stock_session_et(now=None):
    """The last session the SPY / GLD / QQQ 5m masters should hold: today once the close is pullable (16:20 ET on a
    weekday), else yesterday - the panels keep their own yesterday rule (_last_completed_session_et)."""
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(ZoneInfo("America/New_York"))
    if _stock_session_ready_today(now):
        return now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    return _last_completed_session_et(now)


def stock_extend_cmd(master_end, now=None):
    """The import_alpaca_stocks.py command that extends the SPY / GLD / QQQ 5m masters, capped at MIDNIGHT ET TODAY.
    12-15: with no --end the importer pulls to now-20min, so the 08:00 MST run on 12-14 wrote 3 bars of the session
    still trading; the master then read 'ends 12-14', the `mend < yesterday` gate never fired on 12-15, and AUCHABIT's
    panel marked 12-14 not FULL (last SPY bar 09:40). Completed sessions only, like the panels themselves."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    now = now or dt.datetime.now(ny)
    # 12-17: after the close (16:20 ET on a weekday) the cap moves to 16:00 ET today, so today's whole session lands the
    # same evening instead of the next morning; before it, midnight ET today as before (no bar of an open session)
    cap = dt.time(16, 0) if _stock_session_ready_today(now) else dt.time(0, 0)
    end = dt.datetime.combine(now.astimezone(ny).date(), cap, tzinfo=ny).astimezone(dt.timezone.utc)
    start = (dt.date.fromisoformat(master_end) - dt.timedelta(days=5)).isoformat()
    return [sys.executable, os.path.join(HERE, "tools", "import_alpaca_stocks.py"), "--symbols", STOCK_MASTER_SYMBOLS,
            "--timeframe", "5Min", "--start", start, "--end", end.strftime("%Y-%m-%dT%H:%M:%SZ"), "--rth"]


PANEL_TRIES = 3          # failed builds per panel per session (12-19: one failure on 12-18 left two legs stuck until Monday)


def panel_target(leg_id, master_end, today_cap):
    """The session a leg's extension panel should reach: the stock master's end, and for a panel that needs daily bars
    never a session that is not over by the calendar (today_cap)."""
    return master_end if leg_id in _PANEL_TODAY else min(master_end, today_cap)


def panels_to_refresh(leg_ids, master_end, stamp, today_cap):
    """[(leg, what)] whose extension panel ends before the stock master's last COMPLETED session and that were not
    already built for that session. A FAILED build gets PANEL_TRIES tries per session, so the 30-min task never loops."""
    if not master_end:
        return []
    out = []
    for lid in leg_ids:
        if lid not in _PANEL_EXT:
            continue
        target = panel_target(lid, master_end, today_cap)
        info = panel_ext_info(*_PANEL_EXT[lid])
        end = info.get("end") or ""
        st = stamp or {}
        if end >= target or (st.get(lid) == target and (st.get(lid + "_rc", "0") == "0"
                                                        or int(st.get(lid + "_tries", 1)) >= PANEL_TRIES)):
            continue
        out.append((lid, _PANEL_BUILD[lid]))
    return out


def refresh_ext_panels(leg_ids, say=print, runner=None):
    """Re-run tools/asif_ext_panels.py for each stale panel (see panels_to_refresh). A failure is logged, never fatal:
    the leg then reads the older panel and its data_end says how far it got."""
    import subprocess
    try:
        mend = stock_master_end()
    except Exception as e:
        say("panel refresh: no stock master (%s) - skipped" % e)
        return []
    # 11-26: the SPY / GLD / QQQ 5m stock masters had no scheduled extend (last a one-off pull on 11-21), so every
    # panel stayed capped at 11-20 for four sessions. Extend them here first when they end before the last session.
    if mend and mend < _last_stock_session_et() and not runner:
        cmd = stock_extend_cmd(mend)
        say("stock master ends %s - extending %s" % (mend, STOCK_MASTER_SYMBOLS))
        try:
            rc = subprocess.run(cmd, cwd=HERE, timeout=PANEL_BUILD_TIMEOUT).returncode
            mend = stock_master_end()
            say("stock master extend -> rc %s, now ends %s" % (rc, mend))
        except Exception as e:
            say("stock master extend failed: %s: %s" % (type(e).__name__, e))
    stamp = _load_json(PANEL_STAMP, {}) or {}
    cap = _last_completed_session_et()
    todo = panels_to_refresh(leg_ids, mend, stamp, cap)
    done = []
    for lid, what in todo:
        target = panel_target(lid, mend, cap)
        cmd = [sys.executable, os.path.join(HERE, "tools", "asif_ext_panels.py"), what]
        say("panel refresh: %s panel ends before %s - %s" % (lid, target, " ".join(cmd[1:])))
        t0 = time.time()
        err = ""
        try:
            if runner:
                rc = runner(cmd)
            else:                     # the task has no console or log: keep the reason in the stamp
                p = subprocess.run(cmd, cwd=HERE, timeout=PANEL_BUILD_TIMEOUT, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", errors="replace")
                rc, err = p.returncode, (p.stderr or "").strip()[-600:]
        except Exception as e:
            rc = "%s: %s" % (type(e).__name__, e)
        stamp[lid + "_tries"] = int(stamp.get(lid + "_tries", 1)) + 1 if stamp.get(lid) == target else 1
        stamp[lid + "_err"] = err if str(rc) != "0" else ""
        say("panel refresh: %s -> %s (%.0fs)" % (what, rc, time.time() - t0))
        stamp[lid] = target
        stamp[lid + "_rc"] = str(rc)
        stamp[lid + "_at"] = _now_utc()
        done.append((lid, rc))
    if todo:
        _write_json(PANEL_STAMP, stamp)
    return done


PUBLISH_EVERY = 300      # s: checkpoint publish while building (11-26), so a killed or slow run still lands what it built
STALE_STAMP = os.path.join(OUT_DIR, "stale_alarm.json")


def expected_session(now=None):
    """The last New York session that should be in the data: today after 17:00 ET on a weekday, else the weekday before."""
    import numpy as np
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(ZoneInfo("America/New_York"))
    d = now.date() if now.hour >= 17 else now.date() - dt.timedelta(days=1)
    return str(np.busday_offset(d.isoformat(), 0, roll="backward"))


# NYSE full closures (XNYS), 2025-2027. Add the next year when it is published - an unknown holiday only makes a leg read one
# session older than it is (the safe direction for an alarm).
NYSE_CLOSED = {
    "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19", "2025-07-04",
    "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
    "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06",
    "2027-11-25", "2027-12-24",
}
# NYSE 13:00 half days (the same dates as tools/import_alpaca_stocks.py EARLY_CLOSE_DATES). Legs that skip a half day (PICK6, the
# last-10-minutes stock legs) end on the full session before it, so a half day is never counted as a session a leg missed.
NYSE_HALF = {"2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24", "2027-11-26"}


def sessions_behind(data_end, expected):
    """FULL New York sessions after a leg's data_end, up to and including the expected session: weekends, NYSE holidays and 13:00
    half days are not counted (owner 11-30, board 195: PICK6 and MISC #526.1 ended 11-25, their last full session before the
    11-27 half day, yet read '2 sessions behind' because Thanksgiving and the half day were counted). > 1 = stale, as before: the
    1 of slack is the expected session's own data, built after its close."""
    import numpy as np
    if not data_end or not expected:
        return None
    try:
        d0 = np.datetime64(str(data_end)[:10]) + np.timedelta64(1, "D")
        d1 = np.datetime64(str(expected)[:10]) + np.timedelta64(1, "D")
        if d1 <= d0:
            return 0
        return int(np.busday_count(d0, d1, holidays=sorted(NYSE_CLOSED | NYSE_HALF)))
    except Exception:
        return None


def stale_alarm(out_legs, expected, live):
    """11-26: any leg more than 1 session behind -> one MANAGER inbox line a day (the 11-20..11-26 gap went silent)."""
    # a leg whose own pinned file has ended keeps its page mark but is no fault of the refresh: no line a day for good
    stale = {k: r.get("data_end") for k, r in out_legs.items() if r.get("stale") and not r.get("own_end")}
    if not stale:
        return
    print("STALE: %d leg(s) more than 1 session behind %s: %s" % (len(stale), expected,
          ", ".join("%s %s" % kv for kv in sorted(stale.items()))))
    if not live:
        return
    stamp = _load_json(STALE_STAMP, {}) or {}
    if stamp.get("day") == expected:
        return
    try:
        import subprocess
        here = os.path.dirname(os.path.abspath(__file__))
        msg = ("BOOK AS-IF STALE ALARM: %d leg(s) more than 1 session behind %s: %s. Check the 'EdgeLog book as-if series' "
               "task and C:/EdgeLog/shadow_asif." % (len(stale), expected, ", ".join("%s %s" % kv for kv in sorted(stale.items()))))
        subprocess.run([sys.executable, os.path.join(here, "chat_inbox.py"), "post", "MANAGER", msg, "--from", "BOOK"],
                       timeout=60, check=False)
        _write_json(STALE_STAMP, {"day": expected, "legs": stale, "at": _now_utc()})
    except Exception as e:
        print("stale alarm post failed: %s" % e)


def _stopless_files():
    """tools/data/stopless_strategies.json (board 293): strategy files whose code has no price stop. Read once."""
    if not hasattr(_stopless_files, "v"):
        try:
            with open(os.path.join(HERE, "tools", "data", "stopless_strategies.json"), encoding="utf-8") as fh:
                _stopless_files.v = set((json.load(fh).get("files") or {}).keys())
        except Exception:
            _stopless_files.v = set()
    return _stopless_files.v


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", default=BOOK_TABLE)
    ap.add_argument("--legs", default="", help="comma list of leg ids (default: every leg of every book)")
    ap.add_argument("--force", action="store_true", help="rebuild every leg and publish")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--no-panel-refresh", action="store_true",
                    help="skip re-pulling the PICK6 / OPUS86a / GLDNIGHT / OPUS107a extension panels")
    ap.add_argument("--panels-only", action="store_true",
                    help="only refresh the stale extension panels, then exit")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    table = _load_json(a.src)
    if not isinstance(table, dict) or not table.get("books"):
        print("book table missing or empty: %s" % a.src)
        return 2
    legs = distinct_legs(table)
    db = None
    if not a.no_publish:
        try:
            db = _db()
            for r in requested_legs(db):
                if r not in legs:
                    print("requested leg %s is not in the book table - skipped" % r)
        except Exception as e:
            print("Firestore not reachable (%s) - local file only" % e)
            db = None
    want = [x.strip() for x in a.legs.split(",") if x.strip()] or list(legs)
    if not a.no_panel_refresh:
        refresh_ext_panels([x for x in want if x in legs])
    if a.panels_only:
        return 0
    prev =_load_json(os.path.join(OUT_DIR, "book_asif.json"), {}) or {}
    out_legs = dict(prev.get("legs") or {})
    st = {"changed": False, "last_pub": time.time(), "prev": prev}
    keel_new, keel_cap = {}, int(exec_sizing().get("max") or 0)
    try:
        keel = load_keel_sizes()
    except Exception as e:          # board 440: a damaged file holds back the KEEL lines only, they stay as published
        keel = None
        print("KEEL SIZES: %s cannot be read (%s) - the KEEL lines stay as they are" % (KEEL_SIZES, e))
    fac_new, fac_slip = {}, float(exec_sizing().get("slip") or 0)
    try:
        fac = load_keel_sizes(ES_FACTORS)
    except Exception as e:
        fac = None
        print("ES FACTORS: %s cannot be read (%s) - %s stays as it is" % (ES_FACTORS, e, ", ".join(sorted(KEPT_FACTOR))))
    th = hashlib.sha1(json.dumps(table.get("books"), sort_keys=True, default=str).encode()).hexdigest()[:12]
    if th != prev.get("book_table_hash"):
        st["changed"] = True

    def publish(final):
        """Publish what is built so far. 11-26: checkpoints after legs (at most every PUBLISH_EVERY s) as well as at the
        end, so one slow leg can no longer hold every other leg unpublished (the 20-min task kill of 11-22..11-26)."""
        exp = expected_session()
        for r in out_legs.values():
            n = sessions_behind(r.get("data_end"), exp)
            if n is not None and n > 1:
                r["stale"] = "data ends %s, %d sessions behind %s" % (r.get("data_end"), n, exp)
            else:
                r.pop("stale", None)
        ends = sorted(r.get("data_end") for r in out_legs.values() if r.get("data_end"))
        doc = {"schema": SCHEMA, "generated_at": _now_utc() if st["changed"] or a.force else st["prev"].get("generated_at", _now_utc()),
               "window_from": WINDOW_FROM, "data_end": ends[-1] if ends else None,
               "data_end_min": ends[0] if ends else None, "expected_session": exp, "book_table_hash": th,
               "note": "simulated as-if: each leg's pinned champion on current data with its run's cost, closed trades by "
                       "New York day; never the account",
               "legs": out_legs}
        if final:
            ok = sum(1 for r in out_legs.values() if r.get("d") is not None)
            bad = {k: r.get("reason") for k, r in out_legs.items() if r.get("reason")}
            print("built %s (written after publish): %d legs with a series, %d without%s" % (os.path.join(OUT_DIR, "book_asif.json"), ok, len(bad),
                  "".join("\n  %s: %s" % kv for kv in bad.items())))
        if db is not None and (st["changed"] or a.force):
            ref = db.collection("users").document(UID).collection("meta")
            trs = {lid: r.get("tr") for lid, r in out_legs.items() if r.get("tr") is not None}
            slim = dict(doc, legs={lid: {k: v for k, v in r.items() if k != "tr"} for lid, r in out_legs.items()})
            ref.document("book_asif").set(slim)
            hp = os.path.join(OUT_DIR, "trades_hash.json"); hashes = _load_json(hp, {}) or {}; nw = 0
            for lid, rows in trs.items():      # board 147: per-trade rows, one doc per leg (book_asif_trades_<leg>)
                h = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()[:16]
                if hashes.get(lid) == h:       # Firestore Spark quota: write a leg's trades only when they change
                    continue
                for j in range(0, max(len(rows), 1), TRADES_PER_DOC):
                    ref.document("book_asif_trades_%s%s" % (lid, "" if j == 0 else "_%d" % (j // TRADES_PER_DOC))).set(
                        {"leg": lid, "window_from": WINDOW_FROM, "generated_at": doc["generated_at"], "part": j // TRADES_PER_DOC,
                         "parts": -(-len(rows) // TRADES_PER_DOC) or 1, "rows": rows[j:j + TRADES_PER_DOC]})
                hashes[lid] = h; nw += 1           # recorded only once its docs are written
                _write_json(hp, hashes)
            # sweep 4 item 3: the local copy is the "last published" mark - written only AFTER every Firestore write above
            _write_json(os.path.join(OUT_DIR, "book_asif.json"), doc)
            save_keel_sizes(fac_new, ES_FACTORS)
            save_keel_sizes(keel_new)          # board 440: a size counts from the moment the page has it, never before
            st["prev"] = doc; st["changed"] = False; st["last_pub"] = time.time()
            if final:
                try:
                    ref.document("book_asif_req").set({"legs": [], "cleared_at": _now_utc()})
                except Exception:
                    pass
            print("published users/<uid>/meta/book_asif (%d bytes) + %d of %d per-leg trade docs (changed only)%s" % (
                len(json.dumps(slim, default=str)), nw, len(trs), "" if final else " [checkpoint]"), flush=True)
        elif final and db is not None:
            print("nothing changed - not published")
        elif final:   # sweep 7: offline / --no-publish output never touches the published mark (book_asif.json)
            _write_json(os.path.join(OUT_DIR, "book_asif.local.json"), doc)
            print("not published - wrote %s" % os.path.join(OUT_DIR, "book_asif.local.json"))
        if final:
            stale_alarm(out_legs, exp, db is not None)

    print("book as-if: %d distinct legs in %d books, window from %s" % (len(legs), len(table["books"]), WINDOW_FROM))
    for lid in want:
        if lid not in legs:
            print("  %s not in the book table" % lid)
            continue
        rec, ch = build_leg(lid, legs[lid], force=a.force)
        if isinstance(rec, dict) and rec.get("strategy") in _stopless_files():
            rec = dict(rec, no_stop=True)   # owner 12-15: the row says 'time exit · no price stop' (kept on the as-if)
        if is_keel(lid) and keel is None:
            if lid in out_legs:
                continue
        elif is_keel(lid):
            rec, new = keep_keel_sizes(rec, keel["legs"].get(lid), (prev.get("legs") or {}).get(lid), _ny_today(), keel_cap)
            if new:
                keel_new[lid] = new
        if lid in KEPT_FACTOR and fac is None:
            if lid in out_legs:
                continue
        elif lid in KEPT_FACTOR:
            rec, new = keep_es_factor(rec, fac["legs"].get(lid), (prev.get("legs") or {}).get(lid), _ny_today(), fac_slip)
            if new:
                fac_new[lid] = new
        if out_legs.get(lid) != rec:
            st["changed"] = True
        out_legs[lid] = rec
        if st["changed"] and time.time() - st["last_pub"] >= PUBLISH_EVERY:
            publish(False)
    for lid in list(out_legs):          # a leg no longer in any book drops out
        if lid not in legs:
            del out_legs[lid]
            st["changed"] = True
    publish(True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
