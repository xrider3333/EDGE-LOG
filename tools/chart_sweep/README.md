# Chart viewer bug sweep (LEDGER charts, index.html mc* / cn* functions)

A sweep = one full pass over the chart viewer in a real page, hunting bugs. Owner rule (12-20 / 12-21): 10 clean passes in a row
means done; a pass that finds a bug resets the count; a pass is clean only if the TOOL-BY-CONTROL matrix is clean too.

## Run it

1. Serve a worktree's page with the harness injected, on your own port (never 8791, the live PC store):

       python tools/chart_sweep/srv.py <worktree> <shared checkout> <port>

   `srv.py` serves the worktree's `index.html` with `stub.js` added, and answers the page's bar requests from the worktree's
   `api/bars.py` reading the price masters of the shared checkout (read only). Nothing is written anywhere.
2. Open `http://127.0.0.1:<port>/index.html` in a test browser (not the owner's Chrome). In the page:

       localStorage.clear(); await T.open({});            // opens the charts on the stubbed store
       await T.load('set'); await T.load('draw'); await T.load('matrix');
       T.bg('mx', () => T.matrix(0, {}));                 // about 5 minutes for all tools; poll with:
       await T.res('mx', 40000)

   `T.matrix(pane, {list:[tool, ...]})` runs a few tools only. The full sweep steps (settings, studies, layouts, sync, panels,
   notes, trades, workspaces, jumps, fast clicks, reload) are `T.sweepA(...)` in `sweep.js` (load `ctx set persist ind draw ui ws
   nt cond sweep` first).

## The matrix (matrix.js)

For EVERY drawing tool of every toolbar group, every control it shows is used once:

- drawing toolbar: line colour, line opacity, background colour, background opacity, width 1 / 3 / 4, style dashed / dotted / solid
- settings dialog: every input, select, checkbox, slider and button of every tab (Style, Text, Coordinates, Visibility), every colour
  swatch through the colour box (colour + opacity, Esc closes the box and not the dialog), background off, save as default
- label positions top / middle / bottom x left / centre / right for the line tools with text
- copy / paste, drag by the body left and right (across session gaps, into the empty area right of the last bar)
- clone, lock, hide, undo, redo, delete

Each time it checks:

- (a) the control changed ONLY its own stored property (`also changed ...` otherwise)
- (b) what is drawn follows: the drawing's own draw calls are recorded (`T.cap`): stroke / fill colours and opacity, text boxes,
  the cut around a middle label. Line colour must not move the fill, background must not move the outline.
- (c) the stored copy (what a reload reads) equals what is on screen
- (d) nothing is struck through by its own line or runs out of the pane; a pasted or moved drawing keeps its shape in bars

Result: `{cells, tools, fails:[...], tv:[...], skipped:[...]}`. `fails` must be empty for a clean pass. `tv` lists known differences
from TradingView (not failures). `skipped` lists checks that could not be made on this view (say why in the report).

## Standing checklist additions (owner 12-21)

- drawn things do not overlap or clip each other: line and ray labels vs their own line, labels vs the price scale / time scale /
  pane edges, trade and note tags vs candles and each other, alert labels, study status lines vs the legend, crosshair labels vs
  line labels: looked at on the 1, 4 and 16 chart layouts and at phone width, every pass
- each style control changes only its own property (the matrix)
- copy / paste / clone / drag into the future / drag across a gap for every tool (the matrix)

## Dismissed flags are checked one by one (flag.js)

A control that changes nothing in the sweep view (a far pivot level, a volume class with no such bar on screen, a structure mark) is
not let go on a list. `T.flagInd(pane, study, key, type)` changes that one control, finds bars where it must show (a changed bar, a
line inside the candles, or the level brought onto the price scale with a see-through helper line), and only a picture that changes
there clears it. The sweep lists each one under `checked` with its reason; one that shows nowhere is reported as a failure.

## 1-second bars (ones.js, step oneS of the sweep)

`T.oneS(cfg)` checks the 1s size both ways: with no capture file (a plain "no NQ 1s bars yet" line at once, no red line, every other
size fine after it) and with a one-day stand-in file (one day loaded, bars 1 s apart, at most 3,600 on screen, a drawing paints, session
and ADJ switches, a jump to a day with no 1s bars shows 1m bars and comes back). It also holds the two jump faults of 12-23 (a jump to
an item on another bar size ends on the item; a size picked by hand ends the 1m stand-in).

- `srv.py <worktree> <shared checkout> <port>`: the test server (worktree page + stub, `get_bars` from the worktree reader, and
  `POST /cmd/sweep_1s {on}` to switch the stand-in file on or off). It looks for `raw1s/` and an empty `raw1s_none/` beside itself.
- `mk1s.py <out dir> [source day] [day to carry]`: writes the stand-in `NQ_1s.csv` / `ES_1s.csv` from one day of the real 10 s capture.
  Never point it at `C:/EdgeLog/ohlc_addon`.

## Settings that need a live bar or a firing alert (live.js, step live of the sweep)

`T.liveSet()` holds the page clock inside the last bar and reads the countdown, checks where a bar ends against a table made by hand
from the exchange hours, and fires a price alert to check its sound, volume and auto-hide. At the end of a sweep every chart setting
that changed nothing in the settings pass must be named by a step that showed it; one that no step showed is a failure.

## Newer days coming in, and a slow PC (slow.js, steps fwd and slow of the sweep)

`T.fwdHold()` jumps to an old day, lets the chart read the next newer days and checks that the view did not move. `T.slowJumps()` clicks
trades on other days on four synced charts while every bar read is late and the page stalls (`T.slow(true)`), and checks that each chart
ends on the trade. A chart in the wrong place on a busy PC is a fault, not a slow PC: this step found one on 12-23.

## A flag is cleared by proof, not by one look (flag.js, T.still / T.proof)

A setting works when the picture stands still with the setting put again unchanged, changes with the new value, and comes back with the old
one. Until 12-23 one changed picture was enough; a chart still settling after a move passed for a working setting, and the value area box
of Volume Profile Session (read by no code) was cleared that way.

## The last click wins (last.js, step last)

`T.lastWins()` clicks two places in a row (range button, Go to, newest, interval, trade) while reads are slowed, and compares the end with the same
two clicks made slowly. On 12-24 a Go to and a trade click still loading pulled the chart back after 5D (4 of 11 pairs).

## A chart that was hidden (hidden.js, step hid)

`T.hiddenBack()` hides a chart (neighbour maximised, smaller layout) and brings it back: same bars, same empty room, and an alert line made
meanwhile does not ring for an older crossing. Holidays: `T.todayCmd` gives the page a 'today' copied from the last trading day, so no step skips.

## A redraw still on its way (late.js, step late)

`T.lateFrames()` clicks a study, the volume study, undo or Go to and closes / reopens the window 0 or 12 ms later (17 checks): nothing left
over may run into the new window, and the emptied redraw queue must be gone (it kept the next trade from being entered in place). Found
12-27 by `wsHop`. The stand-in 1s file (mk1s.py) now carries the newest full day; run it before a pass.

## Best and worst price of a trade (exc.js, step exc)

`T.excStep()` opens ten trades the way the ledger does and compares MFE / MAE on 1m, 5m, 15m, 30m and 1h, ADJ on and off, with the minute
bars themselves (60 checks). Found 12-27 by hand: a chart of 5 minutes and up read them from 5-minute rows, wrong on 5 of 7 trades.

## keep.js (12-27)

`T.keepStep()` (62 checks): what was saved comes back and only what a step changed goes back: indicator templates and note pictures with studies on
standard settings, undo / redo of a removed study with later changes, more than 20 starred tools, Remove all answered with Cancel, a hidden study added again,
menu and lower-pane steps of Ctrl+Z, the scale of before Compare, watchlist details, object tree and data window with every study.
Old code: 16 of 31 wrong.

## minfail.js (12-27)

`T.minFail()` (9 checks): the minute read of a ledger trade fails on a 15m chart (no answer, or a day that is not on file): no best / worst price,
a line on the chart that says so, and the right figure when it is read again later.

## Known faults on purpose (plants.py, 29 December)

`python -X utf8 plants.py --wt . --shared <price files> --out DIR [--only "name"] [--clean]` (run it from the `_t` copy) writes one known fault into the TEST copy
of the page and runs one short part, which must name it. The desktop loop does this once for every state of the checks; a fault that is not seen, or could
not be planted because the page changed at that spot, leaves the round uncounted. A new kind of check needs its plant here.

## saves.py (29 December): is it really saved?

`tabs.py --part saves_pages` and `saves_charts`, in every round of the other tabs. It makes its own small store (3 made-up trades, 2 made-up runs, made-up candles, nothing
real), writes the way the owner does (typing into the form, pressing its button), opens the page again in a browser without memory (another device) and reads back.
Pages: star, note of a run (write, clear), SHOULD HAVE TRADED (add, change, delete), note of a LEDGER trade and its entry in the list of changes, JOURNAL entry.
Charts: note on a chart (add, change, delete); in the same browser loaded again: layout, market, bar size and indicators of a chart, theme, the screen of RESULTS.
Firestore is played by the program itself. `--plant lost` (writes answered but dropped) and `--plant forget` (settings dropped) must be named.
Rows ticked on NT8 PAPER are kept until the page is loaded again, by design.

## names_part.py (29 December)

The names pass, moved here from the pack on Drive. A run that does not open is looked at once more after a longer wait; if it opens then, it is no flag and stands in the log as slow, with
its seconds. A flag names every place it stands for, also when the texts differ only in figures. Settings key `plant` ({"slow": [run], "never": [run]}) tries both.
