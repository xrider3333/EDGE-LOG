#!/usr/bin/env python3
"""
tools/paper_render_probe.py -- render gate for the PAPER and PAPER * boards.

WHY THIS EXISTS
---------------
tools/preflight_boot.py proves index.html BOOTS. tools/studies_render_probe.py proves
COMPARE > STUDIES renders. Neither enters the PAPER branch of renderApp, which is one
of the largest views in the file -- and on 2026-08-26 a change to it shipped a
mismatched paren that the boot gate happily reported as PASS right up until the app
white-screened. Same lesson as the studies probe, different view.

WHAT IT DOES
------------
Serves the repo over loopback, loads index.html in an iframe, seeds the board with a
REAL captured fixture (tools/fixtures/paper_board.json -- 87 trades, 13 daily reports,
the NinjaTrader backtest-match doc and a bridge snapshot), then forces the PAPER view
and re-renders it once per control combination. No Firebase sign-in is needed: the
board reads window._paperTrades / _paperReports / _ntBtMatch, and the fixture supplies
all three.

WHAT IT ASSERTS
---------------
  * every case renders without throwing, on BOTH the PAPER and PAPER * layouts
  * every LEGS-table row carries exactly as many cells as the table has headings
    (the v73.190 nested-<td> lesson: a wrong cell count shifts every figure one
    column right under the wrong heading, and the ROW count stays correct)
  * COLUMNS: KEY genuinely shows fewer columns than ALL, and the rows follow the head
  * ARCHIVED LEGS DO NOT LEAK. With SHOW ARCHIVED off, no trade row may belong to a
    leg declared archived:true -- the defect the owner hit on 2026-08-26, where a
    retired leg had no row to switch off yet kept 13 trades in the table, the curve,
    the calendar and the board totals. With SHOW ARCHIVED on, they must come back.
  * NO RED NinjaTrader CROSS ON A LEG NinjaTrader DOES NOT RUN. A red cross means
    "NinjaTrader was running this and refused the trade"; on a leg with no `nt` field
    nothing was ever going to take it, so the claim is unmakeable.
  * the crown is the "Champion" line of a strategy row (board 193, 11-30): on exactly the legs declared crown:true and nowhere else
  * sorting by every sortable column renders, and never changes the row count
  * the board never silently empties
  * LEDGER step 3 (owner 2026-10-03), PAPER * layout: the all-time trade count shown equals the stored
    trade count; the big NET equals the listed strategies total equals the end of the bold line; the
    Other / shadow group has its own subtotal and is NOT in the big number (also with its trades switched
    on in the table); alarms that live in closed cards also show as chips in the hero
  * LEDGER step 4 (owner 2026-10-05), PAPER * layout: the hero is the shared one (same parts as REAL: label, big
    number, today line, range line, chips), labelled BOOK #463 - NT8 futures paper, with the warning chips inside
    it (since step 12: in the status line directly under it, the chip row empty); ONE pill row TODAY 1W 1M 3M YTD
    ALL (counted back from today) replaces the old 1W / 1M / All tabs and the Today / All time switch, and every
    pill moves the big number, the bold line, the stats, the calendar, the trade list and the strategy rows
    together; ALL is the old all-time figure
  * LEDGER step 5 (owner 2026-10-05): the curve is the shared ledgerChartRender - drawn at least 200 px tall on the
    laptop, with dates and a price scale, one faint line per shown book leg and a legend for them; the LAST point is
    the big number; a mouse hover and a finger drag write the hero number and the range line, and leaving puts them back
  * LEDGER steps 6, 7 and 10 (owner plan 2026-10-05; MANAGER 2026-10-06), PAPER * layout, each checked against a
    recomputation from the FIXTURE (the counted trades: book legs at their weights, closed, in the range, walked in the
    order they closed) and never against a number read off the page:
      - STATS: the four shared tiles in order (win rate, profit factor, max drawdown, trades) replace the ten-cell grid;
        drawdown is a POSITIVE dollar amount equal to the recomputation; the More stats fold opens with Returns, Risk, Mix
        and "Strategy vs control", holds every value the old grid showed (average trade / win / loss, best / worst day,
        green days, drawdown) and is remembered per browser; a range with no counted trades reads -- (the shared strip)
      - CALENDAR: the shared month calendar - a month's total and trade count equal the fixture's, a WEEK column, amber
        caveat days (roll splice / ORB look-ahead), the month arrows and the fold remembered per browser, and a day tap
        selects the rows that CLOSED that day (a trade entered weeks earlier included)
      - STRATEGY LIST: ONE flat shared list since change log 93.31 (11-30), the book legs first, the shadow legs with their own
        switch, then Forward tests & controls / Other / shadow / Retired (folds, closed); the BOOK group total equals the big number; every row is named family + run number (the SAME number the
        trades and the chart use for it), has a
        live-state dot, a signed P&L with an arrow and a switch; flipping a BOOK switch moves the big number, the chart
        end, the tiles, the calendar, the list and the trade list together, a not-counted strategy's switch only lists its
        trades; a row tap does what its switch does
      - PHONE (375 x 812): the trade list starts within one screen of the board top, the strategy list sits BELOW it with
        one line per row, the folds are closed and the page never scrolls sideways
      - ?oldboards=1 (a flag that changes nothing any more) draws the SAME board as the plain page: the shared tiles, strategy list and
        trade list frame, the same markup tree and css digests, none of the removed previous board's markers
  * LEDGER step 8 (owner plan 2026-10-05; MANAGER 2026-10-06), NT8 PAPER: the trades list is the shared trade list frame
    (ledgerTradeListHtml), each check recomputed from the FIXTURE (the rows the board lists, the New York day a trade closed,
    the money a row shows, the hold in seconds) and never read off the page:
      - ONE frame [data-lglist-frame="nt8"]: the count (shown / total), the five shared chips, the strategies in the one Filter menu
        (change log 93.41, 11-30: a menu with tick boxes, not a chip per family) and a tick there filters the list,
        LIST | TABLE (a phone opens on LIST; remembered per board), the search box (keeps its cursor); every chip lists what the
        fixture says, WINS and LOSSES leave out a $0 trade
      - day headers newest CLOSE day first, each day net signed, coloured and equal to the sum of its counted rows; a trade still
        open sits in its own OPEN NOW block, in no day and no total
      - one visible tick box on every row at every width, one tick for every row shown; OPEN N CHARTS counts the ticks and hands the
        gallery exactly the ticked trades in list order; ticks on rows a filter hides drop out; a calendar day tap ticks that
        day's rows and scrolls to its header, also for a day older than the 200-row limit (the list stops at the END of a day)
      - a row click records the trade id (the trade panel is step 9) and never touches a tick box or the CHART cell
      - a strategy without a listed row reads family + #run number (ORB #257), as in the strategy list; the hold time reads in
        minutes and hours (the runner writes epoch SECONDS)
      - the PAGE never scrolls sideways (scrollWidth <= innerWidth, no tolerance) at 375, 601, 700, 800, 1000 and 1366 px, in LIST
        and in TABLE; a phone row is five cells; the phone TABLE fits its own box; the phone list starts no lower than 797 px
        under the board top
      - the old trades table (#ptrades-wrap) is nowhere in the page; no console.error or throw in any case
  * LEDGER step 9 (owner plan 2026-10-05; decision 6: a row click opens the panel), NT8 PAPER: TRADING-LOG's shared TRADE PANEL
    (ledgerTradePanelOpen) opens from a row of the list, each expectation recomputed from the FIXTURE:
      - on a laptop (1366x768) and a phone (375x812), in glass / paper / MONO (plus the LIST and the TABLE, and 600 px, still a bottom
        sheet): a click on a row opens a right-hand panel (laptop) or a bottom sheet (phone) tied to THAT trade id - the strategy with its
        run number, the side tag, the signed net coloured by lg-up / lg-down, the date and entry -> exit time, the size; slots in the order
        head, chart, numbers, notes, actions; in <body>, never inside #app
      - the numbers slot: entry, exit, size, hold time (the shared durStr on epoch SECONDS), points, net, SLIP, delta $ (from an injected
        NinjaTrader match), CUM (the counted trades in close order), and what the record carries (engine size, source, gate); the notes slot
        is READ-ONLY (it says NT8 keeps no notes) and shows the record reason / exit reason lines and the look-ahead warning; the actions
        slot holds OPEN IN GALLERY (it ticks the trade first) and the EL / NT / TV chips, nothing destructive; the chart slot draws the
        bars with its TRADE / FULL / minus / plus / PNG chips and EXPAND opens the full viewer; with no PC it says it could not load them
      - a tick box, the label round it, the CHART pill or a button inside a row never opens the panel; the OPEN NOW row opens one marked
        OPEN with no net and its exit read as open
      - the open trade survives a search, a chip (even one that takes the trade out of the list), LIST | TABLE and a redraw of the whole
        board, and never shows another trade; it closes by itself when the trade leaves the board rows (strategy switched off, a narrower
        range) and when the board is left
      - Esc, a tap outside and the close button close it, a tap inside does not; CLOSED = no .lg-panel node, the page exactly as wide and
        tall as before and <body> holding the same elements
      - in MONO no colour in the panel carries a hue; the PAGE never scrolls sideways at 375, 601, 700, 800, 1000 and 1366 px with the
        panel open or closed; no console.error or throw
    The BARS KEY (step 9 follow-up, case 'chartkey' in its own frame): a trade's bars are cached under the trade's own id, never under its
    place in the list. A stubbed PC answers every get_bars with bars whose price level belongs to the trade asked for; the CHART pill viewer
    and the OPEN N CHARTS gallery are then opened after a chip, a search, a LIST | TABLE switch and a header re-sort, and the price axis of
    every chart the page DREW must sit on that trade's own level (the gallery must hold exactly the ticked trades). Since 12-12 (change
    log 95.53) the CHART pill opens the chart platform: it must open on the trade and market of the row, name it, and close; the bars key
    of the single-trade viewer is then judged behind ?oldchart=1, which still draws it
  * LEDGER step 11 (owner plan 2026-10-05; MANAGER 2026-10-06), NT8 PAPER: ONE page order, the board own sections as closed folds, ONE set of breakpoints
    (contract section 5b), every expectation recomputed from the FIXTURE or read off the live DOM, never from a number kept here:
      - the section markers [data-p2sec] run in the fixed order hero, range pills, chart, tiles, More stats, calendar, strategy list, trades, then the own
        folds (10s capture, NinjaTrader detail, cross-engine, gate audit, daily reports): strictly top to bottom at every width below 1100 px (the list
        is a fold between the calendar and the trades); from 1100 px the sidebar layout of step 12 below; no section is missing, empty or outside
        the board (the constants TOP_SECTIONS*, SIDE_SECTIONS_WIDE and KPI_SECTIONS_WIDE hold today's order)
      - the STATUS fold (the hero chips row; since step 12 the status line under the hero, a section of its own) and every own fold: closed to
        start (the strategy list fold is open above 600 px, closed on a phone), ONE summary line (<= 20 px tall, not cut, no stray markup), opens
        on a click and shows its content, closes again, and the choice is stored in localStorage; the status summary keeps every warning count (a
        warning chip per token, the totals, Recon 9 / Fills 1 from the fixture), REFRESH stays on the line (never inside a closed fold) and a
        warning chip opens the card that explains it
      - REMEMBERED: a fresh page (a real reload of a frame) after every fold was opened shows them all open, and closed after they were all closed
      - ONE SET OF BREAKPOINTS: every media / container rule that names the board (.p2 / nt8) uses only 600 (601 is its other side), 740, 800, 920
        or 1100 px; a scan that saw no such rule fails; the calendar opens by default above 600 px, closed up to it
      - the phone list top (trades) is no lower than before the step (797 px under the board top); the page never scrolls sideways at 375 / 601 / 700 /
        800 / 1000 / 1366 px; in MONO the new chrome (fold rows, REFRESH, the pills row, the hero with the status chips) has no hue
      - ?oldboards=1 draws the same board as the plain page (the same markup tree and css digests, so the same page sections and folds)
      - static lint (tools/ledger_removed.py): none of the identifiers the clean-up removed is back in index.html
  * LEDGER step 12 (MANAGER 2026-10-07, ONE PAGE FRAME), NT8 PAPER: the board sits in TRADING-LOG's shared page frame (ledgerFrameHtml),
    every expectation read off the live DOM of each case or worked out from the case's own settings, never from a number kept here:
      - exactly one [data-lgframe="p2"]. Under 1100 px ONE column, at most 1320 px wide (computed max-width): the top block (hero, STATUS, tiles,
        chart with its pills, More stats, calendar), the list between the calendar and the trades, then the own folds
      - from 1100 px (owner 11-17, and board 198 of 11-30) a two-column grid over the full width of the page: a shaded sidebar on the LEFT with the
        hero, the status line, the strategy list, More stats and the own folds, sticky and scrolling inside its own box, never taller than the
        window; in the main column the KPI row [data-lgframe-kpis] (the tiles as ONE row), then the top block (the chart, the calendar), then the
        trades; the sidebar starts level with the KPI row; no drag bar [data-p2side] any more
      - ONE status line [data-lgstatus="p2"] directly under the hero (above the pills) holds the status fold - every step 11 check of it (closed
        to start, one summary line, REFRESH on the line, a warning chip opens its card, remembered) reads it there - and the hero chip row is EMPTY
      - ONE controls row with the chart (range pills, chart toggles, legend), above the chart on a laptop. The caption line under the chart is gone
        (board 209, 12-01): its words are the hover of the ALL pill and must say what the chart draws (every line solid since board 183)
      - ONE Filters row [data-lgfilters="p2"], the first thing in the More fold of the strategy list: closed to start, its summary names the case's choices (Both / Raw /
        ML, the family, the sort, Baselines only), every old control inside it ([data-pkind] x3, [data-pfam], [data-lsort] x3, [data-pbase]);
        a click opens it (el_lg_filters_p2 = 1, every control drawn, each tray one line), Baselines only works from the open row (the board
        redraws, the row stays open), a second click closes it (0), and open / closed is remembered across a real reload
      - in MONO the status line, the chart row and the Filters row carry no hue
  * NT8 BOARD FIX (owner 2026-10-09, "nt8 paper trade tab is a hot mess"), each judged from the case's own bridge / window and the fixture:
      - NEEDS YOU: a bridge whose held_back list is not empty draws ONE alert banner directly between the hero and the status line, titled NEEDS YOU, with one
        line per held item (data-p2held = its short name: EdgeLogNOISE -> NOISE, EdgeLogENGUQ1m -> ENGU-Q; the record's own reason text when it gives one);
        an empty or missing held_back draws none
      - STATUS SENTENCE: the status summary is ONE plain sentence of whole tokens - "NinjaTrader is running R of N strateg(y|ies)" (N from the preflight roster,
        else the bridge list; red when none run or R < N), "K position(s) open", then ONE warning token ("W check(s) need(s) a look") or "all checks clear";
        it may wrap to two lines (34 px), a token is never cut (every token inside the summary box); the per-warning counts (Reconcile 9, Fills log 1,
        the live count, the gate) are in the tooltip of the status header and in the chips of its body
      - AUTO-RECOVER SWITCH: in the status header next to REFRESH, visible with every fold closed, "Auto-recover ON" / "OFF"; with night mode on it adds
        "NinjaTrader off for the night until HH:MM" (laptop) or "NT8 off till HH:MM" (phone, no sideways scroll); on a phone the sentence takes the full
        width and the switch + REFRESH sit on a second row, right-aligned
      - SYSTEM HEALTH: the 10s capture, NinjaTrader detail, cross-engine and gate audit folds sit inside ONE closed fold (summary "n of N need a look" /
        "all N clear", tooltip naming them); reports stays its own fold after it; a warning chip opens the health fold AND the card inside it
      - Forward tests & controls is closed to start (pref paperFwdOpen2): a click opens it, draws its rows and saves the choice
      - a trade closed by hand (exit_signal "Close", or the lane's manual_exit note) reads "closed by hand" in the trade panel notes
  * money colours FOLLOW THE THEME (owner decision 8, 2026-10-05): no fixed green / red hex on a money cell, and
    every headline money cell carries an arrow and a sign, every dense one a sign
  * BOOK (owner 2026-10-04): the big number is the BOOK #463 figure - exactly the legs of api/paper.py _BOOK at
    their weights (TTM x3), read from the source, never a list kept here - and equals the BOOK group total
    equals the end of the bold line; "Forward tests & controls" and "Other / shadow" carry labelled subtotals
    that are not in it, and their switches never move it; the hero says BOOK #463; with no report weights the
    board's fallback equals _BOOK

  * KEEPS AUDIT G5-G8 (MANAGER keeps-checklist audit, 2026-10-07), NT8 PAPER: four features that sat on the page with no check behind them,
    each recomputed from the FIXTURE (or the page's own source), never from a number kept here:
      - NinjaTrader detail fold (G5): its ROSTER line - "N/M Realtime" in the one-line read, the STRATEGY table (name, account, state, position)
        with the detail on - and its DEMO CASH figure, written the way the page writes money (cases nt-roster / nt-roster-detail, an injected
        bridge snapshot)
      - 10s capture fold (G6): the DATA FEED line is drawn ONCE, inside the fold, with each distinct warning of the newest report once and
        its shared-capture note, when the feed is degraded (case feed-degraded: warnings injected into the newest report); on a healthy feed
        (case feed-healthy: the warnings of the newest report cleared) there is no such line
      - roll marks (G7): the strategy-row bit "incl. $X roll artifact" (to the cent, only on the strategy that has roll trades), the ROLL
        badge on exactly the roll-splice trade rows, and the "Roll splice" line in the trade panel of such a trade (two injected roll trades
        of NOISE #422, one with its own record note; case roll-marks), none of it on a trade that is not a roll splice
      - strategy chips (G8): every chip an entry of PAPER_LEG_DEFS declares (read out of index.html) is on its own strategy row and on no other

The declarations (archived / crown / nt) are read out of index.html's own leg
definitions, so the probe compares what the source DECLARES against what the page
DRAWS rather than against a list that could drift.

Exit codes match preflight_boot.py: 0 PASS, 1 FAIL, 2 INCONCLUSIVE.

Usage:
  python tools/paper_render_probe.py                # gates this repo's index.html
  python tools/paper_render_probe.py --file X.html  # gates X as if it were index.html
  python tools/paper_render_probe.py --selftest     # renders deliberately broken copies of the current index.html (MUTANTS
                                                    # below) side by side, asserts FAIL on each - for the reason it names - and
                                                    # then PASS on the real file (a few minutes; wt.py ship runs the plain probe)
  python tools/paper_render_probe.py --selftest --only a,b  # just those mutants, no pass on the real file (quick work on a few checks)

Any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py, installed when the file is run as a script;
harmless where that file is absent).

Stdlib only, plus a subprocess call to local Chrome.
"""
import argparse
import concurrent.futures
import datetime
import http.server
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ledger_daily_check import DAILY_CHECK_JS, judge_daily, summary as daily_summary  # noqa: E402 (owner 11-21)

def _el_money(v, signed=False):
    """Python twin of index.html elMoney (calm-down item 6; pinned by tools/money_fmt_probe.py)."""
    n = float(v); a = abs(n)
    if a >= 999950: body = '$%.2fM' % (a / 1e6)
    elif a >= 1e5: body = '$%.1fk' % (a / 1e3)
    elif round(a, 2) >= 1000: body = '${:,}'.format(int(a + 0.5))
    else: body = '$%.2f' % a
    if body == '$0.00': return body
    return ('-' if n < 0 else ('+' if signed and n > 0 else '')) + body


def _el_money_tol(v):
    a = abs(v)
    return 5000.0 if a >= 999950 else 50.0 if a >= 1e5 else 0.5 if a >= 1000 else 0.02


PASS, FAIL, INCONCLUSIVE = 0, 1, 2
CASE_CFG = {}

# name -> {sub, prefs, win, ls, frame}
#   prefs -> written into localStorage augurPrefs
#   win   -> assigned onto the iframe window before renderApp (lens-style, unsaved state)
#   ls    -> extra localStorage items (the per-browser LEDGER fold / month choices) set before renderApp
#   frame -> which iframe renders it: 'f' (laptop, default), 'fp' (375 px phone), 'fo' (laptop with ?oldboards=1)
CASES = [
    ('base',            {'sub': 'paper',  'prefs': {}, 'win': {}}),
    ('cols-all',        {'sub': 'paper',  'prefs': {'paperCols': 'all'}, 'win': {}}),
    ('paper2',          {'sub': 'paper2', 'prefs': {}, 'win': {}}),
    ('paper2-cols-all', {'sub': 'paper2', 'prefs': {'paperCols': 'all'}, 'win': {}}),
    ('fam-NOISE',       {'sub': 'paper',  'prefs': {'paperFam': 'NOISE'}, 'win': {}}),
    ('fam-ENGUQ',       {'sub': 'paper',  'prefs': {'paperFam': 'ENGU-Q'}, 'win': {}}),
    # the ML kind lists forward tests only: that group is closed to start (NT8 board fix 10-09), so this case opens it for its rows
    ('kind-ML',         {'sub': 'paper',  'prefs': {'paperKind': 'ML'}, 'win': {'_paperFwdOpen': True}}),
    ('kind-RAW',        {'sub': 'paper',  'prefs': {'paperKind': 'RAW'}, 'win': {}}),
    ('baselines',       {'sub': 'paper',  'prefs': {'paperBaseOnly': True}, 'win': {}}),
    ('legs-off',        {'sub': 'paper',
                         'prefs': {'paperLegOff': ['ORB', 'ORB_H', 'ENGUQ_ER', 'ENGUQ_ER_H',
                                                   'ENGUQ_L50', 'NOISE_225']}, 'win': {}}),
    ('show-archived',   {'sub': 'paper',  'prefs': {'paperOtherOn': ['ENGUQ']}, 'win': {'_paperShowArchived': True}}),
    ('scope-today',     {'sub': 'paper',  'prefs': {}, 'win': {'_paperMatrixScope': 'TODAY'}}),
    ('reports-open',    {'sub': 'paper2', 'prefs': {}, 'win': {'_p2Open': {'reports': True}}}),
    ('detail-open',     {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_paperShowCfg': True}}),
    ('sort-net',        {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'net', '_legSortDir': 'desc'}}),
    ('sort-net-asc',    {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'net', '_legSortDir': 'asc'}}),
    ('sort-pf',         {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'pf', '_legSortDir': 'desc'}}),
    ('sort-pf-asc',     {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'pf', '_legSortDir': 'asc'}}),
    ('sort-ev',         {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'ev', '_legSortDir': 'desc'}}),
    ('sort-perday',     {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'perday', '_legSortDir': 'desc'}}),
    ('sort-perday-asc', {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'perday', '_legSortDir': 'asc'}}),
    ('sort-fwd',        {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'fwd', '_legSortDir': 'desc'}}),
    ('sort-bf',         {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'bf', '_legSortDir': 'desc'}}),
    ('sort-leg',        {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'leg', '_legSortDir': 'asc'}}),
    ('sort-win',        {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'win', '_legSortDir': 'desc'}}),
    ('sort-days',       {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'days', '_legSortDir': 'desc'}}),
    ('sort-last',       {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'last', '_legSortDir': 'desc'}}),
    ('sort-n',          {'sub': 'paper',  'prefs': {'paperCols': 'all'},
                         'win': {'_legSortCol': 'n', '_legSortDir': 'desc'}}),
    # NT GATE chip (top bar): a status snapshot older than 15 minutes must read '?', and a PARTIAL gate must still
    # show a stale model age. checked_at far in the past / far in the future stand for old / fresh.
    ('gate-old-snapshot', {'sub': 'paper',  'prefs': {},
                           'win': {'_ntBridge': {'checked_at': '2020-01-01 00:00:00',
                                                 'gate': {'up': True, 'legs': [{'leg': 'A', 'loaded': True}]}}}}),
    ('gate-partial-stale', {'sub': 'paper',  'prefs': {},
                            'win': {'_ntBridge': {'checked_at': '2099-01-01 00:00:00',
                                                  'gate': {'up': True, 'error': 'x', 'stale_days': 6,
                                                           'legs': [{'leg': 'A', 'loaded': True},
                                                                    {'leg': 'B', 'loaded': False}]}}}}),
    ('gate-fresh-green', {'sub': 'paper',  'prefs': {},
                          'win': {'_ntBridge': {'checked_at': '2099-01-01 00:00:00',
                                                'gate': {'up': True, 'stale_days': 0,
                                                         'legs': [{'leg': 'A', 'loaded': True}]}}}}),
    # LEDGER step 3: the Other / shadow group, its switches, the strategy-list total, and warnings in the hero
    ('other-open',      {'sub': 'paper2', 'prefs': {}, 'win': {'_paperOtherOpen': True}}),
    ('other-on',        {'sub': 'paper2', 'prefs': {'paperOtherOn': ['ORB_257', 'NOISE_H'], 'paperOtherOpen': True},
                         'win': {}}),
    # Forward tests & controls is closed to start (pref paperFwdOpen2, NT8 board fix 10-09): a stored closed choice and a stored open choice
    ('fwd-closed',      {'sub': 'paper2', 'prefs': {'paperFwdOpen2': False}, 'win': {}}),
    ('fwd-open',        {'sub': 'paper2', 'prefs': {'paperFwdOpen2': True}, 'win': {}}),
    ('range-today',     {'sub': 'paper2', 'prefs': {}, 'win': {'_paperCurveWin': 'TODAY'}}),
    ('range-1w',        {'sub': 'paper2', 'prefs': {}, 'win': {'_paperCurveWin': '1W'}}),
    ('range-1m',        {'sub': 'paper2', 'prefs': {}, 'win': {'_paperCurveWin': '1M'}}),
    ('range-3m',        {'sub': 'paper2', 'prefs': {}, 'win': {'_paperCurveWin': '3M'}}),
    ('range-ytd',       {'sub': 'paper2', 'prefs': {}, 'win': {'_paperCurveWin': 'YTD'}}),
    ('range-saved',     {'sub': 'paper2', 'prefs': {'paperRange': '1M'}, 'win': {}}),
    ('book-fallback',   {'sub': 'paper2', 'prefs': {}, 'win': {'__nobook': True}}),
    ('legs-off-p2',     {'sub': 'paper2',
                         'prefs': {'paperLegOff': ['ORB', 'ORB_H', 'ENGUQ_ER', 'ENGUQ_ER_H', 'ENGUQ_L50']},
                         'win': {}}),
    ('warn-stale-bridge', {'sub': 'paper2', 'prefs': {},
                           'win': {'_ntBridge': {'checked_at': '2020-01-01 00:00:00', 'up': True,
                                                 'strategies': [{'name': 'EdgeLogORB230', 'state': 'Realtime'}],
                                                 'gate': {'up': True, 'legs': [{'leg': 'A', 'loaded': True}]}}}}),
    ('no-bundle',       {'sub': 'paper2', 'prefs': {}, 'win': {'__noinfo': True}}),
    # LEDGER steps 6, 7 and 10 (PAPER * layout): the Retired fold, the More stats / calendar folds and the calendar month
    # remembered per browser, a 375 px phone, and the ?oldboards=1 flag (it must draw the same board as the plain page)
    ('retired-open',    {'sub': 'paper2', 'prefs': {'paperOtherOn': ['ENGUQ']}, 'win': {'_paperShowArchived': True}}),
    ('stats-open',      {'sub': 'paper2', 'prefs': {}, 'win': {}, 'ls': {'el_lg_stats_nt8': '1'}}),
    # v91.91 ONE CHART: every other case is seeded bars off + strategy lines on (the old CURVE look, see the seeding line in the page
    # script); this one runs the DEFAULT - DAILY BARS on, STRATEGY LINES off
    ('daily-on',        {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fl', 'ls': {'el_lg_bars_p2': '1', 'el_lg_slines_p2': '0'}}),
    ('cal-closed',      {'sub': 'paper2', 'prefs': {}, 'win': {}, 'ls': {'el_lg_cal_nt8b': '0'}}),
    ('cal-aug',         {'sub': 'paper2', 'prefs': {}, 'win': {}, 'ls': {'el_lg_calmo_nt8': '2026-08'}}),
    ('phone375',        {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fp'}),
    ('flag-paper2',     {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fo'}),
    # LEDGER step 8 (the shared trade list frame on NT8): TABLE on a phone, the LIST on a laptop, every width from a phone to the
    # widest stacked page and the first two-column one, and a board with no trades at all
    ('phone375-table', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fp', 'ls': {'el_lg_view_nt8': 'table'}}),
    ('laptop-list',    {'sub': 'paper2', 'prefs': {}, 'win': {}, 'ls': {'el_lg_view_nt8': 'list'}}),
    ('w600',           {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fm'}),
    ('w760',           {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fs'}),
    ('w1099',          {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fx'}),
    ('w1100',          {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fw'}),
    # zero state: an empty board must render a clean "no trades yet", not throw.
    ('empty',           {'sub': 'paper',  'prefs': {}, 'win': {'__empty': True}}),
]

# LEDGER step 8 (coordinator addendum 2026-10-06): the PAGE must never scroll sideways, at any width, in either view. One resizable
# frame is sized per case and the check is absolute (scrollWidth <= innerWidth, no tolerance): a phone, just past the phone cut, the
# middle of the stacked page, the first laptop widths and a normal laptop.
WIDTHS = (375, 601, 700, 800, 1000, 1366, 1690)
# THE OWNER'S OWN ACCEPTANCE TEST (2026-11-01, the ledger redesign): on his 1690x1263 window the OPEN calendar panel must end
# fully above y=1000 from the top of the board. The same number is asserted on REAL (tools/home_render_probe.py) and on WEBULL
# PAPER (tools/webull_board_probe.py), so no board can drift away from the other two again without a probe saying so.
CAL_FOLD_W = 1690
CAL_FOLD_MAX = 1000
WIDTH_VIEWS = ('list', 'table')
for _w in WIDTHS:
    for _v in WIDTH_VIEWS:
        CASES.append(('wid-%d-%s' % (_w, _v), {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fz', 'width': _w,
                                                 'ls': {'el_lg_view_nt8': _v}}))
# COMPACT LEDGER (owner GO 11-23): Settings density COMPACT (prefs.density, data-density on <html>). Each width / view is drawn NORMAL and
#   COMPACT in the same frame: compact never scrolls sideways, a phone keeps every row and calendar day exactly as tall as NORMAL (>= 40 px
#   tap targets stay), the C | N switch shows on a laptop and not on a phone, and the 1366 chart toolbar holds the VIEW / SIZING bar.
DENS_WIDTHS = (400, 1366)
for _w in DENS_WIDTHS:
    for _v in WIDTH_VIEWS:
        for _dn in ('normal', 'compact'):
            CASES.append(('dens-%d-%s-%s' % (_w, _v, _dn), {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fz', 'width': _w,
                                                             'density': _dn, 'ls': {'el_lg_view_nt8': _v}}))

# LEDGER step 9: the shared trade panel on NT8 PAPER. `tid` is a counted winner (NOISE #422, size 1.75, carries a reason, an exit reason and a
# gate in the record), `tid2` a counted loser with a matched NinjaTrader fill (ORB #234, SHORT; the fixture builder injects the match), `otid`
# the trade that is still open. 'fl' is the 1366x768 laptop frame, 'fp' the 375x812 phone, 'fm' the 600 px edge; a phone case without
# `chart` has no PC to ask for bars. The first panel case in a frame must not have its bars cached yet (the cache outlives a case).
PANEL_TID, PANEL_TID2, PANEL_OTID = 'pt_NOISE_422_probe', 'pt_ORB_1786548600', 'pt_ENGUQ_335_probe_open'
# two trades of a strategy outside the book (its switch is on, paperOtherOn): their chips read NT approx (blue hex in the list) and NT cross (amber hex)
PANEL_BLUE, PANEL_AMBER = 'pt_NOISE_SBS_V90_1786628400', 'pt_NOISE_SBS_V90_1786635600'
PANEL_PREFS = {'paperOtherOn': ['NOISE_SBS_V90']}
PANEL_CASES = []
# the table's columns, the same on NT8 PAPER and WEBULL PAPER (owner 12-28, board 406)
TL_HEADS = ['CHART', 'ENTRY DATE', 'EXIT DATE', 'ENTRY (ET)', 'EXIT (ET)', 'ENTRY $', 'EXIT $', 'STRATEGY', 'SIDE', 'SIZE', 'PTS', 'P&L', 'DAY', 'CUM', 'REASON']
for _vp, _fr in (('laptop', 'fl'), ('phone', 'fp')):
    for _th in ('glass', 'paper', 'mono'):
        PANEL_CASES.append(('panel-%s-%s' % (_vp, _th), {'sub': 'paper2', 'prefs': PANEL_PREFS, 'win': {}, 'frame': _fr, 'theme': _th, 'vp': _vp,
                                                         'panel': {'tid': PANEL_TID, 'tid2': PANEL_TID2, 'otid': PANEL_OTID,
                                                                   'blue': PANEL_BLUE, 'amber': PANEL_AMBER,
                                                                   'chart': not (_vp == 'phone' and _th == 'glass')}}))
PANEL_CASES.append(('panel-laptop-glass-list', {'sub': 'paper2', 'prefs': PANEL_PREFS, 'win': {}, 'frame': 'fl', 'theme': 'glass', 'vp': 'laptop',
                                                'ls': {'el_lg_view_nt8': 'list'},
                                                'panel': {'tid': PANEL_TID, 'tid2': PANEL_TID2, 'otid': PANEL_OTID,
                                                          'blue': PANEL_BLUE, 'amber': PANEL_AMBER, 'chart': True}}))
PANEL_CASES.append(('panel-phone-glass-table', {'sub': 'paper2', 'prefs': PANEL_PREFS, 'win': {}, 'frame': 'fp', 'theme': 'glass', 'vp': 'phone',
                                                'ls': {'el_lg_view_nt8': 'table'},
                                                'panel': {'tid': PANEL_TID, 'tid2': PANEL_TID2, 'otid': PANEL_OTID,
                                                          'blue': PANEL_BLUE, 'amber': PANEL_AMBER, 'chart': True}}))
PANEL_CASES.append(('panel-w600', {'sub': 'paper2', 'prefs': PANEL_PREFS, 'win': {}, 'frame': 'fm', 'theme': 'glass', 'vp': 'edge600',
                                   'panel': {'tid': PANEL_TID, 'tid2': PANEL_TID2, 'otid': PANEL_OTID,
                                             'blue': PANEL_BLUE, 'amber': PANEL_AMBER, 'chart': True}}))
CASES.extend(PANEL_CASES)

# LEDGER step 9 follow-up: a trade's bars are cached under the trade's own id, never under its place in the list. Its own frame 'fk' (1366x900): the
# bars cache outlives a case, and a frame no other case has drawn a chart in starts with an empty one.
CHARTKEY_CASE = ('chartkey', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fk', 'ckey': True, 'ls': {'el_lg_view_nt8': 'list'}})
CASES.append(CHARTKEY_CASE)

# LEDGER step 11: the fixed page order, the own folds, the breakpoints. [data-p2sec] markers in the order they must run (the strategy list sits between the
# calendar and the trades on a page narrower than the two-column one; from 1100 px it is the right-hand column).
# LEDGER step 12: the status line is a section of its own directly under the hero, and the markup runs in this ONE order at every width - the shared page
# frame's top block (hero to calendar), its side panel (the strategy list: the right-hand panel from 1100 px) and the rest (the trades, the own folds).
# NT8 board fix 2026-10-09: the four plumbing checks (10s capture, NinjaTrader detail, cross-engine, gate audit) sit INSIDE one closed fold, 'health'
# (System health); 'reports' stays its own fold after it. A section inside a closed fold is in the markup order but has no box on the page.
# owner 10-31 ('clean this up'): the range pills ride INSIDE the chart section, under the chart on the legend's line; the calendar (open by default above 600 px) comes before More stats
SECTION_ORDER = ['hero', 'status', 'stats', 'chart', 'pills', 'cal', 'more', 'list', 'trades', 'health', 'capture', 'nt', 'recon', 'gate', 'reports']   # owner 10-31 18:00: headline, tiles, chart, calendar
# owner 11-30 (board 198, change log 93.40): from 1100 px the KPI tiles are ONE row across the top of the main column ([data-lgframe-kpis="p2"]), above the
# chart and the calendar - they left the sidebar. Under 1100 px (the phone too) the tiles stay where they were, right under the status line.
SECTION_ORDER_WIDE = ['stats', 'chart', 'pills', 'cal', 'hero', 'status', 'list', 'more', 'health', 'capture', 'nt', 'recon', 'gate', 'reports', 'trades']   # from 1100 px (LEFT sidebar): the main column's KPI row, chart, pills, calendar, then the sidebar (hero .. reports), then the trades
SIDE_SECTIONS_WIDE = ['hero', 'status', 'list', 'more', 'health', 'capture', 'nt', 'recon', 'gate', 'reports']   # the left sidebar [data-lgframe-side], top to bottom
KPI_SECTIONS_WIDE = ['stats']                                       # the KPI row [data-lgframe-kpis] above the top block, from 1100 px only
TOP_SECTIONS_WIDE = ['chart', None]                                  # the wide top block: the chart (pills inside it) and the calendar's wrapper (no marker of its own), side by side
TOP_SECTIONS = ['hero', 'status', 'stats', 'chart', 'cal', 'more']   # LEDGER step 12: the frame top block, in this order (the pills section sits inside the chart one since 10-31)
FRAME_MAX_W = '1320px'                                             # LEDGER step 12: .lg-frame max-width (WEBULL's column), centred
OWN_FOLDS = ['health', 'capture', 'nt', 'recon', 'gate', 'reports']   # the board own folds after the trades, parent before children (the status fold lives in the status line)
HEALTH_KIDS = ['capture', 'nt', 'recon', 'gate']                   # the folds inside the System health fold
S11_KEYS = ['status', 'health', 'capture', 'nt', 'recon', 'gate', 'reports', 'list']   # every remembered fold: localStorage el_lg_<key>_nt8
HOUSE_WIDTHS = [600, 601, 740, 800, 920, 1100]                     # the one set of breakpoints (contract 5b); 601 is the other side of 600
# rules outside that set that are known and harmless, named one by one: the 26 px tap size of the CHART glyph (board 183, 11-25) starts at 700 px instead of 600
BP_KNOWN = ['(max-width: 700px) on .lg-paper .p2tl-chart']
# LEDGER redesign step 11 (2026-11-01): on a phone anything TAPPED is at least 40 px tall, which the fold headers (22 px of text in a
# 12 px-top button) were not. That is height a phone board now spends above its trade list on purpose, so every phone list-top limit
# below carries this allowance. It is an allowance, not a new floor: the limits still fail if anything ELSE grows.
PHONE_TAP_TARGET_EXTRA = 48
S11_PHONE_LIST_TOP = 797 + PHONE_TAP_TARGET_EXTRA                  # px under the board top before the step (LEDGER mistake #12) - it must not grow
# what the removed previous board drew: none of it may be in the page, in any case (the page-side readout lists the ones it finds). #ptrades-wrap
# is deliberately not in tools/ledger_removed.py, so a mutant can put it back and prove that THIS check sees it.
OLD_MARKS = ['#ptrades-wrap', '#ptrades-body', '#pt-selbar', 'tr[data-ptrow]', 'tr[data-paperleg]', 'tr[data-paperother]', '.p2rhstat',
             '.p2sheet', '[data-p2num]', '.p2rhrow']
_ALL_OPEN = dict(('el_lg_%s_nt8' % k, '1') for k in S11_KEYS)
_ALL_OPEN['el_lg_filters_p2'] = '1'                                # LEDGER step 12: the Filters row of the strategy list opened too
S11_CASES = [
    ('s11-laptop', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fl', 's11': 'fold'}),
    ('s11-phone', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fp', 's11': 'fold'}),
    ('s11-tablet', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fs', 's11': 'fold'}),
    ('s11-mono-laptop', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fl', 'theme': 'mono', 'ls': _ALL_OPEN, 's11': 'mono'}),
    ('s11-mono-phone', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fp', 'theme': 'mono', 'ls': _ALL_OPEN, 's11': 'mono'}),
    ('phone375-list-open', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fp', 'ls': {'el_lg_list_nt8': '1'}}),
    # the auto-recover switch (a chip of the status row) is kept: a bridge snapshot that carries the watchdog
    ('s11-watchdog', {'sub': 'paper2', 'prefs': {}, 'frame': 'fl',
                      'win': {'_ntBridge': {'checked_at': '2099-01-01 00:00:00', 'up': True, 'watchdog': {'enabled': True},
                                            'strategies': [{'name': 'EdgeLogORB230', 'state': 'Realtime'}],
                                            'gate': {'up': True, 'stale_days': 0, 'legs': [{'leg': 'A', 'loaded': True}]}}}}),
]
CASES.extend(S11_CASES)

# NT8 BOARD FIX 2026-10-09 (owner: "nt8 paper trade tab is a hot mess"): the NEEDS YOU banner, the one-sentence status line, the auto-recover switch on the
# status line (words, night mode, phone). The fixture predates held_back, night_mode and a preflight roster, so each case injects what it needs through its
# window, the way the keeps cases do. The strategy names below are the watchdog's own (EdgeLog + family + run).
NT8_ROSTER = ['EdgeLogORB230', 'EdgeLogNOISE225']                 # meta/nt_preflight.expected: what NinjaTrader SHOULD run
NT8_HELD = [{'strategy': 'EdgeLogNOISE', 'reason': 'probe reason: NOISE is off with a 2 NQ long open and nothing managing it.'},
            {'strategy': 'EdgeLogENGUQ1m', 'instrument': 'NQ 12-26', 'qty': 1, 'side': 'Long', 'avg': 21000.5, 'stop': 20950.0,
             'since': '2026-10-09T09:31:00'}]                       # the second item has no reason: the board words the line itself
NT8_HELD_SHORT = ['NOISE', 'ENGU-Q']                                # EdgeLogNOISE -> NOISE, EdgeLogENGUQ1m -> ENGU-Q


def _nt8_bridge(**kw):
    b = {'checked_at': '2099-01-01 00:00:00', 'up': True, 'version': '2.1',
         'strategies': [{'name': 'EdgeLogORB230', 'account': 'DEMO7240108', 'state': 'Realtime', 'position': 'Flat'},
                        {'name': 'EdgeLogNOISE225', 'account': 'DEMO7240108', 'state': 'Realtime', 'position': 'Flat'}],
         'positions': [], 'gate': {'up': True, 'stale_days': 0, 'legs': [{'leg': 'A', 'loaded': True}]}}
    b.update(kw)
    return b


_NT8_NIGHT = {'active': True, 'until_hhmm': '05:45'}
NT8FIX_CASES = [
    ('needs-you',        {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'win': {'_ntBridge': _nt8_bridge(held_back=NT8_HELD)}}),
    ('needs-empty',      {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'win': {'_ntBridge': _nt8_bridge(held_back=[])}}),
    ('mono-needs',       {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'theme': 'mono', 'ls': _ALL_OPEN, 's11': 'mono',
                          'win': {'_ntBridge': _nt8_bridge(held_back=NT8_HELD)}}),
    # expected 2 (the preflight roster), one Realtime -> "1 of 2 strategies", red; both Realtime -> "2 of 2", not red; one position open
    ('nt-count-partial', {'sub': 'paper2', 'prefs': {}, 'frame': 'fl',
                          'win': {'_ntPreflight': {'expected': NT8_ROSTER},
                                  '_ntBridge': _nt8_bridge(positions=[{'instrument': 'NQ 12-26', 'qty': 1}],
                                                           strategies=[{'name': 'EdgeLogORB230', 'account': 'DEMO7240108', 'state': 'Realtime', 'position': 'Flat'},
                                                                       {'name': 'EdgeLogNOISE225', 'account': 'DEMO7240108', 'state': 'Disabled', 'position': 'Flat'}])}}),
    ('nt-count-all',     {'sub': 'paper2', 'prefs': {}, 'frame': 'fl',
                          'win': {'_ntPreflight': {'expected': NT8_ROSTER}, '_ntBridge': _nt8_bridge()}}),
    ('nt-down',          {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'win': {'_ntBridge': _nt8_bridge(up=False)}}),
    ('nt-none',          {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'win': {'_ntBridge': None}}),
    # the auto-recover switch: ON (s11-watchdog above), OFF, and with night mode on a laptop and on a phone
    ('wd-off',           {'sub': 'paper2', 'prefs': {}, 'frame': 'fl', 'win': {'_ntBridge': _nt8_bridge(watchdog={'enabled': False})}}),
    ('wd-night',         {'sub': 'paper2', 'prefs': {}, 'frame': 'fl',
                          'win': {'_ntBridge': _nt8_bridge(watchdog={'enabled': True}, night_mode=_NT8_NIGHT)}}),
    ('wd-night-phone',   {'sub': 'paper2', 'prefs': {}, 'frame': 'fp',
                          'win': {'_ntBridge': _nt8_bridge(watchdog={'enabled': True}, night_mode=_NT8_NIGHT)}}),
]
CASES.extend(NT8FIX_CASES)

# KEEPS AUDIT G5-G8 (2026-10-07): the NinjaTrader detail fold's roster + demo cash, the DATA FEED line, the roll marks. The fixture predates all
# of them, so each case injects what it needs (a bridge snapshot, feed warnings on the newest report; the roll trades are added by build_fixture).
KEEPS_BRIDGE = {'checked_at': '2099-01-01 00:00:00', 'up': True, 'version': '2.1',
                'strategies': [{'name': 'EdgeLogORB230', 'account': 'DEMO7240108', 'state': 'Realtime', 'position': 'Flat'},
                               {'name': 'EdgeLogNOISE225', 'account': 'DEMO7240108', 'state': 'Realtime', 'position': 'Flat'},
                               {'name': 'EdgeLogENGUQ1m', 'account': 'DEMO7240108', 'state': 'Disabled'}],
                'connections': [{'name': 'Simulation', 'status': 'Connected'}, {'name': 'Rithmic', 'status': 'Disconnected'}],
                'accounts': [{'name': 'Sim101', 'cash': 101375.0}, {'name': 'DEMO7240108', 'cash': 51738.59}],
                'positions': [],
                'gate': {'up': True, 'stale_days': 0, 'legs': [{'leg': 'A', 'loaded': True}]}}
# warnings added to the legs of the NEWEST report: 5 in all, 2 distinct (the page shows each distinct warning once)
KEEPS_FEED_A = '10s data looks stale: last bar 2026-08-25 09:41:10-04:00 (more than 30m before 2026-08-25 16:00:00-04:00 close)'
KEEPS_FEED_B = 'zero fresh bars appended'
KEEPS_FEED = {'NOISE_225': [KEEPS_FEED_A], 'ORB': [KEEPS_FEED_B, KEEPS_FEED_A], 'ORB_H': [KEEPS_FEED_B]}
# two roll-splice trades of the NOISE #422 leg (api/paper.py flags the September 2026 contract-splice trades roll_artifact:true): a loser with a note of
# its own, a winner without one (the page then prints its own text)
KEEPS_ROLL_LEG = 'NOISE_422'
KEEPS_ROLL_IDS = ('pt_NOISE_422_probe_roll1', 'pt_NOISE_422_probe_roll2')
KEEPS_ROLL_NOTE = 'probe: September contract roll splice, kept not deleted'
# NT8 board fix 10-09: two trades of the NOISE #422 leg closed BY HAND (the trade panel notes say so): the first carries exit_signal 'Close' (the closing fill
# name) and no exit reason, the second the NT8 lane's manual_exit note on a row whose record has an exit reason of its own
HAND_IDS = ('pt_NOISE_422_probe_hand1', 'pt_NOISE_422_probe_hand2')
HAND_NOTE = 'MANUAL EXIT test note'
CASES.extend([
    ('nt-roster',        {'sub': 'paper2', 'prefs': {}, 'win': {'_ntBridge': KEEPS_BRIDGE}}),
    ('nt-roster-detail', {'sub': 'paper2', 'prefs': {}, 'win': {'_ntBridge': KEEPS_BRIDGE, '_paperNtDetail': True}}),
    # owner 11-21: NT not answering (the bridge doc has no accounts) - the % base is the last Sim101 cash this browser saw (el_nt_sim_cash)
    ('nt-down-cached',   {'sub': 'paper2', 'prefs': {}, 'win': {'_ntBridge': _nt8_bridge(up=False)},
                          'ls': {'el_nt_sim_cash': json.dumps({'name': 'Sim101', 'cash': 101375.0, 'realized': None, 'at': 1795000000000})}}),
    # v91.70: NT not answering, nothing in this browser, but meta/nt_bridge carries last_accounts (api/nt_bridge_pub.py carry-forward)
    ('nt-down-lastacc',  {'sub': 'paper2', 'prefs': {}, 'win': {'_ntBridge': _nt8_bridge(up=False, last_accounts=[{'name': 'Sim101', 'cash': 101375.0}],
                                                                                    last_accounts_at='2099-01-01 00:00:00')}}),
    ('feed-degraded',    {'sub': 'paper2', 'prefs': {}, 'win': {}, 'feedwarn': KEEPS_FEED}),
    ('feed-healthy',     {'sub': 'paper2', 'prefs': {}, 'win': {}, 'feedclean': True}),
    ('roll-marks',       {'sub': 'paper2', 'prefs': {}, 'win': {}, 'frame': 'fl', 'ls': {'el_lg_view_nt8': 'list'},
                          'roll': {'ids': list(KEEPS_ROLL_IDS) + list(HAND_IDS) + [PANEL_TID]}}),
])

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>paper probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html" style="width:1500px;height:1000px;border:0"></iframe>
<iframe id="fp" src="../index.html" style="width:375px;height:812px;border:0"></iframe>
<iframe id="fo" src="../index.html?oldboards=1" style="width:1500px;height:1000px;border:0"></iframe>
<iframe id="fm" src="../index.html" style="width:600px;height:900px;border:0"></iframe>
<iframe id="fs" src="../index.html" style="width:760px;height:900px;border:0"></iframe>
<iframe id="fx" src="../index.html" style="width:1099px;height:900px;border:0"></iframe>
<iframe id="fw" src="../index.html" style="width:1100px;height:900px;border:0"></iframe>
<iframe id="fz" src="../index.html" style="width:1500px;height:900px;border:0"></iframe>
<iframe id="fl" src="../index.html" style="width:1366px;height:768px;border:0"></iframe>
<iframe id="fk" src="../index.html" style="width:1366px;height:900px;border:0"></iframe>
<pre id="o"></pre>
<script>
var CASES=__CASES__, FIX=__FIX__, HOUSE=__HOUSE__, S11K=__S11K__, OLDMARKS=__OLDMARKS__;
(function(){
  var reported=false;
  // ---- LEDGER step 8 on NT8 PAPER: the shared trade list frame - console / throw sink, readouts, interactions
  var SINK={};
  function hook(id){
    var fw=document.getElementById(id).contentWindow,s={errors:[],uncaught:[]};SINK[id]=s;
    try{fw.renderAuth=function(){};}catch(e){}   // a late sign-in screen must not replace the board while the panel cases run
    try{var ce=fw.console.error;fw.console.error=function(){
      s.errors.push([].map.call(arguments,function(a){return String(a&&a.stack?a.stack:a).slice(0,300);}).join(' '));
      try{ce.apply(fw.console,arguments);}catch(e){}};}catch(e){}
    try{fw.addEventListener('error',function(ev){s.uncaught.push(String(ev.message||ev.error).slice(0,300));});
      fw.addEventListener('unhandledrejection',function(ev){s.uncaught.push('unhandledrejection '+String(ev.reason&&ev.reason.stack?ev.reason.stack:ev.reason).slice(0,300));});}catch(e){}
  }
  function drain(id){var s=SINK[id];if(!s)return {errors:[],uncaught:[]};return {errors:s.errors.splice(0).slice(0,8),uncaught:s.uncaught.splice(0).slice(0,8)};}
  function _t1(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;}
  function _dayOf(row){
    var g=row.closest('[data-lgday]');if(g)return g.getAttribute('data-lgday');
    var p=row.previousElementSibling;
    while(p){if(p.hasAttribute&&p.hasAttribute('data-lgday'))return p.getAttribute('data-lgday');p=p.previousElementSibling;}
    return null;
  }
  // what the frame draws right now: toolbar, rows (with their day, cells, ticks), day headers, the open block
  function tlRead(d,w){
    var fr=d.querySelector('[data-lglist-frame="nt8"]');
    var o={frames:d.querySelectorAll('[data-lglist-frame]').length,frame:!!fr};
    if(!fr)return o;
    o.mode=fr.getAttribute('data-lgmode');
    o.chips=[].map.call(fr.querySelectorAll('[data-lgchip]'),_t1);
    o.chipOn=[].map.call(fr.querySelectorAll('[data-lgchip].active'),_t1);
    // owner 11-30 (board 198 item 7, change log 93.41): the strategy chips are ONE Filter button with a tick menu
    var fb=fr.querySelectorAll('[data-lgfmenu="nt8"] [data-lgfbtn]'),fp=fr.querySelector('[data-lgfmenu="nt8"] .lg-tl-fpop');
    o.fbtn=fb.length===1?{txt:_t1(fb[0].querySelector('.lgc-face')),on:fb[0].classList.contains('active'),vis:fb[0].getBoundingClientRect().width>0,open:!!(fp&&!fp.hidden)}:null;
    o.picks=[].map.call(fr.querySelectorAll('[data-lgfmenu="nt8"] [data-lgfpick]'),function(b){return [b.getAttribute('data-lgfpick'),_t1(b.closest('label')),!!b.checked];});
    o.deferLeft=fr.querySelectorAll('.lg-defer').length;
    o.views=[].map.call(fr.querySelectorAll('[data-lgview]'),function(b){return b.getAttribute('data-lgview')+(b.getAttribute('aria-pressed')==='true'?'*':'');});
    var sb=fr.querySelector('input[data-lgsearch]');o.search=sb?sb.id:null;
    o.count=_t1(fr.querySelector('[data-lgcount]'));
    o.countLine=_t1(fr.querySelector('.lg-tl-count'))+' '+((fr.querySelector('[data-lgcount]')||{}).title||'');
    o.rows=[].map.call(fr.querySelectorAll('[data-lgtrade]'),function(r){
      var vis=0;[].forEach.call(r.children,function(c){if(w.getComputedStyle(c).display!=='none')vis++;});
      var pn=r.querySelector('.lg-c-pnl'),tk=r.querySelector('input[data-pttick]'),lg=r.querySelector('[data-pc="leg"]'),ho=r.querySelector('.lg-c-hold'),sd=r.querySelector('.lg-side');
      return {id:r.getAttribute('data-lgtrade'),tag:r.tagName,day:_dayOf(r),pcd:r.getAttribute('data-pcd'),open:r.hasAttribute('data-ptopenrow'),unc:r.hasAttribute('data-ptunc'),
        sel:r.hasAttribute('data-ptsel'),vis:vis,pnl:_t1(pn),pnlOver:pn?(pn.scrollWidth>pn.clientWidth+1):null,leg:lg?lg.textContent.replace(/\\s+/g,' ').trim():null,hold:_t1(ho),side:_t1(sd),tick:tk?!!tk.checked:null};});
    o.days=[].map.call(fr.querySelectorAll('[data-lgday]'),function(g){var n=g.querySelector('.lg-tl-daynet');return {day:g.getAttribute('data-lgday'),net:_t1(n),cls:n?n.className:'',txt:_t1(g)};});
    o.openHd=(function(h){return h?_t1(h)+' '+[].map.call(h.querySelectorAll('[title]'),function(x){return x.title;}).join(' '):null;})(fr.querySelector('.p2tl-opensec .lg-tl-dayhd'));
    o.note=(fr.querySelector('[data-lgcount]')||{}).title||null;   // owner 12-25: the explaining line is the hover of the count
    var ob=fr.querySelector('[data-ptopen]');o.open=ob?{txt:_t1(ob),n:ob.getAttribute('data-n'),dis:ob.disabled}:null;
    o.tickAll=fr.querySelectorAll('input[data-pttickall]').length;
    o.tickN=fr.querySelectorAll('input[data-pttick]').length;
    var _vis=function(c){var b=c.getBoundingClientRect();return b.width>0&&b.height>0;};
    o.tickVis=[].filter.call(fr.querySelectorAll('input[data-pttick]'),_vis).length;
    o.tickAllVis=[].filter.call(fr.querySelectorAll('input[data-pttickall]'),_vis).length;
    o.tickQuiet=(function(){var t=[].slice.call(fr.querySelectorAll('.p2tk,.p2tl-all'));return {touch:w.matchMedia('(hover:none)').matches,ticked:fr.querySelectorAll('input[data-pttick]:checked').length,
      n:t.length,drawn:t.filter(function(e){return parseFloat(w.getComputedStyle(e).opacity)>0;}).length};})();
    o.th=[].map.call(fr.querySelectorAll('thead th'),_t1);
    var wr=fr.querySelector('.lg-tl-wrap');o.wrap=wr?{sw:wr.scrollWidth,cw:wr.clientWidth}:null;
    o.empty=_t1(fr.querySelector('.lg-tl-empty'));
    return o;
  }
  // a long list draws its first rows at once and shows the rest a few rows a task (12-16): wait until none is held back
  async function tlSettle(d){
    var F=function(){return d.querySelector('[data-lglist-frame="nt8"]');},o={held:F()?F().querySelectorAll('.lg-defer').length:null,first:F()?F().querySelectorAll('[data-lgtrade]:not(.lg-defer)').length:null},k=0;
    while(k++<80&&F()&&F().querySelector('.lg-defer'))await pnSleep(50);
    o.left=F()?F().querySelectorAll('.lg-defer').length:null;return o;}
  // the Filter menu: Clear, then tick exactly these strategies (each tick redraws the list, so every box is looked up again)
  function famPick(d,w,keys){
    var Q=function(q){return d.querySelector('[data-lglist-frame="nt8"] '+q);},c=Q('[data-lgfclear]');if(c&&!c.disabled)c.click();
    return (keys||[]).every(function(k){var b=Q('[data-lgfpick="'+k+'"]');if(!b)return false;b.click();return true;});}
  // chips, search, LIST | TABLE, tick boxes + OPEN N CHARTS, a row click, the CHART cell and a header sort - then everything put back
  function tlInteract(d,w,nm){
    var I={},LS=w.localStorage;
    var F=function(){return d.querySelector('[data-lglist-frame="nt8"]');};
    var ids=function(){return [].map.call(F().querySelectorAll('[data-lgtrade]'),function(r){return r.getAttribute('data-lgtrade');});};
    var click=function(sel){var e=F().querySelector(sel);if(!e)return false;e.click();return true;};
    var tickIds=function(){return [].map.call(F().querySelectorAll('input[data-pttick]:checked'),function(c){return c.getAttribute('data-pttick');});};
    var openBtn=function(){var b=F().querySelector('[data-ptopen]');return b?{txt:_t1(b),n:b.getAttribute('data-n'),dis:b.disabled}:null;};
    var gal0=w.openChartGallery,cnd0=w._openTradeCandles;
    try{
      // the chips: each one lists its own rows
      var keys=[].map.call(F().querySelectorAll('[data-lgchip]'),function(b){return b.getAttribute('data-lgchip');});
      I.chipKeys=keys;I.chips={};
      keys.forEach(function(k){
        if(!click('[data-lgchip="'+k+'"]'))return;
        I.chips[k]={ids:ids(),on:[].map.call(F().querySelectorAll('[data-lgchip].active'),function(b){return b.getAttribute('data-lgchip');}),count:_t1(F().querySelector('[data-lgcount]'))};
      });
      click('[data-lgchip="ALL"]');
      // the Filter menu: opens on its button, stays open while boxes are ticked, each strategy lists its own rows, two together list both, Clear = all
      var pks=[].map.call(F().querySelectorAll('[data-lgfpick]'),function(b){return b.getAttribute('data-lgfpick');});
      var pst=function(){var b=F().querySelector('[data-lgfbtn]'),p=F().querySelector('.lg-tl-fpop'),n=b?b.querySelector('.lg-tl-fn'):null;
        return {on:[].filter.call(F().querySelectorAll('[data-lgfpick]'),function(x){return x.checked;}).map(function(x){return x.getAttribute('data-lgfpick');}),
          btn:!!(b&&b.classList.contains('active')),badge:(function(t){var m=/^(\\d+) ON$/.exec(t);return m?m[1]:(t&&t!=='ALL'?'1':null);})(b?_t1(b.querySelector('.lgc-face')):''),open:!!(p&&!p.hidden&&p.getBoundingClientRect().height>0)};};
      I.fam={keys:pks,start:pst(),one:{}};
      click('[data-lgfbtn]');I.fam.opened=pst();
      pks.forEach(function(k){if(famPick(d,w,[k]))I.fam.one[k]=Object.assign({ids:ids()},pst());});
      if(pks.length>1&&famPick(d,w,pks.slice(0,2)))I.fam.two=Object.assign({keys:pks.slice(0,2),ids:ids()},pst());
      click('[data-lgfclear]');I.fam.cleared=Object.assign({ids:ids()},pst());
      d.body.click();I.fam.shut=pst();
      I.allAgain=ids();
      // the search box filters and keeps the cursor
      var s=F().querySelector('input[data-lgsearch]');
      s.focus();s.value='noise';try{s.setSelectionRange(5,5);}catch(e){}
      s.dispatchEvent(new w.Event('input',{bubbles:true}));
      var s2=F().querySelector('input[data-lgsearch]');
      I.search={ids:ids(),focus:d.activeElement===s2,caret:s2.selectionStart,value:s2.value};
      s2.value='';s2.dispatchEvent(new w.Event('input',{bubbles:true}));
      I.search.cleared=ids();
      // LIST | TABLE: switches, is stored per board and survives a redraw
      var v0=F().getAttribute('data-lgmode');
      click('[data-lgview="list"]');
      I.view={start:v0,afterList:F().getAttribute('data-lgmode'),stored:LS.getItem('el_lg_view_nt8'),listRows:ids().length,
        pressed:[].map.call(F().querySelectorAll('[data-lgview][aria-pressed="true"]'),function(b){return b.getAttribute('data-lgview');})};
      w.renderApp();I.view.afterRenderList=F().getAttribute('data-lgmode');
      click('[data-lgview="table"]');
      I.view.afterTable=F().getAttribute('data-lgmode');I.view.storedT=LS.getItem('el_lg_view_nt8');
      w.renderApp();I.view.afterRenderTable=F().getAttribute('data-lgmode');
      // tick boxes and OPEN N CHARTS
      w.__gallery=[];
      w.openChartGallery=function(B,rows,v,lbl,o){w.__gallery.push({n:rows.length,pids:rows.map(function(x){return x._pid;}),lbl:lbl,keep:!!(o&&o.keepOrder)});};
      var T=[].slice.call(F().querySelectorAll('input[data-pttick]'));
      I.tick={n:T.length,start:{ticked:tickIds(),open:openBtn()},order:ids()};
      if(T.length>=4){
        T[1].click();
        I.tick.one={ticked:tickIds(),open:openBtn(),selAttr:[].map.call(F().querySelectorAll('[data-lgtrade][data-ptsel]'),function(r){return r.getAttribute('data-lgtrade');})};
        T[2].click();T[3].click();
        I.tick.many={ticked:tickIds(),open:openBtn()};
        click('[data-ptopen]');I.tick.gallery=w.__gallery.slice();
        T[2].click();
        I.tick.down={ticked:tickIds(),open:openBtn()};
        F().querySelector('input[data-pttickall]').click();
        I.tick.all={ticked:tickIds(),open:openBtn(),rows:ids().length,box:F().querySelector('input[data-pttickall]').checked};
        F().querySelector('input[data-pttickall]').click();
        I.tick.none={ticked:tickIds(),open:openBtn()};
        w.__gallery=[];click('[data-ptallcharts]');I.tick.allCharts=w.__gallery.slice();
        // ticks follow what is shown: tick everything, narrow the list to LONG, widen it again
        [].forEach.call(F().querySelectorAll('input[data-pttick]'),function(c){c.click();});
        I.tick.everything={ticked:tickIds().length};
        click('[data-lgchip="LONG"]');
        I.tick.afterChip={ticked:tickIds(),open:openBtn(),shown:ids().length};
        click('[data-lgchip="ALL"]');
        I.tick.afterAll={ticked:tickIds().length,open:openBtn()};
        click('[data-lgview="list"]');I.tick.inList={ticked:tickIds().length,open:openBtn()};
        click('[data-lgview="table"]');
        click('[data-ptclear]');I.tick.cleared={ticked:tickIds(),open:openBtn()};
      }
      // a row click records the trade id (the trade panel is step 9) and leaves the ticks and the CHART cell alone
      var row=F().querySelector('[data-lgtrade]:not([data-ptopenrow])'),rid=row.getAttribute('data-lgtrade');
      var tk0=tickIds().length;w._ptRowId=null;
      row.querySelector('.lg-c-sym').click();
      I.row={id:rid,got:w._ptRowId,ticksBefore:tk0,ticksAfter:tickIds().length};
      w._ptRowId=null;row.querySelector('input[data-pttick]').click();I.row.tickIsRow=w._ptRowId;
      row.querySelector('input[data-pttick]').click();
      w._ptRowId=null;w.__chart=null;
      w._openTradeCandles=function(x){w.__chart=x._pid;};
      var cp=row.querySelector('[data-ptchart]');if(cp)cp.click();
      I.row.chart={opened:w.__chart,rowClick:w._ptRowId};
      // a header sort: no day headers once sorted by money, rows in money order
      var sh=F().querySelector('th [data-psort="usd"]');
      if(sh){
        sh.click();
        var f2=F();
        I.sort={mode:f2.getAttribute('data-lgmode'),days:f2.querySelectorAll('[data-lgday]').length,
          pnls:[].map.call(f2.querySelectorAll('tr[data-lgtrade]:not([data-ptopenrow]) .lg-c-pnl'),_t1),chip:_t1(f2.querySelector('[data-lgcdd="nt8:order"] .lgc-face'))};
      }
    }catch(e){I.err=String(e&&e.stack?e.stack:e);}
    // everything back to how the case started
    w.openChartGallery=gal0;w._openTradeCandles=cnd0;
    try{w.ledgerTradePanelClose('nt8','api');}catch(e){}w._ntPanelId=null;   // the row click above opened the trade panel (step 9)
    w._ptChip=null;w._ptFams=null;w._ptQuery=null;w._ptSel=null;w._ptReach=null;w._ptRowId=null;w._paperSortCol=null;w._paperSortDir=null;
    LS.removeItem('el_lg_view_nt8');
    w.renderApp();
    return I;
  }
  // ---- LEDGER step 9 on NT8 PAPER: the shared trade panel, opened by a click on a row of the list ----------------------------------
  // every colour the panel draws (text, background, borders, outline, svg fill and stroke) must be a grey: MONO has no hue
  function hueScan(root,w){
    var cv=document.createElement('canvas');cv.width=1;cv.height=1;var cx=cv.getContext('2d');
    function rgba(css){try{cx.clearRect(0,0,1,1);cx.fillStyle='#000';cx.fillStyle=css;cx.fillRect(0,0,1,1);var a=cx.getImageData(0,0,1,1).data;return [a[0],a[1],a[2],a[3]];}catch(e){return null;}}
    var els=[root].concat(Array.prototype.slice.call(root.querySelectorAll('*'))),n=0,bad=[];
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
  function pnSleep(ms){return new Promise(function(r){setTimeout(r,ms);});}
  // the page as the panel must leave it: a closed panel is not in it at all
  function pnGeo(d,w){var de=d.documentElement;
    return {sw:de.scrollWidth,cw:de.clientWidth,sh:de.scrollHeight,kids:d.body.children.length,nodes:d.querySelectorAll('.lg-panel,.lg-panel-layer').length,vw:w.innerWidth,vh:w.innerHeight};}
  // the open panel: where it is, what it says, which slots it has, what is in them
  function pnLook(d,w,st){
    var PN='.lg-panel[data-lgpanel="nt8"]',q=function(s){return d.querySelector(s);};
    // a headless page may never produce the frames a CSS animation needs: finish the slide-in so the panel is measured where it ends up
    try{d.getAnimations().forEach(function(a){try{a.finish();}catch(e1){}});}catch(e){}
    var p=q(PN);st.exists=!!p;st.g=pnGeo(d,w);
    if(!p)return st;
    var r=p.getBoundingClientRect(),cs=w.getComputedStyle(p),nel=q(PN+' [data-lgpanel-net]'),b=p.querySelector('[data-lgpanel-body]');
    st.rect={l:Math.round(r.left),t:Math.round(r.top),r:Math.round(r.right),b:Math.round(r.bottom),w:Math.round(r.width),h:Math.round(r.height)};
    st.vis=cs.display+','+cs.visibility+','+cs.opacity;
    st.mode=p.getAttribute('data-lgpanel-mode');st.trade=p.getAttribute('data-lgpanel-trade');
    st.role=p.getAttribute('role');st.modal=p.getAttribute('aria-modal');
    st.sym=_t1(q(PN+' [data-lgpanel-sym]'));st.net=nel?_t1(nel):null;st.netCls=nel?nel.className:'';
    st.side=_t1(q(PN+' [data-lgpanel-side]'));st.sub=_t1(q(PN+' [data-lgpanel-sub]'));st.tag=_t1(q(PN+' .lg-panel-tag'));st.when=_t1(q(PN+' [data-lgpanel-when]'));
    st.slots=[].map.call(p.querySelectorAll('[data-lgpanel-slot]'),function(e){return e.getAttribute('data-lgpanel-slot');});
    st.inApp=!!p.closest('#app');st.bodyWide=b?b.scrollWidth>b.clientWidth+1:null;st.focusIn=p.contains(d.activeElement);
    st.nrows=[].map.call(p.querySelectorAll('.lg-panel-row'),function(e){var dd=e.querySelector('.lg-panel-dd');return [_t1(e.querySelector('.lg-panel-dt')),_t1(dd),dd?dd.className:''];});
    var nt=p.querySelector('[data-lgpanel-slot="notes"]');
    st.notes=_t1(nt);st.notesInputs=nt?nt.querySelectorAll('textarea,input,select,[contenteditable]').length:-1;
    st.chips=[].map.call(p.querySelectorAll('[data-ntpchips] > span'),_t1);
    st.btns={gallery:!!p.querySelector('[data-ntpgallery]'),expand:!!p.querySelector('[data-ntpexpand]'),
      z:[].map.call(p.querySelectorAll('[data-ntpz]'),function(x){return x.getAttribute('data-ntpz');}),del:p.querySelectorAll('button.del').length};
    var cb=p.querySelector('[data-ntpbody]');
    st.chart={svg:!!(cb&&cb.querySelector('svg')),body:_t1(cb),info:_t1(p.querySelector('[data-ntpinfo]'))};
    st.id=w._ntPanelId==null?null:String(w._ntPanelId);
    return st;
  }
  // one panel case: every step is a click or a key on the real page, then a read of what the panel and the page did
  async function panelInteract(d,w,cfg){
    var P=cfg.panel,R={steps:{},pad:null},PN='.lg-panel[data-lgpanel="nt8"]',q=function(s){return d.querySelector(s);};
    var F=function(){return q('[data-lglist-frame="nt8"]');};
    var rowEl=function(id){var f=F();return f?f.querySelector('[data-lgtrade="'+id+'"]'):null;};
    var clickRow=function(id){var r=rowEl(id);if(!r)return false;(r.querySelector('.lg-c-sym')||r).click();return true;};
    var shut=function(){try{w.ledgerTradePanelClose('nt8','api');}catch(e){}};
    var calls=w.__pnCalls=[];
    var cn0=w._openTradeCandles,ga0=w.openChartGallery;
    w._openTradeCandles=function(x,g,ctx){calls.push(['expand',x._pid,x._no,ctx&&ctx.all?ctx.all().length:null]);};
    w.openChartGallery=function(B,rows,v,lbl,o){calls.push(['gallery',rows.map(function(x){return x._pid;}),lbl,o&&o.title]);};
    function step(nm,fn){var st={};R.steps[nm]=st;try{var v=fn(st);if(v&&v.then)return v.then(null,function(e){st.err=String(e&&e.stack?e.stack:e);});}catch(e){st.err=String(e&&e.stack?e.stack:e);}return null;}
    try{
      try{if(d.fonts&&d.fonts.ready)await Promise.race([d.fonts.ready,pnSleep(3000)]);}catch(_e){}   // CALM-DOWN item 2: Inter swaps in late; measure after the web fonts settle
      w.renderApp();   // the first draw of a case is a few px taller than every later one: measure the settled page
      R.base=pnGeo(d,w);
      // 0. a click on a tick box, the label round it, the CHART pill or a button is that control own click: it never opens the panel
      step('skip',function(st){
        var r=rowEl(P.tid);if(!r){st.found=false;return;}st.found=true;
        var cb=r.querySelector('input[data-pttick]'),lab=r.querySelector('label.p2tk'),ch=r.querySelector('[data-ptchart]'),all=F().querySelector('[data-pttickall]'),btn=F().querySelector('[data-ptallcharts]');
        st.have=[!!cb,!!lab,!!ch,!!all,!!btn];
        if(cb)cb.click();if(cb)cb.click();   // tick, then untick
        if(lab)lab.click();if(lab)lab.click();
        if(ch)ch.click();
        if(btn)btn.click();
        st.nodes=pnGeo(d,w).nodes;st.id=w._ntPanelId==null?null:String(w._ntPanelId);
        st.ticks=[].filter.call(F().querySelectorAll('input[data-pttick]'),function(c){return c.checked;}).length;
        if(st.nodes)shut();
        w._ntPanelId=null;
      });
      calls.length=0;
      // 1. a click on a row opens the panel with that trade: header, geometry, slots, numbers, notes, actions (the chart is drawn from the PC bars)
      await step('open',async function(st){
        if(P.chart){
          var bars=[],px=29700,i;
          for(i=0;i<120;i++){var hh=9+Math.floor((30+i)/60),mm=(30+i)%60;px+=((i*7)%11)-5;
            bars.push({t:'2026-08-12 '+('0'+hh).slice(-2)+':'+('0'+mm).slice(-2)+':00',o:px,h:px+6,l:px-6,c:px+((i%3)-1)*2});}
          w.__pnBars={ok:true,bars:bars,entry_idx:40,exit_idx:70,overlays:{vwap:bars.map(function(b){return b.c;})}};
          w.eval("cmdRef={doc:function(){return {set:function(){return Promise.resolve();},onSnapshot:function(cb){setTimeout(function(){cb({data:function(){return {status:'done',result:window.__pnBars};}});},0);return function(){};}};}}");
        }
        st.clicked=clickRow(P.tid);
        await pnSleep(80);
        pnLook(d,w,st);
        if(P.chart){
          var p=q(PN),zi=function(z){var b=p&&p.querySelector('[data-ntpz="'+z+'"]');if(b)b.click();return _t1(p&&p.querySelector('[data-ntpinfo]'));};
          st.z={start:st.chart.info,out:zi('out'),back:zi('in'),full:zi('full'),trade:zi('trade')};
          var ex=p&&p.querySelector('[data-ntpexpand]');if(ex)ex.click();
          st.afterExpand=calls.slice();calls.length=0;
          var tk0=[].filter.call(F().querySelectorAll('input[data-pttick]'),function(c){return c.checked;}).length;
          var gb=p&&p.querySelector('[data-ntpgallery]');if(gb)gb.click();
          st.gallery=calls.slice();calls.length=0;
          st.tickRow=!!(rowEl(P.tid)&&rowEl(P.tid).querySelector('input[data-pttick]:checked'));
          st.ticks={before:tk0,after:[].filter.call(F().querySelectorAll('input[data-pttick]'),function(c){return c.checked;}).length,btn:_t1(q('[data-ptopen]'))};
          w.eval('cmdRef=null');
          w._ptSel=null;if(w._ntTl)w._ntTl.draw();
        }
        if(cfg.theme==='mono'&&q(PN))st.hue=hueScan(q(PN),w);
      });
      // 2. the open trade survives a redraw of the list (a search, a chip, LIST | TABLE) and of the whole board, and never shows another trade
      await step('rerender',async function(st){
        var inp=F().querySelector('input[data-lgsearch]');st.searchBox=!!inp;
        st.rowsBefore=F().querySelectorAll('[data-lgtrade]').length;
        if(inp){inp.value='zzzz-no-such-trade';inp.dispatchEvent(new w.Event('input',{bubbles:true}));}
        st.search={rows:F().querySelectorAll('[data-lgtrade]').length,listed:!!rowEl(P.tid)};pnLook(d,w,st.search);
        inp=F().querySelector('input[data-lgsearch]');
        if(inp){inp.value='';inp.dispatchEvent(new w.Event('input',{bubbles:true}));}
        st.cleared={rows:F().querySelectorAll('[data-lgtrade]').length,listed:!!rowEl(P.tid)};pnLook(d,w,st.cleared);
        var lb=F().querySelector('[data-lgchip="LOSSES"]');st.chipBtn=!!lb;
        if(lb)lb.click();
        st.chip={rows:F().querySelectorAll('[data-lgtrade]').length,listed:!!rowEl(P.tid)};pnLook(d,w,st.chip);
        var ab=F().querySelector('[data-lgchip="ALL"]');if(ab)ab.click();
        var other=F().getAttribute('data-lgmode')==='list'?'table':'list',vb=F().querySelector('[data-lgview="'+other+'"]');st.viewBtn=!!vb;
        if(vb)vb.click();
        st.view={rows:F().querySelectorAll('[data-lgtrade]').length,mode:F().getAttribute('data-lgmode')};pnLook(d,w,st.view);
        var vb2=F().querySelector('[data-lgview="'+(other==='list'?'table':'list')+'"]');if(vb2)vb2.click();
        w.renderApp();
        st.board={rows:F().querySelectorAll('[data-lgtrade]').length};pnLook(d,w,st.board);
      });
      // 3. Esc closes it
      step('esc',function(st){
        d.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
        st.open=!!q(PN);st.g=pnGeo(d,w);st.id=w._ntPanelId==null?null:String(w._ntPanelId);
        if(st.open)shut();
      });
      // 4. a tap or click outside closes it, a tap inside does not
      await step('outside',async function(st){
        st.clicked=clickRow(P.tid);st.opened=!!q(PN);
        var s=q(PN+' [data-lgpanel-sym]');
        if(s){s.click();}
        st.keptOnInside=!!q(PN);
        var pt=cfg.vp==='phone'?[Math.round(w.innerWidth/2),20]:[30,Math.round(w.innerHeight/2)];
        var el=d.elementFromPoint(pt[0],pt[1]);
        st.hit=(el&&el.classList&&el.classList.contains('lg-panel-layer'))?'layer':(el?el.tagName+'.'+el.className:null);
        if(el){el.dispatchEvent(new w.PointerEvent('pointerdown',{bubbles:true,pointerType:cfg.vp==='phone'?'touch':'mouse'}));el.click();}
        st.open=!!q(PN);st.g=pnGeo(d,w);st.id=w._ntPanelId==null?null:String(w._ntPanelId);
        if(st.open)shut();
      });
      // 5. the close button closes it
      step('button',function(st){
        st.clicked=clickRow(P.tid);
        var x=q(PN+' [data-lgpanel-close]');st.btn=!!x;
        if(x)x.click();
        st.open=!!q(PN);st.g=pnGeo(d,w);
        if(st.open)shut();
      });
      // 6. another trade opened in the open panel switches it (and the net, side and name follow); a tick box click in the meantime does not
      step('switch',function(st){
        st.clicked=clickRow(P.tid);
        st.first=pnLook(d,w,{});
        st.clicked2=clickRow(P.tid2);
        pnLook(d,w,st);
        var r2=rowEl(P.tid);var cb=r2?r2.querySelector('input[data-pttick]'):null;
        if(cb)cb.click();
        st.afterTick={trade:(q(PN)||{getAttribute:function(){return null;}}).getAttribute('data-lgpanel-trade')};
        if(cb)cb.click();
        shut();
        st.nodesNow=pnGeo(d,w).nodes;
      });
      // 7. the trade still open (OPEN NOW) opens a panel too: marked OPEN, no net, the exit reads open
      step('openrow',function(st){
        st.clicked=clickRow(P.otid);
        pnLook(d,w,st);
        shut();
      });
      // 7b. the chip variants (NT approx, NT cross) of a strategy outside the book: tagged NOT BOOK, the three chips, no hue in MONO
      step('chips',function(st){
        [['blue',P.blue],['amber',P.amber]].forEach(function(x){
          var s={};st[x[0]]=s;s.clicked=clickRow(x[1]);pnLook(d,w,s);
          if(cfg.theme==='mono'&&q(PN))s.hue=hueScan(q(PN),w);
          shut();
        });
      });
      // 8. closed again: nothing left in the page, the page exactly as big as before the first open
      step('room',function(st){
        shut();
        st.g=pnGeo(d,w);st.id=w._ntPanelId==null?null:String(w._ntPanelId);
      });
      // 9. the trade leaves the board rows (its strategy switched off, a narrower range): the panel closes by itself, and the board comes back
      step('gone',function(st){
        var sw=q('[data-lglist="p2"] [data-lgsw="ORB"]');st.sw=!!sw;
        st.clicked=clickRow(P.tid2);st.opened=!!q(PN);
        if(sw)sw.click();
        st.afterOff={open:!!q(PN),id:w._ntPanelId==null?null:String(w._ntPanelId),listed:!!rowEl(P.tid2),g:pnGeo(d,w)};
        var sw2=q('[data-lglist="p2"] [data-lgsw="ORB"]');if(sw2)sw2.click();
        st.back={listed:!!rowEl(P.tid2),open:!!q(PN)};
        st.clicked3=clickRow(P.tid);st.opened3=!!q(PN);
        var pill=q('[data-pcwin="1M"]');st.pill=!!pill;
        if(pill)pill.click();
        st.afterRange={open:!!q(PN),id:w._ntPanelId==null?null:String(w._ntPanelId),listed:!!rowEl(P.tid)};
        var all=q('[data-pcwin="ALL"]');if(all)all.click();
        w._paperCurveWin=null;
        shut();
      });
      // 10. leaving the board closes the panel
      step('leave',function(st){
        st.clicked=clickRow(P.tid);st.opened=!!q(PN);
        w.eval("activeTab='home'");w.renderApp();
        st.open=!!q(PN);st.id=w._ntPanelId==null?null:String(w._ntPanelId);
        w.eval("activeTab='augur';augurSub='paper2'");w.renderApp();
        st.back={frame:!!F(),open:!!q(PN)};
        shut();
      });
    }catch(e){R.err=String(e&&e.stack?e.stack:e);}
    shut();w._ntPanelId=null;w._openTradeCandles=cn0;w.openChartGallery=ga0;
    try{w.eval('cmdRef=null');}catch(e2){}
    try{w.renderApp();}catch(e3){}   // the first draw after the leave-the-board step is a few px taller: measure the settled page again
    R.end=pnGeo(d,w);
    return R;
  }
  // the panel at the width of this case (the width sweep): the page must not scroll sideways with it open or closed
  function panelAtWidth(d,w){
    var o={},F=d.querySelector('[data-lglist-frame="nt8"]'),row=F?F.querySelector('[data-lgtrade]:not([data-ptopenrow])'):null;
    o.g0=pnGeo(d,w);
    if(!row)return o;
    (row.querySelector('.lg-c-sym')||row).click();
    pnLook(d,w,o);
    try{w.ledgerTradePanelClose('nt8','api');}catch(e){}
    o.g1=pnGeo(d,w);
    return o;
  }
  // LEDGER step 9 follow-up: a trade's bars are cached under the trade's own id, never under its place in the list (which every sort, search and chip
  // changes). A stubbed PC answers every get_bars with bars whose price level belongs to the trade asked for (entry + exit time are unique per row of
  // the fixture board); the CHART pill viewer and the OPEN N CHARTS gallery are then opened after a chip, a search, a LIST | TABLE switch and a header
  // re-sort, and the price axis of what the page DREW must sit on that trade's own level
  async function chartKeyInteract(d,w,cfg){
    var C={steps:[],all:null,orb:null,nz:null,sorted:null,ttm:null,req:0,err:null};
    var F=function(){return d.querySelector('[data-lglist-frame="nt8"]');};
    var rows0=w._paperCandleRows||[],lv={},lvById={};
    rows0.forEach(function(x,k){lv[x._et+'|'+x._xt2]=20000+1500*(k+1);lvById[x._pid]=20000+1500*(k+1);});
    w.__ckReq=[];
    w.__ckMk=function(p){var L=lv[p.entry_time+'|'+p.exit_time]||5000,bars=[],i;
      for(i=0;i<60;i++){var hh=9+Math.floor((30+i)/60),mm=(30+i)%60,c=L+((i%5)-2)*3;
        bars.push({t:'2026-08-12 '+('0'+hh).slice(-2)+':'+('0'+mm).slice(-2)+':00',o:c-1,h:c+4,l:c-4,c:c});}
      return {ok:true,bars:bars,entry_idx:20,exit_idx:40,overlays:{}};};
    w.eval("cmdRef={doc:function(){var rec={};return {set:function(c){rec.c=c;window.__ckReq.push(c.payload.entry_time+'|'+c.payload.exit_time);return Promise.resolve();},onSnapshot:function(cb){setTimeout(function(){cb({data:function(){return {status:'done',result:window.__ckMk(rec.c.payload)};}});},0);return function(){};}};}}");
    var ids=function(){return [].map.call(F().querySelectorAll('[data-lgtrade]'),function(r){return r.getAttribute('data-lgtrade');});};
    var axis=function(sv){var n=[];[].forEach.call(sv.querySelectorAll('text'),function(e){var t=e.textContent;if(/^[0-9]{1,3}(,[0-9]{3})+$/.test(t))n.push(+t.replace(/,/g,''));});return n;};
    var judge=function(sv,id){var a=axis(sv),L=lvById[id];return {axis:a.length?[Math.min.apply(null,a),Math.max.apply(null,a)]:null,want:L,ok:a.length>0&&a.every(function(v){return Math.abs(v-L)<=60;})};};
    var shutAll=function(){var c=d.querySelector('#chart-close');if(c)c.click();var g=d.getElementById('gal-close');if(g)g.click();try{if(w._lwClose)w._lwClose();}catch(e){}try{if(w._mcClose)w._mcClose();}catch(e){}};
    var rowOf={};rows0.forEach(function(x){rowOf[x._pid]=x;});
    var url0=w.location.href;
    var viewPill=async function(n,id){
      var r=F().querySelector('[data-lgtrade="'+id+'"]'),b=r&&r.querySelector('[data-ptchart]'),res={kind:'pill',n:n,id:id,pill:!!b,svg:false,ok:false};
      if(!b)return res;
      // owner 12-12 (change log 95.53): the CHART pill opens the CHART PLATFORM on the trade - its market in every pane, the trade's own line (side,
      // entry time and price, exit) with PREV / NEXT over it once the chart library is there (a run without the web has none: then only the market)
      var m0=w._mcTrade,sp=null,x=rowOf[id]||{},pl={};
      w._mcTrade=function(q){sp=q;return m0.apply(this,arguments);};
      try{b.click();}finally{w._mcTrade=m0;}
      var bar=null,k;for(k=0;k<40&&!bar;k++){await pnSleep(50);bar=d.querySelector('[data-mctbar]');var es=d.querySelector('[data-mcstatus]');if(es&&/did not load/.test(es.textContent||''))break;}
      var ms=w._mcState?w._mcState():null;
      pl={asked:sp&&sp.trade?String(sp.trade._pid):null,open:!!ms,lib:!!(ms&&ms.lib),syms:ms?ms.panes.map(function(p){return p.sym;}):[],want:String((x._pb&&x._pb.instrument)||(x._psT&&x._psT.symbol)||''),
        bar:bar?_t1(bar):null,side:String(x._side||''),et:String(x._et||'').slice(5,16).replace('-','/'),ep:x._ep==null?null:(+x._ep).toFixed(2),nx:bar?!!bar.querySelector('[data-mctnext]')&&!!bar.querySelector('[data-mctprev]'):null,
        at:(w._paperCandleRows||[]).map(function(q){return q._pid;}).indexOf(id)+1,of:ids().length};   // PREV / NEXT walk the rows shown now
      shutAll();await pnSleep(30);pl.shut=!(w._mcState&&w._mcState());res.plat=pl;
      // ?oldchart=1 keeps the single-trade viewer (it also takes over when the platform cannot open a trade): THE BARS KEY is judged on it, as before
      try{w.history.replaceState(null,'',w.location.pathname+'?oldchart=1');}catch(e){}
      r=F().querySelector('[data-lgtrade="'+id+'"]');b=r&&r.querySelector('[data-ptchart]');
      if(b)b.click();
      // row 75 step 1: an NT8 paper trade opens the SHARED Lightweight Charts viewer ([data-lwchart]); the bars it fetched for the trade
      // (the PC's answer, under the trade's own key) are read off window._lwState().range - set as soon as the bars land, with or
      // without the chart library (a headless run may have no CDN). The old SVG viewer (#chart-body svg) is still judged when it opens.
      var lw=null;for(k=0;k<30&&!(lw&&lw.range);k++){await pnSleep(50);lw=(w._lwState&&d.querySelector('[data-lwchart]'))?w._lwState():null;}
      var sv=d.querySelector('#chart-body svg');
      if(lw){res.svg=true;res.lw=true;var L=lvById[id],rg=lw.range;res.axis=rg?[rg.lo,rg.hi]:null;res.want=L;res.no=lw.no;
        res.ok=!!(rg&&Math.abs(rg.lo-L)<=60&&Math.abs(rg.hi-L)<=60);}
      else{res.svg=!!sv;if(sv)Object.assign(res,judge(sv,id));}
      shutAll();try{w.history.replaceState(null,'',url0);}catch(e){}await pnSleep(30);
      return res;
    };
    var gallery=async function(n){
      var res={kind:'gallery',n:n,btn:false,ticked:[],cards:[]},btn=F().querySelector('[data-ptopen]');
      res.ticked=[].map.call(F().querySelectorAll('input[data-pttick]:checked'),function(c){var r=c.closest('[data-lgtrade]');return r?r.getAttribute('data-lgtrade'):null;});
      if(!btn)return res;
      res.btn=true;res.label=(btn.textContent||'').trim();
      btn.click();await pnSleep(250);
      // the gallery lists its trades in the order of the list (keepOrder), so card n is the n-th ticked trade
      [].forEach.call(d.querySelectorAll('#gal-body [data-gal]'),function(c,n){
        var k=c.getAttribute('data-gal'),id=res.ticked[n]||null,sv=c.querySelector('.galchart svg');
        var j=(sv&&id)?judge(sv,id):{ok:false,axis:null,want:null};
        res.cards.push(Object.assign({key:k,id:id,svg:!!sv},j));});
      shutAll();await pnSleep(30);
      return res;
    };
    var tickOnly=function(list){
      [].forEach.call(F().querySelectorAll('input[data-pttick]:checked'),function(c){c.click();});
      list.forEach(function(id){var r=F().querySelector('[data-lgtrade="'+id+'"]'),c=r&&r.querySelector('input[data-pttick]');if(c)c.click();});
    };
    var chip=function(c){famPick(d,w,[]);if(c.indexOf('fam:')===0)return famPick(d,w,[c.slice(4)]);var b=F().querySelector('[data-lgchip="'+c+'"]');if(b)b.click();return !!b;};
    var search=function(v){var i=F().querySelector('input[data-lgsearch]');if(i){i.value=v;i.dispatchEvent(new w.Event('input',{bubbles:true}));}return !!i;};
    var view=function(v){var b=F().querySelector('[data-lgview="'+v+'"]');if(b)b.click();return !!b;};
    try{
      var i,all=ids();C.all=all;
      // the CHART pill: the first two rows of the list, then the rows of a chip, of a search, of the table re-sorted and of a chip in the table
      for(i=0;i<2&&i<all.length;i++)C.steps.push(await viewPill('all-'+i,all[i]));
      chip('fam:ORB');C.orb=ids();
      for(i=0;i<C.orb.length;i++)C.steps.push(await viewPill('chip-orb-'+i,C.orb[i]));
      chip('ALL');search('NOISE');C.nz=ids();
      for(i=0;i<C.nz.length;i++)C.steps.push(await viewPill('search-'+i,C.nz[i]));
      search('');
      view('table');chip('ALL');
      var sb=F().querySelector('[data-psort="date"]');if(sb)sb.click();
      sb=F().querySelector('[data-psort="date"]');if(sb)sb.click();
      C.sorted=ids();
      for(i=0;i<2&&i<C.sorted.length;i++)C.steps.push(await viewPill('table-sorted-'+i,C.sorted[i]));
      chip('fam:TTM');C.ttm=ids();
      for(i=0;i<C.ttm.length;i++)C.steps.push(await viewPill('table-chip-ttm-'+i,C.ttm[i]));
      chip('ALL');view('list');
      // OPEN N CHARTS: two ticked rows, then the rows of a chip, the same ticks in the table, then a search
      var a2=ids();
      tickOnly([a2[0],a2[1]]);C.steps.push(await gallery('gallery-all'));
      chip('fam:ORB');tickOnly(ids());C.steps.push(await gallery('gallery-chip-orb'));
      view('table');C.steps.push(await gallery('gallery-chip-orb-table'));
      view('list');chip('ALL');search('TTM');tickOnly(ids());C.steps.push(await gallery('gallery-search-ttm'));
      search('');
    }catch(e){C.err=String(e&&e.stack?e.stack:e);}
    shutAll();
    C.req=w.__ckReq.length;
    try{w.eval('cmdRef=null');}catch(e2){}
    try{if(w.location.href!==url0)w.history.replaceState(null,'',url0);}catch(e4){}
    w._ptSel=null;w._ptChip=null;w._ptFams=null;w._ptQuery=null;
    try{w.renderApp();}catch(e3){}
    return C;
  }
  // ---- LEDGER step 11 on NT8 PAPER: the fixed page order, the own folds, one set of breakpoints, the previous board unchanged ----------------------
  function s11digest(s){var h1=0xdeadbeef,h2=0x41c6ce57;
    for(var i=0;i<s.length;i++){var c=s.charCodeAt(i);h1=Math.imul(h1^c,2654435761);h2=Math.imul(h2^c,1597334677);}
    h1=Math.imul(h1^(h1>>>16),2246822507)^Math.imul(h2^(h2>>>13),3266489909);h2=Math.imul(h2^(h2>>>16),2246822507)^Math.imul(h1^(h1>>>13),3266489909);
    return (h2>>>0).toString(16)+(h1>>>0).toString(16);}
  // every media / container rule with a width in it and a selector of the board (.p2 / #p2 / data-p2 / nt8) that matches something on the page now;
  // each width must be a house number. n counts the live rules, so a scan that sees nothing can be told from a clean one.
  function s11bp(d){
    var res={n:0,bad:[],widths:[]};
    Array.prototype.forEach.call(d.styleSheets,function(ss){
      var rules;try{rules=ss.cssRules;}catch(e){return;}
      (function walk(list){
        Array.prototype.forEach.call(list,function(rule){
          var cond=null;
          if(rule.media&&rule.cssRules)cond=rule.media.mediaText||'';
          else if(rule.conditionText!==undefined&&rule.cssRules)cond=rule.conditionText||'';
          if(cond!==null){
            var ws=cond.match(/(?:min|max)-width:\\s*[\\d.]+px/g);
            if(ws){
              var live=[];
              Array.prototype.forEach.call(rule.cssRules,function(ir){
                if(!ir.selectorText)return;
                ir.selectorText.split(',').forEach(function(sel){
                  sel=sel.trim();
                  if(!/\\.p2|#p2|data-p2|nt8/.test(sel))return;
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
  // the page as it is drawn now: the section markers (top / left / size under the board top), every fold (state, summary, header, body, stored choice),
  // REFRESH, the warning chips, the calendar and More stats folds, the breakpoint scan - and, for the plain page and the ?oldboards=1 page, the digests of the board
  function s11Read(d,w,nm){
    var bd=d.querySelector('.p2rh'),o={board:!!bd};
    if(!bd)return o;
    try{w.scrollTo(0,0);}catch(e){}   // measured from the top of the page (the strategy list panel is not sticky since LEDGER step 12)
    var b0=bd.getBoundingClientRect(),tx=function(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;};
    o.vw=w.innerWidth;o.vh=w.innerHeight;
    o.sec=[].map.call(d.querySelectorAll('[data-p2sec]'),function(e){var r=e.getBoundingClientRect();
      return {k:e.getAttribute('data-p2sec'),top:Math.round(r.top-b0.top),left:Math.round(r.left),h:Math.round(r.height),w:Math.round(r.width),inBoard:bd.contains(e),
        hid:!!e.closest('[hidden]')};});   // NT8 board fix 10-09: a section inside a closed fold (the System health children) is in the markup, with no box
    o.folds=[].map.call(d.querySelectorAll('[data-p2fold]'),function(f){
      var k=f.getAttribute('data-p2fold'),b=f.querySelector('.p2fold-hd'),s=f.querySelector('[data-p2sum]'),bb=f.querySelector('.p2fold-body');
      var hr=b?b.getBoundingClientRect():null,sr=s?s.getBoundingClientRect():null;
      var x={k:k,exp:b?b.getAttribute('aria-expanded'):null,hidden:bb?bb.hidden:null,sum:tx(s),sumH:sr?Math.round(sr.height):null,hdH:hr?Math.round(hr.height):null,
        clip:s?(s.scrollWidth>s.clientWidth+1):null,bodyLen:bb?tx(bb).length:0,inSec:!!f.closest('.p2rh'),inSide:!!f.closest('[data-lgframe-side]'),
        ls:(function(){try{return w.localStorage.getItem('el_lg_'+k+'_nt8');}catch(e){return 'ERR';}})(),tip:b?b.getAttribute('title'):null,
        par:(function(){var p=f.parentElement?f.parentElement.closest('[data-p2fold]'):null;return p?p.getAttribute('data-p2fold'):null;})()};
      // NT8 board fix 10-09: the status summary is ONE sentence of whole tokens that may wrap to a second line (line pitch 16 px + 2 px gap); a token is never
      // cut: it sits fully inside the summary box (right and bottom edge). The per-warning detail is in the tooltip (title of the header) and the body chips.
      if(k==='status'&&s){var tk=[].slice.call(s.querySelectorAll('.p2st')),t0=tk.length?tk[0].offsetTop:0,sbx=s.getBoundingClientRect();
        x.tok=tk.map(function(e){var er=e.getBoundingClientRect();
          return {t:tx(e),line:1+Math.round((e.offsetTop-t0)/18),c:(typeof e.className==='string'?e.className:''),fit:er.right<=sbx.right+1&&er.bottom<=sbx.bottom+1,
            over:Math.max(Math.round(er.right-sbx.right),Math.round(er.bottom-sbx.bottom)),boxW:Math.round(sbx.width)};});
        x.bodyTxt=bb?tx(bb):'';}
      return x;});
    var rf=d.querySelector('[data-paperrefresh]'),rr=rf?rf.getBoundingClientRect():null;
    o.refresh=rf?{n:d.querySelectorAll('[data-paperrefresh]').length,vis:rr.width>0&&rr.height>0,right:Math.round(rr.right),inFold:!!rf.closest('.p2fold-body'),txt:tx(rf)}:null;
    o.warnChips=[].map.call(d.querySelectorAll('[data-lgstatus="p2"] .p2warn'),tx);   // LEDGER step 12: in the status line under the hero
    // NT8 board fix 10-09: which card each warning chip opens (the System health summary counts the cards that need a look), the status header row (the sentence,
    // then the auto-recover switch and REFRESH in .p2fold-act), the switch itself (its words as drawn: display:none text is left out) and the NEEDS YOU banner
    o.warnCards=[].map.call(d.querySelectorAll('[data-lgstatus="p2"] .p2warn'),function(e){return {card:e.getAttribute('data-p2warn')||'',txt:(tx(e)||'').replace(/^[^A-Za-z0-9]+/,'')};});
    var rbx=function(e){if(!e)return null;var r=e.getBoundingClientRect();return {top:Math.round(r.top-b0.top),bottom:Math.round(r.bottom-b0.top),left:Math.round(r.left),right:Math.round(r.right),w:Math.round(r.width),h:Math.round(r.height)};};
    var hdS=d.querySelector('.p2fold-hd[data-p2card="status"]'),actS=hdS?hdS.parentElement.querySelector('.p2fold-act'):null;
    o.statusRow={hd:rbx(hdS),act:rbx(actS),row:rbx(hdS?hdS.parentElement:null),rf:rbx(rf)};
    var wdE=d.querySelector('[data-p2wd]'),wdR=wdE?wdE.getBoundingClientRect():null;
    o.wdsw=wdE?{n:d.querySelectorAll('[data-p2wd]').length,vis:wdR.width>0&&wdR.height>0,toggle:wdE.getAttribute('data-wdtoggle'),inAct:!!wdE.closest('.p2fold-act'),
      inStatusAct:!!(actS&&actS.contains(wdE)),beforeRefresh:!!(rf&&(wdE.compareDocumentPosition(rf)&4)),txt:(wdE.innerText||'').replace(/\\s+/g,' ').trim(),
      state:tx(wdE.querySelector('[data-p2wdstate]')),statusOpen:hdS?hdS.getAttribute('aria-expanded'):null,box:rbx(wdE)}:null;
    var NE=d.querySelectorAll('[data-p2needs]');o.needsN=NE.length;
    if(NE.length){var n0=NE[0],np0=n0.previousElementSibling,nn0=n0.nextElementSibling;
      o.needs={role:n0.getAttribute('role'),key:tx(n0.querySelector('.p2needs-k')),
        lines:[].map.call(n0.querySelectorAll('.p2needs-line'),function(l){return {held:l.getAttribute('data-p2held'),txt:tx(l)};}),
        prev:np0?np0.getAttribute('data-p2sec'):null,next:nn0?nn0.getAttribute('data-p2sec'):null,inTop:!!(n0.parentElement&&n0.parentElement.hasAttribute('data-lgframe-top')),inSide:!!(n0.parentElement&&n0.parentElement.closest('[data-lgframe-side]')),box:rbx(n0)};}
    o.bp=s11bp(d);
    var cf=d.querySelector('[data-lgcalfold="p2"]'),mf=d.querySelector('[data-lgmore="p2"]');
    o.calOpen=cf?cf.getAttribute('aria-expanded'):null;o.moreOpen=mf?mf.getAttribute('aria-expanded'):null;
    var rl=d.querySelector('[data-p2col="side"]');
    if(rl){var rc=rl.getBoundingClientRect(),rs=rl.closest('[data-lgframe-side]');o.rail={top:Math.round(rc.top-b0.top),left:Math.round(rc.left),pos:w.getComputedStyle(rl).position,sidePos:rs?w.getComputedStyle(rs).position:null};}
    // LEDGER step 12: the shared page frame, the status line under the hero, the chart foot, the Filters row of the strategy list
    var bx=function(e){if(!e)return null;var r=e.getBoundingClientRect(),cs=w.getComputedStyle(e);
      return {top:Math.round(r.top-b0.top),bottom:Math.round(r.bottom-b0.top),left:Math.round(r.left),right:Math.round(r.right),w:Math.round(r.width),h:Math.round(r.height),pos:cs.position,ov:cs.overflowY};};
    var secs=function(e){return e?[].map.call(e.querySelectorAll('[data-p2sec]'),function(x){return x.getAttribute('data-p2sec');}):null;};
    var FR=d.querySelectorAll('[data-lgframe="p2"]');o.frameN=FR.length;
    if(FR.length){var F0=FR[0],fcs=w.getComputedStyle(F0),fr0=F0.getBoundingClientRect(),par=F0.parentElement,pr=par.getBoundingClientRect(),pcs=w.getComputedStyle(par);
      var pl=pr.left+(parseFloat(pcs.paddingLeft)||0)+(parseFloat(pcs.borderLeftWidth)||0),prr=pr.right-(parseFloat(pcs.paddingRight)||0)-(parseFloat(pcs.borderRightWidth)||0);
      var T=F0.querySelector('[data-lgframe-top="p2"]'),S=F0.querySelector('[data-lgframe-side="p2"]'),R=F0.querySelector('[data-lgframe-rest="p2"]'),K=F0.querySelectorAll('[data-lgframe-kpis]');
      o.frame={maxW:fcs.maxWidth,disp:fcs.display,w:Math.round(fr0.width*10)/10,parW:Math.round((prr-pl)*10)/10,gapL:Math.round((fr0.left-pl)*10)/10,gapR:Math.round((prr-fr0.right)*10)/10,inBoard:bd.contains(F0),
        kpiN:K.length,kpi:bx(K[0]),inKpi:secs(K[0]),top:bx(T),side:bx(S),sideIn:bx(S?S.querySelector('.lg-frame-side-in'):null),rest:bx(R),inTop:secs(T),inSide:secs(S),inRest:secs(R),
        topKids:T?[].map.call(T.children,function(x){return x.getAttribute('data-p2sec');}):null,
        handle:S?S.querySelectorAll('[data-p2side]').length:0,handleAll:d.querySelectorAll('[data-p2side]').length,handleBox:bx(d.querySelector('[data-p2side]'))};}
    var SL=d.querySelectorAll('[data-lgstatus="p2"]');o.statusN=SL.length;
    if(SL.length){var s0=SL[0],pv=s0.previousElementSibling,nx=s0.nextElementSibling;
      o.status={prev:pv?pv.getAttribute('data-p2sec'):null,next:nx?nx.getAttribute('data-p2sec'):null,inTop:!!(s0.parentElement&&s0.parentElement.hasAttribute('data-lgframe-top')),inSide:!!(s0.parentElement&&s0.parentElement.closest('[data-lgframe-side]')),
        inHero:!!s0.closest('.lg-hero'),fold:!!s0.querySelector('[data-p2fold="status"]'),refresh:!!s0.querySelector('.p2fold-act [data-paperrefresh]'),warn:s0.querySelectorAll('.p2warn').length};}
    var hc=d.querySelector('.p2rh .lg-hero-chips');o.heroChips=hc?{kids:hc.children.length,txt:tx(hc)}:null;
    // owner 12-01 (board 209): the caption line (the old chart foot) is gone, its words are the hover of the ALL pill. Owner 12-25: every control of the
    // chart stands in ONE column (.lgc-col) left of the plot, above it on a phone
    var cw=d.getElementById('p2-chart'),CR=d.querySelectorAll('[data-p2sec="chart"] .lgc-col'),ap=d.querySelectorAll('[data-p2sec="pills"] [data-pcwin="ALL"]');
    o.chartFootN=d.querySelectorAll('[data-lgchartfoot]').length;o.chartDrawn=!!cw;o.chartRowN=CR.length;
    if(CR.length){var c0=CR[0];
      o.chartRow={left:bx(c0).left,chartRight:cw?bx(cw).left+bx(cw).w:null,top:bx(c0).top,bottom:bx(c0).bottom,h:bx(c0).h,chartBottom:cw?bx(cw).bottom:null,chartTop:cw?bx(cw).top:null,pills:!!c0.querySelector('[data-p2sec="pills"]'),
        allN:ap.length,help:ap.length?(ap[0].getAttribute('title')||''):null};}
    o.keyOnPills=d.querySelectorAll('[data-p2sec="pills"] .p2rhkey').length;
    var FLT=d.querySelectorAll('[data-lgfilters="p2"]');o.filtN=FLT.length;
    if(FLT.length){var f0=FLT[0],fb=f0.querySelector('[data-lgfilt="p2"]'),fy=f0.querySelector('.lg-filters-body'),ll=f0.closest('[data-lglist="p2"]'),lh=ll?ll.querySelector('.lg-list-hd'):null;
      var cnt=function(root,sel){return root?root.querySelectorAll(sel).length:0;},onTx=function(sel){var e=fy?fy.querySelector(sel):null;return e?tx(e):null;};
      var CT={kind:'[data-pkind]',fam:'[data-pfam]',sort:'[data-lsort]',base:'[data-pbase]'},ins={},outs={};
      for(var ck in CT){ins[ck]=cnt(fy,CT[ck]);outs[ck]=cnt(bd,CT[ck])-ins[ck];}
      var pbe=fy?fy.querySelector('[data-pbase]'):null;
      o.filt={exp:fb?fb.getAttribute('aria-expanded'):null,hidden:fy?fy.hidden:null,sum:tx(f0.querySelector('[data-lgfiltsum="p2"]')),afterHd:!!(f0.parentElement&&f0.parentElement.classList.contains('lg-listmore-body')&&f0.parentElement.firstElementChild===f0),inList:!!ll,ins:ins,out:outs,
        on:{kind:onTx('[data-pkind].on'),fam:onTx('[data-pfam].on'),sort:onTx('[data-lsort].on'),base:pbe?pbe.getAttribute('aria-checked'):null},
        ls:(function(){try{return w.localStorage.getItem('el_lg_filters_p2');}catch(e){return 'ERR';}})()};}
    // the keeps: tick boxes + OPEN N CHARTS, the per-strategy filters, the strategy switches, the calendar days, the auto-recover switch
    o.keeps={ticks:d.querySelectorAll('input[data-pttick]').length,openBtn:!!d.querySelector('[data-ptopen]'),allCharts:!!d.querySelector('[data-ptallcharts]'),
      kind:d.querySelectorAll('[data-pkind]').length,fam:d.querySelectorAll('[data-pfam]').length,sort:d.querySelectorAll('[data-lsort]').length,base:!!d.querySelector('[data-pbase]'),
      rows:d.querySelectorAll('[data-lglist-frame="nt8"] [data-lgtrade]').length,sw:d.querySelectorAll('[data-lglist="p2"] [data-lgsw]').length,calDays:d.querySelectorAll('[data-lgcalday]').length,wd:d.querySelectorAll('[data-wdtoggle]').length,
      wdInAct:!!d.querySelector('[data-lgstatus="p2"] .p2fold-act [data-p2wd][data-wdtoggle]'),wdInBody:!!d.querySelector('.p2fold-body [data-p2wd]'),frame:d.querySelectorAll('[data-lglist-frame="nt8"]').length};
    o.oldMarks=OLDMARKS.filter(function(s){return !!d.querySelector(s);});
    o.flagConst=(function(){try{return w.eval('typeof LEDGER_OLDBOARDS');}catch(e){return 'error';}})();
    if(nm==='paper2'||nm==='flag-paper2'){
      // the chart and the calendar settle on one height over a few fit passes; the two pages are compared settled (12-31: one was a pass behind, 346 against 352 px)
      var fz=[].filter.call(bd.querySelectorAll('.lgc-main *'),function(e){return e._lgFit;});for(var fi=0;fi<4;fi++)fz.forEach(function(e){e._lgFit();});
      var css=[].map.call(bd.querySelectorAll('style'),function(s){return s.textContent;}).join('\\n');
      var tree=[].map.call(bd.querySelectorAll('*'),function(e){
        var cl=(typeof e.className==='string'?e.className:'').trim().split(/\\s+/).filter(Boolean).sort().join('.');
        var at=[].map.call(e.attributes,function(a){return a.name;}).filter(function(n){return n!=='class';}).sort().join(',');
        return e.tagName.toLowerCase()+'.'+cl+'|'+at;}).join('\\n');
      // the lines themselves, so a tree mismatch can SAY which element differs instead of printing two hashes
      o.dig={css:s11digest(css),cssLen:css.length,tree:s11digest(tree),treeN:bd.querySelectorAll('*').length,fit:['.lg-cal-panel','[data-p2sec="chart"]','[data-p2sec="chart"] .lgc-bar','[data-p2sec="chart"] .lgc-key'].map(function(q){var e=bd.querySelector(q);return e?Math.round(e.getBoundingClientRect().height*10)/10:null;}),lines:tree.split('\\n'),
        folds:bd.querySelectorAll('[data-p2fold],[data-p2sec],.p2own,.p2fold-hd').length};
    }
    return o;
  }
  // every fold opens on a click and shows its content, then closes again (and each state is stored); a warning chip opens its card; then the two shared folds
  function s11Folds(d,w){
    var R={folds:{}},tx=function(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():'';};
    var LSg=function(k){try{return w.localStorage.getItem('el_lg_'+k+'_nt8');}catch(e){return 'ERR';}};
    var btn=function(k){return d.querySelector('.p2fold-hd[data-p2card="'+k+'"]');};
    var body=function(k){return d.getElementById('p2fold-'+k);};
    var vis=function(e){var r=e.getBoundingClientRect();return r.width>0&&r.height>0;};
    var keys=[].map.call(d.querySelectorAll('[data-p2fold]'),function(f){return f.getAttribute('data-p2fold');});
    // NT8 board fix 10-09: capture / nt / recon / gate sit inside the System health fold. The keys come in document order (parent first); a child is clicked with
    // its parent OPEN (nobody can click what is hidden, and its body has no box while the parent is closed), and the parent goes back to what it was afterwards.
    var parentOf=function(k){var f=d.querySelector('[data-p2fold="'+k+'"]'),p=f&&f.parentElement?f.parentElement.closest('[data-p2fold]'):null;return p?p.getAttribute('data-p2fold'):null;};
    keys.forEach(function(k){
      var o={},b=btn(k);
      if(!b){R.folds[k]={btn:false};return;}
      var pk=parentOf(k),pWas=null;
      if(pk&&btn(pk)){pWas=btn(pk).getAttribute('aria-expanded');if(pWas!=='true')btn(pk).click();}
      o.parent=pk;
      o.btn=true;o.was=b.getAttribute('aria-expanded');
      if(o.was==='true')b.click();
      o.closed=btn(k).getAttribute('aria-expanded');o.closedHidden=body(k).hidden;o.lsClosed=LSg(k);
      btn(k).click();
      var bb=body(k);
      o.exp=btn(k).getAttribute('aria-expanded');o.hidden=bb.hidden;o.len=tx(bb).length;o.vis=vis(bb);o.ls=LSg(k);
      if(k==='status'){var chips=[].slice.call(bb.querySelectorAll('.lg-chip')),wc=[].slice.call(bb.querySelectorAll('.p2warn'));
        o.chips=chips.length;o.chipsVis=chips.filter(vis).length;o.warn=wc.length;o.warnVis=wc.filter(vis).length;}
      btn(k).click();
      o.back=btn(k).getAttribute('aria-expanded');o.backHidden=body(k).hidden;o.lsBack=LSg(k);
      if(o.was==='true')btn(k).click();
      if(pk&&btn(pk)&&pWas!=='true')btn(pk).click();
      R.folds[k]=o;
    });
    // a warning chip opens the card that explains it (and the choice is stored)
    var wcb=d.querySelector('[data-p2warn="recon"]'),rb=btn('recon');
    if(wcb&&rb){var hb=btn('health'),hw=hb?hb.getAttribute('aria-expanded'):null;
      if(hb&&hw==='true')hb.click();   // the System health fold starts closed: the chip has to open it as well as the card inside it
      var rw=rb.getAttribute('aria-expanded');if(rw==='true')rb.click();
      wcb.click();R.warnOpens={exp:btn('recon').getAttribute('aria-expanded'),hidden:body('recon').hidden,ls:LSg('recon'),shown:vis(body('recon')),
        hExp:hb?btn('health').getAttribute('aria-expanded'):null,hHidden:hb?body('health').hidden:null,hLs:hb?LSg('health'):null};
      if(rw!=='true')btn('recon').click();
      if(hb&&btn('health').getAttribute('aria-expanded')!==hw)btn('health').click();}
    // the two shared folds (they redraw the board): More stats and the calendar
    [['more','[data-lgmore="p2"]','p2-more'],['cal','[data-lgcalfold="p2"]','p2-cal']].forEach(function(s){
      var b=d.querySelector(s[1]);if(!b){R[s[0]]={btn:false};return;}
      var o={btn:true,was:b.getAttribute('aria-expanded')};
      if(o.was==='true'){b.click();b=d.querySelector(s[1]);}
      b.click();var p=d.getElementById(s[2]);
      o.exp=d.querySelector(s[1]).getAttribute('aria-expanded');o.hidden=p?p.hidden:null;o.len=tx(p).length;o.vis=p?vis(p):false;
      d.querySelector(s[1]).click();o.back=d.querySelector(s[1]).getAttribute('aria-expanded');
      if(o.was==='true')d.querySelector(s[1]).click();
      R[s[0]]=o;
    });
    return R;
  }
  // MONO: nothing the step drew has a hue - the hero, the status line (LEDGER step 12, with the status chips), every fold row (title, summary, chevron), REFRESH,
  // the pills row, the chart foot and the Filters row of the strategy list (step 12)
  function s11Mono(d,w){
    var roots=[].slice.call(d.querySelectorAll('.lg-hero,[data-lgstatus="p2"],.p2needs,.p2fold-row,.p2ctl,[data-lgchartfoot="p2"],[data-lgfilters="p2"]')),n=0,bad=[];
    roots.forEach(function(r){var x=hueScan(r,w);n+=x.checked;bad=bad.concat(x.bad);});
    return {roots:roots.length,checked:n,bad:bad.slice(0,8),theme:d.documentElement.getAttribute('data-theme')};
  }
  // LEDGER step 12: the Filters row of the strategy list - closed to start, a click opens it and shows every control (their trays one line each), a control
  // works with it open (Baselines only redraws the board: the row stays open and its summary names the choice), a second click closes it; each state stored
  function s12Filters(d,w){
    var R={},tx=function(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;};
    var LSf=function(){try{return w.localStorage.getItem('el_lg_filters_p2');}catch(e){return 'ERR';}};
    var B=function(){return d.querySelector('[data-lgfilt="p2"]');},BD=function(){return d.getElementById('p2-filters');};
    var SM=function(){return tx(d.querySelector('[data-lgfiltsum="p2"]'));};
    var vis=function(e){if(!e)return false;var r=e.getBoundingClientRect();return r.width>0&&r.height>0;};
    var CTL='[data-pkind],[data-pfam],[data-lsort],[data-pbase]';
    // on a page narrower than 1100 px the strategy list is a fold: it is opened first when it is closed, so the row can be seen, and closed again after
    var lf=d.querySelector('.p2fold-hd[data-p2card="list"]'),lfWas=lf?lf.getAttribute('aria-expanded'):null;
    if(lf&&lfWas!=='true')lf.click();
    // v91.72: the Filters row sits inside the list's ONE More fold: opened first (in place, no redraw)
    var mf=d.querySelector('[data-lglistmorebtn="p2"]');if(mf&&mf.getAttribute('aria-expanded')!=='true')mf.click();
    if(!B()||!BD()){R.btn=false;return R;}
    R.btn=true;R.start={exp:B().getAttribute('aria-expanded'),hidden:BD().hidden,ls:LSf(),sum:SM()};
    B().click();
    var bd=BD();
    R.open={exp:B().getAttribute('aria-expanded'),hidden:bd.hidden,vis:vis(bd),ls:LSf(),ctlN:bd.querySelectorAll(CTL).length,ctlVis:[].filter.call(bd.querySelectorAll(CTL),vis).length,
      trayMax:Math.max.apply(null,[0].concat([].map.call(bd.querySelectorAll('[data-ptray]'),function(t){return t.clientHeight;})))};
    var pb=bd.querySelector('[data-pbase]');
    if(pb){
      pb.click();
      var pb2=BD()?BD().querySelector('[data-pbase]'):null;
      R.base={exp:B()?B().getAttribute('aria-expanded'):null,hidden:BD()?BD().hidden:null,sum:SM(),on:pb2?pb2.getAttribute('aria-checked'):null};
      if(pb2)pb2.click();
      var pb3=BD()?BD().querySelector('[data-pbase]'):null;
      R.baseBack={exp:B()?B().getAttribute('aria-expanded'):null,sum:SM(),on:pb3?pb3.getAttribute('aria-checked'):null};
    }
    if(B())B().click();
    R.closed={exp:B()?B().getAttribute('aria-expanded'):null,hidden:BD()?BD().hidden:null,ls:LSf()};
    if(lf&&lfWas!=='true'){var lf2=d.querySelector('.p2fold-hd[data-p2card="list"]');if(lf2&&lf2.getAttribute('aria-expanded')==='true')lf2.click();}
    try{w.localStorage.removeItem('el_lg_filters_p2');}catch(e){}
    return R;
  }
  // a REAL reload of a page under test (a fresh window: only localStorage survives) - every fold is opened, the page reloaded, it is read, every fold is
  // closed, the page reloaded again and read. The board is seeded the way a case is, but the fold choices are left alone.
  async function s11Reload(vpw,vph,tag){
    var res={vp:vpw,tag:tag,steps:{}},fr=document.createElement('iframe'),id='fr_'+tag;
    fr.id=id;fr.style.cssText='width:'+vpw+'px;height:'+vph+'px;border:0;display:block';fr.src='../index.html';
    document.body.appendChild(fr);
    var loaded=function(){return new Promise(function(r){var h=function(){fr.removeEventListener('load',h);r();};fr.addEventListener('load',h);});};
    var seed=async function(){
      for(var t=0;t<4;t++){
        var w=fr.contentWindow;try{w.renderAuth=function(){};}catch(e){}
        var ok=w.eval("(function(){try{localStorage.setItem('augurPrefs','{}');localStorage.setItem('el_lg_bars_p2','0');localStorage.setItem('el_lg_slines_p2','1');var F="+JSON.stringify(FIX)+";"
          +"window._paperTrades=F.trades;window._paperReports=F.reports;window._ntBtMatch=F.ntBt;window._ntBridge=F.ntBridge;window._paperLoaded=true;window._paperLoading=false;"
          +"window._paperTradeInfo=F.tradeInfo;window.__caveatFixes=F.cavFixes||[];window._p2Open={};window._paperOtherOn=null;window._paperLegOff=null;window._paperCurveWin=null;"
          +"activeTab='augur';augurSub='paper2';renderApp();return !!document.querySelector('.p2rh');}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
        if(ok===true)return 'OK';
        await pnSleep(700);
      }
      return 'no board';
    };
    var states=function(){var d=fr.contentDocument,o={};[].forEach.call(d.querySelectorAll('.p2fold-hd'),function(b){o[b.getAttribute('data-p2card')]=b.getAttribute('aria-expanded');});return o;};
    var lsAll=function(){var o={};try{S11K.forEach(function(k){o[k]=fr.contentWindow.localStorage.getItem('el_lg_'+k+'_nt8');});}catch(e){}return o;};
    // document order opens the System health fold before the folds inside it; the closing pass walks it backwards (the folds inside first, then the parent)
    var clickAll=function(rev){var l=[].slice.call(fr.contentDocument.querySelectorAll('.p2fold-hd'));if(rev)l.reverse();l.forEach(function(b){b.click();});};
    // LEDGER step 12: the Filters row of the strategy list (open / closed in el_lg_filters_p2)
    var filt=function(){var b=fr.contentDocument.querySelector('[data-lgfilt="p2"]');return b?b.getAttribute('aria-expanded'):null;};
    var lsFilt=function(){try{return fr.contentWindow.localStorage.getItem('el_lg_filters_p2');}catch(e){return 'ERR';}};
    var clickFilt=function(){var b=fr.contentDocument.querySelector('[data-lgfilt="p2"]');if(b)b.click();};
    var reload=async function(){var p=loaded();fr.contentWindow.location.reload();await p;await pnSleep(3500);hook(id);};
    try{
      await loaded();await pnSleep(3500);hook(id);
      try{S11K.forEach(function(k){fr.contentWindow.localStorage.removeItem('el_lg_'+k+'_nt8');});fr.contentWindow.localStorage.removeItem('el_lg_filters_p2');}catch(e){}
      res.seed1=await seed();drain(id);
      res.start=states();res.lsStart=lsAll();res.filtStart=filt();
      var startOpen=res.start;
      clickAll();res.opened=states();res.lsOpened=lsAll();
      clickFilt();res.filtOpened=filt();res.lsFiltOpened=lsFilt();
      await reload();res.seed2=await seed();
      res.afterReload=states();res.lsAfter=lsAll();res.err1=drain(id);res.filtAfter=filt();
      clickAll(true);res.closed=states();res.lsClosed=lsAll();
      clickFilt();res.filtClosed=filt();res.lsFiltClosed=lsFilt();
      await reload();res.seed3=await seed();
      res.afterReload2=states();res.err2=drain(id);res.filtAfter2=filt();
    }catch(e){res.err=String(e&&e.stack?e.stack:e);}
    try{S11K.forEach(function(k){fr.contentWindow.localStorage.removeItem('el_lg_'+k+'_nt8');});fr.contentWindow.localStorage.removeItem('el_lg_filters_p2');}catch(e){}
    try{fr.remove();}catch(e){}
    return res;
  }
  // keeps audit G7: a roll-splice trade opened in the trade panel carries a "Roll splice" line in its notes; a control trade has none. Each trade is
  // opened by a click on its row and read (the notes lines as [key, text]), then the panel is closed.
  async function rollInteract(d,w,cfg){
    var P=cfg.roll,R={trades:{}},PN='.lg-panel[data-lgpanel="nt8"]',q=function(s){return d.querySelector(s);};
    var F=function(){return q('[data-lglist-frame="nt8"]');};
    var shut=function(){try{w.ledgerTradePanelClose('nt8','api');}catch(e){}};
    try{
      w.renderApp();
      for(var i=0;i<P.ids.length;i++){
        var id=P.ids[i],o={row:false,open:false,trade:null,lines:[]};
        var row=F()?F().querySelector('[data-lgtrade="'+id+'"]'):null;
        o.row=!!row;
        if(row){
          (row.querySelector('.lg-c-sym')||row).click();
          await pnSleep(80);
          var p=q(PN);o.open=!!p;
          if(p){
            o.trade=p.getAttribute('data-lgpanel-trade');
            o.lines=[].map.call(p.querySelectorAll('[data-lgpanel-slot="notes"] .p2pn-line'),function(l){var kt=_t1(l.querySelector('.p2pn-k'))||'';return [kt,(_t1(l)||'').slice(kt.length).trim()];});
          }
        }
        shut();
        await pnSleep(30);
        R.trades[id]=o;
      }
    }catch(e){R.err=String(e&&e.stack?e.stack:e);}
    shut();w._ntPanelId=null;
    return R;
  }
  async function report(why){
    if(reported)return; reported=true;
    var out={why:why,cases:{}};
    try{['f','fp','fo','fm','fs','fx','fw','fz','fl','fk'].forEach(hook);}catch(e){}
    try{
      var fr=document.getElementById('f'), w=fr.contentWindow, d=fr.contentDocument;
      out.VERSION=w.eval('typeof VERSION!=="undefined"?VERSION:null');
      for(var i=0;i<CASES.length;i++){
        var nm=CASES[i][0], cfg=CASES[i][1], r={};
        fr=document.getElementById(cfg.frame||'f'); w=fr.contentWindow; d=fr.contentDocument;
        if(cfg.width){fr.style.width=cfg.width+'px';void fr.offsetWidth;void d.documentElement.offsetWidth;}   // the resizable frame: this case's viewport width
        var empty=!!(cfg.win&&cfg.win.__empty);
        var noinfo=!!(cfg.win&&cfg.win.__noinfo);
        var nobook=!!(cfg.win&&cfg.win.__nobook);
        var win=JSON.parse(JSON.stringify(cfg.win||{})); delete win.__empty; delete win.__noinfo; delete win.__nobook;
        drain(cfg.frame||'f');
        // a headless page draws no frames, and the long list shows its held-back rows from the next frame on: this case gets its frames from a timer
        var raf0=w.requestAnimationFrame;if(nm==='cap')w.requestAnimationFrame=function(cb){return w.setTimeout(function(){cb(w.performance.now());},16);};
        var th0=w.eval('prefs.theme');   // a panel case sets a theme of its own: every other case keeps what it had
        r.call=w.eval("(function(){try{"
          +"localStorage.setItem('augurPrefs',"+JSON.stringify(JSON.stringify(cfg.prefs||{}))+");"
          +"var F="+JSON.stringify(FIX)+";"
          +"window._paperTrades="+(empty?"[]":(cfg.more?("F.trades.concat("+JSON.stringify(cfg.more)+")"):"F.trades"))+";"
          +"window._paperReports="+(empty?"[]":(nobook?"F.reports.map(function(r){var c=Object.assign({},r);delete c.book;return c;})":((cfg.feedwarn||cfg.feedclean)?("F.reports.map(function(r,i){if(i)return r;var c=JSON.parse(JSON.stringify(r)),W="+JSON.stringify(cfg.feedwarn||{})+";Object.keys(c.legs||{}).forEach(function(k){"+(cfg.feedclean?"c.legs[k].warnings=[];":"")+"if(W[k])c.legs[k].warnings=(c.legs[k].warnings||[]).concat(W[k]);});return c;})"):"F.reports")))+";"
          +"window._ntBtMatch=F.ntBt;window._ntBridge=F.ntBridge;window._ntPreflight=null;"
          +"window._paperLoaded=true;window._paperLoading=false;"
          +"window._paperOtherOn=null;window._paperOtherOpen=null;window._paperFwdOpen=null;window._paperCurveWin=null;"
          +"window._paperTradeInfo="+(empty?"{bundle:true,n_total:0}":(noinfo?"{bundle:false,n_total:null}":"F.tradeInfo"))+";"
          // every lens-style bit of window state reset per case, so cases cannot bleed
          +"window._paperShowArchived=false;window._paperShowCfg=false;window._paperNtDetail=false;"
          +"window._paperMatrixScope='ALL';window._legSortCol=null;window._legSortDir=null;"
          +"window._paperFam=null;window._paperKind=null;window._paperBaseOnly=null;"
          +"window._paperLegOff=null;window._paperCalMonth=null;window._ptSel=null;window._p2Open={};"
          +"window._ptChip=null;window._ptFams=null;window._ptQuery=null;window._ptReach=null;window._ptRowId=null;window._paperSortCol=null;window._paperSortDir=null;"
          +"localStorage.removeItem('el_lg_view_nt8');"
          // LEDGER step 11: the remembered fold choices start empty in every case too
          +JSON.stringify(S11K)+".forEach(function(k){localStorage.removeItem('el_lg_'+k+'_nt8');});"
          // the per-browser LEDGER choices (More stats fold, calendar fold, calendar month) start empty in every case
          +"localStorage.removeItem('el_lg_stats_nt8');localStorage.removeItem('el_lg_cal_nt8b');localStorage.removeItem('el_lg_calmo_nt8');"
          // LEDGER step 12: the Filters row of the strategy list starts closed (no stored choice) in every case
          +"localStorage.removeItem('el_lg_filters_p2');localStorage.removeItem('el_lg_listmore_p2');"
          // owner 11-21: the last Sim101 cash this browser saw (the NT8 % base while NT is not answering) starts empty in every case
          +"localStorage.removeItem('el_nt_sim_cash');"
          +"var LS=Object.assign({'el_lg_bars_p2':'0','el_lg_slines_p2':'1'},"+JSON.stringify(cfg.ls||{})+");for(var lk in LS)localStorage.setItem(lk,LS[lk]);"
          +"var W="+JSON.stringify(win)+";for(var k in W)window[k]=W[k];"
          +(cfg.theme?("prefs.theme="+JSON.stringify(cfg.theme)+";applyTheme();"):"")
          +(cfg.density?("prefs.density="+JSON.stringify(cfg.density)+";applyTheme();"):"")
          +"activeTab='augur';augurSub="+JSON.stringify(cfg.sub)+";renderApp();return 'OK';"
          +"}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
        var ap=d.getElementById('app');
        r.appLen=ap?ap.innerHTML.length:-1;
        // ---- the LEGS table: the one whose rows carry data-paperleg
        var legRows=d.querySelectorAll('tr[data-paperleg],tr[data-paperother]');
        var listRows=d.querySelectorAll('[data-lglist="p2"] [data-lgrow]');
        r.legRows=legRows.length+listRows.length;
        r.legHead=0; r.colBad=[];
        if(legRows.length){
          var tbl=legRows[0].closest('table');
          var th=tbl?tbl.querySelectorAll('thead th'):[];
          r.legHead=th.length;
          for(var k=0;k<legRows.length;k++){
            if(legRows[k].cells.length!==th.length){
              r.colBad.push(legRows[k].getAttribute('data-paperleg')+' has '+legRows[k].cells.length
                            +' cells against '+th.length+' headings');
              break;}}
        }
        // PAPER plus sidebar: the legacy LEGS panel lives in a sticky left column.
        // Counting it here so a future refactor cannot silently drop the panel while
        // the tab still renders - which is exactly how it was missing in the first
        // place, and no gate noticed.
        r.sideBar=d.querySelectorAll('[data-p2side]').length;
        r.legsInSide=0;
        try{var _lr=d.querySelector('tr[data-paperleg],[data-lglist="p2"] [data-lgrow]');
            var _sb=d.querySelector('[data-p2side]');
            // since 2026-09-14 the rail can sit on either side; it carries data-p2col="side"
            var _side=d.querySelector('[data-p2col="side"]')||(_sb&&_sb.parentElement?_sb.parentElement.firstElementChild:null);
            if(_lr&&_sb&&_side)
              r.legsInSide=_side.contains(_lr)?1:0;}catch(_e){}
        // from 1100 px the frame is a LEFT sidebar (.lg-lside): the strategy list sits inside [data-lgframe-side] and left of the top block; no drag bar [data-p2side]
        r.lside=0;r.listInSide=0;r.listLeft=0;r.sideGeo=null;
        try{var _fz=d.querySelector('.lg-frame.lg-lside'),_fsd=d.querySelector('[data-lgframe-side="p2"]'),_ftp=d.querySelector('[data-lgframe-top="p2"]'),_fl=d.querySelector('[data-p2col="side"][data-p2sec="list"]');
            if(_fz&&_fsd&&_ftp){r.lside=1;var _sr=_fsd.getBoundingClientRect(),_tr=_ftp.getBoundingClientRect();
              r.listInSide=(_fl&&_fsd.contains(_fl)&&_fsd.contains(d.querySelector('tr[data-paperleg],[data-lglist="p2"] [data-lgrow]')||_fl))?1:0;
              r.listLeft=(_fl&&_fl.getBoundingClientRect().right<=_tr.left+1&&_sr.right<=_tr.left+1)?1:0;
              r.sideGeo={sideRight:Math.round(_sr.right),topLeft:Math.round(_tr.left)};}}catch(_e3){}
        // GEOMETRY, not just existence: the owner rejected two sidebars whose controls
        // wrapped into multi-line blobs, and every structural gate passed on both. A
        // segmented tray is one line of chips - if any tray in the sidebar renders
        // taller than ~2 lines, the layout has collapsed into wrapping again.
        // (LEDGER step 12: the trays sit in the Filters row, closed to start, so they read 0 here; the Filters run, s12Filters, measures them open.)
        r.sideTrayMax=0;
        try{var _sb2=d.querySelector('[data-p2side]');
            var _col=d.querySelector('[data-p2col="side"]')||(_sb2&&_sb2.parentElement?_sb2.parentElement.firstElementChild:null);
            if(_col){var _trays=_col.querySelectorAll('[data-ptray]');
              for(var _ti=0;_ti<_trays.length;_ti++)
                r.sideTrayMax=Math.max(r.sideTrayMax,_trays[_ti].clientHeight);}}catch(_e2){}
        // NOISE #422 row + the 10s capture-health lines (both injected into the fixture by main())
        r.legKeys=[];for(var lk=0;lk<legRows.length;lk++)r.legKeys.push(legRows[lk].getAttribute('data-paperleg')||legRows[lk].getAttribute('data-paperother'));
        for(var lk2=0;lk2<listRows.length;lk2++)r.legKeys.push(listRows[lk2].getAttribute('data-lgrow'));
        var _gk=function(g){return [].map.call(d.querySelectorAll('[data-lglist="p2"] .lg-grp[data-lggroup="'+g+'"] [data-lgrow]'),function(x){return x.getAttribute('data-lgrow');});};
        r.bookRowKeys=[].map.call(d.querySelectorAll('tr[data-paperleg]'),function(x){return x.getAttribute('data-paperleg');}).concat(_gk('book'));
        r.otherRowKeys=[].map.call(d.querySelectorAll('tr[data-paperother]'),function(x){return x.getAttribute('data-paperother');}).concat(_gk('fwd'),_gk('other'),_gk('retired'));
        var _hid=[].slice.call(d.querySelectorAll('.p2fold-body[hidden]'));_hid.forEach(function(e){e.hidden=false;});
        var _det=[].slice.call(d.querySelectorAll('details[data-lgdetails]:not([open])'));_det.forEach(function(e){e.open=true;});
        var _bt=d.body?d.body.innerText:'';
        _hid.forEach(function(e){e.hidden=true;});_det.forEach(function(e){e.open=false;});
        r.capNQ=(_bt.match(/10s capture NQ: [^\\n]*/)||[''])[0];
        r.capES=(_bt.match(/10s capture ES: [^\\n]*/)||[''])[0];
        var _gc=d.querySelector('a[href="http://127.0.0.1:8392"]');
        r.gateChip=_gc?(_gc.textContent||'').trim():'';
        r.sortable=d.querySelectorAll('[data-lsort]').length;
        r.colsCtl=d.querySelectorAll('[data-papercols]').length;
        // ---- the TRADES table
        var body=d.getElementById('ptrades-body');
        var fr0=d.querySelector('[data-lglist-frame="nt8"]');
        var trows=body?body.querySelectorAll('tr[data-ptrow]'):(fr0?fr0.querySelectorAll('[data-lgtrade]'):[]);
        r.tradeRows=trows.length;
        r.tradeLegs={}; r.redNoNt=[]; r.crowned={}; r.crownIcons=[];
        for(var j=0;j<trows.length;j++){
          var cells=trows[j].cells||[];
          var _lc=trows[j].querySelector('[data-pc="leg"]')||cells[2];var legTxt=_lc?_lc.innerText.trim():'';
          // the crown glyph rides inside the LEG cell, so strip it for the label compare
          legTxt=legTxt.replace(/\\u0001?\\uD83D\\uDC51\\uFE0F?/g,'').trim();
          r.tradeLegs[legTxt]=(r.tradeLegs[legTxt]||0)+1;
          var _ec=trows[j].querySelector('[data-pc="eng"]')||trows[j].querySelector('.lg-c-slot')||cells[0];var chips=_ec?_ec.querySelectorAll('span'):[];
          for(var c=0;c<chips.length;c++){
            var t=(chips[c].textContent||'').trim();
            if(t.indexOf('NT')!==0)continue;
            var col=(chips[c].getAttribute('style')||'');
            if((col.indexOf('e24b4a')>=0||col.indexOf('var(--red)')>=0)&&t.indexOf('\\u2717')>0)r.redNoNt.push(legTxt);
          }
        }
        // ---- crowns actually drawn, by leg key, in the LEGS table
        for(var q=0;q<legRows.length;q++){
          var key=legRows[q].getAttribute('data-paperleg')||legRows[q].getAttribute('data-paperother');
          r.crowned[key]=(legRows[q].innerHTML.indexOf('\\uD83D\\uDC51')>=0)?1:0;
        }
        for(var q2=0;q2<listRows.length;q2++){
          // owner 11-30 (board 193): on the shared strategy list the crown left the row (a one-off icon); its sentence is the 'Champion' line of the row's expansion
          var _ck=listRows[q2].getAttribute('data-lgrow'),_cb=listRows[q2].closest('[data-lglist]').querySelector('[data-lgrowmorebody="'+_ck+'"]'),_cl=_cb?_cb.querySelectorAll('.lg-x-champ'):[];
          r.crowned[_ck]=(_cl.length===1&&/^Champion: \\S/.test((_cl[0].textContent||'').trim()))?1:0;
          if(listRows[q2].innerHTML.indexOf('\\uD83D\\uDC51')>=0)r.crownIcons.push(_ck);
        }
        // EXIT-DAY money (owner GO 2026-10-02): day headers read CLOSED, a still-open trade sits under its own
        // header with an unrealised mark, and the DAILY REPORTS table names the close day and carries BOOK $.
        r.openMarks=body?(body.innerText.match(/unrealised/g)||[]).length:(fr0?(fr0.textContent.match(/unrealised/g)||[]).length:0);
        r.dayHdrs=[].map.call(d.querySelectorAll('#ptrades-body tr.p2day'),function(x){return x.innerText.replace(/\\s+/g,' ').trim();});
        r.heroBig=[].map.call(d.querySelectorAll('#p2-hero-value'),function(x){return x.innerText;}).join('|');
        r.closeDayTh=[].filter.call(d.querySelectorAll('th'),function(x){return x.textContent.indexOf('CLOSE DAY')>=0;}).length;
        r.bookTh=[].filter.call(d.querySelectorAll('th'),function(x){return x.textContent.indexOf('BOOK $')>=0;}).length;
        // LEDGER step 3 readout (PAPER * layout)
        function _num(t){var m=String(t||'').replace(/,/g,'').match(/(-?)\\$([0-9.]+)([kM]?)/);return m?(m[1]?-1:1)*parseFloat(m[2])*(m[3]==='k'?1e3:m[3]==='M'?1e6:1):null;}
        // LEDGER redesign step 9 (2026-11-01): the big number is NET EQUITY (realised + the mark of what is open), so the figure the
        // chart's solid line and the BOOK group total tie to is the REALISED one on the line under it. heroNum keeps reading that
        // realised figure - every check below is about it - and netEqNum / openNum are the big number and its unrealised half.
        var _hn=d.querySelector('[data-p2realized]')||d.querySelector('#p2-hero-value');
        r.heroNum=_hn?_num(_hn.textContent):null;
        var _hb=d.querySelector('#p2-hero-value');r.netEqNum=_hb?_num(_hb.textContent):null;
        var _ho=d.querySelector('[data-p2heroopen]');r.openNum=_ho?_num(_ho.textContent):0;
        var _hq=d.querySelector('#p2-hero-value [data-p2heroqual]');r.heroQual=_hq?(_hq.textContent||'').replace(/\\s+/g,' ').trim():null;
        var _hh=d.querySelector('.lg-hero');
        r.hero=_hh?{label:(_hh.querySelector('.lg-hero-label')||{}).innerText||'',today:(_hh.querySelector('.lg-hero-today')||{}).innerText||'',
          range:(_hh.querySelector('.lg-hero-range')||{}).innerText||'',
          // owner 10-31 (live page): the open line DIRECTLY under the big number ('open -$X · N trades · not counted', or 'flat'), the range line under it
          under:(function(){var e=d.getElementById('p2-hero-under');return e?e.innerText.replace(/\\s+/g,' ').trim():null;})(),
          underPrev:(function(){var e=d.getElementById('p2-hero-under');return (e&&e.previousElementSibling)?e.previousElementSibling.id:null;})(),
          underNext:(function(){var e=d.getElementById('p2-hero-under');return (e&&e.nextElementSibling)?e.nextElementSibling.id:null;})(),
          openInRange:!!_hh.querySelector('.lg-hero-range [data-p2heroopen]'),
          parts:['.lg-hero-main','.lg-hero-label','.lg-hero-big','.lg-hero-today','.lg-hero-range','.lg-hero-chips'].map(function(q){return _hh.querySelector(q)?1:0;}).join(''),
          warnInChips:_hh.querySelectorAll('.lg-hero-chips .p2warn').length,chips:_hh.querySelectorAll('.lg-hero-chips .lg-chip').length,
          warnInStatus:d.querySelectorAll('[data-lgstatus="p2"] .p2warn').length}:null;
        // owner 11-21: the % beside the hero's today and realized figures (of the Sim101 account; only with a bridge snapshot)
        // owner 11-21 (ONE HERO GRID): the % sits in its row's % cell; figCls = the $ figure of the same row, label = the row's label cell
        r.p2pct=(function(){var o={};['today','realized'].forEach(function(k){var e=d.querySelector('.lg-hero [data-p2pct="'+k+'"]');
          var row=e?e.closest('.lg-hero-row'):null,fg=row?row.querySelector('.lg-hl-v span:last-child'):null,lb=row?row.querySelector('.lg-hl-l'):null;
          o[k]=e?{t:e.textContent.trim(),cls:e.className,tip:e.getAttribute('title')||'',figCls:fg?fg.className:'',inCell:!!e.closest('.lg-hl-p'),
            label:lb?lb.textContent.trim():'',cached:e.hasAttribute('data-p2pctcached'),base:e.getAttribute('data-p2pctbase'),pre:e.getAttribute('data-p2pctpre')}:null;});return o;})();
        // v91.70 (owner 11-21 'put the nt8 % on the chart'): the % axis ticks on the curve, the muted '(% n/a)' when no base was ever seen
        r.p2pctAxis=(function(){var sv=d.querySelector('#p2-chart > svg');if(!sv)return null;   // the plot itself: the line key above it (since 11-30) has small svgs of its own
          var t=sv.querySelectorAll('[data-lgpcttick]');
          var ti=t.length?((t[0].querySelector('title')||{}).textContent||''):'';
          return {n:t.length,usd:sv.querySelectorAll('[data-lgtick]').length,labels:[].map.call(t,function(x){return x.textContent.replace(ti,'').trim();}),tip:ti,
            usdLabels:[].map.call(sv.querySelectorAll('[data-lgtick]'),function(x){return x.textContent.trim();}),base:(w._p2Chart||{}).pctBase||null};})();
        r.p2pctNone=[].map.call(d.querySelectorAll('.lg-hero [data-p2pctnone]'),function(x){return x.getAttribute('data-p2pctnone');});
        // owner 11-21: every $ cell of the hero grid starts at one x, every % cell at one x (left edges in px, rows with that cell only)
        r.heroCols=(function(){var g=d.querySelector('.lg-hero .lg-hero-grid');if(!g)return null;
          var L=function(q){return [].map.call(g.querySelectorAll(q),function(c){return Math.round(c.getBoundingClientRect().left*10)/10;});};
          var bg=d.querySelector('.lg-hero .lg-hero-big');return {v:L('.lg-hl-v'),p:L('.lg-hl-p'),l:L('.lg-hl-l'),big:bg?Math.round(bg.getBoundingClientRect().left*10)/10:null};})();
        r.pills=[].map.call(d.querySelectorAll('.lg-pills button'),function(x){return x.textContent.trim();});
        r.pillActive=[].map.call(d.querySelectorAll('.lg-pills button.active'),function(x){return x.textContent.trim();});
        r.oldTabs=d.querySelectorAll('.p2rhtabs').length;
        r.mscopeCtl=d.querySelectorAll('.p2rail [data-mscope]').length;
        r.rowDays=[].map.call(d.querySelectorAll('#ptrades-body tr[data-ptrow],[data-lglist-frame="nt8"] [data-lgtrade]'),function(x){return x.getAttribute('data-pcd');});
        r.calDays=[].map.call(d.querySelectorAll('[data-pcalday],[data-lgcalday]'),function(x){return x.getAttribute('data-pcalday')||x.getAttribute('data-lgcalday');});
        // redesign step 10: the TRADES tile is gone - the count rides on the Net P&L tile's sub-line ('11 trades . 5 days')
        var _sv=d.querySelector('.p2rhstat .p2rhsv')||d.querySelector('[data-lgstat="net"] .lg-stat-sub');
        var _svm=_sv?String(_sv.textContent||'').match(/(\\d+)/):null;r.statTrades=_sv?(_svm?+_svm[1]:0):null;
        r.moneyHex=[].filter.call(d.querySelectorAll('#ptrades-body span.p2num, #p2legs span.p2num, .p2rhstat .p2rhsv span, [data-pcalday] div, tr[data-p2bookhd] span, tr[data-p2fwdhd] span, tr[data-p2otherhd] span, [data-lglist="p2"] .lg-row-val, [data-lglist="p2"] .lg-row-val *, [data-lglist="p2"] [data-p2grp] *, .lg-stats .lg-stat-val, .lg-more-panel .v, .lg-more-panel .v *, .lg-cal-panel [data-lgcalday], .lg-cal-panel [data-lgcalday] *'),function(x){return /#1d9e75|#e24b4a/i.test(x.getAttribute('style')||'');}).length;
        r.moneyMarks=[].map.call(d.querySelectorAll('#ptrades-body span.p2num, #p2legs span.p2num'),function(x){return x.innerText.trim();});
        // board 363: a row of the list prints '+$26.9k' (sign, no arrow) with the full amount on hover
        r.listMarks=[].map.call(d.querySelectorAll('[data-lglist="p2"] .lg-row-val'),function(x){return x.innerText.split(String.fromCharCode(10))[0].trim();});
        r.listShort=[].map.call(d.querySelectorAll('[data-lglist="p2"] .lg-row-val [data-lgk]'),function(x){return [x.textContent,x.getAttribute('data-lgk'),x.getAttribute('title')];});
        r.calMarks=[].map.call(d.querySelectorAll('[data-pcalday] > div:last-child'),function(x){return x.innerText.trim();})
          .concat([].map.call(d.querySelectorAll('[data-lgcalday] .m'),function(x){return x.innerText.trim();}));
        r.grpMarks=[].map.call(d.querySelectorAll('tr[data-p2bookhd] span:last-child, tr[data-p2fwdhd] > td > div > span:last-child, tr[data-p2otherhd] > td > div > span:last-child'),function(x){return x.innerText.trim();})
          .concat([].map.call(d.querySelectorAll('[data-p2grp] .lg-up, [data-p2grp] .lg-down'),function(x){return x.innerText.trim();})).filter(function(x){return x.indexOf('$')>=0;});
        r.maxDD=(function(){var o=null;[].forEach.call(d.querySelectorAll('.p2rhstat'),function(x){var l=x.querySelector('.p2rhsl');if(l&&/max drawdown/i.test(l.textContent))o=(x.querySelector('.p2rhsv')||{}).innerText||'';});
          var n2=d.querySelector('[data-lgstat="maxdd"] .lg-stat-val');if(n2)o=n2.innerText;return o;})();
        var _cs=d.querySelector('#p2-chart > svg'),_pc=w._p2Chart||null;
        r.chart=_cs?{h:+_cs.getAttribute('height'),dates:_cs.querySelectorAll('[data-lgdate]').length,ticks:_cs.querySelectorAll('[data-lgtick]').length,
          legend:d.querySelectorAll('.p2rh .lg-legend [data-lgline]').length,n:_pc?_pc.pts.length:0,last:(_pc&&_pc.pts.length)?_pc.pts[_pc.pts.length-1].v:null,
          faint:_cs.querySelectorAll('path[stroke-dasharray]').length,dashes:[].map.call(_cs.querySelectorAll('path[stroke-dasharray]'),function(p){return p.getAttribute('stroke-dasharray');})}:null;
        r.chartEmpty=_t(d.querySelector('[data-p2sec="chart"] .p2rhempty'));
        // v91.91 ONE CHART: the day bars ride inside the shared chart (#p2-chart > svg); DAILY BARS / STRATEGY LINES are two toggles
        var _dz=d.querySelector('#p2-chart > svg [data-lgbars]')?d.querySelector('#p2-chart > svg'):null,_dm=d.querySelectorAll('[data-lgchartopts="p2"] [data-lgopt]');
        r.daily=_dz?{h:Math.round(_dz.getBoundingClientRect().height),attrH:+_dz.getAttribute('height'),bars:_dz.querySelectorAll('[data-lgdaily-bar]').length,line:_dz.querySelectorAll('[data-lgtotal]').length,
          ticks:_dz.querySelectorAll('[data-lgtick]').length,xl:_dz.querySelectorAll('[data-lgdate]').length,netTicks:_dz.querySelectorAll('[data-lgdaily-net]').length,
          faint:_dz.querySelectorAll('path[stroke-dasharray]').length,curveSwitch:d.querySelectorAll('[data-lgdaymode]').length,
          sw:_dm.length,swOn:[].map.call(d.querySelectorAll('[data-lgchartopts="p2"] [data-lgopt].active'),function(x){return x.getAttribute('data-lgopt');}),
          pts:(w._p2Chart&&w._p2Chart.pts)?w._p2Chart.pts.length:null,dated:(w._p2Chart&&w._p2Chart.pts)?w._p2Chart.pts.filter(function(q){return q&&q.date;}).length:null,
          empty:((d.getElementById('p2-chart')||{}).innerText||'').trim().slice(0,80)}:{none:1,sw:_dm.length,empty:((d.getElementById('p2-chart')||{}).innerText||'').trim().slice(0,80),
          pts:(w._p2Chart&&w._p2Chart.pts)?w._p2Chart.pts.length:null,dated:(w._p2Chart&&w._p2Chart.pts)?w._p2Chart.pts.filter(function(q){return q&&q.date;}).length:null};
        r.scrub=null;
        if(_cs&&nm==='paper2'){
          try{
            var big=d.getElementById('p2-hero-value'),rng=d.getElementById('p2-hero-range');
            // LEDGER redesign step 9: the headline is the figure PLUS the small 'net equity' words, so read the figure on its own
            var fig=function(){var c=big.cloneNode(true),q=c.querySelector('.qbx-hero-qual');if(q)q.parentNode.removeChild(q);return (c.textContent||'').replace(/\\s+/g,' ').trim();};
            var h0=big.innerHTML,b0=fig(),g0=rng.innerHTML,rc=_cs.getBoundingClientRect();
            var mk=function(t,x,pt){return new w.PointerEvent(t,{clientX:rc.left+x,clientY:rc.top+40,pointerType:pt,bubbles:true,pointerId:7});};
            _cs.dispatchEvent(mk('pointermove',rc.width*0.5,'mouse'));var m1=fig(),m1r=rng.innerText;
            // owner 11-30 (change log 93.32): the chart has a readout strip of its own - the day, the total and each strategy line at the point
            var tip=d.querySelector('#p2-chart [data-lgdaily-tip]'),m1t=tip&&!tip.hidden?(tip.textContent||'').replace(/\\s+/g,' ').trim():'',m1n=tip?tip.querySelectorAll('[data-lgline-tip]').length:-1;
            // restored means the WHOLE headline is back, the words beside the figure included
            _cs.dispatchEvent(mk('pointerleave',0,'mouse'));var mBack=(big.innerHTML===h0&&rng.innerHTML===g0),tipGone=!!(tip&&tip.hidden);
            _cs.dispatchEvent(mk('pointerdown',rc.width*0.02,'touch'));var t1=fig();
            _cs.dispatchEvent(mk('pointermove',rc.width*0.6,'touch'));var t2=fig();
            _cs.dispatchEvent(mk('pointerup',0,'touch'));var tBack=(big.innerHTML===h0&&rng.innerHTML===g0);
            // the hover holds the hero at its height (it must not push the list down) and lets it go; then the test's own traces go (the strip's left:, an
            // emptied style attribute) - the markup compare with ?oldboards=1 comes after it
            var hro=d.querySelector('.p2rh .lg-hero'),hrs=hro?(hro.getAttribute('style')||''):null;if(hro&&!hrs)hro.removeAttribute('style');if(tip)tip.removeAttribute('style');
            r.scrub={hro:hrs,b0:b0,m1:m1,m1r:m1r,mBack:mBack,m1t:m1t,m1n:m1n,tipGone:tipGone,t1:t1,t2:t2,tBack:tBack};
          }catch(e){r.scrub={err:String(e)};}
        }
        r.rowNets=[].map.call(d.querySelectorAll('tr[data-paperleg]'),function(x){return x.getAttribute('data-paperleg')+'|'+_num(x.innerText);});
        try{var _sc=w._p2Scrub;r.boldEnd=(_sc&&_sc.total&&_sc.total.length)?_sc.total[_sc.total.length-1]:null;}catch(_e3){r.boldEnd=null;}
        var _ls=d.querySelector('[data-p2listed]');
        r.listed=_ls?{net:parseFloat(_ls.getAttribute('data-net')),n:+_ls.getAttribute('data-n'),tie:_ls.getAttribute('data-tie')}:null;
        var _oh=d.querySelector('[data-p2otherhd],[data-p2grp="other"]');
        r.otherHd=_oh?{net:parseFloat(_oh.getAttribute('data-net')),n:+_oh.getAttribute('data-n'),legs:+_oh.getAttribute('data-legs'),txt:(_oh.closest('.lg-grp-hd')||_oh).innerText.replace(/\\s+/g,' ')}:null;
        r.otherRows=d.querySelectorAll('tr[data-paperother]').length+_gk('fwd').length+_gk('other').length+_gk('retired').length;
        function _hd(sel){var e=d.querySelector(sel);return e?{net:parseFloat(e.getAttribute('data-net')),n:+e.getAttribute('data-n'),legs:+e.getAttribute('data-legs'),txt:(e.closest('.lg-grp-hd')||e).innerText.replace(/\\s+/g,' ')}:null;}
        r.bookHd=_hd('[data-p2bookhd],[data-p2grp="book"]');r.fwdHd=_hd('[data-p2fwdhd],[data-p2grp="fwd"]');r.retHd=_hd('[data-p2grp="retired"]');
        r.cap=(function(){var e=d.querySelector('.lg-hero-label');return e?e.innerText:'';})();
        // owner 10-31: the chart caption's 'hatched =' text explains the caveat; each hatched day's hover names the day and its caveat in plain words
        // since 12-01 (board 209) those words are the hover of the ALL pill
        r.chartCap=(function(){var e=d.querySelector('[data-p2sec="pills"] [data-pcwin="ALL"]');return e?(e.getAttribute('title')||''):null;})();
        r.bandTitles=[].map.call(d.querySelectorAll('#p2-chart [data-lgband] title'),function(t){return t.textContent;});
        r.bookW=w._paperBookW||null;
        var _ld=d.querySelector('[data-p2loaded]');
        r.loaded=_ld?{loaded:+_ld.getAttribute('data-loaded'),stored:_ld.getAttribute('data-stored'),other:+_ld.getAttribute('data-other'),txt:_ld.innerText}:null;
        r.warns=[].map.call(d.querySelectorAll('[data-lgstatus="p2"] .p2warn'),function(x){return x.innerText.replace(/\\s+/g,' ').trim();});   // LEDGER step 12: the status line
        var _ntc=d.querySelector('[data-p2card="nt"]');
        r.ntCardOpen=_ntc?(_ntc.hasAttribute('aria-expanded')?_ntc.getAttribute('aria-expanded')==='true':(_ntc.textContent.indexOf('\\u25be')>=0)):null;
        r.tradesHead=(function(){var x=d.querySelector('#ptrades-wrap');var h=x&&x.parentElement?x.parentElement.querySelector('.p2sh'):null;if(h)return h.innerText.replace(/\\s+/g,' ');var c=d.querySelector('[data-lglist-frame="nt8"] .lg-tl-count');return c?(c.textContent+' '+((c.querySelector('[data-lgcount]')||{}).title||'')).replace(/\\s+/g,' '):'';})();
        // ---- LEDGER steps 6, 7 and 10 on the PAPER * layout: the shared stats strip + More stats, the shared calendar, the shared list
        function _t(e){return e?e.textContent.replace(/\\s+/g,' ').trim():null;}
        function _top(e){if(!e)return null;return Math.round(e.getBoundingClientRect().top+(w.pageYOffset||0));}
        r.statTiles=[].map.call(d.querySelectorAll('.lg-stats [data-lgstat]'),function(e){return {k:e.getAttribute('data-lgstat'),v:_t(e.querySelector('.lg-stat-val')),sub:_t(e.querySelector('.lg-stat-sub')),top:_top(e)};});
        r.oldStatCells=d.querySelectorAll('.p2rhstat').length;
        // keeps audit G5: the NinjaTrader detail fold - its roster (the bold "N/M Realtime" part of the one-line read, or the STRATEGY table when the detail is on) and its demo cash
        var _nf=d.getElementById('p2fold-nt');
        r.ntFold=null;
        if(_nf){
          var _ro=null;
          [].forEach.call(_nf.querySelectorAll('table'),function(tb){
            var h=[].map.call(tb.querySelectorAll('thead th'),_t);
            if(h[0]==='STRATEGY'&&h[1]==='ACCOUNT')_ro={head:h,rows:[].map.call(tb.querySelectorAll('tbody tr'),function(tr){return [].map.call(tr.cells,_t);})};
          });
          r.ntFold={sum:_t(d.querySelector('[data-p2sum="nt"]')),txt:_t(_nf),bold:[].map.call(_nf.querySelectorAll('b'),_t),roster:_ro};
        }
        // keeps audit G6: the DATA FEED line of the 10s capture fold - how many are drawn, whether inside the fold, the warning lines (text nodes between the breaks) and its note
        r.feed=(function(){
          var sp=[].filter.call(d.querySelectorAll('span'),function(e){return e.children.length===0&&(e.textContent||'').indexOf('DATA FEED')>=0;});
          var o={n:sp.length,inCap:0,lines:[],note:null,capSum:_t(d.querySelector('[data-p2sum="capture"]'))};
          sp.forEach(function(e){if(e.closest('#p2fold-capture'))o.inCap++;});
          if(sp.length&&sp[0].nextElementSibling){
            var bx=sp[0].nextElementSibling;
            [].forEach.call(bx.childNodes,function(nd){if(nd.nodeType===3){var s=(nd.textContent||'').trim();if(s)o.lines.push(s);}});
            var nt=bx.querySelector('div');o.note=nt?_t(nt):null;
          }
          return o;
        })();
        var _ls0=d.querySelector('[data-lglist="p2"]');
        r.groups=_ls0?[].map.call(_ls0.querySelectorAll('.lg-grp'),function(g){var f=g.querySelector('[data-lggrp]');
          return {key:g.getAttribute('data-lggroup'),rows:g.querySelectorAll('[data-lgrow]').length,fold:!!f,open:f?f.getAttribute('aria-expanded'):null,txt:_t(g.querySelector('.lg-grp-hd'))};}):[];
        r.listRowInfo=_ls0?[].map.call(_ls0.querySelectorAll('[data-lgrow]'),function(x){var sw=x.querySelector('[data-lgsw]'),gp=x.closest('.lg-grp');
          return {key:x.getAttribute('data-lgrow'),name:_t(x.querySelector('.lg-row-name')),group:gp?gp.getAttribute('data-lggroup'):null,sw:sw?sw.getAttribute('aria-checked'):null,off:x.classList.contains('off'),
            val:(function(v){if(!v)return '';var t=v.innerText;[].forEach.call(v.querySelectorAll('[data-lgk]'),function(e){t=t.replace(e.innerText,e.getAttribute('data-lgk'));});return t.split(String.fromCharCode(10))[0].trim();})(x.querySelector('.lg-row-val')),h:Math.round(x.getBoundingClientRect().height),dot:!!x.querySelector('.lg-row-name i'),sub:[_t(x.querySelector('.lg-row-sub'))].concat((function(dd){return dd?[].map.call(dd.querySelectorAll('.p2rowmore>.lg-ms-row,.p2rowmore>div'),function(e){var l=e.querySelector('.l'),v=e.querySelector('.v');return l&&v?(_t(l)+' '+_t(v)):_t(e);}):[];})(x.nextElementSibling&&x.nextElementSibling.matches&&x.nextElementSibling.matches('.lg-row-detail[data-lgrowdetail],.lg-row-detail[data-lgrowmorebody]')?x.nextElementSibling:null)).filter(Boolean).join(' · ')};}):[];
        var _tw=d.querySelector('#ptrades-wrap'),_tcard=(_tw&&_tw.closest)?_tw.closest('.p2sheet'):null;
        r.geo={vw:w.innerWidth,vh:w.innerHeight,scrollW:d.documentElement.scrollWidth,clientW:d.documentElement.clientWidth,boardTop:_top(d.querySelector('.p2rh')),
          tradesTop:_top(d.querySelector('[data-lglist-frame="nt8"]')||_tcard),listTop:_top(d.querySelector('[data-p2fold="list"]')||_ls0),moreTop:_top(d.querySelector('[data-lgmore="p2"]')),calTop:_top(d.querySelector('[data-lgcalfold="p2"]')),
          stripTop:_top(d.querySelector('.lg-stats')),chartTop:_top(d.querySelector('#p2-chart'))};
        // LEDGER step 12: the position of the strategy list column and of the frame panel round it (neither may be sticky any more)
        r.sideSticky=(function(){var c=d.querySelector('[data-p2col="side"]'),s=c?c.closest('[data-lgframe-side]'):null;return c?(w.getComputedStyle(c).position+'/'+(s?w.getComputedStyle(s).position:'none')):null;})();
        r.calFold=(function(){var b=d.querySelector('[data-lgcalfold="p2"]');return b?b.getAttribute('aria-expanded'):null;})();
        r.moreFold=(function(){var b=d.querySelector('[data-lgmore="p2"]');return b?b.getAttribute('aria-expanded'):null;})();
        function _calState(){var g=d.querySelector('.lg-cal[data-lgcal="p2"]');if(!g)return null;
          var days=g.querySelectorAll('[data-lgcalday]');
          return {month:g.getAttribute('data-lgcalmonth'),title:_t(g.querySelector('.lg-cal-title')),sum:_t(g.querySelector('.lg-cal-sum')),
            days:[].map.call(days,function(b){return b.getAttribute('data-lgcalday');}),
            dayN:[].map.call(days,function(b){return parseInt((b.querySelector('.n')||{textContent:'0'}).textContent,10)||0;}),
            cells:g.querySelectorAll('.lg-cal-grid > *').length,cav:g.querySelectorAll('.lg-cal-day.cav').length,cavFix:g.querySelectorAll('.lg-cal-day.cav.fix').length,
            prevDis:(g.querySelector('[data-lgcalmo="-1"]')||{}).disabled,nextDis:(g.querySelector('[data-lgcalmo="1"]')||{}).disabled};}
        r.cal=_calState();
        r.calPanelHidden=(function(){var p=d.getElementById('p2-cal');return p?!!p.hidden:null;})();
        r.s11=null;try{r.s11=s11Read(d,w,nm);}catch(e){r.s11={err:String(e&&e.stack?e.stack:e)};}   // before any interaction below moves the page
        r.tlHeld=null;if(nm==='cap')r.tlHeld=await tlSettle(d);
        r.tl=tlRead(d,w);
        r.tlGeo=(function(){var f0=d.querySelector('[data-lglist-frame="nt8"]'),b0=d.querySelector('.p2rh');
          return {vw:w.innerWidth,vh:w.innerHeight,scrollW:d.documentElement.scrollWidth,clientW:d.documentElement.clientWidth,frameTop:f0?_top(f0):null,boardTop:b0?_top(b0):null};})();
        // LEDGER step 9: behind ?oldboards=1 the shared trade panel is not in the page either until a row is clicked
        r.flagPanel=(nm==='flag-paper2')?{nodes:d.querySelectorAll('.lg-panel,.lg-panel-layer').length,id:w._ntPanelId==null?null:String(w._ntPanelId),frames:d.querySelectorAll('[data-lglist-frame]').length}:null;
        r.tlint=null;
        if(nm==='paper2'||nm==='other-on'){try{r.tlint=tlInteract(d,w,nm);}catch(e){r.tlint={err:String(e&&e.stack?e.stack:e)};}}
        // 12-24: the longest day amounts in every calendar cell, at the laptop widths and on a phone (the frame gets its own width back)
        r.calFit=null;
        if(nm==='wid-1366-list'){try{
          var cf0=fr.style.width;r.calFit=[];
          // the page draws them in Inter, which the frame may not have loaded: without it every sign reads a sixth too narrow.
          // Courier New (.60 of the size per sign, as wide as Inter) stands in when the web font cannot be loaded
          try{await Promise.race([d.fonts.load('500 10px Inter','-$0123456789.KM'),pnSleep(8000)]);}catch(_e){}
          var cfInter=Array.from(d.fonts).some(function(f){return /Inter/.test(f.family)&&f.status==='loaded';}),cfs=d.createElement('style');
          cfs.textContent='.lg-cal-day .m{font-family:'+(cfInter?'Inter':'"Courier New"')+' !important;font-weight:500 !important}';d.head.appendChild(cfs);r.calFont=cfInter?'Inter':'stand-in';
          [375,1100,1200,1280,1366,1440,1536,1690].forEach(function(px){fr.style.width=px+'px';void fr.offsetWidth;void d.documentElement.offsetWidth;
            [].forEach.call(d.querySelectorAll('.lg-cal[data-lgcal="p2"] .lg-cal-day'),function(c){var m0=c.querySelector('.m');if(!m0||!c.offsetParent)return;
              [-999.99,888.88,-888800,9999,-88.88,5,-8888000].forEach(function(v){var b=d.createElement('div');b.innerHTML=w.eval('ledgerCalAmt('+v+')');var m=b.firstChild;c.replaceChild(m,c.querySelector('.m'));
                r.calFit.push([px,m.textContent,Math.round(10*m.getBoundingClientRect().width)/10,Math.round(10*(c.getBoundingClientRect().width-2))/10,parseFloat(w.getComputedStyle(m).fontSize)]);});
              c.replaceChild(m0,c.querySelector('.m'));});});
          cfs.remove();fr.style.width=cf0;void fr.offsetWidth;void d.documentElement.offsetWidth;
        }catch(e){r.calFit={err:String(e&&e.stack?e.stack:e)};}}
        // LEDGER step 9: the panel at this width (the width sweep), then the panel cases
        r.pw=null;
        if(cfg.width){try{r.pw=panelAtWidth(d,w);}catch(e){r.pw={err:String(e&&e.stack?e.stack:e)};}}
        r.panel=null;
        if(cfg.panel){try{r.panel=await panelInteract(d,w,cfg);}catch(e){r.panel={err:String(e&&e.stack?e.stack:e)};}}
        r.ckey=null;
        if(cfg.ckey){try{r.ckey=await chartKeyInteract(d,w,cfg);}catch(e){r.ckey={err:String(e&&e.stack?e.stack:e)};}}
        r.roll=null;
        if(cfg.roll){try{r.roll=await rollInteract(d,w,cfg);}catch(e){r.roll={err:String(e&&e.stack?e.stack:e)};}}
        r.s11f=null;r.s11m=null;
        if(cfg.s11==='fold'){try{r.s11f=s11Folds(d,w);}catch(e){r.s11f={err:String(e&&e.stack?e.stack:e)};}}
        r.s12f=null;
        if(cfg.s11==='fold'){try{r.s12f=s12Filters(d,w);}catch(e){r.s12f={err:String(e&&e.stack?e.stack:e)};}}
        if(cfg.s11==='mono'){try{r.s11m=s11Mono(d,w);}catch(e){r.s11m={err:String(e&&e.stack?e.stack:e)};}}
        if(cfg.theme){try{w.eval("prefs.theme="+(th0===undefined?"undefined":JSON.stringify(th0))+";applyTheme();");}catch(e){}}
        // COMPACT LEDGER: what density drew, row / calendar heights, the C | N switch and the chart toolbar; then back to NORMAL
        r.dens=null;
        if(cfg.density){try{
          var hs=function(sel){return [].filter.call(d.querySelectorAll(sel),function(x){return x.offsetParent;}).map(function(x){return Math.round(x.getBoundingClientRect().height);});};
          var dn=d.querySelector('[data-p2sec="chart"] .lg-dens'),cw=d.querySelector('[data-p2sec="chart"]'),lb=cw&&cw.querySelector(':scope>.lgv-bar'),cr=cw&&cw.querySelector('.lgc-col');
          r.dens={attr:d.documentElement.getAttribute('data-density'),rows:hs('[data-lglist-frame="nt8"] [data-lgtrade]'),cal:hs('.lg-cal-day'),
            sw:d.documentElement.scrollWidth,vw:w.innerWidth,switchShown:!!(dn&&dn.offsetParent),
            switchOn:dn?[dn.getAttribute('aria-checked')==='true'?'compact':'normal']:[],   // owner 12-25: one COMPACT switch
            
            barH:lb?Math.round(lb.getBoundingClientRect().height):null,rowW:cr?Math.round(cr.getBoundingClientRect().width):null,
            barR:lb?Math.round(lb.getBoundingClientRect().right):null,cardR:cw?Math.round(cw.getBoundingClientRect().right):null};
        }catch(e){r.dens={err:String(e&&e.stack?e.stack:e)};}
          try{w.eval("prefs.density='normal';applyTheme();");}catch(e){}}
        // the capped list: a calendar tap on a day older than the list reaches (it extends the list to that day, ticks its rows, scrolls to it)
        r.capint=null;
        if(nm==='cap'){try{
          var Cx={},F0=function(){return d.querySelector('[data-lglist-frame="nt8"]');};
          w.__scrolled=[];w.Element.prototype.scrollIntoView=function(){(w.__scrolled=w.__scrolled||[]).push(this.getAttribute?this.getAttribute('data-lgday'):null);};
          var gd=0;
          while(gd++<14){var pb=d.querySelector('[data-lgcal="p2"][data-lgcalmo="-1"]');if(!pb||pb.disabled)break;pb.click();}
          var cm=d.querySelector('.lg-cal[data-lgcal="p2"]');
          Cx.month=cm?cm.getAttribute('data-lgcalmonth'):null;
          var cd0=d.querySelectorAll('.lg-cal[data-lgcal="p2"] [data-lgcalday]'),b0=cd0[0];
          Cx.day=b0.getAttribute('data-lgcalday');Cx.cellN=parseInt((b0.querySelector('.n')||{textContent:'0'}).textContent,10)||0;
          Cx.hadDay=!!F0().querySelector('[data-lgday="'+Cx.day+'"]');
          w.__scrolled=[];b0.click();
          var f3=F0(),tk3=[].slice.call(f3.querySelectorAll('input[data-pttick]:checked'));
          Cx.sel=tk3.length;Cx.selDays=tk3.map(function(c){return c.closest('[data-lgtrade]').getAttribute('data-pcd');});
          Cx.scrolled=(w.__scrolled||[]).slice();Cx.hasDay=!!f3.querySelector('[data-lgday="'+Cx.day+'"]');
          Cx.openTxt=(f3.querySelector('[data-ptopen]')||{}).textContent||null;
          await tlSettle(d);Cx.tl=tlRead(d,w);
          var hd3=F0().querySelector('[data-lgday="'+Cx.day+'"]');Cx.dayVis=!!(hd3&&hd3.getBoundingClientRect().height>0);
          w._ptSel=null;w._ptReach=null;
          r.capint=Cx;
        }catch(e){r.capint={err:String(e&&e.stack?e.stack:e)};}}
        r.int=null;
        if(nm==='paper2'){
          try{
            var I={};
            w.__scrolled=[];w.Element.prototype.scrollIntoView=function(){(w.__scrolled=w.__scrolled||[]).push(this.getAttribute?this.getAttribute('data-lgday'):null);};
            var _click=function(sel){var e=d.querySelector(sel);if(!e)return false;e.click();return true;};
            // the realised figure (redesign step 9): what the chart end and the BOOK total tie to
            var _heroN=function(){var e=d.querySelector('[data-p2realized]')||d.getElementById('p2-hero-value');return e?_num(e.textContent):null;};
            var _snap=function(){
              var pc=w._p2Chart||null,tl={},bk=d.querySelector('[data-p2grp="book"]');
              [].forEach.call(d.querySelectorAll('.lg-stats [data-lgstat]'),function(e){tl[e.getAttribute('data-lgstat')]=_t(e.querySelector('.lg-stat-val'));});
              return {hero:_heroN(),chartLast:(pc&&pc.pts.length)?pc.pts[pc.pts.length-1].v:null,tiles:tl,bookNet:bk?parseFloat(bk.getAttribute('data-net')):null,
                bookN:bk?+bk.getAttribute('data-n'):null,tradeRows:d.querySelectorAll('#ptrades-body tr[data-ptrow],[data-lglist-frame="nt8"] [data-lgtrade]').length,cal:_calState(),
                sw:[].map.call(d.querySelectorAll('[data-lglist="p2"] [data-lgsw]'),function(s){return s.getAttribute('data-lgsw')+'='+s.getAttribute('aria-checked');}).join(',')};};
            // More stats: opens with Returns / Risk / Mix + this board's own group, remembered per browser, closes again
            I.more={start:r.moreFold};
            if(_click('[data-lgmore="p2"]')){
              I.more.open=d.querySelector('[data-lgmore="p2"]').getAttribute('aria-expanded');
              I.more.groups=[].map.call(d.querySelectorAll('#p2-more [data-lgmsgroup]'),function(g){return g.getAttribute('data-lgmsgroup');});
              I.more.rows=[].map.call(d.querySelectorAll('#p2-more .lg-ms-row'),function(x){return [_t(x.querySelector('.l')),_t(x.querySelector('.v'))];});
              var _vs=d.querySelector('#p2-more [data-lgmsgroup="Strategy vs control"]');
              I.more.vsRows=_vs?_vs.querySelectorAll('.lg-ms-row').length:0;
              I.more.vsSubs=_vs?[].map.call(_vs.querySelectorAll('.p2vs-sub'),function(x){return _t(x);}):[];
              I.more.vsCrown=_vs?(_vs.innerHTML.indexOf('\\uD83D\\uDC51')>=0):false;
              I.more.vsTxt=_vs?_t(_vs):'';
              I.more.stored=localStorage.getItem('el_lg_stats_nt8');
              _click('[data-lgmore="p2"]');
              I.more.closed=d.querySelector('[data-lgmore="p2"]').getAttribute('aria-expanded');
              I.more.storedClosed=localStorage.getItem('el_lg_stats_nt8');
            }
            // calendar: the newest month, a day tap (the rows that CLOSED that day), then the month arrow back
            var _tap=function(){
              var dd=d.querySelectorAll('.lg-cal[data-lgcal="p2"] [data-lgcalday]');if(!dd.length)return null;
              var b=dd[dd.length-1],day=b.getAttribute('data-lgcalday'),cellN=parseInt((b.querySelector('.n')||{textContent:'0'}).textContent,10)||0;
              w.__scrolled=[];
              b.click();
              var fr1=d.querySelector('[data-lglist-frame="nt8"]');
              var sel=fr1?[].map.call(fr1.querySelectorAll('input[data-pttick]:checked'),function(c){return c.closest('[data-lgtrade]');}):d.querySelectorAll('#ptrades-body tr.ptsel');
              var o={day:day,cellN:cellN,sel:sel.length,selDays:[].map.call(sel,function(x){return x.getAttribute('data-pcd');}),
                forDay:d.querySelectorAll('#ptrades-body tr[data-ptrow][data-pcd="'+day+'"],[data-lglist-frame="nt8"] [data-lgtrade][data-pcd="'+day+'"]').length,
                scrolled:(w.__scrolled||[]).slice(),openTxt:fr1?((fr1.querySelector('[data-ptopen]')||{}).textContent||null):null};
              w._ptSel=null;return o;};
            I.cal0=_calState();
            I.tap0=_tap();
            if(_click('[data-lgcal="p2"][data-lgcalmo="-1"]')){
              I.calPrev=_calState();
              I.calStored=localStorage.getItem('el_lg_calmo_nt8');
              I.tap1=_tap();
            }
            // the switches: from here the calendar shows the earlier month, where the ORB trades closed
            I.flip0=_snap();
            if(_click('[data-lgsw="ORB"]')){I.flip1=_snap();_click('[data-lgsw="ORB"]');I.flip2=_snap();}
            // Forward tests & controls is closed to start (NT8 board fix 10-09): a click on its header opens it, draws its rows and saves the choice; a second click folds it
            var _fg=function(){var g=d.querySelector('[data-lglist="p2"] .lg-grp[data-lggroup="fwd"]'),h=g?g.querySelector('[data-lggrp]'):null;
              return g?{open:h?h.getAttribute('aria-expanded'):null,rows:g.querySelectorAll('[data-lgrow]').length}:null;};
            var _fp=function(){try{return JSON.parse(localStorage.getItem('augurPrefs')||'{}').paperFwdOpen2;}catch(e){return 'ERR';}};
            I.fwd0=_fg();
            if(_click('[data-lglist="p2"] [data-lggrp="fwd"]')){I.fwd1=_fg();I.fwdPref1=_fp();}
            // a strategy outside the book: its switch lists its trades and never moves a counted figure
            if(_click('[data-lgsw="NOISE_H"]')){I.oth1=_snap();_click('[data-lgsw="NOISE_H"]');I.oth2=_snap();}
            if(I.fwd1&&_click('[data-lglist="p2"] [data-lggrp="fwd"]')){I.fwd2=_fg();I.fwdPref2=_fp();}
            // tapping the row does what its switch does
            if(_click('[data-lglist="p2"] [data-lgrow="ORB"]')){I.rowTap=_snap();var _ro=d.querySelector('[data-lglist="p2"] [data-lgrow="ORB"]');I.rowTap.rowOpen=_ro?_ro.getAttribute('aria-expanded'):null;_click('[data-lglist="p2"] [data-lgrow="ORB"]');}
            _click('[data-lgcal="p2"][data-lgcalmo="1"]');
            I.calBack=_calState();
            // the calendar fold: closed means the panel is hidden and the choice is stored; open again
            if(_click('[data-lgcalfold="p2"]')){
              I.calFold={closed:d.querySelector('[data-lgcalfold="p2"]').getAttribute('aria-expanded'),hidden:(d.getElementById('p2-cal')||{}).hidden,stored:localStorage.getItem('el_lg_cal_nt8b')};
              _click('[data-lgcalfold="p2"]');I.calFold.reopen=d.querySelector('[data-lgcalfold="p2"]').getAttribute('aria-expanded');
            }
            // BOOK AS-IF. Owner 11-25 (board 183) and 11-30 (change log 93.30 / 93.31): the strategies are ONE list - the book legs NinjaTrader does not trade are
            // rows of it ([data-lgbkarow="bka:<id>"]: colour dot, name, 'shadow' + book chips, $, a switch), no LIVE / SHADOW / Books sections; the book chips are
            // one line above the rows. There is no LIVE / WHAT-IF view and no what-if KPI table: a switch simply recomputes the board with or without that leg.
            try{
              var BK={},LS0=localStorage,dly0=LS0.getItem('el_lg_slines_p2');
              var sd=(w._p2Scrub&&w._p2Scrub.dates)||[];var dA=sd[0]||'2026-08-12',dB=sd[sd.length-1]||dA;
              w._bookLegs={books:{'463':{row:'Book #463 today',legs:[{id:'ENGUQ335',name:'ENGU-Q',run:'#335',instrument:'NQ',size:'1 NQ'},{id:'NOISE422',name:'NOISE422',run:'#422',instrument:'NQ'},{id:'ORB234',name:'ORB234',run:'#234',instrument:'NQ'},{id:'TTMx3',name:'TTM x3',run:'#369 seat',instrument:'ES'}]},
                '30':{row:'30',legs:[{id:'ORB234',name:'ORB234',run:'#234',instrument:'NQ'},{id:'OPUS55a',name:'midday + late NQ',run:'#524',instrument:'NQ'},{id:'PICK6',name:'PICK6 stocks',run:'#511',instrument:'stock basket'},{id:'OPUS86a',name:'last-10-minutes stock trade',run:'#526',instrument:'stock basket'}]}}};
              w._bookAsif={generated_at:'2026-11-21T21:10:00Z',data_end:dB,legs:{
                OPUS55a:{name:'midday + late NQ',kind:'futures',src:'replay',d:[dA,dB],p:[1000,-250],n:[1,1],data_end:dB,params_run:524,strategy:'MISC_SMALLLEGS_1_0.py'},
                PICK6:{name:'PICK6 stocks',kind:'stock',src:'replay',d:[dA],p:[300],n:[1],data_end:dB,params_run:511},
                OPUS86a:{name:'last-10-minutes stock trade',kind:'stock',src:'replay',reason:'no SPY 5m RTH master in the registry'}}};
              w._bkaOn_nt8=[];w._bkaOpen_nt8=null;LS0.removeItem('el_bka_on_nt8');LS0.removeItem('el_bka_open_nt8');LS0.removeItem('el_bka_panel_nt8');
              var vw0=LS0.getItem('el_lgv_view_p2');LS0.removeItem('el_lgv_view_p2');
              w.renderApp();
              var _BL='[data-lglist="p2"]',_BR=_BL+' [data-lgbkarow]',_sw55=_BL+' [data-bkaboard="nt8"][data-bkasw="OPUS55a"]',_ch30='[data-bkash="nt8"] [data-bkachip^="30"]';
              var _bid=function(e){return String(e.getAttribute('data-lgbkarow')||'').replace(/^bka:/,'');};
              var _bmore=function(k){return d.querySelector(_BL+' [data-lgrowmorebody="'+k+'"]');};
              // board 363: the chips of the books that hold a strategy stand in the row's expansion, never on the row (ML stays on the row)
              var _rtags=function(e){return [].map.call(e.querySelectorAll('[data-bkabtag]'),function(x){return x.getAttribute('data-bkabtag');});};
              var _btags=function(e,k){var b=_bmore(k);return _rtags(e).concat(b?_rtags(b):[]);};
              // the parts the one list replaced: a Books panel, a second shadow section, the view buttons, the what-if KPI table
              BK.gone={panel:d.querySelectorAll('[data-bka="nt8"]').length,view:d.querySelectorAll('[data-lgvboard="p2"][data-lgvview]').length};
              var _pc=function(){var pc=w._p2Chart||{lines:[]};return {n:(pc.lines||[]).length,
                sh:(pc.lines||[]).filter(function(l){return l.shadow&&!l.whatif;}).map(function(l){return [l.bka||l.name,l.dash];}),
                wi:(pc.lines||[]).filter(function(l){return l.whatif;}).map(function(l){return l.vals[l.vals.length-1];}),
                tot:(pc.pts&&pc.pts.length)?pc.pts[pc.pts.length-1].v:null};};
              var _bs=function(){var s=_snap();s.big=_t(d.getElementById('p2-hero-value'));s.chart=_pc();
                var gx=[].slice.call(d.querySelectorAll(_BL+' [data-lggroup]'));
                s.grps=gx.map(function(g){var h=g.querySelector('.lg-grp-hd');return [g.getAttribute('data-lggroup'),h?_t(h):''];});
                s.lists=d.querySelectorAll(_BL).length;
                // board 154: each leg listed once; the book chips on one line above the rows
                s.chips=[].map.call(d.querySelectorAll('[data-bkash="nt8"] [data-bkachip]'),function(e){return e.textContent.trim()+(e.classList.contains('on')?'*':'');});
                var ch0=d.querySelector('[data-bkash="nt8"]'),rw0=d.querySelector(_BL+' [data-lgrow],'+_BR);
                s.chipsAbove=!!(ch0&&rw0&&ch0.closest(_BL)&&(ch0.compareDocumentPosition(rw0)&4));
                s.legIds=[].map.call(d.querySelectorAll(_BR),_bid);
                s.legs=[].map.call(d.querySelectorAll(_BR),function(e){var sw=e.querySelector('.lg-sw:not(.lg-sw-ph)'),kd=e.querySelector('[data-lgkind]'),g=e.closest('[data-lggroup]');
                  return {id:_bid(e),kind:kd?kd.getAttribute('data-lgkind'):null,grp:g?g.getAttribute('data-lggroup'):null,sw:sw?(sw.hasAttribute('data-lgsw')?'lgsw':(sw.hasAttribute('data-bkasw')?'bkasw':'?')):null,
                    on:sw?sw.getAttribute('aria-checked'):null,off:e.classList.contains('off'),val:_t(e.querySelector('.lg-row-val')),tags:_btags(e,e.getAttribute('data-lgbkarow')),rowTags:_rtags(e),
                    dot:(function(){var i=e.querySelector('.lg-row-name i');return i?getComputedStyle(i).backgroundColor:null;})(),
                    why:(function(){var b=_bmore(e.getAttribute('data-lgbkarow')),n=b?b.querySelector('.lg-x-nil'):null;return n?_t(n):'';})()};});
                // a leg NinjaTrader trades keeps its own row: the 'live' tag, its strategy switch, and the chips of the books that hold it
                s.live=[].map.call(d.querySelectorAll(_BL+' [data-lggroup="book"] [data-lgrow]'),function(e){var sw=e.querySelector('[data-lgsw]'),kd=e.querySelector('[data-lgkind]');
                  return {key:e.getAttribute('data-lgrow'),kind:kd?kd.getAttribute('data-lgkind'):null,on:sw?sw.getAttribute('aria-checked'):null,tags:_btags(e,e.getAttribute('data-lgrow')),rowTags:_rtags(e)};});
                var wi=d.querySelector('[data-bkawhatif="nt8"]');s.whatif=wi?parseFloat(wi.getAttribute('data-bkawhatifv')):null;
                s.inRail=!!d.querySelector('.p2rail [data-bkash="nt8"]')&&!!d.querySelector('.p2rail [data-lgbkarow]');
                // each shadow line's stroke, its row's dot, its entry in the line key
                s.paths=[].map.call(d.querySelectorAll('#p2-chart path[data-lgshadow]'),function(e){return [e.getAttribute('data-lgshadow'),getComputedStyle(e).stroke,e.getAttribute('stroke-width'),e.getAttribute('stroke-dasharray')];});
                s.legsh=[].map.call(d.querySelectorAll('#p2-lg-legend [data-lglegshadow], [data-p2sec="chart"] [data-lglegshadow]'),function(e){var ln=e.querySelector('line');return [e.getAttribute('data-lglegshadow'),ln?getComputedStyle(ln).stroke:'',!!e.querySelector('.lg-shmark')];});
                var ksl=d.querySelector('#p2-bka-kpi');s.kpi=d.querySelectorAll('[data-bkakpi],[data-bkakpinone],[data-bkakcol]').length;s.kslot=ksl?ksl.offsetHeight:0;
                s.strayTags=[].filter.call(d.querySelectorAll('.lgv-tag'),function(e){return !e.closest('[data-lgvbar]')&&getComputedStyle(e).visibility!=='hidden'&&e.offsetParent;}).map(function(e){return e.textContent;});
                return s;};
              BK.s0=_bs();
              if(_click(_sw55)){BK.s2=_bs();BK.lines2=LS0.getItem('el_lg_slines_p2');BK.stored=LS0.getItem('el_bka_on_nt8');
                // a LIVE leg's switch with a shadow on: the account loses that leg, the shadow stays
                if(_click(_BL+' [data-lgsw="ORB"]')){BK.s3=_bs();_click(_BL+' [data-lgsw="ORB"]');BK.s3b=_bs();}
                _click(_sw55);BK.s4=_bs();BK.stored4=LS0.getItem('el_bka_on_nt8');
                // one click: the whole book as-if (its replay shadow legs on), and again: off
                if(_click(_ch30)){BK.s5=_bs();
                  // the hover readout (in the chart since 11-30) lists each shadow leg's $ in its own colour, beside the legs of the account
                  try{var sv=d.querySelector('#p2-chart > svg');if(sv){var rc=sv.getBoundingClientRect(),lsh=((w._p2Chart||{}).lines||[]).filter(function(l){return l.shadow;});
                    sv.dispatchEvent(new w.PointerEvent('pointermove',{clientX:rc.right-80,clientY:rc.top+40,pointerType:'mouse',bubbles:true,pointerId:7}));
                    BK.hover={rows:[].map.call(d.querySelectorAll('#p2-chart [data-lgdaily-tip] [data-lgline-tip]'),function(e){var i=e.querySelector('i');return [_t(e),i?getComputedStyle(i).backgroundColor:null];}),names:lsh.map(function(l){return [l.bka,l.name];})};
                    sv.dispatchEvent(new w.PointerEvent('pointerleave',{pointerType:'mouse',bubbles:true,pointerId:7}));}}catch(e){BK.hover={err:String(e)};}
                  _click(_ch30);BK.s6=_bs();}
              }
              // the ML shadow books' legs (382_keel, 525_hybrid; owner 11-23 'just one shadow section', since 11-30 the ONE list): each a row of the same list with the
              // 'shadow' and 'ML' tags, no section of their own, and their switch still writes el_bka_on_nt8
              try{var B0=w._bookLegs;w._bookLegs=JSON.parse(JSON.stringify(B0));
                w._bookLegs.books['382_keel']={row:'382 keel',legs:[{id:'NOISE382_keel',name:'NOISE382_keel',run:'#382',instrument:'NQ'}]};
                w._bookLegs.books['525_hybrid']={row:'525 hybrid',legs:[{id:'DISC525_hybrid',name:'DISC525_hybrid',run:'#525',instrument:'stock'}]};
                w.renderApp();var ms=_bs();
                BK.ml={grps:ms.grps,lists:ms.lists,rows:ms.legs.filter(function(x){return /_(keel|gate|hybrid)$/.test(x.id);})};
                LS0.removeItem('el_bka_on_nt8');w._bkaOn_nt8=[];
                if(_click(_BL+' [data-bkaboard="nt8"][data-bkasw="NOISE382_keel"]'))BK.ml.stored=LS0.getItem('el_bka_on_nt8');
                w._bookLegs=B0;}catch(e){BK.ml={err:String(e)};}
              w._bkaOn_nt8=[];w._bkaOpen_nt8=null;LS0.removeItem('el_bka_on_nt8');LS0.removeItem('el_bka_open_nt8');
              if(dly0==null)LS0.removeItem('el_lg_slines_p2');else LS0.setItem('el_lg_slines_p2',dly0);
              if(vw0==null)LS0.removeItem('el_lgv_view_p2');else LS0.setItem('el_lgv_view_p2',vw0);LS0.removeItem('el_bka_panel_nt8');
              delete w._bookLegs;delete w._bookAsif;w.renderApp();
              // v91.79 pure maths on a known fixture: +1000, -3000, +500, -1000 on a $10,000 base over a 365-day range
              BK.fx=w.bkaKpiOf({'2026-01-05':{p:1000,n:1},'2026-01-06':{p:-3000,n:2},'2026-01-07':{p:500,n:1},'2026-01-08':{p:-1000,n:1}},
                ['2026-01-05','2026-01-06','2026-01-07','2026-01-08'],{base:10000,from:'2026-01-01',to:'2026-12-31'});
              var U8=['ORB234','ENGUQ335','NOISE422','TTMx3','OPUS55a','PICK6','GLDNIGHT','OPUS86a'];
              BK.slots=U8.map(function(id){return w.bkaColorSlot(id,U8);});
              BK.slotsStable=U8.map(function(id){return w.bkaColorSlot(id,U8.slice().reverse());});
              I.bka=BK;
            }catch(e){I.bka={err:String(e&&e.stack?e.stack:e)};}
            // LEDGER VIEWS: a switched-on shadow leg is in the hero, the tiles, the chart and the calendar at once and leaves them again when it is switched off
            // (owner 11-25, board 183: no LIVE / WHAT-IF view on the paper ledgers); stacked DAILY bars in the line colours; FIXED | RISK n %
            try{
              var LV={},LS1=localStorage,dly1=LS1.getItem('el_lg_bars_p2');
              var sd2=(w._p2Scrub&&w._p2Scrub.dates)||[];var eA=sd2[0]||'2026-08-12',eB=sd2[sd2.length-1]||eA;
              w._bookLegs={books:{'30':{row:'30',legs:[{id:'ORB234',name:'ORB234',run:'#234',instrument:'NQ'},{id:'OPUS55a',name:'midday + late NQ',run:'#524',instrument:'NQ'}]}}};
              w._bookAsif={generated_at:'2026-11-22T21:10:00Z',data_end:eB,legs:{OPUS55a:{name:'midday + late NQ',kind:'futures',src:'replay',d:[eA,eB],p:[1000,-250],n:[1,1],data_end:eB,params_run:524}}};
              var _lvNum=function(x){if(!x)return null;var m=String(x).replace(/,/g,'').match(/[-+]?[$]?[0-9]+([.][0-9]+)?/);if(!m)return null;var v=parseFloat(m[0].replace('$',''));return /^[^0-9]*-/.test(String(x))?-Math.abs(v):v;};
              var _cc=function(c){var e=d.createElement('span');e.style.color=c;d.body.appendChild(e);var v=getComputedStyle(e).color;e.remove();return v;};
              var _hv=function(){var bar=d.querySelector('[data-lgvbar="p2"]'),rz=d.querySelector('#p2-hero-range [data-p2realized]');
                var C=w._p2Chart;return {big:_t(d.getElementById('p2-hero-value')),real:rz?_lvNum(_t(rz)):null,eff:bar?bar.getAttribute('data-lgveff'):null,size:bar?bar.getAttribute('data-lgvsizenow'):null,
                  viewBtns:d.querySelectorAll('[data-lgvboard="p2"][data-lgvview]').length,sizeBtns:bar?bar.querySelectorAll('.lgc-pop [data-lgvsize]').length:0,tags:[].map.call(d.querySelectorAll('[data-lgvbar] [data-lgvtag]'),function(e){return e.getAttribute('data-lgvtag');}),
                  barTags:[].map.call(d.querySelectorAll('[data-lgvbar="p2"] [data-lgvtag]'),function(e){return e.getAttribute('data-lgvtag');}),
                  wi:[].map.call(d.querySelectorAll('[data-lgvwi]'),function(e){return e.getAttribute('data-lgvwi');}),
                  end:(C&&C.pts&&C.pts.length)?C.pts[C.pts.length-1].v:null,tiles:_t(d.querySelector('[data-p2sec="stats"]'))};};
              LS1.removeItem('el_lgv_view_p2');LS1.removeItem('el_lgv_size_p2');w._bkaOn_nt8=[];LS1.removeItem('el_bka_on_nt8');LS1.setItem('el_lg_bars_p2','0');
              w.renderApp();LV.a=_hv();
              var _S55='[data-lglist="p2"] [data-bkaboard="nt8"][data-bkasw="OPUS55a"]';
              if(_click(_S55)){LV.b=_hv();LV.stored=LS1.getItem('el_bka_on_nt8');
                // board 155: the shadow's own as-if trades in the NT8 trade table - seeded into the per-session cache bkaTradesGet reads (no
                // Firestore): two closed rows on the leg's days, one open row and one on a day the chart does not count (both left out)
                var _shr=function(){return [].map.call(d.querySelectorAll('#nt8-tl [data-ptshadow]'),function(e){return {g:e.classList.contains('lg-tl-ghost'),tag:!!e.querySelector('.lgv-shtag'),op:parseFloat(getComputedStyle(e).opacity),txt:_t(e)};});};
                var _cnt=function(){var c=d.querySelector('#nt8-tl [data-lgcount]');return c?_t(c):null;};
                LV.cnt0=_cnt();var _bt0=w._bkaTr;
                w._bkaTr={OPUS55a:{st:'ok',rows:[{et:eA+'T10:00',xt:eA+'T11:30',d:eA,side:'long',ep:20000,xp:20050,size:1,pnl:1000},
                  {et:eB+'T10:00',xt:eB+'T10:45',d:eB,side:'short',ep:20100,xp:20112.5,size:1,pnl:-250},
                  {et:eB+'T15:00',xt:eB+'T15:55',d:eB,side:'long',ep:1,xp:2,size:1,pnl:5,open:true},
                  {et:'2020-01-02T10:00',xt:'2020-01-02T11:00',d:'2020-01-02',side:'long',ep:1,xp:2,size:1,pnl:7}]}};
                w.renderApp();LV.shW=_shr();LV.cntW=_cnt();
                // ledgerfix5 D/E: Book's per-row risk_usd on the FIRST row only -> RISK 1 % sizes that as-if trade like a live one (SIZE = the sized
                // contracts, $ = $ a contract x units); the second row has none -> 'fixed (no stop)' at its as-traded size; PTS never moves
                var _shc=function(){return [].map.call(d.querySelectorAll('#nt8-tl [data-ptshadow]'),function(e){var z=e.querySelector('[data-lgvszq]'),p=e.querySelector('.lg-c-pts');
                  return {q:z?z.getAttribute('data-lgvszq'):null,ttl:z?z.getAttribute('title'):null,pts:p?_t(p):null,txt:_t(e)};});};
                var _sz=function(){return (w._lgvShP2Sized||[]).filter(function(x){return x&&x.id==='OPUS55a';})[0]||null;};
                LV.shF=_shc();
                w._bkaTr.OPUS55a.rows[0].risk_usd=500;
                if(_click('[data-lgvboard="p2"][data-lgvsize="r1"]')){var SZ=_sz();
                  LV.shR={rows:_shc(),tU:SZ&&SZ.tU,tFix:SZ&&SZ.tFix,fixed:SZ&&SZ.fixed,byTrade:SZ&&SZ.byTrade,days:SZ&&SZ.days,eA:eA,eB:eB};
                  delete w._bkaTr.OPUS55a.rows[0].risk_usd;w.renderApp();var SZ2=_sz();
                  var rN=d.querySelector('[data-lglist="p2"] [data-lgbkarow="bka:OPUS55a"]');
                  LV.shN={fixed:SZ2&&SZ2.fixed,noStop:SZ2&&SZ2.noStop,rows:_shc(),rowTip:rN?(rN.getAttribute('title')||''):null};
                  _click('[data-lgvboard="p2"][data-lgvsize="fixed"]');}
                _click(_S55);LV.shL=_shr();LV.cntL=_cnt();
                _click(_S55);
                if(_bt0===undefined)delete w._bkaTr;else w._bkaTr=_bt0;
                LS1.setItem('el_lg_bars_p2','1');w.renderApp();
                var cm={};(w._p2Chart.comps||[]).forEach(function(c){cm[c.k]=_cc(c.color);});
                LV.stack=[].map.call(d.querySelectorAll('#p2-chart [data-lgdaily-stack]'),function(g){return {d:g.getAttribute('data-lgdaily-stack'),net:parseFloat(g.getAttribute('data-net')),
                  segs:[].map.call(g.querySelectorAll('[data-lgdaily-seg]'),function(r){var k=r.getAttribute('data-lgdaily-seg');return [k,parseFloat(r.getAttribute('data-v')),getComputedStyle(r).fill,cm[k]||null];})};});
                try{var sv=d.querySelector('#p2-chart > svg');if(sv){var rc=sv.getBoundingClientRect(),st=LV.stack.filter(function(g){return g.segs.some(function(x){return x[0]==='OPUS55a';});})[0];
                  sv.dispatchEvent(new MouseEvent('mousemove',{clientX:rc.right-30,clientY:rc.top+40,bubbles:true}));
                  LV.tip=[].map.call(d.querySelectorAll('#p2-chart [data-lgdaily-tipseg]'),function(e){var k=e.getAttribute('data-lgdaily-tipseg');var i=e.querySelector('i');return [k,i?getComputedStyle(i).backgroundColor:null,cm[k]||null];});
                  sv.dispatchEvent(new MouseEvent('mouseleave',{bubbles:true}));}}catch(e){LV.tip='err '+e;}
                LS1.setItem('el_lg_bars_p2','0');w.renderApp();
                _click(_S55);}
              LV.d=_hv();
              if(_click('[data-lgvboard="p2"][data-lgvsize="r1"]')){LV.e=_hv();var Z=w._lgvP2;LV.sz=Z?{start:Z.start,taken:Z.taken,skipped:Z.skipped,fixN:Z.fixN,riskN:Z.riskN,n:Z.n,storedSize:LS1.getItem('el_lgv_size_p2'),
                  fixedOff:Object.keys(Z.by).filter(function(k){var b=Z.by[k];return b.fixed&&Math.round(b.usd*100)!==Math.round(b.fx*100);}).map(function(k){return [k,Z.by[k].usd,Z.by[k].fx];}),
                  fixedUnits:Object.keys(Z.by).filter(function(k){return Z.by[k].fixed&&Z.by[k].units!==null;}).length}:null;
                var ht=d.querySelector('[data-lgvbar] [data-lgvtag="size"]');LV.heroCnt=ht?{r:ht.getAttribute('data-riskn'),f:ht.getAttribute('data-fixn'),txt:ht.getAttribute('title')||''}:null;
                // v91.83: give the EARLIEST-entry closed book trade a logged stop (stops[0].px) 10 points from its entry; it alone is risk-sized at
                // $100,000 x 1 % / (10 pts x $ a point); every other trade stays FIXED. Then put the trade back as it was.
                if(Z){var ks=Object.keys(Z.by).sort(function(a,b){return Z.by[a].e-Z.by[b].e||a-b;});
                  var k0=ks.filter(function(k){var t=(w._paperTrades||[])[+k];return t&&t.open!==true&&isFinite(+t.entry_px)&&+t.entry_px>20;})[0];
                  if(k0!=null){var T=w._paperTrades[+k0],hadS=Object.prototype.hasOwnProperty.call(T,'stops'),wasS=T.stops;
                    T.stops=[{t:T.entryTime||0,px:+T.entry_px-10,reason:'probe'}];w.renderApp();var Z2=w._lgvP2;
                    LV.stop={k:k0,ep:+T.entry_px,st:+T.entry_px-10,start:Z2.start,usd:Z2.by[k0].usd,units:Z2.by[k0].units,fixed:Z2.by[k0].fixed,risk:Z2.by[k0].risk,pu:Z2.by[k0].pu,fx:Z2.by[k0].fx,
                      riskN:Z2.riskN,fixN:Z2.fixN,n:Z2.n,real:_hv().real,others:Object.keys(Z2.by).filter(function(k){return k!==k0&&!Z2.by[k].fixed;}).length,
                      off:Object.keys(Z2.by).filter(function(k){var b=Z2.by[k];return b.fixed&&Math.round(b.usd*100)!==Math.round(b.fx*100);}).length};
                    if(hadS)T.stops=wasS;else delete T.stops;w.renderApp();}}}
              _click('[data-lgvboard="p2"][data-lgvsize="fixed"]');LV.f=_hv();
              // pure maths on hand-computed fixtures (risk_sizing.size_chain in $; see the judge for the working)
              var FX=[{e:1,x:2,pu:1000,fx:1000,r:500,k:'X'},{e:3,x:4,pu:-400,fx:-400,r:null,k:'X'},{e:5,x:6,pu:-600,fx:-600,r:null,k:'X'},{e:7,x:8,pu:50,fx:50,r:20000,k:'Y'},{e:9,x:10,pu:10,fx:10,r:50,k:'Y'}];
              LV.fx=w.lgvSizeChain(FX,{pct:0.01,start:100000,step:0.1,cap:10});
              LV.fxSh=w.lgvUnits(30000,0.02,0.85,1,8235);
              var SC=w.lgvScaleShadows([{id:'S',stopRisk:100,days:{'2026-01-02':{p:-200,n:2},'2026-01-03':{p:300,n:1}}},{id:'F',days:{'2026-01-02':{p:-200,n:2}}}],{'2026-01-02':500},{pct:0.01,start:100000,step:0.1,cap:10});
              LV.fxScale={days:SC[0].days,units:SC[0].units,risk:SC[0].risk,fixed:SC[0].fixed,F:{days:SC[1].days,risk:SC[1].risk,fixed:SC[1].fixed}};
              // ledgerfix5 D: per-trade shadow sizing - 100,000 x 1 % / $500 = 2.0 contracts on the +$1,000 trade (+$2,000), the -$300 trade has no
              // risk figure and stays -$300 -> the day +$1,700; a leg-level stopRisk is ignored once the trades carry their own
              var ST=w.lgvScaleShadows([{id:'T',stopRisk:100,days:{'2026-01-02':{p:700,n:2}}}],{},{pct:0.01,start:100000,step:0.1,cap:10,tradeStep:0.1,tradeCap:10,
                trades:function(s){return {rows:[{i:0,d:'2026-01-02',qty:1,pnl:1000,r:500},{i:1,d:'2026-01-02',qty:1,pnl:-300,r:null}]};}});
              LV.fxTrade={days:ST[0].days,tU:ST[0].tU,tFix:ST[0].tFix,fixed:ST[0].fixed,byTrade:ST[0].byTrade,riskN:ST[0].riskN,fixN:ST[0].fixN};
              LV.noMedian=['lgvMedianLoss','lgvFallbacks'].filter(function(k){return typeof w[k]==='function';});
              LS1.removeItem('el_lgv_view_p2');LS1.removeItem('el_lgv_size_p2');w._bkaOn_nt8=[];LS1.removeItem('el_bka_on_nt8');
              if(dly1==null)LS1.removeItem('el_lg_bars_p2');else LS1.setItem('el_lg_bars_p2',dly1);
              delete w._bookLegs;delete w._bookAsif;w.renderApp();
              I.lgv=LV;
            }catch(e){I.lgv={err:String(e&&e.stack?e.stack:e)};}
            r.int=I;
          }catch(e){r.int={err:String(e&&e.stack?e.stack:e)};}
        }
        var _dr=drain(cfg.frame||'f');r.errors=_dr.errors;r.uncaught=_dr.uncaught;
        if(nm==='cap')w.requestAnimationFrame=raf0;
        out.cases[nm]=r;
      }
      // LEDGER step 11: open / closed is remembered - a real reload of a fresh page, on a laptop and on a phone
      out.s11reload={};
      try{out.s11reload.lap=await s11Reload(1366,900,'lap');}catch(e){out.s11reload.lap={err:String(e&&e.stack?e.stack:e)};}
      try{out.s11reload.pho=await s11Reload(375,812,'pho');}catch(e){out.s11reload.pho={err:String(e&&e.stack?e.stack:e)};}
    }catch(e){out.err=String(e&&e.stack?e.stack:e);}
    document.getElementById('o').textContent='PAPERPROBE: '+JSON.stringify(out);
  }
  var _nLoaded=0;
  var FRAMES=['f','fp','fo','fm','fs','fx','fw','fz','fl','fk'];
  FRAMES.forEach(function(id){document.getElementById(id).addEventListener('load',function(){
    _nLoaded++; if(_nLoaded===FRAMES.length)setTimeout(function(){report('load');},3500);});});
  setTimeout(function(){report('backstop');},85000);
})();
</script>
</body></html>
"""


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


def make_handler(root, alt_index=None):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

        def do_GET(self):
            # --file: serve another build (a deliberately broken copy in the self-test) as /index.html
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


def read_leg_defs(index_path):
    """Pull the leg declarations straight out of index.html so the probe checks the render
    against what the source SAYS, not against a hand-kept list that could drift."""
    src = io.open(index_path, encoding='utf-8', newline='').read()
    i = src.find('const PAPER_LEG_DEFS=[')
    j = src.find('\n      ];', i)
    block = src[i:j] if i >= 0 and j > i else ''
    defs = {}
    for m in re.finditer(r"\{k:'([A-Z0-9_]+)'\s*,\s*label:'([^']*)'(.*?)(?=\n\s*(?:\{k:'|//|\])|$)",
                         block, re.S):
        k, label, rest = m.group(1), m.group(2), m.group(3)
        defs[k] = {'label': label,
                   'archived': "archived:true" in rest,
                   'crown': "crown:true" in rest,
                   'nt': bool(re.search(r"\bnt:'", rest))}
    # owner 10-31 (row 76): the page writes run.set + the model word INTO every label (index.html _legSetWords, fed by the inline
    # PAPER_LEG_PARAMS that tools/check_paper_leg_params.py keeps in step with api/paper_leg_params.py): 'NOISE #422.26 raw',
    # 'ENGU-Q #226 raw' (no stored number). The same words are expected here, built the same way from the same table.
    plp, ids = _paper_leg_params(src), _paper_cfg_ids(src)
    for k, d in defs.items():
        d['label'] = _set_words(k, d['label'], plp, ids)
    return defs


def _paper_cfg_ids(src):
    """index.html's inline PAPER_CFG_IDS table (board 258, owner 12-08; baked by tools/config_ids.py --paper-map): {run: {g: {old set: stored id}, c, keel, base}}."""
    m = re.search(r"const PAPER_CFG_IDS=(\{.*?\});", src)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except ValueError:
        return {}


def _paper_leg_params(src):
    """index.html's inline PAPER_LEG_PARAMS table: {leg: {run, cell, grid, variant}} ({} when the line is missing), plus the legs the
    page adds under it ([[leg, run, set, grid, model word], ...]: nightly report legs that api/paper_leg_params.py does not list)."""
    m = re.search(r"const PAPER_LEG_PARAMS=(\{.*?\});", src)
    if not m:
        return {}
    try:
        out = json.loads(m.group(1))
    except ValueError:
        return {}
    m = re.search(r"\n(\[\['[^\n]*\]\])\s*\.forEach\(a=>\{if\(!PAPER_LEG_PARAMS\[a\[0\]\]\)", src)
    for leg, run, cell, grid, variant in (json.loads(m.group(1).replace("'", '"')) if m else []):
        out.setdefault(leg, {'cell': cell, 'grid': grid, 'how': 'grid', 'run': run, 'variant': variant})
    return out


# v91.91 ONE LABEL (owner 11-22): index.html's ledgerFamWord / ledgerModeWord / ledgerCfgLabel, mirrored - FAMILY #RUN.CFG MODE
_FAM_RE = [(r'ENGUD[-_ ]?Q', 'ENGUD-Q'), (r'ENGU[-_ ]?Q', 'ENGU-Q'), (r'EODREV|PICK6', 'PICK6'), (r'CBU[-_ ]?Q|CBD[-_ ]?Q|EBU[-_ ]?Q', 'CBU-Q'),
           (r'TTIBS', 'TTIBS'), (r'TTM', 'TTM'), (r'NOISE', 'NOISE'), (r'ORB|OPENING', 'ORB'), (r'DIP', 'DIP'), (r'GAPGO', 'GAPGO'),
           (r'OPUS55|MISC_SMALLLEGS', 'SMALL LEGS'), (r'OPUS86|MISC_AUCHABIT', 'CLOSE HABIT'), (r'GLDNIGHT', 'GOLD OVERNIGHT'), (r'^MISC|OPUS|^GOLD', 'MISC'), (r'ENGU', 'ENGU'), (r'SUPERTREND', 'SUPERTREND'), (r'REVERT', 'REVERT'), (r'VWAP', 'VWAP'),
           (r'RSIDIV', 'RSIDIV'), (r'OVERNIGHT', 'OVERNIGHT'), (r'EMAPB', 'EMAPB'), (r'REPLAY', 'REPLAY'), (r'RFML', 'RFML'), (r'^BOOK', 'BOOK')]


def _fam_word(s):
    u = re.sub(r'\.PY$', '', str(s or '').upper())
    for rx, f in _FAM_RE:
        if re.search(rx, u):
            return f
    w = [x for x in re.split(r'[^A-Z0-9-]+', u) if x]
    return w[0] if w else '?'


def _mode_word(variant, txt):
    v = str(variant or '').strip().lower()
    if v in ('raw', 'gate', 'tilt', 'hybrid', 'keel', 'fixed', 'comp'):
        return v
    t = str(txt or '')
    for rx, w in ((r'hybrid', 'hybrid'), (r'keel', 'keel'), (r'\btilt\b', 'tilt'), (r'\bgate\b', 'gate'), (r'\bfixed\b', 'fixed')):
        if re.search(rx, t, re.I):
            return w
    return v or 'raw'


def _paper_cell(run, cell, variant, how, ids):
    """index.html's cfgPaperCell, mirrored (board 258, owner 12-08): a paper leg's old set number (its place in the run's grid by in-sample net) -> the ONE stored
    config id every screen prints. Returns (id or None, the words that stand for it when there is none)."""
    if cell is None or cell == '':
        return None, ''   # board 388: an unknown setting prints nothing
    if _num(cell) is not None and _num(cell) <= 0:
        return cell, ''
    m = ids.get(str(run))
    if not m:
        return None, ''
    v = str(variant or '').lower()
    if v == 'keel':
        return (m['keel'] if m.get('keel') and str(m.get('base')) == str(cell) else None), ''
    if v in ('tilt', 'hybrid', 'gate'):
        return None, ''
    if how == 'champion':
        return (m.get('c') or None), ''
    got = (m.get('g') or {}).get(str(cell))
    return (got or None), ''   # board 386: a row with no stored number prints none


def _set_words(k, label, plp, ids):
    """The one label, FAMILY #RUN.CFG MODE, exactly as index.html's _legSetWords writes it."""
    inl = plp.get(k)
    m = re.search(r'#(\d+)', label)
    run = str(inl['run']) if (inl and inl.get('run') is not None) else (m.group(1) if m else '')
    if not run:
        return label
    if re.search(r'\bBOOK\b', label):
        return re.split(r' (?:\xb7|\\u00b7) ', label)[0]   # a book keeps its own name ('ETF DIP BOOK #332')
    mode = _mode_word(inl and inl.get('variant'), label)
    cell, word = _paper_cell(run, inl.get('cell') if inl else None, mode, (inl or {}).get('how') or '', ids)
    # never '.0' (owner 11-23): set 0 = the strategy file's defaults, printed as the word
    # owner 12-28 (board 406): the words that say 'nothing special' (raw, defaults) are left out of a ledger name; the full name is its hover
    setw = (word if cell is None else ('' if _num(cell) is not None and _num(cell) <= 0 else '.%s' % cell))
    return '%s #%s%s%s' % (_fam_word(label or k), run, setw, '' if mode == 'raw' else ' ' + mode)


def _cfg_no(txt):
    """The '#422.26' part of a strategy name ('#335' when it carries no set)."""
    m = re.search(r'#\d+(?:\.\d+)?', str(txt or ''))
    return m.group(0) if m else ''


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def n_ticks_wrong(q):
    """True when the tick boxes break the rule: all drawn on a touch screen or once one is ticked, else none (the pointer is on no row here)."""
    return not q.get('n') or q.get('drawn') != (q['n'] if q.get('touch') or q.get('ticked') else 0)


def _caveat_fixes(root):
    """docs/caveat_fixes.json's fixes - the list the page reads to draw a fixed caveat day blue."""
    try:
        with open(os.path.join(root, 'docs', 'caveat_fixes.json'), encoding='utf-8') as fh:
            return (json.load(fh) or {}).get('fixes') or []
    except (OSError, ValueError):
        return []


def _caveat_fixed(cal, kind, day, fixes):
    """The page's ledgerCavFix: cause `kind` on `day` of calendar `cal` is fixed by an entry of `fixes`."""
    for f in fixes:
        if kind not in (f.get('kinds') or []) or not f.get('fixed_on'):
            continue
        cs = f.get('calendars') or []
        if cs and cal not in cs and '*' not in cs:
            continue
        if f.get('from') and day < f['from']:
            continue
        if day > (f.get('to') or f['fixed_on']):
            continue
        return True
    return False


def build_fixture(root, fix_path):
    """The real captured fixture plus everything it predates (injected trades, book weights, capture health).
    Shared by the probe and by any scratch harness that wants the same board."""
    fixture = json.load(io.open(fix_path, encoding='utf-8'))
    # Inject what the real fixture predates: a NOISE_422 tilted-size trade (2026-09-28 leg) and the nightly
    # capture_health block, one good instrument and one low-delta instrument.
    _src = next((t for t in fixture['trades'] if t.get('leg') == 'NOISE_SBS_V90'), None)
    if _src is not None:
        _t = dict(_src, id='pt_NOISE_422_probe', leg='NOISE_422', size=1.75,
                  pnl_usd=round(_src.get('pnl_usd', 0) * 1.75, 2),
                  # LEDGER step 9: lines the engine record may carry - the panel shows them read-only
                  reason='probe: break of the opening range', exit_reason='probe: trailing stop', gate='probe gate keep')
        fixture['trades'].append(_t)
        # KEEPS AUDIT G7: two roll-splice trades of the NOISE #422 leg, later the same day (api/paper.py flags the September 2026 contract-splice
        # trades roll_artifact:true). The first is a loser with a record note of its own, the second a winner without one.
        for _k, (_usd, _note) in enumerate(((-437.37, KEEPS_ROLL_NOTE), (112.25, None))):
            _sh = 600 * (_k + 1)
            _rt = dict(_t, id=KEEPS_ROLL_IDS[_k], leg=KEEPS_ROLL_LEG, pnl_usd=_usd, pnl_pts=round(_usd / 20.0, 3), roll_artifact=True,
                       entryTime=_t['entryTime'] + _sh, exitTime=_t['exitTime'] + _sh,
                       entryIso=(datetime.datetime.fromisoformat(_t['entryIso']) + datetime.timedelta(seconds=_sh)).isoformat(),
                       exitIso=(datetime.datetime.fromisoformat(_t['exitIso']) + datetime.timedelta(seconds=_sh)).isoformat())
            _rt.pop('roll_note', None)
            if _note:
                _rt['roll_note'] = _note
            fixture['trades'].append(_rt)
        # NT8 board fix 10-09: two trades closed by hand, later the same day (not roll splices, so the roll checks do not see them)
        for _k, (_usd, _hand) in enumerate(((25.0, {'exit_signal': 'Close', 'exit_reason': None}), (-40.0, {'manual_exit': HAND_NOTE}))):
            _sh = 1500 + 300 * _k
            _ht = dict(_t, id=HAND_IDS[_k], leg=KEEPS_ROLL_LEG, pnl_usd=_usd, pnl_pts=round(_usd / 20.0, 3),
                       entryTime=_t['entryTime'] + _sh, exitTime=_t['exitTime'] + _sh,
                       entryIso=(datetime.datetime.fromisoformat(_t['entryIso']) + datetime.timedelta(seconds=_sh)).isoformat(),
                       exitIso=(datetime.datetime.fromisoformat(_t['exitIso']) + datetime.timedelta(seconds=_sh)).isoformat())
            for _hk, _hv in _hand.items():
                if _hv is None:
                    _ht.pop(_hk, None)
                else:
                    _ht[_hk] = _hv
            fixture['trades'].append(_ht)
    # EXIT-DAY: an OPEN ENGU-Q trade carrying a huge mark (must reach no total, curve or day) and a trade that
    # closed on a Sunday evening (counts on the Monday).
    _e = next((t for t in fixture['trades'] if str(t.get('leg', '')).startswith('ENGUQ')), None)
    if _e is not None:
        fixture['trades'].append(dict(_e, id='pt_ENGUQ_335_probe_open', leg='ENGUQ_335', open=True,
                                      close_day=None, exit_date='2026-09-30', pnl_usd=987654.0,
                                      exitIso='2026-09-30T16:09:00-04:00', exitTime=1790798940))
        fixture['trades'].append(dict(_e, id='pt_ENGUQ_335_probe_sun', leg='ENGUQ_335', open=False,
                                      exit_date='2026-09-20', close_day='2026-09-21', pnl_usd=123.0,
                                      exitIso='2026-09-20T19:30:00-04:00', exitTime=1790033400))
    # LEDGER step 3: trades of strategies that have NO listed row (the Other / shadow group). They must reach
    # the Other group subtotal and never the big number.
    _o = next((t for t in fixture['trades'] if t.get('leg') == 'NOISE_SBS_V90'), None)
    if _o is not None:
        for _i, (_lg, _usd) in enumerate((('TTM_299_SSOF2R5', 500.0), ('TTM_299_SSOF2R5', -120.0), ('ORB_257', 310.0))):
            fixture['trades'].append(dict(_o, id='pt_%s_probe_%d' % (_lg, _i), leg=_lg, pnl_usd=_usd,
                                          entryTime=_o['entryTime'] + 60 * (_i + 1), close_day=None, open=False))
    # LEDGER step 8: a $0 trade (a flat exit) on a strategy outside the book - the WINS and LOSSES chips must leave it out
    _z = next((t for t in fixture['trades'] if t.get('leg') == 'NOISE_H' and t.get('open') is not True), None)
    if _z is not None:
        fixture['trades'].append(dict(_z, id='pt_NOISE_H_probe_flat', pnl_usd=0.0, pnl_pts=0.0,
                                      entryTime=_z['entryTime'] + 90, exitTime=_z['exitTime'] + 90))
    # LEDGER step 9: a matched NinjaTrader fill for the ORB trade of 2026-08-12 (SLIP +0.75 pts against us, delta -$12.50), so the panel has
    # numbers for its SLIP and delta $ rows. `matched` is what the nightly reconcile writes; it changes no total and no alarm.
    _orb = next((t for t in fixture['trades'] if t.get('id') == 'pt_ORB_1786548600'), None)
    if _orb is not None and fixture['reports']:
        _lg = fixture['reports'][0].setdefault('reconcile', {}).setdefault('legs', {}).setdefault('ORB', {'live_only': [], 'matched': [], 'shadow_only': []})
        _lg.setdefault('matched', []).append({'shadow_entry': _orb['entryIso'], 'entry_slip_pts': 0.75, 'pnl_diff_usd': -12.5})
    # the newest report carries the book weights the way the nightly run writes them (read from api/paper.py)
    try:
        _bm = re.search(r"^    _BOOK_PAGE = (\{[^}]*\})", io.open(os.path.join(root, 'api', 'paper.py'), encoding='utf-8').read(), re.M)
        fixture['reports'][0]['book_page'] = {'weights': __import__('ast').literal_eval(_bm.group(1)), 'source_run': 463,
                                          'pnl_usd': 0.0, 'missing': [], 'failed': []}
    except Exception:
        pass
    fixture['tradeInfo'] = {'bundle': True, 'n_total': len(fixture['trades']), 'parts': 1,
                            'loaded': len(fixture['trades'])}
    fixture['reports'][0]['capture_health'] = {
        'NQ': {'rth': {'bars': 2331, 'expected': 2340, 'bars_pct': 99.6, 'delta_pct': 98.3, 'rt_bars': 2000,
                       'longest_gap_min': 1.5, 'gap_start_et': '10:12'},
               'eth': {'bars': 8100, 'expected': 8280, 'delta_pct': 60.0, 'delta_from_et': '08:20'}},
        'ES': {'rth': {'bars': 2340, 'expected': 2340, 'bars_pct': 100.0, 'delta_pct': 38.0, 'rt_bars': 2340,
                       'longest_gap_min': 0.0, 'gap_start_et': None},
               'eth': {'bars': 8100, 'expected': 8280, 'delta_pct': 11.0}},
        'warning': '10-second capture problem - ES: buy/sell delta is filled in on only 38% of session bars.'}
    return fixture


def run(alt_index=None, timeout=300):
    """One full pass of the probe over this repo's index.html (or over alt_index, served as /index.html).
    Returns (exit code, the lines to print) so a self-test can run several passes side by side."""
    out_lines = []

    def say(msg):
        out_lines.append(msg)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    index_path = os.path.join(root, 'index.html')
    fix_path = os.path.join(root, 'tools', 'fixtures', 'paper_board.json')
    if not os.path.isfile(fix_path):
        say('PAPERPROBE: INCONCLUSIVE -- fixture missing: %s' % fix_path)
        return INCONCLUSIVE, out_lines
    # static lint (tools/ledger_removed.py): nothing the LEDGER clean-up removed is back in the file being gated
    sys.path.insert(0, os.path.join(root, 'tools'))
    try:
        import ledger_removed
    finally:
        sys.path.pop(0)
    probs = ledger_removed.lint_file(alt_index or index_path, ['shared', 'nt8'])
    if probs:
        say('PAPERPROBE: FAIL')
        for p_ in probs:
            say('  - ' + p_)
        return FAIL, out_lines
    chrome = find_chrome()
    if not chrome:
        say('PAPERPROBE: INCONCLUSIVE -- Chrome not found')
        return INCONCLUSIVE, out_lines

    defs = read_leg_defs(alt_index or index_path)
    if not defs:
        say('PAPERPROBE: INCONCLUSIVE -- could not read PAPER_LEG_DEFS out of index.html')
        return INCONCLUSIVE, out_lines
    arch_labels = {d['label'] for d in defs.values() if d['archived']}
    crown_keys = {k for k, d in defs.items() if d['crown']}
    nt_labels = {d['label'] for d in defs.values() if d['nt']}

    fixture = build_fixture(root, fix_path)
    # owner 11-21: the page's caveat-fix list (docs/caveat_fixes.json), pinned before render - the page's own fetch is async
    fixture['cavFixes'] = _caveat_fixes(root)
    ALL_CASES = list(CASES) + extra_cases(fixture)
    global CASE_CFG
    CASE_CFG = dict((n, c) for n, c in ALL_CASES)

    pdir = tempfile.mkdtemp(prefix='_paperprobe_', dir=root)
    ppath = os.path.join(pdir, 'probe.html')
    html = (PROBE_HTML.replace('<script>', '<script>' + DAILY_CHECK_JS, 1)
            .replace('__CASES__', json.dumps([[n, c] for n, c in ALL_CASES]))
            .replace('__FIX__', json.dumps(fixture))
            .replace('__HOUSE__', json.dumps(HOUSE_WIDTHS))
            .replace('__S11K__', json.dumps(S11_KEYS))
            .replace('__OLDMARKS__', json.dumps(OLD_MARKS)))
    io.open(ppath, 'w', encoding='utf-8').write(html)

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(root, alt_index))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    prof = tempfile.mkdtemp(prefix='paperprobe-')
    try:
        out = subprocess.run(
            [chrome, '--headless=new', '--disable-gpu', '--no-sandbox',
             '--user-data-dir=' + prof, '--virtual-time-budget=95000',
             '--dump-dom', 'http://127.0.0.1:%d/%s/probe.html' % (port, os.path.basename(pdir))],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=timeout).stdout
    except Exception as e:
        say('PAPERPROBE: INCONCLUSIVE -- chrome failed: %s' % e)
        return INCONCLUSIVE, out_lines
    finally:
        srv.shutdown()
        shutil.rmtree(pdir, ignore_errors=True)
        shutil.rmtree(prof, ignore_errors=True)

    m = re.search(r'PAPERPROBE: (\{.*?\})</pre>', out, re.S)
    if not m:
        say('PAPERPROBE: INCONCLUSIVE -- probe produced no readout')
        return INCONCLUSIVE, out_lines
    try:
        data = json.loads(m.group(1).replace('&quot;', '"').replace('&amp;', '&')
                          .replace('&lt;', '<').replace('&gt;', '>'))
    except Exception as e:
        say('PAPERPROBE: INCONCLUSIVE -- unreadable readout: %s' % e)
        return INCONCLUSIVE, out_lines

    if data.get('err'):
        say('PAPERPROBE: FAIL -- probe threw: %s' % data['err'])
        return FAIL, out_lines

    if os.environ.get('PAPERPROBE_DUMP'):
        io.open(os.path.join(root, '_paperprobe_dump.json'), 'w', encoding='utf-8').write(
            json.dumps(data, indent=1, ensure_ascii=False))
    fails, cases = [], data.get('cases') or {}
    if len(cases) != len(ALL_CASES):
        fails.append('only %d of %d cases reported' % (len(cases), len(ALL_CASES)))

    for nm, r in cases.items():
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (nm, r.get('call')))
            continue
        if (r.get('appLen') or 0) < 5000:
            fails.append('%s: board rendered almost nothing (appLen=%s)' % (nm, r.get('appLen')))
        if r.get('colBad'):
            fails.append('%s: %s' % (nm, '; '.join(r['colBad'])))
        if nm == 'empty':
            continue
        if not r.get('legRows'):
            fails.append('%s: LEGS table drew no rows' % nm)
        if not r.get('sortable'):
            fails.append('%s: no sortable LEGS headers rendered' % nm)
        # COLUMNS control removed by design in v73.396 - the sidebar table is locked
        # to KEY because thirteen columns cannot fit a sidebar. No assertion on it.
        if nm.startswith('paper2'):
            if r.get('lside'):
                # from 1100 px the sidebar is the LEFT column [data-lgframe-side]; the drag bar is gone by design
                if not r.get('listInSide'):
                    fails.append('%s: PAPER plus lost its strategy sidebar - the strategy list is not inside [data-lgframe-side="p2"]' % nm)
                elif not r.get('listLeft'):
                    fails.append('%s: PAPER plus: the strategy list sidebar is not to the LEFT of the top block (%r)' % (nm, r.get('sideGeo')))
            elif not r.get('sideBar'):
                fails.append('%s: PAPER plus lost its strategy sidebar' % nm)
            elif not r.get('legsInSide'):
                fails.append('%s: the LEGS panel is no longer inside the sidebar '
                             'column' % nm)
            elif (r.get('sideTrayMax') or 0) > 40:
                fails.append('%s: a sidebar control tray is %spx tall - its chips are '
                             'wrapping into a blob again' % (nm, r.get('sideTrayMax')))
        # ARCHIVED LEGS MUST NOT LEAK unless SHOW ARCHIVED asked for them
        def _is(lbl, pool):
            return any(lbl.startswith(x) for x in pool)
        leaked = [l for l in (r.get('tradeLegs') or {}) if _is(l, arch_labels)]
        if nm in ('show-archived', 'retired-open'):
            if arch_labels and not leaked:
                fails.append('%s: archived legs did not come back into the trades table' % nm)
        elif leaked:
            fails.append('%s: archived leg(s) %s still in the trades table with SHOW ARCHIVED off'
                         % (nm, ', '.join(sorted(leaked))))
        # the EL / NT / TV chips left the table for the trade panel (owner 12-28, board 406): the red-cross rule is judged there
        if r.get('redNoNt'):
            fails.append('%s: engine chips are back in the trade table: %s' % (nm, sorted(set(r['redNoNt']))))
        # CROWNS: exactly the declared ones, and only those
        drawn = {k for k, v in (r.get('crowned') or {}).items() if v}
        shown = set((r.get('crowned') or {}).keys())
        want = crown_keys & shown
        if drawn != want:
            fails.append('%s: crown drawn on %s, declared %s'
                         % (nm, sorted(drawn) or '(none)', sorted(want) or '(none)'))
        if r.get('crownIcons'):
            fails.append('%s: the crown icon is back on the strategy row(s) %s - since board 193 it is the Champion line of the row expansion' % (nm, r['crownIcons']))

    # NOISE #422 must be a LEGS row, labelled with the family name, and its trade must reach the trades table
    for nm in ('base', 'paper2'):
        r = cases.get(nm) or {}
        if 'NOISE_422' not in (r.get('legKeys') or []):
            fails.append('%s: no NOISE_422 row on the board' % nm)
        if not any(l.startswith('NOISE #422') for l in (r.get('tradeLegs') or {})):
            fails.append('%s: the NOISE #422 trade did not reach the trades table' % nm)
    # BOOK AS-IF on NT8 PAPER (paper2 case, fixture book table + as-if doc seeded by the probe). Owner 11-25 (board 183) + 11-30 (change log
    # 93.30 / 93.31): the strategies are ONE flat list - every book leg NinjaTrader does not trade is a row of it with a 'shadow' tag, its book
    # chips and a switch; the book chips are one line above the rows; no Books panel, no LIVE / WHAT-IF buttons, no what-if KPI table. A
    # switched-on shadow is IN the hero, tiles, chart total and calendar until it is switched off again; the BOOK group stays the account.
    _bka = ((cases.get('paper2') or {}).get('int') or {}).get('bka') or {}
    _bka_ok = []
    _GRP_ORDER = ['book', 'fwd', 'other', 'retired']
    _ml = _bka.get('ml') or {}
    if _ml.get('err') or not _ml:
        fails.append('paper2 one strategy list: the case did not run: %s' % (_ml.get('err') or 'no readout'))
    else:
        _o = [g[0] for g in (_ml.get('grps') or [])]
        if _ml.get('lists') != 1 or _o != _GRP_ORDER or any(re.search(r'shadow', g[1], re.I) for g in (_ml.get('grps') or [])):
            fails.append('paper2 one strategy list: %r lists, groups %r, want one list with %r and no shadow section' % (_ml.get('lists'), _ml.get('grps'), _GRP_ORDER))
        _mr = _ml.get('rows') or []
        if sorted(x.get('id') for x in _mr) != ['DISC525_hybrid', 'NOISE382_keel']:
            fails.append('paper2 one strategy list: ML legs listed %r, want DISC525_hybrid and NOISE382_keel once each' % ([x.get('id') for x in _mr],))
        for x in _mr:
            if x.get('grp') != 'book' or x.get('kind') is not None or x.get('tags') != [] or x.get('sw') != 'bkasw':
                fails.append("paper2 one strategy list: the ML leg %s is not a plain row of the list (no word tag) with its own switch: %r" % (x.get('id'), x))
        if '"NOISE382_keel"' not in str(_ml.get('stored') or ''):
            fails.append('paper2 one strategy list: the ML row switch did not write el_bka_on_nt8 (%r)' % (_ml.get('stored'),))
    if _bka.get('err') or not _bka.get('s0'):
        fails.append('paper2 book as-if: the case did not run: %s' % (_bka.get('err') or 'no readout'))
    else:
        s0, s2, s3, s3b, s4, s5, s6 = (_bka.get(k) or {} for k in ('s0', 's2', 's3', 's3b', 's4', 's5', 's6'))
        for _k in ('s2', 's3', 's3b', 's4', 's5', 's6'):
            if not _bka.get(_k):
                fails.append('paper2 book as-if: step %s did not run (a switch or the book chip could not be clicked)' % _k)
        gone = _bka.get('gone') or {}
        if gone.get('panel') or gone.get('view') is None or gone.get('view'):
            fails.append('paper2 book as-if: %r Books panel(s) and %r LIVE / WHAT-IF button(s) on the board, want none (board 183)' % (gone.get('panel'), gone.get('view')))
        # board 154 (owner GO 11-22): one chip per book on one line above the rows, each leg once
        chs = [c.rstrip('*') for c in (s0.get('chips') or [])]
        if not chs or len(set(chs)) != len(chs) or sorted(chs) != ['#463', '30'] or not s0.get('chipsAbove'):
            fails.append('paper2 book as-if: book chips %r (above the rows %r), want one chip per book, 30 and #463, above the rows' % (s0.get('chips'), s0.get('chipsAbove')))
        if any(c.endswith('*') for c in (s0.get('chips') or [])):
            fails.append('paper2 book as-if: a book chip reads active with no shadow leg on: %r' % (s0.get('chips'),))
        if [g[0] for g in (s0.get('grps') or [])] != _GRP_ORDER or s0.get('lists') != 1:
            fails.append('paper2 book as-if: groups %r in %r list(s), want one list with %r' % (s0.get('grps'), s0.get('lists'), _GRP_ORDER))
        if sorted(s0.get('legIds') or []) != ['OPUS55a', 'OPUS86a', 'PICK6']:   # a live leg is never listed again as a shadow
            fails.append('paper2 book as-if: shadow rows %r, want OPUS55a, PICK6 and OPUS86a once each' % (s0.get('legIds'),))
        if not s0.get('inRail'):
            fails.append('paper2 book as-if: the book chips and the shadow rows are not in the strategy sidebar (.p2rail)')
        _lv0 = {x.get('key'): x for x in (s0.get('live') or [])}
        for x in (s0.get('live') or []) + (s0.get('legs') or []):   # board 363
            if [q for q in (x.get('rowTags') or []) if q != 'ML']:
                fails.append('paper2 book as-if: a book chip stands on the row of %s, not in its expansion: %r' % (x.get('key') or x.get('id'), x.get('rowTags')))
        _orb = _lv0.get('ORB') or {}
        if _orb.get('kind') is not None or _orb.get('on') != 'true' or _orb.get('tags') != ['30', '#463']:
            fails.append("paper2 book as-if: ORB is not a row without a word tag (board 388: live = the blue dot) on its strategy switch with the chips of both books that hold it: %r" % (_orb,))
        for _lk in ('ENGUQ_335', 'NOISE_422', 'TTM_299_SSOF2R5'):
            if (_lv0.get(_lk) or {'kind': '?'}).get('kind') is not None or (_lv0.get(_lk) or {}).get('tags') != ['#463']:
                fails.append("paper2 book as-if: %s is not a row without a word tag with the #463 chip: %r" % (_lk, _lv0.get(_lk)))
        leg0 = {x.get('id'): x for x in (s0.get('legs') or [])}
        for lid, val in (('OPUS55a', '+$750.00'), ('PICK6', '+$300.00')):   # the as-if fixture: +1,000 - 250, and +300
            x = leg0.get(lid) or {}
            if (x.get('kind'), x.get('grp'), x.get('sw'), x.get('on'), x.get('off'), x.get('tags'), x.get('val')) != (None, 'book', 'bkasw', 'false', True, ['30'], val):
                fails.append("paper2 book as-if: the %s row is not a row without a word tag, switch off, chip 30, %s: %r" % (lid, val, x))
        x = leg0.get('OPUS86a') or {}
        if x.get('kind') is not None or x.get('sw') is not None or 'no SPY' not in (x.get('why') or '') or re.search(r'[0-9]', x.get('val') or ''):
            fails.append('paper2 book as-if: a leg with no series must have no $, no switch, and its reason in the row (%r)' % (x,))
        # a shadow switched ON: its solid line, the total and the account figures recompute with it (+1,000 - 250), and it is remembered
        sh2 = [q[0] for q in (s2.get('chart', {}).get('sh') or [])]
        p2 = s2.get('paths') or []
        if sh2 != ['OPUS55a'] or [q[0] for q in p2] != ['OPUS55a'] or p2[0][3] != 'none':
            fails.append('paper2 book as-if: switching OPUS55a on did not draw its one solid line: %r / %r' % (sh2, p2))
        t0, t2 = s0.get('chart', {}).get('tot'), s2.get('chart', {}).get('tot')
        if t0 is None or t2 is None or round(t2 - t0, 2) != 750.0 or s2.get('chart', {}).get('wi'):
            fails.append('paper2 book as-if: the chart total is not the account + the shadow 750 (%r -> %r, extra what-if lines %r)' % (t0, t2, s2.get('chart', {}).get('wi')))
        if None in (s0.get('hero'), s2.get('hero')) or abs(s2['hero'] - s0['hero'] - 750) > 1 or s2.get('big') == s0.get('big') or s2.get('tiles') == s0.get('tiles'):
            fails.append('paper2 book as-if: OPUS55a on did not move the hero and the tiles by its 750 (%r -> %r, %r -> %r)' % (s0.get('big'), s2.get('big'), s0.get('tiles'), s2.get('tiles')))
        if s2.get('whatif') is not None or s0.get('whatif') is not None:   # owner 12-28 (board 406): one total, in the headline; its label says 'incl. calculated'
            fails.append('paper2 book as-if: a second total line stands above the rows (%r with OPUS55a on, %r with nothing on)' % (s2.get('whatif'), s0.get('whatif')))
        for k in ('bookNet', 'bookN', 'tradeRows', 'sw', 'grps'):   # the BOOK group and the trade list stay the account
            if s2.get(k) != s0.get(k) or s5.get(k) != s0.get(k):
                fails.append('paper2 book as-if: a shadow moved the account figure %s (%r -> %r / %r)' % (k, s0.get(k), s2.get(k), s5.get(k)))
        x = {q.get('id'): q for q in (s2.get('legs') or [])}.get('OPUS55a') or {}
        if x.get('on') != 'true' or x.get('off') or _bka.get('stored') != '["OPUS55a"]' or _bka.get('stored4') != '[]':
            fails.append('paper2 book as-if: the switch of OPUS55a does not read on / is not remembered (%r, %r, after off %r)' % (x, _bka.get('stored'), _bka.get('stored4')))
        if _bka.get('lines2') != '1':   # switching a shadow leaves the STRATEGY LINES toggle as it was (seeded on)
            fails.append('paper2 book as-if: switching a shadow leg on changed the STRATEGY LINES toggle (%r)' % (_bka.get('lines2'),))
        # a LIVE leg's own switch with the shadow on: that leg leaves the account and the total, the shadow stays; back on = as before
        _orb3 = {q.get('key'): q for q in (s3.get('live') or [])}.get('ORB') or {}
        d3 = None if None in (s2.get('bookNet'), s3.get('bookNet')) else round(s3['bookNet'] - s2['bookNet'], 2)
        if not d3 or _orb3.get('on') != 'false' or [q[0] for q in (s3.get('chart', {}).get('sh') or [])] != ['OPUS55a'] \
                or round((s3.get('chart', {}).get('tot') or 0) - (t2 or 0), 2) != d3:
            fails.append('paper2 book as-if: the ORB switch did not take ORB out of the book and the total with the shadow left on (book %r -> %r, total %r -> %r, row %r)'
                         % (s2.get('bookNet'), s3.get('bookNet'), t2, s3.get('chart', {}).get('tot'), _orb3))
        # off again: every figure is the account's
        for nm_, sx in (('OPUS55a switched off', s4), ('a second click on the [30] chip', s6)):
            for k in ('big', 'hero', 'tiles', 'cal', 'bookNet', 'bookN', 'tradeRows', 'chart', 'paths', 'whatif', 'chips'):
                if sx.get(k) != s0.get(k):
                    fails.append('paper2 book as-if: after %s the %s is not the account again (%r -> %r)' % (nm_, k, s0.get(k), sx.get(k)))
        if s3b.get('chart') != s2.get('chart') or s3b.get('hero') != s2.get('hero'):
            fails.append('paper2 book as-if: ORB off and on again did not come back (%r -> %r)' % (s2.get('chart'), s3b.get('chart')))
        ids5 = sorted(x[0] for x in (s5.get('chart', {}).get('sh') or []))
        if ids5 != ['OPUS55a', 'PICK6'] or round((s5.get('chart', {}).get('tot') or 0) - (t0 or 0), 2) != 1050.0:
            fails.append('paper2 book as-if: one click on the [30] book chip switched on %r (total %r -> %r), want its two shadow legs, +1,050' % (ids5, t0, s5.get('chart', {}).get('tot')))
        if '30*' not in (s5.get('chips') or []) or '#463*' in (s5.get('chips') or []):
            fails.append('paper2 book as-if: the [30] chip alone must read active with all its legs on: %r' % (s5.get('chips'),))
        _bka_ok = [len(s0.get('legs') or []), len(chs), len(p2)]
        # the what-if KPI table stays gone (board 183), its slot takes no height, no what-if / sized tag outside the chart bar (board 159)
        for _nm, _sx in (('s0', s0), ('s2', s2), ('s5', s5)):
            if _sx.get('kpi') != 0 or _sx.get('kslot'):
                fails.append('paper2 book as-if: a what-if KPI table is back (%s: %r part(s), slot %r px)' % (_nm, _sx.get('kpi'), _sx.get('kslot')))
            if _sx.get('strayTags'):
                fails.append('paper2 board 159: a what-if / sized tag outside the chart bar (%s: %r)' % (_nm, _sx.get('strayTags')))
        # COLOURS: two shadow legs on = two different strokes; the row's dot, the line key and the hover readout carry the same colour
        pth = {x[0]: x for x in (s5.get('paths') or [])}
        sO, sP = (pth.get('OPUS55a') or [None, None])[1], (pth.get('PICK6') or [None, None])[1]
        if not sO or not sP or sO == sP or any(x[3] != 'none' for x in pth.values()):
            fails.append('paper2 shadow colours: two shadow legs on do not draw two solid lines in different colours (%r)' % (s5.get('paths'),))
        if 'whatif' in pth:
            fails.append('paper2 shadow colours: a separate what-if total line is drawn (%r)' % (pth.get('whatif'),))
        dots = {x.get('id'): x.get('dot') for x in (s5.get('legs') or [])}
        lgm = {x[0]: x for x in (s5.get('legsh') or [])}
        hov = _bka.get('hover') or {}
        hnm, hrows = dict((x[0], x[1]) for x in (hov.get('names') or [])), hov.get('rows') or []
        for lid, st, val in (('OPUS55a', sO, '+$750.00'), ('PICK6', sP, '+$300.00')):
            if not st or dots.get(lid) != st:
                fails.append('paper2 shadow colours: the %s row dot %r does not match its line %r' % (lid, dots.get(lid), st))
            e = lgm.get(lid)
            if not e or e[1] != st or e[2]:
                fails.append('paper2 shadow colours: the line key has no %s entry in its colour, or it carries a shadow mark again: %r' % (lid, e))
            hr = [x for x in hrows if hnm.get(lid) and x[0] == '%s%s' % (hnm[lid], val)]
            if len(hr) != 1 or hr[0][1] != st:
                fails.append('paper2 shadow colours: the hover readout has no %s %s in its colour %r (%r)' % (lid, val, st, hov))
        if hrows and len(hrows) > s5.get('chart', {}).get('n'):   # a strategy at $0 has no line (owner 12-25)
            fails.append('paper2 shadow colours: the hover readout lists %d lines, the chart draws %r' % (len(hrows), s5.get('chart', {}).get('n')))
        fx = _bka.get('fx') or {}
        # cum 1000, -2000, -1500, -2500 on $10,000: high 11,000, low 7,500 -> 31.818%; one open episode of $3,500; PF per day 1500 / 4000
        if (round(fx.get('ddPct') or 0, 3) != 31.818 or fx.get('maxDD') != 3500 or round(fx.get('pf') or 0, 3) != 0.375
                or fx.get('dd5n') != 1 or round(fx.get('dd5') or 0, 2) != 3500 or not fx.get('perDay') or round(fx.get('winRate') or 0, 2) != 0.5
                # board 144 items 2 + 20: ROC@30k = 30 x MAR (30 x -2500 over 365 days / 3500 = -21.44 pct). Sortino over the 251 days the
                # market is open in 2026 (261 weekdays less 10 holidays - a holiday is not a zero day since 12-15), not the 4 days that moved:
                # mean -2500 / 251, downside sqrt((3000^2 + 1000^2) / 251), x sqrt(252) = -0.792
                or fx.get('days') != 251 or round(fx.get('sortino') or 0, 3) != -0.792 or round(fx.get('roc30') or 0, 2) != -21.44 or fx.get('short')):
            fails.append('paper2 KPI maths: the fixture is off: %r' % (fx,))
        sl = _bka.get('slots') or []
        if len(set(sl)) != 8 or sl != (_bka.get('slotsStable') or []):
            fails.append('paper2 shadow colours: 8 legs of one book table do not get 8 stable, distinct slots (%r / %r)' % (sl, _bka.get('slotsStable')))
    # LEDGER VIEWS: a switched-on shadow is applied at once (board 183), stacked DAILY bars, FIXED | RISK n %
    def start_real_delta(sp, dd):
        # the hero realized moves by exactly (sized $ - fixed $) of the one stopped trade
        return (sp.get('real') or 0) - (dd.get('real') or 0)
    _lv = ((cases.get('paper2') or {}).get('int') or {}).get('lgv') or {}
    _lgv_ok = False
    if _lv.get('err') or not _lv.get('a'):
        fails.append('paper2 ledger views: the case did not run: %s' % (_lv.get('err') or 'no readout'))
    else:
        a, c, dd, e, f = (_lv.get(k) or {} for k in ('a', 'b', 'd', 'e', 'f'))   # a: no shadow on; c: OPUS55a on; dd: off again
        if a.get('size') != 'fixed' or a.get('tags') or a.get('wi') or a.get('viewBtns') != 0 or a.get('sizeBtns') != 4:
            fails.append('paper2 ledger views: with no shadow on the bar must read FIXED, untagged, with its 4 sizing buttons and no LIVE / WHAT-IF button (%r)' % (a,))
        if not c:
            fails.append('paper2 ledger views: the shadow switch could not be clicked')
        else:
            if _lv.get('stored') != '["OPUS55a"]' or c.get('viewBtns') != 0 or c.get('size') != 'fixed':
                fails.append('paper2 ledger views: the shadow switch is not remembered / moved the bar (%r, stored %r)' % (c, _lv.get('stored')))
            if sorted(c.get('wi') or []) != ['cal', 'stats']:
                fails.append('paper2 ledger views: a shadow on does not mark the tiles and the calendar (%r)' % (c.get('wi'),))
            # board 155, changed by the owner 12-28 (board 406): the calculated trades look like every other row and are counted; the last column says 'calculated'
            shW = _lv.get('shW') or []
            if len(shW) != 2 or any(r.get('g') or r.get('tag') or r.get('op') != 1 for r in shW) or not all('calculated' in (r.get('txt') or '') for r in shW):
                fails.append("paper2 board 155: a calculated strategy on must list its 2 closed in-range trades as normal rows (not dimmed, no tag) that say 'calculated' (%r)" % (shW,))
            if _lv.get('shL') != []:
                fails.append('paper2 board 155: with the shadow off its as-if rows are still in the NT8 trade table (%r)' % (_lv.get('shL'),))
            _tot = lambda s: int((re.search(r'/\s*([\d,]+) trades', s or '') or [0, '-1'])[1].replace(',', ''))
            if _tot(_lv.get('cntW')) != _tot(_lv.get('cnt0')) + 2 or '2 calculated' not in (_lv.get('cntW') or '') or _lv.get('cntL') != _lv.get('cnt0'):
                fails.append("paper2 board 155: the trade count must take the 2 calculated trades in, say '2 calculated', and drop them with the switch (%r / %r / %r)" % (_lv.get('cnt0'), _lv.get('cntW'), _lv.get('cntL')))
            # ledgerfix5 D/E: RISK 1 % sizes the shadow's as-if trade with a risk_usd like a live trade; the one without stays 'fixed (no stop)'
            sR, sF, sN = _lv.get('shR') or {}, _lv.get('shF') or [], _lv.get('shN') or {}
            u0 = (sR.get('tU') or {}).get('0')
            rowsR = sR.get('rows') or []
            if not (isinstance(u0, (int, float)) and u0 > 0) or sR.get('byTrade') is not True or (sR.get('tFix') or {}).get('1') is not True:
                fails.append('paper2 ledgerfix5 D: RISK 1 %% did not size the risk_usd shadow trade per trade (%r)' % (sR,))
            else:
                qs = sorted((r.get('q') or '') for r in rowsR)
                num = [q for q in qs if q != 'fixed']
                if len(qs) != 2 or 'fixed' not in qs or len(num) != 1 or abs(float(num[0]) - round(u0, 3)) > 1e-9:
                    fails.append('paper2 ledgerfix5 E: under RISK 1 %% the shadow SIZE cells read %r, want the sized %r and one fixed' % (qs, u0))
                if not any('fixed (no stop)' in (r.get('txt') or '') for r in rowsR) or not any('traded 1' in (r.get('ttl') or '') for r in rowsR):
                    fails.append("paper2 ledgerfix5 D/E: the no-risk shadow row must say 'fixed (no stop)' and the hover the as-traded size (%r)" % (rowsR,))
                want = round(1000 * u0 + (-250 if sR.get('eA') == sR.get('eB') else 0), 2)
                got = ((sR.get('days') or {}).get(sR.get('eA')) or {}).get('p')
                if got is None or round(got, 2) != want:
                    fails.append('paper2 ledgerfix5 D: the sized shadow day %r reads %r, want %r (1000 x %r units)' % (sR.get('eA'), got, want, u0))
                if sorted(r.get('pts') for r in sF) != sorted(r.get('pts') for r in rowsR) or any(r.get('pts') in (None, '--') for r in sF):
                    fails.append('paper2 ledgerfix5 E: the shadow PTS moved with sizing (FIXED %r, RISK %r)' % ([r.get('pts') for r in sF], [r.get('pts') for r in rowsR]))
            if sN.get('fixed') is not True or sN.get('noStop') is not True or 'fixed (no stop)' not in (sN.get('rowTip') or ''):
                fails.append("paper2 ledgerfix5 D: a shadow with no risk figure under RISK 1 %% must be FIXED and say 'fixed (no stop)' in its row's hover (%r)" % (sN,))
            # OPUS55a as-if +1000 then -250 on two plotted days (one day = the same 750)
            if c.get('real') is None or a.get('real') is None or round(c['real'] - a['real'], 2) != 750.0:
                fails.append('paper2 ledger views: the realized %r with the shadow on is not the account %r + the shadow 750' % (c.get('real'), a.get('real')))
            if c.get('end') is None or a.get('end') is None or round(c['end'] - a['end'], 2) != 750.0:
                fails.append('paper2 ledger views: the chart end %r with the shadow on is not the account %r + 750' % (c.get('end'), a.get('end')))
            if c.get('big') == a.get('big') or c.get('tiles') == a.get('tiles'):
                fails.append('paper2 ledger views: the shadow did not move the hero / the tiles (%r / %r)' % (c.get('big'), c.get('tiles')))
        for k in ('big', 'real', 'tiles', 'end', 'wi', 'tags'):
            if dd.get(k) != a.get(k):
                fails.append('paper2 ledger views: with the shadow off again the %s is not the account again (%r -> %r)' % (k, a.get(k), dd.get(k)))
        st = _lv.get('stack') or []
        if not st:
            fails.append('paper2 stacked bars: no stacked day bar with DAILY BARS on')
        sh_seen = False
        for g in st:
            tot = round(sum(x[1] for x in g.get('segs') or []), 2)
            if abs(tot - g.get('net', 0)) > 0.011:
                fails.append('paper2 stacked bars: %s segments add to %r, the day net is %r' % (g.get('d'), tot, g.get('net')))
            for k, v, fill, want in (g.get('segs') or []):
                if k == 'OPUS55a':
                    sh_seen = True
                if k != 'other' and fill != want:
                    fails.append('paper2 stacked bars: %s segment %s is %r, its line colour is %r' % (g.get('d'), k, fill, want))
        if st and not sh_seen:
            fails.append('paper2 stacked bars: the switched-on shadow OPUS55a has no segment of its own')
        tip = _lv.get('tip')
        if not isinstance(tip, list) or not tip or any(x[2] and x[1] != x[2] for x in tip):
            fails.append('paper2 stacked bars: the hover does not list each strategy in its colour (%r)' % (tip,))
        if not e or e.get('size') != 'r1' or 'size' not in (e.get('tags') or []):
            fails.append('paper2 sizing: RISK 1 %% did not show its tag (%r)' % (e,))
        # v91.83: the fixture trades log no stop, so RISK 1 % must read exactly FIXED (no stop, fixed size)
        if e and e.get('real') != dd.get('real'):
            fails.append('paper2 sizing: with no stop on any trade RISK 1 %% must read exactly FIXED (%r -> %r)' % (dd.get('real'), e.get('real')))
        sp = _lv.get('stop') or {}
        if not sp:
            fails.append('paper2 sizing: the stop row could not be set up')
        else:
            # HAND: risk a contract = 10 pts x $20 (NQ) or $50 (ES), units = floor(100,000 x 1 % / risk) in 0.1 steps, cap 10, $ = $ a contract x units
            pv = round((sp.get('risk') or 0) / 10.0, 6)
            want_u = min(math.floor(100000 * 0.01 / (10 * pv) * 10 + 1e-9) / 10.0, 10) if pv in (20, 50) else None
            want_usd = round(sp['pu'] * want_u, 2) if want_u is not None else None
            if (pv not in (20, 50) or sp.get('fixed') is not False or sp.get('units') != want_u or want_usd is None
                    or abs((sp.get('usd') or 0) - want_usd) > 0.011 or sp.get('riskN') != 1 or sp.get('fixN') != sp.get('n') - 1
                    or sp.get('others') != 0 or sp.get('off')
                    or abs(start_real_delta(sp, dd) - (want_usd - sp['fx'])) > el_tol(sp.get('real') or 0, 2)):   # board 145-D: realized prints at elMoney precision
                fails.append('paper2 sizing: the stopped trade is not the hand figure (%s NQ, $%s from $100,000 at $%s a point x 10): %r'
                             % (want_u, want_usd, pv, sp))
            _lv['_want'] = (want_u, want_usd, pv)
        sz = _lv.get('sz') or {}
        if (not sz or round(sz.get('start') or 0, 2) != 100000.0 or sz.get('storedSize') != 'r1'
                or (sz.get('taken') or 0) + (sz.get('skipped') or 0) + (sz.get('fixN') or 0) != sz.get('n')
                or (sz.get('riskN') or 0) + (sz.get('fixN') or 0) != sz.get('n')):
            fails.append('paper2 sizing: RISK 1 %% on ALL must start at $100,000, count every trade once (risk-sized + fixed = n) and be remembered (%r)' % (sz,))
        # v91.83: a trade with no stop is NOT sized - its $ is its FIXED as-traded $ exactly, with no units
        if sz and (sz.get('fixedOff') or sz.get('fixedUnits')):
            fails.append('paper2 sizing: a no-stop trade moved off its FIXED $ (%r, %r with units)' % (sz.get('fixedOff'), sz.get('fixedUnits')))
        hc = _lv.get('heroCnt') or {}
        if sz and (str(hc.get('r')) != str(sz.get('riskN')) or str(hc.get('f')) != str(sz.get('fixN')) or 'risk-sized' not in (hc.get('txt') or '')):
            fails.append('paper2 sizing: the hero size tag does not count risk-sized vs fixed trades (%r vs %r)' % (hc, sz))
        if _lv.get('noMedian'):
            fails.append('paper2 sizing: the median-loss fallback is still on the page (%r)' % (_lv.get('noMedian'),))
        try:
            _src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html'), encoding='utf-8').read()
            for _bad in ('lgvMedianLoss', 'lgvFallbacks', 'median loss used'):
                if _bad in _src:
                    fails.append('paper2 sizing: %r is still in index.html (no median fallback in the ledger sizing path)' % _bad)
        except OSError:
            pass
        for k in ('big', 'real', 'tiles', 'end'):
            if f.get(k) != dd.get(k):
                fails.append('paper2 sizing: FIXED is not the account again (%s %r -> %r)' % (k, dd.get(k), f.get(k)))
        # HAND-COMPUTED (risk_sizing.size_chain, stop-only, $100,000 at 1 %, 0.1 steps, cap 10). v91.83: no median fallback.
        #   A (stop $500): 100,000 x 1 % / 500 = 2.0 units -> +2,000.  B, C (no stop): FIXED as traded -> -400, -600 (units null).
        #   D: 101,000 x 1 % / 20,000 risk = 0.05 -> 0 -> skipped.  E: 1,010 / 50 = 20.2 -> capped 10 -> +100.  Net +1,100.
        #   (v91.81 with the median-loss guess read B -800 and C -1,200.)
        fx = _lv.get('fx') or {}
        if (fx.get('usd') != [2000, -400, -600, 0, 100] or fx.get('units') != [2, None, None, 0, 10] or fx.get('taken') != 2
                or fx.get('skipped') != 1 or fx.get('fixN') != 2 or fx.get('riskN') != 3 or fx.get('fixed') != [False, True, True, False, False]):
            fails.append('paper2 sizing: the RISK 1 %% fixture is not the hand figure (+2000, fixed -400 -600, skip, +100): %r' % (fx,))
        if _lv.get('fxSh') != 705:
            fails.append('paper2 sizing: $30,000 x 2 %% / $0.85 a share must be 705 whole shares, got %r' % (_lv.get('fxSh'),))
        # daily-only shadows: S carries a real stop distance ($100 a unit), F carries none (stays FIXED, never guessed).
        # Day 1: 100,000 x 1 % / 100 = 10 -> S -2,000; F -200 as published; live +500 -> 98,300. Day 2: 983 / 100 = 9.83 -> 9.8 -> S +2,940
        fs = _lv.get('fxScale') or {}
        dmap = {k: v.get('p') for k, v in (fs.get('days') or {}).items()}
        if (dmap != {'2026-01-02': -2000, '2026-01-03': 2940} or fs.get('risk') != 100 or fs.get('fixed') is not False
                or (fs.get('units') or {}).get('2026-01-03') != 9.8):
            fails.append('paper2 sizing: the daily shadow scaling fixture is off: %r' % (fs,))
        # ledgerfix5 D: the per-trade shadow sizing fixture (see the page side for the working)
        ft = _lv.get('fxTrade') or {}
        if ({k: v.get('p') for k, v in (ft.get('days') or {}).items()} != {'2026-01-02': 1700} or (ft.get('tU') or {}).get('0') != 2
                or (ft.get('tFix') or {}).get('1') is not True or ft.get('fixed') is not False or ft.get('byTrade') is not True):
            fails.append('paper2 ledgerfix5 D: the per-trade shadow sizing fixture is off (want day +1700, tU {0: 2}, tFix {1: true}): %r' % (ft,))
        ff = fs.get('F') or {}
        if ff.get('fixed') is not True or ff.get('risk') is not None or {k: v.get('p') for k, v in (ff.get('days') or {}).items()} != {'2026-01-02': -200}:
            fails.append('paper2 sizing: a shadow leg with no stop distance must stay FIXED as published: %r' % (ff,))
        _lgv_ok = True
    if _lgv_ok:
        say('PAPERPROBE ledger views: a shadow switched on adds +750 to hero / chart and marks tiles + calendar, off = the account again, '
            '%d stacked days add up in line colours, RISK 1 %% re-prices from $100,000 (%s risk-sized, %s fixed), FIXED = account; '
            'size_chain fixture +1,100 (2000, fixed -400 -600, skip, +100), no median fallback; one trade given a 10-pt stop -> %s NQ, $%s (fixed $%s)'
            % (len(_lv.get('stack') or []), (_lv.get('sz') or {}).get('riskN'), (_lv.get('sz') or {}).get('fixN'),
               (_lv.get('stop') or {}).get('units'), (_lv.get('stop') or {}).get('usd'), (_lv.get('stop') or {}).get('fx')))
        _sr = _lv.get('shR') or {}
        say('PAPERPROBE ledgerfix5 D/E (NT8): shadow row with risk_usd $500 -> %r NQ at RISK 1 %% (SIZE cells %r), no-risk row fixed (no stop); '
            'PTS FIXED %r = RISK %r; no risk at all -> fixed %r, row hover says so %r; per-trade fixture day %r'
            % ((_sr.get('tU') or {}).get('0'), [r.get('q') for r in (_sr.get('rows') or [])], [r.get('pts') for r in (_lv.get('shF') or [])],
               [r.get('pts') for r in (_sr.get('rows') or [])], (_lv.get('shN') or {}).get('fixed'), 'fixed (no stop)' in ((_lv.get('shN') or {}).get('rowTip') or ''),
               (_lv.get('fxTrade') or {}).get('days')))
    # the capture-health line: one per instrument, low-delta day flagged in words (not colour alone)
    for nm in ('base', 'paper2'):
        r = cases.get(nm) or {}
        if ('2,331/2,340 bars, delta on 98%' not in (r.get('capNQ') or '')
                or 'split starts 08:20 ET' not in (r.get('capNQ') or '')):
            fails.append('%s: NQ capture line missing or wrong: %r' % (nm, r.get('capNQ')))
        if 'delta on 38%' not in (r.get('capES') or '') or 'LOW' not in (r.get('capES') or ''):
            fails.append('%s: ES capture line not flagged LOW: %r' % (nm, r.get('capES')))

    # EXIT-DAY board: the shared frame's day headers, OPEN NOW block and unrealised label are asserted from the fixture further down (LEDGER step 8).
    r = cases.get('reports-open') or {}
    if not r.get('closeDayTh') or not r.get('bookTh'):
        fails.append('reports-open: DAILY REPORTS lost its CLOSE DAY / BOOK $ columns')
    if '987,654' in ((cases.get('paper2') or {}).get('heroBig') or ''):
        fails.append('paper2: an open trade mark leaked into the hero net')

    # LEDGER step 3 + BOOK -- the numbers must tie out on the PAPER * layout. The book is READ from api/paper.py
    # (_BOOK), never kept here, so a changed book fails this probe until the board follows.
    book_w = {}
    try:
        _m = re.search(r"^    _BOOK_PAGE = (\{[^}]*\})", io.open(os.path.join(root, 'api', 'paper.py'), encoding='utf-8').read(), re.M)
        book_w = {k: float(v) for k, v in __import__('ast').literal_eval(_m.group(1)).items()}
    except Exception as e:
        fails.append('could not read _BOOK out of api/paper.py: %s' % e)
    closed = [t for t in fixture['trades'] if t.get('open') is not True]
    def _w(t):
        return book_w.get(str(t.get('leg') or '').upper(), 0.0)
    exp_book = round(sum((t.get('pnl_usd') or 0) * _w(t) for t in closed))
    exp_fwd = sum(t.get('pnl_usd') or 0 for t in closed
                  if t.get('leg') in defs and not _w(t) and not defs[t['leg']]['archived'])
    exp_other = sum(t.get('pnl_usd') or 0 for t in closed if t.get('leg') not in defs and not _w(t))
    n_all = len(fixture['trades'])
    TIE = ('paper2', 'other-open', 'other-on', 'legs-off-p2', 'warn-stale-bridge', 'fwd-closed', 'fwd-open', 'book-fallback',
           'retired-open', 'stats-open', 'cal-closed', 'cal-aug', 'phone375')
    for nm in TIE:
        r = cases.get(nm) or {}
        ld, hn, be, li = r.get('loaded') or {}, r.get('heroNum'), r.get('boldEnd'), r.get('listed') or {}
        if ld.get('loaded') != n_all or str(ld.get('stored')) != str(n_all):
            fails.append('%s: all-time trade count shown %s of stored %s, fixture holds %d'
                         % (nm, ld.get('loaded'), ld.get('stored'), n_all))
        if hn is None or be is None or li.get('net') is None:
            fails.append('%s: hero number / bold line end / BOOK group total missing (%s, %s, %s)'
                         % (nm, hn, be, li.get('net')))
            continue
        if abs(hn - be) > 1.0 or abs(hn - li['net']) > 1.0 or li.get('tie') != '1':
            fails.append('%s: big NET %s, end of the bold line %s, BOOK group total %s (tie=%s) do not agree'
                         % (nm, hn, be, li['net'], li.get('tie')))
        if 'book #463 \u00b7 nt8 futures paper' not in (r.get('cap') or '').lower():
            fails.append('%s: the hero label is not BOOK #463 - NT8 futures paper: %r' % (nm, r.get('cap')))
        # LEDGER redesign step 9 (owner 2026-11-01): ONE big-number rule on all three boards - the headline is NET EQUITY, the realised
        # money plus the mark of everything still open, and it carries the words 'net equity'. Both parts keep their own line under it.
        # Known limit: the test data hold an open trade of $987,654, so the headline is read in thousands and an error under about $100 passes.
        ne, op = r.get('netEqNum'), r.get('openNum') or 0
        if ne is None:
            fails.append('%s: no big number to read (#p2-hero-value)' % nm)
        elif abs(ne - (hn + op)) > _el_money_tol(hn + op) + _el_money_tol(hn) + _el_money_tol(op):   # board 145-D: each part is read at elMoney precision too   # calm-down item 6: the headline is compact from $100k, no cents from $1,000
            fails.append('%s: the big number is %s, but net equity is the realised %s plus the open %s = %s (redesign step 9)'
                         % (nm, ne, hn, op, round(hn + op, 2)))
        # LEDGER UI r2 (item 1): the words beside the number are gone (the label names it); the qualifier node stays, empty
        if r.get('heroQual') is None or (r.get('heroQual') or '') != '':
            fails.append("%s: the big number's qualifier reads %r, want an empty qualifier node (LEDGER UI r2 item 1: the label alone says net equity)" % (nm, r.get('heroQual')))
        if 'net equity' not in (r.get('cap') or '').lower():
            fails.append('%s: the hero label does not name the big number as net equity: %r' % (nm, r.get('cap')))
    for nm in ('paper2', 'other-open', 'other-on', 'warn-stale-bridge', 'fwd-closed', 'fwd-open', 'book-fallback'):
        r = cases.get(nm) or {}
        if r.get('heroNum') is not None and abs(r['heroNum'] - exp_book) > 1.0:
            fails.append('%s: big NET %s is not the BOOK figure %s (a leg outside _BOOK leaked in, a book leg dropped, '
                         'or the TTM weight is not applied)' % (nm, r['heroNum'], exp_book))
        bh, fh, oh = r.get('bookHd') or {}, r.get('fwdHd') or {}, r.get('otherHd') or {}
        if not bh or abs(bh.get('net', 0) - exp_book) > 1.0 or bh.get('legs') != len(book_w):
            fails.append('%s: BOOK group total %s over %s legs, expected %s over %d' % (nm, bh.get('net'), bh.get('legs'), exp_book, len(book_w)))
        if not fh or abs(fh.get('net', 0) - exp_fwd) > 0.5:
            fails.append('%s: Forward tests & controls subtotal %s, expected %s' % (nm, fh.get('net'), exp_fwd))
        if 'not counted' not in (fh.get('txt') or '').lower():
            fails.append('%s: Forward tests & controls is not labelled as not counted: %r' % (nm, fh.get('txt')))
        if not oh or abs(oh.get('net', 0) - exp_other) > 0.5 or not oh.get('legs'):
            fails.append('%s: Other / shadow group subtotal %s, expected %s' % (nm, oh.get('net'), exp_other))
        if 'not counted' not in (oh.get('txt') or '').lower():
            fails.append('%s: the Other group is not labelled as not counted: %r' % (nm, oh.get('txt')))
        keys = list(r.get('bookRowKeys') or [])
        if sorted(keys) != sorted(book_w) or len(keys) != len(book_w):
            fails.append('%s: BOOK rows %s are not exactly the _BOOK legs %s' % (nm, keys, sorted(book_w)))
        if (r.get('bookW') or {}) != book_w:
            fails.append('%s: the board used book weights %s, api/paper.py _BOOK says %s' % (nm, r.get('bookW'), book_w))
    # owner 11-21: NT8 PAPER hero shows today $ (+x%) and realized $ (+x%) - basis = the bridge's Sim101 cash; no bridge snapshot = no %
    _pr = cases.get('nt-roster') or {}
    _pp = _pr.get('p2pct') or {}
    _pctre = re.compile(r'^\([+-]\d+\.(\d{3}|\d{2})%\)$|^\(0\.00%\)$')
    for _k in ('today', 'realized'):
        _e = _pp.get(_k)
        if not _e:
            fails.append('nt-roster: the NT8 hero shows no %% beside %s (data-p2pct=%s)' % (_k, _k))
            continue
        if not _pctre.match(_e.get('t') or ''):
            fails.append('nt-roster: the %s %% reads %r, want (+x.xx%%) or (+x.xxx%%) under 0.1%%' % (_k, _e.get('t')))
        if 'Sim101' not in (_e.get('tip') or ''):
            fails.append('nt-roster: the %s %% hover does not name the Sim101 basis: %r' % (_k, _e.get('tip')))
        # owner 11-21 (ONE HERO GRID): the % is its row's % cell, in the colour of that row's $ figure
        _pc = [c for c in (_e.get('figCls') or '').split() if c.startswith(('hm-', 'lg-'))]
        _cc = [c for c in (_e.get('cls') or '').split() if c.startswith(('hm-', 'lg-'))]
        if not _e.get('inCell') or not _pc or _pc != _cc:
            fails.append('nt-roster: the %s %% is not in its row %% cell in the colour of the $ (%r vs %r)' % (_k, _e.get('figCls'), _e.get('cls')))
        if _e.get('cached'):
            fails.append('nt-roster: the %s %% is marked cached on a live bridge snapshot' % _k)
    if _pp.get('today') and (_pp['today'].get('label') or '') != 'today':
        fails.append("nt-roster: the today %% is not on the row labelled 'today' (label %r)" % (_pp['today'].get('label'),))
    # v91.75 (MANAGER 11-21): the % base is FIXED - NT8_PCT_BASE_USD ($100,000) + the realized before the range (today: before today) - so
    # the % shows in EVERY NT8 case, NT up, down or never seen, and its hover states the base; base attr = 100000 + the pre attr
    for _nm in ('paper2', 'nt-down', 'nt-none', 'nt-down-cached', 'nt-down-lastacc'):
        _pcd = (cases.get(_nm) or {}).get('p2pct') or {}
        for _k in ('today', 'realized'):
            _e = _pcd.get(_k)
            if not _e:
                fails.append('%s: the NT8 hero shows no %% beside %s - the fixed $100,000 base always gives one' % (_nm, _k))
                continue
            if not _pctre.match(_e.get('t') or ''):
                fails.append('%s: the %s %% reads %r' % (_nm, _k, _e.get('t')))
            if 'account + realized before' not in (_e.get('tip') or '') or 'fixed NT8 paper account size' not in (_e.get('tip') or ''):
                fails.append("%s: the %s %% hover does not state the base ('base $X = $100,000.00 account + realized before ...'): %r" % (_nm, _k, _e.get('tip')))
    for _nm in ('paper2', 'nt-roster', 'nt-down', 'nt-none', 'nt-down-cached', 'nt-down-lastacc'):
        for _k, _e in (((cases.get(_nm) or {}).get('p2pct') or {}).items()):
            if not _e:
                continue
            try:
                _bs, _pre = float(_e.get('base')), float(_e.get('pre'))
            except (TypeError, ValueError):
                fails.append('%s: the %s %% carries no data-p2pctbase / data-p2pctpre' % (_nm, _k))
                continue
            if abs(_bs - (100000.0 + _pre)) > 0.02:
                fails.append('%s: the %s %% base %s is not $100,000 + the realized before (%s)' % (_nm, _k, _bs, _pre))
    # owner 11-21 (ONE HERO GRID): the $ column and the % column each share one left edge (within 2 px), and the grid is flush with the big number
    for _nm in ('paper2', 'nt-roster', 'nt-down-cached', 'phone375'):
        _hc = (cases.get(_nm) or {}).get('heroCols')
        if not _hc:
            fails.append('%s: no hero grid (.lg-hero-grid) under the big number' % _nm)
            continue
        for _col, _what in (('v', '$'), ('p', '%'), ('l', 'label')):
            _xs = _hc.get(_col) or []
            if _xs and max(_xs) - min(_xs) > 2:
                fails.append('%s: the hero %s cells do not share a left edge (x = %s)' % (_nm, _what, _xs))
        if _hc.get('l') and _hc.get('big') is not None and abs(min(_hc['l']) - _hc['big']) > 2:
            fails.append('%s: the hero grid starts at x %s, the big number at x %s (want flush)' % (_nm, min(_hc['l']), _hc['big']))
    _rn = _pr.get('heroNum')
    if _pp.get('realized') and _rn is not None:
        _m = re.search(r'([+-]?\d+\.\d+)%', _pp['realized'].get('t') or '')
        try:
            _pre = float(_pp['realized'].get('pre') or 0)
        except ValueError:
            _pre = 0.0
        _exp = _rn / (100000.0 + _pre) * 100
        if _m and abs(float(_m.group(1)) - _exp) > (0.0006 if abs(_exp) < 0.1 else 0.006):
            fails.append('nt-roster: realized %% %s, want %.4f%% (realized $ / ($100,000 + the realized before the range))' % (_m.group(1), _exp))
    # v91.70 (owner 11-21 'put the nt8 % on the chart'): a % axis beside the $ axis whenever the hero has a base, one % tick per $ tick,
    # each = that $ / the base; no base = no % axis and the hero says '(% n/a)' with why on hover
    _pctax = re.compile(r'^(0%|[+-]\d+(\.\d{1,2})?%)$')
    for _nm in ('nt-roster', 'nt-down-cached', 'nt-down-lastacc', 'paper2', 'nt-down', 'nt-none'):
        _ax = (cases.get(_nm) or {}).get('p2pctAxis')
        if not _ax or not _ax.get('n'):
            fails.append('%s: the NT8 curve has a %% base but no %% axis ticks (data-lgpcttick)' % _nm)
            continue
        if _ax['n'] != _ax.get('usd'):
            fails.append('%s: %d %% ticks vs %d $ ticks - want one %% per $ grid line' % (_nm, _ax['n'], _ax.get('usd') or 0))
        if not all(_pctax.match(x or '') for x in _ax.get('labels') or []):
            fails.append('%s: %% tick labels %r are not like +12%% / -1.5%% / 0%%' % (_nm, _ax.get('labels')))
        if 'account + realized before' not in (_ax.get('tip') or ''):
            fails.append('%s: the %% axis hover does not state the fixed base: %r' % (_nm, _ax.get('tip')))
        _b = _ax.get('base')
        for _u, _q in zip(_ax.get('usdLabels') or [], _ax.get('labels') or []):
            try:
                _uv = float(_u.replace('$', '').replace(',', ''))
                _qv = float(_q.replace('%', ''))
            except ValueError:
                continue
            _ex = _uv / _b * 100 if _b else 0
            if abs(_qv - _ex) > max(0.6, abs(_ex) * 0.06):
                fails.append('%s: %% tick %s beside $ tick %s, want about %.2f%% of base %s' % (_nm, _q, _u, _ex, _b))
                break
    # v91.75: a fixed base never leaves the hero without a %, so '(% n/a)' is gone from every case
    for _nm in ('paper2', 'nt-roster', 'nt-down', 'nt-none', 'nt-down-cached', 'nt-down-lastacc'):
        if (cases.get(_nm) or {}).get('p2pctNone'):
            fails.append("%s: the hero still says '(%% n/a)' - the fixed base always gives a %%" % _nm)
    # owner 10-31 (live page): the open line directly under the big number, the figures under the name, the hatch hover and caption
    for nm in ('paper2', 'phone375'):
        r = cases.get(nm) or {}
        h = r.get('hero') or {}
        if not h:
            continue
        und = h.get('under')
        if und is None:
            fails.append('%s: no line directly under the big number (#p2-hero-under: the open trades, or flat)' % nm)
        else:
            if h.get('underNext') != 'p2-hero-range' or h.get('underPrev') not in ('p2-hero-value', 'p2-hero-today', None):   # owner 11-21: today, open, realized = rows of the hero grid   # CALM-DOWN item 1 (owner 11-18): open line = first tile under the big number
                fails.append('%s: the open line is not directly under the big number with the range line under it (before: %r, after: %r)' % (nm, h.get('underPrev'), h.get('underNext')))
            # owner 10-31 15:30 + redesign step 9 + LEDGER UI r2 (item 6): 'unrealized -$X · N open' only while a trade is open; the
            # net-equity rule ('in the number above') is the figure's title, not a printed clause
            if not (und.startswith('unrealized ') or und == ''):
                fails.append("%s: the line under the big number reads %r, want 'unrealized -$X · N open' or nothing (no 'flat' word)" % (nm, und))
            if und.startswith('unrealized ') and not re.search(r'\$[\d.,]+[kM]?$', und):   # the count of open trades stands on the list's OPEN group
                fails.append('%s: the open line %r does not end in its figure' % (nm, und))
        if h.get('openInRange'):
            fails.append('%s: the range line still names the open trades (they moved to the line under the big number)' % nm)
        rng = (h.get('range') or '').replace('\n', ' ')
        if h and not rng.startswith('realized '):
            fails.append("%s: the range line reads %r, want 'realized +$X · N closed trades · <range>' (owner 10-31 15:30)" % (nm, rng))
        if nm == 'paper2':
            for x in r.get('listRowInfo') or []:
                if x.get('group') != 'book' or (x.get('val') or '') in ('', '—'):
                    continue
                sub0 = x.get('sub') or ''   # the row's sub-line, then its 'more' lines, joined
                # LEDGER UI r2 step 8: the trades / win rate moved into the row's expander (its first rows read 'Trades N', 'Win rate X%')
                if not re.match(r'^Trades \d+', sub0):
                    fails.append("%s: BOOK row %s shows %r in its expander, want its trades / win rate there ('Trades N', 'Win rate X%%', 'Today ...')" % (nm, x.get('name'), sub0))
                if '\n' in (x.get('val') or '') or ' tr' in (x.get('val') or ''):
                    fails.append('%s: BOOK row %s still shows its trade count under the number (%r)' % (nm, x.get('name'), x.get('val')))
            cap = r.get('chartCap') or ''
            if 'hatched = a day with a data caveat (amber = cause open, blue = fixed)' not in cap:
                fails.append("%s: the chart caption's 'hatched =' text does not explain the caveat in one line: %r" % (nm, cap))
            bts = r.get('bandTitles') or []
            if not bts:
                fails.append('%s: no hatched caveat day on the chart ([data-lgband]) although the fixture has roll-splice / look-ahead ORB trades' % nm)
            for bt in bts:
                if not re.match(r'^\d\d-\d\d: ', bt or '') or not ('roll-splice trade' in bt or 'look-ahead ORB trade' in bt):
                    fails.append("%s: a hatched day's hover reads %r, want 'MM-DD: <the caveat in plain words>'" % (nm, bt))
                    break
    # the book rows come first and are the only switches that move the big number; the group rows are closed/open as set
    r = cases.get('paper2') or {}
    unl = [k for k in (r.get('otherRowKeys') or []) if k not in defs]
    lst = [k for k in (r.get('otherRowKeys') or []) if k in defs]
    if unl:
        fails.append('paper2: the Other / shadow group should be closed by default but drew %s' % unl)
    if lst:
        fails.append('paper2: the Forward tests & controls group is closed by default (NT8 board fix 10-09) but drew rows: %s' % lst)
    ro_ = cases.get('fwd-open') or {}
    lst_o = [k for k in (ro_.get('otherRowKeys') or []) if k in defs]
    if not lst_o:
        fails.append('fwd-open: the Forward tests & controls group drew no rows although its saved choice is open (paperFwdOpen2)')
    if any(k in book_w for k in lst_o):
        fails.append('fwd-open: a book leg is also listed under Forward tests & controls')
    r = cases.get('fwd-closed') or {}
    if r.get('otherRows'):
        fails.append('fwd-closed: the folded Forward tests & controls group still drew rows')
    r = cases.get('other-open') or {}
    if 'ORB_257' not in (r.get('otherRowKeys') or []):
        fails.append('other-open: the open Other group drew no unlisted strategy rows with switches')
    r = cases.get('other-on') or {}
    tl = list((r.get('tradeLegs') or {}).keys())
    if not any(l.startswith('ORB #257') for l in tl) or not any(l.startswith('NOISE #225') for l in tl):
        fails.append('other-on: switched-on not-counted strategies did not reach the trades table: %s' % tl)
    if 'other, not counted' not in (r.get('tradesHead') or '').lower():
        fails.append('other-on: the trades heading does not say the other rows are not counted: %r'
                     % r.get('tradesHead'))
    # LEDGER step 4 -- the shared hero and the ONE pill row. Expected figures come from the fixture, with the
    # range counted back from today in New York, a trade counted on the day it CLOSED.
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        today_ny = _dt.datetime.now(ZoneInfo('America/New_York')).date()
    except Exception:
        today_ny = (_dt.datetime.utcnow() - _dt.timedelta(hours=4)).date()

    def _close(t):
        if t.get('open') is True:
            return ''
        if t.get('close_day'):
            return t['close_day']
        x = str(t.get('exitIso') or '')[:10]
        d = _dt.date.fromisoformat(x)
        while d.weekday() >= 5:
            d += _dt.timedelta(days=1)
        return d.isoformat()

    def _cut(rng):
        if rng == 'TODAY':
            return today_ny.isoformat()
        if rng == 'YTD':
            return '%d-01-01' % today_ny.year
        n = {'1W': 7, '1M': 30, '3M': 90}.get(rng)
        return (today_ny - _dt.timedelta(days=n - 1)).isoformat() if n else ''  # 1W = 7 days counting today (W131 8, 11-16)

    def _exp_range(rng):
        c = _cut(rng)
        rows = [t for t in closed if _w(t) and (not c or _close(t) >= c)]
        return round(sum((t.get('pnl_usd') or 0) * _w(t) for t in rows)), len(rows), c
    PILLS = ['TODAY', '1W', '1M', '3M', 'YTD', 'ALL']
    for nm, rng in (('range-today', 'TODAY'), ('range-1w', '1W'), ('range-1m', '1M'), ('range-3m', '3M'),
                    ('range-ytd', 'YTD'), ('range-saved', '1M'), ('paper2', 'ALL')):
        r = cases.get(nm) or {}
        exp, n_exp, cut = _exp_range(rng)
        hn, be, li = r.get('heroNum'), r.get('boldEnd'), r.get('listed') or {}
        if hn is None or abs(hn - exp) > 1.0:
            fails.append('%s: big NET %s, expected the BOOK figure %s for %s (cutoff %r)' % (nm, hn, exp, rng, cut))
        if be is not None and hn is not None and abs(be - hn) > 1.0 and not (be is None):
            fails.append('%s: end of the bold line %s differs from the big NET %s' % (nm, be, hn))
        if li.get('net') is None or abs(li['net'] - exp) > 1.0 or li.get('tie') != '1':
            fails.append('%s: BOOK group total %s (tie %s), expected %s - the rows do not follow the range'
                         % (nm, li.get('net'), li.get('tie'), exp))
        if r.get('statTrades') != n_exp:
            fails.append('%s: the Trades stat reads %s, expected %d closed book trades in the range'
                         % (nm, r.get('statTrades'), n_exp))
        if cut:
            early = [x for x in (r.get('rowDays') or []) if x and x < cut]
            if early:
                fails.append('%s: the trade list shows trades closed before %s: %s' % (nm, cut, early[:3]))
            early = [x for x in (r.get('calDays') or []) if x < cut]
            if early:
                fails.append('%s: the calendar shows days before %s: %s' % (nm, cut, early[:3]))
        if r.get('pills') != PILLS or r.get('pillActive') != [rng]:
            fails.append('%s: the pill row reads %s with %s active, expected %s with %s'
                         % (nm, r.get('pills'), r.get('pillActive'), PILLS, rng))
        if r.get('oldTabs') or r.get('mscopeCtl'):
            fails.append('%s: an old range control is still on the board (tabs %s, Today/All switch %s)'
                         % (nm, r.get('oldTabs'), r.get('mscopeCtl')))
        h = r.get('hero') or {}
        if h.get('parts') != '111111':
            fails.append('%s: the hero is missing a shared part (main/label/big/today/range/chips = %s)' % (nm, h.get('parts')))
        if rng.lower() not in ('all',) and False:
            pass
    # the pills really change the number: a narrower range cannot be the all-time figure unless nothing differs
    allv = (cases.get('paper2') or {}).get('heroNum')
    if allv is not None and (cases.get('range-today') or {}).get('heroNum') == allv and exp_book:
        fails.append('range-today: TODAY shows the all-time figure - the pill is not driving the number')
    # the warning chips live in the status line directly under the hero numbers (LEDGER step 12; the hero chip row before it)
    r = cases.get('paper2') or {}
    if not (r.get('hero') or {}).get('warnInStatus'):
        fails.append('paper2: the warning chips are not inside the status line under the hero')

    # money colours follow the theme and carry a marker that needs no colour
    import re as _re
    for nm in ('paper2', 'other-open', 'other-on', 'range-1m'):
        r = cases.get(nm) or {}
        if r.get('moneyHex'):
            fails.append('%s: %d money cell(s) still use a fixed green / red hex instead of the theme colours' % (nm, r['moneyHex']))
        bad = [x for x in (r.get('moneyMarks') or []) if x and not _re.match(r'^[\u25b2\u25bc] [+-]\$', x) and x != '\u2014']
        if bad:
            fails.append('%s: money cells without an arrow and a sign: %s' % (nm, bad[:3]))
        bad = [x for x in (r.get('listMarks') or []) if x and not _re.match(r'^(?:[\u25b2\u25bc] )?([+-]\$|\$0)', x) and x != '\u2014']   # a row in a closed group reads with its hidden arrow
        if bad:
            fails.append('%s: strategy list money without a sign: %s' % (nm, bad[:3]))
        bad = [x for x in (r.get('listShort') or []) if not _re.match(r'^[+-]?\$[0-9.]+[kM]$', x[0]) or not _re.match(r'^[+-]?\$[0-9,]+\.[0-9]{2}$', x[2] or '')]
        if bad:
            fails.append('%s: a shortened amount without its full amount on hover: %s' % (nm, bad[:3]))
        bad = [x for x in (r.get('calMarks') or []) if not _re.match(r'^[+-]\$', x)]
        if bad:
            fails.append('%s: calendar money without a sign: %s' % (nm, bad[:3]))
        bad = [x for x in (r.get('grpMarks') or []) if not _re.search(r'[\u25b2\u25bc] ([+-]\$|\$0\.00)', x)]   # board 145-D: a zero carries no sign
        if bad:
            fails.append('%s: group totals without an arrow and a sign: %s' % (nm, bad[:3]))
    # Max drawdown prints POSITIVE, the way REAL prints it ($1,234.56, no minus sign)
    for nm in ('paper2', 'range-1m', 'range-1w', 'other-on'):
        v = (cases.get(nm) or {}).get('maxDD')
        if v is not None and v.strip() == '--' and not (cases.get(nm) or {}).get('statTrades'):
            continue   # the shared strip prints -- when the range holds no counted trade (there is no drawdown to read)
        if v is None or not _re.match(r'^\$[0-9,]+(\.[0-9]{2})?$', v.strip()):
            fails.append('%s: Max drawdown reads %r, expected a positive dollar figure like REAL' % (nm, v))
    if not ((cases.get('paper2') or {}).get('listMarks')):
        fails.append('paper2: the colour check found no money cells to read')

    # LEDGER step 5 -- the shared chart: drawn, the last point is the big number, scrub writes the hero and restores it
    # owner 11-21: every case that drew the daily chart - it fills its card, its readout sits above the plot and clears on leave, titles clear the ticks
    for nm, r in sorted(cases.items()):
        judge_daily(nm + ' DAILY', ((r or {}).get('daily') or {}).get('chk'), fails)
    for nm in ('paper2', 'other-open', 'other-on', 'legs-off-p2', 'range-3m', 'range-ytd', 'range-1m', 'range-saved', 'daily-on'):
        r = cases.get(nm) or {}
        if nm == 'daily-on':
            # v91.91 ONE CHART (owner GO 11-22): by default the shared chart carries the day bars and the total line, no strategy lines,
            # no day-net tick, no CURVE | DAILY switch; the two toggles read DAILY BARS on, STRATEGY LINES off
            dl = r.get('daily') or {}
            if dl.get('none') or not dl:
                fails.append('daily-on: DAILY BARS is the default but the chart in #p2-chart has no day bars (%r) - %s of the chart points carry a date'
                             % (dl, dl.get('dated')))
            else:
                for key, lo, what in (('bars', 1, 'day bars'), ('line', 1, 'running-total line'), ('ticks', 2, '$ labels'), ('xl', 2, 'date labels')):
                    if (dl.get(key) or 0) < lo:
                        fails.append('daily-on: the chart has %s %s, expected at least %d (chart points %s, dated %s)' % (dl.get(key), what, lo, dl.get('pts'), dl.get('dated')))
                if (dl.get('h') or 0) < 200:
                    fails.append('daily-on: the chart is %spx tall, expected at least 200 on a laptop (chart points %s, dated %s)' % (dl.get('h'), dl.get('pts'), dl.get('dated')))
                if dl.get('sw') != 2 or dl.get('swOn') != ['bars'] or dl.get('curveSwitch'):
                    fails.append('daily-on: the chart toggles read %s buttons, on %r (CURVE switch %s), expected DAILY BARS on and STRATEGY LINES off, no CURVE switch'
                                 % (dl.get('sw'), dl.get('swOn'), dl.get('curveSwitch')))
                if dl.get('netTicks') or dl.get('faint'):
                    fails.append('daily-on: by default the chart draws %s day-net ticks and %s strategy lines, want none of either' % (dl.get('netTicks'), dl.get('faint')))
            continue
        c, hn = r.get('chart'), r.get('heroNum')
        # a range with no closed book trade in the fixture (its last one closed 2026-09-21) says so instead of drawing an empty chart
        rng_ = {'range-3m': '3M', 'range-ytd': 'YTD', 'range-1m': '1M', 'range-saved': '1M'}.get(nm)
        if rng_ and not _exp_range(rng_)[1]:
            if c or r.get('chartEmpty') != 'NO CLOSED TRADES IN THIS RANGE':
                fails.append("%s: no book trade closed in this range, the chart card must say 'NO CLOSED TRADES IN THIS RANGE' (chart %r, text %r)" % (nm, bool(c), r.get('chartEmpty')))
            continue
        if not c or r.get('chartEmpty'):
            fails.append('%s: the shared equity chart did not draw' % nm)
            continue
        if c.get('last') is None or hn is None or abs(c['last'] - hn) > 1.0:
            fails.append('%s: the last chart point %s is not the big number %s' % (nm, c.get('last'), hn))
        if (c.get('h') or 0) < 200:
            fails.append('%s: the chart is %spx tall, expected at least 200 on a laptop' % (nm, c.get('h')))
    r = cases.get('paper2') or {}
    c = r.get('chart') or {}
    if (c.get('dates') or 0) < 2 or (c.get('ticks') or 0) < 2:
        fails.append('paper2: the chart shows %s dates and %s price labels, expected at least 2 of each'
                     % (c.get('dates'), c.get('ticks')))
    if c.get('legend') != len(book_w) or (c.get('faint') or 0) < 1:
        fails.append('paper2: the chart legend has %s switches and %s faint lines, expected one per shown book leg (%d)'
                     % (c.get('legend'), c.get('faint'), len(book_w)))
    # owner 11-25 (board 183): every line on the paper ledgers is a solid colour, no dots or dashes - and the caption says what is drawn
    if not c.get('dashes') or any(x != 'none' for x in c['dashes']):
        fails.append('paper2: the strategy lines are not solid (%r)' % (c.get('dashes'),))
    elif re.search(r'dotted|dashed', r.get('chartCap') or ''):
        fails.append("paper2: the caption in the ALL pill's hover calls the strategy lines dotted, the chart draws them solid: %r" % (r.get('chartCap'),))
    sc = r.get('scrub') or {}
    if sc.get('err') or not sc:
        fails.append('paper2: the scrub probe failed: %s' % sc.get('err'))
    else:
        if not sc.get('mBack') or not sc.get('tBack'):
            fails.append('paper2: the hero was not restored after a scrub (mouse %s, finger %s)' % (sc.get('mBack'), sc.get('tBack')))
        if sc.get('m1') == sc.get('b0') or 'that day' not in (sc.get('m1r') or ''):
            fails.append('paper2: a mouse hover did not write the hero (%r, line %r)' % (sc.get('m1'), sc.get('m1r')))
        # owner 11-30 (change log 93.32): the chart's own readout strip says the day, the same total as the hero and every strategy line, and clears on leave
        mt, m1f = sc.get('m1t') or '', (sc.get('m1') or '?').split(' ')[0]
        if ('total %s' % m1f) not in mt or not 1 <= (sc.get('m1n') or 0) <= len(book_w) or not re.match(r'^[A-Z][a-z]{2} \d{1,2}, \d{4}', mt) or not sc.get('tipGone'):
            fails.append('paper2: the hover readout in the chart must name the day, the total %s and the strategies that are not at $0 (1 to %d lines), and clear on leave (%r, %r lines, cleared %r)'
                         % (m1f, len(book_w), mt, sc.get('m1n'), sc.get('tipGone')))
        if sc.get('hro') != '':
            fails.append('paper2: a hover leaves the hero held at a fixed size (%r)' % (sc.get('hro'),))
        if not str(sc.get('t1') or '').startswith('$0.00') or sc.get('t2') == sc.get('b0'):  # v91.75: the scrub now carries its % too
            fails.append('paper2: a finger drag did not write the hero (start %r, later %r, big number %r)'
                         % (sc.get('t1'), sc.get('t2'), sc.get('b0')))

    # ------------------------------------------------------------------------------------------------------------
    # LEDGER steps 6, 7 and 10 -- recomputed from the fixture: the counted trades are the book legs at their weights,
    # closed, with a close day in the range, walked in the order they closed (close day, then exit time)
    import math as _math

    def _rows_for(rng, exclude=()):
        c = _cut(rng)
        rows = [t for t in closed if _w(t) and t.get('leg') not in exclude and (not c or _close(t) >= c)]
        rows.sort(key=lambda t: (_close(t), t.get('exitTime') or t.get('entryTime') or 0))
        return rows

    def _stats_of(rows):
        if not rows:
            return None
        net = peak = cur = dd = gw = gl = 0.0
        wins = losses = 0
        by_day = {}
        for t in rows:
            v = (t.get('pnl_usd') or 0) * _w(t)
            net += v
            cur += v
            peak = max(peak, cur)
            dd = max(dd, peak - cur)
            if v > 0:
                wins += 1
                gw += v
            elif v < 0:
                losses += 1
                gl -= v
            by_day[_close(t)] = by_day.get(_close(t), 0.0) + v
        dv = list(by_day.values())
        return {'n': len(rows), 'wins': wins, 'losses': losses, 'net': net, 'gw': gw, 'gl': gl, 'dd': dd,
                'wr': (wins / float(wins + losses)) if (wins + losses) else None,
                'pf': None if (not gw and not gl) else (gw / gl if gl > 0 else float('inf')),
                'avg': net / len(rows), 'avgw': (gw / wins) if wins else None, 'avgl': (gl / losses) if losses else None,
                'best': max(dv), 'worst': min(dv), 'green': sum(1 for v in dv if v > 0), 'days': len(dv)}

    def _tiles_of(e):
        # LEDGER redesign step 10 (owner 2026-11-01): NET P&L first, the trade count folded into its sub-line, TRADES gone
        if e is None:
            return {'net': '--', 'winrate': '--', 'pf': '--', 'maxdd': '--'}
        pf = '--' if e['pf'] is None else ('no losses' if e['pf'] == float('inf') else '%.2f' % e['pf'])
        wr = '--' if e['wr'] is None else '%d%%' % int(_math.floor(e['wr'] * 100 + 0.5))
        return {'net': _el_money(e['net'], signed=True), 'winrate': wr, 'pf': pf, 'maxdd': _el_money(e['dd'])}

    def _money_in(txt):
        return el_money_val(txt)   # board 145-D: the elMoney forms

    def _sum_net(rows):
        return sum((t.get('pnl_usd') or 0) * _w(t) for t in rows)

    # -- STEP 6: the four shared tiles, equal to the recomputation, drawdown positive; the old ten-cell grid is gone
    STAT_CASES = {'paper2': ('ALL', ()), 'other-open': ('ALL', ()), 'other-on': ('ALL', ()), 'fwd-closed': ('ALL', ()),
                  'warn-stale-bridge': ('ALL', ()), 'book-fallback': ('ALL', ()), 'stats-open': ('ALL', ()),
                  'cal-closed': ('ALL', ()), 'cal-aug': ('ALL', ()), 'retired-open': ('ALL', ()), 'phone375': ('ALL', ()),
                  'legs-off-p2': ('ALL', ('ORB',)), 'range-today': ('TODAY', ()), 'range-1w': ('1W', ()),
                  'range-1m': ('1M', ()), 'range-3m': ('3M', ()), 'range-ytd': ('YTD', ()), 'range-saved': ('1M', ())}
    for nm, (rng, excl) in STAT_CASES.items():
        r = cases.get(nm) or {}
        exp = _stats_of(_rows_for(rng, excl))
        want = _tiles_of(exp)
        tiles = r.get('statTiles') or []
        if [x.get('k') for x in tiles] != ['net', 'winrate', 'pf', 'maxdd']:
            fails.append('%s: the stats strip reads %s, expected the four tiles net P&L, win rate, profit factor, '
                         'max drawdown in that order (redesign step 10)' % (nm, [x.get('k') for x in tiles]))
            continue
        got = dict((x['k'], x['v']) for x in tiles)
        for k in ('net', 'winrate', 'pf'):
            if got[k] != want[k]:
                fails.append('%s: the %s tile reads %r, the fixture says %r' % (nm, k, got[k], want[k]))
        dd = got['maxdd'] or ''
        if exp is None:
            if dd != '--':
                fails.append('%s: max drawdown reads %r for a range with no counted trade (expected --)' % (nm, dd))
        elif not _re.match(r'^\$[0-9,]+(\.[0-9]{2}|\.[0-9]k|\.[0-9]{2}M)?$', dd) or not el_close(_money_in(dd), exp['dd']):
            fails.append('%s: max drawdown reads %r, expected the POSITIVE amount %s from the fixture' % (nm, dd, want['maxdd']))
        if r.get('oldStatCells'):
            fails.append('%s: the old ten-cell stats grid is still on the board' % nm)
        if exp is not None:
            sub = dict((x['k'], x.get('sub') or '') for x in tiles)
            # v91.72 (owner 11-21 'no ellipsis'): the paper tiles' short sub-lines ('64W 122L', '186 tr \u00b7 58 d'); the long words are the tile hover
            if not sub['winrate'].startswith('%dW %dL' % (exp['wins'], exp['losses'])):
                fails.append('%s: the win rate tile says %r, expected %dW %dL' % (nm, sub['winrate'], exp['wins'], exp['losses']))
            want_sub = '%d tr \u00b7 %d d' % (exp['n'], exp['days'])
            if sub['net'] != want_sub:
                fails.append('%s: the Net P&L tile sub-line says %r, expected %r (the trade count folded in, redesign step 10)'
                             % (nm, sub['net'], want_sub))
            if 'maxdd' in sub and sub['maxdd']:
                fails.append('%s: the Max drawdown tile still carries the sub-line %r - the label says drawdown (redesign step 4)' % (nm, sub['maxdd']))

    I = (cases.get('paper2') or {}).get('int') or {}
    if I.get('err') or not I:
        fails.append('paper2: the in-page interaction probe did not run: %s' % (I.get('err') or 'no readout'))
        I = {}
    exp_all = _stats_of(_rows_for('ALL'))
    mo = I.get('more') or {}
    if mo.get('start') != 'false' or mo.get('open') != 'true':
        fails.append('paper2: More stats should start closed and open on a tap (start %r, after the tap %r)' % (mo.get('start'), mo.get('open')))
    if mo.get('groups') != ['Returns', 'Risk', 'Mix', 'Strategy vs control', 'Time of day']:   # LEDGER UI r2 step 15: the entry-time strip
        fails.append('paper2: More stats opened with groups %r, not Returns, Risk, Mix, Strategy vs control, Time of day' % mo.get('groups'))
    if mo.get('stored') != '1' or mo.get('closed') != 'false' or mo.get('storedClosed') != '0':
        fails.append('paper2: the More stats choice is not remembered per browser (stored %r / %r, aria %r)'
                     % (mo.get('stored'), mo.get('storedClosed'), mo.get('closed')))
    rowsd = dict((a, b) for a, b in (mo.get('rows') or []))
    if exp_all:
        # every value the old ten-cell grid showed lives in the fold now
        for label, want_v in (('Net P&L', exp_all['net']), ('Avg trade (EV)', exp_all['avg']), ('Average win', exp_all['avgw']),
                              ('Average loss', exp_all['avgl']), ('Best day', exp_all['best']), ('Worst day', exp_all['worst']),
                              ('Max drawdown', exp_all['dd'])):
            got_v = _money_in(rowsd.get(label))
            if not el_close(got_v, want_v):
                fails.append('paper2: More stats %r reads %r, the fixture says %.2f' % (label, rowsd.get(label), want_v))
        # the shared row reads "2 of 4 · 50%" since LEDGER shared parts round 1 (JS Math.round: halves go up)
        want_gd = '%d of %d' % (exp_all['green'], exp_all['days']) + (
            ' · %d%%' % int(exp_all['green'] * 100.0 / exp_all['days'] + 0.5) if exp_all['days'] else '')
        if rowsd.get('Green days') != want_gd:
            fails.append('paper2: More stats Green days reads %r, expected %r' % (rowsd.get('Green days'), want_gd))
    vs_txt = mo.get('vsTxt') or ''
    if (mo.get('vsRows') or 0) < 3 or ' vs ' not in vs_txt or 'backfilled' not in vs_txt or not mo.get('vsCrown'):
        fails.append('paper2: "Strategy vs control" should list each traded strategy with its matched control, the dollar gap, the '
                     'crowns and the forward / backfilled split (rows %s, crown %s)' % (mo.get('vsRows'), mo.get('vsCrown')))
    if not mo.get('vsSubs') or not any('gate ' in s and 'refused' in s for s in mo.get('vsSubs')):
        fails.append('paper2: "Strategy vs control" lost the gate line of the gated strategies (%r)' % (mo.get('vsSubs') or [])[:2])
    if (cases.get('stats-open') or {}).get('moreFold') != 'true':
        fails.append('stats-open: a stored open More stats fold did not open on load')

    # -- STEP 7: the calendar. Month totals and counts equal the fixture; a day tap selects the rows that CLOSED that day
    allrows = _rows_for('ALL')
    months = sorted(set(_close(t)[:7] for t in allrows))

    def _month_info(mo_, rows=None):
        rows = [t for t in (allrows if rows is None else rows) if _close(t)[:7] == mo_]
        cav = set(_close(t) for t in rows if t.get('leg') == 'ORB' or t.get('roll_artifact')
                  or 'lookahead-engine' in (t.get('flags') or []))
        # owner 11-21: a day is BLUE when every cause on it is fixed in docs/caveat_fixes.json (roll_splice / orb_lookahead)
        kinds = {}
        for t in rows:
            if t.get('roll_artifact'):
                kinds.setdefault(_close(t), set()).add('roll_splice')
            if t.get('leg') == 'ORB' or 'lookahead-engine' in (t.get('flags') or []):
                kinds.setdefault(_close(t), set()).add('orb_lookahead')
        cfx = fixture.get('cavFixes') or []
        fixed = [d for d, ks in kinds.items() if ks and all(_caveat_fixed('p2', k, d, cfx) for k in ks)]
        return {'n': len(rows), 'net': _sum_net(rows), 'days': sorted(set(_close(t) for t in rows)), 'cav': len(cav), 'cavFix': len(fixed)}

    def _cal_sum(txt):
        m = _re.search(r'(\d+) trades?', txt or '')
        return _money_in(txt), (int(m.group(1)) if m else 0)

    def _cal_ok(tag, cal, mo_, rows=None):
        if not cal:
            fails.append('%s: the calendar is missing' % tag)
            return
        e = _month_info(mo_, rows)
        if cal.get('month') != mo_:
            fails.append('%s: the calendar shows %r, expected %s' % (tag, cal.get('month'), mo_))
            return
        net_g, n_g = _cal_sum(cal.get('sum'))
        if not el_close(net_g, e['net']) or n_g != e['n']:
            fails.append('%s: the month header reads %r, the fixture says %+.2f over %d trade(s)' % (tag, cal.get('sum'), e['net'], e['n']))
        if sorted(cal.get('days') or []) != e['days'] or sum(cal.get('dayN') or []) != e['n']:
            fails.append('%s: the calendar days %s (%s trades) are not the fixture days %s (%d trades)'
                         % (tag, cal.get('days'), sum(cal.get('dayN') or []), e['days'], e['n']))
        if (cal.get('cells') or 0) % 8 or not cal.get('cells'):
            fails.append('%s: the calendar grid has %s cells (rows of 7 days + a WEEK cell expected)' % (tag, cal.get('cells')))
        if cal.get('cav') != e['cav']:
            fails.append('%s: %s caveat day(s) hatched, expected %d (days with a roll-splice or ORB look-ahead trade)' % (tag, cal.get('cav'), e['cav']))
        if cal.get('cavFix') != e['cavFix']:
            fails.append('%s: %s caveat day(s) hatched BLUE (cause fixed), docs/caveat_fixes.json says %d' % (tag, cal.get('cavFix'), e['cavFix']))

    def _tap_ok(tag, tap):
        if not tap or not tap.get('sel') or tap.get('sel') != tap.get('forDay') or tap.get('sel') != tap.get('cellN') \
                or set(tap.get('selDays') or []) != set([tap.get('day')]):
            fails.append('%s: tapping a calendar day selected %r - expected exactly the %s row(s) that closed on %s' % (tag, tap, (tap or {}).get('cellN'), (tap or {}).get('day')))

    if len(months) < 2:
        fails.append('the fixture should span two months for the calendar probe (got %s)' % months)
    else:
        _cal_ok('paper2 calendar', I.get('cal0'), months[-1])
        _tap_ok('paper2 calendar (newest month)', I.get('tap0'))
        _cal_ok('paper2 calendar (earlier month)', I.get('calPrev'), months[-2])
        _tap_ok('paper2 calendar (earlier month)', I.get('tap1'))
        _cal_ok('paper2 calendar (back to the newest month)', I.get('calBack'), months[-1])
        cp = I.get('calPrev') or {}
        if not cp.get('prevDis') or cp.get('nextDis'):
            fails.append('paper2: the month arrows should stop at the first month with trades (earlier disabled %r, later disabled %r)'
                         % (cp.get('prevDis'), cp.get('nextDis')))
        if I.get('calStored') != months[-2]:
            fails.append('paper2: the calendar month is not remembered per browser (stored %r, expected %s)' % (I.get('calStored'), months[-2]))
        _cal_ok('cal-aug (a remembered month)', (cases.get('cal-aug') or {}).get('cal'), months[-2])
    cf = I.get('calFold') or {}
    # owner 11-18: from 1100 px the calendar is always open with no fold row - the fold checks apply only where the fold is drawn
    _bare = (cases.get('paper2') or {}).get('calFold') is None
    if not _bare and ((cases.get('paper2') or {}).get('calFold') != 'true' or cf.get('closed') != 'false' or not cf.get('hidden') \
            or cf.get('stored') != '0' or cf.get('reopen') != 'true'):
        fails.append('paper2: the calendar fold should start open on a laptop, close (panel hidden, choice stored) and reopen: %r' % cf)
    r = cases.get('cal-closed') or {}
    if r.get('calFold') is not None and (r.get('calFold') != 'false' or r.get('calPanelHidden') is not True):
        fails.append('cal-closed: a stored closed calendar fold opened anyway (aria %r, panel hidden %r)' % (r.get('calFold'), r.get('calPanelHidden')))
    # the caveat hatch exists on a day with an ORB look-ahead trade (the same mark the trade rows carry)
    if not (I.get('calPrev') or {}).get('cav'):
        fails.append('paper2: no calendar day is hatched amber although ORB look-ahead engine trades closed in the range')

    # -- STEP 10: the shared strategy list - groups in order, the BOOK total is the big number, one switch moves everything
    r = cases.get('paper2') or {}
    gs = r.get('groups') or []
    # owner 11-23: the book panel ('bka') and, when the table has ML shadow books, ONE SHADOW group sit between BOOK and the More fold
    gs = [g for g in gs if g.get('key') not in ('bka', 'shadow')]
    if [g.get('key') for g in gs] != ['book', 'fwd', 'other', 'retired']:
        fails.append('paper2: the strategy list groups read %s, expected BOOK, (SHADOW, Books,) Forward tests & controls, Other, Retired'
                     % [g.get('key') for g in gs])
    else:
        byk = dict((g['key'], g) for g in gs)
        want_titles = {'book': 'BOOK #463', 'fwd': 'Forward tests & controls', 'other': 'Other - not counted', 'retired': 'Retired'}
        for k, ttl in want_titles.items():
            if not (byk[k].get('txt') or '').startswith(ttl):
                fails.append('paper2: the %s group is titled %r, expected %r' % (k, byk[k].get('txt'), ttl))
        if byk['book'].get('fold') or byk['book'].get('rows') != len(book_w):
            fails.append('paper2: the BOOK group should be open with one row per book leg (%d), got %s' % (len(book_w), byk['book']))
        if not byk['fwd'].get('fold') or byk['fwd'].get('open') != 'false' or byk['fwd'].get('rows'):
            fails.append('paper2: the Forward tests & controls group should be a fold, CLOSED by default, drawing no rows: %s' % byk['fwd'])
        for k in ('other', 'retired'):
            if not byk[k].get('fold') or byk[k].get('open') != 'false' or byk[k].get('rows'):
                fails.append('paper2: the %s group should be a fold, closed by default, drawing no rows: %s' % (k, byk[k]))
        retired_defs = sorted(k for k, d in defs.items() if d['archived'])
        ret_legs = ((cases.get('paper2') or {}).get('retHd') or {}).get('legs')
        if not retired_defs or ret_legs != len(retired_defs):
            fails.append('paper2: the Retired group counts %s strategies, the source declares %d archived' % (ret_legs, len(retired_defs)))
    # Forward tests & controls opens on a click on its header: its rows are drawn and the choice is saved (paperFwdOpen2); a second click folds it again
    f1_, f2_ = I.get('fwd1') or {}, I.get('fwd2') or {}
    if f1_.get('open') != 'true' or not f1_.get('rows') or I.get('fwdPref1') is not True:
        fails.append('paper2: a click on the Forward tests & controls header did not open it, draw its rows and save the choice (paperFwdOpen2): %r, saved %r'
                     % (f1_, I.get('fwdPref1')))
    if f2_.get('open') != 'false' or f2_.get('rows') or I.get('fwdPref2') is not False:
        fails.append('paper2: a second click on the Forward tests & controls header did not fold it again and save the choice: %r, saved %r' % (f2_, I.get('fwdPref2')))
    rr = cases.get('retired-open') or {}
    rk = [x['key'] for x in (rr.get('listRowInfo') or []) if x.get('group') == 'retired']
    if sorted(rk) != sorted(k for k, d in defs.items() if d['archived']):
        fails.append('retired-open: the open Retired group lists %s, expected the archived strategies %s'
                     % (rk, sorted(k for k, d in defs.items() if d['archived'])))
    for nm in ('paper2', 'other-open', 'retired-open', 'legs-off-p2', 'phone375'):
        for row in (cases.get(nm) or {}).get('listRowInfo') or []:
            nm_txt = (row.get('name') or '').replace('\U0001F451', '').strip()
            if not _re.search(r'^[A-Z][A-Za-z-]*( [A-Z][A-Za-z-]*)* #\d+', nm_txt):
                fails.append('%s: the row %r is not named family + run number (%r)' % (nm, row.get('key'), nm_txt))
            # board 258 (owner 12-08): ONE config id on every screen - the number in the row is the one the trades, the chart lines and the trade panel print
            elif row.get('key') in defs and _cfg_no(nm_txt) != _cfg_no(defs[row['key']]['label']):
                fails.append('%s: the strategy list row reads %s, the trades and the chart name the same strategy %s - one strategy, two numbers (board 258: one stored config id)'
                             % (nm, _cfg_no(nm_txt), _cfg_no(defs[row['key']]['label'])))
            if not row.get('dot'):
                fails.append('%s: the row %r has no live-state dot' % (nm, row.get('key')))
            if row.get('sw') not in ('true', 'false'):
                fails.append('%s: the row %r has no switch' % (nm, row.get('key')))
            if row.get('group') == 'book' and (row.get('sw') == 'false') != bool(row.get('off')):
                fails.append('%s: the BOOK row %r is faded %r with its switch %r' % (nm, row.get('key'), row.get('off'), row.get('sw')))
    r = cases.get('other-open') or {}
    if not any(x.get('name', '').startswith('ORB #257') for x in (r.get('listRowInfo') or [])):
        fails.append('other-open: the unlisted ORB 257 strategy is not named the family-name way (ORB #257): %s'
                     % [x.get('name') for x in (r.get('listRowInfo') or []) if x.get('group') == 'other'])
    r = cases.get('legs-off-p2') or {}
    offs = sorted(x['key'] for x in (r.get('listRowInfo') or []) if x.get('group') == 'book' and x.get('sw') == 'false')
    if offs != ['ORB']:
        fails.append('legs-off-p2: the switched-off BOOK legs read %s, expected [ORB]' % offs)
    # LEDGER step 12: the strategy list is the frame's right-hand panel, level with the top block and scrolling inside it - no longer sticky
    _ss = (cases.get('paper2') or {}).get('sideSticky')
    if not _ss or 'sticky' in _ss or 'fixed' in _ss:
        fails.append('paper2: the strategy list panel is sticky or missing on a laptop (%r) - since LEDGER step 12 it sits level with the top block' % _ss)
    # one flip, everything moves: hero, chart end, tiles, BOOK total, calendar, list and trade list (recomputed, then restored)
    f0, f1, f2 = I.get('flip0') or {}, I.get('flip1') or {}, I.get('flip2') or {}
    orb = [t for t in allrows if t.get('leg') == 'ORB']
    orb_net = _sum_net(orb)
    if not f0 or not f1 or not f2 or not orb or abs(orb_net) < 0.01:
        fails.append('paper2: the switch probe did not run (the fixture needs ORB trades with money in the range)')
    else:
        e1 = _stats_of(_rows_for('ALL', ('ORB',)))
        if abs(f1['hero'] - (f0['hero'] - orb_net)) > el_tol(f0['hero'], 2):
            fails.append('paper2: switching ORB off moved the big number %.2f to %.2f, expected %.2f' % (f0['hero'], f1['hero'], f0['hero'] - orb_net))
        if abs((f1.get('chartLast') or 0) - f1['hero']) > el_tol(f1['hero']) or abs((f1.get('bookNet') or 0) - f1['hero']) > el_tol(f1['hero']):
            fails.append('paper2: after the flip the chart end %s / BOOK group total %s are not the big number %s' % (f1.get('chartLast'), f1.get('bookNet'), f1['hero']))
        if f1.get('tiles') != _tiles_of(e1):
            fails.append('paper2: after the flip the tiles read %s, the fixture says %s' % (f1.get('tiles'), _tiles_of(e1)))
        if f1.get('bookN') != f0.get('bookN') - len(orb) or f1.get('tradeRows') != f0.get('tradeRows') - len(orb):
            fails.append('paper2: after the flip the list counts %s trades and the trade list %s rows, expected %d and %d fewer by %d'
                         % (f1.get('bookN'), f1.get('tradeRows'), f0.get('bookN') - len(orb), f0.get('tradeRows') - len(orb), len(orb)))
        mo_ = months[-2] if len(months) > 1 else None
        if mo_ and f0.get('cal', {}).get('month') == mo_:
            _cal_ok('paper2 calendar before the flip', f0.get('cal'), mo_)
            _cal_ok('paper2 calendar after the flip', f1.get('cal'), mo_, _rows_for('ALL', ('ORB',)))
        if 'ORB=true' not in (f0.get('sw') or '') or 'ORB=false' not in (f1.get('sw') or ''):
            fails.append('paper2: the ORB switch did not change state (%r then %r)' % ('ORB=true' in (f0.get('sw') or ''), 'ORB=false' in (f1.get('sw') or '')))
        for k in ('hero', 'chartLast', 'tiles', 'tradeRows', 'sw', 'bookN'):
            if f2.get(k) != f0.get(k) and not (isinstance(f0.get(k), float) and abs(f2.get(k) - f0.get(k)) < 0.01):
                fails.append('paper2: flipping ORB back did not restore %s (%r then %r)' % (k, f0.get(k), f2.get(k)))
        rt = I.get('rowTap') or {}
        # v91.72: a row tap opens the row's detail (the chevron is gone from the one-line row) and never flips the switch
        if abs((rt.get('hero') or 0) - f0['hero']) > 0.01 or 'ORB=true' not in (rt.get('sw') or '') or rt.get('rowOpen') != 'true':
            fails.append('paper2: tapping the ORB row should open its detail and leave the switch alone (big number %s, expected %s; row open %r)' % (rt.get('hero'), f0['hero'], rt.get('rowOpen')))
        # a strategy outside the book: its switch lists its trades and never moves a counted figure
        o1, o2 = I.get('oth1') or {}, I.get('oth2') or {}
        nh = [t for t in fixture['trades'] if t.get('leg') == 'NOISE_H' and t.get('open') is not True]
        if not o1 or not nh:
            fails.append('paper2: the not-counted switch probe did not run')
        else:
            same = ('hero', 'chartLast', 'tiles', 'bookNet', 'bookN')
            if any(o1.get(k) != f0.get(k) for k in same):
                fails.append('paper2: a not-counted strategy switch moved a counted figure: %s' % [(k, f0.get(k), o1.get(k)) for k in same if o1.get(k) != f0.get(k)])
            if o1.get('tradeRows') != f0.get('tradeRows') + len(nh) or 'NOISE_H=true' not in (o1.get('sw') or ''):
                fails.append('paper2: switching NOISE #225 tree HYBRID on listed %s trade rows, expected %d more than %s'
                             % (o1.get('tradeRows'), len(nh), f0.get('tradeRows')))
            if o2.get('tradeRows') != f0.get('tradeRows') or 'NOISE_H=false' not in (o2.get('sw') or ''):
                fails.append('paper2: switching the not-counted strategy off again did not restore the trade list')

    # -- PHONE 375 x 812: trade list within one screen, the list below it, one line a row, folds closed, no sideways scroll
    r = cases.get('phone375') or {}
    g = r.get('geo') or {}
    if g.get('vw') != 375:
        fails.append('phone375: the phone frame is %s px wide, not 375' % g.get('vw'))
    if (g.get('scrollW') or 0) > (g.get('clientW') or 0) + 1:
        fails.append('phone375: the page scrolls sideways (scrollWidth %s > clientWidth %s)' % (g.get('scrollW'), g.get('clientW')))
    if not g.get('tradesTop') or g.get('boardTop') is None:
        fails.append('phone375: could not locate the trade list or the board top (%s)' % g)
    else:
        dist = g['tradesTop'] - g['boardTop']
        # the first screen of a phone board is the headline, the status line and the tiles - by design, the owner scrolls for the rest.
        # The limit is one screen PLUS what redesign step 11's 40 px tap targets cost above the list (PHONE_TAP_TARGET_EXTRA).
        if dist > (g.get('vh') or 0) + PHONE_TAP_TARGET_EXTRA:
            fails.append('phone375: the trade list starts %d px below the board top, more than one screen plus the tap-target allowance '
                         '(%s + %d px) - LEDGER mistake #12' % (dist, g.get('vh'), PHONE_TAP_TARGET_EXTRA))
        # LEDGER step 11 turned the phone order round: the More stats and calendar folds and the strategy list fold (one line) now come BEFORE the trade list,
        # in the fixed page order (the full order is judged for every case further down); the strategy rows are measured with the list fold open
        if not g.get('listTop') or g['listTop'] >= g['tradesTop']:
            fails.append('phone375: the strategy list fold (top %s) is not above the trade list (top %s) - the fixed page order' % (g.get('listTop'), g['tradesTop']))
        for key in ('moreTop', 'calTop'):
            if not g.get(key) or g[key] >= g['tradesTop']:
                fails.append('phone375: the %s fold sits below the trade list on a phone (%s >= %s) - the fixed page order' % (key[:-3], g.get(key), g['tradesTop']))
    rh = [x.get('h') or 0 for x in ((cases.get('phone375-list-open') or {}).get('listRowInfo') or [])]
    if not rh or max(rh) > 44:   # v91.72 (owner 11-21): ONE row per strategy - dot, name, $, switch - at every width
        fails.append('phone375: strategy rows are up to %s px tall - one row expected (44 or less)' % (max(rh) if rh else None))
    rl = [(x.get('key'), x.get('h') or 0) for x in ((cases.get('paper2') or {}).get('listRowInfo') or []) if x.get('group') == 'book']
    if not rl or max(h for _, h in rl) > 44:
        fails.append('paper2: strategy cards are not single rows at laptop width (%r) - dot, short name, $ and switch on one row, under 44 px' % (rl,))
    tt = [x.get('top') for x in (r.get('statTiles') or [])]
    if len(tt) != 4 or not (tt[0] == tt[1] and tt[2] == tt[3] and tt[2] > tt[0]):
        fails.append('phone375: the four stat tiles should sit two by two (tops %s)' % tt)
    if r.get('calFold') != 'false' or r.get('moreFold') != 'false':
        fails.append('phone375: the calendar / More stats folds should start closed on a phone (%r / %r)' % (r.get('calFold'), r.get('moreFold')))
    c = r.get('chart') or {}
    if (c.get('h') or 0) < 150:
        fails.append('phone375: the chart is %s px tall on a phone, expected at least 150' % c.get('h'))
    if r.get('pills') != ['TODAY', '1W', '1M', '3M', 'YTD', 'ALL']:
        fails.append('phone375: the pill row reads %s' % r.get('pills'))

    # -- ?oldboards=1 no longer changes anything: the flag page draws the NEW board - the shared tiles, the shared strategy list with the same
    #    book rows as the plain page, the one shared trade list frame and no trade panel until a row is clicked
    r = cases.get('flag-paper2') or {}
    if len(r.get('statTiles') or []) != 4 or not r.get('groups') or r.get('oldStatCells'):
        fails.append('flag-paper2: ?oldboards=1 must draw the shared stat tiles and the shared strategy list (tiles %s, groups %s, old cells %s)'
                     % (len(r.get('statTiles') or []), len(r.get('groups') or []), r.get('oldStatCells')))
    if not r.get('bookRowKeys') or sorted(r.get('bookRowKeys') or []) != sorted((cases.get('paper2') or {}).get('bookRowKeys') or []):
        fails.append('flag-paper2: the strategy list behind ?oldboards=1 lists %s, the plain page lists %s'
                     % (r.get('bookRowKeys'), (cases.get('paper2') or {}).get('bookRowKeys')))
    fp_ = r.get('flagPanel') or {}
    if fp_.get('nodes') or fp_.get('id') is not None or fp_.get('frames') != 1:
        fails.append('flag-paper2: ?oldboards=1 must draw the one shared trade list frame and no trade panel until a row is clicked (%s)' % fp_)

    # warnings reach the status line under the hero while their card is closed
    r = cases.get('warn-stale-bridge') or {}
    if not any('heartbeat stale' in w for w in (r.get('warns') or [])) or r.get('ntCardOpen'):
        fails.append('warn-stale-bridge: a stale NinjaTrader heartbeat is not a chip on the status line '
                     '(warns %r, card open %r)' % (r.get('warns'), r.get('ntCardOpen')))
    r = cases.get('paper2') or {}
    if not any('10s capture low' in w for w in (r.get('warns') or [])):
        fails.append('paper2: the low 10s capture is not a chip on the status line (warns %r)' % r.get('warns'))
    # before the first nightly bundle exists the board says so, and still renders
    r = cases.get('no-bundle') or {}
    if not any('newest 500 only' in w for w in (r.get('warns') or [])):
        fails.append('no-bundle: the missing history bundle is not a chip on the status line (warns %r)' % r.get('warns'))

    # the top-bar NT GATE chip: snapshot age first, PARTIAL shows a stale age too
    g = (cases.get('gate-old-snapshot') or {}).get('gateChip') or ''
    if 'NT GATE ? (status' not in g or 'old)' not in g:
        fails.append('gate-old-snapshot: stale snapshot not flagged on the chip: %r' % g)
    g = (cases.get('gate-partial-stale') or {}).get('gateChip') or ''
    if 'PARTIAL + STALE 6d' not in g:
        fails.append('gate-partial-stale: PARTIAL chip hides the stale model age: %r' % g)
    g = (cases.get('gate-fresh-green') or {}).get('gateChip') or ''
    if not g.endswith('NT GATE') or '?' in g:
        fails.append('gate-fresh-green: a fresh healthy snapshot should read plain NT GATE: %r' % g)

    # ------------------------------------------------------------------------------------------------------------
    # LEDGER step 8 (owner plan 2026-10-05; MANAGER 2026-10-06): the NT8 trades list is the SHARED FRAME (ledgerTradeListHtml).
    # Every expectation below is recomputed from the FIXTURE - the rows the board lists, the New York day a trade closed, the money
    # a row shows, the hold in seconds - and never read off the page. (The cases named 'paper*' all draw the merged PAPER tab: the
    # app routes 'paper' to 'paper2'.)
    def _disp(t):
        # the money a row shows: a book leg at its weight, any other strategy as it is
        return (t.get('pnl_usd') or 0) * (_w(t) or 1)

    def _capped(rows, limit=200):
        # the list stops after about 200 rows, at the END of a day (a day net is the whole day): every row that closed on or
        # after the close day of the 200th newest one
        if len(rows) <= limit:
            return rows
        stop = sorted((_close(t) for t in rows), reverse=True)[limit - 1]
        return [t for t in rows if _close(t) >= stop]

    def _listed(rng='ALL', off=(), other_on=(), trades=None):
        c = _cut(rng)
        rows = []
        for t in (fixture['trades'] if trades is None else trades):
            leg = t.get('leg')
            if not ((_w(t) and leg not in off) or leg in other_on):
                continue
            if t.get('open') is True or not c or _close(t) >= c:
                rows.append(t)
        return rows

    def _side_of(t):
        return {1: 'LONG', -1: 'SHORT'}.get(t.get('side'), '')

    def _fam_of(leg):
        up = str(leg or '').upper()
        for pre, fam in (('ORB', 'ORB'), ('ENGUQ', 'ENGU-Q'), ('NOISE', 'NOISE'), ('TTM', 'TTM'), ('ETFBOOK', 'DIP'), ('DIP_', 'DIP')):
            if up.startswith(pre):
                return fam
        return up

    def _dur_text(secs):
        # the shared durStr: seconds under a minute, then minutes (and seconds), then hours (and minutes)
        if secs < 60:
            return '%ds' % round(secs)
        mm = int(secs // 60)
        ss = int(round(secs % 60))
        if mm < 60:
            return '%dm' % mm + (' %ds' % ss if ss else '')
        return '%dh' % (mm // 60) + (' %dm' % (mm % 60) if mm % 60 else '')

    def _num_of(txt):
        return el_money_val(txt)   # board 145-D: the elMoney forms ($0.00 carries no sign)

    FRAME_CASES = {
        'base': {}, 'cols-all': {}, 'paper2': {}, 'paper2-cols-all': {}, 'other-open': {}, 'fwd-closed': {}, 'book-fallback': {},
        'warn-stale-bridge': {}, 'stats-open': {}, 'cal-closed': {}, 'cal-aug': {}, 'phone375': {}, 'phone375-table': {},
        'laptop-list': {}, 'w600': {}, 'w760': {}, 'w1099': {}, 'w1100': {},
        'other-on': {'other_on': ('ORB_257', 'NOISE_H')}, 'retired-open': {'other_on': ('ENGUQ',)}, 'legs-off-p2': {'off': ('ORB',)},
        'range-today': {'rng': 'TODAY'}, 'range-1w': {'rng': '1W'}, 'range-1m': {'rng': '1M'}, 'range-3m': {'rng': '3M'},
        'range-ytd': {'rng': 'YTD'}, 'range-saved': {'rng': '1M'},
    }
    LIST_CASES = ('laptop-list', 'phone375', 'w600')       # the cases that open on the LIST (a phone opens on LIST until a view is chosen)

    def _check_frame(nm, tl, spec):
        if not tl.get('frame'):
            fails.append('%s: the NT8 trades list is not drawn by the shared frame (no [data-lglist-frame="nt8"])' % nm)
            return
        if tl.get('frames') != 1:
            fails.append('%s: %s shared trade list frames on the NT8 board, expected exactly one' % (nm, tl.get('frames')))
        rows = _listed(spec.get('rng', 'ALL'), spec.get('off', ()), spec.get('other_on', ()), spec.get('trades'))
        closed_all = [t for t in rows if t.get('open') is not True]
        exp_closed = _capped(closed_all) if spec.get('cap') else closed_all
        if spec.get('floor'):
            exp_closed = [t for t in closed_all if _close(t) >= spec['floor']]
        exp_open = [t for t in rows if t.get('open') is True]
        # the toolbar: the five shared chips (ALL on), one Filter button with a tick box per strategy family (none ticked, menu shut);
        # LIST | TABLE with one half pressed; the search box
        chips = tl.get('chips') or []
        if chips != ['ALL', 'LONG', 'SHORT', 'WINS', 'LOSSES']:
            fails.append('%s: the chips read %s, expected ALL LONG SHORT WINS LOSSES and no more' % (nm, chips))
        fams = sorted(set(_fam_of(t.get('leg')) for t in rows))
        picks = tl.get('picks') or []
        if sorted(p[0] for p in picks) != fams or any(p[1] != p[0] for p in picks):
            fails.append('%s: the strategies in the Filter menu read %s, the listed rows hold the families %s' % (nm, [p[1] for p in picks], fams))
        fbn = tl.get('fbtn') or {}
        if fams and (fbn.get('txt') != 'ALL' or fbn.get('on') or fbn.get('open') or not fbn.get('vis') or any(p[2] for p in picks)):
            fails.append('%s: the Filter button is missing, or not plain and shut with nothing ticked (%r, %r)' % (nm, tl.get('fbtn'), picks))
        if tl.get('deferLeft'):
            fails.append('%s: %s rows of the list are still held back' % (nm, tl.get('deferLeft')))
        if tl.get('chipOn') != ['ALL']:
            fails.append('%s: the active chip reads %s, expected ALL' % (nm, tl.get('chipOn')))
        views = tl.get('views') or []
        if sorted(v.rstrip('*') for v in views) != ['list', 'table'] or sum(1 for v in views if v.endswith('*')) != 1:
            fails.append('%s: the LIST | TABLE toggle reads %s' % (nm, views))
        # the money of a row (an open trade's unrealised mark included) fits its own cell: it never runs into the next column
        over = [x['id'] for x in (tl.get('rows') or []) if x.get('pnlOver')]
        if over:
            fails.append('%s: the money overflows its cell on %d row(s) and runs into the next column: %s' % (nm, len(over), over[:3]))
        # one tick box on every row, with its place kept at every width (a phone included), and one tick for every row shown. Owner 12-28 (board 406): the
        # boxes are DRAWN only on the row under the pointer or once one is ticked (a touch screen always draws them); nothing is ticked in these cases
        tq = tl.get('tickQuiet') or {}
        if n_ticks_wrong(tq):
            fails.append('%s: the tick boxes are not quiet at rest (%r)' % (nm, tq))
        n_dom = len(tl.get('rows') or [])
        if tl.get('tickN') != n_dom or tl.get('tickVis') != n_dom:
            fails.append('%s: %s tick boxes and %s visible for %d rows - every row needs a visible one' % (nm, tl.get('tickN'), tl.get('tickVis'), n_dom))
        if tl.get('tickAll') != 1 or tl.get('tickAllVis') != 1:
            fails.append('%s: the tick for every row shown is missing or hidden (%s drawn, %s visible)' % (nm, tl.get('tickAll'), tl.get('tickAllVis')))
        want_mode = spec.get('mode') or ('list' if nm in LIST_CASES else 'table')
        if tl.get('mode') != want_mode or (want_mode + '*') not in views:
            fails.append('%s: the list opened in %r, expected %r (a phone opens on LIST, a laptop on TABLE)' % (nm, tl.get('mode'), want_mode))
        if tl.get('search') != 'nt8-search':
            fails.append('%s: the search box is %r, expected nt8-search' % (nm, tl.get('search')))
        m = _re.match(r'^(\d+) / (\d+) trades', tl.get('count') or '')
        if not m or int(m.group(1)) != len(exp_closed) or int(m.group(2)) != len(closed_all):
            fails.append('%s: the count reads %r, expected %d / %d trades' % (nm, tl.get('count'), len(exp_closed), len(closed_all)))
        if len(exp_closed) < len(closed_all) and ('listed: the newest %d of %d' % (len(exp_closed), len(closed_all))) not in (tl.get('countLine') or ''):
            fails.append('%s: the count line does not say the list stops at the newest %d of %d: %r' % (nm, len(exp_closed), len(closed_all), tl.get('countLine')))
        # the days: newest CLOSE day first; each day net signed and equal to the sum of its rows (counted trades only)
        e_days = {}
        for t in exp_closed:
            e = e_days.setdefault(_close(t), {'net': 0.0, 'ids': set()})
            e['ids'].add(t['id'])
            if _w(t):
                e['net'] += _disp(t)
        days = tl.get('days') or []
        got = [x.get('day') for x in days]
        if got != sorted(e_days, reverse=True):
            fails.append('%s: the day headers read %s, expected the close days %s newest first' % (nm, got, sorted(e_days, reverse=True)))
        dom = tl.get('rows') or []
        by_day = {}
        for x in dom:
            if not x.get('open'):
                by_day.setdefault(x.get('day'), []).append(x)
        for x in days:
            e = e_days.get(x.get('day'))
            if not e:
                continue
            txt = (x.get('net') or '').strip()
            n = _num_of(txt)
            if n is None or not (_re.match(r'^[+-]\$', txt) or txt == '$0.00'):   # board 145-D: a zero carries no sign
                fails.append('%s: the day %s net reads %r - it needs a sign' % (nm, x.get('day'), txt))
                continue
            if not el_close(n, e['net']):
                fails.append('%s: the day %s net reads %r, the fixture says %+.2f' % (nm, x.get('day'), txt, e['net']))
            cls = 'lg-up' if n > 0 else ('lg-down' if n < 0 else 'lg-flat')
            if cls not in (x.get('cls') or ''):
                fails.append('%s: the day %s net %r is not coloured %s (%r)' % (nm, x.get('day'), txt, cls, x.get('cls')))
            shown = by_day.get(x.get('day'), [])
            s = sum(_num_of(y.get('pnl')) or 0 for y in shown if not y.get('unc'))
            if abs(s - n) > el_tol(n, 1 + len(shown)):
                fails.append('%s: the day %s net %s is not the sum %.2f of its counted rows' % (nm, x.get('day'), txt, s))
        for day, e in e_days.items():
            ids = set(y['id'] for y in by_day.get(day, []))
            if ids != e['ids']:
                fails.append('%s: the day %s lists %s, the fixture closes %s that day' % (nm, day, sorted(ids), sorted(e['ids'])))
        for t in exp_closed:
            y = next((z for z in dom if z['id'] == t['id']), None)
            if y is None:
                continue
            if y.get('unc') != (not _w(t)):
                fails.append('%s: the row %s is marked not-counted=%s, the strategy %s is %s' % (nm, t['id'], y.get('unc'), t.get('leg'), 'outside' if not _w(t) else 'in the book'))
            pn = _num_of(y.get('pnl'))
            if not el_close(pn, round(_disp(t), 2)):
                fails.append('%s: the row %s shows %r, the fixture says %+.2f' % (nm, t['id'], y.get('pnl'), _disp(t)))
            if y.get('side') != (_side_of(t) or None):
                fails.append('%s: the row %s side reads %r, expected %r' % (nm, t['id'], y.get('side'), _side_of(t)))
        # a trade still open is in no day and no total (its mark is unrealised) and sits in its own block
        open_dom = [x for x in dom if x.get('open')]
        if sorted(x['id'] for x in open_dom) != sorted(t['id'] for t in exp_open):
            fails.append('%s: the open rows are %s, expected %s' % (nm, sorted(x['id'] for x in open_dom), sorted(t['id'] for t in exp_open)))
        for x in open_dom:
            if x.get('day'):
                fails.append('%s: the open trade %s sits under the day %s' % (nm, x['id'], x.get('day')))
        if exp_open:
            hd = (tl.get('openHd') or '').lower()
            if not hd.startswith('open') or 'not counted' not in hd:   # owner 10-31 15:30: the group is labelled OPEN
                fails.append('%s: the open trades block does not say OPEN / not counted: %r' % (nm, tl.get('openHd')))
            if not any('unrealised' in (x.get('pnl') or '') for x in open_dom):
                fails.append('%s: the open trade money is not labelled unrealised' % nm)
        if '987' in ' '.join(x.get('net') or '' for x in days):
            fails.append('%s: the open trade mark leaked into a day net' % nm)
        if 'close day' not in (tl.get('note') or '').lower():
            fails.append('%s: the list does not say the day is the CLOSE day: %r' % (nm, tl.get('note')))
        # a newer / older row in the fixture than the list shows: rows come out newest close first inside a day
        if exp_closed:
            order = [x['id'] for x in dom if not x.get('open')]
            if len(order) != len(exp_closed):
                fails.append('%s: %d rows drawn, expected %d closed rows' % (nm, len(order), len(exp_closed)))
        # owner 12-28 (board 406): hold, slip and the difference to NinjaTrader left the table (the trade panel has them, judged by _numbers_ok);
        # both paper ledgers show the same columns in the same order
        if tl.get('mode') == 'table':
            th = [re.sub(r'(?<=\(ET\)).*$', '', re.sub(r'[^A-Z&$() ]', '', x or '')).strip() for x in (tl.get('th') or [])]   # the time heading ends in its sort word (ENTRY / EXIT)
            if th != TL_HEADS:
                fails.append('%s: the table header reads %r, expected %r' % (nm, th, TL_HEADS))
        return rows

    cap_trades = _cap_trades(fixture)
    FRAME_CASES['cap'] = {'cap': True, 'trades': fixture['trades'] + cap_trades}
    for nm, spec in FRAME_CASES.items():
        r = cases.get(nm) or {}
        if r:
            _check_frame(nm, r.get('tl') or {}, spec)
    # the capped list: a board with 216 closed trades stops at the end of the day that holds its 200th row (never in the middle
    # of a day, so a day net stays the whole day); a calendar tap on an older day extends the list down to it, ticks that day's
    # rows and scrolls to its header
    ci = (cases.get('cap') or {}).get('capint') or {}
    cap_closed = [t for t in _listed('ALL', trades=fixture['trades'] + cap_trades) if t.get('open') is not True]
    if ci.get('err') or not ci or not cap_trades:
        fails.append('cap: the capped list probe did not run: %s' % (ci.get('err') or 'no readout'))
    else:
        day = ci.get('day')
        n_day = sum(1 for t in cap_closed if _close(t) == day)
        if ci.get('month') != min(_close(t)[:7] for t in cap_closed) or not n_day or ci.get('hadDay'):
            fails.append('cap: the calendar did not reach a day below the list (month %s, day %s, already listed %s)'
                         % (ci.get('month'), day, ci.get('hadDay')))
        if ci.get('cellN') != n_day or ci.get('sel') != n_day or set(ci.get('selDays') or []) != set([day]):
            fails.append('cap: tapping the older day %s should tick its %d row(s), got %s on %s' % (day, n_day, ci.get('sel'), ci.get('selDays')))
        held = (cases.get('cap') or {}).get('tlHeld') or {}
        if held.get('left') != 0 or not held.get('first') or not held.get('held'):
            fails.append('cap: the long list must draw its first rows at once and then every other row (%r)' % (held,))
        if not ci.get('dayVis'):
            fails.append('cap: the header of the tapped day is not drawn')
        if not ci.get('hasDay') or ci.get('scrolled') != [day]:
            fails.append('cap: tapping the older day %s should extend the list to it and scroll to its header (header %s, scrolled %s)'
                         % (day, ci.get('hasDay'), ci.get('scrolled')))
        if ('OPEN %d CHART' % n_day) not in (ci.get('openTxt') or ''):
            fails.append('cap: OPEN N CHARTS reads %r after a tap on a day of %d trades' % (ci.get('openTxt'), n_day))
        _check_frame('cap (after a tap on the older day %s)' % day, ci.get('tl') or {}, {'trades': fixture['trades'] + cap_trades, 'floor': day})

    # the strategy label of a strategy without a listed row: family + #run number, the same as the strategy list (never ORB 257)
    r = cases.get('other-on') or {}
    labs = [(x.get('leg') or '').replace('\U0001F451', '') for x in ((r.get('tl') or {}).get('rows') or [])]
    if not any(l.startswith('ORB #257') for l in labs) or any(l.startswith('ORB 257') for l in labs):
        fails.append('other-on: a strategy without a listed row must read ORB #257 in the trades list (family, a hash sign, the run number): %s' % sorted(set(labs)))
    if any(_re.match(r'^[A-Z][A-Za-z-]* \d{2,}\b', l) for l in labs):
        fails.append('other-on: a strategy label reads family + number without the hash sign: %s' % sorted(set(labs)))


    # the phone: five cells a row (LIST and TABLE), the list top within one screen of the board top, no sideways page
    for nm in ('phone375', 'phone375-table', 'w600'):
        r = cases.get(nm) or {}
        bad = [(x['id'], x.get('vis')) for x in ((r.get('tl') or {}).get('rows') or []) if x.get('vis') != 5]
        if bad or not (r.get('tl') or {}).get('rows'):
            fails.append('%s: a phone row must be five cells (time, strategy, side, net, chart); got %s' % (nm, bad[:3] or 'no rows'))
    r = cases.get('phone375') or {}
    g = r.get('tlGeo') or {}
    if g.get('frameTop') is None or g.get('boardTop') is None:
        fails.append('phone375: could not locate the trade list frame or the board top (%s)' % g)
    else:
        dist = g['frameTop'] - g['boardTop']
        if dist > g.get('vh', 0) + PHONE_TAP_TARGET_EXTRA:
            fails.append('phone375: the trade list starts %d px under the board top, more than one screen plus the tap-target allowance '
                         '(%s + %d px)' % (dist, g.get('vh'), PHONE_TAP_TARGET_EXTRA))
        if dist > S11_PHONE_LIST_TOP:
            fails.append('phone375: the trade list starts %d px under the board top; it was 797 before the shared frame - it must not grow' % dist)
    for nm in ('phone375', 'phone375-table', 'w600', 'w760', 'w1099', 'w1100', 'paper2', 'laptop-list'):
        g = (cases.get(nm) or {}).get('tlGeo') or {}
        if not g or (g.get('scrollW') or 0) > (g.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways (scrollWidth %s > clientWidth %s)' % (nm, g.get('scrollW'), g.get('clientW')))
    _ss = (cases.get('w1100') or {}).get('sideSticky')
    if not _ss or 'sticky' in _ss or 'fixed' in _ss:
        fails.append('w1100: the strategy list panel is sticky or missing at 1100 px (%r)' % _ss)
    # 12-24: no day amount of the calendar is cut off (cells hide what runs over), and the text stays readable
    cf_ = (cases.get('wid-1366-list') or {}).get('calFit')
    if not isinstance(cf_, list) or len(set(x[0] for x in cf_)) != 8:
        fails.append('calendar: the day amounts were not measured at all 8 widths (%r)' % (str(cf_)[:200],))
    else:
        print('  calendar amounts measured in %s, widest %.3f of the cell' % ((cases.get('wid-1366-list') or {}).get('calFont'), max(x[2] / x[3] for x in cf_)))
        cut_ = [x for x in cf_ if x[2] > x[3]]   # x[3] = the cell inside its 1 px border, to a tenth of a pixel
        if cut_:
            fails.append('calendar: a day amount is wider than its cell at %s px (%s is %s px wide in %s px)'
                         % (', '.join(str(v) for v in sorted(set(x[0] for x in cut_))), cut_[0][1], cut_[0][2], cut_[0][3]))
        tiny_ = [x for x in cf_ if x[4] < 7]
        if tiny_:
            fails.append('calendar: a day amount is only %s px tall at %s px' % (min(x[4] for x in tiny_), tiny_[0][0]))
    # the PAGE never scrolls sideways, at any width, in either view: absolute (scrollWidth <= innerWidth, no tolerance) at a phone, just
    # past the phone cut, the middle of the stacked page, the first laptop widths and a normal laptop
    for w_px in WIDTHS:
        for view in WIDTH_VIEWS:
            nm = 'wid-%d-%s' % (w_px, view)
            r = cases.get(nm) or {}
            g = r.get('tlGeo') or {}
            if g.get('vw') != w_px:
                fails.append('%s: the probe frame is %s px wide, not %d' % (nm, g.get('vw'), w_px))
                continue
            if (g.get('scrollW') or 0) > w_px or (g.get('scrollW') or 0) > (g.get('clientW') or 0) + 1:
                fails.append('%s: the page scrolls sideways at %d px in the %s view (scrollWidth %s, clientWidth %s, innerWidth %s)'
                             % (nm, w_px, view, g.get('scrollW'), g.get('clientW'), g.get('vw')))
            _check_frame(nm, r.get('tl') or {}, {'mode': view})
            wr_ = (r.get('tl') or {}).get('wrap') or {}
            if w_px <= 600 and view == 'table' and (wr_.get('sw') or 0) > (wr_.get('cw') or 0) + 1:
                fails.append('%s: the phone TABLE scrolls sideways inside its own box (%s px of table in %s px) - five columns must fit'
                             % (nm, wr_.get('sw'), wr_.get('cw')))
            if w_px <= 600:
                bad = [(x['id'], x.get('vis')) for x in ((r.get('tl') or {}).get('rows') or []) if x.get('vis') != 5]
                if bad or not (r.get('tl') or {}).get('rows'):
                    fails.append('%s: a phone row must be five cells (time, strategy, side, net, chart); got %s' % (nm, bad[:3] or 'no rows'))

    # COMPACT LEDGER (owner GO 11-23): see DENS_WIDTHS
    for w_px in DENS_WIDTHS:
        for view in WIDTH_VIEWS:
            rn = (cases.get('dens-%d-%s-normal' % (w_px, view)) or {}).get('dens') or {}
            rc = (cases.get('dens-%d-%s-compact' % (w_px, view)) or {}).get('dens') or {}
            nm = 'dens-%d-%s' % (w_px, view)
            if rn.get('err') or rc.get('err') or not rc or not rn:
                fails.append('%s: no density reading (%s / %s)' % (nm, rn.get('err'), rc.get('err')))
                continue
            if rc.get('attr') != 'compact' or rn.get('attr') != 'normal':
                fails.append('%s: data-density read %r / %r, expected normal / compact' % (nm, rn.get('attr'), rc.get('attr')))
            for tag, rr in (('normal', rn), ('compact', rc)):
                if rr.get('vw') != w_px or (rr.get('sw') or 0) > w_px:
                    fails.append('%s %s: the page scrolls sideways (scrollWidth %s in %s px)' % (nm, tag, rr.get('sw'), rr.get('vw')))
            if not rc.get('rows'):
                fails.append('%s: compact drew no trade rows' % nm)
            if w_px <= 600:
                if rc.get('rows') != rn.get('rows') or rc.get('cal') != rn.get('cal'):
                    fails.append('%s: a phone in COMPACT must keep NORMAL\'s row and calendar heights (rows %s vs %s, cal %s vs %s)'
                                 % (nm, rc.get('rows')[:4], rn.get('rows')[:4], (rc.get('cal') or [])[:4], (rn.get('cal') or [])[:4]))
                if min(rc.get('cal') or [99]) < 40:
                    fails.append('%s: a phone calendar day is under 40 px in COMPACT (%s)' % (nm, min(rc.get('cal') or [0])))
                if rc.get('switchShown') or rn.get('switchShown'):
                    fails.append('%s: the C | N switch shows on a phone' % nm)
            else:
                if not rc.get('switchShown') or rc.get('switchOn') != ['compact'] or rn.get('switchOn') != ['normal']:
                    fails.append('%s: the C | N switch should show on a laptop and light the density in use (%s / %s)' % (nm, rn.get('switchOn'), rc.get('switchOn')))
                if max(rc.get('rows') or [0]) > max(rn.get('rows') or [0]):
                    fails.append('%s: a COMPACT trade row is taller than NORMAL (%s vs %s)' % (nm, max(rc.get('rows') or [0]), max(rn.get('rows') or [0])))
                if min(rc.get('cal') or [0]) >= min(rn.get('cal') or [0]):
                    fails.append('%s: COMPACT calendar days are not shorter than NORMAL (%s vs %s)' % (nm, min(rc.get('cal') or [0]), min(rn.get('cal') or [0])))
                if rc.get('barR') is not None and rc.get('barR') > (rc.get('cardR') or 0) + 1:
                    fails.append('%s: the COMPACT chart toolbar runs past its card (%s > %s)' % (nm, rc.get('barR'), rc.get('cardR')))

    # a board with no trades draws the frame with its empty message
    tl = (cases.get('empty') or {}).get('tl') or {}
    if not tl.get('frame') or 'NO PAPER TRADES YET' not in (tl.get('empty') or '') or tl.get('rows'):
        fails.append('empty: a board with no trades should draw the shared frame with the empty message (%s)' % {k: tl.get(k) for k in ('frame', 'empty')})

    # nothing may log a console.error or throw while any case draws and is driven
    for nm, r in cases.items():
        if r.get('errors') or r.get('uncaught'):
            fails.append('%s: the page logged console.error / threw: %s' % (nm, (r.get('errors') or r.get('uncaught'))[:2]))

    # the interactions, on the plain board and on the board with strategies outside the book switched on (one is a $0 trade)
    def _ids_of(rows):
        return [t['id'] for t in rows]

    for nm in ('paper2', 'other-on'):
        r = cases.get(nm) or {}
        I2 = r.get('tlint') or {}
        if I2.get('err') or not I2:
            fails.append('%s: the trade list interaction probe did not run: %s' % (nm, I2.get('err') or 'no readout'))
            continue
        spec = FRAME_CASES[nm]
        rows = _listed(spec.get('rng', 'ALL'), spec.get('off', ()), spec.get('other_on', ()))
        order = I2.get('allAgain') or []
        if sorted(order) != sorted(_ids_of(rows)):
            fails.append('%s: ALL chip lists %s, expected %s' % (nm, sorted(order), sorted(_ids_of(rows))))
        byid = dict((t['id'], t) for t in fixture['trades'])

        def _exp_chip(k):
            if k == 'ALL':
                return [t for t in rows]
            if k == 'LONG':
                return [t for t in rows if _side_of(t) == 'LONG']
            if k == 'SHORT':
                return [t for t in rows if _side_of(t) == 'SHORT']
            if k == 'WINS':
                return [t for t in rows if t.get('open') is not True and _disp(t) > 0]
            if k == 'LOSSES':
                return [t for t in rows if t.get('open') is not True and _disp(t) < 0]
            return None
        for k, info in (I2.get('chips') or {}).items():
            want = _exp_chip(k)
            if want is None:
                fails.append('%s: an unknown chip %r' % (nm, k))
                continue
            if sorted(info.get('ids') or []) != sorted(_ids_of(want)):
                fails.append('%s: the %s chip lists %s, the fixture says %s' % (nm, k, sorted(info.get('ids') or []), sorted(_ids_of(want))))
            if info.get('on') != [k]:
                fails.append('%s: after a tap on %s the active chip reads %s' % (nm, k, info.get('on')))
        # the Filter menu: a tick box per strategy family, more than one at a time; the button counts them; Clear and a click outside
        fm = I2.get('fam') or {}
        fams = sorted(set(_fam_of(t.get('leg')) for t in rows))
        if sorted(fm.get('keys') or []) != fams or sorted(fm.get('one') or {}) != fams:
            fails.append('%s: the Filter menu holds %s and %s could be ticked, the listed rows hold the families %s' % (nm, fm.get('keys'), sorted(fm.get('one') or {}), fams))

        def _fam_ids(ks):
            return sorted(t['id'] for t in rows if _fam_of(t.get('leg')) in ks)
        for k, info in sorted((fm.get('one') or {}).items()) + ([('two', fm['two'])] if fm.get('two') else []):
            ks = (info.get('keys') or []) if k == 'two' else [k]
            if sorted(info.get('ids') or []) != _fam_ids(ks):
                fails.append('%s: the Filter menu with %s ticked lists %s, the fixture says %s' % (nm, ks, sorted(info.get('ids') or []), _fam_ids(ks)))
            if sorted(info.get('on') or []) != sorted(ks) or not info.get('btn') or info.get('badge') != str(len(ks)) or not info.get('open'):
                fails.append('%s: with %s ticked the Filter button must count %d and the menu stay open (%r)' % (nm, ks, len(ks), {q: info.get(q) for q in ('on', 'btn', 'badge', 'open')}))
        if len(fams) > 1 and not fm.get('two'):
            fails.append('%s: two strategies could not be ticked together in the Filter menu' % nm)
        clr, sh_ = fm.get('cleared') or {}, fm.get('shut') or {}
        if (fm.get('start') or {}).get('open') or not (fm.get('opened') or {}).get('open') or sh_.get('open') is not False:
            fails.append('%s: the Filter menu does not open on its button and shut on a click outside (%r, %r, %r)' % (nm, fm.get('start'), fm.get('opened'), sh_))
        if clr.get('on') != [] or clr.get('btn') or clr.get('badge') is not None or sorted(clr.get('ids') or []) != sorted(_ids_of(rows)):
            fails.append('%s: Clear in the Filter menu did not bring every row back (%r)' % (nm, clr))
        # a $0 trade is neither a win nor a loss: it is in ALL and in neither WINS nor LOSSES
        zero = [t for t in rows if t.get('open') is not True and abs(_disp(t)) < 1e-9]
        if nm == 'other-on':
            if not zero:
                fails.append('other-on: the fixture should hold a $0 trade on a strategy outside the book')
            for t in zero:
                if t['id'] in ((I2.get('chips') or {}).get('WINS') or {}).get('ids', []) or t['id'] in ((I2.get('chips') or {}).get('LOSSES') or {}).get('ids', []):
                    fails.append('other-on: the $0 trade %s is listed under WINS or LOSSES' % t['id'])
                if t['id'] not in ((I2.get('chips') or {}).get('ALL') or {}).get('ids', []):
                    fails.append('other-on: the $0 trade %s is missing from ALL' % t['id'])
        # the search box: filters, keeps the cursor
        sr = I2.get('search') or {}
        want = [t for t in rows if str(t.get('leg') or '').upper().startswith('NOISE')]
        if sorted(sr.get('ids') or []) != sorted(_ids_of(want)):
            fails.append('%s: searching "noise" lists %s, the fixture says %s' % (nm, sorted(sr.get('ids') or []), sorted(_ids_of(want))))
        if not sr.get('focus') or sr.get('caret') != 5 or sr.get('value') != 'noise':
            fails.append('%s: the search box lost its focus or cursor while filtering (%s)' % (nm, sr))
        if sorted(sr.get('cleared') or []) != sorted(_ids_of(rows)):
            fails.append('%s: clearing the search did not bring every row back' % nm)
        # LIST | TABLE: switches, is remembered (stored per board and kept across a redraw)
        vw = I2.get('view') or {}
        if vw.get('start') != 'table' or vw.get('afterList') != 'list' or vw.get('stored') != 'list' or vw.get('pressed') != ['list'] \
                or vw.get('afterRenderList') != 'list' or vw.get('afterTable') != 'table' or vw.get('storedT') != 'table' or vw.get('afterRenderTable') != 'table' \
                or vw.get('listRows') != len(rows):
            fails.append('%s: LIST | TABLE does not switch and stay (%s)' % (nm, vw))
        # tick boxes: one per row, the count on OPEN N CHARTS follows, the gallery gets exactly the ticked trades in list order
        tk = I2.get('tick') or {}
        n_rows = len(rows)
        if tk.get('n') != n_rows or tk.get('n', 0) < 4:
            fails.append('%s: %s tick boxes for %d rows' % (nm, tk.get('n'), n_rows))
            continue
        ordr = tk.get('order') or []

        def _btn(x, n):
            b = (x or {}).get('open') or {}
            return b.get('n') == str(n) and b.get('txt') == 'OPEN %d CHART%s' % (n, '' if n == 1 else 'S') and b.get('dis') == (n == 0)
        if (tk.get('start') or {}).get('ticked') or not _btn(tk.get('start'), 0):
            fails.append('%s: nothing is ticked at first and OPEN 0 CHARTS is disabled (%s)' % (nm, tk.get('start')))
        one = tk.get('one') or {}
        if one.get('ticked') != [ordr[1]] or one.get('selAttr') != [ordr[1]] or not _btn(one, 1):
            fails.append('%s: one tick should tick row %s and read OPEN 1 CHART (%s)' % (nm, ordr[1], one))
        many = tk.get('many') or {}
        if many.get('ticked') != [ordr[1], ordr[2], ordr[3]] or not _btn(many, 3):
            fails.append('%s: three ticks should read OPEN 3 CHARTS with %s (%s)' % (nm, ordr[1:4], many))
        gal = tk.get('gallery') or []
        if len(gal) != 1 or gal[0].get('pids') != [ordr[1], ordr[2], ordr[3]] or not gal[0].get('keep'):
            fails.append('%s: OPEN N CHARTS must hand the three ticked trades to the gallery in list order (%s)' % (nm, gal))
        down = tk.get('down') or {}
        if down.get('ticked') != [ordr[1], ordr[3]] or not _btn(down, 2):
            fails.append('%s: untick one and the count follows down (%s)' % (nm, down))
        al = tk.get('all') or {}
        if sorted(al.get('ticked') or []) != sorted(ordr) or not _btn(al, n_rows) or not al.get('box'):
            fails.append('%s: the tick for every row shown ticks all %d rows and reads OPEN %d CHARTS (%s)' % (nm, n_rows, n_rows, al))
        if (tk.get('none') or {}).get('ticked') or not _btn(tk.get('none'), 0):
            fails.append('%s: the second tap on the header tick clears every tick (%s)' % (nm, tk.get('none')))
        ac = tk.get('allCharts') or []
        if len(ac) != 1 or ac[0].get('pids') != ordr or not ac[0].get('keep'):
            fails.append('%s: ALL CHARTS must hand every trade shown to the gallery in list order (%s)' % (nm, ac))
        n_long = len([t for t in rows if _side_of(t) == 'LONG'])
        ach = tk.get('afterChip') or {}
        if tk.get('everything', {}).get('ticked') != n_rows or len(ach.get('ticked') or []) != n_long or ach.get('shown') != n_long or not _btn(ach, n_long):
            fails.append('%s: with every row ticked the LONG chip should leave %d ticked rows and OPEN %d CHARTS (%s)' % (nm, n_long, n_long, ach))
        aa = tk.get('afterAll') or {}
        if aa.get('ticked') != n_long or not _btn(aa, n_long) or (tk.get('inList') or {}).get('ticked') != n_long:
            fails.append('%s: the ticks follow what is shown (back to ALL: %s, in LIST: %s)' % (nm, aa, tk.get('inList')))
        if (tk.get('cleared') or {}).get('ticked') or not _btn(tk.get('cleared'), 0):
            fails.append('%s: clear ticks leaves ticks behind (%s)' % (nm, tk.get('cleared')))
        # a row click records the trade id (the panel is step 9), leaves the ticks alone, and neither the tick nor the CHART cell is a row click
        rw = I2.get('row') or {}
        if rw.get('got') != rw.get('id') or rw.get('ticksBefore') != rw.get('ticksAfter') or rw.get('tickIsRow') is not None \
                or (rw.get('chart') or {}).get('opened') != rw.get('id') or (rw.get('chart') or {}).get('rowClick') is not None:
            fails.append('%s: a row click must record its trade id and leave the tick box and the CHART cell alone (%s)' % (nm, rw))
        # a header sort: no day headers once sorted by money, rows in money order, the day-order chip says so
        so = I2.get('sort') or {}
        pn = [_num_of(x) for x in (so.get('pnls') or [])]
        if not pn or so.get('days') or pn != sorted(pn, reverse=True) or 'by $' not in (so.get('chip') or '').lower():
            fails.append('%s: sorting by $ should drop the day headers and put the rows in money order (%s)' % (nm, so))

    # the calendar day tap ticks the rows that CLOSED that day and scrolls the list to that day header
    I = (cases.get('paper2') or {}).get('int') or {}
    for tag, key in (('newest month', 'tap0'), ('earlier month', 'tap1')):
        tp = I.get(key) or {}
        if not tp.get('sel') or tp.get('sel') != tp.get('forDay') or tp.get('sel') != tp.get('cellN') \
                or set(tp.get('selDays') or []) != set([tp.get('day')]):
            fails.append('paper2 calendar (%s): a day tap ticked %s row(s) of the days %s - expected exactly the %s row(s) that closed on %s'
                         % (tag, tp.get('sel'), tp.get('selDays'), tp.get('cellN'), tp.get('day')))
        elif tp.get('scrolled') != [tp.get('day')]:
            fails.append('paper2 calendar (%s): a day tap should scroll the list to the day header %s (scrolled to %s)' % (tag, tp.get('day'), tp.get('scrolled')))
        elif ('OPEN %d CHART' % tp.get('sel')) not in (tp.get('openTxt') or ''):
            fails.append('paper2 calendar (%s): OPEN N CHARTS reads %r after a day tap on %d rows' % (tag, tp.get('openTxt'), tp.get('sel')))

    # COLUMNS: retired in v73.396 - the sidebar table is locked to KEY (thirteen
    # columns cannot fit a sidebar; everything else is on the row hovers), so KEY and
    # ALL now render identically and comparing them asserts a control that no longer
    # exists. What still matters is covered above: the table renders, its rows match
    # its headings, and the sidebar holds it.
    # sorting must never lose or gain a row
    base_rows = (cases.get('cols-all') or {}).get('legRows')
    for nm, r in cases.items():
        if nm.startswith('sort-') and base_rows and r.get('legRows') != base_rows:
            fails.append('%s: %s leg rows against %s unsorted' % (nm, r.get('legRows'), base_rows))

    # ------------------------------------------------------------------------------------------------------------
    # LEDGER step 9 (owner plan 2026-10-05; decision 6: a row click opens the panel): the shared TRADE PANEL on NT8 PAPER. A click on a row
    # opens ledgerTradePanelOpen for that trade id; every expectation is recomputed from the FIXTURE (the strategy name, the side, the net, the
    # entry and exit, the hold in seconds, SLIP / delta $ from the injected NinjaTrader match, CUM from the counted trades in close order).
    FT = {t['id']: t for t in fixture['trades']}
    BSL = chr(92)

    def _lab(t):
        d = defs.get(t.get('leg')) or {}
        return _re.sub(_re.escape(BSL + 'u') + '([0-9a-fA-F]{4})', lambda m_: chr(int(m_.group(1), 16)), d.get('label') or str(t.get('leg')))

    def _sgn(v):
        return el_money(v, signed=True)   # board 145-D: ledgerSigned = elMoney signed

    def _sg2(v):
        return ('+' if v >= 0 else '-') + '%.2f' % abs(v)

    def _px(v):
        return '—' if v is None else '%.2f' % v

    def _cls_of(v):
        return 'lg-up' if v > 0 else ('lg-down' if v < 0 else 'lg-flat')

    def _cum_to(tid):
        # every counted closed trade of the board in the order it closed (close day, then the time of the exit), to and including this one
        rows_ = sorted([t for t in fixture['trades'] if t.get('open') is not True and _w(t)], key=lambda t: (_close(t), (t.get('exitIso') or '')[11:19]))
        run_, got_ = 0.0, None
        for t in rows_:
            run_ += _disp(t)
            if t['id'] == tid:
                got_ = run_
        return got_

    def _rowmap(st):
        return dict((x[0], (x[1], x[2])) for x in (st.get('nrows') or []) if x and len(x) >= 3)

    def _numbers_ok(tag, st, tid, label):
        t = FT[tid]
        rm_ = _rowmap(st)
        op_ = t.get('open') is True
        en, ex = t.get('entryIso') or '', t.get('exitIso') or ''
        sz = (t.get('size') or 1) * (1 if True else 1) * (_w(t) if (_w(t) and _w(t) > 1) else 1)
        szt = ('%g' % round(sz, 2))
        want = {
            'Entry': '%s %s ET · %s' % (en[5:10], en[11:16], _px(t.get('entry_px'))),
            'Exit': 'open' if op_ else '%s %s ET · %s' % (ex[5:10], ex[11:16], _px(t.get('exit_px'))),
            'Size': szt + (' contract' if szt == '1' else ' contracts'),
            'Hold': _dur_text((t.get('exitTime') or 0) - (t.get('entryTime') or 0)) + (' so far' if op_ else ''),
            'Points': _sg2(t.get('pnl_pts') or 0),
        }
        net = _disp(t)
        want['Unrealised' if op_ else 'Net'] = _sgn(net)
        for k, v in want.items():
            got = (rm_.get(k) or (None,))[0]
            if got != v:
                fails.append('%s: %s - the numbers row %s reads %r, the fixture says %r' % (tag, label, k, got, v))
        if 'Net' in want and _cls_of(net) not in (rm_.get('Net') or ('', ''))[1].split():
            fails.append('%s: %s - the Net row is not coloured %s (%r)' % (tag, label, _cls_of(net), rm_.get('Net')))
        for k in ('Slip pts', 'Delta $', 'Cum $'):
            if k not in rm_:
                fails.append('%s: %s - the numbers slot has no %s row' % (tag, label, k))
        return rm_

    for nm, cfg in PANEL_CASES:
        r = cases.get(nm) or {}
        tag = 'trade panel %s' % nm
        pn = r.get('panel') or {}
        if r.get('call') != 'OK':
            continue          # the render failure is already listed above
        if pn.get('err') or not pn:
            fails.append('%s: the panel run did not finish: %s' % (tag, pn.get('err') or 'no readout'))
            continue
        P = cfg['panel']
        st = pn.get('steps') or {}
        base = pn.get('base') or {}
        for sname, s_ in st.items():
            if s_.get('err'):
                fails.append('%s, step %s: the probe step threw -- %s' % (tag, sname, str(s_['err'])[:240]))
        sheet = cfg['vp'] in ('phone', 'edge600')      # 600 px and under: a bottom sheet; above: a right-hand panel
        T1, T2, OT = FT[P['tid']], FT[P['tid2']], FT[P['otid']]
        want_sym = dict((k, _lab(FT[k])) for k in (P['tid'], P['tid2'], P['otid'], P.get('blue'), P.get('amber')) if k)

        def says(label, s, tid, tag=tag, want_sym=want_sym):
            t = FT[tid]
            net = _disp(t)
            if s.get('trade') != tid:
                fails.append('%s: %s - the panel is tied to trade %r, expected %r' % (tag, label, s.get('trade'), tid))
            if s.get('sym') != want_sym[tid]:
                fails.append('%s: %s - the panel shows %r, expected the strategy %s' % (tag, label, s.get('sym'), want_sym[tid]))
            if t.get('open') is True:
                if s.get('net') is not None:
                    fails.append('%s: %s - an OPEN trade must show no net in the panel header, it shows %r' % (tag, label, s.get('net')))
            elif s.get('net') != _sgn(net):
                fails.append('%s: %s - the panel net reads %r, expected %s' % (tag, label, s.get('net'), _sgn(net)))
            elif _cls_of(net) not in (s.get('netCls') or '').split():
                fails.append('%s: %s - the panel net is not coloured with %s (class %r)' % (tag, label, _cls_of(net), s.get('netCls')))
            if s.get('side') != _side_of(t):
                fails.append('%s: %s - the panel side tag reads %r, expected %s' % (tag, label, s.get('side'), _side_of(t)))

        def room(label, g, tag=tag, base=base):
            g = g or {}
            if g.get('nodes'):
                fails.append('%s: %s - %s trade panel node(s) are still in the page (a closed trade panel must not be in it)' % (tag, label, g.get('nodes')))
            for k, nice in (('sw', 'width'), ('sh', 'height')):
                if g.get(k) is None or base.get(k) is None or abs(g[k] - base[k]) > 1:
                    fails.append('%s: %s - the page is %s px %s, it was %s before the panel opened (a closed trade panel takes room)'
                                 % (tag, label, g.get(k), nice, base.get(k)))
            if g.get('kids') != base.get('kids'):
                fails.append('%s: %s - <body> holds %s elements, it held %s before the panel opened' % (tag, label, g.get('kids'), base.get('kids')))

        if base.get('nodes'):
            fails.append('%s: the panel is in the page before anything was opened (%s node(s))' % (tag, base.get('nodes')))
        # -- a click on a tick box, the label round it, the CHART pill or a button inside a row never opens the panel
        sk = st.get('skip') or {}
        if not sk.get('found') or sk.get('have') != [True, True, True, True, True]:
            fails.append('%s: the row of %s has no tick box / label / CHART pill / tick-all / ALL CHARTS to click (%r)' % (tag, P['tid'], sk.get('have')))
        elif sk.get('nodes') or sk.get('id') is not None:
            fails.append('%s: a click on a tick box (or another control in a row) opened the NT8 trade panel' % tag)
        elif sk.get('ticks'):
            fails.append('%s: two clicks on a tick box and on its label left %s tick(s) on (they must toggle back to none)' % (tag, sk.get('ticks')))
        # -- open: the header
        o = st.get('open') or {}
        if not o.get('clicked') or not o.get('exists'):
            fails.append('%s: a click on the row of %s did not open the NT8 trade panel (row found=%s)' % (tag, P['tid'], o.get('clicked')))
            continue
        says('open', o, P['tid'])
        sym_t = want_sym[P['tid']]
        if o.get('tag'):
            fails.append('%s: a counted trade carries the chip %r in its panel header (only OPEN and NOT BOOK are chips)' % (tag, o.get('tag')))
        en_, ex_ = T1['entryIso'], T1['exitIso']
        if ('%s' % en_[:10]) not in (o.get('when') or '') or ('%s → %s ET' % (en_[11:16], ex_[11:16])) not in (o.get('when') or ''):
            fails.append('%s: the panel date and times read %r, expected %s and %s → %s ET' % (tag, o.get('when'), en_[:10], en_[11:16], ex_[11:16]))
        szt = '%g' % round(T1.get('size') or 1, 2)
        if (szt + ' ct') not in (o.get('sub') or ''):
            fails.append('%s: the panel header does not carry the size %s ct (%r)' % (tag, szt, o.get('sub')))
        want_mode = 'sheet' if sheet else 'side'
        if o.get('mode') != want_mode:
            fails.append('%s: the panel mode is %r, expected %r (phone = bottom sheet, laptop = right-hand panel)' % (tag, o.get('mode'), want_mode))
        vis = (o.get('vis') or ',,0').split(',')
        if vis[0] not in ('block', 'flex') or vis[1] != 'visible' or float(vis[2] or 0) < 0.5:
            fails.append('%s: the open panel is not visible (display,visibility,opacity = %s)' % (tag, o.get('vis')))
        if o.get('role') != 'dialog' or o.get('modal') != 'true':
            fails.append('%s: the panel is not marked role=dialog aria-modal=true (%r, %r)' % (tag, o.get('role'), o.get('modal')))
        rc, g_ = o.get('rect') or {}, o.get('g') or {}
        vw, vh = g_.get('cw') or 0, g_.get('vh') or 0      # the layer is fixed inside the page, so it ends where a scrollbar starts
        if sheet:
            if not (rc.get('l') == 0 and rc.get('w') == vw and rc.get('b') == vh):
                fails.append('%s: on a phone the panel should be a bottom sheet the full width and sitting on the bottom edge '
                             '(left=%s width=%s bottom=%s, screen %sx%s)' % (tag, rc.get('l'), rc.get('w'), rc.get('b'), vw, vh))
            if (rc.get('h') or 0) > 0.9 * vh or (rc.get('t') or 0) < 0.1 * vh:
                fails.append('%s: the phone sheet is %spx tall with its top at %spx on a %spx screen: it must leave a strip of page above it to tap'
                             % (tag, rc.get('h'), rc.get('t'), vh))
        else:
            if not (abs((rc.get('r') or 0) - vw) <= 1 and abs((rc.get('h') or 0) - vh) <= 1 and 380 <= (rc.get('w') or 0) <= 460):
                fails.append('%s: on a laptop the panel should be a right-hand panel 380-460px wide and the full height '
                             '(right=%s width=%s height=%s, screen %sx%s)' % (tag, rc.get('r'), rc.get('w'), rc.get('h'), vw, vh))
        if o.get('inApp'):
            fails.append('%s: the panel is inside #app, which every redraw rebuilds - it must live in <body>' % tag)
        if o.get('slots') != ['head', 'chart', 'numbers', 'notes', 'actions']:
            fails.append('%s: the panel slots come in the order %r, expected head, chart, numbers, notes, actions' % (tag, o.get('slots')))
        if o.get('bodyWide'):
            fails.append('%s: the panel body scrolls sideways' % tag)
        if (g_.get('sw') or 0) > (g_.get('cw') or 0) + 1 or abs((g_.get('sw') or 0) - (base.get('sw') or 0)) > 1 or abs((g_.get('sh') or 0) - (base.get('sh') or 0)) > 1:
            fails.append('%s: opening the panel changed the page size from %sx%s to %sx%s (it must sit over the page; no sideways scroll)'
                         % (tag, base.get('sw'), base.get('sh'), g_.get('sw'), g_.get('sh')))
        if not o.get('focusIn'):
            fails.append('%s: focus did not move into the panel when it opened' % tag)
        # the numbers slot: entry, exit, size, hold, points, net, SLIP, delta $, CUM - each from the fixture
        rm_ = _numbers_ok(tag, o, P['tid'], 'open')
        if T1.get('size') not in (None, 1, 1.0) and (rm_.get('Engine size') or (None,))[0] != 'x%.2f' % T1['size']:
            fails.append('%s: open - the numbers slot should carry the engine size x%.2f (%r)' % (tag, T1['size'], rm_.get('Engine size')))
        if T1.get('backfill') is not None:
            wsrc = 'backfilled' if T1['backfill'] else ('forward' + (', live since %s' % T1['live_from'] if T1.get('live_from') else ''))
            if (rm_.get('Source') or (None,))[0] != wsrc:
                fails.append('%s: open - the Source row reads %r, the record says %r' % (tag, (rm_.get('Source') or (None,))[0], wsrc))
        if (rm_.get('Gate') or (None,))[0] != T1.get('gate') or not T1.get('gate'):
            fails.append('%s: open - the numbers slot should carry what the record holds under gate (%r), got %r' % (tag, T1.get('gate'), (rm_.get('Gate') or (None,))[0]))
        # the notes slot: read-only (NT8 keeps no notes), the record reason and exit reason lines
        nt_ = o.get('notes') or ''
        if o.get('notesInputs'):
            fails.append('%s: the notes slot holds %s editable control(s): NT8 keeps no editable notes' % (tag, o.get('notesInputs')))
        if 'keeps no notes' not in nt_ or 'read-only' not in nt_:
            fails.append('%s: the notes slot does not say that NT8 keeps no notes and that these lines are read-only (%r)' % (tag, nt_[:140]))
        for lbl_, key_ in (('Reason', 'reason'), ('Exit reason', 'exit_reason')):
            if T1.get(key_) and (lbl_ not in nt_ or T1[key_] not in nt_):
                fails.append('%s: the notes slot should show the record %s line %r (%r)' % (tag, key_, T1[key_], nt_[:200]))
        # the actions slot: OPEN IN GALLERY and the EL / NT / TV chips, nothing destructive; the chart slot: its chips and EXPAND
        bt = o.get('btns') or {}
        if not bt.get('gallery') or bt.get('del'):
            fails.append('%s: the actions slot should hold OPEN IN GALLERY and nothing destructive (%r)' % (tag, bt))
        if len(o.get('chips') or []) != 3 or [c.split(' ')[0] for c in o['chips']] != ['EL', 'NT', 'TV']:
            fails.append('%s: the actions slot should carry the three chips EL, NT and TV (%r)' % (tag, o.get('chips')))
        if not bt.get('expand') or bt.get('z') != ['trade', 'full', 'out', 'in', 'png']:
            fails.append('%s: the chart slot should have TRADE, FULL, minus, plus, PNG and EXPAND (%r)' % (tag, bt))
        if P.get('chart'):
            ch_ = o.get('chart') or {}
            if not ch_.get('svg'):
                fails.append('%s: the chart in the panel never drew an <svg> from the bars (%r)' % (tag, (ch_.get('body') or '')[:80]))
            else:
                z = o.get('z') or {}
                nb = lambda s_: int(_re.match(r'.*? (\d+) of (\d+) bars', s_ or '').group(1)) if _re.match(r'.*? (\d+) of (\d+) bars', s_ or '') else None
                n0, nout, nback, nfull, ntr = nb(z.get('start')), nb(z.get('out')), nb(z.get('back')), nb(z.get('full')), nb(z.get('trade'))
                if None in (n0, nout, nback, nfull, ntr) or not (nout > n0 and nback < nout and nfull == 120 and ntr == n0):
                    fails.append('%s: the chart chips do not zoom (bars shown: start %s, minus %s, plus %s, FULL %s, TRADE %s)' % (tag, n0, nout, nback, nfull, ntr))
            ae = o.get('afterExpand') or []
            if len(ae) != 1 or ae[0][:2] != ['expand', P['tid']]:
                fails.append('%s: EXPAND should open the full viewer on trade %s (%r)' % (tag, P['tid'], ae))
            ga = o.get('gallery') or []
            if len(ga) != 1 or P['tid'] not in (ga[0][1] or []) or ga[0][2] != 'SELECTED TRADES':
                fails.append('%s: OPEN IN GALLERY should open the gallery with this trade (%r)' % (tag, ga))
            tk_ = o.get('ticks') or {}
            if not o.get('tickRow') or (tk_.get('after') or 0) < 1 or 'OPEN' not in (tk_.get('btn') or ''):
                fails.append('%s: OPEN IN GALLERY should tick this trade on the list first (ticks %r, row ticked %s)' % (tag, tk_, o.get('tickRow')))
        else:
            if 'could not load these bars' not in ((o.get('chart') or {}).get('body') or ''):
                fails.append('%s: with no PC to ask the chart slot should say it could not load the bars (%r)' % (tag, ((o.get('chart') or {}).get('body') or '')[:100]))
        if cfg['theme'] == 'mono':
            hue = o.get('hue') or {}
            if (hue.get('checked') or 0) < 40:
                fails.append('%s: the MONO hue scan read only %s colours - it did not run' % (tag, hue.get('checked')))
            if hue.get('bad'):
                fails.append('%s: in MONO the panel carries a colour with a hue: %s' % (tag, '; '.join(hue['bad'])))
        # -- a redraw of the list (a search, a chip, LIST | TABLE) and of the board: the same trade, never another
        rr = st.get('rerender') or {}
        if not rr.get('searchBox') or not rr.get('chipBtn') or not rr.get('viewBtn'):
            fails.append('%s: the redraw test could not find the search box / LOSSES chip / LIST | TABLE switch (%r)' % (tag, [rr.get('searchBox'), rr.get('chipBtn'), rr.get('viewBtn')]))
        else:
            for key, nice in (('search', 'a search that lists nothing'), ('cleared', 'the cleared search'), ('chip', 'the LOSSES chip (this trade is a winner)'),
                              ('view', 'the LIST | TABLE switch'), ('board', 'a redraw of the whole board')):
                s_ = rr.get(key) or {}
                if not s_.get('exists'):
                    fails.append('%s: the trade panel closed after %s (it must stay open on its trade)' % (tag, nice))
                    continue
                if s_.get('trade') != P['tid'] or s_.get('sym') != want_sym[P['tid']] or s_.get('net') != _sgn(_disp(T1)):
                    fails.append('%s: after the list was redrawn (%s) the panel shows %r %r under trade %r, not the trade that was opened (%s)'
                                 % (tag, nice, s_.get('sym'), s_.get('net'), s_.get('trade'), P['tid']))
            if (rr.get('search') or {}).get('rows') != 0 or (rr.get('chip') or {}).get('listed'):
                fails.append('%s: the search / LOSSES chip should have taken the trade out of the list (search rows %s, listed under LOSSES %s)'
                             % (tag, (rr.get('search') or {}).get('rows'), (rr.get('chip') or {}).get('listed')))
        # -- Esc, a click outside (and not inside), the close button
        e = st.get('esc') or {}
        if e.get('open'):
            fails.append('%s: Esc did not close the NT8 trade panel' % tag)
        if e.get('id') is not None:
            fails.append('%s: after Esc the board still says trade %r is open' % (tag, e.get('id')))
        room('after Esc', e.get('g'))
        ou = st.get('outside') or {}
        if not ou.get('opened'):
            fails.append('%s: the panel did not open a second time' % tag)
        else:
            if ou.get('hit') != 'layer':
                fails.append('%s: the point outside the panel is %r, not the dim layer' % (tag, ou.get('hit')))
            if not ou.get('keptOnInside'):
                fails.append('%s: a click inside the panel closed it' % tag)
            if ou.get('open'):
                fails.append('%s: a click or tap outside the NT8 trade panel did not close it' % tag)
            room('after a tap outside', ou.get('g'))
        bn = st.get('button') or {}
        if not bn.get('btn'):
            fails.append('%s: the panel has no close button' % tag)
        elif bn.get('open'):
            fails.append('%s: the close button did not close the NT8 trade panel' % tag)
        else:
            room('after the close button', bn.get('g'))
        # -- another trade opened in the open panel switches it; a tick box click in the meantime does not
        sw = st.get('switch') or {}
        if not sw.get('exists'):
            fails.append('%s: the panel closed when another trade was opened in it' % tag)
        else:
            says('after switching to another trade', sw, P['tid2'])
            if (sw.get('first') or {}).get('trade') != P['tid']:
                fails.append('%s: the panel the switch started from was tied to %r, expected %s' % (tag, (sw.get('first') or {}).get('trade'), P['tid']))
            if (sw.get('afterTick') or {}).get('trade') != P['tid2']:
                fails.append('%s: a click on a tick box while the panel is open changed the trade it shows (%r)' % (tag, sw.get('afterTick')))
            if sw.get('nodesNow'):
                fails.append('%s: %s panel node(s) left after the switched panel was closed' % (tag, sw.get('nodesNow')))
            # the second trade: SLIP and delta $ from the matched NinjaTrader fill, CUM, the look-ahead warning, the NT chip
            rm2 = _numbers_ok(tag, sw, P['tid2'], 'second trade')
            if (rm2.get('Slip pts') or (None,))[0] != '+0.75' or 'lg-down' not in (rm2.get('Slip pts') or ('', ''))[1].split():
                fails.append('%s: second trade - SLIP reads %r, the injected NinjaTrader match says +0.75 (against us)' % (tag, rm2.get('Slip pts')))
            if (rm2.get('Delta $') or (None,))[0] != '-$12.50' or 'lg-down' not in (rm2.get('Delta $') or ('', ''))[1].split():
                fails.append('%s: second trade - delta $ reads %r, the injected match says -$12.50' % (tag, rm2.get('Delta $')))
            cum2 = _cum_to(P['tid2'])
            if cum2 is None or (rm2.get('Cum $') or (None,))[0] != _sgn(cum2) or _cls_of(cum2) not in (rm2.get('Cum $') or ('', ''))[1].split():
                fails.append('%s: second trade - CUM reads %r, the counted trades in close order add up to %s' % (tag, rm2.get('Cum $'), None if cum2 is None else _sgn(cum2)))
            if 'Look-ahead' not in (sw.get('notes') or ''):
                fails.append('%s: second trade (an ORB engine row) - the notes slot lost the look-ahead warning (%r)' % (tag, (sw.get('notes') or '')[:120]))
            if not (sw.get('chips') or [''])[0].startswith('EL') or 'NT ✓' not in ' '.join(sw.get('chips') or []):
                fails.append('%s: second trade - the chips should read EL ✓, NT ✓ (matched) and TV (%r)' % (tag, sw.get('chips')))
        # -- the OPEN NOW row opens a panel too: marked OPEN, no net, the exit reads open
        orow = st.get('openrow') or {}
        if not orow.get('clicked') or not orow.get('exists'):
            fails.append('%s: a click on the OPEN NOW row of %s did not open a panel (row found=%s)' % (tag, P['otid'], orow.get('clicked')))
        else:
            says('the OPEN NOW row', orow, P['otid'])
            if orow.get('tag') != 'OPEN':
                fails.append('%s: the panel of the open trade is marked %r, expected OPEN' % (tag, orow.get('tag')))
            if not (orow.get('when') or '').endswith('ET ' + chr(0x2192) + ' open'):
                fails.append('%s: the panel of the open trade should read its times as entry ET -> open (%r)' % (tag, orow.get('when')))
            rmo = _numbers_ok(tag, orow, P['otid'], 'the OPEN NOW row')
            # A RED CROSS CLAIMS NinjaTrader REFUSED THE TRADE -- unmakeable for a leg it never runs (this trade's leg is one)
            if (defs.get(FT[P['otid']].get('leg')) or {}).get('nt'):
                fails.append('%s: the red-cross case needs a leg NinjaTrader does not run, %s is one it runs' % (tag, FT[P['otid']].get('leg')))
            if any(c.startswith('NT') and chr(0x2717) in c for c in (orow.get('chips') or [])):
                fails.append('%s: red NT cross on leg(s) NinjaTrader does not run: %s' % (tag, FT[P['otid']].get('leg')))
            if (rmo.get('Cum $') or (None,))[0] != '—':
                fails.append('%s: the open trade has a CUM (%r): it is in no total yet' % (tag, rmo.get('Cum $')))
        # -- a strategy outside the book (NOT BOOK) with the chip variants NT approx and NT cross: the same three chips, no hue in MONO
        cp = st.get('chips') or {}
        for key, glyph in (('blue', chr(0x2248)), ('amber', chr(0x2717))):
            s_ = cp.get(key) or {}
            if not s_.get('clicked') or not s_.get('exists'):
                fails.append('%s: a click on the row of %s (a strategy outside the book) did not open the NT8 trade panel' % (tag, P[key]))
                continue
            says('a strategy outside the book (%s chip)' % key, s_, P[key])
            if s_.get('tag') != 'NOT BOOK':
                fails.append('%s: the panel of a trade outside the book is tagged %r, expected NOT BOOK' % (tag, s_.get('tag')))
            if len(s_.get('chips') or []) != 3 or glyph not in (s_['chips'][1] if len(s_.get('chips') or []) > 1 else ''):
                fails.append('%s: the %s chip variant should read NT %s in the panel (%r)' % (tag, key, glyph, s_.get('chips')))
            if (_rowmap(s_).get('Cum $') or (None,))[0] != chr(0x2014):
                fails.append('%s: a trade outside the book has a CUM (%r): it is in no total' % (tag, _rowmap(s_).get('Cum $')))
            if cfg['theme'] == 'mono':
                hue = s_.get('hue') or {}
                if (hue.get('checked') or 0) < 40 or hue.get('bad'):
                    fails.append('%s: in MONO the panel of the %s chip variant carries a colour with a hue (%s colours read): %s'
                                 % (tag, key, hue.get('checked'), '; '.join(hue.get('bad') or [])))
        # -- closed again: nothing left in the page, the page exactly as big as before
        rmm = st.get('room') or {}
        room('at the end', rmm.get('g'))
        if rmm.get('id') is not None:
            fails.append('%s: the board still says trade %r is open after the panel was closed' % (tag, rmm.get('id')))
        # -- the trade leaves the board rows: the panel closes by itself; leaving the board closes it too
        gn = st.get('gone') or {}
        if not gn.get('sw') or not gn.get('opened') or not gn.get('opened3') or not gn.get('pill'):
            fails.append('%s: the leave-the-list test could not run (switch %s, opened %s / %s, range pill %s)' % (tag, gn.get('sw'), gn.get('opened'), gn.get('opened3'), gn.get('pill')))
        else:
            ao = gn.get('afterOff') or {}
            if ao.get('listed') or ao.get('open') or ao.get('id') is not None or (ao.get('g') or {}).get('nodes'):
                fails.append('%s: the panel did not close when its trade left the list (strategy switched off: listed %s, open %s, id %r)'
                             % (tag, ao.get('listed'), ao.get('open'), ao.get('id')))
            if not (gn.get('back') or {}).get('listed') or (gn.get('back') or {}).get('open'):
                fails.append('%s: switching the strategy back on should list its trades again and leave no panel (%r)' % (tag, gn.get('back')))
            ar = gn.get('afterRange') or {}
            if ar.get('listed') or ar.get('open') or ar.get('id') is not None:
                fails.append('%s: the panel did not close when its trade left the range (TODAY: listed %s, open %s, id %r)' % (tag, ar.get('listed'), ar.get('open'), ar.get('id')))
        lv = st.get('leave') or {}
        if not lv.get('opened'):
            fails.append('%s: the leave-the-board test could not open a panel' % tag)
        elif lv.get('open') or lv.get('id') is not None:
            fails.append('%s: leaving the NT8 board did not close its trade panel (open %s, id %r)' % (tag, lv.get('open'), lv.get('id')))
        elif not (lv.get('back') or {}).get('frame'):
            fails.append('%s: the NT8 board did not come back after the leave test' % tag)
        room('after the whole run', pn.get('end'))
    # the panel at every width of the sweep, with the page itself never scrolling sideways, open or closed
    for w_px in WIDTHS:
        for view in WIDTH_VIEWS:
            nm = 'wid-%d-%s' % (w_px, view)
            pw = (cases.get(nm) or {}).get('pw') or {}
            if not pw or pw.get('err') or not pw.get('exists'):
                fails.append('%s: the trade panel did not open from a row at this width (%s)' % (nm, pw.get('err') or 'no panel'))
                continue
            wmode = 'sheet' if w_px <= 600 else 'side'
            if pw.get('mode') != wmode:
                fails.append('%s: the panel mode is %r at %d px, expected %r' % (nm, pw.get('mode'), w_px, wmode))
            g1, g2 = pw.get('g') or {}, pw.get('g1') or {}
            if (g1.get('sw') or 0) > (g1.get('vw') or 0):
                fails.append('%s: the page scrolls sideways at %d px with the trade panel open (scrollWidth %s > %s)' % (nm, w_px, g1.get('sw'), g1.get('vw')))
            if (g2.get('sw') or 0) > (g2.get('vw') or 0) or g2.get('nodes'):
                fails.append('%s: after the panel closed the page scrolls sideways (%s > %s) or %s node(s) are left' % (nm, g2.get('sw'), g2.get('vw'), g2.get('nodes')))
            rc = pw.get('rect') or {}
            if (rc.get('l') or 0) < 0 or (rc.get('r') or 0) > (g1.get('vw') or 0) + 1 or pw.get('bodyWide'):
                fails.append('%s: the panel does not fit the window at %d px (left %s, right %s, window %s)' % (nm, w_px, rc.get('l'), rc.get('r'), g1.get('vw')))
    # LEDGER step 9 follow-up: the bars of a trade are cached under the trade's own id. Every chart the page DREW (the CHART pill viewer, the
    # OPEN N CHARTS gallery) after a chip, a search, a LIST | TABLE switch and a header re-sort must have its price axis on that trade's own level
    ckr = cases.get('chartkey') or {}
    ck = ckr.get('ckey') or {}
    if ckr.get('call') == 'OK':
        steps = ck.get('steps') or []
        pills = [s for s in steps if s.get('kind') == 'pill']
        gals = [s for s in steps if s.get('kind') == 'gallery']
        if ck.get('err') or not steps:
            fails.append('chartkey: the bars-key run did not finish: %s' % (ck.get('err') or 'no readout'))
        else:
            if len(pills) < 9 or len(gals) != 4 or not ck.get('req'):
                fails.append('chartkey: the run is too small to say anything (%d CHART pills, %d galleries, %s get_bars requests)'
                             % (len(pills), len(gals), ck.get('req')))
            if ck.get('sorted') == ck.get('all') or (ck.get('orb') or [None])[0] == (ck.get('all') or [None])[0]:
                fails.append('chartkey: the fixture no longer moves a trade to another place in the list on a header sort or a chip (%s / %s / %s)'
                             % (ck.get('all'), ck.get('sorted'), ck.get('orb')))
            for s in pills:
                if not s.get('pill'):
                    fails.append('chartkey: %s - the row of %s has no CHART pill' % (s.get('n'), s.get('id')))
                    continue
                # the platform opened for THIS trade, on its market, and names it; closed again before the next one
                pl = s.get('plat') or {}
                want_l = '%s %s' % ('SHORT' if pl.get('side') == 'short' else 'LONG', pl.get('want'))
                if pl.get('asked') != s.get('id') or not pl.get('open') or not pl.get('shut') or not pl.get('syms') or set(pl['syms']) != set([pl.get('want')]):
                    fails.append('chartkey: %s - the CHART pill of %s did not open the chart platform on its trade and market (%r)' % (s.get('n'), s.get('id'), pl))
                elif pl.get('lib') and (not (pl.get('bar') or '').replace('\u25c0 PREV', '').strip().startswith(want_l) or ('%s %s' % (pl.get('et'), pl.get('ep'))) not in (pl.get('bar') or '')
                                        or ('%s / %s' % (pl.get('at'), pl.get('of'))) not in (pl.get('bar') or '') or not pl.get('nx')):
                    fails.append('chartkey: %s - the chart platform does not name the trade of %s (%s, %s at %s, %s / %s, PREV / NEXT): %r'
                                 % (s.get('n'), s.get('id'), want_l, pl.get('et'), pl.get('ep'), pl.get('at'), pl.get('of'), pl.get('bar')))
                if not s.get('svg'):
                    fails.append('chartkey: %s - with ?oldchart=1 the CHART pill of %s opened no chart' % (s.get('n'), s.get('id')))
                elif not s.get('ok'):
                    fails.append('chartkey: %s - the CHART pill drew the bars of another trade: the chart of %s has a price axis of %s, its own bars sit at %s '
                                 '(the bars cache must be keyed by the trade id, never by its place in the list)'
                                 % (s.get('n'), s.get('id'), s.get('axis'), s.get('want')))
            for s in gals:
                tk = s.get('ticked') or []
                nc = len(s.get('cards') or [])
                if not s.get('btn') or len(tk) < 2:
                    fails.append('chartkey: %s - OPEN N CHARTS is missing or fewer than two trades are ticked (%s)' % (s.get('n'), tk))
                elif nc != len(tk):
                    fails.append('chartkey: %s - the OPEN N CHARTS gallery opened %d chart(s), exactly the %d ticked trades are expected (%s)' % (s.get('n'), nc, len(tk), tk))
                for c in (s.get('cards') or []):
                    if not c.get('svg'):
                        fails.append('chartkey: %s - the gallery card of %s drew no chart' % (s.get('n'), c.get('id')))
                    elif not c.get('ok'):
                        fails.append('chartkey: %s - the OPEN N CHARTS gallery drew the bars of another trade: the card of %s has a price axis of %s, its own bars '
                                     'sit at %s (the bars cache must be keyed by the trade id, never by its place in the list)'
                                     % (s.get('n'), c.get('id'), c.get('axis'), c.get('want')))
        for e in (ckr.get('errors') or []) + (ckr.get('uncaught') or []):
            fails.append('chartkey: a console error or an uncaught throw: %s' % e)

    s11_info = _judge_s11(cases, fixture, data, fails)
    s12_info = _judge_s12(cases, fixture, data, fails)
    keeps_info = _judge_keeps(cases, fixture, alt_index or index_path, fails)
    nt8_info = _judge_nt8(cases, fixture, fails)

    if fails:
        say('PAPERPROBE: FAIL')
        for f in fails:
            say('  - ' + f)
        return FAIL, out_lines

    # the board has a strategy list (shared ledgerListHtml rows); ?oldboards=1 draws the same board (case flag-paper2)
    say('PAPERPROBE: PASS (VERSION=%s, %d cases, strategy list %s rows, %s trade rows, %d trade panel cases, '
          '%d chart bars-key steps)'
          % (data.get('VERSION'), len(cases), len((cases.get('base') or {}).get('listRowInfo') or []),
             (cases.get('base') or {}).get('tradeRows'), len(PANEL_CASES), len(((cases.get('chartkey') or {}).get('ckey') or {}).get('steps') or [])))
    say('PAPERPROBE step 11: %s' % s11_info)
    say('PAPERPROBE step 12: %s' % s12_info)
    say('PAPERPROBE keeps G5-G8: %s' % keeps_info)
    say('PAPERPROBE NT8 board fix: %s' % nt8_info)
    say('PAPERPROBE book as-if: %d shadow rows in the one strategy list, %d book chips above it, a shadow switch drew %d solid line and moved hero / tiles / total by its $750, off = the account again, one-click book 30 on (+$1,050) / off' % tuple(_bka_ok or [0, 0, 0]))
    say('PAPERPROBE what-if colours + KPIs (v91.79): two shadow legs = two strokes, swatch = line, legend shadow mark, hover in colour, no KPI table and no LIVE / WHAT-IF buttons (board 183), the KPI maths on a fixture (DD 31.818%)')
    return PASS, out_lines


def _nt_expect(cfg, fixture):
    """NT8 board fix 10-09: what the FIRST token of the status sentence must read for a case, worked out from the bridge snapshot the case shows (its own
    window, else the fixture's) and the preflight roster it injects (meta/nt_preflight.expected, the watchdog's own list of what NinjaTrader should run;
    without one, every strategy the bridge lists). Returns (text, red, positions open)."""
    win = cfg.get('win') or {}
    B = win['_ntBridge'] if '_ntBridge' in win else fixture.get('ntBridge')
    Pf = win.get('_ntPreflight')
    exp = [str(x) for x in Pf['expected']] if isinstance(Pf, dict) and isinstance(Pf.get('expected'), list) and Pf['expected'] else None
    up = bool(B) and bool(B.get('up'))
    strats = list(B.get('strategies') or []) if up else []
    rt = [str(x.get('name') or '') for x in strats if str(x.get('state')) == 'Realtime']
    n = len(exp) if exp else len(strats)
    run = len([x for x in exp if x in rt]) if exp else len(rt)
    pos = len(B.get('positions') or []) if up else 0
    # LEDGER UI r2 (item 42): 'NT 3 of 4 running · 1 open · checks clear' - the sentence lives in the title now
    if B is None:
        return 'NT no snapshot', True, 0
    if B.get('up') is False:
        return 'NT off', True, 0
    if not n:
        return 'NT idle', True, pos
    return 'NT %d/%d running' % (run, n), run < n, pos


def _health_expect(cards, has_cap):
    """NT8 board fix 10-09: the System health fold summary and the names its tooltip must give, from the warning chips on the page: the 10s capture check is
    bad when a chip starts 10s capture / Data feed, the others by the card their chip opens. N = 4 with a capture fold, else 3."""
    n = (1 if has_cap else 0) + 3
    bad = []
    if has_cap and any(re.match(r'^(10s capture|Data feed)', c.get('txt') or '') for c in cards):
        bad.append('10s capture')
    for key, name in (('nt', 'NinjaTrader'), ('recon', 'reconcile'), ('gate', 'gate audit')):
        if any(c.get('card') == key for c in cards):
            bad.append(name)
    return (('%d of %d need a look' % (len(bad), n)) if bad else ('all %d clear' % n)), bad


def _judge_s11(cases, fixture, data, fails):
    """LEDGER step 11 on NT8 PAPER (see the docstring): the fixed page order, the own folds, remembered open / closed, one set of breakpoints, the phone
    list top, MONO, ?oldboards=1 = the plain board. Returns the one line the PASS output prints."""
    import re as _re
    # what the fixture says the warning counts are (the newest report that carries a reconcile block, the newest report's fills log)
    rec_n = fills_n = None
    reps = fixture.get('reports') or []
    for r_ in reps:
        rc = r_.get('reconcile') if isinstance(r_, dict) else None
        if rc and (rc.get('legs') or rc.get('error')):
            rec_n = len(((rc.get('verdict') or {}).get('problems')) or [])
            break
    if reps and isinstance(reps[0].get('live'), dict):
        fills_n = len(reps[0]['live'].get('warnings') or [])
    n_orders = n_cases = n_fold_reads = 0
    p2_cases = [(nm, r) for nm, r in cases.items() if (r.get('s11') or {}).get('board')]
    if not p2_cases:
        fails.append('step 11: no case drew the NT8 board - the page order cannot be judged')
    for nm, r in p2_cases:
        s = r['s11']
        if s.get('err'):
            fails.append('%s: the step 11 readout threw -- %s' % (nm, str(s['err'])[:200]))
            continue
        if s.get('oldMarks'):
            fails.append('%s: markers of the removed previous board are in the page: %s' % (nm, ', '.join(s['oldMarks'])))
        if s.get('flagConst') not in (None, 'undefined'):
            fails.append('%s: LEDGER_OLDBOARDS is still a name in the page (typeof %s)' % (nm, s.get('flagConst')))
        n_cases += 1
        vw = s.get('vw') or 0
        sec = s.get('sec') or []
        ks = [x['k'] for x in sec]
        two = vw >= 1100
        tops = [x.get('top') for x in (r.get('statTiles') or [])]
        if two and tops and len(set(tops)) != 1:
            fails.append('%s: the KPI tiles are not ONE row at %s px wide (tops %s)' % (nm, vw, tops))
        order = [k for k in (SECTION_ORDER_WIDE if two else SECTION_ORDER) if not (nm == 'empty' and k == 'capture')]     # no report, no capture health block, no capture fold
        # LEDGER step 12: ONE markup order at every width (the frame's top block, its side panel, the rest); from 1100 px the list is the right-hand panel
        if ks != order:
            fails.append('%s: the page sections run %r, expected the fixed order %r at %d px' % (nm, ks, order, vw))
        else:
            vsec = [x for x in sec if not x.get('hid')]       # a section inside a closed fold (the System health children) has no box on the page
            byk = dict((x['k'], x) for x in vsec)
            lst = byk['list']
            if two:
                # from 1100 px (LEFT sidebar): the sidebar sections (hero .. reports) are stacked top to bottom in the left column; the chart and the
                # calendar sit side by side at the top of the main column, to the right of the sidebar; the trades run under both
                side_v = [x for x in vsec if x['k'] in SIDE_SECTIONS_WIDE]
                tp = [x['top'] for x in side_v]
                if any(b <= a for a, b in zip(tp, tp[1:])):
                    fails.append('%s: the sidebar sections are not stacked top to bottom in the fixed order at %d px (tops %r)' % (nm, vw, tp))
                side_r = max(x['left'] + x['w'] for x in side_v)
                main_l = min(byk[k]['left'] for k in ('chart', 'cal') if k in byk)
                if side_r > main_l + 1:
                    fails.append('%s: from 1100 px the sidebar must be the LEFT column, to the left of the chart and calendar (sidebar right edge %s, main column left %s)'
                                 % (nm, side_r, main_l))
                ch_, ca_, ki_ = byk.get('chart'), byk.get('cal'), byk.get('stats')
                # owner 11-30 (board 198): the KPI tiles are one row across the main column, above the chart AND the calendar, from the chart's left edge to the
                # calendar's right edge
                if not (ch_ and ca_ and ki_) or ki_['top'] + ki_['h'] > min(ch_['top'], ca_['top']) + 1 or abs(ki_['left'] - ch_['left']) > 12 \
                        or abs((ki_['left'] + ki_['w']) - (ca_['left'] + ca_['w'])) > 12:
                    fails.append('%s: from 1100 px the KPI tiles must be one row across the top, above the chart and the calendar (tiles %r, chart %r, calendar %r)' % (nm, ki_, ch_, ca_))
                if not (ch_ and ca_) or ca_['left'] < ch_['left'] + ch_['w'] - 1 or abs(ca_['top'] - ch_['top']) > 10:
                    fails.append('%s: from 1100 px the chart and the calendar must sit side by side at the same top (chart %r, calendar %r)' % (nm, ch_, ca_))
                tr_ = byk.get('trades')   # 8 px slack: the chart section carries a ~6 px top offset inside the top block (the trades list itself is judged against the top block box, 1 px, below)
                if not tr_ or not ch_ or not ca_ or tr_['top'] < max(ch_['top'] + ch_['h'], ca_['top'] + ca_['h']) - 8 or tr_['left'] < main_l - 1:
                    fails.append('%s: from 1100 px the trades must sit under the chart and the calendar, in the main column (trades %r)' % (nm, tr_))
                rl = s.get('rail') or {}
                if not rl or 'fixed' in (rl.get('pos'), rl.get('sidePos')):
                    fails.append('%s: the strategy list is missing or fixed at %d px (%r) - the sidebar box is sticky, never fixed' % (nm, vw, rl))
            else:
                # 12-31 (board 465): the range button stands in the chart's own bar, so it lies inside the chart section; every other section is stacked
                pi_, cs_ = byk.get('pills'), byk.get('chart')
                if pi_ and cs_ and (pi_['top'] < cs_['top'] - 1 or pi_['top'] + pi_['h'] > cs_['top'] + cs_['h'] + 1 or pi_['left'] < cs_['left'] - 1 or pi_['left'] + pi_['w'] > cs_['left'] + cs_['w'] + 1):
                    fails.append('%s: the range button is not inside the chart section at %d px (button %r, chart %r)' % (nm, vw, pi_, cs_))
                at = [x['top'] for x in vsec if x['k'] != 'pills']
                if any(b <= a for a, b in zip(at, at[1:])):
                    fails.append('%s: the page sections are not stacked top to bottom in the fixed order at %d px (tops %r)' % (nm, vw, at))
            if any((x['h'] or 0) <= 0 for x in vsec):
                fails.append('%s: a page section is drawn with no height: %s' % (nm, ', '.join(x['k'] for x in vsec if (x['h'] or 0) <= 0)))
            if not all(x.get('inBoard') for x in sec):
                fails.append('%s: a page section sits outside the board (.p2rh)' % nm)
            n_orders += 1
        # the folds as drawn: exactly the status fold, the six own folds (System health with the four plumbing folds inside it, daily reports) and (below 1100 px) the strategy list fold
        folds = s.get('folds') or []
        fk = [f['k'] for f in folds]
        wantf = ['status'] + ([] if two else ['list']) + [k for k in OWN_FOLDS if not (nm == 'empty' and k == 'capture')]
        if sorted(fk) != sorted(wantf):
            fails.append('%s: the folds on the board read %r, expected %r at %d px' % (nm, sorted(fk), sorted(wantf), vw))
        seeded = nm in ('reports-open',) or any(k[:6] == 'el_lg_' and k[6:-4] in S11_KEYS for k in ((CASE_CFG.get(nm) or {}).get('ls') or {}))
        for f in folds:
            k = f['k']
            tag = '%s: the %s fold' % (nm, k)
            sm = (f.get('sum') or '').strip()
            if not sm:
                fails.append('%s has no summary line' % tag)
            else:
                if _re.search(r'undefined|NaN|\[object|[<>]|&[a-z#0-9]+;', sm):
                    fails.append('%s summary has stray markup or a bad value: %r' % (tag, sm))
                # the left sidebar is 264 px wide, so a summary that ellipsizes in it is expected (from 1100 px, folds inside [data-lgframe-side])
                if f.get('clip') and k != 'status' and not (two and f.get('inSide')):
                    fails.append('%s summary is cut off at %d px: %r' % (tag, vw, sm))
            if k == 'status':
                if (f.get('sumH') or 0) > 34:
                    fails.append('%s sentence is %s px tall - it may wrap to two lines (34 px) and no more' % (tag, f.get('sumH')))
            elif (f.get('sumH') or 0) > 20:
                fails.append('%s summary is %s px tall - the summary must stay on one line (20 px or less)' % (tag, f.get('sumH')))
            if (f.get('hdH') or 0) > 60:
                fails.append('%s header is %s px tall' % (tag, f.get('hdH')))
            if not f.get('inSec'):
                fails.append('%s sits outside the board' % tag)
            if not f.get('bodyLen') and k not in ('list',):
                fails.append('%s has an empty body (nothing in it to show when it opens)' % tag)
            if not seeded:
                want_open = 'true' if (k == 'list' and vw > 600) else 'false'
                if f.get('exp') != want_open or (f.get('hidden') is not (want_open == 'false')):
                    fails.append('%s is %s to start with (aria-expanded=%r, body hidden=%r), expected %s' % (
                        tag, 'open' if f.get('exp') == 'true' else 'closed', f.get('exp'), f.get('hidden'), 'open' if want_open == 'true' else 'closed'))
            # NT8 board fix 10-09: the four plumbing folds sit INSIDE the System health fold, nothing else is nested
            want_par = 'health' if k in HEALTH_KIDS else None
            if f.get('par') != want_par:
                fails.append('%s sits inside the %r fold, expected %s' % (tag, f.get('par'), ('the %r fold' % want_par) if want_par else 'no other fold'))
            if k == 'health':
                w_sum, w_bad = _health_expect(s.get('warnCards') or [], 'capture' in fk)
                if sm != w_sum:
                    fails.append('%s summary reads %r, expected %r (the warning chips on the page: %r)' % (tag, sm, w_sum, [c.get('txt') for c in (s.get('warnCards') or [])]))
                w_tip = f.get('tip') or ''
                if (w_bad and not all(b in w_tip for b in w_bad)) or (not w_bad and 'clear' not in w_tip.lower()):
                    fails.append('%s tooltip does not name %s: %r' % (tag, ', '.join(w_bad) if w_bad else 'the all-clear', w_tip))
            n_fold_reads += 1
        # the status header row (v91.72, owner 11-21 'one status line'): the sentence, the auto-recover switch and the refresh icon share ONE row
        # whenever they fit; the switch + refresh may drop under the sentence only when the row is too narrow for both (night-mode words), never
        # overlap it, and the refresh icon always ends at the right of the row
        sr = s.get('statusRow') or {}
        hd_, act_, row_, rf_ = sr.get('hd'), sr.get('act'), sr.get('row'), sr.get('rf')
        _night = 'night' in ((s.get('wdsw') or {}).get('txt') or '') or 'NT8 off' in ((s.get('wdsw') or {}).get('txt') or '')
        if not (hd_ and act_ and row_ and rf_):
            fails.append('%s: the status header row could not be measured (%r)' % (nm, sr))
        else:
            same_row = act_['top'] < hd_['bottom'] - 2
            if same_row and act_['left'] < hd_['right'] - 2:
                fails.append('%s: at %d px the auto-recover switch / refresh overlap the status sentence (sentence ends %s, switch starts %s)' % (nm, vw, hd_['right'], act_['left']))
            if rf_['right'] < row_['right'] - 20:
                fails.append('%s: at %d px REFRESH must sit at the right of its row (REFRESH ends at %s, the row at %s)' % (nm, vw, rf_['right'], row_['right']))
            if not _night and (row_.get('h') or 0) > 44:
                fails.append('%s: at %d px the status line is %s px tall - one line expected (44 px or less)' % (nm, vw, row_.get('h')))
        # the status summary is ONE plain sentence of whole tokens (NT8 board fix 10-09), each judged from the case's own bridge: how many of the strategies
        # NinjaTrader should run are Realtime (red when there is none or fewer), then "K positions open" when something is open, then ONE warning token (the
        # number of warning chips) or "all checks clear". The per-warning detail lives in the status fold tooltip and in the chips of its body.
        st = [f for f in folds if f['k'] == 'status']
        if st:
            st = st[0]
            tok = st.get('tok') or []
            wcs = s.get('warnChips') or []
            nt_txt, nt_bad, n_pos = _nt_expect(CASE_CFG.get(nm) or {}, fixture)
            want_tok = [nt_txt]
            if n_pos:
                want_tok.append('\u00b7 %d open' % n_pos)
            want_tok.append(('\u00b7 %d check%s' % (len(wcs), '' if len(wcs) == 1 else 's')) if wcs else '\u00b7 all clear')
            got_tok = [t['t'] for t in tok]
            if got_tok != want_tok:
                fails.append('%s: the status sentence reads %r, expected the tokens %r (%d warning chip(s))' % (nm, got_tok, want_tok, len(wcs)))
            elif tok:
                cls = [(t.get('c') or '').split() for t in tok]
                if 'p2st-nt' not in cls[0]:
                    fails.append('%s: the first token of the status sentence is not the NinjaTrader count (class %r)' % (nm, cls[0]))
                elif nt_bad and 'p2st-bad' not in cls[0]:
                    fails.append('%s: the NinjaTrader count must be red (p2st-bad) when %r - it is not (class %r)' % (nm, nt_txt, cls[0]))
                elif not nt_bad and 'p2st-bad' in cls[0]:
                    fails.append('%s: the NinjaTrader count must not be red when %r (class %r)' % (nm, nt_txt, cls[0]))
                warn_n = len([c for c in cls if 'p2st-warn' in c])
                if warn_n != (1 if wcs else 0):
                    fails.append('%s: %d warning token(s) (p2st-warn) in the status sentence for %d warning chip(s), expected %d' % (nm, warn_n, len(wcs), 1 if wcs else 0))
            if any((t.get('line') or 1) > 2 for t in tok):
                fails.append('%s: the status sentence runs onto a third line at %d px: %r' % (nm, vw, [t['t'] for t in tok if (t.get('line') or 1) > 2]))
            if any(t.get('fit') is False for t in tok):
                fails.append('%s: a token of the status sentence is cut by the edge of its box at %d px (right or bottom edge): %r (over by %s px, the box is %s px wide)'
                             % (nm, vw, [t['t'] for t in tok if t.get('fit') is False], [t.get('over') for t in tok if t.get('fit') is False], tok[0].get('boxW')))
            # the warning counts are in the tooltip of the status fold header and in the chips of its body
            stip = st.get('tip') or ''
            if nm == 'paper2' or nm.startswith('s11-') and 'mono' not in nm and nm != 's11-watchdog':
                if rec_n is not None:
                    if not _re.search(r'Reconcile: %d problems?\b' % rec_n, stip):
                        fails.append('%s: the status tooltip lost the reconcile warning count (%d problems in the fixture): %r' % (nm, rec_n, stip))
                    if not any(_re.search(r'Reconcile: %d problems?\b' % rec_n, c) for c in wcs):
                        fails.append('%s: the status chips lost the reconcile warning count (%d problems in the fixture): %r' % (nm, rec_n, wcs))
                if fills_n:
                    if not _re.search(r'Fills log: %d warnings?\b' % fills_n, stip):
                        fails.append('%s: the status tooltip lost the fills log warning count (%d in the fixture): %r' % (nm, fills_n, stip))
                    if not any(_re.search(r'Fills log: %d warnings?\b' % fills_n, c) for c in wcs):
                        fails.append('%s: the status chips lost the fills log warning count (%d in the fixture): %r' % (nm, fills_n, wcs))
        # REFRESH stays on the page line, never inside a closed fold
        rf = s.get('refresh')
        if not rf or rf.get('n') != 1:
            fails.append('%s: the board must have exactly one REFRESH button (%r)' % (nm, rf))
        elif rf.get('inFold') or not rf.get('vis') or (rf.get('right') or 0) > vw:
            fails.append('%s: REFRESH is folded away or off the page (%r)' % (nm, rf))
        # one set of breakpoints
        bp = s.get('bp') or {}
        if not bp.get('n'):
            fails.append('%s: the breakpoint scan saw no media rule of the board (the scan has gone blind)' % nm)
        elif [b_ for b_ in (bp.get('bad') or []) if b_ not in BP_KNOWN]:
            fails.append('%s: the board has media or container rules at widths outside the house set %s: %s' % (nm, HOUSE_WIDTHS, '; '.join(sorted(set(b_ for b_ in bp['bad'] if b_ not in BP_KNOWN))[:4])))
        # the calendar default is the house number: closed up to 600 px, open above (a stored choice overrides it)
        if not any(k == 'el_lg_cal_nt8b' for k in ((CASE_CFG.get(nm) or {}).get('ls') or {})) and s.get('calOpen') is not None and nm not in ('stats-open',):
            wantc = 'true' if vw > 600 else 'false'
            if s.get('calOpen') != wantc:
                fails.append('%s: the calendar fold is %r at %d px, expected %r (open above 600 px, closed up to it - the house number)' % (nm, s.get('calOpen'), vw, wantc))
        # the keeps are all still there
        kp = s.get('keeps') or {}
        # the strategy list controls are on every board; the trade list controls are on every board that lists trades (a range with none has no tick boxes)
        miss = [k for k in ('base', 'kind', 'fam', 'sort', 'sw') if not kp.get(k)]
        if not nm.startswith('range-'):
            miss += [k for k in ('openBtn', 'allCharts', 'frame') if not kp.get(k)]
            if kp.get('rows') and not kp.get('ticks'):
                miss.append('ticks')
        if miss:
            fails.append('%s: something the board keeps is gone: %s (%r)' % (nm, ', '.join(miss), kp))
    # -- the width set: the order held at every width of the sweep
    for w_px in WIDTHS:
        for view in WIDTH_VIEWS:
            r = cases.get('wid-%d-%s' % (w_px, view)) or {}
            if not (r.get('s11') or {}).get('sec'):
                fails.append('wid-%d-%s: no page order readout' % (w_px, view))
                continue
            # the owner's acceptance test at 1690 px: the OPEN calendar panel ends above y=1000 from the top of the board
            if w_px != CAL_FOLD_W:
                continue
            _cal = ([e for e in ((r.get('s11') or {}).get('sec') or []) if e.get('k') == 'cal'] or [None])[0]
            if not _cal:
                fails.append('wid-%d-%s: no calendar section to measure the fold test on' % (w_px, view))
                continue
            _bot = (_cal.get('top') or 0) + (_cal.get('h') or 0)
            print('    [cal fold] NT8 PAPER wid-%d-%s: the calendar section runs %s-%s px from the top of the board (limit %s)'
                  % (w_px, view, _cal.get('top'), _bot, CAL_FOLD_MAX))
            if (_cal.get('h') or 0) < 120:
                fails.append('wid-%d-%s: the calendar is not open, so the fold test measures nothing (height %spx)' % (w_px, view, _cal.get('h')))
            elif _bot > CAL_FOLD_MAX:
                fails.append('wid-%d-%s: the open calendar ends %spx from the top of the board, past the %spx fold the owner reads at '
                             '1690x1263' % (w_px, view, _bot, CAL_FOLD_MAX))
    # -- the folds open on a click, show their content, close again and store the choice
    n_folds_run = 0
    for nm in ('s11-laptop', 's11-phone', 's11-tablet'):
        r = cases.get(nm) or {}
        f = r.get('s11f') or {}
        if not f or f.get('err'):
            fails.append('%s: the fold run did not finish (%s)' % (nm, str(f.get('err'))[:200]))
            continue
        two = ((r.get('s11') or {}).get('vw') or 0) >= 1100
        wantf = ['status'] + ([] if two else ['list']) + OWN_FOLDS
        fl = f.get('folds') or {}
        if sorted(fl) != sorted(wantf):
            fails.append('%s: the fold run saw %r, expected %r' % (nm, sorted(fl), sorted(wantf)))
        for k in wantf:
            o = fl.get(k) or {}
            tag = '%s: the %s fold' % (nm, k)
            if not o.get('btn'):
                fails.append('%s has no header button to click' % tag)
                continue
            n_folds_run += 1
            if o.get('closed') != 'false' or not o.get('closedHidden'):
                fails.append('%s did not close on a click from its start state (aria-expanded=%r, body hidden=%r)' % (tag, o.get('closed'), o.get('closedHidden')))
            if o.get('exp') != 'true' or o.get('hidden'):
                fails.append('%s: a click did not open it (aria-expanded=%r, body hidden=%r)' % (tag, o.get('exp'), o.get('hidden')))
                continue
            if not o.get('len') or not o.get('vis'):
                fails.append('%s opened with nothing to see in it (text %s chars, drawn: %s)' % (tag, o.get('len'), o.get('vis')))
            if o.get('ls') != '1' or o.get('lsClosed') not in (None, '0') or o.get('lsBack') != '0':
                fails.append('%s: the choice is not stored in localStorage (closed %r, open %r, closed again %r)' % (tag, o.get('lsClosed'), o.get('ls'), o.get('lsBack')))
            if o.get('back') != 'false' or not o.get('backHidden'):
                fails.append('%s: a second click did not close it again (aria-expanded=%r, body hidden=%r)' % (tag, o.get('back'), o.get('backHidden')))
        so = fl.get('status') or {}
        if so.get('chips') is not None:
            if (so.get('chipsVis') or 0) < 3 or so.get('chipsVis') != so.get('chips'):
                fails.append('%s: the status fold opened with %s of %s chips drawn' % (nm, so.get('chipsVis'), so.get('chips')))
            if not so.get('warn') or so.get('warnVis') != so.get('warn'):
                fails.append('%s: the status fold opened with %s of %s warning chips drawn' % (nm, so.get('warnVis'), so.get('warn')))
        wo = f.get('warnOpens') or {}
        if wo.get('exp') != 'true' or wo.get('hidden') or wo.get('ls') != '1':
            fails.append('%s: a warning chip did not open the card that explains it (%r)' % (nm, wo))
        if wo.get('hExp') != 'true' or wo.get('hHidden') or wo.get('hLs') != '1' or not wo.get('shown'):
            fails.append('%s: a warning chip did not open the System health fold round the card it explains - the card stays hidden inside a closed fold (%r)' % (nm, wo))
        for k in ('more', 'cal'):
            o = f.get(k) or {}
            if k == 'cal' and not o.get('btn'):
                continue   # owner 11-18: no calendar fold row from 1100 px (always open)
            if not o.get('btn') or o.get('exp') != 'true' or o.get('hidden') or not o.get('len') or not o.get('vis') or o.get('back') != 'false':
                fails.append('%s: the %s fold does not open on a click and show its content (%r)' % (nm, k, o))
    # -- remembered across a real reload, on a laptop and on a phone
    for tag, nm in (('lap', 'laptop'), ('pho', 'phone')):
        r = (data.get('s11reload') or {}).get(tag) or {}
        t = 'reload run (%s)' % nm
        if not r or r.get('err'):
            fails.append('%s did not finish: %s' % (t, str(r.get('err') or 'no readout')[:200]))
            continue
        for key in ('seed1', 'seed2', 'seed3'):
            if r.get(key) != 'OK':
                fails.append('%s: the board did not draw (%s: %s)' % (t, key, r.get(key)))
        for key in ('err1', 'err2'):
            for e in (r.get(key) or {}).get('errors', []) + (r.get(key) or {}).get('uncaught', []):
                fails.append('%s: a console error or an uncaught throw after a reload: %s' % (t, e[:160]))
        keys = sorted((r.get('start') or {}).keys())
        want_keys = sorted(['status'] + ([] if tag == 'lap' else ['list']) + OWN_FOLDS)
        if keys != want_keys:
            fails.append('%s: the folds on the fresh page read %r, expected %r' % (t, keys, want_keys))
        shut = dict((k, 'false') for k in want_keys)
        shown = dict((k, 'true') for k in want_keys)
        if r.get('start') != shut:
            fails.append('%s: the folds do not start closed on a fresh browser (%r)' % (t, r.get('start')))
        if r.get('opened') != shown:
            fails.append('%s: clicking every fold did not open them all (%r)' % (t, r.get('opened')))
        elif any(v != '1' for v in (r.get('lsOpened') or {}).values() if v is not None) or not any((r.get('lsOpened') or {}).values()):
            fails.append('%s: an opened fold was not written to localStorage (%r)' % (t, r.get('lsOpened')))
        if r.get('afterReload') != shown:
            fails.append('%s: after a reload the folds opened before it are not open (%r) - open / closed is not remembered' % (t, r.get('afterReload')))
        if r.get('closed') != shut:
            fails.append('%s: clicking every open fold did not close them all (%r)' % (t, r.get('closed')))
        if r.get('afterReload2') != shut:
            fails.append('%s: after a reload the folds closed before it are not closed (%r) - open / closed is not remembered' % (t, r.get('afterReload2')))
    # -- MONO: nothing the step drew has a hue
    for nm in ('s11-mono-laptop', 's11-mono-phone', 'mono-needs'):
        r = cases.get(nm) or {}
        hu = r.get('s11m') or {}
        if hu.get('err'):
            fails.append('%s: the colour scan threw -- %s' % (nm, str(hu['err'])[:200]))
        elif hu.get('theme') != 'mono' or not hu.get('checked') or not hu.get('roots'):
            fails.append('%s: the MONO colour scan looked at nothing (%r)' % (nm, hu))
        elif hu.get('bad'):
            fails.append('MONO has a hue in what steps 11 and 12 drew (%s, %d colours checked): %s' % (nm, hu['checked'], '; '.join(hu['bad'])))
        s = r.get('s11') or {}
        if any(f.get('exp') != 'true' for f in (s.get('folds') or [])):
            fails.append('%s: the MONO run must have every fold open (%r)' % (nm, [(f['k'], f.get('exp')) for f in (s.get('folds') or [])]))
    # -- the phone: the trade list is no lower than before the step
    g = (cases.get('phone375') or {}).get('tlGeo') or {}
    phone_top = None
    if g.get('frameTop') is not None and g.get('boardTop') is not None:
        phone_top = g['frameTop'] - g['boardTop']
        if phone_top > S11_PHONE_LIST_TOP:
            fails.append('phone375: the trade list starts %d px under the board top; it was %d before step 11 - it must not grow' % (phone_top, S11_PHONE_LIST_TOP))
    # -- the keeps that need a bridge with a watchdog: the auto-recover switch sits in the status fold header next to REFRESH (NT8 board fix 10-09), never in the fold body
    wcase = (cases.get('s11-watchdog') or {}).get('s11') or {}
    wd = wcase.get('keeps') or {}
    if not wd.get('wd') or not wd.get('wdInAct') or wd.get('wdInBody'):
        fails.append('s11-watchdog: the auto-recover switch is not in the status fold header next to REFRESH, or it is back inside the fold body (%r)' % wd)
    stf = [f for f in (wcase.get('folds') or []) if f['k'] == 'status']
    wtip, wbody = ((stf[0].get('tip') or ''), (stf[0].get('bodyTxt') or '')) if stf else ('', '')
    if '1 / 1 live' not in wtip or 'gate up' not in wtip or '1 / 1 live' not in wbody or 'Gate up' not in wbody:
        fails.append('s11-watchdog: the status fold does not carry the NinjaTrader states (live count, gate): tooltip %r, body chips %r' % (wtip[-90:], wbody[:110]))
    # -- ?oldboards=1 draws the same board as the plain page: the same css and the same markup tree (text is left out: it carries the age of a report)
    pd_ = ((cases.get('paper2') or {}).get('s11') or {}).get('dig') or {}
    o = ((cases.get('flag-paper2') or {}).get('s11') or {}).get('dig') or {}
    if not pd_ or not o:
        fails.append('flag-paper2: no digest of the board to compare with the plain page (plain %s, ?oldboards=1 %s)' % (bool(pd_), bool(o)))
    else:
        if o.get('css') != pd_.get('css'):
            fails.append('flag-paper2: the css behind ?oldboards=1 is not the plain page css (digest %s, %d chars; plain %s, %d chars)'
                         % (o.get('css'), o.get('cssLen'), pd_.get('css'), pd_.get('cssLen')))
        if o.get('tree') != pd_.get('tree'):
            a_, b_ = pd_.get('lines') or [], o.get('lines') or []
            where = next((i for i in range(max(len(a_), len(b_)))
                          if (a_[i] if i < len(a_) else None) != (b_[i] if i < len(b_) else None)), None)
            fails.append('flag-paper2: the markup tree behind ?oldboards=1 is not the plain page tree (digest %s, %d elements; plain %s, %d elements; heights of calendar, chart, bar, line list: flag %r, plain %r)%s'
                         % (o.get('tree'), o.get('treeN'), pd_.get('tree'), pd_.get('treeN'), o.get('fit'), pd_.get('fit'),
                            '' if where is None else ('; first difference at element %d: plain %r, flag %r (the element before it: %r)'
                                                      % (where, a_[where] if where < len(a_) else None,
                                                         b_[where] if where < len(b_) else None,
                                                         a_[where - 1] if 0 < where <= len(a_) else None))))
    return ('%d cases in the fixed page order (%d own folds + status + list), %d fold clicks run, remembered across a real reload (laptop + phone), house widths seen %s, '
            'phone list top %s px (was %d), ?oldboards=1 board = plain board (css %s, tree %s, %s elements)'
            % (n_orders, len(OWN_FOLDS), n_folds_run, '/'.join(str(int(x)) for x in sorted(set(
                px for n_, r_ in p2_cases for px in (((r_.get('s11') or {}).get('bp') or {}).get('widths') or [])))), phone_top, S11_PHONE_LIST_TOP,
               o.get('css'), o.get('tree'), o.get('treeN')))


def _judge_nt8(cases, fixture, fails):
    """NT8 BOARD FIX 2026-10-09 (see the docstring): the NEEDS YOU banner, the NinjaTrader count in the status sentence, the auto-recover switch on the status
    line (ON / OFF in words, night mode on a laptop and on a phone). Every expectation comes from the case's own window and the fixture, never from a
    number kept here. Returns the line the PASS output prints."""
    import re as _re
    n_ban = n_none = 0

    def _short(name):
        return _re.sub(r'^ENGUQ.*$', 'ENGU-Q', _re.sub(r'^EdgeLog', '', str(name or '')))

    # -- the NEEDS YOU banner: one on a board whose bridge holds something back, directly between the hero and the status line (the page-order judge measures that),
    #    one line per held item - its short name, the record's own reason when it gives one - and none when held_back is empty or missing
    for nm, r in cases.items():
        s = r.get('s11') or {}
        if not s.get('board') or s.get('err'):
            continue
        win = (CASE_CFG.get(nm) or {}).get('win') or {}
        B = win['_ntBridge'] if '_ntBridge' in win else fixture.get('ntBridge')
        hb = (B or {}).get('held_back')
        held = [h for h in hb if isinstance(h, dict)] if isinstance(hb, list) else []
        if (s.get('needsN') or 0) != (1 if held else 0):
            fails.append('%s: %s NEEDS YOU banner(s) on the board, expected %d (the bridge holds back %d item(s))' % (nm, s.get('needsN'), 1 if held else 0, len(held)))
            continue
        if not held:
            n_none += 1
            continue
        n_ban += 1
        nd = s.get('needs') or {}
        if nd.get('role') != 'alert' or nd.get('key') != 'NEEDS YOU' or (nd.get('box') or {}).get('h', 0) <= 0:
            fails.append('%s: the NEEDS YOU banner is not a visible alert titled NEEDS YOU (role %r, title %r, box %r)' % (nm, nd.get('role'), nd.get('key'), nd.get('box')))
        lines = nd.get('lines') or []
        want_short = [_short(h.get('strategy')) for h in held]
        if [l.get('held') for l in lines] != want_short or (nm == 'needs-you' and want_short != NT8_HELD_SHORT):
            fails.append('%s: the NEEDS YOU banner has a line for %r, expected one line per held item, by short name %r' % (nm, [l.get('held') for l in lines], want_short))
        else:
            for h, l in zip(held, lines):
                txt = l.get('txt') or ''
                if h.get('reason') and h['reason'] not in txt:
                    fails.append('%s: the NEEDS YOU line for %s does not carry the reason of the record %r: %r' % (nm, l['held'], h['reason'], txt))
                if not h.get('reason') and l['held'] not in txt:
                    fails.append('%s: the NEEDS YOU line for %s (no reason given) does not name it: %r' % (nm, l['held'], txt))

    # -- the NinjaTrader count, the first token of the status sentence (every case is judged against its own bridge in the page-order judge; these are the
    #    four named by the owner's rules, with the words written out here so that a wrong recomputation cannot hide a wrong board)
    def _tok(nm):
        st = [f for f in ((cases.get(nm) or {}).get('s11') or {}).get('folds') or [] if f['k'] == 'status']
        return (st[0].get('tok') or []) if st else []
    for nm, want_txt, want_bad, want_pos in (
            ('nt-count-partial', 'NT 1/2 running', True, '\u00b7 1 open'),
            ('nt-count-all', 'NT 2/2 running', False, None),
            ('nt-down', 'NT off', True, None),
            ('nt-none', 'NT no snapshot', True, None),
            ('paper2', 'NT idle', True, None)):
        tok = _tok(nm)
        if not tok or tok[0]['t'] != want_txt:
            fails.append('%s: the NinjaTrader count in the status sentence reads %r, expected %r' % (nm, tok[0]['t'] if tok else None, want_txt))
            continue
        red = 'p2st-bad' in (tok[0].get('c') or '').split()
        if red != want_bad:
            fails.append('%s: the NinjaTrader count %r %s (class %r)' % (nm, want_txt, 'must be red (p2st-bad) and is not' if want_bad else 'must not be red and is', tok[0].get('c')))
        pos = [t['t'] for t in tok if re.search(r'\d+ open$', t['t'])]
        if pos != ([want_pos] if want_pos else []):
            fails.append('%s: the open positions in the status sentence read %r, expected %r' % (nm, pos, [want_pos] if want_pos else []))

    # -- the auto-recover switch sits on the status line, visible with every fold closed, and says its state in words; night mode adds the words for it
    for nm, word in (('s11-watchdog', 'ON'), ('wd-off', 'OFF'), ('wd-night', 'ON'), ('wd-night-phone', 'ON')):
        r = cases.get(nm) or {}
        s = r.get('s11') or {}
        w = s.get('wdsw')
        if not w or w.get('n') != 1 or not w.get('vis') or not w.get('inStatusAct') or w.get('statusOpen') != 'false' or not w.get('beforeRefresh'):
            fails.append('%s: the auto-recover switch is not on the status line - one switch, in the status header next to REFRESH, visible with every fold closed (%r)' % (nm, w))
            continue
        txt = w.get('txt') or ''
        if w.get('toggle') != ('on' if word == 'OFF' else 'off') or w.get('state') != word or not txt.startswith('Auto-recover ' + word):
            fails.append('%s: the auto-recover switch reads %r (state %r, offers to turn %r), expected "Auto-recover %s"' % (nm, txt, w.get('state'), w.get('toggle'), word))
        night, phone = nm.startswith('wd-night'), nm == 'wd-night-phone'
        lap_w, ph_w = 'NinjaTrader off for the night until 05:45', 'NT8 off till 05:45'
        if night and not phone and (lap_w not in txt or 'NT8 off' in txt):
            fails.append('%s: on a laptop the switch must say "%s" (it reads %r)' % (nm, lap_w, txt))
        if phone:
            if ph_w not in txt or 'off for the night' in txt:
                fails.append('%s: on a phone (375 px) the switch must say "%s" (it reads %r)' % (nm, ph_w, txt))
            g = r.get('geo') or {}
            if s.get('vw') != 375 or (g.get('scrollW') or 0) > (g.get('clientW') or 0):
                fails.append('%s: the page scrolls sideways at 375 px with night mode on (width %s, scrollWidth %s > clientWidth %s)'
                             % (nm, s.get('vw'), g.get('scrollW'), g.get('clientW')))
        if not night and ('off for the night' in txt or 'NT8 off' in txt):
            fails.append('%s: the auto-recover switch talks about night mode although the bridge has none on (%r)' % (nm, txt))
    return ('NEEDS YOU banner on %d board(s) and on none of %d others, the NinjaTrader count judged on 5 named cases, the auto-recover switch (ON / OFF / night laptop / night phone)'
            % (n_ban, n_none))


def _filters_expected(cfg):
    """LEDGER step 12: what the Filters row of the NT8 strategy list must say for a case, from the case's OWN settings (prefs, window), never off the
    page: (the summary tokens, the controls shown on). A sort the row has no control for (the probe sets it straight on the window) is None."""
    pr, wn = cfg.get('prefs') or {}, cfg.get('win') or {}
    kind = wn.get('_paperKind') or pr.get('paperKind') or 'ALL'
    fam = wn.get('_paperFam') or pr.get('paperFam') or 'ALL'
    base = bool(wn['_paperBaseOnly']) if wn.get('_paperBaseOnly') is not None else bool(pr.get('paperBaseOnly'))
    col, arrow = wn.get('_legSortCol'), (' \u25b2' if wn.get('_legSortDir') == 'asc' else ' \u25bc')
    sort = {'leg': 'Name' + arrow, 'net': 'Net' + arrow}.get(col) or ('Board order' if col in (None, 'board') else None)
    kind_l = {'ALL': 'Both', 'RAW': 'Raw', 'ML': 'ML'}.get(kind, kind)
    toks = [kind_l, 'All families' if fam == 'ALL' else fam, sort] + (['Baselines only'] if base else [])
    return toks, {'kind': kind_l, 'fam': 'All' if fam == 'ALL' else fam, 'sort': sort, 'base': 'true' if base else 'false'}


def _first_close_day(cfg, fixture):
    """The first day a trade of this case closed (the page's own rule: close_day, else the exit date with a weekend rolled to the Monday); '' on an empty board."""
    if (cfg.get('win') or {}).get('__empty'):
        return ''
    out = []
    for t in fixture['trades'] + (cfg.get('more') or []):
        if t.get('open') is True:
            continue
        d = t.get('close_day')
        if not d:
            x = datetime.date.fromisoformat(str(t.get('exitIso') or '')[:10])
            while x.weekday() >= 5:
                x += datetime.timedelta(days=1)
            d = x.isoformat()
        out.append(d)
    return min(out) if out else ''


def _judge_s12(cases, fixture, data, fails):
    """LEDGER step 12 on NT8 PAPER (see the docstring): ONE page frame, the status line under the hero, the chart foot, the Filters row of the strategy
    list. Every expectation is read off the live DOM of each case or worked out from the case's own settings. Returns the one line the PASS output prints."""
    n_frames = n_centred = n_wide = n_narrow = n_filt = n_runs = 0
    p2_cases = [(nm, r) for nm, r in cases.items() if (r.get('s11') or {}).get('board')]
    for nm, r in p2_cases:
        s = r['s11']
        if s.get('err'):
            continue                                   # the step 11 judge has listed it already
        vw = s.get('vw') or 0
        two = vw >= 1100
        cfg = CASE_CFG.get(nm) or {}
        byk = dict((x['k'], x) for x in (s.get('sec') or []))
        # -- ONE page frame: exactly one, at most 1320 px wide, centred in its parent; the markup in one order (top block, side panel, rest)
        if s.get('frameN') != 1:
            fails.append('%s: %s shared page frames [data-lgframe="p2"] on the board, expected exactly one' % (nm, s.get('frameN')))
            continue
        fm = s.get('frame') or {}
        n_frames += 1
        if two:
            # from 1100 px the LEFT-sidebar frame (.lg-lside) runs the full width of its parent (max-width none) - it is not the 1320 px centred column
            if fm.get('maxW') != 'none' or abs((fm.get('parW') or 0) - (fm.get('w') or 0)) > 4:
                fails.append('%s: from 1100 px the sidebar frame must run the full width of its parent (max-width %r, frame %s of %s px at %d px)'
                             % (nm, fm.get('maxW'), fm.get('w'), fm.get('parW'), vw))
        elif fm.get('maxW') != FRAME_MAX_W:
            fails.append('%s: the page frame is not at most %s wide (max-width %r) - the board runs the full width again' % (nm, FRAME_MAX_W, fm.get('maxW')))
        if not two and (fm.get('parW') or 0) - (fm.get('w') or 0) > 4:
            n_centred += 1
            if abs((fm.get('gapL') or 0) - (fm.get('gapR') or 0)) > 2:
                fails.append('%s: the page frame is not centred in its parent at %d px (left gap %s px, right gap %s px, the frame %s of %s px)'
                             % (nm, vw, fm.get('gapL'), fm.get('gapR'), fm.get('w'), fm.get('parW')))
        if not fm.get('inBoard'):
            fails.append('%s: the page frame sits outside the board (.p2rh)' % nm)
        if two:
            # wide: the NEEDS YOU banner lives in the sidebar, so nothing is filtered out of the top block (the chart, then the calendar's wrapper)
            kids_, want_top = list(fm.get('topKids') or []), TOP_SECTIONS_WIDE
        else:
            kids_, want_top = [k_ for k_ in (fm.get('topKids') or []) if not (k_ is None and s.get('needsN'))], TOP_SECTIONS      # the NEEDS YOU banner is no section
        if kids_ != want_top:
            fails.append('%s: the frame top block holds the sections %r, expected %r in that order' % (nm, kids_, want_top))
        if two:
            want_side = [k for k in SIDE_SECTIONS_WIDE if not (nm == 'empty' and k == 'capture')]
            if fm.get('inSide') != want_side:
                fails.append('%s: the frame side panel [data-lgframe-side] holds %r, expected %r' % (nm, fm.get('inSide'), want_side))
        elif fm.get('inSide') != ['list']:
            fails.append('%s: the strategy list is not in the frame side panel [data-lgframe-side] (the panel holds %r)' % (nm, fm.get('inSide')))
        want_rest = ['trades'] + ([] if two else [k for k in OWN_FOLDS if not (nm == 'empty' and k == 'capture')])
        if fm.get('inRest') != want_rest:
            fails.append('%s: the frame rest holds %r, expected the trades then the own folds %r' % (nm, fm.get('inRest'), want_rest))
        top, side, rest, sin = fm.get('top') or {}, fm.get('side') or {}, fm.get('rest') or {}, fm.get('sideIn') or {}
        if two:
            n_wide += 1
            if fm.get('disp') != 'grid':
                fails.append('%s: from 1100 px the page frame is not two columns (display %r at %d px)' % (nm, fm.get('disp'), vw))
            # owner 11-30 (board 198): the main column opens with the KPI row - exactly one, holding the tiles and nothing else, directly above the top block and
            # as wide as it
            kpi = fm.get('kpi') or {}
            if fm.get('kpiN') != 1 or fm.get('inKpi') != KPI_SECTIONS_WIDE:
                fails.append('%s: the KPI row [data-lgframe-kpis] holds %r (%s on the board), expected exactly one with %r at %d px' % (nm, fm.get('inKpi'), fm.get('kpiN'), KPI_SECTIONS_WIDE, vw))
            elif abs((kpi.get('left') or 0) - (top.get('left') or 0)) > 2 or abs((kpi.get('right') or 0) - (top.get('right') or 0)) > 2 \
                    or not -1 <= (top.get('top') or 0) - (kpi.get('bottom') or 0) <= 24:
                fails.append('%s: the KPI row is not directly above the top block and as wide as it at %d px (row %s..%s ends %s; top block %s..%s from %s)'
                             % (nm, vw, kpi.get('left'), kpi.get('right'), kpi.get('bottom'), top.get('left'), top.get('right'), top.get('top')))
            # the sidebar: LEFT of the main column and level with its first row (the KPI row), shaded, its inner box sticky; no drag bar any more
            if (side.get('right') or 0) > min((top.get('left') or 0), (kpi.get('left') or 0)) + 1 or abs((side.get('top') or 0) - (kpi.get('top') or 0)) > 2:
                fails.append('%s: the sidebar is not the left column beside the KPI row and the top block at %d px (sidebar right %s top %s, KPI row left %s top %s, top block left %s top %s)'
                             % (nm, vw, side.get('right'), side.get('top'), kpi.get('left'), kpi.get('top'), top.get('left'), top.get('top')))
            if sin.get('pos') != 'sticky':
                fails.append('%s: the sidebar inner box is not sticky at %d px (position %r)' % (nm, vw, sin.get('pos')))
            if sin.get('ov') != 'auto' or (sin.get('h') or 0) > (s.get('vh') or 10 ** 6):
                fails.append('%s: the sidebar does not scroll inside its own box at %d px (overflow %r, %s px tall, the window %s px)' % (nm, vw, sin.get('ov'), sin.get('h'), s.get('vh')))
            # the trades run under the top block, in the main column (the sidebar runs down its left)
            if abs((rest.get('left') or 0) - (top.get('left') or 0)) > 2 or abs((rest.get('right') or 0) - (top.get('right') or 0)) > 2                     or (rest.get('top') or 0) < (top.get('bottom') or 0) - 1:
                fails.append('%s: the trades list is not under the top block, in the main column, at %d px (rest %s..%s from %s; top block %s..%s, bottom %s)'
                             % (nm, vw, rest.get('left'), rest.get('right'), rest.get('top'), top.get('left'), top.get('right'), top.get('bottom')))
            # the drag bar is gone in the wide layout
            if fm.get('handleAll'):
                fails.append('%s: the drag bar [data-p2side] is still on the page at %d px (%s) - the wide sidebar has a fixed width' % (nm, vw, fm.get('handleAll')))
        else:
            n_narrow += 1
            if fm.get('disp') == 'grid':
                fails.append('%s: under 1100 px the page frame must be one column, it is a grid at %d px' % (nm, vw))
            if fm.get('kpiN'):
                fails.append('%s: under 1100 px the KPI tiles stay in the top block, a KPI row [data-lgframe-kpis] is on the board at %d px (%r)' % (nm, vw, fm.get('inKpi')))
            c_, l_, t_ = byk.get('cal'), byk.get('list'), byk.get('trades')
            if not (c_ and l_ and t_) or c_['top'] + c_['h'] > l_['top'] + 3 or l_['top'] + l_['h'] > t_['top'] + 3:
                fails.append('%s: under 1100 px the strategy list must sit between the calendar and the trades (calendar %r, list %r, trades %r)' % (nm, c_, l_, t_))
        # -- ONE status line, directly under the hero numbers (above the pills), holding the status fold with REFRESH on its line; the hero chip row is empty
        if s.get('statusN') != 1:
            fails.append('%s: %s status lines [data-lgstatus="p2"] on the board, expected exactly one under the hero' % (nm, s.get('statusN')))
        else:
            st = s.get('status') or {}
            if not st.get('fold') or not st.get('refresh'):
                fails.append('%s: the status line does not hold the status fold with REFRESH on its line (%r)' % (nm, st))
            h_, s_, p_ = byk.get('hero'), byk.get('status'), byk.get('pills')
            nd_ = s.get('needs') or {}
            under_ = (h_['top'] + h_['h']) if h_ else None
            if nd_ and under_ is not None:           # the NEEDS YOU banner sits between the hero and the status line: the gaps are measured round it
                if nd_.get('prev') != 'hero' or nd_.get('next') != 'status' or not (nd_.get('inSide') if two else nd_.get('inTop')) or not -1 <= nd_['box']['top'] - under_ <= 40:
                    fails.append('%s: the NEEDS YOU banner is not directly between the hero and the status line (after %r, before %r, in the top block %s, %s px under the hero)'
                                 % (nm, nd_.get('prev'), nd_.get('next'), nd_.get('inTop'), nd_['box']['top'] - under_))
                under_ = nd_['box']['bottom']
            gap = (s_['top'] - under_) if (under_ is not None and s_) else None
            if (nd_.get('prev') if nd_ else st.get('prev')) != 'hero' or st.get('next') != ('list' if two else 'stats') or not (st.get('inSide') if two else st.get('inTop')) or st.get('inHero') or gap is None or gap < -1 or gap > 40 \
                    or not p_ or (not two and s_['top'] >= p_['top']):   # wide: pills sit in the main column, the status line in the sidebar - no vertical order between them
                fails.append('%s: the status line is not directly under the hero (above the pills) at %d px (after %r, before %r, in the top block %s, inside '
                             'the hero %s, %s px under the hero)' % (nm, vw, st.get('prev'), st.get('next'), st.get('inTop'), st.get('inHero'), gap))
        hc = s.get('heroChips')
        if hc is None or hc.get('kids') or hc.get('txt'):
            fails.append('%s: the hero chip row must be empty since LEDGER step 12 - the status chips are in the status line (%r)' % (nm, hc))
        # -- ONE controls column with the chart (owner 12-25: range, size, line, switches). Owner 12-01 (board 209, change log 93.58): the caption line (the old chart
        # foot) is gone and its words are the hover of the ALL pill: since when the trades run, and what the solid, dotted and hatched marks mean
        if s.get('chartFootN'):
            fails.append('%s: %s chart feet [data-lgchartfoot] on the board - the caption line is gone since board 209, its words are the hover of the ALL pill' % (nm, s.get('chartFootN')))
        if s.get('chartDrawn'):
            if s.get('chartRowN') != 1:
                fails.append('%s: %s control columns (.lgc-col) with the chart, expected exactly one' % (nm, s.get('chartRowN')))
            else:
                cf = s.get('chartRow') or {}
                if vw > 740:
                    if not cf.get('pills') or cf.get('chartRight') is None or not cf.get('h') or (cf.get('left') or 0) < cf['chartRight'] - 1:
                        fails.append('%s: the controls bar must stand right of the chart at %d px (bar left %s, chart right %s, range in it %s)'
                                     % (nm, vw, cf.get('left'), cf.get('chartRight'), cf.get('pills')))
                elif not cf.get('pills') or cf.get('chartTop') is None or not cf.get('h') or (cf.get('bottom') or 0) > cf['chartTop'] + 1:
                    fails.append('%s: the controls must stand above the chart at %d px (bottom %s, chart top %s, range in it %s)'
                                 % (nm, vw, cf.get('bottom'), cf.get('chartTop'), cf.get('pills')))
        cf = s.get('chartRow') or {}
        hp_ = cf.get('help') or ''
        day0_ = _first_close_day(cfg, fixture)
        want_h = ['line = all book legs', '= each strategy', 'hatched = ', 'amber = cause open', 'blue = fixed'] + (['since %s' % day0_] if day0_ else [])
        if cf.get('allN') != 1 or [h for h in want_h if h not in hp_]:
            fails.append('%s: the hover of the ALL pill does not carry the chart caption (missing %r; %s ALL pill(s), hover %r)' % (nm, [h for h in want_h if h not in hp_], cf.get('allN'), hp_))
        if s.get('keyOnPills'):
            fails.append('%s: the chart caption still rides on the pills row (%s)' % (nm, s.get('keyOnPills')))
        # -- ONE Filters row right after the list header: closed to start, the summary names the case's choices, every old control inside it
        if s.get('filtN') != 1:
            fails.append('%s: %s Filters rows [data-lgfilters="p2"] on the strategy list, expected exactly one' % (nm, s.get('filtN')))
            continue
        fl = s.get('filt') or {}
        n_filt += 1
        if not fl.get('inList') or not fl.get('afterHd'):
            fails.append('%s: the Filters row is not the first thing in the strategy list More fold (in the list %s, first in More %s)' % (nm, fl.get('inList'), fl.get('afterHd')))
        if 'el_lg_filters_p2' not in (cfg.get('ls') or {}) and (fl.get('exp') != 'false' or fl.get('hidden') is not True):
            fails.append('%s: the Filters row is open to start with (aria-expanded=%r, body hidden=%r) - it starts closed' % (nm, fl.get('exp'), fl.get('hidden')))
        ins, out = fl.get('ins') or {}, fl.get('out') or {}
        if any(ins.get(k) != v for k, v in (('kind', 3), ('sort', 3), ('base', 1))) or (ins.get('fam') or 0) < 2 \
                or any(out.get(k) for k in ('kind', 'fam', 'sort', 'base')):
            fails.append('%s: a filter control is not inside the Filters row (inside %r, elsewhere on the board %r; expected Both / Raw / ML, All + the families, '
                         'Board order / Name / Net and Baselines only)' % (nm, ins, out))
        toks, want_on = _filters_expected(cfg)
        got = [x.strip() for x in (fl.get('sum') or '').split('\u00b7')]
        if len(got) != len(toks) or any(t is not None and g != t for g, t in zip(got, toks)):
            fails.append('%s: the Filters summary reads %r, expected %r (the current choices)' % (nm, fl.get('sum'), ' \u00b7 '.join(t or '(any sort)' for t in toks)))
        fo = fl.get('on') or {}
        bad_on = [k for k, v in want_on.items() if v is not None and fo.get(k) != v]
        if bad_on:
            fails.append('%s: the filter controls do not show the case choices (%s: shown %r, set %r)' % (nm, ', '.join(bad_on), fo, want_on))
    # (centring is judged only under 1100 px; from 1100 px the frame fills its parent, judged above. Under 1100 px the 1320 px cap never bites, so a
    # case narrower than its parent may not exist - not a failure any more.)
    if not n_wide or not n_narrow:
        fails.append('step 12: the page frame was not judged both from 1100 px (%d cases) and under it (%d cases)' % (n_wide, n_narrow))
    # -- the Filters row opens on a click and shows every control, a control works from the open row, a second click closes it; each state stored
    for nm in ('s11-laptop', 's11-phone', 's11-tablet'):
        f = (cases.get(nm) or {}).get('s12f') or {}
        tag = '%s: the Filters row' % nm
        if not f or f.get('err') or not f.get('btn'):
            fails.append('%s run did not finish (%s)' % (tag, str(f.get('err') or 'no Filters button')[:200]))
            continue
        n_runs += 1
        st, op, cl = f.get('start') or {}, f.get('open') or {}, f.get('closed') or {}
        if st.get('exp') != 'false' or st.get('hidden') is not True:
            fails.append('%s is open to start with (aria-expanded=%r, body hidden=%r) - it starts closed' % (tag, st.get('exp'), st.get('hidden')))
        if op.get('exp') != 'true' or op.get('hidden') or not op.get('vis') or (op.get('ctlN') or 0) < 9 or op.get('ctlVis') != op.get('ctlN'):
            fails.append('%s: a click did not open it and show every control (aria-expanded=%r, hidden=%r, drawn %s, %s of %s controls drawn)'
                         % (tag, op.get('exp'), op.get('hidden'), op.get('vis'), op.get('ctlVis'), op.get('ctlN')))
        if (op.get('trayMax') or 0) > 40:
            fails.append('%s: a filter control tray is %spx tall - its chips are wrapping into a blob again' % (tag, op.get('trayMax')))
        if op.get('ls') != '1' or cl.get('ls') != '0':
            fails.append('%s: the open / closed choice is not stored in localStorage el_lg_filters_p2 (open %r, closed %r)' % (tag, op.get('ls'), cl.get('ls')))
        b1, b2 = f.get('base') or {}, f.get('baseBack') or {}
        if b1.get('on') != 'true' or 'Baselines only' not in (b1.get('sum') or '') or b2.get('on') != 'false' or 'Baselines only' in (b2.get('sum') or ''):
            fails.append('%s: a filter control does not work from the open row (Baselines only on: %r, summary %r; off again: %r, %r)'
                         % (tag, b1.get('on'), b1.get('sum'), b2.get('on'), b2.get('sum')))
        if b1.get('exp') != 'true' or b1.get('hidden') or b2.get('exp') != 'true':
            fails.append('%s did not stay open across a redraw of the board (a filter tap closed it: %r / %r)' % (tag, b1, b2))
        if cl.get('exp') != 'false' or cl.get('hidden') is not True:
            fails.append('%s: a second click did not close it (aria-expanded=%r, body hidden=%r)' % (tag, cl.get('exp'), cl.get('hidden')))
    # -- remembered across a real reload (the step 11 reload run, laptop and phone)
    for tag, nm in (('lap', 'laptop'), ('pho', 'phone')):
        r = (data.get('s11reload') or {}).get(tag) or {}
        if not r or r.get('err'):
            continue                                   # the step 11 judge has listed it already
        seq = (r.get('filtStart'), r.get('filtOpened'), r.get('filtAfter'), r.get('filtClosed'), r.get('filtAfter2'))
        if seq != ('false', 'true', 'true', 'false', 'false') or r.get('lsFiltOpened') != '1' or r.get('lsFiltClosed') != '0':
            fails.append('reload run (%s): the Filters row open / closed is not remembered across a real reload (start, opened, after the reload, closed, after '
                         'the reload = %r; stored %r / %r)' % (nm, seq, r.get('lsFiltOpened'), r.get('lsFiltClosed')))
    return ('%d cases in ONE page frame (one column up to %s, centred in %d), %d with the left sidebar and the KPI row, %d in one column; the status line under '
            'the hero, the caption words in the ALL pill, the Filters row closed in %d cases, %d click runs, remembered across a reload'
            % (n_frames, FRAME_MAX_W, n_centred, n_wide, n_narrow, n_filt, n_runs))


def _js_unescape(s):
    """The text of a single-quoted JS string literal body: \\uXXXX, \\xHH, \\n, \\t and a backslash before any other character."""
    def one(m):
        g = m.group(1)
        if len(g) > 1 and g[0] in 'ux':
            return chr(int(g[1:], 16))
        return {'n': '\n', 't': '\t'}.get(g, g)
    return re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", one, s)


def read_leg_chips(index_path):
    """{leg key: the chip text its definition declares} for every PAPER_LEG_DEFS entry that has a chip: the source says what the strategy
    row must show, so a new or reworded chip needs no edit here. Each definition is the text from its {k:'...' to the next one."""
    src = io.open(index_path, encoding='utf-8', newline='').read()
    i = src.find('const PAPER_LEG_DEFS=[')
    j = src.find('\n      ];', i)
    block = src[i:j] if i >= 0 and j > i else ''
    starts = [m.start() for m in re.finditer(r"\{k:'[A-Z0-9_]+'", block)]
    chips = {}
    for n, s in enumerate(starts):
        seg = block[s:(starts[n + 1] if n + 1 < len(starts) else len(block))]
        key = re.match(r"\{k:'([A-Z0-9_]+)'", seg).group(1)
        m = re.search(r"(?<![A-Za-z])chip:'((?:[^'\\\n]|\\.)*)'", seg)
        if m:
            chips[key] = ' '.join(_js_unescape(m.group(1)).split())
    return chips


def el_money(v, signed=False, compact_from=100000):
    """index.html elMoney (board 145-D: ONE money format on the ledger pages; tools/money_fmt_probe.py pins the JS):
    under $1,000 cents kept, $1,000 up whole dollars with commas, compact from $100,000 ($987.7k / $1.23M);
    signed: '+' on a gain, '-' on a loss, no sign on zero (a value that rounds to $0.00 is zero)."""
    if v is None or v == '':
        return '\u2014'
    import math as _m
    jr = lambda x: int(_m.floor(x + 0.5))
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


def el_tol(v, n=1):
    """the display precision of an elMoney figure near v (board 145-D): cents under $1,000, whole dollars to $100,000, then $100
    ($987.7k) / $10,000 ($1.23M). n = how many such figures were added up (a day net vs the sum of its rows)."""
    a = abs(v or 0)
    step = 0.01 if a < 999.995 else (1.0 if a < 100000 else (100.0 if a < 999950 else 10000.0))
    return n * step / 2 + 0.006


def el_close(got, want, n=1):
    """got (a figure read off the page) agrees with want at the page's display precision."""
    return got is not None and want is not None and abs(got - want) <= el_tol(want, n)


def el_money_val(txt):
    """the first elMoney figure in txt ('+$41.11', '-$1,234', '$0.00', '+$12.3k', '$1.23M') -> float, else None."""
    import re as _r
    m = _r.search(r'([+-]?)\$([0-9,]+(?:\.[0-9]+)?)([kM]?)', txt or '')
    if not m:
        return None
    v = float(m.group(2).replace(',', '')) * {'': 1, 'k': 1e3, 'M': 1e6}[m.group(3)]
    return -v if m.group(1) == '-' else v


def _page_usd(v):
    """the NT8 PAPER money cells (board 145-D: elMoney, was fmtUsd whole dollars)."""
    return el_money(v)


def _page_signed(v):
    """ledgerSigned (board 145-D): elMoney signed."""
    return el_money(v, signed=True)


def _judge_keeps(cases, fixture, index_path, fails):
    """KEEPS AUDIT G5-G8: the NinjaTrader detail fold's roster + demo cash, the DATA FEED line, the roll marks, the strategy chips.
    Every expectation is worked out from the fixture / the injected snapshot / the page's own source, never read off the page."""
    SEP = ' \u00b7 '
    # ---- G5: the NinjaTrader detail fold. The injected snapshot has 3 strategies (2 Realtime), a Connected and a Disconnected connection, two accounts
    strat = KEEPS_BRIDGE['strategies']
    rt = sum(1 for s in strat if s['state'] == 'Realtime')
    # The page shows the CONFIGURED paper account's cash (Sim101 since 11-11; api/nt_account.py / nt_paper_account.txt), never a fixed number.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from api import nt_account as _nta
    _by = {a['name']: a['cash'] for a in KEEPS_BRIDGE['accounts']}
    cash = _by.get(_nta.paper_account(), _by.get('Sim101', _by.get('DEMO7240108')))
    conns = SEP.join(c['name'] for c in KEEPS_BRIDGE['connections'] if c['status'] == 'Connected')
    cash_line = 'connected: %s%sdemo cash %s' % (conns, SEP, _page_usd(cash))
    roster_line = '%d/%d Realtime' % (rt, len(strat))
    roster_rows = [[s['name'], s['account'], s['state'], s.get('position') or '\u2014'] for s in strat]
    for nm in ('nt-roster', 'nt-roster-detail'):
        f = (cases.get(nm) or {}).get('ntFold')
        if not f:
            fails.append('%s: the NinjaTrader detail fold is not in the page' % nm)
            continue
        if ('%d / %d live' % (rt, len(strat))) not in (f.get('sum') or ''):
            fails.append('%s: the NinjaTrader detail fold summary does not count the roster as "%d / %d live": %r' % (nm, rt, len(strat), f.get('sum')))
        if cash_line not in (f.get('txt') or ''):
            fails.append('%s: the NinjaTrader detail fold has no demo cash figure - expected "%s" (the demo account holds %s), the fold reads %r'
                         % (nm, cash_line, cash, (f.get('txt') or '')[:260]))
    f = (cases.get('nt-roster') or {}).get('ntFold') or {}
    if f and (roster_line not in (f.get('bold') or []) or roster_line not in (f.get('txt') or '')):
        fails.append('nt-roster: the NinjaTrader detail fold lost its roster line "%s" (bold parts %r)' % (roster_line, f.get('bold')))
    f = (cases.get('nt-roster-detail') or {}).get('ntFold') or {}
    ro = f.get('roster') if f else None
    if f and (not ro or ro.get('rows') != roster_rows):
        fails.append('nt-roster-detail: the NinjaTrader detail fold roster table is %r, expected the %d bridge strategies %r'
                     % ((ro or {}).get('rows'), len(strat), roster_rows))

    # ---- G6: the DATA FEED line of the 10s capture fold. Degraded = the newest report's legs warn; healthy = none does
    legs0 = (fixture['reports'][0].get('legs') or {})
    uniq = []
    for k in legs0:
        for w in list(legs0[k].get('warnings') or []) + list(KEEPS_FEED.get(k, [])):
            if w not in uniq:
                uniq.append(w)
    healthy_uniq = []
    for k in legs0:
        for w in (legs0[k].get('warnings') or []):
            if w not in healthy_uniq:
                healthy_uniq.append(w)
    r = cases.get('feed-degraded') or {}
    fd = r.get('feed') or {}
    if fd.get('n') == 0:
        fails.append('feed-degraded: the DATA FEED line missing from the 10s capture fold although %d distinct feed warning(s) are in the newest report' % len(uniq))
    elif fd.get('n') != 1:
        fails.append('feed-degraded: the DATA FEED line is drawn %s times (one shared line, not a badge on every tile)' % fd.get('n'))
    else:
        if fd.get('inCap') != 1:
            fails.append('feed-degraded: the DATA FEED line is not inside the 10s capture fold')
        if fd.get('lines') != uniq:
            fails.append('feed-degraded: the DATA FEED line lists %r, expected each distinct warning of the newest report once, in leg order: %r' % (fd.get('lines'), uniq))
        if 'shared 10s tick capture' not in (fd.get('note') or ''):
            fails.append('feed-degraded: the DATA FEED line lost its note that this is the shared 10s tick capture (note %r)' % fd.get('note'))
    want_sum = '%d feed warning%s' % (len(uniq), '' if len(uniq) == 1 else 's')
    if want_sum not in (fd.get('capSum') or ''):
        fails.append('feed-degraded: the 10s capture fold summary does not count the feed warnings as "%s": %r' % (want_sum, fd.get('capSum')))
    want_chip = 'Data feed: %d warning%s' % (len(uniq), '' if len(uniq) == 1 else 's')
    if not any(want_chip in w for w in (r.get('warns') or [])):
        fails.append('feed-degraded: the status line has no "%s" warning chip (it has %r)' % (want_chip, r.get('warns')))
    # a healthy feed (case feed-healthy: the warnings of the newest report cleared) has no such line; the plain cases carry whatever the fixture says
    fh = (cases.get('feed-healthy') or {}).get('feed')
    if fh is None:
        fails.append('feed-healthy: the case did not report')
    else:
        if fh.get('n'):
            fails.append('feed-healthy: the DATA FEED line is drawn although no leg of the newest report warns about the feed')
        if 'feed warning' in (fh.get('capSum') or ''):
            fails.append('feed-healthy: the 10s capture fold summary counts feed warnings although none exist: %r' % fh.get('capSum'))
    for nm in ('paper2', 'roll-marks', 'nt-roster'):
        fh = (cases.get(nm) or {}).get('feed') or {}
        if healthy_uniq:
            if fh.get('n') != 1 or fh.get('lines') != healthy_uniq:
                fails.append('%s: the DATA FEED line lists %r (drawn %s times), expected the fixture warnings %r' % (nm, fh.get('lines'), fh.get('n'), healthy_uniq))
        elif fh.get('n'):
            fails.append('%s: the DATA FEED line is drawn although no leg of the newest report warns about the feed' % nm)

    # ---- G7: roll marks. The trades are the roll_artifact:true ones of the fixture; the row bit is their sum on the strategy, to the cent
    roll = [t for t in fixture['trades'] if t.get('roll_artifact')]
    roll_ids = sorted(t['id'] for t in roll)
    roll_leg = [t for t in roll if t.get('leg') == KEEPS_ROLL_LEG and t.get('open') is not True]
    bit = 'Roll artifact incl. %s' % _page_signed(sum(t['pnl_usd'] for t in roll_leg))   # LEDGER UI r2 step 8: a label / value row in the expander
    if not roll or sorted(KEEPS_ROLL_IDS) != roll_ids:
        fails.append('keeps: the fixture roll trades are %r, expected %r' % (roll_ids, sorted(KEEPS_ROLL_IDS)))
    for nm in ('paper2', 'roll-marks'):
        r = cases.get(nm) or {}
        rows = r.get('listRowInfo') or []
        mine = next((x for x in rows if x.get('key') == KEEPS_ROLL_LEG), None)
        holders = [x.get('key') for x in rows if 'Roll artifact' in (x.get('sub') or '')]
        if mine is None or (SEP + (mine.get('sub') or '') + SEP).find(SEP + bit + SEP) < 0:
            fails.append('%s: the roll artifact bit "%s" is missing from the %s strategy row (its sub line reads %r)'
                         % (nm, bit, KEEPS_ROLL_LEG, (mine or {}).get('sub')))
        elif holders != [KEEPS_ROLL_LEG]:
            fails.append('%s: the roll artifact bit is on the strategy rows %s, expected only %s' % (nm, holders, KEEPS_ROLL_LEG))
        marked = sorted(x.get('id') for x in ((r.get('tl') or {}).get('rows') or []) if 'ROLL' in (x.get('leg') or ''))
        if marked != roll_ids:
            fails.append('%s: the ROLL badge is on the trade rows %s, expected exactly the roll-splice trades %s' % (nm, marked, roll_ids))
    rr = (cases.get('roll-marks') or {}).get('roll') or {}
    if rr.get('err') or not rr.get('trades'):
        fails.append('roll-marks: the trade panel readout failed: %s' % (rr.get('err') or 'no readout'))
    else:
        for t in roll:
            o = rr['trades'].get(t['id']) or {}
            if not o.get('row') or not o.get('open') or o.get('trade') != t['id']:
                fails.append('roll-marks: the trade panel did not open for the roll-splice trade %s (row %s, open %s, panel trade %s)'
                             % (t['id'], o.get('row'), o.get('open'), o.get('trade')))
                continue
            ln = [x for x in (o.get('lines') or []) if x[0] == 'Roll splice']
            if len(ln) != 1 or not ln[0][1]:
                fails.append('roll-marks: the trade panel of the roll-splice trade %s has no Roll splice line (its notes are %r)' % (t['id'], o.get('lines')))
            elif t.get('roll_note') and ln[0][1] != t['roll_note']:
                fails.append('roll-marks: the Roll splice line of %s reads %r, expected the note of the record %r' % (t['id'], ln[0][1], t['roll_note']))
        o = rr['trades'].get(PANEL_TID) or {}
        if not o.get('open'):
            fails.append('roll-marks: the trade panel did not open for the control trade %s' % PANEL_TID)
        elif any(x[0] == 'Roll splice' for x in (o.get('lines') or [])):
            fails.append('roll-marks: the trade panel of %s, which is not a roll splice, has a Roll splice line' % PANEL_TID)
        elif any(x[0] == 'Manual exit' or (x[0] == 'Exit reason' and 'by hand' in x[1]) for x in (o.get('lines') or [])):
            fails.append('roll-marks: the trade panel of %s, which was not closed by hand, says closed by hand (its notes are %r)' % (PANEL_TID, o.get('lines')))
        # NT8 board fix 10-09: a trade closed by hand reads so in its notes - exit_signal "Close" (the closing fill name), or the lane's manual_exit note, which
        # also shows as a Manual exit line; the record's own exit reason is kept in brackets
        for hid, note in zip(HAND_IDS, (None, HAND_NOTE)):
            o = rr['trades'].get(hid) or {}
            if not o.get('open') or o.get('trade') != hid:
                fails.append('roll-marks: the trade panel did not open for the closed-by-hand trade %s (open %s, panel trade %s)' % (hid, o.get('open'), o.get('trade')))
                continue
            ex = [x for x in (o.get('lines') or []) if x[0] == 'Exit reason']
            mx = [x for x in (o.get('lines') or []) if x[0] == 'Manual exit']
            if len(ex) != 1 or not ex[0][1].startswith('closed by hand'):
                fails.append('roll-marks: the trade panel of %s, closed by hand (%s), has no closed by hand Exit reason line (its notes are %r)'
                             % (hid, 'exit_signal Close' if note is None else 'manual_exit', o.get('lines')))
            elif note is not None and 'probe: trailing stop' not in ex[0][1]:
                fails.append('roll-marks: the closed by hand line of %s drops the exit reason of the record (it reads %r)' % (hid, ex[0][1]))
            if note is None and mx:
                fails.append('roll-marks: the trade panel of %s has a Manual exit line although the record carries no manual_exit (%r)' % (hid, mx))
            if note is not None and (len(mx) != 1 or mx[0][1] != note):
                fails.append('roll-marks: the trade panel of %s has no Manual exit line reading %r (its Manual exit lines are %r)' % (hid, note, mx))

    # ---- G8: strategy chips. A chip a definition declares is a bit of its own row's sub line and of no other row's
    chips = read_leg_chips(index_path)
    if not chips:
        fails.append('keeps: no chip found in PAPER_LEG_DEFS - the chip check proves nothing')
    seen = set()
    for nm in ('paper2', 'retired-open'):
        for x in ((cases.get(nm) or {}).get('listRowInfo') or []):
            key, sub = x.get('key'), SEP + (x.get('sub') or '') + SEP
            want = chips.get(key)
            if want:
                seen.add(key)
                if SEP + want + SEP not in sub:
                    fails.append('%s: the strategy chip "%s" of %s is not on its row (the row reads %r)' % (nm, want, key, x.get('sub')))
            for other in sorted(set(chips.values()) - ({want} if want else set())):
                if SEP + other + SEP in sub:
                    fails.append('%s: the strategy chip "%s" (declared for another strategy) leaked onto the row of %s (%r)' % (nm, other, key, x.get('sub')))
    if chips and not seen:
        fails.append('keeps: none of the %d declared strategy chips was on a drawn row - the chip check proves nothing' % len(chips))
    return ('NinjaTrader detail fold roster + demo cash in 2 cases (%s, %s), DATA FEED line degraded (%d distinct warnings, 1 line) '
            'and healthy, roll marks for %d roll trades (%s on the row, ROLL badge, Roll splice line), %d of %d declared strategy chips seen on their own rows'
            % (roster_line, _page_usd(cash), len(uniq), len(roll), bit, len(seen), len(chips)))


def _cap_trades(fixture):
    """LEDGER step 8: enough older book trades that the list has to stop at its row limit - 70 business days from 2026-07-31
    backwards, three ORB trades a day (so the 200th row falls inside a day and the list must finish that day). Built from
    a real fixture trade; every expectation is recomputed from them, never read off the page."""
    src = next((t for t in fixture['trades'] if t.get('leg') == 'ORB' and t.get('open') is not True), None)
    if src is None:
        return []
    out, day, tz = [], datetime.date(2026, 7, 31), datetime.timezone(datetime.timedelta(hours=-4))
    while len(out) < 210:
        if day.weekday() < 5:
            for k, (hh, usd, side) in enumerate(((10, 250.0, 1), (11, -125.0, -1), (13, 75.5, 1))):
                at = datetime.datetime(day.year, day.month, day.day, hh, 0, tzinfo=tz)
                end = at + datetime.timedelta(seconds=600 + 61 * k)
                out.append(dict(src, id='pt_ORB_cap_%s_%d' % (day.isoformat(), k), side=side,
                                pnl_usd=usd * (1 if len(out) % 2 else -1), pnl_pts=usd / 20.0, open=False,
                                close_day=day.isoformat(), exit_date=day.isoformat(),
                                entryTime=int(at.timestamp()), exitTime=int(end.timestamp()),
                                entryIso=at.isoformat(), exitIso=end.isoformat()))
        day -= datetime.timedelta(days=1)
    return out


def extra_cases(fixture):
    """Cases whose data is built from the fixture at run time: a board with more trades than the list shows at once."""
    return [('cap', {'sub': 'paper2', 'prefs': {}, 'win': {}, 'more': _cap_trades(fixture)})]


# Builds this gate must catch, each made from the CURRENT index.html by one string replacement (so they never go stale the way a
# pinned old commit would): (name, anchor, replacement, what it breaks, text that must appear in the gate failures). A mutant that fails
# for some other reason does not count: the check that should catch it is blind. Anchors are single lines, found exactly once. A mutant
# that has to change two places names a tuple of anchors and a tuple of replacements (each anchor found exactly once, replaced in turn).
MUTANTS = [
    # owner 10-31 (live page): the open line directly under the big number, the figures under the name, the hatch hover and caption
    ('nt8-open-not-under-number',
     "under:'<span data-p2heroopenline>'+(_heroOpen.n",
     "note2:'<span data-p2heroopenline>'+(_heroOpen.n",
     'the open / flat line is not directly under the big number (the hero has no under line)',
     'no line directly under the big number'),
    ('nt8-realized-word-missing',
     "range:ledgerHeroCells({label:'<span data-p2realword>realized</span>',v:_H.net,",
     "range:ledgerHeroCells({label:'<span data-p2realword></span>',v:_H.net,",
     "the range line does not start with 'realized'",
     "want 'realized"),
    # (no 'flat' mutant here: the fixture always has one open trade, so the no-trade branch never renders in this gate)
    ('nt8-figs-under-number',
     # re-anchored 11-14: since Ledger UI r2 the trade count + win rate live in the row's detail fold, not under the name
     "let more=R('Trades',a.n?String(a.n):LEDGER_NO_TRADES)+(a.n?R('Win rate',(w+l)?Math.round(w/(w+l)*100)+'%':'--'):'')",
     "let more=R('Trades',LEDGER_NO_TRADES)+''",
     'a BOOK row does not carry its trades / win rate in its detail fold',
     'want its trades / win rate there'),
    ('nt8-hatch-hover-no-day',
     "{i:i,title:String(p.date).slice(5)+': '+_pnCav[p.date]}",
     "{i:i,title:_pnCav[p.date]}",
     "a hatched day's hover does not name the day",
     "hatched day's hover"),
    ('nt8-key-no-explainer',
     "hatched = a day with a data caveat (amber = cause open, blue = fixed).'}",
     "hatched = caveat day.'}",
     "the chart caption's 'hatched =' text does not explain the caveat",
     "'hatched =' text"),
    ('frame-missing',
     'return ledgerTradeListHtml({id:ID,charts:true,oneRow:true,',
     'return (function(o){return \'<div class="p2tl-noframe">trades</div>\';})({id:ID,charts:true,oneRow:true,',
     'the NT8 trades list is no longer drawn by the shared frame',
     'not drawn by the shared frame'),
    ('frame-twice',
     "const tradesHtml='<div id=\"nt8-tl\" class=\"p2tlbox\">'+_ntTl.build()+'</div>';",
     "const tradesHtml='<div id=\"nt8-tl\" class=\"p2tlbox\">'+_ntTl.build()+_ntTl.build()+'</div>';",
     'the board draws two trade list frames',
     'shared trade list frames on the NT8 board'),
    ('daynet-wrong',
     'pnl:r=>r.pnl,net:r=>r._unc?0:r.pnl,',
     'pnl:r=>r.pnl,net:r=>(r._unc?0:r.pnl)+1,',
     'a day header net is not the sum of its rows',
     'net reads'),
    ('daynet-counts-uncounted',
     'pnl:r=>r.pnl,net:r=>r._unc?0:r.pnl,',
     'pnl:r=>r.pnl,net:r=>r.pnl,',
     'a day net adds up the trades outside the book as well',
     'net reads'),
    ('daynet-unsigned',
     '\'">\'+ledgerSigned(net)+\'</span>\':\'\')',
     '\'">\'+ledgerMoney(net)+\'</span>\':\'\')',
     'a day header prints its net without a sign',
     'it needs a sign'),
    ('wins-includes-zero',
     "if(chip==='WINS')return p>0;",
     "if(chip==='WINS')return p>=0;",
     'the WINS chip lists a $0 trade as a win',
     'listed under WINS or LOSSES'),
    ('losses-includes-zero',
     "if(chip==='LOSSES')return p<0;",
     "if(chip==='LOSSES')return p<=0;",
     'the LOSSES chip lists a $0 trade as a loss',
     'listed under WINS or LOSSES'),
    ('long-chip-lists-all',
     "if(chip==='LONG')return ledgerTradeSide(t)==='LONG';",
     "if(chip==='LONG')return true;",
     'the LONG chip filters nothing',
     'the LONG chip lists'),
    ('tickbox-missing',
     'const tick=r=>(r._shRow&&!hasC.has(r.id))?',
     "const tick=r=>true?'':(r._shRow&&!hasC.has(r.id))?",
     'the rows carry no tick box',
     'tick boxes'),
    ('tickall-missing',
     'const allTick=\'<label class="p2tk" title="tick every trade shown">',
     'const allTick=\'\';const allTickGone=\'<label class="p2tk" title="tick every trade shown">',
     'the table header has no tick for every row shown',
     'the tick for every row shown is missing'),
    ('open-count-stale',
     "if(ob){ob.textContent='OPEN '+n+' CHART'+(n===1?'':'S');",
     'if(ob){',
     'the count on OPEN N CHARTS does not follow the ticks',
     'OPEN 1 CHART'),
    ('open-gallery-all',
     'const picked=(window._paperCandleRows||[]).filter(x=>sel.has(x._pid));if(!picked.length)return;',
     'const picked=(window._paperCandleRows||[]).filter(x=>true);if(!picked.length)return;',
     'OPEN N CHARTS opens every trade, not the ticked ones',
     'hand the three ticked trades'),
    ('label-ORB-257-no-hash',
     "P?P.cell:null,window.ledgerModeWord(P&&P.variant,(m&&m[3])||''),P?P.how:'');};",
     "P?P.cell:null,window.ledgerModeWord(P&&P.variant,(m&&m[3])||''),P?P.how:'').replace('#','');};",
     'a strategy without a listed row reads ORB 257 in the trades list, not ORB #257',
     'ORB #257'),
    ('hold-time-wrong-unit',
     'durationSecs:(a>0&&b>=a)?(b-a):null,_raw:t,',
     'durationSecs:(a>0&&b>=a)?(b-a)*1000:null,_raw:t,',
     'the hold time is handed to the shared reader in milliseconds, not seconds',
     'numbers row Hold reads'),
    ('ticks-always-drawn',
     '.p2tk,.p2tl-all{opacity:0}',
     '.p2tk,.p2tl-all{opacity:1}',
     'the tick boxes stand on every row again, whether one is ticked or not',
     'not quiet at rest'),
    ('calculated-rows-dimmed-again',
     "'<tr data-lgtrade=\"'+tid(t)+'\"'+",
     "'<tr data-lgtrade=\"'+tid(t)+'\"'+(String(tid(t)).indexOf('SH|')===0?' style=\"opacity:.5\"':'')+",
     'the calculated trades are greyed out again',
     'paper2 board 155'),
    ('phone-list-too-low',
     '.p2tlbox{margin-top:-2px;',
     '.p2tlbox{margin-top:900px;',
     'the trades list starts a screen lower on a phone',
     'the trade list starts'),
    ('phone-six-cells',
     'const LEDGER_TL_PHONE={time:1,sym:1,side:1,pnl:1,chart:1};',
     'const LEDGER_TL_PHONE={time:1,sym:1,side:1,size:1,pnl:1,chart:1};',
     'a phone row keeps six cells instead of five',
     'a phone row must be five cells'),
    ('phone-ticks-hidden',
     "+'@media (max-width:600px){.p2tl-note,.p2tl-unr,.p2tl-to{display:none}",
     "+'@media (max-width:600px){.p2tk,.p2tl-note,.p2tl-unr,.p2tl-to{display:none}",
     'a phone has no tick boxes, so no trade can be picked for OPEN N CHARTS',
     'tick boxes and'),
    ('phone-table-too-wide',
     '.lg-tl-table td.lg-c-sym{white-space:normal;min-width:78px;',
     '.lg-tl-table td.lg-c-sym{white-space:normal;min-width:260px;',
     'the strategy column of the phone TABLE is so wide that the table scrolls sideways inside its box',
     'scrolls sideways inside its own box'),
    ('width-601-800-overflow',
     '.p2tlbox{margin-top:-2px;',
     '.p2tlbox{margin-top:-2px;}@media (min-width:601px) and (max-width:800px){.p2tlbox{min-width:900px}}.p2tlbox{',
     'the page scrolls sideways between 601 and 800 px',
     'the page scrolls sideways at'),
    # Since LEDGER step 9 the SHARED list css hides the points / strategy / slot cells by itself (max-width 920 / 800 / 740 px), so taking out
    # the board's narrow-box rule alone no longer overflows anything at 601-699 px (only the small size cell comes back, and it fits). The
    # build below takes the board's narrow-box rule out AND switches the shared hiding off for the NT8 frame (the rows get all four cells
    # back inside a box below 700 px): the rows then run past the box and the page scrolls sideways (788 px in a 601 px window, measured).
    ('list-rows-overflow-601-699',
     '@container p2tl (max-width:740px){.lg-tl[data-lglist-frame="nt8"] .lg-tl-row .lg-c-pts,.lg-tl[data-lglist-frame="nt8"] .lg-tl-row .lg-c-size{display:none}}',
     '@container p2tl (max-width:740px){@media (min-width:601px){.lg-tl[data-lglist-frame="nt8"] .lg-tl-row .lg-c-pts,.lg-tl[data-lglist-frame="nt8"] .lg-tl-row .lg-c-strat{display:block!important}.lg-tl[data-lglist-frame="nt8"] .lg-tl-row .lg-c-slot{display:flex!important}}}',
     'the list rows keep their points, size, strategy and slot cells on a narrow box (the board narrow-box rule is gone and the shared hiding rules are off for the NT8 frame, 601 px and up) and run past it',
     'the page scrolls sideways at'),
    ('page-scrolls-sideways',
     '.p2tlbox{margin-top:-2px;',
     '.p2tlbox{margin-top:-2px;min-width:640px;',
     'the trades list is wider than a phone and the page scrolls sideways',
     'scrolls sideways'),
    ('view-not-remembered',
     "function ledgerTradeViewSet(id,v){try{localStorage.setItem('el_lg_view_'+id,v==='table'?'table':'list');}catch(e){}}",
     'function ledgerTradeViewSet(id,v){}',
     'LIST | TABLE is not remembered',
     'does not switch and stay'),
    ('calendar-pick-no-tick',
     'model().display.forEach(r=>{if(r._cd===ds)sel.add(r.id);});',
     'model().display.forEach(r=>{if(r._cd===ds)void 0;});',
     'a calendar day tap no longer ticks that day rows',
     'a day tap ticked'),
    ('calendar-pick-no-scroll',
     "if(g){g.scrollIntoView({behavior:'smooth',block:'start'});g.classList.remove('lg-flash');",
     "if(g){g.classList.remove('lg-flash');",
     'a calendar day tap no longer scrolls the list to the day header',
     'should scroll the list to the day header'),
    ('cap-cuts-mid-day',
     'while(end<ord.length&&dayAt(end)===dayAt(end-1))end++;',
     '',
     'the 200 row limit cuts in the middle of a day, so that day net is not the whole day',
     'the count reads'),
    ('cap-reach-lost',
     'if(reach)while(end<ord.length&&dayAt(end-1)>reach)end++;',
     '',
     'a calendar tap on a day older than the list reaches nothing',
     'cap: tapping the older day'),
    ('row-click-lost',
     'return;}window._ptRowId=id;window._ntPanelId=id;syncPanel();}});',
     'return;}window._ntPanelId=id;syncPanel();}});',
     'a row click no longer records the trade id',
     'a row click must record its trade id'),
    ('search-focus-lost',
     'if(F&&F.on&&F.el!==q&&',
     'if(false&&F&&F.on&&F.el!==q&&',
     'the search box loses its focus and cursor while it filters',
     'lost its focus or cursor'),
    ('ticks-not-pruned',
     '[...sel].forEach(i=>{if(!have.has(i))sel.delete(i);});',
     '',
     'ticks on rows a filter hides stay counted on OPEN N CHARTS',
     'LONG chip should leave'),
    ('family-filter-missing',
     'pick:{items:m.fams.map(f=>({k:f,label:f})),sel:m.famSel},',
     'pick:{items:[],sel:[]},',
     'the Filter menu with the strategies is gone from the NT8 trades list',
     'the strategies in the Filter menu read'),
    ('family-filter-dead',
     'onPick:ks=>{window._ptFams=ks;draw();},',
     'onPick:ks=>{draw();},',
     'a tick in the Filter menu no longer filters the list',
     'the Filter menu with'),
    ('long-list-never-finishes',
     'if(L.length>40)setTimeout(step,0);',
     '',
     'a long list shows its first rows and never the rest',
     'rows of the list are still held back'),
    ('platform-opens-another-trade',
     "key=b.getAttribute('data-ptchart'),x=rows.find(q=>String(q._pid)===key);",
     "key=b.getAttribute('data-ptchart'),x=rows[0];",
     'the CHART pill opens the chart platform on the first trade of the list, whatever row it sits on',
     'did not open the chart platform on its trade'),
    ('empty-range-says-nothing',
     "(_allDates.length?'NO CLOSED TRADES IN THIS RANGE':('NO PAPER TRADES YET \\u2014 PAPER TRADING STARTS '",
     "(_allDates.length?'':('NO PAPER TRADES YET \\u2014 PAPER TRADING STARTS '",
     'the chart card of a range without closed trades is blank',
     'the chart card must say'),
    ('console-error',
     'const paint=root=>{',
     "const paint=root=>{console.error('probe mutant');",
     'the list logs a console.error while it paints',
     'console.error'),
    # the clean-up of v73.1125: ?oldboards=1 and the previous board are gone, and nothing of them may come back
    ('oldflag-changes-the-board',
     'const _p2Narrow=!LEDGER_FRAME_SIDE||(window.innerWidth||1400)<1100;',
     "const _p2Narrow=!LEDGER_FRAME_SIDE||(window.innerWidth||1400)<1100||location.search.indexOf('old'+'boards=1')>=0;",
     '?oldboards=1 draws the stacked narrow page on a laptop: the page behind the flag is not the plain page',
     'behind ?oldboards=1'),
    ('old-marker-back-in-page',
     "body='<div class=\"p2rh\">'+_p2Head+ledgerFrameHtml({id:'p2',cls:'lg-paper',top:_p2Top,side:_p2ListFold,rest:_p2Main,sideW:_p2W})+'</div>';",
     "body='<div class=\"p2rh\">'+_p2Head+ledgerFrameHtml({id:'p2',cls:'lg-paper',top:_p2Top,side:_p2ListFold,rest:_p2Main,sideW:_p2W})+'<div id=\"ptrades-wrap\"></div></div>';",
     'a piece of the removed previous trades table (#ptrades-wrap) is back in the page',
     'markers of the removed previous board'),
    ('removed-flag-name-back',
     'const _p2Narrow=!LEDGER_FRAME_SIDE||(window.innerWidth||1400)<1100;',
     'const _p2New=true;const _p2Narrow=!LEDGER_FRAME_SIDE||(window.innerWidth||1400)<1100;',
     'the removed NT8 flag _p2New is defined again (the static lint of removed identifiers must fail)',
     'is back in index.html'),
    ('side-flipped',
     'side:r=>r.type?\'<span class="lg-side \'+(r.type===\'LONG\'?\'long\':\'short\')+\'">\'+r.type+\'</span>\'',
     'side:r=>r.type?\'<span class="lg-side \'+(r.type===\'LONG\'?\'long\':\'short\')+\'">\'+(r.type===\'LONG\'?\'SHORT\':\'LONG\')+\'</span>\'',
     'the side column reads the opposite side',
     'side reads'),
    ('cal-amount-cut',
     '.lg-uni .lg-cal-day .m{font-size:min(10px,var(--cal-fit))}',
     '.lg-uni .lg-cal-day .m{font-size:10px}',
     'a long day amount in the calendar is wider than its cell on a laptop and cut off',
     'a day amount is wider than its cell'),
    ('kpi-row-two-by-two',
     '.lg-frame>.lg-frame-kpis .lg-stats{display:grid!important;grid-template-columns:repeat(4,',
     '.lg-frame>.lg-frame-kpis .lg-stats{display:grid!important;grid-template-columns:repeat(2,',
     'the four KPI tiles are stacked two by two on a wide window',
     'the KPI tiles are not ONE row'),
    ('hero-big-off',
     'big:elMoney(_netEq)+',
     'big:elMoney(_netEq*1.01)+',
     'the big number no longer equals net equity (realised + open)',
     'but net equity is the realised'),
    ('drawdown-negative',
     "tile('maxdd','Max drawdown',s?elMoney(s.maxDD):'--'",
     "tile('maxdd','Max drawdown',s?elMoney(-s.maxDD):'--'",
     'the shared stats strip prints max drawdown as a negative number',
     'max drawdown reads'),
    ('profit-factor-off',
     "ledgerPfText(s.pf):'--',s&&s.pf!=null",
     "ledgerPfText(s.pf+1):'--',s&&s.pf!=null",
     'the profit factor tile reads a wrong figure',
     'tile reads'),
    ('crowns-gone',
     'const _crownIc=k=>(k in _legCrown)',
     'const _crownIc=k=>(k in {})',
     'no strategy wears its crown',
     'crown drawn on'),
    ('red-cross-on-unrun-leg',
     ":!runs?_engChip('NT n/a','#8a8a8a',",
     ":!runs?_engChip('NT \\u2717','#e24b4a',",
     'a leg NinjaTrader does not run shows a red cross',
     'red NT cross'),
    ('calendar-month-total-wrong',
     'if(m!=null)c.v+=m;c.n++;',
     'if(m!=null)c.v+=m+5;c.n++;',
     'the calendar adds five dollars to every trade',
     'the month header reads'),
    ('strategy-switch-dead',
     'content.querySelectorAll(\'[data-lglist="p2"] [data-lgsw]\').forEach(s=>{s.onclick=ev=>{ev.stopPropagation();_wFlip(s.getAttribute(\'data-lgsw\'));};});',
     'content.querySelectorAll(\'[data-lglist="p2"] [data-lgsw]\').forEach(s=>{s.onclick=ev=>{ev.stopPropagation();};});',
     'a strategy switch no longer moves the board',
     'switching ORB off moved the big number'),
    ('shadow-switch-not-applied',
     "function lgvApplied(b){if(b==='qb'||b==='p2')return true;",
     "function lgvApplied(b){if(b==='qb'||b==='p2')return false;",
     'a switched-on shadow leg no longer counts in the hero, the tiles and the chart',
     'is not the account + the shadow 750'),
    ('strategy-lines-dashed',
     "o.id==='p2'))return 'none';",
     "o.id==='p2'))return '2 3';",
     'the strategy lines are dashed again (owner 11-25: every line a solid colour)',
     'the strategy lines are not solid'),
    ('render-throws',
     'const _nUncounted=_fwdDefs.length+_otherKeys.length;',
     'const _nUncounted=_fwdDefs.length+_otherKeys.length+_probeNoSuchHelper();',
     'the NT8 board throws a ReferenceError while it draws',
     'renderApp threw'),
    ('hero-label-lost',
     "BOOK #'+_bookRun+' \\u00b7 NT8 futures paper \\u00b7 net equity</span>',",
     "NT8 futures paper \\u00b7 net equity</span>',",
     'the hero no longer says BOOK #463 - NT8 futures paper',
     'the hero label is not BOOK'),
    ('money-cell-too-narrow',
     '.lg-tl-row .lg-c-pnl{flex:0 0 112px}',
     '.lg-tl-row .lg-c-pnl{flex:0 0 38px}',
     'the money cell of a trade row is too narrow, the figure runs into the points cell',
     'the money overflows its cell'),
    ('calendar-jump-lost',
     '<div class="lg-tl-day" data-lgday="\'+ds+\'"\'+dA(ds,ts)+\'>\'+dayHd(ds,ts)',
     '<div class="lg-tl-day">\'+dayHd(ds,ts)',
     'the trade list lost its day markers, so a calendar day tap no longer finds the day to scroll to',
     'the day headers read'),
    # LEDGER step 9: the NT8 trade panel
    ('nt8-panel-missing',
     'return;}window._ptRowId=id;window._ntPanelId=id;syncPanel();}});',
     'return;}window._ptRowId=id;}});',
     'a click on a trade row no longer opens the trade panel on NT8 (the id is still recorded)',
     'did not open the NT8 trade panel'),
    ('nt8-panel-takes-room-closed',
     'P.layer.remove();',
     "P.layer.style.cssText='position:absolute;top:0;left:100%;width:440px;height:900px;background:transparent;animation:none';",
     'a closed trade panel is parked off to the side instead of leaving the page, so it still takes room',
     'a closed trade panel takes room'),
    ('nt8-esc-dead',
     'if(e.defaultPrevented||e.isComposing||_lgPanelCovered(P.layer))return;',
     'return;',
     'Esc no longer closes the trade panel',
     'Esc did not close the NT8 trade panel'),
    ('nt8-outside-click-dead',
     "if(e.target===layer&&P.down!==false)ledgerTradePanelClose(id,'outside');",
     "if(false)ledgerTradePanelClose(id,'outside');",
     'a click or tap outside the trade panel no longer closes it',
     'outside the NT8 trade panel did not close it'),
    ('nt8-close-button-dead',
     "if(e.target.closest&&e.target.closest('[data-lgpanel-close]')){ledgerTradePanelClose(id,'button');return;}",
     "if(e.target.closest&&e.target.closest('[data-lgpanel-close]')){return;}",
     'the trade panel close button does nothing',
     'close button did not close the NT8 trade panel'),
    ('nt8-tickbox-opens-panel',
     "const skip=e=>!!(e.target&&e.target.closest&&e.target.closest('select,input,textarea,button,a,label,.lg-skip'));",
     'const skip=e=>false;',
     'a click on a tick box (or another control inside a row) opens the trade panel as well',
     'a click on a tick box (or another control in a row) opened'),
    ('nt8-wrong-trade-after-rerender',
     'const spec=panelSpec(String(id));',
     'const spec=panelSpec(String(ledgerTradePanelOf(PID)?((model().display[0]||{id:id}).id):id));',
     'after the list is redrawn the panel shows the first row of the list, not the trade that was opened',
     'the panel shows'),
    ('nt8-open-row-no-panel',
     "const rowOf=id=>{const t=_tSorted.find(x=>String(x.id)===String(id));return t?mk(t):null;};",
     "const rowOf=id=>{const t=_tSorted.find(x=>String(x.id)===String(id)&&x.open!==true);return t?mk(t):null;};",
     'the OPEN NOW row (a trade still open) opens no panel',
     'OPEN NOW row'),
    ('nt8-open-row-shows-net',
     "tag:r._open?'OPEN':(r._unc?'NOT BOOK':''),net:r._open?null:(+r.pnl||0)});",
     "tag:r._open?'OPEN':(r._unc?'NOT BOOK':''),net:(+r.pnl||0)});",
     'the panel of a trade still open shows its unrealised mark as a net',
     'must show no net'),
    ('nt8-panel-net-unsigned',
     "tag:r._open?'OPEN':(r._unc?'NOT BOOK':''),net:r._open?null:(+r.pnl||0)});",
     "tag:r._open?'OPEN':(r._unc?'NOT BOOK':''),net:r._open?null:Math.abs(+r.pnl||0)});",
     'the panel header shows a loser as a gain (the sign is lost)',
     'the panel net reads'),
    ('nt8-mono-hue-in-panel',
     "+'.lg-panel[data-lgpanel=\"nt8\"] .p2pn-hint{margin:0 0 8px;font-size:10px;line-height:1.6;color:var(--text3)}'",
     "+'.lg-panel[data-lgpanel=\"nt8\"] .p2pn-hint{margin:0 0 8px;font-size:10px;line-height:1.6;color:#7ac0ff}'",
     'a line in the NT8 part of the panel carries a hard-coded blue, so MONO is no longer hue-free',
     'in MONO the panel carries a colour with a hue'),
    ('nt8-panel-stays-when-trade-gone',
     "if(!spec){window._ntPanelId=null;ledgerTradePanelClose(PID,'gone');return;}",
     'if(!spec)return;',
     'the panel stays open on a trade that has left the board rows',
     'did not close when its trade left the list'),
    ('nt8-panel-stays-when-board-left',
     "try{if(!(activeTab==='augur'&&(augurSub==='paper2'||augurSub==='paper')))ledgerTradePanelClose('nt8','leave');}catch(e){}",
     '',
     'the panel stays on the page when the NT8 board is left',
     'leaving the NT8 board did not close its trade panel'),
    ('nt8-notes-editable',
     "return '<div class=\"p2pn-hint\" data-ntpnotes>NT8 PAPER keeps no notes.",
     "return '<textarea class=\"p2pn-ta\"></textarea><div class=\"p2pn-hint\" data-ntpnotes>NT8 PAPER keeps no notes.",
     'the notes slot has a box to type in, although NT8 keeps no notes',
     'editable control'),
    ('nt8-gallery-button-does-not-tick',
     'const sel=SEL();sel.add(r.id);',
     'const sel=SEL();',
     'OPEN IN GALLERY opens the gallery without ticking the trade on the list',
     'should tick this trade on the list first'),
    ('nt8-expand-missing',
     'class=\"p2pn-chip\" data-ntpexpand title',
     'class=\"p2pn-chip\" data-ntpexpandx title',
     'the chart slot has no EXPAND button',
     'the chart slot should have TRADE, FULL'),
    ('nt8-chart-chips-missing',
     '<button type=\"button\" class=\"p2pn-chip\" data-ntpz=\"trade\" title=\"frame the held window\">TRADE</button>',
     '',
     'the chart slot has no TRADE chip',
     'the chart slot should have TRADE, FULL'),
    ('nt8-cum-wrong',
     'run+=(+x.pnl||0);if(x.id===r.id)out=run;',
     'run+=(+x.pnl||0)+1;if(x.id===r.id)out=run;',
     'the panel CUM adds a dollar to every trade',
     'CUM reads'),
    ('nt8-slip-sign-flipped',
     "(sl>0?'lg-down':(sl<0?'lg-up':'lg-flat'))]",
     "(sl>0?'lg-up':(sl<0?'lg-down':'lg-flat'))]",
     'the panel colours a slip against us as a gain',
     'SLIP reads'),
    ('nt8-hold-in-wrong-unit',
     "['Hold',r._open?(X(durStr(r))+' so far'):X(durStr(r))],",
     "['Hold',r._open?(X(durStr(r))+' so far'):X(Math.floor((r.durationSecs||0)/60000)+'m')],",
     'the panel hold time divides seconds by 60000 and reads 0m',
     'numbers row Hold reads'),
    ('nt8-panel-in-the-page',
     'document.body.appendChild(layer);',
     "(document.getElementById('app')||document.body).appendChild(layer);",
     'the trade panel is put inside the page that every board redraw rebuilds',
     'the panel is inside #app'),
    ('nt8-phone-sheet-missing',
     '.lg-panel{top:auto;left:0;right:0;width:100%;max-height:88vh;',
     '.lg-panel{top:0;left:auto;right:0;width:440px;max-height:none;',
     'on a phone the trade panel is still a 440 px panel on the right instead of a bottom sheet',
     'on a phone the panel should be a bottom sheet'),
    ('nt8-panel-slot-order-wrong',
     "const LEDGER_PANEL_SLOTS=['chart','numbers','notes','actions'];",
     "const LEDGER_PANEL_SLOTS=['actions','chart','numbers','notes'];",
     'the trade panel slots come out in another order',
     'the panel slots come in the order'),
    ('nt8-chip-hues-fixed',
     ".replace(/#4a9edb/g,'var(--blue)').replace(/#e0a33a/g,'var(--yellow)').replace(/#8a8a8a/g,'var(--text4)')",
     '',
     'the EL / NT / TV chips in the panel keep their fixed blue and amber, so MONO is no longer hue-free',
     'in MONO the panel of the'),
    ('nt8-gallery-bars-by-position',
     'm.display.forEach(r=>{const x=crowOf(r,pno(r));',
     "m.display.forEach((r,i)=>{const x=crowOf(r,'P'+i);",
     'the chart rows (CHART pill, gallery, viewer) key their bars by the place in the list, so after a chip, a search or a sort the chart draws another trade',
     'drew the bars of another trade'),
    ('nt8-chart-pill-bars-by-position',
     "x=rows.find(q=>String(q._pid)===key);",
     "x0=rows.find(q=>String(q._pid)===key),x=x0&&Object.assign({},x0,{_no:'P'+rows.indexOf(x0)});",
     'the CHART pill caches its bars by the place of its row in the list',
     'CHART pill drew the bars of another trade'),
    ('nt8-open-n-charts-bars-by-position',
     "const picked=(window._paperCandleRows||[]).filter(x=>sel.has(x._pid));if(!picked.length)return;",
     "const picked=(window._paperCandleRows||[]).filter(x=>sel.has(x._pid)).map(x=>Object.assign({},x,{_no:'P'+(window._paperCandleRows||[]).indexOf(x)}));if(!picked.length)return;",
     'OPEN N CHARTS caches the bars of its ticked trades by their place in the list',
     'OPEN N CHARTS gallery drew the bars of another trade'),
    # ---- LEDGER step 11: the fixed page order, the own folds, one set of breakpoints, the previous board unchanged ----
    ('section-order-wrong',
     "cal:_p2Sec('cal',_lgvWrapP2(_pnUi.cal,'cal'))+_p2Sec('more',_pnUi.more)};",
     "cal:_p2Sec('more',_pnUi.more)+_p2Sec('cal',_lgvWrapP2(_pnUi.cal,'cal'))};",
     'the More stats fold comes before the calendar (owner 10-31: the calendar sits right under the tiles)',
     'the page sections run'),
    ('list-below-trades',
     "body='<div class=\"p2rh\">'+_p2Head+ledgerFrameHtml({id:'p2',cls:'lg-paper',top:_p2Top,side:_p2ListFold,rest:_p2Main,sideW:_p2W})+'</div>';",
     "body='<div class=\"p2rh\">'+_p2Head+ledgerFrameHtml({id:'p2',cls:'lg-paper',top:_p2Top,side:'',rest:_p2Main+_p2ListFold,sideW:_p2W})+'</div>';",
     'on a page narrower than two columns the strategy list comes after the trades and the own folds',
     'the page sections run'),
    ('own-folds-above-trades',
     "const _p2Main=_p2Sec('trades',tradesHtml)+_p2Cards;",
     "const _p2Main=_p2Cards+_p2Sec('trades',tradesHtml);",
     'the own folds are drawn above the trades list',
     'the page sections run'),
    ('own-section-removed',
     "+_p2Fold('reports','Daily reports',_p2SumRep,reportsHtml)",
     '',
     'the daily reports section is gone from the board',
     'the folds on the board read'),
    ('fold-summary-empty',
     "+_p2Fold('nt','NinjaTrader \\u00b7 detail',_p2Xs(_p2SumNt),bridgeHtml)",
     "+_p2Fold('nt','NinjaTrader \\u00b7 detail','',bridgeHtml)",
     'the NinjaTrader detail fold has no summary line',
     'has no summary line'),
    ('fold-summary-stray-markup',
     "+_p2Fold('recon','Cross-engine \\u00b7 do they agree?',_p2Xs(_p2SumRec),reconcileHtml)",
     "+_p2Fold('recon','Cross-engine \\u00b7 do they agree?',_p2Xs(_p2Xs(_p2SumRec+' <b>')),reconcileHtml)",
     'the cross-engine summary shows escaped markup as text',
     'stray markup'),
    ('fold-summary-two-lines',
     ".p2fold-sum{flex:0 1 auto;min-width:0;text-transform:none;",
     ".p2fold-sum{max-width:70px;white-space:normal!important;flex:0 1 auto;min-width:0;text-transform:none;",
     'the summary of a fold wraps onto several lines',
     'the summary must stay on one line'),
    ('fold-does-not-open',
     "p2FoldApply(el,el.getAttribute('aria-expanded')!=='true')",
     "p2FoldApply(el,false)",
     'a click on a fold header never opens it',
     'a click did not open it'),
    ('fold-not-remembered',
     "try{localStorage.setItem('el_lg_'+key+'_nt8',on?'1':'0');}catch(e){}",
     "try{}catch(e){}",
     'the open / closed choice of a fold is not written to localStorage',
     'is not remembered'),
    ('fold-body-empty',
     "+_p2Fold('gate','Did the gate do its job?',_p2SumGate,gateAuditInner)",
     "+_p2Fold('gate','Did the gate do its job?',_p2SumGate,'')",
     'the gate audit fold opens on nothing',
     'has an empty body'),
    ('fold-open-by-default',
     'const on=p2FoldGet(key,o.open);',
     'const on=p2FoldGet(key,true);',
     'every fold starts open',
     'to start with'),
    ('phone-list-fold-open',
     "{cls:'p2fold-list',open:(window.innerWidth||1400)>600}",
     "{cls:'p2fold-list',open:true}",
     'the strategy list fold starts open on a phone, so the trades start a screen lower',
     'the trade list starts'),
    ('phone-folds-push-list-down',
     '.p2fold-row{display:flex;align-items:flex-start;gap:8px;min-width:0}',
     '.p2fold-row{display:flex;align-items:flex-start;gap:8px;min-width:0;min-height:260px}',
     'the closed folds above the trades take a screen of room on a phone',
     'the trade list starts'),
    ('private-breakpoint',
     "'.p2cw{position:relative;margin:12px 0 22px}'",
     "'.p2cw{position:relative;margin:12px 0 22px}@media (max-width:933px){.p2cw{margin-bottom:20px}}'",
     'the board brings a width of its own (933 px)',
     'outside the house set'),
    ('private-container-width',
     '@container p2tl (max-width:920px)',
     '@container p2tl (max-width:899px)',
     'the trade list narrow-box rule steps at a width of its own (899 px)',
     'outside the house set'),
    ('calendar-default-private-width',
     "if(v==='1'||v==='0')return v==='1';return (window.innerWidth||1200)>600;})();",
     "if(v==='1'||v==='0')return v==='1';return (window.innerWidth||1200)>=760;})();",
     'the calendar opens by default from 760 px instead of above 600',
     'the calendar fold is'),
    ('mono-hue-in-fold',
     ".p2st-nt{font-weight:600;color:var(--text2)}",
     ".p2st-nt{font-weight:600;color:#3fb88a}",
     'the NinjaTrader count of the status sentence is drawn in a fixed green, so MONO is no longer hue-free',
     'MONO has a hue'),
    ('mono-sentence-red',
     '[data-theme="mono"] .p2st-nt.p2st-bad{color:var(--text);text-decoration:underline;text-underline-offset:3px}',
     '',
     'the red NinjaTrader count of the status sentence keeps its hue in MONO',
     'MONO has a hue'),
    ('mono-needs-hue',
     '[data-theme="mono"] .p2needs{border-color:var(--text2);background:transparent}[data-theme="mono"] .p2needs-k{color:var(--text)}',
     '',
     'the NEEDS YOU banner keeps its red border and tint in MONO',
     'MONO has a hue'),
    ('mono-chip-dot-hue',
     """'[data-theme="mono"] .p2rh .p2dot[style*="e0a33a"]{background:var(--text2)!important}'""",
     "''",
     'the amber dots of the status chips keep their hue in MONO',
     'MONO has a hue'),
    ('warning-count-dropped',
     "if(pr.length)add('recon','Reconcile: '+pr.length+' problem'+(pr.length===1?'':'s'),pr.join(' | '));",
     "if(pr.length)add('recon','Reconcile: problems',pr.join(' | '));",
     'the reconcile warning (status tooltip and chip) says problems but not how many',
     'lost the reconcile warning count'),
    ('warning-chips-lost',
     "'<div class=\"p2chips\">'+_p2Status+_p2WarnChips+'</div>'",
     "'<div class=\"p2chips\">'+_p2Status+'</div>'",
     'the warning chips are gone from the status fold',
     'the warning chips are not inside the status line'),
    ('refresh-missing',
     "{cls:'p2fold-status',sec:false,tip:tip,act:_wdSw+rf}",
     "{cls:'p2fold-status',sec:false,tip:tip,act:_wdSw}",
     'REFRESH is gone from the status line',
     'REFRESH'),
    ('refresh-folded',
     "'<div class=\"p2chips\">'+_p2Status+_p2WarnChips+'</div>',{cls:'p2fold-status',sec:false,tip:tip,act:_wdSw+rf}",
     "'<div class=\"p2chips\">'+_p2Status+_p2WarnChips+rf+'</div>',{cls:'p2fold-status',sec:false,tip:tip,act:_wdSw}",
     'REFRESH is inside the closed status fold',
     'REFRESH is folded away'),
    # ---- LEDGER step 12: ONE page frame, the status line under the hero, the chart foot, the Filters row of the strategy list ----
    ('frame-full-width',
     '.lg-frame{max-width:1320px;margin:0 auto;box-sizing:border-box}',
     '.lg-frame{max-width:none;margin:0 auto;box-sizing:border-box}',
     'the shared page frame has no max width any more: NT8 runs the full width of the window again',
     'the page frame is not at most 1320px wide'),
    ('sidebar-frame-not-full-width',
     '.lg-frame.lg-lside{display:grid;max-width:none;',
     '.lg-frame.lg-lside{display:grid;max-width:1320px;',
     'on a wide window the sidebar frame no longer uses the full width of the page',
     'the sidebar frame must run the full width of its parent'),
    ('one-column-on-laptop',
     '.lg-frame.lg-lside{display:grid;max-width:none;',
     '.lg-frame.lg-lside{display:block;max-width:none;',
     'from 1100 px the page is one column: the sidebar with the strategy list no longer stands beside the chart',
     'from 1100 px the page frame is not two columns'),
    ('list-not-in-side-panel',
     ('side:_p2TopS.hero+_p2TopS.status+\'<div data-p2col="side" data-p2sec="list" style="min-width:0">\'+_p2Rail+\'</div>\'+ledgerDetailsHtml(\'p2\',_p2Sec(\'more\',_pnUi.more)+_p2Cards),',
      "              rest:_p2Sec('trades',tradesHtml)})+'</div>';"),
     ("side:_p2TopS.hero+_p2TopS.status+ledgerDetailsHtml('p2',_p2Sec('more',_pnUi.more)+_p2Cards),",
      '              rest:_p2Sec(\'trades\',tradesHtml)+\'<div data-p2col="side" data-p2sec="list" style="min-width:0">\'+_p2Rail+\'</div>\'})+\'</div>\';'),
     'on a laptop the strategy list is drawn under the trades, not in the sidebar',
     'the frame side panel [data-lgframe-side] holds'),
    ('grid-under-1100',
     '.lg-frame-top,.lg-frame-side,.lg-frame-side-in,.lg-frame-rest{min-width:0}',
     '.lg-frame-top,.lg-frame-side,.lg-frame-side-in,.lg-frame-rest{min-width:0}@media (min-width:601px) and (max-width:1099px){.lg-frame.lg-frame-2{display:grid;grid-template-columns:minmax(0,1fr) 260px;column-gap:20px;align-items:start}.lg-frame-2>.lg-frame-top{grid-column:1;grid-row:1}.lg-frame-2>.lg-frame-side{grid-column:2;grid-row:1}.lg-frame-2>.lg-frame-rest{grid-column:1/-1;grid-row:2}}',
     'the frame is a two-column grid below 1100 px as well, so a tablet page puts the list beside the calendar',
     'under 1100 px the page frame must be one column'),
    ('sidebar-not-sticky',
     '.lg-lside>.lg-frame-side>.lg-frame-side-in{position:sticky;top:96px;bottom:auto;overflow-x:hidden;overflow-y:auto;max-height:calc(100vh - 104px);',
     '.lg-lside>.lg-frame-side>.lg-frame-side-in{position:static;top:96px;bottom:auto;overflow-x:hidden;overflow-y:auto;max-height:calc(100vh - 104px);',
     'the sidebar no longer stays in view while the trades scroll',
     'the sidebar inner box is not sticky'),
    ('sidebar-below-kpi-row',
     '.lg-has-kpis.lg-lside>.lg-frame-side{grid-row:1/4}',
     '.lg-has-kpis.lg-lside>.lg-frame-side{grid-row:2/4}',
     'the sidebar starts beside the chart, one row under the KPI tiles',
     'the sidebar is not the left column beside the KPI row'),
    ('list-not-scrolling-inside',
     '.lg-lside>.lg-frame-side>.lg-frame-side-in{position:sticky;top:96px;bottom:auto;overflow-x:hidden;overflow-y:auto;max-height:calc(100vh - 104px);',
     '.lg-lside>.lg-frame-side>.lg-frame-side-in{position:sticky;top:96px;bottom:auto;overflow-x:hidden;overflow-y:visible;max-height:none;',
     'the sidebar no longer scrolls inside its own box: a long strategy list runs off the window',
     'the sidebar does not scroll inside its own box'),
    ('trades-under-the-sidebar',
     '.lg-lside>.lg-frame-rest{grid-column:2;grid-row:2;min-width:0}',
     '.lg-lside>.lg-frame-rest{grid-column:1/-1;grid-row:2;min-width:0}',
     'the trades list runs under the sidebar as well instead of staying in the main column',
     'the trades list is not under the top block, in the main column'),
    ('drag-bar-back',
     'side:_p2TopS.hero+_p2TopS.status+\'<div data-p2col="side"',
     'handle:\'<div data-p2side></div>\',side:_p2TopS.hero+_p2TopS.status+\'<div data-p2col="side"',
     'the old drag bar is back on the sidebar, which has a fixed width',
     'the drag bar [data-p2side] is still on the page'),
    ('status-under-chart',
     # re-anchored 11-14: the paper boards stack by LEDGER_PAPER_TOP_ORDER since 10-31; the old flag no longer moves them
     "const LEDGER_PAPER_TOP_ORDER=['hero','status','stats','pills','chart','cal','more'];",
     "const LEDGER_PAPER_TOP_ORDER=['hero','stats','pills','chart','status','cal','more'];",
     'the status line sits under the chart instead of directly under the hero',
     'the status line is not directly under the hero'),
    ('status-in-hero-chips',
     ("chips:''});", 'status:_p2NeedsYou+_p2StatFold,'),
     ('chips:_p2StatFold});', "status:'',"),
     'the status fold is back in the hero chip row (as in step 11) instead of the status line under the hero',
     'the status line is not directly under the hero'),
    ('hero-chips-not-empty',
     "chips:''});",
     'chips:_p2WarnChips});',
     'the warning chips are drawn in the hero chip row again (as well as in the status line)',
     'the hero chip row must be empty'),
    ('chart-caption-line-back',
     "const _rhFoot='';",
     'const _rhFoot=\'<div class="lg-chart-foot" data-lgchartfoot="p2"><span class="p2rhkey">Cumulative P&amp;L</span></div>\';',
     'the caption line under the chart is back (owner 12-01, board 209: gone)',
     'chart feet [data-lgchartfoot]'),
    ('all-pill-words-lost',
     "ledgerRangeDdHtml('p2',_pcw,'data-pcwin',{ALL:'All trades'",
     "ledgerRangeDdHtml('p2',_pcw,'data-pcwin',{GONE:'All trades'",
     'the words of the old chart caption are not in the hover of the ALL pill',
     'the hover of the ALL pill does not carry the chart caption'),
    ('kpi-row-gone',
     'kpis:_p2TopS.stats,top:_p2TopS.chart+',
     "kpis:'',top:_p2TopS.stats+_p2TopS.chart+",
     'on a laptop the KPI tiles are no longer the one row across the top (owner 11-30, board 198)',
     'KPI row'),
    ('filters-open-by-default',
     'const LEDGER_FILTERS_OPEN=false;',
     'const LEDGER_FILTERS_OPEN=true;',
     'the Filters row of the strategy list starts open',
     'the Filters row is open to start with'),
    ('filters-control-lost',
     "+'<div class=\"p2pills\"><span class=\"p2pill'+(PBASE?' on':'')+'\" data-pbase role=\"switch\"",
     "+'<div class=\"p2pills\"><span class=\"p2pill'+(PBASE?' on':'')+'\" data-pbasegone role=\"switch\"",
     'the Baselines only pill is dropped from the Filters row',
     'a filter control is not inside the Filters row'),
    ('filters-not-after-header',
     ("filters:ledgerFiltersHtml({id:'p2',sum:_pnX(_pnFiltSum),body:_pnFilt}),", 'foot:_pnFoot})'),
     ("filters:'',", "foot:ledgerFiltersHtml({id:'p2',sum:_pnX(_pnFiltSum),body:_pnFilt})+_pnFoot})"),
     'the Filters row sits at the foot of the strategy list instead of right after its header',
     'the Filters row is not the first thing in the strategy list'),
    ('filters-summary-stale',
     "const _pnFiltSum=[{ALL:'Both',RAW:'Raw',ML:'ML'}[PKIND]||PKIND,",
     "const _pnFiltSum=['Both',",
     'the Filters summary says Both whatever Raw / ML is set to',
     'the Filters summary reads'),
    ('filters-dont-open',
     "const id=b.getAttribute('data-lgfilt'),on=b.getAttribute('aria-expanded')!=='true';",
     "const id=b.getAttribute('data-lgfilt'),on=false;",
     'a click on the Filters row never opens it',
     'a click did not open it and show every control'),
    ('filters-not-remembered',
     '  ledgerFiltersSet(id,on);',
     '  void 0;',
     'the open / closed choice of the Filters row is not stored',
     'is not stored in localStorage el_lg_filters_p2'),
    ('filters-open-not-read-back',
     'const open=o.open!=null?!!o.open:ledgerFiltersOpen(id),has=!!o.body;',
     'const open=o.open!=null?!!o.open:!!LEDGER_FILTERS_OPEN,has=!!o.body;',
     'the stored Filters choice is never read back: a filter tap (a redraw) or a reload closes the open row',
     'did not stay open across a redraw of the board'),
    ('mono-hue-in-filters',
     '.lg-filters-sum{flex:1 1 auto;min-width:0;letter-spacing:.3px;text-transform:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
     '.lg-filters-sum{flex:1 1 auto;min-width:0;letter-spacing:.3px;text-transform:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#3fb88a}',
     'the Filters summary is drawn in a fixed green, so MONO is no longer hue-free',
     'MONO has a hue'),
    ('roster-line-gone',
     '+\'<b style="color:\'+(rt?\'#1d9e75\':\'#e0c341\')+\'">\'+rt+\'/\'+rs.length+\' Realtime</b>\'',
     "+''",
     'the NinjaTrader detail fold one-line read loses its roster line (how many of its strategies are Realtime)',
     'roster line'),
    ('roster-table-gone',
     'const strat=(B.strategies||[]).map(r=>\'<tr><td style="font-weight:600">\'',
     'const strat=([]).map(r=>\'<tr><td style="font-weight:600">\'',
     'the NinjaTrader detail fold, detail on, draws the STRATEGY table heading with no strategy rows under it',
     'roster table'),
    ('demo-cash-gone',
     "              +(demo?' \xb7 demo cash '+elMoney(+demo.cash||0):'')",
     "              +''",
     'the one-line read of the NinjaTrader detail fold drops the demo cash figure',
     'no demo cash figure'),
    ('demo-cash-detail-gone',
     "+(demo?' \xb7 demo cash '+elMoney(+demo.cash||0):'')+'</div>'",
     "+''+'</div>'",
     'the NinjaTrader detail fold, detail on, drops the demo cash figure from its connected line',
     'no demo cash figure'),
    ('data-feed-line-gone',
     'const dataHtml=_dataWarn.length',
     'const dataHtml=false&&_dataWarn.length',
     'the DATA FEED warning line is never drawn in the 10s capture fold, whatever the feed warnings say',
     'DATA FEED line missing'),
    ('data-feed-line-on-healthy-feed',
     'const dataHtml=_dataWarn.length',
     'const dataHtml=(_dataWarn.length||1)',
     'the DATA FEED warning line is drawn (empty) on a healthy feed',
     'DATA FEED line is drawn although'),
    ('data-feed-not-deduped',
     '(Array.isArray(L.warnings)?L.warnings:[]).forEach(w=>seen.add(String(w)));',
     "(Array.isArray(L.warnings)?L.warnings:[]).forEach(w=>seen.add(String(w)+' ['+k+']'));",
     'the DATA FEED line repeats a warning once per leg instead of listing each distinct warning once',
     'DATA FEED line lists'),
    ('roll-artifact-bit-gone',
     "+(a.rollN?R('Roll artifact',",
     "+(false&&a.rollN?R('Roll artifact',",
     'the strategy row no longer says how much of its net is a roll-splice artifact',
     'roll artifact bit'),
    ('roll-badge-gone',
     'const roll=t.roll_artifact?',
     'const roll=false?',
     'the ROLL badge is never drawn on a roll-splice trade row',
     'ROLL badge'),
    ('roll-splice-line-gone',
     "if(t.roll_artifact)lines.push(['Roll splice',",
     "if(false)lines.push(['Roll splice',",
     'the trade panel of a roll-splice trade has no Roll splice line in its notes',
     'no Roll splice line'),
    ('strategy-chip-gone',
     "+(def.chip?(' &middot; '+_pnX(def.chip)):''))",
     "+(false&&def.chip?(' &middot; '+_pnX(def.chip)):''))",
     'a strategy row never shows the chip its definition declares',
     'is not on its row'),
    ('strategy-chip-on-wrong-row',
     "+(def.chip?(' &middot; '+_pnX(def.chip)):''))",
     "+((def.chip||true)?(' &middot; '+_pnX(def.chip||PAPER_LEG_DEFS.find(x=>x.chip).chip)):''))",
     'a strategy without a chip of its own is given another strategy chip',
     'leaked onto the row'),
    # ---- NT8 BOARD FIX 2026-10-09: NEEDS YOU, the status sentence, the auto-recover switch, System health, Forward tests closed, hand-closed trades ----
    ('needs-you-gone',
     "const H=_p2Nt.held.filter(h=>h&&typeof h==='object');",
     "const H=[];",
     'the NEEDS YOU banner is never drawn, whatever the bridge holds back',
     'NEEDS YOU banner(s) on the board'),
    ('nt-count-never-red',
     'const ntBad=!B||B.up===false||!F.nExp||F.run<F.nExp;',
     'const ntBad=false;',
     'the NinjaTrader count of the status sentence is never red, even when fewer strategies run than should',
     'NinjaTrader count must be red'),
    ('wd-switch-hidden',
     'act:_wdSw+rf',
     'act:rf',
     'the auto-recover switch is not on the status line any more (only REFRESH is)',
     'auto-recover switch is not on the status line'),
    ('night-words-gone',
     "const _wdNight=(_NM&&_NM.active)?('NinjaTrader off for the night until '+(_wdUntil||'the morning')):'';",
     "const _wdNight='';",
     'the auto-recover switch says nothing about night mode, on a laptop or on a phone',
     'switch must say'),
    ('health-parent-not-opened',
     "if(ph&&ph!==fh&&ph.getAttribute('aria-expanded')!=='true')p2FoldApply(ph,true);",
     "",
     'a warning chip opens the card it explains but leaves the System health fold round it closed',
     'did not open the System health fold'),
    ('fwd-open-by-default',
     'if(window._paperFwdOpen==null)window._paperFwdOpen=!!APREF.paperFwdOpen2;',
     'if(window._paperFwdOpen==null)window._paperFwdOpen=!APREF.paperFwdOpen2;',
     'the Forward tests & controls group starts open again',
     'closed by default'),
    ('health-starts-open',
     "{cls:'p2fold-health',tip:_p2HealthSum.tip}",
     "{cls:'p2fold-health',tip:_p2HealthSum.tip,open:true}",
     'the System health fold starts open',
     'health fold is open to start with'),
    ('hand-exit-unlabelled',
     "if(/^close$/i.test(xs)||pprim(t.manual_exit)){",
     "if(false){",
     'the trade panel of a trade closed by hand (exit_signal Close, or a manual_exit note) does not say so',
     'has no closed by hand Exit reason line'),
    ('manual-exit-note-gone',
     "if(pprim(t.manual_exit))lines.push(['Manual exit',",
     "if(false)lines.push(['Manual exit',",
     'the trade panel drops the manual_exit note of a trade closed by hand',
     'has no Manual exit line'),
]


def _selftest_one(path):
    """One pass of the probe over a built copy. Other sessions render on this machine too, so a pass that comes back INCONCLUSIVE (a
    Chrome that timed out or died under load) is tried again, up to three times, with a longer wait."""
    code, lines = run(path, 420)
    for _ in range(2):
        if code != INCONCLUSIVE:
            break
        code, lines = run(path, 420)
    return code, lines


def selftest(jobs=3, only=None):
    """Exit 0 when the gate FAILS every MUTANT of the current index.html - each one for the reason it names - and PASSES the real
    file; 1 when an expectation breaks; 2 when a mutant cannot be built (its anchor moved). only = a comma separated list of mutant
    names: render just those (and skip the pass on the real file) - for quick work on a few checks; the full run is the gate."""
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = io.open(os.path.join(root, 'index.html'), encoding='utf-8', newline='').read()
    t0 = time.time()
    tmpdir = tempfile.mkdtemp(prefix='paperprobe-selftest-')
    todo = []
    only_set = set(x.strip() for x in only.split(',') if x.strip()) if only else None
    try:
        if only_set is not None and only_set - set(m[0] for m in MUTANTS):
            print('SELFTEST: INCONCLUSIVE -- no such mutant: %s' % ', '.join(sorted(only_set - set(m[0] for m in MUTANTS))))
            return INCONCLUSIVE
        for name, anchor, repl, why, expect in MUTANTS:
            if only_set is not None and name not in only_set:
                continue
            built = src
            for a_, r_ in (zip(anchor, repl) if isinstance(anchor, tuple) else [(anchor, repl)]):
                n = built.count(a_)
                if n != 1:
                    print('SELFTEST: INCONCLUSIVE -- mutant %r cannot be built: its anchor appears %d times in index.html (expected once). '
                          'Update MUTANTS in tools/paper_render_probe.py: %r' % (name, n, a_))
                    return INCONCLUSIVE
                built = built.replace(a_, r_)
            path = os.path.join(tmpdir, 'index_%s.html' % name)
            io.open(path, 'w', encoding='utf-8', newline='').write(built)
            todo.append((name, why, expect, path))
        if only_set is None:
            todo.append(('(current index.html)', 'the real file must PASS', None, None))
        bad, unrendered = [], []

        def judge(t, code, lines):
            name, why, expect, path = t
            first = lines[0] if lines else '(no output)'
            if code == INCONCLUSIVE:             # Chrome never produced a readout (three tries): says nothing about the gate
                print('-- %s: could not be rendered (%s)' % (name, first[:120]), flush=True)
                unrendered.append(name)
                return
            if path is None:
                print('-- current index.html: %s' % first, flush=True)
                if code != PASS:
                    bad.append('the current index.html did not PASS (exit %d): %s' % (code, ' | '.join(lines[:3])))
                return
            hit = [l.strip() for l in lines if expect in l]
            if code != FAIL:
                print('-- mutant %s: NOT CAUGHT (exit %d)' % (name, code), flush=True)
                bad.append('mutant %s was NOT caught (exit %d) -- the gate has gone blind to: %s' % (name, code, why))
            elif not hit:
                print('-- mutant %s: caught, but not for the reason it names' % name, flush=True)
                bad.append('mutant %s failed the gate, but %r is in none of its failures -- the check that should catch "%s" is blind: %s'
                           % (name, expect, why, ' | '.join(l.strip() for l in lines[1:3])))
            else:
                print('-- mutant %s: caught -- %s' % (name, ' '.join(hit[0].split())[:150]), flush=True)

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
            futs = dict((ex.submit(_selftest_one, t[3]), t) for t in todo)
            for f in concurrent.futures.as_completed(futs):       # each verdict is printed as soon as its build has been rendered
                try:
                    code, lines = f.result()
                except Exception as e:                       # a crash is not a catch
                    code, lines = INCONCLUSIVE, ['SELFTEST: the pass crashed: %s' % e]
                judge(futs[f], code, lines)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if bad:
        print('SELFTEST: FAIL (%.1fs)' % (time.time() - t0))
        for b in bad:
            print('  - ' + b)
        return FAIL
    if unrendered:
        print('SELFTEST: INCONCLUSIVE -- %d build(s) could not be rendered (Chrome timed out under load): %s' % (len(unrendered), ', '.join(unrendered)))
        return INCONCLUSIVE
    if only_set is not None:
        print('SELFTEST (only %d mutants): PASS -- each caught for the reason it names (%.1fs)' % (len(todo), time.time() - t0))
        return PASS
    print('SELFTEST: PASS -- gate caught %d/%d broken builds, each for the reason it names, and passed the current one (%.1fs)'
          % (len(MUTANTS), len(MUTANTS), time.time() - t0))
    return PASS


def main(argv=None):
    try:                       # leg labels carry non-ASCII; a cp1252 console must not crash the gate
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--file', default=None, help='gate this file as if it were index.html')
    ap.add_argument('--selftest', action='store_true',
                    help='assert FAIL on every MUTANT of index.html, each for the reason it names, then PASS on the real file')
    ap.add_argument('--jobs', type=int, default=4, help='--selftest: how many broken builds are rendered side by side (default 4)')
    ap.add_argument('--only', default=None, help='with --selftest: only these mutants (comma separated names), and skip the pass on the current file')
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest(args.jobs, args.only)
    alt = os.path.abspath(args.file) if args.file else None
    if alt and not os.path.isfile(alt):
        print('PAPERPROBE: INCONCLUSIVE -- --file not found: %s' % alt)
        return INCONCLUSIVE
    code, lines = run(alt)
    for ln in lines:
        print(ln)
    return code


if __name__ == '__main__':
    try:   # any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kill_on_exit
        kill_on_exit.install()
    except Exception:
        pass
    sys.exit(main())
