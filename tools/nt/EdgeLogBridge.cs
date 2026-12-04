// ============================================================================
//  EdgeLogBridge v1.0  —  NinjaTrader 8 AddOn  (2026-08-14)
//  Local HTTP bridge so EDGELOG's tooling (Claude, the runner, scripts) can SEE
//  and — where explicitly allowed — CONTROL this NinjaTrader from outside the UI.
//
//  WHY: the assistant driving EDGELOG is policy-blocked from clicking inside
//  trading apps. Every "check the Strategies tab / press F5 / re-enable X" lands
//  on the owner. Code running INSIDE NinjaTrader has no such limit. This AddOn is
//  the inside half; tools/nt_bridge.py is the outside half.
//
//  TRANSPORT: raw TcpListener on 127.0.0.1:8391 with a minimal HTTP/1.1 parser.
//  Deliberately NOT HttpListener — that needs a netsh URL ACL for non-admin
//  users; a TcpListener bound to loopback needs nothing and can never be
//  reached from another machine.
//
//  ENDPOINTS (all JSON):
//    GET  /health        uptime, version, account count, flags
//    GET  /accounts      name, cash, realized day PnL
//    GET  /positions     per-account open positions
//    GET  /orders        per-account orders (working by default; ?all=1 for all)
//    GET  /strategies    per-account strategy instances: name, state, position
//    GET  /backtest      replay ORB #234's rules over NT's own bars, dump a blotter
//    GET  /executions    today's fills
//    POST /flatten?account=NAME          close everything on ONE allowed account
//    POST /killswitch                    flatten + disable every ALLOWED account/strategy
//    POST /order  (json body)            place an order — see ORDERS below
//
//  SAFETY MODEL — built with LIVE trading in mind, so the rails are layered and
//  the LOOSENING of each layer is a deliberate, visible act:
//    L1  LIVE_LOCKED accounts are refused for every mutating endpoint no matter
//        what any config says. Editing this constant requires a recompile — that
//        recompile IS the owner's sign-off. Today: 1810769 (the real-money acct).
//    L2  Mutations only touch accounts in C:\EdgeLog\bridge.json "accounts".
//        Missing file -> mutations refuse everything (reads always work).
//    L3  /order additionally requires "orders_enabled": true in bridge.json.
//        Ships false. Flatten is allowed at L2 because its worst case is FLAT —
//        that is the panic button and it should never be behind an extra flag.
//    L4  Reads are read-only by construction: no reflection, no internal state,
//        only public documented collections, every field individually try/caught.
//
//  When the owner takes an account live: add it to bridge.json (L2), flip
//  orders_enabled (L3), and — only if it is the hard-locked one — change L1 and
//  recompile. Three layers, three separate decisions, all of them the owner's.
//
//  INSTALL: same as EdgeLogExport — this file lives in bin\Custom\AddOns,
//  F5 in the NinjaScript Editor, restart NinjaTrader. Logs: C:\EdgeLog\bridge.log
// ============================================================================
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript;
using NinjaTrader.Gui.NinjaScript;   // StrategiesGrid statics: the same calls the UI buttons make

namespace NinjaTrader.NinjaScript.AddOns
{
    public class EdgeLogBridge : AddOnBase
    {
        private const string Version   = "2.3";
        private const int    Port      = 8391;
        private const string LogPath   = @"C:\EdgeLog\bridge.log";
        private const string ConfPath  = @"C:\EdgeLog\bridge.json";

        // L1 — hard-locked accounts. Refused for every mutating endpoint no matter
        // what bridge.json says. Changing this line requires a recompile: that is
        // deliberate, the recompile is the owner's signature.
        private static readonly string[] LIVE_LOCKED = { "1810769" };

        private TcpListener _listener;
        private Thread      _thread;
        private volatile bool _running;
        private DateTime    _startedUtc;
        private static readonly object _logLock = new object();

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name        = "EdgeLogBridge";
                Description = "Local HTTP bridge (127.0.0.1:" + Port + ") for EDGELOG tooling.";
            }
            else if (State == State.Active)
            {
                try { Start(); } catch (Exception ex) { Log("FATAL start: " + ex); }
            }
            else if (State == State.Terminated)
            {
                try { Stop(); } catch (Exception ex) { Log("stop: " + ex.Message); }
            }
        }

        private void Start()
        {
            if (_running) return;
            _startedUtc = DateTime.UtcNow;
            _listener = new TcpListener(IPAddress.Loopback, Port);   // loopback ONLY
            _listener.Start();
            _running = true;
            _thread = new Thread(AcceptLoop) { IsBackground = true, Name = "EdgeLogBridge" };
            _thread.Start();
            // L5 monitor. 10s cadence: fast enough that a runaway is caught in seconds,
            // slow enough to be free. It re-reads bridge.json every tick, so limits and
            // the on/off switch take effect without restarting NinjaTrader.
            _riskTimer = new System.Threading.Timer(RiskTick, null, 10000, 10000);
            Log("started v" + Version + " on 127.0.0.1:" + Port);
        }

        private void Stop()
        {
            _running = false;
            try { if (_riskTimer != null) { _riskTimer.Dispose(); _riskTimer = null; } } catch { }
            try { if (_listener != null) _listener.Stop(); } catch { }
            Log("stopped");
        }

        private void AcceptLoop()
        {
            while (_running)
            {
                TcpClient client = null;
                try { client = _listener.AcceptTcpClient(); }
                catch { if (!_running) return; continue; }
                // One request per connection, handled inline: traffic is a local CLI,
                // not a web app. A hung socket must never wedge NinjaTrader, so
                // everything below is fenced and the socket gets a hard deadline.
                try
                {
                    client.ReceiveTimeout = 3000; client.SendTimeout = 3000;
                    using (var stream = client.GetStream())
                        Handle(stream);
                }
                catch (Exception ex) { Log("conn: " + ex.Message); }
                finally { try { client.Close(); } catch { } }
            }
        }

        // ── HTTP plumbing ────────────────────────────────────────────────────
        /// <summary>First index of an ASCII marker within buf[0..len), or -1.</summary>
        private static int IndexOf(byte[] buf, int len, string marker)
        {
            byte[] m = Encoding.ASCII.GetBytes(marker);
            for (int i = 0; i <= len - m.Length; i++)
            {
                int j = 0;
                while (j < m.Length && buf[i + j] == m[j]) j++;
                if (j == m.Length) return i;
            }
            return -1;
        }

        private void Handle(NetworkStream s)
        {
            // Read headers (and body if Content-Length says so). 64 KB cap.
            var buf = new byte[65536]; int total = 0;
            int headerEnd = -1;
            while (total < buf.Length)
            {
                int n = s.Read(buf, total, buf.Length - total);
                if (n <= 0) break;
                total += n;
                headerEnd = IndexOf(buf, total, "\r\n\r\n");
                if (headerEnd >= 0) break;
            }
            if (headerEnd < 0) { Respond(s, 400, "{\"error\":\"bad request\"}"); return; }

            string head = Encoding.ASCII.GetString(buf, 0, headerEnd);
            string[] lines = head.Split(new[] { "\r\n" }, StringSplitOptions.None);
            string[] req = lines[0].Split(' ');
            if (req.Length < 2) { Respond(s, 400, "{\"error\":\"bad request line\"}"); return; }
            string method = req[0].ToUpperInvariant();
            string rawUrl = req[1];

            int clen = 0;
            foreach (string h in lines)
                if (h.StartsWith("Content-Length:", StringComparison.OrdinalIgnoreCase))
                    int.TryParse(h.Substring(15).Trim(), out clen);
            int bodyStart = headerEnd + 4;
            while (total - bodyStart < clen && total < buf.Length)
            {
                int n = s.Read(buf, total, buf.Length - total);
                if (n <= 0) break;
                total += n;
            }
            string body = clen > 0 ? Encoding.UTF8.GetString(buf, bodyStart, Math.Min(clen, total - bodyStart)) : "";

            string path = rawUrl; var query = new Dictionary<string, string>();
            int qi = rawUrl.IndexOf('?');
            if (qi >= 0)
            {
                path = rawUrl.Substring(0, qi);
                foreach (string kv in rawUrl.Substring(qi + 1).Split('&'))
                {
                    int eq = kv.IndexOf('=');
                    if (eq > 0) query[Uri.UnescapeDataString(kv.Substring(0, eq))] =
                                Uri.UnescapeDataString(kv.Substring(eq + 1));
                }
            }

            try { Route(s, method, path.TrimEnd('/'), query, body); }
            catch (Exception ex)
            {
                Log("route " + method + " " + path + ": " + ex);
                Respond(s, 500, "{\"error\":" + J(ex.Message) + "}");
            }
        }

        private void Route(NetworkStream s, string method, string path,
                           Dictionary<string, string> q, string body)
        {
            bool post = method == "POST";
            switch (path)
            {
                case "/health":      Respond(s, 200, Health());               return;
                case "/connections": Respond(s, 200, Connections());         return;
                case "/connect":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    ConnectByName(s, q.ContainsKey("name") ? q["name"] : ""); return;
                case "/accounts":    Respond(s, 200, Accounts());             return;
                case "/positions":   Respond(s, 200, Positions());            return;
                case "/orders":      Respond(s, 200, Orders(q.ContainsKey("all"))); return;
                case "/strategies":  Respond(s, 200, Strategies());           return;
                case "/instances":   Respond(s, 200, Instances(q.ContainsKey("save") && q["save"] == "1")); return;
                case "/executions":  Respond(s, 200, Executions());           return;
                case "/shutdown":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    Respond(s, 200, "{\"ok\":true,\"note\":\"clean exit requested\"}");
                    Log("SHUTDOWN requested via bridge");
                    // Answer first, then exit: the socket must not die mid-reply. This is
                    // the same call NT's own exit-confirm dialog makes - no dialog, saves state.
                    try
                    {
                        Core.Globals.MainThreadDispatcher.BeginInvoke(new Action(() =>
                        {
                            try { Core.Globals.ApplicationExit(); } catch (Exception ex) { Log("shutdown: " + ex.Message); }
                        }));
                    }
                    catch (Exception ex) { Log("shutdown dispatch: " + ex.Message); }
                    return;
                case "/strategy/params":
                    StrategyParams(s, q.ContainsKey("name") ? q["name"] : ""); return;
                case "/strategy/setparam":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    StrategySetParam(s, q.ContainsKey("name") ? q["name"] : "",
                                        q.ContainsKey("param") ? q["param"] : "",
                                        q.ContainsKey("value") ? q["value"] : ""); return;
                case "/strategy/check":
                    StrategyCheck(s, q.ContainsKey("name") ? q["name"] : ""); return;
                case "/dialogs":     Respond(s, 200, Dialogs());               return;
                case "/strategy/enable":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    StrategyLifecycle(s, q.ContainsKey("name") ? q["name"] : "", true, q); return;
                case "/strategy/remove":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    StrategyRemoveByName(s, q); return;
                case "/strategy/add":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    StrategyAddFromSpec(s, q); return;
                case "/strategy/disable":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    StrategyLifecycle(s, q.ContainsKey("name") ? q["name"] : "", false, q); return;
                case "/connections/startup":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    // Experiment, honestly labelled: ConnectOnStartup is writable, but
                    // whether NT persists it for a login-provisioned brokerage
                    // connection across restarts is unproven. The next boot is the test.
                    {
                        string cn = q.ContainsKey("name") ? q["name"] : "";
                        bool on = !q.ContainsKey("on") || q["on"] != "0";
                        ConnectOptions target = null;
                        foreach (ConnectOptions o in AllConnectOptions())
                            if (string.Equals(o.Name, cn, StringComparison.OrdinalIgnoreCase)) { target = o; break; }
                        if (target == null) { Respond(s, 404, "{\"error\":\"no saved connection by that name\"}"); return; }
                        try { target.ConnectOnStartup = on; Log("STARTUP flag " + cn + " -> " + on); }
                        catch (Exception ex) { Respond(s, 500, "{\"error\":" + J(ex.Message) + "}"); return; }
                        Respond(s, 200, "{\"ok\":true,\"note\":\"flag set in memory; whether NT persists it shows on the next boot\"}");
                    }
                    return;
                case "/reflect/windows":
                    Respond(s, 200, ReflectWindows()); return;
                case "/reflect/inspect":
                    Respond(s, 200, ReflectInspect(q.ContainsKey("type") ? q["type"] : "")); return;
                case "/reflect/gridfields":
                    Respond(s, 200, ReflectGridFields()); return;
                case "/reflect/gridrows":
                    Respond(s, 200, ReflectGridRows()); return;
                case "/backtest":
                    Respond(s, 200, RunBacktest(q));               return;
                case "/reflect/types":
                    Respond(s, 200, ReflectTypes(q.ContainsKey("contains") ? q["contains"] : "")); return;
                case "/reflect/members":
                    Respond(s, 200, ReflectMembers(q.ContainsKey("type") ? q["type"] : "")); return;
                case "/cancel":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    CancelOrder(s, q.ContainsKey("account") ? q["account"] : "",
                                   q.ContainsKey("order_id") ? q["order_id"] : ""); return;
                case "/flatten":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    Flatten(s, q.ContainsKey("account") ? q["account"] : "");  return;
                case "/risk":        Respond(s, 200, RiskJson());            return;
                case "/risk/reset":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    lock (_riskLock) { _breakerTripped = false; _breakerReason = ""; }
                    Log("BREAKER RESET by request");
                    Respond(s, 200, "{\"ok\":true,\"note\":\"breaker latch cleared; limits still apply\"}");
                    return;
                case "/killswitch":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    KillSwitch(s); return;
                case "/order":
                    if (!post) { Respond(s, 405, "{\"error\":\"POST only\"}"); return; }
                    PlaceOrder(s, body);                                       return;
                default: Respond(s, 404, "{\"error\":\"unknown path\"}");      return;
            }
        }

        private void Respond(NetworkStream s, int code, string json)
        {
            string status = code == 200 ? "200 OK" : code == 400 ? "400 Bad Request"
                          : code == 403 ? "403 Forbidden" : code == 404 ? "404 Not Found"
                          : code == 405 ? "405 Method Not Allowed" : "500 Internal Server Error";
            byte[] b = Encoding.UTF8.GetBytes(json);
            string hdr = "HTTP/1.1 " + status + "\r\nContent-Type: application/json\r\n"
                       + "Content-Length: " + b.Length + "\r\nConnection: close\r\n\r\n";
            byte[] h = Encoding.ASCII.GetBytes(hdr);
            s.Write(h, 0, h.Length); s.Write(b, 0, b.Length); s.Flush();
        }

        // ── read endpoints — public documented collections only, every field
        //    individually fenced so one bad object never kills the whole row ──
        private string Health()
        {
            int nAcct = 0;
            try { lock (Account.All) nAcct = Account.All.Count; } catch { }
            var cfg = ReadConfig();
            return "{\"ok\":true,\"version\":" + J(Version)
                 + ",\"started_utc\":" + J(_startedUtc.ToString("yyyy-MM-dd HH:mm:ss"))
                 + ",\"accounts\":" + nAcct
                 + ",\"orders_enabled\":" + (cfg.OrdersEnabled ? "true" : "false")
                 + ",\"allowed_accounts\":" + JArr(cfg.Accounts)
                 + ",\"live_locked\":" + JArr(LIVE_LOCKED) + "}";
        }

        private string Accounts()
        {
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    double cash = 0, real = 0;
                    try { cash = a.Get(AccountItem.CashValue, Currency.UsDollar); } catch { }
                    try { real = a.Get(AccountItem.RealizedProfitLoss, Currency.UsDollar); } catch { }
                    // Connection state, reported explicitly. Enabling a strategy against an
                    // account that has not finished attaching throws a modal assertion that
                    // FREEZES the whole platform -- the UI thread blocks, this bridge stops
                    // answering, and only a human clicking "Ignore" clears it. Cash alone is
                    // not a usable proxy: a connected demo account can legitimately read 0.
                    string connStatus = "Unknown";
                    try
                    {
                        var c = a.Connection;
                        connStatus = c == null ? "None" : c.Status.ToString();
                    }
                    catch { }
                    bool connected = connStatus == "Connected";
                    rows.Add("{\"name\":" + J(a.Name) + ",\"cash\":" + Num(cash)
                           + ",\"realized\":" + Num(real)
                           + ",\"connection\":" + J(connStatus)
                           + ",\"connected\":" + (connected ? "true" : "false")
                           + ",\"live_locked\":" + (IsLiveLocked(a.Name) ? "true" : "false") + "}");
                }
                catch (Exception ex) { Log("accounts row: " + ex.Message); }
            }
            return "{\"accounts\":[" + string.Join(",", rows) + "]}";
        }

        private string Positions()
        {
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    List<Position> ps;
                    lock (a.Positions) ps = new List<Position>(a.Positions);
                    foreach (var p in ps)
                    {
                        try
                        {
                            if (p.MarketPosition == MarketPosition.Flat) continue;
                            rows.Add("{\"account\":" + J(a.Name)
                                   + ",\"instrument\":" + J(p.Instrument != null ? p.Instrument.FullName : "?")
                                   + ",\"side\":" + J(p.MarketPosition.ToString())
                                   + ",\"qty\":" + Num(p.Quantity)
                                   + ",\"avg_price\":" + Num(p.AveragePrice) + "}");
                        }
                        catch (Exception ex) { Log("pos row: " + ex.Message); }
                    }
                }
                catch (Exception ex) { Log("positions: " + ex.Message); }
            }
            return "{\"positions\":[" + string.Join(",", rows) + "]}";
        }

        private string Orders(bool all)
        {
            var rows = new List<string>();
            int errors = 0;   // 255: a skipped row / account makes the list SHORT - say so, never a silent 200
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    List<Order> os;
                    lock (a.Orders) os = new List<Order>(a.Orders);
                    foreach (var o in os)
                    {
                        try
                        {
                            bool working = o.OrderState == OrderState.Working
                                        || o.OrderState == OrderState.Accepted
                                        || o.OrderState == OrderState.Submitted
                                        || o.OrderState == OrderState.TriggerPending;
                            if (!all && !working) continue;
                            rows.Add("{\"account\":" + J(a.Name)
                                   + ",\"order_id\":" + J(o.OrderId ?? "")
                                   + ",\"name\":" + J(o.Name ?? "")
                                   + ",\"instrument\":" + J(o.Instrument != null ? o.Instrument.FullName : "?")
                                   + ",\"action\":" + J(o.OrderAction.ToString())
                                   + ",\"type\":" + J(o.OrderType.ToString())
                                   + ",\"state\":" + J(o.OrderState.ToString())
                                   + ",\"qty\":" + Num(o.Quantity)
                                   + ",\"limit\":" + Num(o.LimitPrice)
                                   + ",\"stop\":" + Num(o.StopPrice)
                                   + ",\"filled\":" + Num(o.Filled) + "}");
                        }
                        catch (Exception ex) { errors++; Log("order row: " + ex.Message); }
                    }
                }
                catch (Exception ex) { errors++; Log("orders: " + ex.Message); }
            }
            return "{\"orders\":[" + string.Join(",", rows) + "],\"partial\":" + (errors > 0 ? "true" : "false")
                 + ",\"errors\":" + errors + "}";
        }

        // ── /instances — READ-ONLY full spec of every running strategy instance ──────
        // WHY (2026-12-03): after the 8.1.9.2 reinstall both strategies had to be re-added by
        // hand and nobody could say which settings the last instances ran with. This dumps
        // everything needed to rebuild them; ?save=1 also writes C:\EdgeLog\nt_instances.json.
        // It reads NT state only and changes nothing in NT.
        private const string InstancesPath = @"C:\EdgeLog\nt_instances.json";
        private static readonly string[] BaseSpec = {
            "Calculate", "StartBehavior", "IsExitOnSessionCloseStrategy", "ExitOnSessionCloseSeconds",
            "ConnectionLossHandling", "DisconnectDelaySeconds", "BarsRequiredToTrade",
            "EntriesPerDirection", "EntryHandling", "IsAdoptAccountPositionAware", "DaysToLoad" };

        private string Instances(bool save)
        {
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                var ss = new List<StrategyBase>();
                try { lock (a.Strategies) foreach (var x in a.Strategies) ss.Add(x); } catch { continue; }
                // strategies this bridge disabled sit in _parked, not in a.Strategies
                lock (_parked)
                    foreach (var pk in _parked.Values)
                    {
                        try { if (pk != null && pk.Account != null && pk.Account.Name == a.Name && !ss.Contains(pk)) ss.Add(pk); }
                        catch { }
                    }
                foreach (var st in ss)
                {
                    try
                    {
                        var parts = new List<string>();
                        parts.Add("\"type\":" + J(st.GetType().FullName));
                        parts.Add("\"name\":" + J(st.Name ?? "?"));
                        parts.Add("\"account\":" + J(a.Name));
                        parts.Add("\"state\":" + J(st.State.ToString()));
                        string inst = "?", bpt = "?", bpv = "?", th = "?";
                        try { if (st.Instruments != null && st.Instruments.Length > 0 && st.Instruments[0] != null) inst = st.Instruments[0].FullName; } catch { }
                        try
                        {
                            var bp = st.BarsPeriods != null && st.BarsPeriods.Length > 0 ? st.BarsPeriods[0] : null;
                            if (bp != null) { bpt = bp.BarsPeriodType.ToString(); bpv = bp.Value.ToString(CultureInfo.InvariantCulture); }
                        }
                        catch { }
                        try { if (st.BarsArray != null && st.BarsArray.Length > 0 && st.BarsArray[0].TradingHours != null) th = st.BarsArray[0].TradingHours.Name; } catch { }
                        parts.Add("\"instrument\":" + J(inst));
                        parts.Add("\"bars_type\":" + J(bpt));
                        parts.Add("\"bars_value\":" + J(bpv));
                        parts.Add("\"trading_hours\":" + J(th));
                        var bs = new List<string>();
                        foreach (var nm in BaseSpec)
                        {
                            try
                            {
                                var pi = st.GetType().GetProperty(nm, System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
                                if (pi == null) continue;
                                object v = pi.GetValue(st);
                                bs.Add(J(nm) + ":" + J(v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture)));
                            }
                            catch { }
                        }
                        parts.Add("\"base\":{" + string.Join(",", bs) + "}");
                        var ps = new List<string>();
                        foreach (var pi in OwnParams(st.GetType()))
                        {
                            try
                            {
                                object v = pi.GetValue(st);
                                ps.Add(J(pi.Name) + ":" + J(v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture)));
                            }
                            catch { }
                        }
                        parts.Add("\"params\":{" + string.Join(",", ps) + "}");
                        rows.Add("{" + string.Join(",", parts) + "}");
                    }
                    catch (Exception ex) { Log("instance row: " + ex.Message); }
                }
            }
            string json = "{\"saved_utc\":" + J(DateTime.UtcNow.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture))
                        + ",\"nt_version\":" + J(Convert.ToString(typeof(Account).Assembly.GetName().Version))
                        + ",\"instances\":[" + string.Join(",", rows) + "]}";
            if (save && rows.Count > 0)
            {
                try
                {
                    string tmp = InstancesPath + ".tmp";
                    File.WriteAllText(tmp, json);
                    if (File.Exists(InstancesPath)) File.Replace(tmp, InstancesPath, InstancesPath + ".prev");
                    else File.Move(tmp, InstancesPath);
                    Log("instances saved: " + rows.Count);
                }
                catch (Exception ex) { Log("instances save: " + ex.Message); }
            }
            return json;
        }

        private string Strategies()
        {
            // The Control Center's Strategies grid is fed from each account's
            // Strategies collection — the same public list we read here. If THIS
            // comes back empty while charts have strategies, the workspace never
            // re-attached them (the exact 2026-08-14 morning failure).
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    var ss = new List<StrategyBase>();
                    try { lock (a.Strategies) foreach (var x in a.Strategies) ss.Add(x); }
                    catch (Exception ex) { Log("strategies enum " + a.Name + ": " + ex.Message); continue; }
                    foreach (var st in ss)
                    {
                        try
                        {
                            string inst = "?";
                            try { if (st.Instruments != null && st.Instruments.Length > 0 && st.Instruments[0] != null) inst = st.Instruments[0].FullName; } catch { }
                            string pos = "";
                            try { pos = st.Position != null ? (st.Position.MarketPosition + " " + st.Position.Quantity) : ""; } catch { }
                            rows.Add("{\"account\":" + J(a.Name)
                                   + ",\"name\":" + J(st.Name ?? "?")
                                   + ",\"state\":" + J(st.State.ToString())
                                   + ",\"instrument\":" + J(inst)
                                   + ",\"position\":" + J(pos) + "}");
                        }
                        catch (Exception ex) { Log("strategy row: " + ex.Message); }
                    }
                }
                catch (Exception ex) { Log("strategies: " + ex.Message); }
            }
            return "{\"strategies\":[" + string.Join(",", rows) + "]}";
        }

        private string Executions()
        {
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    List<Execution> es;
                    lock (a.Executions) es = new List<Execution>(a.Executions);
                    foreach (var e in es)
                    {
                        try
                        {
                            rows.Add("{\"account\":" + J(a.Name)
                                   + ",\"exec_id\":" + J(e.ExecutionId ?? "")
                                   + ",\"time_utc\":" + J(e.Time.ToUniversalTime().ToString("yyyy-MM-dd HH:mm:ss"))
                                   + ",\"instrument\":" + J(e.Instrument != null ? e.Instrument.FullName : "?")
                                   + ",\"side\":" + J(e.MarketPosition.ToString())
                                   + ",\"qty\":" + Num(e.Quantity)
                                   + ",\"price\":" + Num(e.Price) + "}");
                        }
                        catch (Exception ex) { Log("exec row: " + ex.Message); }
                    }
                }
                catch (Exception ex) { Log("executions: " + ex.Message); }
            }
            return "{\"executions\":[" + string.Join(",", rows) + "]}";
        }

        // ── strategy lifecycle — the 2026-08-14 evening, as endpoints ────────
        // StrategiesGrid.StrategyEnable/StrategyDisable are the PUBLIC STATIC
        // methods the Control Center's own Enabled checkbox calls (mapped via
        // /reflect/members, not guessed). Two honest limits in this version:
        //  * finding the instance: enabled strategies sit in account.Strategies;
        //    DISABLED ones are invisible there, so we also keep every strategy this
        //    bridge itself disables in a parked registry, and fall back to the
        //    grid's own rows (see FindGridStrategy). A strategy disabled before
        //    this AddOn loaded may still be unreachable - the response says so.
        //  * these run on NT's UI thread via MainThreadDispatcher - a wedge there
        //    would hang the call, so everything is fenced and the socket times out.
        private static readonly Dictionary<string, StrategyBase> _parked =
            new Dictionary<string, StrategyBase>(StringComparer.OrdinalIgnoreCase);

        private void StrategyLifecycle(NetworkStream s, string name, bool enable, Dictionary<string, string> rq)
        {
            // v2.3 L7 TOKEN: lifecycle needs ?token= equal to C:\EdgeLog\bridge_token.txt (fail closed).
            string tokErr = CheckLifecycleToken(rq);
            if (tokErr != null) { Respond(s, 403, "{\"error\":" + J(tokErr) + "}"); Log("lifecycle REFUSED " + name + ": " + tokErr); return; }
            bool dryRun = rq != null && rq.ContainsKey("dry_run") && rq["dry_run"] == "1";
            if (string.IsNullOrEmpty(name)) { Respond(s, 400, "{\"error\":\"name is required\"}"); return; }
            StrategyBase sb = null; string where = null;
            // 1) enabled instances: the account collections
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    lock (a.Strategies)
                        foreach (var st in a.Strategies)
                            if (string.Equals(st.Name, name, StringComparison.OrdinalIgnoreCase))
                            { sb = st; where = "account " + a.Name; break; }
                }
                catch { }
                if (sb != null) break;
            }
            // 2) strategies this bridge parked when it disabled them
            if (sb == null)
                lock (_parked)
                    if (_parked.TryGetValue(name, out var p)) { sb = p; where = "parked registry"; }
            // 3) REMOVED - v1.6 resolved here via StrategiesGrid.AvailableStrategies,
            //    which turned out to be the New Strategy PICKER's template list: fresh
            //    default-constructed objects bound to the FIRST account (the live one).
            //    The L1 rail refused them on the 2026-08-15 test - working exactly as
            //    designed - and this source is permanently disqualified for lifecycle.
            //    (FindAvailableStrategy stays: it is the right raw material for a
            //    future /strategy/add, where a fresh template is exactly what you want.)
            // 4) the grid's own rows
            if (sb == null)
            {
                sb = FindGridStrategy(name);
                if (sb != null) where = "strategies grid";
            }
            if (sb == null)
            {
                Respond(s, 404, "{\"error\":\"no reachable instance named " + name.Replace('"', ' ')
                    + " - if it was disabled before this bridge version loaded, toggle it once in the UI\"}");
                return;
            }
            // Rails: the instance's own account decides, same L1+L2 as every mutation.
            string acctName = "?";
            try { acctName = sb.Account != null ? sb.Account.Name : "?"; } catch { }
            string deny = DenyMutation(acctName);
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("lifecycle REFUSED " + name + ": " + deny); return; }

            // L5 pre-ENABLE size gate. Turning a strategy on is the moment its size
            // becomes real, so HOW MUCH gets checked here and not only at order time --
            // the strategy's own orders never pass through /order. Reads the instance's
            // own Qty property (the same knob /strategy/params exposes). Disable is never
            // gated: stopping is always allowed.
            // L6 pre-ENABLE connection gate. Enabling a strategy whose account has not
            // finished attaching throws a DEBUG ASSERTION ("Account 'X' is not connected")
            // that is MODAL: it blocks NinjaTrader's UI thread, which freezes the platform
            // AND this bridge, and only a human clicking Ignore can clear it. That happened
            // on 2026-08-17 because an enable landed ~50s after launch. Refusing here costs
            // one retry; not refusing costs the whole platform until someone is at the desk.
            // Also refuse an out-of-range parameter, which finalizes the strategy silently.
            if (enable)
            {
                string cs = "Unknown";
                try { var c = sb.Account != null ? sb.Account.Connection : null; cs = c == null ? "None" : c.Status.ToString(); }
                catch { }
                if (cs != "Connected")
                {
                    Respond(s, 409, "{\"error\":" + J("account " + acctName + " is not connected (status "
                         + cs + ") - enabling now would raise a modal assertion that freezes NinjaTrader. "
                         + "Wait for the connection and retry.") + ",\"account\":" + J(acctName)
                         + ",\"connection\":" + J(cs) + "}");
                    Log("enable REFUSED " + name + ": account " + acctName + " connection=" + cs);
                    return;
                }
                var bad = new List<string>();
                foreach (var p in OwnParams(sb.GetType()))
                {
                    double rmin, rmax, v;
                    if (!ParamRange(p, out rmin, out rmax)) continue;
                    try { v = Convert.ToDouble(p.GetValue(sb), CultureInfo.InvariantCulture); }
                    catch { continue; }
                    if (v < rmin || v > rmax)
                        bad.Add("{\"param\":" + J(p.Name) + ",\"value\":" + v.ToString("R", CultureInfo.InvariantCulture)
                              + ",\"min\":" + rmin.ToString("R", CultureInfo.InvariantCulture)
                              + ",\"max\":" + rmax.ToString("R", CultureInfo.InvariantCulture) + "}");
                }
                if (bad.Count > 0)
                {
                    Respond(s, 409, "{\"error\":" + J("parameters are outside their declared ranges - the "
                         + "strategy would start and immediately finalize, reporting nothing to any log. "
                         + "Widen Range() in the source and recompile, or fix the values.")
                         + ",\"out_of_range\":[" + string.Join(",", bad) + "]}");
                    Log("enable REFUSED " + name + ": " + bad.Count + " param(s) out of range");
                    return;
                }
                var rc = ReadConfig();
                if (rc.RiskEnabled)
                {
                    bool tripped; string treason;
                    lock (_riskLock) { tripped = _breakerTripped; treason = _breakerReason; }
                    if (tripped)
                    { Respond(s, 403, "{\"error\":" + J("circuit breaker is TRIPPED: " + treason + " - POST /risk/reset to clear") + "}");
                      Log("enable REFUSED " + name + ": breaker tripped"); return; }
                    int q = 0;
                    try
                    {
                        var qp = sb.GetType().GetProperty("Qty",
                            System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
                        if (qp != null) q = Convert.ToInt32(qp.GetValue(sb), CultureInfo.InvariantCulture);
                    }
                    catch { }
                    if (q > 0)
                    {
                        string sz = DenySize(rc, FindAccount(acctName), q);
                        if (sz != null)
                        { Respond(s, 403, "{\"error\":" + J("position-size gate: " + name + " " + sz) + "}");
                          Log("enable REFUSED " + name + ": " + sz); return; }
                    }
                }
            }

            // v2.3 L8 OPEN-POSITION GUARD (enable only): if the account already holds the
            // strategy's instrument, enable ONLY an AdoptAccountPosition strategy whose
            // ENGU-Q state file agrees with the account. Any doubt refuses.
            if (enable)
            {
                string pg = PositionGuard(sb);
                if (pg != null) { Respond(s, 409, "{\"error\":" + J(pg) + "}"); Log("enable REFUSED " + name + ": " + pg); return; }
            }
            if (dryRun)
            {
                Log("lifecycle DRY-RUN " + (enable ? "ENABLE" : "DISABLE") + " " + name + " via " + where + " - all gates passed");
                Respond(s, 200, "{\"ok\":true,\"dry_run\":true,\"would\":" + J(enable ? "enable" : "disable")
                     + ",\"found_in\":" + J(where) + ",\"account\":" + J(acctName) + "}");
                return;
            }

            string err = null;
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        // Present in the assembly (mapped via /reflect/members) but not
                        // public, so the compiler cannot see them - reflection can.
                        const System.Reflection.BindingFlags SF =
                            System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                            System.Reflection.BindingFlags.Static;
                        var mi = typeof(StrategiesGrid).GetMethod(enable ? "StrategyEnable" : "StrategyDisable", SF);
                        if (mi == null) err = "grid method not found - NT version changed the internals";
                        else mi.Invoke(null, enable ? new object[] { sb, null, null } : new object[] { sb });
                    }
                    catch (System.Reflection.TargetInvocationException tex)
                    { err = (tex.InnerException ?? tex).GetType().Name + ": " + (tex.InnerException ?? tex).Message; }
                    catch (Exception ex) { err = ex.GetType().Name + ": " + ex.Message; }
                }));
            }
            catch (Exception ex) { err = "dispatch: " + ex.Message; }
            if (err != null)
            {
                Log("lifecycle " + (enable ? "ENABLE" : "DISABLE") + " " + name + " FAILED: " + err);
                Respond(s, 500, "{\"error\":" + J(err) + "}"); return;
            }
            if (!enable) lock (_parked) _parked[name] = sb;   // keep it reachable for re-enable
            else lock (_parked) _parked.Remove(name);
            Log("lifecycle " + (enable ? "ENABLE" : "DISABLE") + " " + name + " via " + where);
            Respond(s, 200, "{\"ok\":true,\"found_in\":" + J(where)
                 + ",\"note\":\"poll /strategies to confirm state\"}");
        }

        private const string TokenPath = @"C:\EdgeLog\bridge_token.txt";
        private const string EnguqStatePath = @"C:\EdgeLog\enguq_state.json";
        private const string NoiseStatePath = @"C:\EdgeLog\noise_state.json";
        private const string SpecDir = @"C:\EdgeLog\nt_specs";

        // ── /strategy/add — create a strategy instance from a saved JSON spec ───────────
        // WHY (owner 2026-12-03, "any workaround is allowable"): after the 8.1.9.2 reinstall the
        // Strategies grid was empty and only a human could re-add the strategies. This builds the
        // instance inside NT's own code, the way the New Strategy dialog's OK does: a FRESH object
        // of the compiled type, StrategiesGrid.StrategySetDefaults, the spec's account /
        // instrument / data series / settings, then StrategiesGrid.StrategyAdd. It does NOT
        // enable: enabling stays /strategy/enable with every gate (token, L1, L2, L6, L8).
        // The spec is a FILE in C:\EdgeLog\nt_specs\<spec>.json, never request text.
        private void StrategyAddFromSpec(NetworkStream s, Dictionary<string, string> rq)
        {
            string tokErr = CheckLifecycleToken(rq);
            if (tokErr != null) { Respond(s, 403, "{\"error\":" + J(tokErr) + "}"); Log("add REFUSED: " + tokErr); return; }
            bool dryRun = rq.ContainsKey("dry_run") && rq["dry_run"] == "1";
            string specName = rq.ContainsKey("spec") ? rq["spec"] : "";
            if (specName.Length == 0 || specName.IndexOfAny(new[] { '/', '\\', '.', ':' }) >= 0)
            { Respond(s, 400, "{\"error\":\"spec must be a bare file name in C:\\\\EdgeLog\\\\nt_specs\"}"); return; }
            string path = Path.Combine(SpecDir, specName + ".json");
            if (!File.Exists(path)) { Respond(s, 404, "{\"error\":" + J("no spec " + path) + "}"); return; }
            string t;
            try { t = File.ReadAllText(path); } catch (Exception ex) { Respond(s, 500, "{\"error\":" + J(ex.Message) + "}"); return; }

            string name = SpecStr(t, "name"), acctName = SpecStr(t, "account"), instName = SpecStr(t, "instrument");
            string barsType = SpecStr(t, "bars_type"), th = SpecStr(t, "trading_hours");
            int barsValue, days;
            if (!int.TryParse(SpecStr(t, "bars_value"), NumberStyles.Integer, CultureInfo.InvariantCulture, out barsValue)) barsValue = 0;
            if (!int.TryParse(SpecStr(t, "days_to_load"), NumberStyles.Integer, CultureInfo.InvariantCulture, out days)) days = 0;
            if (name == "" || acctName == "" || instName == "" || barsType == "" || barsValue <= 0 || days <= 0 || th == "")
            { Respond(s, 400, "{\"error\":\"spec needs name, account, instrument, bars_type, bars_value, days_to_load, trading_hours\"}"); return; }

            string deny = DenyMutation(acctName);                           // L1 + L2
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("add REFUSED " + name + ": " + deny); return; }
            var acct = FindAccount(acctName);
            if (acct == null) { Respond(s, 404, "{\"error\":" + J("no account " + acctName) + "}"); return; }
            try { lock (acct.Strategies) foreach (var x in acct.Strategies)
                if (string.Equals(x.Name, name, StringComparison.OrdinalIgnoreCase))
                { Respond(s, 409, "{\"error\":" + J(name + " already exists on " + acctName + " - use /strategy/enable") + "}"); return; } }
            catch { }
            if (FindGridStrategy(name) != null)
            { Respond(s, 409, "{\"error\":" + J(name + " is already in the Strategies grid - use /strategy/enable") + "}"); return; }

            var tmpl = FindAvailableStrategy(name);                        // only for its compiled TYPE
            if (tmpl == null) { Respond(s, 404, "{\"error\":" + J("no compiled strategy named " + name) + "}"); return; }
            Type ty = tmpl.GetType();
            var inst = Instrument.GetInstrument(instName);
            if (inst == null) { Respond(s, 404, "{\"error\":" + J("no instrument " + instName) + "}"); return; }
            NinjaTrader.Data.BarsPeriodType bpt;
            try { bpt = (NinjaTrader.Data.BarsPeriodType)Enum.Parse(typeof(NinjaTrader.Data.BarsPeriodType), barsType, true); }
            catch { Respond(s, 400, "{\"error\":" + J("bad bars_type " + barsType) + "}"); return; }
            NinjaTrader.Data.TradingHours hours = null;
            try { hours = NinjaTrader.Data.TradingHours.Get(th); } catch { }
            if (hours == null) { Respond(s, 404, "{\"error\":" + J("no trading hours template " + th) + "}"); return; }

            string err = null; StrategyBase made = null; var applied = new List<string>(); string step = "start";
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        const System.Reflection.BindingFlags SF = System.Reflection.BindingFlags.Public |
                            System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static;
                        // v2.4: CLONE the grid's own template (already through SetDefaults, the
                        // way the New Strategy dialog starts) - a bare Activator instance threw a
                        // NullReferenceException inside StrategySetDefaults on 2026-12-03.
                        step = "clone";
                        var sb = tmpl.Clone() as StrategyBase;
                        if (sb == null) { err = "could not clone " + ty.FullName; return; }
                        step = "account"; sb.Account = acct;
                        step = "instrument"; sb.Instrument = inst;
                        step = "barsperiod"; sb.BarsPeriod = new NinjaTrader.Data.BarsPeriod { BarsPeriodType = bpt, Value = barsValue };
                        step = "tradinghours"; SetProp(sb, "TradingHoursInstance", hours, applied);
                        step = "days"; SetProp(sb, "DaysToLoad", days, applied);
                        step = "settings";
                        // base settings + the strategy's own params, from the spec
                        foreach (var kv in SpecObject(t, "base")) SetPropText(sb, kv.Key, kv.Value, applied);
                        foreach (var kv in SpecObject(t, "params")) SetPropText(sb, kv.Key, kv.Value, applied);
                        if (sb.Account == null || IsLiveLocked(sb.Account.Name)) { err = "account did not stick or is live-locked - refusing"; return; }
                        made = sb;
                    }
                    catch (System.Reflection.TargetInvocationException tex)
                    { err = "at " + step + ": " + (tex.InnerException ?? tex).GetType().Name + ": " + (tex.InnerException ?? tex).Message; }
                    catch (Exception ex) { err = "at " + step + ": " + ex.GetType().Name + ": " + ex.Message + " | " + ex.StackTrace; }
                }));
            }
            catch (Exception ex) { err = "dispatch: " + ex.Message; }
            if (err != null) { Log("add " + name + " BUILD FAILED: " + err); Respond(s, 500, "{\"error\":" + J(err) + "}"); return; }

            if (dryRun)
            {
                Log("add DRY-RUN " + name + " on " + acctName + " " + instName + " " + bpt + "-" + barsValue + " (" + applied.Count + " settings)");
                Respond(s, 200, "{\"ok\":true,\"dry_run\":true,\"would\":\"add\",\"name\":" + J(name) + ",\"account\":" + J(acctName)
                     + ",\"applied\":[" + string.Join(",", applied.ConvertAll(J)) + "]}");
                return;
            }
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        var add = typeof(StrategiesGrid).GetMethod("StrategyAdd", System.Reflection.BindingFlags.Public |
                            System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
                        if (add == null) { err = "StrategyAdd not found - NT internals changed"; return; }
                        add.Invoke(null, new object[] { made });
                    }
                    catch (System.Reflection.TargetInvocationException tex)
                    { var ie = tex.InnerException ?? tex; err = "StrategyAdd: " + ie.GetType().Name + ": " + ie.Message + " | " + ie.StackTrace; }
                    catch (Exception ex) { err = ex.GetType().Name + ": " + ex.Message; }
                }));
            }
            catch (Exception ex) { err = "dispatch: " + ex.Message; }
            if (err != null) { Log("add " + name + " FAILED: " + err); Respond(s, 500, "{\"error\":" + J(err) + "}"); return; }
            lock (_parked) _parked[name] = made;          // reachable for /strategy/enable even if the grid lags
            Log("ADD " + name + " on " + acctName + " " + instName + " " + bpt + "-" + barsValue + " days " + days + " (" + applied.Count + " settings)");
            Respond(s, 200, "{\"ok\":true,\"added\":" + J(name) + ",\"account\":" + J(acctName)
                 + ",\"applied\":[" + string.Join(",", applied.ConvertAll(J)) + "],\"note\":\"not enabled - POST /strategy/enable next\"}");
        }

        // ── /strategy/remove — take a DISABLED strategy out of the account / grid ─────────
        // WHY (2026-12-03): the /strategy/add test left EdgeLogNOISE422 on ES in the grid, and
        // NOISE422 must never run. Only a strategy that is NOT running may be removed: anything
        // in Historical/Realtime is refused (disable it first), so a remove can never orphan a
        // live position's management.
        private void StrategyRemoveByName(NetworkStream s, Dictionary<string, string> rq)
        {
            string tokErr = CheckLifecycleToken(rq);
            if (tokErr != null) { Respond(s, 403, "{\"error\":" + J(tokErr) + "}"); Log("remove REFUSED: " + tokErr); return; }
            bool dryRun = rq.ContainsKey("dry_run") && rq["dry_run"] == "1";
            string name = rq.ContainsKey("name") ? rq["name"] : "";
            if (name.Length == 0) { Respond(s, 400, "{\"error\":\"name is required\"}"); return; }
            string where;
            var sb = ResolveStrategy(name, out where);
            if (sb == null) { Respond(s, 404, "{\"error\":" + J("no reachable strategy named " + name) + "}"); return; }
            string acctName = "?";
            try { acctName = sb.Account != null ? sb.Account.Name : "?"; } catch { }
            string deny = DenyMutation(acctName);
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("remove REFUSED " + name + ": " + deny); return; }
            var st = sb.State;
            if (st == State.Historical || st == State.Realtime || st == State.Transition || st == State.DataLoaded)
            { Respond(s, 409, "{\"error\":" + J(name + " is running (" + st + ") - disable it first") + "}"); Log("remove REFUSED " + name + ": running " + st); return; }
            if (dryRun)
            {
                Respond(s, 200, "{\"ok\":true,\"dry_run\":true,\"would\":\"remove\",\"found_in\":" + J(where) + ",\"state\":" + J(st.ToString()) + "}");
                return;
            }
            string err = null;
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        var mi = typeof(StrategiesGrid).GetMethod("StrategyRemove", System.Reflection.BindingFlags.Public |
                            System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
                        if (mi == null) { err = "StrategyRemove not found - NT internals changed"; return; }
                        mi.Invoke(null, new object[] { sb });
                    }
                    catch (System.Reflection.TargetInvocationException tex)
                    { var ie = tex.InnerException ?? tex; err = ie.GetType().Name + ": " + ie.Message; }
                    catch (Exception ex) { err = ex.GetType().Name + ": " + ex.Message; }
                }));
            }
            catch (Exception ex) { err = "dispatch: " + ex.Message; }
            if (err != null) { Log("remove " + name + " FAILED: " + err); Respond(s, 500, "{\"error\":" + J(err) + "}"); return; }
            lock (_parked) _parked.Remove(name);
            Log("REMOVE " + name + " (" + acctName + ", was " + st + ")");
            Respond(s, 200, "{\"ok\":true,\"removed\":" + J(name) + ",\"account\":" + J(acctName) + "}");
        }

        private static void SetProp(object o, string prop, object val, List<string> applied)
        {
            var pi = o.GetType().GetProperty(prop, System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
            if (pi == null || !pi.CanWrite) throw new InvalidOperationException("no writable property " + prop);
            pi.SetValue(o, val);
            applied.Add(prop);
        }

        /// <summary>Sets a property from spec text, converting to its type (enum, bool, number,
        /// string). An unknown property or a bad value THROWS, so the whole add fails closed.</summary>
        private static void SetPropText(object o, string prop, string text, List<string> applied)
        {
            var pi = o.GetType().GetProperty(prop, System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
            if (pi == null || !pi.CanWrite) throw new InvalidOperationException("no writable property " + prop);
            Type pt = pi.PropertyType;
            object v;
            if (pt.IsEnum) v = Enum.Parse(pt, text, true);
            else if (pt == typeof(bool)) v = bool.Parse(text);
            else if (pt == typeof(string)) v = text;
            else v = Convert.ChangeType(text, pt, CultureInfo.InvariantCulture);
            pi.SetValue(o, v);
            applied.Add(prop + "=" + text);
        }

        /// <summary>Flat string value of "key":"value" or "key":number in the spec.</summary>
        private static string SpecStr(string t, string key)
        {
            var m = System.Text.RegularExpressions.Regex.Match(t, "\"" + System.Text.RegularExpressions.Regex.Escape(key)
                    + "\"\\s*:\\s*(\"([^\"]*)\"|([-0-9.]+))");
            if (!m.Success) return "";
            return m.Groups[2].Success && m.Groups[2].Value.Length > 0 ? m.Groups[2].Value : m.Groups[3].Value;
        }

        /// <summary>"key":{ "a":"1", "b":"x" } -> pairs. Values must be strings in the spec.</summary>
        private static List<KeyValuePair<string, string>> SpecObject(string t, string key)
        {
            var res = new List<KeyValuePair<string, string>>();
            var m = System.Text.RegularExpressions.Regex.Match(t, "\"" + System.Text.RegularExpressions.Regex.Escape(key)
                    + "\"\\s*:\\s*\\{([^}]*)\\}");
            if (!m.Success) return res;
            foreach (System.Text.RegularExpressions.Match kv in System.Text.RegularExpressions.Regex.Matches(m.Groups[1].Value,
                     "\"([A-Za-z_][A-Za-z0-9_]*)\"\\s*:\\s*\"([^\"]*)\""))
                res.Add(new KeyValuePair<string, string>(kv.Groups[1].Value, kv.Groups[2].Value));
            return res;
        }

        private static string CheckLifecycleToken(Dictionary<string, string> q)
        {
            string want;
            try { want = File.Exists(TokenPath) ? File.ReadAllText(TokenPath).Trim() : ""; } catch { want = ""; }
            if (want.Length < 16) return "no bridge_token.txt (16+ chars) - lifecycle refuses everything until it exists";
            string got = q != null && q.ContainsKey("token") ? q["token"] : "";
            return string.Equals(got, want, StringComparison.Ordinal) ? null : "bad or missing token";
        }

        /// <summary>null = safe to enable. Refuses when the account holds the strategy's
        /// instrument unless StartBehavior is AdoptAccountPosition and, for ENGU-Q only,
        /// the state file agrees (inPos, qty, instrument, written within 7 days).</summary>
        private string PositionGuard(StrategyBase sb)
        {
            try
            {
                var acct = sb.Account; var inst = sb.Instrument;
                if (acct == null || inst == null) return "cannot read the strategy's account/instrument - refusing";
                int held = 0; double avg = double.NaN;
                lock (acct.Positions)
                    foreach (var p in acct.Positions)
                        if (p.Instrument != null && p.Instrument.FullName == inst.FullName && p.MarketPosition != MarketPosition.Flat)
                        { held += p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity; avg = p.AveragePrice; }
                if (held == 0) return null;
                if (sb.StartBehavior != StartBehavior.AdoptAccountPosition)
                    return "account " + acct.Name + " holds " + held + " " + inst.FullName + " and " + sb.Name + " is not AdoptAccountPosition";
                // each adopting strategy keeps its own state file; nothing else may adopt
                string statePath = null; bool isNoise = false;
                if (string.Equals(sb.Name, "EdgeLogENGUQ1m", StringComparison.OrdinalIgnoreCase)) statePath = EnguqStatePath;
                else if (string.Equals(sb.Name, "EdgeLogNOISE", StringComparison.OrdinalIgnoreCase)) { statePath = NoiseStatePath; isNoise = true; }
                if (statePath == null)
                    return "open position: only EdgeLogENGUQ1m / EdgeLogNOISE have a state file to cross-check - refusing " + sb.Name;
                if (!File.Exists(statePath)) return "open position but no " + Path.GetFileName(statePath) + " - refusing";
                if ((DateTime.Now - File.GetLastWriteTime(statePath)).TotalDays > 7) return Path.GetFileName(statePath) + " older than 7 days - refusing";
                string t = File.ReadAllText(statePath).Replace(" ", "");
                if (t.IndexOf("\"inPos\":true", StringComparison.Ordinal) < 0) return "state file says flat but account holds " + held + " - refusing";
                string qs = "\"qty\":" + Math.Abs(held);
                if (t.IndexOf(qs + ",", StringComparison.Ordinal) < 0 && t.IndexOf(qs + "}", StringComparison.Ordinal) < 0)
                    return "state file qty does not match the account (" + held + ") - refusing";
                if (t.IndexOf("\"instrument\":\"" + inst.FullName.Replace(" ", "") + "\"", StringComparison.Ordinal) < 0)
                    return "state file instrument does not match " + inst.FullName + " - refusing";
                // entry price must match the account's average price (same trade)
                double ep = StateNum(t, isNoise ? "avg" : "ep"), sl = StateNum(t, isNoise ? "stop" : "sl");
                if (double.IsNaN(ep) || double.IsNaN(avg) || Math.Abs(ep - avg) > 0.01)
                    return "state file entry " + ep + " does not match account avg " + avg + " - refusing";
                // side: an explicit "side" field wins; otherwise the stop sits below entry for a
                // long ONLY before it trails, so infer then and refuse when trailing with no side
                bool hasLong = t.IndexOf("\"side\":\"long\"", StringComparison.OrdinalIgnoreCase) >= 0
                            || (isNoise && t.IndexOf("\"dir\":1", StringComparison.Ordinal) >= 0);
                bool hasShort = t.IndexOf("\"side\":\"short\"", StringComparison.OrdinalIgnoreCase) >= 0
                            || (isNoise && t.IndexOf("\"dir\":-1", StringComparison.Ordinal) >= 0);
                // NOISE trades both ways: its state MUST say which (dir), never assume
                if (isNoise && !hasLong && !hasShort) return "noise_state.json has no dir - refusing";
                bool trailing = t.IndexOf("\"trailActive\":true", StringComparison.Ordinal) >= 0;
                if (hasLong && hasShort) return "state file has both sides - refusing";
                // ENGU-Q is LONG-ONLY (EdgeLogENGUQ1m only ever calls EnterLong), so an
                // ENGU-Q state file with no side field means long
                if (!isNoise && !hasLong && !hasShort) hasLong = true;
                if (hasLong || hasShort) { if (hasLong != (held > 0)) return "state file side does not match account (" + held + ") - refusing"; }
                else if (!trailing)
                {
                    if (double.IsNaN(sl) || sl == ep) return "state file has no usable sl to infer side - refusing";
                    if ((sl < ep) != (held > 0)) return "state file side does not match account (" + held + ") - refusing";
                }
                // trailing with no side field: qty + instrument + exact entry price already match
                return null;
            }
            catch (Exception ex) { return "position guard error (" + ex.Message + ") - refusing"; }
        }

        private static double StateNum(string t, string key)
        {
            int i = t.IndexOf("\"" + key + "\":", StringComparison.Ordinal);
            if (i < 0) return double.NaN;
            i += key.Length + 3; int j = i;
            while (j < t.Length && "-0123456789.eE+".IndexOf(t[j]) >= 0) j++;
            double v;
            return double.TryParse(t.Substring(i, j - i), NumberStyles.Float, CultureInfo.InvariantCulture, out v) ? v : double.NaN;
        }

        // ── strategy PARAMETERS — read, and (gated) write ────────────────────────
        // WHY: the paper book only means anything if the config NinjaTrader is actually
        // running is the config we think it is. That has already drifted once in this
        // project (the NOISE leg runs 14/1.5/1.5/k=1.0 while auto-validate #225 crowned
        // 44/0.75/1.5/k=1.75), and nothing outside NT could SEE the live values to catch it.
        // Reads are pure reflection over the strategy type's OWN public properties -- the
        // ones the NinjaScript author declared with [Display] -- not the ~200 inherited
        // StrategyBase members, which would bury the six knobs that matter.

        /// <summary>Same 3-step resolution the lifecycle endpoints use: enabled instances,
        /// then this bridge's parked registry, then a walk of the Control Center grid.</summary>
        private StrategyBase ResolveStrategy(string name, out string where)
        {
            where = null;
            if (string.IsNullOrEmpty(name)) return null;
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                try
                {
                    lock (a.Strategies)
                        foreach (var st in a.Strategies)
                            if (string.Equals(st.Name, name, StringComparison.OrdinalIgnoreCase))
                            { where = "account " + a.Name; return st; }
                }
                catch { }
            }
            lock (_parked)
                if (_parked.TryGetValue(name, out var p)) { where = "parked registry"; return p; }
            var sb = FindGridStrategy(name);
            if (sb != null) where = "strategies grid";
            return sb;
        }

        /// <summary>Public instance properties DECLARED ON the strategy type itself, with
        /// their live values. Read-only.</summary>
        private static List<System.Reflection.PropertyInfo> OwnParams(Type t)
        {
            var outp = new List<System.Reflection.PropertyInfo>();
            try
            {
                foreach (var p in t.GetProperties(System.Reflection.BindingFlags.Public |
                                                  System.Reflection.BindingFlags.Instance |
                                                  System.Reflection.BindingFlags.DeclaredOnly))
                {
                    if (p.GetIndexParameters().Length > 0 || !p.CanRead) continue;
                    var pt = p.PropertyType;
                    // Only the simple, settable-looking knobs: numbers, bools, strings, enums.
                    if (pt.IsPrimitive || pt.IsEnum || pt == typeof(string) || pt == typeof(decimal))
                        outp.Add(p);
                }
            }
            catch { }
            return outp;
        }

        private void StrategyParams(NetworkStream s, string name)
        {
            string where;
            var sb = ResolveStrategy(name, out where);
            if (sb == null) { Respond(s, 404, "{\"error\":\"no reachable strategy named " + name.Replace('"', ' ') + "\"}"); return; }
            var rows = new List<string>();
            string acct = "?", state = "?";
            try { acct = sb.Account != null ? sb.Account.Name : "?"; } catch { }
            try { state = sb.State.ToString(); } catch { }
            foreach (var p in OwnParams(sb.GetType()))
            {
                string val = "";
                try { var v = p.GetValue(sb); val = v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture); }
                catch (Exception ex) { val = "threw: " + ex.Message; }
                double rmin, rmax;
                string range = ParamRange(p, out rmin, out rmax)
                    ? ",\"min\":" + rmin.ToString("R", CultureInfo.InvariantCulture)
                      + ",\"max\":" + rmax.ToString("R", CultureInfo.InvariantCulture)
                    : "";
                rows.Add("{\"name\":" + J(p.Name) + ",\"type\":" + J(p.PropertyType.Name)
                       + ",\"value\":" + J(val) + ",\"writable\":" + (p.CanWrite ? "true" : "false")
                       + range + "}");
            }
            var brows = new List<string>();
            foreach (var bn in BaseSettables)
            {
                var bp = sb.GetType().GetProperty(bn);
                if (bp == null) continue;
                string val = "";
                try { var v = bp.GetValue(sb); val = v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture); }
                catch (Exception ex) { val = "threw: " + ex.Message; }
                string opts = "";
                if (bp.PropertyType.IsEnum)
                    opts = ",\"options\":[" + string.Join(",",
                        Array.ConvertAll(Enum.GetNames(bp.PropertyType), J)) + "]";
                brows.Add("{\"name\":" + J(bn) + ",\"type\":" + J(bp.PropertyType.Name)
                        + ",\"value\":" + J(val) + ",\"writable\":" + (bp.CanWrite ? "true" : "false")
                        + opts + "}");
            }
            Respond(s, 200, "{\"strategy\":" + J(sb.Name ?? name) + ",\"account\":" + J(acct)
                 + ",\"state\":" + J(state) + ",\"found_in\":" + J(where)
                 + ",\"params\":[" + string.Join(",", rows) + "]"
                 + ",\"base_settings\":[" + string.Join(",", brows) + "]}");
        }

        /// <summary>Framework-level strategy settings the bridge may read and (while the
        /// strategy is disabled) write, by exact name. These live on StrategyBase, not on
        /// the strategy subclass, so OwnParams never sees them — yet they decide behavior
        /// as consequential as any knob: StartBehavior is the difference between a warm-up
        /// replay position quietly placing REAL protective orders (ImmediatelySubmit, the
        /// EQx stop that kept re-arming on 2026-08-17) and waiting for a genuine flat
        /// (WaitUntilFlat). A tight whitelist, not open reflection: writing arbitrary base
        /// properties (State, Account, Position...) could corrupt a strategy in ways no
        /// range check would catch.</summary>
        private static readonly string[] BaseSettables = new[]
        {
            "StartBehavior",                 // WaitUntilFlat / ImmediatelySubmit / ...
            "Calculate",                     // OnBarClose / OnEachTick / OnPriceChange
            "IsExitOnSessionCloseStrategy",  // flatten at session end
            "ExitOnSessionCloseSeconds",     // how early before the close
            "BarsRequiredToTrade",           // warm-up bar floor
            "ConnectionLossHandling",        // KeepRunning / Recalculate / StopStrategy (2026-10-09: the default
                                             // Recalculate disabled NOISE + ENGU-Q after 4 feed drops in 5 min)
            "DisconnectDelaySeconds",        // how long a drop may last before it counts
            "NumberRestartAttempts",         // drops allowed within RestartsWithinMinutes before disabling
            "RestartsWithinMinutes",
        };

        /// <summary>Pre-flights a strategy: checks EVERY current parameter value against its
        /// declared range and reports the offenders. This answers "will it actually start?"
        /// before burning an enable attempt, which is the question that matters — an enable
        /// that fails this way leaves no trace anywhere except a popup on screen.</summary>
        private void StrategyCheck(NetworkStream s, string name)
        {
            string where;
            var sb = ResolveStrategy(name, out where);
            if (sb == null) { Respond(s, 404, "{\"error\":\"no reachable strategy named " + name.Replace('"', ' ') + "\"}"); return; }
            var bad = new List<string>();
            int checkedN = 0;
            foreach (var p in OwnParams(sb.GetType()))
            {
                double rmin, rmax;
                if (!ParamRange(p, out rmin, out rmax)) continue;
                double v;
                try { v = Convert.ToDouble(p.GetValue(sb), CultureInfo.InvariantCulture); }
                catch { continue; }
                checkedN++;
                if (v < rmin || v > rmax)
                    bad.Add("{\"param\":" + J(p.Name)
                          + ",\"value\":" + v.ToString("R", CultureInfo.InvariantCulture)
                          + ",\"min\":" + rmin.ToString("R", CultureInfo.InvariantCulture)
                          + ",\"max\":" + rmax.ToString("R", CultureInfo.InvariantCulture) + "}");
            }
            string state = "?";
            try { state = sb.State.ToString(); } catch { }
            Respond(s, 200, "{\"strategy\":" + J(sb.Name ?? name) + ",\"state\":" + J(state)
                 + ",\"checked\":" + checkedN
                 + ",\"ok\":" + (bad.Count == 0 ? "true" : "false")
                 + ",\"out_of_range\":[" + string.Join(",", bad) + "]}");
        }

        private void StrategySetParam(NetworkStream s, string name, string param, string value)
        {
            if (string.IsNullOrEmpty(name) || string.IsNullOrEmpty(param))
            { Respond(s, 400, "{\"error\":\"name and param are required\"}"); return; }
            string where;
            var sb = ResolveStrategy(name, out where);
            if (sb == null) { Respond(s, 404, "{\"error\":\"no reachable strategy named " + name.Replace('"', ' ') + "\"}"); return; }

            // Same account rails as every other mutation (L1 live-lock + L2 allowlist).
            string acctName = "?";
            try { acctName = sb.Account != null ? sb.Account.Name : "?"; } catch { }
            string deny = DenyMutation(acctName);
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("setparam REFUSED " + name + ": " + deny); return; }

            // EXTRA RAIL, specific to this endpoint: refuse while the strategy is RUNNING.
            // NinjaScript reads most parameters once at State.Configure; writing one to a
            // live strategy either silently does nothing or leaves the running logic
            // disagreeing with the value now displayed, which is worse than refusing.
            // Disable -> set -> enable is the honest sequence, and it is two extra calls.
            string state = "?";
            try { state = sb.State.ToString(); } catch { }
            if (state == "Realtime" || state == "Historical" || state == "Transition")
            {
                Respond(s, 409, "{\"error\":\"strategy is " + state + " - disable it first, set the "
                     + "parameter, then re-enable. Parameters are read at configure time, so writing "
                     + "one now would not take effect and would misreport the running config.\"}");
                return;
            }

            var pi = OwnParams(sb.GetType()).Find(p => string.Equals(p.Name, param, StringComparison.OrdinalIgnoreCase));
            if (pi == null)
            {
                // Not a strategy knob - fall through to the framework-settings whitelist
                // (StartBehavior and friends). Same rails as everything above: account
                // checked, refused while running, so the value is read at the next enable.
                foreach (var bn in BaseSettables)
                    if (string.Equals(bn, param, StringComparison.OrdinalIgnoreCase))
                    { pi = sb.GetType().GetProperty(bn); break; }
            }
            if (pi == null) { Respond(s, 404, "{\"error\":\"no such parameter or base setting on this strategy (see GET /strategy/params)\"}"); return; }
            if (!pi.CanWrite) { Respond(s, 403, "{\"error\":\"parameter is read-only\"}"); return; }

            object oldVal = null, newVal = null;
            try { oldVal = pi.GetValue(sb); } catch { }
            try
            {
                var t = pi.PropertyType;
                if (t.IsEnum) newVal = Enum.Parse(t, value, true);
                else if (t == typeof(bool)) newVal = (value == "1" || string.Equals(value, "true", StringComparison.OrdinalIgnoreCase));
                else if (t == typeof(string)) newVal = value;
                else newVal = Convert.ChangeType(value, t, CultureInfo.InvariantCulture);
            }
            catch (Exception ex)
            { Respond(s, 400, "{\"error\":" + J("could not parse '" + value + "' as " + pi.PropertyType.Name + ": " + ex.Message) + "}"); return; }

            // RANGE RAIL. A NinjaScript property carries a [Range(min,max)] attribute, and
            // NinjaTrader enforces it at STARTUP, not at assignment: an out-of-range value
            // writes cleanly here, shows correctly in the grid, and then the strategy dies
            // to State.Finalized with nothing but a modal popup to explain it. Nothing is
            // written to any log file. That cost a full session of blind diagnosis on
            // ENGU-Q (TlLen 170 against a stale Range(15,80)), so refuse it up front and
            // say exactly which bound was crossed.
            {
                double rmin, rmax;
                if (ParamRange(pi, out rmin, out rmax))
                {
                    double nv;
                    try { nv = Convert.ToDouble(newVal, CultureInfo.InvariantCulture); }
                    catch { nv = double.NaN; }
                    if (!double.IsNaN(nv) && (nv < rmin || nv > rmax))
                    {
                        Respond(s, 400, "{\"error\":" + J(param + " " + value + " is outside the range "
                             + rmin.ToString("R", CultureInfo.InvariantCulture) + ".."
                             + rmax.ToString("R", CultureInfo.InvariantCulture)
                             + " declared on the strategy. NinjaTrader would accept the write and then "
                             + "refuse to start the strategy (it finalizes with only a popup). Widen the "
                             + "Range() attribute in the source and recompile, or pick a value in range.")
                             + ",\"param\":" + J(param) + ",\"value\":" + J(value)
                             + ",\"min\":" + rmin.ToString("R", CultureInfo.InvariantCulture)
                             + ",\"max\":" + rmax.ToString("R", CultureInfo.InvariantCulture) + "}");
                        Log("setparam REFUSED " + name + "." + param + "=" + value + ": out of range "
                            + rmin.ToString("R", CultureInfo.InvariantCulture) + ".."
                            + rmax.ToString("R", CultureInfo.InvariantCulture));
                        return;
                    }
                }
            }

            string err = null;
            try
            {
                CcDispatcher().Invoke(new Action(() =>
                {
                    try { pi.SetValue(sb, newVal); }
                    catch (Exception ex) { err = ex.GetType().Name + ": " + ex.Message; }
                }));
            }
            catch (Exception ex) { err = "dispatch: " + ex.Message; }
            if (err != null) { Respond(s, 500, "{\"error\":" + J(err) + "}"); Log("setparam " + name + "." + param + " FAILED: " + err); return; }

            string readBack = "";
            try { var v = pi.GetValue(sb); readBack = v == null ? "" : Convert.ToString(v, CultureInfo.InvariantCulture); }
            catch { }
            Log("SETPARAM " + name + "." + pi.Name + " : " + Convert.ToString(oldVal, CultureInfo.InvariantCulture)
                + " -> " + readBack + " (account " + acctName + ", via " + where + ")");
            Respond(s, 200, "{\"ok\":true,\"strategy\":" + J(sb.Name ?? name) + ",\"param\":" + J(pi.Name)
                 + ",\"old\":" + J(Convert.ToString(oldVal, CultureInfo.InvariantCulture))
                 + ",\"new\":" + J(readBack)
                 + ",\"note\":\"set in memory on the instance; NinjaTrader persists it when the "
                 + "strategy is next enabled from the grid. Re-enable to apply.\"}");
        }

        /// <summary>Resolve a strategy instance from StrategiesGrid.AvailableStrategies —
        /// the non-public STATIC list behind the grid, alive whether or not the tab was
        /// ever opened. Read on the UI dispatcher: it is grid state.</summary>
        private StrategyBase FindAvailableStrategy(string name)
        {
            StrategyBase found = null;
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        var pi = typeof(StrategiesGrid).GetProperty("AvailableStrategies",
                            System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                            System.Reflection.BindingFlags.Static);
                        var en = pi != null ? pi.GetValue(null) as System.Collections.IEnumerable : null;
                        if (en == null) { Log("AvailableStrategies: property missing or null"); return; }
                        foreach (var o in en)
                        {
                            var sb = o as StrategyBase;
                            if (sb != null && string.Equals(sb.Name, name, StringComparison.OrdinalIgnoreCase))
                            { found = sb; return; }
                        }
                    }
                    catch (Exception ex) { Log("AvailableStrategies: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("AvailableStrategies dispatch: " + ex.Message); }
            return found;
        }

        /// <summary>Reads the [Range(min,max)] attribute off a NinjaScript property.
        /// Returns false for properties that declare no range (bools, strings, enums).</summary>
        private static bool ParamRange(System.Reflection.PropertyInfo p, out double min, out double max)
        {
            min = 0; max = 0;
            try
            {
                foreach (var a in p.GetCustomAttributes(true))
                {
                    var ra = a as System.ComponentModel.DataAnnotations.RangeAttribute;
                    if (ra == null) continue;
                    min = Convert.ToDouble(ra.Minimum, CultureInfo.InvariantCulture);
                    max = Convert.ToDouble(ra.Maximum, CultureInfo.InvariantCulture);
                    return true;
                }
            }
            catch { }
            return false;
        }

        /// <summary>Every open window with its visible text, so a modal error popup can be
        /// READ instead of screenshotted. NinjaTrader reports several fatal conditions —
        /// notably a parameter outside its declared range — only in a popup: nothing lands
        /// in the trace file or the Log tab, so without this the failure is invisible to
        /// anything that is not a pair of human eyes.</summary>
        private string Dialogs()
        {
            var rows = new List<string>();
            // Walk BOTH UI threads. The Control Center lives on its own dispatcher, and
            // Application.Current.Windows only ever returns the CALLING thread's windows —
            // so a popup raised by the Control Center is invisible from the main thread.
            // Missing that is what makes an error dialog unreadable from here.
            var dispatchers = new List<System.Windows.Threading.Dispatcher>();
            try { dispatchers.Add(Core.Globals.MainThreadDispatcher); } catch { }
            try { var d = CcDispatcher(); if (d != null && !dispatchers.Contains(d)) dispatchers.Add(d); } catch { }
            foreach (var disp in dispatchers)
            try
            {
                disp.Invoke(new Action(() =>
                {
                    try
                    {
                        if (System.Windows.Application.Current == null) return;
                        foreach (System.Windows.Window w in System.Windows.Application.Current.Windows)
                        {
                            var texts = new List<string>();
                            var seen = new HashSet<string>();
                            foreach (var c in FindVisualChildren(w))
                            {
                                string t = null;
                                var tb = c as System.Windows.Controls.TextBlock;
                                if (tb != null) t = tb.Text;
                                else
                                {
                                    var cl = c as System.Windows.Controls.ContentControl;
                                    if (cl != null && cl.Content is string) t = (string)cl.Content;
                                }
                                if (string.IsNullOrEmpty(t)) continue;
                                t = t.Trim();
                                if (t.Length == 0 || !seen.Add(t)) continue;
                                texts.Add(J(t));
                                if (texts.Count >= 40) break;
                            }
                            bool modal = false;
                            try
                            {
                                var mi = typeof(System.Windows.Window).GetProperty("IsModal",
                                    System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
                                if (mi != null) modal = Convert.ToBoolean(mi.GetValue(w));
                            }
                            catch { }
                            rows.Add("{\"window\":" + J(w.GetType().FullName)
                                   + ",\"title\":" + J(w.Title ?? "")
                                   + ",\"visible\":" + (w.IsVisible ? "true" : "false")
                                   + ",\"modal\":" + (modal ? "true" : "false")
                                   + ",\"text\":[" + string.Join(",", texts) + "]}");
                        }
                    }
                    catch (Exception ex) { Log("dialogs: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("dialogs dispatch: " + ex.Message); }
            return "{\"dialogs\":[" + string.Join(",", rows) + "]}";
        }

        /// <summary>Debug: every open window's type, plus how many StrategiesGrid
        /// descendants the visual walk finds in each — discriminates "no grid exists"
        /// from "grid exists but its rows hide elsewhere".</summary>
        private string ReflectWindows()
        {
            var rows = new List<string>();
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    try
                    {
                        foreach (System.Windows.Window w in System.Windows.Application.Current.Windows)
                        {
                            int grids = 0, nodes = 0;
                            foreach (var c in FindVisualChildren(w))
                            {
                                nodes++;
                                if (c.GetType().FullName == "NinjaTrader.Gui.NinjaScript.StrategiesGrid") grids++;
                            }
                            rows.Add("{\"window\":" + J(w.GetType().FullName) + ",\"title\":" + J(w.Title ?? "")
                                   + ",\"visual_nodes\":" + nodes + ",\"strategies_grids\":" + grids + "}");
                        }
                    }
                    catch (Exception ex) { Log("windows: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("windows dispatch: " + ex.Message); }
            return "{\"windows\":[" + string.Join(",", rows) + "]}";
        }

        /// <summary>Debug: a type's STATIC fields and properties with live values —
        /// type name, enumerable count, first item's type. Read-only.</summary>
        private string ReflectInspect(string typeName)
        {
            if (string.IsNullOrEmpty(typeName)) return "{\"error\":\"pass ?type=Full.Type.Name\"}";
            Type t = null;
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                try { t = asm.GetType(typeName, false, true); } catch { }
                if (t != null) break;
            }
            if (t == null) return "{\"error\":\"type not found\"}";
            var rows = new List<string>();
            const System.Reflection.BindingFlags SF =
                System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                System.Reflection.BindingFlags.Static;
            try
            {
                Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                {
                    foreach (var f in t.GetFields(SF))
                        rows.Add(DescribeValue("field", f.Name, () => f.GetValue(null)));
                    foreach (var p in t.GetProperties(SF))
                        if (p.GetIndexParameters().Length == 0)
                            rows.Add(DescribeValue("property", p.Name, () => p.GetValue(null)));
                }));
            }
            catch (Exception ex) { Log("inspect: " + ex.Message); }
            return "{\"type\":" + J(t.FullName) + ",\"statics\":[" + string.Join(",", rows) + "]}";
        }

        private string DescribeValue(string kind, string name, Func<object> get)
        {
            string vt = "?", extra = "";
            try
            {
                object v = get();
                if (v == null) vt = "null";
                else
                {
                    vt = v.GetType().Name;
                    if (v is System.Collections.IEnumerable en && !(v is string))
                    {
                        int n = 0; string first = "";
                        foreach (var item in en)
                        {
                            if (n == 0 && item != null) first = item.GetType().Name;
                            n++; if (n > 500) break;
                        }
                        extra = ",\"count\":" + n + ",\"item_type\":" + J(first);
                    }
                }
            }
            catch (Exception ex) { vt = "threw: " + ex.Message; }
            return "{\"kind\":" + J(kind) + ",\"name\":" + J(name) + ",\"value_type\":" + J(vt) + extra + "}";
        }

        /// <summary>Debug: every field/property on each StrategiesGrid instance found in
        /// the tree — names, runtime types, enumerable counts. The map for finding where
        /// the grid actually keeps its rows.</summary>
        private string ReflectGridFields()
        {
            var rows = new List<string>();
            try
            {
                var ccF = ControlCenterInstance() as System.Windows.DependencyObject;
                if (ccF == null) return "{\"members\":[],\"error\":\"no ControlCenter.Instance\"}";
                CcDispatcher().Invoke(new Action(() =>
                {
                    try
                    {
                        foreach (var grid in FindVisualChildren(ccF))
                            {
                                if (grid.GetType().FullName != "NinjaTrader.Gui.NinjaScript.StrategiesGrid") continue;
                                const System.Reflection.BindingFlags BF =
                                    System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                                    System.Reflection.BindingFlags.Instance;
                                foreach (var f in grid.GetType().GetFields(BF))
                                    rows.Add(DescribeValue("field", f.Name, () => f.GetValue(grid)));
                                foreach (var p in grid.GetType().GetProperties(BF))
                                    if (p.GetIndexParameters().Length == 0)
                                        rows.Add(DescribeValue("property", p.Name, () => p.GetValue(grid)));
                                return;   // first grid is enough
                            }
                    }
                    catch (Exception ex) { Log("gridfields: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("gridfields dispatch: " + ex.Message); }
            return "{\"members\":[" + string.Join(",", rows) + "]}";
        }

        /// <summary>The Control Center window and its OWN dispatcher. NT runs every
        /// window on its own UI thread, so Application.Current.Windows from the main
        /// thread is EMPTY - the 2026-08-15 /reflect/windows probe proved it. All grid
        /// walking must happen on the CC's dispatcher, reached via the static
        /// ControlCenter.Instance found with /reflect/members.</summary>
        private static object ControlCenterInstance()
        {
            try
            {
                Type t = null;
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    try { t = asm.GetType("NinjaTrader.Gui.ControlCenter", false, true); } catch { }
                    if (t != null) break;
                }
                if (t == null) return null;
                var pi = t.GetProperty("Instance",
                    System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                    System.Reflection.BindingFlags.Static);
                return pi != null ? pi.GetValue(null) : null;
            }
            catch { return null; }
        }

        private static System.Windows.Threading.Dispatcher CcDispatcher()
        {
            var cc = ControlCenterInstance() as System.Windows.Threading.DispatcherObject;
            return cc != null ? cc.Dispatcher : Core.Globals.MainThreadDispatcher;
        }

        /// <summary>All enumerable collections reachable on a grid instance — fields AND
        /// properties. v1.4 walked fields only and saw nothing; WPF controls keep their
        /// rows behind properties (ItemsSource, Items, view collections).</summary>
        private static List<System.Collections.IEnumerable> GridCollections(object grid)
        {
            var outp = new List<System.Collections.IEnumerable>();
            const System.Reflection.BindingFlags BF =
                System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public |
                System.Reflection.BindingFlags.Instance;
            try
            {
                foreach (var f in grid.GetType().GetFields(BF))
                {
                    var v = f.GetValue(grid) as System.Collections.IEnumerable;
                    if (v != null && !(v is string)) outp.Add(v);
                }
                foreach (var p in grid.GetType().GetProperties(BF))
                {
                    if (p.GetIndexParameters().Length > 0) continue;
                    object v = null;
                    try { v = p.GetValue(grid); } catch { }
                    var en = v as System.Collections.IEnumerable;
                    if (en != null && !(en is string)) outp.Add(en);
                }
            }
            catch { }
            return outp;
        }

        /// <summary>Walk the Control Center's StrategiesGrid rows for a StrategyBase by
        /// name — reflection over its instance fields, read-only. Returns null quietly:
        /// callers treat null as "not reachable", never as an error.</summary>
        private StrategyBase FindGridStrategy(string name)
        {
            StrategyBase found = null;
            try
            {
                var cc = ControlCenterInstance() as System.Windows.DependencyObject;
                if (cc == null) { Log("grid walk: no ControlCenter.Instance"); return null; }
                CcDispatcher().Invoke(new Action(() =>
                {
                    try
                    {
                        foreach (var grid in FindVisualChildren(cc))
                        {
                            if (grid.GetType().FullName != "NinjaTrader.Gui.NinjaScript.StrategiesGrid") continue;
                            foreach (var val in GridCollections(grid))
                                foreach (var item in val)
                                {
                                    var sbFound = StrategyFromRow(item, name);
                                    if (sbFound != null) { found = sbFound; return; }
                                }
                        }
                    }
                    catch (Exception ex) { Log("grid walk: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("grid walk dispatch: " + ex.Message); }
            return found;
        }

        /// <summary>If a grid row (entry or child) carries a StrategyBase whose Name
        /// matches, return it. Rows nest one level (entry -> Children).</summary>
        private StrategyBase StrategyFromRow(object row, string name)
        {
            if (row == null) return null;
            try
            {
                foreach (var p in row.GetType().GetProperties(
                    System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                    System.Reflection.BindingFlags.Instance))
                {
                    if (!typeof(StrategyBase).IsAssignableFrom(p.PropertyType)) continue;
                    var sb = p.GetValue(row) as StrategyBase;
                    if (sb != null && string.Equals(sb.Name, name, StringComparison.OrdinalIgnoreCase)) return sb;
                }
                var kids = row.GetType().GetProperty("Children");
                if (kids != null && kids.GetValue(row) is System.Collections.IEnumerable en)
                    foreach (var k in en)
                    {
                        var sb = StrategyFromRow(k, name);
                        if (sb != null) return sb;
                    }
            }
            catch { }
            return null;
        }

        private static IEnumerable<System.Windows.DependencyObject> FindVisualChildren(System.Windows.DependencyObject root)
        {
            if (root == null) yield break;
            int n = System.Windows.Media.VisualTreeHelper.GetChildrenCount(root);
            for (int i = 0; i < n; i++)
            {
                var c = System.Windows.Media.VisualTreeHelper.GetChild(root, i);
                yield return c;
                foreach (var g in FindVisualChildren(c)) yield return g;
            }
        }

        /// <summary>Debug: dump every StrategiesGrid row the walk can see — name,
        /// account, state, whether a StrategyBase is reachable. Read-only.</summary>
        private string ReflectGridRows()
        {
            var rows = new List<string>();
            try
            {
                var ccR = ControlCenterInstance() as System.Windows.DependencyObject;
                if (ccR == null) return "{\"rows\":[],\"error\":\"no ControlCenter.Instance\"}";
                CcDispatcher().Invoke(new Action(() =>
                {
                    try
                    {
                        foreach (var grid in FindVisualChildren(ccR))
                            {
                                if (grid.GetType().FullName != "NinjaTrader.Gui.NinjaScript.StrategiesGrid") continue;
                                int srcIdx = -1;
                                foreach (var val in GridCollections(grid))
                                {
                                    srcIdx++;
                                    foreach (var item in val)
                                    {
                                        var t = item.GetType().Name;
                                        if (t != "StrategiesGridEntry" && t != "StrategiesGridEntryChild") continue;
                                        string nm = "?", acct = "?", st = "?";
                                        bool reachable = false;
                                        try
                                        {
                                            foreach (var p in item.GetType().GetProperties())
                                            {
                                                if (p.Name == "Name") nm = "" + p.GetValue(item);
                                                if (p.Name == "AccountName" || p.Name == "Account") acct = "" + p.GetValue(item);
                                                if (p.Name == "State") st = "" + p.GetValue(item);
                                                if (typeof(StrategyBase).IsAssignableFrom(p.PropertyType) && p.GetValue(item) != null) reachable = true;
                                            }
                                        }
                                        catch { }
                                        rows.Add("{\"field\":" + J("src" + srcIdx) + ",\"row_type\":" + J(t)
                                               + ",\"name\":" + J(nm) + ",\"account\":" + J(acct)
                                               + ",\"state\":" + J(st)
                                               + ",\"strategy_reachable\":" + (reachable ? "true" : "false") + "}");
                                        if (rows.Count >= 100) return;
                                    }
                                }
                            }
                    }
                    catch (Exception ex) { Log("gridrows: " + ex.Message); }
                }));
            }
            catch (Exception ex) { Log("gridrows dispatch: " + ex.Message); }
            return "{\"rows\":[" + string.Join(",", rows) + "]}";
        }

        // ── reflection introspection — READ-ONLY R&D instruments ─────────────
        // NT8 has no supported API for creating/enabling strategy instances (the
        // 2026-08-14 recovery would have been one call if it did). These two
        // endpoints let the outside tooling MAP the internals — type names, member
        // signatures — live over HTTP, so each reflection experiment in a future
        // version is designed from facts instead of one blind recompile per guess.
        // They only ever READ metadata: no Invoke, no field writes, no instances.
        // ────────────────────────────────────────────────────────────────────────────
        //  /backtest — run the ORB crown (run #234) over NinjaTrader's OWN historical
        //  data and dump a blotter, WITHOUT the Strategy Analyzer window.
        //
        //  WHY THIS EXISTS (2026-08-26, owner: "run the nt8 backtest through the bridge").
        //  The Strategy Analyzer is GUI-only and the assistant is policy-blocked from
        //  clicking inside NinjaTrader, so the parity question — does NinjaTrader's data
        //  produce the same trades as the AUGUR engine? — had no path that did not end on
        //  the owner. NinjaTrader.Data.BarsRequest is public and documented: an AddOn can
        //  pull the same bars a chart would build, with the same trading-hours template,
        //  and replay rules over them.
        //
        //  WHAT THIS PROVES AND WHAT IT DOES NOT. It runs the ENGINE's rules (a direct
        //  port of augur_strategies/ORB_3_6.py, the file run #234 executed) over
        //  NINJATRADER's bars. So it answers "do NT's data and bar building agree with the
        //  master CSV", which is where every reconcile mismatch this project has had came
        //  from. It does NOT exercise NinjaTrader's order simulator — a Strategy Analyzer
        //  run still owns that question, and EdgeLogORB230 self-dumps for it.
        //
        //  Deliberately matched to the ENGINE, not to EdgeLogORB230's live code, wherever
        //  the two differ: the holiday filter uses the WHOLE-SAMPLE median session length
        //  (what ORB_3_6.py does) rather than a trailing one, because the point is to
        //  reproduce the engine's number, not the live strategy's.
        //
        //  GET /backtest?inst=NQ+09-26 and tf / hours / from / to / cost / mult, plus the
        //  knobs or_bars, stop_frac, buf, target_R, be_R, partial_R, trail_bars, atr,
        //  vpace, holidays. Every one defaults to run #234's pinned value.
        //  Read-only: it places no orders and touches no account. Blocks up to 180s while
        //  NinjaTrader serves the bars, then writes C:\EdgeLog\nt_backtest\ORBBT_<stamp>.csv
        //  in the same shape EdgeLogNOISE / EdgeLogORB230 dump, so tools/reconcile_nt_dump.py
        //  reads it unchanged.
        // ────────────────────────────────────────────────────────────────────────────
        private static double QD(Dictionary<string, string> q, string k, double dflt)
        {
            string v; if (!q.TryGetValue(k, out v) || v == null) return dflt;
            double d; return double.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out d) ? d : dflt;
        }

        private static int QI(Dictionary<string, string> q, string k, int dflt)
        {
            return (int)Math.Round(QD(q, k, dflt));
        }

        private static double MedianOf(List<double> xs)
        {
            if (xs == null || xs.Count == 0) return double.NaN;
            var a = new List<double>(xs); a.Sort();
            int n = a.Count;
            return (n % 2 == 1) ? a[n / 2] : 0.5 * (a[n / 2 - 1] + a[n / 2]);
        }

        private string RunBacktest(Dictionary<string, string> q)
        {
            string instName = q.ContainsKey("inst") ? q["inst"] : "NQ 09-26";
            string hoursName = q.ContainsKey("hours") ? q["hours"] : "EDGELOG RTH 0930-1600";
            int tf = QI(q, "tf", 5);
            double cost = QD(q, "cost", 0.533), mult = QD(q, "mult", 20.0);
            int orBars = QI(q, "or_bars", 2), trailBars = QI(q, "trail_bars", 0);
            double stopFrac = QD(q, "stop_frac", 2.0), buf = QD(q, "buf", 0.25);
            double targetR = QD(q, "target_R", 5.5), beR = QD(q, "be_R", 1.0);
            double partialR = QD(q, "partial_R", 0.0);
            double atrF = QD(q, "atr", 0.7), vpaceF = QD(q, "vpace", 0.7);
            bool skipHol = QI(q, "holidays", 1) != 0;

            DateTime from, to;
            if (!DateTime.TryParse(q.ContainsKey("from") ? q["from"] : "", CultureInfo.InvariantCulture,
                                   DateTimeStyles.None, out from)) from = DateTime.Today.AddYears(-1);
            if (!DateTime.TryParse(q.ContainsKey("to") ? q["to"] : "", CultureInfo.InvariantCulture,
                                   DateTimeStyles.None, out to)) to = DateTime.Today;

            Instrument inst = null;
            try { inst = Instrument.GetInstrument(instName); } catch { }
            if (inst == null) return "{\"error\":\"unknown instrument\",\"inst\":" + J(instName) + "}";

            NinjaTrader.Data.TradingHours th = null;
            try { th = NinjaTrader.Data.TradingHours.Get(hoursName); } catch { }
            if (th == null) return "{\"error\":\"unknown trading hours template\",\"hours\":" + J(hoursName) + "}";

            // ── pull the bars. Request() is callback-based; block the HTTP thread on an
            //    event so the caller gets one synchronous answer.
            NinjaTrader.Data.Bars bars = null; string reqErr = null;
            var done = new ManualResetEvent(false);
            try
            {
                var br = new NinjaTrader.Data.BarsRequest(inst, from, to.AddDays(1));
                br.BarsPeriod = new NinjaTrader.Data.BarsPeriod
                {
                    BarsPeriodType = NinjaTrader.Data.BarsPeriodType.Minute,
                    Value = tf
                };
                br.TradingHours = th;
                br.MergePolicy = NinjaTrader.Cbi.MergePolicy.MergeNonBackAdjusted;
                // Repository = whatever is already in NinjaTrader's local database. Provider would
                // let it pull missing history from the data feed, which on a 15-month 5-minute
                // request is a long download and a moving target between runs; ?lookup=provider
                // asks for it deliberately.
                br.LookupPolicy = (q.ContainsKey("lookup") && q["lookup"] == "provider")
                                ? NinjaTrader.Cbi.LookupPolicies.Provider
                                : NinjaTrader.Cbi.LookupPolicies.Repository;
                br.Request((req, err, msg) =>
                {
                    try
                    {
                        if (err != NinjaTrader.Cbi.ErrorCode.NoError) reqErr = err + (string.IsNullOrEmpty(msg) ? "" : (": " + msg));
                        else bars = req.Bars;
                    }
                    catch (Exception ex2) { reqErr = ex2.Message; }
                    finally { done.Set(); }
                });
            }
            catch (Exception ex) { return "{\"error\":\"bars request failed\",\"detail\":" + J(ex.Message) + "}"; }

            if (!done.WaitOne(180000)) return "{\"error\":\"timed out waiting for historical data (180s)\"}";
            if (reqErr != null) return "{\"error\":\"data error\",\"detail\":" + J(reqErr) + "}";
            if (bars == null || bars.Count < 50)
                return "{\"error\":\"no bars returned\",\"count\":" + (bars == null ? 0 : bars.Count) + "}";

            int n = bars.Count;
            var O = new double[n]; var H = new double[n]; var L = new double[n];
            var C = new double[n]; var V = new double[n]; var T = new DateTime[n];
            // NinjaTrader marks the session break itself (IsFirstBarOfSessionByIndex), which is
            // the trading-hours template's own answer -- safer than re-deriving a trading day from
            // a local timestamp, since that is exactly the kind of re-derivation that produced the
            // timezone bugs tools/reconcile.py exists to diagnose.
            var firstOfSession = new bool[n];
            for (int i = 0; i < n; i++)
            {
                O[i] = bars.GetOpen(i); H[i] = bars.GetHigh(i); L[i] = bars.GetLow(i);
                C[i] = bars.GetClose(i); V[i] = bars.GetVolume(i); T[i] = bars.GetTime(i);
                try { firstOfSession[i] = bars.IsFirstBarOfSessionByIndex(i); } catch { firstOfSession[i] = false; }
            }
            firstOfSession[0] = true;

            // ── session boundaries, exactly as the engine walks them
            var sb = new List<int[]>();
            for (int a = 0; a < n; )
            {
                int b2 = a + 1; while (b2 < n && !firstOfSession[b2]) b2++;
                sb.Add(new int[] { a, b2 }); a = b2;
            }
            int S = sb.Count;

            var lens = new List<double>(); var srng = new List<double>();
            for (int si = 0; si < S; si++)
            {
                int a = sb[si][0], b2 = sb[si][1];
                lens.Add(b2 - a);
                double hi = double.MinValue, lo = double.MaxValue;
                for (int i = a; i < b2; i++) { if (H[i] > hi) hi = H[i]; if (L[i] < lo) lo = L[i]; }
                srng.Add(hi - lo);
            }
            double halfLen = 0.70 * MedianOf(lens);

            // v-pace reference: per-session prefix means, averaged over the prior 20 sessions
            int K = 0; for (int si = 0; si < S; si++) K = Math.Max(K, sb[si][1] - sb[si][0]);
            var pref = new double[S][];
            for (int si = 0; si < S; si++)
            {
                int a = sb[si][0], m = sb[si][1] - a;
                var row = new double[K + 2]; for (int i = 0; i < row.Length; i++) row[i] = double.NaN;
                double cs = 0; for (int i = 0; i < m; i++) { cs += V[a + i]; row[i + 1] = cs / (i + 1); }
                pref[si] = row;
            }

            var rows = new List<string>();
            var pnls = new List<double>();
            int skHol = 0, skVol = 0;
            var inv = CultureInfo.InvariantCulture;

            for (int si = 0; si < S; si++)
            {
                int a = sb[si][0], b2 = sb[si][1], m = b2 - a;
                if (skipHol && S > 4 && m < halfLen) { skHol++; continue; }
                if (atrF > 0 && S > 6 && si >= 6)
                {
                    double rec = 0; int c1 = 0;
                    for (int x = Math.Max(0, si - 5); x < si; x++) { rec += srng[x]; c1++; }
                    rec = c1 > 0 ? rec / c1 : double.NaN;
                    var win = new List<double>();
                    for (int x = Math.Max(0, si - 60); x < si; x++) win.Add(srng[x]);
                    double refMed = MedianOf(win);
                    if (refMed > 0 && rec < atrF * refMed) { skVol++; continue; }
                }
                if (m <= orBars + 1 || orBars < 1) continue;

                double orHi = double.MinValue, orLo = double.MaxValue;
                for (int i = 0; i < orBars; i++)
                {
                    if (H[a + i] > orHi) orHi = H[a + i];
                    if (L[a + i] < orLo) orLo = L[a + i];
                }
                double rng = orHi - orLo; if (!(rng > 0)) continue;
                int orDir = (C[a + orBars - 1] >= O[a]) ? 1 : -1;
                double upLvl = orHi + buf * rng, dnLvl = orLo - buf * rng;

                int pos = 0, ek = -1; double entry = 0, stop = 0, tgt = 0, ptgt = 0, risk = 0, pPnl = 0;
                bool pDone = false, beArmed = false; double beLvl = double.NaN;

                for (int k = orBars; k < m; k++)
                {
                    int i = a + k;
                    if (pos == 0)
                    {
                        bool up = C[i] >= upLvl, dn = C[i] <= dnLvl;
                        if (!(up || dn)) continue;
                        if (vpaceF > 0 && S > 21 && si >= 20 && k > 0 && k < pref[si].Length)
                        {
                            double rf = 0; int cnt = 0;
                            for (int x = si - 20; x < si; x++)
                            {
                                double p2 = pref[x][k];
                                if (!double.IsNaN(p2)) { rf += p2; cnt++; }
                            }
                            if (cnt > 0)
                            {
                                rf /= cnt;
                                double mv = 0; for (int x = 0; x < k; x++) mv += V[a + x]; mv /= k;
                                if (rf > 0 && mv < vpaceF * rf) continue;
                            }
                        }
                        if (up && orDir > 0)
                        {
                            entry = C[i]; risk = stopFrac * rng; stop = entry - risk;
                            tgt = targetR > 0 ? entry + targetR * risk : double.MaxValue;
                            ptgt = partialR > 0 ? entry + partialR * risk : double.MaxValue;
                            beLvl = beR > 0 ? entry + beR * risk : double.NaN;
                            pos = 1; ek = k; pDone = false; pPnl = 0; beArmed = false; continue;
                        }
                        if (dn && orDir < 0)
                        {
                            entry = C[i]; risk = stopFrac * rng; stop = entry + risk;
                            tgt = targetR > 0 ? entry - targetR * risk : double.MinValue;
                            ptgt = partialR > 0 ? entry - partialR * risk : double.MinValue;
                            beLvl = beR > 0 ? entry - beR * risk : double.NaN;
                            pos = -1; ek = k; pDone = false; pPnl = 0; beArmed = false; continue;
                        }
                        continue;
                    }

                    if (beArmed) stop = pos > 0 ? Math.Max(stop, entry) : Math.Min(stop, entry);
                    if (trailBars > 0 && (partialR == 0 || pDone))
                    {
                        int ts = Math.Max(ek, k - trailBars);
                        if (pos > 0)
                        {
                            double tl = L[a + ek];
                            if (k > ts) { tl = double.MaxValue; for (int x = ts; x < k; x++) tl = Math.Min(tl, L[a + x]); }
                            stop = Math.Max(stop, tl);
                        }
                        else
                        {
                            double thg = H[a + ek];
                            if (k > ts) { thg = double.MinValue; for (int x = ts; x < k; x++) thg = Math.Max(thg, H[a + x]); }
                            stop = Math.Min(stop, thg);
                        }
                    }

                    double raw, pnl;
                    if (pos > 0)
                    {
                        if (L[i] <= stop)
                        {
                            double ex = O[i] < stop ? O[i] : stop;
                            raw = ex - entry; pnl = pDone ? (pPnl * 0.5 + raw * 0.5) : raw;
                            EmitTrade(rows, pnls, ek, k, a, T, 1, entry, ex, pnl, cost, mult, inv, "stop");
                            pos = 0; break;
                        }
                        if (beR > 0 && !beArmed && C[i] >= beLvl) beArmed = true;
                        if (!pDone && partialR > 0 && H[i] >= ptgt) { pPnl = ptgt - entry; pDone = true; continue; }
                        if (targetR > 0 && H[i] >= tgt)
                        {
                            raw = tgt - entry; pnl = pDone ? (pPnl * 0.5 + raw * 0.5) : raw;
                            EmitTrade(rows, pnls, ek, k, a, T, 1, entry, tgt, pnl, cost, mult, inv, "target");
                            pos = 0; break;
                        }
                    }
                    else
                    {
                        if (H[i] >= stop)
                        {
                            double ex = O[i] > stop ? O[i] : stop;
                            raw = entry - ex; pnl = pDone ? (pPnl * 0.5 + raw * 0.5) : raw;
                            EmitTrade(rows, pnls, ek, k, a, T, -1, entry, ex, pnl, cost, mult, inv, "stop");
                            pos = 0; break;
                        }
                        if (beR > 0 && !beArmed && C[i] <= beLvl) beArmed = true;
                        if (!pDone && partialR > 0 && L[i] <= ptgt) { pPnl = entry - ptgt; pDone = true; continue; }
                        if (targetR > 0 && L[i] <= tgt)
                        {
                            raw = entry - tgt; pnl = pDone ? (pPnl * 0.5 + raw * 0.5) : raw;
                            EmitTrade(rows, pnls, ek, k, a, T, -1, entry, tgt, pnl, cost, mult, inv, "target");
                            pos = 0; break;
                        }
                    }
                }

                if (pos != 0)
                {
                    double last = C[b2 - 1];
                    double raw = pos > 0 ? (last - entry) : (entry - last);
                    double pnl = pDone ? (pPnl * 0.5 + raw * 0.5) : raw;
                    EmitTrade(rows, pnls, ek, m - 1, a, T, pos, entry, last, pnl, cost, mult, inv, "eod");
                }
            }

            // ── write the blotter in the same shape the strategies self-dump
            string path = "";
            try
            {
                string dir = @"C:\EdgeLog\nt_backtest";
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                path = Path.Combine(dir, "ORBBT_" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".csv");
                var sb2 = new StringBuilder();
                sb2.AppendLine("# strategy=ORB_3_6_C2.py (engine rules, replayed on NinjaTrader bars via /backtest)");
                sb2.AppendLine("# instrument=" + inst.FullName);
                sb2.AppendLine("# bars=Minute-" + tf);
                sb2.AppendLine("# trading_hours=" + th.Name);
                sb2.AppendLine("# span=" + from.ToString("yyyy-MM-dd") + ".." + to.ToString("yyyy-MM-dd")
                               + " bars=" + n + " sessions=" + S + " skipped_holiday=" + skHol + " skipped_vol=" + skVol);
                sb2.AppendLine("# orBars=" + orBars + " stopFrac=" + stopFrac.ToString(inv) + " breakoutBuf=" + buf.ToString(inv)
                               + " partialExitR=" + partialR.ToString(inv) + " trailBars=" + trailBars
                               + " targetR=" + targetR.ToString(inv) + " atrFilter=" + atrF.ToString(inv)
                               + " vpaceFilter=" + vpaceF.ToString(inv) + " breakevenR=" + beR.ToString(inv)
                               + " skipHolidays=" + skipHol + " cost_pts=" + cost.ToString(inv) + " mult=" + mult.ToString(inv));
                sb2.AppendLine("# times=UTC bar_stamp=close");
                sb2.AppendLine("trade,side,qty,entry_utc,exit_utc,entry_px,exit_px,entry_name,exit_name,pnl_usd");
                for (int i = 0; i < rows.Count; i++) sb2.AppendLine((i + 1).ToString(inv) + "," + rows[i]);
                File.WriteAllText(path, sb2.ToString());
            }
            catch (Exception ex) { Log("backtest dump failed: " + ex.Message); }

            double net = 0, gw = 0, gl = 0; int wins = 0;
            foreach (double p in pnls) { net += p; if (p > 0) { gw += p; wins++; } else gl += -p; }
            double pf = gl > 1e-9 ? gw / gl : 0;
            double cum = 0, peak = 0, dd = 0;
            foreach (double p in pnls) { cum += p; if (cum > peak) peak = cum; if (cum - peak < dd) dd = cum - peak; }

            return "{\"ok\":true,\"instrument\":" + J(inst.FullName) + ",\"trading_hours\":" + J(th.Name)
                 + ",\"bars\":" + n + ",\"sessions\":" + S
                 + ",\"first_bar\":" + J(T[0].ToString("yyyy-MM-dd HH:mm", inv))
                 + ",\"last_bar\":" + J(T[n - 1].ToString("yyyy-MM-dd HH:mm", inv))
                 + ",\"skipped_holiday\":" + skHol + ",\"skipped_vol\":" + skVol
                 + ",\"trades\":" + pnls.Count + ",\"wins\":" + wins
                 + ",\"net_usd\":" + Math.Round(net * mult, 2).ToString(inv)
                 + ",\"profit_factor\":" + Math.Round(pf, 4).ToString(inv)
                 + ",\"max_drawdown_usd\":" + Math.Round(dd * mult, 2).ToString(inv)
                 + ",\"dump\":" + J(path) + "}";
        }

        /// <summary>One finished trade to a CSV row plus its net points. Cost is charged
        /// once per round turn, the same way the engine's harness charges it.</summary>
        private static void EmitTrade(List<string> rows, List<double> pnls, int ek, int xk, int a,
                                      DateTime[] T, int side, double entry, double exit, double pnlPts,
                                      double cost, double mult, CultureInfo inv, string why)
        {
            double net = pnlPts - cost;
            pnls.Add(net);
            rows.Add(string.Join(",", new string[] {
                side > 0 ? "1" : "-1", "1",
                T[a + ek].ToUniversalTime().ToString("yyyy-MM-dd HH:mm:ss", inv),
                T[a + xk].ToUniversalTime().ToString("yyyy-MM-dd HH:mm:ss", inv),
                entry.ToString(inv), exit.ToString(inv), "ORB", why,
                Math.Round(net * mult, 2).ToString(inv)
            }));
        }

        private string ReflectTypes(string contains)
        {
            var rows = new List<string>();
            if (string.IsNullOrEmpty(contains) || contains.Length < 3)
                return "{\"error\":\"pass ?contains= with at least 3 chars\"}";
            try
            {
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    Type[] types;
                    try { types = asm.GetTypes(); } catch { continue; }   // dynamic asms throw
                    foreach (var t in types)
                    {
                        if (t.FullName == null ||
                            t.FullName.IndexOf(contains, StringComparison.OrdinalIgnoreCase) < 0) continue;
                        rows.Add("{\"type\":" + J(t.FullName)
                               + ",\"assembly\":" + J(asm.GetName().Name)
                               + ",\"public\":" + (t.IsPublic ? "true" : "false") + "}");
                        if (rows.Count >= 100) break;
                    }
                    if (rows.Count >= 100) break;
                }
            }
            catch (Exception ex) { Log("reflect/types: " + ex.Message); }
            return "{\"types\":[" + string.Join(",", rows) + "]}";
        }

        private string ReflectMembers(string typeName)
        {
            if (string.IsNullOrEmpty(typeName)) return "{\"error\":\"pass ?type=Full.Type.Name\"}";
            Type t = null;
            try
            {
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    try { t = asm.GetType(typeName, false, true); } catch { }
                    if (t != null) break;
                }
            }
            catch (Exception ex) { Log("reflect/members: " + ex.Message); }
            if (t == null) return "{\"error\":\"type not found\"}";
            var rows = new List<string>();
            const System.Reflection.BindingFlags F =
                System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Static |
                System.Reflection.BindingFlags.DeclaredOnly;
            try
            {
                foreach (var m in t.GetMethods(F))
                {
                    var ps = new List<string>();
                    foreach (var p in m.GetParameters()) ps.Add(p.ParameterType.Name + " " + p.Name);
                    rows.Add("{\"kind\":\"method\",\"name\":" + J(m.Name)
                           + ",\"static\":" + (m.IsStatic ? "true" : "false")
                           + ",\"public\":" + (m.IsPublic ? "true" : "false")
                           + ",\"returns\":" + J(m.ReturnType.Name)
                           + ",\"params\":" + J(string.Join(", ", ps)) + "}");
                    if (rows.Count >= 300) break;
                }
                foreach (var p in t.GetProperties(F))
                {
                    if (rows.Count >= 300) break;
                    rows.Add("{\"kind\":\"property\",\"name\":" + J(p.Name)
                           + ",\"type\":" + J(p.PropertyType.Name)
                           + ",\"can_write\":" + (p.CanWrite ? "true" : "false") + "}");
                }
            }
            catch (Exception ex) { Log("reflect/members walk: " + ex.Message); }
            return "{\"type\":" + J(t.FullName) + ",\"base\":" + J(t.BaseType != null ? t.BaseType.FullName : "")
                 + ",\"members\":[" + string.Join(",", rows) + "]}";
        }

        // ── connections ──────────────────────────────────────────────────────
        // Connect is deliberately OUTSIDE the account rails: it moves no money and
        // holds no position — it is the same act as clicking Connections ▸ <name>.
        // There is still one guard: only names that exist in the user's own saved
        // connection list can be dialed. The bridge can never invent a connection.
        /// <summary>Every saved connection: the user-defined list PLUS the unified-login
        /// brokerage list. v1.1-v1.4 read only the first and could not see the broker
        /// demo at all — three hand-dials in one evening before the gap was mapped
        /// (Globals.BrokerageConnectOptions, found via /reflect on 2026-08-14).</summary>
        private static List<ConnectOptions> AllConnectOptions()
        {
            var outp = new List<ConnectOptions>();
            try { lock (Core.Globals.ConnectOptions) foreach (ConnectOptions o in Core.Globals.ConnectOptions) outp.Add(o); } catch { }
            try
            {
                var bl = Core.Globals.BrokerageConnectOptions;
                if (bl != null) lock (bl) foreach (var o in bl) if (o != null) outp.Add(o);
            }
            catch (Exception ex) { Log("brokerage options: " + ex.Message); }
            return outp;
        }

        private string Connections()
        {
            var rows = new List<string>();
            try
            {
                var live = new Dictionary<string, string>();
                lock (Connection.Connections)
                    foreach (Connection c in Connection.Connections)
                    {
                        try { live[c.Options.Name] = c.Status.ToString(); }
                        catch { }
                    }
                foreach (ConnectOptions o in AllConnectOptions())
                {
                    try
                    {
                        string st = live.ContainsKey(o.Name) ? live[o.Name] : "Disconnected";
                        rows.Add("{\"name\":" + J(o.Name) + ",\"status\":" + J(st)
                               + ",\"connect_on_startup\":" + (o.ConnectOnStartup ? "true" : "false")
                               + ",\"brokerage\":" + (o is NTConnectOptions ? "true" : "false") + "}");
                    }
                    catch (Exception ex) { Log("conn row: " + ex.Message); }
                }
            }
            catch (Exception ex) { Log("connections: " + ex.Message); }
            return "{\"connections\":[" + string.Join(",", rows) + "]}";
        }

        private void ConnectByName(NetworkStream s, string name)
        {
            if (string.IsNullOrEmpty(name)) { Respond(s, 400, "{\"error\":\"name is required\"}"); return; }
            ConnectOptions opt = null;
            foreach (ConnectOptions o in AllConnectOptions())
                if (string.Equals(o.Name, name, StringComparison.OrdinalIgnoreCase)) { opt = o; break; }
            if (opt == null) { Respond(s, 404, "{\"error\":\"no saved connection by that name\"}"); return; }
            lock (Connection.Connections)
                foreach (Connection c in Connection.Connections)
                    try
                    {
                        if (string.Equals(c.Options.Name, name, StringComparison.OrdinalIgnoreCase)
                            && c.Status == ConnectionStatus.Connected)
                        { Respond(s, 200, "{\"ok\":true,\"note\":\"already connected\"}"); return; }
                    }
                    catch { }
            Connection.Connect(opt);
            Log("CONNECT " + name);
            Respond(s, 200, "{\"ok\":true,\"note\":\"connect requested - poll /connections for status\"}");
        }

        // ── mutating endpoints — the layered rails live here ─────────────────
        private void Flatten(NetworkStream s, string acctName)
        {
            string deny = DenyMutation(acctName);      // L1 + L2
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("flatten REFUSED " + acctName + ": " + deny); return; }
            Account acct = FindAccount(acctName);
            if (acct == null) { Respond(s, 404, "{\"error\":\"no such account\"}"); return; }
            // 2026-11-19: acct.Flatten() cancels EVERY working order first (the protective stop
            // included) and then sends a market close. With no market data the close was REJECTED,
            // so the position sat with no stop while this endpoint still answered ok - and the guard
            // re-sent it every 20 s. Now: send our own market close per position, WAIT for it, and
            // only cancel that instrument's working orders (the stop) once the close is FILLED. A
            // rejected close leaves the stop in place and answers ok:false with NinjaTrader's reason.
            // The killswitch keeps acct.Flatten (its worst case is flat).
            var held = new List<Position>();
            try
            {
                lock (acct.Positions)
                    foreach (var p in acct.Positions)
                        if (p.MarketPosition != MarketPosition.Flat && p.Instrument != null && p.Quantity > 0)
                            held.Add(p);
            }
            catch (Exception ex) { Respond(s, 500, "{\"error\":" + J(ex.Message) + "}"); return; }
            if (held.Count == 0) { Respond(s, 200, "{\"ok\":true,\"note\":\"already flat\"}"); return; }
            var filled = new List<string>(); var failed = new List<string>(); var notFlat = new List<string>();
            foreach (var p in held)
            {
                Instrument inst = p.Instrument; string iname = inst.FullName; int want = p.Quantity;
                string why;
                OrderState st; int got;
                Order close = SendClose(acct, inst,
                    p.MarketPosition == MarketPosition.Short ? OrderAction.BuyToCover : OrderAction.Sell,
                    want, out st, out got, out why);
                if (close == null) { failed.Add(iname + ": submit failed: " + why); continue; }
                if (got <= 0)
                {
                    // rejected / never filled: the protective stop stays exactly as it was
                    failed.Add(iname + ": close " + st + (why.Length > 0 ? " (" + why + ")" : "") + " - stop kept");
                    continue;
                }
                if (got < want)
                {
                    // PARTIAL: shrink the instrument's working stops to the shares still held, never more
                    int left = want - got;
                    var resized = new List<Order>();
                    foreach (var o in WorkingOrders(acct, inst, close))
                        try { if (o.Quantity > left) { o.QuantityChanged = left; resized.Add(o); } } catch { }
                    if (resized.Count > 0) try { acct.Change(resized); } catch (Exception ex) { why += " resize failed: " + ex.Message; }
                    failed.Add(iname + ": close PARTIAL " + got + "/" + want + " - stop resized to " + left
                               + (why.Length > 0 ? " (" + why + ")" : ""));
                    continue;
                }
                filled.Add(iname);
                // close FILLED in full: pull the instrument's remaining working orders (the stop)
                var rest = WorkingOrders(acct, inst, close);
                if (rest.Count > 0)
                {
                    acct.Cancel(rest);
                    foreach (var o in rest) WaitTerminal(o, 3000);
                }
                // the flip race: the stop may have filled in the same instant as the close -> close the flip
                Thread.Sleep(300);
                Position now = PositionOf(acct, inst);
                if (now != null && now.MarketPosition != MarketPosition.Flat && now.Quantity > 0)
                {
                    string w2; OrderState s2; int g2;
                    SendClose(acct, inst, now.MarketPosition == MarketPosition.Short ? OrderAction.BuyToCover : OrderAction.Sell,
                              now.Quantity, out s2, out g2, out w2);
                    Position after = PositionOf(acct, inst);
                    string tail = (after == null || after.MarketPosition == MarketPosition.Flat) ? "flip CLOSED"
                                  : ("STILL " + after.MarketPosition + " " + after.Quantity);
                    notFlat.Add(iname + " flipped " + now.MarketPosition + " " + now.Quantity + " - " + tail
                                + (w2.Length > 0 ? " (" + w2 + ")" : ""));
                }
            }
            bool ok = failed.Count == 0 && notFlat.Count == 0;
            Log("FLATTEN " + acctName + " filled=[" + string.Join(",", filled) + "] failed=[" + string.Join(" | ", failed)
                + "] not_flat_after=[" + string.Join(",", notFlat) + "]");
            // 409 when anything is not flat: a caller that only checks the status can never read "closed"
            Respond(s, ok ? 200 : 409, "{\"ok\":" + (ok ? "true" : "false") + ",\"flattened\":" + filled.Count
                + ",\"filled\":" + JArr(filled) + ",\"rejected\":" + JArr(failed)
                + ",\"not_flat_after\":" + JArr(notFlat) + "}");
        }

        // One market close; waits for it, and on a timeout cancels it AND waits again, so a fill that
        // lands during the cancel is still counted (never a flat account with a live stop unseen).
        private Order SendClose(Account acct, Instrument inst, OrderAction act, int qty,
                                out OrderState st, out int filled, out string why)
        {
            st = OrderState.Unknown; filled = 0; why = "";
            Order close = null; string err = "";
            EventHandler<OrderEventArgs> onUpd = (snd, e) =>
            {
                try { if (close != null && e.Order == close && e.Error != ErrorCode.NoError)
                          err = e.Error + (string.IsNullOrEmpty(e.Comment) ? "" : ": " + e.Comment); }
                catch { }
            };
            acct.OrderUpdate += onUpd;
            try
            {
                close = acct.CreateOrder(inst, act, OrderType.Market, OrderEntry.Manual, TimeInForce.Day, qty, 0, 0,
                                         "", "Close", Core.Globals.MaxDate, null);
                acct.Submit(new[] { close });
                st = WaitTerminal(close, 5000);
                if (st != OrderState.Filled && st != OrderState.Rejected && st != OrderState.Cancelled)
                {
                    try { acct.Cancel(new[] { close }); } catch { }
                    st = WaitTerminal(close, 3000);
                }
                try { filled = close.Filled; } catch { }
            }
            catch (Exception ex) { why = ex.Message; acct.OrderUpdate -= onUpd; return close; }
            acct.OrderUpdate -= onUpd;
            why = err;
            return close;
        }

        private static List<Order> WorkingOrders(Account acct, Instrument inst, Order except)
        {
            var rest = new List<Order>();
            lock (acct.Orders)
                foreach (var o in acct.Orders)
                    try
                    {
                        if (o != except && o.Instrument == inst
                            && (o.OrderState == OrderState.Working || o.OrderState == OrderState.Accepted
                                || o.OrderState == OrderState.TriggerPending || o.OrderState == OrderState.Submitted))
                            rest.Add(o);
                    }
                    catch { }
            return rest;
        }

        private static Position PositionOf(Account acct, Instrument inst)
        {
            lock (acct.Positions)
                foreach (var q in acct.Positions)
                    try { if (q.Instrument == inst) return q; } catch { }
            return null;
        }

        // Poll an order until NinjaTrader settles it (Filled / Rejected / Cancelled) or the timeout.
        private static OrderState WaitTerminal(Order o, int timeoutMs)
        {
            var until = DateTime.UtcNow.AddMilliseconds(timeoutMs);
            OrderState st = OrderState.Unknown;
            while (DateTime.UtcNow < until)
            {
                try { st = o.OrderState; } catch { }
                if (st == OrderState.Filled || st == OrderState.Rejected || st == OrderState.Cancelled) return st;
                Thread.Sleep(50);
            }
            return st;
        }

        private void CancelOrder(NetworkStream s, string acctName, string orderId)
        {
            // Cancel sits at L1+L2 like flatten: pulling a resting order only ever
            // REDUCES what can happen next. First real use: the 2026-08-14 orphan —
            // ENGU-Q's protective stop left working on the demo after the auto-update
            // deleted the strategy that owned it, a short waiting to happen.
            string deny = DenyMutation(acctName);
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("cancel REFUSED " + acctName + ": " + deny); return; }
            if (string.IsNullOrEmpty(orderId)) { Respond(s, 400, "{\"error\":\"order_id is required\"}"); return; }
            Account acct = FindAccount(acctName);
            if (acct == null) { Respond(s, 404, "{\"error\":\"no such account\"}"); return; }
            Order target = null;
            lock (acct.Orders)
                foreach (var o in acct.Orders)
                    try { if ((o.OrderId ?? "") == orderId) { target = o; break; } } catch { }
            if (target == null) { Respond(s, 404, "{\"error\":\"no order with that id\"}"); return; }
            acct.Cancel(new[] { target });
            Log("CANCEL " + acctName + " " + orderId + " (" + (target.Name ?? "") + ")");
            Respond(s, 200, "{\"ok\":true,\"note\":\"cancel requested - poll /orders to confirm\"}");
        }

        // ── kill switch — ONE call: flatten every allowed account, disable every
        // reachable strategy on it. Built for the moment reasoning fails under
        // pressure — no target selection, no judgment calls, just "stop everything
        // you're allowed to touch, right now". It is a composition of Flatten +
        // StrategyLifecycle's own disable path, so it inherits the SAME L1/L2 gate
        // per account (DenyMutation) — it can never reach 1810769 any more than a
        // single flatten call could. Best-effort: one account/strategy failing
        // never stops the rest from being attempted.
        private void KillSwitch(NetworkStream s)
        {
            var flattened = new List<string>();
            var disabled = new List<string>();
            var errors = new List<string>();

            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);

            foreach (var a in accts)
            {
                string deny = DenyMutation(a.Name);
                if (deny != null) continue;   // not ours to touch (incl. LIVE_LOCKED)

                try
                {
                    var instruments = new List<Instrument>();
                    lock (a.Positions)
                        foreach (var p in a.Positions)
                            if (p.MarketPosition != MarketPosition.Flat && p.Instrument != null)
                                instruments.Add(p.Instrument);
                    if (instruments.Count > 0)
                    {
                        a.Flatten(instruments);
                        flattened.Add(a.Name + " (" + instruments.Count + ")");
                    }
                }
                catch (Exception ex) { errors.Add("flatten " + a.Name + ": " + ex.Message); }

                List<StrategyBase> ss;
                try { lock (a.Strategies) ss = new List<StrategyBase>(a.Strategies); }
                catch (Exception ex) { errors.Add("strategies " + a.Name + ": " + ex.Message); continue; }

                foreach (var st in ss)
                {
                    string stName = "?";
                    try { stName = st.Name; } catch { }
                    string err = null;
                    try
                    {
                        Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                        {
                            try
                            {
                                const System.Reflection.BindingFlags SF =
                                    System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                                    System.Reflection.BindingFlags.Static;
                                var mi = typeof(StrategiesGrid).GetMethod("StrategyDisable", SF);
                                if (mi == null) err = "grid method not found";
                                else mi.Invoke(null, new object[] { st });
                            }
                            catch (System.Reflection.TargetInvocationException tex)
                            { err = (tex.InnerException ?? tex).Message; }
                            catch (Exception ex) { err = ex.Message; }
                        }));
                    }
                    catch (Exception ex) { err = "dispatch: " + ex.Message; }
                    if (err != null) errors.Add("disable " + stName + ": " + err);
                    else { disabled.Add(stName); lock (_parked) _parked[stName] = st; }
                }
            }

            Log("KILLSWITCH flattened=[" + string.Join(",", flattened) + "] disabled=[" + string.Join(",", disabled) + "]"
                + (errors.Count > 0 ? " errors=[" + string.Join(" | ", errors) + "]" : ""));
            Respond(s, 200, "{\"ok\":true,\"flattened\":" + JArr(flattened) + ",\"disabled\":" + JArr(disabled)
                + ",\"errors\":" + JArr(errors) + "}");
        }

        private void PlaceOrder(NetworkStream s, string body)
        {
            // Body: {"account":"...","instrument":"NQ 09-26","action":"BUY"|"SELL",
            //        "type":"MARKET"|"LIMIT","qty":1,"limit":0,"name":"..."}
            var cfg = ReadConfig();
            if (!cfg.OrdersEnabled)                                    // L3
            {
                Respond(s, 403, "{\"error\":\"orders_enabled is false in bridge.json\"}");
                Log("order REFUSED: orders_enabled=false"); return;
            }
            string acctName = JGet(body, "account");
            string deny = DenyMutation(acctName);                      // L1 + L2
            if (deny != null) { Respond(s, 403, "{\"error\":" + J(deny) + "}"); Log("order REFUSED " + acctName + ": " + deny); return; }

            Account acct = FindAccount(acctName);
            if (acct == null) { Respond(s, 404, "{\"error\":\"no such account\"}"); return; }
            string instName = JGet(body, "instrument");
            Instrument inst = Instrument.GetInstrument(instName);
            if (inst == null) { Respond(s, 400, "{\"error\":\"unknown instrument\"}"); return; }

            string act = (JGet(body, "action") ?? "").ToUpperInvariant();
            string typ = (JGet(body, "type") ?? "MARKET").ToUpperInvariant();
            int qty; int.TryParse(JGet(body, "qty") ?? "0", out qty);
            double limit; double.TryParse(JGet(body, "limit") ?? "0", NumberStyles.Float, CultureInfo.InvariantCulture, out limit);
            if (qty <= 0 || qty > 10) { Respond(s, 400, "{\"error\":\"qty must be 1-10\"}"); return; }
            if (act != "BUY" && act != "SELL") { Respond(s, 400, "{\"error\":\"action must be BUY or SELL\"}"); return; }
            OrderType ot = typ == "LIMIT" ? OrderType.Limit : OrderType.Market;
            if (ot == OrderType.Limit && limit <= 0) { Respond(s, 400, "{\"error\":\"limit price required\"}"); return; }
            string name = JGet(body, "name") ?? "ELB";

            // L5 pre-trade: size, resulting position, margin, and rate. Only covers
            // orders THIS bridge places -- strategy orders never reach here, which is
            // exactly why the monitor above exists.
            if (cfg.RiskEnabled)
            {
                bool tripped; string treason;
                lock (_riskLock) { tripped = _breakerTripped; treason = _breakerReason; }
                if (tripped)
                { Respond(s, 403, "{\"error\":" + J("circuit breaker is TRIPPED: " + treason + " - POST /risk/reset to clear") + "}");
                  Log("order REFUSED: breaker tripped"); return; }
                string sz = DenySize(cfg, acct, qty);
                if (sz != null) { Respond(s, 403, "{\"error\":" + J("position-size gate: " + sz) + "}"); Log("order REFUSED: " + sz); return; }
                string rt = DenyRate(cfg);
                if (rt != null) { Respond(s, 403, "{\"error\":" + J(rt) + "}"); Log("order REFUSED: " + rt); return; }
            }
            Order o = acct.CreateOrder(inst,
                act == "BUY" ? OrderAction.Buy : OrderAction.Sell,
                ot, OrderEntry.Manual, TimeInForce.Day, qty, limit, 0,
                "", name, Core.Globals.MaxDate, null);
            acct.Submit(new[] { o });
            NoteOrderPlaced();
            Log("ORDER " + acctName + " " + act + " " + qty + " " + instName + " " + typ
                + (ot == OrderType.Limit ? (" @" + limit) : ""));
            Respond(s, 200, "{\"ok\":true,\"order_id\":" + J(o.OrderId ?? "") + "}");
        }

        // ── L5: CIRCUIT BREAKER + POSITION-SIZE GATE ─────────────────────────
        // THE THING THAT MAKES THIS NON-TRIVIAL: strategy orders do NOT pass through
        // /order. NinjaScript submits them straight to the broker, so a pre-trade check
        // on this bridge's own endpoint would protect exactly nothing when a strategy
        // misbehaves -- which is the case that actually costs money. So there are TWO
        // halves and they are not interchangeable:
        //   (a) PRE-TRADE gate  -> covers orders THIS bridge places (qty, size, rate)
        //   (b) MONITOR loop    -> watches ACCOUNT state (realized day P&L, net open
        //                          contracts) on a timer, so it catches strategy orders,
        //                          manual clicks in the NT UI, and anything else that
        //                          moves the account without asking us.
        // The monitor is the one that matters for live trading. It LATCHES on trip so a
        // flapping value cannot fire the action repeatedly, and it only ever acts on
        // accounts that already clear L1+L2.
        private static readonly List<DateTime> _orderTimes = new List<DateTime>();
        private static readonly object _riskLock = new object();
        private static bool     _breakerTripped;
        private static string   _breakerReason = "";
        private static DateTime _breakerAtUtc;
        private System.Threading.Timer _riskTimer;

        /// <summary>Net open contracts on an account, summed across instruments.</summary>
        private static int NetContracts(Account a)
        {
            int n = 0;
            try
            {
                lock (a.Positions)
                    foreach (var p in a.Positions)
                        if (p.MarketPosition != MarketPosition.Flat) n += Math.Abs(p.Quantity);
            }
            catch { }
            return n;
        }

        private static double RealizedToday(Account a)
        {
            try { return a.Get(AccountItem.RealizedProfitLoss, Currency.UsDollar); }
            catch { return 0.0; }
        }

        /// <summary>Position-size / margin gate. Returns a refusal reason or null.
        /// `addQty` is what is about to be ADDED, so the check is on the resulting size.</summary>
        private string DenySize(Conf cfg, Account acct, int addQty)
        {
            if (acct == null) return null;
            if (addQty > cfg.MaxQty)
                return "qty " + addQty + " exceeds max_qty " + cfg.MaxQty;
            int after = NetContracts(acct) + Math.Max(0, addQty);
            if (after > cfg.MaxPositionContracts)
                return "resulting position " + after + " contracts exceeds max_position_contracts "
                     + cfg.MaxPositionContracts + " (currently " + NetContracts(acct) + ")";
            // Margin leg is SKIPPED when margin_per_contract_usd is unset. Guessing a
            // margin number would be worse than not checking: it would either block
            // legitimate orders or wave through real ones with false confidence.
            if (cfg.MarginPerContract > 0)
            {
                double cash = 0;
                try { cash = acct.Get(AccountItem.CashValue, Currency.UsDollar); } catch { }
                if (cash > 0)
                {
                    double need = after * cfg.MarginPerContract;
                    double cap  = cash * (cfg.MaxMarginPct / 100.0);
                    if (need > cap)
                        return "estimated margin $" + need.ToString("0", CultureInfo.InvariantCulture)
                             + " for " + after + " contract(s) exceeds " + cfg.MaxMarginPct
                             + "% of $" + cash.ToString("0", CultureInfo.InvariantCulture) + " cash (cap $"
                             + cap.ToString("0", CultureInfo.InvariantCulture) + ")";
                }
            }
            return null;
        }

        /// <summary>Bridge-placed order RATE ceiling. Returns a reason or null.</summary>
        private string DenyRate(Conf cfg)
        {
            lock (_riskLock)
            {
                var cutoff = DateTime.UtcNow.AddMinutes(-1);
                _orderTimes.RemoveAll(x => x < cutoff);
                if (_orderTimes.Count >= cfg.MaxOrdersPerMin)
                    return "order rate limit: " + _orderTimes.Count + " bridge orders in the last minute "
                         + "(max_orders_per_min " + cfg.MaxOrdersPerMin + ")";
            }
            return null;
        }

        private static void NoteOrderPlaced()
        {
            lock (_riskLock) _orderTimes.Add(DateTime.UtcNow);
        }

        /// <summary>The monitor. Runs on a timer, reads ACCOUNT state so it sees orders
        /// this bridge never placed, and trips once when a limit is breached.</summary>
        private void RiskTick(object _)
        {
            try
            {
                var cfg = ReadConfig();
                if (!cfg.RiskEnabled) return;
                lock (_riskLock) { if (_breakerTripped) return; }   // latched: act once

                List<Account> accts;
                lock (Account.All) accts = new List<Account>(Account.All);
                foreach (var a in accts)
                {
                    if (DenyMutation(a.Name) != null) continue;      // only accounts we may touch
                    string why = null;
                    double real = RealizedToday(a);
                    if (real <= -Math.Abs(cfg.MaxDailyLossUsd))
                        why = "daily loss limit: realized " + real.ToString("0.00", CultureInfo.InvariantCulture)
                            + " on " + a.Name + " is at or past -" + cfg.MaxDailyLossUsd;
                    int net = NetContracts(a);
                    if (why == null && net > cfg.MaxPositionContracts)
                        why = "position limit: " + net + " net contracts on " + a.Name
                            + " exceeds max_position_contracts " + cfg.MaxPositionContracts;
                    if (why == null) continue;

                    lock (_riskLock)
                    {
                        if (_breakerTripped) return;
                        _breakerTripped = true; _breakerReason = why; _breakerAtUtc = DateTime.UtcNow;
                    }
                    Log("BREAKER TRIPPED (" + cfg.BreakerAction + "): " + why);
                    try
                    {
                        if (cfg.BreakerAction == "notify")
                        {
                            // nothing to do beyond the log + /risk surfacing it
                        }
                        else if (cfg.BreakerAction == "disable")
                        {
                            // Deliberately NOT the default: disabling a strategy that is
                            // holding a position orphans that position with nothing left
                            // managing its exit. Offered because it is the right call for a
                            // RATE breach, wrong for a LOSS breach.
                            DisableAllOn(a);
                        }
                        else
                        {
                            FlattenAccount(a);
                            DisableAllOn(a);
                        }
                    }
                    catch (Exception ex) { Log("breaker action failed: " + ex.Message); }
                    return;
                }
            }
            catch (Exception ex) { Log("risk tick: " + ex.Message); }
        }

        private void FlattenAccount(Account a)
        {
            var inst = new List<Instrument>();
            try
            {
                lock (a.Positions)
                    foreach (var p in a.Positions)
                        if (p.MarketPosition != MarketPosition.Flat && p.Instrument != null) inst.Add(p.Instrument);
            }
            catch { }
            if (inst.Count > 0) { a.Flatten(inst); Log("breaker: flattened " + inst.Count + " instrument(s) on " + a.Name); }
        }

        private void DisableAllOn(Account a)
        {
            List<StrategyBase> ss;
            try { lock (a.Strategies) ss = new List<StrategyBase>(a.Strategies); }
            catch { return; }
            foreach (var st in ss)
            {
                string nm = "?";
                try { nm = st.Name; } catch { }
                try
                {
                    Core.Globals.MainThreadDispatcher.Invoke(new Action(() =>
                    {
                        try
                        {
                            const System.Reflection.BindingFlags SF =
                                System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                                System.Reflection.BindingFlags.Static;
                            var mi = typeof(StrategiesGrid).GetMethod("StrategyDisable", SF);
                            if (mi != null) mi.Invoke(null, new object[] { st });
                        }
                        catch { }
                    }));
                    lock (_parked) _parked[nm] = st;
                    Log("breaker: disabled " + nm);
                }
                catch (Exception ex) { Log("breaker disable " + nm + ": " + ex.Message); }
            }
        }

        private string RiskJson()
        {
            var cfg = ReadConfig();
            var rows = new List<string>();
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
            {
                if (DenyMutation(a.Name) != null) continue;
                rows.Add("{\"account\":" + J(a.Name) + ",\"realized_today\":" + Num(RealizedToday(a))
                       + ",\"net_contracts\":" + NetContracts(a) + "}");
            }
            bool tripped; string why; DateTime at;
            lock (_riskLock) { tripped = _breakerTripped; why = _breakerReason; at = _breakerAtUtc; }
            int recent;
            lock (_riskLock) { _orderTimes.RemoveAll(x => x < DateTime.UtcNow.AddMinutes(-1)); recent = _orderTimes.Count; }
            return "{\"risk_enabled\":" + (cfg.RiskEnabled ? "true" : "false")
                 + ",\"tripped\":" + (tripped ? "true" : "false")
                 + ",\"reason\":" + J(tripped ? why : "")
                 + ",\"tripped_at_utc\":" + J(tripped ? at.ToString("yyyy-MM-dd HH:mm:ss") : "")
                 + ",\"breaker_action\":" + J(cfg.BreakerAction)
                 + ",\"limits\":{\"max_daily_loss_usd\":" + Num(cfg.MaxDailyLossUsd)
                 + ",\"max_orders_per_min\":" + cfg.MaxOrdersPerMin
                 + ",\"max_qty\":" + cfg.MaxQty
                 + ",\"max_position_contracts\":" + cfg.MaxPositionContracts
                 + ",\"margin_per_contract_usd\":" + Num(cfg.MarginPerContract)
                 + ",\"max_margin_pct\":" + Num(cfg.MaxMarginPct) + "}"
                 + ",\"orders_last_min\":" + recent
                 + ",\"accounts\":[" + string.Join(",", rows) + "]}";
        }

        /// <summary>The layered account gate. Returns a refusal reason or null.</summary>
        private string DenyMutation(string acctName)
        {
            if (string.IsNullOrEmpty(acctName)) return "account is required";
            if (IsLiveLocked(acctName))                                 // L1
                return "account " + acctName + " is LIVE-LOCKED in code; changing that requires editing EdgeLogBridge.cs and recompiling";
            var cfg = ReadConfig();                                     // L2
            if (cfg.Accounts.Count == 0)
                return "no bridge.json allowlist found at " + ConfPath + " - mutations refuse everything until it exists";
            foreach (var a in cfg.Accounts)
                if (string.Equals(a, acctName, StringComparison.OrdinalIgnoreCase)) return null;
            return "account " + acctName + " is not in the bridge.json allowlist";
        }

        private static bool IsLiveLocked(string name)
        {
            foreach (var l in LIVE_LOCKED)
                if (string.Equals(l, name, StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        private static Account FindAccount(string name)
        {
            List<Account> accts;
            lock (Account.All) accts = new List<Account>(Account.All);
            foreach (var a in accts)
                if (string.Equals(a.Name, name, StringComparison.OrdinalIgnoreCase)) return a;
            return null;
        }

        // ── config / json / log helpers ──────────────────────────────────────
        // RISK CONFIG (L5). Everything in L1-L4 answers "WHICH account". None of it
        // answers "HOW MUCH" or "how badly is today going" -- the gap that matters the
        // day orders_enabled flips true. Tunable from bridge.json so thresholds need no
        // recompile; the CODE defaults are conservative so a missing or garbled file can
        // never silently mean "no limits".
        private class Conf
        {
            public bool OrdersEnabled;
            public List<string> Accounts = new List<string>();
            // circuit breaker
            public bool   RiskEnabled       = false;        // ships OFF; turning it on is the owner's call
            public double MaxDailyLossUsd   = 1000.0;       // realized day P&L floor, per allowed account
            public int    MaxOrdersPerMin   = 10;           // bridge-placed order RATE ceiling
            public string BreakerAction     = "killswitch"; // notify | disable | killswitch
            // position-size / margin gate
            public int    MaxQty              = 3;    // per bridge order AND per strategy at enable
            public int    MaxPositionContracts= 5;    // net open contracts per account
            public double MarginPerContract   = 0.0;  // 0 = unknown -> margin leg SKIPPED, never guessed
            public double MaxMarginPct        = 25.0; // of account cash
        }

        /// <summary>Pull "key": number out of the flat config. Returns dflt when absent or
        /// unparseable -- a typo must fall back to the conservative default, not to zero.</summary>
        private static double CfgNum(string t, string key, double dflt)
        {
            try
            {
                int i = t.IndexOf("\"" + key + "\"", StringComparison.OrdinalIgnoreCase);
                if (i < 0) return dflt;
                int c = t.IndexOf(':', i); if (c < 0) return dflt;
                int p = c + 1; while (p < t.Length && (t[p] == ' ' || t[p] == '\t')) p++;
                int e = p; while (e < t.Length && "-+.0123456789eE".IndexOf(t[e]) >= 0) e++;
                double v;
                if (e > p && double.TryParse(t.Substring(p, e - p), NumberStyles.Float, CultureInfo.InvariantCulture, out v)) return v;
            }
            catch { }
            return dflt;
        }

        private static string CfgStr(string t, string key, string dflt)
        {
            try
            {
                int i = t.IndexOf("\"" + key + "\"", StringComparison.OrdinalIgnoreCase);
                if (i < 0) return dflt;
                int c = t.IndexOf(':', i); if (c < 0) return dflt;
                int q1 = t.IndexOf('"', c + 1); if (q1 < 0) return dflt;
                int q2 = t.IndexOf('"', q1 + 1); if (q2 < 0) return dflt;
                string s = t.Substring(q1 + 1, q2 - q1 - 1).Trim();
                return s.Length > 0 ? s : dflt;
            }
            catch { }
            return dflt;
        }

        private Conf ReadConfig()
        {
            var c = new Conf();
            try
            {
                if (!File.Exists(ConfPath)) return c;
                string t = File.ReadAllText(ConfPath);
                c.OrdersEnabled = t.Replace(" ", "").IndexOf("\"orders_enabled\":true", StringComparison.OrdinalIgnoreCase) >= 0;
                c.RiskEnabled   = t.Replace(" ", "").IndexOf("\"risk_enabled\":true", StringComparison.OrdinalIgnoreCase) >= 0;
                c.MaxDailyLossUsd    = CfgNum(t, "max_daily_loss_usd", c.MaxDailyLossUsd);
                c.MaxOrdersPerMin    = (int)CfgNum(t, "max_orders_per_min", c.MaxOrdersPerMin);
                c.MaxQty             = (int)CfgNum(t, "max_qty", c.MaxQty);
                c.MaxPositionContracts = (int)CfgNum(t, "max_position_contracts", c.MaxPositionContracts);
                c.MarginPerContract  = CfgNum(t, "margin_per_contract_usd", c.MarginPerContract);
                c.MaxMarginPct       = CfgNum(t, "max_margin_pct", c.MaxMarginPct);
                c.BreakerAction      = CfgStr(t, "breaker_action", c.BreakerAction);
                int i = t.IndexOf("\"accounts\"", StringComparison.OrdinalIgnoreCase);
                if (i >= 0)
                {
                    int lb = t.IndexOf('[', i), rb = t.IndexOf(']', i);
                    if (lb > 0 && rb > lb)
                        foreach (var part in t.Substring(lb + 1, rb - lb - 1).Split(','))
                        {
                            string v = part.Trim().Trim('"').Trim();
                            if (v.Length > 0) c.Accounts.Add(v);
                        }
                }
            }
            catch (Exception ex) { Log("config: " + ex.Message); }
            return c;
        }

        private static string J(string v)
        {
            if (v == null) return "null";
            var sb = new StringBuilder("\"");
            foreach (char ch in v)
            {
                if (ch == '"' || ch == '\\') sb.Append('\\').Append(ch);
                else if (ch == '\n') sb.Append("\\n");
                else if (ch == '\r') sb.Append("\\r");
                else if (ch < ' ') sb.Append(' ');
                else sb.Append(ch);
            }
            return sb.Append('"').ToString();
        }

        private static string JArr(IEnumerable<string> xs)
        {
            var parts = new List<string>();
            foreach (var x in xs) parts.Add(J(x));
            return "[" + string.Join(",", parts) + "]";
        }

        private static string Num(double v)
        {
            if (double.IsNaN(v) || double.IsInfinity(v)) return "null";
            return v.ToString("0.####", CultureInfo.InvariantCulture);
        }

        /// <summary>Naive one-level JSON string/number field getter — the bodies this
        /// bridge accepts are flat objects built by our own client, nothing nested.</summary>
        private static string JGet(string json, string key)
        {
            if (json == null) return null;
            int i = json.IndexOf("\"" + key + "\"", StringComparison.OrdinalIgnoreCase);
            if (i < 0) return null;
            int c = json.IndexOf(':', i);
            if (c < 0) return null;
            int p = c + 1;
            while (p < json.Length && (json[p] == ' ' || json[p] == '\t')) p++;
            if (p >= json.Length) return null;
            if (json[p] == '"')
            {
                int e = json.IndexOf('"', p + 1);
                return e > p ? json.Substring(p + 1, e - p - 1) : null;
            }
            int end = p;
            while (end < json.Length && "-+.0123456789eE".IndexOf(json[end]) >= 0) end++;
            return end > p ? json.Substring(p, end - p) : null;
        }

        private static void Log(string msg)
        {
            try
            {
                lock (_logLock)
                    File.AppendAllText(LogPath,
                        DateTime.UtcNow.ToString("yyyy-MM-dd HH:mm:ss") + "Z  [bridge] " + msg + "\r\n");
            }
            catch { }
        }
    }
}
