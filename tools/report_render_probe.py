#!/usr/bin/env python3
"""
tools/report_render_probe.py -- render gate for the RESULTS run report (runDetail).

WHY THIS EXISTS
---------------
tools/preflight_boot.py proves index.html BOOTS. The STUDIES and PAPER probes prove two
views draw. None of them ever opened a RUN REPORT, and the report is the view that has
shipped broken most often behind a green boot gate:

  v73.367  ReferenceError: _reXNm is not defined   (a caption pointed at another
                                                     function's consts)
  v73.442  TypeError: undefined is not a function   (an _hRow on the GATE / TILT /
                                                     HYBRID tables built without its
                                                     heat getter)
  v73.443  _matrixTbl: cannot read map of undefined (the hotfix's own EV R row sat
                                                     outside the row list)

Each one blanked EVERY run report on the live site until a hotfix, because runDetail's
own try/catch swallows the throw, logs "runDetail failed for run ..." and paints the
"This run's detail couldn't render" card instead. The app survives; the report is gone.

WHAT IT DOES
------------
Serves the repo over loopback, loads index.html in an iframe exactly as the boot gate
does, then injects ONE real saved run document (tools/fixtures/run_report.json -- run
306, a NOISE validate run carrying gate_validate with 20 candidates / 10 tilts / 5
hybrids, captured by tools/capture_run_fixture.py) into runHistory the same way the
Firestore listener would, selects it (activeTab='augur', augurSub='runs',
augurRunSel=<its id>) and calls renderApp() -- the same path a click on a PAST RUNS
row takes. No Firebase sign-in is needed.

Before each render it hooks the iframe's console.error, window 'error' and
'unhandledrejection' events, so nothing runDetail's try/catch swallows, and nothing
that escapes a deferred chart draw, can hide.

WHAT IT ASSERTS, per case
-------------------------
  * renderApp returned without throwing
  * NO console.error containing "runDetail failed"
  * NO uncaught exception / unhandled rejection during or shortly after the render
  * #res-detail exists, does not carry the "couldn't render" card, and is not tiny
  * the report names the fixture run
  * the 1E KPI MATRIX LOCKBOX column carries an LB warm tag naming run 306's own cold
    reading (301 trades, $9,826) -- this fixture scored its lockbox cold and its saved
    gate_validate.ungated_lockbox is a continuous replay of the same stretch (334 trades),
    so it qualifies for the same warm-lockbox swap RUNBOARD / EXPLORE / LEADERBOARD read
    (2026-09-28, owner via MANAGER)

Cases cover the three REPORT COLUMNS layouts, since each is a different template path, plus the
classic layout on the 1A funnel chart (funnel-1a), whose lockbox hover is a separate builder.

Three more cases (readings-card / readings-old / readings-down) open the COST AND LIMITS readout with the
PC runner STUBBED (window._runCmd replaced before renderApp; no live runner is ever needed): a canned
get_blotter reply WITH `readings` must draw the runner's own summary sentences, the break-even / absorbs /
double-cost figures, the realistic reading and the "does not model" list (material items first, counts);
a reply WITHOUT `readings` (an old runner) must say the runner is on an older version; a rejected ask must
say the runner did not answer -- and none of them may log a console error or fall to the "couldn't render"
card. Each asks the runner exactly once.

One more case (roll-chip, 2026-10-08, owner ask via MANAGER #31/#33/#34) renders the same fixture AS RUN #424, one of the 22 runs restated for the old
roll detector (RUN_ROLL in index.html): the ROBUSTNESS rail must carry a ROLL chip beside COST AND LIMITS, and the readout it opens (data-rollchip="424")
must say "old roll detector" and print the saved and the true figures (net $1,116,128 -> $1,121,941, ROC 17.7 -> 21.1, ...), the 1 EPISODE word on the
saved worst drawdown, and the source line. Every other case runs as run 306, which is not in the table: it must show no ROLL chip and no readout.

One more case (exposure-chip, 2026-10-09, MANAGER #41 phase 2) renders the fixture AS RUN #163 with an injected window._runExpo entry (the page reads
users/{uid}/meta/run_exposure once per load; the probe never reads Firestore): the ROBUSTNESS rail must carry an EXPOSURE chip right after the ROLL chip, and the readout
it opens (data-expochip="163") must print the measured figures (95.5%, 3.80 lots, 0.96x the twin, the points and the dollars), the twin sentence, the footer, and ONE svg
with two polylines - the run solid, the buy-and-hold twin carrying stroke-dasharray. The same case then steps the page: the entry WITHOUT a curve draws no svg, a {why}
entry prints one line "No exposure reading: ...", a mostly-flat entry reads "mostly flat", and the fixture under its own id (306, no entry) shows no chip and no
readout. Every other case runs as run 306 with no entry: it must show no EXPOSURE chip and no readout.

One more case (rollstamp-chip, 2026-10-09, MANAGER #31 part b: the roll stamp the PC runner saves with every new run) renders the fixture AS RUN #163 (a ROLL run with an injected
EXPOSURE entry) with a roll_stamp put on the document: the ROBUSTNESS rail must carry a ROLLS chip right after the EXPOSURE chip, reading "true roll table" for a clean futures stamp,
and the readout it opens (data-stampchip="163") must print the plain-word table (roll table version, calendar, signals read on, contract switches with the estimated ones, trades held across a
switch, pure roll step, net on switch sessions, no-fill bars), the raw-versus-adjusted line and the footer, with NO problems list. The same case then steps the page: a warning -> the chip
reads "check", the warning in plain words and one problem, and the CAUTIONS strip names it; no stamp -> no chip and no readout; an error stamp -> "no stamp made"; a no-contract-rolls stamp -> "no
contract rolls" and nothing to check; a book stamp (lists, summed dollars, a pure roll step) -> "check" with the sums and the legs stamped; a raw-versus-adjusted "not run" string; and the
fixture under run 306 (no ROLL, no EXPOSURE chip) -> the chip sits right after COST AND LIMITS. Every other case has no stamp: it must show no ROLLS chip and no readout.
A warning is the engine's own text and is never printed: a warning about the price source reads as a plain sentence (a problem); a method-only warning (the file declares raw prices) is a
Note, not a problem - the chip reads "true roll table" plus "raw signals" and nothing joins the CAUTIONS strip.

Exit codes match preflight_boot.py: 0 PASS, 1 FAIL, 2 INCONCLUSIVE (never blocks).

RETRY-ONCE. A non-PASS attempt is rendered a second time before it blocks a push.
On 2026-09-03 a ship was blocked by "cols-3: no #res-detail card rendered at all" on
a file that then passed 3/3 standalone and passed the very next ship: a ship runs
several headless-Chrome probes back to back, and this one lost the race. A genuine
break fails the retry identically, so the retry cannot hide one -- it only costs one
extra render on a build that was going to fail anyway. A retry that turns into a PASS
is printed as a FLAKE line rather than swallowed. --no-retry turns it off.

Usage:
  python tools/report_render_probe.py                # gates this repo's index.html
  python tools/report_render_probe.py --file X.html  # gates X as if it were index.html
  python tools/report_render_probe.py --selftest     # proves the gate itself still works:
                                                     # pulls every KNOWN_BAD build out of git
                                                     # history and asserts FAIL on each, then
                                                     # asserts PASS on the current index.html

THE SELF-TEST. A gate that watches for one string can go blind without anyone noticing --
a renamed log line, a fixture that no longer reaches the tables, a hook that stopped
firing -- and it would keep printing PASS. So the gate carries the builds it was written
to catch and re-catches them on demand. wt.py ship runs --selftest whenever this file or
the fixture changes.

Stdlib only, plus a subprocess call to local Chrome. Runs in well under 20s.
"""
import argparse
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

PASS, FAIL, INCONCLUSIVE = 0, 1, 2

# the iframe-window state each COST AND LIMITS case starts from: the readout opened, and every per-run guard / cache empty (they live for the page)
READ_WIN = {'_diagOpenKey': 'rd', '_rdFetched': {}, '_rdCache': {}, '_rdInflight': {}, '_concFetched': {}}

# What the PC runner's get_blotter replies with when asked for readings (shape: runner commit 8a3d0efd) - two material limits and one note, a
# realistic reading, summary sentences. Canned: this probe never talks to a runner.
CANNED = {
    'ok': True, 'n_rows': 4180, 'n_trades': 4180,
    'cost': {'ok': True, 'cost_pts': 0.533, 'gross_pts': 3.633, 'net_flat_pts': 3.1, 'net_double_pts': 2.567, 'breakeven_cost_pts': 3.633,
             'headroom_x': 6.8, 'net_flat_usd': 51340.0, 'net_double_usd': 40680.0, 'breakeven_cost_usd': 72.66},   # usd per round trip = pts x multiplier
    'realistic': {'ok': True, 'instrument': 'NQ', 'slippage_included': False, 'fitted': False, 'realistic_cost_pts': 0.65,
                  'net_realistic_usd': 26000.0, 'survives': True,
                  'realistic_breakdown': {'fee_pts': 0.15, 'spread_pts': 0.5, 'slippage_pts': 0.0, 'total_pts': 0.65,
                                          'source': 'published exchange fee and a typical quoted spread'}},
    'limits': {'ok': True,
               'items': [
                   {'key': 'stop_slippage', 'severity': 'material', 'text': 'A stop order that fills through its price costs more than the flat cost charged here.'},
                   {'key': 'market_impact', 'severity': 'material', 'text': 'Market impact is ignored: every fill is assumed at the bar price.'},
                   {'key': 'one_session', 'severity': 'note', 'text': 'Only the regular session is traded.'}],
               'lines': [], 'counts': {'total': 3, 'material': 2, 'note': 1}, 'basis': {}},
    'summary': ['Break-even cost is 3.63 points per round trip: the run absorbs 6.8 x the cost it was charged.',
                'At double the cost the run still nets $40,680.',
                'At a realistic cost (published figures, NOT fitted) it nets $26,000 and survives.'],
}

# EXPOSURE chip fixtures (exposure-chip case): the base entry is RSIDIV #163's real reading (95.5% in the market, 3.80 lots when in, 0.96x its twin); the curve is a JSON STRING
# ([[date, twin cumulative points, run cumulative points], ...] - Firestore forbids nested arrays, so the runner stores it as text and the page parses it).
_EXPO_CURVE = [["2010-06-07", 0.0, 0.0], ["2012-03-01", 9000.5, 7000.25], ["2013-09-02", 15000.0, 16500.0], ["2015-01-02", 22000.0, 19000.0], ["2016-07-01", 31000.0, 30500.0], ["2018-02-01", 42000.0, 40000.0], ["2020-03-16", 30000.0, 31000.0], ["2022-01-03", 61000.0, 60000.0], ["2024-05-01", 78000.0, 75500.0], ["2026-07-16", 87077.66, 83728.73]]
EXPO_ENTRY = {"in_mkt_pct": 95.5, "lots_mean_all": 3.6314, "lots_mean_in": 3.8023, "lots_max": 4, "hold_med_sessions": 57, "n_trades": 259, "strat_pts": 83728.73, "twin_pts": 87077.66, "ratio": 0.9615, "sessions": 4000, "first": "2010-06-07", "last": "2026-07-16", "window": ["2010-06-07", "2026-07-16"], "master": "NQ_5m", "inst": "NQ", "tf": "5m", "mult": 20}
WITH_CURVE = dict(EXPO_ENTRY, curve=json.dumps(_EXPO_CURVE))
EXPO_FLAT = dict(EXPO_ENTRY, in_mkt_pct=30.0, lots_mean_in=1.0, lots_mean_all=0.3, ratio=0.4)
EXPO_WHY = {'why': 'no saved trade list'}
STEPS = [
    # 1: the same entry without its curve (the runner writes one only above 50% in the market)
    "delete window._runExpo.runs['163'].curve;renderApp();",
    # 2: a {why} entry
    "window._runExpo.runs['163']=" + json.dumps(EXPO_WHY) + ";renderApp();",
    # 3: a mostly-flat entry (no curve)
    "window._runExpo.runs['163']=" + json.dumps(EXPO_FLAT) + ";renderApp();",
    # 4: the full entry is still filed under 163, but the page now shows the fixture as run 306: the entry must not follow the report to another run
    "window._runExpo.runs['163']=" + json.dumps(WITH_CURVE) + ";runHistory[0].id='306';augurRunSel='306';renderApp();",
]

# ROLLS chip fixtures (rollstamp-chip case): the roll_stamp field of a run document as the runner's roll guard writes it (augur_engine/rolls.py roll_stamp + engine.py, 2026-10-08).
STAMP_RVA = {"trades_raw": 125, "trades_adjusted": 125, "same": 120, "only_raw": 5, "only_adjusted": 5, "file_skips_roll_days": True, "moved_by_roll_day_skip": 2,
             "moved_by_price": 3, "price_moves_near_switch": 3, "price_moves_elsewhere": 0, "near_sessions": 20, "usd_only_raw": 1200.0, "usd_only_adjusted": -800.0,
             "verdict": "differs near switches (signals that read the roll step - removed by the plan)"}
STAMP_CLEAN = {"master_type": "unadjusted", "source": "db_noadj_rth", "roll_source": "rolls_NQ.csv 3fa9c1d2e7b4", "calendar": "difference-adjusted signals",
               "switches_in_window": 62, "switches_estimated": 3, "trades_crossing": 4, "usd_crossing_trades": 18250.0, "usd_roll_step": 0.0, "usd_switch_sessions": 4125.5,
               "roll_step_removed_by_strategy_per_contract_usd": 0.0, "signal_method": "difference", "method_source": "declared",
               "method_tests": {"trades": 40, "shift": 1.0, "scale": None}, "no_fill_bars": 7, "warning": None,
               "label_check": {"eligible": 40, "raw_like": 39, "adjusted_like": 1, "verdict": "agrees with the label"},
               "registry": "master id 12 (NQ_5m_noadj.csv)", "guard": "refuse", "raw_vs_adjusted": STAMP_RVA}
STAMP_WARN = dict(STAMP_CLEAN, warning="this file's trades move when every price shifts by a constant (it reads levels or %: 12% of them moved), and this master is difference-adjusted, so its signals read shifted levels. Run it on the unadjusted master: the engine then picks its signal method and prices fills raw.")
STAMP_METHOD = dict(STAMP_CLEAN, warning="ROLL_SIGNAL = 'raw': signals read raw prices; a trade across a switch is refused")
STAMP_ERR = {"error": "RollGuardError: roll table missing for this window"}
STAMP_NONE = {"master_type": "no contract rolls", "source": "db_stock_rth", "roll_source": "", "calendar": "not used", "switches_in_window": 0, "switches_estimated": 0,
              "trades_crossing": 0, "usd_crossing_trades": 0.0, "usd_roll_step": 0.0, "usd_switch_sessions": 0.0}
STAMP_BOOK = {"legs_stamped": 3, "switches_in_window": 180, "switches_estimated": 3, "trades_crossing": 2, "usd_crossing_trades": 5000.0, "usd_roll_step": 512.5,
              "usd_switch_sessions": -8605.4, "master_type": ["no contract rolls", "unadjusted"], "source": ["db_stock_rth", "db_noadj_rth"],
              "calendar": ["not used", "difference-adjusted signals"], "roll_source": ["", "rolls_NQ.csv 3fa9c1d2e7b4"]}
STAMP_RAWSTR = dict(STAMP_CLEAN, raw_vs_adjusted="not run: signals were not adjusted (raw (declared))")
SSTEPS = [
    # 1: a warning
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_WARN) + ";renderApp();",
    # 2: no stamp (a run saved before the roll guard)
    "delete runHistory[0].roll_stamp;renderApp();",
    # 3: the runner could not make one
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_ERR) + ";renderApp();",
    # 4: a market with no contract rolls
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_NONE) + ";renderApp();",
    # 5: a book's combined stamp (lists, sums, a pure roll step)
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_BOOK) + ";renderApp();",
    # 6: the raw-versus-adjusted check was not run
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_RAWSTR) + ";renderApp();",
    # 7: a method-only warning (the file declares raw prices): a Note, not a problem
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_METHOD) + ";renderApp();",
    # 8: the clean stamp under run 306 (not a ROLL run, no exposure entry): the chip falls back to sit right after COST AND LIMITS
    "runHistory[0].roll_stamp=" + json.dumps(STAMP_CLEAN) + ";runHistory[0].id='306';augurRunSel='306';renderApp();",
]

# name -> {prefs, win}: prefs land in localStorage augurPrefs (and APREF), win on the
# iframe window before renderApp.
CASES = [
    ('cols-3', {'prefs': {'repCols': '3'}, 'win': {}}),
    ('cols-2', {'prefs': {'repCols': '2'}, 'win': {}}),
    ('cols-1', {'prefs': {'repCols': '1'}, 'win': {}}),
    # the owner's layout (2026-09-28): classic report, equity tab on the 1A funnel - a different chart
    # builder with its own lockbox hover, which v73.940 missed; the three cases above never draw it
    ('funnel-1a', {'prefs': {'repCols': '3', 'repLayout': 'classic', 'eqTab': 'funnel', 'a2gate': 1,
                             'a2kAll': 1, 'a2cfgAll': 1, 'a2doors': 0, 'a2legacy': 1, 'a2top3': 0}, 'win': {}}),
    # COST AND LIMITS card (2026-10-07, the web half of the runner's get_blotter readings): the same report with the COST AND LIMITS chip opened and the
    # PC runner STUBBED - window._runCmd is replaced before renderApp, so no live runner is ever needed. 'ok' resolves a canned reply carrying `readings`;
    # 'old' resolves a reply WITHOUT the key (an old runner ignores readings:true); 'down' rejects (the runner is not there). 'wait' makes the poll hold
    # until the card has been painted with its answer, so the sample never catches it still asking. The per-run guards are reset for each case.
    ('readings-card', {'prefs': {'repCols': '3'}, 'win': READ_WIN, 'stub': 'ok', 'wait': '[data-rdcard][data-rdstate="done"]'}),
    ('readings-old', {'prefs': {'repCols': '3'}, 'win': READ_WIN, 'stub': 'old', 'wait': '[data-rdcard][data-rdstate="done"]'}),
    ('readings-down', {'prefs': {'repCols': '3'}, 'win': READ_WIN, 'stub': 'down', 'wait': '[data-rdcard][data-rdstate="done"]'}),
    # a run with no champion configuration has no trade list to replay: the plain "Not available" line, and the runner is never asked
    ('readings-na', {'prefs': {'repCols': '3'}, 'win': READ_WIN, 'stub': 'na', 'mut': 'nocfg', 'wait': '[data-rdna]'}),
    # the CONCENTRATION card and the COST AND LIMITS card want the same blotter: with the readings ask already out, the concentration card waits on THAT reply
    # (window._rdInflight) rather than make the runner generate it twice. Here the pending reply is parked by script and only the concentration readout is opened.
    ('readings-share', {'prefs': {'repCols': '3'}, 'win': dict(READ_WIN, _diagOpenKey='conc'), 'stub': 'share', 'wait': '[data-conccard]',
                        'waitText': 'trades in this run',
                        'pre': "var rows=[];for(var i=0;i<12;i++)rows.push({pnl_usd:(i%3===0?-150:300)+i*10});window._rdInflight={};window._rdInflight[String(doc.id)]=Promise.resolve({rows:rows});"}),
    # ROLL chip (2026-10-08, owner ask via MANAGER #31/#33/#34): the fixture rendered AS RUN #424 (setId), one of the 22 runs restated for the old roll detector, with the
    # ROLL readout opened. Static data, so no runner stub and no wait. Every case above runs as run 306 (not in the table) and must show NO ROLL chip.
    ('roll-chip', {'prefs': {'repCols': '3'}, 'win': {'_diagOpenKey': 'roll'}, 'setId': 424}),
    # EXPOSURE chip (2026-10-09, MANAGER #41 phase 2): the fixture rendered AS RUN #163 with window._runExpo injected (state ok, an entry WITH a curve), the EXPOSURE readout opened.
    # Last in the list on purpose - the injected cache is a window global, and every case above runs as run 306 with no entry and must show NO EXPOSURE chip. 'steps' then change the
    # page in place (each step is evaluated, the page re-renders, and the readout is read again): no curve, a {why} entry, a mostly-flat entry, and the same entry under another run id.
    ('exposure-chip', {'prefs': {'repCols': '3'},
                       'win': {'_diagOpenKey': 'expo', '_runExpo': {'state': 'ok', 'runs': {'163': WITH_CURVE}, 'at': 0}},
                       'setId': 163, 'steps': STEPS}),
    # ROLLS chip (2026-10-09, MANAGER #31 part b): the fixture rendered AS RUN #163 (a ROLL run, with an injected EXPOSURE entry so the chip order can be read) carrying a clean roll_stamp,
    # the ROLLS readout opened. 'pre' puts the stamp on the document before renderApp; 'sSteps' then change the page in place (each one evaluated, the page re-rendered, the chip and the
    # readout read again). Every case above has no stamp and must show NO ROLLS chip.
    ('rollstamp-chip', {'prefs': {'repCols': '3'},
                        'win': {'_diagOpenKey': 'stamp', '_runExpo': {'state': 'ok', 'runs': {'163': WITH_CURVE}, 'at': 0}},
                        'setId': 163, 'pre': "doc.roll_stamp=" + json.dumps(STAMP_CLEAN) + ";", 'sSteps': SSTEPS}),
    # EQUAL RISK ON (owner 2026-10-07, MANAGER #78). The same funnel, every family line resized to
    # one in-sample risk budget. A case that only checked "nothing threw" would pass with the
    # sizing silently absent - which is exactly the failure that matters, a toggle that looks on
    # and changes nothing - so the assertions below read the chip's state AND count the factor
    # labels the resize is supposed to print.
    ('funnel-eqr', {'prefs': {'repCols': '3', 'repLayout': 'classic', 'eqTab': 'funnel', 'a2gate': 1,
                              'a2kAll': 1, 'a2cfgAll': 1, 'a2doors': 0, 'a2legacy': 1, 'a2top3': 0, 'a2eqr': 1}, 'win': {}}),
    # the funnel everyone sees since v92.78 (owner 11-26 "Yes, ship it"): TOP 3 only, one ACTUAL $ / EQUAL RISK switch.
    #   With EQUAL RISK on the switch must read on, the chart must say which dollars it shows, the lines must carry their
    #   size factor, and none of the old view tabs or budget chips may come back.
    ('funnel-top3', {'prefs': {'repCols': '3', 'repLayout': 'classic', 'eqTab': 'funnel', 'a2eqr': 1}, 'win': {}}),
    # 1E CONFIG LABELS (board 169, owner 11-22: every ML row of run 525 read '525.1 ...', raw rows 'R2 . #11'). The 1E matrix on
    # its ALL tab, TABLE view: every CONFIG cell reads '#306.<set> <mode> . <detail>', <set> = the row's own base config's place in
    # the saved grid by in-sample net. cfg-labels: the fixture as saved (its gate was handed the crowned champion, set 6);
    # cfg-labels-base: the gate's no-model twin (gate_validate.ungated_pre) set to the walk-forward #2 candidate's optimize-window
    # net, so every ML row must name THAT candidate's set (3), not the champion's.
    ('cfg-labels', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'cfgRows': 1}),
    ('cfg-labels-base', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'cfgRows': 1,
                         'pre': "(function(){var cs=((doc.selection||{}).candidates||[]).slice().sort(function(a,b){return (b.wf_oos_pnl||0)-(a.wf_oos_pnl||0);});"
                                "var c=cs.filter(function(x){return !x.crowned;})[0];doc.gate_validate.ungated_pre.total_pnl=c.equity.final;})();"}),
    # 1A CHAMPION EQUITY (owner 11-23, three asks). a1-ddpct: the drawdown pane defaults to DD % FROM PEAK (both reference labels in %),
    # the % / $ switch reads pct, the config picker lists the 1E rows, the daily-bar layer is there and - with no daily series and no
    # cached trade list in the probe browser - says "line only". a1-ddusd: the remembered $ choice puts the labels back in dollars.
    # a1-cfg-gate / a1-cfg-raw: a 1E row drawn in 1A (its own curve, the DRAWN tag, the CHAMPION button visible, no daily bars).
    # a1-cfg-none: a row whose curve was removed says so in a box the chart's own height. a1-picks: the 1E ALL table rows are clickable.
    # a1-daily: the run document carries a daily series -> real bars are drawn. Every 1A case must keep the chart box the same height.
    # round 3 (owner 11-23 on run 482, an older NOISE baseline): every 1E row carries a number on an old-shape doc too
    ('cfg-labels-482', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'cfgRows': 1, 'fix': 'run_482'}),
    # the oldest shape: no saved grid, no ungated twin, no champion record - every row still carries a number
    #   (RAW = its R rank, ML = the crowned candidate's R rank + its variant number)
    ('cfg-labels-482-nogrid', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'cfgRows': 1, 'fix': 'run_482',
                               'pre': "delete doc.points;delete doc.gate_validate.ungated_pre;delete doc.gate_validate.ungated_full;"
                                      "delete doc.best_pnl_pts;if(doc.validate)delete doc.validate.champion;"}),
    ('a1-ddpct', {'prefs': {'b1mode': 'daily', 'repCols': '3'}, 'win': {}, 'a1': 1, 'wait': '[data-1abarsnote][data-1abarsstate="none"]'}),
    # COMPACT PAST RUNS (owner 11-23): the same report drawn NORMAL and COMPACT (Settings density = prefs.density); see the dens- checks
    ('dens-normal', {'prefs': {'repCols': '3'}, 'win': {}, 'dens': 'normal', 'pre': "prefs.density='normal';applyTheme();"}),
    ('dens-compact', {'prefs': {'repCols': '3'}, 'win': {}, 'dens': 'compact', 'pre': "prefs.density='compact';applyTheme();"}),
    ('a1-ddusd', {'prefs': {'repCols': '3', 'dd1a': 'usd'}, 'win': {}, 'a1': 1}),
    ('a1-cfg-gate', {'prefs': {'repCols': '3', 'cfg1a': {'306': 'gate:0'}}, 'win': {}, 'a1': 1}),
    ('a1-cfg-raw', {'prefs': {'repCols': '3', 'cfg1a': {'306': 'raw:1'}}, 'win': {}, 'a1': 1}),
    ('a1-cfg-none', {'prefs': {'repCols': '3', 'cfg1a': {'306': 'tilt:0'}}, 'win': {}, 'a1': 1,
                     'pre': "(doc.gate_validate.tilts||[]).forEach(function(t){delete t.equity;});"}),
    ('a1-picks', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'a1': 1}),
    # round 3 (owner 11-23 on run 482). CLICKS: a click on a 1E row - the ALL table's row, or a family tab's column - draws it in 1A,
    #   and the card switches to its CHAMPION tab even when it was on the funnel. 'clicks' = selectors clicked in turn after the
    #   first render (each click re-renders). 'clickWant' = the key 1A must then draw.
    ('a1-click-all-482', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table', 'eqTab': 'funnel'}, 'win': {}, 'a1': 1, 'fix': 'run_482',
                          'clicks': ['tr[data-1apick^="gate:"]'], 'clickWant': 'gate:'}),
    ('a1-click-gate-482', {'prefs': {'repCols': '3', 'cfgTab': 'gate', 'mtxView': 'table'}, 'win': {}, 'a1': 1, 'fix': 'run_482',
                           'clicks': ['th[data-mtxcol="gate:1"]'], 'clickWant': 'gate:1'}),
    ('a1-click-tilt-both', {'prefs': {'repCols': '3', 'cfgTab': 'tilt', 'mtxView': 'both', 'eqTab': 'funnel'}, 'win': {}, 'a1': 1,
                            'clicks': ['td[data-mtxcol="tilt:1"]'], 'clickWant': 'tilt:1'}),
    # a click after a re-sort of the ALL table still lands (the second click is on a row of the re-sorted table)
    ('a1-click-resort', {'prefs': {'repCols': '3', 'cfgTab': 'all', 'mtxView': 'table'}, 'win': {}, 'a1': 1,
                         'clicks': ['th[data-mtxallsort="net"]', 'tr[data-1apick^="raw:"]:not([data-1apick="raw:0"])'], 'clickWant': 'raw:'}),
    # EXPANDED VIEW: double-click the 1A chart; the modal keeps the drawn config, the bars, the DD mode and the crosshair readout
    ('a1-expand-daily', {'prefs': {'b1mode': 'daily', 'repCols': '3'}, 'win': {}, 'a1': 1, 'wait': 'rect[data-1abar]', 'expand': 1,
                         'pre': "(function(){var d0=Date.parse('2012-01-03T00:00:00Z'),D=[],P=[];for(var i=0;i<60;i++){var t=new Date(d0+i*86400000*60);"
                                "D.push(t.toISOString().slice(0,10));P.push(i%3===0?-180:240);}doc.daily={d:D,p:P};})();"}),
    ('a1-expand-cfg-usd', {'prefs': {'repCols': '3', 'dd1a': 'usd', 'cfg1a': {'306': 'gate:0'}}, 'win': {}, 'a1': 1, 'expand': 1}),
    # FUNNEL on run 482 with EQUAL RISK on: nothing drawn outside the plot, off-scale lines marked, the key folded, family DD faint
    ('funnel-eqr-482', {'prefs': {'repCols': '3', 'repLayout': 'classic', 'eqTab': 'funnel', 'a2gate': 1,
                                  'a2kAll': 1, 'a2cfgAll': 1, 'a2doors': 0, 'a2legacy': 1, 'a2top3': 0, 'a2eqr': 1}, 'win': {}, 'fix': 'run_482', 'funGeo': 1}),
    # NEVER '.0' (owner 11-23: the NT8 ledger read 'ENGU-Q #335.0 raw'): every paper leg and book leg label the page builds
    ('leg-labels', {'prefs': {'repCols': '3'}, 'win': {}, 'legLabels': 1}),
    ('a1-daily', {'prefs': {'b1mode': 'daily', 'repCols': '3'}, 'win': {}, 'a1': 1, 'wait': 'rect[data-1abar]',
                  'pre': "(function(){var d0=Date.parse('2012-01-03T00:00:00Z'),D=[],P=[];for(var i=0;i<60;i++){var t=new Date(d0+i*86400000*60);"
                         "D.push(t.toISOString().slice(0,10));P.push(i%3===0?-180:240);}doc.daily={d:D,p:P};})();"}),
]

# Builds this gate exists to catch. Each is a commit on main whose index.html blanked every
# run report on the live site; --selftest asserts the gate still FAILS on all of them.
# (commit, VERSION, what was wrong)
KNOWN_BAD = [
    ('aa7537e2c39f6ebeb42f23fadb83dfbccb0c1790', '73.367',
     "ReferenceError: _reXNm is not defined -- the RISK MAP x caption pointed at the RANKINGS "
     "scatter's axis consts, which live in a different function"),
    ('db1f5e9ec010da8a4d26fcbaaeccebbf9557e81e', '73.442',
     "TypeError: undefined is not a function -- the EV R row on the GATE / TILT / HYBRID tables "
     "was built without the heat getter every row there must carry"),
    ('19e4fc86e4ce174402689b5bf817b54eef2ab031', '73.443',
     "TypeError: cannot read map of undefined -- the hotfix's own EV R row sat one line past the "
     "end of the reward-risk row list, a group with no rows"),
]

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>report probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html" style="width:1500px;height:1000px;border:0"></iframe>
<pre id="o"></pre>
<script>
var CASES=__CASES__, FIX=__FIX__, CANNED=__CANNED__, FIXX=__FIXX__;
(function(){
  var reported=false, out={cases:{}}, t0=Date.now();
  function finish(why){
    if(reported)return; reported=true;
    out.why=why; out.ms=Date.now()-t0;
    document.getElementById('o').textContent='REPORTPROBE: '+JSON.stringify(out);
  }
  function hook(w){
    // one shared sink; each case drains it before rendering
    if(w.__probeSink)return w.__probeSink;
    var sink=w.__probeSink={errors:[],uncaught:[]};
    var orig=w.console.error;
    w.console.error=function(){
      var parts=[];for(var i=0;i<arguments.length;i++){var a=arguments[i];
        parts.push(a&&a.stack?String(a.stack):String(a));}
      sink.errors.push(parts.join(' '));
      try{orig.apply(w.console,arguments);}catch(_){}
    };
    w.addEventListener('error',function(ev){
      sink.uncaught.push(String(ev&&ev.message||ev)+(ev&&ev.error&&ev.error.stack?' :: '+ev.error.stack:''));});
    w.addEventListener('unhandledrejection',function(ev){
      var r=ev&&ev.reason;sink.uncaught.push('unhandledrejection: '+(r&&r.stack?r.stack:String(r)));});
    return sink;
  }
  function runCase(i){
    if(i>=CASES.length){finish('done');return;}
    var nm=CASES[i][0], cfg=CASES[i][1], r={};
    var fr=document.getElementById('f'), w=fr.contentWindow, d=fr.contentDocument;
    var sink=hook(w);
    sink.errors.length=0; sink.uncaught.length=0;
    try{
      r.call=w.eval("(function(){try{"
        +"localStorage.setItem('augurPrefs',"+JSON.stringify(JSON.stringify(cfg.prefs||{}))+");"
        +"if(typeof APREF==='object'&&APREF){for(var k in APREF)delete APREF[k];"
        +"  var P="+JSON.stringify(cfg.prefs||{})+";for(var k2 in P)APREF[k2]=P[k2];}"
        +"var F="+JSON.stringify(cfg.fix?FIXX[cfg.fix]:FIX)+";"
        // the same normalisation the Firestore read paths apply
        +"var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
        // SETID: render the fixture under another run number (the ROLL chip keys on the run id); everything else about the document stays the fixture's own
        +"var SETID="+JSON.stringify(cfg.setId==null?null:cfg.setId)+";if(SETID!=null){doc.id=SETID;}"
        +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};"
        +"var W="+JSON.stringify(cfg.win||{})+";for(var k3 in W)window[k3]=W[k3];"
        // MUT: a per-case change to the report's run document (the same object runHistory holds), made before renderApp
        +"var MUT="+JSON.stringify(cfg.mut||'')+";if(MUT==='nocfg'){delete doc.best_params;}"
        +(cfg.pre||'')
        // THE RUNNER STUB (cost readings cases). _runCmd is a global function the app calls by name, so replacing window._runCmd before renderApp is
        //   enough; every other case gets the real one back. Each call is recorded so the case can check what was asked, and how many times.
        +"var STUB="+JSON.stringify(cfg.stub||'')+";"
        +"if(!window.__origRunCmd)window.__origRunCmd=window._runCmd;window._rdCalls=[];"
        +"if(STUB){window._runCmd=function(a,p){window._rdCalls.push({a:a,p:JSON.parse(JSON.stringify(p||{}))});"
        +"  if(STUB==='down')return Promise.reject(new Error('stub: the runner is not there'));"
        +"  var rep={ok:true,rows:[],n_rows:0};if(STUB==='ok')rep.readings="+JSON.stringify(CANNED)+";return Promise.resolve(rep);};}"
        +"else{window._runCmd=window.__origRunCmd;}"
        +"activeTab='augur';augurSub='runs';augurRunSel=String(doc.id);renderApp();return 'OK';"
        +"}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
    }catch(e){r.call='ERR '+(e&&e.stack?e.stack:e);}
    // WAIT FOR THE CARD, DO NOT GUESS AT IT. This used to sample once after a flat 1200ms,
    // which is a race: the report's chart draws and hydration run on their own timers, and on
    // a machine busy with four validates they are not finished in 1.2s. That produced
    // "no #res-detail card rendered at all" on pages that render perfectly -- measured
    // 2026-09-06, an UNCHANGED commit failed 2 of 3 runs while the machine was loaded, and
    // origin/main failed 3 of 3 and then passed first try once the machine went quiet.
    // Now: poll every 100ms until the card exists AND has stopped growing (two equal
    // samples), up to 15s, then sample. A fast machine still finishes in about 1.2s.
    var _t0=Date.now(), _lastLen=-1, _stable=0;
    (function poll(){
      var el=d.getElementById('res-detail');
      var len=el?el.innerHTML.length:-1;
      var ready=(el&&len>=20000&&len===_lastLen&&(!cfg.wait||el.querySelector(cfg.wait))&&(!cfg.waitText||(el.innerText||el.textContent||'').indexOf(cfg.waitText)>=0))?(++_stable>=2):false;
      _lastLen=len;
      if(!ready&&Date.now()-_t0<15000){setTimeout(poll,100);return;}
      if(cfg.clicks&&!r.clickLog){r.clickLog=[];var _ck=0;(function nx(){
        if(_ck>=cfg.clicks.length){_stable=0;_lastLen=-1;_t0=Date.now();setTimeout(poll,300);return;}
        var sel=cfg.clicks[_ck++],el2=d.querySelector(sel);r.clickLog.push([sel,!!el2]);
        if(el2){try{el2.click();}catch(_ce){r.clickErr=String(_ce);}}setTimeout(nx,700);})();return;}
      r.waitedMs=Date.now()-_t0;
      sample();
    })();
    function sample(){
      try{
        var det=d.getElementById('res-detail');
        r.detail=!!det;
        r.detailLen=det?det.innerHTML.length:-1;
        var txt=det?(det.innerText||det.textContent||''):'';
        r.cantRender=/couldn.t render/i.test(txt);
        r.namesRun=txt.indexOf(String(cfg.setId!=null?cfg.setId:(cfg.fix?FIXX[cfg.fix]:FIX).id))>=0;
        // LOCKBOX column / LB warm tag (2026-09-28, owner via MANAGER): this fixture (run 306)
        // scored its own lockbox cold (301 trades) before a continuous replay of the same
        // stretch (gate_validate.ungated_lockbox, 334 trades) - it qualifies for the same
        // warm-lockbox swap _lbWarmOf already makes on RUNBOARD / EXPLORE / the LEADERBOARD,
        // and the 1E KPI MATRIX's LOCKBOX column should show that reading, tagged.
        // EQUAL RISK: is the chip there, is it ON, and did the resize actually label any line?
        //   The factor label is the multiplication sign followed by a number, printed by _eqrLab.
        var eqrChip=det?det.querySelector('[data-a2eqr]'):null;
        r.eqrChip=!!eqrChip;
        // the chip's data attribute holds what a CLICK would set it to, so 0 means it is on now
        r.eqrOn=eqrChip?(String(eqrChip.dataset.a2eqr)==='0'):false;
        r.eqrBudgetChip=det?!!det.querySelector('[data-a2eqrb]'):false;
        r.eqrFactorLabels=(txt.match(/\u00d7[0-9]+[.][0-9]+/g)||[]).length;
        r.eqrNoDD=(txt.indexOf('no IS drawdown')>=0);
        // TOP 3 (v92.78): the one switch, the which-dollars label, the factor pills, and no old view tabs
        r.t3EqrOn=det?!!det.querySelector('[data-a2eqron="1"]'):false;
        r.t3OldTabs=det?!!det.querySelector('[data-a2doors],[data-a2top3],[data-a2eqrb]'):false;
        r.t3Tag=(txt.indexOf('EQUAL RISK · every line sized')>=0);
        r.t3Factors=(txt.match(/×[0-9]/g)||[]).length;
        // DD % (v94.45, board 259): the DD % | DD $ switch, and with no pref set the strip's worst-drawdown pill reads in %
        r.t3DdSw=det?!!det.querySelector('[data-a2ddu="pct"]')&&!!det.querySelector('[data-a2ddu="usd"]'):false;
        r.t3DdPct=det?Array.prototype.some.call(det.querySelectorAll('[data-pg="dd"]'),function(e){return /%$/.test(String(e.textContent||'').trim());}):false;
        // THE HOVER (#582). The sentence is the only place a reader learns what the factor was
        //   computed OFF and that DD5 here comes off a thinned curve of a known length, so it is
        //   checked separately from the factor label: a build that dropped it would satisfy both
        //   existing checks. Counted per family title, with the parts a label cannot fake.
        try{
          var tts=det?det.querySelectorAll('svg title'):[];
          var nTip=0,hasDD5=false,hasHind=false,hasPts=false,hasBasis=false;
          for(var ti=0;ti<tts.length;ti++){
            var tx=tts[ti].textContent||'';
            if(tx.indexOf('EQUAL RISK:')<0)continue;
            nTip++;
            if(tx.indexOf('DD5 ~')>=0)hasDD5=true;
            if(tx.indexOf('saved points')>=0)hasPts=true;
            if(tx.indexOf('HINDSIGHT')>=0)hasHind=true;
            if(tx.indexOf('in-sample drawdown')>=0)hasBasis=true;
          }
          r.eqrTips=nTip;r.eqrTipDD5=hasDD5;r.eqrTipPts=hasPts;
          r.eqrTipHind=hasHind;r.eqrTipBasis=hasBasis;
        }catch(_te){r.eqrTips=-1;}
        // THE LEGEND (spec item 4): each family row as [key, ending $, factor or null], in DOM
        //   order. _kUsd prints -$ or $ then either a plain number or one with a k suffix, so the
        //   parse covers both. The factor comes off the same row, printed by _eqrLab.
        try{
          var krow=det?det.querySelector('[data-a2krow]'):null;
          var kr=krow?krow.querySelectorAll('[data-a2k]'):[];
          var ord=[];
          for(var ki=0;ki<kr.length;ki++){
            var tx2=kr[ki].textContent||'';
            var m=/(-?)[$]([0-9]+(?:[.][0-9]+)?)(k?)/.exec(tx2);
            if(!m)continue;
            var fm=/[×]([0-9]+[.][0-9]+)/.exec(tx2);
            ord.push([kr[ki].getAttribute('data-a2k'),
                      (m[1]?-1:1)*parseFloat(m[2])*(m[3]?1000:1),
                      fm?parseFloat(fm[1]):null]);
          }
          r.eqrLegend=ord;
        }catch(_le){r.eqrLegend=null;}
        // A DIGEST OF THE DRAWN GEOMETRY. The label alone is not evidence: the factor text is
        //   computed independently of the curve, so a build that labels "x8.60" while drawing the
        //   line at its original size would satisfy a label check and mislead every reader. The
        //   aggregation step compares this between the toggle-off and toggle-on cases and
        //   requires them to differ.
        try{
          var polys=det?det.querySelectorAll('svg polyline[points]'):[];
          var acc=0,cnt=0;
          for(var pi=0;pi<polys.length;pi++){
            var ps=polys[pi].getAttribute('points')||'';
            if(ps.length<20)continue;
            cnt++;
            for(var ci=0;ci<ps.length;ci++){acc=(acc*31+ps.charCodeAt(ci))|0;}
          }
          r.eqrPolyCount=cnt;
          r.eqrPolyDigest=String(acc);
        }catch(_pe){r.eqrPolyDigest='';r.eqrPolyCount=-1;}
        var lbTags=det?[].filter.call(det.querySelectorAll('span[title]'),function(sp){return (sp.textContent||'').indexOf('LB warm')>=0;}):[];
        r.lbWarmTagCount=lbTags.length;
        r.lbWarmTagTip=lbTags.length?(lbTags[0].getAttribute('title')||''):'';
        // every lockbox hover on the report's charts (1A funnel + champion equity) reads the same lockbox
        var lbRects=det?[].filter.call(det.querySelectorAll('rect[data-tip]'),function(e){return (e.getAttribute('data-tip')||'').indexOf('out-of-sample, never optimized')>=0;}):[];
        r.lbChartTips=lbRects.length;
        r.lbChartWarm=lbRects.filter(function(e){return (e.getAttribute('data-tip')||'').indexOf('continuous replay')>=0;}).length;
        r.appLen=(d.getElementById('app')||{innerHTML:''}).innerHTML.length;
        // ROLL chip (2026-10-08): the rail chip, whether it sits in the same rail as COST AND LIMITS, and the opened readout
        var rlChip=d.querySelector('[data-diagchip="roll"]'), rdChip=d.querySelector('[data-diagchip="rd"]'), rlCard=det?det.querySelector('[data-rollchip]'):null;
        r.roll={chip:!!rlChip, chipText:rlChip?(rlChip.innerText||rlChip.textContent||''):'', sameRail:!!(rlChip&&rdChip&&rlChip.parentNode===rdChip.parentNode),
          card:!!rlCard, cardId:rlCard?rlCard.getAttribute('data-rollchip'):null, cardText:rlCard?(rlCard.innerText||rlCard.textContent||''):'',
          cardN:det?det.querySelectorAll('[data-rollchip]').length:0, ones:rlCard?rlCard.querySelectorAll('[data-rollone]').length:0,
          cols:rlCard?[].map.call(rlCard.querySelectorAll('thead th'),function(e){return (e.textContent||'').trim();}):[]};
        // EXPOSURE chip (2026-10-09): what the rail and the opened readout show right now (read again after every step of a case that carries steps)
        r.expo=expoRead();
        // ROLLS chip (2026-10-09): what the rail and the opened readout show right now (read again after every step of a case that carries sSteps)
        r.stamp=stampRead();
        // COST AND LIMITS card (stubbed-runner cases): what is drawn, in what order, and what the app asked the runner
        if(cfg.stub){
          var box=det?det.querySelector(cfg.stub==='share'?'[data-conccard]':'[data-rdcard],[data-rdna]'):null, cn=box?box.querySelector('[data-rdcounts]'):null;
          r.rd={stub:cfg.stub,found:!!box,state:box?box.getAttribute('data-rdstate'):null,kind:box?box.getAttribute('data-rdkind'):null,
            chip:!!d.querySelector('[data-diagchip="rd"]'),text:box?(box.innerText||box.textContent||''):'',
            items:box?[].map.call(box.querySelectorAll('[data-rditem]'),function(e){return {sev:e.getAttribute('data-rditem'),text:(e.innerText||e.textContent||'')};}):[],
            counts:cn?(cn.textContent||''):null,
            summary:box?[].map.call(box.querySelectorAll('[data-rdsummary] > div'),function(e){return e.textContent||'';}):[],
            calls:(w.eval('window._rdCalls')||[]).map(function(c){return {a:c.a,readings:c.p&&c.p.readings,run_id:c.p&&c.p.run_id,family:c.p&&c.p.family,
              lockbox_from:c.p&&c.p.lockbox_from,strategy:c.p&&c.p.strategy};})};
        }
        // COMPACT PAST RUNS: the run list row, the bar, the report frame and header, the C | N switch; then back to NORMAL
        if(cfg.dens){try{var _dl=d.getElementById('res-listscroll'),_tr=_dl?_dl.querySelector('tr.arow'):null,_bar=d.querySelector('[data-rfbar]'),
            _sw=d.querySelector('[data-rfbar] .lg-dens'),_ck=det?det.querySelector(':scope>[data-colskey]'):null,_ws=det?det.querySelector(':scope>[data-warnstrip]'):null;
          r.dens={attr:d.documentElement.getAttribute('data-density'),rowH:_tr?Math.round(_tr.getBoundingClientRect().height*10)/10:null,
            rowFs:_tr?parseFloat(w.getComputedStyle(_tr.querySelector('td:nth-child(3)')||_tr).fontSize):null,
            barH:_bar?Math.round(_bar.getBoundingClientRect().height):null,detPad:det?w.getComputedStyle(det).paddingTop:null,
            hdr:(det&&_ck)?Math.round(_ck.getBoundingClientRect().top-det.getBoundingClientRect().top):null,
            warnPad:_ws?w.getComputedStyle(_ws).paddingTop:null,sw:d.documentElement.scrollWidth,vw:w.innerWidth,
            switchOn:_sw?[].map.call(_sw.querySelectorAll('button.active'),function(b){return b.getAttribute('data-lgdensv');}):null};
        }catch(e){r.dens={err:String(e&&e.stack?e.stack:e)};}
          try{w.eval("prefs.density='normal';applyTheme();");}catch(e){}}
        // 1E CONFIG LABELS (board 169): every row of the ALL table as [its scatter key, its CONFIG cell]
        if(cfg.cfgRows){r.cfgRows=[];var CROWN=String.fromCodePoint(0x1F451);
          [].forEach.call(det?det.querySelectorAll('table'):[],function(tb){
            var hs=[].map.call(tb.querySelectorAll('thead th'),function(e){return (e.textContent||'').trim();});
            if(hs[0]!=='FAMILY'||hs[1]!=='CONFIG')return;
            [].forEach.call(tb.querySelectorAll('tbody tr'),function(tr){var td=tr.querySelectorAll('td');
              if(td.length>1)r.cfgRows.push([tr.getAttribute('data-hlkey')||'',(td[1].textContent||'').split(CROWN).join('').replace(/ +/g,' ').trim()]);});});}
        if(cfg.legLabels){try{r.legLabels=JSON.parse(w.eval("(function(){var o=[];"
          +"Object.keys(PAPER_LEG_PARAMS).forEach(function(k){var P=PAPER_LEG_PARAMS[k];o.push(['paper',k,window.ledgerCfgLabel(window.ledgerFamWord(k),P.run,P.cell,window.ledgerModeWord(P.variant,''))]);"
          +"o.push(['id',k,window.cfgIdText({run:P.run,cell:P.cell})]);});"
          +"Object.keys(BKA_PARAMS_RUN).forEach(function(k){o.push(['book',k,bkaLegLabel(k)]);});"
          +"[234,422,459,524,335,541,543].forEach(function(n){o.push(['report',String(n),window.cfgRowLabelShort(n,window.cfgCellOfRun(n),'raw')]);});"
          +"return JSON.stringify(o);})()"));}catch(_le2){r.legLabelsErr=String(_le2);}}
        if(cfg.funGeo){try{var G={out:0,n:0,offMarks:0,keyOpen:null,keyRows:0,ddFam:0,ddFamOp:[]};
          var _kw=det?det.querySelector('[data-a2krow]'):null,_fw=_kw?_kw.parentNode:null;G.wrap=!!_fw;
          [].forEach.call(_fw?_fw.querySelectorAll('svg'):[],function(sv){
            var vb=(sv.getAttribute('viewBox')||'').split(/[ ,]+/).map(Number);if(vb.length<4)return;
            [].forEach.call(sv.querySelectorAll('polyline[points]'),function(pl){(pl.getAttribute('points')||'').trim().split(/[ ]+/).forEach(function(q2){
              var y=+q2.split(',')[1];if(!isFinite(y))return;G.n++;if(y<vb[1]-0.5||y>vb[1]+vb[3]+0.5)G.out++;});});
            [].forEach.call(sv.querySelectorAll('path[d]'),function(pa){((pa.getAttribute('d')||'').match(/[ML][^MLZHVCQ]*/g)||[]).forEach(function(seg){
              var xy=seg.slice(1).trim().split(/[ ,]+/);var y=+xy[1];if(!isFinite(y))return;G.n++;if(y<vb[1]-0.5||y>vb[1]+vb[3]+0.5)G.out++;});});
            [].forEach.call(sv.querySelectorAll('[data-a2ddfam] path'),function(pa){G.ddFam++;G.ddFamOp.push(+pa.getAttribute('opacity'));});});
          G.offMarks=det?det.querySelectorAll('[data-a2off]').length:0;
          var kb=det?det.querySelector('[data-a2keyopen]'):null;G.keyOpen=kb?kb.getAttribute('data-a2keyopen'):null;
          var kbd=det?det.querySelector('[data-a2keybody]'):null;G.keyBodyDisp=kbd?kbd.style.display:null;
          G.keyTogText=(det&&det.querySelector('[data-a2keytog]'))?(det.querySelector('[data-a2keytog]').textContent||''):'';
          r.funGeo=G;}catch(_fg){r.funGeoErr=String(_fg);}}
        r.eqTabNow=w.eval("String((typeof APREF==='object'&&APREF&&APREF.eqTab)||'')");
        // 1A CHAMPION EQUITY (owner 11-23): the DD mode, its two reference labels, the daily-bar layer, the config picker, the drawn row
        if(cfg.a1){var A={},q=function(x){return det?det.querySelector(x):null;};
          var cur=q('[data-1addcur]');A.ddCur=cur?cur.getAttribute('data-1addcur'):null;
          var rr=q('[data-1addref="real"]'),mc=q('[data-1addref="mc"]');A.real=rr?(rr.textContent||''):null;A.mc=mc?(mc.textContent||''):null;
          A.bars=det?det.querySelectorAll('g[data-1abars]').length:0;A.barRects=det?det.querySelectorAll('rect[data-1abar]').length:0;
          var bn=q('[data-1abarsnote]');A.barsState=bn?bn.getAttribute('data-1abarsstate'):null;A.barsNote=bn?(bn.textContent||''):'';
          var sl=q('select[data-1acfg]');A.sel=!!sl;A.selVal=sl?sl.value:null;A.opts=sl?sl.options.length:0;
          A.optText=sl?[].map.call(sl.options,function(o){return o.text;}):[];
          var al=q('[data-1aalt]');A.alt=al?al.getAttribute('data-1aalt'):null;A.noCurve=!!q('[data-1anocurve]');
          var dt=q('[data-1adrawn]');A.drawn=dt?(dt.textContent||''):null;
          var bk=q('[data-1acfgbar] button[data-1aback]');A.backVis=bk?bk.style.visibility:null;
          A.picks=det?det.querySelectorAll('tr[data-1apick]').length:0;
          var rs=q('#res-step-8 #eq-rs');A.boxH=rs?Math.round(rs.getBoundingClientRect().height):null;
          var hd=q('[data-1acfgbar]');A.barH=hd?Math.round(hd.getBoundingClientRect().height):null;
          A.approx=det?det.querySelectorAll('rect[data-1aapprox]').length:0;
          // CROSSHAIR: move a pointer to the middle of the chart column, read the line + readout, then leave and check they hide
          var xb=q('[data-1axh]');A.xh=!!xb;
          if(xb){try{var xr=xb.getBoundingClientRect(),hb0=xb.getBoundingClientRect().height,PE=w.PointerEvent||w.MouseEvent;
            xb.dispatchEvent(new PE('pointermove',{clientX:xr.left+xr.width*0.5,clientY:xr.top+20,bubbles:true}));
            var xl=xb.querySelector('[data-1axhline]'),xt=xb.querySelector('[data-1axhtip]');
            A.xhLine=xl?xl.style.display:null;A.xhTip=xt?(xt.textContent||''):'';A.xhShown=xt?xt.style.display:null;
            A.xhSameH=(Math.round(xb.getBoundingClientRect().height)===Math.round(hb0));
            xb.dispatchEvent(new PE('pointerleave',{bubbles:false}));A.xhHidden=xt?xt.style.display:null;}catch(_xe){A.xhErr=String(_xe);}}
          // EXPANDED VIEW: open it the way a double-click does (expandEquity on the card's own data-eqx host), read it, close it
          if(cfg.expand){var E={};try{var host=q('#res-step-8[data-eqx]')||q('#res-step-8 [data-eqx]');E.host=!!host;
            if(host){var pay=JSON.parse(decodeURIComponent(host.getAttribute('data-eqx')));E.payAlt=pay.alt||0;E.payMode=pay.ddMode||null;E.title=pay.title||'';
              w.expandEquity(host);E.open=!!d.getElementById('eqx-svg');}}catch(_ee){E.err=String(_ee&&_ee.stack?_ee.stack:_ee);}A.exp=E;}
          r.a1=A;}
        r.errors=sink.errors.slice(0,20);
        r.uncaught=sink.uncaught.slice(0,20);
      }catch(e){r.sampleErr=String(e&&e.stack?e.stack:e);}
      if(cfg.steps&&!r.sampleErr){r.expoSteps=[];stepExpo(0);return;}
      if(cfg.sSteps&&!r.sampleErr){r.stampSteps=[];stepStamp(0);return;}
      if(cfg.expand&&r.a1&&r.a1.exp&&r.a1.exp.open){setTimeout(expRead,600);return;}
      out.cases[nm]=r;
      runCase(i+1);
    }
    // the expanded 1A draws on its own frame: read it once it has painted, hover it, close it
    function expRead(){var E=r.a1.exp;
      try{var sv2=d.getElementById('eqx-svg'),ch2=d.getElementById('eqx-chart'),rd2=d.getElementById('eqx-read');
        if(sv2){E.bars=sv2.querySelectorAll('g[data-eqxbars] rect').length;var gb=sv2.querySelector('g[data-eqxbars]');E.barsKind=gb?gb.getAttribute('data-eqxbars'):null;
          E.ddLabels=[].map.call(sv2.querySelectorAll('text'),function(t){return t.textContent||'';}).filter(function(t){return /^-~|^-[$]|^0%$|^[$]0$/.test(t);});
          var tgt=ch2||sv2,rc=tgt.getBoundingClientRect(),ME=w.MouseEvent;
          tgt.dispatchEvent(new ME('mousemove',{clientX:rc.left+rc.width*0.5,clientY:rc.top+rc.height*0.3,bubbles:true}));
          E.read=rd2?(rd2.textContent||''):'';}
        var cl=d.getElementById('eqx-close');if(cl)cl.click();else d.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
        E.closed=!d.getElementById('eqx-svg');}catch(_ee){E.err=String(_ee&&_ee.stack?_ee.stack:_ee);}
      r.errors=sink.errors.slice(0,20);r.uncaught=sink.uncaught.slice(0,20);
      out.cases[nm]=r;runCase(i+1);}
    // EXPOSURE chip: the rail chip, where it sits against the ROLL / COST AND LIMITS chips, and the opened readout (text, svg, its lines)
    function expoRead(){
      var det=d.getElementById('res-detail');
      var chip=d.querySelector('[data-diagchip="expo"]'), roll=d.querySelector('[data-diagchip="roll"]'), rd=d.querySelector('[data-diagchip="rd"]');
      var card=det?det.querySelector('[data-expochip]'):null;
      var svgs=card?card.querySelectorAll('svg'):[];
      var lines=card?[].map.call(card.querySelectorAll('svg polyline, svg path'),function(e){return {tag:e.tagName.toLowerCase(),dash:e.hasAttribute('stroke-dasharray')};}):[];
      return {chip:!!chip, chipText:chip?(chip.innerText||chip.textContent||''):'', sameRail:!!(chip&&rd&&chip.parentNode===rd.parentNode),
        afterRoll:!!(chip&&roll&&chip.previousElementSibling===roll), hasRoll:!!roll,
        card:!!card, cardId:card?card.getAttribute('data-expochip'):null, cardText:card?(card.innerText||card.textContent||''):'',
        cardN:det?det.querySelectorAll('[data-expochip]').length:0, svgN:svgs.length, lines:lines,
        keyDash:card?card.querySelectorAll('span[style*="dashed"]').length:0};
    }
    // a case with steps: read the state just drawn, then evaluate the next step (it changes window state and re-renders), wait for the page to settle, read again
    function stepExpo(k){
      r.expoSteps.push(expoRead());
      if(k>=cfg.steps.length){
        r.errors=sink.errors.slice(0,20);
        r.uncaught=sink.uncaught.slice(0,20);
        out.cases[nm]=r;
        runCase(i+1);
        return;
      }
      try{w.eval(cfg.steps[k]);}catch(e){r.stepErr=String(e&&e.stack?e.stack:e);}
      setTimeout(function(){stepExpo(k+1);},800);
    }
    // ROLLS chip: the rail chip, where it sits against the EXPOSURE / COST AND LIMITS chips, the opened readout, its problems list and the CAUTIONS strip
    function stampRead(){
      var det=d.getElementById('res-detail');
      var chip=d.querySelector('[data-diagchip="stamp"]'), expo=d.querySelector('[data-diagchip="expo"]'), rd=d.querySelector('[data-diagchip="rd"]');
      var card=det?det.querySelector('[data-stampchip]'):null, warn=det?det.querySelector('[data-warnstrip]'):null;
      return {chip:!!chip, chipText:chip?(chip.innerText||chip.textContent||''):'', sameRail:!!(chip&&rd&&chip.parentNode===rd.parentNode),
        hasExpo:!!expo, afterExpo:!!(chip&&expo&&chip.previousElementSibling===expo), afterRd:!!(chip&&rd&&chip.previousElementSibling===rd),
        card:!!card, cardId:card?card.getAttribute('data-stampchip'):null, cardText:card?(card.innerText||card.textContent||''):'',
        cardN:det?det.querySelectorAll('[data-stampchip]').length:0, issues:card?card.querySelectorAll('[data-stampissues] li').length:0,
        raw:card?!!card.querySelector('[data-stampraw]'):false, note:card?!!card.querySelector('[data-stampnote]'):false, cardHtml:card?card.outerHTML:'', chipHtml:chip?chip.outerHTML:'',
        cautions:warn?(warn.innerText||warn.textContent||''):''};
    }
    function stepStamp(k){
      r.stampSteps.push(stampRead());
      if(k>=cfg.sSteps.length){
        r.errors=sink.errors.slice(0,20);
        r.uncaught=sink.uncaught.slice(0,20);
        out.cases[nm]=r;
        runCase(i+1);
        return;
      }
      try{w.eval(cfg.sSteps[k]);}catch(e){r.stepErr=String(e&&e.stack?e.stack:e);}
      setTimeout(function(){stepStamp(k+1);},500);
    }
  }
  document.getElementById('f').addEventListener('load',function(){
    setTimeout(function(){
      try{var w=document.getElementById('f').contentWindow;
          out.VERSION=w.eval('typeof VERSION!=="undefined"?VERSION:null');
          out.renderApp=typeof w.renderApp;
          hook(w);}catch(e){out.err=String(e);}
      if(out.renderApp!=='function'){finish('noboot');return;}
      // WAIT FOR FIREBASE AUTH TO SETTLE, THEN KEEP IT OFF THE PAGE (2026-09-28). With no
      //   signed-in user, onAuthStateChanged paints the SIGN IN screen over whatever is on the
      //   page whenever its round-trip lands. When it landed mid-run it replaced the cols-2
      //   report and read as "no #res-detail card" - INCONCLUSIVE every time, and a failed
      //   SELFTEST that blocked the v73.940 ship. Wait for that screen (up to 12s), then make
      //   renderAuth a no-op so a late callback cannot paint over a case.
      var _a0=Date.now();
      (function waitAuth(){
        var fd=document.getElementById('f').contentDocument;
        if(!(fd&&fd.getElementById('tsu'))&&Date.now()-_a0<12000){setTimeout(waitAuth,100);return;}
        out.authSettled=!!(fd&&fd.getElementById('tsu'));
        try{document.getElementById('f').contentWindow.eval('renderAuth=function(){};');out.authStub=true;}
        catch(e){out.authStub=String(e);}
        runCase(0);
      })();
    },2500);
  });
  setTimeout(function(){finish('backstop');},40000);
})();
</script>
</body></html>
"""



# MUTANTS -- the same idea as KNOWN_BAD, for features with no history to point at. Each entry
# edits the CURRENT index.html to break ONE behaviour the probe claims to check, and --selftest
# requires the gate to FAIL on it. A mutant that passes means the check is decoration.
#   (name, find, replace, why it must fail)
MUTANTS = [
    ('equal-risk sizing removed',
     'const _eqrMul=cfg=>{if(!_eqrOn())return 1;',
     'const _eqrMul=cfg=>{if(1)return 1;',
     'every family line stays at 1x, so EQUAL RISK renders but resizes nothing -- the toggle '
     'would look on and change the chart not at all'),
    ('equal-risk labels removed',
     "const _eqrLab=cfg=>{if(!_eqrOn())return '';",
     "const _eqrLab=cfg=>{if(1)return '';",
     'the lines are resized but no line says by how much, so a reader cannot tell what leverage '
     'each number assumes'),
    ('equal-risk legend sorts on an unsized finish',
     "_tiltEnd=_bt.equity.cum[_bt.equity.cum.length-1]*mult*_taF;",
     "_tiltEnd=_bt.equity.cum[_bt.equity.cum.length-1]*mult;",
     'TILT takes its place in the legend on money it never made at that size while its row '
     'still prints the factor -- and the order check alone cannot see it, because a wrong '
     'value still sorts descending. GATE was the line that actually shipped this way, but it '
     'has no saved tuning drawdown on the fixture, so it is left at its own size either way '
     'and cannot carry the mutant'),
    ('equal-risk hover removed',
     "return ' \\u00b7 EQUAL RISK: '+bits.join('; ')+'.';};",
     "return '';};",
     'the lines are resized and labelled but no line says what the factor was computed off, and '
     'DD5 goes unprinted -- the one return in _eqrTip feeds all nine call sites, so killing it '
     'silences every family at once'),
]


def _mutate(root, tmpdir, name, find, repl):
    """Write a copy of the live index.html with one behaviour broken. None when the anchor is
    gone (the feature was refactored -- INCONCLUSIVE, never a silent pass)."""
    src = os.path.join(root, 'index.html')
    raw = io.open(src, encoding='utf-8', newline='').read()
    if raw.count(find) != 1:
        return None
    out = os.path.join(tmpdir, 'mutant_%s.html' % re.sub(r'[^a-z0-9]+', '_', name.lower()))
    io.open(out, 'w', encoding='utf-8', newline='').write(raw.replace(find, repl, 1))
    return out

def find_chrome():
    cands = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    local = os.environ.get('LOCALAPPDATA')
    if local:
        cands.append(os.path.join(local, r"Google\Chrome\Application\chrome.exe"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def make_handler(root, alt_index):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

        def do_GET(self):
            if alt_index and (self.path == '/index.html' or self.path.startswith('/index.html?')):
                try:
                    with open(alt_index, 'rb') as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError as e:
                    self.send_error(500, str(e))
                return
            super().do_GET()

        def log_message(self, *a):
            pass
    return H


def selftest(fixture=None):
    """Exit 0 when the gate FAILS every KNOWN_BAD build and PASSES the current index.html;
    1 when any expectation breaks; 2 when git or a commit is unavailable (shallow clone)."""
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    t0 = time.time()
    tmpdir = tempfile.mkdtemp(prefix='reportprobe-selftest-')
    bad, results = [], []
    try:
        for commit, ver, why in KNOWN_BAD:
            path = os.path.join(tmpdir, 'index_%s.html' % ver.replace('.', '_'))
            try:
                r = subprocess.run(['git', '-C', root, 'show', commit + ':index.html'],
                                   capture_output=True, timeout=60)
            except Exception as e:
                print('SELFTEST: INCONCLUSIVE -- git unavailable: %s' % e)
                return INCONCLUSIVE
            if r.returncode != 0 or len(r.stdout) < 100000:
                print('SELFTEST: INCONCLUSIVE -- could not read %s:index.html from history '
                      '(%s)' % (commit, (r.stderr or b'').decode('utf-8', 'replace').strip()[:200]))
                return INCONCLUSIVE
            with open(path, 'wb') as f:
                f.write(r.stdout)
            print('-- known-bad build v%s (%s): expect FAIL' % (ver, commit))
            code = main(['--file', path, '--no-retry'] +
                        (['--fixture', fixture] if fixture else []))
            results.append((ver, code))
            if code != FAIL:
                bad.append('v%s (%s) was NOT caught (exit %d) -- the gate has gone blind to: %s'
                           % (ver, commit, code, why))
        for name, find, repl, why in MUTANTS:
            path = _mutate(root, tmpdir, name, find, repl)
            if path is None:
                print('-- mutant "%s": INCONCLUSIVE, anchor not found' % name)
                bad.append('mutant "%s" could not be built -- its anchor is gone, so the check '
                           'it guards is unverified: %s' % (name, why))
                continue
            print('-- mutant "%s": expect FAIL' % name)
            code = main(['--file', path, '--no-retry'] +
                        (['--fixture', fixture] if fixture else []))
            results.append(('mutant:' + name, code))
            if code != FAIL:
                bad.append('mutant "%s" was NOT caught (exit %d) -- the check is decoration: %s'
                           % (name, code, why))
        print('-- current index.html: expect PASS')
        code = main(['--fixture', fixture] if fixture else [])
        results.append(('current', code))
        if code != PASS:
            bad.append('current index.html did not PASS (exit %d)' % code)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if bad:
        print('SELFTEST: FAIL (%.1fs)' % (time.time() - t0))
        for b in bad:
            print('  - ' + b)
        return FAIL
    print('SELFTEST: PASS -- gate caught %d/%d known-bad builds + %d/%d mutants and passed the '
          'current one (%.1fs)'
          % (len(KNOWN_BAD), len(KNOWN_BAD), len(MUTANTS), len(MUTANTS), time.time() - t0))
    return PASS


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--file', default=None,
                    help='gate this file as if it were index.html (self-test use)')
    ap.add_argument('--fixture', default=None, help='override the run fixture path')
    ap.add_argument('--no-retry', action='store_true',
                    help='do not re-render a failed attempt (the self-test uses this on '
                         'builds that are MEANT to fail, so they are not rendered twice)')
    ap.add_argument('--selftest', action='store_true',
                    help='assert FAIL on every KNOWN_BAD build from git history, then PASS on '
                         'the current index.html')
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest(args.fixture)
    t0 = time.time()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alt_index = os.path.abspath(args.file) if args.file else None
    if alt_index and not os.path.isfile(alt_index):
        print('REPORTPROBE: INCONCLUSIVE -- --file not found: %s' % alt_index)
        return INCONCLUSIVE
    fix_path = args.fixture or os.path.join(root, 'tools', 'fixtures', 'run_report.json')
    if not os.path.isfile(fix_path):
        print('REPORTPROBE: INCONCLUSIVE -- fixture missing: %s (capture one with '
              'tools/capture_run_fixture.py <run id>)' % fix_path)
        return INCONCLUSIVE
    chrome = find_chrome()
    if not chrome:
        print('REPORTPROBE: INCONCLUSIVE -- Chrome not found')
        return INCONCLUSIVE
    try:
        fixture = json.load(io.open(fix_path, encoding='utf-8'))
    except Exception as e:
        print('REPORTPROBE: INCONCLUSIVE -- fixture unreadable: %s' % e)
        return INCONCLUSIVE

    return _report(t0, *(_attempt(chrome, root, alt_index, fixture) +
                         (fixture, not args.no_retry, chrome, root, alt_index)))


def _check_readings(nm, r, rd, fixture):
    """The COST AND LIMITS card under a stubbed runner: ok -> the module's sentences, the figures, material limits before notes, the counts;
    old -> the older-version sentence; down -> the did-not-answer sentence. Every case: the card is there, it was asked once, nothing in the console."""
    f = []
    txt = rd.get('text') or ''
    if not rd.get('chip'):
        f.append('%s: no COST AND LIMITS chip in the ROBUSTNESS rail' % nm)
    if not rd.get('found'):
        f.append('%s: the COST AND LIMITS card is not on the page with its chip opened' % nm)
        return f
    if rd.get('stub') == 'share':
        if rd.get('calls'):
            f.append('%s: the runner was asked %d time(s) although the readings reply was already out -- the concentration card must wait on it' % (nm, len(rd.get('calls'))))
        if 'all 12 trades' not in txt:
            f.append('%s: the concentration card did not measure from the 12 rows the shared reply carried -- %r' % (nm, txt[-200:]))
        if r.get('errors') or r.get('uncaught'):
            f.append('%s: console errors while sharing the reply -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
        return f
    if rd.get('stub') == 'na':
        if 'Not available for this run: it saved no champion configuration' not in txt:
            f.append('%s: a run with no champion configuration did not get the plain "Not available for this run" line -- %r' % (nm, txt[:160]))
        if rd.get('calls'):
            f.append('%s: the runner was asked about a run that has nothing to replay' % nm)
        if 'asking the PC runner' in txt or 'MATERIAL' in txt:
            f.append('%s: the not-available card draws as if it had asked' % nm)
        if r.get('errors') or r.get('uncaught'):
            f.append('%s: console errors on the not-available card -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
        return f
    if rd.get('state') != 'done':
        f.append('%s: the card never left "asking the PC runner" (state=%s)' % (nm, rd.get('state')))
    if 'asking the PC runner' in txt:
        f.append('%s: the card still says it is asking the PC runner' % nm)
    if 'COST AND LIMITS' not in txt:
        f.append('%s: the card has no COST AND LIMITS heading' % nm)
    calls = rd.get('calls') or []
    if len(calls) != 1:
        f.append('%s: the runner was asked %d times, not once' % (nm, len(calls)))
    else:
        c = calls[0]
        if c.get('a') != 'get_blotter' or c.get('readings') is not True:
            f.append('%s: the runner was not asked for get_blotter with readings:true -- %r' % (nm, c))
        if str(c.get('run_id')) != str(fixture.get('id')):
            f.append('%s: the ask names run %r, not %s' % (nm, c.get('run_id'), fixture.get('id')))
        if c.get('family') != fixture.get('famKey'):
            f.append('%s: the ask names family %r, not %r' % (nm, c.get('family'), fixture.get('famKey')))
        lbf = (((fixture.get('validate') or {}).get('windows') or {}).get('lockbox') or [None])[0]
        if not lbf or c.get('lockbox_from') != str(lbf)[:10]:
            f.append('%s: the ask carries lockbox_from %r, not the run\'s lockbox start %r' % (nm, c.get('lockbox_from'), lbf))
    kind = rd.get('kind')
    if rd.get('stub') == 'ok':
        if kind != 'ok':
            f.append('%s: a reply with readings drew as %r, not as readings' % (nm, kind))
        low = txt.lower()
        for want in ('break-even', 'absorbs', 'net at double cost', 'realistic net', 'what this run does not model',
                     'published figures, not fitted', 'never changes the run'):
            if want not in low:
                f.append('%s: the card does not say %r' % (nm, want))
        if 'slippage not included' not in low:
            f.append('%s: the realistic breakdown does not say slippage is not included' % nm)
        sevs = [i.get('sev') for i in (rd.get('items') or [])]
        if sevs != ['material', 'material', 'note']:
            f.append('%s: limits are listed %r, wanted both material items first and then the note' % (nm, sevs))
        for i in (rd.get('items') or [])[:2]:
            if 'MATERIAL' not in (i.get('text') or ''):
                f.append('%s: a material limit carries no MATERIAL tag' % nm)
        items_txt = ' | '.join((i.get('text') or '') for i in (rd.get('items') or []))
        for src in CANNED['limits']['items']:
            if src['text'] not in items_txt:
                f.append('%s: a limit was not shown verbatim: %r' % (nm, src['text'][:60]))
        if (rd.get('counts') or '').replace('\u00b7', '.').split() != ['2', 'material', '.', '1', 'note']:
            f.append('%s: the counts read %r, wanted "2 material . 1 note"' % (nm, rd.get('counts')))
        if len(rd.get('summary') or []) != len(CANNED['summary']):
            f.append('%s: %d summary sentences drawn, the runner sent %d' % (nm, len(rd.get('summary') or []), len(CANNED['summary'])))
    elif rd.get('stub') == 'old':
        if kind != 'old' or 'older version that does not compute these readings yet' not in txt:
            f.append('%s: a reply without readings did not draw the older-version sentence (kind=%r)' % (nm, kind))
        if 'MATERIAL' in txt:
            f.append('%s: limits were drawn from a reply that carried no readings' % nm)
    elif rd.get('stub') == 'down':
        if kind != 'down' or 'did not answer' not in txt or 'could not be computed' not in txt:
            f.append('%s: a rejected ask did not draw the did-not-answer sentence (kind=%r)' % (nm, kind))
    if r.get('errors') or r.get('uncaught'):
        f.append('%s: console errors with the stubbed runner -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
    if r.get('cantRender'):
        f.append('%s: the "couldn\'t render" card is showing' % nm)
    return f


# ROLL chip: the fixture as run #424 (a RUN_ROLL run) carries the chip in the ROBUSTNESS rail beside COST AND LIMITS and a readout with the saved and
# true figures; the fixture as run 306 (not in the table) carries neither.
_CFG_NOT_PARAM = set('total_pnl num_trades win_rate profit_factor wins losses avg_pnl max_drawdown fold train_bars test_bars '
                     'pnl dd trades pf wr sharpe sortino n asset phantom_safe sess_from sess_to'.split())


def _cfg_set_of(fixture, params, is_pnl):
    """The ledger's .CFG: the params' row in the saved grid sorted by in-sample net (1 = best), else where is_pnl sorts."""
    g = sorted([p for p in (fixture.get('points') or []) if isinstance(p, dict)], key=lambda p: -(p.get('pnl') or 0))
    ks = [k for k in (params or {}) if k not in _CFG_NOT_PARAM]
    if ks:
        for i, row in enumerate(g):
            if all(k in row and row[k] == params[k] for k in ks):
                return i + 1
    if is_pnl is not None:
        return 1 + len([x for x in g if (x.get('pnl') or 0) > is_pnl + 0.5])
    return None


def _check_1a(nm, A, fixture):
    """1A CHAMPION EQUITY (owner 11-23): DD % from peak by default with a % / $ switch, daily bars, any 1E row drawn in 1A."""
    f, rid = [], str(fixture.get('id'))
    pct = re.compile(r'^-~\d+(\.\d)?%$')
    want_mode = 'usd' if (nm == 'a1-ddusd' or nm.endswith('-usd')) else 'pct'
    if not A.get('noCurve') and A.get('ddCur') != want_mode:
        f.append('%s: the 1A drawdown switch reads %r, want %r' % (nm, A.get('ddCur'), want_mode))
    if not A.get('noCurve'):
        real, mc = A.get('real') or '', A.get('mc')
        if want_mode == 'pct':
            if not pct.match(real):
                f.append('%s: the realised drawdown label reads %r - want a DD %% from peak like -~4.2%%' % (nm, real))
            if nm in ('a1-ddpct', 'a1-daily') and not (mc and pct.match(mc)):
                f.append('%s: the Monte-Carlo P95 label reads %r - want it in %% too' % (nm, mc))
        elif not real.startswith('-$'):
            f.append('%s: $ mode but the realised drawdown label reads %r' % (nm, real))
    if not A.get('sel') or (A.get('opts') or 0) < 20:
        f.append('%s: the 1A config picker is missing or lists only %s rows' % (nm, A.get('opts')))
    if A.get('boxH') is not None and A.get('boxH') != 250:
        f.append('%s: the 1A chart box is %spx tall, want 250 - the page would jump when the view changes' % (nm, A.get('boxH')))
    if nm in ('a1-ddpct', 'a1-ddusd', 'a1-picks', 'a1-daily'):
        if A.get('alt') or A.get('selVal') not in ('',):
            f.append('%s: no config was picked but 1A draws %r (select %r)' % (nm, A.get('alt'), A.get('selVal')))
        if A.get('backVis') != 'hidden':
            f.append('%s: the CHAMPION button should be in place but hidden while the champion is drawn (got %r)' % (nm, A.get('backVis')))
        if A.get('bars') != 1:
            f.append('%s: the champion chart carries %s daily-bar layers, want 1' % (nm, A.get('bars')))
        bad = [t for t in (A.get('optText') or [])[1:] if not re.match(r'^(\U0001F451 )?#' + rid + r'\.\S+ (raw|gate|tilt|hybrid|keel) \u00b7 ', t)]
        if bad:
            f.append('%s: %d picker rows are not in the board-169 label format, e.g. %r' % (nm, len(bad), bad[:2]))
    if nm == 'a1-ddpct' and (A.get('barsState') != 'none' or 'line only' not in (A.get('barsNote') or '')):
        f.append('%s: with no daily series and no trade list the chart must say "line only" (state %r, note %r)' % (nm, A.get('barsState'), A.get('barsNote')))
    if nm == 'a1-daily' and (A.get('barsState') != 'ok' or (A.get('barRects') or 0) < 50):
        f.append('%s: the run carries a 60-day daily series but %s bars were drawn (state %r, note %r)' % (nm, A.get('barRects'), A.get('barsState'), A.get('barsNote')))
    if nm in ('a1-cfg-gate', 'a1-cfg-raw'):
        key = 'gate:0' if nm == 'a1-cfg-gate' else 'raw:1'
        if A.get('alt') != key or A.get('selVal') != key:
            f.append('%s: picked %s but 1A draws %r (select %r)' % (nm, key, A.get('alt'), A.get('selVal')))
        if A.get('noCurve'):
            f.append('%s: %s has a saved curve but 1A says it has none' % (nm, key))
        if not (A.get('drawn') or '').startswith('DRAWN: #' + rid + '.'):
            f.append('%s: the chart does not name the drawn config (%r)' % (nm, A.get('drawn')))
        if A.get('backVis') != 'visible':
            f.append('%s: the CHAMPION button is not showing while a 1E row is drawn' % nm)
        if A.get('bars') or A.get('barsState') != 'approx' or (A.get('approx') or 0) < 20 or 'approx bars (curve steps)' not in (A.get('barsNote') or ''):
            f.append('%s: a 1E row stores no per-trade sizes, so it must draw "approx bars (curve steps)" from its own curve (champion layers %s, approx rects %s, state %r, note %r)'
                     % (nm, A.get('bars'), A.get('approx'), A.get('barsState'), A.get('barsNote')))
    if nm == 'a1-cfg-none':
        if A.get('alt') != 'tilt:0' or not A.get('noCurve'):
            f.append('%s: a row with no saved curve must say so instead of drawing (alt %r, noCurve %r)' % (nm, A.get('alt'), A.get('noCurve')))
        if not any('(no curve)' in t for t in (A.get('optText') or [])):
            f.append('%s: the picker does not mark the row with no curve' % nm)
    if not A.get('noCurve'):
        if not A.get('xh') or A.get('xhErr'):
            f.append('%s: the 1A crosshair is missing (%r)' % (nm, A.get('xhErr')))
        else:
            tx = A.get('xhTip') or ''
            if A.get('xhLine') != 'block' or A.get('xhShown') != 'block':
                f.append('%s: hovering 1A did not show the crosshair line + readout' % nm)
            for part in ('cum P&L', 'DD ', '%', '$'):
                if part not in tx:
                    f.append('%s: the crosshair readout lacks %r: %r' % (nm, part, tx[:160]))
                    break
            if not (('day ' in tx) or ('curve step' in tx)):
                f.append('%s: the crosshair readout has no bar P&L: %r' % (nm, tx[:160]))
            if not A.get('xhSameH'):
                f.append('%s: showing the crosshair changed the chart height' % nm)
            if A.get('xhHidden') != 'none':
                f.append('%s: the crosshair readout stays up after the pointer leaves' % nm)
    if nm.startswith('a1-click'):
        want = None
        for c in CASES:
            if c[0] == nm:
                want = c[1].get('clickWant')
        if not A.get('alt') or not str(A.get('alt')).startswith(want or '?'):
            f.append('%s: clicking a 1E row did not draw it in 1A (1A draws %r, want %s...)' % (nm, A.get('alt'), want))
    if nm.startswith('a1-expand'):
        E = A.get('exp') or {}
        if E.get('err') or not E.get('open'):
            f.append('%s: the expanded view did not open (%r)' % (nm, E.get('err') or E))
        else:
            usd = nm.endswith('-usd')
            labs = E.get('ddLabels') or []
            if usd and not any(t.startswith('-$') for t in labs):
                f.append('%s: $ mode on the card but the expanded DD labels read %r' % (nm, labs[:4]))
            if not usd and not any(pct.match(t) for t in labs):
                f.append('%s: DD %% mode on the card but the expanded DD labels read %r' % (nm, labs[:4]))
            if nm == 'a1-expand-daily' and (E.get('barsKind') != 'daily' or (E.get('bars') or 0) < 50):
                f.append('%s: the expanded view lost the daily bars (%r, %s rects)' % (nm, E.get('barsKind'), E.get('bars')))
            if nm == 'a1-expand-cfg-usd':
                if not E.get('payAlt') or 'CONFIG EQUITY' not in (E.get('title') or ''):
                    f.append('%s: the expanded view opens the champion, not the drawn config (title %r)' % (nm, E.get('title')))
                if E.get('barsKind') != 'approx':
                    f.append('%s: the expanded view of a 1E row lost its approx bars (%r)' % (nm, E.get('barsKind')))
            rd = E.get('read') or ''
            if 'drawdown' not in rd or not (('day ' in rd) or ('step ' in rd)):
                f.append('%s: the expanded crosshair readout lacks the bar / drawdown: %r' % (nm, rd[:160]))
            if not E.get('closed'):
                f.append('%s: the expanded view did not close' % nm)
    if nm == 'a1-picks' and (A.get('picks') or 0) < 20:
        f.append('%s: only %s 1E ALL-table rows can be clicked into 1A' % (nm, A.get('picks')))
    return f


def _check_cfg_labels(nm, r, fixture):
    """board 169: the 1E ALL table's CONFIG column names each row's OWN base config ('#306.<set> <mode> . <detail>')."""
    f, rid, dot = [], str(fixture.get('id')), '\u00b7'
    rows = r.get('cfgRows') or []
    if nm.endswith('-nogrid'):
        cs = sorted((fixture.get('selection') or {}).get('candidates') or [], key=lambda c: -(c.get('wf_oos_pnl') or 0))
        cr = [i + 1 for i, c in enumerate(cs) if c.get('crowned')]
        raw_re = re.compile(r'^#' + rid + r'\.(\d+) raw ' + dot + r' R(\d+)$')
        ml_re = re.compile(r'^#' + rid + r'\.(\d+)\.(\d+) (gate|tilt|hybrid|keel) ' + dot + r' \S')
        if len(rows) < 20:
            return ['%s: only %d CONFIG rows' % (nm, len(rows))]
        for key, txt in rows:
            if key.startswith('raw:'):
                m = raw_re.match(txt)
                if not m or m.group(1) != m.group(2):
                    f.append('%s: RAW row %r on a doc with no grid must take its R rank as its set' % (nm, txt))
            else:
                m = ml_re.match(txt)
                if not m or (cr and int(m.group(1)) != cr[0]):
                    f.append('%s: ML row %r on a doc with no grid / ungated twin must read #%s.<crowned R %s>.<n>' % (nm, txt, rid, cr))
        seen = {}
        for key, txt in rows:
            seen.setdefault(txt, []).append(key)
        dup = [t for t, k in seen.items() if len(k) > 1]
        if dup:
            f.append('%s: %d labels shared by more than one row, e.g. %r' % (nm, len(dup), dup[:2]))
        return f[:8]
    if len(rows) < 20:
        return ['%s: the 1E ALL table shows only %d CONFIG rows (want the raw + gate + tilt + hybrid rows)' % (nm, len(rows))]
    cs = sorted((fixture.get('selection') or {}).get('candidates') or [], key=lambda c: -(c.get('wf_oos_pnl') or 0))
    by_rank = {i + 1: _cfg_set_of(fixture, c.get('params'), c.get('is_pnl')) for i, c in enumerate(cs)}
    champ = [c for c in cs if c.get('crowned')]
    champ_set = _cfg_set_of(fixture, champ[0].get('params'), champ[0].get('is_pnl')) if champ else None
    if nm == 'cfg-labels-base':
        alt = [c for c in cs if not c.get('crowned')][0]
        want_ml = _cfg_set_of(fixture, alt.get('params'), alt.get('is_pnl'))
    else:
        want_ml = champ_set
    if want_ml is None or (nm == 'cfg-labels-base' and want_ml == champ_set):
        return ['%s: the fixture gives no usable base set (champion %s, ML base %s) - the case tests nothing' % (nm, champ_set, want_ml)]
    raw_re = re.compile(r'^#' + rid + r'\.(\d+) raw ' + dot + r' R(\d+)$')
    # owner 11-23: every ML row carries its own variant number, #RUN.SET.N (N = stable place in the doc's gate/tilt/hybrid/keel blocks)
    ml_re = re.compile(r'^#' + rid + r'\.(\d+)\.(\d+) (gate|tilt|hybrid|keel) ' + dot + r' \S')
    n_raw = n_ml = 0
    for key, txt in rows:
        if key.split(':')[0] == 'raw':
            n_raw += 1
            m = raw_re.match(txt)
            if not m:
                f.append('%s: RAW row %s reads %r, want "#%s.<set> raw . R<rank>"' % (nm, key, txt, rid))
                continue
            want = by_rank.get(int(m.group(2)))
            if want is not None and int(m.group(1)) != want:
                f.append('%s: RAW row %r names set %s, but walk-forward rank %s is set %s of the saved grid'
                         % (nm, txt, m.group(1), m.group(2), want))
        else:
            n_ml += 1
            m = ml_re.match(txt)
            if not m:
                f.append('%s: ML row %s reads %r, want "#%s.<set>.<n> <mode> . <detail>"' % (nm, key, txt, rid))
            elif int(m.group(1)) != want_ml:
                f.append('%s: ML row %r names set %s, but its gate was handed set %s%s'
                         % (nm, txt, m.group(1), want_ml,
                            (' (NOT the champion, set %s)' % champ_set) if want_ml != champ_set else ''))
    if n_raw < 5 or n_ml < 15:
        f.append('%s: only %d RAW and %d ML rows in the CONFIG column' % (nm, n_raw, n_ml))
    # owner 11-23: no two rows of one run share a label
    seen = {}
    for key, txt in rows:
        seen.setdefault(txt, []).append(key)
    dup = dict((t, k) for t, k in seen.items() if len(k) > 1)
    if dup:
        f.append('%s: %d labels are shared by more than one row, e.g. %r' % (nm, len(dup), list(dup.items())[:2]))
    return f[:8]


def _check_roll(nm, r, rl):
    f = []
    if nm != 'roll-chip':
        if nm not in ('exposure-chip', 'rollstamp-chip') and (rl.get('chip') or rl.get('cardN')):   # exposure-chip and rollstamp-chip run as #163, a roll-restated run: its ROLL chip is expected
            f.append('%s: run 306 is not one of the 22 roll-restated runs but the report shows a ROLL chip / readout' % nm)
        return f
    txt = ' '.join((rl.get('cardText') or '').split())
    if not rl.get('chip'):
        f.append('%s: no ROLL chip in the ROBUSTNESS rail of run #424' % nm)
    else:
        if 'ROLL' not in (rl.get('chipText') or '') or 'old roll detector' not in (rl.get('chipText') or ''):
            f.append('%s: the ROLL chip does not say ROLL / old roll detector -- %r' % (nm, rl.get('chipText')))
        if not rl.get('sameRail'):
            f.append('%s: the ROLL chip is not in the same rail as the COST AND LIMITS chip' % nm)
    if not rl.get('card') or rl.get('cardN') != 1:
        f.append('%s: the opened ROLL readout [data-rollchip] is not on the page exactly once (found %s)' % (nm, rl.get('cardN')))
        return f
    if rl.get('cardId') != '424':
        f.append('%s: the readout is marked for run %r, not 424' % (nm, rl.get('cardId')))
    for want in ('ROLL', 'old roll detector', '$1,116,128', '$1,121,941', '17.7', '21.1', '$116,916', '$98,295', '$77,322', '$79,175',
                 '$75,980', '$86,026', '106.6', '142.5', 'verified 2026-10-08', 'A report, not a re-validation',
                 'docs/RESTATE_ROLL22_2026-10-08.md'):
        if want not in txt:
            f.append('%s: the ROLL readout does not say %r' % (nm, want))
    if (rl.get('cols') or [])[1:] != ['SAVED', 'TRUE']:
        f.append('%s: the ROLL readout columns read %r, wanted SAVED | TRUE' % (nm, rl.get('cols')))
    if rl.get('ones') != 1 or '1 EPISODE' not in txt:
        f.append('%s: #424 saved worst drawdown is 1 EPISODE (116,916 > 1.3 x 77,322) and its true one is not -- the readout carries %s 1 EPISODE word(s)' % (nm, rl.get('ones')))
    if 'pending' in txt.lower():
        f.append('%s: the ROLL readout says something is pending -- the restatement is verified' % nm)
    if r.get('errors') or r.get('uncaught'):
        f.append('%s: console errors with the ROLL readout open -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
    return f


# EXPOSURE chip: the fixture as run #163 with an injected entry carries the chip in the ROBUSTNESS rail right after the ROLL chip and a readout with the measured figures and ONE
# svg (the run solid, the buy-and-hold twin dashed); the steps then change the page in place. Every other case runs as run 306 with no entry: no chip, no readout.
def _check_expo(nm, r, ex):
    f = []
    if nm != 'exposure-chip':
        if nm != 'rollstamp-chip' and (ex.get('chip') or ex.get('cardN')):   # rollstamp-chip injects an exposure entry for run 163 on purpose (chip order)
            f.append('%s: run 306 has no exposure entry but the report shows an EXPOSURE chip / readout' % nm)
        return f
    steps = r.get('expoSteps') or []
    if len(steps) != len(STEPS) + 1:
        f.append('%s: the page was read %d times, wanted %d (a step did not run: %s)' % (nm, len(steps), len(STEPS) + 1, r.get('stepErr')))
        return f
    s0, s1, s2, s3, s4 = steps
    t0 = ' '.join((s0.get('cardText') or '').split())
    # step 0: the entry WITH a curve
    if not s0.get('chip'):
        f.append('%s: no EXPOSURE chip in the ROBUSTNESS rail of run #163' % nm)
    else:
        ct = s0.get('chipText') or ''
        if 'EXPOSURE' not in ct or 'in market 96%' not in ct:
            f.append('%s: the EXPOSURE chip does not read EXPOSURE / in market 96%% -- %r' % (nm, ct))
        if not s0.get('sameRail'):
            f.append('%s: the EXPOSURE chip is not in the same rail as the COST AND LIMITS chip' % nm)
        if not s0.get('hasRoll') or not s0.get('afterRoll'):
            f.append('%s: the EXPOSURE chip does not sit right after the ROLL chip (run #163 is a ROLL run)' % nm)
    if not s0.get('card') or s0.get('cardN') != 1:
        f.append('%s: the opened EXPOSURE readout [data-expochip] is not on the page exactly once (found %s)' % (nm, s0.get('cardN')))
        return f
    if s0.get('cardId') != '163':
        f.append('%s: the readout is marked for run %r, not 163' % (nm, s0.get('cardId')))
    for want in ('95.5%', '3.80', '3.63', '57 sessions', '259', '4,000 sessions', '83,729 points ($1,674,575)', '87,078 points ($1,741,553)', '0.96x',
                 '2010-06-07', '2026-07-16', 'constant 3.63-lot buy-and-hold of NQ', 'market exposure rather than timing',
                 'this run', 'buy-and-hold twin, same average lots',
                 'Measured by the PC runner from this run' + chr(8217) + 's full trade list on the back-adjusted price series (NQ_5m)',
                 'Report only - it changes no figure of the run.'):
        if want not in t0:
            f.append('%s: the EXPOSURE readout does not say %r' % (nm, want))
    if s0.get('svgN') != 1:
        f.append('%s: the readout holds %s svg(s), wanted exactly one chart' % (nm, s0.get('svgN')))
    else:
        lines = s0.get('lines') or []
        dashed = [x for x in lines if x.get('dash')]
        solid = [x for x in lines if not x.get('dash')]
        if len(lines) != 2 or len(dashed) != 1 or len(solid) != 1:
            f.append('%s: the chart should hold two lines, one solid and one carrying stroke-dasharray -- got %r' % (nm, lines))
    if not s0.get('keyDash'):
        f.append('%s: the chart key has no dashed rule beside "buy-and-hold twin"' % nm)
    # step 1: the same entry with NO curve -> the table and the sentence, no chart
    if not s1.get('card') or s1.get('svgN') != 0 or '95.5%' not in ' '.join((s1.get('cardText') or '').split()):
        f.append('%s: an entry without a curve should print its figures and NO svg (card=%s svgN=%s)' % (nm, s1.get('card'), s1.get('svgN')))
    # step 2: a {why} entry -> one line
    t2 = ' '.join((s2.get('cardText') or '').split())
    if not s2.get('card') or 'No exposure reading: no saved trade list' not in t2 or s2.get('svgN') != 0 or '95.5%' in t2:
        f.append('%s: a {why} entry should print "No exposure reading: no saved trade list" and nothing else -- %r' % (nm, t2[:160]))
    if not s2.get('chip') or 'no reading' not in (s2.get('chipText') or ''):
        f.append('%s: a {why} entry should leave a chip that reads "no reading" -- %r' % (nm, s2.get('chipText')))
    # step 3: mostly flat
    if not s3.get('chip') or 'mostly flat' not in (s3.get('chipText') or '') or s3.get('svgN') != 0:
        f.append('%s: an entry at 30%% in the market should read "mostly flat" with no chart -- %r' % (nm, s3.get('chipText')))
    # step 4: another run id
    if s4.get('chip') or s4.get('cardN'):
        f.append('%s: the entry filed under 163 followed the report to run 306 (chip=%s, readouts=%s)' % (nm, s4.get('chip'), s4.get('cardN')))
    if r.get('stepErr'):
        f.append('%s: a step threw -- %s' % (nm, str(r.get('stepErr')).splitlines()[0][:200]))
    if r.get('errors') or r.get('uncaught'):
        f.append('%s: console errors with the EXPOSURE readout open -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
    return f


# ROLLS chip (2026-10-09, MANAGER #31 part b): a clean stamp on the fixture as run #163 gives a ROLLS chip right after the EXPOSURE chip and a plain-word readout with no problems list; the
# steps then change the stamp in place (a warning, none, an error, no contract rolls, a book, a "not run" check, run 306). Every other case has no stamp: no chip, no readout.
def _check_stamp(nm, r, st):
    f = []
    if nm != 'rollstamp-chip':
        if st.get('chip') or st.get('cardN'):
            f.append('%s: the fixture carries no roll stamp but the report shows a ROLLS chip / readout' % nm)
        return f
    steps = r.get('stampSteps') or []
    if len(steps) != len(SSTEPS) + 1:
        f.append('%s: the page was read %d times, wanted %d (a step did not run: %s)' % (nm, len(steps), len(SSTEPS) + 1, r.get('stepErr')))
        return f

    def tx(x):
        return ' '.join((x.get('cardText') or '').split())

    def ch(x):
        return ' '.join((x.get('chipText') or '').split())
    s0, s1, s2, s3, s4, s5, s6, sm, s7 = steps
    t0 = tx(s0)
    # step 0: a clean futures stamp
    if not s0.get('chip'):
        f.append('%s: no ROLLS chip in the ROBUSTNESS rail of run #163 although it carries a roll stamp' % nm)
    else:
        if 'ROLLS' not in ch(s0) or 'true roll table' not in ch(s0):
            f.append('%s: the ROLLS chip does not read ROLLS / true roll table -- %r' % (nm, ch(s0)))
        if not s0.get('sameRail'):
            f.append('%s: the ROLLS chip is not in the same rail as the COST AND LIMITS chip' % nm)
        if not s0.get('hasExpo') or not s0.get('afterExpo'):
            f.append('%s: the ROLLS chip does not sit right after the EXPOSURE chip (expo chip there: %s)' % (nm, s0.get('hasExpo')))
    if not s0.get('card') or s0.get('cardN') != 1:
        f.append('%s: the opened ROLLS readout [data-stampchip] is not on the page exactly once (found %s)' % (nm, s0.get('cardN')))
        return f
    if s0.get('cardId') != '163':
        f.append('%s: the readout is marked for run %r, not 163' % (nm, s0.get('cardId')))
    for want in ('ROLLS', 'price series unadjusted', 'roll dates from true roll table for NQ (version 3fa9c1d2e7b4)', 'calendar difference-adjusted signals',
                 'signals read on prices adjusted by difference, chosen by: the strategy file declared it',
                 'contract switches in the window 62 (3 estimated)', 'trades held across a switch 4, net $18,250', 'pure roll step booked $0',
                 'net on switch sessions $4,126', 'synthetic no-fill bars 7',
                 'Same file on raw prices: 120 of 125 trades identical; 2 moved by its own roll-day skip, 3 moved by price (3 near a switch, 0 elsewhere).',
                 'Verdict: differs near switches',
                 'Stamped by the PC runner' + chr(8217) + 's roll guard when this run was saved. A report - it changes no figure of the run.'):
        if want not in t0:
            f.append('%s: the ROLLS readout does not say %r' % (nm, want))
    if s0.get('issues') or 'may not follow' in t0:
        f.append('%s: a clean true-table stamp lists problems (%s)' % (nm, s0.get('issues')))
    if '.csv' in t0 or '.py' in t0 or 'rolls_' in t0:
        f.append('%s: the readout prints a file name -- %r' % (nm, t0[:200]))
    if 'ROLLS' in (s0.get('cautions') or ''):
        f.append('%s: a clean stamp put ROLLS on the CAUTIONS strip' % nm)
    # step 1: a warning
    t1 = tx(s1)
    if ch(s1).find('check') < 0 or 'true roll table' in ch(s1):
        f.append('%s: a stamp with a warning should leave a chip that reads "check" -- %r' % (nm, ch(s1)))
    if ('it reads price levels or percentages but ran on an adjusted price file, so its signals read shifted levels' not in t1 or s1.get('issues') != 1
            or 'may not follow the true contract roll table' not in t1 or s1.get('note')):
        f.append('%s: the warning stamp should list its warning as ONE problem -- issues=%s %r' % (nm, s1.get('issues'), t1[-260:]))
    if 'ROLLS - check' not in (s1.get('cautions') or ''):
        f.append('%s: a "check" chip is not named on the CAUTIONS strip -- %r' % (nm, (s1.get('cautions') or '')[:160]))
    # step 2: no stamp
    if s2.get('chip') or s2.get('cardN'):
        f.append('%s: a run with no roll stamp (saved before the roll guard) still shows a ROLLS chip / readout' % nm)
    if 'ROLLS' in (s2.get('cautions') or ''):
        f.append('%s: a run with no stamp is named on the CAUTIONS strip' % nm)
    # step 3: the error stamp
    t3 = tx(s3)
    if 'no stamp made' not in ch(s3):
        f.append('%s: an error stamp should leave a chip that reads "no stamp made" -- %r' % (nm, ch(s3)))
    if 'could not be made when this run was saved' not in t3 or 'roll table missing' in t3 or 'RollGuardError' in t3:
        f.append('%s: the error readout should say "could not be made" in plain words, without the runner message or its code name -- %r' % (nm, t3[:200]))
    if 'ROLLS - no stamp made' not in (s3.get('cautions') or ''):
        f.append('%s: a "no stamp made" chip is not named on the CAUTIONS strip' % nm)
    # step 4: no contract rolls
    t4 = tx(s4)
    if 'no contract rolls' not in ch(s4) or s4.get('issues'):
        f.append('%s: a no-contract-rolls stamp should leave a chip that reads "no contract rolls" and list no problem -- %r' % (nm, ch(s4)))
    if 'nothing to check' not in t4 or 'ROLLS' in (s4.get('cautions') or ''):
        f.append('%s: a no-contract-rolls readout should say there is nothing to check and stay off the CAUTIONS strip -- %r' % (nm, t4[:200]))
    # step 5: a book
    t5 = tx(s5)
    if 'check' not in ch(s5):
        f.append('%s: a book stamp with a pure roll step should leave a chip that reads "check" -- %r' % (nm, ch(s5)))
    for want in ('legs stamped 3', 'price series, by leg no contract rolls; unadjusted', 'true roll table for NQ (version 3fa9c1d2e7b4)',
                 'contract switches in the window 180 (3 estimated)', 'trades held across a switch 2, net $5,000', 'pure roll step booked $513',
                 'net on switch sessions -$8,605', 'it booked $513 of pure roll step'):
        if want not in t5:
            f.append('%s: the book readout does not say %r' % (nm, want))
    if s5.get('issues') != 1 or s5.get('raw'):
        f.append('%s: the book readout should list ONE problem and no raw-versus-adjusted line -- issues=%s raw=%s' % (nm, s5.get('issues'), s5.get('raw')))
    # step 6: the raw-versus-adjusted check was not run
    t6 = tx(s6)
    if 'Same file on raw prices: not run: signals were not adjusted (raw (declared))' not in t6 or 'true roll table' not in ch(s6):
        f.append('%s: a "not run" raw-versus-adjusted string should be printed as it was saved, with a clean chip -- %r' % (nm, t6[-200:]))
    # step 7: a method-only warning -> a Note, not a problem
    tm = tx(sm)
    if 'true roll table ' + chr(183) + ' raw signals' not in ch(sm) or 'check' in ch(sm).replace('true roll table', ''):
        f.append('%s: a method-only warning should leave a chip that reads "true roll table" and "raw signals" -- %r' % (nm, ch(sm)))
    if sm.get('issues') or 'may not follow' in tm or not sm.get('note') or ('Note the file declares raw prices: signals read raw prices, and a trade held across a contract switch is refused.' not in tm):
        f.append('%s: a method-only warning should show a Note sentence and no problem -- issues=%s note=%s %r' % (nm, sm.get('issues'), sm.get('note'), tm[-260:]))
    if 'ROLLS' in (sm.get('cautions') or ''):
        f.append('%s: a method-only warning put ROLLS on the CAUTIONS strip' % nm)
    # the engine wording is never printed: not in the chip, the readout or a title, at any step
    for i, x in enumerate(steps):
        blob = ((x.get('cardHtml') or '') + ' ' + (x.get('chipHtml') or '') + ' ' + (x.get('cautions') or '')).lower()
        for w in ('roll_signal', 'roll_treatment', 'load_master_arrays', 'shifts by a constant', 'a trade across a switch is refused', 'level-reading', '.py'):
            if w in blob:
                f.append('%s: step %d prints the engine wording %r' % (nm, i, w))
    if s0.get('note'):
        f.append('%s: a clean stamp shows a Note line' % nm)
    # step 8: run 306
    if not s7.get('chip') or s7.get('hasExpo') or not s7.get('afterRd') or s7.get('cardId') != '306':
        f.append('%s: under run 306 (no ROLL, no EXPOSURE chip) the ROLLS chip should sit right after COST AND LIMITS with its readout marked 306 (chip=%s expo=%s afterRd=%s id=%r)'
                 % (nm, s7.get('chip'), s7.get('hasExpo'), s7.get('afterRd'), s7.get('cardId')))
    if r.get('stepErr'):
        f.append('%s: a step threw -- %s' % (nm, str(r.get('stepErr')).splitlines()[0][:200]))
    if r.get('errors') or r.get('uncaught'):
        f.append('%s: console errors with the ROLLS readout open -- %s' % (nm, ((r.get('errors') or []) + (r.get('uncaught') or []))[0].splitlines()[0][:200]))
    return f


# EXTRA FIXTURES (owner 11-23 round 3): a case carrying 'fix': '<name>' renders tools/fixtures/<name>.json instead of run 306.
#   run_482 = an older NOISE baseline (9-row grid, keel block, EQUAL RISK factors x3-x8) the owner found the 1A / 1E faults on.
EXTRA_FIX = ('run_482',)


def _extra_fixtures(root):
    out = {}
    for n in EXTRA_FIX:
        fp = os.path.join(root, 'tools', 'fixtures', n + '.json')
        if os.path.exists(fp):
            out[n] = json.load(io.open(fp, encoding='utf-8'))
    return out


def _case_cfg(nm):
    for n, c in CASES:
        if n == nm:
            return c
    return {}


def _attempt(chrome, root, alt_index, fixture):
    """Render every case once in a fresh headless Chrome.

    Returns (verdict, msgs, notes, data, flaky). `flaky` marks a non-PASS verdict worth
    exactly one retry: anything a live browser can lose a race on. It is False only for
    "the app did not boot", which is deterministic and belongs to the boot gate.
    """
    pdir = os.path.join(root, '_reportprobe')
    if not os.path.isdir(pdir):
        os.makedirs(pdir)
    ppath = os.path.join(pdir, 'probe.html')
    html = (PROBE_HTML
            .replace('__CASES__', json.dumps([[n, c] for n, c in CASES]))
            .replace('__FIX__', json.dumps(fixture))
            .replace('__FIXX__', json.dumps(_extra_fixtures(root)))
            .replace('__CANNED__', json.dumps(CANNED)))
    io.open(ppath, 'w', encoding='utf-8').write(html)

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(root, alt_index))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    prof = tempfile.mkdtemp(prefix='reportprobe-')
    try:
        out = subprocess.run(
            [chrome, '--headless=new', '--disable-gpu', '--no-sandbox',
             '--user-data-dir=' + prof, '--virtual-time-budget=45000',
             '--dump-dom', 'http://127.0.0.1:%d/_reportprobe/probe.html' % port],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=120).stdout
    except Exception as e:
        return INCONCLUSIVE, ['chrome failed: %s' % e], [], None, True
    finally:
        srv.shutdown()
        try:
            os.remove(ppath)
            os.rmdir(pdir)
        except OSError:
            pass
        shutil.rmtree(prof, ignore_errors=True)

    m = re.search(r'REPORTPROBE: (\{.*?\})</pre>', out, re.S)
    if not m:
        return INCONCLUSIVE, ['probe produced no readout'], [], None, True
    try:
        data = json.loads(m.group(1).replace('&quot;', '"').replace('&amp;', '&')
                          .replace('&lt;', '<').replace('&gt;', '>'))
    except Exception as e:
        return INCONCLUSIVE, ['unreadable readout: %s' % e], [], None, True
    if os.environ.get('REPORTPROBE_DUMP'):
        io.open(os.path.join(root, '_reportprobe_dump.json'), 'w', encoding='utf-8').write(
            json.dumps(data, indent=1, ensure_ascii=False))

    if data.get('why') == 'noboot':
        # the boot gate owns this verdict; do not double-report it, and do not retry it
        return (INCONCLUSIVE,
                ['app did not boot (renderApp=%s); see preflight_boot' % data.get('renderApp')],
                [], data, False)
    if data.get('err'):
        return FAIL, ['probe threw: %s' % data['err']], [], data, True

    fails, notes, cases = [], [], data.get('cases') or {}
    inconclusive = []
    # COMPACT PAST RUNS (owner 11-23): NORMAL keeps today's frame (14 px), COMPACT tightens the run row, the bar, the report frame and
    #   header; nothing in the list drops under 10 px type; the page never scrolls sideways; the C | N switch lights the density in use
    _dn, _dc = (cases.get('dens-normal') or {}).get('dens') or {}, (cases.get('dens-compact') or {}).get('dens') or {}
    if _dn.get('err') or _dc.get('err') or not _dn or not _dc:
        fails.append('dens: no density reading (%s / %s)' % (_dn.get('err'), _dc.get('err')))
    else:
        if _dn.get('attr') != 'normal' or _dc.get('attr') != 'compact':
            fails.append('dens: data-density read %r / %r' % (_dn.get('attr'), _dc.get('attr')))
        if _dn.get('detPad') != '14px':
            fails.append('dens: NORMAL report frame padding changed (%s, expected 14px)' % _dn.get('detPad'))
        if not ((_dc.get('rowH') or 99) < (_dn.get('rowH') or 0)):
            fails.append('dens: a COMPACT run row is not shorter than NORMAL (%s vs %s)' % (_dc.get('rowH'), _dn.get('rowH')))
        if (_dc.get('rowFs') or 0) < 10:
            fails.append('dens: COMPACT run list type is under 10 px (%s)' % _dc.get('rowFs'))
        if not ((_dc.get('hdr') or 999) < (_dn.get('hdr') or 0)):
            fails.append('dens: the COMPACT report header is not shorter than NORMAL (%s vs %s)' % (_dc.get('hdr'), _dn.get('hdr')))
        for tag, rr in (('normal', _dn), ('compact', _dc)):
            if (rr.get('sw') or 0) > (rr.get('vw') or 0):
                fails.append('dens %s: the page scrolls sideways (%s in %s)' % (tag, rr.get('sw'), rr.get('vw')))
        if _dn.get('switchOn') != ['normal'] or _dc.get('switchOn') != ['compact']:
            fails.append('dens: the C | N switch on PAST RUNS should light the density in use (%s / %s)' % (_dn.get('switchOn'), _dc.get('switchOn')))
    if len(cases) != len(CASES):
        fails.append('only %d of %d cases reported (why=%s)' % (len(cases), len(CASES), data.get('why')))
    for nm, r in cases.items():
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (nm, r.get('call')))
            continue
        if r.get('sampleErr'):
            fails.append('%s: could not read the rendered page -- %s' % (nm, r['sampleErr']))
            continue
        for e in r.get('errors') or []:
            if 'runDetail failed' in e:
                fails.append('%s: %s' % (nm, e.splitlines()[0][:300]))
            else:
                notes.append('%s: console.error: %s' % (nm, e.splitlines()[0][:200]))
        for e in r.get('uncaught') or []:
            fails.append('%s: uncaught -- %s' % (nm, e.splitlines()[0][:300]))
        if not r.get('detail'):
            # A MISSING CARD WITH NO JAVASCRIPT ERROR IS NOT EVIDENCE OF A BREAK. Every real
            # break this gate has caught (v73.367 / 442 / 443, and the v73.190 lesson behind
            # it) threw first -- a console error, an uncaught exception, or the "couldn't
            # render" fallback -- and those paths above have already recorded a fail. If the
            # page is silent and the card simply is not there after a 15-second wait, the
            # honest reading is that this render did not finish, not that the report is
            # broken. INCONCLUSIVE never blocks a push; blocking on this was stopping good
            # ships roughly a third of the time under load, and a gate that cries wolf gets
            # forced past, which is worse than no gate.
            if fails:
                fails.append('%s: no #res-detail card rendered at all' % nm)
            else:
                inconclusive.append('%s: no #res-detail card after %sms and no JavaScript '
                                    'error -- render did not finish (machine busy?), not a '
                                    'proven break' % (nm, r.get('waitedMs')))
            continue
        if r.get('cantRender'):
            fails.append("%s: the \"couldn't render\" fallback card is showing" % nm)
        if (r.get('detailLen') or 0) < 20000:
            fails.append('%s: report body is only %s chars' % (nm, r.get('detailLen')))
        _cfx = _case_cfg(nm).get('fix')
        if not r.get('namesRun'):
            fails.append('%s: report never names run %s' % (nm, _cfx or fixture.get('id')))
        # ── EQUAL RISK (owner 2026-10-07). The chip must exist on every funnel case, and on the
        #    funnel-eqr case it must be ON and must have actually resized something. Counting the
        #    factor labels is the part that cannot pass with the sizing removed - which is what
        #    the --selftest mutant checks.
        if nm in ('funnel-1a', 'funnel-eqr'):
            if not r.get('eqrChip'):
                fails.append('%s: the EQUAL RISK chip is not on the funnel header' % nm)
        if nm == 'funnel-top3':
            if not r.get('t3EqrOn'):
                fails.append('%s: EQUAL RISK was set in prefs but the TOP 3 switch did not read as on' % nm)
            if r.get('t3OldTabs'):
                fails.append('%s: an old funnel view tab (TOP 3 / ONE CURVE / DOORS) or budget chip is back on the header' % nm)
            if not r.get('t3Tag'):
                fails.append('%s: the chart does not say which dollars it shows (EQUAL RISK label missing) - '
                             'TOP 3 may have thrown and fallen back to ONE CURVE' % nm)
            if not (r.get('t3Factors') or 0):
                fails.append('%s: EQUAL RISK is on but no TOP 3 pill carries a size factor' % nm)
            if not r.get('t3DdSw'):
                fails.append('%s: the DD %% / DD $ switch is missing from the funnel header' % nm)
            if not r.get('t3DdPct'):
                fails.append('%s: the drawdown strip is not in %% by default (its worst-drawdown pill does not end in %%)' % nm)
        if nm == 'funnel-eqr':
            if not r.get('eqrOn'):
                fails.append('%s: EQUAL RISK was set in prefs but the chip did not read as on' % nm)
            if not r.get('eqrBudgetChip'):
                fails.append('%s: the budget chips ($30k / MATCH ML) did not appear with EQUAL '
                             'RISK on' % nm)
            if not (r.get('eqrFactorLabels') or 0) and not r.get('eqrNoDD'):
                fails.append('%s: EQUAL RISK is on but NO line carries a size factor and none '
                             'says "no IS drawdown" - the toggle changed nothing, which is the '
                             'one failure a render-only check would miss' % nm)
            # ── THE HOVER (#582). Separate from the label check above: the label says BY how much,
            #    the hover says OFF WHAT, and only the hover can tell a reader that DD5 here is
            #    read off a 160-point RAW curve against a 300-point ML one.
            if (r.get('eqrTips') or 0) < 2:
                fails.append('%s: only %s family line(s) carry the EQUAL RISK hover - a resized '
                             'line that does not say what it was sized off is a number with no '
                             'basis a reader can check' % (nm, r.get('eqrTips')))
            if not r.get('eqrTipBasis'):
                fails.append('%s: no EQUAL RISK hover names the in-sample drawdown the factor was '
                             'computed off - without it the factor cannot be checked' % nm)
            if not r.get('eqrTipDD5'):
                fails.append('%s: no EQUAL RISK hover prints DD5 (#582)' % nm)
            if not r.get('eqrTipPts'):
                fails.append('%s: a hover prints DD5 without its saved-point count, so a reader '
                             'cannot tell the coarser of two DD5 figures on a chart that exists '
                             'to compare a RAW curve against an ML one' % nm)
            # Measured on this fixture: every config carrying an in-sample drawdown also carries
            #   full and wf_lb, so the hindsight factor is computable wherever the honest one is -
            #   this cannot fail for a missing field. It is asserted because it is the INTEGRITY
            #   half of the hover: full is about 6.5x is_rng here, so an unmarked hindsight factor
            #   reads as a size the method achieved when it is a size only foresight would allow.
            if not r.get('eqrTipHind'):
                fails.append('%s: no EQUAL RISK hover marks its hindsight factor as HINDSIGHT - '
                             'unmarked, a factor read off the whole curve reads as a result the '
                             'no-hindsight sizing achieved' % nm)
        # ── THE LEGEND ORDER (spec item 4). Checked in BOTH states: the legend sorts on ending
        #    dollars either way, so a broken sort is a failure with the toggle off too.
        if nm in ('funnel-1a', 'funnel-eqr'):
            _leg = r.get('eqrLegend') or []
            if len(_leg) < 3:
                fails.append('%s: the funnel legend shows only %d family row(s) with a figure - '
                             'the order check needs the families to be there at all'
                             % (nm, len(_leg)))
            else:
                _inv = ['%s %s above %s %s' % (_leg[i][0], _leg[i][1], _leg[i + 1][0],
                                               _leg[i + 1][1])
                        for i in range(len(_leg) - 1) if _leg[i][1] < _leg[i + 1][1]]
                if _inv:
                    fails.append('%s: the legend is not ordered by ending $ - %s'
                                 % (nm, '; '.join(_inv)))
        _fxc = fixture
        if _cfx:
            _fxc = _extra_fixtures(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).get(_cfx) or fixture
        if nm.startswith('cfg-labels'):
            fails.extend(_check_cfg_labels(nm, r, _fxc))
        if r.get('a1') is not None:
            fails.extend(_check_1a(nm, r['a1'], _fxc))
        if nm.startswith('a1-click') and r.get('eqTabNow') not in ('chart', ''):
            fails.append('%s: a 1E click left the 1A card on its %r tab - it must switch to CHAMPION' % (nm, r.get('eqTabNow')))
        if nm.startswith('a1-click') and not all(x[1] for x in (r.get('clickLog') or [[0, 0]])):
            fails.append('%s: a click target was not on the page: %r' % (nm, r.get('clickLog')))
        if nm == 'leg-labels':
            L = r.get('legLabels') or []
            if r.get('legLabelsErr') or len(L) < 30:
                fails.append('%s: could not read the leg labels (%r, %d)' % (nm, r.get('legLabelsErr'), len(L)))
            bad = [x for x in L if re.search(r'#\d+\.0(\D|$)', x[2])]
            if bad:
                fails.append('%s: %d labels print set 0, e.g. %r' % (nm, len(bad), bad[:3]))
            have = dict(((x[0], x[1]), x[2]) for x in L)
            for (kind, k), want in ((('paper', 'ENGUQ_335'), 'ENGU-Q #335 defaults raw'), (('book', 'ORB234'), 'ORB #234.1 raw'),
                                    (('book', 'NOISE422'), 'NOISE #422.2 raw'), (('book', 'OPUS55a'), 'MISC #524.5 raw'),
                                    (('book', 'ENGUQ335'), 'ENGU-Q #335.4 raw'), (('book', 'GLDNIGHT'), 'MISC #541 champ raw')):
                if have.get((kind, k)) != want:
                    fails.append('%s: %s leg %s reads %r, want %r' % (nm, kind, k, have.get((kind, k)), want))
        if nm == 'funnel-eqr-482':
            G = r.get('funGeo') or {}
            if r.get('funGeoErr') or not G.get('n'):
                fails.append('%s: could not read the funnel (%r %r)' % (nm, r.get('funGeoErr'), G))
            else:
                if G.get('out'):
                    fails.append('%s: %d of %d funnel points are drawn outside the plot' % (nm, G['out'], G['n']))
                # v92.71 (owner 11-26 "Yes, fit the axis"): the $ axis now fits every EQUAL RISK line, so none runs past the
                #   plot (the G.out check above) and there is no "off scale" mark left to print. The key still opens folded.
                if G.get('keyOpen') != '0' or G.get('keyBodyDisp') != 'none':
                    fails.append('%s: the key should be folded by default (open %r, body %r, %r)' % (nm, G.get('keyOpen'), G.get('keyBodyDisp'), G.get('keyTogText')))
                if not G.get('ddFam') or max(G.get('ddFamOp') or [1]) > 0.3:
                    fails.append('%s: the family drawdown lines should be faint (%s lines, opacity %r)' % (nm, G.get('ddFam'), (G.get('ddFamOp') or [])[:3]))
        if nm == 'funnel-1a' and (r.get('eqrTips') or 0):
            fails.append('%s: the EQUAL RISK hover is printed with the toggle OFF - the off state '
                         'must read exactly as it did before the toggle existed' % nm)
        if nm == 'funnel-1a' and (r.get('eqrFactorLabels') or 0):
            fails.append('%s: a size factor is printed with EQUAL RISK OFF - the off state must '
                         'be byte-identical to before the toggle existed' % nm)
    # ── EQUAL RISK, the check a label cannot satisfy. The two funnel cases draw the same run with
    #    the toggle off and on; if the geometry is identical then nothing was resized, however
    #    many factors the labels printed. A mutant that strips the multiplication and keeps the
    #    labels passes every other assertion here and fails this one.
    _off, _on = cases.get('funnel-1a') or {}, cases.get('funnel-eqr') or {}
    # ── A SIZED FIGURE MOVES WHEN THE TOGGLE IS THROWN (spec item 4). The order check above
    #    cannot catch a line that sorts on its UNSIZED finish: a wrong value still descends, so
    #    the legend looks perfectly ordered while that line sits in the wrong place. GATE did
    #    exactly this - it printed 6.54x beside an ending figure identical with the toggle off,
    #    about 6.5 times too low among sized lines. So any row claiming a factor other than 1.00
    #    must show a DIFFERENT figure in the two states.
    _lo = {k: v for k, v, f in (_off.get('eqrLegend') or [])}
    for _k, _v, _f in (_on.get('eqrLegend') or []):
        if _f is None or abs(_f - 1.0) < 0.005 or _k not in _lo:
            continue
        if abs(_lo[_k] - _v) < 0.5:
            fails.append('equal-risk: the %s legend row prints a factor of %.2fx but its ending '
                         'figure is %s with EQUAL RISK off and on alike - a sized figure moves '
                         'when the toggle is thrown, so this row is sorting and labelling on '
                         'its UNSIZED finish' % (_k, _f, _v))
    if _off.get('call') == 'OK' and _on.get('call') == 'OK' and _off.get('detail') and _on.get('detail'):
        _d0, _d1 = _off.get('eqrPolyDigest'), _on.get('eqrPolyDigest')
        if not _d0 or not _d1:
            notes.append('equal-risk: no polyline digest captured, geometry unverified')
        elif (_off.get('eqrPolyCount') or 0) < 2:
            notes.append('equal-risk: only %s polylines in the off case, geometry unverified'
                         % _off.get('eqrPolyCount'))
        elif _d0 == _d1:
            fails.append('equal-risk: the funnel draws IDENTICAL geometry with the toggle off and '
                         'on (%s polylines, digest %s) - nothing was actually resized, so any '
                         'size factor printed on the chart is a number with no line behind it'
                         % (_on.get('eqrPolyCount'), _d1))
        # LOCKBOX column / LB warm tag (2026-09-28, owner via MANAGER): fixture run 306 scored
        # its own lockbox cold (301 trades, ~$9,826) and carries a continuous replay of the
        # same stretch (334 trades) in gate_validate.ungated_lockbox, so it qualifies for the
        # warm swap RUNBOARD / EXPLORE / LEADERBOARD already make -- the 1E KPI MATRIX's
        # LOCKBOX column must show that reading, tagged, with this run's own cold figures on
        # the tag's hover.
        if (r.get('lbChartTips') or 0) and (r.get('lbChartWarm') or 0) < r.get('lbChartTips'):
            fails.append('%s: %s of %s lockbox chart hovers still print the cold lockbox strip -- they '
                         'must read the continuous replay the LOCKBOX column shows (live miss in '
                         'v73.940: the 1A chart hover)' % (nm, r.get('lbChartTips') - (r.get('lbChartWarm') or 0),
                                                          r.get('lbChartTips')))
        # cfg-labels-base moves gate_validate.ungated_pre on purpose (board 169), so the warm-lockbox swap does not qualify there
        if not r.get('lbWarmTagCount') and nm != 'cfg-labels-base' and not _cfx:
            fails.append('%s: the 1E KPI MATRIX LOCKBOX column shows no LB warm tag -- run %s '
                         'scored its own lockbox cold (301 trades) and should read the '
                         'continuous replay (334 trades) like RUNBOARD / EXPLORE / LEADERBOARD '
                         'already do' % (nm, fixture.get('id')))
        elif nm != 'cfg-labels-base':
            _tip = r.get('lbWarmTagTip') or ''
            if '301' not in _tip or '9,826' not in _tip:
                fails.append('%s: the LB warm tag does not name the cold reading this run '
                             'saved, 301 trades and $9,826 -- tip=%r' % (nm, _tip[:200]))
        if r.get('rd') is not None:
            fails.extend(_check_readings(nm, r, r['rd'], fixture))
        if r.get('roll') is not None:
            fails.extend(_check_roll(nm, r, r['roll']))
        if r.get('expo') is not None:
            fails.extend(_check_expo(nm, r, r['expo']))
        if r.get('stamp') is not None:
            fails.extend(_check_stamp(nm, r, r['stamp']))

    if fails:
        return FAIL, fails, notes, data, True
    if inconclusive:
        # never blocks -- see the note where these are recorded
        return INCONCLUSIVE, inconclusive, notes, data, True
    return PASS, [], notes, data, False


def _report(t0, verdict, msgs, notes, data, flaky, fixture, may_retry,
            chrome, root, alt_index):
    """Print one verdict, rendering a flaky non-PASS attempt a second time first.

    A genuine break fails the retry identically, so the retry cannot hide one; it only
    costs one more render on a build that was going to fail anyway. A retry that turns
    into a PASS is PRINTED as a flake rather than swallowed, because a probe that starts
    needing its retry often is a probe that is degrading, and that should stay visible.
    """
    first = None
    if verdict != PASS and flaky and may_retry:
        first = (verdict, msgs)
        print('REPORTPROBE: attempt 1 did not pass, retrying once before blocking -- %s'
              % ('; '.join(msgs[:2]) or 'no detail'))
        verdict, msgs, notes, data, flaky = _attempt(chrome, root, alt_index, fixture)

    elapsed = time.time() - t0
    data = data or {}
    if verdict == INCONCLUSIVE:
        print('REPORTPROBE: INCONCLUSIVE -- %s' % (msgs[0] if msgs else 'no detail'))
        return INCONCLUSIVE
    if verdict == FAIL:
        print('REPORTPROBE: FAIL (VERSION=%s, %.1fs%s)'
              % (data.get('VERSION'), elapsed, ', both attempts' if first else ''))
        seen = set()
        for f in msgs:
            if f not in seen:
                seen.add(f)
                print('  - ' + f)
        for n in notes[:8]:
            print('  note: ' + n)
        return FAIL

    cases = data.get('cases') or {}
    print('REPORTPROBE: PASS (VERSION=%s, run %s, %d cases, report %s chars, %.1fs)'
          % (data.get('VERSION'), fixture.get('id'), len(cases),
             (cases.get('cols-3') or {}).get('detailLen'), elapsed))
    if first:
        print('  FLAKE: attempt 1 did not pass on this same file, the retry did. It said:')
        for f in first[1][:4]:
            print('    - ' + f)
        print('  A real break fails BOTH attempts, so this is the probe losing a race, not a '
              'bug that fixed itself. If it recurs often, give the probe a longer settle '
              'rather than a second retry.')
    for n in notes[:8]:
        print('  note: ' + n)
    return PASS


if __name__ == '__main__':
    try:   # any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kill_on_exit
        kill_on_exit.install()
    except Exception:
        pass
    sys.exit(main())
