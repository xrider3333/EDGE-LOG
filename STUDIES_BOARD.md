# STUDIES_BOARD.md — how to add a research study to the EDGELOG website

This file is written for a future Claude session. Read it before you touch the studies
registry. It is the contract for the board: what it is, where it lives, every field the
registry accepts, how to add a study or a row, how tagging feeds the filters, which
figures a row needs before it can appear on the chart, and the rules that keep the board
honest.

---

## 1. What the board is and where it lives

The board is called **STUDIES**. It is the fourth mode of the **COMPARE** tab, sitting
beside PICK RUNS, BY STRATEGY and RUNBOARD. It holds completed research studies so the
owner can read them on the site instead of scrolling back through chat.

**There is ONE chart.** It sits at the top of the board and it carries every row now shown,
whatever study the row came from, and a STRATEGY rail above it steps from one strategy family
to the next. Under it, every study is **one closed heading** that opens on click into its
description, its scrolling table and its notes. **A study tile draws no chart of its own.**

**The board is short on purpose, and shortness never costs a figure.** The owner's second note
on 2026-08-19 was blunt: *"the page still has wayyyy to much text on it and to long."* So the
rule for anything you add here is: **print the number, hover the explanation.** Four paragraphs
of running commentary are now four status chips whose hovers carry those paragraphs word for
word; the reference text sits behind the `? HOW TO READ` chip; the secondary controls sit behind
`MORE`; the sixteen tables are closed until asked for. Nothing measured is hidden by any of it —
what is hidden is always explanation, and it is always one hover or one click away. If you find
yourself adding a paragraph to this board, put it on a hover instead.

This is a deliberate reversal, made on 2026-08-19 in the owner's words: *"this was originally
supposed to be one scatter plot and it just got blown up with every claude session and their
respective strategies putting their own scatter plot on it ... the original intent was i could
go from strategy to the next on the tabs by toggling which one on the top and see whats been
tested on the backend."* Sixteen studies had grown fourteen charts, which is fourteen sets of
axes on fourteen scales, so a strategy whose research is spread over five studies could not be
read as one picture. **Do not add a per-study chart back.** If a study needs a different pair
of axes from drawdown-against-profit, that is a different board, not a fifteenth chart on this
one.

Merging them cost nothing, because all fourteen already plotted the same two things: the worst
drawdown across the bottom and the selected profit stage up the side. A row that lacks either
figure is left off the chart and named underneath with the same reason its table dash gives.

All of the data lives in one array called `RESEARCH_STUDIES`, near the top of the compare
section of `index.html`, directly under the RUNBOARD data. **The renderer below that array
holds no data at all.** You add a study by appending one entry to the array. You never
edit the renderer to add data.

### 1A. Runs come by themselves - never add a registry row just to show a run (2026-12-24)

Since 2026-10 the board also draws **one row per run document** (study key `runs`), built live from the run list, books
included. A registry row that only repeats a run would put a second dot on the same run. The registry is for research
notes: local sweeps, and studies that say something the run itself does not.

- The run index (`meta/runs_index`) names every run. The newest 75, the starred, book and live runs load first;
  `_oldRunsLoad` then reads all older ones from the PC store and joins them to EXPLORE's list only. It never reads
  Firestore, so a phone still needs LOAD ALL.
- Archived runs stay out until archived runs are switched on in Past Runs.
- A run plots only where it saved both axis measures for the ticked stretch; the line under the chart counts the rest.
- A fault found later goes in `RUN_VOID` (figures wrong: greyed, ranked last on every screen) or in `RUN_NOTE` (figures
  readable, fault named: a tag on EXPLORE with the reason on hover, no grey, no rank change).

---

## 2. The controls at the top of the board

These controls apply to every study on the board at once, and each one changes the chart
and the table together, so the two can never disagree.

**LEVEL — ALL, SWEEPS, AUTO-VALIDATES, CONFIGS OF ONE RUN, CROWN.** This is the first control
on the rail because it decides *which grade of evidence* is on screen, and every other control
is a narrowing inside that. Research here runs through four stages and they are **not**
comparable, so ranking them in one list is exactly the mistake this control exists to prevent:

| Level | What it is | What it has survived |
| --- | --- | --- |
| **SWEEPS** | a local `.py` theory test | nothing — no run number, no walk-forward, no lockbox |
| **AUTO-VALIDATES** | a real EDGELOG run | in-sample → walk-forward → lockbox |
| **CONFIGS OF ONE RUN** | the RAW / GATE / TILT / HYBRID candidates inside one such run | nothing — optimize window only, and best-of-hundreds |
| **CROWN** | one row per family: its standing champion | it is the shortlist that decides what goes to paper |

`ALL` stays the default so nothing already on screen changes, and it states out loud that it is
mixing stages. The chart marks the three sources apart by line style — **solid** is a run-backed
row, **dashed** is a local sweep, **dotted** is a configuration read out of a run — and every
line hover names its source and, where one exists, its run number.

**CONFIGS OF ONE RUN is the only level that is not registry data.** It reads a run document live:
`selection.candidates` + `selection.robust` for RAW, and `gate_validate.candidates` / `.tilts` /
`.hybrids` for the other three. Those blocks are exactly the bulk the fast page load leaves
behind, so the full document is fetched on demand through the same loader a run report uses and
the board shows LOADING while that is in flight. Two honesty rules ride with that level, both
printed under the chart rather than buried:

- those rows are scored on the **optimize window only** — no lockbox has judged any of them;
- they are the **best of hundreds** the search tried, so the leader is flattered by the picking
  itself. They are candidates, never survivors.

Because a configuration record holds exactly one window, **PROFIT STAGE is pinned on that level**
and the buttons say so on hover. Offering three ticks there was offering a choice that does not
exist — and before it was pinned, a WF tick silently emptied the money, MAR, EV and NET of every
gate, tilt and hybrid row.

**The parallel chart's ten axes, and why they are in that order.** WIN % · SHARPE · SORTINO ·
EV IN R · $ / YEAR · TRADES / YR · PF · MAR · EV · NET $. A line breaks wherever a row records
nothing, so the four axes only *some* rows can fill are parked on the LEFT — a row without them
starts late and then runs unbroken, instead of being chopped into fragments too short to draw.
NET sits last because it is the one axis that does **not** compare across windows.

- **EV IN R** divides expectancy by the average losing trade. It is leverage-blind, which raw
  dollar EV is not — a row trading one contract lands beside a row trading ten.
- **SORTINO** sits beside MAR deliberately: a max drawdown is one worst event, and this project
  measured its confidence interval to be *wider than the statistic itself*, so MAR alone is thin.
- **There is no separate EV × trades/year axis** — that is exactly what `$ / YEAR` already is.
- **An axis no row on screen records draws no ticks at all** and says `not recorded` under its
  title. Before that guard it produced a NaN scale whose labels landed at y=0 and were sliced
  in half by the top edge.

**WIN %, SHARPE, SORTINO and EV IN R.** None of these was ever a registry field until
2026-08-27; a row can now carry `wr`, `sh`, `so` and `avl` (or `evr`) directly. On the parallel chart they are
read off the **run document** behind a row (`validate.total_win_rate`, `validate.total_sharpe`,
both already carried by the projected run list) and off the candidate record itself for a config
row. A sweep row shows nothing there until its driver records them - which every driver now can, because `run_backtest` attaches `win_rate`, `sharpe`, `sortino`, `avg_loss` and `expectancy_r` to every result it returns (see `augur_engine/analytics.py`, one definition shared with validate). Older sweeps whose numbers were written down without them — a blank there
is the truth, not an oversight. If a sweep driver starts recording them, they fill in with no
change to the board.

**STRATEGY — ALL, or one family.** This is the rail the board is built around and it sits
directly under the top row of controls, with the row count beside each name. Picking a strategy
narrows the chart *and* every table below it together. It writes the **same** strategy-type
filter the chips further down write, so the rail and the chips are one setting and can never
disagree: a rail button ticks exactly that one family, and ALL clears the family filter while
leaving every other filter alone. The buttons are built from the registry, so a family appears
on the rail the moment a row is tagged with it.

**PROFIT STAGE — IS, WF, LB, ticked in any combination.** This picks which stretch of
history every row is read on. It sets the height of every chart point, it highlights the
matching money column in every table, and it drives the profit-divided-by-drawdown column.
A row that genuinely has no figure for the selected stage shows a dash, the dash says why
when you hover it, and the row drops off the chart with the omitted-count line updating.
**A figure from a different stage is never put in its place.**

**VERTICAL AXIS — raw profit, MAR, PF, or $/TRADE.** Raw profit plots the money itself with dollar
ticks. **MAR** is profit over the worst drawdown — the same division, and now the same name, the
RUNBOARD and the 1E matrix use. **PF** and **$/TRADE** are the two window-robust readings: both count
trades rather than calendar, so rows covering different years can still be read against each other,
and both state on the axis that they ignore PROFIT STAGE and COMPARE ON because each is recorded
once per row. Coverage differs and it matters — PF places 203 of 215 rows, raw profit 203, $/TRADE
146, and every row it cannot place is named under the chart with the reason.

(There used to be a PER STUDY setting honouring a `yMode` declared by each study. With one chart it
had nothing left to mean — a single axis cannot hold two units — so it and the field are gone.)

**ORDER — date, or result** (control 12, on the STUDY TABLES heading). DATE puts the newest first on
whichever date control 6 names; rows sharing a date keep the registry order, which is the order the
owner approved, and a row with no date of that kind sits at the bottom. RESULT puts the best first on
the profit stage and vertical axis selected above, with rows that have no figure for that reading at
the bottom.

**SPLIT BY RUN — on or off** (control 13). Groups each table into rows that were persisted as a real
Auto-Validate run and rows that were only ever computed locally, run-backed first, with ORDER still
applying inside each block. The chart fades the never-run points to match.

**Why those are two controls and not one.** Until 2026-08-19 there was a single ORDER BY offering
DISCOVERED / DATE RAN / RESULT, and the owner's objection was exactly right: *"its combining dates
with type (auto validate)"*. Three questions were riding on one rail — sort by date or by result,
*which* date, and whether to group by run — and DATE RAN silently answered all three. They are
separate now, and **which date** is asked once, by control 6, for the whole board.

**Neither ORDER nor SPLIT BY RUN changes what the chart plots.** Sorting cannot move a point. The one
visible link is the fade under SPLIT BY RUN, which exists so the chart matches the split the tables
are showing.

**Filters — verdict, run, study** (controls 7–9). These are built
from the data. Strategy type is not among them: that is control 1, the rail. STUDY is the one to reach for when a family has five studies behind it and you want
to read them one at a time on the single chart; it needs no tagging, because it is built from each
study's own title. The renderer walks every row in the registry, collects the distinct values of each
tag, and makes a button for each one. A new study that tags its rows gets its buttons for
free. Filters narrow the chart and the table at the same time, and the board always states
how many rows are hidden.

**CLEAR FILTERS** appears only while something is filtered and drops all of them.

**1 STRATEGY and 2 PROFIT STAGE tick.** Two families can share the chart; the profit stages add
up. Two rules keep the sum honest and both matter:

- **A ticked stage a row never recorded is skipped, not fatal.** Only 46 of 215 rows record a
  separate walk-forward figure — the rest have no walk-forward *stage*, because their first money
  column is `isLbl: 'PRE-LOCKBOX'`, which already holds the tuning years pooled. So the sum adds the
  ticked stages a row *has* and voids the row only when it has none of them. Ticking all three on a
  pre-lockbox row gives pre-lockbox + lockbox, which is its whole run. Requiring all three would cut
  the chart from 203 rows to 47.
- **A row's `tot` is not the sum of its stages.** The NOISE champion records $335,981 while its three
  stages add to $313,409; they are separate measurements, not a partition. The TOTAL column prints
  what the row recorded and flags the gap with a `≠` you can hover; the chart plots the ticked sum.

**More than one family on screen means every row says which family it is.** The mark SHAPE is the
verdict and carries nothing about the strategy, so when `_reFamsOn.length > 1` the family is printed
beside the row number on the chart, in the first line of the point hover, and as a tag after the name
in every table. With one family selected all three are suppressed — it would be the same word on
every line.

**One `<td>` per column, always.** `_reTotCell` returns a whole cell, not a cell's contents; wrapping
it in `td()` shipped a nested `<td>` in v73.190 and the browser hoisted it, shifting every figure from
TOTAL rightwards under the wrong heading for a day. `tools/studies_render_probe.py` now counts cells
against headings on every table in every case.

**The TOTAL / stages gap is stated, not flagged.** A row's `tot` is not the sum of `is + wf + lb`;
they are separate measurements. The hover says so. It is not marked as a warning, because the board is
read on ratios and on the stage columns and neither uses `tot`.

**One control = one card, on one grid, in one box.** `_reCtl` returns a self-contained card (number
and name over its own buttons) and `_reGrid` lays them out with `repeat(auto-fit,minmax(178px,1fr))`.
The old four-column label/buttons/label/buttons grid let a wrapping control push its neighbour's label
away from its buttons — that, not the number of controls, was what made the block look scattered.

**A filter must never offer a choice that empties the board.** 9 STUDY lists only the studies that
still hold a row under the STRATEGY pick, with each one's surviving count; a study already picked stays
listed so it can be cleared.

**An empty chart states the registry's own reason.** A study of SCANS (`noisectx`) records no profit
and no drawdown by nature, and its `dashWhy` says so — the chart prints that, rather than a generic
sentence about the selected basis, which reads like a setting is wrong.

**13 COLUMNS — KEY is the default, and KEY is window-robust only.** `_reFull` gates two groups of
columns: the money group (`is`, `wf`, `lb`, `tot`, `dd`) and the context group (what it does, run,
date, data window). KEY keeps PF, `$/TRD`, MAR, TRADES and READ, because those are the figures that
barely move when two rows cover different stretches of history — which most of this board does. Raw
totals are omitted on purpose: printed side by side they invite a comparison the windows do not
support. Nothing is lost — `_reReadTip` still prints the whole row on the READ hover. If you add a
column, decide which group it belongs to and add it to BOTH the header and the row, or the render
probe's cells-against-headings check will fail.

**A control renders as one form row**, `70px | buttons`, and `_reGrid` fits as many of those rows
side by side as the width allows. Labels-above-buttons was tried and reverted: in the narrow half of
the split it became a column of two-line stacks with a gap under every label.

**There is no baseline selector.** One family, one champion — fix a duplicate tag in the registry
rather than making the reader choose. If two ever appear, the lowest row number wins and the rows say
so on hover.

**5 RANGE — all, today, wk, mo, 3mo, or select.** One control for every date question the board
narrows on. SELECT opens the browser's own calendar on a from and a to (`resSelFrom` / `resSelTo`);
either end may be left blank for open-ended. Until 2026-08-19 this was **two** controls — a rolling
TIME SCOPE and a DISCOVERED filter listing every distinct date in the registry — which asked the
same question twice. Do not add a date filter back; extend this one.

**7 VERDICT is drawn, not written.** The buttons are the same five marks the chart uses, with the
name on the hover. **8 RUN is EL or .PY** — a real Auto-Validate run persisted in EDGELOG, or local
research that never became one. **There is no STATUS filter**: crowned and in-paper are pills beside
the name in the table already, and a filter would be a third way to say the same thing.

**MORE / LESS.** Only the STRATEGY rail, PROFIT STAGE, VERTICAL AXIS and ORDER BY are on screen by
default. MORE reveals COMPARE ON, VALUE ZOOM, TIME SCOPE, SCOPE DATE, COLOUR and every filter chip.
A hidden control keeps working exactly as it was set, which is why the status chips below always
state what is in force, and the MORE button itself says `· filtered` when a filter is active.

**? HOW TO READ.** Opens the reference block: what the board is, what it refuses to do, what each
comparison basis means and which ratio survives a mismatched window. Closed by default, remembered
once opened.

**The status chips.** One line under the controls: rows shown, comparison basis, time scope, and
the common data window. Each is a short fact, and the hover on each carries the full paragraph that
used to be printed there. A chip warning about something wears the warning colour.

**How the controls are laid out.** A grid, **two controls per line**, each one **numbered** so it
can be named in a sentence rather than described: name on the left, buttons on the right, wrapping
inside its own cell. Two blocks — 1–6 decide what the chart plots and are always on screen
(1 STRATEGY, 2 PROFIT STAGE, 3 VERTICAL AXIS, 4 AXIS) — all four sit under the SCATTER PLOT title, which is the first tile on the board; 5–11 sit behind
MORE (5 RANGE, 6 DATE, then the filters 7–9), and **10 ORDER, 11 SPLIT BY RUN and 12 COMPARE ON sit on the STUDY TABLES heading**, because the tables are the only thing they touch. FRONTIER and COLOUR were controls here until 2026-08-19, when the owner had them removed. **Add a new control as `_reCtl(number, cap, tip, buttons, tone, span)`**, not as another
free-floating `_ctlGrp` in a flex row — that is what made the old block unreadable. `span` gives a
control a full-width line of its own; only 9 STUDY needs it.

**There is exactly one strategy control.** Control 1 IS the `fam` filter. A second row of the same
buttons used to render with the other filter chips and the owner rightly asked why there were two;
the `fam` facet is now excluded from `_reFiltBtns` while staying in `_reFacets` for the filtering
logic. Do not put it back.

**AXIS — absolute, or champion.** (Also in the always-on block.) VS CROWN measures both axes *from* the crowned configuration
of each row's own family, so the crown lands on the origin and every other variant reads as the
money it added and the drawdown it added against the thing actually being traded. It is the same
figures the tables print, subtracted — never new data — and it changes the **chart only**; the
tables always show absolute numbers, and the chart says so underneath.

**BASELINE — the rail that appears under VS CROWN.** It names which crowned row each family is
read against. Today **every family has more than one row tagged crowned**, because the
what-is-running-in-paper study restates configurations other studies already crowned, and section 6
says one family, one crown. The board does not average that away and does not silently pick: it
reads against the **lowest-numbered** candidate — a row number is a permanent handle handed out in
order, so the lowest is the first time that crown was recorded and the rest restate it — states that
on the rail in warning colour, and lets one click read against a different one. Choosing there
changes nothing in the registry. **If you fix the duplicate tags, the rail goes quiet by itself.**

**SPLIT SCREEN — the ◧ / ▤ pair on the right of the sub-tab bar.** The same control, in the same
place, that RESULTS, LIBRARY and RESEARCH use; it only appears while STUDIES is the mode on screen.
◧ puts the chart on the left and the study tables on the right, with the chart pinned so it stays in
view while the tables scroll past it. ▤ is the stacked layout. The choice is persisted as
`resSplit`, which is deliberately NOT `resView` — that key already belongs to the RESULTS split.
**Drag the bar between the two columns** to set how much width the chart gets (`resSplitW`, 22–78%,
double-click restores half); the handle underneath the chart still sets its height, so in the split
layout the chart resizes on both axes.

**The tables are compressed on purpose, and ordered on purpose.** Cell padding is 2px, the type is
8.5px, headings are 7px, and the two prose columns — WHAT IT DOES and READ — are clipped to a single
line with the whole sentence on hover. Column order is **rank, row, name, the four stage figures,
drawdown, PF, profit÷DD, trades, read**, and only then the grey descriptive block — what it does,
run, discovered, data window — at the far right, dimmer than the numbers. The money comes first
because the money is what the table is read for.

**There is no STATUS column.** It was a column of dashes for the sake of the one or two rows per
family that carry a pill, so CROWN and PAPER ride beside the NAME of the rows that have them and a
row with neither shows nothing. `_reLiveInline` renders them; the meaning is on the NAME heading.

If you add a column, add it in that spirit: a number reads at a glance, a sentence belongs on a
hover, and a column that is mostly empty should not be a column.

**Why some rows are tinted, which is a question the board got asked.** A faint blue tint means the
row's verdict is `champ` — the champion or baseline of that study. That is all it is: the same
verdict the shape beside the name already carries, repeated as background so the one row worth
finding stands out in a long table. No other verdict tints. There used to be a green tint for
`good` as well; the owner had it removed on 2026-08-19 as noise, since the mark already said it.
`_reBg` still keeps the second colour in place behind a `void`, so bringing it back is one line. The *brighter* flash that follows the pointer is a
different mechanism entirely: the live two-way link between a table row and its point on the chart.
Every tinted row carries that explanation on its own hover, and so does the NAME heading.

**Opening a study.** Every study is a closed heading — verdict-free, just the title, its strategy,
`shown/total` and the date discovered. Click to open, click to close, and the open set is
remembered. Two things open a study for you: filtering down to a single study, and clicking a chart
point whose row lives inside a closed one.

**COMPARE ON — ratios as is, or per year** (control 14, on the STUDY TABLES heading). Raw totals
measured over different stretches of history are not comparable, and section 4A explains why the
board already knew that. This control decides the basis the **tables** read on, and the board always
states in words which basis is in force and how many rows it can reach. **It changes the tables only.**
It used to move every point on the chart as well — reach it never announced, and the same kind of
hidden coupling that made the old ORDER BY confusing. The chart reads what VERTICAL AXIS says and
nothing else, and PF and $/TRADE up there need no window basis at all.

- **RATIOS AS IS** is what the board has always done. Every figure is exactly what its row recorded,
  over whatever window that row happens to cover. It reaches every row. The common-window warning
  still says where the windows disagree.
- **PER YEAR** divides each row's own profit by the number of years its own window covers, so a longer
  window is not automatically flattered. It needs only a recorded data window, not a saved curve,
  which makes it the wider-coverage option. Three extra columns appear — PER YEAR, YEARS and
  MAR / YR.

**COMMON WINDOW was removed on 2026-08-19, and should not be added back without new data.** It sliced
each run's saved equity curve down to the stretch every visible row shared, and recomputed profit and
drawdown on exactly that slice — rigorous, and it cost no re-running. It also could not reach the
board: slicing needs a saved curve, only a row with a `runs` array has one, and **31 of 216 rows have
a run behind them**. The other 185 are local research. So the basis dashed 85% of the board by
construction, and the owner's objection was the right one — *"since common window only populates for
few runs, and I'm trying to assess the broader picture"* — with the added problem that windows
**diverge** as testing continues, so the shared stretch can only shrink. The code is in git if the
registry ever becomes mostly run-backed.

**What answers the same question now.** `PF` and `$/TRD` are properties of the trade population, not
of the calendar, so a mismatched window barely moves them — those are the fair comparison. PER YEAR
is for reading money against the length of window it was earned over.

**PF and MAR are not the same number, and both headings now say so.** PF is gross winnings
over gross losses, counted trade by trade — how far the winners outweigh the losers, and a property
of the trade population, so a slightly different window barely moves it. MAR is net profit over the single worst peak-to-trough loss — what the rest of the world calls MAR or recovery factor
— so it answers what the worst stretch cost to earn, and it rests on **one event**, which is why it
is the most fragile figure here. A row can have a strong PF and a weak MAR, or the reverse.

**$/TRD is the other window-robust figure**, and it is why the trade count matters. Whole-run profit
over the trade count: the average dollars a variant made per trade it took. Like PF it is a property
of the trade population rather than of the calendar, so it is the fairest reading this board has
without re-running anything. It declares that it cannot follow PROFIT STAGE or COMPARE ON — a count
is recorded once per row, not per stage.

**Where a trade count comes from**, in order: the row's own `trd`; then `validate.total_trades` on
the saved run document where the row has a run number, marked with a small circle; then a dash. **It
is never derived** — a count cannot be worked back out of money, and no rate from a neighbouring row
is ever applied. As of 2026-08-19 that leaves **71 local rows with no count and no way to get one**
short of recording it on the row or persisting the variant as a validate run. **Record `trd` on new
rows.**

**Which ratio survives a slightly mismatched window.** This is printed in the UI under the
controls, and it reflects what this project has measured rather than a preference. Profit factor is
the most robust of the three, because it is a property of the whole trade population, so a few
extra weeks move it only a little. Profit divided by drawdown is the most fragile, because a
drawdown is one single worst event and one extra month can introduce a new worst event that moves
the figure a long way — this project measured the confidence interval around a maximum drawdown to
be wider than the drawdown itself. Sharpe sits between the two. The board carries no Sharpe column
today, so that last point is guidance for reading Sharpe on the run reports.

**VALUE ZOOM is gone** (removed 2026-08-19 at the owner's ask). The axes span only the rows now
shown, so controls 1 and 11–15 already rescale the chart; trimming the range on top of that was a
second, blunter version of the same job and it needed a pinned-to-the-edge special case to stay
honest about what it pushed out of view. Do not add it back — narrow the rows instead.

**Chart height — the drag handle under the chart.** The chart carries the same slim drag
bar the run report puts under every one of its charts. Drag it down and the chart grows, drag it up
and it shrinks, double-click it and the chart returns to the standard height. The size is remembered
once (`resChH.board`) and persisted like every other view preference here, so it survives a reload.
What is
stored is the chart's drawing height in its own drawing units rather than a pixel count, which is
why a resized chart still fills the width of its tile at any browser size and why its axis captions,
tick numbers and legend stay exactly the size they always were — the plot area is the part that
grows.

**TIME SCOPE — all time, past week, past month, past three months.** This narrows the whole
board to recent work. It applies to the charts and the tables together, and the board states
how many rows it is holding back, separately from the count the filters print, so you can
always tell which control is responsible.

**SCOPE DATE — follows order by, discovered, or date ran.** Every row carries two different
dates and they answer different questions: the date the result was **discovered** in research,
which every row has, and the date it **ran** as a real validate run, which only rows persisted
as runs have at all. The board therefore never chooses for you. SCOPE DATE defaults to
following the ORDER BY control, and a line under the controls says in words which of the two
dates is in force and what cut-off date it is using. ORDER BY RESULT is not a date at all, so
under that setting the scope falls back to the date discovered **and says so** rather than
quietly picking one.

A row that was never run has no date ran, so a run-date scope cannot place it. Those rows are
held back, but they are never dropped without a word: they are counted and named by row number
under the controls and again under each study chart, together with the two ways to bring them
back. This is the same honesty the DATE RAN ordering already uses when it puts those rows in
their own labelled block instead of inventing a date for them.

**COLOUR is not a control.** The board always colours: it follows the app theme where the theme
carries real colour, and uses the five approved colours — blue champion, green held up, amber
fragile, red failed, grey reference — where the theme is greyscale, as MONO is. There were three
settings until 2026-08-19 (THEME / COLOUR / SHAPES ONLY); the first two were indistinguishable on a
monochrome theme and the owner had the control removed. `_reToneSet` still holds the one-ink palette,
so making it a control again is a one-line change. **Every mark carries its own shape**, so nothing
on this board ever depended on colour to be readable.

Colour is reinforcement laid on top of
the shape and is never a substitute for it, so turning colour off loses no meaning and nothing
becomes unreadable. Money keeps its minus sign in every setting. The choice is persisted the
same way every other view preference on this board is.

---

## 3. The registry — study fields

Each entry in `RESEARCH_STUDIES` is one study.

| Field | Required | What it is |
| --- | --- | --- |
| `key` | yes | A short unique lowercase id. It is half of the handle that links a chart point to its table row, so it must not change once shipped. |
| `title` | yes | The study name the owner reads at the top of the tile. |
| `sub` | yes | One plain-English line saying what was tested, on what instrument, over what window. |
| `notes` | no | An array of plain-English bullets printed under the table. A single `note` string still works and renders as one bullet. |
| `disc` | yes | The date the study was discovered, written `YYYY-MM-DD`. Any row may override it. |
| `fam` | yes | The default strategy-type tag for every row, such as `NOISE`, `ORB` or `ENGU-Q`. This is what the STRATEGY TYPE filter is built from. |
| `isLbl` | yes | The heading for the in-sample money column. Use `IN-SAMPLE` when the study really has a separate walk-forward stage. Use `PRE-LOCKBOX` when that figure is everything before the lockbox pooled together, which is what a pooled book has. |
| `dashWhy` | no | An object mapping a field name to the reason its dash shows, for every row in the study. |
| `win` | no | The default **data window** for every row in the study that has neither a run nor its own `win`. See section 4A. |
| `rows` | yes | The array of rows. |

### There is no `chart` block any more

A study declares no chart at all. **The board owns the one chart and both of its axes**, and a
study cannot opt out of it, opt into a different one, or declare its own default:

- **Horizontal is always `dd`, the worst drawdown**, captioned "Worst drawdown — further LEFT is
  better". Every study that ever declared a chart declared exactly this, which is why they could
  be merged without inventing anything.
- **Vertical is always the profit stage the owner selected**, raw or divided by drawdown, with the
  caption written for you.

That is what keeps the board apples to apples: two rows on screen are always read on the same
stretch of history in the same unit. A study needs no chart field to appear on the chart — a row
plots as soon as it has a drawdown and a figure for the selected stage, and is named under the
chart with the reason when it does not.

**A note on the in-sample stage.** It is the one figure that does not mean the same thing in
every study — `isLbl` exists precisely because some studies have no separate walk-forward stage —
so when rows with different `isLbl` values are plotted together on PROFIT STAGE = IN-SAMPLE, the
chart says so in a warning underneath and names which study means which. TOTAL and LOCKBOX mean
the same thing everywhere.

---

## 4. The registry — row fields

| Field | Required | What it is |
| --- | --- | --- |
| `n` | yes | The **row number**. See the permanence rule in section 6. |
| `name` | yes | The short name, exactly as the owner has already seen it. |
| `what` | yes | A plain-English sentence saying what the variant does. |
| `tone` | yes | One of `champ`, `good`, `frag`, `fail`, `ref`. See section 5. |
| `read` | yes | The short verdict text shown in the last column. |
| `fam` | no | Overrides the study strategy-type tag for this row alone. |
| `runs` | no | An array of the real Auto-Validate run ids that persisted this row. **Leave the field out entirely** for local-only research; the row then prints `local` in the RUN column, the same convention the RUNBOARD uses, and it carries no date ran. |
| `repeats` | no | An array of run ids that repeated this row's exact configuration and have since been **archived**. Keep them OUT of `runs`. The `+N` marker beside a run number exists so the owner can go and open those runs, and an archived run is hidden from Past Runs, so counting it there would promise something the board cannot deliver. The row prints its own archived-repeat marker instead, and its hover says a duplicate job was queued by mistake, the figures came out identical, and the repeat is hidden rather than deleted. Omit the field when there are none. |
| `disc` | no | Overrides the study discovery date for this row alone. |
| `is` `wf` `lb` `tot` | no | The four stage profits, in dollars. Leave a field out when it does not exist. |
| `dd` | no | The worst drawdown, **always written as a positive number**. |
| `pf` | no | The profit factor. |
| `trd` | no | The trade count. |
| `wr` | no | The **win rate**, as a percentage. |
| `sh` | no | The **annualized Sharpe**. |
| `so` | no | The **annualized Sortino** — downside dispersion only. |
| `avl` | no | The **average losing trade** in dollars, a positive magnitude. The board divides expectancy by it to get EV IN R. |
| `evr` | no | **Expectancy in R** outright, if the sweep recorded it rather than the average loss. |
| `live` | no | The row's **status**: `'crown'`, `'paper'`, `'both'`, or left out. See section 4B. |
| `liveWhy` | no | One plain-English sentence explaining that status, shown when the reader hovers the status pills. Leave it out and a sensible default sentence is used. |
| `layer` | no | Which paper **layer** a `'paper'`/`'both'` row runs on: `'shadow'` (default — the nightly shadow engine in `api/paper.py`), `'both'` (the NinjaTrader demo account trades the same configuration too) or `'nt'` (demo only). The pill reads PAPER, PAPER+NT or NT ONLY accordingly. See section 4B. |
| `why` | no | An object mapping a field name to the reason its dash shows, overriding `dashWhy` for this row alone. |
| `win` | no | `{from:'YYYY-MM-DD', to:'YYYY-MM-DD'}` — the **data window** this row's figures cover. See section 4A. |

**A `win` on a local row is worth more than it used to be.** It is what lets the PER YEAR basis
place that row, so a local research row that records its window is readable on two of the three
bases instead of one. It still cannot be read on COMMON WINDOW, because that needs a saved curve
and a local row has none — it shows a dash saying exactly that.

**Do not supply a profit-divided-by-drawdown figure.** The board computes it from the
selected stage profit and the drawdown, so it always matches whatever stage is on screen.

---

## 4A. The data window, and why the board warns about it

Rows on this board were computed at different times, over different date ranges, and the
underlying price data has been backfilled since some of them were run. Two totals can therefore
look directly comparable and not be. The board makes that visible rather than leaving the owner
to discover it.

**Every study table has a DATA WINDOW column.** It shows the stretch of history behind every
figure on that row, and where it came from is fixed by one rule:

- **A row with a `runs` array reads its window off the saved run document**, from the run's own
  from-date and to-date. That is the truth for that row, so anything written in the registry for
  it is ignored. You never have to supply a window for a row that was persisted as a run.
- **A row without one reads `win` on the row, falling back to `win` on the study.** This is the
  only case where you supply a window by hand, and it is for local research where nothing else
  records the range.
- **A row with neither shows a dash that says the window is unknown.** That is the honest answer.

**Never guess a window.** An assumed range is exactly the error this column exists to catch. A
dash saying "unknown" is always better than a range nobody measured.

**The common window** is printed under every study chart and once for the whole board. It is the
stretch every visible row that records a window genuinely shares: the latest start and the
earliest end across them. When the visible rows do not all cover it, the line warns you, names
the rows that reach outside it and says by how much, and those rows also carry a warning sign in
their own window cell with the gap spelled out on hover. Rows recording no window at all are
counted and named too, because "we cannot tell" is a different statement from "they agree".

The point is narrow and worth stating plainly: **the owner should never put two totals side by
side without knowing whether they cover the same stretch of history.** Surfacing the window is what
this column does.

Acting on it is the job of the **COMPARE ON** control described in section 2. Where a row is backed
by a run with a saved equity curve, COMMON WINDOW slices that curve to the shared stretch and
recomputes the row on it; PER YEAR divides by the row's own length instead and reaches every row
that records a window at all. Neither re-runs anything, and neither invents a figure for a row it
cannot place. Re-running a row on a fresh common window is still a separate and much larger piece
of work that nothing on this board attempts.

---

## 4B. Status — crowned, forward-tested, both, or neither

The owner asked for this on 2026-08-19: *"way to see whats being forward tested in addition to
whats crowned?"* A good backtest and a thing that is actually being traded forward are two
different claims, and the board must never let them blur together.

So every row can declare a `live` value. There are four states and only the first three are
written down; the fourth is what a row means when it says nothing.

| `live` | Meaning | How it looks |
| --- | --- | --- |
| `'crown'` | The row is the standing champion of its family, and it is **not** one of the configurations running in the paper forward test. | A blue CROWN pill in the STATUS column, and a thin solid ring around its chart mark. |
| `'paper'` | This exact configuration is running in the nightly paper forward test right now, and it is **not** the standing champion of its family. | A green PAPER pill, and a dashed green ring around its chart mark. |
| `'both'` | It is the standing champion **and** the configuration running in paper. | Both pills and both rings. |
| left out | Neither. This is the normal state of a research variant. | A dash in the STATUS column and no ring. |

Four rules keep this honest.

**Declare it, never infer it.** The renderer does not go looking for a run number in the paper
configuration and guess. If a row carries no `live` value it reads as *neither*, not as *unknown*.
That is deliberate: a wrong "this is live" claim is far worse than a missing one.

**One family, one crown.** Exactly one row per strategy family should carry `'crown'` or `'both'`.
If the crown moves, move the tag in the same commit that records the new crown.

**Paper means the shadow forward test.** The authority for what is running is the paper leg list
in `api/paper.py`. A row is tagged `'paper'` only when its configuration matches a leg there. A
strategy compiled for NinjaTrader but not on that list is not forward-tested for this purpose;
say so in `liveWhy` if it is worth saying.

**A mismatch is the point, not an embarrassment.** When the crowned row and the paper row are
different rows, tag them honestly, say so in each row's `liveWhy`, and put it in the study notes.
That contrast is exactly what the owner asked the board to show.

The STATUS filter is built from these values the same way every other filter is built, so a study
that tags its rows gets its buttons for free.

**One configuration, one row — the paper study never duplicates (rule added 2026-08-22).** The
owner's complaint, verbatim: *"table shows multiple configs being tagged as paper. i doubt we have 6
Noise configs being paper traded."* Until that day the what-is-running-in-paper study carried a
second copy of every paper leg (rows 93, 95, 96, 97, 249), each with its own champion mark and PAPER
pill, so the pooled ONE TABLE showed two blue champion dots for NOISE and six PAPER pills where four
legs run. The rule now: **a row in the paper study must never be a second copy of a configuration
that already has a row elsewhere on the board.** The PAPER pill on the canonical row is the single
statement that a configuration is in paper. The paper study keeps only rows with no canonical
counterpart — today, the gate overlays (94, 98, 99, 341) — and declares `liveIndex:true`, which makes
the renderer print, under its notes, a pointer line ("ALSO IN PAPER, ON THEIR OWN ROWS") listing every
row on the whole board tagged `'paper'`/`'both'` with its family, run chip and pill. Pointers, never
copies. Consequence: **exactly as many PAPER pills per family as there are real legs in
`api/paper.py`, and exactly one champion mark per family.**

**Say which layer.** `layer` (section 4, above) records whether the NinjaTrader demo account runs
the same configuration. It is declared, never inferred, from `tools/nt/*.cs` defaults and
`PAPER_TRADING.md`. As of 2026-08-22 only NOISE rows 1 (the core) and 99 (the forest gate the demo
asks before every entry) are `'both'`; the crowned Short Veto (row 2) is shadow-only because the
NinjaScript knob is default-off until an NT restart and an owner call. Nothing on the board may
claim otherwise.

**The run number must be readable beside the name.** The owner's other complaint: *"studies shows
noise champion as row 249. idk what past run its referring to."* The RUN column sits off-screen in
the pooled view, so every row persisted as a run shows a `#run` chip right after its name in ONE
TABLE view and whenever SPLIT BY RUN is on (click opens the run report). The RUN column stays.

---

## 5. Tagging so the filters pick a row up

Three of the four filters read tags you supply.

**Strategy type** reads `fam` on the row, falling back to `fam` on the study. Use the family
name the owner already says out loud: `NOISE`, `ORB`, `ENGU-Q`. If you invent a new
one it appears as its own button automatically, so pick a name the owner will recognise and
then use exactly that name everywhere.

**Verdict** reads `tone`. The five values are fixed, and each one has its own shape on the
chart so the verdict survives the monochrome theme with no colour at all:

| `tone` | Meaning | Mark on the chart |
| --- | --- | --- |
| `champ` | champion or baseline | large filled circle with a bright outline |
| `good` | beat it and held up | filled square |
| `frag` | works but fragile | hollow circle |
| `fail` | failed | cross |
| `ref` | reference or superseded | hollow triangle |

**Discovered** reads `disc` on the row, falling back to `disc` on the study.

**Run status** is derived: a row with a `runs` array is "ran as a run", a row without one is
"local only". You do not tag this yourself.

**Status** reads `live`, described in section 4B. Unlike run status you DO tag this yourself, and
an untagged row reads as neither crowned nor forward-tested.

**Study** is derived from the study's own `title`. You do not tag it.

---

## 6. The rules that keep the board honest

**Row numbers are permanent handles.** Once the owner has seen a numbered row, that number
belongs to that configuration forever. Never renumber a row, never reuse a number for
something else, and never close a gap left by a retired row. New rows take the next free
number across the whole board, not the next free number within one study. The row number is
also the link between a chart point and its table row, so changing one silently breaks the
other. The RANK column is the only ranking on the board that moves, and it is clearly
labelled as a position rather than a name.

**A missing figure is a dash with a reason, never a substitution.** If a row has no
walk-forward figure, it shows a dash, the dash explains why on hover, and the row leaves the
chart while that stage is selected. Never fill the gap with a number measured over a
different window, a different stage, or a different date range. Write the reason once in the
study's `dashWhy` and let every row inherit it; use the row's own `why` when one row has a
different reason from the rest.

**This board is for single strategies only. Combination studies do not belong on it.** The
owner decided this on 2026-08-19, in his own words: *"remove the orb+noise suggestion. we
arent comparing combining strategies."* The reason is margin. A pooled book trades several
strategies at once, so it ties up more margin than any single strategy does, and its raw
dollar profit is therefore bigger for that reason alone. The two can never be read as a
like-for-like comparison, which is exactly why the owner had the book studies taken off the
board. Do not add a pooled book, a two-leg or three-leg combination, or a weighting grid over
several strategies as a study here. Compare whole combinations in the RUNBOARD mode, which
exists for that job, and keep the research itself in the repository documents.

The removal was a clean deletion of the study entries from the registry and nothing else. No
rendering code was taken out, so the board could carry a combination study again unchanged if
the owner ever reverses the decision, and every result that was removed is still written down
in `BOOK.md`.

**Drawdown is always positive.** The column heading already says drawdown, so a leading minus
sign is wrong. Losing money figures in the profit columns do keep their minus sign.

**Do not compare across windows.** Two rows measured on different date ranges are not
comparable even inside one study. Say so in the row's `what` line and in the study notes, use
the strategy-type filter to let the owner read each family on its own, and record a `win` for
any local row whose range you actually know so the DATA WINDOW column and the common-window
warning can do their job. Never invent one to fill the column.

---

## 6A. The render gate

`tools/studies_render_probe.py` renders this board headlessly under a dozen control combinations
— every strategy, one strategy, each profit stage, each comparison basis, each ordering, the
value zoom and the time scope — and fails if any of them throws, draws more than one chart, or
empties the tables. `tools/wt.py ship` runs it whenever `index.html` changed, alongside the boot
gate. The boot gate only ever proved that the app starts; it never enters a view, and this repo
has shipped a view that crashed behind a green boot gate.

Run it yourself after touching the registry or the renderer:

    python tools/studies_render_probe.py

It needs no Firebase sign-in, because the registry is static data inside `index.html`. Run
history therefore reads as empty in the probe, so its counts are a floor: signed in, rows backed
by real runs pick up their run windows and the COMMON WINDOW basis reaches more of them.

---

## 7. Worked example — adding one new study

Suppose a new study finished: three volatility-band variants of ORB, discovered on
2026-09-02, two of them saved as real validate runs. The highest free row number on the
board is 66, so the new rows are 67, 68 and 69.

Append this to the end of the `RESEARCH_STUDIES` array:

```js
{key:'orbband',title:'ORB volatility-band variants',disc:'2026-09-02',isLbl:'IN-SAMPLE',fam:'ORB',
 sub:'Three volatility-band widths on the standing ORB crown. NQ 5-minute bars, 2010 to 2026.',
 notes:['The wide band is the only variant that held its lockbox stretch.',
        'Read this study on raw profit. Every row trades one strategy on one contract, so the dollars are comparable.'],
 dashWhy:{trd:'The study recorded money and ratios only, so no trade count exists for this row.'},
 rows:[
  {n:67,name:'ORB Crown',what:'The standing ORB crown, no band.',tone:'champ',read:'The thing to beat',
   live:'crown',liveWhy:'The standing ORB champion. It is not the configuration running in paper.',
   runs:[234],is:300932,wf:210441,lb:88943,tot:389874,dd:29142,pf:1.31,trd:2607},
  {n:68,name:'Band Wide',what:'Enter only outside a wide volatility band.',tone:'good',read:'Beats it and held up',
   runs:[271],is:311204,wf:219880,lb:94110,tot:405314,dd:27503,pf:1.34,trd:2402},
  {n:69,name:'Band Tight',what:'Enter only outside a tight volatility band.',tone:'fail',read:'Fails on profit',
   is:262040,wf:181330,lb:70115,tot:332155,dd:31880,pf:1.24}
 ]}
```

What happens with no further code change:

- A tile appears at the bottom of the board with the chart, the table and the two notes.
- `ORB` already exists as a strategy-type button, so these rows join it. Had `fam` been a new
  name, a new button would have appeared on its own.
- `2026-09-02` appears as a new DISCOVERED filter button.
- Rows 67 and 68 count as "ran as a run" and open their reports when clicked. Row 69 prints
  `local` and shows a dash under DATE RAN.
- Row 69 has no `trd`, so its trade cell is a dash that says the study recorded money and
  ratios only.
- Row 67 shows a CROWN pill and a thin ring on the chart; rows 68 and 69 show a dash under STATUS
  because they declared no `live` value, which is the correct reading for a research variant.
- Every row has all four stages, so nothing drops off the chart at any stage setting. Had
  row 69 lacked `wf`, selecting the walk-forward stage would drop it off the chart, the line
  under the chart would say one of three rows is not plotted and why, and its walk-forward
  cell would be a dash. Nothing would be borrowed to fill it.

Finally, follow the repo's standing release rule: bump `VERSION` in `index.html` by 0.1,
prepend a short entry to the `CHANGELOG` array, and ship from your own worktree.

---

## 7A. The view preferences this board persists

All of them go through the same `savePref` store every other view preference on the site uses, so
they survive a reload and a re-render. None of them is registry data.

| Preference | Values | What it holds |
| --- | --- | --- |
| `resStage` | `is` `wf` `lb` `tot` | the profit stage |
| `resAxis` | `auto` `raw` `ratio` | the vertical axis |
| `resDate` | `disc` `ran` `res` | the order-by control |
| `resFilt` | JSON object of arrays | the filter chips |
| `resScope` | `all` `7` `30` `90` | the time scope |
| `resSBasis` | `follow` `disc` `ran` | which date the time scope reads |
| `resColour` | `theme` `on` `off` | the board-only colour setting |
| `resBasis` | `asis` `common` `year` | **new** — the fair-comparison basis |
| `resZoom` | `all` `95` `90` `80` | **new** — how much of the value range the axes trim |
| `resLvl` | `all` `sweep` `valid` `cfg` `crown` | **new** — the pipeline level |
| `resCfgRun` | a run id | **new** — which run the CONFIGS level reads |
| `resChart` | `scatter` `par` | **new** — scatter or parallel coordinates |
| `resChH` | object, study `key` to a number | **new** — the dragged chart height per study, in the chart's own drawing units, clamped to 260–1400. A study absent from the object is at the standard 440. |

---

## 8. What is on the board today (2026-08-19)

16 studies, 215 rows.

| Study | Rows | What it covers |
| --- | --- | --- |
| NOISE single-strategy variants | 1–27 | The twenty-six filter variants of the NOISE strategy. |
| Does the weak-close filter transfer? | 47–66 | The weak-close filters carried across to ORB and ENGU-Q. |
| ORB breakeven and plateau hunt | 67–77 | Eleven exit variants of the ORB crown on identical entries. |
| ORB grail hunt, round one | 78–83 | The six searches that rebuilt ORB on a legally fillable entry. |
| ENGU-Q session and entry variants | 84–92 | Day session against 24 hours, timeframe, and how the entry fills. |
| What is running in paper right now | 94, 98, 99, 341 | The paper gate overlays only, plus a pointer line to every other paper leg on its own row. Table only, no chart. Rows 93, 95, 96, 97, 249 retired 2026-08-22 (duplicates). |
| ORB round three, the entry re-opened | 100–115 | The ORB entry re-tested under the current exit. |
| ORB ideas tested and killed | 116–129 | ORB ideas measured against the crown and rejected. |
| ENGU-Q limit depth, the whole curve | 130–142 | The rest of the ENGU-Q limit-depth curve. |
| ENGU-Q short mirror | 143–146 | The ENGU-Q short mirror. |
| ENGU-Q bar type and trailing stop | 147–158 | ENGU-Q bar type and trailing stop. |
| ENGU-Q concurrent positions | 159–160 | ENGU-Q concurrent positions. |
| NOISE parameter sweep, the cells behind the headlines | 161–183 | The NOISE campaign cells the round log only reported as a family verdict. |
| Do the NOISE filters carry to the ES contract? | 184–192 | The same nine NOISE configurations on a second contract, nothing re-fitted. |
| NOISE trade-context scan | 193–198 | Six blind scans, ninety-six statistical tests. Table only, no chart. |
| ORB hunt, the rest of the local cells | 199–235 | The rest of the August 17th ORB exit hunt, never saved as runs. |

Row 26 sits inside the NOISE study as a cross-reference to the older ORB crown, which is one
reason the NOISE study's row numbers are not contiguous. The other reason is row 25, which was
retired on 2026-08-19 and is described immediately below.

### Retired row numbers — never reuse these

On 2026-08-19 the owner had every pooled-book study taken off this board, for the reason given
in section 6. Forty-six rows were removed and their numbers are retired for good. Row numbers
are permanent handles, so nothing that stayed was renumbered and none of these numbers may ever
be handed to a future row. The next free row number on this board was then 262, not 236 and
not 25.

| Retired | Count | What it was |
| --- | --- | --- |
| 25 | 1 | The ORB-plus-NOISE pooled book that sat inside the NOISE study as a cross-reference. This is the row the owner named directly. |
| 28–46 | 19 | The pooled-books study: every two-leg and three-leg combination. |
| 236–251 | 16 | The book leg weighting grid. |
| 252–261 | 10 | The ten book legs re-measured on the book's own drawdown convention. |

None of the retired rows was tagged as crowned or as running in the paper forward test, so no
status tag moved and nothing on the board claims a book is being forward-tested. The research
behind all forty-six rows is untouched and still recorded in `BOOK.md`.

**Correction recorded 2026-08-22.** Later sessions did NOT honour the 236–261 retirement: rows
236–248 (the July full-history validates), 249 (the paper Short Veto copy), 250 (ENGU-Q Efficiency
0.25) and 251–340 (the TTM Squeeze study) were all handed out from that range. The owner has seen
those numbers, so they are now permanent and are not renumbered. The table above is kept as the
historical record; the live rule is simply: **the next free number is the highest number on the
board plus one, whatever the retired list says.** The registry check (`tools/studies_registry_check.py`)
enforces uniqueness.

| Retired 2026-08-22 | What it was | Canonical row now |
| --- | --- | --- |
| 93 | Paper: ORB — a copy of the ORB crown | 47 (run 234) |
| 95 | Paper: ENGU-Q — a copy of the run-226 leg, which left paper on 2026-08-21 | 87 (crown only, not in paper) |
| 96 | Paper: ENGU-Q Limit — a copy of Limit 0.50 | 92 (run 249) |
| 97 | Paper: NOISE — a copy of the NOISE baseline core | 1 (run 231) |
| 249 | Paper: NOISE Short Veto — a copy of the NOISE crown | 2 (run 241) |

Row 1 (the old NOISE champion) was moved from the `champ` mark to `ref` the same day so NOISE carries exactly one blue mark, row 2. These five numbers are retired for good. Row 341 (Paper: ENGU-Q + Efficiency Gate, run 265) was
added the same day because that gate overlay had no row anywhere. The next free row number **was 342 at that point**.

**Block ledger since 2026-08-22** (read the highest number on origin/main before taking a block —
several sessions add concurrently): 342-344 ENGU-Q efficiency, 345 Efficiency Gate on ES,
346-441 TTM Squeeze round 2, 442-465 TTM Squeeze round 3, 466-475 ENGU-Q day-type levers round 2
(equal-risk resize + buy-weakness tilt), **476-481 ORB band veto (2026-08-23,
CROSSFAMILY_DAYTYPE.md round 3 — the 0.6-0.8 prior-close band long veto, tested and NOT adopted;
~84% of the apparent band damage sat inside the spent lockbox year).**
**482-486 ES-native NOISE (2026-08-22/23, NOISE.md "2026-08-22 — ES-native study" — the first
re-TUNE of NOISE on ES, distinct from every transfer row; selection bar cleared, single
pre-registered holdout read FAILED, family dead on ES).**
The next free row number **when this ledger was written** was 487. Do not take a number from
that sentence, or from any other sentence in this document: the live rule is the one stated
above - the next free number is the highest number on the board plus one, read from
`origin/main`. `tools/studies_registry_check.py` prints the board's current range as
`numbers 1..N`, so N plus one is the answer. That check now reads the checkout it lives in
(it used to hardcode one session's worktree path — fixed 2026-08-23).

**The mismatch the board showed until 2026-08-21, now closed.** From 2026-08-16 to 2026-08-21 the
crowned ORB configuration was row 47 (run 234) while the paper forward test was still running the
previous crown (rows 26, 83 and 93, run 230). On 2026-08-21 the owner confirmed 234 as the ORB
baseline and both ORB paper legs were moved onto it, so row 47 now reads CROWN and PAPER. Rows 26
and 83 keep a `liveWhy` recording the dates they were in paper. The board is built to show that
kind of gap, not hide it; when it opens again, tag it the same way.

---

## 9. Local research, and the three rules it needs

Most of the studies added on 2026-08-19 are **local research**: work run through a committed
Python harness that never became a saved Auto-Validate run. None of those rows carries a `runs`
array, so every one of them prints `local` in the RUN column and none of them carries a date ran.
Three rules apply to this kind of study, and they matter more here than anywhere else on the
board.

**Never write a figure you did not measure.** Every number in those studies came either verbatim
from a committed round log or from re-running the committed harness. Where a harness was re-run,
the cells that overlap rows already on the board were checked against them and reproduce them to
the dollar; that check is what licenses the rest of the re-run. If you cannot reproduce a figure
cheaply, the row still belongs on the board with a dash and a reason.

**A cell that was tested and died still belongs on the board.** Two rows in the NOISE parameter
sweep carry dashes across every column, because the round log recorded that the cell was run and
failed but never wrote down its settings or its figures. They are on the board anyway, with the
reason on hover, because "this was tried and it did not work" is exactly the thing the board
exists to stop somebody rediscovering the expensive way.

**Say when a row is not one tested configuration.** Two of these studies are not straightforward
grids of backtests, and each says so in its own description rather than letting the reader assume.
The trade-context study is six statistical scans standing for ninety-six tests, over only two
backtested configurations, both of which were already on the board. A summarised row must never
be presented as if it were a single tested configuration, and a re-measurement must never be
counted as a new thing tested.

**One more practical note.** Several sessions add to this registry at the same time. Before you
write a row number, read the highest number currently on `origin/main` rather than the highest
number in your own checkout, and if you find that a concurrent session has already recorded a
configuration you were about to add, leave theirs alone and say in your own study's notes which
rows carry the rest of the family. Row numbers are permanent handles and a duplicate is worse
than a gap.

### The 2026-09-09 renumber - the collisions that rule was written for

Twice the advice above arrived too late and two studies shipped holding the same numbers, 65
rows in all. Rows 592-616 were claimed by the TTM Squeeze rounds 2 and 4 **and** by the ORB
crown-travel and exit-management-round-2 studies; rows 697-736 by TTM Squeeze round 5 **and**
by MISC rounds 20-23. `tools/wt.py` baselined all 65 in `KNOWN_DUP_ROWS` so the push gate would
still catch a NEW collision, and there they sat until the owner called for them to be settled.

They were resolved on 2026-09-09 (web v73.647) on the rule that **the study discovered first
keeps the number**. The TTM rounds carry `disc` 2026-08-22 and 2026-08-23; the other six carry
2026-08-24 and 2026-08-25. So the TTM rows kept 592-616 and 697-736, and the six later studies
moved, whole and in order, into the free range at the end of the board:

| Study | Was | Now |
| --- | --- | --- |
| ORB crown travel (`orbtravel`) | 592-598 | 1485-1491 |
| ORB exit management round 2 (`orbexits2`) | 599-616 | 1492-1509 |
| Round 20 (`misc20`) | 697-716 | 1510-1529 |
| Round 21 (`misc21`) | 717-725 | 1530-1538 |
| Round 22 (`misc22`) | 726-732 | 1539-1545 |
| Round 23 (`misc23`) | 733-736 | 1546-1549 |

Nothing was reused and no gap was closed: 592-616 and 697-736 now name the TTM rows alone, and
1485-1549 were free. Only the `n` field moved - every figure, tone and note travelled with its
row. `KNOWN_DUP_ROWS` is empty again, so the next collision blocks a push instead of being
baselined. The next free row number was 1550 when this was written - and 1550 was taken ten
minutes later by the next study to land. That is the point: read the board, not this
paragraph.

This is the second time a collision has been settled this way. The first is recorded in
`NOISE.md` as a "Board numbering note": that round wrote its rows as 737-787, found the numbers
taken, and moved to 1090-1140 *before* shipping. That is the cheap version. Renumbering after
the rows have shipped is a last resort, because it makes every reference written in between
ambiguous - which is the whole reason the rule above exists.

### Repeats and the duplicate-work guard

On 18 August 2026 four pinned NOISE validates ran twice. One session queued them and died;
a second session checked the queue, saw only jobs that were still queued or running, did not
see the four that had already **finished**, and queued them again. The repeats produced
identical figures, which is a real reliability check but adds no new evidence.

Two things came out of that. The repeats (runs 251, 252, 253 and 254) were archived, and the
four rows that named them moved those ids from `runs` into the new `repeats` field. And the
system now notices: every job is fingerprinted on the fields that decide its numbers, and that
fingerprint is compared against finished jobs as well as in-flight ones. The Builder asks
before queueing a repeat; the runner lets it through but tags it, so a future repeat arrives on
this board already labelled instead of waiting for somebody to spot four identical rows.
