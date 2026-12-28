# ORB — Opening Range Breakout: status, results & backlog

## ONE CROWN STATEMENT (2026-09-26) — read this first; it replaces every crown line below

| Question | Answer |
|---|---|
| **Owner crown** | **Run #314** (`ORB_3_6_R6.py`), crowned by the owner 2026-09-05 and **re-confirmed 2026-09-28** (via MANAGER) on risk: lowest drawdown, best worst year, and the only PASS run with a real re-fitted walk-forward plus a top-group lockbox. #257 earns more on paper figures and runs beside it as the shadow forward test. |
| **What runs where** | The **Webull QQQ paper book's ORB leg is #314**. On NinjaTrader paper, `ORB_R6` is #314 and `ORB` is the #234 control, running side by side, with `ORB_257` (#257, frozen) beside them from 2026-09-28 and `ORB_239` (#239, frozen) from 2026-10-01 as no-order shadow legs (plus the gated/tilted clones `ORB_H`, `ORB_R6_C15*`). #234 is also the ORB leg of book #396. |
| **Owner star** | **#257** (starred by the owner; stars are web-owned). On futures shadow paper as `ORB_257` from 2026-09-28 (the forward test); not on Webull or in any book. |
| **Which earns the most money** | **#257.** Most walk-forward money ($339,110 against #234's $310,678) and most money by calendar year (+$26,507 over #234, ahead in the four biggest years). #314 is the smoothest ride — lowest drawdown, best worst year — and gives up $33,358 in the four biggest years. Detail: `ORB_BEST_WF.md`. |
| **Is #257 real, measured the hard way?** | **Its region is; its re-tuned cell is not.** Run #421 re-fitted #257's neighbourhood inside every walk-forward fold, the same test #314 passed: PASS, 7/8 folds, walk-forward **$312,052** against #314's **$252,549** under the same test (ROC 34.4%/yr, Sortino 2.03 vs 27.8%/yr, 1.82). But the cell #421 crowned (stop 2.75, breakeven 0.4, target 6.0, buffer 0.25) won the tuning years and then earned **$58,254** in the lockbox against **$91,405** for #257's own frozen cell. Re-tuning picked a worse cell, again. **Keep #257 frozen; do not adopt the #421 cell.** |
| **Is #239 real, measured the hard way? (2026-09-30)** | **Its region is; picking inside it is luck.** Run #480 re-fitted #239's narrow neighbourhood (729 cells) inside every walk-forward fold: 7 of 8 folds held and the re-fitted walk-forward reads **27.1%/yr at a $30k drawdown** ($244,134, drawdown $29,794), above #314's 21.7 and #421's 22.4. But the validate **FAILS**: PBO 0.90 (the best tuning-years cell usually loses out of sample) and the ES transfer lost money. The cell it crowned sits on four range edges (stop 1.75, breakeven 0.6, both filters 0.65) and earned **$62,086** in the lockbox against **$94,268** for #239's own frozen cell (53 vs 120%/yr at $30k). Third time the pattern holds. **`ORB_239` on paper stays the frozen #239 cell; nothing to adopt.** |
| **#257 vs #266** | **One strategy.** The volatility-filter setting that separates them (0.50 vs off) removes 11 of 2,762 trades and has not removed a trade since July 2021 (round 59, `ORB_ROUND59_FILTER_INTERIOR.md`). |
| **Owner calls** | **CLOSED 2026-09-28 — owner decision via MANAGER:** keep #314 as the crown; `ORB_257` stays the shadow forward test (live on paper from 2026-09-28); #239 is not a swap. **2026-09-30 (owner Q6 via MANAGER): shadow first** - #239 goes on paper as the no-order leg `ORB_239` from 2026-10-01 beside its exact control `ORB` (#234), and BOOK #463 keeps #234 until that shadow reads; the Frontier lane runs the matching book shadow line. It matches the ORB lane recommendation from round 60: against #314, #257's money lead is a coin flip (P 0.72 whole window), while its deeper drawdown is real (P 0.96). |
| **What to expect forward (2026-09-28, MANAGER audit)** | For #314, plan on **about 22%/yr at a $30k worst drawdown**, or about 28-34%/yr on one contract with $38-46k drawdowns. Its lockbox year ran about 3x its walk-forward average, so do not plan on the 90%/yr lockbox figure. That lockbox also reads about 5% high, because it was measured before the v73.841 warm-start fix. |
| **Pinned-card walk-forward is in-sample** | #257, #239 and #266 are pinned cards: their walk-forward figure replays one fixed configuration over years it was chosen on, so it is an in-sample read, not a test. Only #314, #421 and #480 carry a re-fitted walk-forward (27.8%/yr and 34.4%/yr, i.e. 21.7 and 22.4 at a $30k drawdown, and 27.1 for #480, #239's region). That is why #314 is the better-supported crown and #239 is not a swap. |
| **VOID runs** | **#205-#209 are VOID** (recorded 2026-09-28). They enter on the breakout touch but gate the trade on that same bar's finished volume, the look-ahead that voided #125 and ORB 3.0/3.1. #209 (ORB 3.4 with the legacy volume gate switched back on) tops some walk-forward matched-risk lists only because of it. #206 and #209 carry VOID verdicts on the RUNBOARD watch list; ignore all five on every ranking. |
| **Dead on the legal crown (2026-10)** | Round 64: 'breakeven at +1R, then ride' - ORB already rides (the target fires 2-4 times in 16 years). Round 65: sizing by the breakout bar's relative volume FAILS every walk-forward test, and the thirds come out INVERTED - the heaviest breakout bars are the weakest third (#314 $126 a trade, #234 $50) and the middle third the best; the gap is under one standard error, so it licenses no inverse rule. Breakout-bar volume, as a gate or a tilt, is dead on ORB. `ORB_ROUND64_BE1R_RIDE.md`, `ORB_ROUND65_RVOL_TILT.md`. |
| **Forward read: expiry week (2026-10-04)** | #314 sized 1.5x in the quarterly expiry week (exchange calendar, third-Friday week of Mar/Jun/Sep/Dec), forward from 2026-10-05, first week 2026-12-14; read at 50 expiry-week trades against a random-calendar null (`docs/PREREG_orb_rollweek_forward_2026-10-04.md`). Knowledge only (about $1.8k a year even if real). No backtest number on this calendar, ever, without a separate pre-registration: its in-sample figure was seen by accident and mixes two roll conventions. |
| **ORB on QQQ (2026-10-07, MANAGER's QQQ VALIDATE r1, owner GO)** | **Expect about 0.75-0.78 of the NQ edge on QQQ.** Calibration QQQ/NQ: #314 0.78 (90% band 0.40-1.06), #234 0.75 (0.32-0.97). Matched trades are nearly identical: 77% of QQQ trades match NQ's, with gross 12.31 vs 12.20 bps and the P&L sign agreeing 97.9%. The gap is the unmatched trades: NQ-only signals earn, QQQ-only signals lose. #314's QQQ shorts carry 0.60 of NQ's, its longs 1.00. QQQ ORB lost from July 2019 to June 2020 (calibration -2.51 that year). ORB has no point settings, so as-is equals price-scaled; the live Webull ORB_R6 runs #314 unchanged at fixed shares. On the yardstick, #314 on QQQ reads walk-forward 2016-07..2025-06 ROC @ $30k 23.4 %/yr, DD5 $19.7k (NQ 35.8 / $22.4k), and lockbox 2025-06-30..2026-06-30 108.0 %/yr, DD5 $19.8k: QQQ's first lockbox read. **Run #486** (one 900-trial Auto-Validate of ORB_3_6.py on QQQ) is **WEAK**: PBO 0.976, 6 of 8 folds, re-fitted walk-forward 13.8 %/yr. Its winner is a touch entry (not close-confirmed) with stop 1.5, a 4.5R partial and a 9-bar trail. It differs from #314 on 11 of 13 settings, and #314 was not in the grid. **Do not adopt the #486 cell.** Any QQQ-own ORB needs a new pre-registration to MANAGER first. |
| **New strategy types r1 (2026-10-07)** | NT1 MACRO830 (carry the 08:30 CPI/payroll futures move into the cash open) and NT3 SAFEHAVEN (IEF/GLD long on equity-stress mornings) are **both DEAD at Stage A**. The 08:30 move partly reverses into the open; bond and gold funds give back the morning. `ORB_NEWTYPES_R1.md`. |
| **LATESTRESS r1 (2026-10-08)** | Last-half-hour momentum on stress days (VIX top fifth, or a big day so far), NQ and ES: **DEAD at Stage A, 0 of 4 cells.** It earns in March 2020 and gives it back in April 2025 and 2022; about zero after cost. `ORB_LATESTRESS_R1.md`. |

**Owner yardstick (rule 2026-09-28, every lane).** Rank by ROC %/yr at a $30k worst drawdown (drawdown valued daily; = 30 x MAR), walk-forward and lockbox shown separately. Freeze size and every ML or tilt setting before the lockbox and count only the pre-lockbox pick. A sized or ML version must beat its raw twin on that number AND on Sortino in both stretches. Minimums: 100 walk-forward trades, 50 lockbox trades, and a lockbox that stays profitable without its single biggest trade. ROC %/yr at stated size is still quoted, but judging and recommending use this. On it, #314 reads 21.7%/yr re-fitted walk-forward and 121%/yr lockbox at $30k.

**Contract roll (ROLL_AUDIT.md §3.4, §4.5.4, 2026-09-25).** The ORB backtests are immune to rolls
*between* sessions: #314, #257, #239, #234 and #297 give bit-identical trade lists on back-adjusted
data. They are **not** immune to a splice *inside* a session: the 2026-09-14 in-bar splice inflated
that session's range (430.75 → 725.75), which let the 2026-09-16 paper trades through the
volatility filter — `ORB` −$1,930.66, `ORB_R6` −$2,410.66 (and the same trade on the `ORB_R6_C15*`
clones, `ORB_H` −$2,912.38). **All of them disappear on corrected prices.** The effect lasts about
five sessions. Paper: NT8 and Paper: WB own marking those trades; nothing in the ORB strategy
changes.

---

> Living handoff doc. **Last updated: 2026-09-26** (Claude Code). The crown lines in this
> block are history — the ONE CROWN STATEMENT above is the current answer.
> **2026-09-05 — THE CROWN MOVED TO RUN #314 / `ORB_3_6_R6.py`.** Same #230 close-confirmed
> entry; re-tuned exit: **stop 2.5x the range, target 5.0R, breakeven 0.5R, filters 0.75 / 0.80**.
> Validate #314 PASS on all seven checks, WF 7/8, lockbox $92,102 / PF 1.561, **ES transfer 1.019
> PASS** — the leg runs #294/#297/#298 never ran. It leads annualised MAR in every window measured
> (five years 2.79 vs #234's 2.37; three years 3.19 vs 2.38) on a **$22,925** drawdown against
> $28,502. **It was crowned on RISK, not on money — it makes about 5% LESS than #234 over five
> years**, trades 152/yr against 166, and its walk-forward efficiency is 3.15 against 4.65. Do NOT
> cite its EV R as evidence: EV R divides by the average losing trade, which the breakeven sets, so
> it is not comparable across that knob (`tools/orb_pick.py`, memory
> `edgelog-evr-gameable-by-breakeven`). Paper leg `ORB_R6` from 2026-09-08; **#234 stays running
> beside it as the matched control**. Ranking driver: `tools/orb_pick.py`.
>
> **2026-08-18 addendum, confirmed 2026-08-21 — SUPERSEDED as the crown:** run #234 / `ORB_3_6_C2.py`
> ("ride + breakeven": the #230 close-confirmed entry, ride to 5.5R, breakeven at 1R, NO partial, NO
> trail). $389,874 · PF 1.31 · DD $29,142 · LB $88,943 · WF 7/8 · ES ✓. Six one-knob neighbours all
> PASS; an open Auto-Validate of the space (#264) could not find it and its own pick failed. Owner
> crowned it as the ORB baseline 2026-08-21 and both paper legs run it from 2026-08-24. The full
> record lives on the website: COMPARE ▸ STUDIES ▸ ORB rail (rows 67–129) and BACKTESTING_STACK.md
> changelog; memory `edgelog-orb-hunt-round2`. **Everything below the 08-11 banner still describes
> the VOIDED touch-entry record and its research program; treat those verdicts as unreliable — two
> of them (close-confirm, regime filter) already flipped on the legal base.**

---

## 👑 CROWN CHANGE 2026-09-05 — run #314 `ORB_3_6_R6.py` takes the ORB crown from #234

Owner: *"if 314 is best crown it."* The entry is UNCHANGED from #234 — opening range 2 bars,
first-candle direction, close-confirmed, buffer 0.25. Only the exit moved:

| | #234 (outgoing) | **#314 (crown)** |
| --- | --- | --- |
| stop | 2.0x range | **2.5x** |
| target | 5.5R | **5.0R** |
| breakeven | 1.0R | **0.5R** |
| vol-regime filter | 0.70 | **0.75** |
| volume-pace gate | 0.70 | **0.80** |

**Validated:** run #314 PASS on all seven checks, walk-forward 7 of 8 folds, lockbox $92,102
at PF 1.561, **ES transfer 1.019 PASS** — the leg runs #294/#297/#298 never ran.

**It was crowned on RISK, not on money.** It makes about 5% LESS than #234 over the last five
years ($319,297 vs $336,961). What it wins is drawdown and consistency:

| window | MAR #314 | MAR #234 | DD #314 | DD #234 | worst 12mo #314 | worst 12mo #234 |
| --- | --- | --- | --- | --- | --- | --- |
| last 5y | **2.79** | 2.37 | **$22,925** | $28,502 | **+$19,036** | −$8,200 |
| last 3y | **3.19** | 2.38 | **$22,925** | $28,502 | **+$22,553** | −$8,200 |
| full 16.2y | 0.85 | 0.83 | $28,857 | $29,142 | −$13,608 | −$22,051 |

It leads annualised MAR in every window measured, and its lead widens the more recent the tape.

**DO NOT justify it on EV R.** Its EV R does read higher, but `tools/orb_pick.py` established
that EV R is *gameable across this exact knob*: the breakeven sets the average losing trade,
which is EV R's denominator, so an earlier trigger scratches trades and inflates EV R while
losing money — `be_after_R` 0.10 reads EV R **0.559**, the best number in the family, on
$235,084 of net against $328,442 with the breakeven off. Net money is flat within 3% from
be 0.0 to 1.0 while EV R nearly triples. The defensible claim is the drawdown.

**Honest marks against it:** walk-forward efficiency 3.15 vs #234's 4.65 — the strongest
argument for the outgoing crown. It also trades less: 152 a year against 166, 59% of sessions
against 65%, and a longest drought of **28 calendar days against 13**, so long silences are
expected behaviour rather than a fault.

**Paper:** added as leg `ORB_R6` on 2026-09-05, forward from 2026-09-08. The #234 leg and its
gated twin `ORB_H` are DELIBERATELY left running as the matched control — same file, same
window, same costs, the exit is the only difference. Runner-up if the drought matters more
than the drawdown: **#239**, the #234 config with breakeven 0.8, which keeps all 2,607 trades
at wfe 4.42 and a $94,268 lockbox.

Harness: `tools/orb_pick.py` (re-runs every PASSING legal ORB side by side over full/8y/5y/3y).

---

## ⚠ 2026-08-18 — the NOISE prior-day close-position filter does NOT transfer to ORB

> **STALE - banner 2026-10-07 (MANAGER assessment 10-05 (d)).** Superseded by the ONE CROWN STATEMENT at the top and by the closed prior-day filter (validate #325 FAIL). Kept for history; do not act on it.

Full round log: **`CROSSFAMILY_DAYTYPE.md`** (repo root). Fork: `augur_strategies/ORB_3_8.py`
(the crown plus the filter, default OFF, bit-identical to `ORB_3_6.py` with the knob off,
passes the execution-feasibility audit). Harness: `tools/crossfamily_daytype.py`.

Twelve variants (four modes x three thresholds) were scored against run #234 on its own
optimize window, with the adoption bar pre-registered first. **None cleared it.** Skipping
short entries the day after a weak close — NOISE's big winner — costs ORB about $15,000 of net
profit while buying only a small, plateau-stable risk improvement (profit factor 1.28 to 1.30,
selection-window drawdown $29,142 to $26,796). The mechanism is sign-flipped: **ORB's shorts
after a weak close average +$86 per trade over 248 trades, where NOISE's lose $118.** ORB's
actually-bad population is a different one — **long entries after a 0.6-0.8 prior-day close
lose $103 each over 252 trades, profit factor 0.79** — and that is a new, unexploited,
not-yet-pre-registered lead.

### ✅ 2026-09-08 — that lead was taken up, and it is now CLOSED. Validate #325 FAILED.

Round 7 (`tools/orb_hunt7.py`) built exactly the filter this paragraph asked for — skip LONG
entries after a prior-day close inside the band — on top of the new #314 crown, as
`ORB_3_8_R7.py` with the band, stop, partial and trail left OPEN so the walk-forward chose.
Offline it looked like the best ORB ever measured: full-window annualised MAR 0.85 → **1.18**,
lockbox $99,844, worst rolling year −$7,917.

**Run #325 says no.** Verdict **FAIL**, on two checks:

| check | result |
| --- | --- |
| walk-forward | **8 of 8 folds**, wfe 3.33 |
| lockbox | **PASS** — $98,960, PF 1.619, 159 trades |
| **ES transfer** | **FAIL** — PF 0.9955, −$67 (the #314 crown passes at 1.019) |
| **PBO** | **FAIL** — 0.651, "likely overfit selection" over 24 configs / 10 blocks |

> **Correction, 2026-12-27: #325 stays closed, but not for the two reasons below.** Both checks were faulty.
> The ES check charged ES the NQ cost (0.533 points instead of 0.363); with the right cost the verdict is WEAK,
> not FAIL. The overfit check (PBO) misjudges and closes no run on its own. The reasons that hold: #325 beats
> its fair control in only 1 of 8 folds, and the ES check fails again at the cost of micro contracts (0.63).

Read it plainly: the folds and the lockbox liked it, and the two checks that exist precisely to
catch *selection* overfitting did not. A 65% probability of backtest overfitting is the number
that matters, and it is exactly the risk flagged when this was built — round 7 stacked a fourth
lever on a base already tuned by rounds 5 and 6 on the same tape. The search also ran to the
ceiling of the range it was given (`partial_exit_R` 6.0) and picked a narrower band
(0.55–0.70) than the sweep's 0.60–0.85, both signs of a cell fitted rather than found.

**#314 remains the crown. Nothing changes on the paper board.** Round 8 (`tools/orb_hunt8.py`)
had already established two things that survive this: the volatility filters cannot be loosened
to buy trades back (0 of 36), and only the band-long mode works among the prior-day options
(0 of 16). Do not re-open this lead without new data — it has now been tested twice, on two
different bases, and failed both times.

---

## ⚠ 2026-08-11 — READ FIRST: the vol-filter LOOK-AHEAD supersedes everything below

**Every touch-entry ORB result in this file is inflated and NOT live-achievable as
written.** Found 2026-08-10/11 while porting #125 to NinjaTrader for paper trading;
full story + numbers in `PAPER_TRADING.md` (repo root), library-wide audit in memory
`edgelog-lookahead-audit-2026-08-11`.

- **The defect:** touch-entry fills at the range edge INTRABAR, but the volume filter
  (`vol_filter=1.25`) reads the breakout bar's FINISHED volume — which does not exist at
  fill time. The engine takes the good fill *and* hindsight-keeps only fat-volume bars.
- **Size of it (measured 2026-08-11, NQ 5m RTH 16.1y, ORB_3_1.py, cost 0.533):**
  NOTE there are TWO "#125"s in circulation — the true crown (ORB_3_1, trail_bars=5,
  $360k) and a no-trail ORB_3_0 cut ($494k) that `tools/t5_runboard.py` and
  `api/paper.py` carry as `ORB_125`. Both leak; both rows below.

  | config | n | net | PF | DD | MAR | live-legal? |
  |---|---|---|---|---|---|---|
  | crowned #125: touch+vol, trail 5 | 4,076 | $360,591 | 1.60 | $9,352 | 2.39 | **NO** |
  | touch+vol, no trail (the $494k cut) | 4,076 | $494,065 | 1.50 | $33,681 | 0.91 | **NO** |
  | close-confirm+vol, trail 5 | 3,979 | **−$6,744** | 0.99 | $22,269 | −0.02 | yes |
  | close-confirm+vol, no trail | 3,979 | $69,210 | 1.08 | $36,750 | 0.12 | yes |
  | touch, vol OFF, trail 5 | 4,136 | $66,398 | 1.08 | $36,860 | 0.11 | yes |

  The honest ceiling is ~$44–69k/16y however you slice it, and the crown's trailing
  stop actually turns NEGATIVE on honest close fills (it whipsaws on the worse entry).
  ~91% of the edge was the level-fill + hindsight-volume combination. Tools:
  `tools/orb_live_legal_variants.py`, `orb_barclose_entry.py`, `orb_session_trace.py`
  (bar-by-bar proof of when each input exists). Beware: calling `ORB_3_1_125C.py`
  directly with no params silently falls through to ORB_3_1's own defaults — its pins
  only apply through the Builder/validate flow.
- **Blast radius:** all 15 touch-entry files (ORB 2.0/3.0/3.1/3.2/3.3 + forks) — so #125,
  #121/#122, the gate/tilt/hybrid stack on top, and the ORB leg of the 1:1 blend. The
  "triple validation" below (WF, lockbox, ES transfer) all re-ran the same engine, so
  the leak passed every statistical gate. Clean exceptions: `ORB_3_1_125C`
  (close-confirmed), `ORB_FADE_1_0`, `ORB_1_0` (no vol filter).
- **Live right now:** `tools/nt/EdgeLogORBV2.cs` — "volume-confirmed chase": watches the
  FORMING 5-min bar tick-by-tick, enters at market once touch + running-volume ≥ gate
  have both happened. Same trade selection, honest fills (~−1 pt chase measured on 10s
  data). Un-backtestable beyond ~7 weeks (needs intrabar volume) → the PAPER forward
  test (BACKTESTER ▸ PAPER) is the arbiter.

### ✗ 2026-09-08 — Round 10: the crown's STRUCTURE tested, five forks, all CLOSED

With parameters (rounds 4–8), the prior-day filter (#325), fills and sizing (round 9) all closed,
round 10 asked what the strategy does *around* its one trade. Five forks of `ORB_3_6`, each a
knob that is off by default and asserted bit-identical to the parent, each swept against
gates written before the first run (5-year MAR above 2.79, net within 5%, OOS not worse,
plateau, at least 120 trades a year). Files: `ORB_3_6_{OS,RE,REV,PYR,TS}.py`, drivers
`tools/orb_hunt10_*.py`, tables in the commit messages. 0 of 66 configs passed.

| fork | what it tried | verdict |
| --- | --- | --- |
| OS | opening range starting at 9:45 / 10:00 / 10:15 / 10:30 | **dead, decisively** — 9:45 halves MAR (0.85 → 0.21), 10:00 is flat. The edge *is* the 9:30 open. |
| RE | re-enter the same way after a stop-out | dead — second trades PF 1.07 alone; variance, no money |
| REV | trade the failed breakout the other way | not adopted — real on its own (PF 1.25, ~$2k/yr) but adds drawdown faster than money |
| PYR | add a unit at +0.5R … +3R | not adopted — net up to $583k is leverage; per-unit MAR 0.85 → 0.88 at best, worse on 5y and OOS |
| TS | entry cutoff, time stop, stale-out | dead — every knob cuts trades the 5R target needs |

The useful by-product came from TS: **late entries still earn.** On the five-year window the
best entry bucket is bars 6–11 (PF 1.93) and breakouts after bar 48 still post PF 1.66. Do not
cut late breakouts.

Round 10b (same day) closed the last two questions. The direction rule itself
(`ORB_3_6_DIR.py`, six alternatives: gap, gap-fade, prior day, prior-day fade, range vs prior
close, both sides) loses to first-candle on every window — next-best 5y MAR 1.44 vs 2.79, and
gap-fade / both-sides lose money out of sample. And the concentration check says the crown is
not a ten-trade illusion: top-10 winners are 41% of net (#234: 43%), ex-top-10 PF 1.21.

Where that leaves ORB: closed on every axis we can test on this data. The only lever left is
the forward paper read — `ORB_R6` (#314) beside `ORB` (#234) — and round 9's bootstrap says
those two are a statistical coin flip, so that read will take months, not weeks.

### ✗ 2026-09-09 — Round 11: the SHAPE of the levels, three forks, all CLOSED

Every level this strategy uses descends from one number: the width of the first two bars. The stop is a
multiple of it, the target a multiple of the stop, the entry buffer a fraction of it. Rounds 4-10 changed
when and whether to trade. Round 11 asked whether that number is measured correctly, and whether the
multiples hung off it should be the same on every day.

Three forks, about 110 configs, none adopted:

* **Flexing the stop and target with the day's width.** The intuitive version (a wide open gets a tighter
  stop and a farther target) loses money in every window, worse the harder it is pushed. The inverted
  version wins on the dollar gates at one grid corner and then collapses at its own neighbour.
* **A different entry threshold.** Measuring the buffer in volatility instead of range width, and demanding
  two or three confirming closes, are both pure cost. The diagnostic looked like the keeper but was
  WITHDRAWN on 2026-09-09, when it failed its null (Round 11b, next section). As first read: bucket the crown's own
  trades by how far the confirming close cleared the level, and money falls monotonically from the nearest
  quartile ($98,954, PF 1.73) to the farthest ($60,282, PF 1.29). That the edge lives in
  barely-clearing entries is NOT established. Still never add an entry threshold: adding one lost money.
* **A different yardstick entirely.** Body width instead of high-low, blends of the two, an ATR width,
  and body-based trigger levels: 34 alternatives, all losing, the best still 21% below the crown's net.
  Wicks are signal, not noise — the opening range is half wick on a typical day (median high-low to body
  ratio 1.63) and the wickiest tenth of days are the crown's best trades (PF 2.39).

One near-miss deserves recording because it is the shape of a false find. A target-scaling setting cleared
every dollar gate, and its entire gain was $17,341 in the single out-of-sample year on 168 trades, against
minus $119 across the previous fifteen years, at the maximum value on its grid, with two of three
reference lengths giving the gain back. That is a coincidence with a good year, not a mechanism, and
round 9's bootstrap already said a one-year gap that size between two ORB configs sits inside the noise.

### ✗ 2026-09-09 — Round 11b: the "barely-clearing entries" keeper FAILS its null (correction)

Round 11's entry-threshold fork left a diagnostic that looked like the round's one keeper: sort the crown's
own trades by how far the confirming close cleared the trigger level, and money falls steadily from the
nearest quartile to the farthest. It is measured only from bars the strategy has already seen, so it would
have been legal to trade. It does not survive being tested properly. Driver: `tools/orb_entry_distance_null.py`.

* **It is not the range-width effect in disguise.** Distance measured in opening-range widths correlates
  only -0.21 with how wide the day's range is against its own recent norm. That much is fine.
* **It is not monotone once you hold range width fixed.** Inside the narrow-range half the third quartile
  (profit factor 1.76) beats the second (1.22); inside the wide half the second (1.51) beats the third
  (1.01). Only the nearest quartile is consistently good, so the "gradient" is a marginal artifact.
* **The nearest quartile itself is inside the noise.** Shuffling the distance labels within each calendar
  year, 2,000 draws, the observed nearest-quartile profit factor of 1.59 sits below the null's 95th
  percentile of 1.72; p = 0.14 on the full window and 0.23 on the last five years.

So the honest version of the round-11 finding is narrower: adding an entry threshold measurably LOSES money
(the sweep showed that directly, 45 configs), but the claim that the edge LIVES in barely-clearing entries
is not established. Do not build a size tilt on it. This is the same lesson as the compression tilt that was
withdrawn from ORB this week — a bucket table is a scan, and a scan is not a finding until a null has had a
turn at it.

**Audited while here, and clean.** Because the ORB 3.0/3.1 work was voided by a volume filter that read the
breakout bar's own finished volume, the crown's two filters were re-read line by line. The vol-regime filter
decides at the session open from the previous 5 and 60 sessions only. The volume-pace gate compares the
bars strictly BEFORE the decision bar against a reference built from the previous 20 sessions. Neither
touches the bar it trades on. The crown is not carrying that leak.

### ✓ 2026-09-09 — The ORB edge is IMPROVING, and it is not us picking it

Everything this week said what does not work. This says something about the strategy itself, and it
is the first positive result in three rounds. Cut the crown's history into blocks of two hundred
trades, so every point rests on the same amount of evidence, and measure only profit factor and win
rate. Dollars are useless here: the index amplitude grew about sevenfold across the window and would
manufacture a rising trend out of nothing. Drivers `tools/orb_edge_decay.py` and its control.

The crown's profit factor goes from 1.09 across the first half of its history to 1.41 across the
second, and its win rate from 42.4% to 46.8%. A permutation test on the block order puts that at
p 0.03. Strip the five biggest winners out of every block and it still rises, 0.86 to 1.11 at
p 0.05, which is the per-stretch concentration test that retracted an ENGU-Q recency claim this same
week.

The obvious objection is that the crown was chosen partly on recent data, so of course its recent
blocks look good. The control answers it: the same test on the untouched parent default, on a
version with both filters switched off, on a deliberately wide stop, and on two other opening-range
lengths. Five of six rise, and the two strongest are configs nobody ever selected — both filters off
at p 0.02, and a three-bar range at p 0.00. Selection cannot flatter a configuration that was never
chosen.

What follows from it. Full-window statistics understate what this strategy is now, so a gate written
on full-window money — round 10's second gate, for instance — quietly rewards old-regime behaviour
and penalises anything that only works on the tape we actually trade. It also reproduces, on a
different strategy family and by a different method, what NOISE found in its rounds 43 to 46:
everything tuned on the old tape lost on the new one.

### The open research direction: replace the illegal gate with a PRE-KNOWN one

> **STALE - banner 2026-10-07 (MANAGER assessment 10-05 (d)).** Written in the voided ORB 3.x era. Every lead below was closed on the legal crown (rounds 10-11, 59-65; the volume reads died in round 65). Kept for history; do not act on it.

The fill at the level carried the money ($494k with the illegal filter, $63k with no
filter, $43k with close fills). A resting stop at the level is fully legal — what's
illegal is gating it on the same bar's volume. So the salvage question is:

> **Is there a filter whose value is known BEFORE the touch that recovers the
> selectivity the volume filter faked?**

Candidates — all computable at/before the touch, NOISE-style (from PRIOR data only):
1. **Rolling range regime** — only trade sessions whose recent daily ranges are wide vs
   the trailing median. The existing `atr_filter` knob is exactly this shape (trailing-
   only, currently unused at 0.0) — sweep it as the PRIMARY knob, not a bolt-on.
2. **Opening-range width percentile** — today's OR width vs the last N days' OR widths;
   known the moment the OR completes, before any touch.
3. **Overnight gap / overnight range** — known at 09:30.
4. **Time-of-day noise profile** — NOISE's prior-14-day per-bar-of-day sigma machinery
   (`_sigma_matrix` in `NOISE_1_0.py`) gating WHEN touches are tradeable.
5. **Session volume pace** — volume of bars BEFORE the breakout bar vs typical pace
   (legal because it excludes the fill bar).

Ground rules for this research: touch-entry stays (that IS the edge); filter inputs must
exclude the fill bar entirely; compare against the honest baselines in
`tools/orb_live_legal_variants.py` (B/C/D, $44–69k), never against the leaked $494k;
full WF + lockbox + the execution-feasibility audit ("does every input exist at the
moment of the fill?") before any re-crowning.

---
> Sibling of `ROADMAP.md`. Purpose: any human or Claude can pick ORB up cold from here.
> All $ are **net of fees** unless flagged. Fees: commission $5.66 + slippage 0.25pt →
> `cost_pts` = **0.533 (NQ, mult 20)**, **0.363 (ES, mult 50)**. Data: `NOADJ_NQ_5m_RTH.csv`
> (316,983 bars · 4,126 sessions · 2010-06-07 → 2026-06-30). Lockbox = last 365 days
> (2025-06-30 → 2026-06-30), never seen during selection. **MAR = net PnL ÷ |max drawdown|.**

---

## 0. TL;DR — where we stand

- **Deployable config is settled and triple-validated** (walk-forward, lockbox, ES transfer):
  **single lot · OR=1 · Both · stop 0.75 · vol 1.25 · ride-to-close · flat EOD · 5-bar trailing stop.**
  = `ORB_3_1.py` at `partial_exit_R=0, trail_bars=5`. Saved as **run #125** (starred).
- **The trailing stop is the whole game.** It halves drawdown (−$26k → −$9k) and doubles MAR
  (15 → 33) vs no trail, for ~25% less gross PnL — which you *make back and more* by sizing up.
- **The 2-lot "book early" partial is optional** — it lifts win-rate (→50-60%) but not MAR. Psychology lever, not an edge lever.
- **Smarter trails were tested and lost:** chandelier ATR trail overfits (great in-sample, worse on lockbox); activation hurts; breakeven@1R is a wash. Simple fixed bar-trail wins forward.
- **Edge is structural:** the NQ config transfers to ES with no re-fit (ES lockbox PF 1.57).
- **Vol-target (risk-parity) sizing is a modest but GENERALIZING win** (unlike the chandelier):
  size ∝ 1/initial-risk lifts lockbox MAR +29% (6.9 → 8.9) and roughly halves drawdown, at the
  cost of absolute PnL at equal average size (you recover it by sizing up into the freed DD budget).
  Best practical form: **risk-parity capped at 3× avg size (`rp-cap3`)**, applied at the execution layer.
- **ML gate does NOT earn its keep on ORB** (per ROADMAP #25) — ORB is already clean/high-volume. Keep the gate for marginal strategies (VWAP FADE), not ORB.

- **Best result — the sizing overlay (§4.7/4.10/4.11):** THREE independent edges *stack* into one
  execution-layer size rule — **risk-parity** (∝1/stop) **× time-tilt** (~2× the morning PF window)
  **× short-tilt** (shorts carry the edge; longs are ~deadweight, PF 1.03 vs 2.74, confirmed on ES).
  Capital-matched, the full stack lifts lockbox MAR **6.9 → 15.0 (+118%)**, PF 1.63 → 2.85, winning
  5/6 WF folds. No entry/exit change (§5.6 deploy rule). *Tilt, don't cut* — truncation/short-only balloon DD.
- Consolidated into reusable code (item F): `augur_engine/sizing.py` + `tools/orb_edge_report.py`.

**Next up: the edge-hunting is done. Ship it — wire the sizing overlay + MAR column into the app (owner-reviewed, changes core PnL semantics), or deploy as-is.** *(E: ride+trailed ensemble = minor smoothing.)*
*(Tested & rejected: smarter trailing (chandelier/activate/breakeven), regime skip `atr_filter`, midday time-stop, morning-only truncation — the trail already handles low-vol/stalled trades; truncation balloons drawdown.)*

---

## 1. Deployable config (current best)

| param | value | why |
|---|---|---|
| `or_bars` | 1 | WF-preferred; 5-min opening range |
| `trade_mode` | Both | two-sided |
| `stop_frac` | 0.75 | validated; **0.5 is a hard floor** (below it PF is a fill artifact) |
| `vol_filter` | 1.25 | skip thin-volume fake pokes |
| `breakout_buf` | 0.0 | trade the touch |
| `target_R` | 0.0 | ride to session close (no fixed cap) |
| `flat_eod` | True | no overnight gap risk |
| `partial_exit_R` | 0.0 | OFF (optional — set 1.5-2.0 only if you want higher win-rate) |
| `trail_bars` | **5** | the risk-adjusted lever — trails the N-bar low/high |

**Measured (full history 2010→2026, net):** $360,640 · WR 41% · PF 1.61 · maxDD −$9,352 · **MAR 38.6**.

---

## 2. Strategy file lineage

| file | what it is | status |
|---|---|---|
| `ORB_1_0.py` | v1 — bare breakout, ride to EOD | superseded |
| `ORB_2_0.py` | v2 — full-featured: ATR stop + partial + bar-trail + vol filter | source of levers |
| `ORB_3_0.py` | **v3 low-DOF deployable** — 5 knobs, no partial/trail (clean WF surface) | base |
| `ORB_3_1.py` | v3 base **+ partial_exit_R + trail_bars** (2-lot scale-out) | **DEPLOYABLE** |
| `ORB_3_2.py` | research fork — chandelier ATR trail + activate + breakeven | research only (invariant-verified == 3.1 when levers off) |

---

## 3. Run ledger (post-prune, ORB family = 13 runs)

Pruned 2026-07-03: removed 4 exact-duplicate re-runs + 3 superseded ETH runs (backup
`optimizer_history.db.bak_20260703_163836_preprune`). Kept:

| id | strategy | source | net $ | WR | PF | maxDD | note |
|---|---|---|---|---|---|---|---|
| 105 | ORB v2 | NQ ETH | $214k | 11% | — | −$35k | kept as the "ETH doesn't work" record |
| 111 | ORB v2 | NQ RTH | $352k | 52% | 1.17 | −$78k | high-DD config |
| 112 ★ | ORB v2 | NQ RTH | $410k | 45% | 1.50 | −$18k | v2 deployable keeper |
| 115-116 | ORB v2 | NQ RTH | $531-619k | 46-54% | 1.3 | −$42-79k | |
| 117 ★ | ORB v2 | NQ RTH | $547k | 55% | 1.49 | −$42k | |
| 118 | ORB v2 | ES RTH | $305k | 40% | 1.44 | −$12k | ES |
| 119 | ORB 3.0 | NQ RTH | $134k | 39% | 1.69 | −$5.8k | SAFE base (0.75/4.5R/holds o-n) |
| 120 | ORB 3.0 | ES RTH | $314k | 39% | 2.51 | −$4k | |
| 121 | ORB 3.0 | NQ RTH | $615k | 20% | 2.50 | −$10k | AGGRO — **0.25 stop below floor, PF inflated** |
| 122-124 | ORB 3.0 | NQ/ES | $251-518k | 43-51% | 1.3-1.4 | −$16-63k | |
| 125 ★ | **ORB 3.1** | NQ RTH | $361k | 41% | 1.61 | −$9.4k | **deployable, WF+lockbox+ES validated** |

---

## 4. Results (measured)

### 4.1 The original question — 119 (safe) vs 121 (aggressive)
Same strategy, different knobs. 119 = 0.75 stop / 4.5R cap / holds overnight → smooth, small.
121 = 0.25 stop / ride-to-close / flat EOD → big PnL but **0.25 is below the 0.5 floor, so its
$615k/PF2.50 was partly a fill artifact.** A safe 0.75 stop with ride-to-close still nets ~$407k
→ the underlying edge is real; the tight stop inflated it.

### 4.2 Exit-lever frontier (full pre-lockbox sweep, MAR-ranked)
The single-lot no-trail config wins on **PnL**; a trail wins on **risk-adjusted return**:

| partial / trail | net $ | WR | PF | maxDD | MAR |
|---|---|---|---|---|---|
| p0 / **t5** | $307k | 41% | 1.61 | −$9.4k | **32.8** ← risk-adj champ |
| p0 / t8 | $310k | 37% | 1.59 | −$9.6k | 32.2 |
| p3.0 / t5 | $348k | 44% | 1.44 | −$15.9k | 21.9 |
| p2.0 / t0 | $354k | 50% | 1.50 | −$22.3k | 15.9 |
| p0 / t0 (single lot) | **$407k** | 38% | 1.49 | −$26.4k | 15.4 ← PnL champ |

Trail (t3/t5/t8) tops the MAR frontier → it's a **plateau, not a spike** (robust). Partial only raises WR.

### 4.3 Walk-forward (expanding window, 6 folds, pre-lockbox)
- PnL-ranked: **6/6 folds OOS-positive**, OOS total $391k. Per-fold champ mostly single-lot.
- MAR-ranked: **6/6 folds OOS-positive**, OOS total $287k. Per-fold champ mostly p0 + trail.

### 4.4 Lockbox one-shot (unseen last 12 mo) — **PASS**
| config | net $ | WR | PF | maxDD | MAR |
|---|---|---|---|---|---|
| p0/t0 (PnL champ) | $84.6k | 40% | 1.59 | −$17.1k | 4.96 |
| **p0/t5 (deployable)** | $54.1k | 40% | **1.63** | −$7.9k | **6.88** |

### 4.5 Trailing research (ORB 3.2) — smarter trail LOSES to simple
| variant | in-sample MAR | lockbox PF | verdict |
|---|---|---|---|
| bar-trail 5 (baseline) | 32.8 | **1.63** | robust winner |
| chandelier 0.15×ATR | **38.9** (best in-sample) | 1.45 | **OVERFIT** — worse OOS |
| bar-trail 5 + breakeven@1R | 34.1 | — | mild in-sample only |
| bar-trail 5 + activate@1R | worse DD | — | hurts (give-back) |

*(Chandelier is scaled in session-range units, so multipliers are small ~0.15, not the 2.5-4 a bar-ATR chandelier uses.)*

### 4.6 ES transfer (NQ config, no re-fit) — **PASS**
| window | net $ | WR | PF | maxDD | MAR |
|---|---|---|---|---|---|
| ES full | $186.7k | 39% | 1.47 | −$7.4k | 25.4 |
| ES lockbox (unseen) | $26.7k | 33% | **1.57** | −$5.4k | 4.97 |

Edge holds on a sibling instrument it was never fit to → **structural**, not an NQ artifact.

### 4.7 Vol-target (risk-parity) sizing — modest, and it GENERALIZES ✅
> **DOES NOT HOLD ON THE LEGAL CROWN (2026-09-28, Custom ML round `tools/fixed_sizing_r1.py`,
> `docs/PREREG_fixed_sizing_r1_2026-09-28.md`).** On #314 at a $30k drawdown, walk-forward ROC is raw 35.3%/yr,
> constant-risk 34.9, morning tilt 25.6, both together 29.3, and the lockbox is worse for all three. The win
> below belonged to the voided ORB 3.x touch-entry base. Do not re-test risk parity or the time tilt on ORB.

Re-weight position size ∝ 1/initial-risk (constant-$ risk per trade) vs fixed 1 contract,
capital-matched (mean size = 1), fee scales with size. `rp-cap3` = risk-parity capped at 3× avg;
`rp-sqrt` = dampened (size ∝ 1/√risk).

| window | scheme | net $ | PF | maxDD | MAR |
|---|---|---|---|---|---|
| full | fixed (baseline) | $360.6k | 1.61 | −$9.35k | 38.6 |
| full | rp-cap3 | $188.8k | 1.73 | −$4.26k | 44.3 |
| full | rp-sqrt | $255.9k | 1.67 | −$5.02k | **50.9** |
| **lockbox** | fixed | $54.1k | 1.63 | −$7.87k | 6.88 |
| **lockbox** | **rp-cap3** | $55.2k | 1.72 | −$6.24k | **8.85** (+29%) |

- Improves MAR on full history (38.6 → 44-51), the unseen lockbox (6.9 → 8.9), and **4 of 6 WF folds**.
  Cuts drawdown ~in half; lifts PF (1.61 → 1.73). **Survives the lockbox** — a real edge, not a mirage.
- Costs absolute PnL *at equal average size* because it downsizes the wide-OR trend days that make the
  fat tail. On a **drawdown budget** (size up to the old DD) rp-sqrt ≈ **+32% return** at equal risk.
- Best practical: **`rp-cap3`**. It's a sizing OVERLAY at the execution layer (contracts per signal),
  not a signal change — see the deploy rule in §5.6 below.
- Caveats: realize it via whole-contract rounding (cleaner on micros/larger accounts); risk-parity
  concentrates size into quiet-day tight-stop trades (the cap + the 1.25 vol filter mitigate the tail).

### 4.8 Regime skip (`atr_filter`) — NO help on the trailed base ✗
Sweep of `atr_filter` (skip a session whose recent 5-session avg range < x × trailing-60 median),
deployable p0/trail5, pre-lockbox, net:

| atr_filter | trades | net $ | PF | maxDD | MAR |
|---|---|---|---|---|---|
| **0.0 (off)** | 3,814 | $306.5k | 1.61 | −$9.35k | **32.8** |
| 0.6 | 3,713 | $294.1k | 1.59 | −$9.35k | 31.5 |
| 0.8 | 3,120 | $232.9k | 1.54 | −$12.46k | 18.7 |
| 1.0 | 2,116 | $142.0k | 1.46 | −$11.31k | 12.6 |

- **Every filter > 0 lowers MAR, PF, and net $; drawdown doesn't improve (gets *worse* at 0.8+).**
  Best value is OFF. Same verdict on lockbox + 0/6 WF folds (best filter = 0.0, so identical to baseline).
- **Why:** the regime report flagged low-vol days as ORB's bleeding bucket on an **untrailed** config.
  The 5-bar trailing stop already exits the quiet-day chop fast, so those days aren't bleeding anymore —
  skipping them just removes trades (some are winners) and *concentrates* the remaining drawdown.
  **Regime-skip and the trail are substitutes, not complements.** Leave `atr_filter = 0`.

### 4.9 Time structure — time-stop ✗, but entry-time reveals a real edge signal ◐
Two session-clock levers (`ORB_3_3.py`, 5m RTH: bar t ≈ 9:30 + 5·t min), net of fees:

**Midday time-stop (force-exit at session-bar X) — REJECTED.** Every setting worsens it:
| time_stop_bar | net $ | PF | maxDD | MAR |
|---|---|---|---|---|
| 0 (off) | $306.5k | 1.61 | −$9.35k | 32.8 |
| 48 (~13:30) | $260.5k | 1.54 | −$13.7k | 19.0 |
Same story as regime-skip: the trailing stop already exits stalled trades; a hard time-exit just cuts winners.

**Entry-time cutoff (only enter before session-bar X) — a real QUALITY signal that generalizes:**
| cutoff | window | trades | net $ | PF | maxDD | MAR |
|---|---|---|---|---|---|---|
| 0 (all day) | — | 3,814 | $306.5k | 1.61 | −$9.35k | **32.8** |
| 6 | first 30 min | 438 | $56.6k | **2.45** | −$4.65k | 12.2 |
| 12 | **first hour** | 1,185 | $158.5k | **2.20** | −$6.42k | 24.7 |
| 36 | first 3 h | 2,189 | $248.6k | 1.99 | −$10.2k | 24.5 |

- **The morning breakouts carry the edge** — PF rises monotonically the earlier you cut off (first-hour
  PF 2.20 vs all-day 1.61). On the unseen **lockbox, cutoff-12 PF = 3.48 vs 1.63**, and it has higher PF
  in **6/6 WF folds**. The quality signal is real and robust.
- **But it's quality-vs-quantity:** fewer trades → less total $ → *naive* MAR favors trading all day
  (32.8 > 24.7). So "just stop trading at 1pm" is NOT a drop-in win.
- **The payoff is edge-concentration, not truncation:** trade first-hour-only and **size up** (the higher
  PF supports more risk/trade), or tier size by time-of-day. Paired with §4.7 sizing this could match the
  all-day $ at lower drawdown, far fewer trades, less fee/slippage drag. → **backlog item G.**

### 4.10 Entry-time × sizing (item G) — the combo WINS ✅ *(best result of the study)*
> **DOES NOT HOLD ON THE LEGAL CROWN (2026-09-28, Custom ML round `tools/fixed_sizing_r1.py`,
> `docs/PREREG_fixed_sizing_r1_2026-09-28.md`).** On #314 at a $30k drawdown, walk-forward ROC is raw 35.3%/yr,
> constant-risk 34.9, morning tilt 25.6, both together 29.3, and the lockbox is worse for all three. The win
> below belonged to the voided ORB 3.x touch-entry base. Do not re-test risk parity or the time tilt on ORB.

Capital-matched to the **same total $risk budget** (a fair "where do you spend the risk?" test).
Tier weights (morning ×2 / midday ×1 / afternoon ×0.5) are a **fixed a-priori rule** → lockbox is clean OOS.

| scheme (capital-matched) | full MAR | lockbox MAR | full PF | lockbox PF |
|---|---|---|---|---|
| baseline all-day, size 1 | 38.6 | 6.88 | 1.61 | 1.63 |
| risk-parity alone (A) | 44.3 | 8.85 | 1.73 | 1.72 |
| time-tiered alone | 38.8 | 10.52 | 1.89 | 2.08 |
| morning-only truncation | 29.7 | 7.67 | 2.31 | 3.48 |
| **time-tiered × risk-parity (the combo)** | **48.1** | **12.74** | **2.02** | **2.16** |

- **The two edges stack.** Time-of-day tilt and risk-parity are independent; combined MAR (48.1 full,
  **12.74 lockbox = +85% vs baseline**) beats either alone. Combo MAR > baseline in **5/6 WF folds**,
  higher PF in all 6. Best risk-adjusted result in the whole ORB study.
- **Truncation is the wrong way to use the morning edge** — morning-only MAR (29.7) is *below* baseline:
  concentrating the whole risk budget into 31% of trades balloons drawdown. **Keep all trades, tilt size.**
- **Deploy = execution-layer overlay** (no entry/exit change): `size ∝ time_weight(entry_hour) ×
  cap3(1/stop_dist)`, then hard-cap the final size (§5.6). Raw combo maxSz ~14× → cap it for realism.
- Honest caveats: the tier weights are deliberately **un-tuned** (a-priori) to avoid overfit — surviving
  the lockbox un-tuned is the signal; a fitted weight curve would need its own WF. The `WR` on morning-only
  rows is a display artifact (zeroed afternoon trades dilute it) — read PF/MAR, not WR, there.

### 4.11 Long/short asymmetry (item D) — shorts carry the edge ✅ *(2nd-biggest finding)*
Split the deployable's trades by side (net of fees, size 1):

| side | trades | net $ | PF | MAR |
|---|---|---|---|---|
| **LONG only** | 2,199 | $11.8k | **1.03** | 0.30 |
| **SHORT only** | 1,865 | $348.9k | **2.74** | 41.2 |

- **The longs are ~deadweight; the shorts are the whole edge.** Holds on the lockbox (SHORT PF 2.71 vs
  LONG 1.04) and **transfers to ES** (SHORT PF 2.18 vs LONG 1.09) → structural index-futures behaviour,
  not an NQ artifact. Plausible mechanism: indices gap up overnight, so the intraday *long* break of the
  tiny opening range buys the post-gap high and gets faded; *short* breaks catch the sharp risk-off moves.
- Stacks with everything (capital-matched):

| scheme | full MAR | lockbox MAR | lockbox PF |
|---|---|---|---|
| baseline | 38.6 | 6.88 | 1.63 |
| + short-tilt L0.5/S1.5 (alone) | 53.6 | 8.10 | 2.08 |
| G combo (time × rp) | 48.0 | 12.74 | 2.16 |
| **G combo + short-tilt (full deploy stack)** | **71.5** | **15.00** | 2.85 |
| full stack, short-**only** | 82.4 | 11.64 | **3.80** |

- **Short-*tilt* beats short-*only* on MAR** (a little long diversifies the drawdown) — same "tilt, don't cut"
  lesson as truncation. Full deploy stack: **lockbox MAR 15.0 = +118% vs baseline**, PF 2.85; 5/6 WF folds beat baseline.
- **The whole stack transfers to ES** (no re-fit, `python tools/orb_edge_report.py ES`): ES lockbox
  MAR **5.0 → 13.5 (+170%)**, PF 1.57 → 3.10, each lever adding monotonically (short-only ES lockbox PF 4.99).
  The short-tilt is the dominant lever on both instruments → the overlay is structural, not an NQ fit.
- **Caveats (deploy short-tilt, not hard short-only):** this is a 2010-2026 *secular-bull* sample; short
  books carry squeeze / gap-up tail risk; the short *direction* was chosen after seeing the split (though
  it's stark, OOS-confirmed, and cross-instrument). A regime flip could revive longs / punish shorts —
  size the tilt, keep some long, and re-check per regime.

### 4.12 Auto-Validate vs the deployable — the PF objective goes short-only (2026-07-09)
Reconciliation ask: compare 3.0 (137) vs 3.1 side-by-side, all auto-validated the same way. Two findings:

**(a) Auto-Validate on `ORB_3_1.py` does NOT reproduce 125 (run #150).** Same pipeline as 137 (NQ 5m RTH
no-adj, cost 0.533, discover=auto, 300 trials, 12mo lockbox). It PASSED but discovered a **short-only**
champion — `or1/stop1.75/trail6/target4.0R/partial1.5/atr0.6` — because Auto-Validate ranks by PF/robustness,
so it re-finds the §4.11 short edge and drops the near-break-even longs. *"Auto-validate the strategy" ≠
"validate 125"; to stamp the deployable you must PIN its params* — see `augur_strategies/ORB_3_1_125.py`
(deploy-lock: search space collapsed to the single 125 config → run #~151).

**(b) 4-way head-to-head** — each config's EXACT params on identical no-adj data (cost 0.533, full 2010–2026;
ALL 6/6 folds net-positive + lockbox-positive → *none overfit*), `tools/…/compare_configs.py`:

| config | net $ | max DD | PF | trades | **MAR** | LB PF |
|---|--:|--:|--:|--:|--:|--:|
| 136 · 3.0 grid argmax (or3/stop.75/ride, Both) | $561k | $26.5k | 1.40 | 4,060 | 21.1 | 1.29 |
| 137 · 3.0 auto-validate (or1/stop1.75/4.5R, Both) | **$567k** | $40.2k | 1.47 | 3,951 | 14.1 | 1.51 |
| **125 · 3.1 deployable** (or1/stop.75/trail5, Both) | $361k | **$9.4k** | 1.61 | 4,064 | **38.6** | 1.63 |
| 150 · 3.1 auto-validate (**short-only**) | $385k | $27.9k | 1.57 | 2,291 | 13.8 | **1.70** |

- **125 stays the risk-adjusted king** (MAR 38.6, DD $9.4k) — the trail's DD magic only appears in the
  Both / tight-stop / ride+trail form; the PF-maximizing search never reaches it.
- **137** = highest PnL + best "Both" lockbox, at 4× 125's drawdown. **136** is genuinely robust, just
  Pareto-dominated (137 on PF/lockbox, 125 on DD) → fine to keep archived. **150 short-only** has the best
  *recent* edge (LB PF 1.70) but 3× 125's DD — a research signal (§4.11), not the deployable.
- **Lever if you don't want short-only:** pin `trade_mode=Both`, or rank discovery by **MAR not PF**
  (why MAR-ranked 125 stays two-sided). Runs 126–133/135 archived (dups of 137 / dominated).

### 4.13 Anatomy of 137's −$40k drawdown + breakeven finding (2026-07-09)
137's max DD (−$40,233) is **Apr 9 → Jul 11 2025**: the tariff-shock crash + V-recovery (NQ 17,276 → low
17,202 → 22,955, +33%). 62 trades / 40 losers. **No session-time or direction filter dodges it — they
INVERT it:** open-hour trades lost −$21.6k (vs the usual morning edge), shorts lost −$21.9k (vs the usual
short edge). A macro shock flips ORB's average edges for a quarter. **Vol circuit-breaker (pause N sessions
after a >X% range day) = REJECTED** — skips too many trades (80 days >4%/yr), costs $30–80k PnL, and makes
the target window *worse* (skips recovery, not losers).

- **Breakeven-after-1.5R = a validated WIN on 137** (BE re-simulator reproduces the engine to $0.00/trade):
  move stop→entry once unrealized ≥ 1.5×risk. Full: **PnL $567k→$579k, max DD −$40.2k→−$30.8k (−24%),
  PF 1.47→1.51**. **Lockbox OOS holds: DD −$16.8k→−$14.2k (−15%), PnL flat, PF 1.53→1.57.** BE-1.0R cuts DD
  further (−$26.8k, PF 1.55) at slightly lower PnL. NOT overfit — improves IS *and* lockbox.
- **Mechanism correction (anti-overfit):** the swan losers did NOT run to huge MFE then give it back —
  median MFE of window losers **0.41R** ≈ all-history 0.39R; only 3/40 reached 2R. So an *extreme* 2R BE
  barely helps; the win is the **moderate 1–1.5R** BE catching the common "wide-stop pokes ~1R then fails"
  pattern across all 16y. It's a broad edge, not a swan patch. Next: add `be_after_R` to ORB_3_0/3_1 as a
  param + Auto-Validate it (candidate deployable — cheapest DD reduction found so far).
- **Time-of-day (full history):** edge is a *morning* phenomenon — 09:30–10:30 PF ~1.8 (+$307k of the total),
  12:00–13:00 lunch chop PF 1.11. Confirms §4.9. (In the Apr-2025 window this inverted.)
- **`close_confirm` (already coded in ORB_3_0.py) is HARMFUL on 137:** $567k→**$175k**, PF 1.47→1.14 —
  entering at the bar CLOSE (vs the range edge) worsens the fill on every real break (~$100/trade × 3,900 ≈
  the whole drop), dwarfing the false-wick savings. **Contradicts the reconcile "+$30k" claim → see §6 TODO.**

### 4.14 BE sweep, gap-free 0.9→2.5 · in-sample vs lockbox (2026-07-11) — run #156

Full `be_after_R` sweep in **0.1 steps, no gaps**, on the #137-lock (NQ 5m, or1/stop1.75/tgt4.5R/vol1.25/
atr0.1/Both). Each level is an **independent** backtest of the optimize window AND the held-out last-12mo
lockbox (own DD/PF), so the risk-adjusted read is honest. Anchor `be=0` reproduces #137 to the dollar
(opt $481,605 + lockbox $85,692 = **$567,297**).

| be_R | IS net | IS DD | IS MAR | LB net | LB DD | LB MAR | LB PF |
|---|---|---|---|---|---|---|---|
| 0.0 (no BE) | $481,605 | $38,730 | 12.4 | $85,692 | $16,779 | 5.1 | 1.51 |
| 0.9 | $493,076 | $26,146 | 18.9 | $78,491 | $14,354 | 5.5 | 1.55 |
| **1.0 ★** | $493,105 | **$23,826** | **20.7** | $81,072 | **$11,491** | **7.1** | 1.54 |
| 1.1 | $493,875 | $25,486 | 19.4 | $79,577 | $12,070 | 6.6 | 1.53 |
| 1.2 | $503,664 | $25,486 | 19.8 | $86,647 | $12,974 | 6.7 | 1.57 |
| 1.3 | $500,149 | $25,486 | 19.6 | $86,352 | $13,914 | 6.2 | 1.56 |
| 1.4–1.5 | ~$495k | $29,308 | ~16.9 | ~$86k | $14,239 | 6.0 | 1.55 |
| 1.6–2.0 | ~$487k | $35–37k | ~13.5 | ~$85k | $14,239 | ~6.0 | ~1.53 |
| 2.1–2.6 | ~$482k | $37–39k | ~12.8 | ~$87k | $16,779 | **5.1** | 1.53 |

- **`be=1.0R` is the champion — best MAR in BOTH windows** (IS 20.7, LB 7.1); DD −38% IS ($38.7k→$23.8k),
  −32% LB ($16.8k→$11.5k) for a trivial PnL give-up. Robust plateau **0.9–1.3R**. Full-window: $574,177,
  DD −$26,763, PF 1.55, **MAR 21.5** (== run #154).
- **Why #153's raw pick (2.6R) is hollow:** BE only ever *costs* a sliver of PnL, so a PnL-max objective
  drifts to a high `be_after_R` that barely triggers ≈ plain #137 — by 2.1–2.6R the lockbox DD/MAR are back
  to the no-BE baseline ($16.8k / 5.1). It's not doing BE's job (cutting DD); the gate rightly flagged it WEAK.
  The right objective for a DD lever is **MAR, not PnL** (see §5.1, §5.5).
- Tooling: `tools/orb_be_sweep.py` (re-runnable). Saved as **run #156** ("BE sweep 0.9-2.5 · 137-locked").

---

### 4.15 BE-TRIGGER bake-off — does a smarter arm-signal beat 1.0R? (2026-07-12) — item K

Item H banked `be_after_R=1.0` (arm breakeven at 1.0×risk). **K asks whether a *different arming
signal* protects better.** `augur_strategies/ORB_3_0_BET.py` adds a `be_mode` selector (R / time-bars /
ATR / OR-width / structure) on the **frozen #137 base**; each trigger is swept **in isolation** (only the
trigger moves), on the optimize window AND the held-out lockbox, ranked by **MAR/DD — not PnL**. Anchors
reproduce #137 ($567,297) and BE-R=1.0 ($574,177 / DD −$26,763) **to the dollar**. Tool:
`tools/orb_be_triggers.py`.

Each family's **lockbox champion** vs the R=1.0 control:

| trigger | best thresh | LB MAR | LB DD | LB PF | LB net | IS MAR | verdict |
|---|---|---|---|---|---|---|---|
| **R (control) ★** | 1.0×risk | **7.1** | **$11,491** | 1.54 | $81,072 | **20.7** | — |
| time (bars) | 2 bars | 4.0 | $14,576 | 1.60 | $58,611 | 18.7 | **loses** |
| ATR (×session) | 0.4 | 6.5 | $13,944 | 1.62 | $90,982 | 14.7 | richer, not safer |
| OR-width | 1.75×OR | 7.1 | $11,491 | 1.54 | $81,072 | 20.7 | **≡ R** (identical) |
| structure (1st HL/LH) | — | 3.2 | $18,162 | 1.47 | $58,971 | 16.6 | **loses** |

- **Verdict: nothing beats static `be_after_R=1.0` on risk-adjusted terms.** It has the best lockbox MAR
  (7.1) AND the lowest lockbox DD ($11.5k) AND the best in-sample MAR (20.7). **K confirms H — keep 1.0R.**
- **OR-width ≡ R (identical row) — not a new lever here.** Because risk = `stop_frac`×OR = 1.75×OR, arming
  at 1.0×risk *is* arming at 1.75×OR-width. OR-width only becomes distinct if `stop_frac` varies; with #137's
  stop pinned it's the same trigger in different units. (Useful check: both code paths agree to the dollar.)
- **ATR (0.4×session range) is the honest runner-up — but a different objective.** It arms *later* (larger
  distance), so it books more upside (LB net $90,982 / PF 1.62 vs $81,072 / 1.54) at a *worse* drawdown
  (LB $13.9k; IS DD $32.5k, IS MAR 14.7). A "let it breathe" variant that wins on PnL/PF, not DD — the
  opposite of what a breakeven is for. (If we ever optimize for PnL not DD, revisit ATR.)
- **Time and structure lose outright.** A pure time→BE arms regardless of price (wicks out / locks in
  underwater); the first-higher-low fires too eagerly. Every step trails the R control in both windows.
- **Takeaway:** the R-multiple is the right breakeven trigger and 1.0R stands. Item **K → DONE (verified —
  no dynamic/alternative trigger beats static 1.0R).**

---

### 4.16 Ensemble — 1-lot ride + 1-lot trail (2026-07-12) — item E ✅

Run the #137 entries as a **2-contract book**: Leg A rides to 4.5R/EOD with the validated 1.0R
breakeven (the deployable); Leg B keeps the same entry + 1.75 stop but **trails** the runner on an
N-bar low/high. Blend 50/50 per trade (`tools/orb_ensemble.py`) — the 1-contract-equivalent, so
MAR/DD compare on the same risk basis. in-sample + held-out lockbox.

| window | config | net | DD | MAR | PF | WR |
|---|---|---|---|---|---|---|
| **LOCKBOX** | ride+BE (deploy) | $81,072 | $11,491 | 7.1 | 1.54 | 44% |
| **LOCKBOX** | trail-5 | $53,560 | $10,067 | 5.3 | 1.61 | 40% |
| **LOCKBOX** | **ENSEMBLE ride+trail-5** | $67,316 | **$7,321** | **9.2** | **1.61** | **48%** |
| FULL | ride+BE | $574,177 | $26,763 | 21.5 | 1.55 | 43% |
| FULL | trail-5 | $356,041 | $10,925 | 32.6 | 1.59 | 42% |
| FULL | ENSEMBLE ride+trail-5 | $465,109 | $17,439 | 26.7 | 1.61 | 50% |

- **WIN — the ensemble beats BOTH legs on lockbox MAR (9.2 vs ride 7.1 / trail 5.3) AND has the
  lowest lockbox DD ($7,321 vs $11,491 / $10,067).** Genuine diversification, not just smoothing: the
  ride's and trail's drawdowns don't coincide, so blending cuts tail risk *below either leg* and lifts
  risk-adjusted return *above both*. Lockbox **MAR +30%** over the ride-only deploy, **DD −36%**.
- **Robustness is the story.** Full-window, trail-*only* has the highest MAR (32.6) — but out-of-sample
  its MAR (5.3) sinks BELOW the ride; the ensemble is the only config whose lockbox MAR beats the ride.
  Best PF in every window (1.61) and the highest win rate (48–51% — the trail leg books more greens).
- **trail-5 is the best runner** (trail-3/8 within noise); ride+trail-5 ≈ ride+trail-8.
- **Caveat:** 2 contracts = **2× fees + 2× margin**; the blend is the 1-contract-equivalent (average).
  Worth it only if you trade ≥2 lots. WF-folds + ES transfer of the ensemble are still TODO before deploy.
- Tooling: `tools/orb_ensemble.py`. Item **E → DONE (WIN — ensemble beats both legs on lockbox MAR + DD).**
- **FLOOR RULE, FIRST RUNS (2026-08-03).** #189 (ORB-19) = ORB under the new rule, champion
  BIT-IDENTICAL to #180/#187, gate crown moves rf@55 -> rf@50. Held-out year: no-gate $67,493,
  rf@55 $64,568 (the old crown actually TRAILED no-gate on dollars), rf@50 $81,464. So the rule
  picked up +$16,896 of held-out money on the same champion, by a rule fixed BEFORE the run.
  #188 (ENGU-Q-10) = ENGU-Q under the new rule, crown xgb@0.50 -> xgb@0.45, lockbox FAILED again
  (gated -$26,485 vs no-gate $56,384; the old rule failed too at -$64,585). CAVEAT: #188's
  CHAMPION CONFIG differs from #183's, so it is not a controlled A/B of the rule — the job params
  I reconstructed did not exactly reproduce the runner's #183 search. The finding that survives
  regardless: **ENGU-Q's ML gate is harmful out-of-sample under both rules — do not deploy a gate
  on ENGU-Q.** A genuinely virgin test of the rule is still open (ENGU-Q on ES 1m has never had a
  gate run).
- **Canonical ensemble run = #192 (ORB-20)** (2026-08-03; champion bit-identical to #180 onward).
  Adds: 2B contiguous IS/WF calendar slices (reconciles with 2C -- both now read IS $52,053 /
  WF $365,871, summing to the real $417,924; the old 2B "IS" was the search 75/25 split score
  $181,430 and did NOT add up), gate grid 45/50/55/60 with the min-keep floor, and 2K model picks
  scored on walk-forward AND the held-out year.
- **2K STEERING VERDICT (from #192, the first run with WF+LB on model picks).** Five of six
  surrogates picked the SAME config: IS $178,980 / WF $359,898 / LB $69,478 (243 trades). The
  crowned champion: WF $365,724 / LB $67,493. So the ML-steered picks are ~1.6% WORSE on
  walk-forward and ~2.9% BETTER on the held-out year -- a wash, well inside noise. quadratic is
  the outlier again (IS $114,130 / WF $224,420 / LB $67,308), still extrapolating outside the
  sampled box. READ: the steering is not finding a better config than the plain search on ORB;
  it earns its keep by making the search cheaper, not better.
- **Canonical ensemble run = #187 (ORB-18)** (2026-08-03; supersedes #186/ORB-17 and #185/ORB-16,
  each bit-identical on every champion number). #186 added measured WF-through-lockbox blocks;
  #187 adds the CUT-OFF SWEEP: every 1% gate cut-off from 40% to 70% per model, priced from the
  walks the gate already does (scores never depend on the cut-off). Renders as full curves in the
  2C CUT-OFF EXPLORER expander.
- **RF plateau (from #187's sweep).** Tuning-years dollars sit on a broad plateau ~45-52%
  ($480-500k, peak $500k @ 47%); below 44% decays (junk trades let in), above ~53% money falls
  steadily as trades get cut. Tuning MAR ridge ~50-58% (peak 81.6 @ 56%; the 99.7 @ 69% is a
  small-sample artifact, 547 trades). Held-out year (HINDSIGHT, reporting only) independently
  agrees: $ peak 45% ($85.2k), 50-51% ~$81.5k, declining above 55%. The official coarse grid
  (50/55/60) straddles the plateau's right edge - 50% sits ON it, the crowned 55% just past it.
  XGB: monotone decline from 40% (its best is the most permissive setting - weak family here).
  LOGIT: money peak ~48%, collapses above 54%. RULE SHIPPED 2026-08-03 (engine v66.2, owner-approved): gate crowning = NET pre-lockbox $ among candidates within 80% of the best MAR (ties -> higher MAR), candidate grid now 45/50/55/60. First clean test = the next strategy validated; ORB's standing crown stays rf@55 (crowned under the old rule) until then. DISCIPLINE: re-picking a cut-off from this sweep
  on THIS run is selection-after-peek; the clean path stays "pre-register the floor rule + finer
  grid, first clean test on the next strategy".
- **Superseded: #185 (ORB-16)** (2026-08-03; supersedes #184/ORB-15, which superseded
  #180/ORB-13). Bit-identical to all of them on every champion number. #185 adds the WALK-FORWARD
  DATE RANGE (2016-06-24 -> 2025-06-30) and per-variant IS / WF calendar slices, so 2C can be read
  over the same stretches as the 2B config matrix. IS = 2010-06-07 -> 2016-06-24.
  Filter over the WF years vs the ungated champion ($365.9k / PF 1.62 / 2,213 trades):
  RF @ 50% $439.5k / PF 2.37 · RF @ 55% (crowned) $406.4k / PF 2.91 · RF @ 60% $352.6k / PF 3.44 ·
  LOGIT @ 50% $392.6k / PF 1.81 · XGB best $379.1k / PF 2.37. Every RF cut-off beat the ungated
  champion on both dollars and profit factor over those same years.
- **Superseded: #184 (ORB-15)** (2026-08-02; superseded #180/ORB-13).
  BIT-IDENTICAL to #180 and #178 on every champion number — same champion (target 4.0R - trail 12 -
  BE 1.0R), net $485.4k / 2,787 trades / PF 1.567 / DD -$10.6k, lockbox 243 trades $67,493, verdict
  PASS, same chosen gate (rf @ 55%). Re-run ONLY to save data the engine had been computing and
  discarding: each of the 9 gate candidates now carries a MEASURED lockbox + full-run stat block
  (PF / win % / trades / real drawdown), and each selection config carries its optimize-window
  profile — which is what finally populates the PF and WIN % rows in the 2B matrix.
  Window + master PINNED to #180 (2010-06-07 -> 2026-06-30, db_noadj_rth) so the parity check is valid.
  Lineage: #159 (del) -> #175 (arch) -> #176 (arch) -> #178 (arch) -> #180 -> #184.
- **Cross-model read, first time measurable (from #184's held-out year).** Averaged over its three
  cut-offs, on the lockbox: RF $69.4k / PF 3.13 / DD -$4.5k · LOGISTIC $70.4k / PF 2.03 / DD -$7.1k ·
  XGB $47.3k / PF 2.27 / DD -$7.1k. XGB is the weak family here — every one of its three cut-offs
  earned less out-of-sample than every RF and every LOGISTIC cut-off, and XGB @ 50% took a bigger
  held-out drawdown (-$10.1k) than taking every trade (-$8.9k). RF @ 50% is the money leader
  ($81.5k lockbox, $580.2k full run) and RF @ 60% the risk leader (PF 3.98, DD -$2.8k, recovery 22.0)
  against the crowned RF @ 55% ($64.6k / $514.8k). One run is not a rule — check it holds on ENGU-Q
  before treating "avoid XGB" as anything more than a note.
- **CAUTION on curve-derived lockbox drawdowns (measured in #184).** Before the engine saved real
  per-variant lockbox stats, the UI backed the losers' drawdowns out of the 300-point saved equity
  curve — only ~18 of those points fall in the held-out year. EVERY derived figure understated, by
  1.5x to 4x (XGB @ 50%: derived -$2.4k vs measured -$10.1k). Dollars were exact; drawdowns and any
  recovery built on them were not. Do not compare variants on a run made before #184 without this
  in mind.
- **Engine-rerun replication: run #175 — same window (pinned 2010-06-07→2026-06-30), same
  knobs, TODAY's steered/OOS-selection engine.** The new machinery picks winners differently (GP-steered
  search: 80 seed + 26 steered trials over 77 configs, then champion crowned by walk-forward steadiness,
  not in-sample score) yet re-derived #159's champion EXACTLY: target 4.0R / trail 12, net $181,431 /
  DD −$10,611 / PF 1.567 / 2787 trades, PASS 6/6, 8/8 folds, lockbox PF 1.594. Boundary detector raised
  NO edge-pin flag on trail=12 (10/11/12 are a flat plateau). Two independent selection methods, same
  answer = #159 is genuine high ground, not a selection artifact. (#175 saved during a Firestore-quota
  outage under a timestamp id, then renumbered 1784848172→175.)
- **Full Auto-Validate (2026-07-12): run #159 — PASS 6/6, 8/8 WF folds held, lockbox PF 1.61.** The
  ensemble as one strategy (`ORB_3_0_ENS.py`, 50/50-blend accounting; anchor == the harness to the
  dollar). Base pinned to #137; runner knobs open — discovery picked **target 4.0R / trail 12** (net
  $181,431 / DD $10,611 / PF 1.57 in-window); §4.16's 4.5R/trail-5 sits on the same plateau (trail 3–12
  all close). The most complete report card in the family: better PF and DD than the single-lot master.
- **ES transfer (2026-07-12) — PASS, no re-fit.** The NQ ensemble config dropped onto ES 5m RTH beats
  the ES single-lot the same way it does on NQ: full MAR **22.8 vs 17.4** (tgt4.5/tr5), lockbox MAR
  **3.4–3.9 vs 2.5**, LB PF 1.42–1.44 vs 1.33, DD −35% both windows. #159's champion (tgt4.0/tr12)
  and the §4.16 book (tgt4.5/tr5) sit on the same plateau on ES too. **The ensemble structure is
  instrument-independent — E is fully hardened (WF ✓ lockbox ✓ gates ✓ ES ✓).**
- **Master single-lot report re-run the same day: run #157** (`ORB_3_0_BEAV.py` — #137 base space OPEN,
  `trade_mode` pinned Both after the first pass wandered Short Only per §4.12, BE 1.0R baked into every
  config). **PASS 6/6, 8/8 folds, lockbox PF 1.49**, 200-config space on the tiles. NOTE: with BE baked
  in, discovery's champion is **or3 / stop 1.25 / tgt 3.5R / atr 0.2** (net $174,480 / DD $14,001) — a
  *milder* base than #137's or1/stop1.75/tgt4.5. The #137+BE exact config remains the reference deploy
  (#154/#156 validated); #157's space shows the BE-on surface around it.

---

### 4.17 Black-swan / regime filters — daily-trend structure + VIX (2026-07-12) — item M

Owner idea: "biggest DD was COVID — filter black swans (daily lower-lows, VIX)". **Premise check
came back the other way:** on the deploy config (BE 1.0R) the worst underwater episodes are
**post-spike CHOP, not crashes** — #1 2025-04-09→07-11 (−$27.4k, tariff-chop; the window still *nets*
+$26.6k), #2 Sep–Dec 2021 (−$18.0k), #3 Feb–Jul 2023 low-vol grind (−$18.0k); **COVID is only #4**
(−$16.2k) and Feb-15→Apr-30 2020 *nets +$4.1k*. ORB feeds on vol expansion (2022 = best year).

Tested both filter families anyway (`tools/orb_regime_filters.py` — trade-list overlay, causal
prior-day signals, ^VIX daily via yfinance). Deploy config, full window + lockbox:

| filter (skip when…) | full net | full DD | full MAR | LB MAR | short PnL removed |
|---|---|---|---|---|---|
| **none (baseline) ★** | **$574,177** | $26,763 | **21.5** | **7.1** | — |
| prior day lower-low | $321,277 | **$15,677** | 20.5 | 5.0 | −$161,165 |
| 2 consecutive lower-lows | $432,476 | $20,943 | 20.6 | 6.0 | −$84,196 |
| lower-high AND lower-low | $372,131 | $22,201 | 16.8 | 2.6 | −$118,595 |
| close < SMA20 / SMA50 | $277k / $262k | ~$26k / $23k | 10.5 / 11.4 | 2.9 / 5.6 | −$187k / −$177k |
| VIX > 20 / 25 | $353k / $432k | $21k / $27k | 16.8 / 16.2 | 5.0 / 5.6 | −$139k / −$60k |
| VIX > 30 (least bad) | $520,598 | $25,699 | 20.3 | 6.7 | **+$11,760 (losers)** |
| VIX > 40 | $523,309 | $30,951 | 16.9 | 7.1 | −$980 |

- **Verdict: NO filter improves MAR in either window — keep the base unfiltered.** Down-regime
  filters amputate the SHORT side, which carries ORB's edge (§4.11, short PF 2.74): the lower-low
  skip cuts DD to $15.7k but burns $253k of net ($161k of it short wins) → MAR *falls*.
- VIX>30 is the only near-wash (the trades it removes include net-losing shorts) — still no MAR gain.
- **What actually addresses the DD:** the levers already banked — breakeven 1.0R (−33% DD), the
  ensemble (#159, lockbox DD −36% vs ride), and the §5.6 risk-parity sizing (wide ranges → smaller
  size, which *automatically* de-risks crisis vol without cutting the short edge).

---

### 4.18 Entry-confirmation bake-off — close-confirm rejected in every flavor (2026-07-12) — item J

The contradiction: reconcile said TV's close-based model (skip false wicks) netted **+$30k more**
over 15y, but `close_confirm=True` on #137 was **−$392k**. Was the wick-skip good and only the
close-price *fill* bad? `ORB_3_0_CC.py` separates confirmation from fill (`entry_mode`) on the
frozen #137+BE base; `tools/orb_close_confirm.py` runs all modes, IS + lockbox. Anchors reproduce
#137, #154 and the −$392k trap ($174,677) **to the dollar**.

| entry mode (be=1.0) | IS net | IS MAR | LB net | LB MAR | LB n | verdict |
|---|---|---|---|---|---|---|
| **touch the level (deploy) ★** | **$493,105** | **20.7** | $81,072 | **7.1** | 242 | keep |
| close-confirm, fill at close | $137,731 | 4.2 | $29,266 | 1.3 | 238 | ✗✗ |
| close-confirm, fill next open | $131,317 | 4.0 | $29,549 | 1.3 | 219 | ✗✗ |
| close-confirm, limit at level | $5,976 | 0.2 | $16,646 | 1.6 | 86 | ✗✗✗ |

- **Verdict: the touch entry IS the strategy — item J → DONE (close-confirm rejected).** Every
  confirmation flavor loses ~72–99% of the net, in both windows, long before fees.
- **The decomposition kills the "it's just the fill" theory:** fill-at-close ≈ fill-at-next-open
  (both ~$131–138k IS) — so the damage is the **confirmation delay itself**. On a 1-bar OR the real
  breaks are momentum bars; waiting for the 5m close means chasing the move by most of a bar, which
  wrecks the R-geometry on every winner. The 306 skipped false wicks (−$149k) are *cheap* next to that.
- **The TV-style "limit back at the level" is the worst of all:** only 46% of sessions ever retrace
  to fill (1,715 vs 3,709 IS) — the runaway breaks that never look back ARE the ORB edge, and this
  entry structurally misses exactly those. IS net ≈ $6k. Case closed.
- **Resolving the reconcile number:** TV's +$30k was a *fill-model artifact* on a different config
  comparison, not harvestable alpha — implemented any realistic way on the deploy config, the
  close-based entry destroys the edge. The engine's touch-fill stays; false wicks are the cost of
  catching runaways.

---

### 4.19 Owner-brainstorm round 1 — N · O · Q · S · T · W tested (2026-07-12)

Six of the ten proposed levers, each with anchors + in-sample AND lockbox. **None earns a deploy
change; two produced bankable knowledge.** Deploy config throughout (BE 1.0R).

**N — DD-throttle sizing (half size while the book is >$X underwater) — ✗ fails the lockbox gate.**
Full-window MAR jumps (21.5 → **26.2** at X=$15k/f=0.5; the throttle tames the long grind episodes)
but lockbox MAR drops in EVERY variant (best 6.5 vs 7.1) — a throttle structurally re-risks late in a
V-recovery, so it bleeds the rebound year. f=0 (full stop while underwater) is a catastrophe (92%
halted, net ≈ $2k) — confirms the M lesson from the equity side. Tool: `tools/orb_meta_sizing.py`.

**O — equity-curve gate (size down when equity < its rolling k-trade mean) — ✗ same shape.**
Best full MAR 25.7 (k=20, f=0.5) but lockbox 5.2 vs 7.1. Same structural flaw as N.

**Q — re-entry / stop-and-reverse (2nd trade after a stop-out) — ✗ all three modes lose.**
`ORB_3_0_RE.py` (rebreak / flip / sar; anchor `none` == #154 to the dollar). IS MAR craters 20.7 →
12–14 on all modes (extra trades add DD ~50% faster than net); `flip` adds +18% lockbox net
($95.5k vs $81.1k) but still loses MAR in both windows; `sar` is clearly bad (LB MAR 3.7).
Whipsaw days don't pay for a second shot. Tool: `tools/orb_reentry.py`.

**S/T — context diagnostics (ON-range confluence · gap-vs-side) — ◐ no lever, good map.**
`tools/orb_context_buckets.py`. **No toxic bucket exists** (every context is net-positive → nothing to
filter — M holds). But expectancy is very lopsided, and both signals point the same way:
| golden bucket | n | avg$/trade | PF |
|---|---|---|---|
| SHORT on a big **gap-up** day (against-gap) | 579 | **$319** | **2.47** |
| SHORT inside the ON range | 1,060 | $271 | 2.24 |
| LONG beyond the ON high (chasing) | 1,165 | $50 | 1.18 |
| LONG with a big gap-up | 676 | $53 | 1.20 |
This is the §4.11 short-edge seen through a finer lens: **responsive shorts against overnight
strength are the cream; longs chasing overnight highs are marginal (but still positive).** Optional
future refinement: a 4th tilt dimension for the §5.6 sizing overlay (gap/ON context) — deferred to
avoid over-conditioning the overlay (already 3 factors).

**W — portfolio blend ORB × ENGU-Q — ◐ mechanism confirmed, partner not ready.**
`tools/orb_portfolio.py`. Daily-PnL correlation ORB(NQ 5m) × ENGU-Q(ES 1m, validated defaults):
**−0.03 over 4,001 trading days** — genuinely uncorrelated, exactly what a portfolio wants. BUT the
ENGU-Q defaults collapse over the full 16y (PF 1.08, MAR 1.6, DD $73k — its validation window was
far shorter), so every blend dilutes ORB (blend MAR 9.1–16.8 vs ORB alone 21.5). **Bank the
correlation; revisit W when ENGU-Q has a full-window-validated config.** (Also: #158's Auto-Validate
verdict was FAIL 4/6 — the ENGU-Q free-search config is not blendable either.)

**Still open from the brainstorm:** P (chop detector), R (failed-break fade), U (pyramid at +1R),
V (order-flow delta — forward-test only, months of data).

---

### 4.20 Owner-brainstorm round 2 — U · R · P tested; the sweep is complete (2026-07-12)

**U — pyramid at +1R (add lot B when the trade proves itself) — ✗ crushed by the at-entry ensemble.**
`ORB_3_0_PYR.py` (lot B = resting stop at entry ± pyramid_at_R × risk, stop at lot-A entry, N-bar
trail; 2-contract-capital blend accounting identical to the ensemble). Every variant loses BOTH
windows by a wide margin: best pyramid IS MAR 18.4 / LB 5.6 vs ensemble **27.0 / 9.2**. Adding at +R
is buying the extension — lot B enters a full R worse than lot A and trails out on every pullback,
while lot A's entry risk was already neutralized by the breakeven. **The at-entry ensemble stays.**
Tool: `tools/orb_pyramid.py`.

**R — failed-break fade — ✗ no standalone edge exists.**
`ORB_FADE_1_0.py` (first pierce of an OR edge that closes back inside → trade AGAINST it; stop
beyond the wick +0.15×rng; target far edge / R-multiples; vol-gated variant fades only the pokes the
deploy ORB actually entered). **Every config is NET NEGATIVE in both windows** (PF 0.74–0.93,
IS −$33k to −$63k). The −$149k the wicks cost ORB is NOT sitting there in reverse: a failed break
leads to **chop, not reversal** — both directions lose on those days once fees are paid. Useful
negative: don't try to monetize the trap from either side.

**P — chop detector on the OR — ◐ hypothesis inverted; nothing new to build.**
Diagnostics on the deploy trades (causal at entry): **wide-OR days are the BEST bucket** (OR >30% of
the trailing 20-day range: PF 1.80, $259/trade, 53% WR) — not the chop hazard; no OR-width bucket is
toxic. Break-delay buckets restate item C/G: mid-morning breaks (7–15 bars) are the cream (PF 2.33,
$330), late breaks (16+ bars, 63% of trades) are the thin-edge bulk (PF 1.30, $82) — still positive,
already handled by the §5.6 time-tilt. **Chop is not identifiable before entry; the sizing overlay
already prices the identifiable part.**

**Brainstorm scoreboard (10/10 addressed):** N ✗ · O ✗ · P ◐ · Q ✗ · R ✗ · S ◐ · T ◐ · U ✗ · V ⏳
forward-test (needs delta history) · W ◐ (blocked on a full-window ENGU-Q). **Zero deploy changes out
of ten ideas — the book (touch entry · BE 1.0R · at-entry ensemble · §5.6 sizing) survived every
challenger. Banked upside: the gap/ON-context tilt map (§4.19) and the −0.03 ORB×ENGU-Q correlation.**

### 4.21 ORB 3.1 at 1-minute granularity (challenger round 2, 2026-07-13) — ✗ CLOSED by item X (slippage-fragile)

Ran the champion through the engine on the **NQ 1m RTH master** (pre-lockbox, cost 0.533): 68 configs —
or_bars {1,2,3,5} × stop {0.75,1.0,1.5} × vol {0,1.25} × trail {10,20,30} + the 5m-analog row.
- Best: **or_bars=1 (a 1-MINUTE opening range — impossible on 5m), stop 0.75, vol 1.25, trail 10** →
  n=3,865, $257k, PF 1.87, DD −$8.4k, **MAR 30.8** vs the 5m champion's 32.8 on the same window.
- BUT every competitive 1m config carries an avg loss of 5.4–6.2 pts — under the ~8-pt floor where the
  exact-stop-fill + 0.25-pt slippage assumption stays honest (the §8 tight-stop artifact). The numbers
  are optimistic as shown; do NOT deploy off them.
- The 1m "analog" of the 5m champion (or=5, trail=25) scored only MAR 11.8 — a discrete 5-bar-5m trail
  is NOT equivalent to a rolling 25-bar-1m trail; granularity changes the trail's character entirely.
- **Open test → backlog item X (slippage stress-test):** rerun the 1m grid at 0.5 / 0.75 / 1.0-pt
  slippage. If the or=1 family still clears MAR ~25+ at 0.75 pt, the 1-minute opening range becomes a
  real deploy candidate; if it collapses, close the item. Reproduction: session scratchpad
  round2_triage_report.md / shotA_orb1m.py (challenger program, BACKTESTING_STACK.md §3).
- **Item X RESULT (2026-07-13, run same session):** stress-tested at 0.25/0.5/0.75/1.0-pt slippage
  (18 configs re-costed from gross trades, shortcut verified against a direct engine run to the dollar).
  At the 0.75-pt test point the or=1 family's best = **MAR 24.3** (family median 21.2) — below the
  pre-registered ≥25 bar — while the 5m champion holds **MAR 28.3 under identical stress** (still ≥25
  out to 1.0-pt). The 1m family is genuinely more slippage-fragile (its 5–6-pt avg losses are the
  mechanism), not a symmetric-cost effect; or=2 is uniformly worse than or=1 at every level.
  **✗ CLOSED — the 5m champion stands; 1m ORB is not a deploy candidate.** Repro: session scratchpad
  itemX_slippage_report.md / itemX_slippage.py.

### 4.22 Overnight holdover (challenger round 3, 2026-07-13) — ✗ flat-EOD is CONFIRMED optimal

Grafted overnight holds onto the champion on the **ETH master** (stop live on every Globex bar,
gap-honest fills, roll-Wednesday force-flat): hold_R {always, 0, 0.5, 1, 2} × {exit next open, ride
with trail, 3/10-day caps} = 15 variants + the flat-EOD baseline.
- **Every variant loses MAR.** Best (hold only ≥2R winners, ride, 3-day cap): 32.02 / $299.5k vs the
  flat-EOD baseline's 32.78 / $306.5k — and it degrades monotonically to MAR 8.0 for
  hold-always/next-open. Overnight adds gap + roll risk without adding edge on these entries.
- Corollary banked for ANY future overnight variant: the NOADJ contract-roll seam (~77 pts/quarter)
  lands a few days BEFORE roll-Wednesday (the stitcher rolls on volume dominance, not the calendar) —
  a Wednesday flatten is only a backstop; an overnight strategy must detect the seam itself.
- **CLOSED — do not revisit without new data.** Full record: BACKTESTING_STACK.md §3 (challenger
  rounds 2–3), session scratchpad round3_triage_report.md / shotE_holdover.py.

---

### 4.21 Round-3 batch 1 — compression GRADUATES; calendar is flat (2026-07-16)

`tools/orb_round3_batch1.py` (anchor reproduces #154 to the dollar). Deploy config, tilts not filters.

**X1/X2 — Crabel compression: the first graduating add-on since the breakeven. ✅ (small but real)**
Sessions after an NR7 day (prior daily range narrowest of 7) or an inside day carry a fatter edge
(NR7 PF 1.63 vs 1.54; inside PF 1.64 / avg $187 vs $140), exactly as the literature claims. Sizing
UP on those sessions passes the strict IS+LB gate — a robust plateau across two signals × three magnitudes:

| tilt | IS MAR | LB MAR | verdict |
|---|---|---|---|
| baseline | 20.70 | 7.06 | — |
| NR7 ×1.1 / ×1.25 | 20.82 / **20.98** | 7.26 / **7.56** | **PASS both** |
| NR7 ×1.5 | 20.38 | 8.06 | fails IS (too big) |
| inside ×1.1 / ×1.25 / ×1.5 | 20.80 / 20.95 / **21.20** | 7.28 / 7.62 / **8.03** | **PASS all three** |
| union (NR7∪inside) ×1.25+ | 20.5 | 8.0+ | fails IS by a hair — use the individual signals |

- **Deploy note:** this is a *sizing-overlay refinement*, not a config change — candidate 4th factor for the
  §5.6 rule (`size ×1.25 on post-NR7 / post-inside sessions`). ID+NR4 (the web's "premium" combo) **inverted**
  on NQ (PF 1.32, avg $90) — do NOT use the combo, use the two signals separately.
- **X9/X10/X12 — calendar: flat.** Weekday spread mild (Mon PF 1.39 … Wed/Thu 1.66/1.68 — noted, not actioned:
  post-hoc weekday weights = snooping); OPEX / month-end / pre-holiday ≈ baseline. Quarterly **roll week PF 1.84**
  (n=378) is the only standout — worth a pre-registered follow-up, not an action today.
- **X11 (FOMC)** pending a verified 2010–2026 meeting-dates file — not approximated on purpose.

---

### 4.22 Round-3 batches 2–4 — RVOL / VWAP / measured-move / breadth (2026-07-16)

Three harnesses built by parallel subagents (all anchors reproduced #154 to the dollar), then
**verified by hand before acceptance — and the verification overturned the headline result.**

**X3 — relative volume (RVOL): ✗ does NOT graduate — the first-cut "pass" was look-ahead.**
The subagent's version counted the ENTRY bar's full volume and graduated (LB MAR 7.4–7.5); but the
breakout bar's volume spike *is* the break — circular for a sizing decision made at the touch. With
**strictly-prior** volume (bars before entry only) the rvol≥1.0 tilts **fail the lockbox** (6.52/5.91
vs 7.06); rvol≥1.2×1.25 passes by 0.02 MAR with both neighbors failing — a knife-edge, not a plateau.
`tools/orb_round3_batch2.py` (committed strict-causal). **Banked:** the strict diagnostic is still
cleanly monotone (avg $85→$365, PF 1.40→2.43 by RVOL bucket) — the info is real but arrives too late
to size the entry; a possible future use is intra-trade (size the runner once realized RVOL is known).

**X6 — VWAP-side: ✗ as a tilt; useful map.** Aligned trades PF 1.61 vs opposed 1.10 (avg $158 vs $29)
— but 90% of ORB entries are VWAP-aligned *by construction*, so the tilt is a whole-book leverage bump
(OPT MAR falls). The interesting tail is the opposed 10% (dead weight) — same family as the S/T maps.

**X4 — measured-move targets (k × OR-width): ✗ FAILS.** `ORB_3_0_MM.py` verified geometry-identical
to the deploy at 7.875 OR-widths (= 4.5R × 1.75; anchor to the dollar). The WR thesis works exactly as
advertised — WR climbs to 66% at 1×OR — but never pays: OPT MAR peaks 26.3 at 2.5×OR yet **every**
shorter target loses the lockbox (best LB 6.4 vs 7.1). The familiar IS-only mirage; **the wide 4.5R
target stands.** Tool: `tools/orb_round3_batch3_mm.py`.

**X7 — ES↔NQ breadth: ✗ FAILS cleanly.** With a 1-bar OR, ES breaks its range within minutes, so the
"confirmation" is a coin-flip on ES's first wiggle: CONFIRMED trades (PF 1.54, avg $139) are actually
*slightly worse* than OPPOSED (1.56, $155). All tilts fail both windows; nothing pre-registerable.
Tool: `tools/orb_round3_batch4_breadth.py`.

**Round-3 final: 1 graduate (compression ×1.25, §4.21) · everything else honest fails or maps.**
The methodology note that matters: **two of round 3's "wins" died on verification** (RVOL look-ahead;
the web's ID+NR4 combo inverted). Anchor + strict causality + both-windows MAR is what keeps the book real.

---

### 4.23 Round-3 wave 2 — X5 · X8 · X11 · X13–X19 (2026-07-17) — round 3 CLOSED

Four subagent harnesses, all anchors to the cent, verified by hand. **Nothing new is adopted; two
mechanical passes were rejected on inspection; the diagnostics converge on one factor.**

**X8b — break WITH the OR bar's close, ×1.25: mechanical PASS on a real plateau — NO-ADOPT.**
The two populations are economically identical (WITH avg $150 / PF 1.56 vs AGAINST $145 / 1.55): a
tilt between twins can only "win" through drawdown-path luck (the lockbox DD stretch happens to be
light on WITH trades). A pass without a per-trade edge is a coincidence, not a signal. Not promoted.

**X13 — lunch-hour trail tightening: mechanical pass at lunch_trail=4 — NO-ADOPT.** OPT MAR 27.0→27.3,
LB DD untouched ($7,321 in every cell), and lt=4 is one step from the off state — convergence to
baseline, not an effect. **X14 — late-entry tighter stop: uniform kill** (6/6 cells fail; P2's late-break
weakness is not fixable by resizing the stop — it's already priced by the G time-tilt).

**X11 — FOMC days (131 verified dates from federalreserve.gov, spot-checked): tilt fails, map banked.**
FOMC decision-day ORB trades are the worst bucket in the book over 16y — **128 trades, avg $19, WR 26%,
PF 1.05** ≈ a coin-flip paying fees. Half-size passes OPT on a plateau but fails the lockbox (its 8
FOMC trades happened to be positive; the LB DD path contains none) → no backtest tilt. Recorded as a
**live-execution consideration** (expect nothing from FOMC-day entries), dates at `tools/data/fomc_dates.txt`.

**X5 — prior-day value area: FAILS monotone, and the folklore inverted.** "Out of value" entries are
the *weakest* bucket (avg $91, PF 1.33), not the strongest; the 80%-rule adds nothing. The rich cells
are **counter-side traverses** (long from below VAL / short from above VAH: avg $340, PF 2.54) and
**shorts after an open above VAH (avg $362, PF 3.07)** — the same fade-the-extended-open shape as ever.

**X15–X19 maps — five more lenses, one factor.** Prior-close >0.75 → shorts PF 2.30 / longs *negative*
(0.86); up-streak +1..+4 → shorts PF 2.0–3.0 / longs ≤1.28; fresh-air longs are the book's worst pocket
(−$10,304 over 1,041 trades — X17's tilt hypothesis was backwards); unfilled-gap/against-gap PF 2.05;
low-CLV OR bars → shorts PF 2.2–2.7. Every structural lens finds the same thing: **the edge concentrates
in responsive shorts against overnight/prior-day strength; longs chasing strength are dead weight.**
That factor is already partially harvested by the §5.6 short-tilt — a unified "context-tilt v2"
(side × strength-context) is the one pre-registerable follow-up this round leaves on the table.

**ROUND 3 FINAL: tested X1–X19 + V/W. Adopted: compression ×1.25 (§4.21) — nothing else.** Four
mechanical passes were rejected under verification (RVOL look-ahead; OR-close twin-populations;
lunch-trail nil; FOMC lockbox). The deploy book is unchanged and now battle-tested against ~30 ideas.

---

### 4.24 Context-tilt v2 — the pre-registered follow-up FAILS its own bar (2026-07-17) — research CLOSED

`tools/orb_context_tilt_v2.py`. Rule declared before running: *in stretched contexts, fade-side ×1.25 /
chase-side ×0.75*, across three independent strength definitions (gap / prior-close location / streak)
+ their composite; bar = composite passes both windows at both magnitudes AND ≥2 of 3 singles pass.

**Result: does NOT graduate.** Composite fails the lockbox at both magnitudes (LB MAR 6.27 / 6.70 vs
7.06); singles 1/3 (only D2 prior-close-location passes — and selecting the one surviving definition
after the fact is the multiple-comparisons trap the bar exists to catch). D1-gap fails LB decisively.
The five-lens factor is real as a *map* but does not convert into a robust ex-ante sizing rule — the
lockbox year pays the up-context fades at full size and punishes every reweighting of them.

- Note for the §4.21 record: the "compression" row in this tool's stack test is the NR7∪inside UNION,
  which fails IS (as §4.21 already found) — the adopted graduates remain the INDIVIDUAL signals
  (NR7 ×1.25, inside ×1.25–1.5). The stacked curiosity (union × context passing) is built from two
  failing components — not adoptable.
- D2 (prior-close location) alone passed both magnitudes/windows — the only shape a FUTURE test could
  pre-register, on data that doesn't exist yet. Parked.

**RESEARCH PROGRAM CLOSED (2026-07-17).** Items A–M, X1–X19, context-v2: ~30 ideas, 4 overturned
mechanical passes, one adoption (compression ×1.25 on the individual signals). The deploy book —
touch entry · BE 1.0R · at-entry ensemble (#159) · §5.6 sizing (+ compression factor) — is final
pending live data (V delta) or a full-window ENGU-Q (W). Next step is the deploy toggle, not more research.

### 4.25 ML gate as a SIZE TILT, not a keep/skip cut (2026-08-04) — item 171 ✅ PASS

The gate deletes every trade under its cut-off — a CUT, and ORB's loudest lesson is *tilt, don't
cut*. Tested the gate probability as a size weight instead. Pre-registered in
`tools/orb_gate_tilt.py`: crowned ensemble champion (or1/Both/stop1.75/vol1.25/atr0.1/be1.0/
target4.0/trail12, NQ 5m RTH), the gate's own causal walk at threshold 0 (pure scoring — nothing
dropped), a-priori schemes (tier ×2/×1/×0.5 at p≥.55/.45–.55/<.45, copied from the time-tilt shape
at the gate's existing grid break-points; linear clip(1+4(p−.5), .25, 3)), capital-matched on
PRE-lockbox only, 3× cap. Bar: beat flat on MAR in BOTH windows AND beat cut@50 on lockbox.

⚠️ **TWO COMPARISON CONVENTIONS — they give different headlines. Read both.**
- **CAPITAL-MATCHED** (this tool): every row deploys the SAME total dollar risk, so the cut's
  freed budget is redeployed onto the trades it keeps. This is the fair "where do you spend the
  risk?" question, and it is the convention `sizing.py` uses for every other ORB size lever.
- **PER-TRADE-MATCHED** (the run report / §4.25 shipped block below): every row averages one lot
  per trade, so a tilt taking 243 trades deploys ~1.9× the capital of a cut taking 130. This is
  the convention the 2C matrix uses, because it is what the ungated-vs-gated rows already do.

**9 of 12 tilt variants PASS the bar.** Capital-matched, pinned window (2010-06-07 → 2026-06-30,
LB from 2025-06-30), 3,952 trades, all kept in every tilt row:

| variant | pre net $ | pre MAR | LB net $ | LB MAR | LB DD | LB trades |
|---|---|---|---|---|---|---|
| flat 1-lot baseline | $416,570 | 27.6 | $67,493 | 7.6 | −$8.9k | 243 |
| rf cut@50 (today's gate) | $860,921 | 70.3 | **$140,630** | 14.4 | −$9.8k | 130 |
| **rf linear tilt** | $668,453 | 57.8 | $107,348 | **15.5** | **−$6.9k** | 243 |
| **tree linear tilt** | $669,078 | 51.1 | $97,517 | **15.1** | **−$6.5k** | 243 |
| xgb cut@50 | $806,887 | 52.7 | $89,419 | **4.6** | **−$19.3k** | 115 |
| xgb tier tilt (same model) | $665,857 | 46.8 | $85,228 | 11.3 | −$7.5k | 243 |
| avg5 (5-model consensus) linear | $625,787 | 51.6 | $97,267 | 14.0 | −$6.9k | 243 |

**Capital-matched, the cut makes MORE MONEY and the tilt makes SMOOTHER money.** rf cut@50 books
$140,630 held-out vs the best tilt's $107,348 — so the tilt's apparent dollar win in the run
report is bought with ~1.9× the exposure, not with better trade selection. Do not report the tilt
as "+$29k over the cut" without that qualifier.

**The durable finding is ROBUSTNESS, not more money.** Where the cut works (rf) the tilt trades
~$33k of held-out profit for a 29% smaller drawdown and a better MAR. But where the cut FAILS
out-of-sample — xgb: LB MAR **4.6**, DD **−$19,251**, i.e. more than twice the no-gate drawdown —
the tilt on the *same model's scores* rescues it (11.3, −$7,530). A wrong model can only MIS-SIZE
a trade, never delete it. That asymmetry is the point: the tilt puts a floor under model risk. It
also never orphans the book (243/243 lockbox trades taken vs the cut's 90–130) and posts the
smallest drawdowns of any variant family in both windows.

Caveats: reuses the over-used lockbox (§8); the capital-match constant is the only fitted
quantity and is fit on pre-lockbox only (no leak).

**SHIPPED + reproduced in the engine — run #195 (ORB-23), 2026-08-05.** The tilt is now a
first-class gate output (`gate_validate` emits a `tilts` block; web v67.1 renders it under the 2C
matrix, v67.2 draws each tilt on the 2A equity chart). It costs nothing — the tilt reuses the model
scores the cut-off sweep already walked. Every tilt row is `crownable:false` and lives OUTSIDE
`candidates`, so the pre-registered selection rule and the cut-off sweep chart are untouched.

Run #195 numbers, on the **pinned** run window (2010-06-07 → 2026-06-30, LB from 2025-06-30 —
therefore NOT directly comparable to the unpinned table above, which floated to 2026-07-16):

| row | IS $ | WF $ | LB $ | LB MAR | LB DD | LB trades |
|---|---|---|---|---|---|---|
| no filter | $52,053 | $365,871 | $67,493 | 7.6 | −$8,868 | 243 |
| 👑 cut rf@50 (crowned) | $59,188 | $439,523 | $81,464 | 14.4 | **−$5,653** | 130 |
| **tilt rf linear** | $75,591 | $614,237 | **$110,781** | **15.5** | −$7,151 | 243 |
| tilt tree linear | $83,971 | $600,576 | $99,771 | 15.1 | −$6,627 | 243 |
| tilt et linear | $64,119 | $516,251 | $98,285 | 13.0 | −$7,557 | 243 |

**All 10 tilts beat no-filter on the lockbox; 9 of 10 beat the crowned cut on lockbox dollars.**
⚠️ But this table is PER-TRADE-MATCHED (see the warning above): the tilt's dollar lead is bought
with ~1.9× the exposure. Capital-matched, the cut wins on dollars — see the table above. Quote the
capital-matched numbers when comparing "which is better", and these when asking "what would the
book have made at one lot per signal".

What survives both conventions: the tilt's **drawdowns are smaller in every window**, and the
effect is **not lockbox-only** — the walk-forward years go $365,871 → $614,237 on the same trades,
so it shows in all three stretches, the opposite signature to a lucky held-out year.

**NOT adopted, and cannot be.** Ten tilt numbers have now been read off the over-used lockbox
(§8), so the tilt SHAPES are themselves "seen". Crowning one needs its own pre-registered rule and
a strategy whose lockbox is still sealed — the same discipline the MAR floor rule went through.

### 4.27 The ML tilt STACKS with the deploy size levers (2026-08-05) — item 186 ✅ PASS

`tools/orb_tilt_stack.py`. Question: is the gate tilt (§4.25) a FOURTH independent size lever, or
does it just re-discover "mornings and shorts are better" — which the §5.6 stack already prices?
Pre-registered bar: the combined row must beat **both** parents on lockbox MAR (beating one only
would be substitution, not stacking). Levers and weights unchanged from §5.6; tilt shape unchanged
from §4.25; capital-matched on pre-lockbox; 3× cap. NQ 5m RTH, pinned 2010-06-07 → 2026-06-30.

| row | IS $ | WF $ | LB $ | LB MAR | LB DD | LB PF |
|---|---|---|---|---|---|---|
| flat 1 lot | $52,053 | $365,871 | $67,493 | 7.6 | −$8,868 | 1.59 |
| deploy stack (rp × time × side) | $132,461 | $451,812 | $57,694 | 13.4 | −$4,293 | 2.84 |
| gate tilt only (rf) | $73,248 | $595,204 | $107,348 | 15.5 | −$6,930 | 2.03 |
| **stack × tilt (rf)** | $149,775 | $571,669 | $70,370 | **16.6** | −$4,237 | 3.22 |
| gate tilt only (tree) | $82,073 | $587,005 | $97,517 | 15.1 | −$6,477 | 1.98 |
| **stack × tilt (tree)** | $155,531 | $569,517 | $65,932 | **21.8** | **−$3,019** | **3.30** |

**BOTH STACK.** rf 16.6 vs 13.4 / 15.5; tree **21.8** vs 13.4 / 15.1 — the model's win-probability
is genuinely independent information from the structural levers, not a proxy for them. Lockbox
profit factor **3.30** and a **−$3,019** drawdown are the best risk numbers in the whole ORB program.

**The dollar columns understate this and must not be read alone.** Every row is capital-matched, so
a smoother row books fewer dollars *because it is spending less risk*. Scaling a row's size by a
constant scales its PnL, drawdown and per-contract fees identically, so sizing each row up to the
flat book's −$8,868 drawdown is an exact rescale, and that is how §4.7 always said to bank a MAR
gain:

| row | size × | LB $ at equal drawdown | max lots |
|---|---|---|---|
| flat 1 lot | ×1.00 | $67,493 | 1.0 |
| deploy stack | ×2.07 | $119,178 | 4.4 |
| gate tilt only (rf) | ×1.28 | $137,368 | 2.5 |
| stack × tilt (rf) | ×2.09 | $147,284 | 6.2 |
| **stack × tilt (tree)** | ×2.94 | **$193,668** | 8.8 |

**~2.9× the held-out profit of the flat book for the same pain.** Max 8.8 lots is liquid on NQ.

Caveats: same over-used lockbox (§8); the 3× cap binds on the combined rows (max size 2.94–3.00
before rescaling), so the combined result is partly a *capped* stack — an uncapped version would
concentrate harder still and is untested. NOT adopted: same reason as §4.25 — the tilt shapes have
now been read off this lockbox, so adoption needs a pre-registered rule on a sealed one.

### 4.28 ES transfer of the tilt — holds, and exposes WHY it is worth having (2026-08-05) ✅

`python tools/orb_gate_tilt.py ES` — the NQ champion config on ES with **no re-fit**, same pinned
window, same a-priori shapes, capital-matched. The standard ORB transfer test.

**11 of 12 tilts beat the flat book on lockbox MAR (3.9); every one of them beats it pre-lockbox.**
Only 6 of 12 clear the *full* bar, because on ES the bar's third clause (beat the cut) is much
harder — see below. Tilt lockbox drawdowns again come in smallest (−$3,941 to −$7,574).

**The real result is what happened to the CUT.** Which model's cut works is unstable across
instruments, and unpredictable in advance:

| | best cut | worst cut | spread | sd |
|---|---|---|---|---|
| NQ | **rf 14.4** | **xgb 4.6** | 9.8 | 3.32 |
| ES | **xgb 19.4** | logistic 4.3 | 15.1 | 5.53 |
| NQ tilts | 15.5 | 10.1 | 5.4 | **1.87** |
| ES tilts | 12.5 | 5.1 | 7.4 | **2.39** |

**xgb is the WORST cut on NQ (4.6) and the BEST cut on ES (19.4).** Picking a model's cut is a bet
you cannot handicap ex ante. The tilts have roughly **half the dispersion** of the cuts on both
instruments — they never win biggest and they never blow up. On ES the cost of that insurance is
visible: xgb's cut posts 19.4 and no tilt gets near it. That is the honest trade — the tilt gives
up the right tail to remove the left one.

Verdict: the tilt is **structural, not an NQ artifact** — it transfers with no re-fit. But it is an
insurance policy, not a profit maximiser, and §4.27's stacking result is the case for using it.

### 4.29 HYBRID — filter first, then tilt the survivors (2026-08-06) — item 201 ◐ MIXED

`tools/orb_tilt_floor.py` (owner idea): instead of choosing between the filter (delete under the
cut-off) and the tilt (re-size everything), do both — skip below a FLOOR, tilt whatever survives.
Floor chosen on PRE-LOCKBOX MAR only (rule fixed before running, ties → lowest floor); the lockbox
is reported afterwards as a check, never as the chooser. Every floor's lockbox is printed and
labelled hindsight so the honest pick can be scored against the lucky one.

**The clean version needs NO new knob.** Pin the floor to the filter's already-crowned cut-off
(0.50) and the hybrid is just "the crowned filter, with its survivors sized by confidence" — no
extra parameter, no new surface to overfit. On rf that is the best single reading in the study:

| variant (capital-matched, held-out year) | LB $ | LB MAR | LB DD |
|---|---|---|---|
| no filter | $67,493 | 7.6 | −$8,868 |
| filter rf@50 alone | $140,630 | 14.4 | −$9,759 |
| tilt rf alone | $107,348 | 15.5 | −$6,930 |
| **filter@50 + tilt the survivors** | **$155,583** | **17.9** | −$8,686 |

+$15k and +3.5 MAR over the plain filter on the *identical* trade set — the only difference is
that survivors are sized by confidence instead of flat.

**Letting the floor float is where it falls apart.** Swept 0 → 0.65 on three models:

| floor | rf pre-MAR | rf LB MAR | tree pre-MAR | tree LB MAR | et pre-MAR | et LB MAR |
|---|---|---|---|---|---|---|
| 0.00 | 57.8 | 15.5 | 51.1 | **15.1** | 41.0 | 13.0 |
| 0.50 | 73.4 | 17.9 | 57.7 | 12.5 | 46.2 | 14.8 |
| 0.55 | **79.1** | 15.8 | 55.8 | 12.3 | 56.5 | 12.3 |
| 0.60 | 60.9 | **22.0** | **60.4** | 11.4 | **71.3** | **31.6** |
| 0.65 | 52.3 | 15.1 | 59.9 | 13.9 | 47.7 | 13.7 |

Three things kill it as an adoptable rule:
1. **The lockbox column is SPIKY, not a plateau.** et posts 12.3 → **31.6** → 13.7 across adjacent
   floors; rf posts 15.8 → **22.0** → 15.1. An isolated peak flanked by much worse neighbours is
   the exact signature ORB.md has rejected as noise everywhere else (§4.5 chandelier, §4.13 the
   2.6R BE trap). et@0.60's $192,642 / MAR 31.6 is a spike, not an edge.
2. **Pre-lockbox MAR does not rank the lockbox.** et's pre-MAR rises monotonically 46 → 56 → 71
   while its LB MAR goes 14.8 → 12.3 → 31.6. The selector is reading a signal that does not carry.
3. **The honest pick loses to hindsight 2 times in 3, and on tree it loses to doing nothing** —
   floor 0.60 gives LB MAR 11.4 where the pure tilt (floor 0) gives 15.1.

**Verdict: adopt nothing with a floating floor.** The floor is a genuine new free parameter and the
surface it lives on is not smooth enough to pick from. The pinned version (floor = the crowned
cut-off) is the only shape worth carrying forward, because it adds no parameter at all — and even
that is one reading off a lockbox that §8 already calls over-used. This whole section spent ~21
more lockbox reads; treat every number in it as exploration.

### 4.26 Fixed-% compounding — why published ORBs "look better" (2026-08-04) — diagnostic ◐

`tools/orb_fixed_pct.py`: the SAME champion trades sized three ways from $100k (micros allowed,
$5k margin cap, fees scale with size, DD measured in % of equity — the number that matters once
you compound). 16.1 years:

| sizing | end equity | CAGR | maxDD % | CAGR÷DD |
|---|---|---|---|---|
| flat 1 contract (docs headline) | $596k | 11.7% | 4.4% | 2.64 |
| fixed 0.5% of equity | $1.28M | 17.1% | 7.0% | 2.46 |
| fixed 1% of equity | $16.4M | 37.2% | 13.8% | 2.69 |
| fixed 2% of equity | $2.05B (fantasy) | 85.1% | 26.8% | 3.18 |

Same trades in every row — **the entire gap between our "$596k" and a published ORB's headline is
the sizing arithmetic, not the edge.** Risk-per-trade % compounding turns 11.7% CAGR into 37%+ at
1%. The ≥1% rows are NOT executable as printed: avg size 23 contracts (max 145) at 1% and
thousands at 2% would move the market — flat 0.25pt slippage is fiction at that size. Realistic
read: **fixed 0.5% ≈ $1.3M / 17% CAGR / 7% DD** is what this edge supports on a $100k account.
Diagnostic only — sizing policy is the owner's risk decision, not a strategy parameter.

---

## 5. What a pro would actually do here (principles)

1. **Size on drawdown, not PnL.** Fixed max-DD risk budget → at −$9k DD you carry ~2.8× the
   contracts you could at −$26k. 2.8 × $307k ≈ **$860k** vs the single-lot's $407k. The
   "lower-PnL" trailed config is really the ~2× *higher*-earning one at equal risk.
   **Headline PnL is a trap; MAR/Calmar is the currency.**
2. **Decompose levers; keep only what pays.** We split trail vs partial; trail carries the water.
   Drop the partial from deploy (no MAR gain, more complexity). Occam.
3. **Demand a plateau, not a spike.** t3/t5/t8 all score MAR 27-33 → robust, not curve-fit.
4. **Trust the lockbox over the in-sample number.** The chandelier's prettier in-sample MAR was
   a mirage; the reserved slice is the only honest judge.
5. **Rank deploy decisions by MAR in the app.** The runs table already stores `best_dd_usd`; a
   MAR column / `rank_by="mar"` is a trivial, high-value add (would've surfaced this on sweep #1).
6. **Size each signal by its stop, its entry hour, AND its side (§4.7 + §4.10 + §4.11 deploy rule).**
   `contracts = round( T · S · RISK_$ / (0.75 × OR_width_pts × $per_pt) )`, clamped to `[1, 3× baseline]`,
   where **RISK_$** = fixed per-trade dollar risk (~0.5-1% equity), **T** = time-of-day tilt (≈2× first-hour,
   1× midday, 0.5× afternoon), **S** = side tilt (≈1.5× short, 0.5× long — shorts carry the edge). Tight-stop
   / morning / short signals get more contracts. Three **independent** edges that stack → **lockbox MAR 6.9 → 15.0**.
   Execution-layer only; entries/exits unchanged. Implemented in `augur_engine/sizing.py`; reproduce with
   `python tools/orb_edge_report.py`. **The 3× cap isn't just realism — it *improves* MAR:** uncapped, the
   rule occasionally sizes ~22× base (bloating drawdown); capping at 3× lifts full-history MAR **71.5 → 96.1**
   ($921k → $590k net, biggest position 3× base). The web report card's overlay uses the 3× cap.

---

## 6. Backlog — investigation TODO

**Letters are a stable index, not a running order.** Each idea got the next free letter when it
was first raised (A–H early; J/K/L later; "I" skipped to avoid 1/I confusion). They do NOT imply
sequence, and nothing "starts at E": **A B C D F G H L are all DONE** — only **E, J, K** remain open.

**Open priority (owner 2026-07-12; K closed 2026-07-12):**
1. ~~**K — verify the breakeven trigger.**~~ ✅ **DONE (§4.15)** — swept time / ATR / OR-width / structure vs
   the R control; **nothing beats static `be_after_R=1.0`** on lockbox MAR+DD. 1.0R stands.
2. ~~**E — the 1-lot-ride + 1-lot-trail ensemble.**~~ ✅ **DONE (§4.16)** — **WIN**: ensemble beats both legs
   on lockbox MAR (9.2 vs 7.1 / 5.3) with the lowest DD ($7.3k). Diversification, not just smoothing.
3. ~~**J — close-confirm / candle-confirm reconciliation.**~~ ✅ **DONE (§4.18)** — close-confirm rejected in
   EVERY fill flavor (at-close / next-open / limit-at-level all lose 72–99% of net in both windows); the
   damage is the confirmation *delay*, not the fill; TV's +$30k = fill-model artifact. **Touch entry stays.**
4. ~~**Deploy — the live-web sizing toggle**~~ ✅ **DONE (2026-07-14, web v55.6 + v55.7)** — the run-report
   SIZING OVERLAY card now has live lever toggles (risk-parity / morning time-tilt / short side-tilt + a
   contract-cap input) feeding the existing job→runner→`sizing.py` path; defaults reproduce the validated
   rp+time+short+cap3 config (lockbox MAR 6.9→15.0). Post-deploy verification also caught and fixed a
   PRE-EXISTING bug: the card gate `/\bORB\b/` never matched filename-style strategies (`ORB_3_0_*.py` —
   underscore is a word char), so the card had been invisible on every modern ORB run; now
   `/\bORB[\s_.\-]/i` (v55.7). Verified live: run 157 renders the card with correct defaults and
   toggle-state persistence across re-renders.
5. ~~**M — black-swan / regime filters (daily lower-lows, VIX).**~~ ✅ **DONE (§4.17)** — premise inverted
   (COVID nets +$4.1k; worst DD = 2025 post-spike chop) and **no filter improves MAR in either window**
   (they amputate the short edge). Keep the base unfiltered; DD is handled by BE + ensemble + rp-sizing.

**Proposed (owner brainstorm 2026-07-12) — lesson from B/M applied: levers that KEEP trading but change
size or ADD trades, not filters that delete sessions:**
- ☑ **N — DD-throttle sizing** — ✗ NO (§4.19): full MAR +22% but lockbox MAR falls in every variant.
- ☑ **O — equity-curve gate** — ✗ NO (§4.19): same shape as N; throttles re-risk late in V-recoveries.
- ☑ **P — chop detector on the OR** — ◐ inverted (§4.20): wide-OR days are the BEST bucket; delay ≈ item G.
- ☑ **Q — re-entry / stop-and-reverse** — ✗ NO (§4.19): all modes lose MAR both windows; flip = +18% LB net but +DD.
- ☑ **R — failed-break fade** — ✗ NO EDGE (§4.20): every config net-negative both windows; failed breaks → chop, not reversal.
- ☑ **S — overnight-range confluence** — ◐ diagnostic (§4.19): no toxic bucket; responsive shorts = cream.
- ☑ **T — gap conditioning** — ◐ diagnostic (§4.19): shorts on gap-up days PF 2.47; longs-with-gap marginal.
- ☑ **U — pyramid at +1R** — ✗ NO (§4.20): buying the extension; ensemble beats it by 2× MAR in both windows.
- ☐ **V — order-flow delta confirmation:** NT 10s delta on the breakout bar (months of data → forward-test).
- ☑ **W — portfolio blend ORB × ENGU-Q** — ◐ (§4.19): correlation −0.03 (gold) but ENGU-Q defaults fail 16y (PF 1.08); revisit with a full-window ENGU-Q config.
- ☑ **X — 1m slippage stress-test** — ✗ **CLOSED (§4.21):** or=1 family best MAR 24.3 at 0.75-pt slip
  (< the pre-registered 25 bar) vs the 5m champion's 28.3 under identical stress — the 1m opening range
  is slippage-fragile, not a deploy candidate. No open new-params leads remain for ORB.

**Round-3 candidates (web-scoured 2026-07-16; all NEW — nothing here duplicates the 16 tested).
Test as SIZE TILTS / target variants first, never delete-filters (the B/M/N/O lesson):**

*Tier 1 — strongest literature support, testable on our data now:*
- ☑ **X1 — NR7 compression** — ✅ **GRADUATES ×1.25 (§4.21)** — first add-on to pass since BE.
- ☑ **X2 — inside-day** — ✅ **GRADUATES ×1.1–1.5 (§4.21)**; ID+NR4 combo INVERTED — don't use it.
- ☑ **X3 — relative volume (RVOL)** — ✗ NO (§4.22): first-cut pass was entry-bar look-ahead; strictly-causal fails the lockbox. Monotone diagnostic banked (PF 1.40→2.43).
- ☑ **X4 — measured-move targets** — ✗ NO (§4.22): WR climbs to 66% as promised but every shorter target loses the lockbox; 4.5R stands.
- ☑ **X5 — prior-day VALUE AREA** — ✗ NO (§4.23): out-of-value = weakest bucket (inverted); 80%-rule adds nothing; counter-side traverse (PF 2.54) noted post-hoc.
- ☑ **X6 — VWAP-side tilt** — ✗ NO (§4.22): 90% of entries are VWAP-aligned by construction; opposed 10% = dead-weight map.
- ☑ **X7 — cross-market breadth** — ✗ NO (§4.22): degenerate with a 1-bar OR (ES breaks in minutes); CONFIRMED ≈ OPPOSED.
- ☑ **X8 — first-bar character** — ✗ NO-ADOPT (§4.23): mechanical plateau pass but WITH/AGAINST populations are twins ($150/1.56 vs $145/1.55) → DD-path luck, not a signal.

*Tier 2 — calendar / session clock:*
- ☑ **X9/X10/X12** — ➖ flat (§4.21; roll-week PF 1.84 noted) · ☑ **X11 FOMC** — ✗ tilt fails LB but FOMC-day trades ≈ coin-flip over 16y (avg $19, PF 1.05) → live-execution note, verified dates in `tools/data/fomc_dates.txt` · ☑ **X13 lunch-trail** — ✗ NO-ADOPT (nil effect) · ☑ **X14 late-stop** — ✗ uniform kill (§4.23).

*Tier 3 — prior-day structure (diagnostics first):*
- ☑ **X15–X19** — ◐ maps (§4.23): five lenses, one factor — responsive shorts against strength are the cream; fresh-air longs are the book's worst pocket (−$10.3k). Follow-up context-tilt v2 was run pre-registered and **failed its bar** (§4.24) — factor is a map, not a rule.

*Tier 4 — needs data we don't have yet:* order-flow delta (=V, accruing) · TICK/ADD internals · VIX term structure · 0DTE gamma levels.

| # | idea | expected payoff | status | result |
|---|---|---|---|---|
| **M** | **Black-swan / regime filters** — skip sessions after daily lower-lows / below SMA, or when VIX is elevated (owner idea 2026-07-12: "don't trade black swans") | MED (DD reduction hope) | ☑ DONE (§4.17) | **NO — every variant lowers MAR in BOTH windows.** Premise inverted: COVID Feb–Apr 2020 *nets +$4.1k* (only the #4 DD episode); the worst DDs are post-spike **chop** (2025 tariff-chop −$27.4k, 2021 top −$18k, 2023 grind −$18k). Down-regime skips cut the SHORT side that carries the edge (lower-low skip: DD $26.8k→$15.7k but −$253k net → MAR falls). VIX>30 = least bad (removes net-losing shorts), still no gain. Tool: `tools/orb_regime_filters.py`. Crisis de-risking comes free from §5.6 risk-parity sizing (wide range → small size). |
| **J** | **Candle-confirmation / close-confirm reconciliation** — `close_confirm` (enter on bar CLOSE beyond the range, skipping false-wick breaks) is ALREADY coded in `ORB_3_0.py`. `tools/reconcile.py` says TV's close-based model skipped 306 false wicks (−$149,562) and netted **+$30k** more than the engine over 15y. BUT tested on **137's config** `close_confirm=True` is **−$392k** ($567k→$175k, PF 1.47→1.14) because entering at the close worsens the fill on every real break. | **HIGH** (reconciles engine↔TV; possible new version) | ☑ DONE (§4.18) | **RESOLVED — close-confirm rejected in every flavor.** `ORB_3_0_CC.py` (entry_mode: touch / close / close-next-open / close-limit-at-level) + `tools/orb_close_confirm.py`; anchors reproduce #137/#154/the −$392k trap to the dollar. Fill-at-close ≈ fill-at-next-open (~$131–138k IS vs touch $493k) → the damage is the confirmation DELAY (chasing a momentum bar wrecks R-geometry), not the fill price. The TV-style limit-back-at-the-level is worst (only 46% of sessions retrace → misses the runaways = the edge; IS net ≈ $6k). TV's +$30k = fill-model artifact. **Touch entry stays deploy.** |
| **H** | **Breakeven-after-R** (`be_after_R` param) — move stop→entry once unrealized ≥ X·risk | **HIGH** | ☑ DONE → **run #154 PASS** | **Fine sweep (0.1 steps, 0–4R; §4.13):** NOT monotonic — **0.1–0.5R is a trap** (lockbox PF collapses to 1.27–1.34); **0.9–1.3R = robust plateau** (full DD ~−30%, LB PF 1.55–1.59, MAR 20–21.5 vs 14.1); ≥1.6R fades to baseline. **Run #153** (free search): picked noise 2.6R → **WEAK/PBO-fail** — the IS PnL objective can't see a DD lever; gates caught it. **Run #154** (pinned **1.0R**, 137-lock): **PASS 5/5 applicable gates**, whole-run **DD −$40,233→−$26,763 (−33%)**, net $574k, PF 1.55, MAR 14.1→21.5, MC-P95 DD improved −$39.7k→−$36.9k; same 3,951 trades. File: `ORB_3_0_BE.py`. Caveat: the 1.0R level was picked on a sweep that saw the lockbox (defense: wide flat plateau). **BE-1.0R is the new best single-lot ORB 3.0 deploy candidate.** Gap-free 0.9→2.5 sweep with an independent lockbox split (**run #156**, §4.14) re-confirms 1.0R as the MAR champion in BOTH windows (IS 20.7, LB 7.1). |
| **K** | **Dynamic / alternative breakeven triggers** — the R-multiple trigger (item H) is one of many possible "arm BE now" signals. Candidates: **time-based** (BE after N bars in trade), **ATR-based** (unrealized ≥ X × session ATR), **OR-width multiple** (price has traveled ≥ X × range width — decouples from stop_frac), **structure** (first higher-low / lower-high after entry), **vol-scaled R** (tighter arm on high-vol days). Owner idea 2026-07-10. | MED-HIGH (item H already banked −33% DD; this asks if a smarter trigger beats static 1.0R) | ☑ DONE (§4.15) | **VERIFIED — no trigger beats static 1.0R.** Built `ORB_3_0_BET.py` (`be_mode` selector) + `tools/orb_be_triggers.py`; swept time / ATR / OR-width / structure in isolation, in-sample + lockbox, ranked by MAR/DD. Best-in-lockbox vs the R=1.0 control: **R 7.1 MAR / $11.5k DD** (champ); time 4.0 / $14.6k; ATR-0.4 6.5 / $13.9k (richer PnL+PF, worse DD); OR-width **≡ R** (1.75×OR = 1.0×risk with stop 1.75); structure 3.2 / $18.2k. Anchors reproduce #137 + BE-R=1.0 to the dollar. **Keep `be_after_R=1.0`.** |
| **L** | **Param-vs-RISK charts in the run report** — the 2C/2E/2J/2K charts plot each config's **PnL** only, so a drawdown lever like `be_after_R` looks FLAT and its real effect (DD −33%) is invisible; #153's PDP "peak" at 2.6R was a ±2% PnL ripple. Fix: carry `dd`/`mar` per config in the saved `points` rows (engine `history.py`/`optimize.py`) + a metric toggle (PnL / MAX DD / MAR) on the 2C·2E·2J·2K charts. | **HIGH** (web+engine feature — makes risk levers visible & rankable in the report) | ☑ DONE (v50.8 web + engine; demo run #155) | **SHIPPED 2026-07-10.** Engine: every grid/auto/validate run stores per-config `dd` (drawdown magnitude) in the saved points. Web: CHART METRIC toggle (NET $ / MAX DD / MAR ×100) above 2B re-plots 2B·2C·2H·2I·2J. Proof = run **#155** (BE sweep, 137-locked): PnL view is flat (±2%) but MAX DD view shows the 0.9–1.3R valley ($26.8k vs $40.2k at be=0). Older runs show a "re-run to record it" note. NB: the v49.5 per-column VALUE-filter menus were a separate feature and were REVERTED (v50.9) after they could hide the whole runs list — do not confuse the two. |
| **E** | **Ensemble** — 1 lot full-ride + 1 lot trailed → blended 2-contract book (your original idea, done right) | MED (expected: smoothing) | ☑ DONE (§4.16) | **WIN — better than expected.** Blend of the ride+BE deploy and a trail-5 runner (same entries) **beats BOTH legs on lockbox MAR** (9.2 vs ride 7.1 / trail 5.3) with the **lowest lockbox DD** ($7,321 vs $11.5k / $10.1k) — genuine diversification (drawdowns don't coincide), not just smoothing. LB MAR +30% / DD −36% vs ride-only; best PF (1.61) + WR (48%) in every window. Caveat: 2 lots = 2× fees/margin; WF + ES transfer still TODO. `tools/orb_ensemble.py`. |
| — | Smarter trailing (chandelier / activate / breakeven) | — | ☑ DONE | chandelier overfits; activate hurts; breakeven wash. **Simple bar-trail wins.** |
| A | **Vol-target (risk-parity) sizing** | HIGH | ☑ DONE | **WIN (modest, generalizes)** — lockbox MAR +29% (6.9→8.9), DD ~halved, PF→1.73, survives lockbox + 4/6 WF folds. Best = `rp-cap3` overlay (§4.7, deploy rule §5.6). |
| B | **Regime skip** (`atr_filter`) | MED-HIGH | ☑ DONE | **NO help** (§4.8) — every filter>0 lowers MAR/PF/PnL, DD doesn't improve. The trail already neutralizes low-vol days (substitutes, not complements). Leave off. |
| C | **Time structure** (`ORB_3_3.py`) | MED | ☑ DONE | time-stop ✗ (cuts winners); **entry-time cutoff = real quality signal** (first-hour PF 2.2, lockbox 3.5, 6/6 WF folds) but quality-vs-quantity on raw MAR → spawned item **G** (§4.9). |
| **G** | **Entry-time × sizing combo** | HIGH | ☑ DONE | **WIN** (§4.10). Time-tilt × risk-parity *stack*: lockbox MAR +85% (6.9→12.7), 5/6 WF folds. Truncation ✗ — tilt, don't cut. |
| **D** | **Long/short asymmetry** | MED | ☑ DONE | **WIN — shorts carry the edge** (§4.11). LONG PF 1.03 (deadweight) vs SHORT PF 2.74; holds on lockbox + ES. Short-tilt stacks → full stack lockbox MAR **15.0 (+118%)**, PF 2.85. Deploy short-tilt not short-only. |
| **F** | **Consolidate — durable code + sizing/MAR in the app** | HIGH leverage | ☑ DONE | `augur_engine/sizing.py` (rp × time × side overlay); `tools/orb_edge_report.py` + `tools/orb_sized_backtest.py`; `run_grid(rank_by="mar")`; `history.py` `mar` field. **Live in the web app:** MAR column (v44.5) + the **SIZING OVERLAY card on ORB run reports** with an **interactive "▶ Compute exact overlay for this run" button (v44.8)** — queues a sized backtest, renders baseline-vs-sized MAR/PF on the report card. `engine.run_backtest(sizing=…)` + runner `sizing` passthrough are the plumbing. **ORB sizing feature fully on the site.** |
| — | ES transfer (base config + long/short + full sizing stack) | — | ☑ DONE | **PASS all three** — base ES lockbox PF 1.57; long/short asymmetry transfers; **full sizing stack transfers** (ES lockbox MAR 5.0→13.5 = +170%, PF→3.10). |
| — | Walk-forward + lockbox of the scale-out | — | ☑ DONE | **PASS** (6/6 folds, lockbox PF 1.63) |

**Recommended next (revised 2026-07-12):** edge-hunting is done. The remaining research is a
_verification_ question, not a hunt — item **K** asks whether the static 1.0R breakeven (item H)
is actually the best arm-trigger, or whether a time / ATR / OR-width / structure / vol-scaled trigger
beats it. Do K first (fast, in the `ORB_3_0_BE` re-simulator), then **E** (the ride+trailed ensemble),
then **J** (close-confirm reconciliation). Everything else is shipped or built.

**Deploy — the live-web sizing toggle (do last):** the 3-lever sizing overlay (risk-parity × time-tilt
× short-tilt — items A/G/D stacked) is already a **first-class engine call** (`run_backtest(sizing=…)`,
runnable via `tools/orb_sized_backtest.py`), the **MAR column is live (v44.5)**, and ORB run reports carry
an on-demand **"▶ Compute exact overlay for this run" button (v44.8)**. What's NOT done is making the sized
version a _standing_ mode: add a runner `sized_backtest` job type + a UI toggle so the site runs the sized
stack as a first-class strategy instead of an after-the-fact overlay. It edits `index.html` + the runner,
so it's the deliberate "take it live" action — owner does it when ready. Or just **deploy the §5.6 rule**
at the execution layer without any web change.

---

## 7. Methodology & reproduction notes

- **Engine, headless (no Streamlit):** `augur_engine.optimize.run_grid` (constrained grid sweep,
  `grid={param:[...]}`, `date_from/date_to` windowing, `cost_pts`, `rank_by`), and
  `augur_engine.engine.run_backtest` (single config). Both match the app's math (`_apply_costs`).
- **Data:** `find_master("NQ","5m","rth")` → `NOADJ_NQ_5m_RTH.csv`. ES via `"ES"`.
- **Scale-out accounting (3.1/3.2):** a scaled-out session books **one blended trade** = `partial*0.5
  + runner*0.5`, so `num_trades`/`win_rate` stay comparable to single-lot runs and v2 history.
- **Invariant guarantee (3.2):** with `trail_atr=0, trail_activate_R=0, breakeven_R=0` the file is
  byte-equivalent to 3.1 — asserted in the `__main__` smoke test (`python augur_strategies/ORB_3_2.py`).
- **Walk-forward:** expanding window, 6 folds over the pre-lockbox span; per fold optimize the grid on
  all prior data, test the champion OOS; then one lockbox look for the full-span champion.
- **Durable artifacts (item F):** `augur_engine/sizing.py` = the sizing overlays (risk-parity × time-tilt ×
  side-tilt, capital-matched) + `trade_features()` (recompute per-trade risk/entry-bar/side from engine
  trades) + `mar()`. `tools/orb_edge_report.py [NQ|ES]` reproduces the §4 edge-stack tables exactly.
  `run_grid(rank_by="mar")` ranks by drawdown-adjusted return (verified; commit pending shared-file coord).
- *(The exploratory WF/rerank scripts ran from the session scratchpad and are ephemeral — this doc, the
  engine calls above, and the `tools/` report are the durable record.)*

---

## 8. Lessons / caveats (rap sheet)

- **0.5 stop floor is real** — sub-0.5 stops inflate PF via the exact-stop-fill assumption
  (stop 0.1 → fake PF 4.5). Run 121's 0.25 stop is why its numbers looked too good.
- **Gap-through realism is on** — stop fills at the bar open when it gaps through, not at the stop price.
- **ETH is not tradeable for ORB** — WR 9-11%, DD −$35k to −$155k (runs 105-110). RTH only.
- **Half-day / holiday sessions are low quality** — `skip_holidays` detects them by bar count.
- **Low-vol days are ORB's bleeding bucket** — motivates backlog item B (`atr_filter`).
- **Rank by MAR, not PnL** — PnL ranking wrongly crowned the single-lot no-trail config; every
  risk-adjusted lens (PF, MAR, lockbox) prefers the trailed one.
- **In-sample ≠ deployable** — the chandelier proved it. Always let the lockbox decide.
- **⚠️ The lockbox is now OVER-USED** — the reserved last-12-months has been peeked at many times
  (trail, scale-out, sizing, time, side, ES, cap). Each look erodes its held-out value; after this many
  it's effectively an extension of the in-sample set. **The only clean forward test left is LIVE
  performance.** Treat the lockbox MARs as encouraging, not confirmatory. A future clean read needs a
  fresh, never-touched reserved slice.
- **Overlay weights were chosen post-hoc** — morning ×2 / short ×1.5 / 3× cap are a-priori (un-tuned,
  which limits overfit) but the *directions* were picked after seeing the splits. Some selection bias baked in.
- **Slippage may bite the overlay hardest** — the sizing rule concentrates size onto tight-stop (tiny-OR)
  morning trades, which are the *most* fill-sensitive (small range, stop/market entries). Flat 0.25pt
  slippage likely understates cost exactly where the overlay bets biggest — haircut the sized numbers in your head.
- **Short-tilt is regime-untested** — the short edge is measured over a 2010-2026 secular bull, never broken
  down by year/regime. It could concentrate in a few risk-off years. Deploy the *tilt* (not hard short-only),
  and see the open dive below before sizing it up.
- **§4 tables are UNCAPPED; the deployable is CAPPED** — the §4.10/4.11 deploy-stack numbers (full MAR 71.5,
  lockbox 15.0) are the uncapped research frontier. The tradeable rule (§5.6 + the app card) caps at 3× →
  full MAR 96.1 / $590k net. Read §4 as "how big is the edge," §5.6 as "what you'd actually trade."

---

## 9. Open dive (the one worth doing)

**Sub-period / regime stability of the short-side edge.** Everything hinges on shorts carrying the edge
(PF 2.74 vs longs 1.03) — but that's an aggregate over 16 years. Before trusting a short-tilted book, break
the short edge down **by calendar year and by vol regime**: is it steady, or does it live in 2018/2020/2022
risk-off spikes? If the short PF is positive in most years it's structural and safe to tilt; if it's a few
crash years carrying the rest, the tilt is a bet on volatility returning. This is cheap (reuse the deployable
trade log, group by year/VIX-regime) and it's the last thing standing between "measured edge" and "deployable
with confidence." *(Not yet run.)*

---

## 10. TODO (OPEN): steered Auto-Validate rerun — brief for the next ORB session

**⬜ TODO:** run a fresh 🧭 Auto-Validate on `ORB_3_1.py` (model-steered search is ON by default
since 2026-07-19) and judge the steered find — especially the aggressive 6R corner below —
through the full WF + lockbox gauntlet. Details follow.

**What changed in the engine (nothing in the strategy files):** every 🧭 Auto-Validate run now
searches the param space with **P2 steering** (#36): the first ~40% of the trial budget is sampled
at random exactly as before, then a Gaussian-Process model is re-fit on every real result so far
and CHOOSES each next batch of configs — regions it predicts pay well plus regions it is still
unsure about (Upper-Confidence-Bound acquisition). Every proposed config is still evaluated by the
same real backtester, the same realism gates, the same plateau pick — and walk-forward + the
lockbox are completely untouched. If the GP cannot fit, the batch silently falls back to random.
Full design + evidence: `docs/SURROGATE_DISCOVERY_DESIGN.md`.

**Why this matters for ORB specifically:** in the 2-family acceptance A/B (150 trials, seed 42,
lockbox held out), steering merely refined TTIBS's small 7-knob space (+8.6%) — but on **ORB 3.1's
12-knob space it found an in-sample region the random search never reached at all: best IS
24,002 pts vs random's 14,418 (+66%)**. The steered find was an aggressive corner (or_bars 2,
trade_mode Both, stop_frac 1.75, partial 6R / target 6R, trail 19, no flat_eod) — treat it as a
LEAD, not a result: it is in-sample only and exactly the kind of find the validation gates exist
to interrogate.

**What the next ORB session should do:**
1. Run a fresh 🧭 Auto-Validate on `ORB_3_1.py` from the Builder (steering is on by default now;
   the run report shows a 🎯 MODEL-STEERED SEARCH badge over panel 2L when it was active).
2. PIN the window and master when comparing to any earlier run — blank date_to floats to the
   newest synced bars and the Builder launches with whatever master is selected (see the
   "Comparison reruns PIN the data window AND the master" rule in CLAUDE.md; earlier TTIBS runs
   silently mixed `db_noadj_rth` and `tv` masters).
3. Judge the steered champion the same way as ever: plateau not spike (§2B/2C), WF folds, and the
   lockbox verdict — and specifically check whether the aggressive 6R corner survives out-of-sample
   or collapses (the A/B could not answer that; it never opened the lockbox).
4. Read panel 2L for the ML read-out: 5 models (quadratic / random-forest / XGBoost / Gaussian
   Process / pyGAM), prediction accuracy shown as a %, each model's best pick verified by one real
   backtest, the knob-vs-noise-probe bar chart, and the knob-pair surfaces.

*(Note: there is no ORBQ.md — this file is the ORB family's single doc; the ENGU-Q family's
equivalent context lives with its own project docs.)*

## 2026-09-24 - concentration baseline for ORB #314 (measured, for future comparison)

One continuous replay, entry-sliced, pinned to the run's own window, master, cost and multiplier:
2,299 trades, $397,150, PF 1.371, top-10 share 37.7%, ex-top-10 PF 1.231 - reproducing
ORB_314.md's ungated whole-run figures exactly. The 2024-onward stretch is tail-leaning
(top-10 78.2% of that stretch's net). Note the resolution trap before quoting a sealed-year
concentration figure: the house tools hard-code ten trades, which is 0.2-0.4% of the whole window
but 2.4-6.0% of a one-year stretch, so rate-match (k = 10 x stretch-years / window-years) before
calling a sealed year concentrated - rate-matched, ORB #314's sealed year clears at 22.0% with an
ex-top-k PF of 1.414.
