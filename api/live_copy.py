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
from datetime import datetime, timedelta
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
COUNT_OLD_S = 15.0                           # an entry needs the account counted at 0 QQQ this recently (one rule, 1)
COUNT_EVERY_S = 5.0                          # ... so it is counted this often around the end of every 5-minute bar
UNWATCHED_S = 60.0
AFTER_SEND_S, UNREAD_S = 10.0, 300.0         # the account is asked this long after an order; silent: a note
BAR_S, LATE_S, LATE_TELL_S = 300.0, 30.0, 10.0    # an order later than LATE_S after the end of its bar
LOGIN_EVERY_S = 600.0
SALE_LOGIN_S = 60.0
BLIND_S = 300                                # live.sell_blind_s: this many seconds without a price = sell; 0 = off
HALT_S, SILENT_S = 55.0, 60.0                # Webull's last trade this old = a halt; this long without an answer ends it
HALT_ANSWER_S = 30.0                         # Webull answered this lately, but its last trade does not move: a halt
BLIND_COLS = ["ts_et", "trade_id", "side", "seconds_without_price", "last_price", "own_request", "what"]
KILL_NOTE_AFTER = 2
STOP_COLS = ["ts_et", "trade_id", "side", "kind", "level", "print_px", "print_to_decision_s", "shares"]


def _clock():
    return time.time()                       # looked up at every call, so a test can set the time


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

    def __init__(self, home, clock=_clock):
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

    def __init__(self, symbols=None, log=print, clock=_clock, port=PRICE_PORT, slow=None):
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

    def __init__(self, stream, log=print, clock=_clock, make=_snapshot_client, watched=None):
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
        "sighted": None, "orphan": None, "answers": {}, "recheck": False}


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


def block_entries(state, cfg, nowdt, log=print, clock=_clock):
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
    if adapter.effective_mode()[0] == "LIVE":
        account_watch(state, adapter, log, clock)            # a count that has come in meanwhile
        if unclear(state, adapter):
            _MEM["recheck"] = True
            return "an order has no final answer from Webull yet"
        if _MEM["recheck"] and not state.get("legs"):    # it had none: account and book are compared again
            _MEM.update(recheck=False, book_ok=False)
    why = (book_check(state, adapter, log=log, clock=clock)
           or result_block(state, adapter, log=log, clock=clock))
    if why:
        return why
    if state.get("_no_more_entries") == nowdt.strftime("%Y-%m-%d"):
        return "an entry of today got no clear answer from Webull"
    if not _in_session(nowdt):
        _MEM["since"] = None
        return None
    s = qe._qqq_stream_instance()
    if s is not None and s.is_fresh():
        if _MEM["since"] is not None and clock() - _MEM["since"] > OLD_S:
            log(f"[live-copy] prices are back after {clock() - _MEM['since']:.0f} s")
        _MEM["since"] = None
        old = (adapter.effective_mode()[0] == "LIVE" and not (state.get("legs") or {}).get(LEG)
               and not count_fresh(state, clock))
        return first_bar_block(state, nowdt, log) or (
            f"the real account was not counted in the last {COUNT_OLD_S:g} s" if old else None)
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
        if said and r.get("signal_id") in said:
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
                 "webull": fill is not None, "none": False, "paid": fill is not None}
            out.append(t)
            said = str(r.get("sale_px") or "").strip()
            if said:
                t.update(px=_num(said), none=said.upper() == "NONE", closed=True, sure=True, paid=True)
            cur, last = (None if said else t), t
        elif r.get("intent") == "CLOSE":
            t = cur or (last if last and not last["sure"] and fill is not None else None)
            if t is None and last and last["sure"] and fill is not None:
                # a sale landed late, after the one that took its place: a trade of its own until it is bought back
                cur = last = {"id": r.get("signal_id"), "side": r.get("side"), "n": _num(r.get("shares")), "open": fill,
                              "px": None, "ts": str(r.get("ts_et") or ""), "opened": str(r.get("ts_et") or ""),
                              "closed": False, "sure": False, "webull": True, "none": False, "paid": True}
                out.append(last)
                said = str(r.get("sale_px") or "").strip()    # the owner bought it back himself and said the price
                if said:
                    last.update(px=_num(said), none=said.upper() == "NONE", closed=True, sure=True)
                    cur = None
                continue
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


def result_block(state, adapter, log=print, clock=_clock):
    """REAL MONEY ONLY. None, or why nothing is opened: a real trade is over and Webull has not said what it was
    bought or sold at (KILL without a price, sold by hand, a sale never confirmed). The signal's own price is no
    answer: the loss limits count what Webull filled (rule 4)."""
    from . import qqq_exec as qe
    if adapter.effective_mode()[0] != "LIVE":
        return None
    if qe._send_inflight_future() is not None or adapter._unanswered_orders(adapter._state):
        return None                              # still on its way, the entry has its own checks
    held = bool(adapter._held_legs(adapter._state))
    trades = real_trades(_rows(), ("LIVE",))
    unknown = [t for i, t in enumerate(trades) if (_result(t) is None or not (t["sure"] and t["paid"]))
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


def book_check(state, adapter, log=print, clock=_clock):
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
        if not at:
            state["_count"] = {"at": _MEM["book_at"], "qty": 0}
        state["_acct_base"] = 0                              # counted before every entry: nothing but ours is there
        state.pop("_sold_ahead", None)
        log(f"[live-copy] the real account, the gateway and the book agree: {at:g} QQQ")
        return None
    log(f"[live-copy] the real account holds {at:g} QQQ, the gateway booked {booked:g}, the open trades "
        f"{lots:g}, it believes {believed} -- no new entry")
    if bool(at) != bool(booked) and booked == lots and clock() - _last_send(state, adapter) < LOOK_LONG_S:
        return "the real account and the book differ, its position may only lag"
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
            f"it sells after {BLIND_S // 60} minutes without one" if _on(cfg) else
            "its stop acts only when the 5-minute bar closes"), "urgent", log)


# -- ONE RULE for every answer of Webull that is late, unclear or missing (MANAGER and S7, 31 December) --------
# 1. An order of ours without its final answer = UNCLEAR. No entry while one is (block_entries), one note at once.
# 2. Out of it only by Webull's own words: the order's record, asked every ANSWER_EVERY_S as long as it lasts
#    (late_answers). "Not found" counts only twice, and only when the account shows what is there without the order.
# 3. A CLEAN state sells at once and by the book, as ever. Only while an order is unclear, and for KILL's check
#    after its own sale, the ACCOUNT decides (closer): two equal looks, no order of ours working at Webull,
#    never more than it shows, never through zero.
# 4. The final answer is written in one place in the gateway (_mark_final); the row and its price follow
#    from it in settle_rows. While a price is missing nothing is opened (result_block).
ANSWER_EVERY_S = 10.0
LOOK_EVERY_S = 10.0                          # two looks at the account this far apart must agree
LOOK_BLIND_S = 30.0                          # ... and this far when the list of working orders cannot be read
LOOK_AFTER_S = 20.0                          # a look counts this long after our last order (Webull's position lags)
LOOK_OLD_S = 60.0
LOOK_LONG_S = 120.0                          # clean, and the account shows more than our book: it may only lag
SENDING_S = 60.0                             # a send that hangs this long counts as unclear, not as on its way
GONE_S, GONE_LONG_S = 30.0, 300.0            # "not found" at least this long; long: whatever the account shows
UNFILLED_NOTE_S = 60.0
CANCEL_AFTER_S, CANCEL_EVERY_S = 20.0, 30.0  # an order still working while nothing may be held: taken back first
LATE_DAY_S, LAST_S = 300.0, 15.0             # before the close: the note says so; from then on only a person sells


def _run_job(work):
    """`work()` in a thread of its own; its dict lands in the job."""
    job = {}

    def run():
        try:
            job.update(work() or {})
        except Exception as e:
            job.update(error=type(e).__name__, text=str(e))
        job["done"] = True
    threading.Thread(target=run, name="live-copy-ask", daemon=True).start()
    return job


def _live_kb(state):
    return [kb for kb in (state.get("_kill_broker"), state.get("_unclear_sale")) if isinstance(kb, dict)]


def unclear(state, adapter):
    """The orders without a final answer: ids, the closer's own order included. [] = clean."""
    ids = [c for c in adapter._unanswered_orders(adapter._state)]
    if state.get("_sold_ahead"):                             # more sold (+) or bought back (-) than was booked
        ids.append("sold ahead of the books")
    if (state.get("_share_gone") or {}).get("coid", 0) is None:
        ids.append("its share is not in the account")
    return ids + [k["client_order_id"] for k in map(kill_open, _live_kb(state)) if k]


def _last_send(state, adapter):
    """When our last order went out (also after a restart or with a lost book file)."""
    at = [float(state.get("_last_broker_send_at") or 0)]
    at += [float((p or {}).get("ts") or 0) for p in (adapter._state.get("order_parts") or {}).values()]
    at += [float((kb.get("last_order") or {}).get("at") or 0) for kb in _live_kb(state)]
    return max(at)


def _sending(clock):
    """True while a send is on the wire. One that hangs longer than SENDING_S is an unclear order instead."""
    from . import qqq_exec as qe
    m = _MEM["answers"]
    if qe._send_inflight_future() is None:
        m.pop("sending", None)
        return False
    return clock() - m.setdefault("sending", clock()) < SENDING_S


def _look(adapter):
    """One look: QQQ in the real account and our orders still working there (None = list not readable)."""
    from . import qqq_exec as qe
    if _MEM.get("sale"):
        adapter._client("LIVE")                          # a sale waits: it may sign in again (see sign_in)
    pos = _read_account(adapter)
    client = adapter._clients.get("LIVE")
    try:
        from . import webull_orders as wo
        items = wo._all_order_items(client.order_v3.get_order_open(
            adapter._account_id("LIVE", client), page_size=wo.OPEN_ORDERS_PAGE_SIZE, last_client_order_id=None))
        work = [i for i in items if str(wo._field(i, "symbol", "ticker", default=qe.BROKER_SYMBOL)).upper()
                == qe.BROKER_SYMBOL and wo._norm_status(wo._field(i, "status", "order_status"))
                not in wo.DEAD_STATUSES + ("FILLED",)]
        return {"qty": pos, "working": len(work)}
    except Exception:
        return {"qty": pos, "working": None}


def _not_ours(state):
    """QQQ in the account that is not from our trade (the owner's own): the count before the entry, and what the
    account showed on top of our share while every order was final (MANAGER, 31 December)."""
    return float(state.get("_acct_base") or 0)


def _ours_at_most(state, adapter):
    """So many shares can be ours: booked, or in the open trade. 0 = none is. An entry without a record counts once
    entry_share has booked it, never before."""
    lot = (state.get("legs") or {}).get(LEG)
    n = [abs(x) for x in adapter._held_legs(adapter._state).values()]
    if isinstance(lot, dict) and not lot.get("broker_closed") and not lost_entry(adapter):
        n.append(abs(float(lot.get("shares_remaining") or 0)))
    parts = adapter._state.get("order_parts") or {}          # a sale Webull accepted is out of the books and can still die
    n += [int(parts[c].get("booked") or 0) for c in adapter._unanswered_orders(adapter._state)
          if (parts.get(c) or {}).get("intent") == "CLOSE" and parts[c].get("leg") == LEG]
    return min(SHARES, int(max(n, default=0)))


def looks(state, adapter, clock, log=print, after=LOOK_AFTER_S, all_=False):
    """Keeps looking at the account. The shares two looks agree on, without the owner's own (all_: with them, for
    KILL), else None (see the rule above)."""
    m = _MEM["answers"]
    seen, job, now, sent = m.setdefault("looks", []), m.get("look"), clock(), _last_send(state, adapter)
    if job and job.get("done"):
        m["look"] = None
        if job.get("qty") is None:
            seen.clear()
            m.setdefault("unread", now)
            log(f"[live-copy] no look at the account: {job.get('error')}")
            login_check(adapter, {"reason": job.get("text")}, clock, log)
        else:
            m.pop("unread", None)
            seen.append((job["at"], job["qty"], job["working"]))
    elif job and now - job["at"] > 25:
        m["look"] = None
        seen.clear()
        m.setdefault("unread", now)
    if not m.get("look") and abs(now - m.get("look_at", 0.0)) >= LOOK_EVERY_S and now - sent >= after:
        m["look_at"] = now
        m["look"] = _run_job(lambda: _look(adapter))
        m["look"]["at"] = now
        if m["look"].get("done"):
            return looks(state, adapter, clock, log, after, all_)
    seen[:] = [x for x in seen if x[0] >= sent and now - x[0] <= LOOK_OLD_S]
    seen = [x for x in seen if x[0] >= sent + after]
    if not seen or seen[-1][2]:                              # an order still works: nothing on top of it
        return None
    last, run = seen[-1], []
    for x in reversed(seen):
        if x[1] != last[1] or x[2]:
            break
        run.append(x)
    m["list_ok"] = all(x[2] is not None for x in run)
    need = LOOK_BLIND_S if not m["list_ok"] else LOOK_EVERY_S
    return last[1] - (0 if all_ else _not_ours(state)) if last[0] - run[-1][0] >= need else None


def _may_still_trade(state, adapter, way, proof=True):
    """The order of ours that could still trade in direction `way` (+1 buys, -1 sells), else None (S7, R1).
      Webull's last word is a working status, or it accepted the order = it can, whatever the open list says;
      "not found" = it cannot, once Webull said so twice and the list of working orders was read without it;
      only time-outs = it cannot when the list of working orders was read without it (`proof`)."""
    m, parts = _MEM["answers"], adapter._state.get("order_parts") or {}
    todo = [(c, parts[c].get("side"), m.get("said", {}).get(c) or ("" if parts[c].get("pending") else "ACCEPTED"),
             m.get("gone", {}).get(c) or []) for c in adapter._unanswered_orders(adapter._state) if c in parts]
    todo += [(k["client_order_id"], k.get("side"), k.get("status") or ("ACCEPTED" if k.get("ok") else ""),
              k.get("gone") or []) for k in map(kill_open, _live_kb(state)) if k]
    for coid, side, said, gone in todo:
        if (1 if side == "BUY" else -1) != way:
            continue
        if said not in ("", "NOT_FOUND"):
            return coid
        if proof and not (m.get("list_ok") and (not said or len(gone) >= 2 and gone[-1] - gone[0] >= GONE_S)):
            return coid
    return None


def _order_look(adapter, coid, account_id):
    """One look at Webull's record of an order; its final answer goes into the books."""
    def work():
        client = adapter._clients.get("LIVE")            # never a new sign-in (as _read_account)
        ans = adapter._lookup_order(client, account_id or adapter._account_id("LIVE", client), coid,
                                    detail=True) if client is not None else None
        if ans and ans["status"] != "NOT_FOUND" and adapter._lock.acquire(timeout=5.0):
            try:
                return {"ans": ans, "change": adapter._settle_part_answer(coid, ans)}
            finally:
                adapter._lock.release()
        return {"ans": ans}
    return work


def _ask_order(adapter, coid, account_id):
    return _run_job(_order_look(adapter, coid, account_id))


def wait_for_entry(state, leg, intent, log=print):
    """True = this sale is not sent now: Webull has not said how the entry ended, so a sale could reach the market
    before the buy and turn the position round. Webull is asked once at once; else the closer sells the share as
    soon as the account shows it."""
    if not is_copy() or intent != "CLOSE" or leg != LEG:
        return False
    from . import qqq_exec as qe
    adapter = qe._get_broker_adapter(log=log)
    if adapter.effective_mode()[0] != "LIVE":
        return False
    if _day_over(state, datetime.fromtimestamp(_clock(), NY)):
        log("[live-copy] no sale: the owner was told to close the share himself")
        return True
    parts = adapter._state.get("order_parts") or {}
    if state.get("_share_gone") or kill_open(state.get("_unclear_sale")):
        log("[live-copy] the sale waits: the account does not show the share, or the last sale has no answer yet")
        sale_wanted()
        return True
    for c in [c for c in adapter._unanswered_orders(adapter._state)
              if (parts.get(c) or {}).get("intent") == "OPEN" and not parts[c].get("ours")]:
        try:
            _bounded(_order_look(adapter, c, parts[c].get("account_id")), 2.0)
        except Exception as e:
            log(f"[live-copy] {c} could not be asked for: {type(e).__name__}")
        if c in adapter._unanswered_orders(adapter._state):
            log(f"[live-copy] the entry {c} is not final: the sale waits until the account shows the share")
            sale_wanted()
            return True
    return False


def _to_close(t):
    """Seconds from `t` (epoch) to today's close; negative after it."""
    from . import market_calendar
    at = datetime.fromtimestamp(t, NY)
    hh, mm = map(int, market_calendar.session_close_et(at).split(":"))
    return (at.replace(hour=hh, minute=mm, second=0, microsecond=0) - at).total_seconds()


def _take_back(state, adapter, coid, sent_at, status, account_id, log, clock):
    """Webull says our order still WORKS and nothing may be held: it is cancelled first (MANAGER, 31 December). The
    order's record then says cancelled or filled, and the closer sells what the account shows. Not in the last
    seconds of the day: a market order on its way is worth more than one taken back."""
    from .webull_orders import LIVE_STATUSES
    m, now = _MEM["answers"].setdefault("cancel", {}), clock()
    job = m.get(coid) or {}
    if job.get("done") and job.get("error") and not job.get("told"):
        job["told"] = True
        log(f"[live-copy] {coid} was not taken back: {job.get('text')}")
        if not job.get("clear"):
            _tell(state, f"cancel:{coid}", "Webull still works on an order and gave no clear answer to taking it "
                                           "back; look in the Webull app whether QQQ is open", "urgent", log)
    before = sum(1 for c, j in m.items() if c != coid and now - float(j.get("at") or 0) < 900)
    if (status not in LIVE_STATUSES or now - float(sent_at or 0) < CANCEL_AFTER_S * 3 ** min(before, 3)
            or now - float(job.get("at") or 0) < CANCEL_EVERY_S or _to_close(now) < LOOK_BLIND_S + LAST_S
            or not _in_session(datetime.fromtimestamp(now, NY))):
        return

    def work():
        from .webull_orders import _definite_refusal
        client = adapter._clients.get("LIVE")
        try:
            client.order_v3.cancel_order(account_id or adapter._account_id("LIVE", client), coid)
        except Exception as e:
            return {"error": type(e).__name__, "text": str(e), "clear": _definite_refusal(e)}
    log(f"[live-copy] {coid} still works at Webull ({status}): it is taken back before anything is sold")
    m[coid] = _run_job(work)
    m[coid]["at"] = now


DEAD_WATCH_S = 900.0                         # an order that "never landed" is asked for this long: it may only be late
ROWS_BACK_S = 4 * 86400.0


def _parts_from_rows(state, adapter, log, clock):
    """The gateway's order file is lost (no order in it at all) but broker_orders.csv has real orders of the last
    days: each becomes an order without an answer again, so the books come back from Webull's own records only."""
    if _MEM["answers"].get("rows_read") or adapter._state.get("order_parts"):
        return
    own = [(kill_open(state.get(k)) or {}).get("client_order_id") for k in ("_kill_broker", "_unclear_sale")]
    from .webull_orders import _sanitize_client_order_id as clean
    found = {}
    for r in _rows():
        coid = r.get("client_order_id") or clean(r.get("signal_id") or "")
        n = int(_num(r.get("shares")) or 0)
        if (r.get("mode") != "LIVE" or r.get("leg") not in (LEG, "KILL") or not coid or coid in own or n <= 0
                or not (str(r.get("ok")) == "True" or str(r.get("sent")) == "True")):
            continue
        at = datetime.strptime(r["ts_et"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=NY).timestamp()
        if clock() - at <= ROWS_BACK_S:
            found[coid] = {"leg": LEG, "symbol": "QQQ", "side": "BUY" if r.get("side") == "BUY" else "SELL",
                           "qty": n, "intent": r.get("intent"), "account_id": None, "ts": at, "booked": 0,
                           "pending": True, "order_type": "MARKET", "session": "CORE"}
    if found:
        if not adapter._lock.acquire(timeout=1.0):
            return
        try:
            adapter._state.setdefault("order_parts", {}).update(found)
            adapter._save_state()
        finally:
            adapter._lock.release()
        state["_settled_rows"] = [c for c in state.get("_settled_rows") or [] if c not in found]
        log(f"[live-copy] the order file is lost: Webull is asked about {len(found)} orders of the last days")
        _tell(state, "file_lost", "its order file was lost; it reads its orders from Webull again and opens "
                                  "nothing until then", "urgent", log)
    _MEM["answers"]["rows_read"] = True


def late_answers(state, adapter, log=print, clock=_clock):
    """REAL MONEY ONLY. Asks Webull about every order without a final answer, one at a time, the longest not
    asked first, until it says how it ended; also under KILL, after a restart and without the re-send queue."""
    m = _MEM["answers"]
    _parts_from_rows(state, adapter, log, clock)
    gone, asked, job = m.setdefault("gone", {}), m.setdefault("asked", {}), m.get("job")
    if job and job.get("done"):
        m["job"] = None
        if (job.get("ans") or {}).get("status") == "NOT_FOUND":
            gone.setdefault(job["coid"], []).append(job["at"])
            m.setdefault("said", {})[job["coid"]] = "NOT_FOUND"
        elif job.get("ans"):
            gone.pop(job["coid"], None)
            m.setdefault("said", {})[job["coid"]] = job["ans"]["status"]
            part = (adapter._state.get("order_parts") or {}).get(job["coid"]) or {}
            if (not part.get("final_status") and (_flat_wanted(state) or (state.get("_kill_broker") or {}).get("last_try"))
                    and (state.get("real_test") or {}).get("phase") not in ("opening", "held", "closing")):
                _take_back(state, adapter, job["coid"], part.get("ts"), job["ans"]["status"], part.get("account_id"),
                           log, clock)
            if part.get("ours") and int(job.get("change") or 0) < 0:
                _never_ours(state, adapter, part, log)
            if job["coid"] in (state.get("_settled_rows") or []) and job.get("change"):
                state["_settled_rows"].remove(job["coid"])
                log(f"[live-copy] {job['coid']} landed after all: it is booked now")
    elif job and clock() - job["at"] < 60:
        return
    parts = adapter._state.get("order_parts") or {}
    open_ = [c for c in adapter._unanswered_orders(adapter._state) if c in parts]
    for c in open_:
        _never_landed(state, adapter, c, gone.get(c) or [], log, clock)
    dead = [] if open_ else [c for c, p in parts.items() if p.get("final_status") == "NOT_PLACED"
                             and clock() - float(p.get("ts") or 0) < DEAD_WATCH_S]
    due = sorted((c for c in open_ + dead if clock() - max(float(parts[c].get("ts") or 0), asked.get(c, 0.0))
                  >= ANSWER_EVERY_S), key=lambda c: asked.get(c, 0.0))
    if due and not _sending(clock):
        asked[due[0]] = clock()
        if due[0] in open_:
            log(f"[live-copy] {due[0]} has no final answer yet: Webull is asked again")
        m["job"] = _ask_order(adapter, due[0], parts[due[0]].get("account_id"))
        m["job"].update(at=clock(), coid=due[0])
        if m["job"].get("done"):
            late_answers(state, adapter, log, clock)


def _sale_landed(state, adapter, coid, part, n, log):
    """The 1-share test's own sale (api/real_test.py), not found, but gone from the account twice: sold."""
    if not adapter._lock.acquire(timeout=1.0):
        return
    try:
        adapter._mark_final(coid, "FILLED")
        adapter._book_part(coid, n, pending=False)
        adapter._save_state()
    finally:
        adapter._lock.release()
    _MEM["recheck"] = True
    log(f"[live-copy] {coid} counts as sold: Webull does not find it, but the account no longer shows its share")


def _never_landed(state, adapter, coid, times, log, clock):
    """Webull does not know a SALE, twice, its open list was read without it and the account still shows the share,
    twice: it never landed and goes out again. An ENTRY is never declared dead this way (one rule, 3)."""
    if len(times) < 2 or times[-1] - times[0] < GONE_S:
        return
    part = (adapter._state.get("order_parts") or {}).get(coid) or {}
    test, at = part.get("leg") != LEG, looks(state, adapter, clock)
    if at is None or (part.get("intent") == "OPEN" and not test):
        return
    way, n = 1 if part.get("side") == "BUY" else -1, int(part.get("qty") or 0)
    without = sum(adapter._held_legs(adapter._state).values()) - int(part.get("booked") or 0) * way
    if test and part.get("intent") == "OPEN" and at * way > 0:
        if at == without + n * way and adapter._lock.acquire(timeout=1.0):
            try:
                adapter._mark_final(coid, "FILLED")
                adapter._book_part(coid, n, pending=False)
            finally:
                adapter._lock.release()
            _MEM["recheck"] = True
            log(f"[live-copy] {coid} landed: Webull does not find it, but the account showed its share")
        return
    if part.get("intent") == "CLOSE" and without and at == without + n * way:
        if test:
            _sale_landed(state, adapter, coid, part, n, log)
        elif _share_gone(state, adapter, coid, log, clock) and not _not_ours(state):      # else gone_watch rings
            _tell(state, f"sold_unknown:{coid}", "its share is gone from the account, but Webull does not find the sale. "
                  "It opens nothing and keeps looking until the close; if the share shows again, it is sold again", "high",
                  log)
        return
    if not test and (not _MEM["answers"].get("list_ok") or (without and (at * without < 0 or abs(at) < abs(without)))):
        return
    if at != without and times[-1] - times[0] < GONE_LONG_S and (test or not without):
        return
    if not adapter._lock.acquire(timeout=1.0):
        return
    try:
        adapter._mark_final(coid, "NOT_PLACED")
        adapter._book_part(coid, 0, pending=False)
    finally:
        adapter._lock.release()
    _MEM["recheck"] = True
    log(f"[live-copy] {coid} never reached Webull (not found {len(times)} times, the account shows {at:g})")
    for it in (state.get("_broker_resend") or {}).values():
        if it.get("needs_verify") and coid in [it.get("last_signal_id")] + list(it.get("unresolved_part_ids") or []):
            it.update(needs_verify=False, unresolved_part_ids=None, unresolved_part_qty=None, verify_holds=0,
                      last_at=0)


# -- WHOSE SHARE IS IT (MANAGER and S7, 31 December) ------------------------------------------------------------
# Only an order's own record says bought, sold or never happened. The account alone says "unclear": no new entry, a
# note, and it keeps looking until the close.
#   1. before an entry the account is counted, at most COUNT_OLD_S old; count and time are on disk before it goes out;
#   2. a share that is gone without a record of its sale: nothing is sent while it is gone. It shows again = its stop
#      and exit work on. Gone for good only by the record, or by an empty account after the close (day_end);
#   3. an entry without a record is ours when the account changed by exactly our size in our direction within OURS_S:
#      its stop sells it, once. Anything else on top of the count: no sale, a note every minute.
OURS_S = 900.0


def count_fresh(state, clock=_clock):
    c = state.get("_count") or {}
    return c.get("qty") == 0 and 0 <= clock() - float(c.get("at") or 0) <= COUNT_OLD_S


def before_entry(state, leg, intent, log=print, clock=_clock):
    """The count before the entry, its time and the time of the sending: on disk before the order goes out, in both
    files. Also one line in entry_counts.csv. Never raises, never holds the order up."""
    if not is_copy() or intent != "OPEN" or leg != LEG:
        return
    from . import qqq_exec as qe
    try:
        adapter = qe._get_broker_adapter(log=log)
        if adapter.effective_mode()[0] != "LIVE":
            return
        c, now = state.get("_count") or {}, clock()
        e = {"count": c.get("qty"), "count_at": float(c.get("at") or 0), "at": now}
        state["_entry"] = adapter._state["entry_count"] = e          # the gateway saves its file before every send
        qe.save_state(state, log=log)
        t = _MEM.get("look_stats") or {}
        qe._append_csv(os.path.join(qe.OUT_DIR, "entry_counts.csv"), COUNT_COLS, {
            "ts_et": datetime.fromtimestamp(now, NY).strftime("%Y-%m-%d %H:%M:%S"), "count": c.get("qty"),
            "count_age_s": round(now - e["count_at"], 1), "looks": t.get("n", 0), "failed": t.get("failed", 0),
            "over_5_s": t.get("slow", 0)}, 2000)
    except Exception as e:
        log(f"[live-copy] the count before the entry was not written: {type(e).__name__}: {e}")


COUNT_COLS = ["ts_et", "count", "count_age_s", "looks", "failed", "over_5_s"]


def lost_entry(adapter):
    """The entry that was sent and has no record and no share of ours booked for it: (id, part), or None."""
    parts = adapter._state.get("order_parts") or {}
    return next(((c, parts[c]) for c in adapter._unanswered_orders(adapter._state) if (parts.get(c) or {}).get("leg") == LEG
                 and parts[c].get("intent") == "OPEN" and parts[c].get("pending")), None)


def entry_share(state, adapter, nowdt, log=print, clock=_clock, kill=False):
    """One rule, 3: the account is looked at all the time while an entry has no record."""
    got = lost_entry(adapter)
    if not got or _sending(clock):
        return
    coid, part = got
    sent = float(part.get("ts") or 0)
    state["_no_more_entries"] = datetime.fromtimestamp(sent, NY).strftime("%Y-%m-%d")
    at, way, n = looks(state, adapter, clock, log), 1 if part.get("side") == "BUY" else -1, int(part.get("qty") or 0)
    if not at:
        return
    e = next((x for x in (state.get("_entry"), adapter._state.get("entry_count"))
              if isinstance(x, dict) and abs(sent - float(x.get("at") or 0)) <= SENDING_S), {})
    counted = e.get("count") == 0 and e["at"] - e["count_at"] <= COUNT_OLD_S
    if at == way * n and counted and clock() - sent <= OURS_S:
        if not adapter._lock.acquire(timeout=1.0):
            return
        try:
            part["ours"] = True
            adapter._book_part(coid, n, pending=False)
        finally:
            adapter._lock.release()
        log(f"[live-copy] {coid} has no record, but the account shows exactly its share: it is treated as ours")
        _tell(state, f"ours:{coid}", f"Webull has no record of the {LEG} entry, but the account shows its share. It treats "
              "the share as its own: stop and exit work, do not sell it by hand", "urgent", log)
        return
    if _by_hand(state, nowdt, at + _not_ours(state), kill, log):
        log(f"[live-copy] {coid} has no record and the account shows {at:g} QQQ on top of the count: nothing is sent")
        part["hand"] = True                                  # he closes it: day_end asks for the price


def _by_hand(state, nowdt, n, kill, log):
    """Nobody can tell whose the QQQ in the account are: an urgent note every minute. True = it rang."""
    minute = f"{nowdt:%H:%M}"
    if kill or not _in_session(nowdt) or _MEM["answers"].get("hand") == minute:
        return False
    _MEM["answers"]["hand"] = minute
    lot = (state.get("legs") or {}).get(LEG) or {}
    stop = _num((lot.get("levels") or {}).get("stop_px"))
    _tell(state, f"hand:{minute}", f"it cannot tell whose QQQ this is, so it sells nothing and there is NO STOP: close "
          f"QQQ by hand in the Webull app. The account shows {n:g} QQQ"
          + (f", the stop price is {stop:.2f}" if stop else ""), "urgent", log)
    return True


def _never_ours(state, adapter, part, log):
    """Webull's record says at last that the entry never happened: the share in the account is somebody else's."""
    from . import qqq_exec as qe
    held, way = adapter._held_legs(adapter._state).get(LEG) or 0, 1 if part.get("side") == "BUY" else -1
    if held * way < 0:                                       # we have sold it already: nothing is bought back
        adapter.apply_unacked_close_fill(LEG, abs(held))
    lot = (state.get("legs") or {}).get(LEG)
    if isinstance(lot, dict):
        lot["broker_closed"] = {"by": "never bought", "ok": True, "px": None, "id": None,
                                "at": qe._now_et().strftime("%Y-%m-%d %H:%M:%S"),
                                "note": "Webull: its entry never happened, there is nothing to sell"}
    _tell(state, "not_ours", f"Webull says now that the {LEG} entry never happened. The QQQ in the account is not from its "
                             "trade: it sends nothing more, look in the Webull app", "urgent", log)


def _share_gone(state, adapter, coid, log, clock):
    """The account does not show our share and no record says sold: nothing is sent while that is so. `coid` = our sale
    without a record, None = no order of ours. True = new."""
    if state.get("_share_gone"):
        return False
    held = sum(adapter._held_legs(adapter._state).values())
    state["_share_gone"] = {"coid": coid, "at": clock(), "n": held}
    _MEM["recheck"] = True
    log(f"[live-copy] the account does not show the share ({coid or 'no order of ours'}): nothing is sent while it is gone")
    if coid is None:
        _tell(state, "by_hand", "its share is gone from the real account (closed by hand?), so it sends nothing while it is "
              "gone and opens nothing new; if it shows again, its stop works on. Closed by hand: tell Claude the price from "
              "the Webull app", "high", log)
    return True


def gone_watch(state, adapter, nowdt, log=print, clock=_clock, kill=False):
    """One rule, 2, and the end of the day for everything that is still unclear. Gone only because the owner's own
    QQQ are taken off, while the account still shows some = it may be ours (S7, F3): no sale, the hand note."""
    g, ids = state.get("_share_gone"), unclear(state, adapter)
    parts = adapter._state.get("order_parts") or {}
    if not g and ids and all((parts.get(c) or {}).get("ours") for c in ids) and adapter._held_legs(adapter._state).get(LEG):
        if looks(state, adapter, clock, log) == 0:           # account_watch rests while an order has no record
            _share_gone(state, adapter, None, log, clock)
        return
    if g:
        over = (g["coid"] not in ids if g["coid"] else not adapter._held_legs(adapter._state))
        at = None if over else looks(state, adapter, clock, log)
        if over or (at and at * g["n"] > 0):
            state.pop("_share_gone")
            _MEM["recheck"] = True
            if not over:
                _tell(state, "back_again", "Webull shows its share again, the 0 before was wrong. Its stop and its exit work "
                                           "again, do not sell it by hand", "high", log)
                log(f"[live-copy] the real account shows {at:g} QQQ again: the share is guarded again")
        elif at is not None and at + _not_ours(state):
            _by_hand(state, nowdt, at + _not_ours(state), kill, log)
    done = state.get("_day_ended")
    if ids:
        day_end(state, adapter, nowdt, ids, log, clock)
    elif done and not adapter._held_legs(adapter._state):    # one more look after it, and the next morning's first ones
        at, morning = looks(state, adapter, clock, log), _in_session(nowdt) and nowdt.strftime("%Y-%m-%d") != done["day"]
        if at:
            _still_there(state, at, done["ids"], nowdt, log)
        if at is not None and morning:
            state.pop("_day_ended")


def _still_there(state, at, ids, nowdt, log):
    _tell(state, f"day_end:{nowdt:%H}", f"the trade is over, but the account shows {at:g} QQQ that should not be there "
          f"(order {', '.join(c for c in ids if ' ' not in c) or 'none'}). Look in the Webull app and close QQQ there",
          "urgent", log)


def _close_of(t):
    return t + _to_close(t)


def day_end(state, adapter, nowdt, ids, log=print, clock=_clock):
    """An order without a record (and a share gone without one) is over when the account is as before the entry in
    two looks, the last of them after the close of its day; the next morning's first looks do it if nobody looked
    then. Not as before = an urgent note with the order's number."""
    parts, now = adapter._state.get("order_parts") or {}, clock()
    g = state.get("_share_gone") or {}
    since = [float(parts[c].get("ts") or 0) for c in ids if c in parts]
    since += [float(k.get("at") or 0) for k in map(kill_open, _live_kb(state)) if k] + ([g["at"]] if g else [])
    if not since or now < _close_of(max(since)) - LATE_DAY_S:
        return
    at, seen, shut = looks(state, adapter, clock, log), _MEM["answers"].get("looks") or [], _close_of(max(since))
    if at is None or not seen or seen[-1][0] < shut:
        return
    if at and at + _not_ours(state) == 0:                    # the account is empty: the owner's own are gone as well
        state["_acct_base"] = at = 0
    if at:
        if not _in_session(nowdt):
            _still_there(state, at, ids, nowdt, log)
        return
    if any(int((parts.get(c) or {}).get("qty") or 0) and parts[c].get("leg") != LEG for c in ids if c in parts):
        return                                               # the 1-share test ends its own orders
    if not adapter._lock.acquire(timeout=1.0):
        return
    try:
        for c in sorted((c for c in ids if c in parts), key=lambda c: parts[c].get("intent") == "CLOSE"):
            p = parts[c]
            held, way = adapter._held_legs(adapter._state).get(LEG) or 0, 1 if p.get("side") == "BUY" else -1
            n = int(p.get("booked") or 0)
            if p.get("intent") == "CLOSE" and held * way < 0:
                n = int(p.get("qty") or 0)
            adapter._mark_final(c, "FILLED" if n else "NOT_PLACED")
            adapter._book_part(c, n, pending=False)
        adapter._save_state()
    finally:
        adapter._lock.release()
    from . import qqq_exec as qe
    for k in [k for k in map(kill_open, _live_kb(state)) if k]:
        sold = bool(adapter._held_legs(adapter._state).get(LEG))
        if not _book_sold(adapter, None, 1e9):
            return
        k["final"] = "FILLED" if sold else "NOT_PLACED"
        qe._update_broker_order_row(k["client_order_id"], {"ok": sold, "outcome": k["final"]})
        if sold:
            state.setdefault("_price_due", []).append(k["client_order_id"])
    for it in [k for k, v in (state.get("_broker_resend") or {}).items() if (v or {}).get("leg") == LEG]:
        state["_broker_resend"].pop(it)
    if adapter._held_legs(adapter._state).get(LEG) and not _book_sold(adapter, None, 1e9):
        return
    lot = (state.get("legs") or {}).get(LEG)
    if isinstance(lot, dict) and not lot.get("broker_closed"):
        lot["broker_closed"] = {"by": "account", "ok": True, "px": None, "id": None,
                                "at": nowdt.strftime("%Y-%m-%d %H:%M:%S"), "note": "the account was empty after the close"}
    state["_day_ended"] = {"ids": list(ids), "day": nowdt.strftime("%Y-%m-%d")}
    for key in ("_share_gone", "_sold_ahead", "_acct_watch"):
        state.pop(key, None)
    _MEM["recheck"] = True
    log(f"[live-copy] the account is empty after the close: {', '.join(ids)} is over")


SHORT_LATE = "if the app refuses it after the close, do it at the next open at 9:30 New York"


def _last_open(adapter):
    """The gateway's record of the last entry, or None."""
    return max((p for p in (adapter._state.get("order_parts") or {}).values() if p.get("intent") == "OPEN"),
               key=lambda p: float(p.get("ts") or 0), default=None)


def _wrong_side(state, adapter, at, raw, log, clock):
    """True when the account is on the other side of our last trade: two sales filled, or somebody sold by hand.
    No order of any kind goes out then, the owner is told what to do (MANAGER, 31 December). `at` = without the owner's
    own QQQ, `raw` = what the account really shows: he may have sold his own since, so only `raw` says what to do (F4)."""
    last = _last_open(adapter)
    if not at or not last or (at > 0) == (last.get("side") == "BUY"):
        return False
    _MEM["recheck"] = True
    if not raw:
        _tell(state, "all_gone", "the account holds no QQQ any more, its share is gone as well. Nothing to do by hand, do "
              "not buy or sell. It sends nothing and opens nothing until this is cleared up after the close", "high", log)
        return True
    if (raw > 0) == (last.get("side") == "BUY"):
        _by_hand(state, datetime.fromtimestamp(clock(), NY), raw, False, log)
        return True
    n = f"{abs(raw):g}"
    what = (f"the account is short {n} QQQ, buy back {n} share in the Webull app; {SHORT_LATE}" if raw < 0 else
            f"the account holds {n} QQQ too many, sell {n} share in the Webull app")
    _tell(state, "wrong_side", f"{what}. The program sends nothing and opens nothing until the account is at 0",
          "urgent", log)
    return True


AGAIN_S, AGAIN_AFTER_S = 90.0, 3.0           # so long the account is looked at after a second exit, and from when on


def second_exit_watch(state, adapter, log=print, clock=_clock):
    """After a second exit (the first one never reached Webull) the account is looked at every 10 s from at once to 90 s
    after it, and again whenever a first one turns up later: both may have filled."""
    lost = [p for p in (adapter._state.get("order_parts") or {}).values() if p.get("intent") == "CLOSE"
            and p.get("final_status") == "NOT_PLACED" and clock() - float(p.get("ts") or 0) < DEAD_WATCH_S]
    sent = _last_send(state, adapter)
    if not lost or sent <= max(float(p.get("ts") or 0) for p in lost) or clock() - sent > AGAIN_S:
        return
    at = looks(state, adapter, clock, log, after=AGAIN_AFTER_S)
    if at is not None:
        _wrong_side(state, adapter, at, at + _not_ours(state), log, clock)


def _flat_wanted(state):
    """True when nothing may be held: no trade is open, or its sale was already decided."""
    lot = (state.get("legs") or {}).get(LEG)
    return not lot or bool(lot.get("broker_closed") or lot.get("stop_watch_waited") is not None
                           or lot.get("sale_due"))


def closer(state, adapter, nowdt, log=print, clock=_clock, kill=None):
    """REAL MONEY ONLY. The one seller while an order is unclear (rule 3), and KILL's own (kill = its record).
    Returns a short word, or None = nothing to do."""
    from . import qqq_exec as qe
    if kill is None and (state.get("real_test") or {}).get("phase") in ("opening", "held", "closing"):
        return None                                          # api/real_test.py sells its own share
    kb = kill if kill is not None else state.setdefault("_unclear_sale", {})
    old = state.get("_kill_broker") or {}
    if kill is None and kill_open(old) and not old.get("last_try"):
        kb = old                                             # KILL was taken away with its order open: still asked for
    if kill is None and not kill_open(kb) and (not unclear(state, adapter) or not _flat_wanted(state)):
        state.pop("_unclear_sale", None)
        return None
    if _sending(clock):
        return "order open"
    if kill_open(kb):
        why = _ask_kill(adapter, "LIVE", kb, state)
        if why:
            _take_back(state, adapter, kb["last_order"]["client_order_id"], kb["last_order"].get("at"),
                       kb["last_order"].get("status"), None, log, clock)
            log(f"[live-copy] {why}")
            kb["waits"] = int(kb.get("waits") or 0) + 1
            if kb["waits"] >= KILL_NOTE_AFTER and looks(state, adapter, clock, log) is None:
                _tell(state, "kill_waits", "Webull has not answered its last sale; look in the Webull app whether "
                                           "QQQ is still open", "urgent", log)
        if why is None or not _gone_order(state, adapter, kb, clock):
            _last_seconds(state, adapter, nowdt, kb, log, clock)
            return "order open"
        if 0 < _to_close(clock()) <= LAST_S:                 # it never landed, and there is no time for another one
            _last_seconds(state, adapter, nowdt, kb, log, clock, lost=True)
    if _last_seconds(state, adapter, nowdt, kb, log, clock):
        return "closed"
    sale_wanted()
    held = sum(adapter._held_legs(adapter._state).values())
    if (kill is not None and held and not kb.get("at_once") and not unclear(state, adapter)
            and not (state.get("legs") or {}).get(LEG) and not state.get("_broker_resend")):
        kb["at_once"], at = True, held                       # clean, no trade open, a share in the books: no look first
    else:
        at = looks(state, adapter, clock, log, all_=kill is not None)
    if at is None:
        since = _MEM["answers"].get("unread")
        if since is not None and clock() - since >= LOOK_BLIND_S:
            _tell(state, "kill_waits", "it cannot read the real account, so it does not know what to sell; close "
                                       "QQQ in the Webull app", "urgent", log)
        return "looking"
    if not at:
        _MEM["sale"] = False
        if state.get("_sold_ahead") and unclear(state, adapter) == ["sold ahead of the books"]:
            state.pop("_sold_ahead")                         # every order is final and nothing is left
            _MEM["recheck"] = True
        return "flat"
    if not _in_session(nowdt):
        return "closed"
    if kill is None and lost_entry(adapter):
        return "hand"                                        # entry_share rings: that count is not our entry's
    if not unclear(state, adapter) and at != sum(adapter._held_legs(adapter._state).values()) \
            and clock() - _last_send(state, adapter) < LOOK_LONG_S:
        return "looking"                                     # every order is final: the book is right, Webull lags
    mine = SHARES if kill is not None else _ours_at_most(state, adapter)
    raw = at if kill is not None else at + _not_ours(state)  # KILL looks at all there is
    if not mine and state.get("_sold_ahead") and _wrong_side(state, adapter, at, raw, log, clock):
        return "wrong side"                                  # both sales filled: that share is ours to report
    if not mine:                                             # ours is sold: what is left was bought by hand
        state["_acct_base"] = _not_ours(state) + at
        log(f"[live-copy] {at:g} QQQ in the account are not from its trade: it does not sell them")
        _tell(state, "not_ours", f"the real account holds {abs(at):g} QQQ that are not from its trade. It does not sell "
                                 "them and opens nothing while they are there", "high", log)
        return "flat"
    if _wrong_side(state, adapter, at, raw, log, clock):
        return "wrong side"                                  # no order of any kind, KILL included (MANAGER)
    side, n = ("SELL" if at > 0 else "BUY"), int(round(abs(at)))
    if kill is None:
        n = min(n, mine)                                     # only KILL sells everything there is
    first = _may_still_trade(state, adapter, -1 if at > 0 else 1) if unclear(state, adapter) else None
    if first:
        since = _MEM["answers"].setdefault("blocked", {}).setdefault(first, clock())
        log(f"[live-copy] {first} may still trade: nothing is sent on top of it")
        if clock() - since >= LOOK_EVERY_S:                  # the second look that does not settle it
            _tell(state, "kill_waits", "Webull does not say whether the last sale is over, so nothing is sent on top of "
                                       "it; look in the Webull app and close QQQ there if it is still open", "urgent",
                  log)
        return "order open"
    kb.pop("confirmed", None)
    kb["last_order"] = {"client_order_id": f"qxKILL{nowdt:%Y%m%d%H%M%S}", "side": side, "qty": n, "at": clock(),
                        "all": kill is not None, "had": at}
    qe.save_state(state, log=log)                            # on disk first: a restart must ask for it
    rec = qe._send_kill_market_order(adapter, "LIVE", side, n, nowdt, log=log)
    kb["sent"] = int(kb.get("sent") or 0) + (1 if rec.get("sent") else 0)
    kb["last_order"].update({k: rec.get(k) for k in ("ok", "reason")}, refused=bool(rec.get("refused")),
                            sent=bool(rec.get("sent")))
    login_check(adapter, rec, log=log)
    state["_last_broker_send_at"] = clock()
    lot = (state.get("legs") or {}).get(LEG)
    if lot and rec.get("ok"):
        lot["broker_closed"] = {"by": "account", "ok": True, "px": None, "id": rec["client_order_id"],
                                "at": nowdt.strftime("%Y-%m-%d %H:%M:%S"),
                                "note": "sold by what the real account showed"}
    try:
        qe._append_csv(qe.BROKER_ORDERS_CSV, qe.BROKER_ORDER_COLS, {
            "ts_et": nowdt.strftime("%Y-%m-%d %H:%M:%S"), "leg": "KILL", "intent": "CLOSE", "side": side,
            "shares": n, "signal_id": rec["client_order_id"], "client_order_id": rec["client_order_id"],
            "mode": "LIVE", "ok": rec.get("ok"), "sent": rec.get("sent"), "shadow_px": "", "broker_fill_px": "",
            "slippage": "", "reason": rec.get("reason") or "", "duplicate": False,
            "host_id": qe._lease_host_id(), "outcome": "OK" if rec.get("ok") else "REFUSED"},
            qe.BROKER_ORDERS_KEEP)
    except Exception as e:
        log(f"[live-copy] no row for the sale: {type(e).__name__}: {e}")
    what = f"the real account shows {at:g} QQQ: {side} {n} sent ({'ok' if rec.get('ok') else rec.get('reason')})"
    log(f"[live-copy] {what}")
    qe._log_event(state, "kill_broker" if kill is not None else "broker", what, log=log)
    return "sent"


def _day_over(state, nowdt):
    """The owner was told to close the share himself: nothing is sent until the next day, by nobody."""
    return bool(state.get("_last_seconds")) and state["_last_seconds"] == nowdt.strftime("%Y-%m-%d")


def _after_hours(nowdt):
    """How to close a share after the close (Webull's help page faq/10960: limit orders only, until 8 PM New York)."""
    from . import market_calendar
    how = "that needs a LIMIT order with Trading Hours set to Include Ext."
    if market_calendar.session_close_et(nowdt) != "16:00":
        return f"After the close {how}"
    a, b = (nowdt.replace(hour=h, minute=0).astimezone(ZoneInfo("America/Phoenix")).strftime("%I %p").lstrip("0")
            for h in (16, 20))
    return f"From {a} to {b} Arizona (4 PM to 8 PM New York) {how}"


def _last_seconds(state, adapter, nowdt, kb, log, clock, lost=False):
    """True in the last LAST_S of the day while a sale is not confirmed: the program sends nothing more, the owner is
    told to close the share himself (one seller, never both)."""
    if _day_over(state, nowdt):
        return True
    if not 0 < _to_close(clock()) <= LAST_S or not (lost or unclear(state, adapter) or kill_open(kb)):
        return False
    state["_last_seconds"] = nowdt.strftime("%Y-%m-%d")
    _tell(state, "last_seconds", "the market closes and Webull has not confirmed the last sale. The program sends "
                                 "nothing more today. Look in the Webull app. QQQ still open: close it there. "
          + (_after_hours(nowdt) if (_last_open(adapter) or {}).get("side") == "BUY" else
             f"It is a short: buy back 1 share; {SHORT_LATE}"), "urgent", log)
    return True


def _gone_order(state, adapter, kb, clock):
    """The closer's own order has no answer: it counts as dead only when two looks still show the shares."""
    last = kb["last_order"]
    if clock() - float(last.get("at") or 0) < LOOK_AFTER_S + LOOK_EVERY_S:
        return False
    at = looks(state, adapter, clock, all_=bool(last.get("all")))
    if at is None:
        return False
    sold = at == 0 or (at > 0) != (last["side"] == "SELL") or abs(at) <= abs(float(last.get("had") or 0)) - last["qty"]
    if _may_still_trade(state, adapter, 1 if last["side"] == "BUY" else -1, proof=not sold):
        return False
    if sold:                                                 # only its record, or the day end, says sold (day_end)
        return False
    if adapter._lock.acquire(timeout=1.0):      # late_answers still asks for it (DEAD_WATCH_S)
        try:
            adapter._parts()[last["client_order_id"]] = {
                "leg": LEG, "symbol": "QQQ", "side": last["side"], "qty": int(last["qty"]), "intent": "CLOSE",
                "account_id": None, "ts": float(last.get("at") or clock()), "booked": 0, "pending": False,
                "order_type": "MARKET", "session": "CORE"}
            adapter._mark_final(last["client_order_id"], "NOT_PLACED")
            adapter._save_state()
        finally:
            adapter._lock.release()
    last["final"] = "NOT_PLACED"                             # it goes on by itself, but he must know
    _tell(state, f"lost:{last['client_order_id']}", "a sale never reached Webull and the share is still open. It "
          "tries again; if it is still there in a minute, close QQQ in the Webull app", "urgent", print)
    return True


def kill_step(state, adapter, nowdt, kb, log=print, clock=_clock):
    """KILL of the copy, after the book's own sale in the same tick: the account must show 0."""
    from . import qqq_exec as qe
    late_answers(state, adapter, log, clock)
    entry_share(state, adapter, nowdt, log, clock, kill=True)
    gone_watch(state, adapter, nowdt, log, clock, kill=True)
    settle_rows(state, adapter, log)
    said = closer(state, adapter, nowdt, log, clock, kill=kb)
    second_exit_watch(state, adapter, log, clock)
    if said == "flat":
        if kb.get("confirmed"):
            return "confirmed"
        if unclear(state, adapter):
            return "order open"
        if adapter._held_legs(adapter._state).get(LEG):      # booked, not there, and no order of ours sold it
            _share_gone(state, adapter, None, log, clock)
            return "order open"
        if not books_flat(adapter):
            return "books busy"
        kb["confirmed"] = True
        kb["confirmed_at"] = nowdt.strftime("%Y-%m-%d %H:%M:%S")
        sent = int(kb.get("sent") or 0)
        log("[live-copy] KILL: the real account is flat in QQQ")
        qe._log_event(state, "kill_flat", f"Kill: Webull flat in QQQ confirmed ({sent} kill order(s) sent); "
                      f"entries stay blocked while the KILL file is present", log=log)
        qe._say(state, "kill_flat", kb.get("started") or qe._phone_day(nowdt), qe._kill_flat_note(sent), log=log)
    return said


PRICE_EVERY_S = 60.0


def settle_rows(state, adapter, log=print, clock=_clock):
    """REAL MONEY ONLY (S7). The rows of broker_orders.csv follow from the gateway's final answers, whichever
    way those came: filled = ok, with the shares the books count and Webull's price (asked for until it is
    there); dead with nothing filled = not ok. No row = one is written."""
    from . import qqq_exec as qe
    done, asked = state.setdefault("_settled_rows", []), _MEM["answers"].setdefault("price", {})
    todo = [(c, dict(p)) for c, p in list((adapter._state.get("order_parts") or {}).items())
            if p.get("leg") == LEG and not p.get("resting") and not p.get("pending")
            and (int(p.get("booked") or 0) > 0 or p.get("final_status")) and c not in done]
    if qe._send_inflight_future() is not None:
        return
    for coid in list(state.get("_price_due") or []):          # the closer's sale, counted by the account alone
        if any(r.get("client_order_id") == coid and _num(r.get("broker_fill_px")) is not None for r in _rows()):
            state["_price_due"].remove(coid)
        elif clock() - asked.get(coid, 0.0) >= PRICE_EVERY_S:
            asked[coid] = clock()
            qe._queue_broker_fill_capture(state, leg="KILL", intent="CLOSE", signal_id=coid, shadow_px=None, log=log,
                                          account_id=adapter._account_id("LIVE", adapter._clients.get("LIVE")),
                                          side="long", live=True)
    if not todo:
        return
    from .webull_orders import _sanitize_client_order_id as clean
    rows = _rows()
    for coid, p in todo:
        what, n, final = p.get("intent"), int(p.get("booked") or 0), p.get("final_status")
        ahead = float(state.get("_sold_ahead") or 0)
        if what == "OPEN" and n and final and ahead * (1 if p.get("side") == "BUY" else -1) > 0:
            m = min(abs(ahead), n)                            # the closer sold this share before it was booked
            if adapter.apply_unacked_close_fill(LEG, m) is None:
                continue
            state["_sold_ahead"] = ahead - (m if ahead > 0 else -m)
        if what == "CLOSE" and not n and final and ahead * (-1 if p.get("side") == "BUY" else 1) > 0:
            held = adapter._held_legs(adapter._state).get(LEG) or 0
            m = min(abs(ahead), abs(held)) if held * ahead > 0 else 0
            if m:                                             # this sale died, the closer's took its place
                if adapter.apply_unacked_close_fill(LEG, m) is None:
                    continue
                state["_sold_ahead"] = ahead - (m if ahead > 0 else -m)
        row = next((r for r in rows if r.get("intent") == what and coid in (
            r.get("client_order_id"), clean(r.get("signal_id") or "x"))), None)
        sid = (row or {}).get("signal_id") or coid
        ok = str((row or {}).get("ok")) == "True"
        if not n and p.get("hand") and final == "NOT_PLACED":  # he was told to close it: a trade until he says its price, or NONE
            n = int(p.get("qty") or 0)
        if not n:
            if ok and not qe._update_broker_order_row(sid, {"ok": False, "outcome": final}, log=log):
                continue
            done.append(coid)
            continue
        if not ok:
            new = {"ok": True, "sent": True, "mode": "LIVE", "shares": n, "reason": "closed by hand as told, Webull has no record"
                   if p.get("hand") and final == "NOT_PLACED" else "Webull confirmed it later"}
            if row is None:
                at = datetime.fromtimestamp(float(p.get("ts") or clock()), qe._now_et().tzinfo)
                qe._append_csv(qe.BROKER_ORDERS_CSV, qe.BROKER_ORDER_COLS, dict(
                    new, ts_et=at.strftime("%Y-%m-%d %H:%M:%S"), leg=LEG, intent=what, side=p.get("side"),
                    signal_id=sid, client_order_id=coid), qe.BROKER_ORDERS_KEEP)
            elif not qe._update_broker_order_row(sid, new, log=log):
                continue                                  # the file is busy: next tick
            log(f"[live-copy] the {LEG} {what} {coid} counts now: {new['reason']}")
            if "by hand" in new["reason"]:                # Webull has no price for it: result_block asks him
                done.append(coid)
                continue
        if final and _num((row or {}).get("broker_fill_px")) is not None:
            done.append(coid)
        elif clock() - asked.get(coid, 0.0 if not ok else float(p.get("ts") or 0)) >= PRICE_EVERY_S:
            asked[coid] = clock()
            qe._queue_broker_fill_capture(
                state, leg=LEG, intent=what, signal_id=sid, account_id=p.get("account_id"),
                shadow_px=_num((row or {}).get("shadow_px")), log=log,
                side="long" if (p.get("side") == "BUY") == (what == "OPEN") else "short", live=True)
    del done[:-50]


def unclear_note(state, adapter, log=print, clock=_clock):
    """One note at once when Webull gave no clear answer to an order, or none at all for UNFILLED_NOTE_S to one it
    accepted. The next unclear order rings again."""
    parts, told = adapter._state.get("order_parts") or {}, state.setdefault("_unclear_told", [])
    for c in adapter._unanswered_orders(adapter._state):
        p = parts.get(c)
        slow = UNFILLED_NOTE_S if not 0 < _to_close(clock()) <= LATE_DAY_S else 10.0
        if p and c not in told and (p.get("pending") or clock() - float(p.get("ts") or 0) >= slow):
            told.append(c)
            del told[:-50]
            _MEM["recheck"] = True
            what = "entry" if p.get("intent") == "OPEN" else "exit"
            more = "opens nothing new today" if what == "entry" and p.get("pending") else "opens nothing new"
            end = ("do not sell by hand" if not 0 < _to_close(clock()) <= LATE_DAY_S else
                   f"do not sell by hand unless the phone rings again {LAST_S:g} seconds before the close")
            _tell(state, f"unclear:{c}", f"Webull gave no clear answer to the {LEG} {what}. It keeps asking, {more} "
                                         f"and sells what the account shows by itself; {end}", "urgent", log)


def still_selling(state, nowdt, log=print, clock=_clock):
    """True while the closer or KILL still works, or Webull's position may only lag: the check of the account after
    a flatten waits, at most until 5 minutes after the close."""
    if not is_copy():
        return False
    from . import market_calendar, qqq_exec as qe
    hh, mm = map(int, market_calendar.session_close_et(nowdt).split(":"))
    if nowdt >= nowdt.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(minutes=5):
        return False
    kb, adapter = state.get("_kill_broker") or {}, qe._get_broker_adapter(log=log)
    return bool((kb.get("last_try") and not kb.get("confirmed")) or unclear(state, adapter)
                or clock() - _last_send(state, adapter) < LOOK_LONG_S)


def orphan_sold_here(leg, nowdt):
    """True = the copy sells a share left after its trade was over by itself (orphan_sale), so no note
    may ask the owner to sell it too."""
    return is_copy() and leg == LEG and nowdt is not None and _in_session(nowdt)


ORPHAN_S = 60.0


def orphan_sale(state, adapter, nowdt, log=print, clock=_clock):
    """REAL MONEY ONLY (S7). The books hold a share, no trade is open, and no order is on its way, unanswered
    or waiting: the buy was confirmed after its trade's own exit, or an accepted sale died. Sold at once, through the one way every
    exit takes (_mirror_to_broker: books, re-send queue, no double), once the real account shows it too: the
    owner may have sold it by hand while Webull gave no answer (account_watch then clears the books). An
    account that cannot be read for ORPHAN_S does not hold the sale up."""
    from . import qqq_exec as qe
    lot = (state.get("legs") or {}).get(LEG)
    if lot:
        state["_last_lot"] = {k: lot.get(k) for k in ("trade_id", "entry_px")}
        if not lot.get("broker_closed"):
            return
    n, kb = adapter._held_legs(adapter._state).get(LEG), state.get("_kill_broker") or {}
    if (not n or not _in_session(nowdt) or qe._send_inflight_future() is not None or qe._SEND_BATCH["items"]
            or unclear(state, adapter) or kb.get("last_try")
            or any((q or {}).get("leg") == LEG for q in (state.get("_broker_resend") or {}).values())):
        _MEM["orphan"] = None
        return
    m = _MEM["orphan"] = _MEM.get("orphan") or {"since": clock()}
    job, unread = m.get("job"), clock() - m["since"] >= ORPHAN_S and not m.get("seen")
    if job and job.get("done"):
        m["job"], qty = None, job.get("qty")
        if qty is not None and (qty - _not_ours(state)) * n < n * n:       # our share is not (all) there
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


def blind_sale(state, cfg, nowdt, adapter, log=print, clock=_clock):
    """Board 478. BLIND_S without one usable price, neither passed on nor asked for, while the stop watch
    guards a trade: sell it, through the stop watch's own step (one seller, entry confirmed, no double).
    Only with live.sell_blind_s = BLIND_S; otherwise, and in the rehearsal, it is only written down, once a
    trade. The time starts new after a restart. Webull answers but its last trade does not move = trading is
    halted: nothing can be sold, one note; SILENT_S without an answer ends that. The halt has its own, shorter
    time and is judged from the first second on: one that begins during the blind minutes must not get an
    order, also when Webull falls silent just before they are over (S7)."""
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
    got = getattr(slow, "answered", None)
    if got and now - got[0] <= HALT_ANSWER_S:            # the market's own word: moves = trades go on
        m["halt"] = now - got[2] >= HALT_S
    elif not got or now - got[0] >= SILENT_S:            # Webull is silent too: nobody says halt any more (S7)
        m.pop("halt", None)
    if now - seen < BLIND_S:
        return
    mode = adapter.effective_mode()[0]
    real, on = mode == "LIVE", _on(cfg)
    held = abs(adapter._held_legs(adapter._state).get(LEG) or 0)
    if real and on and unclear(state, adapter) and not m.get("halt"):
        lot["sale_due"] = "no prices"                    # the closer sells what the account shows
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
        qe._STOP_WATCH.force(LEG, f"{BLIND_S // 60} minutes without prices", price)


def _on(cfg):
    return (cfg.get("live") or {}).get("sell_blind_s") == BLIND_S


def watch_note(state, cfg, nowdt, log=print, clock=_clock):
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
            late_answers(state, adapter, log, clock)
            settle_rows(state, adapter, log)
            unclear_note(state, adapter, log, clock)
            entry_share(state, adapter, nowdt, log, clock)
            gone_watch(state, adapter, nowdt, log, clock)
        except Exception as e:
            _failed(state, "counting an order confirmed late", e, log, "late_order")
        closer(state, adapter, nowdt, log, clock)
        second_exit_watch(state, adapter, log, clock)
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


def sign_in(build, tries, clock=_clock, prices=False):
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


def login_check(adapter, rec, clock=_clock, log=print):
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


def _book_sold(adapter, side, qty, state=None):
    """Shares a KILL order sold (or bought back) leave the gateway's books, so that no other close
    is sent for them. False = the books were busy, ask again. More sold than booked = the share of a buy
    without an answer: taken off when that buy is booked (settle_rows)."""
    left = float(qty or 0)
    for leg, held in sorted(adapter._held_legs(adapter._state).items()):
        n = min(left, abs(held)) if side is None or (held > 0) == (side == "SELL") else 0
        if n > 0:
            if adapter.apply_unacked_close_fill(leg, n) is None:
                return False
            left -= n
    if state is not None and side is not None and left > 0:
        state["_sold_ahead"] = (float(state.get("_sold_ahead") or 0)) + (left if side == "SELL" else -left)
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
            late = _bar_age(lot.get("entry_ref_time"), nowdt) > LATE_S or not count_fresh(state, _clock)
        except (TypeError, ValueError):
            late = True
        if not late and not it.get("needs_verify"):
            continue
        queue.pop(key)
        why = ("Webull gave no clear answer to the first try" if it.get("needs_verify") else
               f"it could not be sent within {LATE_S:g} s after the end of the bar, or the account was not counted")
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
    if not is_copy():
        return False
    if kill_open(state.get("_unclear_sale")):        # the closer's sale has no final answer yet
        return True
    if state.get("_share_gone"):
        return True
    if _day_over(state, datetime.fromtimestamp(_clock(), NY)):
        return True
    if not (kb.get("last_order") or {}).get("client_order_id"):
        return False
    if kb.get("last_try"):                   # the KILL file is there
        for key in [k for k, it in queue.items() if (it or {}).get("intent") != "OPEN"]:
            queue.pop(key)
            log(f"[live-copy] KILL sells alone now -- the waiting close {key} is dropped")
        return True
    return kill_open(kb) is not None


def _ask_kill(adapter, mode, kb, state=None):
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
        if wo._not_found_error(e):
            last["status"] = "NOT_FOUND"
            last["gone"] = (last.get("gone") or [])[-20:] + [_clock()]
        return f"the last kill order is unknown ({type(e).__name__})"
    last.pop("gone", None)
    last["status"] = got
    if got != "FILLED" and got not in wo.DEAD_STATUSES:
        return f"the last kill order is {got or 'unknown'}"
    sold = _num(last.get("qty")) if got == "FILLED" else _num(f.get("filled_quantity"))
    if not _book_sold(adapter, last.get("side"), sold, state):
        return "the last kill order is final, the books are busy"
    last["final"] = got
    if sold and state is not None and not _num(f.get("filled_price")):       # settle_rows asks for it until it is there
        state.setdefault("_price_due", []).append(last["client_order_id"])
    try:                                         # its row gets Webull's price, or says that nothing was sold
        from . import qqq_exec as qe
        px = _num(f.get("filled_price"))
        qe._update_broker_order_row(last["client_order_id"], dict(
            {"ok": bool(sold), "outcome": got}, **({"broker_fill_px": px} if sold and px else {})))
    except Exception as e:                       # never in KILL's way: a row without a price blocks entries
        print(f"[live-copy] the KILL sale's row was not updated: {type(e).__name__}: {e}")
    return None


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
        t0 = time.monotonic()
        try:
            job["qty"] = _read_account(adapter)
        except Exception as e:
            job["error"] = type(e).__name__
        job["took"] = time.monotonic() - t0
        job["done"] = True
    threading.Thread(target=run, name="live-copy-account", daemon=True).start()
    return job


def account_watch(state, adapter, log=print, clock=_clock, ask=True):
    """REAL MONEY ONLY, every BOOK_EVERY_S from a real entry until the account is flat again.
      booked share, account 0 in two looks               = gone without an order of ours (_share_gone): no seller
          (exit, stop watch, flat_by, loss stop, re-send) sends anything while it is gone;
      account on the other side                          = one sale too many: urgent note at once;
      anything else that does not fit twice              = urgent note.
    An answer counts only when no order was sent or open meanwhile. No answer changes nothing."""
    from . import qqq_exec as qe
    held = adapter._held_legs(adapter._state)
    n, w = held.get(LEG), state.get("_acct_watch")
    if n and (not isinstance(w, dict) or w.get("booked") != n):
        w = state["_acct_watch"] = {"booked": n}
    if not isinstance(w, dict) and adapter.effective_mode()[0] == "LIVE" and _in_session(
            datetime.fromtimestamp(clock(), NY)) and not (state.get("real_test") or {}).get("phase"):
        w = _MEM["flat_watch"] = _MEM.get("flat_watch") or {"booked": 0}    # flat: counted all day, an entry needs a fresh 0
    if not isinstance(w, dict) or TEST_LEG in held:
        _MEM["acct"] = None
        return
    sent_at = float(state.get("_last_broker_send_at") or 0)
    idle = qe._send_inflight_future() is None and not unclear(state, adapter)
    mark, job = [n, sent_at], _MEM.get("acct")
    if job and (job.get("done") or clock() - job["at"] > 2 * BOOK_EVERY_S):
        _MEM["acct"] = None
        t = _MEM["look_stats"] = _MEM.get("look_stats") or {}
        if t.get("day") != datetime.fromtimestamp(clock(), NY).date():
            t.clear()
            t.update(day=datetime.fromtimestamp(clock(), NY).date(), n=0, failed=0, slow=0)
        t["n"] += 1
        t["failed"] += job.get("qty") is None
        t["slow"] += float(job.get("took") or 0) > 5.0
        if idle and job["mark"] == mark and job.get("qty") is not None:
            w.pop("unread", None)
            if not n:
                state["_count"] = {"at": job["at"], "qty": job["qty"]}
            _account_says(state, adapter, w, n, job["qty"], log, clock)
        elif job.get("qty") is None:
            w.pop("zero_at", None)
            log(f"[live-copy] the real account could not be read ({job.get('error') or 'no answer'})")
            if clock() - w.setdefault("unread", clock()) >= UNREAD_S:
                _tell(state, "account_unread", "it cannot read the real account; stop and exit still sell",
                      "high", log)
    if (ask and _MEM.get("acct") is None and idle and clock() - sent_at >= AFTER_SEND_S
            and abs(clock() - float(_MEM.get("acct_at") or 0)) >= _count_every(w, n, clock())):
        _MEM["acct_at"] = clock()
        _MEM["acct"] = _ask_account(adapter)
        _MEM["acct"].update(at=_MEM["acct_at"], mark=mark)
        if _MEM["acct"].get("done"):
            account_watch(state, adapter, log, clock, ask=False)


def _count_every(w, n, now):
    """Flat: every COUNT_EVERY_S from 10 s before the end of a 5-minute bar until an entry can no longer go out. A first
    0 over a booked share: again after LOOK_EVERY_S."""
    if not n and (now % BAR_S >= BAR_S - 15 or now % BAR_S <= LATE_S + 5):
        return COUNT_EVERY_S
    return LOOK_EVERY_S if n and w.get("zero_at") is not None else BOOK_EVERY_S


def _account_says(state, adapter, w, n, at, log, clock):
    if n:                                                # every order is final: what is on top of ours is the owner's
        state["_acct_base"] = at - n if at * n > 0 and abs(at) > abs(n) else 0
    if at == (n or 0):
        w.pop("wrong_at", None)
        if n:
            w.pop("zero_at", None)
            w["seen"] = True
        elif sure_zero(w, clock()):
            state.pop("_acct_watch", None)               # flat, twice: the trade is over
        return
    _MEM["book_ok"] = False                              # no entry before account and book agree again
    if at == 0:
        w.pop("wrong_at", None)
        if not w.get("seen") and clock() - _last_send(state, adapter) < LOOK_LONG_S:
            return                                       # just bought, Webull said FILLED: its position only lags
        if sure_zero(w, clock(), LOOK_EVERY_S):
            last = _last_open(adapter)
            if last and (n > 0) != (last.get("side") == "BUY"):      # one sale too many, and the owner has closed it
                if not adapter.apply_unacked_close_fill(LEG, abs(n)):
                    return
                log("[live-copy] the share on the wrong side is gone from the account: it is out of the books")
            else:
                _share_gone(state, adapter, None, log, clock)
            w.pop("zero_at", None)
        return
    w.pop("zero_at", None)
    what = f"{abs(at):g} QQQ"
    if at * w["booked"] < 0:
        do = f"buy {what} back" if at < 0 else f"sell {what}"
        return _tell(state, "one_too_many", f"the real account is {'short' if at < 0 else 'long'} {what} after "
                     f"one sale too many; {do} in the Webull app", "urgent", log)
    if not n and clock() - _last_send(state, adapter) < LOOK_LONG_S:
        return                                           # just sold, Webull said FILLED: its position only lags
    if not n:                                            # the zero before was wrong, or it was bought by hand
        return _tell(state, "no_stop", f"a real QQQ share may be open without a stop ({what} in the account, none "
                     f"in its book); look in the Webull app", "urgent", log)
    if clock() - w.setdefault("wrong_at", clock()) >= 30.0:
        _tell(state, "book_differs", f"the real account holds {at:g} QQQ, its own book says {n:g}; look at "
                                     f"QQQ in the Webull app", "urgent", log)


BACK_S = 600.0


def book_again(adapter, leg, n):
    """The gateway's books hold `n` shares of `leg` again. False = busy."""
    if not adapter._lock.acquire(timeout=1.0):
        return False
    try:
        for book in ("believed_positions", "broker_sent_positions"):
            adapter._state.setdefault(book, {}).setdefault(leg, {"symbol": "QQQ"})["qty"] = int(n)
        adapter._state.setdefault("open_legs", {})[leg] = True
        adapter._save_state()
    finally:
        adapter._lock.release()
    return True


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


def rehearse_stops(state, hits, out_dir, nowdt, log=print, clock=_clock):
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
