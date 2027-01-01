#!/usr/bin/env python3
"""
tools/webull_board_probe.py -- render gate for LEDGER > WEBULL PAPER (augurSub 'qqqpaper').

WHY THIS EXISTS
---------------
tools/home_render_probe.py gates REAL's LEDGER board on every ship that touches index.html. The
WEBULL PAPER board moved onto the same shared parts (hero + range pills in step 4, the shared
equity chart in step 5) but its only probe then, tools/qqq_overview_probe.py (retired 2026-10-08, its record pass moved here),
was a long hand-run verification tool, not a gate. This is the per-board render probe the LEDGER adoption contract
asks for (SHARED_PARTS_CONTRACT.md section 5, LEDGER_UNIFY_SCOPE.md appendix B), short enough for
`wt.py ship`, wired in exactly as REAL's is.

WHAT IT DOES
------------
Serves the repo over loopback, loads index.html in an iframe the way the HOME gate does, waits
for the signed-out screen and keeps it off the page, then hands the board a fixed copy of the
box's status doc (tools/fixtures/qqq_exec_box1005.json: the box's own _build_doc output on
2026-10-05 from a read-only copy of its files, account ids scrubbed; 47 trades from 2026-09-03,
data-caveat days, the NOISE #304 -> #382 run change, ENGU-Q flat since 2026-09-28). Nothing
touches the network or Firestore.

Cases: laptop 1366x768 | phone 375x812, x dark | mono, each a fresh render on ALL. Then one
interaction run on the laptop (Retired group open / close - ENGU-Q #335, a no-order tracker again since 2026-10-09; a
chart scrub writing the hero and putting it back, a legend switch remembered), the FRESHNESS variants below, and one render with
?oldboards=1 (a flag that changes nothing any more). The page's clock is pinned (window.__qbNowMs) so the fixed doc is judged the same
way on every run: the plain cases see it 24 s after it was written, in the session.

FRESHNESS variants (laptop, dark; sweep 2026-10-05 findings 8, 9, 20-24), each the fixture with
a few fields moved and the clock pinned: fresh in the session; 5 minutes old in the session;
Saturday noon with Friday's 15:58 doc; Monday 08:50 before the open with Friday's doc; a quiet
evening doc 6 minutes old (must NOT read silent); a quiet Saturday doc written after Friday's
close (not silent, but its today figures are Friday's); a weekend wedge (Saturday 17:11 doc on
Sunday, with the box's promised 10-minute cadence); KEEL 4 sessions old; publish failures and a
75 s stall; a gap before the latest save with no failed-save event (UPDATES PAUSED, never
UPDATES FAILING); orders halted; Monday 09:30:30 with Friday's doc (the 90 s after the open must
not hide a frozen doc); Monday 09:31 with a 09:25 doc (the 90 s grace after the open holds);
Friday's doc seen Monday 08:50 with the book armed (PAPER, lease ok) and the System section open
(neither Orders view may still say PAPER / Sending orders); and the same doc on a page whose own
read failed (the top chip blames the page, not the box). Third pass (review 2026-10-05): saves
still failing after the box's 10-minute publish_down event (the page remembers the count going
up); KEEL one session behind on Saturday (the rebuild did not land) and on Monday at 17:00 (the
rebuild is still to come); Tuesday 08:00 before the open with the last session's 75 s stall
(never 'TODAY'); and HOME with Friday's doc on Saturday, laptop and phone (the top bar WEBULL
chip must read STALE away from the board). Fourth pass (review 2026-10-05): the doc listener is
the BOARD's only again (it must not want to run on HOME, and must on the board), so away from the
board the top chip judges its copy as of the page's last check and says 'checked HH:MM' (HOME
checked 30 min ago on a fresh doc: FLAT, never STALE; a .get() landing on HOME redraws the chip in
place); a page that comes back hours later with a higher failed-save count, and a cached first
copy, never raise UPDATES FAILING; Monday 08:50 with a Saturday 17:11 doc and no promised cadence
reads silent; a pause whose last good save was on an earlier day leaves its length out; this
page's own read failure reads THIS PAGE CANNOT READ in the hero and strip, never BOX SILENT; an
open position (WEBULL 1 OPEN, leg pill in colour) and the same position on a silent box (leg pill
grey); a blocked book (WEBULL BLOCKED); Thanksgiving noon with a fresh doc (market closed, not
silent); the 30 s freshness timer exists and its body, run with the clock 5 min on and no new
doc, turns the chip and the hero silent; and the calendar (Thanksgiving closed, the day after a
13:00 close, Friday 2027-12-31 open). The top chip must be drawn, visible, inside the viewport
and not covered, in every case. The
System LAST TICK verdict is read on the quiet evening (fresh) and the armed Monday (stale), and
the box's own NOT READY flag must be greyed on every silent doc. Each asserts the hero's freshness chips
(BOX SILENT / KEEL / UPDATES FAILING / UPDATES PAUSED / BOX STALLED), the status strip, the
hero's today word, the daily-stop caption, the orders header, the leg's TODAY label, the dimming
of every figure from an earlier day, the Account 'as of' + STALE + the dated change + the grey
reconcile line, the NOISE KEEL sentence, the Orders pill, and the top bar WEBULL chip.
Sixth pass (review 2026-10-05): one failed save (a publish_down event with a count of 1, or a rise
of 1 between two saves) never raises UPDATES FAILING; KEEL counts only closed sessions (Monday 08:00
on Thursday's data is 1 session old; Monday in the session on Tuesday's data is 3) and a missed
rebuild raises its chip on Saturday; a cached listener snapshot after a read error still reads THIS
PAGE CANNOT READ; a page shown again away from the board reads at most once per 5 min (30 s on the
board); an open position on a silent box says 'last seen $600.52 at 10:03', never 'now', with its
Open and UNREALIZED figures grey; and three key variants again in MONO at 390x844 (Saturday with
Friday's doc, the page's own failed read, the open position on a silent box). Every variant: no
NaN / undefined / [object Object] on the page, and a phone variant does not scroll sideways.

WHAT IT ASSERTS
---------------
Per case:
  * renderApp returned, no uncaught exception, unhandled rejection or console.error
  * the hero ids are there and the big number reads as money; the pills read TODAY 1W 1M 3M YTD ALL
  * the shared chart is drawn at >= 200 px on the laptop and >= 150 px on the phone, with
    >= 2 [data-lgdate] and >= 2 [data-lgtick], [data-lgband] (caveat days) and [data-lgmark]
    (the run change, named with its family), the three strategy lines ORB #314 / ENGU-Q #335 /
    NOISE #382 in the legend with 16 px icons, and the caveat / book-only key under it
  * the Retired group is there, collapsed by default, says 'flat since 2026-09-28', and only ORB and
    NOISE are live rows: ENGU-Q #335 is a TRACKER since 2026-10-09 (owner decision ~20:20 MST, MANAGER #113 - no
    orders; its would-be trades are in the Shadow fold), its 09-17..09-28 Webull trades in its Retired row, still counted
  * every trade row names family + run number ('NOISE #382'), never a bare 'ENGUQ' / 'ORB', and the
    run is the one that took the trade (counts per name match the fixture: NOISE #304 / #382 ...)
  * the faint lines: ONE dotted pattern (2 3) in each line's colour on dark; under MONO (every colour grey) three different dashes
  * on a phone the page does not scroll sideways
  * no BOX SILENT chip on the fresh doc, and the top bar carries the WEBULL chip (FLAT)
Interaction run: the Retired group opens (ENGU-Q's row appears, the choice is stored) and closes;
a scrub at the left edge writes $0.00 and 'start of the range' into the hero, at the right edge
the closed P&L of record, and leaving puts the hero back; a legend switch is remembered.

STATS (LEDGER unify step 6, 2026-10-05): the board's own stat tiles are TRADING-LOG's shared strip now.
Every plain case: the four [data-lgstat] tiles (WIN RATE, PROFIT FACTOR, MAX DRAWDOWN, TRADES) in that
order under the chart, a percent / a ratio / a positive dollar amount / a count, each equal to a
recomputation here from the fixture (P&L of record, close day, walked in exit order), the PROFIT FACTOR
line ('$276 won · $304 lost') and the MAX DRAWDOWN line included. Thirteen stats cases (the ninth to the thirteenth - the unlisted strategy leg, ENGU-Q holding a position, no leg retired - are described under STEPS 7 + 10) with today pinned to
2026-10-05: ALL; 1W (trades that closed on or after 09-28) on the laptop; 1W again on a 390x844 phone in
MONO with More stats open; ALL with one September loss turned into a $0 trade, which must be neither a
win nor a loss in the tiles ('1 even') and in the calendar's month '% won'; TODAY (one trade); 1M on a
375x812 phone with More stats open; TODAY with today pinned to 2026-10-06 (no trade closed yet) with More
stats open, which must still show the Account rows (equity, cash, Open exposure, Daily loss limit,
slippage) under 'No trades in this range.'; and ALL with a shadow row worth $5,000 closed today, which
must leave the tiles, More stats, the hero and the trade list unchanged (the board drops a shadow row once,
where its trade list is built). Each 'More stats open' case opens it the way a reload
does (stored '1', nothing in memory) and must draw it open; its values are checked against the fixture
(Net P&L, Max drawdown, Current streak walked in exit order, Broker made, Book figure over the same trades,
Book-only trades, Fill coverage, best and worst trade, an Average hold that is not '--'), the account's change
is named for its day ('today' on the fresh doc; the TODAY-before-the-first-exit case runs its clock at
2026-10-06 08:00, so it must read 'Account change on Mon 10-05'), under MONO no value or bar has a hue,
'No trades in this range.' keeps at least 8 px above the Account heading, and on a phone it must not scroll
sideways. Every case: the stat strip can be seen (shown, of real size) and starts under the chart, above
Account and History, and on a phone above the Strategies list. The interaction run opens and closes
the More stats fold (aria-expanded true then false, the choice stored for this viewer, Returns / Risk /
Mix / Account with the Webull rows, and on ALL every value worked out here, the current streak too).

LEDGER STEPS 7 + 10 (2026-10-06): the board's month calendar and its strategy list are TRADING-LOG's shared parts now
(ledgerCalendarHtml, ledgerListHtml). CALENDAR: one month over the chosen range's trades at the P&L of record on the day each
closed, so a month's total, every day's money and the week cells are recomputed here from the fixture for each case, range and
month shown (ALL, 1W, 1M, TODAY, the empty range, September after the earlier arrow, a $0 trade, a shadow row that must not
enter it); the caveat days (a tape-priced exit, a failed parity check, a book-only trade, a feed flagged invalid - that last one
needs no trade) are hatched amber with the dot; the arrows are disabled at the first and last month with trades; the fold is
open on a laptop and closed on a phone until chosen, and the fold and the month are remembered per viewer (a reload finds
them); a tap on a day scrolls the trade list to that day's newest trade and flashes it (a day whose rows are not on the page yet, because the list shows only its newest rows, draws every row
first). LIST: the groups in order, BOOK
(ORB #314, NOISE #382: family + run number from the leg definitions, the range's P&L of record, trades and win rate, the side;
no switch), Retired (ENGU-Q #335, a tracker since 2026-10-09: a fold closed until opened, 'flat since 2026-09-28'; drawn only while
a leg is retired, so two stats cases empty the page's retired list through window.__qbRetiredLegs, its stand-in, and judge the list
with no leg retired - ENGU-Q a BOOK row, no Retired group) and Shadow - not counted (a fold, closed, its rows faded and never in
anything above);
BOOK + Retired add up to the account's range figure whenever every counted row is drawn; the no-filters line names only the
folds the list draws; a tap on a leg opens its detail under the row. On a phone every row is one line, the status line, the list and the Account section sit under the
trade list, and the trade list starts within one viewport of the board top (mistake #12); on a laptop the list is the
frame's right-hand panel (LEDGER STEP 12 below). The Table view carries a run number on every row too. A tap on a row's note toggle (the little i beside a run
number) shows that leg's note under the row and leaves its detail shut; a copy of the fixture whose last two ORB trades
belong to a strategy the board has no row for (375x812, both folds open) must draw an Other legs row, so BOOK + Retired +
Other legs still add up to the account's range figure; a copy with ENGU-Q long 10 (1366x768 and 375x812: a retired leg that
holds a position is a BOOK leg again, owner decision 9; and 1366x768 again with no leg retired) has no Retired group, ENGU-Q is a
BOOK row reading LONG with its live position line, and the rows still add up. Under MONO no calendar or list value
has a hue.

LEDGER STEP 8 (2026-10-06): the board's trade list (History) is TRADING-LOG's shared frame (ledgerTradeListHtml / ledgerTradeListWire), as REAL's
is. Every plain and stats case: ONE [data-lglist-frame] with the count ('N / 47 trades'), the LIST | TABLE switch, the search box and the chips
ALL / LONG / SHORT / WINS / LOSSES then ORB / ENGU-Q / NOISE (with their run numbers) / BOOK ONLY; a header for each New York close day, newest first,
with that day's signed net; the rows under it in close order, every cell recomputed here from the fixture (family + run number, side, shares, P&L of
record, points, the entry time with its date when the trade closed later, exit reason and chips, the flagged-row mark, the chart glyph); in the TABLE this
board's own columns after the common ones (exit time, entry / exit price, running total, real P&L, slip; the NinjaTrader three only while a trade carries
NT data); a phone row draws five cells. TRADE LIST RUNS, one page each: the laptop (every chip, a search typed a letter at a time that keeps its focus and
caret but is not given the focus back after the viewer left the box (the phone keyboard's Done), the sheet for the TAPPED trade after a chip / after a search and clear / after a redraw / from the table, the chart glyph, SHOW MORE paging that
never cuts a day in two, LIST | TABLE remembered and found by a page that comes back, the CSV: its file name, the 50 columns it always had, the trades
the list matches in the list's order, a calendar tap on a day the chip hides); a doc with a $0 trade (WINS and LOSSES leave it out); a doc with a shadow
row (in the list, the count, a day net and the CSV nowhere); a trade held over a weekend (under its close day); phones 375x812 and 390x844 MONO (five
cells in the LIST and the TABLE, the flagged-row mark drawn, the list starts at most 792 px under the board top, no sideways page); and widths 375 to
1366 in the LIST and the TABLE (the PAGE never wider than the window; no list row wider than its box; no strategy name cut).

LEDGER STEP 9 (2026-10-06): a tap on a trade row opens TRADING-LOG's shared trade panel (ledgerTradePanelOpen, id wb) in place of the board's own
bottom sheet: a right-hand panel above 600 px, a bottom sheet at 600 px and under, nothing in the page while it is closed. Seven runs (TRADE PANEL):
the laptop 1366x768 and the phone 375x812 in glass / paper / MONO, and the widths 375, 600, 601, 700, 800, 1000, 1366 in the LIST and the TABLE.
Every run: a tap on the row of the newest trade opens the panel for THAT trade (its key, strategy with run number, side tag, entry day, entry to exit
time ET, shares, the signed P&L of record in its colour class, the caveat chips the row carries), 440 px wide and the full height on a laptop, the full
width on the bottom edge with a strip of page left above it on a phone, in <body>, slots in the order head / chart / numbers / notes / actions, focus
inside; the page exactly as wide and tall before the first open, with the panel open and after Escape / a tap outside / the close button (no panel
node left, <body> holding the same elements); a tap inside does not close it; the candles drawn in the chart slot (the box's bars stubbed), EXPAND
(a laptop only) and OPEN CANDLES open the full viewer for that trade stepping through the list rows; the numbers rows by label, each worked out here
from the fixture (shares, notional, entry / exit price, the Webull fill on each side, hold time through durStr on whole seconds, P&L of record with its
source word, backtest and book P&L, the running total, real P&L, slip a share, fill coverage, and the NT POINTS / EXPECTED $ / TRACK ERR / NT ENTRY /
NT EXIT rows only on a trade that carries NinjaTrader data); the notes slot says it is read-only, holds no box and spells out the exit reason, each
flag in words, the parity note, the trade's own note and the KEEL size note; the actions slot is OPEN CANDLES then OPEN IN TV (w70, 73.1436), nothing else; a tap on the chart glyph opens the
candles and not the panel; nine trades (each kind of caveat: BOOK ONLY, FILL GAP / CHECK FILL, EOD, a part-book price, NinjaTrader figures, a KEEL
size, a note, a plain one) each open a panel with the right chips, rows and words, a book-only trade's panel carries BOOK ONLY; in MONO no colour in
the panel (text, background, border, outline, svg fill and stroke, the chart and its legend included) carries a hue. The glass laptop and the glass
phone also: the board redraws (renderApp, and the board's own throttled live redraw with a new snapshot) while the panel is open on a scrolled body:
the same panel node, the same slot nodes, not one thing inside rewritten (a MutationObserver), the scroll kept, the same trade; an old trade that a
short page leaves out stays open through that page, SHOW MORE, a search for nothing, the search cleared, a search for noise, a chip that hides it,
LIST | TABLE and back, its chart drawn though the list does not show its row; the trade leaving the board rows (the range TODAY) closes the panel and
the board forgets it; the viewer leaving the board (HOME) closes it. The width run: the page never wider than the window with the panel closed or
open, at every width, in the LIST and the TABLE.

LEDGER STEP 11 (2026-10-06): one page order, every own section a closed fold with a one-line summary, one set of breakpoints.
PAGE ORDER, by the page's own markers, top to bottom (as step 12 left it): hero (#qb-hero-label), the status line (directly under the hero, never folded,
with its box-updated line and Refresh), range pills (.qbx-range-row), chart (#qb-lg-chart), the stats strip, the More stats fold, the calendar fold, the strategy
list (up to 600 px a one-line fold; from 1100 px the frame's right-hand panel beside the top block, see STEP 12), the trade list ([data-lglist-frame="wb"]), then
the own sections: Orders (the
PAPER breaker line), Account, Today's orders, Feed & signals, System, Rails, Event timeline, Model reference, in that order, every one below the end of the trade
list. Every plain case and every stats case. FOLDS (every plain case): each own fold is there, shut as first drawn (aria-expanded false, its panel hidden and not
on the page), its header one line (under 40 px, its summary under 22 px) with a title and a summary that is not empty, not 'undefined' / 'NaN', and says the
number the fixture says (the daily stop used out of its limit, the equity and its change, the order count, the feed uptime, NOT READY with its open checks,
the daily limit and shares a leg, the event count); under MONO no header or panel frame draws a hue. The strategy list's phone fold is drawn up to 600 px (shut)
and not above. PHONE: the trade list (the frame) starts at most 760 px under the board top at 375x812 (784 before step 11 and 12; step 12's page puts it at 757,
and it must not grow). STEP 11 RUN
(laptop 1366x768, then phone 375x812): each own fold is tapped open and shows its content (the daily stop bar and mode pill, the account equity and its as-of
line, the order rows, the feed strip, the status / orders / integrity blocks, the rails, the events, the model reference), the choice is stored for this viewer
(el_qb_fold_<key>), a reload (nothing in memory) finds it open, a live redraw leaves it open, a second tap shuts it and a reload finds it shut; the phone list
fold opens onto its rows, one line each; storage that throws for the fold keys changes nothing but the memory copy; and with EVERY fold open the page never
scrolls sideways at 375, 601, 700, 800, 1000 and 1366 px. BREAKPOINTS: read from the page source, every media / container query that styles this board uses
only 600, 740, 800, 920 or 1100 px (no board-private width survives; the flagged-row mark is a container query at 800).
?oldboards=1 (one more page load, case 'flagpage') draws the NEW board like the plain page: the fold layout, the shared tiles, chart, calendar,
strategy list and trade list frame, the same markup skeleton and page order as the plain laptop / MONO case, none of the removed previous board's
markers (OLD_MARKS) and no LEDGER_OLDBOARDS name left in the page. STATIC LINT (tools/ledger_removed.py): none of the identifiers the clean-up
removed is back in index.html.

LEDGER STEP 12 (2026-10-07): ONE PAGE FRAME, shared with REAL and NT8 PAPER (ledgerFrameHtml, ledgerStatusHtml, ledgerChartFootHtml, ledgerFiltersHtml).
Every plain and stats case: exactly one [data-lgframe="qb"] holding one top block (hero, status line, pills, chart, stats, More stats, calendar), one side panel
and one rest (the trade list, then the own folds); its computed max-width is 1320 px and it is centred in its parent (left gap = right gap within 2 px). From
1100 px the frame is a grid: the strategy list is inside [data-lgframe-side], to the right of the top block, the panel's top level with the top block's, never
taller than it (the list scrolls inside the panel) and not sticky; the trade list and the own folds run the full frame width under both. Under 1100 px there is
no grid and the list sits between the calendar and the trade list. The status line [data-lgstatus="qb"] sits directly under the hero (after .qbx-hero, above the
pills and the chart), one or two lines tall, with the Refresh button [data-qqqrefresh] in it. The chart foot [data-lgchartfoot="qb"] comes right after the chart
box and holds the caption (the only .qbx-chart-cap on the page) and the key; the caption takes the shared foot style (the font size of the shared .lg-chart-cap
rule). The list's Filters row [data-lgfilters="qb"] comes right after the list header, closed (aria-expanded false, its body hidden), its summary 'none' and the
no-filters line in its body (WEBULL has nothing to filter). The interaction run taps it open (in place: the list is not redrawn; stored el_lg_filters_qb = '1'),
a redraw (all a reload has: the choice lives in storage only) keeps it open, a second tap closes it ('0') and a redraw keeps it closed. The step 11 run also
draws the board in a 1680 px window, where the frame must be exactly 1320 px wide and centred, the list still the right-hand panel.

KEEPS CHECKLIST (2026-10-07; post-landing review WEBULL_LEDGER_POSTLANDING_REVIEW.md section 4 items 1-9 and its fixes M1, L1-L6, merged 2026-10-08):
the board features a checklist audit found on the page with no check to notice them breaking. HERO: the amber line 'broker made $X of that (N book-only
trades excluded)' - X and N are the PAGE'S OWN sum over its trades (shadow rows dropped, book-only ones left out: review L3, the same rule as More stats'
Broker made), 'trade' for one, no line at all when no trade is book-only (every plain case, every variant, plus one variant each for none and one made by
changing the trades' own flags, and one whose box summary says something else - the page must not follow it); the probe also checks its fixture's box
summary agrees with its trades. The chips BREAKER TRIPPED, KILL ACTIVE, PARITY MISMATCH ('N PARITY MISMATCHES' / '1 PARITY MISMATCH': checked minus ok
of the NinjaTrader-mirror summary) and FILLS BEHIND BACKTEST (the rolling flag), each drawn when its condition holds and left out when it does not, in
colour on a fresh doc and grey on a silent box. SYSTEM fold: 'Running on <host> . one-computer check OK' with the doc's host name in green on a fresh
doc ([data-qbhost] ok), grey with '(last known, as of Mon 10:03)' and no green on a silent box (stale, review L2), and its failing form (another computer
holds the lease, or the lease cannot be verified: the reason in words, never OK; blocked). The Orders card's sentences of the retired
tools/qqq_orders_probe.py: OFF 'Simulated only', PAPER 'Sending orders to the Webull paper (practice) account.', BLOCKED "can't confirm this is the only
computer trading", HALTED "positions at Webull don't match the notebook". ACCOUNT fold: the share check [data-qbrecon], its attribute, its word (OK /
MISMATCH) and both share counts from positions_live. The NOISE row's TODAY figure is today.legs_record's, and on an older box with no legs_record the
page's own sum on the box's day. The daily stop: a Friday doc whose breaker sent its own figure (-$120), seen on Saturday, reads '$120.00 of $400.00
daily stop used', 'from Fri 10-02' and 'breaker figure', never 'estimate'; the fixture's own null figure reads 'estimate'. TRADE LIST: a flagged row
carries ONE caveat word under its strategy name (data-qbcav; BOOK ONLY, CHECK FILL, FILL GAP, BOOK PRICE, PART BOOK PRICE, NOT COMPARED, the first of
these its own flags hold), shown wherever the flags column is not (L1); the CSV's file name carries the list's scope (ALL: qqq_shadow_book_closed_trades.csv;
LONG: ..._LONG.csv; a search: ..._search-orb.csv; 1W + LONG: ..._1W_LONG.csv, L5). TRADE PANEL: the numbers rows RECORD vs BACKTEST (P&L of record minus
the backtest's), FILL GAP $ / DESIGN GAP $ / SLIPPAGE + UNEXPLAINED $ (the box's fp dollars), the reason beside a missing BACKTEST P&L (never a
parenthesis inside a parenthesis), and the FILLS vs BACKTEST line with FLAGGED exactly on a flagged trade, its reason following the cause (a fill that
does not fit the tape, a resting fill the backtest did not have, or a fill more than 15 cents a share worse - never the 15-cent sentence on a fill that
came out better) (M1). The candles: every layer's own mark by its data-mk (signal bar = dashed rect, backtest fill = ring, backtest exit = dashed square,
book in / out = tick / open square, Webull attempts = triangle / filled square) with its hover title and its legend row, for every panel the runs open (the
set is exactly what the stub fed); a NETTED attempt (both sides): its diamond titled 'no Webull order - netted against another leg at <px>' and its
legend rows; and three caveat trades whose Webull exit try came back REFUSED, NETTED and UNKNOWN, each drawn as its own mark with its own words.
STATIC: the chart key says 'book only = order never reached Webull' and 'book price = no Webull fill price' (L6; the phone key keeps its one short line, the 757 px phone list limit), and
the page never says Webull has no paper API (L4).

SHADOW TRADES (MANAGER #87 d, 2026-10-09): the box's status doc carries the no-order shadow legs' would-be trades in ONE separate
top-level key, shadow_trades (api/qqq_exec.py _build_shadow_trades, paired by tools/shadow_legs_report.pair_trades), never inside
trades_all. The board feeds it into the strategy list's "Shadow - not counted" fold and nowhere else. The block comes from
tools/fixtures/qqq_exec_shadow_trades.json (a read-only copy of the box's shadow ledger up to the base fixture's own 10:03:06, plus
ENGU-Q #335's 09-28 long that the seed carry writes, still open, marked at the doc's own last QQQ price), laid over the base fixture.
Seven stats cases: the block on a laptop (ALL, both folds open) and on a 375x812 phone in MONO (folds closed) are each checked against a
twin render WITHOUT the block (the laptop ALL case; a plain 375x812 MONO case): the account number, the today line, the stat tiles,
More stats, the chart's own paths, its legend, the calendar's days and month line, the list header, the BOOK rows and the trade list are
identical, and on the phone the trade list starts exactly where it did (the fold is closed, it adds no height; the 757 px limit holds);
the block on a 375x812 phone with both folds open (one line a row); the box's error form (no legs, no trades, its reason in the fold's
note); ENGU-Q's trade closed 10-08 at 746.8612 (TODAY, MONO, both
folds open: +$88.32, 1 trade, 100% won; the range cut leaves one NOISE #422 trade a leg; the box dropped 12 older trades and the
note says so); and a trades_all shadow row whose trade id the block
also carries (the older path still works, and the trade is shown once, from the block). The phone case with both folds open also
stores the phone's one-line Strategies fold open, so every Shadow row is drawn there and must be one line. In each, the fold's rows are worked out here
from the doc (expected_shadow_rows): its count = one row per leg the box lists (+ any older shadow-flagged trades_all leg), ENGU-Q #335
first then the box's order, each row faded with the range's would-be P&L, trades and win rate, the sub-line 'shadow · no orders · not
counted', the open line ('1 open, long since 09-28 @ 738.03 · +$137.01 at 751.73'), 'carried from seed' on the leg with a seeded trade,
and on ENGU-Q the hover naming the live Webull order for the same signal (flattened 09-28 15:59 for its P&L of record, the book price
beside it, in the Retired ENGU-Q #335 row - or the BOOK one while ENGU-Q holds a position or where a case retires no leg)
and no such sentence on any other leg. The trade list run 'a shadow row closed today' gets the
block too: neither the list nor the CSV may hold one of its trades.
DIP #424 (MANAGER #108, 2026-10-09): the block also carries the two no-order DIP legs, DIP_424K (KEEL v12 size) and DIP_424F (fixed
1.245), named 'DIP #424 KEEL' and 'DIP #424 fixed 1.245' with their run number, each holding several trades at once (one per dip
mechanism: five entered on one bar on 09-29, three still open). The fold's order is by family -- ENGU-Q #335, then the NOISE #422 lines,
then DIP #424, then any other leg, the box's order inside a family -- checked on the box's own order (DIP after ENGU-Q) and, in the
TODAY case, on a block that lists DIP first (SHADOW_LEGS_DIP_FIRST). Several open trades read as one plain line: '3 open, long since
10-01 · +$259.34 at 751.73' (the oldest open entry, their open P&L summed, at the price they are all marked at), and the DIP rows' hover
says each trade is decided on a daily close and entered at the next session's 09:30 open. The probe's own expectations for the default
block are pinned (SHADOW_ROW_ORDER, SHADOW_DIP_OPEN), so a drift in expected_shadow_rows cannot hide a wrong page.

HOLD OVERNIGHT (owner GO 2026-10-09, MANAGER #106): a held leg's lot is carried past the 15:59 flatten on purpose (built for ENGU-Q,
a no-order tracker since the owner decision of 2026-10-09 ~20:20 MST; kept for DIP #424 - the variants use ENGU-Q, the fixture's own
leg, as the held lot); the box marks it
per leg (positions[leg] and positions_live.legs[], api/qqq_exec.py _held_position_fields: held_overnight true, gap_today_usd once
today's open mark open_mark_px is in, close_pending while a close waits for the open). Five variants with ENGU-Q long 10 held: the
evening it was held (20:41, laptop dark and phone 375x812 with the Strategies fold open), the next morning before the open, the next
morning with its exit waiting for the open ('sells at the 09:30 open (its exit signal came while the market was closed)'), and the
next day in the session with a -$5.30 gap (today.overnight_gap_usd). Each: the top bar chip reads WEBULL 1 HELD outside
the session and WEBULL 1 OPEN in it; ENGU-Q is a BOOK row (a retired leg that holds a position: no Retired fold) whose tag is its side
pill LONG then a HELD tag, with the line 'Held overnight . its gap is set at the next open' (or 'gap -$5.30 (prior close to the open),
not in the daily stop'); its detail
(opened) says HELD OVERNIGHT with the gap; the hero carries 'ENGU-Q held overnight . ...'; Account says 'held overnight' on the
position and '1 held overnight' in its header (the phone list header '1 held'); the daily stop's caption says a held lot counts from
today's open and its gap is not counted; the share check stays OK; the hero's today line counts the lot in full on the day it was
entered, nothing of it before the next open, and from the prior close once the open is in (today -$6.80 closed + $4.20 open - the
$5.30 it had made by the prior close = -$7.90); and none of the held words is drawn red or amber (never an alarm).
On the phone the ENGU-Q row stays one line. A sixth variant: the held trade closed today (the box's today.held_carry_usd = $5.30,
what it had made by the prior close, inside today's closed P&L of record): the today line leaves it out (-$6.80 - $5.30 =
-$12.10), it does not jump by the earlier days' P&L at the sell. In the in-session held variant and this one a scrub to the
chart's last point writes the same day figure as the resting today line (the line never moves when the mouse comes in).

DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115): the box trades DIP #424 as seven one-lot exec legs (DIP_RSI, DIP_DBL, DIP_PB, DIP_CAP,
DIP_IBS, DIP_STREAK, DIP_GAPDN: family DIP, 6 shares a lot, up to 7 lots = 42 shares), fed by one engine key whose trade ids carry the
mechanism (DIP_424-<entry bar UTC>-L-RSI); the status doc names each leg's family (leg_families, positions[leg].family). The board shows the
family as ONE strategy. tools/fixtures/qqq_exec_dip_live.json is laid over the base doc (_dip_doc): ORB long 10 and NOISE short 10 bought
today, each DIP lot carried overnight (a -$9.66 gap a lot at today's open), three closed DIP trades, ENGU-Q a retired tracker, plus the
box's shadow block. Five variants: in the session on a laptop (System, Rails and every list fold open, the DIP row's detail open), on a
375x812 phone with the Strategies fold open, on a 375x812 phone in MONO, the evening with only the DIP lots held (an old rail hit reset), and
its own rail hit on Friday (entries paused through Monday). Each (_dip_problems, against DIP_WANT, pinned by hand): the BOOK rows are ORB #314,
NOISE #382, DIP #424 (one row for seven lots), the DIP row's tag LONG then HELD, its line 'Long 42 . 7 lots @ avg $746.90 . now $751.73' with
the open P&L summed and 'Held overnight . gap -$67.62 (prior close to the open), outside the rails', its range figure and trades; none of its
held words red or amber (never an alarm); on a phone the row is one line and the trade list still starts within 757 px (the hero's DIP line
is left to the row and the Account there); the hero's one DIP line counts the lots; ONE Account line 'DIP #424 . Long 42 . 7 lots . held
overnight, gap -$67.62' (three position lines in all) and the Account / Strategies headers count strategies ('3 open (1 held overnight)',
'3 open'; the evening '1 held overnight', '1 held'); the top chip WEBULL 3 OPEN (the evening WEBULL 1 HELD); trade rows 'DIP #424 . GAPDN',
'DIP #424 . STREAK', 'DIP #424 . PB', none cut (where the list box is 800 px or narrower the mechanism goes under the name), and a 'DIP #424'
chip that keeps exactly those three; one DIP #424 chart line; the daily stop leaves DIP out ($23.80 of $400.00, not
$0.00) and its words never name DIP, its rail or its held lots; DIP's own rail line is drawn beside each daily stop shown and never inside
its block ('DIP #424 own rail: $0.00 of $800.00 used today (not in this stop) ...' from the box's today.dip_rail_input, the limit alone on a
box that does not send it; when hit: 'DIP #424 rail hit Fri 10-02 (-$812.40): no new
DIP #424 entries through Mon 10-05; nothing is sold', amber, the Orders header saying it is paused and the row a plain line, the $400 stop
untouched); no raw exec leg name (DIP_RSI) anywhere on the board; the Shadow fold's DIP #424 KEEL / fixed 1.245 rows unchanged.

NEXT TRADE (item 53): the box's status doc carries a next_trade block (api/qqq_exec.py _build_next_trade: what each leg would send if it
fired next, from the engine's own next_entry.json sidecar and the book's own rails), and the board draws one plain line under each FLAT
strategy's row (ORB, NOISE) and under DIP #424's whenever the block has it: NOISE 'If it fires at the 10:45 close: 20 sh = 10 x 2.00 x
KEEL 1.00 . rest of today 10-30 sh', ORB '... 10 sh (fixed size) . long only today, above 724.86', DIP 'Next lots: 6 sh each at the 09:30
open (seen 09:35) . 5 of 7 slots free . the 85-share cap fits 5'; a line that names a size ends '. book only - not sent to Webull (...)'
when the block says Webull would not get the order (send_blocks, or the leg's own send_block). A tap opens the rows under it (the planned
loss at the stop, with how a real loss can differ - NOISE's stop is a check on finished bars, ORB's too unless the box rests it at Webull
(doc.orb_resting.mode stop / stop_target; its default log_only sends no resting order) - and for DIP #424, which
has no price stop, its own -$800 daily rail and its worst past lot; the $400 daily stop left - DIP #424 reads 'Not counted'; the room under
the 85-share cap, how the size is built, what it needs, the exit rule, the family's last 5 trades and its worst, said of how many closed
trades, where the estimate came from), and the Rails fold gets a TOTAL CAP (ALL LEGS) row. tools/fixtures/qqq_exec_next_trade.json holds the
block per case (_next_doc lays one over a base doc, its times moved to the variant's clock). Thirty-one variants (_next_problems, against
NEXT_WANT, pinned by hand): the contract's own Tuesday 2026-10-20 example with every list open and Rails open (each family's Last 5 in
order; NOISE's max loss at the stop distance's own precision, $6.0891; ORB's stop checked on finished bars, log_only); the kill switch on (a
{code, scope} map in blocks, no per-leg refusal: every line says so); Webull halted (send_blocks: each line that names a size says book
only); the 85-share cap trimming NOISE (45 wanted, 33 sent) on Friday's DIP #424 doc; the model on (MONO); Webull's room
fitting fewer DIP lots than DIP's own cap; DIP's own rail hit; the $400 stop hit; every leg in a trade (no ORB or NOISE line: the board's own
position check, the block says ok); a silent box, and an engine with no new bar for 16 minutes ('Estimate from 10:25, no newer bar from the
engine: ...'), both grey (on the silent box with NOISE's list open: every row grey too, no green / red); the evening (the next session's range
and fixed size, NOISE's exit rule without the last bar's VWAP); a tap that opens the NOISE list, keeps it through a redraw and shuts it, the
row's own detail untouched, then Enter and Space on the header (a button in the tab order, the focus back on it after each redraw); a 375x812
and a 390x844 phone in MONO (no sideways scroll, no hue in the block). Review 2026-10-25: ORB's stop resting at Webull (orb_resting.mode stop);
a failed NOISE preview (grey) with ORB out on quiet days; ORB before its opening range is set; NOISE refused by the full cap while Webull is
halted (no book-only on a refused line); NOISE past its last entry and ORB done for the day; ORB paused on thin volume and NOISE's day
skipped; Webull over the cap (room -5) with NOISE at 0 shares, ORB over its per-strategy limit and the DIP #424 cap tight; in the session on
Monday's last estimate with the feed stale (every line says so, grey), with the feed fine at 10:41 ('No estimate from the engine yet today',
grey) and at 09:32 (today's range, not grey: the first bar is not due yet); the evening with the kill switch on (no next-session size); and
Wednesday 11-25 (ORB takes no trade on Friday's 13:00 half day; NOISE does). Review 2 2026-10-25: ORB's stop and target resting as one OCO
order (orb_resting.mode stop_target); a short ORB day on a half-cent opening range (the breakeven on a close 2.2938 DOWN; 10 x $4.5875 = $45.88,
the range 1.835); each leg's own send block (Webull still holds NOISE; ORB over Webull's per-strategy limit); Webull's own daily loss rail (ORB
and NOISE book only, DIP #424 not). Every other
case and variant: no next-trade line and no TOTAL CAP row (the base doc has no block, and the page must then draw nothing).

Exit codes as preflight_boot.py: 0 PASS, 1 FAIL, 2 INCONCLUSIVE (never blocks). A non-PASS
attempt is rendered once more before it blocks; a retry that passes prints a FLAKE line.

Usage:
  python tools/webull_board_probe.py                # gates this repo's index.html
  python tools/webull_board_probe.py --file X.html  # gates X as if it were index.html
  python tools/webull_board_probe.py --selftest     # deliberately broken copies (MUTANTS) must
                                                    # FAIL, then the real file must PASS
  python tools/webull_board_probe.py --selftest --only NAME[,NAME...]   # just those broken copies (no final run on the real file), each printed
                                                    # caught / NOT caught with the probe's first two problem lines; an unknown NAME is an error
  python tools/webull_board_probe.py --selftest --jobs 1   # the same, one broken copy at a time (the default is four at a time, or fewer on a
                                                           # small machine: 391 copies run one by one would take several hours)

Stdlib only, plus a subprocess call to local Chrome.
"""
import argparse
import collections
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
import page_parts  # noqa: E402
from ledger_daily_check import DAILY_CHECK_JS, judge_daily, summary as daily_summary  # noqa: E402 (owner 11-21)

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, 'tools', 'fixtures', 'qqq_exec_box1005.json')
# MANAGER #87 d: the status doc's separate shadow_trades block, laid over FIXTURE by the shadow block cases
SHADOW_FIXTURE = os.path.join(ROOT, 'tools', 'fixtures', 'qqq_exec_shadow_trades.json')
# DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115): the box's seven one-lot DIP exec legs, laid over FIXTURE by the DIP variants
DIP_FIXTURE = os.path.join(ROOT, 'tools', 'fixtures', 'qqq_exec_dip_live.json')
# NEXT TRADE (item 53): the status doc's next_trade block, one per case, laid over FIXTURE (or the DIP #424 doc) by the next-trade variants
NEXT_FIXTURE = os.path.join(ROOT, 'tools', 'fixtures', 'qqq_exec_next_trade.json')

VIEWPORTS = {'laptop': [1366, 768], 'phone': [375, 812], 'phone390': [390, 844]}
CASES = [['%s/%s' % (vp, th), {'vp': vp, 'theme': th}] for vp in ('laptop', 'phone') for th in ('dark', 'mono')]
LEDGER_RANGES = ['TODAY', '1W', '1M', '3M', 'YTD', 'ALL']
WANT_LINES = ['ORB #314', 'ENGU-Q #335', 'NOISE #304 + #382']   # the NOISE leg changed its run in the sample trades: its line names both (12-31)
WANT_LIVE = ['ORB', 'NOISE']   # the legs that trade on Webull: ENGU-Q is a no-order tracker since 2026-10-09 (owner decision, MANAGER #113)
RETIRED_KEY = 'ENGUQ'          # the page's retired leg (QE_LEGS_RETIRED); a case that empties the list (window.__qbRetiredLegs = []) has none
RETIRED_SINCE = '2026-09-28'   # the day the fixture's ENGU-Q went flat, which the Retired fold names
LEG_RE = re.compile(r'^(ORB|ENGU-Q|NOISE) #\d+$')
# owner 10-31 15:50: the row's words - family, run.set (no number when it is not known), the model word (api/paper_leg_params.py)
LABEL_RE = re.compile(r'^(ORB|ENGU-Q|NOISE|DIP) #\d+(?:\.(\d+))?(?: (keel|fixed|hybrid|tilt|gate|comp))?$')   # raw / defaults are left out (owner 12-28, board 406)
MONEY_RE = re.compile(r'^-?\$[\d,]+\.\d\d$')
# LEDGER step 6, redesign step 10 (owner 2026-11-01): the shared stat tiles, in this order on every board. NET P&L took the first slot
# (it is the only tile that answers 'did this range make money' without arithmetic) and the TRADES tile it displaced is now the Net P&L
# tile's own sub-line, '47 trades . 12 days'.
STAT_KEYS = ['net', 'winrate', 'pf', 'maxdd']
# LEDGER redesign step 11 (2026-11-01): on a phone anything TAPPED is at least 40 px tall, which the fold headers (22 px of text in a
# 12 px-top button) were not. That is height a phone board now spends above its trade list on purpose, so every phone list-top limit
# below carries this allowance. It is an allowance, not a new floor: the limits still fail if anything ELSE grows.
PHONE_TAP_TARGET_EXTRA = 48

STAT_TODAY = '2026-10-05'      # the stats cases pin ledgerTodayNY() to the fixture's own day
ACCOUNT_ROWS = ['Account equity', 'Cash', 'Open exposure', 'Daily loss limit', 'Broker made',
                'Book figure', 'Book-only trades', 'Fill coverage', 'Slippage vs backtest']
# the Account rows that do not depend on the range: there even when no trade closed in it
ACCOUNT_ROWS_ANY_RANGE = ['Account equity', 'Cash', 'Open exposure', 'Daily loss limit', 'Slippage vs backtest']



def et_ms(s):
    """'YYYY-MM-DD HH:MM:SS' New York time -> epoch ms, with the US daylight saving rule (second
    Sunday of March 02:00 to first Sunday of November 02:00 is UTC-4, else UTC-5). Stdlib only, no
    tz database needed."""
    import datetime as _dt
    w = _dt.datetime.strptime(s, '%Y-%m-%d %H:%M:%S')

    def nth_sunday(y, m, n):
        d = _dt.datetime(y, m, 1)
        return d + _dt.timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))
    start = nth_sunday(w.year, 3, 2).replace(hour=2)
    end = nth_sunday(w.year, 11, 1).replace(hour=2)
    off = -4 if start <= w < end else -5
    return int(w.replace(tzinfo=_dt.timezone(_dt.timedelta(hours=off))).timestamp() * 1000)


FRESH_NOW = '2026-10-05 10:03:30'   # 24 s after the fixture's updated_at, in the session


def broker_line_want(doc):
    """The hero's broker line (index.html qbBrokerInfo): the page's own sum of the P&L of record over its trades (shadow rows out), book-only ones left out."""
    rows = [t for t in doc.get('trades_all') or [] if not _is_shadow(t)]
    n = sum(1 for t in rows if t.get('book_only'))
    if not n:
        return None
    net = _js_round(sum(qe_pnl_of(t) for t in rows if not t.get('book_only')) * 100) / 100
    return 'Webull fills %s · %d book-only' % (qe_money(net), n)   # LEDGER UI r2 step 1: the short form (the tooltip keeps the sentence)


def leg_today_want(doc, leg):
    """A strategy row's TODAY figure: today.legs_record's when the box sends it, else the page's own sum on the box's day (the last day of today's
    trades, else of today's orders, else the day the doc was written) at the P&L of record."""
    today = doc.get('today') or {}
    rec = today.get('legs_record')
    if isinstance(rec, dict):
        v = (rec.get(leg) or {}).get('pnl')
        x = _num(v) if v is not None else 0.0
        return qe_money(x if x is not None else 0.0)
    ok = lambda s: bool(re.match(r'^\d{4}-\d{2}-\d{2}$', s))
    days = sorted(d for d in (str((t or {}).get('exit_ts') or '')[:10] for t in today.get('trades') or []) if ok(d))
    if not days:
        days = sorted(d for d in (str((o or {}).get('ts_et') or '')[:10] for o in today.get('orders') or []) if ok(d))
    box_day = days[-1] if days else str(doc.get('updated_at') or '')[:10]
    return qe_money(sum(qe_pnl_of(t) for t in doc.get('trades_all') or [] if not _is_shadow(t) and t.get('leg') == leg and _close_day(t) == box_day))


# DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115). The box trades DIP #424 as seven one-lot exec legs (DIP_RSI ... DIP_GAPDN, family DIP,
# 6 shares a lot, up to 7 lots = 42), fed by one engine key whose trade ids carry the mechanism (DIP_424-<entry bar UTC>-L-RSI). The board
# shows the family as ONE strategy. The variants lay DIP_FIXTURE over the base doc: ORB long 10 and NOISE short 10 bought today, the seven DIP
# lots each carried overnight (Friday's last price 750.95, today's open 749.34: a -$9.66 gap a lot), three closed DIP trades, ENGU-Q a retired
# tracker. What the page must say is pinned here (worked out by hand from the fixture), so a drift in a helper cannot hide a wrong page.
DIP_PHONE_TOP_MAX = 757 + 28 + 16 + PHONE_TAP_TARGET_EXTRA  # owner 10-31 (live page): the open line is its own line under the big number (+16)  # phone 375x812: with seven DIP lots held the trade list still starts within step 12's 757 px  # owner 10-31 14:35: the DIP row and the headline line each grew by one small line (open lots)
# its rail line beside the daily stop: its own figure today (today.dip_rail_input: +$100.38, so nothing used), or on a box that does not send
# the figure, the limit alone
DIP_RAIL_OK = ('ok', 'DIP #424 own rail: $0.00 of $800.00 used today (not in this stop); a breach pauses its entries for the next session and never sells')
DIP_RAIL_NOFIG = ('ok', 'DIP #424 has its own -$800.00 daily rail (not in this stop); a breach pauses its entries for the next session and never sells')
DIP_WANT = {
    'book': ['DIP #424', 'NOISE #382', 'NOISE #545', 'NOISE #555', 'ORB #314'],   # ONE row for the seven lots; A-Z since owner 11-30
    'live': 'Long 42 \u00b7 7 lots @ avg $746.90 \u00b7 now $751.73',     # the shares, the lots, the share-weighted average entry
    'open': 'Open $202.92',                          # the lots' open P&L summed; + the family's closed $35.52
    'line': 'Held overnight \u00b7 gap -$67.62 (prior close to the open), outside the rails',
    'value': ('+$35.52', '3 trades \u00b7 67% won'),   # LEDGER UI r2 step 7: closed in the range; the open $202.92 reads under it (unrealized, then equity +$238.44)
    'note': 'DIP #424 held overnight (7 lots) \u00b7 gap -$67.62, outside the rails',
    'acct': 'DIP #424 \u00b7 Long 42 \u00b7 7 lots \u00b7 held overnight, gap -$67.62', 'acct_pnl': '$202.92', 'acct_lines': 3,
    'acct_sum': '3 open (1 held overnight)', 'list_sum': ('5 live', '3 open'),
    # the daily stop leaves DIP out: closed -$6.80 (NOISE) + open -$11.70 (ORB) - $5.30 (NOISE); with DIP's +$202.92 it would read $0.00
    'stop': '$23.80 of $400.00 daily stop used',
    'rail': DIP_RAIL_OK, 'row_rail': None,
    'trades': ['DIP #424 \u00b7 GAPDN', 'DIP #424 \u00b7 STREAK', 'DIP #424 \u00b7 PB'],   # STREAK: the longest mechanism, kept whole on a phone
    'chip': 'DIP #424', 'lines': ['ORB #314', 'ENGU-Q #335', 'NOISE #304 + #382', 'DIP #424'],
    'detail': ['42 sh in 7 lots @ avg $746.90', 'gap -$67.62'],
}

# NEXT TRADE (item 53). What each next-trade line, the rows a tap opens and the Rails TOTAL CAP row must say, worked out by hand from
# NEXT_FIXTURE (the contract's own example: Tuesday 2026-10-20 10:41, QQQ 722.12, NOISE 10 x 2.00 x KEEL 1.00 = 20 sh, the 85-share cap with 12
# held by DIP #424's 2 lots). lines: key -> the exact line (None = no line under that row); starts / has: its start / words in it; grey: key ->
# drawn --text4 (True) or --text3 (False); body: key -> {row label: words in its value}; body_not: key -> {row label: words that must NOT be in
# it}; body_lacks: rows that must not be there; n5: how many trades the Last 5 row lists; l5: key -> those trades' texts, in order; allgrey:
# keys whose every colour (the line and the rows it opened) is --text4, bar the labels' and the arrow's own --text5; cap: the TOTAL CAP
# row's value; mono: no hue anywhere in a line; click: the tap / redraw / tap run, then Enter and Space on the focused header.
_NT_NOISE = 'If it fires at the 10:45 close: 20 sh = 10 x 2.00 x KEEL 1.00 \u00b7 rest of today 10-30 sh'
_NT_ORB = 'If it fires at the 10:45 close: 10 sh (fixed size) \u00b7 long only today, above 724.86'
_NT_DIP = 'Next lots: 6 sh each at the 09:30 open (seen 09:35) \u00b7 5 of 7 slots free \u00b7 the 85-share cap fits 5'
_NT_STOP = '$356.41 left before the $400.00 daily stop (today -$43.59, breaker figure)'
_NT_CAP = '73 of 85 sh free (12 held by all legs, DIP #424 included)'
_NT_SRC = 'From the 10:35 bar, worked out on the box 40 s ago'
NEXT_WANT = {
    'tue': {
        'lines': {'NOISE': _NT_NOISE, 'ORB': _NT_ORB, 'DIP': _NT_DIP},
        'grey': {'NOISE': False, 'ORB': False, 'DIP': False},
        'expanded': {'NOISE': 'true', 'ORB': 'true', 'DIP': 'true'},
        'cap': '85 sh \u00b7 12 held \u00b7 73 room',
        'body': {
            # 20 x 6.0891 = 121.78: the distance at the doc's own precision, so the sum adds up
            'NOISE': {'Max loss, next trade': ['Long: 20 sh x $3.06 = $61.20 \u00b7 Short: 20 sh x $6.0891 = $121.78',
                                               'Planned, at the stop. The stop is set from the fill and not checked on the bar it fills on'],
                      'Daily stop left': [_NT_STOP], 'Cap room': [_NT_CAP],
                      'Size build-up': ['10 sh x 2.00 (30-min squeeze on) x KEEL 1.00 (no tilt; model off) = 20 sh'],
                      'Needs': ['A 5-min close above 724.10 (long) or below 715.22 (short); last 722.12, VWAP 721.40'],
                      'Exit rule': ['Out at the next open after a 5-min close back across VWAP (now 721.40)'],
                      'Last 5 trades': ['10-20 10:15 Long 20 sh -$43.59 own exit', '10-19 15:59 Short 20 sh +$38.60 end of day'],
                      'Worst past trade': ['10-19 Long 20 sh -$56.80 (-$2.84 a share) \u00b7 worst of the last 44 closed'],
                      'Estimate': [_NT_SRC + ' \u00b7 last check, 10:25 bar: the real size matched (2.00)']},
            # the box's orb_resting.mode is log_only (its default): no resting order, so the stop is checked on finished bars
            'ORB': {'Max loss, next trade': ['10 sh x $4.60 = $46.00 (stop 2.5x the opening range of 1.84)',
                                             'Planned, at the stop. The stop (and its move to the entry) is checked on finished 5-min bars; a '
                                             'touch sells at market after that bar, so a fast bar can lose more.'],
                    'Daily stop left': [_NT_STOP], 'Cap room': [_NT_CAP], 'Size build-up': ['10 sh fixed (no KEEL, no tilt)'],
                    'Needs': ['A 5-min close above 724.86 (long only today); last 722.12'],
                    'Exit rule': ['Stop 4.60 a share from the entry close (2.5x the opening range), target 5x that; stop to the entry once a '
                                  'close is 2.30 up. Out at the close. Nothing rests at Webull: once a 5-min bar reaches the stop or the target, '
                                  'the box closes the trade at market after that bar.'],
                    'Worst past trade': ['09-28 Short 10 sh -$39.90 (-$3.99 a share) \u00b7 worst of the last 4 closed'], 'Estimate': [_NT_SRC]},
            # DIP #424 has no price stop: its Max loss row is its own rail and its worst lot; the $400 stop does not count it
            'DIP': {'Max loss, next trade': ['No price stop. Its own -$800.00 daily rail has $809.12 left today (it pauses new lots, never '
                                             'sells) \u00b7 worst past lot -$34.08'],
                    'Daily stop left': ['Not counted - the $400.00 daily stop covers ORB and NOISE only'],
                    'Cap room': [_NT_CAP + ' \u00b7 fits 5 more lots at Webull, the DIP #424 cap (42 sh) fits 5'],
                    'Size build-up': ['6 sh a lot, fixed (the 1.245x is built in), one lot per mechanism, 2 of 7 held'],
                    'Exit rule': ['No price stop. Each lot is sold at the 09:30 open of a later session'],
                    'Last 5 trades': ['PB 10-16 09:30 Long 6 sh +$39.42 own exit', 'CAP 10-15 09:30 Long 6 sh -$34.08 own exit'],
                    'Worst past trade': ['CAP 10-15 -$34.08 (includes overnight gaps) \u00b7 worst of the last 2 closed'],
                    'Estimate': ['From the box book, 24 s ago']}},
        'body_not': {'ORB': {'Max loss, next trade': ['rests at Webull'], 'Exit rule': ['Resting', 'The stop rests']}},
        # DIP #424 opens its lots at the 09:30 open on its own mechanisms: no level to wait for
        'body_lacks': {'DIP': ['Needs']},
        'n5': {'NOISE': 5, 'ORB': 4, 'DIP': 2},
        # each family's closed trades, newest close first (the P&L of record; EOD = end of day, a signal exit = own exit): NOISE's from the
        # case's extra_trades, ORB's four since 09-03 from the base doc, DIP #424's two lots led by their mechanism
        'l5': {'NOISE': ['10-20 10:15 Long 20 sh -$43.59 own exit', '10-19 15:59 Short 20 sh +$38.60 end of day', '10-19 11:40 Long 20 sh -$56.80 own exit',
                         '10-16 10:05 Long 15 sh +$9.75 own exit', '10-15 15:59 Short 10 sh -$4.10 end of day'],
               'ORB': ['10-02 15:59 Short 10 sh -$17.00 end of day', '09-28 15:59 Short 10 sh -$39.90 end of day', '09-18 16:00 Long 10 sh +$12.90 end of day',
                       '09-03 15:58 Long 5 sh +$2.89 end of day'],
               'DIP': ['PB 10-16 09:30 Long 6 sh +$39.42 own exit', 'CAP 10-15 09:30 Long 6 sh -$34.08 own exit']},
        'titles': {
            'NOISE': ('An estimate, not an order: the size NOISE would use if it decided to enter at the close of the 10:40-10:45 bar. '
                      'Recomputed every 5 minutes; a later bar can give a different size. The real size is on the order when it fires.'),
            'ORB': ('An estimate, not an order: ORB trades a fixed 10 shares, once a session, at the first 5-min close past its opening-range '
                    'level. The 85-share cap across all legs can trim it.'),
            'DIP': ('Each DIP #424 mechanism holds at most one 6-share lot. A lot that does not fit under the 85-share cap stays on the book '
                    'only and is not sent to Webull.')}},
    # Friday 11:04 on the DIP #424 doc, NOISE flat: 10 x 2.00 x KEEL 2.25 = 45 wanted, the cap's 33 room sends 33
    'trim': {
        'lines': {'NOISE': ('If it fires at the 11:05 close: 33 sh (10 x 2.00 x KEEL 2.25 = 45 wanted, capped by the 85-share cap) '
                            '\u00b7 rest of today 15-45 sh'),
                  'ORB': None, 'DIP': 'All 7 lots held (42 sh) - no new lot until one exits'},
        'grey': {'NOISE': False}, 'expanded': {'NOISE': 'true', 'DIP': 'false'},
        'body': {'NOISE': {'Max loss, next trade': ['Long: 33 sh x $3.06 = $100.98 \u00b7 Short: 33 sh x $6.12 = $201.96'],
                           'Size build-up': ['10 sh x 2.00 (30-min squeeze on) x KEEL 2.25 (Friday 1.5x, 60-min squeeze 1.5x; model off) = 45 sh '
                                             '\u2192 33 sent, capped by the 85-share cap'],
                           'Cap room': ['33 of 85 sh free (52 held by all legs, DIP #424 included)']}}},
    'model': {
        'lines': {'NOISE': ('If it fires at the 10:45 close: 22 sh = 10 x 2.00 x KEEL 1.12 (model on - can change bar to bar) '
                            '\u00b7 rest of today 5-45 sh')},
        'body': {'NOISE': {'Size build-up': ['(no tilt; model on, trust 0.31, z -0.42) = 22 sh', 'may change at that close: the model reads that bar'],
                           'Max loss, next trade': ['Long: 22 sh x $3.06 = $67.32 \u00b7 Short: 22 sh x $6.0891 = $133.96']}},
        'mono': True},
    'dip_tight': {
        'lines': {'ORB': None, 'NOISE': None,
                  'DIP': ('Next lots: 6 sh each \u00b7 3 of 7 slots free, but the 85-share cap fits 2 - a lot that does not fit stays on the '
                          'book only, not sent to Webull')},
        'body': {'DIP': {'Cap room': ['13 of 85 sh free (72 held by all legs, DIP #424 included) \u00b7 fits 2 more lots at Webull, '
                                      'the DIP #424 cap (42 sh) fits 3']}}},
    'dip_rail': {
        'lines': {'NOISE': _NT_NOISE, 'ORB': _NT_ORB, 'DIP': 'No new DIP #424 lots through Wed 10-21 - its -$800.00 rail is hit (nothing is sold)'},
        'body': {'DIP': {'Max loss, next trade': ['No price stop. Its own -$800.00 daily rail is hit - no new lots through Wed 10-21 (it never '
                                                  'sells) \u00b7 worst past lot -$34.08']}}},
    'breaker': {
        'lines': {'NOISE': 'No new NOISE entries today - the $400.00 daily stop is hit', 'ORB': 'No new ORB entries today - the $400.00 daily stop is hit',
                  'DIP': _NT_DIP},
        'body': {'NOISE': {'Daily stop left': ['Hit - no new NOISE entries today']}}},
    'intrade': {'lines': {'ORB': None, 'NOISE': None, 'DIP': 'All 7 lots held (42 sh) - no new lot until one exits'}},
    'kill': {'lines': {'NOISE': 'No new entries - the kill switch is on', 'ORB': 'No new entries - the kill switch is on',
                       'DIP': 'No new entries - the kill switch is on'}},
    'send_halted': {'lines': dict((k, v + ' \u00b7 book only - not sent to Webull (Webull orders are halted)')
                                  for k, v in (('NOISE', _NT_NOISE), ('ORB', _NT_ORB), ('DIP', _NT_DIP)))},
    # NOISE's list open too: its rows and the Last 5 P&L are last-known figures, grey like the line (no green / red)
    'silent': {'lines': {'NOISE': _NT_NOISE, 'ORB': _NT_ORB, 'DIP': _NT_DIP}, 'grey': {'NOISE': True, 'ORB': True, 'DIP': True},
               'expanded': {'NOISE': 'true'}, 'allgrey': ['NOISE', 'ORB', 'DIP']},
    # the engine wrote nothing since the 10:20 bar (closed 10:25): its last size, said from when, grey; DIP #424's line is the book's own
    'old': {'starts': {'NOISE': 'Estimate from 10:25, no newer bar from the engine: If it fires at the 10:45 close: 20 sh = ',
                       'ORB': 'Estimate from 10:25, no newer bar from the engine: If it fires at the 10:45 close: 10 sh (fixed size)'},
            'lines': {'DIP': _NT_DIP}, 'grey': {'NOISE': True, 'ORB': True, 'DIP': False}},
    # the session VWAP starts again at the open: the exit rule drops the last bar's 'now' figure
    'offsession': {'lines': {'NOISE': 'Next session (Wed 10-21): 10-30 sh - set at the close of the bar it fires on',
                             'ORB': 'Next session (Wed 10-21): 10 sh (fixed size) once the opening range sets at 09:40', 'DIP': _NT_DIP},
                   'body': {'NOISE': {'Exit rule': ['Out at the next open after a 5-min close back across VWAP, after a bar touches the stop']}},
                   'body_not': {'NOISE': {'Exit rule': ['(now']}}},
    'click': {'lines': {'NOISE': _NT_NOISE}, 'expanded': {'NOISE': 'false'}, 'click': True},
    # the box's orb_resting.mode is stop: ORB's stop rests at Webull - the engine's exit words (the same in every mode) and the page's note
    'orb_rest': {'lines': {'ORB': _NT_ORB},
                 'body': {'ORB': {'Max loss, next trade': ['Planned, at the stop. The stop rests at Webull, so only a gap through it fills worse; once '
                                                           'it moves to the entry the planned loss is about $0.'],
                                  'Exit rule': ['Stop 4.60 a share from the entry close (2.5x the opening range), target 5x that; stop to the '
                                                'entry once a close is 2.30 up. Out at the close. The stop rests at Webull as an order; the target '
                                                'closes the trade at market after the 5-min bar that reaches it.']}},
                 'body_not': {'ORB': {'Max loss, next trade': ['checked on finished 5-min bars'], 'Exit rule': ['Nothing rests']}}},
    # orb_resting.mode stop_target (once its OCO is verified): the stop AND the target rest at Webull as one order
    'orb_rest_oco': {'lines': {'ORB': _NT_ORB},
                     'body': {'ORB': {'Max loss, next trade': ['Planned, at the stop. The stop rests at Webull, so only a gap through it fills worse'],
                                      'Exit rule': ['stop to the entry once a close is 2.30 up. Out at the close. The stop and the target rest at '
                                                    'Webull as one order (OCO).']}},
                     'body_not': {'ORB': {'Exit rule': ['Nothing rests', 'the target closes the trade at market']}}},
    # a short ORB day on a half-cent opening range (Webull's bars carry sub-cent prices): the breakeven arms on a close that far DOWN, and the
    # range, the risk a share and the exit rule's stop all at the doc's own precision, so 10 x 4.5875 = $45.88 and 2.5 x 1.835 = 4.5875
    'orb_short': {'lines': {'ORB': 'If it fires at the 10:45 close: 10 sh (fixed size) \u00b7 short only today, below 720.11',
                            'NOISE': _NT_NOISE, 'DIP': _NT_DIP},
                  'body': {'ORB': {'Max loss, next trade': ['10 sh x $4.5875 = $45.88 (stop 2.5x the opening range of 1.835)'],
                                   'Needs': ['A 5-min close below 720.11 (short only today); last 722.12'],
                                   'Exit rule': ['Stop 4.5875 a share from the entry close (2.5x the opening range), target 5x that; stop to '
                                                 'the entry once a close is 2.2938 down. Out at the close. Nothing rests at Webull']}},
                  'body_not': {'ORB': {'Exit rule': [' up. ']}}},
    # each leg's own Webull send rail (send_block): Webull still holds NOISE although the book is flat; ORB over the adapter's share limit
    'send_leg': {'lines': {'NOISE': _NT_NOISE + ' \u00b7 book only - not sent to Webull (Webull still shows an open NOISE position)',
                           'ORB': _NT_ORB + ' \u00b7 book only - not sent to Webull (over Webull\u2019s per-strategy share limit)',
                           'DIP': _NT_DIP}},
    # Webull's own daily loss rail (broker_daily, scope send_shared): ORB and NOISE open book-only; DIP #424 carries its own rail there
    'broker_daily': {'lines': dict([(k, v + ' \u00b7 book only - not sent to Webull (Webull\u2019s own daily loss rail is hit)')
                                    for k, v in (('NOISE', _NT_NOISE), ('ORB', _NT_ORB))], DIP=_NT_DIP)},
    # the engine preview failed for NOISE (grey); ORB sits the day out on quiet recent days (its own fresh line)
    'error': {'lines': {'NOISE': 'No estimate this bar - the engine preview failed', 'ORB': 'No ORB trade today - recent days were too quiet',
                        'DIP': _NT_DIP},
              'grey': {'NOISE': True, 'ORB': False, 'DIP': False}},
    # ORB before its opening range is done (NOISE still warming up: no line); the engine's exit words for that state, and nothing rests (log_only)
    'pending': {'lines': {'ORB': 'Opening range sets at 09:40; then 10 sh (fixed size) if it fires', 'NOISE': None},
                'grey': {'ORB': False},
                'body': {'ORB': {'Max loss, next trade': ['Set at 09:40, when the opening range is done (2.5x its size a share)'],
                                 'Needs': ['The 09:30 and 09:35 bars set the level at 09:40'],
                                 'Exit rule': ['Stop 2.5x the opening range from the entry close, target 5x that; stop to the entry once a close is '
                                               '0.5x that in its favour. Out at the close. Nothing rests at Webull']}}},
    # NOISE refused by the full cap while Webull is halted: a refused line never says book only; the lines that name a size do
    'capfull_halted': {'lines': {'NOISE': 'If it fires at the 10:45 close: refused - the 85-share cap is full (85 held)',
                                 'ORB': _NT_ORB + ' \u00b7 book only - not sent to Webull (Webull orders are halted)',
                                 'DIP': _NT_DIP + ' \u00b7 book only - not sent to Webull (Webull orders are halted)'}},
    # NOISE past its last entry time; ORB has had its one trade
    'late': {'lines': {'NOISE': 'No new NOISE entries today (last entry 15:55)', 'ORB': 'Done for today - ORB trades once a session', 'DIP': _NT_DIP}},
    # ORB's entry check paused on thin volume; NOISE's day skipped (yesterday's range in its top 5%)
    'paused': {'lines': {'ORB': 'Not at the 10:45 close - volume is under 80% of normal so far; it can still fire later',
                         'NOISE': 'No NOISE entries today - yesterday\u2019s range was in its top 5%', 'DIP': _NT_DIP}},
    # Webull holds 90 under an 85 cap (room -5); NOISE set to 0 shares; ORB's 10 over a 5-share per-strategy limit; DIP #424's own cap tight
    'overcap': {'lines': {'NOISE': 'NOISE is set to 0 shares - no orders',
                          'ORB': 'If it fires at the 10:45 close: refused - 10 sh is over the per-strategy limit',
                          'DIP': '3 of 7 slots free, the DIP #424 cap (42 sh) fits 2'},
                'cap': '85 sh \u00b7 90 held \u00b7 0 room (over by 5)',
                'body': {'NOISE': {'Cap room': ['0 of 85 sh free (90 held, over by 5)']}}},
    # in the session, the engine's newest bar is Monday's last one (it has written nothing today) and the feed is stale: every line says so
    'engine_down': {'lines': dict((k, 'No new entries while the price feed is stale') for k in ('NOISE', 'ORB', 'DIP')),
                    'grey': {'NOISE': True, 'ORB': True, 'DIP': False}},
    # the same at 10:41 with the feed fine: no estimate today, grey - never "Today from 09:40" an hour after today's first bar was due
    'noday': {'lines': {'NOISE': 'No estimate from the engine yet today (its last bar closed Mon 10-19 16:00)',
                        'ORB': 'No estimate from the engine yet today (its last bar closed Mon 10-19 16:00)', 'DIP': _NT_DIP},
              'grey': {'NOISE': True, 'ORB': True, 'DIP': False},
              'body_not': {'NOISE': {'Exit rule': ['(now']}}},
    # 09:32 on Monday's estimate: today's first bar is not due yet, so today's range, in the plain colour
    'early': {'lines': {'NOISE': 'Today from 09:40: 10-30 sh - set at the close of the bar it fires on',
                        'ORB': 'Today from 09:40: 10 sh (fixed size) once the opening range sets at 09:40', 'DIP': _NT_DIP},
              'grey': {'NOISE': False, 'ORB': False, 'DIP': False}},
    # the evening with the kill switch on: it holds into the next session, so no next-session size
    'kill_evening': {'lines': dict((k, 'No new entries - the kill switch is on') for k in ('NOISE', 'ORB', 'DIP')),
                     'grey': {'NOISE': False, 'ORB': False, 'DIP': False}},
    # Wednesday before Thanksgiving: the next session is Friday's 13:00 half day - ORB_R6 skips it, NOISE trades it
    'orb_halfday': {'lines': {'ORB': 'Next session (Fri 11-27): no ORB trade (a 13:00 half day)',
                              'NOISE': 'Next session (Fri 11-27): 10-30 sh - set at the close of the bar it fires on', 'DIP': _NT_DIP}},
    'phone': {'lines': {'NOISE': _NT_NOISE}, 'expanded': {'NOISE': 'true'}, 'body': {'NOISE': {'Daily stop left': [_NT_STOP]}}, 'mono': True},
}


def _dip_doc(base, evening=False, rail=None, shadow=True, rail_input=True):
    """`base` with DIP #424 live (DIP_FIXTURE): leg_families, positions and positions_live replaced, rails and today merged one level, the
    closed DIP trades added to trades_all where they closed (newest close first, the base rows' order kept), plus the box's shadow block
    (the Shadow fold must be unchanged). evening: after the close, ORB and NOISE flat - only the DIP lots held. rail: rails.dip_rail.
    rail_input False: a box that does not send today.dip_rail_input (the rail's own figure)."""
    d = json.loads(json.dumps(base))
    o = json.load(io.open(DIP_FIXTURE, encoding='utf-8'))
    for k in ('leg_families', 'positions', 'positions_live'):
        d[k] = o[k]
    d['rails'] = dict(d.get('rails') or {}, **o['rails'])
    d['today'] = dict(d.get('today') or {}, **o['today'])
    rows = list(d.get('trades_all') or [])
    for t in sorted(o['trades'], key=lambda x: x['exit_ts'], reverse=True):
        i = next((j for j, x in enumerate(rows) if str(x.get('exit_ts') or '') < t['exit_ts']), len(rows))
        rows.insert(i, t)
    d['trades_all'] = rows
    if evening:
        d['positions'] = dict((k, v) for k, v in d['positions'].items() if k.startswith('DIP_'))
        pl = d['positions_live']
        pl['legs'] = [x for x in pl['legs'] if str(x.get('leg')).startswith('DIP_')]
        pl['total_open_pnl'] = round(sum(x['open_pnl'] for x in pl['legs']), 2)
        d['today']['unrealized_pnl'] = pl['total_open_pnl']
    if rail is not None:
        d['rails']['dip_rail'] = rail
    if not rail_input:
        d['today'].pop('dip_rail_input', None)
    return _shtr_doc(d) if shadow else d


def _et_str(ms, fmt='%Y-%m-%d %H:%M:%S'):
    """Epoch ms -> New York wall clock text: et_ms's inverse, with its daylight saving rule."""
    import datetime as _dt
    s = int(ms) // 1000
    for off in (-4, -5):
        w = _dt.datetime.fromtimestamp(s, _dt.timezone(_dt.timedelta(hours=off))).replace(tzinfo=None)
        if et_ms(w.strftime('%Y-%m-%d %H:%M:%S')) == s * 1000:
            return w.strftime(fmt)
    raise ValueError('no New York time for %r' % ms)


def _next_doc(base, case, now, age=40, bar_close=None):
    """`base` with NEXT_FIXTURE's `case` laid on (NEXT TRADE, item 53): its next_trade block; positions_drop taken out of positions and
    positions_live, its positions / positions_live_legs added (the net share counts summed again, so the share check agrees); extra_trades
    put into trades_all where they closed (newest close first); rails and today merged one level. The block's own times follow this variant's
    clock: worked out `age` s before `now` (or 31 s after `bar_close`) on the 5-minute bar that had closed by then, and published with the
    doc (at = its updated_at), so no case goes stale by date."""
    d = json.loads(json.dumps(base))
    c = json.load(io.open(NEXT_FIXTURE, encoding='utf-8'))['cases'][case]
    nt = json.loads(json.dumps(c['next_trade']))
    drop = set(c.get('positions_drop') or [])
    pos = dict((k, v) for k, v in (d.get('positions') or {}).items() if k not in drop)
    pos.update(c.get('positions') or {})
    d['positions'] = pos
    pl = dict(d.get('positions_live') or {})
    legs = [x for x in pl.get('legs') or [] if x.get('leg') not in drop] + list(c.get('positions_live_legs') or [])
    net = sum((1 if x.get('side') == 'long' else -1) * int(x.get('shares') or 0) for x in legs)
    pl.update({'legs': legs, 'legs_net_qty': net, 'broker_net_qty': net, 'mismatch': False,
               'total_open_pnl': round(sum(float(x.get('open_pnl') or 0) for x in legs), 2)})
    d['positions_live'] = pl
    rows = list(d.get('trades_all') or [])
    for t in sorted(c.get('extra_trades') or [], key=lambda x: x['exit_ts'], reverse=True):
        i = next((j for j, x in enumerate(rows) if str(x.get('exit_ts') or '') < t['exit_ts']), len(rows))
        rows.insert(i, t)
    d['trades_all'] = rows
    for k in ('rails', 'today'):
        if c.get(k):
            d[k] = dict(d.get(k) or {}, **c[k])
    done = et_ms(bar_close) + 31000 if bar_close else et_ms(now) - age * 1000
    closed = done - 31000 if bar_close else done // 300000 * 300000
    at = d.get('updated_at') or now
    nt['at'] = at
    nt['src'].update({'bar': _et_str(closed - 300000, '%Y-%m-%d %H:%M'), 'bar_close': _et_str(closed), 'computed_at': _et_str(done),
                      'age_s': max(0, (et_ms(at) - done) // 1000)})
    d['next_trade'] = nt
    return d


def _variant_docs(fixture):
    """[(name, now, doc, expect)] -- the freshness variants. expect keys: silent / keel / publish /
    tickgap = the chip text or None (absent); today = the hero today word; top = (state, text) of
    the top bar chip; strip_has / strip_lacks; stop / orders / legtoday = the day word on the
    daily-stop caption / orders header / opened NOISE leg; asof_has; eq_stale."""
    import copy

    def base(keel='2026-10-02'):
        d = copy.deepcopy(fixture)
        d['keel']['NOISE']['trained_through'] = keel
        return d

    def move_to(d, updated, day, as_of, last_ok, fails=0):
        d['updated_at'] = updated
        d['trade_ids']['day'] = day
        d['orb_resting']['day'] = day
        for o in d['today']['orders']:
            o['ts_et'] = day + o['ts_et'][10:]
        for t in d['today']['trades']:
            t['entry_ts'] = day + t['entry_ts'][10:]
            t['exit_ts'] = day + t['exit_ts'][10:]
        d['equity']['as_of_et'] = as_of
        d['health'] = {'publish_fail_today': fails, 'last_publish_ok_et': last_ok, 'tick_gap_max_s_today': 4.2}
        return d

    def fri(d):
        return move_to(d, '2026-10-02 15:58:40', '2026-10-02', '2026-10-02 15:58:10', '15:57:40')

    out = []
    none = {'silent': None, 'keel': None, 'publish': None, 'pubgap': None, 'tickgap': None, 'noread': None}
    out.append(('fresh in the session', FRESH_NOW, base(), dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               strip_has=['box 24 s', 'feed OK'], strip_lacks=['BOX SILENT'], stop='today',
               orders='today', legtoday='TODAY', asof_has='as of 10:01:35', eq_stale=False, calendar=True,
               # keeps checklist: the page's own figures on the fixture, with the System fold open for its host line and Orders sentence
               system=True, broker_line='Webull fills -$3.98 · 8 book-only', par_chip=None, fills_chip=False,
               hostline='Running on PROBE-PC \u00b7 one-computer check OK', host=('ok', ['Running on PROBE-PC', 'one-computer check OK'], True),
               recon=('ok', 'OK \u2014 Webull holds flat \u00b7 legs sum to flat'),
               legtodayval=leg_today_want(base(), 'NOISE'), ordmode_has=['OFF', 'Simulated only'], stop_has=['estimate'],
               flags_lacks=['BREAKER TRIPPED', 'KILL ACTIVE', FILLS_CHIP, 'PARITY MISMATCH'])))
    out.append(('5 minutes old in the session', '2026-10-05 10:08:06', base(), dict(none, silent='BOX SILENT 5 min',
               today='today', top=('stale', 'WEBULL STALE 5 min'),
               strip_has=['BOX SILENT 5 min', 'last Mon 10:03'], strip_lacks=['feed OK'],
               stop='today', orders='today', legtoday='TODAY', asof_has='as of 10:01:35', eq_stale=True,
               eq_why='the box has been silent', mini_silent='Last known: OFF, as of Mon 10:03.')))
    out.append(("Saturday noon, Friday's doc", '2026-10-03 12:00:00', fri(base()), dict(none,
               silent='BOX SILENT since Fri 15:58', today='Fri 10-02', top=('stale', 'WEBULL STALE since Fri 15:58'),
               strip_has=['BOX SILENT since Fri 15:58'], strip_lacks=['feed OK'], stop='Fri 10-02',
               orders='Fri 10-02', legtoday='FRI 10-02', asof_has='as of Fri 10-02 15:58:10', eq_stale=True)))
    out.append(("Monday 08:50 before the open, Friday's doc", '2026-10-05 08:50:00', fri(base()), dict(none,
               silent='BOX SILENT since Fri 15:58', today='Fri 10-02', top=('stale', 'WEBULL STALE since Fri 15:58'),
               strip_has=['BOX SILENT since Fri 15:58'], strip_lacks=['feed OK'], stop='Fri 10-02',
               orders='Fri 10-02', legtoday='FRI 10-02', asof_has='as of Fri 10-02', eq_stale=True,
               keelline='the next session is Mon Oct 5 - up to date')))
    # KEEL rebuilt that evening (a missed rebuild would raise its own chip): only the doc's age is under test
    out.append(('quiet evening, 6 minutes old', '2026-10-05 20:41:00',
               move_to(base('2026-10-05'), '2026-10-05 20:35:00', '2026-10-05', '2026-10-05 15:59:30', '20:25:00', fails=111),
               dict(none, today='today', top=('flat', 'WEBULL FLAT'), strip_has=['box 6 min', 'feed OK'],
                    strip_lacks=['BOX SILENT'], stop='today', orders='today', legtoday='TODAY',
                    asof_has='as of 15:59:30', eq_stale=False, system=True, lasttick='ok')))
    out.append(('quiet Saturday, written after the close', '2026-10-03 12:00:00',
               move_to(base(), '2026-10-03 11:55:00', '2026-10-02', '2026-10-02 15:59:30', '11:45:00'),
               dict(none, today='Fri 10-02', top=('flat', 'WEBULL FLAT'), strip_has=['box 5 min'],
                    strip_lacks=['BOX SILENT'], stop='Fri 10-02', orders='Fri 10-02', legtoday='FRI 10-02',
                    asof_has='as of Fri 10-02 15:59:30', eq_stale=False)))
    wedge = move_to(base(), '2026-10-03 17:11:40', '2026-10-02', '2026-10-02 15:59:30', '17:01:40')
    wedge['lease']['renew_every_sec'] = 600.0
    out.append(('weekend wedge, Saturday 17:11 doc on Sunday', '2026-10-04 10:00:00', wedge, dict(none,
               silent='BOX SILENT since Sat 17:11', today='Fri 10-02', top=('stale', 'WEBULL STALE since Sat 17:11'),
               strip_has=['BOX SILENT since Sat 17:11'], strip_lacks=['feed OK'], stop='Fri 10-02',
               orders='Fri 10-02', legtoday='FRI 10-02', eq_stale=True)))
    # Monday in the session on Tuesday's data: 3 CLOSED sessions old (Wed, Thu, Fri), Monday's is under way
    out.append(("KEEL on Tuesday's data, Monday in the session", FRESH_NOW, base('2026-09-29'), dict(none,
               keel='KEEL on Sep 29 data - 3 sessions old', keelwarn='KEEL model built on Sep 29 data, 3 closed sessions old',
               keelline='the last closed session is Fri Oct 2, so it is 3 sessions behind',
               today='today', top=('flat', 'WEBULL FLAT'), strip_lacks=['BOX SILENT'], eq_stale=False)))
    pf = base()
    pf['health'] = {'publish_fail_today': 5, 'last_publish_ok_et': '10:00:41', 'tick_gap_max_s_today': 75.0}
    pf['events'] = [{'ts_et': '2026-10-05 10:02:50', 'kind': 'publish_down',
                     'text': 'Firestore publish failing (timed out after 8s) -- shadow keeps ticking, 5 failure(s) today'}] + pf['events']
    out.append(('publish failures + a 75 s stall', FRESH_NOW, pf, dict(none, publish='UPDATES FAILING (5 today)',
               tickgap='BOX STALLED 75 s TODAY', today='today', top=('flat', 'WEBULL FLAT'),
               strip_has=['saves failing (5 today)'], strip_lacks=['BOX SILENT'], eq_stale=False)))
    ht = base()
    ht['broker']['halted'] = True
    ht['broker']['halt_reason'] = 'kill file present'
    out.append(('orders halted', FRESH_NOW, ht, dict(none, today='today', top=('halted', 'WEBULL HALTED'),
               ordsum_start='HALTED', ordsum_has=['daily stop used'])))
    # LEDGER step 11: the Orders fold's one-line header carries the daily stop's state (the figure the breaker counts, out of the limit)
    nl = base()
    nl['today']['breaker_input'] = -330.0
    out.append(('daily stop 83% used', FRESH_NOW, nl, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               ordsum_start='OFF', ordsum_has=['$330.00 of $400.00 daily stop used', 'near the limit'], ordsum_lacks=['stopped for the day'])))
    st = base()
    st['today']['breaker_input'] = -410.0
    out.append(('daily stop reached', FRESH_NOW, st, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               ordsum_start='OFF', ordsum_has=['$410.00 of $400.00 daily stop used', 'stopped for the day'], ordsum_lacks=['near the limit'])))
    tr_ = base()
    tr_['breaker_tripped'] = True
    out.append(('breaker tripped, no figure', FRESH_NOW, tr_, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               ordsum_start='OFF', ordsum_has=['daily stop used', 'stopped for the day'], ordsum_lacks=['near the limit'])))
    # review fixes (2026-10-05, second pass)
    out.append(("Monday 09:30:30 just after the open, Friday's doc", '2026-10-05 09:30:30', fri(base()), dict(none,
               silent='BOX SILENT since Fri 15:58', today='Fri 10-02', top=('stale', 'WEBULL STALE since Fri 15:58'),
               strip_has=['BOX SILENT since Fri 15:58'], strip_lacks=['feed OK'], stop='Fri 10-02',
               orders='Fri 10-02', legtoday='FRI 10-02', eq_stale=True)))
    out.append(('Monday 09:31 just after the open, a 09:25 doc', '2026-10-05 09:31:00',
               move_to(base(), '2026-10-05 09:25:00', '2026-10-05', '2026-10-05 09:24:30', '09:24:40'),
               dict(none, today='today', top=('flat', 'WEBULL FLAT'), strip_has=['box 6 min', 'feed OK'],
                    strip_lacks=['BOX SILENT'], stop='today', orders='today', legtoday='TODAY')))
    armed = fri(base())
    armed['broker'].update({'effective_mode': 'PAPER', 'requested_mode': 'PAPER', 'lease_ok_to_send': True})
    out.append(("armed book, Friday's doc seen Monday 08:50 (System open)", '2026-10-05 08:50:00', armed, dict(none,
               silent='BOX SILENT since Fri 15:58', today='Fri 10-02', top=('stale', 'WEBULL STALE since Fri 15:58'),
               strip_has=['BOX SILENT since Fri 15:58'], stop='Fri 10-02', orders='Fri 10-02',
               mini_silent='Last known: PAPER, as of Fri 15:58.', ordmode='BOX SILENT', eq_stale=True,
               lasttick='stale')))
    gap = base()
    gap['health'] = {'publish_fail_today': 111, 'last_publish_ok_et': '10:00:41', 'tick_gap_max_s_today': 4.2}
    gap['events'] = [e for e in gap['events'] if e.get('kind') != 'publish_down']
    out.append(('a gap before this save, no failed-save event', FRESH_NOW, gap, dict(none, pubgap='UPDATES PAUSED 2 min',
               today='today', top=('flat', 'WEBULL FLAT'), strip_has=['updates paused 2 min before this one'],
               strip_lacks=['BOX SILENT', 'saves failing'], eq_stale=False)))
    # the page's own read failed: the hero and strip blame the page, never the box (review 4th pass)
    out.append(("the page's own read failed, Friday's doc on Monday 08:50", '2026-10-05 08:50:00', fri(base()), dict(none,
               noread='THIS PAGE CANNOT READ (copy from Fri 15:58)', today='Fri 10-02', top=('noread', 'WEBULL NO STATUS'),
               strip_has=['THIS PAGE CANNOT READ', 'last Fri 15:58'], strip_lacks=['BOX SILENT', 'feed OK'],
               eq_stale=True, eq_why='this page cannot read', liveErr=True, system=True)))
    # review fixes (2026-10-05, third pass)
    # saves kept failing after the box's one publish_down event (it logs one per 10 min at most):
    # the event is 13.5 min old, but this page saw the count go 5 -> 7 on the 10:03:06 save
    mem_prev = base()
    mem_prev['updated_at'] = '2026-10-05 10:01:06'
    mem_prev['health'] = {'publish_fail_today': 5, 'last_publish_ok_et': '09:57:46', 'tick_gap_max_s_today': 4.2}
    mem = base()
    mem['health'] = {'publish_fail_today': 7, 'last_publish_ok_et': '10:02:46', 'tick_gap_max_s_today': 4.2}
    mem['events'] = [{'ts_et': '2026-10-05 09:50:00', 'kind': 'publish_down',
                      'text': 'Firestore publish failing (timed out after 8s) -- shadow keeps ticking, 3 failure(s) today'}] + \
        [e for e in mem['events'] if e.get('kind') != 'publish_down']
    out.append(("saves still failing after the box's 10-minute event", FRESH_NOW, mem, dict(none,
               publish='UPDATES FAILING (7 today)', today='today', top=('flat', 'WEBULL FLAT'),
               strip_has=['saves failing (7 today)'], strip_lacks=['BOX SILENT'], eq_stale=False, prev=mem_prev)))
    out.append(("quiet Saturday, KEEL missed Friday's rebuild", '2026-10-03 12:00:00',
               move_to(base('2026-10-01'), '2026-10-03 11:55:00', '2026-10-02', '2026-10-02 15:59:30', '11:45:00'),
               dict(none, today='Fri 10-02', top=('flat', 'WEBULL FLAT'), strip_lacks=['BOX SILENT'], eq_stale=False,
                    keel='KEEL on Oct 1 data - 1 session old', keelwarn='KEEL model built on Oct 1 data, 1 closed session old',
                    keelline='the latest session is Fri Oct 2, so it is 1 session behind - the last rebuild')))
    out.append(('Monday 17:00 after the close, KEEL rebuild still to come', '2026-10-05 17:00:00',
               move_to(base(), '2026-10-05 16:58:00', '2026-10-05', '2026-10-05 15:59:30', '16:57:00'),
               dict(none, today='today', top=('flat', 'WEBULL FLAT'), strip_lacks=['BOX SILENT'], eq_stale=False,
                    keelline='the latest session is Mon Oct 5 - 1 session behind until tonight')))
    pre = move_to(base('2026-10-05'), '2026-10-06 07:55:00', '2026-10-06', '2026-10-06 07:54:30', '07:45:00')
    pre['health']['tick_gap_max_s_today'] = 75.0
    out.append(("Tuesday 08:00 before the open, the last session's stall", '2026-10-06 08:00:00', pre, dict(none,
               today='today', top=('flat', 'WEBULL FLAT'), strip_lacks=['BOX SILENT'], eq_stale=False,
               keelline='the next session is Tue Oct 6 - up to date')))
    for vp in ('laptop', 'phone'):
        # a phone keeps 'checked HH:MM' in the tooltip while the check is fresh (the chip still takes a row of
        # its own in the phone top bar, 70 to 90 px, even when short: a shared top bar call, routed to TRADING-LOG)
        out.append(("HOME tab (%s), Friday's doc on Saturday" % vp, '2026-10-03 12:00:00', fri(base()), dict(none,
                   tab='home', vp=vp, top=('stale', 'WEBULL STALE since Fri 15:58' + (', checked 12:00' if vp == 'laptop' else '')))))
    # review fixes (2026-10-05, fourth pass)
    # a page back hours later the same day with a higher failed-save count: not two saves in a row
    back_prev = move_to(base(), '2026-10-05 10:00:00', '2026-10-05', '2026-10-05 09:59:30', '09:59:40', fails=0)
    back = move_to(base(), '2026-10-05 14:00:00', '2026-10-05', '2026-10-05 13:59:30', '13:59:40', fails=6)
    back['events'] = [{'ts_et': '2026-10-05 11:00:00', 'kind': 'publish_down',
                       'text': 'Firestore publish failing (timed out after 8s) -- shadow keeps ticking, 1 failure(s) today'}] + \
        [e for e in back['events'] if e.get('kind') != 'publish_down']
    out.append(('page back hours later, more failed saves since', '2026-10-05 14:00:20', back, dict(none,
               today='today', top=('flat', 'WEBULL FLAT'), strip_lacks=['saves failing', 'BOX SILENT'], eq_stale=False,
               prev=back_prev)))
    # the first copy this page saw came from the browser's cache: never a starting count
    cache_prev = base()
    cache_prev['updated_at'] = '2026-10-05 10:02:46'
    cache_prev['health'] = {'publish_fail_today': 5, 'last_publish_ok_et': '10:02:36', 'tick_gap_max_s_today': 4.2}
    out.append(('a cached first copy, then a higher count', FRESH_NOW, mem, dict(none, today='today',
               top=('flat', 'WEBULL FLAT'), strip_lacks=['saves failing'], eq_stale=False, prev=cache_prev, prev_cache=True)))
    # no promised cadence in the doc: the box's slowest rule (10 min) still catches a weekend wedge
    nocad = move_to(base(), '2026-10-03 17:11:40', '2026-10-02', '2026-10-02 15:59:30', '17:01:40')
    nocad['lease'].pop('renew_every_sec', None)
    out.append(('Monday 08:50, a Saturday 17:11 doc, no promised cadence', '2026-10-05 08:50:00', nocad, dict(none,
               silent='BOX SILENT since Sat 17:11', today='Fri 10-02', top=('stale', 'WEBULL STALE since Sat 17:11'),
               strip_has=['BOX SILENT since Sat 17:11'], strip_lacks=['feed OK'], eq_stale=True)))
    # the last good save was on an earlier day (time of day only): the pause's length is left out
    over = move_to(base(), '2026-10-05 09:35:00', '2026-10-05', '2026-10-05 09:34:30', '17:01:40', fails=3)
    over['events'] = [e for e in over['events'] if e.get('kind') != 'publish_down']
    out.append(('a pause from an earlier day (the Sat-Mon wedge)', '2026-10-05 09:35:20', over, dict(none,
               pubgap='UPDATES PAUSED', today='today', top=('flat', 'WEBULL FLAT'),
               strip_has=['updates paused since 17:01:40 before this one'], strip_lacks=['BOX SILENT'], eq_stale=False)))
    # an open position: the chip counts it; on a silent box its leg pill turns grey
    def opened(d):
        d['positions'] = {'NOISE': {'side': 'long', 'shares': '10', 'entry_px': '600.10',
                                    'entry_ts': '2026-10-05 10:00:05', 'unrealized': '4.20'}}
        d['positions_live'] = {'legs': [{'leg': 'NOISE', 'side': 'long', 'shares': 10, 'entry_px': 600.1,
                                         'live_px': 600.52, 'live_source': 'stream', 'live_age_s': 1.0,
                                         'open_pnl': 4.2, 'time_in_trade_min': 3}],
                               'total_open_pnl': 4.2, 'legs_net_qty': 10, 'broker_net_qty': 10, 'mismatch': False}
        return d
    out.append(('an open position', FRESH_NOW, opened(base()), dict(none, today='today', top=('open', 'WEBULL 1 OPEN'),
               legpill='colour', live_has='now $600.52', live_lacks='last seen', openpnl='colour', unreal='colour', eq_stale=False,
               recon=('ok', 'OK \u2014 Webull holds long 10 \u00b7 legs sum to long 10'))))
    # silent: no current price - 'last seen ... at' the box's time, never 'now', and the open figures grey
    out.append(('an open position, box silent 5 min', '2026-10-05 10:08:06', opened(base()), dict(none,
               silent='BOX SILENT 5 min', today='today', top=('stale', 'WEBULL STALE 5 min'), legpill='grey',
               live_has='last seen $600.52 at 10:03', live_lacks=' now ', openpnl='grey', unreal='grey', eq_stale=True)))
    blk = base()
    blk['broker'].update({'effective_mode': 'PAPER', 'requested_mode': 'PAPER', 'lease_ok_to_send': False,
                          'lease_block_reason': 'lease held by another host'})
    out.append(('a blocked book', FRESH_NOW, blk, dict(none, today='today', top=('blocked', 'WEBULL BLOCKED'), eq_stale=False,
               # keeps checklist: another computer holds the lease -> the System fold's host line names the reason, never OK
               system=True, hostline='Running on PROBE-PC \u00b7 one-computer check lease held by another host',
               host=('blocked', ['one-computer check lease held by another host'], False))))
    # a holiday is not a session: Thanksgiving noon with a doc written 5 min ago reads quiet, not silent
    out.append(('Thanksgiving noon, a fresh quiet doc', '2026-11-26 12:00:00',
               move_to(base('2026-11-25'), '2026-11-26 11:55:00', '2026-11-25', '2026-11-25 15:59:30', '11:45:00'),
               dict(none, today='Wed 11-25', top=('flat', 'WEBULL FLAT'), strip_has=['closed', 'box 5 min'],
                    strip_lacks=['BOX SILENT', 'open ·'], stop='Wed 11-25', orders='Wed 11-25', legtoday='WED 11-25',
                    asof_has='as of Wed 11-25 15:59:30', eq_stale=False,
                    keelline='the latest session is Wed Nov 25 - up to date')))
    # the 30 s timer: a page left open while the box goes quiet (finding 8). Rendered fresh, then the
    # clock moves 5 min on and only the timer's body runs - no new doc, no renderApp from the probe
    out.append(('page left open, the box goes quiet (timer)', '2026-10-05 10:08:36', base(), dict(none,
               silent='BOX SILENT 5 min', today='today', top=('stale', 'WEBULL STALE 5 min'),
               strip_has=['BOX SILENT 5 min'], eq_stale=True, tick=True, render_at=FRESH_NOW)))
    # HOME: the chip judges its copy as of the page's last check and says when that was
    out.append(('HOME tab, checked 30 min ago on a fresh doc', '2026-10-05 10:33:30', base(), dict(none,
               tab='home', vp='laptop', top=('flat', 'WEBULL FLAT, checked 10:03'), checked_at=FRESH_NOW)))
    # review fixes (2026-10-05, fifth pass)
    # 09:25 the box goes from every 10 min to every minute: the gap before the first faster save ran
    # under the 10 min rule, so a day with failed saves must not flash UPDATES PAUSED
    flash = move_to(base(), '2026-10-05 09:25:05', '2026-10-05', '2026-10-05 09:24:30', '09:16:40', fails=5)
    flash['lease']['renew_every_sec'] = 60.0
    flash['events'] = [e for e in flash['events'] if e.get('kind') != 'publish_down']
    out.append(('09:25 switch to the faster cadence, failed saves earlier today', '2026-10-05 09:25:20', flash, dict(none,
               today='today', top=('flat', 'WEBULL FLAT'), strip_lacks=['updates paused', 'BOX SILENT'], eq_stale=False)))
    # the clocks go back: a doc written at 01:30 in the repeated (winter time) hour, seen at 01:35 winter time
    dst = move_to(base('2026-10-30'), '2026-11-01 01:30:00', '2026-10-30', '2026-10-30 15:59:30', '01:20:00')
    out.append(('the repeated 01:00 hour when the clocks go back', et_ms('2026-11-01 01:35:00') + 3600000, dst, dict(none,
               today='Fri 10-30', top=('flat', 'WEBULL FLAT'), strip_has=['box 5 min'], strip_lacks=['BOX SILENT'],
               stop='Fri 10-30', orders='Fri 10-30', eq_stale=False)))
    # this device lost its own network: no listener error arrives, the copy just ages
    out.append(('this device offline, its copy 5 min old in the session', '2026-10-05 10:08:06', base(), dict(none,
               noread='THIS PAGE CANNOT READ (copy from Mon 10:03)', today='today', top=('noread', 'WEBULL NO STATUS'),
               strip_has=['THIS PAGE CANNOT READ'], strip_lacks=['BOX SILENT', 'feed OK'], eq_stale=True,
               eq_why='this page cannot read', offline=True)))
    # a HOME tab left visible overnight: the check is from yesterday and says which day
    eve = move_to(base(), '2026-10-05 19:55:00', '2026-10-05', '2026-10-05 15:59:30', '19:45:00')
    for vp in ('laptop', 'phone'):
        out.append(('HOME tab (%s) left open overnight, checked the evening before' % vp, '2026-10-06 10:00:00', eve, dict(none,
                   tab='home', vp=vp, top=('flat', 'WEBULL FLAT, checked Mon 19:56'), checked_at='2026-10-05 19:56:00')))
    # an account with no Webull paper box: no chip at all
    out.append(('HOME tab, an account with no Webull box', FRESH_NOW, base(), dict(none,
               tab='home', vp='laptop', top=None, top_hidden=True, missing=True)))
    # a phone's first read lands a stale doc away from the board: the longer chip wraps the top bar,
    # and the sticky sub-tab strip must move down with it (scrolled 600 px)
    out.append(('HOME tab (phone), the first read lands a stale doc', '2026-10-03 12:00:00', fri(base()), dict(none,
               tab='home', vp='phone', top=('stale', 'WEBULL STALE since Fri 15:58'), unloaded=True, fetch=fri(base()), pin=True)))
    halted = base()
    halted['updated_at'] = '2026-10-05 10:19:50'
    halted['broker'].update({'halted': True, 'halt_reason': 'kill file present'})
    out.append(('HOME tab, a .get() lands a halted doc', '2026-10-05 10:20:00', base(), dict(none,
               tab='home', vp='laptop', top=('halted', 'WEBULL HALTED, checked 10:20'), checked_at=FRESH_NOW,
               fetch=halted)))
    # review fixes (2026-10-05, sixth pass)
    # one failed save, logged by the box (its publish_down comes on the FIRST failure), the next save
    # worked 60 s later: a blip, not UPDATES FAILING (and a 60 s gap is not UPDATES PAUSED either)
    one = base()
    one['health'] = {'publish_fail_today': 1, 'last_publish_ok_et': '10:02:06', 'tick_gap_max_s_today': 4.2}
    one['events'] = [{'ts_et': '2026-10-05 10:02:30', 'kind': 'publish_down',
                      'text': 'Firestore publish failing (timed out after 8s) -- shadow keeps ticking, 1 failure(s) today'}] + \
        [e for e in one['events'] if e.get('kind') != 'publish_down']
    out.append(('one failed save, the box logged it', FRESH_NOW, one, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               strip_lacks=['saves failing', 'updates paused', 'BOX SILENT'], eq_stale=False)))
    # this page saw the count go 0 -> 1 between two saves in a row: also a blip
    rise_prev = base()
    rise_prev['updated_at'] = '2026-10-05 10:02:06'
    rise_prev['health'] = {'publish_fail_today': 0, 'last_publish_ok_et': '10:01:56', 'tick_gap_max_s_today': 4.2}
    rise_prev['events'] = [e for e in rise_prev['events'] if e.get('kind') != 'publish_down']
    rise1 = base()
    rise1['health'] = {'publish_fail_today': 1, 'last_publish_ok_et': '10:02:46', 'tick_gap_max_s_today': 4.2}
    rise1['events'] = [e for e in rise1['events'] if e.get('kind') != 'publish_down']
    out.append(('one failed save seen save to save', FRESH_NOW, rise1, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               strip_lacks=['saves failing'], eq_stale=False, prev=rise_prev)))
    # Monday 08:00 on Thursday's data: only Friday's rebuild was missed (1 closed session), and it is flagged
    out.append(("Monday 08:00, KEEL on Thursday's data", '2026-10-05 08:00:00',
               move_to(base('2026-10-01'), '2026-10-05 07:55:00', '2026-10-02', '2026-10-02 15:59:30', '07:45:00'),
               dict(none, today='Fri 10-02', top=('flat', 'WEBULL FLAT'), strip_lacks=['BOX SILENT'], eq_stale=False,
                    keel='KEEL on Oct 1 data - 1 session old', keelwarn='KEEL model built on Oct 1 data, 1 closed session old',
                    keelline='the last closed session is Fri Oct 2, so it is 1 session behind')))
    # the board's listener re-attaches after an error and its first snapshot is this browser's cached
    # copy: that is not a read, so the page still cannot read (it must not start blaming the box)
    out.append(('a cached listener snapshot after a read error', '2026-10-05 08:50:00', fri(base()), dict(none,
               noread='THIS PAGE CANNOT READ (copy from Fri 15:58)', today='Fri 10-02', top=('noread', 'WEBULL NO STATUS'),
               strip_has=['THIS PAGE CANNOT READ'], strip_lacks=['BOX SILENT'], eq_stale=True, liveErr=True, cachesnap=True)))
    # shown again away from the board: one read per 5 min at most there (each read is the whole doc), 30 s on the board
    out.append(('page shown again, HOME and the board', FRESH_NOW, base(), dict(none,
               tab='home', vp='laptop', top=('flat', 'WEBULL FLAT, checked 10:03'), visread=[0, 1, 1])))
    # KEEPS CHECKLIST (2026-10-07, post-landing review 2026-10-08): the hero's amber broker line (none / one / the fixture's eight, above / a box summary
    # that disagrees), the alarm chips (each drawn and left out; grey on a silent box), the Account fold's share check when Webull and the legs disagree,
    # the System fold's host line and Orders sentences, a strategy row's TODAY, the daily stop's own figure
    nobo = base()
    for t in nobo['trades_all']:
        t['book_only'] = False
    out.append(('no book-only trade', FRESH_NOW, nobo, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               broker_line=False)))
    onebo = base()
    kept = False
    for t in onebo['trades_all']:
        if t.get('book_only') and not _is_shadow(t) and not kept:
            kept = True
        else:
            t['book_only'] = False
    out.append(('one book-only trade', FRESH_NOW, onebo, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               broker_line='Webull fills -$23.58 · 1 book-only')))
    bx = base()
    bx['book_only_summary'] = dict(bx['book_only_summary'], book_only_count=3, broker_net=12.34)    # as if the box summed a shadow row, or before a trim
    out.append(("the box's own broker figure disagrees", FRESH_NOW, bx, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               broker_line='Webull fills -$3.98 · 8 book-only')))
    ntp = base()
    ntp['parity'] = dict(ntp['parity'], checked=5, ok=3, failed=2, worst_err_usd=4.2, note='the NinjaTrader mirror check: 2 of 5 trades are off')
    out.append(('NT parity: 2 of 5 mismatched', FRESH_NOW, ntp, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               par_chip='2 PARITY MISMATCHES', fills_chip=False)))
    def worse_leg(d, k='NOISE', a=-0.07):
        bp = d['broker_parity']
        bp['board_flag'] = True
        bp['legs'] = dict(bp.get('legs') or {})
        bp['legs'][k] = dict(bp['legs'].get(k) or {}, flag=True, avg_exec_ps=a)
        return d
    fbb = worse_leg(base())
    out.append(('fills behind the backtest (rolling flag)', FRESH_NOW, fbb, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               par_chip=None, fills_chip=True)))
    fbd = base()
    fbd['broker_parity'] = dict(fbd['broker_parity'], board_flag=True, board=dict(fbd['broker_parity']['board'], avg_exec_ps=-0.0612))
    out.append(('fills behind the backtest, board-wide only', FRESH_NOW, fbd, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               par_chip=None, fills_chip=True)))
    fbg = base()
    fbg['broker_parity'] = dict(fbg['broker_parity'], board_flag=True)   # the fixture's board and legs average BETTER than the backtest
    fbg['broker_parity']['legs'] = dict(fbg['broker_parity']['legs'], ORB=dict(fbg['broker_parity']['legs']['ORB'], flag=True))
    out.append(('a flag on a better-than-backtest average', FRESH_NOW, fbg, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               par_chip=None, fills_chip=False)))
    sbx = base()
    sbx['parity'] = dict(sbx['parity'], checked=5, ok=4, failed=1, worst_err_usd=2.1, note='the NinjaTrader mirror check: 1 of 5 trades is off')
    worse_leg(sbx)
    out.append(('one parity mismatch + fills behind, box silent 5 min', '2026-10-05 10:08:06', sbx, dict(none, silent='BOX SILENT 5 min',
               today='today', top=('stale', 'WEBULL STALE 5 min'), strip_has=['BOX SILENT 5 min'], strip_lacks=['feed OK'], stop='today',
               orders='today', legtoday='TODAY', eq_stale=True, mini_silent='Last known: OFF, as of Mon 10:03.',
               par_chip='1 PARITY MISMATCH', fills_chip=True)))
    shr = base()
    shr['positions_live'] = dict(shr['positions_live'], mismatch=True, broker_net_qty=10, legs_net_qty=0)
    out.append(('Webull holds 10 shares the legs do not', FRESH_NOW, shr, dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False,
               recon=('mismatch', 'MISMATCH \u2014 Webull holds long 10 \u00b7 legs sum to flat'))))
    # the host line on a silent box: grey, last known with its time, never a green OK (review L2)
    out.append(('the box silent 5 min, System open', '2026-10-05 10:08:06', base(), dict(none, silent='BOX SILENT 5 min',
               today='today', top=('stale', 'WEBULL STALE 5 min'), eq_stale=True, system=True,
               hostline='Running on PROBE-PC \u00b7 one-computer check OK (last known, as of Mon 10:03)',
               host=('stale', ['Running on PROBE-PC', 'one-computer check OK (last known, as of Mon 10:03)'], False))))

    def alarms(d):
        d['breaker_tripped'] = True
        d['kill'] = True
        worse_leg(d)
        d['parity'] = dict(d['parity'], checked=3, ok=1, failed=2)
        return d
    chips = ['BREAKER TRIPPED', 'KILL ACTIVE', FILLS_CHIP, '2 PARITY MISMATCHES']
    out.append(('the hero alarm chips', FRESH_NOW, alarms(base()), dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               eq_stale=False, flags_has=dict((c, 'colour') for c in chips), par_chip='2 PARITY MISMATCHES', fills_chip=True)))
    out.append(('the hero alarm chips, box silent 5 min', '2026-10-05 10:08:06', alarms(base()), dict(none, silent='BOX SILENT 5 min',
               today='today', top=('stale', 'WEBULL STALE 5 min'), eq_stale=True, flags_has=dict((c, 'grey') for c in chips),
               par_chip='2 PARITY MISMATCHES', fills_chip=True)))
    old = base()
    old['today'].pop('legs_record', None)
    out.append(('an older box with no legs_record', FRESH_NOW, old, dict(none, today='today', top=('flat', 'WEBULL FLAT'),
               eq_stale=False, legtodayval=leg_today_want(old, 'NOISE'), stop_has=['estimate'])))
    sysfresh = dict(none, today='today', top=('flat', 'WEBULL FLAT'), eq_stale=False, strip_lacks=['BOX SILENT'], system=True)
    pp = base()
    pp['broker'].update({'effective_mode': 'PAPER', 'requested_mode': 'PAPER', 'lease_ok_to_send': True, 'lease_block_reason': None})
    out.append(('PAPER, sending orders, System open', FRESH_NOW, pp, dict(sysfresh,
               ordmode_has=['PAPER', 'Sending orders to the Webull paper (practice) account.'],
               hostline='Running on PROBE-PC \u00b7 one-computer check OK', host=('ok', ['Running on PROBE-PC', 'one-computer check OK'], True))))
    bl = base()
    bl['broker'].update({'effective_mode': 'PAPER', 'requested_mode': 'PAPER', 'lease_ok_to_send': False,
                         'lease_block_reason': "lease unverifiable: host 'CLOUD-VM' claims the lease but its timestamp is missing"})
    out.append(('BLOCKED (lease unverifiable), System open', FRESH_NOW, bl, dict(sysfresh, top=('blocked', 'WEBULL BLOCKED'),
               ordmode_has=['BLOCKED', "can't confirm this is the only computer trading"],
               host=('blocked', ["one-computer check can't confirm this is the only computer trading"], False))))
    hr = base()
    hr['broker'].update({'effective_mode': 'PAPER', 'requested_mode': 'PAPER', 'halted': True,
                         'halt_reason': "reconcile mismatch: [{'symbol': 'QQQ', 'broker': 12.0, 'believed': 22.0}]"})
    out.append(('HALTED, System open', FRESH_NOW, hr, dict(sysfresh, top=('halted', 'WEBULL HALTED'),
               ordmode_has=['HALTED', "positions at Webull don't match the notebook"])))
    fb = fri(base())
    fb['today']['breaker_input'] = -120.0
    out.append(("Friday's doc with the breaker's own figure, Saturday noon", '2026-10-03 12:00:00', fb, dict(none,
               silent='BOX SILENT since Fri 15:58', today='Fri 10-02', top=('stale', 'WEBULL STALE since Fri 15:58'), stop='Fri 10-02',
               eq_stale=True, stop_has=['$120.00 of $400.00 daily stop used', 'from Fri 10-02', 'breaker figure'], stop_lacks=['estimate'])))
    # HOLD OVERNIGHT (owner GO 2026-10-09, MANAGER #106): ENGU-Q long 10 carried past the close on purpose - never an alarm
    def held(d, gap=None, pending=None):
        # the box's own fields (api/qqq_exec.py _held_position_fields): today's gap and the marks only once today's open mark is in
        f = {'held_overnight': True, 'held_since': '2026-10-05', 'nights_held': 1 if gap is not None else 0,
             'gap_usd': gap if gap is not None else 0.0, 'gap_today_usd': gap if gap is not None else 0.0,
             'close_mark_px': 600.63 if gap is not None else None, 'open_mark_px': 600.10 if gap is not None else None,
             'unrealized_rail': 4.2 if gap is not None else 0.0, 'close_pending': pending}
        d['positions'] = {'ENGUQ': dict({'side': 'long', 'shares': '10', 'entry_px': '600.10', 'entry_ts': '2026-10-05 10:00:05',
                                         'unrealized': '4.20'}, **f)}
        d['positions_live'] = {'legs': [dict({'leg': 'ENGUQ', 'side': 'long', 'shares': 10, 'entry_px': 600.1, 'live_px': 600.52,
                                              'live_source': 'stream', 'live_age_s': 1.0, 'open_pnl': 4.2, 'time_in_trade_min': 640}, **f)],
                               'total_open_pnl': 4.2, 'legs_net_qty': 10, 'broker_net_qty': 10, 'mismatch': False}
        d['today'] = dict(d['today'], overnight_gap_usd=gap if gap is not None else 0.0)
        d['rails']['session'] = dict(d['rails']['session'], hold_overnight_legs=['ENGUQ'])
        return d
    held_ok = ('ok', 'OK \u2014 Webull holds long 10 \u00b7 legs sum to long 10')
    held_eve = {'line': 'Held overnight \u00b7 its gap is set at the next open',
                'note': 'ENGU-Q held overnight \u00b7 its gap is set at the next open', 'gap': 'gap at the next open',
                'acct': 'held overnight', 'acct_sum': '1 held overnight',
                'stop_tip': 'A held overnight lot counts from today\u2019s open; its overnight gap is not counted.'}
    eve_doc = held(move_to(base('2026-10-05'), '2026-10-05 20:35:00', '2026-10-05', '2026-10-05 15:59:30', '20:25:00'))
    eve_ex = dict(none, today='today', top=('held', 'WEBULL 1 HELD'), strip_has=['box 6 min'], strip_lacks=['BOX SILENT'],
                  eq_stale=False, recon=held_ok, held=held_eve, open_leg='ENGUQ', hero_today='\u25bc -$2.60 today')
    out.append(('ENGU-Q held overnight, evening doc', '2026-10-05 20:41:00', eve_doc, eve_ex))
    out.append(('ENGU-Q held overnight, evening doc (375x812, Strategies open)', '2026-10-05 20:41:00', eve_doc,
                dict(eve_ex, vp='phone', fold_open=['list'])))
    out.append(('ENGU-Q held overnight, next morning before the open', '2026-10-06 08:50:00',
                held(move_to(base('2026-10-05'), '2026-10-06 08:45:00', '2026-10-06', '2026-10-06 08:44:30', '08:35:00')),
                dict(none, today='today', top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], eq_stale=False, recon=held_ok,
                     held=held_eve, open_leg='ENGUQ', hero_today='\u25bc -$6.80 today')))
    # the strategy's own exit came after the bell: nothing is sent while the market is closed, it sells at the open
    out.append(('ENGU-Q held overnight, its exit waits for the open', '2026-10-06 08:50:00',
                held(move_to(base('2026-10-05'), '2026-10-06 08:45:00', '2026-10-06', '2026-10-06 08:44:30', '08:35:00'),
                     pending={'reason': 'signal exit', 'at': '2026-10-05 16:00:35'}),
                dict(none, today='today', top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], eq_stale=False, recon=held_ok,
                     open_leg='ENGUQ', hero_today='\u25bc -$6.80 today', held=dict(held_eve, line='Held overnight \u00b7 its gap is set at the next open \u00b7 sells at the 09:30 '
                                                                 'open (its exit signal came while the market was closed)'))))
    out.append(('ENGU-Q held overnight, in the session the next day (gap -$5.30)', FRESH_NOW, held(base(), gap=-5.3),
                dict(none, today='today', top=('open', 'WEBULL 1 OPEN'), strip_has=['box 24 s'], eq_stale=False, recon=held_ok,
                     open_leg='ENGUQ', hero_today='\u25bc -$7.90 today', scrub=True, held={'line': 'Held overnight \u00b7 gap -$5.30 (prior close to the open), not in the daily stop',
                                             'note': 'ENGU-Q held overnight \u00b7 gap -$5.30, not in the daily stop', 'gap': 'gap -$5.30',
                                             'acct': 'held overnight, gap -$5.30', 'acct_sum': '1 held overnight',
                                             'stop_tip': 'A held overnight lot counts from today\u2019s open; its overnight gap (-$5.30) is not counted.'})))
    # the held trade sold today: today.held_carry_usd (what it had made by the prior close) is in today's closed P&L of record and is
    # left out of the today line, as it was while the lot was open -- the line does not jump by the earlier days' P&L at the sell
    closed_carry = base()
    closed_carry['today'] = dict(closed_carry['today'], held_carry_usd=5.3, overnight_gap_usd=-5.3)
    out.append(('ENGU-Q held overnight, its trade closed today', FRESH_NOW, closed_carry,
                dict(none, today='today', top=('flat', 'WEBULL FLAT'), strip_has=['box 24 s'], eq_stale=False,
                     hero_today='\u25bc -$12.10 today', scrub=True)))
    # DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115): ORB + NOISE bought today, seven DIP lots held overnight, ENGU-Q a retired tracker.
    # One BOOK row 'DIP #424' (Long 42 . 7 lots), held words grey (never an alarm), trade rows 'DIP #424 . RSI', a DIP chip, its rail beside the
    # daily stop (never inside it, never counted in it), the Shadow fold unchanged
    dip_ok = ('ok', 'OK \u2014 Webull holds long 42 \u00b7 legs sum to long 42')
    dip_ex = dict(none, today='today', top=('open', 'WEBULL 3 OPEN'), strip_has=['box 24 s'], strip_lacks=['BOX SILENT'], eq_stale=False,
                  recon=dip_ok, hero_today='\u25b2 +$8.96 today', open_leg='DIP', dip=dict(DIP_WANT))
    out.append(('DIP #424 live: ORB + NOISE open, 7 DIP lots held (System open, folds open)', FRESH_NOW, _dip_doc(base()),
                dict(dip_ex, system=True, folds=True, fold_open=['rails'], scrub=True, dip_chip=True,
                     dip=dict(DIP_WANT, shadow=True, rails_n=2, rail_cfg='7 lots, one per mechanism, up to 42 shares \u00b7 its own -$800.00 daily rail'))))
    out.append(('DIP #424 live (375x812, Strategies open)', FRESH_NOW, _dip_doc(base()),
                dict(dip_ex, vp='phone', fold_open=['list'], dip=dict(DIP_WANT, phone_row=True))))
    out.append(('DIP #424 live (375x812, MONO)', FRESH_NOW, _dip_doc(base()),
                dict(dip_ex, vp='phone', theme='mono', dip=dict(DIP_WANT, top_max=DIP_PHONE_TOP_MAX))))
    # after the close: only the DIP lots held (WEBULL 1 HELD); a rail hit on Thursday paused Friday's entries and has reset since; a box that
    # does not send the rail's own figure (the line names the limit alone)
    out.append(('DIP #424 live: the evening, only its lots held, an old rail hit reset', '2026-10-05 20:41:00',
                _dip_doc(move_to(base('2026-10-05'), '2026-10-05 20:35:00', '2026-10-05', '2026-10-05 15:59:30', '20:25:00'), evening=True,
                         rail={'tripped_on': '2026-10-01', 'blocks_until': '2026-10-02', 'loss_usd': -805.0}, rail_input=False),
                dict(none, today='today', top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], eq_stale=False, recon=dip_ok, open_leg='DIP',
                     dip=dict(DIP_WANT, acct_lines=1, acct_sum='1 held overnight', list_sum=('5 live', '1 held'), rail=DIP_RAIL_NOFIG,
                              stop='$6.80 of $400.00 daily stop used'))))
    # DIP's own rail hit on Friday: its entries are paused through Monday (the next session), nothing is sold, the $400 stop is untouched
    out.append(("DIP #424 live: its own rail hit Friday, entries paused through Monday", FRESH_NOW,
                _dip_doc(base(), rail={'tripped_on': '2026-10-02', 'blocks_until': '2026-10-05', 'loss_usd': -812.4}),
                dict(dip_ex, ordsum_has=['$23.80 of $400.00 daily stop used', 'DIP #424 paused through Mon 10-05'],
                     ordsum_lacks=['stopped for the day'], flags_lacks=['BREAKER TRIPPED'],
                     dip=dict(DIP_WANT, rail=('paused', 'DIP #424 rail hit Fri 10-02 (-$812.40): no new DIP #424 entries through Mon 10-05; '
                                                         'nothing is sold'), rail_col='warn',   # owner 10-31: a warning is drawn in the --warn token
                              row_rail='rail hit Fri 10-02: no new entries through Mon 10-05'))))
    # NEXT TRADE (item 53): the box's next_trade block (NEXT_FIXTURE, laid on by _next_doc) - each flat leg's next trade if it fires, under
    # its row (DIP #424's whenever the block has it), the rows a tap opens and the Rails TOTAL CAP row. The contract's own example is Tuesday
    # 2026-10-20 10:41: the base doc moved to that day (KEEL rebuilt on Monday's data), ORB and NOISE flat, DIP #424 holding 2 lots
    def tue_doc(updated='2026-10-20 10:40:50', as_of='2026-10-20 10:40:20', last_ok='10:40:20'):
        return move_to(base('2026-10-19'), updated, '2026-10-20', as_of, last_ok)

    def nt_set(d, *sets):
        # ('legs.NOISE.keel', 1.12), ... into the doc's next_trade block
        for path, v in sets:
            o, ks = d['next_trade'], path.split('.')
            for k in ks[:-1]:
                o = o[k]
            o[ks[-1]] = v
        return d
    tue_now, nw = '2026-10-20 10:41:14', NEXT_WANT
    nt_ex = dict(none, top=('open', 'WEBULL 1 OPEN'), strip_lacks=['BOX SILENT'])
    out.append(('next-tue: Tuesday 10:41, ORB and NOISE flat, every next-trade list open (Rails open)', tue_now,
                _next_doc(tue_doc(), 'tue', tue_now), dict(nt_ex, fold_open=['rails'], next_open=['NOISE', 'ORB', 'DIP'], next=nw['tue'])))
    # Friday 11:04 on the DIP #424 doc with NOISE flat (ORB long 10 and the 7 lots: 52 held): the cap trims NOISE's 45 to 33
    fri_dip = _dip_doc(move_to(base('2026-10-01'), '2026-10-02 11:04:26', '2026-10-02', '2026-10-02 11:03:00', '11:04:00'))
    out.append(('next-trim: the 85-share cap trims NOISE to 33 of 45 (Friday, DIP #424 doc)', '2026-10-02 11:04:50',
                _next_doc(fri_dip, 'trim', '2026-10-02 11:04:50'), dict(none, top=('open', 'WEBULL 2 OPEN'), next_open=['NOISE'], next=nw['trim'])))
    mdl = nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.NOISE.branch', 'shade'), ('legs.NOISE.model_on', True), ('legs.NOISE.trust', 0.31),
                 ('legs.NOISE.z', -0.42), ('legs.NOISE.keel', 1.12), ('legs.NOISE.size', 2.24), ('legs.NOISE.wanted', 22), ('legs.NOISE.sent', 22),
                 ('legs.NOISE.may_change', ['model']), ('legs.NOISE.lo_sh', 5), ('legs.NOISE.hi_sh', 45),
                 ('legs.NOISE.long.max_loss', 67.32), ('legs.NOISE.short.max_loss', 133.96))
    out.append(('next-model: the KEEL model on (MONO)', tue_now, mdl, dict(nt_ex, theme='mono', next_open=['NOISE'], next=nw['model'])))
    out.append(("next-dip-tight: Webull's room fits 2 DIP #424 lots, its own cap 3", FRESH_NOW, _next_doc(_dip_doc(base()), 'dip_tight', FRESH_NOW),
                dict(none, top=('open', 'WEBULL 3 OPEN'), next_open=['DIP'], next=nw['dip_tight'])))
    drl = nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('dip_rail.input', -812.4), ('dip_rail.used', 812.4), ('dip_rail.left', 0.0),
                 ('dip_rail.blocked', True), ('dip_rail.tripped_on', '2026-10-20'), ('dip_rail.until', '2026-10-21'),
                 ('legs.DIP.refused', 'dip_rail'), ('blocks', [{'code': 'dip_rail', 'scope': 'dip'}]))
    drl['rails']['dip_rail'] = {'tripped_on': '2026-10-20', 'blocks_until': '2026-10-21', 'loss_usd': -812.4}
    drl['today']['dip_rail_input'] = {'pnl': -812.4, 'realized': -812.4, 'fill_adj': 0.0, 'unrealized': 0.0}
    out.append(("next-dip-rail: DIP #424's own rail hit today, its lots paused through Wednesday", tue_now, drl,
                dict(nt_ex, next_open=['DIP'], next=nw['dip_rail'])))
    brk = nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('loss.input', -402.35), ('loss.used', 402.35), ('loss.left', 0.0), ('loss.tripped', True),
                 ('blocks', [{'code': 'breaker', 'scope': 'shared'}]))
    out.append(('next-breaker: the $400 daily stop hit (DIP #424 is not in it)', tue_now, brk, dict(nt_ex, next_open=['NOISE'], next=nw['breaker'])))
    # the kill switch on as the box sends it - a {code, scope} map in blocks - and no leg refused on its own: every line must still say so
    out.append(('next-kill: the kill switch on (map-form block, no per-leg refusal)', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('blocks', [{'code': 'kill', 'scope': 'all'}]), ('legs.NOISE.refused', None),
                       ('legs.ORB.refused', None), ('legs.DIP.refused', None)), dict(nt_ex, next=nw['kill'])))
    # Webull halted: the book lots still open, nothing reaches Webull, and each line that names a size says so
    out.append(('next-send-halted: Webull halted, so the lots open book-only', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('send_blocks', [{'code': 'halted', 'scope': 'all'}])),
                dict(nt_ex, next=nw['send_halted'])))
    out.append(('next-intrade: ORB, NOISE and every DIP #424 lot held', FRESH_NOW, _next_doc(_dip_doc(base()), 'intrade', FRESH_NOW),
                dict(none, top=('open', 'WEBULL 3 OPEN'), next=nw['intrade'])))
    out.append(('next-silent: the box silent 5 min', '2026-10-20 10:46:02', _next_doc(tue_doc(), 'tue', tue_now),
                dict(none, silent='BOX SILENT 5 min', top=('stale', 'WEBULL STALE 5 min'), next_open=['NOISE'], next=nw['silent'])))
    out.append(('next-old: a fresh doc, no new bar from the engine since 10:25', '2026-10-20 10:41:00',
                _next_doc(tue_doc('2026-10-20 10:40:36', '2026-10-20 10:40:06', '10:40:06'), 'tue', '2026-10-20 10:41:00', bar_close='2026-10-20 10:25:00'),
                dict(nt_ex, next=nw['old'])))
    out.append(('next-offsession: Tuesday 18:05, the next session', '2026-10-20 18:05:00',
                _next_doc(tue_doc('2026-10-20 18:04:36', '2026-10-20 15:59:30', '18:04:00'), 'tue', '2026-10-20 18:05:00', bar_close='2026-10-20 15:55:00'),
                dict(none, top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], next_open=['NOISE'], next=nw['offsession'])))
    out.append(('next-click: a tap opens the NOISE list, a redraw keeps it, a tap shuts it; then Enter and Space', tue_now,
                _next_doc(tue_doc(), 'tue', tue_now), dict(nt_ex, next_click=True, next=nw['click'])))
    # the box's orb_resting.mode is stop (the tue doc's is the default log_only): ORB's stop rests at Webull
    ors = _next_doc(tue_doc(), 'tue', tue_now)
    ors['orb_resting']['mode'] = 'stop'
    out.append(("next-orb-resting: ORB's stop rests at Webull (orb_resting.mode stop)", tue_now, ors, dict(nt_ex, next_open=['ORB'], next=nw['orb_rest'])))
    # orb_resting.mode stop_target: the stop and the target rest at Webull as one OCO order
    oco = _next_doc(tue_doc(), 'tue', tue_now)
    oco['orb_resting']['mode'] = 'stop_target'
    out.append(("next-orb-oco: ORB's stop and target rest at Webull (orb_resting.mode stop_target)", tue_now, oco,
                dict(nt_ex, next_open=['ORB'], next=nw['orb_rest_oco'])))
    # a short ORB day on a half-cent opening range: 1.835 x 2.5 = 4.5875 a share, the breakeven on a close 2.2938 down (the engine's words)
    out.append(('next-orb-short: a short ORB day on a half-cent opening range', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.ORB.dir', 'short'), ('legs.ORB.trigger', 720.11), ('legs.ORB.rng', 1.835),
                       ('legs.ORB.risk', 4.5875), ('legs.ORB.stop', 724.7), ('legs.ORB.target', 697.16), ('legs.ORB.max_loss', 45.88),
                       ('legs.ORB.exit', 'Stop 4.5875 a share from the entry close (2.5x the opening range), target 5x that; stop to the entry '
                                         'once a close is 2.2938 down. Out at the close.')),
                dict(nt_ex, next_open=['ORB'], next=nw['orb_short'])))
    # each leg's own send block: the book lot opens, Webull gets nothing (one_open_position_per_leg, max_shares_per_leg); DIP #424 untouched
    out.append(("next-send-leg: Webull still holds NOISE, ORB over Webull's per-strategy limit", tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.NOISE.send_block', 'broker_open'), ('legs.ORB.send_block', 'broker_per_leg')),
                dict(nt_ex, next=nw['send_leg'])))
    # Webull's own daily loss rail: ORB and NOISE only (send_shared) - DIP #424 is exempt there
    out.append(("next-broker-daily: Webull's own daily loss rail hit (ORB and NOISE book-only, DIP #424 not)", tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('send_blocks', [{'code': 'broker_daily', 'scope': 'send_shared'}])),
                dict(nt_ex, next=nw['broker_daily'])))
    out.append(('next-error: the engine preview failed for NOISE, ORB sits out a quiet day', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.NOISE.status', 'error'), ('legs.NOISE.why', 'ValueError: no bars'),
                       ('legs.ORB.status', 'day_blocked'), ('legs.ORB.why', 'low_range'), ('legs.ORB.sent', None)), dict(nt_ex, next=nw['error'])))
    # ORB before its range is set: the engine's range_pending leg (no direction, level or stop yet) and its exit words for that state
    out.append(('next-pending: the opening range not set yet', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.NOISE.status', 'warming'), ('legs.NOISE.why', 'history'),
                       ('legs.ORB.status', 'range_pending'), ('legs.ORB.decide_bar', '09:35'), ('legs.ORB.decide_close', '09:40'),
                       ('legs.ORB.dir', None), ('legs.ORB.trigger', None), ('legs.ORB.rng', None), ('legs.ORB.risk', None), ('legs.ORB.stop', None),
                       ('legs.ORB.target', None), ('legs.ORB.max_loss', None),
                       ('legs.ORB.exit', 'Stop 2.5x the opening range from the entry close, target 5x that; stop to the entry once a close '
                                         'is 0.5x that in its favour. Out at the close.')),
                dict(nt_ex, next_open=['ORB'], next=nw['pending'])))
    out.append(('next-capfull-halted: the cap full for NOISE, Webull halted', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('cap', {'cap': 85, 'held': 85, 'room': 0}), ('legs.NOISE.refused', 'cap_full'),
                       ('legs.NOISE.sent', None), ('send_blocks', [{'code': 'halted', 'scope': 'all'}])), dict(nt_ex, next=nw['capfull_halted'])))
    out.append(('next-late: NOISE past its last entry, ORB done for the day', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.NOISE.refused', 'late'), ('legs.NOISE.sent', None),
                       ('legs.ORB.status', 'traded_today'), ('legs.ORB.sent', None)), dict(nt_ex, next=nw['late'])))
    out.append(('next-paused: ORB paused on thin volume, NOISE skips the day', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('legs.ORB.status', 'paused'), ('legs.ORB.why', 'pace'),
                       ('legs.NOISE.status', 'day_blocked'), ('legs.NOISE.why', 'vol_skip')), dict(nt_ex, next=nw['paused'])))
    out.append(('next-overcap: Webull over the cap, NOISE off, ORB over its per-strategy limit, the DIP #424 cap tight', tue_now,
                nt_set(_next_doc(tue_doc(), 'tue', tue_now), ('cap', {'cap': 85, 'held': 90, 'room': -5}),
                       ('legs.NOISE.base', 0), ('legs.NOISE.wanted', 0), ('legs.NOISE.sent', None), ('legs.NOISE.refused', 'off'),
                       ('legs.ORB.sent', None), ('legs.ORB.refused', 'per_leg'),
                       ('legs.DIP.slots_free', 3), ('legs.DIP.held_lots', 4), ('legs.DIP.held_sh', 24), ('legs.DIP.book_fit', 2), ('legs.DIP.webull_fit', 0)),
                dict(nt_ex, fold_open=['rails'], next_open=['NOISE'], next=nw['overcap'])))

    # in the session on Monday's last estimate (bar 15:55-16:00): the engine has written nothing today. The executor still publishes that
    # sidecar's legs - NOISE past its last entry, ORB done - with today as their next session
    def nt_yday(d):
        return nt_set(d, ('src.next_session', '2026-10-20'), ('legs.NOISE.next_session.date', '2026-10-20'), ('legs.NOISE.status', 'no_more_today'),
                      ('legs.NOISE.sent', None), ('legs.NOISE.refused', 'late'), ('legs.ORB.status', 'traded_today'), ('legs.ORB.sent', None))
    out.append(('next-engine-down: 10:41, no bar from the engine today and the feed stale', tue_now,
                nt_set(nt_yday(_next_doc(tue_doc(), 'tue', tue_now, bar_close='2026-10-19 16:00:00')),
                       ('blocks', [{'code': 'feed', 'scope': 'all'}]), ('legs.DIP.refused', 'feed')), dict(nt_ex, next=nw['engine_down'])))
    out.append(('next-noday: 10:41, no bar from the engine today (the feed fine)', tue_now,
                nt_yday(_next_doc(tue_doc(), 'tue', tue_now, bar_close='2026-10-19 16:00:00')), dict(nt_ex, next_open=['NOISE'], next=nw['noday'])))
    out.append(("next-early: 09:32, Monday's estimate, today's first bar not due yet", '2026-10-20 09:32:00',
                nt_yday(_next_doc(tue_doc('2026-10-20 09:31:50', '2026-10-20 09:31:20', '09:31:20'), 'tue', '2026-10-20 09:32:00',
                                  bar_close='2026-10-19 16:00:00')), dict(nt_ex, next=nw['early'])))
    out.append(('next-kill-evening: Tuesday 18:05, the kill switch on', '2026-10-20 18:05:00',
                nt_set(_next_doc(tue_doc('2026-10-20 18:04:36', '2026-10-20 15:59:30', '18:04:00'), 'tue', '2026-10-20 18:05:00',
                                 bar_close='2026-10-20 15:55:00'),
                       ('blocks', [{'code': 'closed', 'scope': 'all'}, {'code': 'kill', 'scope': 'all'}]), ('legs.NOISE.refused', 'closed'),
                       ('legs.ORB.refused', 'closed'), ('legs.DIP.refused', 'kill')),
                dict(none, top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], next=nw['kill_evening'])))
    # Wednesday 11-25 18:05: Thursday is Thanksgiving, Friday 11-27 a 13:00 half day
    out.append(('next-orb-halfday: Wednesday 11-25 18:05, the next session a half day', '2026-11-25 18:05:00',
                nt_set(_next_doc(move_to(base('2026-11-24'), '2026-11-25 18:04:36', '2026-11-25', '2026-11-25 15:59:30', '18:04:00'), 'tue',
                                 '2026-11-25 18:05:00', bar_close='2026-11-25 15:55:00'),
                       ('src.next_session', '2026-11-27'), ('legs.NOISE.next_session.date', '2026-11-27')),
                dict(none, top=('held', 'WEBULL 1 HELD'), strip_lacks=['BOX SILENT'], next=nw['orb_halfday'])))
    for vp in ('phone', 'phone390'):
        out.append(('next-%s-mono: %s, MONO, Strategies open' % (vp, '375x812' if vp == 'phone' else '390x844'), tue_now, _next_doc(tue_doc(), 'tue', tue_now),
                    dict(nt_ex, vp=vp, theme='mono', fold_open=['list'], next_open=['NOISE'], next=nw['phone'])))
    # three key variants again in MONO at 390x844
    for nm, now, doc, ex in [o for o in out if o[0] in ("Saturday noon, Friday's doc",
                                                        "the page's own read failed, Friday's doc on Monday 08:50",
                                                        'an open position, box silent 5 min')]:
        out.append((nm + ' (MONO, 390x844)', now, doc, dict(ex, vp='phone390', theme='mono')))
    return out


# Builds this gate must catch, made from the CURRENT index.html by one string replacement each.
# LEDGER step 12: the board's body is ledgerFrameHtml({id:'qb', top, side, rest}); qbTop holds the top block's sections and LEDGER_TOP_ORDER picks their
# order (hero, status, pills, chart, stats, more, cal; this board's pills ride in its chart section, its More stats in its stats section)
_CRLF = '\r\n'
_QBTOP1 = "        const qbTop={hero:'<div class=\"qbx-hero\">'+qbHeroHtml+'</div>',status:qbStatusSec,pills:'',chart:'<div class=\"qbx-chart\">'+equityHtml+'</div>',"
_QBTOP2 = "          stats:'<div class=\"qbx-stats qbx-lgstats\">'+qbLgStatsHtml+'</div>',more:'',cal:'<div class=\"qbx-activity\">'+qbCalHtml+'</div><div class=\"qbx-stats qbx-lgmore\">'+qbLgMoreHtml+'</div>'};"
_FR_BODY = "body=ledgerFrameHtml({id:'qb',cls:'qb-shell qbx-lg6 lg-paper',"
_FR_TOP = "top:LEDGER_PAPER_TOP_ORDER.map(k=>qbTop[k]||'').join(''),side:qbSideNew,"
_FR_HIST = "            rest:'<div class=\"qbx-history qbx-section\"><div class=\"qb-section-hd\">History</div>'+qbTradesCard+'</div>'"
_FR_OWN = "              +'<div class=\"qbx-own\">'+qbOwnSecs+'</div>'})"
# the chart section: the pills, the chart box, then the shared chart foot (the caption and the key)
_EQA = "            equityHtml='<div class=\"qb-chart-wrap\">'"
_EQB = "              +'<div class=\"qbx-lgchart\" id=\"qb-lg-chart\"></div>'"
_EQC = "              +qbChartRow(true,'<span class=\"qbx-chart-cap'+((qbRange&&qbRange!=='ALL')?'':' qbx-cap-all')+'\">'+qbRangeCap+'</span>'+qbCapHelp(qbKeyWords))+'</div>';"
# the strategy list's Filters row (passed to ledgerListHtml as o.filters)
# MANAGER #87 d mutants: the box's shadow_trades block mapped into trades_all-shaped rows (the leg key as %s), the way a careless merge
# would do it, so a mutant can push the block's closed trades into something that counts
_SH_AS_ROWS = ("((QE.shadow_trades||{}).trades||[]).filter(x=>x.exit_time).map(x=>({leg:%s,trade_id:x.trade_id,side:x.side,"
               "entry_ts:String(x.entry_time).slice(0,19).replace('T',' '),exit_ts:String(x.exit_time).slice(0,19).replace('T',' '),"
               "entry_px:x.entry_px,exit_px:x.exit_px,shares:x.shares,pnl_record:x.pnl_usd}))")
_QB_FILT = (_CRLF + "            filters:ledgerFiltersHtml({id:'qb',none:'This list has no filters: every strategy counts. '+(gRet?'Retired and Shadow are the folds':'Shadow is the fold')+' below.'})});")

MUTANTS = [
    # owner 12-28 (board 406): the names, the calendar dots and the one total
    ('calc-on-the-real-row',
     "if(g.key==='retired')r._real=1;",
     '',
     "the retired strategy with real trades is named 'calc' instead of its calculated copy (page fault of 2026-12-28)"),
    ('calc-word-missing',
     "r.name+=' <span data-lgcalcname=",
     "if(0)r.name+=' <span data-lgcalcname=",
     'the calculated copy reads the same as the row with the real trades'),
    ('calendar-dot-missing',
     ".lg-cal-day.cav::after{content:''",
     '.lg-cal-day.cav::after{content:none',
     'a day with a data caveat has no dot on the calendar'),
    ('list-total-back',
     'moreSet:qbLegOpenSet});}',
     'count:ledgerSigned(qbRangePnl),moreSet:qbLegOpenSet});}',
     'a second total stands in the list header again'),
    ('chart-not-drawn',
     "if(window._qbLgChart){const lgw=content.querySelector('#qb-lg-chart');if(lgw)ledgerChartRender(lgw,window._qbLgChart);}",
     '',
     'the shared chart is never drawn into its box (no error thrown)'),
    ('bare-leg-on-rows',
     "return '<span class=\"qb-trade-leg\" title=\"the strategy (family and run number) that took this trade\">'",
     "return '<span class=\"qb-trade-leg\">'+naS(t&&t.leg)+'</span>';const _bare='<span>'",
     "trade rows name the box's bare leg key again ('ENGUQ')"),
    ('caveat-days-lost',
     "bands.push({i:i,title:tip+'. These trades still count.'});",
     '',
     'the data-caveat days are no longer hatched on the chart'),
    ('scrub-leaves-hero',
     "h.big.innerHTML=_hmMoney(qbBase+p.v)+'<span class=\"lg-suffix qbx-hero-qual\">'+(p.v!==pc.v||atNow?LEDGER_NET_EQUITY_WORD:'cash')+'</span>';",
     '',
     'a chart scrub no longer writes the big number'),
    ('phone-overflow',
     '<div class="qbx-lgchart" id="qb-lg-chart"></div>',
     '<div class="qbx-lgchart" id="qb-lg-chart" style="min-width:640px"></div>',
     'the chart is wider than a phone and the page scrolls sideways'),
    ('wrong-run',
     "if(dg)return '#'+dg[1];",
     "if(dg)return '#999';",
     'trade rows name a run that did not take the trade (the run lookup broke)'),
    ('lines-same-dash',
     "function _lgDashOf(l,o){return (_lgMono()&&l.dashMono)?l.dashMono:(o.lineDash||_lgDash(l,o.lines));}",
     "function _lgDashOf(l,o){return (o.lineDash||_lgDash(l,o.lines));}",
     'under MONO the three faint lines share one dash, so they cannot be told apart'),
    ('lines-not-uniform-dark',
     "return {name:nm,color:color,on:!lgOff[key],dash:'2 3',dashMono:QB_LEG_DASH[key]||'2 3',",
     "return {name:nm,color:color,on:!lgOff[key],dash:QB_LEG_DASH[key]||'2 3',dashMono:QB_LEG_DASH[key]||'2 3',",
     'on dark the strategy lines carry different patterns again (owner 10-31: the same dotted line in each colour)'),
    ('equity-line-closed-only',
     "window._qbLgChart={id:'qbwb',legendInto:'#qb-lg-legend',pts:cpts,",
     "window._qbLgChart={id:'qbwb',legendInto:'#qb-lg-legend',pts:pts,",
     'the solid line is the closed trades again, not account equity (closed + open), so it no longer ends at the big number'),
    # freshness (sweep 2026-10-05)
    ('silent-chip-never-shown',
     "        if(QF.stale&&!qbNoRead)out.push(qbFreshChip(",
     "        if(false)out.push(qbFreshChip(",
     'a silent box never gets its BOX SILENT chip'),
    ('fetch-clock-age',
     "  const t=qbEtWallMs(QE.updated_at,nowMs);",
     "  const t=window._qqqExecFetchedAt||qbNowMs();",
     "the doc's age is measured from when the page fetched it, not when the box wrote it (finding 8)"),
    ('evening-false-alarm',
     "    r.stale=nowMs>=lc+900e3?t<lc:t<lc-90e3;",
     "    r.stale=r.ageS>90;",
     'a quiet evening doc reads silent again (the fixed 90 s rule, finding 20)'),
    ('old-day-reads-today',
     "  r.isToday=r.docDay===r.todayNY;",
     "  r.isToday=true;",
     "an earlier trading day's figures are labelled today again (finding 9)"),
    ('keel-age-ignored',
     "    const behind=qbSessionsAfter(th,r.lastSession);",
     "    const behind=0;",
     'a KEEL model 4 sessions old reads current (finding 21)'),
    ('top-chip-gone',
     "${typeof qbTopChipHtml==='function'?qbTopChipHtml():''}",
     "",
     'the top bar has no WEBULL chip (finding 23)'),
    # review fixes (second pass)
    ('open-grace-hides-frozen-doc',
     "    r.stale=(nowMs-(okAtOpen?Math.max(t,openMs):t))/1000>90;",
     "    r.stale=(nowMs-Math.max(t,openMs))/1000>90;",
     "for 90 s after the open a doc frozen since Friday reads fresh again"),
    ('no-grace-after-open',
     "    r.stale=(nowMs-(okAtOpen?Math.max(t,openMs):t))/1000>90;",
     "    r.stale=(nowMs-t)/1000>90;",
     "a healthy pre-open doc reads silent in the first 90 s after the open"),
    ('orders-summary-pill-not-silent',
     "            if(QF.stale){pillTxt=qbSilentWord;pillCol=qbNoRead?'var(--warn)':'var(--attn-red)';filled=true;}",
     "",
     "the sidebar Orders pill keeps PAPER while the box is silent (finding 8)"),
    ('orders-card-not-silent',
     "if(QF.stale){sentence=(qbNoRead?",
     "if(false){sentence=(qbNoRead?",
     "the full Orders card keeps PAPER / 'Sending orders' while the box is silent (finding 8)"),
    ('past-day-not-dimmed',
     "const qbDimCss=QF.isToday?'':'opacity:.55;';",
     "const qbDimCss='';",
     "figures from an earlier trading day are no longer dimmed (finding 9)"),
    ('keel-sentence-never-behind',
     "(kf.stale?(', so it is <b>'",
     "(false?(', so it is <b>'",
     "the KEEL line never says how many sessions behind it is (finding 21)"),
    ('account-change-undated',
     "const chgDay=(",
     "const chgDay=null,chgDayWas=(",
     "the Account change reads as today's on an earlier day's doc (finding 24)"),
    ('reconcile-reads-current',
     ":(QF.stale\r\n",
     ":(false\r\n",
     "the Account reconcile line stays OK-green on a silent box"),
    ('cant-read-blames-box',
     "else if(Fnow.stale&&cantRead){",
     "else if(false){",
     "a page whose own read failed tells the owner the box is silent"),
    ('pause-chip-never-shown',
     "if(QF.pubGap)out.push(qbFreshChip(",
     "if(false)out.push(qbFreshChip(",
     "a gap in the box's saves is never shown (finding 22)"),
    # review fixes (third pass)
    ('top-chip-board-only',
     "${typeof qbTopChipHtml==='function'?qbTopChipHtml():''}",
     "${(typeof qbTopChipHtml==='function'&&activeTab==='augur'&&augurSub==='qqqpaper')?qbTopChipHtml():''}",
     'the top bar WEBULL chip is drawn only on the WEBULL PAPER board (finding 23)'),
    ('listener-always-on',
     "return !!(db&&auth&&auth.currentUser&&activeTab==='augur'&&augurSub==='qqqpaper'&&document.visibilityState==='visible');",
     "return !!(db&&auth&&auth.currentUser&&document.visibilityState==='visible');",
     'the full-doc listener runs on every tab (about 0.7 GB a day per visible device against the 10 GiB a month cap)'),
    ('fail-memory-ignored',
     "  if(PM&&PM.riseMs!=null&&PM.day===r.docDate&&nowMs-PM.riseMs<=600e3&&PM.riseMs-nowMs<=60e3)r.pubFailing=true;",
     "",
     "saves that keep failing after the box's one 10-minute event go unreported (finding 22)"),
    ('keel-missed-reads-up-to-date',
     "(kf.rebuild==='missed'?', so it is",
     "(false?', so it is",
     "KEEL one session behind after a missed rebuild says 'up to date' (finding 21)"),
    ('stall-last-session-as-today',
     "  const gapToday=r.isToday&&dp.date===np.date&&qbIsSessionDay(dp.date)&&dp.mins>=565;",
     "  const gapToday=r.isToday;",
     "before the open the last session's longest pause reads 'BOX STALLED ... TODAY' (finding 22)"),
    ('box-flags-not-greyed',
     "const qbChipG=(txt,col)=>qbChip(txt,QF.stale?'var(--text4)':col);",
     "const qbChipG=(txt,col)=>qbChip(txt,col);",
     "the box's own flags (NOT READY, BREAKER, FEED STALE) stay red / amber on a silent box (finding 8)"),
    ('system-tick-fixed-90s',
     "const tickStale=QF.ok&&QF.stale;",
     "const tickStale=QF.ok&&QF.ageS>90;",
     'System LAST TICK goes back to the fixed 90 s rule and calls a quiet evening STALE (finding 20)'),
    # review fixes (fourth pass)
    ('fail-memory-not-in-a-row',
     "if(rise>0&&inARow){",
     "if(rise>0){",
     'a page back hours later reads every failed save since as UPDATES FAILING (false alarm)'),
    ('cached-copy-counts',
     "    if(!QE||fromCache)return;",
     "    if(!QE)return;",
     "the browser's cached first copy becomes the starting count for UPDATES FAILING"),
    ('no-cadence-fallback',
     "const cadEff=(isFinite(cad)&&cad>0)?cad:600;",
     "const cadEff=(isFinite(cad)&&cad>0)?cad:1e9;",
     'a doc without its promised cadence, frozen after the close, reads fresh until the next open'),
    ('pause-length-across-days',
     "'UPDATES PAUSED'+(QF.pubGapDayUnknown?'':(' '+qbAgoText(QF.pubGap)))",
     "'UPDATES PAUSED'+(' '+qbAgoText(QF.pubGap))",
     "a pause from an earlier day shows a length the box cannot know ('16 h' after a 40 h wedge)"),
    ('board-blames-box-on-read-failure',
     "const qbNoRead=QF.ok&&QF.stale&&qbCantRead();",
     "const qbNoRead=false;",
     "the hero and strip say BOX SILENT when it is this page that cannot read"),
    ('new-year-saturday-holiday',
     "return w===6?((m===1&&d===1)?null:qbAddDays(s,-1))",
     "return w===6?(qbAddDays(s,-1))",
     'Friday Dec 31 before a Saturday New Year is treated as a holiday (NYSE is open)'),
    ('holidays-ignored',
     "if(w===0||w===6)return false;return !_qbHolidays(+s.slice(0,4))[s];}",
     "if(w===0||w===6)return false;return true;}",
     'market holidays read as sessions (Thanksgiving noon would call a quiet box silent)'),
    ('top-chip-hidden',
     "'<span id=\"qb-top-chip\" style=\"display:inline-flex;",
     "'<span id=\"qb-top-chip\" style=\"display:none;",
     'the top bar WEBULL chip is in the page but not drawn'),
    ('fresh-timer-removed',
     "window._qbFreshTimer=setInterval(qbFreshTick,30000);",
     "",
     'nothing re-judges the doc while the box is silent, so a page left open never turns stale (finding 8)'),
    ('top-chip-refresh-noop',
     "function qbTopChipRefresh(){try{const el=",
     "function qbTopChipRefresh(){return;try{const el=",
     'the top bar chip is never redrawn in place (a read landing away from the board is not shown)'),
    ('tick-no-board-redraw',
     "!==window._qbFreshDrawnKey)_qqqExecLiveRender();",
     "!==window._qbFreshDrawnKey){}",
     'the board is not redrawn when the box goes quiet with the page open (finding 8)'),
    ('top-chip-judged-now-off-board',
     "const F=live?Fnow:qbFreshness(QE,chk?Math.min(chk,nowMs):nowMs);",
     "const F=Fnow;",
     'away from the board the chip calls a copy it has not re-checked STALE (it claims more than it knows)'),
    ('leg-pill-not-greyed',
     "const badgeColor=QF.stale?'var(--text4)':(",
     "const badgeColor=false?'var(--text4)':(",
     "the strategy rows' position pills stay in colour on a silent box (finding 8)"),
    ('top-chip-always-flat',
     "txt=(nOpen>0?('WEBULL '+nOpen+(allHeld?' HELD':' OPEN')):'WEBULL FLAT')+chkTxt",
     "txt='WEBULL FLAT'+chkTxt",
     "the top bar chip says FLAT with a position open"),
    # review fixes (fifth pass)
    ('pause-judged-by-new-cadence',
     "const cadOk=Math.max(Number(QE.lease&&QE.lease.renew_every_sec)||0,qbBoxRuleS(okMs));",
     "const cadOk=qbCadenceS(QE,okMs);",
     "the 09:25 switch to the faster cadence flashes UPDATES PAUSED on any day with a failed save"),
    ('fallback-hour-read-early',
     "if(typeof refMs==='number'&&isFinite(refMs)&&refMs-t>1800e3){",
     "if(false){",
     "a doc written in the repeated 01:00 hour in November reads an hour old (BOX SILENT for about 70 min)"),
    ('offline-blames-box',
     "try{if(typeof navigator!=='undefined'&&navigator.onLine===false)return true;}catch(e){}",
     "",
     "a viewer whose own network dropped is told the box is silent"),
    ('check-day-left-out',
     "chkOld=!!chkP&&chkP.date!==qbNyParts(nowMs).date;",
     "chkOld=false;",
     "a HOME tab left open overnight shows yesterday's check as 'checked 19:56', which reads as today"),
    ('chip-for-no-box',
     "if(!QE&&window._qqqExecMissing)return empty;",
     "",
     "an account with no Webull box gets a 'WEBULL ?' chip on every tab"),
    ('sub-strip-not-repinned',
     # anchored with qbTopChipRefresh's own closing line: _tbSwap (2026-10-09) repeats the re-pin statement
     "if(tb&&sb&&sb.style.position==='sticky')sb.style.top=tb.offsetHeight+'px';" + _CRLF + "}catch(e){}}",
     _CRLF + "}catch(e){}}",
     "on a phone the chip wraps the top bar after a read and the sticky sub-tab strip slides under it"),
    ('noread-pill-red',
     "if(QF.stale){pillTxt=qbSilentWord;pillCol=qbNoRead?'var(--warn)':'var(--attn-red)';filled=true;}",
     "if(QF.stale){pillTxt=qbSilentWord;pillCol='var(--attn-red)';filled=true;}",
     "the Orders pill says NO STATUS in BOX SILENT's red when it is this page that cannot read"),
    ('noread-card-pill-red',
     "That may no longer be true.';pillTxt=qbSilentWord;pillCol=qbNoRead?'var(--warn)':'var(--attn-red)';",
     "That may no longer be true.';pillTxt=qbSilentWord;pillCol='var(--attn-red)';",
     "the System Orders card says NO STATUS in BOX SILENT's red when it is this page that cannot read"),
    ('account-stale-blames-box',
     "const eqStaleWhy=qbNoRead?(",
     "const eqStaleWhy=false?(",
     "the Account STALE flag says the box is silent when it is this page that cannot read"),
    ('blocked-never-shown',
     "else if((mode==='PAPER'||mode==='LIVE')&&BR.lease_ok_to_send===false){st='blocked'",
     "else if(false){st='blocked'",
     'a blocked book reads FLAT in the top bar'),
    # review fixes (sixth pass)
    ('one-event-alarms',
     "r.pubFails>=2&&nowMs-lastFail",
     "nowMs-lastFail",
     "one failed save (the box logs publish_down on the first one) shows UPDATES FAILING for 10 min"),
    ('one-rise-alarms',
     ">=2)m.riseMs=t;",
     ">=1)m.riseMs=t;",
     "a failed-save count going up by 1 between two saves shows UPDATES FAILING"),
    ('keel-counts-open-session',
     "    const done=qbSessionsAfter(th,r.lastDone);",
     "    const done=behind;",
     "KEEL's age counts the session under way ('2 sessions old' on Monday morning when only Friday's rebuild was missed)"),
    ('keel-missed-no-chip',
     "warn:behind>1||rebuild==='missed',",
     "warn:behind>1,",
     "a rebuild missed on Friday evening raises no KEEL chip until Monday"),
    ('cached-snapshot-reads',
     "if(!fc){window._qqqExecFetchedAt=Date.now();window._qqqExecTriedAt=Date.now();",
     "if(true){window._qqqExecFetchedAt=Date.now();window._qqqExecTriedAt=Date.now();",
     "a cached listener snapshot after a read error clears THIS PAGE CANNOT READ, so the page blames the box"),
    ('vis-read-30s-everywhere',
     "(onBoard?30000:300000)",
     "30000",
     "every tab reads the whole doc each time the page is shown again, up to twice a minute"),
    ('live-line-says-now',
     "(QF.stale?liveLastSeen:(' · now '",
     "(false?liveLastSeen:(' · now '",
     "an open position on a silent box still says 'now' with a price the page does not have"),
    ('open-pnl-not-greyed',
     "<b data-qbopenpnl=\"'+key+'\" style=\"color:'+(QF.stale?",
     "<b data-qbopenpnl=\"'+key+'\" style=\"color:'+(false?",
     "the Open figure of a position on a silent box stays green / red"),
    ('unreal-not-greyed',
     "data-qbunreal=\"'+key+'\" style=\"font-size:14px;font-weight:600;color:'+(p?(QF.stale?",
     "data-qbunreal=\"'+key+'\" style=\"font-size:14px;font-weight:600;color:'+(p?(false?",
     "the UNREALIZED figure of a position on a silent box stays green / red"),
    # LEDGER step 6 (shared stats strip + More stats)
    ('stats-ignore-range',
     "const qbStatRows=qbRangeTrades.map(",
     "const qbStatRows=trades.map(",
     "the stat tiles count every trade whatever range is chosen"),
    ('zero-is-a-loss',
     "}else if(v<0){losses++;gl-=v;",
     "}else if(v<=0){losses++;gl-=v;",
     "a $0 trade counts as a loss in the win rate (TRADING-LOG mistake item 5)"),
    ('stats-book-pnl',
     "{pnl:qePnlOf,day:qeTradeDate,sorted:true}",
     "{pnl:t=>+t.pnl||0,day:qeTradeDate,sorted:true}",
     "the tiles add up the book's own pnl instead of the P&L of record"),
    ('more-stats-not-wired',
     "content.querySelectorAll('[data-lgmore=\"qb\"]').forEach(",
     "content.querySelectorAll('[data-lgmore=\"qb-off\"]').forEach(",
     "the More stats fold never opens"),
    # LEDGER step 6 review fixes
    ('more-stats-not-remembered',
     "const qbMoreOpen=(()=>{let o=window._qbMoreStatsOpen!=null?!!window._qbMoreStatsOpen:!!(APREF.qqqMoreStatsOpen!=null&&+APREF.qqqMoreStatsOpen);try{const sv=localStorage.getItem('el_qb_morestats_open');if(sv!=null)o=sv==='1';}catch(e){}return o;})();",
     "const qbMoreOpen=!!window._qbMoreStatsOpen;",
     "an open More stats fold is closed again after a reload"),
    ('account-gone-on-empty-range',
     "+(own.length?'<div class=\"lg-ms-own-empty\">'",
     "+(false?'<div class=\"lg-ms-own-empty\">'",
     "with no trade closed in the range (TODAY before the first exit) More stats loses equity, open exposure and the loss limit"),
    ('book-figure-counts-book-only',
     "if(t.book_only)bo++;else{broker+=v;const a=qeFinRec(t.pnl),r=qeFinRec(t.real_pnl);book+=a!==null?a:(r!==null?r:0);}",
     "const a=qeFinRec(t.pnl),r=qeFinRec(t.real_pnl);book+=a!==null?a:(r!==null?r:0);if(t.book_only)bo++;else{broker+=v;}",
     "Book figure adds up the book-only trades that Broker made leaves out, so the two rows are not like for like"),
    ('shadow-on-board',
     "const trades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t));",
     "const trades=(QE.trades_all||[]).filter(t=>true);",
     "a shadow row enters the hero, the chart, the stat tiles, More stats and the trade list"),
    ('pf-line-swapped',
     "(sh?(ledgerShortMoney(s.grossWin).slice(1)+' / '+ledgerShortMoney(s.grossLoss).slice(1))",
     "(sh?(ledgerShortMoney(s.grossLoss).slice(1)+' / '+ledgerShortMoney(s.grossWin).slice(1))",
     "the PROFIT FACTOR line swaps what was won and what was lost"),
    ('best-trade-is-worst',
     "best=Math.max.apply(null,pv)",
     "best=Math.min.apply(null,pv)",
     "More stats' best trade shows the worst one"),
    # LEDGER step 6 review fixes, round 2
    ('stats-strip-hidden',
     ".qbx-lgstats{padding:8px 0 0}.qbx-lgmore{padding:0}",
     ".qbx-lgstats{padding:8px 0 0;display:none}.qbx-lgmore{padding:0}",
     "the stat strip and the More stats fold are on the page but cannot be seen"),
    ('stats-below-history',
     _FR_TOP + _CRLF + _FR_HIST,
     _FR_TOP.replace('.map(', ".filter(k=>k!=='stats').map(") + _CRLF + _FR_HIST + '+qbTop.stats',
     "the stat strip is drawn under the History section (on a phone, under the whole trade list)"),
    ('stats-reverse-order',
     ".sort((a,b)=>qbTsOf(a)<qbTsOf(b)?-1:(qbTsOf(a)>qbTsOf(b)?1:0));",
     ".sort((a,b)=>qbTsOf(a)<qbTsOf(b)?1:(qbTsOf(a)>qbTsOf(b)?-1:0));",
     "the stats walk the trades newest first, so the current streak is the oldest one"),
    ('more-stats-change-undated',
     "acct.push(['Account change '+(chgDay?('on '+chgDay):'today'),",
     "acct.push(['Account change '+(false?('on '+chgDay):'today'),",
     "More stats calls an earlier day's account change 'today'"),
    ('hold-missing',
     "Object.assign({},t,{durationMins:qbHoldMins(t)})",
     "Object.assign({},t,{durationMins:null})",
     "More stats' Average hold reads '--' with every trade's times in the doc"),
    ('mono-hue-in-fold',
     ".qbx-lgstats{padding:8px 0 0}.qbx-lgmore{padding:0}",
     ".qbx-lgstats{padding:8px 0 0}.qbx-lgmore{padding:0}\r\n[data-theme=mono] .qbx-lgmore .lg-ms-row .v.lg-up{color:#e33}",
     "a More stats value is drawn in a colour under MONO (MONO has no hue)"),
    ('empty-fold-no-gap',
     '.lg-ms-own-empty{margin-top:18px}',
     '.lg-ms-own-empty{margin-top:0}',
     "with no trade in the range, 'No trades in this range.' runs into the ACCOUNT heading"),
    # LEDGER steps 7 + 10 (shared calendar and strategy list on the board)
    ('calendar-wrong-total',
     "const qbCalDays=ledgerCalDays(qbRangeTrades,{pnl:qePnlOf,day:qeTradeDate});",
     "const qbCalDays=ledgerCalDays(qbRangeTrades,{pnl:t=>+t.pnl||0,day:qeTradeDate});",
     "the calendar adds up the book's own pnl instead of the P&L of record, so a month's total is not the sum of its trades"),
    ('calendar-ignores-range',
     "const qbCalDays=ledgerCalDays(qbRangeTrades,{pnl:qePnlOf,day:qeTradeDate});",
     "const qbCalDays=ledgerCalDays(trades,{pnl:qePnlOf,day:qeTradeDate});",
     'the calendar counts every trade whatever range is chosen'),
    ('shadow-in-calendar',
     "const qbCalDays=ledgerCalDays(qbRangeTrades,{pnl:qePnlOf,day:qeTradeDate});",
     "const qbCalDays=ledgerCalDays(qbRangeTrades.concat(qbShadowRange),{pnl:qePnlOf,day:qeTradeDate});",
     "a shadow leg's trades are added into the calendar's days and month total"),
    ('caveat-not-hatched',
     "days:qbCalDays,caveats:qbCalCav,open:qbCalOpen,",
     "days:qbCalDays,caveats:{},open:qbCalOpen,",
     'the data-caveat days are no longer hatched amber with the dot on the calendar'),
    # owner 11-21: amber = cause open, blue = cause fixed (docs/caveat_fixes.json)
    ('caveat-fix-ignored',
     "+(why?(cfx[ds]?' cav fix':' cav'):'')",
     "+(why?' cav':'')",
     'a caveat day whose cause is fixed is no longer drawn blue on the calendar'),
    ('caveat-fix-everything',
     "if(!open)fixed[d]=1;",
     "fixed[d]=1;",
     'a caveat day with an open cause is drawn blue (fixed)'),
    ('caveat-feed-days-lost',
     "if(fd&&fd.valid===false&&(!cut||d>=cut))why.push(",
     "if(false&&fd&&fd.valid===false&&(!cut||d>=cut))why.push(",
     'a day whose feed was flagged invalid is no longer hatched on the calendar'),
    ('day-tap-noop',
     "const t=el||document.getElementById('qe-trades-section');",
     "const t=null;",
     'a tap on a calendar day no longer scrolls the trade list'),
    ('cal-month-not-remembered',
     "try{localStorage.setItem('el_qb_cal_month',mo);}catch(e){}",
     "",
     'the month a viewer stepped to is forgotten on a reload'),
    ('cal-open-not-remembered',
     "try{localStorage.setItem('el_qb_cal_open2',o?'0':'1');}catch(e){}",
     "",
     'the calendar fold opens again after a reload whatever the viewer chose'),
    ('cal-open-on-a-phone',
     "const qbCalOpen=(()=>{let o=window._qbCalOpen!=null?!!window._qbCalOpen:(window.innerWidth||1200)>600;",
     "const qbCalOpen=(()=>{let o=window._qbCalOpen!=null?!!window._qbCalOpen:true;",
     'the calendar is open by default on a phone and pushes the rest of the page down'),
    ('cal-arrows-never-disabled',
     "const i=ms.indexOf(mo),atFirst=i<=0,atLast=i<0||i>=ms.length-1;",
     "const i=ms.indexOf(mo),atFirst=false,atLast=false;",
     'the calendar month arrows stay live past the first and last month with trades'),
    ('list-group-order',
     "ledgerListHtml([gBook,gShadow],",
     "ledgerListHtml([gShadow,gBook],",
     'the strategy list draws the shadow / retired fold above BOOK'),
    ('shadow-group-missing',
     "ledgerListHtml([gBook,gShadow],",
     "ledgerListHtml([gBook],",
     'the strategy list has no shadow / retired fold'),
    ('shadow-in-list-total',
     "const fg=qbRangeFigs(qbRangeTrades.filter(t=>qbFamOf(t.leg)===key));",
     "const fg=qbRangeFigs(qbRangeTrades.concat(qbShadowRange).filter(t=>qbFamOf(t.leg)===key));",
     "a shadow leg's money is added into a BOOK row (and so into the list's total)"),
    ('row-without-run-number',
     "row:{key:key,name:label+' '+qeLegShortTag(key,runNo),",
     "row:{key:key,name:label,",
     'a strategy list row names its family but not its run number'),
    # LEDGER step 11 replaced step 10's phone order (the list and Account under the trade list, the status line after it): these three are its
    # opposites on the new page. The list is a one-line fold ABOVE the trade list, the own sections come after it, the status line is near the top
    # (step 12: directly under the hero). Re-anchored on step 12's frame call (the side html moves into the rest, the rest's two parts swap).
    ('list-below-trades-on-phone',
     _FR_TOP + _CRLF + _FR_HIST,
     _FR_TOP.replace('side:qbSideNew,', "side:'',") + _CRLF + _FR_HIST + '+qbSideNew',
     'the strategy list sits under the trade list (step 11 puts it above, on a phone a one-line fold)'),
    ('own-sections-above-trades-on-phone',
     _FR_HIST + _CRLF + _FR_OWN,
     "            rest:'<div class=\"qbx-own\">'+qbOwnSecs+'</div>'" + _CRLF
     + "              +'<div class=\"qbx-history qbx-section\"><div class=\"qb-section-hd\">History</div>'+qbTradesCard+'</div>'})",
     'on a phone the own sections (Orders, Account ...) sit above the trade list'),
    ('status-strip-below-stats',
     _QBTOP1 + _CRLF + _QBTOP2,
     _QBTOP1.replace('status:qbStatusSec,', "status:'',") + _CRLF + _QBTOP2.replace("+qbLgStatsHtml+'</div>',", "+qbLgStatsHtml+'</div>'+qbStatusSec,"),
     'the status line is drawn under the stats strip instead of directly under the hero'),
    ('status-line-gone',
     "const qbStatusSec='<div class=\"qbx-statusline\">'+qbStatusStripHtml.replace('<!--QBSTX-->',qbExclHtml)+'</div>';",
     "const qbStatusSec='';",
     'the status line (feed, box age, Refresh) is not on the page at all'),
    ('key-long-on-phone',
     "data-qbcaphelp title=\"'+String(qbRangeCapFull+(extra||''))",
     "data-qbcaphelp title=\"'+String(qbRangeCapFull)",
     "the caveat / book-only words fell out of the caption's ? hover"),
    ('list-has-switch',
     "cls:fgHas?ledgerCls(fgTot):'',value2:'',",
     "cls:fgHas?ledgerCls(fgTot):'',value2:'',sw:{on:true},",
     'the strategy list draws a switch on each row (this board has none: every leg counts)'),
    ('shadow-open-by-default',
     "let qbShadowOpen=!!window._qbShadowOpen;",
     "let qbShadowOpen=true;",
     'the Shadow - not counted group opens by default'),
    ('folds-not-remembered',
     "try{localStorage.setItem(g[1],o?'0':'1');}catch(e){}",
     "",
     'the Retired and Shadow folds do not keep the open / closed choice'),
    ('row-tap-noop',
     "if(k.charAt(0)==='~')return;   // 'Other legs' and the shadow rows have no detail to open",
     "return;",
     "a tap on a strategy row no longer opens its detail"),
    ('list-total-ignores-range',
     "count:qbRangeTrades.length?(ledgerSigned(qbRangePnl)+' &middot; '+qbRangeWord):qbRangeNone",
     "count:qbRangeTrades.length?(ledgerSigned(closedSum)+' &middot; '+qbRangeWord):qbRangeNone",
     "the list's header total is the all-time figure whatever range is chosen"),
    # (list-not-sticky is gone: step 12's list panel is not sticky any more. Its opposite, list-panel-sticky, is with the step 12 mutants below)
    ('phone-row-two-lines',
     ".qbx-side .lg-row{grid-template-columns:minmax(0,1fr) auto}",
     ".qbx-side .lg-row{display:block}",
     'a strategy row is two lines tall on a phone (the money drops under the name)'),
    ('list-mono-hue',
     ".qbx-side .lg-list{margin-bottom:0}",
     ".qbx-side .lg-list{margin-bottom:0}\r\n[data-theme=mono] .qbx-side .lg-row-val{color:#e33}",
     'a strategy row draws its money in a colour under MONO (MONO has no hue)'),
    ('cal-mono-hue',
     ".qbx-side .lg-list{margin-bottom:0}",
     ".qbx-side .lg-list{margin-bottom:0}\r\n[data-theme=mono] .lg-cal-day .m{color:#e33!important}",
     'a calendar day draws its money in a colour under MONO (MONO has no hue)'),
    ('phone-calendar-overflow',
     ".qbx-side .lg-list{margin-bottom:0}",
     ".qbx-side .lg-list{margin-bottom:0}\r\n.lg-cal-panel{min-width:640px}",
     'the open calendar is wider than a phone and the page scrolls sideways'),
    # LEDGER steps 7 + 10, round 2: the note toggle and the strategy the board has no row for
    ('other-legs-row-missing',
     "if(oth.n)bookRows.push({key:'~other'",
     "if(false&&oth.n)bookRows.push({key:'~other'",
     "a strategy the board has no row for is left out of the list, which no longer adds up to the account's range figure"),
    ('info-toggle-opens-row',
     "ev.stopPropagation();\r\n        const k=el.getAttribute('data-qbleginfo');",
     "const k=el.getAttribute('data-qbleginfo');",
     "a tap on a row's note toggle also opens the row's detail"),
    ('info-toggle-noop',
     "const m=window._qbLegNoteOpen||(window._qbLegNoteOpen={});",
     "const m={};",
     "a tap on a row's note toggle shows no note"),
    ('day-tap-no-show-more',
     "if(!el&&(window._qeTradesShown||50)<1e6){window._qeTradesShown=1e6;renderApp();el=document.querySelector('[data-qbday=\"'+ds+'\"]');}",
     "",
     "a tap on a calendar day whose rows are not on the page yet (the list shows only its newest rows) lands on the top of the list"),
    ('enguq-stays-retired',
     "const qbRetiredNow=QE_LEGS_RETIRED.indexOf(key)>=0&&!p&&!qbHeldLive&&!legTodayN;",
     "const qbRetiredNow=QE_LEGS_RETIRED.indexOf(key)>=0&&!legTodayN;",
     "a retired leg that holds a position stays in the Retired fold instead of going back to BOOK"),
    ('retired-rows-dropped',
     "rows:retRows.concat(shRows)};",
     "rows:shRows};",
     "the retired leg falls out of the shadow / retired fold (its old trades still count)"),
    # ENGU-Q a no-order tracker again (owner decision 2026-10-09 ~20:20 MST, MANAGER #113)
    ('enguq-back-in-book',
     "var r=['ENGUQ','DIP'];try{var b=window._qqqExec&&window._qqqExec.retired_legs;",
     "var r=['DIP'];try{var b=window._qqqExec&&window._qqqExec.retired_legs;",
     "ENGU-Q is a BOOK row again, though it is a no-order tracker since 2026-10-09"),
    ('retired-stand-in-ignored',
     "const QE_LEGS_RETIRED=Array.isArray(window.__qbRetiredLegs)?window.__qbRetiredLegs:(function(){",
     "const QE_LEGS_RETIRED=(function(){",
     "the page drops its stand-in for the retired list, so no case can draw the list with no leg retired (its checks must notice, not pass on nothing)"),
    ('filters-line-names-retired',
     "(gRet?'Retired and Shadow are the folds':'Shadow is the fold')",
     "'Retired and Shadow are the folds'",
     "the no-filters line names a Retired fold the list does not draw"),
    # LEDGER step 8 (2026-10-06): the trade list on the shared frame
    ('frame-missing',
     '\'<div id="qe-trades-section"></div><div class="qbx-tl">\'+qbFrameHtml+qbMoreHtml+\'</div>\'',
     '\'<div id="qe-trades-section"></div><div class="qbx-tl">\'+qbMoreHtml+\'</div>\'',
     'the trade list frame is not drawn: no list, no toolbar, no day headers (the rest of the board still is)'),
    ('daynet-wrong',
     'const net2=list=>Math.round(list.reduce((s,t)=>s+(+N(t)||0),0)*100)/100;',
     'const net2=list=>Math.round(list.slice(1).reduce((s,t)=>s+(+N(t)||0),0)*100)/100;',
     "a day header's net leaves out the first trade of its day"),
    ('wins-includes-zero',
     "if(chip==='WINS')return p>0;",
     "if(chip==='WINS')return p>=0;",
     'the WINS chip keeps a $0 trade (a $0 trade is neither a win nor a loss)'),
    ('losses-includes-zero',
     "if(chip==='LOSSES')return p<0;",
     "if(chip==='LOSSES')return p<=0;",
     'the LOSSES chip keeps a $0 trade'),
    ('tl-csv-ignores-list',
     'window._qeTradesForExport=(qbAsc?qbMatchedVm.slice().reverse():qbMatchedVm).map(v=>v._t);',
     'window._qeTradesForExport=trades;',
     'the CSV saves every closed trade whatever chip, search or range the list shows (the old behaviour)'),
    ('csv-count-mismatch',
     'window._qeTradesForExport=(qbAsc?qbMatchedVm.slice().reverse():qbMatchedVm).map(v=>v._t);',
     'window._qeTradesForExport=qbMatchedVm.slice(1).map(v=>v._t);',
     'the CSV holds one trade fewer than the list shows'),
    ('tl-csv-has-shadow-row',
     'window._qeTradesForExport=(qbAsc?qbMatchedVm.slice().reverse():qbMatchedVm).map(v=>v._t);',
     'window._qeTradesForExport=qbMatchedVm.map(v=>v._t).concat(qbShadowRange);',
     'the CSV carries a shadow row the list leaves out'),
    ('tl-sheet-by-row-number',
     "return;}window._qbPanelKey=rk;_qbSyncPanel();}});",
     "return;}window._qbPanelKey=((window._qeCandleRows||[])[0]||{})._no;_qbSyncPanel();}});",
     'a tap on a row opens the trade panel for the first trade on the page, not the one tapped'),
    ('sheet-wrong-trade-after-rerender',
     "const t=qbRangeTrades.find(q=>window._qeRowKey(q)===key);",
     "const _pp=(window._qbPanelPos==null?(window._qbPanelPos=[].map.call(document.querySelectorAll('[data-lgtrade]'),e=>e.getAttribute('data-lgtrade')).indexOf(key)):window._qbPanelPos),t=(qbShownVm[_pp]||{})._t;",
     "the panel remembers a row position instead of the trade (wrong as soon as a chip or a search changed the rows)"),
    ('tl-row-tap-noop',
     "return;}window._qbPanelKey=rk;_qbSyncPanel();}});",
     'return;}}});',
     'a tap on a row opens no trade panel'),
    ('shadow-in-list',
     'const qbAllVm=qbRangeTrades.map(qbVm);',
     'const qbAllVm=qbRangeTrades.concat(qbShadowRange).map(qbVm);',
     'a shadow row is drawn in the trade list and counted in it'),
    ('phone-list-too-low',
     '.qbx-lg6 .qbx-history.qbx-section{padding-top:0;border-top:0}',
     '.qbx-lg6 .qbx-history.qbx-section{padding-top:14px;border-top:0}',
     'on a phone the trade list starts 14 px lower than the 784 px it started at'),
    ('tl-phone-heading-back',
     '.qbx-lg6 .qbx-history>.qb-section-hd{display:none}',
     '.qbx-lg6 .qbx-history>.qb-section-hd{display:block}',
     'on a phone the History heading is back above the list, which starts 25 px lower'),
    ('tl-phone-six-cells',
     '.qbx-tl .lg-tl-row .lg-c-chart{min-width:30px}',
     '.qbx-tl .lg-tl-row .lg-c-chart{min-width:30px}\r\n@media(max-width:600px){.qbx-tl .lg-tl-row .lg-c-size{display:block}}',
     'a phone row draws six cells (the shares too), not the five of the shared list'),
    ('tl-phone-table-six-cells',
     '.qbx-tl .lg-tl-row .lg-c-chart{min-width:30px}',
     '.qbx-tl .lg-tl-row .lg-c-chart{min-width:30px}\r\n@media(max-width:600px){.qbx-tl .lg-tl-table .lg-c-size{display:table-cell}}',
     'a phone table row draws six cells, not the five of the shared list'),
    ('tl-own-chips-missing',
     'chips:qbOwnChips,',
     'chips:[],',
     'the strategy chips and BOOK ONLY are not on the list'),
    ('tl-leg-chip-no-filter',
     "if(qbChipSel!=='ALL'&&qbOwnChips.some(c=>c.k===qbChipSel))return qbFamOf(v._t.leg)===qbChipSel;",
     "if(qbChipSel!=='ALL'&&qbOwnChips.some(c=>c.k===qbChipSel))return true;",
     'a strategy chip (ORB, ENGU-Q, NOISE) leaves every trade in the list'),
    ('tl-bookonly-chip-no-filter',
     "if(qbChipSel==='BOOKONLY')return !!v._t.book_only;",
     "if(qbChipSel==='BOOKONLY')return true;",
     'the BOOK ONLY chip leaves every trade in the list'),
    ('tl-view-not-remembered',
     "window._qeTradesView=ledgerTradeViewGet('wb',((window.innerWidth||1400)<=600)?'list':'table');",
     "window._qeTradesView='list';",
     'a page that comes back opens the LIST whatever view the viewer chose'),
    ('tl-show-more-noop',
     'smore.onclick=()=>{window._qeTradesShown=(window._qeTradesShown||50)+50;renderApp();};',
     'smore.onclick=()=>{window._qeTradesShown=(window._qeTradesShown||50);renderApp();};',
     'SHOW MORE shows no more rows'),
    ('tl-page-cuts-a-day',
     'while(qbCut<qbMatchedVm.length&&ledgerCloseDay(qbMatchedVm[qbCut])===ledgerCloseDay(qbMatchedVm[qbCut-1]))qbCut++;',
     '',
     "SHOW MORE can cut a day in two (the day's header then covers only some of its trades)"),
    ('tl-search-ignored',
     'if(!ledgerTradeMatch(v,qbChipSel,qbQuery,{pnl:x=>x.pnl,hay:qbHay}))return false;',
     "if(!ledgerTradeMatch(v,qbChipSel,'',{pnl:x=>x.pnl,hay:qbHay}))return false;",
     'typing in the search box filters nothing'),
    ('tl-search-loses-focus',
     'if(F&&F.on&&F.el!==q&&',
     'if(false&&F&&F.on&&F.el!==q&&',
     'the search box loses its focus on every redraw, so the first letter typed ends the typing'),
    ('tl-keyboard-done-refocuses',
     'if(F2&&q.isConnected&&document.activeElement!==q)F2.on=false;',
     'if(false)F2.on=false;',
     "the search box takes its focus back at the next redraw after the viewer left it (the phone keyboard's Done), so the keyboard comes back"),
    ('tl-own-columns-missing',
     'cols:qbCols,',
     'cols:[],',
     "the table has none of this board's own columns (exit time, prices, running total, real P&L, slip)"),
    ('csv-column-dropped',
     "'fill_gap_usd','design_gap_usd','execution_gap_usd','calculated','price_of'];",
     "'fill_gap_usd','design_gap_usd','execution_gap_usd','calculated'];",
     'the CSV loses its last column'),
    ('tl-day-attr-missing',
     'rowAttr:v=>\'data-qbday="\'+qbEsc(qeTradeDate(v._t)||\'\')+\'"\',',
     "rowAttr:v=>'',",
     'the frame rows carry no day, so a calendar tap cannot land on that day'),
    ('tl-table-day-attr-missing',
     'rowAttr:v=>\'data-qbday="\'+qbEsc(qeTradeDate(v._t)||\'\')+\'"\',',
     'rowAttr:v=>(qbTradesView===\'table\'?\'\':\'data-qbday="\'+qbEsc(qeTradeDate(v._t)||\'\')+\'"\'),',
     'the Table rows carry no day, so a calendar tap cannot land on them'),
    ('tl-groups-by-entry-day',
     "exitTime:ex.slice(11,19),exitDate:qeTradeDate(t)||'',",
     "exitTime:ex.slice(11,19),exitDate:'',",
     'a trade held over a weekend sits under the day it entered, not the day it closed'),
    ('tl-bare-leg-on-rows',
     "return '<span style=\"color:'+legColorQE(v._t.leg)+'\">'+qeTradeLegHtml(v._t)+'</span>'",
     "return '<span style=\"color:'+legColorQE(v._t.leg)+'\"><span class=\"qb-trade-leg\">'+naS(v._t.leg)+'</span></span>'",
     "a frame row names the box's bare leg key (ENGUQ) with no run number"),
    ('tl-caveat-mark-hidden',
     '@container qbtl (max-width:800px){.qbx-tl .qbx-cav{display:block}}',
     '@container qbtl (max-width:800px){.qbx-tl .qbx-cav{display:none}}',
     'a flagged trade carries no mark on a phone (the flags column is not one of the five cells)'),
    ('tl-caveat-mark-lost',
     "+(cw?'<span class=\"qbx-cav\" data-qbcav=\"'+cw+'\" title=\"'+qbEsc(qbFlagsText(v._t))+'\">'+cw+'</span>':'');},",
     "+'';},",
     'no row carries its caveat word (a phone row cannot say which caveat a trade has)'),
    ('tl-caveat-bang-only',
     "title=\"'+qbEsc(qbFlagsText(v._t))+'\">'+cw+'</span>':'');},",
     "title=\"'+qbEsc(qbFlagsText(v._t))+'\">!</span>':'');},",
     "a flagged row shows only a '!' whose words are in a tooltip a phone cannot show (review L1)"),
    ('tl-caveat-word-order',
     "const QB_CAV_ORDER=['BOOK ONLY','CHECK FILL','FILL GAP','FILL OFF TAPE (WEBULL PAPER)','BOOK PRICE','PART BOOK PRICE','NOT COMPARED'];",
     "const QB_CAV_ORDER=['NOT COMPARED','BOOK ONLY','CHECK FILL','FILL GAP','FILL OFF TAPE (WEBULL PAPER)','BOOK PRICE','PART BOOK PRICE'];",
     'a book-only row says NOT COMPARED instead of BOOK ONLY'),
    ('tl-caveat-in-time-cell',
     "return qbEsc(a?((ed&&cd&&ed!==cd?ed.slice(5)+' ':'')+a):'--')+(b?'<small>&rarr; '+qbEsc(b)+'</small>':'');",
     "return qbEsc(a?((ed&&cd&&ed!==cd?ed.slice(5)+' ':'')+a):'--')+(b?'<small>&rarr; '+qbEsc(b)+'</small>':'')+(qbCavWord(t)?'<span class=\"qbx-cav\" data-qbcav=\"'+qbCavWord(t)+'\">'+qbCavWord(t)+'</span>':'');",
     'the caveat word sits in the 44 px time cell too (two words on a row)'),
    # ---- post-landing keeps (review 2026-10-07 section 4, fixes M1 / L2-L6) ----
    ('csv-name-no-scope',
     "_libDownload('qqq_shadow_book_closed_trades'+(window._qeExportScope?('_'+window._qeExportScope):'')+'.csv',csv);",
     "_libDownload('qqq_shadow_book_closed_trades.csv',csv);",
     'a 1W or LONG export is saved under the whole book\'s file name (review L5)'),
    ('csv-scope-misses-range',
     "const qbExportScope=[qbRange!=='ALL'?qbRange:'',",
     "const qbExportScope=['',",
     'the CSV file name leaves out the range'),
    ('broker-line-from-box',
     'const qbHero=qbHeroBuild(sinceStartPnl,qbSinceLabel,parFailed,qbBrokerInfo,heroTodayVal,',
     'const qbHero=qbHeroBuild(sinceStartPnl,qbSinceLabel,parFailed,(QE.book_only_summary||null),heroTodayVal,',
     "the hero's broker line is the box's figure, not the page's own sum (review L3)"),
    ('broker-line-counts-book-only',
     'trades.forEach(t=>{if(t.book_only)n++;else net+=qePnlOf(t);});',
     'trades.forEach(t=>{if(t.book_only)n++;net+=qePnlOf(t);});',
     "the hero's broker line counts the book-only trades"),
    ('host-green-on-silent-box',
     "+' · one-computer check '+(QF.stale",
     "+' · one-computer check '+(false",
     "the one-computer check stays a green OK on a silent box (review L2)"),
    ('hero-no-breaker-chip',
     "if(QE&&QE.breaker_tripped)chips.push(qbChipG('BREAKER TRIPPED','var(--attn-red)'));",
     '',
     'the hero has no BREAKER TRIPPED chip'),
    ('hero-no-kill-chip',
     "if(QE&&QE.kill)chips.push(qbChipG('KILL ACTIVE','var(--attn-red)'));",
     '',
     'the hero has no KILL ACTIVE chip'),
    ('hero-alarm-chips-colour-when-silent',
     "if(QE&&QE.kill)chips.push(qbChipG('KILL ACTIVE','var(--attn-red)'));",
     "if(QE&&QE.kill)chips.push(qbChip('KILL ACTIVE','var(--attn-red)'));",
     'KILL ACTIVE stays red on a silent box'),
    ('leg-today-not-legs-record',
     '          ?QE.today.legs_record' + _CRLF,
     '          ?{}' + _CRLF,
     "a strategy row's TODAY ignores the box's legs_record"),
    ('leg-today-fallback-book-pnl',
     "b.pnl+=qePnlOf(t);b.n++;",
     "b.pnl+=(Number(t.pnl)||0);b.n++;",
     "on an older box a strategy row's TODAY sums the book price, not the P&L of record"),
    ('stop-always-breaker-figure',
     "const dllStopShort=qeStopIn!==null?'breaker figure':'estimate, box not updated yet';",
     "const dllStopShort='breaker figure';",
     "the daily stop calls an estimate the breaker's own figure"),
    ('stop-ignores-breaker-figure',
     'const stopPnl=qeStopIn!==null?qeStopIn:Math.round((todayPnl-qbDipStopOut)*100)/100;',
     'const stopPnl=Math.round((todayPnl-qbDipStopOut)*100)/100;',
     "the daily stop ignores the breaker's own figure"),
    ('orders-paper-sentence',
     "sentence='Sending orders to the Webull paper (practice) account.';",
     "sentence='Paper.';",
     "the Orders card no longer says orders go to the Webull paper account"),
    ('orders-halt-reason-raw',
     "if(/reconcile mismatch/i.test(s))return 'positions at Webull don'+\"'\"+'t match the notebook';",
     '',
     "a reconcile halt shows the box's raw reason, not plain words"),
    ('panel-no-fill-usd',
     "usdRow('FILL GAP $',gU),usdRow('DESIGN GAP $',dU),usdRow('SLIPPAGE + UNEXPLAINED $',xU),",
     '',
     'the trade panel lost the fill gap dollar split (review M1)'),
    ('panel-design-usd-is-gap',
     "dU=usd('dsg_usd')",
     "dU=usd('gap_usd')",
     "the panel's DESIGN GAP $ shows the whole gap"),
    ('panel-no-record-vs-backtest',
     'const rvb=bt!==null?Math.round((pnl-bt)*100)/100:null;',
     'const rvb=null;',
     'the trade panel lost the record vs backtest line'),
    ('panel-backtest-why-lost',
     "bt!==null?ledgerSigned(bt):('— &middot; '+qbEsc(btWhy))",
     "bt!==null?ledgerSigned(bt):'—'",
     'a missing backtest P&L no longer says why'),
    ('panel-backtest-why-code',
     "return c?qeWhyTxt(c):'not on record';",
     "return c?c:'not on record';",
     "a missing backtest P&L gives the box's code word (noexit), not its plain words"),
    ('panel-fills-fixed-sentence',
     "+(fp.flag?' - '+qbFpCause(fp):'')+'</div>'):'')",
     "+(fp.flag?' - Webull\\u2019s fills came out more than 15 cents a share worse than the backtest once the known design gap is taken out':'')+'</div>'):'')",
     "every flagged trade's FILLS vs BACKTEST line says '15 cents worse', also on a CHECK FILL trade whose fills came out better"),
    ('panel-fills-cause-tape-lost',
     "if(odd.length)return odd.every(s=>s.why==='diverged')?",
     "if(false)return odd.every(s=>s.why==='diverged')?",
     "a trade flagged for a fill that does not fit the tape is explained as 'the box flagged this trade'"),
    ('panel-backtest-why-nested-parens',
     "bt!==null?ledgerSigned(bt):('— &middot; '+qbEsc(btWhy))",
     "bt!==null?ledgerSigned(bt):('— ('+qbEsc(btWhy)+')')",
     "the reason beside a missing BACKTEST P&L is wrapped in parentheses again (and nests the box's own)"),
    ('panel-no-flagged-word',
     "+(fp.flag?' &middot; FLAGGED':'')+'</span>'",
     "+'</span>'",
     'the panel no longer says FLAGGED on a flagged trade'),
    ('panel-candles-netted-as-fill',
     "if(k==='netted')put('wb_netted'",
     "if(k==='netted')put('wb_out'",
     'a netted exit try is drawn as a Webull fill, not its own diamond'),
    ('key-book-only-old-wording',
     "hasBookOnly?'book only = order never reached Webull':''",
     "hasBookOnly?'book only = a side priced from the book because no Webull fill was captured':''",
     'the chart key mixes BOOK ONLY up with BOOK PRICE again (review L6)'),
    ('rails-no-paper-api',
     'Whether orders also go to the Webull paper (practice) account is the Orders mode under System;',
     'WEBULL PAPER is not used — Webull has no paper API, so nothing is ever sent there;',
     'the Rails fold says Webull has no paper API again (review L4)'),
    ('tl-calendar-tap-keeps-chip',
     'if(!el&&(window._qeTradesQuery||(window._qeTradesChip&&window._qeTradesChip!==\'ALL\'))){window._qeTradesQuery=\'\';window._qeTradesChip=\'ALL\';window._qeTradesShown=1e6;renderApp();el=document.querySelector(\'[data-qbday="\'+ds+\'"]\');}',
     '',
     'a calendar tap on a day the chip or the search hides lands nowhere'),
    ('tl-glyph-not-wired',
     "content.querySelectorAll('[data-qbchartkey]').forEach(b=>{",
     "content.querySelectorAll('[data-qbchartkeyx]').forEach(b=>{",
     'the chart glyph on a row does nothing'),
    ('tl-count-total-wrong',
     'total:closedN,',
     'total:matchedN,',
     'the count reads shown / matched instead of shown / all trades'),
    ('tl-list-wider-than-window-601-800',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}\r\n@media(min-width:601px) and (max-width:800px){.qbx-tl .lg-tl-row{min-width:900px}}',
     'between 601 and 800 px the list rows are wider than the window and the page scrolls sideways'),
    ('tl-table-wider-than-window',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}\r\n.qbx-tl .lg-tl-wrap{overflow:visible;max-height:none}',
     'the table is not held in its own scrolling box and the page scrolls sideways'),
    ('tl-mono-hue',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}',
     '.qbx-tl .lg-tl-row .lg-c{flex-shrink:1}\r\n[data-theme=mono] .qbx-tl .lg-tl-daynet{color:#e33!important}',
     'a day net is drawn in colour under MONO (MONO has no hue)'),
    ('tl-flags-lost',
     "strat:v=>qbExitCell(v._t),",
     'strat:v=>qbEsc(naS(v._t.exit_reason)),',
     'the BOOK ONLY / FILL GAP / BREAKER badges are gone from the rows'),
    ('tl-running-wrong',
     'tcol(\'run\',\'CUM\',v=>\'<span style="color:var(--text4)">\'+ledgerSigned(qbRun[v.id])+\'</span>\')',
     'tcol(\'run\',\'CUM\',v=>\'<span style="color:var(--text4)">\'+ledgerSigned(v.pnl)+\'</span>\')',
     "the CUM column shows each trade's own P&L, not the running total"),
    ('tl-list-oldest-first',
     'const qbMatchedVm=ledgerByClose(qbAllVm.filter(qbMatch)).reverse();',
     'const qbMatchedVm=ledgerByClose(qbAllVm.filter(qbMatch));',
     'the page and the CSV take the OLDEST trades first'),
    # LEDGER step 9 (2026-10-06): the trade panel
    ('wb-panel-missing',
     "const spec=typeof window._qbPanelSpec==='function'?window._qbPanelSpec(String(key)):null;",
     'const spec=null;',
     'the board builds nothing for the panel: a tap on a row draws no trade panel'),
    ('wb-panel-takes-room-closed',
     "onClose:()=>{if(String(window._qbPanelKey)===key)window._qbPanelKey=null;}};",
     "onClose:()=>{if(String(window._qbPanelKey)===key)window._qbPanelKey=null;document.getElementById('app').style.paddingBottom='140px';}};",
     'a closed panel leaves 140 px of room under the board (the page is 140 px taller)'),
    ('wb-closed-panel-node-left',
     "onClose:()=>{if(String(window._qbPanelKey)===key)window._qbPanelKey=null;}};",
     "onClose:()=>{if(String(window._qbPanelKey)===key)window._qbPanelKey=null;document.body.insertAdjacentHTML('beforeend','<div class=\"lg-panel-layer\" style=\"display:none\"></div>');}};",
     'a closed panel leaves an empty layer node in <body>'),
    ('wb-esc-dead',
     'function _qbSyncPanel(){',
     "function _qbSyncPanel(){if(!window._qbEscKill){window._qbEscKill=1;document.addEventListener('keydown',function(e){if(e.key==='Escape'&&ledgerTradePanelOf('wb')!=null)e.stopImmediatePropagation();},true);}",
     'Escape no longer closes the trade panel'),
    ('wb-outside-click-dead',
     'function _qbSyncPanel(){',
     "function _qbSyncPanel(){if(!window._qbOutKill){window._qbOutKill=1;document.addEventListener('click',function(e){if(e.target&&e.target.classList&&e.target.classList.contains('lg-panel-layer'))e.stopImmediatePropagation();},true);}",
     'a tap on the dimmed page outside the panel no longer closes it'),
    ('wb-glyph-opens-panel',
     'const openCandles=ev=>{ev.stopPropagation();',
     "const openCandles=ev=>{window._qbPanelKey=b.getAttribute('data-qbchartkey');_qbSyncPanel();ev.stopPropagation();",
     'the chart glyph of a row opens the trade panel as well as the candles'),
    ('wb-wrong-trade-after-redraw',
     '  const key=window._qbPanelKey;',
     "  const key=ledgerTradePanelOf('wb')!=null?((window._qeCandleRows||[])[0]||{})._no:window._qbPanelKey;",
     'the first redraw after a tap puts the open panel on the first trade of the page, not the one that was tapped'),
    ('wb-panel-lost-on-showmore',
     'const t=qbRangeTrades.find(q=>window._qeRowKey(q)===key);',
     'const t=qbShownVm.map(v=>v._t).find(q=>window._qeRowKey(q)===key);',
     'the panel finds its trade among the rows on the page only, so a short page (SHOW MORE) or a search closes it'),
    ('wb-bookonly-chip-missing',
     'const chips=qbFlagPairs(t).map(',
     "const chips=qbFlagPairs(t).filter(p=>p[0]!=='BOOK ONLY').map(",
     "a book-only trade's panel header leaves out the BOOK ONLY chip"),
    ('wb-mono-hue-in-panel',
     '.lg-panel .qb-sheet-candles{margin:0!important}',
     '.lg-panel .qb-sheet-candles{margin:0!important}\r\n[data-theme="mono"] .lg-panel .qbx-pn-chip{border-color:#e33;color:#e33}',
     'a caveat chip in the panel is drawn in colour under MONO (MONO has no hue)'),
    ('wb-panel-chart-missing',
     "{k:'chart',html:row._et?window._qbSheetCandlesHtml(row):'',",
     "{k:'chart',html:'',",
     'the panel has no chart slot: the candles are not drawn in it'),
    ('wb-expand-dead',
     "el.querySelectorAll('[data-qbcandlesexpand]').forEach(b=>{b.onclick=ev=>{ev.stopPropagation();qbOpenCandles(row,b);};});}},",
     "el.querySelectorAll('[data-qbcandlesexpand]').forEach(b=>{});}},",
     "EXPAND in the panel's chart does nothing"),
    ('wb-expand-wrong-trade',
     'window._openTradeCandles(x,btn,{B:{},all:()=>all,order:()=>all});',
     'window._openTradeCandles(rows[rows.length-1]||x,btn,{B:{},all:()=>rows,order:()=>rows});',
     'EXPAND and OPEN CANDLES open the candle viewer on another trade than the one in the panel'),
    ('wb-hold-wrong-unit',
     'durStr({durationSecs:secs})',
     'durStr({durationMins:secs})',
     'the hold time reads whole seconds as minutes (20m 1s shows as 20h 1m)'),
    ('wb-net-unsigned',
     "sub:qbEsc(shares)+' sh'+(chips?(' '+chips):''),net:qePnlOf(t)},",
     "sub:qbEsc(shares)+' sh'+(chips?(' '+chips):''),net:Math.abs(qePnlOf(t))},",
     "the panel header shows every trade's net as a gain"),
    ('wb-notes-editable',
     "return '<div class=\"qbx-pn-hint\" data-qbpnotes>WEBULL PAPER keeps no notes.",
     "return '<textarea rows=\"2\"></textarea><div class=\"qbx-pn-hint\" data-qbpnotes>WEBULL PAPER keeps no notes.",
     'the notes slot holds a box that can be typed in, though the board keeps no notes'),
    ('wb-actions-destructive',
     "OPEN IN TV &#8599;</button>':'')",
     "OPEN IN TV &#8599;</button><button type=\"button\" class=\"del\">DELETE</button>':'')",
     'the actions slot has a DELETE button'),
    ('wb-actions-tv-missing',
     "+'<button type=\"button\" data-qbptv title=\"asks first, then opens QQQ in TradingView on the chart&#39;s timeframe and copies the entry time for Alt+G (TradingView is one live session)\">OPEN IN TV &#8599;</button>':'')",
     ":'')",
     'the actions slot lost the OPEN IN TV button (w70)'),
    ('wb-actions-tv-first',
     "save a picture\">OPEN CANDLES &#8599;</button>'",
     "save a picture\">OPEN IN TV &#8599;</button>'",
     'the actions slot reads OPEN IN TV twice: OPEN CANDLES is gone from the first seat'),
    ('wb-nt-rows-always',
     'if(t.nt_points!=null||t.expected_usd!=null||t.track_err_usd!=null)rows.push(',
     'if(true)rows.push(',
     'the NT POINTS / EXPECTED $ / TRACK ERR rows show on every trade, not only a trade that carries NinjaTrader figures'),
    ('wb-nt-rows-missing',
     'if(t.nt_points!=null||t.expected_usd!=null||t.track_err_usd!=null)rows.push(',
     'if(false)rows.push(',
     "a trade with NinjaTrader figures shows none in the panel"),
    ('wb-running-wrong',
     "['RUNNING',qeMoney(qbRun[key])],",
     "['RUNNING',qeMoney(pnl)],",
     "the panel's RUNNING row shows the trade's own P&L, not the running total"),
    ('wb-slip-precision',
     "['SLIP/SH',sp!=null?qeNum(sp,3):'\u2014'],",
     "['SLIP/SH',sp!=null?qeNum(sp,2):'\u2014'],",
     'the slip a share is rounded to cents in the panel (the table shows it to a tenth of a cent)'),
    ('wb-fill-coverage-wrong',
     "(src==='webull'?'Webull both sides':",
     "(src==='webull'?'none (book prices)':",
     'a trade priced from Webull fills on both sides reads as having no fill'),
    ('wb-leave-keeps-panel',
     "try{if(!(activeTab==='augur'&&augurSub==='qqqpaper'))ledgerTradePanelClose('wb','leave');}catch(e){}",
     '',
     'the panel stays on the page after the viewer leaves the board'),
    ('wb-gone-keeps-panel',
     "if(!spec){window._qbPanelKey=null;ledgerTradePanelClose('wb','gone');return;}",
     'if(!spec)return;',
     'the panel stays open after its trade left the board rows'),
    ('wb-panel-flickers',
     'return ledgerTradePanelRows(rows)',
     "return '<!--'+Math.random()+'-->'+ledgerTradePanelRows(rows)",
     'the numbers slot is rewritten on every redraw of the board, so the panel flickers'),
    ('wb-flags-not-in-words',
     "ln('FLAGS',fl.length?fl.map(p=>'<b>'+p[0]+'</b>: '+(QB_FLAG_WORDS[p[0]]||'')+(p[1]&&p[1]!==pnT?' ('+p[1]+')':'')).join('<br>'):'none');",
     "ln('FLAGS','none');",
     'the notes slot does not spell the flags out in words'),
    ('wb-keel-note-lost',
     "if(t.size!=null&&String(t.size)!==''&&Number(t.size)!==1)ln('SIZE (KEEL)',",
     "if(false)ln('SIZE (KEEL)',",
     'the KEEL size note is left out of the panel'),
    # ── LEDGER step 11: the fixed page order, the own folds, one set of breakpoints ──
    ('section-order-wrong',
     _QBTOP2,
     "          stats:'<div class=\"qbx-activity\">'+qbCalHtml+'</div>',more:'',cal:'<div class=\"qbx-stats qbx-lgstats\">'+qbLgStatsHtml+'</div><div class=\"qbx-stats qbx-lgmore\">'+qbLgMoreHtml+'</div>'};",
     'the calendar fold is drawn above the stats strip (the fixed page order is broken)'),
    # step 12: the laptop order is the shared frame's grid (the top block in row 1, the trade list and the own folds in row 2)
    ('laptop-grid-order-wrong',
     '.lg-frame-2>.lg-frame-top{grid-column:1;grid-row:1}',
     '.lg-frame-2>.lg-frame-top{grid-column:1;grid-row:3}',
     'on a laptop the top block (hero to the calendar) sits under the trade list'),
    ('pills-above-chart',
     _EQA + _CRLF + _EQB,
     _EQA + "+qbChartRow(false,'')" + _CRLF + _EQB,
     'the range pills are drawn above the chart again (owner 10-31: they share the legend line under it)'),
    ('own-folds-order-wrong',
     "const qbOwnSecs=qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)" + _CRLF
     + "          +qbFoldHtml('account','Account',qbAcctSum,qbAccountHtml,true)",
     "const qbOwnSecs=qbFoldHtml('account','Account',qbAcctSum,qbAccountHtml,true)" + _CRLF
     + "          +qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)",
     'the own folds run Account, Orders instead of Orders, Account'),
    ('fold-summary-empty',
     "+(sum||'&nbsp;')+",
     "+''+",
     'a fold header has no summary line'),
    ('fold-summary-undefined',
     "return parts.join(' &middot; ');",
     "return parts.join(' &middot; ')+' '+undefined;",
     "the Account fold's summary ends in the word undefined"),
    ('fold-does-not-open',
     "(window._qbFolds||(window._qbFolds={}))[k]=o;",
     "return;",
     'a tap on a fold header does nothing'),
    ('fold-not-remembered',
     "try{localStorage.setItem('el_qb_fold_'+k,o?'1':'0');}catch(e){}",
     "",
     'an open fold is not stored: a reload finds it shut'),
    ('fold-open-state-never-read',
     "try{const sv=localStorage.getItem('el_qb_fold_'+k);if(sv!=null)o=sv==='1';}catch(e){}",
     "",
     'the stored open state is never read back: a reload finds every fold shut'),
    ('fold-storage-unguarded',
     "try{const sv=localStorage.getItem('el_qb_fold_'+k);if(sv!=null)o=sv==='1';}catch(e){}",
     "{const sv=localStorage.getItem('el_qb_fold_'+k);if(sv!=null)o=sv==='1';}",
     'reading the fold state is not inside try / catch: a browser that blocks storage breaks the board'),
    ('fold-click-unguarded',
     "try{localStorage.setItem('el_qb_fold_'+k,o?'1':'0');}catch(e){}",
     "localStorage.setItem('el_qb_fold_'+k,o?'1':'0');",
     'storing the fold state is not inside try / catch: a browser that blocks storage cannot open a fold'),
    ('fold-open-by-default',
     "'<div class=\"lg-more-panel qbx-fold-panel\" id=\"qbf-'+k+'\"'+(o?'':' hidden')",
     "'<div class=\"lg-more-panel qbx-fold-panel\" id=\"qbf-'+k+'\"'+(true?'':' hidden')",
     'every fold shows its panel though its header says it is shut'),
    ('fold-content-lost',
     "((o||keep)?body:'')",
     "(keep?body:'')",
     'a fold opens onto an empty panel (System, Rails, Events, Feed, Model)'),
    ('own-section-removed',
     "          +qbFoldHtml('account','Account',qbAcctSum,qbAccountHtml,true)" + _CRLF,
     "",
     'the Account section is gone from the page (own sections are folded, never removed)'),
    ('stop-state-not-in-header',
     "(dllTripped?' &middot; stopped for the day':(dllNearLimit?' &middot; near the limit':''))+(QF.isToday?'':(' &middot; from '+QF.dayLabel)))",
     "''+(QF.isToday?'':(' &middot; from '+QF.dayLabel)))",
     'the Orders fold header never says the daily stop is near its limit or reached'),
    ('breaker-line-removed',
     "const qbOwnSecs=qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)",
     "const qbOwnSecs=''",
     'the PAPER breaker line (mode and daily stop) is gone from the page'),
    ('todays-orders-removed',
     "          +(ordersHtml?qbFoldHtml('todayorders',QF.isToday?'Today&rsquo;s orders':('Orders on '+QF.dayLabel),qbOrdTodaySum,ordersHtml,true):'')" + _CRLF,
     "",
     "Today's orders are gone from the page"),
    ('rails-removed',
     "          +qbFoldHtml('rails','Rails',qbRailsSum,railsHtml)" + _CRLF,
     "",
     'the Rails fold is gone from the page'),
    ('fold-header-wraps',
     ".qbx-fold-sum{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;",
     ".qbx-fold-sum{flex:0 1 auto;min-width:0;overflow:visible;white-space:normal;",
     'a fold header wraps to two lines on a phone (the summary is not one line)'),
    ('breaker-summary-wrong',
     "qeMoney(usedS)+' of '",
     "qeMoney(0)+' of '",
     "the Orders fold says $0.00 of the daily stop is used whatever the breaker's figure is"),
    ('account-summary-no-change',
     "if(chg!==null)parts.push('<span class=\"'+ledgerCls(chg)+'\">'",
     "if(false)parts.push('<span class=\"'+ledgerCls(chg)+'\">'",
     "the Account fold says the equity but not its change"),
    ('list-fold-on-laptop',
     ".qbx-lg6 .qbx-list-fold{display:none}",
     ".qbx-lg6 .qbx-list-fold{display:flex}",
     'the strategy list shows its fold header above 600 px, where the list is drawn open'),
    ('list-fold-open-on-phone',
     "const qbListOpen=qbFoldOpen('list');",
     "const qbListOpen=true;",
     'the strategy list starts open on a phone and pushes the trade list down'),
    ('phone-list-fold-gap',
     ".lg-more.qbx-fold-btn{padding:7px 4px}",
     ".lg-more.qbx-fold-btn{padding:7px 4px;margin-bottom:24px}",
     'the one-line fold headers carry a 24 px gap again, so on a phone the trade list starts lower than it did before step 11'),
    ('private-breakpoint',
     ".qbx-fold-t{flex:0 0 auto;white-space:nowrap}",
     ".qbx-fold-t{flex:0 0 auto;white-space:nowrap}" + _CRLF + "@media(max-width:760px){.qbx-fold-sum{letter-spacing:.3px}}",
     'a board-private breakpoint (760 px) is back'),
    ('cav-mark-private-width',
     "@container qbtl (max-width:800px){.qbx-tl .qbx-cav{display:block}}",
     "@container qbtl (max-width:1000px){.qbx-tl .qbx-cav{display:block}}",
     'the flagged-row mark uses a width (1000 px) that is no house breakpoint'),
    ('status-sentence-off-the-dot',
     "['paper',(()=>{const d=window._qbStatusDot;",
     "['paper',(()=>{const d=null&&window._qbStatusDot;",
     "the board's status sentence is in neither place: off the page AND out of the top bar's dot"),
    # the clean-up of v73.1125: ?oldboards=1 and the previous board are gone, and nothing of them may come back
    ('oldflag-changes-the-board',
     _FR_BODY,
     "body=ledgerFrameHtml({id:'qb',cls:'qb-shell'+(location.search.indexOf('old'+'boards=1')>=0?'':' qbx-lg6'),",
     '?oldboards=1 changes the board again: the page behind the flag is not the plain page'),
    ('old-marker-back-in-page',
     _FR_BODY,
     _FR_BODY + "handle:'<span data-qb'+'traderow=\"0\"></span>',",
     'a piece of the removed previous trade rows ([data-qbtraderow]) is back in the page'),
    # step 12: the chart caption takes the shared foot style now, so the rule the old comment guarded (.qbx-chart-cap) no longer shows; the same slip
    # in the shared frame's comment swallows the rule right after it, .lg-frame (the frame's max width and centring)
    ('css-comment-closes-early',
     '(.lg-filters, closed until opened). Tokens only. */',
     '(.lg-filters, closed until opened)*/. Tokens only. */',
     "a css comment closes early (a star-slash inside it), so the rule after it is swallowed and the page frame loses its 1320 px width and centring"),
    ('removed-flag-defined-again',
     "const LEDGER_RANGES=['TODAY','1W','1M','3M','YTD','ALL'];",
     "const LEDGER_RANGES=['TODAY','1W','1M','3M','YTD','ALL'];\nconst LEDGER_OLDBOARDS=false;",
     'LEDGER_OLDBOARDS is defined again (the static lint of removed identifiers must fail)'),
    ('mono-hue-in-fold-header',
     "<span class=\"qbx-fold-sum\" data-qbfoldsum=\"'+k+'\">",
     "<span class=\"qbx-fold-sum\" style=\"color:#e33\" data-qbfoldsum=\"'+k+'\">",
     'a fold summary is drawn in a hard-coded red (MONO has no hue)'),
    ('mono-hue-in-fold-panel',
     ".lg-more-panel.qbx-fold-panel{margin:0 0 14px;padding:14px 16px}",
     ".lg-more-panel.qbx-fold-panel{margin:0 0 14px;padding:14px 16px;border-top:1px solid #e33}",
     'a fold panel has a red edge (MONO has no hue)'),
    ('folds-open-scroll-sideways',
     ".lg-more-panel.qbx-fold-panel{margin:0 0 14px;padding:14px 16px}",
     ".lg-more-panel.qbx-fold-panel{margin:0 0 14px;padding:14px 16px;min-width:640px}",
     'an open fold is wider than a phone and the page scrolls sideways'),
    # ── LEDGER step 12 (2026-10-07): the one page frame, the status line under the hero, the chart foot, the Filters row ──
    ('list-not-in-side-panel',
     _FR_TOP,
     "top:LEDGER_PAPER_TOP_ORDER.map(k=>qbTop[k]||'').join('')+qbSideNew,side:'',",
     "from 1100 px the strategy list is drawn in the top block under the calendar, not in the frame's right-hand panel"),
    ('list-panel-sticky',
     '.lg-frame-2>.lg-frame-side{grid-column:2;grid-row:1;align-self:stretch;position:relative;min-height:320px}',
     '.lg-frame-2>.lg-frame-side{grid-column:2;grid-row:1;align-self:stretch;position:sticky;top:54px;min-height:320px}',
     'on a laptop the list panel is sticky again (step 12: it sits beside the top block, its list scrolling inside it)'),
    ('side-panel-taller-than-top',
     'align-self:stretch;position:relative;min-height:320px}',
     'align-self:stretch;position:relative;min-height:4000px}',
     'from 1100 px the list panel is taller than the top block and pushes the trade list down'),
    ('trades-not-full-width',
     '.lg-frame-2>.lg-frame-rest{grid-column:1/-1;grid-row:2}',
     '.lg-frame-2>.lg-frame-rest{grid-column:1;grid-row:2}',
     'from 1100 px the trade list and the own folds keep to the left column instead of the full width under both'),
    ('frame-not-centred',
     '.lg-frame{max-width:1320px;margin:0 auto;box-sizing:border-box}',
     '.lg-frame{max-width:1320px;margin:0;box-sizing:border-box}',
     'in a window wider than the frame, the frame sits at the left instead of centred'),
    ('frame-too-wide',
     '.lg-frame{max-width:1320px;margin:0 auto;box-sizing:border-box}',
     '.lg-frame{max-width:1600px;margin:0 auto;box-sizing:border-box}',
     'the page frame is wider than the shared 1320 px'),
    ('status-under-chart',
     'const LEDGER_STATUS_UNDER_HERO=true;',
     'const LEDGER_STATUS_UNDER_HERO=false;',
     'the status line sits under the chart (the step 11 place), not directly under the hero'),
    ('status-no-refresh',
     "act:'<button class=\"qb-hero-refresh lg-status-btn qbx-st-rf\" data-qqqrefresh",
     "act2:'<button class=\"qb-hero-refresh lg-status-btn qbx-st-rf\" data-qqqrefresh",
     'the status line has no Refresh button'),
    ('status-line-many-lines',
     '-webkit-line-clamp:2;overflow-wrap:anywhere}',
     '-webkit-line-clamp:none;overflow-wrap:anywhere;max-width:70px}',
     'the status line is not held to one or two lines (it wraps on and on)'),
    ('caption-off-chart-foot',
     _EQA + _CRLF + _EQB + _CRLF + _EQC,
     _EQA + "+'<div class=\"qbx-chart-cap'+((qbRange&&qbRange!=='ALL')?'':' qbx-cap-all')+'\">'+qbRangeCap+'</div>'+qbCapHelp(qbKeyWords)" + _CRLF + _EQB + _CRLF
     + "              +qbChartRow(true,'')+'</div>';",
     'the chart caption is back above the chart, out of the shared chart foot (and off its style)'),
    ('filters-open-by-default',
     'const LEDGER_FILTERS_OPEN=false;',
     'const LEDGER_FILTERS_OPEN=true;',
     "the strategy list's Filters row starts open"),
    ('filters-row-missing',
     _QB_FILT,
     _CRLF + '            });',
     'the strategy list has no Filters row'),
    ('filters-not-remembered',
     "function ledgerFiltersSet(id,on){try{localStorage.setItem('el_lg_filters_'+id,on?'1':'0');}catch(e){}}",
     'function ledgerFiltersSet(id,on){}',
     "the Filters row's open / closed choice is not stored: a reload finds it closed"),
    ('filters-body-stays-hidden',
     '  if(p)p.hidden=!on;',
     '',
     'a tap on Filters flips its header to open but its body stays hidden'),
    # KEEPS CHECKLIST (2026-10-07): the hero's amber broker line, the PARITY MISMATCH / FILLS BEHIND BACKTEST chips, the System fold's host line, the Account
    # fold's share check, the candle layers of the trade panel's chart, and a netted Webull attempt
    ('broker-made-line-gone',
     "const brokerLine=(brokerInfo&&brokerInfo.book_only_count>0)?(",
     "const brokerLine=(false&&brokerInfo&&brokerInfo.book_only_count>0)?(",
     "the hero's amber 'broker made $X of that (N book-only trades excluded)' line is never drawn"),
    ('broker-made-wrong-figure',
     "broker made '+qeMoney(brokerInfo.broker_net)+' of that ('",
     "broker made '+qeMoney(brokerInfo.book_net)+' of that ('",
     "the hero's broker line quotes the book's net instead of what the broker made"),
    ('broker-made-line-at-zero',
     "brokerInfo.book_only_count>0)?('<div data-qbbroker style=\"color:var(--warn)\"",
     "brokerInfo.book_only_count>=0)?('<div data-qbbroker style=\"color:var(--warn)\"",
     "the hero's broker line is drawn although no trade is book-only"),
    ('broker-made-plural-wrong',
     "' book-only trade'+(brokerInfo.book_only_count===1?'':'s')+' excluded)",
     "' book-only trade'+'s'+' excluded)",
     "the hero's broker line says '1 book-only trades excluded'"),
    # re-anchored for board row 112 (11-20): the chip names the leg(s) behind and shows only for a WORSE running average
    ('fills-behind-chip-gone',
     "qbFillsChip=qbChipG(String(_short)",
     "qbFillsChip=''&&qbChipG(String(_short)",
     'the hero never shows FILLS BEHIND BACKTEST'),
    ('fills-behind-chip-always',
     "if(_bad.length||_brd){",
     "if(true){",
     'the hero shows FILLS BEHIND BACKTEST whenever the box sends a broker parity summary, flag up or not, better or worse'),
    ('parity-chip-gone',
     "if(parFailedForHero>0)chips.push(qbChipG(parFailedForHero+' PARITY MISMATCH'+(parFailedForHero===1?'':'ES'),'var(--attn-red)'));",
     '',
     'the hero never shows PARITY MISMATCH'),
    ('parity-chip-at-zero',
     "if(parFailedForHero>0)chips.push(",
     "if(parFailedForHero>=0)chips.push(",
     'the hero shows 0 PARITY MISMATCHES when nothing mismatched'),
    ('parity-chip-plural-wrong',
     "(parFailedForHero===1?'':'ES')",
     "''",
     'the hero says 2 PARITY MISMATCH (no -ES) for several'),
    ('host-line-gone',
     "+modeRow+lossRow+qbDipRailHtml+sizeRow+hostRow+lastRow;",
     "+modeRow+lossRow+qbDipRailHtml+sizeRow+lastRow;",
     "the System fold has no 'Running on <host> . one-computer check' line"),
    ('host-name-unknown',
     "(hostTxt||'an unknown computer')",
     "('an unknown computer')",
     "the System fold names no computer ('an unknown computer') although the box sent its host"),
    ('lease-check-always-ok',
     "const leaseOk=BR.lease_ok_to_send!==false;",
     "const leaseOk=true;",
     "the System fold's one-computer check reads OK while another computer holds the lease"),
    ('share-check-word-wrong',
     "+(QPOSLIVE.mismatch?'<b>MISMATCH</b>",
     "+(false?'<b>MISMATCH</b>",
     "the Account fold's share check says OK when Webull and the legs disagree"),
    ('share-check-attr-swapped',
     "(QPOSLIVE.mismatch?'mismatch':'ok')",
     "(QPOSLIVE.mismatch?'ok':'mismatch')",
     "the Account fold's share check is tagged ok when it mismatches, and the reverse"),
    ('share-check-counts-swapped',
     "'Webull holds '+bw+' &middot; legs sum to '+lw",
     "'Webull holds '+lw+' &middot; legs sum to '+bw",
     "the Account fold's share check swaps the Webull share count and the legs' sum"),
    ('netted-mark-gone',
     "if(k==='netted')put('wb_netted',a.t,px!=null?px:ref,'diamond',",
     "if(false)put('wb_netted',a.t,px!=null?px:ref,'diamond',",
     'a netted Webull attempt draws no diamond on the chart'),
    ('netted-label-wrong',
     "'diamond','no Webull order - netted against another leg'+(px!=null?",
     "'diamond','netted'+(px!=null?",
     "the diamond of a netted attempt is not titled 'no Webull order - netted against another leg'"),
    ('netted-legend-row-gone',
     "if(k==='netted'){rows.push(item('diamond',",
     "if(k==='netted'){return;rows.push(item('diamond',",
     'the legend under the chart has no row for a netted Webull attempt'),
    ('signal-layer-gone',
     "if(mk.signal&&mk.signal.t)sigBar('signal',mk.signal.t,'signal bar');",
     '',
     'the signal bar is never outlined on the chart'),
    ('fill-layer-gone',
     "if(mk.bt_in)put('bt_in',mk.bt_in.t,num(mk.bt_in.px),'ring','backtest fill '+(num(mk.bt_in.px)!=null?num(mk.bt_in.px).toFixed(2):''),-1);",
     '',
     'the backtest fill ring is never drawn on the chart'),
    ('fill-layer-wrong-shape',
     "'ring','backtest fill '",
     "'tick','backtest fill '",
     "the backtest fill is drawn as the book's tick instead of its own ring"),
    ('book-layer-gone',
     "if(mk.book_in)put('book_in',mk.book_in.t,num(mk.book_in.px),'tick','book fill '+(num(mk.book_in.px)!=null?num(mk.book_in.px).toFixed(2):''),0);",
     '',
     'the book fill tick is never drawn on the chart'),
    ('book-out-mark-gone',
     "if(mk.book_out)put('book_out',mk.book_out.t,bOut,'sq-open','book exit '+(bOut!=null?bOut.toFixed(2):''),0,true);",
     '',
     'the book exit square is never drawn on the chart'),
    ('attempt-layer-gone',
     "(mk.wb_in||[]).forEach(a=>att(a,false));",
     '',
     'the Webull entry attempt is never drawn on the chart'),
    ('attempt-exit-gone',
     "(mk.wb_out||[]).forEach(a=>att(a,true));",
     '',
     'the Webull exit attempt is never drawn on the chart'),
    # MANAGER #87 d (2026-10-09): the box's shadow_trades block feeds the Shadow - not counted fold and nothing else
    ('shadow-trades-not-read',
     "const qbShB=(QE.shadow_trades&&typeof QE.shadow_trades==='object'",
     "const qbShB=(QE.shadow_trades_x&&typeof QE.shadow_trades==='object'",
     "the board never reads the box's shadow_trades block, so the Shadow fold stays empty"),
    ('shadow-trades-in-account',
     "const trades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t));",
     "const trades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t)).concat(" + (_SH_AS_ROWS % 'x.leg') + ");",
     "the shadow block's closed trades are added to the board's trades (the account number, chart, tiles, calendar, list, CSV)"),
    ('shadow-trades-in-calendar',
     "const qbCalDays=ledgerCalDays(qbRangeTrades,{pnl:qePnlOf,day:qeTradeDate});",
     "const qbCalDays=ledgerCalDays(qbRangeTrades.concat(qbShRangeClosed),{pnl:qePnlOf,day:t=>t.exitDate||qeTradeDate(t)});",
     "the shadow block's trades are added into the calendar's days and month total"),
    ('shadow-trades-in-list-total',
     "const fg=qbRangeFigs(qbRangeTrades.filter(t=>qbFamOf(t.leg)===key));",
     "const fg=qbRangeFigs(qbRangeTrades.concat(qbShRangeClosed.map(t=>Object.assign({},t,{leg:t.leg.split('_')[0]}))).filter(t=>qbFamOf(t.leg)===key));",
     "the shadow block's trades are added into their family's BOOK row (NOISE #422 into NOISE #382)"),
    ('shadow-trades-in-chart',
     "const chrono=qbRangeTrades.slice().sort((a,b)=>tsOf(a)<tsOf(b)?-1:tsOf(a)>tsOf(b)?1:0);",
     "const chrono=qbRangeTrades.concat(" + (_SH_AS_ROWS % 'x.leg') + ").sort((a,b)=>tsOf(a)<tsOf(b)?-1:tsOf(a)>tsOf(b)?1:0);",
     "the shadow block's trades are drawn into the equity chart"),
    ('shadow-trades-in-trade-list',
     'const qbAllVm=qbRangeTrades.map(qbVm);',
     "const qbAllVm=qbRangeTrades.concat(" + (_SH_AS_ROWS % "String(x.leg).split('_')[0]") + ").map(qbVm);",
     "the shadow block's trades are drawn in the trade list and counted in it"),
    ('shadow-trades-in-csv',
     'window._qeTradesForExport=(qbAsc?qbMatchedVm.slice().reverse():qbMatchedVm).map(v=>v._t);',
     "window._qeTradesForExport=qbMatchedVm.map(v=>v._t).concat(" + (_SH_AS_ROWS % 'x.leg') + ");",
     "the CSV carries the shadow block's trades"),
    ('shadow-seed-tag-missing',
     "tag:seeded?'<span class=\"qbx-sh-seed\"",
     "tag:false?'<span class=\"qbx-sh-seed\"",
     "a trade carried from the leg's cold-start seed loses its 'carried from seed' tag"),
    ('shadow-open-line-missing',
     "(s.open.length?'<span data-qbshopen=\"1\">'",
     "(false?'<span data-qbshopen=\"1\">'",
     "a shadow leg's open trade has no open line ('1 open, long since 09-28 @ 738.03')"),
    ('shadow-enguq-not-first',
     "qbShLegs.sort((a,b)=>qbShRank(a)-qbShRank(b));",
     "",
     "ENGU-Q #335 is no longer the Shadow fold's first row (the box lists it after the NOISE #422 lines)"),
    ('shadow-hover-no-live-order',
     "if(lv){const rec=qePnlOf(lv)",
     "if(false){const rec=qePnlOf(lv)",
     "ENGU-Q's hover no longer says the live Webull order for this signal was flattened 09-28 15:59"),
    ('shadow-open-counted-as-trade',
     "const qbShClosed=qbShTr.filter(t=>!t.open&&t.pnl_record!==null&&t.exitDate);",
     "const qbShClosed=qbShTr.filter(t=>t.pnl_record!==null||t.open);",
     "an open shadow trade is counted as a closed $0 trade in its row"),
    ('shadow-dedupe-lost',
     "const shOld=qbShadowRange.filter(t=>!qbShIds.has(String((t&&t.trade_id)||'')));",
     "const shOld=qbShadowRange;",
     "a trade the block carries is shown twice (once more from a trades_all row flagged shadow)"),
    ('shadow-old-path-lost',
     "shOld.forEach(t=>shGet(qeTradeLegName(t),null).closed.push(t));",
     "",
     "trades_all rows flagged shadow (the older path) no longer reach the fold's figures"),
    ('shadow-range-ignored',
     "const qbShRangeClosed=qbRange?ledgerInRange(qbShClosed,qbRange):qbShClosed;",
     "const qbShRangeClosed=qbShClosed;",
     "the shadow rows count every block trade whatever range is chosen"),
    ('shadow-sub-line-words',
     "'<span>shadow &middot; no orders &middot; not counted</span></span>'",
     "'<span>shadow &middot; no orders</span></span>'",
     "a shadow row's sub-line no longer says it is not counted"),
    ('shadow-capped-note-missing',
     "+(qeFin(qbShB.capped)>0?' Only the newest '",
     "+(false?' Only the newest '",
     "the fold no longer says the box left older shadow trades out"),
    ('shadow-error-note-missing',
     "+(qbShB.error?' The box sent no shadow trades this time ('",
     "+(false?' The box sent no shadow trades this time ('",
     "the fold no longer says why the box sent no shadow trades"),
    ('shadow-open-with-block',
     "fold:true,open:qbShadowOpen,count:null,",
     "fold:true,open:qbShadowOpen||qbShTr.length>0,count:null,",
     "the Shadow fold opens by itself when the box sends shadow trades (the phone list grows)"),
    # HOLD OVERNIGHT (owner GO 2026-10-09, MANAGER #106): ENGU-Q's lot held past the close is never an alarm
    ('held-chip-reads-open',
     "txt=(nOpen>0?('WEBULL '+nOpen+(allHeld?' HELD':' OPEN')):'WEBULL FLAT')",
     "txt=(nOpen>0?('WEBULL '+nOpen+' OPEN'):'WEBULL FLAT')",
     'the top bar chip reads WEBULL 1 OPEN after the close for a lot held overnight on purpose'),
    ('held-chip-in-session',
     "const allHeld=nOpen>0&&!F.inSession&&",
     "const allHeld=nOpen>0&&",
     'the top bar chip reads HELD in the session, when the held lot is an open trade like any other'),
    ('held-tag-missing',
     "+(heldOne?('<span class=\"qbx-lg-pill\" data-qbheldpill=\"'+key+'\"",
     "+(false?('<span class=\"qbx-lg-pill\" data-qbheldpill=\"'+key+'\"",
     "ENGU-Q's row has no HELD tag beside its side pill"),
    ('held-tag-red',
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:var(--warn);margin-left:4px\">HELD</span>",
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:var(--attn-red);margin-left:4px\">HELD</span>",
     'the HELD tag is drawn red, as an alarm'),
    ('held-line-missing',
     "const heldLineHtml=heldOne?(",
     "const heldLineHtml=false?(",
     "ENGU-Q's row has no held line with its gap"),
    ('held-gap-dropped',
     "heldGap=qbHeldGapTxt(heldOne);",
     "heldGap=null;",
     "the held lot's overnight gap is never shown, even after the open set it"),
    ('held-row-line-missing',
     "const heldLineHtml=heldOne?(",
     "const heldLineHtml=(false&&heldOne)?(",
     "the strategy row's more body does not name the lot held overnight"),
    ('hero-held-note-back',
     "note:(sinceLabel?('<div>'+sinceLabel+'</div>'):'')||undefined});",
     "note:(sinceLabel?('<div>'+sinceLabel+'</div>'):'')+'<div data-qbheldnote=\"DIP\">DIP #424 held overnight</div>'});",
     'the hero names the held lot again (that line belongs in the strategy row)'),
    ('broker-line-not-folded',
     "+'<!--QBSTX-->'+brokerLine+'</div>';",
     "+'<!--QBSTX-->'+'</div>'+brokerLine;",
     "the broker line sits in the open under the status line, not inside its fold (v91.75; was behind 'details')"),
    ('hero-qualifier-missing',
     "+LEDGER_NET_EQUITY_WORD+'</span>')",
     "+''+'</span>')",
     "the big number carries no small 'net equity' word"),
    ('hero-qualifier-wrong',
     "+LEDGER_NET_EQUITY_WORD+'</span>')",
     "+'closed + open'+'</span>')",
     "the big number says 'closed + open' again instead of 'net equity'"),
    ('hero-open-line-missing',
     "?('<span class=\"hm-suffix\">unrealized </span>'+(ov!=null?(",
     "?('<span class=\"hm-suffix\">unrealized </span>'+(false?(",
     "the line under the big number has no 'unrealized' figure while lots are held"),
    # owner 10-31 15:30: the words are 'unrealized' / 'realized', no 'flat' word, no FLAT pill, the run number is a link, the params note, the
    # OPEN group at the top of the trade list
    ('hero-open-word-old',
     "?('<span class=\"hm-suffix\">unrealized </span>'+(ov!=null?(",
     "?('<span class=\"hm-suffix\">open </span>'+(ov!=null?(",
     "the line under the big number says 'open' instead of 'unrealized'"),
    ('hero-flat-word-back',
     "            +(rangeInfo.openWho?'<span class=\"hm-suffix\"> &middot; '+rangeInfo.openWho+'</span>':''))\r\n          :'';",
     "            +(rangeInfo.openWho?'<span class=\"hm-suffix\"> &middot; '+rangeInfo.openWho+'</span>':''))\r\n          :'<span class=\"hm-suffix\" data-qbheroflat>flat</span>';",
     "the hero says 'flat' again when nothing is held"),
    ('hero-cash-word-back',
     "('<span class=\"hm-suffix\" data-qbrealword>realized </span>",
     "('<span class=\"hm-suffix\" data-qbrealword>cash </span>",
     "the closed-trades line says 'cash' instead of 'realized'"),
    ('row-flat-pill-back',
     "const badge=p?(p.side==='long'?'LONG':'SHORT'):'';",
     "const badge=p?(p.side==='long'?'LONG':'SHORT'):'FLAT';",
     'a flat strategy row carries a FLAT pill again'),
    ('row-run-link-missing',
     "row:{key:key,name:label+' '+qbRunLinkHtml(qeLegShortTag(key,runNo)),",
     "row:{key:key,name:label+' '+qeLegShortTag(key,runNo),",
     "a strategy row's run number is plain text, not a link to the run's report"),
    # re-anchored 2026-11-08: the row's tag line has no moreTag (r2 step 7 folded it away), and the
    # mutant's point moved with the check above it - dropping the tag now loses the sentence that says
    # a leg's values match NO row of its run's grid, which the name cannot say.
    # re-anchored 2026-11-08 (final spec): the parameter set left the collapsed row for the
    # expander, so the mutant drops it from THERE - the sentence about a leg whose values match no
    # row of its run's saved grid is the thing that must never go quiet, wherever it is said.
    ('row-params-note-missing',
     "+ledgerMsRow('Parameter set',qbLegSetFactHtml(key,runNo));",
     ";",
     "a strategy row stops saying its values match no row of the run's saved grid"),
    ('row-sub-hidden-on-phone',
     ".qbx-side .lg-row-sub{display:block;white-space:normal;overflow:visible;text-overflow:clip;line-height:1.4}",
     ".qbx-side .lg-row-sub{white-space:normal;overflow:visible;text-overflow:clip;line-height:1.4}",
     'the trades / win rate line under the name is hidden on a phone'),
    ('open-rows-not-on-top',
     "afterBar:qbOpenBlock,dayHeaders:true,dayCol:true,ghost:v=>!!v._ghost&&!v._shRow,",
     "dayHeaders:true,dayCol:true,ghost:v=>!!v._ghost&&!v._shRow,",
     'the open positions are not an OPEN group at the top of the trade list'),
    ('hero-open-not-under-number',
     "under:openLine?('<span data-qbheroopenline title=",
     "note2:openLine?('<span data-qbheroopenline title=",
     'the open / flat line is not directly under the big number (the hero has no under line)'),
    ('hero-cash-line-no-closed-word',
     "+'<span class=\"hm-suffix\"> &middot; closed trades &middot; '+((rangeInfo&&rangeInfo.rangeWord)||'all time')+'</span>');",
     "+'<span class=\"hm-suffix\"> &middot; '+((rangeInfo&&rangeInfo.rangeWord)||'all time')+'</span>');",
     "the cash line does not say 'closed trades'"),
    ('row-figs-under-number-again',
     "sub:qbFigsLine(fg)+todayTxt,",
     "sub:'',value2:qbFigsLine(fg)+todayTxt,",
     'the trades / win rate line is not under the strategy name'),
    ('warn-token-same-as-yellow',
     "  --attn-red:#ff5c5c;--attn-amber:#ffb020;--attn-ok:#35d07f;--warn:#ff8a3d;",
     "  --attn-red:#ff5c5c;--attn-amber:#ffb020;--attn-ok:#35d07f;--warn:#f5c842;",
     'the warning token is the same gold as --yellow (a warning looks like DIP\'s line)'),
    ('warn-token-grey-on-mono',
     "--warn:#ff8a3d/*mono*/",
     "--warn:#999999/*mono*/",
     'under MONO the warning token is the same grey as --yellow'),
    ('keel-warn-not-a-pill',
     "<span class=\"lg-warn-pill\" data-qbkeelwarn=\"",
     "<span class=\"\" data-qbkeelwarn=\"",
     'the KEEL warning is plain text, not an outlined pill in the warning token'),
    ('held-tag-grey',
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:var(--warn);margin-left:4px\">HELD</span>",
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:var(--text4);margin-left:4px\">HELD</span>",
     'the HELD tag is grey, not in the warning token'),
    ('hatch-hover-not-plain',
     "bands.push({i:i,title:String(p.date).slice(5)+': '+why.join('; ')",
     "bands.push({i:i,title:'Data caveat - '+p.date+' - '+why.join('; ')",
     "a hatched day's hover does not start with the day and the caveat in plain words"),
    ('hatch-key-no-explainer',
     "hatched = a day with a data caveat (a book-only trade, a tape-priced exit or a failed parity check); hover the column to see which; its trades still count",
     "hatched = a data caveat day; its trades still count",
     "the key's 'hatched =' text does not explain the caveat kinds"),
    ('row-open-line-missing',
     "value3:legOpenPnl!=null?('<span data-qbrowopen=",
     "value3:false?('<span data-qbrowopen=",
     "a strategy row that holds lots has no 'open ... lots' line under its number"),
    ('row-open-not-headline-source',
     "const legOpenPnl=(qbOpenByFam[key]&&qbOpenByFam[key].priced)?qbOpenByFam[key].pnl:null;",
     "const legOpenPnl=(qbOpenByFam[key]&&qbOpenByFam[key].priced)?Math.round(qbOpenByFam[key].pnl*1.07*100)/100:null;",
     "a strategy row's open figure is not the headline's own (the two disagree)"),
    ('total-line-not-text-colour',
     "totalColor:'var(--text)',lineOpacity:0.85,lineWidth:1.4,",
     "lineOpacity:0.85,lineWidth:1.4,",
     "the chart's total line is green / red again instead of the page's text colour (the one solid line)"),
    ('row-more-word-missing',
     "'+(legOpenNow?'less &#9652;':'more &#9662;')+'</span>'",
     "'+''+'</span>'",
     "a strategy row has no 'more' word (its extras have no visible way in)"),
    ('held-stop-caption-silent',
     "if(!ks.length&&!tg)return '';",
     "if(true)return '';",
     "the daily stop's caption does not say a held lot counts from the open and its gap is not counted"),
    ('held-pending-silent',
     "+(qbHeldPendTxt(heldOne)?(' &middot; '+qbHeldPendTxt(heldOne)):'')",
     "+''",
     "a held lot whose exit waits for the open does not say it sells at the 09:30 open"),
    ('held-acct-words-missing',
     "+(qbHeld[l.leg]?(' &middot; <span data-qbacctheld=",
     "+(false?(' &middot; <span data-qbacctheld=",
     'the Account position line does not say the lot is held overnight'),
    ('held-today-whole-move',
     "const heroTodayVal=qeTodayRealized+openMarkPnl-qbHeldCarry;",
     "const heroTodayVal=qeTodayRealized+openMarkPnl;",
     "the hero's today line counts a carried lot's whole move since its entry, not from the prior close"),
    ('held-acct-sum-open',
     "parts.push(nh>=nf?(nf+' held overnight')",
     "parts.push(false?(nf+' held overnight')",
     "the Account fold's header counts the held lot as open"),
    ('held-today-closed-carry',
     "return s;},0)+((QE.today&&qeFinRec(QE.today.held_carry_usd))||0);",
     "return s;},0);",
     "the hero's today line jumps by a held trade's earlier days' P&L on the day it sells"),
    ('held-scrub-today-jumps',
     "+(i===n-1&&p.date===qeBoxDay?((atNow?openMarkPnl:0)-qbHeldCarry):0))*100)/100:0;",
     "+(atNow&&p.date===qeBoxDay?openMarkPnl:0))*100)/100:0;",
     "a scrub to the chart's last point counts a held lot's earlier days in the today line (it moves when the mouse comes in)"),
    # MANAGER #108 (2026-10-09): the DIP #424 shadow legs -- names with their run number, order by family, several open trades at once
    ('shadow-dip-name-raw',
     "const qbShLegName=k=>{k=String(k||'');",
     "const qbShLegName=k=>{return String(k||'');",
     "the shadow legs show their raw keys (DIP_424K, NOISE_422_PLAIN), not 'DIP #424.50 keel' / 'NOISE #422.26'"),
    ('shadow-dip-fixed-size-missing',
     "DIP_424F:{name:'DIP #424 fixed 1.245',mode:'fixed',",
     "DIP_424F:{name:'DIP #424 fixed 1.245',",
     "the fixed DIP #424 leg loses its mode word ('DIP #424.25 raw', not 'DIP #424.25 fixed')"),
    ('shadow-family-order-lost',
     "const qbShRank=k=>/^ENGUQ/i.test(k)?0:/^NOISE/i.test(k)?1:/^DIP/i.test(k)?2:3;",
     "const qbShRank=k=>/^ENGUQ/i.test(k)?0:1;",
     "ENGU-Q stays first but a box that lists DIP #424 first puts it above the NOISE #422 lines"),
    ('shadow-dip-before-noise',
     "const qbShRank=k=>/^ENGUQ/i.test(k)?0:/^NOISE/i.test(k)?1:/^DIP/i.test(k)?2:3;",
     "const qbShRank=k=>/^ENGUQ/i.test(k)?0:/^NOISE/i.test(k)?2:/^DIP/i.test(k)?1:3;",
     "the DIP #424 rows are drawn above the NOISE #422 lines"),
    ('shadow-open-several-newest',
     "const srt=os.slice().sort((a,b)=>by(a)<by(b)?-1:by(a)>by(b)?1:0),t=srt[0];",
     "const srt=os.slice().sort((a,b)=>by(a)<by(b)?1:by(a)>by(b)?-1:0),t=srt[0];",
     "a leg holding several trades dates its open line from the newest entry ('3 open, long since 10-05'), not the oldest"),
    ('shadow-open-several-one-pnl',
     "ledgerSigned(u.reduce((s,v)=>s+v,0))",
     "ledgerSigned(u[0])",
     "a leg holding several trades shows one trade's open P&L, not their sum"),
    ('shadow-open-several-entry-px',
     "+(one&&t.ep!==null?' @ '+t.ep.toFixed(2):'')",
     "+(t.ep!==null?' @ '+t.ep.toFixed(2):'')",
     "a leg holding several trades prints one trade's entry price as if it were the leg's ('3 open, long since 10-01 @ 742.51')"),
    ('shadow-dip-note-missing',
     "+(qbShInfo(s.lk)?window.legText(qbShInfo(s.lk).note):'')",
     "",
     "the DIP #424 rows' hover no longer says each trade is decided on a daily close and entered at the next session's 09:30 open"),
    # DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115): seven one-lot exec legs are ONE strategy; held lots never an alarm; its own rail
    # beside the daily stop, never inside it or counted in it
    ('dip-split-rows',
     "QE_LEGS.forEach(([key,label,color,runNo,caveat])=>{",
     "QE_LEGS.filter(l=>l[0]!=='DIP').concat(qbDipLegs.map(k=>[k,'DIP '+qbDipMech({leg:k}),'var(--yellow)','#424',null])).forEach(([key,label,color,runNo,caveat])=>{",
     'DIP #424 is drawn as seven BOOK rows, one per exec leg, not one row for the family'),
    ('dip-family-raw-legs',
     "const qbFamOf=k=>qbLegFamily(QE,k);",
     "const qbFamOf=k=>String(k==null?'':k);",
     "the board reads each DIP exec leg as a strategy of its own: no DIP #424 row, chip or Account line, the raw legs (DIP_RSI ...) show"),
    ('dip-row-always',
     "if(key==='DIP'&&!qbDipLegs.length)return;",
     "",
     'a DIP #424 BOOK row is drawn on a doc whose box does not trade DIP'),
    ('dip-lots-wrong',
     "const lv=live.length?{side:side(live),shares:sum(live,l=>l.shares),lots:live.length,",
     "const lv=live.length?{side:side(live),shares:sum(live,l=>l.shares),lots:new Set(live.map(l=>l.entry_px)).size,",
     "DIP #424's lots are counted by entry price (3 lots), not one per exec leg (7)"),
    ('dip-held-tag-amber',
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:var(--warn);margin-left:4px\">HELD</span>",
     "data-qbheldpill=\"'+key+'\" title=\"'+heldTip+'\" style=\"color:'+(key==='DIP'?'var(--attn-amber)':'var(--warn)')+';margin-left:4px\">HELD</span>",
     "DIP #424's HELD tag is drawn amber, as an alarm"),
    ('dip-acct-held-red',
     "+(H?(' &middot; <span data-qbacctheld=\"DIP\">'",
     "+(H?(' &middot; <span data-qbacctheld=\"DIP\" style=\"color:var(--attn-red)\">'",
     "the Account draws DIP #424's held lots red, as an alarm"),
    ('dip-gap-words',
     "(key==='DIP'?'outside the rails':'not in the daily stop')",
     "'not in the daily stop'",
     "DIP #424's held line says its gap is out of the daily stop, not outside both rails"),
    ('dip-acct-every-lot',
     "legs.filter(l=>!(l&&qbIsDipLeg(l.leg))||l===dipFirst)",
     "legs.filter(l=>!!l)",
     "the Account lists DIP #424's lots one by one (9 position lines, not 3)"),
    ('dip-top-chip-lots',
     "const nOpen=openKeys.map(k=>qbLegFamily(QE,k)).filter((f,i,a)=>a.indexOf(f)===i).length;",
     "const nOpen=openKeys.length;",
     "the top bar chip counts DIP #424's lots one by one (WEBULL 9 OPEN), not strategies"),
    ('dip-mechanism-cut-on-phone',
     "@container qbtl (max-width:800px){.qbx-tl .qbx-mech{display:block;font-size:10px;line-height:1.2;color:var(--text4)}.qbx-tl .qbx-mech-sep{display:none}}",
     "",
     "a phone's DIP trade row keeps the mechanism on the name's line, so the cell cuts it ('DIP #424 \u00b7 GA...')"),
    ('dip-trade-row-no-mechanism',
     "const mc=(f&&k==='DIP')?qbDipMech(t):'';",
     "const mc='';",
     "a DIP trade row no longer names its mechanism ('DIP #424', not 'DIP #424 \u00b7 RSI')"),
    ('dip-chip-matches-leg',
     "return qbFamOf(v._t.leg)===qbChipSel;",
     "return v._t.leg===qbChipSel;",
     "the DIP chip matches the exec leg key, so it keeps none of DIP #424's trades"),
    ('dip-counted-in-stop',
     'const stopPnl=qeStopIn!==null?qeStopIn:Math.round((todayPnl-qbDipStopOut)*100)/100;',
     'const stopPnl=qeStopIn!==null?qeStopIn:Math.round(todayPnl*100)/100;',
     "the daily stop's estimate counts DIP #424's lots (DIP is not in the $400 stop)"),
    ('dip-held-in-stop-caption',
     "const hAll=Object.keys(qbHeld),ks=hAll.filter(k=>!qbIsDipLeg(k)),",
     "const hAll=Object.keys(qbHeld),ks=hAll,",
     "the daily stop's caption speaks of DIP #424's held lots and their gap (DIP is not in the $400 stop)"),
    ('dip-rail-in-stop-bar',
     "(stopTripped?' \u00b7 stopped for the day':' \u00b7 '+dllStopShort)+'</div></div>';",
     "(stopTripped?' \u00b7 stopped for the day':' \u00b7 '+dllStopShort)+'</div>'+qbDipRailHtml+'</div>';",
     "DIP #424's own rail is drawn inside the daily stop's block"),
    ('dip-rail-missing',
     "const qbDipRailHtml=(!qbDipLegs.length&&!qbDipRail.trip)?'':(",
     "const qbDipRailHtml=true?'':(",
     "DIP #424's own rail is not shown beside the daily stop"),
    ('dip-rail-figure-ignored',
     "used:ri!==null?Math.round(Math.abs(Math.min(0,ri))*100)/100:null,",
     "used:null,",
     "DIP #424's rail line never shows the rail's own figure today (today.dip_rail_input)"),
    ('dip-rail-never-resets',
     "blocking:!!(until&&until>=(QF.todayNY||ledgerTodayNY()))};})();",
     "blocking:!!until};})();",
     "a DIP #424 rail hit keeps pausing its entries after the next session (it never resets)"),
    # NEXT TRADE (item 53): the next-trade lines, their lists and the Rails TOTAL CAP row
    ('next-shows-wanted',
     "const nSent=L.sent;",
     "const nSent=L.wanted;",
     "the next-trade line prints the shares a leg wants, not the shares the 85-share cap lets it send"),
    ('next-prefix-dropped',
     "const ifTxt='If it fires at the '+dc+' close: ';",
     "const ifTxt=dc+' close: ';",
     "the next-trade line no longer says 'If it fires at the HH:MM close'"),
    ('next-throws-when-missing',
     "const qbNT=(QE.next_trade&&typeof QE.next_trade==='object'&&QE.next_trade.legs&&typeof QE.next_trade.legs==='object')?QE.next_trade:null;",
     "const qbNT=(QE.next_trade.legs&&typeof QE.next_trade.legs==='object')?QE.next_trade:null;",
     "a doc with no next_trade block throws (the board must draw nothing then)"),
    ('next-shown-in-trade',
     "const qbNextHtml=qbNextLegHtml(key,key==='DIP'||(!p&&!liveLeg),legTradesArr,label);",
     "const qbNextHtml=qbNextLegHtml(key,true,legTradesArr,label);",
     "a leg in a trade still shows the size of its next trade"),
    ('next-stale-not-grey',
     "const nGrey=QF.stale||(key!=='DIP'&&(qbNTold||L.status==='error'));",
     "const nGrey=false;",
     "the next-trade line is not greyed on a silent box or when the engine sent no new bar"),
    ('next-expander-forgets',
     "const qbNextOpenMap=window._qbNextOpen||(window._qbNextOpen={});",
     "const qbNextOpenMap=(window._qbNextOpen={});",
     "an opened next-trade list shuts again on every redraw"),
    ('cap-row-missing',
     "+((qbNT&&qbNT.cap&&qeFinRec(qbNT.cap.cap)!==null)?(",
     "+((false)?(",
     "the Rails fold has no TOTAL CAP (ALL LEGS) row"),
    ('dip-fits-ignores-cap',
     "const dWf=fin(L.webull_fit);",
     "const dWf=fin(L.book_fit);",
     "DIP #424's line counts the lots its own cap fits, not the lots Webull's room under the 85-share cap fits"),
    ('max-loss-uses-wanted',
     "const mSh=L.sent;",
     "const mSh=L.wanted;",
     "the planned loss at the stop counts the shares wanted, not the shares sent"),
    ('last5-raw-leg',
     "const qbNextHtml=qbNextLegHtml(key,key==='DIP'||(!p&&!liveLeg),legTradesArr,label);",
     "const qbNextHtml=qbNextLegHtml(key,key==='DIP'||(!p&&!liveLeg),trades.filter(t=>t.leg===key),label);",
     "the Last 5 trades list matches the raw exec leg key (DIP #424's lots are DIP_RSI ..., so its list is empty)"),
    ('stop-left-counts-dip',
     "if(LS)rows.push(['Daily stop left',(key==='DIP')?(",
     "if(LS)rows.push(['Daily stop left',(false)?(",
     "DIP #424's next-trade list counts it in the $400 daily stop (the breaker's figure; DIP is not in it)"),
    ('next-mono-hue',
     "const nCol=nGrey?'var(--text4)':'var(--text3)';",
     "const nCol=nGrey?'var(--text4)':'var(--attn-amber)';",
     "the next-trade line is drawn in a hue (amber keeps its hue in MONO; --blue would not)"),
    ('next-offsession-ignored',
     "const qbNTlive=QF.inSession&&qbNTtoday;",
     "const qbNTlive=true;",
     "after the close the next-trade line still words the last bar's size, not the next session's"),
    ('next-blocks-pairs-only',
     "const c=Array.isArray(b)?b[0]:(b&&b.code),sc=Array.isArray(b)?b[1]:(b&&b.scope);",
     "const c=Array.isArray(b)?b[0]:null,sc=Array.isArray(b)?b[1]:null;",
     "a block the box sends as a {code, scope} map is not read (only a [code, scope] pair is), so the kill switch goes unsaid"),
    ('next-send-ignored',
     "if(sendBlk&&!L.refused&&(",
     "if(false&&(",
     "a line that names a size never says the lot is book only while Webull would not get the order"),
    ('orb-note-says-bar-checked',
     "const note=mx=>'<br>Planned, at the stop. '+(isN?",
     "const note=mx=>'<br>Planned, at the stop. '+(true?",
     "ORB's planned loss reads NOISE's note (a stop set from the fill, not checked on the bar it fills on)"),
    ('dip-maxloss-no-rail',
     "else if(key==='DIP')rows.push(['Max loss, next trade',(",
     "else if(false)rows.push(['Max loss, next trade',(",
     "DIP #424's next-trade list has no Max loss row (no price stop: its own daily rail and its worst lot)"),
    # review 2026-10-25: the keyboard, the states no variant drew, the order of the Last 5, ORB's stop mode, an estimate from an earlier day
    ('next-kbd-dead',
     "el.onclick=flip;el.onkeydown=e=>{if(e.key==='Enter'||e.key===' ')flip(e);};});",
     "el.onclick=flip;});",
     "Enter and Space on a next-trade header do nothing (the list opens to a mouse or a tap only)"),
    ('next-no-tabindex',
     "data-qbnextx=\"'+key+'\" role=\"button\" tabindex=\"0\" aria-expanded=",
     "data-qbnextx=\"'+key+'\" aria-expanded=",
     "a next-trade header is not a button in the tab order (no role, no tabindex)"),
    ('next-kbd-focus-lost',
     "if(kb){const h=document.querySelector('[data-qbnextx=\"'+nk+'\"]');",
     "if(false){const h=document.querySelector('[data-qbnextx=\"'+nk+'\"]');",
     "after Enter / Space the redraw drops the focus to the page, not back on the header"),
    ('next-error-not-grey',
     "const nGrey=QF.stale||(key!=='DIP'&&(qbNTold||L.status==='error'));",
     "const nGrey=QF.stale||(key!=='DIP'&&(qbNTold));",
     "the line of a failed engine preview is not greyed"),
    ('next-send-on-refused',
     "if(sendBlk&&!L.refused&&(",
     "if(sendBlk&&(",
     "a refused line (the cap full) still says the lot opens book only"),
    ('next-pending-line-broken',
     "sum='Opening range sets at 09:40'+(nSent!=null?",
     "sum='Opening range sets at 09:45'+(nSent!=null?",
     "ORB's line before its opening range is set names the wrong time"),
    ('next-capfull-line-broken',
     "sum=ifTxt+'refused - the '+capTxt+' is full ('",
     "sum=ifTxt+capTxt+' is full ('",
     "a leg refused by the full cap no longer says it is refused"),
    ('next-last5-reversed',
     "const l5=famTrades.slice(0,5).map(",
     "const l5=famTrades.slice(0,5).reverse().map(",
     "the Last 5 trades list runs oldest first"),
    ('next-late-line-broken',
     "sum='No new '+label+' entries today (last entry '+lastE+')';",
     "sum='No new '+label+' entries today';",
     "a leg past its last entry time no longer says when that was"),
    ('orb-note-always-resting',
     "const orbRest=!!(QE.orb_resting&&['stop','stop_target'].indexOf(QE.orb_resting.mode)>=0);",
     "const orbRest=true;",
     "ORB's planned loss and exit rule say its stop rests at Webull while the box's orb_resting.mode is log_only (no resting order is sent)"),
    ('orb-exit-says-resting',
     "if(exT&&!isN&&key!=='DIP')exT+=orbRest?",
     "if(exT&&!isN&&key!=='DIP')exT+=true?",
     "ORB's exit rule says its stop rests at Webull while nothing rests there (orb_resting.mode log_only)"),
    ('next-yday-not-old',
     "&&(qbNTtoday||(QF.nowMs-qbEtWallMs(QF.todayNY+' 09:35:00',QF.nowMs))>660000));",
     "&&qbNTtoday);",
     "in the session an estimate from an earlier day never greys and reads as today's range (an engine down since before the open)"),
    ('next-early-old',
     "(qbNTtoday||(QF.nowMs-qbEtWallMs(QF.todayNY+' 09:35:00',QF.nowMs))>660000)",
     "(qbNTtoday||true)",
     "an earlier day's estimate greys before today's first bar was even due"),
    ('next-feed-yday-ignored',
     "nFeed=QF.inSession&&(",
     "nFeed=qbNTlive&&(",
     "a stale feed goes unsaid on ORB / NOISE while the newest estimate is from an earlier day"),
    ('next-kill-offsession-ignored',
     "const nKill=qbNTblk('kill')||L.refused==='kill',",
     "const nKill=qbNTlive&&(qbNTblk('kill')||L.refused==='kill'),",
     "after the close ORB / NOISE give the next session's size while the kill switch is on"),
    ('orb-halfday-ignored',
     "&&qbCloseMins(ns)!==960)sum=",
     "&&false)sum=",
     "ORB's next-session line gives its fixed size for a 13:00 half day (ORB_R6 takes no trade then)"),
    ('exit-vwap-offsession',
     "if(isN&&!qbNTlive)exT=exT.replace(",
     "if(false)exT=exT.replace(",
     "outside the session NOISE's exit rule still quotes the last bar's VWAP as 'now'"),
    ('max-loss-dist-rounded',
     "' sh x '+dTxt(fin(o.stop_dist))+' = '",
     "' sh x '+qeMoney(o.stop_dist)+' = '",
     "NOISE's planned loss rounds the stop distance to cents, so shares x distance does not add up to the total shown"),
    ('next-body-not-grey',
     ".qbx-next-body{margin:4px 0 2px 18px;display:grid;gap:3px}",
     ".qbx-next-body{margin:4px 0 2px 18px;display:grid;gap:3px;color:var(--text3)}",
     "the rows a next-trade tap opens keep --text3 while the line greys (last-known figures on a silent box)"),
    ('last5-hue-when-grey',
     "(nGrey?'':ledgerCls(p))",
     "ledgerCls(p)",
     "the Last 5 trades keep their green / red while the next-trade block is grey"),
    # review 2 (2026-10-25): the Webull send rails no variant drew, the OCO resting mode, ORB's range at the doc's own precision
    ('next-send-leg-ignored',
     ".concat(key!=='DIP'&&L.send_block?[L.send_block]:[])",
     ".concat([])",
     "a leg's own Webull send block (Webull still holds it, or over Webull's per-strategy limit) never says the lot is book only"),
    ('next-broker-daily-on-dip',
     ".filter(b=>b.scope==='all'||(b.scope==='send_shared'&&key!=='DIP'))",
     ".filter(b=>b.scope==='all'||b.scope==='send_shared')",
     "Webull's own daily loss rail (ORB and NOISE only) is said on DIP #424's line too"),
    ('next-broker-daily-ignored',
     ".filter(b=>b.scope==='all'||(b.scope==='send_shared'&&key!=='DIP'))",
     ".filter(b=>b.scope==='all')",
     "Webull's own daily loss rail hit goes unsaid: the ORB and NOISE lines never say book only"),
    ('orb-oco-reads-stop',
     "QE.orb_resting.mode==='stop_target'?",
     "false?",
     "with ORB's stop and target resting at Webull as one OCO order (orb_resting.mode stop_target), the exit rule says the target closes at market"),
    ('orb-range-cents',
     "' (stop 2.5x the opening range of '+rTxt(fin(L.rng))+')'",
     "' (stop 2.5x the opening range of '+F2(L.rng)+')'",
     "ORB's planned loss rounds a half-cent opening range to cents, so 2.5x it is not the risk a share beside it"),
]

# MUTANT ANCHOR REFRESH (2026-11-21, MANAGER): 32 mutants had anchors on code the page has since rewritten (the selftest stopped
#   INCONCLUSIVE on the first). Each is re-pointed at the CURRENT text of the same code, breaking it the same way, or retired where the
#   thing it broke no longer exists by owner decision. Matching is newline-blind (the selftest compares LF to LF).
_MUTANT_REANCHOR = {
    'chart-not-drawn': ("if(window._qbLgChart){const lgw=content.querySelector('#qb-lg-chart');if(lgw){if(_lgDailyOn('qb'))ledgerDailyChart(lgw,window._qbLgChart.pts,{id:'qb'});else ledgerChartRender(lgw,window._qbLgChart);}}",
                        ""),
    'bare-leg-on-rows': ("return '<span class=\"qb-trade-leg\" title=\"the strategy (family, run.set and model word) that took this trade\">'",
                         None),
    'caveat-days-lost': ("bands.push({i:i,fix:fx,title:String(p.date).slice(5)+': '+(fx&&fxWhy?fxWhy:why.join('; '))+'. Day '+qeMoney(pts[e].v)+' from '+f.n+' trade'+(f.n===1?'':'s')+'; they still count.'});",
                         ""),
    'hatch-hover-not-plain': ("bands.push({i:i,fix:fx,title:String(p.date).slice(5)+': '+",
                              "bands.push({i:i,fix:fx,title:'Data caveat - '+p.date+' - '+"),
    'stats-book-pnl': ("ledgerStats(qbStatRows,{pnl:qePnlOf,day:qeTradeDate})",
                       "ledgerStats(qbStatRows,{pnl:t=>+t.pnl||0,day:qeTradeDate})"),
    'shadow-on-board': ("const qbAllTrades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t));",
                        "const qbAllTrades=(QE.trades_all||[]).filter(t=>true);"),
    'shadow-trades-in-account': ("const qbAllTrades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t));",
                                 "const qbAllTrades=(QE.trades_all||[]).filter(t=>!qbIsShadowRow(t)).concat(((QE.shadow_trades||{}).trades||[]).filter(x=>x.exit_time).map(x=>({leg:x.leg,trade_id:x.trade_id,side:x.side,entry_ts:String(x.entry_time).slice(0,19).replace('T',' '),exit_ts:String(x.exit_time).slice(0,19).replace('T',' '),entry_px:x.entry_px,exit_px:x.exit_px,shares:x.shares,pnl_record:x.pnl_usd})));"),
    'hold-missing': ("Object.assign({},t,{durationMins:qbHoldMins(t),",
                     "Object.assign({},t,{durationMins:null,"),
    'caveat-feed-days-lost': ("if(fd&&fd.valid===false&&!_live&&(!cut||d>=cut))why.push(",
                              "if(false&&fd&&fd.valid===false&&!_live&&(!cut||d>=cut))why.push("),
    'shadow-in-list-total': ("const fg=qbRangeFigs(qbRangeAll.filter(t=>qbFamOf(t.leg)===key));",
                             "const fg=qbRangeFigs(qbRangeAll.concat(qbShadowRange).filter(t=>qbFamOf(t.leg)===key));"),
    'shadow-trades-in-list-total': ("const fg=qbRangeFigs(qbRangeAll.filter(t=>qbFamOf(t.leg)===key));",
                                    "const fg=qbRangeFigs(qbRangeAll.concat(qbShRangeClosed.map(t=>Object.assign({},t,{leg:t.leg.split('_')[0]}))).filter(t=>qbFamOf(t.leg)===key));"),
    'row-without-run-number': ("row:{key:key,name:label+' '+qbRunLinkHtml(qeLegShortTag(key,runNo),key),",
                               "row:{key:key,name:label,"),
    'row-run-link-missing': ("row:{key:key,name:label+' '+qbRunLinkHtml(qeLegShortTag(key,runNo),key),",
                             "row:{key:key,name:label+' '+qeLegShortTag(key,runNo),"),
    'status-strip-below-stats': (",status:qbStatusSec,pills:'',chart:'<div class=\"qbx-chart\">'+equityHtml+'</div>',\n          stats:'<div class=\"qbx-stats qbx-lgstats\">'+qbLgStatsHtml+'</div>',",
                                 ",status:'',pills:'',chart:'<div class=\"qbx-chart\">'+equityHtml+'</div>',\n          stats:'<div class=\"qbx-stats qbx-lgstats\">'+qbLgStatsHtml+'</div>'+qbStatusSec,"),
    'list-total-ignores-range': ("count:qbRangeTrades.length?ledgerSigned(qbRangePnl):qbRangeNone,moreSet:qbLegOpenSet",
                                 "count:qbRangeTrades.length?ledgerSigned(closedSum):qbRangeNone,moreSet:qbLegOpenSet"),
    'own-folds-order-wrong': ("const qbOwnSecs=qbFoldHtml('books','BOOKS',qbBooksSum,booksCardHtml(QE))\n          +qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)\n          +qbFoldHtml('account','Account',qbAcctSum,qbAccountHtml,true)",
                              "const qbOwnSecs=qbFoldHtml('books','BOOKS',qbBooksSum,booksCardHtml(QE))\n          +qbFoldHtml('account','Account',qbAcctSum,qbAccountHtml,true)\n          +qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)"),
    'breaker-line-removed': ("+qbFoldHtml('orders','Orders',qbMiniSum,'<div class=\"qbx-orders-mini\">'+qbOrdersCompactHtml+'</div>',true)",
                             ""),
    'oldflag-changes-the-board': ("body=qbWide?ledgerFrameHtml({id:'qb',cls:'qb-shell qbx-lg6 lg-paper lg-lside lg-uni',",
                                  "body=qbWide?ledgerFrameHtml({id:'qb',cls:'qb-shell'+(location.search.indexOf('old'+'boards=1')>=0?'':' qbx-lg6')+' lg-paper lg-lside lg-uni',"),
    'old-marker-back-in-page': ("body=qbWide?ledgerFrameHtml({id:'qb',cls:'qb-shell qbx-lg6 lg-paper lg-lside lg-uni',",
                                "body=qbWide?ledgerFrameHtml({id:'qb',cls:'qb-shell qbx-lg6 lg-paper lg-lside lg-uni',handle:'<span data-qb'+'traderow=\"0\"></span>',"),
    'broker-made-wrong-figure': (">Webull fills '+qeMoney(brokerInfo.broker_net)+",
                                 ">Webull fills '+qeMoney(brokerInfo.book_net)+"),
    'broker-made-plural-wrong': ("brokerInfo.book_only_count+' trade'+(brokerInfo.book_only_count===1?'':'s')+' never reached the broker",
                                 "brokerInfo.book_only_count+' trade'+'s'+' never reached the broker"),
    'row-figs-under-number-again': ("value2:fgHas?qbPctHtml(fgTot,qbPctRangeBase,'leg:'+key,ledgerCls(fgTot)).trim():'',",
                                    "value2:qbFigsLine(fg),"),
    'row-open-line-missing': ("openHtml:legOpenPnl!=null?('<span data-qbrowopen=",
                              "openHtml:false?('<span data-qbrowopen="),
}
# retired: the code each one broke is gone by owner decision, so there is nothing left to break
_MUTANT_RETIRED = {
    'list-total-ignores-range',     # owner 12-28 (board 406): the list header has no total any more
    'sub-strip-not-repinned',       # the sticky sub-row pin is shared app code now (nav-subrow), not this board's
    'stats-reverse-order',          # B10: ledgerStats orders the rows itself (close day, exit time); the board passes no sorted list
    'list-has-switch',              # owner 11-18: every strategy row HAS an on / off switch now
    'filters-line-names-retired',   # LEDGER UI r2 step 5: the list has no Filters row
    'filters-row-missing',          # LEDGER UI r2 step 5: the list has no Filters row
    'shadow-sub-line-words',        # LEDGER UI r2 step 10: 'not counted' lives once, in the Shadow title
    'hero-cash-line-no-closed-word',  # LEDGER UI r2 step 2: 'closed trades' is the realized figure's title, not a visible word
    'row-more-word-missing',        # LEDGER UI r2 step 7: the shared chevron replaced the 'more' word
}
MUTANTS[:] = [((m[0],) + ((_MUTANT_REANCHOR[m[0]][0], m[2] if _MUTANT_REANCHOR[m[0]][1] is None else _MUTANT_REANCHOR[m[0]][1])
                       if m[0] in _MUTANT_REANCHOR else (m[1], m[2])) + (m[3],))
           for m in MUTANTS if m[0] not in _MUTANT_RETIRED]

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>webull board probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html" style="width:1366px;height:768px;border:0;display:block"></iframe>
<pre id="o" style="display:none"></pre>
<script>
// which parts of the run this page load does (PASSES in the Python half: each in a Chrome of its own, side by side)
var PART=__PART__;function HAS(k){return PART.indexOf(k)>=0;}
var BKL=__BKL__, CASES=__CASES__, VP=__VP__, FIX=__FIX__, NOW=__NOW__, VARS=__VARS__, STATS=__STATS__, TLS=__TLS__, OLDMARKS=__OLDMARKS__, SHB=__SHB__, CVF=__CVF__;
(function(){
  var out={cases:{},notes:[]}, reported=false, t0=Date.now(), sink=null, phase=0, PS0=null;
  function finish(why){
    if(reported)return; reported=true;
    out.why=why; out.ms=Date.now()-t0;
    document.getElementById('o').textContent='WEBULLPROBE: '+JSON.stringify(out);
  }
  setTimeout(function(){finish('backstop');},200000);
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
      if(/ResizeObserver loop/.test(String(ev&&ev.message||'')))return;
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
  function q(sel){return D().querySelector(sel);}
  // the opacity an element is drawn at: its own times every ancestor's (null when it is not there)
  function effOp(e){if(!e)return null;var o=1,w=W();for(var n=e;n&&n.nodeType===1;n=n.parentElement){o*=parseFloat(w.getComputedStyle(n).opacity)||0;}return Math.round(o*100)/100;}
  function txt(sel){var e=q(sel);if(!e)return null;var c=e.cloneNode(true);[].forEach.call(c.querySelectorAll('.qbx-hero-qual'),function(x){x.parentNode.removeChild(x);});return (c.textContent||'').replace(/\\s+/g,' ').trim();}
  // LEDGER steps 7 + 10: the shared calendar (fold, panel, month, summary, every day cell, the week cells, the arrows)
  function calRead(){
    var w=W(),fold=q('[data-lgcalfold="qb"]'),pn=q('#qb-cal'),cal=q('.lg-cal[data-lgcal="qb"]');
    var c={bare:(w.innerWidth||0)>=1100,fold:fold?fold.getAttribute('aria-expanded'):null,foldText:fold?(fold.textContent||'').replace(/\\s+/g,' ').trim():null,
      panel:pn?(pn.hasAttribute('hidden')?'hidden':'shown'):null,oldDays:D().querySelectorAll('[data-qcalday]').length,oldNav:D().querySelectorAll('[data-qcalmo]').length};
    if(!cal)return c;
    var sm=cal.querySelector('.lg-cal-sum'),t=cal.querySelector('.lg-cal-title'),grid=cal.querySelector('.lg-cal-grid'),kids=grid?[].slice.call(grid.children):[];
    c.month=cal.getAttribute('data-lgcalmonth');c.title=t?(t.textContent||'').trim():null;
    c.sum=sm?(sm.textContent||'').replace(/\\s+/g,' ').trim():null;
    c.nav=[].map.call(cal.querySelectorAll('[data-lgcalmo]'),function(b){return [b.getAttribute('data-lgcalmo'),!!b.disabled];});
    // 8 header cells (S M T W T F S WEEK), then rows of 7 day slots + 1 week cell
    c.days=[];c.weeks=[];
    kids.slice(8).forEach(function(e,i){
      if(i%8===7){var wm=e.querySelector('.m'),wn=e.querySelector('.n');
        c.weeks.push({title:e.getAttribute('title'),m:wm?(wm.textContent||'').trim():null,n:wn?(wn.textContent||'').trim():null});return;}
      var d=e.querySelector('.d');if(!d)return;
      var m=e.querySelector('.m'),n=e.querySelector('.n'),cs=w.getComputedStyle(e),af=w.getComputedStyle(e,'::after');
      c.days.push({d:+(d.textContent||'').trim(),traded:e.tagName==='BUTTON',ds:e.getAttribute('data-lgcalday'),
        cav:e.classList.contains('cav'),hatch:(cs.backgroundImage||'').indexOf('repeating-linear-gradient')>=0,
        dot:af.content!=='none'&&af.width==='5px',fix:e.classList.contains('fix'),fixDot:af.content!=='none'&&af.width==='3px',bg:cs.backgroundImage||'',title:e.getAttribute('title'),m:m?(m.textContent||'').trim():null,n:n?(n.textContent||'').trim():null,
        mColor:m?w.getComputedStyle(m).color:null,up:e.classList.contains('up'),down:e.classList.contains('down')});
    });
    c.sumColors=[].map.call(cal.querySelectorAll('.lg-cal-sum span'),function(e){return w.getComputedStyle(e).color;});
    var pr=pn?pn.getBoundingClientRect():null;
    c.box=pr?{l:Math.round(pr.left),r:Math.round(pr.right),w:Math.round(pr.width)}:null;
    c.gridW=grid?Math.round(grid.getBoundingClientRect().width):null;
    return c;
  }
  // the strategy list on the shared list: title and count, the groups in order with their header, fold state and rows, where it sits
  function listRead(){
    var w=W(),lst=q('.qbx-side [data-lglist="qb"]');
    if(!lst)return null;
    function rowRead(b){
      var nm=b.querySelector('.lg-row-name'),cn=nm?nm.cloneNode(true):null,tg=null,tag=cn?cn.querySelector('.lg-row-tag'):null;
      // owner 11-30 (one flat list): the tag holds the row's kind ('live' / 'shadow') and the chips of the books that hold it; both are read apart, and
      // the marks after the name (the orange warning dot, the blue venue dot, 'to 10/05' on a line that is behind, the LONG / SHORT badge) are no part of the name
      var kind=null,books=[],wdot=b.querySelector('.lg-row-name .lg-warn-dot'),wdotT=wdot?(wdot.getAttribute('title')||''):null;
      if(b.querySelector('.lg-row-name .lg-venue'))kind='live';   // board 388: a row that trades here has its blue dot and no word
      var calc=!!(cn&&cn.querySelector('[data-lgcalcname]'));if(cn)cn.querySelectorAll('[data-lgcalcname]').forEach(function(e){e.parentNode.removeChild(e);});   // 'calc': read apart, judged in _judge_list
      var posT=cn?[].map.call(cn.querySelectorAll('.lg-pos'),function(e){return (e.textContent||'').trim();}).join(' '):'';   // the side badge stands before the grey words (12-31): put back in front of them below
      if(cn)cn.querySelectorAll('.lg-warn-dot,.lg-venue,[data-lgbehind],.lg-pos').forEach(function(e){e.parentNode.removeChild(e);});
      if(tag){var kd=tag.querySelector('[data-lgkind]');kind=kd?kd.getAttribute('data-lgkind'):kind;if(kd)kd.parentNode.removeChild(kd);
        tag.querySelectorAll('[data-bkabtag]').forEach(function(e){books.push(e.getAttribute('data-bkabtag'));e.parentNode.removeChild(e);});
        tag.querySelectorAll('.lg-mw').forEach(function(e){if((e.textContent||'').trim()==='night')e.parentNode.removeChild(e);});   // 'night': also trades outside the day session, no part of the tag judged here
        tg=(tag.textContent||'').replace(/\\s+/g,' ').trim()||null;tag.parentNode.removeChild(tag);}
      if(posT)tg=posT+(tg?' '+tg:'');
      var v=b.querySelector('.lg-row-val'),vc=v?v.cloneNode(true):null,sm=vc?vc.querySelector('small:not(.lg-row-v3)'):null,sm0=v?v.querySelector('small'):null,v2=null;
      // board 363: an amount from $1,000 up is printed short ('+$26.9k'); data-lgk = the same figure as it was printed before
      if(vc)vc.querySelectorAll('[data-lgk]').forEach(function(e){e.textContent=e.getAttribute('data-lgk');});
      if(sm){v2=(sm.textContent||'').replace(/\\s+/g,' ').trim();sm.parentNode.removeChild(sm);}
      // owner 10-31 14:35: the 'open -$X · N lots' line under a row that holds lots (read, then taken out of the value)
      var v3=vc?vc.querySelector('.lg-row-v3'):null,open3=null,today3=false;if(v3){open3=(v3.textContent||'').replace(/\\s+/g,' ').trim();today3=!!v3.querySelector('[data-qbrowtoday]')&&/^today /.test(open3);v3.parentNode.removeChild(v3);}
      var nmc=b.querySelector('.lg-row-name .lg-row-nm'),dot=!!b.querySelector('.lg-row-name i');
      var rl=b.querySelector('.lg-row-name [data-qbrunlink]');   // owner 10-31 15:30: the run number is a link to the run's report
      // owner 10-31 15:50: the name reads 'NOISE #382.13 keel' (run.set + model word). label = the words as shown; name = family + run
      //   number only (the set suffix and the variant spans taken out), so every older check keeps reading 'NOISE #382'.
      var label=cn?(cn.textContent||'').replace(/\\s+/g,' ').trim():null;
      if(cn){cn.querySelectorAll('[data-qbset],[data-qbvariant]').forEach(function(e){e.parentNode.removeChild(e);});
        cn.querySelectorAll('[data-qbrunlink]').forEach(function(e){e.textContent=(e.textContent||'').replace(/\\.\\d+$/,'');});}
      var sb=b.querySelector('.lg-row-sub'),rc=b.getBoundingClientRect(),ex=b.nextElementSibling;
      // BOOK SIDEBAR (board 113): a live leg's 'size · $/yr' line from the book table sits in the sub-line as [data-qbbkleg]; read apart
      var bkl=b.querySelector('[data-qbbkleg]'),bkleg=bkl?(bkl.textContent||'').replace(/\\s+/g,' ').trim():null;
      // owner 11-21 (compressed cards): a held leg's 'open +$X' rides at the end of that quiet line ([data-qbrowopen]); read apart too
      var rop=b.querySelector('.lg-row-sub [data-qbrowopen]'),rowOpen=rop?(rop.textContent||'').replace(/\\s+/g,' ').trim():null;
      var sbc=sb?sb.cloneNode(true):null;if(sbc)sbc.querySelectorAll('[data-qbbkleg],[data-qbrowopen]').forEach(function(e){e.parentNode.removeChild(e);});
      if(sbc&&/^[\\s\\u00b7]*$/.test(sbc.textContent||''))sbc.textContent='';
      var shl=b.querySelector('[data-qbshleg]'),shs=b.querySelector('[data-qbshseed]'),sho=b.querySelector('[data-qbshopen]');
      // LEDGER UI r2 step 7: a leg row's trades / win rate / today line moved into its expander (.lg-row-morebody > .qbx-lg-extra, rows
      // 'Trades N', 'Win rate X%', 'Today ±$X'); the reader folds them back into the old 'N trades · X% won · today ±$X' line so every
      // fixture keeps its wording. The expander body is read whether open or shut.
      var exBody=(ex&&ex.matches&&ex.matches('.lg-row-detail[data-lgrowmorebody]'))?ex:null;
      var exX=exBody?exBody.querySelector('.qbx-lg-extra'):((ex&&ex.classList&&ex.classList.contains('qbx-lg-extra'))?ex:null);
      var subTxt=sbc?(sbc.textContent||'').replace(/\\s+/g,' ').trim():'',subFromMore=false;
      if(!subTxt&&exX){var ff={};[].forEach.call(exX.querySelectorAll('.lg-ms-row'),function(r){var l=r.querySelector('.l'),v=r.querySelector('.v');
          if(l&&v)ff[(l.textContent||'').replace(/\\s+/g,' ').trim()]=(v.textContent||'').replace(/\\s+/g,' ').trim();});
        var parts=[];if(ff['Trades']!=null)parts.push(ff['Trades']+' trade'+(ff['Trades']==='1'?'':'s'));
        if(ff['Win rate']&&ff['Win rate']!=='--')parts.push(ff['Win rate']+' won');
        var tl=exX.querySelector('[data-qblegtoday]'),tv=exX.querySelector('[data-qblegtodayval]');
        if(tl&&tv&&(tv.textContent||'').trim()!=='--'){var lab=(tl.textContent||'').trim();parts.push((lab==='Today'?'today':lab)+' '+(tv.textContent||'').trim());}
        subTxt=parts.join(' \u00b7 ');subFromMore=!!parts.length;}
      // THE EXPANDER'S LABELLED FACTS, read whether it is open or shut. The collapsed row now
      //   carries one number (owner 2026-11-08), so the split behind it - realized, unrealized,
      //   the lots and shares, the parameter set - lives here, and the gate has to be able to see
      //   it to prove it was moved rather than dropped.
      // IS THE LABEL CUT? Measured as a reader sees it - the name's laid-out width against the box
      //   it was given - not from a CSS flag. A clipped name still looks like a tidy one-line row,
      //   which is exactly why 'DIP #42' got through every other check on this board.
      //   Two ways it goes wrong, and his picture showed the second: the name's own box clips it
      //   (scrollWidth past clientWidth), or the box is not clipping at all and the text simply runs
      //   UNDER the figures column - which is what 'the unrealized line overlaps the name' was.
      var nmr=nm?nm.getBoundingClientRect():null,vr=v?v.getBoundingClientRect():null;
      var nameCut=nm?((nm.scrollWidth>nm.clientWidth+1)||(!!vr&&nmr.right>vr.left+1&&nmr.bottom>vr.top+1&&vr.bottom>nmr.top+1)):false;
      var exFacts={};
      if(exX)[].forEach.call(exX.querySelectorAll('.lg-ms-row'),function(r){
        var l=r.querySelector('.l'),v=r.querySelector('.v');
        if(l&&v)exFacts[(l.textContent||'').replace(/\\s+/g,' ').trim()]=(v.textContent||'').replace(/\\s+/g,' ').trim();});
      if(!kind&&/^(sh:|~s\\d)/.test(b.getAttribute('data-lgrow')||''))kind='shadow';   // owner 12-28 (board 406): no word on the row any more; the box's calculated legs are the 'sh:' keys
      return {key:b.getAttribute('data-lgrow'),name:cn?(cn.textContent||'').replace(/\\s+/g,' ').trim():null,tag:tg,label:label,facts:exFacts,bkleg:bkleg,rowOpen:rowOpen,
        cell:rl?rl.getAttribute('data-qbcell'):null,kind:kind,calc:calc,books:books,warnDot:wdotT,top:b.classList.contains('off')?false:true,
        // board 258 (12-23): the name shows the stored set's own id; the link keeps the grid row. The page's own table turns one into the other
        cellShown:rl&&rl.getAttribute('data-qbcell')!=null?String(w.cfgPaperCell(rl.getAttribute('data-qbrunlink'),rl.getAttribute('data-qbcell'),((label||'').split(' ').pop()||''),'').c):null,
        tip:shl?shl.getAttribute('title'):null,seed:shs?(shs.textContent||'').trim():null,open:sho?(sho.textContent||'').replace(/\\s+/g,' ').trim():null,
        sub:subTxt||null,subShown:sb?w.getComputedStyle(sb).display!=='none':subFromMore,more:!!b.querySelector('[data-lgrowmore]'),
        value:vc?(vc.textContent||'').replace(/\\s+/g,' ').trim():null,value2:v2,value2Shown:sm0?w.getComputedStyle(sm0).display!=='none':false,
        open3:open3,today3:today3,nameColor:nmc?nmc.style.color:null,dot:dot,runLink:rl?rl.getAttribute('data-qbrunlink'):null,
        nameCut:nameCut,nameW:nm?Math.round(nm.clientWidth):null,
        off:b.classList.contains('off'),h:Math.round(rc.height),sw:b.querySelectorAll('[data-lgsw]').length,
        valColor:v?w.getComputedStyle(v).color:null,expanded:b.getAttribute('aria-expanded'),
        extra:exX?exX.getAttribute('data-qbextra'):null,title:b.getAttribute('title')};
    }
    var hd=lst.querySelector('.lg-list-hd'),hs=hd?hd.querySelectorAll('span'):[],box=lst.getBoundingClientRect();
    var side=q('.qbx-side'),hist=q('.qbx-history'),acct=q('.qbx-account'),sh=q('.qb-shell'),fr=q('[data-lgtrade]')||q('[data-qbtraderow]'),sy=w.scrollY||0;
    var fpn=q('[data-lgframe-side="qb"]'),ftp=q('[data-lgframe-top="qb"]');
    var top=function(e){return e?Math.round(e.getBoundingClientRect().top+sy):null;},bot=function(e){return e?Math.round(e.getBoundingClientRect().bottom+sy):null;};
    var bh=lst.querySelector('[data-qbbookhead]');
    // owner 11-30 (change log 93.30 / 93.31): LIVE, SHADOW and the book legs are ONE list ('book'), Retired a fold under it. rawGroups = the groups as
    // drawn; groups = the same rows with the box's shadow legs read apart by their 'shadow' tag, so a check on 'the live rows' keeps its meaning
    var gs=[].filter.call(lst.querySelectorAll('.lg-grp'),function(g){return g.getAttribute('data-lggroup')!=='bka';}).map(function(g){
        var h=g.querySelector('.lg-grp-hd'),f=g.querySelector('[data-lggrp]'),n=g.querySelector('.lg-grp-note'),hp=g.querySelector('.lg-grp-hd [data-lggrphelp]');
        return {key:g.getAttribute('data-lggroup'),head:h?(h.textContent||'').replace(/\\s+/g,' ').trim():null,fold:!!f,
          expanded:f?f.getAttribute('aria-expanded'):null,note:n?(n.textContent||'').replace(/\\s+/g,' ').trim():(hp?(hp.getAttribute('title')||''):(h&&h.getAttribute('title'))||null),
          rows:[].map.call(g.querySelectorAll('[data-lgrow]'),rowRead)};});
    var rawGroups=gs.map(function(g){return {key:g.key,head:g.head,rows:g.rows.map(function(x){return [x.name,x.kind];})};}),g0=gs.filter(function(g){return g.key==='book';})[0];
    if(g0){var shr=g0.rows.filter(function(x){return x.kind==='shadow';});g0.rows=g0.rows.filter(function(x){return x.kind!=='shadow';});
      if(shr.length)gs.splice(gs.indexOf(g0)+1,0,{key:'shadow',head:null,fold:false,expanded:null,note:null,rows:shr});}
    var she=lst.querySelector('[data-qbsherr]');
    // board 456: a line that changed its run is two rows; the older run's row (NOISE #304) has no key of its own among the live rows
    var oldRuns=[].map.call(lst.querySelectorAll('[data-lgbkarow^="~old:"]'),function(e){var v=e.querySelector('.lg-row-val'),c=v?v.cloneNode(true):null,n=e.querySelector('.lg-row-name'),m=n?/^\\s*(\\S+ #\\d+)/.exec(n.textContent||''):null;
      if(c){c.querySelectorAll('[data-lgk]').forEach(function(x){x.textContent=x.getAttribute('data-lgk');});c.querySelectorAll('small').forEach(function(x){x.parentNode.removeChild(x);});}
      return {name:m?m[1]:(n?n.textContent.trim():null),value:c?(c.textContent||'').replace(/\\s+/g,' ').trim():null};});
    return {oldRuns:oldRuns,rawGroups:rawGroups,shErr:she?(she.textContent||'').trim():null,onoff:lst.querySelectorAll('[data-lgonoff]').length,chipline:!!lst.querySelector('[data-bkash="qb"].bka-chipline .bka-chip'),
      title:hs[0]?(hs[0].textContent||'').trim():null,count:hd&&hd.querySelector('span.n')?(hd.querySelector('span.n').textContent||'').replace(/\\s+/g,' ').trim():null,sync:!!(hd&&hd.querySelector('[data-lgsync]')),
      bk:bh?{text:(bh.textContent||'').replace(/\\s+/g,' ').trim(),key:bh.getAttribute('data-qbbookkey'),est:!!bh.querySelector('[data-qbbookest]'),
        was:!!bh.querySelector('[data-qbbookwas] s'),none:!!bh.querySelector('[data-qbbooknone]'),sw:bh.scrollWidth,cw:bh.clientWidth}:null,
      groups:gs,
      sw:lst.querySelectorAll('[data-lgsw]').length,
      geo:{listTop:top(lst),listBottom:bot(lst),listLeft:Math.round(box.left),listRight:Math.round(box.right),sideTop:top(side),
        histTop:top(hist),histBottom:bot(hist),histLeft:hist?Math.round(hist.getBoundingClientRect().left):null,
        histRight:hist?Math.round(hist.getBoundingClientRect().right):null,acctTop:top(acct),shellTop:top(sh),rowTop:top(fr),
        vh:w.innerHeight,sticky:side?w.getComputedStyle(side).position:null,
        inSide:!!lst.closest('[data-lgframe-side="qb"]'),topRight:ftp?Math.round(ftp.getBoundingClientRect().right):null,
        panelTop:top(fpn),panelBottom:bot(fpn),panelRight:fpn?Math.round(fpn.getBoundingClientRect().right):null,
        topLeft:ftp?Math.round(ftp.getBoundingClientRect().left):null,topBottom:bot(ftp),panelPos:fpn?w.getComputedStyle(fpn).position:null}};
  }
  // markers of the removed previous board (none may be in the page, with or without ?oldboards=1), the name of the removed flag, and what the new page shows
  function oldReads(){
    var d=D(),w=W();
    return {oldMarks:OLDMARKS.filter(function(s){return !!d.querySelector(s);}),
      flagConst:(function(){try{return w.eval('typeof LEDGER_OLDBOARDS');}catch(e){return 'error';}})(),
      sharedCalFold:!!q('#qb-cal'),sharedList:!!q('[data-lglist="qb"]'),
      order:[].map.call(d.querySelectorAll('.qb-shell .qbx-side, .qb-shell .qbx-account, .qb-shell .qbx-history, .qb-shell .qbx-stats'),function(e){return e.className.split(' ')[0];}).filter(function(c){return /^qbx-(side|account|history|stats)$/.test(c);})};
  }
  // the More stats panel: shown or hidden, its groups, and every row as 'Group|Label' -> value text
  function moreRead(){
    var mp=q('#qb-more'),m={panel:mp?(mp.hasAttribute('hidden')?'hidden':'shown'):null,groups:[],vals:{},
      empty:!!mp&&/\\bNo trades(?![a-z])/.test(mp.textContent||''),hued:[],gap:null};
    if(mp)[].forEach.call(mp.querySelectorAll('[data-lgmsgroup]'),function(g){
      var gt=g.getAttribute('data-lgmsgroup');m.groups.push(gt);
      [].forEach.call(g.querySelectorAll('.lg-ms-row'),function(row){
        var l=row.querySelector('.l'),v=row.querySelector('.v');
        m.vals[gt+'|'+(l?(l.textContent||'').replace(/\\s+/g,' ').trim():'')]=v?(v.textContent||'').replace(/\\s+/g,' ').trim():null;});});
    if(mp&&!mp.hasAttribute('hidden')){
      // MONO has no hue: every value and every bar segment must come out grey (r = g = b)
      var w=W(),chk=function(e,prop){var c=w.getComputedStyle(e)[prop]||'',p=c.replace(/[^0-9.,]/g,'').split(',').map(Number);
        if(p.length>=3&&!(p[0]===p[1]&&p[1]===p[2])&&!(p.length>3&&p[3]===0)&&m.hued.length<6)
          m.hued.push(e.tagName.toLowerCase()+(typeof e.className==='string'&&e.className?'.'+e.className.trim().split(' ').join('.'):'')+' '+prop+' '+c);};
      [].forEach.call(mp.querySelectorAll('.lg-ms-row .v, .lg-ms-row .v *'),function(e){chk(e,'color');});
      [].forEach.call(mp.querySelectorAll('.lg-ms-bar > *'),function(e){chk(e,'backgroundColor');});
      // with no trade in the range: the room between 'No trades in this range.' and the Account heading
      var nt=null;[].forEach.call(mp.querySelectorAll('.lg-ms-note'),function(e){if(!nt&&/\\bNo trades(?![a-z])/.test(e.textContent||''))nt=e;});
      var gh=mp.querySelector('.lg-ms-group h4');
      if(nt&&gh)m.gap=Math.round(gh.getBoundingClientRect().top-nt.getBoundingClientRect().bottom);
    }
    return m;
  }
  // wait until the top bar has kept one height for three checks in a row (a busy machine draws late)
  async function settleTopbar(){
    var last=-1,same=0,a=Date.now();
    while(Date.now()-a<3000){var t=D().querySelector('#app .topbar'),h=t?t.offsetHeight:0;
      if(h===last){if(++same>=3)return;}else{same=0;last=h;}await sleep(50);}
  }
  function offenders(d){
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
  function seed(cfg){
    var w=W();
    if(PS0){var d0=D();[[d0.documentElement,PS0[0]],[d0.body,PS0[1]],[d0.getElementById('app')||d0.body,PS0[2]]].forEach(function(p){
      if(!p[0])return;if(p[1]==null)p[0].removeAttribute('style');else p[0].setAttribute('style',p[1]);});}
    w.__probeFixJson=JSON.stringify(cfg.fix||FIX);
    w.__qbNowMs=cfg.nowMs||NOW;
    w.__probeOpenLeg=cfg.openLeg||null;
    w.__probeSystemOpen=cfg.systemOpen?1:0;
    w.__probeLiveErr=!!cfg.liveErr;
    w.__probePrevJson=cfg.prev?JSON.stringify(cfg.prev):null;
    w.__probePrevCache=!!cfg.prevCache;
    w.__probeTab=cfg.tab||null;
    w.__probeCheckedMs=cfg.checkedMs||cfg.nowMs||NOW;
    w.__probeOffline=!!cfg.offline;w.__probeMissing=!!cfg.missing;w.__probeUnloaded=!!cfg.unloaded;
    w.__probeRange=cfg.range||null;w.__probeTodayNY=cfg.todayNY||null;w.__probeCalMonth=cfg.calMonth||null;
    w.__probeMoreOpen=!!cfg.moreOpen;
    w.__probeCalOpen=cfg.calOpen||null;w.__probeFolds=!!cfg.folds;w.__probeFoldOpen=cfg.foldOpen||null;
    // the page's stand-in for its retired list (QE_LEGS_RETIRED, ['ENGUQ']): set only by a case that retires no leg ([])
    w.__qbRetiredLegs=cfg.retired?w.JSON.parse(JSON.stringify(cfg.retired)):null;
    // BOOK SIDEBAR (board 113): the book table (users/{uid}/meta/book_legs) - BOOK_LEGS_FIX on every case, so the head draws at every width
    w._bookLegs=BKL?w.JSON.parse(JSON.stringify(BKL)):null;
    // STRATEGY SWITCHES (owner 11-18): every case counts every leg ([]) unless it asks for the page's own default (DIP off)
    w.__qbLegsOffDefault=cfg.legsDefault?null:[];w._qbLegsOff=null;try{w.localStorage.removeItem('el_qb_legs_off');}catch(e){}w._qbShOn=null;try{w.localStorage.removeItem('el_qb_sh_on');}catch(e){}
    // owner 11-21: the page's caveat-fix list, pinned to docs/caveat_fixes.json before every render (the page's own fetch is async)
    w.__caveatFixes=w.JSON.parse(JSON.stringify(CVF));
    w.__probeScrub=!!cfg.scrub;
    w.__probeDaily=!!cfg.daily;   // DAILY | CURVE switch: every case judges the CURVE ('0') unless it asks for the default DAILY ('1')
    w.__probeNextOpen=cfg.nextOpen||null;
    return w.eval("(function(){try{"
      +"if(!window.__probeLTN)window.__probeLTN=ledgerTodayNY;"
      +"ledgerTodayNY=window.__probeTodayNY?function(){return window.__probeTodayNY;}:window.__probeLTN;"
      // More stats open is stored for this viewer but not in memory: the way a reload finds it
      +"try{if(window.__probeMoreOpen)localStorage.setItem('el_qb_morestats_open','1');else localStorage.removeItem('el_qb_morestats_open');}catch(e){}window._qbMoreStatsOpen=false;"
      +"try{delete navigator.onLine;}catch(e){}"
      +"if(window.__probeOffline)Object.defineProperty(navigator,'onLine',{configurable:true,get:function(){return false;}});"
      +"try{localStorage.removeItem('el_qb_retired_open');localStorage.removeItem('el_lg_lines_webull');}catch(e){}"
      +"window._qbRetiredOpen=false;"
      +"try{localStorage.removeItem('el_qb_cal_open2');localStorage.removeItem('el_qb_cal_month');localStorage.removeItem('el_qb_shadow_open');}catch(e){}window._qbCalOpen=null;window._qbShadowOpen=false;"
      +"try{if(window.__probeCalOpen)localStorage.setItem('el_qb_cal_open2',window.__probeCalOpen);if(window.__probeFolds){localStorage.setItem('el_qb_retired_open','1');localStorage.setItem('el_qb_shadow_open','1');}}catch(e){}"
      +"prefs.theme="+JSON.stringify(cfg.theme)+";applyTheme();"
      +"window._qqqExec=JSON.parse(window.__probeFixJson);"
      +"window._qbPubFailSeen=null;if(typeof qbNotePubFails==='function'){if(window.__probePrevJson)qbNotePubFails(JSON.parse(window.__probePrevJson),window.__probePrevCache);qbNotePubFails(window._qqqExec);}"
      +"window._qbCheckedMs=window.__probeCheckedMs;window._qqqExecTriedAt=0;"
      +"window._qqqExecLoaded=true;window._qqqExecLoading=false;window._qqqExecErr=null;window._qqqExecMissing=false;"
      +"if(window.__probeMissing){window._qqqExec=null;window._qqqExecMissing=true;}"
      +"if(window.__probeUnloaded){window._qqqExec=null;window._qqqExecLoaded=false;window._qbCheckedMs=0;}"
      +"window._qqqPaper=null;window._qqqPaperLoaded=true;window._qqqPaperLoading=false;window._qqqPaperErr=null;"
      +"window._qqqCalMonth=null;window._qeDrawerIdx=null;window._qeChartHidden={};window._qeTradesShown=50;window._qeEventsShown=30;"
      +"window._qbSheet=null;window._qbLegOpen=new Set(window.__probeOpenLeg?[].concat(window.__probeOpenLeg):[]);window._qeTradesView='list';window._qeChartPeriod='ALL';"
      // LEDGER step 9: no trade panel open, none remembered
      +"window._qbPanelKey=null;window._qbPanelPos=null;try{ledgerTradePanelClose('wb','probe');}catch(e){}"
      // the trade list's own state: the view stored for this board, the search text, the chip, the search box's held focus
      +"try{localStorage.removeItem('el_lg_view_wb');}catch(e){}window._qeTradesQuery='';window._qeTradesChip='ALL';try{delete _lgTlFind.wb;}catch(e){}"
      +"window._qbLegNoteOpen={};[].concat(window.__probeOpenLeg||[]).forEach(function(k){window._qbLegNoteOpen[k]=true;});"
      // NEXT TRADE (item 53): every next-trade list shut, then the case's own opened (the page's window-level map)
      +"window._qbNextOpen={};if(window.__probeNextOpen)window.__probeNextOpen.forEach(function(k){window._qbNextOpen[k]=true;});"
      +"try{var ap=JSON.parse(localStorage.getItem('augurPrefs')||'{}');ap.qqqSystemOpen=window.__probeSystemOpen;ap.qqqRailsOpen=0;ap.qqqEventsOpen=0;ap.qqqFeedSigOpen=0;ap.qqqModelOpen=0;localStorage.setItem('augurPrefs',JSON.stringify(ap));}catch(e){}"
      // LEDGER step 11: every own fold starts shut (nothing stored, nothing in memory), unless a case opens some
      +"try{['books','orders','account','todayorders','feedsig','system','rails','events','model','list'].forEach(function(k){localStorage.removeItem('el_qb_fold_'+k);});}catch(e){}window._qbFolds=null;"
      // LEDGER step 12: the list's Filters row starts with nothing stored (so it is drawn closed unless the build opens it)
      +"try{localStorage.removeItem('el_lg_filters_qb');}catch(e){}"
      +"try{localStorage.setItem('el_lg_bars_qb',window.__probeDaily?'1':'0');localStorage.setItem('el_lg_slines_qb',window.__probeDaily?'0':'1');}catch(e){}"
      +"try{var fo=window.__probeFoldOpen;if(fo==='all')fo=['books','orders','account','todayorders','feedsig','system','rails','events','model','list'];if(fo)fo.forEach(function(k){localStorage.setItem('el_qb_fold_'+k,'1');});}catch(e){}"
      +"window._qqqExecLive=false;window._qqqExecLiveErrorAt=window.__probeLiveErr?Date.now():null;window._qqqExecFetchedAt=window.__probeLiveErr?0:Date.now();"
      +"window._qbChartHoverActive=false;"
      +"if(window.__probeCalMonth)window._qqqCalMonth=window.__probeCalMonth;"
      +"homeRange=window.__probeRange||'ALL';window._qbRangeSel=homeRange;currentUser=currentUser||{uid:'probe-uid'};"
      +"activeTab=window.__probeTab||'augur';augurSub='qqqpaper';window._lastRenderTab=activeTab;"
      +"try{window.scrollTo(0,0);}catch(e){}"
      +"renderApp();return 'OK';"
      +"}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
  }
  function sample(withTl){
    var d=D(),w=W(),r={};
    r.innerW=w.innerWidth;
    r.theme=d.documentElement.getAttribute('data-theme');
    r.appLen=(d.getElementById('app')||{innerHTML:''}).innerHTML.length;
    r.heroMissing=['qb-hero-label','qb-hero-value','qb-hero-under','qb-hero-today','qb-hero-range','qb-hero-chips'].filter(function(i){return !d.getElementById(i);});
    r.heroBig=txt('#qb-hero-value');
    // ONE HONEST NUMBER (owner 10-31): the qualifier beside the big number ('closed' / 'closed + open'), the hero's held line (must be gone:
    // it lives in the strategy row), the broker line's fold, the total line's stroke (the page's text colour)
    var hq=q('#qb-hero-value .qbx-hero-qual');r.heroQual=hq?(hq.textContent||'').replace(/\\s+/g,' ').trim():null;
    // the way a person reads it (owner 10-31 14:35): 'cash +$X · open -$Y (DIP #424 · 4 lots)' under the big number; the open part only while lots are held
    // owner 10-31 (live page): the open line sits DIRECTLY under the big number (#qb-hero-under: 'open -$X · DIP #424 · 4 lots', or 'flat'),
    // the cash line under it ('cash +$X · closed trades · all time')
    var ho=q('#qb-hero-under [data-qbheroopen]');r.heroOpen=ho?(ho.textContent||'').trim():null;r.heroRange=txt('#qb-hero-range');
    var hu=q('#qb-hero-under');r.heroUnder=hu?(hu.textContent||'').replace(/\\s+/g,' ').trim():null;r.heroFlat=!!q('#qb-hero-under [data-qbheroflat]');
    r.heroUnderPrev=(hu&&hu.previousElementSibling)?hu.previousElementSibling.id:null;r.heroUnderNext=(hu&&hu.nextElementSibling)?hu.nextElementSibling.id:null;
    // owner 10-31 15:30: the OPEN group (the open positions) sits right under the trade list's toolbar, before any day
    r.openSec=(function(){var s=q('[data-qbopensec]');if(!s)return null;var fr=q('[data-lglist-frame="wb"]'),bar=fr?fr.querySelector('.lg-tl-bar'):null;
      return {n:+s.getAttribute('data-qbopensec'),rows:s.querySelectorAll('[data-qbopenrow]').length,afterBar:!!(bar&&bar.nextElementSibling===s),
        lbl:((s.querySelector('.lg-tl-daylbl')||{}).textContent||'').trim(),legs:[].map.call(s.querySelectorAll('[data-qbopenrow]'),function(e){return e.getAttribute('data-qbopenrow');})};})();
    // the warning token (owner 10-31): its own colour, never the gold --yellow a strategy line is drawn in; the KEEL warning is one dot in it (11-30)
    r.warnTok={warn:cssCol('var(--warn)'),yellow:cssCol('var(--yellow)'),amber:cssCol('var(--attn-amber)')};
    r.keelPill=(function(){var e=q('.qbx-side [data-lgrow="NOISE"] .lg-row-name .lg-warn-dot');return e?{dotCol:w.getComputedStyle(e).color}:null;})();
    // ACCOUNT EQUITY LINE (owner 10-31 15:00): the solid line's last point is the big number (the chart hands its points to the page: _qbLgChart.pts)
    var lgc=w._qbLgChart;r.lineEnd=(lgc&&lgc.pts&&lgc.pts.length)?lgc.pts[lgc.pts.length-1].v:null;
    r.heroHeldNote=!!q('#qb-hero-note [data-qbheldnote]');r.heroBrokerFolded=!!q('[data-qbstmore] [data-qbbroker]');
    var tpl=q('#qb-lg-chart > svg polyline[data-lgtotal]');r.totalStroke=tpl?tpl.style.stroke:null;
    // board 152 redo (ledgerfix5 A): the wash between the total line and $0 - one polygon, a zero-split gradient (green above fading to $0, red below)
    var zp=q('#qb-lg-chart > svg polygon[data-lgzerofill]'),zg=zp?q('#qb-lg-chart > svg linearGradient[id^="lgZero_"]'):null;
    r.zeroFill=zp?{fill:zp.getAttribute('fill'),stops:zg?[].map.call(zg.querySelectorAll('stop'),function(s){return [s.getAttribute('offset'),(s.getAttribute('style')||'').split(' ').join(''),s.getAttribute('stop-opacity')];}):null}:null;
    r.heroToday=txt('#qb-hero-today');
    // owner 11-21 (ONE HERO GRID): the left edge of every $ cell, every % cell and every label cell under the big number, and of the big number
    r.heroCols=(function(){var g=q('.lg-hero .lg-hero-grid');if(!g)return null;
      var L=function(s){return [].map.call(g.querySelectorAll(s),function(c){return Math.round(c.getBoundingClientRect().left*10)/10;});};
      var bg=q('#qb-hero-value');return {v:L('.lg-hl-v'),p:L('.lg-hl-p'),l:L('.lg-hl-l'),big:bg?Math.round(bg.getBoundingClientRect().left*10)/10:null};})();
    // HOLD OVERNIGHT: a scrub to the chart's last point writes the day line the resting hero shows (read, then left)
    if(w.__probeScrub){var sv0=d.querySelector('#qb-lg-chart > svg');
      if(sv0){var rc0=sv0.getBoundingClientRect(),y0=rc0.top+rc0.height/2;
        sv0.dispatchEvent(new w.PointerEvent('pointermove',{clientX:rc0.right-1,clientY:y0,pointerType:'mouse',bubbles:true}));
        r.scrubTodayEnd=txt('#qb-hero-today');r.scrubTip=txt('#qb-lg-chart [data-lgdaily-tip]');
        sv0.dispatchEvent(new w.PointerEvent('pointerleave',{clientX:rc0.right+5,clientY:y0,pointerType:'mouse',bubbles:true}));
        r.scrubTodayAfter=txt('#qb-hero-today');}}
    r.pills=[].map.call(d.querySelectorAll('[data-lgccol="qb"] .lgc-pop [data-qbrange]'),function(b){return b.getAttribute('data-qbrange');}).join(',');
    var csv=d.querySelector('#qb-lg-chart > svg');
    r.chart=!!csv;
    r.chartH=0;
    if(csv){var cr=csv.getBoundingClientRect(),vb=(csv.getAttribute('viewBox')||'').split(/[ ,]+/).map(Number);
      r.chartH=Math.round(vb.length===4&&vb[2]>0&&vb[3]>0?vb[3]*Math.min(cr.width/vb[2],cr.height/vb[3]):cr.height);}
    // v91.91 ONE CHART: the day bars ride inside the shared chart; DAILY BARS / STRATEGY LINES are two toggles, no CURVE | DAILY switch
    r.daily=(function(){var sv=d.querySelector('#qb-lg-chart > svg');if(!sv||!sv.querySelector('[data-lgbars]'))return {svg:false,sw:!!d.querySelector('[data-lgchartopts="qb"]')};
      var pts=(w._qbLgChart&&w._qbLgChart.pts)||[],ds={};pts.forEach(function(p){if(p&&p.date)ds[String(p.date).slice(0,10)]=1;});
      var on=[].map.call(d.querySelectorAll('[data-lgchartopts="qb"] [data-lgopt].active'),function(x){return x.getAttribute('data-lgopt');});
      return {svg:true,bars:sv.querySelectorAll('[data-lgdaily-bar]').length,line:sv.querySelectorAll('[data-lgtotal]').length,
        y:sv.querySelectorAll('[data-lgtick]').length,x:sv.querySelectorAll('[data-lgdate]').length,netTicks:sv.querySelectorAll('[data-lgdaily-net]').length,
        faint:[].filter.call(sv.querySelectorAll('path[stroke-dasharray]'),function(e){return !e.closest('defs');}).length,days:Object.keys(ds).length,sw:d.querySelectorAll('[data-lgchartopts="qb"] [data-lgopt]').length,
        swOn:on,curveSwitch:d.querySelectorAll('[data-lgdaymode]').length};})();
    r.chartDates=csv?csv.querySelectorAll('[data-lgdate]').length:0;
    r.chartTicks=csv?csv.querySelectorAll('[data-lgtick]').length:0;
    // v91.70: the % axis (left gutter) beside the $ one - drawn only when the hero has a realized % base
    r.chartPctTicks=csv?csv.querySelectorAll('[data-lgpcttick]').length:0;
    r.heroRealPct=!!d.querySelector('.lg-hero [data-qbpct="realized"]');
    r.chartBands=csv?csv.querySelectorAll('[data-lgband]').length:0;
    r.bandTitles=csv?[].map.call(csv.querySelectorAll('[data-lgband] title'),function(t){return t.textContent;}):[];
    r.chartMarks=csv?csv.querySelectorAll('[data-lgmark]').length:0;
    r.chartSig=csv?[].map.call(csv.querySelectorAll('path,polyline'),function(e){return e.getAttribute('d')||e.getAttribute('points')||'';}).join('|'):null;
    var mk=csv?csv.querySelector('[data-lgmark]'):null;
    r.markText=mk&&mk.nextElementSibling?(mk.nextElementSibling.textContent||'').trim():null;
    var lgL=[].slice.call(d.querySelectorAll('.qbx-chart .lg-legend [data-lgline]')).sort(function(a,b){return a.getAttribute('data-lgline')-b.getAttribute('data-lgline');});r.lines=lgL.map(function(b){return ((b.querySelector('.nm')||b).textContent||'').trim();});
    r.lineDashes=[].map.call(lgL.map(function(b){return b.querySelector('svg line,svg rect');}),function(l){return l.getAttribute('stroke-dasharray')||'none';});
    r.lineIconW=Math.max.apply(null,[0].concat([].map.call(d.querySelectorAll('.qbx-chart .lg-legend svg'),function(s){return Math.round(s.getBoundingClientRect().width);})));
    // board 209 (owner 12-01): no caption and no key under the chart. What the lines mean is the ALL pill's hover; the caveat days have their own switch in
    // the control column (off by default, owner 11-18), its hover counting them; each hatched day says its own caveat
    var cvb=q('[data-lgcavslot="qb"] [data-lgcav]'),alp=q('[data-lgccol="qb"] .lgc-pop [data-qbrange="ALL"]');
    r.cav=cvb?{on:cvb.getAttribute('aria-checked'),title:cvb.getAttribute('title')}:null;r.allTip=alp?alp.getAttribute('title'):null;
    r.bandsShown=csv?[].filter.call(csv.querySelectorAll('[data-lgband]'),function(e){return e.getAttribute('visibility')!=='hidden';}).length:0;
    r.chartWords=d.querySelectorAll('.qbx-chart-cap,[data-qbcaphelp],.qbx-lg-key,[data-lgchartfoot="qb"]').length;
    r.liveRows=[].map.call(d.querySelectorAll('.qbx-side [data-qblegrow]'),function(e){return e.getAttribute('data-qblegrow');});
    var rb=d.querySelector('.qbx-side [data-qbretired]');
    r.retired=!!rb;
    r.retiredExpanded=rb?rb.getAttribute('aria-expanded'):null;
    r.retiredText=rb?(rb.textContent||'').replace(/\\s+/g,' ').trim():null;
    r.retiredRows=d.querySelectorAll('.qbx-side [data-qbretiredrow]').length;
    var rows=d.querySelectorAll('[data-lgtrade]');
    if(!rows.length)rows=d.querySelectorAll('[data-qbtraderow]');
    r.tradeRows=rows.length;
    r.tradeLegs=[].map.call(rows,function(e){var s=e.querySelector('.qb-trade-leg');return s?(s.textContent||'').trim():null;});
    r.oldChart=!!d.querySelector('#qbCrossCapture');
    r.stats=[].map.call(d.querySelectorAll('.qbx-lgstats [data-lgstat]'),function(e){
      var v=e.querySelector('.lg-stat-val'),s=e.querySelector('.lg-stat-sub');
      return [e.getAttribute('data-lgstat'),v?(v.textContent||'').replace(/\\s+/g,' ').trim():null,s?(s.textContent||'').replace(/\\s+/g,' ').trim():null];});
    r.statTilesAll=d.querySelectorAll('[data-lgstat]').length;
    // the strip must be SEEN, right under the chart: shown, of real size, below the chart box and above the
    // Account and History sections (and on a phone above the Strategies list)
    var sbx=q('.qbx-lgstats');
    if(sbx){var sbr=sbx.getBoundingClientRect(),sbs=w.getComputedStyle(sbx),cbx=q('.qbx-chart');
      var topOf=function(sel){var e=q(sel);return e?Math.round(e.getBoundingClientRect().top):null;};
      r.statBox={disp:sbs.display,vis:sbs.visibility,op:effOp(sbx),w:Math.round(sbr.width),h:Math.round(sbr.height),top:Math.round(sbr.top),
        tileH:Math.min.apply(null,[9999].concat([].map.call(sbx.querySelectorAll('[data-lgstat]'),function(e){return Math.round(e.getBoundingClientRect().height);}))),
        chartBottom:cbx?Math.round(cbx.getBoundingClientRect().bottom):null,sideTop:topOf('.qbx-side'),acctTop:topOf('.qbx-account'),histTop:topOf('.qbx-history')};}
    r.oldStats=!!d.querySelector('.qbx-stat-strip');
    var mbt=q('[data-lgmore="qb"]');r.moreBtn=mbt?mbt.getAttribute('aria-expanded'):null;
    r.more=moreRead();
    var act=q('.qbx-activity'),mwon=act?(act.textContent||'').match(/(\\d+)% won/):null;r.calWon=mwon?+mwon[1]:null;
    r.lgcal=calRead();r.lg=listRead();r.old=oldReads();r.s11=s11Read();
    if(withTl)r.tl=tlRead();
    r.scrollW=d.documentElement.scrollWidth;
    r.clientW=d.documentElement.clientWidth;
    if(r.scrollW>r.clientW+1)r.wide=offenders(d);
    r.overlay=overlays();
    // freshness readouts (sweep 2026-10-05)
    r.fresh={};
    [].forEach.call(d.querySelectorAll('#qb-hero-chips [data-qbfresh]'),function(e){r.fresh[e.getAttribute('data-qbfresh')]=(e.textContent||'').trim();});
    r.strip=txt('[data-tbdotrow="paper"]');   // owner 11-25: the status sentence lives in the top bar's one dot
    var tc=d.querySelector('[data-qbtopchip]');
    r.top=tc?[tc.getAttribute('data-qbtopchip'),(tc.textContent||'').slice(1).trim()]:null;
    // the chip must be DRAWN where the owner can see it: shown, inside the viewport, not covered
    var tcw=d.getElementById('qb-top-chip');
    if(tcw){var br=tcw.getBoundingClientRect(),cs=w.getComputedStyle(tcw),cx=br.left+br.width/2,cy=br.top+br.height/2;
      var hit=(br.width>0&&br.height>0&&cx>=0&&cy>=0&&cx<w.innerWidth&&cy<w.innerHeight)?d.elementFromPoint(cx,cy):null;
      r.topBox={l:Math.round(br.left),t:Math.round(br.top),r:Math.round(br.right),b:Math.round(br.bottom),w:Math.round(br.width),h:Math.round(br.height),
        disp:cs.display,vis:cs.visibility,op:effOp(tcw),vw:w.innerWidth,vh:w.innerHeight,
        covered:hit?!(hit===tcw||tcw.contains(hit)):null,coveredBy:hit&&!(hit===tcw||tcw.contains(hit))?(hit.tagName.toLowerCase()+(hit.id?'#'+hit.id:'')):null};}
    // owner 11-25: the chip is one line inside the ONE status dot's panel now; the thing the owner
    //   must be able to see in the bar is the DOT, so measure that when the chip sits in the panel
    r.topInPanel=!!(tcw&&tcw.closest&&tcw.closest('[data-tbdotpanel]'));
    var dotEl=d.querySelector('.tbdot');
    if(dotEl){var dbr=dotEl.getBoundingClientRect(),dcs=w.getComputedStyle(dotEl);
      r.topDot={l:Math.round(dbr.left),t:Math.round(dbr.top),r:Math.round(dbr.right),b:Math.round(dbr.bottom),
        w:Math.round(dbr.width),h:Math.round(dbr.height),disp:dcs.display,vis:dcs.visibility,op:effOp(dotEl),
        vw:w.innerWidth,vh:w.innerHeight};}
    r.timer=typeof w._qbFreshTimer;
    r.vis=d.visibilityState;
    var lp=q('[data-qblegpill="NOISE"]');r.legPill=lp?(w.getComputedStyle(lp).color===greyCol()?'grey':'colour'):null;r.legPillTxt=lp?(lp.textContent||'').trim():null;
    r.liveLine=txt('[data-qblive="NOISE"]');
    var op=q('[data-qbopenpnl="NOISE"]');r.openPnl=op?(w.getComputedStyle(op).color===greyCol()?'grey':'colour'):null;
    var ur=q('[data-qbunreal="NOISE"]');r.unreal=ur?(w.getComputedStyle(ur).color===greyCol()?'grey':'colour'):null;
    // HOLD OVERNIGHT: ENGU-Q's held lot - the row's HELD tag, its line and detail, the hero note, the Account words, the list header, the stop's caption
    r.held=(function(){var o={},red=[cssCol('var(--attn-red)'),cssCol('var(--red)')],amb=cssCol('var(--attn-amber)'),wrn=cssCol('var(--warn)');
      function cw(e){var c=w.getComputedStyle(e).color;return red.indexOf(c)>=0?'red':(c===amb?'amber':(c===wrn?'warn':'ok'));}
      function rd(sel){var e=q(sel);return e?[(e.textContent||'').replace(/\\s+/g,' ').trim(),cw(e)]:null;}
      o.pill=rd('[data-qbheldpill="ENGUQ"]');o.line=rd('[data-qbheld="ENGUQ"]');o.gap=rd('[data-qbheldgap="ENGUQ"]');o.note=rd('[data-qbheldnote]');
      o.acct=txt('[data-qbacctheld="ENGUQ"]');o.acctSum=txt('[data-qbfold="account"] [data-qbfoldsum]');o.listSum=txt('[data-qbfold="list"] [data-qbfoldsum]');
      var sp=q('[data-qbstop]');o.stopTip=sp?(sp.getAttribute('title')||''):null;
      o.side=txt('[data-qblegpill="ENGUQ"]');
      return o;})();
    // DIP #424 LIVE: its row's held words and their colour, its live line, the hero note, the Account line(s), its rail beside (never inside)
    // the daily stop, the stop's own words, the trade list's chips, and any raw exec leg name (DIP_RSI ...) drawn anywhere on the board
    r.dip=(function(){var o={},red=[cssCol('var(--attn-red)'),cssCol('var(--red)')],amb=cssCol('var(--attn-amber)'),wrn=cssCol('var(--warn)');
      function cw(e){var c=w.getComputedStyle(e).color;return red.indexOf(c)>=0?'red':(c===amb?'amber':(c===wrn?'warn':'ok'));}
      function tx(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;}
      function rd(sel){var e=q(sel);return e?[tx(e),cw(e)]:null;}
      o.pill=rd('[data-qbheldpill="DIP"]');o.side=rd('[data-qblegpill="DIP"]');o.line=rd('[data-qbheld="DIP"]');o.live=txt('[data-qblive="DIP"]');
      o.gap=rd('[data-qbheldgap="DIP"]');o.acctHeld=rd('[data-qbacctheld="DIP"]');
      var ne=q('[data-qbheldnote="DIP"]');o.note=ne?[tx(ne),cw(ne)]:null;o.noteShown=ne?w.getComputedStyle(ne).display!=='none':null;
      o.acct=[].map.call(d.querySelectorAll('[data-qbacctdip]'),tx);o.acctPos=[].map.call(d.querySelectorAll('[data-qbacctpos]'),tx);
      o.detail=txt('[data-qbextra="DIP"]');o.rowRail=txt('[data-qbdiprowrail]');o.railCfg=txt('[data-qbraildip]');
      o.rails=[].map.call(d.querySelectorAll('[data-qbdiprail]'),function(e){return {st:e.getAttribute('data-qbdiprail'),txt:tx(e),col:cw(e),
        inStop:!!(e.closest('[data-qbstopbox]')||e.closest('[data-qbstop]')||e.querySelector('.qb-bar'))};});
      var sp=q('[data-qbstop]');o.stopWords=[sp?tx(sp):'',sp?(sp.getAttribute('title')||''):''].concat([].map.call(d.querySelectorAll('[data-qbstoplbl]'),tx)).join(' | ');
      o.chips=[].map.call(d.querySelectorAll('[data-lglist-frame="wb"] [data-lgfpick]'),function(b){return [b.getAttribute('data-lgfpick'),tx(b.closest('label'))];});
      var app=d.getElementById('app');o.raw=(((app&&app.textContent)||'').match(/DIP_[A-Z]+/g)||[]).slice(0,6);
      // each DIP trade row's strategy cell: its words, and whether the cell cuts them (a phone keeps the whole name: the mechanism goes under it)
      o.sym=[].filter.call(d.querySelectorAll('[data-lgtrade]'),function(e){var s=e.querySelector('.qb-trade-leg');return s&&/^DIP /.test((s.textContent||'').trim());})
        .map(function(e){var c=e.querySelector('.lg-c-sym');return c?[tx(c),c.scrollWidth>c.clientWidth+1]:[null,null];});
      return o;})();
    // NEXT TRADE (item 53): each [data-qbnext] line - its words, its colour (is it --text4, is it --text3), open or not, the rows its tap
    // opened ({label: value}, how many trades the Last 5 row lists and each of them in order), its tooltip, every colour drawn in it and the
    // ones that are neither --text4 nor --text5 (the labels' and the arrow's own grey) - and the Rails TOTAL CAP value
    r.next=(function(){var o={},g4=greyCol(),g3=cssCol('var(--text3)'),g5=cssCol('var(--text5)');
      function tx(e){return e?(e.textContent||'').replace(/\\s+/g,' ').trim():null;}
      [].forEach.call(d.querySelectorAll('[data-qbnext]'),function(e){
        var k=e.getAttribute('data-qbnext'),h=e.querySelector('[data-qbnextx]'),b=e.querySelector('[data-qbnextbody]'),rows=null,n5=null,l5=null,cols=[],off=[];
        if(b){rows={};[].forEach.call(b.querySelectorAll('.qbx-next-row'),function(rw){rows[tx(rw.querySelector('.qbx-next-k'))||'']=tx(rw.lastElementChild);
          if(rw.getAttribute('data-qbnextk')==='last5'){n5=rw.querySelectorAll('[data-qbnextt]').length;l5=[].map.call(rw.querySelectorAll('[data-qbnextt]'),tx);}});}
        [e].concat([].slice.call(e.querySelectorAll('*'))).forEach(function(x){var c=w.getComputedStyle(x).color;if(cols.indexOf(c)<0)cols.push(c);
          if(c!==g4&&c!==g5&&off.indexOf(c)<0)off.push(c);});
        var c0=w.getComputedStyle(e).color;
        o[k]={line:tx(e.querySelector('[data-qbnextline]')),grey:c0===g4,t3:c0===g3,expanded:h?h.getAttribute('aria-expanded'):null,body:rows,n5:n5,l5:l5,
          title:e.getAttribute('title'),cols:cols.slice(0,12),offGrey:off.slice(0,6)};});
      return o;})();
    var cpr=q('[data-qbcaprow]');r.caprow=cpr?((cpr.lastElementChild&&cpr.lastElementChild.textContent)||'').replace(/\\s+/g,' ').trim():null;
    var at=(d.getElementById('app')||{innerText:''}).innerText||'';r.badTok=(at.match(/NaN|undefined|\\[object Object\\]/g)||[]).slice(0,4);
    try{r.cantRead=w.eval('qbCantRead()');}catch(e){r.cantRead='ERR '+e;}
    r.visRead=w.__probeVisRead||null;w.__probeVisRead=null;
    try{r.cal=w.eval("JSON.stringify([qbIsSessionDay('2026-11-26'),qbIsSessionDay('2027-12-31'),qbIsSessionDay('2027-12-30'),qbCloseMins('2026-11-27'),qbIsSessionDay('2026-10-05')])");}catch(e){r.cal=null;}
    var sp=d.querySelector('[data-qbstop]');r.stop=sp?sp.getAttribute('data-qbstop'):null;r.stopTxt=sp?(sp.textContent||'').trim():null;
    var od=d.querySelector('[data-qbordersday]');r.orders=od?od.getAttribute('data-qbordersday'):null;r.ordersTxt=od?(od.textContent||'').trim():null;
    r.legtoday=txt('[data-qblegtoday]');
    // post-landing keeps: the hero's broker line, the NOISE row's TODAY figure, the System fold's host line (state, words, any green in it)
    r.legTodayVal=txt('[data-qblegtodayval="NOISE"]');
    var hb=q('[data-qbhost]');
    if(hb){var okc=cssCol('var(--attn-ok)');r.host=[hb.getAttribute('data-qbhost'),(hb.textContent||'').replace(/\\s+/g,' ').trim(),
      [].some.call(hb.querySelectorAll('*'),function(e){return w.getComputedStyle(e).color===okc;})];}else r.host=null;
    r.asof=txt('[data-qbasof]');
    r.eqStale=!!d.querySelector('[data-qbeqstale]');
    r.keelwarn=txt('[data-qbkeelwarn]');
    r.miniSilent=txt('[data-qbminisilent]');
    r.miniPill=txt('[data-qbminipill]');
    r.ordSum=txt('[data-qbfold="orders"] [data-qbfoldsum]');
    var mp=q('[data-qbminipill]');r.miniPillHtml=mp?mp.innerHTML:null;
    var om=q('[data-qbordmode]');r.ordModeHtml=om?om.innerHTML:null;
    var eqs=q('[data-qbeqstale]');r.eqWhy=eqs?eqs.getAttribute('title'):null;
    r.pin=w.__probePin||null;w.__probePin=null;
    r.onLine=w.navigator.onLine;
    r.miniTxt=txt('.qbx-orders-mini');
    r.ordMode=txt('[data-qbordmode]');
    r.keelLine=txt('[data-qbkeelline="NOISE"]');
    var ec=q('[data-qbeqchg]');r.eqChg=ec?ec.getAttribute('data-qbeqchg'):null;r.eqChgOp=effOp(ec);
    var rc=q('[data-qbrecon]');r.recon=rc?rc.getAttribute('data-qbrecon'):null;r.reconTxt=rc?(rc.textContent||'').replace(/\\s+/g,' ').trim():null;
    // KEEPS CHECKLIST: the hero's note (the since line, then the amber broker line when a trade is book-only) with each child's tooltip, and the System fold's host line
    var hn=q('#qb-hero-note');
    // v91.75: the broker caveat moved from the hero's 'details' fold into the status line's fold ([data-qbstmore])
    var hnl=[].slice.call(hn?hn.querySelectorAll(':scope>div'):[]).concat([].slice.call(d.querySelectorAll('[data-qbstmore]>[data-qbbroker]')));
    r.heroNote=[].map.call(hnl,function(e){return (e.textContent||'').replace(/\\s+/g,' ').trim();});
    r.heroNoteTitles=[].map.call(hnl,function(e){return e.getAttribute('title')||'';});
    var hl=null;[].forEach.call(d.querySelectorAll('#qbf-system div'),function(e){if(hl===null&&!e.querySelector('div')&&/^Running on /.test((e.textContent||'').trim()))hl=(e.textContent||'').replace(/\\s+/g,' ').trim();});
    r.hostLine=hl;
    r.opNotToday=effOp(q('[data-qbnottoday]'));
    r.opStop=effOp(q('[data-qbstop]'));
    r.opLegToday=effOp(q('[data-qblegtoday]'));
    r.lastTick=(q('[data-qblasttick]')||{getAttribute:function(){return null;}}).getAttribute('data-qblasttick');
    r.tab=w.eval('activeTab');
    // the box's own flags in the hero (not the freshness chips): drawn grey (--text4) or not
    var grey=greyCol();
    r.flags={};
    [].forEach.call(d.querySelectorAll('#qb-hero-chips span:not([data-qbfresh])'),function(e){
      var t=(e.textContent||'').trim();if(t&&!(t in r.flags))r.flags[t]=w.getComputedStyle(e).color===grey?'grey':'colour';});
    // v91.75: the short fills chip keeps the full FILLS BEHIND BACKTEST words in its hover
    var fbc=q('[data-qbfillsbehind]');r.fillsTip=fbc?fbc.getAttribute('title'):null;
    // would the full-doc listener run on HOME / on the board (signed in, page visible)? It must be the
    // board's only (QUOTA in index.html). db/auth/visibility stubbed, then put back
    function wants(tab,sub){return w.eval("(function(){var sd=db,sa=auth,st=activeTab,ss=augurSub;try{db={};auth={currentUser:{uid:'probe-uid'}};activeTab='"+tab+"';augurSub='"+sub+"';"
      +"Object.defineProperty(document,'visibilityState',{configurable:true,get:function(){return 'visible';}});"
      +"return _qqqExecWantsLive();}catch(e){return 'ERR '+e;}finally{db=sd;auth=sa;activeTab=st;augurSub=ss;try{delete document.visibilityState;}catch(e2){}}})()");}
    r.wantsLiveHome=wants('home','qqqpaper');
    r.wantsLiveBoard=wants('augur','qqqpaper');
    return r;
  }
  function greyCol(){var d=D(),w=W(),p=d.createElement('span');p.style.color='var(--text4)';d.body.appendChild(p);var g=w.getComputedStyle(p).color;p.remove();return g;}
  function cssCol(v){var d=D(),w=W(),p=d.createElement('span');p.style.color=v;d.body.appendChild(p);var g=w.getComputedStyle(p).color;p.remove();return g;}
  // after the seed render: run the 30 s timer's body with the clock moved on, or land a .get() on HOME
  async function after(cfg){
    var w=W();
    if(cfg.visread){
      // the page shown again: on HOME 60 s and 400 s after the last read, then on the board 60 s after it.
      // loadQqqExec is swapped for a counter (no Firestore), qbOnPageShown is the visibility hook's body
      w.__probeVisRead=w.eval("(function(){var orig=loadQqqExec,n=0,res=[];try{loadQqqExec=function(){n++;};"
        +"Object.defineProperty(document,'visibilityState',{configurable:true,get:function(){return 'visible';}});"
        +"[['home',60000],['home',400000],['augur',60000]].forEach(function(c){activeTab=c[0];window._qqqExecLoading=false;window._qqqExecTriedAt=Date.now()-c[1];n=0;qbOnPageShown();res.push(n);});"
        +"return res;}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}finally{loadQqqExec=orig;activeTab=window.__probeTab||'augur';window._qqqExecTriedAt=0;try{delete document.visibilityState;}catch(e2){}}})()");
      return 'OK';
    }
    if(cfg.cachesnap){
      // the listener error was 61 s ago, so the board's listener re-attaches; its first snapshot is cached
      var rc=w.eval("(function(){var sd=db,sa=auth;window.__probeRestore=function(){db=sd;auth=sa;try{delete document.visibilityState;}catch(e2){}};try{"
        +"window._qqqExecLiveErrorAt=Date.now()-61000;window._qqqExecUnsub=null;window._qqqExecLive=false;"
        +"var doc=JSON.parse(window.__probeFixJson),snap={exists:true,data:function(){return doc;},metadata:{fromCache:true}};"
        +"var ref={get:function(){return new Promise(function(){});},onSnapshot:function(a,b){var next=typeof a==='function'?a:b;setTimeout(function(){next(snap);},0);return function(){};}};"
        +"db={collection:function(){return {doc:function(){return {collection:function(){return {doc:function(){return ref;}};}};}};}};"
        +"auth={currentUser:{uid:'probe-uid'}};"
        +"Object.defineProperty(document,'visibilityState',{configurable:true,get:function(){return 'visible';}});"
        +"_qqqExecEnsureLive();window.__probeRestore();return window._qqqExecUnsub?'OK':'the listener did not attach';"
        +"}catch(e){window.__probeRestore();return 'ERR '+(e&&e.stack?e.stack:e);}})()");
      await sleep(150);
      w.eval("window._qqqExecUnsub=null;window._qqqExecLastRenderAt=0;if(typeof qbFreshTick==='function')qbFreshTick();renderApp();");
      return rc;
    }
    if(cfg.tick){
      w.__qbNowMs=cfg.tickTo;w._qqqExecLastRenderAt=0;
      return w.eval("(function(){try{qbFreshTick();return 'OK';}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
    }
    if(cfg.fetch){
      var pinTb0=null;
      if(cfg.pin){
        // let renderApp's own pins (rAF, 400 ms, fonts.ready) all run first: only the chip's refresh may re-pin after the read
        try{var fr0=D().fonts;if(fr0&&fr0.ready)await Promise.race([fr0.ready,sleep(5000)]);}catch(e){}
        await sleep(700);
        await settleTopbar();
        var tb0=D().querySelector('#app .topbar');pinTb0=tb0?tb0.offsetHeight:null;
        // Measured in the same turn as the read, right after the page's own handler (the next callback on
        // the same promise), scrolled 600 px with layout forced. Nothing else can run in between: on a busy
        // machine headless Chrome delivers the phone resize event and renderApp's first-frame pin late, and
        // either one landing after the read re-pinned the strip and hid a chip that does not (review 6).
        w.__probeMeasurePin=function(){
          var d=D(),tb=d.querySelector('#app .topbar'),sb=tb&&tb.nextElementSibling,ct=d.querySelector('#app .content'),sp=d.createElement('div');
          sp.style.height='3000px';if(ct)ct.appendChild(sp);
          w.scrollTo(0,600);
          var pin={tbH0:pinTb0,scrollY:Math.round(w.scrollY)};
          if(tb&&sb){var tr=tb.getBoundingClientRect(),sr=sb.getBoundingClientRect();
            pin.tbH1=tb.offsetHeight;pin.tbBottom=Math.round(tr.bottom);pin.subTop=Math.round(sr.top);pin.subStyleTop=sb.style.top;pin.subPos=sb.style.position;}
          w.scrollTo(0,0);sp.remove();
          return pin;
        };
      }
      w.__probeFetchJson=JSON.stringify(cfg.fetch);w.__qbNowMs=cfg.tickTo;w.__probePinNow=!!cfg.pin;
      var res=w.eval("(function(){var sd=db,sa=auth;window.__probeRestore=function(){db=sd;auth=sa;};try{"
        +"var doc=JSON.parse(window.__probeFetchJson),snap={exists:true,data:function(){return doc;},metadata:{fromCache:false}};"
        +"var got=Promise.resolve(snap),ref={get:function(){return got;},onSnapshot:function(){return function(){};}};"
        +"db={collection:function(){return {doc:function(){return {collection:function(){return {doc:function(){return ref;}};}};}};}};"
        +"auth={currentUser:{uid:'probe-uid'}};window._qqqExecLoading=false;loadQqqExec(null,true);"
        +"if(window.__probePinNow)got.then(function(){try{window.__probePin=window.__probeMeasurePin();}catch(e){window.__probePin={err:String(e)};}});"
        +"return 'OK';"
        +"}catch(e){window.__probeRestore();return 'ERR '+(e&&e.stack?e.stack:e);}})()");
      await sleep(150);
      try{w.__probeRestore();}catch(e){}
      w.__probePinNow=false;
      return res;
    }
    return null;
  }
__TLJS__
__S11JS__
  async function runCase(nm,cfg){
    var r={};
    await setVp(cfg.vp);
    drain();
    try{r.call=seed(cfg);}catch(e){r.call='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(200);
    if(cfg.tick||cfg.fetch||cfg.visread||cfg.cachesnap){try{r.after=await after(cfg);}catch(e){r.after='ERR '+(e&&e.stack?e.stack:e);}await sleep(300);}
    try{Object.assign(r,sample(cfg.tl!==false));}catch(e){r.sampleErr=String(e&&e.stack?e.stack:e);}
    // DIP #424 LIVE: the trade list's DIP chip keeps every lot of the family and nothing else (then ALL again)
    if(cfg.dipChip){try{var cb=q('[data-lglist-frame="wb"] [data-lgfpick="DIP"]');r.dipChip={label:cb?(cb.closest('label').textContent||'').trim():null,legs:null};
      if(cb){cb.click();await sleep(150);r.dipChip.legs=[].map.call(D().querySelectorAll('[data-lgtrade] .qb-trade-leg'),function(e){return (e.textContent||'').trim();});
        var ab=q('[data-lglist-frame="wb"] [data-lgfclear]');if(ab){ab.click();await sleep(150);}}}catch(e){r.dipChip={err:String(e&&e.stack?e.stack:e)};}}
    // NEXT TRADE (item 53): a tap opens the NOISE next-trade list, a redraw keeps it open, a second tap shuts it; the row's own detail stays as it was
    if(cfg.nextClick){try{var nc={},rd=function(){var h=q('[data-qbnextx="NOISE"]');return {exp:h?h.getAttribute('aria-expanded'):null,body:!!q('[data-qbnextbody="NOISE"]')};};
      var rw0=function(){var e=q('.qbx-side [data-lgrow="NOISE"]');return e?e.getAttribute('aria-expanded'):null;};
      nc.before=rd();nc.row0=rw0();var hx=q('[data-qbnextx="NOISE"]');
      if(hx){hx.click();await sleep(150);nc.open=rd();W().eval('renderApp()');await sleep(150);nc.redraw=rd();
        var h2=q('[data-qbnextx="NOISE"]');if(h2){h2.click();await sleep(150);}nc.shut=rd();nc.row1=rw0();}
      // the keyboard: the header is a button in the tab order; Enter opens it, Space shuts it, and after each redraw the focus is on it again
      var fk=function(){var a=D().activeElement;return a?((a.getAttribute&&a.getAttribute('data-qbnextx'))||a.tagName):null;};
      var kpress=async function(k){var h=q('[data-qbnextx="NOISE"]');if(!h)return;h.focus();
        h.dispatchEvent(new (W().KeyboardEvent)('keydown',{key:k,bubbles:true,cancelable:true}));await sleep(150);};
      var h3=q('[data-qbnextx="NOISE"]');nc.role=h3?h3.getAttribute('role'):null;nc.tabindex=h3?h3.getAttribute('tabindex'):null;
      await kpress('Enter');nc.kopen=rd();nc.kfocus1=fk();
      await kpress(' ');nc.kshut=rd();nc.kfocus2=fk();
      r.nextClick=nc;}catch(e){r.nextClick={err:String(e&&e.stack?e.stack:e)};}}
    Object.assign(r,drain());
    out.cases[nm]=r;
  }
  async function interact(){
    var w=W(),d=D(),res={};
    await setVp('laptop');
    drain();
    // ENGU-Q #335 (flat since 2026-09-28, a no-order tracker) is the page's retired leg: the Retired fold's open / close / remember
    try{res.seed=seed({vp:'laptop',theme:'dark'});}catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(200);
    try{
      // 1. the Retired group (a fold of the shared list) opens and closes, and the choice is kept for this viewer; opened it lists
      // ENGU-Q #335 and the rows add up (the whole list is read open, for the judge to add up against the account's figure)
      var none={getAttribute:function(){return null;}};
      // v91.89 (owner 11-22): Retired is its own 'retired (n)' fold ([data-lggrp="retired"], el_qb_retired_open), closed by default;
      // SHADOW is a plain labelled group (no fold) drawn only while the box lists a shadow leg
      var rb=q('.qbx-side [data-lggrp="retired"]');
      if(rb){rb.click();await sleep(80);}
      var st=null;try{st=w.localStorage.getItem('el_qb_retired_open');}catch(e){}
      res.open={expanded:(q('.qbx-side [data-lggrp="retired"]')||none).getAttribute('aria-expanded'),
        rows:d.querySelectorAll('.qbx-side [data-lggroup="retired"] [data-lgrow="ENGUQ"]').length,engu:!!q('.qbx-side [data-lggroup="retired"] [data-lgrow="ENGUQ"]'),stored:st,list:listRead()};
      rb=q('.qbx-side [data-lggrp="retired"]');
      if(rb){rb.click();await sleep(80);}
      res.closed={expanded:(q('.qbx-side [data-lggrp="retired"]')||none).getAttribute('aria-expanded'),
        rows:d.querySelectorAll('.qbx-side [data-lggroup="retired"] [data-lgrow]').length};
      var grp=function(k){var l=listRead();return l?l.groups.filter(function(g){return g.key===k;})[0]||null:null;};
      res.shadow={group:grp('shadow')};
      // 1c. a leg row opens its detail right under it and closes again
      var lr=q('.qbx-side [data-lgrowmore="NOISE"]'),ld={};
      if(lr){lr.click();await sleep(80);
        var r2=q('.qbx-side [data-lgrowmore="NOISE"]'),ex=q('.qbx-side [data-lgrowmorebody="NOISE"]');
        ld.expanded=r2?r2.getAttribute('aria-expanded'):null;
        ld.detail=(ex&&!ex.hidden)?(ex.textContent||'').replace(/\\s+/g,' ').trim():null;
        lr=q('.qbx-side [data-lgrowmore="NOISE"]');if(lr){lr.click();await sleep(80);}
        var r3=q('.qbx-side [data-lgrowmore="NOISE"]'),ex3=q('.qbx-side [data-lgrowmorebody="NOISE"]');
        ld.expandedAfter=r3?r3.getAttribute('aria-expanded'):null;
        ld.detailAfter=!!(ex3&&!ex3.hidden&&ex3.querySelector('.qb-leg-detail'));}
      res.legrow=ld;
      // 1d. the note toggle beside a run number shows that leg's note under its row and leaves the row's detail shut; a second tap hides it
      var ib=q('.qbx-side [data-qbleginfo="NOISE"]'),inf={};
      if(ib){
        var ex0=q('.qbx-side [data-qbextra="NOISE"]');
        inf.titleBefore=ib.getAttribute('title');inf.noteBefore=ex0?(ex0.textContent||''):'';
        ib.click();await sleep(80);
        var rw1=q('.qbx-side [data-lgrow="NOISE"]'),ex1=q('.qbx-side [data-qbextra="NOISE"]'),ib1=q('.qbx-side [data-qbleginfo="NOISE"]');
        inf.expanded=rw1?rw1.getAttribute('aria-expanded'):null;
        inf.note=ex1?(ex1.textContent||''):'';
        inf.detail=!!q('.qbx-side [data-qbextra="NOISE"] .qb-leg-detail');
        inf.title=ib1?ib1.getAttribute('title'):null;
        if(ib1){ib1.click();await sleep(80);}
        var rw2=q('.qbx-side [data-lgrow="NOISE"]'),ex2=q('.qbx-side [data-qbextra="NOISE"]');
        inf.expandedAfter=rw2?rw2.getAttribute('aria-expanded'):null;
        inf.noteAfter=ex2?(ex2.textContent||''):'';
      }
      res.info=inf;
      // 2. a scrub writes the hero and leaving puts it back (no re-render)
      var sv=q('#qb-lg-chart > svg'),sc={};
      if(sv){
        var rc=sv.getBoundingClientRect(),y=rc.top+rc.height/2;
        sc.big0=txt('#qb-hero-value');sc.today0=txt('#qb-hero-today');
        sv.dispatchEvent(new w.PointerEvent('pointermove',{clientX:rc.left+2,clientY:y,pointerType:'mouse',bubbles:true}));
        sc.tipStart=txt('#qb-lg-chart [data-lgdaily-tip]');sc.bigStart=txt('#qb-hero-value');sc.todayStart=txt('#qb-hero-today');sc.held=!!w._qbChartHoverActive;
        sc.sameSvg=q('#qb-lg-chart > svg')===sv;
        sv.dispatchEvent(new w.PointerEvent('pointermove',{clientX:rc.right-1,clientY:y,pointerType:'mouse',bubbles:true}));
        sc.tipEnd=txt('#qb-lg-chart [data-lgdaily-tip]');sc.bigEnd=txt('#qb-hero-value');sc.rangeEnd=txt('#qb-hero-range');
        sv.dispatchEvent(new w.PointerEvent('pointerleave',{clientX:rc.right+5,clientY:y,pointerType:'mouse',bubbles:true}));
        sc.bigAfter=txt('#qb-hero-value');sc.todayAfter=txt('#qb-hero-today');sc.heldAfter=!!w._qbChartHoverActive;
      }
      res.scrub=sc;
      // the CAVEATS switch: the hatched days are drawn hidden, a tap shows them, a second tap hides them again
      var cvN=function(){return [].filter.call(d.querySelectorAll('#qb-lg-chart > svg [data-lgband]'),function(e){return e.getAttribute('visibility')!=='hidden';}).length;};
      var cvB=function(){return q('[data-lgcavslot="qb"] [data-lgcav]');},cv={n:d.querySelectorAll('#qb-lg-chart > svg [data-lgband]').length,before:cvN()};
      if(cvB()){cvB().click();await sleep(120);cv.on=cvN();cv.onP=cvB()?cvB().getAttribute('aria-checked'):null;if(cvB())cvB().click();await sleep(120);cv.after=cvN();}
      res.cav=cv;
      // 3. a legend switch is remembered for this viewer
      var lb=q('.qbx-chart .lg-legend [data-lgline="0"]'),lg={};
      if(lb){lb.click();await sleep(60);
        var lb2=q('.qbx-chart .lg-legend [data-lgline="0"]');lg.off=!!(lb2&&lb2.classList.contains('off'));
        try{lg.stored=w.localStorage.getItem('el_lg_lines_webull');}catch(e){}}
      res.legend=lg;
      // 4. the More stats fold (LEDGER step 6) opens with the shared groups + Account, closes, and is remembered
      var mb=q('[data-lgmore="qb"]'),fo={};
      if(mb){
        fo.before=mb.getAttribute('aria-expanded');mb.click();await sleep(80);
        var mb2=q('[data-lgmore="qb"]');fo.open=mb2?mb2.getAttribute('aria-expanded'):null;
        var pn=q('#qb-more');fo.panel=pn?(pn.hasAttribute('hidden')?'hidden':'shown'):null;
        fo.groups=[].map.call(d.querySelectorAll('#qb-more [data-lgmsgroup]'),function(g){return g.getAttribute('data-lgmsgroup');});
        fo.acct=[].map.call(d.querySelectorAll('#qb-more [data-lgmsgroup="Account"] .lg-ms-row .l'),function(e){return (e.textContent||'').trim();});
        fo.vals=moreRead().vals;
        fo.bad=((pn&&pn.innerText)||'').match(/NaN|undefined|\\[object Object\\]/g)||[];
        try{fo.stored=w.localStorage.getItem('el_qb_morestats_open');}catch(e){}
        if(mb2){mb2.click();await sleep(80);}
        var mb3=q('[data-lgmore="qb"]');fo.closed=mb3?mb3.getAttribute('aria-expanded'):null;
        var pn3=q('#qb-more');fo.panelAfter=pn3?(pn3.hasAttribute('hidden')?'hidden':'shown'):null;
        try{fo.stored2=w.localStorage.getItem('el_qb_morestats_open');}catch(e){}
      }
      res.fold=fo;
      // 5. the shared calendar (LEDGER step 7): its day taps, month arrows, fold and what a reload finds
      var ca={};
      ca.start=calRead();
      var spy=[],proto=w.Element.prototype,so=proto.scrollIntoView;
      proto.scrollIntoView=function(o){spy.push({day:this.getAttribute?this.getAttribute('data-qbday'):null,id:this.id||null,opt:o||null});};
      try{
        var db=q('[data-lgcalday="2026-10-02"]');
        if(db){db.click();await sleep(60);var rr=q('[data-qbday="2026-10-02"]');ca.tapOct=spy.slice();ca.flashOct=!!(rr&&rr.classList.contains('lg-flash'));
          var all=d.querySelectorAll('[data-qbday="2026-10-02"]');ca.octRows=all.length;ca.octFirstIsTapped=!!(rr&&all[0]===rr);}
        var eb=q('[data-lgcal="qb"][data-lgcalmo="-1"]');
        if(eb){eb.click();await sleep(80);}
        ca.sept=calRead();
        try{ca.storedMonth=w.localStorage.getItem('el_qb_cal_month');}catch(e){}
        ca.memMonth=w._qqqCalMonth||null;
        spy.length=0;
        var d2=q('[data-lgcalday="2026-09-23"]');
        if(d2){d2.click();await sleep(60);ca.tapSep=spy.slice();}
        var fw0=fr.style.width;fr.style.width='1000px';await sleep(60);w.eval('renderApp();');await sleep(120);   // the fold row exists below 1100 px only
        var fb=q('[data-lgcalfold="qb"]');
        if(fb&&fb.getAttribute('aria-expanded')!=='true'){fb.click();await sleep(80);fb=q('[data-lgcalfold="qb"]');}
        if(fb){fb.click();await sleep(80);}
        ca.closed=calRead();
        try{ca.storedOpen=w.localStorage.getItem('el_qb_cal_open2');}catch(e){}
        // a reload: nothing in memory, the stored choices kept
        w.eval("window._qqqCalMonth=null;window._qbCalOpen=null;renderApp();");await sleep(120);
        ca.reload=calRead();
        fb=q('[data-lgcalfold="qb"]');
        if(fb){fb.click();await sleep(80);}
        ca.reopen=calRead();
        try{ca.storedOpen2=w.localStorage.getItem('el_qb_cal_open2');}catch(e){}
        fr.style.width=fw0;await sleep(60);w.eval('renderApp();');await sleep(120);
        var lb=q('[data-lgcal="qb"][data-lgcalmo="1"]');
        if(lb){lb.click();await sleep(80);}
        ca.oct=calRead();
        // 5b. the trade list shows only its newest rows until SHOW MORE: a tap on a day whose rows are not on the page yet draws every
        // row first, then scrolls to that day's newest trade
        w.eval("window._qeTradesShown=1;renderApp();");await sleep(120);
        var fd=q('[data-lgcal="qb"] button[data-lgcalday]');
        ca.moreDay=fd?fd.getAttribute('data-lgcalday'):null;
        ca.moreRowsBefore=rowsN();
        ca.moreHadRow=!!(ca.moreDay&&q('[data-qbday="'+ca.moreDay+'"]'));
        spy.length=0;
        if(fd){fd.click();await sleep(100);}
        ca.moreSpy=spy.slice();
        ca.moreRowsAfter=rowsN();
        ca.moreHasRow=!!(ca.moreDay&&q('[data-qbday="'+ca.moreDay+'"]'));
        w.eval("window._qeTradesShown=null;renderApp();");await sleep(80);
      }finally{proto.scrollIntoView=so;}
      res.cal=ca;
      // 6. the Table view names every strategy with its run number too (family + run number on every trade row). LEDGER step 8: the shared
      // frame's LIST | TABLE switch replaces the old segmented control
      var tb=q('[data-lgview="table"]'),tv={};
      if(tb){tb.click();await sleep(100);
        tv.legs=[].map.call(d.querySelectorAll('tr[data-lgtrade] .qb-trade-leg'),function(e){return (e.textContent||'').trim();});
        tv.days=[].map.call(d.querySelectorAll('tr[data-lgtrade]'),function(e){return e.getAttribute('data-qbday');});
        var lb2=q('[data-lgview="list"]');
        if(lb2){lb2.click();await sleep(100);}}
      res.table=tv;
      // 7. LEDGER step 12: the list's Filters row opens in place, is remembered, closes
      try{res.filt=await filtCycle();}catch(e){res.filt={threw:String(e&&e.stack?e.stack:e)};}
    }catch(e){res.threw=String(e&&e.stack?e.stack:e);}
    await sleep(60);
    res.errs=drain();
    out.inter=res;
  }
  async function boot(){
    var w=W();
    try{
      out.VERSION=out.VERSION||w.eval('typeof VERSION!=="undefined"?VERSION:null');
      out.renderApp=typeof w.renderApp;
      sink=hook(w);
    }catch(e){out.err=String(e);finish('hookfail');return false;}
    if(out.renderApp!=='function'){finish('noboot');return false;}
    out.authSettled=await waitFor(function(){return !!D().getElementById('tsu');},12000);
    try{w.eval('renderAuth=function(){};');}catch(e){out.notes.push('renderAuth stub: '+e);}
    await sleep(200);
    drain();
    overlays();
    // the page's own inline styles (<html>, <body>, #app) before anything ran: every seed puts them back, so a panel that leaves room behind
    // (a padding, a margin) in one run is measured against the pristine page in the next
    try{var d1=D();PS0=[d1.documentElement.getAttribute('style'),d1.body.getAttribute('style'),(d1.getElementById('app')||d1.body).getAttribute('style')];}catch(e){PS0=null;}
    return true;
  }
  fr.addEventListener('load',function(){
    setTimeout(async function(){
      if(phase===0){
        phase=1;
        if(!(await boot()))return;
        if(HAS('cases'))for(var i=0;i<CASES.length;i++)await runCase(CASES[i][0],CASES[i][1]);
        if(HAS('tog')){
        if(!HAS('cases'))await runCase('__tl',{vp:'phone',theme:'mono'});delete out.cases.__tl;   // the runs below start from a drawn board
        // owner 11-18: the trade table scrolls on its own; a box refresh (renderApp) must keep the reader's place in it, not shoot it to the top
        try{var isw=W(),isd=D(),ist=isd.createElement('style');ist.textContent='.lg-tl-wrap{max-height:160px!important;overflow:auto!important}';isd.head.appendChild(ist);var isv0=isw._qeTradesView;isw._qeTradesView='table';isw.renderApp();
          await new Promise(function(r){setTimeout(r,200);});var tw=isd.querySelector('.lg-tl-wrap');out.iscroll={has:!!tw};
          if(tw){tw.scrollTop=60;tw.dispatchEvent(new isw.Event('scroll'));out.iscroll.before=tw.scrollTop;isw.renderApp();await new Promise(function(r){setTimeout(r,300);});
            var tw2=isd.querySelector('.lg-tl-wrap');out.iscroll.after=tw2?tw2.scrollTop:null;out.iscroll.fresh=tw2!==tw;}
          ist.remove();isw._qeTradesView=isv0;isw.renderApp();}catch(e){out.iscroll={threw:String(e&&e.stack?e.stack:e)};}
        // STRATEGY SWITCHES (board 477, 12-31): all on by default; the headline counts every strategy whatever the switches say, a switch changes the chart alone and its total says so
        try{var TV=null;for(var tj=0;tj<VARS.length;tj++)if(/^DIP #424 live: ORB [+] NOISE open/.test(VARS[tj].name)){TV=VARS[tj];break;}
          out.tog={has:!!TV};
          if(TV){var rd=function(){var d=D(),h=d.querySelector('.qbx-hero .lg-hero-big')||d.querySelector('.qbx-hero [class*="big"]'),ex=d.querySelector('.lg-hero-excl'),
              lg=d.querySelector('#qb-lg-chart > svg')||d.querySelector('.qbx-chart svg');
              return {net:h?h.textContent.trim():null,excl:ex?ex.textContent.trim():null,key:(d.querySelector('.qbx-chart [data-lgckeytotal]')||{}).textContent||'',curve:lg?lg.innerHTML.length+'|'+(lg.innerHTML.match(/ d="[^"]{0,80}/)||[''])[0]:null,
                sw:[].slice.call(d.querySelectorAll('[data-lglist="qb"] [data-lgsw]')).filter(function(x){return x.offsetWidth>0&&x.offsetHeight>0;}).map(function(x){return x.getAttribute('data-lgsw')+':'+(x.classList.contains('on')?1:0);})};};
            await runCase('__tog',{vp:'laptop',theme:'dark',fix:Object.assign({},TV.doc,{shadow_trades:SHB}),nowMs:TV.renderMs||TV.nowMs,legsDefault:true});delete out.cases.__tog;
            await new Promise(function(r){setTimeout(r,300);});   // the same wait as after each switch: the first drawing may still be settling its height
            out.tog.def=rd();
            var dsw=D().querySelector('[data-lglist="qb"] [data-lgsw="DIP"]');if(dsw){dsw.click();await new Promise(function(r){setTimeout(r,300);});}
            out.tog.dipOff=rd();
            dsw=D().querySelector('[data-lglist="qb"] [data-lgsw="DIP"]');if(dsw){dsw.click();await new Promise(function(r){setTimeout(r,300);});}
            out.tog.dipOn=rd();
            var osw=D().querySelector('[data-lglist="qb"] [data-lgsw="ORB"]');if(osw){osw.click();await new Promise(function(r){setTimeout(r,300);});}
            out.tog.orbOff=rd();
            try{out.tog.stored=W().localStorage.getItem('el_qb_legs_off');}catch(e){}
            // SHADOW SWITCHES (owner 11-18; one flat list since 11-30): off by default; a switched-on shadow leg draws its solid line and is IN the headline at once
            // (board 183: no LIVE / WHAT-IF view), and leaves both again when it is switched off
            var shs=[].slice.call(D().querySelectorAll('[data-lglist="qb"] [data-lgsw^="sh:"]'));out.tog.shN=shs.length;out.tog.shOnDef=shs.filter(function(x){return x.classList.contains('on');}).length;
            out.tog.views=D().querySelectorAll('[data-lgvboard="qb"][data-lgvview]').length;
            var shl=function(){return [].map.call(D().querySelectorAll('.qbx-chart [data-lgline][data-lglegshadow]'),function(b){return (b.querySelector('.nm')||b).textContent;}).filter(function(t){return !!t;});};
            out.tog.shLinesDef=shl().length;
            if(shs.length){var shKeys=shs.map(function(x){return x.getAttribute('data-lgsw');}),swq=function(k){return [].filter.call(D().querySelectorAll('[data-lglist="qb"] [data-lgsw]'),function(x){return x.getAttribute('data-lgsw')===k;})[0]||null;};
              for(var si=0;si<shKeys.length;si++){var sb1=swq(shKeys[si]);sb1.click();await new Promise(function(r){setTimeout(r,300);});if(shl().length){out.tog.shPick=shKeys[si];break;}
                swq(shKeys[si]).click();await new Promise(function(r){setTimeout(r,300);});}
              if(out.tog.shPick){var r2=rd();out.tog.shNet=r2.net;out.tog.shLines=shl().length;out.tog.shRow=(function(){var b=swq(out.tog.shPick).closest('[data-lgrow]');return b?{off:b.classList.contains('off'),val:(b.querySelector('.lg-row-val')||{}).textContent}:null;})();
                out.tog.shDash=[].map.call(D().querySelectorAll('#qb-lg-chart > svg path[data-lgshadow]'),function(e){return e.getAttribute('stroke-dasharray');});
                try{out.tog.shStored=W().localStorage.getItem('el_qb_sh_on');}catch(e){}
                swq(out.tog.shPick).click();await new Promise(function(r){setTimeout(r,300);});out.tog.shNetL=rd().net;out.tog.shLinesL=shl().length;}}
            try{var vr=W();vr._qbShOn=[];vr.localStorage.setItem('el_qb_sh_on','[]');vr.localStorage.removeItem('el_lgv_view_qb');vr.renderApp();await new Promise(function(r){setTimeout(r,300);});}catch(e){}
            // BOOK AS-IF on WEBULL PAPER. Owner 11-25 (board 183) and 11-30 (change log 93.30 / 93.31): the book legs the box does not trade are rows of the ONE
            // strategy list ([data-lgbkarow="bka:<id>"]), the book chips one line above the rows; no Books panel, no LIVE / WHAT-IF buttons, no what-if table.
            // A switch simply recomputes the board with or without that leg (in QQQ dollars here), and is remembered (el_bka_on_qb).
            try{var bw=W(),BK={};var LSb=bw.localStorage,dly0=LSb.getItem('el_lg_slines_qb'),wt3=function(){return new Promise(function(r){setTimeout(r,300);});};
              var cp=(bw._qbLgChart&&bw._qbLgChart.pts)||[],cds=cp.map(function(p){return p.date;}).filter(Boolean);var dA=cds[0]||'2026-10-01',dB=cds[cds.length-1]||dA;
              bw._bookLegs={books:{'463':{row:'Book #463 today',legs:[{id:'ORB314',name:'ORB314',run:'#314',instrument:'NQ'},{id:'NOISE422',name:'NOISE422',run:'#422',instrument:'NQ'},{id:'OPUS55a',name:'midday + late NQ',run:'#524',instrument:'NQ'},{id:'TTIBS300',name:'TTIBS300',run:'#300',instrument:'NQ'}]},
                'stk':{row:'stocks only',legs:[{id:'PICK6',name:'PICK6 stocks',run:'#511',instrument:'stock basket'},{id:'OPUS86a',name:'last-10-minutes',run:'#526',instrument:'stock basket'}]},
                '30':{row:'30',legs:[{id:'ORB314',name:'ORB314',run:'#314',instrument:'NQ'},{id:'PICK6',name:'PICK6 stocks',run:'#511',instrument:'stock basket'}]}}};
              bw._bookAsif={generated_at:'2026-11-21T21:10:00Z',data_end:dB,legs:{
                OPUS55a:{name:'midday + late NQ',kind:'futures',src:'replay',d:[dA,dB],p:[1000,-250],n:[1,1],data_end:dB,params_run:524,
                  qqq:{d:[dA,dB],p:[12.5,-3.1],n:[1,1],net:9.4,trades:2,shares:10,via:'QQQ/NQ ratio',rule:'QQQ $ = gross NQ points x (QQQ close / NQ close) x 10 sh - 2 x $0.01 x sh'}},
                TTIBS300:{name:'TTIBS300',kind:'futures',src:'replay',d:[dA],p:[500],n:[1],data_end:dB,params_run:300,qqq:{reason:'probe: no QQQ close'}},
                PICK6:{name:'PICK6 stocks',kind:'stock',src:'replay',d:[dA],p:[300],n:[1],data_end:dB,params_run:511},
                OPUS86a:{name:'last-10-minutes',kind:'stock',src:'replay',d:[dB],p:[-40],n:[1],data_end:dB,params_run:526}}};
              bw._bkaOn_qb=[];bw._bkaOpen_qb=null;LSb.removeItem('el_bka_on_qb');LSb.removeItem('el_bka_open_qb');LSb.removeItem('el_bka_panel_qb');
              var vwb0=LSb.getItem('el_lgv_view_qb');LSb.removeItem('el_lgv_view_qb');
              bw.renderApp();await wt3();
              var _BL='[data-lglist="qb"]',CS=function(e){return W().getComputedStyle(e);},bsw=function(id){return D().querySelector(_BL+' [data-bkaboard="qb"][data-bkasw="'+id+'"]');};
              BK.gone={panel:D().querySelectorAll('[data-bka="qb"]').length,view:D().querySelectorAll('[data-lgvboard="qb"][data-lgvview]').length};
              var bs=function(){var d=D(),c=W()._qbLgChart||{lines:[]},o=rd();
                o.lists=d.querySelectorAll(_BL+'.lg-list').length;
                o.grps=[].map.call(d.querySelectorAll(_BL+' > [data-lggroup]'),function(g){var h=g.querySelector('.lg-grp-hd');return [g.getAttribute('data-lggroup'),h?h.textContent.trim():''];});
                o.chips=[].map.call(d.querySelectorAll('[data-bkash="qb"] [data-bkachip]'),function(e){return e.textContent.trim()+(e.classList.contains('on')?'*':'');});
                var ch0=d.querySelector('[data-bkash="qb"]'),rw0=d.querySelector(_BL+' [data-lgrow],'+_BL+' [data-lgbkarow]');
                o.chipsAbove=!!(ch0&&rw0&&(ch0.compareDocumentPosition(rw0)&4));o.inRail=!!d.querySelector('.qbx-side [data-bkash="qb"]')&&!!d.querySelector('.qbx-side [data-lgbkarow]');
                // board 363: the chips of the books that hold a strategy stand in its row's expansion; board 388: a strategy that trades here has the blue dot, no word
                var _tg=function(e,k){var b=d.querySelector(_BL+' [data-lgrowmorebody="'+k+'"]');return [].map.call([].slice.call(e.querySelectorAll('[data-bkabtag]')).concat(b?[].slice.call(b.querySelectorAll('[data-bkabtag]')):[]),function(x){return x.getAttribute('data-bkabtag');});};
                o.legs=[].map.call(d.querySelectorAll(_BL+' [data-lgbkarow]:not([data-lgbkarow^="~old:"])'),function(e){var id=String(e.getAttribute('data-lgbkarow')).replace(/^bka:/,''),sw=e.querySelector('.lg-sw:not(.lg-sw-ph)'),kd=e.querySelector('[data-lgkind]'),g=e.closest('[data-lggroup]'),
                    b=[].filter.call(d.querySelectorAll(_BL+' [data-lgrowmorebody]'),function(x){return x.getAttribute('data-lgrowmorebody')==='bka:'+id;})[0],n=b?b.querySelector('.lg-x-nil'):null,ds=b?b.querySelector('.lg-x-desc'):null,i=e.querySelector('.lg-row-name i'),v=e.querySelector('.lg-row-val');
                  return {id:id,kind:kd?kd.getAttribute('data-lgkind'):null,grp:g?g.getAttribute('data-lggroup'):null,sw:sw?(sw.hasAttribute('data-bkasw')?'bkasw':(sw.hasAttribute('data-lgsw')?'lgsw':'?')):null,on:sw?sw.getAttribute('aria-checked'):null,
                    off:e.classList.contains('off'),val:v?v.textContent.trim():null,tags:_tg(e,'bka:'+id),dot:i?CS(i).backgroundColor:null,
                    why:n?n.textContent.replace(/\\s+/g,' ').trim():'',desc:ds?ds.textContent.replace(/\\s+/g,' ').trim():'',facts:b?[].map.call(b.querySelectorAll('.lg-ms-row'),function(r){return r.textContent.replace(/\\s+/g,' ').trim();}):[]};});
                // a leg the box trades keeps its own row: the 'live' tag, its strategy switch and the chips of the books that hold it
                o.live=[].map.call(d.querySelectorAll(_BL+' [data-lggroup="book"] [data-lgrow]'),function(e){var sw=e.querySelector('[data-lgsw]'),kd=e.querySelector('[data-lgkind]');
                  return {key:e.getAttribute('data-lgrow'),kind:kd?kd.getAttribute('data-lgkind'):(e.querySelector('.lg-row-name .lg-venue')?'live':null),on:sw?sw.getAttribute('aria-checked'):null,tags:_tg(e,e.getAttribute('data-lgrow'))};});
                o.sh=(c.lines||[]).filter(function(l){return l.shadow&&l.bka&&!l.whatif;}).map(function(l){return l.bka;});
                o.wi=(c.lines||[]).filter(function(l){return l.whatif;}).length;o.lineN=(c.lines||[]).length;
                o.tot=(c.pts&&c.pts.length)?c.pts[c.pts.length-1].v:null;
                var wi=d.querySelector('[data-bkawhatif="qb"]');o.whatif=wi?parseFloat(wi.getAttribute('data-bkawhatifv')):null;
                o.paths=[].map.call(d.querySelectorAll('#qb-lg-chart > svg path[data-lgshadow]'),function(e){return [e.getAttribute('data-lgshadow'),CS(e).stroke,e.getAttribute('stroke-width'),e.getAttribute('stroke-dasharray')];});
                o.legsh=[].map.call(d.querySelectorAll('.qbx-chart [data-lglegshadow]'),function(e){var ln=e.querySelector('line,rect');return [e.getAttribute('data-lglegshadow'),ln?CS(ln).stroke:'',!!e.querySelector('.lg-shmark')];});
                o.kpi=d.querySelectorAll('[data-bkakpi],[data-bkakpinone],[data-bkakcol]').length;var ksl=d.querySelector('#qb-bka-kpi');o.kslot=ksl?ksl.offsetHeight:0;
                o.strayTags=[].filter.call(d.querySelectorAll('.lgv-tag'),function(e){return !e.closest('[data-lgvbar]')&&CS(e).visibility!=='hidden'&&e.offsetParent;}).map(function(e){return e.textContent;});
                return o;};
              BK.s0=bs();
              if(bsw('OPUS55a')){bsw('OPUS55a').click();await wt3();BK.s1=bs();BK.stored=LSb.getItem('el_bka_on_qb');BK.daily=LSb.getItem('el_lg_slines_qb');
                if(bsw('PICK6')){bsw('PICK6').click();await wt3();BK.s3=bs();
                  // the readout in the chart lists each shadow leg's $ in its own colour
                  try{var sv=D().querySelector('#qb-lg-chart > svg'),rc=sv.getBoundingClientRect();
                    sv.dispatchEvent(new (W().PointerEvent)('pointermove',{clientX:rc.right-2,clientY:rc.top+40,pointerType:'mouse',bubbles:true,pointerId:7}));
                    BK.hover={rows:[].map.call(D().querySelectorAll('#qb-lg-chart [data-lgdaily-tip] [data-lgline-tip]'),function(e){var i=e.querySelector('i');return [e.textContent.replace(/\\s+/g,' ').trim(),i?CS(i).backgroundColor:null];}),
                      names:((W()._qbLgChart||{}).lines||[]).filter(function(l){return l.shadow;}).map(function(l){return [l.bka,l.name];})};
                    sv.dispatchEvent(new (W().PointerEvent)('pointerleave',{pointerType:'mouse',bubbles:true,pointerId:7}));}catch(e){BK.hover={err:String(e)};}
                  bsw('PICK6').click();await wt3();}
                bsw('OPUS55a').click();await wt3();BK.s2=bs();BK.stored2=LSb.getItem('el_bka_on_qb');
                // one click on a book chip: exactly that book's shadow legs on; a second click: off
                var ch3=D().querySelector('[data-bkash="qb"] [data-bkachip="30"]');if(ch3){ch3.click();await wt3();BK.s5=bs();ch3=D().querySelector('[data-bkash="qb"] [data-bkachip="30"]');ch3.click();await wt3();BK.s6=bs();}}
              // the ML shadow books' legs (382_keel, 525_hybrid; owner 11-23 'just one shadow section', since 11-30 the ONE list): rows of the same list with the
              // 'shadow' and 'ML' tags, no section of their own; their switch still writes el_bka_on_qb
              try{var Bq=bw._bookLegs;bw._bookLegs=JSON.parse(JSON.stringify(Bq));
                bw._bookLegs.books['382_keel']={row:'382 keel',legs:[{id:'NOISE382_keel',name:'NOISE382_keel',run:'#382',instrument:'NQ'}]};
                bw._bookLegs.books['525_hybrid']={row:'525 hybrid',legs:[{id:'DISC525_hybrid',name:'DISC525_hybrid',run:'#525',instrument:'stock'}]};
                bw.renderApp();await wt3();var ms=bs();BK.ml={lists:ms.lists,grps:ms.grps,rows:ms.legs.filter(function(x){return /_(keel|gate|hybrid)$/.test(x.id);})};
                bw._bkaOn_qb=[];LSb.removeItem('el_bka_on_qb');
                if(bsw('DISC525_hybrid')){bsw('DISC525_hybrid').click();await wt3();BK.ml.stored=LSb.getItem('el_bka_on_qb');}
                bw._bookLegs=Bq;}catch(e){BK.ml={err:String(e)};}
              bw._bkaOn_qb=[];bw._bkaOpen_qb=null;LSb.removeItem('el_bka_on_qb');LSb.removeItem('el_bka_open_qb');LSb.removeItem('el_bka_panel_qb');
              if(vwb0==null)LSb.removeItem('el_lgv_view_qb');else LSb.setItem('el_lgv_view_qb',vwb0);
              if(dly0==null)LSb.removeItem('el_lg_slines_qb');else LSb.setItem('el_lg_slines_qb',dly0);
              delete bw._bookLegs;delete bw._bookAsif;bw.renderApp();
              out.tog.bka=BK;
            }catch(e){out.tog.bka={threw:String(e&&e.stack?e.stack:e)};}
            // LEDGER VIEWS on WEBULL PAPER: a switched-on shadow leg is in the hero, the tiles, the chart and the calendar at once (board 183, owner 11-25: no LIVE |
            // WHAT-IF view), stacked DAILY bars, FIXED | RISK 1 %
            try{var vw=W(),LSv=vw.localStorage,LV={},dly2=LSv.getItem('el_lg_bars_qb'),shOn0=LSv.getItem('el_qb_sh_on'),shW0=vw._qbShOn;
              var wt=function(){return new Promise(function(r){setTimeout(r,300);});};
              var cp2=(vw._qbLgChart&&vw._qbLgChart.pts)||[],cds2=cp2.map(function(p){return p.date;}).filter(Boolean);var eA=cds2[0]||'2026-10-01',eB=cds2[cds2.length-1]||eA;
              vw._bookLegs={books:{'30':{row:'30',legs:[{id:'PICK6',name:'PICK6 stocks',run:'#511',instrument:'stock basket'}]}}};
              vw._bookAsif={generated_at:'2026-11-22T21:10:00Z',data_end:eB,legs:{PICK6:{name:'PICK6 stocks',kind:'stock',src:'replay',d:[eA,eB],p:[300,-100],n:[1,1],data_end:eB,params_run:511}}};
              LSv.removeItem('el_lgv_view_qb');LSv.removeItem('el_lgv_size_qb');vw._qbShOn=[];LSv.setItem('el_qb_sh_on','[]');vw._bkaOn_qb=[];LSv.removeItem('el_bka_on_qb');LSv.setItem('el_lg_bars_qb','0');
              var cc=function(c){var e=D().createElement('span');e.style.color=c;D().body.appendChild(e);var v=W().getComputedStyle(e).color;e.remove();return v;};
              var hv=function(){var d=D(),x=d.querySelector('[data-lgvbar="qb"]'),c=W()._qbLgChart;
                return {big:(d.getElementById('qb-hero-value')||{}).textContent,range:(d.getElementById('qb-hero-range')||{}).textContent,eff:x?x.getAttribute('data-lgveff'):null,
                  size:x?x.getAttribute('data-lgvsizenow'):null,viewBtns:d.querySelectorAll('[data-lgvboard="qb"][data-lgvview]').length,sizeBtns:x?x.querySelectorAll('.lgc-pop [data-lgvsize]').length:0,tags:[].map.call(d.querySelectorAll('[data-lgvbar] [data-lgvtag]'),function(e){return e.getAttribute('data-lgvtag');}),
                  wi:[].map.call(d.querySelectorAll('[data-lgvwi]'),function(e){return e.getAttribute('data-lgvwi');}),
                  end:(c&&c.pts&&c.pts.length)?c.pts[c.pts.length-1].v:null,stats:((d.querySelector('.qbx-lgstats')||{}).textContent||'').replace(/ +/g,' ').trim()};};
              vw.renderApp();await wt();LV.a=hv();
              vw._bkaOn_qb=['PICK6'];LSv.setItem('el_bka_on_qb','["PICK6"]');vw.renderApp();await wt();LV.b=hv();
              if(LV.b&&LV.b.end!=null){
                // ledgerfix5 C: the shadow's own as-if trades (seeded into the bkaTradesGet cache, no Firestore) on the OLDEST and the newest chart
                // day, with the page cut to 5 real trades: the oldest-day shadow row must still be listed (it used to sit behind SHOW MORE)
                // ledgerfix5 D/E: the first row carries Book's risk_usd ($2 per 1.0 of size) -> RISK 1 % sizes it; the second has none -> fixed (no stop)
                try{var _shq=function(){return [].map.call(D().querySelectorAll('[data-lglist-frame="wb"] [data-lgtrade^="SH|"]'),function(e){if(!e.querySelector('[data-lgvshrow]'))return null;
                    var z=e.querySelector('[data-lgvszq]'),p=e.querySelector('.lg-c-pts'),s=e.querySelector('.lg-c-size');
                    return {q:z?z.getAttribute('data-lgvszq'):null,ttl:z?z.getAttribute('title'):null,size:s?s.textContent.trim():null,pts:p?p.textContent.trim():null,dim:e.classList.contains('lg-tl-ghost')||parseFloat(W().getComputedStyle(e).opacity)<1};}).filter(Boolean);};
                  var bt0=vw._bkaTr,qs0=vw._qeTradesShown;
                  vw._bkaTr={PICK6:{st:'ok',rows:[{et:eA+'T10:00',xt:eA+'T15:59',d:eA,side:'long',ep:100,xp:103,size:100,pnl:300,risk_usd:2},
                    {et:eB+'T10:00',xt:eB+'T15:59',d:eB,side:'long',ep:100,xp:99,size:100,pnl:-100}]}};
                  vw._qeTradesShown=5;vw.renderApp();await wt();
                  var sc=D().querySelector('[data-qbshcount]');
                  LV.shPg={rows:_shq(),eA:eA,eB:eB,tag:sc?sc.getAttribute('data-qbshcount'):null,more:!!D().querySelector('[data-qeshowmore]'),
                    real:D().querySelectorAll('[data-lglist-frame="wb"] [data-lgtrade]:not(.lg-tl-ghost):not([data-lgtrade^="SH|"])').length};
                  LV.shPg.drawn=D().querySelectorAll('[data-lglist-frame="wb"] [data-lgtrade]').length;
                  vw._qeTradesShown=500;vw.renderApp();await wt();LV.shAll={rows:_shq(),tag:(function(){var c=D().querySelector('[data-qbshcount]');return c?c.getAttribute('data-qbshcount'):null;})()};
                  var r1w=D().querySelector('[data-lgvboard="qb"][data-lgvsize="r1"]');
                  if(r1w){r1w.click();await wt();var SQ=(W()._lgvShQbSized||[]).filter(function(x){return x&&x.id==='PICK6';})[0]||null;
                    LV.shR={rows:_shq(),tU:SQ&&SQ.tU,tFix:SQ&&SQ.tFix,byTrade:SQ&&SQ.byTrade,start:(W()._lgvQb||{}).start,szCol:D().querySelectorAll('[data-lglist-frame="wb"] .lg-c-szq').length};
                    var fxw=D().querySelector('[data-lgvboard="qb"][data-lgvsize="fixed"]');if(fxw){fxw.click();await wt();}}
                  LV.shF=_shq();
                  if(bt0===undefined)delete vw._bkaTr;else vw._bkaTr=bt0;if(qs0===undefined)delete vw._qeTradesShown;else vw._qeTradesShown=qs0;vw.renderApp();await wt();
                }catch(e){LV.shPg={threw:String(e&&e.stack?e.stack:e)};}
                LSv.setItem('el_lg_bars_qb','1');vw.renderApp();await wt();
                var cm={};((W()._qbLgChart||{}).comps||[]).forEach(function(c){cm[c.k]=cc(c.color);});
                LV.stack=[].map.call(D().querySelectorAll('#qb-lg-chart [data-lgdaily-stack]'),function(g){return {d:g.getAttribute('data-lgdaily-stack'),net:parseFloat(g.getAttribute('data-net')),
                  segs:[].map.call(g.querySelectorAll('[data-lgdaily-seg]'),function(r){var k=r.getAttribute('data-lgdaily-seg');return [k,parseFloat(r.getAttribute('data-v')),W().getComputedStyle(r).fill,cm[k]||null];})};});
                LSv.setItem('el_lg_bars_qb','0');vw.renderApp();await wt();}
              var pk=D().querySelector('[data-lglist="qb"] [data-bkaboard="qb"][data-bkasw="PICK6"]');if(pk){pk.click();await wt();}LV.d=hv();
              var rb=D().querySelector('[data-lgvboard="qb"][data-lgvsize="r1"]');if(rb){rb.click();await wt();LV.e=hv();var Z=W()._lgvQb;
                var zsum=function(Z){var u=0,f=0;Object.keys(Z.by).forEach(function(k){u+=Z.by[k].usd;f+=Z.by[k].fx;});return {usd:Math.round(u*100)/100,fx:Math.round(f*100)/100};};
                var zoff=function(Z){return Object.keys(Z.by).filter(function(k){var b=Z.by[k];return b.fixed&&(Math.round(b.usd*100)!==Math.round(b.fx*100)||b.units!==null);}).map(function(k){return [k,Z.by[k].usd,Z.by[k].fx];});};
                LV.sz=Z?{start:Z.start,taken:Z.taken,skipped:Z.skipped,n:Z.n,riskN:Z.riskN,fixN:Z.fixN,off:zoff(Z),sum:zsum(Z),
                  // board 202: a trade with no stop of its own, sized off its leg's published risk (DIP #424: its worst backtest loss, a share of the entry price)
                  worst:Object.keys(Z.by).filter(function(k){return Z.by[k].src==='worst';}).map(function(k){var T=((vw._qqqExec||{}).trades_all||[]).filter(function(t){return !(t&&(t.shadow===true||String(t.shadow||'').toLowerCase()==='true'||String(t.layer||'').toLowerCase()==='shadow'));})[+k]||{},b=Z.by[k];
                    return {leg:T.leg,ep:Number(T.entry_px),sh:Number(T.shares)||10,fx:b.fx,risk:b.risk,units:b.units,usd:b.usd};})}:null;LV.storedSize=LSv.getItem('el_lgv_size_qb');
                var ht=D().querySelector('[data-lgvbar] [data-lgvtag="size"]');LV.heroCnt=ht?{r:ht.getAttribute('data-riskn'),f:ht.getAttribute('data-fixn'),txt:ht.getAttribute('title')||''}:null;
                LV.noMedian=['lgvMedianLoss','lgvFallbacks'].filter(function(k){return typeof vw[k]==='function';});
                // v91.83: give the EARLIEST-entry trade in the range a stop_px $5 under its entry (the field PAPER-WB publishes); it alone is
                // risk-sized at start x 1 % / about $5 a share (nothing has exited before it, so the equity is the start); every other row stays FIXED
                if(Z){var ks=Object.keys(Z.by).sort(function(a,b){return Z.by[a].e-Z.by[b].e||a-b;});
                  var shF=function(t){return !!t&&(t.shadow===true||String(t.shadow||'').toLowerCase()==='true'||String(t.layer||'').toLowerCase()==='shadow');};
                  var fixedRows=((vw._qqqExec||{}).trades_all||[]).filter(function(t){return !shF(t);});
                  var k0=ks.filter(function(k){var t=fixedRows[+k];return t&&isFinite(Number(t.entry_px))&&Number(t.entry_px)>10&&Number(t.shares)>0;})[0];
                  if(k0!=null){var T=fixedRows[+k0],had=Object.prototype.hasOwnProperty.call(T,'stop_px'),was=T.stop_px;
                    T.stop_px=Math.round((Number(T.entry_px)-5)*100)/100;
                    vw.renderApp();await wt();var Z2=W()._lgvQb;
                    // ledgerfix5 E: that trade's own row - SHARES = the sized shares (hover 'traded N sh'), PTS = the per-share move, as under FIXED
                    var rowOf=function(){var id=W()._qeRowKey(T),e=[].filter.call(D().querySelectorAll('[data-lglist-frame="wb"] [data-lgtrade]'),function(x){return x.getAttribute('data-lgtrade')===id;})[0];
                      if(!e)return null;var z=e.querySelector('[data-lgvszq]'),p=e.querySelector('.lg-c-pts'),s=e.querySelector('.lg-c-size');
                      return {q:z?z.getAttribute('data-lgvszq'):null,ttl:z?z.getAttribute('title'):null,size:s?s.textContent.trim():null,pts:p?p.textContent.trim():null};};
                    LV.rowR=rowOf();
                    LV.stop={k:k0,ep:Number(T.entry_px),st:T.stop_px,sh:Number(T.shares),fx:Z.by[k0].fx,start:Z2.start,cap:Z2.cap,usd:Z2.by[k0].usd,units:Z2.by[k0].units,fixed:Z2.by[k0].fixed,
                      riskN:Z2.riskN,fixN:Z2.fixN,n:Z2.n,off:zoff(Z2),sum:zsum(Z2),range:hv().range,
                      others:Object.keys(Z2.by).filter(function(k){return k!==k0&&!Z2.by[k].fixed;}).length};
                    if(had)T.stop_px=was;else delete T.stop_px;vw.renderApp();await wt();}}}
              var fb2=D().querySelector('[data-lgvboard="qb"][data-lgvsize="fixed"]');if(fb2){fb2.click();await wt();}LV.f=hv();
              try{if(typeof rowOf==='function')LV.rowF=rowOf();}catch(e){LV.rowF={threw:String(e)};}
              LSv.removeItem('el_lgv_view_qb');LSv.removeItem('el_lgv_size_qb');vw._bkaOn_qb=[];LSv.removeItem('el_bka_on_qb');
              if(shOn0==null)LSv.removeItem('el_qb_sh_on');else LSv.setItem('el_qb_sh_on',shOn0);vw._qbShOn=shW0;
              if(dly2==null)LSv.removeItem('el_lg_bars_qb');else LSv.setItem('el_lg_bars_qb',dly2);
              delete vw._bookLegs;delete vw._bookAsif;vw.renderApp();await wt();
              out.tog.lgv=LV;
            }catch(e){out.tog.lgv={threw:String(e&&e.stack?e.stack:e)};}
          }}catch(e){out.tog={threw:String(e&&e.stack?e.stack:e)};}
        }
        if(HAS('inter'))try{await interact();}catch(e){out.inter={threw:String(e&&e.stack?e.stack:e)};}
        // LEDGER step 11: the own folds, the list's phone fold, storage that throws, every fold open at six widths
        if(HAS('s11'))try{out.s11=await s11Run();}catch(e){out.s11={threw:String(e&&e.stack?e.stack:e)};}
        // the trade list on the shared frame (LEDGER step 8): each run seeds its own page
        if(HAS('tl'))out.tl={};
        if(HAS('tl'))for(var tn=0;tn<TLS.length;tn++){
          try{out.tl[TLS[tn].name]=await runTl(TLS[tn]);}catch(e){out.tl[TLS[tn].name]={threw:String(e&&e.stack?e.stack:e)};}
        }
        if(HAS('stats'))out.stats={};
        if(HAS('stats'))for(var k=0;k<STATS.length;k++){
          var S=STATS[k];
          await runCase('__st'+k,{vp:S.vp,theme:S.theme,fix:S.doc,range:S.range,todayNY:S.today,calMonth:S.calMonth,moreOpen:S.more,calOpen:S.calOpen,folds:S.folds,foldOpen:S.foldOpen,retired:S.retired,nowMs:S.nowMs});
          out.stats[S.name]=out.cases['__st'+k];delete out.cases['__st'+k];
        }
        try{W().eval("ledgerTodayNY=window.__probeLTN||ledgerTodayNY;");}catch(e){}
        // DAILY | CURVE (owner 11-17): ONE render at the default (DAILY on), every other case judges the CURVE
        if(HAS('daily'))try{await runCase('__daily',{vp:'laptop',theme:'dark',daily:true});out.daily=out.cases.__daily;delete out.cases.__daily;}catch(e){out.daily={threw:String(e&&e.stack?e.stack:e)};}
        if(HAS('vars'))out.vars={};
        if(HAS('vars'))for(var j=0;j<VARS.length;j++){
          var V=VARS[j];
          await runCase('__var'+j,{vp:V.vp||'laptop',theme:V.theme||'dark',fix:V.doc,nowMs:V.renderMs||V.nowMs,openLeg:V.openLeg||'NOISE',systemOpen:V.systemOpen,foldOpen:V.foldOpen||null,scrub:!!V.scrub,
            liveErr:V.liveErr,prev:V.prev,prevCache:V.prevCache,tab:V.tab,checkedMs:V.checkedMs,tick:V.tick,tickTo:V.nowMs,fetch:V.fetch,
            offline:V.offline,missing:V.missing,unloaded:V.unloaded,pin:V.pin,visread:V.visread,cachesnap:V.cachesnap,tl:false,folds:V.folds,dipChip:V.dipChip,
            nextOpen:V.nextOpen,nextClick:V.nextClick});
          out.vars[V.name]=out.cases['__var'+j];delete out.cases['__var'+j];
        }
        try{W().eval('delete navigator.onLine');}catch(e){}
        try{var ap0=JSON.parse(W().localStorage.getItem('augurPrefs')||'{}');ap0.qqqSystemOpen=0;W().localStorage.setItem('augurPrefs',JSON.stringify(ap0));}catch(e){}
        if(!HAS('flag')){finish('done');return;}
        fr.src='../index.html?oldboards=1';     // a second page load: the flag changes nothing
        return;
      }
      if(phase===1){
        phase=2;
        if(!(await boot()))return;
        // ?oldboards=1 no longer changes anything: this page must be the plain laptop / MONO board
        await runCase('flagpage',{vp:'laptop',theme:'mono'});
        finish('done');
      }
    },2500);
  });
  // 12-27: this script is long; a page that was complete before the line above ran never sends 'load' again (read as 'app did not boot')
  try{if(phase===0&&D().readyState==='complete'&&/index[.]html/.test(W().location.href))fr.dispatchEvent(new Event('load'));}catch(e){}
})();
</script>
</body></html>
"""


TL_JS = r"""  // ── LEDGER step 8: this board's trade list is the shared frame (ledgerTradeListHtml). tlRead = everything the judge needs from one
  // drawn frame; SCEN = what a viewer does to it (chips, search, sheet, paging, LIST | TABLE, CSV, a calendar tap, the glyph); runTl runs one. ──
  function tx2(e){return e?(e.textContent||'').replace(/\s+/g,' ').trim():null;}
  function uniq(a){var s={},o=[];a.forEach(function(x){if(!s[x]){s[x]=1;o.push(x);}});return o;}
  function rowsN(){var d=D(),a=d.querySelectorAll('[data-lgtrade]');return a.length||d.querySelectorAll('[data-qbtraderow]').length;}
  function tlKeys(){return [].map.call(D().querySelectorAll('[data-lgtrade]'),function(e){return e.getAttribute('data-lgtrade');});}
  // the cells of a row that are drawn (not display:none), by their column key: a phone row keeps five
  function visCells(row){
    var w=W(),out=[];
    [].forEach.call(row.children,function(c){
      if(w.getComputedStyle(c).display==='none')return;
      var m=/lg-c-([a-z]+)/.exec(c.className||'');out.push(m?m[1]:'?');});
    return out;
  }
  // every cell of a row by its column key (the common eight, then this board's own in the table)
  // (a cell's text without the row's caveat word, which is read on its own: cav)
  function cellMap(row){
    var m={};
    [].forEach.call(row.children,function(c){var k=/lg-c-([a-z]+)/.exec(c.className||'');if(!k)return;
      if(c.querySelector('.qbx-cav')){var cl=c.cloneNode(true);[].forEach.call(cl.querySelectorAll('.qbx-cav'),function(x){x.parentNode.removeChild(x);});m[k[1]]=tx2(cl);}
      else m[k[1]]=tx2(c);});
    return m;
  }
  // the row's caveat word: its data-qbcav, its text, the cell it sits in
  function cavRead(r){var e=r.querySelector('.qbx-cav');if(!e)return null;var c=e.closest('[class*="lg-c-"]'),k=c?/lg-c-([a-z]+)/.exec(c.className||''):null;
    return {w:e.getAttribute('data-qbcav'),t:tx2(e),cell:k?k[1]:null,n:r.querySelectorAll('.qbx-cav').length};}
  function tlRead(){
    var d=D(),w=W(),fr=q('[data-lglist-frame="wb"]'),t={frames:d.querySelectorAll('[data-lglist-frame]').length,
      oldSeg:d.querySelectorAll('[data-qbseg="tradesview"]').length,oldRows:d.querySelectorAll('[data-qbtraderow],[data-qetraderow]').length};
    if(!fr)return t;
    t.mode=fr.getAttribute('data-lgmode');
    t.count=tx2(fr.querySelector('[data-lgcount]'));
    t.chips=[].map.call(fr.querySelectorAll('[data-lgchip]'),function(b){return {k:b.getAttribute('data-lgchip'),t:tx2(b),on:b.classList.contains('active'),p:b.getAttribute('aria-pressed')};});
    // owner 11-30 (change log 93.37 / 93.41): the strategies and BOOK ONLY are ONE Filter button with a tick menu (several at once)
    var fbs=fr.querySelectorAll('[data-lgfmenu="wb"] [data-lgfbtn]');t.fbtn=fbs.length===1?{t:tx2(fbs[0].querySelector('.lgc-face')),on:fbs[0].classList.contains('active')}:null;
    t.picks=[].map.call(fr.querySelectorAll('[data-lgfmenu="wb"] [data-lgfpick]'),function(b){return {k:b.getAttribute('data-lgfpick'),t:tx2(b.closest('label')),on:!!b.checked};});
    t.views=[].map.call(fr.querySelectorAll('[data-lgview]'),function(b){return {k:b.getAttribute('data-lgview'),on:b.classList.contains('active'),p:b.getAttribute('aria-pressed')};});
    var inp=fr.querySelector('input[data-lgsearch]');t.search=inp?{id:inp.id,val:inp.value}:null;
    t.csv=!!fr.querySelector('[data-qeexportcsv]');
    t.more=tx2(d.querySelector('[data-qeshowmore]'));
    t.empty=tx2(fr.querySelector('.lg-tl-empty'));
    t.heads=[].map.call(fr.querySelectorAll('thead th'),tx2);
    var days=[],cur=null;
    if(t.mode==='table'){
      [].forEach.call(fr.querySelectorAll('tbody tr'),function(tr){
        if(tr.hasAttribute('data-lgday')){cur={day:tr.getAttribute('data-lgday'),hdr:tr,rows:[]};days.push(cur);}
        else if(tr.hasAttribute('data-lgtrade')&&cur)cur.rows.push(tr);});
    }else{
      [].forEach.call(fr.querySelectorAll('.lg-tl-day[data-lgday]'),function(g){days.push({day:g.getAttribute('data-lgday'),hdr:g,rows:[].slice.call(g.querySelectorAll('[data-lgtrade]'))});});
    }
    t.days=days.map(function(g){
      var net=g.hdr.querySelector('.lg-tl-daynet'),meta=g.hdr.querySelector('.lg-tl-daymeta'),lbl=g.hdr.querySelector('.lg-tl-daylbl');
      return {day:g.day,label:tx2(lbl),net:tx2(net),netCls:net?net.className:null,meta:tx2(meta),
        rows:g.rows.map(function(r){
          var gl=r.querySelector('[data-qbchartkey]');
          return {id:r.getAttribute('data-lgtrade'),qbday:r.getAttribute('data-qbday'),cells:cellMap(r),legSpans:r.querySelectorAll('.qb-trade-leg').length,
            cav:cavRead(r),glyph:gl?gl.getAttribute('data-qbchartkey'):null};})};
    });
    var all=[].slice.call(fr.querySelectorAll('[data-lgtrade]')),first=all[0],last=all[all.length-1];
    t.vis=first?visCells(first):null;t.visLast=last?visCells(last):null;
    var cavs=[].slice.call(fr.querySelectorAll('.qbx-cav'));
    t.cavN=cavs.length;t.cavShown=cavs.filter(function(e){return w.getComputedStyle(e).display!=='none';}).length;
    var col=function(sel){return uniq([].map.call(fr.querySelectorAll(sel),function(e){return w.getComputedStyle(e).color;}));};
    t.colors={net:col('.lg-tl-daynet'),pnl:col('.lg-c-pnl span'),side:col('.lg-side')};
    t.noRows=all.length?null:tx2(fr);
    var sh=q('.qb-shell'),hs=q('.qbx-history'),fb=fr.getBoundingClientRect(),sb=sh?sh.getBoundingClientRect():null,hb=hs?hs.getBoundingClientRect():null;
    t.geo={frameTop:sb?Math.round(fb.top-sb.top):null,histTop:(sb&&hb)?Math.round(hb.top-sb.top):null,vh:w.innerHeight,docSW:d.documentElement.scrollWidth,iw:w.innerWidth};
    return t;
  }
  // the page and the rows against the viewport: the page never wider than the window, no row wider than its box, a strategy name never cut
  function wRead(){
    var d=D(),w=W(),f=q('[data-lglist-frame="wb"]'),rows=[].slice.call(d.querySelectorAll('[data-lgtrade]')),over=0,clip=0,worst=0;
    rows.forEach(function(r){
      var o=r.scrollWidth-r.clientWidth;if(o>1){over++;if(o>worst)worst=o;}
      var s=r.querySelector('.lg-c-sym');if(s&&s.scrollWidth>s.clientWidth+1)clip++;});
    var cavs=[].slice.call(d.querySelectorAll('.qbx-cav'));
    return {iw:w.innerWidth,frameW:f?Math.round(f.getBoundingClientRect().width):null,docSW:d.documentElement.scrollWidth,bodySW:d.body.scrollWidth,mode:f?f.getAttribute('data-lgmode'):null,rows:rows.length,
      rowsOver:over,worst:worst,symClip:clip,cav:[cavs.length,cavs.filter(function(e){return w.getComputedStyle(e).display!=='none';}).length],
      wide:d.documentElement.scrollWidth>w.innerWidth?offenders(d):[]};
  }
  function tlSimple(){
    var d=D(),fr=q('[data-lglist-frame="wb"]');
    return {mode:fr?fr.getAttribute('data-lgmode'):null,rows:tlKeys(),count:tx2(fr&&fr.querySelector('[data-lgcount]')),
      active:[].map.call(d.querySelectorAll('[data-lgchip].active'),function(b){return b.getAttribute('data-lgchip');}),
      more:tx2(d.querySelector('[data-qeshowmore]')),empty:tx2(fr&&fr.querySelector('.lg-tl-empty')),query:(q('#wb-search')||{}).value};
  }
  // typing into the search box the way a viewer does: focus it, set the text and the caret, fire input; then read where focus and caret ended up
  async function typeIn(text){
    var w=W(),inp=q('#wb-search');
    inp.focus();inp.value=text;inp.setSelectionRange(text.length,text.length);
    // P1 (2026-11-01): WEBULL's search box coalesces the full-page rebuild (ledgerQueryDebounced, 180 ms),
    // so the pause has to run out before the board is read.
    inp.dispatchEvent(new w.Event('input',{bubbles:true}));await sleep(300);
    var i2=q('#wb-search');
    return {focus:D().activeElement===i2,val:i2.value,sel:[i2.selectionStart,i2.selectionEnd]};
  }
  // a chip, or a strategy in the Filter menu: whatever was ticked is cleared first, so each run shows exactly the one named
  async function clickChip(k){var cl=q('[data-lglist-frame="wb"] [data-lgfclear]');if(cl&&!cl.disabled){cl.click();await sleep(100);}
    var b=q('[data-lgchip="'+k+'"]');if(b){b.click();await sleep(100);return tlRead();}
    var al=q('[data-lgchip="ALL"]');if(al){al.click();await sleep(100);}
    b=q('[data-lgfmenu="wb"] [data-lgfpick="'+k+'"]');if(!b)return null;b.click();await sleep(100);return tlRead();}
  // ── LEDGER step 9: a row opens TRADING-LOG's shared trade panel (id wb) in place of the board's own sheet ──
  var PNQ='.lg-panel[data-lgpanel="wb"]';
  // a headless page may never produce the frames a CSS animation needs: finish the slide-in so the panel is measured where it ends up
  function pFinish(){try{D().getAnimations().forEach(function(a){try{a.finish();}catch(e1){}});}catch(e){}}
  function tx3(e){return e?(e.innerText||'').replace(/\s+/g,' ').trim():null;}
  function panelNow(){pFinish();var p=q(PNQ);if(!p)return null;
    return {trade:p.getAttribute('data-lgpanel-trade'),sym:tx2(p.querySelector('[data-lgpanel-sym]')),side:tx2(p.querySelector('[data-lgpanel-side]')),
      net:tx2(p.querySelector('[data-lgpanel-net]')),when:tx2(p.querySelector('[data-lgpanel-when]'))};}
  async function closePanel(){var b=q('[data-lgpanel-close]');if(b){b.click();await sleep(100);}return !q('.lg-panel,.lg-panel-layer');}
  function pgeo(){var d=D(),de=d.documentElement;
    return {sw:de.scrollWidth,cw:de.clientWidth,sh:de.scrollHeight,nodes:d.querySelectorAll('.lg-panel,.lg-panel-layer').length,
      kids:[].map.call(d.body.children,function(e){return e.tagName+'#'+e.id;}).join('|')};}
  // every colour the panel draws (text, background, borders, outline, svg fill and stroke) must be a grey: MONO has no hue
  function pHue(root){
    var cv=document.createElement('canvas');cv.width=1;cv.height=1;var cx=cv.getContext('2d');
    function rgba(css){try{cx.clearRect(0,0,1,1);cx.fillStyle='#000';cx.fillStyle=css;cx.fillRect(0,0,1,1);var a=cx.getImageData(0,0,1,1).data;return [a[0],a[1],a[2],a[3]];}catch(e){return null;}}
    var w=W(),els=[root].concat([].slice.call(root.querySelectorAll('*'))),n=0,bad=[];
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
  // what the open panel says and where it is: header, slots in order, the numbers rows by label, the notes, the buttons, the chart
  function pRead(hue){
    pFinish();
    var d=D(),w=W(),p=q(PNQ);if(!p)return null;
    var r=p.getBoundingClientRect(),b=p.querySelector('[data-lgpanel-body]'),nel=p.querySelector('[data-lgpanel-net]'),o={};
    o.trade=p.getAttribute('data-lgpanel-trade');o.mode=p.getAttribute('data-lgpanel-mode');
    o.rect={l:Math.round(r.left),t:Math.round(r.top),r:Math.round(r.right),b:Math.round(r.bottom),w:Math.round(r.width),h:Math.round(r.height)};
    o.vw=w.innerWidth;o.vh=w.innerHeight;o.role=p.getAttribute('role');o.modal=p.getAttribute('aria-modal');
    o.sym=tx2(p.querySelector('[data-lgpanel-sym]'));o.side=tx2(p.querySelector('[data-lgpanel-side]'));o.when=tx2(p.querySelector('[data-lgpanel-when]'));
    o.net=tx2(nel);o.netCls=nel?nel.className:'';o.sub=tx2(p.querySelector('[data-lgpanel-sub]'));
    o.chips=[].map.call(p.querySelectorAll('.qbx-pn-chip'),tx2);
    o.slots=[].map.call(p.querySelectorAll('[data-lgpanel-slot]'),function(e){return e.getAttribute('data-lgpanel-slot');});
    o.rows={};o.rowCls={};
    [].forEach.call(p.querySelectorAll('.lg-panel-row'),function(row){
      var dt=row.querySelector('.lg-panel-dt'),dd=row.querySelector('.lg-panel-dd'),k=tx2(dt);o.rows[k]=tx2(dd);o.rowCls[k]=dd?dd.className:'';});
    var ns=p.querySelector('[data-lgpanel-slot="notes"]'),as=p.querySelector('[data-lgpanel-slot="actions"]'),cs=p.querySelector('[data-lgpanel-slot="chart"]'),nus=p.querySelector('[data-lgpanel-slot="numbers"]');
    o.notes=tx3(ns);o.numbersText=tx3(nus);o.editable=p.querySelectorAll('textarea,input,select').length;
    o.buttons=[].map.call(as?as.querySelectorAll('button'):[],tx2);o.delBtn=as?as.querySelectorAll('button.del').length:0;o.actionsText=tx2(as);
    o.chartText=tx2(cs);o.chartDrawn=!!(cs&&cs.querySelector('.qb-sheet-candles-svg svg'));o.expand=!!(cs&&cs.querySelector('[data-qbcandlesexpand]'));
    // KEEPS CHECKLIST: every candle layer's own mark (data-mk, its hover title, the shape element it draws), the legend rows under the chart, what the stub
    // fed, and the FILLS vs BACKTEST line of the numbers slot (its data-qbpfp and its words)
    o.marks=cs?[].map.call(cs.querySelectorAll('.qb-sheet-candles-svg svg [data-mk]'),function(g){
      var ti=g.querySelector('title'),sh=null;
      [].forEach.call(g.children,function(c){if(!sh&&c.tagName.toLowerCase()!=='title')sh=c.tagName.toLowerCase();});
      return {k:g.getAttribute('data-mk'),t:ti?(ti.textContent||'').trim():null,sh:sh};}):[];
    o.legend=tx2(cs?cs.querySelector('.qb-candle-legend'):null);
    o.fed=w.__stubFed||null;
    o.fpHead=(function(){var e=p.querySelector('[data-qbpfp]');return e?[e.getAttribute('data-qbpfp'),tx2(e)]:null;})();
    o.inApp=!!p.closest('#app');o.focusIn=p.contains(d.activeElement);o.bodyWide=b?b.scrollWidth>b.clientWidth+1:null;
    o.oldSheet=!!q('.qb-sheet');o.g=pgeo();
    if(hue)o.hue=pHue(p);
    return o;
  }
  async function pStep(res,name,fn){var st={};try{await fn(st);}catch(e){st.threw=String(e&&e.stack?e.stack:e);}res.steps[name]=st;}
  function pRowEl(key){return [].filter.call(D().querySelectorAll('[data-lgtrade]'),function(e){return e.getAttribute('data-lgtrade')===key;})[0]||null;}
  // a tap on the row of one trade (its strategy cell), then a moment for the panel to draw
  async function pOpen(key){var row=pRowEl(key);if(!row)return false;(row.querySelector('.lg-c-sym')||row).click();await sleep(170);return true;}
  async function pEsc(){D().dispatchEvent(new (W().KeyboardEvent)('keydown',{key:'Escape',bubbles:true,cancelable:true}));await sleep(90);return !q('.lg-panel,.lg-panel-layer');}
  async function pShut(){if(q('.lg-panel,.lg-panel-layer'))await pEsc();if(q('.lg-panel,.lg-panel-layer'))await closePanel();return !q('.lg-panel,.lg-panel-layer');}
  // candles for any trade without the network: bars for the trade's day with the entry and exit marked, and the box's marks (the four-layer legend)
  function stubBarsFn(x){
    var et=String(x._et||'').slice(0,16),xt=String(x._xt2||x._et||'').slice(0,16),day=et.slice(0,10);
    function mins(s){return (+s.slice(11,13))*60+(+s.slice(14,16));}
    var bars=[],i=0,p=750,m0=9*60+30,ep0=Date.UTC(+day.slice(0,4),+day.slice(5,7)-1,+day.slice(8,10),13,30,0)/1000;
    for(var m=m0;m<=15*60+55;m+=5,i++){
      var o=p+Math.sin(i/6)*0.8,c=o+Math.cos(i/4)*0.5;
      bars.push({t:day+' '+('0'+Math.floor(m/60)).slice(-2)+':'+('0'+(m%60)).slice(-2),o:o,h:Math.max(o,c)+0.2,l:Math.min(o,c)-0.2,c:c,v:100,ep:ep0+i*300});p=c;}
    var ei=Math.floor((mins(et)-m0)/5),xi=xt.slice(0,10)===day?Math.floor((mins(xt)-m0)/5):-1;
    if(ei<0||ei>=bars.length)ei=null;
    if(xi<0||xi>=bars.length)xi=null;
    var px=function(k){return k==null?750:bars[k].c;};
    var net=!!window.__stubNetted,oc=(window.__pnOutcome||{})[x._no]||null;
    window.__stubFed={entry:ei!=null,exit:xi!=null,netted:net,outcome:net?null:oc};
    return Promise.resolve({bars:bars,entry_idx:ei,exit_idx:xi,tf:'5m',src:'box',asof:'15:55',meta:{},
      marks:{side:String(x._side||'long'),tf:'5m',signal:{t:et,rule:'recorded'},book_in:{t:et,px:px(ei)},bt_in:{t:et,px:px(ei)},
        wb_in:[{t:et,px:px(ei)+0.02,ok:true,sent:!net,outcome:net?'NETTED':'FILLED'}],book_out:xi==null?null:{t:xt,px:px(xi)},
        bt_out:xi==null?null:{t:xt,px:px(xi)-0.01},
        wb_out:xi==null?[]:[(function(oc){
          if(net)return {t:xt,px:px(xi)+0.03,ok:true,sent:false,outcome:'NETTED'};
          if(oc==='REFUSED')return {t:xt,px:null,ok:false,sent:true,outcome:'REFUSED',side:'SELL',why:'probe: refused by Webull'};
          if(oc==='NETTED')return {t:xt,px:px(xi),ok:true,sent:false,outcome:'NETTED',side:'SELL',why:'flatten: crossed internally against ORB'};
          if(oc==='UNKNOWN')return {t:xt,px:null,ok:false,sent:true,outcome:'UNKNOWN',side:'SELL',why:'hard timeout: no answer after 25s'};
          return {t:xt,px:px(xi)+0.03,ok:true,sent:true,outcome:'FILLED'};})(oc)],lines:[]}});
  }
  function pStubOn(){
    var w=W();
    w.eval('window.__origBars=window.__origBars||window._qqqBarsForTrade;window._qqqBarsForTrade=('+stubBarsFn.toString()+');'
      +'window.__opened=[];window.__origOpen=window.__origOpen||window._openTradeCandles;'
      +'window._openTradeCandles=function(x,b,c){window.__opened.push({no:x._no,label:x._label,n:(c&&c.all)?c.all().length:null,has:(c&&c.all)?c.all().some(function(q){return q._no===x._no;}):null});};');
  }
  function pStubOff(){
    W().eval('if(window.__origBars){window._qqqBarsForTrade=window.__origBars;window.__origBars=null;}if(window.__origOpen){window._openTradeCandles=window.__origOpen;window.__origOpen=null;}');
  }
  async function setVpWH(wd,ht){
    fr.style.width=wd+'px';fr.style.height=ht+'px';
    await waitFor(function(){return W().innerWidth===wd;},2000);
    await sleep(60);
  }
  // the CSV button with the download stubbed: what would have been saved
  function stubDownload(){var w=W();w.eval('window.__csvs=[];if(!window.__origDownload)window.__origDownload=_libDownload;_libDownload=function(n,t){window.__csvs.push({n:n,t:t});};');}
  function unstubDownload(){W().eval('if(window.__origDownload){_libDownload=window.__origDownload;window.__origDownload=null;}');}
  async function csvNow(){var w=W();w.__csvs.length=0;var b=q('[data-qeexportcsv]');if(b)b.click();await sleep(60);return w.__csvs.length?{n:w.__csvs[0].n,t:w.__csvs[0].t}:null;}
  var SCEN={};
  // the default doc on a laptop: chips, search and focus, the sheet after a filter and after a search, SHOW MORE, LIST | TABLE, the CSV, a calendar tap past a chip, the glyph
  SCEN.main=async function(T,res){
    var w=W();
    res.start=tlRead();
    res.chips={};
    var keys=[].map.call(D().querySelectorAll('[data-lgchip],[data-lgfmenu="wb"] [data-lgfpick]'),function(b){return b.getAttribute('data-lgchip')||b.getAttribute('data-lgfpick');});
    for(var i=0;i<keys.length;i++)res.chips[keys[i]]=await clickChip(keys[i]);
    await clickChip('ALL');
    // a search typed a character at a time keeps its focus and its caret across the redraws
    res.typed=[await typeIn('o'),await typeIn('or'),await typeIn('orb')];
    res.search=tlRead();
    await typeIn('noise');res.searchNoise=tlRead();
    await typeIn('');res.cleared=tlSimple();
    // the viewer leaves the box (the phone keyboard's Done is a blur outside any redraw): the next redraw must not bring it back; typing again keeps it
    var bx=q('#wb-search');bx.focus();await sleep(30);bx.blur();await sleep(60);
    w.eval('renderApp();');await sleep(120);
    res.doneKept={focus:D().activeElement===q('#wb-search'),hold:!!w.eval("(typeof _lgTlFind!=='undefined'&&_lgTlFind.wb)?_lgTlFind.wb.on:false")};
    res.retyped=await typeIn('o');await typeIn('');
    // the trade panel opens for the trade that was tapped: after a chip changed the rows, and after a search then clear
    await clickChip('SHORT');
    var p1=D().querySelectorAll('[data-lgtrade]')[1];
    res.sheet1={key:p1.getAttribute('data-lgtrade')};
    p1.click();await sleep(150);res.sheet1.now=panelNow();res.sheet1.closed=await closePanel();
    await clickChip('ALL');
    await typeIn('noise');await typeIn('');
    var p2=D().querySelectorAll('[data-lgtrade]')[2];
    res.sheet2={key:p2.getAttribute('data-lgtrade')};
    p2.click();await sleep(150);res.sheet2.now=panelNow();
    // a redraw while it is open (a new snapshot) leaves it on the same trade; Escape closes it
    w.eval('renderApp();');await sleep(120);res.sheet2.afterRender=panelNow();
    D().dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await sleep(120);res.sheet2.escClosed=!q('.lg-panel,.lg-panel-layer');
    // the panel opens from the TABLE too
    q('[data-lgview="table"]').click();await sleep(150);
    var p3=D().querySelectorAll('tr[data-lgtrade]')[4];
    res.sheet3={key:p3.getAttribute('data-lgtrade')};
    p3.click();await sleep(150);res.sheet3.now=panelNow();res.sheet3.closed=await closePanel();
    q('[data-lgview="list"]').click();await sleep(150);
    // the chart glyph opens the candles for its trade and not the panel
    w.eval('window.__opened=null;window.__origOpen=window._openTradeCandles;window._openTradeCandles=function(x,b){window.__opened={no:x._no,label:x._label};};');
    var gl=[].slice.call(D().querySelectorAll('[data-qbchartkey]'))[3];
    res.glyph={key:gl?gl.getAttribute('data-qbchartkey'):null};
    if(gl){gl.click();await sleep(100);}
    res.glyph.opened=w.__opened;res.glyph.sheet=!!q('.qb-sheet,.lg-panel,.lg-panel-layer');
    w.eval('window._openTradeCandles=window.__origOpen;');
    // SHOW MORE: the newest trades first, a day never cut in two, then the rest
    w.eval('window._qeTradesShown='+T.page+';renderApp();');await sleep(150);
    res.page=tlRead();
    stubDownload();res.csvPage=await csvNow();
    var sm=q('[data-qeshowmore]');if(sm){sm.click();await sleep(150);}
    res.afterMore=tlRead();res.shownState=w.eval('window._qeTradesShown');
    w.eval('window._qeTradesShown=50;renderApp();');await sleep(100);
    // LIST | TABLE: switches, is stored for this board, and a page that comes back with nothing in memory finds it
    q('[data-lgview="table"]').click();await sleep(150);
    res.table=tlRead();res.tableStored=w.localStorage.getItem('el_lg_view_wb');
    w.eval('window._qeTradesView=null;renderApp();');await sleep(150);
    res.reloadMode=(q('[data-lglist-frame="wb"]')||{getAttribute:function(){return null;}}).getAttribute('data-lgmode');
    q('[data-lgview="list"]').click();await sleep(150);
    res.listAgain=tlRead();res.listStored=w.localStorage.getItem('el_lg_view_wb');
    // the CSV export: every trade the list matches, today's columns
    res.csvAll=await csvNow();
    await clickChip('LONG');res.csvLong=await csvNow();res.longRows=tlKeys();
    await clickChip('ALL');await typeIn('orb');res.csvOrb=await csvNow();res.orbRows=tlKeys();await typeIn('');
    w.eval("homeRange='1W';window._qbRangeSel=homeRange;renderApp();");await sleep(150);await clickChip('LONG');res.csv1wLong=await csvNow();res.w1LongRows=tlKeys();
    await clickChip('ALL');w.eval("homeRange='ALL';window._qbRangeSel=homeRange;renderApp();");await sleep(150);
    unstubDownload();
    // a calendar tap on a day the chip hides clears the chip and lands on that day
    await clickChip('SHORT');
    var cd=q('[data-lgcal="qb"] [data-lgcalday="2026-10-05"]');
    res.calTap={had:!!cd,rowBefore:!!q('[data-qbday="2026-10-05"]')};
    if(cd){cd.click();await sleep(150);}
    var ts=tlSimple();res.calTap.active=ts.active;res.calTap.rowAfter=!!q('[data-qbday="2026-10-05"]');res.calTap.query=ts.query;res.calTap.rows=ts.rows.length;
    // a search that matches nothing says so, with a way back
    await typeIn('zzzz');res.none=tlSimple();
    var cl=q('[data-qbclear]');if(cl){cl.click();await sleep(110);}
    res.noneCleared=tlSimple();
  };
  // a doc with one $0 trade: WINS and LOSSES leave it out
  SCEN.zero=async function(T,res){
    res.start=tlRead();
    res.wins=await clickChip('WINS');res.losses=await clickChip('LOSSES');res.all=await clickChip('ALL');
  };
  // a doc with a shadow row: the list, the count and the CSV leave it out
  SCEN.shadow=async function(T,res){
    res.start=tlRead();
    stubDownload();res.csv=await csvNow();unstubDownload();
    q('[data-lgview="table"]').click();await sleep(150);
    res.table=tlRead();
  };
  // a trade held over a weekend sits under the day it closed
  SCEN.overnight=async function(T,res){
    res.start=tlRead();
    q('[data-lgview="table"]').click();await sleep(150);
    res.table=tlRead();
  };
  // a phone: five cells a row in the LIST and the TABLE, the flagged-row mark shown, where the list starts, no sideways page
  SCEN.phone=async function(T,res){
    res.list=tlRead();
    q('[data-lgview="table"]').click();await sleep(150);
    res.table=tlRead();
    q('[data-lgview="list"]').click();await sleep(120);
  };
  // the widths: the page and the rows at each width in the LIST, then in the TABLE (one render each: only the CSS answers to the window width)
  SCEN.width=async function(T,res){
    res.list={};res.table={};
    for(var i=0;i<T.widths.length;i++){var a=T.widths[i];await setVpWH(a[0],a[1]);res.list[a[0]]=wRead();}
    q('[data-lgview="table"]').click();await sleep(150);
    for(var j=0;j<T.widths.length;j++){var b=T.widths[j];await setVpWH(b[0],b[1]);res.table[b[0]]=wRead();}
    q('[data-lgview="list"]').click();await sleep(100);
  };
  // LEDGER step 9: the trade panel on a laptop or a phone, in one theme. T.k1 = a trade on the first page (flagged), T.k2 = an older one that a short page
  // leaves out, T.hideChip = a chip that hides k2, T.variety = trades that carry each kind of caveat, T.page = the short page, T.theme = the theme.
  SCEN.panel=async function(T,res){
    var w=W(),mono=T.theme==='mono';
    res.steps={};
    w.__pnOutcome=T.outcomes||{};
    pStubOn();
    await sleep(60);
    res.base=pgeo();
    // 1. a tap on a row opens the panel for that trade; what it says, where it sits, its slots, the chart drawn (the box's candles stubbed)
    await pStep(res,'open',async function(st){
      st.clicked=await pOpen(T.k1);
      st.drew=await waitFor(function(){return !!q(PNQ+' .qb-sheet-candles-svg svg');},6000);
      st.read=pRead(mono);
      // EXPAND (a laptop only) and OPEN CANDLES open the full viewer for this trade, stepping through the list
      w.__opened.length=0;
      var ex=q(PNQ+' [data-qbcandlesexpand]'),oc=q(PNQ+' [data-qbpcandles]');
      st.hasExpand=!!ex;st.hasOpen=!!oc;
      if(ex){ex.click();await sleep(60);}
      st.expandOpened=w.__opened.slice();w.__opened.length=0;
      if(oc){oc.click();await sleep(60);}
      st.openOpened=w.__opened.slice();w.__opened.length=0;
      st.stillOpen=!!q(PNQ);
    });
    // 2. Esc closes it; the page is exactly as it was before the first open
    await pStep(res,'esc',async function(st){
      st.closed=await pEsc();st.g=pgeo();st.key=w.eval('window._qbPanelKey');
    });
    // 3. a tap outside closes it (the press and the click on the dimmed page), a tap inside does not
    await pStep(res,'outside',async function(st){
      st.clicked=await pOpen(T.k1);
      st.opened=!!q(PNQ);
      var s=q(PNQ+' [data-lgpanel-sym]');
      if(s){s.click();await sleep(40);}
      st.keptOnInside=!!q(PNQ);
      var pt=T.vp==='phone'?[Math.round(w.innerWidth/2),20]:[30,Math.round(w.innerHeight/2)];
      var el=D().elementFromPoint(pt[0],pt[1]);
      st.hit=(el&&el.classList&&el.classList.contains('lg-panel-layer'))?'layer':(el?el.tagName+'.'+el.className:null);
      if(el){el.dispatchEvent(new w.PointerEvent('pointerdown',{bubbles:true,pointerType:T.vp==='phone'?'touch':'mouse'}));el.click();}
      await sleep(90);
      st.open=!!q('.lg-panel,.lg-panel-layer');st.g=pgeo();
      await pShut();
    });
    // 4. the close button
    await pStep(res,'button',async function(st){
      st.clicked=await pOpen(T.k1);
      var x=q(PNQ+' [data-lgpanel-close]');st.btn=!!x;
      if(x)x.click();
      await sleep(90);
      st.open=!!q('.lg-panel,.lg-panel-layer');st.g=pgeo();
      await pShut();
    });
    // 4b. KEEPS CHECKLIST: a Webull attempt netted against another leg needs no order: the chart draws its diamond (titled) and the legend names it
    await pStep(res,'netted',async function(st){
      w.__stubNetted=true;
      try{
        st.clicked=await pOpen(T.k1);
        st.drew=await waitFor(function(){return !!q(PNQ+' .qb-sheet-candles-svg svg');},6000);
        st.read=pRead(false);
      }finally{w.__stubNetted=false;}
      await pShut();
    });
    // 5. the chart glyph of a row opens the candles and not the panel
    await pStep(res,'glyph',async function(st){
      w.__opened.length=0;
      var gl=[].slice.call(D().querySelectorAll('[data-qbchartkey]'))[2];
      st.key=gl?gl.getAttribute('data-qbchartkey'):null;
      if(gl){gl.click();await sleep(110);}
      st.opened=w.__opened.slice();w.__opened.length=0;
      st.panel=!!q('.lg-panel,.lg-panel-layer');st.keyState=w.eval('window._qbPanelKey');
      await pShut();
    });
    // 6. the board redraws every few seconds: the open trade stays, the panel is the same node, nothing in it is rewritten, the scroll stays
    if(T.heavy)await pStep(res,'redraw',async function(st){
      await pOpen(T.k1);
      await waitFor(function(){return !!q(PNQ+' .qb-sheet-candles-svg svg');},6000);
      var p=q(PNQ),b=p?p.querySelector('[data-lgpanel-body]'):null;
      if(!p||!b){st.threw='no panel to redraw under';return;}
      p.__m=1;[].forEach.call(p.querySelectorAll('[data-lgpanel-slot]'),function(s){s.__m=1;});
      b.scrollTop=250;st.top0=b.scrollTop;st.canScroll=b.scrollHeight>b.clientHeight+10;
      var before=panelNow(),textBefore=tx2(p),muts=[];
      var mo=new w.MutationObserver(function(rs){rs.forEach(function(r){
        if(r.type==='attributes'&&r.target===p)return;
        muts.push(r.type+':'+(r.target.nodeType===1?r.target.tagName.toLowerCase()+'.'+String(r.target.className).split(' ')[0]:'#text'));});});
      mo.observe(p,{childList:true,subtree:true,attributes:true,characterData:true});
      w.eval('renderApp();');await sleep(150);
      // a new snapshot from the box (its clock moved on) through the board's own throttled live redraw
      w.eval('window._qqqExec.updated_at=window._qqqExec.updated_at;window._qqqExecLastRenderAt=0;_qqqExecLiveRender();');await sleep(150);
      w.eval('renderApp();');await sleep(150);
      mo.takeRecords().forEach(function(r){muts.push(r.type);});mo.disconnect();
      var p2=q(PNQ),b2=p2?p2.querySelector('[data-lgpanel-body]'):null;
      st.same=p2===p;st.marked=!!(p2&&p2.__m);
      st.slotsKept=p2?[].every.call(p2.querySelectorAll('[data-lgpanel-slot]'),function(s){return s.__m===1;}):false;
      st.top1=b2?b2.scrollTop:null;st.muts=muts.slice(0,6);st.mutN=muts.length;
      st.before=before;st.after=panelNow();st.textSame=!!p2&&tx2(p2)===textBefore;
      st.drawn=!!q(PNQ+' .qb-sheet-candles-svg svg');
      await pShut();
    });
    // 7. paging, search, chip, LIST | TABLE: the open trade (an old one that a short page leaves out) stays open on its own trade
    if(T.heavy)await pStep(res,'survive',async function(st){
      var snap=function(){var o=panelNow();return o?{trade:o.trade,sym:o.sym,side:o.side,net:o.net}:null;};
      w.eval('window._qeTradesShown=50;renderApp();');await sleep(130);
      st.k2Row=!!pRowEl(T.k2);
      await pOpen(T.k2);
      await waitFor(function(){return !!q(PNQ+' .qb-sheet-candles-svg svg');},6000);
      st.open=snap();st.openDrawn=!!q(PNQ+' .qb-sheet-candles-svg svg');
      w.eval('window._qeTradesShown='+T.page+';renderApp();');await sleep(160);
      st.paged={onPage:!!pRowEl(T.k2),rows:tlKeys().length,snap:snap()};
      var sm=q('[data-qeshowmore]');st.moreBtn=!!sm;
      if(sm){sm.click();await sleep(160);}
      st.more={rows:tlKeys().length,snap:snap(),shown:w.eval('window._qeTradesShown')};
      await typeIn('zzzz');st.zzzz={rows:tlKeys().length,snap:snap()};
      await typeIn('');st.cleared={rows:tlKeys().length,snap:snap()};
      await typeIn('noise');st.noise={rows:tlKeys().length,snap:snap()};await typeIn('');
      var t1=await clickChip(T.hideChip);st.chip={rowOn:!!pRowEl(T.k2),snap:snap()};
      await clickChip('ALL');
      q('[data-lgview="table"]').click();await sleep(160);st.table={mode:(q('[data-lglist-frame="wb"]')||{getAttribute:function(){return null;}}).getAttribute('data-lgmode'),snap:snap()};
      q('[data-lgview="list"]').click();await sleep(160);st.list={snap:snap()};
      st.sheet=!!q('.qb-sheet');
      await pShut();
    });
    // 8. the caveats: each kind of trade opens a panel that carries its chips, its numbers and its words
    res.variety={};
    for(var vi=0;vi<(T.variety||[]).length;vi++){
      var vk=T.variety[vi];
      await pStep(res,'v'+vi,async function(st){
        st.key=vk;st.clicked=await pOpen(vk);
        await waitFor(function(){return !!q(PNQ+' .qb-sheet-candles-svg svg');},5000);
        st.read=pRead(mono&&vi<2);
        await pShut();
      });
      res.variety[vk]=res.steps['v'+vi];delete res.steps['v'+vi];
    }
    // 9. the trade leaves the board's rows (another range): the panel closes on its own; leaving the board closes it too
    if(T.heavy)await pStep(res,'gone',async function(st){
      await pOpen(T.k2);st.opened=!!q(PNQ);
      w.eval("homeRange='TODAY';window._qbRangeSel=homeRange;renderApp();");await sleep(160);
      st.closed=!q('.lg-panel,.lg-panel-layer');st.key=w.eval('window._qbPanelKey');
      w.eval("homeRange='ALL';window._qbRangeSel=homeRange;renderApp();");await sleep(140);
      st.back=!q('.lg-panel,.lg-panel-layer');
    });
    if(T.heavy)await pStep(res,'leave',async function(st){
      await pOpen(T.k1);st.opened=!!q(PNQ);
      w.eval("activeTab='home';renderApp();");await sleep(260);
      st.closed=!q('.lg-panel,.lg-panel-layer');st.key=w.eval('window._qbPanelKey');
      w.eval("activeTab='augur';augurSub='qqqpaper';renderApp();");await sleep(260);
      st.back=!q('.lg-panel,.lg-panel-layer');st.rows=tlKeys().length;
    });
    pStubOff();
    res.end=pgeo();
  };
  // the panel at every width the owner named, on the LIST and the TABLE: the page never scrolls sideways with it open or closed, a sheet at 600 px and under
  SCEN.pwidth=async function(T,res){
    res.w={};
    pStubOn();
    for(var mi=0;mi<2;mi++){
      var mode=mi?'table':'list';
      for(var i=0;i<T.widths.length;i++){
        var a=T.widths[i],r={};
        await setVpWH(a[0],a[1]);
        var vb=q('[data-lgview="'+mode+'"]');if(vb){vb.click();await sleep(120);}
        r.base=pgeo();r.mode=(q('[data-lglist-frame="wb"]')||{getAttribute:function(){return null;}}).getAttribute('data-lgmode');
        r.clicked=await pOpen(T.k1);
        var o=pRead(false);r.open=o?{mode:o.mode,rect:o.rect,vw:o.vw,vh:o.vh,g:o.g,inApp:o.inApp,sym:o.sym,trade:o.trade,bodyWide:o.bodyWide}:null;
        r.shut=await pShut();r.after=pgeo();
        res.w[a[0]+mode]=r;
      }
      var lb=q('[data-lgview="list"]');if(lb){lb.click();await sleep(100);}
    }
    pStubOff();
  };
  async function runTl(T){
    var res={};
    if(T.wh)await setVpWH(T.wh[0],T.wh[1]);else await setVp(T.vp);
    drain();
    try{res.seed=seed({vp:T.vp,theme:T.theme,fix:T.doc||FIX,range:T.range||null,todayNY:T.today||null});}catch(e){res.seed='ERR '+(e&&e.stack?e.stack:e);}
    await sleep(200);
    try{await SCEN[T.scen](T,res);}catch(e){res.threw=String(e&&e.stack?e.stack:e);}
    Object.assign(res,drain());
    return res;
  }
"""


S11_JS = r"""  // ── LEDGER step 11: the fixed page order and this board's own sections as closed folds. s11Read = what a viewer sees of the page order and of
  // every fold header (where it is, what it says, whether it is shut, what colour it is drawn in); s11Run = what a viewer does to the folds. ──
  var S11_KEYS=['books','orders','account','todayorders','feedsig','system','rails','events','model'];
  var S11_MARKS={orders:['[data-qbminipill]','[data-qbstop]'],account:['[data-qbasof]','[data-qbrecon]','[data-qbeqchg]'],
    todayorders:['[data-qbordersday]','tbody tr'],feedsig:[],system:['[data-qbordmode]','[data-qblasttick]','[data-qbsheet]'],
    rails:[],events:['.qe-evt-row'],model:[],list:['[data-lgrow]','[data-lggrp]']};
  function s11Hue(e,props){
    // r = g = b (or fully transparent): the one test MONO has for 'no colour'
    var w=W(),cs=w.getComputedStyle(e),bad=[];
    props.forEach(function(pr){
      var c=cs[pr]||'',p=c.replace(/[^0-9.,]/g,'').split(',').map(Number);
      if(p.length>=3&&!(p[0]===p[1]&&p[1]===p[2])&&!(p.length>3&&p[3]===0))bad.push(pr+' '+c);});
    return bad;
  }
  function s11Skel(){
    // the old page's markup shape: every element's tag, class and attribute NAMES in document order, no text and no values
    var root=q('.qb-shell');if(!root)return null;
    var s=[];
    (function walk(e){
      s.push(e.tagName+'.'+(typeof e.className==='string'?e.className:'')+'['+[].filter.call(e.attributes,function(a){return a.name!=='open';}).map(function(a){return a.name;}).sort().join(',')+']');
      [].forEach.call(e.children,walk);
    })(root);
    var str=s.join('|'),h=0x811c9dc5;
    for(var i=0;i<str.length;i++){h^=str.charCodeAt(i);h=(h*16777619)>>>0;}
    return {n:s.length,h:h};
  }
  function s11Read(){
    var d=D(),w=W(),sy=w.scrollY||0,o={};
    function bx(sel){
      // an empty range draws no chart svg: the chart's caption (in the chart foot, under the empty-range line) stands for it
      var e=q(sel)||(sel==='#qb-lg-chart'?q('.qbx-chart .lgc-main'):null);if(!e)return null;
      var r=e.getBoundingClientRect(),cs=w.getComputedStyle(e);
      return {t:Math.round(r.top+sy),b:Math.round(r.bottom+sy),l:Math.round(r.left),r:Math.round(r.right),w:Math.round(r.width),h:Math.round(r.height),
        shown:cs.display!=='none'&&cs.visibility!=='hidden'&&r.width>0&&r.height>0};
    }
    var M={shell:'.qb-shell',hero:'#qb-hero-label',pills:'[data-lgcdd="qb:range"]',kpis:'[data-lgframe-kpis="qb"]',chart:'#qb-lg-chart',status:'.qbx-statusline',stats:'.qbx-lgstats .lg-stats',
      more:'[data-lgmore="qb"]',cal:'[data-lgcalfold="qb"]',calpanel:'#qb-cal',list:'[data-lglist="qb"]',listfold:'[data-qbfold="list"]',trades:'[data-lglist-frame="wb"]',own:'.qbx-own',
      ftop:'[data-lgframe-top="qb"]',fside:'[data-lgframe-side="qb"]',frest:'[data-lgframe-rest="qb"]',chartbox:'.qbx-chart',act:'.qbx-activity'};
    o.pos={};
    Object.keys(M).forEach(function(k){o.pos[k]=bx(M[k]);});
    o.strip={text:tx2(q('.qbx-statusline')),refresh:!!q('.qbx-statusline [data-qqqrefresh]'),inFold:!!q('[data-qbfoldbox] .qbx-statusline')};
    o.frame=frameRead();
    // every fold header, in page order: its key, title, summary, whether it is shut, where it is, its height (one line), the room its summary has
    o.folds=[].map.call(d.querySelectorAll('[data-qbfold]'),function(b){
      var k=b.getAttribute('data-qbfold'),p=d.getElementById('qbf-'+k),sm=b.querySelector('[data-qbfoldsum]'),t=b.querySelector('.qbx-fold-t');
      var br=b.getBoundingClientRect(),pr=p?p.getBoundingClientRect():null,pcs=p?w.getComputedStyle(p):null,bcs=w.getComputedStyle(b);
      var smr=sm?sm.getBoundingClientRect():null;
      return {key:k,title:tx2(t),sum:tx2(sm),sumHtml:sm?sm.innerHTML:null,exp:b.getAttribute('aria-expanded'),ctl:b.getAttribute('aria-controls'),
        btn:{t:Math.round(br.top+sy),b:Math.round(br.bottom+sy),l:Math.round(br.left),r:Math.round(br.right),h:Math.round(br.height),w:Math.round(br.width),
          shown:bcs.display!=='none'&&br.width>0&&br.height>0},
        sumH:smr?Math.round(smr.height):null,sumClip:sm?(sm.scrollWidth>sm.clientWidth+1):null,
        panel:p?{hiddenAttr:p.hasAttribute('hidden'),shown:pcs.display!=='none'&&pr.height>0,h:Math.round(pr.height),len:(p.textContent||'').replace(/\s+/g,' ').trim().length,
          inApp:!!p.closest('#app')}:null,
        hues:(function(){var bad=[];[b,t,sm,b.querySelector('.lg-chev')].concat(sm?[].slice.call(sm.querySelectorAll('*')):[]).forEach(function(e){
          if(e)s11Hue(e,['color','borderTopColor','backgroundColor']).forEach(function(x){if(bad.length<6)bad.push((e.className||e.tagName)+' '+x);});});
          if(p)s11Hue(p,['backgroundColor','borderTopColor']).forEach(function(x){bad.push('panel '+x);});return bad;})()};
    });
    // the page's shape: the fold layout, and a skeleton of its markup (the ?oldboards=1 page must draw the same one as the plain page)
    o.shape={lg6:!!q('.qbx-lg6'),ownBox:!!q('.qbx-own'),foldBtns:d.querySelectorAll('[data-qbfold]').length,foldBoxes:d.querySelectorAll('[data-qbfoldbox]').length,
      disc:[].map.call(d.querySelectorAll('[data-qbdisclosure]'),function(e){return e.getAttribute('data-qbdisclosure');}),
      modelToggle:!!q('[data-qqqmodeltoggle]'),statusInChart:!!q('.qbx-chart .qbx-status-strip'),skel:s11Skel()};
    return o;
  }
  // ── LEDGER step 12: the one page frame. frameRead = the frame, its three parts, and where the list, the status line, the chart foot and the
  // Filters row are; filtCycle = what a viewer does to the Filters row. ──
  function rectOf(e){
    if(!e)return null;
    var w=W(),sy=w.scrollY||0,r=e.getBoundingClientRect(),cs=w.getComputedStyle(e);
    return {t:Math.round(r.top+sy),b:Math.round(r.bottom+sy),l:Math.round(r.left),r:Math.round(r.right),w:Math.round(r.width),h:Math.round(r.height),
      shown:cs.display!=='none'&&cs.visibility!=='hidden'&&r.width>0&&r.height>0};
  }
  function cssRuleFs(sel){
    // the font size the page's own css gives exactly this selector at the top level (the last such rule wins), or null: no such rule is in the page
    var fs=null;
    [].forEach.call(D().styleSheets,function(sh){var rs=null;try{rs=sh.cssRules;}catch(e){}
      if(rs)[].forEach.call(rs,function(r){if(r.selectorText===sel&&r.style&&r.style.fontSize)fs=r.style.fontSize;});});
    return fs;
  }
  function frameRead(){
    var d=D(),w=W(),o={};
    var all=d.querySelectorAll('[data-lgframe="qb"]'),f=all[0]||null;
    o.n=all.length;o.nAny=d.querySelectorAll('[data-lgframe]').length;
    if(!f)return o;
    var cs=w.getComputedStyle(f),p=f.parentElement,fbr=f.getBoundingClientRect();
    o.maxW=cs.maxWidth;o.disp=cs.display;o.cols=cs.gridTemplateColumns;o.w=Math.round(fbr.width*10)/10;
    if(p){var pr=p.getBoundingClientRect(),pcs=w.getComputedStyle(p);
      var pl=pr.left+(parseFloat(pcs.paddingLeft)||0)+(parseFloat(pcs.borderLeftWidth)||0),pe=pr.right-(parseFloat(pcs.paddingRight)||0)-(parseFloat(pcs.borderRightWidth)||0);
      o.gapL=Math.round((fbr.left-pl)*10)/10;o.gapR=Math.round((pe-fbr.right)*10)/10;o.parentW=Math.round((pe-pl)*10)/10;}
    o.parts={};
    ['top','side','rest'].forEach(function(k){o.parts[k]=[].filter.call(f.children,function(c){return c.getAttribute('data-lgframe-'+k)==='qb';}).length;});
    var ft=q('[data-lgframe-top="qb"]'),fs=q('[data-lgframe-side="qb"]'),fe=q('[data-lgframe-rest="qb"]'),fi=fs?fs.querySelector('.lg-frame-side-in'):null;
    o.top=rectOf(ft);o.side=rectOf(fs);o.rest=rectOf(fe);o.sideIn=rectOf(fi);
    o.sidePos=fs?w.getComputedStyle(fs).position:null;o.sideInOverflow=fi?w.getComputedStyle(fi).overflowY:null;
    var qs=q('.qbx-side');o.qbxSide=rectOf(qs);o.qbxSidePos=qs?w.getComputedStyle(qs).position:null;
    var where=function(e){if(!e)return null;return e.closest('[data-lgframe-top="qb"]')?'top':(e.closest('[data-lgframe-side="qb"]')?'side':(e.closest('[data-lgframe-rest="qb"]')?'rest':'none'));};
    var lst=q('[data-lglist="qb"]'),tl=q('[data-lglist-frame="wb"]'),own=q('.qbx-own'),cal=q('[data-lgcalfold="qb"]')||q('#qb-cal'),hero=q('.qbx-hero');
    o.list=rectOf(lst);o.listIn=where(lst);o.trades=rectOf(tl);o.tradesIn=where(tl);o.ownIn=where(own);o.cal=rectOf(cal);o.calIn=where(cal);
    o.hero=rectOf(hero);o.heroIn=where(hero);
    var sbx=q('.qbx-lgstats'),mbx=q('.qbx-lgmore'),chb=q('.qbx-chart'),acb=q('.qbx-activity');
    o.statsIn=where(sbx);o.moreIn=where(mbx);o.moreBox=rectOf(mbx);o.chartIn=where(chb);o.chartBox=rectOf(chb);o.actIn=where(acb);o.actBox=rectOf(acb);
    o.sideInPos=fi?w.getComputedStyle(fi).position:null;o.pills=rectOf(q('[data-lgcdd="qb:range"]'));o.stats=rectOf(q('.qbx-lgstats .lg-stats'));
    var kp=q('[data-lgframe-kpis="qb"]');o.kpis=rectOf(kp);o.kpisHold=!!(kp&&sbx&&kp.contains(sbx));o.kpiTops=kp?[].map.call(kp.querySelectorAll('[data-lgstat]'),function(e){return Math.round(e.getBoundingClientRect().top);}):[];
    o.col=rectOf(q('[data-lgccol="qb"]'));o.colIn=!!q('.qbx-chart [data-lgccol="qb"]');
    // the status line: one, in the top block right after the hero, one or two lines, the Refresh button in it
    var sts=d.querySelectorAll('.qbx-statusline'),st=sts[0]||null,sw=st;
    var swp=sw?sw.previousElementSibling:null;
    o.status={n:sts.length,box:rectOf(st),inTop:where(st)==='top',where:where(st),refresh:!!(st&&st.querySelector('[data-qqqrefresh]')),
      afterHero:!!(swp&&swp.classList.contains('qbx-hero')),text:st?tx2(st):null,
      line:!!(st&&st.querySelector('.qbx-st-tog')),   // owner 11-25: the status SENTENCE must not be on the board any more
      dot:(function(){var r=d.querySelector('[data-tbdotrow="paper"]');return r?tx2(r):null;})(),
      dotPanel:!!d.querySelector('[data-tbdotpanel]')};
    // the chart foot: one, in the chart section, right after the chart box, the caption (the only one on the page) and the key in it
    var fts=d.querySelectorAll('[data-lgchartfoot="qb"]'),fo=fts[0]||null,ch=q('#qb-lg-chart'),prev=fo?((fo.parentElement&&fo.parentElement.classList.contains('lg-chart-row'))?fo.parentElement.previousElementSibling:fo.previousElementSibling):null;   // the foot rides in the chart's own row since 10-31: what comes before is the row's predecessor
    var lgcs=d.querySelectorAll('[data-lgccol="qb"]'),lgc=lgcs[0]||null;
    o.col={n:lgcs.length,box:rectOf(lgc),inChart:!!(lgc&&lgc.closest('.qbx-chart')),chart:rectOf(ch),range:!!(lgc&&lgc.querySelector('[data-lgcdd="qb:range"]')),sws:lgc?lgc.querySelectorAll('[data-lgopt]').length:0};
    var cap=d.querySelector('.qbx-chart-cap'),lcap=fo?fo.querySelector('.lg-chart-cap'):null;
    o.foot={n:fts.length,box:rectOf(fo),inChart:!!(fo&&fo.closest('.qbx-chart')),chart:rectOf(ch),prev:rectOf(prev),prevIsChart:!!(ch&&(prev===ch||(prev&&prev.classList.contains('lg-chart-row')&&prev.previousElementSibling===ch)||(fo&&fo.parentElement&&fo.parentElement.classList.contains('lg-chart-row')&&fo.parentElement.previousElementSibling===ch))),
      caps:d.querySelectorAll('.qbx-chart-cap').length,capsInFoot:fo?fo.querySelectorAll('.qbx-chart-cap').length:0,
      keys:d.querySelectorAll('.qbx-lg-key').length,keysInFoot:fo?fo.querySelectorAll('.qbx-lg-key').length:0,
      capFs:cap?w.getComputedStyle(cap).fontSize:null,sharedFs:lcap?w.getComputedStyle(lcap).fontSize:null,ruleFs:cssRuleFs('.lg-chart-cap')};
    // the list's Filters row: one, a child of the list right after its header, shut, its body hidden
    var fls=d.querySelectorAll('[data-lgfilters="qb"]'),fl=fls[0]||null,fb=fl?fl.querySelector('[data-lgfilt="qb"]'):null,fbd=fl?fl.querySelector('.lg-filters-body'):null;
    var fpv=fl?fl.previousElementSibling:null;
    o.filt={n:fls.length,inList:!!(fl&&fl.parentElement&&fl.parentElement.matches('[data-lglist="qb"]')),afterHd:!!(fpv&&fpv.classList.contains('lg-list-hd')),
      exp:fb?fb.getAttribute('aria-expanded'):null,ctl:fb?fb.getAttribute('aria-controls'):null,bodyId:fbd?fbd.id:null,
      hiddenAttr:fbd?fbd.hasAttribute('hidden'):null,bodyShown:fbd?(w.getComputedStyle(fbd).display!=='none'&&fbd.getBoundingClientRect().height>0):null,
      sum:fl?tx2(fl.querySelector('[data-lgfiltsum]')):null,none:fl?tx2(fl.querySelector('.lg-filters-none')):null};
    return o;
  }
  function filtState(){
    var w=W(),b=q('[data-lgfilt="qb"]'),bx=q('[data-lgfilters="qb"]'),p=bx?bx.querySelector('.lg-filters-body'):null,st=null;
    try{st=w.localStorage.getItem('el_lg_filters_qb');}catch(e){}
    if(!b||!p)return {missing:true,stored:st};
    var pr=p.getBoundingClientRect(),cs=w.getComputedStyle(p);
    return {exp:b.getAttribute('aria-expanded'),hiddenAttr:p.hasAttribute('hidden'),shown:cs.display!=='none'&&pr.height>0,h:Math.round(pr.height),
      text:tx2(p),stored:st,sum:tx2(bx.querySelector('[data-lgfiltsum]'))};
  }
  async function filtCycle(){
    // the Filters row: a tap opens it in place (the list node is the same), a redraw keeps it open (its choice lives in storage only, so a redraw
    // finds what a reload finds), a second tap closes it, a redraw keeps it closed
    var w=W(),rec={},b=q('[data-lgfilt="qb"]'),l0=q('[data-lglist="qb"]');
    rec.before=filtState();
    if(!b)return rec;
    b.click();await sleep(80);
    rec.open=filtState();rec.sameList=q('[data-lglist="qb"]')===l0;
    w.eval("renderApp();");await sleep(120);
    rec.reload=filtState();
    var b2=q('[data-lgfilt="qb"]');if(b2){b2.click();await sleep(80);}
    rec.closed=filtState();
    w.eval("renderApp();");await sleep(120);
    rec.closedReload=filtState();
    return rec;
  }
  function foldState(k){
    var d=D(),w=W(),b=q('[data-qbfold="'+k+'"]'),p=d.getElementById('qbf-'+k);
    if(!b||!p)return null;
    var pr=p.getBoundingClientRect(),cs=w.getComputedStyle(p),txt=(p.textContent||'').replace(/\s+/g,' ').trim(),st=null;
    try{st=w.localStorage.getItem('el_qb_fold_'+k);}catch(e){}
    var sel={};(S11_MARKS[k]||[]).forEach(function(s){sel[s]=p.querySelectorAll(s).length;});
    return {exp:b.getAttribute('aria-expanded'),hiddenAttr:p.hasAttribute('hidden'),shown:cs.display!=='none'&&pr.height>0,h:Math.round(pr.height),len:txt.length,
      text:txt.slice(0,8000),stored:st,sel:sel,sum:tx2(b.querySelector('[data-qbfoldsum]'))};
  }
  async function s11Cycle(k){
    // a fold, tapped open: it shows its content; a reload (nothing in memory, the stored choice kept) finds it open; tapped shut it stays shut across a reload too
    var w=W(),rec={},b=q('[data-qbfold="'+k+'"]');
    if(!b)return null;
    rec.before=foldState(k);
    b.click();await sleep(110);
    rec.open=foldState(k);
    w.eval("window._qbFolds=null;renderApp();");await sleep(130);
    rec.reload=foldState(k);
    w.eval("renderApp();");await sleep(90);
    rec.redraw=foldState(k);
    var b2=q('[data-qbfold="'+k+'"]');if(b2){b2.click();await sleep(110);}
    rec.closed=foldState(k);
    w.eval("window._qbFolds=null;renderApp();");await sleep(130);
    rec.closedReload=foldState(k);
    return rec;
  }
  async function s11Run(){
    var w=W(),d=D(),res={laptop:{},phone:{},widths:{},blocked:null,errs:{}};
    // laptop 1366x768: every own fold
    await setVp('laptop');drain();
    try{res.seedL=seed({vp:'laptop',theme:'dark'});}catch(e){res.seedL='ERR '+e;}
    await sleep(220);
    res.order=[].map.call(d.querySelectorAll('[data-qbfold]'),function(b){return b.getAttribute('data-qbfold');});
    for(var i=0;i<S11_KEYS.length;i++){res.laptop[S11_KEYS[i]]=await s11Cycle(S11_KEYS[i]);}
    res.errs.laptop=drain();
    // phone 375x812: the strategy list's own fold, and two of the own folds, in the phone layout
    await setVp('phone');drain();
    try{res.seedP=seed({vp:'phone',theme:'dark'});}catch(e){res.seedP='ERR '+e;}
    await sleep(220);
    res.phone.list=await s11Cycle('list');
    if(res.phone.list){
      // its rows, when it is open: one line each
      var lk=q('[data-qbfold="list"]');if(lk){lk.click();await sleep(110);}
      res.phone.listRows=[].map.call(d.querySelectorAll('.qbx-side [data-lgrow]'),function(r){var rc=r.getBoundingClientRect();return {key:r.getAttribute('data-lgrow'),h:Math.round(rc.height),w:Math.round(rc.width)};});
      res.phone.listTopOpen=(function(){var t=q('[data-lglist-frame="wb"]'),s=q('.qb-shell');return t&&s?Math.round(t.getBoundingClientRect().top-s.getBoundingClientRect().top):null;})();
      lk=q('[data-qbfold="list"]');if(lk){lk.click();await sleep(110);}
    }
    res.phone.orders=await s11Cycle('orders');
    res.phone.account=await s11Cycle('account');
    res.errs.phone=drain();
    // storage that throws for the fold keys: the fold still opens (memory), nothing is thrown
    await setVp('laptop');drain();
    try{seed({vp:'laptop',theme:'dark'});}catch(e){}
    await sleep(200);drain();
    var Sp=w.Storage.prototype,g0=Sp.getItem,s0=Sp.setItem;
    Sp.getItem=function(k){if(/^el_qb_fold_/.test(k))throw new Error('blocked');return g0.apply(this,arguments);};
    Sp.setItem=function(k,v){if(/^el_qb_fold_/.test(k))throw new Error('blocked');return s0.apply(this,arguments);};
    try{
      var bb=q('[data-qbfold="rails"]');if(bb){bb.click();await sleep(130);}
      var b3=q('[data-qbfold="rails"]'),p3=d.getElementById('qbf-rails');
      res.blocked={exp:b3?b3.getAttribute('aria-expanded'):null,len:p3?(p3.textContent||'').replace(/\s+/g,' ').trim().length:null,errs:drain()};
    }finally{Sp.getItem=g0;Sp.setItem=s0;}
    // the page never scrolls sideways with EVERY fold open, at the widths a viewer has
    var S11W=[375,601,700,800,1000,1366];
    for(var j=0;j<S11W.length;j++){
      var wd=S11W[j];
      fr.style.width=wd+'px';fr.style.height='800px';
      await waitFor(function(){return W().innerWidth===wd;},2000);await sleep(70);
      drain();
      try{seed({vp:'laptop',theme:'dark',foldOpen:'all'});}catch(e){}
      await sleep(230);
      var r2={iw:w.innerWidth,sw:d.documentElement.scrollWidth,wide:[],open:[].map.call(d.querySelectorAll('[data-qbfold]'),function(b){return b.getAttribute('aria-expanded');}).join(',')};
      if(r2.sw>r2.iw+0)r2.wide=offenders(d);
      r2.errs=drain();
      res.widths[String(wd)]=r2;
    }
    // LEDGER step 12: a window wider than the frame: the frame stays 1320 px wide and centred, the list still the right-hand panel.
    // 2026-11-01: this is also the owner's own window (1690x1263), so the same run measures the calendar-fold test (res.wide.s11).
    fr.style.width='1690px';fr.style.height='1263px';
    await waitFor(function(){return W().innerWidth===1690;},2000);await sleep(70);
    drain();
    try{res.wideSeed=seed({vp:'laptop',theme:'dark'});}catch(e){res.wideSeed='ERR '+e;}
    await sleep(230);
    res.wide={iw:w.innerWidth,frame:frameRead(),s11:s11Read(),errs:drain()};
    fr.style.width='1366px';fr.style.height='768px';
    return res;
  }
"""

# ── LEDGER step 11 (2026-10-06): one fixed page order; every own section a closed fold with a one-line summary; one set of breakpoints ──
S11_OWN_ORDER = ['books', 'orders', 'account', 'todayorders', 'feedsig', 'system', 'rails', 'events', 'model']   # the own folds, top to bottom
S11_OWN_REQUIRED = ['books', 'orders', 'account', 'system', 'rails', 'events', 'model']                          # always drawn; Today's orders / Feed & signals only when there is something
S11_PHONE_TOP_MAX = 760 + 28 + PHONE_TAP_TARGET_EXTRA # phone 375x812: the trade list starts at most this far under the board top. It was 784 before step 11 and 12; step 12's
                             # ... + 28 (owner 10-31, live page): the open / flat line directly under the big number is one small line more
                             # page puts it at 757 (the status line under the hero, the caption in the chart foot), and it must not grow (3 px slack)
S11_FOLD_ONE_LINE = 40       # a fold header is one line: the button is shorter than this (two lines of text would be 44 and over)
S11_HOUSE = (600, 740, 800, 920, 1100)   # the only widths this board's media / container queries may use (the shared parts' own: phone, compact, list cells, rail)
S11_WIDTHS = [375, 601, 700, 800, 1000, 1366]
# what the removed previous board drew: none of it may be in the page, in any case, with or without ?oldboards=1 (the page-side readout lists the ones it
# finds). The names are the ones tools/ledger_removed.py lints for in the source; this list catches them if a build ever composes them at run time.
OLD_MARKS = ['[data-qbtraderow]', '[data-qetraderow]', '[data-qbseg]', '[data-qelegend]', '[data-qblegrow]', '[data-qcalmo]', '[data-qcalday]',
             '[data-qechart]', '[data-qqqmodeltoggle]', '[data-qqqratiotoggle]', '.qe-drawer', '.qb-hero', '.qb-seg', '.qb-chart-svg',
             '.qbx-stat-strip', '.qbx-side-hd', '#qbCrossCapture']
S11_BAD_TOKEN = re.compile(r'NaN|undefined|\[object Object\]|null')


def _s11_expected(doc):
    """What each fold's header must say for this doc, worked out from the fixture: key -> list of substrings."""
    rails = doc.get('rails') or {}
    today = doc.get('today') or {}
    eq = doc.get('equity') or {}
    rd = doc.get('readiness') or {}
    ev = doc.get('events') or []
    orders = today.get('orders') or []
    out = {}
    lim = rails.get('daily_loss_limit_usd')
    bi = _fin(today.get('breaker_input'))
    if bi is None:     # a box that does not send the breaker's own figure: the page falls back to today's closed (of record) + open P&L
        rr = _fin(today.get('realized_pnl_record'))
        rr = rr if rr is not None else (_fin(today.get('realized_pnl')) or 0.0)
        bi = rr + (_fin(today.get('unrealized_pnl')) or 0.0)
    used = abs(min(0.0, bi))
    out['orders'] = [money(used) + ' of ' + money(abs(float(lim))) + ' daily stop used'] if lim is not None else ['no daily stop set']
    acc = []
    if eq.get('net_liq') is not None:
        acc.append(money(float(eq['net_liq'])))
        if eq.get('change_today') is not None:
            acc.append(signed(float(eq['change_today'])))
            acc.append('today')
    out['account'] = acc
    out['todayorders'] = ['%d order%s' % (len(orders), '' if len(orders) == 1 else 's')] if orders else None
    out['feedsig'] = ['feed up '] if doc.get('feed_days') else None
    out['system'] = (['NOT READY for real shares'] + (['(%d open)' % len(rd.get('missing') or [])] if rd.get('missing') else [])) if rd.get('ready') is False else ['ready for real shares']
    out['rails'] = ['daily stop ' + money(abs(float(lim)))] if lim is not None else ['no daily stop set']
    if rails.get('max_shares_per_leg') is not None:
        out['rails'].append('up to %d shares a leg' % int(rails['max_shares_per_leg']))
    out['events'] = ['%d events' % len(ev)] if ev else ['no events published yet']
    out['model'] = ['reference only']
    return out


def _s11_order_problems(tag, s11, iw, doc, fails):
    """The fixed order, top to bottom, by the page's own markers: hero, status line (step 12: directly under the hero), range pills, chart, stats strip,
    More stats fold, calendar fold, strategy list (a one-line fold up to 600 px; from 1100 px the frame's right-hand panel beside the top block), trade
    list, then the own folds in their order. (The chart caption's style is judged with the frame, _frame_problems.)"""
    pos = s11.get('pos') or {}
    two_col = iw >= 1100
    # owner 10-31 ('clean this up'): the range pills ride UNDER the chart on the legend's line, and the calendar (open by default above 600 px) comes before More stats
    # owner 10-31 18:00: headline (hero + status), the KPI tiles, the chart (pills + legend + caption on its one row), the calendar, then More stats
    # from 1100 px (the left-sidebar page): the SIDE column reads hero, status, stats, list, More stats, then the own folds; the MAIN column reads the
    # chart and the calendar at one top, the range pills under the chart, then the trade list
    # owner 11-30 (change log 93.40): the KPI tiles are one row on top of both columns from 1100 px; 98.61: the chart controls (RANGE first) are one bar right
    # of the plot (since 12-31, board 465), so the range button is judged beside the chart below, not in this chain
    chain = (['stats', 'hero', 'status', 'list', 'more'] if two_col
             else ['hero', 'status', 'stats', 'chart', 'cal', 'more', 'listfold' if iw <= 600 else 'list', 'trades'])
    last, last_k = None, None
    for k in chain:
        p = pos.get(k)
        if not p or not p.get('shown'):
            fails.append('%s: the page has no drawn %s (the fixed order needs it)' % (tag, k))
            continue
        if last is not None and p['t'] < last['t'] + 1:
            fails.append('%s: the page order is wrong: %s (top %s) must come below %s (top %s)' % (tag, k, p['t'], last_k, last['t']))
        last, last_k = p, k
    if two_col:
        ls, ft, sd = pos.get('list'), pos.get('ftop'), pos.get('fside')
        if (not ls or not ls.get('shown') or not ft or not sd or ls['r'] > ft['l'] + 1 or ls['l'] < sd['l'] - 1 or ls['r'] > sd['r'] + 1):
            fails.append("%s: from 1100 px the strategy list is not inside the left side panel and left of the top block (%s, side %s, top block %s)" % (tag, ls, sd, ft))
        # the main column: the chart and the calendar start at the same top, the pills under the chart, the trade list under both
        ch, ac, pl, tr0 = pos.get('chartbox'), pos.get('act'), pos.get('pills'), pos.get('trades')
        if not ch or not ch.get('shown') or not ac or not ac.get('shown'):
            fails.append('%s: the main column has no drawn chart (%s) and calendar (%s) side by side' % (tag, ch, ac))
        else:
            if abs(ch['t'] - ac['t']) > 2:
                fails.append('%s: the chart (top %s) and the calendar (top %s) do not start at the same top' % (tag, ch['t'], ac['t']))
            if ac['l'] < ch['r'] - 1:
                fails.append('%s: the calendar (left %s) is not to the right of the chart (right %s)' % (tag, ac['l'], ch['r']))
            if ft and (ch['l'] < ft['l'] - 1 or ac['r'] > ft['r'] + 1):
                fails.append('%s: the chart and the calendar are not inside the main column top block (chart %s, calendar %s, top block %s)' % (tag, ch, ac, ft))
            cbx = pos.get('chart')
            if not pl or not pl.get('shown') or (cbx and cbx.get('shown') and (pl['l'] < cbx['r'] - 1 or pl['t'] < ch['t'] - 1 or pl['b'] > ch['b'] + 1)):
                fails.append('%s: the RANGE button (%s) must sit in the bar right of the plot (%s), inside its section' % (tag, pl, cbx))
            if tr0 and tr0.get('shown') and tr0['t'] < max(ch['b'], ac['b']) - 1:
                fails.append('%s: the trade list (top %s) does not start under the chart (bottom %s) and the calendar (bottom %s)' % (tag, tr0['t'], ch['b'], ac['b']))
    st = s11.get('strip') or {}
    stp = s11.get('status') or {}
    if stp.get('shown'):
        if st.get('inFold') or not st.get('refresh'):
            fails.append('%s: the attention block under the hero lost its Refresh button or sits in a fold (%s)' % (tag, st))
        # owner 11-25: the sentence is in the top bar's one dot, and nowhere on the board
        if not stp.get('dotPanel') or not re.search(r'box \d+ (s|min|h)\b|· last \w|CANNOT READ', stp.get('dot') or ''):
            fails.append("%s: the top bar's status dot has no box-updated line for this board (panel %s, reads %r)"
                         % (tag, stp.get('dotPanel'), stp.get('dot')))
        if stp.get('line'):
            fails.append('%s: the board still draws its own status line - every status mark belongs to the one top-bar dot' % tag)
    folds = [f for f in s11.get('folds') or [] if f.get('key') != 'list']
    keys = [f['key'] for f in folds]
    miss = [k for k in S11_OWN_REQUIRED if k not in keys]
    if miss:
        fails.append('%s: own sections missing from the page (folded, never removed): %s' % (tag, miss))
    want = [k for k in S11_OWN_ORDER if k in keys]
    if keys != want:
        fails.append('%s: the own folds run %s, want %s' % (tag, keys, want))
    tr = pos.get('trades')
    sd0, mo0 = pos.get('fside'), pos.get('more')
    for f in folds:
        if two_col:
            # the own folds sit in the side panel, under the More stats fold, left of the main column
            if not sd0 or f['btn']['l'] < sd0['l'] - 1 or f['btn']['r'] > sd0['r'] + 1:
                fails.append('%s: the %s fold (%s to %s) is not inside the side panel (%s)' % (tag, f['key'], f['btn']['l'], f['btn']['r'], sd0))
            if mo0 and f['btn']['t'] < mo0['b'] - 1:
                fails.append('%s: the %s fold (top %s) is above the end of More stats (bottom %s): the own folds come last in the side panel' % (tag, f['key'], f['btn']['t'], mo0['b']))
        elif tr and f['btn']['t'] < tr['b'] - 1:
            fails.append('%s: the %s fold (top %s) is above the end of the trade list (bottom %s): own sections come last' % (tag, f['key'], f['btn']['t'], tr['b']))
    tops = [f['btn']['t'] for f in folds]
    if tops != sorted(tops):
        fails.append('%s: the own folds are not in page order by their tops: %s' % (tag, list(zip(keys, tops))))


def _s11_fold_problems(tag, s11, iw, theme, doc, fails):
    """Every own fold, shut as first drawn: a header of one line with a summary that is not empty and says the right number, the content not on the page,
    the chevron's state; the strategy list's phone fold; MONO draws no hue in a header."""
    exp = _s11_expected(doc)
    for f in s11.get('folds') or []:
        k = f['key']
        t = '%s: the %s fold' % (tag, k)
        if k == 'list':
            if iw <= 600:
                if not f['btn']['shown']:
                    fails.append('%s is not drawn on a phone (the list is a one-line fold up to 600 px)' % t)
                elif f['exp'] != 'false' or (f.get('panel') or {}).get('shown'):
                    fails.append('%s is open when first drawn on a phone (aria-expanded %s, panel shown %s): it starts shut' % (t, f['exp'], (f.get('panel') or {}).get('shown')))
            elif f['btn']['shown'] or not (f.get('panel') or {}).get('shown'):
                fails.append('%s is drawn above 600 px (button shown %s, list shown %s): the list is drawn as before there' % (t, f['btn']['shown'], (f.get('panel') or {}).get('shown')))
            if not (f.get('sum') or '').strip() or S11_BAD_TOKEN.search(f.get('sum') or ''):
                fails.append('%s has the summary %r' % (t, f.get('sum')))
            continue
        if not f['btn']['shown']:
            fails.append('%s header is not drawn' % t)
            continue
        if f['exp'] != 'false' or (f.get('panel') or {}).get('shown') or not (f.get('panel') or {}).get('hiddenAttr'):
            fails.append('%s is not shut when first drawn (aria-expanded %s, panel shown %s, hidden %s)'
                         % (t, f['exp'], (f.get('panel') or {}).get('shown'), (f.get('panel') or {}).get('hiddenAttr')))
        sm = (f.get('sum') or '').strip()
        if len(sm) < 3 or S11_BAD_TOKEN.search(sm):
            fails.append('%s has no usable one-line summary (%r)' % (t, f.get('sum')))
        if f['btn']['h'] > S11_FOLD_ONE_LINE or (f.get('sumH') or 0) > 22:
            fails.append('%s header is not one line (button %s px, summary %s px tall)' % (t, f['btn']['h'], f.get('sumH')))
        if not (f.get('title') or '').strip():
            fails.append('%s has no title' % t)
        for piece in (exp.get(k) or []):
            if piece not in sm:
                fails.append('%s says %r; the fixture needs %r in it' % (t, sm, piece))
        if theme == 'mono' and f.get('hues'):
            fails.append('%s draws a hue in MONO: %s' % (t, f['hues'][:3]))
    # the optional folds are there when the doc has something for them (this fixture has both)
    have = [f['key'] for f in s11.get('folds') or []]
    for k in ('todayorders', 'feedsig'):
        if exp.get(k) and k not in have:
            fails.append('%s: the %s fold is missing though the fixture has its content' % (tag, k))


S11_TEXT = {'orders': ['order'], 'account': ['Account equity', 'as of'], 'todayorders': ['Today'], 'feedsig': ['FEED UPTIME'],
            'system': ['Status', 'Integrity'], 'rails': ['DAILY LOSS LIMIT'], 'events': ['BOOT'], 'model': ['model'], 'list': ['ORB']}


def _s11_cycle_problems(tag, k, rec, doc, fails, phone=False):
    """One fold, tapped open then shut: it opens and shows its content, the choice is stored and a reload finds it, a redraw leaves it, shut again it stays shut."""
    t = '%s: the %s fold' % (tag, k)
    if not rec:
        fails.append('%s is not on the page to tap' % t)
        return
    b, o, rl, rd_, c, cr = (rec.get(x) or {} for x in ('before', 'open', 'reload', 'redraw', 'closed', 'closedReload'))
    if b.get('exp') != 'false' or b.get('shown'):
        fails.append('%s does not start shut (%s)' % (t, {x: b.get(x) for x in ('exp', 'shown')}))
    if o.get('exp') != 'true' or not o.get('shown') or o.get('h', 0) < 10:
        fails.append('%s did not open on a tap (aria-expanded %s, panel shown %s, %s px tall)' % (t, o.get('exp'), o.get('shown'), o.get('h')))
    if o.get('len', 0) < 12:
        fails.append('%s opened empty (%s characters)' % (t, o.get('len')))
    for w_ in S11_TEXT.get(k, []):
        if w_.lower() not in (o.get('text') or '').lower():
            fails.append('%s opened without %r in it (%r)' % (t, w_, (o.get('text') or '')[:120]))
    for sel, n in (o.get('sel') or {}).items():
        if not n:
            fails.append('%s opened without a %s in it' % (t, sel))
    if k == 'todayorders' and (o.get('sel') or {}).get('tbody tr') != len((doc.get('today') or {}).get('orders') or []):
        fails.append("%s lists %s order rows, the fixture has %d" % (t, (o.get('sel') or {}).get('tbody tr'), len((doc.get('today') or {}).get('orders') or [])))
    if o.get('stored') != '1':
        fails.append('%s did not store its open state for this viewer (el_qb_fold_%s = %r)' % (t, k, o.get('stored')))
    if o.get('sum') != b.get('sum'):
        fails.append('%s changed its summary on opening (%r -> %r)' % (t, b.get('sum'), o.get('sum')))
    if rl.get('exp') != 'true' or not rl.get('shown') or rl.get('len', 0) < 12:
        fails.append('%s is not remembered across a reload (aria-expanded %s, panel shown %s, %s characters)' % (t, rl.get('exp'), rl.get('shown'), rl.get('len')))
    if rd_.get('exp') != 'true' or not rd_.get('shown'):
        fails.append('%s was shut by a live redraw (aria-expanded %s)' % (t, rd_.get('exp')))
    if c.get('exp') != 'false' or c.get('shown') or c.get('stored') != '0':
        fails.append('%s did not shut on a second tap (aria-expanded %s, panel shown %s, stored %r)' % (t, c.get('exp'), c.get('shown'), c.get('stored')))
    if cr.get('exp') != 'false' or cr.get('shown'):
        fails.append('%s opens again by itself after a reload (aria-expanded %s)' % (t, cr.get('exp')))


def _judge_s11_run(res, fixture, fails):
    """The step 11 interaction run: every own fold on a laptop, the list fold on a phone, storage that throws, every fold open at six widths."""
    tag = 'LEDGER step 11 folds'
    if res is None:
        fails.append('%s: the run never happened' % tag)
        return
    if res.get('threw'):
        fails.append('%s: the probe itself threw -- %s' % (tag, _first(res['threw'])))
        return
    for nm in ('seedL', 'seedP'):
        if res.get(nm) != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(res.get(nm))))
    order = [k for k in res.get('order') or [] if k != 'list']
    want = [k for k in S11_OWN_ORDER if (k in S11_OWN_REQUIRED or _s11_expected(fixture).get(k))]
    if order != want:
        fails.append('%s: the own folds on the page run %s, want %s' % (tag, order, want))
    for k in want:
        _s11_cycle_problems('%s (laptop 1366x768)' % tag, k, (res.get('laptop') or {}).get(k), fixture, fails)
    ph = res.get('phone') or {}
    _s11_cycle_problems('%s (phone 375x812)' % tag, 'list', ph.get('list'), fixture, fails, phone=True)
    for k in ('orders', 'account'):
        _s11_cycle_problems('%s (phone 375x812)' % tag, k, ph.get(k), fixture, fails, phone=True)
    rows = ph.get('listRows') or []
    if len(rows) < 2 or any(not (0 < x['h'] <= PHONE_ROW_MAX_H) for x in rows):
        fails.append('%s: with its fold open the phone list shows rows %s (want 2 or more, one line each: 1 to %d px)'
                     % (tag, [(x['key'], x['h']) for x in rows], PHONE_ROW_MAX_H))
    for nm in ('laptop', 'phone'):
        _errs('%s [%s]' % (tag, nm), (res.get('errs') or {}).get(nm) or {}, fails)
    bl = res.get('blocked') or {}
    if bl.get('exp') != 'true' or (bl.get('len') or 0) < 12:
        fails.append('%s: with storage that throws for its key a fold does not open (aria-expanded %s, %s characters): the memory copy must carry it'
                     % (tag, bl.get('exp'), bl.get('len')))
    _errs('%s [blocked storage]' % tag, bl.get('errs') or {}, fails)
    for wd in S11_WIDTHS:
        r = (res.get('widths') or {}).get(str(wd)) or {}
        t = '%s [every fold open, %d px]' % (tag, wd)
        if r.get('iw') != wd:
            fails.append('%s: not measured (window %s)' % (t, r.get('iw')))
            continue
        if (r.get('sw') or 0) > r['iw']:
            fails.append('%s: the page scrolls sideways (scrollWidth %s > window %s; sticking out: %s)' % (t, r.get('sw'), r['iw'], ', '.join(r.get('wide') or []) or '?'))
        if 'false' in (r.get('open') or ''):
            fails.append('%s: a fold is shut though every fold was opened (%s)' % (t, r.get('open')))
        _errs(t, r.get('errs') or {}, fails)
    # LEDGER step 12: a window wider than the frame
    t = 'LEDGER step 12 frame [%dx900 window]' % FRAME_WIDE
    wd = res.get('wide') or {}
    if res.get('wideSeed') != 'OK':
        fails.append('%s: renderApp threw -- %s' % (t, _first(res.get('wideSeed'))))
    elif wd.get('iw') != FRAME_WIDE:
        fails.append('%s: not measured (window %s)' % (t, wd.get('iw')))
    else:
        _frame_problems(t, wd.get('frame'), FRAME_WIDE, fails, wide=True)
        # the owner's acceptance test: the OPEN calendar panel ends above y=1000 from the top of the board
        _pos = (wd.get('s11') or {}).get('pos') or {}
        _shell, _panel = _pos.get('shell'), _pos.get('calpanel')
        if not _shell or not _panel or not _panel.get('shown'):
            fails.append('%s: no open calendar panel to measure the fold test on (%r)' % (t, _panel))
        else:
            _bot = (_panel.get('b') or 0) - (_shell.get('t') or 0)
            print('    [cal fold] WEBULL PAPER: the open calendar panel ends %s px from the top of the board (limit %s)' % (_bot, CAL_FOLD_MAX))
            if (_panel.get('h') or 0) < 120:
                fails.append('%s: the calendar is not open, so the fold test measures nothing (height %spx)' % (t, _panel.get('h')))
            elif _bot > CAL_FOLD_MAX:
                fails.append('%s: the open calendar ends %spx from the top of the board, past the %spx fold the owner reads at 1690x1263'
                             % (t, _bot, CAL_FOLD_MAX))
        _errs(t, wd.get('errs') or {}, fails)


# ── LEDGER step 12 (2026-10-07): the one page frame (ledgerFrameHtml), the status line under the hero, the chart foot, the Filters row ──
FRAME_MAX_W = '1320px'      # the frame's computed max-width (the shared .lg-frame rule)
FRAME_W = 1320
FRAME_WIDE = 1690           # the window the step 11 run also draws the board in: the owner's own 1690x1263, wider than the frame, so the frame must be
                            # FRAME_W wide and centred - and the run that measures that also measures the calendar-fold test below
# THE OWNER'S OWN ACCEPTANCE TEST (2026-11-01, the ledger redesign): on his 1690x1263 window the OPEN calendar panel must end fully above
# y=1000 from the top of the board. REAL (tools/home_render_probe.py) and NT8 PAPER (tools/paper_render_probe.py) assert the same number.
CAL_FOLD_MAX = 1000
FRAME_TWO_COL = 1100        # from this width the list is the right-hand panel
CHART_ROW_GAP_MAX = 24     # from 1100 px the chart box starts at most this far under the chart row
STATUS_GAP_MAX = 24         # the status line starts at most this far under the hero box
STATUS_LINES_MAX = 2


def _frame_problems(tag, fr, iw, fails, wide=False, retired=True):
    """The one page frame: exactly one [data-lgframe="qb"] with its top block, side panel and rest; its max width 1320 px, centred in its parent. From
    1100 px a grid: the list in the side panel to the right of the top block, level with it, never taller than it, not sticky, the trade list the full
    width under both; under 1100 px no grid and the list between the calendar and the trade list. The status line once, in the top block directly under
    the hero and above the pills, one or two lines, Refresh in it. The chart foot once, right after the chart box, holding the only caption (in the shared
    foot style) and the key. The list's Filters row once, right after the list header, closed, 'none' to filter, its no-filters line naming the folds
    the list draws (Retired only while a leg is retired: `retired`, the page's default - ENGU-Q #335)."""
    if not fr:
        fails.append('%s: the page frame was not read' % tag)
        return
    if fr.get('n') != 1:
        fails.append('%s: want exactly one page frame [data-lgframe="qb"], the page has %s' % (tag, fr.get('n')))
        return
    parts = fr.get('parts') or {}
    if parts != {'top': 1, 'side': 1, 'rest': 1}:
        fails.append('%s: the frame holds %s, want one top block, one side panel and one rest as its children' % (tag, parts))
    lside = iw >= FRAME_TWO_COL     # from 1100 px the left-sidebar frame (lg-lside) fills its parent: max-width none
    if fr.get('maxW') != ('none' if lside else FRAME_MAX_W):
        fails.append("%s: the page frame's max-width is %r, want %s" % (tag, fr.get('maxW'), 'none (the left-sidebar frame)' if lside else FRAME_MAX_W + ' (the shared frame width)'))
    gl, gr = fr.get('gapL'), fr.get('gapR')
    if gl is None or gr is None or abs(gl - gr) > 2 or min(gl, gr) < -1:
        fails.append('%s: the page frame is not centred in its parent (left gap %s px, right gap %s px, frame %s of %s px)'
                     % (tag, gl, gr, fr.get('w'), fr.get('parentW')))
    if wide and lside:
        if fr.get('w') is None or fr.get('parentW') is None or abs(fr['w'] - fr['parentW']) > 2:
            fails.append('%s: in a %d px window the left-sidebar frame is %s px wide, want the full width of its parent (%s px)' % (tag, iw, fr.get('w'), fr.get('parentW')))
    elif wide and (fr.get('w') is None or abs(fr['w'] - FRAME_W) > 1):
        fails.append('%s: in a %d px window the page frame is %s px wide, want %d' % (tag, iw, fr.get('w'), FRAME_W))
    st = fr.get('status') or {}
    if lside:
        if fr.get('heroIn') != 'side' or st.get('where') != 'side' or fr.get('moreIn') != 'side':
            fails.append('%s: the hero (%s), the status line (%s) and More stats (%s) must be in the side panel'
                         % (tag, fr.get('heroIn'), st.get('where'), fr.get('moreIn')))
        # owner 11-30 (change log 93.40): the KPI tiles are ONE row across the top, over the side panel and the chart
        kp, sd0, tp0 = fr.get('kpis') or {}, fr.get('side') or {}, fr.get('top') or {}
        if not fr.get('kpisHold') or not kp.get('shown') or len(set(fr.get('kpiTops') or [])) != 1:
            fails.append('%s: the KPI tiles are not one row in the band on top [data-lgframe-kpis="qb"] (band %s, tiles in it %s, tile tops %s)'
                         % (tag, kp, fr.get('kpisHold'), fr.get('kpiTops')))
        elif tp0.get('t') is None or kp['b'] > tp0['t'] + 1 or kp['b'] > (sd0.get('b') or 0):
            fails.append('%s: the KPI row (bottom %s) must sit above the chart block (top %s)' % (tag, kp.get('b'), tp0.get('t')))
        if fr.get('chartIn') != 'top' or fr.get('actIn') != 'top' or fr.get('calIn') != 'top':
            fails.append('%s: the chart (%s) and the calendar (%s, fold %s) must be in the top block' % (tag, fr.get('chartIn'), fr.get('actIn'), fr.get('calIn')))
        if fr.get('tradesIn') != 'rest' or fr.get('ownIn') != 'side':
            fails.append('%s: the trade list (%s) must be in the rest of the frame and the own folds (%s) in the side panel' % (tag, fr.get('tradesIn'), fr.get('ownIn')))
    else:
        if fr.get('heroIn') != 'top' or fr.get('calIn') != 'top' or not st.get('inTop'):
            fails.append('%s: the hero (%s), the status line (in the top block %s) and the calendar (%s) must be in the top block'
                         % (tag, fr.get('heroIn'), st.get('inTop'), fr.get('calIn')))
        if fr.get('tradesIn') != 'rest' or fr.get('ownIn') != 'rest':
            fails.append('%s: the trade list (%s) and the own folds (%s) must be in the rest of the frame' % (tag, fr.get('tradesIn'), fr.get('ownIn')))
    top, side, rest, trd = fr.get('top') or {}, fr.get('side') or {}, fr.get('rest') or {}, fr.get('trades') or {}
    if iw >= FRAME_TWO_COL:
        if fr.get('disp') != 'grid':
            fails.append('%s: from %d px the page frame is a two-column grid, it is display %r' % (tag, FRAME_TWO_COL, fr.get('disp')))
        if fr.get('listIn') != 'side':
            fails.append("%s: from %d px the strategy list must be in the frame's left side panel [data-lgframe-side], it is in %r"
                         % (tag, FRAME_TWO_COL, fr.get('listIn')))
        if not (top.get('shown') and side.get('shown') and rest.get('shown')):
            fails.append('%s: a part of the frame is not drawn (top %s, side %s, rest %s)' % (tag, top, side, rest))
        else:
            if side['r'] > top['l'] + 1:
                fails.append('%s: the side panel (right %s) is not left of the main column top block (left %s)' % (tag, side['r'], top['l']))
            if abs(side['t'] - (fr.get('kpis') or {}).get('t', -99)) > 2:
                fails.append('%s: the side panel (top %s) is not level with the KPI row (top %s)' % (tag, side['t'], (fr.get('kpis') or {}).get('t')))
            ls = fr.get('list') or {}
            if fr.get('listIn') == 'side' and (ls.get('l') is None or ls['l'] < side['l'] - 1 or ls['r'] > side['r'] + 1 or ls['r'] > top['l'] + 1):
                fails.append('%s: the strategy list (%s to %s) is not inside the side panel (%s to %s) and left of the top block (left %s)'
                             % (tag, ls.get('l'), ls.get('r'), side['l'], side['r'], top['l']))
            if rest['t'] < top['b'] - 1:
                fails.append('%s: the trade list part (top %s) does not start under the top block (bottom %s)' % (tag, rest['t'], top['b']))
            if (abs(rest['l'] - top['l']) > 2 or abs(rest['r'] - top['r']) > 2 or not trd.get('shown')
                    or trd['l'] < top['l'] - 2 or trd['r'] > top['r'] + 2):
                fails.append('%s: the trade list does not sit in the main column under the top block (trade list %s to %s, rest %s to %s, top block %s to %s)'
                             % (tag, trd.get('l'), trd.get('r'), rest['l'], rest['r'], top['l'], top['r']))
            if fr.get('sideInPos') != 'sticky':
                fails.append('%s: the side panel inner box is not sticky (position %r)' % (tag, fr.get('sideInPos')))
        if fr.get('sidePos') == 'sticky' or fr.get('qbxSidePos') == 'sticky':
            fails.append('%s: the list panel is sticky (panel %r, list section %r): only the panel inner box sticks'
                         % (tag, fr.get('sidePos'), fr.get('qbxSidePos')))
    else:
        if fr.get('disp') == 'grid':
            fails.append('%s: under %d px the page frame is one column, but it is a grid (%s)' % (tag, FRAME_TWO_COL, fr.get('cols')))
        cal, box = fr.get('cal') or {}, fr.get('qbxSide') or {}
        if fr.get('listIn') != 'side' or not cal or not box or not trd or box['t'] < cal['b'] - 1 or box['b'] > trd['t'] + 1:
            fails.append('%s: under %d px the strategy list (in %s, %s to %s) must sit between the calendar (bottom %s) and the trade list (top %s)'
                         % (tag, FRAME_TWO_COL, fr.get('listIn'), box.get('t'), box.get('b'), cal.get('b'), trd.get('t')))
    # the status line, directly under the hero
    hero, pills, sb = fr.get('hero') or {}, fr.get('pills') or {}, st.get('box') or {}
    if st.get('n') != 1:
        fails.append('%s: want one attention block .qbx-statusline under the hero, the page has %s' % (tag, st.get('n')))
    else:
        if not st.get('refresh'):
            fails.append('%s: the attention block has no Refresh button [data-qqqrefresh] in it' % tag)
        if (not st.get('afterHero') or not sb.get('shown') or not hero or sb['t'] < hero['b'] - 1 or sb['t'] - hero['b'] > STATUS_GAP_MAX
                or (pills and not lside and sb['b'] > pills['t'] + 1)):
            fails.append('%s: the status line (top %s, bottom %s, right after the hero %s) is not directly under the hero (bottom %s) and above the '
                         'range pills (top %s)' % (tag, sb.get('t'), sb.get('b'), st.get('afterHero'), hero.get('b'), pills.get('t')))
        if st.get('line'):
            fails.append('%s: the board still draws its own status line [data-lgstatus="qb"] - the one top-bar dot carries the status now' % tag)
    # the chart foot and its caption are gone; the controls stand in ONE column [data-lgccol="qb"] in the chart section, right of the plot (12-31, board 465)
    fo, co = fr.get('foot') or {}, fr.get('col') or {}
    if fo.get('n') or fo.get('caps'):
        fails.append('%s: the old chart foot or its caption is back (%s foot, %s caption)' % (tag, fo.get('n'), fo.get('caps')))
    cb, ch = co.get('box') or {}, co.get('chart') or {}
    if co.get('n') != 1 or not co.get('inChart') or not co.get('range') or co.get('sws') != 2:
        fails.append('%s: want one column of chart controls in the chart section with RANGE and the two switches (%r)' % (tag, co))
    elif lside and ch and (cb.get('l') is None or cb['l'] < (ch.get('r') or 0) - 1):
        fails.append('%s: the chart controls (left edge %s) are not right of the plot (right edge %s)' % (tag, cb.get('l'), ch.get('r')))
    # the Filters row, right after the list header, closed
    fl = fr.get('filt') or {}
    if fl.get('n'):   # LEDGER UI r2 step 7: nothing to filter on this board - the Filters row is gone and must stay gone
        fails.append("%s: the strategy list draws a Filters row [data-lgfilters=\"qb\"] again (%s on the page) - r2 step 7 removed it" % (tag, fl.get('n')))
    if False:
        if fl.get('exp') != 'false' or fl.get('hiddenAttr') is not True or fl.get('bodyShown'):
            fails.append('%s: the Filters row is not closed when first drawn (aria-expanded %s, body hidden %s, body shown %s)'
                         % (tag, fl.get('exp'), fl.get('hiddenAttr'), fl.get('bodyShown')))
        if fl.get('ctl') != 'qb-filters' or fl.get('bodyId') != 'qb-filters':
            fails.append('%s: the Filters button controls %r, its body is #%s (want qb-filters both)' % (tag, fl.get('ctl'), fl.get('bodyId')))
        if fl.get('sum') != 'none' or not fl.get('none'):
            fails.append("%s: the Filters row reads %r with the body line %r: this board has nothing to filter, so 'none' and the no-filters line"
                         % (tag, fl.get('sum'), fl.get('none')))
        else:
            want_none = 'Retired and Shadow are the folds below.' if retired else 'Shadow is the fold below.'
            if not fl['none'].endswith(want_none):
                fails.append('%s: the no-filters line reads %r, want it to end %r (it names the folds the list draws; Retired only while a leg '
                             'is retired - ENGU-Q #335, a no-order tracker since 2026-10-09)' % (tag, fl['none'], want_none))


def _judge_filters_run(tag, rec, fails):
    """The interaction run's Filters row: closed with nothing stored, a tap opens it in place (stored '1'), a redraw keeps it open, a second tap closes it
    (stored '0'), a redraw keeps it closed."""
    t = '%s: the Filters row' % tag
    if not rec:
        fails.append('%s was not tapped (no record)' % t)
        return
    if rec.get('threw'):
        fails.append('%s: the probe threw -- %s' % (t, _first(rec['threw'])))
        return
    b, o, rl, c, cr = (rec.get(x) or {} for x in ('before', 'open', 'reload', 'closed', 'closedReload'))
    if b.get('missing') and not o:   # LEDGER UI r2 step 7: the row is gone from this board - that is the pass
        return
    if not b.get('missing'):
        fails.append('%s is back on the page (%s) - r2 step 7 removed it' % (t, b))
        return
    if b.get('exp') != 'false' or b.get('shown') or b.get('stored') is not None:
        fails.append('%s does not start closed with nothing stored (%s)' % (t, b))
    if o.get('exp') != 'true' or not o.get('shown') or o.get('hiddenAttr') or o.get('stored') != '1':
        fails.append('%s did not open on a tap (aria-expanded %s, body shown %s, hidden %s, stored %r)'
                     % (t, o.get('exp'), o.get('shown'), o.get('hiddenAttr'), o.get('stored')))
    if not rec.get('sameList'):
        fails.append('%s: the tap redrew the strategy list (it opens in place)' % t)
    if 'no filters' not in (o.get('text') or ''):
        fails.append('%s opened without its no-filters line (%r)' % (t, (o.get('text') or '')[:120]))
    if rl.get('exp') != 'true' or not rl.get('shown'):
        fails.append('%s is not remembered: a redraw (all a reload has) finds it %s (aria-expanded %s)' % (t, 'shown' if rl.get('shown') else 'closed', rl.get('exp')))
    if c.get('exp') != 'false' or c.get('shown') or c.get('stored') != '0':
        fails.append('%s did not close on a second tap (aria-expanded %s, body shown %s, stored %r)' % (t, c.get('exp'), c.get('shown'), c.get('stored')))
    if cr.get('exp') != 'false' or cr.get('shown'):
        fails.append('%s opens again by itself after a redraw (aria-expanded %s)' % (t, cr.get('exp')))


def _flag_problems(tag, r, plain, fails):
    """?oldboards=1 draws the NEW page: the fold layout (qbx-lg6, the own box, the fold buttons and boxes), none of the removed previous board's markers
    or old disclosures, the same markup skeleton, page order, shared calendar / strategy list and trade list frame as the plain page for the same case,
    and LEDGER_OLDBOARDS is not a name in the page."""
    o = ((r.get('s11') or {}).get('shape')) or {}
    p = ((plain.get('s11') or {}).get('shape')) or {}
    if not o.get('lg6') or not o.get('ownBox') or not o.get('foldBtns') or not o.get('foldBoxes'):
        fails.append('%s: ?oldboards=1 does not draw the new page (qbx-lg6 %s, own box %s, %s fold buttons, %s fold boxes)'
                     % (tag, o.get('lg6'), o.get('ownBox'), o.get('foldBtns'), o.get('foldBoxes')))
    if o.get('modelToggle') or o.get('statusInChart'):
        fails.append('%s: ?oldboards=1 draws an old disclosure or the old status strip under the chart (model toggle %s, strip in chart %s)'
                     % (tag, o.get('modelToggle'), o.get('statusInChart')))
    sk, pk = o.get('skel') or {}, p.get('skel') or {}
    if not sk or [sk.get('n'), sk.get('h')] != [pk.get('n'), pk.get('h')]:
        fails.append('%s: the markup behind ?oldboards=1 is not the plain page (%s elements / hash %s, plain %s / %s)'
                     % (tag, sk.get('n'), sk.get('h'), pk.get('n'), pk.get('h')))
    old, pold = r.get('old') or {}, plain.get('old') or {}
    if old.get('oldMarks'):
        fails.append('%s: markers of the removed previous board are in the page: %s' % (tag, ', '.join(old['oldMarks'])))
    if old.get('flagConst') != 'undefined':
        fails.append('%s: LEDGER_OLDBOARDS is still a name in the page (typeof %s)' % (tag, old.get('flagConst')))
    if not old.get('sharedCalFold') or not old.get('sharedList'):
        fails.append('%s: ?oldboards=1 does not draw the shared calendar fold and strategy list (calendar fold %s, list %s)'
                     % (tag, old.get('sharedCalFold'), old.get('sharedList')))
    if not old.get('order') or old.get('order') != pold.get('order'):
        fails.append('%s: ?oldboards=1 changed the page order: %r (plain %r)' % (tag, old.get('order'), pold.get('order')))
    t0 = r.get('tl') or {}
    if t0.get('frames') != 1 or t0.get('oldSeg') or t0.get('oldRows'):
        fails.append('%s: ?oldboards=1 does not draw the one shared trade list frame (frames %s, old switch %s, old rows %s)'
                     % (tag, t0.get('frames'), t0.get('oldSeg'), t0.get('oldRows')))


# rules outside the house widths that are known and harmless, named one by one: the 26 px tap size of the CHART glyph (board 183, 11-25) and the open row's
# unrealized figure on a line of its own both start at 700 px instead of 600 (tools/paper_render_probe.py BP_KNOWN names the first one too)
# 701 (board 453, 12-30): BOX SILENT stands once, in the top line's words on a wide page (they go at 700 px) and as the chip under the figures below that
BP_KNOWN = ['.lg-paper .qbx-candle,.lg-paper .p2tl-chart{min-width:26px', '.qbx-openrow .lg-c-pnl .qbx-unr{display:block',
            '#qb-hero-chips [data-qbfresh="silent"]{display:none!important}']


def _static_breakpoints(path):
    """One set of breakpoints: every media / container query that styles this board uses only the house widths (600 phone, 740 compact, 800 / 920 list
    cells, 1100 rail). Read from the source text."""
    try:
        src = io.open(path, encoding='utf-8', newline='').read()
    except OSError as e:
        return ['the page source could not be read for the breakpoint check: %s' % e]
    bad = []
    for m in re.finditer(r'@(media|container)\b([^{;]*)\{', src):
        i, depth = m.end(), 1
        while i < len(src) and depth:
            c = src[i]
            depth += (c == '{') - (c == '}')
            i += 1
        body = src[m.start():i]
        if not re.search(r'\.(qb|qbx|qe)-|qqq|data-qb', body):
            continue
        if any(k in body for k in BP_KNOWN):
            continue
        for num in re.findall(r'(?:min|max)-(?:width|inline-size)\s*:\s*(\d+(?:\.\d+)?)\s*px', m.group(2)):
            if int(float(num)) not in S11_HOUSE:
                bad.append('@%s%s styles this board at %s px, which is no house width %s' % (m.group(1), m.group(2).rstrip(), num, S11_HOUSE))
    return bad


KEY_WORDS = ['book only = order never reached Webull', 'book price = no Webull fill price']


def _static_wording(path):
    """Wording the review fixed (L4, L6), read from the source: the chart key says BOOK ONLY and BOOK PRICE apart, and nothing says Webull has no
    paper API (the Orders mode sends to the Webull paper account)."""
    try:
        src = io.open(path, encoding='utf-8', newline='').read()
    except OSError as e:
        return ['the page source could not be read for the wording check: %s' % e]
    bad = ['the chart key no longer says %r' % k for k in KEY_WORDS if k not in src]
    if re.search(r'no paper API', src, re.I):
        bad.append("the page still says Webull has no paper API (the Rails fold): the Orders mode sends to the Webull paper account")
    # LEDGER UI r2 (scope SCOPE_LEDGER_UI_R2_2026-11-03): one empty-state string, the REAL open line says n/a (never 0), the Webull row's
    # Avg hold is a figure from the leg's own trades (never the old '--' placeholder), the strategies row anatomy on every board
    if "const LEDGER_NO_TRADES='No trades';" not in src:
        bad.append("the one empty-state string (const LEDGER_NO_TRADES='No trades') is gone from the source")
    for old_s in ('No trades in this range.', 'no trades this month', 'no trades closed today', 'No trades in this range'):
        if old_s in src:
            bad.append('the source still carries the old empty-state wording %r (r2 item 17: one string, LEDGER_NO_TRADES)' % old_s)
    if 'unrealized n/a' not in src or 'open at NinjaTrader' not in src:
        bad.append("REAL's open line lost 'unrealized n/a . N open at NinjaTrader' (r2: the broker gives no mark, so n/a - never 0)")
    if "ledgerMsRow('Avg hold',holdTxt)" not in src or 'legS.avgHoldMins' not in src:
        bad.append("the Webull strategies row's Avg hold is no longer built from the leg's own trades (legS.avgHoldMins) - it must not read '--'")
    for need in ('data-qbrowopen=', 'data-qbrowequity=', 'data-p2rowopen=', 'data-p2rowequity=', 'data-hmrowopen', 'class="lg-row-more"', 'data-lgrowmore='):
        if need not in src:
            bad.append('the strategies-row anatomy marker %r (closed / unrealized / equity + chevron) is gone from the source' % need)
    return bad


def find_chrome():
    cands = [os.path.join('C:' + os.sep, 'Program Files', 'Google', 'Chrome', 'Application', 'chrome.exe'),
             os.path.join('C:' + os.sep, 'Program Files (x86)', 'Google', 'Chrome', 'Application', 'chrome.exe')]
    local = os.environ.get('LOCALAPPDATA')
    if local:
        cands.append(os.path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'))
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


def qe_pnl_of(t):
    """The board's P&L of record for one trade (index.html qePnlOf): pnl_record, else the book
    pnl, else the re-priced real_pnl, else 0. A null or empty field is missing, never $0."""
    for k in ('pnl_record', 'pnl', 'real_pnl'):
        v = t.get(k)
        if v is None or v == '':
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if v == v and v not in (float('inf'), float('-inf')):
            return v
    return 0.0


FAMILY = {'ORB': 'ORB', 'ENGUQ': 'ENGU-Q', 'NOISE': 'NOISE'}
CURRENT_RUN = {'ORB': '#314', 'ENGUQ': '#335', 'NOISE': '#382'}
NOISE_SWITCH = '2026-09-24'   # NOISE #304 -> #382 (index.html QE_LEG_VERSIONS)
TID_RE = re.compile(r'^([A-Za-z0-9_]+)-\d{8}T\d{6}Z-[LS]$')


def expected_leg_name(t):
    """The strategy name a trade row must show, worked out here and not read off the page: the
    run in the trade id when the id carries one (NOISE_304-... -> #304), else NOISE before the
    09-24 switch -> #304, else the leg's current run."""
    leg = str(t.get('leg') or '')
    fam = FAMILY.get(leg, leg)
    m = TID_RE.match(str(t.get('trade_id') or ''))
    dg = re.search(r'_(\d+)$', m.group(1)) if m else None
    if dg:
        return '%s #%s' % (fam, dg.group(1))
    day = str(t.get('entry_ts') or t.get('exit_ts') or '')[:10]
    if leg == 'NOISE' and re.match(r'^\d{4}-\d{2}-\d{2}$', day) and day < NOISE_SWITCH:
        return 'NOISE #304'
    return '%s %s' % (fam, CURRENT_RUN.get(leg, ''))


def el_money(v, signed=False, compact_from=100000):
    """index.html elMoney (board 145-D: ONE money format on the ledger pages; tools/money_fmt_probe.py pins the JS):
    under $1,000 cents kept, $1,000 up whole dollars with commas, compact from $100,000 ($987.7k / $1.23M);
    signed: '+' on a gain, '-' on a loss, no sign on zero (a value that rounds to $0.00 is zero)."""
    if v is None or v == '':
        return '\u2014'
    n = float(v)
    a = abs(n)
    if a >= compact_from:
        body = ('$%.2fM' % (_js_round(a / 1e4) / 100)) if a >= 999950 else ('$%.1fk' % (_js_round(a / 100) / 10))
    elif a >= 1000:
        body = '$' + format(_js_round(a), ',')
    else:
        c = _js_round(a * 100) / 100
        body = ('$' + format(_js_round(a), ',')) if c >= 1000 else ('$%.2f' % c)
        if c == 0:
            n = 0
    return ('-' if n < 0 else ('+' if signed and n > 0 else '')) + body


def money(v):
    """index.html ledgerMoney / qeMoney (board 145-D): elMoney."""
    return el_money(v)


def _close_day(t):
    """index.html qeTradeDate: the New York day a trade closed (exit_ts), else its entry day."""
    d = str(t.get('exit_ts') or '')[:10] or str(t.get('entry_ts') or '')[:10]
    return d if re.match(r'^\d{4}-\d{2}-\d{2}$', d) else None


def _is_shadow(t):
    return t.get('shadow') is True or str(t.get('shadow') or '').lower() == 'true' or str(t.get('layer') or '').lower() == 'shadow'


def _js_round(x):
    return int(math.floor(x + 0.5))


def signed(v):
    """index.html ledgerSigned (board 145-D): elMoney signed - '+$1.00' / '-$1.00', a zero reads '$0.00'."""
    return el_money(v, signed=True)


def short_money(v):
    """index.html ledgerShortMoney without its sign (board 145-D): elMoney compact from $10,000 - $275.66, $1,234, $12.3k."""
    return el_money(abs(v), compact_from=10000)


def _fin(v):
    """index.html qeFinRec: a finite number, else None (null / '' / text / NaN are missing)."""
    if v is None or v == '':
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if (v == v and v not in (float('inf'), float('-inf'))) else None


def _range_rows(trades, cutoff=None):
    """The trades the stats count: shadow rows left out, closed on or after `cutoff`, in exit order."""
    rows = [t for t in trades if not _is_shadow(t)]
    if cutoff:
        rows = [t for t in rows if (_close_day(t) or '') >= cutoff]
    return sorted(rows, key=lambda t: str(t.get('exit_ts') or t.get('entry_ts') or ''))


def expected_more(trades, cutoff=None):
    """More stats rows worked out here: {'Group|Label': value text}, or {} when the range is empty."""
    rows = _range_rows(trades, cutoff)
    if not rows:
        return {}
    vals = [qe_pnl_of(t) for t in rows]
    net = run = peak = dd = 0.0
    for v in vals:
        net += v
        run += v
        peak = max(peak, run)
        dd = max(dd, peak - run)
    broker = book = 0.0
    bo = wb = 0
    for t in rows:
        if t.get('book_only'):
            bo += 1
        else:
            broker += qe_pnl_of(t)
            a, r = _fin(t.get('pnl')), _fin(t.get('real_pnl'))
            book += a if a is not None else (r if r is not None else 0.0)
        if str(t.get('pnl_record_src') or '') == 'webull':
            wb += 1
    n = len(rows)
    # the current streak, walked back from the newest exit ($0 trades skipped), as ledgerStats counts it
    sn = sd = 0
    for v in reversed(vals):
        if not v:
            continue
        d = 1 if v > 0 else -1
        if not sn:
            sn, sd = 1, d
        elif d == sd:
            sn += 1
        else:
            break
    streak = '--' if not sn else '%d %s' % (sn, ('wins' if sn > 1 else 'win') if sd > 0 else ('losses' if sn > 1 else 'loss'))
    return {'Returns|Net P&L': signed(net), 'Risk|Max drawdown': money(dd), 'Risk|Current streak': streak,
            'Account|Broker made': signed(broker), 'Account|Book figure': signed(book),
            'Account|Book-only trades': '%d of %d' % (bo, n),
            'Account|Fill coverage': '%d of %d (%d%%)' % (wb, n, _js_round(wb / n * 100)),
            'Best and worst trade|Best trade': signed(max(vals)),
            'Best and worst trade|Worst trade': signed(min(vals))}


def expected_stats(trades, cutoff=None):
    """The four LEDGER tiles worked out here, not read off the page: the trades that closed on or after
    `cutoff` (None = all), shadow rows left out, walked in exit order at the P&L of record. A $0 trade is
    neither a win nor a loss. Returns {key: (value text, sub text)}."""
    rows = _range_rows(trades, cutoff)
    vals = [qe_pnl_of(t) for t in rows]
    n = len(vals)
    w = sum(1 for v in vals if v > 0)
    l = sum(1 for v in vals if v < 0)
    f = n - w - l
    gw = sum(v for v in vals if v > 0)
    gl = -sum(v for v in vals if v < 0)
    run = peak = dd = 0.0
    for v in vals:
        run += v
        peak = max(peak, run)
        dd = max(dd, peak - run)
    days = len(set(d for d in (_close_day(t) for t in rows) if d))
    # LEDGER redesign step 10 (owner 2026-11-01): NET P&L is the first tile and carries the trade count on its sub-line; TRADES is gone
    net = sum(vals)
    if not n:
        return {'net': ('--', ''), 'winrate': ('--', ''), 'pf': ('--', ''), 'maxdd': ('--', '')}
    wr = ('%d%%' % _js_round(w / (w + l) * 100)) if (w + l) else '--'
    pf = '--' if (not gw and not gl) else ('%.2f' % (gw / gl) if gl > 0 else 'no losses')
    # v91.72 (owner 11-21 'no ellipsis'): the paper tiles' short sub-lines; the long words ride in each tile's hover
    return {'net': (signed(net), '%d tr · %d d' % (n, days)),
            'winrate': (wr, '%dW %dL' % (w, l) + (' %dE' % f if f else '')),
            'pf': (pf, ('%s / %s' % (short_money(gw), short_money(gl))) if (gw or gl) else ''),
            'maxdd': (money(dd), '')}


def month_won(trades, month):
    """The calendar's '% won' for one month: wins / (wins + losses), a $0 trade is neither."""
    vals = [qe_pnl_of(t) for t in trades if (_close_day(t) or '').startswith(month)]
    w = sum(1 for v in vals if v > 0)
    l = sum(1 for v in vals if v < 0)
    return _js_round(w / (w + l) * 100) if (w + l) else None


def _zero_doc(fixture):
    """The fixture with its newest September loss turned into a $0 trade (P&L of record 0)."""
    doc = json.loads(json.dumps(fixture))
    for t in doc.get('trades_all') or []:
        if (_close_day(t) or '').startswith('2026-09') and qe_pnl_of(t) < 0:
            t['pnl_record'] = 0.0
            t['pnl'] = '0.0'
            break
    return doc


def _cutoff(range_key, today=STAT_TODAY):
    """index.html ledgerCutoff: the first New York day a range keeps (None = ALL)."""
    if range_key == 'TODAY':
        return today
    if range_key == 'YTD':
        return today[:4] + '-01-01'
    days = {'1W': 7, '1M': 30, '3M': 90}.get(range_key)
    if not days:
        return None
    y, m, d = map(int, today.split('-'))
    import datetime
    return (datetime.date(y, m, d) - datetime.timedelta(days=days - 1)).isoformat()  # 1W = 7 days counting today (W131 8, 11-16)


SHADOW_PNL = 5000.0


def _shadow_doc(fixture):
    """The fixture plus one shadow row worth $5,000 that closed today: it must change no stat."""
    doc = json.loads(json.dumps(fixture))
    tr = doc.get('trades_all') or []
    last = max(tr, key=lambda t: str(t.get('exit_ts') or ''))
    s = json.loads(json.dumps(last))
    s.update({'shadow': True, 'pnl_record': SHADOW_PNL, 'pnl': str(SHADOW_PNL), 'real_pnl': str(SHADOW_PNL),
              'exit_ts': STAT_TODAY + ' 15:50:00', 'trade_id': 'NOISE-20261005T195000Z-L', 'book_only': False})
    tr.append(s)
    return doc


# MANAGER #87 d (2026-10-09): the box's shadow_trades block -- a separate top-level key of the status doc, never rows in trades_all.
SHADOW_SUB = 'shadow · no orders'     # every shadow row's sub-line (LEDGER UI r2 step 1: the group header already says not counted)
SEED_TAG = 'carried from seed'                        # the tag on a leg whose trade was carried from its cold-start seed
SHADOW_FIRST = 'ENGU-Q #335'                          # the fold's first row
ENGUQ_EXIT = ('2026-10-08T13:01:00-04:00', 746.8612)  # ENGU-Q #335's seeded 09-28 long, closed (the shadow ledger, 10-08)
SHADOW_CAPPED = 12                                    # a block whose box dropped this many older trades (the fold's note says so)
SHADOW_ERROR = 'shadow ledger not found'              # api/qqq_exec.py's error form: the block is there, with no legs and no trades
# MANAGER #108: the DIP #424 legs carry no variant word in their keys, so the board names them (index.html QB_SH_LEGS), and their hover
# says how the strategy trades (one trade per dip mechanism, decided on a daily close, entered at the next session's 09:30 open)
# v91.91 ONE LABEL (owner 11-22): FAMILY #RUN.CFG MODE, the set from PAPER_LEG_PARAMS (DIP_424F's mode word is QB_SH_LEGS's 'fixed')
SHADOW_LEG_NAMES = {'DIP_424K': 'DIP #424.50 keel', 'DIP_424F': 'DIP #424.25 fixed', 'ENGUQ_335': 'ENGU-Q #335',
                    'NOISE_422_PLAIN': 'NOISE #422.26', 'NOISE_422_FIXED': 'NOISE #422.26 fixed', 'NOISE_422_KEEL': 'NOISE #422.36 keel'}
SHADOW_DIP_NOTE = ('Seven long-only dip mechanisms, each decided on a daily close and entered at the next session\u2019s 09:30 open '
                   '(the backtest\u2019s fill), so up to 7 of its trades can be open at once.')
SHADOW_LEG_NOTES = {'DIP_424K': SHADOW_DIP_NOTE + ' Each trade is sized by KEEL v12.',
                    'DIP_424F': SHADOW_DIP_NOTE + ' Every trade is 1.245\u00d7 (KEEL\u2019s average size over #424\u2019s walk-forward trades).'}
# the fixture block's rows, in the fold's order (by family: ENGU-Q, NOISE, DIP; the box's order inside one), and the DIP legs' open lines
# v92.20 config labels: a row whose config is the run's own defaults reads 'defaults' where a set number would be
SHADOW_ROW_ORDER = ['ENGU-Q #335', 'NOISE #422.26', 'NOISE #422.26 fixed', 'NOISE #422.36 keel']   # DIP #424 retired 11-16: its rows left the fold
SHADOW_DIP_OPEN = {'DIP #424.50 keel': '3 open, long since 10-01 · +$196.53 at 751.73',
                   'DIP #424.25 fixed': '3 open, long since 10-01 · +$259.34 at 751.73'}
# a block whose box lists DIP first and NOISE out of its usual order: the fold still reads ENGU-Q, NOISE, DIP (the box's order inside each)
SHADOW_LEGS_DIP_FIRST = ['DIP_424F', 'DIP_424K', 'NOISE_422_KEEL', 'NOISE_422_PLAIN', 'NOISE_422_FIXED', 'ENGUQ_335']
SHADOW_ROW_ORDER_DIP_FIRST = ['ENGU-Q #335', 'NOISE #422.36 keel', 'NOISE #422.26', 'NOISE #422.26 fixed']
_SHADOW_BLOCK = {}


def _shadow_block():
    """The fixture's shadow_trades block (a fresh copy each call)."""
    if 'b' not in _SHADOW_BLOCK:
        _SHADOW_BLOCK['b'] = json.load(io.open(SHADOW_FIXTURE, encoding='utf-8'))['shadow_trades']
    return json.loads(json.dumps(_SHADOW_BLOCK['b']))


def _shtr_doc(base, closed=False, dup_of=None, capped=0, error=None, legs=None):
    """`base` plus the box's shadow_trades block. closed: ENGU-Q's seeded long has closed (ENGUQ_EXIT). dup_of: a trades_all shadow
    row whose trade id the block also carries (as a NOISE #422 plain trade with its own price), so the fold must show it once.
    capped: the box dropped that many older trades (the fold's note says so). error: the box could not read its shadow ledger
    (api/qqq_exec.py's error form: no legs, no trades, the reason). legs: the box lists its legs in this order instead."""
    doc = json.loads(json.dumps(base))
    b = _shadow_block()
    b['capped'] = capped
    if legs is not None:
        b['legs'] = list(legs)
    if error:
        b.update({'legs': [], 'trades': [], 'error': error})
        doc['shadow_trades'] = b
        return doc
    if closed:
        for t in b['trades']:
            if t['leg'] == 'ENGUQ_335' and t.get('exit_time') is None:
                px = ENGUQ_EXIT[1]
                t.update({'exit_time': ENGUQ_EXIT[0], 'exit_px': px, 'mark_px': None, 'unreal_usd': None,
                          'pnl_usd': round((px - t['entry_px']) * t['shares'], 2)})
    if dup_of is not None:
        b['trades'].insert(0, {'leg': 'NOISE_422_PLAIN', 'trade_id': dup_of['trade_id'], 'side': 'long',
                               'entry_time': '2026-10-05T15:20:00-04:00', 'entry_px': 750.0, 'exit_time': '2026-10-05T15:50:00-04:00',
                               'exit_px': 751.25, 'size': 1.0, 'shares': 10, 'seeded': False, 'pnl_usd': 12.5,
                               'mark_px': None, 'unreal_usd': None})
    doc['shadow_trades'] = b
    return doc


def _shadow_both_doc(fixture):
    """The trade list run's doc: a trades_all shadow row closed today AND the box's shadow_trades block."""
    return _shtr_doc(_shadow_doc(fixture))


def _ny_wall(s):
    """index.html qbShWhen: an ISO stamp with an offset (or Z) -> its New York (day, 'HH:MM'); a bare stamp is New York already."""
    import datetime as _dt
    s = str(s or '').strip()
    if not s:
        return None
    if re.search(r'(Z|[+-]\d{2}:?\d{2})$', s):
        try:
            t = _dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
        except ValueError:
            return None
        ms = t.timestamp() * 1000
        for off in (4, 5):
            w = t.astimezone(_dt.timezone(_dt.timedelta(hours=-off))).replace(tzinfo=None)
            if abs(et_ms(w.strftime('%Y-%m-%d %H:%M:%S')) - ms) < 1000:
                return (w.strftime('%Y-%m-%d'), w.strftime('%H:%M'))
        return None
    m = re.match(r'^(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?', s)
    return (m.group(1), m.group(2) or '') if m else None


LEG_SETS = {}   # filled by _load_leg_sets for the page being judged


def _load_leg_sets(path):
    """What each Webull row must say about its set, worked out from the page's own tables (LEDGER_KP_QBKEY, PAPER_LEG_PARAMS, PAPER_CFG_IDS)
    with the paper probe's mirror of cfgPaperCell: {row key: (run, inner row in the link's data-qbcell, stored number in the name or None,
    the expander's Parameter set)}. board 386: name, expander and hover print the stored number; only data-qbcell keeps the inner row."""
    import paper_render_probe as ppr
    LEG_SETS.clear()
    src = io.open(path, encoding='utf-8', newline='').read()
    plp, ids = ppr._paper_leg_params(src), ppr._paper_cfg_ids(src)
    m = re.search(r"const LEDGER_KP_QBKEY=\{([^}]*)\}", src)
    for key, lk in re.findall(r"(\w+):'(\w+)'", m.group(1) if m else ''):
        p = plp.get(lk) or {}
        run, cell, variant, how = str(p.get('run')), p.get('cell'), str(p.get('variant') or 'raw'), p.get('how') or ''
        if cell is None:
            LEG_SETS[key] = (run, None, None, 'set not found in report')
        elif _num(cell) is not None and _num(cell) <= 0:
            LEG_SETS[key] = (run, str(cell), 'defaults', 'set 0 (defaults)')
        else:
            no, raw = ppr._paper_cell(run, cell, variant, how, ids)[0], ppr._paper_cell(run, cell, 'raw', how, ids)[0]
            LEG_SETS[key] = (run, str(cell), str(no) if no else None,
                             ('set %s' % no) if no else ('set %s raw, with %s' % (raw, variant)) if raw else 'set not found in report')
    return LEG_SETS


def shadow_leg_name(k):
    """index.html qbShLegName (v91.91 ONE LABEL): 'ENGUQ_335' -> 'ENGU-Q #335', 'NOISE_422_KEEL' -> 'NOISE #422.36 keel',
    'DIP_424F' -> 'DIP #424.25 fixed' (SHADOW_LEG_NAMES); a key with no recorded set -> 'FAMILY #N mode' (board 388).
    v92.20 config labels: set 0 is the run's OWN DEFAULTS, and the page spells that word out instead of printing '.0'."""
    if str(k or '') in SHADOW_LEG_NAMES:
        return SHADOW_LEG_NAMES[str(k)]
    m = re.match(r'^([A-Za-z]+)_(\d+)(?:_(\w+))?$', str(k or ''))
    if not m:
        return str(k) if k not in (None, '') else '—'
    v = (m.group(3) or '').lower()
    mode = next((w for w in ('hybrid', 'keel', 'tilt', 'gate', 'fixed') if w in v), 'raw')
    return FAMILY.get(m.group(1).upper(), m.group(1).upper()) + ' #' + m.group(2) + ('' if mode == 'raw' else ' ' + mode)   # raw is left out (board 406)


def _shadow_block_trades(doc):
    """index.html qbShTr: the block's trades with their New York entry / exit, price, shares and whether still open."""
    b = doc.get('shadow_trades')
    if not isinstance(b, dict):
        return None, []
    base = _fin(b.get('base_shares'))
    base = base if base and base > 0 else 10
    out = []
    for x in b.get('trades') or []:
        if not isinstance(x, dict) or not x.get('leg'):
            continue
        side = 'short' if str(x.get('side') or 'long').lower() == 'short' else 'long'
        en = _ny_wall(x.get('entry_time'))
        ex = _ny_wall(x.get('exit_time')) if x.get('exit_time') else None
        ep, xp = _fin(x.get('entry_px')), _fin(x.get('exit_px'))
        sz = _fin(x.get('size'))
        sz = sz if sz and sz > 0 else 1.0
        sh = _fin(x.get('shares'))
        sh = sh if sh is not None else _js_round(base * sz * 1e4) / 1e4   # base x size exactly, as the box prices it
        pnl = _fin(x.get('pnl_usd'))
        if pnl is None and ex and ep is not None and xp is not None:
            pnl = _js_round((xp - ep) * sh * (-1 if side == 'short' else 1) * 100) / 100.0
        is_open = not x.get('exit_time')
        out.append({'leg': str(x['leg']), 'trade_id': str(x.get('trade_id') or ''), 'side': side, 'en': en, 'ep': ep,
                    'open': is_open, 'pnl': pnl if (ex and pnl is not None) else None, 'exit_day': ex[0] if ex else None,
                    'seeded': x.get('seeded') is True, 'mark': None if x.get('exit_time') else _fin(x.get('mark_px')),
                    'unreal': None if x.get('exit_time') else _fin(x.get('unreal_usd'))})
    return base, out


def _shadow_open_line(os_):
    """index.html shOpenLine. One trade: '1 open, long since 09-28 @ 738.03 · +$137.01 at 751.73'. Several at once (DIP #424, one per
    mechanism): '3 open, long since 10-01 · +$259.34 at 751.73' -- the OLDEST open entry, no entry price, the open P&L summed, at the price
    they are all marked at (else 'at the last price'); open both ways: '2 open: 1 long since 10-01, 1 short since 10-05 ...'."""
    srt = sorted(os_, key=lambda x: (x['en'][0] + ' ' + x['en'][1]) if x['en'] else '')
    t, one = srt[0], len(os_) == 1

    def day(x):
        return x['en'][0][5:] if x['en'] else '?'
    sides = [a for a in ([x for x in srt if x['side'] == sd] for sd in ('long', 'short')) if a]
    if len(sides) > 1:
        s = '%d open: %s' % (len(os_), ', '.join('%d %s since %s' % (len(a), a[0]['side'], day(a[0])) for a in sides))
    else:
        s = '%d open, %s since %s' % (len(os_), t['side'], day(t))
    if one and t['ep'] is not None:
        s += ' @ %.2f' % t['ep']
    u = [x['unreal'] for x in os_ if x['unreal'] is not None]
    mk = [x['mark'] for x in os_]
    mk1 = mk[0] if all(v is not None and v == mk[0] for v in mk) else None
    if len(u) == len(os_):
        s += ' · ' + signed(round(sum(u), 2)) + ((' at %.2f' % mk1) if mk1 is not None else ' at the last price')
    return s


# LEDGER unify steps 7 + 10: the shared calendar and the shared strategy list, recomputed here from the fixture (never read off
# the page). The calendar takes the chosen range's trades at the P&L of record on their close day; the list's rows are the legs
# the board names (ORB #314, ENGU-Q #335, NOISE #382), the range's P&L of record, trades and win rate.
LIST_GROUPS = ['book', 'shadow', 'retired']   # v91.89: LIVE, SHADOW (a label group, only with shadow legs), the 'retired (n)' fold
BOOK_NAMES = ['ORB #314', 'ENGU-Q #335', 'NOISE #382', 'NOISE #555', 'NOISE #545']
# ^ the rows under BOOK with no leg retired, or while ENGU-Q holds a position. The roster is QE_LEGS in index.html: NOISE #555.42 keel
#   and NOISE #545.35 keel went live as paper legs on 2026-11-23 (9eaf67dc), which is why they are here.
RETIRED_NAME = 'ENGU-Q #335'
# BOOK SIDEBAR (board 113): the book table the page reads (users/{uid}/meta/book_legs, tools/book_legs_publish.py), seeded on every case.
#   '30_prov' is the only book whose QQQ-executor legs are ORB #314 + NOISE #382 - the BOOK rows while ENGU-Q is retired - so it is the
#   ACTIVE book there; with ENGU-Q a BOOK row no book matches and the head says 'Live book'. NOISE382 has no usd_per_year and GLDNIGHT has
#   no executor: a missing field must leave nothing behind (never 'undefined', 'NaN' or $0).
BOOK_LEGS_FIX = {'basis': 'probe fixture', 'books': {
    '463_nogold': {'row': 'Book #463 today, no gold', 'label': 'no gold - estimate', 'provisional': False, 'usd_per_year': 121156,
                   'max_dd_pct': 37.4, 'legs': [{'id': 'ENGUQ335', 'name': 'ENGU-Q', 'run': '#335', 'size': '1 NQ', 'usd_per_year': 35450},
                                                {'id': 'ORB234', 'name': 'ORB', 'run': '#234', 'size': '1 NQ', 'usd_per_year': 30000}]},
    '30_prov_nogold': {'row': '30 provisional no gold', 'label': 'estimate, probe', 'provisional': True, 'usd_per_year': 98765.4,
                'old_champion_usd_per_year': 140142, 'roc30': 97.1, 'sortino': 4.51, 'max_dd_pct': 31.2, 'max_dd_ex2020_pct': 24.6,
                'usd_per_year_2016_20': 68870, 'usd_per_year_2021_25': 173344,
                'legs': [{'id': 'ORB314', 'name': 'ORB', 'run': '#314', 'size': '1 NQ', 'nq_contracts': 1.0, 'share_pct': 40.5,
                          'usd_per_year': 40000, 'status': 'stitched'},
                         {'id': 'NOISE382', 'name': 'NOISE', 'run': '#382', 'status': 'stitched'},
                         {'id': 'NOISE555', 'name': 'NOISE', 'run': '#555', 'status': 'stitched'},
                         {'id': 'NOISE545', 'name': 'NOISE', 'run': '#545', 'status': 'stitched'},
                         {'id': 'OPUS86a', 'name': 'last-10-minutes stock trade', 'run': '', 'size': '$100k a side', 'usd_per_year': 5000, 'status': 'fixed rule'}]},
    # v91.91: a gold book (a '_nogold' twin exists) - the page must leave it out
    '30_prov': {'row': '30 provisional', 'label': 'estimate, probe, WITH GOLD', 'provisional': True, 'usd_per_year': 1,
                'legs': [{'id': 'ORB314', 'name': 'ORB', 'run': '#314'}, {'id': 'NOISE382', 'name': 'NOISE', 'run': '#382'},
                         {'id': 'GLDNIGHT', 'name': 'GLD night', 'run': '', 'size': '100 sh'}]}}}
BOOK_HEAD_WANT = ['Book 30 provisional', 'estimate', '$98,765/yr', 'was $140.1k', 'max DD 31.2%', 'ex-2020 24.6%', 'ROC30 97.1',
                  'Sortino 4.51', '2016-20 $68,870', '2021-25 $173.3k']   # board 145-D: elMoney compacts from $100,000
BOOK_NAMES_RETIRED = ['ORB #314', 'NOISE #382', 'NOISE #555', 'NOISE #545']   # the BOOK rows while ENGU-Q is retired (the page's default) and holds no position
LEG_KEYS = [('ORB', 'ORB #314'), ('ENGUQ', 'ENGU-Q #335'), ('NOISE', 'NOISE #382'),
            ('NOISE555', 'NOISE #555'), ('NOISE545', 'NOISE #545')]
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December']
RANGE_WORD = {'TODAY': 'today', '1W': 'past week', '1M': 'past month', '3M': 'past 3 months', 'YTD': 'year to date',
              'ALL': 'all time'}
LIST_VH_MAX = 1.0   # phone: the trade list (the History section) starts within this many viewport heights of the board top
# PHONE ROW HEIGHT: ONE LINE WAS TRADED FOR THE WHOLE NAME (owner 2026-11-08, and the two wants do
#   not both fit). The old rule was one strategy per line on a phone, 62 px. It was held by clipping
#   the name with an ellipsis, which is how the DIP row came to read 'DIP #...' on his phone - the
#   run number, the parameter set and the model word, the only things on the row that say WHICH run
#   is trading his money, were the characters being thrown away. He asked for the full label,
#   wrapped, never an ellipsis, on phone and laptop. So the name may now take the lines it needs and
#   the ceiling rises to fit a wrapped name and tag - measured at 116 px for the longest label on the
#   board ('DIP #424.25 raw' plus LONG / HELD), 100 px for ENGU-Q. 120 px keeps the check alive: it
#   still fails a row that grows a third line or an unwanted block, which is what this guard is for.
# THE LABEL IS NEVER CUT (owner 2026-11-08, final spec, priority 1), so this cannot also demand one
# line. With the value column down to one figure the name does fit on one line at 390px, but it is
# ALLOWED to wrap rather than lose a character, and the ceiling only has to stop the row growing by
# stealth: two lines of name plus its figures pass, a third does not.
PHONE_ROW_MAX_H = 96
# owner 10-31 15:50: the quiet note beside the run number names the parameter SET ('· set 2') or says
# '· set not found in report' (api/paper_leg_params.py); never 'not recorded'
PARAMS_NOTE_RE = re.compile(r'^· set (\d+|not found in report)(?: \(defaults\))?\s*')
PARAMS_NOTE = '· set'


# owner 10-31 (row 76): the words of a strategy name on the page carry run.set and the model word - 'NOISE #382.13 keel',
# 'DIP #424 raw' - in the legend, the chips, the trade rows and the open line. _plain() takes them back to family + run
# ('NOISE #382') so every check pinned on the plain words keeps reading; the words themselves are judged by LABEL_RE on the rows.
SETW_RE = re.compile(r'(#\d+)(?:(?:\.\d+| defaults)?(?: (?:raw|keel|fixed|hybrid|tilt|comp))|(?:\.\d+| defaults))(?=$|[^\w.])')


def _same_curve(a, b):
    """The same drawing, give or take the 2 px the page leaves in a chart's height (_lgFitRun0 spares itself a redraw for less).
    a / b = '<length of the svg>|<the first points>'. x must agree, y may differ by 2 px; a line more or less changes the length."""
    if a == b:
        return True
    try:
        (la, pa), (lb, pb) = [(int(s.split('|', 1)[0]), re.findall(r'[ML](-?[\d.]+),(-?[\d.]+)(?=[ML])', s)) for s in (a, b)]
    except (AttributeError, ValueError, IndexError):
        return False
    return (abs(la - lb) <= 24 and len(pa) == len(pb) > 2
            and all(abs(float(p[0]) - float(q[0])) < .15 and abs(float(p[1]) - float(q[1])) <= 2.05 for p, q in zip(pa, pb)))


def _lines_ok(lines, want):
    """The chart's line names, without set number and model word, in full or as a narrow bar writes a line that holds two runs ('NOISE #382 +1')."""
    got = [re.sub(r' (?:raw|keel)$', '', _plain(x)) for x in lines or []]
    return got in (want, [re.sub(r'#\d+ \+ (#\d+)', r'\1 +1', x) for x in want])


def _plain(name):
    return SETW_RE.sub(r'\1', name) if isinstance(name, str) else name


RAW_KEYS = ('label', 'cell')   # the readout fields kept as shown (the row words LABEL_RE judges)


def _plain_readout(x, key=None):
    if isinstance(x, dict):
        return dict((k, (v if k in RAW_KEYS else _plain_readout(v, k))) for k, v in x.items())
    if isinstance(x, list):
        return [_plain_readout(v, key) for v in x]
    return _plain(x) if isinstance(x, str) else x


def _after_params(tag):
    """A row's tag without its leading params note (the side pill and the rest follow it)."""
    m = PARAMS_NOTE_RE.match(tag or '')
    return tag[m.end():].strip() if m else tag
PHONE_ROW_OPEN_H = 14  # owner 10-31 14:35: a row that holds lots carries one more small line ('open -$X · N lots') under its figures
SHADOW_NOTE = 'None are in the box'
NOTE_MARK = 'was #304'          # NOISE's note under its row: 'since Sep 24 · was #304 · KEEL v12 ...'
OTHER_NAME = 'Other legs'       # the list's row for trades of a strategy the board has no row for
OTHER_LEG = 'TTM'


def _grey(css):
    """'rgb(r, g, b)' / 'rgba(r, g, b, a)' with r = g = b (MONO has no hue); a clear colour passes."""
    p = [float(x) for x in re.findall(r'[\d.]+', css or '')]
    if len(p) >= 4 and p[3] == 0:
        return True
    return len(p) >= 3 and p[0] == p[1] == p[2]


def _money_val(txt):
    """'+$41.11' / '-$1,234' / '$0.00' / '+$12.3k' -> float, else None (board 145-D: the elMoney forms)."""
    m = re.match(r'^([+-]?)\$([\d,]+(?:\.\d+)?)([kM]?)$', (txt or '').strip())
    if not m:
        return None
    v = float(m.group(2).replace(',', '')) * {'': 1, 'k': 1e3, 'M': 1e6}[m.group(3)]
    return -v if m.group(1) == '-' else v


def expected_cal(trades, cutoff=None):
    """{day: {'v': money, 'n': trades, 'w': wins, 'l': losses}} -- what the calendar draws: the range's trades (shadow
    rows left out) at the P&L of record on the New York day each one closed. A $0 trade is neither a win nor a loss."""
    days = {}
    for t in _range_rows(trades, cutoff):
        d = _close_day(t)
        if not d:
            continue
        c = days.setdefault(d, {'v': 0.0, 'n': 0, 'w': 0, 'l': 0})
        v = qe_pnl_of(t)
        c['v'] += v
        c['n'] += 1
        if v > 0:
            c['w'] += 1
        elif v < 0:
            c['l'] += 1
    return days


FILL_HATCH_WORSE_PS = 0.25   # owner 11-21 (AND rule: outside the band AND over 25c worse): the page's FILL_HATCH_WORSE_PS / the box's api.qqq_exec.FILL_HATCH_WORSE_PS


def _fill_side_hatch(x):
    """The page's ledgerFillSideHatch (AND rule, 11-21): one packed fp side outside its band (pok 0) AND more than 25c worse
    (design out) -> True, judged and not -> False, not judgeable (no fill, suspect, outside its minute, ORB breakout design,
    no band verdict) -> None."""
    if not isinstance(x, str):
        return None
    q = x.split('|')
    if len(q) < 10 or q[2] != 'o' or (len(q) > 10 and q[10] == '1') or (len(q) > 11 and q[11] == '1') or q[9] not in ('0', '1'):
        return None
    if q[9] == '1':
        return False
    slp, unx, edge = _fin(q[5]) if q[5] != '' else None, _fin(q[6]) if q[6] != '' else None, _fin(q[3]) if q[3] != '' else None
    g = (slp + (unx or 0.0)) if slp is not None else edge
    if g is None:
        return None
    return g < -FILL_HATCH_WORSE_PS - 1e-9


def fill_hatch(t):
    """The page's qbFillHatch (calendar + chart): True when the row hatches its day for a fill. The box's fill_parity_hatch wins;
    else a packed fp side more than 25c worse, or the kept outside-the-bar's-range rule; a row with neither keeps the old flat
    parity flag (an NT-mirrored row its NinjaTrader parity_ok)."""
    if str(t.get('signal_source') or '').lower() == 'ninjatrader':
        return t.get('parity_ok') is False
    ot = t.get('fill_parity_off_tape') is True or str(t.get('fill_parity_off_tape')).lower() == 'true'
    top = t.get('fill_parity_ok') in (True, False)
    omr = top and not ot and bool(t.get('fill_parity_outside_minute_range')) and t.get('fill_parity_side') != 'better'
    if t.get('fill_parity_hatch') in (True, False):
        return bool(t['fill_parity_hatch']) or omr
    fp = t.get('fp')
    if fp:
        has, band = top, False
        for x in (fp.get('en'), fp.get('ex')):
            if not isinstance(x, str) or len(x.split('|')) < 10:
                continue
            has = True
            q = x.split('|')
            if q[10] == '1':
                v3 = 0.0 if q[3] == '' else _fin(q[3])
                if not top and not ot and not (v3 is not None and v3 >= 0):
                    omr = True
                continue
            if _fill_side_hatch(x) is True:
                band = True
        if has:
            return band or omr
    elif ot:
        return False
    if top:
        return omr
    return t.get('broker_parity_ok') is False


def expected_caveats(trades, feed_days, cutoff=None):
    """{day: {reasons}} -- the days the calendar hatches: an exit priced from the 1-minute tape (no book pnl, a re-priced one),
    a failed parity check (the NinjaTrader one for a mirrored row, else engine against broker), a book-only trade, or a feed
    flagged invalid (that one needs no trade on the day)."""
    out = {}
    for t in _range_rows(trades, cutoff):
        d = _close_day(t)
        if not d:
            continue
        if _fin(t.get('pnl')) is None and _fin(t.get('real_pnl')) is not None:
            out.setdefault(d, set()).add('tape')
        nt = str(t.get('signal_source') or '').lower() == 'ninjatrader'
        if fill_hatch(t):
            out.setdefault(d, set()).add('parity')
        if t.get('book_only'):
            out.setdefault(d, set()).add('book')
    for f in feed_days or []:
        d = f.get('date')
        if d and f.get('valid') is False and (not cutoff or d >= cutoff):
            out.setdefault(d, set()).add('feed')
    return out


def _caveat_fixes():
    """docs/caveat_fixes.json's fixes (the page reads the same file over the probe's own server)."""
    try:
        with open(os.path.join(ROOT, 'docs', 'caveat_fixes.json'), encoding='utf-8') as fh:
            return (json.load(fh) or {}).get('fixes') or []
    except (OSError, ValueError):
        return []


def caveat_fixed(cal, kind, day, fixes=None):
    """True when docs/caveat_fixes.json marks cause `kind` on `day` of calendar `cal` fixed (the page's ledgerCavFix)."""
    for f in (_caveat_fixes() if fixes is None else fixes):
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


def expected_fixed_days(trades, feed_days, cutoff=None):
    """The caveat days of expected_caveats() whose EVERY cause is fixed in docs/caveat_fixes.json (drawn blue). A failed fill /
    parity check is never fixed by the registry (no entry names fill_band / fill_outside_minute / parity_old)."""
    kinds = {}
    for t in _range_rows(trades, cutoff):
        d = _close_day(t)
        if not d:
            continue
        if _fin(t.get('pnl')) is None and _fin(t.get('real_pnl')) is not None:
            kinds.setdefault(d, set()).add('tape_reprice')
        nt = str(t.get('signal_source') or '').lower() == 'ninjatrader'
        if fill_hatch(t):
            kinds.setdefault(d, set()).add('parity')
        if t.get('book_only'):
            k = t.get('book_only_kind') or ''
            kinds.setdefault(d, set()).add('book_only_' + k if k in ('broker', 'infra') else 'book_only')
    for f in feed_days or []:
        d = f.get('date')
        if d and f.get('valid') is False and (not cutoff or d >= cutoff):
            kinds.setdefault(d, set()).add('feed_invalid')
    fixes = _caveat_fixes()
    return set(d for d, ks in kinds.items() if ks and all(caveat_fixed('qb', k, d, fixes) for k in ks))


def cal_month_figs(days, month):
    """(money, trades, wins, losses) of one month of expected_cal()."""
    v = n = w = l = 0
    for d, c in days.items():
        if d.startswith(month):
            v += c['v']
            n += c['n']
            w += c['w']
            l += c['l']
    return v, n, w, l


def cal_sum_text(v, n, w, l):
    """The summary beside the month title: '-$53.65 · 3 trades · 0% won' (no win rate without a win or a loss)."""
    if not n:
        return 'No trades'   # LEDGER UI r2 (item 17): one empty-state string everywhere
    s = '%s · %d trade%s' % (signed(round(v, 2)), n, '' if n == 1 else 's')
    if w + l:
        s += ' · %d%% won' % _js_round(w / (w + l) * 100)
    return s


def cal_weeks(days, month):
    """One entry per Sunday-first week of the month: {'v', 'n'} for a week with trades, None for an empty week. A week that runs over the month's
    line counts all its days (owner 12-01, change log 93.57): the WEEK figure is the whole week's."""
    import calendar
    import datetime
    y, m = int(month[:4]), int(month[5:7])
    d1 = datetime.date(y, m, 1)
    start = d1 - datetime.timedelta(days=(d1.weekday() + 1) % 7)      # the Sunday the grid starts on
    nweeks = ((d1 - start).days + calendar.monthrange(y, m)[1] + 6) // 7
    weeks = [None] * nweeks
    for d, c in days.items():
        i = (datetime.date(int(d[:4]), int(d[5:7]), int(d[8:10])) - start).days // 7
        if 0 <= i < nweeks:
            w = weeks[i] or {'v': 0.0, 'n': 0}
            w['v'] += c['v']
            w['n'] += c['n']
            weeks[i] = w
    return weeks


def short_signed(v):
    """index.html ledgerShortMoney with its sign (board 145-D): elMoney signed, compact from $10,000; no sign on zero."""
    return el_money(v, signed=True, compact_from=10000)


def _row_figs(vals):
    """One list row's figures from its trades' P&L of record: the signed total ('—' with no trade), 'N trades · X% won'
    (a $0 trade is neither a win nor a loss), the total and the trade count."""
    n = len(vals)
    net = round(sum(vals), 2)
    w = sum(1 for v in vals if v > 0)
    l = sum(1 for v in vals if v < 0)
    v2 = '%d trade%s' % (n, '' if n == 1 else 's') + ((' · %d%% won' % _js_round(w / (w + l) * 100)) if (w + l) else '')
    return {'value': signed(net) if n else '—', 'value2': v2, 'net': net, 'n': n}


def _open_pnl_by_leg(doc):
    """{leg key: open P&L} from the doc's POSITIONS - LIVE block (the figure the page's row reads: the first live leg of that key)."""
    out = {}
    for l in ((doc or {}).get('positions_live') or {}).get('legs') or []:
        try:
            k = l.get('leg')
            if k and k not in out and l.get('open_pnl') is not None:
                out[k] = float(l['open_pnl'])
        except (TypeError, ValueError, AttributeError):
            pass
    return out


def _fam_name(fam):
    """The row name of a family: ORB #314, ENGU-Q #335, NOISE #382, DIP #424."""
    return dict(LEG_KEYS).get(fam) or ('DIP #424' if fam == 'DIP' else fam)


def _open_by_family(doc):
    """{family: (open P&L, lots)} from the doc's POSITIONS - LIVE legs when the page reads them as the open figure (every open position
    is a priced live leg: index.html qbOpenLive), else None (the page falls back to the book's positions; not judged here)."""
    legs = ((doc or {}).get('positions_live') or {}).get('legs') or []
    if len(legs) != len((doc or {}).get('positions') or {}):
        return None
    out = {}
    for l in legs:
        try:
            k = str(l.get('leg') or '')
            v = float(l['open_pnl'])
        except (TypeError, ValueError, KeyError):
            return None
        fam = 'DIP' if k.startswith('DIP') else k
        o = out.get(fam, (0.0, 0))
        out[fam] = (round(o[0] + v, 2), o[1] + 1)
    return out


def expected_open_total(doc):
    """The open P&L the counted rows carry (owner 2026-10-18: a row's big number is CUMULATIVE = closed in the range + open now):
    the three legs' live open P&L plus every DIP lot's, the same POSITIONS - LIVE figures the page sums."""
    keys = set(k for k, _ in LEG_KEYS)
    return round(sum(v for k, v in _open_pnl_by_leg(doc).items() if k in keys or str(k).startswith('DIP')), 2)


def expected_leg_figs(trades, cutoff=None, doc=None):
    """{row name: {'value', 'value2', 'net', 'n'}} -- each leg's range: its P&L of record PLUS its open position's P&L (signed; owner
    2026-10-18, the row's big number is cumulative), its closed trades and win rate. With no doc the open part is zero."""
    # LEDGER UI r2 step 7: the row's number is the CLOSED P&L in the range again; the open part reads under it ('unrealized', then 'equity')
    rows = _range_rows(trades, cutoff)
    out = {}
    for key, nm in LEG_KEYS:
        out[nm] = _row_figs([qe_pnl_of(t) for t in rows if t.get('leg') == key and (key != 'NOISE' or expected_leg_name(t) == nm)])   # board 456: each run its own row
    return out


def expected_old_runs(trades, cutoff=None):
    """[(name, value)]: the rows of the runs a live line traded before its present one (NOISE #304), each with its own trades in the range."""
    by = {}
    for t in _range_rows(trades, cutoff):
        if t.get('leg') == 'NOISE' and expected_leg_name(t) != dict(LEG_KEYS)['NOISE']:
            by.setdefault(expected_leg_name(t), []).append(qe_pnl_of(t))
    return [(k, _row_figs(v)['value']) for k, v in sorted(by.items())]


def expected_other_figs(trades, cutoff=None):
    """The 'Other legs' row: the range's trades of a strategy the board has no row for (not ORB, ENGU-Q or NOISE), else None."""
    keys = set(k for k, _ in LEG_KEYS)
    f = _row_figs([qe_pnl_of(t) for t in _range_rows(trades, cutoff) if t.get('leg') not in keys])
    return f if f['n'] else None


def expected_shadow_rows(doc, cutoff=None, retired=True):
    """The Shadow - not counted fold's rows, in order (never counted): one per leg the box's shadow_trades block lists (ENGU-Q #335
    first, then the box's order), then the older path's trades_all rows flagged shadow, one per family + run (sorted), a trade id the
    block carries left out. Each: name, value (the range's would-be P&L, '—' with nothing closed in it), value2 (trades, win rate),
    open (the open line, or None), seed (a seeded trade among them), live (the hover's sentence on the live order for the same signal,
    or None), block (a row from the block). `retired`: ENGU-Q is retired (the page's default - a no-order tracker since 2026-10-09);
    while it holds a position, or with no leg retired (a case that empties window.__qbRetiredLegs), its live order sits in its BOOK row."""
    trades = doc.get('trades_all') or []
    b = doc.get('shadow_trades') if isinstance(doc.get('shadow_trades'), dict) else {}
    base, bt = _shadow_block_trades(doc)
    ids = set(t['trade_id'] for t in bt if t['trade_id'])
    order, by = [], {}

    def get(nm, lk):
        if nm not in by:
            by[nm] = {'name': nm, 'lk': lk, 'vals': [], 'open': [], 'seed': False, 'mine': []}
            order.append(nm)
        return by[nm]
    legs = []
    for k in list(b.get('legs') or []) + [t['leg'] for t in bt]:
        k = str(k or '')
        if k and k not in legs:
            legs.append(k)
    # by family (index.html qbShRank): ENGU-Q, NOISE, DIP, any other leg; the box's order inside a family (a stable sort)
    legs.sort(key=lambda k: 0 if re.match(r'^ENGUQ', k, re.I) else 1 if re.match(r'^NOISE', k, re.I) else 2 if re.match(r'^DIP', k, re.I) else 3)
    for k in legs:
        get(shadow_leg_name(k), k)
    for t in bt:
        if t['open']:
            g = get(shadow_leg_name(t['leg']), t['leg'])
            g['open'].append(t)
            g['seed'] = g['seed'] or t['seeded']
        elif t['pnl'] is not None and t['exit_day'] and (not cutoff or t['exit_day'] >= cutoff):
            g = get(shadow_leg_name(t['leg']), t['leg'])
            g['vals'].append(t['pnl'])
            g['seed'] = g['seed'] or t['seeded']
    old = [t for t in trades if _is_shadow(t) and not (cutoff and (_close_day(t) or '') < cutoff)
           and str(t.get('trade_id') or '') not in ids]
    for nm in sorted(set(expected_leg_name(t) for t in old)):
        get(nm, None)
    for t in old:
        get(expected_leg_name(t), None)['vals'].append(qe_pnl_of(t))
    # the hover's live-order sentence: the newest live (counted) trade sharing a trade id with one of the leg's block trades
    live_by_id = {}
    for t in trades:
        if not _is_shadow(t) and t.get('trade_id'):
            live_by_id[str(t['trade_id'])] = t
    ret = bool(retired) and RETIRED_KEY not in _positions(doc)
    out = []
    for nm in order:
        g = by[nm]
        f = _row_figs(g['vals'])
        lv = None
        if g['lk']:
            for t in bt:
                x = live_by_id.get(t['trade_id']) if (t['leg'] == g['lk'] and t['trade_id']) else None
                if x is not None and (lv is None or str(x.get('exit_ts') or '') > str(lv.get('exit_ts') or '')):
                    lv = x
        live = None
        if lv is not None:
            rec, bk, xt = qe_pnl_of(lv), _fin(lv.get('pnl')), str(lv.get('exit_ts') or '')
            k = lv.get('leg')
            grp = ('Retired' if ret else 'BOOK') if k == RETIRED_KEY else ('BOOK' if k in FAMILY else 'Other legs')
            live = ('The live Webull order for this signal was %s %s for %s%s, in the %s %s row. This row is the strategy\u2019s own hold.'
                    % ('flattened' if re.match(r'^EOD', str(lv.get('exit_reason') or ''), re.I) else 'closed',
                       xt[5:16] if xt else '(time not known)', signed(rec),
                       (' (book price %s)' % signed(bk)) if (bk is not None and abs(bk - rec) >= 0.005) else '',
                       grp, expected_leg_name(lv)))
        out.append({'name': nm, 'value': f['value'], 'value2': f['value2'], 'open': _shadow_open_line(g['open']) if g['open'] else None,
                    'seed': g['seed'], 'live': live, 'block': g['lk'] is not None, 'note': SHADOW_LEG_NOTES.get(g['lk'] or '')})
    # owner 11-18: DIP #424 is RETIRED (since 11-16) - the page never shows its shadow variants as live, so they leave the fold
    return [x for x in out if not str(x['name']).startswith('DIP #')]


def _lead_money(t):
    """The dollar figure a text starts with ('$234.07', '-$28.48'), or None."""
    m = re.match(r'^\s*([+-]?)\$([\d,]+(?:\.\d+)?)', t or '')
    return (-1 if m.group(1) == '-' else 1) * float(m.group(2).replace(',', '')) if m else None


def _one_list_order(rows):
    """The one strategy list's order (owner 11-30): A-Z by family and run (the set aside), the better P&L first inside a run, then the full name."""
    def pnl(e):
        v = _money_val(e['value']) if re.search(r'\d', e['value'] or '') else None
        return -v if v is not None else float('inf')
    return sorted(rows, key=lambda e: (_plain(e['name']), pnl(e), e['name']))


def _positions(doc):
    """{leg: (Long or Short, shares, entry price)} of the doc's open positions (the status doc's own positions map)."""
    out = {}
    for k, v in (doc.get('positions') or {}).items():
        try:
            out[k] = ('Long' if v.get('side') == 'long' else 'Short', int(float(v.get('shares'))), float(v.get('entry_px')))
        except (TypeError, ValueError, AttributeError):
            pass
    return out


def _cal_open_want(vp, cal_open):
    """open on a laptop, closed on a phone until a viewer chooses; a stored choice wins."""
    if cal_open in ('0', '1'):
        return cal_open == '1'
    return vp == 'laptop'


def _judge_cal(tag, c, vp, theme, doc, cutoff, want_month, open_want, today, fails):
    """The shared calendar under Activity: fold and summary, the month, every day cell, the caveat hatching, the week cells and
    the arrows -- all against the fixture's own trades at the P&L of record on their close day."""
    c = c or {}
    bare = bool(c.get('bare'))   # 1100 px and wider: always open, no fold row (board 406, the same as REAL)
    if bare:
        open_want = True
        if c.get('fold') is not None:
            fails.append('%s: the calendar has a fold row at a laptop width, want it always open without one' % tag)
    if (c.get('panel') if bare else c.get('fold')) is None:
        fails.append('%s: no shared calendar (%s) under Activity' % (tag, '#qb-cal' if bare else '[data-lgcalfold="qb"]'))
        return
    if c.get('oldDays') or c.get('oldNav'):
        fails.append('%s: the old month grid is still drawn beside the shared calendar' % tag)
    trades = doc.get('trades_all') or []
    days = expected_cal(trades, cutoff)
    months = sorted(set(d[:7] for d in days))
    mo = want_month if want_month in months else (months[-1] if months else today[:7])
    y, m = int(mo[:4]), int(mo[5:7])
    tot, n, w_, l_ = cal_month_figs(days, mo)
    if (not bare and (c.get('fold') == 'true') != open_want) or (c.get('panel') == 'shown') != open_want:
        fails.append('%s: the calendar fold reads aria-expanded %r with its panel %s, want %s (open on a laptop, closed on a phone '
                     'until chosen)' % (tag, c.get('fold'), c.get('panel'), 'open' if open_want else 'closed'))
    ft = c.get('foldText') or ''
    if bare:
        pass
    elif open_want:   # LEDGER UI r2 step 1 (item 16): open, the header is the one word - the panel's own title names the month
        if ft.replace('▾', '').strip() != 'Calendar':
            fails.append("%s: the open calendar fold reads %r, want just 'Calendar' (the panel names the month)" % (tag, ft))
    elif '%s %d' % (MONTHS[m - 1], y) not in ft or (n and signed(round(tot, 2)) not in ft):
        fails.append("%s: the closed calendar fold reads %r, want the month %s %d and its total %s"
                     % (tag, ft, MONTHS[m - 1], y, signed(round(tot, 2)) if n else '(no trades)'))
    if not open_want:
        return
    if c.get('month') != mo or c.get('title') != '%s %d' % (MONTHS[m - 1], y):
        fails.append('%s: the calendar shows %r (%r), want %s' % (tag, c.get('month'), c.get('title'), mo))
        return
    want_sum = cal_sum_text(tot, n, w_, l_)
    if c.get('sum') != want_sum:
        fails.append('%s: the calendar month total reads %r, the fixture says %r (the sum of that month\'s trades at the P&L '
                     'of record)' % (tag, c.get('sum'), want_sum))
    nav = dict((k, dis) for k, dis in (c.get('nav') or []))
    want_nav = {'-1': (not months) or mo == months[0], '1': (not months) or mo == months[-1]}
    if nav != want_nav:
        fails.append('%s: the month arrows read disabled %r (earlier / later), want %r (disabled at the first and last month '
                     'with trades)' % (tag, nav, want_nav))
    got = dict((x['ds'], x) for x in (c.get('days') or []) if x.get('traded'))
    exp = dict((d, v) for d, v in days.items() if d.startswith(mo))
    if sorted(got) != sorted(exp):
        fails.append('%s: the calendar draws trades on %s, the fixture has them on %s'
                     % (tag, sorted(d[8:] for d in got), sorted(d[8:] for d in exp)))
    page_sum = 0.0
    for d, v in exp.items():
        x = got.get(d)
        if not x:
            continue
        if x.get('m') != short_signed(v['v']) or x.get('n') != '%d tr' % v['n']:
            fails.append('%s: calendar day %s reads %r / %r, the fixture says %s / %d tr'
                         % (tag, d, x.get('m'), x.get('n'), short_signed(v['v']), v['n']))
        tm = re.search(r': ([+-]\$[\d,]+\.\d\d),', x.get('title') or '')
        if not tm or tm.group(1) != signed(round(v['v'], 2)):
            fails.append('%s: calendar day %s says %r, the fixture says %s'
                         % (tag, d, x.get('title'), signed(round(v['v'], 2))))
        else:
            page_sum += _money_val(tm.group(1))
        if (x.get('up'), x.get('down')) != (v['v'] >= 0, v['v'] < 0):
            fails.append('%s: calendar day %s is drawn %s' % (tag, d, 'up' if x.get('up') else 'down' if x.get('down') else 'flat'))
    if exp and abs(page_sum - round(tot, 2)) > 0.011:
        fails.append("%s: the day cells print %s, the month total says %s" % (tag, signed(round(page_sum, 2)), signed(round(tot, 2))))
    cav = expected_caveats(trades, doc.get('feed_days'), cutoff)
    want_cav = sorted(int(d[8:10]) for d in cav if d.startswith(mo))
    got_cav = sorted(x['d'] for x in c.get('days') or [] if x.get('cav'))
    if got_cav != want_cav:
        fails.append('%s: the hatched caveat days are %s, the fixture says %s (tape-priced exit, failed parity, book only, '
                     'feed invalid)' % (tag, got_cav, want_cav))
    # owner 11-21: a caveat day whose every cause is fixed (docs/caveat_fixes.json) hatches BLUE with a hollow dot; the rest stay amber
    want_fix = sorted(int(d[8:10]) for d in expected_fixed_days(trades, doc.get('feed_days'), cutoff) if d.startswith(mo))
    got_fix = sorted(x['d'] for x in c.get('days') or [] if x.get('cav') and x.get('fix'))
    if got_fix != want_fix:
        fails.append('%s: the BLUE (cause fixed) caveat days are %s, docs/caveat_fixes.json says %s' % (tag, got_fix, want_fix))
    unhatched = [x['d'] for x in c.get('days') or [] if x.get('cav') and not x.get('fix') and not x.get('dot')]
    if unhatched:
        fails.append('%s: caveat days %s do not show the amber dot' % (tag, unhatched))
    unblue = [x['d'] for x in c.get('days') or [] if x.get('cav') and x.get('fix') and not x.get('fixDot')]
    if unblue:
        fails.append('%s: fixed caveat days %s do not show the blue ring' % (tag, unblue))
    ew, gw = cal_weeks(days, mo), c.get('weeks') or []
    if len(gw) != len(ew):
        fails.append('%s: the calendar has %d week cells, want %d' % (tag, len(gw), len(ew)))
    else:
        for i, (e, g) in enumerate(zip(ew, gw)):
            if e is None:
                if g.get('title') or g.get('m'):
                    fails.append('%s: calendar week %d has no trades but reads %r (an empty week is empty, never $0)'
                                 % (tag, i + 1, g.get('m')))
            else:
                want_t = 'week: %s, %d trade%s' % (signed(round(e['v'], 2)), e['n'], '' if e['n'] == 1 else 's')
                if g.get('title') != want_t or g.get('m') != short_signed(e['v']) or g.get('n') != '%d tr' % e['n']:
                    fails.append('%s: calendar week %d reads %r / %r, the fixture says %r' % (tag, i + 1, g.get('title'), g.get('m'), want_t))
    if theme == 'mono':
        bad = [x['mColor'] for x in c.get('days') or [] if x.get('mColor') and not _grey(x['mColor'])] \
            + [s for s in c.get('sumColors') or [] if not _grey(s)]
        if bad:
            fails.append('%s: the calendar draws colour under MONO (MONO has no hue): %s' % (tag, bad[:3]))
    if c.get('gridW') and c.get('box') and c['gridW'] > c['box']['w'] + 1:
        fails.append('%s: the calendar grid (%s px) is wider than its panel (%s px)' % (tag, c['gridW'], c['box']['w']))


def _hero_qual_problems(tag, r, doc, fails):
    """ONE HONEST NUMBER (owner 10-31, reworded 14:35): the big number is the net equity change with a small 'net' beside it; the line
    under it reads 'cash +$X · open -$Y (DIP #424 · 4 lots)' - the open part only while lots are held, its figure the live legs' open P&L
    summed (the same figure the strategy rows carry); the solid chart line is ACCOUNT EQUITY and ends at the big number (owner 15:00); the
    hero never names a held lot (that line is the strategy row's); the broker line sits behind a details fold; the chart's total line is
    drawn in the page's text colour (the one solid line; the strategies are the broken ones)."""
    # LEDGER redesign step 9 (owner 2026-11-01): the one big-number rule names this quantity NET EQUITY on all three boards
    # LEDGER UI r2 (item 1): the words beside the number are gone (the label names it); the qualifier node stays, empty
    if r.get('heroQual') is None or r.get('heroQual') != '':
        fails.append("%s: the big number's qualifier reads %r, want an empty qualifier node (LEDGER UI r2 item 1)" % (tag, r.get('heroQual')))
    rng = r.get('heroRange') or ''
    # owner 10-31 15:30 -> LEDGER UI r2 (item 5): 'realized +$X' alone; 'closed trades' and the stretch are the figure's title
    # owner 11-21 ('wheres % change'): the realized figure may carry its % of the account right after it, '(+0.012%)'
    # owner 11-21 (ONE HERO GRID): the realized row carries the same arrow as every other hero row, 'realized ARROW +$X (+x%)'
    if r.get('heroRange') is not None and not re.match(r'^realized [▲▼] [+-]\$[\d,]+\.\d\d( \((?:[+-]\d+\.\d{2,3}|0\.00)%\))?$', rng):
        fails.append("%s: the realized line reads %r, want 'realized +$X' alone (LEDGER UI r2 item 5)" % (tag, rng))
    # owner 11-21 (ONE HERO GRID): the $ cells share one left edge, the % cells another (within 2 px), the grid flush with the big number
    hc = r.get('heroCols')
    if hc is None:
        fails.append('%s: no hero grid (.lg-hero-grid) under the big number' % tag)
    else:
        for col, what in (('v', '$'), ('p', '%'), ('l', 'label')):
            xs = hc.get(col) or []
            if xs and max(xs) - min(xs) > 2:
                fails.append('%s: the hero %s cells do not share a left edge (x = %s)' % (tag, what, xs))
        if hc.get('l') and hc.get('big') is not None and abs(min(hc['l']) - hc['big']) > 2:
            fails.append('%s: the hero grid starts at x %s, the big number at x %s (want flush)' % (tag, min(hc['l']), hc['big']))
    # owner 10-31 (live page): the open line sits DIRECTLY under the big number, the cash line under it
    und = r.get('heroUnder')
    if und is None:
        fails.append('%s: no line directly under the big number (#qb-hero-under: the open position, or flat)' % tag)
    else:
        if r.get('heroUnderNext') != 'qb-hero-range' or r.get('heroUnderPrev') not in ('qb-hero-value', 'qb-hero-today', None):   # owner 11-21: today, open, realized = rows of the hero grid   # CALM-DOWN item 1 (owner 11-18): open line = first tile under the big number
            fails.append('%s: the open line is not directly under the big number with the cash line under it (before it: %r, after it: %r)'
                         % (tag, r.get('heroUnderPrev'), r.get('heroUnderNext')))
        if not (und.startswith('unrealized ') or und == ''):
            fails.append("%s: the line under the big number reads %r, want 'unrealized -$X · <who> · N lots' or nothing (no 'flat' word)" % (tag, und))
    if r.get('lineEnd') is not None and r.get('heroBig') and r.get('heroBig') != money(float(r['lineEnd'])):
        fails.append("%s: the solid line ends at %s while the big number reads %r (account equity must end at the big number)"
                     % (tag, money(float(r['lineEnd'])), r.get('heroBig')))
    opn = _open_by_family(doc)
    if opn is not None:
        if opn:
            want_open = signed(round(sum(v[0] for v in opn.values()), 2))
            if r.get('heroOpen') != want_open:
                fails.append("%s: the hero's open figure reads %r, want %s (the live legs' open P&L summed)" % (tag, r.get('heroOpen'), want_open))
            # owner 11-25: the hero keeps the unrealized TOTAL and nothing else - the list of legs under it
            #   ('ORB #314.22 raw . 1 lot, NOISE ...') was three wrapped lines saying what the OPEN rows under
            #   the chart already say, one row a position, and those rows are checked below.
            for fam, (v, n) in opn.items():
                who = '%s · %d lot%s' % (_fam_name(fam), n, '' if n == 1 else 's')
                if who in (r.get('heroUnder') or ''):
                    fails.append("%s: the open line under the big number %r still lists the legs (%r) - the OPEN rows name them"
                                 % (tag, r.get('heroUnder'), who))
        elif r.get('heroOpen') is not None:
            fails.append("%s: the hero shows an open figure %r while nothing is held" % (tag, r.get('heroOpen')))
        elif r.get('heroUnder'):
            fails.append("%s: nothing is held, but the line under the big number reads %r, want nothing there (no 'flat' word; owner 10-31 15:30)" % (tag, r.get('heroUnder')))
    # owner 10-31 15:30: the open positions are an OPEN group at the top of the trade list (one row a position), none when nothing is held
    pos = _positions(doc) if doc else {}
    osec = r.get('openSec')
    if 'openSec' in r:
        if pos and not osec:
            fails.append('%s: %d position(s) are open but the trade list has no OPEN group at its top ([data-qbopensec])' % (tag, len(pos)))
        elif pos:
            if osec.get('n') != len(pos) or osec.get('rows') != len(pos) or sorted(osec.get('legs') or []) != sorted(pos.keys()):
                fails.append('%s: the OPEN group lists %r (%s rows), the doc holds %r' % (tag, osec.get('legs'), osec.get('rows'), sorted(pos.keys())))
            if not osec.get('afterBar'):
                fails.append('%s: the OPEN group is not directly under the trade list toolbar (before the closed trades)' % tag)
            if osec.get('lbl') != 'OPEN':
                fails.append("%s: the open group's label reads %r, want 'OPEN'" % (tag, osec.get('lbl')))
        elif osec:
            fails.append('%s: nothing is held, but the trade list draws an OPEN group (%r)' % (tag, osec))
    if r.get('heroHeldNote'):
        fails.append('%s: the hero names a lot held overnight; that line belongs in the strategy row (owner 10-31)' % tag)
    # board 152 REDO (owner 11-22, ledgerfix5 A): the total LINE is white again (the page's text colour); the AREA between it and $0 is the
    # green-above / red-below wash, fading to nothing at the axis, split exactly at $0 (one gradient, a hard stop at the zero offset)
    if r.get('totalStroke') is not None and 'var(--text)' not in str(r.get('totalStroke')):
        fails.append("%s: the chart's total line is drawn in %r, want the page's text colour var(--text) (white), the colour lives in the area under it" % (tag, r.get('totalStroke')))
    if r.get('totalStroke') is not None:
        zf = r.get('zeroFill') or {}
        st = zf.get('stops') or []
        if not re.match(r'^url\(#lgZero_', str(zf.get('fill') or '')) or len(st) != 4:
            fails.append("%s: no zero-split wash under the total line (polygon[data-lgzerofill] with a 4-stop lgZero_ gradient), got %r" % (tag, zf))
        elif not ('--green' in st[0][1] and '--green' in st[1][1] and '--red' in st[2][1] and '--red' in st[3][1] and st[1][0] == st[2][0]
                  and float(st[1][2]) == 0 and float(st[2][2]) == 0 and float(st[0][2]) > 0 and float(st[3][2]) > 0):
            fails.append("%s: the wash gradient is not green above fading to 0 at $0 then red below (hard stop at the zero offset): %r" % (tag, st))


TODAY_SUFFIX_RE = re.compile(r' · (today|\w{3} \d{2}-\d{2}) (-?\$[\d,]+\.\d\d)$')


def _today_figure(doc, keys):
    """The box's own today figure for these exec legs (today.legs_record, summed), None when the doc has none."""
    lr = ((doc or {}).get('today') or {}).get('legs_record')
    if not isinstance(lr, dict):
        return None
    tot, n = 0.0, 0
    for k, v in lr.items():
        if k in keys or any(k.startswith(x + '_') for x in keys):
            try:
                tot += float(v.get('pnl') or 0)
                n += int(float(v.get('n') or 0))
            except (TypeError, ValueError, AttributeError):
                pass
    return (round(tot, 2), n) if n else None


def _v2_ok(got, base, doc=None, keys=()):
    """A row's figures line: 'N trades · X% won', and, when the leg closed trades on the box's day, ' · today ±$X' (the box's day word
    on another day). With a doc the figure must be the box's own (today.legs_record)."""
    got = got or ''
    if got == base:
        return True
    m = TODAY_SUFFIX_RE.search(got)
    if not m or got[:m.start()] != base:
        return False
    tf = _today_figure(doc, keys) if doc else None
    return tf is None or m.group(2) == signed(tf[0])


def _today_first(want):
    """owner 11-21 (ONE HERO GRID): the label leads the row - an expectation written '<ARROW> -$2.60 today' reads 'today <ARROW> -$2.60'."""
    if isinstance(want, str) and want.endswith(' today'):
        return 'today ' + want[:-len(' today')]
    return want


def _nopct(got):
    """owner 11-21 ('wheres % change'): the hero's today line carries its % of the account, '▲ +$8.96 (+0.001%) today'; a check pinned on
    the dollar wording reads it without that '(...%)'."""
    return re.sub(r' \((?:[+-]\d+\.\d{2,3}|0\.00)%\)', '', got) if isinstance(got, str) else got


def _v2_base(got):
    """The figures line without its today suffix."""
    return TODAY_SUFFIX_RE.sub('', got or '')


def _retired_head(n_ret, fold_open, fig):
    """v100.36 (owner 12-29): the closed fold's line says how many retired strategies are on and what they add to the total in the range,
    'retired (1) · 1 on · +$43.38' (no amount without a trade); open, its rows say it and the line is 'retired (1)'. fig: the retired leg's
    own figure (_row_figs). No probe case switches a strategy off, so every retired one is on."""
    h = 'retired (%d)' % n_ret
    if fold_open or not n_ret:
        return h
    return h + ' · %d on' % n_ret + (' · ' + fig['value'] if fig.get('n') else '')


def _head_words(head):
    return re.sub(r'\s+', ' ', (head or '').replace('▾', '').replace('?', '').replace('\xa0', ' ')).strip()


def _judge_list(tag, lg, vp, theme, doc, cutoff, range_key, retired_open, shadow_open, fails, distance=True, retired=True):
    """The strategy list on the shared list: its groups in order, the BOOK rows named with run numbers and carrying the
    range's P&L of record, trades and win rate, the Retired and Shadow folds closed (their rows outside the account number),
    no switch, and where it sits: above the trade list on a phone (step 11), from 1100 px the frame's right-hand panel beside the top block (step 12).
    `retired`: ENGU-Q is retired (the page's default - a no-order tracker since 2026-10-09): the Retired group is drawn while it holds
    no position. False: a case that empties the page's retired list (window.__qbRetiredLegs = []) - ENGU-Q a BOOK row, no Retired group."""
    if not lg:
        fails.append('%s: no strategy list on the shared list ([data-lglist="qb"] in the side column)' % tag)
        return
    trades = doc.get('trades_all') or []
    groups = lg.get('groups') or []
    keys = [g['key'] for g in groups]
    pos = _positions(doc)
    # ENGU-Q is retired (a no-order tracker since 2026-10-09) unless the case empties the retired list, and a retired leg that holds
    # a position is a BOOK leg again (owner decision 9)
    ret = bool(retired) and RETIRED_KEY not in pos
    # v91.89 (owner 11-22): LIVE, then SHADOW (a plain label group, only while the box lists a shadow leg), then the 'retired (n)' fold
    _sh_want = expected_shadow_rows(doc, cutoff, retired=retired)
    _sh_err = bool((doc.get('shadow_trades') or {}).get('error'))
    # owner 11-30 (change log 93.30 / 93.31): ONE flat list - no LIVE / SHADOW headers. As drawn: the list, then the retired fold; the reader hands the shadow rows
    # apart by their tag, so the live rows below are the ones marked 'live'
    raw = lg.get('rawGroups') or []
    if [g['key'] for g in raw] != ['book'] + (['retired'] if ret else []) or (raw and raw[0].get('head')):
        fails.append('%s: the strategy list is drawn as %r, want one list without a header, then the retired fold only' % (tag, [(g['key'], g.get('head')) for g in raw]))
    if not lg.get('chipline'):
        fails.append('%s: the book chips are not on one line above the rows ([data-bkash="qb"].bka-chipline)' % tag)
    want_keys = ['book'] + (['shadow'] if _sh_want else []) + (['retired'] if ret else [])
    if keys != want_keys:
        fails.append('%s: the strategy list groups are %r, want %r (LIVE, then SHADOW while the box lists a shadow leg, then the retired fold - '
                     'the retired leg in it only while it is retired and holds no position - ENGU-Q #335, a tracker since 2026-10-09)' % (tag, keys, want_keys))
        return
    by = dict((g['key'], g) for g in groups)
    # owner 12-28 (board 406): one total, in the headline - the list header is the word and the SYNC TABS switch
    if lg.get('title') != 'Strategies' or lg.get('count') is not None or not lg.get('sync'):
        fails.append('%s: the list header reads %r / %r (SYNC TABS switch %r), want Strategies, no total and the switch'
                     % (tag, lg.get('title'), lg.get('count'), lg.get('sync')))
    # owner 12-28 (board 406): of two rows with the same name the calculated one ends in 'calc', never the one with the real trades
    lab = [(g['key'], x.get('name'), x.get('label'), bool(x.get('calc'))) for g in groups for x in g.get('rows') or []]
    wrong = [q[2] for q in lab if q[3] and q[0] != 'shadow']
    if wrong:
        fails.append("%s: row(s) %r with real trades are named 'calc'" % (tag, wrong))
    bare_names = [(q[1], q[2]) for q in lab if q[0] == 'shadow' and not q[3]]
    same = [q[2] for q in lab if q[0] != 'shadow' and (q[1], q[2]) in bare_names]
    if same:
        fails.append("%s: a calculated row reads the same as the row with the real trades, want 'calc' behind it: %r" % (tag, same))
    if not lg.get('sw'):
        fails.append('%s: the list draws no strategy switches (owner 11-18: every strategy has an on / off switch)' % tag)
    figs = expected_leg_figs(trades, cutoff, doc)
    other = expected_other_figs(trades, cutoff)
    want_names = sorted(BOOK_NAMES_RETIRED if ret else BOOK_NAMES) + ([OTHER_NAME] if other else [])   # A-Z by family and run (owner 11-30)
    if other:
        figs[OTHER_NAME] = other
    bk = by['book']
    # BOOK SIDEBAR (board 113): the active book's head over the BOOK rows, and each live leg's 'size · $/yr' line from the book table
    bh = lg.get('bk')
    if not bh:
        fails.append('%s: the BOOK group has no book head ([data-qbbookhead])' % tag)
    else:
        txt = bh.get('text') or ''
        if re.search(r'undefined|NaN|null', txt):
            fails.append('%s: the book head reads %r - a missing field left a word behind' % (tag, txt))
        if (bh.get('sw') or 0) > (bh.get('cw') or 0) + 1:
            fails.append('%s: the book head is wider than its box (%s > %s px)' % (tag, bh.get('sw'), bh.get('cw')))
        if ret:
            miss = [w for w in BOOK_HEAD_WANT if w not in txt]
            if bh.get('key') != '30_prov_nogold' or not bh.get('est') or not bh.get('was') or miss:
                fails.append('%s: the book head reads %r (book %r, estimate tag %s, was struck %s), missing %r'
                             % (tag, txt, bh.get('key'), bh.get('est'), bh.get('was'), miss))
        elif not txt.startswith('Live: ') or not bh.get('none') or bh.get('key'):   # v91.75: one quiet line 'Live: ORB #314 + NOISE #382'
            fails.append('%s: with ENGU-Q a BOOK row no book in the table is the live mix, the head reads %r (want Live: ..., not one of the books)'
                         % (tag, txt))
    for x in bk.get('rows') or []:
        bl = x.get('bkleg') or ''
        if re.search(r'undefined|NaN|null', bl):
            fails.append('%s: list row %s leg line reads %r' % (tag, x.get('name'), bl))
        # owner 11-21 (compressed cards): the $/yr reads short, '$40k/yr' ($40,000 a year in the hover)
        if ret and x.get('key') == 'ORB' and '$40.0k/yr' not in bl:   # board 145-D: elMoney compact
            fails.append("%s: list row ORB #314's leg line reads %r, want the book table's $40.0k/yr" % (tag, bl))
        if ret and x.get('key') == 'NOISE' and '$' in bl:
            fails.append("%s: list row NOISE #382's leg line reads %r - the book table has no $/yr for it" % (tag, bl))
    old_rows, want_old = sorted((x.get('name'), x.get('value')) for x in lg.get('oldRuns') or []), expected_old_runs(trades, cutoff)
    if old_rows != want_old:
        fails.append('%s: the rows of earlier runs are %r, the fixture says %r (board 456: one row per run, each with its own trades)' % (tag, old_rows, want_old))
    names = [x['name'] for x in bk.get('rows') or []]
    if names != want_names:
        fails.append('%s: the BOOK rows are %r, want %r (family + run number, from the leg definitions%s)'
                     % (tag, names, want_names, ', and an Other legs row for a strategy with no row' if other else ''))
    opn_fam = _open_by_family(doc) if doc else None
    for x in bk.get('rows') or []:
        is_other = x.get('name') == OTHER_NAME
        if not is_other and not LEG_RE.match(x.get('name') or ''):
            fails.append('%s: list row %r has no family + run number' % (tag, x.get('name')))
        # owner 10-31 15:50: the words as shown read run.set + the model word ('NOISE #382.13 keel'), or '#424 raw' when no stored number
        # is known; run and set must be the ones the page's own tables give this leg (LEG_SETS), and the link's data-qbcell its inner row
        if not is_other and x.get('label') is not None:
            lm = LABEL_RE.match(x.get('label') or '')
            ws = LEG_SETS.get(x.get('key'))
            if not lm:
                fails.append('%s: list row %r does not read run.set + model word (e.g. NOISE #382.13 keel / DIP #424; never raw or defaults)' % (tag, x.get('label')))
            elif not ws:
                fails.append('%s: list row %r (%s) has no entry in the page\'s leg table (LEDGER_KP_QBKEY)' % (tag, x.get('label'), x.get('key')))
            else:
                got_run = re.search(r'#(\d+)', x['label']).group(1)
                got_set = lm.group(2) or ('defaults' if ws[2] == 'defaults' else None)   # the row leaves the word out, its hover has it
                if (got_run, got_set) != (ws[0], ws[2]):
                    fails.append('%s: list row %r names run %s set %s, the page\'s own tables say run %s set %s' % (tag, x.get('label'), got_run, got_set, ws[0], ws[2]))
                if x.get('cell') != ws[1]:
                    fails.append('%s: list row %r carries the inner row %r in its link, the leg table says %r' % (tag, x.get('label'), x.get('cell'), ws[1]))
        e = figs.get(x.get('name'))
        # owner 10-31 (live page): the trades / win rate (and today) line sits UNDER THE NAME (the row's sub), not under the number
        sub_figs = (x.get('sub') or '').split(' · not in the strategy roster')[0] if is_other else x.get('sub')
        # ONE NUMBER ON THE RIGHT, AND IT IS NET EQUITY (owner 2026-11-08, final spec). The
        #   headline used to be CLOSED P&L in the range with 'equity ±$X' small underneath; it is
        #   now realized + unrealized together, which is a real change of meaning and is written out
        #   here rather than quietly relaxed. A flat leg has nothing open, so its equity IS its
        #   closed figure and this reads the same for it as the old check did.
        _oz_e = opn_fam.get(x.get('key')) if (opn_fam is not None and not is_other) else None
        # a leg that closed nothing in the range and holds nothing shows a DASH, not '+$0.00' - the
        #   fixture's own value for such a row, and the right thing to print: there is no figure.
        want_val = (signed(round(e['net'] + (_oz_e[0] if _oz_e else 0), 2))
                    if (e and (e.get('value') != '—' or _oz_e)) else (e['value'] if e else None))
        if e and want_val == '—' and not is_other:   # change log 93.57: a live leg with no figure says why in a word
            leg_any = [t for t in trades if not _is_shadow(t) and t.get('leg') == x.get('key')]
            off_box = _fin(((doc.get('rails') or {}).get('shares') or {}).get(x.get('key'))) == 0
            want_val = 'off on box' if off_box else ('none in range' if leg_any else 'no trades yet')
        if e and x.get('value') != want_val:
            fails.append('%s: list row %s reads %r as its one big figure, want %r (realized in the range PLUS the open position now)'
                         % (tag, x.get('name'), x.get('value'), want_val))
        if e and not _v2_ok(sub_figs, e['value2'], doc, [x.get('key')] if x.get('key') else []):
            fails.append('%s: list row %s reads %r under its name, the fixture says %r (trades, win rate, today)'
                         % (tag, x.get('name'), x.get('sub'), e['value2']))
        # and under that figure, small, the OPEN part alone - no lots and no share count, which were
        #   the longest strings on the row and are now facts in the expander.
        if opn_fam is not None and e and not is_other:
            want_eq = ('open %s' % signed(_oz_e[0])) if _oz_e else None
            # owner 11-21 (compressed cards): under the number only its % '(+0.004%)'; the open P&L moved to the quiet second line
            if x.get('value2') and not re.match(r'^\((?:[+-]\d+\.\d{2,3}|0\.00)%\)$', x.get('value2')):
                fails.append('%s: list row %s reads %r under its number, want its %% alone, e.g. (+0.004%%)' % (tag, x.get('name'), x.get('value2')))
            if (x.get('rowOpen') or None) != want_eq:
                fails.append('%s: list row %s reads %r as its open line, want %r (the open P&L alone while it holds lots, nothing when flat)' % (tag, x.get('name'), x.get('rowOpen'), want_eq))
            if _oz_e and re.search(r'lot|sh\b', x.get('rowOpen') or ''):
                fails.append('%s: list row %s still carries the lots or the share count on the collapsed row (%r) - they belong in the expander' % (tag, x.get('name'), x.get('value2')))
            # WHAT LEFT THE ROW MUST BE IN THE EXPANDER. This is the assertion that keeps 'moved'
            #   from turning into 'dropped': the split, the position and the parameter set.
            F = x.get('facts') or {}
            if F:
                if F.get('Realized in range') is None or F.get('Unrealized now') is None:
                    fails.append('%s: list row %s does not give the realized / unrealized split in its expander (facts %r)' % (tag, x.get('name'), sorted(F)))
                if _oz_e and ('lot' not in (F.get('Open position') or '')):
                    fails.append('%s: list row %s holds lots but its expander does not say how many (%r)' % (tag, x.get('name'), F.get('Open position')))
                want_set = (LEG_SETS.get(x.get('key')) or (None, None, None, 'set not found in report'))[3]
                if (F.get('Parameter set') or '') != want_set:
                    fails.append('%s: list row %s expander reads %r for its parameter set, want %r - a leg whose values match no row of its '
                                 'run\'s saved grid must still say so somewhere' % (tag, x.get('name'), F.get('Parameter set'), want_set))
        pz = pos.get(x.get('key'))
        # owner 10-31 15:30: '· params: not recorded' first in the tag (no leg records its parameter cell's index), then a LONG / SHORT
        # pill ONLY while the leg holds a position - never FLAT
        tg = x.get('tag') or ''
        # THE SET IS NAMED ONCE (owner 2026-11-08). It is in the NAME - 'DIP #424.25 raw', gated by
        # LABEL_RE two blocks above - so the tag is no longer required to repeat it, and a row that
        # repeated it was being pushed onto a second line. What the tag still has to carry is what
        # the name cannot say:
        #   * a leg whose traded values match no row of the run's saved config grid says so, in
        #     those words. That is the 10-31 honesty guard and it is pinned here on its own.
        #   * whatever else appears there must be the params note's own shape, so the duplicate
        #     cannot creep back as free text.
        # THE TAG CARRIES PILLS ONLY (owner 2026-11-08, final spec: nothing else on the collapsed
        #   row). The parameter set moved into the expander, where it is asserted above - here the
        #   gate's job is to keep anything else from drifting back onto the row.
        want_kind = None if x.get('key') == RETIRED_KEY else 'live'      # ENGU-Q places no orders here: no blue dot, also while it holds a position
        if not is_other and x.get('kind') != want_kind:
            fails.append("%s: list row %s reads %r, want %r (live = its blue dot)" % (tag, x.get('name'), x.get('kind'), want_kind))
        if not is_other and tg and not re.match(r'^(FLAT|LONG|SHORT|HELD)\b', tg):
            fails.append('%s: list row %s carries %r beside its name - the collapsed row is the label, '
                         'its side pills and nothing else' % (tag, x.get('name'), tg))
        if 'not recorded' in tg:
            fails.append('%s: list row %s still says not recorded (tag %r)' % (tag, x.get('name'), tg))
        rest = _after_params(tg)
        want_side = ('LONG' if pz[0] == 'Long' else 'SHORT') if pz else None
        if not is_other and want_side and not rest.startswith(want_side):
            fails.append('%s: list row %s carries the side %r, want %s' % (tag, x.get('name'), rest, want_side))
        if not is_other and not want_side and re.match(r'^(FLAT|LONG|SHORT)\b', rest):
            fails.append('%s: list row %s holds nothing but carries a %r pill (no FLAT pill; a side pill only with a position)' % (tag, x.get('name'), rest.split()[0]))
        if not is_other and not x.get('runLink'):
            fails.append("%s: list row %s's run number is not a link to the run's report ([data-qbrunlink])" % (tag, x.get('name')))
        if not is_other and not x.get('more'):   # LEDGER UI r2 step 7: the shared chevron ([data-lgrowmore]) is the way into the row's extras
            fails.append("%s: list row %s has no chevron ([data-lgrowmore]) - its extras have no visible way in (tag %r)" % (tag, x.get('name'), x.get('tag')))
        # v91.89 (owner 11-22): a colour dot (its chart line) before a plain name; the quiet lines live in the row hover
        if not is_other and not x.get('dot'):
            fails.append('%s: list row %s has no colour dot before its name (its chart line colour)' % (tag, x.get('name')))
        if not is_other and x.get('nameColor'):
            fails.append('%s: list row %s is still named in colour (the dot carries it now)' % (tag, x.get('name')))
        if not is_other and x.get('bkleg') and x.get('bkleg') not in (x.get('title') or ''):
            fails.append('%s: list row %s hover %r does not carry its size / $ a year line %r' % (tag, x.get('name'), x.get('title'), x.get('bkleg')))
        # THE THIRD MONEY LINE IS GONE AND MUST STAY GONE (owner 2026-11-08). 'unrealized +$X ·
        #   3 lots · 300 sh' was the widest string in the value column and therefore the reason the
        #   name had no room on a phone. Its figures are in the expander now, asserted above.
        # owner 11-20 (v91.42, via MANAGER): a live leg row may carry its 'today +$X' line ([data-qbrowtoday]) - the one allowed third line
        if not is_other and x.get('open3') and not x.get('today3'):
            fails.append('%s: list row %s has a third money line under its figures again (%r) - the collapsed row carries one number and '
                         'the open P&L under it, nothing else' % (tag, x.get('name'), x.get('open3')))
    # BOOK SIDEBAR (board 113): one fold, 'shadow / retired (n)' - the retired leg first (tagged 'retired', still counted), then the
    #   no-order shadow legs. Its open state is the Shadow fold's (el_qb_shadow_open); a case that opens Retired or Shadow opens it.
    # v91.89 (owner 11-22): SHADOW = a plain label group, its rows always drawn; the retired legs in a 'retired (n)' fold closed by default
    sh = by.get('shadow') or {}
    shadow = _sh_want
    n_ret = 1 if ret else 0
    rg = by.get('retired') or {}
    fold_open = bool(retired_open)
    if ret:
        want_h = _retired_head(n_ret, fold_open, figs[RETIRED_NAME])
        if not rg.get('fold') or _head_words(rg.get('head')) != want_h:
            fails.append('%s: the retired group reads %r (fold %s), want a fold reading %r' % (tag, rg.get('head'), rg.get('fold'), want_h))
        if rg.get('expanded') != ('true' if fold_open else 'false'):
            fails.append('%s: the retired group is aria-expanded=%r, want %r (closed until a viewer opens it)'
                         % (tag, rg.get('expanded'), 'true' if fold_open else 'false'))
        if (not fold_open) and rg.get('rows'):
            fails.append('%s: the retired group draws %d rows while closed' % (tag, len(rg['rows'])))
    rt_rows = [x for x in rg.get('rows') or [] if x.get('key') == RETIRED_KEY]
    rt = {'rows': rt_rows} if ret else None
    if fold_open and ret:
        if [x['name'] for x in rt_rows] != [RETIRED_NAME]:
            fails.append('%s: the retired rows are %r, want %r' % (tag, [x['name'] for x in rt_rows], [RETIRED_NAME]))
        elif 'retired' not in (rt_rows[0].get('tag') or ''):
            fails.append('%s: the retired row %s is not tagged retired (%r)' % (tag, RETIRED_NAME, rt_rows[0].get('tag')))
    if fold_open and not ret and rt_rows:
        fails.append('%s: a retired row %r is drawn while no leg is retired' % (tag, [x['name'] for x in rt_rows]))
    if fold_open or not ret:      # every counted row is drawn: the BOOK rows, and the retired row when a leg is retired
        if rt and rt_rows:
            _rv = figs[RETIRED_NAME]['value']
            if _rv == '—':      # change log 93.57: a row with no figure says why in a word
                _rv = 'none in range' if any(t.get('leg') == RETIRED_KEY for t in trades) else 'no trades yet'
            if rt_rows[0].get('value') != _rv or _v2_base(rt_rows[0].get('sub')) != figs[RETIRED_NAME]['value2']:
                fails.append('%s: the Retired row reads %r / %r under its name, the fixture says %r / %r' % (
                    tag, rt_rows[0].get('value'), rt_rows[0].get('sub'), figs[RETIRED_NAME]['value'], figs[RETIRED_NAME]['value2']))
        # the rows add up to the account's range figure: BOOK + Retired are the legs that count, Shadow is never in it
        # THE ROWS STILL ADD UP TO THE ACCOUNT'S RANGE FIGURE - but off their REALIZED figure, not
        #   their headline. The headline became realized + unrealized on 2026-11-08 (owner's final
        #   row spec), and an open position is not part of the range's P&L of record, so summing the
        #   headlines would be off by the unrealized part of every held leg. Realized now lives in
        #   each row's expander, so that is what this reads - which makes the check stronger than it
        #   was: it proves the realized figure is really there, on every row, in every case that
        #   reconciles.
        def _realized(x):
            v = (x.get('facts') or {}).get('Realized in range')
            if v is None:
                v = x.get('value')       # a board drawn without the expander's facts
            return 0.0 if v in ('—', '--', None) else _money_val(v)
        counted = [_realized(x) for g in (bk, rt) if g for x in g.get('rows') or []] + [_realized(x) for x in lg.get('oldRuns') or []]
        # closed in the range (the open part reads under the headline, and in full in the expander)
        want_tot = round(sum(qe_pnl_of(t) for t in _range_rows(trades, cutoff)), 2)
        if None not in counted and abs(sum(counted) - want_tot) > 0.011:
            fails.append('%s: BOOK + Retired add up to %s, the P&L of record of the range is %s (a shadow leg, or a leg with no row, '
                         'moved the list off the account number)' % (tag, signed(round(sum(counted), 2)), signed(want_tot)))
    if shadow:
        srows = [x for x in sh.get('rows') or [] if x.get('key') != RETIRED_KEY]
        # v91.91: a row the doc names with its set + mode is read whole (the readout's name is plain); an older-path row by family + run
        shadow = _one_list_order(shadow)
        sn = [((x.get('label') or x.get('name')) if (i < len(shadow) and shadow[i]['name'] != _plain(shadow[i]['name'])) else x.get('name'),
               x.get('value')) for i, x in enumerate(srows)]
        want_sn = [(e['name'], e['value']) for e in shadow]
        if sn != want_sn:
            fails.append('%s: the Shadow rows are %r, the doc says %r (one row per shadow leg, A-Z by family and run, then the '
                         'range\'s would-be P&L)' % (tag, sn, want_sn))
        if any(not x.get('off') for x in srows):
            fails.append('%s: a shadow row is not drawn faded (it is not counted)' % tag)
        if shadow and len(srows) == len(shadow):
            for x, e in zip(srows, shadow):
                nm = e['name']
                if (x.get('tag') == SEED_TAG) != e['seed'] or (x.get('seed') == SEED_TAG) != e['seed']:
                    fails.append("%s: the Shadow row %s carries the tag %r, want %s" % (tag, nm, x.get('tag'), repr(SEED_TAG) if e['seed'] else 'none'))
                tip = x.get('tip') or ''
                if not tip.startswith(_plain(nm) + ': a shadow leg.') or 'never counted' not in tip:
                    fails.append('%s: the Shadow row %s hover reads %r (want it named, a shadow leg, never counted)' % (tag, nm, _first(tip, 160)))
                if e['live'] and e['live'] not in tip:
                    fails.append('%s: the Shadow row %s hover does not say %r (it says %r)' % (tag, nm, e['live'], _first(tip, 400)))
                if not e['live'] and 'live Webull order' in tip:
                    fails.append('%s: the Shadow row %s hover names a live Webull order it has none of: %r' % (tag, nm, _first(tip, 400)))
                if e.get('note') and e['note'] not in tip:
                    fails.append('%s: the Shadow row %s hover does not say how it trades (%r); it says %r' % (tag, nm, e['note'], _first(tip, 500)))
                if not e.get('note') and 'dip mechanisms' in tip:
                    fails.append('%s: the Shadow row %s hover carries the DIP #424 note: %r' % (tag, nm, _first(tip, 500)))
                if not vp.startswith('phone') and x.get('value2') is not None:
                    if x.get('value2') != e['value2']:
                        fails.append("%s: the Shadow row %s reads %r under its money, the doc says %r" % (tag, nm, x.get('value2'), e['value2']))
                    if SHADOW_SUB not in (x.get('sub') or ''):
                        fails.append('%s: the Shadow row %s sub-line reads %r, want it to say %r' % (tag, nm, x.get('sub'), SHADOW_SUB))
                    if (x.get('open') or None) != e['open']:
                        fails.append('%s: the Shadow row %s open line reads %r, the doc says %r' % (tag, nm, x.get('open'), e['open']))
    rows = [x for g in groups for x in g.get('rows') or []]
    # THE LABEL IS NEVER CUT (owner 2026-11-08, priority 1). His phone showed 'DIP #42': the run
    #   number, the parameter set and the model word - the characters that say which run is trading
    #   his money - thrown away to fit a column that was carrying three money strings. Checked at
    #   EVERY width the probe renders, because a narrow laptop column can do the same thing.
    _cut = [(x.get('name'), x.get('nameW')) for x in rows if x.get('nameCut')]
    if _cut:
        fails.append('%s: the strategy label is CUT OFF on %s - it must never lose a character, and it may wrap instead'
                     % (tag, _cut[:3]))
    # owner 10-31 15:30: the trades / win rate line sits under the name at EVERY width (a phone row is the name line plus that line)
    if vp.startswith('phone'):
        # the BOOK and Retired rows: a Shadow row's sub-line is a sentence that wraps, and that fold is closed until opened
        tall = [(x['name'], x['h']) for g in groups if g.get('key') != 'shadow' for x in g.get('rows') or [] if x.get('h', 0) > PHONE_ROW_MAX_H]
        if tall:
            fails.append('%s: on a phone every list row is the name line plus its figures line (<= %d px), but %s are taller' % (tag, PHONE_ROW_MAX_H, tall[:3]))
    # v91.89 (owner 11-22): ONE row per strategy - the second line is drawn as nothing (it is in the row hover)
    if any(x.get('subShown') and x.get('sub') and not x.get('more') for x in rows if x.get('name') != OTHER_NAME):
        fails.append('%s: a strategy row still draws its second line (owner 11-22: one row, the rest in the hover)' % tag)
    if theme == 'mono':
        bad = [x['valColor'] for x in rows if x.get('valColor') and not _grey(x['valColor'])]
        if bad:
            fails.append('%s: a list row draws its money in colour under MONO (MONO has no hue): %s' % (tag, bad[:3]))
    g = lg.get('geo') or {}
    if vp.startswith('phone'):
        # step 11: the list is ABOVE the trade list (a one-line fold up to 600 px) and Account is an own fold below it; _s11_order_problems judges both
        if distance and (g.get('histTop') is None or g.get('shellTop') is None or g['histTop'] - g['shellTop'] > LIST_VH_MAX * g['vh']):
            fails.append('%s: on a phone the trade list starts %s px under the top of the board (%.2f viewports of %s px); it must '
                         'start within %.1f (mistake #12)' % (tag, (g.get('histTop') or 0) - (g.get('shellTop') or 0),
                         ((g.get('histTop') or 0) - (g.get('shellTop') or 0)) / (g.get('vh') or 1), g.get('vh'), LIST_VH_MAX))
    else:
        # LEDGER left sidebar: the list is inside the frame's left side panel, left of the top block; the trade list sits in the main column under the top block
        if not g.get('inSide'):
            fails.append("%s: on a laptop the strategy list is not inside the frame's left side panel [data-lgframe-side]" % tag)
        if g.get('listRight') is None or g.get('topLeft') is None or g['listRight'] > g['topLeft'] + 1:
            fails.append('%s: on a laptop the strategy list (right %s) is not left of the top block (left edge %s)'
                         % (tag, g.get('listRight'), g.get('topLeft')))
        if g.get('histTop') is None or g.get('topBottom') is None or g['histTop'] < g['topBottom'] - 1:
            fails.append('%s: on a laptop the trade list (top %s) does not start under the top block of the main column (bottom %s)'
                         % (tag, g.get('histTop'), g.get('topBottom')))
        if g.get('sticky') == 'sticky' or g.get('panelPos') == 'sticky':
            fails.append('%s: on a laptop the strategy list is sticky (list %r, panel %r): step 12 draws it beside the top block, never sticky'
                         % (tag, g.get('sticky'), g.get('panelPos')))


def _judge_inter_ledger(tag, res, fixture, fails):
    """The interaction run's LEDGER steps 7 + 10 part: the Retired fold open (the list adds up to the account's figure), the
    Shadow fold, a leg row's detail, the table view's run numbers, and the calendar -- day taps, month arrows, fold, and what a
    reload finds."""
    trades = fixture.get('trades_all') or []
    o = res.get('open') or {}
    _judge_list(tag + ' [Retired open]', o.get('list'), 'laptop', 'dark', fixture, None, 'ALL', True, False, fails, retired=True)
    # v91.89: this doc lists no shadow leg, so there is no SHADOW group at all (it is a plain label group, drawn only with rows)
    sd = res.get('shadow') or {}
    if sd.get('group'):
        fails.append('%s: a SHADOW group is drawn with no shadow leg in the doc (%r)' % (tag, sd.get('group')))
    lw = res.get('legrow') or {}
    fig = expected_leg_figs(trades)['NOISE #382']
    if lw.get('expanded') != 'true' or any(s not in (lw.get('detail') or '') for s in ('SINCE START', 'UNREALIZED', 'POSITION', 'Trades', 'Win rate')):
        fails.append('%s: a tap on the NOISE row chevron did not open its expander under it (Trades / Win rate rows, SINCE START, UNREALIZED, POSITION) (aria-expanded %r, text %r)'
                     % (tag, lw.get('expanded'), _first(lw.get('detail'), 160)))
    if lw.get('expandedAfter') != 'false' or lw.get('detailAfter'):
        fails.append('%s: a second tap on the NOISE row did not close its detail again (%r, detail still there: %s)'
                     % (tag, lw.get('expandedAfter'), lw.get('detailAfter')))
    inf = res.get('info') or {}
    if inf:   # LEDGER UI r2 step 7: the note sits in the row's expander; the (i) toggle is gone and must stay gone
        fails.append('%s: a note toggle ([data-qbleginfo="NOISE"]) is back on the NOISE row - r2 step 7 moved the note into the expander' % tag)
    if False:
        if inf.get('titleBefore') != 'show note' or NOTE_MARK in (inf.get('noteBefore') or ''):
            fails.append('%s: the NOISE note is open before any tap (toggle title %r)' % (tag, inf.get('titleBefore')))
        if NOTE_MARK not in (inf.get('note') or '') or inf.get('title') != 'hide note':
            fails.append('%s: a tap on the NOISE note toggle did not show its note under the row (toggle title %r, text %r)'
                         % (tag, inf.get('title'), _first(inf.get('note'), 120)))
        if inf.get('expanded') != 'false' or inf.get('detail'):
            fails.append("%s: a tap on the NOISE note toggle also opened the row's detail (aria-expanded %r, detail drawn: %s)"
                         % (tag, inf.get('expanded'), inf.get('detail')))
        if NOTE_MARK in (inf.get('noteAfter') or '') or inf.get('expandedAfter') != 'false':
            fails.append('%s: a second tap on the NOISE note toggle did not hide the note again (aria-expanded %r)'
                         % (tag, inf.get('expandedAfter')))
    tv = (res.get('table') or {}).get('legs')
    if tv is None:
        fails.append('%s: no Table view to read ([data-lgview="table"])' % tag)
    else:
        bad = [x for x in tv if not LEG_RE.match(x or '')]
        if bad or len(tv) != min(len(trades), 50):
            fails.append('%s: the Table view names strategies without family + run number: %s (%d rows for %d trades)'
                         % (tag, sorted(set(map(str, bad)))[:4], len(tv), len(trades)))
        elif len(trades) <= 50 and collections.Counter(tv) != collections.Counter(expected_leg_name(t) for t in trades):
            fails.append('%s: the Table view names the wrong run on a row' % tag)
    tdays = (res.get('table') or {}).get('days')
    if tdays is not None and len(trades) <= 50 and collections.Counter(tdays) != collections.Counter(_close_day(t) or '' for t in trades):
        fails.append('%s: the Table view rows carry the wrong close day (data-qbday), so a calendar tap cannot land on them' % tag)
    ca = res.get('cal') or {}
    if not ca:
        fails.append('%s: no calendar run to read' % tag)
        return

    def tapped(lst, day):
        return bool(lst) and lst[0].get('day') == day
    _judge_cal(tag + ' [calendar, October]', ca.get('start'), 'laptop', 'dark', fixture, None, None, True, STAT_TODAY, fails)
    if not tapped(ca.get('tapOct'), '2026-10-02') or not ca.get('flashOct'):
        fails.append("%s: a tap on Oct 2 did not scroll the trade list to that day's row and flash it (scrolled to %r, flash %s)"
                     % (tag, ca.get('tapOct'), ca.get('flashOct')))
    _judge_cal(tag + ' [calendar, after the earlier arrow]', ca.get('sept'), 'laptop', 'dark', fixture, None, '2026-09', True, STAT_TODAY, fails)
    if ca.get('storedMonth') != '2026-09' or ca.get('memMonth') != '2026-09':
        fails.append('%s: the earlier arrow did not keep the month for this viewer (stored %r, in memory %r)'
                     % (tag, ca.get('storedMonth'), ca.get('memMonth')))
    if not tapped(ca.get('tapSep'), '2026-09-23'):
        fails.append("%s: a tap on Sep 23 did not scroll the trade list to that day's row (scrolled to %r)" % (tag, ca.get('tapSep')))
    _judge_cal(tag + ' [calendar, folded]', ca.get('closed'), 'laptop', 'dark', fixture, None, '2026-09', False, STAT_TODAY, fails)
    if ca.get('storedOpen') != '0':
        fails.append('%s: closing the calendar did not keep the choice for this viewer (stored %r)' % (tag, ca.get('storedOpen')))
    _judge_cal(tag + ' [calendar, after a reload]', ca.get('reload'), 'laptop', 'dark', fixture, None, '2026-09', False, STAT_TODAY, fails)
    _judge_cal(tag + ' [calendar, reopened]', ca.get('reopen'), 'laptop', 'dark', fixture, None, '2026-09', True, STAT_TODAY, fails)
    if ca.get('storedOpen2') != '1':
        fails.append('%s: opening the calendar again did not keep the choice (stored %r)' % (tag, ca.get('storedOpen2')))
    _judge_cal(tag + ' [calendar, after the later arrow]', ca.get('oct'), 'laptop', 'dark', fixture, None, '2026-10', True, STAT_TODAY, fails)
    if not ca.get('moreDay') or ca.get('moreHadRow'):
        fails.append("%s: the probe's own SHOW MORE case is wrong (day %r, its row already on the page: %s)"
                     % (tag, ca.get('moreDay'), ca.get('moreHadRow')))
    elif not tapped(ca.get('moreSpy'), ca['moreDay']) or not ca.get('moreHasRow') or ca.get('moreRowsAfter') != len(trades):
        fails.append("%s: a tap on %s, whose rows were not on the page yet (%s rows shown), did not draw every row and scroll to that "
                     "day's newest trade (rows after %s of %d, scrolled to %r)"
                     % (tag, ca['moreDay'], ca.get('moreRowsBefore'), ca.get('moreRowsAfter'), len(trades), ca.get('moreSpy')))


def _other_doc(fixture):
    """The fixture with its last two ORB trades turned into a strategy the board has no row for (the box started publishing a
    leg before the page learned its name): the list must still add up to the account's figure, so it draws an Other legs row."""
    doc = json.loads(json.dumps(fixture))
    orb = [t for t in doc.get('trades_all') or [] if t.get('leg') == 'ORB']
    for t in sorted(orb, key=lambda t: str(t.get('exit_ts') or ''))[-2:]:
        t['leg'] = OTHER_LEG
    return doc


def _enguq_open_doc(fixture):
    """The fixture with ENGU-Q long 10 @ 600.10 (live 600.52): a retired leg that holds a position is a BOOK leg again (owner
    decision 9), and so is ENGU-Q where a case retires no leg, so the list has no Retired group, ENGU-Q reads LONG with its live
    position line, and the rows still add up."""
    doc = json.loads(json.dumps(fixture))
    doc.setdefault('positions', {})['ENGUQ'] = {'side': 'long', 'shares': '10', 'entry_px': '600.10',
                                                'entry_ts': STAT_TODAY + ' 10:00:05', 'unrealized': '4.20'}
    doc.setdefault('positions_live', {}).update(
        {'broker_net_qty': 10, 'legs_net_qty': 10, 'total_open_pnl': 4.2,
         'legs': [{'leg': 'ENGUQ', 'side': 'long', 'shares': 10, 'entry_px': 600.1, 'live_px': 600.52, 'live_source': 'stream',
                   'live_age_s': 1.0, 'open_pnl': 4.2, 'time_in_trade_min': 3}]})
    return doc


def _stats_cases(fixture):
    """Each: name, range, doc, vp, theme, calendar month, today, more (More stats open as a reload finds
    it), empty (no trade closed in the range)."""
    z = _zero_doc(fixture)

    def c(name, rg, doc, vp='laptop', th='dark', cal=None, today=STAT_TODAY, more=False, empty=False, now=None,
          cal_open=None, folds=False, list_open=False, retired=True):
        # list_open: the phone's one-line Strategies fold is stored open, so its rows are drawn (and measured) on a phone
        # retired: ENGU-Q is the page's retired leg (its default); False empties the page's list (window.__qbRetiredLegs = [])
        return {'name': name, 'range': rg, 'doc': doc, 'vp': vp, 'theme': th, 'cal': cal, 'today': today,
                'more': more, 'empty': empty, 'now': now or FRESH_NOW, 'cal_open': cal_open, 'folds': folds, 'list_open': list_open,
                'retired': retired}
    return [c('ALL', 'ALL', fixture),
            c('1W', '1W', fixture),
            c('1W (MONO, 390x844, More stats open)', '1W', fixture, vp='phone390', th='mono', more=True, cal_open='1'),
            c('$0 trade', 'ALL', z, cal='2026-09'),
            c('TODAY', 'TODAY', fixture),
            c('1M (375x812, More stats open)', '1M', fixture, vp='phone', more=True, cal_open='1'),
            c('TODAY before the first exit (2026-10-06, More stats open)', 'TODAY', fixture, today='2026-10-06',
              more=True, empty=True, now='2026-10-06 08:00:00'),
            c('a shadow row closed today (ALL, More stats open)', 'ALL', _shadow_doc(fixture), th='mono', more=True, folds=True),
            c('an unlisted strategy leg (ALL, 375x812, both folds open)', 'ALL', _other_doc(fixture), vp='phone', folds=True),
            c('ENGU-Q holds a position (ALL, 1366x768)', 'ALL', _enguq_open_doc(fixture)),
            c('ENGU-Q holds a position (ALL, 375x812)', 'ALL', _enguq_open_doc(fixture), vp='phone'),
            # MANAGER #87 d: the box's shadow_trades block (judged in _judge_list and _judge_shadow_block), each block case against a
            # twin render without it where it names one
            c('ALL (375x812, MONO)', 'ALL', fixture, vp='phone', th='mono'),
            dict(c("the box's shadow block, ENGU-Q held (ALL, both folds open)", 'ALL', _shtr_doc(fixture), folds=True), twin='ALL'),
            dict(c("the box's shadow block, ENGU-Q held (ALL, 375x812, MONO)", 'ALL', _shtr_doc(fixture), vp='phone', th='mono'),
                 twin='ALL (375x812, MONO)'),
            c("the box's shadow block, ENGU-Q held (ALL, 375x812, the list and both folds open)", 'ALL', _shtr_doc(fixture), vp='phone',
              folds=True, list_open=True),
            c("the box's shadow block, ENGU-Q closed 10-08, DIP listed first (TODAY, MONO, both folds open)", 'TODAY',
              _shtr_doc(fixture, closed=True, capped=SHADOW_CAPPED, legs=SHADOW_LEGS_DIP_FIRST), th='mono', folds=True),
            c("the box's shadow block could not read its ledger (ALL, both folds open)", 'ALL', _shtr_doc(fixture, error=SHADOW_ERROR),
              folds=True),
            c("a shadow row closed today the box's block also carries (ALL, both folds open)", 'ALL',
              _shtr_doc(_shadow_doc(fixture), dup_of={'trade_id': 'NOISE-20261005T195000Z-L'}), folds=True),
            # ENGU-Q is the page's retired leg (a no-order tracker since 2026-10-09): these two empty the page's retired list
            # (window.__qbRetiredLegs = []), so the list with no leg retired stays judged (ENGU-Q a BOOK row, no Retired group, the
            # no-filters line naming the Shadow fold alone), with ENGU-Q flat and holding a position
            c('no leg retired: the probe empties the retired list (ALL, 1366x768)', 'ALL', fixture, retired=False),
            c('no leg retired, ENGU-Q long 10 (ALL, 1366x768)', 'ALL', _enguq_open_doc(fixture), retired=False)]


SHADOW_TWIN_KEYS = [('heroBig', 'the account number'), ('heroToday', 'the today line'), ('stats', 'the stat tiles'),
                    ('more', 'More stats'), ('chartSig', "the chart's own lines"), ('chartDates', 'the chart dates'),
                    ('chartTicks', 'the chart price labels'), ('chartBands', 'the caveat days on the chart'), ('lines', 'the chart legend'),
                    ('calWon', 'the calendar month line'), ('tradeRows', 'the trade list'), ('tradeLegs', 'the trade list strategies')]


def _shadow_phone_top(r):
    """phone: how far under the board top the trade list starts (the step 11 marker positions)."""
    pp = ((r or {}).get('s11') or {}).get('pos') or {}
    return (pp.get('trades') or {}).get('t', 0) - (pp.get('shell') or {}).get('t', 0) if pp.get('trades') and pp.get('shell') else None


def _judge_shadow_block(tag, r, sc_, doc, got_st, fails):
    """MANAGER #87 d: a stats case whose doc carries the box's shadow_trades block (the fold's rows themselves are judged in _judge_list
    against expected_shadow_rows). The probe's own case first, then -- where the case names a twin render WITHOUT the block -- adding
    the block must move nothing that counts: the same account number, today line, tiles, More stats, chart lines, legend, calendar days
    and month line, list header, BOOK rows and trade list, and on a phone the trade list starts exactly where it did (the fold is shut)."""
    b = doc.get('shadow_trades') or {}
    rows = expected_shadow_rows(doc, _cutoff(sc_['range'], sc_['today']), retired=sc_.get('retired'))
    lg = r.get('lg') or {}
    sh = [g for g in lg.get('groups') or [] if g.get('key') == 'shadow']
    note = (sh[0].get('note') or '') if sh else ''
    # BOOK SIDEBAR (board 113): the fold is 'shadow / retired (n)' - n counts the retired leg too (while it is retired and holds nothing),
    #   and its retired row (key ENGUQ) is not a shadow row
    n_ret = 1 if (bool(sc_.get('retired')) and RETIRED_KEY not in _positions(doc)) else 0
    sh_rows = [x for g in sh for x in g.get('rows') or [] if x.get('key') != RETIRED_KEY]
    if b.get('error'):
        # the error form: the fold says there is nothing and why, in plain words, and draws no row
        # v91.89: the SHADOW label with 0 rows, the reason in its header hover
        if rows or sh_rows or lg.get('shErr') != 'The box sent no shadow trades this time (%s).' % b['error']:
            fails.append('%s: with the box\'s error form (%r) the list draws shadow rows %r and the line %r (want no row and the reason in plain words)'
                         % (tag, b['error'], [x.get('name') for x in sh_rows], lg.get('shErr')))
        return
    # KNOWN (27 December): the box's 'older trades left out' count (shadow_trades.capped) was said in the SHADOW header's hover; that header left with the one
    # flat list (owner 11-30), and no line of the page says it any more. Listed for the owner, not judged here.
    if not any(t.get('seeded') for t in b.get('trades') or []) or not rows or _plain(rows[0]['name']) != SHADOW_FIRST \
            or not rows[0]['live'] or (b.get('legs') or [None])[0] == 'ENGUQ_335':
        fails.append("%s: the probe's own case is wrong: its block has no seeded ENGU-Q trade, no live twin for it, or already lists ENGU-Q "
                     "first (legs %r)" % (tag, b.get('legs')))
    # MANAGER #108: the fold's order and the DIP #424 legs' open lines, as the probe works them out, against the pinned values
    want_order = SHADOW_ROW_ORDER_DIP_FIRST if b.get('legs') == SHADOW_LEGS_DIP_FIRST else SHADOW_ROW_ORDER
    if [x['name'] for x in rows] != want_order:
        fails.append("%s: the probe's own case is wrong: the doc's Shadow rows work out to %r, want %r (by family: ENGU-Q #335, the NOISE "
                     "#422 lines, then DIP #424)" % (tag, [x['name'] for x in rows], want_order))
    got_open = dict((x['name'], x['open']) for x in rows if x['name'] in SHADOW_DIP_OPEN)
    if got_open:   # DIP #424 retired 11-16: no DIP row is drawn, so it has no open line
        fails.append("%s: the probe's own case is wrong: retired DIP #424 still has open lines %r" % (tag, got_open))
    rt = [g for g in lg.get('groups') or [] if g.get('key') == 'retired']
    # the line's own wording and amount are judged in _judge_list
    if n_ret and (not rt or not _head_words(rt[0].get('head')).startswith('retired (%d)' % n_ret)):
        fails.append('%s: the retired fold reads %r, want "retired (%d)"' % (tag, rt[0].get('head') if rt else None, n_ret))
    if sc_.get('list_open'):
        hs = [(x.get('name'), x.get('h')) for x in sh_rows]
        if len(hs) != len(rows) or any(not h for _n, h in hs):
            fails.append("%s: with the phone's Strategies fold open the Shadow rows are not all drawn (%r)" % (tag, hs))
    elif sc_['vp'].startswith('phone'):
        tp = _shadow_phone_top(r)
        if tp is None or tp > S11_PHONE_TOP_MAX:
            fails.append('%s: on a phone the trade list starts %s px under the board top with the shadow block; the limit is %d'
                         % (tag, tp, S11_PHONE_TOP_MAX))
    if not sc_.get('twin'):
        return
    tw = got_st.get(sc_['twin'])
    if not tw or tw.get('call') != 'OK':
        fails.append('%s: its twin without the shadow block (%s) did not render' % (tag, sc_['twin']))
        return
    for k, what in SHADOW_TWIN_KEYS:
        if r.get(k) != tw.get(k):
            fails.append('%s: adding the shadow_trades block changed %s (%s, without it %s)'
                         % (tag, what, _first(json.dumps(r.get(k)), 160), _first(json.dumps(tw.get(k)), 160)))

    def cal_days(x):
        c = (x or {}).get('lgcal') or {}
        return [(d.get('ds'), d.get('m'), d.get('n')) for d in c.get('days') or [] if d.get('traded')], c.get('sum'), c.get('foldText')
    if cal_days(r) != cal_days(tw):
        fails.append('%s: adding the shadow_trades block changed the calendar (%s, without it %s)'
                     % (tag, _first(json.dumps(cal_days(r)), 160), _first(json.dumps(cal_days(tw)), 160)))

    def book(x):
        gs = ((x or {}).get('lg') or {}).get('groups') or []
        return [(y.get('name'), y.get('value'), y.get('value2')) for g in gs if g.get('key') == 'book' for y in g.get('rows') or []]
    if book(r) != book(tw) or lg.get('count') != (tw.get('lg') or {}).get('count'):
        fails.append('%s: adding the shadow_trades block changed the BOOK rows or the list header (%r / %r, without it %r / %r)'
                     % (tag, lg.get('count'), book(r), (tw.get('lg') or {}).get('count'), book(tw)))

    def tl_ids(x):
        return [y.get('id') for d in (((x or {}).get('tl') or {}).get('days') or []) for y in d.get('rows') or []]
    if tl_ids(r) != tl_ids(tw):
        fails.append('%s: adding the shadow_trades block changed the trade list (%d rows, without it %d)' % (tag, len(tl_ids(r)), len(tl_ids(tw))))
    if sc_['vp'].startswith('phone') and _shadow_phone_top(r) != _shadow_phone_top(tw):
        fails.append('%s: on a phone the shadow block moved the trade list from %s to %s px under the board top (the fold is shut: it '
                     'must add no height)' % (tag, _shadow_phone_top(tw), _shadow_phone_top(r)))


# ---------------------------------------------------------------------------------------------------------------------------------
# LEDGER unify step 8 (2026-10-06): this board's trade list is TRADING-LOG's shared frame (ledgerTradeListHtml / ledgerTradeListWire),
# as REAL's is. Everything below is worked out here from the fixture and never read off the page: which trades each chip, search and
# range leaves, their order (newest CLOSE first, under a header for each New York close day), each day's signed net and every cell.
# ---------------------------------------------------------------------------------------------------------------------------------
# one chip per live leg, in the QE_LEGS order: the two KEEL NOISE legs joined the roster 2026-11-23 (9eaf67dc)
DIP_WORST_PCT = 0.1968       # run #424's worst backtest loss, a share of its entry price (index.html LG_NOSTOP_PCT, PAPER-WB 11-30, board 202)
TL_CHIPS = ['ALL', 'LONG', 'SHORT', 'WINS', 'LOSSES']   # the chips; the strategies and BOOK ONLY are ticks in the ONE Filter menu (owner 11-30)
TL_CHIP_KEYS = ['ALL', 'LONG', 'SHORT', 'WINS', 'LOSSES', 'ORB', 'ENGUQ', 'NOISE', 'NOISE555', 'NOISE545', 'BOOKONLY']
TL_CHIP_LABELS = ['ALL', 'LONG', 'SHORT', 'WINS', 'LOSSES', 'ORB #314', 'ENGU-Q #335', 'NOISE #382', 'NOISE #555', 'NOISE #545', 'BOOK ONLY']
TL_COMMON_CELLS = ['time', 'sym', 'side', 'size', 'pnl', 'pts', 'strat', 'chart']
TL_PHONE_CELLS = ['chart', 'time', 'sym', 'side', 'pnl']   # the TABLE: CHART first (owner 11-30)
TL_PHONE_LIST_CELLS = ['time', 'sym', 'side', 'pnl', 'chart']
TL_PAGE = 18                 # the SHOW MORE case: the list shows this many rows first, and on to the end of that trade's day (the 18th trade shares 09-25 with the 19th)
TL_FRAME_TOP_MAX = 792 + PHONE_TAP_TARGET_EXTRA   # phone: the frame starts at most this far under the board top (the History section started at 784 before the frame)
TL_TODAY = STAT_TODAY
TL_WIDTHS = [375, 390, 600, 601, 640, 700, 800, 900, 1000, 1099, 1100, 1280, 1366]
TL_CAV_BOX = 800             # the flagged-row mark under the time is drawn while the list's own box is this wide or narrower (a container query; the flags column is drawn above it)
CSV_FILE = 'qqq_shadow_book_closed_trades.csv'
# the CSV the button saves keeps the columns it always had (the original thirty-one, then the ledger ones)
CSV_COLS = [
    'entry_ts', 'exit_ts', 'leg', 'side', 'shares', 'entry_px',
    'exit_px', 'pnl', 'exit_reason', 'nt_entry_ts', 'nt_exit_ts', 'nt_qty',
    'nt_mult', 'nt_notional_usd', 'shadow_notional_usd', 'notional_ratio', 'latency_s', 'real_entry_px',
    'real_exit_px', 'real_pnl', 'slip_entry_ps', 'slip_exit_ps', 'repriced_at', 'nt_points',
    'expected_usd', 'track_err_usd', 'parity_ok', 'parity_note', 'note', 'size',
    'shares_wanted', 'trade_id', 'close_day_ny', 'pnl_record', 'pnl_record_source', 'pnl_record_note',
    'pnl_backtest', 'book_only', 'book_only_reason', 'fills_vs_backtest', 'fills_vs_backtest_note', 'entry_backtest_px',
    'entry_webull_px', 'entry_fill', 'exit_backtest_px', 'exit_webull_px', 'exit_fill', 'fill_gap_usd',
    'design_gap_usd', 'execution_gap_usd', 'calculated', 'price_of',
]
MON3 = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
DASH = '—'


def row_key(t):
    """index.html window._qeRowKey: the trade id, else leg|entry|exit (what a row, the sheet and the CSV go by)."""
    tid = t.get('trade_id')
    return 'QE:' + (str(tid) if tid else '%s|%s|%s' % (t.get('leg') or '', t.get('entry_ts') or '', t.get('exit_ts') or ''))


def _hm_secs(s):
    m = re.match(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?', str(s or ''))
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0) if m else None


def _tl_close_key(t):
    """index.html ledgerCloseKey: the close day, then the exit time in seconds (the entry time when there is no exit time)."""
    ex, en = str(t.get('exit_ts') or ''), str(t.get('entry_ts') or '')
    x = _hm_secs(ex[11:19] or en[11:19])
    return '%s %05d' % (_close_day(t) or '', x if x is not None else 0)


def tl_order(trades):
    """Newest close first; two trades closed in the same second stay as the board leaves them (a stable sort, reversed)."""
    return list(reversed(sorted(trades, key=_tl_close_key)))


def js_fixed(x, d):
    """JavaScript's Number.prototype.toFixed: the exact value of the double, a tie rounded away from zero."""
    from decimal import Decimal, ROUND_HALF_UP
    return format(Decimal(float(x)).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP), 'f')


def _to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float('nan')


def _num(v):
    """A finite-or-not number, or None when the board's qeMoney / qeNum would draw a dash (null, undefined, NaN)."""
    if v is None:
        return None
    x = _to_float(v)
    return None if x != x else x


def loc2(x):
    """Number.prototype.toLocaleString('en-US', two fraction digits): the SHORTEST decimal form of the double (743.175), a tie rounded away from zero."""
    from decimal import Decimal, ROUND_HALF_UP
    return '{:,.2f}'.format(Decimal(repr(abs(float(x)))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def qe_money(v):
    """index.html qeMoney (board 145-D): elMoney - $987.65 / $1,235 / -$1.00, a dash for null / NaN."""
    x = _num(v)
    return DASH if x is None else el_money(x)


def qe_num(v, d=0):
    x = _num(v)
    return DASH if x is None else js_fixed(x, d)


def mdy(iso):
    """index.html lgMDY (v91.89): '2026-10-10...' -> '10/10/26'."""
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', str(iso or ''))
    return '%s/%s/%s' % (m.group(2), m.group(3), m.group(1)[2:]) if m else DASH


def fmt_et(iso):
    """index.html qeFmtET: 'Oct 02, 10:35'."""
    if not iso:
        return DASH
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})', str(iso))
    if not m:
        return str(iso)
    return '%s %s, %s:%s' % (MON3[int(m.group(2)) - 1], m.group(3), m.group(4), m.group(5))


CAV_ORDER = ['BOOK ONLY', 'CHECK FILL', 'FILL GAP', 'FILL OFF TAPE (WEBULL PAPER)', 'BOOK PRICE', 'PART BOOK PRICE', 'NOT COMPARED']
OFF_TAPE_WORD = 'FILL OFF TAPE (WEBULL PAPER)'   # v91.43: the chip that replaced CHECK FILL for a Webull fill outside its minute's high/low
CAV_SHORT = {OFF_TAPE_WORD: 'OFF TAPE'}   # index.html qbCavWord keeps the narrow-row word short


def _fill_word(t):
    """index.html parityChip on a failed fill check: FILL OFF TAPE (WEBULL PAPER) when a fill does not fit the tape (v91.43; it was
    CHECK FILL), else FILL GAP. Rows that carry the box's verdict (fill_parity_ok, or fp sides with the [10] omr field) are read by it;
    older rows by a side with an unexplained part."""
    if t.get('fill_parity_ok') is True or t.get('fill_parity_ok') is False:
        return OFF_TAPE_WORD if t.get('fill_parity_outside_minute_range') else 'FILL GAP'
    fp = t.get('fp') if isinstance(t.get('fp'), dict) else None
    sides = [fp.get(k) for k in ('en', 'ex')] if fp else []
    packed = [x.split('|') for x in sides if isinstance(x, str)]
    if any(len(p) >= 10 for p in packed):
        return OFF_TAPE_WORD if any(len(p) >= 11 and p[10] == '1' for p in packed if len(p) >= 10) else 'FILL GAP'
    for k in ('en', 'ex'):
        s = fp.get(k) if fp else None
        if isinstance(s, str):
            p = s.split('|')
            u = _to_float(p[6]) if len(p) > 6 and p[6] != '' else 0.0
        elif isinstance(s, dict):
            u = _to_float(s.get('unx')) if s.get('unx') is not None else 0.0
        else:
            continue
        if u == u and abs(u) >= 0.00005:
            return OFF_TAPE_WORD
    return 'FILL GAP'


def row_cav_word(t):
    """The one caveat word a row carries under its strategy name (index.html qbCavWord): the first of CAV_ORDER that the row's own flags hold."""
    words = [(_fill_word(t) if isinstance(w, tuple) else w) for w in tl_flags_want(t)[1:]]
    k = next((k for k in CAV_ORDER if k in words), '')
    return CAV_SHORT.get(k, k)


def row_caveat(t):
    """The trades a caveat word sits on: book only, a book / part-book price, a failed fill check, no fill comparison (not an NT mirror)."""
    return bool(row_cav_word(t))


def tl_flags_want(t):
    """Words the EXIT / FLAGS cell must carry: the exit reason (a dash when none), then the chips the old rows drew. A tuple = any of."""
    r = t.get('exit_reason')
    want = [DASH if r in (None, '') else str(r)]
    for w in ('BREAKER', 'KILL', 'EOD'):
        if re.search(w, str(r or ''), re.I):
            want.append(w)
            break
    if t.get('book_only'):
        want.append('BOOK ONLY')
    nt = str(t.get('signal_source') or '').lower() == 'ninjatrader'
    src = str(t.get('pnl_record_src') or '')
    if not t.get('book_only') and not nt and src in ('book', 'part'):
        want.append('PART BOOK PRICE' if src == 'part' else 'BOOK PRICE')
    if not nt and (t.get('fill_parity_off_tape') is True or str(t.get('fill_parity_off_tape')).lower() == 'true'):
        # board row 112: the box's off-tape tag - the amber chip, plus FILL GAP only when a judged side missed the band worse
        want.append(OFF_TAPE_WORD)
        if t.get('fill_parity_ok') is False and t.get('fill_parity_side') != 'better':
            want.append('FILL GAP')
    elif not nt:
        ok = t.get('broker_parity_ok')
        if ok is False:
            want.append(('FILL GAP', OFF_TAPE_WORD))
        elif ok is None:
            want.append('NOT COMPARED')
    return want


def tl_reason_want(t):
    """The REASON cell (index.html qbExitCell, owner 12-28, board 406): one badge a trade at most - its caveat, else BREAKER / KILL - and
    without one the plain exit word. A fill off the tape keeps the exit word (an amber dot stands beside it); every flag is in the hover."""
    w = row_cav_word(t)
    words = [x for x in tl_flags_want(t)[1:] if x in ('BREAKER', 'KILL')]
    if w and w != 'OFF TAPE':
        return w
    if not w and words:
        return words[0]
    return re.sub(r'\s*\(px:[^)]*\)', '', tl_flags_want(t)[0])


def tl_hay(t):
    """What the search reads of a trade (index.html qbHay without the flag words): name, leg, side, QQQ, exit reason, id, entry day, close day."""
    return ' '.join([expected_leg_name(t).strip(), str(t.get('leg') or ''), str(t.get('side') or '').upper(), 'QQQ',
                     str(t.get('exit_reason') or ''), str(t.get('trade_id') or ''),
                     str(t.get('entry_ts') or '')[:10], str(t.get('exit_ts') or '')[:10]]).lower()


def tl_range_rows(doc, cutoff=None):
    """The trades the list's range holds, in the doc's order: shadow rows left out, closed on or after the cutoff."""
    rows = [t for t in (doc.get('trades_all') or []) if not _is_shadow(t)]
    if cutoff:
        rows = [t for t in rows if (_close_day(t) or '') >= cutoff]
    return rows


def tl_rows(doc, cutoff=None, chip='ALL', query=''):
    """The trades the list shows for this range, chip and search text, newest close first."""
    q = (query or '').strip().lower()
    keep = []
    for t in tl_range_rows(doc, cutoff):
        if q and q not in tl_hay(t):
            continue
        p = qe_pnl_of(t)
        s = str(t.get('side') or '').upper()
        s = 'LONG' if s in ('LONG', 'BUY', 'L') else ('SHORT' if s in ('SHORT', 'SELL', 'S') else '')
        if chip == 'LONG' and s != 'LONG':
            continue
        if chip == 'SHORT' and s != 'SHORT':
            continue
        if chip == 'WINS' and not p > 0:      # a $0 trade is neither a win nor a loss
            continue
        if chip == 'LOSSES' and not p < 0:
            continue
        if chip == 'BOOKONLY' and not t.get('book_only'):
            continue
        if chip in ('ORB', 'ENGUQ', 'NOISE', 'NOISE555', 'NOISE545') and t.get('leg') != chip:
            continue
        keep.append(t)
    return tl_order(keep)


def tl_page(rows, shown):
    """The rows one page of the list holds: the newest `shown`, then on to the end of that trade's close day (SHOW MORE never cuts a day in two)."""
    cut = min(len(rows), max(1, shown))
    while cut < len(rows) and _close_day(rows[cut]) == _close_day(rows[cut - 1]):
        cut += 1
    return rows[:cut]


def tl_day_label(ds, today):
    """index.html ledgerDayLabel: TODAY / YESTERDAY / 'WED . SEP 30' (the day after the day's short name)."""
    import datetime
    y, m, d = map(int, ds.split('-'))
    day, t = datetime.date(y, m, d), datetime.date(*map(int, today.split('-')))
    if day == t:
        return 'TODAY'
    if day == t - datetime.timedelta(days=1):
        return 'YESTERDAY'
    return '%s \u00b7 %s %d' % (['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'][(day.weekday() + 1) % 7],
                                ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'][m - 1], d)


def tl_days(rows):
    """[(close day, [trades])] in the order the rows come."""
    days, order = {}, []
    for t in rows:
        d = _close_day(t) or ''
        if d not in days:
            days[d] = []
            order.append(d)
        days[d].append(t)
    return [(d, days[d]) for d in order]


def tl_running(range_rows):
    """{row key: the range's running P&L of record in close order} (the table's RUNNING column)."""
    out, run = {}, 0.0
    for t in sorted(range_rows, key=_tl_close_key):
        run += qe_pnl_of(t)
        out[row_key(t)] = run
    return out


def tl_side_text(t):
    s = str(t.get('side') or '').upper()
    return 'LONG' if s in ('LONG', 'BUY', 'L') else ('SHORT' if s in ('SHORT', 'SELL', 'S') else '')


def tl_size_text(t):
    x = _num(t.get('shares'))
    return '--' if x is None or x in (float('inf'), float('-inf')) else '%g' % x


def tl_pts_text(t):
    x = _num(t.get('shares'))
    if x is None or not x > 0:
        return '--'
    pts = qe_pnl_of(t) / x
    return ('+' if pts >= 0 else '-') + js_fixed(abs(pts), 2) + '/sh'


def tl_time_text(t, mode):
    """The time cell: the entry time (with its date, in the list, when the trade closed on a later day), '-> exit' after it (the caveat word is the
    strategy cell's since 2026-10-08)."""
    en, ex = str(t.get('entry_ts') or ''), str(t.get('exit_ts') or '')
    ed, a, b, cd = en[:10], en[11:16], ex[11:16], _close_day(t)
    if mode == 'table':   # v91.89: the dates are their own columns (ENTRY DATE / EXIT DATE), the time cell is the entry time alone
        return a or '--'
    s = ((ed[5:] + ' ' if (ed and cd and ed != cd) else '') + a) if a else '--'
    if b:
        s += '→ ' + b
    return s


def tl_sheet_title(t):
    return '%s · %s → %s' % (expected_leg_name(t).strip(), fmt_et(t.get('entry_ts')), fmt_et(t.get('exit_ts')))


def tl_has_nt(trades):
    m = {k: any(t.get(k) is not None for t in trades) for k in ('nt_points', 'expected_usd', 'track_err_usd')}
    return m if any(m.values()) else False


def tl_heads(has_nt):
    """The table's header row: the common columns (this board's labels), then its own."""
    # owner 11-20 (board 111): entry time, entry price, exit time, exit price first, then what and the result, checks after P&L,
    # notes last; each NT column only when a shown row carries it
    nt = has_nt if isinstance(has_nt, dict) else {k: bool(has_nt) for k in ('nt_points', 'expected_usd', 'track_err_usd')}
    # v91.89 (owner 11-22): entry date + exit date, entry time + exit time, entry $ + exit $ back to back, then the rest
    # owner 12-28 (board 406): the same columns and order as NT8 PAPER; REAL P&L and SLIP/SH stand in the trade panel only
    return (['CHART', 'ENTRY DATE', 'EXIT DATE', 'ENTRY (ET)', 'EXIT (ET)', 'ENTRY $', 'EXIT $', 'STRATEGY', 'SIDE', 'SIZE', 'PTS', 'P&L', 'DAY', 'CUM', 'LAT s']   # LAT s: owner 12-30, always drawn (a trade without a time says why)
            + (['EXPECTED $'] if nt['expected_usd'] else []) + (['TRACK ERR'] if nt['track_err_usd'] else [])
            + (['NT POINTS'] if nt['nt_points'] else []) + ['REASON'])


def _avg_slip(t):
    a, b = t.get('slip_entry_ps'), t.get('slip_exit_ps')
    a = None if a is None else abs(_to_float(a))
    b = None if b is None else abs(_to_float(b))
    if a is None and b is None:
        return None
    if a is None:
        return b
    if b is None:
        return a
    return (a + b) / 2


def tl_own_cells(t, run, has_nt):
    """The table's own columns: exit time, entry / exit price, running total, [NinjaTrader three], real P&L, slip a share."""
    xm = re.search(r'[ T](\d{2}:\d{2})', str(t.get('exit_ts') or ''))
    out = {'edt': mdy(t.get('entry_ts')), 'xdt': mdy(t.get('exit_ts')), 'out': xm.group(1) if xm else DASH,
           'epx': qe_money(t.get('entry_px')), 'xpx': qe_money(t.get('exit_px')), 'run': qe_money(run)}
    if has_nt:
        out['ntp'] = DASH if t.get('nt_points') is None else qe_num(t.get('nt_points'), 2)
        out['exp'] = DASH if t.get('expected_usd') is None else qe_money(t.get('expected_usd'))
        out['trk'] = DASH if t.get('track_err_usd') is None else qe_money(t.get('track_err_usd'))
    out['real'] = DASH if t.get('real_pnl') is None else qe_money(t.get('real_pnl'))
    sp = _avg_slip(t)
    out['slip'] = DASH if sp is None else qe_num(sp, 3)
    return out


def _tl_row_problems(r, t, ds, mode, run, has_nt):
    """What is wrong with one drawn row, as short phrases."""
    c = r.get('cells') or {}
    bad = []
    if r.get('qbday') != ds:
        bad.append('data-qbday %r, want %r' % (r.get('qbday'), ds))
    name = expected_leg_name(t).strip()
    if _plain(c.get('sym')) != name or r.get('legSpans') != 1:
        bad.append('strategy %r (%s name span), want %r' % (c.get('sym'), r.get('legSpans'), name))
    for k, want in (('side', tl_side_text(t)), ('size', tl_size_text(t)), ('pnl', signed(qe_pnl_of(t))), ('pts', tl_pts_text(t)),
                    ('time', tl_time_text(t, mode))):
        if c.get(k) != want:
            bad.append('%s %r, want %r' % (k, c.get(k), want))
    flags, why = c.get('strat') or '', tl_reason_want(t)
    if flags != why:
        bad.append('the REASON cell reads %r, want %r' % (flags, why))
    cv, want_cav = r.get('cav') or {}, row_cav_word(t)
    if (cv.get('w') or '') != want_cav or (want_cav and (cv.get('t') != want_cav or cv.get('cell') != 'sym' or cv.get('n') != 1)):
        bad.append('caveat word %r (text %r, in the %s cell, %s on the row), want %s' % (cv.get('w'), cv.get('t'), cv.get('cell'), cv.get('n'),
                                                                                     repr(want_cav) + ' under the strategy name' if want_cav else 'none'))
    if r.get('glyph') != row_key(t):
        bad.append('chart glyph %r, want %r' % (r.get('glyph'), row_key(t)))
    if mode == 'table':
        for k, want in tl_own_cells(t, run, has_nt).items():
            if k in ('real', 'slip'):   # in the trade panel only (owner 12-28, board 406)
                continue
            if k == 'run':
                want = signed(run)
            if c.get(k) != want:
                bad.append('%s %r, want %r' % (k, c.get(k), want))
    return bad


def _judge_tl_frame(tag, tl, doc, cutoff, fails, mode='list', chip='ALL', query='', shown=50, vp='laptop', theme='dark',
                    top_check=False, none_text=None, today=None):
    """One drawn frame against the fixture: the toolbar (count, LIST | TABLE, search, chips), a header for each close day with that day's
    signed net, the rows under it in order, every cell. Returns the rows the page should hold (None when there is no frame)."""
    if not tl or tl.get('frames') != 1 or not tl.get('mode'):
        fails.append('%s: the trade list is not drawn by the shared frame (frames on the page: %s, [data-lglist-frame="wb"] %s)'
                     % (tag, (tl or {}).get('frames'), 'there' if (tl or {}).get('mode') else 'missing'))
        return None
    if tl.get('mode') != mode:
        fails.append('%s: the frame is in %r mode, want %r' % (tag, tl.get('mode'), mode))
    if tl.get('oldSeg') or tl.get('oldRows'):
        fails.append('%s: the old trade list is still drawn beside the shared frame (%s old switch, %s old rows)'
                     % (tag, tl.get('oldSeg'), tl.get('oldRows')))
    rng = tl_range_rows(doc, cutoff)
    exp_all = tl_rows(doc, cutoff, chip, query)
    page = tl_page(exp_all, shown)
    closed_n = len(tl_range_rows(doc))
    want_count = '%d / %d trades' % (len(page), closed_n)
    if tl.get('count') != want_count:
        fails.append('%s: the count reads %r, want %r' % (tag, tl.get('count'), want_count))
    ch = tl.get('chips') or []
    pk = tl.get('picks') or []
    pick = chip if chip not in TL_CHIPS else None
    want_dip = any(re.match(r'^DIP', str(t.get('leg') or '')) for t in (doc.get('trades_all') or []))
    pks = [c for c in pk if c.get('k') != 'DIP'] if want_dip else pk
    if [c.get('k') for c in ch] != TL_CHIPS or [c.get('t') for c in ch] != TL_CHIPS:
        fails.append('%s: the chips read %r, want %r' % (tag, [c.get('t') for c in ch], TL_CHIPS))
    elif [c['k'] for c in ch if c.get('on')] != ['ALL' if pick else chip] or any((c.get('p') == 'true') != bool(c.get('on')) for c in ch):
        fails.append('%s: the chip pressed is %r (aria-pressed %r), want only %s' % (
            tag, [c['k'] for c in ch if c.get('on')], [c.get('p') for c in ch], 'ALL' if pick else chip))
    if not tl.get('fbtn') or [c.get('k') for c in pks] != TL_CHIP_KEYS[5:] or [_plain(c.get('t')) for c in pks] != TL_CHIP_LABELS[5:]:
        fails.append('%s: the one Filter button (%r) lists %r, want %r (the strategies with their run numbers and BOOK ONLY)'
                     % (tag, tl.get('fbtn'), [c.get('t') for c in pk], TL_CHIP_LABELS[5:]))
    elif [c['k'] for c in pk if c.get('on')] != ([pick] if pick else []) or bool(tl['fbtn'].get('on')) != bool(pick) \
            or _plain(tl['fbtn'].get('t')) != (dict(zip(TL_CHIP_KEYS, TL_CHIP_LABELS))[pick] if pick else 'ALL'):
        fails.append('%s: the Filter menu has %r ticked and its button reads %r, want %s' % (
            tag, [c['k'] for c in pk if c.get('on')], tl.get('fbtn'), pick or 'nothing ticked, ALL'))
    vw = tl.get('views') or []
    if [v.get('k') for v in vw] != ['list', 'table'] or [v['k'] for v in vw if v.get('on')] != [mode] \
            or [v.get('p') for v in vw] != [('true' if v['k'] == mode else 'false') for v in vw]:
        fails.append('%s: the LIST | TABLE switch reads %r, want %s pressed' % (tag, vw, mode.upper()))
    sb = tl.get('search') or {}
    if sb.get('id') != 'wb-search' or sb.get('val') != query:
        fails.append('%s: the search box is %r, want #wb-search holding %r' % (tag, sb, query))
    if not tl.get('csv'):
        fails.append('%s: no CSV button beside the count ([data-qeexportcsv])' % tag)
    want_more = ('%d more' % (len(exp_all) - len(page))) if len(exp_all) > len(page) else None   # LEDGER UI r2 step 1
    if tl.get('more') != want_more:
        fails.append('%s: SHOW MORE reads %r, want %r' % (tag, tl.get('more'), want_more))
    days_want = tl_days(page)
    days = tl.get('days') or []
    if not page:
        if days:
            fails.append('%s: the frame draws %d day headers for a list with no trade in it' % (tag, len(days)))
        if none_text and none_text not in (tl.get('noRows') or '') and none_text not in (tl.get('empty') or ''):
            fails.append('%s: the empty list says %r, want it to say %r' % (tag, _first(tl.get('noRows') or tl.get('empty'), 160), none_text))
        return page
    if [d.get('day') for d in days] != [d for d, _ in days_want]:
        fails.append('%s: the day headers are %r, want %r (the New York day each trade CLOSED, newest first)'
                     % (tag, [d.get('day') for d in days][:8], [d for d, _ in days_want][:8]))
        return page
    has_nt = tl_has_nt(rng)
    run = tl_running(rng)
    problems = []
    for dr, (ds, ts) in zip(days, days_want):
        net = _js_round(sum(qe_pnl_of(t) for t in ts) * 100) / 100.0
        if dr.get('net') != signed(net):
            fails.append('%s: the %s header says %r, its %d rows make %s' % (tag, ds, dr.get('net'), len(ts), signed(net)))
        if today and dr.get('label') != tl_day_label(ds, today):
            fails.append('%s: the %s header is labelled %r, want %r' % (tag, ds, dr.get('label'), tl_day_label(ds, today)))
        cls = 'lg-up' if net > 0 else ('lg-down' if net < 0 else 'lg-flat')
        if cls not in (dr.get('netCls') or '').split():
            fails.append('%s: the %s net is drawn as %r, want %s (%s)' % (tag, ds, dr.get('netCls'), cls, signed(net)))
        if dr.get('meta') != '%d trade%s' % (len(ts), '' if len(ts) == 1 else 's'):
            fails.append('%s: the %s header counts %r, want %d trade(s)' % (tag, ds, dr.get('meta'), len(ts)))
        got_ids = [r.get('id') for r in dr.get('rows') or []]
        if got_ids != [row_key(t) for t in ts]:
            fails.append('%s: the rows under %s are %r, want %r' % (tag, ds, [g[3:] for g in got_ids][:6], [row_key(t)[3:] for t in ts][:6]))
            continue
        for r, t in zip(dr['rows'], ts):
            for p in _tl_row_problems(r, t, ds, mode, run.get(row_key(t)), has_nt):
                problems.append('%s %s' % (row_key(t)[3:], p))
    for p in problems[:4]:
        fails.append('%s: a row is wrong -- %s' % (tag, p))
    if len(problems) > 4:
        fails.append('%s: ... and %d more row problems' % (tag, len(problems) - 4))
    if mode == 'table' and tl.get('heads') != tl_heads(has_nt):
        fails.append('%s: the table header reads %r, want %r (the common columns, then this board\'s own)' % (tag, tl.get('heads'), tl_heads(has_nt)))
    g = tl.get('geo') or {}
    want_vis = (TL_PHONE_CELLS if mode == 'table' else TL_PHONE_LIST_CELLS) if vp.startswith('phone') else (TL_COMMON_CELLS if mode == 'list' else None)
    if want_vis and (tl.get('vis') != want_vis or tl.get('visLast') != want_vis):
        fails.append('%s: a row draws the cells %r (last row %r), want %r%s' % (
            tag, tl.get('vis'), tl.get('visLast'), want_vis, ' (five on a phone)' if vp.startswith('phone') else ''))
    if tl.get('cavN') != sum(1 for t in page if row_caveat(t)):
        fails.append('%s: %s flagged-row marks drawn for %d flagged trades' % (tag, tl.get('cavN'), sum(1 for t in page if row_caveat(t))))
    elif vp.startswith('phone') and tl.get('cavShown') != tl.get('cavN'):
        fails.append('%s: the flagged-row marks are not drawn on a phone (%s of %s shown); the flags column is not one of its five cells'
                     % (tag, tl.get('cavShown'), tl.get('cavN')))
    elif vp == 'laptop' and tl.get('cavShown'):
        fails.append('%s: %s flagged-row marks drawn on a laptop beside the flags column' % (tag, tl.get('cavShown')))
    if theme == 'mono':
        col = tl.get('colors') or {}
        bad = [c for k in ('net', 'pnl', 'side') for c in col.get(k) or [] if not _grey(c)]
        if bad:
            fails.append('%s: the frame draws money or a side in colour under MONO (MONO has no hue): %s' % (tag, bad[:3]))
    if vp.startswith('phone'):
        if (g.get('docSW') or 0) > (g.get('iw') or 0) + 1:
            fails.append('%s: the page scrolls sideways on a phone (scrollWidth %s > window %s)' % (tag, g.get('docSW'), g.get('iw')))
        if top_check and mode == 'list':
            ft, hs = g.get('frameTop'), g.get('histTop')
            if ft is None or ft > TL_FRAME_TOP_MAX or ft > (g.get('vh') or 0):
                fails.append('%s: on a phone the trade list starts %s px under the top of the board, want %d or less (and inside the %s px '
                             'screen): the list top must not grow' % (tag, ft, TL_FRAME_TOP_MAX, g.get('vh')))
            elif hs is not None and ft - hs > 4:
                fails.append('%s: on a phone %d px of heading or padding sit between the top of the History section and the list'
                             % (tag, ft - hs))
    return page


def csv_name(scope=''):
    """The CSV's file name (review L5): the plain name for ALL with no chip and no search, else the range / chip / search after it."""
    return CSV_FILE if not scope else CSV_FILE[:-4] + '_' + scope + '.csv'


def csv_problems(tag, res, want_rows, scope=''):
    """The CSV the button saved against the trades it should hold: file name (with the list's scope), the columns it always had, one line a trade in
    list order."""
    out = []
    if not res:
        return ['%s: the CSV button saved nothing' % tag]
    if res.get('n') != csv_name(scope):
        out.append('%s: the file is %r, want %r (the file name says which trades it holds)' % (tag, res.get('n'), csv_name(scope)))
    import csv as _csv
    rows = list(_csv.reader(io.StringIO(res.get('t') or '', newline='')))
    if not rows or rows[0] != CSV_COLS:
        out.append('%s: the CSV columns are %r, want the %d it always had' % (tag, (rows[0] if rows else None), len(CSV_COLS)))
        return out
    body = [dict(zip(rows[0], r)) for r in rows[1:]]
    keys = ['QE:' + (r.get('trade_id') or '%s|%s|%s' % (r.get('leg'), r.get('entry_ts'), r.get('exit_ts'))) for r in body]
    if keys != [row_key(t) for t in want_rows]:
        if sorted(keys) == sorted(row_key(t) for t in want_rows):
            out.append("%s: the CSV holds the right %d trades in another order than the list shows them (it starts with %s, the list with %s)"
                       % (tag, len(keys), keys[0][3:], row_key(want_rows[0])[3:]))
        else:
            out.append('%s: the CSV holds %d trades (%s...), want %d (%s...)' % (
                tag, len(keys), ', '.join(k[3:] for k in keys[:2]), len(want_rows), ', '.join(row_key(t)[3:] for t in want_rows[:2])))
        return out
    for r, t in zip(body, want_rows):
        if r.get('pnl_record') != js_fixed(qe_pnl_of(t), 2) or r.get('close_day_ny') != (_close_day(t) or ''):
            out.append('%s: the CSV line for %s says P&L of record %r on %r, want %s on %s' % (
                tag, row_key(t)[3:], r.get('pnl_record'), r.get('close_day_ny'), js_fixed(qe_pnl_of(t), 2), _close_day(t)))
            break
    return out


# ---- LEDGER step 9 (2026-10-06): the shared trade panel a row opens on this board ----
PN_RUNS = [('laptop', 'glass'), ('laptop', 'paper'), ('laptop', 'mono'), ('phone', 'glass'), ('phone', 'paper'), ('phone', 'mono')]
PN_WIDTHS = [375, 600, 601, 700, 800, 1000, 1366]       # the widths named for the sideways-scroll check, and the 600 / 601 rule either side
PN_SLOTS = ['head', 'chart', 'numbers', 'notes', 'actions']
PN_DESTRUCTIVE = re.compile(r'DELETE|REMOVE|EDIT|SAVE|IGNORE|CLEAR', re.I)


def dur_str(secs):
    """index.html durStr on durationSecs: 49m 57s, 5m 9s, 1h 3m, 45s."""
    if secs is None or secs < 0:
        return DASH
    if secs < 60:
        return '%ds' % secs
    m, ss = divmod(secs, 60)
    if m < 60:
        return '%dm' % m + (' %ds' % ss if ss else '')
    h, mm = divmod(m, 60)
    return '%dh' % h + (' %dm' % mm if mm else '')


def _hold_secs(t):
    """Seconds between the entry and exit stamps (New York wall-clock strings, so a plain difference)."""
    import datetime as _dt
    try:
        a = _dt.datetime.strptime(str(t.get('entry_ts'))[:19], '%Y-%m-%d %H:%M:%S')
        b = _dt.datetime.strptime(str(t.get('exit_ts'))[:19], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        return None
    return int(round((b - a).total_seconds()))


def _fp_side(s):
    """One side of a trade's fill parity packed as 'bt|wb|fs|edge|dsg|slp|unx|why' (index.html qeFpSide): the Webull fill and its status."""
    if not isinstance(s, str):
        return None
    p = s.split('|')

    def n(i):
        return None if i >= len(p) or p[i] == '' else _to_float(p[i])
    return {'wb': n(1), 'fs': {'o': 'ok', 's': 'suspect'}.get(p[2] if len(p) > 2 else '', 'none')}


def _cls(v):
    return 'lg-flat' if v is None or v != v else ('lg-up' if v > 0 else ('lg-down' if v < 0 else 'lg-flat'))


def panel_when(t):
    en, ex = str(t.get('entry_ts') or ''), str(t.get('exit_ts') or '')
    return '%s \u00b7 %s \u2192 %s ET' % (en[:10], en[11:16] or '--', (ex[5:10] + ' ' if (ex and ex[:10] != en[:10]) else '') + (ex[11:16] or '--'))


def panel_rows_want(t, doc):
    """[(label, text, colour class or None)] the numbers slot must carry, in order, worked out here from the fixture."""
    rng = tl_range_rows(doc)
    own = tl_own_cells(t, tl_running(rng).get(row_key(t)), True)
    pnl = qe_pnl_of(t)
    fp = t.get('fp') if isinstance(t.get('fp'), dict) else None
    nt_mirror = str(t.get('signal_source') or '').lower() == 'ninjatrader'

    def fill(k):
        s = _fp_side(fp.get(k)) if (fp and not nt_mirror) else None
        return DASH if not s or s['wb'] is None else qe_money(s['wb']) + (' (looks wrong)' if s['fs'] == 'suspect' else '')
    src = str(t.get('pnl_record_src') or '')
    cov = 'none (order never sent)' if t.get('book_only') else {'webull': 'Webull both sides', 'part': 'Webull one side, book other',
                                                                'book': 'none (book prices)'}.get(src, DASH)
    bt, bk, real = _fin(t.get('pnl_backtest')), _fin(t.get('pnl')), _num(t.get('real_pnl'))
    sh = _num(t.get('shares'))
    rvb = None if bt is None else _js_round((pnl - bt) * 100) / 100
    fpd = fp if (fp and not nt_mirror) else None

    def usd(label, k):
        v = _fin(fpd.get(k)) if fpd else None
        return (label, DASH if v is None else signed(v), _cls(v))
    rows = [('SHARES', DASH if sh is None else '{:,}'.format(_js_round(sh)), None),
            ('NOTIONAL', qe_money(t.get('shadow_notional_usd')), None),
            ('ENTRY $', own['epx'], None), ('ENTRY FILL', fill('en'), None), ('EXIT $', own['xpx'], None), ('EXIT FILL', fill('ex'), None),
            ('HOLD', dur_str(_hold_secs(t)), None),
            ('P&L OF RECORD', '%s \u00b7 %s' % (signed(pnl), {'webull': 'Webull', 'part': 'of record'}.get(src, 'book')), _cls(pnl)),
            ('BACKTEST P&L', '%s \u00b7 %s' % (DASH, bt_why(t, doc)) if bt is None else signed(bt), _cls(bt)),
            ('RECORD vs BACKTEST', DASH if rvb is None else signed(rvb), _cls(rvb)),
            ('BOOK P&L', DASH if bk is None else signed(bk), _cls(bk)),
            usd('FILL GAP $', 'gap_usd'), usd('DESIGN GAP $', 'dsg_usd'), usd('SLIPPAGE + UNEXPLAINED $', 'exec_usd'),
            ('RUNNING', own['run'], None), ('REAL P&L', own['real'], _cls(real)), ('SLIP/SH', own['slip'], None), ('FILL COVERAGE', cov, None)]
    if any(t.get(k) is not None for k in ('nt_points', 'expected_usd', 'track_err_usd')):
        rows += [('NT POINTS', own['ntp'], None), ('EXPECTED $', own['exp'], None), ('TRACK ERR', own['trk'], None)]
    if t.get('nt_entry_ts') or t.get('nt_exit_ts') or t.get('latency_s') is not None:
        rows += [('NT ENTRY', fmt_et(t.get('nt_entry_ts')) if t.get('nt_entry_ts') else DASH, None),
                 ('NT EXIT', fmt_et(t.get('nt_exit_ts')) if t.get('nt_exit_ts') else DASH, None),
                 ('LATENCY', (qe_num(t.get('latency_s'), 2) + 's') if t.get('latency_s') is not None else DASH, None)]
    return rows


def _fp_cause_side(s):
    """One side of a trade's fp (packed 'bt|wb|fs|edge|dsg|slp|unx|why' or a dict) -> {edge, slp, unx, why}, None when absent."""
    if isinstance(s, str):
        p = s.split('|')
        g = lambda i: (_to_float(p[i]) if len(p) > i and p[i] != '' else None)
        return {'edge': g(3), 'slp': g(5) or 0.0, 'unx': g(6) or 0.0, 'why': p[7] if len(p) > 7 else ''}
    if isinstance(s, dict):
        return {'edge': _num(s.get('edge')), 'slp': _num(s.get('slp')) or 0.0, 'unx': _num(s.get('unx')) or 0.0, 'why': s.get('why') or ''}
    return None


# the FILLS vs BACKTEST line's reason on a flagged trade, by cause (api/qqq_exec.py's note order: worse, round trip when
# broker_parity.round_trip_check is on, odd)
FP_CAUSE_WORDS = {'worse': 'a Webull fill came out more than 15 cents a share worse than the backtest',
                  'tape': 'a Webull fill does not fit the tape',
                  'diverged': 'the resting Webull order filled where the backtest did not exit',
                  'rt': 'the two Webull fills together came out more than 15 cents a share worse',
                  'other': 'the box flagged this trade'}


def fp_cause_want(t, doc=None):
    """Why the box flagged this trade's fills: worse / rt / tape / diverged / other; None when it is not flagged."""
    fp = t.get('fp') if isinstance(t.get('fp'), dict) else None
    if not fp or not fp.get('flag'):
        return None
    comp = [x for x in (_fp_cause_side(fp.get('en')), _fp_cause_side(fp.get('ex'))) if x and x['edge'] is not None]
    if any(x['slp'] + x['unx'] < -0.15 - 1e-9 for x in comp):
        return 'worse'
    rt_on = bool(((doc or {}).get('broker_parity') or {}).get('round_trip_check'))
    if rt_on and len(comp) == 2 and sum(x['slp'] + x['unx'] for x in comp) < -0.15 - 1e-9:
        return 'rt'
    odd = [x for x in comp if abs(x['unx']) >= 0.00005]
    if odd:
        return 'diverged' if all(x['why'] == 'diverged' for x in odd) else 'tape'
    return 'other'


def bt_why(t, doc):
    """Why a trade has no backtest P&L (index.html, the panel's BACKTEST P&L dash): its exit side's code in words, else 'not on record'."""
    fp = t.get('fp') if isinstance(t.get('fp'), dict) else None
    ex, code = (fp or {}).get('ex'), ''
    if isinstance(ex, str):
        p = ex.split('|')
        code = p[7] if len(p) > 7 else ''
    elif isinstance(ex, dict):
        code = ex.get('why') or ''
    if not code or code == 'nofill':
        return 'not on record'
    return str(((doc.get('broker_parity') or {}).get('why_text') or {}).get(code) or code)


# three caveat trades get a Webull exit try that came back with each of these (the stub feeds it; panel_layer_problems judges its mark)
PN_OUTCOMES = ['NETTED', 'REFUSED', 'UNKNOWN']


def panel_pick(doc):
    """The trades the panel runs open: k1 = the newest (flagged), k2 = an older one a short page leaves out, hideChip hides k2, variety = one of
    each kind of caveat (book only, a failed fill check, EOD, a part-book price, NinjaTrader figures, a KEEL size, a note, a plain one)."""
    rows = tl_rows(doc)
    page = set(row_key(t) for t in tl_page(rows, TL_PAGE))
    rest = [t for t in rows if row_key(t) not in page]
    k2 = next((t for t in rest if t.get('trade_id') and tl_side_text(t) == 'LONG'), rest[0])

    def first(pred):
        return next((t for t in rows if pred(t)), None)
    cand = [rows[0], first(lambda t: t.get('book_only')), first(lambda t: t.get('broker_parity_ok') is False and not t.get('book_only')),
            first(lambda t: re.search('EOD', str(t.get('exit_reason') or '')) and t.get('trade_id')),
            first(lambda t: t.get('pnl_record_src') == 'part'),
            first(lambda t: any(t.get(k) is not None for k in ('nt_points', 'expected_usd', 'track_err_usd'))),
            first(lambda t: _fin(t.get('size')) not in (None, 1.0) and t.get('trade_id')),
            first(lambda t: t.get('note')),
            first(lambda t: t.get('pnl_record_src') == 'webull' and t.get('broker_parity_ok') is True and not re.search('EOD|BREAKER|KILL', str(t.get('exit_reason') or ''))),
            # no backtest P&L, and the box says why (the backtest has not exited this trade): the panel's dash carries those words
            first(lambda t: _fin(t.get('pnl_backtest')) is None and bt_why(t, doc) != 'not on record'),
            # a flagged trade whose cause is a fill that does not fit the tape (CHECK FILL): the FILLS vs BACKTEST line must say so, not '15 cents worse'
            first(lambda t: t.get('broker_parity_ok') is False and not t.get('book_only') and _fill_word(t) == OFF_TAPE_WORD)]
    seen, variety = set(), []
    for t in cand:
        if t is not None and row_key(t) not in seen:
            seen.add(row_key(t))
            variety.append(row_key(t))
    # three caveat trades (entry and exit on one day, so the stubbed day carries both) get an exit try that came back REFUSED / NETTED / UNKNOWN
    by_key = dict((row_key(t), t) for t in rows)
    same_day = [k for k in variety[1:] if str(by_key[k].get('entry_ts') or '')[:10] == str(by_key[k].get('exit_ts') or '')[:10]]
    outcomes = dict(zip(same_day, ['REFUSED', 'NETTED', 'UNKNOWN']))
    return {'k1': row_key(rows[0]), 'k2': row_key(k2), 'hideChip': 'SHORT' if tl_side_text(k2) == 'LONG' else 'LONG', 'variety': variety,
            'outcomes': outcomes}


def panel_problems(tag, o, t, doc):
    """What is wrong with one open panel read against its trade: header, caveat chips, numbers rows, notes, actions."""
    bad = []
    if o.get('trade') != row_key(t):
        bad.append('the panel is tied to %r, want %r' % (o.get('trade'), row_key(t)))
    if o.get('sym') != expected_leg_name(t).strip():
        bad.append('the header names %r, want %r (family + run number)' % (o.get('sym'), expected_leg_name(t).strip()))
    if o.get('side') != tl_side_text(t):
        bad.append('the side tag reads %r, want %s' % (o.get('side'), tl_side_text(t)))
    pnl = qe_pnl_of(t)
    if o.get('net') != signed(pnl):
        bad.append('the net reads %r, want %s (the P&L of record, signed)' % (o.get('net'), signed(pnl)))
    elif _cls(pnl) not in (o.get('netCls') or '').split():
        bad.append('the net is drawn with %r, want %s' % (o.get('netCls'), _cls(pnl)))
    if o.get('when') != panel_when(t):
        bad.append('the day and times read %r, want %r' % (o.get('when'), panel_when(t)))
    sh = _num(t.get('shares'))
    if sh is not None and ('%s sh' % '{:,}'.format(_js_round(sh))) not in (o.get('sub') or ''):
        bad.append('the header does not say %s sh (%r)' % ('{:,}'.format(_js_round(sh)), o.get('sub')))
    want = tl_flags_want(t)[1:]
    chips = o.get('chips') or []
    if len(chips) != len(want) or not all(any(a in chips for a in (w if isinstance(w, tuple) else (w,))) for w in want):
        bad.append('the caveat chips read %r, want %s' % (chips, ' + '.join('/'.join(w) if isinstance(w, tuple) else w for w in want) or 'none'))
    if o.get('slots') != PN_SLOTS:
        bad.append('the slots come in the order %r, want %r' % (o.get('slots'), PN_SLOTS))
    rows = panel_rows_want(t, doc)
    got = o.get('rows') or {}
    if list(got.keys()) != [r[0] for r in rows]:
        bad.append('the numbers rows are %r, want %r' % (list(got.keys()), [r[0] for r in rows]))
    else:
        for lab, txt, cls in rows:
            if got.get(lab) != txt:
                bad.append('%s reads %r, want %r' % (lab, got.get(lab), txt))
            elif cls and cls not in ((o.get('rowCls') or {}).get(lab) or '').split():
                bad.append('%s is drawn with %r, want %s' % (lab, (o.get('rowCls') or {}).get(lab), cls))
    fpx = t.get('fp') if isinstance(t.get('fp'), dict) else None
    if str(t.get('signal_source') or '').lower() == 'ninjatrader':
        fpx = None
    fh = o.get('fpHead')
    if fpx is None and fh is not None:
        bad.append('a FILLS vs BACKTEST line %r on a trade with no fill comparison' % (fh,))
    elif fpx is not None:
        flag = bool(fpx.get('flag'))
        if not fh or fh[0] != ('flagged' if flag else 'ok') or (('FLAGGED' in (fh[1] or '')) != flag):
            bad.append('the FILLS vs BACKTEST line reads %r, want it %s' % (fh, 'marked FLAGGED (the box flagged this trade)' if flag else 'without FLAGGED'))
        cause = fp_cause_want(t, doc)
        txt = (fh or ['', ''])[1] or ''
        if cause and FP_CAUSE_WORDS[cause] not in txt:
            bad.append('the FILLS vs BACKTEST line reads %r, want its reason %r (the cause the box flagged it for)' % (txt, FP_CAUSE_WORDS[cause]))
        if cause in ('tape', 'diverged', 'other') and '15 cents' in txt:
            bad.append("the FILLS vs BACKTEST line says the fills were over 15 cents a share worse on a trade flagged for another cause (%s): %r" % (cause, txt))
        if not flag and ' - ' in txt:
            bad.append('the FILLS vs BACKTEST line gives a flag reason on a trade the box did not flag: %r' % txt)
    n = o.get('notes') or ''
    if 'keeps no notes' not in n or 'read-only' not in n:
        bad.append('the notes slot does not say it is read-only and keeps no notes (%r)' % _first(n, 90))
    if o.get('editable'):
        bad.append('the panel holds %s editable control(s) (a box, a select): its notes are read-only' % o.get('editable'))
    r = str(t.get('exit_reason') or '')
    if 'EXIT REASON' not in n or (r and r not in n):
        bad.append('the notes lack the exit reason %r' % r)
    for w in want:
        if not any((a + ':') in n for a in (w if isinstance(w, tuple) else (w,))):
            bad.append('the notes do not spell out the flag %s in words' % ('/'.join(w) if isinstance(w, tuple) else w))
    if not want and 'FLAGS none' not in n:
        bad.append('the notes do not say there are no flags')
    keel = t.get('size') not in (None, '') and _fin(t.get('size')) not in (None, 1.0)
    if keel != ('SIZE (KEEL)' in n):
        bad.append('the KEEL size note is %s, want it %s' % ('there' if 'SIZE (KEEL)' in n else 'missing', 'there' if keel else 'absent'))
    if t.get('note') and (str(t['note'])[:30] not in n or 'NOTE' not in n):
        bad.append("the notes lack the trade's own note")
    pn = t.get('broker_parity_note') if str(t.get('signal_source') or '').lower() != 'ninjatrader' else t.get('parity_note')
    if pn and (str(pn)[:25] not in n or 'PARITY' not in n):
        bad.append('the notes lack the parity note %r' % _first(pn, 40))
    b = o.get('buttons') or []
    # w70 (73.1436): OPEN CANDLES first, OPEN IN TV second - exactly those two, nothing that changes the trade
    if (len(b) != 2 or 'OPEN CANDLES' not in b[0] or 'OPEN IN TV' not in b[1] or o.get('delBtn')
            or PN_DESTRUCTIVE.search(o.get('actionsText') or '')):
        bad.append('the actions slot holds %r (want OPEN CANDLES then OPEN IN TV, nothing that changes the trade)' % (b,))
    if not o.get('chartDrawn'):
        bad.append('the chart slot never drew the candles (%r)' % _first(o.get('chartText'), 80))
    if o.get('oldSheet'):
        bad.append('the board\'s old sheet is on the page beside the panel')
    return ['%s: %s' % (tag, x) for x in bad]


def panel_geo_problems(tag, o, sheet, base):
    """Where the open panel sits: a right-hand panel 440 wide and full height above 600 px, a bottom sheet at 600 and under; over the page, in <body>."""
    bad = []
    want_mode = 'sheet' if sheet else 'side'
    if o.get('mode') != want_mode:
        bad.append('the panel mode is %r, want %r (%s)' % (o.get('mode'), want_mode, 'a bottom sheet at 600 px and under, a right-hand panel above'))
    rc, vw, vh = o.get('rect') or {}, o.get('vw') or 0, o.get('vh') or 0
    if sheet:
        if not (rc.get('l') == 0 and rc.get('w') == vw and rc.get('b') == vh):
            bad.append('the sheet should be the full width on the bottom edge (left=%s width=%s bottom=%s, screen %sx%s)'
                       % (rc.get('l'), rc.get('w'), rc.get('b'), vw, vh))
        if (rc.get('h') or 0) > 0.9 * vh or (rc.get('t') or 0) < 0.1 * vh:
            bad.append('the sheet is %spx tall with its top at %spx on a %spx screen: it must leave a strip of page above it to tap (at most 90%%)'
                       % (rc.get('h'), rc.get('t'), vh))
    else:
        if not (abs((rc.get('r') or 0) - vw) <= 1 and abs((rc.get('h') or 0) - vh) <= 1 and rc.get('w') == 440):
            bad.append('the panel should be 440 px wide and the full height on the right (right=%s width=%s height=%s, screen %sx%s)'
                       % (rc.get('r'), rc.get('w'), rc.get('h'), vw, vh))
    if o.get('inApp'):
        bad.append('the panel is inside #app, which every redraw rebuilds: it must live in <body>')
    g = o.get('g') or {}
    if (g.get('sw') or 0) > (g.get('cw') or 0) + 1:
        bad.append('the page scrolls sideways while the panel is open (scrollWidth %s > %s)' % (g.get('sw'), g.get('cw')))
    if base and (abs((g.get('sw') or 0) - (base.get('sw') or 0)) > 1 or abs((g.get('sh') or 0) - (base.get('sh') or 0)) > 1):
        bad.append('opening the panel changed the page size from %sx%s to %sx%s (it must sit over the page)'
                   % (base.get('sw'), base.get('sh'), g.get('sw'), g.get('sh')))
    if o.get('bodyWide'):
        bad.append('the panel body scrolls sideways')
    return ['%s: %s' % (tag, x) for x in bad]


def _panel_room(tag, label, g, base, fails, size=True):
    """A page with no panel open: nothing of it left behind, the page exactly as big as before the first open (size=False: after the board was
    redrawn under another range and another tab, whose own height is not the panel's business), <body> holding the same elements."""
    g = g or {}
    if g.get('nodes'):
        fails.append('%s: %s - %s trade panel node(s) are still in the page (a closed panel must not be in it)' % (tag, label, g.get('nodes')))
    for k, nice in (('sw', 'width'), ('sh', 'height')):
        if size and (g.get(k) is None or base.get(k) is None or abs(g[k] - base[k]) > 1):
            fails.append('%s: %s - the page is %s px %s, it was %s before the panel opened (a closed panel takes room)' % (tag, label, g.get(k), nice, base.get(k)))
    if g.get('kids') != base.get('kids'):
        fails.append('%s: %s - <body> holds %r, it held %r before the panel opened' % (tag, label, g.get('kids'), base.get('kids')))


def _judge_tl_panel(tag, res, doc, cs, fails):
    """One trade panel run (a laptop or a phone, one theme): open from a row, Esc, outside, the button, the glyph, a redraw, paging / search / chip /
    LIST | TABLE, each kind of caveat, the trade leaving the rows and the viewer leaving the board."""
    vp, theme = cs['vp'], cs['theme']
    sheet = vp == 'phone'
    pn = cs['pn']
    st, base = res.get('steps') or {}, res.get('base') or {}
    by_key = dict((row_key(t), t) for t in doc.get('trades_all') or [])
    t1, t2 = by_key[pn['k1']], by_key[pn['k2']]
    for name, s in list(st.items()) + [('variety ' + k[3:30], v) for k, v in (res.get('variety') or {}).items()]:
        if (s or {}).get('threw'):
            fails.append('%s, %s: the probe step threw -- %s' % (tag, name, _first(s['threw'])))
    if base.get('nodes'):
        fails.append('%s: the panel is in the page before anything was opened (%s node(s))' % (tag, base.get('nodes')))
    # -- open
    o = st.get('open') or {}
    rd = o.get('read')
    if not o.get('clicked') or not rd:
        fails.append('%s: a tap on the row of %s did not open the trade panel (row found=%s)' % (tag, pn['k1'], o.get('clicked')))
        return
    fails.extend(panel_problems('%s, open' % tag, rd, t1, doc))
    fails.extend(panel_layer_problems('%s, open' % tag, rd))
    if not (rd.get('fed') or {}).get('entry'):
        fails.append("%s: the probe's own case is wrong: the stub's bars do not hold the newest trade's entry, so no candle layer can be judged" % tag)
    fails.extend(panel_geo_problems('%s, open' % tag, rd, sheet, base))
    if rd.get('role') != 'dialog' or rd.get('modal') != 'true':
        fails.append('%s: the panel is not marked role=dialog aria-modal=true (%r, %r)' % (tag, rd.get('role'), rd.get('modal')))
    if not rd.get('focusIn'):
        fails.append('%s: focus did not move into the panel when it opened' % tag)
    if not o.get('drew'):
        fails.append('%s: the chart in the panel never drew an <svg> (the candles were stubbed)' % tag)
    if not o.get('hasOpen'):
        fails.append('%s: the panel has no OPEN CANDLES button' % tag)
    if sheet:
        if o.get('hasExpand') or 'wider screen' not in (rd.get('chartText') or ''):
            fails.append('%s: the phone chart shows EXPAND or lacks the wider-screen hint (the full viewer is not for a phone): %r'
                         % (tag, _first(rd.get('chartText'), 120)))
    elif not o.get('hasExpand'):
        fails.append('%s: the laptop chart has no EXPAND button' % tag)
    for what, got in (('EXPAND', o.get('expandOpened')), ('OPEN CANDLES', o.get('openOpened'))):
        if what == 'EXPAND' and sheet:
            continue
        if len(got or []) != 1 or got[0].get('no') != pn['k1'] or not got[0].get('has'):
            fails.append('%s: %s did not open the full candle viewer for this trade, stepping through the list rows (%r)' % (tag, what, got))
    if not o.get('stillOpen'):
        fails.append('%s: the panel closed when the candle viewer was asked for' % tag)
    if theme == 'mono':
        hue = rd.get('hue') or {}
        if (hue.get('checked') or 0) < 60:
            fails.append('%s: the MONO hue scan read only %s colours - it did not run' % (tag, hue.get('checked')))
        if hue.get('bad'):
            fails.append('%s: the panel carries a hue in MONO: %s' % (tag, '; '.join(hue['bad'])))
    # -- Esc
    e = st.get('esc') or {}
    if not e.get('closed'):
        fails.append('%s: Escape did not close the trade panel' % tag)
    _panel_room(tag, 'after Escape', e.get('g'), base, fails)
    if e.get('key') is not None:
        fails.append('%s: the board still holds %r as the open trade after Escape' % (tag, e.get('key')))
    # -- a tap outside, a tap inside
    s = st.get('outside') or {}
    if not s.get('clicked') or not s.get('opened'):
        fails.append('%s: the panel did not open for the outside-tap test' % tag)
    elif s.get('hit') != 'layer':
        fails.append('%s: the point tapped outside the panel lands on %r, not on the dimmed page' % (tag, s.get('hit')))
    else:
        if not s.get('keptOnInside'):
            fails.append('%s: a tap inside the panel closed it' % tag)
        if s.get('open'):
            fails.append('%s: a tap on the dimmed page outside the panel did not close it' % tag)
        _panel_room(tag, 'after a tap outside', s.get('g'), base, fails)
    # -- the close button
    s = st.get('button') or {}
    if not s.get('btn'):
        fails.append('%s: the panel has no close button' % tag)
    elif s.get('open'):
        fails.append('%s: the close button did not close the panel' % tag)
    _panel_room(tag, 'after the close button', s.get('g'), base, fails)
    # -- a Webull attempt netted against another leg: its diamond and its legend rows (the stub feeds outcome NETTED)
    nt = st.get('netted') or {}
    if not nt.get('clicked') or not nt.get('read'):
        fails.append('%s: the panel did not open for the netted-attempt case (row found=%s)' % (tag, nt.get('clicked')))
    else:
        fails.extend(panel_layer_problems('%s, a netted Webull attempt' % tag, nt['read'], netted=True))
        if not (nt['read'].get('fed') or {}).get('entry'):
            fails.append("%s: the probe's own case is wrong: no entry on the netted case's bars, so no diamond can be judged" % tag)
    # -- the chart glyph opens the candles and not the panel
    gl = st.get('glyph') or {}
    gt = by_key.get(gl.get('key'))
    if gt is None or len(gl.get('opened') or []) != 1 or gl['opened'][0].get('no') != gl.get('key') or gl.get('panel') or gl.get('keyState') is not None:
        fails.append('%s: a tap on a row\'s chart glyph must open the candles for that trade and not the panel (%r)' % (tag, gl))
    if pn.get('heavy'):
        # -- a redraw every few seconds: the same panel, the same trade, nothing rewritten, the scroll kept
        rr = st.get('redraw') or {}
        if not rr.get('canScroll'):
            fails.append("%s: the probe's own redraw case is wrong: the panel body cannot scroll, so the scroll check proves nothing" % tag)
        if not rr.get('same') or not rr.get('marked') or not rr.get('slotsKept'):
            fails.append('%s: a redraw of the board replaced the open panel or one of its slots (same panel node %s, panel %s, slots %s): it must be '
                         'refreshed in place' % (tag, rr.get('same'), rr.get('marked'), rr.get('slotsKept')))
        if rr.get('mutN'):
            fails.append('%s: a redraw of the board rewrote %s thing(s) inside the open panel (%s): it flickers' % (tag, rr.get('mutN'), ', '.join(rr.get('muts') or [])))
        if rr.get('canScroll') and abs((rr.get('top1') or 0) - (rr.get('top0') or 0)) > 2:
            fails.append('%s: a redraw moved the panel scroll from %s to %s' % (tag, rr.get('top0'), rr.get('top1')))
        want1 = {'trade': pn['k1'], 'sym': expected_leg_name(t1).strip(), 'side': tl_side_text(t1), 'net': signed(qe_pnl_of(t1))}
        for what in ('before', 'after'):
            got = rr.get(what)
            if not got or any(got.get(k) != v for k, v in want1.items() if k in got) or not got.get('trade'):
                fails.append('%s: %s the redraws the panel reads %r, want %r' % (tag, what, got, want1))
        if not rr.get('textSame') or not rr.get('drawn'):
            fails.append('%s: the panel changed its content or lost its chart over a redraw that changed nothing about the trade (text same %s, chart %s)'
                         % (tag, rr.get('textSame'), rr.get('drawn')))
        # -- paging, search, chip, LIST | TABLE: the open trade (an old one a short page leaves out) stays
        sv = st.get('survive') or {}
        want2 = {'trade': pn['k2'], 'sym': expected_leg_name(t2).strip(), 'side': tl_side_text(t2), 'net': signed(qe_pnl_of(t2))}
        if not sv.get('k2Row') or (sv.get('paged') or {}).get('onPage') is not False or (sv.get('chip') or {}).get('rowOn') is not False:
            fails.append("%s: the probe's own paging case is wrong (row of %s on the full page %s, on the short page %s, behind the %s chip %s)"
                         % (tag, pn['k2'], sv.get('k2Row'), (sv.get('paged') or {}).get('onPage'), pn['hideChip'], (sv.get('chip') or {}).get('rowOn')))
        if not sv.get('openDrawn'):
            fails.append('%s: the chart of a trade the list does not show right now never drew in the panel' % tag)
        if (sv.get('zzzz') or {}).get('rows') != 0:
            fails.append("%s: the probe's own search case is wrong: 'zzzz' left %s rows" % (tag, (sv.get('zzzz') or {}).get('rows')))
        for what, key in (('opened', 'open'), ('SHOW MORE shortened the page', 'paged'), ('SHOW MORE was tapped', 'more'),
                          ('a search that matches nothing', 'zzzz'), ('the search was cleared', 'cleared'), ('a search for noise', 'noise'),
                          ('a chip that hides it', 'chip'), ('the LIST turned into the TABLE', 'table'), ('the TABLE went back to the LIST', 'list')):
            sn = sv.get(key)
            got = sn if key == 'open' else ((sn or {}).get('snap'))
            if not got:
                fails.append('%s: the open trade panel is gone after %s (it must stay on its trade)' % (tag, what))
            elif got != want2:
                fails.append('%s: after %s the panel shows %r, want %r' % (tag, what, got, want2))
        if sv.get('sheet'):
            fails.append("%s: the board's old sheet opened while the trade panel was used" % tag)
        if (sv.get('table') or {}).get('mode') != 'table':
            fails.append("%s: the probe's own LIST | TABLE case is wrong (mode %r)" % (tag, (sv.get('table') or {}).get('mode')))
    # -- each kind of caveat
    vs = res.get('variety') or {}
    if len(vs) < 6:
        fails.append("%s: the probe's own caveat cases are wrong: only %d kinds of trade found in the fixture" % (tag, len(vs)))
    if sorted((pn.get('outcomes') or {}).values()) != PN_OUTCOMES:
        fails.append("%s: the probe's own outcome cases are wrong: %r" % (tag, pn.get('outcomes')))
    for k, v in vs.items():
        t = by_key.get(k)
        if t is None or not (v or {}).get('read'):
            fails.append('%s: the panel did not open for %s (%s)' % (tag, k[3:], 'row found' if (v or {}).get('clicked') else 'no row'))
            continue
        fails.extend(panel_problems('%s, %s' % (tag, k[3:40]), v['read'], t, doc))
        fails.extend(panel_layer_problems('%s, %s' % (tag, k[3:40]), v['read']))
        oc = (pn.get('outcomes') or {}).get(k)
        if ((v['read'].get('fed') or {}).get('outcome') or None) != (oc or None):
            fails.append("%s, %s: the probe's own case is wrong: the stub fed the Webull exit outcome %r, the case wants %r"
                         % (tag, k[3:40], (v['read'].get('fed') or {}).get('outcome'), oc))
        if theme == 'mono' and v['read'].get('hue'):
            hue = v['read']['hue']
            if hue.get('bad'):
                fails.append('%s, %s: the panel carries a hue in MONO: %s' % (tag, k[3:40], '; '.join(hue['bad'])))
    bo = next((by_key[k] for k in vs if by_key.get(k) and by_key[k].get('book_only')), None)
    if bo is None or 'BOOK ONLY' not in ((vs.get(row_key(bo)) or {}).get('read') or {}).get('chips', []):
        fails.append('%s: the panel of a book-only trade does not carry the BOOK ONLY chip (%r)' % (tag, ((vs.get(row_key(bo)) or {}).get('read') or {}).get('chips') if bo else 'no such trade'))
    if not any(by_key[k].get('nt_points') is not None for k in vs if by_key.get(k)):
        fails.append("%s: the probe's own case is wrong: no trade with NinjaTrader figures was opened" % tag)
    # -- the trade leaves the rows; the viewer leaves the board
    if pn.get('heavy'):
        gn = st.get('gone') or {}
        if not gn.get('opened') or not gn.get('closed') or gn.get('key') is not None:
            fails.append('%s: the panel stayed open after its trade left the board rows (another range): opened %s, closed %s, state %r'
                         % (tag, gn.get('opened'), gn.get('closed'), gn.get('key')))
        if not gn.get('back'):
            fails.append('%s: a trade panel is on the page after the range went back to ALL' % tag)
        lv = st.get('leave') or {}
        if not lv.get('opened') or not lv.get('closed') or lv.get('key') is not None:
            fails.append('%s: the panel stayed on the page after the viewer left the board: opened %s, closed %s, state %r'
                         % (tag, lv.get('opened'), lv.get('closed'), lv.get('key')))
        if not lv.get('back') or not lv.get('rows'):
            fails.append('%s: coming back to the board did not draw it again clean (panel %s, rows %s)' % (tag, not lv.get('back'), lv.get('rows')))
    _panel_room(tag, 'at the end', res.get('end'), base, fails, size=not pn.get('heavy'))


def _judge_tl_pwidth(tag, res, cs, fails):
    """The panel open and closed at every width: the page never scrolls sideways, a sheet at 600 and under, a right-hand panel above."""
    for mode in ('list', 'table'):
        for w in PN_WIDTHS:
            r = (res.get('w') or {}).get('%d%s' % (w, mode)) or {}
            t = '%s [%s, %d px]' % (tag, mode.upper(), w)
            o = r.get('open')
            if not r.get('clicked') or not o:
                fails.append('%s: a tap on a row did not open the panel' % t)
                continue
            if o.get('vw') != w or r.get('mode') != mode:
                fails.append('%s: the page is not measured (window %s, %s mode)' % (t, o.get('vw'), r.get('mode')))
                continue
            base = r.get('base') or {}
            if (base.get('sw') or 0) > (base.get('cw') or 0) + 1:
                fails.append('%s: the page scrolls sideways with the panel closed (scrollWidth %s > %s)' % (t, base.get('sw'), base.get('cw')))
            fails.extend(panel_geo_problems(t, o, w <= 600, base))
            if not r.get('shut'):
                fails.append('%s: Escape did not close the panel' % t)
            _panel_room(t, 'closed again', r.get('after'), base, fails)


def _judge_tl_main(tag, res, doc, fails):
    """The laptop run: every chip, a typed search (focus and caret kept), the sheet for the tapped trade (after a chip, after a search then
    clear, after a redraw, from the table), the chart glyph, SHOW MORE, LIST | TABLE remembered, the CSV, a calendar tap past a chip."""
    def J(sub, tl, **kw):
        return _judge_tl_frame('%s [%s]' % (tag, sub), tl, doc, None, fails, today=TL_TODAY, **kw)
    allrows = tl_rows(doc)
    all_keys = [row_key(t) for t in allrows]
    J('first draw', res.get('start'))
    for k in TL_CHIP_KEYS:
        tl = (res.get('chips') or {}).get(k)
        n = len(tl_rows(doc, None, k))
        if tl is None:
            fails.append('%s: the %s chip is not on the page' % (tag, k))
            continue
        if k != 'ALL' and n == 0:
            # a live leg the fixture has no trades for (NOISE #555 / #545 joined the roster 2026-11-23): its chip
            #   is real and must filter to an empty list, not be called a broken case.
            if (tl.get('rows') or []) or (tl.get('days') or []):
                fails.append('%s: the %s chip leaves %r in the list, but the fixture has no trade for that leg'
                             % (tag, k, tl.get('rows')))
            continue
        if k != 'ALL' and not 0 < n < len(allrows):
            fails.append("%s: the probe's own case is wrong: the %s chip leaves %d of %d trades" % (tag, k, n, len(allrows)))
        J('chip ' + k, tl, chip=k)
    for txt, got in zip(['o', 'or', 'orb'], res.get('typed') or []):
        if not got.get('focus') or got.get('val') != txt or got.get('sel') != [len(txt), len(txt)]:
            fails.append('%s: after typing %r the search box has focus %s, text %r, caret %s -- it must keep its focus and caret across the '
                         'redraw' % (tag, txt, got.get('focus'), got.get('val'), got.get('sel')))
    if len(res.get('typed') or []) != 3:
        fails.append('%s: the typing step did not run' % tag)
    dk = res.get('doneKept') or {}
    if dk.get('focus') is not False or dk.get('hold'):
        fails.append('%s: after the viewer left the search box (a blur outside any redraw: the phone keyboard\'s Done) the next redraw took the '
                     'focus back into it (%s)' % (tag, dk))
    rt = res.get('retyped') or {}
    if not rt.get('focus') or rt.get('val') != 'o':
        fails.append('%s: typing again after leaving the box did not keep its focus (%s)' % (tag, rt))
    for q in ('orb', 'noise'):
        n = len(tl_rows(doc, None, 'ALL', q))
        if not 0 < n < len(allrows):
            fails.append("%s: the probe's own case is wrong: searching %r leaves %d of %d trades" % (tag, q, n, len(allrows)))
    J('search orb', res.get('search'), query='orb')
    J('search noise', res.get('searchNoise'), query='noise')
    if (res.get('cleared') or {}).get('rows') != all_keys or (res.get('cleared') or {}).get('query'):
        fails.append('%s: clearing the search did not bring every trade back (%s rows, query %r)'
                     % (tag, len((res.get('cleared') or {}).get('rows') or []), (res.get('cleared') or {}).get('query')))
    by_key = dict((row_key(t), t) for t in doc.get('trades_all') or [])
    for what, sh in (('after the SHORT chip', res.get('sheet1')), ('after a search and clear', res.get('sheet2')), ('from the table', res.get('sheet3'))):
        t = by_key.get((sh or {}).get('key'))
        if t is None:
            fails.append('%s: the trade panel step %s tapped no trade of the fixture (%r)' % (tag, what, sh))
            continue
        now = sh.get('now') or {}
        want = {'trade': row_key(t), 'sym': expected_leg_name(t).strip(), 'side': tl_side_text(t), 'net': signed(qe_pnl_of(t)), 'when': panel_when(t)}
        if now != want:
            fails.append('%s: a tap on the row for %s %s opened the trade panel %r, want %r (the panel follows the trade, not the row number)'
                         % (tag, row_key(t)[3:], what, now, want))
        if sh.get('closed') is False:
            fails.append('%s: the trade panel %s did not close' % (tag, what))
    s2 = res.get('sheet2') or {}
    if not s2.get('now') or s2.get('afterRender') != s2.get('now'):
        fails.append('%s: a redraw while the trade panel was open moved it from %r to %r' % (tag, s2.get('now'), s2.get('afterRender')))
    if not s2.get('escClosed'):
        fails.append('%s: Escape did not close the trade panel' % tag)
    gl = res.get('glyph') or {}
    gt = by_key.get(gl.get('key'))
    if gt is None or (gl.get('opened') or {}).get('no') != gl.get('key') \
            or not str((gl.get('opened') or {}).get('label') or '').startswith(expected_leg_name(gt).strip()) or gl.get('sheet'):
        fails.append('%s: a tap on a row\'s chart glyph did not open the candles for that trade (and only them): %r' % (tag, gl))
    pg = tl_page(allrows, TL_PAGE)
    if not TL_PAGE < len(pg) < len(allrows):
        fails.append("%s: the probe's own SHOW MORE case is wrong (%d of %d rows on a first page of %d: the cut must land inside a day, "
                     "or the day-split check proves nothing)" % (tag, len(pg), len(allrows), TL_PAGE))
    J('SHOW MORE, first page', res.get('page'), shown=TL_PAGE)
    J('SHOW MORE, after a tap', res.get('afterMore'), shown=TL_PAGE + 50)
    if res.get('shownState') != TL_PAGE + 50:
        fails.append('%s: a tap on SHOW MORE moved the page from %d to %r, want %d' % (tag, TL_PAGE, res.get('shownState'), TL_PAGE + 50))
    J('TABLE', res.get('table'), mode='table')
    if res.get('tableStored') != 'table':
        fails.append('%s: choosing TABLE was not stored for this board (el_lg_view_wb is %r)' % (tag, res.get('tableStored')))
    if res.get('reloadMode') != 'table':
        fails.append('%s: a page that comes back finds the list in %r mode, want the TABLE the viewer chose' % (tag, res.get('reloadMode')))
    J('LIST again', res.get('listAgain'))
    if res.get('listStored') != 'list':
        fails.append('%s: choosing LIST again was not stored (el_lg_view_wb is %r)' % (tag, res.get('listStored')))
    fails.extend(csv_problems('%s [CSV, every trade]' % tag, res.get('csvAll'), allrows))
    fails.extend(csv_problems('%s [CSV, SHOW MORE page open: every trade the list matches]' % tag, res.get('csvPage'), allrows))
    longs = tl_rows(doc, None, 'LONG')
    fails.extend(csv_problems('%s [CSV, LONG chip]' % tag, res.get('csvLong'), longs, 'LONG'))
    if len(res.get('longRows') or []) != len(longs):
        fails.append('%s: the LONG chip shows %d rows, want %d' % (tag, len(res.get('longRows') or []), len(longs)))
    orbs = tl_rows(doc, None, 'ALL', 'orb')
    fails.extend(csv_problems('%s [CSV, search orb]' % tag, res.get('csvOrb'), orbs, 'search-orb'))
    w1l = tl_rows(doc, _cutoff('1W', TL_TODAY), 'LONG')
    fails.extend(csv_problems('%s [CSV, 1W range + LONG chip]' % tag, res.get('csv1wLong'), w1l, '1W_LONG'))
    if len(res.get('w1LongRows') or []) != len(w1l):
        fails.append('%s: 1W + LONG shows %d rows, want %d' % (tag, len(res.get('w1LongRows') or []), len(w1l)))
    if len(res.get('orbRows') or []) != len(orbs):
        fails.append('%s: the search "orb" shows %d rows, want %d' % (tag, len(res.get('orbRows') or []), len(orbs)))
    ct = res.get('calTap') or {}
    if not ct.get('had') or ct.get('rowBefore'):
        fails.append("%s: the probe's own calendar case is wrong (day cell %s, its row on the page behind the SHORT chip: %s)"
                     % (tag, ct.get('had'), ct.get('rowBefore')))
    elif ct.get('active') != ['ALL'] or ct.get('query') or not ct.get('rowAfter'):
        fails.append('%s: a calendar tap on a day the SHORT chip hid did not clear the chip and land on that day (chip %r, search %r, '
                     'row on the page: %s)' % (tag, ct.get('active'), ct.get('query'), ct.get('rowAfter')))
    nn = res.get('none') or {}
    if nn.get('rows') or 'No trades match' not in (nn.get('empty') or '') or nn.get('count') != '0 / %d trades' % len(allrows):
        fails.append('%s: a search that matches nothing reads %r / %r with %d rows, want "No trades match this search or chip" and 0 / %d'
                     % (tag, nn.get('empty'), nn.get('count'), len(nn.get('rows') or []), len(allrows)))
    nc = res.get('noneCleared') or {}
    if nc.get('rows') != all_keys or nc.get('query') or nc.get('active') != ['ALL']:
        fails.append('%s: the clear link did not bring every trade back (%s rows, search %r, chip %r)'
                     % (tag, len(nc.get('rows') or []), nc.get('query'), nc.get('active')))


def _judge_tl_zero(tag, res, doc, fails):
    """A $0 trade is neither a win nor a loss: WINS and LOSSES leave it out, ALL keeps it."""
    zero = [t for t in tl_range_rows(doc) if qe_pnl_of(t) == 0]
    if len(zero) != 1:
        fails.append("%s: the probe's own case is wrong: %d $0 trades" % (tag, len(zero)))
        return
    zk = row_key(zero[0])
    for sub, key, chip, want_in in (('first draw', 'start', 'ALL', True), ('WINS', 'wins', 'WINS', False), ('LOSSES', 'losses', 'LOSSES', False),
                                    ('ALL', 'all', 'ALL', True)):
        tl = res.get(key)
        _judge_tl_frame('%s [%s]' % (tag, sub), tl, doc, None, fails, chip=chip, today=TL_TODAY)
        ids = [r.get('id') for d in ((tl or {}).get('days') or []) for r in d.get('rows') or []]
        if (zk in ids) != want_in:
            fails.append('%s [%s]: the $0 trade %s the list (a $0 trade is neither a win nor a loss)'
                         % (tag, sub, 'is missing from' if want_in else 'is in'))


def _judge_tl_shadow(tag, res, fixture, doc, fails):
    """A shadow row closed today, and the box's shadow_trades block beside it: none of their trades is in the list, the count, a day
    net or the CSV."""
    shadow = [t for t in doc.get('trades_all') or [] if _is_shadow(t)]
    if len(shadow) != 1:
        fails.append("%s: the probe's own case is wrong: %d shadow rows" % (tag, len(shadow)))
        return
    sk = row_key(shadow[0])
    plain = [row_key(t) for t in tl_rows(fixture)]
    for sub, key, mode in (('list', 'start', 'list'), ('table', 'table', 'table')):
        tl = res.get(key)
        _judge_tl_frame('%s [%s]' % (tag, sub), tl, doc, None, fails, mode=mode, today=TL_TODAY)
        ids = [r.get('id') for d in ((tl or {}).get('days') or []) for r in d.get('rows') or []]
        if sk in ids or ids != plain:
            fails.append('%s [%s]: the list holds %d trades%s, want the fixture\'s %d without the shadow row'
                         % (tag, sub, len(ids), ' (the shadow row among them)' if sk in ids else '', len(plain)))
    fails.extend(csv_problems('%s [CSV]' % tag, res.get('csv'), tl_rows(doc)))
    if sk[3:] in ((res.get('csv') or {}).get('t') or ''):
        fails.append('%s [CSV]: the shadow row is in the CSV' % tag)
    live_ids = set(str(t.get('trade_id')) for t in fixture.get('trades_all') or [] if t.get('trade_id'))
    blk = [str(t.get('trade_id')) for t in ((doc.get('shadow_trades') or {}).get('trades') or []) if t.get('trade_id')]
    if not blk:
        fails.append("%s: the probe's own case is wrong: the doc carries no shadow_trades block" % tag)
    got = [x for x in blk if x not in live_ids and x in ((res.get('csv') or {}).get('t') or '')]
    if got:
        fails.append('%s [CSV]: trades of the shadow_trades block are in the CSV: %s' % (tag, got[:3]))


def _judge_tl_overnight(tag, res, doc, fails):
    """A trade that entered on a Friday and closed on the Monday sits under the Monday header, with its entry date on the row."""
    ov = [t for t in tl_range_rows(doc) if (_close_day(t) or '') != str(t.get('entry_ts') or '')[:10]]
    if len(ov) != 1:
        fails.append("%s: the probe's own case is wrong: %d trades closed on a later day than they entered" % (tag, len(ov)))
        return
    ok = row_key(ov[0])
    for sub, key, mode in (('list', 'start', 'list'), ('table', 'table', 'table')):
        tl = res.get(key)
        _judge_tl_frame('%s [%s]' % (tag, sub), tl, doc, None, fails, mode=mode, today=TL_TODAY)
        under = [d.get('day') for d in ((tl or {}).get('days') or []) for r in d.get('rows') or [] if r.get('id') == ok]
        if under != [_close_day(ov[0])]:
            fails.append('%s [%s]: the weekend trade sits under %r, want its close day %s' % (tag, sub, under, _close_day(ov[0])))


def _judge_tl_phone(tag, res, doc, vp, theme, fails):
    """A phone: five cells a row in the LIST and the TABLE, the flagged-row mark, the list top, no sideways page."""
    for mode in ('list', 'table'):
        _judge_tl_frame('%s [%s]' % (tag, mode.upper()), res.get(mode), doc, None, fails, mode=mode, vp=vp, theme=theme, top_check=True,
                        today=TL_TODAY)


def _judge_tl_width(tag, res, fails):
    """At every width the page is never wider than the window, in the LIST and in the TABLE; in the LIST no row is wider than its box and no
    strategy name is cut."""
    for mode in ('list', 'table'):
        for w in TL_WIDTHS:
            r = (res.get(mode) or {}).get(str(w)) or {}
            t = '%s [%s, %d px]' % (tag, mode.upper(), w)
            if r.get('iw') != w or r.get('mode') != mode or not r.get('rows'):
                fails.append('%s: the frame is not measured (window %s, %s mode, %s rows)' % (t, r.get('iw'), r.get('mode'), r.get('rows')))
                continue
            if (r.get('docSW') or 0) > (r.get('iw') or 0):
                fails.append('%s: the page scrolls sideways (scrollWidth %s > window %s; sticking out: %s)'
                             % (t, r.get('docSW'), r.get('iw'), ', '.join(r.get('wide') or []) or '?'))
            if mode == 'list' and r.get('rowsOver'):
                fails.append('%s: %s rows are wider than their box (by up to %s px)' % (t, r.get('rowsOver'), r.get('worst')))
            if mode == 'list' and r.get('symClip'):
                fails.append('%s: %s strategy names are cut off' % (t, r.get('symClip')))
            n, shown = r.get('cav') or [0, 0]
            if n and (r.get('frameW') or 0) <= 0:
                fails.append('%s: the list box was not measured (%r)' % (t, r.get('frameW')))
            elif n and shown != (n if r['frameW'] <= TL_CAV_BOX else 0):
                fails.append('%s: %s of %s flagged-row marks are drawn in a list box %s px wide (they show up to %d px)' % (t, shown, n, r.get('frameW'), TL_CAV_BOX))


def _tl_cases(fixture):
    """The runs on the trade list: name, scenario, doc (None = the fixture), viewport, theme, today, [width, height]."""
    def c(name, scen, doc=None, vp='laptop', th='dark', wh=None):
        return {'name': name, 'scen': scen, 'doc': doc, 'vp': vp, 'theme': th, 'today': TL_TODAY, 'wh': wh}
    out = [c('laptop 1366x768', 'main'),
           c('a $0 trade', 'zero', _zero_doc(fixture)),
           c('a shadow row closed today', 'shadow', _shadow_both_doc(fixture)),
           c('a trade held over a weekend', 'overnight', _overnight_doc(fixture)),
           c('phone 375x812', 'phone', vp='phone'),
           c('phone 390x844 MONO', 'phone', vp='phone390', th='mono')]
    w0 = c('widths %d to %d' % (TL_WIDTHS[0], TL_WIDTHS[-1]), 'width', wh=[TL_WIDTHS[0], 812])
    w0['widths'] = [[w, 812 if w < 700 else 900] for w in TL_WIDTHS]
    # LEDGER step 9: the trade panel, a laptop and a phone in glass / paper / MONO, and at the widths named
    pick = panel_pick(fixture)
    for vp, th in PN_RUNS:
        p = c('panel %s %s' % ('laptop 1366x768' if vp == 'laptop' else 'phone 375x812', th), 'panel', vp=vp, th=th)
        p['pn'] = dict(pick, vp=vp, heavy=(th == 'glass'))     # the steps that redraw the board many times run on the glass laptop and phone
        out.append(p)
    pw = c('panel widths %d to %d' % (PN_WIDTHS[0], PN_WIDTHS[-1]), 'pwidth', wh=[PN_WIDTHS[0], 812])
    pw['widths'] = [[w, 812 if w < 700 else 900] for w in PN_WIDTHS]
    pw['pn'] = dict(pick, vp='laptop')
    return out + [w0, pw]


def _overnight_doc(fixture):
    """The fixture with one Friday trade held over the weekend: it entered Fri 09-25 12:15 and closes Mon 09-28 09:35."""
    doc = json.loads(json.dumps(fixture))
    for t in doc.get('trades_all') or []:
        if str(t.get('entry_ts') or '').startswith('2026-09-25 12:15'):
            t['exit_ts'] = '2026-09-28 09:35:00'
            return doc
    raise RuntimeError('probe fixture changed: no 2026-09-25 12:15 trade to hold over the weekend')


def _judge_tl(data, fixture, fails, unfinished, why):
    """The trade list runs (the shared frame): one verdict per run."""
    got = data.get('tl') or {}
    for cs in _tl_cases(fixture):
        tag = 'trade list [%s]' % cs['name']
        res = got.get(cs['name'])
        if res is None:
            unfinished.append('%s: never ran (why=%s)' % (tag, why))
            continue
        if res.get('seed') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(res.get('seed'))))
            continue
        if res.get('threw'):
            fails.append('%s: the probe step threw -- %s' % (tag, _first(res.get('threw'))))
        _errs(tag, res, fails)
        doc, sc = cs['doc'] or fixture, cs['scen']
        if sc == 'main':
            _judge_tl_main(tag, res, doc, fails)
        elif sc == 'zero':
            _judge_tl_zero(tag, res, doc, fails)
        elif sc == 'shadow':
            _judge_tl_shadow(tag, res, fixture, doc, fails)
        elif sc == 'overnight':
            _judge_tl_overnight(tag, res, doc, fails)
        elif sc == 'phone':
            _judge_tl_phone(tag, res, doc, cs['vp'], cs['theme'], fails)
        elif sc == 'width':
            _judge_tl_width(tag, res, fails)
        elif sc == 'panel':
            _judge_tl_panel(tag, res, doc, cs, fails)
        elif sc == 'pwidth':
            _judge_tl_pwidth(tag, res, cs, fails)


def _removed_lint(alt_index):
    """Static lint (tools/ledger_removed.py): nothing the LEDGER clean-up removed (LEDGER_OLDBOARDS, the previous chart / stats / legs / calendar / trade list /
    drawer builders and their classes and hooks) is back in the file being gated. [] when clean."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    try:
        import ledger_removed
    finally:
        sys.path.pop(0)
    return ledger_removed.lint_file(alt_index or os.path.join(ROOT, 'index.html'), ['shared', 'webull'])


# Every pass is a page load of its own in a Chrome of its own, two at once, or with --part one after the other (tools/page_parts.py): on a full PC
# all of them one after the other took over the 300 s of tools/post_push_tests.py (27 December)
PASSES = [['cases', 'inter', 'daily', 'flag'], ['tog', 's11'], ['tl', 'stats'], ['vars']]


def _attempt(chrome, alt_index, fixture, split=None):
    probs = _removed_lint(alt_index)
    if probs:
        return FAIL, probs, [], None, False
    got = page_parts.draw(PASSES, lambda part: _pass(chrome, alt_index, fixture, part), split,
                          split and page_parts.parts_file('webull', [alt_index or os.path.join(ROOT, 'index.html'), os.path.abspath(__file__)]),
                          lambda g: not g[1] and g[0].get('why') == 'done')
    if got is None:
        return PASS, [], [], None, False
    data = {}
    for part, (d, err) in zip(PASSES, got):
        if err:
            return INCONCLUSIVE, ['%s pass: %s' % ('/'.join(part), err)], [], None, True
        if d.get('why') != 'done' or d.get('renderApp') != 'function' or not d.get('authSettled'):
            data.update({k: d.get(k) for k in ('why', 'err', 'renderApp', 'authSettled')})
        for k, v in d.items():
            if k == 'cases':
                data.setdefault('cases', {}).update(v or {})
            elif k == 'notes':
                data.setdefault('notes', []).extend(v or [])
            elif k not in data:
                data[k] = v
    if os.environ.get('WEBULLPROBE_DUMP'):
        print(json.dumps(data, indent=1)[:20000])
    if os.environ.get('WEBULLPROBE_DUMP_FILE'):
        io.open(os.environ['WEBULLPROBE_DUMP_FILE'], 'w', encoding='utf-8').write(json.dumps(data))
    _load_leg_sets(alt_index or os.path.join(ROOT, 'index.html'))
    res = _judge(data, fixture)
    st = _static_breakpoints(alt_index or os.path.join(ROOT, 'index.html')) + _static_wording(alt_index or os.path.join(ROOT, 'index.html'))
    if st:
        return FAIL, list(res[1]) + st, res[2], res[3], True
    return res


def _pass(chrome, alt_index, fixture, part):
    """One pass; a second page load when index.html never finished loading in the first.
    That says nothing about the board, so only this pass is loaded again, not the whole check."""
    d, err = _render_pass(chrome, alt_index, fixture, part)
    if err or (d.get('why') == 'backstop' and d.get('renderApp') is None):
        print('  the %s pass is loaded again: %s' % ('/'.join(part), err or 'the page never finished loading'))
        d, err = _render_pass(chrome, alt_index, fixture, part)
    return d, err


def _render_pass(chrome, alt_index, fixture, part):
    """One page load that does the runs named in `part`. Returns (readout, None) or (None, why there is none)."""
    pdir = tempfile.mkdtemp(prefix='_webullprobe_', dir=ROOT)
    variants = [{'name': nm, 'nowMs': now if isinstance(now, int) else et_ms(now), 'doc': doc,
                 'offline': bool(exp.get('offline')), 'missing': bool(exp.get('missing')), 'unloaded': bool(exp.get('unloaded')),
                 'pin': bool(exp.get('pin')), 'systemOpen': bool(exp.get('ordmode') or exp.get('system') or exp.get('host') or exp.get('ordmode_has')),
                 'liveErr': bool(exp.get('liveErr')), 'prev': exp.get('prev'), 'prevCache': bool(exp.get('prev_cache')),
                 'tab': exp.get('tab'), 'vp': exp.get('vp', 'laptop'),
                 'renderMs': et_ms(exp['render_at']) if exp.get('render_at') else None,
                 'checkedMs': et_ms(exp['checked_at']) if exp.get('checked_at') else None,
                 'tick': bool(exp.get('tick')), 'fetch': exp.get('fetch'), 'theme': exp.get('theme', 'dark'),
                 'visread': bool(exp.get('visread')), 'cachesnap': bool(exp.get('cachesnap')),
                 'openLeg': exp.get('open_leg') or (['ORB', 'NOISE', 'DIP'] if exp.get('next') else None), 'foldOpen': exp.get('fold_open'), 'scrub': bool(exp.get('scrub')),
                 'folds': bool(exp.get('folds')), 'dipChip': bool(exp.get('dip_chip')),
                 'nextOpen': exp.get('next_open'), 'nextClick': bool(exp.get('next_click'))}
                for nm, now, doc, exp in _variant_docs(fixture)]
    stats = [{'name': c['name'], 'range': c['range'], 'doc': c['doc'], 'vp': c['vp'], 'theme': c['theme'],
              'calMonth': c['cal'], 'today': c['today'], 'more': c['more'], 'calOpen': c['cal_open'], 'folds': c['folds'],
              'foldOpen': ['list'] if c.get('list_open') else None, 'retired': None if c['retired'] else [],
              'nowMs': et_ms(c['now'])}
             for c in _stats_cases(fixture)]
    tls = [dict({'name': c['name'], 'scen': c['scen'], 'doc': c['doc'], 'vp': c['vp'], 'theme': c['theme'], 'today': c['today'], 'wh': c['wh'],
                 'widths': c.get('widths'), 'page': TL_PAGE}, **(c.get('pn') or {})) for c in _tl_cases(fixture)]
    html = (PROBE_HTML.replace('<script>', '<script>' + DAILY_CHECK_JS, 1).replace('__PART__', json.dumps(part)).replace('__CASES__', json.dumps(CASES)).replace('__VP__', json.dumps(VIEWPORTS))
            .replace('__STATS__', json.dumps(stats)).replace('__TLS__', json.dumps(tls)).replace('__TLJS__', TL_JS).replace('__S11JS__', S11_JS)
            .replace('__NOW__', json.dumps(et_ms(FRESH_NOW))).replace('__VARS__', json.dumps(variants)).replace('__SHB__', json.dumps(_shadow_block()))
            .replace('__FIX__', json.dumps(fixture)).replace('__BKL__', json.dumps(BOOK_LEGS_FIX)).replace('__OLDMARKS__', json.dumps(OLD_MARKS))
            .replace('__CVF__', json.dumps(_caveat_fixes())))
    io.open(os.path.join(pdir, 'probe.html'), 'w', encoding='utf-8').write(html)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(ROOT, alt_index))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    prof = tempfile.mkdtemp(prefix='webullprobe-')
    try:
        out = subprocess.run(
            [chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
             '--user-data-dir=' + prof, '--virtual-time-budget=210000', '--window-size=1500,1000',
             '--dump-dom', 'http://127.0.0.1:%d/%s/probe.html' % (port, os.path.basename(pdir))],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900).stdout
    except Exception as e:
        return None, 'chrome failed: %s' % e
    finally:
        srv.shutdown()
        shutil.rmtree(pdir, ignore_errors=True)
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'WEBULLPROBE: (\{.*?\})</pre>', out or '', re.S)
    if not m:
        return None, 'probe produced no readout'
    try:
        data = json.loads(m.group(1).replace('&quot;', '"').replace('&lt;', '<').replace('&gt;', '>')
                          .replace('&amp;', '&'))
        # owner 10-31 (row 76): the page writes run.set + the model word into every strategy name ('NOISE #382.13 keel',
        # 'DIP #424.25 raw · RSI'). The readout is taken back to the plain family + run words here, ONCE, so every check
        # pinned on 'NOISE #382' keeps reading; a row's own 'label' (and its 'cell') stay as shown for LABEL_RE to judge.
        data = _plain_readout(data)
    except Exception as e:
        return None, 'unreadable readout: %s' % e
    return data, None


def _first(s, n=300):
    s = str(s or '')
    return s if len(s) <= n else s[:n] + '...'


def _errs(tag, r, fails):
    for k in ('uncaught', 'errors', 'loadErr'):
        for e in (r.get(k) or [])[:3]:
            fails.append('%s: %s -- %s' % (tag, {'uncaught': 'uncaught error', 'errors': 'console.error',
                                                'loadErr': 'LOAD ERROR'}[k], _first(e)))
    if r.get('overlay'):
        fails.append('%s: a LOAD ERROR overlay was on the page' % tag)


def _topbox(tag, r, fails):
    """The Webull state must be reachable from the top bar where the owner can see it.

    Until 2026-11-25 that meant the chip itself, drawn in the bar. The owner then asked for ONE
    status dot ('they are all over the place') with every check on one line behind it, so what has
    to be visible is the DOT; the chip must still exist, inside that panel, carrying its own words.
    """
    b = r.get('topBox')
    if not b:
        fails.append('%s: the top bar WEBULL chip is not on the page' % tag)
        return
    if r.get('topInPanel'):
        dt = r.get('topDot')
        if not dt:
            fails.append('%s: the WEBULL chip is in the status panel but there is no status dot in the top bar' % tag)
            return
        why = []
        if dt.get('disp') == 'none' or dt.get('vis') == 'hidden' or (dt.get('op') is not None and dt['op'] < 0.5):
            why.append('hidden (display %s, visibility %s, opacity %s)' % (dt.get('disp'), dt.get('vis'), dt.get('op')))
        if not dt.get('w') or not dt.get('h'):
            why.append('zero size')
        elif dt['l'] < -1 or dt['t'] < -1 or dt['r'] > dt['vw'] + 1 or dt['b'] > dt['vh'] + 1:
            why.append('outside the %sx%s viewport (%s,%s to %s,%s)' % (dt['vw'], dt['vh'], dt['l'], dt['t'], dt['r'], dt['b']))
        if why:
            fails.append('%s: the top bar status dot is %s' % (tag, '; '.join(why)))
        return
    why = []
    if b.get('disp') == 'none' or b.get('vis') == 'hidden' or (b.get('op') is not None and b['op'] < 0.5):
        why.append('hidden (display %s, visibility %s, opacity %s)' % (b.get('disp'), b.get('vis'), b.get('op')))
    if not b.get('w') or not b.get('h'):
        why.append('zero size')
    elif b['l'] < -1 or b['t'] < -1 or b['r'] > b['vw'] + 1 or b['b'] > b['vh'] + 1:
        why.append('outside the %sx%s viewport (%s,%s to %s,%s)' % (b['vw'], b['vh'], b['l'], b['t'], b['r'], b['b']))
    if b.get('covered'):
        why.append('covered by %s' % b.get('coveredBy'))
    if why:
        fails.append('%s: the top bar WEBULL chip is %s' % (tag, '; '.join(why)))


def _judge_tiles(tag, r, want, fails):
    """The four shared tiles: present, in order, the right kind of text, equal to `want`."""
    st = r.get('stats') or []
    keys = [x[0] for x in st]
    if keys != STAT_KEYS:
        fails.append('%s: the stat tiles under the chart are %r, want %r ([data-lgstat])' % (tag, keys, STAT_KEYS))
        return
    got = {x[0]: (x[1] or '', x[2] or '') for x in st}
    if not re.match(r'^(\d+%|--)$', got['winrate'][0]):
        fails.append('%s: WIN RATE reads %r, not a percent' % (tag, got['winrate'][0]))
    if not re.match(r'^(\d+\.\d\d|no losses|--)$', got['pf'][0]):
        fails.append('%s: PROFIT FACTOR reads %r' % (tag, got['pf'][0]))
    if not re.match(r'^(\$[\d,]+\.\d\d|--)$', got['maxdd'][0]) or (got['maxdd'][0] == '--') != (want['maxdd'][0] == '--'):
        fails.append('%s: MAX DRAWDOWN reads %r, not a positive dollar amount' % (tag, got['maxdd'][0]))
    # an empty range has no money and no count: both read as the house's no-figure dash / blank sub-line
    if not re.match(r'^([+-]\$[\d,]+\.\d\d|--)$', got['net'][0]) or (got['net'][0] == '--') != (want['net'][0] == '--'):
        fails.append('%s: NET P&L reads %r, not a signed dollar amount' % (tag, got['net'][0]))
    if got['net'][1] != want['net'][1] and not re.match(r'^\d+ tr \u00b7 \d+ d$', got['net'][1]):
        fails.append("%s: the Net P&L tile's sub-line reads %r, want the trade count and the day count ('47 tr . 12 d')" % (tag, got['net'][1]))
    if got['maxdd'][1]:
        fails.append('%s: the Max drawdown tile still carries the sub-line %r - the label says drawdown (redesign step 4)' % (tag, got['maxdd'][1]))
    for k in STAT_KEYS:
        wv, ws = want[k]
        if got[k][0] != wv:
            fails.append('%s: %s reads %r, the fixture says %r' % (tag, k, got[k][0], wv))
        if ws is not None and got[k][1] != ws:
            fails.append('%s: the %s tile line reads %r, the fixture says %r' % (tag, k, got[k][1], ws))


def _judge_strip(tag, r, vp, fails):
    """The shared stat strip is SEEN, right under the chart: shown, of real size, below the chart box, above the
    Account and History sections, and on a phone above the Strategies list (as on REAL)."""
    b = r.get('statBox')
    if not b:
        fails.append('%s: the shared stat strip (.qbx-lgstats) is not on the page' % tag)
        return
    if (b.get('disp') == 'none' or b.get('vis') == 'hidden' or (b.get('op') is not None and b['op'] < 0.5)
            or not b.get('w') or not b.get('h') or not b.get('tileH') or b.get('tileH') == 9999):
        fails.append('%s: the stat strip cannot be seen (display %s, visibility %s, opacity %s, %sx%s px, tiles %s px high)'
                     % (tag, b.get('disp'), b.get('vis'), b.get('op'), b.get('w'), b.get('h'), b.get('tileH')))
        return
    top = b.get('top')
    # owner 10-31 18:00: the tiles sit directly under the headline block, ABOVE the chart (the chart's top must come after the strip)
    if b.get('chartBottom') is None or top > b['chartBottom'] - 1:
        fails.append('%s: the stat strip does not sit above the chart (strip top %s, chart bottom %s)'
                     % (tag, top, b.get('chartBottom')))
    for k, what in (('acctTop', 'Account'), ('histTop', 'History')):
        if b.get(k) is not None and top >= b[k]:
            fails.append('%s: the stat strip is drawn under the %s section (strip top %s, %s top %s)'
                         % (tag, what, top, what, b[k]))
    if vp.startswith('phone') and b.get('sideTop') is not None and top >= b['sideTop']:
        fails.append('%s: on a phone the stat strip is drawn under the Strategies list (strip top %s, list top %s)'
                     % (tag, top, b['sideTop']))


def _hue_and_label(tag, r, sc_, fixture, fails):
    """An open fold: no hue under MONO, and the account's change named for the day it belongs to."""
    m = r.get('more') or {}
    if sc_['theme'] == 'mono' and m.get('hued'):
        fails.append('%s: More stats draws colour under MONO (MONO has no hue): %s' % (tag, '; '.join(m['hued'][:4])))
    eq = fixture.get('equity') or {}
    if eq.get('net_liq') is None or eq.get('change_today') is None:
        return
    import datetime
    as_day, clock_day = str(eq.get('as_of_et') or '')[:10], sc_['now'][:10]
    if as_day and as_day != clock_day:
        wd = datetime.date(*map(int, as_day.split('-'))).strftime('%a')
        want = 'Account change on %s %s' % (wd, as_day[5:])
    else:
        want = 'Account change today'
    acct = [k.split('|', 1)[1] for k in (m.get('vals') or {}) if k.startswith('Account|')]
    if want not in acct:
        got = [a for a in acct if a.startswith('Account change')]
        fails.append("%s: More stats names the account's change %r, want %r (the doc's balance was read on %s, "
                     "the page's clock reads %s)" % (tag, got, want, as_day, clock_day))


def _judge_more(tag, r, sc_, trades, cutoff, fixture, fails):
    """A stats case's More stats fold: closed unless the case stored it open (as a reload finds it), then
    shown with the right groups and values; with no trade in the range, still the Account rows."""
    m = r.get('more') or {}
    if not sc_['more']:
        if r.get('moreBtn') != 'false' or m.get('panel') != 'hidden':
            fails.append('%s: More stats is not closed (aria-expanded %r, panel %r)' % (tag, r.get('moreBtn'), m.get('panel')))
        return
    if r.get('moreBtn') != 'true' or m.get('panel') != 'shown':
        fails.append('%s: More stats was stored open for this viewer but draws %s (aria-expanded %r) -- an open fold '
                     'is not remembered on reload' % (tag, m.get('panel'), r.get('moreBtn')))
        return
    vals = m.get('vals') or {}
    acct = [k.split('|', 1)[1] for k in vals if k.startswith('Account|')]
    _hue_and_label(tag, r, sc_, fixture, fails)
    if sc_['empty']:
        if not m.get('empty'):
            fails.append("%s: More stats does not say 'No trades' (groups %r)" % (tag, m.get('groups')))
        elif m.get('gap') is None or m['gap'] < 8:
            fails.append("%s: 'No trades' runs into the Account heading (%s px between them)"
                         % (tag, m.get('gap')))
        miss = [a for a in ACCOUNT_ROWS_ANY_RANGE if not any(x.startswith(a) for x in acct)]
        if miss:
            fails.append('%s: with no trade closed in the range More stats loses the Account rows %s (has %r)'
                         % (tag, miss, acct))
        eq = fixture.get('equity') or {}
        rails = fixture.get('rails') or {}
        checks = [('Account|Daily loss limit', money(-abs(float(rails['daily_loss_limit_usd'])))
                   if rails.get('daily_loss_limit_usd') is not None else '--')]
        if eq.get('net_liq') is not None:
            checks.append(('Account|Account equity', money(float(eq['net_liq']))))
        for k, w in checks:
            if k in vals and vals[k] != w:
                fails.append('%s: More stats %s reads %r, the fixture says %r' % (tag, k.split('|')[1], vals[k], w))
        ox = vals.get('Account|Open exposure') or ''
        if 'Account|Open exposure' in vals and not re.match(r'^-?\$[\d,]+\.\d\d', ox):
            fails.append('%s: More stats Open exposure reads %r, not a dollar amount' % (tag, ox))
        return
    if (m.get('groups') or [])[:4] != ['Returns', 'Risk', 'Mix', 'Account'] or 'Best and worst trade' not in (m.get('groups') or []):
        fails.append('%s: More stats groups are %r, want Returns, Risk, Mix, Account, Best and worst trade' % (tag, m.get('groups')))
    miss = [a for a in ACCOUNT_ROWS if not any(x.startswith(a) for x in acct)]
    if miss:
        fails.append('%s: the Account group is missing %s (has %r)' % (tag, miss, acct))
    for k, w in expected_more(trades, cutoff).items():
        if vals.get(k) != w:
            fails.append('%s: More stats %s reads %r, the fixture says %r' % (tag, k.replace('|', ' > '), vals.get(k), w))
    timed = [t for t in _range_rows(trades, cutoff) if t.get('entry_ts') and t.get('exit_ts')
             and str(t['exit_ts']) > str(t['entry_ts'])]
    hold = vals.get('Mix|Average hold')
    if timed and (not hold or hold == '--' or not re.search(r'\d', hold)):
        fails.append('%s: More stats Average hold reads %r with %d trades timed in the doc' % (tag, hold, len(timed)))


# -- KEEPS CHECKLIST (2026-10-07): board features that were on the page and that no check would notice breaking ---------------------------------------
FILLS_CHIP = 'fills '   # v91.75 (owner 11-21): a small amber 'fills -5.9c NOISE #382'; the FILLS BEHIND BACKTEST words lead its hover
FILLS_TIP = 'FILLS BEHIND BACKTEST: '
PAR_CHIP_RE = re.compile(r'^\d+ PARITY MISMATCH(ES)?$')


def expected_par_chip(doc):
    """The hero's PARITY MISMATCH chip (checked minus ok of the NinjaTrader-mirror summary): its text, None when it is not drawn, False when the doc has no summary to judge by."""
    p = doc.get('parity')
    if not isinstance(p, dict):
        return False
    try:
        n = int(float(p.get('checked'))) - int(float(p.get('ok')))
    except (TypeError, ValueError):
        return False
    return ('%d PARITY MISMATCH%s' % (n, '' if n == 1 else 'ES')) if n > 0 else None


def _bp_avg(v):
    try:
        a = float(v)
    except (TypeError, ValueError):
        return None
    return a if a == a else None


def _cents_avg(a):
    """index.html's '(-7c avg)' figure: cents a share, one decimal unless whole, half rounded up (JS Math.round)."""
    import math
    c = math.floor(a * 1000 + 0.5) / 10.0
    txt = ('%d' % c) if c == int(c) else ('%.1f' % c)
    return ('+' if c > 0 else '') + txt + 'c avg'


def expected_fills_parts(doc):
    """The words FILLS BEHIND BACKTEST must carry (board row 112): each leg flagged with a WORSE running average ('NOISE', '(-7c avg)'),
    else 'board (-6c avg)' when only the board-wide average flagged worse. None = not drawn: a flag on a better average never draws it."""
    bp = doc.get('broker_parity') or {}
    legs = bp.get('legs') or {}
    bad = sorted(k for k, L in legs.items() if isinstance(L, dict) and L.get('flag')
                 and _bp_avg(L.get('avg_exec_ps')) is not None and _bp_avg(L.get('avg_exec_ps')) < 0)
    if bad:
        fam = {'ENGUQ': 'ENGU-Q'}
        # v91.75: the chip reads 'fills -7c NOISE #382' - each leg's family and its signed cents
        return [fam.get(k, k.split('_')[0]) for k in bad] + [_cents_avg(_bp_avg(legs[k].get('avg_exec_ps'))).replace(' avg', '') + ' ' for k in bad]
    ba = _bp_avg((bp.get('board') or {}).get('avg_exec_ps'))
    if bp.get('board_flag') and ba is not None and ba < 0:
        return [_cents_avg(ba).replace(' avg', '') + ' board']
    return None


def expected_fills_chip(doc):
    """FILLS BEHIND BACKTEST is drawn while a running average (a leg's or the board's) is flagged AND worse than the backtest."""
    return expected_fills_parts(doc) is not None


def fills_chip_key(flags):
    """The hero's FILLS BEHIND BACKTEST chip as drawn ('FILLS BEHIND BACKTEST: NOISE #382 (-7c avg)'), or None."""
    return next((k for k in flags if k.startswith(FILLS_CHIP)), None)


def expected_recon(doc):
    """The Account fold's share check on a live box: (its data-qbrecon word, its text) from positions_live, None when the doc gives no share counts."""
    pl = doc.get('positions_live')
    if not isinstance(pl, dict):
        return None
    bq, lq = _num(pl.get('broker_net_qty')), _num(pl.get('legs_net_qty'))
    if bq is None or lq is None:
        return None

    def word(q):
        n = _js_round(abs(q))
        return 'flat' if n == 0 else ('long ' if q > 0 else 'short ') + str(n)
    bad = bool(pl.get('mismatch'))
    return ('mismatch' if bad else 'ok',
            '%s \u2014 Webull holds %s \u00b7 legs sum to %s' % ('MISMATCH' if bad else 'OK', word(bq), word(lq)))


def expected_lease_ok(doc):
    return (doc.get('broker') or {}).get('lease_ok_to_send') is not False


def expected_host_line(doc, stale=False):
    """The System fold's host line while the one-computer check passes on a fresh doc; None when it fails (its reason is then worded by the page) or
    the box is silent (then 'last known, as of <time>': the variant states it)."""
    host = str(((doc.get('lease') or {}).get('host_id')) or 'an unknown computer')
    return ('Running on %s \u00b7 one-computer check OK' % host) if (expected_lease_ok(doc) and not stale) else None


def _fixture_book_only_problems(fixture):
    """The probe's own fixture: the box's book_only_summary must agree with its trades (the count of book-only trades, the broker's net of the rest)."""
    sm = fixture.get('book_only_summary') or {}
    rows = [t for t in fixture.get('trades_all') or [] if not _is_shadow(t)]
    out = []
    if int(sm.get('book_only_count') or 0) != sum(1 for t in rows if t.get('book_only')):
        out.append("the probe's own fixture is inconsistent: book_only_summary counts %s book-only trades, the trades carry %d"
                   % (sm.get('book_only_count'), sum(1 for t in rows if t.get('book_only'))))
    broker = round(sum(qe_pnl_of(t) for t in rows if not t.get('book_only')), 2)
    if _fin(sm.get('broker_net')) is None or abs(_fin(sm['broker_net']) - broker) > 0.005:
        out.append("the probe's own fixture is inconsistent: book_only_summary says the broker made %s, the trades that reached it make %s" % (sm.get('broker_net'), broker))
    return out


def _hero_extras(tag, r, doc, fails, stale_like=False, colour=True, ex=None, sys_open=False):
    """KEEPS CHECKLIST: the hero's amber broker line, the PARITY MISMATCH / FILLS BEHIND BACKTEST chips, the Account fold's share check and, with System
    open, its host line - each against what the doc says. `ex` carries the literal values a variant states for itself, so a mirror that drifted cannot
    agree with a broken page."""
    ex = ex or {}
    # -- the amber line: 'broker made $X of that (N book-only trades excluded)'
    notes, titles = r.get('heroNote') or [], r.get('heroNoteTitles') or []
    idx = [i for i, x in enumerate(notes) if x.startswith('Webull fills')]
    got_line = [notes[i] for i in idx]
    want = broker_line_want(doc)
    if 'broker_line' in ex and (ex['broker_line'] or None) != want:
        fails.append("%s: the probe's own case is wrong: the doc implies the broker line %r, the variant says %r" % (tag, want, ex['broker_line']))
    if want is None:
        if got_line:
            fails.append('%s: the hero shows %r although no trade on the page is book-only' % (tag, got_line))
    elif got_line != [want]:
        fails.append("%s: the hero's amber broker line reads %r, want %r (the page's own sum over its trades, book-only ones left out - never the box's "
                     "book_only_summary, review L3)" % (tag, got_line, want))
    else:
        if not r.get('heroBrokerFolded'):
            fails.append("%s: the broker line sits in the open under the headline, want it behind the 'details' fold (owner 10-31)" % tag)
        n = sum(1 for t in doc.get('trades_all') or [] if not _is_shadow(t) and t.get('book_only'))
        tw = '%d trade%s never reached the broker' % (n, '' if n == 1 else 's')
        tip = titles[idx[0]] if idx[0] < len(titles) else ''
        if tw not in tip:
            fails.append("%s: the broker line's tooltip reads %r, want it to say %r" % (tag, tip, tw))
    # -- the chips: each drawn when its condition holds, left out when it does not, grey on a silent box
    flags = r.get('flags') or {}
    pc = [k for k in flags if PAR_CHIP_RE.match(k)]
    wp = expected_par_chip(doc)
    if 'par_chip' in ex and ex['par_chip'] != wp:
        fails.append("%s: the probe's own case is wrong: the doc implies the parity chip %r, the variant says %r" % (tag, wp, ex['par_chip']))
    if wp is None and pc:
        fails.append('%s: the hero draws %r although the NinjaTrader-mirror check has no mismatch' % (tag, pc))
    elif wp and pc != [wp]:
        fails.append('%s: the hero chips are %r, want %r (the mirror check: %s checked, %s ok)'
                     % (tag, sorted(flags), wp, (doc.get('parity') or {}).get('checked'), (doc.get('parity') or {}).get('ok')))
    wf = expected_fills_chip(doc)
    if 'fills_chip' in ex and ex['fills_chip'] != wf:
        fails.append("%s: the probe's own case is wrong: the doc implies FILLS BEHIND BACKTEST %s, the variant says %s" % (tag, wf, ex['fills_chip']))
    fk = fills_chip_key(flags)
    if wf != (fk is not None):
        fails.append('%s: the hero %s the %s chip (a worse running average is %s); chips %r'
                     % (tag, 'lacks' if wf else 'shows', FILLS_CHIP, 'flagged' if wf else 'not flagged', sorted(flags)))
    elif fk is not None:
        miss = [w for w in expected_fills_parts(doc) if w not in fk]
        if not fk.startswith(FILLS_CHIP) or miss:
            fails.append('%s: the hero chip reads %r, want it to name who is behind (%s)' % (tag, fk, ', '.join(expected_fills_parts(doc))))
        if not (r.get('fillsTip') or '').startswith(FILLS_TIP):
            fails.append('%s: the fills chip hover reads %r, want it to lead with %r and the full words' % (tag, (r.get('fillsTip') or '')[:80], FILLS_TIP))
    if colour:
        for k in pc + ([fk] if fk is not None else []):
            if (flags[k] == 'grey') != stale_like:
                fails.append('%s: the hero chip %s is drawn %s, want %s (a flag the box wrote is only as current as its doc)'
                             % (tag, k, flags[k], 'grey' if stale_like else 'in colour'))
    # -- the Account fold's share check (a live box; a silent box's grey line is judged with the Account flags)
    rw = expected_recon(doc)
    if 'recon' in ex and tuple(ex['recon']) != rw:
        fails.append("%s: the probe's own case is wrong: positions_live implies the share check %r, the variant says %r" % (tag, rw, ex['recon']))
    if rw is not None and not stale_like and (r.get('recon'), r.get('reconTxt')) != rw:
        fails.append("%s: the Account fold's share check reads %r (data-qbrecon=%r), want %r (%r) from positions_live"
                     % (tag, r.get('reconTxt'), r.get('recon'), rw[1], rw[0]))
    # -- the System fold's host line and its one-computer check
    if sys_open:
        hl = r.get('hostLine')
        wh = expected_host_line(doc, stale_like)
        if 'hostline' in ex and wh is not None and ex['hostline'] != wh:
            fails.append("%s: the probe's own case is wrong: the doc implies the host line %r, the variant says %r" % (tag, wh, ex['hostline']))
        want_h = ex.get('hostline') or wh
        if want_h is not None and hl != want_h:
            fails.append('%s: the System fold\'s host line reads %r, want %r' % (tag, hl, want_h))
        if not expected_lease_ok(doc) and (hl or '').endswith('one-computer check OK'):
            fails.append('%s: the System fold says the one-computer check is OK while another computer holds the lease (%r)' % (tag, hl))
        if hl is None:
            fails.append('%s: the System fold has no "Running on <host> . one-computer check" line' % tag)
        elif stale_like and 'last known' not in hl:
            fails.append("%s: the System fold's host line reads %r on a silent box, want it marked last known with its time (review L2)" % (tag, hl))


# the candle layers a trade's panel chart draws, by data-mk: (hover title, the shape element, the legend row's start, what it is)
PN_LAYERS = {
    'signal': (re.compile(r'^signal bar$'), 'rect', 'signal bar ', 'the signal bar'),
    'bt_in': (re.compile(r'^backtest fill \d+\.\d\d$'), 'circle', 'backtest in ', 'the backtest fill'),
    'book_in': (re.compile(r'^book fill \d+\.\d\d$'), 'line', 'book in ', 'the book fill'),
    'wb_in': (re.compile(r'^Webull fill \d+\.\d\d$'), 'path', 'Webull in ', 'the Webull entry attempt'),
    'book_out': (re.compile(r'^book exit \d+\.\d\d$'), 'rect', 'book out ', 'the book exit'),
    'wb_out': (re.compile(r'^Webull exit \d+\.\d\d$'), 'rect', 'Webull out ', 'the Webull exit attempt'),
    'wb_netted': (re.compile(r'^no Webull order - netted against another leg at \d+\.\d\d$'), 'path', 'no Webull order ', 'a netted Webull attempt'),
    'bt_out': (re.compile(r'^backtest exit \d+\.\d\d$'), 'rect', 'backtest out ', 'the backtest exit'),
    'wb_refused': (re.compile(r'^Webull refused: probe: refused by Webull$'), None, 'Webull refused ', 'a Webull exit try Webull refused'),
    'wb_unknown': (re.compile(r"^sent - Webull's answer unknown"), None, "Webull's answer unknown", 'a Webull exit try whose answer never came'),
}
# the Webull exit try's mark by the outcome the stub fed it (None = FILLED)
PN_EXIT_MARK = {None: 'wb_out', 'NETTED': 'wb_netted', 'REFUSED': 'wb_refused', 'UNKNOWN': 'wb_unknown'}


def panel_layer_problems(tag, o, netted=False):
    """KEEPS CHECKLIST: one open panel's chart draws each candle layer's own mark - signal bar, backtest fill, book in / out, the Webull attempts (or the diamond
    of a NETTED one) - exactly the marks the stub fed that fall on its bars, each with its hover title, its shape and its legend row."""
    if not o.get('chartDrawn'):
        return []             # panel_problems already says the chart never drew
    fed = o.get('fed') or {}
    wb = 'wb_netted' if netted else None
    xmk = wb or PN_EXIT_MARK.get(fed.get('outcome'), 'wb_out')
    want = (['signal', 'bt_in', 'book_in', wb or 'wb_in'] if fed.get('entry') else []) + (['book_out', 'bt_out', xmk] if fed.get('exit') else [])
    got = o.get('marks') or []
    bad = []
    if bool(fed.get('netted')) != bool(netted):
        bad.append("the probe's own case is wrong: the stub fed netted=%s, the case wants %s" % (fed.get('netted'), netted))
    if sorted(m.get('k') or '' for m in got) != sorted(want):
        bad.append('the chart draws the layers %r, want %r (signal bar, backtest fill, book in / out, Webull attempts%s)'
                   % (sorted(m.get('k') or '' for m in got), sorted(want), ' - the attempt netted' if netted else ''))
    for m in got:
        spec = PN_LAYERS.get(m.get('k'))
        if spec is None:
            continue
        if not spec[0].match(m.get('t') or ''):
            bad.append('%s is titled %r (want %s)' % (spec[3], m.get('t'), spec[0].pattern))
        if spec[1] and m.get('sh') != spec[1]:
            bad.append('%s is drawn as <%s>, want <%s>' % (spec[3], m.get('sh'), spec[1]))
    legend = o.get('legend') or ''
    for k in sorted(set(want)):
        spec = PN_LAYERS[k]
        if netted and k == 'wb_netted':
            rows = (['no Webull order in '] if fed.get('entry') else []) + (['no Webull order out '] if fed.get('exit') else [])
        elif k == 'wb_netted':
            rows = ['no Webull order out ']
        else:
            rows = [spec[2]]
        for rw in rows:
            if rw not in legend:
                bad.append('the legend under the chart has no row for %s (%r missing from %r)' % (spec[3], rw, _first(legend, 160)))
    if 'wb_netted' in want and 'netted against another leg' not in legend:
        bad.append('the legend does not say the attempt was netted against another leg (%r)' % _first(legend, 160))
    return ['%s: %s' % (tag, x) for x in bad]


def _judge(data, fixture):
    fails, notes, unfinished = [], [], []
    fails.extend(_fixture_book_only_problems(fixture))
    why = data.get('why')
    if data.get('renderApp') != 'function':
        return (INCONCLUSIVE, ['app did not boot (renderApp=%s); see preflight_boot' % data.get('renderApp')],
                notes, data, True)
    if not data.get('authSettled'):
        notes.append('the signed-out screen never appeared; cases ran anyway')
    closed = round(sum(qe_pnl_of(t) for t in fixture.get('trades_all') or []), 2)
    n_rows = min(len(fixture.get('trades_all') or []), 50)
    cases = data.get('cases') or {}
    # DAILY | CURVE: the one render at the default (DAILY on): the bar chart, one bar a close day drawn, the running-total line, both axes, the dates
    dd = data.get('daily') or {}
    if dd.get('threw') or not dd:
        fails.append('DAILY default: the render threw or never ran -- %s' % _first(dd.get('threw') or 'no readout'))
    else:
        dr = dd.get('daily') or {}
        want_days = len(set(d for d in (_close_day(t) for t in fixture.get('trades_all') or [] if not _is_shadow(t)) if d))
        # v91.91 ONE CHART (owner GO 11-22): with nothing stored, the shared chart = the total line + one stacked bar a close day,
        # no strategy lines, no day-net tick; the toggles read DAILY BARS on, STRATEGY LINES off, and there is no CURVE | DAILY switch
        if dr.get('sw') != 2 or dr.get('curveSwitch'):
            fails.append('DAILY default: the chart toggles read %s buttons (want DAILY BARS + STRATEGY LINES) and %s CURVE | DAILY switches (want none)'
                         % (dr.get('sw'), dr.get('curveSwitch')))
        if not dr.get('svg'):
            fails.append('DAILY default: with nothing stored the chart draws no day bars')
        else:
            if dr.get('swOn') != ['bars']:
                fails.append('DAILY default: the toggles on are %r, want DAILY BARS only' % (dr.get('swOn'),))
            if not dr.get('bars') or dr.get('bars') != dr.get('days') or dr.get('days') != want_days:
                fails.append('DAILY default: %s bars, the chart holds %s close days, the fixture has %s close days (all three must agree)'
                             % (dr.get('bars'), dr.get('days'), want_days))
            if dr.get('line') != 1:
                fails.append('DAILY default: want one running-total line [data-lgtotal], found %s' % dr.get('line'))
            if (dr.get('y') or 0) < 1 or (dr.get('x') or 0) < 2:
                fails.append('DAILY default: $ labels %s, dates %s (want 1+, 2+)' % (dr.get('y'), dr.get('x')))
            if dr.get('netTicks') or dr.get('faint'):
                fails.append('DAILY default: %s day-net ticks and %s strategy lines drawn by default, want none' % (dr.get('netTicks'), dr.get('faint')))
    for nm, cfg in CASES:
        r = cases.get(nm)
        if r is None:
            unfinished.append('%s: never ran (why=%s)' % (nm, why))
            continue
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (nm, _first(r.get('call'))))
            continue
        if r.get('sampleErr'):
            fails.append('%s: the probe could not read the page -- %s' % (nm, _first(r['sampleErr'])))
            continue
        _errs(nm, r, fails)
        if r.get('heroMissing'):
            fails.append('%s: hero ids missing: %s' % (nm, ', '.join(r['heroMissing'])))
        if not MONEY_RE.match(r.get('heroBig') or ''):
            fails.append('%s: the hero big number reads %r, not a dollar amount' % (nm, r.get('heroBig')))
        _hero_qual_problems(nm, r, fixture, fails)
        # owner 11-21 (ONE HERO GRID): the today row reads 'today ARROW +$X (+x%)', label first
        if not (r.get('heroToday') or '').startswith('today '):
            fails.append('%s: the hero has no "today" line (got %r)' % (nm, r.get('heroToday')))
        if r.get('pills') != ','.join(LEDGER_RANGES):
            fails.append('%s: the range pills read %r, not %s' % (nm, r.get('pills'), ' '.join(LEDGER_RANGES)))
        if not r.get('chart'):
            fails.append('%s: the shared equity chart was not drawn (#qb-lg-chart has no svg)' % nm)
        else:
            min_h = 150 if cfg['vp'] == 'phone' else 200
            if (r.get('chartH') or 0) < min_h:
                fails.append('%s: the equity chart is %spx tall (squashed; needs %s+)' % (nm, r.get('chartH'), min_h))
            if (r.get('chartDates') or 0) < 2 or (r.get('chartTicks') or 0) < 2:
                fails.append('%s: the chart has %s date labels and %s price labels (needs 2+ of each)'
                             % (nm, r.get('chartDates'), r.get('chartTicks')))
            cv = r.get('cav') or {}
            if not r.get('chartBands') or r.get('bandsShown') or cv.get('on') != 'false' \
                    or cv.get('title') != 'show the hatched data-caveat days (%d)' % (r.get('chartBands') or 0):
                fails.append('%s: the chart holds %s hatched data-caveat days, %s of them shown, and the CAVEATS switch reads %r; want them hidden until the '
                             'switch is tapped (owner 11-18) and the switch counting them' % (nm, r.get('chartBands'), r.get('bandsShown'), cv))
            # v91.70 (owner 11-21, same as NT8 PAPER): a % axis exactly when the hero has a realized % base, one % label per $ grid line
            if r.get('heroRealPct') and r.get('chartPctTicks') != r.get('chartTicks'):
                fails.append('%s: the hero has a realized %% base but the chart has %s %% ticks for %s $ ticks' % (nm, r.get('chartPctTicks'), r.get('chartTicks')))
            if not r.get('heroRealPct') and r.get('chartPctTicks'):
                fails.append('%s: the chart draws a %% axis (%s ticks) with no %% base in the hero' % (nm, r.get('chartPctTicks')))
            # owner 10-31: the hover names the day's caveat in plain words ('10-20: 2 book-only trades (order never reached Webull)')
            for bt in r.get('bandTitles') or []:
                if not re.match(r'^\d\d-\d\d: ', bt or '') or not any(k in bt for k in ('book-only trade', 'priced from the 1-minute tape', 'failed the parity check')):
                    fails.append("%s: a hatched day's hover reads %r, want 'MM-DD: <the caveat in plain words>'" % (nm, bt))
                    break
            if not r.get('chartMarks'):
                fails.append('%s: no run-change marker on the chart ([data-lgmark])' % nm)
            elif 'NOISE' not in (r.get('markText') or '') or '#382' not in (r.get('markText') or ''):
                fails.append('%s: the run-change marker reads %r (needs family + run, e.g. NOISE #304 -> #382)'
                             % (nm, r.get('markText')))
            if not _lines_ok(r.get('lines'), WANT_LINES):
                fails.append('%s: the chart legend lines are %r, not %r' % (nm, r.get('lines'), WANT_LINES))
            elif (r.get('lineIconW') or 0) > 24:
                fails.append('%s: the legend line icons are %spx wide (the legend wraps; want 16px)'
                             % (nm, r.get('lineIconW')))
            # board 209 (owner 12-01): no caption, key or chart foot; what the lines mean is the ALL pill's hover
            if r.get('chartWords'):
                fails.append('%s: %s caption / key / chart-foot part(s) are back under the chart' % (nm, r.get('chartWords')))
            tip = r.get('allTip') or ''
            if not tip.startswith('All trades since ') or 'Thick line = account equity (closed + open)' not in tip or 'thin line = each strategy (closed' not in tip:
                fails.append("%s: the ALL pill's hover does not say what the chart's lines are: %r" % (nm, tip))
            # owner 10-31: the warning token is its own colour, never the gold --yellow a strategy line is drawn in; the KEEL warning is an outlined pill
            wt = r.get('warnTok') or {}
            if not wt.get('warn') or wt.get('warn') == wt.get('yellow'):
                fails.append('%s: the warning token --warn resolves to %r, the same as --yellow %r (a warning must not look like a strategy line)' % (nm, wt.get('warn'), wt.get('yellow')))
        _judge_list(nm, r.get('lg'), cfg['vp'], cfg['theme'], fixture, None, 'ALL', False, False, fails)
        _judge_cal(nm, r.get('lgcal'), cfg['vp'], cfg['theme'], fixture, None, None, _cal_open_want(cfg['vp'], None), STAT_TODAY, fails)
        _judge_tl_frame(nm, r.get('tl'), fixture, None, fails, vp=cfg['vp'], theme=cfg['theme'], top_check=True)
        _s11_order_problems(nm, r.get('s11') or {}, r.get('innerW') or 0, fixture, fails)
        _frame_problems(nm, (r.get('s11') or {}).get('frame'), r.get('innerW') or 0, fails)
        _s11_fold_problems(nm, r.get('s11') or {}, r.get('innerW') or 0, cfg['theme'], fixture, fails)
        if cfg['vp'] == 'phone':
            pp = (r.get('s11') or {}).get('pos') or {}
            tp = (pp.get('trades') or {}).get('t', 0) - (pp.get('shell') or {}).get('t', 0) if pp.get('trades') and pp.get('shell') else None
            if tp is None or tp > S11_PHONE_TOP_MAX:
                fails.append('%s: on a phone the trade list starts %s px under the board top; the limit is %d (757 since step 12) and it must not grow' % (nm, tp, S11_PHONE_TOP_MAX))
        legs = r.get('tradeLegs') or []
        if r.get('tradeRows') != n_rows:
            fails.append('%s: the trade list shows %s rows for %s trades' % (nm, r.get('tradeRows'), n_rows))
        bad = [x for x in legs if not LEG_RE.match(_plain(x) or '')]
        if bad:
            fails.append('%s: trade rows without family + run number: %s' % (nm, sorted(set(map(str, bad)))[:5]))
        elif len(fixture.get('trades_all') or []) <= 50:
            want = collections.Counter(expected_leg_name(t) for t in fixture.get('trades_all') or [])
            got = collections.Counter(legs)
            if got != want:
                fails.append('%s: trade rows name the wrong run: shown %s, want %s'
                             % (nm, dict(sorted(got.items())), dict(sorted(want.items()))))
        dashes = r.get('lineDashes') or []
        # board 183 (owner 11-25): every strategy line on the paper ledgers is solid, under MONO too
        if _lines_ok(r.get('lines'), WANT_LINES) and (len(dashes) != len(WANT_LINES) or set(dashes) != {'none'}):
            fails.append('%s: the strategy lines are not all solid (%r)' % (nm, dashes))
        if cfg['vp'] == 'phone' and (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways on a phone (scrollWidth %s > clientWidth %s; sticking out: %s)'
                         % (nm, r.get('scrollW'), r.get('clientW'), ', '.join(r.get('wide') or []) or '?'))
        if (r.get('appLen') or 0) < 3000:
            fails.append('%s: the board rendered almost nothing (%s chars)' % (nm, r.get('appLen')))
        if 'silent' in (r.get('fresh') or {}):
            fails.append('%s: the fresh doc (24 s old, in the session) shows %r' % (nm, r['fresh']['silent']))
        _judge_tiles(nm, r, expected_stats(fixture.get('trades_all') or []), fails)
        _judge_strip(nm, r, cfg['vp'], fails)
        if r.get('moreBtn') != 'false':
            fails.append('%s: the More stats fold is not there closed (aria-expanded=%r)' % (nm, r.get('moreBtn')))
        if r.get('oldStats'):
            fails.append('%s: the old stat tiles are still drawn beside the shared ones' % nm)
        if (r.get('old') or {}).get('oldMarks'):
            fails.append('%s: markers of the removed previous board are in the page: %s' % (nm, ', '.join(r['old']['oldMarks'])))
        if not r.get('top') or r['top'][0] != 'flat':
            fails.append('%s: the top bar WEBULL chip reads %r, want FLAT' % (nm, r.get('top')))
        _topbox(nm, r, fails)
        _hero_extras(nm, r, fixture, fails, colour=cfg['theme'] == 'dark')
        _next_absent(nm, r, fails)
    _judge_variants(data, fixture, fails, unfinished, why)
    _judge_tl(data, fixture, fails, unfinished, why)
    got_st = data.get('stats') or {}
    for sc_ in _stats_cases(fixture):
        nm, rg, doc, vp, cm = sc_['name'], sc_['range'], sc_['doc'], sc_['vp'], sc_['cal']
        tag = 'stats [%s]' % nm
        r = got_st.get(nm)
        if r is None:
            unfinished.append('%s: never ran (why=%s)' % (tag, why))
            continue
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('call'))))
            continue
        _errs(tag, r, fails)
        if r.get('badTok'):
            fails.append('%s: the page shows %r' % (tag, r['badTok']))
        _next_absent(tag, r, fails)
        tr = doc.get('trades_all') or []
        cut = _cutoff(rg, sc_['today'])
        want = expected_stats(tr, cut)
        n_plain = len([t for t in tr if not _is_shadow(t)])
        # redesign step 10: the count lives on the Net P&L tile's sub-line ('47 trades · 12 days'), the TRADES tile is gone
        n_want = 0 if want['net'][0] == '--' else int(want['net'][1].split(' ')[0])
        if (n_want == 0) != sc_['empty'] or (rg != 'ALL' and n_want == n_plain):
            fails.append('%s: the probe\'s own case is wrong: %s of %s trades in the range' % (tag, n_want, len(tr)))
        if any(_is_shadow(t) for t in tr):
            # a shadow row must change nothing: the tiles equal the fixture's own
            if want != expected_stats(fixture.get('trades_all') or [], cut):
                fails.append("%s: the probe's own case is wrong: its shadow row moved the recomputation" % tag)
            # ... and the hero and the trade list count the same trades as the stats (no shadow row anywhere)
            plain = [t for t in tr if not _is_shadow(t)]
            hero = money(_js_round(sum(qe_pnl_of(t) for t in plain) * 100) / 100.0)
            if r.get('heroBig') != hero:
                fails.append('%s: the hero reads %r, the trades without the shadow row make %s' % (tag, r.get('heroBig'), hero))
            if r.get('tradeRows') != min(len(plain), 50):
                fails.append('%s: the trade list shows %s rows, want %s (the shadow row left out)'
                             % (tag, r.get('tradeRows'), min(len(plain), 50)))
        _judge_tiles(tag, r, want, fails)
        _judge_strip(tag, r, vp, fails)
        _judge_more(tag, r, sc_, tr, cut, fixture, fails)
        _judge_list(tag, r.get('lg'), vp, sc_['theme'], doc, cut, rg, sc_['folds'], sc_['folds'], fails,
                    distance=not (sc_['more'] or sc_.get('list_open')), retired=sc_['retired'])
        if isinstance(doc.get('shadow_trades'), dict):
            _judge_shadow_block(tag, r, sc_, doc, got_st, fails)
        _judge_cal(tag, r.get('lgcal'), vp, sc_['theme'], doc, cut, cm, _cal_open_want(vp, sc_['cal_open']), sc_['today'], fails)
        _s11_order_problems(tag, r.get('s11') or {}, r.get('innerW') or 0, doc, fails)
        _frame_problems(tag, (r.get('s11') or {}).get('frame'), r.get('innerW') or 0, fails,
                        retired=bool(sc_['retired']) and RETIRED_KEY not in _positions(doc))
        _judge_tl_frame(tag, r.get('tl'), doc, cut, fails, vp=vp, theme=sc_['theme'], top_check=not (sc_['more'] or sc_.get('list_open')), today=sc_['today'],
                        none_text=('No trades \u00b7 %d more outside this range' % len(tl_range_rows(doc))) if sc_['empty'] else None)
        if nm == '$0 trade':
            if ' 1E' not in (want['winrate'][1] or ''):   # v91.72: the short win rate line ('14W 32L 1E')
                fails.append('%s: the probe\'s $0 fixture trade did not land (%r)' % (tag, want['winrate'][1]))
            cw = month_won(tr, cm)
            if r.get('calWon') != cw:
                fails.append("%s: the calendar's %s '%% won' reads %r, want %r (a $0 trade is neither a win nor a loss)"
                             % (tag, cm, r.get('calWon'), cw))
        if vp.startswith('phone') and (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways on a phone (sticking out: %s)' % (tag, ', '.join(r.get('wide') or []) or '?'))
    tg = data.get('tog')
    if tg is None:
        unfinished.append('strategy switch run: never ran (why=%s)' % why)
    elif tg.get('threw'):
        fails.append('strategy switch run: the probe itself threw -- %s' % _first(tg['threw']))
    elif not tg.get('has'):
        fails.append("strategy switch run: the probe's DIP #424 live variant is missing")
    else:
        d0, dx, d1, d2 = tg.get('def') or {}, tg.get('dipOff') or {}, tg.get('dipOn') or {}, tg.get('orbOff') or {}
        # board 477 (owner 12-31): the headline counts every strategy that ever traded; a switch changes the chart alone, whose total then says what it leaves out
        if 'DIP:1' not in (d0.get('sw') or []) or 'ORB:1' not in (d0.get('sw') or []):
            fails.append('strategy switch run: by default every strategy that traded should be on, the switches read %r' % d0.get('sw'))
        nets = [d.get('net') for d in (d0, dx, d1, d2)]
        if not nets[0] or len(set(nets)) != 1:
            fails.append('strategy switch run: a switch moved the headline (all on %r, DIP off %r, DIP on %r, ORB off %r)' % tuple(nets))
        if 'DIP:0' not in (dx.get('sw') or []) or not (dx.get('key') or '').startswith('Total, 1 off') or dx.get('curve') == d0.get('curve'):
            fails.append('strategy switch run: with DIP off the chart did not change or its total does not say so (%r, switches %r)' % (dx.get('key'), dx.get('sw')))
        if not (d2.get('key') or '').startswith('Total, 1 off') or d1.get('curve') == d2.get('curve'):
            fails.append('strategy switch run: with ORB off the chart did not change or its total does not say so (%r)' % d2.get('key'))
        if not (d0.get('key') or '').startswith('Total') or d1.get('key') != d0.get('key') or not _same_curve(d1.get('curve'), d0.get('curve')):
            fails.append('strategy switch run: with everything on the chart is not the full total again (%r, %r; curve %r, %r)' % (d0.get('key'), d1.get('key'), d0.get('curve'), d1.get('curve')))
        if d0.get('excl') or d1.get('excl') or dx.get('excl') != 'chart without DIP' or d2.get('excl') != 'chart without ORB':
            fails.append('strategy switch run: the note behind the status line must name what the CHART leaves out (%r)' % [d.get('excl') for d in (d0, dx, d1, d2)])
        if tg.get('shN'):
            if tg.get('shOnDef') or tg.get('shLinesDef'):
                fails.append('shadow switch run: a shadow leg is on by default (%s switches on, %s shadow lines)' % (tg.get('shOnDef'), tg.get('shLinesDef')))
            if tg.get('views'):
                fails.append('shadow switch run: %s LIVE / WHAT-IF button(s) on the board, want none (board 183)' % tg.get('views'))
            if not tg.get('shLines') or set(tg.get('shDash') or []) != {'none'}:
                fails.append('shadow switch run: switching a shadow leg on drew no solid shadow line on the chart (%s in the legend, dashes %r)' % (tg.get('shLines'), tg.get('shDash')))
            # board 183 (owner 11-25): a switched-on shadow leg is in the headline at once, and leaves it when it is switched off
            if tg.get('shNet') == d2.get('net') or (tg.get('shRow') or {}).get('off') is not False:
                fails.append('shadow switch run: a shadow leg on did not move the headline (%r -> %r), or its row is still dimmed (%r)' % (d2.get('net'), tg.get('shNet'), tg.get('shRow')))
            if tg.get('shNetL') != d2.get('net') or tg.get('shLinesL'):
                fails.append('shadow switch run: with the shadow leg off again the board is not the account (headline %r -> %r, shadow lines %r)'
                             % (d2.get('net'), tg.get('shNetL'), tg.get('shLinesL')))
            if not tg.get('shStored') or tg.get('shStored') == '[]':
                fails.append('shadow switch run: the shadow choice is not remembered (el_qb_sh_on = %r)' % tg.get('shStored'))
        else:
            fails.append('shadow switch run: the variant draws no shadow switch at all')
        # BOOK AS-IF on WEBULL PAPER. Owner 11-25 (board 183) + 11-30 (change log 93.30 / 93.31): every book leg the box does not trade is a row of the ONE
        # strategy list with a 'shadow' tag, its book chips and a switch; the book chips are one line above the rows; no Books panel, no LIVE / WHAT-IF
        # buttons, no what-if table. A switched-on leg is in the headline and the chart total (in QQQ dollars) until it is switched off again.
        bka = tg.get('bka') or {}
        if bka.get('threw') or not bka.get('s0'):
            fails.append('book as-if run: did not run -- %s' % _first(bka.get('threw') or 'no readout'))
        else:
            for k in ('s1', 's2', 's3', 's5', 's6'):
                if not bka.get(k):
                    fails.append('book as-if run: step %s did not run (a switch or the book chip could not be clicked)' % k)
            b0, b1, b2, b3, b5, b6 = (bka.get(k) or {} for k in ('s0', 's1', 's2', 's3', 's5', 's6'))
            grp = ['book', 'retired']
            _ml = bka.get('ml') or {}
            if _ml.get('err') or not _ml:
                fails.append('one strategy list: the case did not run: %s' % (_ml.get('err') or 'no readout'))
            else:
                if _ml.get('lists') != 1 or [g[0] for g in _ml.get('grps') or []] != grp:
                    fails.append('one strategy list: %r lists, groups %r, want one list with %r' % (_ml.get('lists'), _ml.get('grps'), grp))
                if sorted(x.get('id') for x in _ml.get('rows') or []) != ['DISC525_hybrid']:   # NOISE382_keel is the calculation of the live NOISE line, which has its own row (BKA_WB_REAL)
                    fails.append('one strategy list: ML legs listed %r, want DISC525_hybrid once and no second row for the live NOISE line' % ([x.get('id') for x in _ml.get('rows') or []],))
                for x in _ml.get('rows') or []:
                    if x.get('grp') != 'book' or x.get('kind') is not None or x.get('tags') != [] or x.get('sw') != 'bkasw':
                        fails.append("one strategy list: the ML leg %s is not a plain row of the list (no word tag) with its own switch: %r" % (x.get('id'), x))
                if '"DISC525_hybrid"' not in str(_ml.get('stored') or ''):
                    fails.append('one strategy list: the ML row switch did not write el_bka_on_qb (%r)' % (_ml.get('stored'),))
            gone = bka.get('gone') or {}
            if gone.get('panel') != 0 or gone.get('view') != 0:
                fails.append('book as-if run: %r Books panel(s) and %r LIVE / WHAT-IF button(s) on the board, want none' % (gone.get('panel'), gone.get('view')))
            chs = b0.get('chips') or []
            if sorted(chs) != ['#463', '30'] or not b0.get('chipsAbove') or not b0.get('inRail'):
                fails.append('book as-if run: book chips %r (above the rows %r, in the side panel %r), want 30 and #463 once each, none on' % (chs, b0.get('chipsAbove'), b0.get('inRail')))
            if [g[0] for g in b0.get('grps') or []] != grp or b0.get('lists') != 1 or any(g[1] for g in (b0.get('grps') or [])[:1]):
                fails.append('book as-if run: groups %r in %r list(s), want one list without a header, then the retired fold' % (b0.get('grps'), b0.get('lists')))
            leg0 = dict((x.get('id'), x) for x in b0.get('legs') or [])
            if sorted(x.get('id') for x in b0.get('legs') or []) != ['OPUS55a', 'PICK6', 'TTIBS300']:   # ORB #314 trades here, NOISE #422 is the box's own shadow leg; 'stk' has no chip, so its own leg OPUS86a has no row
                fails.append('book as-if run: the book rows are %r, want OPUS55a, PICK6 and TTIBS300 once each' % ([x.get('id') for x in b0.get('legs') or []],))
            orb = [x for x in b0.get('live') or [] if x.get('key') == 'ORB']
            if not orb or orb[0].get('kind') != 'live' or orb[0].get('on') is None or sorted(orb[0].get('tags') or []) != ['#463', '30']:
                fails.append("book as-if run: ORB #314 is not a 'live' row on its strategy switch with the chips of the two books that hold it: %r" % (orb,))
            # OPUS55a trades NQ: here its figures are the QQQ ones (12.50 - 3.10), never the NQ dollars (1,000 - 250)
            for lid, val, tags in (('OPUS55a', '+$9.40', ['#463']), ('PICK6', '+$300.00', ['30'])):
                x = leg0.get(lid) or {}
                if (x.get('kind'), x.get('grp'), x.get('sw'), x.get('on'), x.get('off'), sorted(x.get('tags') or []), x.get('val')) != (None, 'book', 'bkasw', 'false', True, tags, val):
                    fails.append("book as-if run: the %s row is not a dimmed row without a word tag, switch off, chips %r, %s: %r" % (lid, tags, val, x))
            x = leg0.get('TTIBS300') or {}
            if x.get('kind') is not None or x.get('sw') is not None or 'no QQQ conversion: probe: no QQQ close' not in (x.get('why') or '') or re.search(r'\d', x.get('val') or ''):
                fails.append('book as-if run: a leg with no QQQ series must have no $, no switch, and its reason in the row (%r)' % (x,))
            x = leg0.get('OPUS55a') or {}
            if 'Size~10 QQQ sh' not in (x.get('facts') or []) or 'SHADOW in QQQ' not in (x.get('desc') or '') or 'x 10 sh' not in (x.get('desc') or ''):
                fails.append("book as-if run: the OPUS55a row's expansion does not give its size (~10 QQQ sh) and the conversion rule (%r)" % (x,))
            if b0.get('sh') or b0.get('wi') or b0.get('whatif') is not None:
                fails.append('book as-if run: a book leg is counted before any switch was flipped (%r, total line %r)' % (b0.get('sh'), b0.get('whatif')))
            t0 = b0.get('tot')
            if b1.get('sh') != ['OPUS55a'] or [q[0] for q in b1.get('paths') or []] != ['OPUS55a'] or b1['paths'][0][3] != 'none':
                fails.append('book as-if run: switching OPUS55a on did not draw its one solid line (%r / %r)' % (b1.get('sh'), b1.get('paths')))
            if t0 is None or b1.get('tot') is None or round(b1['tot'] - t0, 2) != 9.4 or b1.get('wi'):
                fails.append('book as-if run: the chart total with OPUS55a on is not the account + its QQQ 9.40 (%r -> %r, extra what-if lines %r; the NQ dollars would be +750)' % (t0, b1.get('tot'), b1.get('wi')))
            m0, m1 = _lead_money(b0.get('net')), _lead_money(b1.get('net'))
            if None in (m0, m1) or round(m1 - m0, 2) != 9.4:
                fails.append('book as-if run: OPUS55a on did not move the headline by its 9.40 (%r -> %r)' % (b0.get('net'), b1.get('net')))
            on1 = dict((x.get('id'), x) for x in b1.get('legs') or []).get('OPUS55a') or {}
            if on1.get('on') != 'true' or on1.get('off') or bka.get('stored') != '["OPUS55a"]' or bka.get('stored2') != '[]' or bka.get('daily') != '1':
                fails.append('book as-if run: the OPUS55a switch does not read on, is not remembered, or it changed the STRATEGY LINES toggle (%r, %r, after off %r, lines %r)'
                             % (on1, bka.get('stored'), bka.get('stored2'), bka.get('daily')))
            for nm_, bx in (('OPUS55a switched off', b2), ('a second tap on the 30 chip', b6)):
                for k in ('net', 'tot', 'sh', 'paths', 'chips', 'whatif', 'curve'):
                    if bx.get(k) != b0.get(k) and not (k == 'curve' and _same_curve(bx.get(k), b0.get(k))):
                        fails.append('book as-if run: after %s the %s is not the account again (%r -> %r)' % (nm_, k, _first(str(b0.get(k)), 120), _first(str(bx.get(k)), 120)))
            if b5.get('sh') != ['PICK6'] or b5.get('tot') is None or t0 is None or round(b5['tot'] - t0, 2) != 300.0 or '30*' not in (b5.get('chips') or []) or '#463*' in (b5.get('chips') or []):
                fails.append('book as-if run: one tap on the 30 chip switched on %r (total %r -> %r, chips %r), want its one shadow leg PICK6, +300, only that chip lit'
                             % (b5.get('sh'), t0, b5.get('tot'), b5.get('chips')))
            for _nm, _bx in (('before', b0), ('on', b1), ('two on', b3), ('after', b2)):
                if _bx.get('kpi') or _bx.get('kslot'):
                    fails.append('book as-if run: a what-if KPI table is back (%s: %r part(s), slot %r px)' % (_nm, _bx.get('kpi'), _bx.get('kslot')))
                if _bx.get('strayTags'):
                    fails.append('board 159: a what-if / sized tag outside the chart bar (%s: %r)' % (_nm, _bx.get('strayTags')))
            # COLOURS: two shadow legs on = two different strokes; the row's dot, the legend and the readout in the chart carry the same colour
            pth = dict((x[0], x) for x in b3.get('paths') or [])
            sO, sP = (pth.get('OPUS55a') or [None, None])[1], (pth.get('PICK6') or [None, None])[1]
            if sorted(pth) != ['OPUS55a', 'PICK6'] or not sO or not sP or sO == sP or any(x[3] != 'none' for x in pth.values()):
                fails.append('shadow colours: two shadow legs on do not draw two solid lines in different colours (%r)' % (b3.get('paths'),))
            dots = dict((x.get('id'), x.get('dot')) for x in b3.get('legs') or [])
            lgm = dict((x[0], x) for x in b3.get('legsh') or [])
            hov = bka.get('hover') or {}
            hnm, hrows = dict((x[0], x[1]) for x in hov.get('names') or []), hov.get('rows') or []
            for lid, st, val in (('OPUS55a', sO, '+$9.40'), ('PICK6', sP, '+$300.00')):
                if not st or dots.get(lid) != st:
                    fails.append('shadow colours: the %s row dot %r does not match its line %r' % (lid, dots.get(lid), st))
                e = lgm.get(lid)
                if not e or e[1] != st or e[2]:   # owner 12-28 (board 406): no 'shadow' word on the key any more
                    fails.append('shadow colours: the legend has no %s entry in its colour, or it carries a shadow mark again: %r' % (lid, e))
                hr = [x for x in hrows if hnm.get(lid) and x[0] == '%s%s' % (hnm[lid], val)]
                if len(hr) != 1 or hr[0][1] != st:
                    fails.append('shadow colours: the readout in the chart has no %s %s in its colour %r (%r)' % (lid, val, st, hov))
        # v91.81 LEDGER VIEWS: LIVE | WHAT-IF, stacked DAILY bars, FIXED | RISK 1 %
        lv = tg.get('lgv') or {}
        if lv.get('threw') or not lv.get('a'):
            fails.append('ledger views run: did not run -- %s' % _first(lv.get('threw') or 'no readout'))
        else:
            la, lb, lc, ld, le, lf = (lv.get(k) or {} for k in ('a', 'b', 'c', 'd', 'e', 'f'))
            if la.get('size') != 'fixed' or la.get('tags') or la.get('wi') or la.get('viewBtns') != 0 or la.get('sizeBtns') != 4:
                fails.append('ledger views: with no shadow on the bar must read FIXED, untagged, with its 4 sizing buttons and no LIVE / WHAT-IF button (%r)' % (la,))
            # board 183 (owner 11-25): PICK6 as-if on (+300, -100) is in the hero, the tiles, the chart and the calendar at once
            if sorted(lb.get('wi') or []) != ['cal', 'stats']:
                fails.append('ledger views: a shadow on does not mark the tiles and the calendar (%r)' % (lb.get('wi'),))
            if lb.get('end') is None or la.get('end') is None or round(lb['end'] - la['end'], 2) != 200.0:
                fails.append('ledger views: the chart end %r with PICK6 on is not the account %r + its 200' % (lb.get('end'), la.get('end')))
            if None in (_lead_money(lb.get('big')), _lead_money(la.get('big'))) or round(_lead_money(lb['big']) - _lead_money(la['big']), 2) != 200.0 \
                    or lb.get('range') == la.get('range') or lb.get('stats') == la.get('stats'):
                fails.append('ledger views: PICK6 on did not move the hero by its 200 and the tiles with it (%r -> %r, %r -> %r)' % (la.get('big'), lb.get('big'), la.get('stats'), lb.get('stats')))
            for k in ('big', 'range', 'stats', 'end', 'wi', 'tags'):
                if ld.get(k) != la.get(k):
                    fails.append('ledger views: with PICK6 off again the %s is not the account again (%r -> %r)' % (k, la.get(k), ld.get(k)))
            st = lv.get('stack') or []
            if not st:
                fails.append('stacked bars: no stacked day bar with DAILY BARS on')
            seen = False
            for g in st:
                tot = round(sum(x[1] for x in g.get('segs') or []), 2)
                if abs(tot - (g.get('net') or 0)) > 0.011:
                    fails.append('stacked bars: %s segments add to %r, the day net is %r' % (g.get('d'), tot, g.get('net')))
                for k, v, fill, want in (g.get('segs') or []):
                    if k == 'PICK6':
                        seen = True
                    if k != 'other' and fill != want:
                        fails.append('stacked bars: %s segment %s is %r, its line colour is %r' % (g.get('d'), k, fill, want))
            if st and not seen:
                fails.append('stacked bars: the switched-on shadow leg PICK6 has no segment of its own')
            sz = lv.get('sz') or {}
            # v91.83: the fixture rows carry no stop_px, so every trade is 'no stop, fixed size' and RISK 1 % reads exactly FIXED
            if not le or le.get('size') != 'r1' or 'size' not in (le.get('tags') or []) or lv.get('storedSize') != 'r1':
                fails.append('sizing: RISK 1 %% did not show its tag or get remembered (%r)' % (le,))
            # board 202 (owner 11-30): a trade with no stop_px is sized off the risk its leg publishes - DIP #424, which has no price stop by design, at its worst
            # backtest loss (19.68 % of the entry price); a trade with neither keeps its FIXED $ (no median guess)
            wst = sz.get('worst') or []
            _tv = [v[2] for v in _variant_docs(fixture) if v[0].startswith('DIP #424 live: ORB + NOISE open')]      # the case this run draws
            want_n = len([t for t in (_tv[0].get('trades_all') if _tv else []) or [] if re.match(r'^DIP', str(t.get('leg') or ''))])
            if not sz or not wst or len(wst) != want_n or any(not re.match(r'^DIP', str(x.get('leg') or '')) for x in wst) or sz.get('riskN') != len(wst) \
                    or sz.get('fixN') != sz.get('n') - len(wst) or sz.get('off'):
                fails.append('sizing: only the %d DIP #424 trades (sized off their worst backtest loss) may leave their FIXED $ (%r)' % (want_n, sz))
            for x in wst:
                risk = x['ep'] * DIP_WORST_PCT
                if abs((x.get('risk') or 0) - risk) > 1e-6 or not x.get('units') or abs(x['usd'] - round(x['fx'] / x['sh'] * x['units'], 2)) > 0.011 \
                        or abs(x['units'] - math.floor(sz['start'] * 0.01 / risk)) > 1:      # the equity moves a little trade by trade
                    fails.append('sizing: the %s trade is not sized at 1 %% of about $%.2f over %.2f a share: %r' % (x.get('leg'), sz['start'], risk, x))
            _w = round(sum(x['usd'] - x['fx'] for x in wst), 2)
            if sz and abs((sz.get('sum') or {}).get('usd', 0) - (sz.get('sum') or {}).get('fx', 0) - _w) > 0.011:
                fails.append('sizing: the rows sum %r, FIXED sums %r, the sized DIP trades make %+.2f of difference' % ((sz.get('sum') or {}).get('usd'), (sz.get('sum') or {}).get('fx'), _w))
            hc = lv.get('heroCnt') or {}
            if sz and (str(hc.get('r')) != str(sz.get('riskN')) or str(hc.get('f')) != str(sz.get('fixN')) or 'risk-sized' not in (hc.get('txt') or '')):
                fails.append('sizing: the SIZE button does not count risk-sized vs fixed trades (%r, want %s and %s)' % (hc, sz.get('riskN'), sz.get('fixN')))
            if lv.get('noMedian'):
                fails.append('sizing: the median-loss fallback is still on the page (%r)' % (lv.get('noMedian'),))
            try:
                _src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html'), encoding='utf-8').read()
                for _bad in ('lgvMedianLoss', 'lgvFallbacks', 'median loss used'):
                    if _bad in _src:
                        fails.append('sizing: %r is still in index.html (no median fallback in the ledger sizing path)' % _bad)
            except OSError:
                pass
            # one row given stop_px = entry - 5: HAND figure = floor(start x 1 % / 0.50) shares (capped), $ = its fixed $ / its shares x those shares
            sp = lv.get('stop') or {}
            if not sp:
                fails.append('sizing: the stop_px row could not be set up (%r)' % (lv.get('stop'),))
            else:
                risk = abs(sp['ep'] - sp['st'])
                want_u = min(math.floor(sp['start'] * 0.01 / risk + 1e-9), sp['cap'])
                want_usd = round(sp['fx'] / sp['sh'] * want_u, 2)
                if (sp.get('fixed') is not False or sp.get('units') != want_u or abs((sp.get('usd') or 0) - want_usd) > 0.011
                        or sp.get('riskN') != 1 + len(wst) or sp.get('fixN') != sp.get('n') - 1 - len(wst) or sp.get('others') != len(wst) or sp.get('off')):
                    fails.append('sizing: the stop_px row is not the hand figure (%s sh, $%.2f; risk $%.2f/sh from $%.2f): %r'
                                 % (want_u, want_usd, risk, sp['start'], sp))
                lv['_want'] = (want_u, want_usd, risk)
            for k in ('big', 'range', 'stats', 'end'):
                if lf.get(k) != ld.get(k):
                    fails.append('sizing: FIXED is not the account again (%s %r -> %r)' % (k, ld.get(k), lf.get(k)))
            # ledgerfix5 E: the sized row's SHARES = the sized shares with 'traded N sh' in the hover; PTS the same per-share move as FIXED;
            # no separate SIZED column any more
            rR, rF = lv.get('rowR') or {}, lv.get('rowF') or {}
            if sp and lv.get('_want'):
                if not rR or rR.get('q') != str(lv['_want'][0]) or ('traded %g sh' % sp['sh']) not in (rR.get('ttl') or ''):
                    fails.append('ledgerfix5 E: under RISK 1 %% the sized trade SHARES cell reads %r, want %s sh with "traded %g sh" in its hover' % (rR, lv['_want'][0], sp['sh']))
                if not rF or rR.get('pts') != rF.get('pts') or rR.get('pts') in (None, '--') or (rF.get('size') or '') != ('%g' % sp['sh']):
                    fails.append('ledgerfix5 E: PTS must not move with sizing and FIXED SHARES stays as traded (RISK %r / FIXED %r)' % (rR, rF))
            # ledgerfix5 C, changed by the owner 12-28 (board 406): a calculated trade takes a place on the page like any other, so every day net is the
            # whole day. Cut to 5 rows only the newest calculated trade is listed; with every row drawn both are, and the count says so
            pg, pa = lv.get('shPg') or {}, lv.get('shAll') or {}
            if pg.get('threw') or len(pg.get('rows') or []) != 1 or str(pg.get('tag')) != '1' or not pg.get('more') or (pg.get('drawn') or 0) > 13:   # whole days: 12 real trades (a DIP lot counts since board 477) + the calculated one
                fails.append('ledgerfix5 C: with the page cut to 5 trades only the newest PICK6 calculated row may be listed and counted (%r)' % (pg,))
            if len(pa.get('rows') or []) != 2 or str(pa.get('tag')) != '2':
                fails.append('ledgerfix5 C: with every trade drawn both PICK6 calculated rows (oldest + newest day) must be listed and counted (%r)' % (pa,))
            if any(x.get('dim') for x in pg.get('rows') or []):   # owner 12-28 (board 406)
                fails.append('ledger rows: the calculated trades are greyed out again (%r)' % (pg.get('rows'),))
            sR = lv.get('shR') or {}
            u0 = (sR.get('tU') or {}).get('0')
            if not (isinstance(u0, (int, float)) and u0 > 0) or sR.get('byTrade') is not True or (sR.get('tFix') or {}).get('1') is not True:
                fails.append('ledgerfix5 D: RISK 1 %% did not size the PICK6 shadow trade from its risk_usd (%r)' % (sR,))
            else:
                # R6 (11-22): PICK6 is a stock leg in FILE units (0.1 / 1.0), sized in 0.01 steps (was whole shares)
                want_u = round(math.floor((sR.get('start') or 0) * 0.01 / 2 / 0.01 + 1e-9) * 0.01, 6)
                qs = sorted((r.get('q') or '') for r in (sR.get('rows') or []))
                if abs(u0 - want_u) > 1e-6 or qs != sorted(['%g' % round(want_u, 3), 'fixed']):
                    fails.append('ledgerfix5 D/E: the PICK6 shadow sized at %r (cells %r), want floor(start %r x 1 %% / $2) in 0.01 file units = %r and one fixed (no stop)' % (u0, qs, sR.get('start'), want_u))
                if sorted(r.get('pts') for r in (sR.get('rows') or [])) != sorted(r.get('pts') for r in (lv.get('shF') or [])):
                    fails.append('ledgerfix5 E: the shadow PTS moved with sizing (%r / %r)' % (sR.get('rows'), lv.get('shF')))
            if sR.get('szCol'):
                fails.append('ledgerfix5 E: the separate SIZED column is still drawn (%r cells)' % sR.get('szCol'))
            say_lf5 = ('  ledgerfix5: C %s shadow rows listed with the page cut to 5 (+%s shadow tag); D PICK6 risk_usd $2 -> %r sh at RISK 1 %%, cells %r; '
                       'E sized trade SHARES %r (hover %r), PTS RISK %r = FIXED %r'
                       % (len(pg.get('rows') or []), pg.get('tag'), u0, [r.get('q') for r in (sR.get('rows') or [])], rR.get('q'), rR.get('ttl'), rR.get('pts'), rF.get('pts')))
            print(say_lf5)
        if tg.get('stored') != '["ORB"]':
            fails.append('strategy switch run: the choice is not remembered for this viewer (el_qb_legs_off = %r, want ["ORB"])' % tg.get('stored'))
    isc = data.get('iscroll')
    if isc is None:
        unfinished.append('trade table scroll run: never ran (why=%s)' % why)
    elif isc.get('threw'):
        fails.append('trade table scroll run: the probe itself threw -- %s' % _first(isc['threw']))
    elif not isc.get('has') or not isc.get('before'):
        fails.append('trade table scroll run: the trade table could not be scrolled (%r)' % isc)
    elif abs((isc.get('after') or 0) - isc['before']) > 2:
        fails.append('trade table scroll run: a refresh moved the trade table from %s px to %s px - the reader is shot back to the top (owner 11-18)'
                     % (isc['before'], isc.get('after')))
    res = data.get('inter')
    if res is None:
        unfinished.append('interaction run: never ran (why=%s)' % why)
    elif res.get('threw') and not res.get('seed'):
        fails.append('interaction run: the probe itself threw -- %s' % _first(res['threw']))
    else:
        tag = 'interaction run'
        if res.get('seed') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(res.get('seed'))))
        if res.get('threw'):
            fails.append('%s: %s' % (tag, _first(res['threw'])))
        _errs(tag, res.get('errs') or {}, fails)
        o, c = res.get('open') or {}, res.get('closed') or {}
        if o.get('expanded') != 'true' or not o.get('engu') or o.get('stored') != '1':
            fails.append('%s: the Retired group (the probe files ENGU-Q under it) did not open with ENGU-Q in it and the choice kept (%s)' % (tag, o))
        if c.get('expanded') != 'false' or c.get('rows'):
            fails.append('%s: the Retired group did not close again (%s)' % (tag, c))
        sc = res.get('scrub') or {}
        if not sc:
            fails.append('%s: no chart to scrub' % tag)
        else:
            if sc.get('bigStart') != '$0.00' or 'start of the range' not in (sc.get('todayStart') or ''):
                fails.append('%s: a scrub at the range start did not write $0.00 / start of the range into the hero '
                             '(got %r / %r)' % (tag, sc.get('bigStart'), sc.get('todayStart')))
            if sc.get('bigEnd') != money(closed):
                fails.append('%s: a scrub at the last day reads %r, want the closed P&L of record %s'
                             % (tag, sc.get('bigEnd'), money(closed)))
            if not sc.get('held') or sc.get('heldAfter'):
                fails.append('%s: the live redraw hold did not follow the scrub (held=%s, after=%s)'
                             % (tag, sc.get('held'), sc.get('heldAfter')))
            if not sc.get('sameSvg'):
                fails.append('%s: the scrub re-rendered the chart' % tag)
            if sc.get('bigAfter') != sc.get('big0') or sc.get('todayAfter') != sc.get('today0'):
                fails.append('%s: leaving the chart did not put the hero back (%r -> %r)'
                             % (tag, sc.get('big0'), sc.get('bigAfter')))
        lg = res.get('legend') or {}
        if not lg.get('off') or 'ORB' not in (lg.get('stored') or ''):
            fails.append('%s: switching the ORB line off was not remembered (%s)' % (tag, lg))
        fo = res.get('fold') or {}
        if not fo:
            fails.append('%s: no More stats fold ([data-lgmore="qb"])' % tag)
        else:
            if fo.get('before') != 'false' or fo.get('open') != 'true' or fo.get('panel') != 'shown' or fo.get('stored') != '1':
                fails.append('%s: More stats did not open on a tap (aria-expanded %s -> %s, panel %s, stored %r)'
                             % (tag, fo.get('before'), fo.get('open'), fo.get('panel'), fo.get('stored')))
            if (fo.get('groups') or [])[:4] != ['Returns', 'Risk', 'Mix', 'Account']:
                fails.append('%s: More stats groups are %r, want Returns, Risk, Mix, Account' % (tag, fo.get('groups')))
            miss = [a for a in ACCOUNT_ROWS if not any(x.startswith(a) for x in (fo.get('acct') or []))]
            if miss:
                fails.append('%s: the Account group is missing %s (has %r)' % (tag, miss, fo.get('acct')))
            if fo.get('bad'):
                fails.append('%s: More stats shows %r' % (tag, fo['bad']))
            # on ALL the Webull rows against the fixture (Book figure over the same trades as Broker made)
            fvals = fo.get('vals') or {}
            for k, w in expected_more(fixture.get('trades_all') or []).items():
                if fvals.get(k) != w:
                    fails.append('%s: More stats %s reads %r on ALL, the fixture says %r'
                                 % (tag, k.split('|')[1], fvals.get(k), w))
            if fo.get('closed') != 'false' or fo.get('panelAfter') != 'hidden' or fo.get('stored2') != '0':
                fails.append('%s: More stats did not close again (aria-expanded %s, panel %s, stored %r)'
                             % (tag, fo.get('closed'), fo.get('panelAfter'), fo.get('stored2')))
        _judge_inter_ledger(tag, res, fixture, fails)
        _judge_filters_run(tag, res.get('filt'), fails)
    _judge_s11_run(data.get('s11'), fixture, fails)
    # ?oldboards=1 no longer changes anything: the second page load draws the plain laptop / MONO board
    r = cases.get('flagpage')
    plain = cases.get('laptop/mono') or {}
    if r is None:
        unfinished.append('flagpage: never ran (why=%s)' % why)
    elif r.get('call') != 'OK':
        fails.append('flagpage: renderApp threw -- %s' % _first(r.get('call')))
    else:
        _errs('flagpage', r, fails)
        for k, what in (('statTilesAll', 'shared stat tiles'), ('stats', 'tile values'), ('moreBtn', 'More stats fold'), ('calWon', 'calendar'),
                        ('tradeRows', 'trade rows'), ('tradeLegs', 'trade strategies')):
            if r.get(k) != plain.get(k):
                fails.append('flagpage: ?oldboards=1 does not draw the plain page %s (%r, plain %r)' % (what, r.get(k), plain.get(k)))
        for k, what in (('chart', 'shared chart'), ('retired', 'Retired group')):
            if bool(r.get(k)) != bool(plain.get(k)):
                fails.append('flagpage: ?oldboards=1 does not draw the plain page %s (%r, plain %r)' % (what, bool(r.get(k)), bool(plain.get(k))))
        if not r.get('statTilesAll') or not r.get('chart') or r.get('oldStats') or r.get('oldChart'):
            fails.append('flagpage: ?oldboards=1 does not draw the shared tiles and chart alone (tiles %s, chart %s, old tiles %s, old chart %s)'
                         % (r.get('statTilesAll'), bool(r.get('chart')), r.get('oldStats'), r.get('oldChart')))
        _flag_problems('flagpage', r, plain, fails)
    if fails:
        return FAIL, fails, notes, data, True
    if unfinished:
        return INCONCLUSIVE, unfinished, notes, data, True
    return PASS, [], notes, data, False


def _keeps_problems(tag, r, ex, fails):
    """The post-landing keeps on one variant (review 2026-10-07 section 4): the host line, the broker line, the strategy TODAY figure, the hero alarm
    chips, the share check, the Orders card's sentence, the daily stop's own words."""
    if ex.get('host'):
        want_st, subs, green = ex['host']
        h = r.get('host')
        if not h:
            fails.append("%s: the System fold has no 'Running on <host> - one-computer check' line ([data-qbhost])" % tag)
        else:
            if h[0] != want_st:
                fails.append('%s: the host line is marked %r, want %r (%r)' % (tag, h[0], want_st, h[1]))
            for s in subs:
                if s not in (h[1] or ''):
                    fails.append('%s: the host line reads %r, want %r in it' % (tag, h[1], s))
            if bool(h[2]) != green:
                fails.append('%s: the host line %s green, want %s (%r)' % (tag, 'draws' if h[2] else 'has no', 'green OK' if green else
                                                                            'no green: the check is only as current as the doc', h[1]))
    if ex.get('legtodayval') and r.get('legTodayVal') != ex['legtodayval']:
        fails.append("%s: the NOISE row's TODAY figure reads %r, want %r (today.legs_record, else the page's own sum on the box's day)"
                     % (tag, r.get('legTodayVal'), ex['legtodayval']))
    flags = r.get('flags') or {}
    for k, want in (ex.get('flags_has') or {}).items():
        if k == FILLS_CHIP and fills_chip_key(flags):
            k = fills_chip_key(flags)
        if flags.get(k) != want:
            fails.append('%s: the hero chip %s is %s, want it drawn %s (chips: %r)' % (tag, k, 'missing' if k not in flags else 'drawn ' + flags[k], want, flags))
    for k in ex.get('flags_lacks') or []:
        if any(k in f for f in flags):
            fails.append('%s: the hero shows a %s chip on a doc that has none (chips: %r)' % (tag, k, flags))
    if ex.get('recon_is'):
        st, start = ex['recon_is']
        if r.get('recon') != st or not (r.get('reconTxt') or '').startswith(start):
            fails.append('%s: the share check reads %r (%s), want %s starting %r' % (tag, r.get('reconTxt'), r.get('recon'), st, start))
    for s in ex.get('ordmode_has') or []:
        if s not in (r.get('ordMode') or ''):
            fails.append('%s: the Orders card (System) reads %r, want %r in it' % (tag, r.get('ordMode'), s))
    for s in ex.get('stop_has') or []:
        if s not in (r.get('stopTxt') or ''):
            fails.append('%s: the daily stop line reads %r, want %r in it' % (tag, r.get('stopTxt'), s))
    for s in ex.get('stop_lacks') or []:
        if s in (r.get('stopTxt') or ''):
            fails.append('%s: the daily stop line reads %r, it must not say %r' % (tag, r.get('stopTxt'), s))


def _held_problems(tag, r, ex, fails):
    """HOLD OVERNIGHT (owner GO 2026-10-09, MANAGER #106): ENGU-Q's lot carried past the close on purpose (the probe's held lot: ENGU-Q
    itself is a no-order tracker since 2026-10-09). Its row is a BOOK row (a retired leg that holds a position, owner decision 9) whose tag is
    the side pill then HELD, with one plain line carrying the gap; the detail, the hero note, the Account words and header and the daily stop's
    caption say the same; none of it is drawn red or amber (never an alarm, never 'stuck')."""
    want = ex['held']
    h = r.get('held') or {}

    def t(k):
        v = h.get(k)
        return v[0] if isinstance(v, list) else v
    if h.get('side') != 'LONG':
        fails.append("%s: ENGU-Q's side pill reads %r, want LONG" % (tag, h.get('side')))
    if ex.get('hero_today') and _nopct(r.get('heroToday')) != _today_first(ex['hero_today']):
        fails.append("%s: the hero's today line reads %r, want %r (a carried lot counts from the prior close, nothing of it before the "
                     "open; a lot entered today in full)" % (tag, r.get('heroToday'), _today_first(ex['hero_today'])))
    if t('pill') != 'HELD':
        fails.append('%s: the ENGU-Q row has no HELD tag beside its side pill (%r)' % (tag, h.get('pill')))
    if want['line'] not in (t('line') or ''):
        fails.append("%s: ENGU-Q's held line reads %r, want %r" % (tag, t('line'), want['line']))
    if t('note') is not None:
        fails.append('%s: the hero says %r about the held lot; that line belongs in the ENGU-Q row (owner 10-31)' % (tag, t('note')))
    if ex.get('open_leg') == 'ENGUQ' and t('gap') != want['gap']:
        fails.append("%s: ENGU-Q's opened detail says %r under HELD OVERNIGHT, want %r" % (tag, t('gap'), want['gap']))
    if h.get('acct') != want['acct']:
        fails.append('%s: the Account position line says %r about the held lot, want %r' % (tag, h.get('acct'), want['acct']))
    asum = h.get('acctSum') or ''
    if not asum.endswith(want['acct_sum']) or ' open' in asum:
        fails.append("%s: the Account fold's header reads %r, want it to end with %r (a held lot is not counted as open)"
                     % (tag, asum, want['acct_sum']))
    if not (h.get('listSum') or '').endswith('1 held'):
        fails.append("%s: the Strategies fold's header reads %r, want it to end with '1 held'" % (tag, h.get('listSum')))
    if want['stop_tip'] not in (h.get('stopTip') or ''):
        fails.append("%s: the daily stop's caption reads %r, want %r in it" % (tag, h.get('stopTip'), want['stop_tip']))
    if ex.get('theme', 'dark') == 'dark':
        loud = ['%s %r' % (k, h[k][0]) for k in ('line', 'gap', 'note') if isinstance(h.get(k), list) and h[k][1] != 'ok']
        if loud:
            fails.append('%s: the held lot is drawn as an alarm (red or amber): %s' % (tag, ', '.join(loud)))
        if isinstance(h.get('pill'), list) and h['pill'][1] != 'warn':
            fails.append("%s: the HELD tag is drawn %s, want the warning token --warn (owner 10-31: a warning has its own colour)" % (tag, h['pill'][1]))
    groups = (r.get('lg') or {}).get('groups') or []
    if any(g.get('key') == 'retired' for g in groups):
        fails.append('%s: a Retired fold is drawn while ENGU-Q holds its lot (a retired leg that holds a position is a BOOK row)' % tag)
    book = [g for g in groups if g.get('key') == 'book']
    row = [x for x in (book[0].get('rows') if book else None) or [] if x.get('key') == 'ENGUQ']
    if not row:
        fails.append('%s: no ENGU-Q row under BOOK while it holds its lot' % tag)
    else:
        tg = _after_params(row[0].get('tag') or '')
        if not tg.startswith('LONG') or 'HELD' not in tg:
            fails.append("%s: ENGU-Q's row tag reads %r, want its side LONG then HELD" % (tag, tg))
        if ex.get('vp', 'laptop').startswith('phone'):
            hmax = PHONE_ROW_MAX_H + (PHONE_ROW_OPEN_H if row[0].get('open3') else 0)
            if row[0].get('h', 0) > hmax or not row[0].get('h'):
                fails.append('%s: on a phone the ENGU-Q row is %s px tall, want one line (1 to %d px)' % (tag, row[0].get('h'), hmax))
        elif not (row[0].get('rowOpen') or '').startswith('open '):
            # owner 2026-11-08: the headline IS the equity now, so what sits under it is the open part
            fails.append("%s: ENGU-Q's row shows %r under its number, want 'open ±$X' under the equity while it holds its lot" % (tag, row[0].get('value2')))


def _dip_problems(tag, r, ex, fails):
    """DIP #424 LIVE (owner GO 2026-10-10, MANAGER #115): the seven one-lot exec legs are ONE strategy on the board - one BOOK row 'DIP #424'
    whose tag is LONG then HELD and whose live line reads 'Long 42 . 7 lots @ avg ...', its held words grey (never red or amber), one line on a
    phone; one hero note and one Account line with the lots counted; the top chip and the Account / Strategies headers count strategies; trade
    rows 'DIP #424 . RSI' and a DIP chip that keeps exactly the family's trades; one chart line; its own rail BESIDE the daily stop (never inside
    the stop's block, never named in the stop's words) and DIP never counted in the stop; no raw exec leg name (DIP_RSI) anywhere; the Shadow
    fold's DIP #424 KEEL / fixed 1.245 rows unchanged; on a 375x812 phone the trade list still starts within 757 px."""
    want = ex['dip']
    g = r.get('dip') or {}
    groups = (r.get('lg') or {}).get('groups') or []
    book = [x for gg in groups if gg.get('key') == 'book' for x in gg.get('rows') or []]
    names = [x.get('name') for x in book]
    if names != want['book']:
        fails.append("%s: the BOOK rows are %r, want %r (DIP #424's seven lots are ONE row)" % (tag, names, want['book']))
    row = [x for x in book if x.get('key') == 'DIP']
    if not row:
        fails.append('%s: no DIP #424 row under BOOK while the box trades its legs' % tag)
    else:
        row = row[0]
        tg = _after_params(row.get('tag') or '')
        if not tg.startswith('LONG') or 'HELD' not in tg:
            fails.append("%s: the DIP #424 row's tag reads %r, want its side LONG then HELD" % (tag, tg))
        # owner 2026-11-08: the one big figure is realized in the range PLUS the open position, so
        #   this expectation adds the lots the case is holding to the family's closed figure. The
        #   realized figure itself is still checked - in the expander, where it now lives.
        _wv = want['value'][0]
        _op = (row.get('rowOpen') or '')
        if _op.startswith('open '):
            _wv = signed(round(_money_val(want['value'][0]) + _money_val(_op[5:]), 2))
        if (row.get('value'), _v2_base(row.get('sub'))) != (_wv, want['value'][1]):
            fails.append("%s: the DIP #424 row reads %r / %r under its name, want %r / %r (its family's closed trades in the range PLUS its open lots)"
                         % (tag, row.get('value'), row.get('sub'), _wv, want['value'][1]))
        if (row.get('facts') or {}).get('Realized in range') not in (None, want['value'][0]):
            fails.append("%s: the DIP #424 row's expander says its realized figure is %r, the fixture says %r"
                         % (tag, row['facts'].get('Realized in range'), want['value'][0]))
        hmax = PHONE_ROW_MAX_H + (PHONE_ROW_OPEN_H if row.get('open3') else 0)
        if want.get('phone_row') and (not row.get('h') or row['h'] > hmax):
            fails.append('%s: on a phone the DIP #424 row is %s px tall, want one line (1 to %d px)' % (tag, row.get('h'), hmax))
    live = g.get('live') or ''
    for s in (want['live'], want['open'], want['line']):
        if s not in live:
            fails.append("%s: the DIP #424 row's position line reads %r, want %r in it" % (tag, live, s))
    if (g.get('rowRail') or None) != want.get('row_rail'):
        fails.append("%s: the DIP #424 row's rail line reads %r, want %r" % (tag, g.get('rowRail'), want.get('row_rail')))
    if g.get('note') is not None:
        fails.append("%s: the hero says %r about DIP #424's held lots; that line belongs in the DIP #424 row (owner 10-31)" % (tag, g.get('note')[0]))
    acct = g.get('acct') or []
    if len(acct) != 1 or not acct[0].startswith(want['acct']) or not acct[0].endswith(want['acct_pnl']):
        fails.append("%s: the Account lists DIP #424 as %r, want ONE line %r ... %s" % (tag, acct, want['acct'], want['acct_pnl']))
    if len(g.get('acctPos') or []) != want['acct_lines']:
        fails.append('%s: the Account lists %d positions, want %d (a strategy a line): %r' % (tag, len(g.get('acctPos') or []), want['acct_lines'], g.get('acctPos')))
    h = r.get('held') or {}
    asum = h.get('acctSum') or ''
    if not asum.endswith(want['acct_sum']):
        fails.append("%s: the Account fold's header reads %r, want it to end with %r (a strategy counts once)" % (tag, asum, want['acct_sum']))
    ls = h.get('listSum') or ''
    if not ls.startswith(want['list_sum'][0]) or not ls.endswith(want['list_sum'][1]):
        fails.append("%s: the Strategies fold's header reads %r, want %r ... %r" % (tag, ls, want['list_sum'][0], want['list_sum'][1]))
    if ex.get('theme', 'dark') == 'dark':
        loud = ['%s %r' % (k, g[k][0]) for k in ('line', 'gap', 'note', 'acctHeld') if isinstance(g.get(k), list) and g[k][1] != 'ok']
        if loud:
            fails.append('%s: the held DIP #424 lots are drawn as an alarm (red or amber): %s' % (tag, ', '.join(loud)))
        if isinstance(g.get('pill'), list) and g['pill'][1] != 'warn':
            fails.append("%s: DIP #424's HELD tag is drawn %s, want the warning token --warn (owner 10-31)" % (tag, g['pill'][1]))
    # the daily stop: DIP never counted in it, its rail never inside its block or its words
    if want['stop'] not in (r.get('stopTxt') or ''):
        fails.append("%s: the daily stop reads %r, want %r (DIP #424 is not in the $400 stop)" % (tag, r.get('stopTxt'), want['stop']))
    sw = g.get('stopWords') or ''
    if 'DIP' in sw or '800' in sw or 'held overnight lot' in sw:
        fails.append("%s: the daily stop's own words name DIP #424, its rail or its held lots (%r): DIP is not in the $400 stop" % (tag, sw))
    rails = g.get('rails') or []
    if len(rails) != want.get('rails_n', 1):
        fails.append("%s: DIP #424's rail line is drawn %d times, want %d (once beside each daily stop shown)" % (tag, len(rails), want.get('rails_n', 1)))
    for x in rails:
        if x.get('inStop'):
            fails.append("%s: DIP #424's rail is drawn INSIDE the daily stop's block (%r)" % (tag, x.get('txt')))
        if (x.get('st'), x.get('txt')) != tuple(want['rail']):
            fails.append("%s: DIP #424's rail line reads %r (%s), want %r (%s)" % (tag, x.get('txt'), x.get('st'), want['rail'][1], want['rail'][0]))
        if ex.get('theme', 'dark') == 'dark' and x.get('col') != want.get('rail_col', 'ok'):
            fails.append("%s: DIP #424's rail line is drawn %s, want %s" % (tag, x.get('col'), want.get('rail_col', 'ok')))
    # the trade list: the mechanism on each DIP row, the DIP chip, never a raw exec leg name
    legs = r.get('tradeLegs') or []
    miss = [n for n in want['trades'] if n not in legs]
    if miss:
        fails.append('%s: the trade list lacks %r (a DIP lot names family, run and mechanism); rows %r' % (tag, miss, sorted(set(legs))[:8]))
    if g.get('raw'):
        fails.append('%s: the board shows raw DIP exec leg names %r (DIP #424 is one strategy)' % (tag, g['raw']))
    sym = g.get('sym') or []
    if len(sym) != len(want['trades']) or any(x[1] is not False for x in sym):
        fails.append("%s: the DIP trade rows' strategy cells are %r ([words, cut]), want %d rows none cut (the mechanism goes under the name on a "
                     "narrow list)" % (tag, sym, len(want['trades'])))
    chips = [c[1] for c in g.get('chips') or [] if c[0] == 'DIP']
    if chips != [want['chip']]:
        fails.append("%s: the trade list's DIP chip reads %r, want one chip %r (chips %r)" % (tag, chips, want['chip'], g.get('chips')))
    if ex.get('dip_chip'):
        dc = r.get('dipChip') or {}
        if sorted(dc.get('legs') or []) != sorted(want['trades']):
            fails.append('%s: the DIP chip leaves %r in the list, want exactly %r' % (tag, dc.get('legs') if 'legs' in dc else dc, sorted(want['trades'])))
    if not ex.get('vp', 'laptop').startswith('phone') and not _lines_ok(r.get('lines'), want['lines']):
        fails.append("%s: the chart legend lines are %r, want %r (DIP #424's lots on ONE line)" % (tag, r.get('lines'), want['lines']))
    if ex.get('open_leg') == 'DIP' and not ex.get('vp', 'laptop').startswith('phone'):
        for s in want['detail']:
            if s not in (g.get('detail') or ''):
                fails.append("%s: the DIP #424 row's detail reads %r, want %r in it" % (tag, g.get('detail'), s))
    if want.get('rail_cfg') and want['rail_cfg'] not in (g.get('railCfg') or ''):
        fails.append("%s: the Rails fold's DIP #424 item reads %r, want %r in it" % (tag, g.get('railCfg'), want['rail_cfg']))
    if want.get('top_max'):
        tp = _shadow_phone_top(r)
        if tp is None or tp > want['top_max']:
            fails.append('%s: on a 375x812 phone the trade list starts %s px under the board top with DIP #424 held, want at most %d'
                         % (tag, tp, want['top_max']))
    if want.get('shadow'):
        sh = [x for gg in groups if gg.get('key') == 'shadow' for x in gg.get('rows') or [] if x.get('key') != RETIRED_KEY]
        if sorted(x.get('label') or x.get('name') for x in sh) != sorted(SHADOW_ROW_ORDER):
            fails.append('%s: the shadow rows read %r, want %r (unchanged beside the live leg)'
                         % (tag, [x.get('label') or x.get('name') for x in sh], SHADOW_ROW_ORDER))
        for x in sh:
            if x.get('label') in SHADOW_DIP_OPEN and x.get('open') != SHADOW_DIP_OPEN[x['label']]:
                fails.append("%s: the Shadow fold's %s row reads %r, want %r" % (tag, x['label'], x.get('open'), SHADOW_DIP_OPEN[x['label']]))
        if [gg.get('key') for gg in groups][:2] != ['book', 'shadow']:
            fails.append('%s: the list holds the row kinds %r, want live and shadow rows (then retired)' % (tag, [gg.get('key') for gg in groups]))


def _next_absent(tag, r, fails):
    """NEXT TRADE (item 53): a doc with no next_trade block draws no next-trade line and no Rails TOTAL CAP row."""
    if r.get('next'):
        fails.append('%s: the board draws next-trade lines %r on a doc with no next_trade block (it must draw nothing then)'
                     % (tag, dict((k, (v or {}).get('line')) for k, v in r['next'].items())))
    if r.get('caprow') is not None:
        fails.append('%s: the Rails fold draws a TOTAL CAP row %r on a doc with no next_trade block' % (tag, r['caprow']))


def _next_problems(tag, r, ex, fails):
    """NEXT TRADE (item 53), against the variant's NEXT_WANT entry (pinned by hand): a next-trade line under exactly the rows it names (ORB and
    NOISE only while flat, DIP #424 whenever the block has it), its words exact or their start; grey (--text4) on a silent box, an engine with no
    new bar or a failed preview, --text3 otherwise; open only where the variant opened it; the rows a tap opened, each holding its words, the
    $400 daily stop never under DIP #424; the Last 5 count; the tooltips; the Rails TOTAL CAP row; in MONO no hue anywhere in a line; no raw DIP
    exec leg name; and a tap that opens the NOISE list, keeps it through a redraw and shuts it, the row's own detail untouched."""
    want = ex['next']
    got = r.get('next') or {}
    for k, w in sorted((want.get('lines') or {}).items()):
        g = got.get(k)
        if w is None:
            if g is not None:
                fails.append("%s: %s draws a next-trade line %r, want none under its row" % (tag, k, g.get('line')))
        elif g is None:
            fails.append('%s: %s has no next-trade line under its row, want %r' % (tag, k, w))
        elif g.get('line') != w:
            fails.append("%s: %s's next-trade line reads %r, want %r" % (tag, k, g.get('line'), w))
    for k, w in sorted((want.get('starts') or {}).items()):
        line = (got.get(k) or {}).get('line')
        if not (line or '').startswith(w):
            fails.append("%s: %s's next-trade line reads %r, want it to start %r" % (tag, k, line, w))
    for k, w in sorted((want.get('grey') or {}).items()):
        g = got.get(k)
        if g is not None and (bool(g.get('grey')) if w else bool(g.get('t3'))) is not True:
            fails.append("%s: %s's next-trade line is drawn %s, want %s" % (tag, k, (g.get('cols') or ['?'])[0],
                         'grey (--text4: the box is silent or the engine sent no new bar)' if w else '--text3'))
    for k, w in sorted((want.get('expanded') or {}).items()):
        g = got.get(k)
        if g is not None and (g.get('expanded'), g.get('body') is not None) != (w, w == 'true'):
            fails.append("%s: %s's next-trade list is %s (aria-expanded %r), want it %s" % (tag, k, 'open' if g.get('body') is not None else 'shut',
                         g.get('expanded'), 'open' if w == 'true' else 'shut'))
    for k, rows in sorted((want.get('body') or {}).items()):
        b = (got.get(k) or {}).get('body')
        if b is None:
            fails.append("%s: %s's next-trade list is not open, want its rows %r" % (tag, k, sorted(rows)))
            continue
        for lab, subs in sorted(rows.items()):
            v = b.get(lab)
            if v is None:
                fails.append("%s: %s's next-trade list has no %r row (rows %r)" % (tag, k, lab, sorted(b)))
                continue
            for s in subs:
                if s not in v:
                    fails.append("%s: %s's %r row reads %r, want %r in it" % (tag, k, lab, v, s))
    for k, rows in sorted((want.get('body_not') or {}).items()):
        b = (got.get(k) or {}).get('body') or {}
        for lab, subs in sorted(rows.items()):
            for sub in subs:
                if sub in (b.get(lab) or ''):
                    fails.append("%s: %s's %r row reads %r, want no %r in it" % (tag, k, lab, b.get(lab), sub))
    for k, labs in sorted((want.get('body_lacks') or {}).items()):
        b = (got.get(k) or {}).get('body') or {}
        for lab in labs:
            if lab in b:
                fails.append("%s: %s's next-trade list has a %r row (%r), want none there" % (tag, k, lab, b[lab]))
    for k, n in sorted((want.get('n5') or {}).items()):
        if (got.get(k) or {}).get('n5') != n:
            fails.append("%s: %s's Last 5 trades row lists %r trades, want %d (its family's own closed trades)" % (tag, k, (got.get(k) or {}).get('n5'), n))
    for k, l5 in sorted((want.get('l5') or {}).items()):
        if (got.get(k) or {}).get('l5') != l5:
            fails.append("%s: %s's Last 5 trades row lists %r, want %r (newest first)" % (tag, k, (got.get(k) or {}).get('l5'), l5))
    for k in want.get('allgrey') or []:
        g = got.get(k)
        if g is not None and g.get('offGrey'):
            fails.append("%s: %s's next-trade block draws %s, want every figure grey like its line (last-known: --text4, labels --text5)"
                         % (tag, k, ', '.join(g['offGrey'][:3])))
    for k, t in sorted((want.get('titles') or {}).items()):
        if (got.get(k) or {}).get('title') != t:
            fails.append("%s: %s's next-trade tooltip reads %r, want %r" % (tag, k, (got.get(k) or {}).get('title'), t))
    if 'cap' in want and r.get('caprow') != want['cap']:
        fails.append("%s: the Rails TOTAL CAP (ALL LEGS) row reads %r, want %r" % (tag, r.get('caprow'), want['cap']))
    if want.get('mono'):
        for k, g in sorted(got.items()):
            hued = [c for c in g.get('cols') or [] if not _grey(c)]
            if hued:
                fails.append("%s: %s's next-trade line draws a hue in MONO (%s)" % (tag, k, ', '.join(hued[:3])))
    raw = sorted(set(m for g in got.values() for s in [g.get('line') or ''] + list((g.get('body') or {}).values())
                     for m in re.findall(r'DIP_[A-Z]+', s or '')))
    if raw:
        fails.append('%s: a next-trade line names raw DIP exec legs %r (DIP #424 is one strategy)' % (tag, raw))
    if want.get('click'):
        c = r.get('nextClick') or {}
        if c.get('err'):
            fails.append('%s: the next-trade tap run threw -- %s' % (tag, _first(c['err'])))
        for st, (exp, body), what in (('before', ('false', False), 'starts shut'), ('open', ('true', True), 'opens on a tap'),
                                      ('redraw', ('true', True), 'stays open through a redraw'), ('shut', ('false', False), 'shuts on a second tap')):
            s = c.get(st) or {}
            if (s.get('exp'), bool(s.get('body'))) != (exp, body):
                fails.append("%s: NOISE's next-trade list does not %s: aria-expanded %r, its rows %s" % (tag, what, s.get('exp'), 'drawn' if s.get('body') else 'not drawn'))
        if c.get('row0') != c.get('row1'):
            fails.append("%s: tapping NOISE's next-trade line also flipped its row's own detail (%r -> %r)" % (tag, c.get('row0'), c.get('row1')))
        # the keyboard: a button in the tab order, Enter opens and Space shuts it, and the focus comes back to it after each redraw
        if (c.get('role'), c.get('tabindex')) != ('button', '0'):
            fails.append("%s: NOISE's next-trade header is not a keyboard button (role %r, tabindex %r; want 'button', '0')"
                         % (tag, c.get('role'), c.get('tabindex')))
        for st, fs, (exp, body), what in (('kopen', 'kfocus1', ('true', True), 'open on Enter'), ('kshut', 'kfocus2', ('false', False), 'shut on Space')):
            s = c.get(st) or {}
            if (s.get('exp'), bool(s.get('body'))) != (exp, body):
                fails.append("%s: NOISE's next-trade list does not %s: aria-expanded %r, its rows %s" % (tag, what, s.get('exp'), 'drawn' if s.get('body') else 'not drawn'))
            if c.get(fs) != 'NOISE':
                fails.append("%s: after %s the focus is on %r, want NOISE's next-trade header again (a keyboard user loses their place)"
                             % (tag, 'Enter' if st == 'kopen' else 'Space', c.get(fs)))


def _judge_variants(data, fixture, fails, unfinished, why):
    """The freshness variants: each chip, label and the top bar chip, against what the variant's
    clock and doc say they must be."""
    got_all = data.get('vars')
    for nm, _now, _doc, ex in _variant_docs(fixture):
        tag = 'freshness [%s]' % nm
        r = (got_all or {}).get(nm)
        if r is None:
            unfinished.append('%s: never ran (why=%s)' % (tag, why))
            continue
        if r.get('call') != 'OK':
            fails.append('%s: renderApp threw -- %s' % (tag, _first(r.get('call'))))
            continue
        if r.get('sampleErr'):
            fails.append('%s: the probe could not read the page -- %s' % (tag, _first(r['sampleErr'])))
            continue
        _errs(tag, r, fails)
        if r.get('after') not in (None, 'OK'):
            fails.append('%s: the probe step after the render threw -- %s' % (tag, _first(r.get('after'))))
        if r.get('wantsLiveHome') is not False:
            fails.append('%s: the full-doc listener would run on HOME (%r) -- it must be the board\'s only: about 134 KB '
                         'per snapshot, 0.7 GB a day per visible device against the 10 GiB a month cap' % (tag, r.get('wantsLiveHome')))
        if r.get('wantsLiveBoard') is not True:
            fails.append('%s: the doc listener would not run on the WEBULL PAPER board (%r)' % (tag, r.get('wantsLiveBoard')))
        if r.get('timer') != 'number':
            fails.append('%s: the 30 s freshness timer is not running (_qbFreshTimer is %r) -- a page left open never '
                         'turns stale while the box is silent (finding 8)' % (tag, r.get('timer')))
        if r.get('badTok'):
            fails.append('%s: the page shows %r' % (tag, r['badTok']))
        if ex.get('vp', 'laptop') != 'laptop' and (r.get('scrollW') or 0) > (r.get('clientW') or 0) + 1:
            fails.append('%s: the page scrolls sideways at %s (sticking out: %s)'
                         % (tag, ex.get('vp'), ', '.join(r.get('wide') or []) or '?'))
        if ex.get('visread') and r.get('visRead') != ex['visread']:
            fails.append('%s: reads when the page is shown again [HOME 60 s after the last, HOME 400 s after, board 60 s after] '
                         'are %r, want %r -- away from the board at most one per 5 min (each is the whole doc)'
                         % (tag, r.get('visRead'), ex['visread']))
        if ex.get('cachesnap') and r.get('cantRead') is not True:
            fails.append("%s: after a cached listener snapshot qbCantRead() is %r, want true -- a copy from this browser's "
                         'cache is not a read, so the page must not start blaming the box' % (tag, r.get('cantRead')))
        if ex.get('top_hidden'):
            b = r.get('topBox')
            if r.get('top') is not None or (b and b.get('disp') != 'none'):
                fails.append('%s: the top bar shows a WEBULL chip %r for an account with no Webull box' % (tag, r.get('top')))
        else:
            _topbox(tag, r, fails)
        if ex.get('pin'):
            p = r.get('pin') or {}
            if not p.get('tbH1'):
                fails.append('%s: the probe could not measure the top bar and sub-tab strip (%r)' % (tag, p))
            else:
                # v90.32, the owner's ONE HEADER LINE: a long chip must NOT grow the bar any more.
                #   This used to assert the opposite - that the long stale text wrapped the phone top
                #   bar onto a second line - because that was how the bar behaved, and the pin check
                #   below needed a height change to be worth making. The chips now sit on the pinned
                #   second row and the bar's height is fixed, so the premise is inverted: the bar
                #   stays the height it was, and the pin check below is still measured against it.
                if (p.get('tbH0') or 0) != p['tbH1']:
                    fails.append('%s: a longer WEBULL chip changed the phone top bar height (%r to %r px) - the header is '
                                 'one line and must not grow with the text in it' % (tag, p.get('tbH0'), p['tbH1']))
                if p.get('subStyleTop') != '%dpx' % p['tbH1'] or p.get('subTop', 0) < p.get('tbBottom', 0) - 1:
                    fails.append('%s: after the read the sticky sub-tab strip is pinned at %s (top %s) under a %s px top bar '
                                 '(bottom %s, scrolled %s) -- it slides under the bar' % (tag, p.get('subStyleTop'), p.get('subTop'),
                                 p['tbH1'], p.get('tbBottom'), p.get('scrollY')))
        if ex.get('calendar'):
            want_cal = [False, True, True, 780, True]
            try:
                got_cal = json.loads(r.get('cal') or 'null')
            except Exception:
                got_cal = r.get('cal')
            if got_cal != want_cal:
                fails.append('%s: the session calendar reads %r for [Thanksgiving 2026-11-26 open?, Fri 2027-12-31 open?, '
                             '2027-12-30 open?, close of 2026-11-27 in minutes, 2026-10-05 open?], want %r'
                             % (tag, got_cal, want_cal))
        if ex.get('tab'):
            # another tab: only the top bar chip is the board's business there
            if r.get('tab') != ex['tab']:
                fails.append('%s: the probe could not open %s (activeTab=%r)' % (tag, ex['tab'], r.get('tab')))
            if tuple(r.get('top') or ()) != tuple(ex['top'] or ()):
                fails.append('%s: the top bar WEBULL chip is %r away from the board, want %r' % (tag, r.get('top'), ex['top']))
            continue
        _keeps_problems(tag, r, ex, fails)
        fresh = r.get('fresh') or {}
        names = {'silent': 'BOX SILENT', 'keel': 'KEEL', 'publish': 'UPDATES FAILING', 'pubgap': 'UPDATES PAUSED',
                 'tickgap': 'BOX STALLED', 'noread': 'THIS PAGE CANNOT READ'}
        for k, label in names.items():
            want = ex.get(k)
            if want is None and k in fresh:
                fails.append('%s: the hero shows %r, want no %s chip' % (tag, fresh[k], label))
            elif want is not None and fresh.get(k) != want:
                fails.append('%s: the hero %s chip reads %r, want %r' % (tag, label, fresh.get(k), want))
        today = r.get('heroToday') or ''
        # owner 11-21 (ONE HERO GRID): the day word is the row's label, so it leads the line
        if ex.get('today') and not today.startswith(ex['today'] + ' '):
            fails.append('%s: the hero today line reads %r, want it to start with %r' % (tag, today, ex['today']))
        if tuple(r.get('top') or ()) != tuple(ex['top']):
            fails.append('%s: the top bar WEBULL chip is %r, want %r' % (tag, r.get('top'), ex['top']))
        strip = r.get('strip') or ''
        for s in ex.get('strip_has') or []:
            if s not in strip:
                fails.append('%s: the status strip lacks %r (reads %r)' % (tag, s, strip))
        for s in ex.get('strip_lacks') or []:
            if s in strip:
                fails.append('%s: the status strip says %r (reads %r)' % (tag, s, strip))
        for key, what in (('stop', 'daily-stop caption'), ('orders', "orders header"), ('legtoday', "NOISE leg's today label")):
            got = (r.get(key) or '').upper() if key == 'legtoday' and r.get(key) else r.get(key)
            if key in ex and got != ex[key]:
                fails.append('%s: the %s is dated %r, want %r' % (tag, what, r.get(key), ex[key]))
        if ex.get('orders') and ex['orders'] != 'today' and ('Orders on ' + ex['orders']) not in (r.get('ordersTxt') or ''):
            fails.append('%s: the orders header reads %r' % (tag, r.get('ordersTxt')))
        if ex.get('stop') and ex['stop'] != 'today' and ('from ' + ex['stop']) not in (r.get('stopTxt') or ''):
            fails.append('%s: the daily-stop caption reads %r, want "from %s"' % (tag, r.get('stopTxt'), ex['stop']))
        if ex.get('asof_has') and ex['asof_has'] not in (r.get('asof') or ''):
            fails.append('%s: the Account line reads %r, want %r' % (tag, r.get('asof'), ex['asof_has']))
        if 'eq_stale' in ex and bool(r.get('eqStale')) != ex['eq_stale']:
            fails.append('%s: the Account STALE flag is %s, want %s' % (tag, bool(r.get('eqStale')), ex['eq_stale']))
        if ex.get('eq_why') and ex['eq_why'] not in (r.get('eqWhy') or ''):
            fails.append('%s: the Account STALE flag says why as %r, want it to contain %r' % (tag, r.get('eqWhy'), ex['eq_why']))
        if ex.get('keelwarn'):
            # owner 11-30 (change log 93.27): a warning is ONE orange dot right after the name, its sentence in the dot's hover and at the top of the row's expansion
            kr = [x for g in (r.get('lg') or {}).get('groups') or [] for x in g.get('rows') or [] if x.get('key') == 'NOISE']
            dot, wt = (kr[0].get('warnDot') if kr else None) or '', r.get('warnTok') or {}
            if not dot.startswith(ex['keelwarn']) or ex['keelwarn'] not in (r.get('keelwarn') or ''):
                fails.append("%s: the NOISE row's warning dot says %r and its expansion %r, want both to say %r" % (tag, dot, r.get('keelwarn'), ex['keelwarn']))
            if (r.get('keelPill') or {}).get('dotCol') != wt.get('warn'):
                fails.append("%s: the NOISE row's warning dot is drawn %r, want its own token --warn %r" % (tag, (r.get('keelPill') or {}).get('dotCol'), wt.get('warn')))
            if wt.get('warn') and wt.get('warn') == wt.get('yellow'):
                fails.append('%s: the warning token --warn is the same colour as --yellow (%r)' % (tag, wt.get('warn')))
        if ex.get('silent') and ex.get('mini_silent') and r.get('miniSilent') != ex['mini_silent']:
            fails.append('%s: the Orders summary reads %r, want %r' % (tag, r.get('miniSilent'), ex['mini_silent']))
        # LEDGER step 11: the Orders fold's own one-line header (the mode, the daily stop used out of its limit, its state)
        osm = r.get('ordSum') or ''
        if ex.get('ordsum_start') and not osm.startswith(ex['ordsum_start']):
            fails.append('%s: the Orders fold header reads %r, want it to start with %r' % (tag, osm, ex['ordsum_start']))
        for s in ex.get('ordsum_has') or []:
            if s not in osm:
                fails.append('%s: the Orders fold header reads %r, want %r in it' % (tag, osm, s))
        for s in ex.get('ordsum_lacks') or []:
            if s in osm:
                fails.append('%s: the Orders fold header reads %r, it must not say %r' % (tag, osm, s))
        # finding 8: neither Orders view may still claim the frozen mode while the box is silent
        stale_like = bool(ex.get('silent') or ex.get('noread'))
        if stale_like:
            want_pill = 'BOX SILENT' if ex.get('silent') else 'NO STATUS'
            if r.get('miniPill') != want_pill:
                fails.append('%s: the sidebar Orders pill reads %r on a stale copy, want %s' % (tag, r.get('miniPill'), want_pill))
            # a page that cannot read is not the box's fault: amber, never BOX SILENT's red
            want_col, bad_col = ('var(--attn-red)', 'var(--warn)') if ex.get('silent') else ('var(--warn)', 'var(--attn-red)')
            for what, h in (('sidebar Orders pill', r.get('miniPillHtml')), ('Orders card pill (System)', r.get('ordModeHtml'))):
                if h is not None and (want_col not in h.split('</span>')[0] or bad_col in h.split('</span>')[0]):
                    fails.append('%s: the %s is not drawn in %s (%r)' % (tag, what, want_col, _first(h, 160)))
            if 'Sending orders' in (r.get('miniTxt') or ''):
                fails.append('%s: the sidebar Orders summary still says it is sending orders (%r)' % (tag, r.get('miniTxt')))
        if ex.get('ordmode'):
            om = r.get('ordMode') or ''
            if not om.startswith(ex['ordmode']) or 'Sending orders' in om or om.startswith('PAPER'):
                fails.append('%s: the Orders card (System) reads %r, want it to start with %r and not say '
                             'PAPER / Sending orders' % (tag, om, ex['ordmode']))
        # finding 9: every figure from an earlier trading day is dimmed
        if ex.get('today') and ex['today'] != 'today':
            for key, what in (('opNotToday', "hero's day line"), ('opStop', 'daily-stop bar'), ('opLegToday', "NOISE leg's day figure")):
                if r.get(key) is None or r[key] >= 1:
                    fails.append('%s: the %s from %s is drawn at opacity %r, want it dimmed' % (tag, what, ex['today'], r.get(key)))
        # finding 24: the Account change carries its own date and is dimmed when it is not today's
        # (every variant's balance was read on the doc's own trading day, so the two dates agree)
        if ex.get('today'):
            want_chg = ex['today']
            if r.get('eqChg') != want_chg:
                fails.append('%s: the Account change is labelled %r, want %r' % (tag, r.get('eqChg'), want_chg))
            elif want_chg != 'today' and (r.get('eqChgOp') is None or r['eqChgOp'] >= 1):
                fails.append('%s: the Account change from %s is not dimmed (opacity %r)' % (tag, want_chg, r.get('eqChgOp')))
            elif want_chg == 'today' and r.get('eqChgOp') is not None and r['eqChgOp'] < 1:
                fails.append("%s: today's Account change is dimmed (opacity %r)" % (tag, r.get('eqChgOp')))
        if stale_like:
            if r.get('recon') != 'stale' or 'as of ' not in (r.get('reconTxt') or ''):
                fails.append('%s: the Account reconcile line reads %r (%s) on a silent box, want it grey with its time'
                             % (tag, r.get('reconTxt'), r.get('recon')))
        elif r.get('recon') == 'stale':
            fails.append('%s: the Account reconcile line is greyed although the box is not silent' % tag)
        if ex.get('keelline') and ex['keelline'] not in (r.get('keelLine') or ''):
            fails.append('%s: the NOISE KEEL line reads %r, want it to contain %r' % (tag, r.get('keelLine'), ex['keelline']))
        if ex.get('lasttick') and r.get('lastTick') != ex['lasttick']:
            fails.append('%s: System LAST TICK reads %r, want %r' % (tag, r.get('lastTick'), ex['lasttick']))
        # finding 8: a flag the box wrote is only as current as the doc -- grey while the box is silent
        nr = (r.get('flags') or {}).get('NOT READY')
        if nr is None:
            fails.append("%s: the box's NOT READY flag is missing from the hero (flags %r)" % (tag, r.get('flags')))
        elif stale_like != (nr == 'grey'):
            fails.append("%s: the box's NOT READY flag is drawn %s, want %s" % (tag, nr, 'grey' if stale_like else 'in colour'))
        if ex.get('legpill') and r.get('legPill') != ex['legpill']:
            fails.append("%s: the NOISE row's position pill (%r) is drawn %s, want %s"
                         % (tag, r.get('legPillTxt'), r.get('legPill'), ex['legpill']))
        if ex.get('live_has') and ex['live_has'] not in (r.get('liveLine') or ''):
            fails.append("%s: the NOISE row's position line reads %r, want it to contain %r" % (tag, r.get('liveLine'), ex['live_has']))
        if ex.get('live_lacks') and ex['live_lacks'] in (r.get('liveLine') or ''):
            fails.append("%s: the NOISE row's position line reads %r, it must not say %r" % (tag, r.get('liveLine'), ex['live_lacks']))
        for key, what in (('openpnl', 'Open figure'), ('unreal', 'UNREALIZED figure')):
            if ex.get(key) and r.get(key if key != 'openpnl' else 'openPnl') != ex[key]:
                fails.append("%s: the NOISE row's %s is drawn %s, want %s"
                             % (tag, what, r.get(key if key != 'openpnl' else 'openPnl'), ex[key]))
        # keeps checklist: the hero's broker line and chips, the Account share check, the System host line
        _hero_extras(tag, r, _doc, fails, stale_like=stale_like, colour=ex.get('theme', 'dark') == 'dark', ex=ex,
                     sys_open=bool(ex.get('system') or ex.get('ordmode')))
        _hero_qual_problems(tag, r, _doc, fails)
        if ex.get('dip'):
            _dip_problems(tag, r, ex, fails)
        if ex.get('next'):
            _next_problems(tag, r, ex, fails)
        else:
            _next_absent(tag, r, fails)
        if ex.get('held'):
            _held_problems(tag, r, ex, fails)
        elif ex.get('hero_today') and _nopct(r.get('heroToday')) != _today_first(ex['hero_today']):
            fails.append("%s: the hero's today line reads %r, want %r (a held trade closed today counts from the prior close)"
                         % (tag, r.get('heroToday'), _today_first(ex['hero_today'])))
        if ex.get('scrub'):
            # owner 11-21 (ONE HERO GRID): the scrub's row is 'on <day> ARROW -$X' - the figure is the resting one, after the day label
            want = ' ' + (ex.get('hero_today') or '')[:-len(' today')]
            if not _nopct(r.get('scrubTodayEnd') or '').endswith(want):
                fails.append("%s: a scrub to the chart's last point writes %r into the today line, want it to end %r (the resting "
                             "figure: the line must not move when the mouse comes in)" % (tag, r.get('scrubTodayEnd'), want))
            if r.get('scrubTodayAfter') != r.get('heroToday'):
                fails.append('%s: leaving the chart did not put the today line back (%r -> %r)'
                             % (tag, r.get('heroToday'), r.get('scrubTodayAfter')))


def _report(t0, attempt, may_retry, chrome, alt_index, fixture):
    verdict, msgs, notes, data, retry = attempt
    first = None
    if verdict != PASS and retry and may_retry:
        first = (verdict, msgs)
        print('WEBULLPROBE: attempt 1 did not pass, retrying once before blocking -- %s'
              % ('; '.join(msgs[:2]) or 'no detail'))
        verdict, msgs, notes, data, retry = _attempt(chrome, alt_index, fixture)
    elapsed = time.time() - t0
    data = data or {}
    if verdict == INCONCLUSIVE:
        print('WEBULLPROBE: INCONCLUSIVE -- %s' % ('; '.join(msgs[:3]) if msgs else 'no detail'))
        return INCONCLUSIVE
    if verdict == FAIL:
        print('WEBULLPROBE: FAIL (VERSION=%s, %.1fs%s, %d problem(s))'
              % (data.get('VERSION'), elapsed, ', both attempts' if first else '', len(msgs)))
        seen = set()
        for f in msgs:
            if f not in seen and len(seen) < (10 ** 6 if os.environ.get('PROBE_SHOW_ALL') else 25):
                seen.add(f)
                print('  - ' + f)
        for n in notes[:6]:
            print('  note: ' + n)
        return FAIL
    lap = (data.get('cases') or {}).get('laptop/dark') or {}
    cal0, lg0 = lap.get('lgcal') or {}, lap.get('lg') or {}
    book = ' | '.join('%s %s' % (x.get('name'), x.get('value')) for g in lg0.get('groups') or [] if g.get('key') == 'book'
                      for x in g.get('rows') or [])
    pg = ((((data.get('cases') or {}).get('phone/dark') or {}).get('lg') or {}).get('geo')) or {}
    tlp = (((data.get('tl') or {}).get('phone 375x812') or {}).get('list') or {}).get('geo') or {}
    pnl_ = ((((data.get('tl') or {}).get('panel laptop 1366x768 glass') or {}).get('steps') or {}).get('open') or {}).get('read') or {}
    pnp_ = ((((data.get('tl') or {}).get('panel phone 375x812 glass') or {}).get('steps') or {}).get('open') or {}).get('read') or {}
    pnl_r, pnp_r = pnl_.get('rect') or {}, pnp_.get('rect') or {}
    shp = (data.get('stats') or {}).get("the box's shadow block, ENGU-Q held (ALL, 375x812, MONO)") or {}
    shl = (data.get('stats') or {}).get("the box's shadow block, ENGU-Q held (ALL, both folds open)") or {}
    shg = [g for g in ((shl.get('lg') or {}).get('groups') or []) if g.get('key') == 'shadow']
    sh_rows = (shg[0].get('rows') or []) if shg else []
    shg_geo = (shp.get('lg') or {}).get('geo') or {}
    print('WEBULLPROBE: PASS (VERSION=%s, %d cases + interaction + %d stats cases + %d trade list runs + %d freshness variants + the ?oldboards=1 page, %.1fs; '
          'laptop chart %spx, %s dates, %s price labels, %s caveat days, marker %r; tiles %s; calendar %s %s; list %s, %s; '
          'phone trade list %s px under the board top, its frame %s px (limit %d); '
          'trade panel %sx%s px on a laptop, a sheet %sx%s px on a phone, %d panel runs + %d widths; '
          'shadow fold %r, phone trade list with the shadow block %s)'
          % (data.get('VERSION'), len(CASES), len(data.get('stats') or {}), len(data.get('tl') or {}), len(data.get('vars') or {}), elapsed, lap.get('chartH'),
             lap.get('chartDates'), lap.get('chartTicks'), lap.get('chartBands'), lap.get('markText'),
             ' | '.join('%s %s' % (x[0], x[1]) for x in (lap.get('stats') or [])),
             cal0.get('title'), (cal0.get('sum') or '').split(' · ')[0], lg0.get('count'), book,
             (pg.get('histTop') or 0) - (pg.get('shellTop') or 0), tlp.get('frameTop'), TL_FRAME_TOP_MAX,
             pnl_r.get('w'), pnl_r.get('h'), pnp_r.get('w'), pnp_r.get('h'), len(PN_RUNS), 2 * len(PN_WIDTHS),
             ' | '.join('%s %s%s' % (x.get('name'), x.get('value'), (' (' + x['open'] + ')') if x.get('open') else '') for x in sh_rows),
             '%s px (frame %s px)' % ((shg_geo.get('histTop') or 0) - (shg_geo.get('shellTop') or 0), _shadow_phone_top(shp))))
    _lv = (data.get('tog') or {}).get('lgv') or {}
    _sz, _sp = _lv.get('sz') or {}, _lv.get('stop') or {}
    print('  sizing v91.83: RISK 1 %%, no stop_px on any row -> %s of %s trades fixed, range $%s = FIXED $%s; one row given stop_px %s under entry %s '
          '-> %s sh, $%s (fixed $%s), range $%s; no median fallback'
          % (_sz.get('fixN'), _sz.get('n'), (_sz.get('sum') or {}).get('usd'), (_sz.get('sum') or {}).get('fx'),
             _sp.get('st'), _sp.get('ep'), _sp.get('units'), _sp.get('usd'), _sp.get('fx'), (_sp.get('sum') or {}).get('usd')))
    if first:
        print('  FLAKE: attempt 1 did not pass on this same file, the retry did. It said:')
        for f in first[1][:4]:
            print('    - ' + f)
    for n in notes[:6]:
        print('  note: ' + n)
    return PASS


def _selftest_one(path):
    """One broken copy in a process of its own (for --jobs): (exit code, the probe's own first lines)."""
    for _ in range(2):
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__), '--file', path, '--no-retry'], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=1500)
        except Exception as e:
            return INCONCLUSIVE, ['probe process failed: %s' % e]
        if r.returncode != INCONCLUSIVE:     # a page that did not boot on a busy box gets one more try
            break
    return r.returncode, (r.stdout or '').strip().splitlines()[:4]


def selftest(jobs=1, only=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    # newline-blind: a Windows checkout writes index.html (and this file's multi-line anchors) with CRLF, a Linux one with LF - both are
    #   compared as LF, and each broken copy is written LF
    src = io.open(os.path.join(ROOT, 'index.html'), encoding='utf-8', newline='').read().replace('\r\n', '\n')
    t0 = time.time()
    tmpdir = tempfile.mkdtemp(prefix='webullprobe-selftest-')
    bad = []
    try:
        built = []
        only_set = set(n.strip() for n in only.split(',') if n.strip()) if only else None
        if only_set is not None:
            unknown = sorted(only_set - set(m[0] for m in MUTANTS))
            if unknown:
                print('SELFTEST: ERROR -- --only names no such mutant: %s (the names are the first item of each MUTANTS entry in tools/webull_board_probe.py)'
                      % ', '.join(unknown))
                return FAIL
        for name, anchor, repl, why in MUTANTS:
            if only_set is not None and name not in only_set:
                continue
            anchor, repl = anchor.replace('\r\n', '\n'), repl.replace('\r\n', '\n')
            n = src.count(anchor)
            if n != 1:
                print('SELFTEST: INCONCLUSIVE -- mutant %r cannot be built: its anchor appears %d times in '
                      'index.html (expected once). Update MUTANTS in tools/webull_board_probe.py: %r'
                      % (name, n, anchor))
                return INCONCLUSIVE
            path = os.path.join(tmpdir, 'index_%s.html' % name)
            io.open(path, 'w', encoding='utf-8', newline='').write(src.replace(anchor, repl))
            built.append((name, why, path))
        if jobs > 1:
            # the broken copies run side by side, each in its own process; the verdicts print in the order they finish
            import concurrent.futures as _cf
            retry = []
            with _cf.ThreadPoolExecutor(max_workers=jobs) as ex:
                futs = dict((ex.submit(_selftest_one, path), (name, why)) for name, why, path in built)
                for f in _cf.as_completed(futs):
                    name, why = futs[f]
                    code, head = f.result()
                    if only_set is not None:
                        print('-- mutant %s (%s): %s (exit %d): %s' % (name, why, 'caught' if code == FAIL else 'NOT caught', code,
                                                                       ' | '.join(h.strip()[:230] for h in head[:3] if h.strip())))
                    else:
                        print('-- mutant %s (%s): expect FAIL -> exit %d: %s' % (name, why, code, (head[0] if head else '')[:200]))
                    if code == INCONCLUSIVE:
                        retry.append((name, why, futs[f]))
                    elif code != FAIL:
                        bad.append('mutant %s was NOT caught (exit %d) -- the gate has gone blind to: %s' % (name, code, why))
            # a page that did not boot with other copies running beside it (twice) is run once more alone before it counts as not caught
            paths = dict((nm, pth) for nm, _w, pth in built)
            for name, why, _ in retry:
                code, head = _selftest_one(paths[name])
                print('-- mutant %s (%s): INCONCLUSIVE under parallel load, alone: %s (exit %d): %s'
                      % (name, why, 'caught' if code == FAIL else 'NOT caught', code, (head[0] if head else '')[:200]))
                if code != FAIL:
                    bad.append('mutant %s was NOT caught (exit %d) -- the gate has gone blind to: %s' % (name, code, why))
        else:
            for name, why, path in built:
                print('-- mutant %s (%s): expect FAIL' % (name, why))
                code = main(['--file', path, '--no-retry'])
                if code == INCONCLUSIVE:     # a page that did not boot on a busy box gets one more try
                    code = main(['--file', path, '--no-retry'])
                if only_set is not None:
                    print('   -> mutant %s: %s (exit %d)' % (name, 'caught' if code == FAIL else 'NOT caught', code))
                if code != FAIL:
                    bad.append('mutant %s was NOT caught (exit %d) -- the gate has gone blind to: %s' % (name, code, why))
        if not only_set:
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
    if only_set:
        print('SELFTEST (only %d mutants): PASS -- all caught (%.1fs)' % (len(built), time.time() - t0))
        return PASS
    print('SELFTEST: PASS -- gate caught %d/%d broken builds and passed the current one (%.1fs)'
          % (len(MUTANTS), len(MUTANTS), time.time() - t0))
    return PASS


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--file', default=None, help='gate this file as if it were index.html')
    ap.add_argument('--no-retry', action='store_true', help='do not re-render a failed attempt')
    ap.add_argument('--part', default=None, help='K/N: this part of the page loads, one Chrome at a time; the last part judges all (tools/page_parts.py)')
    ap.add_argument('--selftest', action='store_true',
                    help='assert FAIL on every MUTANT of index.html, then PASS on the real file')
    ap.add_argument('--only', default=None, help='with --selftest: only these mutants (comma separated names), and skip the final run on the current file')
    ap.add_argument('--jobs', type=int, default=0,
                    help='with --selftest: how many broken copies to run side by side (default: 4, or fewer on a small machine; 1 = one by one)')
    args = ap.parse_args(argv)
    if args.only is not None and not args.selftest:
        ap.error('--only needs --selftest')
    if args.selftest:
        return selftest(args.jobs if args.jobs > 0 else min(4, max(1, (os.cpu_count() or 2) // 3)), args.only)
    t0 = time.time()
    alt_index = os.path.abspath(args.file) if args.file else None
    if alt_index and not os.path.isfile(alt_index):
        print('WEBULLPROBE: INCONCLUSIVE -- --file not found: %s' % alt_index)
        return INCONCLUSIVE
    if not os.path.isfile(FIXTURE):
        print('WEBULLPROBE: INCONCLUSIVE -- fixture missing: %s' % FIXTURE)
        return INCONCLUSIVE
    if not os.path.isfile(DIP_FIXTURE):
        print('WEBULLPROBE: INCONCLUSIVE -- fixture missing: %s' % DIP_FIXTURE)
        return INCONCLUSIVE
    if not os.path.isfile(SHADOW_FIXTURE):
        print('WEBULLPROBE: INCONCLUSIVE -- fixture missing: %s' % SHADOW_FIXTURE)
        return INCONCLUSIVE
    if not os.path.isfile(NEXT_FIXTURE):
        print('WEBULLPROBE: INCONCLUSIVE -- fixture missing: %s' % NEXT_FIXTURE)
        return INCONCLUSIVE
    fixture = json.load(io.open(FIXTURE, encoding='utf-8'))
    chrome = find_chrome()
    if not chrome:
        print('WEBULLPROBE: INCONCLUSIVE -- Chrome not found')
        return INCONCLUSIVE
    part = page_parts.split(args.part)
    res = _attempt(chrome, alt_index, fixture, part)
    if part and part[0] < part[1] and res[0] == PASS:
        print('WEBULLPROBE: PASS (part %d drawn in %.1fs, part %d judges it)' % (part[0], time.time() - t0, part[1]))
        return PASS
    return _report(t0, res, not args.no_retry, chrome, alt_index, fixture)


if __name__ == '__main__':
    try:   # any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kill_on_exit
        kill_on_exit.install()
    except Exception:
        pass
    sys.exit(main())
