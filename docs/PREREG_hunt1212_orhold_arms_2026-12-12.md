# hunt1212-orhold-arms - three follow-up arms of MISC_ORHOLD (board 295 overnight batch)

Written 2026-12-12 22:42 MST, BEFORE any of the three jobs is queued. Parent: hunt1212-orhold.md
(job 9MeECd3RTkEBSH3vgjMJ, NQ 5m, not yet run). Owner order relayed by MANAGER 22:35: backtest through
the night on the desktop, 900 trials, gate for each follow-up stated up front.

## What is already known (not blind)
- Rule = best cell of the 8,624-cell round-3 map (2016-07..2025-06: 1,016 trades, +0.176 R, t 3.37).
- Razer walk-forward preview (HUNT_2026-12-12.md): all 91 knob combos positive; knobs re-picked each year
  land on the tightest stop (0.15) and the book add at equal DD turns negative (-20 to -26 pts); the picked
  0.25 cell in sample adds +8.5 pts. Map: ES cells were weaker than NQ cells.
- Lockbox year (2025-07 on) has NOT been read by anyone for this rule.

## Arms (all: 900 trials, --on-desktop, knobs entry_min / stop_atr / or_min, 2010-06-07..2026-12-04)
A. ES TRANSFER - MISC_ORHOLD_1_0.py on ES 5m rth, db_noadj_rth, cost 0.533 pt x 50 (the cost of the last
   ES intraday validate, run 512).
B. 1-MINUTE RESOLUTION - MISC_ORHOLD_1_0.py on NQ 1m rth, db_noadj_rth, cost 0.533 x 20. Same range, same
   decision instant, same entry price; only the stop is resolved on 1-minute bars instead of 5-minute bars.
C. STOP FLOOR - MISC_ORHOLD_1_1.py on NQ 5m rth, cost 0.533 x 20. Identical code, stop_atr searched over
   0.25..0.75 instead of 0.15..0.75. Reason fixed in advance: a stop under 0.25 x the 20-session range is
   about one 5-minute bar at 10:30, so its fills depend on the order of prices inside a bar.

## Gates (fixed now)
A. PASS = engine verdict PASS, or WEAK with WF net > 0, 20+ trades / yr, AND lockbox net > 0 in both
   sizings. PASS says the edge is index-wide; an ES book leg still needs bar 3 of hunt1212-orhold
   (equal-DD lift >= +1.0 pt ROC over the same-size twin, >= 95th pct of the random-side twin, WF and
   lockbox agree in sign). FAIL = ES closed for this rule; it does not change the NQ verdict.
B. KILL CHECK ONLY. PASS = WF OOS net > 0 and WF mean R >= 60 % of job 9MeECd3R's WF mean R.
   FAIL = the 5-minute result is a bar-resolution artefact: ORHOLD closes, whatever A, C and the parent say.
   B can never create a claim on its own. If the parent passes bar 3, the same book test on B's chain must
   also be > 0 or the claim is withdrawn.
C. SECOND LOOK, RAISED BAR. Counts only if the parent passes its bar 1 (real edge, lockbox net > 0) and B
   passes. Book ADD at equal DD (25 %) to ORB #546 + NOISE #422, Fixed 1% risk: lift >= +2.0 pts ROC over the
   better self-copy twin (double the parent's bar, because this is the second read of the same lockbox year),
   >= 95th pct of the random-side twin, WF and lockbox agree in sign. FAIL = no book claim, the lead stays
   with ORB as "same edge".

## Looks and reporting
- Three jobs, one prereg, no further arms on this rule without a new prereg. The NQ lockbox year is read by
  the parent, B and C: one family, three reads - hence B is kill-only and C carries the raised bar.
- Every result: ROC %/yr + DD % peak-to-trough with dates, Fixed position AND Fixed 1% risk, WF + lockbox,
  beside ORB #546 and NOISE #422. Stops are real (every trade carries its own stop).
- Tools when a run lands: tools/run_trades_series.py <run>, tools/run_is_series.py <run> --stretch lb,
  C:/EdgeLog/manager/strategy_sweeps/hunt1212/booktest.py run <run> wf | lb.
