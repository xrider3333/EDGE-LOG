# EDGELOG — Backtesting Stack (running status library)

**Single source of truth for where the backtesting engine stands.** Update this
whenever a method or strategy changes status, a run matters, or a decision is made.

> **2026-09-28 - THE ADOPTED BOOK IS RUN #449, read on the fixed legs as run #463 (owner's call via MANAGER;
> replaces #366).** Same four families as #366 below, with two leg changes: ENGU-Q at the crown #335 and
> NOISE at run #422 (`NOISE_1_8_CT304H.py`, the #304 trades with 1.75 contracts on hourly-squeeze trades).
> ROC %/yr at a $30k worst drawdown valued daily: 60.3 before / 164.8 in the lockbox
> (#366's re-run #460: 57.1 / 151.7). Record: BOOK.md section 10n.
>
> **2026-09-09 - THE ADOPTED BOOK WAS RUN #366 (owner's call; replaced by #449 / #463 on 2026-09-28).** Four legs, one window, nothing tuned:
> the opening-range crown (`ORB_3_6_C2.py`, NQ 5m RTH, 0.533/RT, x20, weight 1) - the CURRENT ENGU-Q
> crown (`ENGUQ_1M_ETH_R2_1_0.py`, NQ 1m ETH, **0.783**/RT, the 24-hour convention, x20, weight 1) -
> the squeeze structural-stop leg (`TTMSQZ_3_0_ES30SS20.py`, ES 30m RTH, 0.363/RT, x50, **weight 3**) -
> the NOISE crown (`NOISE_1_1_NBHD.py` at run #304's own champion settings, NQ 5m RTH, 0.533/RT, x20,
> weight 1). Scored by the app's own book runner on 2010-06-07..2026-06-30 with the last 12 months held
> back: selection $1,395,904 on a $36,562 drawdown = **38.18 net/DD** (the superseded #361: 30.25),
> whole window **46.11** (36.93), held-back year 10.33 (10.31), **8 of 8 chronological slices**.
> Profit factor is LOWER than #361 (1.486 vs 1.526) and trade count roughly doubles - this book is
> judged on return per unit of drawdown, not on profit factor.
> **Reproduce/re-queue:** `python tools/queue_book_four_leg.py`. **Supersedes run #361.**
> **Standing caveat:** in every version of this book, #361 included, the held-back year's ten best
> days are about 103% of that year's profit, so the recent year is tail-driven whichever book is chosen.


> ⚠ **2026-08-11 — ORB look-ahead bug affects numbers in this doc.** The touch-entry
> ORB family fills the instant price touches the range edge (intrabar), but its volume
> filter reads the breakout bar's FINISHED volume — a number that doesn't exist yet at
> fill time. On NQ 5m RTH (16.1 years), this was ~91% of the measured edge: the crowned
> #125 shows $360,591 net but live-legal fills top out around $44k-$69k. This also hits
> the ORB × ENGU-Q blend baseline ($835,351 / $838,161 below — NOT live-achievable as
> written). Full writeup: `ORB.md` (repo root, top banner) and `PAPER_TRADING.md`.

- **Last updated:** 2026-08-18 (round 11: limit 0.50 adopted to paper; short mirror dead; net/DD shown unreliable)
- **Web VERSION:** 71.0 · **Stack board (`method_stack.html`):** v4.1
- **Board tally:** 45 method pills LIVE; 1 planned — operational fills reconciliation (see §7). **Every no-dep Carl method is built** (all icon-tagged).

> **Plain-language rule** (owner preference): every technical term is defined in
> EDGELOG terms the first time it appears. Don't assume the reader knows the jargon.

**Glossary of the words used most below**
- **Strategy** — the trading rules being tuned (e.g. ORB, ENGU). The "knobs".
- **Gate / ML gate** — a *second* model (the "bouncer") that scores each trade the
  strategy fires and skips the low-confidence ones. It never changes the strategy;
  it only filters. Also called *meta-labeling*.
- **Ungated** — the raw strategy, every signal taken, no gate.
- **Pill** — one box on the stack board (`method_stack.html`). **LIVE** = built,
  **PLANNED** = on the board but not built yet.
- **Lockbox** — the most recent slice of history that is sealed off before testing,
  looked at exactly once, to check a result wasn't just curve-fit.
- **Recovery factor** — profit ÷ drawdown. The fair way to compare a gate to ungated
  (a gate trades less, so raw dollars unfairly favor ungated).
- **Walk-forward (WF)** — tune on a past window, test on the next unseen window, roll
  forward. **DOF** = degrees of freedom (how many knobs; fewer = harder to overfit).

---

## 1. The Stack Board — 8 native sections

The board (`method_stack.html`) is organized on EDGELOG's own pipeline, not Carl's
numbering. Each pill still carries its old Carl section as a `· was §X.Y` tag.

| § | Section | Pills (✅ LIVE / ⏳ PLANNED) |
|---|---|---|
| 1 | **Data health & EDA** — know your input | ✅ gap-check (1.5× bar; ETH/sub-1m ≥2h) · ✅ Isolation-Forest outliers · ✅ coverage map · ✅ roll-seam check · ✅ EDA pre-flight (`_profiles/*.html` return-dist) · ⏳ fills reconciliation |
| 2 | **Feature screen** — which inputs matter | ✅ Pearson r · ✅ Mutual Information · ✅ PPS (predictive power score) |
| 3 | **Model & Search** — make + tune the signal | **3A Models:** ✅ Logistic · ✅ Random Forest · ✅ XGBoost gate  **3B Search:** ✅ grid sweep · ✅ Bayesian search  **3C Pick-winner:** ✅ PDP plateau (GAM) · ✅ neighborhood/plateau · ✅ highest-PnL (argmax)  **3D AI assist:** ✅ AI-evolve (Claude in the loop) |
| 4 | **Validation** — rigor | ✅ walk-forward · ✅ stress windows · ✅ lockbox one-shot · ✅ cross-instrument transfer · ✅ Deflated Sharpe · ✅ Monte-Carlo · ✅ sample adequacy (DOF) · ✅ ML-gate validate · ✅ adversarial validation · ✅ conformal band |
| 5 | **Explain** — where the edge lives | ✅ regime report card · ✅ MAE/MFE (heat/reach) · ✅ SHAP (gate feature attribution) |
| 6 | **Ensemble** | ✅ ensemble top-K (blend of top configs vs single best) |
| 7 | **Causality** | ✅ causal check (random-entry randomization test) |
| 8 | **Generative** | ✅ synthetic scenarios (trading-day bootstrap) |

---

## 2. Carl McBride Ellis notebooks → EDGELOG mapping

Source page the links came from: [A selection of my Kaggle notebooks](https://www.kaggle.com/code/carlmcbrideellis/a-selection-of-my-kaggle-notebooks).
Legend: ✅ built · ⏳ planned · ❌ not adopted (used a different method) · 🔖 reference.

### ✅ Built (LIVE)
| Carl notebook | Method | Carl § | EDGELOG pill |
|---|---|---|---|
| [Pearson, MI & predictive power](https://www.kaggle.com/code/carlmcbrideellis/pearson-mutual-information-and-predictive-power) | 3 feature scores | §5.1–5.3 | Pearson r · Mutual Information · PPS (§2) — 1:1 |
| [Mutual Information (Holbrook, ref)](https://www.kaggle.com/code/ryanholbrook/mutual-information) | MI tutorial | §5.2 | Mutual Information |
| [Isolation Forest outliers](https://www.kaggle.com/code/carlmcbrideellis/filtering-outliers-using-the-isolation-forest) | outlier flagging | §2.3 | Isolation Forest outliers (§1) — 1:1 |
| [EDA in one line (pandas-profiling)](https://www.kaggle.com/code/carlmcbrideellis/titanic-eda-in-one-line-with-pandas-profiling) | auto-EDA | §1.1 | EDA pre-flight |
| [Beginners EDA using dabl](https://www.kaggle.com/code/carlmcbrideellis/absolute-beginners-titanic-eda-using-dabl) | auto-EDA | §1.1 | EDA pre-flight (same slot) |
| [EDA with pivot tables](https://www.kaggle.com/code/carlmcbrideellis/exploratory-data-analysis-using-pandas-pivot-table) | EDA | §1.1 | EDA pre-flight (same slot) |
| [Missing values with missingno](https://www.kaggle.com/code/carlmcbrideellis/titanic-view-missing-values-with-missingno) | missing-data view | §2.4 | coverage map / gap-check (§1) |
| [pydeequ data-quality tests](https://www.kaggle.com/code/carlmcbrideellis/aws-pydeequ-unit-tests-to-measure-data-quality) | data-quality unit tests | §2.1 | gap-check (`data_quality.py`) |
| [Classification using GAMs](https://www.kaggle.com/code/carlmcbrideellis/classification-using-generalized-additive-models) | GAM smoothing | §5.4 | PDP plateau (GAM) — *used as the plateau **selector**, not a standalone classifier gate* |
| [SHAP explainability](https://www.kaggle.com/code/carlmcbrideellis/titanic-explainability-why-me-asks-miss-doyle) | feature attribution for the gate | §8.3 | SHAP (§5) — real TreeSHAP for tree gates (shap 0.52), permutation fallback; on the gate card |
| [Self-made ensemble methods](https://www.kaggle.com/code/caerno/eda-self-made-ensemble-methods) | blend top models | §7.1 | ensemble top-K (§6) — equal-weight blend of top-K vs single best, auto on grid sweeps |

### ⏳ On the board, not built yet
*(none — every Carl notebook the owner sent is now built or superseded.)*

### ❌ Not adopted — different method on purpose
| Carl notebook | Why not | We use instead |
|---|---|---|
| [Outliers via inverse-PCA](https://www.kaggle.com/code/carlmcbrideellis/filtering-outliers-using-inverse-pca) | one outlier tool is enough | Isolation Forest |
| [A bit of class and a tree](https://www.kaggle.com/code/carlmcbrideellis/titanic-some-sex-a-bit-of-class-and-a-tree) | single tree overfits | Random Forest gate |
| [ID3 decision tree](https://www.kaggle.com/code/carlmcbrideellis/titanic-using-the-iterative-dichotomiser-3-id3) | teaching algo, not deployable | Random Forest / XGBoost gate |
| [Naïve dataset distillation](https://www.kaggle.com/code/carlmcbrideellis/ps-s3-e21-na-ve-dataset-distillation) | distillation doesn't apply to price backtesting | §8 built as a trading-day bootstrap instead |
| [Data anonymization with Faker](https://www.kaggle.com/code/carlmcbrideellis/data-anonymization-using-faker-titanic-example) | no need to anonymize your own OHLC | (same — day bootstrap fills the §8 slot) |

### 🔖 Index / reference (not methods)
[A selection of my Kaggle notebooks](https://www.kaggle.com/code/carlmcbrideellis/a-selection-of-my-kaggle-notebooks#--7.-ensemble-methods-) (the source page) ·
[carlmcbrideellis/code](https://www.kaggle.com/carlmcbrideellis/code) ·
[/notebooks](https://www.kaggle.com/carlmcbrideellis/notebooks) ·
[GitHub mirror](https://github.com/Carl-McBride-Ellis/My-kaggle-notebooks) ·
LinkedIn: [ensembling guide](https://www.linkedin.com/posts/carl-mcbride-ellis_kaggle-ensembling-guide-activity-7041377476710653952-iEGp) · [ML regression](https://www.linkedin.com/posts/carl-mcbride-ellis_kaggle-machinelearning-regression-activity-7155071941773516800-qsn8) · [competitions](https://www.linkedin.com/posts/carl-mcbride-ellis_kaggle-competitions-activity-6989874021894885376-s2zX)

**Score (the sub-links originally sent):** 11 methods live · 5 skipped/superseded.

### Full master-notebook coverage — all 14 sections
The [master notebook](https://www.kaggle.com/code/carlmcbrideellis/a-selection-of-my-kaggle-notebooks)'s
table of contents has **14 sections** — far more than the sub-links first sent. Assessment:

| Carl master § | Topic | EDGELOG status |
|---|---|---|
| 1 | EDA | ✅ EDA pre-flight · Pearson/MI/PPS · ✅ **return tail-fit** (Student-t) · ✅ **seasonality** |
| 2 | Data cleaning | ✅ Isolation-Forest outliers · PyDeequ (gap-check). Distillation/anonymization skipped (n/a to price) |
| 3 | Classification / Regression | ✅ Logistic · RF · XGBoost gates · GAM (plateau). NN/TabNet/GP/RGF **deferred** (heavy deps, little over XGBoost) |
| 4 | Conformal prediction | ✅ conformal PnL band · ✅ **gate calibration** (reliability + ECE + isotonic headroom, on the gate card) |
| 5 | Feature selection / eng | ✅ MI/PPS screen · adversarial validation · SHAP · ✅ **feature selection (RFE-CV)** |
| 6 | Time series / forecasting | ~ regime + time features · ✅ **lead-lag/Granger** · ✅ **serial-dependence (ACF)** · ✅ **seasonality**. Direct forecasting (LSTM/Prophet/GluonTS) deferred — heavy-dep + low-success (Carl's own "LSTM = FAIL"), **not** *inapplicable* |
| 7 | Ensemble | ✅ ensemble top-K · ✅ **stacking/CCMP** |
| 8 | Explainability | ✅ SHAP · regime report card · ✅ **VIF/collinearity** |
| 9 | Causality | ✅ causal check (randomization). Double-ML / Causal Forests **deferred** (EconML dep) |
| 10 | Statistics | ✅ Deflated Sharpe · ✅ **edge significance** (t-test + bootstrap CI on mean PnL) |
| 11 | Didactic | mostly n/a (teaching); but ✅ **gate discrimination** (ROC / confusion / discrimination threshold) built from here |
| 12 | Generative AI | ~ AI-evolve (Claude). StableDiffusion/Gemma **n/a** to trading |
| 13 | Miscellaneous | mostly n/a; finance notebooks (returns Normal-vs-Cauchy) ✅ built as **return tail-fit** (§1) |
| 14 | Meta-Kaggle | n/a |

**6 NEW planned pills added from these passes** (board v3.5): gate calibration (§3A) · feature selection (§2) · VIF/collinearity (§2) · stacking/CCMP (§6) · lead-lag/Granger (§7) · serial-dependence ACF (§1).

**"Deferred" ≠ "inapplicable" — three honest buckets:**
- **Needs a heavy dependency** (applicable, buildable *if you approve the dep*): neural-net /
  TabNet gate models (torch), Double-ML / Causal Forests (EconML). Payoff is small — boosted
  trees already match/beat NNs on ~9 features + a few-thousand trades.
- **Different paradigm, known-low-success:** direct price/return forecasting (LSTM / Prophet /
  GluonTS / TCN). EDGELOG *can* host a forecast strategy (GAINZ_RF already is one), but Carl's
  own notebook is titled "LSTM + stock-price prediction = FAIL" — low expected value.
- **Genuinely not applicable:** generative image/LLM (StableDiffusion/Gemma), meta-Kaggle
  stats, geospatial, Titanic didactics — these truly don't map to a futures backtester.

---

## 3. Strategy library

Library #s come from `augur_config.json` → `strat_nums`. Validation verdicts are
from the 2026-06-20 auto-screen (`_augur_screen_results.md`) unless noted. *Caveat:
that screen tested many strategies at once (multiple testing) — a PASS there still
deserves a fresh single-strategy re-validation before trust.*

### ORB family (Opening Range Breakout) — the clarified lineage
1.0 → 2.0 → 3.0. They are **three distinct strategies**, not versions of one config.

| # | Strategy | What it is | Status |
|---|---|---|---|
| **#234** | **ORB 3.6 · C2 "ride + breakeven"** *(`ORB_3_6_C2.py`, pinned)* | #230 entry (OR 2 · first-candle dir · **close-confirmed** · buf 0.25 · stop 2.0 · v-pace 0.7 · ATR 0.7) + ride to 5.5R with breakeven at 1R; partial & trail OFF | ⭐ **ORB CROWN / BASELINE (owner, 2026-08-21).** $389,874 · PF 1.31 · DD $29,142 · net/DD 13.38 · LB $88,943 PF 1.45 · WF 7/8 · ES ✓ · PASS 6/6. Six one-knob neighbours (#239–255) all PASS = plateau. Open search of the same space (#264) could not find it and its own pick FAILED. **In paper from 2026-08-24** (ORB + ORB_H legs). See STUDIES board rows 47/67. |
| #230 | ORB 3.4 · C221 *(`ORB_3_4_C221.py`)* | same entry, partial 3R + trail 3 | ⏸️ superseded by #234 (same 2,607 entries, worse exit). Legal; was paper 2026-08-16→08-21. |
| #257/#266 | ORB 3.6 · E1 / G115 (entry re-opened) | buffer 0.30, stop 2.50, regime filter 0.5/off | 🟡 PASS, best walk-forward on the board (wfe 4.95 / 5.10) but **no ES edge** (1.000/1.003) and more DD — not crowned |
| new | ~~ORB 3.1~~ · low-DOF + scale-out *(`ORB_3_1.py`)* | ORB 3.0 base + partial + bar-trailing stop | ❌ **VOIDED 2026-08-11** — touch-entry + look-ahead volume filter (#125 $360k not live-achievable). Whole touch-entry family (2.0/3.0/3.1/3.2/3.3 + forks) voided; see [`ORB.md`](ORB.md) banner. |
| new | ORB 3.2 · trail research *(`ORB_3_2.py`)* | 3.1 + chandelier/activate/breakeven levers | 🔬 research only — the smarter trails overfit / don't beat the simple bar-trail (invariant-verified == 3.1 when off) |
| new | ORB 3.3 · time-structure research *(`ORB_3_3.py`)* | 3.1 + entry-time cutoff + midday time-stop | 🔬 research only — time-stop ✗; entry-cutoff shows morning breakouts carry ~2× PF (a size-concentration lead, not a truncation) |
| 20 | ~~ORB 3.0~~ · low-DOF *(formerly "ORB SIMPLE")* | breakout of the opening range, stripped to **5 knobs** (no ATR/partials/trail) | ❌ **VOIDED 2026-08-11** (same look-ahead volume filter). Historical: Auto-Validate 6yr PASS 6/6 (+$85.7k lockbox); XL 16yr PASS 6/6, WFE 176% (+$156.8k lockbox), DSR ~100%. Needs **no gate**. |
| 18 | ORB 2.0 · trail + ATR stop + vol filter | the complex ORB (ATR-normalized stop, partial exits, trailing) | ⚠️ WEAK on screen — the extra knobs didn't earn their keep |
| 19 | ORB 1.0 · open-momentum | the earliest, looser ORB | ⚠️ WEAK raw; became viable **only with the Random-Forest ML gate on 16yr** (see §4) |

**ORB 3.0 forward-test pick = run 119** (see §5): robust, tiny drawdown, sits on the
plateau (stop 0.75). Run 121 makes more money but rides a few big winners = riskier.

**ORB 3.1 / 3.2 are now REAL committed files (not informal), with a full deep-dive.**
> **Full running record: [`ORB.md`](ORB.md)** — deployable config, all results, backlog. Summary:
- **Deployable (2026-07-03): single-lot · ride-to-close · 0.75 stop · vol 1.25 · flat-EOD · 5-bar
  trailing stop** = `ORB_3_1.py` at `p0/trail5`. Saved as **starred run #125**. Full-history net
  $361k · PF 1.61 · maxDD −$9.4k · **MAR 38.6**.
- **The trailing stop is the risk-adjusted lever** — halves drawdown vs no-trail, doubles MAR (15→33).
  The 2-lot **partial** only lifts win-rate (→50-60%), not MAR — optional psychology, not edge.
- **Triple-validated:** walk-forward 6/6 folds OOS+, lockbox one-shot PASS (PF 1.63), **ES transfer
  PASS with no re-fit** (ES lockbox PF 1.57) → the edge is structural, not an NQ artifact.
- **Vol-target (risk-parity) sizing** = modest WIN that generalizes (lockbox MAR +29%, DD ~halved);
  best = `rp-cap3` execution-layer overlay (size ∝ 1/stop-distance, cap 3×).
- **Time-of-day is a real edge signal:** morning breakouts carry ~2× the profit factor of afternoon
  ones (first-hour PF 2.2 vs all-day 1.6; **lockbox PF 3.5 vs 1.6**, 6/6 WF folds).
- **★ Best result — the 3-lever sizing overlay:** risk-parity (∝1/stop) **×** time-tilt (~2× morning PF)
  **×** short-tilt are three *independent* edges that *stack*. **Longs are ~deadweight (PF 1.03) vs shorts
  (PF 2.74)** — confirmed on NQ *and* ES. Capital-matched, the full stack lifts **lockbox MAR 6.9 → 15.0
  (+118%)**, PF 1.63→2.85, 5/6 WF folds. Execution-layer only, no entry/exit change. *Tilt, don't cut*
  (truncation / hard short-only balloon drawdown). Durable code: `augur_engine/sizing.py` +
  `tools/orb_edge_report.py`; `run_grid(rank_by="mar")` added.
- **Tested & rejected:** chandelier ATR trail (overfits), trail-activation (hurts), breakeven (wash),
  regime-skip `atr_filter` and midday time-stop (the trail already handles low-vol / stalled trades).
- Run 121's headline came partly from an **inflated 0.25 stop** (below the 0.5 floor) — treat with caution.
- `ORB_3_2.py` (trail research) + `ORB_3_3.py` (time-structure research) = A/B forks, invariant-verified
  == 3.1 when their levers are off; research only, not for deploy.
- **`close_confirm` entry option (2026-07-12):** implemented + verified in **ORB_3_0 / ORB_3_1**
  (default off; off = bit-identical to the old touch-entry behaviour). ON = only enter when a bar
  *closes* beyond the range edge (skips false-wick pokes) instead of on the touch. **Hypothesis dead
  at the validated config:** ON collapses net **$417k → $95k gross** (3.0 defaults, NQ 5m 16yr) —
  the worse fill on every *real* break swamps the false-wick savings. In both files' Medium/Long
  grid presets for future sweeps; not for deploy.

### ENGU-Q family (descending-trendline break, TF-branched) — `ENGUQ_1M/5M/15M_1_0.py`
Full running record: `Trading/ENGUQ_DB/ENGUQ_STRATEGY.md`. **NQ 1m = champion (run #149).**

**2026-07-12 — gap-honest fills restatement (status change):**
- All 3 ENGUQ files now **book gap-through stop fills at the bar's open** (hardcoded, like ORB 3.0)
  — prior numbers were **~35% optimistic** (full-history champion $688.5k → $448.6k net, maxDD
  -$47.5k → -$71.0k). `breakeven_R` param added (0=off) + grid presets.
- **#149 restated (lockbox, honest fills): $70,706 / PF 1.31 / DD -$70,959, 142 tr** (was
  $128,644 / PF 1.73 optimistic). Worst-ever DD is INSIDE the lockbox window (Nov 2025 → Mar 2026,
  recovered May 2026).
- Loss-tail study: worst-20 losses are all -1R initial stop-outs (trail never activated), 12/20
  entered 09:30–09:32; 2022 the only losing year. Only **breakeven 1.5R** survives honest fills
  (+$12.9k lockbox net, DD -7.5%); trade-multiplying fixes (time stop, risk caps, tighter stops)
  all fail — each overnight position costs ~$265 in gap slippage and they multiply position count.
- Re-optimization on the honest engine (**run #158**) **FAILED OOS** (lockbox PF 1.08, $9.4k,
  DSR 0.77 — overfit a sparse regime+breakeven config IS) → keep #149's params.
- **✅ DEPLOY CONFIG = #149 params + breakeven_R 1.5** → lockbox **$83,580 / PF 1.39 / maxDD
  -$65,635, 151 tr**. Honest expectation ≈ $83.6k/yr; tolerate -$66k DD, worst single loss ~-$8.5k.

**2026-07-13 — Round 2 (trade-management sweep) + Round 3 (ORB blend):**
- **Round 2 — trade-management sweep** (NQ 1m deploy config: #149 params + breakeven_R 1.5,
  gap-honest fills; baseline 2048 trades / $474,710.82 / maxDD −$65,635.22 / net-DD 7.23):
  - **Scale-out (partial at R-target): DEAD.** All 5 variants below baseline net/DD (best 5.86 at
    R=4.0/frac=0.33); negative by-year delta 16/17 years.
  - **ATR chandelier trail: DEAD.** No variant beats baseline (best x5-gated 5.38); trade count
    balloons 2.3-6x; deepens the current-DD segment to −$71.1k. Ungated (immediate) mode is
    net-negative.
  - **Pyramid (add 0.3 units at trail activation, act_R=2.5):** sole baseline-beater of 16
    variants — net +18% ($562.0k), PF 1.407 to 1.461, lockbox $83.6k to $93.2k, positive delta
    16/17 years incl 2022. BUT maxDD deepens to −$76.7k, net/DD flat (7.33 vs 7.23), and a
    concentration check shows 82% of the benefit sits in the top-10 pyramided trades
    (net-negative outside the baseline top-20 fat wins; loses on 360 of 611 fires). Verdict:
    equivalent to a smarter +18% size knob, not new edge. **PARKED** as an optional sizing
    decision — NOT adopted into the deploy config.
- **Round 3 — ORB + ENGU-Q portfolio blend** (2010-06-07 to 2026-06-30, exit-date daily PnL,
  both legs costed (pnl_pts − 0.533) × 20):
  > ⚠ **2026-08-11:** the ORB leg's numbers below are inflated by the vol-filter
  > look-ahead bug (see banner at top of doc) — NOT live-achievable. See `ORB.md`.
  - Legs: ENGU-Q 1m deploy config (checksum-gated, exact) + ORB 3.1 champion p0/trail5 (run #125
    config: or_bars=1, stop_frac=0.75, vol_filter=1.25, partial_exit_R=0, trail_bars=5;
    reproduced n=4064 / $360,640.26 / PF 1.611 / maxDD −$9,351.60 exactly).
  - Daily-PnL correlation ~ zero: Pearson +0.07 (daily, all sessions), +0.09 (both-traded days),
    +0.01 monthly (p=0.84). Rolling 12-mo monthly correlation is unstable (−0.69 to +0.54) —
    diversification comes from independence, not reliable hedging.
  - **1:1 combo (1 NQ each): net $835,351.08, maxDD −$60,097.59** (SHALLOWER than ENGU-Q alone
    at −$65,635.22), net/DD 13.90 vs 7.23 (ENGU-Q) / 38.6 (ORB). **ZERO losing years in 17** —
    ORB's 2022 (+$50.3k) fully covers ENGU-Q's only losing year (−$44.8k). During ENGU-Q's
    current DD (2025-12-12 to 2026-03-30) ORB netted +$7.3k; combo DD 8.4% shallower. Caveat:
    one simultaneous-stress case — ORB's worst episode (2025-02-28 to 03-14) sits inside
    ENGU-Q's #2 episode (2024-12-19 to 2025-04-21). Combo worst single day −$13,797 (2026-06-26,
    both legs lost).
  - Equal-DD weighting (w=7.02 on ORB) is analytic-only: net/DD 31.4 but requires ~7 NQ of ORB
    per 1 NQ ENGU-Q (~70 micros) — granularity/size noted, no recommendation at that scale.
  - Factual correction recorded: ORB 3.1 stop fills were confirmed already gap-honest in code
    (fills at the open on gap-through) — same realism standard as ENGU-Q.
  - Artifacts: session scratchpad round2_mgmt_report.md, round3_blend_report.md, r2/r3 pkl +
    drivers.

**2026-07-16 — Round 4 (risk quantification + final descriptives). Four studies, all independently verified. ZERO config changes — deploy config + 1:1 ORB blend stand, now risk-quantified:**
- Monte Carlo (10k paths, block bootstrap — the honest variant since losses cluster): the historical maxDD (−$65,635) is a MEDIAN outcome, not a worst case. 95th-percentile: ENGU-Q 16-yr −$114k; 1:1 blend 12-month −$44k with P(losing year)=8%. Account-sizing (P a 12-mo blend path draws down ≥33% / ≥50% of account): $75k → 35%/12%; $100k → 17%/2.6%; $150k → 2.8%/0.2%. Cost stress: ENGU-Q edge survives to 22.7x current costs, ORB to 9.3x; at 2x costs the blend still nets $766k with maxDD ~unchanged.
- NQ 5m (#146) honest-fills restate: lockbox drops $109,184/PF 1.722 (optimistic) → $81,821/PF 1.463 (honest); best variant +breakeven_R 1.5: full $546,186/PF 1.672/maxDD −$90,837, lockbox $84,877/PF 1.496, 4 losing years (2022 −$74,993). SURVIVES as a strategy but is NOT a diversifier: 1m+5m combined maxDD −$130,426 (~additive) and combined 2022 −$119,789 — both legs are long NQ simultaneously 87.9% of sessions; the +0.10 daily correlation is an exit-date-attribution artifact. Adding 5m = a size decision, same class as the parked pyramid. (Noted: 5m netted +$103k during the 1m's Dec-25→Mar-26 DD — single episode, not load-bearing.)
- ORB weight frontier (1×ENGUQ + w×ORB, w=0→4): w=1.0 is the drawdown-MINIMIZING weight (−$60,098); net/DD rises monotonically with w (no knee inside the grid) but higher w is just more size on one validated ORB config; 0 losing years at every w≥1.0.
- Trade anatomy: the 1.0R stop is placed about right — every tighter hypothetical stop (0.5-0.9R) loses more in forfeited winners than it saves on losers (0.9R still −$23k net). Overnight holding supplies 46.6% of all net PnL and weekends are +$115,945 over 573 boundaries → weekend/overnight flattening DEAD. Losses are sequentially independent (runs test p=0.53) and expectancy after 3+ consecutive losses is the strategy's BEST ($381 vs $232 unconditional) → all cooldown/stand-aside ideas DEAD; post-gap-stop conditioning not significant (p=0.11).
- Event days (FOMC 133 dates from Fed calendars incl 10 emergency; NFP 192 first-Friday+overrides; CPI honestly partial, 2024+ verified only): NO event type justifies a filter — union event days are 8.3% of sessions carrying 10.6% of losses (not significant), CPI±1 days average +$803 (the strategy likes event volatility), and the worst MTM day (2025-10-10, −$17,845) is not an event day.
- Artifacts: session scratchpad round4a-d reports + pkls + independent verification scripts.

### DRIVE 1.0 (first-hour momentum) — `DRIVE_1_0.py` · 🔬 research only

**2026-07-13 — new-strategy challenge (attempt to beat ORB 3.1 / ENGU-Q): NOT a challenger; kept as a research asset.**
- **Concept** (new to the library): direction = sign of the first hour's move (12 bars on 5m); enter at the
  next bar's open; stop = 0.75× first-hour range; ride to the session close; flat EOD; one trade/session.
  3 effective knobs. Exits/fills ORB-identical (stop-first pessimism, gap-through fills at the open).
- **Triage (pre-lockbox 2010→2025-06, NQ 5m RTH, 0.533 pts cost):** DRIVE beat 3 sibling concepts —
  prior-day-extreme break (PDX), N-day-high/low break (NDAY), late-day momentum (LDM). PDX/NDAY are DEAD
  (PF ≤ 1.14, MAR ≤ 2.6); LDM real but thin ($142k, MAR 6.0). Banked negatives.
- **Deep sweep (810 configs):** wide plateau at dr_bars=12 / stop 0.5–1.0 / no trail; deploy candidate
  n=3850 / **$295,437 / PF 1.18 / DD −$33,712 / MAR 8.8** pre-lockbox — net $ at ORB's level (ORB pre-lockbox
  $306.5k) but with 3.6× the drawdown; daily-PnL corr vs ORB **0.23** (a real diversifier); gap-aligned days
  PF 1.26 vs 1.08 opposed (tilt candidate); Friday strongest / Wednesday weakest.
- **Walk-forward: FAIL.** Frozen config 3/6 folds OOS+ (gate is ≥4/6); re-tuned picks 5/6 but WFE 0.32–0.43
  (< 0.5 gate) — essentially ALL profit sits in 2021–2025 (~$285k of $293k); 2010–2020 ≈ flat. Until proven
  otherwise, the edge reads as a post-2021 vol-regime artifact.
- **ES transfer: FAIL** (no re-fit: PF 1.04, MAR 0.8 — unlike ORB, the edge does not travel).
- **Lockbox: NOT SPENT.** Pre-lockbox gates failed, so the one-shot holdout stays sealed for a future DRIVE 2.0.
- **Verdict: champions unchanged** (ORB 3.1 MAR 38.6 · ENGU-Q net $474.7k). DRIVE 1.0 stays in the library
  as a research strategy (same precedent as ORB FADE): the only new concept of 4 with a real, if thin, edge —
  revisit if the 2021+ regime persists, or as a third portfolio-leg candidate after a regime-robust rework.
- Artifacts: `augur_strategies/DRIVE_1_0.py` (parity-gated vs the research code, smoke test in `__main__`);
  session scratchpad: triage_new_strats.py, drive_deep{.py,_report.md,_results.json}, drive_wf.py,
  drive_build_report.md.

**2026-07-13 — challenger rounds 2–3 (same brief: beat ORB 3.1 / ENGU-Q). Five more concept families, ~160 configs — none clears a champion bar. All pre-lockbox; lockbox still unspent.**
- **ORB 3.1 on 1-minute bars** (finer trail + sub-5-min opening ranges — the "different params" shot): best MAR 30.8
  vs champion 32.8, and every competitive 1m config trips the fill-artifact rule (avg loss 5–6 pts vs the ~8-pt floor
  the 0.25-pt slippage model can support). **The tighter-risk path to a higher MAR is physically closed by the fill model.**
- **MIDDAY** (lunch-range continuation breakout, new anchor): best MAR 19.5 — artifact-flagged, thin sample (n=488),
  profit 85% post-2021. Dead.
- **PULLBACK** (first-pullback continuation after the OR break, structural stop): best MAR 2.2. Dead.
- **ORB HOLDOVER** (hold winning ORB trades overnight on ETH bars, stop live on every Globex bar, roll-safe):
  overnight holding strictly SUBTRACTS — best genuine variant (hold ≥2R, ride, 3-day cap) MAR 32.02 / $299.5k vs
  flat-EOD 32.78 / $306.5k, and looser holds degrade monotonically to MAR 8. **Flat-EOD is confirmed optimal for ORB entries.**
- **SWING** (multi-day Donchian trend-follow, chandelier/Donchian exits, ETH-managed, roll-flat rule): best MAR 6.79
  ($206k, long-only, N=20, chandelier 3.5×ATR); every both-sides variant is worse (shorting the pattern loses outright);
  daily-PnL corr vs ORB 0.22 → **banked as a potential 3rd portfolio leg**, not a champion.
- **Roll-seam data finding (new):** the NOADJ stitcher rolls on volume dominance, so the ~77-pt quarterly price seam
  lands a few days BEFORE roll-Wednesday; a roll-Wednesday flatten rule is a backstop, not a dodge — any future
  multi-day strategy must detect the seam itself.
- **Cumulative verdict after 3 rounds / 9 concept families / ~1,150 configs: no new strategy beats the champions on
  honest fills.** The validated ways to raise the book remain the §5.6 sizing overlay (lockbox MAR 6.9→15) and the
  ORB×ENGU-Q blend (net/DD 13.9, zero losing years in 17) — layers on the champions, not new entries.
- Artifacts: session scratchpad round2_triage_report.md / round3_triage_report.md (+ results .json and drivers).

**2026-07-13 — challenger round 4 (bar relaxed to "beats or nearly beats"): four more families; SWING 2.0 reached the lockbox — and FAILED it. The 2025→2026 holdout is now spent for the SWING family.**
- **LDM deep-dive** (late-day momentum, incl. the academic gap-inclusive signal): best MAR 6.8; 2 of the top 3
  configs REGIME-CONCENTRATED. Dead as a champion; thin diversifier at best.
- **ES↔NQ spread reversion** (relative value — first RV family tried): 23/24 configs net-negative after
  two-leg costs. Dead outright.
- **Volume-ignition momentum** (volume as the signal, not a filter): best MAR 3.3. Dead.
- **SWING 2.0** (N-day Donchian long-only refinement of round 3's diversifier): pre-lockbox MAR 12.3–15.0,
  regime-OK, corr vs ORB ≈ 0. Validation battery: walk-forward 6/6 frozen folds PASS · trade bootstrap
  P(net≤0)=0.0014 · BUT neighborhood = spike (neighbors keep only 20–38% of peak MAR), ES transfer weak/FAIL,
  and rank-1-of-120 selection inflation (family median MAR 3.97). **Pre-registered lockbox one-shot**
  (SECONDARY config N=55/touch/donch_20/cap3.0, NQ+ES combined, entries ≥ 2025-06-30): **FAIL — combined net
  −$13,373 (NQ −$5.4k / ES −$8.0k) with blow-up losses on both markets** (worst NQ trade −$18.8k vs a $2.0k
  median pre-lockbox loss). The neighborhood/selection-inflation warnings were correct.
- **Lockbox accounting:** the one-shot burned the 2025-06-30→2026-06-30 holdout for the SWING family (one
  look, used, failed). ORB/ENGU-Q lockbox standing unaffected.
- **Program verdict after 4 rounds / 13 concept families / ~1,400 configs: no new strategy beats or honestly
  nearly-beats the champions on this data.** The validated paths to a better book remain the §5.6 sizing
  overlay and the ORB×ENGU-Q blend (see the 2026-07-13 Round-3 blend entry); genuinely new edges need new
  DATA (order-flow delta, economic calendar, more instruments), not more configs on the same OHLCV.
- Artifacts: session scratchpad round4_triage_report.md, swing_validation_report.md, swing_lockbox_oneshot.py
  (+ results .json and drivers).

**2026-07-13 — challenger round 5 (owner: "find a new strategy and test"): the last two untried OHLCV families — both dead in triage.**
- **EXPAND** (ATR range-expansion breakout from the open — the classic volatility-breakout anchor, 96 configs):
  best MAR 16.9, regime-healthy, no fill-artifact flags — BUT the overlap diagnostic shows it is
  **ORB in disguise**: on the 2,632 days both traded it picks the same direction 89.9% of the time
  (shared-day PnL corr 0.40) and captures the same trend-day edge less efficiently. Dead as a new edge.
- **VWAPT** (trend-side VWAP cross-and-hold — volume-weighted anchor, first non-fade VWAP test, 12 configs):
  best MAR 6.7 and **REGIME-CONCENTRATED** (2010–2020 = only 11–16% of net; 2022 alone 29–36%). Dead.
- Also this session: **ORB backlog item X resolved** (see ORB.md §4.21) — 1m ORB fails the pre-registered
  slippage stress (best MAR 24.3 at 0.75-pt vs the ≥25 bar) while the **5m champion holds MAR 28.3 under
  identical stress** (robust out to 1.0-pt slippage — a new robustness credential for the deployable).
- **Program running total: 5 rounds / 15 concept families / ~1,500 configs — no new strategy beats or
  honestly nearly-beats the champions on this data.** Every failure lands in one of three buckets: too thin
  after costs, regime-concentrated (post-2021 artifact), or ORB-in-disguise. The forward paths remain
  new DATA (order-flow delta, calendar, more instruments) or deploying the validated layers (§5.6 overlay,
  ORB×ENGU-Q blend).
- Artifacts: session scratchpad round5_triage_report.md (+ .json), itemX_slippage_report.md.

**2026-07-14 — challenger round 6: the three never-opened rooms — overnight session, weekly anchor, overnight→open relay. All empty (0/156).**
- **GLOBEX** (London-ORB + Asia-range break, traded inside the overnight session only, judged at a
  pre-registered 0.5-pt slippage for the thinner Globex book): best MAR 2.27 ($54k) — REGIME-CONCENTRATED
  *and* fill-artifact-flagged. **The NQ overnight session has no honestly-fillable edge at these costs.**
- **WEEKLY ORB** (Monday-range breakout, Tue–Fri touch entry, one trade/week): best MAR 3.82 ($50k) —
  REGIME-CONCENTRATED. The calendar-week anchor adds nothing over the daily one.
- **RELAY** (09:30 entry in the overnight/London-drive direction, overnight-range stop): best MAR 1.08 —
  REGIME-CONCENTRATED (2010-2020 subtotal negative). Overnight direction does not carry into the day at
  tradeable strength.
- All three are ~uncorrelated to ORB (0.01–0.14) — moot, since none clears any bar.
- **Program final tally: 6 rounds / 18 concept families / ~1,650 configs.** Every session (RTH, Globex),
  every anchor scale (1-minute to 55-day to calendar-week), every signal class (breakout, momentum,
  reversion, RV, volume, VWAP, order-flow-free structure) has now been probed under identical honest-fill
  rules. Every failure lands in the same three buckets: thin-after-costs · post-2021 regime artifact ·
  ORB-in-disguise. **The OHLCV edge inventory of this dataset is fully claimed by the champions.**
  Next-edge paths remain: the order-flow program (§7, revisit ~Oct 2026 at 3+ months of data) and the
  deployed layers (§5.6 overlay — now live-wired, see ORB.md item 4 — and the ORB×ENGU-Q blend).
- Artifacts: session scratchpad round6_triage_report.md (+ .json, r6_*.py drivers).

**2026-07-14 — challenger round 8 ("something intraday"): SWEEP + the LDM-0DTE reframe — both dead, both with clean autopsies.**
- **SWEEP** (stop-run reversal: intrabar sweep of the prior day's high/low + close-back reclaim → fade the
  trap, stop under the sweep extreme): best MAR 2.78 ($15.9k, n=176) — 0/36 beat or nearly-beat, all top
  configs REGIME-CONCENTRATED. The autopsy explains the starvation: ~25% of sessions gap through the
  prior-day level overnight (setup void), ~2/3 of the rest never touch it — the pattern fires on only
  3–7% of sessions. Prior-day stop-run reversal joins the fade family's graveyard.
- **LDM-0DTE reframe** (probe, pre-registered wording): is late-day momentum a structural daily-0DTE-era
  (2022-07+) effect? **ARTIFACT — CLOSED, 0/4.** No knob-free config clears PF ≥ 1.25 in the actual 0DTE
  era; rolling 6-month windows show burst-driven not stable PnL; the placebo-cut (2018-07) control confirms
  the failure is structural. Bonus finding: the late-day edge that killed LDM/DRIVE in earlier rounds
  actually lives in the **2020–2022-06 COVID-vol window**, not the 0DTE era — the "regime concentration"
  kill flags were correct for the right reason.
- **Program tally: 8 rounds / 21 concept families / ~1,700 configs.** Verdict unchanged for unconditioned price patterns: the champions hold every honest edge found so far. Open new-edge paths: the order-flow program (§7) and **TTIBS 1.0 (round 7, above) — the sole triage survivor, WF/lockbox still pending.**
- Artifacts: session scratchpad round7_report.md (+ .json, r7_*.py).

**2026-07-14 — challenger round 7: TTIBS 1.0 (daily buy-weakness mean reversion, from the owner's "proven strategies" web sweep) — FIRST family to SURVIVE triage since round 1. WF/lockbox still pending; champions unchanged.**
- **Where it came from:** a sourced-rules sweep (quantifiedstrategies.com Turnaround-Tuesday variants — the
  IBS article's own thresholds are paywalled, so thresholds were grid-searched, not copied). *IBS* = where
  the day's close sits in the day's range: (close−low)/(high−low), 0 = closed on the low.
- **Concept (LONG only, daily bars off the NQ 5m RTH master):** buy a weak close (IBS < threshold), exit the
  first close with IBS > 0.80, capped at 6 trading days. New file: `augur_strategies/TTIBS_1_0.py`
  (plugin-contract, gap-honest next-open fills, roll-seam flatten guard, __main__ smoke test).
- **Pre-registered triage (2010→2025-06-30, 180 configs, 0.533 pts cost, next-open fills gate-deciding):**
  representative cell `ibs_entry=0.20 / ibs_exit / hold_cap=6 / ma200=off` → **n=442, net $307,208, PF 1.82,
  win 68.1%, maxDD −$25,054, MAR 12.26, avg $695/trade**. All 6 gates PASS (regime spread 46.4% post-2021;
  avg loser 133 pts ≫ artifact floor; ORB corr −0.10; year-max 30.5%; **2022 = +$20,674** — the
  mean-reversion thesis's own stress test, profitable exactly where ENGU-Q lost). 4 of 6 neighbour cells
  (ibs_entry 0.20/0.30 × ma200 on/off) pass ALL gates — a broad shelf, not a spike.
- **The one non-free knob: hold_cap MUST be 6.** hold 2/4 versions of the same trigger fail the
  not-a-disguise gate vs ENGU-Q (corr up to 0.44) — short holds ride the same few-day NQ dip-bounce ENGU-Q
  already owns; only the full-week IBS-recovery exit decorrelates it (r 0.25). The prettiest corner
  (ibs 0.10: PF 2.89, MAR 20.5) is NOT deployable — n=283 < 300 floor, regime-concentrated, and the most
  ENGU-Q-correlated cell.
- **Honest caveats:** (1) G5's ENGU-Q daily-PnL series is a directional repro (its pre-lockbox net didn't
  reconcile to the doc's headline — corr is shape-reliable, not certified; re-verify with a checksum-exact
  repro at the blend stage). (2) Dollar profits are back-loaded (2010–2016 ≈ $25k of $307k) — partly
  mechanical ($/pt fixed while NQ 10×'d); WF folds must show the early-era edge in PF terms. (3) No
  stop-loss in v1.0: worst trade −$16.7k, max adverse excursion −$31k (Jan-2022) — tail must be priced
  before any deploy talk. (4) Close-fill look-ahead haircut measured at 21.5% (published SPY family ~25%) —
  the edge survives honest fills, it isn't a same-bar artifact.
- **Status: 🔬 SURVIVED TRIAGE — same stage DRIVE reached before dying at walk-forward. Next: frozen-config
  WF (≥4/6, WFE ≥0.5) + ES transfer + exact-repro G5 + pre-lockbox 3-leg blend read. Lockbox one-shot
  (2025-06-30→2026-06-30) SEALED — never loaded during triage (loader hard-cutoff), spend only on owner
  sign-off.** Round-6's "inventory fully claimed" verdict stands for *unconditioned* OHLCV patterns; TTIBS
  is the first *calendar/position-in-range-conditioned* family tried, which is why it wasn't covered by
  rounds 1–6.
- Artifacts: session scratchpad ttibs/ (prereg, triage report + .json, drivers); 3 trades hand-verified
  exactly (entry IBS, next-open fill, exit IBS, pnl−cost arithmetic); 0 of 442 trades cross a roll seam
  (48 seams detected, audited).

**2026-07-14 — round 7 stage 2 (walk-forward + ES transfer + blend read): ALL GATES PASS. One blocker
found — a pre-existing ENGU-Q reproducibility defect — before the lockbox should be spent.**
- **Walk-forward (the DRIVE-killer): 6/6 frozen folds net-positive** (DRIVE was 3/6). Early folds are real
  in POINTS/PF terms (fold-1 PF 1.68 / +586 pts, fold-2 PF 1.24 / +225 pts) — the dollar back-loading was
  NQ's ~10× price level, not a missing early edge. Re-tuned WFE 1.99 (gate ≥0.5; DRIVE 0.32–0.43) — every
  OOS fold beat its in-sample expectancy (partly era-inflated; the frozen 6/6 is the meaningful result).
- **ES transfer, no re-fit: PASS** — PF 1.695, net $170,492, 13/16 years positive (ORB's passing bar was
  PF 1.57; DRIVE failed at 1.04). 2022 profitable on BOTH instruments (ES +$30.6k, NQ +$20.7k).
- **Statistics:** edge significance t=3.94 (p=0.0001), 100% of bootstrap resamples profitable; Deflated
  Sharpe 0.96 vs the restricted 30-cell grid.
- ⚠️ **ENGU-Q reproducibility defect (pre-existing — NOT a TTIBS problem):** the deploy config (#149 params
  + breakeven_R 1.5) could NOT be rebuilt from the checked-in `ENGUQ_1M_1_0.py` — two independent attempts
  landed at n=3618 / $276k / DD −$133k vs the documented n=2048 / $474.7k / DD −$65.6k, and the ground-truth
  blotter (`Trading/ENGUQ_DB/blotters/run149_NQ_1m.csv`) opens with a trade the current file never
  generates → entry-logic drift, not a param typo. **Until fixed, every ENGU-Q-relative number is
  directional, not certified** (G5-real corr 0.254 — hold-cap-6 decorrelation confirmed directionally).
  **[RESOLVED 2026-08-05 — it WAS a param mixup, not entry-logic drift: the attempts used the file's
  ES-default params instead of #149's. File certified exact with `NQ_DEPLOY_PARAMS_149`; see Changelog.]**
  ORB's side IS certified: #125 reproduced bit-for-bit (n=4064 / $360,640.26 / PF 1.611 / DD −$9,351.60),
  TTIBS↔ORB corr −0.103. Fix leads: #149's exact params are stored in `optimizer_history.db` (runs table),
  and the 2026-07-14 Pine-port session reproduced #149 successfully — diff that session's invocation
  against the file.
- **Blend read (2010-06-07→2025-06-30, exit-date daily PnL, 1:1:1) — directional pending the ENGU-Q fix:**
  2-leg baseline net $486,509 / DD −$117,070 / net-DD 4.16 / 3 losing yrs (baseline uses the BROKEN ENGU-Q
  repro — hence far below the round-3 figures) → 3-leg with TTIBS: net $793,718 / DD −$124,751 / net-DD
  **6.36** / **2 losing yrs**. TTIBS added +$27.7k during ENGU-Q's 2022 drawdown, −$7.7k during the
  Apr-2025 episode; worst 3-leg day (2025-04-07, −$29.4k) was ~100% ENGU-Q, TTIBS flat.
- **Status & order of operations: TTIBS standalone = fully validated pre-lockbox. (1) Fix the ENGU-Q
  repro → (2) re-certify G5 + the blend on the true legs → (3) owner sign-off to spend the TTIBS lockbox
  one-shot (2025-06-30→2026-06-30 — still sealed, never loaded).**
- Artifacts: scratchpad ttibs/ ttibs_stage2_report.md + ttibs_wf_prereg.md + per-task drivers/JSONs.

**2026-07-15 — round 7 lockbox one-shot (owner signed off): FAIL. TTIBS family CLOSED, lockbox spent.**
- Pre-registered frozen config, plumbing dry-run-verified on a seen year first, then ONE run on signals
  2025-07-01→2026-06-30: **n=16, net −$44,320.56, PF 0.44, WR 37.5%, worst trade −$20,710.66** (inside the
  pre-registered −$25k no-blowup floor). FAIL on the net>0 condition. Not a tail/sizing disaster — the
  pre-lockbox edge (6/6 WF folds, clean ES transfer) simply didn't show up in the held-out NQ year.
- Two months carried the loss (Nov-2025 −$28.9k, Jun-2026 −$16.9k); Jan-2026 +$10.9k; no exits Apr/May.
- **Report-only observations BANKED, not a re-tune license** (the year is spent — one look, same
  accounting as SWING): (1) ES same-frozen-config was POSITIVE in the identical window (+$11,563,
  PF 1.34, WR 72.7%) — NQ-specific failure, not a concept-wide one; (2) signal frequency halved
  (16/yr vs the 15-yr ~29/yr average). Any TTIBS 2.0 must be motivated by new data or a structural
  hypothesis, never by fitting this spent year.
- TTIBS 1.0 remains in the library as 🔬 research (validated pre-lockbox, failed the holdout) — same
  precedent as DRIVE/SWING. Champions and the blend unchanged.
- Program consequence (owner directive: keep hunting / adjust): **GAPFADE — conditioned small-gap fade,
  the #2 candidate from the web sweep — enters triage as round 9** with its own prereg, gates, and the
  same one-look lockbox accounting.
- Artifacts: scratchpad ttibs/ ttibs_lockbox_prereg.md, ttibs_lockbox_oneshot.py, ttibs_lockbox_report.md
  (+ oneshot/dryrun results .json).
- **2026-07-16 addendum — web run #161 (owner asked to SEE a full Auto-Validate on TTIBS): PASS 7/7 —
  but it does NOT reopen the family.** The run exposed and fixed a real engine bug first (see Changelog:
  `run_auto` never passed `index`; broken run #160 = FAIL 2/5 / PF 0.00 / $0 is the bug artifact, kept in
  history). The corrected #161 (XL, 300 trials, 18-mo lockbox 2024-12-30→2026-06-30): IS PF 1.97, lockbox
  HELD +$86,301 / PF 1.55 / 59 tr, ES transfer holds (PF 1.57 / $250.8k / 666 tr). ⚠️ Why this coexists
  with the round-7 FAIL: (1) its Bayesian champion FILLS AT THE CLOSE (blotter entries 15:55, exit next
  close) — the look-ahead-flavored mode round 7 excluded from deploy (next-open haircut ~21.5%);
  (2) different holdout (18 mo, includes the strong 2025-H1) and a config never taken through G3–G6
  (regime spread / ENGU-Q-disguise / year concentration); (3) the pre-registered 12-mo next-open one-shot
  FAILED and remains the binding verdict. #161 = visibility + engine-fix verification, not a deploy case.

**2026-07-15 — round 9 independent replication (parallel session): GAPFADE 1.0 built + triaged from
scratch (216 configs, fixed-%-band + conditioning variant) — DEAD. Same verdict as round 9 below, reached
via a different implementation: 0 of 36 plateau groups clear the pre-registered gates.**
- **Concept:** fade an overnight gap of 0.15–0.6% back toward yesterday's RTH close at the 09:30 open,
  intraday only, flat by close, roll-seam days skipped as fake gaps (48 seams detected; the guard rarely
  bites — seams dwarf the band — but worked when it did). New file: `augur_strategies/GAPFADE_1_0.py`
  (plugin-contract, research-only). 216 configs, 2010→2025-06-30, lockbox never touched.
- **The kill, precisely:** wide-band cells pass PF (best plateau: n=673, $28.2k, PF 1.19) but FAIL G3
  (post-2021 profit share 57.8–90%, regime-concentrated); the `yest_ibs_aligned` cells (the published-edge
  conditioning) fix G3 but FAIL G6 (single-year 55–56%). No cell threads both — and even the "best" group's
  economics are trivial (~$1.8k/yr). Confirms the published naive-ES-negative result extends to NQ even
  with conditioning.
- **Banked findings:** shorts (gap-UP fades) carried 83% of net (PF 1.23 vs longs 1.11) — the OPPOSITE of
  the published claim that gap-down fades are the stronger side; ORB #125 reproduced exactly again
  (n=3,815 / $306,331 / PF 1.61 pre-lockbox); GAPFADE↔ORB corr 0.118 with a 50/50 direction split (not a
  disguise — just not an edge). GAPFADE's lockbox: NOT spent (triage kill = holdout stays sealed).
- Artifacts: scratchpad gapfade/ (prereg, triage report + .json incl. the full 36-group gate scan, drivers);
  3 trades hand-verified to the tick.
- **⚠️ Cross-implementation reconciliation (matters for the round-9 META-FINDING below):** the two
  independent GAPFADE runs agree on DEAD but *disagree on which side carried the residue* — this run
  (fixed %-bands 0.15–0.6%, mirror-stop): shorts/gap-UP fades = 83% of net; the ATR-banded run below:
  longs +$32.8k / shorts −$26k to −$33k. Likely cause: band definition + stop scheme select different gap
  populations. Consequence: the meta-finding's citation of "GAPFADE's long leg" as buy-weakness evidence is
  implementation-dependent — the other three families (TTIBS, CALENDAR, SWING) still support it; GAPFADE
  should be treated as side-agnostic noise, not corroboration.

**2026-07-15 — challenger round 9: the last two web-shortlist entries (GAPFADE + CALENDAR) — both dead; the shortlist is fully dispatched.**
- **GAPFADE** (fade the overnight gap toward prior close, ATR-banded, 54 configs): nets to noise (best MAR
  0.11, $6.8k). The split is the story: **fading gap-DOWNS (buy-weakness) made +$32.8k; fading gap-UPS
  (sell-strength) lost −$26k to −$33k** across the best configs. Clears no bar. Dead.
- **CALENDAR** (turn-of-month long window + pre-holiday drift, 16 configs, roll-safe verified 0/1080):
  the ToM drift is REAL (short mirror loses −$82.5k → genuine long seasonal, not noise) but tops out at
  **MAR 2.19 / $78.7k** — a fact about the market, not a tradeable leg. Clears no bar. Dead.
- **META-FINDING (confirmed across 4 independent families):** the only daily-scale structure that even
  survives triage/WF in this data is **long-only buy-weakness** — TTIBS (round 7: passed WF + ES transfer,
  failed the lockbox), GAPFADE's long leg, CALENDAR's long-only drift, SWING's long-only Donchian — while
  every sell-strength / short-side mirror dies outright. This is an upward-drifting index; shorts only pay
  intraday via ORB.
- **Tally: 9 rounds / 23 concept families / ~1,770 configs · 2 lockboxes spent (SWING ✗, TTIBS ✗).** The
  owner's web shortlist is now fully dispatched (IBS→TTIBS ✗ failed lockbox (round 7) · GAPFADE ✗ ·
  calendar ✗ · delta gate — off-table, owner has no order-flow feed). **No live challengers remain.**
  New candidates require new data or a new owner-sourced idea; the deployed book (ORB×ENGU-Q blend +
  §5.6 overlay) is the working machine.
- Artifacts: session scratchpad round9_report.md (+ .json, r9_*.py).

**2026-07-15 — challenger round 10 (owner: "deep dive the web"): NOISE — the Zarattini/Aziz/Barbon intraday-momentum envelope. Real mechanism, wrong regime. Dead as a challenger.**
- Web deep-dive screening: the 2025–26 retail/quant literature is ~entirely our dead families renamed (ORB
  variants, IBS buy-weakness, gap plays, VWAP fades). The ONE mechanically new candidate: **NOISE** — a
  time-of-day-calibrated envelope around the open (mean |open→bar-t| move over N prior sessions, anchored
  to max/min(open, prior close)); long above / short below, exit on band re-entry / VWAP trail, flat EOD.
  Source: Quantitativo ES/NQ port of the "Beat the Market" paper (reported NQ Sharpe 1.67 at 8× vol-target).
- Faithful port, 54 configs, NQ 5m RTH, house costs: **all 54 net-positive** (the mechanism is real),
  best `LB=14 · band 1.25 · vwap-trail` = **MAR 6.90 / $253.8k / n=4,306** — clears NO bar (champion /
  nearly-beat / third-leg all miss). Corr vs ORB only **0.21–0.25** (distinct engine, ~80% same-direction
  on shared trend days); longs > shorts exactly as the paper reports; median 2.1 signals/session, fee drag
  up to 48% of gross on high-turnover cells; `flip` verified a no-op (hand-traced, not a bug).
- **Era verdict (the headline, pre-flagged from the authors' own caveat): all top-5 REGIME-CONCENTRATED —
  three post NEGATIVE 2010–2017 subtotals.** The paper's "flat until 2018" weakness replicates exactly on
  NQ. Same bucket as DRIVE/VWAPT: a post-2018 vol-regime harvest, not a durable edge.
- Status: 🔬 research knowledge — revisit ONLY as a regime-conditional diversifier candidate if the
  post-2018 regime is ever accepted as the trading assumption (it is not, per house rules).
- **Tally: 10 rounds / 24 concept families / ~1,820 configs · 2 lockboxes spent · no live challengers.**
  Both web sweeps (owner shortlist + deep-dive) are now exhausted.
- Artifacts: session scratchpad round10_report.md (+ .json, r10_*.py incl. the hand-verified sigma check).

**2026-07-15 — round 11 (owner: "deep dive the web, beat ORB"): web sweep round 2 + an ORB
external-conditioning diagnostic. Both come back empty — and the emptiness is now independently published.**
- **Web round 2 (sources round 1 never opened):** Quantpedia free tier, Alvarez Quant, Quantifiable Edges,
  Davey/Build Alpha, fresh 2023–26 SSRN/arXiv — nothing clears the bar (all graveyarded families,
  cross-sectional stock universes, or ~15-occurrences-in-60-years breadth thrusts). Key find = independent
  corroboration: a **May-2026 arXiv falsification series (Mesfin, 2605.04004 + two companions)** ran
  essentially our program on MNQ 5m 2021–25 at honest costs — 14 OHLCV signal families, none pass; no ML
  config beats the 51.8% base rate. Our graveyard conclusion is the published state of the art, not a
  house quirk.
- **ORB conditioning diagnostic** (§5-style slice study on the champion blotter, NO config search, window
  2010→2025-06-30 with the final year held out; blotter reproduced exactly: n=3,815 / $306,331 / PF 1.607).
  Sliced by VIX bins, VIX-vs-20dMA, VIX3M term structure, day-of-week, FOMC/CPI/NFP days, P/C quintiles —
  era-stability + permutation tests + overlay double-count checks. **Pre-stated graduation bar: NONE
  graduate.**
  - VIX bins = the one clean monotonic pattern (PF 2.06 at VIX<13 → 1.31 at VIX>30, stable both eras) —
    but mean stop-distance rises 3.5× across the same bins, so the deployed **§5.6 risk-parity overlay
    (size ∝ 1/stop) is ALREADY harvesting exactly this effect** — independent external validation of the
    overlay's rationale. A VIX tilt on raw ORB would double-count it.
  - Day-of-week: Wednesday's apparent weakness is 86% FOMC/CPI contamination (108/125 FOMC days = Wed);
    Wed-ex-event PF 1.61 = baseline → the gate RFE's original "dow uninformative" call CONFIRMED. Friday
    PF 1.77 looks genuine but permutation p=0.485.
  - Event days: **FOMC-day ORB PF 1.30 (era-1 net-losing, PF 0.86), direction stable both eras — but n=125,
    permutation p=0.904 → banked as a WATCH item only**, not actionable.
  - Every mean-shift delta fails permutation (p 0.25–0.90): the PF patterns are tail-shape effects the
    5-bar trail already manages, not size-tilt fuel.
  - Data notes: CBOE's free equity put/call feed is DEAD since 2019-10-04 (no free replacement found);
    ALFRED `downloaddates` returns FOMC revision-dates not meeting-dates (scraped federalreserve.gov
    instead); alfred/bls block plain urllib — browser fetch required.
- **Round-11 verdict: "beats ORB" is not on the open web.** Remaining levers, in order: (1) **more
  instruments** for the validated ORB recipe — needs new 5m history (YM/RTY/CL/GC), an owner
  data-acquisition decision; (2) the **order-flow program** at 3+ months of accumulated data (~Oct 2026);
  (3) **owner-originated ideas**. More configs or conditioning on the same public information is now
  quadruple-confirmed dead money.
- Artifacts: scratchpad orbcond/ (orbcond_report.md, results + followups .json, blotter csv, drivers);
  round-2 research summaries in-session.

**2026-07-16 — challenger round 12 ("new params on the promising ones"): NOISE-2 became the program's strongest challenger — 4 of 5 battery gates — then FAILED ES transfer. No lockbox fired; family shelved with its holdout INTACT.** [UPDATE 2026-08-11: lockbox since SPENT — read by full-window validates #202/#203 and the 2026-08-11 gate test; confirmatory only from here.]
- This round's grid (108 configs): **wider symmetric bands (1.5× vs the paper's 1.0×) + VWAP exit turned NOISE
  regime-healthy on NQ 5m** — the pre-registered question answered YES: LB14/1.5/1.5/vwap/both/all-day =
  MAR 8.14, n=3,147, $254.4k, PF 1.31, DD −$31.2k, 2010–2017 **+$15.8k**, corr vs ORB 0.22. Long-only and
  time-window cuts HURT this family (unlike everywhere else in the program); 1-minute execution kills it
  (2010–17 flips negative) — the edge stands on 5m only. DRIVE closed permanently in the same round
  (best-ever MAR 10.91 long-only + gap-align, still regime-concentrated at 20.8% pre-2021).
- **Validation battery (pre-registered, all-five-or-nothing):** C1 walk-forward **PASS** (frozen 5/6 folds
  OOS-positive; per-fold re-selection over the full grid doesn't crater but never beats the frozen config) ·
  C2 neighborhood **PASS** (mean neighbor MAR 6.19 ≥ 4.89) · C3 family health **PASS** (median 5.91 ≥ 5) ·
  C5 bootstrap **PASS** (P(net≤0)=0.0000, 5th-pct +$140.7k) · **C4 ES TRANSFER FAIL: PF 1.123 < 1.2**, ES
  era table re-concentrates (2010–17 −$11.6k) and ES avg loss 5.9 pts = fill-artifact zone. **Verdict:
  FAIL — the edge does not travel; working suspicion = NQ post-2018-regime specificity.** [Note: this
  1.2 threshold is NOISE's own pre-registered promotion bar, not the engine's generic per-run transfer
  check (`validate.py`, PF >= 1.0) — that looser gate can show "pass" on an individual validate run
  (e.g. #225, PF 1.033) without NOISE having cleared this stricter bar. See NOISE.md for the full
  reconciliation.] Precedent note:
  TTIBS PASSED the ES gate and still died at its lockbox — 4/5 with the transfer gate failed earns no look.
- Status: **NOISE-2 = 🔬 research shelf, strongest failed challenger of the program.** Its lockbox was
  NEVER spent at the time — honestly revisitable if a year of new data changes the regime picture.
  [UPDATE 2026-08-11: lockbox since SPENT — read by full-window validates #202/#203 and the 2026-08-11
  gate test; confirmatory only from here.] Banked autopsy for
  any revival: the VWAP exit whipsaws in extreme vol (2020: −$91.7k on vwap-exits vs +$84.1k on EOD-flats)
  → test a vol-conditional exit first.
- **Tally: 12 rounds across both sessions · ~2,000 configs · 2 lockboxes spent · 0 beat ORB.**
- Artifacts: session scratchpad round11_report.md, noise2_battery_report.md (+ per-condition .json,
  r11_*.py, run_c1_walkforward.py, r11_verify_yes.py).
- **2026-08-05 — status change: promoted to backend-testable plugin `NOISE_1_0.py`** (owner-directed:
  it passes the IS/WF bar the owner set; ES-transfer caveat and unspent lockbox carried in the file
  docstring). Parity-gated to the round-11 frozen numbers; runnable in Builder → Auto-Validate.
  [UPDATE 2026-08-11: lockbox since SPENT — read by full-window validates #202/#203 and the 2026-08-11
  gate test; confirmatory only from here.]
- **2026-08-08 — protective stop found and validated (pre-lockbox), reviewer-audited.** NOISE had NO
  stop (VWAP cross only), which is why its tail was naked (worst trade −$15,466). A stop at **1.0 ×
  the entry bar's own band excursion** improves every axis at once: net $254.4k→**$268.4k**, maxDD
  −$31.2k→**−$21.7k**, worst trade −$15.5k→**−$4.7k**, MAR 8.14→**12.39** (271 stops / 3,185 trades).
  Audit: stop-disabled reproduces baseline to the cent; 0 stops on the entry bar; 0 optimistic fills;
  tail genuinely truncated. Mechanism: after a breakout entry the VWAP exit sits far behind, so
  losers ran unchecked; the stop cuts exactly that, and the freed position re-enters. **Caveats: the
  family's lockbox is SPENT — this variant is NOT holdout-tested (paper-forward only) — and the stop
  does NOT fix regime concentration (pre-2018 stays ~6% of profit).** Time stops, EMA-cross and
  chandelier replacements were all worse than baseline. Files: `augur_strategies/NOISE_1_0.py`
  (stop_mode/stop_k, default off), `tools/noise_exits_research.py`,
  `docs/samples/noise_exits_report.md`.

**2026-07-17 — challenger round 13 (owner: import + test TradingView's most-boosted community
strategies): 12 verbatim Pine→Python ports, ~250 pre-registered cells — 0 of 12 survive triage.
Full running record: [`TV_SWEEP.md`](TV_SWEEP.md).**
- **The source:** the in-chart Community-scripts table sorted by boosts (BB+RSI Double 46.7K ·
  MACD+SMA200 30.4K · SuperTrend 24.4K · MACD/RSI-oversold 17.6K · PMax 16.6K · Hull Suite 14.2K ·
  AO+Stoch 13.5K · Golden Cross 10.9K · Flawless Victory 10.8K · EMA-cross 10.7K · Ichimoku-combo
  10.3K · RSI-Divergence 9.8K; 3Commas Bot + Ultimate Strategy Template skipped as non-strategies).
  Sources pulled verbatim (pine-facade; #4 from the author's GitHub — TV source protected); ported
  to 12 plugin files with TV-parity fills (close-signal → next-open, real stop-order semantics),
  roll-seam guards, and per-port hand/replay verification (ORB #125 anchor reproduced exactly in
  every triage run).
- **Kill summary (NQ 5m deciding, NQ/ES 1m+5m breadth):** as-shipped configs flat-to-negative
  everywhere (BBRSI −$171k; EMAX −$98k/5m and −$761k/1m; AOSTOCH negative on all four datasets;
  best published read anywhere = GOLDX MAR 2.45). Every family's best refined corner is the SAME
  long-only drift shelf (MAR 3–7.8, PF 1.2–1.6, corr vs ORB ≈ 0) — below the MAR ≥ 8 bar; the
  round-9 "long-only buy-weakness / shorts never pay" meta-finding reproduced 8 more times. High
  win rates (67–72%) are all stop-less dip-holding with 85–150-pt average losers. ICHIHULL's
  famous TV backtest is a `security()` repaint — the honest port is a coin-flip. **No family
  reached walk-forward; all 12 lockboxes sealed/unspent.**
- Notable side-settlement: **SUPERTREND 1.0/2.0's "not strongly validated" is now a measured
  verdict** — the verbatim Kivanc port (`SUPERTREND_3_0.py`) has no honest edge (0/24; ES 5m and
  both 1m feeds negative).
- **Tally: 13 rounds · ~2,250 configs · 2 lockboxes spent · 0 beat ORB. Three public-strategy
  sources now fully dispatched (web shortlist · web deep-dive ×2 · TV top-boosts).** Next-edge
  paths unchanged: more instruments (owner data decision) · order-flow (~Oct 2026) · owner ideas.
- Artifacts: `TV_SWEEP.md` (prereg + per-strategy records) · 12 committed ports in
  `augur_strategies/` · session scratchpad r13/ (driver + per-strategy JSONs, tv_sweep/ pine pulls).

**2026-08-05 — challenger round 14 (owner: "find more strats online and test them"): fresh web hunt
for mechanically-NEW candidates. Two found; both closed with evidence; zero survive to a build.**
- **Sweep:** 4 targeted searches over 2025–26 sources. Everything else found = (a) the graveyard
  renamed (listicle ORB/scalp/spread setups), (b) commercial systems with undisclosed rules
  (untestable), or (c) NEW falsification literature that independently agrees with our rounds 1–13:
  arXiv 2605.04004 (14 OHLCV families on MNQ 5m, none survive costs — the Mesfin series round 11
  already cited) and arXiv 2605.17724 (LSTM + gradient boosting on MNQ 2023–25: OOS accuracy
  50.0–50.9% ≈ coin flip).
- **Candidate 1 — the OVERNIGHT DRIFT (Boyarchenko/Larsen/Whelan, NY Fed SR 917 / JF): REPLICATED
  on our own ETH masters, then CLOSED by arithmetic.** `tools/r14_overnight_check.py` measured the
  paper's 02:00→03:00 ET window per night, 2010-06→2025-06 (sealed year untouched): NQ pre-2021
  +0.749 pts/night (the drift is real and in our data) — but the pre-registered overnight cost line
  (0.783 pts RT = comm + 0.5-pt Globex slippage, round-6 precedent) already exceeds it; net at 1
  contract = **−$16.2k over 15 yr** (ES: −$85.7k). Post-2021 mean +0.163 NQ / −0.123 ES ≈ zero —
  matching the authors' own July-2026 follow-up ("The Disappearing Overnight Drift": the window that
  made ~3.7%/yr has averaged ~zero since 2021). Only fat year = 2020 (+3.5 pts/night, COVID vol) =
  regime concentration. **Real anomaly, never retail-harvestable at our costs, and dead since 2021
  per its own discoverers AND our data. No DAWN build; nothing spent.** Independently re-confirms
  round-6 GLOBEX: the overnight session has no honestly-fillable edge at these costs.
- **Candidate 2 — "push-response" anomalies (arXiv 2511.06177, Nov-2025): SKIPPED, unimplementable.**
  Tick-scale NBBO event-time effect on SPY (lags measured in ticks), no stated effect size, no
  transaction-cost survival claim. Below our 1m bar resolution — same class as the 2026-07-14 10s
  order-flow probe (real microstructure, untradeable here).
- Also re-screened and NOT re-opened: intraday momentum first-30min→last-30min (= LDM, closed with
  placebo control round 8), NR7/compression-conditioned breakouts (conditioning on the same OHLCV =
  quadruple-confirmed dead money, round 11), gap continuation (RELAY/DRIVE gap-align, rounds 3–6).
- **Tally: 14 rounds · 3 public sources exhausted + 1 fresh hunt · 0 beat ORB. The falsification
  literature now says what the program says.** Paths unchanged: order-flow (~Oct 2026) · owner ideas
  · fix the ENGU-Q repro defect (still the highest-value open item).
- Artifacts: `tools/r14_overnight_check.py` (+ output table in the commit message / this entry).

**2026-08-05 — challenger round 15 (owner: "find more strats online"): systematic-literature sweep — the Mesfin (2026) GMM regime-state signals DO NOT REPLICATE. Fourth online sweep closed.**
- The sweep (Quantpedia catalog + 2024–26 SSRN/arXiv) surfaced one genuinely new signal class: **GMM/Markov
  regime-state models** — the two "positive controls" of an arXiv MNQ falsification study (Mesfin 2026)
  whose main result independently reconfirms this program's own conclusion (14 common OHLCV signal
  families, all dead at friction; gross-edge ceiling ~1–1.5 pts on 5m bars).
- **Causal reconstruction on 16y NQ (pre-registered spec, 12 cells, zero mining):** monthly-refit GMM k=3
  (trailing 24-mo, fit-window-only standardization), causal 200-bar Markov transitions, fixed cluster-naming
  rule. Results: **W1 "RTH Confluence" paper cell MAR 0.17** ($3.6k, n=252; pre-2021 conditional mean
  −2.19 pts/trade → the conditional edge DOES NOT HOLD in old data) · **W2 "London Signal B" paper cell
  net −$59.5k** (PF 0.92) — and it fires **20–25× the paper's reported trade count**, strong evidence the
  paper's real pipeline contains undisclosed persistence/smoothing machinery. Per pre-registration that gap
  was NOT reverse-engineered post-hoc. The paper's own falsification probe (1-bar delay degrades the edge)
  reproduced directionally — the reconstruction is not obviously broken; the disclosed spec just does not
  carry the claimed edge.
- Verdict: **class closed** unless the author publishes the full pipeline. Also logged: Maróy (2025)
  SSRN 5095349 (exit-strategy variants for the shelved NOISE family) — paywalled, parked as a lead.
- **Four online sweeps now closed** (owner shortlist · deep-dive · TV top-boosts · systematic literature).
  Tally across both sessions: 15 rounds · ~2,050 configs · 2 lockboxes spent · **0 beat ORB**.
- Artifacts: session scratchpad round14_report.md (+ .json, r14_*.py, mesfin2026_fulltext.txt).

### Other strategies
| # | Strategy | Type | Status (2026-06-20 screen) |
|---|---|---|---|
| 1–4, 9–12 | ENGU 1.1.20 / 1.1.21 / 1.2.1 / 1.3.1–1.3.5 | engulfing reversal | mostly WEAK/FAIL; 1.3.4 the least-bad (WEAK) |
| 5–7 | REVERT 1.0 / 1.1 / 1.2 | mean reversion | FAIL |
| 8, 16 | VWAP FADE 1.0 / 2.0 | fade stretch from VWAP | FAIL / weak |
| 14, 15 | SUPERTREND 1.0 / 2.0 | ATR trend-follow | ❌ settled by round 13: verbatim port (`SUPERTREND_3_0.py`) has no honest edge (0/24 cells) |
| 17 | OVERNIGHT HOLD 1.0 | close→open risk premium | FAIL |
| 13 | GAINZ RF 1.0 | random-forest signal strategy *(a strategy, not a gate)* | in library; not a validated deploy candidate |

---

## 4. ML gate (meta-labeling) — how it works + what we learned

**Engine:** `augur_engine/ml_gate.py`. **Board:** §3A (models) + §4 "ML-gate validate".

### How the honest test works (`gate_validate`, board 4.10)
The comparison is **always gate vs. ungated** (same trades, filter on/off), scored by
**recovery factor**. Never compared to a different strategy.
1. **PICK (in-sample):** seal the last 12 months. On the rest, try 9 gates (3 models ×
   3 cut-offs), keep the best by recovery factor. If none beats ungated → stop.
2. **CHECK:** the chosen gate must beat ungated in each of 4 time windows.
3. **LOCKBOX (one look):** the winner — only the winner — is tested once on the sealed
   12 months. `HELD` (green light) or `FAILED`. **This**, not the in-sample slice, is
   what decides "proceed." The lockbox is still historical, so HELD earns a *real*
   forward test — it is not itself the forward test.

Leakage-safe by construction: the gate only ever trains on trades that finished before
each new trade; 30-trade warm-up ungated; refit every 25; samples weighted by |PnL| so
cut-off 50% ≈ positive expectancy (matters for low-win-rate strategies).

**Entry features are CAUSAL as of the fill bar's open (fixed 2026-08-10).** The market
features (momentum/ATR/trend/range-position) are built from bar closes, so a trade
filled at bar E's open must read features as of bar E-1's close, not bar E's — reading
row E leaked that same bar's own high/low/close into the score. `entry_features_causal`
(`augur_engine/ml_gate.py`) shifts the market columns down one row before `gate_trades`,
`gate_explain`, `gate_calibration`, and `gate_feature_select` index by entry bar; the
clock columns (tod_sin/tod_cos/dow) are known at the open and stay unshifted. Whole-array
uses (VIF collinearity, adversarial validation) were never affected.

### KEEL — the skill-gated expectancy tilt (2026-09-06, owner: "create your own ML")

**Engine:** `augur_engine/ml_keel.py`. **Where it shows:** every Auto-Validate's `gate_validate`
block now carries a `keel` row (comparison-only, never crownable — same standing as the TILT
rows); PAPER leg `NOISE_SBS_V90_K` (control `NOISE_SBS_V90`) from 2026-09-08. Bench:
`tools/keel_bench.py {noise|orb|engu|orbes}`.

**Evidence that shaped it (138 gate-bearing runs swept from Firestore, 2026-09-06):** the crowned
CUT — the only crownable mode — has a median post-fix lockbox delta of exactly **$0** vs ungated
(rec ratio 0.999, 33% positive). **TILT is the only spending mode with a positive median**
(+$9,030, 70% positive, avg size 1.01×). **xgb is the worst model out-of-sample in every mode**
(lockbox rec-ratio medians 0.72 / 0.80 / 0.77) despite 16 crowns. No model family has a median
lockbox rec ratio meaningfully above 1.0 in any mode. Literature read (de Prado bet sizing,
Joubert/Meyer meta-labeling architecture, drift-adaptive ensembling) points the same way:
continuous sizing over thresholds, per-strategy models, and measure sizing skill separately
from classification skill.

**What KEEL is:** every trade is taken (size 0.5×–2×, never 0); a |pnl|-weighted logistic and an
ExtraTrees regressor on `sign(R)·log1p(|R|)` score each trade's *expectancy* (not win-rate) from
the gate's 13 causal features + 7 new ones (60m Bollinger/Keltner compression state and ratio,
gap in ATR, 5-bar body ratio, run length, day-range position, realised-vol ratio); members are
stacked in z-space with weights earned from each member's own out-of-sample **dollar ledger**
(t-stat of `pnl × z` over the last 600 resolved trades), and the tilt slope is scaled by the
combined score's ledger the same way: `size = clip(1 + 0.5·trust·z, 0.5, 2.0)`,
`trust = clip(t/2, 0, 1)`. Recency weights `exp(−age/400)`. No skill → size 1 = raw.

**Four-leg read (v4, pinned 2010-06-07→2026-06-30, LB from 2025-06-30, + untouched 2026-07→09-04 tail):**

| leg | RAW pre net / DD / MAR | KEEL v4 pre | incumbent TILT pre | KEEL LB | TILT LB |
|---|---|---|---|---|---|
| NOISE #243 | $335,167 / −18,425 / 1.22 | **$389,996 / −16,051 / 1.63** | $407,879 / −21,834 / 1.26 | −$4,735 (MAR 3.38 vs 3.74) | +$16,077 (3.63) |
| ORB #234 NQ | $300,779 / −29,142 / 0.69 | $301,879 / −36,635 / 0.55 | $307,740 / −32,884 / 0.62 | $0 (stood down) | +$24,219 (3.65) |
| ENGU-Q #265 | $339,822 / −61,031 / 0.37 | $335,832 / −61,031 / 0.37 | $413,190 / −58,910 / 0.47 | **+$15,410 (7.22 vs 5.83)** | +$15,018 (5.30) |
| ORB #234 ES | $41,958 / −41,812 / 0.07 | $40,387 / −43,734 / 0.06 | $56,323 / −38,948 / 0.10 | +$1,040 (0.52) | +$3,681 (0.61) |

Year-by-year pre-lockbox delta vs raw: NOISE **t 1.79** (8/15 years), ORB 0.12, ENGU-Q −1.19
(−$249/yr), ES −0.09; the incumbent logistic/et TILT: 2.68 / 0.42 / 2.16 / 1.19.

**Verdict, stated plainly.** KEEL is the safer overlay, not the richer one. It is the only overlay
that is neutral wherever there is no edge (ORB NQ/ES and ENGU-Q pre-lockbox: within $4k of raw)
and it improves MAR where there is one (NOISE pre-LB 1.22→1.63 with drawdown *down*; ENGU-Q
lockbox 5.83→7.22). It does **not** out-earn the a-priori |pnl|-weighted logistic TILT in-sample
on any leg — that construct remains the strongest money-maker in the whole ML family and it pays
for it in drawdown. The honest gap between the two is the price of self-auditing: with true
score/pnl correlations of 0.03–0.10, a 600-trade ledger cannot confirm skill quickly, so KEEL
under-sizes the good years and stands down in the bad ones. Iteration log (v1–v4) and the
reasons for each change are in the module docstring; the v1 NOISE result (MAR 2.06) is the best
single number but its ledger trusted ORB, which has no signal, so it was not kept.

**Standing:** comparison-only row + forward paper test. Not crownable, not adopted. The clean
evidence path is `NOISE_SBS_V90_K` vs `NOISE_SBS_V90` on MAR from 2026-09-08.

**v5 (2026-09-07, owner: "earn more without adding drawdown").** Same model and ledger; only the size
schedule moves. 288-cell read on the saved v4 walks (slope × ceiling × floor × trust scale), rule =
pre-lockbox drawdown not worse than raw on the deployed legs: **no cell passes on ORB** (its drawdown
worsens in every cell, so ORB stays overlay-free), the NOISE/ENGU-Q passing cells form a plateau at
floor 0.75 / slope 1.0–1.5 / trust from t 0.5→1.0, and **the up-only floor (1.0×) was rejected — it
earns most but adds drawdown**. Chosen cell: slope 1.5, floor 0.75, ceiling 2.0, trust clip((t−0.5)/0.5).
Real walk: NOISE pre-LB **+$130,826** vs raw (v4 +$54,829; incumbent tilt +$72,712), DD −$19,213 vs
−$18,425 raw, MAR 1.63 unchanged, year-by-year **t 2.87** (tilt 2.68), lockbox −$5,941 at exactly raw's
drawdown, tail 0. ORB −$3,158 / ENGU-Q −$13,363 pre-LB → NOISE only. Paper leg `NOISE_SBS_V90_K5`
(control `NOISE_SBS_V90`); claim = more net than control at no worse drawdown, and more than the K leg.
Third read on the spent window — forward evidence only.

**v6 (2026-09-07) = v5 + FAST-DISTRUST, read the Auto-Validate way (IS pick → WF → one lockbox look) on
the runs' own stretches.** The v5 lockbox on #304 exposed the design flaw: a 600-trade ledger is ~a year
of NOISE trades, so after skill faded it kept sizing 2× for months (LB DD −$44.7k vs raw −$24.5k). v6 adds
a second ledger of the same dollar statistic over the last 100 resolved trades that can only CUT trust
(`clip((t100+0.5)/1)`). Pre-registered before it ran; plateau: fast windows 50–100 all work, 200 is too slow.
| run · stretch | RAW | best old ML | KEEL v6 |
|---|---|---|---|
| #243 WF | $303,685 / DD −18,425 / MAR 1.88 | CUT logistic@0.50 $281,971 / −13,766 / 2.33 | **$417,111** / −23,145 / 2.05 (yr-by-yr t 2.70, 8/10) |
| #243 LB | $60,615 / −22,096 / 1.83 | crowned CUT $59,513 / 1.80 | **$66,294 / −22,096 / 2.00** |
| #304 WF | $316,495 / −16,917 / 2.13 | crowned CUT $314,103 / −10,820 / 3.31 | $365,661 / −13,932 / 2.99 |
| #304 LB | $82,123 / −24,510 / 2.24 | TILT $87,726 / −31,160 / 1.88 | $79,376 / −28,446 / 1.86 |
| #314 ORB, #309 ENGU-Q | — | — | identical to raw in the lockbox (stands down) |
Honest note on the IS→WF discipline: the IS stretch (≈1,500 NOISE trades) is too short to warm a 600-trade
ledger, so an IS-only pick of the size schedule lands on "nearly raw"; the v4–v6 constants are design
defaults informed by the whole history, and the paper legs are the untouched test. Paper leg
`NOISE_SBS_V90_K6` replaces the never-traded K5 leg (control `NOISE_SBS_V90`).

**v7 (2026-09-07) = v6 + SHADE WHEN WRONG.** Same pass also tried a 50-trade fast window (better on #304's
lockbox, worse on #243's — noise-level either way), a dual 50/100 ledger, calendar-day ledgers (45 d bad, 90 d
a wash) and a drawdown brake (never worse DD, but a third of the WF gain gone). The one change that helped
BOTH lockboxes at lower drawdown: when the fast ledger reads t < −1, lean against the score, size =
clip(1 − 0.5z, 0.75, 1.25), on ~10% of trades. #243 LB $69,575 / DD −21.0k (raw $60,615 / −22.1k, MAR 2.21
vs 1.83); #304 LB $79,414 / DD −25.3k (raw $82,123 / −24.5k; v6 $79,376 / −28.4k); WF unchanged. Paper leg
`NOISE_SBS_V90_K7` beside K6 = forward A/B of "stand down" vs "lean against".

**v8 (2026-09-07) = SYMMETRIC shade, fast window 50.** Grid (window 50/100 × shade trigger −0.5/−1/−1.5 × lean
0.5/1.0 × bounds 0.75–1.25 / 0.5–1.5) on both NOISE runs: **every shade cell beats no-shade on the summed
lockboxes** (148k–166k vs 139k–146k; raw 142.7k) and the harder the lean the more they earn, at ~2% of
walk-forward. v7 with window 50 on #304: WF $354,489 / DD −13.9k / MAR 2.90; LB **$89,255 / −24,510 / 2.43**
(raw $82,123 / 2.24). v8 = window 50, trigger −0.5, lean 1.0, bounds 0.5–1.5: #304 LB **$103,078** at raw's DD;
#243 LB $59,576 at DD −19.9k (raw −22.1k); WF +34% / +10%. Paper ladder from 2026-09-08: K6 stand down →
K7 mild lean → K8 full lean, one control. If the ladder is monotone forward, the shade is real.

**v9 (2026-09-07) = v8-100 × the compression tilt.** Same pass tried lean 1.5 (symmetric slopes) and a
slow-ledger boost: both a wash. The orthogonal lever is the TTM round-6 keeper (coiled-hour trades earn 2-3×
EV R, lockbox-repeated): an a-priori 1.5× on trades entered while the 60m squeeze is on (13% of NOISE
trades), capped 3×. Stacked on v8-100: #243 WF **$480,796** (raw $303,685, DD −21.3k vs −18.4k, MAR 2.57),
LB **$101,242** (raw $60,615) at DD −18.3k (better), MAR 3.70; #304 WF $434,115 (raw $316,495, DD −18.0k vs
−16.9k, MAR 2.74), LB $100,820 (raw $82,123) at DD −29.6k vs −24.5k. 2× = more money but +43% lockbox DD on
#304 → rejected. **Raw × compression alone (no model)**: #243 WF $403,039 / LB $80,641, #304 WF $429,542 /
LB $101,578, with drawdown BETTER than raw everywhere — the tilt is the stronger risk lever, KEEL the stronger
money lever. Paper: `NOISE_SBS_V90_K9` + `NOISE_SBS_V90_C15` (compression only, the attribution control).

**THE TILT TRAVELS (2026-09-07).** Same 1.5× coiled-hour multiplier, no model, no per-family fitting, read on
each crown's own stretches:
| crown | WF raw → tilt | LB raw → tilt |
|---|---|---|
| ORB #314 | $308,124 → $347,779 (DD −28.9k → −32.8k) | **$87,132 → $101,788 at identical DD** (MAR 3.80 → 4.44) |
| ENGU-Q #309 | $470,976 → $534,331 (DD −44.4k → −48.7k) | **$85,511 → $109,921 at better DD** (MAR 1.75 → 2.32) |
| NOISE #304 | $316,495 → $429,542 (DD better) | **$82,123 → $101,578 at better DD** |
KEEL on top: ENGU-Q WF $576,379 at DD −41.3k (better than raw) with v9, lockbox = the tilt alone (model stood
down); ORB v8/v9 DD −40k/−47k vs −29k → **no KEEL on ORB**. v9 with fast window 50 on NOISE #304: WF $421,474
at DD −14.4k (better), LB **$121,069** at DD −25.1k (MAR 3.21 vs 2.24). Paper: `ORB_R6_C15`, `ENGUQ_309_C15`,
`ENGUQ_309_K9`. The round-6 memory's "ORB +45% DD" was #234; on the #314 crown the lockbox DD is identical.
**v10 (2026-09-08) = v9 with fast window 50, NOISE K9 leg only.** Chosen on year-by-year consistency: WF
t 3.41 vs 3.00 (#243), 2.93 vs 2.11 (#304), WF DD better on both; #243 WF $489,113 (best of any variant),
LB $70,527 at better DD; #304 LB $121,069 at DD within 3%. Graded-by-depth (1.25/1.5/2) and strict
(ratio<0.85 only) compression both lose to plain on/off. Compression-only has the highest yearly t of all
(4.6, 9/10 years) — the most consistent effect in the study; KEEL adds money at t≈3.

**Model-side round (2026-09-08), 8 full-walk experiments on both NOISE runs with the v10 schedule:** tail-winner
member (P(R>2)), deeper ExtraTrees, per-member fast ledgers, τ 1000, refit every 10, combinations, tail-only.
**None beats v10 on both runs in both stretches** — each wins one run's lockbox and loses the other's (e.g. τ 1000:
WF better on both, LB net better on both, LB DD worse on both by 14–66%; tail member: #243 LB collapses to
$43.7k). The model stays as it is.
**Structural scan (entry hour, side, weekday, bars-in-session) on both NOISE runs:** shorts carry the higher EV R
everywhere but a 1.5× short tilt worsens both lockbox DDs; the first hour is strong pre-2025 and dead in the
lockbox (regime); **Friday is the best weekday in both windows of both runs** (EV R 0.47/0.51 on #243, 0.39/0.38
on #304 vs ~0.25 other days) and the 1.5× Friday tilt helps 9/10 WF years on both (t 4.35 / 3.76).
**v11 = v10 × 1.5 Friday, NOISE only:** #243 WF $523,751 (v10 $489,144) at DD −19.8k (better), LB **$86,074**
(v10 $70,527, raw $60,615) at DD −19.9k (raw −22.1k); #304 WF $490,614 at DD −16.6k (raw −16.9k), LB **$139,016**
(v10 $121,069) at DD −26.9k (raw −24.5k). Fails ENGU-Q's lockbox (24h tape); on ORB comp×Friday lifts the lockbox
($102k→$123k at DD +2%) but costs WF drawdown (+14%) — not deployed there. Paper: `NOISE_SBS_V90_K11`.

**Four-thread research round (2026-09-08), one harness (`scratchpad keel_lab.py`), one rule: beat v11 on both
NOISE runs in WF, LB DD within ~10%, yearly t ≥ 2.5, never pick on the lockbox.**
- Calendar/event (70 candidates: Friday split by NFP/opex/other, Monday, FOMC-week Wednesday, month turn, week of
  month, quarter-end, holidays, summer, day-of-month windows): **0 pass**. First-Friday is the strongest Friday
  sub-cell ($252/trade vs opex-Friday $80) but re-weighting within Friday never beats the uniform 1.5×. A broad
  "days 8–28 of the month" tilt passes WF and t but blows #243's LB drawdown at any honest magnitude — disqualified.
- Trade-sequence/state (37 candidates: loss/win streaks, recent form, own-drawdown state, trade number in day, time
  since last exit, bars into session): **0 pass** at 1.5×/0.75×. Rare-condition "size down" variants are just
  leverage in disguise (t 3.5–4.0, LB DD +50%); the one stable signal (trailing-50-trade form momentum, t 2.9/2.6)
  only clears the DD cap when throttled to 1.08×/0.96× by watching that cap — disqualified, and worth ~5%.
- Cross-family (ORB #314, ENGU-Q #309, WF-selected): **squeeze DEPTH** (2× when sq60_ratio < 0.85, 1.5× on, 1× off)
  beats flat 1.5× on both — ENGU-Q LB $109,921 → $115,182 at DD −47.3k → −42.4k (better), WF $534k → $575k; ORB LB
  $101.8k → $105.7k at flat DD. **ORB comp × Friday 1.5×** is the one stack clearing every gate: LB $123,072 at DD
  +1.8%, t 2.04 (8/10). Friday does NOT travel to ENGU-Q. ORB first-30-min and short-side tilts are real (t 3.8 /
  2.9) but cost +49% / +57% LB DD. ENGU-Q is long-only (side tilt moot). On NOISE depth is marginal (+2% WF, t 2.3)
  → NOISE keeps flat 1.5×. Paper: `ORB_R6_C15F`, `ENGUQ_309_CD`.

- **Cross-strategy state, day structure and NQ-vs-ES divergence (2026-09-08/09, 14 candidates): 0 pass.**
  Whether ORB had already fired or resolved that day, opening-range width vs ATR, the overnight gap, and the
  NQ-minus-ES 60-minute return z-scored and signed against the trade. Two facts worth keeping even though no
  tilt survives: a NOISE entry after ORB has fired is worth less (EV R 0.25 vs 0.31) but cutting it loses money
  in every walk-forward year; and "relative-oversold" entries, where NQ has lagged ES by over a sigma against
  the trade, are the **worst** divergence bucket (EV R 0.14 / 0.03), so divergence is a trend signal, not a
  reversion edge. Every broad size-up here (no-ORB days, narrow openings, big gaps, fighting the tape) earns at
  t 3–5 with drawdown up in proportion — leverage, rejected. Lab: `keel_xstate.py`, `keel_esdiv.py`.

### v12 — the event hole (2026-09-09): the first NEW-INFORMATION lever that works

Everything above searches the same features harder. This one adds information that was never in the dataset:
the Fed's own published FOMC calendar (`tools/data/fomc_dates.txt`, scraped from federalreserve.gov, now carried
forward to 2027-12-08 so the tilt fires live). Meeting dates are published a year ahead, so a tilt keyed on them
is knowable at entry — no look-ahead.

**The finding.** Trades entered on a scheduled decision day **before the 14:00 ET statement** are the worst
bucket found anywhere in this study, and it is not a NOISE artefact:

| leg | mechanism | pre-statement EV R | all other trades |
|---|---|---|---|
| NOISE #243 | fade | **−0.484** | +0.308 |
| NOISE #304 | fade | **−0.426** | +0.281 |
| ORB #314 | breakout | **−0.257** | +0.211 |
| ENGU-Q #309 | continuation | **−0.499** | +0.444 |

Negative in IS, walk-forward **and** lockbox on both NOISE runs (6 of 6 stretches); negative in 8 of 9
walk-forward years on both; the median trade loses; the worst single trade is only 13% of the hole, so it is
broad rather than one blow-up. Against **4,000 random day-calendars** of the same size the real FOMC calendar
lands in the **bottom 0.10%** on both runs (z −2.71 / −2.58). Three placebos all lose money, exactly as they
must if the tilt is keyed to the events and not to mornings: the morning **before** a decision day, a random
matched day-set, and an every-morning shrink of the same dollar size.

**v12 = v11 × half size before the statement.** Never a cut — the standing rule is size, don't filter.

| run · stretch | v11 net | v12 net | v11 DD | v12 DD | v11 MAR | v12 MAR |
|---|---|---|---|---|---|---|
| #243 walk-forward | $523,751 | **$532,376** | −19,810 | −19,810 | 3.01 | 3.06 |
| #243 lockbox | $86,074 | **$90,746** | −19,862 | −19,804 | 2.89 | 3.06 |
| #304 walk-forward | $490,614 | **$497,207** | −16,599 | −16,349 | 3.37 | 3.46 |
| #304 lockbox | $139,016 | **$144,266** | −26,920 | −26,920 | 3.45 | 3.58 |

Engine-verified, not lab-cache: re-run through `ml_keel.keel_walk` on freshly backtested trade lists
(4,429 and 4,833 trades; 87 and 91 of them tagged pre-statement, 2.0% and 1.9%, every one exactly halved).
This pass also corrected a lab artefact — the scratch harness read #304's walk-forward as $466,749 off its
cached state file, where the engine and this doc's own v11 entry both read $490,620. The engine is the
authority; the direction and every delta were unchanged. Reproduce the whole finding with
`python tools/keel_event_check.py` — it re-derives the buckets, the permutation test and the placebos
from freshly backtested trades and exits non-zero if the adoption bar ever stops holding.

Better net on 4 of 4 stretches with drawdown never worse on any of them — the owner's adoption bar, met cleanly.
Deeper cuts score monotonically better (0.25× > 0.5× > 0.75×); 0.5× is the honest middle, not the optimum,
because sizes are never tuned on the lockbox.

**Stated against itself.** The pre-registered story was the *opposite* — I expected the 14:00 statement shock to
be the bad half, and it is the **better** half (EV R 0.42 / 0.29, above baseline). The bucket split is therefore
post-hoc, which is what the permutation test and the three placebos are there to price. It also misses the lab's
year-by-year t ≥ 2.5 bar (t 1.57 / 2.00) — unavoidable for a tilt touching 2.3% of trades — but that bar exists
to reject leverage, and this one adds no drawdown anywhere. Paper legs from 2026-09-09, each beside its exact
ablation control: `NOISE_SBS_V90_K12` (control `K11`), `ORB_R6_C15FE` (control `ORB_R6_C15F`),
`ENGUQ_309_CDE` (control `ENGUQ_309_CD`). Lab: `keel_events.py`, `keel_events2.py`, `keel_events3.py`.

### The CPI / payrolls calendar (2026-09-09): the mechanism holds, the RTH translation does not

Second new-information pull, and the first one that mostly says no. `tools/data/bls_dates.txt` carries
203 Employment Situation and 203 CPI release dates, all 08:30 ET, scraped year by year from bls.gov for
2010-2026. The irregular dates are the proof it was read rather than guessed: the October 2013
shutdown delays, six payrolls reports moved ahead of July 4, and the autumn 2025 disruption in which
October CPI was never published as a standalone release at all.

**Both releases land at 08:30, before the 9:30 open.** That is the whole difference from FOMC, whose
statement lands at 14:00 *inside* the session. So an RTH leg has no pre-release window to tilt.

**Pre-registered (PREREG, written before any bucket was printed) and REFUTED.** H1 said the session
*before* an 08:30 release should be the bad bucket, the pinned-tape analogue of v12's FOMC morning.
It is the **best** bucket: walk-forward EV R +0.414 / +0.360 against a +0.267 / +0.245 baseline, and
+0.395 / +0.369 in-sample. Every H1 size-down loses money on both runs (t −1.5 to −2.4).

**The one candidate that looked adoptable, and the four controls that killed it.** 1.5x on payrolls
days gained on all four stretches with walk-forward drawdown *identical* on both runs and lockbox
money +20% / +13%. It fails everything that matters:

| control | result |
|---|---|
| exposure-matched uniform scale | uniform earns **$4,883 MORE** than the calendar in #243's walk-forward |
| permutation, any day | 4.9% / 0.5% of random day-sets match it — passes |
| permutation, **Friday-only** | **17.6%** of random Friday-sets match it on #243 — fails, and this is the right control because v12 already sizes every Friday 1.5x and 194 of 203 payrolls days are Fridays |
| concentration | the lockbox gain is 12 trades of which **one is 62%** (best 3 = 117%, i.e. the rest net negative); median trade **loses** |

The placebo agrees: the session *after* payrolls also gains in walk-forward. Nothing ships for RTH.

**A correction this forced.** The earlier "NFP Friday" near-miss used a first-Friday proxy. That proxy
caught only 173 of 203 real payrolls days (85%), and on #243 its *false* hits — first Fridays that were
not payrolls days — scored EV R **+0.915** against +0.606 for the real ones. That near-miss was an
artefact of the proxy, not a payrolls effect.

**What does hold: H3, on the only leg that trades the window.** On ENGU-Q's 24-hour tape the hours
before 08:30 on a release day run EV R **−0.278** (n=38) against a +0.440 baseline — the same sign and
size as that leg's FOMC pre-statement bucket (−0.499, n=30) — while the *same day after 08:30* is
+0.504, above baseline. So v12's mechanism is intact; "the session before" was simply the wrong
translation of it. Exposed as `event={"mult":0.5,"cut_hour":14,"bls":True}` and carried by one forward
leg, `ENGUQ_309_CDE2`, against `ENGUQ_309_CDE` as its exact control. **38 trades — a forward test, not
an adoption.** The calendar file ends 2026-12-10 and `tools/keel_event_check.py` now warns when it is
within 60 days of running out.

### ORB on release days — chased and rejected (2026-09-09)

The BLS round threw off a number worth chasing: on the ORB #314 crown, release-day trades run EV R
+0.419 against +0.181 for everything else over full history — the widest gap on a large-sample bucket
anywhere in this work, with a mechanism a breakout strategy should like (an 08:30 shock puts a real
directional move into the opening range that ORB then breaks). It fails, and the way it fails is
instructive: **the full-history gap was mostly a lockbox artefact.** Split by stretch the
walk-forward gap is only +0.261 vs +0.215, while the lockbox reads +0.763 on **12 trades of which one
is 68%**. Sizing release days 1.5× earns +$19,444 in the walk-forward but takes drawdown from −37,367
to −46,417, so MAR *falls* 1.13 → 0.95. Exposure-matched flat leverage beats it outright. 11.7% of
random day-sets and 5.2% of random Friday-sets match it. And the placebo settles it: the session
**after** a release pays +$29,868 in the walk-forward, more than the release day itself.

### tools/tilt_guard.py — the battery, made reusable (2026-09-09)

Four calendar candidates in a row were decided by the same handful of controls, three of them written
by hand each time. They are now one function, so a future tilt is tested properly by default:

| check | what it catches |
|---|---|
| MONEY | the house bar: better net every stretch, drawdown not materially worse |
| C1 exposure-matched uniform | a size-up that cannot beat flat leverage **is** flat leverage (killed ORB) |
| C2 permutation, any day | prices the fact that you went looking |
| C3 **subgroup** permutation | if the base already tilts Fridays and the candidate is 194/203 Fridays, random days are the wrong null (killed payrolls on #243) |
| C4 concentration | one trade at 62% of a lockbox bucket is not evidence (killed payrolls on #304) |
| C5 placebo | the adjacent window must not pay as well (killed ORB) |

Validated against four cases whose answers were already known by hand — v12's FOMC cut on both NOISE
runs must PASS, payrolls 1.5× on both must FAIL — and it reproduces all four. Worth noting that
**different controls catch the same candidate on different runs**: payrolls fails C1 and C3 on #243
but passes both on #304, where only the concentration check stops it. Run the whole battery.
`tests/test_tilt_guard.py` runs a synthetic self-test (a planted real edge, flat leverage, a one-trade
gain, a placebo that matches) on every commit. A bucket under `min_trades` is reported
**under-powered** rather than passed — v12's own lockbox bucket is 6 trades, which is why it ships as
a forward test and not as proof.

### CORRECTION (2026-09-09, same day): v12 is validated on NOISE only

The guard was built, and the first thing it did was fail three of this week's own legs. Recorded in
full, because the mistake was made twice in one day and it is an easy one to make again.

The v12 event tilt was extended from NOISE to ORB and ENGU-Q on the strength of **full-history**
bucket reads: ORB's FOMC pre-statement bucket at EV R −0.257 against +0.211, ENGU-Q's at −0.499
against +0.444, and ENGU-Q's pre-08:30 release bucket at −0.278 against +0.440. Split by stretch,
none of them holds:

| leg · bucket | in-sample | walk-forward | lockbox | guard |
|---|---|---|---|---|
| ORB #314 · FOMC pre-statement | **+0.082** (n=20) | −0.356 (n=21) | −0.488 (n=4) | FAIL |
| ENGU-Q #309 · FOMC pre-statement | — | (n=20) | **no trades at all** | FAIL |
| ENGU-Q #309 · pre-08:30 release | **+0.656** (n=8) | −0.247 (n=25) | −0.499 (n=5) | FAIL |

In every case the in-sample half is positive or the sample is a handful of trades, 8–17% of random
calendars do as well, and on ENGU-Q the FOMC version loses to flat leverage in the walk-forward.
**On the two NOISE runs, where v12 was actually validated, the guard PASSES it on both.** The
adoption stands exactly where it was tested, and nowhere else.

The three cross-family legs stay, because a forward test against an exact control is the right
vehicle for an unproven idea and they are paper only, costing nothing but a row. Their `caveat`
fields now open with "NOT SUPPORTED ON ITS OWN STRETCHES" instead of describing a mechanism check.

**The rule, now stated twice in one day:** never quote a bucket's expectancy over full history. A
lockbox tail and a positive in-sample stretch both hide inside it. Split first, then decide.

**And the adoption itself, re-tested under the corrected null (2026-09-09).** The K12 leg was put
through the guard with `window=` (permutations restricted to the pre-14:00 window it actually
touches) and with the tight subgroup null it was owed — **130 of the 143 decision days are
Wednesdays**, so the real question is whether FOMC Wednesday mornings are worse than *other Wednesday
mornings*, exactly the control that killed the payrolls candidate. It passes on both runs, and more
strongly than before: **0.1% and 0.0% of random Wednesday-morning sets do as well**, the bucket is
negative in all three stretches on both runs, the worst trade is 12% and 20% of the walk-forward
bucket, flat leverage is beaten in every stretch, and the placebo loses money everywhere. The only
note against it is the one that was always there: 6 lockbox trades, so it is reported as
under-powered there. `tools/keel_event_check.py` now runs this battery instead of its own
hand-rolled permutation, so the adoption is held to the same standard as every rejection.

The guard gained `window=` from this round, for a tilt that fires on a time window inside a day
rather than on whole days. Without it the permutations re-size every trade on each sampled day,
a far larger intervention than the candidate, and the null is meaningless.

### The compression tilt through the guard (2026-09-09): a NOISE effect, and it does not travel

The oldest and most-trusted a-priori tilt in this work, the TTM round-6 by-product, put through the
same battery as everything else. Compression is a **condition**, not a calendar, so the null is the
new `permute="shift"`: keep the squeeze's own run lengths and firing rate, break only its alignment
with the trades. A day-resampling null would compare a clustered intraday condition against a
scattered day sample and could manufacture significance from the shape mismatch alone.

| leg | shift null | verdict | what decides it |
|---|---|---|---|
| **NOISE #243 standalone** | **0.5%** | **PASS** | walk-forward bucket 297 trades, worst trade 7% of the gain |
| **NOISE inside v12 (#304)** | **0.0%** | **PASS** | +$81,773 walk-forward at *better* drawdown |
| NOISE inside v12 (#243) | 0.0% | fails C4 only | +$86,738 walk-forward at +0.9% drawdown, +$10,871 lockbox at −7.7%; worst walk-forward trade 8% — but one lockbox trade is 56% of that bucket |
| ORB #314 | 4.8% | **FAIL** | walk-forward drawdown **+13.6%**, and flat leverage beats it on MAR (1.17 vs 1.15) |
| ENGU-Q #309 flat | **8.4%** | **FAIL** | the condition's shape does the work, not its aim |
| ENGU-Q #309 depth increment | 5.0% | **FAIL** | lockbox bucket 7 trades, one at 92% |

**On NOISE the tilt is real and strong.** Shift null 0.0–0.5%, the walk-forward bucket is large and
broad (297 trades, worst trade 7–9% of the gain), it beats flat leverage in every stretch, and inside
v12 it is worth roughly +$85,000 of walk-forward money at flat or better drawdown on both runs.

**The "tilt travels" claim from 2026-09-07 is withdrawn.** It was sold on lockbox reads — ORB
$87k→$102k "at identical drawdown", ENGU-Q $86k→$110k "at better drawdown" — computed on **21 and 20
trades**, with one trade at 52% and 37% of those buckets. The walk-forward, where ORB has 167 tagged
trades, says the opposite: +$36,745 of money for **13.6% more drawdown**, which flat leverage beats.

**One honest note on the guard's own calibration.** The #243-inside-v12 case fails on C4 alone
(one lockbox trade at 56%) while every other check is outstanding, including a 0.0% shift null and a
297-trade walk-forward bucket whose worst trade is 8%. C4 currently fires on lockbox concentration
regardless of how strong the walk-forward evidence is, and for a tilt tagging 13% of trades on a
fat-tailed instrument a small lockbox bucket will often have one dominant trade. That may be too
strict. **The rule has deliberately NOT been changed here**, because relaxing a control immediately
after it fails something you like is exactly how these mistakes happen. It is flagged as a separate
decision, on its own evidence, rather than settled in passing.

### The Friday tilt through the guard (2026-09-09): it does not clear the bar as shipped

Friday is different from every other candidate tested this week in one way that matters: **it was
chosen from five.** The Fed rule was a hypothesis about one named event; Friday won a scan across
weekdays. No permutation over random dates can price that, because every random date-set is drawn
from the pool the winner already won. So the battery was run on **all five weekdays**, on raw sizing,
on both runs.

**Every weekday makes money at 1.5×.** That is the leverage signature, and it is the first thing to
notice:

| weekday | #243 walk-forward | its drawdown | #304 walk-forward | its drawdown |
|---|---|---|---|---|
| Monday | +$23,648 | +16.3% | +$28,238 | +20.2% |
| Tuesday | +$23,705 | +33.4% | +$29,987 | +20.0% |
| Wednesday | +$22,543 | +17.2% | +$21,919 | +8.0% |
| Thursday | +$37,422 | +29.0% | +$32,327 | +16.3% |
| **Friday** | **+$44,524** | **−4.0%** | **+$45,777** | **+4.0%** |

**Friday is genuinely the best weekday**, rank 1 of 5 on both runs by $18k and $20k, and on raw sizing
it is the only one that adds money without adding drawdown. That much is real and consistent.

**But as shipped — stacked inside the overlay — it fails.** On the crown run it costs **13.6% more
walk-forward drawdown and 13.9% more lockbox drawdown** for 10% more money, with MAR flat (3.57 →
3.47). On the paper run **11.3% of random day-sets of the same size do as well**. The diagnosis is
specific: the problem is not Friday, it is 1.5× applied **on top of sizes that already reach the 3.0
cap on 171 and 145 trades**. A smaller multiplier inside the overlay is the obvious follow-up, and it
must be fenced rather than tuned.

**The v12 event block is unaffected.** It sits above the Friday block and was tested against a base
that already contains it, so its own pass is independent of this.

### A real bug found in the guard's C1, and why fixing it now is defensible

C1 demanded the tilt beat the exposure-matched uniform control on **both** net and MAR. That is
wrong. The control spends the *same* exposure; a tilt that moves that exposure somewhere safer will
earn slightly less than spreading it everywhere while producing a much better MAR, and that is a win.
C1 now judges on MAR. **Verified verdict-neutral before changing it:** re-checked against every case
decided this week and nothing flips — ORB compression still loses (MAR 1.15 vs 1.17), #304 Friday
still loses (3.47 vs 3.57), and every pass still beats the control on both measures. Changing a
control that has just failed something is only acceptable when it is a demonstrable logic error and
the fix moves no verdict; both conditions are met and stated here so the claim can be checked.

### v12 corroborated independently, by a scan that found nothing else (2026-09-09)

A separate session ran a 1,080-cell scheduled-event SIZE scan over ten calendars (Fed decisions and
minutes, inflation, payrolls, quad-witching, month and quarter turns, the Fed blackout) crossed with
day offsets, clock windows, four multipliers and three crowned legs. Two of its conclusions matter here.

**The survivor list as a whole is noise.** 40 cells cleared its bar, but replacing all ten calendars
with random ones of identical per-year day counts and re-running the whole pipeline 25 times gives a
median of 32 survivors, P(random >= real) = 0.12. Forty out of 1,080 is exactly what nothing looks
like once the family-wide null is priced.

**The single real cell is the one already adopted**: NOISE, Fed decision day, before 14:00 ET, shrink
- rank **1 of 2001** (p = 0.0005). Independent corroboration of v12 from a different pipeline and a
different author, not a new find. The same scan found **no effect shared by two legs**, which is the
conclusion the guard reached when it withdrew the cross-family claim, arrived at independently; its
inflation cells appear on two legs at different offsets in *opposite* directions, the signature of noise.

**Transferable lesson, and it is the wider one:** any scan broad enough to be interesting needs a
family-wide null, not just a per-cell permutation. Count how many cells survive when the signal is
replaced by noise, then compare. Re-running the guard over the ENGU-Q pre-release leg and the ORB
Fed-morning claim reproduced every recorded number exactly, so that record is verified, not asserted.

### Signal-bar audit of this whole session (2026-09-09)

A hard rule landed the same day: a per-trade condition read at the fill bar sees a bar the rule never
had, and it is the worst possible bar, because it is the one the trade begins in. A NOISE candidate
flipped from −$43,999 to +$6,738 when re-measured one bar earlier — after passing the full guard.
**Every mask used in this session's work was built at the fill bar**, so all of it was re-tagged at
the signal bar and re-run rather than reasoned about.

| what moves | #243 | #304 |
|---|---|---|
| squeeze tags that change | 11 of 4,429 (0.25%) | 11 of 4,833 (0.23%) |
| statement tags that change | 1 (0.02%) | 2 (0.04%) |

**No verdict changes.** The adoption still passes with 0.1% / 0.0% of random Wednesday mornings
matching; compression on raw still passes at 0.5% / 0.2%; the one inside-overlay case still fails on
lockbox concentration, for the same reason and by the same margin.

**Why this work was immune, stated so the distinction transfers.** The hazard is specific to a
condition that reads a **price at the tagging bar**, because a trade about to go badly is
disproportionately one whose fill bar closes against it, so the tag becomes partly an outcome. The
masks here are a calendar date, a clock time, and a squeeze defined as the **last complete prior
60-minute group** — none of them can see the fill bar's close, which is why only a fraction of a
percent of tags move at all, and those only where the fill straddles an hour boundary or lands exactly
on 14:00. The guard's docstring now says this up front, because the guard itself cannot detect it: a
fill-bar mask sails through every control in it.

### The Auto-Validate KEEL row was showing v4 (2026-09-10)

Owner: *"i dont see keel on auto validates"*. The row was never missing — the engine writes it on
every validate and had done so without a single failure: **24 of 24** non-book runs between #330 and
#375 carry a working row, none errored. Two things made it invisible.

**It was running v4.** The row took the module default, which is still the first cut from 2026-09-06,
from before the compression, event and day tilts existed. v4 stands down almost always: average size
across those runs is **0.995 to 1.038**. A tilt that sizes everything at 1.00 draws an equity line
that sits exactly on top of the raw curve, so there is nothing to see even when it is drawn.

**And it has no legend entry of its own.** A deliberate choice (v73.535) folded it into the SIZE
TILTS group, on the reasoning that it is the same animal as a tilt. That is defensible, but combined
with a line that overlaps raw it means the row is effectively undiscoverable.

Fixed the first: the row now runs the shipped version, through a named constant so there is one place
to bump when that moves. Paper legs pin their own versions and are deliberately untouched. It costs
nothing — same two members, same 600-trade ledger, same refit schedule; the extra tilts are arithmetic
on the same walk. The line will now separate from raw, and the label reads the version it ran.

The second is left alone rather than quietly reversing another decision: if the folded legend is the
real complaint, breaking KEEL out into its own toggle is a small follow-up.

### Is KEEL the best option for its family? (2026-09-11)

Owner: *"does it outperform its sister MLs ... is it the best option (raw or ML or otherwise) for
said family and worth being a primary candidate for paper trading"*. `tools/keel_family_shootout.py`
answers it the only fair way: every family's representative is the row with the best **walk-forward**
money, picked without looking at the lockbox, because that is how a live choice would have to be
made. The lockbox column is then the held-back read on an already-made choice. All figures are the
run's own stretches, in dollars.

| run | RAW wf MAR | GATE | TILT | HYBRID | **KEEL** | RAW lb MAR | GATE | TILT | HYBRID | **KEEL** |
|---|---|---|---|---|---|---|---|---|---|---|
| #243 NQ 5m (paper leg) | 1.88 | 1.92 | 1.87 | 1.96 | **3.06** | 1.83 | 1.80 | 1.63 | 1.66 | **3.06** |
| #304 NQ 5m (crown) | 2.13 | 2.17 | 2.67 | 2.18 | **3.46** | 2.24 | 2.24 | 0.55 | 2.06 | **3.58** |
| #374 NQ 5m (exit variant) | 2.22 | **2.55** | 2.25 | 2.31 | 2.27 | 1.61 | 1.78 | 0.38 | 1.46 | **2.08** |
| #345 NQ 1m | 3.86 | **3.91** | 3.86 | 3.64 | 3.33 | 0.36 | 0.39 | 0.03 | 0.31 | **1.51** |
| #362 NQ 15m | **1.13** | 1.14 | 1.25 | 1.14 | 1.10 | 0.20 | 0.19 | 0.11 | 0.21 | **0.58** |
| #344 on ES 5m | 0.68 | 0.57 | 0.54 | 0.54 | **0.92** | 0.21 | **0.93** | 0.61 | 0.91 | 0.15 |

**On the two runs it was built on it is the best option outright**, beating raw and all three sisters
on money AND on risk-adjusted return in BOTH stretches. Walk-forward money is +75% and +57% over raw
with drawdown flat or better, and the lockbox nearly doubles the return-to-drawdown of anything else.

**It beats its closest sister everywhere.** The size TILT is the family KEEL was built from, and its
lockbox collapses on four of the six runs (0.55, 0.38, 0.03, 0.11). KEEL's lockbox beats TILT on all
six. Whatever else is true, the plain tilt is not the thing to trade.

**But the scope is narrower than "the NOISE family", and the honest reason is selection.** #243 and
#304 are exactly the two runs the overlay was developed and guarded on, so its dominance there is
partly earned and partly fitted. The other four are effectively out-of-sample for its design, and
there the pattern changes: **lockbox return-to-drawdown still beats raw on three of four**, often by a
lot (1.51 vs 0.36, 0.58 vs 0.20, 2.08 vs 1.61) — but **walk-forward drawdown runs 50% or more above
raw**, so on walk-forward efficiency it is a wash or slightly worse. It makes more money and takes
more heat getting there.

**On ES it fails.** #344 is the one run where the lockbox is worse than raw (0.15 vs 0.21) and a plain
gate beats everything (0.93). NOISE-on-ES was already closed for other reasons; this is one more.

**Verdict on the paper question.** Primary candidate on the NQ 5-minute crown and paper-leg configs:
yes, on this evidence it is the best overlay available for them and there is no sister that comes
close. Everywhere else in the family: forward test only, because the out-of-sample runs buy their
extra money with materially more drawdown. That split is the finding, not a hedge.

**CORRECTION 2026-09-24 - the #304 walk-forward read above was flattered by where the stretch ends.**
NOISE round 60 (`tools/r60_noise_keel_base_shootout.py`) read #304 + KEEL at walk-forward return per
drawdown 2.20 against 2.16 raw, where the table above says 3.46 against 2.13. Both are arithmetically
right - the raw legs agree to the dollar. The whole gap is ONE KEEL drawdown that peaks before
2025-02-11 and bottoms on 2025-06-23: this table's walk-forward ends at 2025-02-11 and cuts it in half,
round 60's ends at 2025-07-16 and holds all of it. `tools/keel_boundary_check.py` reads each leg over one
continuous stretch, 2016-05 to the end of the tape, so no boundary can decide it:

| leg | raw | KEEL | KEEL vs raw | money | drawdown |
|---|---|---|---|---|---|
| #304 crown | 1.59 | 2.32 | x1.47 | +61% | +10% |
| #243 paper leg | 1.61 | 3.07 | x1.91 | +71% | -10% |

On both, KEEL's drawdown is below what flat leverage at its own mean size would give (x0.89 and x0.70),
so the extra size is placed, not just added. **The verdict stands, at a smaller size on #304:** x1.47,
not the x1.63 above, and bought with 10% more drawdown rather than flat. Round 60's second point also
stands and is not answered here: its lockbox (from 2025-07-16) sits inside the months KEEL's tilts were
designed on, so every lockbox read of v9-v12 is partly in-sample, this table's included. The walk-forward
is the honest number for KEEL, and on #304 it depends on the boundary; the continuous read above is the
fairest single figure available until forward data accrues.

### KEEL look-ahead fix, roll contamination, and the seed floor (2026-09-26, MANAGER dispatch)

**The look-ahead.** KEEL's gap_atr feature divided the opening gap by an ATR that included the bar's
own high, low and close (found in book round 58). `tools/keel_fix_roll_check.py` rebuilds the feature
with the ATR lagged one bar, without editing the engine (the engine fix belongs to the Webull paper
lane), on the round-60 tape and stretches. Only gap_atr moves; the other 19 features are identical.
Both shipped legs reproduce round 60 to the dollar before the change.

| leg | whole tape | WF ROC %/yr | WF Sortino | LB ROC %/yr | LB Sortino |
|---|---|---|---|---|---|
| NOISE #304 + KEEL, shipped -> fixed | -0.39% | 57.5 -> 58.1 | 4.54 -> 4.57 | 100.9 -> 96.4 | 4.67 -> 4.43 |
| NOISE #382 + KEEL, shipped -> fixed | +0.03% | 84.3 -> 84.1 | 4.23 -> 4.22 | 108.8 -> 111.8 | 3.11 -> 3.22 |

Under 1% on the whole tape, as expected. Per trade it is not small - 20% of trades change size by
more than 1%, and a 10-share base changes on 10-12% of trades - but that churn is the ensemble
refitting differently, and it washes out.

**The rolls.** NOISE is flat by the close, so no trade crosses a between-session switch and no
trade P&L is touched; the contamination is in the features (every roll gap reads as a giant opening
gap). Roll-corrected = features on a back-adjusted copy (64 raw switches plus the two 2026 splices
at the ROLL_AUDIT central estimates). Against the fixed model: #304 WF -3.7%, LB +16.7%; #382 WF
+2.1%, LB -6.9% with LB drawdown $39.2k -> $46.6k.

**The seed floor decides both.** Refitting the fixed model with six other seeds:

| leg | WF net spread | LB net range | LB drawdown range |
|---|---|---|---|
| NOISE #304 + KEEL | 6.7% | $76,057 - $108,583 | $26,451 - $29,134 |
| NOISE #382 + KEEL | 4.4% | $71,323 - $122,051 | $39,655 - $64,300 |

Every change above sits inside this spread, so **neither the look-ahead fix nor the roll correction
needs a refit on its own evidence** (the fix should still ship - it is a correctness fix).

**The finding that matters more: KEEL's lockbox is mostly seed.** One stretch of 14 months moves up
to 71% on the random seed alone, and its drawdown on #382 ranges $39.7k-$64.3k. The shipped seed
gives the best lockbox of the seven tried on BOTH legs (fixed model: #382 LB ROC 111.8 vs 61.0-104.4 for the other six; #304
96.4 vs 65.1-92.9), and v9-v12 were all judged on that one seed. Walk-forward is steady (4-7%), so the
walk-forward case for KEEL stands; every lockbox figure quoted for KEEL, including this document's
2026-09-11 shoot-out, should be read as one draw from a wide distribution. The obvious remedy -
averaging the size over several seeds - is untested and an owner call.

**The two gate models** (subagent, `tools/rollaudit/gates/`, report `REPORT_2026-09-26.txt`). Both
served artifacts were first rebuilt offline to a maximum probability difference of 0.0.
- NOISE_H_RF (the one NinjaTrader asks): the roll correction moves full net $19,461, WF $7,454, LB
  $12,006 - all smaller than its own 10-seed spread (full $78,641, LB crosses zero). No refit.
- ENGUQ_ER_H (paper rows only): logistic, so seeds do nothing and there is no noise band. Full
  net -4.1%, WF -0.3%, LB -14.9% on 49 -> 45 trades. Real but small and sitting in the lockbox tail;
  a refit on corrected data is cheap insurance, not a fix for a wrong live model. The method holds
  the base trade list fixed, so it slightly understates the ENGU-Q effect (ROLL_AUDIT 4.5.6).

### The guard's concentration check was measuring sample size (2026-09-24)

On 2026-09-09 the #243 compression-inside-v12 case failed on the concentration check (C4) alone,
and that check was flagged as a decision to settle on its own evidence, not while rescuing a result.
This is that evidence. `tools/c4_calibration.py` asks what C4 says about RANDOM, untagged buckets of
the same size drawn from the same leg's own trades - the null it never had.

| bucket size | random buckets the old rule fails | median share of NET from the top trade | 95th pct share of GROSS |
|---|---|---|---|
| 10 | 79% | 88% | 56% |
| 20 | 73% | 79% | 38% |
| 50 | 62% | 64% | 22% |
| 100 | 52% | 53% | 13% |
| 400 | 21% | 28% | 4% |

Averaged over NOISE #243, #304 and ORB #314, every stretch. **The old rule - one trade over 50% of
the lockbox bucket - fails about three random 20-trade buckets in four.** It was a sample-size
detector. The cause is the denominator: a bucket's NET is its gross winnings minus its gross losses,
so on a leg at profit factor 1.2 it is about a sixth of the money that moved and the ratio explodes
on small buckets. Its 95th percentile runs to 650-780%, so no percentile of it is usable either.

**The replacement asks the same question of the bucket's GROSS** - what share of all the money that
moved did the biggest single trade move - which is bounded and tight, and judges it against the
leg's own same-size null at the 5% line C2 and C3 already use. Scope is unchanged (the lockbox
decides; the walk-forward is reported). The synthetic one-monster case still fails, now far more
clearly: 99% of gross against a chance ceiling of 31%, where the old statistic read 100% of net and
37% of random buckets read higher. Two new tests pin both halves: the monster is caught, and random
20-trade tags on a fat-tailed leg trip C4 at roughly its 5% rate (the old rule is also measured in
the same test, still firing on most of them).

**Every decided case re-run** (`tools/c4_rejudge.py`, the regression harness these decisions never
had). Eight of ten reproduce. Two move, and neither changes anything live:

| case | old | new | why it does not change a decision |
|---|---|---|---|
| NOISE #243 compression inside v12 | FAIL (C4 only) | PASS | top trade 54% of net, but 62% of random same-size buckets are MORE concentrated; 13% of gross vs a 26% ceiling. v12 already carries this tilt |
| NOISE #304 Friday 1.5x | FAIL | PASS (single call) | Friday was rejected on the five-weekday comparison - every weekday makes money at 1.5x, and Friday was picked from five. It still fails on #243 (lockbox drawdown +11%), and on #304 its lockbox drawdown sits exactly on the 10% line |

The v12 adoption is unaffected on both runs. The C4 numbers also show what the old statistic
printed on small buckets: ORB's four-trade FOMC lockbox bucket read "2,401% of net".

**One open conflict, logged rather than settled.** NOISE round 60 (`docs/PREREG_earnings_2026-09-24.md`)
was pre-registered this morning against the OLD C4. `guard(..., c4="net50")` restores that rule
exactly so the round can be judged on the bar it wrote down; a message to that session expired
unread, so this line is the notice.

### Key finding: gates barely help ORB
- **ORB 3.0 (strong):** never needed a gate — passes clean ungated.
- **ORB 1.0 (weak) on 6yr / 4.5yr:** no gate earned its keep.
- **ORB 1.0 (weak) on full 16yr:** the **Random Forest gate @ 50% DID earn its keep** —
  beat ungated pre-lockbox, held 4/4 windows, held the lockbox (recovery 16.66 vs 6.77).
  The flip came from **data volume** (owner's "use the whole CSV" instinct).

**Why gates struggle on ORB:** ORB is already a picky, rule-filtered strategy (little
junk left to prune), and its profit lives in unpredictable post-entry trend follow-through
that entry-bar features can't see. A strategy a gate *can't* improve is a good sign — it
means its trades are all roughly equally worth taking. Meta-labeling pays off on messy,
over-firing strategies, not clean ones like ORB 3.0.

The single-run gate PFs (log 1.20 / RF 1.21 / XGB 1.43) were **hindsight** — whole-window
scores with no held-out test; not tradeable numbers.

---

## 5. Notable runs (from `optimizer_history.db`)

ORB family walk-forward, 16yr (2010-06 → 2026-06), NQ/ES 5m RTH. `#` = real run id.

| # | Inst | Config | PF | Win | Trades | Net | Max DD | Read |
|---|---|---|---|---|---|---|---|---|
| **119** ⭐ | NQ | stop 0.75, target 4.5R | 1.69 | 39% | 2,242 | +$133.6k | **−$5.8k** | **robust — forward-test pick** |
| 120 | ES | stop 0.25, target 6R | 2.51 | 39% | 3,798 | +$314.3k | −$4.0k | strong ES |
| 121 | NQ | stop 0.25, no target | 2.50 | **20%** | 3,801 | +$614.9k | −$10.0k | big-winner — biggest $, riskier |
| 122 | NQ | stop 2.0 | 1.34 | 51% | 3,765 | +$517.9k | **−$62.7k** | drawdown too deep |
| 123 | ES | or 4, stop 0.75 | 1.41 | 43% | 3,733 | +$273.7k | −$18.4k | — |
| 124 | ES | Short sweep | 1.35 | 45% | 3,857 | +$251.3k | −$16.1k | — |
| **125** ⭐ | NQ | **3.1 single-lot ride + 5-bar trail** | 1.61 | 41% | 4,064 | +$360.6k | **−$9.4k** | **deployable — WF + lockbox + ES transfer all PASS** |

*2026-07-03 prune: removed 4 exact-duplicate re-runs + 3 superseded ETH runs (backup
`optimizer_history.db.bak_20260703_163836_preprune`); ORB family 20 → 13 runs. Runs 119/121/112
relabeled with notes; double-star on 112/114 fixed.*

*Yesterday's gate/validate experiments ran as engine jobs (task outputs + Firestore),
not saved to the runs DB — so they carry no run id.*

---

## 6. Engine / file map

- `augur_engine/ml_gate.py` — the ML gate + `gate_validate` (meta-labeling).
- `augur_engine/analytics.py` — `pdp_plateau` (GAM-style broad-high-ground selector).
- `augur_engine/engine.py` — `run_backtest` (ml_filter/ml_threshold kwargs), `run_gate_validate`.
- `augur_engine/optimize.py` + `auto.py` — wire `plateau_pick` alongside argmax `best`.
- `augur_engine/data_quality.py` — gap/coverage/data-health checks (§1).
- `tools/trade_anatomy.py` -> `docs/anatomy/<leg>_trades.csv|.md|_features.json|/*.png` (2026-09-07) — **TRADE ANATOMY, the exploratory half** (owner: 'assess the structure and dynamics of each trade before entry'). ~75 causal readings at the decision bar (last-12-bar shape, distance to prior-day H/L/C, opening range, VWAP, 5m/60m/daily MAs, prior-week range, RSI/ADX/ATR on 3 timeframes, gap, streaks, time of day, volume, prior N-bar move WITH the trade's direction), winner-vs-loser anatomy, depth-3 tree rules, skip-rule search, chart PNGs of the 16 best/worst trades, median price-path overlay. HARD RULE: discovery = first 60% of pre-lockbox by date; holdout = the rest, ONE pre-registered peek; lockbox never loaded. First run (NOISE #243 paper leg, ORB #314): every skip rule that helped in discovery 2010-19 LOST total money in holdout 2019-25 (per-trade averages rose, totals fell) = regime artifacts; ORB's path into a trade is identical for winners and losers (context-free confirmed). The ONE structural read that carries both windows: NOISE trades entered after a strong 2-hour move WITH the trade's direction (top third, >= ~4.3 ATR) earn $51 vs -$10 per trade in discovery and $245 vs $90 in holdout (9/10 + 5/7 years); as a 2x SIZE TILT MAR 0.97->1.37 and 2.50->2.86, PF up in both. Filters lose total money everywhere. Candidate = pre-registered NOISE momentum size tilt (owner call).
- `tools/feature_board.py` + `tools/exit_autopsy.py` → `docs/feature_board.json` / `docs/exit_autopsy.json`, read by **COMPARE ▸ FEATURE BOARD** (v73.538 board, v73.541 adds LIFT, 2026-09-07) — **CROSS-FAMILY FEATURE BOARD**: the same 33 causal features (bar-level, prior-day, macro, structure, 60m compression) scored against per-trade PnL on six crowned legs (ORB #314/#234, NOISE #243/#316, ENGU-Q #309, NQDIP #307; every leg reproduces its run doc to the dollar); a feature is PROMOTED only when it survives (q<0.10, block-bootstrap CI excludes 0, beats shadow probes) with the same sign in ≥3 families AND the lockbox sign repeats in each. First run: **0 PROMOTED, 6 WATCH** (all ENGU-Q + NQDIP/NOISE pairs; NQDIP survivors are its own dip mechanism; `curve` is a slow-macro trend artifact, lockbox disagrees). 60m compression survives only on NOISE (both legs) under a rank test — the round-6 ORB effect is tail-driven and a Spearman cannot see it. **LIFT** (v73.589) = mean R in the top third of a feature minus the bottom third, day-block bootstrap CI + day-level permutation p + BH + probes, the tail-aware second read the rank test lacks: compression lift is POSITIVE on 5/6 legs and in every lockbox (ORB +1.5R, ENGU-Q +2.6R on ~20 trades) but clears the bar only on NOISE #243 (+0.46R); `atr_norm` and `curve` are rank-vs-lift CONFLICTS (rank hurts, dollars help = the big winners live in high vol), capped at WATCH. Still 0 PROMOTED. EXIT AUTOPSY (MFE/MAE per trade): exits are NOT the lever on any leg (winners keep 45-85% of best move, only 8-24% of losers were ever up 1R). Caches gitignored; `tools/featboard_render_probe.py [--real]` is the render gate.
- `augur_engine/context.py` — **TRADE CONTEXT (owner idea 2026-07-23, stages 1+2 SHIPPED
  `ab162a3`)**: per-trade market-context enrichment (prior-day causal: VIX level/pctile/
  5d-change/term-slope, 10y yield + curve via cached yfinance offline-safe; internals from
  the run's own bars — daily RSI14, MACD hist, ATR20 pctile, ER trend strength, gap %,
  prev-day return, range pctile, streak) + `context_scores` (Spearman/Pearson per feature
  vs trade PnL, 95% CI from a day-clustered bootstrap, BH-FDR across features). Attached
  as `result["context"]` on grid/auto/validate jobs (runner on by default; engine default
  OFF to keep tests offline). **First scan — ORB_3_0 NQ 5m RTH 2024→2026-06 (590 trades):
  NOTHING survives FDR q<0.10**; range_pctile raw p=.036 = the false lead the correction
  caught (consistent with the round-2 VIX-tilt failures — ORB's edge isn't daily-context
  conditional). Era-aware guard added (block bootstrap + within-year t≥2 test → slow
  drifters like curve/tnx flagged `trend_confounded`; 1J shows them yellow, v64.85).
  **Stage-3 filter verdict (2026-07-31, 4-config sweep A=#180 ENS / B=#125 deploy /
  C=auto-champ / D=#181, pinned 2010→2026-06): NO context filter is wire-worthy.** No
  feature holds its sign across all 4 configs (vol cluster flips with or_bars/stop —
  config-specific, not a law); **ENS-180 shows ZERO context dependence** (edge robust to
  regime reads, nothing to filter); B's lone formal survivor (range_pctile) bought only
  +4.1% IS MAR as a skip-rule vs the pre-registered +10% bar → holdout never opened, no
  shopping. Scripts/results: session scratchpad `phase1/phase2_*.{py,json}`.
  **ENGU-Q + trade-log scans (2026-07-31): the first PASSING filter leads.** 5m/15m legs
  context-silent (0/15). **1m champion (#149 raw): `vix` and `tnx_chg_20d` both survived
  the era guard AND the frozen-holdout filter test** — skip worst-20% VIX days → holdout
  (2024→2026-06, ~300 trades) net $177.2k vs $156.8k baseline, MAR 3.49 vs 2.21; skip
  top-10% fastest-rising-rate days → $177.0k, MAR 3.11. LEADS, not proof: one holdout
  window, thin trims (keep 80-90%), the two overlap as stress proxies. `tnx` LEVEL =
  textbook false lead (IS threshold excludes every post-2024 day — regime moved; the
  Phase-1 era flag empirically vindicated). REAL trade log (66 trades): 0/15 survive =
  correct at that n (power bar ≈600 trades); descriptive hunches only (low-VIX best,
  Monday strongest, hours 10/14 weakest).
  **GAUNTLET RESULT (2026-08-01, runs #182 vs #183) — filters NOT deploy-validated; parked.**
  `ENGUQ_1M_CTX_1_0.py` (research copy, champion pinned + `max_vix`/`max_tnx_chg20` knobs;
  knobs-off proven BIT-IDENTICAL to `ENGUQ_1M_1_0.py`). A=raw baseline: **PASS 5/5** (IS
  $271.5k PF 1.69 · WF 7/8 WFE 1.80 OOS $302.4k · LB $73.5k PF 1.32). B=filters searchable
  (117 evaluated): **FAIL 4/6** despite beating A on EVERY raw metric (IS DD -$22.1k vs
  -$35.3k · WF 8/8, OOS $343.4k · LB $78.8k PF 1.35 · Sharpe 0.77 vs 0.69, DSR 0.92) —
  failed gates = **pbo 0.635** (IS-best below OOS median in 63.5% of CSCV splits = real
  selection risk; NB A structurally can't trip this gate with 1 config) and **plateau**
  (razor miss 2/3, mostly a max_vix=1.0 boundary-probe artifact). **Decisive nuance: the
  search ABANDONED the VIX leg both times it chose** (Stage-A pick 0.0=off; final champion
  40.0=ceiling=never binds) — the frozen-holdout VIX pass was likely one-window luck; only
  a LOOSENED rate-spike leg (0.4 vs pre-registered 0.298) stayed active. Verdict: do NOT
  wire; TNX-rise lead stays on the shelf. ONE more pre-registered focused test (only
  `max_tnx_chg20` searchable, tight range, bigger trial budget vs the pbo gate) would be
  defensible; repeated gauntlet retries = shopping, don't.
  **CARL §5 ADOPTIONS SHIPPED (v67.3 `fc2dfdb`, 2026-08-04): shadow-probe noise floor +
  joint importance in `context_scores`.** 3 shuffled fake features per scan — `survives`
  now also requires beating the strongest fake's |rho| (3rd independent guard after
  FDR+era); joint layer = LassoCV + RF permutation importance over ALL features + probes
  together (info only, never gates `survives`). 1J renders the floor, blue ◆ on jointly-
  backed features, grey "≤ noise" verdict. **Joint verdict on the ENGU-Q 1m champion:
  the stress cluster (vix, vix_pctile, atr20_pctile, range_pctile, tnx_chg_20d) has ZERO
  independent signal** — shared variance; none kept by LASSO, none beat the RF probe
  floor → the shelved rate-spike lead is DOWNGRADED (recommend NOT spending its one
  follow-up test). Curiosity, unverified: `gap_pct` = the only jointly-kept feature
  (suppressor signature — near-zero alone, biggest LASSO coef jointly); parked. tnx/curve
  top RF importance but stay era-flagged (the joint layer has no era awareness — same
  drift suspicion applies).
- `augur_engine/trial_cache.py` + `window_delta.py` — **#26 incremental reuse (SHIPPED
  2026-07-22)**: exact-hit per-config result cache (env `AUGUR_TRIAL_CACHE`, ON in the
  runner; `♻` chip on Builder launch rows) + data-prep memo + EOD-flat window-extension
  delta (dormant until a strategy sets `STATELESS_AT_EOD=True`). Spec + status:
  `docs/INCREMENTAL_BACKTEST_REUSE.md`.
- `augur_strategies/ORB_3_0.py` — the deployable ORB (formerly ORB_SIMPLE_1_0.py).
- `augur_engine/reconcile.py` — **backtest↔platform reconciler core** (importable). Turns an
  engine run into a normalized blotter and diffs it against a TradingView "List of Trades" *or*
  a NinjaTrader Strategy Analyzer export: tolerant CSV parsing (file *or* text), auto tz/DST
  offset detection, entry-time matching, and a diagnosis engine (fees, ETH-vs-RTH extras,
  contract-roll price offset, 1-bar entry-fill shift, side flips). `run_reconcile(...)` is the
  high-level entry. `tools/reconcile.py` is the thin CLI over it (`--tv/--nt auto` = newest
  Downloads CSV, `--from/--to` windows both sides, `--self-test`). **Live in the web app (v48.9):**
  Settings ▸ GENERAL ▸ OPEN RECONCILER — paste a TV/NT export → the runner `reconcile` command
  reruns the strategy and renders matched %, total-PnL Δ, diagnosis + the matched-trade table.
  Tests: `tests/test_reconcile.py`. **NOTE — backtest-vs-platform PARITY**, distinct from the §7
  "fills reconciliation" open item (live broker fills missing the DB).
  **Key finding (2026-07):** the ORB Pine port fills entries at the breakout bar's *close* (~35-70pt
  worse than the range level on fast moves) — a Pine `process_orders_on_close` limitation, not
  fixable cleanly; the ENGINE is authoritative on fills (use TV Bar Magnifier to close it). Full-year
  NQ 5m reconcile: 218/248 matched (88%), median Δ $1.87/trade.
- `method_stack.html` — the stack board (the visual of this doc).
- `index.html` — the deployed web app; `const VERSION` = deploy version.
- Deploy = push to `main` (GitHub Pages, ~10 min CDN). Runner executes queued jobs.

---

## 7. Open items / next up

**RULE (owner 2026-08-21): Auto-Validate = full search space only.** Confirmed 2026-08-23: validate runs `run_auto(method="single")`, so the param-landscape block always executes - a pinned file simply gives it one config, which is why the CONFIG-PARAMS parallel coordinates, the PDP finder, the 2E-2G surfaces and knob importance are all missing on runs 252-267 (except 264) and on any champion persisted that way. Re-run on the parent file with ranges to restore them. Pinned variant files (`_PINNED`, min = max on every knob) produce n_evaluated = 1 and a report with no 2E-2I surfaces - runs 252-267 except 264 are incomplete for this reason and need re-running on their parent files with ranges. Persist a researched config with SINGLE / GATE VALIDATE instead; the trial cache makes the re-search cheap. Enforced in the BUILDER, the runner (raises on `_PINNED`) and PAST RUNS (1-config flag). See CLAUDE.md.


🎉 **Every research/method pill is now LIVE** (41/41). The only remaining item is operational:
1. **fills reconciliation** (§1) — reconcile web/mobile NinjaTrader (+ Webull) fills that skip
   the local DB. *Needs your live broker data — do this one WITH the owner present.*
2. **Order-flow program (10s delta feed)** — accumulating since 2026-06-23 (`EdgeLogOHLCExport`). First
   bar-level probe (2026-07-14, ~113k 10s bars/instrument): delta carries a REAL short-horizon signal but it
   is **mean-reversion, not momentum** (aggressive buying → small negative next-bar return; strongest cell
   ES/ETH trade-imbalance @10s, stride-Spearman −0.041 ≈ 6× the noise floor; decays to noise by ~3 min;
   net-negative to trade directly at 10s costs). 21/96 tested cells clear the noise bar, all in one
   economically coherent corner → not multiple-testing noise. **Verdict: keep collecting.** Future use =
   entry-timing/fill improvement and gate features at longer horizons once months of data exist — not a
   standalone strategy. Revisit with a real study at ~3–6 months of data.
3. **⬜ PROPOSED (owner question 2026-07-20) — OOS-checked champion selection (train/validate/test)**:
   today the champion = best realism-gated IN-SAMPLE config (plateau-informed); a stronger search
   sharpens IS optima and widens the IS-to-OOS gap (winner's curse — exactly what run #167's PBO
   gate caught). Proposal: take the top-K (~5) plateau-distinct IS configs, score EACH across the
   walk-forward folds (legitimately usable for selection), crown the best FOLD-OOS performer, and
   only the crowned config gets the single lockbox look. Selection on the LOCKBOX top-5 would be
   the trap (spends the holdout, 5 looks instead of 1) — WF folds are the correct middle tier.
   Report shows the K-way IS-vs-WF-OOS candidate table so IS-max vs OOS-best is visible.
4. **⬜ TODO — steered Auto-Validate rerun, ORB 3.1** (added 2026-07-19): model-steered search is ON
   for every Auto-Validate; the ORB A/B found an in-sample region random never reached (+66%, an
   aggressive 6R corner). Rerun ORB 3.1 through the full gauntlet with steering. Brief: `ORB.md` §10.
4. **⬜ TODO — steered Auto-Validate rerun, ENGU-Q 1m** (added 2026-07-19): same rationale — rich
   param space, steering benefits scale with knob count; 1m data = slower trials, budget accordingly.
   Brief: `Trading/ENGUQ_DB/ENGUQ_STRATEGY.md` (TODO section at the end).
5. **⬜ NEXT UP (owner-flagged 2026-07-19) — P3 interaction-aware expansion**: let the 2L knob-pair
   map inform which ranges the auto-widener grows JOINTLY — the 2-D upgrade of the owner's own #30
   re-check-the-plateaus idea (`docs/SURROGATE_DISCOVERY_DESIGN.md` §7 P3). *(build in progress)*
6. **⬜ TODO (owner-approved 2026-07-19) — TabPFN as a 6th bake-off model**: a transformer
   pre-trained for TINY tabular datasets — the ~300-config bake-off is exactly its habitat, the
   one Carl §3 model that is genuinely new vs the five families already in the roster. Needs the
   `torch` dependency (owner has approved adding it to the TODO; install happens at build time).
7. **⬜ TODO (owner idea 2026-07-19) — 2L model-picks equity overlay**: chart each ML model's
   verified best-pick as its own equity curve on ONE chart (2A-style overlay, one colour per model,
   the search-best config as reference) so the five models compare visually, not just as scorecards.
   Needs engine support first: the ground-truth backtest of each model pick must SAVE its
   (downsampled) equity curve into the surrogate block — currently only the metrics are kept.
8. **✅ SHIPPED IN FULL 2026-07-22 (engine v64.13 · chart v64.23) — ML-gate before/after equity curves (report chart 3B)**.
   Engine done: `gate_trades` saves `summary.equity = {cum_ungated, cum_gated, n}` (both curves on the
   SAME trade-sequence grid — the gated line steps flat where the bouncer skipped — POINTS, ≤300 pts
   each via the new shared `analytics.downsample_curve`, which open item 7 should reuse) and
   `gate_validate` attaches the same block at `out.equity` for the CHOSEN candidate over the full
   span incl. lockbox (attached even on the "ungated wins" verdict). Verified end-to-end on NQ
   2022+: single-gate finals match totals (10,426.6 / 6,502.0 pts, 300 pts); bake-off path populated
   on the ungated-wins branch. Runner restarted, so runs from now on carry the curves; older runs
   (incl. #170) never will. **First PRODUCTION doc: run #173** (2026-07-22, same-window+master rerun
   of #170, pinned 2010-06-07→2026-07-16 on `NQ 5m RTH - no-adj`; champion params/PnL IDENTICAL to
   #170 — pin rule held): `gate_validate.equity` n=692 trades, 300 pts/curve, ungated final 21,333.2
   pts vs gated 18,440.0 (logistic@0.55, verdict "LOCKBOX FAILED — gate lost to ungated OOS"), PLUS
   `wf_alt_folds` ×8 (rolling) for the 1C ANCH/ROLL toggle. ♻ trial cache reused 97.2% (2,776/2,856)
   — 9.5 min vs #170's 22.5. **✅ UI half shipped v64.23**: `gateEquityHtml` draws chart **3B GATE
   EQUITY** in RESULTS §3 directly under the before/after cards — grey = every trade, coloured (by
   the verdict colour) = gated stepping flat on skipped trades, tinted band = running $ gap,
   endpoint totals inside the plot (1A convention), fmtAx axes, x = trade # in time order. Runs
   without saved curves show a one-line re-run-to-populate note (2H/2L pattern). Verified by
   extracting the served v64.23 function and rendering it against run #173's real curves in the
   deployed page (endpoint labels NO GATE $427k / GATED $369k ≡ doc finals; 3 paths; label
   anti-collision 12px). *Original brief kept below for reference.*
   - **What**: the report's §3 ML GATE shows only summary NUMBERS for gated vs ungated (net $, PF,
     max DD). Make the engine also save the two **equity curves** — the champion taking EVERY
     trade, and the same champion with the gate skipping trades — so the report can overlay them
     as a new chart **3B** under the gate's before/after numbers.
   - **Why**: the totals say the gate helped by $X but not WHEN. The overlay shows where the two
     lines separate: gap from dodging ONE bad stretch = luck (do not trust the gate live); gap
     widening steadily across years = a real filter. Same spread-vs-concentrated logic as report
     chart 1D, applied to the gate's value-add.
   - **Where**: `augur_engine/ml_gate.py` — `_summ` (~line 80) already computes cum PnL and
     max-drawdown from the per-trade `pnls` list, then discards the running curve. Save a
     **downsampled** cumulative curve (cap ~300 points, mirroring how `V.equity` is kept) into
     BOTH the gated and ungated summary blocks, for the single-gate (`ml_gate`) path AND each
     chosen candidate of the `gate_validate` bake-off path. Watch the Firestore 1 MiB run-doc
     limit — downsampling is mandatory, and open item 7 above needs the same
     save-a-downsampled-curve helper, so build it shared.
   - **No runner change needed**: `api/runner.py` already copies the whole `ml_gate` /
     `gate_validate` blocks into the run doc, so curves riding inside them arrive for free.
   - **UI half**: the EDGE-LOG UI session draws chart 3B once the data exists (report redesign
     ledger item 18). Existing runs (incl. #170) will never have the curves — only runs made
     after the engine change can draw the overlay.
9. **⬜ TODO (owner-approved 2026-07-22) — per-section REGIME buckets (report chart 1F,
   ledger item 66)**. *Self-contained brief — buildable cold by an engine session.*
   - **What**: the engine currently saves ONE regime table per run (`regime`: vol / trend /
     day-of-week / time-of-day buckets of the champion trades — whole-run when the
     full-window champion pass ran, else the in-sample slice). Compute and save the SAME
     bucket tables for each validation section so the report 1F card can switch slices:
     `regime_is` (in-sample slice), `regime_wf` (concatenated walk-forward out-of-sample
     trades), `regime_lb` (lockbox trades). Keep the existing `regime` field as-is (it is the
     TOTAL / whole-run table and stays the default fallback for old-run rendering).
   - **Why**: "the strategy makes its money in high-vol trend regimes" is only trustworthy if
     it also holds on UNSEEN data — the whole-run table is dominated by the in-sample years.
     A WF-slice regime card shows whether the regime profile SURVIVES out-of-sample, the same
     honesty upgrade 1G/1H already have via their WF/LB slices.
   - **Where**: the regime bucketing already exists as a function (it produces `rg.vol` /
     `rg.trend` / `rg.dow` / `rg.tod` rows with n / pnl / pf per bucket) — call it on the
     per-section trade lists that the validate pipeline already has (the same slices used for
     `win_dist_wf` / `win_dist_lb` / the in-sample stats). Wire the three new keys through
     `augur_engine/validate.py`'s return dict AND `api/runner.py`'s run-doc saver (the saver
     already carries `win_dist_wf/lb`, `mae_mfe_wf/lb`, `champ_dist_scope` since 2026-07-22 —
     add the three regime keys next to them; do NOT forget the runner half, three save-layer
     omissions have burned us already).
   - **Watch**: lockbox trade counts are small (run #173: 38) — buckets with n under ~5 are
     noise; save them anyway, the UI greys thin buckets.
   - **UI half** (EDGE-LOG session, after data exists): 1F gets its OWN scope toggle (owner
     2026-07-22 — NOT shared with the 1G/1H switch), options IS / WF / LB / TOTAL, with TOTAL
     backed by the existing `regime` field and the DEFAULT. (WF here = ALL the walk-forward
     out-of-sample trades concatenated across the folds, not a single fold.)
10. **✅ SHIPPED 2026-07-23 (web v64.30, commit 02fd1d7) — save the FULL config population for
    the report (ledger item 78)**. Engine: a curve per RECORDED config (search + auto-expand
    probes; int-rounded via `downsample_curve(ndp=None)`, ≤110 pts, `_ETOP_MAX=400` work cap +
    400 KB byte guard), `dist` REBUILT from the post-expansion record set (it was left at the
    pre-expansion sample — why 4B saw 73 of 171 on #173), caps raised (dist 400→4000, points
    400→1200), honest counts `equity_top_cap {saved, tested}` + `n_evaluated` (NOTE: `n_combos`
    is `n_trials×2` — an ESTIMATE, not a count; the UI should switch "M tested" to
    `n_evaluated`). DSR loop reuses the curve backtests (40 fewer). 537/537 tests pass.
    **First production doc: run #174** (pinned #170-window rerun, champion bit-identical again):
    171/171 curves (was 50), dist ≡ points ≡ n_evaluated = 171, doc 245 KB = 23.4% of cap,
    all item-18 + v64.19 fields intact — #174 supersedes #173 as the fully-loaded test doc.
    *Original brief below.*
    - **What**: the report can only draw what the run doc stores, and today that is SAMPLES:
      top-50 equity curves (`equity_top` — chart 2A), ~171 param points (`points` — 2B/2C),
      ~73 config PnLs + Sharpes (`dist` + the DSR sample — 4B and 1I). The owner wants 2A and
      4B to show ALL tested configs (all 300 on #173-class validates). Raise the caps: an
      equity curve for EVERY tested combo, and the FULL `dist` / `points` arrays.
    - **Size budget (why the caps exist)**: Firestore run docs hard-cap at 1 MiB. 300 curves
      × ~110 downsampled points × int-rounded values ≈ 150-200 KB — feasible. Round to whole
      points (no floats), downsample to ~110 pts/curve, and guard: if the doc would pass
      ~800 KB, fall back to a proportional cap and save `equity_top_cap` so the UI can keep
      saying "top N of M saved" honestly.
    - **Where**: the equity_top / dist / points sampling in the search stage
      (`augur_engine/auto.py` / optimize.py — wherever the top-N cut happens);
      `api/runner.py` passes the fields through unchanged if the names stay.
    - **UI half**: none needed — the 2A slider already spans every stored curve and reads
      "N/N saved · M tested"; 4B bins follow the sample size. Both grow automatically.
11. **⬜ TODO (found 2026-07-23 on run #174) — NEIGHBOUR ROBUSTNESS must nudge on the
    POST-auto-expand grid (report chart 4A, ledger item 109)**. *Self-contained brief.*
    - **What**: `run_auto`'s neighbour builder (`augur_engine/auto.py` ~line 1143) derives each
      param's ±1-step candidates clamped at the **DECLARED** `DEFAULT_PARAMS min/max` — it
      ignores any range auto-expand widened mid-run. On #174, `ibs_entry` winner 0.4 = the
      declared max, so the +1 cell came back None ("no step above") even though auto-expand
      had already TESTED 0.45 and 0.50 (they are in `points`). Clamp the candidates at the
      **post-expansion** range instead (fall back to `hard_min`/`hard_max`, then the declared
      bounds when no expansion ran). Old docs cannot backfill; the UI already renders a
      missing cell honestly as "edge" (web v64.35).
    - **Also noticed (smaller)**: the expander's per-round taper verdict and the FINAL
      full-population PDP boundary flag can disagree — #174 logged `ibs_entry` "tapered,
      interior peak 0.35" yet the final curve argmaxes at the 0.5 edge (+15% slope ⚠). With
      round budget left (1 of 2 used), a cheap fix: re-check the taper verdict against the
      final curve and spend the remaining round if it still flags (hard_max still binds —
      0.5 is TTIBS's declared strategy-identity cap, so ibs_entry specifically can never go
      further by design).
    - **Anchor mismatch (same fix batch)**: 4A's `neighborhood` anchors on run_auto's raw
      in-sample $ champion (`bp0` = Stage A `best`, #174: hold_cap **6**), but the report
      headline champion is the Stage A.5 `_select_oos_champion` re-pick (#88 — top-5 IS
      configs re-ranked by their walk-forward OOS results; #174: hold_cap **8**, and
      plateau_pick says 9). Either re-run the nudge test on the FINAL champion after A.5,
      or keep the current anchor and let the UI note stand (web v64.36 already labels the
      winner column "raw in-sample $ champion at nudge time"). Re-anchoring is the honest
      fix — 4A claims robustness for a config the report does not headline.
12. **⬜ TODO (owner-requested 2026-07-23) — TTIBS buy-strength probe: test ibs_entry
    ABOVE 0.5 (ledger item 121)**. The #174 PDP still climbs into the 0.5 identity cap
    (+15% slope), and the owner wants the other side looked at. Above 0.5 the entry
    flips meaning (close in the TOP half of the day = buying strength = a momentum
    trade), so do NOT raise TTIBS_1_0.py's hard_max in place — make a VARIANT copy
    (e.g. `TTIBS_STR_1_0.py`) with `ibs_entry` range widened (say 0.30-0.90, hard_max
    1.0) and run it as its own Auto-Validate. **Pin the #170/#174 window**
    (2010-06-07 → 2026-07-16, same master) so the comparison is apples-to-apples per
    the rerun-pinning rule. Judge it as a NEW strategy probe (lockbox + WF gates),
    not as a TTIBS improvement; also worth eyeballing whether the 0.5-0.6 shelf is
    just the tail of the mean-reversion edge or a genuinely different regime.

13. **✅ SHIPPED 2026-07-23 — `select_oos_topk` now defaults to 5/ON in `run_validate`
    (owner "option A"; ledger item 191)**.
    - **Symptom**: run #175 (ORB ENSEMBLE deploy book) rendered a 2B CONFIG DISTRIBUTION with
      **no 👑 crown marker**, and its 2A degraded from CONFIG FUNNEL to the plain TOP CONFIGS
      PNL overlay — losing the IS/WF/LB doors, the crowned/IS-max traces, the key box, the 3 🔒
      lockbox endpoint pills and the 🚪 gate overlay. Run #174 (TTIBS) had all of it.
    - **Root cause**: #175's doc carries `selection: null` (saved, but empty). Stage A.5 only
      runs when `select_oos_topk >= 2`, and `run_validate`'s signature default was **0/OFF**
      "for library neutrality" — so ONLY `api/runner.py`'s `jtype=="validate"` branch (which
      passes 5) ever produced a crown pool. Any other call site — the ensemble / deploy-book
      path, `_augur_screen.py`, one-off scripts — silently ran with selection OFF. The UI was
      behaving correctly: it declines to draw a crown it has no data for.
    - **Fix**: `augur_engine/validate.py` signature default `select_oos_topk=0` → **5**. Every
      path now emits a REAL crown pool rather than the UI faking one. The stale "library
      default off, production opts in" comment at the Stage A.5 call site was corrected too.
    - **Behaviour note (intended, not just cosmetic)**: on those previously-OFF paths this also
      re-crowns the champion by walk-forward OOS PnL among the top-5 IS candidates (the #88 rule
      itself), instead of taking raw IS-max.
    - **Verified**: `tests/test_selection.py` 10/10 (it pins k=0/1/3 explicitly, so it still
      covers the OFF behaviour) and the full suite 537 passed / 20 skipped / 0 failed.
    - **Still open**: #175 itself cannot backfill — its saved doc has `selection: null`. It needs
      a **rerun pinned to its window (2010-06-07 → 2026-06-30) and master** to gain the crown
      pool; until then its 2A/2B stay degraded.
14. **🆕 NEW (added 2026-08-08) — visual PnL & price-action report**: owner-requested. He
    assesses a strategy by looking at the price action on its actual trades, and derives his
    tweaks that way; he also needs this to reconcile EDGELOG's backtested trades against
    TradingView. Full build spec + a working prototype are in `docs/VISUAL_TRADE_REPORT.md`
    (prototype HTML: `docs/samples/noise_visual_report.html`, full-history equity + drawdown,
    sealed-year equity + monthly bars, per-year bars, time-of-day/long-short/holding-time/PnL
    histograms, and 6 candlestick session panels with band/VWAP overlays and entry/exit markers;
    data-build script: `tools/build_visual_report.py`). Three phases specced, **Phase A
    recommended first**: a 🕯 button on each row of the existing blotter table (the ▦ TRADES
    panel inside `window.expandEquity`) opens an in-app candlestick modal reusing
    `window.expandChart`, backed by a new `get_bars` runner command mirroring `get_blotter`
    (`api/blotter.py` / `api/runner.py:763`). Phase B: a Pine v5 snippet with the run's own
    trades hardcoded as labels (not a re-derived strategy port — hardcoding exposes fill
    differences, which is the point), copied to clipboard + a TradingView deep-link
    (symbol/interval only, Pine paste stays manual) — complements the existing `reconcile`
    runner command / Settings ▸ OPEN RECONCILER, doesn't replace it. Phase C (optional): static
    PNG/SVG export attached to saved run reports. **Not started** — this item tracks the
    feature until Phase A ships.

**Current Auto-Validate pipeline (as of 2026-07-20, for orientation):** 🎯 steered search (random
seed ~40% of trials → GP-aimed batches, #36; TPE and QRF brains available) → auto-expand of
edge-pinned rising knobs (#26/#30) + interaction-aware expansion (#72 P3) → plateau pick (broad
high ground, not argmax) → 2L ML bake-off read-out (6 models incl. pyGAM + QRF, CV-graded as a %,
every pick verified by one real backtest, #31/#35; each pick graded vs sampled territory, #91)
→ knob screen vs a planted noise probe (#39) → realism gates → #88 OOS-checked selection (top-5
IS candidates arbitrated on anchored WF fold slices; the crown goes to summed fold-OOS PnL, not
IS argmax) → walk-forward (anchored+rolling) → one-look lockbox + #94 verdict power (could this
few trades even detect the claimed edge?). Discovery maximizes in-sample by design; the WF folds
arbitrate the crown; ONLY the lockbox decides deployability.

*(✅ SHAP · ensemble top-K · adversarial validation · conformal band · causal check ·
synthetic scenarios all shipped 2026-07-04 — see Changelog.)*

### Carl master-notebook FULL re-read (2026-07-19, live page) — discovery-relevant finds
Confirmed: Carl has NO optuna/TPE/Bayesian-optimization notebook — his tuning coverage is
GridSearchCV + "Automatic tuning of XGBoost with XGBTune" (our per-model mini-GridSearchCV in
the bake-off is the equivalent). New candidates ranked by param-discovery value:
- **Quantile Regression Forests (QRF)** — ✅ BUILT 2026-07-19 (owner go): 6th bake-off roster
  model (`quantile-forest` dep) AND 3rd steering brain (`steer_method='qrf'`, median + UCB on
  tree-native quantile spread). Real-data A/B complete (150 trials, seed 42, lockbox held out) — FULL 4-WAY: TTIBS random 19,738 / GP 21,440 / TPE 21,205 / QRF 21,205 pts; ORB 3.1 random 14,418 / GP 24,002 / TPE 25,215 / QRF 24,989 pts. All three steering brains within ~1-5% of each other, all crush random; GP stays default. Original note: a
  map-maker with NATIVE uncertainty (quantiles) — tree-based so it handles categoricals and is
  cheap; could join the bake-off roster AND become a 3rd steering brain (UCB needs an
  uncertainty estimate; QRF provides it without the GP's O(n³)).
- **Extrapolation guard** (his §11 "Do not stray out of the forest!") — ✅ BUILT 2026-07-20
  (#91, owner go): `extrapolation_check` in `surrogate.py` grades every bake-off model pick
  against the ACTUALLY-SAMPLED records (never the auto-expand-widened bounds) — "extrapolated"
  (outside the sampled per-param range), "thin" (< 5 sampled neighbours within a normalized
  L∞ 0.25 ball), or clean. 2L rows show it as a `terr` column (⚠ / ◌, v62.1). The QRF steering
  brain also zeroes the exploration bonus (σ→0) for out-of-range candidates — a tree's spread
  out there is an artifact, not honest uncertainty (GP/TPE untouched by design). New runs only.
  Original rationale: tree models cannot extrapolate beyond their training range, so RF/XGBoost
  surrogate predictions inside auto-expand-WIDENED ranges are untrustworthy until sampled;
  ground-truthing already protects the headline, this makes the 2L cards honest about the rest.
- **MAPIE conformal intervals on surrogate predictions** (§4) — MEDIUM: put honest error bars on
  the 2L predicted-best ("predicted $261k, 90% interval $210k–$310k").
- **Venn-ABERS calibration** (§4, his prize-winner) — MEDIUM (gate-side): stronger probability
  calibration than the current isotonic headroom check.
- **Statistical POWER of the edge test** (§10 t-test/p-value/power) — ✅ BUILT 2026-07-20
  (#94, owner go): `power_stats` in `analytics.py` (pure stdlib) computes the lockbox's
  minimum detectable per-trade edge (MDE at one-sided α=0.05 / 80% power) and the achieved
  power at the champion's own claim (its optimize-window mean per-trade net PnL, points,
  from a fresh window-clipped backtest so the claim never touches lockbox trades). Persisted
  as `power`, rendered as the 📏 Verdict-power line under the lockbox (POWERED /
  UNDERPOWERED, v62.1). Pairs with the DOF gauge: DOF = was the SEARCH sample adequate;
  power = was the VERDICT sample adequate. New runs only.

### Deferred candidates — full backlog (nothing lost)
Applicable in principle; deferred for the reason shown. Promote any to a pill on request.

**Needs a heavy dependency:**
- **Neural-net / TabNet gate model** — `torch`. Tabular payoff usually ≤ XGBoost on ~9 features + a few-thousand trades.
- **Double-ML / Causal Forests** — `EconML`. Rigorous causal effect (controls for regime) — deeper than the randomization causal check.
- **Regularized Greedy Forest (RGF) gate** — `rgf-python`. Another tree learner; marginal over XGBoost.
- **Gaussian-Process gate** — sklearn (no new dep) but O(n³); impractical at thousands of trades.

**Different paradigm / known-low-success:**
- **Direct forecasting strategy** (LSTM / TCN) — `torch`/`keras`. Predict return → trade it. `GAINZ_RF` is the existing example; Carl's own notebook is "LSTM = FAIL."
- **Prophet / GluonTS probabilistic forecasting** — deps; overlaps the conformal band.
- ✅ **Seasonality** (intraday / weekly) — BUILT (§1 seasonality).

**Cheap — promotable to planned any time:**
- ✅ **Hypothesis test** (t-test + bootstrap CI) — BUILT as **edge significance** (§4). Confusion-matrix / discrimination-threshold (Carl §11) BUILT as **gate discrimination** (§5).
- ✅ **Return fat-tail fit** (Student-t) — BUILT (§1 return tail-fit).
- **t-SNE / UMAP** of the gate's entry-feature space — visualize win/loss separability.

**Truly not applicable:** generative image/LLM (StableDiffusion, Gemma), meta-Kaggle stats, geospatial maps, Titanic didactics.

---

## 8. How to read a pinned single-config validate

**What a pinned run is.** A pinned strategy file fixes every knob (min = max), so the search space contains exactly ONE configuration. The full validate machinery still runs on it - walk-forward folds, the lockbox year, the gate bake-off, PBO/DSR - it just runs on one config instead of a swept population. That is how a researched config gets persisted as a real run card (e.g. the NOISE pins #241-#243/#245, the ORB #233/#234 crown pair, the ENGU-Q FROZEN/LIM/ER pins). NOTE the 2026-08-21 owner rule still stands: Auto-Validate on a pinned file is the WRONG way to do discovery - pins are for reproduction and gate bake-offs only; real sweeps use ranged files.

**Why RAW shows one column.** The 1E MATRIX RAW tab lists the crown pool - the configs the search produced. On a pinned run that pool is 1 of 1 evaluated, BY DESIGN, so one column is the entire population, not missing data. Since v73.256 the RAW tab, the 1A funnel key (RAW 1 of 1) and the funnel header chip all say this on screen, with a pointer to the family's latest full-sweep run. The 2E-2I landscape charts (surfaces, parallel coords, PDP, neighbours) are honestly n/a - nothing was searched, so there is no landscape to draw.

**What display counts mean on sweep runs.** On a real sweep the RAW tab shows only the crown pool (typically the top 10 by walk-forward, `selection.display_k`), and the 2A funnel stores at most 400 equity curves (`equity_top_cap` = {saved, tested}). The full evaluated population (`n_evaluated`) always backs the funnel cloud, the config distribution and the section-2 charts. Since v73.256 the RAW tab prints e.g. 'showing the top 10 of 300 evaluated configs' so the column count is never mistaken for the evaluated count.

**What the truncation flags mean.** Firestore caps a run doc at 1 MiB. When a doc would blow that, the runner's size-guard (shrink_to_fit in api/runner.py) trims in stages: downsample curves, cap per-config bulk arrays to the top-N (sets `population_truncated`), and as a last resort drop whole non-protected fields (sets `fields_dropped`; the older guard used `trimmed_keys`). Champion stats and WF/lockbox numbers are NEVER trimmed. If any flag is set, the RAW tab shows an amber size-guard line naming what was dropped. Audit of every run >= 220 (2026-08-24): exactly ONE genuinely trimmed run - #228 (1,199-config kitchen-sink sweep) lost its per-config scatter `points` via `trimmed_keys`, so its 2C param scatter is empty; its dist, top-10, equity curves and all champion/WF/LB numbers are intact. Every pinned run saved 1 of 1 evaluated - nothing was ever skipped.

## Changelog
- **2026-09-26 - CORRECTION to the 2026-09-24 TTIBS closure: the book it quoted was wrong, the verdict stands.** BOOK #419 (and the NOISE swap cards #417/#418) ran their first four legs on DEFAULT_PARAMS, not BOOK #396/#366's frozen settings (ENGU-Q 2,843 trades / $420,506 vs 1,949 / $603,381). Re-run with frozen legs, every leg reproducing #396/#366 to the dollar: **BOOK #431 = #396 + TTIBS #300**: pre-lockbox $1,858,429 vs $1,483,223 (+25%), max DD $68,852 vs $36,562 (+88%), net/DD 26.99 vs 40.57, PF 1.526 vs 1.511; lockbox $343,905 vs $307,096, lockbox DD $48,074 vs $27,506 (+75%). Fails MAR x1.05 and the lockbox-DD clause - **TTIBS stays closed**. Roll audit (ROLL_AUDIT.md) moves TTIBS #300's cold lockbox $25,359 -> $16,499 and whole $393,623 -> $385,776, which only weakens it. **NOISE #382 leg swap**: BOOK #430 (#396 base) pre-lockbox $1,675,397 (+13.0%), DD $37,738 (+3.2%), net/DD 44.40 vs 40.57, lockbox $328,445 (+7.0%), lockbox DD $32,467 vs $27,506 (+18%), lockbox PF 1.560 vs 1.598; BOOK #429 (#366 base) $1,588,077 (+13.8%), DD $37,738, lockbox $311,161 (+7.4%), lockbox DD $33,292 vs $28,066 (+19%). Clears MAR x1.05 but FAILS the lockbox-DD-within-5% clause on both bases - NOISE #382 is NOISE #304 sized up, so money and lockbox drawdown rise together. Owner call. STUDIES rows 1773-1777 (web v73.908).
- **2026-09-24 - TTIBS CLOSED.** The only honest TTIBS pass, TTIBS #300 (late same-day entry, `TTIBS_1_3.py`, 6/6 gates, LB +$25,359 / PF 1.19 on 39 trades), was added to BOOK #396 as BOOK #419 (same window 2010-06-07..2026-06-30, fixed params, weight 1). Selection net rose $1,483,223 -> $1,625,039 (+9.6%) but max drawdown DOUBLED $36,562 -> $77,832, net/DD fell 40.57 -> 20.88 and PF 1.51 -> 1.42; LB net +$41k but LB drawdown $27,506 -> $49,989. TTIBS #300 is long-only buy-the-dip on NQ with yearly correlation +0.55 to the index and a third of its profit in 2020, so its drawdown lands on the book's drawdown: leverage, not diversification. Standalone it was already weak (LB pre-read four times during design; 2022 negative ex-top-3). Honest next-open TTIBS #291 FAILED (LB -$47,905); TTIBS #161-#201 are void (look-ahead fill). Do not pursue TTIBS further unless a pre-registered regime filter targets the shared-drawdown days, validated on a fresh lockbox.
- **2026-09-14 (book round 55 - CORRECTION; STUDIES rows 1733-1738, web v73.798).** Year by year, #379 does NOT robustly beat #366 (dominates 5/15 full years, loses 4); its ratio lead is the 2020 drawdown. The ORB swap is a coin flip (7 dominate / 6 lose on top of the squeeze swap); the squeeze swap earns more in 13/15 years. **Run #396 = #366 with only `TTMSQZ_3_0_ES30SSOF2` in the squeeze slot: PASS, sel 40.57, held-back $307,096 (PF 1.60) - recommended book.** Slot audit of 7 validated alternatives: none clears. Hourly squeeze tilt on NOISE: beats leverage controls but only 84-87 percent of nulls in the held-back year - parked. `tools/book55*.py`.
- **2026-09-14 — every QQQ signal now names its trade; an exit closes only its own trade (`api/trade_id.py`, `api/cloud_signal.py`, `api/qqq_exec.py`).** Failover sim scenario F, with live evidence: signals.csv rows carried no entry identity on EXIT (ref_time is the exit bar) and the shadow adapter closed whatever lot was open on the leg — at 09:31 ET the live ledger delivered the EXIT of a 2026-09-03 NOISE trade left behind by a replay; no lot was open, by luck. Now a stable trade id (leg + entry bar time in UTC + side, **no price** — Webull and yfinance bars can differ by a cent) is APPENDED as the last column on ENTRY and EXIT rows, stored on the lot and published with each position; an EXIT closes a lot only with the matching id. Anything that does not check out is not applied but counted (today + all time), logged and published under `doc.trade_ids` + the event timeline: EXIT for another trade, id-less rows (old writer — **never acted on, entry or exit**; restart the runner with the adapter), ENTRY bars from another session (replay debris), repeated or overlapping entries. Broker `client_order_id` = `qx` + the trade id without separators + `O`/`C` (e.g. `qxNOISE30420260915T135500ZLC`, 28 chars), identical across hosts, never the wall clock. **Webull's US stock order reference documents client_order_id as max 32 chars, unique per account** — the 40 in `api/webull_orders.py` came from the SDK's Hong Kong docstring, so the sanitizer now caps at 32 (hash fallback 32 alphanumeric); the old wall-clock ids were 36-41 chars and would have been hashed to 39. Restart the adapter onto this code only while flat: a lot opened before trade ids can only close on flat-by/breaker/kill and blocks that leg's entries until then. The engine's own trade memory is keyed by the same id with a one-time re-key of old state — the live state already held one price twin (ENGU-Q 09-09 10:07, seeded at 719.2578, re-emitted as a new ENTRY at 719.2579 after the 12:44 restart). The row cursor is KEPT (a consumed-trade-id set for two-host takeover is still to do) but no longer drops back on a short read of the ledger. The ledger header upgrade is atomic, only ever extends a strict prefix (a newer writer's extra column is never deleted), and rows follow whatever header is on disk. Sim: F "gap closed", A–E unchanged (C now shows identical order ids from both hosts). Smoke tool no longer writes fixture orders into the live broker files.
- **2026-09-14 — the QQQ shadow adapter's cross-host lease is enforced on every path that runs the book (`api/qqq_exec.py` LEASE PROTOCOL, `tests/test_qqq_exec_lease.py`, `tests/test_qqq_exec_serving.py`, `deploy/cloud/README.md`).** `tools/qqq_failover_sim.py` proved the lease was advisory: the runner's fallback thread never checked it and, on Linux, started whenever the systemd unit was REFUSING on it (scenario D); every publish blind-wrote "lease: this host", so one publish made any process the holder; nothing re-checked it while serving; and once writes stopped, the last writer read "ours" while the other host read "stale", so both passed the broker gate (scenario E). Now: (1) one copy per machine — an OS file lock (`SERVING.lock.mutex`) that the loop itself takes, so the unit and the runner's fallback can never both tick; (2) the lease is claimed by Firestore transaction and a refused copy never ticks, leaving `SERVING.lock.standby` so the runner does not start a fallback; (3) publishes still renew it with no extra writes, but a plain overwrite only while our last landed stamp is under 60 s old and a compare-and-set checked it within 30 s (single attempt, so it lands within 8 s) — otherwise the publish IS a compare-and-set, and a compare-and-set that merely ERRORS (spent read quota) falls back to a plain renewal inside that bound, or to publishing the status without the lease field, so the phone tab never freezes; (4) a copy that finds another host's fresh stamp stands down at once (log, event, one ntfy per real loss), including on wake from sleep; (5) broker sends need this host's own stamp under 30 s old, checked at tick start and again before each order. `--once` follows the same rules. The fail-open (shadow book) / fail-closed (real orders) split is unchanged. An independent review found no double-run/double-send path in normal operation; residual, needs both hosts armed: a PC suspended in the instant between deciding a plain renewal and sending it can overwrite a claim made while it slept (fix = server-side precondition renewals). Sim: D and E "gap closed"; A, B, C, F still GAP PRESENT — the lease stops simultaneous trading, not an unsafe takeover (per-host lots/cursor/rails), so the cloud README no longer says two hosts "can never both trade". Mutation-checked: each of 18 deliberate breaks turns a test red.
- **2026-09-11 — a lock held by a DEAD process no longer blocks the adapter's replacement (`api/qqq_exec.py`).** Found by doing it: restarting the adapter after the close, a hard stop skips the cleanup that removes the serving lock, so the lock sat there FRESH — and the replacement launched five seconds later read it, concluded another adapter was already serving, and exited. The adapter was then simply ABSENT, with nothing due to revive it until the next runner boot or the 06:05 wake task. Liveness now needs BOTH tests, because each covers the other's blind spot: the heartbeat age catches a process that died without cleaning up and makes a reused process id harmless, while the process check frees the slot immediately when the holder is gone. If the platform will not say whether a process exists, it is assumed ALIVE and the heartbeat remains the backstop — a false 'dead' would run two adapters, which is the worse error. Three existing tests had been passing on INVENTED process ids and were rewritten to use real ones (the double-run case now spawns an actual second process), because an invented id now correctly reads as a freed slot and would have made them pass vacuously. 13/13.
- **2026-09-11 — a STALE quote is not a BROKEN quote; the adapter was disabling its own pricing before every open (`api/qqq_exec.py`).** Caught on the first clean-coverage morning: the price rail read BLOCKED at 09:54 while a live Webull quote was sitting right there, half a second old. Cause: the quote wrapper treated ANY empty result as a failure and disabled the quote path for 30 minutes. Before the opening auction the newest print is always hours old (logged 62,706 s, then 176 s in the thin pre-open), so the adapter tripped its OWN breaker pre-market and then refused to even ask for a quote until half an hour into the session — and with the NinjaTrader 10-second feed dead again, the price rail correctly concluded it had no price and blocked entries. A call that WORKED but whose newest print is too old now returns a distinct 'stale' result: no price for that tick, path left enabled, logged once per state change instead of every tick. A genuine timeout or refusal still trips the breaker exactly as before. Smoke case 25 pins both directions. 25/25 PASS. This one only showed up because the coverage fixes finally let a morning run clean — each fix exposes the next layer.
- **2026-09-10 (rounds 53-54 - the staleness audit finishes; STUDIES rows 1712-1717, web v73.719).** Two of the three remaining legs were stale. Opening range held the CONTROL `ORB_3_6_C2` (#234) while the crown is `ORB_3_6_R6` (#314) -> run #373 PASS, sel n/DD 41.73 vs 38.18, but held-back -4.5 percent and #314 is WORSE standalone (9.12 vs 10.32), corr 0.899 - thin. Squeeze held `TTMSQZ_3_0_ES30SS20` (#353, $55,912/DD $4,338) while the crown is the COMBINED leg `TTMSQZ_3_0_ES30SSOF2` (#369, $77,105/DD $3,350 - more money on LESS drawdown, same 273 trades) at x3 weight. **Both crowns = run #379, PASS: sel 44.35 vs 38.18, held-back $294,142 vs $289,811, PF 1.548 vs 1.486, nothing given back, no knob tuned.** #378 (squeeze x4) = 47.16 / $316,881, ladder now has an interior best at 4 - recorded as a KNOB TEST, not adopted. `tools/r53_book_orb_leg_audit.py`, `tools/r54_book_squeeze_leg_audit.py`.
- **2026-09-10 — the PC now WAKES for the opening bell (`tools/premarket_ensure.py` + a scheduled task).** Third invalid shadow day in a row, and this one was not a deploy: Windows logged **sleep at 21:42 and wake at 10:18 local**, so the machine slept straight through the 09:30 ET open and the adapter recorded its first tick at **13:20 ET** — nearly four hours of the session gone, with 82 of the day's first 217 ticks stale because NinjaTrader's feed was cold too. `keep_awake.ps1` cannot help: it holds a machine that is already awake and never wakes one, and NOTHING on this box was set to wake it (the only task with WakeToRun was disabled and fired in the evening). New task **EdgeLog premarket wake**, weekdays 06:05 local with *wake the computer* ticked — 06:05 local is before the open in BOTH halves of the year, since Arizona does not shift and ET is local+3 in summer and local+2 in winter. It runs `premarket_ensure.py`, which **never kills anything** (an overnight validate may still be working) and only starts what is missing: the runner fleet if no api.runner process is alive, and the standalone shadow adapter if it is not serving. This is also the plainest argument yet for the cloud box in `deploy/cloud/` — a forward test whose evidence depends on a laptop being awake is not a forward test.
- **2026-09-09 - `import_nt_ohlc.py` converts NT's bar-END stamp at import (the leak that undid the 1m rewrite).** Minutes after the NQ 1m nt_noadj master was restamped, the scheduled 10s-import task appended 4 rows straight back from NinjaTrader's own `NQ_1m.csv` export - still a full minute late - so the repair decayed on its own. The importer now subtracts one bar width for any MINUTE-or-larger series (`_stamp_shift_secs`), and deliberately leaves the 10s and 1s captures raw, because `api/paper.py::_resample` and `backfill_1m_from_10s.aggregate` already read the END stamp themselves - shifting twice would move every rebuilt bar another 10 s. Evidence: the 5,670 NQ 1m rows already merged disagreed with the Databento 1m ETH master on 4,933 of 5,249 overlapping opens as stored, and on 55 shifted back 60 s.
- **2026-09-09 (v73.708) — THE DAY-STAMPING RULE IS NOW A VISIBLE DECISION, not a note in a doc.** Owner: *"make the day-stamping rule an owner decision I can see"*. A trade's calendar day has two defensible answers: the engine truncates a tz-aware US/Eastern index and numpy does that **in UTC**, so a 24h leg exiting at/after 20:00 ET (19:00 winter) books on the NEXT day; the other answer is the ET session day. **Net is identical under both** — only the daily curve moves — but drawdown is measured on the daily curve, so the two disagree about which month holds a book's worst stretch. On the house baseline: **$34,329.21 in 2022-04-27..05-24 (engine) vs $34,903.00 in 2020-02-26..03-25 (session)**, verified by re-running run #337's own legs through the changed engine. `augur_engine/book.py` now scores both and stores `book.day_rule` (rule used, session-day net/drawdown/worst-stretch, `net_differs`, `drawdown_differs`), and the BOOKS row in COMPARE ▸ RUNBOARD prints the second reading beside the first **only when they differ** — never for a day-session book. **NOTHING WAS SWITCHED:** every stored figure is still the engine rule, because changing it would move every recorded book drawdown at once and make old and new runs incomparable. Adopting the session rule is a re-scoring of every stored book, not a patch, and should be decided as that. Guards: two new cases in `tests/test_book_worst_stretch.py` (both rules must report the same NET — a restamp moves trades, it never loses them — and a restamp that carries a loss across a peak must raise `drawdown_differs`; both fixtures open with a gain on purpose, since a curve that only falls has no drawdown by definition), plus `tools/runboard_books_probe.py` extended to pin the row printing it and printing nothing for an older book with no block.
- **2026-09-09 (owner: rewrite it) - the NQ 1m `nt_noadj_eth` master is restamped.** `tools/backfill_1m_from_10s.py --rebuild` (new; `--dry-run` supported) re-aggregates the rows already in `master_b3bf23b6.csv` from the 10s capture with the bar-END stamp, which a normal run cannot do because existing rows win on the merge. 47,589 of 47,694 rows changed; 31 rows the 10s capture cannot rebuild were dropped rather than left behind mixing two stamp conventions; the window is unchanged (2026-06-23..08-13) because restamping and extending are separate operations. Acceptance test against the Databento 1m ETH master on the 12,762 overlapping minutes: open mismatches 11,611 -> 189, high 7,610 -> 20, low 7,585 -> 15, close 11,568 -> 194. The CSV is backed up beside itself (`.bak-<stamp>`) and in `C:\EdgeLog\_ntbackup`, the write is atomic (temp + os.replace) because the runner shares the path, and the registry row count was updated to 47,694. Note the residual: the NT capture and Databento still disagree on ~1.5% of minutes, the same roll-day and thin-minute tail the 5m check leaves.
- **2026-09-09 (ADOPTED - run #366 is the book; STUDIES rows 1699-1703, web v73.706).** Owner adopted the four-leg book, superseding #361: ORB crown + **ENGU-Q #335 crown @0.783 (24h convention)** + TTM structural-stop x3 + **NOISE #304 w1**. Selection n/DD **38.18** vs 30.25, whole **46.11** vs 36.93, held-back level 10.33 vs 10.31, 8/8 slices; net +34% for +6.5% DD. **Cost: PF 1.526 -> 1.486, trades ~2x.** Definition = `tools/queue_book_four_leg.py`. Rejected first: NQDIP 5th leg (38.18->23.37) and the TTM weight ladder (no interior optimum). Caveat: held-back year's top-10 days ~103% of profit in every version.
- **2026-09-09 (round 52 — no fifth leg, no weight change; STUDIES rows 1694-1698, web v73.705).** NQDIP as a 5th leg REJECTED: most uncorrelated leg in the library (−0.003..+0.014) but its own DD $44,824 exceeds the whole book's $36,562 → selection n/DD 38.18 → 23.37. **Uncorrelated is not enough; the leg must be competitive on its own n/DD (NQDIP alone 9.92).** TTM weight ladder improves both stretches monotonically (38.18/40.48/42.78/45.07) with no interior optimum = **metric artifact** (n/DD has no concentration term); at w5 TTM is 26.9% of selection profit from 9% of trading days. Not adopted. **Run #366 stands.** `tools/r52_book_add_nqdip.py`.
- **2026-09-09 — signals that arrive HOURS late are no longer emitted, and the second non-atomic cache writer is fixed (`api/cloud_signal.py`, `tools/qqq_paper.py`).** Caught live, not theorised: after the 12:44 ET runner restart the parallel run re-derived the day and emitted an ENGU-Q **ENTRY stamped 10:07 at 12:44** — two and a half hours old, but still "today", so the existing date test waved it through. An executor cannot take a 10:07 price at 12:44; it would open somewhere else entirely, which is exactly the divergence the parallel run exists to measure. An entry must now be within three bars of `now` (per-leg overridable) or it is recorded silently and counted in `late_skipped`. STALE (entry not even from today, the rolling window re-minting an old trade) and LATE (today, but too old to act on) are counted SEPARATELY — a first cut counted one trade under both, which makes each counter a lie. (The same truncate-then-write in `tools/qqq_paper.py` was fixed independently by another session in d556e35 while this was in the push queue — my rebase dropped my duplicate of it, which is why this entry claims only the late-entry rule.) 6/6 tests.
- **2026-09-09 (v73.704) — the torn-cache race is closed on BOTH writers, and the test guard is split so an empty cache stays LOUD.** (1) The QQQ bar caches are written by two processes; `api/cloud_signal.py` was made atomic at 11:02 in `b1e179e`, but **`tools/qqq_paper.py` writes the very same files and was still doing a plain `merged.to_csv(path)`** — so the race stayed live through that path and fixing one writer closed nothing. It now writes beside the destination and `os.replace`s into place. **`tests/test_qqq_cache_atomic.py`** pins the property for both writers: a failed write must leave the previous cache intact, neither may hand `to_csv` the destination path, and a THIRD writer appearing fails the roster test rather than slipping in unpinned. Mutation-verified on both. (2) My own guard in `tests/test_cloud_signal.py` treated an empty cache as an absent one and SKIPPED — precisely the *"a test failing on data it did not write is worth reading before it is 'fixed'"* caution in the entry below, which I had walked straight into. The conditions are now separated: a **MISSING** cache is an environment fact (a fresh clone has no `C:\EdgeLog`) and skips; a cache that **EXISTS BUT IS EMPTY** is an anomaly — something wrote it and produced nothing — and now FAILS by name. That keeps the signal that caught the hour-long outage while sparing every push from a machine with no cache. (3) **A near-miss worth recording:** the patch that wrote this very entry did `open(path,'w').write(open(path).read()...)`, which truncates the file before the inner read runs, and emptied `BACKTESTING_STACK.md` (2,812 lines). Caught by reading `git diff --numstat` before pushing. Read-then-write is two statements — the same truncate-before-fill shape this entry is about.
- **2026-09-09 (round 51 — the book validates settle rounds 48-50; STUDIES rows 1682-1686, web v73.700).** **#366 FOUR-LEG (ORB 234 + ENGU-Q #335 + TTM SS x3 + NOISE #304 w1) is better: sel n/DD 38.18 vs adopted #361's 30.25 (+26%), whole 46.11 vs 36.93, LB level 10.33 vs 10.31, 8/8 slices; net +34% for +6.5% DD; PF 1.526 → 1.486.** #365 crown swap alone is a WASH (28.77). **CORRECTION: round 48's '11.95 → 28.77' is withdrawn — I reproduced #361 locally with exit-day pooling instead of using the app's own figures; for an overnight leg that halved the measured DD. Baseline against an app-produced run = that run's own numbers.**
- **2026-09-09 (rounds 48-50 — the book was trading the ex-crown; STUDIES rows 1667-1673, web v73.698).** #361 carries ENGU-Q #309 though the crown moved to #335 on 09-08. Crown swap + honest 24h cost: sel n/DD **11.95 → 28.77** (net +22%, DD halved), LB 7.88 → 10.72. Adding NOISE #304 at weight 1: **→ 38.18** (+$347,568 net for +$127 DD), LB 10.33, top-10 31% → 25%. Weight 2 rejected (LB degrades to 9.00 = leverage). All 18 combos scored — four-leg wins, dropping ORB is worse. Both queued (`m3Q0cIr8M5w61Cflqubp`, `pu7lNV62eVgMYwqWS6XU`). Caveat: every version's held-back year is ~103% top-10. `tools/r48_book_crown_swap.py`, `r49_book_add_noise.py`, `r50_book_composition_sweep.py`.
- **2026-09-09 — the QQQ bar cache is now written ATOMICALLY, after a non-atomic write destroyed it (`api/cloud_signal.py`).** `merged.to_csv(path)` TRUNCATES before it writes, so a process killed mid-write leaves an EMPTY file. That is exactly what happened: a runner restart at 13:49 ET caught the parallel run mid-write and `C:\EdgeLog\ohlc\QQQ_1m.csv` sat at **0 bytes for over an hour**, which silently starved the 1-minute ENGU-Q leg of every bar it needs. It surfaced only because the replay tests went red — a reminder that a test failing on data it did not write is worth reading before it is 'fixed'. Now written to a sibling and `os.replace`d, which is atomic on Windows and POSIX, so a reader sees the old file or the new one and never a torn one. Cache rebuilt from yfinance (7,795 rows, 21 sessions, 2026-08-11 to 2026-09-09) and re-verified. The replay tests were also made honest rather than lucky: they snapshot the live cache ONCE per session and validate each copy parses, and they replay the newest FINISHED session rather than today's still-growing one, because the parallel run now rewrites that cache every 30 seconds.
- **2026-09-09 — the QQQ shadow adapter runs as its OWN process; fleet restarts no longer cost it uptime (`api/qqq_exec.py` serve/ensure_standalone, `api/runner.py`, `deploy/_run_qqq_exec.vbs`, `tests/test_qqq_exec_serving.py`).** THE PROBLEM, measured: the adapter rode as a thread inside the job runner, so its uptime was a property of the busiest process on the box — roughly 30 concurrent sessions restart the fleet all day to load code, and on 2026-09-09 that booted the adapter **eight times between 09:47 and 13:49**. The day held ~94% tick coverage against a **95% readiness bar**, i.e. the forward trial was being failed by DEPLOYS, not by anything wrong with the adapter, and the same thing had already invalidated 09-08. Uptime cannot be a property of the busiest process. Now the adapter runs detached and `api/runner.py` calls `ensure_standalone()`, which leaves a live adapter strictly alone and launches one only when none is serving — a fleet restart becomes a no-op for the shadow book, while a dead adapter is still auto-revived by the next runner boot. Liveness is a **heartbeat file rewritten every tick**, never a bare pid: a pid can be reused and a hard kill never cleans up, so a lock older than 120 s frees the slot. Worst case on a race is a brief double-tick, which is harmless — both writers compute the same state from the same fills. The in-runner thread stays as the fallback when the launcher is missing. 11 new tests + smoke 24/24. DEPLOYED AFTER THE CLOSE deliberately: installing it mid-session would have cost the very coverage it exists to protect.
- **2026-09-09 (v73.692) — PAPER LEG `ETFBOOK_332` RETIRED, the day it was added and before it wrote a row.** Owner: *"retire the ETF legs from the shadow book"*. The seven ETF dip legs went through leg-level Auto-Validate that morning (runs #354-#359, six jobs — two of the seven differ only in a bool the search always explores) and **6 of 6 FAILED, every one on walk-forward efficiency (0.050-0.332 against a 0.5 bar)**, with **not one crown matching the cell the leg carried**. They are not noise cells (t 2.41-5.57, all p < 0.02, `causal` and `plateau` clean on all six) — they are real in-sample edges that do not survive being re-fitted forward, which is exactly the question a forward test is there to answer, so shadow time on them buys nothing. **ARCHIVED, not deleted**, per the house convention: the entry comes out of `PAPER_LEGS`, the `LEG_SOURCE` provenance block stays (with a RETIRED caveat) so any report naming the key resolves, and the board keeps it behind SHOW ARCHIVED with colour and label intact. **One switch, not two:** the runner hook in `api/runner.py` stays wired and `etf_book_shadow.maybe_nightly_update` now no-ops when the key is absent from `PAPER_LEGS` — registration is the only switch, and re-adding the entry restores the whole path. This is load-bearing because that hook APPENDS Yahoo bars to the frozen daily masters every evening, so a half-retirement would have been invisible (no row is written anywhere a person looks). Two new tests in `tests/test_etf_book_shadow.py` pin the hook being off, the re-enable path, and the surviving provenance; deleting the check makes them fail. `BOOK.md` §10d.
- **2026-09-09 — CORRECTED. This entry originally said main went red because the QQQ 1-minute cache was empty, and speculated the cause was the switch of that feed from yfinance to Webull. The speculation was wrong.** The cause is the one established in the entry above: a runner restart caught `api/cloud_signal`'s writer mid-write, and because `merged.to_csv(path)` truncates before it fills, the cache sat at 0 bytes for over an hour — starving the 1-minute leg, not just the tests. Nothing to do with Webull. What the entry got right is narrow: `HAS_REAL_CACHE` tested `os.path.exists` only, so the skipif sailed past a zero-byte file and both replay tests died inside `pd.read_csv` with `EmptyDataError`, blocking every push in the repo behind a message that named pandas rather than the cache.
- **2026-09-09 (round 47 — CORRECTION to round 46; STUDIES rows 1642-1647, web v73.688).** The ENGU-Q ES leg's 'recency pass' was ten trades: ES 2024-2026 top-10 = 123.6% of net, ex-top-10 −$19,909 / PF 0.862, half the profit from 4 trades; 2010-2023 top-10 = 102.2%, ex-top-10 −$2,656. **Only 3 of 16 years survive removing that year's 3 biggest trades.** NQ crown by contrast keeps +$262,415 / PF 1.302 ex-top-10 — but its own 2024-2026 stretch is tail-driven (top-10 106.3%, one trade $91,152). Validates left running; WF+lockbox cannot detect concentration. **Process fix: concentration test runs per CLAIMED STRETCH, not only whole-window.** `tools/r47_enguq_es_recent_concentration.py`.
- **2026-09-09 — the 10-second NQ feed is now WATCHED (`api/nt_heartbeat.py`, `tests/test_nt_tick_feed.py`).** The blind spot that let 2026-09-09 happen: NinjaTrader was healthy all session (bridge up, all three strategies Realtime, fills.csv fresh, the dead-man's switch green) while its 10-second chart export had been dead since 08:39:40 ET — of that morning's 3,087 exported bars, 3,075 were the chart's historical backfill and only 12 were live prints, the indicator having lost its tick subscription 24 s after the strategies were enabled. NOTHING NOTICED, because every existing watcher asks a different question: nt_recover.ps1 asks about STRATEGY state, the bridge asks whether NinjaTrader is running, and nt_heartbeat asked whether the BRIDGE is still publishing. A chart indicator that stops writing answers yes to all three. Cost is real, not cosmetic: with no live NQ price the QQQ shadow cannot mark an open lot, so an EOD flatten prices the exit at the ENTRY price and writes a fabricated round trip into the forward record. Now `evaluate_tick_feed` (pure, so the real outage is replayed in the tests) runs on the existing 300 s heartbeat timer, publishes a `tick_feed` block on meta/nt_alert, and pages ntfy ONCE per outage — the flag latches so a long outage does not spam and clears itself when bars resume. Watched only 09:30-16:00 ET on session days: NQ trades nearly 24/5 but the harm is concentrated where the shadow mirrors, and a 03:00 page for a feed nobody trades off teaches people to ignore pages. 8/8 tests. NOT a restart: the feed had already self-healed at 11:28 ET and has been continuous since, so there was no fault to restart.
- **2026-09-09 (round 46 — ENGU-Q ES leg vs the recency and cost tests; STUDIES rows 1622-1627, web v73.676).** Recency: PF 1.244 (2010-2023) → **1.585 (2024-2026)** at $30/RT, $65.84 → $357.31 a trade; NQ leg 1.611 → 1.857. Opposite of r43-45's NOISE finding. Cost: $98.48/trade at $30/RT = 3.3x cost (NOISE-on-ES was <2x and was closed). Marks: bigger trades not more (236 vs 1,871), n/DD 2.52 recent vs 5.49 older, 2015/2016 losing years, 2026-to-June flat. **Second ES validate queued at 0.60/RT (KLxmi3KXnSK7n0KV6D1Z)** per the round-42 rule. `tools/r46_enguq_es_recency.py`.
- **2026-09-09 — the cloud signal engine reads Webull bars, yfinance demoted to fallback (`api/cloud_signal.py::_fetch_webull`).** With Nasdaq Basic non-display claimed, QQQ bars now come from the exchange's own consolidated feed instead of a free scrape: newest 1-minute bar arrives about a second behind the print, against yfinance's measured ~38 s median for the newest CLOSED minute. Only the TAIL is fetched (200 bars) because the API caps a request at 1200 while the rolling window wants tens of thousands, so history stays in the on-disk cache and this tops it up — the same shape the yfinance path had. RTH only, matching prepost=False, since the crowned configs are regular-session configs. **The seam was measured, not assumed:** across 200 overlapping 1-minute bars the two sources' closes differ by a median of $0.0000 and a maximum of $0.0206 (0.29 bp), with one bar over a cent — so a cache holding rows from both has no step in it. yfinance still runs when Webull is unavailable, and logs when it fires rather than switching silently. Note the SDK trap again: `MarketData(api)` does not authenticate, `ClientInitializer.initializer()` must be called first or every request is a silent 401.
- **2026-09-09 — the QQQ shadow prices off a REAL Webull quote; the quote path had never worked (`api/qqq_exec.py`).** The owner claimed the free **Nasdaq Basic non-display** tier (Open API Advanced Quotes at webullapp.com, now "Free Authorized" to 09/2027, profile reads Non-Professional Subscriber), and fixing two independent bugs turned it on: (1) **no token** -- `MarketData(api)` does not authenticate; only `ClientInitializer.initializer()` mints the x-access-token, and the SDK runs it inside TradeClient/DataClient, never inside MarketData, so every request went out unauthenticated and came back 401 INVALID_TOKEN, which the function swallowed as "no entitlement". The 403 MARKET_DATA_NOT_SUBSCRIBED seen while spiking was a RED HERRING -- that script built a TradeClient on the same client first. (2) **wrong shape** -- `get_snapshot` returns an HTTP response whose payload is a list of plain dicts, and the code read it with `getattr`, which returns None against a dict; the timestamp field is `last_trade_time` in epoch MILLISECONDS, not any of the three names it looked for. Either bug alone made the path unusable, so shadow fills have ALWAYS been priced off the NQ:QQQ ratio. Verified live: QQQ 715.77, age 1.5s. This removes the ratio dependency AND the dead-10s-feed exposure, since resolve_price consults the quote first and both marking and closing go through it. The price-feed rail added earlier today is therefore RELAXED to fire only when BOTH sources are gone (quote probe cached 60s, only consulted when the NQ feed is already stale). Smoke case 24 now covers all three states: both dead = blocked, NQ back = clear, and quote-alive-with-NQ-dead = trade allowed and priced off the quote. 24/24 PASS.
- **2026-09-09 (round 42 — NOISE ES branch CLOSED; STUDIES rows 1577-1583, web v73.658).** Cost ladder: ES 3/9 cells clear (only at $15/RT); at $25/RT every bar size fails PF (1.20-1.24); NQ 9/9 clear at up to $20.66/RT. Per-trade edge ES $44-57 vs NQ $101-149 — ES pays <2x cost (house rule is 2x), NQ 6-14x. **Validate #344 WEAK** (WF 8/8, PBO 0.675 = likely overfit selection, LB 184 trades PF 1.134). Instrument problem, not config problem. Cross-instrument evidence survives. **Any future ES validate must be queued at >=0.50/RT, not 0.30.** `tools/r42_es_config_cost_ladder.py`.
- **2026-09-09 — live gate on the 10s fix, a feed outage, and the parity rows that were never lost.** The LIVE gate service was restarted onto the bar-END resampler and verified with `GET 127.0.0.1:8392/gate/health`, which reports the git SHA THAT PROCESS loaded (079c7f2 -> 93c06a9) - the only honest check for "pushed" vs "running". Separately the 10s export died twice: both capture paths (the chart indicator writing `C:\EdgeLog\ohlc` and the headless add-on writing `C:\EdgeLog\ohlc_addon`) stop at the SAME bar ~3 minutes after a connect, so a missing chart is never the diagnosis on its own. A restart that RESUMED the NT session did not fix it; the restart that went all the way to the login window and re-authenticated did (feed continuous since). The add-on cannot be switched off by editing `C:\EdgeLog\config.txt` - with no symbols listed it falls back to hardcoded ES+NQ 10s. Finally, restarting NT drops EdgeLogENGUQPAR / EdgeLogORBPAR out of the Control Center grid, which looks like deletion and is not: all six EdgeLog rows keep their DB records and links, so `--add-parity-rows` is a no-op; what is missing is the workspace entry hosting each row on its chart. New `tools/nt_reconfig.py --host-parity-rows` writes those two entries (ENGUQPAR on the NQ 1m chart, ORBPAR on the NQ 5m chart, matched exactly once by its primary series so it cannot mis-bind), NT stopped, XML validated, idempotent. Reachability afterwards is `GET /strategy/check?name=EdgeLogORBPAR`, not `/strategies` - the latter lists each account's ENABLED instances only.
- **2026-09-09 — the PARALLEL RUN starts collecting (`api/cloud_signal.py::cloud_signal_thread`, wired into `api/runner.py`, primary only).** The signal engine now steps through every regular session inside the runner, so QQQ-bar signals accumulate beside the NinjaTrader-mirrored shadow book over identical sessions. That side-by-side record IS the evidence the "drop NinjaTrader entirely" decision needs, and it is worth nothing unless it is collected live rather than replayed after the fact. 30 s cadence rather than the CLI's 20 s: each step may hit yfinance once per timeframe before step()'s cheap no-new-bar short-circuit can skip the engine, and a 1-minute leg cannot gain a bar faster than once a minute. SIGNALS ONLY -- the module imports no broker SDK and has no order path; nothing downstream of signals.csv exists. Verified live for 45 s: all three legs cold-start seeded without emitting, heartbeat written, clean stop. Two days of this beside the shadow book answers whether QQQ bars alone reproduce what the NQ fills produce.
- **2026-09-09 (v73.638) — THE RISK CLAUSE IN EVERY BOOK BAR WAS INERT; audited across all six adoptions, replaced, and the engine now supplies the evidence.** Every book bar this shop has written read *"annualised MAR at least X above the adopted book, at a **whole-run drawdown** within Y percent of it, lockbox at least as large."* A book's whole-run drawdown is ONE stretch of tape, so a candidate leg that took no trades inside that stretch cannot move it at any weight: BOOK runs **#336, #337 and #341 all record $34,329.21 to the cent** while #336/#341 carry three ES contracts #337 does not have at all. **Audit (`tools/book_clause_audit.py`, log `tools/data/book_clause_audit.txt`, csv alongside):** baseline #337's stretch is **2022-04-27..05-24, $34,329** (ENGU-Q 92%, ORB 8%). **#336 vs #337** (TTM adopted) old PASS / **lockbox clause PASS** — LB DD $26,235 vs $33,112, it *improved* the number the weak clause could not see. **#341 vs #336** MISS under both (MAR x1.049 vs the 1.05 bar — the recorded near miss, unchanged). **#342 vs #336** old PASS / **lockbox PASS** (LB DD $26,098 vs $26,235). All three TTM legs traded the incumbent's worst stretch **zero** days, so the drawdown clause could not have failed in any of them. **Weak-edge ETF book #332/#338**: own stretches 2011-05-30..08-16 $73,194 (NQDIP 43%) and 2011-06-15..08-16 $43,818; its r25 bar carried no drawdown-vs-incumbent clause at all, and its stack test is **not** inert — all seven ETF legs trade the r25 champion's 2020 stretch (they are dip-buyers and that stretch is a crash). The stack it MISSED (+15% MAR) misses harder on the lockbox: #332 risk-matched MAR x1.232 at lockbox drawdown **x1.891**, #338 risk-matched x1.334 at **x1.737**. **NASDAQ WF book (B11)** is the exception and the one to re-read: 6 of its 8 legs DO trade the champion's worst stretch (2020-02-25..03-25, $71,773; they add −$52k of the stacked −$123,925), so its **+15% MAR bar was doing real work** — but the stack lifts whole-run drawdown **+73%** and last-12-months drawdown **+104%**, and it **MISSES a lockbox-drawdown clause outright**. **NOTHING IS RETRACTED HERE** — the evidence is put in front of the owner. **REPLACEMENT CLAUSE** (canonical wording in `tools/book_dd_attribution.bar_text()`, doctrine in `BOOK.md` §10): MAR x1.05 + **LOCKBOX drawdown within 5%** + lockbox net >=, with the whole-run drawdown reported as a **check that says out loud when it is inert**. The lockbox drawdown is the right number because it moves with weight (TTM $26,235 → $29,128 from three contracts to six) and is measured on unseen tape. **Engine:** `augur_engine/book.py` now writes `book.worst_stretch`, `book.worst_stretch_lockbox` and `book.inert_legs` on every book result — dates, depth, each leg's dollars and trading days inside the stretch, rows summing to the drawdown to the cent (span is the days strictly AFTER the peak). COMPARE ▸ RUNBOARD's BOOKS table prints the stretch under each book's legs and flags absent legs in yellow. New: `tools/book_dd_attribution.py` (library + CLI `--run N --vs M --new-legs K`), `tools/book_clause_audit.py`, `tests/test_book_worst_stretch.py`. STUDIES block `bookclause`.
- **2026-09-09 — OPEN ITEM found by that audit: two day-stamping rules disagree about a book's drawdown.** The recorded finding put the baseline's worst stretch at **2020-02-21..03-25 / $34,903**; the stored BOOK runs record **2022-04-27..05-24 / $34,329**. Same legs, same params, same master, **net identical to the cent**. `augur_engine/book.py` pools with `np.asarray(index, dtype="datetime64[D]")` and numpy truncates a US/Eastern index **in UTC**, so a 24h leg's trade exiting at/after 20:00 ET (19:00 in winter) is booked on the NEXT day; the TTM driver used the ET calendar day. **227 of the ENGU-Q ETH leg's 1,179 exit days** move between the two rules; day-session legs are unaffected. Neither rule is the CME trade-date convention (18:00 ET roll). **Not changed** — every stored book run is on the engine's rule and moving it would move every recorded book drawdown at once; `tools/book_dd_attribution.leg_daily(..., day_mode="session")` computes the other on demand and section 0 of the audit prints both. The inert-clause finding holds under BOTH rules (the TTM leg traded the stretch zero times either way). **Owner call.**
- **2026-09-09 — PRICE-FEED RAIL: the QQQ shadow never opens a lot it cannot mark (`api/qqq_exec.py::_check_px_feed`).** Found live on day 3 of the trial. NinjaTrader was perfectly healthy (bridge up, all three strategies Realtime, fills.csv fresh) while its 10-second NQ chart export died 40 seconds after the strategies were enabled at 08:39 ET and stayed dead all session -- of that day's 3,087 exported bars, 3,075 were the chart's historical backfill and only 12 were live. The existing `feed_stale` rail watches the FILL feed and says nothing about the PRICE feed, and the two die independently. With no live NQ price `_latest_nq_px` correctly returns None, but `_close_all` then falls back to `lot["nq_entry_px"]`, so an EOD flatten would have written an exit AT THE ENTRY PRICE: a fabricated round trip with a plausible P&L that fails NT parity and poisons the readiness evidence the go-live decision rests on -- the same 2026-09-03 corruption v73.469 fixed, reached by a different road. Now a dead price feed BLOCKS new entries (exits are deliberately still allowed, so an open lot always gets its chance to close); the signal is recorded FIRED + REFUSED with a `px_feed_down` event, and `px_feed_stale` publishes to the tab. A refused signal is explainable evidence; a mispriced trade is corrupt evidence, which is worse than none. `tools/qqq_exec_smoke.py` case 24 covers both directions (blocked while dead, clears when the price returns); the harness also had to be given a live price stub, which revealed that every case in that file had been silently exercising the DEGRADED marking path. 24/24 PASS. NOT FIXED HERE: the dead chart export itself needs NinjaTrader restarted, which is the owner's call.
- **2026-09-09 — free market data IS fast enough for a 1-minute loop, measured (`tools/qqq_feed_latency_probe.py`).** The cloud plan rests on running the crowns off FREE data, because Webull's OpenAPI answers 403 MARKET_DATA_NOT_SUBSCRIBED for BOTH stock and futures quotes on the owner's keys. Live regular-hours probe of yfinance QQQ 1m: newest CLOSED bar **median 36 s / p90 58 s** old, call latency 0.41 s median / 1.16 s max, 0 errors in 21 samples -> PASS against the pre-registered p90 <= 90 s bar. Note yfinance returns the still-FORMING bar (raw age reads negative); a live consumer must drop that last row, and the tool's `--summarise` does the +60 s conversion so the column and the verdict cannot drift apart. The owner's old "1-2 min delay" objection was about clicking a browser paper account, not about the data. Yahoo's NQ=F is ~10 min delayed and stays unusable for signals, so this verdict covers QQQ SHARES only. Same probe caught the NT 10-second NQ feed sitting ~96 min stale (see PAPER_TRADING notes).
- **2026-09-09 — `list_masters()` no longer fails a checkout that has no master registry (`augur_engine/data.py`).** `optimizer_history.db` is untracked, so every git WORKTREE starts without one and `sqlite3.connect()` silently creates an EMPTY database whose first query raises `no such table: csv_files`. `tests/test_etf_book_shadow.py` already had the right intent — `find_master(...) is None -> pytest.skip("not registered in this checkout")` — but the bare `DatabaseError` escaped before the guard could run, so those 6 tests HARD FAILED in every worktree, failing the pre-push engine gate and blocking `tools/wt.py ship` for every session (hit while shipping the cloud signal engine). A missing table now returns `[]`; any other database error still raises, and a checkout WITH a registry is completely unaffected. Suite in a bare worktree: 1193 passed, 93 skipped, 0 failed.
- **2026-09-09 — cloud SIGNAL ENGINE (`api/cloud_signal.py`, `tests/test_cloud_signal.py`).** Runs the three current crowns (ORB_R6 #314, NOISE_SBS_V90 #243, ENGUQ_335) directly on QQQ RTH bars and emits discrete idempotent ENTRY/EXIT signals to `<EDGELOG_HOME>/cloud_signal/signals.csv` — the forward half of what `tools/qqq_paper.py` does as a blotter, and the piece a future Webull execution adapter would consume. NO ORDER CODE: no broker SDK is imported anywhere in the module. Portable paths via `EDGELOG_HOME` (defaults to the existing `C:\EdgeLog` cache on this PC, `~/edgelog` on the cloud box). `--replay DAY` re-runs a cached session bar-by-bar, `--once`/`--loop` run live, heartbeat file for the watchdog. **Two defects found and fixed by replaying real data, both of which would have fired live orders:** (1) COLD START — the engine recomputes each leg's whole rolling window, so the first call discovered every trade in the last 60 sessions and emitted them as fresh ENTRYs (22 for ORB alone); a first call now absorbs the history silently and writes one non-actionable SEED row (same rule api/qqq_exec.py needed for NT fills in v73.459). (2) STALE ENTRIES — trades at the rolling window's LEFT EDGE are not identity-stable (ORB_3_6's volume-pace reference is a 20-bar nanmean that is an empty slice at index 0), so old trades shift entry price by a hair, get a new key and re-fire: a 2026-09-04 replay emitted ENTRY events dated **2026-07-01**. Entries outside today's session are now recorded silently and counted in `stale_skipped` (9 suppressed on ORB across two replayed days); their exits are suppressed with them, while exits of trades whose ENTRY did fire still emit on a later day. Clean two-day replay: 09-04 = 3 SEED + 6 real signals, 09-08 = 2 EXITs, rerun = 0 new events. NT comparison for 09-08: NinjaTrader produced ZERO strategy fills that day (it was down until 09:43; the only fill is the owner's manual MES trade) while the QQQ-bar engine still signalled — the concrete case for taking NT out of the loop. KNOWN LIMITATION, flagged loudly in the module docstring: ENGUQ_335 is an ETH (24h futures) config and QQQ has no overnight tape, so its `regime_len` block means ~3.6 calendar days on the tape it was validated on but 10 SESSIONS here, and its absolute $0.50 min-risk / 0.25 ATR floors were calibrated for NQ's price level, not a $700 share — that leg's signals are exploratory, not evidence-backed, until an RTH re-validation. ALSO: `tools/qqq_paper.py`'s ORB leg moved from #234 to the current #314 crown (dict key `ORB_234` kept because index.html hardcodes it; now ungated, matching api/paper.py's own ORB_R6 leg) — its MODEL blotter therefore mixes pre- and post-swap rows with no config marker; the owner's real forward record is the SHADOW book, not this one.
- **2026-09-09 (round 41 — the CORRECTION to rounds 37/38; STUDIES rows 1445-1453, web v73.623).** **(A) 2 minutes is nobody's best bar.** Bar ladder 1/2/3/5/10m on ONE source tape (1m RTH resampled in-file, gated against the registered 5m master to 0.11% on net), at 0.533 AND 0.783. Net-over-drawdown at 0.783: crown geometry **10m 23.6 / 3m 23.4** / 2m 19.4 / 5m 16.1 / 1m 7.4; #334 champion 3m 10.9 / 2m 10.6. Rounds 37/38 ranked on R/YR, which is EV-R x trades-per-year and therefore rises MECHANICALLY when a shorter bar chops one edge into more trades. **(B) The 2m cells are the 5m crown re-expressed, not a second edge:** #334 champion vs #243 crown = 81% shared trade days, **98% same direction**, daily corr 0.811 (0.909 shared), and **−$93,445 earned on the days the crown is flat**; the cost-robust corner is 92% / 98% / 0.711 with only $15,177 (6%) away from the crown. Pooled gains (23.65 vs 18.17) are averaging, not diversification. **DECISION: no 2m leg to paper; nothing moves.** **(C) The one good result is a GEOMETRY:** the r38 cost-robust corner clears the house bar in ALL TEN ladder cells (5 bars x 2 costs) — a plateau across the bar dimension; on the crown's own 5m bar n=1,956 / PF **1.563** (crown 1.418) / DD $12,737 (crown $18,425) / 8-of-8 / $104 a trade → a REPLACEMENT candidate for the crown geometry, never an addition. **(D) METHOD BUG, fixed in two files:** `pd.concat` on date-indexed daily series returns the union UNSORTED, so a pooled `cumsum` walks the calendar out of order — caught by the bound that a sum's DD cannot exceed the sum of its parts' (read $222,772 against a $31,517 bound; sorted $23,899). `tools/gapgo_vs_orb_overlap.py` shared the bug (10.82 unsorted vs 10.63 sorted). Both now sort and assert. Harness `tools/r41_bar_ladder_overlap.py`. Full doc: `NOISE.md` round 41.
- **2026-09-09 (73.622) — 10s bar-END stamp fix in every consumer.** The NinjaTrader 10s export stamps rows at the bar END; `api/paper.py::_resample` now reads it that way by default (`stamp="end"`, bucket on `time-1`), so the LIVE gate bouncer (`api/gate_live.py`), the candle window (`api/bars.py`, which also picks the 10s file by instrument now) and the paper tail rebuild the masters' bars: vs the Databento 5m masters since July, NQ open mismatches 3,307→136 of 3,659, ES 1,883→19 of 3,653 (`tools/diag_10s_stamp.py`, unit test `tests/test_resample_stamp.py`). `tools/backfill_1m_from_10s.py` had the same shift: the NQ 1m `nt_noadj_eth` master it extended is written shifted (42,055 backfill rows by 10 s; the 5,670 rows imported from NT's own 1m export by 60 s — NT stamps that at bar end too) and disagrees with Databento on 11,611 of 12,762 overlapping opens. Aggregator fixed, master NOT rewritten (owner call; nothing reads it — `find_master` prefers the Databento file). Running bouncer (pid started 05:02) keeps the old code until `C:\EdgeLog\_gate_server.bat` is restarted. Two worktree-only test landmines surfaced by the pre-push engine gate and fixed in the same push: `tools/queue_guard.py` inserts the shared desktop checkout at `sys.path[0]` on import, so any test importing it makes every LATER `import api.x` resolve to the OTHER checkout (this suite was silently testing the shipped `_resample`) — `tests/test_resample_stamp.py` now pins its own tree; and `tests/test_etf_book_shadow.py` called `find_master` outside its skip guard, which RAISES (not returns None) in a worktree because sqlite creates an empty optimizer_history.db on connect — it now skips, and still passes in the desktop checkout that has the registry.
- **2026-09-09 (round 40 — NOISE ES bar-size travel + cross-instrument OOS; STUDIES rows 1422-1429, web v73.617).** ES 5m and ES 15m searches converged on the SAME 15-knob leader; it clears on ES at 5m/15m/30m (n/DD 10.8/13.2/8.3) and fails at 60m (top-10 67%). Run on NQ (never seen during selection) it clears at all four bar sizes (PF 1.43-1.50, n/DD 14-20, top-10 24-31%) and TIES the crown card on the crown window (n/DD 19.6 vs 18.3, 8-of-8 vs 7-of-8, less net). **Live-leg caution: in the last 12 months both configs are tail-driven (top-10 214%/176%, ex-top-10 negative).** Harness lesson: read params from the search CSV, not a truncated console line. `tools/r40_noise_bar_travel.py`, `tools/r40b_es_selected_vs_crown.py`.
- **2026-09-09 (ENGU-Q R4/R5 and the frontier books — FOUR JOBS QUEUED).** `tools/enguq_search_r5.py` walked the five settings this campaign never touched; only the **entry limit depth** improves the crown (0.85 ATR: MAR 0.92→1.08, net +0.7%, 2022 $7,340→$17,489, tail unchanged) → **ENGUQ_1M_ETH_R4_1_0.py**, job 4Oy6lWgZ. It also found a SECOND dead knob: `er_len` has no power because `er_th`=0 switches its gate off, so with `buf_atr` that is two of fourteen knobs a full-discovery validate searches for nothing. `tools/r4_plus_cap.py` then asked whether the deeper limit and the hold cap stack — **they do**: limit 0.85 + cap 9,660 gives **MAR 1.16, top-10 43.0%, index correlation +0.27, 2018 +$13,022, 2022 +$24,796, 151 held-out trades, longest hold 15 days**, 2 of 16 cells clearing and they are neighbours. **This is the FIRST ENGU-Q config to PASS the enforced tail bar** (guard: PASS/PASS, top-10 45%, corr +0.273, reload 152 vs continuous 151); its held-out year beats the crown (151 tr / $99,997 / R-YR 66.8 vs 118 / $88,380 / 57.5) for 7.5% of net → **ENGUQ_1M_ETH_R5_1_0.py**, job CtGFgEBu. Parity exact against both the crown and the R3 parent. **BOOKS:** `tools/frontier_repair.py` — the NOISE R/YR leg goes NEGATIVE under proportional treatment (−$6,317), so the pair was repaired with ORB #234 (pooled MAR 1.38→1.69, index corr +0.04, job LUxH9euN). **Then `tools/frontier_trio.py` overturned that narrative:** the incumbent trio CARRYING that leg has the best pooled MAR measured (1.84) — a leg can be fragile alone and still earn a book slot, because a book wants uncorrelated P&L, not a standalone edge. The **QUAD** (that trio + ORB) was queued instead (job y0Yci2ca): net $1,439,831, MAR 1.80, top-10 31.3%, **index correlation −0.11**, 2018 +$89,996, 2022 +$218,051 — +35% net over #324 for 2% less MAR and a deeper drawdown, stated as a trade-off.
- **2026-09-09 (tail-adjusted board read — `tools/tail_adjusted_board.py`).** Every crowned leg re-scored on EV R / R-YR after deleting its biggest winners. **Tail dependence is universal: all five legs lose 40-51% of EV R to ten trades** (ENGU-Q crown 51%, capped 44%, NOISE R/YR frontier 42%, NOISE crown 40%, ORB #234 43%) — across three families and both session types, so the owner's challenge applies in degree to the whole board, not just ENGU-Q. The fixed-ten EV R ranking is **unchanged**; on R-YR the only swap is **the capped ENGU-Q overtaking the live crown (31.8 vs 29.7)**, the first support for the hold cap not derived from the concentration reads themselves. **THE IMPORTANT CORRECTION: the fixed-ten rule flatters high-frequency legs** — ten trades is 0.55% of the crown's 1,831 but 0.18% of the frontier's 5,548. Under equal treatment (top 0.5% of each leg's OWN trades) **NOISE_1_2_RYR collapses from EV R 0.279 to 0.004** (28 of 5,548 removed) and falls from third to LAST, behind ORB; everything else barely moves (crown 0.263, capped 0.173, NOISE crown 0.089, ORB 0.078). That leg passed the existing fixed-ten concentration check (top-10 43%) only because it trades so often — the check's fixed count cannot see the shape at that sample size. **Use the proportional column for any concentration read on a high-frequency leg.** Board read, nothing queued.
- **2026-09-09 (horizon mixing CLOSED — `tools/r3_horizon_weights.py`).** The 1:1 two-horizon book tied, so the whole weight curve was walked (capped-leg weight 0.0 → 1.0). **MAR falls monotonically — 0.97 / 0.97 / 0.96 / 0.96 / 0.95 / 0.94 / 0.93 / 0.93 / 0.87 — so no mix comes near the +5% the bar required, and nothing is queued.** All weights are 17/17 on positive years; every interior weight shares the same $38,687 drawdown (one episode dominates the curve, another reason not to read small MAR gaps as signal). **The one thing worth keeping is a PARETO point, not a win: at 20% capped weight MAR is 0.97 — identical to the uncapped crown — while top-10 concentration falls 55.6% → 46.8% and index correlation 0.48 → 0.47.** Free tail reduction, no edge improvement; the bar deliberately did not reward it. Practical shape is 4 uncapped contracts to 1 capped, so it needs size to express. Owner call about what the book is FOR; it does not promote itself. Horizon mixing does not need re-opening as a route to risk-adjusted return.
- **2026-09-09 (two horizons of the same edge — NEAR MISS, nothing queued — `tools/r3_two_horizon_book.py`).** The uncapped crown and the hold-capped crown are one entry with two exit horizons and fail in different places, so they were pooled 1:1 as a book. **4 of 5 pre-registered bars pass and the one that decides fails: pooled MAR 0.95 vs the better leg's 0.97.** Everything else is good — pooled net $1,179,039, DD $77,374, **top-10 36.2% (the lowest measured anywhere on this family**, vs 43.8% capped / 55.6% uncapped), index correlation +0.45, 2018 +$24,111, 2022 +$7,966, 17/17 positive years, and the legs share only **+0.41** of their daily P&L so the second contract is NOT leverage. But net doubles and so does drawdown ($39,200 → $77,374), so it buys size and a smoother profit distribution, not edge per unit of risk. Bar 1 required BEATING the better leg exactly so a tie could not be talked into a promotion — nothing queued. If a future session wants this book the honest argument is concentration, not MAR. **BUG WORTH KEEPING:** the first run pooled with `sum(Series)`, which NaNs every day only one leg traded and then collapses those to zero — it reported net $374,374 (less than either leg alone, impossible) with a convincing all-FAIL verdict. Check pooled net == sum of leg nets before reading anything off a pooled series.
- **2026-09-09 (the hold cap is a MECHANISM on NQ, plus a dead knob — `tools/r3_cap_generality.py`).** 19 entry variants (trendline lookback, trend filter, breakout buffer, regime filter, efficiency threshold, decisiveness), each run capped and uncapped, scoring the DIFFERENCE the cap makes. **All four pre-registered bars clear: concentration falls in 95% (bar 80%), index correlation falls in 89% (bar 70%), median MAR cost −5.5% (bar −15%), held-out sample rises in 100% (bar 70%).** So the cap is not fitted to the crown's entry — which sits alongside, not against, the ES finding: general across entries on NQ, worse than useless on ES. **`buf_atr` IS A DEAD KNOB**: 0.2 / 0.4 / 0.5 give byte-identical results because the entry gates on `buf_atr * ATR` and then on `(close − trendline)/ATR >= min_brk`, and with min_brk 1.6 against a 0.0-1.0 buf_atr fence the second gate always dominates — buf_atr can only bind if a search drives min_brk below 1.0. Any historical "plateau across buf_atr" in this family is illusory breadth, and full-discovery validates are spending a search dimension on it; narrowing the knob is an owner call, not done here. **The efficiency-ratio gate at 0.15 is the best correlation reducer measured (+0.19 uncapped vs the crown's +0.51) and is still NOT a candidate** — absolute reads are weak (n 1,064, $396,100, MAR 0.40, top-10 70.3%, 77 held-out; capped MAR 0.53 / 61.3% / 90) and er_th 0.25 is an outright artifact at top-10 100.7%. Recorded so it is not re-discovered and mistaken for a lead. **Nothing new queued: nothing cleared the bar.**
- **2026-09-09 (the sweep leader DIES on the travel test — `tools/r3_es_travel.py`, `tools/r3_scalefree_halves.py`).** The cap-9,660 / trail-2.0 / breakeven-1.5 leader that beat shipped R3 on every NQ read is **DROPPED**. Taken unchanged to ES 1m 24h (0.40 / $50, nothing re-fitted) it is WORSE than R3 on three of four reads — PF 1.183 vs 1.215, MAR 0.33 vs 0.34, top-10 72% vs 65% — better only on correlation (+0.34 vs +0.46). The rule was written into the driver before the run: an advantage that reverses where nothing was fitted is NQ curve fitting. **Two findings that outlive it:** (1) the HOLD CAP itself does not travel — on ES the uncapped R2 beats both capped variants (PF 1.360, MAR 0.43) and is the only one of the three positive in 2022, so an ES leg must not inherit the cap without its own evidence; (2) the tail bar FAILS on ES for all three (top-10 65-72%, both capped configs negative in 2022) — this family is materially more tail-dependent on ES than on NQ, a caution for the NQ+ES book line. **Also a correction:** the price-neutral test (every trade as a percent of its own entry price; mean entry 3,870 first half vs 14,408 second) shows the ~10x dollar gap between halves is 2.0-2.6x on per-trade expectancy and only 1.18-1.24x on profit factor — so `r3_leader_stress.py`'s "about twice as good" holds for expectancy but overstates profit factor, where it is about a quarter. No three-year block is unprofitable for any config (weakest 2013-2015, PF% 1.16-1.30); what changed after 2018 is the win rate (leader 29.8% → 35.3%).
- **2026-09-09 (buying back what the hold cap cost — `tools/r3_buyback_sweep.py`, `tools/r3_leader_stress.py`).** 54 cells around the shipped R3, moving the three knobs that trade the same thing the cap does (hold cap, trail, breakeven), each judged on the owner's tail bar plus MAR and held-out sample, all pre-registered. **20 of 54 clear every bar** (a plateau, not a corner) and the grid reproduces shipped R3 to the dollar. **LEADER = cap 9,660 / trail 2.0 / breakeven 1.5: n 2,992, net $588,793, PF 1.509, MAR 1.04, top-10 39.9%, corr +0.33, 2018 +$19,275, 2022 +$30,768, 172 held-out trades, longest hold 15 days** — beats shipped R3 (MAR 0.87 / 43.8% / +0.38 / 155) on every read; `queue_guard --tail-enforce` confirms PASS independently with reload and continuous held-out counts both 172. Cost stress 0.533→1.033: MAR 1.04→0.97 (−7%), still ahead of R3 and R2 at every cost, trade count flat. **PERIOD SPLIT is the caveat and it hits all three configs**: cut at 2018-06-30 the leader reads PF 1.252 / MAR 0.74 first half vs 1.568 / 1.89 second (R3 1.278/0.81 vs 1.560/1.57; R2 1.393/0.81 vs 1.788/1.65). The ~10x dollar gap between halves is mostly the index level (2,000 vs 20,000), but PF and MAR are scale-free and still say the edge was about twice as good after 2018 — a regime caveat for the card, NOT the beta problem again (the second half contains 2022). Also documented: act_R is inert when breakeven_R is 1.5, and breakeven 2.0 vs 2.5 is invisible once the trail has lifted the stop — identical grid rows are that degeneracy, verified against the exit block. Nothing crowned; the running full-discovery validate searches this same fenced space and decides.
- **2026-09-09 (the concentration rule, wired into the QUEUE GATE — `tools/queue_guard.py --tail` / `--tail-enforce`).** The tail / beta reads are now available where jobs are actually stopped, not just in the standalone checker. `--tail` prints them (shared implementation, `concentration_check.beta_block`, imported lazily because that module imports `resolve_params` from the guard); `--tail-enforce` makes them a bar — top-10 share < 60%, non-negative in EVERY benchmark down year, yearly correlation with the instrument < 0.40 — and a breach returns the new verdict **BETA** with **exit code 1**, so any queue script that already checks the exit code refuses to fire the job with no further change. Threaded through `--book-run` too (a BETA leg makes the book's worst exit 1). **OPT-IN on purpose**, for the same reason concentration is only ever a warning here: the program's own deployed legs fail it. Verified on the full window (2010-06-07..2026-06-30, split 2025-06-30): **R3 (crown + 8,280-bar hold cap) PASS** — top-10 44%, corr +0.38, down years +$20,491, 17/17 positive years, longest hold 13 days; **R2 (the live crown) → BETA** on correlation alone (+0.51), top-10 51%, down years +$19,732, longest hold 142 days. The default path is unchanged and re-verified: R2 with no flag still prints VERDICT PASS and exits 0.
- **2026-09-09 (the concentration rule, made enforceable — `tools/concentration_check.py`).** The owner's challenge ("those [metrics] are only bc of the fat tail … it was only working bc [the index] was going up … would need to make sure that concentration rule gets adhered to") is now a check anyone can run, not a one-off audit. Every run of the pre-queue gate additionally prints, off the SAME backtest: yearly net beside the instrument's own yearly return, the correlation of those two series, the benchmark's DOWN years called out separately, positive years with and without each year's three biggest trades, and the longest single hold. **Reported always; enforced only with `--enforce`** — top-10 share < 60%, non-negative in every benchmark down year, yearly correlation < 0.40 — because this program's own deployed legs are fat-tailed and working, so a default bar would fail them (same reasoning as queue_guard.py's header). On its window (2010-06-07..2025-06-29): **#335's search champion top-10 82% / corr +0.77 / down years −$54,250 FAIL; #309 53% / +0.59 / +$8,905 FAIL; R2 (the live crown) 51% / +0.51 / +$19,732 FAIL on correlation alone; R3 (crown + 8,280-bar hold cap) 44% / +0.39 / +$20,491 PASS**, longest hold 142 days → 13. **Also fixes THE {} TRAP in this file** — it passed the caller's params straight through, so `{}` ran the plugin's inherited signature anchor instead of its DEFAULT_PARAMS (on R3 that meant grading 2,655 trades / $324,648 / top-10 79% and condemning a configuration it never ran); it now resolves through `queue_guard.resolve_params()` and prints the resolved dict above the verdict.
- **2026-09-08 (BOOK #339 ENGU-Q NQ+ES; STUDIES rows 1416-1421, web v73.613).** Pre-LB book n/DD 14.9 vs NQ alone 13.3 (+12%), PF 1.53, 8/8 slices = bar cleared; LB +$137,136 / PF 1.70 / DD $69,144 vs NQ alone +$87,790 / DD $41,889; **ES leg alone LB +$17,496 / PF 1.27 / DD $33,074** (positive, drawdown-heavy). Candidate; single-leg ES validate = formal grade.
- **2026-09-08 (round 39 — build on the ES branch; STUDIES rows 1409-1415, web v73.611).** NOISE_1_0 searched on ES 5m RTH: 41/400 pass, leader PF 1.285 / MAR 10.8 / 7-of-8 / top-10 35% / plateau 26/28 → full-space ES validate queued (job 4Xic3kiQspP2CMiUdhtG, #243 window). ENGU-Q ES plateau above defaults (trail 3.0 PF 1.60 / n/DD 14.8) → NQ+ES BOOK queued (VgyMFCyNxjPvfTGcFVOt). GAPGO regime gates: none explain the LB loss, lead closed. `tools/queue_noise_es_validate.py`, `tools/queue_enguq_nqes_book.py`, `tools/r39_gapgo_regime.py`.
- **2026-09-08 (round 38 — run #334 PASSES, the cost question, the band is the trigger; STUDIES rows 1400-1408, web v73.610).** **Run #334 = `NOISE_1_0.py` full space on NQ 2m RTH (2010-06-07..2026-07-16, 8 folds, 17-mo LB): PASS 6/6, WF 7/8 (wfe 2.65), PBO 0.46, 7,885 trades, Sharpe 1.26; LB 453 tr / +$59,451 / PF 1.28 / DD $19,204 — beats #243 (+$40,648 / 1.19) and #305 (+$24,553 / 1.12) on the same market days (spent LB, confirmatory).** Champion (bands 0.5/1.0, VWAP exit, fixed stop 3.0, afternoon block) on the common window: n 7,427 / $335,478 / PF 1.315 / MAR 12.2 / R/YR 104 / hold 8 min; cost-fragile (MAR 10.7 at 0.783). Cost: 0.533 pts = $10.66 = ~2 ticks + commissions; the r37 fixed-target cells fail at zero cost too (best PF 1.11). All 74 gate-passing 2m cells re-scored at 0.533/0.783/1.033 (`tools/r38_noise2m_cost_stress.py`): 21 / 16 survive; the R/YR record (row 1321) drops MAR 19.6 → 11.4 → 5.4, the crown-#243 geometry holds 24.8 → 19.8 → 11.0, and the cost-robust corner (row 1403: band exit, ATR stop 0.75, confirm 3, afternoon block) holds 18.5 → 16.2 → 14.2 with 7/8 at every cost, $64/trade. `tools/r38_scalp2m_triage.py`: round-37's four triggers on 2m under NOISE's VWAP exit = 0/28 — the band is the trigger. 1m validate (job RboN8x79sMiYCBgbOySp) still running. Full doc: `NOISE.md` round 38.
- **2026-09-08 — cloud provisioning bundle (`deploy/cloud/`).** New: `README.md` (owner runbook — create a free Oracle Cloud Always-Free Ampere A1 VM, ssh in, one-command install, copy secrets from the PC, start/check/update/stop, what-runs-where table), `install.sh` (idempotent Ubuntu 24.04 ARM installer: python3.12 venv, `deploy/cloud/requirements-cloud.txt`, systemd units, safe to re-run), `edgelog-runner.service` (Restart=always) + `edgelog-healthcheck.service`/`.timer` (every 5 min, restarts the runner and pages ntfy on a 10-min-stale log), `check.sh` (status/log/disk/mem/secrets probe). Runs `api.runner` 24/7 with no NinjaTrader and no Windows PC in the loop — NT/live futures execution stays on the PC. Portability inventory only, not fixed: 26 hardcoded `C:\EdgeLog\...` path lines across 11 files in `api/` (9 already read an env override first, listed in the README table); `augur_engine/*.py` has zero hardcodes — `paths.py` is already Linux-portable (repo-root-relative via `__file__`), which is why the job-queue runner itself works on the cloud box today even though several Windows-PC side duties (NT-bridge readers, the QQQ shadow adapter's 10s feed) don't yet. No web VERSION bump — docs+scripts only, `index.html` untouched.
- **2026-09-08 (73.604) — NinjaTrader follows the ENGU-Q crown.** RegimeLen dll deployed (NT stopped, dll swapped, unattended recovery), `EdgeLogENGUQ1m` set to the R2 knobs through the bridge (check ok, Realtime). Parity of the port's never-before-live limit-entry / ER / regime paths = the nightly reconcile against `ENGUQ_335` from 09-09. Also: keep-aware fleet restart, `queue_guard --book-run`, runner ASCII startup line, Webull SDK log rotation silenced.
- **2026-09-08 (round 38 — scalpers part C; STUDIES rows 1375-1381, web v73.603).** Sweep-reclaim, chop-fade, volume ignition, 5-bar box break on NQ 1m RTH with FIXED (target x R, time stop) and RIDE (BE 1R, to close) exits, at 0.533 and 0.783/RT: **0/20**, every cell negative at house cost (fixed cells ≈ flat gross on 11k-43k trades = the round trip is the result; ride cells PF 0.87-0.95). Reversal/reversion dead at 1m too. Week: 0/59 short-hold cells across two sessions; NOISE 2m = the only paying short side. `tools/r38_scalpers.py`.
- **2026-09-08 (round 37d — ENGU-Q ES leg correlation).** ES vs NQ ENGU-Q R2 legs: daily corr 0.20 / monthly 0.21 / 685 shared entry days; pooled 1:1 n/DD 16.1 vs 13.2 (NQ) and 7.5 (ES, daily-aggregated) → the ES branch is a return diversifier for the ENGU-Q family. `tools/r37d_es_nq_corr.py`. ES validate GIrlgbDJ1umq12NrnfY8 in its walk-forward stage.
- **2026-09-08 (round 37 — ES branch triage; STUDIES rows 1367-1374, web v73.599).** The three crowned NQ files run unchanged on ES (`tools/r37_es_branch.py`): ORB dead (PF 1.06, 174% top-10), NOISE near miss (PF 1.236, 5/8), **ENGU-Q R2 crown clears the bar on ES 1m ETH at NQ defaults: n=2013 / $208,644 / PF 1.367 / DD $19,396 / n/DD 10.76 / 7-of-8; top-10 69%; survives 0.60 pts/RT; plateau 27/27**. Validate queued (job GIrlgbDJ1umq12NrnfY8, window pinned to #335, LB 12m). ES-vs-NQ leg correlation not yet measured.
- **2026-09-08 (73.594) — ENGU-Q CROWN → run #335 (R2).** The R2 sibling of #309 (breakeven 2.0 R, stop 1.0 ATR, logic untouched) validated PASS (6/6, WF 8/8, WFE 1.41, DSR 0.997, plateau 24/24, PBO 0.385, lockbox held) and the owner's standing instruction fired: paper leg `ENGUQ_335` on both boards, `ENGUQ_309` = matched control. Honest note recorded in `ENGUQ.md`: the validate's own best cell is a different configuration with a weaker held-out year, so the leg trades the R2 defaults the owner compared. NinjaTrader unchanged.
- **2026-09-08 (round 37 — the SCALP hunt; STUDIES rows 1315-1336, web v73.589).** Owner: beat the crowns from the SHORTER side. **Part B, five never-traded short-hold mechanisms on NQ 1m, 39 pre-registered cells (micro opening range, open drive, prior-day high/low break, range burst, VWAP cross; each with 1R / 2R / ride exits): 0 pass.** Every fixed-target cell loses or nets nothing (a 1R target on a 1m range cannot pay 2x cost); only ride-to-close cells earn (best MAR 5.1, holds 100+ min, top-10 71-376%) — not scalps. **Part A, the NOISE band on shorter bars: the bar size is the lever.** #243's config untouched on 2m = n 6,431 / PF 1.338 / DD $12,873 / MAR 24.8 / R/YR 96.9 / median hold 12 min (5m: 18.2 / 72.9 / 40 min); on 1m R/YR 113 but 5/8 slices and $29/trade. `tools/ryr_search.py` on `NOISE_1_0.py`'s own ranges, 2m (300 cfgs, 74 pass): **leader n=5,340 / $213,549 / PF 1.477 / DD $10,917 / MAR 19.6 / EV R 0.40 / R/YR 140.6 (library record; prior 102.6) / 6-of-8 / median hold 4 MIN / $40 a trade**; plateau 30/30 PF>=1.25, 27/30 keep half its R/YR; top-10 34%, ex-top-10 +$141,865 PF 1.32; queue guard PASS; daytype-OFF neighbour better (R/YR 162, MAR 23.8, 7/8). 1m (200 cfgs, 38 pass) ceiling R/YR 86 — not queued. **Queued: NOISE_1_0.py FULL space on the NQ 2m master, job `qsSDwagxJsahDSmAwx1r`** (2010-06-07..2026-07-16, 8 folds, 17-mo lockbox, spent-lockbox caveat on the card). Harnesses `tools/r37_scalp_triage.py`, `tools/queue_noise_shortbar_validates.py`; results `tools/r37_results/`. Full doc: `NOISE.md` round 37.
- **2026-09-08 (GAPGO family validates #330/#329 — FAIL on the lockbox; STUDIES rows 1310-1313, web v73.583).** Both seeds pass 6/6 gates on the selection window (#330 WF 8/8 wfe 1.77 PBO 0.27; #329 WF 7/8 wfe 2.39 PBO 0.44; plateaus HIGH GROUND; guard PASS, top-10 37%/44%) and both lose the sealed year 2025-08-13..2026-08-13: −$39,179 / PF 0.77 and −$15,923 / PF 0.90. June–July 2026 = median gap ~0.5 ATR vs 0.28 norm, every gap bucket lost, Databento-clean data; ORB crown +$88,943 in the same year → the gap/travel READS broke, not the opening-momentum factor. Family NOT validated, not handed over. `tools/gapgo_lockbox_year.py`.
- **2026-09-08 (rounds 35-36 — GAPGO becomes a FAMILY; STUDIES rows 1300-1309, web v73.579).** STREAK and FAILED FILL dead (17 cells). Hand-off controls: the gap direction is NOT the prior-day candle (PF 1.10, 135% top-10); ES transfer = same sign, quarter of the edge (PF 1.20, 72% top-10). **GAPGO TRAVEL 1.0** (`augur_strategies/GAPGO_TRAVEL_1_0.py`: at 10:00 |close−open| ≥ 0.3 ATR20 → continuation, stop at open) clears triage (n=1050 / $146,387 / PF 1.345 / DD $18,115 / n/DD 8.08 / 6-of-8; top-10 54%) and is the family's second trigger: 26% shared days with GAPGO, corr 0.24, +$157k on non-GAPGO days, pooled n/DD 9.79 vs 9.06/8.08. Overnight-range position = third read, 88% top-10, not adopted. Both validates queued (8 folds, LB 12m, ORB-crown window). Harnesses `tools/r35_family_seeds4.py`, `r36_family_seeds5.py`, `r36b_travel_vs_gapgo.py`.
- **2026-09-08 (rounds 32-34 — the NEW-FAMILY hunt; STUDIES rows 1288-1299, web v73.577).** Seven never-traded mechanisms pre-registered with `tools/concentration_check.py` logic in the harness: RELEASE (pre-event range break), VALUE AREA, WEEKLY-OR, VOLBAR, OVNGO/GAPGO, LEAD-LAG (ES→NQ), RETEST. **Six dead, 55 cells** (WEEKLY-OR is the instructive one: PF 1.21 on 1,093 trades but top-10 share 125%). **GAPGO 1.0 clears the house bar on triage** (`augur_strategies/GAPGO_1_0.py`: n=2007 / $151,024 / PF 1.341 / DD $16,672 / n/DD 9.06 / 8-of-8; parity exact; controls prove the gap DIRECTION is the edge — plain 5m ORB both sides PF 1.10). Marks: top-10 50% (ex-top-10 +$74,781 / PF 1.17); 63% of trade days are ORB-crown days, daily corr 0.19, ORB+GAPGO 1:1 n/DD 10.03 vs 10.32 alone → same opening-momentum factor, new trigger. Validate queued (8 folds, LB 12m, ORB-crown window). New family rail GAPGO n16. Harnesses `tools/r33_family_seeds2.py`, `tools/r33b_ovngo_controls.py`, `tools/r34_family_seeds3.py`, `tools/gapgo_vs_orb_overlap.py`.
- **2026-09-08 (v73.575) — runner read-meter counts the Firestore one-read-minimum on empty queries; commands-thread cleanup.** The `[reads]` meter added in v73.561 (memory `edgelog-firestore-quota`) was undercounting: an empty-result Firestore query still bills one read, and the meter had not been charging that floor, so an idle runner's true cost was invisible. Worker runners (`_run_worker.vbs 2..5`) now run no commands thread at all (they only drain jobs, per the 2026-09-07 concurrency change above); the primary's commands thread is a listener with a 600 s backstop poll rather than a tight interval loop. Net effect: the previously-invisible idle floor of ~29,000 reads/day is now backstop-only, not a per-tick charge.
- **2026-09-08 (v73.574) — `tools/queue_guard.py`: param resolution, resolved-params printout, like-for-like count check on `--run`.** Fixes the `{}`-params trap found while measuring the ENGU-Q R2 sibling against the #309 crown (see `ENGUQ.md` §3 2026-09-08 and `BOOKMARKS.md` B25): before this fix, `--params {}` on the ETH forks silently fell back to hardcoded module defaults instead of each file's own `DEFAULT_PARAMS`, and on 2026-09-08 it graded R2 on the #226 parity anchor (2,838 trades / $432,954) before the bug was caught. The guard now (1) resolves every omitted param from the target strategy file's own `DEFAULT_PARAMS`, (2) prints the fully-resolved param dict it actually ran so a silent substitution can't happen unnoticed again, and (3) on `--run N` cross-checks its own trade count against a like-for-like slice of that run doc before reporting a verdict.
- **2026-09-08 — throughput + queue integrity (v73.53x-57x).** The runner now runs FIVE jobs at once (primary + 4 drain-only workers; one launcher `C:\EdgeLog\_restart_runner.bat` starts the whole set at logon and on every restart, so a restart can no longer drop to one slot). Claimed jobs carry a 60 s heartbeat and the claimant pid; a sweep at boot and every 2 min requeues dead claims (running AND paused) and clears the dead runner's control flag. Boot chores (run-history/meta publish, master refresh - 59 s + 67 s warm) run on a thread so the first claim is seconds after boot; master writes are atomic. Run numbers are never invented: a counter outage saves the run PROVISIONAL and the primary renumbers it (the 1788836275 epoch id of 09-07 was the trigger). **Engine:** walk-forward folds run in parallel processes (`augur_engine/wf_pool.py`, `EDGELOG_VALIDATE_WORKERS`, default 3 in the launcher) - bit-identical rows to the in-line loop by construction (both call `auto._wf_fold_row`; pinned by `tests/test_wf_parallel.py`); Stage A stays sequential (adaptive search). **Pre-registered:** `NOISE_1_1_SBS_V90_SQT.py` = the compression finding as a fixed 2x SIZE TILT (same 27 fenced cells as #321; second contract pays its own round trip; decision rule in the docstring); `tools/queue_sq_tilt.py` queues it like-for-like with #321. Diagnostics: `tools/queue_truth.py` (queue by status vs the old newest-12 window).
- **2026-09-08 (RETRACTION — the EV R record was ten trades).** The round-28 ENGU-Q ER frontier config (EV R 1.40, plateau 26/26) **PASSED its Auto-Validate 6/6 (run #320)** and is still WITHDRAWN: **top-10 share of net = 101%**, ex-top-10 n=823 net=-$3,821 PF=0.977 EV R=-0.021. The round-29 frontier PAIR book is withdrawn with it (65% top-10; ex-top-10 EV R 0.20 not 0.57); its two book cards were already cancelled and are NOT requeued. **NOISE_1_2_RYR SURVIVES** (top-10 43%, ex-top-10 $84,029 / PF 1.187 / EV R 0.160) but its validate was WEAK (run #319, PBO only) - candidate only. NEW PRE-QUEUE GATE `tools/concentration_check.py` (>=90% top-10 or negative ex-top-10 = ARTIFACT). Lesson: plateau, walk-forward and concentration are THREE different questions - #320 passed the first two. STUDIES rows 1283-1286; web v73.570.
- **2026-09-07 — ENGU-Q `regime_len` unit FROZEN, documented on all three ETH forks (docs only, no executable line touched).** Verified by grep on origin/main: the 2026-08-26 ETH regime rescale (commit 6da54db, `rb = regime_len * ETH_BARS_PER_DAY`, §7 open items 2026-08-08/2026-09-05 above) was applied ONLY to `ENGUQ_1M_ETH_1_0.py`. `ENGUQ_1M_ETH_LIM_1_0.py`, `ENGUQ_1M_ETH_ER_1_0.py` and `ENGUQ_1M_ETH_ERW_1_0.py` still compute `rb = int(regime_len) * 390`, so `regime_len` on those three counts 390-bar blocks (~0.36 of an ETH day), not days — run #309's crowned `regime_len 10` is ~3.6 days, not 10. Measured the neighbourhood on #309's params (continuous run, entry-sliced, 2010-06-07..2026-06-30, split 2025-06-30, cost 0.533, mult 20): the crown's edge lives at ~3.6 days and a GENUINE 10-day filter (28 blocks at 1,091/day) is worse than no filter at all (selection PF 1.224 / net $203,744 / EV R 0.152 vs the crown's 1.661 / $505,756 / 0.439) — full table in `ENGUQ.md` under the crown section. Rescaling these three files would silently turn the crown into that worse row and break #309/#310/the queued ERW validate's own-file reproducibility, same failure mode as the #198 case above; the NT port `EdgeLogENGUQ1m.RegimeLen` (v73.559, `tools/nt/EdgeLogENGUQ1m.cs`) already mirrors the 390 math for the same reason. Added a prominent frozen-unit notice + the neighbourhood table to each file's module docstring and corrected the `regime_len` DEFAULT_PARAMS label/tooltip from "days" to "390-bar blocks" on all three — nothing else in any file changed. Verified: `ast.parse` clean on all three, and #309's exact params re-run through `augur_engine.engine.run_backtest` from the edited file still give n=1,604 / PF 1.655 / net $591,267, matching the run doc to the dollar.
- **2026-09-07 — Queue truth + runner concurrency + orphan sweep that works.** (1) v73.532 web: the top-bar QUEUE chip and BUILDER read the newest 12 job docs BY createdAt while the runner claims the OLDEST queued job first, so a requeued orphan that was RUNNING (and a script-queued job with no createdAt) were invisible - "5 WAITING, nothing running" with 1 running + 8 waiting in Firestore. Now one status-filtered live listener plus a one-shot recent read; `_liveJobs()` feeds both the chip and the new sticky BUILD QUEUE sidebar (RUNNING / WAITING in claim order / RECENT); `tools/queue_truth.py` (v73.589) prints the queue by status next to the old window. (2) `api/runner.py`: every running job stamps `heartbeat_at` every 60 s from its own thread and `claimedBy` names the runner pid; `sweep_orphans()` (boot + every 2 min on the primary, 10 min on workers) requeues a job whose heartbeat stopped for 4 min or whose claiming process is gone (`orphan_verdict()`, pinned by `tests/test_runner_orphans.py`). Replaces the boot-only 60-minute rule that missed the two jobs killed by the 21:03 / 21:33 restarts on 2026-09-06 (70% and 44% done, stranded for hours). (3) Worker runners (`C:\EdgeLog\_run_worker.vbs N`, EDGELOG_WORKER=N) now truly drain-only: NT bridge watchdog, QQQ shadow exec, data-health, fill review, drawdown alert, 9am preflight, nightly NT backup and auto-pine stay on the PRIMARY (before this only paper EOD and QQQ paper were guarded, so a worker would have double-pinged fills). Each runner refuses to claim while free RAM is under 2.5 GiB. Progress is written only when the whole percent changes and the STOP/PAUSE poll runs every 3 s (was a same-value write every 1.5 s). Measured before: a validate uses 0.97 of 14 cores, the box at 15-25 % busy; 1-minute ENGU-Q validates run 4-12 h each on one core. Modal.com assessed and declined: ~$5/month for the same wall-clock as local workers, plus parity and data-sync upkeep.
- **2026-09-05 (round 30 — family R / YR ceilings, like-for-like).** **[EV R 1.40 / B17 / B19 WITHDRAWN 2026-09-08, ten trades: see the RETRACTION entry above]** Same objective search on every family's own file/ranges: **NOISE ceiling R / YR 103** (368 tr/yr) = the frequency family; **ENGU-Q ER ceiling EV R 1.40** (55 tr/yr, R / YR 77) = the edge family and the library record; ENGU-Q ETH BASE ceiling EV R 0.45 / R / YR 82 (so ER is a better FAMILY, not a lucky config); **ORB ceiling R / YR 21** over 400 configs (EV R 0.13-0.17 - the floor, and why it dilutes books); TTM ceiling 12 (confirms closed). The frequency and edge ceilings live in DIFFERENT families - the reason the B19 pooled pair wins. STUDIES rows 1253-1257; web v73.493.
- **2026-09-05 (round 29 — frontier legs pooled).** **[EV R 1.40 / B17 / B19 WITHDRAWN 2026-09-08, ten trades: see the RETRACTION entry above]** `tools/book_ryr_frontier.py` pools every leg on ONE common pre-lockbox window with the real engine and scores as one strategy. **FRONTIER pair (NOISE_1_2_RYR + ENGUQ_1M_ETH_ER_RYR): n=6,381 / $403,949 / PF 1.656 / DD $17,900 / MAR 22.57 / EV R 0.566 / 424 tr-yr / R / YR 239.7 / 7-of-8 slices** versus the CROWNED pair of the same two families (NOISE #305 + ENGU-Q LIM #310) at PF 1.344 / DD $64,540 / MAR 9.77 / EV R 0.231 / R / YR 94.1 - it wins on EV R, R / YR, PF, DD and MAR at once; leg correlation +0.022. Frontier trio (+ORB #234) R / YR 189.4 / EV R 0.324 (ORB DILUTES - lowest EV R in the library at 0.150; a 400-config R / YR search over ORB_3_6 could not pass 21). All five legs R / YR 275.4 but EV R back to 0.278 and DD back to $75,417. Book cards queued UQI8tV4YPyZh7DqCCdSv (2-leg) + w60azTVlKDptxfCwfJRS (3-leg). CAVEAT on both: the frontier legs were selected on this window; their fenced validates (B88YSrSDg9KtupQXjJdI, Sl7Gxvj6cktTeQnOPRmZ) are the judges. STUDIES rows 1246-1252; web v73.487. BOOKMARKS B19-B20.
- **2026-09-05 (round 28 — R / YR objective search).** **[EV R 1.40 / B17 / B19 WITHDRAWN 2026-09-08, ten trades: see the RETRACTION entry above]** New tooling: `tools/ryr_search.py` (objective random search over a file's own declared ranges, scored on R / YR, engine-attached risk figures) + `tools/ryr_neighbourhood.py` (one-step plateau check). **TWO RECORDS FOUND, BOTH PLATEAUS, BOTH QUEUED AS FENCED 243-CELL NEIGHBOURHOOD VALIDATES:** (1) ENGU-Q 24h ER config at **EV R 1.40** (PF 2.553 / win 9.8% / n=833 / MAR 14.65 / R / YR 77.4 / 7-of-8 slices) - the highest EV R in the library vs 1.03 for the best prior validated single strategy; 26/26 neighbours hold; file `ENGUQ_1M_ETH_ER_RYR.py`, job B88YSrSDg9KtupQXjJdI. (2) NOISE config at **R / YR 102.6** (368 tr/yr, PF 1.325, EV R 0.279, MAR 8.96) vs 74-77 for the crowned geometry; 29/30 neighbours hold; entry window left OPEN because all_day scores 154.5 on only 5/8 slices; file `NOISE_1_2_RYR.py`, job Sl7Gxvj6cktTeQnOPRmZ. **NEGATIVE: NQDIP_1_1 validate FAILED (run #315, wfe 0.154, consistency fail)** - the 7-leg sweep's R / YR 23.5 / 8-of-8 did not generalise; #307 4-leg stands, 1.1 parked. STUDIES rows 1241-1245; web v73.484. BOOKMARKS B17-B18.
- **2026-09-04 (round 27 — EV R / R / YR hunt).** Owner: beat everything on EV R and R / YR, put sweeps on COMPARE, Auto-Validate the promising. (1) `tools/mine_ryr_frontier.py` reads every saved validate population: the single-strategy R / YR leader is an UNCROWNED #309 candidate (ENGUQ_1M_ETH_ER): pre n=2342 / PF 1.705 / win 14.9% -> EV R 0.60, R / YR 93 (crown 32; NOISE crown #305 77), WF 7/8, LB +$43.7k PF 1.29 -> own card queued (grid job 52SsjQYXXV6NBOdbPDDX). (2) NQDIP_1_1 (3 extra dip legs): R / YR 9.4 -> 23.5, PF 1.64, MAR 10.2, 8/8 slices -> validate queued 6FcGzxBn0LKbKNcMVlla. (3) EMAPB_1_0 1m EMA-pullback continuation DEAD 27/27. (4) Books: #311 (ORB+ENGUQ-ETH+NQDIP) PASS R / YR 82; #312 ENGU-Q NQ+ES pooled R / YR 48 (dilutes). NQDIP #307 PASS 6/6 ($388,627 / PF 2.02 / 654 trades), #308 QQQ FAIL. Family rules NQDIP/EMAPB added to the rail. STUDIES rows 1165-1177; web v73.479. BOOKMARKS B14-B16.
- **2026-09-02** — **Pre-push RUN-REPORT render gate.** `tools/preflight_boot.py` only proves index.html
  BOOTS; the RESULTS run report shipped broken through it three times in a week (v73.367 `_reXNm`
  undefined, v73.442 an `_hRow` without its heat getter, v73.443 the hotfix's own EV R row outside the
  row list), each blanking every run report on the live site until a hotfix. New
  `tools/report_render_probe.py` loads index.html headlessly the way the boot gate does, injects one real
  captured validate run (`tools/fixtures/run_report.json` = run #306, NOISE, gate_validate with 20
  candidates / 10 tilts / 5 hybrids; re-capture with `tools/capture_run_fixture.py <id>`), renders the
  report through `renderApp` exactly as a PAST RUNS click does under all three REPORT COLUMNS layouts,
  and FAILS on any `runDetail failed` console.error, any uncaught exception, or the "couldn't render"
  fallback card. Wired into `wt.py ship` beside the STUDIES / PAPER probes (runs when index.html changed;
  ~3 s). Verified: PASS on main, FAIL on the v73.442 and v73.443 builds. **Self-test added the same day:**
  `--selftest` pulls the v73.367, v73.442 and v73.443 builds from git history and asserts the gate still
  FAILS all three and PASSES the current build; `wt.py ship` runs it whenever the probe or its fixture
  changes, so the gate cannot go blind unnoticed.
- **2026-08-25 (round 26 final process)** — owner: Auto-Validate is the final step. Shipped `NQDIP_1_0.py` (the Nasdaq dip book as ONE ranged file: 4 long-only dip mechanisms side by side, constant-notional sizing + costs INSIDE the plugin, asset model auto-detected, house roll detector verbatim; equity curve built in exit order across legs). Registered a `QQQ 1d` Yahoo total-return master. Engine parity (fixed defaults, 2010-06-07..2025-06-29): NQ $333,424 / PF 1.74 / MAR 8.24; QQQ $335,922 / PF 1.72 / MAR 7.85. **Queued full-discovery Auto-Validates: NQ 5m job 8zkU44lPUNRtKR5IMWR2, QQQ 1d job n35b6uNdKpKRCt1CQ3nV** (cost_pts 0 / mult 1 by design, 8 WF folds, 12-mo lockbox). Next: BOOK job of the two champions once both land. BOOKMARKS.md updated.
- **2026-08-25 (round 26, WFO phase — THE NASDAQ BOOK).** Owner: oversample IS, judge by WF, any instrument/timeframe. Walk-forward optimization (per-fold whole-grid IS search -> OOS trade; OOS-only scoring) over 9 instruments x 4 dip mechanisms (8 folds), a new hourly intraday MR family (DEAD, pooled PF 1.00), and a dense 1,254-config / 12-fold Nasdaq grid. **Result: 8-leg Nasdaq book (QQQ + NQ micros, 4 mechanisms each) OOS-only n=1250 / $706,799 / PF 1.95 / DD $69,877 / MAR 10.11 / 12-of-14 yrs / post-2021 18% / bootstrap p=0 / corr 0.041 to champion; halves QQQ 8.55, NQ 9.18 (whole-MNQ 8.18). STACK on champion book 8.31 -> 11.20 (+35% vs +15% bar), net +85% => ADOPT BAR CLEARED.** Star leg QQQ 7-day-low buy 12/12 folds PF 2.54 MAR 12.2 (config drifts 7d/300 -> 15d/150 -> 6d/250). Caveats: recent half MAR 4.26; 1999-2010 holdout QQQ PF 1.26-1.35 / MAR 1.3-2.3 (bull-regime edge). Negative: broad 36-series re-optimized book MAR 3.05 < fixed r25 book 10.31. STUDIES rows 1141-1158; web v73.437. BOOKMARKS.md B11-B13.
- **2026-08-27** — **THE AUTO-VALIDATE SEARCH CAN CROWN A DOCUMENTED LOOK-AHEAD, AND DID — TEN TIMES (TTIBS).**
  `TTIBS_1_0.py` offers `fill_mode` = {`close`, `next_open`}. Its own docstring calls `close` "a KNOWN,
  documented look-ahead ... never the gate-deciding mode": it fills at the SIGNAL DAY'S OWN CLOSE, but the
  signal (IBS = where that close sits in the day's range) is only knowable once the close has printed, so the
  fill is untradeable. Nothing in the pipeline stopped the free search from SELECTING it, and it wins every
  time because it is free money. **All ten TTIBS Auto-Validates crowned `fill_mode='close'`** — #161, #162,
  #164, #165, #167, #168, #169, #170, #174, #201 — including the four that verdicted **PASS**.
  Measured on the #201 champion (trigger ibs / ibs_entry 0.4 / ibs_exit / hold_cap 8), NQ 5m `db_noadj_rth`,
  0.533 pts/RT, $20/pt:

  | window | look-ahead `close` | honest `next_open` |
  |---|---|---|
  | pre-lockbox 2010-06-07..2025-07-16 | $392,423 · PF 1.63 · net/DD 8.32 | $342,862 · PF 1.61 · net/DD 7.20 |
  | **LOCKBOX last 12 months (38 trades both)** | **+$26,865 · PF 1.23** | **−$37,870 · PF 0.74** |
  | full 2010-06-07..2026-07-16 | $419,288 · PF 1.57 · net/DD 8.89 | $304,992 · PF 1.43 · net/DD 5.53 |

  Pre-lockbox the leak is worth only ~13% of net, which is why it never looked alarming. **In the lockbox year
  it is the entire result**: the same 38 trades swing $64.7k and PF 1.23 -> 0.74, flipping "LOCKBOX HELD" into a
  losing year. This independently reproduces the round-7 pre-registered triage, which used honest fills and
  killed the family at its sealed lockbox (−$44,320, PF 0.44) — the app-validate runs only looked alive because
  they were crowning the leak.
  **CONSEQUENCE — everything measured on those runs is measured on untradeable trades**, including the
  2026-08-27 ML gate/tilt/hybrid read on #201 (that analysis stands as a description of the pipeline, not as
  evidence about TTIBS).
  **THE GENERAL LESSON (this is not a TTIBS bug):** a warning in a docstring or tooltip is not a guard. If a
  strategy file OFFERS an optimistic option, a free search will eventually crown it, and every downstream gate
  — walk-forward, PBO, lockbox — will faithfully validate the leak. The fix is to remove the option from the
  strategy file so it cannot be selected. `augur_strategies/TTIBS_1_1.py` (shipped 2026-08-27) is that fix:
  `close` is gone from the options and the presets, plus a runtime guard forces the honest fill if a caller
  asks for it; verified byte-identical to `TTIBS_1_0(next_open)` on the pre-lockbox slice (pnl 17,488.5,
  n 648, PF 1.6222, DD −2,366.25). A library-wide audit for the same trap class is under way.
  **THE LEAK ALSO STEERED THE PARAMETERS — and honest TTIBS still dies (2026-08-27, same day).**
  A 660-config honest-fill scan on PRE-LOCKBOX data only (2010-06-07..2025-07-16) shows the
  leak-crowned champion (ibs_entry 0.40 / hold_cap 8) is near the BOTTOM of the honest surface:
  net/DD 7.20, PF 1.61, DD $47.6k. The honest optimum is deep-weakness, few-trades: **ibs_entry
  0.10 / hold_cap 5-7 / ibs_exit -> net/DD 20.2-20.5, PF 2.7-2.9, DD $16.7k, net ~$340k on 284
  trades**, a genuine plateau (0.05-0.15 x hold 5-7 all sit 13-20). Free money at every entry made
  the search want MORE entries (loose 0.40 threshold, 651 trades); paying an honest fill, only the
  deepest weakness is worth buying. Lesson: a fill leak does not just inflate the score, it moves
  the champion to the wrong part of the surface, so re-searching after a leak fix is mandatory.
  **But the pre-registered honest pick FAILS the lockbox too:** ibs 0.10 / hold 6 reads
  **-$41,717 / PF 0.42 on 11 trades**. That is now THREE independent parameter choices failing the
  same sealed year on honest fills - round-7 triage -$44,320 / PF 0.44, leak-crowned 0.40/8
  -$37,870 / PF 0.74, honest-optimal 0.10/6 -$41,717 / PF 0.42. **TTIBS is dead honestly, at every
  parameter choice tested, not merely at one.** The library's CLOSED status is correct and is now
  confirmed across the parameter surface rather than at a single point.
  **Late same-day entry (`TTIBS_1_3.py`) is param-specific, not a rescue:** at the contaminated
  0.40/8 params it flips the lockbox positive (+$30.9k at cut_bars=2), but at the honest optimum
  (0.10/hold 6) it is far WORSE than a plain next-open fill pre-lockbox (net/DD 5.98 vs 20.46,
  net $229k vs $341k) - deciding before the close means buying ahead of the final flush on exactly
  the deep-weakness days that carry the edge. Auto-Validate queued to judge it under full gates.
  **Stop-loss probe (`TTIBS_1_2`, honest fill + `stop_pct`):** TTIBS 1.0 never had a stop; on the pre-lockbox
  slice at the champion params a stop HURTS at every level tested — net/DD 7.20 (off) vs 2.81 / 1.76 / 3.34 /
  3.51 at 1 / 2 / 3 / 4 %. Stops whipsaw a mean-reversion book out of trades right before they revert. Not adopted.
- **2026-08-25 (rounds 20-23, autonomous)** — **0/40 more cells (hunt 0/144), map sharpened:** ORB mechanism decisively negative at Asia/London opens (the 9:30 open is the edge); no overnight segment holds anything (confirms the r18 retraction); turtle soup completes the every-fade-dies record; ES-ETH frozen ENGU-Q transfers at PF 1.125 (under bar) -> **full ES-ETH Auto-Validate with own param search QUEUED (job ktTjVhb2PRo9Ckg3rBFv, ES 1m eth, cost 0.613, 8 folds, 12mo lockbox)**; the crown risk engine is NOT portable (kills dips' multi-day edge, makes turtle worse than no-stop); ENGU-Q needs 1m granularity (5m port PF 1.11). STUDIES rows **1510-1549**; web v73.309. NOTE (updated 2026-09-09): this line read "rows 1027-1051; web v73.313" until then, because the v73.313 session that shipped rounds 24-25 overwrote this citation with its own block - 1027-1051 belongs to rounds 24-25, not to these. The rows themselves were written as 697-736 and became 1510-1549 in v73.647. They had collided with TTM Squeeze round 5, exactly as rows 592-616 (ORB crown travel + exit management round 2) collided with TTM rounds 2 and 4. All 65 duplicates were resolved by renumbering the later-discovered study of each pair, the TTM rounds having been discovered first; see STUDIES_BOARD.md section 9.
- **2026-08-24** - **Pinned-run clarity shipped (v73.256)** - owner flagged run #243's one-column RAW matrix as possible missing data; reconciled: every pinned run >= 220 saved 1 of 1 evaluated configs (only genuine trim = #228 scatter points, see new section 8). UI now labels pinned runs (1E RAW line + 1A funnel key/chip), prints 'top K of N evaluated' on sweeps, and surfaces size-guard trims in amber. New section 8 above documents how to read all of it.
- **2026-08-24 (round 19, owner: both)** — **19a filters-on-crown 0/6** (six prior-day day-skip filters on the true #234 crown, parity exact; best cell still below doing nothing; counter-prior-day overlay candidate formally DEAD, agrees with the TRADE CONTEXT FDR scan) + **19b classics-on-new-instruments 0/33** (GLD/TLT/IWM/USO/QQQ free Yahoo daily total-return bars 2006-2025-06; frozen r17 shapes; GLD DBL7 PF 2.33 = highest of hunt, QQQ RSI2 MAR 7.67 vs 8 = nearest miss; pooled same-cell 5-ticker books best MAR 6.1 — diversification helps, still under). Hunt tally: 0 passes / 97 cells. OPEN owner actions: free Alpaca key for 1m stock bars (intraday ORB/ENGU on ETFs), or Databento buy for new futures. Harnesses tools/r19_etf_classics.py + inline filter probe; STUDIES rows 547-585; web v73.252.
- **2026-08-24 (round 18 CORRECTION)** — **THE OVERNIGHT-DRIFT PASS IS RETRACTED — caught at the parity gate before any validate was queued.** The r18 harness's roll-night skip used the night's OWN jump size (knowable only next morning) = accidental foresight removing 441 of the worst nights. Honest engine rebuild via new ONDRIFT_1_0.py (house calendar-anchored detector): n=2982 / $218,592 / PF 1.205 / DD $41,696 / MAR 5.24 — UNDER the bar. Pre-registered causal vol filter (skip after big-range days, k x ATR20 in {1.0,1.5,2.0}) recovers nothing (best MAR 4.55). The 18b stop conclusion (resting overnight stops strictly hurt; measured on 1m ETH tape) stands. Plugin kept as honest reference, marked DEAD. Board rows 535/543 retoned + correction notes (v73.251). MISC hunt: 0 passes / 58 cells. LESSON: never filter trades on a quantity known only after the trade's own window.
- **2026-08-24 (round 18)** — **FIRST TRIAGE PASS OF THE MISC HUNT (after 55 dead cells): OVERNIGHT DRIFT / UPTREND — buy RTH close when close>200d SMA, sell next RTH open. n=2541 / $282,478 / PF 1.498 / DD $19,366 / MAR 14.59** (overnight cost 0.783 pts/RT, roll nights skipped). Kill-checks: post-2021 share 28%; 2017-2024 7/8 years positive; SMA150/250 neighbors hold (PF 1.46/1.47); bootstrap p~0; corr to C2 -0.013 and to ENGU-Q ETH -0.006 — a genuine third factor. Caveats: signal uses the close itself (live = MOC armed early); published effect (crowding risk); 2011-2016 thin. Dead this round: unconditional overnight (MAR 4.2), overnight short, VWAP with-trend (closes the VWAP pair), afternoon breakout (a worse ORB). NEXT: plugin -> frozen WF -> formal validate; lockbox sealed pending owner. Harness tools/r18_misc_triage.py; STUDIES rows 534-542; web v73.249.
- **2026-08-24 (later)** — **ROUND 17 (MISC hunt pt 2): the hold-for-days playbook — ALL DEAD, 0/16 pre-registered cells.** RSI-2 dip buy, double-7s, Donchian/turtle, pullback-to-20-day, gap continuation, 10 o'clock fade; daily bars off the NQ 5m RTH master, roll seams handled (no fake jump, 0.25-pt roll cost), NO overnight stop pretended. Best cell of the whole hunt = PB20 long ($150,654/PF 1.879/74% win, independently rebuilt to the dollar, post-2021 share 26%) — still fails MAR 4.59 vs 8 with profit concentrated in 2020/21/24 and one −$23,361 stopless 2022 hold. ALSO: the round-16 MOC near-miss double-checked at owner ask — PF 1.246 confirmed by clock-time rebuild, but 2010-2017 flat and 73% of profit post-2021 → dead twice over (board row 503 updated). Harness `tools/r17_misc_triage.py`; STUDIES rows 518-533 (fam MISC); web v73.247.
- **2026-08-24** — **ROUND 16 (MISC hunt): six classic mechanism families the library had never tested — ALL DEAD, 0/30 pre-registered cells pass triage.** OOPS gap-reversal, NR7/NR4/inside-day volatility-contraction breakout, floor-trader pivots (fade + breakout), last-hour MOC drift, Asia/London session-range breakout on the NQ 1m ETH tape, and ES/NQ log-ratio spread mean-reversion (both legs costed). Grid fixed before any cell ran; window 2010-06-07→2025-06-29, lockbox never loaded. Best cells: pivot-breakout $209k/PF 1.156/MAR 6.0, MOC momentum PF 1.246 (nearest miss vs the 1.25 bar, banked dead — overlaps DRIVE), NR4 PF 1.225/MAR 3.2; every fade-direction cell negative; PAIRS edge fully consumed by the doubled cost. Harness `tools/r16_misc_triage.py` + `tools/r16_results/r16_triage.csv` committed; STUDIES board rows 487–517 (fam MISC), web v73.246. Full doc: `MISC_SWEEP.md`.
- **2026-08-23** — **NOISE CROWN MOVED AGAIN: family champion is now SHORT VETO + WILD10 (run #243).**
  • **Owner decision**, after full discussion, moving the crown off run #241 (Short Veto alone)
    two days after it was crowned: run #243 is run #241's config plus `vol_skip_pct=90` (skip
    ALL entries the day after a top-decile-volatility session; pinned file
    `NOISE_1_1_SBS_V90.py`, PASS 6/6, STUDIES row 3).
  • **His reasoning, recorded:** ~2% less total profit for ~41% less drawdown ($22,096 vs
    $31,191), better PF (1.39 vs 1.29), equal-or-better lockbox, best ES transfer of the
    family (1.116). **Recorded caveat:** the volatility leg's standalone gains concentrate in
    its ten best avoided trades, so if that benefit decays the config degrades toward run
    #241's profile — an accepted, bounded risk.
  • **Recorded:** star moved from run #241's doc to run #243's in Past Runs (#241 stays an
    ordinary PASS run); STUDIES board crown tag moved NOISE row 2 → row 3 (row 2 keeps its
    figures and points at the move); paper crown leg REPLACED — `NOISE_SBS` retired,
    `NOISE_SBS_V90` live from 2026-08-23 in `api/paper.py`, control still `NOISE_225` (the
    house convention: the crown leg tracks the crown, as with the ENGU-Q swap on 08-21).
  • **NT divergence, honest:** `EdgeLogNOISE` gained `VolSkipOn` + `VolSkipPct` (default OFF,
    engine-exact percentile semantics), compiled clean alongside the existing `SkipBotShort`
    knob; the demo leg keeps running the baseline core + gate until both knobs are flipped
    after an NT restart, so the crowned config is forward-tested at the SHADOW layer only
    (PAPER_TRADING.md).
  • **Carried caveats:** NOISE lockbox SPENT (confirmatory only); the family has never cleared
    its own ES-transfer bar of PF ≥ 1.2 (1.116 is the best yet, still short).
- **2026-08-21/22** — **ORB CROWN = run #234 (`ORB_3_6_C2.py`, "ride + breakeven"); paper legs follow it.**
  • Hunt rounds 2–3 (memory `edgelog-orb-hunt-round2`, STUDIES board rows 67–129): breakeven-after-1R
    on the legal #230 base, with the partial exit and trailing stop DROPPED, beats #230 on every axis
    ($389,874 vs $348,129 · DD $29,142 vs $35,474 · LB $88,943 vs $64,575 · WF 7/8 both · ES ✓). Six
    one-knob neighbours all PASS 6/6 → a plateau, not a spike. Entry re-opened under the new exit
    (192-config pre-registered screen): #257/#266 are WF-better but carry no ES edge and more DD.
  • **Owner asked for an OPEN Auto-Validate before crowning (to populate the ML panels): run #264**
    (353 configs) could not find #234 and its own pick FAILED 4/6 (lockbox −$9,752, ES 0.998). Pinned
    runs show no ML panel because n_evaluated=1 — expected, not a bug. 234 crowned as the baseline.
  • **Recorded:** #234 starred in Past Runs (old ORB stars #125/#112/#117 cleared — voided family);
    STUDIES row 47 CROWN+PAPER, rows 26/83 date-stamped; `api/paper.py` ORB + ORB_H → `ORB_3_6_C2.py`
    with ORB_H re-based on #234's own crowned rf@0.45 gate (lockbox held, hybrid PF 1.57 vs 1.45) and
    a re-calibrated size divisor (1.172525 / 1.213687, reproducing #234's hybrid row). LEG_LIVE_FROM =
    2026-08-24, the first forward session (the swap landed after the 08-21 close).
    Dead this round: 2-lot blends (owner), prior-day range gate (`ORB_4_0.py`), re-entry, cutoffs, fade.
- **2026-08-21** — **NOISE CROWN MOVED: family champion is now SHORT VETO (run #241).**
  • **Owner decision** ("crown that as our past runs champion... make it the new champion in
    the compare tables tab. then add it to paper trade"), adopting the 2026-08-21
    combination study's recommendation (NOISE.md): the best NOISE config is the champion
    core (run #231's dict) plus ONE filter — `daytype_mode='skip_bot_short'`, `daytype_lo`
    0.20: skip short entries the day after the prior session closed in the bottom 20% of
    its own range. Canonical run **#241** (`NOISE_1_1_SBS.py`, PASS 6/6; #253 = archived
    identical repeat). Zero of eighteen stacked combinations cleared the pre-registered
    bar, so the crown is the single filter, nothing stacked.
  • **Recorded:** run #241 starred in Past Runs (run-doc `starred` field, pins to top with
    the ★ BASELINE chip); STUDIES board CROWN tag moved from NOISE row 1 → row 2 (row 1
    stays as the reference baseline, tone unchanged, not archived); paper leg `NOISE_SBS`
    added to `api/paper.py` (params = `NOISE_225` + the filter, control = `NOISE_225`).
  • **NT divergence, honest:** `EdgeLogNOISE` gained `SkipBotShort` + `DaytypeLo` (default
    OFF, engine-exact semantics incl. the pre-tie-break veto); the demo leg keeps running
    the baseline core + gate until the knob is flipped after an NT restart, so the crowned
    config is forward-tested at the SHADOW layer only for now (PAPER_TRADING.md).
  • **Carried caveats:** NOISE lockbox SPENT (confirmatory only); the family has never
    cleared its own ES-transfer bar of PF ≥ 1.2.
- **2026-08-18 (round 11)** — **LIMIT 0.50 ADOPTED to paper. Short mirror DEAD. And the
  net/DD gate itself is shown to be close to a coin flip at this sample size.**
  • **Owner adopted limit 0.50** ("lets go with the .50"). Paper leg `ENGUQ_L50` added to
    `api/paper.py` ALONGSIDE the #226 leg rather than replacing it — the two differ only in
    the entry, so #226 is now the matched control and the pair forward-tests the limit
    itself. `tools/paper_smoke.py` PASS: 13 trades, **-$821 vs the control's -$2,091** over
    the same window, entries one minute later (the limit filling). Runner restart deferred —
    another session had a job running and a restart orphans running jobs.
  • **PLATEAU MAP (`tools/enguq_lim_plateau.py`, 16 cells 0.00-1.00).** The EFFECT is robust,
    the exact depth is not critical: PF >= 1.346 at EVERY depth from 0.15 to 1.00, net beats
    the control everywhere, positive years rise from 14/17 to 16/17. 0.50 has the BEST
    lockbox in the sweep ($126,069 / PF 1.674); neighbours 0.45 and 0.55 hold up
    ($109k/1.570 and $119k/1.605), so it is a local peak, not a knife-edge.
  • **THE TRAP I ALMOST WALKED INTO.** The same sweep showed net/DD peaking at 0.65 (9.87)
    and 0.70 (10.24) — both clearing the pre-registered net/DD >= 9.50 bar that every limit
    cell had failed, which would have re-crowned the adopted 0.50 on a metric nobody had
    checked for stability. Battery S (`lim_dd_bootstrap.py`, paired block bootstrap, 5,000
    resamples) says NO: 0.70's DD advantage over 0.50 is **mean -$245, 95% CI
    [-$15,453, +$15,591], winning 55.6% of resamples** — a coin flip. net/DD advantage mean
    +0.24, CI [-2.80, +3.27]. The observed 10.24-vs-8.32 gap is path luck.
  • **METHODOLOGICAL FINDING, bigger than the trade idea.** Max drawdown at this sample size
    has a **95% CI WIDER THAN THE STATISTIC ITSELF** — limit 0.00's DD CI is
    [$37,706, $120,905] around an observed $50,420. So net/DD, which divides by it, is a weak
    discriminator: the control clears the 9.50 bar in 23.1% of resamples by chance alone, and
    0.50 clears it 41.8% of the time despite "failing" on the observed path. **Every past
    verdict that turned on net/DD alone deserves re-reading in that light.** Prefer profit
    factor and lockbox behaviour, which are ratios of sums and far more stable.
  • **IS THE PF GAIN ITSELF REAL? STRONG, NOT PROVEN** (battery T, `lim_pf_test.py`, paired
    block bootstrap on trade-level PnL so gross wins and gross losses stay separate). Limit
    0.50 beats the control on profit factor in **94.3%** of resamples (mean +0.0687) and on
    LOCKBOX profit factor in **90.7%** (mean +0.2448) — but both 95% CIs still straddle zero
    ([-0.0182, +0.1534] and [-0.0790, +0.7339]). Limit 0.20: 93.9% and 75.5%. **State this as
    strong evidence short of formal significance, never as proven.** The honest reading is
    that the adoption rests on a consistent, mechanically-explained edge that the sample is
    not quite large enough to certify at 95%.
  • **NUANCE that keeps the net/DD finding honest:** for the COARSE comparison (0.50 vs the
    control) net/DD discriminated about as well as anything — ordering held in 91.4% of
    resamples vs PF's 94.3%. net/DD's failure is specific: it cannot separate near-identical
    configs, and its ABSOLUTE 9.50 threshold is close to meaningless. Do not over-generalise
    the previous bullet into "net/DD is useless".
  • **SHORT MIRROR DEAD — and INDEPENDENTLY REPRODUCED** (`ENGUQ_1M_ETH_SIDE_1_0.py`,
    f9e187d). **Correction to this entry as first written:** the mirror was NOT untested. Round
    8 built `ENGUDQ_1M_ETH_1_0` and never pushed it, so the file was lost to scratchpad
    volatility and only its numbers survived in notes. This round rebuilt it from scratch
    without reference to that file and landed on **n=5019 / -$259,843 / PF 0.873 / 2 of 17
    years** against round 8's recorded **n=5019 / -$259,842 / PF 0.873 / 2 of 17** — an exact
    independent reproduction, which is worth more than either run alone. What IS new here:
    a bit-exact `side='long'` parity anchor that **PASSES** (n=2843 / $434,721.12), the
    `side='both'` shared-slot mode, and the interaction with the adopted limit entry. This is
    also the second time the promote-research-code-to-repo rule paid for itself in a single
    project. Short alone: **5,019 trades, -$259,843, PF 0.873, 2 of 17 years positive**
    (with the limit: -$188,172 / PF 0.906 / 3 of 17). It fires nearly twice as often as the
    long side and loses on every axis — a symmetric short of a long-biased pattern on an
    index that drifts up pays the drift twice. BOTH sides is worse than long-only and not
    only because shorts lose: they **steal the single position slot**, dropping the long
    leg's own net from $434,721 to $271,869 (no limit) / $368,298 (limit). Combined net/DD
    0.66 and 2.77 vs the control's 8.62.
  • **NT limit entry WRITTEN, NOT DEPLOYED** (`tools/nt/EdgeLogENGUQ1m.cs`). New `LimitAtr`
    property, default 0.0 so the existing market-at-close behaviour is untouched. Rests a BUY
    limit, derives the stop from the ACTUAL fill (closer to the engine than the market path,
    which anchors on the signal close), cancels after 10 unfilled bars, and skips management
    on the fill bar to match the engine. **Not compiled or deployed on purpose**: owner away,
    strategies live, and a headless build hot-reloads the bridge AddOn.
- **2026-08-18 (round 9)** — **FIND: SHALLOW LIMIT ENTRY genuinely improves trade QUALITY on the
  certified 24h config (PF 1.332 -> 1.401, LB PF 1.493 -> 1.674). Concurrent-slots edge disproved by
  bootstrap. Volume bars, HTF structural trail, 5m/ES all dead.**
  • **SHALLOW LIMIT (ENGUQ_1M_ETH_LIM_1_0.py, 790dc43) — the find.** Place a resting limit
    limit_atr x ATR below the signal close, 10-bar window, gap-honest, else no trade. This targets the
    exact reason the full retest entry died (fill rate only 23-31%). Fill rates here: **77-94%**.
    Sweep vs certified (net $434,721 / DD $50,420 / net-DD 8.62 / PF 1.332 / LB $98,488 / LB PF 1.493):
    0.10 -> $455,852 / 8.44 / PF 1.350 / LB $103,428 / 1.516
    **0.20 -> $466,354 / DD $54,011 / net-DD 8.63 / PF 1.358 / LB $110,123 / LB PF 1.539**
    0.35 -> $456,726 / 7.49 / PF 1.346 / LB $104,442 / 1.496
    **0.50 -> $513,008 / DD $61,666 / net-DD 8.32 / PF 1.401 / LB $126,069 / LB PF 1.674**
    **KEY EVIDENCE IT IS NOT LEVERAGE: profit factor is scale-invariant, and it RISES monotonically
    with the limit depth (1.332 -> 1.358 -> 1.401), as does LB PF (1.493 -> 1.539 -> 1.674).** Bigger
    size cannot move PF; a better entry price can. MECHANISM/CAVEAT: entering lower against the SAME
    swing-low stop widens per-trade risk, so drawdown scales with net and net/DD stays ~flat — all four
    cells technically FAIL the pre-registered net/DD >= 9.50 bar. At limit 0.20 the trade is: identical
    risk-adjusted return, +7.3% net, +11.8% LB, better PF both windows. A resting limit is also the most
    executable order type there is, so this is arguably MORE paper-ready than #235's next-bar-open fill.
    RECOMMENDED FOR A PINNED VALIDATE (owner decision pending).
  • **CONCURRENT SLOTS — DISPROVED.** Block bootstrap (20-day blocks, 5000 resamples, seed 42) on the
    equal-exposure net difference: mc=2 vs mc=1 obs +$21,572, 95% CI **[-$35,814, +$97,278]**; mc=5
    obs +$25,916, CI **[-$103,360, +$159,872]**. Both include zero -> NOT distinguishable from noise,
    confirming the non-monotonic mc=3 tell. The slot mechanism DOES still fix the blocking flaw (LB
    trades 188 -> 370 -> 546 -> 756) — keep that as a structural tool, not a profit source.
  • **VOLUME BARS — dead (and the FIRST attempt was degenerate; caught and redone).** The first run
    calibrated V toward 1380 bars/day, which is IMPOSSIBLE (the 1m ETH tape only has ~1091 bars/day and a
    volume bar never splits a 1m bar), driving V to ~4 contracts so every "volume bar" WAS a 1m bar. The
    tell: max DD identical to the cent across all rows. Redone properly at 288 / 205 / 120 bars/day
    (3.8 / 5.3 / 9.1 one-minute bars each) with lookbacks rescaled to each frame: net/DD **4.72 / 6.51 /
    4.75** vs control 8.62 — all fail. (P2b's LB $129,623 / PF 1.76 looks strong but sits on 124 trades
    with 80% top-10 concentration and a much worse full history — noise.)
  • **HTF STRUCTURAL TRAIL — dead, all 9 cells** (trail below the last completed 15m/60m/240m swing low
    instead of a fixed R-multiple). net/DD 5.60-6.14 vs 8.62. Diagnostic explains it: the structural
    trail exits EARLIER (avg hold 0.68d vs 1.44d, avg exit-R 0.075 vs 0.131) — it cuts winners short,
    which is the same way every risk-tightening idea has failed. Confirms again: the wide stop IS the edge.
  • Also dead this round: 5m NQ/ES day + 24h (all 5 cells), 5m day + next-open once its overnight
    exposure is honestly priced (net/DD 8.85 -> **6.82**, below both certified variants; 70.3% of its
    trades sleep through unseen sessions), multi-resolution 5m-signal/1m-management (+0.7%, identical DD
    — a 5m bar's high/low already equals its five 1m bars' extremes).
- **2026-08-18** — **Round 8 (continued variant hunt): 4 more batteries, all FAILED — but the robustness
  check on #235/#226 came back GOOD, and the runaway-hold flaw is now confirmed cross-instrument.**
  • **Risk-cap variant (ENGUQ_1M_RC_1_0, 9859dcf) — FAILED.** Capping initial risk at k×ATR does shorten
    worst holds (144d→5d baseline, 354d→14d ALT) but destroys the edge: trade count explodes 5-15x on
    noise and net goes $453,532 → **−$75,905** at the tightest cap; no cap level improved maxDD ≥10%
    while holding net within −10%. **This closes the "tighten risk" family for good — 12 attempts
    (global sizing, rolling sizing, retest entries, 5 risk caps, trail tightening) all fail the same
    way. ENGU-Q's profit LIVES in the wide stop; the wide stop and the occasional monster hold are the
    same feature.**
  • **Short mirror on 24h (ENGUDQ_1M_ETH_1_0, built, NOT pushed) — FAILED.** Frozen clock-scaled short:
    n=5019, net **−$259,842**, PF 0.873, profitable in only 2 of 17 years. It DOES earn +$70,698 in
    2022 (exactly where the long loses −$48,311) so the hedge mechanism is real, but it bleeds the
    other 15 years. Standalone bars all fail. (No blend math — owner ruled blends out mid-round.)
  • **Exit-width grid on the certified 24h config (20 cells, trail_frac × act_R) — FAILED.** No cell
    beat the frozen setting. Raw net rises with width (to $484k at trail 4.0) but DD doubles and holds
    stretch to 196d, so net/DD falls monotonically past 2.5; 12/20 cells disqualified by the 120-day
    stuck guard. **act_R is INERT on this config** — identical results across all four values in 16/20
    cells; one less knob to ever tune.
  • **ES transfer of the certified 24h config — FAILED (clean negative).** n=2741, net $187,695,
    PF 1.232, LB PF 2.283 — it CLEARS the PF bars the day-session ES transfer failed, so the 24h habitat
    genuinely helps ES too. But it is disqualified: one **349-day** trade (entered 2025-04-07, the same
    trap date as NQ #198/#223/#232), only 25 LB trades, and 2026 alone = 59.8% of net. **The runaway-hold
    flaw is therefore structural and cross-instrument, not an NQ quirk.** First agent run of this test
    was INVALID (truncated the window at a trivial 2-trading-day 2014 gap → only 4 years, zero LB
    trades); re-run on the correct full window by the supervisor and independently confirmed.
  • **ROBUSTNESS RE-CHECK ON #235/#226 — GOOD NEWS, corrects the grid agent's read.** The grid agent
    called the frozen config a fragile "spike". A finer sweep (trail 2.1→3.0 in 0.1 steps) shows that is
    wrong on the downside: net/DD moves gently 7.78 → 9.26 across 2.1-2.5 (a shoulder), and the cliff
    only begins past 2.6 where the known runaway-hold mechanism kicks in (net/DD 8.26 → 5.19, holds
    142-147d). **The certified config sits on a stable shoulder, not a knife edge.** Trail 2.3 scored
    nominally better (net $461,874 / DD $49,899 / net/DD 9.26 vs 2.5's $434,721 / $50,420 / 8.62) but
    the gap is ~6% net on a 16-year sample with near-identical DD = within noise, and it was selected by
    looking at the whole history including the lockbox. **Treated as plateau evidence FOR 2.5, not as a
    new candidate. #235 stands unchanged as the deployable variant.**
- **2026-08-17** — **ENGUQ ETH NBO CERTIFIED (run #235, PASS 5/5 + continuous-clean) — the deployable
  ENGU-Q. Blend swap: net/DD 13.95 → 16.98 with a 22% shallower drawdown, 17-for-17 intact.**
  • **#235 (ENGUQ_1M_ETH_NBO_1_0, 24h tape + next-bar-open entry, pinned, window ≤2026-06-30):**
    PASS 5/5, WF 7/8 (wfe 2.615), IS 1981 tr PF 1.362. **Continuous cross-check PASSES** — n=2844,
    net $430,960.46, maxDD $50,370, net/DD 8.56, last entry 2026-06-26, longest hold 105d, no stuck
    position. Card/reload LB 219 tr / $82,753 / PF 1.365 vs honest continuous LB 195 tr / $90,899 /
    PF 1.432 (mild, benign divergence — both healthy). Costs just **−0.87%** vs the close-fill parent
    #226 for full execution realism (avg slip −0.03 pts). Note stamped.
  • **Why it matters:** it is the first ENGU-Q variant that closes BOTH known defects at once — the RTH
    overnight blind spot (a genuine 24h stop costs the RTH champion −$178,340 / −37%) and the
    market-on-close fill assumption. Every fill in #235 is one a live order actually gets.
  • **BLEND IMPACT (1:1 with flat ORB #125, exit-date daily, verified):**
    BOOK (ORB + RTH-ENGUQ) $838,161 / DD $60,098 / **net-DD 13.95** / 0 losing yrs / LB $183,390 →
    **SWAP (ORB + ETH-NBO) $791,601 / DD $46,609 / net-DD 16.98 / 0 losing yrs / LB $176,142** —
    −5.6% net for −22.4% drawdown and +21.7% net/DD. SPLIT (half each) $814,881 / DD $48,983 /
    net-DD 16.64 sits between. ORB×ETH-NBO daily corr +0.118 (still near-uncorrelated).
    **Recommendation: SWAP is the risk-adjusted upgrade; owner decision, paper-forward first.**
  • Remaining gate for adoption: paper-forward leg — needs the 24h feed wired into the tracker and the
    NT capture running (owner side). Nothing else blocks it.
- **2026-08-18** — **Round 7 (autonomous variant hunt, owner directive "don't stop until you find one"):
  6 batteries run; THE FIND = ENGUQ ETH NBO (24h + next-bar-open) — the paper-ready form of #226 —
  validate queued. Everything else died with mechanisms understood.**
  • **FIND — ENGUQ_1M_ETH_NBO_1_0 (pushed f076ab9, validate queued pVe2H3eJon2TnD1vSuX1, window pinned
    ≤2026-06-30):** #226's frozen config entering at the NEXT bar's OPEN instead of the signal close —
    the fully executable form (no market-on-close assumption). Verified to the cent: full $430,960.46 /
    PF 1.327 / DD $50,370 (vs parent $434,721.12/$50,420 = −0.87%), continuous LB 195 tr / $90,899
    (vs 188 / $98,488 = −7.7%, inside the −10% pre-registered bar), avg slip −0.03 pts. Same on RTH:
    ENGUQ_1M_RT_1_0 mode-1 = +1.87% net (e549013) — the audit's "legal-but-tight" fill flag costs
    nothing anywhere. **Execution realism is now a closed question for ENGU-Q.**
  • **DEAD this round, all pre-registered:** rolling risk-parity (RTH LB flips negative, ETH −53% —
    edge is era-concentrated; 4th and FINAL sizing-overlay failure, family closed) · night-trail-off on
    #226 (backfired: net −4.1%, drag −22%→−40% — the overnight exits are the trail working, not
    whipsaw; suspend-until-1R = no-op 2/2843) · retest entry (LB MAR triples but fill-rate 23–31%
    starves dollars) · 5m ETH clock-transfer (PF 1.19 — the ×3.54 move does NOT generalize to 5m) ·
    **ALT second stream (#232: card PASS 5/5 is reload-flattered — continuous run = 8 entries in the
    trailing year, one 354-DAY hold from 2025-04-07, maxDD $112k; trail-2.5 rescue cell dominated by
    #226 on every risk metric; note stamped, family closed).** Reload-vs-continuous divergence count
    now 5 runs — the continuous cross-check hard gate is overdue.
  • **DATA WARNING:** the extended masters now reach 2026-08-17 but carry REAL INTERNAL HOLES
    (1m ETH: 2026-07-01→08-05 missing; 1m RTH: 07-17→08-05). Any backtest spanning those windows is
    invalid — pin date_to ≤ the hole until deep-history data bridges it. 5m ETH is contiguous.
  • Standing state: **#226 = certified primary path; ETH NBO = its deployable form, in queue; #149/#227
    = RTH baseline (blind overnight); blend baseline unchanged.** Next gates: NBO validate lands →
    paper-forward wiring (24h feed + NT capture, both on owner's side).
- **2026-08-18** — **Challenger round 15 (owner: "find another strategy that beats some of our
  baselines — failure is not an option"). Deliverable: the LEGAL BOOK is rebuilt and the ETH leg is
  the promising candidate, packaged for a formal Auto-Validate on owner sign-off. Web = empty again.**
  - **Deep-web hunts (2 scouts, territory never opened): ZERO candidates.** (a) futures.io/EliteTrader
    verified journals + Japanese/Chinese/German/Russian communities + Crabel/Davey/Kinlay: every lead
    is undisclosed rules, vendor screenshots, or a graveyard family. (b) May–Aug-2026 arXiv/SSRN +
    session-structure sweep: NY Fed confirms the 2-3am drift died (did NOT migrate); trend-collapse
    and MNQ-falsification papers AGREE with our graveyard. One watch-item logged, not built: SSRN
    7124578 (0DTE-era opening-swing FADE, YM, n=194, pre-2023 below breakeven = regime-conditioned by
    its own data; our fade family died twice incl. on the legal base 8/17).
  - **freeze_overnight lever (R6d's flagged refinement) — DEAD by pre-registration.**
    `ENGUQ_1M_ETH_1_0.py` gained the knob (default OFF = bit-identical, invariant passed to the
    cent); ON: net −2.5%, **maxDD $50.4k→$64.9k (+29%), MAR 8.62→6.53 → B1 FAIL** (LB-year better,
    $113.3k/PF 1.60, and WF 8/8 — a regime-conditional shape we don't deploy). The −21% overnight-exit
    "drag" includes the saves. No window-shopping; banked. Driver `tools/t6_eth_freeze.py`.
  - **LEGAL BOOK reads (`tools/t7_legal_book.py`, all three legs parity-gated to the dollar first;
    common window 2010-06-07→2026-08-13, LB slice = #234's lockbox year):**
    | book | net | pooled PF | maxDD | MAR | WF | LB net / LB MAR |
    |---|---|---|---|---|---|---|
    | **A · C2 #234 + ENGUQ-RTH (NEW LEGAL BASELINE)** | **$843,388** | 1.343 | $58,171 | **14.50** | 8/8 | $194,202 / 3.71 |
    | B · + ETH 1:1:1 (3-leg) | $1,264,095 | 1.335 | $103,148 | 12.26 | 8/8 | $269,713 / 3.64 |
    | C · C2 + ETH (swap) | $810,582 | 1.313 | $71,773 | 11.29 | 7/8 | $164,454 / 5.04 |
    Correlations: C2~RTH **0.008** · C2~ETH 0.055 · RTH~ETH 0.254. **The leak repair cost the book
    almost nothing** — legal baseline ≈ the old leaky $835k with HIGHER MAR (14.50 vs 13.95).
    **3-leg at 1:1:1 FAILS improve-the-book** (MAR 12.26 < 14.50; RTH+ETH stack the same NQ-trend
    factor — same class as the 5m-leg finding, round 4). ETH's role = candidate LEG pending
    validation + sizing, not naive stacking. Daily leg series saved to
    `tools/r13_results/legal_legs_daily.csv` (slice stats forever without engine reruns).
  - **THE CANDIDATE, restated for decision: ENGU-Q ETH (frozen clock-scaled, `ENGUQ_1M_ETH_1_0.py`)
    beats baselines standalone** — MAR 8.62 vs RTH champion 7.23 · maxDD $50.4k vs $65.6k · LB-year
    $98.5k/PF 1.49 vs ORB #234's $88.9k/1.45 · frozen WF 8/8 · robust to 3× overnight costs · corr
    0.055/0.254 to the legal legs. **Next gate per R6d = formal Auto-Validate (single file, app-
    validatable) + paper-forward leg — OWNER SIGN-OFF REQUESTED.** Honesty note for that run: the
    2025-06→2026-06 year was already loaded in triage; only the ~6-week tail past 2026-06-30 is
    fresh — judge on WF folds + forward paper, per the #234 precedent.
  - Tally: 15 rounds · 5 public sources exhausted · the falsification literature still agrees.

- **2026-08-15** — **§1A funnel vs §1E matrix disagreement fixed (index.html).** RAW pill bug: `_crV` preferred `_champTot` (all-trades total, = `gate_validate.ungated_full.total_pnl`) over the WF-crowned candidate's own lockbox-stitched equity whenever a crown existed — now always uses `_endOf(crownedC)` when `crownedC` is non-null, `_champTot` only as a legacy fallback with no crown at all. Labeling bug: the funnel/explorer chart drew every hybrid/tilt/hybrid-recycle candidate at full opacity in the same shaded family hue, so the crowned member (`_bestHybC`/`_bestTiltC` via lockbox MAR `_hRc0`/`_tRc0`) never stood out from its siblings even though the pill/key priced only that one line — non-crowned family members now draw at reduced opacity (stroke-opacity 0.3) so the visually-prominent curve always matches the priced one. Enhancement: the funnel key rows for TILT/HYBRID/HYBRID ♻ now show the picking lockbox MAR in their hover title (" · LB MAR n.n×"), previously invisible anywhere in the UI. Gate/tilt pill computations were audited and already used their own dedicated sources (no `_champTot`-style fallback), so no fix needed there.
- **2026-08-13** — **Runner Firestore doc-size guard + chunked sync_runs** (api/runner.py). Trigger: job `backtests/g2iIT39Xnfuxcc69keQw` failed with `InvalidArgument: 400 Document ... size (1,114,777 bytes) exceeds the maximum allowed size of 1,048,576 bytes`, and because the write's exception was swallowed by the watch loop's catch-all, the job was left stuck on `status='running'` with its result never saved (a separate startup `sync_runs` batch also blew Firestore's 10 MiB request cap: `11,534,336 bytes`). New `shrink_to_fit()` shrinks any oversized job/run doc in stages — (1) downsample every equity/curve array to ≤400 points, (2) cap per-config population arrays (dist/points/top/equity_top) to the top-N configs by PnL/score, (3) last resort, drop the heaviest non-protected field entirely — champion stats + WF/lockbox numbers are never touched. Applied to both single-doc save paths (the job doc in `FirestoreQueue.run_once`, the Runs-history doc in `_persist_run`). The job-doc write additionally goes through `_save_job_doc()`, which falls back to a protected-fields-only doc and finally a bare status/error doc if the guarded write STILL fails — a job can no longer be left stuck on `running` from a save failure. `sync_runs` now chunks its batch commits by bytes (≤9 MB) in addition to the existing 400-doc cap.
- **2026-08-13** — **Item #36: runner job-queue + command polling converted to Firestore on_snapshot listeners** (api/runner.py). Main watch loop now blocks on an event set by the listener callback instead of re-querying `status=='queued'` every `--interval` tick; a 600s backstop poll still runs underneath (and logs if it finds something the listener missed) so a wedged watch channel can never permanently stall job pickup. Falls back automatically to the old fixed-interval polling if listener setup fails or never confirms alive within 15s ("queue listener: FAILED -> polling every Ns" vs "queue listener: ON (backstop poll 600s)" at startup). Cuts ~5,800 idle Firestore reads/day. `--interval` stays meaningful as the fallback poll cadence.
- **2026-08-13** — **Both pinned ENGU-Q validates LANDED: #226 ETH FROZEN = PASS 5/5 and continuous-clean
  → formally certified as the PRIMARY DEPLOYMENT CANDIDATE; #227 = the visible #149 baseline card.**
  • **#226 (ENGUQ_1M_ETH_FROZEN_1_0, 24h tape, zero optimization):** PASS 5/5 (PBO/DSR n/a — pinned run,
    no selection to test), WF 7/8 folds (wfe 2.62). Continuous cross-check PASSES (last entry 2026-06-26,
    no stuck position). Card/reload LB 212 tr / $90,338 / PF 1.42 vs honest continuous LB 188 tr /
    $98,488 / PF 1.49 — good agreement, both healthy. Full window 2843 tr / $434,721 / PF 1.33 /
    DD $50,420. Combined with the leak audit (no look-ahead) and the overnight repricing (the RTH champion
    loses $178,340 to a real 24h stop; ETH manages the night), **this is the only ENGU-Q variant whose
    backtest matches live behaviour.** Remaining gate before adoption: paper-forward leg (24h feed wiring
    + NT capture running). Note stamped on the run.
  • **#227 (ENGUQ_1M_149F_1_0, RTH baseline, window→2026-07-16):** PASS 5/5, WF 7/8 (wfe 1.90),
    continuous-clean (last entry 2026-07-15). Card/reload LB 141 tr / $66,262 / PF 1.31 vs honest
    continuous LB **90 tr / $44,333 / PF 1.27** — the reload INFLATES this one (warm-up-free restart
    takes extra trades); both numbers stamped on the card. Full window 2054 tr / $453,532 / PF 1.39 /
    DD $65,635. Newest 12 months = the champion's weakest LB yet (PF 1.27 vs 1.44 prior window), and the
    certified numbers still assume NO overnight stop.
  • The reload-vs-continuous divergence has now been measured on 4 runs (invents on #198/#223, inflates
    on #227, roughly agrees on #226) — the proposed continuous-cross-check hard gate + warm-started
    reload remains the top engine fix.
- **2026-08-12 (evening)** — **Overnight blind spot PRICED: a genuine 24h resting stop costs the #149
  champion −$178,340 (−37.4%); no cheap fix recovers it; the ETH branch is the structural answer.**
  Full re-simulation (stop trajectory rebuilt bar-by-bar, verified 100.00% against the engine's own
  exits, parity n=2048/$477,520.82 exact; window ≤2026-06-30 because the ETH tape ends there):
  freeze each trade's stop at the RTH close, walk the overnight Globex bars, exit gap-honestly on a
  breach, forfeit the rest of the backtest PnL (no phantom re-entries → LOWER BOUND).
  • **$477,521 → $299,181 net / PF 1.41→1.29 / DD $65,635→$77,874; LB $68,322→$34,002.**
    538 trades affected (397 PnL-changed + 141 neutral): 149 worse (−$428,670 forfeited), 248 better
    (+$250,330 avoided-worse-loss). Verified independently to the cent from the per-trade arrays.
  • **Cheap-fix scan (pre-registered, IS-ranked, one LB look): ALL LOSE** to the naked status quo —
    ATR-widened overnight stops k=0.5–2.0 (best k=1.0 reaches only $305k IS vs $409k) and
    flat-before-close-if-not-at-breakeven. Tail events (up to 497.5 pts) are gap-driven; widening
    trims tails only ~3–7% per k step.
  • **Deployment menu this fixes into place:** (a) RTH champion with NO overnight stop = the certified
    $477k but naked 500-pt overnight tail; (b) RTH champion + real 24h stop = $299k/PF 1.29/worse DD;
    (c) **ETH FROZEN (clock-scaled #149) = $434.7k/PF 1.33/DD $50.4k with the overnight tape actually
    managed — beats (b) on every axis and concedes only ~9% to blind (a).** The 24h branch is no longer
    a nice-to-have; it is the only variant whose backtest matches how it would actually trade.
    Artifacts: scratchpad enguq_overnight_stop.md/.json/.pkl + enguq_recon_match.json.
- **2026-08-12** — **Fresh #149 baseline rerun (#223) is a STUCK-POSITION ARTIFACT — 2nd instance; the
  optimizer has a repeatable failure mode. Honest fresher-window baseline recorded instead.**
  Ran the three owner-requested Auto-Validates on the extended window (2010-06-07 → **2026-07-16**;
  1m/ETH masters could NOT reach today — Yahoo 1m serves 7 days and the NT capture restarted 2026-08-05,
  leaving 07-17→08-04 unreachable, so nothing was fabricated; the 2m master WAS rebuilt to 07-16).
  • **#223 (1m "new baseline") — INVALID.** Verdict WEAK 5/6 on paper, but run CONTINUOUSLY its champion
    (ema270/tl49/stop1.2/**trail_frac 4.0**/atr5) takes its LAST entry **2025-04-07 10:11** and holds to
    the data end → **ZERO continuous LB trades**. The 99 LB trades / $47,697.66 behind the verdict exist
    only in the warm-start reload. **Same date and same trail_frac 4.0 as #198** → a 4R trail never
    triggers in the 2025-26 NQ rally, so the search is REWARDED for getting stuck long. Note stamped,
    starred=0. **Proposed fix: cap trail_frac in the ENGU-Q search space and/or make the continuous-run
    LB cross-check a hard gate** (see the 2026-08-08 defect entry — this is its third confirmed instance).
  • **HONEST BASELINE (frozen #149 config, same fresher window, continuous, entry-sliced LB):**
    full **2054 tr / $453,531.86 / PF 1.39 / DD −$65,635.22 / net-DD 6.91**; IS 1964 tr / $409,198.76 /
    PF 1.40; **LB (2025-07-16→2026-07-16) 90 tr / $44,333.10 / PF 1.27 / net-DD 0.68**; last entry
    2026-07-15 — trades continuously, no stuck position. The engine's reload would have reported LB
    141 tr / $66,261.94 — inflated vs the honest 90 / $44,333. **The champion still works but the newest
    12 months are its weakest LB yet (PF 1.27 vs 1.44 on the prior window).**
  • **#224 (2m, min_trades 330) — WEAK 5/6, fails PBO 0.774.** LB 15 tr / $3,795.10 / PF 1.05 = noise.
    Continuous run clean (no stuck position). **2m closed as a candidate.**
  • ETH FROZEN pinned run (`ENGUQ_1M_ETH_FROZEN_1_0.py`, all 11 params single-valued, parity exact
    2843 tr / $434,721.12, commit 65cc4f2) still queued behind the parallel ORB job.
- **2026-08-12** — **ENGU-Q LEAK AUDIT: no look-ahead — but a material OVERNIGHT BLIND SPOT.**
  Per-decision audit of `ENGUQ_1M_1_0.py` / `ENGUQ_1M_ETH_1_0.py`: entry trigger LEGAL (trendline fit
  strictly excludes the signal bar), entry fill LEGAL-but-tight (market-on-close style; median $5/contract
  slip to next open), stop placement LEGAL, stop fill LEGAL and gap-honest (confirmed on 274/2048 exits),
  trail/breakeven OPTIMISTIC but **conservative — priced at +$31,451.18 IN FAVOUR of live** (the honest
  one-bar-delayed trail makes MORE). **The real finding:** the strategy reads RTH bars only yet **47.4%
  (970/2048) of trades hold across a session boundary**, blind to the overnight tape. Independent
  verification against the 24h master using each trade's INITIAL stop (the loosest it ever is → an
  unarguable floor): **355 of 969 overnight holds (36.6%) traded clean through their stop unseen**, worst
  300–500 pts; **$231,058 of backtest profit sits on 75 trades that a live resting stop would have cut**.
  Audit's first-order repricing ≈ **−$177k of the certified $477k**. Live implication: with a 24h stop you
  get stopped out of trades the backtest rides; without one you are naked overnight. **This is the
  structural argument FOR the ETH (24h) branch**, which sees and manages the overnight tape. Artifacts:
  scratchpad `enguq_leak_audit.md`/`.json`.
- **2026-08-12** — **Leak-compromised strategies ARCHIVED in the Library (v73.17, `ef15b3a`).** 22 files
  hidden behind the archived toggle: touch-entry ORB family (2.0/3.0 + 10 forks/3.1/3.1_125/3.2/3.3),
  the ORB_3_4 family (hidden-knob defect re-crowns the same leak), VWAP_FADE_2_0 (same-bar-VWAP exit
  leak). Kept ACTIVE: ORB_3_5 / 3_5_LD (live-legal, another session running them), ORB_3_1_125C,
  ORB_FADE_1_0, ORB_1_0, NOISE_1_0, all ENGUQ. DOM-verified 27 archived / 9 active.
- **2026-08-11** — **PRE-REGISTERED S/R gate test VERDICT: no adoption, either strategy (runs
  #218 ENGU-Q, #219 NOISE).** First honest (causal, post-leak-fix) ML tests, with the new
  dist_pdh/pdl/pdc_atr + touch_count features in the gate's feature set.
  ENGU-Q #218: RAW pre-LB $409,199 / MAR 6.66 vs gate (logistic@45) $385,710 / MAR 8.71 —
  gate cut drawdown 28% and HELD the lockbox (rec 1.59 vs 1.04) but gives up 5.7% net, so it
  fails the pre-registered "beats RAW on BOTH net $ and MAR" leg. Noted as the first
  legitimate ML risk-reducer of the program (a future sizing-up lever), NOT adopted.
  NOISE #219: RAW full-hist $322,842 (matches the audit baseline to the dollar — RAW is
  engine-fix-invariant, baseline confirmed) vs gate (logistic@55) — slightly under RAW even
  pre-LB on net $, and the lockbox read FAILED outright (gated rec 0.41 vs ungated 1.67; the
  engine's own verdict: "pre-lockbox win was likely fit"). The tier tilt's pre-LB rec 23.6
  is NOT adoptable: lockbox is confirmatory-only for NOISE and the tilt has no OOS
  confirmation — recorded as seen, dead.
  Program-level conclusion: after honest measurement the ML gate/tilt/hybrid family earns
  adoption NOWHERE (ORB: leak artifact; NOISE: OOS collapse; ENGU-Q: risk-only). RAW crowns
  + the sizing.py overlay stand everywhere.
- **2026-08-11** — **NOISE 1.0 lockbox-status contradiction settled: SPENT, confirmatory-only.**
  The docstring and the round-12/round-13 sections above previously carried stale "never
  spent" / "holdout INTACT" language from 2026-07-16/17. Settled truth: the NOISE 1.0
  family lockbox (2025-06-30 → 2026-06-30) has been read multiple times — full-window
  auto-validates runs #202/#203 rendered and analyzed the lockbox slice (the owner's own
  LB-gyration investigation 2026-08-09/10), and the 2026-08-11 pre-registered gate test
  read it again — so it is SPENT and any future read is confirmatory only, never a
  promotion path. ES-transfer FAIL (PF 1.12) stands separately; forward paper trading is
  the only remaining new-evidence path. Docstring (`augur_strategies/NOISE_1_0.py`) and
  `PAPER_TRADING.md` open item 5 updated to match.
- **2026-08-11** — **ORB touch-entry LOOK-AHEAD found — corrects every ORB/blend figure
  in this doc.** The touch-entry ORB family fills the instant price touches the range
  edge (intrabar), but its volume filter (`vol_filter=1.25`) gates on the breakout bar's
  FINISHED volume — a number that doesn't exist yet at fill time. Measured on NQ 5m RTH,
  16.1 years: ~91% of the crowned #125's edge was this leak ($360,591 net leaking vs.
  $44k-$69k on live-legal fills; the trailing-stop variant goes NEGATIVE, -$6,744).
  Blast radius: all 15 touch-entry ORB files, plus anything built on top — the ORB leg
  of the ORB × ENGU-Q 1:1 blend, so the $835,351 / $838,161 blend baselines quoted
  earlier in this doc are also NOT live-achievable as written. Inline flags added at
  each affected section. Full writeup: `ORB.md` (repo root, top banner), `PAPER_TRADING.md`.
- **2026-08-10** — **PRE-REGISTERED gate test (S/R features, causal engine) — written
  before the runs:** strategies NOISE 1.0 (champion params, NQ 5m rth db_noadj_rth) and
  ENGU-Q #149 config. Adoption bar: a gate or tilt is adopted ONLY if it beats RAW on
  BOTH net $ and MAR in the pre-lockbox window AND ties-or-beats RAW MAR on the lockbox
  slice. NOISE's lockbox is already SPENT (confirmatory only); ENGU-Q's lockbox
  gate-read is hereby spent for gate purposes. One shot per strategy; no shape shopping
  — the engine's existing candidate grid and the two pre-declared tilt shapes only.
- **2026-08-10** — **ML gate one-bar look-ahead fixed (`entry_features_causal`):** gate read
  entry-bar close at a bar filled at its open; ORB #125 gate edge was entirely the leak
  (+$59k inflated, causal gate ≤ raw); all saved GATE/TILT(model)/HYBRID stats predating this
  are optimistic and need rerun; sizing.py overlay unaffected. See §4 for the mechanics note
  and `tools/gate_lookahead_audit.py` for the measured before/after (ORB pre-lockbox gated
  $348,256/3375 trades → $288,793/3431 trades causal; NOISE full-hist gated $282,310/4345 →
  $294,327/4320 causal — NOISE actually IMPROVED, since its edge structure differs from ORB's).
  **Follow-up same day — gate-as-tilt DEAD on causal scores:** reran the pre-registered
  `tools/orb_gate_tilt.py` (ORB_3_0_ENS, 2010-06-07→2026-06-30) on the fixed engine: **0 of 12
  tilt variants clear the bar** — every tilt now loses to flat sizing on pre-lockbox MAR
  (flat 27.6; best tilt rf·linear 27.3), so the "beats flat in BOTH windows" leg fails across
  the board. The v67.1-era ORB #195 tilt result ("9 of 10 beat the cut on LB") was leak-driven.
  **CORRECTED 2026-09-02 (owner challenged the generalisation and was substantially right):**
  this test was run on ORB ONLY, and was then written into the docs as a family-wide "tilts are
  DEAD in this program". NOISE was never tested - and the very entry above records NOISE moving
  the OPPOSITE way to ORB when the look-ahead was fixed. Re-run on the NOISE crown 2026-09-02
  (`tools/noise_gate_tilt.py`, 18 cells incl. et and the avg5 consensus): still 0 adopted, but
  for a different reason - ALL 18 beat flat on pre-lockbox profit ($15k-$109k, surviving a
  top-10 concentration check) and 8 of 18 beat pre-lockbox MAR; every one fails only on the
  lockbox drawdown leg, whose best cell misses by 0.017 MAR with a bootstrap CI of [-0.57,+0.53]
  and P(better)=0.49 - a coin flip, decided by one 17-trade episode in the last six weeks.
  Two method faults in the NOISE re-run, recorded rather than buried: its bar was NOT identical
  to this one (it loosened the lockbox leg > to >= and dropped the "beat cut@50 on lockbox"
  leg), and it silently omitted the `et` model; the verifier re-ran the missing cells and the
  0-adopted verdict holds under BOTH bars. Verification harness: `tools/noise_gate_tilt_verify.py`.
  Verdict: on ORB, neither the gate CUT nor the gate TILT earns its keep once scores are causal
  — flat size-1 (plus the unaffected sizing.py overlay) is the honest champion configuration.
- **2026-08-08** — **🚨 ENGINE DEFECT: the LB verdict is computed on an INDEPENDENT WARM-START RELOAD,
  not on the continuous run — it can both INVENT and DELETE lockbox trades. Two confirmed cases.**
  `run_validate` grades the lockbox by reloading the master from `lockbox_from` with no prior history.
  Any config whose state is path-dependent, or whose lookbacks need warm-up, gets a LB verdict that
  does not correspond to trading it continuously. Confirmed in both directions:
  • **INVENTS (run #198, ETH):** continuous run takes its LAST entry 2025-04-07 and holds it 449 days
    (marked out at the final bar, worth $255,974 = 38.9% of that run's entire profit — an accidental
    buy-and-hold from 17,553; trail 4R + act 2.5R + no EOD flat on 24h bars = trail never triggers).
    Continuous LB trades = **0**; reload LB = **126 / $53,792 / PF 1.46 → "PASS"**. Closed-trade net is
    $401,360, not $657,334.
  • **DELETES (2m sample-floor rerun, min_trades=330, champion regime_len=95 / ema 200):** reload
    warm-up eats **282 days of the 12-month LB** (first reload entry 2026-04-08 vs continuous
    2025-08-20). Engine graded 9 trades / $57,439 / PF 2.19 → **verdict PASS 6/6**. Honest continuous
    LB = **38 trades / $41,130 / PF 1.34 / net-DD 0.89** — the PASS was scored on the last 2.7 months.
    Continuous full run is otherwise clean (550 tr, $436,417, DD $46,417, trades through 2026-06-29).
  **GUARD — BUILT 2026-09-05, `tools/continuous_lb_check.py`:** runs the config continuously over the
  full window, slices the lockbox by ENTRY time, prints reload-vs-continuous trade counts side by side
  with a DIVERGENCE flag, and adds the two reads that catch this failure mode early — the longest hold
  in calendar days (a runaway buy-and-hold shows up here) and the top-10 share of net. Its self-test is
  the frozen #226 control, which reproduces to the cent (n=2,843 / $434,721.12 / PF 1.332 / DD $50,420,
  re-verified 2026-09-05). Still NOT built: warm-starting the reload itself, so a long-lookback config
  is still graded by the engine on a truncated window.
  **HOW BIG IS THE DIVERGENCE, AND IN WHICH DIRECTION (measured 2026-09-05; reload = what the engine
  grades, continuous = entry-sliced truth):**
  * **ORB — exact, both ways.** #234 178 vs 178, R6 #314 168 vs 168. Flat at the close, no
    multi-session state, so there is nothing for a warm start to get wrong.
  * **ENGU-Q ETH — the reload INVENTS trades:** #226 212 vs 188, #265 83 vs 67, #309 112 vs 99,
    B14 211 vs 184, and #310 **91 vs 0**. Optimistic by +13% to +24%, and unbounded in the #310 case.
  * **NOISE — the reload DELETES trades:** #243 349 vs 375, #305 289 vs 337. Pessimistic by 7-14%,
    because the 44-session sigma needs warm-up the reload does not have.
  Both directions were in the original 2026-08-08 entry ("INVENTS" / "DELETES") and both are real —
  **an earlier draft of this paragraph claimed the reload always over-counts, which was wrong for
  NOISE and is corrected here.** The rule that survives: **on any family that holds overnight or
  reads a long lookback, the engine's lockbox is not the config's own lockbox** — re-grade before
  quoting it. Only intraday flat-at-the-close strategies are safe to take at face value. **No validate PASS is trustworthy without the
  continuous cross-check** — applies retroactively to every strategy, not just ENGU-Q.
  **🚨 IT HAS HAPPENED AGAIN, AND THIS ONE IS LIVE: RUN #310 (`ENGUQ_1M_ETH_LIM_1_0.py`, limit_atr 0.7
  / trail_frac 4.0 / regime_len 5, verdict PASS).** Continuous, entry-sliced, 2010-06-07 → 2026-06-30:
  749 trades, EV R 0.942, R / YR 46.8 pre-lockbox — and **ZERO lockbox trades**, because its last entry
  is held **449 days** to the final bar. Exactly #198's fingerprint, same duration, on today's fixed
  file. The engine graded it on a reload that invents **91** lockbox trades (PF 1.24) and stamped the
  run PASS. **90% of its pre-lockbox net is its 10 best trades** (ex-top-10: $667,719 → $64,399,
  EV R 0.942 → 0.092). Two BOOK jobs queued 2026-09-05 (`H0fOaarMU413IWNMXhRG`,
  `JCdJlmmUr2azH24RL6wM`) carry this leg at those exact params and report the program's highest-ever
  R / YR (148 and 152) — that headline is the leg's buy-and-hold, not tradeable frequency. Both job
  docs were annotated in place with this warning before they ran; neither has been cancelled — that
  is the owner's call. **Do not promote #310 or anything pooled with it until the leg is re-graded.**
  **⚠ THE #198 CASE ABOVE IS PRE-FIX AND NO LONGER REPRODUCES (2026-09-05).** #198's champion carries
  `regime_len 5`, and commit 6da54db (2026-08-26) fixed an ETH mis-scaling in `ENGUQ_1M_ETH_1_0.py`:
  the regime lookback multiplied by RTH's 390 bars/day on a 24h tape that carries 1,091, so
  `regime_len 5` meant ~1.8 days and now means 5. Same params, same window, today's file: **1,795
  trades (doc: 1,304), PF 1.76 (2.24), net $467,775 ($657,334), longest hold 156 days (449), and 100
  continuous lockbox entries (0)** — the runaway hold was in part the scaling bug, not the config. The
  DELETES case is untouched (different file). **Rule: any run older than 2026-08-26 whose params set
  `regime_len > 0` no longer reproduces from its own file — re-run it before quoting its metrics.**
  The #226 control is unaffected (`regime_len 0`), which is why parity still holds.
  **2m verdict after the honest check:** real edge, but LB $41,130 / PF 1.34 / net-DD 0.89 on 38 trades
  is BELOW champion #149 (LB $68,322 / PF 1.44 / net-DD 1.04 on 84) — parked, not a replacement. The
  sample-floor fix itself worked as designed (IS trades-per-knob 25.5→34.7, WF folds 5/8→7/8,
  PBO 0.72→0.47, verdict FAIL→PASS).
- **2026-08-08** — **ENGU-Q ML family (GATE · TILT · HYBRID) = DEAD under the house crowning rule.**
  Hybrid rows (v68.5) had never run on ENGU-Q — reran the full bake-off (gate + 6 tilts + 3 hybrids,
  #149 params, pinned window). **PRE-LB ranking is INVERTED vs LB, every time:** xgb wins PRE (tilt
  linear $838,046 PF 1.77; hybrid linear $516,800 PF 1.98) and is worst in LB (−$24,572 / −$39,332);
  logistic is last in PRE and best in LB (tilt tier $92,811 PF 1.62; hybrid linear $77,067 PF 1.59, both
  above raw $68,322 PF 1.44). Crowning on PRE — the pre-registered rule — picks xgb and loses money in
  LB. Model capacity is INVERSELY related to LB result (xgb<rf<logistic) = the signature of fitting
  noise. Logistic rows are visible only by post-hoc inspection of all 7 = lockbox shopping; if wanted it
  must be declared in advance for one fresh look. RAW #149 stays the champion.
- **2026-08-08** — **NOISE: validated band-width protective stop shipped (default off, `stop_mode`/
  `stop_k` in `augur_strategies/NOISE_1_0.py`).** NOISE had NO stop (VWAP cross only) → naked tail
  (worst trade −$15,466). Round-16 research (25 exit/stop variants, pre-registered adoption rule)
  found the winner: a stop at 1.0 × the entry bar's own band excursion — net $254.4k→$268.4k, maxDD
  −$31.2k→−$21.7k, worst trade −$15.5k→−$4.7k, MAR 8.14→12.39, reviewer-audited (baseline parity
  exact, 0 entry-bar stops, 0 optimistic fills). Family's lockbox is SPENT → paper-forward only, not
  holdout-tested; does not fix the ~6%-of-profit pre-2018 regime concentration. Research engine
  promoted `scratchpad/noise_exits.py` → `tools/noise_exits_research.py`; report copied to
  `docs/samples/noise_exits_report.md`. See §3 NOISE challenger block for the full record.
- **2026-08-08** — **Owner "test these" batch (t1/t2/t3, drivers committed to tools/): ENS-leg re-read
  on certified legs · overlay sensitivity · ETH frozen WF — all three decisive.**
  **(t1) ENS blend re-test on CERTIFIED legs:** transfer-sweep "gate-floor crown" (stop 1.75/4.0R/
  trail 12/BE 1.0) = blend $963.7k / DD −$62.8k / net-DD 15.34 — its "−21% DD" claim was a
  broken-leg artifact (DD actually +4.5% vs baseline). **File-DEFAULTS ENS (= S4: 4.5R/trail 5)
  DOMINATES risk-adjusted: $942.6k / DD −$58.5k / net-DD 16.12 / 17-for-17 / corr +0.068**
  (baseline 13.94). The ENS leg-swap candidate = the DEFAULTS config, not the crown.
  **(t2) S1 sizing-overlay sensitivity — the post-hoc caveat largely CLEARED:** S1 reproduced to
  0.04% (leg $632.1k, blend $1,109.6k / net-DD 18.92, tv-pin required for #125 parity); rolling
  rule swept {125/250/500} × {median/mean} = **6/6 cells HOLD** (net-DD 18.7–18.9, positive-delta
  years 16-17/17; lone miss = 2018 −$164 at 500/median). Implementation gotcha documented: use the
  mean-normalized weight DIRECTLY as size — routing through sized_metrics' risk-weighted rescale
  double-normalizes (+40% overshoot). Overlay remains the top blend upgrade; paper-forward still
  the adoption gate.
  **(t3) ETH clock-scaled frozen WF — PASS 8/8** (pre-registered ≥6/8, worst ≥−$25k, early-era
  points>0): parity EXACT ($434,721.12 to the cent, PF 1.332, DD −$50,420), every fold positive
  incl. 2010-16 thin folds (fold PF 1.18-1.49), folds 1-4 +3,321 pts; LB-year analog n=188 /
  $98,488 / PF 1.493 confirmed. **Candidate advances to the paper-forward ETH leg** (the
  deployable form = this frozen continuous config, not #198's reload artifact).
  Open (pre-registration required before running): overlay × ENS stack on the ORB leg.
  Upgrade menu now: baseline 13.94 → ENS-defaults 16.12 → overlay 18.92 (all 17-for-17).
- **2026-08-06** — **Blend baseline RECERTIFIED on certified legs (`tools/blend_recert.py`).** ORB #125
  + ENGU-Q `NQ_DEPLOY_PARAMS_149`, 1:1, window pinned 2010-06-07→2026-06-30: **net $837,645 / maxDD
  −$60,098 (exact to round-3) / net-DD 13.94 / 17-for-17 years / corr +0.069 / worst day −$13,797
  (exact).** +$2.3k net vs the round-3 figure = the documented master-revision tail drift (both legs
  reproduce within ±1 trade / <1%). The blend's "directional ENGU-Q leg" caveat is CLOSED — both legs
  now certified-exact.
- **2026-08-05** — **NOISE 1.0 shipped as a library plugin** (owner-directed backend-testing phase):
  frozen round-11 config as defaults, parity-gated (n=3,147/$254.4k/PF 1.31/MAR 8.14), ES-transfer
  caveat + unspent lockbox documented in-file. Not crowned.
- **2026-08-05** — **ENGU-Q "repro defect" RESOLVED — the file was never broken; the params were.**
  Root cause: `ENGUQ_1M_1_0.py`'s DEFAULT_PARAMS defaults are the ES-validated config (tl_len 34 /
  ema_len 30 / …); the NQ champion #149 uses tl_len 48 / ema_len 390 / buf_atr 0.9 / min_brk 1.3 /
  atr_len 30 / vol_mult 0.8 / stop_mult 1.0 / act_R 2.5 / trail_frac 2.5 (recovered from the
  TV-reconciled Pine port, whose defaults = #149). Every 2026-07-14+ repro attempt (incl. round-13
  G5 legs) fed ES-style params → n=3618/$276k ghosts. **Certification with the right params (NQ 1m
  RTH, 2010-06-07→2026-06-30, 0.533 cost): entries 1800/1800 EXACT vs the run-149 ground-truth
  blotter; the 244 PnL diffs sum to −$237k = the documented gap-honest restatement (by design, old
  blotter = optimistic fills); deploy (+breakeven 1.5) = n=2048 exact / maxDD −$65,635 exact / net
  $477.5k vs doc $474.7k (~0.6% tail drift from master revisions since 2026-07-13).** Canonical
  constant added: `ENGUQ_1M_1_0.NQ_DEPLOY_PARAMS_149`; warning comment on `orb_portfolio.py`'s
  ES-config ENG_CFG. Consequence: every "directional-only" ENGU-Q correlation caveat (TTIBS G5,
  round-13 G5, blend certification) can now be re-run exact on demand.
- **2026-08-05 (evening)** — **ETH formal gauntlet DONE (run #198, ENGU-Q-15): PASS 6/6 on paper — but the
  discovered champion FAILS the continuous-run deployability check; 2m full validate = FAIL.**
  ETH full Auto-Validate (ENGUQ_1M_ETH_1_0.py, 11.4h local, 200 trials, ai_rounds=0, pinned window):
  champion tl238/ema380/atr108/trail4.0/buf0.6/regime5/be1.0 → verdict PASS, 6/6 gates, IS PF 2.20
  (938 tr, 85.3 tr/param), WF 7/8 folds (wfe 2.10 anchored / 1.02 rolling), lockbox PASS 126 tr /
  $53,792 / PF 1.46, DSR 0.994, plateau 19/19, PBO 0.49. **BUT independent verification found the
  killer:** in the CONTINUOUS 16-yr run (reproduced exactly: n=1304, $657,334, PF 2.24, maxDD −$52,674)
  this config's LAST ENTRY is 2025-04 — silent for the entire lockbox period. The engine's lockbox is an
  INDEPENDENT 2025-06-30 warm-start reload (fresh-start repro = exactly 126 tr / $53,791.84 ✓), which
  masks path-dependent configs that stop trading in continuous operation. Saved to Runs as **#198 with
  the caveat note stamped, starred=0 — do NOT deploy this champion.** PROPOSED ENGINE GUARD (not built):
  before certifying, compare continuous-run lockbox-window trade count vs reload trade count; a large
  shortfall (here 0 vs 126) = auto-flag "NOT DEPLOYABLE AS-RUN".
  **The deployable ETH candidate remains the FROZEN clock-scaled #149 config** (no optimization; trades
  continuously through 2026-06-26; $434,721 / PF 1.33 / DD −$50,420; LB entry-sliced $98,488 / PF 1.49,
  n=188; blend-swap net/DD 13.95→17.06). Next certification step for it: fixed-config walk-forward (no
  discovery) + paper-forward ETH leg.
  **2m full validate FAIL** (3/6 gates: sample 25.5 tr/param < 30, folds 5/8 < 2/3, PBO 0.72 "likely
  overfit"; discovery also crowned a different config than the reduced-protocol one). RTH timeframe map
  final: 1m PASS (#149) · 5m PASS (#146) · 15m WEAK · 2m FAIL · 3m FAIL(sample). 2m master stays
  registered (id 42) for reference.
- **2026-08-05** — **Challenger round 15: Mesfin (2026) GMM regime-state signals fail causal reconstruction
  on 16y NQ (paper cells: MAR 0.17 and −$59.5k; W2 fires 20–25× the published trade count → undisclosed
  pipeline). Fourth online sweep closed; 0 beat ORB across 15 rounds.** Detail §3.
- **2026-08-05** — **Challenger round 14 (owner: "find more strats online and test them"): fresh
  2025–26 web hunt → 2 mechanically-new candidates, both closed with evidence, 0 builds.** The
  published OVERNIGHT DRIFT replicated on our ETH masters (NQ +0.75 pts/night pre-2021 in the 2–3am
  window) but sits BELOW the 0.783-pt overnight cost line even in its best era, is ~zero post-2021
  (matching the authors' own 2026 "Disappearing Overnight Drift" follow-up), and nets −$16k/15yr at
  1 lot → closed without a strategy build. Push-response (arXiv 2511.06177) = tick-scale,
  unimplementable at 1m. New falsification papers (2605.04004, 2605.17724) independently confirm the
  program's graveyard. Detail §3 round 14; tool: `tools/r14_overnight_check.py`.
- **2026-08-05** — **Param-library transfer sweep (3 tests, 1 win / 2 kills).** (1) **Blend
  leg-upgrade WIN (measurement):** ORB×ENGU-Q 1:1 blend with the ORB leg swapped #125 single-lot →
  `ORB_3_0_ENS.py` gate-floor crown = net +$125k (+19.6%), max DD −21%, MAR 5.46→8.29, identical
  reproduced ENGU-Q leg on both sides (window 2010-06-07→2026-06-30 pinned; absolute $ not
  comparable to the $835k headline until the ENGU-Q repro defect is fixed). Awaiting owner call to
  re-baseline the book. (2) **Risk-parity sizing on ENGU-Q 1m: DEAD** — pre-registered rp probe
  (caps 3.0/2.0) cuts net 33% full-history / 51% last-12mo and worsens the recent DD; ENGU-Q's big
  winners live in its wider-risk entries. (3) **2-lot ensemble on ENGU-Q 1m: FAILED validate** —
  new fork `ENGUQ_1M_ENS_1_0.py`, runs #196/#197 both FAIL (PBO + luck), search drifts to
  vol_mult 0 / target 8R; note `discover:'none'` does NOT constrain a validate to the grid presets
  (identical run to 'auto' with cache replay). Details: PARAM_LIBRARY.md ideas 7/9/10.
- **2026-08-05 (correction)** — **Round-6 2m/3m nets: the t1 jsons were RIGHT; the supervisor's "cost fix" was the error.**
  engine.py `_apply_costs` rewrites each trade tuple's pnl (nt[2] −= cost_pts) before saving, so run_auto-path
  tuples are ALREADY cost-netted; subtracting 0.533 again from them double-counts. Corrected canon: **2m
  $388,719.58 / PF 1.809 / DD −$41,791 / MAR 9.30 (712 tr), LB $39,893 / PF 1.476 (n=41)**; 3m (200-trial)
  ≈$480.5k but still FAILS the sample gate (n=266, LB n=15) — verdict unchanged. Strategy-DIRECT calls
  (paper_forward pattern) return RAW tuples and DO need the external −0.533 — both conventions are correct
  in their own path; know which path produced your tuples. All other Round-5/6 numbers used the
  strategy-direct path and are unaffected. Caught by the 2m-registration executor's parity stop.
- **2026-08-05** — **Round 6: ENGU-Q expansion push — ETH (24h) session-scaled config = the find; ES/gate/tilt dead.**
  Owner directive: push ENGU-Q on any param/config/timeframe built around the validated core. All tests
  window-pinned 2010-06-07→2026-06-30, entry-sliced lockbox 2025-06-30→2026-06-30, parity-gated, verified
  independently (three agent reporting errors caught: ES lockbox exit-sliced → corrected entry-sliced flips
  its LB PF 1.57→1.195; t1 2m/3m json nets omitted the 0.533-pt cost (~$10.66/trade); 3m first saved a
  5-trial smoke as the result — rerun at 200).
  **R6d WIN (candidate): ETH session-scaled transfer.** #149 params frozen, time-lookbacks × (1380/390≈3.54)
  (ema 1380 / tl 170 / atr 106) on NQ 1m ETH (5.44M bars): $434,721 / PF 1.33 / maxDD −$50,420 / MAR 8.62,
  LB (n=188) $98,488 / PF 1.49 — clears all pre-registered triage bars with ZERO tuning. Robust to 3×
  overnight-leg cost (PF 1.33→1.30). Corr to RTH champion 0.26 daily / 0.51 monthly. Blend SWAP (ORB flat +
  ETH-ENGUQ instead of RTH-ENGUQ): net $838k→$795k (−5%) but maxDD −$60.1k→−$46.6k (−22%), net/DD
  13.95→17.06, losing years NONE. Overnight-exit bucket is a net DRAG (−21% of net) → "freeze trail
  18:00–09:30" flagged as an untested refinement. RAW (unscaled) params on ETH = NOT interesting (PF 1.09).
  Next gate: full Auto-Validate on ETH + paper-forward leg before any adoption.
  **R6e PARTIAL: 2m promising** (reduced protocol: 200-trial IS-only Bayesian + one LB look, no WF/gates):
  cost-corrected $381,130 / PF 1.78 / maxDD −$42,111 / MAR 9.05 (712 trades), LB $39,456 / PF 1.47 (n=41);
  optimizer picked regime_len=100 (the daily gate 1m rejected). Earns a full validate. **3m FAILS the
  sample gate:** 200-trial champion $477,653 / PF 2.16 but n=266 (<330 = 30×11 params), LB n=15 — dropped.
  **DEAD: ES transfer** (IS PF 1.09 and corrected LB PF 1.195 both < 1.2 bar; corr 0.70 monthly to NQ leg —
  no diversifier value; edge is NQ-specific); **ML meta-label gate** (xgb@0.45 crowned pre-LB: PF 1.87 /
  MAR 15.6, 4/4 sub-windows consistent — then LOCKBOX −$32,550 vs ungated +$68,322: do not deploy);
  **15m-confluence tilt** (diagnostic INVERTED: counter-15m entries carry the edge, IS PF 1.63 vs 1.05
  aligned — deepest-pullback entries are the good ones; but the pre-registered 1.5×/0.5× tilt cleared IS
  and LOST on LB $68.3k→$51.6k — rejected).
  **PARKED: config-level diversification is real** — the fast-trend alt champion (ema 90) shares only 7.1%
  of entries with #149, daily corr r=0.085; but its own LB evidence is n=8 and its causal test reads
  "≈ market exposure" — needs its own full validation before any ensemble.
  **Round meta-lesson: 3 IS-pass→LB-fail events in one round** (gate, tilt, ES). ENGU-Q's edge resists
  trade-slicing (filters/tilts/gates); it survives RELOCATION (session, timeframe). Artifacts: scratchpad
  enguq_es_transfer.* / enguq_gate_ensemble.* / enguq_eth_triage.* / enguq_tf_confluence.* / t1_*.
- **2026-07-24** — **Round 5: PARAM_LIBRARY sweep — sized-ORB blend candidate found (+32%, all 17 years).**
  > ⚠ 2026-08-11: the ORB #125 baseline this round is parity-gated to ($360,640.26) is the
  > leaking vol-filter number — see banner at top of doc / `ORB.md`.
  Five pre-registered tests off PARAM_LIBRARY's untested cells, window pinned 2010-06-07→2026-06-30
  (July backfill excluded), lockbox 2025-06-30→2026-06-30 verdict-deciding, all parity-gated to the
  certified baselines (ENGUQ n=2048/$477,520.82 raw-mark; ORB #125 n=4064/$360,640.26 exact).
  **S1 WIN (candidate, not yet adopted): the validated ORB sizing overlay (rp cap3 × time 2/1/0.5 ×
  side L0.5/S1.5, sizing.py) applied to #125 with era-local rolling risk normalization (trailing
  250-trade median risk, exposure-matched mean 1.0) lifts the ORB leg $360,640→$631,805 (MAR 38.6→88.8,
  leg DD −$9.4k→−$7.1k) and the 1:1 blend $838k→$1,109k net / DD −$60.1k→−$58.7k / net/DD 13.95→18.91 /
  lockbox-yr $183k→$222k, positive delta in EVERY of the 17 years, losing years NONE. Micro-tradeable
  (10-MNQ units) within 0.1%; weights p95 3.2×/max 7.9× but worst sized loss −$2,660 < baseline −$4,836
  (risk equalized by construction). Caveat: the specific rolling-normalization rule was fixed post-hoc
  after the naive global-fit exposed a points-scale drift artifact (NQ price level ~4×) — parameter-free
  (median), insensitive, but adopt via paper-forward tracking first. A global-fit (2010-anchored) sizing
  is NOT recommended: it concentrates gains pre-2020 and loses to baseline 2022/25/26.
  **S4 runner-up: ORB_3_0_ENS 2-lot exit ensemble as blend leg** — blend $943k / DD −$58.5k / LB $197k,
  all-axes better than book but dominated by S1; overlay×ENS stack untested (needs own pre-registration).
  **DEAD/REJECTED: S2** ENGUQ risk-parity (FULL/IS MAR doubles but lockbox collapses $68.3k→$1.1k — same
  points-scale artifact, and ENGUQ's per-trade risk_pts ~3× in LB era; global rp = de-facto de-levering
  of modern trades); **S3** ENGUQ time-of-day tilt (pre-registered ratio rule: IS PF first-hour 1.60 vs
  late 1.16 = 1.37 < 1.5 bar — not adopted); **S5** ORB breakout_buf (every cell 0.05–0.30 worse on LB
  MAR/PF, no plateau — matches pre-registration; settles the library's open cell as DEAD).
  Artifacts: scratchpad orb_upgrades_* / enguq_sizing_* / orb_roll_overlay.pkl. Also flagged:
  find_master('NQ','5m','rth') is ambiguous (db_noadj_rth vs tv tie → alphabetical pick fails #125
  parity by 1 trade) — pin source='tv' for ORB comparisons, registry dedupe worth a fix.
- **2026-07-23** — **§7 item 10 SHIPPED (v64.30) + run #174 = the new fully-loaded test doc.**
  Full config population saved: curve per recorded config (int, ≤110 pts, 400-curve work cap,
  400 KB byte guard), dist rebuilt post-expansion (fixes the 73-vs-171 divergence 4B showed),
  `equity_top_cap`+`n_evaluated` honest counts (n_combos = trials×2 = estimate). Run #174
  (third pinned #170-window rerun, champion bit-identical, ♻ 97.2% reuse, ≤9.5 min): 171/171
  curves, dist≡points≡n_evaluated=171, 245 KB doc, item-18 gate curves + wf_alt_folds + the
  v64.19 WF/LB slice fields all present — supersedes #173 for UI verification.
- **2026-07-22** — **§7 open item 10 ADDED (owner-approved): save the FULL config population**
  (equity curves for every tested combo + full dist / points, int-rounded + downsampled to
  respect the 1 MiB run-doc cap) so report charts 2A / 4B can show every tested config
  instead of top-50 / 73-sample views.
- **2026-07-22** — **§7 item 8 COMPLETE (v64.23): chart 3B GATE EQUITY shipped — item CLOSED.**
  New `gateEquityHtml` in index.html renders the overlay in RESULTS §3 under the before/after
  cards, replacing the "coming once the engine saves both curves" placeholder; graceful re-run
  note on curve-less runs. Verified against run #173 by running the served function on the real
  doc curves in the deployed page (finals ≡ Firestore; geometry asserted). Engine v64.13 +
  production data (#173) + chart v64.23 = the full ledger-item-18 pipeline done.
- **2026-07-22** — **§7 open item 9 ADDED (owner-approved): per-section regime buckets**
  (`regime_is` / `regime_wf` / `regime_lb` alongside the existing whole-run `regime`) so the
  report 1F card can show whether the regime profile survives out-of-sample. Engine + runner
  halves specified in the brief; UI half waits on the data.
- **2026-07-22** — **§7 item 8 DATA LIVE IN PRODUCTION: run #173 carries the gate curves.**
  Same-window+master rerun of #170 (pinned 2010-06-07→2026-07-16, `NQ 5m RTH - no-adj`) queued via
  the backtests channel and completed in 9.5 min (♻ 97.2% trial reuse vs #170's 22.5 min cold —
  first big validate-rerun win for the §5 trial cache). Champion params + headline PnL IDENTICAL to
  #170 (window-pin rule held; engine changes proven purely additive). Doc now has BOTH missing
  blocks: `gate_validate.equity` (n=692, 300 pts/curve) and `wf_alt_folds` ×8 rolling (1C toggle).
  Chart 3B + the 1C ANCH/ROLL toggle can now be built against run #173.
- **2026-07-22** — **§7 item 8 ENGINE HALF SHIPPED (web v64.13): gate equity curves saved.**
  New shared `analytics.downsample_curve` (≤300 pts, last point exact, flat lists — Firestore-safe;
  built shared so §7 item 7's model-picks overlay reuses it). `ml_gate.gate_trades` now emits
  `summary.equity {cum_ungated, cum_gated, n}` on the shared trade-sequence grid (gated steps flat
  on skipped trades); `gate_validate` attaches the same at `out.equity` for the chosen candidate,
  full span incl. lockbox, even on the "ungated wins" verdict. No runner change (blocks copied
  wholesale). Verified: NQ 2022+ single-gate finals ≡ totals; bake-off branch populated; 41 sibling
  contract tests pass. Runner restarted → curves on all NEW gate runs. UI half (chart 3B) = redesign
  ledger item 18, pending. *(Implementation by Sonnet subagent, supervisor-reviewed.)*
- **2026-07-22** — **§7 open item 8 ADDED (owner-approved): ML-gate before/after equity curves.**
  Engine brief for saving downsampled gated + ungated champion equity curves out of
  `ml_gate.py _summ` so the run report can draw the gate-value overlay (chart 3B). Also of note
  (shipped same day, runner side): `api/runner.py` was silently dropping the engine's
  `wf_alt_folds`/`wf_alt_mode` (the comparison walk-forward scheme's per-fold rows) when saving
  runs — fixed, runner restarted; saved validates made before 2026-07-22 (incl. #170) need a
  same-window re-run to backfill their 1C anchored/rolling toggle.
- **2026-07-20** — **#91 extrapolation guard + #94 verdict power SHIPPED (engine + web v62.1):**
  every 2L model pick is now graded against the ACTUALLY-SAMPLED territory (`terr` column:
  ⚠ extrapolated / ◌ thin / blank = solid; tree models cannot predict beyond what they saw), and
  the QRF steering brain gives out-of-range candidates NO exploration bonus (σ→0). The run report
  gains a 📏 verdict-power line under the lockbox: minimum detectable per-trade edge (one-sided
  α=0.05, 80% power) vs the champion's own optimize-window claim → POWERED / UNDERPOWERED.
  Full suite 453 passed. Both are new-runs-only (old reports render unchanged).
- **2026-07-20** — **#88 OOS-checked selection DEMONSTRATED (run #168):** the #167 job re-run
  (500 steered trials, pinned window 2010-06-07 → 2026-07-16, `select_oos_topk=5`). The IS-max
  candidate — ibs_entry 0.3 / hold_cap 6, the very config #167 crowned — was DETHRONED
  (`is_max_crowned=False`): anchored-fold OOS arbitration crowned 0.4 / hold_cap 8 instead, and
  the one-look lockbox paid **$87,936 PF 1.56 (59 trades) vs #167's $35,083 PF 1.21** — ~$7.5k of
  in-sample given up for +$52.9k of holdout. Top-5 candidates + downsampled equities persisted
  (feeds the future 1A-style overlay, #88b). TTIBS itself stays CLOSED — this run tested the
  machinery, not the strategy.
  the 2L bake-off now runs 5 models (pyGAM added, `c12ad0d`); the knob screen adds a permutation
  vote + a planted random-noise probe with per-knob margins (`12224a1`); and **P2 GP-steered
  sampling is ON for Auto-Validate** (`fadd227`, validate.py Stage A) after passing the
  pre-registered 2-family acceptance A/B at equal budget/seed with the lockbox held out —
  TTIBS: steered found a +8.6% better IS optimum (21,440 vs 19,738 pts); ORB 3.1 (12-knob
  intraday surface): +66% (24,002 vs 14,418 pts); 0 GP-fit fallbacks in either. Steering
  changes how well the search maps the surface, never what passes — WF/lockbox gates unchanged.
  Full design + evidence: docs/SURROGATE_DISCOVERY_DESIGN.md.
- **2026-07-18** — **Param-discovery pipeline upgrade (#25–#30, owner-driven from the TTIBS 2C PDP
  observation that knobs peaked at their tested-range edges still rising):** (1) **boundary-peak
  detector** in `pdp_plateau` (5df5a76) — any numeric knob whose smoothed optimum is pinned at the
  min/max tested value and still rising is flagged `search_truncated`, stored on grid/auto/validate
  runs (validate previously DROPPED `plateau_pick` — also fixed); (2) **2C panel badge** (web v58.4,
  4736cbe) — amber ⚠ per-knob + panel banner, with a client-side fallback so it renders on older
  saved runs (live-verified on TTIBS #161: 3 knobs flagged); (3) **auto-expand-and-resample**
  (b6261de) — a flagged knob's range auto-widens (+50%/round) and re-samples until the curve tapers;
  (4) **logical `hard_min`/`hard_max`** DEFAULT_PARAMS convention (817698d, TTIBS first: ibs_entry
  ≤0.5 = strategy-identity line, mon_drop ≤0.10, hold_cap ≤20) so expansion roams the meaningful
  domain, not an arbitrary cap; (5) **iterative joint expansion** (5efd98f) — coordinate-descent
  re-flags ALL params each round, chasing knobs UNLOCKED by another's widening (proven on TTIBS:
  hold_cap emerged mid-run, tapered interior at 10; converged in 2 rounds), bounded by a permanent
  no-re-add set + global-round cap. All IS-only — the lockbox deploy gate is unchanged. NOTE: the
  plateau model remains ADDITIVE 1-D (no true interactions); the proposed fix is
  `docs/SURROGATE_DISCOVERY_DESIGN.md` (#31, 8d1b62e) — multi-surrogate bake-off (quadratic/RF/
  XGBoost/GP, CV-scored, per-model cards, ground-truthed picks) — awaiting owner go on roster/deps/
  phasing.
- **2026-07-17** — **Challenger round 13 (owner-directed TV top-boosts sweep): 12 most-boosted
  TradingView strategies pulled verbatim, ported (`augur_strategies/` — BBRSI, MACD200,
  SUPERTREND_3_0, MACDRSI, PMAX, HULL, AOSTOCH, GOLDX, FLAWLESS, EMAX, ICHIHULL, RSIDIV), and
  triaged across NQ/ES 1m+5m under house rules — 0 of 12 survive; all lockboxes sealed.**
  As-shipped configs flat-to-negative (top-boosted BBRSI −$171k NQ 5m); every refined best-corner
  = the same long-only drift shelf (MAR ≤ 7.8 < 8 bar); ICHIHULL's TV fame = `security()` repaint;
  SUPERTREND family verdict settled (no honest edge). Boosts ≠ edge, now measured. New running
  record: `TV_SWEEP.md`. Tally 13 rounds / ~2,250 configs / 0 beat ORB. Detail §3.
  *Addendum (same day):* round-13 artifacts made durable for individual pickups — driver
  `tools/r13_triage.py` + all grid/gate JSONs in `tools/r13_results/`; `TV_SWEEP.md` §4.2 KPI
  matrix + §5 pickup guide (ranked: EMAX 20/100-long → BBRSI 16/50-long → PMAX SMA20×2-long;
  stage-2 battery pre-registered incl. a new mandatory always-long drift baseline B0).
  *Deep-tune addendum (item 18, `tools/r13_deeptune.py`):* owner asked whether the promising
  ones were tuned with our BEST tooling, not just as-shipped + small grid. Ran the real
  Auto-Optimize search (`augur_engine.auto` sampler over full param ranges, 400 trials) on the
  **top 3 × all core-4 (NQ/ES × 1m/5m)**, lockbox HELD, champion selected on TRAIN(75%) then
  scored on honest OOS(25%). **0 of 12 pass** — the optimizer hits MAR 8.8–15.2 in-sample and
  every one collapses to OOS MAR ~0.4–3.5 (best = EMAX NQ 5m 3.54, still < half the bar). Textbook
  overfit; the grid had already found the honest ceiling. Verdict holds under best tooling;
  **round-13 lockboxes closed unspent.** Detail: TV_SWEEP.md §4.3.
- **2026-07-16** — **Paper-forward Phase 1: `tools/paper_forward.py` — dual-leg signal log + status page, VIX log column, gap-skip rule, stale-data guard.**
- **2026-07-16** — **ENGU-Q Round 4 (Monte Carlo sizing, cost stress, 5m restate = size-knob not diversifier, w=1.0 DD-optimal, stop/overnight/cooldown/event descriptives — zero config changes).**
- **2026-07-16** — **Challenger round 12: NOISE-2 (wide-band Zarattini envelope) = the program's strongest
  challenger — regime-healthy on NQ (MAR 8.14, 2010–17 positive, corr 0.22), passed 4/5 pre-registered
  battery gates (WF 5/6 · neighborhood · family · bootstrap P=0.0000) — then FAILED ES transfer (PF 1.12).
  No lockbox fired; shelved with holdout intact.** DRIVE closed permanently. Tally 12 rounds · ~2,000
  configs · 0 beat ORB. Detail §3.
- **2026-07-16** — **Engine fix (web run #160 → #161): `run_auto` never passed bar timestamps (`index`)
  to index-aware strategies** — TTIBS/REPLAY returned None on every trial, so Auto-Optimize/Auto-Validate
  on them degenerated to 0 valid configs (#160: FAIL 2/5, IS PF 0.00, $0, empty top-configs). All six
  evaluator sites in `augur_engine/auto.py` now mirror `engine.run_backtest`'s declare-and-pass pattern;
  verified with an 8-trial run_auto (real champion returned); runner restarted. Corrected **run #161
  Auto-Validate (XL, 18-mo lockbox): PASS 7/7, IS PF 1.97, lockbox HELD +$86.3k / PF 1.55** — read with
  the round-7 addendum caveats (close-fill champion, different holdout, G3–G6 never applied): the
  pre-registered round-7 one-shot FAIL remains the family verdict. Legacy `optimizer.py` has the same
  missing-index pattern (line ~2117) — noted, not fixed (web pipeline is canonical).
- **2026-07-15** — **Round 11 (web deep-dive round 2 + ORB conditioning diagnostic): EMPTY, decisively.**
  Untapped sources (Quantpedia/Alvarez/Quantifiable Edges/Davey/fresh SSRN-arXiv) yield nothing; a May-2026
  arXiv falsification series independently replicates our graveyard on MNQ 5m (14 families, none pass).
  ORB blotter sliced by VIX/term-structure/DOW/FOMC-CPI-NFP/put-call: **NONE graduate** — the clean VIX
  pattern (PF 2.06→1.31) is ALREADY harvested by the §5.6 risk-parity overlay (stop distance rises 3.5×
  with VIX); Wednesday weakness = 86% FOMC contamination (DOW-uninformative CONFIRMED); FOMC-day PF 1.30
  banked as a watch item (p=0.904). Every mean-shift delta fails permutation. Remaining levers: more
  instruments (owner data decision) · order-flow ~Oct 2026 · owner ideas. Detail §3 round 11.
- **2026-07-15** — **Challenger round 10 (web deep-dive): NOISE (Zarattini intraday-momentum envelope) —
  real mechanism (54/54 net-positive, corr 0.22 vs ORB), wrong regime (all top-5 REGIME-CONCENTRATED,
  three negative 2010–17, replicating the paper's own caveat). Best MAR 6.90 — no bar cleared.** Web fully
  swept twice; tally 10 rounds / 24 families / ~1,820 configs; no live challengers. Detail §3.
- **2026-07-15** — **Round 9 independent replication: a parallel 216-config fixed-band GAPFADE build reaches
  the same DEAD verdict (0/36 plateaus; wide bands fail regime-spread, IBS-conditioned cells fail
  year-concentration; best economics ~$1.8k/yr).** ⚠️ Side-split CONFLICTS with the ATR-banded run (this
  one: shorts carried 83%; that one: longs) → GAPFADE downgraded to side-agnostic noise in the
  meta-finding; TTIBS/CALENDAR/SWING still support long-only-buy-weakness. New research file
  `GAPFADE_1_0.py`; GAPFADE lockbox not spent. Detail §3 round 9 (replication entry).
- **2026-07-15** — **Challenger round 9: GAPFADE dead (MAR 0.11 — long leg +$33k, short leg gives it back);
  CALENDAR turn-of-month drift real but tiny (MAR 2.19). Web shortlist fully dispatched; with TTIBS's
  lockbox FAIL (round 7, same day) no live challengers remain.** Meta-finding confirmed 4 ways: daily-scale
  edges here are long-only buy-weakness; all short-side mirrors die. Tally 9 rounds / 23 families / ~1,770
  configs · 2 lockboxes spent. Detail §3.
- **2026-07-15** — **Round 7 lockbox one-shot: TTIBS FAIL — n=16, net −$44,320, PF 0.44 in the held-out
  year (no blowup: worst −$20.7k inside the −$25k floor). Family closed, lockbox spent.** Banked notes
  (not re-tune licenses): ES same-config was +$11.6k/PF 1.34 in the identical window; signal rate halved.
  TTIBS 1.0 stays 🔬 research, champions unchanged. **GAPFADE enters triage as round 9** per the owner's
  keep-hunting directive. Detail §3 round 7.
- **2026-07-14** — **Round 7 stage 2: TTIBS passes EVERYTHING — WF 6/6 frozen folds (WFE 1.99; the test
  DRIVE failed at 3/6), ES transfer PF 1.695 no-refit, t=3.94, DSR 0.96 — and exposes a pre-existing
  ENGU-Q reproducibility defect** (deploy config can't be rebuilt from `ENGUQ_1M_1_0.py`; even the run-149
  blotter's first trade never generates; fix leads = runs DB params + today's Pine session). Blend read
  directional until fixed: 3-leg net/DD 6.36 vs 4.16, losing years 3→2. TTIBS lockbox still sealed;
  order = fix ENGU-Q → certify blend → owner sign-off. Detail §3 round 7 stage 2.
- **2026-07-14** — **Challenger round 8: SWEEP (prior-day stop-run reversal) dead (best MAR 2.78, setup
  fires on 3–7% of sessions); LDM-0DTE probe ARTIFACT-CLOSED (placebo-controlled — the late-day edge was
  the 2020–22 COVID window, not 0DTE structure).** Tally 8 rounds / 21 families / ~1,700 configs; champions
  stand. Detail §3.
- **2026-07-14** — **Challenger round 7: TTIBS 1.0 (daily IBS buy-weakness, long-only, from the web
  "proven strategies" sweep) SURVIVES its pre-registered triage — first family past that bar since round 1.**
  n=442 / $307k / PF 1.82 / MAR 12.3 on next-open fills, all 6 gates pass on a 4-of-6-cell plateau
  (ibs_entry 0.20–0.30, hold_cap must be 6 — shorter holds are ENGU-Q-in-disguise, corr 0.44). 2022
  profitable (+$20.7k). WF + ES transfer + exact-repro corr + blend read queued; lockbox sealed. New file
  `augur_strategies/TTIBS_1_0.py`. Champions unchanged until WF says otherwise. Detail §3 (round 7).
- **2026-07-14** — **Challenger round 6 (final): GLOBEX overnight session (MAR 2.27, artifact+regime-flagged),
  WEEKLY ORB (3.82), and overnight RELAY (1.08) all dead — 0/156.** Program final tally 6 rounds / 18
  families / ~1,650 configs: the OHLCV edge inventory is fully claimed by ORB 3.1 / ENGU-Q; next edge
  requires the order-flow data (§7). Detail in §3 (challenger section).
- **2026-07-14** — **Sizing overlay live-wired (ORB.md item 4 DONE, web v55.6/v55.7) + first order-flow
  probe (verdict: keep collecting).** Run-report SIZING OVERLAY card now has adjustable lever toggles
  (rp / time-tilt / side-tilt + cap), defaults = the validated config; post-deploy verification caught a
  pre-existing gate bug that had hidden the card on all filename-style ORB runs (fixed v55.7, verified
  live on run 157). Order-flow delta probe on ~113k 10s bars: real but tiny short-horizon MEAN-REVERSION
  signal (~6× noise floor at 10s, gone by 3 min, untradeable at cost) — data collection continues; see §7.
- **2026-07-14** — **ENGUQ Pine port + first TV reconciliation (`pine/ENGUQ_1M_1_0.pine`).** Pine v5
  port of the 1m trendline-break strategy (defaults = run 149's config; `volMult` default 0 = the
  cross-check setting — TV's volume feed ≠ Databento, so the gate is validated separately). Reconciled
  vs a TV deep backtest (NQ1! 1m RTH, 2023-07-18→2026-06-30, vol off): **403 vs 400 trades, 317 matched,
  84.5% of matched EXACT (|ΔPnL| ≤ $5)** — entries at bar close reproduce to the cent (validates the
  `ta.linreg` trendline indexing + SMA-ATR + trailing exits). Matched-PnL Δ −$30.4k concentrates in ~36
  monster-move days = the documented **1-bar trailing-stop timing gap** (engine ratchets+checks the stop
  same-bar; Pine applies it next bar — e.g. 2025-04-09 engine +$589 vs TV +$26,284). Unmatched are
  near-symmetric (86/83) and **67% cascade-explained** (multi-day positions desync after one divergent
  exit — one side re-enters while the other still holds) + 4 warmup + feed knife-edges. Engine remains
  authoritative on exits. Not yet TV-tested: `vol_mult=0.8` (the run-149 gate) and anything pre-2023
  (TV has no older 1m data). Browser-automation note: blank TV charts in driven tabs = background-tab
  paint suspension (`document.visibilityState`), fixable with a JS visibility spoof.
- **2026-07-13** — **Challenger round 5: EXPAND (ATR expansion off the open) = ORB-in-disguise (89.9%
  direction overlap, MAR 16.9); VWAPT (trend-side VWAP) regime-concentrated (MAR 6.7). Both dead in triage.**
  ORB item X also resolved: 1m ORB slippage-fragile (closed), 5m champion proven robust to 1.0-pt slippage.
  Running total 5 rounds / 15 families / ~1,500 configs: champions stand. Detail §3 (challenger section) + ORB.md §4.21.
- **2026-07-13** — **Challenger round 4: SWING 2.0 reached the lockbox and FAILED it (combined NQ+ES −$13.4k,
  blow-ups both markets); LDM / ES↔NQ spread / volume-ignition all dead in triage.** The SWING-family lockbox
  is now spent. Program verdict after 4 rounds / 13 families / ~1,400 configs: nothing beats or honestly
  nearly-beats ORB 3.1 / ENGU-Q on this data; next edge requires new data. Detail in §3 (challenger section).
- **2026-07-13** — **Challenger rounds 2–3: five more concept families vs the champions — none beats the bar; negatives banked.**
  ORB-on-1m (fill-artifact wall, best MAR 30.8 vs 32.8) · MIDDAY lunch breakout (dead) · PULLBACK continuation (dead) ·
  ORB HOLDOVER (overnight strictly subtracts → flat-EOD confirmed optimal) · SWING Donchian (MAR 6.79, corr 0.22 →
  3rd-leg candidate). New data knowledge: the NOADJ quarterly roll seam (~77 pts) lands days before roll-Wednesday.
  Lockbox untouched across all three rounds. Detail in §3 (DRIVE 1.0 / challenger section).
- **2026-07-13** — **New-strategy challenge: DRIVE 1.0 (first-hour momentum) + 3 concepts triaged — champions hold.**
  Built and validated a from-scratch challenger on house rules (gap-honest fills, 0.533 pts costs, plateau
  pick, walk-forward, sealed lockbox). Triage: PDX (prior-day break) and NDAY (N-day break) DEAD, LDM
  (late-day momentum) thin, DRIVE best of 4. Deep sweep (810 configs) → deploy candidate $295k / PF 1.18 /
  MAR 8.8 pre-lockbox, corr 0.23 vs ORB. **Walk-forward FAIL** (frozen 3/6 folds; WFE 0.32–0.43; profit
  concentrated 2021+) + **ES transfer FAIL** → 🔬 research only, **lockbox not spent**, ORB 3.1 / ENGU-Q
  remain champions. New library file: `DRIVE_1_0.py`. Full detail in §3.
- **2026-07-13** — **ENGU-Q Round 2 (mgmt sweep) + Round 3 (ORB blend).** Round 2: pyramid
  sizing (add 0.3 units at trail activation) is the sole baseline-beater of 16 variants (net
  +18%, lockbox $83.6k→$93.2k) but maxDD deepens and 82% of the gain sits in the top-10 fires —
  **PARKED**, not adopted; scale-out and ATR chandelier trail both **DEAD** (no variant beats
  baseline net/DD). Round 3: ORB 3.1 + ENGU-Q 1m portfolio blend — daily-PnL correlation ~0
  (Pearson +0.07); **1:1 combo nets $835,351.08, maxDD −$60,097.59** (shallower than ENGU-Q
  alone), net/DD 13.90, **zero losing years in 17** (ORB's 2022 covers ENGU-Q's only losing
  year). Full detail in `Trading/ENGUQ_DB/ENGUQ_STRATEGY.md`.
  > ⚠ 2026-08-11: the $835,351.08 combo figure includes the leaking ORB leg — NOT
  > live-achievable. See banner at top of doc / `ORB.md`.
- **2026-07-12** — **ENGUQ gap-honest fills + deploy config; ORB close_confirm.** All 3 ENGUQ TF
  files (`ENGUQ_1M/5M/15M_1_0.py`) now book gap-through stop fills at the bar's open (hardcoded,
  mirrors ORB 3.0) — prior ENGUQ results were ~35% optimistic; `breakeven_R` param added.
  Champion #149 restated on the lockbox: $70.7k / PF 1.31 (was $128.6k / 1.73). Loss-tail study:
  worst-20 all -1R stop-outs (12/20 at 09:30–09:32); only breakeven 1.5R survives honest fills;
  re-opt on the honest engine (#158) FAILED OOS (lockbox PF 1.08, DSR 0.77) → keep #149 params.
  **DEPLOY CONFIG = #149 params + breakeven_R 1.5 → lockbox $83.6k / PF 1.39 / DD -$65.6k.**
  Also completed `close_confirm` in ORB_3_1 (entry logic was a silent no-op; now mirrors ORB_3_0,
  off = bit-identical to before) — hypothesis dead at the validated config: ON collapses net
  $417k → $95k gross. Run notes updated (#149/#152/#158); details in `ENGUQ_STRATEGY.md`.
- **2026-07-09** — **Reconciler is a web feature + validated on a live TradingView run (web v48.9).**
  Moved the reconcile core to `augur_engine/reconcile.py` (importable; adds text-CSV parsing +
  `run_reconcile()` + structured `build_result`); `tools/reconcile.py` is now a thin CLI. Added a
  runner `reconcile` command and the **Settings ▸ GENERAL ▸ OPEN RECONCILER** web UI. Ran it against a
  real TradingView export of `ORB_3_0` (via the Chrome extension: added the strategy, fixed the chart to
  RTH/5m, exported). **The tool caught two silent setup errors** (chart was on ETH → 18% WR; strategy was
  on the 15-min pane not 5-min → entries 45 min late) and, once fixed, matched **218/248 (88%) over a
  full year, median Δ $1.87/trade**. Root-caused the residual $ gap to the Pine port's breakout-bar
  *close* fills (a `process_orders_on_close` limitation — engine is authoritative; corrected the pine's
  false fidelity note, recommended Bar Magnifier). See [[edgelog-reconcile-tool]].
- **2026-07-08** — **Automated backtest↔platform reconciliation (`tools/reconcile.py`).** New
  tool that automates the old manual `xcheck_orb.py` eyeball step: runs the EDGELOG engine into a
  normalized blotter (entry/exit time, side, price, PnL) and lines it up trade-for-trade against a
  **TradingView** "List of Trades" CSV and/or a **NinjaTrader** Strategy Analyzer trades export.
  Tolerant parsers (fuzzy header detection handle TV's two-rows-per-trade and NT's semicolon/
  currency/AM-PM quirks), **automatic tz/DST offset detection** (an ET-vs-UTC shift no longer reads
  as "every trade mismatched"), one-to-one entry-time matching, and a **diagnosis engine** that names
  the systematic cause of a gap from the ORB.md §7-8 rap sheet: tz offset, the ~$5.66 commission gap,
  ETH-vs-RTH extra trades, contract-roll price offset, 1-bar entry-convention shift, side flips.
  `--tv auto`/`--nt auto` grab the newest CSV from Downloads (the Chrome-export flow); `--self-test`
  forges a TV export from the real ORB blotter (+4h tz, −$5.66 fee) and confirms both are recovered.
  14 tests in `tests/test_reconcile.py` (full suite 235 pass). *Backtest-vs-platform PARITY — distinct
  from the §7 live-fills reconciliation item.* Next: drive TV's export via the Chrome extension for a
  live ORB/NQ run.
- **2026-07-08** — **PDP top-out curves + 3-D param surface in the run report (web v47.9).**
  Two new panels in §2 of every saved RUN REPORT, next to the 2H heatmap: **2J PARAM
  SURFACE 3-D** — the param→PnL surface as an isometric height map (floor = the two params
  chosen by the 2H dropdowns, which drive both charts; height + colour = avg net $ per
  cell; peak flagged in green, the argmax champion staked in yellow; never-tested cells
  interpolated from neighbours and drawn faded) — a broad ridge = robust plateau, a lone
  needle = luck. **2K PDP — WHERE EACH KNOB TOPS OUT** — 1-D partial-dependence
  mini-curves per parameter (avg net $ at each value, other params averaged out, 1-2-1
  smoothed — the same maths as the 3C.1 plateau pick), sorted by influence, green dot =
  the top-out value, "barely matters" flag for dead knobs. Both are pure SVG (no chart
  libs) and read the stored `points`, so they render **retroactively on every saved run**
  (verified on run 137's 300 stored configs: stop_frac tops out @ 0.75 — matching the
  validated ORB stop — and or_bars @ 1); the 1-D curves prefer the exact server curves
  saved with `plateau_pick` when present. Clarified in the ⓘ tooltips: the plateau pick
  maximises the SUM of the smoothed curves — deliberately NOT the raw argmax peak.
- **2026-07-08** — **Run-report parity + Auto-Optimize pills (web v46.1).** The saved RUN
  REPORT (Results → pick a run) is now the same one-stop-shop the Builder panel shows — a new
  **Robustness & Diagnostics** section renders every pill the run has: the 11 informational
  pills (adversarial · conformal · causal · synthetic · lead-lag/Granger · serial-dep ACF ·
  VIF · feature-select · edge-sig · tail-fit · seasonality), ensemble top-K + CCMP, plateau
  pick (3C.1), the ML-gate before/after card (SHAP/calibration/discrimination), the
  gate-validate **all-models bake-off table** (now with a WR column) and the previously
  invisible **sample-adequacy / DOF** value. Previously these lived ONLY in the Builder's
  transient last-run panel and ONLY for Auto-Validate runs. Renderers were extracted to shared
  functions (`pillsHtml`/`gateCardHtml`/`gvTableHtml`/`ensembleCardHtml`/`plateauCardHtml`) so
  Builder + Report stay identical. **Auto-Optimize (mode 3) + Walk-Forward (mode 4) now run the
  full pill set** via a new `analytics.run_pills` helper (shared with `run_validate`), gated by
  an **ALL PILLS** toggle in the Builder (default on; adversarial is skipped — it needs a
  lockbox). Persistence: `_persist_run` now carries `ensemble/plateau_pick/ml_gate/gate_validate`
  + the top-level pill keys, and gate-validate runs are saved to Runs history. Files:
  `augur_engine/analytics.py` (run_pills), `augur_engine/auto.py` (compute_pills),
  `api/runner.py` (flag + persist), `index.html` (shared renderers + report section + toggle).
- **2026-07-04** — **Two more no-dep diagnostics: return tail-fit (§1) + seasonality (§1)**
  (web v45.7, stack v4.1; board 45 live / 1 planned). `analytics.return_tailfit` — Student-t fit
  of **within-session** returns (drops overnight jumps that fake extreme tails). NQ 5m: df 2.6,
  excess kurtosis 29.4 (matches the EDA pre-flight), 1% bar move −32bp (1.23× normal) → extreme
  fat tails. `analytics.seasonality` — return/vol by ET hour + day-of-week; NQ: vol peaks at the
  09:00 open (U-shape). Both auto-run in Auto-Validate. **Every no-dep Carl method is now built;
  the only remaining items need heavy deps (torch/EconML) the project doctrine avoids on the
  trading PC, or are operational (fills reconciliation).**
- **2026-07-04** — **Two more from Carl's TOC + pill icons.** Iconified all 43 board pills
  (matching the card icons). Built **edge significance** (§4 · `analytics.edge_significance` —
  t-stat + p-value + bootstrap CI on mean trade PnL; ORB 3.1: mean +6.05 pts/trade, t 5.89, p≈0,
  bootstrap 100% profitable → significant; Carl §10) and **gate discrimination** (§5 ·
  `gate_calibration`→discrimination — ROC-AUC + confusion/precision-recall at the cut-off; ORB 3.1
  + RF: AUC 0.61, precision 43% vs 38% base, recall 71%; Carl §11). Board **43 live / 1 planned**, v4.0.
- **2026-07-04** — **Stacking / CCMP shipped — the LAST research pill** (board §6 → LIVE, web
  v45.5, stack v3.9; board 41 live / 1 planned). `analytics.ensemble_ccmp`: greedy hill-climb
  (Caruana ensemble selection) of config weights on a train split, tested on a held-out split
  vs equal-weight — on the ensemble card of every grid sweep. First run (ORB 3.0 top-5, avg
  corr 0.89): stacking BEAT equal-weight OOS (recovery 10.57 vs 8.17) by concentrating on 2
  configs [0, .24, 0, .76, 0]. **Every Carl-derived method pill is now live; only operational
  fills-reconciliation remains.**
- **2026-07-04** — **Three diagnostics shipped: serial-dependence ACF (§1) + VIF/collinearity (§2)
  + feature selection RFE-CV (§2)** (web v45.4, stack v3.8; board 40 live / 2 planned). All auto-run
  in Auto-Validate:
  • **serial_dependence** — ACF + variance-ratio of returns. NQ 5m: lag-1 −0.019, VR 0.94 → mild mean-reversion.
  • **vif_collinearity** — VIF per entry feature. NQ: range_pos 5.67 flagged (correlates w/ momentum/trend).
  • **gate_feature_select** — RFE-CV on entry features vs win. ORB 3.1: keeps 6/9, drops trend_20/atr_norm/dow
    (matches SHAP). Only stacking/CCMP (last research pill) + operational fills-reconciliation remain.
- **2026-07-04** — **Lead-lag / Granger shipped** (board §7 → LIVE, web v45.2, stack v3.7).
  `analytics.lead_lag`: aligns two sibling closes (ES↔NQ), returns, cross-correlation at ±lags +
  a native Granger F-test each way (numpy OLS, no statsmodels). Auto-runs in Auto-Validate vs
  the sibling / transfer instrument. First run (NQ vs ES, 5m, 317k bars): contemporaneous r 0.93,
  lag correlations ~0.02 → **no usable lead-lag at 5m** (it lives at the tick scale). Honest trap
  flagged: Granger is "significant" both ways (p≈0) only because of the 317k-bar sample —
  statistically real, not tradeable. Board 37 live / 5 planned.
- **2026-07-04** — **Gate calibration shipped** (board §3A → LIVE, web v45.1, stack v3.6).
  `ml_gate.gate_calibration`: 5-fold out-of-fold reliability of the gate's P(win) (|PnL|-weighted
  like the live gate) — ECE + a reliability table (predicted P vs actual win rate vs mean $/trade
  per bin) on the gate card. Because the gate trains |PnL|-weighted it targets EXPECTANCY, not
  win-frequency, so the check that matters is "higher score → higher $/trade". First run
  (ORB 3.1 + RF gate): expectancy MONOTONE (Spearman 1.0; predicted 0.39→−$121 … 0.82→+$458/trade),
  frequency ECE 0.18 → 0.06 if isotonic-calibrated. Board 36 live / 6 planned.
- **2026-07-04** — **Deferred list reclassified (honest).** Split "deferred" into three buckets —
  *heavy-dep* (NN/TabNet/Double-ML — buildable if a dep is approved), *different paradigm /
  low-success* (direct forecasting; Carl's own "LSTM = FAIL"), and *truly n/a* (image/LLM,
  meta-Kaggle, geospatial). Reclaimed **serial-dependence (ACF)** as a cheap applicable
  diagnostic → new planned pill (§1, board v3.5). Only image/LLM/meta/geo are genuinely inapplicable.
- **2026-07-04** — **Full master-TOC pass.** Pulled Carl's complete
  [master notebook](https://www.kaggle.com/code/carlmcbrideellis/a-selection-of-my-kaggle-notebooks)
  TOC (14 sections — many more than the sub-links first sent), assessed coverage (§2), and
  added **5 NEW planned pills** for genuinely-applicable gaps (board v3.4): gate calibration
  (Venn-ABERS), feature selection (Boruta/RFE), VIF/collinearity, stacking/CCMP,
  lead-lag/Granger. Forecasting / neural / generative-image / EconML items deferred as
  out-of-paradigm or heavy-dep for a rule-based futures backtester.
- **2026-07-04** — **Method stack COMPLETE: conformal band (§4) + causal check (§7) +
  synthetic scenarios (§8) shipped** (web v44.7, stack v3.3; board 35 live / 1 planned).
  All three are distribution-free (numpy/sklearn only), auto-run in Auto-Validate on the
  champion's whole-history trades, and are INFORMATIONAL (verdict unchanged):
  • **conformal band** (`analytics.conformal_pnl_band`) — split-conformal per-trade net-PnL
    interval with coverage MEASURED on a held-out split (self-check). ORB 3.1: 80% band ≈
    [−$900, +$713]/trade, measured coverage 79% ✓.
  • **causal check** (`analytics.causal_entry_test`) — randomization test vs random-entry
    nulls (same direction + holding length, random timing). ORB 3.1: beats 100% of nulls →
    entry timing carries real signal.
  • **synthetic scenarios** (`analytics.synthetic_day_bootstrap`) — trading-day bootstrap
    (resample days with replacement → alternate histories). ORB 3.1: profitable in 100% of
    800 histories. Only the operational fills-reconciliation pill now remains.
- **2026-07-04** — **Stack verified end-to-end.** Full Auto-Validate on the deployable
  **ORB 3.1** (NQ 5m RTH) exercised the whole session's stack in the real pipeline:
  **PASS 5/5** · WFE **1.63** (163%) · **8/8** folds held · DSR **~100%** · lockbox
  **+$64.2k** PF **1.70** · adversarial **AUC 0.60** (mild drift, matches standalone → the
  new checks are wired correctly). Cross-instrument regime read: NQ AUC 0.60 / ES 0.62 —
  both mild drift, both driven by a **modestly lower recent volatility** regime (a lockbox
  PASS on a calmer market is *reassuring* for a breakout strategy).
- **2026-07-04** — **Adversarial validation shipped** (board §4 → LIVE, web v44.4, stack v3.2).
  `ml_gate.adversarial_validation`: trains an RF to tell LOCKBOX bars from the pre-lockbox
  training history on market-state features; cross-validated ROC-AUC. AUC≈0.5 = the lockbox
  looks like history (trust the holdout); high AUC = regime drift, so a lockbox PASS/FAIL is
  weaker evidence. Reports the most-shifted inputs (in σ). Auto-runs in Auto-Validate
  (`run_validate` → `report.adversarial`), rendered as a strip; **informational — does NOT
  change the PASS/WEAK/FAIL verdict.** First run (NQ, 12-mo lockbox): AUC 0.60 = mild drift,
  driven by the volatility regime (atr_ratio/atr_norm).
- **2026-07-04** — **Ensemble top-K shipped** (board §6 → LIVE, web v44.3, stack v3.1).
  Equal-weight blend of the top-K sweep configs vs the single rank-1 winner, auto-computed
  on every grid sweep (`analytics.ensemble_blend` + `optimize._topk_ensemble`, opt-in
  `compute_ensemble`), shown as a card. Verdict on recovery (profit ÷ drawdown), with the
  top-K avg pairwise correlation as the diversification read. First run (ORB 3.0): recovery
  12.4 → 12.9 keeping 92% of PnL, avg corr 0.89 — a modest gain because the top ORB configs
  cluster tightly (a clean, low-DOF strategy has little to diversify).
- **2026-07-04** — **ORB items D + F.** D: **long/short asymmetry — shorts carry the whole edge**
  (LONG PF 1.03 deadweight vs SHORT PF 2.74; holds on lockbox + ES). Short-tilt stacks on the sizing
  overlay → 3-lever full stack **lockbox MAR 6.9 → 15.0 (+118%)**, PF 2.85 (5/6 WF folds). *Tilt, don't
  cut* (hard short-only balloons DD). F (consolidate): promoted the research into durable code —
  `augur_engine/sizing.py` (rp × time × side overlay + MAR), `tools/orb_edge_report.py` (reproduces
  the tables), `run_grid(rank_by="mar")`. See `ORB.md` §4.11 + §5.6. ORB edge-hunting complete.
- **2026-07-04** — **ORB item G (entry-time × sizing) — best result of the study.** Time-of-day tilt
  and risk-parity are independent edges that *stack*: capital-matched, the size overlay lifts ORB's
  **lockbox MAR +85% (6.9→12.7)**, PF 1.61→2.16, winning 5/6 WF folds — execution-layer only. Morning-only
  *truncation* is worse than baseline (concentration balloons DD) → tilt size, don't cut trades. `ORB.md` §4.10 + §5.6 deploy rule.
- **2026-07-04** — **SHAP shipped** (board §5 → LIVE, web v44.1, stack board v3.0). Gate
  feature attribution: `ml_gate.gate_explain`, surfaced as a bar panel on the gate
  before/after card. **shap 0.52 installed (owner-approved dep 2026-07-04):** tree gates
  (RF/XGBoost) use real TreeSHAP (mean|value|); logistic falls back to permutation
  importance (Δ log-loss). Per-trade local SHAP is a further step. First result on
  ORB + RF gate: keys on **momentum** (mom_20/mom_5) and **range-position**, not time-of-day.
- **2026-07-04** — ORB time-structure (`ORB_3_3.py`): midday time-stop rejected (cuts winners);
  **entry-time cutoff surfaced a real signal — morning breakouts carry ~2× the profit factor**
  (first-hour PF 2.2 / lockbox 3.5 vs all-day 1.6, 6/6 WF folds). Quality-vs-quantity, so best used
  as size-concentration, not truncation (new lead: entry-time × sizing). See `ORB.md` §4.9. *(NB: the
  SHAP note above found the RF **gate** keys on momentum not time-of-day — different question; that's
  gate trade-selection features, this is raw-strategy PF by entry hour.)*
- **2026-07-04** — ORB deep-dive folded in (see [`ORB.md`](ORB.md) for the full record).
  Real `ORB_3_1.py` (deployable single-lot ride + 5-bar trailing stop, run #125) + `ORB_3_2.py`
  (trail research). Findings: the trailing stop is the risk-adjusted lever (MAR 15→33); triple-
  validated (WF, lockbox, **ES transfer PASS**); vol-target sizing a modest generalizing win
  (`rp-cap3`); chandelier/activation/breakeven and regime-skip `atr_filter` tested & rejected.
  Pruned the runs DB (ORB 20→13, dupes + ETH). Added ORB 3.1/3.2 to §3; run #125 to §5.
- **2026-07-04** — Created this doc. Renamed ORB SIMPLE → **ORB 3.0** across engine +
  site (web VERSION 44.0). Confirmed ORB 3.0 is the strongest validated asset and needs
  no gate; documented the 16yr RF-gate flip on ORB 1.0. Mapped all Carl McBride Ellis
  notebooks to board status (9 live / 4 planned / 3 skipped).

- **2026-09-07 (owner: "something instead of shots in the dark")** — **CROSS-FAMILY FEATURE BOARD + EXIT AUTOPSY shipped v73.538, LIFT (tail-aware read) v73.541** (COMPARE ▸ FEATURE BOARD). Verdict: nothing helps in three families at once; strategy-specific features only; exits are not the lever anywhere. Compression gate validate (`NOISE_1_1_SBS_V90_SQ.py`) is queued (job wyWdcdsZ), not yet run.

- **2026-09-07 — run #321 (NOISE-25) `NOISE_1_1_SBS_V90_SQ.py`, the 60m-compression GATE on the NOISE paper leg, fenced 27 cells: PASS 6/6**, WF 7/8 (rolling WFE 1.82), PBO 0.099 robust, DSR beats luck, lockbox strip 63 trades $38,383 PF 2.02. Full window (2010-06-07..2026-06-30) n=1,544 / $236,975 / PF 1.65 / DD $13,064 vs the UNGATED leg n=4,416 / $395,169 / PF 1.41 / DD $18,425 (LB $60,001 PF 1.36). Read: the coiled-state edge is REAL (per-trade quality up, lockbox PF 2.02) but as a FILTER it earns 40% less and its annualised MAR is LOWER (1.13 vs 1.34); the crown sat on the LOOSEST fence of all three knobs (30 min / len 16 / ratio 1.15, plateau: still climbing toward looser = admit more trades). Both facts point the same way as the round-6 writeup: use it as a SIZE TILT (2x when coiled), not a gate. Next = pre-registered tilt validate, owner call. Cross-check: FEATURE BOARD lift for `compressed_60m` is positive on 5/6 legs and in every lockbox but clears its bar only on NOISE #243.

- **2026-09-07 — NOISE momentum SIZE TILT validate (run **#327** NOISE-27, `NOISE_1_1_SBS_V90_MT.py`, 18 fenced cells, control = #243): WEAK 5/6** — WF 8/8 (WFE 2.77), DSR ok, but **PBO 0.60 (likely overfit selection)** and the crown 30 bars / 3.5 ATR / 2x sits on the mom_atr FENCE (min). Same-window comparison vs the untilted leg: pre-lockbox $551,662 / PF 1.494 / DD $24,561 (vs $320,130 / 1.42 / $18,425), full $646,458 / PF 1.441 / DD $34,808 (vs $380,745 / 1.387 / $22,096), 18-month lockbox 349 trades $68,159 / PF 1.205 / DD $34,808 (vs $40,648 / 1.191 / $22,096). MAR: full 1.15 vs 1.06, lockbox 1.31 vs 1.23. Read: a consistent but MODEST risk-adjusted gain in every window, the 18 cells are indistinguishable (PF 1.46-1.49, hence PBO), and the search wants an even lower threshold = tilt more trades = drifting toward plain leverage. Pre-registered adopt bar NOT met (PASS, PBO, interior crown all failed). NOT adopted; the anatomy lead is closed as 'real but too small to separate from leverage'. Note the pre-registered lockbox-PF bar (1.36) was mis-specified from the 12-month round-6 number; the control's own 18-month lockbox PF is 1.191.

- **2026-09-08 — ENGU-Q TRADE ANATOMY, 6 runs (#309 crown, #226, #326, #310, #320, #227 RTH; #198 excluded, its file changed since the run): `docs/anatomy/COMPARE_ENGUQ.md`.** All six reproduce their run docs to the dollar (1-minute replays now take ~1 min each after vectorising the trailing-year percentile and keying the daily table by trading day). SIX pre-entry conditions repeat with the same sign in >= 3 runs, significant in >= 2, and hold in every run's own holdout: expanding 5-minute volatility (Bollinger-width and ATR percentile HIGH) and a DIP context (price BELOW the 20/50/200-day averages, LOW daily RSI). That is ENGU-Q's structure: its big winners are reversals caught in high intraday volatility after a selloff. BUT every skip rule built on them is a REGIME ARTIFACT (rsi14_daily>p70 = artifact in 3 of 3 runs, sma50d>p70 in 2 of 2); the one #309 rule that 'carries' (skip when >14.7 ATR above the 60-min EMA50, +2%/+5%) carries on #226 too but is an artifact on #326 and 'no' on #227 -> NOT robust. 0 ROBUST rules, 0 tilts. Read: the structure ranks trades, it does not license skipping any; same conclusion as NOISE/ORB. Caveat: the six runs share most trades (variants of one strategy on one tape), so cross-run agreement is weak evidence; the within-run holdout is the real check.

- **2026-09-08 — 'MORE IDEAS' ROUND, three pre-registered lines, 2025-07+ never loaded.** (1) New information into trade_anatomy (calendar incl. FOMC±1/OPEX/month-end, NQ-vs-ES relative strength, overnight session, vol term structure; 29 columns; `docs/anatomy/COMPARE_NEWFEAT.md`): NOTHING new carries — all 8 ledger rules on new features are regime artifacts; only lead `xm_relret_60m_atr` on #326 alone. (2) Four new NQ mechanisms, scan only (`tools/leg_scan_ideas.py` -> `docs/anatomy/LEG_SCAN_IDEAS.md`, 40 cells): 0 LEADS (PF>=1.25 & MAR>=1 & n>=80 in both windows); closest = gap FADE >=0.3 ADR when the overnight did NOT already retrace (PF 1.43/1.46, 12-17 trades/yr, ~$29k/15y, no single-year artifact); confirmed both windows: intraday CONTINUATION beats reversion (NQ-vs-ES spread, last hour); FOMC 2pm breakout unusable (19 triggers/15y); OPEX fade and month-end long dead. (3) Weak-edge ETF BOOK made real: daily masters GLD/TLT/IWM/QQQ(+SPY) as 1d/rth/yahoo_adj (files in `C:\EdgeLog\_anatomy_cache\etf_masters\`), `ETFDIP_{DBL7,RSI2,PB20}_1_0.py` plugins with 16/16-leg parity to the dollar vs r25, `tools/queue_etf_book.py` (job built, NOT sent). Local run_book dry-run of that job: PASS 8/8 slices, n=1,608, net $805,277, PF 1.73, DD $73,194, lockbox 137 trades +$85,335 PF 1.67. CAVEATS: Yahoo total-return prices re-scale every dividend, so r25 no longer reproduces its own 2026-08-25 numbers (11 legs not 15; PF 1.66, raw MAR 6.4-8.1 vs 1.52/10.31) — frozen master CSVs fix this from here; the runner needs the 5 CSVs copied into the shared `augur_uploads/` + `csv_files` rows before `--send`; use `--warm` (2009-06-01) so the 200-day filter is warm. Queue = owner call.

- **2026-09-08 — run #332 (BOOK-13) = the ROUND-25 WEAK-EDGE BOOK through the house BOOK scorer (7 ETF dip legs GLD/TLT/IWM/QQQ + NQDIP_1_0, job ByLgEpDazSxhiITAy1qG, window 2010-04-28..2025-06-25, lockbox from 2024-06-25): PASS.** Whole n=1,676 / $832,313 / PF 1.72 / DD $73,194 / raw net-to-DD 11.4 (pre-registered gates PF>=1.25 and net/DD>=8 both cleared), 8 of 8 slices held, lockbox 137 trades +$85,335 PF 1.67. HONEST MARKS: (a) the lockbox year carried a $61,419 drawdown against its $85k gain (the 2025 spring selloff) and that is most of the book's whole-window max DD; annualised MAR is only 0.71 at $100k notional per ETF leg; (b) NQDIP_1_0 supplies 40% of the net ($333k of $832k, already validated as #307) — the ETF legs add $499k on their own and three of the seven are QQQ variants (correlated); (c) prices are Yahoo total-return, frozen as master files (csv_files ids 52-56) — the live series will not match the study tick-for-tick. Read: the cross-asset dip book is the first NEW leg family to pass the house since NQDIP; it is a STOCKS-account book. Next = ETF-only sub-book numbers (without NQDIP) and a paper leg via the QQQ shadow adapter, owner call.

- **2026-09-08 — run #338 (BOOK-16) = the ETF-ONLY sub-book (the 7 ETF legs of #332 without NQDIP, `queue_etf_book.py --etf-only --warm`, job 4rXduqU93419JFbiYqlL): PASS.** Whole n=1,047 / $498,889 / PF 1.71 / DD $43,818 / raw net-to-DD 11.4, 8 of 8 slices, lockbox 86 trades +$53,879 PF 1.69 (lockbox DD $35,549). Read against #332 ($832k / PF 1.72 / DD $73k / net-to-DD 11.4): the ETF legs carry the SAME profit factor and the same net-to-drawdown on their own — NQDIP adds dollars ($333k) and drawdown ($29k) in equal proportion, not quality. The ETF dip book stands alone as a stocks-account book. Shadow paper leg ETFBOOK_332 being built (no orders).

- **2026-09-08 — PAPER LEG `ETFBOOK_332`, the ETF dip book on the board as SHADOW ONLY (`api/etf_book_shadow.py`, leg registered in `api/paper.py` PAPER_LEGS, live_from 2026-09-09).** The seven ETF legs of #332 / #338 (GLD-DBL7, TLT-DBL7, IWM-RSI2-both, QQQ-DBL7, QQQ-RSI2, QQQ-RSI2-both, QQQ-PB20) pooled into ONE paper row at $100k notional a trade and $20 a round trip — the exact params `tools/queue_etf_book.py --etf-only` emits. It is the first paper leg that does not run on the NQ tape: once per trading day at/after **16:15 ET** the runner's watch loop calls `etf_book_shadow.maybe_nightly_update(q)` (immediately after `paper.maybe_run_eod`), which pulls the day's GLD/TLT/IWM/QQQ bar from Yahoo, APPENDS it to the frozen 1d masters (csv_files 52–56) without ever rewriting history, re-runs the seven legs, diffs the position set against yesterday's and writes this leg's rows through `paper.rerun_legs`. Two guards worth knowing: (a) a Yahoo/master mismatch on a date the master already holds is classified before anything is touched — the same ratio across the last six bars is a DIVIDEND RE-SCALE and history is left alone and logged, the last bar alone is an unfinished bar written mid-session and only that one row is replaced; (b) open positions are recovered by PROBING the plugin with synthetic high/low bars rather than transcribing the three rules a second time, checked against full-history ground truth in `tests/test_etf_book_shadow.py`. **NOTHING IS EVER SENT TO A BROKER** — there is no order path in the module and a test greps for one. Owner action to activate: restart the runner (`wscript C:\EdgeLog\_restart_runner_hidden.vbs`).

- **2026-09-09 — run #360 (NOISE-33) = the EVIDENCE RUN for the candidate board** (`NOISE_1_0.py`, job d45LrW1a, first use of `save_fold_detail=True` + `oos_sample_k=30`, 39b2f52). It answers what the board could not: the ten finalists ARE better than the field. Sealed year, 10 finalists vs 30 configs drawn across all ten in-sample deciles: mean net **+$6,224 vs -$930**, median **+$9,423 vs -$2,779**, positive **6/10 vs 10/30**, PF **1.072 vs 0.877**, per-trade **+$40.7 vs -$38.1**. Mann-Whitney one-sided: per-trade **p=0.039**, PF p=0.057, net p=0.127 (n=10 vs 30 in ONE run, so direction is consistent on all four measures but only the per-trade test clears 5%). Within the same run, walk-forward rank still fails to order the sealed year across all 40 configs (rho +0.16, p=0.32), matching the board's rho +0.02 over 46 runs. **Read: the SHORTLIST carries information, the TIE-BREAK does not.** Keep the search and the top-k; stop treating the crowned cell as special (carry finalists as a set / pool them). Next: leave `oos_sample_k=30` on for the next few validates (+~3% wall clock, +52KB) to turn one suggestive run into a real sample. Per-fold rows are now on every candidate too (`selection.candidates[i].folds`, 8 rows each, untrimmed).

> **How to keep this current:** update the relevant section + the changelog whenever a
> pill flips LIVE, a strategy changes verdict, a notable run lands, or a decision is made.
