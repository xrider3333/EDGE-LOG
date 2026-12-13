# hunt1212-orhold-reserve - reserve arms the DESKTOP may queue itself if its queue runs dry before 07:00 12-13

Written 2026-12-12 22:55 MST, before any of these arms is run and before any return of MISC_ORHOLDX is read.
Parents: hunt1212-orhold.md (job 9MeECd3RTkEBSH3vgjMJ) and hunt1212-orhold-arms.md (arms A / B / C =
EQHv7FgmVgdmyaldTGGK / bTg6frOHVTD3SiCOsS5m / meEQOIMxrxkv7x00RukL). Owner order relayed by MANAGER 12-12.

All arms: 900 trials, host desktop, source db_noadj_rth, session rth, window 2010-06-07..2026-12-04,
knobs entry_min / stop_atr / or_min, 8 folds, 12-month lockbox (tools/gauntlet_queue.py defaults).

## R3 - ES CONFIRMATION (queue first, unconditional)
- File MISC_ORHOLDX_1_0.py, NQ 5m, cost 0.533 x 20. ORHOLD 1.0 plus one gate: trade only when ES, on the bar
  closing at the same decision instant, is also outside ITS OWN opening range on the same side.
- Why: the family's money is index-wide trend days; an NQ-only break is more often a megacap push that fades.
  New information (second market). ORB lane's XCONFIRM is a SIZING test on ORB #546; this is an entry gate on
  ORHOLD - different rule, no overlap.
- Gate 0, done before any P&L (structure only): at the default knobs 1,364 of 1,849 trades are confirmed
  (74 %), 485 not (26 %) - inside the 20-80 % band. Gate off reproduces ORHOLD 1.0 trade for trade; a
  truncated-data run leaves earlier trades unchanged.
- Power, stated now: about 265 unconfirmed trades in the WF span; only a gap of roughly 0.2 R between
  confirmed and unconfirmed trades is visible at 2 standard errors. Prior: low to moderate.
- PASS = on WF OOS, mean R per trade >= the parent's + 0.03 R AND total R per year >= 85 % of the parent's
  (the gate must not only cut trades); lockbox: mean R above the parent's (same sign). Control before any
  claim: the mirror arm (x_mode -1, only unconfirmed days) replayed on R3's own picks must sit below the
  parent's mean R. Book claim = the raised bar of arm C (+2.0 pts ROC at equal DD, 95th pct of the random-side
  twin, WF and lockbox agree) and only if kill check B passed.
- FAIL = ES confirmation closed for this rule.
- 5-MINUTE ONLY: the file matches ES 5m bars by minute; on 1m bars it returns no trades. Needs
  augur_uploads/NOADJ_ES_5m_RTH.csv in the checkout; 0 trades = missing file, not a verdict.

## R1 - ES 1-MINUTE KILL CHECK (queue ONLY IF arm A passes its gate)
- MISC_ORHOLD_1_0.py, ES 1m, cost 0.533 x 50. Kill-only: WF mean R >= 60 % of arm A's and WF net > 0, else
  the ES leg closes. Never creates a claim.

## R2 - ES STOP FLOOR (queue ONLY IF arm A passes its gate)
- MISC_ORHOLD_1_1.py, ES 5m, cost 0.533 x 50. Second read of the ES lockbox year: book bar +2.0 pts ROC at
  equal DD over the better self-copy twin, 95th pct random-side twin, WF and lockbox agree. Else no claim.

## R4 - NQ STOP FLOOR AT 1-MINUTE (queue ONLY IF the parent passes bar 1 AND arm B passes)
- MISC_ORHOLD_1_1.py, NQ 1m, cost 0.533 x 20. Kill-only for arm C: WF mean R >= 60 % of arm C's and WF
  net > 0, else arm C's result is a bar-resolution artefact and is withdrawn.

## Looks
- NQ lockbox year reads for this rule family: parent, B, C, R3, R4 = five. Only the parent can pass at the
  +1.0 pt bar; C and R3 carry +2.0 pts; B and R4 can only remove a result. ES lockbox reads: A, R1, R2.
- No further arm on this rule after these. Every result in ROC %/yr + DD % peak-to-trough with dates, Fixed
  position AND Fixed 1% risk, WF + lockbox, beside ORB #546 and NOISE #422.
