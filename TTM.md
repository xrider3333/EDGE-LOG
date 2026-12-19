# TTM — John Carter's Squeeze: status, results & backlog

> Living handoff doc. **Last updated: 2026-09-09** (Claude Code).
>
> **WHERE IT STANDS.** TTM is **a book leg, never a standalone.** The crown cell earns about $2,900
> a year on one contract — too small to trade by itself — but its daily profits are uncorrelated
> with both NQ crowns (0.060 to ORB, 0.003 to ENGU-Q), and three ES contracts of it on the house
> baseline lifted the book. The owner adopted it on 2026-09-08 and **swapped the book leg onto the
> validated tilted version on 2026-09-09**.
>
> - Paper legs: **`TTM_299_T`** (the book leg, from 2026-09-10) and **`TTM_299`** (its exact matched
>   control, from 2026-09-09). The nightly report's `book` figure = ORB 234 + ENGU-Q 309 at one NQ
>   contract each **+ three ES contracts of `TTM_299_T`**.
> - Crown cell, unchanged since run #299: **ES 30m RTH**, Keltner 1.5, stop 1.5 ATR, no entries in
>   the last bar, hourly verification length 20 — `TTMSQZ_3_0_ES30N.py`.
> - Validated improvements, in order: **run #340**, the deep-squeeze 1.5x size tilt (same trades, 1.5
>   contracts on the 188 of 359 entered while the hourly compression ratio is at or under 0.85) — this
>   is the leg the book carries; and **run #353**, the STRUCTURAL STOP, which passed every gate and
>   cleared every clause at a LOWER drawdown than the leg it challenges.
> - **THE BOOK LEG IS `TTM_299_SSOF2` since 2026-09-09**, at weight 3 — the combined leg: structural
>   stop, deep-squeeze tilt, **plus 1.5 contracts on the session open-bar entry (run #368) and the
>   momentum-fade exit waiting for a second fading bar (run #364)**, validated together as run #369
>   (**#369 is VOID since 2026-09-27: same-bar stop bug, b3242e77. The fixed leg is run #459,
>   re-validated 12-04 as run #572, PASS 6/6: quote #572, not the #369 / #371 figures here**) and cleared in the book by
>   **BOOK #371**: MAR ×1.0798 on a ×1.05 bar, lockbox +7.5%, **lockbox drawdown identical**, 8/8
>   slices. Three swaps in one day, each on a complete evidence chain.
> - `TTM_299_SS`, `TTM_299_T` and `TTM_299` all keep running beside it as matched controls.
> - **2026-09-24:** three more forward-only legs - `TTM_299_SSO` (#368 alone), `TTM_299_SSF2` (#364 alone),
>   completing a two-by-two with `_SS` and `_SSOF2`, and `TTM_299_SSL` (#352, 41 trades a year) for
>   evidence speed. The family fired ONE forward trade in its first ten sessions (-$143 a contract, -$68
>   on the combined leg) - the backtest rate, and the reason a forward verdict is years away.
> - **Rounds 16-17 (2026-09-24): six hunts, six negatives, and two warnings.** The hourly verification is
>   a one-value spike (90 minutes keeps 31% of the MAR; every other frame falls below the ungated floor),
>   and only the structural stop transfers to NQ - both tilts and the later fade reverse there. Do not raise
>   the book weight on this family until forward trades exist.

---

## What it is

Bollinger(20, 2.0) inside Keltner(20, 1.5 ATR) is Carter's "squeeze" — volatility coiled. The fire
is the bar the bands leave the channel; the side is the sign of the momentum oscillator; the entry
is the next open; the exit is the first bar momentum fades. Everything in this family is that, plus
**one filter that turned out to be the whole edge**: the trade is only taken while the *hourly*
squeeze is still on.

Engine: `augur_strategies/TTMSQZ_3_0.py` (family tag `TTM`). Fenced neighbourhood files around it:
`_ES30N` (run #299), `_ES30T` (run #340, the tilt), `_ES30SS` / `_ES30SS20` (the structural stop),
`_NQ15B`, `_R5NQ5`, `_R5ES15`, `_ES15N`.

## The one durable finding

**Higher-timeframe verification.** Round 4 gated every base cell on the 60-minute squeeze still
being compressed at the decision bar: net-positive in all twelve cells (NQ/ES × 5m/15m/30m × both
entry styles), drawdown cut three to six times. Directional higher-timeframe gates — sign, rising,
recently-fired — mostly fail. **The value is that the higher timeframe is still COILED, not that it
agrees about direction.**

That check then travelled outside the family: every crowned strategy's coiled-hour trades earn 2–3x
the expectancy of its others, which became the compression tilt now running on the NOISE and ENGU-Q
paper legs (see `KEEL.md` / memory `edgelog-keel-overlay`).

## Rounds 1–12

| Round | Question | Verdict | Where |
|---|---|---|---|
| 1 | Which timeframe? | Below 15m costs eat it; NQ 30m Keltner 2.0 best ungated | STUDIES `ttmsqz`, rows 251–344 |
| 2 | Different mechanisms (entry dir/fill, confirm, gates, exits) | Two pockets held; fade-the-fire and daily-squeeze gate dead | `ttmsqz2`, rows 346–595 |
| 3 | Daily bars, Carter's original habitat | Dead — the only big number is month-long bull holds | `ttmsqz3`, rows 442–465 |
| 4 | **Verify a short timeframe with a higher one** | **THE FINDING** — 12 of 12 cells net-positive | `ttmsqz4`, rows 596–1163 |
| 5 | The compression dial (gate_ratio, gate_len) | Overturned by its own validates — the strict gate IS the edge | `ttmsqz5`, rows 696–1164 |
| 6 | 24-hour tape; compression as a cross-family feature | Tape dead; the feature travels (became the KEEL tilt) | `ttmsqz6`, rows 1262–1337 |
| 7 | **TTM as a BOOK LEG**; daily ETFs | **The answer: a leg.** ETF tape dead | `ttmsqz7`, rows 1338–1366 |
| 8 | Twelve one-change variants of the crown | 0 of 12 clear the bar; near miss = the deep-squeeze size tilt | `ttmsqz8`, rows 1382–1394 |
| 9 | An ES-only TTM sub-book (15m, 5m cells) | No — the 30m cell is the only uncorrelated one | `ttmsqz9`, rows 1430–1444 |
| 10 | How many contracts? | Crowned nothing — and found the book drawdown clause is inert here | `ttmsqz10`, rows 1457–1468 |
| 11 | Can the tilted leg be traded in whole contracts? Cost stress | 3→4 keeps 98.5% of it; leg survives 3x house cost | `ttmsqz11`, rows 1470–1484 |
| 12 | Five parallel hunts for a new version of the squeeze | Four dead, one lead (the structural stop), one look-ahead bug caught | `ttmsqz12`, rows 1584–1599 |
| 16 | Fade count, size ladder, verification frame, direction | All four at their peak already; the hourly frame is a SPIKE, not a plateau | `ttmsqz16`, rows 1745–1751 |
| 17 | The whole stack on NQ, unchanged; the 90/150-minute frames | Does not transfer (1 of 4 steps); 90 minutes collapses like 120 | `ttmsqz16`, rows 1745–1751 |
| 18 | Whole-contract ladder; roll guard for the book leg | 3 / 4 / 7 contracts is best; run #428 (roll guard) PASS, PBO 0.036, misses the MAR clause 1.29 vs 1.31 | `ttmsqz18`, rows 1768–1772 |

## Validated runs

| Run | File | Verdict | Whole run | Lockbox | Note |
|---|---|---|---|---|---|
| #299 | `TTMSQZ_3_0_ES30N.py` | **PASS** | 359 trades · $51,709 · PF 2.12 · DD $3,740 | $4,992 · PF 2.22 · 16 trades | The crown cell |
| #340 | `TTMSQZ_3_0_ES30T.py` | **PASS + bar cleared** | 359 · $69,884 · PF 2.23 · DD $4,549 | $6,948 · PF 2.38 | The tilt. Search re-crowned #299's exact cell, so #299 is an exact control |
| #341 | BOOK, tilted leg | — | $1,174,222 · DD $34,329 | $199,035 | +4.9% money at identical drawdown; **missed the +5% MAR clause by 0.15%** — owner overrode knowingly |
| #342 | BOOK, tilt + ES 15m cell | — | $1,241,601 · DD $34,564 | $209,287 | Cleared all three clauses — but see #343 |
| #343 | `TTMSQZ_3_0_ES15N.py` | **WEAK** | 879 · $52,163 · PF 1.39 | $5,472 · PF 1.36 | Luck check fails; crowned a different cell than #342 ran, so **#342 does not transfer** |
| #361 | BOOK, structural-stop leg | **clears the canonical bar** | $1,267,621 · DD $34,329 · MAR 3.034 | $229,124 · LB DD $22,226 | vs #341: MAR x1.0795, lockbox +15%, **lockbox drawdown 18% LOWER**. 8/8 slices |
| #364 | `TTMSQZ_3_0_ES30SSF2.py` | **PASS + bar cleared** | 354 · $101,795 · PF 2.80 · DD $4,277 | $17,452 · PF 7.82 | Leave on the SECOND fading bar. Better on every base measured; whole-run PF is the one number it costs |
| #368 | `TTMSQZ_3_0_ES30SSO.py` | **PASS + bar cleared** | 357 · $136,043 · PF 3.28 · MAR 1.589 | $22,321 · PF 8.52 · DD $2,003 | 1.5x on the session open-bar entry — the 87 trades averaging $805 against $115 |
| #369 | `TTMSQZ_3_0_ES30SSOF2.py` | **VOID 2026-09-27** (was PASS, PBO 0.099) | 354 · $135,884 · PF 3.12 · MAR **1.826** | $22,739 · PF 9.89 · DD $1,978 | Both changes at once; bar set against the better parent. **Inflated by the same-bar stop bug (b3242e77); the book leg is now #459 / #572** |
| #371 | BOOK, combined leg | **clears the canonical bar** | $1,372,225 · DD $34,416 · MAR 3.276 | $246,409 · LB DD $22,226 | vs #361: MAR ×1.0798, lockbox +7.5%, **lockbox drawdown identical**. 8/8 slices |
| #352 | `TTMSQZ_3_0_ES30SS.py` | **PASS, bar missed** | 665 · $109,651 · PF 2.00 · DD $7,143 | $22,404 · PF 2.94 · 40 trades | Search walked to gate length 16; drawdown 57% over the cap for a dead-heat MAR |
| #353 | `TTMSQZ_3_0_ES30SS20.py` | **PASS + every clause cleared** | 357 · $101,017 · PF 2.91 · DD $4,338 · MAR 1.450 | $16,977 · PF 6.72 · DD $2,003 | The structural stop with the verification length pinned at 20. Lower drawdown than the leg it challenges, in the whole run and the lockbox |

## Open leads

1. ~~The structural stop~~ — **ADOPTED 2026-09-09.** Leg #353, stress read, BOOK #361: all cleared, and the owner swapped the book onto it the same day. Kept here for the record. Stop at the far side of the
   squeeze range instead of 1.5 ATR. With the validated tilt: **$101,017 at PF 2.91, annualised MAR
   1.450 against the book leg's 0.957, drawdown $4,338 against $4,549 — lower — and a lockbox of
   $16,977 at PF 6.72 against $6,948 at 2.38, at a lockbox drawdown of $2,003 against $4,053.**
   Buffers of 0, 0.5 and 1.0 points behave alike, which is what a structural effect looks like.
   *Run #352 is the cautionary half:* the same file with the verification length free passed every
   gate and MISSED the bar, because the search walked to length 16 — 665 trades, drawdown $7,143
   against a $5,004 cap, for a dead-heat MAR. `_ES30SS20.py` pins that knob at the incumbent's own
   value; that is one change at a time, not a cell picked to fit a bar.
   *Gap stress (`tools/ttmsqz_r13_gap_stress.py`) corrected the obvious worry rather than confirming
   it:* the ATR legs stop on 10.6% of trades but carry **43–44% of gross losses** there, while the
   structural leg stops on 13.2% and carries **6.8%** — its five worst trades are all fade or
   session-close exits and its worst stop exit is $496. It survives 0–10 points of slippage on every
   stop fill and stop losses scaled 1–6x, still beating the book leg. **Overnight gap risk is zero:
   the leg is flat at every session close**, so the largest gap on the tape ($10,838, the 2024-08-05
   yen-carry unwind) reached no position. *Limits:* the stress aimed at the stop channel, which is
   not where this leg loses, and the one wide-stop-specific number (worst draw $2,952 vs $2,719) is
   a single trade.
2. **Contract schedule for live trading.** The tilt asks for 4.5 ES contracts at book weight 3, and
   there is no half contract. **3→4 keeps 98.5% of the ideal at less size** (recommended); 3→5 lands
   1.5% above it; 30→45 MES micros express the exact 1.5x to within 1%. **Never 2→3** — a smaller
   base gives up more than an exact tilt adds.

## Closed — do not re-propose

Daily bars (rounds 3 and 7b, futures and ETFs). The 24-hour tape. Free discovery on this family
(overfits 5 of 5). Squeeze Pro's three-level grading — the tightest level is too rare, 3 of 359
trades. Cross-instrument compression — ES and NQ hourly ratios correlate 0.82, and the neighbour
adds nothing (question closed). Coil shape — length, depth, slope, range-in-ATR, prior move: nothing
survives a holdout. Pullback entries (43–72% of fires never fill). Fixed time exits. Scaling out at
1R (risk-adjusted, not richer — same as ORB). An ES-only sub-book. The ES 15-minute cell as a leg.
Rounds 19-23 (2026-09-28 .. 10-04): the multi-cell sleeve inside the book (#469/#470); the clean-engine stack (validate #479 WEAK, PBO 0.64) and its transfer to other cells (21a); order flow on gated fires (20a); the candle proxy on 16 years (20d); breakeven at +1R (22, arms on 25 of 355 trades); the crown on 35 large US stocks (20c, loses money - and its cache held GE's 2021-08-02 1-for-8 reverse split UNADJUSTED, found by TBIS 10-04; a fake GE gain could only have flattered the result, so the FAIL stands; drop GE from any re-read and re-pull rather than patch, Alpaca re-adjusts history between pulls); the compression tilt on the book's ORB and ENGU-Q legs (23 - it sizes up into the 2020 crash). Still open: the order-flow forward shadow on the fires the hourly check blocks (read at 150 blocked fires).
Round 24 (2026-10-06): the 10:00-ET money is a SQUEEZE effect, not an opening one - a 10:00 entry under the same gate and exits LOSES on days the 09:30 bar did not fire (-$140 a trade vs +$339 on fire days, p 0.002, the same on 2010-16). The 10:00 cell alone is a research row (WF ROC@$30k 19.9 on 55 trades, below the whole leg's 24.9). Its money is all short (20 trades) - reported, not a rule.
New types from docs/SCOPE_TTM_2026-10-05.md (2026-10-06), both DEAD at Stage A, WF only: RELVOL r1 (ES-vs-NQ relative volatility, beta-neutral, one session - own ROC@$30k 0.97 vs a null p95 of 6.84; the short-the-volatile-NQ arm loses) and IMPLIEDMOVE r1 (first hour beyond the VIX-implied hourly move, ridden to the close on ES - beats its realized twin, but own ROC@$30k 3.00, and 2010-16 and the R days lose). Left on the scope map: GEXEXP (one shared prereg with DISC once TV catalogues a source); VRPES, SKEWREAL, VVIXTAIL mapped, not drafted.
SKEWREAL r1 (2026-10-06, opened by MANAGER #70): weekly realized-skewness long / short across the ten photographed funds - DEAD at Stage A (own ROC@$30k -1.06 vs a null p95 of -0.62; gross +$28k eaten by 5 bps a side; the short-the-high-skew side loses). The scope's remaining items: GEXEXP (waits for TV's source and one shared prereg with DISC); VRPES and VVIXTAIL mapped, not drafted.
VVIXTAIL r1 (2026-10-06, opened by MANAGER #72): short ES for a week when VVIX / VIX is in its trailing-year top 2% - DEAD at Stage A (own ROC@$30k -2.44, PF 0.50); the ratio peaks in calm, low-VIX markets, never in 2020 or 2022, so it shorts complacency into the drift. TTM scope left: GEXEXP (TV) and VRPES (mapped).
VRPES r1 (2026-10-08, opened by MANAGER 10-07; run before main under MANAGER #84): long ES for a month when the variance risk premium is in its top tercile - DEAD at Stage A (own ROC@$30k 0.77 at lag 1, 0.08 at lag 2); plain always-long on the same months earns 7.49 and VIX level alone 4.90, and the schedule is long through Feb-Mar 2020.
JUMPSPLIT r1 (2026-10-08, same route): ride the morning's direction from noon to the close on diffusive (low jump share) mornings - DEAD on both arms (NQ 4.81, ES -0.47); on NQ it loses to the same trade on every morning (17.2, a 2022-25 effect of the dead LDM / DRIVE family), so the jump split adds nothing. TTM scope map now exhausted except GAMMA r1 (prereg on the queued ship; Stage A waits for the owner).
GAMMA r1 (2026-10-10, owner GO; run before main under MANAGER #77): dealer gamma from the SqueezeMetrics GEX photograph - DEAD on all three arms. A (ES breakout on short-gamma days) 1.34, B (ES balance fade on long-gamma days, with DISC) 1.88, against a null p95 of 17.93. C (ORB + NOISE stand down on long-gamma days inside BOOK #463) cuts the book from 93.81 to 82.87: those days are weaker but still profitable. GEX is closed as a filter; the TTM scope map has no drafted item left.
r25 (2026-10-12, owner order 'scalping with higher win rates'): profit-target and 'not working' exits on #459 - closed at draft. Targets raise the win rate but cut the runners that make the money (top 10% of trades = 182% of WF net); the losses are trades that never go green. #459's exits stay as they are.
r26 (2026-10-14, 'keep testing'): two new TTM leg ideas map-checked - the #459 rules on 14 ETFs, and on ES overnight hours - both closed at the map (own median ROC@30k 1.4 / 1.6). The TTM family has no idea left that can move the book; the lane works as the house's verifier.
VERIFIER 2026-10-14: the live Webull legs' evidence re-checked blind - Q37 (DIP on QQQ, the live DIP leg's backtest) and Q38 (the harm bands of ORB_R6 / NOISE_382 / DIP_424F) both reproduce exactly; each live leg now carries its four numbers at the owner's real cost.
CROWN RE-CHECKS 2026-10-14 (MANAGER #110): run #490 (NOISE #422 + target knob) verified exact - the target knob was not picked and the crowned gate_len 16 reads ~7 ROC points below #422 on WF.
r27 (2026-10-15, reading shelf No. 8 'Momentum turning points'): an ES market-phase side-gate on #459 loses money in all three draft cells on the tuning years, and a speed-blended trend leg fails the map - closed at draft. #459's counter-trend shorts in bull phases are part of its edge.

## Discipline this family taught the shop

- **The pin tax.** A pinned file declares 14 knobs and searches none, so trades-per-knob fails on
  arithmetic and every multi-config surface comes back empty. Use a small fenced neighbourhood
  instead: four knobs, mechanism frozen in the wrapper.
- **A neighbourhood is only binding if the FILE enforces it.** Auto-Validate widens declared ranges
  when the optimum sits near an edge; run #290 crowned values outside its own fence and lost $51,596
  in the lockbox. Every file here refuses out-of-set configurations, returning `None` — never
  clamping, because clamping runs one thing and reports another.
- **Fix the size, or the search crowns the biggest.** Run #331 (NOISE) and run #352 (this family)
  both walked to the loosest corner of their fence. The multiplier and threshold of the tilt are
  fixed a priori for exactly this reason.
- **A scan result becomes a strategy FILE before it becomes a belief.** Round 12e reported a
  pre-session rule that beat the incumbent everywhere at p = 0.0000 and was reading the close of the
  day being traded. The file caught it by disagreeing with the scan. Memory:
  `edgelog-scan-then-strategy-file`.
- **A book result cannot certify a leg.** BOOK #342 cleared every clause with an uncertified leg in
  it; that leg then failed its own validate, and #342 did not transfer.
- **The whole-run drawdown clause can be inert.** This book's worst stretch is one month of tape the
  TTM leg never traded, so the clause could not bind at any weight. Judge book additions on the
  LOCKBOX drawdown. Memory: `edgelog-book-dd-clause-2020`.

## Running the harnesses

```
python tools/ttmsqz_round8_crown.py        # the crown vs one-change variants, alone and stacked
python tools/ttmsqz_round9_subbook.py      # ES-only sub-book, with the correlation matrix
python tools/ttmsqz_round10_weights.py     # sizing sweep + the drawdown-attribution diagnostic
python tools/ttmsqz_round11_execution.py   # whole-contract schedules and cost stress
python tools/ttmsqz_r12{a,b,c,d,e}_*.py    # round 12's five hunts
```

Every driver pins the window 2010-06-07..2026-06-30 with the lockbox from 2025-07-01, prices ES at
0.363 points a round trip and $50 a point, and writes a log of the same name under `tools/data/`.
The baseline book is cached in `tools/data/ttmsqz_round8_base.npz` — delete it to rebuild.

Board: COMPARE ▸ STUDIES, study keys `ttmsqz` through `ttmsqz12`. Bookmark: **B28**.
Memory: `edgelog-ttm-squeeze-study`.

## 2026-09-24 - concentration baseline for TTM #369 (measured)

One continuous replay, entry-sliced, pinned to the run: 354 trades, $135,884, PF 3.117, top-10
share 52.0%, ex-top-10 PF 2.017 - matching TTM.md's own whole-run line. The sealed stretch holds
15 trades, so a ten-trade concentration test carries no information about this leg in either
direction (ten of fifteen trades is not a tail test); rate-match or say nothing. The leg clears the
house concentration bar on the only stretch where the test is meaningful.
