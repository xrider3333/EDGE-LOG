# EdgeLog NT8 AUTO-RECOVER — bring NinjaTrader all the way back, unattended.
#
# WHY (2026-08-16): every piece of this already existed and nothing chained them. Twice in
# one session NinjaTrader was found sitting at its login screen with the bridge unreachable
# and the board correctly showing DOWN — and each time recovery was three manual steps:
# run the login script, dial Simulation, re-enable the strategies. That is exactly the
# "something goes wrong and I am not around" case the whole bridge project exists for.
#
# WHAT IT DOES, in order, and only as far as it needs to:
#   0. (2026-11-06, owner: 'if NinjaTrader disconnects, have a runner/poller automatically reconnect')
#      If the bridge answers, re-dial any of the Live / Simulation connections that sits at
#      ConnectionLost / Disconnected (NT holds the credentials; connect only re-dials a saved name).
#      Opt out per name with the file C:\EdgeLog\NO_AUTO_RECONNECT_<NAME> (e.g. ..._LIVE).
#      tools/nt_conn_poll.ps1 does the same every 20 s between watchdog passes.
#   1. If the bridge already answers AND the expected strategies are Realtime -> exit 0,
#      touch nothing. Safe to run on a timer.
#   2. Launch + log in via nt_login.ps1 if NinjaTrader is down or stuck at the login window.
#   3. Dial the Simulation connection.
#   4. Re-enable each expected strategy that is not already Realtime.
#   5. Print a real vs sim account readout and verify the roster; exit non-zero if the
#      end state is still wrong, so a scheduler/monitor can tell success from noise.
#
# IT NEVER TOUCHES THE LIVE ACCOUNT. Every mutation goes through the bridge, which hard-
# refuses account 1810769 in its own compiled code (L1) regardless of what this asks for.
#
# Usage:  powershell -ExecutionPolicy Bypass -File C:\EdgeLog\nt_recover.ps1
#         -WhatIf   report what it WOULD do and exit, changing nothing.

param([switch]$WhatIf)

$ErrorActionPreference = 'Stop'
$bridge   = 'http://127.0.0.1:8391'
$py       = 'C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.13_3.13.3824.0_x64__qbz5n2kfra8p0\python3.13.exe'
$cli      = 'C:\Users\xride\OneDrive\Desktop\EDGE-LOG\tools\nt_bridge.py'
$loginPs1 = 'C:\EdgeLog\nt_login.ps1'
$logPath  = 'C:\EdgeLog\nt_recover.log'
# The roster this box is supposed to be running.
# ENGU-Q ADDED 2026-08-17: the old exclusion (ImmediatelySubmit rejecting its sync order
# outside market hours, proven 2026-08-14) no longer applies -- it now runs WaitUntilFlat
# on the 24h ETH session (#226 config), so enabling it is safe around the clock. After it
# reaches Realtime, check /orders: its warm-up replay can leave a REAL orphan stop (EQx)
# guarding a position that exists only in the replay.
# EdgeLogORBV2 REMOVED 2026-08-16: it still ran the retired look-ahead-era params
# while the engine's ORB crown moved to run #230, so its fills measured a dead
# config. EdgeLogORB230 ADDED 2026-08-17 (owner's call): the honest #230 port,
# created offline via nt_reconfig --add-orb230 and live on ORBV2's NQ 5-min chart.
# Its fills still owe a reconcile against the engine's blotter -- forward, as they land.
$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')   # 2026-09-10: ORBPAR REMOVED - naming a PAR row to the bridge wedges NT -
#   it shares Sim101 + NQ 09-26 with EdgeLogORBPAR and the two net into one position.
#   ORBPAR was added here 2026-09-09 so the forward test would survive a restart. That was
#   WRONG and is reverted 2026-09-10: this roster is applied by ENABLING the named row through
#   the bridge, and naming ANY PAR row to the bridge wedges NinjaTrader (see the memory note
#   nt-par-rows-hang-bridge). It did exactly that at 02:12:21Z on 2026-09-10 - the enable is
#   the last line in the bridge log before a FIFTEEN HOUR silence, and NinjaTrader sat hung
#   through the whole overnight session and this morning's open with all three paper
#   strategies dead. HistFills was already false, so that flag is not the whole story.
#   Do not put a PAR row in this list. ORB230 is a normal row and is safe to add back if an
#   ORB leg should survive restarts - that is an owner call, it changes which config trades.
$connName = 'Simulation'
# The paper account (2026-11-11 Sim101 switch): same file api/nt_account.py reads; Sim101 when absent. Never 1810769.
$paperAcct = 'Sim101'
try { $pa = (Get-Content 'C:\EdgeLog\nt_paper_account.txt' -TotalCount 1 -ErrorAction Stop).Trim(); if ($pa -and $pa -ne '1810769') { $paperAcct = $pa } } catch {}

function Log($m){
  $line = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m
  Write-Host $line
  try { Add-Content -Path $logPath -Value $line -Encoding utf8 } catch {}
}

# ── THE LIST OF WHAT MAY BE SWITCHED ON (2026-12-27, owner's Go on board 347) ──
# One strategy name a line; # starts a comment. Only a name that stands here AND in $expected is switched on, so
# NinjaTrader can stand on its Strategies tab with every row off until the morning check is done, and ENGU-Q stays off
# while NOISE runs. No file, or one that cannot be read = switch on NOTHING (the safe side: nothing trades).
# The list never switches a running strategy off. An empty list is quiet; a lost one is not (it ends INCOMPLETE).
$rosterPath = 'C:\EdgeLog\nt_roster.txt'
function RosterList {
  try { return @(Get-Content $rosterPath -ErrorAction Stop | ForEach-Object { ("$_" -split '#')[0].Trim() } | Where-Object { $_ }) }
  catch { $script:listLost = $true; Log "WARN: the list $rosterPath cannot be read - switching on nothing: $($_.Exception.Message)"; return @() }
}
$listLost = $false
$fullRoster = $expected
$onList   = @(RosterList)
$offList  = @($fullRoster | Where-Object { $onList -notcontains $_ })
$wanted   = @($fullRoster | Where-Object { $onList -contains $_ })
$expected = $wanted                        # not written as a literal: api/nt_preflight.py reads the last literal as the roster
foreach ($x in @($onList | Where-Object { $fullRoster -notcontains $_ })) { Log "WARN: '$x' on the list $rosterPath is no strategy this script knows" }
$offNote  = if ($offList.Count -gt 0) { "; NOT on the list, left alone: $($offList -join ', ')" } else { '' }

# ENGU-Q OVERNIGHT HOLDS (2026-10-02, owner: the PC is switched off at night ON PURPOSE).
# ENGU-Q #335 holds across sessions, so a trade is regularly open when the PC goes off. The
# strategy already knows how to pick it back up - it saves entry/risk/stop to
# $enguqState and, started with StartBehavior=AdoptAccountPosition, re-arms its stop on the
# first live bar (proven 2026-08-19). Two things had broken that: the grid row had drifted
# back to WaitUntilFlat, and the open-position gate below refused to enable ANYTHING while
# a position was open - so every overnight hold came back orphaned (09-30, 10-01). Now the
# gate lets exactly one case through: the only open position is ENGU-Q's own saved trade.
$enguqName  = 'EdgeLogENGUQ1m'

# REJECTED-ORDER HOLD (2026-11-09/10, owner GO #360). NinjaTrader disables a strategy whose order the broker
# REJECTS (11-09: demo cash 790.83 < margin for 11 MNQ). Re-enabling it only repeats the rejection - every 5 min,
# a popup each time, all morning. So a strategy NT disabled after 'Order rejected' in the last 60 min is held,
# with one phone note a day; after 60 min it gets one more try.
$rejectHoldMin = 60
function RejectedRecently($name) {
  try {
    $dir = Join-Path $env:USERPROFILE 'Documents\NinjaTrader 8\log'
    # every log of the day: NinjaTrader opens a new numbered file at each start
    $f = @(Get-ChildItem $dir -Filter ("log.{0}.*.en.txt" -f (Get-Date -Format 'yyyyMMdd')) -ErrorAction Stop | Sort-Object Name)
    if ($f.Count -eq 0) { return $null }
    $hit = Select-String -Path ($f | ForEach-Object FullName) -SimpleMatch -Pattern ("Strategy '" + $name + "/") |
           Where-Object { $_.Line -match "error 'Order rejected'" } | Select-Object -Last 1
    if (-not $hit) { return $null }
    $t = [datetime]::ParseExact($hit.Line.Substring(0, 19), 'yyyy-MM-dd HH:mm:ss', $null)
    if (((Get-Date) - $t).TotalMinutes -lt $rejectHoldMin) { return $t }
  } catch {}
  return $null
}
function NotifyRejectHold($name, $t) {
  $mark = "C:\EdgeLog\nt_reject_hold_$name.txt"
  $today = Get-Date -Format 'yyyy-MM-dd'
  if ((Test-Path $mark) -and ((Get-Content $mark -Raw).Trim() -eq $today)) { return }
  Set-Content -Path $mark -Value $today -Encoding ascii
  $msg = "NinjaTrader rejected $name's order at $($t.ToString('HH:mm')) and switched it off (usually not enough margin on the demo). The watchdog is NOT switching it back on for $rejectHoldMin min."
  try {
    $env:PYTHONIOENCODING = 'utf-8'
    try { & python -c "import sys; sys.path.insert(0, r'C:\Users\xride\OneDrive\Desktop\EDGE-LOG'); from tools.nt_readiness import _load_ntfy_env; _load_ntfy_env(); from api import ntfy_push; ntfy_push.push(sys.argv[1], title='NinjaTrader paper: order rejected - strategy held', priority='high')" $msg 2>&1 | Out-Null } catch { Log "phone note failed: $_" }
    & python 'C:\Users\xride\OneDrive\Desktop\EDGE-LOG\tools\chat_inbox.py' post --from NT-CONNPOLL PAPER-NT8 $msg 2>&1 | Out-Null
  } catch {}
}
# Which contract ROOT each strategy trades (2026-10-09). A position on one root holds back only the strategy
# that trades it; the others start. On 10-08 a NOISE MNQ short left open by a feed outage kept ENGU-Q (NQ) off
# all night and the next morning. A position on a root not listed here still stops everything.
$stratRoot  = @{ 'EdgeLogNOISE' = 'MNQ'; 'EdgeLogENGUQ1m' = 'NQ' }
$heldBack   = @()
$enguqState = 'C:\EdgeLog\enguq_state.json'
# NOISE RESUME (2026-10-09, owner via MANAGER #138: 'pick up where they left off'). EdgeLogNOISE saves its
# open trade (side, size, average price, stop) here in real time; started with AdoptAccountPosition it
# takes back ONLY a position that matches it and re-places the stop. Before that build is compiled the
# file does not exist, so NoiseAdoptRefusal refuses and the per-contract gate holds NOISE as before.
$noiseName  = 'EdgeLogNOISE'
$noiseState = 'C:\EdgeLog\noise_state.json'

# Returns $null when the open position is ENGU-Q's saved trade and safe to adopt,
# otherwise a plain reason why not.
function EnguqAdoptRefusal($posJson) {
  try { $ps = @(($posJson | ConvertFrom-Json).positions) } catch { return "could not read the positions" }
  if ($ps.Count -ne 1) { return "$($ps.Count) open positions (adopt handles exactly one)" }
  $p = $ps[0]
  if ("$($p.account)" -ne $paperAcct) { return "the position is on $($p.account), not the paper account $paperAcct" }
  if ("$($p.side)" -ne 'Long') { return "the position is $($p.side) and ENGU-Q only goes long" }
  if (-not (Test-Path $enguqState)) { return "ENGU-Q has no saved trade file" }
  try { $st = Get-Content $enguqState -Raw | ConvertFrom-Json } catch { return "ENGU-Q's saved trade file is unreadable" }
  if (-not $st.inPos) { return "ENGU-Q's saved trade says flat, so this position is not its own" }
  if ("$($st.instrument)" -ne "$($p.instrument)") { return "saved trade is $($st.instrument) but the position is $($p.instrument)" }
  if ([int]$st.qty -ne [int]$p.qty) { return "saved trade is $($st.qty) contract(s) but the position is $($p.qty)" }
  $ep = [double]$st.ep; $risk = [double]$st.risk; $sl = [double]$st.sl
  if (-not ($ep -gt 0 -and $risk -gt 0 -and $sl -gt 0)) { return "ENGU-Q's saved trade numbers are incomplete" }
  # The account's average price is the FILL; the saved entry is the engine's anchor (the
  # signal close), so they differ by slippage - but never by more than the trade's risk.
  if ([Math]::Abs([double]$p.avg_price - $ep) -gt $risk) { return "position price $($p.avg_price) is nowhere near the saved entry $ep" }
  return $null
}

# Returns $null when this ONE MNQ position is NOISE's own saved trade, otherwise a plain reason.
# Same fields EdgeLogNOISE.RestoreState checks, so the watchdog never starts an adopt the strategy
# would then refuse (and never offers it a position that is not its own).
function NoiseAdoptRefusal($p) {
  if ("$($p.account)" -ne $paperAcct) { return "the position is on $($p.account), not the paper account $paperAcct" }
  if (-not (Test-Path $noiseState)) { return "NOISE has no saved trade file" }
  try { $st = Get-Content $noiseState -Raw | ConvertFrom-Json } catch { return "NOISE's saved trade file is unreadable" }
  if (-not $st.inPos) { return "NOISE's saved trade says flat, so this position is not its own" }
  if ("$($st.instrument)" -ne "$($p.instrument)") { return "saved trade is $($st.instrument) but the position is $($p.instrument)" }
  $side = if ([int]$st.dir -gt 0) { 'Long' } else { 'Short' }
  if ("$($p.side)" -ne $side) { return "saved trade is $side but the position is $($p.side)" }
  if ([int]$st.qty -ne [int]$p.qty) { return "saved trade is $($st.qty) contract(s) but the position is $($p.qty)" }
  if ([Math]::Abs([double]$p.avg_price - [double]$st.avg) -gt 0.125) { return "position price $($p.avg_price) is not the saved trade's $($st.avg)" }
  if (-not ([double]$st.stop -gt 0)) { return "NOISE's saved trade has no stop" }
  return $null
}

# Makes sure ENGU-Q's grid row starts with AdoptAccountPosition. Only possible while the
# strategy is NOT running (the bridge refuses otherwise), which is exactly when this is
# called. Returns $true when the row is (now) set to adopt.
function EnsureEnguqAdopt { return (EnsureAdopt $enguqName) }

# CONNECTION LOSS (2026-10-09, owner via MANAGER #138: 'pick up where they left off'). NinjaTrader's default
# (Recalculate, 10 s, 4 restarts in 5 min) DISABLED both strategies on 10-08 when the price feed flapped 17
# times in 23 s, and NOISE's short then sat unmanaged overnight. Every strategy this script starts must
# start with KeepRunning + a 30 s disconnect delay. Settable only while the strategy is stopped (the bridge
# refuses otherwise) - exactly when this is called. A bridge that cannot set them (an older dll) is logged
# and the strategy is enabled anyway: no worse than before.
$connLoss = [ordered]@{ ConnectionLossHandling = 'KeepRunning'; DisconnectDelaySeconds = '30' }
function EnsureConnLoss($name) {
  try {
    $pj = (Invoke-WebRequest -Uri "$bridge/strategy/params?name=$name" -TimeoutSec 10 -UseBasicParsing).Content | ConvertFrom-Json
    foreach ($k in $connLoss.Keys) {
      $cur = "$(@($pj.base_settings | Where-Object { $_.name -eq $k })[0].value)"
      if ($cur -eq $connLoss[$k]) { continue }
      if ($WhatIf) { Log "[WhatIf] would set $name $k '$cur' -> $($connLoss[$k])"; continue }
      Log "$name $k is '$cur' - setting $($connLoss[$k]) so a feed drop does not switch it off"
      Invoke-WebRequest -Uri "$bridge/strategy/setparam?name=$name&param=$k&value=$($connLoss[$k])" -Method POST -TimeoutSec 10 -UseBasicParsing | Out-Null
    }
    $pj = (Invoke-WebRequest -Uri "$bridge/strategy/params?name=$name" -TimeoutSec 10 -UseBasicParsing).Content | ConvertFrom-Json
    $bad = @($connLoss.Keys | Where-Object { $k = $_; "$(@($pj.base_settings | Where-Object { $_.name -eq $k })[0].value)" -ne $connLoss[$k] })
    if ($bad.Count -gt 0) { Log "WARN: $name connection-loss settings not as wanted ($($bad -join ', ')) - enabling anyway" }
  } catch { Log "WARN: could not read/set $name connection-loss settings: $_ - enabling anyway" }
}

# Sets a stopped strategy's grid row to AdoptAccountPosition (ENGU-Q always; NOISE only when the
# account holds NOISE's own saved trade). Returns $true when the row is (now) set to adopt.
function EnsureAdopt($name) {
  try {
    $pj = (Invoke-WebRequest -Uri "$bridge/strategy/params?name=$name" -TimeoutSec 10 -UseBasicParsing).Content | ConvertFrom-Json
    $sb = "$(@($pj.base_settings | Where-Object { $_.name -eq 'StartBehavior' })[0].value)"
    if ($sb -eq 'AdoptAccountPosition') { return $true }
    if ($WhatIf) { Log "[WhatIf] would set $name StartBehavior $sb -> AdoptAccountPosition"; return $false }
    Log "$name starts with $sb - setting AdoptAccountPosition so its own open trade survives a restart"
    Invoke-WebRequest -Uri "$bridge/strategy/setparam?name=$name&param=StartBehavior&value=AdoptAccountPosition" -Method POST -TimeoutSec 10 -UseBasicParsing | Out-Null
    $pj = (Invoke-WebRequest -Uri "$bridge/strategy/params?name=$name" -TimeoutSec 10 -UseBasicParsing).Content | ConvertFrom-Json
    $sb = "$(@($pj.base_settings | Where-Object { $_.name -eq 'StartBehavior' })[0].value)"
    Log "  $name StartBehavior is now $sb"
    return ($sb -eq 'AdoptAccountPosition')
  } catch { Log "WARN: could not read/set $name StartBehavior: $_"; return $false }
}

# ROLL PAUSE (2026-09-15). tools/nt_rollover.py stops NinjaTrader on purpose to move the
# strategies to the next futures contract (workspace + database are edited while it is
# closed). Relaunching it in the middle of that edit would load half-rolled files, so the
# roll drops C:\EdgeLog\nt_recover.PAUSE for the few minutes it needs. A pause older than
# 30 minutes is treated as left behind by a crashed roll and ignored.
$pausePath = 'C:\EdgeLog\nt_recover.PAUSE'
if (Test-Path $pausePath) {
  $pauseAge = ((Get-Date) - (Get-Item $pausePath).LastWriteTime).TotalMinutes
  if ($pauseAge -lt 30) { Log ('paused by ' + ((Get-Content $pausePath -Raw) -replace '\s+$','') + ' - not touching NinjaTrader'); exit 0 }
  Log ('ignoring a stale pause file ({0:N0} min old)' -f $pauseAge)
}

# NIGHT MODE (2026-10-07, owner: "make it so where it does its final checks and then stops
# automatically after everything is backfilled after market closes and stops auto starting").
# tools/nt_night.py closes NinjaTrader after the end-of-day checks and writes
# C:\EdgeLog\nt_night_mode.json {"active": {"since", "until", ...}}. Until that moment this script
# must not relaunch NinjaTrader or touch it at all - for the WHOLE window, unlike the 30-minute roll
# pause above. The window ends by itself at `until` (05:45 Arizona on the next trading day by
# default; every setting is in api/nt_night_mode.py) and the first pass after that starts NinjaTrader
# exactly as every morning. The desktop switch "NinjaTrader ON now" ends it early. A missing or
# unreadable file means NO night mode: the watchdog keeps working rather than staying off by accident.
$nightPath = 'C:\EdgeLog\nt_night_mode.json'
function NightModeUntil {
  try {
    if (-not (Test-Path $nightPath)) { return $null }
    $nm = Get-Content $nightPath -Raw | ConvertFrom-Json
    if (-not $nm.active -or -not $nm.active.until) { return $null }
    $u = [DateTimeOffset]::Parse("$($nm.active.until)", [Globalization.CultureInfo]::InvariantCulture)
    if ([DateTimeOffset]::Now -lt $u) { return $u }
  } catch {}
  return $null
}
$nightUntil = NightModeUntil
if ($nightUntil) {
  Log ('night mode until {0} - not touching NinjaTrader (desktop switch "NinjaTrader ON now" ends it early)' -f $nightUntil.ToLocalTime().ToString('ddd HH:mm'))
  exit 0
}

function BridgeUp {
  try { $r = Invoke-WebRequest -Uri "$bridge/health" -TimeoutSec 4 -UseBasicParsing; return $r.StatusCode -eq 200 }
  catch { return $false }
}

function Roster {
  try {
    $d = (Invoke-WebRequest -Uri "$bridge/strategies" -TimeoutSec 6 -UseBasicParsing).Content | ConvertFrom-Json
    return @($d.strategies)
  } catch { return @() }
}

function RealtimeNames { (Roster | Where-Object { $_.state -eq 'Realtime' } | ForEach-Object { $_.name }) }

# STARTING UP IS NOT DOWN. NinjaTrader walks a strategy through Transition / DataLoaded /
# Historical / Configure on its way to Realtime, and for ENGU-Q that takes 30-60s because
# it loads a 1380-period EMA on 1-minute bars. Every state here means "busy coming up".
#
# WHY THIS EXISTS (2026-08-26). This script only ever asked "is it Realtime?" and treated
# every other answer as "enable it". The watchdog task runs on a repeating trigger, so a
# strategy that needed 40s to load got re-enabled at ~5s and ~19s intervals, restarting
# its load from scratch every time. It could never finish. The NinjaTrader log showed
# dozens of Disabling/Enabling pairs and nothing else - no error, because nothing had
# gone wrong; the strategy was simply never given time to start.
#
# It got worse than a livelock: the churn left an 'EQ' entry order stuck in CancelPending
# at the broker, and from then on every start attempt died 40s in with "Unable to cancel
# out live orders. Strategy was not started." That took a full NinjaTrader restart to
# clear. So the cost of impatience here is not a slow recovery, it is a dead strategy
# plus a stuck broker order.
function LoadingNames {
  (Roster | Where-Object { $_.state -in @('Transition','DataLoaded','Historical','Configure','Active') } |
    ForEach-Object { $_.name })
}

# ── SYNC CHECK ─────────────────────────────────────────────────────────────────────
# "Realtime" is not the same as "working". ENGU-Q sat Realtime for a full day holding a
# position the account never had -- inherited from replayed history -- and therefore
# placed no orders at all. Nothing alerted, because every check only asked whether the
# strategy was running. Strategies now start flat by design, so a strategy claiming a
# position the account does not hold means they have drifted apart: either it inherited
# a ghost again, or a real fill went unrecorded. Both are real-money problems, and both
# are invisible unless something explicitly compares the two sides.
function SyncProblems {
  # THE INVARIANT: for each instrument, the strategies positions must ADD UP to what the
  # account holds. The first version compared each strategy against the account on its own,
  # which is only right while one strategy trades an instrument. ENGU-Q and ORB230 both
  # trade NQ on this account, so the account shows their NET -- ENGU-Q long 1 while ORB230
  # is short 1 nets to flat, and the old check would have called both of them broken.
  # Summing catches the real fault (a strategy holding something the account never got, or
  # a fill nobody recorded) without inventing one every time two strategies disagree.
  $out = @()
  try {
    $acctJson = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json
    $acct = @{}
    foreach ($p in @($acctJson.positions)) {
      $q = [int]$p.qty; if ("$($p.side)" -match "Short") { $q = -$q }
      $acct["$($p.instrument)"] = ([int]$acct["$($p.instrument)"]) + $q
    }
    $strat = @{}
    foreach ($st in (Roster)) {
      $pos = "$($st.position)"; $inst = "$($st.instrument)"
      if (-not $inst) { continue }
      $q = 0
      if ($pos -match "^(Long|Short)\s+(\d+)") {
        $q = [int]$Matches[2]; if ($Matches[1] -eq "Short") { $q = -$q }
      }
      $strat[$inst] = ([int]$strat[$inst]) + $q
    }
    foreach ($inst in @($strat.Keys + $acct.Keys | Select-Object -Unique)) {
      $sSum = [int]$strat[$inst]; $aSum = [int]$acct[$inst]
      if ($sSum -ne $aSum) {
        $out += "$inst : strategies add up to $sSum but the account holds $aSum"
      }
    }
  } catch { }
  return $out
}
# Top-level window titles belonging to the NinjaTrader process, read from OUTSIDE the app.
# Needed because a modal raised during startup blocks the very UI thread the bridge would
# have to use to report it -- so the app cannot describe its own blockage.
Add-Type @"
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
public class NtWin {
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
  delegate bool EnumProc(IntPtr h, IntPtr l);
  public static List<string> Titles(int wantPid) {
    var outp = new List<string>();
    EnumWindows((h, l) => {
      int pid; GetWindowThreadProcessId(h, out pid);
      if (pid == wantPid && IsWindowVisible(h)) {
        var sb = new StringBuilder(512); GetWindowText(h, sb, 512);
        var t = sb.ToString().Trim();
        if (t.Length > 0) outp.Add(t);
      }
      return true;
    }, IntPtr.Zero);
    return outp;
  }
}
"@ -ErrorAction SilentlyContinue

function NtWindowTitles {
  try {
    $p = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)
    if ($p.Count -eq 0) { return @() }
    return @([NtWin]::Titles($p[0].Id))
  } catch { return @() }
}
# ── PROACTIVE RECYCLE ──────────────────────────────────────────────────────────────
# NinjaTrader grows through a session -- 0.8 GB fresh, 3.4 GB by the time it froze on
# both 2026-08-18 and 08-19 -- and when it freezes it takes the bridge with it and stops
# trading until something kills it. That growth is inside NinjaTrader; we cannot fix it.
# What we can do is stop it becoming an outage: restart it on OUR schedule, while the
# account is flat and nothing is at stake, instead of waiting for it to seize mid-session.
# Only ever when FLAT -- a restart on top of an open position is survivable but is not
# something to do for housekeeping.
$RecycleGB = 2.5
function MaybeRecycle {
  try {
    $p = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)
    if ($p.Count -eq 0) { return $false }
    $gb = [math]::Round(($p | Measure-Object WorkingSet64 -Sum).Sum / 1GB, 2)
    if ($gb -lt $RecycleGB) { return $false }
    if (-not (BridgeUp)) { return $false }        # already broken; the hung path handles it
    $pos = ""
    try { $pos = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content } catch { return $false }
    if ($pos -notmatch '"positions"\s*:\s*\[\s*\]') {
      Log "NinjaTrader is at $gb GB (recycle threshold $RecycleGB) but a position is OPEN - leaving it alone"
      return $false
    }
    Log "NinjaTrader is at $gb GB and the account is flat - recycling it before it seizes"
    foreach ($q in $p) { try { Stop-Process -Id $q.Id -Force -ErrorAction Stop } catch {} }
    Start-Sleep -Seconds 8
    return $true
  } catch { return $false }
}

# ── STALE-DATA RESTART (owner 2026-09-21: "build the stale data restart") ─────────────
# "Realtime" is not "receiving bars". After a connection drop NinjaTrader can come back
# with every strategy still Realtime while its market data never resumes - the 10-second
# export (C:\EdgeLog\ohlc\NQ_10s.csv) simply stops growing, and the check above calls it
# healthy all day. On 2026-09-15 and 09-18 a restart was the only thing that revived it.
# So: while CME is open, if that file has not been written for $StaleMin minutes and
# the account is FLAT, restart NinjaTrader and let the login path below bring it back.
# Guards: never with a position or working order; never within $StaleMin of a launch;
# at most one restart per 20 minutes and $StaleMaxPerDay per day (a holiday or a feed
# that is genuinely down would otherwise restart it all day).
# Tuned 2026-09-22 (owner: "its restarted 3 time on me this morning"): 8 min / 20 min apart /
# 6 a day restarted too eagerly - a restart can take a while to get the feed flowing again.
$StaleMin = 12
$StaleGapMin = 30
$StaleMaxPerDay = 3
$staleState = 'C:\EdgeLog\nt_stale_restart.json'
$tenSecFile = 'C:\EdgeLog\ohlc\NQ_10s.csv'
function InCmeSession {
  $et = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), 'Eastern Standard Time')
  $m = $et.Hour * 60 + $et.Minute
  switch ($et.DayOfWeek) {
    'Saturday' { return $false }
    'Sunday'   { return ($m -ge (18 * 60 + 15)) }
    'Friday'   { if ($m -ge 17 * 60) { return $false } }
  }
  # the 17:00-18:00 daily halt, plus 15 minutes for the reopen to print bars
  if ($m -ge 17 * 60 -and $m -lt (18 * 60 + 15)) { return $false }
  return $true
}
function MaybeStaleRestart {
  try {
    if (-not (InCmeSession)) { return $false }
    if (-not (Test-Path $tenSecFile)) { return $false }
    # Age of the NEWEST BAR in the file, not the file's modified time: the bar is what the
    # strategies and the gate actually consume.
    $age = ((Get-Date) - (Get-Item $tenSecFile).LastWriteTime).TotalMinutes
    try {
      $tailLine = (Get-Content $tenSecFile -Tail 1).Trim()
      $lastBar = [DateTimeOffset]::FromUnixTimeSeconds([long][double]($tailLine.Split(',')[0])).LocalDateTime
      # take the FRESHER of the two readings - only restart when both say stale
      $age = [Math]::Min($age, ((Get-Date) - $lastBar).TotalMinutes)
    } catch {}
    # NO-TICKS counts as stale too (2026-10-02, owner: the PC is put to sleep at night on
    # purpose). When it wakes with NinjaTrader still running, bars keep closing but carry no
    # trade ticks (rt=3, no buy/sell split) until NinjaTrader is restarted - on 10-02 that was
    # 01:00-12:30 ET. A restart reloads the charts with Tick Replay, which rebuilds the missed
    # bars WITH buy/sell (replay sidecar) for tools/repair_10s_from_replay.py to merge back.
    # Rule: of the traded bars in the last 15 minutes (at least 30), 80% or more are rt=3.
    $noTick = $false
    try {
      $cut = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - 900
      $traded = 0; $blind = 0
      foreach ($ln in @(Get-Content $tenSecFile -Tail 120)) {
        $c = $ln.Split(',')
        if ($c.Count -lt 11) { continue }
        $t = 0.0; if (-not [double]::TryParse($c[0], [ref]$t) -or $t -lt $cut) { continue }
        if ([double]$c[5] -le 0) { continue }
        $traded++
        if ($c[10].Trim() -eq '3') { $blind++ }
      }
      $noTick = ($traded -ge 30 -and $blind -ge 0.8 * $traded)
      if ($noTick) { $age = [Math]::Max($age, $StaleMin) }
    } catch {}
    if ($age -lt $StaleMin) { return $false }
    $p = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)
    if ($p.Count -eq 0) { return $false }
    if (((Get-Date) - $p[0].StartTime).TotalMinutes -lt $StaleMin) { return $false }   # still warming up
    $today = (Get-Date).ToString('yyyy-MM-dd'); $last = $null; $count = 0
    if (Test-Path $staleState) {
      try { $j = Get-Content $staleState -Raw | ConvertFrom-Json
            if ($j.day -eq $today) { $count = [int]$j.count }
            if ($j.last) { $last = [datetime]$j.last } } catch {}
    }
    if ($last -and ((Get-Date) - $last).TotalMinutes -lt $StaleGapMin) { return $false }
    if ($count -ge $StaleMaxPerDay) {
      Log ("10s data stale {0:N0} min, but NinjaTrader was already restarted {1}x today for this - not again (check the feed by hand)" -f $age, $count)
      return $false
    }
    $pos = ''; $ord = ''; $rost = @()
    try {
      $pos = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content
      $ord = (Invoke-WebRequest -Uri "$bridge/orders" -TimeoutSec 8 -UseBasicParsing).Content
      $rost = @(Roster)
    } catch { return $false }
    $held = @($rost | Where-Object { "$($_.position)" -match '^(Long|Short)' })
    if ($pos -notmatch '"positions"\s*:\s*\[\s*\]' -or $ord -notmatch '"orders"\s*:\s*\[\s*\]' -or $held.Count -gt 0) {
      Log ("10s data stale {0:N0} min but a position or working order is OPEN - leaving NinjaTrader alone" -f $age)
      return $false
    }
    if ($noTick) {
      Log ("10s NQ bars are arriving with NO trade ticks ({0} of {1} in the last 15 min) and the account is flat - restarting NinjaTrader so Tick Replay rebuilds them (restart {2} today)" -f $blind, $traded, ($count + 1))
    } else {
      Log ("10s NQ data has not updated for {0:N0} min while the market is open and the account is flat - restarting NinjaTrader to revive the feed (restart {1} today)" -f $age, ($count + 1))
    }
    @{ day = $today; count = $count + 1; last = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content $staleState -Encoding utf8
    try { Invoke-WebRequest -Uri "$bridge/shutdown" -Method POST -TimeoutSec 8 -UseBasicParsing | Out-Null } catch {}
    $t0 = Get-Date
    while ((Get-Process NinjaTrader -ErrorAction SilentlyContinue) -and ((Get-Date) - $t0).TotalSeconds -lt 45) { Start-Sleep -Seconds 3 }
    foreach ($q in @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)) { try { Stop-Process -Id $q.Id -Force -ErrorAction Stop } catch {} }
    Start-Sleep -Seconds 8
    return $true
  } catch { return $false }
}

# EMPTY TICK REPLAY -> ONE RETRY (2026-10-05). After the PC slept 23:43-08:56 ET, NinjaTrader (hung
# through the sleep) was killed and relaunched at 09:06 ET, and its 10s charts loaded NO historical bars
# ('replay sidecar: no historical bars'): the night arrived as live bars without ticks and the replay that
# rebuilds them had nothing to give. A fresh start normally loads 3 days with Tick Replay (10-03: 24,591
# bars, all with ticks). So: if the CURRENT NinjaTrader process's exporter logged an empty replay, the
# account is flat with no working orders, it is outside the 09:25-16:05 ET cash session and this has not
# been tried today, restart it once.
$replayState = 'C:\EdgeLog\nt_replay_retry.json'
$repairState = 'C:\EdgeLog\nt_replay_repair.json'
function ReplayLineSinceStart($sym, $since) {
  $lp = "C:\EdgeLog\ohlc\_export_$sym.log"
  if (-not (Test-Path $lp)) { return $null }
  $last = $null
  foreach ($ln in @(Get-Content $lp -Tail 60)) {
    if ($ln -notmatch 'replay sidecar') { continue }
    $t = $null; try { $t = [datetime]::ParseExact($ln.Substring(0, 19), 'yyyy-MM-dd HH:mm:ss', $null) } catch { continue }
    if ($t -ge $since) { $last = $ln }
  }
  return $last
}
# OFF SWITCH (2026-10-05): the 13:05 retry restarted NinjaTrader as designed, but the fresh start again
# loaded NO historical bars into the Tick Replay charts (every fresh start since 10-04 15:05 does this;
# the ticks ARE in NT's local tick cache, cause not found yet). A restart that cannot help is only risk,
# so while C:\EdgeLog\nt_replay_retry.OFF exists the retry is skipped. Delete the file to re-arm it.
function MaybeReplayRetry {
  if (Test-Path 'C:\EdgeLog\nt_replay_retry.OFF') { return $false }
  try {
    $p = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)
    if ($p.Count -eq 0) { return $false }
    $since = $p[0].StartTime
    $bad = @()
    foreach ($s in 'NQ', 'ES') {
      $ln = ReplayLineSinceStart $s $since
      if ($ln -and $ln -match 'no historical bars|ZERO ticks') { $bad += $s }
    }
    if ($bad.Count -eq 0) { return $false }
    $et = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), 'Eastern Standard Time')
    $m = $et.Hour * 60 + $et.Minute
    if ($m -ge (9 * 60 + 25) -and $m -lt (16 * 60 + 5) -and $et.DayOfWeek -notin 'Saturday', 'Sunday') {
      Log "Tick Replay came back EMPTY for $($bad -join '/') but it is the cash session - not restarting now"
      return $false
    }
    $today = (Get-Date).ToString('yyyy-MM-dd')
    if (Test-Path $replayState) {
      try { if ((Get-Content $replayState -Raw | ConvertFrom-Json).day -eq $today) { return $false } } catch {}
    }
    $pos = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content
    $ord = (Invoke-WebRequest -Uri "$bridge/orders" -TimeoutSec 8 -UseBasicParsing).Content
    if ($pos -notmatch '"positions"\s*:\s*\[\s*\]' -or $ord -notmatch '"orders"\s*:\s*\[\s*\]') {
      Log "Tick Replay came back EMPTY for $($bad -join '/') but a position or order is open - not restarting"
      return $false
    }
    Log "Tick Replay came back EMPTY for $($bad -join '/') (the night's bars have no buy/sell) - restarting NinjaTrader once so it reloads them"
    @{ day = $today; at = (Get-Date).ToString('s'); syms = $bad } | ConvertTo-Json | Set-Content $replayState -Encoding utf8
    # force-kill: flat here, and a kill never runs a clean disable that could cancel anything
    foreach ($q in $p) { try { Stop-Process -Id $q.Id -Force -ErrorAction Stop } catch {} }
    Start-Sleep -Seconds 8
    return $true
  } catch { return $false }
}
# When a new replay sidecar appears, merge it into the 10s files (tools/repair_10s_from_replay.py:
# rewrites no-tick rows, inserts missing bars, never deletes, atomic with a backup). Idempotent.
function MaybeRepair {
  try {
    $newest = @(Get-ChildItem 'C:\EdgeLog\ohlc\replay' -Filter '*_replay.csv' -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime -Descending)[0]
    if (-not $newest) { return }
    $done = $null
    if (Test-Path $repairState) { try { $done = [datetime](Get-Content $repairState -Raw | ConvertFrom-Json).sidecar } catch {} }
    if ($done -and $newest.LastWriteTime -le $done) { return }
    Log "new Tick Replay file ($($newest.Name), $($newest.LastWriteTime)) - merging it into the 10s files"
    $repo = Split-Path -Parent (Split-Path -Parent $cli)
    & $py (Join-Path $repo 'tools\repair_10s_from_replay.py') 2>&1 | ForEach-Object { Log "  [repair] $_" }
    @{ sidecar = $newest.LastWriteTime.ToString('s'); at = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content $repairState -Encoding utf8
  } catch { Log "WARN: repair step failed: $_" }
}

# ONE pass at a time. The watchdog task, the night-mode ON switch and hand runs each start a pass; on 2026-10-16
# (13:15-13:24) two or three overlapped, launched two NinjaTraders at once (one died on 'Assertion Failed') and
# killed each other's half-started instance as 'hung'. A second pass now just leaves.
$script:recoverMutex = New-Object System.Threading.Mutex($false, 'Global\EdgeLogNtRecover')
$gotMutex = $false
try { $gotMutex = $script:recoverMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $gotMutex = $true }
if (-not $gotMutex) { Log "another recover pass is already running - this one exits without touching anything"; exit 0 }

Log "=== recover start (WhatIf=$WhatIf) ==="

# ── TIME ZONE CHECK (2026-12-24) ────────────────────────────────────────────────────
# On 2026-12-21 Windows went to Pacific time six seconds after the PC woke (13:37:23 UTC), this script started
# NinjaTrader 55 s later, and at 15:10 UTC NOISE sold on bars read an hour off. The PC had been back on Arizona
# time for half an hour by then: NinjaTrader keeps the zone it was STARTED with. So two questions, not one:
#   before a start:        is the PC on Arizona time?
#   before a switch-on:    the same, and was NinjaTrader started on Arizona time? The start is noted in $zoneStart;
#                          for a start nobody noted, a zone change in the Windows log after it counts as wrong.
# By id, not by "7 hours": Denver has the same hours in winter. A zone that cannot be read counts as wrong.
# OFF until the owner's yes. The first word of $zoneSwitch is HOLD = hold back; anything else or no file = log lines and
# a note, and the pass goes on as ever. No phone: that is a separate yes. Strategies that run are left alone.
$zoneWant   = 'US Mountain Standard Time'
$zoneSwitch = 'C:\EdgeLog\nt_zone_check.txt'
$zoneStart  = 'C:\EdgeLog\nt_start_zone.json'
$zoneMark   = 'C:\EdgeLog\nt_zone_alert.json'
$zoneSnap   = 'C:\EdgeLog\nt_last_positions.json'   # tools/nt_stranded_guard.py: the account as last seen, every 20 s
$zoneInbox  = Join-Path (Split-Path -Parent $cli) 'chat_inbox.py'

function ZoneHolds {
  try { return ("$(Get-Content $zoneSwitch -TotalCount 1 -ErrorAction Stop)".Trim() -split '\s+')[0] -eq 'HOLD' } catch { return $false }
}
function ZoneNow {
  try {
    $k = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\TimeZoneInformation' -ErrorAction Stop
    return ("$($k.TimeZoneKeyName)" -split "`0")[0].Trim()
  } catch { return '' }
}
function UnixSec([datetime]$t) { return [math]::Round(($t.ToUniversalTime() - [datetime]::new(1970, 1, 1, 0, 0, 0, [DateTimeKind]::Utc)).TotalSeconds, 1) }
function NtStarted {
  $p = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue | Sort-Object StartTime)
  if ($p.Count -eq 0) { return $null }
  return $p[0].StartTime
}
# Right after a start. Only for a process this pass started; the zone must be the same before and after.
function SaveStartZone($before, $since) {
  try {
    $t = NtStarted
    if (-not $t -or (UnixSec $t) -lt ((UnixSec $since) - 2)) { return }
    $z = if ((ZoneNow) -eq $before) { $before } else { "changed during the start (first '$before')" }
    @{ started = (UnixSec $t); zone = $z } | ConvertTo-Json | Set-Content $zoneStart -Encoding utf8
  } catch { Log "WARN: NinjaTrader's start zone was not noted: $($_.Exception.Message)" }
}
# $null = NinjaTrader was started on Arizona time, otherwise the reason why not.
function StartZoneProblem {
  $t = NtStarted
  if (-not $t) { return "NinjaTrader's start time cannot be read" }
  $n = $null
  try { $n = Get-Content $zoneStart -Raw -ErrorAction Stop | ConvertFrom-Json } catch {}
  if ($n -and [math]::Abs([double]$n.started - (UnixSec $t)) -lt 2) {
    if ("$($n.zone)" -eq $zoneWant) { return $null }
    return "NinjaTrader was started in the zone '$($n.zone)' and keeps it"
  }
  try {
    $e = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 22; StartTime = $t } -ErrorAction Stop)
    if ($e.Count -eq 0) { return $null }
    return "the PC's time zone changed after NinjaTrader's start and nobody noted the zone it started in"
  } catch {
    if ("$($_.FullyQualifiedErrorId)" -like 'NoMatchingEventsFound*') { return $null }
    return "NinjaTrader's start zone is unknown: no note, and the Windows log cannot be read"
  }
}
function ZoneProblem($what) {
  $z = ZoneNow
  if (-not $z) { return "the PC's time zone cannot be read" }
  if ($z -ne $zoneWant) { return "the PC is on '$z', not on '$zoneWant'" }
  if ($what -eq 'start') { return $null }
  return (StartZoneProblem)
}
# Open trades of the paper account without a working stop, as text. NinjaTrader's simulator keeps its stops only while
# it runs, so with the bridge down every trade of the last snapshot is one. An order list that cannot be read is said so.
function ZoneBareTrades {
  $ps = @(); $ord = $null; $seen = ''
  if (BridgeUp) {
    $ps = @(((Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json).positions)
    try {     # no list, or a list marked partial = cannot tell (the position guard's rule)
      $o = (Invoke-WebRequest -Uri "$bridge/orders" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json
      if ($o.PSObject.Properties['orders'] -and $null -ne $o.orders -and -not $o.partial -and -not $o.errors -and -not $o.error) { $ord = @($o.orders) }
    } catch {}
  } else {
    if (-not (Get-Process NinjaTrader -ErrorAction SilentlyContinue)) { $ord = @() }     # it runs but does not answer: its stops may be there
    try {
      $j = Get-Content $zoneSnap -Raw -ErrorAction Stop | ConvertFrom-Json
      $ps = @($j.positions)
      if ($j.saved) { $seen = ' (last seen ' + [datetime]::new(1970, 1, 1, 0, 0, 0, [DateTimeKind]::Utc).AddSeconds([double]$j.saved).AddHours(-7).ToString('d MMM HH:mm') + ' Arizona)' }
    } catch {}
  }
  foreach ($p in $ps) {
    if (-not $p -or "$($p.account)" -ne $paperAcct) { continue }
    $want = if ("$($p.side)" -eq 'Long') { '^sell' } else { '^buy' }
    $stop = @($ord | Where-Object { $_ -and "$($_.account)" -eq $paperAcct -and "$($_.instrument)" -eq "$($p.instrument)" -and
      "$($_.action)" -match $want -and "$($_.type)" -match 'stop' -and
      "$($_.state)" -match '^(Accepted|Working|Submitted|ChangeSubmitted|TriggerPending)$' -and
      ([int]$_.qty - [int]$_.filled) -ge [int]$p.qty })
    $t = "$($p.side) $($p.qty) $($p.instrument) @ $($p.avg_price)$seen"
    if ($null -eq $ord) { "$t (orders cannot be read: look whether its stop is there)" } elseif ($stop.Count -eq 0) { "$t WITHOUT A STOP" }
  }
}
# Notes to MANAGER's inbox: once a day for each problem (the PC's zone / the zone NinjaTrader was started in) and mode, and
# with the check on once more when an open trade without a stop turns up (off: the first note is the only one). At once with such a trade, and at once when nothing is held back;
# otherwise when the next pass still sees it (Windows may be in the middle of a change).
function ZoneAlert($why, $what, $hold) {
  $ErrorActionPreference = 'Continue'       # a word on stderr must not end the pass
  $now = UnixSec (Get-Date)
  $pcWrong = (ZoneNow) -ne $zoneWant
  $kind = "$(if ($pcWrong) { 'pc' } else { 'start' })|$(if ($hold) { 'hold' } else { 'off' })|"
  $day = [datetime]::UtcNow.AddHours(-7).ToString('yyyy-MM-dd')
  $m = $null
  try { $m = Get-Content $zoneMark -Raw -ErrorAction Stop | ConvertFrom-Json } catch {}
  $first = $now; $said = @()
  if ($m) {
    if (($now - [double]$m.last) -lt 600) { $first = [double]$m.first }
    if ("$($m.day)" -eq $day) { $said = @($m.said | Where-Object { $_ }) }
  }
  if (-not $hold -and @($said | Where-Object { $_.StartsWith($kind) }).Count) { return }      # off and told: ask NinjaTrader nothing
  $bare = @()
  try { $bare = @(ZoneBareTrades | Where-Object { $_ }) } catch { Log "  open trades could not be read for the note: $($_.Exception.Message)" }
  $naked = @($bare | Where-Object { $_ -like '*WITHOUT A STOP*' }).Count                   # a stop nobody can judge (2) does not use up this note (3)
  $level = if ($naked) { 3 } elseif ($bare.Count -gt 0) { 2 } elseif (-not $hold -or ($now - $first) -ge 150) { 1 } else { 0 }
  $send = $level -gt 0 -and -not @($level..3 | Where-Object { $said -contains "$kind$_" }).Count
  $mark = { param($n) @{ day = $day; first = $first; last = $now; said = @($n) } | ConvertTo-Json | Set-Content $zoneMark -Encoding utf8 -ErrorAction Stop }
  & $mark $(if ($send) { $said + "$kind$level" } else { $said })     # saved first: without it nothing is sent, so it cannot repeat every pass
  if (-not $send) { return }
  $msg = "NinjaTrader watchdog, TIME ZONE: $why. "
  $msg += if ($hold) { if ($what -eq 'start' -and (Get-Process NinjaTrader -ErrorAction SilentlyContinue)) { 'NinjaTrader runs but does not answer; it is left alone, not restarted. ' }
                        elseif ($what -eq 'start') { 'NinjaTrader is NOT started, nothing trades until this is put right. ' }
                        else { 'What is off stays off until this is put right; a strategy that runs is left running, on bars that may be read hours off. ' } }
          else { 'Noted only: the check is off until the owner says yes, so NinjaTrader and the strategies are started as ever. ' }
  if ($bare.Count -gt 0) { $msg += "OPEN TRADE: $($bare -join '; '). Nobody looks after it while its strategy is off, except the position guard while NinjaTrader runs (100 points against, or 13:55). " }
  $msg += if ($pcWrong -and -not $hold) { "To do: set the PC to Arizona time (Settings, Time and language, Date and time), $(if (-not (NtStarted) -or (StartZoneProblem)) { "THEN close NinjaTrader once: it was or will be started in the wrong zone and keeps it until it is closed (the stop of an open trade is gone until it runs again); the watchdog starts it again within 3 minutes." } else { "NinjaTrader itself was started in the right zone, leave it open." })" }
          elseif ($pcWrong) { "To do: set the PC to Arizona time (Settings, Time and language, Date and time), do not start NinjaTrader by hand; the watchdog looks again every 3 minutes." }
          else { 'To do: close NinjaTrader once by hand, nobody else does it (the stop of an open trade is gone until it runs again); the watchdog then starts it again in the right zone within 3 minutes.' }
  $msg = $msg -replace '"', "'"
  $rc = 1
  try { & $py $zoneInbox post --from NT-CONNPOLL MANAGER $msg 2>&1 | Out-Null; $rc = $LASTEXITCODE } catch {}
  if ($rc -ne 0) { & $mark $said; Log "  the note to MANAGER did not go out (exit $rc) - tried again next pass"; return }
  Log '  noted in MANAGER''s inbox'
}
# $true = hold back now. Never throws: the check itself must not be what keeps NinjaTrader down while it is off.
function ZoneHold($what) {
  $why = $null; $hold = ZoneHolds
  try { $why = ZoneProblem $what } catch { $why = "the time zone check failed ($($_.Exception.Message))" }
  if (-not $why) { return $false }
  $act = if ($what -eq 'start') { 'not starting NinjaTrader' } else { 'not switching any strategy on' }
  if ($hold) { Log "TIME ZONE: $why - $act" } else { Log "TIME ZONE (noted only, the check is off): $why - would have held back: $act" }
  try { ZoneAlert $why $what $hold | Out-Null } catch { Log "  the zone note failed: $($_.Exception.Message)" }
  return $hold
}
# A restart that the start check would then refuse is not made.
function ZoneNoRestart {
  if (-not (ZoneHolds)) { return $false }
  $why = ZoneProblem 'start'
  if ($why) { Log "TIME ZONE: $why - NinjaTrader runs, so it is left running and not restarted for housekeeping"; return $true }
  return $false
}

# Used by the switch-on loop, and with an empty list, where nothing else would notice that no chart is loading.
$dialogTitle = "^(Warning|Error|Assertion|Confirm|Information|Attention)"
function ClearDialog {
  # A MODAL DIALOG blocks the workspace from loading, so the charts never appear and
  # every enable answers "no reachable instance" forever. On 2026-08-19 a monitor-layout
  # prompt ("windows outside the viewable range, reposition to the primary monitor?")
  # held everything up while this logged the same 404 over and over.
  # The bridge cannot see such a dialog -- it is raised before NinjaTraders UI is up,
  # so the in-process window walk returns nothing. Enumerate NinjaTraders top-level
  # windows from OUTSIDE the app instead, and say what is on screen: only a person can
  # answer a dialog, and they need to be told rather than left guessing.
  # MATCH DIALOGS, do not exclude known windows. The first version treated anything that
  # was not a Control Center / Chart / Editor / Analyzer as a blocking dialog, and
  # promptly aborted a healthy recovery because a SuperDOM was open (2026-08-19). A
  # normal window is not a dialog; only look for titles NinjaTrader uses for modals.
  $titles = @(NtWindowTitles)
  $blocking = @($titles | Where-Object { $_ -and $_ -match $dialogTitle })
  if ($blocking.Count -gt 0) {
    Log "A DIALOG IS BLOCKING NINJATRADER:"
    foreach ($t in $blocking) { Log "  window: $t" }
    # A modal dialog stops the charts loading, so nothing can be enabled until it is
    # answered -- and at 1am nobody is going to answer it. Waiting for a human turned a
    # transient network blip into an open-ended outage on 2026-08-20. Restarting clears
    # the dialog, so do that instead of asking.
    # If the account is holding something, refuse: its protective stop is GTC and rests
    # at the broker, so the position stays covered, and the open-position gate further
    # down will alert rather than quietly re-enabling into a mismatch.
    $posNow = ""
    try { $posNow = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 6 -UseBasicParsing).Content } catch {}
    if ($posNow -and $posNow -notmatch '"positions"\s*:\s*\[\s*\]') {
      Log "a position is OPEN - not restarting to clear a dialog. This one needs a person."
      Log "  $posNow"
      exit 5
    }
    Log "account is flat (or unreachable) - restarting NinjaTrader to clear it"
    foreach ($q in @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)) {
      try { Stop-Process -Id $q.Id -Force -ErrorAction Stop } catch {}
    }
    Start-Sleep -Seconds 8
    Log "restarted - the next pass will bring everything back up"
    exit 5
  }
}
# Only on a real answer: a window can hold up the bridge too, and "no answer" is neither "nothing runs" nor "flat".
function ClearDialogWhenIdle {
  if ($expected.Count -gt 0) { return }
  $t = @(NtWindowTitles | Where-Object { $_ -and $_ -match $dialogTitle })
  if ($t.Count -eq 0) { return }
  try {
    $st = (Invoke-WebRequest -Uri "$bridge/strategies" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json
    $po = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content
    if ($null -eq $st.strategies -or "$po" -notmatch '"positions"\s*:\s*\[') { throw 'unexpected answer' }
  } catch {
    Log "A DIALOG IS BLOCKING NINJATRADER: $($t -join ' | ')"
    Log "the bridge does not say what runs ($($_.Exception.Message)) - NinjaTrader is left alone. This one needs a person."
    exit 5
  }
  if (@($st.strategies | Where-Object { $_ -and $_.state -eq 'Realtime' }).Count -gt 0) { return }
  if ("$po" -notmatch '"positions"\s*:\s*\[\s*\]') { return }      # an open trade: the STOP lines say it
  ClearDialog
}
# A lost list: say it in the words the phone note listens to. A name that runs is fine.
function LostListEnd {
  if (-not $listLost) { return }
  $down = @($offList | Where-Object { @(RealtimeNames) -notcontains $_ })
  if ($down.Count -gt 0) { Log "INCOMPLETE: still not Realtime -> $($down -join ', ')"; exit 1 }
}

# ── 0. re-dial lost connections (2026-11-06) ───────────────────────────────────────
# On 11-06 09:24:58 both Live and Simulation went ConnectionLost in a latency burst. The strategies kept
# running (KeepRunning/30 s), so step 1 below said 'healthy' while nothing re-dialed Live; step 3 only ever
# dials Simulation and only on the not-healthy path. This step runs BEFORE the healthy check: for each of
# $reconnNames whose status is ConnectionLost or Disconnected, POST /connect (the same act as clicking the
# saved name in NinjaTrader's Connections menu - no credentials pass through here) and wait up to 20 s.
# The owner can leave a connection down on purpose: create C:\EdgeLog\NO_AUTO_RECONNECT_<NAME> (upper-case
# name, e.g. NO_AUTO_RECONNECT_LIVE) and that name is skipped and logged. Read-only on everything else; a
# bridge that cannot answer /connections (older dll, NinjaTrader down) is logged and the pass goes on as before.
# tools/nt_conn_poll.ps1 runs the same check every 20 s between watchdog passes.
$reconnNames = @('Live', 'Simulation')
$reconnLost  = @('ConnectionLost', 'Disconnected')
function ConnStatus($name) {
  try {
    $d = (Invoke-WebRequest -Uri "$bridge/connections" -TimeoutSec 6 -UseBasicParsing).Content | ConvertFrom-Json
    $c = @($d.connections | Where-Object { $_.name -eq $name })
    if ($c.Count -eq 0) { return $null }
    return "$($c[0].status)"
  } catch { return $null }
}
function ReconnectLost {
  foreach ($n in $reconnNames) {
    $st = ConnStatus $n
    if ($null -eq $st) { Log "connection '$n': not reported by the bridge - skipped"; continue }
    if ($reconnLost -notcontains $st) { continue }
    $opt = "C:\EdgeLog\NO_AUTO_RECONNECT_$($n.ToUpper())"
    if (Test-Path $opt) { Log "connection '$n' is $st but $opt exists - left alone on purpose"; continue }
    if ($WhatIf) { Log "[WhatIf] connection '$n' is $st - would re-dial it"; continue }
    Log "connection '$n' is $st - re-dialing..."
    try { & $py $cli connect --name $n 2>&1 | ForEach-Object { Log "  [connect $n] $_" } } catch { Log "  [connect $n] failed: $($_.Exception.Message)" }
    $t0 = Get-Date; $st2 = $st
    while (((Get-Date) - $t0).TotalSeconds -lt 20) {
      Start-Sleep -Seconds 2
      $st2 = ConnStatus $n
      if ($st2 -eq 'Connected') { break }
    }
    $took = [int]((Get-Date) - $t0).TotalSeconds
    if ($st2 -eq 'Connected') { Log "connection '$n' is Connected again after ${took}s" }
    else { Log "connection '$n' is still '$st2' after ${took}s - the next pass (or nt_conn_poll) tries again" }
  }
}
if (BridgeUp) { ReconnectLost }

# With a shortened list "nothing is missing" is also true when NinjaTrader says nothing at all. So the good words
# (healthy, RECOVERED) need a real answer about the strategies and about the account; no answer = said, never healthy.
function NoAnswer {
  if ($offList.Count -eq 0) { return $false }
  try {
    $a = (Invoke-WebRequest -Uri "$bridge/strategies" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json
    $b = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content
    if ($null -ne $a.strategies -and "$b" -match '"positions"\s*:\s*\[') { return $false }
  } catch { }
  # "bridge unreachable" at the start of the line: tools/nt_incomplete_alert.py counts it as down and rings when it stays so
  Log "bridge unreachable for the strategies or the trades: no answer - nothing touched, the next pass looks again"
  return $true
}

# ── 1. already healthy? ────────────────────────────────────────────────────────────
if (BridgeUp) {
  $live = @(RealtimeNames)
  $missing = @($expected | Where-Object { $live -notcontains $_ })
  if ($missing.Count -eq 0) {
    $sync = @(SyncProblems)
    # a trade on the contract of a strategy that is off by the list: "running, but" would be untrue
    $offRoots = @($offList | Where-Object { $live -notcontains $_ } | ForEach-Object { $stratRoot[$_] })
    $bare = @($sync | Where-Object { $_ -notmatch 'the account holds 0$' -and $offRoots -contains ("$_" -split ' ')[0] })
    if ($bare.Count -gt 0) {
      Log "STOP: the account is holding a position while strategies are down:"
      # the whole answer on one line: api/nt_held_back.py makes the board's banner from it
      try { Log "  $((Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content)" } catch { }
      foreach ($m in $bare) { Log "  $m" }
      Log "  not on the list: $($offList -join ', ')"
      exit 3
    }
    if ($sync.Count -gt 0) {
      Log "OUT OF SYNC - running, but not trading what you think:"
      foreach ($m in $sync) { Log "  $m" }
      Log "A strategy holding a position the account does not have will not open new trades."
      exit 4
    }
    if (-not $WhatIf) { ClearDialogWhenIdle }
    if (NoAnswer) { exit 1 }
    LostListEnd
    $zoneKeep = (-not $WhatIf) -and (ZoneNoRestart)
    # a restart for upkeep would switch off for good what runs without standing on the list: then no such restart
    $offRuns = @(@(RealtimeNames) + $live | Where-Object { $_ -and $expected -notcontains $_ } | Select-Object -Unique)
    if ($offRuns.Count -gt 0) { $zoneKeep = $true; Log "runs without standing on the list, so no restart for upkeep: $($offRuns -join ', ')" }
    if ((-not $zoneKeep) -and (MaybeRecycle)) { Log "recycled - continuing to bring it back up" }
    elseif ((-not $WhatIf) -and (-not $zoneKeep) -and (MaybeStaleRestart)) { Log "restarted for stale data - continuing to bring it back up" }
    elseif ((-not $WhatIf) -and (-not $zoneKeep) -and (MaybeReplayRetry)) { Log "restarted for an empty Tick Replay - continuing to bring it back up" }
    else {
      if (-not $WhatIf) { MaybeRepair }
      Log "healthy: bridge up, all expected strategies Realtime ($($expected -join ', ')), in sync with the account$offNote"
      exit 0
    }
  }
  Log "bridge up but not Realtime: $($missing -join ', ')"
} else {
  Log "bridge unreachable - NinjaTrader is down or sitting at the login window"
}

if ($WhatIf) { Log "WhatIf: stopping before any action"; exit 0 }

# ── 2. log in / launch if needed ───────────────────────────────────────────────────
if (-not (BridgeUp)) {
  if (-not (Test-Path $loginPs1)) { Log "FATAL: $loginPs1 missing"; exit 2 }
  if (ZoneHold 'start') { exit 9 }          # before the hung one below is ended: what is not started again is not ended
  # Night mode may have started while this pass was running (the end-of-day close waits for a pass
  # that is already in flight, but never rely on that alone): never relaunch into it.
  if (NightModeUntil) { Log "night mode began during this pass - not launching NinjaTrader"; exit 0 }

  # WEDGED, not down. "Bridge unreachable" was assumed to mean NinjaTrader had exited or
  # was sitting at its login window -- so this went straight to the login script, which
  # waits for a login window that a RUNNING NinjaTrader never shows. On 2026-08-18 a
  # Tradovate drop left the app alive but unresponsive (UI thread pegged, 3.4 GB), and
  # this loop then relaunched the login every 10 minutes for an hour: no recovery, a pile
  # of stranded processes, and a popup each time. If the process EXISTS but the bridge is
  # dead, the app is hung -- give it one grace period to finish whatever it is doing, then
  # end it so the launch path below starts a clean one.
  $ntProc = @(Get-Process NinjaTrader -ErrorAction SilentlyContinue)
  if ($ntProc.Count -gt 0) {
    Log "NinjaTrader is RUNNING but the bridge is dead - it is hung, not down. Waiting 60s..."
    Start-Sleep -Seconds 60
    if (BridgeUp) {
      Log "bridge answered during the grace period - it was only busy, carrying on"
    } else {
      Log "still hung after 60s - ending the process so a clean instance can start"
      foreach ($p in $ntProc) { try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch {} }
      Start-Sleep -Seconds 8
    }
  }

  if (BridgeUp) { Log "bridge is up - no login needed" } else {
  # NEVER LAUNCH NINJATRADER WITHOUT THE INTERNET (2026-10-03). Boots at 11:52-12:00 Arizona
  # came up before the network did ('license2.ninjatrader.com could not be resolved'); the
  # demo account never appeared, and NinjaTrader purged both demo strategy rows from its
  # database and gutted the chart workspace to an empty shell - a restore from backup by
  # hand. Starting it a few minutes later costs nothing; starting it early cost the day.
  $netOk = $false
  foreach ($h in 'license2.ninjatrader.com', 'live.tradovateapi.com') {
    try { if (Resolve-DnsName $h -QuickTimeout -ErrorAction Stop) { $netOk = $true; break } } catch {}
  }
  if (-not $netOk) {
    Log "NOT launching NinjaTrader: no internet yet (cannot resolve its servers) - a launch without it purges the demo strategies. Next pass retries."
    exit 7
  }
  if (NightModeUntil) { Log "night mode began during this pass - not launching NinjaTrader"; exit 0 }
  # MANAGER 12-03: pre-launch hook (charts workspace one-shot + TTM-gated bridge DLL); never blocks the launch
  try { & $py 'C:\EdgeLog\logs\nt_prelaunch.py' 2>&1 | ForEach-Object { Log "  $_" } } catch { Log "prelaunch hook failed: $_" }
  # the bridge sees the rows only while the Strategies tab is open (12-22 to 12-24 it was not)
  try { & $py (Join-Path (Split-Path -Parent $cli) 'nt_open_tab.py') --commit 2>&1 | ForEach-Object { Log "  [tab] $_" } } catch { Log "tab step failed: $_" }
  if (ZoneHold 'start') { exit 9 }          # again: on 12-21 the zone went over 6 s after the PC woke, during a pass
  $zoneBefore = ZoneNow
  $loginAt = Get-Date
  Log "running unattended login..."
  & powershell -ExecutionPolicy Bypass -File $loginPs1 2>&1 | ForEach-Object { Log "  [login] $_" }
  SaveStartZone $zoneBefore $loginAt
  $deadline = (Get-Date).AddSeconds(90)
  while ((Get-Date) -lt $deadline -and -not (BridgeUp)) { Start-Sleep -Seconds 5 }
  if (-not (BridgeUp)) { Log "FATAL: bridge still unreachable after login attempt"; exit 2 }
  Log "bridge is up"
  # Owner 2026-09-15: keep NinjaTrader off the 49in working screen. Charts and dialogs keep
  # appearing for a minute or two after login, so the mover makes several passes in the
  # background instead of holding up the recovery.
  try {
    Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','C:\EdgeLog\nt_windows_to_side.ps1','-Passes','8','-GapSec','15'
    Log "moving NinjaTrader windows to the side screen (background)"
  } catch { Log "window move skipped: $($_.Exception.Message)" }
  }
}

# ── 3. dial the demo connection ────────────────────────────────────────────────────
Log "connecting '$connName'..."
& $py $cli connect --name $connName 2>&1 | ForEach-Object { Log "  [connect] $_" }
Start-Sleep -Seconds 20

# The connection is dialed first, so that the note can name an open trade. Nothing is switched on below this line.
if (ZoneHold 'enable') { exit 9 }

# ── 3b. REAL-MONEY GATE: never auto-enable into an out-of-sync account ─────────────
# A strategy that starts flat while the ACCOUNT holds a real position leaves that
# position unmanaged -- no trail, no stop maintenance, nobody watching it. Strategies
# start flat by design (they refuse to open positions on replayed history), so an open
# position here means a restart caught a live trade. That is a human-judgment moment:
# report it loudly and stop rather than quietly enabling into a mismatch.
$posJson = ""
$adoptHold = $false
try { $posJson = (Invoke-WebRequest -Uri "$bridge/positions" -TimeoutSec 8 -UseBasicParsing).Content } catch {}
if ($posJson -and $posJson -notmatch '"positions"\s*:\s*\[\s*\]') {
  # The one exception (2026-10-02): the position is ENGU-Q's own saved overnight trade and
  # ENGU-Q is not running - enable it with AdoptAccountPosition and it resumes the trade.
  $why = EnguqAdoptRefusal $posJson
  # ENGU-Q already running and holding that trade (2026-10-04: it was adopted, then a restart
  # brought back only ENGU-Q) - the position is managed, so the other strategies, on other
  # instruments, may start; refusing here left NOISE down with nothing wrong.
  $eqRow = @(Roster | Where-Object { $_.name -eq $enguqName -and $_.state -eq 'Realtime' })
  $eqManaged = $false
  if (-not $why -and $eqRow.Count -gt 0) {
    try { $q = [int](@(($posJson | ConvertFrom-Json).positions)[0].qty) } catch { $q = -1 }
    $eqManaged = ("$($eqRow[0].position)" -match "^Long $q$")
  }
  if (-not $why -and $eqManaged) {
    Log "the account holds ENGU-Q's trade and ENGU-Q is running and managing it ($($eqRow[0].position)) - starting the others"
  } elseif (-not $why -and $expected -contains $enguqName -and @(RealtimeNames) -notcontains $enguqName) {
    Log "the account holds ENGU-Q's own saved trade: $posJson"
    Log "enabling with adopt so ENGU-Q resumes managing it (entry, stop and trail from $enguqState)"
    $adoptHold = $true
  } else {
    # PER-CONTRACT GATE (2026-10-09). Hold back only the strategies whose contract root has the open
    # position; start the rest. Anything we cannot place (an unknown root, an unreadable position)
    # still stops everything, as before.
    $roots = @()
    try { $roots = @(@(($posJson | ConvertFrom-Json).positions) | ForEach-Object { ("$($_.instrument)" -split ' ')[0].ToUpper() }) } catch { $roots = @('?') }
    $known = @($stratRoot.Values)
    $unknown = @($roots | Where-Object { $known -notcontains $_ })
    $runs = @(RealtimeNames)
    $heldBack = @($fullRoster | Where-Object { $roots -contains $stratRoot[$_] -and ($expected -contains $_ -or $runs -notcontains $_) })
    # NOISE's own saved trade is not held back: NOISE starts with adopt and resumes it (stop from $noiseState).
    if ($heldBack -contains $noiseName -and $expected -contains $noiseName) {
      $nz = @(@(($posJson | ConvertFrom-Json).positions) | Where-Object { ("$($_.instrument)" -split ' ')[0].ToUpper() -eq $stratRoot[$noiseName] })
      $nwhy = if ($nz.Count -eq 1) { NoiseAdoptRefusal $nz[0] } else { "$($nz.Count) $($stratRoot[$noiseName]) positions (adopt handles exactly one)" }
      if (-not $nwhy -and (EnsureAdopt $noiseName)) {
        Log "the account holds NOISE's own saved trade: $(($nz[0] | ConvertTo-Json -Compress))"
        Log "enabling NOISE with adopt so it resumes managing it (stop from $noiseState)"
        $heldBack = @($heldBack | Where-Object { $_ -ne $noiseName })
      } elseif ($nwhy) { Log "  not NOISE's adoptable trade: $nwhy" }
    }
    $free = @($expected | Where-Object { $heldBack -notcontains $_ })
    if ($roots.Count -eq 0 -or $unknown.Count -gt 0 -or $free.Count -eq 0) {
      Log "STOP: the account is holding a position while strategies are down:"
      Log "  $posJson"
      if ($why) { Log "  not ENGU-Q's adoptable trade: $why" }
      Log "Not enabling anything -- a strategy starting flat would leave this position unmanaged."
      Log "Decide by hand: flatten it, or enable the strategy knowing it will not manage this trade."
      exit 3
    }
    Log "HELD BACK for a person: $($heldBack -join ', ') - the account holds an open position on its contract:"
    Log "  $posJson"
    if ($why) { Log "  not ENGU-Q's adoptable trade: $why" }
    Log "  decide by hand: flatten it, or enable $($heldBack -join ', ') knowing it will not manage this trade"
    Log "starting the strategies on other contracts: $($free -join ', ')"
    $expected = $free
  }
}

# ── 3c. CLEAR A STALE BREAKER LATCH ────────────────────────────────────────────────
# The breaker latches in memory and is only ever cleared by hand. That is right while the
# loss stands, but the loss is a DAILY figure -- it resets when the session rolls. If the
# machine stays on overnight the latch survives into a fresh day and silently blocks every
# strategy while the reason for it no longer exists (it would have done exactly that on
# 2026-08-20 after the 08-19 collision). So: clear it ONLY when the condition behind it is
# genuinely gone, never merely because it is inconvenient.
try {
  $riskJson = (Invoke-WebRequest -Uri "$bridge/risk" -TimeoutSec 8 -UseBasicParsing).Content | ConvertFrom-Json
  if ($riskJson.tripped) {
    $lim = [double]$riskJson.limits.max_daily_loss_usd
    $worst = 0.0
    foreach ($a in @($riskJson.accounts)) {
      $r = 0.0; try { $r = [double]$a.realized_today } catch {}
      if ($r -lt $worst) { $worst = $r }
    }
    if ($lim -gt 0 -and $worst -le (-1 * $lim)) {
      Log "breaker is TRIPPED and the loss still stands ($worst vs limit -$lim) - leaving it alone"
      Log "  $($riskJson.reason)"
      Log "Nothing will be enabled today. This is the guardrail doing its job."
      exit 6
    }
    Log "breaker was latched but the day has rolled (worst realized $worst, limit -$lim) - clearing it"
    try {
      Invoke-WebRequest -Uri "$bridge/risk/reset" -Method POST -TimeoutSec 8 -UseBasicParsing | Out-Null
      Log "breaker latch cleared; the limits themselves are untouched"
    } catch { Log "WARN: could not clear the breaker: $_" }
  }
} catch { }

# ── 4. enable whatever is not already Realtime ─────────────────────────────────────
# RETRY, because a freshly-launched NinjaTrader is not ready the moment the bridge
# answers. The strategies live on CHARTS, and the charts take another minute or two to
# load their history; until they exist the bridge correctly reports "no reachable
# instance". On 2026-08-19 this ran ~20s after login, got three 404s, declared
# INCOMPLETE and gave up -- leaving everything down until the next 10-minute pass, in
# the middle of the session. Keep trying for a few minutes instead of failing once.
$deadline4 = (Get-Date).AddMinutes(4)
do {
  $pending = @($expected | Where-Object { @(RealtimeNames) -notcontains $_ })
  if ($pending.Count -eq 0) { break }
  # Leave the ones that are mid-startup alone - see LoadingNames. Touching them here is
  # what caused the 2026-08-26 livelock.
  $loading = @(LoadingNames)
  $starting = @($pending | Where-Object { $loading -contains $_ })
  if ($starting.Count -gt 0) { Log "still starting (leaving alone): $($starting -join ', ')" }
  $pending = @($pending | Where-Object { $loading -notcontains $_ })
  $rejHeld = @()
  foreach ($s in $pending) { $rt = RejectedRecently $s; if ($rt) { $rejHeld += $s; Log "HELD (order rejected at $($rt.ToString('HH:mm:ss')), retry after $rejectHoldMin min): $s"; NotifyRejectHold $s $rt } }
  $pending = @($pending | Where-Object { $rejHeld -notcontains $_ })
  if ($pending.Count -eq 0 -and $rejHeld.Count -gt 0) { break }
  if ($pending.Count -eq 0) { Start-Sleep -Seconds 10; continue }
  if ($pending.Count -gt 0 -and (ZoneHold 'enable')) { exit 9 }     # the loop runs for minutes: the zone may go over in it
  $now = @(RosterList)                        # read again: the loop runs for minutes
  foreach ($s in @($pending | Where-Object { $now -notcontains $_ })) { Log "  $s was taken off the list during this pass - not switching it on" }
  $pending = @($pending | Where-Object { $now -contains $_ })
  foreach ($s in $pending) {
    if ($s -eq $enguqName -and -not (EnsureEnguqAdopt)) {
      # ENGU-Q is NEVER started without adopt. "The account is flat" is not trustworthy
      # this early: on 2026-10-03 a pass read /positions as empty before the demo account
      # had connected, while a real overnight trade was open, and only failed to start it
      # flat because its chart had not loaded. Adopt on a genuinely flat account is an
      # ordinary flat start, so nothing is lost by insisting on it. Usually a failure here
      # only means the chart is still loading - leave it pending and retry next pass.
      Log "  $enguqName is not set to adopt yet (chart still loading?) - not enabling it this pass"
      continue
    }
    EnsureConnLoss $s
    Log "enabling $s..."
    & $py $cli strategy enable --name $s --yes 2>&1 | ForEach-Object { Log "  [enable] $_" }
    Start-Sleep -Seconds 4
  }
  $pending = @($expected | Where-Object { @(RealtimeNames) -notcontains $_ })
  if ($pending.Count -gt 0) {
    ClearDialog
    Log "still waiting on: $($pending -join ', ') - charts may still be loading, retrying in 20s"
    Start-Sleep -Seconds 20
  }
} while ((Get-Date) -lt $deadline4)
Start-Sleep -Seconds 5

# ── 5. verify + report ─────────────────────────────────────────────────────────────
& $py $cli accounts 2>&1 | ForEach-Object { Log "  [accounts] $_" }
ClearDialogWhenIdle
LostListEnd
$live = @(RealtimeNames)
$missing = @($expected | Where-Object { $live -notcontains $_ })
if ($missing.Count -gt 0) {
  Log "INCOMPLETE: still not Realtime -> $($missing -join ', ')"
  exit 1
}
if (NoAnswer) { exit 1 }
if ($heldBack.Count -gt 0) {
  Log "PARTIAL: $($expected -join ', ') Realtime; HELD BACK for a person: $($heldBack -join ', ') (open position on its contract)"
  exit 8
}
Log "RECOVERED: $($expected -join ', ') are Realtime$offNote"
exit 0
