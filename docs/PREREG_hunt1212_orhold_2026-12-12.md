# PREREG hunt1212-orhold (2026-12-12) - MISC_ORHOLD_1_0, a timed confirmation entry outside the opening range

NOT A BLIND READ. Source: the round-3 map (prereg hunt1212-r3-pamap, 70a7401fc386) closed with 0 survivors; its only repeat cluster was this rule, the best of 8,624 cells (t 3.37 on 2016-07..2025-06, about the luck line for a best-of-map). It goes to the engine under the owner's standing loose-screen rule (20+ trades a year, net > 0 = validate), as a challenger inside the known continuation family, not as a new find.

## Rule
NQ 5m cash session, unadjusted master (all levels are same-day; ATR is a range). At `entry_min` minutes after 09:30, if the last finished bar closed above the high (below the low) of the first `or_min` minutes, buy (sell) the next bar's open. Stop = `stop_atr` x the mean cash-session range of the 20 full sessions before. Out at the session close. One trade a day.
Screen cell = entry_min 60, or_min 30, stop_atr 0.25: 1,016 trades, mean R +0.176; Fixed position 17.6 %/yr, DD 15.2 %; Fixed 1% risk 19.7 %/yr, DD 18.7 % (in-sample pick).

## Validate
House Auto-Validate, 900 trials, 8 folds, 12-month lockbox, window 2010-06-07..2026-12-04 pinned, cost 0.533 pts x 20, desktop workers. Knobs ranged: entry_min 30-120 step 15, stop_atr 0.15-0.75 step 0.10, or_min 15-30 step 15.

## Bars (fixed now)
1. Loose screen: verdict PASS or WEAK with WF net > 0 and 20+ trades a year. Lockbox year net > 0 in both sizings (veto).
2. Reported: ROC %/yr + DD % peak-to-trough, Fixed position and Fixed 1% risk, WF and lockbox; beside ORB #546 and NOISE #422 on the same tool.
3. Book: (a) ADD to ORB #546 + NOISE #422 at Fixed 1% risk, equal DD %, lift >= +1.0 pt ROC over the same-size twin (the two legs scaled up) and >= 95th percentile of a random-day twin; (b) SWAP for ORB #546 with the difference control. WF and lockbox must agree in sign.
Fail 1 = closed. Pass 1, fail 3 = "same edge as ORB / NOISE", handed to ORB as a lead, no book claim. No knob added after the lock.
