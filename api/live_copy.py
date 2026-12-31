"""REAL-MONEY COPY (board 460, 2026-12-31): the QQQ order program a second time, for ORB #314 AV1 with
ONE share of real money, beside the paper program, which stays as it is.

WHY A COPY. Real money through the paper program's own switch would turn its fast path off (own-bar
decisions are PAPER only, api/ownbar.live_refusal) and end the paper record.

THE SAME CODE, another process: EDGELOG_QQQ_ROLE=live_copy (deploy/cloud/edgelog-qqq-live.service).
Everything it owns lies in <home>/qqq_live. It never publishes, never opens a live price connection
and never writes a file of the paper program or the signal program.

  PRICES AND WAKE-UP come from the paper program over two loopback ports: every QQQ trade, the
  bid/ask at most every QUOTE_EVERY_S, and the signal program's "rows committed" datagram.
  Freshness counts BOTH trades and quotes: trades alone pause longer than 5 s in half of all
  5-minute bars (400 bars to 31 Dec: median longest pause 5.5 s, any message 0.4 s at most).

  PRICES OLDER THAN OLD_S in the session: no new entry; a phone note once that lasts NOTE_AFTER_S
  or has cost an entry. While a trade is open the copy then asks Webull for the price itself, about
  once a second (SlowPrice), and feeds the same stop watch.

  FIRST BAR OF THE DAY not from Webull (today's or one of the 20 before): no ORB entry that day, one
  phone note (api/first_bar.py; the signal program writes the record).

  LOSS LIMITS (LIMITS): the order program's own three stops, in dollars. A hit closes the share and
  opens nothing more: the day until tomorrow, week and total until the owner deletes LOSS_STOP_HALT.
  The total counts every real trade of the book (not the 1-share test); deleting and making ARM_LIVE again does not reset it.

  START GUARD (refusals): any folder of the paper program, any leg but ORB, any size but 1, any
  order mode but LIVE = no start. The paper program in turn refuses the order mode LIVE.

  REHEARSAL: order mode LIVE without the ARM_LIVE file is OFF -- every order is written down
  (broker_orders.csv: bar_end_ts, send_ts) and none is sent. A touched stop goes to
  rehearsal_stops.csv. Only this module's own phone notes ring then."""
import csv
import json
import math
import os
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .order_speed import PRINT_MAX_AGE_S

ROLE = "live_copy"
DIR_NAME = "qqq_live"
LEG = "ORB"
TEST_LEG = "REALTEST"                        # api/real_test.py
NOT_NAMED = f"{LEG} is not switched on for real money"
SHARES = 1
# the owner's loss limits in dollars (31 December 2026), for 1 share: the day (closed trades and the
# open one), the week and all real trades together (closed trades only)
LIMITS = {"daily_loss_limit_usd": 25, "weekly_loss_limit_usd": 40, "max_loss_since_arm_usd": 60}
OWN_AREA = "QQQ real money"
NY = ZoneInfo("America/New_York")
FIRST_BAR = "first bar of the day: "         # its own phone note, never a second one for the entry
WAKE_PORT, PRICE_PORT = 47626, 47627
OLD_S = 5.0
NOTE_AFTER_S = 30.0
QUOTE_EVERY_S = 0.25
SLOW_EVERY_S = 1.0
SLOW_TIMEOUT_S = 6.0
SLOW_BACKOFF_S = 10.0
RESEND_MIN = 1                               # an entry held back is sent at most a minute later
BOOK_EVERY_S = 30.0
UNWATCHED_S = 60.0
AFTER_SEND_S, UNREAD_S = 10.0, 300.0         # the account is asked this long after an order; silent: a note
BAR_S, LATE_S, LATE_TELL_S = 300.0, 30.0, 10.0    # an order later than LATE_S after the end of its bar
LOGIN_EVERY_S = 600.0
SALE_LOGIN_S = 60.0
BLIND_S = 60                                 # live.sell_blind_s: this many seconds without a price = sell; 0 = off
HALT_ANSWER_S = 30.0                         # Webull answered this lately, but its last trade does not move: a halt
BLIND_COLS = ["ts_et", "trade_id", "side", "seconds_without_price", "last_price", "own_request", "what"]
KILL_NOTE_AFTER = 2
STOP_COLS = ["ts_et", "trade_id", "side", "kind", "level", "print_px", "print_to_decision_s", "shares"]


def is_copy():
    return str(os.environ.get("EDGELOG_QQQ_ROLE") or "").strip().lower() == ROLE


# -- start guard -------------------------------------------------------------------------------
def _inside(path, folder):
    try:
        p, f = (os.path.normcase(os.path.realpath(str(x))) for x in (path, folder))
        return p != f and os.path.commonpath([p, f]) == f
    except (ValueError, TypeError, OSError):
        return False


def size_refusals(cfg):
    """Why this executor config may not trade real money ([] = it may). Pure."""
    bad = []
    shares = cfg.get("shares") or {}
    on = sorted(k for k, v in shares.items() if v and k != LEG)
    if on:
        bad.append(f"strategies other than {LEG} are on: {', '.join(on)}")
    live = cfg.get("live") or {}
    for name, got in (("shares", shares.get(LEG)),
                      ("live.base_shares", (live.get("base_shares") or {}).get(LEG)),
                      ("live.max_shares", (live.get("max_shares") or {}).get(LEG))):
        if type(got) is not int or got != SHARES:
            bad.append(f"{name} for {LEG} is {got!r}, not {SHARES}")
    if cfg.get("broker_open_resend_window_min") != RESEND_MIN:
        bad.append(f"broker_open_resend_window_min is {cfg.get('broker_open_resend_window_min')!r}, "
                   f"not {RESEND_MIN}")
    if str(cfg.get("signal_source") or "engine").lower() != "engine":
        bad.append("signal_source is not engine")
    if str(cfg.get("size_mode") or "fixed").lower() != "fixed":
        bad.append("size_mode is not fixed")
    for name, want in LIMITS.items():
        if isinstance(cfg.get(name), bool) or cfg.get(name) != want:
            bad.append(f"{name} is {cfg.get(name)!r}, not {want}")
    for name in ("daily_loss_pct", "weekly_loss_pct"):      # a share of the balance would replace the dollars
        if isinstance(live.get(name), bool) or live.get(name) != 0:
            bad.append(f"live.{name} is {live.get(name)!r}, not 0")
    if isinstance(live.get("sell_blind_s", 0), bool) or live.get("sell_blind_s", 0) not in (0, BLIND_S):
        bad.append(f"live.sell_blind_s is {live.get('sell_blind_s')!r}, not 0 or {BLIND_S}")
    return bad


def refusals(home, out_dir, cfg, orders_cfg, orders_config_path, wake_port, lease_mode):
    """Why the copy may not start ([] = it may): wrong place first, then wrong size."""
    return (place_refusals(home, out_dir, cfg, orders_cfg, orders_config_path, wake_port, lease_mode)
            + rail_refusals(orders_cfg) + size_refusals(cfg))


def place_refusals(home, out_dir, cfg, orders_cfg, orders_config_path, wake_port, lease_mode):
    """Wrong folder, mode, port or lease: never started, whatever is held."""
    folder = os.path.join(str(home), DIR_NAME)
    bad = []
    if os.path.normcase(os.path.realpath(str(out_dir))) != os.path.normcase(os.path.realpath(folder)):
        bad.append(f"its folder is {out_dir}, not {folder}")
    for name, path in (("order settings", orders_config_path),
                       ("order state", orders_cfg.get("state_path")),
                       ("order kill file", orders_cfg.get("kill_file")),
                       ("ARM_LIVE", orders_cfg.get("arm_live_file")),
                       ("kill file", cfg.get("kill_file"))):
        if not _inside(path, folder):
            bad.append(f"{name} {path} is not inside {folder}")
    if str(orders_cfg.get("mode") or "").upper() != "LIVE":
        bad.append(f"the order mode is {orders_cfg.get('mode')!r}, not LIVE")
    if int(wake_port) != WAKE_PORT:
        bad.append(f"its wake port is {wake_port}, not {WAKE_PORT}")
    if lease_mode != "local":
        bad.append("lease_mode is not local")
    return bad


def rail_refusals(orders_cfg):
    bad = []
    rails = orders_cfg.get("rails") or {}
    for k in ("max_shares_per_leg", "max_total_position_shares"):
        if type(rails.get(k)) is not int or rails.get(k) != SHARES:
            bad.append(f"rails.{k} is {rails.get(k)!r}, not {SHARES}")
    legs = rails.get("live_legs") or []
    legs = {legs} if isinstance(legs, str) else {str(x) for x in legs}
    if legs not in (set(), {LEG}, {TEST_LEG}):
        bad.append(f"live_legs must be empty, {LEG} alone or {TEST_LEG} alone, not {sorted(legs)}")
    return bad


def share_on_disk(orders_state_path):
    """True when the copy's order state shows a real share or an order without a final answer (or
    cannot be read). No file = False."""
    from . import webull_orders as wo
    try:
        with open(orders_state_path, encoding="utf-8") as f:
            st = json.load(f)
        return (any(_signed(p) for p in (st.get("broker_sent_positions") or {}).values())
                or bool(wo.OrderAdapter._unanswered_orders(st)))
    except FileNotFoundError:
        return False
    except Exception:
        return True


def tell_refused(home, bad, log=print, send=None):
    """The copy did not start: one phone note a day, reason and danger (it is restarted every minute)."""
    if not is_copy():
        return
    from . import ntfy_push
    folder = os.path.join(str(home), DIR_NAME)
    path = os.path.join(folder, "REFUSED.json")
    share = share_on_disk(os.path.join(folder, "orders_state.LIVE.json"))
    real = share or os.path.exists(os.path.join(folder, "ARM_LIVE"))
    now = {"day": time.strftime("%Y-%m-%d"), "why": bad[0], "share": share, "real": real}
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f) == now:
                return
    except (OSError, ValueError):
        pass
    sent = (send or ntfy_push.send)(ntfy_push.plain(
        OWN_AREA, "CHECK NOW" if real else "rehearsal",
        "a REAL share may be open without a stop" if share else "the real-money program is not running"
        if real else "not affected (rehearsal, no real order)",
        f"it did not start: {bad[0]}", "close QQQ in the Webull app" if share else "ask Claude (PAPER-WB chat)",
        priority="urgent" if real else "default"), log=log)
    if sent:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(now, f)
        except OSError as e:
            log(f"[live-copy] REFUSED.json: {type(e).__name__}: {e}")


def start_refusals(home, out_dir, load_cfg, lease_mode):
    """The guard of BOTH programs, before anything else runs. Fails closed; never raises."""
    try:
        from . import ownbar, webull_orders
        orders_cfg = webull_orders.load_config()
        if not is_copy():
            bad = []
            if str(orders_cfg.get("mode") or "").upper() == "LIVE":
                bad.append("the paper program never sends real orders: its order mode is LIVE")
            if os.path.basename(os.path.normpath(str(out_dir))) == DIR_NAME:
                bad.append(f"{out_dir} belongs to the real-money copy")
            return bad
        for path in (os.path.join(str(out_dir), "config.json"), webull_orders.DEFAULT_CONFIG_PATH):
            if not os.path.exists(path):
                return [f"{path} is missing"]
        cfg = load_cfg()
        bad = place_refusals(home, out_dir, cfg, orders_cfg, webull_orders.DEFAULT_CONFIG_PATH,
                             ownbar.exec_port(), lease_mode)
        wrong = rail_refusals(orders_cfg) + size_refusals(cfg)
        root, ext = os.path.splitext(str(orders_cfg.get("state_path") or ""))
        if wrong and not bad and share_on_disk(f"{root}.LIVE{ext or '.json'}"):
            _MEM["close_only"] = wrong[0]    # it is the only seller of that share: start for closes
            return []
        return bad + wrong
    except Exception as e:
        return [f"the start guard could not read the settings ({type(e).__name__}: {e})"]


# -- the other programs' side: pass prices (paper program) and the wake-up (signal program) on --------------------------------------
class Relay:
    """Sends to the copy's ports on this machine, never waits, never raises. Off while the copy's
    folder has no config.json (looked at every 10 s at most)."""

    def __init__(self, home, clock=time.time):
        self._path = os.path.join(str(home), DIR_NAME, "config.json")
        self._clock = clock
        self._looked, self._on, self._quote_at, self._sock = 0.0, False, 0.0, None

    def on(self):
        now = self._clock()
        if abs(now - self._looked) > 10.0:
            self._looked, self._on = now, os.path.exists(self._path)
        return self._on

    def _send(self, port, data):
        try:
            if self._sock is None:
                self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self._sock.setblocking(False)
            self._sock.sendto(data, ("127.0.0.1", port))
        except Exception:
            pass

    def price(self, price, epoch, bid, ask, quote_epoch):
        if self.on():
            self._send(PRICE_PORT, json.dumps({"p": price, "t": epoch, "b": bid, "a": ask,
                                               "q": quote_epoch, "w": self._clock()}).encode())

    def quote(self, bid, ask, quote_epoch):
        if self.on() and abs(self._clock() - self._quote_at) >= QUOTE_EVERY_S:
            self._quote_at = self._clock()
            self._send(PRICE_PORT, json.dumps({"b": bid, "a": ask, "q": quote_epoch,
                                               "w": self._clock()}).encode())

    def wake(self, msg):
        """Called by the signal program itself, so a busy paper program never delays the copy."""
        if self.on():
            self._send(WAKE_PORT, msg)


_RELAY = {"r": None}


def relay(home):
    if _RELAY["r"] is None:
        _RELAY["r"] = Relay(home)
    return _RELAY["r"]


def attach(streamer, on_print, home):
    """Hook a new price stream up: the stop watch first, then (paper program) the relay."""
    if is_copy():
        streamer.on_print = on_print
        return
    r = relay(home)

    def both(price, epoch, bid=None, ask=None, quote_epoch=None):
        try:
            return on_print(price, epoch, bid, ask, quote_epoch)
        finally:
            r.price(price, epoch, bid, ask, quote_epoch)
    streamer.on_print = both
    streamer.on_quote = r.quote


# -- the copy's side -----------------------------------------------------------------------------
def _num(x):
    try:
        x = float(x)
        return x if math.isfinite(x) and x > 0 else None
    except (TypeError, ValueError):
        return None


class RelayStream:
    """Stands where WebullBarStreamer stands in the paper program, fed by the relay."""

    def __init__(self, symbols=None, log=print, clock=time.time, port=PRICE_PORT, slow=None):
        self.log, self._clock, self._port = log, clock, port
        self.on_print = None
        self._lock = threading.Lock()
        self._trade = self._quote = self._alive = None
        self._stop = threading.Event()
        self._sock = None
        self.slow = slow

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("127.0.0.1", self._port))
        self._sock.settimeout(0.5)
        threading.Thread(target=self._loop, name="live-copy-prices", daemon=True).start()
        if self.slow is None:
            self.slow = SlowPrice(self, log=self.log)
        self.slow.start()

    def stop(self):
        self._stop.set()
        if self.slow is not None:
            self.slow.stop()
        if self._sock is not None:
            self._sock.close()

    def _loop(self):
        while not self._stop.is_set():
            try:
                data, _ = self._sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                if self._stop.is_set():
                    return
                time.sleep(0.2)
                continue
            try:
                self.feed(data)
            except Exception as e:
                self.log(f"[live-copy] a price could not be read: {type(e).__name__}: {e}")

    def feed(self, data):
        m = json.loads(data)
        now = self._clock()
        sent = _num(m.get("w"))
        if sent is None or abs(now - sent) > OLD_S:
            return
        bid, ask, q = _num(m.get("b")), _num(m.get("a")), _num(m.get("q"))
        price, epoch = _num(m.get("p")), _num(m.get("t"))
        with self._lock:
            self._alive = sent
            if bid is not None and ask is not None and q is not None:
                self._quote = {"bid": bid, "ask": ask, "epoch": q}
            if price is not None and epoch is not None:
                self._trade = {"price": price, "epoch": epoch}
        if price is not None and epoch is not None and self.on_print is not None:
            self.on_print(price, epoch, bid, ask, q)

    def age(self):
        """Seconds since the paper program last passed anything on; None = never."""
        with self._lock:
            return None if self._alive is None else max(0.0, self._clock() - self._alive)

    def is_fresh(self):
        a = self.age()
        return a is not None and a <= OLD_S and self._trade is not None

    def trade_age(self):
        """Seconds since the last TRADE passed on happened; None = never. Quotes do not count: the
        stop acts on trades alone."""
        with self._lock:
            return None if self._trade is None else max(0.0, self._clock() - self._trade["epoch"])

    def _view(self, d):
        return None if d is None else dict(d, age=max(0.0, self._clock() - d["epoch"]))

    def last_trade(self):
        with self._lock:
            t = self._view(self._trade)
        return None if t is None else dict(t, size=None)

    def last_quote(self):
        with self._lock:
            return self._view(self._quote)

    def health(self):
        return {"fresh": self.is_fresh(), "connected": self.age() is not None,
                "last_message_age": self.age()}


def _bounded(fn, timeout):
    """fn() on a thread of its own, at most `timeout` seconds (this SDK's own limits are not
    reliable). A call that hangs is left behind and raises TimeoutError here."""
    box, done = {}, threading.Event()

    def run():
        try:
            box["v"] = fn()
        except Exception as e:
            box["e"] = e
        done.set()
    threading.Thread(target=run, name="live-copy-ask", daemon=True).start()
    if not done.wait(timeout):
        raise TimeoutError(f"no answer within {timeout:g} s")
    if "e" in box:
        raise box["e"]
    return box["v"]


def _snapshot_client():
    """-> ask(): one QQQ snapshot as a dict, with the key and the sign-in file the signal
    program's price requests use (the same set-up as cloud_signal's bar request)."""
    from . import qqq_exec as qe
    import logging
    with open(qe.WEBULL_KEYS, encoding="utf-8") as f:
        keys = json.load(f)
    from webull.core.client import ApiClient
    from webull.core.http.initializer.client_initializer import ClientInitializer
    from webull.data.common.category import Category
    from webull.data.quotes.market_data import MarketData
    api = ApiClient(keys["app_key"].strip(), keys["app_secret"].strip(),
                    (keys.get("region") or "us").strip().lower(),
                    token_check_duration_seconds=10, token_check_interval_seconds=3,
                    connect_timeout=4, timeout=5)
    api.set_token_dir(qe._WEBULL_TOKEN_DIR)
    api._file_logger_set = True
    logging.getLogger("webull.core").addHandler(logging.NullHandler())
    ClientInitializer.initializer(api)
    md = MarketData(api)

    def ask():
        r = md.get_snapshot(["QQQ"], Category.US_ETF)
        body = r.json() if hasattr(r, "json") else r
        return body[0] if isinstance(body, list) and body else body
    return ask


def read_snapshot(d):
    """(price, epoch, bid, ask, quote_epoch) out of one snapshot; price None = not usable."""
    def when(*names):
        for n in names:
            t = _num(d.get(n))
            if t is not None:
                return t / 1000.0 if t > 1e12 else t
        return None
    if not isinstance(d, dict):
        return None, None, None, None, None
    price = _num(d.get("price")) or _num(d.get("close")) or _num(d.get("last_price"))
    return (price, when("last_trade_time", "trade_time"), _num(d.get("bid")), _num(d.get("ask")),
            when("quote_time", "last_trade_time", "trade_time"))


class SlowPrice:
    """Asks Webull for the price about once a second, ONLY while a trade's level is watched and the
    last passed-on TRADE is too old for the stop watch. Once each morning it asks a single time to
    prove the request works (slow_price_checks.csv). Its prices go to the stop watch alone: they never allow an entry."""

    def __init__(self, stream, log=print, clock=time.time, make=_snapshot_client, watched=None):
        self.stream, self.log, self._clock, self._make = stream, log, clock, make
        self._watched = watched or self._armed
        self._ask, self._retry_at, self._stop = None, 0.0, threading.Event()
        self.last_ok, self.asked, self.failed, self._proved = None, 0, 0, None
        self.answered = None             # (when Webull last answered, time of its last trade, when that one moved)
        self._sign_ins = []              # its own count: prices never use up a sign-in of the orders

    def _client(self):
        if self._ask is None:
            self._ask = sign_in(lambda: _bounded(self._make, SLOW_TIMEOUT_S * 3), self._sign_ins, self._clock,
                                prices=True)
        return self._ask

    def _drop(self, e):
        """A new sign-in rewrites the shared sign-in file: only when Webull refused this one."""
        if any(w in str(e).upper() for w in LOGIN_WORDS):
            self._ask = None

    @staticmethod
    def _armed():
        from . import qqq_exec as qe
        return bool(qe._STOP_WATCH.armed())

    def start(self):
        threading.Thread(target=self._loop, name="live-copy-slow", daemon=True).start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(SLOW_EVERY_S):
            try:
                self.step()
                self.prove()
            except Exception as e:
                self.log(f"[live-copy] slow price step failed: {type(e).__name__}: {e}")

    def prove(self, nowdt=None):
        """Once a session day from 09:32 New York, before ORB can have opened: ask once, write down
        how long it took and how old the price was. Goes nowhere else."""
        from . import qqq_exec as qe
        nowdt = nowdt or qe._now_et()
        day = nowdt.strftime("%Y-%m-%d")
        if self._proved == day or nowdt.strftime("%H:%M") < "09:32" or not _in_session(nowdt):
            return None
        self._proved, t0, price, epoch, why = day, self._clock(), None, None, ""
        try:
            ask = self._client()
            t0 = self._clock()
            price, epoch = read_snapshot(_bounded(ask, SLOW_TIMEOUT_S))[:2]
        except Exception as e:
            self._drop(e)
            why = f"{type(e).__name__}: {str(e)[:120]}"
        now = self._clock()
        row = {"ts_et": nowdt.strftime("%Y-%m-%d %H:%M:%S"), "ok": price is not None and epoch is not None,
               "took_s": round(now - t0, 3), "age_s": "" if epoch is None else round(now - epoch, 3),
               "why": why}
        qe._append_csv(os.path.join(qe.OUT_DIR, "slow_price_checks.csv"), list(row), row, 400)
        self.log(f"[live-copy] morning check of the slow price: {row}")
        return row

    def step(self):
        """One pass -> True when a price the stop watch accepts reached it."""
        age = self.stream.trade_age()
        if (age is not None and age <= PRINT_MAX_AGE_S) or not self._watched() \
                or self._clock() < self._retry_at:
            return False
        try:
            client = self._client()
            self.asked += 1
            price, epoch, bid, ask, q = read_snapshot(_bounded(client, SLOW_TIMEOUT_S))
        except Exception as e:
            self.failed += 1
            self._drop(e)
            self._retry_at = self._clock() + SLOW_BACKOFF_S
            self.log(f"[live-copy] own price request failed, next one in {SLOW_BACKOFF_S:g} s: "
                     f"{type(e).__name__}: {str(e)[:200]}")
            return False
        if epoch is not None:
            now, old = self._clock(), self.answered
            known = old is not None and now - old[0] <= HALT_ANSWER_S
            self.answered = (now, epoch, epoch if not known else old[2] if old[1] == epoch else now)
        if price is None or epoch is None or abs(self._clock() - epoch) > PRINT_MAX_AGE_S:
            return False
        self.last_ok = self._clock()
        if self.stream.on_print is not None:
            self.stream.on_print(price, epoch, bid, ask, q)
        return True

    def works(self):
        return self.last_ok is not None and self._clock() - self.last_ok <= 2 * OLD_S


# -- in the copy's tick ------------------------------------------------------------------------------
_MEM = {"since": None, "book_ok": False, "book_at": 0.0, "unwatched": None, "login": None,
        "blind": None, "close_only": None, "result": None, "late_exit": None,
        "acct": None, "acct_at": 0.0, "sale": False, "sale_tries": [],
        "sighted": None, "orphan": None, "answers": {}}


def _in_session(nowdt):
    from . import market_calendar
    hm = nowdt.strftime("%H:%M")
    return bool(market_calendar.is_session(nowdt)) and "09:30" <= hm < market_calendar.session_close_et(nowdt)


def at_stake(adapter=None):
    """True unless this is a clean rehearsal: ARM_LIVE is there, or a real share or an unanswered
    order is booked, whatever the order mode says. Doubt = True."""
    from . import qqq_exec as qe
    try:
        a = adapter or qe._get_broker_adapter()
        return bool(a.effective_mode()[0] == "LIVE" or os.path.exists(a._arm_file())
                    or a._held_legs(a._state) or a._unanswered_orders(a._state))
    except Exception:
        return True


def sure_zero(mem, now, gap=30.0):
    """Webull said 0 shares: believed only when it says so again at least `gap` s later. The caller
    drops mem["zero_at"] when it reads anything else."""
    if mem.get("zero_at") is None:
        mem["zero_at"] = now
    return now - float(mem["zero_at"]) >= gap


def _tell(state, key, problem, priority, log):
    """One phone note a day per key. Priority "default" = good news, no action."""
    from . import ntfy_push, qqq_exec as qe
    real = at_stake()
    qe._say(state, f"live_copy:{key}", f"{qe._phone_day(None)} {key}", ntfy_push.plain(
        OWN_AREA, "rehearsal" if not real else "OK" if priority == "default" else "CHECK NOW",
        "not affected (rehearsal, no real order)" if not real
        else None if priority == "default" else "the real-money share", problem,
        "nothing" if priority == "default" else "ask Claude (PAPER-WB chat)", priority=priority if real else "default"), log=log)


def _failed(state, what, e, log, key="check_failed", priority="high",
            problem="one of its own checks fails, it may open no new trade"):
    log(f"[live-copy] {what} failed: {type(e).__name__}: {e}")
    try:
        _tell(state, key, problem, priority, log)
    except Exception as e2:
        log(f"[live-copy] no phone note: {type(e2).__name__}: {e2}")


def block_entries(state, cfg, nowdt, log=print, clock=time.time):
    """None, or why the copy opens nothing now. Called by every tick in the session, BEFORE the stop
    watch's step: whatever raises in here means no entry, never a lost stop (S7)."""
    if not is_copy():
        return None
    try:
        return _block_entries(state, cfg, nowdt, log, clock)
    except Exception as e:
        _failed(state, "the check before an entry", e, log)
        return "one of the copy's own checks failed"


def _block_entries(state, cfg, nowdt, log, clock):
    from . import qqq_exec as qe
    if _MEM["close_only"]:
        _tell(state, "close_only", f"wrong setting, it only closes the open share: {_MEM['close_only']}",
              "urgent", log)
        return _MEM["close_only"]
    bad = size_refusals(cfg)
    if bad:
        _tell(state, "settings", f"its settings changed, no new trade: {bad[0]}", "high", log)
        return bad[0]
    adapter = qe._get_broker_adapter(log=log)
    if adapter.effective_mode()[0] == "LIVE" and LEG not in qe.webull_orders.live_legs(adapter.cfg):
        return NOT_NAMED                     # the day of the 1-share test: no book trade either
    if (adapter.effective_mode()[0] == "LIVE" and adapter._held_legs(adapter._state).get(LEG)
            and not (state.get("legs") or {}).get(LEG)):
        return "a share of the last trade is still booked, it is sold first"      # orphan_sale
    kb = state.get("_kill_broker") or {}
    if kill_open(kb) and not kb.get("last_try"):     # KILL was taken away with its order open
        why = "the last KILL order has no final answer"
        if abs(clock() - float(kb.get("asked") or 0)) >= BOOK_EVERY_S:
            kb["asked"] = clock()
            mode = adapter.effective_mode()[0]
            why = _ask_kill(adapter, mode, kb) if mode == "LIVE" else why
        if why:
            _tell(state, "kill_waits", "Webull has not answered the last KILL order, look in the Webull "
                                       "app whether QQQ is open", "urgent", log)
            return why
        _MEM["book_ok"] = False                      # compare account and book again
    why = (book_check(state, adapter, log=log, clock=clock)
           or result_block(state, adapter, log=log, clock=clock))
    if why:
        return why
    if not _in_session(nowdt):
        _MEM["since"] = None
        return None
    s = qe._qqq_stream_instance()
    if s is not None and s.is_fresh():
        if _MEM["since"] is not None and clock() - _MEM["since"] > OLD_S:
            log(f"[live-copy] prices are back after {clock() - _MEM['since']:.0f} s")
        _MEM["since"] = None
        return first_bar_block(state, nowdt, log)
    if _MEM["since"] is None:
        _MEM["since"] = clock()
        log("[live-copy] prices passed on by the paper program are old -- no new entry")
    if clock() - _MEM["since"] >= NOTE_AFTER_S:
        _tell(state, "prices", "it gets no prices from the paper program and opens no new trade",
              "high", log)
    return f"prices are older than {OLD_S:g} s"


def first_bar_block(state, nowdt, log=print):
    """None, or why no ORB entry today: a first bar of the day that is not Webull's, today's or one
    of the 20 before (api/first_bar.py). One phone note a day; before READY_AT it only waits."""
    from . import cloud_signal, first_bar
    try:
        why = first_bar.why_not(cloud_signal.DEFAULT_PATHS["ohlc_dir"], nowdt)
    except Exception as e:                       # readable, but not our shape
        log(f"[live-copy] first bar record: {type(e).__name__}: {e}")
        why = "the record of the first bars cannot be read"
    if why is None:
        return None
    if nowdt.strftime("%H:%M") >= first_bar.READY_AT:
        _tell(state, "first_bar", f"no {LEG} trade today, {why}", "high", log)
    return FIRST_BAR + why


# -- what the real trades made (the loss limits) ---------------------------------------------------
SALE_FILE = "SALE_PRICE"
ANSWERS = "sale_answers.json"                    # {entry's signal id: price or NONE}: the order list drops
                                                 # a column that is not its own with the next order


def _answers():
    from . import qqq_exec as qe
    try:
        with open(os.path.join(qe.OUT_DIR, ANSWERS), encoding="utf-8") as f:
            return dict(json.load(f))
    except FileNotFoundError:
        return {}


def _rows():
    from . import qqq_exec as qe
    try:
        with open(qe.BROKER_ORDERS_CSV, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        return []
    said = _answers()
    for r in rows:
        if said and r.get("intent") == "OPEN" and r.get("signal_id") in said:
            r["sale_px"] = said[r["signal_id"]]
    return rows


def real_trades(rows, modes):
    """One dict per entry in `rows`, in time order. An entry never mixes with the one before. A sale of any
    name (ORB or KILL) closes the open trade. A later sale with Webull's own price takes the place of an
    earlier one without (that order died). `sale_px` on the entry's row = the owner's answer (ANSWERS)."""
    out, cur, last = [], None, None
    for r in rows:
        if r.get("mode") not in modes or str(r.get("ok")) != "True" or not (_num(r.get("shares")) or 0) > 0:
            continue
        fill = _num(r.get("broker_fill_px"))
        px = fill if fill is not None else _num(r.get("shadow_px"))
        if r.get("intent") == "OPEN":
            t = {"id": r.get("signal_id"), "side": r.get("side"), "n": _num(r.get("shares")), "open": px,
                 "px": None, "ts": str(r.get("ts_et") or ""), "opened": str(r.get("ts_et") or ""), "closed": False, "sure": False,
                 "webull": fill is not None, "none": False}
            out.append(t)
            said = str(r.get("sale_px") or "").strip()
            if said:
                t.update(px=_num(said), none=said.upper() == "NONE", closed=True, sure=True)
            cur, last = (None if said else t), t
        elif r.get("intent") == "CLOSE":
            t = cur or (last if last and not last["sure"] and fill is not None else None)
            if t is None or r.get("side") == t["side"]:
                continue
            t.update(px=px, ts=str(r.get("ts_et") or ""), closed=True, sure=fill is not None,
                     webull=t["webull"] or fill is not None)
            cur = None
    return out


def _result(t):
    if t["none"]:
        return 0.0
    if t["px"] is None or t["open"] is None:
        return None
    return (t["px"] - t["open"]) * (1 if t["side"] == "BUY" else -1) * t["n"]


def realized(start_ts, modes):
    """(dollars, sales, any price from Webull) of the real trades closed at or after start_ts."""
    try:
        got = [(t, _result(t)) for t in real_trades(_rows(), modes) if t["closed"] and t["ts"] >= start_ts]
    except Exception:
        return 0.0, 0, False
    got = [(t, v) for t, v in got if v is not None]
    return round(sum(v for _t, v in got), 2), len(got), any(t["webull"] for t, _v in got)


def _owner_price(unknown, log):
    """The owner's answer for the oldest trade without a result: one number (what the share was sold or
    bought back at, from the Webull app), or NONE = that trade never happened. True = written down."""
    from . import qqq_exec as qe
    path, t = os.path.join(qe.OUT_DIR, SALE_FILE), unknown[0]
    try:
        with open(path, encoding="utf-8-sig") as f:
            said = f.read(32).strip().upper()
        written = datetime.fromtimestamp(os.path.getmtime(path), NY).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, UnicodeDecodeError):
        return False
    if written < t["opened"]:
        log(f"[live-copy] {SALE_FILE} is older than the trade it would answer ({written}) -- not used")
        return False
    px = _num(said)
    if said != "NONE" and not (px and t["open"] and abs(px / t["open"] - 1) <= 0.2):
        log(f"[live-copy] {SALE_FILE} is not a price near the entry ({t['open']}) -- not used")
        return False
    keep = os.path.join(qe.OUT_DIR, ANSWERS)
    with open(keep + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dict(_answers(), **{t["id"]: said}), f)
    os.replace(keep + ".tmp", keep)
    log(f"[live-copy] {t['id']}: result written down from the owner's {SALE_FILE}: {said}")
    os.replace(path, f"{path}.done-{qe._now_et():%Y%m%d-%H%M%S}")
    return True


def result_block(state, adapter, log=print, clock=time.time):
    """REAL MONEY ONLY. None, or why nothing is opened: a real trade is over and nobody knows what it
    was sold at (KILL without a price, sold by hand, a sale Webull never confirmed)."""
    from . import qqq_exec as qe
    if adapter.effective_mode()[0] != "LIVE":
        return None
    if qe._send_inflight_future() is not None or adapter._unanswered_orders(adapter._state):
        return None                              # still on its way, the entry has its own checks
    held = bool(adapter._held_legs(adapter._state))
    trades = real_trades(_rows(), ("LIVE",))
    unknown = [t for i, t in enumerate(trades) if _result(t) is None
               and not (held and not t["closed"] and i == len(trades) - 1)]
    if unknown and not _owner_price(unknown, log):
        first = _MEM.get("result") or clock()
        _MEM["result"] = first
        if clock() - first >= UNWATCHED_S:
            _tell(state, "result_unknown", "it does not know what the last real share was sold at, so it "
                                           "opens no new trade; tell Claude the price from the Webull app",
                  "high", log)
        return "the result of the last real trade is not known"
    _MEM["result"] = None
    return "the result of the last real trade was just written down" if unknown else None


def _signed(d):
    try:
        return float((d or {}).get("qty", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def book_check(state, adapter, log=print, clock=time.time):
    """REAL MONEY ONLY. After every start, no entry until the QQQ in the real account, the shares the
    order gateway booked and the open trades agree: catches a lost book file and QQQ that is not
    the copy's (KILL would sell it). None = they agree, checked once per start."""
    from . import qqq_exec as qe
    if adapter.effective_mode()[0] != "LIVE" or _MEM["book_ok"]:
        return None
    if abs(clock() - _MEM["book_at"]) < BOOK_EVERY_S:
        return "the real account is not compared with the book yet"
    _MEM["book_at"] = clock()
    if qe._send_inflight_future() is not None or adapter._unanswered_orders(adapter._state):
        return "an order has no final answer from Webull yet"
    broker = (qe._positions_with_timeout(adapter, log=log) or {}).get("broker")
    if broker is None:
        _tell(state, "account_unread", "it cannot read the real account and opens no new trade",
              "urgent", log)
        return "the real account could not be read"
    at = float(broker.get(qe.BROKER_SYMBOL, 0.0) or 0.0)
    booked = sum(_signed(p) for p in ((adapter.status() or {}).get("broker_sent_positions") or {}).values())
    lots = 0.0
    for lot in (state.get("legs") or {}).values():
        if isinstance(lot, dict) and not lot.get("broker_closed"):
            lots += float(lot.get("shares_remaining") or 0) * (1 if lot.get("side") == "long" else -1)
    believed = {k: _signed(p) for k, p in (adapter._state.get("believed_positions") or {}).items()
                if _signed(p)}
    if at == booked == lots == 0 and (believed or adapter._state.get("open_legs")):
        # left over from a rehearsal trade that was open when real money was switched on
        if not adapter._lock.acquire(timeout=1.0):
            return "the gateway's books are busy"
        try:
            adapter._state["believed_positions"], adapter._state["open_legs"] = {}, {}
            adapter._save_state()
        finally:
            adapter._lock.release()
        log(f"[live-copy] nothing is held anywhere: the gateway forgets its rehearsal trade {believed}")
        believed = {}
    if at == booked == lots == sum(believed.values()):
        _MEM["book_ok"] = True
        log(f"[live-copy] the real account, the gateway and the book agree: {at:g} QQQ")
        return None
    log(f"[live-copy] the real account holds {at:g} QQQ, the gateway booked {booked:g}, the open trades "
        f"{lots:g}, it believes {believed} -- no new entry")
    if at and not booked and not lots:
        _tell(state, "no_stop", f"a real QQQ share may be open without a stop ({abs(at):g} QQQ in the account, none "
                                f"in its book); look in the Webull app", "urgent", log)
    elif at or booked:                       # a trade of the rehearsal alone is no real share
        _tell(state, "book_differs", f"the real account holds {at:g} QQQ, but its own book says "
                                     f"{lots:g}, so it opens no new trade", "urgent", log)
    return "the real account and the book differ"


def _blind_note(state, cfg, log, clock):
    """The watched trade has had no trade price young enough for the stop watch for NOTE_AFTER_S,
    neither passed on nor asked for."""
    from . import qqq_exec as qe
    s = qe._qqq_stream_instance()
    age = s.trade_age() if s is not None else None
    slow = getattr(s, "slow", None)
    if LEG not in qe._STOP_WATCH.armed() or (age is not None and age <= PRINT_MAX_AGE_S):
        _MEM["blind"] = None
        return
    if _MEM["blind"] is None:
        _MEM["blind"] = clock()
    last = max(_MEM["blind"], (slow.last_ok or 0.0) if slow is not None else 0.0)
    if clock() - last >= NOTE_AFTER_S:
        _tell(state, "held_blind", "it holds a trade and gets no trade prices, so " + (
            f"it sells after {BLIND_S} s without one" if _on(cfg) else
            "its stop acts only when the 5-minute bar closes"), "urgent", log)


ANSWER_AFTER_S, ANSWER_EVERY_S = 120.0, 30.0


def _ask_order(adapter, coid, account_id):
    """One look at Webull's record of an order, in a thread of its own; its final answer goes into the books."""
    job = {}

    def run():
        try:
            client = adapter._clients.get("LIVE")        # never a new sign-in (as _read_account)
            ans = adapter._lookup_order(client, account_id, coid) if client is not None else None
            if ans and adapter._lock.acquire(timeout=5.0):
                try:
                    job["change"] = adapter._settle_part_answer(coid, ans)
                finally:
                    adapter._lock.release()
        except Exception as e:
            job["error"] = type(e).__name__
        job["done"] = True
    threading.Thread(target=run, name="live-copy-order", daemon=True).start()
    return job


def late_answers(adapter, after_s=ANSWER_AFTER_S, every_s=ANSWER_EVERY_S, log=print, clock=time.time):
    """REAL MONEY ONLY (S7). An order without a final answer stops KILL, the late sale, the account check and
    the loss count. The program's own lookups give up after a while; this one asks again, the
    oldest-asked first, until Webull says how it ended."""
    from . import qqq_exec as qe
    m = _MEM["answers"]
    if qe._send_inflight_future() is not None or abs(clock() - m.get("at", 0.0)) < every_s:
        return
    if m.get("job") and not m["job"].get("done") and clock() - m["at"] < 60:
        return
    parts = adapter._state.get("order_parts") or {}
    asked = m.setdefault("asked", {})
    old = sorted((c for c in adapter._unanswered_orders(adapter._state)
                  if c in parts and clock() - float(parts[c].get("ts") or 0) >= after_s),
                 key=lambda c: asked.get(c, 0.0))
    if old:
        m["at"] = asked[old[0]] = clock()
        log(f"[live-copy] {old[0]} has no final answer yet: asked again")
        m["job"] = _ask_order(adapter, old[0], parts[old[0]].get("account_id"))


def settle_rows(state, adapter, log=print):
    """REAL MONEY ONLY (S7). A buy or sale without an answer that Webull later confirms: its row in
    broker_orders.csv still says "not ok", so its trade would be missing from the loss limits. The row becomes
    ok with the shares the books count, and Webull's price is asked for. No row = one is written."""
    from . import qqq_exec as qe
    done = state.setdefault("_settled_rows", [])
    todo = [(c, dict(p)) for c, p in list((adapter._state.get("order_parts") or {}).items())
            if p.get("leg") == LEG and not p.get("resting") and not p.get("pending")
            and int(p.get("booked") or 0) > 0 and c not in done]
    if not todo or qe._send_inflight_future() is not None:
        return
    from .webull_orders import _sanitize_client_order_id as clean
    rows = _rows()
    for coid, p in todo:
        what = p.get("intent")
        row = next((r for r in rows if r.get("intent") == what and coid in (
            r.get("client_order_id"), clean(r.get("signal_id") or "x"))), None)
        sid = (row or {}).get("signal_id") or coid
        if row is None or str(row.get("ok")) != "True":
            new = {"ok": True, "sent": True, "mode": "LIVE", "shares": int(p["booked"]),
                   "reason": "Webull confirmed it later"}
            if row is None:
                at = datetime.fromtimestamp(float(p.get("ts") or time.time()), qe._now_et().tzinfo)
                qe._append_csv(qe.BROKER_ORDERS_CSV, qe.BROKER_ORDER_COLS, dict(
                    new, ts_et=at.strftime("%Y-%m-%d %H:%M:%S"), leg=LEG, intent=what, side=p.get("side"),
                    signal_id=sid, client_order_id=coid), qe.BROKER_ORDERS_KEEP)
            elif not qe._update_broker_order_row(sid, new, log=log):
                continue                                  # the file is busy: next tick
            qe._queue_broker_fill_capture(
                state, leg=LEG, intent=what, signal_id=sid, account_id=p.get("account_id"),
                shadow_px=_num((row or {}).get("shadow_px")), log=log,
                side="long" if (p.get("side") == "BUY") == (what == "OPEN") else "short", live=True)
            log(f"[live-copy] the {LEG} {what} {coid} counts now: Webull confirmed it later")
        done.append(coid)
    del done[:-50]


def orphan_sold_here(leg, nowdt):
    """True = the copy sells a share left after its trade was over by itself (orphan_sale), so no note
    may ask the owner to sell it too."""
    return is_copy() and leg == LEG and nowdt is not None and _in_session(nowdt)


ORPHAN_S = 60.0


def orphan_sale(state, adapter, nowdt, log=print, clock=time.time):
    """REAL MONEY ONLY (S7). The books hold a share, no trade is open, and no order is on its way, unanswered
    or waiting: the buy was confirmed after its trade's own exit, or an accepted sale died. Sold at once, through the one way every
    exit takes (_mirror_to_broker: books, re-send queue, no double), once the real account shows it too: the
    owner may have sold it by hand while Webull gave no answer (account_watch then clears the books). An
    account that cannot be read for ORPHAN_S does not hold the sale up."""
    from . import qqq_exec as qe
    lot = (state.get("legs") or {}).get(LEG)
    if lot:
        state["_last_lot"] = {k: lot.get(k) for k in ("trade_id", "entry_px")}
        return
    n, kb = adapter._held_legs(adapter._state).get(LEG), state.get("_kill_broker") or {}
    if (not n or not _in_session(nowdt) or qe._send_inflight_future() is not None or qe._SEND_BATCH["items"]
            or adapter._unanswered_orders(adapter._state) or kb.get("last_try") or kill_open(kb)
            or any((q or {}).get("leg") == LEG for q in (state.get("_broker_resend") or {}).values())):
        _MEM["orphan"] = None
        return
    m = _MEM["orphan"] = _MEM.get("orphan") or {"since": clock()}
    job, unread = m.get("job"), clock() - m["since"] >= ORPHAN_S and not m.get("seen")
    if job and job.get("done"):
        m["job"], qty = None, job.get("qty")
        if qty is not None and qty != n:
            m["seen"] = True
            return
        if qty is None and not unread:
            return
    elif not unread:
        if not job or clock() - job["at"] > 20:
            m["job"] = _ask_account(adapter)
            m["job"]["at"] = clock()
        return
    _MEM["orphan"] = None
    last, side = state.get("_last_lot") or {}, "long" if n > 0 else "short"
    trade_id = last.get("trade_id") or f"{LEG}_LATE-{nowdt.strftime('%Y%m%d')}-{side[0].upper()}"
    base = qe._broker_signal_id(LEG, None, "CLOSE", trade_id=trade_id)
    tries = sum(1 for r in _rows() if str(r.get("signal_id") or "").startswith(base))
    log(f"[live-copy] {n:g} {LEG} booked without an open trade: sold now")
    _tell(state, "orphan", "a share was still there after its trade was over; it sells that share now by "
                           "itself, do not sell it by hand", "urgent", log)
    qe._mirror_to_broker(state, leg=LEG, side=side, shares=abs(int(n)), shadow_px=any_price(last)[0],
                         intent="CLOSE", ts=None, trade_id=trade_id, resend=tries + 1, nowdt=nowdt, log=log)


def blind_sale(state, cfg, nowdt, adapter, log=print, clock=time.time):
    """Board 478. BLIND_S without one usable price, neither passed on nor asked for, while the stop watch
    guards a trade: sell it, through the stop watch's own step (one seller, entry confirmed, no double).
    Only with live.sell_blind_s = BLIND_S; otherwise, and in the rehearsal, it is only written down, once a
    trade. The time starts new after a restart. Webull answers but its last trade does not move = trading is
    halted: nothing can be sold, one note; BLIND_S without an answer ends that."""
    from . import qqq_exec as qe
    item = qe._STOP_WATCH.armed().get(LEG)
    lot = (state.get("legs") or {}).get(LEG)
    if not item or not lot or lot.get("trade_id") != item["trade_id"] or not _in_session(nowdt):
        _MEM["sighted"] = None
        return
    s, now = qe._qqq_stream_instance(), clock()
    slow = getattr(s, "slow", None)
    m = _MEM.get("sighted")
    if not m or m["trade_id"] != item["trade_id"]:
        m = _MEM["sighted"] = {"trade_id": item["trade_id"], "at": now}
    age = s.trade_age() if s is not None else None
    seen = max(m["at"], now - age if age is not None else 0.0, getattr(slow, "last_ok", None) or 0.0)
    if seen > m["at"]:
        m.update(at=seen)
        m.pop("halt", None)
    if now - seen < BLIND_S:
        return
    got = getattr(slow, "answered", None)
    if got and now - got[0] <= HALT_ANSWER_S:            # the market's own word: moves = trades go on
        m["halt"] = now - got[2] >= BLIND_S - 5
    elif not got or now - got[0] >= BLIND_S:             # Webull is silent too: nobody says halt any more (S7)
        m.pop("halt", None)
    mode = adapter.effective_mode()[0]
    real, on = mode == "LIVE", _on(cfg)
    held = abs(adapter._held_legs(adapter._state).get(LEG) or 0)
    if real and (not held or lot.get("broker_closed") or adapter._unanswered_orders(adapter._state)
                 or qe._send_inflight_future() is not None or kill_open(state.get("_kill_broker"))):
        return
    price, _src = any_price(lot)
    what = "halted, nothing sent" if m.get("halt") else "sold" if real and on else "would have sold"
    if lot.get("blind_noted") != what:
        lot["blind_noted"] = what
        qe._append_csv(os.path.join(qe.OUT_DIR, "blind_sales.csv"), BLIND_COLS, {
            "ts_et": nowdt.strftime("%Y-%m-%d %H:%M:%S"), "trade_id": item["trade_id"], "side": lot.get("side"),
            "seconds_without_price": round(now - seen, 1), "last_price": price,
            "own_request": "answered" if got and now - got[0] <= HALT_ANSWER_S else "no answer", "what": what}, 2000)
        log(f"[live-copy] no usable price for {now - seen:.0f} s: {what}")
    if m.get("halt"):
        if real:
            _tell(state, "halted", "QQQ does not trade at the moment (a halt), so its share cannot be sold; "
                                   "look in the Webull app", "urgent", log)
        return
    if real and on:
        qe._STOP_WATCH.force(LEG, f"{BLIND_S} s without prices", price)


def _on(cfg):
    return (cfg.get("live") or {}).get("sell_blind_s") == BLIND_S


def watch_note(state, cfg, nowdt, log=print, clock=time.time):
    """Every tick of the session: a note when the open trade gets no prices; and with REAL MONEY when
    it has had no live stop watch for UNWATCHED_S (Webull never confirmed the entry, or the
    watch is off), when Webull refused the login, and when real orders are off although ARM_LIVE
    is there or a share is booked. Stands before the stop watch's step, so it never raises (S7)."""
    if not is_copy():
        return
    try:
        _watch_note(state, cfg, nowdt, log, clock)
    except Exception as e:
        _failed(state, "the check of the open share", e, log, "share_check", "urgent",
                "a check of the open share fails, look at QQQ in the Webull app")


def _watch_note(state, cfg, nowdt, log, clock):
    from . import qqq_exec as qe
    _blind_note(state, cfg, log, clock)
    adapter = qe._get_broker_adapter(log=log)
    _late_exit_note(state, adapter, log)
    account_watch(state, adapter, log, clock)
    if adapter.effective_mode()[0] == "LIVE":
        try:
            late_answers(adapter, log=log, clock=clock)
            settle_rows(state, adapter, log)
        except Exception as e:
            _failed(state, "counting an order confirmed late", e, log, "late_order")
        orphan_sale(state, adapter, nowdt, log, clock)
    try:
        blind_sale(state, cfg, nowdt, adapter, log, clock)
    except Exception as e:                                # never in the way of the notes below
        log(f"[live-copy] the check for missing prices failed: {type(e).__name__}: {e}")
    if _MEM.get("sale") and not adapter._held_legs(adapter._state):
        _MEM["sale"] = False
    if adapter.effective_mode()[0] != "LIVE":
        if at_stake(adapter):
            log(f"[live-copy] armed or holding, but no orders go out: {adapter.effective_mode()[1]}")
            _tell(state, "armed_off", "real orders do not go out although it is armed or holds a share, "
                                      "close QQQ in the Webull app", "urgent", log)
        return
    if _MEM["login"]:
        _tell(state, "login", "Webull refused its login and it signs in again by itself; look in the "
                              "Webull app whether QQQ is still open", "urgent", log)
        _MEM["login"] = None
    lot = (state.get("legs") or {}).get(LEG)
    # the watch is armed for an unanswered entry too, but then its stop sends nothing
    watched = LEG in qe._STOP_WATCH.armed() and qe._resting_entry_confirmed(adapter, lot, LEG)[0]
    if (not lot or lot.get("broker_closed") or watched or not _in_session(nowdt)
            or qe._past_flat_by(nowdt, cfg.get("session") or {})):
        _MEM["unwatched"] = None
        return
    if _MEM["unwatched"] is None:
        _MEM["unwatched"] = clock()
    elif clock() - _MEM["unwatched"] >= UNWATCHED_S:
        _tell(state, "unwatched", "its open trade has no live stop watch (Webull may not have confirmed "
                                  "the entry), the stop acts only at the bar close", "urgent", log)


LOGIN_WORDS = ("INVALID_TOKEN", "UNAUTHORIZED", "ERROR_INIT_TOKEN", "ERROR_CHECK_TOKEN",
               "HTTP STATUS: 401")


def sale_wanted(intent="CLOSE"):
    """A sale (or KILL) goes out now: until one is accepted or nothing is held, the orders may sign in
    once a minute (S7: a login refused for 20 s held a sale back for 10 minutes)."""
    if is_copy() and intent == "CLOSE":
        _MEM["sale"] = True


def sign_in(build, tries, clock=time.time, prices=False):
    """Every sign-in of the copy (OrderAdapter._client): at most two in LOGIN_EVERY_S, because each
    one may rewrite the sign-in file the paper program reads and ask the owner for an approval.
    While a sale waits: two at once, then one in SALE_LOGIN_S, on a list no other request uses up.
    A try that failed for another reason (no network) does not count, one that hung does."""
    now = clock()
    sale = bool(_MEM.get("sale")) and not prices
    if sale:
        tries = _MEM["sale_tries"]
    tries[:] = [t for t in tries if 0 <= now - t < LOGIN_EVERY_S]
    if sale and len(tries) >= 2 and now - tries[-1] < SALE_LOGIN_S:
        raise RuntimeError(f"no new sign-in at Webull for {SALE_LOGIN_S - (now - tries[-1]):.0f} s more")
    if not sale and len(tries) >= 2:
        raise RuntimeError(f"no new sign-in at Webull for {LOGIN_EVERY_S - (now - tries[0]):.0f} s more")
    tries.append(now)
    try:
        return build()
    except Exception as e:
        if not isinstance(e, TimeoutError) and not any(w in str(e).upper() for w in LOGIN_WORDS):
            tries.remove(now)
        raise


def login_check(adapter, rec, clock=time.time, log=print):
    """Webull refused the login of an order: drop the signed-in client, so the next send (the close
    re-send comes by itself) signs in again. At most once in LOGIN_EVERY_S (SALE_LOGIN_S while a sale
    waits): a new sign-in may ask the owner for an approval and it rewrites the shared sign-in file."""
    if not is_copy() or not isinstance(rec, dict):
        return False
    if rec.get("ok"):
        _MEM["sale"] = False
        return False
    text = f"{rec.get('reason') or ''} {rec.get('error') or ''}".upper()
    if rec.get("http_status") != 401 and not any(w in text for w in LOGIN_WORDS):
        return False
    _MEM["login"] = True
    if abs(clock() - float(_MEM.get("login_at") or 0)) < (SALE_LOGIN_S if _MEM.get("sale")
                                                               else LOGIN_EVERY_S):
        return False
    _MEM["login_at"] = clock()
    adapter._clients.pop(adapter.effective_mode()[0], None)
    log("[live-copy] Webull refused the login -- the next order signs in again")
    return True


def any_price(lot):
    """(price, source) for the BOOK when nothing fresh prices a close: the market order itself needs
    none, and a trade must never stay open for want of a figure."""
    from . import qqq_exec as qe
    s = qe._qqq_stream_instance()
    last = (s.last_trade() or {}).get("price") if s is not None else None
    return (_num(last) or _num(lot.get("entry_px")) or 1.0), "last_known"


def _book_sold(adapter, side, qty):
    """Shares a KILL order sold (or bought back) leave the gateway's books, so that no other close
    is sent for them. False = the books were busy, ask again."""
    left = float(qty or 0)
    for leg, held in sorted(adapter._held_legs(adapter._state).items()):
        n = min(left, abs(held)) if side is None or (held > 0) == (side == "SELL") else 0
        if n > 0:
            if adapter.apply_unacked_close_fill(leg, n) is None:
                return False
            left -= n
    return True


def books_flat(adapter):
    """KILL read Webull at 0 twice with no order open: the gateway's books say 0 as well."""
    return _book_sold(adapter, None, 1e9)


def kill_open(kb):
    """The last KILL order when it still has no final answer, else None."""
    last = (kb or {}).get("last_order") or {}
    return last if last.get("client_order_id") and not last.get("final") else None


def keep_kill(kb):
    """What stays of KILL's record when the KILL file is taken away: an order without an answer. The
    waiting closes were dropped, so account and book are compared again: a share left rings."""
    if not is_copy():
        return {}
    _MEM["book_ok"], last = False, kill_open(kb)
    return {k: kb[k] for k in ("last_order", "waits", "asked") if k in kb} if last else {}


def _bar_age(ref_time, nowdt):
    """Seconds since the end of the 5-minute bar that began at `ref_time` (both New York wall time)."""
    at = datetime.fromisoformat(str(ref_time))
    return (nowdt.replace(tzinfo=None) - at.replace(tzinfo=None)).total_seconds() - BAR_S


def late_resend(state, queue, nowdt, log=print):
    """MANAGER, 31 December: an entry goes again only within LATE_S of the end of its bar, and only when it
    surely never reached Webull (refused there, or held back here). Otherwise it is dropped, one note.
    Closes are never touched."""
    if not is_copy():
        return
    for key in [k for k, it in queue.items() if (it or {}).get("intent") == "OPEN"]:
        it, lot = queue[key], (state.get("legs") or {}).get(queue[key].get("leg")) or {}
        try:
            late = _bar_age(lot.get("entry_ref_time"), nowdt) > LATE_S
        except (TypeError, ValueError):
            late = True
        if not late and not it.get("needs_verify"):
            continue
        queue.pop(key)
        why = ("Webull gave no clear answer to the first try" if it.get("needs_verify") else
               f"it could not be sent within {LATE_S:g} s after the end of the bar")
        if lot.get("trade_id") == it.get("trade_id") and not it.get("needs_verify"):
            lot["broker_closed"] = {"by": "never bought", "ok": True, "px": None, "id": None,
                                    "at": nowdt.strftime("%Y-%m-%d %H:%M:%S"),
                                    "note": "its entry never reached Webull, there is nothing to sell"}
        log(f"[live-copy] the waiting entry {key} is dropped: {why}")
        _tell(state, "entry", f"an {LEG} entry was not taken: {why}", "high", log)


def one_seller(state, queue, log=print):
    """True = the re-send queue sends nothing: once KILL has sent an order it is the only seller (the
    queued closes are dropped), and while its order has no final answer nobody else sends."""
    kb = state.get("_kill_broker") or {}
    if not is_copy() or not (kb.get("last_order") or {}).get("client_order_id"):
        return False
    if kb.get("last_try"):                   # the KILL file is there
        for key in [k for k, it in queue.items() if (it or {}).get("intent") != "OPEN"]:
            queue.pop(key)
            log(f"[live-copy] KILL sells alone now -- the waiting close {key} is dropped")
        return True
    return kill_open(kb) is not None


def _ask_kill(adapter, mode, kb):
    """Ask Webull about the last KILL order. None = it is final and booked, else why not yet."""
    from . import webull_orders as wo
    last = kb["last_order"]
    if last.get("refused") or last.get("sent") is False:
        last["final"] = "REFUSED"
        return None
    try:
        client = adapter._client(mode)
        resp = _bounded(lambda: wo._safe_response(client.order_v3.get_order_detail(
            adapter._account_id(mode, client), last["client_order_id"])), SLOW_TIMEOUT_S)
        f = wo.order_status_fields(resp, last["client_order_id"])
        got = str(f.get("status") or "").upper()
    except Exception as e:
        return f"the last kill order is unknown ({type(e).__name__})"
    if got != "FILLED" and got not in wo.DEAD_STATUSES:
        return f"the last kill order is {got or 'unknown'}"
    sold = _num(last.get("qty")) if got == "FILLED" else _num(f.get("filled_quantity"))
    if not _book_sold(adapter, last.get("side"), sold):
        return "the last kill order is final, the books are busy"
    last["final"] = got
    try:                                         # its row gets Webull's price, or says that nothing was sold
        from . import qqq_exec as qe
        px = _num(f.get("filled_price"))
        qe._update_broker_order_row(last["client_order_id"], dict(
            {"ok": bool(sold), "outcome": got}, **({"broker_fill_px": px} if sold and px else {})))
    except Exception as e:                       # never in KILL's way: a row without a price blocks entries
        print(f"[live-copy] the KILL sale's row was not updated: {type(e).__name__}: {e}")
    return None


def kill_wait(state, adapter, mode, kb, log=print):
    """KILL sale of the copy: None = a new order may go out now, else why not. The last kill order
    must have a final answer, and after it the position is read afresh before anything is sent."""
    from . import qqq_exec as qe
    sale_wanted()
    why = None
    if qe._send_inflight_future() is not None or adapter._unanswered_orders(adapter._state):
        why = "another order has no final answer yet"
        try:
            late_answers(adapter, 15.0, 10.0, log, lambda: time.time())       # the tick's own look stands still under KILL
        except Exception as e:
            log(f"[live-copy] no look at the open order: {type(e).__name__}: {e}")
    if why is None and kill_open(kb):
        why = _ask_kill(adapter, mode, kb)
        if why is None and kb["last_order"]["final"] != "REFUSED":
            kb["waits"] = 0
            return "the last kill order is final, the position is read again first"
    if why is None:
        kb["waits"] = 0
        return None
    kb["waits"] = int(kb.get("waits") or 0) + 1
    if kb["waits"] >= KILL_NOTE_AFTER:
        _tell(state, "kill_waits", "KILL waits, Webull has not answered an order; close QQQ in the "
                                   "Webull app", "urgent", log)
    return why


# -- the share in the real account while a trade runs --------------------------------------------------
def _read_account(adapter):
    """QQQ in the real account. A thread of its own: a slow answer never holds a sale (or KILL's read) back."""
    from . import qqq_exec as qe
    client = adapter._clients.get("LIVE")                # never a new sign-in: those are for the sales (S7)
    if client is None:
        raise RuntimeError("not signed in")
    got = adapter._read_positions(client.account_v2.get_account_position(adapter._account_id("LIVE", client)))
    return float(got.get(qe.BROKER_SYMBOL, 0.0) or 0.0)


def _ask_account(adapter):
    job = {}

    def run():
        try:
            job["qty"] = _read_account(adapter)
        except Exception as e:
            job["error"] = type(e).__name__
        job["done"] = True
    threading.Thread(target=run, name="live-copy-account", daemon=True).start()
    return job


def account_watch(state, adapter, log=print, clock=time.time):
    """REAL MONEY ONLY, every BOOK_EVERY_S from a real entry until the account is flat again.
      booked share, account 0 twice at least 30 s apart  = sold by hand: the books and the trade count as
          closed, so that no seller (exit, stop watch, flat_by, loss stop, re-send) sells it again;
      account on the other side                          = one sale too many: urgent note at once;
      anything else that does not fit twice              = urgent note.
    An answer counts only when no order was sent or open meanwhile. No answer changes nothing."""
    from . import qqq_exec as qe
    held = adapter._held_legs(adapter._state)
    n, w = held.get(LEG), state.get("_acct_watch")
    if n and (not isinstance(w, dict) or w.get("booked") != n):
        w = state["_acct_watch"] = {"booked": n}
    if not isinstance(w, dict) or TEST_LEG in held:
        _MEM["acct"] = None
        return
    sent_at = float(state.get("_last_broker_send_at") or 0)
    idle = (qe._send_inflight_future() is None and not adapter._unanswered_orders(adapter._state)
            and not kill_open(state.get("_kill_broker")))
    mark, job = [n, sent_at], _MEM.get("acct")
    if job and (job.get("done") or clock() - job["at"] > 2 * BOOK_EVERY_S):
        _MEM["acct"] = None
        if idle and job["mark"] == mark and job.get("qty") is not None:
            w.pop("unread", None)
            _account_says(state, adapter, w, n, job["qty"], log, clock)
        elif job.get("qty") is None:
            w.pop("zero_at", None)
            log(f"[live-copy] the real account could not be read ({job.get('error') or 'no answer'})")
            if clock() - w.setdefault("unread", clock()) >= UNREAD_S:
                _tell(state, "account_unread", "it cannot read the real account; stop and exit still sell",
                      "high", log)
    if (_MEM.get("acct") is None and idle and clock() - sent_at >= AFTER_SEND_S
            and abs(clock() - float(_MEM.get("acct_at") or 0)) >= BOOK_EVERY_S):
        _MEM["acct_at"] = clock()
        _MEM["acct"] = _ask_account(adapter)
        _MEM["acct"].update(at=clock(), mark=mark)


def _account_says(state, adapter, w, n, at, log, clock):
    from . import qqq_exec as qe
    if at == (n or 0):
        w.pop("wrong_at", None)
        if n:
            w.pop("zero_at", None)
        elif sure_zero(w, clock()) and w.get("hand") != qe._now_et().strftime("%Y-%m-%d"):
            state.pop("_acct_watch", None)               # flat, twice: the trade is over
        return
    _MEM["book_ok"] = False                              # no entry before account and book agree again
    if at == 0:
        w.pop("wrong_at", None)
        if sure_zero(w, clock()):
            _sold_by_hand(state, adapter, w, n, log)
        return
    w.pop("zero_at", None)
    what = f"{abs(at):g} QQQ"
    if at * w["booked"] < 0:
        do = f"buy {what} back" if at < 0 else f"sell {what}"
        return _tell(state, "one_too_many", f"the real account is {'short' if at < 0 else 'long'} {what} after "
                     f"one sale too many; {do} in the Webull app", "urgent", log)
    if not n:                                            # the zero before was wrong, or it was bought by hand
        return _tell(state, "no_stop", f"a real QQQ share may be open without a stop ({what} in the account, none "
                     f"in its book); look in the Webull app", "urgent", log)
    if clock() - w.setdefault("wrong_at", clock()) >= 30.0:
        _tell(state, "book_differs", f"the real account holds {at:g} QQQ, its own book says {n:g}; look at "
                                     f"QQQ in the Webull app", "urgent", log)


def _sold_by_hand(state, adapter, w, n, log):
    from . import qqq_exec as qe
    if not adapter.apply_unacked_close_fill(LEG, abs(n)):
        return                                           # the books are busy: the next answer does it
    lot = (state.get("legs") or {}).get(LEG)
    if isinstance(lot, dict):
        lot["broker_closed"] = {"by": "hand", "ok": True, "px": None, "id": None,
                                "at": qe._now_et().strftime("%Y-%m-%d %H:%M:%S"),
                                "note": "its share is gone at Webull (sold by hand)"}
    queue = state.get("_broker_resend") or {}
    for key in [k for k, it in queue.items() if (it or {}).get("leg") == LEG]:
        queue.pop(key)
        log(f"[live-copy] the waiting order {key} is dropped: the share is gone")
    w.pop("zero_at", None)
    w["hand"] = qe._now_et().strftime("%Y-%m-%d")         # watched for the rest of the day: that 0 could be wrong
    state["_reconcile_due"] = True
    log(f"[live-copy] the real account holds no QQQ, the book had {n:g}: closed by hand, nothing is sent")
    _tell(state, "by_hand", "its share is gone from the real account (closed by hand), so it sends nothing "
                            "more; tell Claude the price from the Webull app", "high", log)


def _is_entry(e):
    """An entry row of the signal program for our strategy: it is named by the ENGINE's key (ORB_R6)."""
    from . import qqq_exec as qe
    return e.get("event") == "ENTRY" and qe._exec_leg_for(e.get("leg"), e.get("trade_id")) == LEG


def late_entry(events, nowdt, log=print):
    """None, or why this pass's ORB entry is not taken: its bar ended more than LATE_S ago (Webull's price
    bars failed and the reserve source came in, 14 December 2026: 42 s), or the bar is not Webull's.
    An unreadable time counts as late. Never touches an exit."""
    if not is_copy():
        return None
    for e in events or []:
        if not _is_entry(e):
            continue
        try:
            late = _bar_age(e.get("ref_time"), nowdt)
        except (TypeError, ValueError):
            return "the time of its signal cannot be read"
        if late > LATE_S:
            return f"its signal came {late:.0f} s after the end of the bar"
        if str(e.get("bar_source") or "").lower() in ("yfinance", "yahoo"):
            return "its price bar is not from Webull"
    return None


def late_exit(leg, action, after_close_s):
    """The book closed the ORB trade on a signal more than LATE_S after its bar: told by watch_note a few
    seconds later, when it is known whether the share is gone. The sale itself never waits."""
    try:
        if leg == LEG and action == "EXIT" and float(after_close_s) > LATE_S:
            _MEM["late_exit"] = {"s": float(after_close_s), "at": time.time()}
    except (TypeError, ValueError):
        pass
    return False


def _late_exit_note(state, adapter, log):
    m = _MEM.get("late_exit")
    if not m or time.time() - m["at"] < LATE_TELL_S:
        return
    _MEM["late_exit"] = None
    held = (bool(adapter._held_legs(adapter._state) or adapter._unanswered_orders(adapter._state))
            if adapter.effective_mode()[0] == "LIVE" else LEG in (state.get("legs") or {}))
    why = "the signal came a whole bar late" if m["s"] >= BAR_S - LATE_S else "its price bar came late"
    _tell(state, "late_exit", f"the {LEG} exit went out {m['s']:.0f} s after the end of its bar ({why}); "
          + ("the share is STILL HELD, look at QQQ in the Webull app" if held else "the share is closed"),
          "urgent" if held else "high", log)


def entry_lost(state, events, why, log=print):
    """An entry signal arrived while block_entries said no: say so once a day. Never raises: the
    exits of the same pass are routed after it."""
    try:
        if (why and why != NOT_NAMED and not why.startswith(FIRST_BAR)
                and any(_is_entry(e) for e in events or [])):
            _tell(state, "entry", f"an {LEG} entry was not taken: {why}", "high", log)
    except Exception as e:
        log(f"[live-copy] lost entry not told: {type(e).__name__}: {e}")


def rehearsing(mode):
    return is_copy() and mode == "OFF" and not at_stake()


def rehearse_stops(state, hits, out_dir, nowdt, log=print, clock=time.time):
    """REHEARSAL: write down the stop closes that real money would send now."""
    from . import qqq_exec as qe
    for h in hits:
        lot = (state.get("legs") or {}).get(h["leg"])
        if h["leg"] != LEG or not lot or lot.get("trade_id") != h["trade_id"] or lot.get("rehearsed_stop"):
            continue
        lot["rehearsed_stop"] = round(float(h["px"]), 2)
        row = {"ts_et": nowdt.strftime("%Y-%m-%d %H:%M:%S"), "trade_id": h["trade_id"],
               "side": lot.get("side"), "kind": h["kind"], "level": round(h["level"], 4),
               "print_px": h["px"], "print_to_decision_s": round(clock() - h["at"], 3),
               "shares": lot.get("shares_remaining")}
        qe._append_csv(os.path.join(out_dir, "rehearsal_stops.csv"), STOP_COLS, row, 2000)
        log(f"[live-copy] REHEARSAL: the {h['kind']} {h['level']:.2f} was touched at {h['px']:.2f}, a "
            f"close would go out {row['print_to_decision_s']:.2f} s after the print; nothing sent")


def mute(title, mode):
    """True for a phone note the copy only logs: in a clean rehearsal all but this module's own (the
    paper program sends the same ones). `mode` = the order mode or a function giving it."""
    return (is_copy() and OWN_AREA not in str(title)
            and rehearsing(mode() if callable(mode) else mode))
