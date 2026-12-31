#!/usr/bin/env python3
"""
tools/home_render_probe.py -- render gate for HOME > REAL (the trading log's landing view).

WHY THIS EXISTS
---------------
tools/preflight_boot.py proves index.html BOOTS, and the other render probes prove STUDIES,
PAPER, the run report, COMPARE beta and the importer draw. None of them ever opens HOME, which
is the view the owner lands on every time, on a laptop and on a phone. HOME grew a lot in
v73.96x-v73.97x (SHOULD HAVE TRADED list and form, the paste box, EL's own chart in the trade
panel with pan / zoom, the POINTS block) and every one of those paths could throw behind a green
boot gate.

WHAT IT DOES
------------
Serves the repo over loopback, loads index.html in an iframe exactly as the boot gate does, waits
for the signed-out screen and keeps it off the page, then seeds HOME's globals the way the
Firestore listeners would: seven synthetic trades (six futures MNQ / MES on 1m, 10s, 5m and
"10s, 1m" with ps1.1 point scores - full, partial, all-NA and none - plus one stock trade) and,
per case, zero or two SHOULD HAVE TRADED entries. Nothing touches the network: the trade-bars
reader is fed through its own test hook (window._rtBarsSource) with synthetic packed bars in the
api/trade_bars.py _pack shape, and window._missedRef / colRef are in-memory stubs that only record
writes. requestAnimationFrame is replaced with a 0 ms timer, since a headless page may never run
animation frames.

Every case is its own fresh render (all HOME state reset, then renderApp()). After the 24+ cases and the two interaction runs the
same index.html is loaded three times more: with ?oldboards=1 (a flag that changes nothing any more), for the shared trade panel (PANEL_CASES,
LEDGER unify step 9) and for the width sweep (WIDTH_RUNS, the step 8 follow-up):
  viewport  laptop 1366x768 | phone 375x812        (the iframe IS the viewport)
  theme     glass (the owner's dark theme) | paper (light), via prefs.theme + applyTheme()
  missed    no entries | two (an MNQ entry with a point score, a stock entry)
  ledger    TABLE + SIMPLE | TABLE + FULL | FEED
= 24 cases. Then two interaction runs, one laptop (glass) and one phone (paper).

WHAT IT ASSERTS
---------------
Per case:
  * renderApp returned, and no uncaught exception, unhandled rejection or console.error
  * window._loadError never fired and no LOAD ERROR overlay is on the page
  * #hm-missed exists, with one row per SHOULD HAVE TRADED entry
  * the ledger exists with one row per seeded trade (SIMPLE / FULL table, or the feed)
  * on a phone the page does not scroll sideways (scrollWidth <= clientWidth + 1)
  * LEDGER step 8, the shared trade list frame ([data-lglist-frame="hm"]): exactly one frame, in the right mode
    (list / table), the chips ALL LONG SHORT WINS LOSSES FUTURES STOCKS, the LIST | TABLE toggle with the right half
    pressed, a search box, a count, one day header [data-lgday] per CLOSE day with a signed net that adds up to the
    trades' own P&L (an overnight trade sits under the day it closed), one row per trade, the PASTE row at its top, and on a
    phone five cells per row with the list starting within ONE screen of the top of the board (mistake #12)
  * rows come out newest close first, a deposit sits in its day under BY TRADE, the AI ASSESSMENT is a closed fold, the
    account list is one line on a phone (a list on a laptop), and the SIMPLE table fits its box with no sideways scroll
  * the legacy TRADES and JOURNAL tabs (?oldtabs=1) draw on a phone without scrolling the page sideways (mistake #14)
  * ?oldboards=1 (a second page load) draws the NEW board like the plain page: the shared trade list frame, the page sections in the fixed
    order, the same markup digest as the matching plain case, none of the removed previous board's markers (#hm-sheet, the FEED / TABLE
    button, the old chips, ...) and no LEDGER_OLDBOARDS name left in the page
  * static lint (tools/ledger_removed.py): none of the identifiers the clean-up removed is back in index.html
  * LEDGER step 9: while nothing is open the shared trade panel is not in the page at all (no node, no layer)
Per trade panel case (a third page load: laptop 1366x768 and phone 375x812, glass / paper / MONO, PANEL_CASES):
  * a click on a row of the list opens the shared trade panel ([data-lgpanel="hm"]) with that trade's symbol, side tag and signed net
    (coloured by the lg-up / lg-down token); on a laptop it is a right-hand panel (380-460 px, the full height), on a phone a bottom
    sheet (full width, on the bottom edge, at most 90% of the height so a strip of page is left to tap); its slots come in the fixed
    order head, chart, (IGNORE IN METRICS), numbers, notes, actions; it sits in <body>, outside the page every redraw rebuilds
  * a CLOSED panel is not in the page: after Esc, a tap outside and the close button the page is exactly as wide and tall as
    before the first open and <body> holds the same elements (no leftover node, no reserved column or height)
  * Esc, a tap outside and the close button each close it, a tap inside does not; focus moves into it; a click on a control inside
    a TABLE row (the grade select, the notes box) does not open it; DELETE asks first (a no keeps the panel, a yes deletes, and the
    panel closes once the trade is gone from the list); 600 px is still a bottom sheet and 601 px already a right-hand panel
  * the open trade survives a redraw of the list (a search, then cleared) and a LIST | TABLE switch and never shows another
    trade; a note typed meanwhile is still in its box; a note typed and then closed is saved; opening another trade in the open
    panel switches it and saves the first trade's note
  * the grade and setup selects, IGNORE IN METRICS, the notes box, EDIT / OPEN IN TV / DELETE, the POINTS block and the chart
    (with EXPAND on a laptop only) are in it; in MONO no colour in it carries a hue; no sideways scroll at 375; no console.error
Per width sweep (a fourth page load: the LIST, the SIMPLE table and the FULL table, each resized through WIDTH_SET - 375 480 600 601 700 701 741
800 801 860 901 921 975 1000 1011 1200 1366 1559 px - and drawn again at every width; 601 / 741 / 801 / 921 are the widths just above where a list
cell comes back, 701 / 901 / 1011 just above where a SIMPLE column comes back, 860 / 975 sit in the two bands where the SIMPLE table used to
scroll inside its box):
  * the PAGE never scrolls sideways at any of those widths, in any of the three views (scrollWidth <= clientWidth + 1 and <= the window
    width + 1)
  * LIST rows: TIME, SYMBOL, SIDE, NET and the chart icon (and SIZE above 600 px) always stay; the lowest-priority cells go first as the
    window narrows - POINTS, then STRATEGY, then the board's end slot - and a cell that is gone stays gone at every narrower width; from
    1000 px up nothing is hidden; no row is wider than the frame; every seeded trade still has its row
  * the SIMPLE table fits its box at every one of them; the FULL table (26 columns) scrolls inside its own box, never the page
LEDGER unify step 12 (ONE PAGE FRAME, 2026-10-07), per case and at every width of the sweep:
  * ONE shared page frame ([data-lgframe="hm"]): max width 1320 px and centred in the page; from 1100 px two columns - the accounts list in
    the RIGHT-HAND panel ([data-lgframe-side]) beside the top block (its header level with the hero, left of nothing), the trade list the
    full width under both; under 1100 px one column with the accounts under the calendar, in the same slot
  * the status line ([data-lgstatus="hm"]) directly under the hero numbers, one or two lines tall, carrying the broker syncs and the reconcile
    check (the probe seeds a Webull reconcile), and the hero's top-right chip slot empty (the check left it; only the tilt chips of a case
    with trades closed today may sit there)
  * the chart foot ([data-lgchartfoot="hm"]) directly under the chart, holding the EQUITY | P&L switch (both buttons) and a caption
  * the Filters row at the top of the accounts panel, right under its header, CLOSED to start (body hidden); a click opens it and stores
    el_lg_filters_hm=1, a second click closes it and stores 0; the fold run reloads the page and finds it as it was left
  * REAL's trade list controls (owner 2026-10-11, "make it make sense"), at every case and every width of the sweep: row 1 = the count and ONE
    view group ([data-lgviews="hm"]) with LIST | TABLE and, side by side on the same line, SIMPLE | FULL on the TABLE (never on the LIST) or
    BY TRADE | BY DAY on the LIST; row 2 = every filter (search, ALL LONG SHORT WINS LOSSES, FUTURES STOCKS - no chip anywhere else), on ONE
    line from CTL_ONE_LINE_FROM px; row 3 (#hm-pastebar) = NEW TRADE (on show without a click), the CHART LINK box and ADD DEPOSIT, SCAN
    DUPLICATES, OPEN ALL with the TOOLS toggle (none removed); the three rows top to bottom, none overlapping
LEDGER improvements 1 + 5 (owner order 2026-10-12: REAL's DAILY LOSS BAR and TILT CHIPS), per case:
  * no daily limit set (every case but the loss/ ones): no [data-hmloss] anywhere on the page, no tilt chip, and the hero chip slot empty
  * the loss/ cases set prefs.dailyStop and (all but idle) add three MNQ losses dated TODAY in New York time (-$180 -$150 -$90, sizes 1 2 2, each
    entered 2 minutes after the last exit), dated by the page's own ledgerTodayNY(); every row / day / order / AI summary check counts them:
    - the bar sits inside the status block and reads "Today -$420.00 . 84% of the $500.00 daily limit" at level warn (fill 84%, "near your
      daily limit"), "Today -$420.00 . 105% of the $400.00 daily limit" at level hit (fill 100%, "daily limit hit - stop for today"), and with
      no trade today "Today $0.00 . $500.00 daily limit" at level ok (fill 0, no words, no chip); it stays inside the window on a phone
    - the hero chip slot holds exactly the chips "3 losses in a row", "size up after a loss", "back in 2 min after a loss" (after the warning
      glyph) and nothing but [data-hmtilt] chips
    - with the NinjaTrader account in view the bar and chips read the same; with Webull in view the bar is the idle one and no chip shows
    - MONO (laptop warn, phone hit): the existing hue check passes with the bar and chips on screen
  * Settings > TRADING LOG > DAILY LOSS LIMIT ($) (interaction run, laptop): 750 + SAVE writes prefs.dailyStop and el_prefs.dailyStop, the box
    shows 750 when Settings is reopened, a blank box or 0 + SAVE writes null; prefs and el_prefs are put back afterwards
LEDGER improvements 9 + 12 (owner order 2026-10-12: REAL's MONTHLY GOAL on the chart and TOOLS > IMAGE), per case:
  * no goal set (every case but the goal/ ones): no level ([data-lgref]) on REAL's chart and no month goal words line ([data-hmgoal])
  * the goal/ cases set prefs.monthGoal (500 on a laptop, a phone, MONO and the P&L view, 500000 on a laptop) and add LOSS_TODAY exactly as the
    loss/ cases do, so the current New York month has trades: ONE level, drawn DASHED (a stroke-dasharray, never solid), whose label starts
    "<Mon> goal +" (the month of the New York day the seed dated today's trades with, r['seedDay']) with the goal as $500.00 / $500,000.00, its
    box inside the svg (left edge at 0 or more) and ending left of the price scale; its title names the view (balance / P&L) and, in EQUITY, this
    month's deposits and withdrawals when there are any; the words line under the chart is the ONE [data-hmgoal] inside #hm-goal and reads
    "<Month> goal: <this month's net> of <goal> . N%"; a 500 goal is a real level AT the right value - its height, read back into dollars on the
    price scale ([data-lgtick] labels), is where the curve stood before the month began plus the goal (plus, in EQUITY, this month's deposits),
    worked out here from the fixture (_goal_level_want), within GOAL_VALUE_TOL_PX; a 500000 one would squeeze the curve flat so it is pinned to the
    top edge (y1 <= GOAL_PIN_Y_MAX) and its label ends "above the chart"; MONO: the existing hue scan covers the level's stroke
  * goal/laptop/glass is read once more after its sample, seeded with a GOAL_DEP_NOW deposit dated today (no other check sees it): the level's
    title names "deposits and withdrawals, +$1,000.00" and the level sits where _goal_level_want puts it with that deposit
  * goal/laptop/account (paper) is read once more after its sample with ONE account in view (activeBroker = GOAL_ACCT, NinjaTrader: the account
    of every October trade and of LOSS_TODAY) and a GOAL_DEP_NOW deposit dated today on ANOTHER account (GOAL_ACCT_DEP_BROKER, Webull; again no
    other check sees it): that deposit is out of view, so the level sits where _goal_level_want puts it for NinjaTrader alone (its own trades and
    events), its title names no deposits and the words line is this month's NinjaTrader net. Every seed sets activeBroker (and el_active_broker)
    from the case's 'broker', so every other case and run draws all accounts
  * TOOLS > IMAGE (interaction runs, laptop AND phone - on a phone IMAGE sits behind the TOOLS toggle -, step 18; URL.createObjectURL, an anchor's
    click and alert stubbed): a click on IMAGE hands over ONE PNG Blob (image/png, over IMAGE_MIN_BYTES) under ONE download name
    edgelog_real_<range>_<YYYY-MM-DD>.png, nothing alerts, and the picture is not blank: decoded in the page and drawn at 250 x 138, at least
    IMAGE_MIN_INK of its pixels differ from the top-left (background) one. The chart is in it too, not just the words: the page's _hmBoardSvg(),
    called in the same step, holds ONE nested <svg> IMAGE_CHART_W (928) wide - the chart redrawn at the picture's width, never copied at its
    on-screen width (about 343 px on a phone, which the picture would blow up) - holding the curve (a <polyline>); the decoded picture is that
    markup at twice its size; and inside the chart band (the nested svg's y to y + height, as rows of the decoded picture, read at 500 px
    across) at least IMAGE_CHART_MIN_INK of the pixels differ from the background
LEDGER unify step 11 (REAL: one page order, own sections as closed folds, one set of breakpoints), per case:
  * the page sections come in the FIXED order top to bottom (SECTION_ORDER: hero, range pills, equity chart, stats strip, More stats, calendar,
    accounts, trade list, then the own folds SHOULD HAVE TRADED, DEPOSITS, AI ASSESSMENT, JOURNAL) at every width of every case and of the
    width sweep, each one drawn with a height, all inside the board
  * every own fold ([data-hmfold]) starts CLOSED (no body in the page), carries a non-empty ONE-LINE summary (one line tall, no stray markup, the
    number or state it should show for the seeded data), opens on a click and shows its content (the setups and the + ADD button,
    the deposit chips, the AI read, the journal form and entry), and closes again; the phone account line has its summary too
  * on a 375 px phone the trade list starts no lower than the previous build (PHONE_LIST_TOP_MAX) and within one screen
  * the board's own media rules (every @media whose selector names .hm- or #hm- and matches something on the page) use only the house widths
    (HOUSE_WIDTHS: 600 phone, 740 / 800 / 920 list cells, 1100 rail) and the scan has to see some of them (a blind scan fails)
  * MONO (laptop and phone, every fold open): no colour on the board has a hue
  * no marker of the removed previous board (OLD_MARKS: #hm-sheet, .hm-backdrop, the FEED / TABLE button ...) is in the page, in any case
Per fold run (a fifth page load, FOLD_RUNS): every own fold is opened with a click, the page is RELOADED and the same folds are open without a
click; they are closed with a click, the page is reloaded again and they are closed (open / closed remembered per browser in localStorage)
PASTE ROW (owner 2026-10-10: the TradingView snapshot-link box is always on show at the top of REAL's trade list - it is no fold and no page
section any more), per case and at every width of the sweep, read BEFORE any click:
  * exactly one #hm-paste-chart, inside the trade list frame and inside no fold, drawn (at least 120 px wide), enabled and not covered (scrolled
    into view, the point in its middle is the box), right under the list toolbar (0 to PASTE_BELOW_BAR_MAX px), above the first day header and
    the first trade row, inside the window (nothing sideways) and one slim line; on a laptop the muted line beside it says where the next link goes
SETUP . TF . CHART (owner 2026-10-10: "time frame, setup selector, and chart selector in one spot"), in the width page load, the SIMPLE table at
KIT_WIDTHS: the setup select, the TF button and the chart link box of a seeded trade are drawn in one cell, inside the box, side by side (one line,
left to right) at 1400 and 768 px; nothing scrolls sideways (page or box, 375 px included); the TF button opens its picker and not the trade
panel; the chart box reads "paste link" and is editable; a paste into it saves the link on that trade with no Enter and a saved tick shows on the
row; a paste of something that is not a link writes nothing and shows the PASTE box's own message.
FULL rows show NET (owner 2026-10-10): in the interaction run's FULL table the money cell of a trade with fees reads its net, the gross figure is
in no visible cell of the row (only in the cell's title) and there is no GROSS column.
Per interaction run (the PASTE row): typed text + Enter, and a paste event (no Enter), each file at once and the note shows right under the box
(0 to PASTE_MSG_GAP_MAX px), above the first trade row and inside no fold; hmFileChartLink(PASTE_URL) asks FILE ON / HOLD / SHOULD HAVE TRADED
right under the box and writes nothing; HOLD keeps the link on this device (the held line with "drop it" shows under the box, drop it clears it);
FILE ON saves the link on that trade and UNDO, under the box, takes it off again; SHOULD HAVE TRADED opens the form with the link filled in
Per interaction run:
  * a futures trade's panel opens, its chart body ends up holding an <svg> and the info line
    is filled in (the chart really drew), and the POINTS block shows the trade's score
  * the chart's - (zoom out) and DAY buttons redraw it without an error
  * a SHOULD HAVE TRADED panel opens with its symbol, POINTS block and chart
  * + ADD opens the form, SAVE with the fields empty shows a message and writes nothing
  * hmFileChartLink(<a TradingView link>) shows the paste question under the PASTE row with FILE ON, HOLD and
    SHOULD HAVE TRADED; each answers it (see PASTE ROW above), and SHOULD HAVE TRADED opens the form with the link filled in
  * nothing was written to the trades or missed_trades stubs
  * the shared frame: each chip lists the right trades (a $0 trade is neither a WINS nor a LOSSES row), the search
    box filters and keeps the cursor, LIST | TABLE is remembered, BY DAY shows one row per day, SIMPLE | FULL
    switches the table; a grade and a note edited in the TABLE reach the database stubs and every row keeps its
    EDIT (opens the edit window) and DELETE cells; the ANALYTICS calendar
    jump (gotoTradesByDate) opens the LEDGER table on that day and flashes its rows; the LEDGER calendar day tap
    flashes that day's header in the list and in the table; a TABLE header menu still sorts (no day headers once
    sorted by NET); the trade panel keeps EDIT / SNAPSHOT / OPEN IN TV / DELETE and edits the grade and the setup;
    the AI ASSESSMENT fold opens and fills
  * keeps-checklist audit (steps 12-15 of the interaction run, 2026-10-07):
    - the EQUITY | P&L switch under the chart: both halves are there, a click on P&L sets the chart (and its caption) to P&L, EQUITY switches it back
    - the FULL table's ACCT and ACCT% columns hold the running account balance after each trade, to the cent (deposits and withdrawals in it, the
      first trade on a $0 balance, and again with the NinjaTrader account in view); the trade panel's ACCT BALANCE / ACCT % rows equal the table cells
    - the TF picker (a button on every FULL row, a click opens the picker with the trade's timeframes ticked and not the trade panel) and the TAGS
      editor (on every FULL row, and in the trade panel); both pickers open and list the probe's one custom tag
    - the toolbar buttons do their job (stubbed alert / prompt / open): ADD DEPOSIT asks date, amount and note and the new row shows, SCAN
      DUPLICATES says so when there is none and draws its window when there is a pair, OPEN ALL opens one window per chart link in the view (all
      trades, SHORT only, STOCKS only = the "No chart links" alert)
    - the ledger holds a deposit AND a withdrawal (LEDGER_EVENTS): the withdrawal row sits under its day in the list as -$250.00, and the
      DEPOSITS fold shows it as a negative chip; the fold summary, chip count and row count are derived from the fixture

Exit codes match preflight_boot.py: 0 PASS, 1 FAIL, 2 INCONCLUSIVE (never blocks). A non-PASS
attempt is rendered once more before it blocks (as in report_render_probe.py); a retry that
passes is printed as a FLAKE line. --no-retry turns that off.

Usage:
  python tools/home_render_probe.py                # gates this repo's index.html
  python tools/home_render_probe.py --file X.html  # gates X as if it were index.html
  python tools/home_render_probe.py --selftest     # builds deliberately broken copies of the
                                                   # current index.html (MUTANTS below), asserts
                                                   # FAIL on each, then PASS on the real file
  python tools/home_render_probe.py --selftest --only NAME[,NAME...]
                                                   # just those mutants (an unknown name is an error),
                                                   # one "caught / NOT caught" line each; the real-file
                                                   # run is left out. Newest mutants: image-no-chart,
                                                   # goal-level-all-accounts, image-chart-screen-copy,
                                                   # image-blank, goal-level-no-base,
                                                   # goal-level-half, goal-level-no-deposits, goal-level-solid,
                                                   # goal-words-rewrapped, goal-line-gone, goal-never-pins,
                                                   # image-button-dead, lossbar-gone, lossbar-never-warns,
                                                   # tilt-streak-gone, tilt-sizeup-gone, tilt-quick-gone, daily-stop-not-saved,
                                                   # lossbar-mono-hue, tilt-mono-hue, viewer-volume-gone,
                                                   # viewer-points-open, viewer-chart-squashed, viewer-wider-than-phone, mode-toggle-dead,
                                                   # acct-col-blank, panel-acct-off-by-one, tf-picker-gone,
                                                   # panel-tags-gone, add-deposit-dead, scan-dupes-dead,
                                                   # open-all-dead, withdrawal-unsigned, withdrawal-chip-unsigned

Stdlib only, plus a subprocess call to local Chrome.
"""
import argparse
import calendar
import http.server
import io
import json
import os
import random
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_parts  # noqa: E402
from ledger_daily_check import DAILY_CHECK_JS, judge_daily, summary as daily_summary  # noqa: E402 (owner 11-21)

PASS, FAIL, INCONCLUSIVE = 0, 1, 2

VIEWPORTS = {'laptop': [1366, 768], 'phone': [375, 812], 'narrow': [1000, 768], 'edge600': [600, 800], 'edge601': [601, 800]}
THEMES = ['glass', 'paper']
LEDGERS = [('simple', 'table', 'simple'), ('full', 'table', 'full'), ('feed', 'feed', 'simple')]

LEDGER_RANGES = ['TODAY', '1W', '1M', '3M', 'YTD', 'ALL']    # the shared range pills (LEDGER unify step 4)
CASES = []
for _vp in ('laptop', 'phone'):
    for _th in THEMES:
        for _mi in (0, 2):
            for _nm, _view, _led in LEDGERS:
                CASES.append(['%s/%s/missed%d/%s' % (_vp, _th, _mi, _nm),
                              {'vp': _vp, 'theme': _th, 'missed': _mi, 'view': _view, 'ledger': _led}])

# MONO: no colour on the board may carry a hue (the own folds are opened for it)
for _vp in ('laptop', 'phone'):
    CASES.append(['%s/mono/missed2/feed' % _vp, {'vp': _vp, 'theme': 'mono', 'missed': 2, 'view': 'feed', 'ledger': 'simple'}])
# LEDGER improvements 1 + 5 (owner order 10-12): REAL's DAILY LOSS BAR (under the status line, drawn only while prefs.dailyStop is set) and the
# TILT CHIPS (hero chip slot, from the trades in view that were entered AND closed today). A case with a 'stop' sets prefs.dailyStop; a case with
# 'today' adds the three losses of LOSS_TODAY to the fixture, dated with the page's own ledgerTodayNY() (so a run near midnight cannot split them
# from the board's idea of today) - the seed records that day (window.__probeSeedDay, read back as r['seedDay']) and the judge counts the extra
# trades, dated with it, in every row / day / order check.
# Three NinjaTrader MNQ losses (sizes 1, 2, 2), each entered 2 minutes after the last exit: all three tilt signs show, and -$420.00 of a $500.00
# limit is 84% (warn, from 80%) while of a $400.00 limit it is 105% (hit, from 100%). 'loss' names the expected bar in LOSS_WANT.
def _loss_trade(i, t_in, t_out, size, pnl, mins):
    entry = 20000.0
    return {'id': 'probe_loss%d' % i, 'symbol': 'MNQ', 'type': 'LONG', 'entryTime': t_in, 'exitTime': t_out, 'timeframe': '1m',
            'entry': entry, 'exit': entry + pnl / (size * 2), 'size': size, 'grossPnl': pnl, 'fees': 0.0, 'pnl': pnl, 'setup': 'CBU',
            'grade': 'B', 'broker': 'NinjaTrader', 'account': 'probe', 'notes': '', 'tags': [], 'source': 'probe', 'durationMins': mins}


LOSS_TODAY = [_loss_trade(1, '09:35:00', '09:40:00', 1, -180.0, 5), _loss_trade(2, '09:42:00', '09:50:00', 2, -150.0, 8),
              _loss_trade(3, '09:52:00', '09:58:00', 2, -90.0, 6)]
LOSS_WANT = {
    # LEDGER UI r2 step 16 (item 26): 'Today -$420.00 . 84% of $500.00 limit', words 'near limit' / 'LIMIT HIT'
    'warn': {'text': 'Today -$420.00 · 84% of $500.00 limit', 'level': 'warn', 'fill': 84.0, 'words': 'near limit'},
    'hit': {'text': 'Today -$420.00 · 105% of $400.00 limit', 'level': 'hit', 'fill': 100.0,      # the fill stops at 100%
            'words': 'LIMIT HIT'},
    'idle': {'text': 'Today $0.00 · $500.00 limit', 'level': 'ok', 'fill': 0.0, 'words': ''},       # a limit, nothing traded today
}
LOSS_CHIPS = [['streak', '3 losses in a row'], ['sizeup', 'size up after a loss'], ['quick', 'back in 2 min after a loss']]
AI_SUMMARY = {False: (9, 71), True: (9 + len(LOSS_TODAY), 50)}     # the AI ASSESSMENT fold's "last N trades - W% won" without / with LOSS_TODAY
for _vp, _view in (('laptop', 'table'), ('phone', 'feed')):
    for _sfx, _stop, _today in (('warn', 500, True), ('hit', 400, True), ('idle', 500, False)):
        CASES.append(['loss/%s/glass/%s' % (_vp, _sfx),
                      {'vp': _vp, 'theme': 'glass', 'missed': 0, 'view': _view, 'ledger': 'simple', 'stop': _stop,
                       'today': LOSS_TODAY if _today else [], 'loss': _sfx}])
# MONO with the bar at warn (laptop) and at hit (phone) and the tilt chips on screen: the existing hue check must pass with no exception for them
for _vp, _sfx, _stop in (('laptop', 'warn', 500), ('phone', 'hit', 400)):
    CASES.append(['loss/%s/mono/%s' % (_vp, _sfx),
                  {'vp': _vp, 'theme': 'mono', 'missed': 2, 'view': 'feed', 'ledger': 'simple', 'stop': _stop, 'today': LOSS_TODAY, 'loss': _sfx}])
# LEDGER improvement 9 (owner order 10-12): REAL's MONTHLY GOAL, a dashed level on the chart and a words line under it, drawn only while
# prefs.monthGoal is set. A case with a 'goal' sets it (every other case deletes it, as a fresh browser has none) and carries LOSS_TODAY exactly
# as the loss/ cases do, so the current New York month has trades whatever day the probe runs. No 'stop' and no 'loss': there is no loss bar, and
# the tilt chips of today's losses show as _judge_loss expects for any case with 'today'. A 500 goal is a real level on the chart; 500000 would
# squeeze the curve into under a quarter of the plot, so it is pinned to the top edge ('pin') and its label says it is above the chart.
# goal/laptop/pnl draws REAL in the P&L view ('chartMode', seeded into homeChartMode): there the level sits on the running P&L, not the balance.
# goal/laptop/glass carries 'depNow': after its sample it is seeded once more with a deposit of that size dated today and only the level is read
# again (r['goalDep']) - so the deposit never reaches the sample's checks, which count the fixture's LEDGER_EVENTS (DEPOSITS fold, list rows, ACCT).
# goal/laptop/account carries 'acctNow' the same low-touch way: after its sample (all accounts, as every case) it is seeded once more with ONE
# account in view (activeBroker = GOAL_ACCT) and a deposit dated today on ANOTHER account (GOAL_ACCT_DEP_BROKER), and only the level is read again
# (r['goalAcct']): a deposit on an account out of view must not move the level nor reach its title (scopedLedger, not every account's events).
GOAL_DEP_NOW = 1000.0
GOAL_ACCT = 'NinjaTrader'           # the account of every October trade in the fixture and of LOSS_TODAY: in view, the month still has trades
GOAL_ACCT_DEP_BROKER = 'Webull'     # the other account, whose deposit today is out of view
for _nm, _vp, _th, _mi, _view, _goal, _xtra in (
        ('laptop/glass', 'laptop', 'glass', 0, 'table', 500, {'depNow': GOAL_DEP_NOW}), ('phone/glass', 'phone', 'glass', 0, 'feed', 500, {}),
        ('laptop/mono', 'laptop', 'mono', 2, 'feed', 500, {}), ('laptop/pinned', 'laptop', 'glass', 0, 'table', 500000, {}),
        ('laptop/pnl', 'laptop', 'glass', 0, 'feed', 500, {'chartMode': 'pnl'}),
        ('laptop/account', 'laptop', 'paper', 0, 'table', 500,
         {'acctNow': {'broker': GOAL_ACCT, 'dep': GOAL_DEP_NOW, 'depBroker': GOAL_ACCT_DEP_BROKER}})):
    CASES.append(['goal/%s' % _nm, dict({'vp': _vp, 'theme': _th, 'missed': _mi, 'view': _view, 'ledger': 'simple', 'today': LOSS_TODAY,
                                         'goal': _goal, 'pin': _goal >= 100000}, **_xtra)])
GOAL_PIN_Y_MAX = 14             # px: a pinned level is drawn on the top edge of the plot (T + 1 = 13 in ledgerChartRender)
GOAL_VALUE_TOL_PX = 1.5         # px: how far a level may sit from its value on the price scale, and never more than 2% of the plotted span (the y
                                # attributes are rounded to 0.1 px, so the read is good to about 0.2 px; a wrong base or goal is 15+ px off)
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
IMAGE_MIN_BYTES = 5000          # TOOLS > IMAGE: a PNG of the board at twice its size is far bigger; an empty or broken canvas is not
IMAGE_MIN_INK = 0.02            # TOOLS > IMAGE: the share of the picture's pixels (drawn at 250 x 138) that differ from its top-left (background) pixel
                                # by more than 24 in a channel - the real board has words, numbers and a chart; a blank canvas is about 0
IMAGE_NAME_RE = r'^edgelog_real_[a-z0-9]+_\d{4}-\d{2}-\d{2}\.png$'
IMAGE_CHART_W = 1000 - 2 * 36   # TOOLS > IMAGE: the chart in the picture is redrawn at the picture's width (1000) less its 36 px side margins -
                                # on a phone too; copied at its on-screen width it would be about 343 px there, and the picture would blow it up
IMAGE_CHART_MIN_INK = 0.01      # TOOLS > IMAGE: the share of the chart band's pixels (the nested svg's rows of the decoded picture, read at 500 px
                                # across) that differ from the picture's background - grid lines, price scale, dates and the curve; a band left
                                # empty (the words drawn, the chart not) is about 0
# a narrower laptop window: the SIMPLE table (it fits its box with no sideways scroll) and the list
for _nm, _view, _led in (LEDGERS[0], LEDGERS[2]):
    CASES.append(['narrow/glass/missed0/%s' % _nm, {'vp': 'narrow', 'theme': 'glass', 'missed': 0, 'view': _view, 'ledger': _led}])
# LEDGER unify step 8 / mistake #14: the legacy TRADES and JOURNAL tabs (?oldtabs=1) on a phone
for _th in THEMES:
    for _tab in ('trades', 'journal'):
        CASES.append(['phone/%s/legacy-%s' % (_th, _tab),
                      {'vp': 'phone', 'theme': _th, 'kind': 'legacy', 'tab': _tab, 'missed': 0,
                       'view': 'feed', 'ledger': 'simple'}])
# ?oldboards=1 (a second page load, see _attempt) no longer changes anything: the SIMPLE table and the list on a laptop and a phone must draw the
# same board as the plain page does for the same case (FLAG_PLAIN names that case)
FLAG_CASES = [['flag/%s/%s' % (_vp, _nm), {'vp': _vp, 'theme': 'glass', 'missed': 0, 'view': _view, 'ledger': _led}]
              for _vp in ('laptop', 'phone') for _nm, _view, _led in (LEDGERS[0], LEDGERS[2])]
FLAG_PLAIN = {'flag/%s/%s' % (_vp, _nm): '%s/glass/missed0/%s' % (_vp, _nm)
              for _vp in ('laptop', 'phone') for _nm, _view, _led in (LEDGERS[0], LEDGERS[2])}
FRAME_CHIPS = 'ALL,LONG,SHORT,WINS,LOSSES,FUTURES,STOCKS'
# LEDGER unify step 9: the shared trade panel, opened from the list (a third page load, see _attempt). `tid` is a futures trade with a
# positive net, `tid2` one with a negative net. The laptop runs once from the TABLE (glass) and from the LIST in glass / paper / MONO;
# 600 px (still a bottom sheet) and 601 px (already a right-hand panel) are the two widths either side of the rule.
PANEL_CASES = []
for _vp, _th, _view in (('laptop', 'glass', 'feed'), ('laptop', 'paper', 'feed'), ('laptop', 'mono', 'feed'),
                        ('laptop', 'glass', 'table'), ('phone', 'glass', 'feed'), ('phone', 'paper', 'feed'),
                        ('phone', 'mono', 'feed'), ('edge600', 'glass', 'feed'), ('edge601', 'glass', 'feed')):
    PANEL_CASES.append(['panel/%s/%s/%s' % (_vp, _th, 'table' if _view == 'table' else 'list'),
                        {'vp': _vp, 'theme': _th, 'view': _view, 'tid': 'probe_t1', 'tid2': 'probe_t2'}])
# LEDGER unify step 8 follow-up: the PAGE never scrolls sideways at any width from a phone to a laptop. A fourth page load seeds the LIST,
# the SIMPLE table and the FULL table once each and resizes the window through WIDTH_SET, drawing the board again at every width. 375 /
# 601 / 700 / 800 / 1000 / 1366 are the widths the owner asked for; 480 and 600 are the phone rule; 601 / 741 / 801 / 921 are the widths
# just above where a list cell comes back (the tightest a list row ever is), 701 / 901 / 1011 just above where a SIMPLE column comes back,
# and 860 / 975 sit in the two bands where the SIMPLE table used to scroll inside its own box.
# 1559 (step 12) is the owner's laptop: the only width where the window is wider than the 1320 px frame, so the frame's centring shows.
WIDTH_SET = [375, 480, 600, 601, 700, 701, 741, 800, 801, 860, 901, 921, 975, 1000, 1011, 1200, 1366, 1400, 1559, 1690, 1900]
# owner 11-17: from this width the accounts list is LOCKED (sticky, runs down the whole page beside the trade list)
SIDE_LOCK_FROM = 1500
# THE OWNER'S OWN ACCEPTANCE TEST (2026-11-01, the ledger redesign): on his 1690x1263 window the calendar panel, OPEN, must end
# fully above y=1000 from the top of the board. Nothing asserted it before, which is how REAL drifted away from the paper tabs
# (its calendar ended at 1138 px while the two paper boards fitted at 1091 / 1062). CAL_FOLD_W is in WIDTH_SET so the sweep's own
# section read ([data-hmsec] tops and heights) measures it; the two paper boards assert the same number in their own probes.
CAL_FOLD_W = 1690
CAL_FOLD_MAX = 1000
WIDTH_RUNS = [[_nm, {'theme': 'glass', 'view': _view, 'ledger': _led}, WIDTH_SET]
              for _nm, _view, _led in (('list', 'feed', 'simple'), ('table-simple', 'table', 'simple'), ('table-full', 'table', 'full'))]
LIST_HIDE_ORDER = ['pts', 'strat', 'slot']      # the optional cells of a LIST row, the first to go first
JUMP_DAY = '2026-09-30'

# LEDGER unify step 11
# 'paste' left the page order on 2026-10-10: the PASTE box is a row at the top of the trade list ('list'), always on show, not a section of its own
# C1 (2026-11-01): REAL is on LEDGER_PAPER_TOP_ORDER now, the same stack as the two paper tabs -
# the KPI tiles ABOVE the chart and the long More stats fold LAST, so the calendar is not pushed down the page.
# LEDGER redesign (2026-11-01): step 2 moved the range pills UNDER the chart, onto the chart's one control row, so [data-hmsec="pills"]
# now sits INSIDE the chart section and reads after it - the same chain NT8 PAPER has. Step 5 moved REAL's four own folds ABOVE the trade
# list, where both paper boards keep their extras.
# owner 11-17 (2nd pass): the calendar sits beside the chart inside the main column from 1100 px; ACCOUNTS is the locked sidebar
SECTION_ORDER = ['hero', 'status', 'stats', 'chart', 'pills', 'cal', 'more', 'acct', 'missed', 'deps', 'ai', 'journal', 'list']
# owner 11-17 (3rd pass): the markup puts the main column (chart, pills, calendar, More stats) first, then the LEFT sidebar (hero, status,
# the tiles, accounts), then the rest; on a phone CSS order shows SECTION_ORDER top to bottom (judged on the tops by _stacked)
SECTION_ORDER_DOM = ['stats', 'chart', 'pills', 'cal', 'hero', 'status', 'acct', 'more', 'missed', 'deps', 'ai', 'journal', 'list']
SIDE_KEYS = ('hero', 'status', 'acct', 'more', 'missed', 'deps', 'ai', 'journal')   # owner 11-17 4th pass: the folds sit in the sidebar
# LEDGER step 12: the shared page frame - the panel width, the frame's max width, the window width from which the list is a right-hand panel
FRAME_MAX_W = 'none'   # owner 11-17: REAL uses the whole width
FRAME_SIDE_FROM = 1100
# REAL's trade list controls (owner 2026-10-11): the filter row's chips in order, the px two controls' centres may differ and still be one line,
# and the window width from which every filter shares one line (under it the row wraps; a phone wraps it on purpose)
FILTER_CHIPS = 'ALL,LONG,SHORT,WINS,LOSSES,FUTURES,STOCKS'
CTL_LINE_TOL = 4
CTL_ONE_LINE_FROM = 800
OWN_FOLDS = ['missed', 'deps', 'ai', 'journal']      # no 'paste' since 2026-10-10: the PASTE box is never folded
HOUSE_WIDTHS = [600, 740, 800, 920, 1100, 1500]     # the one set of breakpoints (contract section 5b); 1500 added 11-17 for REAL's locked accounts sidebar
PHONE_LIST_TOP_MAX = 700                      # px from the top of the board to the trade list on a 375 px phone: 652 before step 12, which
                                              # added the status line under the hero (two lines with the Webull reconcile) and the chart
                                              # foot with the EQUITY | P&L switch (693 px measured on 2026-10-07); still inside one 812 px screen
# LEDGER improvements 1 + 5 add height to the phone's top block ONLY when the owner turned them on: the loss bar (a limit set; the bar and its
# track wrap onto their own lines on a phone) and, with trades closed today, the warning words and the tilt chips under the big number. Measured
# on 2026-10-12 against 679 without: +30 px with the bar alone (idle), +114 px with the bar at warn / hit and all three chips. The allowance is
# what they add, not a new floor: the list must still start inside one screen, and a bar or chip that grows past it fails.
PHONE_LOSS_EXTRA = {'idle': 40, 'warn': 125, 'hit': 125}      # px, keyed by a loss/ case's 'loss'
# LEDGER improvement 9 adds height only while a monthly goal is set: the words line under the chart. The goal/ phone case also carries LOSS_TODAY
# with no daily limit, so the tilt chips sit under the big number (no loss bar). Measured on 2026-10-16 against 679 without: +82 px with the chips and
# the goal line together. The same rule as above: the allowance is what they add, not a new floor.
PHONE_GOAL_EXTRA = 92
# LEDGER redesign step 11 (2026-11-01) gives the fold headers above the list 40 px of height on a phone, as the tap rule asks: that is height a
# phone spends on purpose, so the one-screen limit is one screen PLUS this allowance. Measured 854 px against a 812 px screen on 2026-11-01.
PHONE_TAP_TARGET_EXTRA = 48
# LEDGER redesign step 5 (2026-11-01) moved REAL's four own folds (MISSED, DEPOSITS, AI, JOURNAL) ABOVE the trade list, which is where the two
# PAPER boards have always kept their folds - NT8 PAPER's phone list starts 836 px down. Four closed fold headers at the 40 px tap size of step 11
# is the height that buys: measured 854 px against 700 before, so the allowance is 160 px. It is what the folds add, not a new floor.
PHONE_OWN_FOLDS_EXTRA = 160
# owner 11-21 (ONE HERO GRID): on a phone the hero puts today and the range line on two rows of one grid (they shared one line before) -
# measured 921 px against 908, so the allowance is 20 px. It is what the second row adds, not a new floor.
PHONE_HERO_GRID_EXTRA = 20


def _phone_extra(cfg):
    """px a phone case may add to PHONE_LIST_TOP_MAX: the loss bar and tilt chips of a loss/ case, or the tilt chips and the month goal line of a
    goal/ case."""
    return PHONE_LOSS_EXTRA.get(cfg.get('loss'), 0) + (PHONE_GOAL_EXTRA if cfg.get('goal') else 0)
# what the removed previous board drew: none of it may be in the page (the page-side readout lists the ones it finds)
OLD_MARKS = ['#hm-sheet', '.hm-backdrop', '#hm-view-toggle', '[data-hmchip]', '#hm-morestats-toggle', '.hm-morestats-panel', '.hm-stat-strip',
             '.hm-toolbar', '.hm-range-pills', '.hm-day-header', '.hm-ms-grid']
FOLD_RUNS = [['laptop', {'vp': 'laptop', 'theme': 'glass', 'cal': True}], ['phone', {'vp': 'phone', 'theme': 'glass'}]]

PASTE_URL = 'https://www.tradingview.com/x/TEST1/'
# the PASTE row (2026-10-10): at most this many px from the bottom of the trade list toolbar to the top of the box ("right under it"), and from the
# bottom of the box to the top of its message row ("right under the box")
PASTE_BELOW_BAR_MAX = 40
PASTE_MSG_GAP_MAX = 30
PASTE_MIN_W = 120                             # px: the box is wide enough to tap / click at every width
# SIMPLE's SETUP . TF . CHART group (2026-10-10): the widths it is read at, the seeded trade (no chart link, fees > 0), the link pasted into its row
KIT_WIDTHS = [1400, 768, 375]
KIT_TID = 'probe_t1'
KIT_URL = 'https://www.tradingview.com/x/KITROW'
NOT_A_LINK_MSG = 'That is not a link - paste the snapshot link TradingView copies for you.'

# The full TRADE CANDLES viewer (2026-10-11, owner: "All this text and space and I can barely see the chart. No volume either. Need it to be
# like trading view"), opened from each interaction run's trade: #chart-body must take at least this share of the window height, the control
# row stays one row on a laptop (two at most on a phone), a volume pane draws whenever the bars carry volume, POINTS is one chip folded by
# default that opens and folds again, the old hint line is gone, and with the viewer open nothing sticks out past the window.

# Two interaction runs. `tid` is the futures trade whose panel is opened (a 1m trade on the
# laptop, a 10s trade on the phone, so both bar sizes the reader serves are drawn). TOOLS > IMAGE ('image') runs in both: on the phone the
# button sits behind the TOOLS toggle, and the chart in the picture must still be drawn at the picture's width, not the phone's.
INTERACTIONS = [
    ['laptop', {'vp': 'laptop', 'theme': 'glass', 'view': 'table', 'ledger': 'simple',
                'tid': 'probe_t1', 'pts': '7/8', 'mid': 'probe_m1', 'msym': 'MNQ', 'mpts': '5/9',
                'jumpday': JUMP_DAY, 'settings': True, 'image': True}],
    ['phone', {'vp': 'phone', 'theme': 'paper', 'view': 'feed', 'ledger': 'simple',
               'tid': 'probe_t3', 'pts': '6/9', 'mid': 'probe_m1', 'msym': 'MNQ', 'mpts': '5/9',
               'jumpday': JUMP_DAY, 'image': True}],
]

# Builds this gate must catch, made from the CURRENT index.html by one string replacement each
# (so they never go stale the way a pinned old commit would). (name, anchor, replacement, why)
MUTANTS = [
    # 10s / 30s on the REAL trade chart (owner 11-21): a 10s trade opens on its own timeframe; a doc's 10-second bars reach the chart
    ('real-chart-ignores-10s-tf',
     "return (isSub(w)&&!(S.src&&S.src.sub&&has10()))?'1m':w;",
     "return isSub(w)?'1m':w;",
     'a trade marked 10s opens the shared chart on 1m instead of on its own timeframe, although its 10-second bars are there'),
    ('real-chart-drops-10s-bars',
     'return {days:window._lwSplitDays(rb.bars,null),days10:ok10?window._lwSplitDays(r10.bars,null):null};',
     'return {days:window._lwSplitDays(rb.bars,null),days10:null};',
     'the REAL chart never hands its 10-second bars to the viewer, so 10s / 30s stay greyed on every trade'),
    # LEDGER improvements 9 + 12 (2026-10-16, round 3): the picture's chart, the goal level per account, the picture's chart width on a phone
    ('image-no-chart',
     'b+=chart;y+=CH;',
     'y+=CH;',
     'TOOLS > IMAGE leaves the chart out of the picture - the words and numbers are drawn, the room for the chart stays empty'),
    ('goal-level-all-accounts',
     '_hmTradesInRange(scopedLedger()||[],homeRange)||[]).filter(e=>e&&e.date&&e.date>=ms)',
     '_hmTradesInRange(ledgerEvents||[],homeRange)||[]).filter(e=>e&&e.date&&e.date>=ms)',
     'with one account in view the monthly goal level adds every account deposits this month, so money paid into another account moves it'),
    ('image-chart-screen-copy',
     "box.style.cssText='position:absolute;left:-10000px;top:0;width:'+CW+'px';",
     "box.style.cssText='position:absolute;left:-10000px;top:0;width:'+(sv.getBoundingClientRect().width|0)+'px';",
     'TOOLS > IMAGE redraws the chart at its on-screen width, so on a phone the picture carries a 343 px chart blown up in a 1000 px picture'),
    # LEDGER improvements 9 + 12 (2026-10-16): the monthly goal level on REAL's chart, pinned to the edge when it would squash the curve; TOOLS > IMAGE
    ('goal-line-gone',
     'lines:_hmBrokerLines(ser),refs:_hmGoalRefs(ser),',
     'lines:_hmBrokerLines(ser),',
     'REAL\'s chart no longer draws the monthly goal as a dashed level although a goal is set'),
    ('goal-never-pins',
     "if(dhi-dlo>0&&(dhi-dlo)/(nhi-nlo)<0.25){r.pin=r.v>dhi?'top':'bottom';return;}",
     '',
     'a goal far above the curve squashes it flat instead of being pinned to the top edge and labelled above the chart'),
    ('image-button-dead',
     'if(ep)ep.onclick=()=>_hmExportBoardPng(ep);',
     '',
     'TOOLS > IMAGE does nothing when clicked - no picture of the board is saved'),
    ('image-blank',
     'cx.drawImage(img,0,0,B.w,B.h);',
     '',
     'TOOLS > IMAGE saves a blank picture - the board is never drawn onto the canvas, yet a PNG of a real size is still handed over'),
    ('goal-level-no-base',
     'return [{v:Math.round((base+g+dep)*100)/100,',
     'return [{v:Math.round((g+dep)*100)/100,',
     'the monthly goal level forgets where the curve stood before the month began and is drawn at the bare goal'),
    ('goal-level-half',
     'return [{v:Math.round((base+g+dep)*100)/100,',
     'return [{v:Math.round((base+g*0.5+dep)*100)/100,',
     'the monthly goal level is drawn at half the goal above where the month began'),
    ('goal-level-no-deposits',
     "const dep=homeChartMode==='equity'?+(_hmTradesInRange(scopedLedger()||[],homeRange)||[]).filter(e=>e&&e.date&&e.date>=ms)"
     ".reduce((s,e)=>s+(+e.amount||0),0).toFixed(2):0;",
     'const dep=0;',
     'in EQUITY the monthly goal level leaves out this month deposits, so money paid in counts as progress toward the goal'),
    ('goal-level-solid',
     'stroke-width="1.2" stroke-dasharray="6 4">',
     'stroke-width="1.2">',
     'the monthly goal level is drawn as a solid line, like the curve or a grid line, instead of dashed'),
    ('goal-words-rewrapped',
     '+\'<div id="hm-goal">\'+_hmGoalHtml()+\'</div></div>\',',
     '+\'<div id="hm-goal2">\'+_hmGoalHtml()+\'</div></div>\',',
     'the month goal words line is drawn outside #hm-goal, so the hero redraw (getElementById hm-goal, null-guarded) never refreshes it'),
    # LEDGER improvement 7 (2026-10-12): the NT8 book day on REAL
    ('bookday-gone',
     '${list}${_hmBookDayHtml()}</div>`;',
     '${list}</div>`;',
     'the NT8 book day line is gone from under the accounts'),
    ('bookday-ignores-setting',
     "if(prefs&&prefs.hideBookOnReal)return '';",
     '',
     'the NT8 book day line ignores the Settings switch that hides it'),
    # LEDGER improvements 10 + 12 (2026-10-12): fees by month, the CSV export
    ('fees-group-gone',
     '_hmMissedGroup(),_hmFeesGroup(rangeTrades),',
     '_hmMissedGroup(),',
     'the fees by month group is gone from More stats'),
    # LEDGER improvements 4 + 11 (2026-10-12): the time of day strip and the missed trades group
    ('tod-gone',
     "tod?[{title:'Time of day',",
     "false?[{title:'Time of day',",
     'the time of day strip is gone from under the calendar'),
    ('tod-slot-shifted',
     'const i=Math.floor((_ledgerHm(t.entryTime)-34200)/1800),v=+t.pnl||0;',
     'const i=Math.floor((_ledgerHm(t.entryTime)-36000)/1800),v=+t.pnl||0;',
     'the time of day strip files trades a half hour late'),
    ('missed-group-gone',
     '_hmDisciplineGroup(rangeTrades),_hmMissedGroup(),',
     '_hmDisciplineGroup(rangeTrades),',
     'the missed trades group is gone from More stats'),
    # LEDGER improvement 2 (2026-10-12): the rule check
    ('rules-row-gone',
     "    ['RULES',_hmRulesText(t)],",
     '',
     'the trade panel has no RULES row'),
    ('rules-unscored-counted',
     'ok:p?p.total>=R.minPts:null',
     'ok:p?p.total>=R.minPts:false',
     'a trade not scored yet counts as breaking the point score rule'),
    ('rules-default-off',
     'const HM_RULES_DEFAULT={minPts:5,setup:true,maxSize:null};',
     'const HM_RULES_DEFAULT={minPts:null,setup:true,maxSize:null};',
     'a fresh browser no longer checks the point score rule'),
    # LEDGER improvements 3 + 6 (2026-10-12): REAL's More stats entry quality / what works groups
    ('edge-groups-gone',
     'function _hmEdgeGroups(rangeTrades){',
     'function _hmEdgeGroups(rangeTrades){return [];',
     'the entry quality and what works groups are gone from More stats'),
    ('edge-ignored-counted',
     'const L=bScope(rangeTrades||[]).filter(t=>t&&!t.statsExcluded&&isFinite(+t.pnl));',
     'const L=bScope(rangeTrades||[]).filter(t=>t&&isFinite(+t.pnl));',
     'a trade marked ignore in metrics is counted in the what works groups'),
    ('edge-buckets-off',
     "const B=[['7-9',7,99],['4-6',4,6],['0-3',0,3]];",
     "const B=[['7-9',8,99],['4-6',4,7],['0-3',0,3]];",
     'a 7-point trade lands in the 4-6 entry quality bucket'),
    ('edge-setups-unsorted',
     'agg(m[k]))).sort((a,b)=>b.net-a.net);',
     'agg(m[k]))).sort((a,b)=>a.net-b.net);',
     'the what works rows are worst first'),
    # the daily loss bar and the tilt chips (LEDGER improvements 1 + 5, 2026-10-12)
    ('lossbar-gone',
     'function _hmLossBarHtml(){',
     "function _hmLossBarHtml(){return '';",
     'the daily loss bar is never drawn although a daily limit is set'),
    ('lossbar-never-warns',
     "lv=pct>=100?'hit':(pct>=80?'warn':'ok');",
     "lv='ok';",
     'the daily loss bar stays at level ok - no warning at 80% and no stop at 100% of the limit'),
    ('tilt-streak-gone',
     "if(run>=2)out.push({k:'streak'",
     "if(false)out.push({k:'streak'",
     'the tilt chip for 2 or more losses in a row is never shown'),
    ('tilt-sizeup-gone',
     "if(up)out.push({k:'sizeup'",
     "if(false)out.push({k:'sizeup'",
     'the tilt chip for a bigger size right after a loss is never shown'),
    ('tilt-quick-gone',
     'if(quick){const m=Math.max(0',
     'if(false){const m=Math.max(0',
     'the tilt chip for a new trade within 5 minutes of a losing exit is never shown'),
    ('daily-stop-not-saved',
     "savePref('dailyStop',(isFinite(v)&&v>0)?Math.round(v*100)/100:null);",
     '',
     'SAVE in Settings > TRADING LOG no longer writes the daily loss limit'),
    ('lossbar-mono-hue',
     '[data-theme="mono"] .hm-lossbar .hm-lossbar-fill{background:var(--text)}[data-theme="mono"] .hm-lossbar .hm-lossbar-w{color:var(--text)}',
     '',
     'under MONO the daily loss bar fill and its words keep the amber / red hue'),
    ('tilt-mono-hue',
     '[data-theme="mono"] .hm-tilt{border-color:var(--text3);color:var(--text)}',
     '',
     'under MONO the tilt chips keep their amber hue'),
    # the full TRADE CANDLES viewer: since row 75 step 2 a REAL trade opens the SHARED Lightweight Charts viewer (window.lwTradeChart)
    ('viewer-real-not-routed',
     "if(x&&x._rbars&&window.lwTradeChart&&!window._lwOldChart&&!/[?&]oldchart=2/.test(location.search))return window._lwOpenReal(x,glyphEl,ctx);",
     "",
     'a REAL trade opens the old SVG candle viewer again instead of the shared chart'),
    ('viewer-real-bars-dropped',
     'return {days:window._lwSplitDays(rb.bars,null),days10:',
     'return {days:{},days10:',
     'the shared chart gets no bars from the trade doc (it would ask the PC for every real trade, or draw nothing)'),
    ('viewer-real-words-lost',
     "return (q._missed?'should have traded':'your trade')+",
     "return ''+",
     "the shared chart's header no longer says it is your trade (size, fees)"),
    ('viewer-real-asks-pc-first',
     "if(rb&&Array.isArray(rb.bars)&&rb.bars.length){if(q._ep==null&&rb.entry_idx!=null)q._ep=rb.bars[rb.entry_idx].o;",
     "if(false&&rb&&Array.isArray(rb.bars)&&rb.bars.length){if(q._ep==null&&rb.entry_idx!=null)q._ep=rb.bars[rb.entry_idx].o;",
     'the shared chart skips the published trade doc and asks the PC for every real trade'),
    ('missed-section-throws',
     'function _hmMissedSectionHtml(){',
     'function _hmMissedSectionHtml(){_hmProbeNoSuchHelper();',
     'the SHOULD HAVE TRADED section builder throws a ReferenceError - HOME does not draw at all'),
    ('missed-row-dropped',
     'const rows=list.map(m=>`<tr data-hmmissed=',
     'const rows=list.slice(1).map(m=>`<tr data-hmmissed=',
     'the SHOULD HAVE TRADED table silently drops an entry'),
    ('points-block-gone',
     '${_hmPtsSheetHtml(t)}',
     '',
     "the trade panel lost its POINTS block"),
    ('chart-reader-silent',
     'const doc=await window._rtBarsDoc(x._tid);if(!doc)return null;',
     'const doc=null;if(!doc)return null;',
     'the trade-bars reader returns nothing, so no trade panel ever draws a chart (no error thrown)'),
    ('zoom-out-throws',
     "if(z==='out')zoomAt(1.6,0.5);else if(z==='in')zoomAt(1/1.6,0.5);else if(z==='trade')setV(tradeV[0],tradeV[1]);",
     "if(z==='out')zoomAt(1.6,0.5,_hmProbeNoSuchHelper());else if(z==='in')zoomAt(1/1.6,0.5);else if(z==='trade')setV(tradeV[0],tradeV[1]);",
     'the chart\'s zoom-out button throws when clicked'),
    ('drawdown-negative',
     "+tile('maxdd','Max drawdown',s?elMoney(s.maxDD):'--','')",
     "+tile('maxdd','Max drawdown',s?elMoney(-s.maxDD):'--','')",
     'the shared stats strip prints max drawdown as a negative number again'),
    ('calendar-jump-lost',
     '<div class="lg-tl-day" data-lgday="\'+ds+\'"\'+dA(ds,ts)+\'>\'+dayHd(ds,ts)',
     '<div class="lg-tl-day">\'+dayHd(ds,ts)',
     'the trade list lost its day markers, so a calendar day no longer jumps the list there'),
    ('legend-swatch-giant',
     '.lg-chart .lg-legend svg{display:inline-block;width:16px;height:4px;flex:none}',
     '.lg-chart .lg-legend svg{display:block;width:100%;height:260px}',
     'a chart-size rule reaches the legend swatches again, so each legend name is a block the height of the chart'),
    # the clean-up of v73.1125: ?oldboards=1 and the previous board are gone, and nothing of them may come back
    ('oldflag-changes-the-board',
     "return ledgerFrameHtml({id:'hm',cls:'hm-wrap lg-flow lg-paper hm-top-2col hm-lside lg-uni',",
     "return ledgerFrameHtml({id:'hm',cls:'hm-wrap'+(location.search.indexOf('old'+'boards=1')>=0?'':' lg-flow')+' lg-paper hm-top-2col hm-lside lg-uni',",
     '?oldboards=1 changes the board again: the page behind the flag is not the plain page'),
    ('old-marker-back-in-page',
     "side:pick(SIDE),rest:pick(['list'])});",
     'side:pick(SIDE),rest:pick([\'list\'])+\'<div id="hm-\'+\'sheet"></div>\'});',
     'a piece of the removed previous trade sheet (#hm-sheet) is back in the page'),
    ('removed-flag-defined-again',
     "const LEDGER_RANGES=['TODAY','1W','1M','3M','YTD','ALL'];",
     "const LEDGER_RANGES=['TODAY','1W','1M','3M','YTD','ALL'];\nconst LEDGER_OLDBOARDS=false;",
     'LEDGER_OLDBOARDS is defined again (the static lint of removed identifiers must fail)'),
    ('account-row-dead',
     "if(k!==(activeBroker||''))setBroker(k);",
     "if(k===null)setBroker(k);",
     'tapping an account row in the list no longer scopes the board'),
    ('phone-overflow',
     "return ledgerFrameHtml({id:'hm',cls:'hm-wrap lg-flow lg-paper hm-top-2col hm-lside lg-uni',",
     'return ledgerFrameHtml({id:\'hm\',cls:\'hm-wrap lg-flow lg-paper hm-top-2col hm-lside lg-uni" style="min-width:640px\',',
     'HOME is wider than a phone and the page scrolls sideways'),
    # LEDGER step 8: the shared trade list frame
    ('frame-day-net-unsigned',
     "+(n?'<span class=\"lg-tl-daymeta\">'+n+' trade'+(n===1?'':'s')+caW(caN(list))+'</span><span class=\"lg-tl-daynet '+ledgerPnlCls(net)+'\">'+ledgerSigned(net)+'</span>':'')",
     "+(n?'<span class=\"lg-tl-daymeta\">'+n+' trade'+(n===1?'':'s')+caW(caN(list))+'</span><span class=\"lg-tl-daynet '+ledgerPnlCls(net)+'\">'+ledgerMoney(net)+'</span>':'')",
     'a day header prints its net without a sign, so MONO cannot tell a good day from a bad one'),
    ('wins-chip-counts-flat',
     "if(chip==='WINS')return p>0;",
     "if(chip==='WINS')return p>=0;",
     'the WINS chip lists a $0 trade as a win'),
    ('phone-six-cells',
     'const LEDGER_TL_PHONE={time:1,sym:1,side:1,pnl:1,chart:1};',
     'const LEDGER_TL_PHONE={time:1,sym:1,side:1,size:1,pnl:1,chart:1};',
     'a phone row keeps six cells instead of five'),
    ('view-not-remembered',
     "function ledgerTradeViewSet(id,v){try{localStorage.setItem('el_lg_view_'+id,v==='table'?'table':'list');}catch(e){}}",
     "function ledgerTradeViewSet(id,v){try{}catch(e){}}",
     'LIST | TABLE is no longer remembered per board'),
    ('list-below-the-fold',
     "'<div id=\"hm-feed-container\" data-hmsec=\"list\">'+_hmFrameHtml(list)+'</div>'",
     "'<div style=\"height:900px\"></div><div id=\"hm-feed-container\" data-hmsec=\"list\">'+_hmFrameHtml(list)+'</div>'",
     'something tall sits above the trade list, so it starts more than a screen down on a phone (mistake #12)'),
    ('ai-box-open-by-default',
     "homeAiOpen=localStorage.getItem('el_lg_ai_real')==='1'",
     "homeAiOpen=localStorage.getItem('el_lg_ai_real')!=='0'",
     'the AI ASSESSMENT box is open again and fills the top of the page'),
    ('grade-edit-lost',
     "throw new Error('not connected');await updateTrade(id,{[field]:val});",
     "throw new Error('not connected');await updateTrade(id,{[field]:val+'x'});",
     'the inline grade select saves the wrong value'),
    ('table-edit-cell-dead',
     "td.onclick=(e)=>{e.stopPropagation();openEditModal(td.dataset.hmedit);};",
     "td.onclick=(e)=>{e.stopPropagation();};",
     'the pencil cell on a TABLE row no longer opens the edit window'),
    ('header-menu-dead',
     "    case 'pnl':return _hmThCell(label,'pnl',cls+' num',_hmThFRange('minPnl','maxPnl'));",
     "    case 'pnl':return null;",
     'the NET header lost its sort / filter menu'),
    ('analytics-jump-dead',
     "activeTab='home';homeView='table';",
     "activeTab='home';",
     'a jump from the ANALYTICS calendar no longer opens the LEDGER table'),
    ('legacy-journal-wide',
     ';margin-bottom:8px;overflow-wrap:anywhere}',
     ';margin-bottom:8px}',
     'a long unbroken line in a journal entry widens the page on a phone again (mistake #14)'),
    ('legacy-trades-wide',
     '@media(max-width:600px){#trd-tbl{min-width:0}',
     '@media(max-width:0px){#trd-tbl{min-width:0}',
     'the legacy TRADES table keeps its 24 columns on a phone (mistake #14)'),
    # LEDGER step 9: the shared trade panel
    ('panel-takes-room-when-closed',
     'P.layer.remove();',
     "P.layer.style.cssText='position:absolute;top:0;left:100%;width:440px;height:900px;background:transparent;animation:none';",
     'a closed trade panel is parked off to the side instead of leaving the page, so it still takes room'),
    ('esc-does-not-close',
     'if(e.defaultPrevented||e.isComposing||_lgPanelCovered(P.layer))return;',
     'return;',
     'Esc no longer closes the trade panel'),
    ('panel-outside-click-dead',
     "if(e.target===layer&&P.down!==false)ledgerTradePanelClose(id,'outside');",
     "if(false)ledgerTradePanelClose(id,'outside');",
     'a click or tap outside the trade panel no longer closes it'),
    ('panel-close-button-dead',
     "if(e.target.closest&&e.target.closest('[data-lgpanel-close]')){ledgerTradePanelClose(id,'button');return;}",
     "if(e.target.closest&&e.target.closest('[data-lgpanel-close]')){return;}",
     'the trade panel close button does nothing'),
    ('wrong-trade-after-rerender',
     'const spec=_hmPanelSpec(String(id));',
     "const spec=_hmPanelSpec(String(ledgerTradePanelOf('hm')?((_hmFeedList()[0]||{id:id}).id):id));",
     'after the list is redrawn (a search) the panel shows the first row of the list, not the trade that was opened'),
    ('notes-lost-on-close',
     'try{if(P.o&&P.o.onBeforeClose)P.o.onBeforeClose(why);}catch(e){console.error(e);}',
     '',
     'closing the trade panel no longer saves a half-typed note'),
    ('phone-sheet-missing',
     '.lg-panel{top:auto;left:0;right:0;width:100%;max-height:88vh;',
     '.lg-panel{top:0;left:auto;right:0;width:440px;max-height:none;',
     'on a phone the trade panel is still a 440 px panel on the right instead of a bottom sheet'),
    ('mono-hue-in-panel',
     ".lg-panel-sym{font-family:'Bebas Neue','JetBrains Mono',monospace;font-size:30px;line-height:1.05;color:var(--text);",
     ".lg-panel-sym{font-family:'Bebas Neue','JetBrains Mono',monospace;font-size:30px;line-height:1.05;color:var(--text);color:#7ac0ff;",
     'the trade panel header carries a hard-coded blue, so MONO is no longer hue-free'),
    ('panel-slot-order-wrong',
     "const LEDGER_PANEL_SLOTS=['chart','numbers','notes','actions'];",
     "const LEDGER_PANEL_SLOTS=['actions','chart','numbers','notes'];",
     'the trade panel slots come out in another order (actions first)'),
    ('panel-lost-on-redraw',
     'document.body.appendChild(layer);',
     "(document.getElementById('app')||document.body).appendChild(layer);",
     'the trade panel is put inside the page that every board redraw rebuilds, so a redraw wipes it'),
    ('panel-row-click-opens-nothing',
     'onRow:rid=>{homeSheetId=rid;_hmSyncPanel();}});',
     'onRow:rid=>{}});',
     'a click on a row of the trade list no longer opens the trade panel'),
    ('panel-ignore-box-dead',
     'try{await updateTrade(tid,{statsExcluded:exclBox.checked});}',
     'try{await updateTrade(tid,{});}',
     'the IGNORE IN METRICS box in the trade panel no longer saves'),
    ('panel-grade-select-missing',
     "const ed=r[0]==='GRADE'?sheetSel('grade',GRADES,t.grade):(r[0]==='SETUP'?sheetSel('setup',customSetups,t.setup):null);",
     'const ed=null;',
     'the trade panel has no grade or setup select (a phone row keeps only five cells, so nothing else edits them)'),
    ('panel-opens-from-a-control',
     "const skip=e=>!!(e.target&&e.target.closest&&e.target.closest('select,input,textarea,button,a,label,.lg-skip'));",
     'const skip=e=>false;',
     'a click on a select or a box inside a trade row opens the trade panel as well'),
    ('frame-wide-at-700',
     '@media (max-width:920px){.lg-tl-row .lg-c-pts{display:none}}',
     '@media (min-width:601px) and (max-width:850px){.lg-tl-row .lg-c-pts,.lg-tl-row .lg-c-strat,.lg-tl-row .lg-c-slot{display:flex!important}}',
     'the trade list rows are wider than the window again between 601 and 850 px (no cell hides as it narrows), so the PAGE scrolls sideways at 700 px'),
    ('frame-drops-net-to-fit',
     '@media (max-width:740px){.lg-tl-row .lg-c-slot{display:none}}',
     '@media (max-width:740px){.lg-tl-row .lg-c-slot{display:none}}@media (min-width:601px) and (max-width:740px){.lg-tl-row .lg-c-pnl{display:none}}',
     'a list row between 601 and 740 px fits by dropping its NET cell instead of a low-priority one'),
    ('simple-box-scrolls-at-860',
     '@media (max-width:920px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s2{display:none}}',
     '@media (max-width:840px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s2{display:none}}',
     'the SIMPLE table brings its IN / POINTS / SETUP columns back too early, so it scrolls inside its own box at 860 px'),
    ('simple-box-scrolls-at-975',
     '@media (max-width:1100px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s3{display:none}}',
     '@media (max-width:960px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s3{display:none}}',
     'the SIMPLE table brings its # and PTS columns back too early, so it scrolls inside its own box at 975 px'),
    # LEDGER step 11: one page order, the own sections as closed folds with a one-line summary, one set of breakpoints
    ('section-order-wrong',
     "const SIDE=['hero','status','acct','more','missed','deps','ai','journal'];",
     "const SIDE=['hero','status','acct','more','ai','missed','deps','journal'];",
     'the AI ASSESSMENT fold sits above SHOULD HAVE TRADED and DEPOSITS, so the page sections are no longer in the fixed order'),
    ('pills-under-chart',
     "const LEDGER_PAPER_TOP_ORDER=['hero','status','stats','pills','chart','cal','more'];",
     "const LEDGER_PAPER_TOP_ORDER=['hero','status','stats','chart','pills','cal','more'];",
     'the range pills are under the chart again instead of between the tiles and the chart'),
    ('own-section-removed',
     "const SIDE=['hero','status','acct','more','missed','deps','ai','journal'];",
     "S.deps='';const SIDE=['hero','status','acct','more','missed','deps','ai','journal'];",
     'the DEPOSITS section is gone from the page - an own section was removed instead of folded'),
    ('fold-summary-empty',
     'data-hmsum="\'+k+\'">\'+sum+\'</span>',
     'data-hmsum="\'+k+\'">\'+\'\'+\'</span>',
     'every own fold header prints an empty summary line'),
    ('fold-does-not-open',
     "_hmFoldSet(k,!_hmFoldIsOpen(k));renderApp();};});",
     "renderApp();};});",
     'a click on an own fold header does nothing - the fold never opens'),
    ('fold-not-remembered',
     "try{localStorage.setItem(_HM_FOLD_LS[k],on?'1':'0');}catch(e){}",
     "try{}catch(e){}",
     'an own fold no longer remembers open / closed: after a reload it is closed again'),
    ('fold-body-empty',
     '\'<div class="lg-more-panel hm-fold-body" id="hm-fold-\'+k+\'">\'+body()+\'</div>\'',
     '\'<div class="lg-more-panel hm-fold-body" id="hm-fold-\'+k+\'">\'+\'\'+\'</div>\'',
     'an own fold opens but shows nothing - its content is lost'),
    ('phone-list-too-low',
     '\'<div id="hm-feed-container" data-hmsec="list">\'+_hmFrameHtml(list)+\'</div>\'',
     '\'<div style="height:60px"></div><div id="hm-feed-container" data-hmsec="list">\'+_hmFrameHtml(list)+\'</div>\'',
     'something 60 px tall sits above the trade list: still inside one screen on a phone, but lower than the build before step 11'),
    ('fold-summary-two-lines',
     '.hm-fold .hm-fold-sum{flex:0 1 auto;min-width:0;text-transform:none;letter-spacing:.3px;color:var(--text5);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
     '.hm-fold .hm-fold-sum{flex:0 1 auto;min-width:0;text-transform:none;letter-spacing:.3px;color:var(--text5);white-space:normal}',
     'a fold summary may wrap onto a second line on a phone instead of being cut with an ellipsis'),
    ('private-breakpoint',
     '@media (max-width:920px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s2{display:none}}',
     '@media (max-width:910px){.hm-wrap.lg-flow .hm-dtable.hm-simple .hm-s2{display:none}}',
     'the board has a media rule at a width that is not a house number (910 px)'),
    ('mono-hue-in-fold',
     '.hm-fold .hm-fold-sum{flex:0 1 auto;min-width:0;text-transform:none;letter-spacing:.3px;color:var(--text5);',
     '.hm-fold .hm-fold-sum{flex:0 1 auto;min-width:0;text-transform:none;letter-spacing:.3px;color:var(--text5);color:#7ac0ff;',
     'the fold summaries carry a hard-coded blue, so MONO is no longer hue-free'),
    # the PASTE row (owner 2026-10-10): the snapshot-link box always on show at the top of the trade list, its notes right under it
    ('paste-row-removed',
     "afterBar:_hmPasteRowHtml()+'<div id=\"hm-newtrade-form\">'",
     "afterBar:'<div id=\"hm-newtrade-form\">'",
     'the PASTE row is gone from the top of the trade list'),
    ('paste-row-in-closed-fold',
     "afterBar:_hmPasteRowHtml()+'<div id=\"hm-newtrade-form\">'",
     "afterBar:'<details class=\"hm-paste-fold\"><summary>Paste a snapshot link</summary>'+_hmPasteRowHtml()+'</details><div id=\"hm-newtrade-form\">'",
     'the PASTE box is back inside a closed fold, so it takes a click to find it'),
    ('paste-row-hidden',
     '.hm-pastebar{margin:0 2px 10px;min-width:0}',
     '.hm-pastebar{margin:0 2px 10px;min-width:0;display:none}',
     'the PASTE row is in the page but hidden'),
    ('paste-row-hidden-on-phone',
     '  .hm-paste-row .hm-paste-next{display:none}',
     '  .hm-paste-row .hm-paste-next{display:none}.hm-pastebar{display:none}',
     'the PASTE row is hidden on a phone'),
    ('paste-note-not-shown',
     '${msg?\'<div class="hm-paste-msgrow">\'+msg+\'</div>\':\'\'}</div>`;',
     "${''}</div>`;",
     'the paste note (UNDO, MOVE), the FILE ON / HOLD question and the held link are never shown under the PASTE box'),
    ('paste-question-dropped',
     "  renderApp();   // the question (FILE ON, HOLD ...) shows right under the PASTE row",
     "  window._hmPasteNote=null;renderApp();",
     'the question that asks which trade a pasted link is for is never shown, so a futures-day paste cannot be answered'),
    ('paste-enter-dead',
     "pc.onkeydown=e=>{if(e.key==='Enter'){",
     "pc.onkeydown=e=>{if(false){",
     'Enter in the PASTE box no longer files the typed text'),
    ('paste-event-dead',
     "pc.onpaste=()=>setTimeout(()=>{const v=pc.value;pc.value='';window.hmFileChartLink(v);},0);",
     "pc.onpaste=()=>{};",
     'a paste into the PASTE box no longer files at once'),
    ('paste-hold-dead',
     "if(ph)ph.onclick=()=>window.hmHoldChartLink();",
     "if(ph)ph.onclick=()=>{};",
     'HOLD FOR A STOCK TRADE does nothing, so the question cannot be answered that way'),
    # SIMPLE's SETUP . TF . CHART group and FULL's NET (2026-10-10)
    ('simple-tf-missing',
     "'<span class=\"hm-kit\">'+setup(t)+_hmTfBtnHtml(t)+",
     "'<span class=\"hm-kit\">'+setup(t)+",
     'the TF picker is gone from the SETUP . TF . CHART group of the SIMPLE table'),
    ('kit-paste-needs-enter',
     "inp.onpaste=e=>{",
     "inp._pasteOff=e=>{",
     'a paste into a row\'s chart link box no longer saves at once - it waits for Enter or a blur'),
    ('full-shows-gross',
     "{k:'fees',label:'FEES',cls:'num',",
     "{k:'gross',label:'GROSS',cls:'num',td:t=>_hmSigned(t.grossPnl!=null?t.grossPnl:t.pnl)},{k:'fees',label:'FEES',cls:'num',",
     'the FULL rows show the GROSS figure again next to NET'),
    ('paste-undo-dead',
     "if(pu)pu.onclick=()=>window.hmUndoChartLink();",
     "if(pu)pu.onclick=()=>{};",
     'UNDO under the PASTE box does nothing'),
    ('phone-overflow-board',
     ".hm-wrap.lg-frame{max-width:1320px}",
     ".hm-wrap.lg-frame{max-width:1320px;min-width:640px}",
     'the new board is wider than a phone and the page scrolls sideways'),
    ('acct-line-summary-empty',
     'data-hmsum="acct">${_hmAcctSummary()}</span>',
     'data-hmsum="acct">${""}</span>',
     'the phone account line prints no summary (the account in view and its balance)'),
    ('calendar-default-private-width',
     "if(v==='1'||v==='0')return v==='1';}catch(e){}return (window.innerWidth||1200)>600;})();",
     "if(v==='1'||v==='0')return v==='1';}catch(e){}return (window.innerWidth||1200)>=760;})();",
     'the calendar default switches at a private width of 760 px instead of the house number 600'),
    ('acct-line-does-not-open',
     'b.onclick=()=>{homeAcctOpen=!homeAcctOpen;',
     'b.onclick=()=>{',
     'a tap on the phone account line does not open the account list'),
    # LEDGER step 12: ONE PAGE FRAME
    ('list-not-in-side-panel',
     "side:pick(SIDE),rest:pick(['list'])});",
     "side:pick(SIDE.filter(k=>k!=='acct')),rest:S.acct+pick(['list'])});",
     'the accounts list is back inside the main column: no right-hand panel on a laptop'),
    ('frame-two-columns-everywhere',
     ".lg-frame{max-width:1320px;margin:0 auto;box-sizing:border-box}",
     ".lg-frame{max-width:1320px;margin:0 auto;box-sizing:border-box}.lg-frame.lg-frame-2{display:grid;grid-template-columns:minmax(0,1fr) 340px;column-gap:40px}.lg-frame-2>.lg-frame-top{grid-column:1;grid-row:1}.lg-frame-2>.lg-frame-side{grid-column:2;grid-row:1}.lg-frame-2>.lg-frame-rest{grid-column:1/-1;grid-row:2}",
     'the frame keeps two columns below 1100 px, so on a phone the accounts list is a squashed column instead of the slot under the calendar'),
    ('frame-not-centred',
     ".hm-wrap.lg-frame{max-width:1320px}",
     ".hm-wrap.lg-frame{max-width:1320px;margin:0}",
     'the page frame is left-aligned (NT8 PAPER\'s old wide column) instead of centred like the other boards'),
    ('frame-wider-than-webull',
     ".hm-wrap.lg-frame{max-width:1320px}",
     ".hm-wrap.lg-frame{max-width:1600px}",
     'the page frame is wider than the shared width (WEBULL\'s column)'),
    ('wide-table-stays-beside-accounts',
     "f.classList.toggle('hm-fullw',w);}catch(e)",
     "f.classList.toggle('hm-fullw',false);}catch(e)",
     'a table that does not fit beside the accounts list stays there and is cut off (board 463)'),
    ('short-table-under-accounts',
     "f.classList.toggle('hm-fullw',w);}catch(e)",
     "f.classList.toggle('hm-fullw',true);}catch(e)",
     'the trade list goes under the accounts list although its table fits beside it (board 463)'),
    ('side-panel-pushes-list-down',
     ".lg-frame-2>.lg-frame-side>.lg-frame-side-in{position:absolute;top:6px;left:0;right:0;bottom:24px;",
     ".lg-frame-2>.lg-frame-side>.lg-frame-side-in{position:relative;min-height:1400px;top:6px;left:0;right:0;bottom:24px;",
     'the list panel grows taller than the top block beside it and pushes the trade list down the page'),
    ('status-under-chart',
     "const LEDGER_STATUS_UNDER_HERO=true;",
     "const LEDGER_STATUS_UNDER_HERO=false;",
     'the status line sits under the chart instead of directly under the hero numbers'),
    ('status-line-missing',
     "    status:_hmStatusHtml(),",
     "    status:'',",
     'REAL has no status line'),
    ('recon-chip-back-in-hero',
     "function _hmHeroChips(){",
     "function _hmHeroChips(){return [reconBadge(),ntReconBadge()].filter(Boolean).map(b=>'<span class=\"lg-chip\">'+b+'</span>').join('');",
     'the Webull reconcile check is a chip in the hero again (top right) instead of the status line'),
    ('filters-open-by-default',
     "const LEDGER_FILTERS_OPEN=false;",
     "const LEDGER_FILTERS_OPEN=true;",
     'the Filters row at the top of the list panel starts open'),
    ('filters-not-remembered',
     "function ledgerFiltersSet(id,on){try{localStorage.setItem('el_lg_filters_'+id,on?'1':'0');}catch(e){}}",
     "function ledgerFiltersSet(id,on){try{}catch(e){}}",
     'the Filters row does not remember open / closed'),
    ('toolbar-button-gone',
     '<button class="hm-ghostbtn" id="hm-scan-dupes">&#128269; SCAN DUPLICATES</button>',
     '',
     'SCAN DUPLICATES is gone from REAL\'s toolbar row'),
    ('kind-chips-gone',
     "showX:[{k:'FUTURES',label:'FUTURES'},{k:'STOCKS',label:'STOCKS'}],",
     "showX:[],",
     'FUTURES | STOCKS are gone from REAL\'s filter row'),
    # REAL's trade list controls (owner 2026-10-11): the view switches in ONE group in row 1, every filter in row 2
    ('view-group-split',
     'viewX:_hmViewSegHtml(),acts:',
     'slot:_hmViewSegHtml(),acts:',
     'SIMPLE | FULL (BY TRADE | BY DAY on the LIST) is split from LIST | TABLE again, on a row of its own under the filters'),
    ('filters-split',
     "showX:[{k:'FUTURES',label:'FUTURES'},{k:'STOCKS',label:'STOCKS'}],",
     'slot:\'<button type="button" class="lg-pill" data-lgchip="FUTURES">FUTURES</button><button type="button" class="lg-pill" data-lgchip="STOCKS">STOCKS</button>\',',
     'FUTURES | STOCKS left the filter row for a row of their own, so the filters are in two spots again'),
    ('mode-toggle-off-chart-foot',
     "popCls:'hm-mode',popId:'hm-mode-toggle',",
     "popCls:'hm-mode',popId:'hm-mode-toggle-gone',",
     'the EQUITY | P&L switch is gone from the chart foot'),
    # keeps-checklist audit (2026-10-07): real controls on the board that no check would have noticed breaking
    ('acct-pct-infinity',
     "{k:'acctp',label:'ACCT%',cls:'num',td:t=>{const b=bal(t),p=(b!=null&&t.pnl&&Math.abs(b-t.pnl)>0.005)?((t.pnl/(b-t.pnl))*100):null;",
     "{k:'acctp',label:'ACCT%',cls:'num',td:t=>{const b=bal(t),p=(b!=null&&t.pnl)?((t.pnl/(b-t.pnl))*100):null;",
     'the FULL table prints -Infinity% for a trade with no balance before it'),
    ('mode-toggle-dead',
     "content.querySelectorAll('[data-hmmode]').forEach(b=>{b.onclick=()=>{homeChartMode=b.dataset.hmmode;renderApp();};});",
     "content.querySelectorAll('[data-hmmode]').forEach(b=>{b.onclick=()=>{};});",
     'a click on EQUITY or P&L under the chart does nothing'),
    ('acct-col-blank',
     "{k:'acct',label:'ACCT',td:t=>bal(t)!=null?_hmMoney(bal(t)):'--'},",
     "{k:'acct',label:'ACCT',td:t=>'--'},",
     'the FULL table ACCT column shows -- on every row instead of the account balance after the trade'),
    ('panel-acct-off-by-one',
     "['ACCT BALANCE',bal!=null?_hmMoney(bal):'--'],",
     "['ACCT BALANCE',bal!=null?_hmMoney(bal+1):'--'],",
     'the trade panel ACCT BALANCE is $1 off the balance the table shows'),
    ('tf-picker-gone',
     "{k:'tf',label:'TF',td:t=>`<button type=\"button\" class=\"tf-btn\" data-tid=\"${t.id}\"",
     "{k:'tf',label:'TF',td:t=>''&&`<button type=\"button\" class=\"tf-btn\" data-tid=\"${t.id}\"",
     'the TF timeframe picker button is gone from every FULL table row'),
    ('panel-tags-gone',
     "tags:`<div class=\"hm-tags\">${_hmTagEditorHtml(t,'hm-sheet-tagpick',false)}</div>`,",
     "tags:'',",
     'the trade panel lost its tag editor'),
    ('add-deposit-dead',
     "if(dep)dep.onclick=()=>addLedgerEvent();",
     "if(dep)dep.onclick=()=>{};",
     'ADD DEPOSIT does nothing when clicked'),
    ('scan-dupes-dead',
     "if(dup)dup.onclick=()=>scanForDuplicates();",
     "if(dup)dup.onclick=()=>{};",
     'SCAN DUPLICATES does nothing when clicked'),
    ('open-all-dead',
     "if(oa)oa.onclick=()=>window.hmOpenAllCharts();",
     "if(oa)oa.onclick=()=>{};",
     'OPEN ALL does nothing when clicked'),
    ('withdrawal-unsigned',
     '<div class="hm-rowend"><div class="r1 dep">${_hmMoney(ev.amount)}</div></div>',
     '<div class="hm-rowend"><div class="r1 dep">${_hmMoney(Math.abs(ev.amount))}</div></div>',
     'a withdrawal row in the trade list prints its amount without the minus sign (it looks like a deposit)'),
    ('withdrawal-chip-unsigned',
     "${ev.amount>0?'+':'-'}$${Math.abs(ev.amount).toFixed(2)}</span><span onclick=\"removeLedgerEvent(",
     "$${Math.abs(ev.amount).toFixed(2)}</span><span onclick=\"removeLedgerEvent(",
     'a withdrawal chip in the DEPOSITS fold prints its amount without the minus sign'),
]

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>home probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html__QS__" style="width:1366px;height:768px;border:0;display:block"></iframe>
<pre id="o"></pre>
<script>
var KIT=__KIT__, CASES=__CASES__, INTER=__INTER__, VP=__VP__, DATA=__DATA__, BARS=__BARS__, PASTE=__PASTE__, PANELS=__PANELS__, WIDTHS=__WIDTHS__, FOLDS=__FOLDS__, HOUSE=__HOUSE__, OWN=__OWN__, OLDMARKS=__OLDMARKS__, STUBDEP=__STUBDEP__;
(function(){
  var out={cases:{},inter:{},panels:{},widths:{},folds:{},notes:[]}, reported=false, t0=Date.now(), sink=null;
  function finish(why){
    if(reported)return; reported=true;
    out.why=why; out.ms=Date.now()-t0;
    document.getElementById('o').textContent='HOMEPROBE: '+JSON.stringify(out);
  }
  // virtual ms: a page that only waits on timers costs no wall time. 116 s since LEDGER step 12: the fold pass (two reloads per window plus the
  // calendar-default reloads, and now the Filters row) ran out of the old 80 s on a busy box and read as INCONCLUSIVE ('fold run phone: never ran')
  setTimeout(function(){finish('backstop');},116000);
  var fr=document.getElementById('f');
  function W(){return fr.contentWindow;}
  function D(){return fr.contentDocument;}
  function sleep(ms){return new Promise(function(r){setTimeout(r,ms);});}
  async function waitFor(fn,ms){
    var a=Date.now();
    while(Date.now()-a<ms){var v=false;try{v=fn();}catch(_e){} if(v)return true; await sleep(40);}
    try{return !!fn();}catch(_e2){return false;}
  }
  function hook(w){
    if(w.__probeSink)return w.__probeSink;
    var s=w.__probeSink={errors:[],uncaught:[],loadErr:[]};
    var orig=w.console.error;
    w.console.error=function(){
      var p=[];for(var i=0;i<arguments.length;i++){var a=arguments[i];p.push(a&&a.stack?String(a.stack):String(a));}
      s.errors.push(p.join(' '));
      try{orig.apply(w.console,arguments);}catch(_){}
    };
    w.addEventListener('error',function(ev){
      if(/ResizeObserver loop/.test(String(ev&&ev.message||'')))return;   // a browser notice, as the app treats it
      s.uncaught.push(String(ev&&ev.message||ev)+(ev&&ev.error&&ev.error.stack?' :: '+ev.error.stack:''));});
    w.addEventListener('unhandledrejection',function(ev){
      var r=ev&&ev.reason;s.uncaught.push('unhandledrejection: '+(r&&r.stack?r.stack:String(r)));});
    var le=w._loadError;
    w._loadError=function(err,stage){
      s.loadErr.push(String(err&&err.message||err)+' (stage '+stage+')');
      if(typeof le==='function')return le.apply(this,arguments);
    };
    return s;
  }
  function drain(){
    return {errors:sink.errors.splice(0).slice(0,12),uncaught:sink.uncaught.splice(0).slice(0,12),
            loadErr:sink.loadErr.splice(0).slice(0,12)};
  }
  function overlays(){
    var d=D(),n=0;
    [].slice.call(d.body.children).forEach(function(e){
      if(/^\\s*LOAD ERROR/.test(e.textContent||'')){n++;e.remove();}});
    return n;
  }
  async function setVp(name){
    var v=VP[name];
    fr.style.width=v[0]+'px';fr.style.height=v[1]+'px';
    await waitFor(function(){return W().innerWidth===v[0];},2000);
    await sleep(60);
  }
  function seed(cfg){
    return W().__probeSeed(JSON.stringify(cfg));
  }
  // LEDGER step 11: every @media rule that has a width in it and a selector of the board's own (.hm- / #hm-) that matches something on the page now;
  // each width must be a house number. n counts the live rules, so a scan that sees nothing can be told from a clean one.
  function bpScan(){
    var d=D(),res={n:0,bad:[],widths:[]};
    Array.prototype.forEach.call(d.styleSheets,function(ss){
      var rules;try{rules=ss.cssRules;}catch(e){return;}
      (function walk(list){
        Array.prototype.forEach.call(list,function(rule){
          if(rule.media&&rule.cssRules){
            var cond=rule.media.mediaText||'',ws=cond.match(/(?:min|max)-width:\\s*[\\d.]+px/g);
            if(ws){
              var live=[];
              Array.prototype.forEach.call(rule.cssRules,function(ir){
                if(!ir.selectorText)return;
                ir.selectorText.split(',').forEach(function(sel){
                  sel=sel.trim();
                  if(!/[.#]hm-/.test(sel))return;
                  var el=null;try{el=d.querySelector(sel);}catch(e){return;}
                  if(el)live.push(sel);
                });
              });
              if(live.length){
                res.n++;
                ws.forEach(function(wx){var px=parseFloat(wx.split(':')[1]);if(res.widths.indexOf(px)<0)res.widths.push(px);
                  if(HOUSE.indexOf(px)<0)res.bad.push(cond+' on '+live[0]);});
              }
            }
            walk(rule.cssRules);
          }else if(rule.cssRules){walk(rule.cssRules);}
        });
      })(rules);
    });
    res.widths.sort(function(a,b){return a-b;});
    return res;
  }
  // LEDGER step 12: the shared page frame as drawn now - one frame, its width and centring, two columns from 1100 px (the accounts in the right-hand
  // panel beside the top block, the trade list the full width under both) or one column under it; the status line, the chart foot, the Filters
  // row at the top of the panel and REAL's slot row in the trade list toolbar
  function frameRead(){
    var d=D(),w=W(),o={};
    var f=d.querySelector('[data-lgframe="hm"]');
    o.n=d.querySelectorAll('[data-lgframe]').length;o.hm=!!f;
    if(!f)return o;
    var cs=w.getComputedStyle(f),fb=f.getBoundingClientRect(),p=f.parentElement,pb=p.getBoundingClientRect(),pcs=w.getComputedStyle(p);
    o.grid=cs.display==='grid';o.maxW=cs.maxWidth;o.w=Math.round(fb.width);
    var pl=parseFloat(pcs.paddingLeft)||0,pr=parseFloat(pcs.paddingRight)||0;
    o.gapL=Math.round(fb.left-pb.left-pl);o.gapR=Math.round(pb.right-pr-fb.right);o.room=Math.round(pb.width-pl-pr);
    var kid=function(a){return Array.prototype.filter.call(f.children,function(e){return e.hasAttribute(a);})[0]||null;};
    var top=kid('data-lgframe-top'),side=kid('data-lgframe-side'),rest=kid('data-lgframe-rest'),kpi=kid('data-lgframe-kpis');
    var R=function(e){if(!e)return null;var b=e.getBoundingClientRect();return {l:Math.round(b.left-fb.left),r:Math.round(b.right-fb.left),t:Math.round(b.top-fb.top),b:Math.round(b.bottom-fb.top),w:Math.round(b.width),h:Math.round(b.height)};};
    o.kpi=R(kpi);o.top=R(top);o.side=R(side);o.rest=R(rest);
    var acct=d.querySelector('[data-hmsec="acct"]'),lst=d.querySelector('[data-hmsec="list"]'),hero=d.querySelector('[data-hmsec="hero"]');
    o.acctInSide=!!(acct&&side&&side.contains(acct));o.listInRest=!!(lst&&rest&&rest.contains(lst));o.heroInTop=!!(hero&&top&&top.contains(hero));o.heroInSide=!!(hero&&side&&side.contains(hero));
    o.acct=R(acct);o.cal=R(d.querySelector('[data-hmsec="cal"]'));o.list=R(lst);
    // board 463: the least width the drawn table can have (null = the short list, which fits anywhere), measured here and not read from the page's class
    o.tblMin=null;var tb=rest&&rest.querySelector('.hm-dtable');if(tb&&tb.getClientRects().length){var tw=tb.style.width,tm=tb.style.minWidth;tb.style.width='1px';tb.style.minWidth='0';o.tblMin=tb.offsetWidth;tb.style.width=tw;tb.style.minWidth=tm;}o.hero=R(hero);
    var lhd=d.querySelector('[data-lglist="hm"] .lg-list-hd');o.listHd=R(lhd);
    var hl=d.getElementById('hm-hero-label');o.heroLabel=R(hl);
    var st=d.querySelector('[data-lgstatus="hm"]');
    o.status=st?{r:R(st),sec:st.getAttribute('data-hmsec'),line:((st.querySelector('.lg-status-line')||{}).textContent||'').replace(/\\s+/g,' ').trim(),
      lineH:Math.round((st.querySelector('.lg-status-line')||st).getBoundingClientRect().height)}:null;
    var hc=d.getElementById('hm-hero-chips');o.heroChips=hc?(hc.textContent||'').replace(/\\s+/g,' ').trim():null;
    // LEDGER improvement 5: whatever else sits in the slot once the tilt chips ([data-hmtilt]) are taken out - text, or any other element
    if(hc){var hcl=hc.cloneNode(true);Array.prototype.forEach.call(hcl.querySelectorAll('[data-hmtilt]'),function(e){e.remove();});
      o.heroChipsRest=((hcl.textContent||'').replace(/\\s+/g,' ').trim())+(hcl.children.length?' <'+hcl.children.length+' other element(s)>':'');}
    else o.heroChipsRest=null;
    var ft=d.querySelector('[data-hmsec="chart"] .lgc-col'),cw=d.getElementById('hm-chart-wrap');
    // LEDGER redesign step 2: the switch sits on the chart's control row beside the caption, not inside the caption's own box
    var ftrow=ft?(ft.closest('.lg-chart-row')||ft):null;
    o.foot=ft?{r:R(ft),eq:!!(ftrow&&ftrow.querySelector('#hm-mode-toggle [data-hmmode="equity"]')),pnl:!!(ftrow&&ftrow.querySelector('#hm-mode-toggle [data-hmmode="pnl"]')),
      cap:((ft.querySelector('#hm-mode-toggle button.active')||{}).title||'').trim(),gap:cw?Math.round(w.innerWidth>740?((ft.closest('.lgc-bar')||ft).getBoundingClientRect().left-cw.getBoundingClientRect().right):(cw.getBoundingClientRect().top-ft.getBoundingClientRect().bottom)):null,
      inChartSec:!!ft.closest('[data-hmsec="chart"]')}:null;
    o.toggles=d.querySelectorAll('#hm-mode-toggle').length;
    var fl=d.querySelector('[data-lglist="hm"] [data-lgfilters="hm"]'),fbt=fl?fl.querySelector('[data-lgfilt="hm"]'):null,fbd=fl?fl.querySelector('.lg-filters-body'):null;
    o.filters=fl?{exp:fbt?fbt.getAttribute('aria-expanded'):null,hidden:fbd?(!!fbd.hidden||w.getComputedStyle(fbd).display==='none'):null,
      afterHd:!!(fl.previousElementSibling&&fl.previousElementSibling.classList.contains('lg-list-hd')),
      sum:((fl.querySelector('.lg-filters-sum')||{}).textContent||'').trim()}:null;
    // REAL's trade list controls (owner 2026-10-11): row 1 the count and the view group, row 2 every filter, row 3 (#hm-pastebar) NEW TRADE,
    // the CHART LINK box and the tools. Where each control sits, and how far apart the centres of a row's controls are (one line = close)
    var tl=d.querySelector('[data-lglist-frame="hm"]');
    if(tl){
      var arr=function(s,root){return root?Array.prototype.slice.call(root.querySelectorAll(s)):[];};
      var vis=function(e){var b=e.getBoundingClientRect();return b.width>0&&b.height>0;};
      var spread=function(els){var ys=els.filter(vis).map(function(e){var b=e.getBoundingClientRect();return b.top+b.height/2;});
        return ys.length?Math.round(Math.max.apply(null,ys)-Math.min.apply(null,ys)):null;};
      var T=function(e,k){return e?Math.round(e.getBoundingClientRect()[k]):null;};
      var row1=tl.querySelector('[data-lgtlbar]'),row2=row1,row3=tl.querySelector('.hm-addrow-inl');
      var grp=row1?row1.querySelector('[data-lgviews="hm"]'):null;
      var vb=arr('[data-lgview],[data-hmledger],[data-hmfeed]',tl),nt=d.getElementById('hm-newtrade-toggle');
      o.ctl={mode:tl.getAttribute('data-lgmode'),count:!!(row1&&row1.querySelector('[data-lgcount]')),
        lv:arr('[data-lgview]',tl).length,ledger:arr('[data-hmledger]',tl).length,feed:arr('[data-hmfeed]',tl).length,
        inGroup:!!grp&&vb.length>0&&vb.every(function(b){return grp.contains(b);}),viewSpread:spread(arr('.lgc-dd',grp)),
        chips:arr('[data-lgchip]',row2).map(function(b){return b.getAttribute('data-lgchip');}).join(','),
        strayChips:arr('[data-lgchip]',tl).filter(function(b){return !(row2&&row2.contains(b));}).length,
        search:!!(row2&&row2.querySelector('[data-lgsearch]')),filtSpread:spread(arr('[data-lgsearch],[data-lgcdd="hm:show"]',row2)),
        add:row3?['#hm-newtrade-toggle','#hm-add-deposit','#hm-scan-dupes','#hm-open-all','#hm-tools-toggle'].filter(function(s){return !row3.querySelector(s);}):null,
        ntShown:!!(nt&&vis(nt)),tops:[T(row1,'top'),T(row2,'top'),T(row3,'top')],bots:[T(row1,'bottom'),T(row2,'bottom'),T(row3,'bottom')]};
    }
    return o;
  }
  // LEDGER improvements 1 + 5 (owner order 10-12): the DAILY LOSS BAR in the status block (n = how many [data-hmloss] are on the page: none unless a limit
  // is set) and the TILT CHIPS in the hero chip slot, as drawn now - the bar's text, level, fill width and warning words, whether it is inside the
  // status block and inside the window, and each chip as [key, text after the warning glyph]
  function lossRead(){
    var d=D(),o={},all=d.querySelectorAll('[data-hmloss]'),b=all[0],hc=d.getElementById('hm-hero-chips');
    o.n=all.length;
    o.chips=hc?Array.prototype.map.call(hc.querySelectorAll('[data-hmtilt]'),function(c){
      return [c.getAttribute('data-hmtilt'),(c.textContent||'').replace(/^[^A-Za-z0-9]+/,'').replace(/\\s+/g,' ').trim()];}):null;
    if(!b)return o;
    var t=b.querySelector('.hm-lossbar-t'),f=b.querySelector('.hm-lossbar-fill'),wd=b.querySelector('.hm-lossbar-w'),r=b.getBoundingClientRect();
    o.inStatus=!!b.closest('[data-lgstatus="hm"]');
    o.level=b.getAttribute('data-level');
    o.text=t?(t.textContent||'').replace(/\\s+/g,' ').trim():null;
    o.words=wd?(wd.textContent||'').replace(/\\s+/g,' ').trim():'';
    o.fill=f?parseFloat(f.style.width):null;
    o.left=Math.round(r.left);o.right=Math.round(r.right);o.cw=d.documentElement.clientWidth;
    return o;
  }
  // LEDGER improvement 9 (owner order 10-12): REAL's MONTHLY GOAL as drawn now - every level on the chart ([data-lgref]: its y1, the stroke and
  // the stroke-dasharray the page computes, its <title>), every level label ([data-lgreflbl]: its text and where its box starts and ends), the svg
  // width and height, the price scale (every [data-lgtick] text: its x, its y - 3 px under its grid line - and its label; the smallest x is where
  // the scale starts), and the words line under the chart (#hm-goal: its text, how many [data-hmgoal] are in it)
  function goalRead(){
    var d=D(),w=W(),o={},sv=d.querySelector('#hm-chart-wrap svg'),gw=d.getElementById('hm-goal');
    o.words=gw?(gw.textContent||'').replace(/\\s+/g,' ').trim():null;
    o.wordsN=gw?gw.querySelectorAll('[data-hmgoal]').length:0;
    o.svg=!!sv;
    if(!sv)return o;
    o.svgW=parseFloat(sv.getAttribute('width'));o.svgH=parseFloat(sv.getAttribute('height'));
    o.ticks=Array.prototype.map.call(sv.querySelectorAll('[data-lgtick]'),function(t){
      return {x:parseFloat(t.getAttribute('x')),y:parseFloat(t.getAttribute('y')),t:(t.textContent||'').trim()};});
    var tx=o.ticks.map(function(t){return t.x;}).filter(isFinite);
    o.scaleX=tx.length?Math.min.apply(null,tx):null;
    o.n=sv.querySelectorAll('[data-lgref]').length;
    o.lines=Array.prototype.map.call(sv.querySelectorAll('[data-lgref]'),function(l){var cs=w.getComputedStyle(l),tt=l.querySelector('title');
      return {y1:parseFloat(l.getAttribute('y1')),stroke:cs.stroke,dash:cs.strokeDasharray,dashAttr:l.getAttribute('stroke-dasharray'),
        title:tt?(tt.textContent||'').replace(/\\s+/g,' ').trim():null};});
    o.labels=Array.prototype.map.call(sv.querySelectorAll('[data-lgreflbl]'),function(t){var b=null;try{b=t.getBBox();}catch(e){}
      return {text:(t.textContent||'').replace(/\\s+/g,' ').trim(),anchor:t.getAttribute('text-anchor'),
        left:b?Math.round(b.x*10)/10:null,right:b?Math.round((b.x+b.width)*10)/10:null,w:b?Math.round(b.width*10)/10:null};});
    return o;
  }
  // a click on the Filters row opens it (and stores 1), a second one closes it (and stores 0); the stored choice is cleared again
  function filtersClick(){
    var d=D(),w=W(),b=d.querySelector('[data-lgfilt="hm"]');
    if(!b)return null;
    var o={};
    b.click();
    var b1=d.querySelector('[data-lgfilt="hm"]'),p1=d.getElementById('hm-filters');
    o.open=b1?b1.getAttribute('aria-expanded'):null;o.bodyShown=!!(p1&&!p1.hidden);o.ls=w.localStorage.getItem('el_lg_filters_hm');
    if(b1)b1.click();
    var b2=d.querySelector('[data-lgfilt="hm"]'),p2=d.getElementById('hm-filters');
    o.back=b2?b2.getAttribute('aria-expanded'):null;o.bodyBack=!!(p2&&p2.hidden);o.ls2=w.localStorage.getItem('el_lg_filters_hm');
    try{w.localStorage.removeItem('el_lg_filters_hm');}catch(e){}
    return o;
  }
  // the PASTE row (owner 2026-10-10): the snapshot-link box at the top of REAL's trade list, on show without any click. Where it is drawn, whether
  // anything covers it (scrolled into view, the point in its middle must be the box), how far under the toolbar and above the first day header / row
  function pasteRead(){
    var d=D(),w=W(),o={};
    var all=d.querySelectorAll('#hm-paste-chart');o.n=all.length;
    var pb=all[0];if(!pb)return o;
    var fr=d.querySelector('[data-lglist-frame="hm"]'),bar=fr?fr.querySelector('.lg-tl-bar'):null;
    var b=pb.getBoundingClientRect(),cs=w.getComputedStyle(pb);
    o.w=Math.round(b.width);o.h=Math.round(b.height);
    o.shown=b.width>=1&&b.height>=1&&cs.visibility!=='hidden'&&parseFloat(cs.opacity||'1')>0.05;
    o.enabled=!pb.disabled&&!pb.readOnly&&pb.type==='text';
    o.inFrame=!!(fr&&fr.contains(pb));
    o.inFold=!!pb.closest('[data-hmfold],.hm-fold-body,.hm-own,details,[hidden]');
    o.right=Math.round(b.right);o.left=Math.round(b.left);o.cw=d.documentElement.clientWidth;
    var row1=fr?fr.querySelector('[data-lgtrade]'):null,day1=fr?fr.querySelector('[data-lgday]'):null;
    o.belowBar=bar?Math.round(b.top-bar.getBoundingClientRect().bottom):null;
    o.aboveRow=row1?Math.round(row1.getBoundingClientRect().top-b.bottom):null;
    o.aboveDay=day1?Math.round(day1.getBoundingClientRect().top-b.bottom):null;
    var rw=pb.closest('.hm-paste-row');o.rowH=rw?Math.round(rw.getBoundingClientRect().height):null;
    // owner 11-16: the hint lives INSIDE the box (its placeholder), not as loose text beside it
    o.next=(pb.getAttribute('placeholder')||'').replace(/\\s+/g,' ').trim()||null;
    var sx=w.scrollX,sy=w.scrollY;
    try{pb.scrollIntoView({block:'center',inline:'nearest'});var b2=pb.getBoundingClientRect();
      var hit=d.elementFromPoint(b2.left+Math.min(b2.width/2,40),b2.top+b2.height/2);o.hit=!!(hit&&(hit===pb||pb.contains(hit)));}
    catch(e){o.hit=null;o.hitErr=String(e);}
    try{w.scrollTo(sx,sy);}catch(e){}
    return o;
  }
  // a reload of the page under test: the app boots again (a fresh window), the stubs go back in, the console sink is hooked again
  async function reloadFrame(){
    var w0=W();
    await new Promise(function(res){fr.addEventListener('load',function h(){fr.removeEventListener('load',h);res();});w0.location.reload();});
    await sleep(2500);
    var w2=W();
    sink=hook(w2);
    await waitFor(function(){return !!D().getElementById('tsu');},12000);
    w2.eval('renderAuth=function(){};');
    await sleep(200);
    drain();overlays();
    w2.__probeDataJson=JSON.stringify(DATA);w2.__probeBarsJson=JSON.stringify(BARS);
    w2.eval(__INSTALL__);
  }
  function offenders(d){
    // the outermost elements past the right edge; a fixed one is listed only when nothing in the
    // flow is (the closed trade panel is always parked off the right edge and is not the cause)
    var cw=d.documentElement.clientWidth,res=[],fix=[];
    var all=d.querySelectorAll('body *');
    for(var i=0;i<all.length&&res.length<4;i++){
      var e=all[i],r=e.getBoundingClientRect();
      if(r.width<=0||r.right<=cw+1)continue;
      var p=e.parentElement,pr=p?p.getBoundingClientRect():null;
      if(pr&&pr.right>cw+1)continue;
      var pos=d.defaultView.getComputedStyle(e).position;
      (pos==='fixed'?fix:res).push(e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className?'.'+e.className.trim().split(/\\s+/).join('.'):'')
               +' right='+Math.round(r.right)+(pos!=='static'?' ('+pos+')':''));
    }
    return res.length?res:fix.slice(0,3);
  }
  function sample(cfg){
    var d=D(),w=W(),r={};
    r.innerW=w.innerWidth;
    r.theme=d.documentElement.getAttribute('data-theme');
    r.appLen=(d.getElementById('app')||{innerHTML:''}).innerHTML.length;
    if(cfg.kind==='legacy'){
      // LEDGER step 8 (mistake #14): the legacy TRADES / JOURNAL tabs on a phone must not scroll the page sideways
      r.legacy={tab:w.eval('activeTab'),table:!!d.getElementById('trd-tbl'),journalForm:!!d.getElementById('lt'),
        rows:d.querySelectorAll('#trd-tbl tbody tr.tr-row').length,lessons:d.querySelectorAll('.lesson-card').length};
      var tbl0=d.getElementById('trd-tbl'),box0=tbl0?tbl0.parentElement:null;
      r.legacy.boxScrollW=box0?box0.scrollWidth:null;r.legacy.boxClientW=box0?box0.clientWidth:null;
      r.scrollW=d.documentElement.scrollWidth;r.clientW=d.documentElement.clientWidth;
      if(r.scrollW>r.clientW+1)r.wide=offenders(d);
      r.overlay=overlays();
      return r;
    }
    // markers of the removed previous board: none of them may be in the page, with or without ?oldboards=1; and the flag's name is gone
    r.oldMarks=OLDMARKS.filter(function(s){return !!d.querySelector(s);});
    r.flagConst=(function(){try{return w.eval('typeof LEDGER_OLDBOARDS');}catch(e){return 'error';}})();
    // LEDGER step 11: the board's markup as a digest (the ?oldboards=1 page must draw the same one), the page sections in the order they are drawn, and the own folds
    // as they are drawn (all closed)
    function digest(s){var h1=0xdeadbeef,h2=0x41c6ce57;
      for(var i=0;i<s.length;i++){var c=s.charCodeAt(i);h1=Math.imul(h1^c,2654435761);h2=Math.imul(h2^c,1597334677);}
      h1=Math.imul(h1^(h1>>>16),2246822507)^Math.imul(h2^(h2>>>13),3266489909);h2=Math.imul(h2^(h2>>>16),2246822507)^Math.imul(h1^(h1>>>13),3266489909);
      return (h2>>>0).toString(16)+(h1>>>0).toString(16);}
    var hwrap=d.querySelector('.hm-wrap'),wtop=hwrap?hwrap.getBoundingClientRect().top:0;
    r.boardDigest=hwrap?digest(hwrap.outerHTML):null;
    var secEls=Array.prototype.slice.call(d.querySelectorAll('[data-hmsec]'));
    r.sec=secEls.map(function(e){var b=e.getBoundingClientRect();return {k:e.getAttribute('data-hmsec'),top:Math.round(b.top-wtop),h:Math.round(b.height)};});
    r.secInWrap=secEls.every(function(e){return !!hwrap&&hwrap.contains(e);});
    r.foldsClosed=Array.prototype.map.call(d.querySelectorAll('[data-hmfold]'),function(b){
      var k=b.getAttribute('data-hmfold'),s=b.querySelector('[data-hmsum]'),bb=b.getBoundingClientRect(),sb=s?s.getBoundingClientRect():null;
      return {k:k,exp:b.getAttribute('aria-expanded'),sum:s?(s.textContent||'').replace(/\\s+/g,' ').trim():null,h:Math.round(bb.height),
        sumH:sb?Math.round(sb.height):null,body:!!d.getElementById('hm-fold-'+k)};});
    var acb0=d.querySelector('[data-hmacct-fold]'),acs0=acb0?acb0.querySelector('[data-hmsum]'):null;
    r.acctSum=acs0?(acs0.textContent||'').replace(/\\s+/g,' ').trim():null;
    r.acctBtnH=acb0?Math.round(acb0.getBoundingClientRect().height):null;
    // the PASTE row, read before anything below is clicked: it must be on show at the top of the trade list without a click
    try{r.pasteRow=pasteRead();}catch(e){r.pasteRow={err:String(e&&e.stack?e.stack:e)};}
    // LEDGER step 12: the shared page frame, read before anything below opens a fold and moves the page about
    try{r.fr=frameRead();}catch(e){r.fr={err:String(e&&e.stack?e.stack:e)};}
    // the New York day the seed dated today's trades with (window.__probeSeedDay): the judges use it, not a later read of the clock (see _judge_goal)
    r.seedDay=w.__probeSeedDay||null;
    // LEDGER improvements 1 + 5: the loss bar and the tilt chips, read before anything below is clicked; todayNY = the day the page calls today
    try{r.loss=lossRead();r.todayNY=w.eval('ledgerTodayNY()');}catch(e){r.loss={err:String(e&&e.stack?e.stack:e)};}
    // LEDGER improvement 9: the monthly goal level on REAL's chart and the words line under it, read before anything below is clicked
    try{r.goalChart=goalRead();}catch(e){r.goalChart={err:String(e&&e.stack?e.stack:e)};}
    try{r.filtClick=filtersClick();}catch(e){r.filtClick={err:String(e&&e.stack?e.stack:e)};}
    // LEDGER shared trade list frame (unify step 8): toolbar, day headers with a signed net, rows, five cells on a phone.
    // Measured first, before the folds below are opened and move the page about.
    var fr=d.querySelector('[data-lglist-frame="hm"]');
    r.frameN=d.querySelectorAll('[data-lglist-frame]').length;
    r.frame=!!fr;
    function dayOf(row){var g=row.closest('[data-lgday]');if(g)return g.getAttribute('data-lgday');
      var p=row.previousElementSibling;while(p){if(p.hasAttribute&&p.hasAttribute('data-lgday'))return p.getAttribute('data-lgday');p=p.previousElementSibling;}
      return null;}
    if(fr){
      var txt1=function(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():'';};
      r.mode=fr.getAttribute('data-lgmode');
      r.chipTxt=Array.prototype.map.call(fr.querySelectorAll('[data-lgchip]'),txt1).join(',');
      r.chipOn=Array.prototype.map.call(fr.querySelectorAll('[data-lgchip].active'),txt1).join(',');
      r.viewBtns=Array.prototype.map.call(fr.querySelectorAll('[data-lgview]'),function(b){return b.getAttribute('data-lgview')+(b.getAttribute('aria-pressed')==='true'?'*':'');}).join(',');
      r.searchBox=!!fr.querySelector('input[data-lgsearch]');
      r.count=txt1(fr.querySelector('[data-lgcount]'));
      r.days=Array.prototype.map.call(fr.querySelectorAll('[data-lgday]'),function(g){return g.getAttribute('data-lgday')+'='+txt1(g.querySelector('.lg-tl-daynet'));});
      r.frameRows=fr.querySelectorAll('[data-lgtrade]').length;
      var ov=fr.querySelector('[data-lgtrade="probe_o1"]');r.ovDay=ov?dayOf(ov):null;
      var row1=fr.querySelector('[data-lgtrade]'),vis=0;
      if(row1)Array.prototype.forEach.call(row1.children,function(c){if(w.getComputedStyle(c).display!=='none')vis++;});
      r.visCells=vis;
      var wrapEl=d.querySelector('.hm-wrap'),fb=fr.getBoundingClientRect(),wb=wrapEl?wrapEl.getBoundingClientRect():null;
      r.listTop=wb?Math.round(fb.top-wb.top):null;
      r.rowTop=(wb&&row1)?Math.round(row1.getBoundingClientRect().top-wb.top):null;
      r.viewH=w.innerHeight;
    }
    var wrap0=d.querySelector('.hm-wrap'),wb0=wrap0?wrap0.getBoundingClientRect():null,fc0=d.getElementById('hm-feed-container');
    r.feedTop=(wb0&&fc0)?Math.round(fc0.getBoundingClientRect().top-wb0.top):null;
    // the AI ASSESSMENT is a closed fold and the account list is one line on a phone (mistake #12)
    var aib=d.querySelector('[data-hmai-fold]');
    r.aiFold=aib?{closed:aib.getAttribute('aria-expanded')==='false',out:!!d.getElementById('overview-ai-output')}:null;
    var acb=d.querySelector('[data-hmacct-fold]'),acl=d.querySelector('.hm-sec-acct .lg-list');
    r.acctFold=acb?{btn:w.getComputedStyle(acb).display,list:acl?w.getComputedStyle(acl).display:null}:null;
    // the frame's own table box must not scroll sideways (SIMPLE fits the row), rows in close order, the deposit row
    var tb2=d.querySelector('table.lg-tl-table'),bx2=tb2?tb2.parentElement:null;
    r.tblBox=bx2?{sw:bx2.scrollWidth,cw:bx2.clientWidth,simple:tb2.classList.contains('hm-simple')}:null;
    r.order=Array.prototype.map.call(d.querySelectorAll('[data-lglist-frame="hm"] [data-lgtrade]'),function(e){return e.getAttribute('data-lgtrade');});
    r.depositRows=d.querySelectorAll('[data-lglist-frame="hm"] .hm-row-static').length;
    // each deposit / withdrawal row: the day it sits under, its title and the amount as printed (a withdrawal is negative)
    r.depRows=Array.prototype.map.call(d.querySelectorAll('[data-lglist-frame="hm"] .hm-row-static'),function(e){
      var dy=e.closest('[data-lgday]');
      return [dy?dy.getAttribute('data-lgday'):null,((e.querySelector('.l1')||{}).textContent||'').trim(),((e.querySelector('.r1')||{}).textContent||'').trim()];});
    var ms=d.getElementById('hm-missed');
    r.missed=!!ms;
    r.missedRows=ms?ms.querySelectorAll('tr[data-hmmissed]').length:-1;
    var fc=d.getElementById('hm-feed-container');
    r.feed=!!fc;
    if(cfg.view==='table'){
      var tb=fc?fc.querySelector('table.hm-dtable'):null;
      r.ledgerKind=tb?(tb.classList.contains('hm-simple')?'simple':'full'):'';
      r.ledgerRows=tb?tb.querySelectorAll('tbody tr[data-hmid]').length:0;
    }else{
      // the shared frame's LIST rows
      r.ledgerKind=fc&&fc.querySelector('.hm-row[data-hmid],.lg-tl-row[data-lgtrade]')?'feed':'';
      r.ledgerRows=fc?fc.querySelectorAll('.hm-row[data-hmid],.lg-tl-row[data-lgtrade]').length:0;
    }
    // LEDGER shared hero + range pills (unify step 4): the big number, the today line, the six pills
    var hv=d.getElementById('hm-hero-value'),ht=d.getElementById('hm-hero-today');
    // LEDGER redesign step 9: the big number carries a small 'net equity' word beside it, so the FIGURE is read without it and
    // the word is read on its own (the same shape the WEBULL board's probe uses)
    r.heroBig=hv?(function(){var c=hv.cloneNode(true);[].forEach.call(c.querySelectorAll('.qbx-hero-qual'),function(x){x.parentNode.removeChild(x);});return (c.textContent||'').trim();})():null;
    r.heroQual=hv?(function(){var e=hv.querySelector('[data-hmheroqual]');return e?(e.textContent||'').trim()+'|'+(e.getAttribute('data-hmheroqual')||''):null;})():null;
    r.heroOpenLine=(function(){var e=d.getElementById('hm-hero-under');return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;})();
    // owner 11-21 (ONE HERO GRID): today and the range line are rows of the one hero grid under the big number
    r.heroTodayInline=!!(d.querySelector('.lg-hero-one .lg-hero-grid #hm-hero-today')&&d.querySelector('.lg-hero-one .lg-hero-grid #hm-hero-delta'));
    r.heroToday=ht?(ht.textContent||'').replace(/\\s+/g,' ').trim():null;
    r.heroCols=(function(){var g=d.querySelector('.lg-hero .lg-hero-grid');if(!g)return null;
      var L=function(s){return [].map.call(g.querySelectorAll(s),function(c){return Math.round(c.getBoundingClientRect().left*10)/10;});};
      return {v:L('.lg-hl-v'),p:L('.lg-hl-p'),l:L('.lg-hl-l'),big:hv?Math.round(hv.getBoundingClientRect().left*10)/10:null};})();
    // LEDGER redesign step 2: the range pills ride on the chart's one control row (.lg-chart-row) now, not a row of their own
    r.pills=Array.prototype.map.call(d.querySelectorAll('.lgc-col [data-hmrange]'),function(b){return b.getAttribute('data-hmrange');}).join(',');
    // LEDGER shared equity chart (unify step 5): real height on every width, dates and a price scale
    var csv=d.querySelector('#hm-chart-wrap svg');
    // the DRAWN height: a viewBox scaled down to fit a narrow box draws a short band in a tall box (the old phone bug)
    r.chartH=0;
    if(csv){var cr=csv.getBoundingClientRect(),vb=(csv.getAttribute('viewBox')||'').split(/[ ,]+/).map(Number);
      r.chartH=Math.round(vb.length===4&&vb[2]>0&&vb[3]>0?vb[3]*Math.min(cr.width/vb[2],cr.height/vb[3]):cr.height);}
    r.chartDates=csv?csv.querySelectorAll('[data-lgdate]').length:0;
    r.chartTicks=csv?csv.querySelectorAll('[data-lgtick]').length:0;
    r.chartPctTicks=csv?csv.querySelectorAll('[data-lgpcttick]').length:0;
    // LEDGER shared stats strip (unify step 6): four tiles in order, drawdown positive, the More stats fold opens
    r.stats=Array.prototype.map.call(d.querySelectorAll('#hm-stat-strip [data-lgstat]'),function(e){
      var v=e.querySelector('.lg-stat-val');return e.getAttribute('data-lgstat')+'='+(v?(v.textContent||'').trim():'');});
    var mb=d.querySelector('[data-lgmore="hm"]');
    r.moreGroups='';
    if(mb){mb.click();
      r.moreGroups=Array.prototype.map.call(d.querySelectorAll('#hm-more [data-lgmsgroup]'),function(g){return g.getAttribute('data-lgmsgroup');}).join(',');
      // LEDGER improvements 3 + 6: the rows of the entry quality and what works groups, and the account in view they are scoped to
      r.moreRows={};Array.prototype.forEach.call(d.querySelectorAll('#hm-more [data-lgmsgroup]'),function(g){var gt=g.getAttribute('data-lgmsgroup');
        if(/^(Entry quality|Setups|Grades|Discipline|Missed trades|Fees)/.test(gt))r.moreRows[gt]=Array.prototype.map.call(g.querySelectorAll('.lg-ms-row'),function(x){
          var l=x.querySelector('.l'),v=x.querySelector('.v');return [((l||{}).textContent||'').replace(/\\s+/g,' ').trim(),((v||{}).textContent||'').replace(/\\s+/g,' ').trim()];});});
      // LEDGER redesign step 3: the time-of-day strip is a MORE STATS group now (slot, title, bar drawn) with its outside-the-session line
      r.tod=Array.prototype.map.call(d.querySelectorAll('#hm-more [data-hmtod] [data-hmtodslot]'),function(x){return [x.getAttribute('data-hmtodslot'),x.getAttribute('title')||'',!!x.querySelector('i')];});
      r.todOff=((d.querySelector('#hm-more [data-hmtodoff]')||{}).textContent||'').replace(/\\s+/g,' ').trim();
      r.todInCal=d.querySelectorAll('#hm-cal [data-hmtod]').length;
      try{r.msBroker=d.defaultView.eval('typeof activeBroker!=="undefined"?activeBroker:null')||'';}catch(_e){r.msBroker='?';}
      r.goal=!!d.querySelector('[data-hmgoal]');
      var mb2=d.querySelector('[data-lgmore="hm"]');if(mb2)mb2.click();}
    // LEDGER shared calendar (unify step 7): the fold opens, the month's day counts add up to its header, and
    // tapping a day in the feed flashes that day's group
    var cf=d.querySelector('[data-lgcalfold="hm"]');
    r.cal=null;
    // owner 11-17: from 1100 px the calendar is always open with no fold row; on a phone it keeps its fold
    if(cf||d.querySelector('[data-lgcal="hm"].lg-cal')){var wasOpen=!cf||cf.getAttribute('aria-expanded')==='true';
      if(!wasOpen){cf.click();}
      var cg=d.querySelector('[data-lgcal="hm"].lg-cal'),c={days:0,sumN:0,hdN:null};
      if(cg){var ds=cg.querySelectorAll('[data-lgcalday]');c.days=ds.length;
        Array.prototype.forEach.call(ds,function(b){var n=b.querySelector('.n');c.sumN+=n?parseInt(n.textContent,10)||0:0;});
        var sm=(cg.querySelector('.lg-cal-sum')||{textContent:''}).textContent.match(/(\\d+) trades?/);c.hdN=sm?+sm[1]:0;
        c.cells=cg.querySelectorAll('.lg-cal-grid > *').length;
        if(ds.length&&(cfg.view!=='table'||r.frame)){var pick=ds[ds.length-1].getAttribute('data-lgcalday');ds[ds.length-1].click();
          var g=d.querySelector('#hm-feed-container [data-hmday="'+pick+'"],#hm-feed-container [data-lgday="'+pick+'"]');c.jump=!!(g&&g.classList.contains('lg-flash'));}}
      r.cal=c;
      if(!wasOpen){var cf2=d.querySelector('[data-lgcalfold="hm"]');if(cf2)cf2.click();}}
    // LEDGER step 11: every own fold opens on a click and shows its content, then closes again
    r.foldOpen={};
    function ownBtn(k){return d.querySelector('[data-hmfold="'+k+'"]');}
    OWN.forEach(function(k){
      var o={},b=ownBtn(k);o.btn=!!b;
      if(b){
        b.click();
        var b2=ownBtn(k),body=d.getElementById('hm-fold-'+k);
        o.exp=b2?b2.getAttribute('aria-expanded'):null;o.body=!!body;o.len=body?(body.innerHTML||'').trim().length:0;
        if(k==='missed'){var ms1=d.getElementById('hm-missed');o.missed=!!ms1;o.missedRows=ms1?ms1.querySelectorAll('tr[data-hmmissed]').length:-1;o.add=!!d.getElementById('hm-missed-add');}
        if(k==='deps'){o.strip=!!d.querySelector('.hm-ledger-strip');o.chips=d.querySelectorAll('.hm-ledger-chip').length;
          // each chip: its date and its signed amount (a withdrawal is a negative chip)
          o.chipList=Array.prototype.map.call(d.querySelectorAll('.hm-ledger-chip'),function(c){return [((c.children[0]||{}).textContent||'').trim(),((c.children[1]||{}).textContent||'').trim()];});}
        if(k==='ai'){var ao=d.getElementById('overview-ai-output');o.out=!!ao;o.text=ao?(ao.textContent||'').trim().slice(0,60):'';o.refresh=!!d.querySelector('#hm-fold-ai .btn-d');}
        if(k==='journal'){o.form=!!d.getElementById('hm-journal-form');o.entries=d.querySelectorAll('.lesson-card').length;o.save=!!d.getElementById('hladd');}
        var b3=ownBtn(k);if(b3)b3.click();
        var b4=ownBtn(k);o.back=b4?b4.getAttribute('aria-expanded'):null;o.bodyGone=!d.getElementById('hm-fold-'+k);
      }
      r.foldOpen[k]=o;
    });
    // the phone account line (the strategy / account list slot): one line that opens the list on a click and closes it again
    r.acctOpen=null;
    var ab1=d.querySelector('[data-hmacct-fold]');
    if(ab1&&w.getComputedStyle(ab1).display!=='none'){
      ab1.click();
      var ab2=d.querySelector('[data-hmacct-fold]'),al2=d.querySelector('.hm-sec-acct .lg-list');
      r.acctOpen={exp:ab2?ab2.getAttribute('aria-expanded'):null,list:al2?w.getComputedStyle(al2).display:null};
      if(ab2)ab2.click();
      var ab3=d.querySelector('[data-hmacct-fold]'),al3=d.querySelector('.hm-sec-acct .lg-list');
      r.acctOpen.back=ab3?ab3.getAttribute('aria-expanded'):null;r.acctOpen.listBack=al3?w.getComputedStyle(al3).display:null;
    }
    // all five open: the board's own media rules use only the house widths, and under MONO nothing has a hue
    OWN.forEach(function(k){var b=ownBtn(k);if(b&&b.getAttribute('aria-expanded')!=='true')b.click();});
    try{r.bp=bpScan();}catch(e){r.bp={err:String(e&&e.stack?e.stack:e)};}
    if(cfg.theme==='mono'){var hw=d.querySelector('.hm-wrap');r.hue=hw?hueScan(hw):null;}
    OWN.forEach(function(k){var b=ownBtn(k);if(b&&b.getAttribute('aria-expanded')==='true')b.click();});
    // the legend under the chart (P&L view, two brokers): each name is one short line - a chart-size rule once
    // made every swatch 260px tall. Switch to P&L, measure, switch back to the case's own view (EQUITY, or P&L for a 'chartMode' case).
    W().eval("homeChartMode='pnl';renderApp();");
    var lgb=d.querySelectorAll('[data-hmsec="chart"] .lg-legend [data-lgline]');r.legendN=lgb.length;
    // v91.70: the P&L view's % axis - one % label per $ grid line when one base fits the range (no deposit inside it), else none
    (function(){var sv=d.querySelector('#hm-chart-wrap svg');r.pnlPct={want:!!W().eval('(function(){var b0=_hmWindowStartEquity(homeRange),b=_hmPnlPctBase(homeRange);return !!(b&&Math.abs(Math.abs(b0)-b)<0.005);})()'),
      pct:sv?sv.querySelectorAll('[data-lgpcttick]').length:0,usd:sv?sv.querySelectorAll('[data-lgtick]').length:0};})();
    r.legendH=Math.max.apply(null,[0].concat(Array.prototype.map.call(lgb,function(b){return Math.round(b.getBoundingClientRect().height);})));
    // DAILY toggle (owner GO 11-16): clicking it draws one bar per close day and the running total line, then back
    var dbt=d.querySelector('#hm-mode-toggle [data-hmmode="daily"]');r.daily={btn:!!dbt};
    r.daily.first=((d.querySelector('#hm-mode-toggle button')||{}).getAttribute||function(){return null;}).call(d.querySelector('#hm-mode-toggle button'),'data-hmmode');
    var cside=d.querySelector('[data-lgframe-top="hm"] [data-hmsec="cal"]');r.daily.calSide=!!cside;
    if(cside&&W().innerWidth>=1100){var cb=cside.getBoundingClientRect(),cw=d.querySelector('#hm-chart-wrap').getBoundingClientRect();r.daily.calRight=cb.left>=cw.right-1;}
    if(dbt){dbt.click();var dsv=d.querySelector('#hm-chart-wrap svg[data-hmdaily]');r.daily.bars=dsv?dsv.querySelectorAll('rect').length:0;
      r.daily.chk=__lgDailyCheck(d.querySelector('#hm-chart-wrap'),'hmdaily');
      r.daily.line=!!(dsv&&dsv.querySelector('path'));r.daily.yLab=dsv?dsv.querySelectorAll('[data-hmdaily-y]').length:0;r.daily.xLab=dsv?dsv.querySelectorAll('[data-hmdaily-x]').length:0;var ar=dsv&&dsv.querySelector('[data-hmdaily-area]'),gs=dsv?[].map.call(dsv.querySelectorAll('#hm-daily-fill stop'),function(x){return x.getAttribute('stop-color');}):[];r.daily.area=!!ar&&(ar.getAttribute('fill')||'').indexOf('url(#hm-daily-fill)')===0;r.daily.stops=gs.join(',');r.daily.days=Object.keys(W().eval('(function(){var b={};_hmTradesInRange(bScope(trades),homeRange).forEach(function(t){b[ledgerCloseDay(t)]=1;});return b;})()')).length;}
    W().eval('homeChartMode='+JSON.stringify(cfg.chartMode||'equity')+';renderApp();');
    // LEDGER step 9: while nothing is open the shared trade panel is not in the page at all (no node, no layer); that is also what keeps a closed
    // panel from taking room or widening the page (LEDGER mistake #13)
    r.panelsInDom=d.querySelectorAll('.lg-panel,.lg-panel-layer').length;
    // LEDGER shared account list (unify step 10): ALL + one row per broker, the tab-row ACCOUNT pill gone on LEDGER,
    // and tapping a broker row scopes the board (the hero label names it), then ALL again
    var lr=d.querySelectorAll('[data-lglist="hm"] [data-lgrow]');r.acctRows=lr.length;
    r.acctSel=(d.querySelector('[data-lglist="hm"] [data-lgrow].sel')||{getAttribute:function(){return null;}}).getAttribute('data-lgrow');
    r.acctPill=Array.prototype.some.call(d.querySelectorAll('button'),function(b){return /setBroker\\(/.test(b.getAttribute('onclick')||'');});
    var nb=d.querySelector('[data-lglist="hm"] [data-lgrow="NinjaTrader"]');r.acctScoped=null;
    r.lossNinja=null;
    if(nb){nb.click();var hl=d.getElementById('hm-hero-label');r.acctScoped=hl?(hl.textContent||'').indexOf('NINJATRADER')>=0:false;
      r.lossNinja=lossRead();      // today's losses are NinjaTrader's: the bar and the chips read the same with that account in view
      var ab=d.querySelector('[data-lglist="hm"] [data-lgrow=""]');if(ab)ab.click();}
    // ... and with Webull in view none of them counts: an empty bar, no tilt chip
    var wbr=d.querySelector('[data-lglist="hm"] [data-lgrow="Webull"]');r.lossWebull=null;
    if(wbr){wbr.click();r.lossWebull=lossRead();var abw=d.querySelector('[data-lglist="hm"] [data-lgrow=""]');if(abw)abw.click();}
    r.scrollW=d.documentElement.scrollWidth;
    r.clientW=d.documentElement.clientWidth;
    if(r.scrollW>r.clientW+1)r.wide=offenders(d);
    r.overlay=overlays();
    return r;
  }
  async function runCase(nm,cfg){
    var r={};
    await setVp(cfg.vp);
    drain();
    // LEDGER improvement 9: a case's depNow deposit is seeded only for the second read below, so no check of the sample sees it
    var c0=Object.assign({},cfg);delete c0.depNow;
    try{r.call=seed(c0);}catch(e){r.call='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);   // deferred work (hold check, chart wiring) gets to run, and to throw
    try{Object.assign(r,sample(cfg));}catch(e){r.sampleErr=String(e&&e.stack?e.stack:e);}
    Object.assign(r,drain());
    // ... and then (goal/laptop/glass) seeded again WITH a deposit of depNow dated today, and only the month goal level read: its title and height
    if(cfg.depNow>0){
      try{r.depCall=seed(cfg);}catch(e){r.depCall='ERR '+(e&&e.stack?e.stack:e);}
      await sleep(150);
      try{r.goalDep=goalRead();r.goalDepDay=W().__probeSeedDay||null;}catch(e){r.goalDep={err:String(e&&e.stack?e.stack:e)};}
      r.goalDepNoise=drain();r.goalDepNoise.overlay=overlays();
    }
    // ... and (goal/laptop/account) seeded again with ONE account in view (broker: activeBroker) and a deposit of dep dated today on ANOTHER
    // account (depBroker), and only the month goal level read: that deposit is out of view. The next seed puts every account back in view.
    if(cfg.acctNow){
      var ca=Object.assign({},c0,{broker:cfg.acctNow.broker,depNow:cfg.acctNow.dep,depBroker:cfg.acctNow.depBroker});
      try{r.acctCall=seed(ca);}catch(e){r.acctCall='ERR '+(e&&e.stack?e.stack:e);}
      await sleep(150);
      try{r.goalAcct=goalRead();r.goalAcctDay=W().__probeSeedDay||null;r.goalAcctBroker=W().eval('activeBroker');}
      catch(e){r.goalAcct={err:String(e&&e.stack?e.stack:e)};}
      r.goalAcctNoise=drain();r.goalAcctNoise.overlay=overlays();
    }
    out.cases[nm]=r;
  }
  function q(sel){return D().querySelector(sel);}
  function txt(sel){var e=q(sel);return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;}
  async function step(res,name,fn){
    var st={};
    try{await fn(st);}catch(e){st.threw=String(e&&e.stack?e.stack:e);}
    await sleep(60);
    Object.assign(st,drain());
    st.overlay=overlays();
    res.steps[name]=st;
  }
  async function interact(nm,I){
    var w=W(),res={steps:{}};
    await setVp(I.vp);
    drain();
    try{res.seed=seed({vp:I.vp,theme:I.theme,missed:2,view:I.view,ledger:I.ledger});}
    catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    Object.assign(res,{seedErr:drain()});
    // 1. a futures trade's panel: the chart draws and the POINTS block shows the score
    await step(res,'panel',async function(st){
      w.eval('homeSheetId='+JSON.stringify(I.tid)+';renderApp();');
      st.drew=await waitFor(function(){
        var b=q('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody]'),inf=q('.lg-panel[data-lgpanel="hm"] [data-rtcandlesinfo]');
        return b&&b.querySelector('svg')&&inf&&(inf.textContent||'').trim();},6000);
      st.open=!!q('.lg-panel[data-lgpanel="hm"]');
      st.body=txt('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody]');
      if(st.body&&st.body.length>160)st.body=st.body.slice(0,160);
      st.info=txt('.lg-panel[data-lgpanel="hm"] [data-rtcandlesinfo]');
      var s=q('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody] svg');st.svg0=s?s.outerHTML.length:0;
      res._svg0=s?s.outerHTML:'';
      st.points=txt('.lg-panel[data-lgpanel="hm"] .hm-sheet-points');
      if(st.points)st.points=st.points.slice(0,80);
    });
    // 2. zoom out, then DAY: each redraws (on a timer when frames do not run), neither throws
    await step(res,'zoom',async function(st){
      var o=q('.lg-panel[data-lgpanel="hm"] [data-rtz="out"]'),dy=q('.lg-panel[data-lgpanel="hm"] [data-rtz="day"]');
      st.buttons=(o?1:0)+(dy?1:0);
      if(o)o.click();
      await sleep(120);
      st.infoOut=txt('.lg-panel[data-lgpanel="hm"] [data-rtcandlesinfo]');
      if(dy)dy.click();
      await sleep(120);
      st.infoDay=txt('.lg-panel[data-lgpanel="hm"] [data-rtcandlesinfo]');
      var s=q('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody] svg');
      st.svg=!!s;
      st.redrew=!!(s&&res._svg0&&s.outerHTML!==res._svg0);
    });
    delete res._svg0;
    // 2b. the full CANDLES viewer for the same trade (opened directly: a phone's chart icon routes to the panel above). Since row 75
    // step 2 it is the SHARED Lightweight Charts viewer ([data-lwchart], window.lwTradeChart): the bars it got are read off
    // window._lwState().range - set as soon as the bars land, with or without the chart library (a headless run may have no CDN) -
    // and must be the trade doc's own bars (the panel already read that doc: no second read). The old SVG viewer must NOT open.
    await step(res,'viewer',async function(st){
      var row=w.eval('(window._hmCandleRows||[]).find(function(q){return String(q._tid)==='+JSON.stringify(I.tid)+';})||null');
      st.row=!!row;if(!row)return;
      var rb=null;try{rb=await w._rtBarsForTrade(row,'1m');}catch(e){}
      if(rb&&rb.bars&&rb.bars.length){var lo=null,hi=null;rb.bars.forEach(function(b){if(lo==null||b.l<lo)lo=b.l;if(hi==null||b.h>hi)hi=b.h;});st.want=[lo,hi];}
      var mc0=w._mcTrade;st.mcHas=typeof mc0==='function';st.mc=[];
      w._mcTrade=function(s){st.mc.push(String((s&&s.trade&&s.trade._tid)||''));return true;};
      w._openTradeCandles(row,null,{B:{},all:function(){return [row];},order:function(){return [row];}});await sleep(40);st.mcLw=!!q('[data-lwchart]');
      w._mcTrade=null;
      var reads0=w.__probeBarReads||0;
      w._openTradeCandles(row,null,{B:{},all:function(){return [row];},order:function(){return [row];}});
      var lw=null,k;for(k=0;k<60&&!(lw&&lw.range);k++){await sleep(50);lw=(w._lwState&&q('[data-lwchart]'))?w._lwState():null;}
      // 10s / 30s (owner 11-21): wait until the chart knows whether the trade has 10-second bars, then read the opening size and the buttons
      for(k=0;k<60&&lw&&!lw.has10&&/^loading/.test(lw.why10||'');k++){await sleep(50);lw=w._lwState();}
      var tfb=function(v){var b=q('[data-lwtf="'+v+'"]');return b?{shown:b.style.display!=='none',off:b.getAttribute('aria-disabled')==='true',title:b.getAttribute('title')||''}:null;};
      st.rowTf=row._tf;st.tf=lw?lw.tf:null;st.has10=lw?lw.has10:null;st.b10=tfb('10s');st.b30=tfb('30s');st.b1=tfb('1m');
      if(lw&&lw.chart&&st.b30&&!st.b30.off){q('[data-lwtf="30s"]').click();await sleep(250);var l3=w._lwState();st.after30=l3?{tf:l3.tf,bars:l3.bars}:null;
        var stt=q('[data-lwstatus]');st.status30=stt?(stt.textContent||'').slice(0,120):'';}
      st.lw=!!q('[data-lwchart]');st.old=!!q('#chart-body');
      st.range=lw&&lw.range?[lw.range.lo,lw.range.hi]:null;st.src=lw?lw.src:null;st.err=lw?lw.err:null;st.no=lw?lw.no:null;
      st.title=txt('[data-lwtitle]');st.sub=txt('[data-lwsub]');if(st.sub)st.sub=st.sub.slice(0,200);
      st.reads=(w.__probeBarReads||0)-reads0;
      var bx=q('[data-lwchart]');st.boxR=bx?Math.round(bx.getBoundingClientRect().right):0;st.vw=w.innerWidth;
      st.scrollW=D().documentElement.scrollWidth;st.clientW=D().documentElement.clientWidth;
      try{if(w._lwClose)w._lwClose();}catch(e){st.closeThrew=String(e);}
      var cl=q('#chart-close');if(cl)cl.click();
      await sleep(60);
      st.closed=!q('[data-lwchart]')&&!q('#chart-body');
      // the same trade marked 10s but with NO 10-second bars on its doc (published after 06-23, and one dated before the capture began):
      // it must open on 1m, and the 10s button is shown greyed with the reason on hover
      var src0=w._rtBarsSource;
      w._rtBarsSource=async function(tid){if(!/^probe_(no10|old10)$/.test(String(tid)))return src0(tid);
        var d=await src0(I.tid);if(d)delete d.b10s;return d;};
      st.no10={};
      for(var ci=0;ci<2;ci++){var kind=ci?'old10':'no10';
        var cl2=Object.assign({},row,{_tid:'probe_'+kind,_no:'RT:probe_'+kind,_tf:'10s',_etS:null,_xtS:null});
        if(ci){cl2._et='2026-05-15 09:40';cl2._xt2='2026-05-15 09:44';}
        if(!cl2)continue;
        w._openTradeCandles(cl2,null,{B:{},all:function(){return [cl2];},order:function(){return [cl2];}});
        var l2=null;for(k=0;k<80;k++){await sleep(50);l2=(w._lwState&&q('[data-lwchart]'))?w._lwState():null;if(l2&&l2.no==='RT:probe_'+kind&&l2.range&&!/^loading/.test(l2.why10||''))break;}
        st.no10[kind]={tf:l2?l2.tf:null,want:l2?l2.tfWant:null,has10:l2?l2.has10:null,why:l2?l2.why10:null,b10:tfb('10s')};
        try{if(w._lwClose)w._lwClose();}catch(e){}await sleep(40);}
      w._rtBarsSource=src0;w._mcTrade=mc0;
    });
    // 3. a SHOULD HAVE TRADED entry's panel
    await step(res,'missedPanel',async function(st){
      w.eval('homeSheetId='+JSON.stringify('missed:'+I.mid)+';renderApp();');
      st.drew=await waitFor(function(){
        var b=q('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody]');return b&&b.querySelector('svg');},6000);
      st.open=!!q('.lg-panel[data-lgpanel="hm"]');
      st.sym=txt('.lg-panel[data-lgpanel="hm"] [data-lgpanel-sym]');
      st.sub=txt('.lg-panel[data-lgpanel="hm"] [data-lgpanel-sub]');
      st.points=txt('.lg-panel[data-lgpanel="hm"] .hm-sheet-points');
      if(st.points)st.points=st.points.slice(0,80);
      st.body=txt('.lg-panel[data-lgpanel="hm"] [data-rtcandlesbody]');
      if(st.body&&st.body.length>160)st.body=st.body.slice(0,160);
    });
    // 4. + ADD opens the form; SAVE with the fields empty explains itself and writes nothing
    await step(res,'addForm',async function(st){
      w.eval('homeSheetId=null;renderApp();');
      await sleep(60);
      var mf0=q('[data-hmfold="missed"]');st.missedFold=!!mf0;
      if(mf0&&mf0.getAttribute('aria-expanded')!=='true'){mf0.click();await sleep(60);}
      var add=q('#hm-missed-add');st.addBtn=!!add;
      if(add)add.click();
      await sleep(80);
      st.form=!!q('#hm-missed-form');
      st.msg0=txt('#hmmf-msg');
      var sv=q('#hmmf-save');st.saveBtn=!!sv;
      if(sv)sv.click();
      await sleep(120);
      st.form2=!!q('#hm-missed-form');
      st.msg=txt('#hmmf-msg');
      st.writes=JSON.parse(w.eval('JSON.stringify(window.__probeWrites)'));
    });
    // 5. the PASTE row (owner 2026-10-10: always on show at the top of the trade list): typed text + Enter and a paste each file at once and the note
    //    shows right under the box; a real link asks FILE ON / HOLD / SHOULD HAVE TRADED right under the box, and each answer works
    await step(res,'paste',async function(st){
      function reset(){w.eval('window._hmPasteNote=null;window._hmPasteLast=null;window._hmPasteAsk=null;window._hmMissedEdit=null;homeSheetId=null;renderApp();');
        try{w.localStorage.removeItem('el_paste_hold');}catch(e){}}
      function writes(){return JSON.parse(w.eval('JSON.stringify(window.__probeWrites)'));}
      function data(){return JSON.parse(w.eval('JSON.stringify(window.__probeData)'));}
      // the message row: on show, right under the box, above the first trade row and inside no fold (and no PASTE fold header anywhere)
      function msgRead(){
        var m=q('#hm-paste-msg'),pb=q('#hm-paste-chart'),fr=q('[data-lglist-frame="hm"]'),row1=fr?fr.querySelector('[data-lgtrade]'):null,o={msg:!!m,box:!!pb};
        if(m){var mb=m.getBoundingClientRect();o.shown=mb.width>0&&mb.height>0&&w.getComputedStyle(m).visibility!=='hidden';
          o.text=(m.textContent||'').replace(/\\s+/g,' ').trim().slice(0,160);
          if(pb)o.gap=Math.round(mb.top-pb.getBoundingClientRect().bottom);
          o.aboveRow=row1?Math.round(row1.getBoundingClientRect().top-mb.bottom):null;
          o.inFold=!!m.closest('[data-hmfold],.hm-fold-body,.hm-own,details,[hidden]');}
        o.foldHd=!!q('[data-hmfold="paste"]');
        return o;}
      reset();await sleep(40);
      // a. typed text (not a link) + Enter files it: the note says so under the box
      var pb=q('#hm-paste-chart');st.box0=!!pb;
      if(pb){pb.value='not a link';pb.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));}
      await sleep(120);
      st.enter=msgRead();
      // b. a paste files at once, no Enter
      reset();await sleep(40);
      pb=q('#hm-paste-chart');
      if(pb){pb.value='still not a link';pb.dispatchEvent(new Event('paste',{bubbles:true}));}
      await sleep(150);
      st.pasted=msgRead();
      // c. a real link on a futures day: the question shows under the box and nothing is written yet
      reset();await sleep(40);
      w.eval('window.__probeWrites.length=0;window.__probeData.length=0;');
      await w.hmFileChartLink(PASTE);await sleep(80);
      st.ask=msgRead();
      st.askBtns={file:!!q('#hm-paste-msg #hm-paste-file'),hold:!!q('#hm-paste-msg #hm-paste-hold'),missed:!!q('#hm-paste-msg #hm-paste-missed'),pick:!!q('#hm-paste-msg #hm-paste-pick')};
      st.writesAsk=writes();
      // d. HOLD answers it: the held note under the box, the link kept on this device; dismissed, the held line (drop it) shows; drop it clears it
      var hb=q('#hm-paste-hold');st.holdBtn=!!hb;if(hb){hb.click();await sleep(100);}
      st.held=msgRead();st.holdLs=!!w.localStorage.getItem('el_paste_hold');
      var px=q('#hm-paste-x');if(px){px.click();await sleep(80);}
      st.heldLine=msgRead();st.dropBtn=!!q('#hm-paste-msg #hm-hold-drop');
      var dr=q('#hm-hold-drop');if(dr){dr.click();await sleep(80);}
      st.dropped={msg:!!q('#hm-paste-msg'),ls:!!w.localStorage.getItem('el_paste_hold')};
      st.writesHold=writes();
      // e. FILE ON answers it: the link is saved on that trade and the note with UNDO shows under the box; UNDO takes the link off again
      reset();await sleep(40);
      await w.hmFileChartLink(PASTE);await sleep(80);
      w.eval('window.__probeWrites.length=0;window.__probeData.length=0;');
      st.target=w.eval('(window._hmPasteAsk||{}).id||null');
      var fb=q('#hm-paste-file');st.fileBtn=!!fb;if(fb){fb.click();await sleep(150);}
      st.filed=msgRead();st.undoBtn=!!q('#hm-paste-msg #hm-paste-undo');st.fileData=data();
      var ub=q('#hm-paste-undo');if(ub){ub.click();await sleep(150);}
      st.undone=msgRead();st.undoData=data();
      // f. SHOULD HAVE TRADED opens the form with the link filled in, and writes nothing
      reset();await sleep(40);
      w.eval('window.__probeWrites.length=0;window.__probeData.length=0;');
      await w.hmFileChartLink(PASTE);await sleep(80);
      var b=q('#hm-paste-msg #hm-paste-missed');st.missedBtn=!!b;
      if(b){b.click();await sleep(150);}
      st.form=!!q('#hm-missed-form');
      var u=q('#hmmf-url');st.url=u?u.value:null;
      st.writes=writes();
      w.eval('window.__probeWrites.length=0;window.__probeData.length=0;');
      reset();await sleep(40);
    });
    // 6. LEDGER step 8, the shared trade list frame: the chips (a $0 trade is neither a win nor a loss), the search
    //    box, BY DAY, LIST | TABLE (remembered per board) and SIMPLE | FULL
    await step(res,'frame',async function(st){
      function fr1(){return q('[data-lglist-frame="hm"]');}
      function ids(){var f=fr1();return f?Array.prototype.map.call(f.querySelectorAll('[data-lgtrade]'),function(e){return e.getAttribute('data-lgtrade');}).sort():null;}
      function mode(){var f=fr1();return f?f.getAttribute('data-lgmode'):null;}
      function ls(k){try{return w.localStorage.getItem(k);}catch(e){return 'ERR';}}
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeFeedMode="trade";homeView="feed";renderApp();');
      st.chips={};
      ['WINS','LOSSES','LONG','SHORT','FUTURES','STOCKS','ALL'].forEach(function(c){
        var b=q('[data-lgchip="'+c+'"]');if(b){b.click();st.chips[c]=ids();}else st.chips[c]=null;});
      var inp=q('#hm-search');st.searchBox=!!inp;
      if(inp){inp.focus();inp.value='aapl';inp.dispatchEvent(new Event('input',{bubbles:true}));}
      st.searchInstant=ids();            // P1: the keystroke alone must not have rebuilt the board yet
      await sleep(300);                  // ... the rebuild comes once the typing pauses (LEDGER_SEARCH_DEBOUNCE_MS)
      st.search=ids();
      st.searchFocus=(D().activeElement&&D().activeElement.id)||'';
      inp=q('#hm-search');
      if(inp){inp.value='';inp.dispatchEvent(new Event('input',{bubbles:true}));}
      await sleep(300);
      st.searchCleared=(ids()||[]).length;
      var bd=q('[data-hmfeed="day"]');st.byDayBtn=!!bd;
      if(bd){bd.click();var f1=fr1();st.byDayDays=f1?f1.querySelectorAll('[data-lgday]').length:-1;st.byDayTrades=f1?f1.querySelectorAll('[data-lgtrade]').length:-1;}
      var bt=q('[data-hmfeed="trade"]');if(bt)bt.click();
      var tbn=q('[data-lgview="table"]');st.viewBtn=!!tbn;
      if(tbn)tbn.click();
      st.modeTable=mode();st.savedTable=ls('el_lg_view_hm');
      var fl=q('[data-hmledger="full"]');st.fullBtn=!!fl;
      if(fl){fl.click();var tf=q('table.lg-tl-table');st.fullTable=!!(tf&&!tf.classList.contains('hm-simple'));st.fullCols=tf?tf.querySelectorAll('thead th').length:0;}
      var sm=q('[data-hmledger="simple"]');if(sm)sm.click();
      var ts=q('table.lg-tl-table');st.simpleTable=!!(ts&&ts.classList.contains('hm-simple'));st.simpleCols=ts?ts.querySelectorAll('thead th').length:0;
      var lbn=q('[data-lgview="list"]');if(lbn)lbn.click();
      st.modeList=mode();st.savedList=ls('el_lg_view_hm');
      // the PASTE box is on show in the list without a click, and there is no PASTE fold any more
      st.pasteFold=!!q('[data-hmfold="paste"]');
      var pc0=q('#hm-paste-chart');st.paste=!!(pc0&&pc0.getBoundingClientRect().width>0);
      st.buttons={add:!!q('#hm-add-deposit'),scan:!!q('#hm-scan-dupes'),all:!!q('#hm-open-all'),nt:!!q('#hm-newtrade-toggle')};
      // NEW TRADE opens the form under the toolbar and closes it again
      var nt=q('#hm-newtrade-toggle');
      if(nt){nt.click();st.formOpen=!!q('#hm-newtrade-form #hnfsym');var nt2=q('#hm-newtrade-toggle');if(nt2)nt2.click();st.formClosed=!q('#hm-newtrade-form #hnfsym');}
      // the TOOLS button (a phone only) opens ADD DEPOSIT, SCAN DUPLICATES, OPEN ALL; a laptop always shows them (NEW TRADE is never in the menu)
      var tt=q('#hm-tools-toggle'),ta=q('#hm-tools');
      st.tools={toggle:tt?w.getComputedStyle(tt).display:null,box:ta?w.getComputedStyle(ta).display:null};
      if(tt&&st.tools.toggle!=='none'){tt.click();var ta2=q('#hm-tools');st.tools.boxOpen=ta2?w.getComputedStyle(ta2).display:null;tt=q('#hm-tools-toggle');if(tt)tt.click();var ta3=q('#hm-tools');st.tools.boxShut=ta3?w.getComputedStyle(ta3).display:null;}
    });
    // 7. REAL keeps its inline edits: a grade and a note saved from the TABLE reach the database stubs
    await step(res,'edits',async function(st){
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="table";homeLedger="simple";renderApp();');
      await sleep(40);
      w.eval('window.__probeData.length=0;');
      var sel=q('select[data-hmfield="grade"][data-hmid="probe_t1"]');st.gradeSel=!!sel;
      if(sel){sel.dispatchEvent(new Event('focus'));st.gradeOpts=[].map.call(sel.options,function(o){return o.text;}).join(',');sel.value='A';sel.dispatchEvent(new Event('change',{bubbles:true}));await sleep(80);}
      var ni=q('input[data-field="notes"][data-id="probe_t1"]');st.noteInput=!!ni;
      if(ni){ni.value='probe note edit';ni.dispatchEvent(new Event('blur'));await sleep(80);}
      st.data=JSON.parse(w.eval('JSON.stringify(window.__probeData)'));
      // every row keeps its EDIT and DELETE cells: EDIT opens the edit window (closed again here), DELETE is wired (it asks first, so it is not clicked)
      st.rowsN=D().querySelectorAll('table.lg-tl-table tbody tr[data-lgtrade]').length;
      st.editCells=D().querySelectorAll('table.lg-tl-table td[data-hmedit]').length;
      st.delCells=D().querySelectorAll('table.lg-tl-table td[data-hmdel]').length;
      var dcell=q('table.lg-tl-table td[data-hmdel]');st.delWired=!!(dcell&&typeof dcell.onclick==='function');
      var ecell=q('table.lg-tl-table td[data-hmedit]');
      if(ecell){var mb0=D().querySelectorAll('.modal-bg[id^="em_"]').length;ecell.click();await sleep(60);var mb1=D().querySelectorAll('.modal-bg[id^="em_"]');st.editOpened=mb1.length-mb0;Array.prototype.forEach.call(mb1,function(m){m.remove();});}
    });
    // 8. jumps into the list: the ANALYTICS calendar (gotoTradesByDate) opens the LEDGER table on that day and flashes its
    //    rows; a LEDGER calendar day tap in the table flashes that day's header
    await step(res,'jump',async function(st){
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="feed";activeTab="analytics";renderApp();');
      await sleep(40);
      st.analyticsShown=w.eval('activeTab');
      w.gotoTradesByDate(I.jumpday);
      await sleep(160);
      st.tab=w.eval('activeTab');st.view=w.eval('homeView');
      st.flashed=D().querySelectorAll('#hm-feed-container tbody tr.hm-flash').length;
      st.dayHeader=!!q('[data-lglist-frame="hm"] [data-lgday="'+I.jumpday+'"]');
      st.tableShown=!!q('table.lg-tl-table');
      // a flashed row of the jump day opens the right trade in the shared panel
      var fr0=D().querySelector('#hm-feed-container tbody tr.hm-flash');st.jumpRow=fr0?fr0.getAttribute('data-lgtrade'):null;
      if(fr0){(fr0.querySelector('.lg-c-sym')||fr0).click();await sleep(300);}
      var jp0=q('.lg-panel[data-lgpanel="hm"]');st.jumpPanel=jp0?jp0.getAttribute('data-lgpanel-trade'):null;
      st.jumpSym=txt('.lg-panel[data-lgpanel="hm"] [data-lgpanel-sym]');
      w.eval('homeSheetId=null;renderApp();');
    });
    // 9. the TABLE header menus still sort through the frame: NET opens its menu, Sort ascending re-orders the rows and the
    //    day headers go (rows are no longer in day order)
    await step(res,'sortmenu',async function(st){
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="table";homeLedger="simple";sortCol="date";sortDir=-1;window._thMenu=null;renderApp();');
      await sleep(40);
      var th=q('table.lg-tl-table th[data-thcol="pnl"] .thh');st.header=!!th;
      if(th){th.click();await sleep(120);}
      var menu=D().getElementById('_thFloatMenu');st.menu=!!menu;
      var asc=menu?Array.prototype.filter.call(menu.querySelectorAll('div'),function(e){return /Sort ascending/.test(e.textContent||'');})[0]:null;
      st.ascItem=!!asc;
      if(asc){asc.click();await sleep(120);}
      // owner 11-16: no SORTED BY line - the sorted column header carries the arrow
      st.label=txt('th[data-thcol="pnl"] .thh');
      st.nets=Array.prototype.map.call(D().querySelectorAll('table.lg-tl-table tbody tr[data-lgtrade] .lg-c-pnl'),function(c){return (c.textContent||'').trim();});
      st.dayRows=D().querySelectorAll('table.lg-tl-table tr[data-lgday]').length;
      w.eval('sortCol="date";sortDir=-1;window._thMenu=null;renderApp();');
    });
    // 10. the trade panel keeps EDIT / SNAPSHOT / OPEN IN TV / DELETE and also edits the grade and the setup (a phone row
    //     keeps five cells, the rest is edited here)
    await step(res,'sheet',async function(st){
      w.eval('window.__probeData.length=0;homeSheetId="probe_t2";renderApp();');
      await sleep(80);
      st.buttons={edit:!!q('#hm-sheet-edit'),snap:!!q('#hm-sheet-chart'),tv:!!q('#hm-sheet-tv'),del:!!q('#hm-sheet-del')};
      var gs=q('.lg-panel[data-lgpanel="hm"] select[data-hmsheetfield="grade"]'),ss=q('.lg-panel[data-lgpanel="hm"] select[data-hmsheetfield="setup"]');
      st.sel=!!gs&&!!ss;
      if(gs){gs.value='A';gs.dispatchEvent(new Event('change',{bubbles:true}));await sleep(60);}
      if(ss&&ss.options.length>1){ss.selectedIndex=1;st.setupPicked=ss.value;ss.dispatchEvent(new Event('change',{bubbles:true}));await sleep(60);}
      // IGNORE IN METRICS in the panel saves {statsExcluded: true}
      var ex=q('#hm-sheet-excl');st.excl=!!ex;
      if(ex){ex.checked=true;ex.dispatchEvent(new Event('change',{bubbles:true}));await sleep(60);}
      st.data=JSON.parse(w.eval('JSON.stringify(window.__probeData)'));
      w.eval('homeSheetId=null;renderApp();');
    });
    // 11. the AI ASSESSMENT fold: closed, then open (the box is drawn and filled), then closed again
    await step(res,'aiFold',async function(st){
      w.eval('homeSheetId=null;homeView="feed";renderApp();');
      var b=q('[data-hmai-fold]');st.fold=!!b;
      st.closed=b?b.getAttribute('aria-expanded')==='false':null;st.outputBefore=!!q('#overview-ai-output');
      if(b){b.click();await sleep(80);}
      var b2=q('[data-hmai-fold]');st.open=b2?b2.getAttribute('aria-expanded')==='true':null;
      st.outputAfter=!!q('#overview-ai-output');st.text=txt('#overview-ai-output');
      if(st.text&&st.text.length>120)st.text=st.text.slice(0,120);
      if(b2){b2.click();await sleep(40);}
      var b3=q('[data-hmai-fold]');st.closedAgain=b3?b3.getAttribute('aria-expanded')==='false':null;
    });
    // 12. the EQUITY | P&L switch under the chart: both halves are there, P&L switches the chart (and its caption), EQUITY switches back
    await step(res,'chartMode',async function(st){
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeChartMode="equity";renderApp();');
      await sleep(60);
      function mb(m){return q('#hm-mode-toggle [data-hmmode="'+m+'"]');}
      function on(m){var b=mb(m);return !!(b&&b.classList.contains('active'));}
      function cap(){var e=q('#hm-mode-toggle button.active');return e?(e.getAttribute('title')||''):'';}
      st.eqBtn=!!mb('equity');st.pnlBtn=!!mb('pnl');
      st.eqOn0=on('equity');st.pnlOn0=on('pnl');st.cap0=cap();
      var pb=mb('pnl');if(pb){pb.click();await sleep(80);}
      st.modeAfterPnl=w.eval('homeChartMode');
      st.pnlOn1=on('pnl');st.eqOn1=on('equity');st.cap1=cap();
      var eb=mb('equity');if(eb){eb.click();await sleep(80);}
      st.modeAfterEq=w.eval('homeChartMode');
      st.eqOn2=on('equity');st.pnlOn2=on('pnl');st.cap2=cap();
    });
    // 13. the FULL table's ACCT and ACCT% columns: the running account balance after each trade (deposits and withdrawals in it, scoped to the
    //     account in view), and the trade panel's ACCT BALANCE / ACCT % rows for the open trade say the same
    await step(res,'acct',async function(st){
      function cellsNow(){
        var o={};
        Array.prototype.forEach.call(D().querySelectorAll('table.lg-tl-table tbody tr[data-lgtrade]'),function(r){
          var a=r.querySelector('td.lg-c-acct'),p=r.querySelector('td.lg-c-acctp');
          o[r.getAttribute('data-lgtrade')]={acct:a?(a.textContent||'').trim():null,pct:p?(p.textContent||'').trim():null};});
        return o;}
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="table";homeLedger="full";sortCol="date";sortDir=-1;window._thMenu=null;renderApp();');
      await sleep(80);
      st.heads=Array.prototype.map.call(D().querySelectorAll('table.lg-tl-table thead th'),function(h){return (h.textContent||'').trim();})
        .filter(function(x){return x==='ACCT'||x==='ACCT%';});
      st.all=cellsNow();
      // FULL rows show NET (2026-10-10): the money cell of the seeded trade with fees, its title, and the text of every visible cell of its row
      var nr=D().querySelector('table.lg-tl-table tbody tr[data-lgtrade="'+KIT.tid+'"]'),npc=nr?nr.querySelector('td.lg-c-pnl'):null;
      st.netRow=nr?{pnl:npc?(npc.textContent||'').trim():null,title:npc?npc.getAttribute('title'):null,grossHead:!!D().querySelector('table.lg-tl-table thead th.lg-c-gross'),
        cells:Array.prototype.filter.call(nr.children,function(c){var b=c.getBoundingClientRect();return b.width>0&&b.height>0;}).map(function(c){return (c.textContent||'').replace(/\\s+/g,' ').trim();})}:null;
      // the account in view: tap the NinjaTrader row of the account list - the Webull trade (and its P&L) leaves the running balance
      var nb=q('[data-lglist="hm"] [data-lgrow="NinjaTrader"]');st.ntRow=!!nb;
      if(nb){nb.click();await sleep(100);st.nt=cellsNow();}
      var ab=q('[data-lglist="hm"] [data-lgrow=""]');if(ab){ab.click();await sleep(100);}
      st.back=cellsNow();
      // the trade panel of the trade this run opens
      w.eval('homeSheetId='+JSON.stringify(I.tid)+';renderApp();');
      await waitFor(function(){return !!q('.lg-panel[data-lgpanel="hm"] .lg-panel-row');},4000);
      st.panelTrade=I.tid;st.panel={};
      Array.prototype.forEach.call(D().querySelectorAll('.lg-panel[data-lgpanel="hm"] .lg-panel-row'),function(r){
        var dt=r.querySelector('.lg-panel-dt'),dd=r.querySelector('.lg-panel-dd');
        if(dt&&dd)st.panel[(dt.textContent||'').trim()]=(dd.textContent||'').trim();});
      w.eval('homeSheetId=null;renderApp();');
    });
    // 14. the TF picker and the TAGS editor: every FULL row has both, a click on the TF button opens its picker (and not the trade panel), a click
    //     on the tag editor opens its picker, and the trade panel carries the tag editor too
    await step(res,'tfTags',async function(st){
      w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="table";homeLedger="full";renderApp();');
      await sleep(80);
      var T0='table.lg-tl-table tbody tr[data-lgtrade="'+I.tid+'"]';
      st.rows=D().querySelectorAll('table.lg-tl-table tbody tr[data-lgtrade]').length;
      st.tfBtns=D().querySelectorAll('table.lg-tl-table tbody td.lg-c-tf button.tf-btn[data-tid]').length;
      st.tagCells=D().querySelectorAll('table.lg-tl-table tbody td.lg-c-tags .tag-cell').length;
      var tb=q(T0+' td.lg-c-tf button.tf-btn');
      st.tfLabel=tb?(tb.textContent||'').trim():null;
      if(tb){
        tb.click();await sleep(80);
        var pop=q('#tf-pop');st.popOpen=!!pop;
        st.popChips=pop?pop.querySelectorAll('.tf-chip').length:0;
        st.popOn=pop?Array.prototype.map.call(pop.querySelectorAll('.tf-chip.on'),function(c){return (c.textContent||'').replace(/[^A-Za-z0-9]/g,'');}):[];
        st.panelOpenedByTf=!!q('.lg-panel[data-lgpanel="hm"]');
        w.eval('closeTfPicker();');
        st.popClosed=!q('#tf-pop');
      }
      var tc=q(T0+' td.lg-c-tags .tag-cell');
      if(tc&&tc.firstElementChild){
        tc.firstElementChild.click();await sleep(50);
        var pk=D().getElementById('tagpick-'+I.tid);
        st.rowPick=pk?w.getComputedStyle(pk).display:null;
        st.rowPickBtns=pk?Array.prototype.map.call(pk.querySelectorAll('button'),function(b){return (b.textContent||'').trim();}):[];
        st.panelOpenedByTag=!!q('.lg-panel[data-lgpanel="hm"]');
      }
      // the trade panel
      w.eval('homeSheetId='+JSON.stringify(I.tid)+';renderApp();');
      await waitFor(function(){return !!q('.lg-panel[data-lgpanel="hm"] .lg-panel-row');},4000);
      var ptc=q('.lg-panel[data-lgpanel="hm"] .hm-tags .tag-cell');st.panelTags=!!ptc;
      if(ptc&&ptc.firstElementChild){
        ptc.firstElementChild.click();await sleep(50);
        var ppk=D().getElementById('hm-sheet-tagpick');
        st.panelPick=ppk?w.getComputedStyle(ppk).display:null;
        st.panelPickBtns=ppk?Array.prototype.map.call(ppk.querySelectorAll('button'),function(b){return (b.textContent||'').trim();}):[];
        st.panelStillOpen=!!q('.lg-panel[data-lgpanel="hm"]');
      }
      w.eval('homeSheetId=null;renderApp();');
    });
    // 15. the toolbar buttons do their job. ADD DEPOSIT asks for a date, an amount and a note (the prompts are answered here) and the new row
    //     appears; SCAN DUPLICATES answers (an alert when there is none, its window when there is a pair); OPEN ALL opens one window per chart
    //     link in the view (alert / prompt / open are stubs that only record what they were given)
    await step(res,'toolbar',async function(st){
      var al0=w.alert,pr0=w.prompt,op0=w.open,asked=[],alerts=[],opened=[];
      var answers=[STUBDEP.date,STUBDEP.amount,STUBDEP.desc];
      w.alert=function(m){alerts.push(String(m));};
      w.prompt=function(m){asked.push(String(m));var a=answers[asked.length-1];return a===undefined?null:a;};
      w.open=function(u){opened.push(String(u));return null;};
      try{
        w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="feed";homeFeedMode="trade";window._hmToolsOpen=false;renderApp();');
        await sleep(80);
        // on a phone the three tools sit behind the TOOLS button
        var tt=q('#hm-tools-toggle');st.toggle=tt?w.getComputedStyle(tt).display:null;
        if(tt&&st.toggle!=='none'){tt.click();await sleep(40);}
        var box=q('#hm-tools');st.toolsBox=box?w.getComputedStyle(box).display:null;
        var rowsOf=function(){return Array.prototype.map.call(D().querySelectorAll('[data-lglist-frame="hm"] .hm-row-static'),function(r){return (r.textContent||'').replace(/\\s+/g,' ').trim();});};
        // ADD DEPOSIT
        st.dep0=rowsOf().length;st.ledger0=w.eval('ledgerEvents.length');
        var ad=q('#hm-add-deposit');st.addBtn=!!ad;
        if(ad){ad.click();await sleep(100);}
        st.asked=asked.slice();st.alertsAdd=alerts.splice(0);
        st.ledger1=w.eval('ledgerEvents.length');
        st.added=JSON.parse(w.eval('JSON.stringify(ledgerEvents.filter(function(e){return e.desc==='+JSON.stringify(STUBDEP.desc)+';}))'));
        var rows1=rowsOf();st.dep1=rows1.length;
        st.newRow=rows1.filter(function(t){return t.indexOf(STUBDEP.desc)>=0;})[0]||null;
        w.eval('ledgerEvents=ledgerEvents.filter(function(e){return e.desc!=='+JSON.stringify(STUBDEP.desc)+';});try{localStorage.removeItem("el_ledger");}catch(e){}renderApp();');
        await sleep(60);
        st.dep2=rowsOf().length;
        // SCAN DUPLICATES: no pair in the journal = an alert; with a pair = its window with the pair in it
        var sd=q('#hm-scan-dupes');st.scanBtn=!!sd;
        if(sd){sd.click();await sleep(100);}
        st.scanAlerts=alerts.splice(0);st.scanWindowNoPair=D().querySelectorAll('[data-dupe-idx]').length;
        w.eval('trades.push(Object.assign({},trades[0],{id:"probe_dup"}));');
        sd=q('#hm-scan-dupes');
        if(sd){sd.click();await sleep(100);}
        st.dupePairs=D().querySelectorAll('[data-dupe-idx]').length;st.dupeAlerts=alerts.splice(0);
        var dn=D().getElementById('dupe-done');st.dupeDone=!!dn;
        if(dn){dn.click();await sleep(80);}
        st.dupeClosed=D().querySelectorAll('[data-dupe-idx]').length===0;
        w.eval('trades=trades.filter(function(x){return x.id!=="probe_dup";});renderApp();');
        await sleep(60);
        // OPEN ALL: every chart link in the view, once each
        var oa=q('#hm-open-all');st.openBtn=!!oa;
        if(oa){oa.click();await waitFor(function(){return opened.length>=2;},3000);await sleep(400);}
        st.openedAll=opened.splice(0);st.alertsAll=alerts.splice(0);
        w.eval('homeChip="SHORT";renderApp();');await sleep(60);
        oa=q('#hm-open-all');if(oa){oa.click();await sleep(400);}
        st.openedShort=opened.splice(0);
        w.eval('homeChip="STOCKS";renderApp();');await sleep(60);
        oa=q('#hm-open-all');if(oa){oa.click();await sleep(400);}
        st.openedStocks=opened.splice(0);st.alertsStocks=alerts.splice(0);
      }finally{
        w.alert=al0;w.prompt=pr0;w.open=op0;
        try{w.eval('homeChip="ALL";window._hmToolsOpen=false;trades=trades.filter(function(x){return x.id!=="probe_dup";});renderApp();');}catch(_x){}
      }
    });
    // 16. LEDGER improvement 1 (owner order 10-12): SETTINGS > TRADING LOG has a DAILY LOSS LIMIT ($) card. 750 + SAVE writes prefs.dailyStop and
    //     el_prefs, the box shows it again when Settings is reopened, and a blank box (or 0) + SAVE clears it to null. Runs once (the laptop run).
    //     The prefs, the stored el_prefs and the open board are put back afterwards: the harness's cases expect no limit.
    if(I.settings)await step(res,'dailyStop',async function(st){
      var prefs0=w.localStorage.getItem('el_prefs');
      function pv(){return w.eval('prefs.dailyStop===undefined?"undef":JSON.stringify(prefs.dailyStop)');}
      function lv(){try{var p=JSON.parse(w.localStorage.getItem('el_prefs')||'{}');return p.dailyStop===undefined?'undef':JSON.stringify(p.dailyStop);}catch(e){return 'ERR';}}
      function save(v){var i=q('#set-daily-stop'),b=q('#save-daily-stop');if(!i||!b)return false;i.value=v;b.click();return true;}
      try{
        w.eval("openSettings('log')");
        await sleep(80);
        st.card=((q('#set-body')||{}).textContent||'').indexOf('DAILY LOSS LIMIT')>=0&&!!q('#set-daily-stop')&&!!q('#save-daily-stop');
        st.start=q('#set-daily-stop')?q('#set-daily-stop').value:null;
        st.saved750=save('750');
        st.p750=pv();st.l750=lv();
        var tick=q('#daily-stop-saved');st.tick=tick?tick.style.display:null;
        w.eval("openSettings('log')");
        await sleep(60);
        st.reopen=q('#set-daily-stop')?q('#set-daily-stop').value:null;
        st.savedBlank=save('');
        st.pBlank=pv();st.lBlank=lv();
        save('750');
        st.savedZero=save('0');
        st.pZero=pv();st.lZero=lv();
      }finally{
        try{w.eval("closeSettings();delete prefs.dailyStop;delete prefs.setPane;");}catch(_e1){}
        if(prefs0===null)w.localStorage.removeItem('el_prefs');else w.localStorage.setItem('el_prefs',prefs0);
      }
    });
    // 17. LEDGER improvement 7: the NT8 book's day under REAL's accounts - drawn when the NT8 board left today's figure, gone for another
    //     day, gone when Settings hides it (prefs.hideBookOnReal). Runs once (the laptop run); the page is put back afterwards.
    if(I.settings)await step(res,'bookDay',async function(st){
      try{
        var td=w.eval('ledgerTodayNY()');
        w.eval('window._p2BookDay={run:463,day:'+JSON.stringify(td)+',net:420,openN:1,openV:12.5};renderApp();');await sleep(60);
        st.you=w.eval('ledgerSigned(_hmTodayNet())');
        var b=q('[data-hmbook]');st.txt=b?(b.textContent||'').replace(/\\s+/g,' ').trim():null;st.inAcct=!!(b&&b.closest('[data-hmsec="acct"]'));
        w.eval('prefs.hideBookOnReal=true;renderApp();');await sleep(60);st.hidden=!q('[data-hmbook]');
        w.eval('delete prefs.hideBookOnReal;window._p2BookDay={run:463,day:"2000-01-01",net:420,openN:0,openV:0};renderApp();');await sleep(60);st.oldDay=!q('[data-hmbook]');
      }finally{try{w.eval('delete prefs.hideBookOnReal;window._p2BookDay=null;renderApp();');}catch(_e){}}
    });
    // 18. LEDGER improvement 12, the image half: TOOLS > IMAGE saves the board as one PNG. URL.createObjectURL records the Blob it is handed (and
    //     gives back blob:probe), an anchor's click records its download name instead of navigating, alert records what it is told; the stubs
    //     are put back afterwards. The picture is made off the main path (Image.onload, canvas.toBlob), so the step waits for the Blob. Runs once.
    //     The Blob itself is kept and decoded in the page (a FileReader data URL, no object URL needed), drawn at 250 x 138 and its pixels counted
    //     against the top-left (background) one: a PNG of the right size can still be a blank canvas. The picture's markup is read too - the
    //     page's own _hmBoardSvg(), called just before the click in the same state: the chart in it is a nested <svg> (its width, height, x, y and
    //     whether it holds the curve, a <polyline>), and its y and height mark the chart band, whose pixels are counted on their own (at 500 px
    //     across) - the words alone fill the whole-picture count. Runs in the laptop and the phone run (on a phone IMAGE sits behind TOOLS).
    if(I.image)await step(res,'image',async function(st){
      var U=w.URL,co0=U.createObjectURL,rv0=U.revokeObjectURL,AP=w.HTMLAnchorElement.prototype,had=Object.prototype.hasOwnProperty.call(AP,'click'),ck0=AP.click,al0=w.alert;
      var blobs=[],names=[],alerts=[],kept=[];
      U.createObjectURL=function(b){blobs.push({type:b&&b.type,size:b&&b.size});kept.push(b);return 'blob:probe';};
      U.revokeObjectURL=function(){};
      AP.click=function(){names.push(String(this.download||''));};
      w.alert=function(m){alerts.push(String(m));};
      try{
        w.eval('homeSheetId=null;homeChip="ALL";homeQuery="";homeView="feed";homeFeedMode="trade";homeChartMode="equity";window._hmToolsOpen=false;renderApp();');
        await sleep(80);
        st.chart=!!q('#hm-chart-wrap svg');
        // on a phone IMAGE sits behind the TOOLS button
        var tt=q('#hm-tools-toggle');st.toggle=tt?w.getComputedStyle(tt).display:null;
        if(tt&&st.toggle!=='none'){tt.click();await sleep(40);}
        var eb=q('#hm-export-png');st.btn=!!eb;st.btnShown=!!(eb&&eb.getBoundingClientRect().width>0);
        // the picture's markup, made just as the click below makes it: the outer svg's size, and every nested <svg> in it (the chart)
        try{
          var B=w.eval('_hmBoardSvg()'),SN='http://www.w3.org/2000/svg';
          if(!B||!B.svg)st.mk={none:true};
          else{
            var xd=new w.DOMParser().parseFromString(B.svg,'image/svg+xml'),rt=xd.documentElement;
            st.mk={w:B.w,h:B.h,rootW:parseFloat(rt.getAttribute('width')),rootH:parseFloat(rt.getAttribute('height')),
              parseErr:xd.getElementsByTagName('parsererror').length,
              nested:Array.prototype.map.call(rt.getElementsByTagNameNS(SN,'svg'),function(s){
                var pl=s.getElementsByTagNameNS(SN,'polyline'),pp=pl.length?String(pl[0].getAttribute('points')||'').trim():'';
                return {w:parseFloat(s.getAttribute('width')),h:parseFloat(s.getAttribute('height')),x:parseFloat(s.getAttribute('x')),
                  y:parseFloat(s.getAttribute('y')),poly:pl.length,pts:pp?pp.split(/ +/).length:0};})};
          }
        }catch(e){st.mkErr=String(e&&e.message||e);}
        if(eb){eb.click();st.got=await waitFor(function(){return blobs.length>0&&names.length>0;},6000);}
        await sleep(1100);      // the page drops its link and revokes the URL a second after the click: let it, with the stubs still in
        st.blobs=blobs.slice();st.names=names.slice();st.alerts=alerts.slice();
        if(kept.length&&kept[0]){
          try{
            // a FileReader data URL into an Image, polled: createImageBitmap never settles under the headless run's virtual clock (tried), and an
            // awaited promise with no timer pending lets that clock jump straight to the backstop
            var dec={},rd=new w.FileReader();
            rd.onload=function(){var im=new w.Image();im.onload=function(){dec.bm=im;};im.onerror=function(){dec.err='the PNG did not load as an image';};im.src=rd.result;};
            rd.onerror=function(){dec.err='the Blob could not be read';};
            rd.readAsDataURL(kept[0]);
            await waitFor(function(){return dec.bm||dec.err;},8000);
            if(!dec.bm)throw new Error(dec.err||'the PNG did not decode within 8 s');
            var bm=dec.bm,cv=w.document.createElement('canvas');cv.width=250;cv.height=138;
            var cx=cv.getContext('2d');cx.drawImage(bm,0,0,250,138);
            var px=cx.getImageData(0,0,250,138).data,r0=px[0],g0=px[1],b0=px[2],ink=0;
            for(var pi=0;pi<px.length;pi+=4){if(Math.abs(px[pi]-r0)>24||Math.abs(px[pi+1]-g0)>24||Math.abs(px[pi+2]-b0)>24)ink++;}
            st.bmp=[bm.naturalWidth,bm.naturalHeight];st.ink=Math.round(ink/(250*138)*10000)/10000;
            // ... and the chart band alone: the nested svg's y to y + height of the markup's height, as rows of the decoded picture, read at
            // 500 px across and counted against the same background pixel
            var nk=st.mk&&st.mk.nested&&st.mk.nested[0],oh=st.mk&&st.mk.rootH;
            if(nk&&oh>0&&isFinite(nk.y)&&nk.h>0){
              var nw=bm.naturalWidth,nh=bm.naturalHeight,ya=Math.max(0,Math.round(nk.y/oh*nh)),yb=Math.min(nh,Math.round((nk.y+nk.h)/oh*nh));
              if(yb>ya){
                var bh=Math.max(1,Math.round((yb-ya)*500/nw)),cb=w.document.createElement('canvas');cb.width=500;cb.height=bh;
                var cbx=cb.getContext('2d');cbx.drawImage(bm,0,ya,nw,yb-ya,0,0,500,bh);
                var bp=cbx.getImageData(0,0,500,bh).data,bink=0;
                for(var bi=0;bi<bp.length;bi+=4){if(Math.abs(bp[bi]-r0)>24||Math.abs(bp[bi+1]-g0)>24||Math.abs(bp[bi+2]-b0)>24)bink++;}
                st.band=[ya,yb,500,bh];st.bandInk=Math.round(bink/(500*bh)*10000)/10000;
              }
            }
          }catch(e){st.decodeErr=String(e&&e.message||e);}
        }
      }finally{
        U.createObjectURL=co0;U.revokeObjectURL=rv0;w.alert=al0;
        if(had)AP.click=ck0;else delete AP.click;
        try{w.eval('window._hmToolsOpen=false;renderApp();');}catch(_x){}
      }
    });
    try{w.eval('homeSheetId=null;window._hmMissedEdit=null;window._hmPasteNote=null;renderApp();');}catch(_e){}
    drain();
    out.inter[nm]=res;
  }
  // ---- LEDGER unify step 9: the shared trade panel, opened from the list ------------------------------------------------------
  // every colour the panel draws (text, background, borders, outline, svg fill and stroke) must be a grey: MONO has no hue
  function hueScan(root){
    var cv=document.createElement('canvas');cv.width=1;cv.height=1;var cx=cv.getContext('2d');
    function rgba(css){try{cx.clearRect(0,0,1,1);cx.fillStyle='#000';cx.fillStyle=css;cx.fillRect(0,0,1,1);var a=cx.getImageData(0,0,1,1).data;return [a[0],a[1],a[2],a[3]];}catch(e){return null;}}
    var w=W(),els=[root].concat(Array.prototype.slice.call(root.querySelectorAll('*'))),n=0,bad=[];
    var lay=root.closest?root.closest('.lg-panel-layer'):null;if(lay)els.push(lay);
    els.forEach(function(e){
      var cs=w.getComputedStyle(e),props=[['color',cs.color],['background',cs.backgroundColor]];
      ['Top','Right','Bottom','Left'].forEach(function(s){
        if(cs['border'+s+'Style']!=='none'&&parseFloat(cs['border'+s+'Width'])>0)props.push(['border-'+s.toLowerCase(),cs['border'+s+'Color']]);});
      if(cs.outlineStyle!=='none'&&parseFloat(cs.outlineWidth)>0)props.push(['outline',cs.outlineColor]);
      if(e instanceof w.SVGElement){
        if(cs.fill&&cs.fill!=='none')props.push(['fill',cs.fill]);
        if(cs.stroke&&cs.stroke!=='none')props.push(['stroke',cs.stroke]);}
      props.forEach(function(p){
        var c=rgba(p[1]);n++;
        if(!c||c[3]<8)return;
        if(Math.max(c[0],c[1],c[2])-Math.min(c[0],c[1],c[2])>16)
          bad.push((e.tagName||'').toLowerCase()+(typeof e.className==='string'&&e.className?'.'+e.className.trim().split(' ')[0]:'')+' '+p[0]+'='+p[1]);
      });
    });
    return {checked:n,bad:bad.slice(0,6)};
  }
  async function panelRun(nm,cfg){
    var w=W(),d=D(),res={steps:{}},PN='.lg-panel[data-lgpanel="hm"]';
    await setVp(cfg.vp);
    drain();
    try{res.seed=seed({vp:cfg.vp,theme:cfg.theme,missed:2,view:cfg.view,ledger:'simple'});}
    catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.seedErr=drain();
    w.eval('window.__probeData.length=0;');   // the database stubs keep every write of every case: start this case clean
    function geo(){var de=d.documentElement;
      return {sw:de.scrollWidth,cw:de.clientWidth,sh:de.scrollHeight,kids:d.body.children.length,nodes:d.querySelectorAll('.lg-panel,.lg-panel-layer').length};}
    function openRow(id){var row=q('[data-lgtrade="'+id+'"]');if(!row)return false;(row.querySelector('.lg-c-sym')||row).click();return true;}
    function shut(){try{w.ledgerTradePanelClose('hm','api');}catch(e){}}
    function notesWrites(id){
      return JSON.parse(w.eval('JSON.stringify(window.__probeData)')).filter(function(x){return x.n==='trades'&&x.id===id&&x.d&&x.d.notes!==undefined;});}
    function rows(){var f=q('[data-lglist-frame="hm"]');return f?f.querySelectorAll('[data-lgtrade]').length:-1;}
    // reads the open panel: where it is, what it says, which slots it has
    function look(st){
      // a headless page may never produce the frames a CSS animation needs: finish the slide-in so the panel is measured where it ends up
      try{d.getAnimations().forEach(function(a){try{a.finish();}catch(e1){}});}catch(e){}
      var p=q(PN);st.exists=!!p;
      if(!p)return;
      var r=p.getBoundingClientRect(),cs=w.getComputedStyle(p),nel=q(PN+' [data-lgpanel-net]'),b=p.querySelector('[data-lgpanel-body]');
      st.rect={l:Math.round(r.left),t:Math.round(r.top),r:Math.round(r.right),b:Math.round(r.bottom),w:Math.round(r.width),h:Math.round(r.height)};
      st.vw=w.innerWidth;st.vh=w.innerHeight;
      st.vis=cs.display+','+cs.visibility+','+cs.opacity;
      st.mode=p.getAttribute('data-lgpanel-mode');st.trade=p.getAttribute('data-lgpanel-trade');
      st.role=p.getAttribute('role');st.modal=p.getAttribute('aria-modal');
      st.sym=txt(PN+' [data-lgpanel-sym]');st.net=txt(PN+' [data-lgpanel-net]');st.netCls=nel?nel.className:'';
      st.side=txt(PN+' [data-lgpanel-side]');st.sub=txt(PN+' [data-lgpanel-sub]');
      st.slots=Array.prototype.map.call(p.querySelectorAll('[data-lgpanel-slot]'),function(e){return e.getAttribute('data-lgpanel-slot');}).join(',');
      st.inApp=!!p.closest('#app');
      st.bodyWide=b?b.scrollWidth>b.clientWidth+1:null;
      st.g=geo();
    }
    res.base=geo();
    // 0. a click on a control inside a row (a select, an input) is that control's own click: it must not open the panel
    if(cfg.view==='table'){
      await step(res,'skip',async function(st){
        var s1=q('[data-lgtrade="'+cfg.tid+'"] select[data-hmfield="grade"]'),i1=q('[data-lgtrade="'+cfg.tid+'"] input[data-field="notes"]');
        st.found=[!!s1,!!i1];
        if(s1)s1.click();
        if(i1)i1.click();
        await sleep(100);
        st.nodes=geo().nodes;
        if(st.nodes)shut();
      });
    }
    // 1. a click on a row of the list opens the panel: header, geometry, slots, the board's own pieces
    await step(res,'open',async function(st){
      st.clicked=openRow(cfg.tid);
      await sleep(200);
      look(st);
      var p=q(PN);
      st.focusIn=!!p&&p.contains(d.activeElement);
      st.expand=!!q(PN+' [data-rtcandlesexpand]');st.expandTxt=txt(PN+' [data-rtcandlesexpand]');
      st.grade=!!q(PN+' select[data-hmsheetfield="grade"]');
      st.setup=!!q(PN+' select[data-hmsheetfield="setup"]');
      st.ignore=!!q(PN+' #hm-sheet-excl');
      st.notes=!!q(PN+' #hm-sheet-notes');
      st.buttons={edit:!!q(PN+' #hm-sheet-edit'),tv:!!q(PN+' #hm-sheet-tv'),del:!!q(PN+' #hm-sheet-del')};
      st.drew=await waitFor(function(){var b=q(PN+' [data-rtcandlesbody]');return b&&b.querySelector('svg');},6000);
      st.points=txt(PN+' .hm-sheet-points');if(st.points)st.points=st.points.slice(0,60);
      if(cfg.theme==='mono'&&q(PN))st.hue=hueScan(q(PN));
    });
    // 2. the open trade survives a redraw of the list (a search, then cleared) and a LIST | TABLE switch; a typed note is not lost
    await step(res,'rerender',async function(st){
      var ta=q(PN+' #hm-sheet-notes');st.hasNotes=!!ta;
      if(ta){ta.value='probe panel note';ta.dispatchEvent(new Event('input',{bubbles:true}));}
      var inp=q('#hm-search');st.searchBox=!!inp;
      st.rowsBefore=rows();
      if(inp){inp.value='aapl';inp.dispatchEvent(new Event('input',{bubbles:true}));}
      await sleep(300);   // P1: the search rebuild is coalesced now
      st.search={rows:rows()};look(st.search);
      var ta2=q(PN+' #hm-sheet-notes');st.search.note=ta2?ta2.value:null;
      inp=q('#hm-search');
      if(inp){inp.value='';inp.dispatchEvent(new Event('input',{bubbles:true}));}
      await sleep(300);   // P1
      st.cleared={rows:rows()};look(st.cleared);
      var other=cfg.view==='table'?'list':'table',vb=q('[data-lgview="'+other+'"]');st.viewBtn=!!vb;
      if(vb)vb.click();
      await sleep(140);
      st.toggled={rows:rows(),mode:(q('[data-lglist-frame="hm"]')||{getAttribute:function(){return null;}}).getAttribute('data-lgmode')};look(st.toggled);
      var vb2=q('[data-lgview="'+(cfg.view==='table'?'table':'list')+'"]');
      if(vb2)vb2.click();
      await sleep(100);
    });
    // 3. Esc closes it, and the note typed in step 2 is saved on the way out
    await step(res,'esc',async function(st){
      d.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
      await sleep(80);
      st.open=!!q(PN);st.g=geo();
      st.sheetId=w.eval('homeSheetId');
      st.writes=notesWrites(cfg.tid);
      if(st.open)shut();
    });
    // 4. a tap or click outside closes it, a tap inside does not
    await step(res,'outside',async function(st){
      st.clicked=openRow(cfg.tid);
      await sleep(200);
      st.opened=!!q(PN);
      var s=q(PN+' [data-lgpanel-sym]');
      if(s){s.click();await sleep(40);}
      st.keptOnInside=!!q(PN);
      // WHERE TO TAP, read off the panel instead of guessed. This used to be
      //   cfg.vp==='phone' ? [w/2,20] : [30,h/2] - but the page draws a BOTTOM SHEET at 600px and
      //   under, not only on the phone, so the edge600 case aimed the right-hand-panel point at a
      //   full-width sheet: inside it horizontally, and inside it vertically whenever the sheet was
      //   taller than half the screen or still sliding in. The tap hit the candle chart in the
      //   sheet, the close never fired, and the case flaked under load (10-10 and 10-14, passing on
      //   retry with index.html unchanged). Now: finish the slide-in (a headless page may never run
      //   the frames a CSS animation needs - look() does the same), wait for the rect to stop
      //   moving, then aim ABOVE a bottom sheet or LEFT of a side panel, whichever this layout is.
      try{d.getAnimations().forEach(function(a){try{a.finish();}catch(e1){}});}catch(e2){}
      var pr=null,prev=null,settled=false;
      for(var tries=0;tries<25;tries++){
        var pel=q(PN);
        if(!pel)break;
        var r=pel.getBoundingClientRect();
        pr={l:Math.round(r.left),t:Math.round(r.top),r:Math.round(r.right),b:Math.round(r.bottom),
            w:Math.round(r.width),h:Math.round(r.height)};
        if(prev&&prev.l===pr.l&&prev.t===pr.t&&prev.r===pr.r&&prev.b===pr.b){settled=true;break;}
        prev=pr;
        await sleep(30);
      }
      st.rect=pr;st.settled=settled;
      var pt=null;
      if(pr){
        // WHICH SIDE, by the panel's own shape rather than by whichever edge has room: a panel as
        //   wide as the viewport is the bottom sheet, so the dim layer is the strip ABOVE it;
        //   anything narrower is the right-hand panel, with the layer to its LEFT. Asking "is
        //   there room above?" first would tap over page content on any side panel not flush with
        //   the top of the screen - true today only by accident of it running the full height.
        var fullW=pr.l<=1&&pr.r>=w.innerWidth-1;
        if(fullW&&pr.t>8)pt=[Math.round((pr.l+pr.r)/2),Math.max(2,Math.round(pr.t/2))];
        else if(!fullW&&pr.l>8)pt=[Math.max(2,Math.round(pr.l/2)),Math.round((pr.t+pr.b)/2)];
        else if(pr.t>8)pt=[Math.round((pr.l+pr.r)/2),Math.max(2,Math.round(pr.t/2))];
      }
      st.pt=pt;
      // the point must be PROVABLY outside the panel - a sheet covering the whole screen leaves
      //   nowhere to tap, and that is a failure, not something to tap around
      st.ptOutside=!!(pr&&pt&&(pt[0]<pr.l-1||pt[0]>pr.r+1||pt[1]<pr.t-1||pt[1]>pr.b+1));
      var el=pt?d.elementFromPoint(pt[0],pt[1]):null;
      st.hit=(el&&el.classList&&el.classList.contains('lg-panel-layer'))?'layer':(el?el.tagName+'.'+el.className:null);
      if(el){el.dispatchEvent(new w.PointerEvent('pointerdown',{bubbles:true,pointerType:(cfg.vp==='phone'||cfg.vp==='edge600')?'touch':'mouse'}));el.click();}
      await sleep(80);
      st.open=!!q(PN);st.g=geo();
      if(st.open)shut();
    });
    // 5. the close button closes it
    await step(res,'button',async function(st){
      st.clicked=openRow(cfg.tid);
      await sleep(200);
      var x=q(PN+' [data-lgpanel-close]');st.btn=!!x;
      if(x)x.click();
      await sleep(80);
      st.open=!!q(PN);st.g=geo();
      if(st.open)shut();
    });
    // 6. another trade while it is open: the panel switches to that trade, and the first trade's note is saved
    await step(res,'switch',async function(st){
      st.clicked=openRow(cfg.tid);
      await sleep(200);
      w.eval('window.__probeData.length=0;');
      var ta=q(PN+' #hm-sheet-notes');
      if(ta){ta.value='probe switch note';ta.dispatchEvent(new Event('input',{bubbles:true}));}
      w.eval('homeSheetId='+JSON.stringify(cfg.tid2)+';renderApp();');
      await sleep(200);
      look(st);
      st.writes=notesWrites(cfg.tid).filter(function(x){return x.d.notes==='probe switch note';});
      st.nodesNow=geo().nodes;
    });
    // 7. closed again: nothing left in the page
    await step(res,'room',async function(st){
      shut();
      await sleep(60);
      st.g=geo();
      st.sheetId=w.eval('homeSheetId');
    });
    // 8. DELETE asks first: a no keeps the panel and deletes nothing, a yes deletes the trade; once the trade is gone from the
    //    list (the database snapshot) the board redraws without it and the panel closes by itself
    await step(res,'delete',async function(st){
      var oc=w.confirm,asked=0;
      st.clicked=openRow(cfg.tid);
      await sleep(200);
      w.eval('window.__probeWrites.length=0;');
      w.confirm=function(){asked++;return false;};
      var db=q(PN+' #hm-sheet-del');st.btn=!!db;
      if(db)db.click();
      await sleep(80);
      st.declined={asked:asked,open:!!q(PN),writes:JSON.parse(w.eval('JSON.stringify(window.__probeWrites)'))};
      w.confirm=function(){asked++;return true;};
      db=q(PN+' #hm-sheet-del');
      if(db)db.click();
      await sleep(80);
      st.accepted={asked:asked,writes:JSON.parse(w.eval('JSON.stringify(window.__probeWrites)'))};
      w.confirm=oc;
      w.eval('trades=trades.filter(function(t){return String(t.id)!==' + JSON.stringify(cfg.tid) + '});renderApp();');
      await sleep(120);
      st.afterSnapshot={open:!!q(PN),sheetId:w.eval('homeSheetId'),g:geo()};
      shut();
    });
    // 9. THE READER'S SCROLL SURVIVES A RE-RENDER (owner 2026-10-27: "site sometimes wont scroll /
    //    mouse wheel dead"). renderApp re-pins the window one frame AFTER the render, so a wheel
    //    turn that lands inside that frame used to be undone - one render stole a frame of
    //    scrolling and a burst of them (a Firestore stream, a run finishing) stole the wheel for
    //    as long as the burst lasted. Two readings, because the restore itself has to keep
    //    working: the page stays where the reader put it when they moved, and returns to where it
    //    was when they did not. renderApp and the reader's scroll go in ONE eval, so the second
    //    lands in the same task the render did - which is exactly when the symptom happens.
    await step(res,'scrollkeep',async function(st){
      st.height=+w.eval('(document.scrollingElement||document.documentElement).scrollHeight');st.maxY=st.height-(+w.eval('window.innerHeight||0'));
      w.eval('window.scrollTo(0,400)');
      await sleep(25);
      st.before=Math.round(+w.eval('window.scrollY||0'));
      w.eval('renderApp();window.scrollTo(0,800);');
      await sleep(90);
      st.moved=Math.round(+w.eval('window.scrollY||0'));
      w.eval('window.scrollTo(0,400)');
      await sleep(25);
      w.eval('renderApp();');
      await sleep(90);
      st.kept=Math.round(+w.eval('window.scrollY||0'));
    });
    out.panels[nm]=res;
  }
  // ---- LEDGER unify step 8 follow-up: the PAGE never scrolls sideways at any width ----------------------------------------------
  // one seed per view, then the window is resized through the widths and the board is drawn again at each one: the list drops its
  // lowest-priority cells as the window narrows, the SIMPLE table fits its box, the FULL table scrolls inside its own box
  async function setWidth(px){
    fr.style.width=px+'px';fr.style.height='800px';
    await waitFor(function(){return W().innerWidth===px;},2000);
    await sleep(60);
  }
  function cellKey(c){var m=/lg-c-([a-z0-9]+)/.exec(typeof c.className==='string'?c.className:'');return m?m[1]:'?';}
  async function widthRun(nm,cfg,widths){
    var w=W(),d=D(),res={widths:{}};
    await setWidth(widths[widths.length-1]);
    drain();
    try{res.seed=seed({vp:'laptop',theme:cfg.theme,missed:2,view:cfg.view,ledger:cfg.ledger});}
    catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.seedErr=drain();
    for(var i=0;i<widths.length;i++){
      var px=widths[i],st={};
      try{
        await setWidth(px);
        w.eval('renderApp();');
        await sleep(150);
        var wr0=d.querySelector('.hm-wrap'),wt0=wr0?wr0.getBoundingClientRect().top:0;
        st.sec=Array.prototype.map.call(d.querySelectorAll('[data-hmsec]'),function(e){var b=e.getBoundingClientRect();return {k:e.getAttribute('data-hmsec'),top:Math.round(b.top-wt0),h:Math.round(b.height)};});
        try{st.fr=frameRead();}catch(e1){st.fr={err:String(e1&&e1.stack?e1.stack:e1)};}
        try{st.paste=pasteRead();}catch(e3){st.paste={err:String(e3&&e3.stack?e3.stack:e3)};}
        try{var sb=[];['[data-lgframe-top="hm"]','[data-lgframe-side="hm"]'].forEach(function(sel){var root=d.querySelector(sel);if(!root)return;[root].concat([].slice.call(root.querySelectorAll('*'))).forEach(function(e){var oy=w.getComputedStyle(e).overflowY;if((oy==='auto'||oy==='scroll')&&e.scrollHeight>e.clientHeight+1)sb.push((e.className||e.tagName).toString().slice(0,40));});});st.scrollBoxes=sb;
          var cells=[].slice.call(d.querySelectorAll('[data-hmsec="cal"] .lg-cal-day')).map(function(c){return c.getBoundingClientRect();}).filter(function(b){return b.width>0;}),ov=0;
          for(var a=0;a<cells.length;a++)for(var b2=a+1;b2<cells.length;b2++){var A=cells[a],B=cells[b2];if(A.left<B.right-1&&B.left<A.right-1&&A.top<B.bottom-1&&B.top<A.bottom-1)ov++;}st.calOverlap=ov;st.calCells=cells.length;
          var sx0=w.scrollY;w.scrollTo(0,2000);await sleep(60);var al=d.querySelector('[data-lgframe-side="hm"] [data-lglist]');var ab=al?al.getBoundingClientRect():null;st.acctAfter=ab?{t:Math.round(ab.top),b:Math.round(ab.bottom),vh:w.innerHeight,y:Math.round(w.scrollY)}:null;w.scrollTo(0,sx0);await sleep(30);
        }catch(e4){st.lockErr=String(e4);}
        if(i===0){try{res.bp=bpScan();}catch(e0){res.bp={err:String(e0)};}}
        var de=d.documentElement;
        st.innerW=w.innerWidth;st.scrollW=de.scrollWidth;st.clientW=de.clientWidth;
        if(st.scrollW>st.clientW+1||st.scrollW>st.innerW+1)st.wide=offenders(d);
        var frm=q('[data-lglist-frame="hm"]');
        st.frame=!!frm;
        if(frm){
          st.mode=frm.getAttribute('data-lgmode');
          var fright=frm.getBoundingClientRect().right;
          if(st.mode==='list'){
            var rws=Array.prototype.slice.call(frm.querySelectorAll('.lg-tl-row[data-lgtrade]'));
            st.rows=rws.length;st.rowOver=0;st.lastOver=0;st.cells=null;
            rws.forEach(function(r){
              var vis=Array.prototype.filter.call(r.children,function(c){return w.getComputedStyle(c).display!=='none';});
              if(r.scrollWidth>r.clientWidth+1)st.rowOver++;
              var last=vis[vis.length-1];
              if(last&&last.getBoundingClientRect().right>fright+1)st.lastOver++;
              var ks=vis.map(cellKey).join(',');
              if(st.cells===null)st.cells=ks;else if(st.cells!==ks)st.cellsVary=true;
            });
          }else{
            var wrap=frm.querySelector('.lg-tl-wrap');
            st.box=wrap?{sw:wrap.scrollWidth,cw:wrap.clientWidth}:null;
            st.rows=frm.querySelectorAll('tr[data-lgtrade]').length;
          }
        }
      }catch(e){st.threw=String(e&&e.stack?e.stack:e);}
      Object.assign(st,drain());
      res.widths[px]=st;
    }
    out.widths[nm]=res;
  }
  // SIMPLE's SETUP . TF . CHART group (owner 2026-10-10): the three side by side in one cell, no sideways scroll, TF opens its picker, and a paste
  // into the row's chart link box saves with no Enter (a non-link is refused with the PASTE box's own message)
  function pasteInto(el,text){
    var ev=null;
    try{var dt=new DataTransfer();dt.setData('text/plain',text);ev=new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true});}catch(e){ev=null;}
    if(!ev||!ev.clipboardData){el.value=text;ev=new Event('paste',{bubbles:true,cancelable:true});}
    el.dispatchEvent(ev);
  }
  async function kitRun(){
    var w=W(),d=D(),res={widths:{}};
    await setWidth(KIT.w[0]);
    drain();
    try{res.seed=seed({vp:'laptop',theme:'glass',missed:2,view:'table',ledger:'simple'});}catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.seedErr=drain();
    for(var i=0;i<KIT.w.length;i++){
      var px=KIT.w[i],st={};
      try{
        await setWidth(px);
        w.eval('renderApp();');
        await sleep(150);
        var de=d.documentElement;st.innerW=w.innerWidth;st.scrollW=de.scrollWidth;st.clientW=de.clientWidth;
        var box=q('[data-lglist-frame="hm"] .lg-tl-wrap'),bb=box?box.getBoundingClientRect():null;
        st.box=box?{sw:box.scrollWidth,cw:box.clientWidth}:null;
        var RS='[data-lglist-frame="hm"] tr[data-lgtrade="'+KIT.tid+'"]';
        var kit=q(RS+' td.lg-c-kit');st.kit=!!kit;
        if(kit){
          var g=function(sel){var e=kit.querySelector(sel);if(!e)return null;var b=e.getBoundingClientRect();
            return {l:Math.round(b.left),r:Math.round(b.right),t:Math.round(b.top),b:Math.round(b.bottom),w:Math.round(b.width),
              shown:b.width>0&&b.height>0&&w.getComputedStyle(e).visibility!=='hidden',inBox:bb?(b.left>=bb.left-1&&b.right<=bb.right+1):null};};
          st.setup=g('select[data-hmfield="setup"][data-hmid="'+KIT.tid+'"]');
          st.tf=g('button.tf-btn[data-tid="'+KIT.tid+'"]');
          st.chart=g('input.hm-curl[data-field="chartUrl"][data-id="'+KIT.tid+'"]');
          var ci=kit.querySelector('input.hm-curl');st.chartEditable=!!(ci&&!ci.disabled&&!ci.readOnly&&ci.type==='text');st.chartPh=ci?ci.getAttribute('placeholder'):null;
          var tb=kit.querySelector('button.tf-btn');
          if(tb){tb.click();await sleep(80);st.tfPop=!!d.getElementById('tf-pop');st.tfPanel=!!q('.lg-panel[data-lgpanel="hm"]');try{w.eval('closeTfPicker();');}catch(e){}}
          w.eval('window.__probeData.length=0;window.__probeWrites.length=0;window._hmCurlNote=null;');
          ci=q(RS+' input.hm-curl');
          if(ci){pasteInto(ci,KIT.url+px+'/');await sleep(150);}
          st.pasteData=JSON.parse(w.eval('JSON.stringify(window.__probeData)'));
          var ts=q('[data-hmcurlst="'+KIT.tid+'"]');st.tick=ts?(ts.textContent||'').trim():null;st.tickShown=!!(ts&&ts.getBoundingClientRect().width>0);
          w.eval('window.__probeData.length=0;window.__probeWrites.length=0;');
          ci=q(RS+' input.hm-curl');
          if(ci){pasteInto(ci,'not a link');await sleep(150);}
          st.badWrites=JSON.parse(w.eval('JSON.stringify(window.__probeWrites)'));
          var ts2=q('[data-hmcurlst="'+KIT.tid+'"]');st.badMsg=ts2?(ts2.textContent||'').trim():null;
          w.eval('window._hmCurlNote=null;window.__probeData.length=0;window.__probeWrites.length=0;');
        }
      }catch(e){st.threw=String(e&&e.stack?e.stack:e);}
      Object.assign(st,drain());
      res.widths[px]=st;
    }
    out.kit=res;
  }
  var LSK=['el_lg_missed_real','el_lg_deps_real','el_lg_ai_real','el_home_journal_open'];
  function lsRead(){var o={};LSK.forEach(function(k){try{o[k]=W().localStorage.getItem(k);}catch(e){o[k]='ERR';}});return o;}
  // the own folds and (LEDGER step 12) the Filters row at the top of the accounts panel
  function foldStates(){var o={};Array.prototype.forEach.call(D().querySelectorAll('[data-hmfold]'),function(b){o[b.getAttribute('data-hmfold')]=b.getAttribute('aria-expanded');});
    var fb=D().querySelector('[data-lgfilt="hm"]');o.filters=fb?fb.getAttribute('aria-expanded'):null;return o;}
  function clickAll(){OWN.forEach(function(k){var b=D().querySelector('[data-hmfold="'+k+'"]');if(b)b.click();});var fb=D().querySelector('[data-lgfilt="hm"]');if(fb)fb.click();}
  async function foldRun(nm,cfg){
    var res={};
    await setVp(cfg.vp);
    drain();
    var sc={vp:cfg.vp,theme:cfg.theme,missed:2,view:'feed',ledger:'simple'};
    // the folds exactly as the app starts them on a fresh browser, before the seed (which resets them) touches anything
    try{res.init=JSON.parse(W().eval('JSON.stringify({missed:!!homeOwnOpen.missed,deps:!!homeOwnOpen.deps,ai:!!homeAiOpen,journal:!!homeJournalOpen})'));}
    catch(e){res.init='ERR '+(e&&e.stack?e.stack:e);}
    try{res.seed=seed(sc);}catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.seedErr=drain();
    res.start=foldStates();res.lsStart=lsRead();
    clickAll();                       // every own fold opens ...
    await sleep(80);
    res.opened=foldStates();res.lsOpened=lsRead();
    await reloadFrame();              // ... and a reload brings the page back with them open
    var sc2=Object.assign({keepLs:true},sc);
    try{res.seed2=seed(sc2);}catch(e){res.seed2='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.afterReload=foldStates();res.lsAfter=lsRead();res.err1=drain();
    clickAll();                       // every own fold closes ...
    await sleep(80);
    res.closed=foldStates();res.lsClosed=lsRead();
    await reloadFrame();              // ... and a reload brings it back with them closed
    try{res.seed3=seed(sc2);}catch(e){res.seed3='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(150);
    res.afterReload2=foldStates();res.err2=drain();
    if(cfg.cal){
      // the calendar default is a width test in the app's own script (it runs at page load): closed up to 600 px, open above - the house number
      res.cal={};
      var CW=[600,601];
      for(var ci=0;ci<CW.length;ci++){
        await setWidth(CW[ci]);
        await reloadFrame();
        res.cal[CW[ci]]=W().eval('homeCalOpen');
      }
      res.errCal=drain();
    }
    out.folds[nm]=res;
  }
  var started=false;
  fr.addEventListener('load',function(){
    if(started)return;started=true;   // a reload inside a fold run is not another run
    setTimeout(async function(){
      var w=W();
      try{
        out.VERSION=w.eval('typeof VERSION!=="undefined"?VERSION:null');
        out.renderApp=typeof w.renderApp;
        sink=hook(w);
      }catch(e){out.err=String(e);finish('hookfail');return;}
      if(out.renderApp!=='function'){finish('noboot');return;}
      // Firebase auth settles with no user and paints the SIGN IN screen; wait for it, then make
      // renderAuth a no-op so a late callback cannot paint over a case (report probe, 2026-09-28).
      out.authSettled=await waitFor(function(){return !!D().getElementById('tsu');},12000);
      try{w.eval('renderAuth=function(){};');}catch(e){out.notes.push('renderAuth stub: '+e);}
      await sleep(200);
      out.bootNoise=drain();
      overlays();
      try{
        w.__probeDataJson=JSON.stringify(DATA);
        w.__probeBarsJson=JSON.stringify(BARS);
        w.eval(__INSTALL__);
      }catch(e){out.err='install failed: '+(e&&e.stack?e.stack:e);finish('installfail');return;}
      out.hidden=!!D().hidden;
      for(var i=0;i<CASES.length;i++)await runCase(CASES[i][0],CASES[i][1]);
      for(var j=0;j<INTER.length;j++){
        try{await interact(INTER[j][0],INTER[j][1]);}
        catch(e){out.inter[INTER[j][0]]={threw:String(e&&e.stack?e.stack:e)};}
      }
      for(var k=0;k<PANELS.length;k++){
        try{await panelRun(PANELS[k][0],PANELS[k][1]);}
        catch(e){out.panels[PANELS[k][0]]={threw:String(e&&e.stack?e.stack:e)};}
      }
      for(var m=0;m<WIDTHS.length;m++){
        try{await widthRun(WIDTHS[m][0],WIDTHS[m][1],WIDTHS[m][2]);}
        catch(e){out.widths[WIDTHS[m][0]]={threw:String(e&&e.stack?e.stack:e)};}
      }
      if(WIDTHS.length){try{await kitRun();}catch(e){out.kit={threw:String(e&&e.stack?e.stack:e)};}}
      for(var f=0;f<FOLDS.length;f++){
        try{await foldRun(FOLDS[f][0],FOLDS[f][1]);}
        catch(e){out.folds[FOLDS[f][0]]={threw:String(e&&e.stack?e.stack:e)};}
      }
      out.barReads=W().__probeBarReads||0;
      finish('done');
    },2500);
  });
})();
</script>
</body></html>
"""

# Runs inside the app's own realm (indirect eval), so it can reach its top-level `let` bindings
# (trades, missedTrades, homeView, colRef, prefs ...), which are not window properties.
INSTALL_JS = r"""
(function(){
  window.__probeWrites=[];window.__probeData=[];
  function mkRef(name){
    var log=function(op){window.__probeWrites.push(name+'.'+op);return Promise.resolve();};
    var ref={
      add:function(){window.__probeWrites.push(name+'.add');return Promise.resolve({id:'probe_new'});},
      doc:function(id){return {
        update:function(d){window.__probeData.push({n:name,id:String(id),d:d});return log('update '+id);},
        set:function(){return log('set '+id);},
        delete:function(){return log('delete '+id);},
        get:function(){return Promise.resolve({exists:false,id:id,data:function(){return null;}});},
        onSnapshot:function(){return function(){};}};},
      where:function(){return ref;},orderBy:function(){return ref;},limit:function(){return ref;},
      get:function(){return Promise.resolve({docs:[],empty:true,size:0,forEach:function(){}});},
      onSnapshot:function(){return function(){};}
    };
    return ref;
  }
  window._missedRef=mkRef('missed_trades');
  colRef=mkRef('trades');
  var BARS=JSON.parse(window.__probeBarsJson);
  window._rtBarsSource=async function(tid){
    window.__probeBarReads=(window.__probeBarReads||0)+1;
    var d=BARS[String(tid)];return d?JSON.parse(JSON.stringify(d)):null;};
  // a headless page may never run animation frames; the chart's pan / zoom redraw waits on one
  window.requestAnimationFrame=function(cb){return setTimeout(function(){cb(performance.now());},0);};
  window.cancelAnimationFrame=function(h){clearTimeout(h);};
  window.__probeSeed=function(cj){
    var C=JSON.parse(cj),S=JSON.parse(window.__probeDataJson);
    prefs.theme=C.theme;applyTheme();
    trades=S.trades;missedTrades=C.missed?S.missed:[];
    // LEDGER improvement 8: the week card shows Friday to Sunday only; the probe keeps it off so a run on a Friday draws the same board
    try{HM_WEEK_CARD_DAYS.length=0;}catch(_e){}
    // LEDGER improvements 1 + 5: the daily loss limit (a case without one has none, as a fresh browser) and the day's losses dated TODAY in New York
    // time by the page's own ledgerTodayNY() - the same clock the bar and the tilt chips use
    if(C.stop>0)prefs.dailyStop=C.stop;else delete prefs.dailyStop;
    // LEDGER improvement 9: the monthly goal (a case without one has none, as a fresh browser) - the chart level and the words line read it
    if(C.goal>0)prefs.monthGoal=C.goal;else delete prefs.monthGoal;
    // the New York day this seed dates today's trades (and a goal case's deposit) with, kept for the judges (sample() hands it back as seedDay):
    // a run that crosses midnight between this seed and a later read of the clock still judges the month and the day the board was drawn for
    var td=ledgerTodayNY();window.__probeSeedDay=td;
    if(C.today&&C.today.length){trades=trades.concat(C.today.map(function(t){return Object.assign({},t,{date:td});}));}
    // LEDGER step 12: a Webull sync with a reconcile on file - its check is in the status line under the hero, no longer a chip in the hero
    wbSync={last_sync:Math.floor(Date.now()/1000)-300,recon:{ok:true,flat:true}};ntSync=null;
    ledgerEvents=S.ledger||[];lessons=S.lessons||[];
    // board 462: an account whose balance nobody knows prints --, so the probe types in a start of $0 for each account (START_EQUITY)
    window._ntBridge=null;accountEquity=0;localStorage.setItem('el_broker_equity',JSON.stringify({NinjaTrader:0,Webull:0}));
    // LEDGER improvement 9: a deposit this month (cfg depNow: only the second seed of goal/laptop/glass and of goal/laptop/account) - dated today,
    // on NinjaTrader unless the case names another account (depBroker). ledgerEvents is rebuilt from the fixture on every seed, so the next seed has
    // it gone again
    if(C.depNow>0)ledgerEvents=ledgerEvents.concat([{date:td,amount:C.depNow,desc:'probe goal deposit',broker:C.depBroker||'NinjaTrader'}]);
    // the account in view: all accounts unless the case names one (cfg broker: only the second seed of goal/laptop/account), as setBroker keeps it
    // (el_active_broker too, so a reload boots on the same one) - every other seed puts all accounts back in view
    activeBroker=C.broker||'';
    try{if(activeBroker)localStorage.setItem('el_active_broker',activeBroker);else localStorage.removeItem('el_active_broker');}catch(e){}
    // one custom tag, so the tag editors (a FULL table row, the trade panel) have a button to show
    customTags=[S.tag];
    // the legacy TRADES / JOURNAL tabs only draw behind ?oldtabs=1 (the app reads this flag on every render)
    window.LOG_OLDTABS_ESCAPE_HATCH=!!C.tab;window._lastLogTab=C.tab||undefined;
    activeTab=C.tab||'home';homeView=C.view;homeLedger=C.ledger;homeSheetId=null;
    homeRange='ALL';homeChip='ALL';homeQuery='';homeFeedMode='trade';homeChartMode=C.chartMode||'equity';
    homeStatsOpen=false;homeExtras=false;homeNewTradeOpen=false;
    // LEDGER step 11: every own fold starts closed and the calendar on its default for this width (open above 600 px), unless the case keeps what the page remembered
    if(!C.keepLs){
      homeAiOpen=false;homeAcctOpen=false;homeJournalOpen=false;homeOwnOpen.missed=false;homeOwnOpen.deps=false;
      try{['el_lg_ai_real','el_lg_acct_real','el_home_journal_open','el_lg_missed_real','el_lg_deps_real','el_lg_cal_real','el_lg_filters_hm'].forEach(function(k){localStorage.removeItem(k);});}catch(e){}
      homeCalOpen=(window.innerWidth||1200)>600;
    }
    window._hmMissedEdit=null;window._hmPasteNote=null;window._hmPasteLast=null;window._hmPasteAsk=null;
    window._thMenu=null;window._hmTblScrollL=0;window._hmTblScrollT=0;window._hmNote=null;
    window._hmJumpPrevView=null;window._hmSearchTyping=false;window._rtSheetTfFor={};
    try{localStorage.removeItem('el_paste_hold');}catch(e){}
    window.__probeWrites.length=0;
    try{window.scrollTo(0,0);}catch(e){}
    // Same tab as the last render, so no tab-switch fade: while .fade's transform animates, the
    // closed trade panel (position:fixed, parked off the right edge) is laid out inside the
    // animated wrapper and the page measures 720px wide on a phone for those 0.2s. That is a
    // transient of the tab switch, not of HOME, and only the first case would ever see it.
    window._lastRenderTab='home';
    renderApp();
    return 'OK';
  };
})();
"""


# ---------------------------------------------------------------- synthetic data

def _et_epoch(date, hms):
    """New York wall clock -> epoch seconds. Every probe date sits in late Sept / early Oct 2026,
    inside daylight time (EDT, UTC-4, until 2026-11-01), so a fixed offset is exact here."""
    y, m, d = (int(x) for x in date.split('-'))
    hh, mm, ss = (int(x) for x in (hms.split(':') + ['0'])[:3])
    return calendar.timegm((y, m, d, hh, mm, ss)) + 4 * 3600


def _q(px):
    return round(px * 4) / 4.0


def _pack(t0, step, n, px, rng):
    """The api/trade_bars.py _pack shape: 'off,o,h,l,c,v;...' with off = (bar start - t0) / step."""
    parts = []
    for i in range(n):
        o = _q(px)
        c = _q(px + rng.uniform(-3.0, 3.0))
        h = _q(max(o, c) + rng.uniform(0, 1.5))
        lo = _q(min(o, c) - rng.uniform(0, 1.5))
        parts.append('%d,%s,%s,%s,%s,%d' % (i, ('%.2f' % o).rstrip('0').rstrip('.'),
                                            ('%.2f' % h).rstrip('0').rstrip('.'),
                                            ('%.2f' % lo).rstrip('0').rstrip('.'),
                                            ('%.2f' % c).rstrip('0').rstrip('.'),
                                            rng.randint(40, 900)))
        px = c
    return {'t0': t0, 'step': step, 's': ';'.join(parts)}


def _bars_doc(date, t_in, t_out, px, with10s, seed, overnight=False):
    rng = random.Random(seed)
    e = _et_epoch(date, t_in)
    x = (_et_epoch(date, t_out) + (86400 if overnight else 0)) if t_out else None
    m0 = (e // 60) * 60 - 30 * 60
    last = (x if x else e) + 30 * 60
    n1 = (last - m0) // 60 + 1
    doc = {'v': 1, 'entry': {'t': e, 'px': px}, 'exit': ({'t': x, 'px': px + 5} if x else None),
           'b1m': dict(_pack(m0, 60, n1, px, rng), src='probe 1m', shift=0), 'complete': True}
    if with10s:
        s0 = (e // 10) * 10 - 600            # 60 bars before the entry: the trade view is a slice
        s_last = (x if x else e) + 600
        doc['b10s'] = dict(_pack(s0, 10, (s_last - s0) // 10 + 1, px, rng), src='probe 10s', shift=0)
    return doc


def _ps(date, t_in, hits, na=0, trend=True):
    """A ps1.1 point score: nine points, `hits` of them hit, `na` of them NA (never a 0)."""
    keys = [('ma200_10s', 'Above 200 EMA (10s)'), ('ma200_1m', 'Above 200 EMA (1m)'),
            ('ma200_5m', 'Above 200 EMA (5m)'), ('ma200_30m', 'Above 200 EMA (30m)'),
            ('y_low', "Above yesterday's low"), ('y_close', "Above yesterday's close"),
            ('y_high', "Above yesterday's high"), ('big_body', "Largest body since today's low"),
            ('big_vol', "Largest volume since today's low")]
    pts = []
    for i, (k, label) in enumerate(keys):
        if i < na:
            pts.append({'k': k, 'label': label, 'hit': None, 'val': None, 'ref': None,
                        'na_reason': 'no 10-second data'})
        else:
            pts.append({'k': k, 'label': label, 'hit': (i - na) < hits, 'val': 20012.25 + i,
                        'ref': 20001.5 + i, 'na_reason': None})
    hh, mm = (int(v) for v in t_in.split(':')[:2])
    sig = '%02d:%02d' % ((hh * 60 + mm - 1) // 60, (hh * 60 + mm - 1) % 60)
    rec = {'v': 'ps1.1', 'side': 'LONG', 'total': hits, 'max': 9 - na, 'na_count': na,
           'signal_bar': '%s %s:00' % (date, sig), 'fill': '%s %s' % (date, (t_in + ':00')[:8]),
           'tf': '1m', 'points': pts, 'src': 'probe', 'notes': []}
    if trend:
        rec['trend'] = {'k': 'd_trend', 'label': 'Daily trend up', 'hit': True, 'val': 5801.25,
                        'ref': 5760.0, 'na_reason': None}
    return rec


# The account's deposits and withdrawals (both on the NinjaTrader account). Every judge that counts them (the DEPOSITS fold chips and
# summary, the deposit rows in the list, the running ACCT balance) derives its expectation from THIS list, not from a hard-coded 1.
# The deposit comes a day after the first trade, so the very first trade runs on a $0 balance: its ACCT% must read -- (it read -Infinity%).
LEDGER_EVENTS = [
    {'date': '2026-09-29', 'amount': 1000.0, 'desc': 'probe deposit', 'broker': 'NinjaTrader'},
    {'date': '2026-09-30', 'amount': -250.0, 'desc': 'probe withdrawal', 'broker': 'NinjaTrader'},
]
START_EQUITY = 0.0          # the probe types in a start of $0 for each account (el_broker_equity; no broker reading)
PROBE_TAG = 'probe-tag'     # the one custom tag the probe defines, so the tag editors have a button to show
STUB_DEPOSIT = {'date': '2026-10-02', 'amount': '500', 'desc': 'probe stub deposit'}    # what the ADD DEPOSIT prompts are answered with


def build_data():
    T = []

    def tr(i, sym, side, date, t_in, t_out, tf, entry, exit_, size, mult, fees, **kw):
        d = 1 if side == 'LONG' else -1
        gross = round((exit_ - entry) * d * size * mult, 2)
        t = {'id': i, 'symbol': sym, 'type': side, 'date': date, 'entryTime': t_in, 'exitTime': t_out,
             'timeframe': tf, 'entry': entry, 'exit': exit_, 'size': size, 'grossPnl': gross, 'fees': fees,
             'pnl': round(gross - fees, 2), 'setup': 'CBU', 'grade': 'B', 'broker': 'NinjaTrader',
             'account': 'probe', 'notes': '', 'tags': [], 'source': 'probe', 'durationMins': 7}
        t.update(kw)
        T.append(t)

    tr('probe_t1', 'MNQ', 'LONG', '2026-09-30', '10:00:00', '10:07:00', '1m', 20000.25, 20012.5, 2, 2, 1.48,
       pointScore=_ps('2026-09-30', '10:00:00', 7, na=1),
       notes='probe trade with a note')
    tr('probe_t2', 'MNQ', 'SHORT', '2026-09-30', '11:15:00', '11:21:30', '10s, 1m', 20040.0, 20046.75, 1, 2,
       0.74, pointScore=_ps('2026-09-30', '11:15:00', 3, na=2), chartUrl='https://www.tradingview.com/x/PROBE0/')
    # a second chart link (probe_t2 has the first), so OPEN ALL has two distinct links to open; probe_t3 is not the newest trade without one,
    # so the PASTE box still files its link on the same trade as before
    tr('probe_t3', 'MES', 'LONG', '2026-10-01', '09:45:10', '09:52:40', '10s', 5801.0, 5804.25, 3, 5, 2.22,
       pointScore=_ps('2026-10-01', '09:45:10', 6, na=0, trend=False), chartUrl='https://www.tradingview.com/x/PROBE1/')
    tr('probe_t4', 'MES', 'SHORT', '2026-09-29', '14:02:00', '14:30:00', '5m', 5790.5, 5786.0, 1, 5, 0.74,
       statsExcluded=True, grade='C')
    tr('probe_t5', 'MNQ', 'LONG', '2026-09-28', '09:31:00', '09:33:00', '1m', 19950.0, 19947.25, 1, 2, 0.74,
       pointScore=_ps('2026-09-28', '09:31:00', 0, na=9))
    tr('probe_t6', 'MNQ', 'SHORT', '2026-10-01', '13:05:00', '13:12:00', '1m', 20110.5, 20101.0, 1, 2, 0.74,
       pointScore=_ps('2026-10-01', '13:05:00', 5, na=1))
    tr('probe_s1', 'AAPL', 'LONG', '2026-09-30', '15:30:00', '15:55:00', '5m', 231.4, 232.1, 50, 1, 0.0,
       broker='Webull', setup='Breakout')
    # a flat trade (entry == exit, no fee): neither a win nor a loss - the WINS and LOSSES chips must leave it out
    tr('probe_z1', 'MNQ', 'LONG', '2026-09-29', '15:10:00', '15:15:00', '1m', 20000.0, 20000.0, 1, 2, 0.0,
       notes='a flat trade: neither a win nor a loss')
    # entered 09-30 at 23:55, held 25 minutes: it CLOSES on 10-01 (the New York day it belongs to)
    tr('probe_o1', 'MNQ', 'SHORT', '2026-09-30', '23:55:00', '00:20:00', '1m', 20050.0, 20044.5, 1, 2, 0.74,
       durationMins=25)
    T.sort(key=lambda t: (t['date'], t['entryTime']))

    missed = [
        {'id': 'probe_m1', 'url': 'https://www.tradingview.com/x/PROBEM1/', 'setup': 'CBU', 'symbol': 'MNQ',
         'date': '2026-09-30', 'entryTime': '10:30', 'type': 'LONG', 'entry': 20030.0, 'stop': 20015.0,
         'target': 20060.0, 'note': 'probe: saw it, did not take it', 'source': 'form',
         'pointScore': _ps('2026-09-30', '10:30', 5, na=0)},
        {'id': 'probe_m2', 'url': '', 'setup': 'Fade', 'symbol': 'TSLA', 'date': '2026-10-01',
         'entryTime': '14:10', 'type': 'SHORT', 'entry': None, 'stop': None, 'target': None, 'note': '',
         'source': 'paste'},
    ]

    bars = {}
    px = {'MNQ': 20000.0, 'MES': 5800.0}
    for i, t in enumerate(T):
        if t['symbol'] in px:
            bars[t['id']] = _bars_doc(t['date'], t['entryTime'], t['exitTime'], px[t['symbol']],
                                      True, 1000 + i, overnight=(t['id'] == 'probe_o1'))
    bars['missed_probe_m1'] = _bars_doc('2026-09-30', '10:30:00', None, 20030.0, True, 77)
    ledger = [dict(ev) for ev in LEDGER_EVENTS]
    lessons =[{'id': 'probe_l1', 'title': 'Chased a breakout and overtraded the open', 'date': '2026-09-30',
                'tags': ['psychology', 'risk management', 'entries'],
                'body': 'Entered the first push without waiting for the pullback. ' * 6
                        + 'A_very_long_unbroken_word_that_has_no_spaces_in_it_at_all_' * 4}]
    return {'trades': T, 'missed': missed, 'ledger': ledger, 'lessons': lessons, 'tag': PROBE_TAG}, bars


# ---------------------------------------------------------------- harness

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


def _render_page(chrome, root, alt_index, cases, inter, qs, data_obj, bars, panels=None, widths=None, folds=None):
    """One render of the probe page in a fresh headless Chrome. Returns (data, error message or None)."""
    pdir = tempfile.mkdtemp(prefix='_homeprobe_', dir=root)
    ppath = os.path.join(pdir, 'probe.html')
    html = (PROBE_HTML.replace('<script>', '<script>' + DAILY_CHECK_JS, 1)
            .replace('__QS__', qs)
            .replace('__CASES__', json.dumps(cases))
            .replace('__INTER__', json.dumps(inter))
            .replace('__VP__', json.dumps(VIEWPORTS))
            .replace('__DATA__', json.dumps(data_obj))
            .replace('__BARS__', json.dumps(bars))
            .replace('__PASTE__', json.dumps(PASTE_URL))
            .replace('__PANELS__', json.dumps(panels or []))
            .replace('__WIDTHS__', json.dumps(widths or []))
            .replace('__FOLDS__', json.dumps(folds or []))
            .replace('__HOUSE__', json.dumps(HOUSE_WIDTHS))
            .replace('__OWN__', json.dumps(OWN_FOLDS))
            .replace('__OLDMARKS__', json.dumps(OLD_MARKS))
            .replace('__STUBDEP__', json.dumps(STUB_DEPOSIT))
            .replace('__KIT__', json.dumps({'w': KIT_WIDTHS, 'tid': KIT_TID, 'url': KIT_URL}))
            .replace('__INSTALL__', json.dumps(INSTALL_JS)))
    io.open(ppath, 'w', encoding='utf-8').write(html)

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(root, alt_index))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    prof = tempfile.mkdtemp(prefix='homeprobe-')
    try:
        out = subprocess.run(
            [chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
             '--user-data-dir=' + prof, '--virtual-time-budget=120000', '--window-size=1500,1000',
             '--dump-dom', 'http://127.0.0.1:%d/%s/probe.html' % (port, os.path.basename(pdir))],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300).stdout
    except Exception as e:
        return None, 'chrome failed: %s' % e
    finally:
        srv.shutdown()
        shutil.rmtree(pdir, ignore_errors=True)
        shutil.rmtree(prof, ignore_errors=True)

    m = re.search(r'HOMEPROBE: (\{.*?\})</pre>', out or '', re.S)
    if not m:
        return None, 'probe produced no readout'
    try:
        data = json.loads(m.group(1).replace('&quot;', '"').replace('&amp;', '&')
                          .replace('&lt;', '<').replace('&gt;', '>'))
    except Exception as e:
        return None, 'unreadable readout: %s' % e
    return data, None


def _attempt(chrome, root, alt_index, split=None):
    """Lint index.html for identifiers the clean-up removed, render every case and interaction once in a fresh headless Chrome, then the
    ?oldboards=1 page (which must draw the same board) in a second page load.
    Returns (verdict, fails, notes, data, retry_worthy)."""
    probs = _removed_lint(root, alt_index)
    if probs:
        return FAIL, probs, [], None, False
    data_obj, bars = build_data()
    # Every pass is a page load of its own in a Chrome of its own, two at once, or with --part one after the other (tools/page_parts.py):
    # on a full PC all of them one after the other took 270 s of the 300 of tools/post_push_tests.py (27 December)
    half = (len(CASES) + 1) // 2
    jobs = [('', (CASES[:half], INTERACTIONS, '', data_obj, bars)),
            ('', (CASES[half:], [], '', data_obj, bars)),
            ('?oldboards=1 pass: ', (FLAG_CASES, [], '?oldboards=1', data_obj, bars)),
            ('trade panel pass: ', ([], [], '', data_obj, bars, PANEL_CASES)),
            ('width sweep pass: ', ([], [], '', data_obj, bars, None, WIDTH_RUNS)),
            ('fold pass (reload): ', ([], [], '', data_obj, bars, None, None, FOLD_RUNS))]
    got = page_parts.draw(jobs, lambda j: _render_page(chrome, root, alt_index, *j[1]), split,
                          split and page_parts.parts_file('home', [alt_index or os.path.join(root, 'index.html'), os.path.abspath(__file__)]),
                          lambda g: not g[1] and g[0].get('why') == 'done')
    if got is None:
        return PASS, [], [], None, False
    for (name, _), (_, err) in zip(jobs, got):
        if err:
            return INCONCLUSIVE, [name + err], [], None, True
    data, more, flag, pnl, wid, fld = [g[0] for g in got]
    data.setdefault('cases', {}).update(more.get('cases') or {})   # the second half of the cases; what else that load reported counts too
    for k, v in (more.get('bootNoise') or {}).items():
        was = (data.get('bootNoise') or {}).get(k)
        data.setdefault('bootNoise', {})[k] = (was + v) if isinstance(was, list) and isinstance(v, list) else (was or v)
    if more.get('err') or more.get('why') != data.get('why'):
        data.update({k: more.get(k) for k in ('err', 'why', 'renderApp') if k in more})
    if os.environ.get('HOMEPROBE_DUMP'):
        io.open(os.path.join(root, '_homeprobe_dump.json'), 'w', encoding='utf-8').write(
            json.dumps({'main': data, 'flag': flag, 'panels': pnl, 'widths': wid, 'folds': fld}, indent=1, ensure_ascii=False))
    data['flag'] = flag
    data['panels'] = pnl
    data['widths'] = wid
    data['folds'] = fld
    return _judge(data, data_obj)


def _close_day(t):
    """The New York day a trade closed - the same rule as the app's ledgerCloseDay."""
    import datetime
    if t.get('exitDate'):
        return t['exitDate'][:10]
    parts = [int(x) for x in (t.get('entryTime') or '').split(':')]
    dur = t.get('durationMins') or 0
    if t.get('date') and parts and dur > 0:
        e = parts[0] * 3600 + (parts[1] if len(parts) > 1 else 0) * 60 + (parts[2] if len(parts) > 2 else 0)
        add = (e + dur * 60) // 86400
        if add > 0:
            return (datetime.date.fromisoformat(t['date']) + datetime.timedelta(days=add)).isoformat()
    return t['date']


def _close_key(t):
    parts = [int(x) for x in (t.get('exitTime') or t.get('entryTime') or '0').split(':')]
    secs = parts[0] * 3600 + (parts[1] if len(parts) > 1 else 0) * 60 + (parts[2] if len(parts) > 2 else 0)
    return '%s %05d' % (_close_day(t), secs)


def el_money(v, signed=False, compact_from=100000):
    """index.html elMoney (board 145-D: ONE money format on the ledger pages; tools/money_fmt_probe.py pins the JS)."""
    if v is None or v == '':
        return '\u2014'
    jr = lambda x: int(math.floor(x + 0.5))
    n = float(v)
    a = abs(n)
    if a >= compact_from:
        body = ('$%.2fM' % (jr(a / 1e4) / 100)) if a >= 999950 else ('$%.1fk' % (jr(a / 100) / 10))
    elif a >= 1000:
        body = '$' + format(jr(a), ',')
    else:
        c = jr(a * 100) / 100
        body = ('$' + format(jr(a), ',')) if c >= 1000 else ('$%.2f' % c)
        if c == 0:
            n = 0
    return ('-' if n < 0 else ('+' if signed and n > 0 else '')) + body


def _signed(v):
    """ledgerSigned (board 145-D): elMoney signed."""
    return el_money(v, signed=True)


def expected_days(trades):
    """{close day: signed net} - what each day header of the frame must read."""
    nets = {}
    for t in trades:
        k = _close_day(t)
        nets[k] = nets.get(k, 0.0) + t['pnl']
    return {k: _signed(round(v, 2)) for k, v in nets.items()}


def ledger_net():
    """The net of every deposit and withdrawal in the fixture (the DEPOSITS fold summary prints it)."""
    return round(sum(ev['amount'] for ev in LEDGER_EVENTS), 2)


def expected_balances(trades, ledger, broker=None):
    """{trade id: running account balance after that trade} - a mirror of the app's _hmRunningBalances(). The events and trades are scoped to
    `broker` (None = ALL accounts; an event without a broker is NinjaTrader's). A day's events are added when the first trade on or after that
    day is reached, except the ones dated on or before the very first trade, which open the account. The probe sets no starting equity."""
    by_date = {}
    for ev in ledger:
        if broker and (ev.get('broker') or 'NinjaTrader') != broker:
            continue
        by_date[ev['date']] = by_date.get(ev['date'], 0.0) + ev['amount']
    tr = sorted((t for t in trades if not broker or (t.get('broker') or '') == broker),
                key=lambda t: (t['date'], t.get('entryTime') or ''))
    first = tr[0]['date'] if tr else None
    bal, applied = 0.0, set()
    for d in sorted(by_date):
        if first is None or d <= first:
            bal += by_date[d]
            applied.add(d)
    if bal == 0 and START_EQUITY > 0:
        bal = START_EQUITY
    out = {}
    for t in tr:
        for d in sorted(by_date):
            if d not in applied and d <= t['date']:
                bal += by_date[d]
                applied.add(d)
        bal = round(bal + t['pnl'], 2)
        out[t['id']] = bal
    return out


def _usd(v):
    """ledgerMoney (board 145-D): elMoney."""
    return el_money(v)


def _cents(text):
    """'$1,234.56' / '-$12.00' -> integer cents, None when it is not a plain dollar amount."""
    m = re.match(r'^(-?)\$([\d,]+)\.(\d\d)$', (text or '').strip())
    if not m:
        return None
    v = int(m.group(2).replace(',', '')) * 100 + int(m.group(3))
    return -v if m.group(1) else v


# LEDGER improvements 3 + 6 (2026-10-12): REAL's More stats carries three own groups after Account, judged from the fixture trades
# LEDGER redesign step 3 (2026-11-01): the time-of-day strip left the calendar panel and is the LAST group of More stats
MORE_GROUPS = 'Returns,Risk,Mix,Account,Entry quality,Setups,Grades,Discipline,Missed trades,Fees,Time of day'   # LEDGER UI r2 step 11: shorter group names
RULES_DEFAULT = {'minPts': 5, 'setup': True, 'maxSize': None}     # LEDGER improvement 2: the rules a fresh browser checks


def _edge_expect(trades, broker):
    L = [t for t in trades if not t.get('statsExcluded') and (not broker or t.get('broker') == broker)]

    def agg(a):
        n = len(a)
        net = sum(t['pnl'] for t in a)
        w = sum(1 for t in a if t['pnl'] > 0)
        return n, net, (net / n if n else 0.0), (int(math.floor(w / n * 100 + 0.5)) if n else 0)

    def tr(n):
        return '%d trade%s' % (n, '' if n == 1 else 's')
    out = {}
    sc = [t for t in L if (t.get('pointScore') or {}).get('total') is not None and (t.get('pointScore') or {}).get('max') is not None]
    if sc:
        rows = []
        for lab, lo, hi in (('7-9', 7, 99), ('4-6', 4, 6), ('0-3', 0, 3)):
            n, net, avg, wr = agg([t for t in sc if lo <= t['pointScore']['total'] <= hi])
            rows.append(['Score %s \u00b7 %d tr \u00b7 %d%%' % (lab, n, wr), ('avg', avg)] if n else ['Score ' + lab, 'no trades'])
        rows.append(['Not scored', '%d tr' % (len(L) - len(sc))])   # LEDGER UI r2 step 11: 'tr'
        out['Entry quality'] = rows
    for key, title, mx in (('setup', 'Setups', 6), ('grade', 'Grades', 5)):
        m = {}
        for t in L:
            k = str(t.get(key) if t.get(key) is not None else '').strip()
            if k and k != '\u2014':
                m.setdefault(k, []).append(t)
        ks = sorted(((k,) + agg(v) for k, v in m.items()), key=lambda x: -x[2])
        if ks:
            rows = [['%s \u00b7 %d tr \u00b7 %d%%' % (k, n, wr), ('net', net)] for k, n, net, avg, wr in ks[:mx]]
            if len(ks) > mx:
                rows.append(['and %d more' % (len(ks) - mx), ''])
            out[title] = rows
    # LEDGER improvement 2: the Discipline group, each rule kept of the trades it could judge (default rules)
    C = [_rule_check(t) for t in L]
    keys = [c['label'] for c in _rule_check({})]
    if L and keys:
        def pc(a, b):
            return ('%d%%' % int(math.floor(a / b * 100 + 0.5))) if b else '--'
        alln = sum(1 for c in C if all(x['ok'] is not False for x in c))
        rows = [['All rules kept', '%d of %d · %s' % (alln, len(L), pc(alln, len(L)))]]
        for i, lab in enumerate(keys):
            j = [c[i] for c in C if c[i]['ok'] is not None]
            ok = sum(1 for x in j if x['ok'])
            rows.append([lab, '%d of %d · %s' % (ok, len(j), pc(ok, len(j)))])
        out['Discipline'] = rows
    return out


def _rule_check(t, R=None):
    R = R or RULES_DEFAULT
    out = []
    if R.get('minPts'):
        ps = t.get('pointScore') or {}
        sc = ps.get('total') is not None and ps.get('max') is not None
        out.append({'label': 'Point score %d+' % R['minPts'], 'ok': (ps['total'] >= R['minPts']) if sc else None,
                    'got': ('%d/%d' % (ps['total'], ps['max'])) if sc else 'not scored'})
    if R.get('setup'):
        v = str(t.get('setup') if t.get('setup') is not None else '').strip()
        out.append({'label': 'Setup tagged', 'ok': bool(v) and v != '—', 'got': v if (v and v != '—') else 'none'})
    if R.get('maxSize'):
        z = t.get('size') or 0
        out.append({'label': 'Size %d or less' % R['maxSize'], 'ok': z <= R['maxSize'], 'got': str(z)})
    return out


def _rules_text(t):
    C = _rule_check(t)
    if not C:
        return 'no rules set'
    return ' · '.join(('- ' if c['ok'] is None else ('✓ ' if c['ok'] else '✗ ')) + c['label']
                           + ('' if c['ok'] is True else ' (%s)' % c['got']) for c in C)


def _signed_cents(text):
    m = re.match(r'^([+-])\$([\d,]+)\.(\d\d)$', (text or '').strip())
    if not m:
        return None
    v = int(m.group(2).replace(',', '')) * 100 + int(m.group(3))
    return -v if m.group(1) == '-' else v


def _tod_expect(trades, broker):
    """LEDGER improvement 4: (slot 'HH:MM', title) for the 13 half hours 09:30-15:30, and the outside-the-session line."""
    L = [t for t in trades if (not broker or t.get('broker') == broker) and t.get('entryTime')]

    def secs(s):
        hh, mm = (int(v) for v in str(s).split(':')[:2])
        return hh * 3600 + mm * 60
    B = [[34200 + i * 1800, 0, 0.0] for i in range(13)]
    off_n, off_v = 0, 0.0
    for t in L:
        i = (secs(t['entryTime']) - 34200) // 1800
        if 0 <= i < 13:
            B[i][1] += 1
            B[i][2] += t['pnl']
        else:
            off_n += 1
            off_v += t['pnl']

    def hm(x):
        return '%02d:%02d' % (x // 3600, x % 3600 // 60)

    def tr(n):
        return '%d trade%s' % (n, '' if n == 1 else 's')
    slots = [(hm(s), '%s-%s ET: %s, %s' % (hm(s), hm(s + 1800), tr(n), _signed(v)), n > 0) for s, n, v in B]
    off = ('off-hours %d tr %s' % (off_n, _signed(off_v))) if off_n else ''   # LEDGER UI r2 step 16 (item 24)
    return slots, off


def _fees_expect(trades, broker):
    """LEDGER improvement 10: fees by close month and account, newest first, at most 6 rows."""
    MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    m = {}
    for t in trades:
        if (broker and t.get('broker') != broker) or not (t.get('fees') or 0) > 0:
            continue
        k = (_close_day(t)[:7], t.get('broker') or 'other')
        m[k] = m.get(k, 0.0) + t['fees']
    ks = sorted(m, reverse=True)
    rows = [['%s %s \u00b7 %s' % (MN[int(mo[5:7]) - 1], mo[:4], b), _usd(m[(mo, b)])] for mo, b in ks[:6]]
    if len(ks) > 6:
        rows.append(['and %d more' % (len(ks) - 6), ''])
    return rows


def _missed_expect(missed):
    M = [m for m in missed if m.get('date')]
    if not M:
        return None
    by = {}
    for m in M:
        k = str(m.get('setup') or '').strip() or 'no setup'
        by[k] = by.get(k, 0) + 1
    top = sorted(by, key=lambda k: -by[k])[0]
    lo = sum(1 for m in M if m.get('type') != 'SHORT')
    return [['Should have traded', '%d entr%s' % (len(M), 'y' if len(M) == 1 else 'ies')],
            ['Most missed setup', '%s (%d)' % (top, by[top])], ['Long / short', '%d / %d' % (lo, len(M) - lo)]]


def _judge_edge_groups(nm, r, trades, fails, missed=None, goal=None):
    got, exp = r.get('moreRows') or {}, _edge_expect(trades, r.get('msBroker') or '')
    me = _missed_expect(missed or [])
    if me:
        exp['Missed trades'] = me
    fe = _fees_expect(trades, r.get('msBroker') or '')
    if fe:
        exp['Fees'] = fe
    slots, off = _tod_expect(trades, r.get('msBroker') or '')
    if [tuple(x) for x in (r.get('tod') or [])] != slots:
        fails.append('%s: the time of day strip reads %r, expected %r' % (nm, r.get('tod'), slots))
    if (r.get('todOff') or '') != off:
        fails.append('%s: the time of day strip outside line reads %r, expected %r' % (nm, r.get('todOff'), off))
    # LEDGER improvement 9: the month goal words line ([data-hmgoal]) shows while a goal is set (`goal`, the case's prefs.monthGoal) and only then
    if r.get('goal') and not goal:
        fails.append('%s: the month goal line shows although no goal is set' % nm)
    elif goal and not r.get('goal'):
        fails.append('%s: the month goal line ([data-hmgoal]) is missing although a goal of %s is set' % (nm, _usd(goal)))
    for title, rows in exp.items():
        g = got.get(title)
        if g is None:
            fails.append('%s: More stats has no %r group' % (nm, title))
            continue
        if [x[0] for x in g] != [x[0] for x in rows]:
            fails.append('%s: More stats %r rows read %r, expected %r' % (nm, title, [x[0] for x in g], [x[0] for x in rows]))
            continue
        for (gl, gv), (el, ev) in zip(g, rows):
            if isinstance(ev, tuple):
                txt = gv[:-4] if ev[0] == 'avg' and gv.endswith(' avg') else (None if ev[0] == 'avg' else gv)
                c = _signed_cents(txt)
                if c is None or abs(c - round(ev[1] * 100)) > 1:
                    fails.append('%s: More stats %r row %r reads %r, expected %s %s' % (nm, title, gl, gv, _signed(ev[1]), ev[0]))
            elif gv != ev:
                fails.append('%s: More stats %r row %r reads %r, expected %r' % (nm, title, gl, gv, ev))


def _pct_val(text):
    """'+12.34%' / '-0.50%' -> float, None when it is not a plain percentage."""
    m = re.match(r'^([+-]?\d+\.\d\d)%$', (text or '').strip())
    return float(m.group(1)) if m else None


def _judge_acct_cells(tag, label, got, exp_bal, T, fails):
    """The FULL table's ACCT / ACCT% cells (`got` = {trade id: {acct, pct}}) against the running balances `exp_bal`."""
    if not got:
        fails.append('%s: no FULL table rows were read for %s' % (tag, label))
        return
    if sorted(got) != sorted(exp_bal):
        fails.append('%s: the FULL table lists %s trades for %s, expected %s' % (tag, sorted(got), label, sorted(exp_bal)))
        return
    for tid, bal in sorted(exp_bal.items()):
        c = got[tid]
        pnl = T[tid]['pnl']
        a, p = c.get('acct'), c.get('pct')
        if a is None or p is None:
            fails.append('%s: %s - the row of %s has no ACCT or ACCT%% cell (%r)' % (tag, label, tid, c))
            continue
        if re.search(r'NaN|undefined', a + ' ' + p):
            fails.append('%s: %s - the ACCT cells of %s read %r / %r' % (tag, label, tid, a, p))
            continue
        if _cents(a) != int(round(bal * 100)):
            fails.append('%s: %s - the ACCT cell of %s reads %r, the running balance after it is %s' % (tag, label, tid, a, _usd(bal)))
        if not pnl:
            if p != '--':
                fails.append('%s: %s - the ACCT%% cell of the $0 trade %s reads %r, expected --' % (tag, label, tid, p))
            continue
        before = round(bal - pnl, 2)
        if before == 0:
            # no balance before the trade (the first trade, before the deposit): no percentage - the page printed -Infinity% here
            if p != '--':
                fails.append('%s: %s - the ACCT%% cell of %s reads %r on a $0 balance before it, expected --' % (tag, label, tid, p))
            continue
        want = pnl / before * 100
        got_p = _pct_val(p)
        if got_p is None or abs(got_p - want) > 0.0101:
            fails.append('%s: %s - the ACCT%% cell of %s reads %r, expected %+.2f%% (net %s on a $%s balance before it)'
                         % (tag, label, tid, p, want, format(pnl, ',.2f'), format(before, ',.2f')))


def _judge_panels(panels, data_obj):
    """LEDGER unify step 9: the shared trade panel opened from the list, on a laptop and a phone, in glass / paper / MONO."""
    fails, unfinished = [], []
    cases = (panels or {}).get('panels') or {}
    T = {t['id']: t for t in data_obj['trades']}
    n_trades = len(data_obj['trades'])
    for nm, cfg in PANEL_CASES:
        r = cases.get(nm)
        tag = 'trade panel %s' % nm
        if r is None:
            unfinished.append('%s: never ran' % tag)
            continue
        if r.get('threw'):
            fails.append('%s: the probe itself threw -- %s' % (tag, _first(r['threw'])))
            continue
        if r.get('seed') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('seed'))))
            continue
        _errs(tag + ' (render)', r.get('seedErr') or {}, fails)
        st = r.get('steps') or {}
        base = r.get('base') or {}
        phone = cfg['vp'] == 'phone'
        sheet = cfg['vp'] in ('phone', 'edge600')      # 600 px and under: a bottom sheet; above: a right-hand panel
        t1, t2 = T[cfg['tid']], T[cfg['tid2']]
        want = {cfg['tid']: (t1['symbol'], _signed(t1['pnl']), t1['type'], 'lg-up' if t1['pnl'] > 0 else 'lg-down'),
                cfg['tid2']: (t2['symbol'], _signed(t2['pnl']), t2['type'], 'lg-up' if t2['pnl'] > 0 else 'lg-down')}
        for step_name in ('open', 'rerender', 'esc', 'outside', 'button', 'switch', 'room', 'delete',
                          'scrollkeep'):
            s = st.get(step_name) or {}
            _errs('%s, %s' % (tag, step_name), s, fails)
            if s.get('threw'):
                fails.append('%s, %s: %s' % (tag, step_name, _first(s['threw'])))

        def says(label, s, tid):
            """The panel in `s` shows trade `tid`: its id, symbol, signed net (with the right colour token) and side."""
            sym, net, side, cls = want[tid]
            if s.get('trade') != tid:
                fails.append('%s: %s - the panel is tied to trade %r, expected %r' % (tag, label, s.get('trade'), tid))
            if s.get('sym') != sym:
                fails.append('%s: %s - the panel header shows %r, expected %s' % (tag, label, s.get('sym'), sym))
            if s.get('net') != net:
                fails.append('%s: %s - the panel net reads %r, expected %s' % (tag, label, s.get('net'), net))
            elif cls not in (s.get('netCls') or '').split():
                fails.append('%s: %s - the panel net is not coloured with %s (class %r)' % (tag, label, cls, s.get('netCls')))
            if s.get('side') != side:
                fails.append('%s: %s - the panel side tag reads %r, expected %s' % (tag, label, s.get('side'), side))

        def room(label, g):
            """A page with no panel open: nothing of it left behind, the page exactly as big as before the first open."""
            g = g or {}
            if g.get('nodes'):
                fails.append('%s: %s - %s trade panel node(s) are still in the page (a closed panel must not be in it)'
                             % (tag, label, g.get('nodes')))
            for k, nice in (('sw', 'width'), ('sh', 'height')):
                if g.get(k) is None or base.get(k) is None or abs(g[k] - base[k]) > 1:
                    fails.append('%s: %s - the page is %s px %s, it was %s before the panel opened (a closed panel takes room)'
                                 % (tag, label, g.get(k), nice, base.get(k)))
            if g.get('kids') != base.get('kids'):
                fails.append('%s: %s - <body> holds %s elements, it held %s before the panel opened'
                             % (tag, label, g.get('kids'), base.get('kids')))

        if base.get('nodes'):
            fails.append('%s: the panel is in the page before anything was opened (%s node(s))' % (tag, base.get('nodes')))
        # -- a control inside a row
        if cfg['view'] == 'table':
            sk = st.get('skip') or {}
            _errs('%s, a click on a control in a row' % tag, sk, fails)
            if sk.get('found') != [True, True]:
                fails.append('%s: the TABLE row has no grade select or notes box to click (%r)' % (tag, sk.get('found')))
            elif sk.get('nodes'):
                fails.append('%s: a click on the grade select or the notes box inside a row opened the trade panel' % tag)
        # -- open
        o = st.get('open') or {}
        if not o.get('clicked') or not o.get('exists'):
            fails.append('%s: a click on the row of %s did not open the trade panel (row found=%s)' % (tag, cfg['tid'], o.get('clicked')))
            continue
        says('open', o, cfg['tid'])
        want_mode = 'sheet' if sheet else 'side'
        if o.get('mode') != want_mode:
            fails.append('%s: the panel mode is %r, expected %r (%s)' % (tag, o.get('mode'), want_mode, 'phone = bottom sheet, laptop = right-hand panel'))
        vis = (o.get('vis') or ',,0').split(',')
        if vis[0] not in ('block', 'flex') or vis[1] != 'visible' or float(vis[2] or 0) < 0.5:
            fails.append('%s: the open panel is not visible (display,visibility,opacity = %s)' % (tag, o.get('vis')))
        if o.get('role') != 'dialog' or o.get('modal') != 'true':
            fails.append('%s: the panel is not marked role=dialog aria-modal=true (%r, %r)' % (tag, o.get('role'), o.get('modal')))
        rc, vw, vh = o.get('rect') or {}, o.get('vw') or 0, o.get('vh') or 0
        if sheet:
            if not (rc.get('l') == 0 and rc.get('w') == vw and rc.get('b') == vh):
                fails.append('%s: on a phone the panel should be a bottom sheet the full width and sitting on the bottom edge '
                             '(left=%s width=%s bottom=%s, screen %sx%s)' % (tag, rc.get('l'), rc.get('w'), rc.get('b'), vw, vh))
            if (rc.get('h') or 0) > 0.9 * vh or (rc.get('t') or 0) < 0.1 * vh:
                fails.append('%s: the phone sheet is %spx tall with its top at %spx on a %spx screen: it must leave a strip of '
                             'page above it to tap (at most 90%% of the height)' % (tag, rc.get('h'), rc.get('t'), vh))
        else:
            if not (abs((rc.get('r') or 0) - vw) <= 1 and abs((rc.get('h') or 0) - vh) <= 1 and 380 <= (rc.get('w') or 0) <= 460):
                fails.append('%s: on a laptop the panel should be a right-hand panel 380-460px wide and the full height '
                             '(right=%s width=%s height=%s, screen %sx%s)' % (tag, rc.get('r'), rc.get('w'), rc.get('h'), vw, vh))
            if cfg['vp'] == 'laptop' and (rc.get('l') or 0) < 200:
                fails.append('%s: the laptop panel starts %spx from the left, it covers the page' % (tag, rc.get('l')))
        if o.get('inApp'):
            fails.append('%s: the panel is inside #app, which every redraw rebuilds - it must live in <body>' % tag)
        slots = (o.get('slots') or '').split(',')
        if [x for x in slots if x != 'ignore'] != ['head', 'chart', 'numbers', 'notes', 'actions']:
            fails.append('%s: the panel slots come in the order %r, expected head, chart, numbers, notes, actions' % (tag, o.get('slots')))
        elif slots != ['head', 'chart', 'ignore', 'numbers', 'notes', 'actions']:
            fails.append('%s: the IGNORE IN METRICS block should sit between the chart and the numbers (slots: %r)' % (tag, o.get('slots')))
        if o.get('bodyWide'):
            fails.append('%s: the panel body scrolls sideways' % tag)
        g = o.get('g') or {}
        # the page never scrolls sideways while the panel is open, at any of the panel widths (375, 600, 601, 1366)
        if (g.get('sw') or 0) > (g.get('cw') or 0) + 1:
            fails.append('%s: the page scrolls sideways while the panel is open (scrollWidth %s > %s)' % (tag, g.get('sw'), g.get('cw')))
        if abs((g.get('sw') or 0) - (base.get('sw') or 0)) > 1 or abs((g.get('sh') or 0) - (base.get('sh') or 0)) > 1:
            fails.append('%s: opening the panel changed the page size from %sx%s to %sx%s (it must sit over the page)'
                         % (tag, base.get('sw'), base.get('sh'), g.get('sw'), g.get('sh')))
        if not o.get('focusIn'):
            fails.append('%s: focus did not move into the panel when it opened' % tag)
        if not o.get('grade') or not o.get('setup'):
            fails.append('%s: the panel has no grade / setup select (grade=%s setup=%s)' % (tag, o.get('grade'), o.get('setup')))
        if not o.get('ignore') or not o.get('notes'):
            fails.append('%s: the panel lost IGNORE IN METRICS or the notes box (ignore=%s notes=%s)' % (tag, o.get('ignore'), o.get('notes')))
        b = o.get('buttons') or {}
        if not (b.get('edit') and b.get('tv') and b.get('del')):
            fails.append('%s: the panel lost one of EDIT / OPEN IN TV / DELETE (%r)' % (tag, b))
        # row 75 step 2: the full chart is the shared Lightweight Charts viewer, which a phone gets too - EXPAND on a laptop,
        # OPEN CANDLES on a phone (the same words as the Webull panel)
        if not o.get('expand'):
            fails.append('%s: the %s chart has no %s button (the full chart)' % (tag, 'phone' if phone else 'laptop', 'OPEN CANDLES' if phone else 'EXPAND'))
        elif phone and 'OPEN CANDLES' not in (o.get('expandTxt') or ''):
            fails.append('%s: the phone chart button reads %r, not OPEN CANDLES' % (tag, o.get('expandTxt')))
        elif not phone and 'EXPAND' not in (o.get('expandTxt') or ''):
            fails.append('%s: the laptop chart button reads %r, not EXPAND' % (tag, o.get('expandTxt')))
        if not o.get('drew'):
            fails.append('%s: the chart in the panel never drew an <svg>' % tag)
        if 'POINTS' not in (o.get('points') or ''):
            fails.append('%s: the POINTS block is missing from the panel (%r)' % (tag, o.get('points')))
        if cfg['theme'] == 'mono':
            hue = o.get('hue') or {}
            if (hue.get('checked') or 0) < 40:
                fails.append('%s: the MONO hue scan read only %s colours - it did not run' % (tag, hue.get('checked')))
            if hue.get('bad'):
                fails.append('%s: the panel carries a hue in MONO: %s' % (tag, '; '.join(hue['bad'])))
        # -- a redraw of the list, a search, a LIST | TABLE switch: the same trade, the typed note still there
        rr = st.get('rerender') or {}
        if not rr.get('hasNotes') or not rr.get('searchBox'):
            fails.append('%s: the redraw test could not find the notes box or the search box (%r)' % (tag, rr))
        else:
            if (rr.get('search') or {}).get('rows') != 1:
                fails.append('%s: searching "aapl" left %s rows in the list, expected the one AAPL trade'
                             % (tag, (rr.get('search') or {}).get('rows')))
            for key, nice, rows_want in (('search', 'after a search redrew the list', 1), ('cleared', 'after the search was cleared', n_trades),
                                         ('toggled', 'after LIST | TABLE was switched', n_trades)):
                s = rr.get(key) or {}
                if not s.get('exists'):
                    fails.append('%s: the trade panel closed %s (it must stay open on its trade)' % (tag, nice))
                    continue
                says(nice, s, cfg['tid'])
                if s.get('rows') != rows_want:
                    fails.append('%s: %s the list shows %s rows, expected %s' % (tag, nice, s.get('rows'), rows_want))
            if (rr.get('search') or {}).get('note') != 'probe panel note':
                fails.append('%s: the half-typed note was lost when the list redrew (box now says %r)' % (tag, (rr.get('search') or {}).get('note')))
        # -- Esc
        e = st.get('esc') or {}
        room('after Esc', e.get('g'))
        if e.get('open'):
            fails.append('%s: Esc did not close the panel' % tag)
        if e.get('sheetId') is not None:
            fails.append('%s: after Esc the board still says trade %r is open' % (tag, e.get('sheetId')))
        ew = [x['d']['notes'] for x in (e.get('writes') or [])]
        if ew != ['probe panel note']:
            fails.append('%s: a note typed in the panel should be saved once, as it closes (notes written: %r)' % (tag, ew))
        # -- tap outside
        ou = st.get('outside') or {}
        if not ou.get('opened'):
            fails.append('%s: the panel did not open a second time' % tag)
        else:
            if not ou.get('settled'):
                fails.append('%s: the panel rect was still moving after 25 reads (%r) - the tap point '
                             'cannot be aimed at a panel that has not finished laying out'
                             % (tag, ou.get('rect')))
            if not ou.get('ptOutside'):
                fails.append('%s: there is no point outside the panel to tap - it is at %r, the step aimed at %r '
                             '(a panel covering the whole screen cannot be dismissed by tapping beside it)'
                             % (tag, ou.get('rect'), ou.get('pt')))
            if ou.get('hit') != 'layer':
                fails.append('%s: the point outside the panel is %r, not the dim layer (aimed at %r, panel at %r)'
                             % (tag, ou.get('hit'), ou.get('pt'), ou.get('rect')))
            if not ou.get('keptOnInside'):
                fails.append('%s: a click inside the panel closed it' % tag)
            if ou.get('open'):
                fails.append('%s: a click or tap outside the panel did not close it' % tag)
            room('after a tap outside', ou.get('g'))
        # -- close button
        bt = st.get('button') or {}
        if not bt.get('btn'):
            fails.append('%s: the panel has no close button' % tag)
        elif bt.get('open'):
            fails.append('%s: the close button did not close the panel' % tag)
        else:
            room('after the close button', bt.get('g'))
        # -- another trade while open
        sw = st.get('switch') or {}
        if not sw.get('exists'):
            fails.append('%s: the panel closed when another trade was opened in it' % tag)
        else:
            says('after switching to another trade', sw, cfg['tid2'])
            if len(sw.get('writes') or []) != 1:
                fails.append('%s: the note typed on the first trade should be saved once when the panel switches to the second '
                             '(writes: %r)' % (tag, sw.get('writes')))
            if sw.get('nodesNow') != 2:
                fails.append('%s: switching trades left %s panel node(s) (one layer and one panel expected)' % (tag, sw.get('nodesNow')))
        # -- DELETE asks first; a no keeps the panel and deletes nothing, a yes deletes, and a trade gone from the list closes it
        dl = st.get('delete') or {}
        if not dl.get('btn'):
            fails.append('%s: the panel has no DELETE button' % tag)
        else:
            d1, d2, d3 = dl.get('declined') or {}, dl.get('accepted') or {}, dl.get('afterSnapshot') or {}
            if d1.get('asked') != 1:
                fails.append('%s: DELETE did not ask first (confirm called %s times)' % (tag, d1.get('asked')))
            if not d1.get('open') or any('delete' in x for x in (d1.get('writes') or [])):
                fails.append('%s: answering no to DELETE closed the panel or deleted the trade (open=%s writes=%r)'
                             % (tag, d1.get('open'), d1.get('writes')))
            if 'trades.delete %s' % cfg['tid'] not in (d2.get('writes') or []):
                fails.append('%s: answering yes to DELETE did not delete %s (writes: %r)' % (tag, cfg['tid'], d2.get('writes')))
            if d3.get('open') or d3.get('sheetId') is not None or (d3.get('g') or {}).get('nodes'):
                fails.append('%s: the panel stayed open on a trade that is gone from the list (open=%s sheetId=%r nodes=%s)'
                             % (tag, d3.get('open'), d3.get('sheetId'), (d3.get('g') or {}).get('nodes')))
        # -- finally closed
        rm = st.get('room') or {}
        room('at the end', rm.get('g'))
        if rm.get('sheetId') is not None:
            fails.append('%s: the board still says trade %r is open after the panel was closed' % (tag, rm.get('sheetId')))
        # -- the reader's own scroll position, across a re-render (owner 2026-10-27)
        sk = st.get('scrollkeep') or {}
        # the page must be able to reach 800 at all (a shorter toolbar, 11-16, left it 17 px short)
        if (sk.get('height') or 0) > 1200 and (sk.get('before') or 0) > 350 and (sk.get('maxY') is None or sk['maxY'] >= 804):
            if abs((sk.get('moved') or 0) - 800) > 4:
                fails.append('%s: a re-render pulled the page back from where the reader had just scrolled it '
                             '(wanted 800, got %r) - this is the dead-wheel report'
                             % (tag, sk.get('moved')))
            if abs((sk.get('kept') or 0) - 400) > 4:
                fails.append('%s: a re-render lost the reader position although nothing moved under it '
                             '(wanted 400, got %r)' % (tag, sk.get('kept')))
        if phone:
            for key in ('open', 'esc', 'room'):
                gg = (st.get(key) or {}).get('g') or {}
                if (gg.get('sw') or 0) > (gg.get('cw') or 0) + 1:
                    fails.append('%s: the page scrolls sideways on a phone (step %s: %s > %s)' % (tag, key, gg.get('sw'), gg.get('cw')))
    return fails, unfinished


def _judge_widths(wd, data_obj):
    """LEDGER unify step 8 follow-up: the PAGE never scrolls sideways at any width from a phone to a laptop. The LIST, the SIMPLE table
    and the FULL table are each seeded once and the window is resized through WIDTH_SET, the board drawn again at every width. The LIST
    rows drop their lowest-priority cells (POINTS, then STRATEGY, then the board's end slot) as the window narrows instead of growing
    wider than the screen; the SIMPLE table fits its box; the FULL table may scroll inside its own box, never the page."""
    fails, unfinished = [], []
    runs = (wd or {}).get('widths') or {}
    n_trades = len(data_obj['trades'])
    core = ['time', 'sym', 'side', 'pnl', 'chart']
    everything = ['time', 'sym', 'side', 'size', 'pnl', 'pts', 'strat', 'chart', 'slot']
    for nm, cfg, widths in WIDTH_RUNS:
        tag = 'width sweep %s' % nm
        r = runs.get(nm)
        if r is None:
            unfinished.append('%s: never ran' % tag)
            continue
        if r.get('threw'):
            fails.append('%s: the probe itself threw -- %s' % (tag, _first(r['threw'])))
            continue
        if r.get('seed') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('seed'))))
            continue
        _errs(tag + ' (render)', r.get('seedErr') or {}, fails)
        want_mode = 'list' if cfg['view'] == 'feed' else 'table'
        bp = r.get('bp') or {}
        if bp.get('err'):
            fails.append('%s: the breakpoint scan threw -- %s' % (tag, _first(bp['err'])))
        elif not bp.get('n'):
            fails.append('%s: the breakpoint scan saw no media rule of the board (the scan has gone blind)' % tag)
        elif bp.get('bad'):
            fails.append('%s: the board has media rules at widths outside the house set %s: %s'
                         % (tag, HOUSE_WIDTHS, '; '.join(sorted(set(bp['bad']))[:4])))
        hidden_wider = set()            # the optional list cells already gone at the next wider width
        for px in sorted(widths, reverse=True):
            t = '%s at %d px' % (tag, px)
            s = (r.get('widths') or {}).get(str(px))
            if s is None:
                unfinished.append('%s: never ran' % t)
                continue
            _errs(t, s, fails)
            if px in (1400, 1900) and s.get('scrollBoxes'):
                fails.append('%s: a scroll box with its own scrollbar sits in the ledger top block / accounts (%s) - owner 11-17: none' % (t, ', '.join(s['scrollBoxes'][:3])))
            if px >= FRAME_SIDE_FROM and s.get('calOverlap'):
                fails.append('%s: %s calendar day cells overlap (of %s) - the month is too compressed' % (t, s['calOverlap'], s.get('calCells')))
            aa = s.get('acctAfter')
            if px >= SIDE_LOCK_FROM and aa and aa.get('y', 0) >= 1500 and not (aa['t'] >= 0 and aa['t'] < aa['vh']):
                fails.append('%s: after scrolling %s px the accounts sidebar is out of view (top %s, window %s) - it must stay locked in place' % (t, aa.get('y'), aa.get('t'), aa.get('vh')))
            if s.get('threw'):
                fails.append('%s: %s' % (t, _first(s['threw'])))
                continue
            if s.get('innerW') != px:
                unfinished.append('%s: the window is %spx wide, not %spx' % (t, s.get('innerW'), px))
                continue
            # 1. the PAGE never scrolls sideways, whatever the view
            sw, cw = s.get('scrollW') or 0, s.get('clientW') or 0
            if sw > cw + 1 or sw > px + 1:
                fails.append('%s: the page scrolls sideways (scrollWidth %s > the %s px window; sticking out: %s)'
                             % (t, sw, min(cw, px) if cw else px, ', '.join(s.get('wide') or []) or '?'))
            ks = [e['k'] for e in (s.get('sec') or [])]
            # the owner's acceptance test at 1690 px: the OPEN calendar panel ends above y=1000 from the top of the board
            if px == CAL_FOLD_W:
                _cal = ([e for e in (s.get('sec') or []) if e.get('k') == 'cal'] or [None])[0]
                if not _cal:
                    fails.append('%s: no calendar section to measure the fold test on' % t)
                else:
                    _bot = (_cal.get('top') or 0) + (_cal.get('h') or 0)
                    print('    [cal fold] %s: the calendar section runs %s-%s px from the top of the board (limit %s)'
                          % (t, _cal.get('top'), _bot, CAL_FOLD_MAX))
                    if (_cal.get('h') or 0) < 120:
                        fails.append('%s: the calendar is not open, so the fold test measures nothing (height %spx)' % (t, _cal.get('h')))
                    elif _bot > CAL_FOLD_MAX:
                        fails.append('%s: the open calendar ends %spx from the top of the board, past the %spx fold the owner reads at '
                                     '1690x1263' % (t, _bot, CAL_FOLD_MAX))
            if ks != SECTION_ORDER_DOM:
                fails.append('%s: the page sections run %r, expected %r at every width' % (t, ks, SECTION_ORDER_DOM))
            else:
                ok, tp = _stacked(s['sec'], px)
                if not ok:
                    fails.append('%s: the page sections are not stacked top to bottom in the fixed order (tops %r)' % (t, tp))
            _judge_frame(t, s.get('fr'), px, fails)
            _judge_paste_row(t, s.get('paste'), fails, px <= 600)
            if not s.get('frame') or s.get('mode') != want_mode:
                fails.append('%s: the trade list frame is %s, expected one in %s mode (it says %r)'
                             % (t, 'missing' if not s.get('frame') else 'on the page', want_mode, s.get('mode')))
                continue
            if s.get('rows') != n_trades:
                fails.append('%s: the %s shows %s rows, expected one per seeded trade (%d)' % (t, want_mode, s.get('rows'), n_trades))
            if want_mode == 'list':
                cells = [c for c in (s.get('cells') or '').split(',') if c]
                if s.get('cellsVary'):
                    fails.append('%s: the rows of the list do not all show the same cells' % t)
                lost = [c for c in core + (['size'] if px > 600 else []) if c not in cells]
                if lost:
                    fails.append('%s: a list row lost %s (TIME, SYMBOL, SIDE, NET and the chart icon always stay, SIZE too above 600 px; '
                                 'it shows %s)' % (t, ', '.join(lost).upper(), ', '.join(cells) or 'nothing'))
                if px <= 600 and sorted(cells) != sorted(core):
                    fails.append('%s: a phone row keeps %s, expected the five cells %s' % (t, ', '.join(cells) or 'nothing', ', '.join(core)))
                hidden = [c for c in LIST_HIDE_ORDER if c not in cells]
                if hidden != LIST_HIDE_ORDER[:len(hidden)]:
                    fails.append('%s: the list row hides %s while it still shows %s (the lowest-priority cells go first: %s)'
                                 % (t, ', '.join(hidden), ', '.join(c for c in LIST_HIDE_ORDER if c in cells), ', then '.join(LIST_HIDE_ORDER)))
                if not hidden_wider <= set(hidden):
                    fails.append('%s: %s were hidden at a wider window and are back here (a hidden cell stays hidden as the window narrows)'
                                 % (t, ', '.join(sorted(hidden_wider - set(hidden)))))
                hidden_wider = set(hidden)
                if px >= 1000 and [c for c in everything if c not in cells]:
                    fails.append('%s: a wide window hides %s from the list row (nothing goes from 1000 px up)'
                                 % (t, ', '.join(c for c in everything if c not in cells)))
                if s.get('rowOver'):
                    fails.append('%s: %s list row(s) are wider than the frame (their cells overflow it)' % (t, s.get('rowOver')))
                if s.get('lastOver'):
                    fails.append('%s: the last cell of %s list row(s) ends outside the frame' % (t, s.get('lastOver')))
            else:
                box = s.get('box')
                if not box:
                    fails.append('%s: the table has no scroll box (.lg-tl-wrap)' % t)
                elif cfg['ledger'] == 'simple' and (box.get('sw') or 0) > (box.get('cw') or 0) + 1:
                    fails.append('%s: the SIMPLE table scrolls sideways inside its box (scrollWidth %s > clientWidth %s)'
                                 % (t, box.get('sw'), box.get('cw')))
    return fails, unfinished


def _judge_paste_row(tag, p, fails, phone):
    """The PASTE row (owner 2026-10-10), read before any click: ONE snapshot-link box, in the trade list frame and in no fold, drawn at least
    PASTE_MIN_W px wide, enabled and not covered, right under the list toolbar, above the first day header and the first trade row, inside the window
    and one slim line; on a laptop the muted line beside it says where the next link goes."""
    p = p or {}
    if p.get('err'):
        fails.append('%s: reading the PASTE row threw -- %s' % (tag, _first(p['err'])))
        return
    if p.get('n'):
        fails.append('%s: the chart link box (#hm-paste-chart) is back in the trade list controls (%s found) - the owner removed it 2026-11-17' % (tag, p.get('n')))
    return
    if not p.get('inFrame') or p.get('inFold'):
        fails.append('%s: the PASTE box is not on show at the top of the trade list (inside the list frame: %s, inside a fold: %s)'
                     % (tag, p.get('inFrame'), p.get('inFold')))
    if not p.get('shown') or (p.get('w') or 0) < PASTE_MIN_W or p.get('hit') is not True:
        fails.append('%s: the PASTE box is not visible without a click (drawn %sx%s px, at least %d px wide wanted; on top where it is drawn: %s)'
                     % (tag, p.get('w'), p.get('h'), PASTE_MIN_W, p.get('hit')))
    if not p.get('enabled'):
        fails.append('%s: the PASTE box is not an editable text box' % tag)
    bb = p.get('belowBar')
    if bb is None or bb < -1 or bb > PASTE_BELOW_BAR_MAX:
        fails.append('%s: the PASTE box is %s px below the trade list toolbar, expected right under it (0 to %d px)' % (tag, bb, PASTE_BELOW_BAR_MAX))
    ar, ad = p.get('aboveRow'), p.get('aboveDay')
    if ar is None or ar < 0:
        fails.append('%s: the PASTE box does not sit above the first trade row of the list (%s px between them)' % (tag, ar))
    if ad is not None and ad < 0:
        fails.append('%s: the PASTE box does not sit above the first day header of the list (%s px between them)' % (tag, ad))
    if (p.get('right') or 0) > (p.get('cw') or 0) + 1 or (p.get('left') or 0) < 0:
        fails.append('%s: the PASTE box sticks out of the window (left %s, right %s, window %s px)' % (tag, p.get('left'), p.get('right'), p.get('cw')))
    if not p.get('rowH') or p['rowH'] > 40:
        fails.append('%s: the PASTE row is %s px tall - it must be one slim line' % (tag, p.get('rowH')))
    if not phone and not re.search(r'next link goes on \S+', p.get('next') or ''):
        fails.append('%s: the PASTE box hint reads %r, expected where the next link goes' % (tag, p.get('next')))


def _judge_kit(wd):
    """SIMPLE's SETUP . TF . CHART group (owner 2026-10-10), read in the width page load at KIT_WIDTHS."""
    fails, unfinished = [], []
    r = (wd or {}).get('kit')
    if r is None:
        return fails, ['SETUP . TF . CHART run: never ran']
    if r.get('threw'):
        return ['SETUP . TF . CHART run: the probe itself threw -- %s' % _first(r['threw'])], unfinished
    if r.get('seed') != 'OK':
        return ['SETUP . TF . CHART run: renderApp threw -- %s' % _first(r.get('seed'))], unfinished
    _errs('SETUP . TF . CHART run (render)', r.get('seedErr') or {}, fails)
    for px in KIT_WIDTHS:
        t = 'SIMPLE SETUP . TF . CHART at %d px' % px
        s = (r.get('widths') or {}).get(str(px))
        if s is None:
            unfinished.append('%s: never ran' % t)
            continue
        _errs(t, s, fails)
        if s.get('threw'):
            fails.append('%s: %s' % (t, _first(s['threw'])))
            continue
        if s.get('innerW') != px:
            unfinished.append('%s: the window is %spx wide, not %spx' % (t, s.get('innerW'), px))
            continue
        sw = s.get('scrollW') or 0
        if sw > px or sw > (s.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways (scrollWidth %s > the %s px window)' % (t, sw, px))
        bx = s.get('box')
        if not bx or bx['sw'] > bx['cw'] + 1:
            fails.append('%s: the SIMPLE table scrolls sideways inside its box (%r)' % (t, bx))
        if not s.get('kit'):
            fails.append('%s: the row of %s has no SETUP . TF . CHART cell' % (t, KIT_TID))
            continue
        parts = [('the SETUP select', 'setup'), ('the TF button', 'tf'), ('the chart link box', 'chart')]
        miss = [n for n, k in parts if not (s.get(k) or {}).get('shown')]
        if miss:
            fails.append('%s: %s missing or not visible in the group' % (t, ', '.join(miss)))
            continue
        outb = [n for n, k in parts if s[k].get('inBox') is False]
        if outb:
            fails.append('%s: %s sticks out of the table box' % (t, ', '.join(outb)))
        if px >= 768:
            a, b_, c = s['setup'], s['tf'], s['chart']
            mids = [(x['t'] + x['b']) / 2.0 for x in (a, b_, c)]
            if max(mids) - min(mids) > 6 or not (a['r'] <= b_['l'] + 1 and b_['r'] <= c['l'] + 1):
                fails.append('%s: SETUP, TF and the chart link box are not side by side on one line (setup %r, tf %r, chart %r)' % (t, a, b_, c))
        if (s['chart'].get('w') or 0) < 100 or not s.get('chartEditable') or s.get('chartPh') != 'paste link':
            fails.append('%s: the chart link box is %s px wide, editable=%s, placeholder %r (expected an editable box reading "paste link", 100+ px)'
                         % (t, s['chart'].get('w'), s.get('chartEditable'), s.get('chartPh')))
        if not s.get('tfPop') or s.get('tfPanel'):
            fails.append('%s: a click on the TF button did not open its picker (picker=%s, trade panel opened=%s)' % (t, s.get('tfPop'), s.get('tfPanel')))
        want = KIT_URL + str(px) + '/'
        if not [x for x in s.get('pasteData') or [] if x.get('id') == KIT_TID and (x.get('d') or {}).get('chartUrl') == want]:
            fails.append('%s: a paste into the chart link box did not save the link on %s at once, with no Enter (writes: %r)' % (t, KIT_TID, s.get('pasteData')))
        elif 'saved' not in (s.get('tick') or '') or not s.get('tickShown'):
            fails.append('%s: the link saved but no saved tick shows on the row (%r)' % (t, s.get('tick')))
        if s.get('badWrites'):
            fails.append('%s: a paste of something that is not a link was saved: %r' % (t, s['badWrites']))
        if s.get('badMsg') != NOT_A_LINK_MSG:
            fails.append('%s: a paste of something that is not a link says %r, expected the PASTE box message %r' % (t, s.get('badMsg'), NOT_A_LINK_MSG))
    return fails, unfinished


def _removed_lint(root, alt_index):
    """Static lint (tools/ledger_removed.py): nothing the LEDGER clean-up removed (LEDGER_OLDBOARDS, the previous sheet / table / feed
    builders and their classes and hooks) is back in the file being gated. [] when clean."""
    sys.path.insert(0, os.path.join(root, 'tools'))
    try:
        import ledger_removed
    finally:
        sys.path.pop(0)
    probs = ledger_removed.lint_file(alt_index or os.path.join(root, 'index.html'), ['shared', 'real'])
    # owner 11-17: DAILY is the chart a fresh visit opens on
    src = io.open(alt_index or os.path.join(root, 'index.html'), encoding='utf-8').read()
    if not re.search(r"let homeRange='[^']*',homeChartMode='daily'", src):
        probs = list(probs) + ["the REAL chart does not open on DAILY by default (homeChartMode is not 'daily')"]
    return probs


def _judge_flag(flag, main, data_obj):
    """?oldboards=1 no longer changes anything: the page behind it is the NEW board - the shared frame, the page sections in the fixed order,
    the same markup digest as the plain page draws for the same case, none of the removed previous board's markers - and LEDGER_OLDBOARDS
    is not a name in the page any more."""
    fails, unfinished = [], []
    cases = (flag or {}).get('cases') or {}
    plain = (main or {}).get('cases') or {}
    n_trades = len(data_obj['trades'])
    for nm, cfg in FLAG_CASES:
        r = cases.get(nm)
        tag = '?oldboards=1 %s' % nm
        if r is None:
            unfinished.append('%s: never ran' % tag)
            continue
        before = len(fails)
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('call'))))
        _errs(tag, r, fails)
        if len(fails) > before:
            continue
        if r.get('flagConst') != 'undefined':
            fails.append('%s: LEDGER_OLDBOARDS is still a name in the page (typeof %s)' % (tag, r.get('flagConst')))
        if r.get('frameN') != 1 or not r.get('frame'):
            fails.append('%s: the shared trade list frame is not drawn behind ?oldboards=1 (frames %s)' % (tag, r.get('frameN')))
        if r.get('oldMarks'):
            fails.append('%s: markers of the removed previous board are in the page: %s' % (tag, ', '.join(r['oldMarks'])))
        keys = [s.get('k') for s in (r.get('sec') or [])]
        if keys != SECTION_ORDER_DOM:
            fails.append('%s: the page sections are %s, expected %s' % (tag, ','.join(map(str, keys)), ','.join(SECTION_ORDER_DOM)))
        want_mode = 'table' if cfg['view'] == 'table' else 'list'
        if r.get('mode') != want_mode or r.get('frameRows') != n_trades:
            fails.append('%s: the frame is in %r mode with %s rows, expected %s with %d'
                         % (tag, r.get('mode'), r.get('frameRows'), want_mode, n_trades))
        want_kind = cfg['ledger'] if cfg['view'] == 'table' else 'feed'
        if r.get('ledgerKind') != want_kind or r.get('ledgerRows') != n_trades:
            fails.append('%s: the ledger is %r with %s rows, expected %s with %d'
                         % (tag, r.get('ledgerKind'), r.get('ledgerRows'), want_kind.upper(), n_trades))
        if cfg['vp'] == 'phone' and (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways on a phone' % tag)
        base = plain.get(FLAG_PLAIN[nm])
        if base is None:
            unfinished.append('%s: the plain case %s never ran' % (tag, FLAG_PLAIN[nm]))
        elif not r.get('boardDigest') or r.get('boardDigest') != base.get('boardDigest'):
            fails.append('%s: the board behind ?oldboards=1 is not the plain page (markup digest %s, plain %s)'
                         % (tag, r.get('boardDigest'), base.get('boardDigest')))
    return fails, unfinished


def _first(s, n=300):
    return (s or '').strip().splitlines()[0][:n] if (s or '').strip() else ''


def _errs(tag, r, fails):
    for e in r.get('errors') or []:
        fails.append('%s: console.error -- %s' % (tag, _first(e)))
    for e in r.get('uncaught') or []:
        fails.append('%s: uncaught -- %s' % (tag, _first(e)))
    for e in r.get('loadErr') or []:
        fails.append('%s: window._loadError fired -- %s' % (tag, _first(e)))
    if r.get('overlay'):
        fails.append('%s: the LOAD ERROR overlay is on the page' % tag)


def _stacked(sec, px):
    """The section tops. Under FRAME_SIDE_FROM px: shown top to bottom in SECTION_ORDER (CSS order; the range pills ride inside the chart).
    From FRAME_SIDE_FROM px: the LEFT sidebar (hero, status, tiles, accounts) stacks top to bottom, and so does the main column apart from the
    calendar, which sits beside the chart (owner 11-17)."""
    by = {s['k']: s['top'] for s in sec}
    if px < FRAME_SIDE_FROM:
        groups = [[k for k in SECTION_ORDER if k != 'pills']]
    else:
        groups = [list(SIDE_KEYS), [k for k in SECTION_ORDER if k not in SIDE_KEYS and k not in ('pills', 'cal')]]
    ok, tp = True, []
    for g in groups:
        tops = [by[k] for k in g if k in by]
        tp.append(tops)
        ok = ok and all(y > x for x, y in zip(tops, tops[1:]))
    return ok, tp


def _judge_frame(tag, fr, px, fails):
    """LEDGER step 12: the shared page frame on REAL at a window of px (the case's viewport or a width of the sweep)."""
    if not fr or fr.get('err'):
        fails.append('%s: could not read the page frame -- %s' % (tag, _first((fr or {}).get('err') or 'no readout')))
        return
    if fr.get('n') != 1 or not fr.get('hm'):
        fails.append('%s: the page draws %s page frames ([data-lgframe]), expected exactly one, REAL\'s (hm)' % (tag, fr.get('n')))
        return
    if fr.get('maxW') != FRAME_MAX_W:
        fails.append('%s: the page frame is %s wide at most, expected %s (the shared width, WEBULL\'s column)' % (tag, fr.get('maxW'), FRAME_MAX_W))
    if abs((fr.get('gapL') or 0) - (fr.get('gapR') or 0)) > 2:
        fails.append('%s: the page frame is not centred (%spx on the left, %spx on the right)' % (tag, fr.get('gapL'), fr.get('gapR')))
    for k in ('top', 'side', 'rest'):
        if not fr.get(k):
            fails.append('%s: the page frame has no %s part ([data-lgframe-%s])' % (tag, k, k))
            return
    if not (fr.get('heroInTop') or fr.get('heroInSide')) or not fr.get('listInRest'):
        fails.append('%s: the hero is not in the top block (%s) or the trade list not under it (%s)' % (tag, fr.get('heroInTop'), fr.get('listInRest')))
    _judge_controls(tag, fr.get('ctl'), px, fails)
    if not fr.get('acctInSide'):
        fails.append('%s: the accounts list is not in the frame\'s list panel ([data-lgframe-side]) - it is no longer the right-hand panel / the '
                     'slot under the calendar' % tag)
    acct, top, lst, side = fr.get('acct') or {}, fr['top'], fr.get('list') or {}, fr['side']
    if px >= FRAME_SIDE_FROM:
        if not fr.get('grid'):
            fails.append('%s: at %d px the frame is one column - from %d px the accounts list is a right-hand panel' % (tag, px, FRAME_SIDE_FROM))
        elif acct:
            if acct.get('r', 0) > top['l'] - 16:
                fails.append('%s: the accounts panel ends at %spx, not to the LEFT of the main column (which starts at %spx)' % (tag, acct.get('r'), top['l']))
            kp = fr.get('kpi') or top   # board 198: the row of four tiles is the top of the main column
            if abs((side.get('t') or 0) - (kp.get('t') or 0)) > 2:
                fails.append('%s: the accounts panel starts %spx down, the row of tiles %spx - they must start level' % (tag, side.get('t'), kp.get('t')))
            # board 463: beside the accounts when the table fits there, else the full width under both; the short list always fits
            if lst:
                main, full, need = top['r'] - top['l'], top['r'] - side['l'], fr.get('tblMin')
                fits = need is None or need <= main - 2
                want, frm = (main, top['l']) if fits else (full, side['l'])
                if abs(lst.get('w', 0) - want) > 2 or abs(lst.get('l', 0) - frm) > 2:
                    fails.append('%s: the trade list is %spx wide from %spx - its table needs %spx, so it must be %s: %spx from %spx'
                                 % (tag, lst.get('w'), lst.get('l'), need, 'beside the accounts' if fits else 'the full width under both', want, frm))
    else:
        if fr.get('grid'):
            fails.append('%s: at %d px the frame still has two columns - under %d px the accounts list sits under the calendar' % (tag, px, FRAME_SIDE_FROM))
        elif acct and top and acct.get('h', 0) > 0 and (acct.get('t', 0) < (fr.get('cal') or top)['b'] - 1 or (lst and lst.get('t', 0) < acct.get('b', 0) - 1)):
            fails.append('%s: under %d px the accounts list is not between the calendar (ends at %spx) and the trade list (%spx); it '
                         'runs %s-%spx' % (tag, FRAME_SIDE_FROM, (fr.get('cal') or top)['b'], lst.get('t'), acct.get('t'), acct.get('b')))


def _judge_controls(tag, c, px, fails):
    """REAL's trade list controls (owner 2026-10-11: "list/table, simple/full all in different spots... make it make sense"), at a window of px:
    row 1 = the count and ONE view group - LIST | TABLE with SIMPLE | FULL beside it on the TABLE (never on the LIST) or BY TRADE | BY DAY on the
    LIST, all on one line; row 2 = every filter (search, the five chips, FUTURES STOCKS; nothing of it anywhere else), one line from
    CTL_ONE_LINE_FROM px; row 3 = NEW TRADE (on show), the CHART LINK box and the tools; the rows top to bottom and not overlapping."""
    if not c:
        fails.append('%s: REAL\'s trade list controls could not be read (no trade list frame)' % tag)
        return
    tbl = c.get('mode') == 'table'
    sub = 'SIMPLE | FULL' if tbl else 'BY TRADE | BY DAY'
    if not c.get('count'):
        fails.append('%s: row 1 of the trade list controls has no trade count' % tag)
    want = (2, 0) if tbl else (0, 2)
    if c.get('lv') != 2 or (c.get('ledger'), c.get('feed')) != want:
        fails.append('%s: the %s shows %s LIST | TABLE, %s SIMPLE | FULL and %s BY TRADE | BY DAY buttons, expected 2, %d and %d '
                     '(SIMPLE | FULL only applies to the TABLE)' % (tag, 'TABLE' if tbl else 'LIST', c.get('lv'), c.get('ledger'), c.get('feed'),
                                                                     want[0], want[1]))
    elif not c.get('inGroup'):
        fails.append('%s: LIST | TABLE and %s are not in ONE view group in row 1 ([data-lgviews="hm"]) - the view switches are split apart again'
                     % (tag, sub))
    elif c.get('viewSpread') is None or c['viewSpread'] > CTL_LINE_TOL:
        fails.append('%s: LIST | TABLE and %s are not side by side on one line (their centres are %s px apart, %d at most)'
                     % (tag, sub, c.get('viewSpread'), CTL_LINE_TOL))
    if c.get('chips') != FILTER_CHIPS or not c.get('search'):
        fails.append('%s: row 2 of the controls holds the search box: %s and the chips %r, expected the search box and %s - every filter in one row'
                     % (tag, c.get('search'), c.get('chips'), FILTER_CHIPS))
    if c.get('strayChips'):
        fails.append('%s: %s filter chip(s) sit outside the filter row, so the filters are in more than one spot' % (tag, c.get('strayChips')))
    if px >= CTL_ONE_LINE_FROM and (c.get('filtSpread') is None or c['filtSpread'] > CTL_LINE_TOL):
        fails.append('%s: at %d px the filters (search, chips, FUTURES STOCKS) do not share one line (their centres are %s px apart, %d at most)'
                     % (tag, px, c.get('filtSpread'), CTL_LINE_TOL))
    if c.get('add') is None:
        fails.append('%s: there is no action group (NEW TRADE and the tools, owner 11-18: on the views line) in the trade list' % tag)
    elif c['add']:
        fails.append('%s: the action group on the views line lost %s' % (tag, ', '.join(c['add'])))
    if not c.get('ntShown'):
        fails.append('%s: NEW TRADE is not on show without a click' % tag)
    tops, bots = c.get('tops') or [], c.get('bots') or []
    _one = px >= 1500
    if len(tops) != 3 or len(bots) != 3 or None in tops or None in bots or not (abs(tops[0] - tops[1]) <= CTL_LINE_TOL * 4 and ((abs(tops[2] - tops[0]) <= CTL_LINE_TOL * 4) if _one else (tops[2] >= tops[0] - CTL_LINE_TOL * 4))):
        fails.append('%s: the controls (owner 11-17: ONE line from 1500 px - filters, views, NEW TRADE, MORE; below that the add row sits under) are not in place (view %s-%s, filters %s-%s, add %s-%s px)'
                     % (tag, (tops + [None] * 3)[0], (bots + [None] * 3)[0], (tops + [None] * 3)[1], (bots + [None] * 3)[1],
                        (tops + [None] * 3)[2], (bots + [None] * 3)[2]))


def _judge_frame_parts(nm, cfg, fr, fc, fails):
    """LEDGER step 12 on one case: the status line under the hero, the chart foot, the Filters row, REAL's slot row."""
    if not fr or fr.get('err') or not fr.get('hm'):
        return
    st = fr.get('status')
    if not st:
        fails.append('%s: there is no status line ([data-lgstatus="hm"]) on REAL' % nm)
    else:
        if st.get('sec') != 'status':
            fails.append('%s: the status line is not a page section of its own (data-hmsec=%r)' % (nm, st.get('sec')))
        if (st.get('lineH') or 0) > 40:
            fails.append('%s: the status line is %spx tall - it is ONE line (two at most on a phone)' % (nm, st.get('lineH')))
        ln = st.get('line') or ''
        if not re.search(r'Webull (\d+[smh]|--|now)', ln) or 'reconciled w/ Webull' not in ln:   # LEDGER UI r2 step 1: 'NT 3m . Webull 2m', no 'synced' word
            fails.append('%s: the status line reads %r - it must carry the broker syncs and the Webull reconcile check' % (nm, ln))
    if cfg.get('today'):
        # LEDGER improvement 5: a case with trades closed today may carry tilt chips in the slot ([data-hmtilt]) and nothing else
        if fr.get('heroChipsRest'):
            fails.append('%s: the hero chip slot holds %r besides the tilt chips - only [data-hmtilt] chips may sit in it' % (nm, fr.get('heroChipsRest')))
    elif fr.get('heroChips'):
        fails.append('%s: the hero chip slot still reads %r - the sync / reconcile checks are in the status line now' % (nm, fr.get('heroChips')))
    ft = fr.get('foot')
    if not ft:
        fails.append('%s: there is no controls column (.lgc-col) with the chart' % nm)
    else:
        if not (ft.get('eq') and ft.get('pnl')):
            fails.append("%s: the EQUITY | P&L switch is not on the chart's control row (equity %s, P&L %s)" % (nm, ft.get('eq'), ft.get('pnl')))
        # redesign step 2 put the range pills, the EQUITY | P&L switch and the caption on ONE control row under the chart. On a phone that row
        # wraps, so the foot sits a line lower than the pills - still inside the chart section, still the chart's own row (CHART_FOOT_GAP_MAX).
        _gap_max = 24 if cfg['vp'] == 'phone' else 20
        if not ft.get('inChartSec') or ft.get('gap') is None or ft.get('gap') < -1 or ft.get('gap') > _gap_max:
            fails.append('%s: the controls column is not directly beside the chart, above it on a phone (gap %spx, limit %spx, inside the chart section: %s)'
                         % (nm, ft.get('gap'), _gap_max, ft.get('inChartSec')))
        if cfg['vp'] != 'phone' and not ft.get('cap'):
            fails.append('%s: the VIEW drop-down does not say what the chart draws (hover)' % nm)
    if fr.get('toggles') != 1:
        fails.append('%s: the page draws %s EQUITY | P&L switches, expected the one in the chart foot' % (nm, fr.get('toggles')))
    # LEDGER UI r2 step 7: the accounts panel has NO Filters row (one account list, nothing to filter) - it must stay gone
    fl = fr.get('filters')
    if fl:
        fails.append('%s: the accounts panel draws a Filters row ([data-lgfilters="hm"]) again - LEDGER UI r2 step 7 removed it' % nm)
    if isinstance(fc, dict) and fc.get('err'):
        fails.append('%s: the Filters probe threw -- %s' % (nm, _first(fc.get('err'))))
    elif fc is not None:
        fails.append('%s: a Filters button ([data-lgfilt="hm"]) is back on the accounts panel (%r)' % (nm, fc))


def _judge_step11(nm, cfg, r, fails, n_missed):
    """LEDGER unify step 11 on one case: the fixed order, the own folds (closed, one-line summary, open on a click, content), the breakpoints
    and MONO."""
    sec = r.get('sec') or []
    ks = [s['k'] for s in sec]
    px = r.get('innerW') or VIEWPORTS[cfg['vp']][0]
    _judge_frame(nm, r.get('fr'), px, fails)
    _judge_frame_parts(nm, cfg, r.get('fr'), r.get('filtClick'), fails)
    if ks != SECTION_ORDER_DOM:
        fails.append('%s: the page sections run %r, expected the fixed order %r' % (nm, ks, SECTION_ORDER_DOM))
    else:
        ok, tp = _stacked(sec, px)
        if not ok:
            fails.append('%s: the page sections are not stacked top to bottom in the fixed order (tops %r)' % (nm, tp))
        if any((s['h'] or 0) <= 0 for s in sec):
            fails.append('%s: a page section is drawn with no height: %s' % (nm, ', '.join(s['k'] for s in sec if (s['h'] or 0) <= 0)))
    if not r.get('secInWrap'):
        fails.append('%s: a page section sits outside the board (.hm-wrap)' % nm)
    fc = r.get('foldsClosed') or []
    if [f['k'] for f in fc] != OWN_FOLDS:
        fails.append('%s: the own folds read %r, expected %r' % (nm, [f['k'] for f in fc], OWN_FOLDS))
    want_sum = {'missed': (r'^%d setups not taken' % n_missed) if cfg['missed'] else r'^none filed yet$',
                'deps': '^%d events? \u00b7 net %s$' % (len(LEDGER_EVENTS), re.escape(_signed(ledger_net()))),
                'ai': r'^last %d trades \u00b7 %d%% won \u00b7 profit factor ' % AI_SUMMARY[bool(cfg.get('today'))],
                'journal': r'^1 entry \u00b7 newest 2026-09-30$'}
    for f in fc:
        k = f['k']
        if f.get('exp') != 'false' or f.get('body'):
            fails.append('%s: the %s fold is not closed to start with (aria-expanded=%r, body in the page: %s)' % (nm, k, f.get('exp'), f.get('body')))
        sm = (f.get('sum') or '').strip()
        if not sm:
            fails.append('%s: the %s fold has no summary line' % (nm, k))
            continue
        if re.search(r'undefined|NaN|\[object|[<>]|&[a-z#0-9]+;', sm):
            fails.append('%s: the %s fold summary has stray markup or a bad value: %r' % (nm, k, sm))
        if (f.get('sumH') or 0) > 20 or (f.get('h') or 0) > 40:
            fails.append('%s: the %s fold header is %spx tall (summary %spx) - the summary must stay on one line' % (nm, k, f.get('h'), f.get('sumH')))
        if k in want_sum and not re.search(want_sum[k], sm):
            fails.append('%s: the %s fold summary reads %r, expected it to match %r' % (nm, k, sm, want_sum[k]))
    fo = r.get('foldOpen') or {}
    for k in OWN_FOLDS:
        o = fo.get(k) or {}
        if not o.get('btn'):
            fails.append('%s: the %s fold has no header button to click' % (nm, k))
            continue
        if o.get('exp') != 'true' or not o.get('body'):
            fails.append('%s: a click on the %s fold did not open it (aria-expanded=%r, body=%s)' % (nm, k, o.get('exp'), o.get('body')))
            continue
        if not o.get('len'):
            fails.append('%s: the %s fold opened with nothing in it' % (nm, k))
        if o.get('back') != 'false' or not o.get('bodyGone'):
            fails.append('%s: a second click on the %s fold did not close it again (aria-expanded=%r, body gone: %s)' % (nm, k, o.get('back'), o.get('bodyGone')))
    o = fo.get('missed') or {}
    if o.get('body') and not o.get('add'):
        fails.append('%s: the SHOULD HAVE TRADED fold lost its + ADD button' % nm)
    o = fo.get('deps') or {}
    if o.get('body') and (not o.get('strip') or o.get('chips') != len(LEDGER_EVENTS)):
        fails.append('%s: the DEPOSITS fold shows %s deposit chips (strip=%s), expected the %d events' % (nm, o.get('chips'), o.get('strip'), len(LEDGER_EVENTS)))
    elif o.get('body'):
        # a deposit is a +$ chip and a withdrawal a negative one (-$250.00), each under its own date
        want_chips = sorted(([ev['date'], ('+' if ev['amount'] > 0 else '-') + '$' + format(abs(ev['amount']), '.2f')] for ev in LEDGER_EVENTS), key=repr)
        if sorted(o.get('chipList') or [], key=repr) != want_chips:
            fails.append('%s: the DEPOSITS fold chips read %r, expected %r (a withdrawal is a negative chip)' % (nm, o.get('chipList'), want_chips))
    o = fo.get('ai') or {}
    if o.get('body') and (not o.get('out') or not o.get('text') or not o.get('refresh')):
        fails.append('%s: the AI ASSESSMENT fold opened without its read or its REFRESH button (%r)' % (nm, o))
    o = fo.get('journal') or {}
    if o.get('body') and (not o.get('form') or o.get('entries') != 1 or not o.get('save')):
        fails.append('%s: the JOURNAL fold opened without its form or its entry (%r)' % (nm, o))
    bp = r.get('bp') or {}
    if bp.get('err'):
        fails.append('%s: the breakpoint scan threw -- %s' % (nm, _first(bp['err'])))
    elif not bp.get('n'):
        fails.append('%s: the breakpoint scan saw no media rule of the board (the scan has gone blind)' % nm)
    elif bp.get('bad'):
        fails.append('%s: the board has media rules at widths outside the house set %s: %s'
                     % (nm, HOUSE_WIDTHS, '; '.join(sorted(set(bp['bad']))[:4])))
    if cfg['theme'] == 'mono':
        hu = r.get('hue') or {}
        if not hu.get('checked'):
            fails.append('%s: the MONO colour scan looked at nothing' % nm)
        elif hu.get('bad'):
            fails.append('%s: MONO has a hue on the board (%d colours checked): %s' % (nm, hu['checked'], '; '.join(hu['bad'])))


def _case_trades(data_obj, cfg, r):
    """The trades one CASE draws: the fixture's, plus (a case with 'today') LOSS_TODAY dated with the New York day the seed dated them with
    (r['seedDay'], the page's own ledgerTodayNY() at seed time; r['todayNY'], read a moment later, only for a readout without it)."""
    if not cfg.get('today'):
        return data_obj['trades']
    day = r.get('seedDay') or r.get('todayNY')
    return data_obj['trades'] + [dict(t, date=day) for t in cfg['today']]


def _judge_lossbar(tag, ls, want, chips, fails):
    """One read of the daily loss bar and the tilt chips (lossRead). `want` = {text, level, fill, words} of the bar, None = there is no bar
    ([data-hmloss]) at all; `chips` = the [key, text] tilt chips in the hero chip slot, in order."""
    if not ls or ls.get('err'):
        fails.append('%s: could not read the daily loss bar -- %s' % (tag, _first((ls or {}).get('err') or 'no readout')))
        return
    if want is None:
        if ls.get('n'):
            fails.append('%s: %s daily loss bar(s) ([data-hmloss]) on the page although no daily limit is set - no limit, no bar' % (tag, ls['n']))
    elif ls.get('n') != 1:
        fails.append('%s: the page draws %s daily loss bars ([data-hmloss]), expected exactly one while a daily limit is set' % (tag, ls.get('n')))
    else:
        if not ls.get('inStatus'):
            fails.append('%s: the daily loss bar is not inside the status block ([data-lgstatus="hm"], under the status line)' % tag)
        if ls.get('text') != want['text']:
            fails.append('%s: the daily loss bar reads %r, expected %r' % (tag, ls.get('text'), want['text']))
        if ls.get('level') != want['level']:
            fails.append('%s: the daily loss bar is at level %r, expected %r (warn from 80%% of the limit lost, hit from 100%%)'
                         % (tag, ls.get('level'), want['level']))
        if ls.get('fill') is None or abs(ls['fill'] - want['fill']) > 0.06:
            fails.append('%s: the daily loss bar is filled to %s%%, expected %s%% (the fill never runs past 100%%)' % (tag, ls.get('fill'), want['fill']))
        if (ls.get('words') or '') != want['words']:
            fails.append('%s: the daily loss bar says %r, expected %r' % (tag, ls.get('words') or '', want['words']))
        if (ls.get('left') or 0) < -1 or (ls.get('right') or 0) > (ls.get('cw') or 0) + 1:
            fails.append('%s: the daily loss bar runs outside the window (%s to %s px of %s)' % (tag, ls.get('left'), ls.get('right'), ls.get('cw')))
    if ls.get('chips') != chips:
        fails.append('%s: the tilt chips in the hero chip slot read %r, expected %r' % (tag, ls.get('chips'), chips))


def _judge_loss(nm, cfg, r, fails):
    """LEDGER improvements 1 + 5 on one case: no limit set = no bar and no tilt chip; the bar with LOSS_TODAY on the board at warn / hit and with
    no trade today at ok; the tilt chips; and the same bar scoped to the account in view (NinjaTrader's losses count there, Webull's view has none)."""
    want = LOSS_WANT.get(cfg.get('loss'))
    chips = LOSS_CHIPS if cfg.get('today') else []
    _judge_lossbar(nm, r.get('loss'), want, chips, fails)
    if want is not None:
        _judge_lossbar(nm + ' (NinjaTrader in view)', r.get('lossNinja'), want, chips, fails)
        # Webull in view: none of today's trades are Webull's, so nothing is used - the idle bar for the same limit, no chip
        wb = dict(LOSS_WANT['idle'], text='Today $0.00 · %s limit' % _usd(cfg['stop']))
        _judge_lossbar(nm + ' (Webull in view)', r.get('lossWebull'), wb, [], fails)


def _axis_money(text):
    """One price scale label of REAL's chart (_lgAxisMoney: '$600', '-$200', '$1,200', '$2.5'; a 'k' / 'M' suffix is read too) -> dollars, None
    when it is not one."""
    m = re.match(r'^(-?)\$([\d.,\u00a0\u202f ]+)([kKmM]?)$', (text or '').strip())
    if not m:
        return None
    try:
        v = float(re.sub(r'[,\u00a0\u202f ]', '', m.group(2))) * {'': 1.0, 'k': 1e3, 'K': 1e3, 'm': 1e6, 'M': 1e6}[m.group(3)]
    except ValueError:
        return None
    return -v if m.group(1) else v


def _acct_of(x):
    """The account a trade or a deposit / withdrawal belongs to, as the page reads it (bScope / _evBroker): an untagged one is NinjaTrader's."""
    return x.get('broker') or 'NinjaTrader'


def _goal_level_want(tcase, events, day, goal, mode, broker=None):
    """Where REAL's month goal level must sit (range ALL; all accounts in view, or only `broker`'s trades and events when one is) - a mirror of
    _hmGoalRefs: the curve's value just before its first point in the New York month of `day`, plus the goal, plus (EQUITY) the deposits and
    withdrawals dated in that month. P&L: the curve is the running P&L from $0, so that value is the P&L of every trade closed before the month.
    EQUITY: the curve starts at the live balance less every trade and event in the range (START_EQUITY less every event, as the probe seeds no
    balance - nor one for any single account) and walks them forward, so that value is the start plus every event and trade dated before the
    month. Returns (the level in dollars, this month's deposits and withdrawals as the title names them - 0 in P&L)."""
    if broker:
        tcase = [t for t in tcase if _acct_of(t) == broker]
        events = [e for e in events if _acct_of(e) == broker]
    ms = day[:7] + '-01'
    pre = sum(t['pnl'] for t in tcase if _close_day(t) < ms)
    if mode == 'pnl':
        return round(pre + goal, 2), 0.0
    dep_all = sum(e['amount'] for e in events)
    dep_in = round(sum(e['amount'] for e in events if e['date'] >= ms), 2)
    base = (START_EQUITY - dep_all) + (dep_all - dep_in) + pre
    return round(base + goal + dep_in, 2), dep_in


def _goal_level_checks(tag, cfg, g, day, mode, want, dep_in, fails):
    """One read of REAL's month goal level (goalRead) with a goal set: exactly one level and one label; the label "<Mon> goal +<goal>" for the
    month of `day`, its box inside the svg (left edge at 0 or more) and ending left of the price scale; the level DASHED (a stroke-dasharray
    that is not none - a solid level reads as the curve or a grid line); its title naming the view (balance / P&L) and this month's deposits and
    withdrawals when there are any (`dep_in`); pinned to the top edge with "above the chart" when the goal would squash the curve (cfg 'pin'),
    else a real level at `want` dollars - its y1 read back into dollars on the price scale (the two [data-lgtick] labels furthest apart, each
    3 px under its grid line), within GOAL_VALUE_TOL_PX and never more than 2% of the plotted span."""
    goal = cfg['goal']
    mon = MONTHS[int(day[5:7]) - 1]
    amt = el_money(goal)   # board 145-D
    lines, labels = g.get('lines') or [], g.get('labels') or []
    if g.get('n') != 1 or len(lines) != 1 or len(labels) != 1:
        fails.append('%s: REAL\'s chart draws %s month goal level(s) ([data-lgref]) and %d label(s) with a goal of %s set, expected exactly one of each'
                     % (tag, g.get('n'), len(labels), amt))
        return
    lb, ln = labels[0], lines[0]
    txt = lb.get('text') or ''
    if not txt.startswith(mon[:3] + ' goal +') or amt not in txt:
        fails.append('%s: the month goal level is labelled %r, expected it to start "%s goal +" and carry the goal %s' % (tag, txt, mon[:3], amt))
    lf, rt, sw, sx = lb.get('left'), lb.get('right'), g.get('svgW'), g.get('scaleX')
    if lf is None or rt is None or sw is None or sx is None or lf < 0 or rt > sw + 0.5 or rt > sx + 0.5:
        fails.append('%s: the month goal label runs from x=%s to x=%s - outside the svg (0 to %s) or into the price scale (it starts at x=%s)'
                     % (tag, lf, rt, sw, sx))
    dash = (ln.get('dash') or '').strip()
    if not dash or dash == 'none':
        fails.append('%s: the month goal level is drawn solid (stroke-dasharray %r, attribute %r) - it is a DASHED level, not the curve or a grid line'
                     % (tag, ln.get('dash'), ln.get('dashAttr')))
    ttl = ln.get('title') or ''
    head = '%s goal: %s on top of where this %s stood before the month began' % (mon, amt, 'balance' if mode == 'equity' else 'P&L')
    clause = 'deposits and withdrawals, %s' % _signed(dep_in)
    if not ttl.startswith(head):
        fails.append('%s: the month goal level\'s title reads %r, expected it to start %r' % (tag, ttl, head))
    elif dep_in and clause not in ttl:
        fails.append('%s: the month goal level\'s title %r does not name this month\'s %s - money moved in counts as progress' % (tag, ttl, clause))
    elif not dep_in and 'deposits and withdrawals' in ttl:
        fails.append('%s: the month goal level\'s title %r names deposits and withdrawals although none are counted this month (%s view)'
                     % (tag, ttl, 'EQUITY' if mode == 'equity' else 'P&L'))
    y1 = ln.get('y1')
    if cfg.get('pin'):
        if not txt.endswith('above the chart'):
            fails.append('%s: a %s goal would squash the curve flat, yet its label %r does not end "above the chart"' % (tag, amt, txt))
        if y1 is None or y1 > GOAL_PIN_Y_MAX:
            fails.append('%s: a %s goal would squash the curve flat, yet its level is drawn at y1=%s, not pinned to the top edge (%d px at most)'
                         % (tag, amt, y1, GOAL_PIN_Y_MAX))
        return
    if 'above the chart' in txt or 'below the chart' in txt or y1 is None or y1 <= GOAL_PIN_Y_MAX:
        fails.append('%s: a %s goal fits on the chart, yet its level is pinned to an edge (label %r, y1=%s)' % (tag, amt, txt, y1))
        return
    # the level's height turned back into dollars on the price scale: a tick label sits 3 px under its grid line (ledgerChartRender)
    tk = [(t['y'] - 3, _axis_money(t.get('t'))) for t in (g.get('ticks') or []) if isinstance(t.get('y'), (int, float))]
    tk = [x for x in tk if x[1] is not None]
    pairs = [(a, b) for i, a in enumerate(tk) for b in tk[i + 1:] if abs(a[0] - b[0]) >= 1]
    if not pairs:
        fails.append('%s: the price scale has no two readable labels ([data-lgtick]: %r), so the month goal level cannot be read in dollars'
                     % (tag, [t.get('t') for t in (g.get('ticks') or [])]))
        return
    a, b = max(pairs, key=lambda p: abs(p[0][0] - p[1][0]))
    per = (b[1] - a[1]) / (b[0] - a[0])             # dollars per px (negative: y grows downwards)
    got = a[1] + (y1 - a[0]) * per
    tol = abs(per) * GOAL_VALUE_TOL_PX
    span = abs(per) * ((g.get('svgH') or 0) - 34)      # the plot is the svg less 12 px on top and 22 px under it
    if span > 0:
        tol = min(tol, 0.02 * span)
    if abs(got - want) > tol:
        fails.append('%s: the month goal level is drawn at %s on the price scale (y1=%s; %s at y=%s, %s at y=%s), expected %s - where the %s stood '
                     'before %s began plus the %s goal%s - within %s'
                     % (tag, _usd(round(got, 2)), y1, _usd(a[1]), round(a[0], 1), _usd(b[1]), round(b[0], 1), _usd(want), 'balance' if mode == 'equity' else 'P&L',
                        mon, amt, (' plus this month\'s %s deposits and withdrawals' % _signed(dep_in)) if dep_in else '', _usd(round(tol, 2))))


def _goal_words_check(tag, g, day, goal, tcase, fails):
    """The month goal words line under the chart (goalRead): the ONE [data-hmgoal] inside #hm-goal reads "<Month> goal: <this month's net,
    signed> of <goal> . <N>%" (N never below 0), the net of `tcase` (the trades in view) closed in the New York month of `day`."""
    mon = MONTHS[int(day[5:7]) - 1]
    amt = el_money(goal)   # board 145-D
    if g.get('wordsN') != 1:
        fails.append('%s: #hm-goal under the chart holds %s month goal words lines ([data-hmgoal]), expected exactly one while a goal of %s is set '
                     '(#hm-goal reads %r)' % (tag, g.get('wordsN'), amt, g.get('words')))
        return
    mo = day[:7]
    net = round(sum(t['pnl'] for t in tcase if _close_day(t)[:7] == mo), 2)
    pct = int(math.floor(max(0.0, net / goal * 100) + 0.5))
    want_w = 'Goal %s · %d%%' % (amt, pct)   # LEDGER UI r2 step 16: the month and the net left the line (the title keeps them)
    if g.get('words') != want_w:
        fails.append('%s: the month goal line under the chart reads %r, expected %r' % (tag, g.get('words'), want_w))


def _judge_image_chart(tag, im, got_blob, fails):
    """TOOLS > IMAGE, the chart half (the image step's readout): the page's _hmBoardSvg() markup, made in the same state as the click, holds ONE
    nested <svg> - the chart - IMAGE_CHART_W px wide (redrawn at the picture's width, on a phone too: copied at its on-screen width it would be
    about 343 px there) and holding the curve (a <polyline> of two points or more); and once a Blob was handed over (`got_blob`), the decoded
    picture is that markup at twice its size and its chart band (the nested svg's rows) is not empty - at least IMAGE_CHART_MIN_INK of it
    differs from the background, so the words alone cannot pass for a picture of the board."""
    mk = im.get('mk') or {}
    nest = mk.get('nested') or []
    if im.get('mkErr') or mk.get('none') or mk.get('parseErr'):
        fails.append('%s: the TOOLS > IMAGE picture markup (_hmBoardSvg) could not be read -- %s'
                     % (tag, im.get('mkErr') or ('it gave no picture' if mk.get('none') else 'it is not well-formed SVG')))
        return
    if len(nest) != 1:
        fails.append('%s: the TOOLS > IMAGE picture holds %d chart(s) (nested <svg> in _hmBoardSvg()), expected ONE - the chart of the board'
                     % (tag, len(nest)))
        return
    c = nest[0]
    if c.get('w') != IMAGE_CHART_W:
        fails.append('%s: the chart in the TOOLS > IMAGE picture is %s px wide, expected %d - redrawn at the picture\'s width (1000 less 36 px a side), '
                     'not copied at its on-screen width' % (tag, c.get('w'), IMAGE_CHART_W))
    if not c.get('poly') or (c.get('pts') or 0) < 2:
        fails.append('%s: the chart in the TOOLS > IMAGE picture has no curve (%s <polyline>, %s points)' % (tag, c.get('poly'), c.get('pts')))
    if not got_blob or im.get('decodeErr') or im.get('ink') is None:
        return          # nothing decoded to measure (already a fail above)
    want_px = [2 * (mk.get('rootW') or 0), 2 * (mk.get('rootH') or 0)]
    if im.get('bmp') != want_px:
        fails.append('%s: the TOOLS > IMAGE picture decoded at %s px, expected its markup (%s x %s) at twice its size, %s'
                     % (tag, im.get('bmp'), mk.get('rootW'), mk.get('rootH'), want_px))
    if im.get('bandInk') is None:
        fails.append('%s: the chart band of the TOOLS > IMAGE picture could not be measured (chart y=%s height=%s in a %s px tall picture)'
                     % (tag, c.get('y'), c.get('h'), mk.get('rootH')))
    elif im['bandInk'] < IMAGE_CHART_MIN_INK:
        fails.append('%s: the chart band of the TOOLS > IMAGE picture is empty - %.2f%% of its pixels (rows %s of the decoded picture, read at 500 px '
                     'across) differ from the background, expected at least %.0f%% for the grid, price scale, dates and curve'
                     % (tag, im['bandInk'] * 100, (im.get('band') or [None, None])[:2], IMAGE_CHART_MIN_INK * 100))


def _judge_goal(nm, cfg, r, data_obj, fails):
    """LEDGER improvement 9 on one case (goalRead): no goal set = no level ([data-lgref]) on REAL's chart; a goal set = the level as
    _goal_level_checks wants it, at the value _goal_level_want works out from the fixture for the case's view (cfg 'chartMode', EQUITY when
    unset); the words line under the chart, the ONE [data-hmgoal] inside #hm-goal (not just one anywhere on the page: the hero redraw refreshes
    #hm-goal by id), this month's net (close day, all accounts) against the goal (_goal_words_check); (cfg 'depNow') the second read, seeded with
    that deposit dated today, where the title names it and the level still sits where _goal_level_want puts it; and (cfg 'acctNow') the second
    read with ONE account in view and a deposit dated today on another, where the level sits where _goal_level_want puts it for that account
    alone, its title names no deposits and the words line is that account's net this month. The month is the one of the day the seed dated
    today's trades with (r['seedDay'], window.__probeSeedDay), never a later read of the clock: a run that crosses midnight - or a month end -
    between the seed and the read judges the board for the day it was drawn for (no mutant: it is the probe's own clock, not the page's).
    Whether a words line is on the page at all is also judged with More stats (_judge_edge_groups); MONO's grey is the hue scan's job."""
    g = r.get('goalChart') or {}
    if g.get('err'):
        fails.append('%s: could not read the month goal level -- %s' % (nm, _first(g['err'])))
        return
    if not g.get('svg'):
        fails.append('%s: there is no chart svg (#hm-chart-wrap svg) to read the month goal level from' % nm)
        return
    goal = cfg.get('goal')
    if not goal:
        if g.get('n') or g.get('labels'):
            fails.append('%s: REAL\'s chart draws %s month goal level(s) ([data-lgref]) and %d label(s) although no goal is set - no goal, no level'
                         % (nm, g.get('n'), len(g.get('labels') or [])))
        return
    day = r.get('seedDay') or ''
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', day):
        fails.append('%s: the seed did not report the New York day it dated today\'s trades with (%r), so the month goal cannot be judged' % (nm, day))
        return
    mode = cfg.get('chartMode') or 'equity'
    tcase = _case_trades(data_obj, cfg, r)
    want, dep_in = _goal_level_want(tcase, LEDGER_EVENTS, day, goal, mode)
    _goal_level_checks(nm, cfg, g, day, mode, want, dep_in, fails)
    _goal_words_check(nm, g, day, goal, tcase, fails)
    if cfg.get('acctNow'):
        # the second read with ONE account in view and a deposit dated today on ANOTHER: it is out of view, so it neither moves the level (only
        # that account's trades and events count) nor reaches the title (the account's own deposits this month - none in the fixture)
        an = cfg['acctNow']
        tag = '%s (seeded again with %s in view and a %s %s deposit today)' % (nm, an['broker'], _usd(an['dep']), an['depBroker'])
        _errs(tag, r.get('goalAcctNoise') or {}, fails)
        ga, aday = r.get('goalAcct') or {}, r.get('goalAcctDay') or ''
        if r.get('acctCall') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('acctCall'))))
        elif ga.get('err') or not ga.get('svg'):
            fails.append('%s: could not read the month goal level -- %s' % (tag, _first(ga.get('err') or 'no chart svg')))
        elif r.get('goalAcctBroker') != an['broker']:
            fails.append('%s: the page has %r in view (activeBroker), not %r - the seed did not put the one account in view'
                         % (tag, r.get('goalAcctBroker'), an['broker']))
        elif not re.match(r'^\d{4}-\d{2}-\d{2}$', aday):
            fails.append('%s: the seed did not report the New York day it dated the deposit with (%r)' % (tag, aday))
        else:
            ev = LEDGER_EVENTS + [{'date': aday, 'amount': an['dep'], 'broker': an['depBroker']}]
            ta = _case_trades(data_obj, cfg, {'seedDay': aday})
            want3, dep3 = _goal_level_want(ta, ev, aday, goal, mode, broker=an['broker'])
            _goal_level_checks(tag, cfg, ga, aday, mode, want3, dep3, fails)
            _goal_words_check(tag, ga, aday, goal, [t for t in ta if _acct_of(t) == an['broker']], fails)
    if cfg.get('depNow'):
        tag = '%s (seeded again with a %s deposit today)' % (nm, _usd(cfg['depNow']))
        _errs(tag, r.get('goalDepNoise') or {}, fails)
        gd, dday = r.get('goalDep') or {}, r.get('goalDepDay') or ''
        if r.get('depCall') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('depCall'))))
        elif gd.get('err') or not gd.get('svg'):
            fails.append('%s: could not read the month goal level -- %s' % (tag, _first(gd.get('err') or 'no chart svg')))
        elif not re.match(r'^\d{4}-\d{2}-\d{2}$', dday):
            fails.append('%s: the seed did not report the New York day it dated the deposit with (%r)' % (tag, dday))
        else:
            ev = LEDGER_EVENTS + [{'date': dday, 'amount': cfg['depNow']}]
            want2, dep2 = _goal_level_want(_case_trades(data_obj, cfg, {'seedDay': dday}), ev, dday, goal, mode)
            _goal_level_checks(tag, cfg, gd, dday, mode, want2, dep2, fails)


def _judge_folds(fd):
    """LEDGER unify step 11: open / closed is remembered per browser - every own fold opened with a click is open after a reload, and closed
    after it is closed and the page reloaded again."""
    fails, unfinished = [], []
    runs = (fd or {}).get('folds') or {}
    for nm, cfg in FOLD_RUNS:
        tag = 'fold run %s' % nm
        r = runs.get(nm)
        if r is None:
            unfinished.append('%s: never ran' % tag)
            continue
        if r.get('threw'):
            fails.append('%s: the probe itself threw -- %s' % (tag, _first(r['threw'])))
            continue
        for key in ('seed', 'seed2', 'seed3'):
            if r.get(key) != 'OK':
                fails.append('%s: renderApp threw (%s) -- %s' % (tag, key, _first(r.get(key))))
        _errs(tag + ' (render)', r.get('seedErr') or {}, fails)
        _errs(tag + ' (after the first reload)', r.get('err1') or {}, fails)
        _errs(tag + ' (after the second reload)', r.get('err2') or {}, fails)
        shut = {k: 'false' for k in OWN_FOLDS}; shut['filters'] = None    # LEDGER UI r2 step 7: no Filters row on REAL
        shown = {k: 'true' for k in OWN_FOLDS}; shown['filters'] = None
        if r.get('init') != {k: False for k in OWN_FOLDS}:
            fails.append('%s: on a fresh browser the own folds start as %r - every one must start closed (the AI ASSESSMENT box filled the top '
                         'of the page when it started open)' % (tag, r.get('init')))
        if r.get('start') != shut:
            fails.append('%s: the own folds do not start closed on a fresh browser (%r)' % (tag, r.get('start')))
        if r.get('opened') != shown:
            fails.append('%s: clicking every own fold did not open them all (%r)' % (tag, r.get('opened')))
        elif any(v != '1' for v in (r.get('lsOpened') or {}).values()):
            fails.append('%s: an opened fold was not written to localStorage (%r)' % (tag, r.get('lsOpened')))
        if r.get('afterReload') != shown:
            fails.append('%s: after a reload the folds opened before it are not open (%r) - open / closed is not remembered' % (tag, r.get('afterReload')))
        if r.get('closed') != shut:
            fails.append('%s: clicking every open fold did not close them all (%r)' % (tag, r.get('closed')))
        elif any(v != '0' for v in (r.get('lsClosed') or {}).values()):
            fails.append('%s: a closed fold was not written to localStorage (%r)' % (tag, r.get('lsClosed')))
        if r.get('afterReload2') != shut:
            fails.append('%s: after a reload the folds closed before it are not closed (%r) - open / closed is not remembered' % (tag, r.get('afterReload2')))
        if cfg.get('cal'):
            _errs(tag + ' (calendar default)', r.get('errCal') or {}, fails)
            cal = r.get('cal') or {}
            if cal.get('600') is not False or cal.get('601') is not True:
                fails.append('%s: the calendar default is open=%r at 600 px and open=%r at 601 px, expected closed at 600 and open at 601 '
                             '(the house number, not a private width)' % (tag, cal.get('600'), cal.get('601')))
    return fails, unfinished


def _judge(data, data_obj):
    why = data.get('why')
    if why == 'noboot':
        return (INCONCLUSIVE, ['app did not boot (renderApp=%s); see preflight_boot' % data.get('renderApp')],
                [], data, False)
    if data.get('err'):
        return FAIL, ['probe could not run: %s' % _first(data['err'])], [], data, True
    n_trades = len(data_obj['trades'])
    n_missed = len(data_obj['missed'])
    fails, notes, unfinished = [], [], []
    boot = data.get('bootNoise') or {}
    for e in (boot.get('errors') or []) + (boot.get('uncaught') or []):
        notes.append('before any case (boot, not judged): %s' % _first(e, 200))

    cases = data.get('cases') or {}
    for nm, cfg in CASES:
        r = cases.get(nm)
        if r is None:
            unfinished.append('%s: never ran (why=%s)' % (nm, why))
            continue
        before = len(fails)
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (nm, _first(r.get('call'))))
        if r.get('sampleErr'):
            fails.append('%s: could not read the page -- %s' % (nm, _first(r['sampleErr'])))
        _errs(nm, r, fails)
        if len(fails) > before:
            continue                     # one crash explains everything below it
        want_w = VIEWPORTS[cfg['vp']][0]
        if r.get('innerW') != want_w:
            unfinished.append('%s: the viewport is %spx, not %spx' % (nm, r.get('innerW'), want_w))
            continue
        if r.get('theme') != cfg['theme']:
            fails.append('%s: data-theme is %r, not %r' % (nm, r.get('theme'), cfg['theme']))
        # LEDGER improvements 1 + 5: a case with 'today' draws the fixture plus LOSS_TODAY dated with the page's own New York day (r['todayNY']);
        # every count, day header and row order below follows that list
        if cfg.get('today') and not (r.get('seedDay') or r.get('todayNY')):
            fails.append('%s: the page did not report its own New York day, so the trades added for today cannot be judged' % nm)
            continue
        tcase = _case_trades(data_obj, cfg, r)
        n_trades = len(tcase)
        if cfg.get('kind') == 'legacy':
            # LEDGER step 8 / mistake #14: the legacy TRADES and JOURNAL tabs draw on a phone, in one column
            lg = r.get('legacy') or {}
            if lg.get('tab') != cfg['tab']:
                fails.append('%s: the %s tab did not open (activeTab=%r)' % (nm, cfg['tab'], lg.get('tab')))
            elif cfg['tab'] == 'trades' and (not lg.get('table') or lg.get('rows') != n_trades):
                fails.append('%s: the legacy TRADES table shows %s rows for %s trades (table present: %s)'
                             % (nm, lg.get('rows'), n_trades, lg.get('table')))
            elif cfg['tab'] == 'journal' and (not lg.get('journalForm') or not lg.get('lessons')):
                fails.append('%s: the legacy JOURNAL tab drew no form or no entry (form=%s entries=%s)'
                             % (nm, lg.get('journalForm'), lg.get('lessons')))
            if (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
                fails.append('%s: the legacy %s tab scrolls sideways on a phone (scrollWidth %s > clientWidth %s; '
                             'sticking out: %s)' % (nm, cfg['tab'].upper(), r.get('scrollW'), r.get('clientW'),
                                                    ', '.join(r.get('wide') or []) or '?'))
            if cfg['tab'] == 'trades' and lg.get('boxScrollW') is not None \
                    and lg['boxScrollW'] > (lg.get('boxClientW') or 0) + 1:
                fails.append('%s: the legacy TRADES table scrolls sideways inside its box on a phone (box scrollWidth '
                             '%s > clientWidth %s)' % (nm, lg.get('boxScrollW'), lg.get('boxClientW')))
            if (r.get('appLen') or 0) < 3000:
                fails.append('%s: the legacy tab rendered almost nothing (%s chars)' % (nm, r.get('appLen')))
            continue
        fo = r.get('foldOpen') or {}
        mo = fo.get('missed') or {}
        if not mo.get('missed'):
            fails.append('%s: no #hm-missed (SHOULD HAVE TRADED) section in its fold once it is open' % nm)
        elif mo.get('missedRows') != (n_missed if cfg['missed'] else 0):
            fails.append('%s: SHOULD HAVE TRADED shows %s rows for %s entries'
                         % (nm, mo.get('missedRows'), n_missed if cfg['missed'] else 0))
        _judge_step11(nm, cfg, r, fails, n_missed)
        _judge_loss(nm, cfg, r, fails)
        _judge_goal(nm, cfg, r, data_obj, fails)
        want_kind =cfg['ledger'] if cfg['view'] == 'table' else 'feed'
        if not r.get('feed'):
            fails.append('%s: no ledger container (#hm-feed-container)' % nm)
        elif r.get('ledgerKind') != want_kind:
            fails.append('%s: the ledger is %r, expected the %s view' % (nm, r.get('ledgerKind') or 'missing',
                                                                        want_kind.upper()))
        elif r.get('ledgerRows') != n_trades:
            fails.append('%s: the ledger shows %s rows for %s trades' % (nm, r.get('ledgerRows'), n_trades))
        # LEDGER unify step 8: the shared trade list frame (toolbar, day headers, rows, five cells on a phone)
        if r.get('frameN') != 1 or not r.get('frame'):
            fails.append('%s: the page draws %s trade list frames ([data-lglist-frame]), expected exactly one'
                         % (nm, r.get('frameN')))
        else:
            want_mode = 'table' if cfg['view'] == 'table' else 'list'
            if r.get('mode') != want_mode:
                fails.append('%s: the trade list frame is in %r mode, expected %r' % (nm, r.get('mode'), want_mode))
            if r.get('chipTxt') != FRAME_CHIPS:
                fails.append('%s: the frame chips read %r, not %s' % (nm, r.get('chipTxt'), FRAME_CHIPS))
            if r.get('chipOn') != 'ALL':
                fails.append('%s: the active chip is %r, expected ALL' % (nm, r.get('chipOn')))
            if r.get('viewBtns') != ('list,table*' if want_mode == 'table' else 'list*,table'):
                fails.append('%s: the LIST | TABLE toggle reads %r (a * marks the pressed half)' % (nm, r.get('viewBtns')))
            if not r.get('searchBox'):
                fails.append('%s: the frame has no search box' % nm)
            if r.get('count') != '%d / %d trades' % (n_trades, n_trades):
                fails.append('%s: the frame count reads %r, expected %d / %d trades' % (nm, r.get('count'), n_trades, n_trades))
            exp = expected_days(tcase)
            got_days =[x.split('=', 1) for x in (r.get('days') or [])]
            if [g[0] for g in got_days] != sorted(exp, reverse=True):
                fails.append('%s: the day headers read %r, expected the close days %r newest first'
                             % (nm, [g[0] for g in got_days], sorted(exp, reverse=True)))
            else:
                for day, net in got_days:
                    if not re.match(r'^[+-]\$[\d,]+\.\d\d$', net):
                        fails.append('%s: the %s day header net reads %r (needs a sign and a dollar amount)' % (nm, day, net))
                    elif net != exp[day]:
                        fails.append('%s: the %s day header net is %s, expected %s' % (nm, day, net, exp[day]))
            if r.get('ovDay') != '2026-10-01':
                fails.append('%s: the overnight trade (entered 09-30 23:55, held 25 min) sits under %r, it closed on 2026-10-01'
                             % (nm, r.get('ovDay')))
            if r.get('frameRows') != n_trades:
                fails.append('%s: the frame draws %s trade rows for %s trades' % (nm, r.get('frameRows'), n_trades))
            if cfg['vp'] == 'phone':
                if r.get('visCells') != 5:
                    fails.append('%s: a phone row shows %s cells, expected five (time, symbol, side, net, chart)'
                                 % (nm, r.get('visCells')))
                _top_max = PHONE_LIST_TOP_MAX + PHONE_TAP_TARGET_EXTRA + PHONE_OWN_FOLDS_EXTRA + PHONE_HERO_GRID_EXTRA + _phone_extra(cfg)
                _screen_max = (r.get('viewH') or 0) + PHONE_TAP_TARGET_EXTRA + PHONE_OWN_FOLDS_EXTRA
                if r.get('listTop') is None or r.get('listTop') > _screen_max:
                    fails.append('%s: the trade list starts %spx below the top of the board on a phone, more than one '
                                 'screen plus the tap-target and own-fold allowances (%s + %d + %dpx) - mistake #12'
                                 % (nm, r.get('listTop'), r.get('viewH'), PHONE_TAP_TARGET_EXTRA, PHONE_OWN_FOLDS_EXTRA))
                elif r.get('listTop') > _top_max:
                    fails.append('%s: the trade list starts %spx below the top of the board on a 375 px phone; it may start at most %spx down since '
                                 'step 12 (%d, plus %d of 40 px tap targets, %d for the four own folds above the list and %d for the loss bar / '
                                 'tilt chips / month goal line of this case) and must not grow'
                                 % (nm, r.get('listTop'), _top_max, PHONE_LIST_TOP_MAX, PHONE_TAP_TARGET_EXTRA,
                                    PHONE_OWN_FOLDS_EXTRA, _phone_extra(cfg)))
        if cfg['view'] == 'feed' and r.get('frame'):
            exp_order = [t['id'] for t in sorted(tcase, key=_close_key, reverse=True)]
            if r.get('order') != exp_order:
                fails.append('%s: the list rows run %r, expected newest close first %r' % (nm, r.get('order'), exp_order))
            if r.get('depositRows') != len(LEDGER_EVENTS):
                fails.append('%s: the list shows %s deposit rows, expected the %d events, each in its day' % (nm, r.get('depositRows'), len(LEDGER_EVENTS)))
            else:
                # each row sits under its own day and prints its amount signed: a withdrawal reads -$250.00
                want_rows = sorted(([ev['date'], 'DEPOSIT' if ev['amount'] >= 0 else 'WITHDRAWAL',
                                     ('-' if ev['amount'] < 0 else '') + '$' + format(abs(ev['amount']), ',.2f')] for ev in LEDGER_EVENTS), key=repr)
                if sorted(r.get('depRows') or [], key=repr) != want_rows:
                    fails.append('%s: the deposit rows in the list read %r, expected %r (a withdrawal is signed negative, under its day)'
                                 % (nm, r.get('depRows'), want_rows))
        ai = r.get('aiFold')
        if not ai or not ai.get('closed') or ai.get('out'):
            fails.append('%s: the AI ASSESSMENT is not a closed fold (%r) - it filled the top of the page' % (nm, ai))
        if cfg['vp'] == 'phone' and not (r.get('acctSum') or '').strip():
            fails.append('%s: the phone account line has no summary (the account in view and its balance)' % nm)
        elif cfg['vp'] == 'phone' and (r.get('acctBtnH') or 0) > 40:
            fails.append('%s: the phone account line is %spx tall - it must be one line' % (nm, r.get('acctBtnH')))
        ao = r.get('acctOpen')
        if cfg['vp'] == 'phone' and (not ao or ao.get('exp') != 'true' or ao.get('list') == 'none' or ao.get('back') != 'false' or ao.get('listBack') != 'none'):
            fails.append('%s: the phone account line should open the account list on a click and close it again (%r)' % (nm, ao))
        af = r.get('acctFold')
        if not af:
            fails.append('%s: the account line / list section is missing' % nm)
        elif cfg['vp'] == 'phone' and (af.get('btn') == 'none' or af.get('list') != 'none'):
            fails.append('%s: on a phone the account list should be one closed line (button display=%r, list display=%r)'
                         % (nm, af.get('btn'), af.get('list')))
        elif cfg['vp'] != 'phone' and (af.get('btn') != 'none' or af.get('list') == 'none'):
            fails.append('%s: on a laptop the account list is always drawn (button display=%r, list display=%r)'
                         % (nm, af.get('btn'), af.get('list')))
        dly = r.get('daily') or {}
        if dly.get('btn') and dly.get('first') != 'daily':
            fails.append('%s: DAILY is not the first chart option (first is %r)' % (nm, dly.get('first')))
        if not dly.get('calSide'):
            fails.append('%s: the calendar is not in the main column beside the chart (owner 11-17)' % nm)
        if dly.get('calRight') is False:
            fails.append('%s: on a laptop the calendar is not to the right of the chart' % nm)
        if dly.get('days') and (not dly.get('yLab') or not dly.get('xLab')):
            fails.append('%s: DAILY has no axis labels (dollar labels %s, date labels %s)' % (nm, dly.get('yLab'), dly.get('xLab')))
        if dly.get('days') and (not dly.get('area') or '#1d9e75' not in (dly.get('stops') or '') or '#e24b4a' not in (dly.get('stops') or '')):
            fails.append('%s: DAILY has no green-above / red-below fill under the line (area %s, stops %s)' % (nm, dly.get('area'), dly.get('stops')))
        # owner 11-21: the daily chart fills its card, its readout sits above the plot and clears on leave, axis titles clear the ticks
        judge_daily(nm + ' DAILY', dly.get('chk'), fails)
        if not dly.get('btn'):
            fails.append('%s: the chart has no DAILY toggle beside EQUITY and P&L' % nm)
        elif dly.get('bars') != dly.get('days') or (dly.get('days') and not dly.get('line')):
            fails.append('%s: DAILY drew %s bars (line %s) for %s close days in the range' % (nm, dly.get('bars'), dly.get('line'), dly.get('days')))
        tbx = r.get('tblBox')
        if cfg['view'] == 'table' and (cfg['ledger'] == 'simple' or cfg['vp'] != 'phone') and tbx and tbx['sw'] > tbx['cw'] + 1:
            fails.append('%s: the %s table scrolls sideways inside its box (owner 11-16: FULL fits on a laptop too; scrollWidth %s > clientWidth %s)'
                         % (nm, cfg['ledger'].upper(), tbx['sw'], tbx['cw']))
        _judge_paste_row(nm, r.get('pasteRow'), fails, cfg['vp'] == 'phone')
        if (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1 and cfg['vp'] != 'phone':
            fails.append('%s: the page scrolls sideways on a laptop (scrollWidth %s > clientWidth %s; sticking out: %s)'
                         % (nm, r.get('scrollW'), r.get('clientW'), ', '.join(r.get('wide') or []) or '?'))
        if r.get('oldMarks'):
            fails.append('%s: markers of the removed previous board are in the page: %s' % (nm, ', '.join(r['oldMarks'])))
        if r.get('panelsInDom'):
            fails.append('%s: %s trade panel node(s) are in the page while nothing is open - a closed panel must not be in it'
                         % (nm, r.get('panelsInDom')))
        if cfg['vp'] == 'phone' and (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways on a phone (scrollWidth %s > clientWidth %s; '
                         'sticking out: %s)' % (nm, r.get('scrollW'), r.get('clientW'),
                                                ', '.join(r.get('wide') or []) or '?'))
        if not re.match(r'^-?\$[\d,]+\.\d\d$', r.get('heroBig') or ''):
            fails.append('%s: the hero big number reads %r, not a dollar amount' % (nm, r.get('heroBig')))
        # owner 11-21 (ONE HERO GRID): the today row leads with its label, 'today ARROW +$X'
        if not (r.get('heroToday') or '').startswith('today '):
            fails.append('%s: the hero has no "today" line (got %r)' % (nm, r.get('heroToday')))
        if not r.get('heroTodayInline'):
            fails.append("%s: the one-headline hero is broken - today and the range line must be rows of the hero grid under the big number (owner 11-21)" % nm)
        # owner 11-21 (ONE HERO GRID): every $ cell shares one left edge, every % cell another (within 2 px), the grid flush with the big number
        _hc = r.get('heroCols') or {}
        for _col, _what in (('v', '$'), ('p', '%'), ('l', 'label')):
            _xs = _hc.get(_col) or []
            if _xs and max(_xs) - min(_xs) > 2:
                fails.append('%s: the hero %s cells do not share a left edge (x = %s)' % (nm, _what, _xs))
        if _hc.get('l') and _hc.get('big') is not None and abs(min(_hc['l']) - _hc['big']) > 2:
            fails.append('%s: the hero grid starts at x %s, the big number at x %s (want flush)' % (nm, min(_hc['l']), _hc['big']))
        # LEDGER UI r2 (item 1): in EQUITY view the words beside the number are gone (the label names it); the node stays with its data attr
        _qual_want = 'realized|realized' if (cfg.get('chartMode') or 'equity') == 'pnl' else '|net'
        if (r.get('heroQual') or '') != _qual_want:
            fails.append("%s: the big number's qualifier reads %r, want %r (the one big-number rule, redesign step 9)"
                         % (nm, r.get('heroQual'), _qual_want))
        if r.get('pills') != ','.join(LEDGER_RANGES):
            fails.append('%s: the range pills read %r, not %s' % (nm, r.get('pills'), ' '.join(LEDGER_RANGES)))
        min_h = 150 if cfg['vp'] == 'phone' else 200
        if (r.get('chartH') or 0) < min_h:
            fails.append('%s: the equity chart is %spx tall (squashed; needs %s+)' % (nm, r.get('chartH'), min_h))
        if r.get('acctRows') != 3 or r.get('acctSel') != '':
            fails.append('%s: the account list shows %s rows with %r selected (expected ALL + 2 brokers, ALL selected)'
                         % (nm, r.get('acctRows'), r.get('acctSel')))
        if r.get('acctPill'):
            fails.append('%s: the tab-row ACCOUNT pill still shows on LEDGER (the account list replaces it there)' % nm)
        if r.get('acctScoped') is not True:
            fails.append('%s: tapping the NinjaTrader row did not scope the board (hero label)' % nm)
        if (r.get('legendN') or 0) < 2:
            fails.append('%s: the P&L chart shows %s broker lines in its legend (the probe data has two brokers)' % (nm, r.get('legendN')))
        if (r.get('legendH') or 0) > 40:
            fails.append('%s: a chart legend entry is %spx tall (should be one short line)' % (nm, r.get('legendH')))
        if (r.get('chartDates') or 0) < 2 or (r.get('chartTicks') or 0) < 2:
            fails.append('%s: the equity chart has %s date labels and %s price labels (needs 2+ of each)'
                         % (nm, r.get('chartDates'), r.get('chartTicks')))
        # v91.70 (owner 11-21, same as NT8 PAPER): REAL's % axis is P&L view only, and only when one base fits the whole range
        _pp = r.get('pnlPct') or {}
        if _pp and ((_pp.get('want') and _pp.get('pct') != _pp.get('usd')) or (not _pp.get('want') and _pp.get('pct'))):
            fails.append('%s: P&L view %% axis has %s %% ticks for %s $ ticks (a single range base: %s)' % (nm, _pp.get('pct'), _pp.get('usd'), _pp.get('want')))
        if (r.get('chartMode') or cfg.get('chartMode') or 'equity') == 'equity' and r.get('chartPctTicks'):
            fails.append('%s: the EQUITY view draws a %% axis (%s ticks) - it has none' % (nm, r.get('chartPctTicks')))
        st = r.get('stats') or []
        if [x.split('=')[0] for x in st] != ['net', 'winrate', 'pf', 'maxdd']:
            fails.append('%s: the stats strip reads %r, not the four tiles win rate, profit factor, max drawdown, '
                         'trades' % (nm, st))
        else:
            vals = dict(x.split('=', 1) for x in st)
            if not re.match(r'^\$[\d,]+\.\d\d$', vals['maxdd']):
                fails.append('%s: max drawdown reads %r (must be a positive dollar amount)' % (nm, vals['maxdd']))
            if not re.match(r'^(\d+\.\d\d|no losses|--)$', vals['pf']):
                fails.append('%s: profit factor reads %r' % (nm, vals['pf']))
        # a case that installs no SHOULD HAVE TRADED entries (cfg missed 0) has no Missed trades group
        has_missed = bool(cfg.get('missed'))
        want_groups = MORE_GROUPS if has_missed else MORE_GROUPS.replace(',Missed trades', '')
        if r.get('moreGroups') != want_groups:
            fails.append('%s: More stats opened with groups %r, not %s'
                         % (nm, r.get('moreGroups'), want_groups.replace(',', ', ')))
        else:
            _judge_edge_groups(nm, r, tcase, fails, data_obj.get('missed') if has_missed else None, cfg.get('goal'))
        cal = r.get('cal')
        if not cal:
            fails.append('%s: the LEDGER calendar fold is missing' % nm)
        else:
            if not cal.get('days') or cal.get('cells', 0) % 8:
                fails.append('%s: the calendar shows %s traded days in %s cells (needs 1+ days, rows of 7 days + a week)'
                             % (nm, cal.get('days'), cal.get('cells')))
            elif cal.get('sumN') != cal.get('hdN'):
                fails.append('%s: the calendar days add up to %s trades but its header says %s'
                             % (nm, cal.get('sumN'), cal.get('hdN')))
            if cfg['view'] != 'table' and not cal.get('jump'):
                fails.append('%s: tapping a calendar day did not jump the trade list to that day' % nm)
        if (r.get('appLen') or 0) < 3000:
            fails.append('%s: HOME rendered almost nothing (%s chars)' % (nm, r.get('appLen')))

    inter = data.get('inter') or {}
    for nm, I in INTERACTIONS:
        res = inter.get(nm)
        tag = 'interaction %s' % nm
        if res is None:
            unfinished.append('%s: never ran (why=%s)' % (tag, why))
            continue
        if res.get('threw'):
            fails.append('%s: the probe itself threw -- %s' % (tag, _first(res['threw'])))
            continue
        if res.get('seed') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(res.get('seed'))))
            continue
        _errs(tag + ' (render)', res.get('seedErr') or {}, fails)
        st = res.get('steps') or {}
        p = st.get('panel') or {}
        _errs(tag + ' trade panel', p, fails)
        if p.get('threw'):
            fails.append('%s trade panel: %s' % (tag, _first(p['threw'])))
        if not p.get('open'):
            fails.append('%s: the trade panel for %s did not open' % (tag, I['tid']))
        if not p.get('drew'):
            body = p.get('body') or ''
            if 'loading the candles' in body and not any(p.get(k) for k in ('errors', 'uncaught')):
                unfinished.append('%s: the chart was still loading after 6s with no error' % tag)
            else:
                fails.append('%s: the trade panel chart never drew an <svg> (chart body says: %r)'
                             % (tag, body[:120]))
        pts = p.get('points') or ''
        if 'POINTS' not in pts or I['pts'] not in pts:
            fails.append('%s: the trade panel POINTS block is missing or does not show %s (%r)'
                         % (tag, I['pts'], pts[:80]))
        z = st.get('zoom') or {}
        _errs(tag + ' zoom out / DAY', z, fails)
        if z.get('threw'):
            fails.append('%s zoom: %s' % (tag, _first(z['threw'])))
        if p.get('drew'):
            if z.get('buttons') != 2:
                fails.append('%s: the chart has no - / DAY buttons' % tag)
            elif not z.get('svg'):
                fails.append('%s: the chart vanished after - / DAY' % tag)
            elif not z.get('redrew'):
                fails.append('%s: - and DAY did not redraw the chart (it still shows the trade view)' % tag)
        vw = st.get('viewer') or {}
        _errs(tag + ' candle viewer', vw, fails)
        if vw.get('threw'):
            fails.append('%s candle viewer: %s' % (tag, _first(vw['threw'])))
        elif not vw.get('row'):
            fails.append('%s: no candle row for %s, so the full viewer could not be opened' % (tag, I['tid']))
        elif not vw.get('mcHas') or vw.get('mc') != [str(I['tid'])] or vw.get('mcLw'):
            fails.append('%s: a REAL trade does not open the chart platform with its own trade (there %s, asked for %r, single-trade viewer drawn as well %s)'
                         % (tag, vw.get('mcHas'), vw.get('mc'), vw.get('mcLw')))
        elif not vw.get('lw'):
            fails.append('%s: without the chart platform the candle viewer is not the shared chart ([data-lwchart] missing; old viewer open=%s)'
                         % (tag, vw.get('old')))
        else:
            if vw.get('old'):
                fails.append('%s: the old SVG candle viewer opened beside the shared chart' % tag)
            if vw.get('src') != 'real':
                fails.append('%s: the shared chart source is %r, not the real-trade source' % (tag, vw.get('src')))
            if vw.get('err'):
                fails.append('%s: the shared chart reports a load error: %s' % (tag, _first(vw['err'])))
            want, rg = vw.get('want'), vw.get('range')
            if not rg:
                fails.append('%s: the shared chart never got the trade bars (no range after 3s; sub=%r)' % (tag, (vw.get('sub') or '')[:80]))
            elif want and (abs(rg[0] - want[0]) > 0.011 or abs(rg[1] - want[1]) > 0.011):
                fails.append("%s: the shared chart shows bars %r, not the trade doc's own %r" % (tag, rg, want))
            if (vw.get('reads') or 0) > 0:
                fails.append('%s: opening the shared chart read the trade doc again (%s reads; the panel already holds it)' % (tag, vw['reads']))
            sub = vw.get('sub') or ''
            if 'your trade' not in sub or 'contract' not in sub or 'fees' not in sub:
                fails.append('%s: the shared chart header does not say your trade with its size and fees (%r)' % (tag, sub[:120]))
            if (vw.get('scrollW') or 0) > (vw.get('clientW') or 0) + 1 or (vw.get('boxR') or 0) > (vw.get('vw') or 0) + 1:
                fails.append('%s: with the candle viewer open the page reaches past the window (scrollWidth %s, client %s, box right %s, window %s)'
                             % (tag, vw.get('scrollW'), vw.get('clientW'), vw.get('boxR'), vw.get('vw')))
            if not vw.get('closed'):
                fails.append('%s: the close did not shut the candle viewer' % tag)
            # 10s / 30s (owner 11-21): every probe trade doc carries b10s, so the buttons are live and the chart opens on the trade's own timeframe
            for v in ('10s', '30s'):
                b = vw.get('b' + v[:-1]) or {}
                if not b.get('shown'):
                    fails.append('%s: the shared chart has no %s timeframe button for a real trade with 10-second bars (%r)' % (tag, v, b))
                elif b.get('off'):
                    fails.append('%s: the %s button is greyed although the trade doc has 10-second bars (hover %r)' % (tag, v, b.get('title')))
            if not vw.get('has10'):
                fails.append('%s: the shared chart did not pick up the trade doc 10-second bars (has10=%r)' % (tag, vw.get('has10')))
            if vw.get('tf') != vw.get('rowTf'):
                fails.append('%s: a trade marked %r opened the shared chart on %r, not on its own timeframe' % (tag, vw.get('rowTf'), vw.get('tf')))
            a30 = vw.get('after30')
            if a30 is not None and (a30.get('tf') != '30s' or not a30.get('bars')):
                fails.append('%s: the 30s button did not redraw the chart on 30-second bars (%r)' % (tag, a30))
            if a30 is not None and '10s bars' not in (vw.get('status30') or ''):
                fails.append('%s: on 30s the status line does not say the bars are the 10-second capture (%r)' % (tag, vw.get('status30')))
            for kind, needle in (('no10', 'no 10-second bars'), ('old10', '2026-06-23')):
                n = (vw.get('no10') or {}).get(kind) or {}
                b = n.get('b10') or {}
                if n.get('tf') != '1m' or n.get('want') != '10s':
                    fails.append('%s: a 10s trade with no 10-second bars (%s) opened on %r (wanted %r), not on 1m' % (tag, kind, n.get('tf'), n.get('want')))
                if not b.get('shown') or not b.get('off'):
                    fails.append('%s: with no 10-second bars (%s) the 10s button is not shown greyed (%r)' % (tag, kind, b))
                elif needle not in (b.get('title') or ''):
                    fails.append('%s: the greyed 10s button hover (%s) does not say why: %r' % (tag, kind, b.get('title')))
        mp = st.get('missedPanel') or {}
        _errs(tag + ' SHOULD HAVE TRADED panel', mp, fails)
        if mp.get('threw'):
            fails.append('%s SHOULD HAVE TRADED panel: %s' % (tag, _first(mp['threw'])))
        if not mp.get('open') or mp.get('sym') != I['msym'] or 'SHOULD HAVE TRADED' not in (mp.get('sub') or ''):
            fails.append('%s: the SHOULD HAVE TRADED panel did not render (open=%s sym=%r sub=%r)'
                         % (tag, mp.get('open'), mp.get('sym'), (mp.get('sub') or '')[:60]))
        else:
            if 'POINTS' not in (mp.get('points') or '') or I['mpts'] not in (mp.get('points') or ''):
                fails.append('%s: the SHOULD HAVE TRADED panel has no POINTS block showing %s'
                             % (tag, I['mpts']))
            if not mp.get('drew'):
                fails.append('%s: the SHOULD HAVE TRADED panel chart never drew (%r)'
                             % (tag, (mp.get('body') or '')[:120]))
        af = st.get('addForm') or {}
        _errs(tag + ' + ADD / SAVE', af, fails)
        if af.get('threw'):
            fails.append('%s + ADD: %s' % (tag, _first(af['threw'])))
        if not af.get('addBtn') or not af.get('form') or not af.get('saveBtn'):
            fails.append('%s: + ADD did not open the SHOULD HAVE TRADED form (button=%s form=%s save=%s)'
                         % (tag, af.get('addBtn'), af.get('form'), af.get('saveBtn')))
        elif not af.get('msg') or af.get('msg') == af.get('msg0'):
            fails.append('%s: SAVE with empty fields showed no message (#hmmf-msg=%r)' % (tag, af.get('msg')))
        if af.get('writes'):
            fails.append('%s: SAVE with empty fields wrote to the database: %s' % (tag, af['writes']))
        ps = st.get('paste') or {}
        _errs(tag + ' paste box', ps, fails)
        if ps.get('threw'):
            fails.append('%s paste: %s' % (tag, _first(ps['threw'])))
        else:
            def under(what, m, want):
                # the message row is on show right under the PASTE box, above the first trade row, inside no fold, and says what it should
                m = m or {}
                if not m.get('msg') or not m.get('shown'):
                    fails.append('%s: after %s no message row is on show under the PASTE box (%r)' % (tag, what, m))
                    return False
                if m.get('box') and (m.get('gap') is None or m['gap'] < 0 or m['gap'] > PASTE_MSG_GAP_MAX):
                    fails.append('%s: after %s the message is %s px under the PASTE box, expected right under it (0 to %d px)'
                                 % (tag, what, m.get('gap'), PASTE_MSG_GAP_MAX))
                if m.get('aboveRow') is None or m['aboveRow'] < 0:
                    fails.append('%s: after %s the message does not sit above the first trade row (%s px)' % (tag, what, m.get('aboveRow')))
                if m.get('inFold') or m.get('foldHd'):
                    fails.append('%s: after %s the message is inside a fold (in a fold: %s, a PASTE fold header in the page: %s)'
                                 % (tag, what, m.get('inFold'), m.get('foldHd')))
                if not re.search(want, m.get('text') or '', re.I):
                    fails.append('%s: after %s the message under the PASTE box reads %r, expected %r' % (tag, what, m.get('text'), want))
                return True
            if ps.get('box0'):
                fails.append('%s: the chart link box is back at the top of the trade list' % tag)
            if under('hmFileChartLink(<a TradingView link>)', ps.get('ask'), r'Which trade is this snapshot for'):
                ab = ps.get('askBtns') or {}
                if not (ab.get('file') and ab.get('hold') and ab.get('missed') and ab.get('pick')):
                    fails.append('%s: the paste question lost one of FILE ON / HOLD / SHOULD HAVE TRADED / another trade (%r)' % (tag, ab))
            if ps.get('writesAsk'):
                fails.append('%s: the paste box wrote to the database before anyone chose: %s' % (tag, ps['writesAsk']))
            # HOLD
            if not ps.get('holdBtn'):
                fails.append('%s: the paste question has no HOLD button to click' % tag)
            else:
                under('HOLD', ps.get('held'), r'^Held\b')
                if not ps.get('holdLs'):
                    fails.append('%s: HOLD did not keep the link on this device (el_paste_hold empty)' % tag)
                under('dismissing the HOLD note', ps.get('heldLine'), r'held for your next stock trade')
                dr = ps.get('dropped') or {}
                if not ps.get('dropBtn') or dr.get('msg') or dr.get('ls'):
                    fails.append('%s: the held link line has no working "drop it" (button=%s, message after=%s, link still kept=%s)'
                                 % (tag, ps.get('dropBtn'), dr.get('msg'), dr.get('ls')))
                if ps.get('writesHold'):
                    fails.append('%s: HOLD wrote to the database: %s' % (tag, ps['writesHold']))
            # FILE ON, then UNDO
            tgt = ps.get('target')
            if not ps.get('fileBtn') or not tgt:
                fails.append('%s: the paste question has no FILE ON button (button=%s, trade=%r)' % (tag, ps.get('fileBtn'), tgt))
            else:
                if not [x for x in ps.get('fileData') or [] if x.get('id') == tgt and (x.get('d') or {}).get('chartUrl') == PASTE_URL]:
                    fails.append('%s: FILE ON did not save the link on %s (writes: %r)' % (tag, tgt, ps.get('fileData')))
                if under('FILE ON', ps.get('filed'), r'filed on') and not ps.get('undoBtn'):
                    fails.append('%s: the note after FILE ON has no UNDO under the PASTE box' % tag)
                if not [x for x in ps.get('undoData') or [] if x.get('id') == tgt and (x.get('d') or {}).get('chartUrl') == '']:
                    fails.append('%s: UNDO did not take the link off %s again (writes: %r)' % (tag, tgt, ps.get('undoData')))
                under('UNDO', ps.get('undone'), r'Removed the link')
            # SHOULD HAVE TRADED
            if not ps.get('missedBtn'):
                fails.append('%s: the paste question has no SHOULD HAVE TRADED button' % tag)
            elif not ps.get('form') or ps.get('url') != PASTE_URL:
                fails.append('%s: the paste note SHOULD HAVE TRADED button did not open the form with the '
                             'link filled in (form=%s url=%r)' % (tag, ps.get('form'), ps.get('url')))
            if ps.get('writes'):
                fails.append('%s: SHOULD HAVE TRADED from the paste box wrote to the database: %s' % (tag, ps['writes']))
        # LEDGER step 8: the shared frame's chips, search, view toggle, BY DAY and SIMPLE | FULL
        T = data_obj['trades']
        fs = st.get('frame') or {}
        _errs(tag + ' trade list frame', fs, fails)
        if fs.get('threw'):
            fails.append('%s trade list frame: %s' % (tag, _first(fs['threw'])))
        else:
            def ids(pred):
                return sorted(t['id'] for t in T if pred(t))
            futs = ('MNQ', 'MES')
            want = {'WINS': ids(lambda t: t['pnl'] > 0), 'LOSSES': ids(lambda t: t['pnl'] < 0),
                    'LONG': ids(lambda t: t['type'] == 'LONG'), 'SHORT': ids(lambda t: t['type'] == 'SHORT'),
                    'FUTURES': ids(lambda t: t['symbol'] in futs), 'STOCKS': ids(lambda t: t['symbol'] not in futs),
                    'ALL': ids(lambda t: True)}
            chips = fs.get('chips') or {}
            for c, w_ in want.items():
                if chips.get(c) != w_:
                    fails.append('%s: the %s chip lists %r, expected %r' % (tag, c, chips.get(c), w_))
            flat = [t['id'] for t in T if t['pnl'] == 0]
            for c in ('WINS', 'LOSSES'):
                if set(flat) & set(chips.get(c) or []):
                    fails.append('%s: the %s chip lists the $0 trade %s - a $0 trade is neither a win nor a loss'
                                 % (tag, c, flat))
            if not fs.get('searchBox'):
                fails.append('%s: the frame has no search box' % tag)
            elif fs.get('search') != ['probe_s1']:
                fails.append('%s: searching "aapl" lists %r, expected the one AAPL trade' % (tag, fs.get('search')))
            elif fs.get('searchFocus') != 'hm-search':
                fails.append('%s: typing in the search box lost the cursor (focus is on %r)' % (tag, fs.get('searchFocus')))
            elif fs.get('searchCleared') != len(T):
                fails.append('%s: clearing the search lists %s trades, expected %d' % (tag, fs.get('searchCleared'), len(T)))
            if not fs.get('byDayBtn'):
                fails.append('%s: the BY DAY button is missing in the list view' % tag)
            elif fs.get('byDayDays') != len(expected_days(T)) or fs.get('byDayTrades') != 0:
                fails.append('%s: BY DAY shows %s day rows and %s trade rows, expected %d and 0'
                             % (tag, fs.get('byDayDays'), fs.get('byDayTrades'), len(expected_days(T))))
            if not fs.get('viewBtn') or fs.get('modeTable') != 'table' or fs.get('savedTable') != 'table':
                fails.append('%s: the TABLE button did not switch the frame to the table and remember it '
                             '(mode=%r saved=%r)' % (tag, fs.get('modeTable'), fs.get('savedTable')))
            if fs.get('modeList') != 'list' or fs.get('savedList') != 'list':
                fails.append('%s: the LIST button did not switch the frame back and remember it (mode=%r saved=%r)'
                             % (tag, fs.get('modeList'), fs.get('savedList')))
            if not fs.get('fullBtn') or not fs.get('fullTable') or not fs.get('simpleTable'):
                fails.append('%s: SIMPLE | FULL did not switch the table (full button=%s full=%s simple=%s)'
                             % (tag, fs.get('fullBtn'), fs.get('fullTable'), fs.get('simpleTable')))
            elif (fs.get('fullCols') or 0) <= (fs.get('simpleCols') or 0):
                fails.append('%s: FULL shows %s columns, SIMPLE %s - FULL must show more'
                             % (tag, fs.get('fullCols'), fs.get('simpleCols')))
            if fs.get('paste') or fs.get('pasteFold'):
                fails.append('%s: the chart link box is back in the list (box shown=%s, a PASTE fold header in the page=%s)'
                             % (tag, fs.get('paste'), fs.get('pasteFold')))
            bt = fs.get('buttons') or {}
            if not (bt.get('add') and bt.get('scan') and bt.get('all') and bt.get('nt')):
                fails.append('%s: the toolbar lost one of NEW TRADE / ADD DEPOSIT / SCAN DUPLICATES / OPEN ALL (%r)' % (tag, bt))
            elif not fs.get('formOpen') or not fs.get('formClosed'):
                fails.append('%s: NEW TRADE did not open and close its form (open=%s closed=%s)'
                             % (tag, fs.get('formOpen'), fs.get('formClosed')))
            tl = fs.get('tools') or {}
            if I['vp'] == 'phone':
                if tl.get('toggle') == 'none' or tl.get('box') != 'none' or tl.get('boxOpen') != 'flex' or tl.get('boxShut') != 'none':
                    fails.append('%s: the TOOLS button on a phone should open and close ADD DEPOSIT, SCAN DUPLICATES, OPEN ALL (%r)' % (tag, tl))
            elif tl.get('toggle') == 'none' or tl.get('box') != 'none' or tl.get('boxOpen') != 'flex' or tl.get('boxShut') != 'none':
                fails.append('%s: on a laptop the MORE button should open and close ADD DEPOSIT, SCAN DUPLICATES, OPEN ALL, EXPORT CSV, IMAGE (owner 11-16) (%r)' % (tag, tl))
        sm = st.get('sortmenu') or {}
        _errs(tag + ' header sort menu', sm, fails)
        if sm.get('threw'):
            fails.append('%s header sort menu: %s' % (tag, _first(sm['threw'])))
        elif I['vp'] == 'laptop':
            if not sm.get('header') or not sm.get('menu') or not sm.get('ascItem'):
                fails.append('%s: the NET header did not open its sort / filter menu (header=%s menu=%s ascending=%s)'
                             % (tag, sm.get('header'), sm.get('menu'), sm.get('ascItem')))
            else:
                vals = [float(x.replace('$', '').replace(',', '').replace('+', '')) for x in (sm.get('nets') or [])]
                if len(vals) != len(data_obj['trades']) or vals != sorted(vals):
                    fails.append('%s: sorting NET ascending left the rows in this order: %r' % (tag, sm.get('nets')))
                if sm.get('dayRows'):
                    fails.append('%s: day headers are still drawn after sorting by NET (%s)' % (tag, sm.get('dayRows')))
                if 'NET' not in (sm.get('label') or '') or '\u25b2' not in (sm.get('label') or ''):
                    fails.append('%s: the sort label reads %r, expected SORTED BY NET with an up arrow' % (tag, sm.get('label')))
        sh = st.get('sheet') or {}
        _errs(tag + ' trade panel editors', sh, fails)
        if sh.get('threw'):
            fails.append('%s trade panel editors: %s' % (tag, _first(sh['threw'])))
        else:
            b = sh.get('buttons') or {}
            if not (b.get('edit') and b.get('snap') and b.get('tv') and b.get('del')):
                fails.append('%s: the trade panel lost one of EDIT / SNAPSHOT / OPEN IN TV / DELETE (%r)' % (tag, b))
            if not sh.get('sel'):
                fails.append('%s: the trade panel has no grade / setup editors' % tag)
            else:
                wr = sh.get('data') or []
                g = [x for x in wr if x.get('id') == 'probe_t2' and 'grade' in (x.get('d') or {})]
                s_ = [x for x in wr if x.get('id') == 'probe_t2' and 'setup' in (x.get('d') or {})]
                if not g or g[-1]['d']['grade'] != 'A':
                    fails.append('%s: changing the grade in the trade panel did not save {grade: A} (writes: %r)' % (tag, wr))
                if not s_ or s_[-1]['d']['setup'] != sh.get('setupPicked'):
                    fails.append('%s: changing the setup in the trade panel did not save it (picked %r, writes: %r)'
                                 % (tag, sh.get('setupPicked'), wr))
                x_ = [x for x in wr if x.get('id') == 'probe_t2' and 'statsExcluded' in (x.get('d') or {})]
                if not sh.get('excl') or not x_ or x_[-1]['d']['statsExcluded'] is not True:
                    fails.append('%s: ticking IGNORE IN METRICS in the trade panel did not save {statsExcluded: true} (writes: %r)'
                                 % (tag, wr))
        ai = st.get('aiFold') or {}
        _errs(tag + ' AI assessment fold', ai, fails)
        if ai.get('threw'):
            fails.append('%s AI assessment fold: %s' % (tag, _first(ai['threw'])))
        elif not ai.get('fold') or ai.get('closed') is not True or ai.get('outputBefore'):
            fails.append('%s: the AI ASSESSMENT fold is not closed to start with (%r)' % (tag, ai))
        elif ai.get('open') is not True or not ai.get('outputAfter') or not ai.get('text') or ai.get('closedAgain') is not True:
            fails.append('%s: the AI ASSESSMENT fold did not open, fill and close again (%r)' % (tag, ai))
        ed = st.get('edits') or {}
        _errs(tag + ' inline edits', ed, fails)
        if ed.get('threw'):
            fails.append('%s inline edits: %s' % (tag, _first(ed['threw'])))
        elif I['vp'] == 'laptop':
            if not ed.get('gradeSel') or not ed.get('noteInput'):
                fails.append('%s: the TABLE has no inline grade select or note box for the first trade (grade=%s note=%s)'
                             % (tag, ed.get('gradeSel'), ed.get('noteInput')))
            else:
                wr = ed.get('data') or []
                if ed.get('gradeOpts') != '\u2014,A+,A,B,C,D,F':
                    fails.append('%s: the TABLE grade select does not offer the whole list once it is used (%r)' % (tag, ed.get('gradeOpts')))
                g = [x for x in wr if x.get('id') == 'probe_t1' and 'grade' in (x.get('d') or {})]
                n = [x for x in wr if x.get('id') == 'probe_t1' and 'notes' in (x.get('d') or {})]
                if not g or g[-1]['d']['grade'] != 'A':
                    fails.append('%s: changing a grade in the TABLE did not save {grade: A} (writes: %r)' % (tag, wr))
                if not n or n[-1]['d']['notes'] != 'probe note edit':
                    fails.append('%s: editing a note in the TABLE did not save it (writes: %r)' % (tag, wr))
                if not ed.get('rowsN') or ed.get('editCells') != ed.get('rowsN') or ed.get('delCells') != ed.get('rowsN'):
                    fails.append('%s: every TABLE row should keep an EDIT and a DELETE cell (rows=%s edit=%s delete=%s)'
                                 % (tag, ed.get('rowsN'), ed.get('editCells'), ed.get('delCells')))
                elif not ed.get('delWired') or ed.get('editOpened') != 1:
                    fails.append('%s: the TABLE EDIT cell should open the edit window (opened=%s) and DELETE should be wired (wired=%s)'
                                 % (tag, ed.get('editOpened'), ed.get('delWired')))
        jp = st.get('jump') or {}
        _errs(tag + ' ANALYTICS jump', jp, fails)
        if jp.get('threw'):
            fails.append('%s ANALYTICS jump: %s' % (tag, _first(jp['threw'])))
        else:
            if jp.get('analyticsShown') != 'analytics':
                fails.append('%s: the ANALYTICS tab did not open before the jump (activeTab=%r)'
                             % (tag, jp.get('analyticsShown')))
            if jp.get('tab') != 'home' or jp.get('view') != 'table' or not jp.get('tableShown'):
                fails.append('%s: the ANALYTICS calendar jump did not land on the LEDGER table (tab=%r view=%r table=%s)'
                             % (tag, jp.get('tab'), jp.get('view'), jp.get('tableShown')))
            # the jump flashes the trades that CLOSED that day (owner decision 2, LEDGER shared parts round 1)
            want_flash = len([t for t in T if _close_day(t) == JUMP_DAY])
            if jp.get('flashed') != want_flash:
                fails.append('%s: the jump to %s flashed %s rows, expected that day\'s %d trades'
                             % (tag, JUMP_DAY, jp.get('flashed'), want_flash))
            if not jp.get('dayHeader'):
                fails.append('%s: the LEDGER table has no day header for %s after the jump' % (tag, JUMP_DAY))
            on_day = {t['id']: t['symbol'] for t in T if t['date'] == JUMP_DAY}
            if jp.get('jumpRow') not in on_day:
                fails.append('%s: after the jump to %s no flashed row to click was found (%r)' % (tag, JUMP_DAY, jp.get('jumpRow')))
            elif jp.get('jumpPanel') != jp.get('jumpRow') or jp.get('jumpSym') != on_day[jp['jumpRow']]:
                fails.append('%s: clicking the flashed row %s after the jump opened %r showing %r in the trade panel'
                             % (tag, jp.get('jumpRow'), jp.get('jumpPanel'), jp.get('jumpSym')))
        Tm = {t['id']: t for t in T}
        # 12. the EQUITY | P&L switch under the chart
        cm = st.get('chartMode') or {}
        _errs(tag + ' EQUITY | P&L switch', cm, fails)
        if cm.get('threw'):
            fails.append('%s EQUITY | P&L switch: %s' % (tag, _first(cm['threw'])))
        elif not cm.get('eqBtn') or not cm.get('pnlBtn'):
            fails.append('%s: the chart foot lost a half of the EQUITY | P&L switch (EQUITY=%s P&L=%s)' % (tag, cm.get('eqBtn'), cm.get('pnlBtn')))
        else:
            if not cm.get('eqOn0') or cm.get('pnlOn0') or 'account balance' not in (cm.get('cap0') or ''):
                fails.append('%s: the chart does not start on EQUITY (EQUITY pressed=%s, P&L pressed=%s, caption %r)'
                             % (tag, cm.get('eqOn0'), cm.get('pnlOn0'), cm.get('cap0')))
            if cm.get('modeAfterPnl') != 'pnl' or not cm.get('pnlOn1') or cm.get('eqOn1') or 'closed trades' not in (cm.get('cap1') or ''):
                fails.append('%s: a click on P&L did not switch the chart to P&L (mode=%r, P&L pressed=%s, EQUITY pressed=%s, caption %r)'
                             % (tag, cm.get('modeAfterPnl'), cm.get('pnlOn1'), cm.get('eqOn1'), cm.get('cap1')))
            if cm.get('modeAfterEq') != 'equity' or not cm.get('eqOn2') or cm.get('pnlOn2') or 'account balance' not in (cm.get('cap2') or ''):
                fails.append('%s: a click on EQUITY did not switch the chart back (mode=%r, EQUITY pressed=%s, P&L pressed=%s, caption %r)'
                             % (tag, cm.get('modeAfterEq'), cm.get('eqOn2'), cm.get('pnlOn2'), cm.get('cap2')))
        # 13. the FULL table's ACCT / ACCT% columns and the trade panel's ACCT BALANCE / ACCT % rows
        ac = st.get('acct') or {}
        _errs(tag + ' ACCT columns', ac, fails)
        if ac.get('threw'):
            fails.append('%s ACCT columns: %s' % (tag, _first(ac['threw'])))
        else:
            if ac.get('heads') != ['ACCT', 'ACCT%']:
                fails.append('%s: the FULL table has the account columns %r, expected ACCT and ACCT%%' % (tag, ac.get('heads')))
            exp_all = expected_balances(T, LEDGER_EVENTS, None)
            _judge_acct_cells(tag, 'all accounts', ac.get('all'), exp_all, Tm, fails)
            if not ac.get('ntRow'):
                fails.append('%s: the account list has no NinjaTrader row to scope the board with' % tag)
            else:
                _judge_acct_cells(tag, 'the NinjaTrader account', ac.get('nt'), expected_balances(T, LEDGER_EVENTS, 'NinjaTrader'), Tm, fails)
            if ac.get('back') != ac.get('all'):
                fails.append('%s: after ALL accounts was tapped again the ACCT cells are not what they were before the scope (%r vs %r)'
                             % (tag, ac.get('back'), ac.get('all')))
            # FULL rows show NET: the money cell is the net, the gross figure is on no visible cell (only in the title), no GROSS column
            nt_ = Tm.get(KIT_TID) or {}
            nr = ac.get('netRow') or {}
            gross_txt = '$' + format(abs(nt_.get('grossPnl') or 0), ',.2f')
            if not nr:
                fails.append('%s: the FULL table has no row for %s' % (tag, KIT_TID))
            else:
                if nr.get('pnl') != _signed(nt_.get('pnl') or 0):
                    fails.append('%s: the FULL money cell of %s reads %r, expected its NET %s' % (tag, KIT_TID, nr.get('pnl'), _signed(nt_.get('pnl') or 0)))
                shown = [c for c in nr.get('cells') or [] if gross_txt in c]
                if nr.get('grossHead') or shown:
                    fails.append('%s: the FULL row of %s shows the gross figure %s (cells %r, a GROSS column: %s)' % (tag, KIT_TID, gross_txt, shown, nr.get('grossHead')))
                if 'gross' not in (nr.get('title') or ''):
                    fails.append('%s: the NET cell of %s has no gross / fees hover title (%r)' % (tag, KIT_TID, nr.get('title')))
            pn, ptid = ac.get('panel') or {}, ac.get('panelTrade')
            row = (ac.get('all') or {}).get(ptid) or {}
            if not pn or 'ACCT BALANCE' not in pn or 'ACCT %' not in pn:
                fails.append('%s: the trade panel of %s has no ACCT BALANCE / ACCT %% rows (%r)' % (tag, ptid, sorted(pn)))
            else:
                if pn['ACCT BALANCE'] != row.get('acct') or _cents(pn['ACCT BALANCE']) != int(round(exp_all.get(ptid, 0) * 100)):
                    fails.append('%s: the trade panel of %s says ACCT BALANCE %r, the FULL table says %r and the running balance is %s'
                                 % (tag, ptid, pn['ACCT BALANCE'], row.get('acct'), _usd(exp_all.get(ptid, 0))))
                if pn['ACCT %'] != row.get('pct'):
                    fails.append('%s: the trade panel of %s says ACCT %% %r, the FULL table says %r' % (tag, ptid, pn['ACCT %'], row.get('pct')))
            # LEDGER improvement 2: the panel's RULES row says which of the default rules this trade kept
            tt = next((x for x in T if x['id'] == ptid), None)
            if pn and tt is not None and pn.get('RULES') != _rules_text(tt):
                fails.append('%s: the trade panel of %s has RULES %r, expected %r' % (tag, ptid, pn.get('RULES'), _rules_text(tt)))
        # 14. the TF picker and the TAGS editor
        tg = st.get('tfTags') or {}
        _errs(tag + ' TF picker / TAGS editor', tg, fails)
        if tg.get('threw'):
            fails.append('%s TF picker / TAGS editor: %s' % (tag, _first(tg['threw'])))
        else:
            n_t = len(T)
            if tg.get('rows') != n_t or tg.get('tfBtns') != n_t or tg.get('tagCells') != n_t:
                fails.append('%s: the FULL table has %s rows, %s TF picker buttons and %s tag editors, expected %d of each'
                             % (tag, tg.get('rows'), tg.get('tfBtns'), tg.get('tagCells'), n_t))
            want_tf = sorted(re.sub(r'[^A-Za-z0-9]', '', x) for x in str(Tm[I['tid']].get('timeframe') or '').split(',') if x.strip())
            if tg.get('tfLabel') != ' + '.join(x.strip() for x in str(Tm[I['tid']].get('timeframe') or '').split(',') if x.strip()):
                fails.append('%s: the TF button of %s reads %r, expected the trade\'s timeframes %r' % (tag, I['tid'], tg.get('tfLabel'), want_tf))
            if not tg.get('popOpen') or (tg.get('popChips') or 0) < 5:
                fails.append('%s: a click on the TF button did not open its picker (open=%s, %s chips)' % (tag, tg.get('popOpen'), tg.get('popChips')))
            elif sorted(tg.get('popOn') or []) != want_tf:
                fails.append('%s: the TF picker ticks %r for %s, expected %r' % (tag, tg.get('popOn'), I['tid'], want_tf))
            if tg.get('panelOpenedByTf') or tg.get('panelOpenedByTag'):
                fails.append('%s: a click on the TF button or the tag editor inside a row opened the trade panel as well' % tag)
            if tg.get('rowPick') != 'flex' or PROBE_TAG not in (tg.get('rowPickBtns') or []):
                fails.append('%s: a click on the tag editor of a FULL row did not open its picker with the tag %s (display=%r, buttons %r)'
                             % (tag, PROBE_TAG, tg.get('rowPick'), tg.get('rowPickBtns')))
            if not tg.get('panelTags'):
                fails.append('%s: the open trade panel has no tag editor' % tag)
            elif tg.get('panelPick') != 'flex' or PROBE_TAG not in (tg.get('panelPickBtns') or []) or not tg.get('panelStillOpen'):
                fails.append('%s: a click on the tag editor in the trade panel did not open its picker with the tag %s (display=%r, buttons %r, panel open=%s)'
                             % (tag, PROBE_TAG, tg.get('panelPick'), tg.get('panelPickBtns'), tg.get('panelStillOpen')))
        # 15. the toolbar buttons ADD DEPOSIT / SCAN DUPLICATES / OPEN ALL
        tb = st.get('toolbar') or {}
        _errs(tag + ' toolbar buttons', tb, fails)
        if tb.get('threw'):
            fails.append('%s toolbar buttons: %s' % (tag, _first(tb['threw'])))
        else:
            if I['vp'] == 'phone' and tb.get('toggle') != 'none' and tb.get('toolsBox') in (None, 'none'):
                fails.append('%s: the TOOLS button on a phone did not show the tools (box display=%r)' % (tag, tb.get('toolsBox')))
            asked = tb.get('asked') or []
            if not tb.get('addBtn'):
                fails.append('%s: there is no ADD DEPOSIT button' % tag)
            elif len(asked) != 3 or not re.search('date', asked[0], re.I) or not re.search('amount', asked[1], re.I) \
                    or not re.search('descr', asked[2], re.I):
                fails.append('%s: ADD DEPOSIT asked %r, expected three questions (date, amount, description)' % (tag, asked))
            else:
                add = tb.get('added') or []
                if tb.get('ledger1') != (tb.get('ledger0') or 0) + 1 or len(add) != 1 or add[0].get('date') != STUB_DEPOSIT['date'] \
                        or float(add[0].get('amount') or 0) != float(STUB_DEPOSIT['amount']):
                    fails.append('%s: ADD DEPOSIT answered %r did not add that deposit (events %s -> %s, new: %r)'
                                 % (tag, STUB_DEPOSIT, tb.get('ledger0'), tb.get('ledger1'), add))
                elif tb.get('dep1') != (tb.get('dep0') or 0) + 1 or '$500.00' not in (tb.get('newRow') or '') or 'DEPOSIT' not in (tb.get('newRow') or ''):
                    fails.append('%s: ADD DEPOSIT added the event but the list shows %s deposit rows (was %s), new row %r'
                                 % (tag, tb.get('dep1'), tb.get('dep0'), tb.get('newRow')))
            if not tb.get('scanBtn'):
                fails.append('%s: there is no SCAN DUPLICATES button' % tag)
            elif not any('No duplicate trades found' in a for a in (tb.get('scanAlerts') or [])) or tb.get('scanWindowNoPair'):
                fails.append('%s: SCAN DUPLICATES on a journal with no duplicate did not say so (alerts %r, window pairs %s)'
                             % (tag, tb.get('scanAlerts'), tb.get('scanWindowNoPair')))
            elif tb.get('dupePairs') != 1 or tb.get('dupeAlerts') or not tb.get('dupeDone') or not tb.get('dupeClosed'):
                fails.append('%s: SCAN DUPLICATES with one duplicate pair drew %s pair(s) (alerts %r, DONE button=%s, closed again=%s), expected its window with one pair'
                             % (tag, tb.get('dupePairs'), tb.get('dupeAlerts'), tb.get('dupeDone'), tb.get('dupeClosed')))
            urls_all = sorted({t['chartUrl'] for t in T if t.get('chartUrl')})
            urls_short = sorted({t['chartUrl'] for t in T if t.get('chartUrl') and t['type'] == 'SHORT'})
            if not tb.get('openBtn'):
                fails.append('%s: there is no OPEN ALL button' % tag)
            else:
                if sorted(tb.get('openedAll') or []) != urls_all or len(tb.get('openedAll') or []) != len(urls_all):
                    fails.append('%s: OPEN ALL opened %r, expected one window per chart link in the view: %r' % (tag, tb.get('openedAll'), urls_all))
                if sorted(tb.get('openedShort') or []) != urls_short:
                    fails.append('%s: OPEN ALL with only SHORT trades shown opened %r, expected %r' % (tag, tb.get('openedShort'), urls_short))
                if tb.get('openedStocks') or not any('No chart links' in a for a in (tb.get('alertsStocks') or [])):
                    fails.append('%s: OPEN ALL with only STOCKS shown (no chart link) opened %r and alerted %r, expected no window and the "No chart links" alert'
                                 % (tag, tb.get('openedStocks'), tb.get('alertsStocks')))
        # 16. SETTINGS > TRADING LOG > DAILY LOSS LIMIT ($) (the laptop run): 750 + SAVE writes prefs.dailyStop and el_prefs, the box shows it when
        #     Settings is reopened, a blank box or 0 + SAVE clears it to null
        if I.get('settings'):
            bk = st.get('bookDay') or {}
            _errs(tag + ' book day on REAL', bk, fails)
            # LEDGER UI r2 (item 27): 'You +$X · BOOK #N +$Y · paper' - the open part and 'not counted' moved into the title
            want_bk = 'You %s · BOOK #463 +$420.00 · paper' % (bk.get('you') or '?')
            if bk.get('threw'):
                fails.append('%s book day on REAL: %s' % (tag, _first(bk['threw'])))
            elif bk.get('txt') != want_bk or not bk.get('inAcct'):
                fails.append('%s: the NT8 book day line under the accounts reads %r (inside the accounts: %s), expected %r'
                             % (tag, bk.get('txt'), bk.get('inAcct'), want_bk))
            elif not bk.get('hidden') or not bk.get('oldDay'):
                fails.append('%s: the NT8 book day line still shows when Settings hides it (%s) or when its figure is from another day (%s)'
                             % (tag, not bk.get('hidden'), not bk.get('oldDay')))
            ds = st.get('dailyStop') or {}
            _errs(tag + ' Settings daily loss limit', ds, fails)
            if ds.get('threw'):
                fails.append('%s Settings daily loss limit: %s' % (tag, _first(ds['threw'])))
            elif not ds.get('card'):
                fails.append('%s: SETTINGS > TRADING LOG has no DAILY LOSS LIMIT ($) card with its box (#set-daily-stop) and SAVE (#save-daily-stop)' % tag)
            else:
                if ds.get('start') != '':
                    fails.append('%s: the daily loss limit box starts as %r with no limit set, expected it blank' % (tag, ds.get('start')))
                if not ds.get('saved750') or ds.get('p750') != '750' or ds.get('l750') != '750':
                    fails.append('%s: typing 750 and SAVE left prefs.dailyStop = %s and the stored el_prefs dailyStop = %s, expected 750 in both'
                                 % (tag, ds.get('p750'), ds.get('l750')))
                if ds.get('tick') != 'inline':
                    fails.append('%s: SAVE showed no saved tick (#daily-stop-saved display %r)' % (tag, ds.get('tick')))
                if ds.get('reopen') != '750':
                    fails.append('%s: Settings reopened with the daily loss limit box reading %r, expected the saved 750' % (tag, ds.get('reopen')))
                if not ds.get('savedBlank') or ds.get('pBlank') != 'null' or ds.get('lBlank') != 'null':
                    fails.append('%s: a blank box and SAVE left prefs.dailyStop = %s and the stored el_prefs dailyStop = %s, expected null in both'
                                 % (tag, ds.get('pBlank'), ds.get('lBlank')))
                if not ds.get('savedZero') or ds.get('pZero') != 'null' or ds.get('lZero') != 'null':
                    fails.append('%s: 0 and SAVE left prefs.dailyStop = %s and the stored el_prefs dailyStop = %s, expected null in both (0 or less = off)'
                                 % (tag, ds.get('pZero'), ds.get('lZero')))
        # 18. TOOLS > IMAGE (the laptop and the phone run): one click hands over ONE PNG Blob of a real size under ONE download name, nothing
        #     alerts, and the picture holds the chart, redrawn at the picture's width (_judge_image_chart)
        if I.get('image'):
            im = st.get('image') or {}
            _errs(tag + ' TOOLS > IMAGE', im, fails)
            if im.get('threw'):
                fails.append('%s TOOLS > IMAGE: %s' % (tag, _first(im['threw'])))
            elif not im.get('chart'):
                fails.append('%s: there is no chart on REAL to make the TOOLS > IMAGE picture from' % tag)
            elif not im.get('btn') or not im.get('btnShown'):
                fails.append('%s: TOOLS has no IMAGE button on show (#hm-export-png found=%s, drawn=%s)' % (tag, im.get('btn'), im.get('btnShown')))
            else:
                bl, nmz, al = im.get('blobs') or [], im.get('names') or [], im.get('alerts') or []
                if not bl:
                    fails.append('%s: a click on TOOLS > IMAGE handed no file over (no Blob reached URL.createObjectURL within 6 s; alerts %r)' % (tag, al))
                elif len(bl) != 1 or bl[0].get('type') != 'image/png' or (bl[0].get('size') or 0) <= IMAGE_MIN_BYTES:
                    fails.append('%s: TOOLS > IMAGE handed over %r, expected ONE image/png Blob of more than %d bytes' % (tag, bl, IMAGE_MIN_BYTES))
                if bl and (len(nmz) != 1 or not re.match(IMAGE_NAME_RE, nmz[0])):
                    fails.append('%s: TOOLS > IMAGE saved under the download name(s) %r, expected ONE matching %s' % (tag, nmz, IMAGE_NAME_RE))
                if al:
                    fails.append('%s: TOOLS > IMAGE alerted %r - the picture could not be made' % (tag, al))
                # the picture itself, decoded in the page and drawn at 250 x 138: a PNG of the right size can still be a blank canvas
                if bl and (im.get('decodeErr') or im.get('ink') is None):
                    fails.append('%s: the TOOLS > IMAGE picture could not be decoded in the page (%s)' % (tag, im.get('decodeErr') or 'no reading'))
                elif bl and im['ink'] < IMAGE_MIN_INK:
                    fails.append('%s: the TOOLS > IMAGE picture is blank - %.1f%% of its pixels (%s decoded, drawn at 250 x 138) differ from its background, '
                                 'expected at least %.0f%% for the words, numbers and chart of the board' % (tag, im['ink'] * 100, im.get('bmp'), IMAGE_MIN_INK * 100))
                _judge_image_chart(tag, im, bool(bl), fails)

    of, ou = _judge_flag(data.get('flag'), data, data_obj)
    fails += of
    unfinished += ou
    pf, pu = _judge_panels(data.get('panels'), data_obj)
    fails += pf
    unfinished += pu
    wf, wu = _judge_widths(data.get('widths'), data_obj)
    fails += wf
    unfinished += wu
    kf, ku = _judge_kit(data.get('widths'))
    fails += kf
    unfinished += ku
    ff, fu = _judge_folds(data.get('folds'))
    fails += ff
    unfinished += fu
    if fails:
        return FAIL, fails, notes, data, True
    if unfinished:
        return INCONCLUSIVE, unfinished, notes, data, True
    return PASS, [], notes, data, False


def _report(t0, attempt, may_retry, chrome, root, alt_index):
    verdict, msgs, notes, data, retry = attempt
    first = None
    if verdict != PASS and retry and may_retry:
        first = (verdict, msgs)
        print('HOMEPROBE: attempt 1 did not pass, retrying once before blocking -- %s'
              % ('; '.join(msgs[:2]) or 'no detail'))
        verdict, msgs, notes, data, retry = _attempt(chrome, root, alt_index)
    elapsed = time.time() - t0
    data = data or {}
    if verdict == INCONCLUSIVE:
        print('HOMEPROBE: INCONCLUSIVE -- %s' % ('; '.join(msgs[:3]) if msgs else 'no detail'))
        return INCONCLUSIVE
    if verdict == FAIL:
        print('HOMEPROBE: FAIL (VERSION=%s, %.1fs%s, %d problem(s))'
              % (data.get('VERSION'), elapsed, ', both attempts' if first else '', len(msgs)))
        seen = set()
        for f in msgs:
            if f not in seen and len(seen) < (10 ** 6 if os.environ.get('PROBE_SHOW_ALL') else 25):
                seen.add(f)
                print('  - ' + f)
        if len(set(msgs)) > 25:
            print('  - ... %d more' % (len(set(msgs)) - 25))
        for n in notes[:6]:
            print('  note: ' + n)
        return FAIL
    inter = data.get('inter') or {}
    zl = ((inter.get('laptop') or {}).get('steps') or {}).get('zoom') or {}
    n_wide = sum(len((v or {}).get('widths') or {}) for v in (((data.get('widths') or {}).get('widths')) or {}).values())
    print('HOMEPROBE: PASS (VERSION=%s, %d cases + %d ?oldboards=1 cases + %d interaction runs + %d trade panel cases + %d width samples + %d fold reload runs, %.1fs)'
          % (data.get('VERSION'), len(data.get('cases') or {}), len(((data.get('flag') or {}).get('cases')) or {}),
             len(inter), len(((data.get('panels') or {}).get('panels')) or {}), n_wide,
             len(((data.get('folds') or {}).get('folds')) or {}), elapsed))
    if first:
        print('  FLAKE: attempt 1 did not pass on this same file, the retry did. It said:')
        for f in first[1][:4]:
            print('    - ' + f)
    if os.environ.get('HOMEPROBE_VERBOSE'):
        print('  laptop chart after DAY: %s' % zl.get('infoDay'))
    for n in notes[:6]:
        print('  note: ' + n)
    return PASS


def selftest(only=None):
    """Exit 0 when the gate FAILS every MUTANT of the current index.html and PASSES the real file;
    1 when any expectation breaks; 2 when a mutant cannot be built (its anchor moved).
    `only` (a list of mutant names, --only): run just those and print a caught / NOT caught line for each; the run on the real file is
    left out (run the probe by hand for that)."""
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = io.open(os.path.join(root, 'index.html'), encoding='utf-8', newline='').read()
    t0 = time.time()
    tmpdir = tempfile.mkdtemp(prefix='homeprobe-selftest-')
    bad = []
    muts = [m for m in MUTANTS if m[0] in only] if only else MUTANTS
    try:
        for name, anchor, repl, why in muts:
            n = src.count(anchor)
            if n != 1:
                print('SELFTEST: INCONCLUSIVE -- mutant %r cannot be built: its anchor appears %d times in '
                      'index.html (expected once). Update MUTANTS in tools/home_render_probe.py: %r'
                      % (name, n, anchor))
                return INCONCLUSIVE
            path = os.path.join(tmpdir, 'index_%s.html' % name)
            io.open(path, 'w', encoding='utf-8', newline='').write(src.replace(anchor, repl))
            print('-- mutant %s (%s): expect FAIL' % (name, why))
            code = main(['--file', path, '--no-retry'])
            if code == INCONCLUSIVE:          # a Chrome hiccup is not a verdict: look once more (a PASS is never retried into a FAIL)
                print('   (inconclusive - looking once more)')
                code = main(['--file', path, '--no-retry'])
            if only:
                print('SELFTEST --only: mutant %s: %s (exit %d)' % (name, 'caught' if code == FAIL else 'NOT caught', code))
            if code != FAIL:
                bad.append('mutant %s was NOT caught (exit %d) -- the gate has gone blind to: %s'
                           % (name, code, why))
        if not only:
            print('-- current index.html: expect PASS')
            code = main([])
            if code != PASS:
                bad.append('current index.html did not PASS (exit %d)' % code)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if bad:
        print('SELFTEST: FAIL (%.1fs)' % (time.time() - t0))
        for b in bad:
            print('  - ' + b)
        return FAIL
    if only:
        print('SELFTEST: PASS -- gate caught %d/%d of the chosen broken builds (%.1fs; the real file was not run)'
              % (len(muts), len(muts), time.time() - t0))
        return PASS
    print('SELFTEST: PASS -- gate caught %d/%d broken builds and passed the current one (%.1fs)'
          % (len(MUTANTS), len(MUTANTS), time.time() - t0))
    return PASS


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--file', default=None, help='gate this file as if it were index.html')
    ap.add_argument('--no-retry', action='store_true', help='do not re-render a failed attempt')
    ap.add_argument('--part', default=None, help='K/N: this part of the page loads, one Chrome at a time; the last part judges all (tools/page_parts.py)')
    ap.add_argument('--selftest', action='store_true',
                    help='assert FAIL on every MUTANT of index.html, then PASS on the real file')
    ap.add_argument('--only', default=None, metavar='NAME[,NAME...]',
                    help='with --selftest: run only these mutants (comma separated) and print a caught / NOT caught line for each')
    args = ap.parse_args(argv)
    only = None
    if args.only is not None:
        if not args.selftest:
            ap.error('--only goes with --selftest')
        only = [x.strip() for x in args.only.split(',') if x.strip()]
        known = [m[0] for m in MUTANTS]
        bad_names = [x for x in only if x not in known]
        if not only or bad_names:
            ap.error('unknown mutant name(s) %s; known mutants: %s' % (', '.join(bad_names) or '(none given)', ', '.join(known)))
    if args.selftest:
        return selftest(only)
    t0 = time.time()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alt_index = os.path.abspath(args.file) if args.file else None
    if alt_index and not os.path.isfile(alt_index):
        print('HOMEPROBE: INCONCLUSIVE -- --file not found: %s' % alt_index)
        return INCONCLUSIVE
    chrome = find_chrome()
    if not chrome:
        print('HOMEPROBE: INCONCLUSIVE -- Chrome not found')
        return INCONCLUSIVE
    part = page_parts.split(args.part)
    res = _attempt(chrome, root, alt_index, part)
    if part and part[0] < part[1] and res[0] == PASS:
        print('HOMEPROBE: PASS (part %d drawn in %.1fs, part %d judges it)' % (part[0], time.time() - t0, part[1]))
        return PASS
    return _report(t0, res, not args.no_retry, chrome, root, alt_index)


if __name__ == '__main__':
    try:   # any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kill_on_exit
        kill_on_exit.install()
    except Exception:
        pass
    sys.exit(main())
