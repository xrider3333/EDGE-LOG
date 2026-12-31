r"""tools/webull_freshness.py -- the Webull pipeline FRESHNESS MONITOR, box side (one pass).

WHY THIS EXISTS (C:\EdgeLog\manager\webull_sweep_1005\WEBULL_SILENT_FAILURES.md, 2026-10-05).
The executor's Firestore publish wedged from Sat 10-03 17:11 ET to Mon 09:13 ET (about 40 h):
every armed broker send was blocked, systemd showed the unit healthy, and nothing paged. The
sweep found 37 ways a step of the Webull paper pipeline can fail or go stale with nobody told
in time. This is the "single freshness monitor" it proposed: a SEPARATE process from the
executor (api/qqq_exec.py) and the signal engine (api/cloud_signal.py), run by
deploy/cloud/edgelog-freshness.timer every 2 minutes, 24/7, as the box user. It reads LOCAL
FILES ONLY -- no Firestore, no Webull, no broker call of any kind -- so the thing that wedges
the executor cannot wedge the watcher.

WHAT IT CHECKS (finding numbers refer to that file; times are New York, holidays and half days
from api/market_calendar):
  ALWAYS (24/7)
    exec_publish     state.json last_publish_ok_et older than max(15 min, 1.5x the advertised
                     renew cadence) -- #1, #2. URGENT while armed in session, else HIGH.
    exec_suppress    3+ "suppressing broker sends" lines in qqq_exec.log within 15 min -- the
                     lease read failing, every real order blocked (fail-CLOSED) -- #1, #3.
    exec_loop        the tick loop's own heartbeat (SERVING.lock, rewritten every tick, or
                     state.json's mtime) older than 10 min -- process wedged or gone.
    failed_unit:<u>  `systemctl --failed` lists a unit -- #17, #28, #33. The KEEL rebuild's own
                     unit (edgelog-keel-state.service) is no second push for a missed rebuild
                     (owner YES 2026-10-12 via MANAGER; fold_keel_rebuild_unit): QUIET while a
                     live leg's keel:<leg> or nq_master episode pushed (or opens pushed in the
                     same run); HELD (not opened) on a session day from the close to the 19:00 ET
                     KEEL check while the model is not yet trained through that session, so the
                     check decides; else (the model is current -- a failed hand re-run after a
                     good nightly build) its "Cloud box: needs a fix" note as before.
    disk / log_size  / at or above 80 %, any log over 100 MB -- #33.
    nq_master        the NQ master's last bar is older than the latest session whose 18:00 ET
                     has passed, or tools/keel_live_state.py's marker (keel/nq_stale_alert.json)
                     says that session's day is INCOMPLETE in the file -- #10. Checked from
                     18:00 ET (15:00 Arizona) on each session day -- after the PC's 17:20 ET
                     upload plus margin, BEFORE the 18:30 ET KEEL rebuild, so a hand re-run of
                     the upload still lands in time -- and kept open until the data lands.
                     THE ONE PUSHER of "NQ data did not reach the box" (WEBULL PUSH PLAN 10-07,
                     MANAGER #86 section 3): keel_live_state keeps its log line and marker, the
                     PC sweep its JSON and inbox, cloud_signal its state.json; none of them
                     pushes it. HIGH since 2026-10-11 while a live leg has a KEEL model and one
                     missed rebuild is a fallback (KEEL_FALLBACK_SESSIONS 1, below): "Trading:
                     AFFECTED - NOISE trades on the fixed size tilts only until the upload lands
                     and its sizing model is rebuilt." -- the ONE push of that stale episode
                     (the KEEL legs fold into it, quiet). Default before (KEEL still sized on
                     yesterday's model), and again if KEEL_FALLBACK_SESSIONS goes back above 1.
    keel:<leg>       a KEEL summary's data_through older than the latest session whose 19:00 ET
                     has passed (or the session before it when that one was a half day: the
                     builder drops a short final session) -- #11, #12. QUIET -- folded into the
                     nq_master note -- when it opens while nq_master is failing.
                     STALE KEEL NEVER SIZES (2026-10-11, owner via MANAGER #125): with
                     KEEL_FALLBACK_SESSIONS 1 (= api/cloud_signal KEEL_MAX_STALE_SESSIONS) ONE
                     missed rebuild already sizes the live leg on v12's fixed tilts only from
                     the next session, so this IS the fallback episode: ONE HIGH push the
                     evening the rebuild is missed ("QQQ book: CHECK NOW" / "Trading: AFFECTED -
                     NOISE trades on the fixed size tilts only until its sizing model is
                     rebuilt." / "The KEEL sizing model was not rebuilt after the close." / "Do:
                     ask Claude (PAPER-WB chat)." -- while edgelog-keel-state.service is failed
                     the problem line ends "... after the close - the rebuild job failed on the
                     box." and the unit's own note stays quiet), nothing more while it stays
                     open (the pre-open gate counts it pushed; api/cloud_signal records its own
                     fallback instead of pushing while it is open -- _monitor_owns_keel_stale),
                     and one low "OK" when the model is rebuilt. DEFAULT ("still sizing") only
                     for a summary whose age cannot be read: the engine keeps that model. Before
                     10-11: DEFAULT while 1 to 4 sessions old, then keel_fallback:<leg>.
    keel_fallback:<leg>  only while KEEL_FALLBACK_SESSIONS is above 1: that model is that many
                     sessions old -- from the next session the live leg sizes on v12's fixed
                     tilts only (KEEL FIXED-TILT FALLBACK). HIGH -- the second and last push of
                     a missed-night run. At 1 (today) it is folded into keel:<leg> and never
                     opens; a record an older monitor left open is kept as it is (no false "OK")
                     until the model is current, then closes.
                     A SHADOW leg's summary (keel_live_state writes leg_live false on it --
                     NOISE_422_KEEL, DIP_424K since 2026-10-09; no orders, ever; and any summary
                     whose leg key, the name before "_v", is in api/cloud_signal.SHADOW_LEGS --
                     read from that file's source, never imported -- so an unreadable or
                     unflagged one stays a shadow's) gets the same checks
                     too, but always QUIET and MEDIUM, worded "shadow leg, no orders": tracked in
                     status.json and relayed to the PC inboxes, never pushed -- its stale model
                     changes would-be trades only (at the fallback age they size on the fixed
                     tilts only). It
                     never gates the pre-open check either (MANAGER #108).
    keel_live:<leg>  LIVE KEEL (2026-10-12, MANAGER #143; the alert rules: Custom ML 10-12):
                     keel/keel_live_check.json (tools/keel_live_state.live_check, after each
                     nightly REFERENCE rebuild) says the leg's LIVE model failed one of its
                     alerts -- EXACT (the live state no longer equals its cut + a replay of its
                     append log), UNITS (its QQQ trades' median |P| outside 0.5x-2x of the NQ
                     ledger's) or CHAIN (the append handler refused a missed / doubled close).
                     ONE plain default-priority note per episode, worded by the first reason, no
                     "OK" push when it closes; ok null (the check failed) = no change. No file:
                     not checked. The live model DRIFTING from its NQ reference is expected (a
                     QQQ feed) and never pushed: keel/keel_drift.json is a report only.
  SESSION (09:30 to the close, 13:00 on half days)
    engine_hb        cloud_signal heartbeat over 3 min old or ok=false, lot or no lot -- #5.
    bar_age          newest CLOSED 5m bar closed more than 660 s ago (from 09:41) -- #6.
                     Also fails when a FRESH engine heartbeat says stalled=true (the
                     engine's own verdict, api/cloud_signal.py FEED HEALTH, 2026-10-05), and
                     names its bars_missing count; a heartbeat without those fields (an
                     older engine) is judged on the bar times alone, as before.
                     ONE PAGER: such an engine pages this episode itself ("QQQ book: prices stopped"),
                     so while its heartbeat is fresh and carries `stalled` the episode opens
                     QUIET here -- tracked in status.json (and relayed to the PC) but never
                     pushed, start or end. With a stale heartbeat (engine_hb pages that) or
                     an older engine, this monitor pages bar_age itself, as before.
    bar_source       a live bar cache came from yfinance on 2 runs in a row (the engine
                     fetches every 20-60 s, so that is 3+ fetches) -- #15. The 5m, plus every
                     other timeframe the engine stamped in the last BAR_SOURCE_FRESH_SEC (none
                     today: ENGU-Q's 1m is fetched by the shadow run since it became a no-order
                     tracker again, 2026-10-09 ~20:20 MST, and the shadow run never stamps the
                     live state -- its old 1m entry ages out of the window). QUIET (not
                     pushed) while a fresh engine heartbeat carries yf_fallback_streak: the
                     engine pages it ("QQQ book: backup prices") after 3 fetches in a row.
    tick_gap         tick loop silent over 30 s now, or the day's max gap rose past 30 s -- #3.
                     QUIET while the executor's own tick crash episode is open (its
                     tick_crash.json marker beside state.json, written when it pushed the
                     crash, refreshed on every failed tick, newer than the last good tick
                     and at most TICK_CRASH_MARKER_FRESH_SEC old): it already pushed it. A
                     process that has hung or died stops refreshing it -- paged as usual.
    qqq_1d           from 09:40, QQQ_1d's newest bar is not the previous session (the
                     engine refreshes it once a day at ~09:35) -- #14, 2 runs in a row.
                     QQQ_1d MISSING: ONE PAGER (MANAGER DECISION REC 2026-10-25): when the file
                     itself is MISSING or EMPTY (no line past the header whose time parses --
                     qqq_1d_file_state, the same read as api/cloud_signal
                     qqq_1d_missing_or_empty) it is its own episode, qqq_1d_missing (the
                     pre-open gate's id too; the stale qqq_1d is then no change, so a stale
                     episode already open when the file goes still pages the new cause), and
                     the ONE phone note for it: the engine records its DIP #424 "not trading"
                     and NOISE vol-window notes instead of pushing them while that file is
                     their cause and this monitor's heartbeat is fresh. The wording says
                     what the two legs do without it, off the 5m cache's depth
                     (qqq_1d_missing_affects): DIP #424's daily series is then the 5m sessions
                     alone -- under 430 it takes no new trades and sends no exit for its held
                     shares -- and NOISE's vol skip ranks on the 5m window (sessions - 1, off
                     under 60) instead of 252. It pages ONCE for the cause: an episode that
                     opens after the pre-open gate's note NAMED the same miss today (its lead
                     problem, not a "+N more" -- po["pushed"], cleared by a passing slot or a
                     run that finds the file back) opens without a push ("prepushed") but still
                     sends the one low "OK" when the file is back. An EMPTY file repairs itself
                     at the engine's next refresh (api/cloud_signal fetch_and_merge_daily keeps
                     a QQQ_1d.csv.corrupt-<stamp> copy and downloads it again), and that "OK"
                     is the note that says so -- when the session episode was open: a file the
                     pre-open gate named and the 09:35 refresh repairs gets no "OK" (the
                     episode never opens; the same for a missing file).
                     QQQ_1d STALE: TRUE IMPACT (MANAGER GO 2026-10-25): a file that HAS rows but
                     lacks the newest sessions (qqq_1d_stale, off the 5m cache's tail read in
                     collect) is NOT "a day short" for NOISE: its vol skip reads the daily bars
                     only for the sessions before the 5m window -- the same dates -- and loses
                     the lacking sessions only from the scale it puts them on, so it "can
                     change only on a day right at its limit" (the scale moved at most 1e-4 on
                     the box's bars, the skip never flipped). DIP #424 is unchanged while the 5m
                     cache holds each lacking session whole; it "decides on only part of
                     <day>'s prices" when one is partial there, and "takes no new trades and
                     sends no exit for its held shares" when one is missing there (or the two
                     files share under 20 sessions; the engine pages those too). Any of these
                     can change a trade, so the check stays HIGH; only a 5m cache deep enough
                     for both (all lacking sessions whole, 253+ sessions COUNTED in the file --
                     collect then reads its whole session list; a calendar count from its first
                     row is never proof: a torn first row or a hole in the history would
                     overcount it) is "not affected" (default). The pre-open gate's out-of-date
                     miss is worded the same way.
    vol_window:<leg> VOL WINDOW GUARD (MANAGER GO 2026-10-25): a fresh engine heartbeat's
                     "vol_window" entry for the leg says today's vol-skip window is SHORT --
                     NOISE's vol skip ranks on fewer than its 252 sessions because the daily
                     bridge passed nothing (QQQ_1d.csv missing or empty, thin overlap, a ratio
                     out of band, an error) or does not reach back far enough. Signals still
                     run, but today's trade-or-skip may differ from the backtest's ("Trading:
                     AFFECTED", as the engine's note says): on full history a ~92-session
                     window flips ~1 session in 28; under the skip's own floor (min_obs, 60)
                     the skip is OFF and never skips. MEDIUM, opens
                     on the first short run, QUIET -- the engine sends the one plain note per
                     live leg per day itself (api/cloud_signal _note_vol_window; when
                     QQQ_1d.csv is missing or empty it only records it, "record_only", and the
                     qqq_1d_missing check above is the note) -- and clears
                     the run a fresh entry says the window is full again (no "OK" push). An
                     entry from another day, or a leg the heartbeat no longer names (a restart:
                     the entry returns at its next new bar), is no change. A SHADOW leg's entry
                     (the shadow heartbeat; NOISE_422_*) is the same finding worded "shadow leg,
                     no orders". No heartbeat entry at all (an older engine): not checked.
    shadow_hb        shadow-legs heartbeat over 10 min old or ok=false -- #25 (MEDIUM).
  EOD (session days, from 16:10 ET)
    eod_summary / webull_flat   eod_summary_done_date and _webull_flat_after_eod (flat) are
                     TODAY -- #7, URGENT. (webull_flat is HIGH, saying so, while the executor's
                     KILL file is present: a halted book skips the flatten, so the check cannot
                     run.) ONE OWNER (WEBULL PUSH PLAN 10-07): the executor pushes the RESULT of
                     its after-close check (Webull not flat / position unreadable) the moment it
                     has it, so an episode that opens on such a result is QUIET here (status.json
                     and the PC inbox relay only); this monitor pushes "the check did not run"
                     (the executor cannot report its own absence) and the KILL case. A lot the
                     executor HOLDS OVERNIGHT (below) is expected at Webull after the close: the
                     executor stamps flat=true when Webull holds exactly the held lots ("held"
                     beside it), and every wording here names the held shares to keep instead of
                     "check Webull is flat".
    eod_settled      cloud_signal eod_settled has today -- #30. The ONE pusher of "today's close
                     was not settled": the engine only records eod_gave_up[today] (named here
                     when present) and the executor only logs the board event.
    fill_reconcile   (B1-A) the book's trades.csv vs Webull's fills in broker_orders.csv, paired
                     by tools/reconcile_core -- ONE high "Webull vs book: missing $X" note a day
                     when anything is unpaired; slippage only = no push, the day's line kept in
                     state.json / status.json "fill_reconcile". See FILL RECONCILE.
  PRE-OPEN GATE (session days; the 08:30 and 09:15 ET slots, each once)
    KEEL current (the live legs' summaries only), QQQ_1d newest bar no older than the session
    BEFORE the previous one (the most the cache can hold before the engine's ~09:35 refresh;
    a MISSING or EMPTY file is its own miss, qqq_1d_missing, worded as the qqq_1d check above;
    an older one is worded with its true impact, QQQ_1d STALE: TRUE IMPACT above),
    lease fresh (last publish within
    max(90 s, 2x renew)), not halted (breaker/kill today, KILL files), engine heartbeat fresh,
    Webull token NORMAL with more than 5 days left (#12, #14, #18, #19). The first slot that
    passes pushes "QQQ book: OK" (low, once a day -- which also proves the alert path works,
    #16); a miss pushes "QQQ book: CHECK NOW" (high) -- see PHONE TEXT. A KEEL miss already in
    an open episode that pushed (nq_master, keel:<leg> -- quiet ones were folded into the
    nq_master note -- keel_fallback:<leg>, keel:none) stays in the JSON and status only: the
    morning brings no second buzz for the same missed night.

ALERTS (#16). One push per EPISODE (the run a check first fails -- or its 2nd run in a row for
the debounced ones) and, when it passes again, one "OK" only if that episode's push was high or
urgent; problems that start in the same run go out as ONE push. Every push goes through
api/ntfy_push (token-aware) via a
PERSISTED OUTBOX (<home>/freshness/outbox.json): a push that fails stays queued and is retried
every run for up to 12 h (at most 5 sends a run; the outbox is rewritten after each one), so
a network blip delays a page instead of eating it (a late one says "Sent late - raised at
HH:MM" on its problem line). A windowed
check whose window ends while it is still failing is closed as "no longer checked": logged,
kept in status.json and relayed to the inboxes by the PC half, but NOT pushed again (the
opening push already said what to do; nothing was seen fixed).

PHONE TEXT (2026-10-07, owner GO "yes deploy box pings": the PC side's plain format from v73.1120
brought to the box). Every push is an api/ntfy_push.plain() note -- title "<area>: <status>"
under 40 characters, then "Trading: not affected." or "Trading: AFFECTED - <what>.", ONE plain
problem line ("+N more" when several started together), "Do: ...". Areas: "QQQ book" (the Webull
paper book) and "Cloud box" (disk, logs, a box service the book does not need). Priority by what
the problem does to TRADING: urgent only where the check was already URGENT (orders blocked while
armed in session, the close not run, Webull not confirmed flat); high when trading is affected;
default when it needs a fix today but trading is fine; low for data-only notes and every "OK".
Times are the owner's clock (America/Phoenix, ntfy_push.hhmm), never New York. Each check carries
its own wording as the verdict's "plain" dict ({area, affects, problem, action, priority}); the
verdict's "title"/"detail" -- what status.json, the log and the PC relay show -- are unchanged.
Before: "EDGELOG WB MONITOR: <developer title>" with "[SEVERITY] title: detail" lines, an "OK
again" push for every episode, and "QQQ book ready"/"QQQ book NOT ready" (urgent) from the gate.
  Pre-open gate:  not ready -> "QQQ book: CHECK NOW" (high), "Trading: AFFECTED - the QQQ book may
                  not trade at the open." (or what the lead miss really does: an old KEEL model, an
                  out-of-date daily price history ("NOISE's vol skip can change only on a day
                  right at its limit."), a missing daily price file: "DIP #424 takes no new trades
                  and sends no exit for its held shares, and NOISE's vol skip ranks on 92
                  sessions, not 252, until the file is back."), the lead miss in plain words "+N
                  more", its fix (a miss only
                  the owner can clear -- approve the Webull login, a halt or kill switch -- leads). A
                  token that merely expires within 5 days is "QQQ book: needs a fix" (default,
                  trading not affected today). Repeats by ntfy_push.dedupe inside the day: the 09:15
                  slot pushes only a NEW or WORSE miss; a new day starts fresh. ready -> "QQQ book:
                  OK" (low) "The QQQ paper book passed its 05:31 pre-open check." once a day, or
                  when it turns ready after a miss.
  Episodes:       e.g. "QQQ book: CHECK NOW" (urgent) / "Trading: AFFECTED - the QQQ book cannot send
                  orders." / "The QQQ order program stopped reporting at 07:10 - the board is
                  frozen." / "Do: ask Claude (PAPER-WB chat)."; "Cloud box: needs a fix" (default)
                  for the disk, a big log or a box service the book does not trade through; the
                  shadow legs' heartbeat is a low note (data only).
  Auto-restart:   "QQQ book: restarted" (low) when it worked -- flat, market closed ("not affected
                  (ENGU-Q's 10 shares held overnight, market closed)" when only a held lot was
                  open); "QQQ book: CHECK NOW" (high) when the restart command failed.

Outputs, all under <home>/freshness/: status.json (open alerts, this run's verdicts,
outbox depth, restart gate, the last KEEL_DIFFS_IN_STATUS KEEL size diffs -- what
tools/webull_freshness_pc.py reads over ssh),
freshness_heartbeat.json (this monitor's own liveness), state.json (its memory), and a log at
<home>/logs/freshness.log. If EDGELOG_FRESHNESS_PING_URL is set (a healthchecks.io-type
push-heartbeat URL, never logged), each completed run GETs it, so a dead box or timer pages
from outside (#4).

AUTO-RESTART (#2) -- ADOPTED BY THE OWNER 2026-10-05 (MANAGER #69): switched on by the box
config below, still OFF by default in code. When the executor's
publish has been down over 10 min (or 1.5x its advertised publish cadence when that is longer:
an unarmed executor publishes only every 600 s) OR its tick loop has been silent over 10 min,
the rule is:
restart edgelog-qqq-exec (and nothing else -- never cloud-signal or any other unit) ONLY
outside 09:25-16:10 ET on a session day (any time on a non-session day), ONLY while the book
is flat (state.json legs, _broker_resend and _broker_fill_capture all empty) or its only open
lots are ones the executor holds overnight on purpose (HOLD OVERNIGHT below: the lot is in
state.json, so a restart keeps it and the executor's boot reconcile checks it against Webull),
ONLY while
`systemctl is-active` says the unit is active (wedged) or failed -- an inactive unit was
stopped on purpose and is never started -- at most ONCE A DAY (New York date, the owner's
rule) and never twice within an hour across midnight (both saved before the restart is
issued), logged, pushed, and posted to the MANAGER and PAPER-WB inboxes by the PC relay
(tools/webull_freshness_pc.py reads status.json auto_restart.last_restart_et). It acts only when <home>/freshness/config.json says
{"auto_restart_exec": true} (the JSON literal true; any other value, a "true" string included,
is OFF); until then the same gate runs and only logs "would restart"
(once an hour), so the owner can read what it would have done before switching it on.

HOLD OVERNIGHT (OWNER GO 2026-10-09, MANAGER #106). ENGU-Q (executor leg ENGUQ) is no longer sold
at the executor's flat_by: its lot is carried in state.json past the close and exits on the
engine's signal in a later session. (ENGU-Q is a no-order shadow tracker since the OWNER DECISION of
2026-10-09 ~20:20 MST, so no ENGUQ lot is opened and nothing is held today; the checks below stay
for DIP #424, which is to be the held live leg later.) A HELD lot is an open state.json lot that carries the
executor's hold marker ("hold" / held_overnight) or whose leg is in the executor's hold list --
its config's session.hold_overnight_legs (a list of leg names), else HOLD_OVERNIGHT_LEGS below
(the same code default as api/qqq_exec.py, a test pins it), engine mode only. Such a lot is "flat
except held" for the auto-restart rule, is named (never "sell by hand") in the after-close
wording, and is listed in status.json "held_overnight" ([{leg, side, shares}]) for the PC relay.
DIP #424 LIVE (OWNER GO 2026-10-10, MANAGER #115): the executor trades DIP as SEVEN one-lot exec
legs, one per mechanism (DIP_RSI, DIP_DBL, DIP_PB, DIP_CAP, DIP_IBS, DIP_STREAK, DIP_GAPDN --
family "DIP", api/qqq_exec.DIP_LEGS), each 6 shares, every one held overnight by default; on
most days some are open after the close. They are KNOWN_LEGS and HOLD_OVERNIGHT_LEGS here (tests
pin both to the executor's), so after the close and for the auto-restart a book holding only its
DIP lots is "flat except held". Every wording names the family ONCE with the lots counted --
'DIP #424 long 18 (3 lots)' (developer text), "DIP #424's 18 held shares" (phone) -- never seven
leg names.

NEVER READS THE WEBULL TOKEN. token.txt is the SDK's own three-line file (token, expiry in
epoch ms, status); line 1 is read past and discarded, only lines 2-3 are parsed. Nothing here
prints NTFY_TOPIC, NTFY_TOKEN, the ping URL or any account field (the order adapter's
config.json is read for its "mode" key only).

KEEL SIZE DIFFS (2026-10-05, MANAGER #76). api/cloud_signal.py records each LIVE NOISE entry
where KEEL's size and the fixed rule's size differ (cloud_signal/keel_size_diffs.jsonl, once per
date + leg + entry time) and pushes it itself. This monitor only copies the last
KEEL_DIFFS_IN_STATUS records into status.json "keel_diffs" (oldest first) -- no verdict, no push
-- so the PC relay can post each one once to the MANAGER and PAPER-WB inboxes.

Usage (on the box):  venv/bin/python tools/webull_freshness.py [--dry-run] [--home DIR]
  --dry-run   evaluate and print the verdicts; no push, no restart, no file written.
"""
import argparse
import ast
import csv
import datetime as _dt
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import market_calendar  # noqa: E402  (see sys.path insert above)
from api import ntfy_push  # noqa: E402  (stdlib only; the one plain phone format)
from api import pc_heartbeat  # noqa: E402  (stdlib only; board 205 PC-off gate)
from tools import server_silent  # noqa: E402  (stdlib only; the server-dead alarm)
from tools import reconcile_core  # noqa: E402  (pure; the broker-agnostic fill reconcile)
from api import trade_id as _trade_id  # noqa: E402  (stdlib only; the broker signal id rule)

# api/cloud_signal.py is READ, never imported (see _shadow_leg_keys)
CLOUD_SIGNAL_SRC = os.path.join(ROOT, "api", "cloud_signal.py")

ET = ZoneInfo("America/New_York")

URGENT, HIGH, MEDIUM, INFO = "URGENT", "HIGH", "MEDIUM", "INFO"
_SEV_RANK = {INFO: 0, MEDIUM: 1, HIGH: 2, URGENT: 3}

# -- phone wording (PHONE TEXT in the module docstring) -----------------------------------------
BOOK, BOX = "QQQ book", "Cloud box"
ASK = "ask Claude (PAPER-WB chat)"
NO_ORDERS = "the QQQ book cannot send orders"
MAY_NOT_TRADE = "the QQQ book may not trade at the open"
# STALE KEEL NEVER SIZES (MANAGER #125): what a KEEL model too old to use does to the live leg
KEEL_NOT_REBUILT = "The KEEL sizing model was not rebuilt after the close"


def keel_fixed_tilts_affects(word="NOISE"):
    """The Trading line of a KEEL model too old to use: the leg trades on the fixed tilts only."""
    return f"{word} trades on the fixed size tilts only until its sizing model is rebuilt"
MAY_HOLD = "the QQQ book may still hold shares after the close"
# QQQ_1d MISSING: ONE PAGER (the qqq_1d check in the module docstring): what the two legs that
# read QQQ_1d.csv do without it. DIP #424's daily series needs trend_len 400 + 30 sessions
# (api/dip_live build_daily_series on api/cloud_signal DIP_424_PARAMS); NOISE's vol skip ranks
# on VOL_SKIP_SESSIONS and is off under VOL_SKIP_FLOOR (augur_strategies/NOISE_1_0.py
# VOL_SKIP_REF_SESSIONS / VOL_SKIP_LOOKBACK_SESSIONS) -- tests pin all three.
QQQ_1D_MISSING_ID = "qqq_1d_missing"      # the pre-open gate's miss id for that cause
DIP_MIN_SESSIONS = 430
VOL_SKIP_SESSIONS = 252
VOL_SKIP_FLOOR = 60
QQQ_1D_GONE_WORDS = {"missing": "The QQQ daily price file is missing on the cloud box",
                     "empty": "The QQQ daily price file on the cloud box is empty"}


def qqq_1d_missing_affects(k5):
    """The Trading line of a missing or empty QQQ_1d.csv, from `k5` -- the 5m cache's sessions
    before today (five_min_session_days; None when it cannot be read). Without the daily file
    DIP #424's series is those sessions plus today: under DIP_MIN_SESSIONS it is not ready -- no
    new trade, no exit for a held lot (api/cloud_signal step() skips the leg). NOISE's vol skip
    ranks yesterday against the sessions before it in the 5m window, k5 - 1 (api/cloud_signal
    _stash_vol_window's depth_5m; a test pins the two): short of VOL_SKIP_SESSIONS it ranks on
    those, under VOL_SKIP_FLOOR it is off (never skips). None when neither leg is affected."""
    parts = []
    if k5 is None or k5 + 1 < DIP_MIN_SESSIONS:
        parts.append(_dip_not_trading_words())
    noise = _noise_5m_window_words(k5)
    if noise:
        parts.append(noise)
    return (", and ".join(parts) + ", until the file is back") if parts else None


def _dip_not_trading_words():
    """What DIP #424 does while its daily series is not ready (api/cloud_signal step() skips the
    leg: no diff, no SEED)."""
    return f"{FAMILY_WORDS['DIP']} takes no new trades and sends no exit for its held shares"


def _noise_5m_window_words(k5):
    """NOISE's clause when its vol skip gets no daily bars and ranks on the 5m window alone:
    `k5` - 1 sessions (k5 = the 5m cache's sessions before today, None unknown), off under
    VOL_SKIP_FLOOR; None when that window is full (VOL_SKIP_SESSIONS)."""
    have = None if k5 is None else max(0, int(k5) - 1)
    if have is None:
        return "NOISE's vol skip ranks on the 5-minute prices alone"
    if have < VOL_SKIP_FLOOR:
        return "NOISE's vol skip is off"
    if have < VOL_SKIP_SESSIONS:
        return f"NOISE's vol skip ranks on {have} sessions, not {VOL_SKIP_SESSIONS}"
    return None


# QQQ_1d STALE: TRUE IMPACT (MANAGER GO 2026-10-25; the qqq_1d check in the module docstring).
# What a QQQ_1d.csv that HAS rows but lacks the newest sessions does, read off the engine's code
# (tests/test_cloud_signal_qqq_1d_stale.py proves each case on the box's real bars):
#   DIP #424 (api/dip_live build_daily_series) takes each date from the 5m cache when that
#     session is WHOLE there (first bar 09:30, last bar 5 minutes before the close), else from
#     QQQ_1d.csv, else from the partial 5m session. A lacking session whole in the 5m cache: the
#     same row, the same trades. PART of it: DIP decides on that partial session instead of the
#     official daily bar (a trade can change). NONE of it: a hole or the previous session missing
#     -- not ready, no entry and no exit (the engine pages that itself too). Fewer than
#     DAILY_MIN_OVERLAP sessions shared by the two files: its calibration refuses (not ready).
#   NOISE's vol skip (api/cloud_signal vol_prior_ranges_for_leg) tops the 5m window up with the
#     daily sessions BEFORE that window -- the same dates either way -- scaled by the median
#     5m/daily range ratio over the sessions both files hold, which loses the lacking ones. The
#     scale moves by a hair (under 1e-4 on the box's bars, 72 sessions one and two short), so
#     yesterday's rank can move by one place (once in those 144 runs: 09-09, 22.6 -> 22.2); the
#     skip itself changes only when that rank sits right at the vol_skip_pct line. Under
#     DAILY_MIN_OVERLAP shared sessions the daily bars are dropped (the engine's vol-window note
#     pages that too) and the skip ranks on the 5m window.
#     A 5m window that already holds VOL_SKIP_SESSIONS sessions before yesterday never reads the
#     daily bars (NOISE_1_0 _vol_percentile: today's rank reads ext[j-252:j], j = yesterday).
# Every case can change a trade except that last (deep-cache, all lacking sessions whole), so
# the check stays HIGH ("AFFECTED") and only that one is "not affected" (default) -- and only on
# the 5m cache's REAL session list (collect reads it when the calendar says the cache may be that
# deep): the calendar count from its first row overcounts a torn first row (09-18's time=200960)
# or a hole in the history, and either leaves yesterday's rank reaching into the daily bars.
DAILY_MIN_OVERLAP = 20      # api/cloud_signal DAILY_MIN_OVERLAP_SESSIONS == DIP_CAL_MIN_OVERLAP
QQQ_1D_STALE_UNKNOWN = "DIP #424 and NOISE may trade on an out-of-date price history"
NOISE_AT_THE_LINE = "NOISE's vol skip can change only on a day right at its limit"
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def five_min_whole(span, day):
    """True when a 5m session's (first bar, last bar) `span` -- (hour, minute) pairs, see
    five_min_day_spans -- is WHOLE the way api/dip_live five_min_sessions counts a session
    "complete": first bar 09:30, last bar 5 minutes before market_calendar's close for `day`."""
    (fh, fm), (lh, lm) = span
    ch, cm = close_hhmm(day)
    return (fh, fm) == SESSION_OPEN and lh * 60 + lm + 5 == ch * 60 + cm


def qqq_1d_stale(snap, today):
    """QQQ_1d STALE: TRUE IMPACT -- None while QQQ_1d.csv is missing or empty (qqq_1d_gone) or
    holds the session before `today`; else {"lacking" (the sessions after its newest bar through
    the one before `today`, [] when its newest bar cannot be read), "affects" (the Trading line;
    None = not affected), "dev" (the developer words)}, from the 5m cache's tail
    (snap["qqq_5m_spans"]), its first session (snap["qqq_5m_first"]) and, when collect read it
    (the two files share under DAILY_MIN_OVERLAP sessions by the calendar, or the calendar says
    the 5m cache may hold VOL_SKIP_SESSIONS of them), its full session list
    (snap["qqq_5m_days"]). "Not affected" is returned only off that list: without it the
    sessions are counted on the calendar, which can only overcount, and NOISE stays "at the
    line". See the block above."""
    if qqq_1d_gone(snap, today) is not None:
        return None
    prev = prev_session(today)
    d1 = qqq_1d_day(snap)
    if prev is None or (d1 is not None and d1 >= prev):
        return None
    spans, first = snap.get("qqq_5m_spans"), snap.get("qqq_5m_first")
    if d1 is None or spans is None or first is None:
        return {"lacking": [], "affects": QQQ_1D_STALE_UNKNOWN,
                "dev": "its newest bar or the 5m cache cannot be read -- impact unknown"}
    lacking = market_calendar.sessions_between(d1 + _dt.timedelta(days=1), prev)
    days = snap.get("qqq_5m_days")
    if days is not None:
        shared = sum(1 for x in days if x <= d1)
        k5 = sum(1 for x in days if x < today)
    else:
        shared = len(market_calendar.sessions_between(first, d1)) if first <= d1 else 0
        k5 = len(market_calendar.sessions_between(first, prev)) if first <= prev else 0
    absent = [s for s in lacking if s not in spans]
    inside = [s for s in lacking if s in spans]          # in the 5m window: the scale loses them
    part = [s for s in inside if not five_min_whole(spans[s], s)]
    far = shared < DAILY_MIN_OVERLAP
    # yesterday's rank is all 5m only on a COUNTED 253+ sessions (never the calendar's count)
    deep = days is not None and k5 - 1 >= VOL_SKIP_SESSIONS

    def iso(ds):
        return (", ".join(s.isoformat() for s in ds) if len(ds) <= 3 else
                f"{ds[0].isoformat()}..{ds[-1].isoformat()} ({len(ds)} sessions)")
    parts, dev = [], []
    if absent or far:
        parts.append(_dip_not_trading_words())
        why = (f"{iso(absent)} in neither file" if absent else
               f"{shared} session(s) in both files, its calibration needs {DAILY_MIN_OVERLAP}")
        dev.append(f"DIP #424 NOT READY ({why}: no entry, no exit -- the engine pages that too)")
    elif part:
        when = (f"{_WEEKDAYS[part[0].weekday()]}'s" if len(part) == 1 else f"{len(part)} days'")
        parts.append(f"{FAMILY_WORDS['DIP']} decides on only part of {when} prices")
        dev.append(f"DIP #424 reads the PARTIAL 5m session for {iso(part)} instead of the "
                   f"daily bar")
    else:
        dev.append("DIP #424 unchanged (the 5m cache holds those sessions whole)")
    if far:
        noise = _noise_5m_window_words(k5)
        dev.append(f"NOISE's vol skip gets no daily bars ({shared} shared session(s), under "
                   f"{DAILY_MIN_OVERLAP}; the engine's vol-window note pages that too)")
    elif inside and not deep:
        noise = NOISE_AT_THE_LINE
        dev.append(f"NOISE's vol-skip scale is measured on {len(inside)} session(s) fewer "
                   f"(the same daily dates; only a rank right at the skip line can change)"
                   + ("" if days is not None or k5 - 1 < VOL_SKIP_SESSIONS else
                      f" -- {k5} 5m sessions by the calendar, not counted in the file"))
    else:
        noise = None
        dev.append("NOISE unchanged (" + (f"its {VOL_SKIP_SESSIONS}-session window is all 5m"
                                          if inside else "no lacking session is in its scale")
                   + ")")
    if noise:
        parts.append(noise)
    return {"lacking": lacking, "affects": ", and ".join(parts) if parts else None,
            "dev": f"lacks {iso(lacking)}: " + "; ".join(dev)}


OWNER_FIXES = ("token_status", "halted", "kill")   # pre-open misses only the owner can clear
FLAT_DO = "check the Webull app is flat and sell by hand if needed"
# HOLD OVERNIGHT (module docstring): the executor's legs (api/qqq_exec.LEGS) and the ones it
# carries past flat_by by default (api/qqq_exec.HOLD_OVERNIGHT_LEGS) -- tests pin both equal.
# DIP #424 LIVE (OWNER GO 2026-10-10, MANAGER #115): seven one-lot exec legs, one per
# mechanism, family "DIP" (api/qqq_exec.DIP_LEGS / is_dip_leg -- pinned too), all held
# overnight. The words name the family once with its lots counted, never seven leg names.
DIP_LEGS = ("DIP_RSI", "DIP_DBL", "DIP_PB", "DIP_CAP", "DIP_IBS", "DIP_STREAK", "DIP_GAPDN")
KNOWN_LEGS = ("ORB", "ENGUQ", "NOISE", "NOISE555", "NOISE545") + DIP_LEGS  # + NOISE #555.1 / #545.1 keel (11-22)
HOLD_OVERNIGHT_LEGS = ("ENGUQ",) + DIP_LEGS
LEG_FAMILIES = {leg: "DIP" for leg in DIP_LEGS}
FAMILY_WORDS = {"DIP": "DIP #424"}
LEG_WORDS = dict({"ENGUQ": "ENGU-Q", "NOISE555": "NOISE #555.1 keel", "NOISE545": "NOISE #545.1 keel"},
                 **{leg: FAMILY_WORDS["DIP"] for leg in DIP_LEGS})
# box units by plain name, and whether the book trades through them
UNIT_WORDS = {
    "edgelog-qqq-exec.service": ("The QQQ order program", True),
    "edgelog-cloud-signal.service": ("The QQQ signal program", True),
    "edgelog-qqq-live.service": ("The real-money QQQ program", True),
    "edgelog-qqq-bars.service": ("The QQQ chart download", False),
    "edgelog-keel-state.service": ("The KEEL model rebuild", False),
    "edgelog-freshness.service": ("This monitor", False),
    "edgelog-runner.service": ("The job runner", False),
    "edgelog-healthcheck.service": ("The box health check", False),
}
# the KEEL rebuild's unit (deploy/cloud: the 18:30 ET timer and the NQ-push path both start it).
# While it is failed a live leg's keel:<leg> note names that cause, and the unit's own note is
# no second push for the same missed rebuild (fold_keel_rebuild_unit; owner YES 2026-10-12)
KEEL_UNIT = "edgelog-keel-state.service"
KEEL_REBUILD_FAILED = "the rebuild job failed on the box"


def _plain(problem, action=ASK, affects=None, area=BOOK, priority=None):
    """One check's phone wording -> the verdict's "plain" dict. priority None = urgent/high from
    the verdict's severity when trading is affected, else default (see _rec_priority)."""
    return {"area": area, "affects": affects, "problem": problem, "action": action,
            "priority": priority}


def hold_legs(exec_cfg):
    """The legs the executor holds overnight, from its config.json (read here as plain JSON):
    session.hold_overnight_legs when that is a list of known leg names ([] switches the hold
    off), else the code default HOLD_OVERNIGHT_LEGS. () when the executor runs in NinjaTrader
    mode (signal_source other than "engine"): the hold is engine mode only."""
    cfg = exec_cfg if isinstance(exec_cfg, dict) else {}
    if str(cfg.get("signal_source") or "engine").strip().lower() != "engine":
        return ()
    sess = cfg.get("session") if isinstance(cfg.get("session"), dict) else {}
    v = sess.get("hold_overnight_legs")
    if isinstance(v, list) and all(isinstance(x, str) and x in KNOWN_LEGS for x in v):
        return tuple(v)
    return HOLD_OVERNIGHT_LEGS


def held_lots(snap):
    """[{leg, side, shares}] of the executor's open state.json lots it holds overnight (the lot's
    own hold marker, or its leg in snap["hold_legs"] -- the code default when that is missing),
    sorted by leg. Never raises; [] for an unreadable state."""
    try:
        st = (snap or {}).get("exec_state")
        legs = st.get("legs") if isinstance(st, dict) else None
        if not isinstance(legs, dict):
            return []
        hold = (snap or {}).get("hold_legs")
        hold = HOLD_OVERNIGHT_LEGS if hold is None else tuple(hold)
        out = []
        for leg in sorted(legs):
            lot = legs[leg] if isinstance(legs[leg], dict) else {}
            if bool(lot.get("hold")) or lot.get("held_overnight") is True or leg in hold:
                sh = lot.get("shares_remaining", lot.get("shares"))
                try:
                    sh = int(round(abs(float(sh))))
                except (TypeError, ValueError):
                    sh = None
                out.append({"leg": str(leg), "side": lot.get("side"), "shares": sh})
        return out
    except Exception:
        return []


def is_dip_leg(leg):
    """True for one of DIP #424's exec legs (api/qqq_exec.is_dip_leg's twin -- a test pins it)."""
    return str(leg or "") in DIP_LEGS


def leg_word(leg):
    """'ENGUQ' -> 'ENGU-Q', 'DIP_RSI' -> 'DIP #424' (its family), any other leg as it is."""
    return LEG_WORDS.get(str(leg), str(leg))


def _held_groups(lots):
    """The held lots as the words name them: one entry per leg, except a FAMILY's lots (DIP
    #424's up to seven) -- ONE entry per family and side, shares summed (None once any lot's
    is unknown) and counted in "lots" (None on a plain leg). First-seen order. Never raises on
    a lot list held_lots() built."""
    out, fam_at = [], {}
    for x in lots or []:
        fam = LEG_FAMILIES.get(str(x.get("leg")))
        if fam is None:
            out.append({"word": leg_word(x.get("leg")), "side": x.get("side"),
                        "shares": x.get("shares"), "lots": None})
            continue
        g = fam_at.get((fam, x.get("side")))
        if g is None:
            g = fam_at[(fam, x.get("side"))] = {"word": FAMILY_WORDS.get(fam, fam),
                                                "side": x.get("side"), "shares": 0, "lots": 0}
            out.append(g)
        g["lots"] += 1
        sh = x.get("shares")
        g["shares"] = None if (sh is None or g["shares"] is None) else g["shares"] + sh
    return out


def held_text(lots):
    """Developer words: 'ENGU-Q long 10', 'DIP #424 long 18 (3 lots)' (', '-joined); '' when
    none."""
    return ", ".join("%s %s%s%s" % (g["word"], g.get("side") or "?",
                                    "" if g.get("shares") is None else " %d" % g["shares"],
                                    "" if g["lots"] is None else
                                    " (%d lot%s)" % (g["lots"], "" if g["lots"] == 1 else "s"))
                     for g in _held_groups(lots))


def held_lot_word(lots):
    """'lot' for one held lot, 'lots' for several (DIP #424 holds up to seven)."""
    return "lot" if len(lots or []) == 1 else "lots"


def held_shares_words(lots, held="held "):
    """Phone words: "ENGU-Q's 10 held shares" / "ENGU-Q's 10 held short shares" / "ENGU-Q's 10
    and NOISE's 5 held shares" / "DIP #424's 18 held shares" (a family's lots summed -- Webull
    shows one QQQ position, so the phone names the shares, not the lots) ("ENGU-Q's 10 shares"
    with held=""); '' when none."""
    lots = lots or []
    if not lots:
        return ""
    parts = [("%s's %s" % (g["word"], "" if g.get("shares") is None else "%d" % g["shares"])).rstrip()
             for g in _held_groups(lots)]
    short = all(x.get("side") == "short" for x in lots)
    return "%s %s%sshares" % (" and ".join(parts), held, "short " if short else "")


def flat_do(lots):
    """The after-close Do: line -- never "sell by hand" for a lot the book holds on purpose."""
    if not lots:
        return FLAT_DO
    return "check the Webull app holds only %s and sell anything else by hand" % held_shares_words(lots)


def held_short_do(lots):
    """The after-close Do: line when Webull holds FEWER shares than the held lot -- nothing to
    sell; the held trade may be missing shares."""
    return "check the Webull app for %s, then %s" % (held_shares_words(lots), ASK)


def webull_short_of_held(flat, lots):
    """True when the executor's after-close verdict says Webull holds FEWER shares than the
    held-overnight lots (on their side): `shares` is what Webull holds (unsigned), `held` the
    signed held lots and `off` how far Webull is from them. Never raises; False when unsure."""
    try:
        held = flat.get("held") if isinstance(flat.get("held"), dict) else None
        if held:
            want = sum(int(v) for v in held.values())
        else:
            want = sum((x["shares"] if x.get("side") != "short" else -x["shares"]) for x in lots)
        have = int(flat.get("shares") or 0)
        if not want or have >= abs(want):
            return False
        off = flat.get("off")
        # same side: off = |held| - shares; on the other side: off = |held| + shares
        return off is None or int(off) == abs(want) - have
    except Exception:
        return False


def _plain_age(sec):
    """45 -> '45 seconds', 840 -> '14 min', 9000 -> '2.5 hours'; None -> None."""
    if sec is None:
        return None
    sec = max(0.0, float(sec))
    if sec < 120:
        return "%d seconds" % sec
    if sec < 7200:
        return "%d min" % round(sec / 60)
    return "%.1f hours" % (sec / 3600)

# -- thresholds (seconds unless named otherwise) ---------------------------------------------
PUBLISH_STALE_FLOOR_SEC = 900.0      # 15 min: the off-hours publish cadence is 600 s
PUBLISH_STALE_MARGIN = 1.5           # x lease.renew_every_sec, same margin as the dead-man
SUPPRESS_PHRASE = b"suppressing broker sends"
SUPPRESS_WINDOW_SEC = 900.0
SUPPRESS_MIN_HITS = 3
EXEC_LOOP_SILENT_SEC = 600.0
COPY_SILENT_SEC = 120.0                # the real-money copy (api/live_copy.py)
DISK_PCT_MAX = 80.0
LOG_MAX_BYTES = 100 * 1024 * 1024
ENGINE_HB_STALE_SEC = 180.0          # 2x api/qqq_exec.py's ENGINE_HEARTBEAT_STALE_SEC
SHADOW_HB_STALE_SEC = 600.0
BAR_SEC = 300
BAR_CLOSE_STALE_SEC = 660.0          # two 5m bars + 60 s
# bar_source: a non-5m timeframe counts only while the engine stamped it this recently (it
# stamps every live timeframe on each ~30 s fetch); an entry no live leg refreshes any more
# is left behind in state.json and must not keep the check failing
BAR_SOURCE_FRESH_SEC = 600.0
BAR_CHECK_AFTER_OPEN_MIN = 11        # 09:30 bar closes 09:35; +660 s = 09:46 at the latest
QQQ_1D_CHECK_FROM = (9, 40)          # the engine refreshes QQQ_1d once a day at ~09:35
TICK_GAP_SESSION_SEC = 30.0
SESSION_OPEN = (9, 30)
EOD_CHECK_FROM = (16, 10)              # a normal day; eod_check_from() moves it on a half day
EOD_CHECK_AFTER_CLOSE_MIN = 10
EVENING_CHECK_FROM = (19, 0)
NQ_CHECK_FROM = (18, 0)              # before the 18:30 ET KEEL rebuild (WEBULL PUSH PLAN 10-07)
KEEL_REBUILD_AT = (18, 30)           # deploy/cloud/edgelog-keel-state.timer, New York time
KEEL_FALLBACK_SESSIONS = 1           # = api/cloud_signal.KEEL_MAX_STALE_SESSIONS (a test pins it)
NQ_MARKER = "nq_stale_alert.json"    # tools/keel_live_state.STALE_MARKER, in the keel dir
KEEL_LIVE_CHECK_FILE = "keel_live_check.json"  # tools/keel_live_state.LIVE_CHECK_FILE (keel dir)
VOL_WINDOW_KEY = "vol_window"        # api/cloud_signal.VOL_WINDOW_KEY, a heartbeat key (a test pins it)
PREOPEN_SLOTS = ((8, 30), (9, 15))
PREOPEN_LEASE_FLOOR_SEC = 90.0
PREOPEN_LEASE_MARGIN = 2.0
TOKEN_MIN_DAYS = 5.0
# LIVE TOKEN GATE (B7, 2026-11-04, MANAGER audit): while the box is LIVE-armed (config mode
# LIVE + the arm file present) the LIVE token must outlive today's session -- expiring
# before this ET time, or any status other than NORMAL, pages URGENT (pre-open and all day)
LIVE_TOKEN_MUST_LAST_UNTIL = (16, 30)
RESTART_PUBLISH_DOWN_SEC = 600.0
RESTART_TICK_GAP_SEC = 600.0
RESTART_COOLDOWN_SEC = 3600.0
RESTART_PROTECTED = ((9, 25), (16, 10))   # session days only
EXEC_UNIT = "edgelog-qqq-exec.service"
OUTBOX_MAX_AGE_SEC = 12 * 3600.0
OUTBOX_MAX_SENDS_PER_RUN = 5         # x 8 s ntfy timeout = 40 s, well inside TimeoutStartSec=100
WINDOW_HOLD_SEC = 0.0                # a windowed check closes the run its window ends
KEEL_DIFFS_IN_STATUS = 20            # status.json "keel_diffs": the last N records

DEFAULT_CONFIG = {"auto_restart_exec": False}


# -- paths ------------------------------------------------------------------------------------
def default_paths(home=None):
    """Every file this monitor reads or writes. With an explicit `home` (tests) nothing comes
    from the environment; without one the same env overrides the services use apply."""
    env = {} if home else os.environ
    home = home or os.environ.get("EDGELOG_HOME") or os.path.expanduser("~/edgelog")
    exec_dir = env.get("EDGELOG_QQQ_EXEC_DIR") or os.path.join(home, "qqq_exec")
    cs_dir = os.path.join(home, "cloud_signal")
    out_dir = os.path.join(home, "freshness")
    return {
        "home": home,
        "exec_state": os.path.join(exec_dir, "state.json"),
        "exec_config": os.path.join(exec_dir, "config.json"),
        "exec_kill": os.path.join(exec_dir, "KILL"),
        "serving_lock": os.path.join(exec_dir, "SERVING.lock"),
        "serving_standby": os.path.join(exec_dir, "SERVING.lock.standby"),
        "live_copy_dir": os.path.join(home, "qqq_live"),
        "exec_tick_crash": os.path.join(exec_dir, "tick_crash.json"),
        # FILL RECONCILE (B1-A): the executor's own records, read only after the close
        "exec_trades": os.path.join(exec_dir, "trades.csv"),
        "broker_orders": os.path.join(exec_dir, "broker_orders.csv"),
        "exec_log": os.path.join(home, "logs", "qqq_exec.log"),
        "logs_dir": os.path.join(home, "logs"),
        "orders_config": env.get("EDGELOG_WEBULL_ORDERS_CONFIG")
        or os.path.join(home, "webull_orders", "config.json"),
        "orders_kill": env.get("EDGELOG_WEBULL_ORDERS_KILL")
        or os.path.join(home, "webull_orders", "KILL"),
        # the owner's hand-made LIVE arm file (api/webull_orders.DEFAULT_ARM_LIVE_FILE); a
        # config.json "arm_live_file" overrides it (read_live_config)
        "orders_arm": env.get("EDGELOG_WEBULL_ARM_LIVE")
        or os.path.join(home, "webull_orders", "ARM_LIVE"),
        "cs_state": os.path.join(cs_dir, "state.json"),
        "cs_heartbeat": os.path.join(cs_dir, "heartbeat.json"),
        "shadow_heartbeat": os.path.join(cs_dir, "shadow", "heartbeat.json"),
        "keel_dir": os.path.join(cs_dir, "keel"),
        "keel_diffs": os.path.join(cs_dir, "keel_size_diffs.jsonl"),
        "qqq_5m": os.path.join(home, "ohlc", "QQQ_5m.csv"),
        # older 5m history api/cloud_signal splices in front of QQQ_5m.csv (_prepend_backfill)
        "qqq_5m_backfill": os.path.join(home, "ohlc", "QQQ_5m_backfill.csv"),
        "qqq_1d": os.path.join(home, "ohlc", "QQQ_1d.csv"),
        "nq_master": os.path.join(home, "nq", "NOADJ_NQ_5m_RTH.csv"),
        "token_files": [
            os.path.join(env.get("EDGELOG_WEBULL_TOKEN_DIR")
                         or os.path.join(home, "webull_token"), "token.txt"),
            os.path.join(env.get("EDGELOG_WEBULL_PAPER_TOKEN_DIR")
                         or os.path.join(home, "webull_paper_token"), "token.txt"),
        ],
        "out_dir": out_dir,
        "status": os.path.join(out_dir, "status.json"),
        "heartbeat": os.path.join(out_dir, "freshness_heartbeat.json"),
        "monitor_state": os.path.join(out_dir, "state.json"),
        "outbox": os.path.join(out_dir, "outbox.json"),
        "config": os.path.join(out_dir, "config.json"),
        "log": os.path.join(home, "logs", "freshness.log"),
    }


# -- small readers (never raise) --------------------------------------------------------------
def read_json(path):
    """(data, error). Missing file -> (None, "missing"); bad JSON -> (None, "unreadable: ...")."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), None
    except FileNotFoundError:
        return None, "missing"
    except (OSError, ValueError) as e:
        return None, f"unreadable: {type(e).__name__}"


def write_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True, default=str)
    os.replace(tmp, path)


def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def read_keel_diffs(path, last=KEEL_DIFFS_IN_STATUS, max_bytes=256 * 1024):
    """The last `last` KEEL size-diff records (dicts, oldest first) from the engine's
    keel_size_diffs.jsonl (api/cloud_signal.py KEEL ENTRY EXTRAS). Reads the file's tail only;
    a missing file is [], a torn or non-JSON line is skipped. Never raises."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out[-int(last):] if last else out


def last_csv_line(path, nbytes=8192):
    """Last non-empty, non-header line of a (possibly large) CSV, or None."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - nbytes))
            chunk = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    for ln in reversed(chunk.splitlines()):
        ln = ln.strip()
        if ln and not ln.lower().startswith("time"):
            return ln
    return None


def last_bar_epoch(path):
    """First field of the CSV's last row as an int epoch, or None."""
    ln = last_csv_line(path)
    if not ln:
        return None
    try:
        return int(float(ln.split(",")[0]))
    except (ValueError, OverflowError):     # an "inf" field used to raise out of collect()
        return None


def _csv_row_epochs(path):
    """Yields the first field of each line past the header that reads as an int epoch (blank,
    header and unparseable lines skipped); raises OSError when the file cannot be opened."""
    with open(path, "rb") as f:
        for raw in f:
            ln = raw.decode("utf-8", "replace").strip()
            if not ln or ln.lower().startswith("time"):
                continue
            try:
                yield int(float(ln.split(",")[0]))
            except (ValueError, OverflowError):
                continue


def qqq_1d_file_state(path):
    """"missing" when QQQ_1d.csv does not exist, "empty" when no line past the header has a time
    that parses (0 bytes, a header only, nothing readable), else None -- api/cloud_signal
    qqq_1d_missing_or_empty's read exactly (a test pins the two): while it says missing or empty
    the engine pushes neither its DIP not-ready nor its NOISE vol-window note, and this
    monitor's qqq_1d_missing check (and the pre-open gate's miss) always fails then. A file
    that cannot be read is None (the engine pages its own notes as before). Never raises."""
    try:
        for _epoch in _csv_row_epochs(path):
            return None
    except FileNotFoundError:
        return "missing"
    except Exception:
        return None
    return "empty"


def five_min_session_days(paths):
    """Sorted distinct New York dates of the RTH rows (09:30-16:00, Mon-Fri -- qqq_paper
    build_arrays' filter) in QQQ_5m.csv, plus QQQ_5m_backfill.csv's rows older than its first
    one (api/cloud_signal historical_bars: the history both DIP's daily series and NOISE's vol
    window are cut from). None when QQQ_5m.csv cannot be read or holds no row. Read only while
    QQQ_1d.csv is missing or empty, so far behind that the two files share under
    DAILY_MIN_OVERLAP sessions, or behind the 5m cache while the calendar says that cache may
    hold VOL_SKIP_SESSIONS sessions (qqq_1d_stale's "not affected" is judged on this list only)
    -- a full read. Never raises."""
    try:
        epochs = list(_csv_row_epochs(paths["qqq_5m"]))
    except Exception:
        return None
    if not epochs:
        return None
    first = min(epochs)
    try:
        older = [e for e in _csv_row_epochs(paths["qqq_5m_backfill"]) if e < first]
    except Exception:
        older = []
    days = set()
    for e in older + epochs:
        try:
            t = _dt.datetime.fromtimestamp(e, tz=ET)
        except (OverflowError, OSError, ValueError):     # a torn row's absurd epoch
            continue
        if t.weekday() < 5 and SESSION_OPEN <= (t.hour, t.minute) < (16, 0):
            days.add(t.date())
    return sorted(days)


TAIL_READ_BYTES = 65536     # QQQ_5m.csv's last ~10 sessions: the first chunk five_min_day_spans reads


def _tail_row_epochs(path, since_epoch):
    """The first-field epochs (as _csv_row_epochs reads them) of the rows of `path` at or after
    `since_epoch`, read from the END in growing chunks until a row before it -- or the file's
    start -- is in the chunk (the cache is written sorted by time). Raises OSError when the file
    cannot be opened."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        n = min(size, TAIL_READ_BYTES)
        while True:
            f.seek(size - n)
            lines = f.read(n).split(b"\n")
            if n < size:
                lines = lines[1:]                        # the chunk's first line may be cut
            epochs = []
            for raw in lines:
                ln = raw.decode("utf-8", "replace").strip()
                if not ln or ln.lower().startswith("time"):
                    continue
                try:
                    epochs.append(int(float(ln.split(",")[0])))
                except (ValueError, OverflowError):
                    continue
            if n >= size or (epochs and min(epochs) < since_epoch):
                return [e for e in epochs if e >= since_epoch]
            n = min(size, n * 4)


def five_min_day_spans(paths, after):
    """QQQ_1d STALE: TRUE IMPACT -- {New York date: ((h, m) of its first bar, (h, m) of its last
    bar)} for QQQ_5m.csv's RTH rows (five_min_session_days' filter) dated AFTER `after` (a date:
    QQQ_1d.csv's newest bar), read from the file's end -- one TAIL_READ_BYTES read while the
    daily file is current. A date with no row is not in it. None when QQQ_5m.csv cannot be read.
    Never raises."""
    since = int(at(after + _dt.timedelta(days=1), (0, 0)).timestamp())
    try:
        epochs = _tail_row_epochs(paths["qqq_5m"], since)
    except Exception:
        return None
    spans = {}
    for e in epochs:
        try:
            t = _dt.datetime.fromtimestamp(e, tz=ET)
        except (OverflowError, OSError, ValueError):     # a torn row's absurd epoch
            continue
        hm = (t.hour, t.minute)
        if t.weekday() < 5 and SESSION_OPEN <= hm < (16, 0):
            lo, hi = spans.get(t.date(), (hm, hm))
            spans[t.date()] = (min(lo, hm), max(hi, hm))
    return spans


def _first_rth_day(path):
    """The New York date of `path`'s first RTH row (five_min_session_days' filter: Mon-Fri,
    09:30-16:00), or None when it holds none; rows before it -- a torn row's absurd epoch, an
    off-hours bar -- are skipped. Reads only up to that row. Raises OSError when the file
    cannot be opened."""
    rows = _csv_row_epochs(path)
    try:
        for e in rows:
            try:
                t = _dt.datetime.fromtimestamp(e, tz=ET)
            except (OverflowError, OSError, ValueError):
                continue
            if t.weekday() < 5 and SESSION_OPEN <= (t.hour, t.minute) < (16, 0):
                return t.date()
        return None
    finally:
        rows.close()                                    # the file is closed here, not at GC


def five_min_first_day(paths):
    """The New York date of the 5m history's oldest RTH row: QQQ_5m_backfill.csv's first one
    when it is older than QQQ_5m.csv's (api/cloud_signal historical_bars splices the backfill in
    front), else QQQ_5m.csv's (_first_rth_day: a torn first row -- 09-18's time=200960 sorts to
    the top -- never sets it). None when QQQ_5m.csv cannot be read or holds no RTH row. Reads
    only each file's first rows. Only an estimate from the calendar's side (a hole in the
    history is not seen): collect reads the whole list before qqq_1d_stale says "not affected".
    Never raises."""
    firsts = []
    for key in ("qqq_5m", "qqq_5m_backfill"):
        try:
            first = _first_rth_day(paths[key])
        except Exception:                               # missing, unreadable
            first = None
        if first is not None:
            firsts.append(first)
        elif key == "qqq_5m":
            return None
    return min(firsts)


def epoch_to_et_date(epoch):
    return _dt.datetime.fromtimestamp(epoch, tz=ET).date()


def daily_bar_date(epoch):
    """The trading date a DAILY bar's epoch stands for. Daily bars are stamped at local
    midnight (00:00 ET, or 04:00/05:00 UTC); +6 h keeps a stamp a few hours either side of ET
    midnight on the right calendar day in both DST states."""
    return (_dt.datetime.fromtimestamp(epoch, tz=ET) + _dt.timedelta(hours=6)).date()


def parse_iso(s):
    try:
        d = _dt.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=ET)


def serving_lock_epoch(path):
    """SERVING.lock holds "<pid> YYYY-MM-DD HH:MM:SS" (ET, rewritten every tick)."""
    try:
        with open(path, encoding="utf-8") as f:
            parts = f.read().split()
        naive = _dt.datetime.strptime(" ".join(parts[1:3]), "%Y-%m-%d %H:%M:%S")
        return naive.replace(tzinfo=ET).timestamp()
    except (OSError, ValueError, IndexError):
        return None


def read_token_meta(path):
    """(expires_epoch_sec, status) from the Webull SDK's token.txt, or (None, None) when the
    file is absent. Line 1 is the token itself: it is read past and discarded, never kept,
    parsed, logged or returned. Line 2 is the expiry in epoch ms, line 3 the status."""
    try:
        with open(path, encoding="utf-8") as f:
            f.readline()                     # the token -- skipped on purpose
            exp_line = f.readline().strip()
            status = f.readline().strip() or None
    except OSError:
        return None, None
    expires = None
    if exp_line.isdigit():
        expires = int(exp_line) / (1000.0 if len(exp_line) >= 12 else 1.0)
    return expires, status


def read_mode(path):
    """The order adapter's "mode" (OFF/PAPER/LIVE) -- the only key read from that file."""
    data, _err = read_json(path)
    if isinstance(data, dict):
        return str(data.get("mode") or "OFF").upper()
    return "OFF"


def read_live_config(path, arm_default, token_name="webull_token"):
    """LIVE TOKEN GATE (B7): the order adapter's LIVE facts from its config.json, read as plain
    JSON (never imported): mode, whether the arm file is present, live_legs (api/webull_orders
    rails.live_legs, [] = nothing trades live), the share caps, and whether the LIVE stock
    account is pinned (account.stock_last4 present -- its value is never copied out). `armed`
    is mode LIVE AND the arm file present, the adapter's own effective-LIVE rule. No credential
    or token value is read here."""
    data, _err = read_json(path)
    cfg = data if isinstance(data, dict) else {}
    rails = cfg.get("rails") if isinstance(cfg.get("rails"), dict) else {}
    acct = cfg.get("account") if isinstance(cfg.get("account"), dict) else {}
    mode = str(cfg.get("mode") or "OFF").upper()
    arm_file = cfg.get("arm_live_file") or arm_default
    legs = rails.get("live_legs")
    if isinstance(legs, str):
        legs = [legs]
    legs = sorted(str(x) for x in (legs if isinstance(legs, list) else []) if x not in (None, ""))
    arm_present = bool(arm_file) and os.path.exists(arm_file)
    return {
        "mode": mode, "arm_file": arm_file, "arm_present": arm_present,
        "armed": mode == "LIVE" and arm_present,
        "live_legs": legs,
        "caps": {"max_shares_per_leg": rails.get("max_shares_per_leg"),
                 "max_total_position_shares": rails.get("max_total_position_shares")},
        "account_pinned": bool(str(acct.get("stock_last4") or "").strip()),
        "token_name": token_name,
    }


def live_summary(live):
    """One developer line of the LIVE facts for a verdict/miss: mode, arm, legs, caps, pin."""
    live = live if isinstance(live, dict) else {}
    caps = live.get("caps") or {}
    return (f"mode={live.get('mode')} arm={'present' if live.get('arm_present') else 'absent'} "
            f"live_legs={live.get('live_legs') or []} caps(per_leg="
            f"{caps.get('max_shares_per_leg')}, total={caps.get('max_total_position_shares')}) "
            f"account={'pinned' if live.get('account_pinned') else 'NOT pinned'}")


def live_token_problem(live, tokens, now_et):
    """The LIVE token's fault while the box is LIVE-armed, else None: (id, developer text,
    phone problem). Read from read_token_meta's (expires, status) only -- never the token."""
    if not (isinstance(live, dict) and live.get("armed")):
        return None
    name = live.get("token_name") or "webull_token"
    tok = (tokens or {}).get(name)
    if tok is None:
        return ("live_token", f"LIVE armed but no live Webull token file ({name}) on the box",
                "The Webull LIVE login is missing on the cloud box.")
    expires, status = tok
    if status != "NORMAL":
        return ("live_token_status",
                f"LIVE armed but the live Webull token status is {status or 'unknown'} -- "
                "approve it in the Webull app", "The Webull LIVE login needs approval.")
    until = at(now_et.date(), LIVE_TOKEN_MUST_LAST_UNTIL)
    if expires is None:
        return ("live_token_expiry", "LIVE armed but the live Webull token expiry is unreadable",
                "The Webull LIVE login's expiry date cannot be read.")
    if expires < until.timestamp():
        when = _dt.datetime.fromtimestamp(expires, ET)
        return ("live_token_expires",
                f"LIVE token expires {when.strftime('%m-%d %H:%M')} ET, before "
                f"{until.strftime('%H:%M')} ET today -- refresh the token",
                "The Webull LIVE login expires before today's close." if expires > now_et.timestamp()
                else "The Webull LIVE login has expired.")
    return None


def failed_units(run_cmd=None):
    """(units, error). `systemctl --failed`; error is set when systemctl is unavailable."""
    run_cmd = run_cmd or subprocess.run
    try:
        r = run_cmd(["systemctl", "--failed", "--no-legend", "--plain"],
                    capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"{type(e).__name__}"
    if r.returncode != 0 and not (r.stdout or "").strip():
        return None, f"rc={r.returncode}"
    units = []
    for ln in (r.stdout or "").splitlines():
        parts = ln.replace("\u25cf", " ").split()
        if parts:
            units.append(parts[0])
    return units, None


def scan_log_for(path, phrase, offset, max_bytes=4 * 1024 * 1024):
    """(hits, new_offset) -- occurrences of `phrase` appended since `offset`. offset None ->
    first sight: start at the end, count nothing (old lines are history, not news). A file
    smaller than the offset was truncated by logrotate's copytruncate: start again at 0."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return 0, None
    if offset is None:
        return 0, size
    if size < offset:
        offset = 0
    start = max(offset, size - max_bytes)
    try:
        with open(path, "rb") as f:
            f.seek(start)
            data = f.read(size - start)
    except OSError:
        return 0, offset
    return data.count(phrase), size


# -- calendar helpers -------------------------------------------------------------------------
def at(day, hhmm):
    return _dt.datetime(day.year, day.month, day.day, hhmm[0], hhmm[1], tzinfo=ET)


def hhmm(now_et):
    return (now_et.hour, now_et.minute)


def close_hhmm(day):
    h, m = market_calendar.session_close_et(day).split(":")
    return (int(h), int(m))


def prev_session(day):
    d = day - _dt.timedelta(days=1)
    for _ in range(15):
        if market_calendar.is_session(d):
            return d
        d -= _dt.timedelta(days=1)
    return None


def latest_session_due(now_et, hhmm_due):
    """Most recent session day D with D at `hhmm_due` ET <= now, or None."""
    d = now_et.date()
    for _ in range(15):
        if market_calendar.is_session(d) and at(d, hhmm_due) <= now_et:
            return d
        d -= _dt.timedelta(days=1)
    return None


def keel_expected(session_day):
    """KEEL's builder drops a final session with fewer than a full day's bars, so after a
    half day the newest state is trained through the session BEFORE it."""
    if market_calendar.session_close_et(session_day) != "16:00":
        return prev_session(session_day) or session_day
    return session_day


def qqq_1d_day(snap):
    """Trading date of QQQ_1d.csv's newest bar, or None."""
    d1 = snap.get("qqq_1d_last")
    return daily_bar_date(d1) if d1 else None


def qqq_1d_gone(snap, today):
    """QQQ_1d MISSING: ONE PAGER -- None while QQQ_1d.csv has rows, else {"state" ("missing" /
    "empty"), "k5" (the 5m cache's sessions before `today`, None when unreadable), "affects"
    (qqq_1d_missing_affects), "problem" (the plain line), "dev" (the developer words)}."""
    state = snap.get("qqq_1d_state")
    if state not in QQQ_1D_GONE_WORDS:
        return None
    days = snap.get("qqq_5m_days")
    k5 = None if days is None else sum(1 for x in days if x < today)
    # the developer words follow qqq_1d_missing_affects' own conditions (the phone's)
    dip_short = k5 is None or k5 + 1 < DIP_MIN_SESSIONS
    have = None if k5 is None else max(0, k5 - 1)
    if k5 is None:
        dip = (f"DIP #424's daily series is the 5m cache alone, which cannot be read (needs "
               f"{DIP_MIN_SESSIONS} sessions: taken as not ready, no entry and no exit)")
        noise = "NOISE's vol skip ranks on the 5m window alone"
    else:
        dip = (f"DIP #424's daily series has only the 5m cache's {k5} session(s) before today "
               f"(needs {DIP_MIN_SESSIONS}: not ready, no entry and no exit)" if dip_short else
               f"DIP #424's daily series has the 5m cache's {k5} sessions before today, enough "
               f"for DIP on the 5m cache alone")
        noise = (f"NOISE's vol skip is off ({have} sessions in the 5m window, under "
                 f"{VOL_SKIP_FLOOR})" if have < VOL_SKIP_FLOOR else
                 f"NOISE's vol skip ranks on {have} of {VOL_SKIP_SESSIONS} sessions"
                 if have < VOL_SKIP_SESSIONS else
                 f"NOISE's vol skip window is full ({VOL_SKIP_SESSIONS} sessions in the 5m window)")
    noted = [n for n, short in (("DIP not-ready", dip_short),
                                ("NOISE vol-window", have is None or have < VOL_SKIP_SESSIONS))
             if short]
    tail = (f"the engine records its {' and '.join(noted)} note{'s' if len(noted) > 1 else ''} "
            f"instead of pushing {'them' if len(noted) > 1 else 'it'} (this is the page)"
            if noted else "neither leg is short of history without it")
    dev = f"QQQ_1d.csv is {state} -- {dip} and {noise}; {tail}"
    return {"state": state, "k5": k5, "affects": qqq_1d_missing_affects(k5),
            "problem": QQQ_1D_GONE_WORDS[state] + ".", "dev": dev}


def _forget_gate_qqq_1d_missing(snap, mstate):
    """QQQ_1d MISSING: ONE PAGER -- every run that finds QQQ_1d.csv with rows again, at any hour,
    drops qqq_1d_missing from the pre-open gate's po["pushed"]: a loss later the same day is a
    new episode and pages (check_session's qqq_1d_missing opens without "prepushed")."""
    po = (mstate or {}).get("preopen")
    if (isinstance(po, dict) and snap.get("qqq_1d_state") is None
            and QQQ_1D_MISSING_ID in (po.get("pushed") or ())):
        po["pushed"] = [i for i in po["pushed"] if i != QQQ_1D_MISSING_ID]


def in_session(now_et):
    d = now_et.date()
    if not market_calendar.is_session(d):
        return False
    return SESSION_OPEN <= hhmm(now_et) < close_hhmm(d)


def fmt_age(sec):
    if sec is None:
        return "unknown"
    sec = float(sec)
    if sec < 120:
        return f"{sec:.0f}s"
    if sec < 7200:
        return f"{sec / 60:.0f} min"
    return f"{sec / 3600:.1f} h"


# -- snapshot: every input, read once ---------------------------------------------------------
def _shadow_leg_keys(src_path=None):
    """The leg keys of api/cloud_signal.SHADOW_LEGS (no orders, ever), READ FROM THE SOURCE: the
    string keys of the module-level `SHADOW_LEGS = {...}` literal in api/cloud_signal.py (ast,
    ~0.1 s). Never imported -- that pulls in numpy, pandas and the engine, 1.5 s+ on every
    2-minute run of this monitor on the 1-CPU box. None when the file is missing or does not
    parse, or when its last module-level SHADOW_LEGS assignment is not a dict literal of plain
    string keys -- collect() then falls back to each summary's own leg_live flag.
    tests/test_webull_freshness.py pins these keys to the imported dict's."""
    try:
        with open(src_path or CLOUD_SIGNAL_SRC, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        found = None
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign):
                targets, value = [node.target], node.value
            else:
                continue
            if not any(isinstance(t, ast.Name) and t.id == "SHADOW_LEGS" for t in targets):
                continue
            keys = (value.keys if isinstance(value, ast.Dict) else [None])
            found = (frozenset(k.value for k in keys) if keys and all(
                isinstance(k, ast.Constant) and isinstance(k.value, str) for k in keys) else None)
        return found
    except Exception:
        return None


def collect(paths, run_cmd=None):
    snap = {}
    snap["exec_state"], snap["exec_state_err"] = read_json(paths["exec_state"])
    snap["exec_state_mtime"] = mtime(paths["exec_state"])
    snap["serving_epoch"] = serving_lock_epoch(paths["serving_lock"])
    snap["standby_mtime"] = mtime(paths["serving_standby"])
    copy_dir = paths.get("live_copy_dir")
    if copy_dir and os.path.exists(os.path.join(copy_dir, "config.json")):
        st, _err = read_json(os.path.join(copy_dir, "state.json"))
        orders, orders_err = read_json(os.path.join(copy_dir, "orders_state.LIVE.json"))
        orders_there = os.path.exists(os.path.join(copy_dir, "orders_state.LIVE.json"))
        armed = os.path.exists(os.path.join(copy_dir, "ARM_LIVE"))
        snap["live_copy"] = {
            "epoch": serving_lock_epoch(os.path.join(copy_dir, "SERVING.lock")),
            "armed": armed,
            # real money: switched on, OR switched off with a real share or order still there
            "real": armed or bool(copy_orders(orders, orders_there)),
            "held": copy_held(st, orders, orders_there)}
        # the login check judges the program that can send real orders
        copy_live = read_live_config(os.path.join(copy_dir, "orders_config.json"),
                                     os.path.join(copy_dir, "ARM_LIVE"))
    else:
        copy_live = None
    if paths.get("exec_tick_crash"):
        crash, _err = read_json(paths["exec_tick_crash"])
        snap["tick_crash"] = crash if isinstance(crash, dict) else None
        snap["tick_crash_mtime"] = mtime(paths["exec_tick_crash"])
    exec_cfg, _ = read_json(paths["exec_config"])
    kill_file = (exec_cfg or {}).get("kill_file") if isinstance(exec_cfg, dict) else None
    snap["hold_legs"] = list(hold_legs(exec_cfg))
    snap["kill_files"] = [p for p in (kill_file or paths["exec_kill"], paths["orders_kill"])
                          if p and os.path.exists(p)]
    # the EXECUTOR's own KILL file only (not the order adapter's): while it is present the
    # executor skips its flat_by flatten, so its post-close Webull flat check never runs
    snap["exec_kill_files"] = [p for p in (kill_file or paths["exec_kill"],)
                               if p and os.path.exists(p)]
    snap["broker_mode"] = read_mode(paths["orders_config"])
    # LIVE TOKEN GATE (B7): mode / arm / live_legs / caps / account pin, as plain JSON
    snap["live"] = read_live_config(
        paths["orders_config"], paths.get("orders_arm"),
        token_name=os.path.basename(os.path.dirname(paths["token_files"][0])))
    if copy_live and copy_live["armed"]:
        copy_live["token_name"] = snap["live"]["token_name"]
        snap["live"] = copy_live
    snap["cs_state"], snap["cs_state_err"] = read_json(paths["cs_state"])
    snap["cs_hb"], snap["cs_hb_err"] = read_json(paths["cs_heartbeat"])
    snap["shadow_hb"], snap["shadow_hb_err"] = read_json(paths["shadow_heartbeat"])
    snap["qqq_5m_last"] = last_bar_epoch(paths["qqq_5m"])
    snap["qqq_1d_last"] = last_bar_epoch(paths["qqq_1d"])
    # QQQ_1d MISSING: ONE PAGER -- "missing" / "empty" / None, and only then the 5m cache's
    # sessions (the qqq_1d wording says what DIP and NOISE do without the daily file)
    snap["qqq_1d_state"] = qqq_1d_file_state(paths["qqq_1d"])
    # QQQ_1d STALE: TRUE IMPACT -- while the file has rows, the 5m cache's sessions after its
    # newest bar (a tail read: what DIP and NOISE use for the sessions it lacks) and its first
    # session; the full session list only when the two share under DAILY_MIN_OVERLAP sessions,
    # or when the daily file lacks a 5m session before the 5m cache's newest one (it is behind)
    # and the calendar says the 5m cache may hold VOL_SKIP_SESSIONS sessions before that newest
    # one: qqq_1d_stale's one quiet verdict is judged on the sessions really in the file, never
    # on the calendar's count (a torn first row or a hole overcounts it). A current daily file
    # never pays the full read, however deep the cache.
    d1_day = qqq_1d_day(snap)
    full = False
    if snap["qqq_1d_state"] is None and d1_day is not None:
        snap["qqq_5m_spans"] = spans = five_min_day_spans(paths, d1_day)
        snap["qqq_5m_first"] = first = five_min_first_day(paths)
        full = first is None or first > d1_day or len(
            market_calendar.sessions_between(first, d1_day)) < DAILY_MIN_OVERLAP
        if not full and spans and len(spans) >= 2:
            full = len(market_calendar.sessions_between(first, max(spans))) > VOL_SKIP_SESSIONS
    snap["qqq_5m_days"] = five_min_session_days(paths) if snap["qqq_1d_state"] or full else None
    snap["nq_last"] = last_bar_epoch(paths["nq_master"])
    keel, keel_shadow = {}, []
    shadow_keys = ()            # api/cloud_signal.SHADOW_LEGS' keys, read on first need
    for p in sorted(glob.glob(os.path.join(paths["keel_dir"], "*_summary.json"))):
        data, err = read_json(p)
        name = os.path.basename(p)[:-len("_summary.json")]
        # the same rule as api/cloud_signal's staleness check: data_through, else
        # ml_keel's own last_nq_session (an older summary); neither = cloud_signal skips
        # the stale check and keeps using the model
        keel[name] = ((data.get("data_through") or data.get("last_nq_session"))
                      if isinstance(data, dict) else None)
        # leg_live: tools/keel_live_state writes false on a SHADOW leg's summary (no orders);
        # a live leg's carries no such key. A summary that does not say so (unreadable, half
        # written, or older than the flag) is still a shadow's when its leg key is in
        # api/cloud_signal.SHADOW_LEGS -- else a stale DIP_424K / NOISE_422_KEEL model would
        # page HIGH and miss the pre-open gate. Those keys unreadable: the flag alone, as before.
        shadow = isinstance(data, dict) and data.get("leg_live") is False
        if not shadow:
            if shadow_keys == ():
                shadow_keys = _shadow_leg_keys()
            shadow = bool(shadow_keys) and name.rsplit("_v", 1)[0] in shadow_keys
        if shadow:
            keel_shadow.append(name)
    snap["keel"] = keel
    snap["keel_shadow"] = keel_shadow
    marker, _err = read_json(os.path.join(paths["keel_dir"], NQ_MARKER))
    snap["nq_marker"] = marker if isinstance(marker, dict) else None
    live_check, _err = read_json(os.path.join(paths["keel_dir"], KEEL_LIVE_CHECK_FILE))
    snap["keel_live_check"] = live_check if isinstance(live_check, dict) else None
    snap["keel_diffs"] = read_keel_diffs(paths["keel_diffs"]) if paths.get("keel_diffs") else []
    tokens = {}
    for p in paths["token_files"]:
        if os.path.exists(p):
            tokens[os.path.basename(os.path.dirname(p))] = read_token_meta(p)
    snap["tokens"] = tokens
    snap["failed_units"], snap["failed_units_err"] = failed_units(run_cmd)
    try:
        du = shutil.disk_usage(paths["home"])
        snap["disk_pct"] = 100.0 * du.used / du.total if du.total else None
    except OSError:
        snap["disk_pct"] = None
    big = []
    try:
        for e in os.scandir(paths["logs_dir"]):
            if e.is_file() and e.name.endswith(".log") and e.stat().st_size > LOG_MAX_BYTES:
                big.append((e.name, e.stat().st_size))
    except OSError:
        pass
    snap["big_logs"] = big
    # FILL RECONCILE (B1-A): the book's trades and the broker's order rows (None = no file)
    snap["fill_trades"] = read_csv_rows(paths.get("exec_trades"))
    snap["fill_orders"] = read_csv_rows(paths.get("broker_orders"))
    return snap


def read_csv_rows(path, max_bytes=8 * 1024 * 1024):
    """[row dict] of a CSV (csv.DictReader), None when the file is missing or unreadable, or
    over `max_bytes` (the executor trims both files; a runaway one is not parsed every pass)."""
    if not path:
        return None
    try:
        if os.path.getsize(path) > max_bytes:
            return None
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, csv.Error, UnicodeDecodeError):
        return None


# -- derived executor view --------------------------------------------------------------------
def wall_time_age(t, now_et):
    """Seconds since the most recent moment the ET wall clock read `t` (a dateless time), in
    REAL elapsed time. Every reading of `t` today and yesterday -- both folds, so an hour that
    repeats at the fall-back change is tried both ways -- is turned into a UTC epoch, and the
    newest one not after now (60 s of clock skew allowed) wins. Plain wall-clock subtraction
    misreads a publish seconds before a DST change as an hour (spring) or a day (fall) old."""
    now_epoch = now_et.timestamp()
    best = None
    for days_back in (0, 1):
        day = now_et.date() - _dt.timedelta(days=days_back)
        for fold in (0, 1):
            e = _dt.datetime.combine(day, t, tzinfo=ET).replace(fold=fold).timestamp()
            if e <= now_epoch + 60 and (best is None or e > best):
                best = e
    return None if best is None else now_epoch - best


def exec_view(snap, now_et, mstate):
    """Publish age, tick-loop age, flatness and the cadence the executor advertised. `flat`: no
    open lot and nothing pending; `flat_except_held`: the same, except open lots the executor
    holds overnight (`held`, see HOLD OVERNIGHT) -- None for both while state.json is unreadable."""
    now_epoch = now_et.timestamp()
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else None
    v = {"readable": st is not None, "publish_age": None, "loop_age": None, "flat": None,
         "flat_except_held": None, "held": [], "renew": 600.0, "last_ok": None}
    if st is None:
        return v
    try:
        v["renew"] = float(st.get("_lease_renew_every_sec") or 600.0)
    except (TypeError, ValueError):
        pass
    s = st.get("last_publish_ok_et")
    v["last_ok"] = s
    if s:
        # last_publish_ok_et is a bare HH:MM:SS (no date, api/qqq_exec.py
        # _record_publish_result). Read as the most recent such ET time, then floor the age
        # by how long THIS monitor has seen the same value unchanged -- so a wedge longer
        # than a day still reads as long as it really is.
        seen = mstate.setdefault("publish_seen", {})
        if seen.get("value") != s:
            seen.clear()
            seen.update({"value": s, "first_seen_epoch": now_epoch})
        try:
            t = _dt.datetime.strptime(str(s), "%H:%M:%S").time()
            age = wall_time_age(t, now_et)
        except ValueError:
            age = None
        floor = now_epoch - float(seen.get("first_seen_epoch", now_epoch))
        v["publish_age"] = max(age if age is not None else 0.0, floor)
    last_tick = max([x for x in (snap.get("serving_epoch"), snap.get("exec_state_mtime"))
                     if x is not None] or [0.0])
    v["loop_age"] = (now_epoch - last_tick) if last_tick else None
    v["flat"] = (not st.get("legs")) and (not st.get("_broker_resend")) \
        and (not st.get("_broker_fill_capture"))
    held = held_lots(snap)
    v["held"] = held
    legs = st.get("legs")
    keys = set(x["leg"] for x in held)
    only_held = (not legs) or (isinstance(legs, dict) and all(str(k) in keys for k in legs))
    v["flat_except_held"] = bool(only_held and (not st.get("_broker_resend"))
                                 and (not st.get("_broker_fill_capture")))
    return v


def _verdict(key, group, ok, severity, title, detail="", min_runs=1, hold_sec=WINDOW_HOLD_SEC,
             plain=None, quiet=False, prepushed=False):
    """ok: True pass, False fail, None unknown this run (no change either way). `title` and
    `detail` are the developer text (status.json, the log, the PC relay); `plain` (a _plain()
    dict) is the phone wording -- see PHONE TEXT. quiet: another sender already pages this
    exact problem -- the episode is tracked (status, board) but neither its start nor its end
    is pushed (decided when the episode opens). prepushed: this monitor's own pre-open gate
    already pushed this problem today -- the episode opens without a push, and its end pushes
    the one "OK" as any episode's would (decided when it opens; the qqq_1d_missing check)."""
    v = {"key": key, "group": group, "ok": None if ok is None else bool(ok),
         "severity": severity, "title": title,
         "detail": detail, "min_runs": min_runs, "hold_sec": hold_sec}
    if plain is not None:
        v["plain"] = plain
    if quiet:
        v["quiet"] = True
    if prepushed:
        v["prepushed"] = True
    return v


def _exec_pushed_database(st, now_epoch, publish_age):
    """True when the executor's own "cloud database unreachable" note (state.json
    _phone_dedupe.database, api/qqq_exec._maybe_rebuild_firestore) went out DURING this
    outage -- after its last good publish. ONE OWNER (WEBULL PUSH PLAN 10-07, "Book stopped
    publishing"): the executor owns the database outage; exec_publish / exec_suppress then
    track the episode without a second push. A note from an earlier outage (pushed before
    the last good publish) or no note at all: False, and this monitor pushes as before."""
    try:
        rec = ((st or {}).get("_phone_dedupe") or {}).get("database") or {}
        at = float(rec.get("at") or 0)
        if not at or not rec.get("set") or publish_age is None:
            return False
        return at >= now_epoch - float(publish_age)
    except Exception:
        return False


# -- the checks -------------------------------------------------------------------------------
def check_exec(snap, now_et, mstate, ev):
    out = []
    if not ev["readable"]:
        out.append(_verdict("exec_state", "exec", False, HIGH,
                            "cannot read the executor's state.json",
                            f"qqq_exec/state.json is {snap.get('exec_state_err')}", min_runs=2,
                            plain=_plain("The QQQ order program's state file cannot be read.",
                                         affects="the QQQ book may not be trading")))
        # the other executor checks cannot be judged this run: unknown, not recovered
        out += [_verdict(k, "exec", None, HIGH, k)
                for k in ("exec_publish", "exec_suppress", "exec_loop")]
        return out
    out.append(_verdict("exec_state", "exec", True, HIGH, "executor state.json readable"))
    armed = snap.get("broker_mode") in ("PAPER", "LIVE")
    sev_live = URGENT if (armed and in_session(now_et)) else HIGH
    limit = max(PUBLISH_STALE_FLOOR_SEC, PUBLISH_STALE_MARGIN * ev["renew"])
    age = ev["publish_age"]
    stale = age is None or age > limit
    standby = " A standby marker is present (another host holds the lease)." \
        if snap.get("standby_mtime") else ""
    now_epoch = now_et.timestamp()
    last_seen = ("at " + ntfy_push.hhmm(now_epoch - age, now=now_epoch)) if age is not None else None
    exec_paged_db = _exec_pushed_database(snap.get("exec_state"), now_epoch, age)
    out.append(_verdict(
        "exec_publish", "exec", not stale, sev_live,
        "executor Firestore publish DOWN",
        f"last good publish {ev['last_ok'] or 'never'} ET ({fmt_age(age)} ago, limit "
        f"{fmt_age(limit)}). The board is frozen and, while armed, every broker send is "
        f"blocked (fail-CLOSED).{standby}",
        plain=_plain(("The QQQ order program stopped reporting %s - the board is frozen." % last_seen)
                     if last_seen else "The QQQ order program has not reported since it started.",
                     affects=NO_ORDERS if armed else None),
        quiet=exec_paged_db))
    # "suppressing broker sends" -- the lease read failed and a real order was blocked
    log_state = mstate.setdefault("exec_log", {})
    hits, new_off = snap.get("_suppress_hits", 0), snap.get("_suppress_offset")
    if new_off is not None:
        log_state["offset"] = new_off
    now_epoch = now_et.timestamp()
    times = [t for t in log_state.get("hits", []) if now_epoch - t <= SUPPRESS_WINDOW_SEC]
    times.extend([now_epoch] * int(hits))
    log_state["hits"] = times[-200:]
    st = snap["exec_state"]
    cleared = hits == 0 and st.get("_broker_lease_ok") is True
    bad = len(times) >= SUPPRESS_MIN_HITS and not cleared
    out.append(_verdict(
        "exec_suppress", "exec", not bad, sev_live,
        "executor is BLOCKING broker sends",
        f"{len(times)} 'suppressing broker sends' line(s) in qqq_exec.log in the last "
        f"{SUPPRESS_WINDOW_SEC / 60:.0f} min -- the lease read is failing, so no real order "
        f"can go out (reason: {st.get('_broker_lease_reason') or 'n/a'}).",
        plain=_plain("The QQQ order program is blocking its own orders - its safety check "
                     "against a second copy is failing.", affects=NO_ORDERS),
        quiet=exec_paged_db))
    loop_age = ev["loop_age"]
    silent = loop_age is None or loop_age > EXEC_LOOP_SILENT_SEC
    # 10-08 review (plan "Tick loop crashing vs stuck"): while the executor's own crash note is
    # out and its tick_crash.json marker is FRESH (tick_crash_open), the loop is crashing, not
    # stuck -- the executor owns it; exec_loop is tracked (JSON, status) without a push. A
    # stale marker (the crash turned into a hang, or the process died) never silences it.
    out.append(_verdict(
        "exec_loop", "exec", not silent, HIGH, "executor tick loop not running",
        f"no tick for {fmt_age(loop_age)} (SERVING.lock / state.json not rewritten). The "
        f"process is wedged, crash-looping or standing by.{standby}",
        plain=_plain(("The QQQ order program has been stuck for %s." % _plain_age(loop_age))
                     if loop_age is not None else "The QQQ order program is not running.",
                     affects="the QQQ book is not running"),
        quiet=tick_crash_open(snap, now_et, loop_age)))
    return out


def copy_held(state, orders, orders_there):
    """What the real-money copy may hold: open trades, shares and unanswered orders of the order
    gateway, a running 1-share test. An unreadable file counts as held."""
    out = set((state or {}).get("legs") or {}) if isinstance(state, dict) else {"unreadable"}
    if isinstance(state, dict) and (state.get("real_test") or {}).get("phase") in ("opening", "held", "closing"):
        out.add("REALTEST")
    return sorted(out | copy_orders(orders, orders_there))


def copy_orders(orders, orders_there):
    """Real shares and unanswered real orders alone. A rehearsal trade is in none of these."""
    if not isinstance(orders, dict):
        return {"unreadable"} if orders_there else set()
    out = {k for k, p in (orders.get("broker_sent_positions") or {}).items() if (p or {}).get("qty")}
    return out | {str(p.get("leg")) for p in (orders.get("order_parts") or {}).values()
                  if isinstance(p, dict) and not p.get("resting") and not p.get("final_status")
                  and (p.get("pending") or p.get("booked"))}


def check_live_copy(snap, now_et):
    """The real-money copy, once installed: running in the session, and what it holds if not."""
    c = snap.get("live_copy")
    if not c:
        return None
    if not in_session(now_et):
        return [_verdict("live_copy_loop", "live_copy", None, HIGH, "real-money copy")]
    age = None if c.get("epoch") is None else max(0.0, now_et.timestamp() - c["epoch"])
    dead = age is None or age > COPY_SILENT_SEC
    real = bool(c.get("real", c.get("armed")))
    held = c.get("held")
    affects = ("a REAL share may be open with no stop, close it in the Webull app" if real and held
               else "the real-money book is not running" if real else None)
    return [_verdict("live_copy_loop", "live_copy", not dead, URGENT if real and held else HIGH,
                     "the real-money copy is not running",
                     f"no tick for {fmt_age(age)}; armed {real}, open legs {held or 'none'}",
                     plain=_plain("The real-money QQQ program has stopped.", affects=affects))]


def check_systemd(snap):
    units = snap.get("failed_units")
    if units is None:
        return None
    return [_verdict(f"failed_unit:{u}", "systemd", False, HIGH, f"box unit FAILED: {u}",
                     f"systemctl --failed lists {u} (journalctl -u {u} for why)",
                     plain=_unit_plain(u))
            for u in units]


def _unit_plain(unit):
    word, trades = UNIT_WORDS.get(unit, (None, False))
    if word is None:
        name = unit[:-len(".service")] if unit.endswith(".service") else unit
        return _plain("The cloud box service %s failed." % name, area=BOX)
    return _plain("%s failed on the cloud box." % word,
                  affects=("the QQQ book is not running" if trades else None),
                  area=BOOK if trades else BOX)


def check_disk(snap):
    out = []
    pct = snap.get("disk_pct")
    if pct is not None:
        out.append(_verdict("disk", "disk", pct < DISK_PCT_MAX, HIGH, "box disk filling up",
                            f"{pct:.0f}% used (limit {DISK_PCT_MAX:.0f}%)",
                            plain=_plain("The cloud box disk is %.0f%% full." % pct, area=BOX)))
    big = snap.get("big_logs") or []
    out.append(_verdict("log_size", "disk", not big, MEDIUM, "a box log is over 100 MB",
                        ", ".join(f"{n} {s / 1048576:.0f} MB" for n, s in big)
                        + " -- a logger is flooding or logrotate is not running",
                        plain=_plain("A log file on the cloud box is over 100 MB.", area=BOX)))
    return out


def _keel_behind(through, want):
    """Trading sessions between a KEEL summary's data_through and the session it should be
    trained through (0 = current); None when data_through is missing or unreadable."""
    try:
        if not through:
            return None
        start = _dt.date.fromisoformat(str(through)[:10])
        return max(0, len(market_calendar.sessions_between(start, want)) - 1)
    except Exception:
        return None


def _keel_leg_word(name):
    """'NOISE_382_v12' -> 'NOISE', 'DIP_424K_v12' -> 'DIP #424'."""
    parts = str(name or "NOISE").split("_")
    head = parts[0]
    if head == "DIP":
        run = ""
        for ch in (parts[1] if len(parts) > 1 else ""):
            if not ch.isdigit():
                break
            run += ch
        return f"DIP #{run}" if run else "DIP"
    return {"ENGUQ": "ENGU-Q"}.get(head, head)


def _keel_split(snap):
    """(every KEEL summary {name: data_through}, the LIVE legs' ones, the shadow names) --
    a shadow leg's summary says leg_live false, or its leg key is in
    api/cloud_signal.SHADOW_LEGS (see collect)."""
    keel = snap.get("keel") or {}
    shadow = set(snap.get("keel_shadow") or ())
    return keel, {k: v for k, v in keel.items() if k not in shadow}, shadow


def _keel_none_detail(keel):
    return ("cloud_signal/keel has no *_summary.json" if not keel else
            "cloud_signal/keel has no live leg's *_summary.json (only shadow legs': "
            + ", ".join(sorted(keel)) + ")")


def _keel_cause(problem, rebuild_failed):
    """A live leg's keel:<leg> problem line; while KEEL_UNIT is failed it names that cause:
    "The KEEL sizing model was not rebuilt after the close - the rebuild job failed on the box."
    """
    if not rebuild_failed:
        return problem
    return "%s - %s." % (problem.rstrip("."), KEEL_REBUILD_FAILED)


def check_evening(snap, now_et, mstate=None):
    """NQ master freshness against the latest session whose 18:00 ET has passed (WEBULL PUSH
    PLAN 10-07: before the 18:30 ET rebuild), KEEL freshness against the latest session whose
    19:00 ET has passed. See the module docstring (nq_master, keel:<leg>,
    keel_fallback:<leg>) for who pushes what."""
    nq_due = latest_session_due(now_et, NQ_CHECK_FROM)
    due = latest_session_due(now_et, EVENING_CHECK_FROM)
    if due is None and nq_due is None:
        return None
    alerts = (mstate or {}).get("alerts") or {}
    out = []
    nq_bad = False
    keel, live_keel, shadow = _keel_split(snap)
    # STALE KEEL NEVER SIZES (MANAGER #125): with KEEL_FALLBACK_SESSIONS 1 one missed rebuild
    # is a fallback -- keel:<leg> carries it (ONE push), keel_fallback:<leg> never opens
    one_night = KEEL_FALLBACK_SESSIONS <= 1
    if nq_due is not None:
        nq = snap.get("nq_last")
        nq_day = epoch_to_et_date(nq) if nq else None
        marker = snap.get("nq_marker") or {}
        # board 205: the box master is filled by the PC push OR by the box's own nq_box_topup
        # ("master already holds the full <date> session"); this reads the box master itself,
        # so it pages only when the master lacks the closed session (or keel_live_state found
        # that session incomplete in it) -- never because the PC push did not run.
        cut_short = marker.get("incomplete_day") == nq_due.isoformat()
        nq_bad = nq_day is None or nq_day < nq_due or cut_short
        # board 418: stale NQ pages with the PC off too, but only once the box had its own turn:
        # nq_box_topup runs with the 18:30 ET rebuild (judged from 19:00), and it leaves a half
        # day to the PC push by design. Until then the verdict is "cannot tell yet" (ok None):
        # an episode opened quiet would stay quiet for good (apply_verdicts), so none is opened.
        # A PC that comes back during the wait gets its "PC is back" note, not a page: the wait
        # for that day (nq_wait_day) runs on to its end.
        pc_off = bool(snap.get("pc_off")) or (mstate or {}).get("nq_wait_day") == nq_due.isoformat()
        wait_box = bool(nq_bad and pc_off and (
            now_et < at(nq_due, EVENING_CHECK_FROM)
            or market_calendar.session_close_et(nq_due) != "16:00"))
        if wait_box and mstate is not None:
            mstate["nq_wait_day"] = nq_due.isoformat()
        deadline = ntfy_push.hhmm(at(nq_due, KEEL_REBUILD_AT).timestamp(),
                                  now=now_et.timestamp())
        if now_et < at(nq_due, KEEL_REBUILD_AT):
            act = f"run the NQ upload on the PC before {deadline}"
        else:
            act = "run the NQ upload on the PC"
        nq_v = _verdict(
            "nq_master", "evening", None if wait_box else not nq_bad, HIGH, "NQ master on the box is behind",
            (f"last bar {nq_day or 'missing'}, expected {nq_due}"
             + (f" -- keel_live_state found {nq_due} INCOMPLETE in the file" if cut_short else "")
             + " -- the PC's 17:20 ET push did not land a current file, so the 18:30 ET KEEL "
               "build trains on old data."),
            plain=dict(_plain(("NQ data on the box is cut short for %s" % nq_due.strftime("%a"))
                              if cut_short and nq_day is not None and nq_day >= nq_due else
                              "NQ data for %s never reached the box" % nq_due.strftime("%a"),
                              action=act,
                              # the ONE push of the stale episode it causes (the KEEL legs fold
                              # into it): a model one missed rebuild old is not used (MANAGER #125)
                              affects=("NOISE uses fixed sizes until the data lands")
                              if one_night and live_keel else None,
                              priority="high" if one_night and live_keel else "default"),
                       simple=True))
        if wait_box and snap.get("pc_off"):   # board 205: named in the ONE quiet PC note meanwhile
            nq_v["pc_skip"] = {"job": "NQ upload",
                               "affects": ("NOISE uses fixed sizes until the data lands"
                                           if one_night and live_keel else None),
                               "back_action": "run the NQ upload on the PC"}
        out.append(nq_v)
    if due is None:
        return out
    # a KEEL miss that opens while the NQ data is missing is the SAME missed night: tracked,
    # folded into the nq_master note (quiet), never a second push
    fold = nq_bad or bool((alerts.get("nq_master") or {}).get("open"))
    # the rebuild JOB failed: a live leg's note names that cause (fold_keel_rebuild_unit)
    rebuild_failed = KEEL_UNIT in (snap.get("failed_units") or ())
    want = keel_expected(due)
    if not live_keel:
        out.append(_verdict("keel:none", "evening", False, HIGH, "no KEEL summary on the box",
                            _keel_none_detail(keel),
                            plain=_plain("The KEEL sizing model is missing on the cloud box.",
                                         affects="the QQQ book sizes NOISE trades without its model")))
    for leg, through in sorted(keel.items()):
        ok = bool(through) and str(through) >= want.isoformat()
        behind = _keel_behind(through, want)
        w = _keel_leg_word(leg)
        # an unreadable age (behind None) is NOT a fallback: api/cloud_signal keeps using
        # a model whose summary carries no session date (keel:<leg> names it, at default)
        old_enough = behind is not None and behind >= KEEL_FALLBACK_SESSIONS
        if leg in shadow:
            out += _shadow_keel_verdicts(leg, through, want, behind, ok, old_enough, w,
                                         one_night=one_night)
            continue
        age = f" ({behind} session(s) behind)" if behind is not None else ""
        if one_night and old_enough:
            # ONE PUSH PER STALE EPISODE (MANAGER #125): the fallback, at HIGH, on keel:<leg>
            out.append(_verdict(
                f"keel:{leg}", "evening", ok, HIGH,
                f"KEEL STALE ({leg}): sizing falls back to the fixed tilts",
                f"trained through {through or 'unknown'}, expected {want}{age} -- past "
                f"api/cloud_signal's KEEL_MAX_STALE_SESSIONS from the next session on: the live "
                f"leg sizes on v12's fixed tilts only (no model) until it is rebuilt.",
                plain=_plain(_keel_cause(KEEL_NOT_REBUILT + "." if behind == 1 else
                                         "%s (it is %d sessions old)." % (KEEL_NOT_REBUILT,
                                                                          behind),
                                         rebuild_failed),
                             affects=keel_fixed_tilts_affects(w), priority="high"),
                quiet=fold and not ok))
        else:
            out.append(_verdict(
                f"keel:{leg}", "evening", ok, HIGH, f"KEEL STALE ({leg}), still sizing",
                f"trained through {through or 'unknown'}, expected {want}{age}"
                + ". The live leg keeps sizing on the stale model until it is rebuilt.",
                plain=_plain(_keel_cause(("%s (it is %d session%s old)." % (
                    KEEL_NOT_REBUILT, behind, "" if behind == 1 else "s")) if behind else
                    KEEL_NOT_REBUILT + ".", rebuild_failed), priority="default"),
                quiet=fold and not ok))
        if one_night:
            out.append(_keel_fallback_folded(leg, ok, old_enough))
            continue
        out.append(_verdict(
            f"keel_fallback:{leg}", "evening", ok or not old_enough, HIGH,
            f"KEEL TOO OLD ({leg}): sizing falls back to the fixed tilts",
            f"trained through {through or 'unknown'}, expected {want} -- past "
            f"api/cloud_signal's KEEL_MAX_STALE_SESSIONS from the next session on: the live "
            f"leg sizes on v12's fixed tilts only (no model) until it is rebuilt.",
            plain=_plain("The KEEL sizing model is %s sessions old, too old to use from the "
                         "next session." % (behind if behind is not None else "too many"),
                         affects=f"{w} trades on the fixed size tilts only, without its sizing "
                                 f"model",
                         priority="high")))
    return out


def _keel_live_problem(d):
    """The phone line for a failed keel/keel_live_check.json, by its first reason."""
    reasons = list(d.get("reasons") or [])
    lead = reasons[0] if reasons else None
    if lead == "units":
        try:
            x = float((d.get("units") or {}).get("ratio"))
            return ("KEEL's live trades are on a different scale from its NQ trades (%.1fx), so it "
                    "may be learning wrong numbers." % x)
        except (TypeError, ValueError):
            pass
        return ("KEEL's live trades are on a different scale from its NQ trades, so it may be "
                "learning wrong numbers.")
    if lead == "chain":
        kinds = {a.get("kind") for a in (d.get("chain") or {}).get("alerts") or []
                 if isinstance(a, dict)}
        if kinds and kinds <= {"order"}:
            return ("KEEL refused a NOISE NQ trade that started before the last trade it learned "
                    "had ended, so it could not learn it in order.")
        return ("KEEL's live model skipped a NOISE trade: a close before it was missing or "
                "doubled.")
    if lead == "feed":
        f = d.get("feed") or {}
        return ("KEEL stopped learning NOISE's NQ trades: its Yahoo bars end %s but the nightly has "
                "%s." % (str(f.get("bars_through") or "nothing")[:10], f.get("nightly_through") or "?"))
    return "KEEL's live model no longer matches a rebuild from its own trade record."


def check_live(snap, now_et):
    """LIVE TOKEN GATE (B7): live:token, URGENT, judged every run while the box is LIVE-armed
    (None = not checked otherwise): the live token's status must be NORMAL and its expiry
    past LIVE_TOKEN_MUST_LAST_UNTIL ET today. The detail always carries the LIVE facts
    (mode, arm, live_legs, caps, account pin). Read-only; no token value is ever read."""
    live = snap.get("live")
    if not (isinstance(live, dict) and live.get("armed")):
        return None
    facts = live_summary(live)
    fault = live_token_problem(live, snap.get("tokens") or {}, now_et)
    if fault:
        return [_verdict("live:token", "live", False, URGENT,
                         f"LIVE token not good for today: {fault[1]}", facts,
                         plain=_plain(fault[2], action="refresh or approve the LIVE token, else "
                                      + ASK, affects=NO_ORDERS))]
    return [_verdict("live:token", "live", True, URGENT, "LIVE token good for today", facts)]


def check_keel_live(snap):
    """keel_live:<leg> from keel/keel_live_check.json (see the module docstring); None (not
    checked) when there is no file. ok null in the file (its check failed) = no change this run."""
    d = snap.get("keel_live_check")
    if not isinstance(d, dict):
        return None
    leg = str(d.get("leg") or "NOISE_382")
    ok = d.get("ok")
    reasons = ", ".join(d.get("reasons") or []) or "none"
    return [_verdict(
        f"keel_live:{leg}", "keel_live", None if ok is None else bool(ok), MEDIUM,
        f"KEEL live model check failed ({leg}): {reasons}",
        f"exact {((d.get('exact') or {}).get('mismatches'))}; units "
        f"{(d.get('units') or {}).get('details')}; chain "
        f"{len((d.get('chain') or {}).get('alerts') or [])} alert(s); feed "
        f"{(d.get('feed') or {}).get('details')} (checked {d.get('checked_at') or '?'})",
        plain=_plain(_keel_live_problem(d), priority="default"))]


def _keel_fallback_folded(leg, ok, old_enough):
    """keel_fallback:<leg> while KEEL_FALLBACK_SESSIONS is 1: keel:<leg> carries the fallback,
    so this never fails -- it never opens. ok None (no change) while the model is still too old,
    so a record an older monitor left open is neither re-pushed nor closed with a false "OK";
    True once the model is current (or its age unreadable), which closes such a record."""
    return _verdict(f"keel_fallback:{leg}", "evening", True if (ok or not old_enough) else None,
                    HIGH, f"KEEL TOO OLD ({leg}): folded into keel:{leg}",
                    "KEEL_FALLBACK_SESSIONS is 1: the keel:<leg> episode is the fallback.")


def _shadow_keel_verdicts(leg, through, want, behind, ok, old_enough, w, one_night=False):
    """keel:<leg> and keel_fallback:<leg> for a SHADOW leg's summary (MANAGER #108): the same
    tests as a live leg's, but QUIET (status.json and the PC relay, never a push) and MEDIUM --
    a shadow leg sends no order, so its stale model changes only its would-be trades. With
    `one_night` (KEEL_FALLBACK_SESSIONS 1) keel:<leg> says the fallback and keel_fallback:<leg>
    is folded into it, as for a live leg."""
    age = f" ({behind} session(s) behind)" if behind is not None else ""
    if one_night and old_enough:
        return [
            _verdict(f"keel:{leg}", "evening", ok, MEDIUM,
                     f"KEEL STALE ({leg}), shadow leg, no orders",
                     f"trained through {through or 'unknown'}, expected {want}{age}. Shadow leg, "
                     f"no orders: from the next session its would-be trades size on the fixed "
                     f"tilts only until it is rebuilt.",
                     plain=_plain("The %s shadow leg's KEEL model was not rebuilt after the close "
                                  "(shadow leg, no orders: its would-be trades size on the fixed "
                                  "tilts only)." % w, priority="low"),
                     quiet=True),
            _keel_fallback_folded(leg, ok, old_enough)]
    keel_v = _verdict(f"keel:{leg}", "evening", ok, MEDIUM,
                      f"KEEL STALE ({leg}), shadow leg, no orders",
                      f"trained through {through or 'unknown'}, expected {want}{age}. Shadow leg, "
                      f"no orders: its would-be trades keep sizing on the stale model until it is "
                      f"rebuilt.",
                      plain=_plain("The %s shadow leg's KEEL model was not rebuilt after the close "
                                   "(shadow leg, no orders)." % w, priority="low"),
                      quiet=True)
    if one_night:
        return [keel_v, _keel_fallback_folded(leg, ok, old_enough)]
    return [
        keel_v,
        _verdict(f"keel_fallback:{leg}", "evening", ok or not old_enough, MEDIUM,
                 f"KEEL TOO OLD ({leg}): shadow leg, no orders",
                 f"trained through {through or 'unknown'}, expected {want} -- past "
                 f"api/cloud_signal's KEEL_MAX_STALE_SESSIONS: shadow leg, no orders: its "
                 f"would-be trades size on the fixed tilts only until it is rebuilt.",
                 plain=_plain("The %s shadow leg's KEEL model is %s sessions old (shadow leg, no "
                              "orders: its would-be trades size on the fixed tilts only)."
                              % (w, behind if behind is not None else "too many"), priority="low"),
                 quiet=True),
    ]


def _pushes_episode(v, alerts):
    """True when verdict `v` fails this run in an episode that pushed (open, not quiet) or that
    opens pushed this run (its min_runs-th failing run, not quiet). Read before apply_verdicts.
    """
    if v.get("ok") is not False:
        return False
    rec = alerts.get(v["key"]) or {}
    if rec.get("open"):
        return not rec.get("quiet")
    return (not v.get("quiet")
            and int(rec.get("bad_runs", 0)) + 1 >= int(v.get("min_runs", 1)))


def _keel_rebuild_pending(live_keel, now_et):
    """True on a session day from its close to the 19:00 ET KEEL check while a live leg's model
    is not yet trained through that session (keel_expected): that night's rebuild -- the
    NQ-push path or the 18:30 ET timer -- has not produced it yet."""
    today = now_et.date()
    if not live_keel or not market_calendar.is_session(today):
        return False
    if not at(today, close_hhmm(today)) <= now_et < at(today, EVENING_CHECK_FROM):
        return False
    want = keel_expected(today).isoformat()
    return any(not through or str(through) < want for through in live_keel.values())


def fold_keel_rebuild_unit(verdicts, snap, now_et, alerts):
    """ONE PUSH PER STALE EPISODE when the rebuild JOB fails (owner YES 2026-10-12 via MANAGER):
    failed_unit:<KEEL_UNIT> is no second push for a missed KEEL rebuild. Runs on this run's
    verdicts after every check (in place, before apply_verdicts):
      QUIET -- tracked in status.json and relayed to the PC as before, never pushed -- while a
        live leg's keel:<leg> or nq_master fails in an episode that pushed or opens pushed this
        run: that note is the one push (keel:<leg> names the cause, _keel_cause).
      HELD (ok None: not opened yet) while _keel_rebuild_pending -- the unit failed on that
        night's rebuild and the 19:00 ET KEEL check decides: a stale model opens keel:<leg>
        (the one push, naming the cause) and this QUIET in the same run; a current one, this
        unit's note as below.
      Else unchanged: "Cloud box: needs a fix" -- e.g. a failed hand re-run after a good nightly
        build (the model is current). An episode that already pushed stays as it was (a quiet
        flag is read when an episode opens): a keel:<leg> that opens after it still pushes once
        -- it is the one that says trading is affected. Every other unit: unchanged."""
    key = "failed_unit:" + KEEL_UNIT
    unit = next((v for v in verdicts if v["key"] == key and v["ok"] is False), None)
    if unit is None:
        return
    _keel, live_keel, _shadow = _keel_split(snap)
    owners = {"nq_master"} | {"keel:" + leg for leg in live_keel}
    if any(_pushes_episode(v, alerts) for v in verdicts if v["key"] in owners):
        unit["quiet"] = True
        unit["detail"] += (" -- QUIET: the open KEEL stale (or NQ upload) alert is this missed "
                           "rebuild's one push")
    elif _keel_rebuild_pending(live_keel, now_et):
        unit["ok"] = None
        unit["detail"] += (" -- HELD until the 19:00 ET KEEL check: a stale model pushes the "
                           "KEEL alert (naming this cause) instead of a second note")


# the executor refreshes its tick_crash.json marker on every failed tick (every ~5 s): one
# older than this belongs to a process that has since hung or died, not a live crash loop
TICK_CRASH_MARKER_FRESH_SEC = 120.0


def tick_crash_open(snap, now_et, loop_age):
    """True while the executor's tick crash episode is open: its tick_crash.json marker is
    present, was written no earlier than the last good tick (SERVING.lock / state.json), so a
    marker an older process left behind never silences a later stall, and is fresh (at most
    TICK_CRASH_MARKER_FRESH_SEC old), so a crash that turned into a hang -- or a process that
    died mid-crash with nothing after it to remove the marker -- is paged as usual."""
    marker = snap.get("tick_crash")
    if not isinstance(marker, dict):
        return False
    try:
        at = float(marker.get("at_epoch"))
    except (TypeError, ValueError):
        at = snap.get("tick_crash_mtime")
    if at is None:
        return False
    if now_et.timestamp() - float(at) > TICK_CRASH_MARKER_FRESH_SEC:
        return False
    if loop_age is None:
        return True
    last_tick = now_et.timestamp() - float(loop_age)
    return at >= last_tick - 1.0


def check_session(snap, now_et, mstate, ev):
    if not in_session(now_et):
        return None
    out = []
    now_epoch = now_et.timestamp()
    # engine heartbeat (#5)
    hb = snap.get("cs_hb") if isinstance(snap.get("cs_hb"), dict) else {}
    ts = parse_iso(hb.get("ts")) if hb else None
    age = (now_epoch - ts.timestamp()) if ts else None
    bad = age is None or age > ENGINE_HB_STALE_SEC or hb.get("ok") is False
    out.append(_verdict(
        "engine_hb", "session", not bad, HIGH, "signal engine STALLED",
        f"cloud_signal heartbeat {fmt_age(age)} old, ok={hb.get('ok')} "
        f"({hb.get('note') or snap.get('cs_hb_err') or ''}). New entries are blocked while "
        f"it is stale, lot or no lot.", min_runs=2,
        plain=_plain(_engine_problem(age, hb, snap), affects="the QQQ book cannot open new trades")))
    # newest closed 5m bar (#6) and its source (#15)
    cs = snap.get("cs_state") if isinstance(snap.get("cs_state"), dict) else {}
    src = ((cs.get("bar_source") or {}).get("5m") or {}) if cs else {}
    # the engine's own FEED HEALTH fields (api/cloud_signal.py, 2026-10-05), trusted only
    # while its heartbeat is fresh; absent on an older engine -- then nothing changes
    hb_fresh = bool(hb) and age is not None and age <= ENGINE_HB_STALE_SEC
    hb_bar_epoch = hb.get("newest_closed_bar_epoch") if hb_fresh else None
    newest = src.get("newest_epoch") or hb_bar_epoch or snap.get("qqq_5m_last")
    d = now_et.date()
    open_dt = at(d, SESSION_OPEN)
    if now_et >= open_dt + _dt.timedelta(minutes=BAR_CHECK_AFTER_OPEN_MIN):
        bar_age = (now_epoch - (float(newest) + BAR_SEC)) if newest else None
        stale = bar_age is None or bar_age > BAR_CLOSE_STALE_SEC
        engine_says = ""
        engine_paged = False
        if hb_fresh and "stalled" in hb:
            stale = stale or hb.get("stalled") is True
            # an engine that writes these fields pages this same episode itself ("BARS
            # STOPPED", within one step of the same 660 s limit): track it here for the board
            # but do not page it a second time. Not keyed on stalled=true alone: this run can
            # land just before the engine's next step flips it, and would then page as well.
            engine_paged = True
            engine_says = (f" The engine says {hb.get('verdict') or 'n/a'}: "
                           f"{hb.get('bars_missing')} of today's {hb.get('bars_due')} bar(s) "
                           f"missing.")
        out.append(_verdict(
            "bar_age", "session", not stale, HIGH, "5m bars STOPPED arriving",
            f"newest closed 5m bar closed {fmt_age(bar_age)} ago (limit "
            f"{BAR_CLOSE_STALE_SEC:.0f}s); the heartbeat can still say ok while no ENTRY or "
            f"EXIT can be produced.{engine_says}",
            plain=_plain(("The newest QQQ price bar is %s old." % _plain_age(bar_age))
                         if bar_age is not None else "No QQQ price bars are arriving.",
                         affects="the QQQ book cannot enter or exit trades"),
            quiet=engine_paged))
    source = src.get("source")
    # every live timeframe (2026-10-09, for ENGU-Q's 1m while it was meant to be live -- none
    # today): the 5m as before, plus any other timeframe the engine stamped within
    # BAR_SOURCE_FRESH_SEC
    sources = {"5m": source} if source else {}
    for tf_, ent in sorted(((cs.get("bar_source") or {}) if cs else {}).items()):
        if tf_ == "5m" or not isinstance(ent, dict) or not ent.get("source"):
            continue
        checked = parse_iso(ent.get("checked_at"))
        if checked is not None and abs(now_epoch - checked.timestamp()) <= BAR_SOURCE_FRESH_SEC:
            sources[tf_] = ent.get("source")
    yf_tfs = "/".join(t for t, s in sources.items() if s == "yfinance")
    out.append(_verdict(
        "bar_source", "session", (not yf_tfs) if sources else None, HIGH,
        "live bars falling back to yfinance",
        f"the {yf_tfs or '5m'} cache is being filled from yfinance, not Webull (bars 30-90 s "
        "late); check the Webull token / REST in cloud_signal.log.", min_runs=2,
        plain=_plain("QQQ prices are coming from the slower backup source, not Webull.",
                     affects="the QQQ book trades on late prices"),
        # an engine that writes yf_fallback_streak pages this itself (feed on backup prices)
        quiet=hb_fresh and "yf_fallback_streak" in hb))
    # the daily cache (#14): the engine's ~09:35 refresh must have added the previous session
    if hhmm(now_et) >= QQQ_1D_CHECK_FROM:
        want = prev_session(d)
        d1_day = qqq_1d_day(snap)
        gone = qqq_1d_gone(snap, d)
        po = (mstate or {}).get("preopen") or {}
        gate_pushed = po.get("pushed") if po.get("date") == d.isoformat() else None
        # QQQ_1d MISSING: ONE PAGER -- a missing / empty file is its own episode (the gate's
        # id), the one note for it (the engine only records its DIP and NOISE notes); not a
        # second one when the pre-open gate's note already named it. Its own key, so a stale
        # episode already open when the file goes still pages the new cause.
        out.append(_verdict(
            QQQ_1D_MISSING_ID, "session", gone is None, HIGH,
            f"QQQ daily cache {gone['state'].upper()}" if gone else "QQQ daily cache present",
            gone["dev"] + "." if gone else "", min_runs=2,
            plain=_plain(gone["problem"], affects=gone["affects"]) if gone else None,
            prepushed=gone is not None and QQQ_1D_MISSING_ID in (gate_pushed or ())))
        # the stale check cannot tell while the file is gone: no change either way (the file
        # back with rows ends the episode above, and this judges it again). QQQ_1d STALE: TRUE
        # IMPACT -- worded with what the sessions it lacks do to DIP and NOISE (qqq_1d_stale)
        stale = qqq_1d_stale(snap, d) if not gone else None
        out.append(_verdict(
            "qqq_1d", "session",
            None if gone else (d1_day is not None and want is not None and d1_day >= want),
            HIGH, "QQQ daily cache not refreshed",
            f"QQQ_1d newest bar {d1_day or 'missing'}, expected {want} after the engine's "
            f"~09:35 ET refresh -- {stale['dev'] if stale else 'n/a'} (the refresh is tried "
            f"once a day: see cloud_signal.log 'QQQ daily cache refresh').",
            min_runs=2,
            plain=_plain("The QQQ daily price history was not updated this morning.",
                         affects=stale["affects"] if stale else None)))
    # tick gaps (#3)
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else {}
    seen = mstate.setdefault("tick_gap_seen", {})
    day = st.get("_tick_gap_day")
    try:
        gmax = float(st.get("tick_gap_max_s_today") or 0.0)
    except (TypeError, ValueError):
        gmax = 0.0
    rose = (seen.get("day") == day and gmax > float(seen.get("max") or 0.0)
            and gmax > TICK_GAP_SESSION_SEC)
    seen.update({"day": day, "max": gmax})
    loop_age = ev.get("loop_age")
    gap_now = loop_age is not None and loop_age > TICK_GAP_SESSION_SEC
    # WEBULL PUSH PLAN 10-07 ("Tick loop crashing vs stuck"): while the executor's own tick
    # crash episode is open it owns the problem -- tick_gap is tracked (JSON, status) without
    # a second push. 10-08 review: read from its tick_crash.json marker (api/qqq_exec
    # TICK_CRASH_MARKER), never state.json -- a failed tick never saves state.json
    crash_open = tick_crash_open(snap, now_et, loop_age)
    out.append(_verdict(
        "tick_gap", "session", not (gap_now or rose), HIGH, "executor tick loop STALLING",
        f"current gap {fmt_age(loop_age)}, today's max {gmax:.0f}s (limit "
        f"{TICK_GAP_SESSION_SEC:.0f}s) -- entries, exits and the EOD rails run late.",
        plain=_plain("The QQQ order program stalled for %s." % _plain_age(loop_age if gap_now else gmax),
                     affects="the QQQ book's entries and exits run late"),
        quiet=crash_open))
    # shadow legs heartbeat (#25)
    sh = snap.get("shadow_hb") if isinstance(snap.get("shadow_hb"), dict) else {}
    sts = parse_iso(sh.get("ts")) if sh else None
    sage = (now_epoch - sts.timestamp()) if sts else None
    sbad = sage is None or sage > SHADOW_HB_STALE_SEC or sh.get("ok") is False
    out.append(_verdict(
        "shadow_hb", "session", not sbad, MEDIUM, "shadow legs heartbeat stale",
        f"shadow heartbeat {fmt_age(sage)} old, ok={sh.get('ok')} -- the forward log can "
        f"lose rows.", min_runs=2,
        plain=_plain("The QQQ shadow strategies (not traded) stopped reporting - their forward "
                     "record can miss rows.", priority="low")))
    return out


def _vol_window_entries(snap, now_et):
    """{leg: (entry, shadow)} from the engine heartbeats' "vol_window" blocks (api/cloud_signal
    VOL WINDOW GUARD), each heartbeat trusted only while it is fresh (ENGINE_HB_STALE_SEC). An
    entry is a shadow leg's when it came from the shadow heartbeat or says shadow; one that says
    nothing either way is judged by api/cloud_signal.SHADOW_LEGS' keys (_shadow_leg_keys)."""
    out = {}
    shadow_keys = ()
    for hb_key, from_shadow in (("cs_hb", False), ("shadow_hb", True)):
        hb = snap.get(hb_key) if isinstance(snap.get(hb_key), dict) else {}
        ts = parse_iso(hb.get("ts")) if hb else None
        if ts is None or now_et.timestamp() - ts.timestamp() > ENGINE_HB_STALE_SEC:
            continue
        block = hb.get(VOL_WINDOW_KEY)
        for leg, e in (block.items() if isinstance(block, dict) else ()):
            if not isinstance(e, dict):
                continue
            shadow = from_shadow or e.get("shadow") is True
            if not shadow and "shadow" not in e:
                if shadow_keys == ():
                    shadow_keys = _shadow_leg_keys()
                shadow = bool(shadow_keys) and str(leg) in shadow_keys
            out[str(leg)] = (e, shadow)
    return out


def _int_or_none(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def vol_window_affects(word, off=False):
    """The Trading line of a short vol-skip window -- the same words as
    api/cloud_signal.vol_window_affects (a test pins it; not imported: 1.5 s+ on the box)."""
    if off:
        return f"{word} may trade a day the backtest skips (signals still run)"
    return f"{word} may trade, or skip, today unlike the backtest (signals still run)"


def check_vol_window(snap, now_et, mstate):
    """vol_window:<leg> (see the module docstring): None (not checked) outside the session or
    while no fresh heartbeat names a leg and none is open. ok None (no change) for an entry
    from another day, an unreadable one, and an open episode whose leg the heartbeats no
    longer name -- so a restart or a stale heartbeat never reads as "cleared". A live leg's
    wording says "Trading: AFFECTED" like the engine's note; an entry under the skip's own
    floor (`off`: fewer than min_obs sessions) says the check is off, not what it ranks on."""
    if not in_session(now_et):
        return None
    entries = _vol_window_entries(snap, now_et)
    alerts = (mstate or {}).get("alerts") or {}
    held = [k for k in alerts if str(k).startswith("vol_window:")
            and str(k)[len("vol_window:"):] not in entries]
    if not entries and not held:
        return None
    today = now_et.date().isoformat()
    out = []
    for leg, (e, shadow) in sorted(entries.items()):
        need, have = _int_or_none(e.get("need")), _int_or_none(e.get("have"))
        min_obs = _int_or_none(e.get("min_obs"))
        short = e.get("short") if isinstance(e.get("short"), bool) else (
            have < need if need is not None and have is not None else None)
        off = e.get("off") if isinstance(e.get("off"), bool) else bool(
            short and have is not None and min_obs is not None and have < min_obs)
        ok = None if (str(e.get("day")) != today or short is None) else not short
        reason = str(e.get("reason") or "the daily bars could not be used")
        word = leg.split("_")[0] or "NOISE"
        why = (f"({e.get('reason_key')}: {e.get('text') or reason}; 5m window "
               f"{e.get('depth_5m')} + daily bridge {e.get('bridged')} sessions)")
        if off:
            detail = (f"the vol skip is OFF: it has {have} sessions, under its {min_obs}-session "
                      f"floor, and ranks on {need} in the backtest {why} -- signals still run, "
                      f"but {word} trades every session the backtest would skip. ")
            problem = (f"{word}'s vol-skip check is off today: {reason} - it has {have} "
                       f"sessions and needs {min_obs} to work.")
        else:
            detail = (f"the vol skip ranks on {have} sessions, not {need} {why} -- signals still "
                      f"run, but today's trade-or-skip may differ from the backtest's; on full "
                      f"history a ~92-session window flips ~1 session in 28 (38 false / 23 "
                      f"missed skips since 2020). ")
            problem = (f"{word}'s vol-skip check is short today: {reason} - the skip ranks on "
                       f"{have} sessions, not {need}.")
        # QQQ_1d MISSING: ONE PAGER -- the engine only recorded it; qqq_1d_missing pages it
        engine = e.get("pushed") or ("none (recorded only: QQQ_1d.csv is missing or empty, the "
                                     "qqq_1d_missing check pages it)" if e.get("record_only")
                                     else "none")
        detail += f"Engine push: {engine}; computed {e.get('at') or '?'}."
        title = f"{word} vol-skip window short ({leg})" + (", skip off" if off else "")
        if shadow:
            out.append(_verdict(
                f"vol_window:{leg}", "vol_window", ok, MEDIUM, title + ", shadow leg, no orders",
                detail + " Shadow leg, no orders: its would-be trades only.",
                plain=_plain(problem[:-1] + " (shadow leg, no orders).", priority="low"),
                quiet=True))
        else:
            out.append(_verdict(
                f"vol_window:{leg}", "vol_window", ok, MEDIUM, title, detail,
                plain=_plain(problem, affects=vol_window_affects(word, off=off),
                             priority="default"), quiet=True))
    for key in held:
        rec = alerts.get(key) or {}
        out.append(_verdict(key, "vol_window", None, rec.get("severity") or MEDIUM,
                            rec.get("title") or f"vol-skip window short ({key})",
                            "no fresh engine heartbeat names this leg -- no change",
                            quiet=bool(rec.get("quiet", True))))
    return out


def _open_lot_words(snap):
    """', with an open NOISE trade' from the executor's state.json legs ('' when flat) -- the
    ONE signal-stall pusher names what rides unmanaged (WEBULL PUSH PLAN 10-07: the executor
    no longer pushes its own stall note)."""
    st = (snap or {}).get("exec_state") if isinstance((snap or {}).get("exec_state"), dict) else {}
    legs = sorted((st.get("legs") or {}).keys()) if isinstance(st.get("legs"), dict) else []
    if not legs:
        return ""
    ws = []
    for x in legs:                     # DIP #424's lots name their family once
        if leg_word(x) not in ws:
            ws.append(leg_word(x))
    return ", with an open %s trade" % (" and ".join(ws) if len(ws) < 3 else ", ".join(ws))


def _engine_problem(age, hb, snap=None):
    lot = _open_lot_words(snap)
    if age is not None and age <= ENGINE_HB_STALE_SEC and hb.get("ok") is False:
        return "The QQQ signal program reports a problem%s." % lot
    if age is None:
        return "The QQQ signal program is not reporting%s." % lot
    return "The QQQ signal program has not reported for %s%s." % (_plain_age(age), lot)


def eod_check_from(d):
    """(h, m) the EOD checks start on session day `d`: its close + EOD_CHECK_AFTER_CLOSE_MIN --
    16:10 normally (EOD_CHECK_FROM), 13:10 on a recognised half day (EOD audit G7, 2026-10-14:
    the fixed 16:10 came ~3 h late on a half day; the executor's own EOD summary now goes at the
    close + 5 min, api/qqq_exec._eod_summary_from). Never raises: any doubt reads EOD_CHECK_FROM."""
    try:
        h, m = (int(x) for x in str(market_calendar.session_close_et(d) or "16:00").split(":"))
        t = h * 60 + m + EOD_CHECK_AFTER_CLOSE_MIN
        return (t // 60, t % 60)
    except Exception:
        return EOD_CHECK_FROM


def check_eod(snap, now_et):
    d = now_et.date()
    if not market_calendar.is_session(d) or hhmm(now_et) < eod_check_from(d):
        return None
    today = d.isoformat()
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else {}
    out = []
    # HOLD OVERNIGHT: the lots the book keeps past the close on purpose -- named in every
    # wording below, never "check Webull is flat / sell by hand" for them
    lots = held_lots(snap)
    keep = held_text(lots)
    lw = held_lot_word(lots)
    hand = (f"CHECK BY HAND THAT WEBULL HOLDS ONLY THE HELD-OVERNIGHT {lw.upper()} ({keep})"
            if lots else "CHECK WEBULL IS FLAT BY HAND")
    done = st.get("eod_summary_done_date") == today
    out.append(_verdict(
        "eod_summary", "eod", done, URGENT, "EOD did not run",
        f"eod_summary_done_date is {st.get('eod_summary_done_date')}, not {today} -- the "
        f"executor was down or stalled at the close: {hand}.",
        plain=_plain("The QQQ book's end-of-day close did not run.", action=flat_do(lots),
                     affects=MAY_HOLD)))
    flat = st.get("_webull_flat_after_eod") or {}
    flat_ok = flat.get("date") == today and flat.get("flat") is True
    sev = URGENT
    # A KILL file left over from an earlier day: the executor skips its flat_by flatten while
    # it is present (so flat_by_done_date is never today) and kill_flatten_date is stamped only
    # on the day the KILL first fired -- the post-close flat check cannot run, every day the
    # file stays. Still reported (nobody has read Webull's position), but HIGH and saying why,
    # not an URGENT "not flat" page each afternoon for a book the owner halted on purpose.
    kills = snap.get("exec_kill_files")
    if kills is None:
        kills = snap.get("kill_files") or []
    affects = MAY_HOLD
    if flat.get("date") != today and kills:
        sev = HIGH
        why = (f"the book is HALTED by a KILL file "
               f"({', '.join(os.path.basename(p) for p in kills)}), so the executor's "
               f"post-close Webull flat check cannot run (last {flat.get('date')})")
        problem = "The QQQ book is halted, so its after-close Webull position check cannot run."
        affects = "the QQQ book is halted and nobody has confirmed Webull is flat"
    elif flat.get("date") != today:
        why = f"the post-close Webull flat check did not run today (last {flat.get('date')})"
        problem = "The after-close Webull position check did not run today."
    elif flat.get("flat") is False and lots and webull_short_of_held(flat, lots):
        # Webull LOST some of the held shares: nothing to sell -- the opposite of "not only"
        why = (f"Webull holds {flat.get('shares')} QQQ after the close, fewer than the "
               f"held-overnight {lw} ({keep})")
        problem = "Webull holds %s QQQ shares after the close, fewer than %s." % (
            flat.get("shares"), held_shares_words(lots))
    elif flat.get("flat") is False and lots:
        why = (f"Webull holds {flat.get('shares')} QQQ after the close, not the held-overnight "
               f"{lw} alone ({keep})")
        problem = "Webull holds %s QQQ shares after the close, not only %s." % (
            flat.get("shares"), held_shares_words(lots))
    elif flat.get("flat") is False:
        why = f"Webull still holds {flat.get('shares')} QQQ after the close"
        problem = "Webull still holds %s QQQ shares after the close." % flat.get("shares")
    else:
        why = "the post-close Webull position read could not be verified"
        problem = "The after-close Webull position could not be read."
    # ONE OWNER (WEBULL PUSH PLAN 10-07): a RESULT of the executor's own check (not flat /
    # could not read) was already pushed by the executor -- tracked here, not pushed again.
    # Only when the executor stamped that its note went out ("pushed", 10-08 fourth review):
    # a note whose one send failed is pushed here instead of by nobody
    exec_owns = (flat.get("date") == today and flat.get("flat") is not True
                 and flat.get("pushed") is True)
    short = bool(lots) and flat.get("date") == today and flat.get("flat") is False \
        and webull_short_of_held(flat, lots)
    ah_legs = after_hours_in_progress(st, today, now_et)
    if ah_legs and not flat_ok:
        # AFTER-HOURS EOD FALLBACK (api/qqq_exec.py, review of 1fdde9fb item 2): the executor is
        # still selling today's left-over shares after hours, and its after-close Webull check
        # waits for that -- no verdict either way yet (never "sell by hand" while its limit
        # order works), quiet
        out.append(_verdict(
            "webull_flat", "eod", None, sev, "after-hours sell in progress",
            f"the executor's after-hours sell is still working ({', '.join(ah_legs)}) -- its "
            f"post-close Webull check runs once it is done",
            plain=_plain("The after-hours sell of today's left-over QQQ shares is still working.",
                         action="nothing - leave QQQ alone in the Webull app",
                         affects="the QQQ book is still selling today's left-over shares"),
            quiet=True))
        return _eod_settled_verdicts(snap, today, out)
    out.append(_verdict("webull_flat", "eod", flat_ok, sev, "Webull NOT confirmed flat",
                        why + (f" -- check the Webull app for the held-overnight {lw} ({keep}); "
                               f"the held trade may be missing shares." if short else
                               f" -- check the Webull app holds only the held-overnight {lw} "
                               f"({keep}) and sell anything else by hand." if lots else
                               " -- check the Webull app and sell by hand if needed."),
                        plain=_plain(problem, action=held_short_do(lots) if short else flat_do(lots),
                                     affects=affects),
                        quiet=exec_owns))
    return _eod_settled_verdicts(snap, today, out)


def after_hours_in_progress(st, today, now_et):
    """The legs today's after-hours EOD sell (api/qqq_exec.py state.json after_hours_flatten)
    is still working on -- a record not filled / done / gave_up -- while its window (the
    record's ah_end_e) plus 30 minutes has not passed; [] otherwise (a dead executor never
    keeps this monitor quiet past its window). Never raises."""
    try:
        day = ((st or {}).get("after_hours_flatten") or {}).get(today) or {}
        now_e = now_et.timestamp()
        return sorted(leg for leg, rec in day.items()
                      if isinstance(rec, dict)
                      and rec.get("status") not in ("filled", "done", "gave_up")
                      and now_e < float(rec.get("ah_end_e") or 0) + 1800.0)
    except Exception:
        return []


def _eod_settled_verdicts(snap, today, out):
    """check_eod's last verdict (the engine settled today's close), appended to `out`."""
    cs = snap.get("cs_state") if isinstance(snap.get("cs_state"), dict) else {}
    settled = today in ((cs or {}).get("eod_settled") or {})
    # ONE ALERTER PER PROBLEM (api/ntfy_push): this check is the only pusher of "today's close
    # was not settled". The engine records WHY it gave up (eod_gave_up[today]) without pushing,
    # and the executor turns that into a board event without pushing; an engine that was down
    # through the window leaves no record at all -- this check covers both.
    gave = ((cs or {}).get("eod_gave_up") or {}).get(today)
    why = (gave.get("why") if isinstance(gave, dict) else None) or ""
    if not gave:
        problem = ("The signal program did not settle today's close, so today's exits are "
                   "recorded late.")
        dev_why = "no eod_gave_up record either -- the engine may have been down at the close"
    elif why.startswith("the last bar never arrived"):
        problem = "Today's last QQQ price bar never came, so today's exits are recorded late."
        dev_why = f"the engine gave up: {why}"
    else:
        problem = ("The signal program's end-of-day step failed, so today's exits are "
                   "recorded late.")
        dev_why = f"the engine gave up: {why or 'no reason recorded'}"
    out.append(_verdict(
        "eod_settled", "eod", settled, HIGH, "EOD bars never settled",
        f"cloud_signal eod_settled has no {today} ({dev_why}) -- today's exits post tomorrow "
        f"with an old ref_time.",
        plain=_plain(problem)))
    return out


# -- pre-open gate ----------------------------------------------------------------------------
def preopen_slot(now_et):
    d = now_et.date()
    if not market_calendar.is_session(d):
        return None
    hm = hhmm(now_et)
    if PREOPEN_SLOTS[0] <= hm < PREOPEN_SLOTS[1]:
        return "%02d:%02d" % PREOPEN_SLOTS[0]
    if PREOPEN_SLOTS[1] <= hm < SESSION_OPEN:
        return "%02d:%02d" % PREOPEN_SLOTS[1]
    return None


def preopen_checks(snap, now_et, ev):
    """Every pre-open miss as {"id", "text", "problem", "action", "affects", "priority"}: `text` is
    the developer line (status.json slots, the alert detail, the PC relay); the rest is the phone
    wording (PHONE TEXT). An empty list = ready."""
    d = now_et.date()
    now_epoch = now_et.timestamp()
    prev = prev_session(d)
    misses = []

    def miss(mid, text, problem, action=ASK, affects=MAY_NOT_TRADE, priority=None):
        misses.append({"id": mid, "text": text, "problem": problem, "action": action,
                       "affects": affects,
                       "priority": priority or ("high" if affects else "default")})
    want = keel_expected(prev) if prev else None
    # a SHADOW leg's model never gates the open: it sends no order (MANAGER #108)
    keel, live_keel, _shadow = _keel_split(snap)
    if not live_keel:
        miss("keel", "no KEEL summary on the box" if not keel else
             "no live leg's KEEL summary on the box",
             "The KEEL sizing model is missing on the cloud box.",
             affects="the QQQ book sizes NOISE trades without its model")
    for leg, through in sorted(live_keel.items()):
        if want and (not through or str(through) < want.isoformat()):
            # WEBULL PUSH PLAN 10-07: a model younger than the fallback age still sizes
            # (default); at the fallback age -- one missed rebuild since 2026-10-11, MANAGER
            # #125 -- api/cloud_signal sizes on the fixed tilts only: trading affected (high).
            # An age that cannot be read keeps the model (default).
            behind = _keel_behind(through, want)
            fallback = behind is not None and behind >= KEEL_FALLBACK_SESSIONS
            miss("keel:" + leg, f"KEEL {leg} trained through {through}, expected {want}",
                 "The KEEL sizing model was not rebuilt after the last close.",
                 affects=keel_fixed_tilts_affects(_keel_leg_word(leg)) if fallback else None)
    # QQQ_1d.csv is refreshed by cloud_signal's step(), which only runs in RTH, at most once
    # per calendar day (_maybe_refresh_daily_cache): the previous session's bar first lands
    # at about 09:35 ET. Before the open the most the cache can hold is the session BEFORE
    # the previous one -- anything older is the #14 miss. check_session's qqq_1d verdict
    # then expects the previous session itself from 09:40 ET.
    d1_want = prev_session(prev) if prev else None
    d1_day = qqq_1d_day(snap)
    gone = qqq_1d_gone(snap, d)
    if d1_want and gone is not None:
        # QQQ_1d MISSING: ONE PAGER -- its own miss (and id), worded with what DIP and NOISE do
        # without the file; check_session's qqq_1d does not page it again today (po["pushed"])
        miss(QQQ_1D_MISSING_ID, gone["dev"], gone["problem"], affects=gone["affects"])
    elif d1_want and (d1_day is None or d1_day < d1_want):
        # QQQ_1d STALE: TRUE IMPACT -- what the open decides on if the ~09:35 refresh fails
        # again: the sessions after its newest bar through yesterday (qqq_1d_stale)
        stale = qqq_1d_stale(snap, d) or {"dev": "n/a", "affects": QQQ_1D_STALE_UNKNOWN}
        miss("qqq_1d", f"QQQ_1d newest bar {d1_day or 'missing'}, expected {d1_want} or "
                       f"newer -- {stale['dev']}",
             "The QQQ daily price history is out of date.", affects=stale["affects"])
    limit = max(PREOPEN_LEASE_FLOOR_SEC, PREOPEN_LEASE_MARGIN * ev["renew"])
    if not ev["readable"]:
        miss("exec_state", "executor state.json unreadable",
             "The QQQ order program's state file cannot be read.")
    elif ev["publish_age"] is None or ev["publish_age"] > limit:
        miss("lease", f"lease not fresh: last publish {fmt_age(ev['publish_age'])} ago "
                      f"(limit {fmt_age(limit)})",
             ("The QQQ order program has not reported for %s." % _plain_age(ev["publish_age"]))
             if ev["publish_age"] is not None else "The QQQ order program is not reporting.")
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else {}
    if st.get("trading_day") == d.isoformat() and (st.get("breaker_tripped")
                                                   or st.get("kill_done")):
        miss("halted", "book HALTED today (breaker or kill)",
             "The QQQ book is halted for today (loss limit or kill switch).",
             action="nothing if it was halted on purpose, else " + ASK)
    for p in snap.get("kill_files") or []:
        where = f"{os.path.basename(os.path.dirname(p))}/{os.path.basename(p)}"
        miss("kill:" + where, f"KILL file present: {where}", "The QQQ book's kill switch is on.",
             action="nothing if it was switched on on purpose, else " + ASK)
    hb = snap.get("cs_hb") if isinstance(snap.get("cs_hb"), dict) else {}
    ts = parse_iso(hb.get("ts")) if hb else None
    age = (now_epoch - ts.timestamp()) if ts else None
    if age is None or age > ENGINE_HB_STALE_SEC or hb.get("ok") is False:
        miss("engine", f"signal engine heartbeat {fmt_age(age)} old, ok={hb.get('ok')}",
             _engine_problem(age, hb))
    tokens = snap.get("tokens") or {}
    if not tokens:
        miss("token", "no Webull token file on the box",
             "The Webull login is missing on the cloud box.")
    for name, (expires, status) in sorted(tokens.items()):
        login = "The Webull paper login" if "paper" in name else "The Webull login"
        if status != "NORMAL":
            miss("token_status:" + name,
                 f"Webull token ({name}) status {status or 'unknown'} -- approve it "
                 f"in the Webull app", login + " needs approval.",
                 action="approve the login in the Webull app")
        if expires is None:
            miss("token_expiry:" + name, f"Webull token ({name}) expiry unreadable",
                 login + "'s expiry date cannot be read.", affects=None)
        elif expires - now_epoch < TOKEN_MIN_DAYS * 86400:
            days = (expires - now_epoch) / 86400
            miss("token_expires:" + name,
                 f"Webull token ({name}) expires in {days:.1f} days",
                 (login + " expires in %.0f days." % days) if days >= 1.5 else
                 (login + " expires within a day." if days > 0 else login + " has expired."),
                 affects=None if days > 0 else MAY_NOT_TRADE)
    # LIVE group (B7): only while LIVE-armed -- the live token must last past today's close,
    # the legs allowed live must be named and the LIVE account pinned (api/webull_orders B3/B9)
    live = snap.get("live") if isinstance(snap.get("live"), dict) else {}
    if live.get("armed"):
        facts = live_summary(live)
        fault = live_token_problem(live, tokens, now_et)
        if fault:
            miss(fault[0], f"{fault[1]} [{facts}]", fault[2],
                 action="refresh or approve the LIVE token (webull_sync), else " + ASK,
                 affects=NO_ORDERS, priority="urgent")
        if not live.get("live_legs"):
            miss("live_legs", f"LIVE armed but rails.live_legs is empty: no leg may trade live "
                              f"[{facts}]",
                 "The box is armed for real money but no strategy leg is allowed to trade.",
                 affects=NO_ORDERS, priority="urgent")
        if not live.get("account_pinned"):
            miss("live_account", f"LIVE armed but account.stock_last4 is not set: live sends are "
                                 f"refused (live account not pinned) [{facts}]",
                 "The box is armed for real money but the LIVE account is not pinned.",
                 affects=NO_ORDERS, priority="urgent")
    return misses


def preopen_misses(snap, now_et, ev):
    """The developer lines of preopen_checks() -- what status.json's slots and the alert detail
    carry ([] = ready)."""
    return [m["text"] for m in preopen_checks(snap, now_et, ev)]


def _keel_miss_pushed(mid, alerts):
    """True for a pre-open KEEL miss ("keel" / "keel:<leg>") whose problem an OPEN episode
    already pushed: nq_master (the missed night), keel:<leg> (a quiet one was folded into
    the nq_master note), keel_fallback:<leg>, or keel:none. Any other miss: False."""
    def is_open(key, loud_only=False):
        r = alerts.get(key) or {}
        return bool(r.get("open")) and not (loud_only and r.get("quiet"))
    if mid == "keel":
        return is_open("keel:none", loud_only=True)
    if not mid.startswith("keel:"):
        return False
    leg = mid[len("keel:"):]
    # a QUIET keel:<leg> was folded into the nq_master note: it counts only while that
    # episode is open (the nq_master test above); once the data landed and nq_master closed,
    # a model still not rebuilt has never been named on the phone, so the gate says it
    return (is_open("nq_master", loud_only=True) or is_open("keel:" + leg, loud_only=True)
            or is_open("keel_fallback:" + leg, loud_only=True))


def preopen_step(snap, now_et, mstate, alerts, ev):
    """Runs the gate once per slot. Returns [(title, message, priority)] to push (PHONE TEXT: a
    miss pushes once a day unless a NEW or WORSE miss shows up at the later slot; the first
    passing slot of the day, or the first after a miss, pushes one low "QQQ book: OK").
    mstate["preopen"]["pushed"]: the miss ids a push NAMED today (its lead problem, not a "+N
    more"), until a slot passes or a run finds the daily file back -- read by check_session's
    qqq_1d_missing (QQQ_1d MISSING: ONE PAGER)."""
    slot = preopen_slot(now_et)
    if slot is None:
        return []
    today = now_et.date().isoformat()
    po = mstate.get("preopen") or {}
    if po.get("date") != today:
        po = {"date": today, "slots": {}, "ready_pushed": False}
    mstate["preopen"] = po
    if slot in po["slots"]:
        return []
    checks = preopen_checks(snap, now_et, ev)
    misses = [m["text"] for m in checks]
    po["slots"][slot] = {"at": now_et.strftime("%H:%M"), "misses": misses}
    now_epoch = now_et.timestamp()
    if misses:
        hold = max(0.0, at(now_et.date(), SESSION_OPEN).timestamp() - now_epoch)
        rec = alerts.get("preopen") or {"opened_epoch": now_epoch,
                                         "opened_et": now_et.strftime("%a %m-%d %H:%M ET")}
        rec.update({"key": "preopen", "group": "preopen", "open": True, "severity": URGENT,
                    "title": "QQQ book NOT ready", "detail": "; ".join(misses),
                    "last_bad_epoch": now_epoch, "hold_sec": hold, "quiet_expire": True,
                    "bad_runs": int(rec.get("bad_runs", 0)) + 1})
        alerts["preopen"] = rec
        # a KEEL miss an open episode already pushed (the missed night) stays in the JSON and
        # status only -- no second buzz the next morning (WEBULL PUSH PLAN 10-07)
        loud = [m for m in checks if not _keel_miss_pushed(m["id"], alerts)]
        if len(loud) < len(checks):
            po["keel_already_pushed"] = [m["id"] for m in checks if m not in loud]
        if not loud:
            return []
        # the same misses push once a day (po starts fresh each day); a new or worse one at once
        action, po["push"] = ntfy_push.dedupe(
            {m["id"]: ntfy_push.RANK[m["priority"]] for m in loud}, po.get("push") or {},
            now_epoch, ntfy_push.DAY_S)
        if action != "push":
            return []
        # among equally serious misses, the ones only the owner can fix lead the note
        lead = sorted(loud, key=lambda m: m["id"].split(":")[0] not in OWNER_FIXES)
        descs = [dict(m, area=BOOK, rank=ntfy_push.RANK[m["priority"]]) for m in lead]
        note = compose_note(descs)
        # what this gate has NAMED on the phone today (until a slot passes, or a run finds the
        # daily file back): the miss(es) whose problem the note leads with -- compose_note's
        # own order; a "+N more" names nothing -- so the qqq_1d_missing session check does not
        # page a missing / empty daily file a second time, and still pages it when another
        # miss led the note (QQQ_1d MISSING: ONE PAGER)
        shown = next((d["problem"] for d in sorted(descs, key=lambda d: -int(d["rank"]))
                      if d.get("problem")), None)
        po["pushed"] = sorted(set(po.get("pushed") or ())
                              | {m["id"] for m in loud if m.get("problem") == shown})
        return [(note["title"], note["message"], note["priority"])]
    fixed = alerts.pop("preopen", None)
    po["push"] = {}
    po.pop("pushed", None)
    if fixed is None and po.get("ready_pushed"):
        return []
    po["ready_pushed"] = True
    note = ntfy_push.plain(BOOK, "OK", None, "The QQQ paper book passed its %s pre-open check."
                           % ntfy_push.hhmm(now_epoch, now=now_epoch), "nothing", priority="low")
    return [(note["title"], note["message"], note["priority"])]


# -- episodes ---------------------------------------------------------------------------------
def apply_verdicts(alerts, verdicts, groups_ran, now_epoch, now_label):
    """Fold this run's verdicts into the persistent `alerts` dict (key -> record).
    Returns (opened, recovered, expired) lists of record copies:
      opened     a check failing for its min_runs-th run in a row (the episode starts: push)
      recovered  an open episode whose check passed, or whose group ran without it (a
                 dynamic key such as a failed unit that is no longer failed)
      expired    an open episode whose check stopped being evaluated (its window ended)
                 for longer than its hold_sec -- closed without proof it recovered
    A verdict with ok=None (could not tell this run) leaves its record exactly as it was.
    Pending (not yet open) records reset whenever their check passes or stops running.
    A verdict marked window_alert (the PC's relay of a box alert that closes when its window
    ends, e.g. the pre-open gate at 09:30) is reported as EXPIRED, not recovered, when its
    group runs without it: it went away, nobody saw it pass."""
    seen = set()
    opened, recovered, expired = [], [], []
    for v in verdicts:
        key = v["key"]
        seen.add(key)
        rec = alerts.get(key)
        if v["ok"] is None:
            continue
        if not v["ok"]:
            if rec is None:
                rec = alerts[key] = {"key": key, "open": False, "bad_runs": 0}
            rec["bad_runs"] = int(rec.get("bad_runs", 0)) + 1
            rec.update({"group": v["group"], "severity": v["severity"], "title": v["title"],
                        "detail": v["detail"], "last_bad_epoch": now_epoch,
                        "last_bad_et": now_label, "hold_sec": v.get("hold_sec", 0.0),
                        "window_alert": bool(v.get("window_alert"))})
            if v.get("plain") is not None:
                rec["plain"] = v["plain"]
            if not rec.get("open") and rec["bad_runs"] >= int(v.get("min_runs", 1)):
                rec.update({"open": True, "opened_epoch": now_epoch, "opened_et": now_label,
                            "quiet": bool(v.get("quiet"))})
                if v.get("prepushed"):
                    rec["prepushed"] = True
                opened.append(dict(rec))
        elif rec is not None:
            if rec.get("open"):
                recovered.append(dict(rec))
            del alerts[key]
    for key, rec in list(alerts.items()):
        if key in seen:
            continue
        if rec.get("group") in groups_ran:
            if rec.get("open"):
                (expired if rec.get("window_alert") else recovered).append(dict(rec))
            del alerts[key]
        elif now_epoch - float(rec.get("last_bad_epoch", 0.0)) > float(rec.get("hold_sec", 0.0)):
            if rec.get("open") and not rec.get("quiet_expire"):
                expired.append(dict(rec))
            del alerts[key]
    return opened, recovered, expired


def _rec_plain(rec):
    """An episode's phone wording; a record saved before PHONE TEXT existed (no "plain") gets a
    generic one, so a deploy in the middle of an episode never pushes developer text."""
    p = rec.get("plain") if isinstance(rec.get("plain"), dict) else None
    return p or _plain("A QQQ book check is failing.")


def _rec_priority(rec):
    """ntfy priority of an episode's push: the check's own when it set one; else urgent / high
    when trading is affected (urgent only where the check's severity is URGENT), default when
    it is not."""
    if not isinstance(rec.get("plain"), dict):     # saved before PHONE TEXT: as it was pushed
        return {URGENT: "urgent", HIGH: "high"}.get(rec.get("severity"), "default")
    p = _rec_plain(rec)
    if p.get("priority") in ntfy_push.RANK:
        return p["priority"]
    if p.get("affects"):
        return "urgent" if rec.get("severity") == URGENT else "high"
    return "default"


def _desc(rec):
    p = _rec_plain(rec)
    prio = _rec_priority(rec)
    return {"area": p.get("area") or BOOK, "affects": p.get("affects"), "problem": p.get("problem"),
            "action": p.get("action") or ASK, "priority": prio, "rank": ntfy_push.RANK[prio],
            "simple": bool(p.get("simple"))}


def compose_note(descs):
    """ONE plain note for one or more problems ({area, affects, problem, action, priority, rank}):
    the worst leads -- its area, its fix, its priority; the Trading line names the first thing
    that is affected; the problem line is the lead problem "+N more" (repeated sentences, e.g.
    two KEEL legs, count once). Title status: CHECK NOW (trading affected), needs a fix
    (default), heads up (low)."""
    ds = sorted(descs, key=lambda d: -int(d["rank"]))
    lead = ds[0]
    affects = next((d["affects"] for d in ds if d.get("affects")), None)
    problems = list(dict.fromkeys(d["problem"] for d in ds if d.get("problem")))
    status = "CHECK NOW" if affects else ("needs a fix" if lead["rank"] >= 1 else "heads up")
    if lead.get("simple"):
        # board 205: the 3-line format (what happened / Trading: / You:)
        what = ntfy_push.join_problems(problems, limit=1).rstrip(".")
        return ntfy_push.simple("%s: %s" % (lead["area"], status), what, trading=affects,
                                you=lead["action"], priority=lead["priority"])
    return ntfy_push.plain(lead["area"], status, affects, ntfy_push.join_problems(problems, limit=1),
                           lead["action"], priority=lead["priority"])


def compose_pushes(opened, recovered, expired):
    """At most two pushes per run, in the plain format (PHONE TEXT): one for every episode that
    started, and one low "OK" for the episodes that ended -- only when one of them had pushed
    high or urgent. Episodes that EXPIRED (window ended, never seen fixed) are not pushed: the
    opening push already said what to do; the log, status.json and the PC relay keep them.
    A QUIET episode (another sender pages it -- see _verdict) is left out of both; a PREPUSHED
    one (the pre-open gate already pushed it today) only out of the first.
    [(title, message, ntfy priority)]."""
    opened = [r for r in opened if not r.get("quiet") and not r.get("prepushed")]
    recovered = [r for r in recovered if not r.get("quiet")]
    pushes = []
    if opened:
        note = compose_note([_desc(r) for r in opened])
        pushes.append((note["title"], note["message"], note["priority"]))
    loud = [r for r in recovered if ntfy_push.RANK[_rec_priority(r)] >= ntfy_push.RANK["high"]]
    if loud:
        lead = max(loud, key=lambda r: ntfy_push.RANK[_rec_priority(r)])
        p = _rec_plain(lead)
        what = p.get("problem") or ""
        if what.startswith(("The ", "A ", "One ")):          # "(was: the QQQ signal program ...)"
            what = what[0].lower() + what[1:]
        note = ntfy_push.back_to_normal(p.get("area") or BOOK, what)
        pushes.append((note["title"], note["message"], note["priority"]))
    return pushes


# -- outbox (#16) -----------------------------------------------------------------------------
def _sent_late(msg, created_epoch, now_epoch):
    """A push retried from the outbox says when it was raised, on the owner's clock: appended to
    the problem line of a plain note; an item queued before PHONE TEXT keeps the old prefix."""
    lines = msg.split("\n")
    when = ntfy_push.hhmm(created_epoch, now=now_epoch)
    if len(lines) == 3 and lines[0].startswith("Trading: "):
        lines[1] = "%s (Sent late - raised at %s.)" % (lines[1], when)
        return "\n".join(lines)
    made = _dt.datetime.fromtimestamp(created_epoch, tz=ET)
    return f"(delayed: raised {made.strftime('%a %H:%M')} ET) {msg}"


def outbox_add(outbox, title, message, priority, now_epoch):
    outbox.append({"id": f"{int(now_epoch)}-{len(outbox)}", "title": title,
                   "message": message, "priority": priority, "created_epoch": now_epoch,
                   "attempts": 0})


def outbox_flush(outbox, push_fn, now_epoch, log=print, save=None,
                 max_sends=OUTBOX_MAX_SENDS_PER_RUN):
    """Send what is queued, oldest first. A failed send stays queued (retried next run);
    the first failure in a run stops this run's sends (ntfy is unreachable, no point waiting
    8 s per item). At most `max_sends` go out per run, so a backlog cannot run the pass past
    the unit's TimeoutStartSec; the rest wait for the next run. `save(left)`, when given, is
    called after every delivered push with what is still queued, so a run killed mid-flush
    never re-sends a delivered item. Items older than OUTBOX_MAX_AGE_SEC are dropped with a
    log line. Returns (remaining, sent)."""
    remaining, sent, stop = [], 0, False
    for i, item in enumerate(outbox):
        age = now_epoch - float(item.get("created_epoch", now_epoch))
        if age > OUTBOX_MAX_AGE_SEC:
            log(f"[freshness] outbox: dropped an undeliverable push after {fmt_age(age)}: "
                f"{item.get('title')}")
            continue
        if stop:
            remaining.append(item)
            continue
        msg = item["message"]
        if item.get("attempts"):
            msg = _sent_late(msg, float(item["created_epoch"]), now_epoch)
        ok = False
        try:
            ok = bool(push_fn(msg, item["title"], item["priority"]))
        except Exception as e:   # a push must never take the monitor down
            log(f"[freshness] push raised {type(e).__name__}")
        if ok:
            sent += 1
            log(f"[freshness] pushed: {item['title']}")
            if save is not None:
                try:
                    save(remaining + list(outbox[i + 1:]))
                except OSError as e:
                    log(f"[freshness] outbox save failed: {type(e).__name__}")
            if sent >= max_sends:
                stop = True
            continue
        item["attempts"] = int(item.get("attempts", 0)) + 1
        item["last_try_epoch"] = now_epoch
        remaining.append(item)
        stop = True
        log(f"[freshness] push failed (attempt {item['attempts']}), kept in the outbox: "
            f"{item['title']}")
    return remaining, sent


# -- auto-restart gate (#2) -------------------------------------------------------------------
def restart_decision(now_et, ev, mstate, enabled):
    """{"action": none|blocked|would_restart|restart, "reasons": [...], "why": str}.
    Pure: main() acts on it. See the module docstring, AUTO-RESTART."""
    reasons = []
    # "publish down" uses the same bound exec_publish does: an unarmed executor publishes only
    # every PUBLISH_INTERVAL_OFFHOURS_SEC (600 s), so a healthy one reads 600-610 s old just
    # before each publish -- a flat 600 s line would "restart" it several times a night.
    publish_limit = max(RESTART_PUBLISH_DOWN_SEC,
                        PUBLISH_STALE_MARGIN * float(ev.get("renew") or 0.0))
    if ev.get("publish_age") is not None and ev["publish_age"] > publish_limit:
        reasons.append(f"publish down {fmt_age(ev['publish_age'])}")
    if ev.get("loop_age") is not None and ev["loop_age"] > RESTART_TICK_GAP_SEC:
        reasons.append(f"tick loop silent {fmt_age(ev['loop_age'])}")
    if not reasons:
        return {"action": "none", "reasons": [], "why": "executor healthy"}
    d = now_et.date()
    if market_calendar.is_session(d) and \
            RESTART_PROTECTED[0] <= hhmm(now_et) < RESTART_PROTECTED[1]:
        return {"action": "blocked", "reasons": reasons,
                "why": "inside 09:25-16:10 ET on a session day"}
    held = []
    if ev.get("flat") is not True:
        # HOLD OVERNIGHT (owner GO 2026-10-09): a lot the executor holds overnight on purpose
        # does not block it -- the lot is in state.json, so the restart keeps it, and the
        # executor's boot reconcile checks it against Webull. Any other open leg, a pending
        # re-send or fill capture, or an unreadable state.json still blocks.
        if ev.get("flat_except_held") is not True or not ev.get("held"):
            return {"action": "blocked", "reasons": reasons,
                    "why": "book not confirmed flat (open leg, pending resend/fill capture, or "
                           "state.json unreadable)"}
        held = list(ev["held"])
    rs = mstate.get("restart") or {}
    if enabled and rs.get("last_restart_day") == now_et.date().isoformat():
        return {"action": "blocked", "reasons": reasons,
                "why": "at most once a day (owner rule 2026-10-05)"}
    last = float(rs.get("last_restart_epoch" if enabled else "last_would_epoch") or 0.0)
    if now_et.timestamp() - last < RESTART_COOLDOWN_SEC:
        return {"action": "blocked", "reasons": reasons, "why": "at most once per hour"}
    if held:
        return {"action": "restart" if enabled else "would_restart", "reasons": reasons,
                "why": "outside the protected window, flat except the held-overnight %s "
                       "(%s), cooldown passed" % (held_lot_word(held), held_text(held)),
                "held": held}
    return {"action": "restart" if enabled else "would_restart", "reasons": reasons,
            "why": "outside the protected window, flat, cooldown passed"}


RESTARTABLE_UNIT_STATES = ("active", "failed")


def exec_unit_state(run_cmd=None):
    """`systemctl is-active` of the executor unit: active / inactive / failed / activating /
    ..., or "unknown" when systemctl cannot be asked. Read-only (no sudo needed)."""
    run_cmd = run_cmd or subprocess.run
    try:
        r = run_cmd(["systemctl", "is-active", EXEC_UNIT],
                    capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    out = (r.stdout or "").strip().splitlines()
    return out[0].strip() if out and out[0].strip() else "unknown"


def restart_note(ok, held=None):
    """The phone note for an auto-restart (PHONE TEXT): it only ever runs with the book flat (or
    holding only its held-overnight lots, `held`) and the market closed, so a restart that worked
    is a low note; one whose command failed leaves the order program stuck -> high."""
    if ok:
        why = ("not affected (%s held overnight, market closed)" % held_shares_words(held, held="")
               if held else "not affected (the book was flat, market closed)")
        return ntfy_push.plain(BOOK, "restarted", why,
                               "The QQQ order program was stuck, so this monitor restarted it.",
                               "nothing", priority="low")
    return ntfy_push.plain(BOOK, "CHECK NOW", "the QQQ book may not trade at the next open",
                           "The QQQ order program is stuck and its automatic restart failed.", ASK,
                           priority="high")


def do_restart(run_cmd=None):
    run_cmd = run_cmd or subprocess.run
    try:
        r = run_cmd(["sudo", "-n", "systemctl", "restart", EXEC_UNIT],
                    capture_output=True, text=True, timeout=60)
        return r.returncode == 0, f"rc={r.returncode} {(r.stderr or '').strip()[:200]}"
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {e}"


# -- one pass ---------------------------------------------------------------------------------
def load_config(paths):
    cfg = dict(DEFAULT_CONFIG)
    data, _err = read_json(paths["config"])
    if isinstance(data, dict):
        cfg.update({k: data[k] for k in DEFAULT_CONFIG if k in data})
    return cfg


def _default_push(log):
    from api import ntfy_push

    def push(message, title, priority):
        return ntfy_push.push(message, title=title, priority=priority, timeout=8,
                              log=lambda t: log(f"[freshness] {t}"))
    return push


def _make_logger(path, echo=True):
    def log(line):
        stamp = _dt.datetime.now(tz=ET).isoformat(timespec="seconds")
        if echo:
            print(f"{stamp} {line}", flush=True)
        if path:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "a", encoding="utf-8") as f:
                    f.write(f"{stamp} {line}\n")
            except OSError:
                pass
    return log


# -- FILL RECONCILE (B1-A, owner GO 2026-10-28 via MANAGER) ---------------------------------------
# Once per session day after the close (eod_check_from: 16:10, 13:10 on a half day) the book's
# closed trades (qqq_exec/trades.csv, the book's own prices) are paired with Webull's fills
# (qqq_exec/broker_orders.csv) by tools/reconcile_core. NO Webull call. Anything unpaired = ONE
# high "Webull vs book: missing $X" note that day (the fill_reconcile episode: it opens once,
# stays open the rest of the day, and expires silently when the next day's pass does not run
# the check). Matched with slippage only = no push. Every day's line (book $, Webull $, slippage
# $) is kept in state.json "fill_reconcile" and copied to status.json. A broker row marked
# duplicate, or whose mode is not PAPER/LIVE, is left out. A log trimmed past what the day
# needs reads "can't check: order log trimmed", never a false missing.
# Pairing is by the trade's own broker signal id first (re-sends, close retries, after-hours
# sells are stamped minutes after the book), then by time; an ok sent row whose fill price was
# never captured still pairs (Webull's $ unknown). An earlier day's episode still open on a new
# day's first pass ends silently, so the new day gets its own note.
FILL_REC_KEY = "fill_reconcile"
FILL_REC_MODES = ("PAPER", "LIVE")
FILL_REC_KEEP_DAYS = 30
FILL_REC_DO = "ask Claude (PAPER-WB chat) to check the fills"
FILL_REC_AFFECTS = "Webull may not match the book"
_LONG_DIGITS = re.compile(r"\d{8,}")


def mask_digits(text):
    """Runs of 8+ digits (account numbers, order ids) -> '****'."""
    return _LONG_DIGITS.sub("****", str(text or ""))


def _ts(s):
    try:
        return _dt.datetime.strptime(str(s).strip()[:19], "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _truthy(x):
    return str(x or "").strip().lower() in ("true", "1", "yes", "y")


def _sid(tid, intent):
    """The broker signal id of a trade's OPEN/CLOSE (api/trade_id.broker_signal_base), or None
    for a missing / unparseable trade id (time pairing only)."""
    try:
        if tid and _trade_id.parse(tid) is not None:
            return _trade_id.broker_signal_base(tid, intent)
    except Exception:
        pass
    return None


def webull_fill_inputs(snap):
    """(trades, orders, open_lots, log_start) for reconcile_core.reconcile, from the snap's two
    CSVs and state.json's open lots. log_start = the oldest broker row's stamp (every row, the
    excluded ones too: it says how far back the file reaches)."""
    num = reconcile_core._f
    trades = []
    for r in snap.get("fill_trades") or []:
        t = {"leg": str(r.get("leg") or ""), "side": str(r.get("side") or "").lower(),
             "shares": num(r.get("shares")), "entry_ts": _ts(r.get("entry_ts")),
             "exit_ts": _ts(r.get("exit_ts")), "entry_px": num(r.get("entry_px")),
             "exit_px": num(r.get("exit_px")), "pnl": num(r.get("pnl")),
             "open_sid": _sid(r.get("trade_id"), "OPEN"),
             "close_sid": _sid(r.get("trade_id"), "CLOSE")}
        if t["leg"] and t["entry_ts"] and t["exit_ts"] and t["shares"]:
            trades.append(t)
    orders, stamps = [], []
    for r in snap.get("fill_orders") or []:
        ts = _ts(r.get("ts_et"))
        if ts is None:
            continue
        stamps.append(ts)
        if _truthy(r.get("duplicate")):
            continue
        if str(r.get("mode") or "").strip().upper() not in FILL_REC_MODES:
            continue
        orders.append({"ts": ts, "leg": str(r.get("leg") or ""),
                       "intent": str(r.get("intent") or "").upper(),
                       "side": str(r.get("side") or "").upper(), "shares": num(r.get("shares")),
                       "ok": _truthy(r.get("ok")), "sent": _truthy(r.get("sent")),
                       "signal_id": str(r.get("signal_id") or ""),
                       "fill_px": num(r.get("broker_fill_px"))})
    lots = []
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else {}
    legs = st.get("legs") if isinstance(st.get("legs"), dict) else {}
    for leg, lot in legs.items():
        if isinstance(lot, dict) and _ts(lot.get("entry_ts")):
            lots.append({"leg": str(leg), "side": lot.get("side"),
                         "shares": lot.get("shares_total", lot.get("shares_remaining")),
                         "entry_ts": _ts(lot.get("entry_ts")),
                         "open_sid": _sid(lot.get("trade_id"), "OPEN")})
    return trades, orders, lots, (min(stamps) if stamps else None)


def _fill_side_word(intent, side):
    s = str(side or "").upper()
    if intent == "OPEN":
        return "buy" if s == "BUY" else "short sale"
    return "buy-back" if s == "BUY" else "sell"


def _book_side_word(intent, book_side):
    long_ = str(book_side).lower() == "long"
    if intent == "OPEN":
        return "buy" if long_ else "short sale"
    return "sell" if long_ else "buy-back"


def _hm(iso):
    return str(iso or "")[11:16] or "?"


def fill_reconcile_words(rep):
    """The phone problem line for a 'missing' report: the $ and the first thing unpaired, in
    plain words (+N more)."""
    items = []
    for x in rep.get("no_fill") or []:
        w = leg_word(x["leg"])
        if x["which"] == "both":
            items.append(f"the {w} trade closed at {_hm(x['ts'])} has no Webull fills")
        else:
            intent = "OPEN" if x["which"] == "open" else "CLOSE"
            items.append(f"the {w} {_book_side_word(intent, x['side'])} at {_hm(x['ts'])} "
                         f"has no Webull fill")
    for x in rep.get("orphan_fills") or []:
        items.append(f"Webull filled {ntfy_push.with_article(leg_word(x['leg']))} "
                     f"{_fill_side_word(x['intent'], x['side'])} at {_hm(x['ts'])} the book "
                     f"never logged")
    lead = items[0] if items else "a trade does not pair up"
    more = f" (+{len(items) - 1} more)" if len(items) > 1 else ""
    return mask_digits(f"Webull vs book: missing ${rep.get('missing_usd', 0):,.0f} - "
                       f"{lead}{more}.")


def _fill_rec_line(rep, now_et):
    return {"status": rep["status"], "book_usd": rep["book_usd"],
            "webull_usd": rep["broker_usd"], "slippage_usd": rep["slippage_usd"],
            "missing_usd": rep["missing_usd"], "matched": len(rep["matched"]),
            "no_fill": rep["no_fill"], "orphan_fills": rep["orphan_fills"],
            "bad_orders": len(rep["bad_orders"]), "reason": rep.get("reason") or "",
            "at": now_et.isoformat()}


def fill_rec_ah_working(snap, today):
    """True while one of today's after-hours sells (state.json after_hours_flatten, see
    api/qqq_exec._ah_active_today) is not finished: its fill may still come."""
    st = snap.get("exec_state") if isinstance(snap.get("exec_state"), dict) else {}
    legs = (st.get("after_hours_flatten") or {}).get(today)
    if not isinstance(legs, dict):
        return False
    return any(isinstance(r, dict) and r.get("status") not in ("filled", "done", "gave_up")
               for r in legs.values())


def check_fill_reconcile(snap, now_et, mstate):
    """fill_reconcile (see FILL RECONCILE above). None (not checked) off a session day, before
    eod_check_from, while the order adapter is not PAPER/LIVE, with neither CSV readable, or
    while one of today's after-hours sells is still working (its fill may still come)."""
    d = now_et.date()
    if not market_calendar.is_session(d) or hhmm(now_et) < eod_check_from(d):
        return None
    if str(snap.get("broker_mode") or "OFF").upper() not in FILL_REC_MODES:
        return None
    if snap.get("fill_trades") is None and snap.get("fill_orders") is None:
        return None
    today = d.isoformat()
    if fill_rec_ah_working(snap, today):
        return None                            # an after-hours sell is still working: later
    trades, orders, lots, log_start = webull_fill_inputs(snap)
    if snap.get("fill_orders") is None:
        log_start = _dt.datetime.max          # no order log at all: cannot check
    rep = reconcile_core.reconcile(d, trades, orders, lots, log_start=log_start)
    mstate = mstate if isinstance(mstate, dict) else {}
    fr = mstate.setdefault("fill_reconcile", {})
    days = fr.setdefault("days", {})
    days[today] = _fill_rec_line(rep, now_et)
    for k in sorted(days)[:-FILL_REC_KEEP_DAYS]:
        del days[k]
    alerts = mstate.get("alerts") if isinstance(mstate.get("alerts"), dict) else {}
    if alerts.get(FILL_REC_KEY, {}).get("open") and fr.get("pushed_day") != today:
        # an earlier day's episode still open (the box was off through the passes that would
        # have expired it): it ends here, silently, so today gets its own note
        del alerts[FILL_REC_KEY]
    is_open = bool(alerts.get(FILL_REC_KEY, {}).get("open"))
    bad = rep["status"] in ("missing", "cant_check")
    # ONE push per day: once today's note went, the rest of the day is "no change"; a late
    # fill that clears it sends no second ("OK") note either
    if is_open:
        ok = False if bad else None
    elif fr.get("pushed_day") == today:
        ok = None
    else:
        ok = not bad
    if ok is False:
        fr["pushed_day"] = today
    detail = (f"{today}: {rep['status']} -- book ${rep['book_usd']:.2f}, Webull "
              f"${rep['broker_usd']:.2f}, slippage ${rep['slippage_usd']:.2f}, missing "
              f"${rep['missing_usd']:.2f}; {len(rep['matched'])} matched, "
              f"{len(rep['no_fill'])} trade(s) with no fill, {len(rep['orphan_fills'])} fill(s) "
              f"with no trade, {len(rep['bad_orders'])} order(s) refused or unfilled, "
              f"{rep.get('unpriced', 0)} matched with no Webull price yet"
              + (f" ({rep['reason']})" if rep.get("reason") else ""))
    if rep["status"] == "cant_check":
        plain = _plain("Can't check today's Webull fills against the book: the order log "
                       "was trimmed.", action=FILL_REC_DO, priority="default")
        title = "fill reconcile: can't check, order log trimmed"
    else:
        plain = _plain(fill_reconcile_words(rep), action=FILL_REC_DO,
                       affects=FILL_REC_AFFECTS, priority="high")
        title = f"Webull vs book: missing ${rep['missing_usd']:.2f}"
    v = _verdict(FILL_REC_KEY, "fill_reconcile", ok, HIGH, title, mask_digits(detail),
                 plain=plain)
    v["window_alert"] = True                   # ends with the day: expires, never "recovered"
    return [v]


def evaluate(snap, now_et, mstate):
    """(verdicts, groups_ran, exec view). Pure over `snap`; updates mstate's small memories
    (publish_seen, exec_log hits, tick_gap_seen, the pre-open gate's qqq_1d_missing)."""
    ev = exec_view(snap, now_et, mstate)
    _forget_gate_qqq_1d_missing(snap, mstate)
    verdicts, groups = [], set()
    checks = [
        ("exec", lambda: check_exec(snap, now_et, mstate, ev)),
        ("systemd", lambda: check_systemd(snap)),
        ("live_copy", lambda: check_live_copy(snap, now_et)),
        ("disk", lambda: check_disk(snap)),
        ("evening", lambda: check_evening(snap, now_et, mstate)),
        ("session", lambda: check_session(snap, now_et, mstate, ev)),
        ("vol_window", lambda: check_vol_window(snap, now_et, mstate)),
        ("eod", lambda: check_eod(snap, now_et)),
        ("fill_reconcile", lambda: check_fill_reconcile(snap, now_et, mstate)),
        ("keel_live", lambda: check_keel_live(snap)),
        ("live", lambda: check_live(snap, now_et)),
    ]
    for group, fn in checks:
        try:
            out = fn()
        except Exception as e:   # one broken check must not blind the others
            out = None
            verdicts.append(_verdict(f"check_error:{group}", "check_error", False, MEDIUM,
                                     f"freshness check '{group}' crashed",
                                     f"{type(e).__name__}: {e}", min_runs=2,
                                     plain=_plain("One of the QQQ book's health checks crashed.",
                                                  area=BOX)))
        if out is not None:
            groups.add(group)
            verdicts.extend(out)
    groups.add("check_error")
    try:
        fold_keel_rebuild_unit(verdicts, snap, now_et, (mstate or {}).get("alerts") or {})
    except Exception:   # never blinds the checks: the unit's note then goes out as before
        pass
    return verdicts, groups, ev


def run_once(paths=None, now=None, cfg=None, push_fn=None, run_cmd=None, dry_run=False,
             log=None):
    """One monitor pass. Returns a summary dict (also what --dry-run prints)."""
    started = time.time()
    paths = paths or default_paths()
    log = log or _make_logger(None if dry_run else paths["log"])
    now_et = (now or _dt.datetime.now(tz=ET)).astimezone(ET)
    now_epoch = now_et.timestamp()
    label = now_et.strftime("%a %m-%d %H:%M ET")
    cfg = cfg if cfg is not None else load_config(paths)
    mstate, _ = read_json(paths["monitor_state"])
    mstate = mstate if isinstance(mstate, dict) else {}
    alerts = mstate.setdefault("alerts", {})

    snap = collect(paths, run_cmd)
    log_state = mstate.setdefault("exec_log", {})
    hits, off = scan_log_for(paths["exec_log"], SUPPRESS_PHRASE, log_state.get("offset"))
    snap["_suppress_hits"], snap["_suppress_offset"] = hits, off

    # board 205: PC heartbeat -- PC-dependent checks fold into ONE quiet "PC is off" note
    try:
        snap["pc_off"] = pc_heartbeat.pc_off(paths.get("home"), now_epoch)
    except Exception:
        snap["pc_off"] = False
    verdicts, groups, ev = evaluate(snap, now_et, mstate)
    for v in verdicts:
        if v.get("pc_skip") and v.get("ok") is not True and not dry_run:
            s = v["pc_skip"]
            pc_heartbeat.skip(s["job"], affects=s.get("affects"),
                              back_action=s.get("back_action"), home=paths.get("home"),
                              now=now_epoch)
    opened, recovered, expired = apply_verdicts(alerts, verdicts, groups, now_epoch, label)
    pushes = compose_pushes(opened, recovered, expired)
    pushes += preopen_step(snap, now_et, mstate, alerts, ev)
    if not dry_run and paths.get("live_copy_dir"):
        try:
            server_silent.step(snap.get("live_copy"), paths["live_copy_dir"], now_epoch,
                               now_et.strftime("%Y-%m-%d"), in_session(now_et),
                               mstate.setdefault("server_silent", {}), log=log)
        except Exception as e:
            log(f"[freshness] server-silent step failed: {type(e).__name__}: {e}")
    if not dry_run:
        for n in pc_heartbeat.step(paths.get("home"), now_epoch):
            pushes.append((n["title"], n["message"], n["priority"]))
    for r in opened:
        log(f"[freshness] ALERT [{r['severity']}] {r['key']}: {r['title']} -- {r['detail']}")
    for r in recovered:
        log(f"[freshness] RECOVERED {r['key']}: {r['title']}")
    for r in expired:
        log(f"[freshness] EXPIRED (window ended, still failing) {r['key']}: {r['title']}")

    # auto-restart gate
    # literally true only: a hand-written "false" / "0" / "off" string must not switch it on
    enabled = cfg.get("auto_restart_exec") is True
    decision = restart_decision(now_et, ev, mstate, enabled)
    if decision["action"] in ("restart", "would_restart"):
        # Only a unit that is running-but-wedged (active) or has died (failed) is restarted.
        # An INACTIVE unit was stopped on purpose (`systemctl stop` for maintenance or a
        # deploy) and `systemctl restart` would START it again -- never do that; nor act when
        # systemctl cannot say (unknown) or the unit is mid start/stop (activating, ...).
        unit_state = exec_unit_state(run_cmd)
        if unit_state not in RESTARTABLE_UNIT_STATES:
            why = (f"{EXEC_UNIT} is {unit_state} -- stopped on purpose, not restarting"
                   if unit_state == "inactive" else
                   f"{EXEC_UNIT} is {unit_state} -- only an active (wedged) or failed unit is "
                   f"restarted")
            decision = dict(decision, action="blocked", why=why)
    rs = mstate.setdefault("restart", {})
    rs["last_decision"] = dict(decision, at=label)
    outbox, _ = read_json(paths["outbox"])
    outbox = outbox if isinstance(outbox, list) else []
    queued = [0]   # how many of `pushes` are already in `outbox`

    def queue_pushes():
        for title, msg, prio in pushes[queued[0]:]:
            outbox_add(outbox, title, msg, prio, now_epoch)
        queued[0] = len(pushes)

    if decision["action"] == "would_restart":
        rs["last_would_epoch"] = now_epoch
        log(f"[freshness] would restart {EXEC_UNIT} ({', '.join(decision['reasons'])}) -- "
            f"auto_restart_exec is OFF, pending the owner's OK; nothing was restarted")
    elif decision["action"] == "restart":
        if dry_run:
            log(f"[freshness] DRY-RUN: would restart {EXEC_UNIT} now")
        else:
            # The hourly cooldown is saved BEFORE the restart (with this run's episodes and
            # their pushes): a pass killed mid-restart (OOM, reboot, TimeoutStartSec -- the
            # restart alone may take 60 s) must not let the next pass, 2 minutes later,
            # restart again.
            rs["last_restart_epoch"] = now_epoch
            rs["last_restart_day"] = now_et.date().isoformat()
            rs["last_restart_et"] = label
            rs["last_restart_result"] = "started; the pass ended before the result was known"
            # HOLD OVERNIGHT: what the book held through this restart (the PC relay names it)
            rs["last_restart_held"] = held_text(decision.get("held")) or None
            queue_pushes()
            write_json_atomic(paths["monitor_state"], mstate)
            write_json_atomic(paths["outbox"], outbox)
            ok, note = do_restart(run_cmd)
            rs["last_restart_result"] = note
            log(f"[freshness] RESTARTED {EXEC_UNIT} ({', '.join(decision['reasons'])}): "
                f"{'ok' if ok else 'FAILED'} {note}")
            rn = restart_note(ok, decision.get("held"))
            pushes.append((rn["title"], rn["message"], rn["priority"]))
    elif decision["action"] == "blocked":
        # logged when the reason changes, else at most every 30 min (a weekend-long wedge
        # would otherwise write the same line every 2 minutes)
        if (rs.get("last_block_why") != decision["why"]
                or now_epoch - float(rs.get("last_block_log_epoch") or 0.0) > 1800):
            log(f"[freshness] restart gate: {', '.join(decision['reasons'])} -- not "
                f"restarting: {decision['why']}")
            rs["last_block_why"] = decision["why"]
            rs["last_block_log_epoch"] = now_epoch

    queue_pushes()
    sent = 0
    if not dry_run:
        # Persist this run's episodes WITH the pushes they queued before sending anything, and
        # the outbox again after every delivered push: a run killed mid-flush (TimeoutStartSec,
        # OOM, reboot) then neither re-opens the same episodes nor re-sends what already went.
        write_json_atomic(paths["monitor_state"], mstate)
        write_json_atomic(paths["outbox"], outbox)
        outbox, sent = outbox_flush(outbox, push_fn or _default_push(log), now_epoch, log=log,
                                    save=lambda left: write_json_atomic(paths["outbox"], left))

    open_alerts = [
        {k: r.get(k) for k in ("key", "group", "severity", "title", "detail", "opened_et",
                               "opened_epoch", "last_bad_et", "quiet_expire", "quiet")}
        for r in sorted(alerts.values(), key=lambda r: (-_SEV_RANK.get(r.get("severity"), 0),
                                                        r.get("key")))
        if r.get("open")]
    status = {
        "version": 1, "host": socket.gethostname(), "last_run_et": now_et.isoformat(),
        "last_run_epoch": now_epoch, "open_alerts": open_alerts,
        "verdicts": {v["key"]: {"ok": v["ok"], "severity": v["severity"], "title": v["title"],
                                "detail": "" if v["ok"] else v["detail"]} for v in verdicts},
        "groups_checked": sorted(groups - {"check_error"}),
        "outbox_pending": len(outbox), "pushes_sent": sent,
        "preopen": mstate.get("preopen"),
        "auto_restart": {"enabled": enabled, **{k: rs.get(k) for k in (
            "last_decision", "last_restart_et", "last_restart_result", "last_restart_held")}},
        # HOLD OVERNIGHT: the open lots the executor holds past the close on purpose
        "held_overnight": ev.get("held") or [],
        "broker_mode": snap.get("broker_mode"),
        # LIVE TOKEN GATE (B7): mode / arm / live_legs / caps / account pin (no values)
        "live": snap.get("live"),
        # KEEL size diffs on live NOISE entries (api/cloud_signal.py) -- the PC relays each
        # one once to the inboxes; see KEEL SIZE DIFFS in the docstring
        "keel_diffs": snap.get("keel_diffs") or [],
        # board 205: the box NQ master's last bar (the PC's nq_push check is OK when the box
        # already holds the closed session -- filled by the PC push or by nq_box_topup)
        "nq_last_epoch": snap.get("nq_last"),
        "pc_off": bool(snap.get("pc_off")),
        # FILL RECONCILE (B1-A): the last days' book-vs-Webull lines (newest last)
        "fill_reconcile": dict(sorted(((mstate.get("fill_reconcile") or {}).get("days")
                                       or {}).items())[-10:]),
    }
    summary = {"status": status, "pushes": pushes, "opened": opened, "recovered": recovered,
               "expired": expired, "decision": decision}
    if dry_run:
        return summary
    write_json_atomic(paths["monitor_state"], mstate)
    write_json_atomic(paths["outbox"], outbox)
    write_json_atomic(paths["status"], status)
    write_json_atomic(paths["heartbeat"], {
        "ts": now_et.isoformat(), "epoch": now_epoch, "ok": True,
        "open_alerts": len(open_alerts), "outbox_pending": len(outbox),
        "run_seconds": round(time.time() - started, 2)})
    _ping(log)
    return summary


def _ping(log):
    """GET the optional external push-heartbeat URL (#4). The URL is a secret: never logged."""
    url = (os.environ.get("EDGELOG_FRESHNESS_PING_URL") or "").strip()
    if not url:
        return
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=8) as resp:
            resp.read(64)
    except Exception as e:
        log(f"[freshness] external heartbeat ping failed: {type(e).__name__}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=None, help="EDGELOG_HOME to read (default: env/~/edgelog)")
    ap.add_argument("--dry-run", action="store_true",
                    help="evaluate and print; no push, no restart, no file written")
    a = ap.parse_args(argv)
    paths = default_paths(a.home)
    try:
        summary = run_once(paths, dry_run=a.dry_run)
    except Exception as e:
        print(f"[freshness] FATAL {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if a.dry_run:
        st = summary["status"]
        for key, v in sorted(st["verdicts"].items()):
            print(f"{'ok  ' if v['ok'] else 'FAIL'} {key}: {v['title']}"
                  + ("" if v["ok"] else f" -- {v['detail']}"))
        for title, msg, prio in summary["pushes"]:
            print(f"WOULD PUSH [{prio}] {title}: {msg}")
        print(f"restart gate: {summary['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
