"""ML trade gate — the plug-and-play "bouncer" (board 3A.2, ROADMAP #25).

Meta-labeling (Lopez de Prado, Advances in Financial ML 2018): the base strategy
generates its trades exactly as normal; a secondary model — trained ONLY on the
trades that finished strictly BEFORE each new trade's entry bar — scores each
trade's win-chance from conditions at entry, and trades under the threshold are
skipped. The strategy file is never touched: the gate consumes the standard
(entry_bar, exit_bar, pnl) trade tuples every plugin already returns.

Leakage rules (the whole point):
  • a trade may only be judged by a model fit on trades whose EXIT bar is strictly
    before this trade's ENTRY bar (its outcome was known when the signal fired);
  • until `min_history` trades have completed, the bouncer is off duty — early
    trades PASS THROUGH ungated (status "warmup"), so a short window is honest,
    not silently ungated-then-gated;
  • refits happen every `refit_every` newly-completed trades (a per-trade refit
    is pointlessly slow; the model barely moves one trade at a time).

Model zoo: "logistic" (sklearn, the KISS baseline), "rf" (shallow sklearn
RandomForest), "xgb" (literal XGBoost — installed 2026-07-02, owner-approved;
sklearn HistGradientBoosting is the automatic fallback if the package is
missing), "tree" (a depth-3 DecisionTree - the only member whose rules can be read
off and re-typed into Pine/NinjaScript), "et" (ExtraTrees - random-split forest,
decorrelated from rf). The doctrine: if the fancier members cannot beat logistic
out-of-sample, the extra complexity isn't earning anything.

Tried and REJECTED from Carl McBride Ellis's zoo (docs/EDGELOG_TESTING_STACK.md S3),
each measured on real ORB trades before being dropped:
  * MLP / Keras-style net - sklearn's MLPClassifier cannot accept sample_weight, and
    |pnl| weighting is the whole point here (learn which trades MATTER, not win RATE).
    Unweighted it optimises the wrong objective, so it was dropped rather than fudged.
  * GAM (pygam LogisticGAM) - PIRLS diverged on real trade data, and was the slowest
    member by 2x before it failed. It works well in the 2K surrogate bake-off (77 smooth
    points); per-trade binary classification on thousands of noisy rows is a different
    problem.
  * TabPFN - designed for tables under ~1,000 rows; a gate sees thousands of trades, so
    it is outside its design point here (it is the right idea for the 2K surface instead).
  * TabNet / GATE / TF-DF / H2O / RGF - heavy dependencies that either duplicate xgb or
    need far more data than a few thousand trades.
"""
import numpy as np
import pandas as pd

from .analytics import LB_TAIL_CAP, lb_tail_line_cap, lockbox_tail

__all__ = ["gate_trades", "entry_features", "entry_features_causal", "gate_validate",
           "gate_explain", "adversarial_validation", "gate_calibration",
           "gate_feature_select"]


# ── features at the entry bar (OHLC + clock only — no volume dependency) ───────
def _atr(h, l, c, n):
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()],
                   axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / max(1, n), adjust=False).mean()


def entry_features(arrays):
    """Full-series feature matrix (n_bars x n_feat) + names. Row i describes the
    market AS OF bar i's close using only bars <= i.

    NOT safe to read at bar i's entry — every strategy plugin fills at bar i's
    OPEN, so row i still leaks that same bar's own high/low/close (mom_5, mom_20,
    atr_norm, atr_ratio, trend_20, range_pos) into a trade that hasn't seen the
    rest of the bar yet. Callers that index this matrix by trade ENTRY bar must
    use `entry_features_causal` below instead (found 2026-08-10, tools/
    gate_lookahead_audit.py)."""
    C = pd.Series(np.asarray(arrays["close"], float))
    H = pd.Series(np.asarray(arrays["high"], float))
    L = pd.Series(np.asarray(arrays["low"], float))
    idx = arrays.get("index")

    atr14 = _atr(H, L, C, 14).replace(0.0, np.nan)
    atr100 = _atr(H, L, C, 100).replace(0.0, np.nan)
    feats = {
        # momentum, in ATR units (comparable across price levels / eras)
        "mom_5":    (C - C.shift(5)) / atr14,
        "mom_20":   (C - C.shift(20)) / atr14,
        # volatility regime: absolute level + expansion vs the slow baseline
        "atr_norm": atr14 / C,
        "atr_ratio": atr14 / atr100,
        # trend strength (rolling corr of close vs time, like the GainzAlgo port)
        "trend_20": C.rolling(20, min_periods=20).corr(
            pd.Series(np.arange(len(C), dtype=float))),
        # where price sits in the recent 20-bar range (0 = low, 1 = high)
        "range_pos": (C - L.rolling(20, min_periods=1).min())
                     / (H.rolling(20, min_periods=1).max()
                        - L.rolling(20, min_periods=1).min()).replace(0.0, np.nan),
    }
    # ── prior-day S/R distance (2026-08-11 causal-feature probe, pre-registered
    #    survivor — the ONLY family that cleared the causal bar; volume/candle-body
    #    families all failed). Prior session's high/low/close held CONSTANT across
    #    today's bars, distance to current close in ATR units. Session boundaries
    #    from arrays["day_id"] (load_master_arrays) when present, else derived from
    #    the index's calendar date. Functions of a fixed prior-day level + the
    #    CURRENT close, so — like every other market column here — row i is "as of
    #    bar i's close"; entry_features_causal lags them one bar same as the rest.
    day_id = arrays.get("day_id")
    if day_id is None and idx is not None:
        day_id = pd.factorize(pd.DatetimeIndex(idx).date)[0]
    if day_id is not None:
        day_id = pd.Series(np.asarray(day_id), index=C.index)
        day_df = pd.DataFrame({"day": day_id, "h": H, "l": L, "c": C})
        daily = day_df.groupby("day").agg(day_high=("h", "max"),
                                          day_low=("l", "min"),
                                          day_close=("c", "last"))
        prior = daily.shift(1)                      # PREVIOUS session's levels
        prior_on_bars = prior.reindex(day_id.to_numpy()).set_index(C.index)
        pdh = prior_on_bars["day_high"]
        pdl = prior_on_bars["day_low"]
        pdc = prior_on_bars["day_close"]
        feats["dist_pdh_atr"] = (C - pdh) / atr14
        feats["dist_pdl_atr"] = (C - pdl) / atr14
        feats["dist_pdc_atr"] = (C - pdc) / atr14
        # touch_count: how many of the last 20 bars traded within 0.25 ATR of the
        # PRIOR day's high/low (a proxy for "this level is being actively tested")
        near_h = (H.sub(pdh).abs() <= 0.25 * atr14).astype(float)
        near_l = (L.sub(pdl).abs() <= 0.25 * atr14).astype(float)
        feats["touch_count"] = (near_h + near_l).rolling(20, min_periods=1).sum()
    if idx is not None:
        tod = (idx.hour * 60 + idx.minute) / 1440.0 * 2 * np.pi
        feats["tod_sin"] = pd.Series(np.sin(tod), index=C.index)
        feats["tod_cos"] = pd.Series(np.cos(tod), index=C.index)
        feats["dow"] = pd.Series(idx.dayofweek.astype(float), index=C.index)
    X = pd.DataFrame(feats)
    X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return X.to_numpy(float), list(X.columns)


_CLOCK_FEATS = {"tod_sin", "tod_cos", "dow"}


def entry_features_causal(arrays):
    """entry_features shifted so row i is safe to read at bar i's OPEN:
    market features (built from bar closes) come from bar i-1; clock features
    (known at the open) stay at bar i. Fixes the one-bar intrabar look-ahead
    (found 2026-08-10: reading row E leaked the entry bar's own H/L/C)."""
    F, names = entry_features(arrays)
    Fc = F.copy()
    mkt = [j for j, nm in enumerate(names) if nm not in _CLOCK_FEATS]
    Fc[1:, mkt] = F[:-1, mkt]
    Fc[0, mkt] = F[0, mkt]
    return Fc, names


# ── stats in the engine's exact shape ──────────────────────────────────────────
def _stats(pnls):
    pnls = np.asarray(list(pnls), float)
    n = len(pnls)
    wins = pnls[pnls > 0]; losses = pnls[pnls < 0]
    gw = float(wins.sum()); gl = float(-losses.sum())
    cum = np.cumsum(pnls) if n else np.array([0.0])
    # Seed the running peak at flat starting equity (0.0) so a curve that is underwater
    # from trade 1 reports its true drawdown — matches engine/mp_worker _apply_costs.
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return {
        "total_pnl": float(pnls.sum()), "num_trades": int(n),
        "win_rate": float(100.0 * len(wins) / n) if n else 0.0,
        "profit_factor": (gw / gl) if gl > 1e-9 else (float("inf") if gw > 0 else 0.0),
        "max_drawdown": float((cum - peak).min()) if n else 0.0,
        "avg_pnl": float(pnls.mean()) if n else 0.0,
        "wins": int(len(wins)), "losses": int(len(losses)),
        # v73.7x: the R unit. avg_loss is a POSITIVE magnitude, as validate has always
        #   stored it on the lockbox block. Every per-stretch block (RAW is_rng / wf_rng /
        #   lockbox and the GATE / TILT / HYBRID blocks) now carries it, so DD (R) - the
        #   drawdown in units of the average losing trade - can be read instead of derived.
        "avg_win": (float(wins.mean()) if len(wins) else None),
        "avg_loss": (float(-losses.mean()) if len(losses) else None),
    }


def _risk_adj(pnls, yrs):
    """Per-block SHARPE / SORTINO scalars for the GATE / TILT / HYBRID columns.

    v73.7x: delegates to analytics.sharpe_from_pnls / sortino_from_pnls - the SAME
    arithmetic run_backtest and a validate use - instead of the private copy that
    lived here (sample n-1 deviation, downside from deviations about the mean). With
    three Sortinos on the site (this one, the engine per-trade one, and the web curve
    read) the same row label meant three different things across the 1E tabs. Now
    one. Returns (sharpe, sortino); each None - never 0 or inf - when there is nothing
    honest to measure (too few trades, no window, no dispersion)."""
    from .analytics import sharpe_from_pnls as _shp, sortino_from_pnls as _sop
    p = list(np.asarray(pnls, float))
    return _shp(p, yrs), _sop(p, yrs)


# ── ONE THREAD PER FIT (2026-09-08) ─────────────────────────────────────────────
# The gate refits every 25 trades as it walks a trade list, so a validate makes a few
# thousand fits on a few hundred to a few thousand rows each. With n_jobs=-1 every one of
# those fits spun up a joblib process pool (RandomForest / ExtraTrees) or twenty OpenMP
# threads (XGBoost) and tore them down again. Profiled on a 2.5-year NQ 5m validate:
# gate_validate was 1,360 s of the 1,970 s total, and of that ~750 s was XGBoost's
# per-round thread churn and ~560 s was joblib creating and terminating pools - two
# thirds of the whole validate spent starting workers, not fitting. With five runner
# processes sharing the box the oversubscription made it worse still (the same stage
# ran 6x slower on a loaded machine than an idle one). The surrogate module pinned
# n_jobs=1 for exactly this reason (see its docstring); the gate now does the same.
# Results are unchanged: sklearn forests are deterministic in n_jobs given random_state,
# and XGBoost hist is deterministic in nthread. Verified on the fixture before shipping.
_GATE_N_JOBS = 1

def _make_model(name, seed):
    """Gate-model zoo. All shallow/regularized on purpose: training sets are a few
    hundred trades, and an expressive model would memorize them. Uniform Pipeline
    (scaler is a no-op for the trees, harmless) so fit(clf__sample_weight=…) works
    for every member."""
    name = str(name or "").lower()
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    if name in ("logistic", "logit", "lr"):
        from sklearn.linear_model import LogisticRegression
        clf = LogisticRegression(max_iter=500, C=1.0, random_state=int(seed))
    elif name in ("rf", "forest", "random_forest", "randomforest"):
        from sklearn.ensemble import RandomForestClassifier
        clf = RandomForestClassifier(n_estimators=100, max_depth=4,
                                     min_samples_leaf=10, n_jobs=_GATE_N_JOBS,
                                     random_state=int(seed))
    elif name in ("boosted", "xgb", "xgboost", "hgb", "gbt"):
        # literal XGBoost (installed 2026-07-02, owner-approved); sklearn
        # HistGradientBoosting stays as the automatic fallback so the gate
        # still works on a machine without the package.
        try:
            from xgboost import XGBClassifier
            clf = XGBClassifier(max_depth=3, n_estimators=100, learning_rate=0.1,
                                tree_method="hist", n_jobs=_GATE_N_JOBS, verbosity=0,
                                random_state=int(seed))
            impl = "xgboost"
        except ImportError:
            from sklearn.ensemble import HistGradientBoostingClassifier
            clf = HistGradientBoostingClassifier(max_depth=3, max_iter=100,
                                                 learning_rate=0.1,
                                                 random_state=int(seed))
            impl = "hgb-fallback"
        from sklearn.pipeline import Pipeline as _P
        pipe = _P([("sc", StandardScaler()), ("clf", clf)])
        pipe._gate_impl = impl
        return pipe
    elif name in ("tree", "dtree", "decision_tree"):
        # v67.1 (owner: more models for a better filter). A SHALLOW single tree. It will not
        # out-predict XGBoost, but it is the only member of the zoo whose rules can be read
        # and re-typed into Pine/NinjaScript - "skip when ATR ratio < 0.8 and after 2pm".
        from sklearn.tree import DecisionTreeClassifier
        clf = DecisionTreeClassifier(max_depth=3, min_samples_leaf=25,
                                     random_state=int(seed))
    elif name in ("et", "extra_trees", "extratrees"):
        # Extremely-randomised trees: same family as RF but splits are drawn at random,
        # which decorrelates the ensemble. Cheap, and a genuinely different bias to RF.
        from sklearn.ensemble import ExtraTreesClassifier
        clf = ExtraTreesClassifier(n_estimators=200, max_depth=5,
                                   min_samples_leaf=15, n_jobs=_GATE_N_JOBS,
                                   random_state=int(seed))
    else:
        raise ValueError(
            f"unknown gate model '{name}' (supported: logistic, rf, boosted/xgb, "
            f"tree, et, mlp, gam)")
    return Pipeline([("sc", StandardScaler()), ("clf", clf)])


# ── the gate itself ────────────────────────────────────────────────────────────
def gate_trades(arrays, trades, model="logistic", threshold=0.50,
                min_history=30, refit_every=25, seed=42, feats=None):
    """Walk the trade list chronologically; keep/skip each trade by the model's
    profit-weighted win-probability, trained only on trades completed before its
    entry.

    Training samples are WEIGHTED by |pnl| (de Prado's practice): a rare big
    winner counts for more than many small losers, so P >= 0.5 approximates
    "positive expected value", not "wins more often than not" — critical for
    low-win-rate / big-winner strategies (ENGU wins ~32% of the time on purpose).

    arrays : the load_master_arrays dict the backtest ran on (same slice!).
    trades : [(entry_bar, exit_bar, pnl), ...] — pnl NET (gate after costs so the
             model learns net wins, the thing that matters).
    Returns {"trades": kept, "stats": gated headline stats, "summary": {...}}
    or None if there's nothing to gate.
    """
    if not trades:
        return None
    T = [(int(t[0]), int(t[1]), float(t[2])) for t in trades if len(t) >= 3]
    T.sort(key=lambda t: t[0])                      # chronological by entry
    E = np.array([t[0] for t in T]); Xi = np.array([t[1] for t in T])
    P = np.array([t[2] for t in T]); y = (P > 0).astype(int)
    n = len(T)

    F = feats if feats is not None else entry_features_causal(arrays)[0]
    nb = len(F)
    Ecl = np.clip(E, 0, nb - 1)                     # guard odd bar indices
    X = F[Ecl]

    mdl = None; fitted_on = -1
    keep = np.ones(n, bool)
    prob = np.full(n, np.nan)
    warmup = 0; n_fits = 0; degenerate = 0
    thr = float(threshold)

    for k in range(n):
        done = Xi[:k] < E[k]                        # finished strictly before entry
        nd = int(done.sum())
        if nd < int(min_history):
            warmup += 1                             # bouncer off duty: pass through
            continue
        if mdl is None or (nd - fitted_on) >= int(refit_every):
            ytr = y[:k][done]
            if np.unique(ytr).size < 2:             # all past wins / all past losses:
                degenerate += 1                     # nothing learnable — pass through
                continue
            mdl = _make_model(model, seed)
            # |pnl| sample weights: learn "which trades MATTER", not raw frequency
            mdl.fit(X[:k][done], ytr,
                    clf__sample_weight=np.abs(P[:k][done]) + 1e-9)
            fitted_on = nd; n_fits += 1
        p = float(mdl.predict_proba(X[k:k + 1])[0, 1])
        prob[k] = p
        if p < thr:
            keep[k] = False

    kept = [T[i] for i in range(n) if keep[i]]
    skipped_pnls = P[~keep]
    before = _stats(P); after = _stats([t[2] for t in kept])
    # 3B equity overlay (stack §7 item 8): both curves on the SAME trade-sequence
    # grid — the gated curve steps flat where the bouncer skipped — so the report
    # can overlay them directly. POINTS, not $; the web layer applies the multiplier.
    from .analytics import downsample_curve
    cum_u = np.cumsum(P)
    cum_g = np.cumsum(np.where(keep, P, 0.0))
    return {
        "trades": kept,
        "stats": after,
        "keep": keep.copy(),          # top level only — never persisted, unlike summary
        "prob": prob.copy(),          # top level only — the cut-off sweep reuses these
        "summary": {
            "model": str(model),
            "model_impl": getattr(mdl, "_gate_impl", str(model)),
            "threshold": thr,
            "min_history": int(min_history), "refit_every": int(refit_every),
            "n_fits": int(n_fits), "warmup": int(warmup),
            "degenerate": int(degenerate),
            "n_total": int(n), "n_kept": int(len(kept)),
            "n_skipped": int(n - len(kept)),
            "skipped_pnl": float(skipped_pnls.sum()),   # what the bouncer turned away
            "skipped_wr": (float(100.0 * (skipped_pnls > 0).sum() / len(skipped_pnls))
                           if len(skipped_pnls) else None),
            "ungated": before, "gated": after,
            "equity": {"cum_ungated": downsample_curve(cum_u),
                       "cum_gated": downsample_curve(cum_g),
                       "n": int(n)},
        },
    }


# ── gate VALIDATE: choose the gate honestly, then one look at the lockbox ─────
def _slice_stats(entry_ts, pnls, t0=None, t1=None):
    """Stats over trades whose ENTRY falls in [t0, t1) (None = open end)."""
    m = np.ones(len(pnls), bool)
    if t0 is not None:
        m &= entry_ts >= t0
    if t1 is not None:
        m &= entry_ts < t1
    return _stats(np.asarray(pnls, float)[m])


def _rec(s):
    """Recovery factor = profit per point of drawdown — the fair gated-vs-ungated
    yardstick: a gate trades LESS, so raw total PnL structurally favours ungated,
    but equal-risk sizing scales with drawdown. Positive-pnl/zero-dd → big."""
    dd = abs(s.get("max_drawdown") or 0.0)
    p = s.get("total_pnl") or 0.0
    return (p / dd) if dd > 1e-9 else (999.0 if p > 0 else 0.0)


def _cand_out(c):
    """Web-card shape for one gate_validate candidate: summary stats, plus (v64.81) its
    downsampled full-span gated equity curve when one was built — so the UI can overlay
    all 9 candidates, not just the chosen one. Equity is omitted, not an error, for a
    candidate whose curve build failed (see the try/except in gate_validate)."""
    d = {"model": c["model"], "threshold": c["threshold"],
        "kept_pre": c["kept_pre"],
        "pre_pnl": c["pre"]["total_pnl"],
        "pre_pf": c["pre"]["profit_factor"],
        "pre_wr": c["pre"]["win_rate"],
        "pre_rec": round(_rec(c["pre"]), 2),
        "eligible": c["eligible"]}
    # v73.x (1E scatter): the pre block's risk-adjusted scalars ride along flattened,
    # like the other pre_* fields this card shape already carries.
    if c["pre"].get("sharpe") is not None:
        d["pre_sharpe"] = c["pre"]["sharpe"]
    if c["pre"].get("sortino") is not None:
        d["pre_sortino"] = c["pre"]["sortino"]
    if "equity" in c:
        d["equity"] = c["equity"]
    # v64.98 (owner ask): every candidate's LOCKBOX and FULL-RUN stat blocks, so the 2C
    #   matrix can show profit factor / win % / trade count / a MEASURED drawdown for all
    #   nine variants on every period — not just dollars read off a downsampled curve
    #   (~18 points across the held-out year, which understates drawdown badly).
    #
    #   THIS DOES NOT WEAKEN THE ONE-LOOK RULE. Selection happens above on PRE-LOCKBOX
    #   recovery alone and is already final by the time these are attached; nothing here
    #   is read by the chooser. What the rule forbids is PICKING with lockbox knowledge,
    #   not REPORTING it afterwards — and the alternative (publishing only the winner's
    #   held-out result) hides exactly the evidence needed to judge whether a model FAMILY
    #   generalises, which is the owner's stated reason for wanting it.
    for _k in ("lockbox", "full", "is_rng", "wf_rng", "wf_lb"):
        if isinstance(c.get(_k), dict):
            s = c[_k]
            d[_k] = {"total_pnl": s.get("total_pnl"), "num_trades": s.get("num_trades"),
                     "profit_factor": s.get("profit_factor"), "win_rate": s.get("win_rate"),
                     "max_drawdown": s.get("max_drawdown"), "avg_pnl": s.get("avg_pnl"),
                     "rec": round(_rec(s), 2),
                     # v73.x (1E scatter): risk-adjusted scalars per block — absent, not
                     # null, when the block could not honestly measure them.
                     **({"sharpe": s["sharpe"]} if s.get("sharpe") is not None else {}),
                     **({"sortino": s["sortino"]} if s.get("sortino") is not None else {})}
    return d


def gate_validate(arrays, trades, gates=("logistic", "rf", "xgb", "tree", "et"),
                  thresholds=(0.45, 0.50, 0.55, 0.60), lockbox_months=12,
                  min_kept=50, min_keep_frac=0.10, windows=4, min_history=30,
                  refit_every=25, wf_from=None, wf_to=None,
                  seed=42, lb_from=None, keel=True, lb_tail_cap=LB_TAIL_CAP,
                  keel_version=None, mtm=None, full_out=None):
    """The honest way to pick a gate (board 4.10, ROADMAP #25).

    Discipline, by construction:
      • the last `lockbox_months` are RESERVED: every candidate (model x cut-off)
        is ranked ONLY on its pre-lockbox results;
      • the winner gets exactly ONE look at the lockbox — and the lockbox numbers
        of the losing candidates never leave this function, so lockbox-shopping
        is impossible by design;
      • the gate model itself trains rolling on past trades only (gate_trades),
        so even the lockbox slice mirrors live behaviour;
      • 'ungated' (take every trade) is always candidate #0 — if no gate beats
        it pre-lockbox, the verdict says so and the one-look is skipped.

    Returns a compact json-safe dict for the web card.

    lb_tail_cap (2026-09-13): lockbox points per ML line for the 1A funnel's dense
      lockbox tail (analytics.lockbox_tail); 0 turns the tails off and leaves the output
      exactly as it was before they existed. Reporting only - nothing here is read by
      the chooser, and the saved 300-point curves are untouched.
    keel_version: pin the KEEL row's version (a backfill replaying an old run needs the
      version that run saved); None = ml_keel.VALIDATE_VERSION, as before.
    mtm (owner item 51, augur_engine/stretch_dd.py): None (the default) changes nothing. A
      stretch_dd.gate_ctx dict adds dd_pct_peak / dd_usd / dd_marked - DD% from peak and the
      worst $ drawdown of the block's daily curve valued at each session close - to every
      ungated / candidate / tilt / hybrid / KEEL stretch block that passes its to-the-cent net
      check (KEEL from board 171, valued at its own per-trade sizes like a tilt), and each hybrid
      block also carries dd_sz {redeploy, equaldd: {f, the three keys}} - the same reading at the
      size the COMPARE board gives those two rows (stretch_dd.page_size_factor). Computed after
      every block exists, from the same trades: nothing the chooser reads moves, and a failure is
      written to mtm["report"], never raised.
    """
    if not trades:
        return None
    idx = arrays["index"]
    T = sorted([(int(t[0]), int(t[1]), float(t[2])) for t in trades if len(t) >= 3],
               key=lambda t: t[0])

    # full_out (owner 12-11, tools/run_rows_series.py): None (the default) changes nothing. A dict
    #   receives "T" (entry bar, exit bar of every trade, in the order every curve below steps
    #   through them) and "rows": one (kind, the row's saved <=300-point list, its FULL
    #   one-step-per-trade cumulative) per gate / tilt / hybrid / KEEL row. The run doc keeps the
    #   300-point curves (the 1 MiB doc cap); the full curves leave only through this dict, for a
    #   side doc. Reporting only - nothing the chooser reads is touched, and a failure is swallowed.
    def _full(kind, row, cf):
        try:
            if isinstance(full_out, dict) and cf is not None and isinstance(row.get("equity"), dict):
                full_out.setdefault("rows", []).append(
                    (kind, row["equity"].get("cum"), np.asarray(cf, float).copy()))
        except Exception:
            pass
    if isinstance(full_out, dict):
        full_out["T"] = [(t[0], t[1]) for t in T]
    nb = len(idx)
    entry_ts = np.array([idx[min(t[0], nb - 1)] for t in T])
    pnls_all = np.array([t[2] for t in T], float)
    # v64.69 (owner): honour the matrix's exact lockbox cutoff (lb_from) when the validate pipeline
    #   passes it, so the gate's lockbox uses the SAME boundary as the 1E matrix. Without it the
    #   gate inherited the last bar's time-of-day and split the first lockbox day (2025-06-30) to
    #   the wrong side — one boundary trade — making the gate's LB disagree with the matrix's.
    if lb_from:
        lb_start = pd.Timestamp(lb_from)
        if lb_start.tzinfo is None:                                  # the data index is tz-aware
            _tz = getattr(idx, "tz", None) or getattr(pd.Timestamp(idx[-1]), "tzinfo", None)
            if _tz is not None:                                      # match it, else the >= throws
                lb_start = lb_start.tz_localize(_tz)                 # and the whole gate is swallowed
    else:
        lb_start = idx[-1] - pd.DateOffset(months=int(lockbox_months))
    t_first = entry_ts.min()

    # v73.x (1E MATRIX scatter): every stat block below also carries "sharpe" and
    # "sortino" scalars so the ALL-tab scatter/parallel views can place GATE / TILT /
    # HYBRID columns on those axes (only RAW configs save an equity curve to derive
    # them from client-side). Annualised on each block's own calendar window — the
    # same window the block's dollars are measured over.
    def _blk_yrs(t0, t1):
        a = pd.Timestamp(t0 if t0 is not None else t_first)
        b = pd.Timestamp(t1 if t1 is not None else idx[-1])
        try:
            sec = (b - a).total_seconds()
        except Exception:
            return None
        return (sec / (365.25 * 86400.0)) if sec > 0 else None

    def _sl(ts, ps, t0=None, t1=None):
        m = np.ones(len(ps), bool)
        if t0 is not None:
            m &= ts >= t0
        if t1 is not None:
            m &= ts < t1
        sub = np.asarray(ps, float)[m]
        s = _stats(sub)
        sh, so = _risk_adj(sub, _blk_yrs(t0, t1))
        if sh is not None:
            s["sharpe"] = round(sh, 3)
        if so is not None:
            s["sortino"] = round(so, 3)
        return s

    # ── item 51 (stretch_dd): with `mtm` set, every row's stretch blocks are REGISTERED here as
    #   they are built - (block, member mask over T, per-trade weight over T, t0, t1) - and valued
    #   once, after the whole result exists (_dd_finish, right before each return). With mtm None
    #   nothing is registered and _dd_finish returns at once. ──
    _dd_reg = []
    _dd_hyb = []                 # board 171: (hybrid row, keep mask, weights) for the sized readings

    def _dd_add(row, mask, weights):
        if mtm is None or not isinstance(row, dict):
            return
        for _k, (_a, _b) in (("pre", (None, lb_start)), ("lockbox", (lb_start, None)),
                             ("full", (None, None)), ("is_rng", (None, wf0)),
                             ("wf_rng", (wf0, wf1)), ("wf_lb", (wf0, None))):
            if isinstance(row.get(_k), dict):
                _dd_reg.append((row[_k], mask, weights, _a, _b))

    def _dd_finish(out):
        if mtm is None:
            return
        try:
            from .stretch_dd import gate_pass
            for _k, (_a, _b) in (("ungated_pre", (None, lb_start)), ("ungated_lockbox", (lb_start, None)),
                                 ("ungated_full", (None, None)), ("ungated_is", (None, wf0)),
                                 ("ungated_wf", (wf0, wf1)), ("ungated_wf_lb", (wf0, None))):
                if isinstance(out.get(_k), dict):
                    _dd_reg.append((out[_k], None, None, _a, _b))
            # board 171: each hybrid stretch again at the REDEPLOY / EQUAL DD size the COMPARE board
            #   gives it (a holder block per size, valued with weights x f), stored after the pass
            _sz_keep = []
            try:
                from .stretch_dd import sized_regs
                _bnd = {"pre": (None, lb_start), "lockbox": (lb_start, None), "full": (None, None),
                        "is_rng": (None, wf0), "wf_rng": (wf0, wf1), "wf_lb": (wf0, None)}
                for _hr, _hm, _hw in _dd_hyb:
                    _r2, _k2 = sized_regs(_hr, out, _hm, _hw, len(T), _bnd)
                    _dd_reg.extend(_r2)
                    _sz_keep.extend(_k2)
            except Exception as _sze:
                _sz_keep = []
                mtm["sized_error"] = "%s: %s" % (type(_sze).__name__, str(_sze)[:200])
            gate_pass(mtm, arrays, trades, len(T), _dd_reg)
            if _sz_keep:
                from .stretch_dd import sized_store
                _ns = sized_store(_sz_keep)
                if isinstance(mtm.get("report"), dict):
                    mtm["report"]["sized"] = {"stored": int(_ns), "asked": len(_sz_keep)}
        except Exception as _dde:                         # a reporting extra never fails the gate
            # keep what the pass already counted (blocks keyed so far, refusals): the error joins it
            _rep = mtm.get("report") if isinstance(mtm.get("report"), dict) else {}
            _rep["error"] = "%s: %s" % (type(_dde).__name__, str(_dde)[:200])
            mtm["report"] = _rep
        try:
            from .stretch_dd import DD_KEYS
            # _cand_out copied each candidate's blocks before this pass: carry the keys over (after a
            #   pass that raised part way too, so a keyed candidate block never differs from its card)
            for _c, _co in zip(cands, out.get("candidates") or []):
                for _k in ("lockbox", "full", "is_rng", "wf_rng", "wf_lb"):
                    _b0, _b1 = _c.get(_k), (_co.get(_k) if isinstance(_co, dict) else None)
                    if isinstance(_b0, dict) and isinstance(_b1, dict):
                        for _kk in DD_KEYS:
                            if _kk in _b0 and _kk not in _b1:
                                _b1[_kk] = _b0[_kk]
        except Exception as _dde:
            if isinstance(mtm.get("report"), dict):
                mtm["report"]["copy_error"] = "%s: %s" % (type(_dde).__name__, str(_dde)[:200])

    # v65.0 (owner): the pre-lockbox stretch also gets split at the WALK-FORWARD boundary the
    #   1C/2B folds use, so 2C can be read over the SAME DATE RANGES as the config matrix. This
    #   is a calendar split, not a claim that the filter has an in-sample phase — the filter is
    #   retrained as it goes and is out-of-sample on every trade either way. It exists purely so
    #   "how did the filter do during the walk-forward years" can be compared like for like
    #   against the ungated champion over those same years.
    def _loc(t):
        if t is None:
            return None
        ts = pd.Timestamp(t)
        if ts.tzinfo is None:
            _tz2 = getattr(idx, "tz", None) or getattr(pd.Timestamp(idx[-1]), "tzinfo", None)
            if _tz2 is not None:
                ts = ts.tz_localize(_tz2)
        return ts
    wf0, wf1 = _loc(wf_from), _loc(wf_to)
    if wf1 is not None and lb_start is not None and wf1 > lb_start:
        wf1 = lb_start                                     # folds never reach into the lockbox
    _rng = (wf0 is not None and wf1 is not None and wf1 > wf0)

    # v66.5 (owner-approved 2026-08-03, found by the ES 1m clean test): the eligibility floor is
    #   now PROPORTIONAL, not a flat 50. On ES 1m the old floor let rf@0.60 through on 67 kept
    #   trades, where its tiny sample posted the best MAR on the board (12.21) -- so the MAR floor
    #   crowned it, and in the held-out year it took ONE trade and lost money. A ratio computed on
    #   almost nothing is not evidence. A variant must now keep at least `min_kept` AND at least
    #   `min_keep_frac` of the ungated pre-lockbox trades to be crownable.
    feats = entry_features_causal(arrays)[0]                # compute once, reuse 9x
    ung_pre = _sl(entry_ts, pnls_all, None, lb_start)
    ung_pre_n = int(ung_pre.get("num_trades") or 0)
    _min_keep = max(int(min_kept),
                    int(round(float(min_keep_frac) * max(1, int(ung_pre_n)))))
    ung_lb = _sl(entry_ts, pnls_all, lb_start, None)
    ung_full = _sl(entry_ts, pnls_all, None, None)
    ung_is = _sl(entry_ts, pnls_all, None, wf0) if _rng else None
    ung_wf = _sl(entry_ts, pnls_all, wf0, wf1) if _rng else None
    from .analytics import downsample_curve                # shared w/ gate_trades' own curve

    # ── LOCKBOX TAILS for the 1A funnel (2026-09-13, analytics.lockbox_tail) ──────────
    #   Every ML curve below is ONE 300-point stride sample of the whole run, which leaves
    #   the held-out year about 20 points - drawn as straight strokes once the funnel gives
    #   the lockbox a quarter of the width. Each row now also carries a dense sample of just
    #   its lockbox stretch. The door is the UNGATED pre-lockbox trade count: every curve
    #   here is on the same one-step-per-trade grid (a skipped trade steps flat), so trade
    #   i0 is the first lockbox trade on every line, gated or not.
    #   Tails only when the pre-lockbox trades are exactly the leading run of the sorted
    #   list - otherwise a count is not a position and the tail would sit at the wrong spot.
    #   The per-line cap shrinks when a run carries many lines, so all tails together stay
    #   inside LB_TAIL_POINT_BUDGET points (~25 KB) whatever the gate / cut-off grid is - a
    #   hard budget (analytics.lb_tail_line_cap). The default grid (5 gates x 4 cut-offs = 37
    #   lines) keeps the full 80; a grid so wide that the share cannot beat the saved curve's
    #   own lockbox points gets no tails at all rather than a bigger doc.
    _tcap = 0
    try:
        _lead = entry_ts < lb_start
        _tail_ok = bool(lb_tail_cap and ung_pre_n >= 2 and len(pnls_all) > ung_pre_n
                        and _lead[:ung_pre_n].all() and not _lead[ung_pre_n:].any())
        _ncur = len(gates) * len(thresholds) + 3 * len(gates) + 2
        _tcap = lb_tail_line_cap(_ncur, lb_tail_cap) if _tail_ok else 0
    except Exception:
        _tcap = 0

    def _tail(cf, saved, ndp=None):
        """The lockbox tail for one full cumulative curve and its saved points, or None."""
        try:
            if not _tcap or cf is None or not isinstance(saved, list):
                return None
            return lockbox_tail(cf, ung_pre_n, len(saved), _tcap, ndp)
        except Exception:
            return None                                    # reporting only - never fail the gate

    cands = []
    lb_secret = {}                                         # lockbox stats stay HERE
    model_prob = {}                                        # one prob array per model (v66.0 sweep)
    _T_ts = np.array([idx[min(t[0], nb - 1)] for t in T])
    _T_p = np.array([t[2] for t in T], float)
    for m in gates:
        # ONE walk per model (v67.1). threshold=0.0 keeps everything, so the walk is a pure
        #   scoring pass; every cut-off below is then a mask over those scores.
        g0 = gate_trades(arrays, T, model=m, threshold=0.0,
                         min_history=min_history, refit_every=refit_every,
                         seed=seed, feats=feats)
        if g0 is None:
            continue
        _prob = np.asarray(g0.get("prob"), float) if g0.get("prob") is not None else None
        if _prob is not None and len(_prob) == len(T):
            model_prob[m] = _prob
        _impl = g0["summary"].get("model_impl", str(m))
        for th in thresholds:
            if _prob is None or len(_prob) != len(T):
                continue
            cand_keep = ~(_prob < float(th))       # NaN (warm-up) passes through, as the gate does
            k_ts = _T_ts[cand_keep]
            k_p = _T_p[cand_keep]
            pre = _sl(k_ts, k_p, None, lb_start)
            key = f"{m}@{th:.2f}"
            lb_secret[key] = (_sl(k_ts, k_p, lb_start, None), k_ts, k_p, cand_keep)
            cand = {"model": str(m), "threshold": float(th),
                    "impl": _impl,
                    "kept_pre": int(pre["num_trades"]),
                    "pre": pre, "eligible": pre["num_trades"] >= _min_keep,
                    # v64.98: measured (not curve-derived) lockbox + full-run blocks for
                    #   the report. Computed from the trades already gated above — no extra
                    #   backtest — and attached AFTER selection, which reads only "pre".
                    "lockbox": lb_secret[key][0],
                    "full": _sl(k_ts, k_p, None, None),
                    "is_rng": (_sl(k_ts, k_p, None, wf0) if _rng else None),
                    "wf_rng": (_sl(k_ts, k_p, wf0, wf1) if _rng else None),
                    # v65.5 (owner: "is there a way to fix this so its accurate?"): the
                    #   walk-forward years THROUGH the held-out year is the one span the UI
                    #   could not measure exactly -- contiguous, but matching no saved block,
                    #   so its drawdown had to be read off ~18 points of a downsampled curve,
                    #   which understates. Measured here instead; every contiguous combination
                    #   the SAMPLE toggles can produce now has a real drawdown behind it.
                    "wf_lb": (_sl(k_ts, k_p, wf0, None) if _rng else None)}
            # v64.81 (owner): downsampled gated equity curve for EVERY candidate (not just
            #   the chosen one), full pre+lockbox span, same trade-order grid as the chosen
            #   candidate's out["equity"] below — so the UI can overlay all 9. Additive only:
            #   built from the trades already computed above (no new backtests), never
            #   changes selection/verdict, and only the curve leaves this function — the
            #   losing candidates' LOCKBOX STATS stay in lb_secret and are never exposed.
            #   Whole-number points (same convention as the full-population 2A config
            #   curves in optimize.py/auto.py) to keep the Firestore doc small.
            _cf = None
            try:
                if cand_keep is not None and len(cand_keep) == len(pnls_all):
                    _kc = np.asarray(cand_keep, bool)
                    _cf = np.cumsum(np.where(_kc, pnls_all, 0.0))
                    cand["equity"] = {
                        "cum": downsample_curve(_cf, cap=300, ndp=None),
                        "n": int(len(pnls_all)),
                    }
            except Exception:
                pass                                        # defensive: never fail the gate
            # 2026-09-13: the dense lockbox tail rides INSIDE equity, so _cand_out carries it
            #   to the card with the curve it belongs to. Its own try: a tail failure must
            #   never cost the candidate its curve.
            try:
                if _cf is not None and isinstance(cand.get("equity"), dict):
                    _lt = _tail(_cf, cand["equity"]["cum"])
                    if _lt is not None:
                        cand["equity"]["lb_tail"] = _lt
            except Exception:
                pass
            _full("candidates", cand, _cf)
            _dd_add(cand, cand_keep, None)                  # item 51 (no-op unless mtm)
            cands.append(cand)

    # ── TILT VARIANTS (v67.2, ORB item 171 — owner: "run it as an auto-validate so I can see it") ──
    #   The gate above is a CUT: under the cut-off a trade is deleted. These are the same model
    #   scores spent as a SIZE TILT instead — every trade is still taken, just bigger or smaller.
    #   That matters because a cut bets the whole trade on the model being right, and when a model
    #   fails forward the cut amputates winners it cannot get back; a tilt only mis-SIZES them.
    #
    #   FREE: no new model walks. These reuse the scores already computed above.
    #
    #   Deliberately NOT candidates and NOT crownable. They live in their own block so that
    #   (a) the pre-registered selection rule is untouched — nothing here can win the crown, and
    #   (b) the cut-off sweep chart stays honest (a tilt has no cut-off to plot).
    #   Adopting one would need its own pre-registration, exactly like the MAR floor rule did.
    #
    #   Schemes are a-priori, nothing fitted: the 2x/1x/0.5x tier shape is lifted from the
    #   validated time-of-day tilt, and its 45%/55% break-points are the gate's own grid values.
    #   Capital-matched by MEAN WEIGHT over the PRE-LOCKBOX trades only (so the book carries the
    #   same average size as the ungated baseline and no held-out data touches the sizing), then
    #   capped at 3x — the same cap the risk-parity overlay uses.
    _tilt_schemes = (
        ("tier", lambda p: np.where(p >= 0.55, 2.0, np.where(p >= 0.45, 1.0, 0.5))),
        ("linear", lambda p: np.clip(1.0 + 4.0 * (p - 0.50), 0.25, 3.0)),
    )
    tilts = []
    _pre_m = entry_ts < lb_start
    for m, _pb in model_prob.items():
        _pb = np.asarray(_pb, float)
        if len(_pb) != len(pnls_all):
            continue
        for _sn, _fn in _tilt_schemes:
            try:
                w = np.where(np.isnan(_pb), 1.0, _fn(np.where(np.isnan(_pb), 0.5, _pb)))
                _wp = w[_pre_m]
                if not len(_wp) or float(_wp.mean()) <= 1e-9:
                    continue
                w = np.minimum(w / float(_wp.mean()), 3.0)
                tp = pnls_all * w
                t = {"model": str(m), "scheme": _sn, "crownable": False,
                     "n_trades": int(len(tp)), "kept_pre": int(_pre_m.sum()),
                     "avg_size": round(float(w.mean()), 3),
                     "max_size": round(float(w.max()), 2),
                     # v68.7 (owner: "how many small/medium/large trades did it do?")
                     "sizes": {"small": int((w < 0.75).sum()),
                               "normal": int(((w >= 0.75) & (w <= 1.5)).sum()),
                               "big": int((w > 1.5).sum()), "dropped": 0},
                     # v68.9 (owner: "we dont see what the bouncer level is"): the exact size
                     #   rule this column used, so the UI never leaves it to guesswork.
                     "rule": ("0.5x under 45% | 1x 45-55% | 2x over 55%" if _sn == "tier"
                              else "slides 0.25x to 3x, 1x at 50%"),
                     "cutoff": None,
                     "pre": _sl(entry_ts, tp, None, lb_start),
                     "lockbox": _sl(entry_ts, tp, lb_start, None),
                     "full": _sl(entry_ts, tp, None, None),
                     "is_rng": (_sl(entry_ts, tp, None, wf0) if _rng else None),
                     "wf_rng": (_sl(entry_ts, tp, wf0, wf1) if _rng else None),
                     "wf_lb": (_sl(entry_ts, tp, wf0, None) if _rng else None)}
                t["pre_rec"] = round(_rec(t["pre"]), 2)
                _cf = None
                try:
                    _cf = np.cumsum(tp)
                    t["equity"] = {"cum": downsample_curve(_cf, cap=300, ndp=None),
                                   "n": int(len(tp))}
                except Exception:
                    pass
                try:                                        # dense lockbox tail (see above)
                    if _cf is not None and isinstance(t.get("equity"), dict):
                        _lt = _tail(_cf, t["equity"]["cum"])
                        if _lt is not None:
                            t["equity"]["lb_tail"] = _lt
                except Exception:
                    pass
                _full("tilts", t, _cf)
                _dd_add(t, None, w)                         # item 51 (no-op unless mtm)
                tilts.append(t)
            except Exception:
                continue                                    # never fail the gate over a tilt row

    # ── selection (v66.2, owner-approved 2026-08-03): NET DOLLARS with an 80% MAR FLOOR. ──
    #   Pure recovery is a ratio and ratios ignore size — on ORB it preferred rf@55 over rf@50
    #   despite rf@50 earning ~$49k more for ~$924 more drawdown ($54 of profit per extra $ of
    #   pain). New rule: among eligible candidates, keep only those whose pre-lockbox recovery
    #   is at least 80% of the best (nothing reckless can win), then take the most pre-lockbox
    #   MONEY among them (ties -> higher recovery). PRE-REGISTERED before any run under it:
    #   decided from ORB run #187's sweep, first CLEAN test = the next strategy validated after
    #   this ships. Still decided on PRE-LOCKBOX data only — the one-look rule is untouched.
    elig = [c for c in cands if c["eligible"]]
    chosen = None
    if elig:
        _mx = max(_rec(c["pre"]) for c in elig)
        _pool = [c for c in elig if _rec(c["pre"]) >= 0.8 * _mx] or elig
        chosen = max(_pool, key=lambda c: (c["pre"]["total_pnl"], _rec(c["pre"])))
    gate_earns = bool(chosen and _rec(chosen["pre"]) > _rec(ung_pre))

    # ── HYBRID VARIANTS (v68.5, owner idea, ORB.md §4.29): gate first, then TILT the survivors.
    #   The floor is PINNED to the crowned gate's own cut-off — no new free parameter, which is
    #   the only floor shape §4.29 found defensible (a floating floor picks noise). One hybrid per
    #   model, sized per-trade like the gate rows: survivors' tilt weights are normalised to MEAN 1
    #   over the SURVIVORS (so the row compares 1-for-1 with the crowned gate's one-lot-per-kept),
    #   capped 3×. Comparison-only, never crownable — same standing as the tilts above.
    hybrids = []
    if chosen is not None:
        _hth = float(chosen["threshold"])
        for m, _pb in model_prob.items():
            _pb = np.asarray(_pb, float)
            if len(_pb) != len(pnls_all):
                continue
            try:
                _pf2 = np.where(np.isnan(_pb), 0.5, _pb)
                keep = ~(_pb < _hth)                       # NaN warm-up passes, as the gate does
                w = np.clip(1.0 + 4.0 * (_pf2 - 0.50), 0.25, 3.0)
                w = np.where(np.isnan(_pb), 1.0, w) * keep
                _wk = w[_pre_m & keep]
                if not len(_wk) or float(_wk.mean()) <= 1e-9:
                    continue
                w = np.minimum(w / float(_wk.mean()), 3.0)
                hp = pnls_all * w
                h_ts, h_p = entry_ts[keep], hp[keep]
                hrow = {"model": str(m), "floor": _hth, "scheme": "linear",
                        "crownable": False,
                        "kept_pre": int((_pre_m & keep).sum()),
                        "n_trades": int(keep.sum()),
                        "max_size": round(float(w.max()), 2),
                        "sizes": {"small": int(((w > 0) & (w < 0.75)).sum()),
                                  "normal": int(((w >= 0.75) & (w <= 1.5)).sum()),
                                  "big": int((w > 1.5).sum()),
                                  "dropped": int((~keep).sum())},
                        "rule": "slides 0.25x to 3x on survivors",
                        "cutoff": float(_hth),
                        "pre": _sl(h_ts, h_p, None, lb_start),
                        "lockbox": _sl(h_ts, h_p, lb_start, None),
                        "full": _sl(h_ts, h_p, None, None),
                        "is_rng": (_sl(h_ts, h_p, None, wf0) if _rng else None),
                        "wf_rng": (_sl(h_ts, h_p, wf0, wf1) if _rng else None),
                        "wf_lb": (_sl(h_ts, h_p, wf0, None) if _rng else None)}
                hrow["pre_rec"] = round(_rec(hrow["pre"]), 2)
                _cf = None
                try:
                    _cf = np.cumsum(np.where(keep, hp, 0.0))
                    hrow["equity"] = {"cum": downsample_curve(_cf, cap=300, ndp=None),
                                      "n": int(len(hp))}
                except Exception:
                    pass
                # Dense lockbox tail. The door is the UNGATED pre-lockbox count (_tail uses
                #   ung_pre_n) - never this row's kept_pre or n_trades. The curve steps once
                #   per trade of the WHOLE list (a dropped trade steps flat), so the lockbox
                #   starts at trade ung_pre_n; kept_pre (2,737 of 3,802 on #384's logistic
                #   hybrid) would put the door years early and stitch pre-lockbox trades in
                #   as "lockbox". The web shipped that bug once.
                try:
                    if _cf is not None and isinstance(hrow.get("equity"), dict):
                        _lt = _tail(_cf, hrow["equity"]["cum"])
                        if _lt is not None:
                            hrow["equity"]["lb_tail"] = _lt
                except Exception:
                    pass
                _full("hybrids", hrow, _cf)
                _dd_add(hrow, keep, w)                      # item 51 (no-op unless mtm)
                if mtm is not None:
                    _dd_hyb.append((hrow, keep, w))         # board 171: + its sized readings
                hybrids.append(hrow)
            except Exception:
                continue

    # -- KEEL (2026-09-06, owner: "create your own ML"): the skill-gated expectancy tilt,
    #   augur_engine/ml_keel.py. ONE row, comparison-only, never crownable - same standing as
    #   the tilt rows above. Its own walk (2 members, refit every 25) - costs about one extra
    #   model walk per validate. Best-effort: a failure leaves an error string in its place.
    keel_row = None
    if keel:
        try:
            from .ml_keel import keel_block, VALIDATE_VERSION
            _kso = {}
            keel_row = keel_block(arrays, T, _sl, lb_start,
                                  wf0 if _rng else None, wf1 if _rng else None,
                                  version=keel_version or VALIDATE_VERSION,
                                  lb_tail_cap=_tcap, sizes_out=_kso)
            keel_row["pre_rec"] = round(_rec(keel_row["pre"]), 2)
            # board 171: the keel is valued daily like a tilt - every trade a member, weighted by its
            #   own size. keel_walk sorts T by entry exactly as T already is, so its sizes line up
            #   with T; checked here anyway, and a mismatch simply leaves the row unvalued.
            _kw = _kso.get("w")
            if (_kw is not None and len(_kw) == len(T)
                    and np.array_equal(np.asarray(_kso.get("E")), np.array([t[0] for t in T]))):
                _full("keel", keel_row, np.cumsum(np.array([t[2] for t in T], float) * np.asarray(_kw, float)))
                _dd_add(keel_row, None, _kw)
        except Exception as _ke:                          # never fail the gate over KEEL
            keel_row = {"error": f"{type(_ke).__name__}: {_ke}"}

    out = {
        "gates": list(gates), "thresholds": [float(t) for t in thresholds],
        "n_candidates": len(cands), "lockbox_months": int(lockbox_months),
        "windows": int(windows), "min_kept": int(min_kept),
        "min_keep_frac": float(min_keep_frac), "min_keep_applied": int(_min_keep),
        "span": [str(pd.Timestamp(t_first).date()), str(idx[-1].date())],
        "lockbox_from": str(pd.Timestamp(lb_start).date()),
        "ungated_pre": ung_pre, "ungated_lockbox": ung_lb,
        "ungated_full": ung_full, "ungated_is": ung_is, "ungated_wf": ung_wf,
        "ungated_wf_lb": (_sl(entry_ts, pnls_all, wf0, None) if _rng else None),
        "wf_range": ([str(pd.Timestamp(wf0).date()), str(pd.Timestamp(wf1).date())] if _rng else None),
        "candidates": [_cand_out(c) for c in cands],
        # v67.2 — comparison-only size-tilt rows (see the block above). Never crownable.
        "tilts": tilts,
        "tilt_rule": "mean_weight_matched_pre_lockbox_cap3",
        # v68.5 — gate-then-tilt hybrids, floor pinned to the crowned cut-off. Never crownable.
        "hybrids": hybrids,
        "hybrid_rule": "floor_pinned_to_crowned_cutoff_survivor_mean1_cap3",
        # 2026-09-06 - KEEL row (ml_keel.py). Comparison-only, never crownable.
        "keel": keel_row,
        "ungated_pre_rec": round(_rec(ung_pre), 2),
        "gate_earns_pre": gate_earns,
        "chosen": None, "lockbox": None,
        "selection_rule": "net_dollars_mar_floor_80_minkeep",   # v66.5 — the UI labels RANK with this
    }
    # ── CUT-OFF SWEEP (v66.0, owner: "where is the plateau?") — reporting only. ──────────
    #   A model's win-probability scores do NOT depend on the cut-off (training never sees the
    #   keep/skip decision), so the 9 gate_trades calls above already priced every possible
    #   cut-off: sweeping is just moving the line through the saved scores. Dense grid,
    #   0.40 -> 0.70 by 0.01. PRE-LOCKBOX curves are honest exploration (same data the pick is
    #   made on); the LOCKBOX curves are HINDSIGHT and the UI labels them so. Nothing here is
    #   read by the selection above — the official candidates and the crown are untouched.
    try:
        thr_grid = [round(0.40 + 0.01 * i, 2) for i in range(31)]
        pre_m = entry_ts < lb_start
        lb_m = ~pre_m
        sweep_models = {}
        for m, pr in model_prob.items():
            if pr is None or len(pr) != len(pnls_all):
                continue
            pn, pr_, pk = [], [], []
            ln, lr = [], []
            for th in thr_grid:
                kmask = ~(pr < th)                     # NaN (warmup) passes through, like the gate
                a = _stats(pnls_all[kmask & pre_m])
                b = _stats(pnls_all[kmask & lb_m])
                pn.append(round(a["total_pnl"], 1)); pr_.append(round(_rec(a), 2))
                pk.append(int(a["num_trades"]))
                ln.append(round(b["total_pnl"], 1)); lr.append(round(_rec(b), 2))
            sweep_models[str(m)] = {"pre_net": pn, "pre_rec": pr_, "pre_kept": pk,
                                    "lb_net": ln, "lb_rec": lr}
        if sweep_models:
            out["cutoff_sweep"] = {"thresholds": thr_grid, "models": sweep_models}
    except Exception:
        pass                                            # reporting only — never fail the gate
    if chosen is None:
        out["verdict"] = "NO ELIGIBLE GATE (all kept too few pre-lockbox trades)"
        _dd_finish(out)
        return out
    key = f"{chosen['model']}@{chosen['threshold']:.2f}"
    ch_lb, ch_ts, ch_p, ch_keep = lb_secret[key]
    out["chosen"] = {"model": chosen["model"], "threshold": chosen["threshold"],
                     "impl": chosen["impl"], "pre": chosen["pre"]}
    # 3B equity overlay for the chosen candidate — full span (pre + lockbox), same
    # shared grid as gate_trades. UI shades the lockbox using out["lockbox_from"].
    from .analytics import downsample_curve
    if ch_keep is not None and len(ch_keep) == len(pnls_all):
        _ku = np.asarray(ch_keep, bool)
        out["equity"] = {"cum_ungated": downsample_curve(np.cumsum(pnls_all)),
                         "cum_gated": downsample_curve(np.cumsum(np.where(_ku, pnls_all, 0.0))),
                         "n": int(len(pnls_all))}
        # 2026-09-13: dense lockbox tail for the chosen gate's line on the 1A funnel, at the
        #   curve's own 1-decimal rounding. cum_ungated / cum_gated / n above stay exactly as
        #   they were. No ungated tail: the funnel never draws cum_ungated, and gateEquityHtml
        #   reads only the cum_* arrays.
        try:
            _lt = _tail(np.cumsum(np.where(_ku, pnls_all, 0.0)), out["equity"]["cum_gated"], ndp=1)
            if _lt is not None:
                out["equity"]["lb_tail_gated"] = _lt
        except Exception:
            pass
    if not gate_earns:
        out["verdict"] = "UNGATED WINS PRE-LOCKBOX — no gate earns its keep; lockbox not opened"
        _dd_finish(out)
        return out

    # ── consistency: chosen vs ungated across chronological pre-lockbox slices ─
    edges = pd.date_range(pd.Timestamp(t_first), pd.Timestamp(lb_start),
                          periods=int(windows) + 1)
    held = 0; wrows = []
    for i in range(int(windows)):
        a, b = edges[i], edges[i + 1]
        gw = _slice_stats(ch_ts, ch_p, a, b)
        uw = _slice_stats(entry_ts, pnls_all, a, b)
        ok = gw["profit_factor"] >= uw["profit_factor"]   # quality, per window
        held += int(ok)
        wrows.append({"from": str(a.date()), "to": str(b.date()),
                      "gated_pf": round(min(gw["profit_factor"], 99), 2),
                      "ungated_pf": round(min(uw["profit_factor"], 99), 2),
                      "held": ok})
    out["consistency"] = {"held": held, "windows": int(windows), "rows": wrows}

    # ── the ONE look at the lockbox (chosen candidate only) ───────────────────
    # 2026-12-24: a gate that skipped NOTHING in the lockbox is the plain strategy, so ">=" is always
    #   true and says nothing about the gate (59 of 174 stored "HELD" labels). It is not "helped".
    lb_skipped = int(ung_lb["num_trades"]) - int(ch_lb["num_trades"])
    lb_helped = lb_skipped > 0 and _rec(ch_lb) >= _rec(ung_lb)      # equal-risk yardstick
    out["lockbox"] = {"gated": ch_lb, "ungated": ung_lb, "skipped": lb_skipped,
                      "gated_rec": round(_rec(ch_lb), 2),
                      "ungated_rec": round(_rec(ung_lb), 2),
                      "helped": bool(lb_helped)}
    out["verdict"] = (("NO LOCKBOX TRADE — nothing shown about the gate" if not ung_lb["num_trades"] else
                       "NO TRADE SKIPPED IN THE LOCKBOX — gate and ungated are the same trades, nothing shown")
                      if lb_skipped == 0 else
                      "LOCKBOX HELD — gate beat ungated on the untouched slice"
                      if lb_helped else
                      "LOCKBOX FAILED — gate lost to ungated out-of-sample (pre-lockbox win was likely fit)")
    _dd_finish(out)
    return out


# ── gate EXPLAIN: which entry features the gate keys on (board 5 · SHAP-style) ──
def gate_explain(arrays, trades, model="logistic", min_history=30, seed=42, top=10):
    """Global feature attribution for the ML gate — the "which inputs does the
    bouncer actually use" panel (board §5 SHAP).

    Trains ONE gate model on ALL completed trades (the as-of-now deployed gate: same
    entry features + |pnl| weighting as gate_trades) and reports, per feature:
      • imp  — PERMUTATION importance: how much the fit degrades (Δ log-loss) when
               that one input is shuffled. Model-agnostic, so it's directly
               comparable across logistic / rf / xgb — the honest "how hard the gate
               leans on this input" number.
      • rel  — imp scaled 0..1 (for the bar chart).
      • native — the model's own importance (|coef| logistic / feature_importances_
               trees), as a cross-check.
      • dir  — +1 if a HIGHER value pushes P(win) UP (gate tends to KEEP), -1 if it
               pushes DOWN (SKIP), 0 if flat.

    If the optional `shap` package is installed, TREE gates (rf/xgb) use real SHAP
    values (TreeExplainer mean|value|) for importance + direction; otherwise the
    permutation importance above stands in — so this works with or without shap.
    Per-trade LOCAL explanations ("why was THIS trade skipped") are a further step
    (no per-trade drill-down UI yet). Returns a json-safe dict or None if there
    aren't enough trades / only one outcome class.
    """
    if not trades:
        return None
    T = [(int(t[0]), int(t[1]), float(t[2])) for t in trades if len(t) >= 3]
    if len(T) < max(int(min_history), 40):
        return None
    E = np.array([t[0] for t in T]); P = np.array([t[2] for t in T], float)
    y = (P > 0).astype(int)
    if np.unique(y).size < 2:
        return None

    F, names = entry_features_causal(arrays)
    nb = len(F)
    X = F[np.clip(E, 0, nb - 1)]
    w = np.abs(P) + 1e-9

    mdl = _make_model(model, seed)
    mdl.fit(X, y, clf__sample_weight=w)

    # permutation importance — model-agnostic, profit-weighted, Δ log-loss
    try:
        from sklearn.inspection import permutation_importance
        pim = permutation_importance(mdl, X, y, scoring="neg_log_loss",
                                     n_repeats=6, random_state=int(seed),
                                     sample_weight=w)
        imp = np.asarray(pim.importances_mean, float)
    except Exception:
        imp = np.zeros(len(names))

    # the model's own importance, for cross-check
    clf = mdl.named_steps.get("clf")
    if hasattr(clf, "coef_"):
        nat = np.abs(np.ravel(clf.coef_))
    elif hasattr(clf, "feature_importances_"):
        nat = np.asarray(clf.feature_importances_, float)
    else:
        nat = np.zeros(len(names))
    if len(nat) != len(names):
        nat = np.zeros(len(names))

    # direction: sign of corr(raw feature, predicted P(win))
    try:
        p = mdl.predict_proba(X)[:, 1]
    except Exception:
        p = np.full(len(X), 0.5)
    dirs = []
    for j in range(X.shape[1]):
        xj = X[:, j]
        if np.std(xj) < 1e-12 or np.std(p) < 1e-12:
            dirs.append(0)
        else:
            c = float(np.corrcoef(xj, p)[0, 1])
            dirs.append(1 if c > 0.02 else (-1 if c < -0.02 else 0))

    # ── prefer REAL SHAP for tree gates when the package is present (owner-approved
    #    dep 2026-07-04); otherwise the permutation importance above stands in. ──
    method = "permutation Δlog-loss + native"
    shap_used = False
    if str(model).lower() in ("rf", "forest", "random_forest", "randomforest",
                              "boosted", "xgb", "xgboost", "hgb", "gbt"):
        try:
            import shap
            Xs = mdl.named_steps["sc"].transform(X)
            if len(Xs) > 2000:                        # cap for speed
                rng = np.random.RandomState(int(seed))
                Xs = Xs[rng.choice(len(Xs), 2000, replace=False)]
            sv = shap.TreeExplainer(mdl.named_steps["clf"]).shap_values(Xs)
            if isinstance(sv, list):                  # [class0, class1]
                sv = np.asarray(sv[-1])
            sv = np.asarray(sv)
            if sv.ndim == 3:                          # (n, feat, class) -> class 1
                sv = sv[:, :, -1]
            imp = np.abs(sv).mean(axis=0)
            dirs = []
            for j in range(sv.shape[1]):
                xj = Xs[:, j]
                if np.std(xj) < 1e-12 or np.std(sv[:, j]) < 1e-12:
                    dirs.append(0)
                else:
                    c = float(np.corrcoef(xj, sv[:, j])[0, 1])
                    dirs.append(1 if c > 0.02 else (-1 if c < -0.02 else 0))
            method = "SHAP · TreeExplainer mean|value|"
            shap_used = True
        except Exception:
            pass

    mx = float(max(np.max(imp), 1e-9))
    feats_out = [{"name": names[j], "imp": round(float(imp[j]), 5),
                 "rel": round(float(max(imp[j], 0.0) / mx), 4),
                 "native": round(float(nat[j]), 4), "dir": int(dirs[j])}
                for j in range(len(names))]
    feats_out.sort(key=lambda d: d["imp"], reverse=True)
    return {
        "model": str(model), "impl": getattr(mdl, "_gate_impl", str(model)),
        "n": int(len(T)), "base_rate": round(float(100.0 * y.mean()), 1),
        "method": method, "shap": bool(shap_used),
        "features": feats_out[:int(top)],
    }


# ── adversarial validation: is the lockbox a DIFFERENT regime? (board §4) ───────
def adversarial_validation(arrays, lb_start, model="rf", max_per_class=4000, seed=42):
    """Can a classifier tell the LOCKBOX period apart from the training history?

    The lockbox only proves an edge transfers if the reserved slice *looks like* the
    data the strategy was built on. Here we label every pre-lockbox bar class 0 and
    every lockbox bar class 1, train a classifier on the market-state features
    (entry_features: momentum / volatility / trend / range-pos / clock), and read the
    cross-validated ROC-AUC:
      • AUC ~ 0.50 → the two periods are INDISTINGUISHABLE — a lockbox PASS is trustworthy;
      • AUC high  → the lockbox is a DIFFERENT regime — a PASS there is weaker evidence,
                    and a FAIL might just be regime change, not a broken edge.
    Also reports which features drifted most (importance) and the direction of the
    shift (lockbox mean − pre mean, in pre-period std units). Informational — it
    contextualizes the lockbox, it does not change the verdict. sklearn-only.
    """
    import pandas as pd
    idx = arrays.get("index")
    if idx is None:
        return None
    X, names = entry_features(arrays)
    ts = pd.DatetimeIndex(idx)
    if ts.tz is not None:                    # master index is tz-aware; compare tz-naive
        ts = ts.tz_localize(None)
    lb = pd.Timestamp(lb_start)
    pre = np.where(ts < lb)[0]
    post = np.where(ts >= lb)[0]
    if len(pre) < 100 or len(post) < 100:
        return None
    rng = np.random.RandomState(int(seed))

    def _samp(ix):
        return ix if len(ix) <= max_per_class else rng.choice(ix, max_per_class, replace=False)

    pi, qi = _samp(pre), _samp(post)
    Xa = np.vstack([X[pi], X[qi]])
    ya = np.r_[np.zeros(len(pi)), np.ones(len(qi))]
    from sklearn.model_selection import cross_val_score, StratifiedKFold
    mdl = _make_model(model, seed)
    try:
        auc = float(np.mean(cross_val_score(
            mdl, Xa, ya, scoring="roc_auc",
            cv=StratifiedKFold(4, shuffle=True, random_state=int(seed)))))
    except Exception:
        return None

    mdl.fit(Xa, ya)
    clf = mdl.named_steps.get("clf")
    if hasattr(clf, "feature_importances_"):
        imp = np.asarray(clf.feature_importances_, float)
    elif hasattr(clf, "coef_"):
        imp = np.abs(np.ravel(clf.coef_))
    else:
        imp = np.zeros(len(names))
    if len(imp) != len(names):
        imp = np.zeros(len(names))
    drift = []
    for j in range(len(names)):
        pm = float(X[pi][:, j].mean()); lm = float(X[qi][:, j].mean())
        sd = float(X[pi][:, j].std()) or 1.0
        drift.append({"name": names[j], "imp": round(float(imp[j]), 4),
                      "shift": round((lm - pm) / sd, 2)})
    drift.sort(key=lambda d: d["imp"], reverse=True)

    if auc < 0.55:
        v = "indistinguishable — the lockbox looks like the training history; trust the holdout"
    elif auc < 0.70:
        v = "mild drift — a modestly different regime"
    elif auc < 0.85:
        v = "notable drift — the lockbox is a meaningfully different regime; weigh the PASS/FAIL accordingly"
    else:
        v = "strong drift — the lockbox is a different market; a PASS there is weak evidence (and a FAIL may be regime, not a broken edge)"
    return {"auc": round(auc, 3), "verdict": v, "model": str(model),
            "n_pre": int(len(pre)), "n_lockbox": int(len(post)),
            "drift_features": drift[:5], "lockbox_from": str(lb.date())}


# ── gate CALIBRATION: is the gate's P(win) a trustworthy probability? (board 3A) ─
def gate_calibration(arrays, trades, model="rf", min_history=30, seed=42, nbins=10,
                     threshold=0.5):
    """Out-of-fold reliability of the gate's P(win): K-fold the completed trades, predict
    each trade's win-odds from a model fit on the OTHER folds (|PnL|-weighted, exactly like
    the live gate), then bin the predictions and compare predicted-P to the ACTUAL win rate.

      • ece  — expected calibration error: avg |predicted − actual|, count-weighted.
      • bins — the reliability curve (predicted vs actual win rate per bin).

    IMPORTANT nuance: the gate trains with |PnL| sample weights, so it's tuned for
    EXPECTANCY, not raw win-frequency — a purely-frequency ECE looks 'off' BY DESIGN. So we
    also report mean NET PnL per predicted-P bin and whether it rises with the score
    (expectancy_monotone) — the check that actually matters for a cut-off. `ece_isotonic`
    (isotonic recalibration on a held-out half) shows the headroom if you want the cut-off to
    read as a literal win-probability. sklearn-only.
    """
    if not trades:
        return None
    T = [(int(t[0]), int(t[1]), float(t[2])) for t in trades if len(t) >= 3]
    if len(T) < max(int(min_history), 80):
        return None
    E = np.array([t[0] for t in T]); P = np.array([t[2] for t in T], float)
    y = (P > 0).astype(int)
    if np.unique(y).size < 2:
        return None
    F = entry_features_causal(arrays)[0]
    nb = len(F)
    X = F[np.clip(E, 0, nb - 1)]; w = np.abs(P) + 1e-9

    from sklearn.model_selection import StratifiedKFold
    oof = np.full(len(T), np.nan)
    skf = StratifiedKFold(5, shuffle=True, random_state=int(seed))
    try:
        for tr_i, te_i in skf.split(X, y):
            mdl = _make_model(model, seed)
            mdl.fit(X[tr_i], y[tr_i], clf__sample_weight=w[tr_i])
            oof[te_i] = mdl.predict_proba(X[te_i])[:, 1]
    except Exception:
        return None
    ok = ~np.isnan(oof)
    op, oy, opnl = oof[ok], y[ok], P[ok]
    n = len(op)
    if n < 60:
        return None

    edges = np.linspace(0.0, 1.0, int(nbins) + 1)
    rows = []; ece = 0.0
    for i in range(int(nbins)):
        m = (op >= edges[i]) & (op <= edges[i + 1] if i == nbins - 1 else op < edges[i + 1])
        c = int(m.sum())
        if c == 0:
            continue
        pp = float(op[m].mean()); wr = float(oy[m].mean()); mp = float(opnl[m].mean())
        rows.append({"p_pred": round(pp, 3), "win_rate": round(wr, 3),
                     "mean_pnl": round(mp, 2), "n": c})
        ece += (c / n) * abs(pp - wr)
    brier = float(np.mean((op - oy) ** 2))

    sp = None
    if len(rows) >= 3:
        try:
            from scipy.stats import spearmanr
            sp = float(spearmanr([r["p_pred"] for r in rows],
                                 [r["mean_pnl"] for r in rows]).correlation)
        except Exception:
            sp = None

    ece_iso = None
    try:
        from sklearn.isotonic import IsotonicRegression
        h = n // 2
        iso = IsotonicRegression(out_of_bounds="clip").fit(op[:h], oy[:h])
        cp = iso.predict(op[h:]); yy = oy[h:]; hh = n - h
        e2 = 0.0
        for i in range(int(nbins)):
            m = (cp >= edges[i]) & (cp <= edges[i + 1] if i == nbins - 1 else cp < edges[i + 1])
            c = int(m.sum())
            if c:
                e2 += (c / hh) * abs(float(cp[m].mean()) - float(yy[m].mean()))
        ece_iso = round(e2, 3)
    except Exception:
        pass

    # ── discrimination (board §5, Carl §11): ROC-AUC (threshold-free) + the confusion
    #    matrix / precision-recall at the ACTUAL cut-off — how well does the gate separate
    #    winners from losers, and what does the cut-off do?
    try:
        from sklearn.metrics import roc_auc_score
        auc = float(roc_auc_score(oy, op))
    except Exception:
        auc = None
    thr = float(threshold)
    kept = op >= thr
    tp = int((kept & (oy == 1)).sum()); fp = int((kept & (oy == 0)).sum())
    fn = int((~kept & (oy == 1)).sum()); tn = int((~kept & (oy == 0)).sum())
    prec = (tp / (tp + fp)) if (tp + fp) else None
    rec = (tp / (tp + fn)) if (tp + fn) else None
    disc = {"auc": (round(auc, 3) if auc is not None else None), "threshold": round(thr, 2),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": (round(prec, 3) if prec is not None else None),
            "recall": (round(rec, 3) if rec is not None else None),
            "kept_win_rate": (round(prec, 3) if prec is not None else None)}

    return {"model": str(model), "n": int(n), "base_rate": round(float(oy.mean()), 3),
            "ece": round(float(ece), 3), "ece_isotonic": ece_iso, "brier": round(brier, 3),
            "expectancy_spearman": (round(sp, 2) if sp is not None else None),
            "expectancy_monotone": bool(sp is not None and sp > 0.5),
            "bins": rows, "discrimination": disc,
            "note": "gate trains |PnL|-weighted → tuned for expectancy, not win-frequency"}


# ── gate FEATURE SELECTION: which entry inputs earn their place? (board §2) ─────
def gate_feature_select(arrays, trades, min_history=30, seed=42):
    """Which entry features would a gate KEEP? (board §2 feature selection)

    RFE-CV (recursive feature elimination, cross-validated) on the entry features vs
    win/loss — a shallow RandomForest, ROC-AUC scoring — recursively drops the weakest
    input and keeps the subset that maximizes cross-validated AUC. Turns the MI/PPS
    RANKING into an actual keep/drop decision, so the gate can run on fewer, sturdier
    inputs. sklearn-only. None if too few trades / one outcome class.
    """
    if not trades:
        return None
    T = [(int(t[0]), int(t[1]), float(t[2])) for t in trades if len(t) >= 3]
    if len(T) < max(int(min_history), 80):
        return None
    E = np.array([t[0] for t in T]); P = np.array([t[2] for t in T], float)
    y = (P > 0).astype(int)
    if np.unique(y).size < 2:
        return None
    F, names = entry_features_causal(arrays)
    nb = len(F)
    X = F[np.clip(E, 0, nb - 1)]
    try:
        from sklearn.feature_selection import RFECV
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import StratifiedKFold
        est = RandomForestClassifier(n_estimators=80, max_depth=4, min_samples_leaf=10,
                                     random_state=int(seed), n_jobs=_GATE_N_JOBS)
        sel = RFECV(est, step=1, min_features_to_select=2, scoring="roc_auc",
                    cv=StratifiedKFold(3, shuffle=True, random_state=int(seed)))
        sel.fit(X, y)
    except Exception:
        return None
    rank = [{"name": names[i], "rank": int(sel.ranking_[i]), "keep": bool(sel.support_[i])}
            for i in range(len(names))]
    rank.sort(key=lambda d: (d["rank"], d["name"]))
    kept = [d["name"] for d in rank if d["keep"]]
    dropped = [d["name"] for d in rank if not d["keep"]]
    return {"names": list(names), "kept": kept, "dropped": dropped,
            "n_selected": int(len(kept)), "n_total": int(len(names)), "ranking": rank,
            "verdict": (f"{len(kept)}/{len(names)} inputs carry the signal · drop: "
                        + (", ".join(dropped) if dropped else "none"))}
