"""A pretended Webull for the real-money copy (board 460): the real tick(), the real order gateway in mode LIVE and
an account that answers late, wrongly or never. No network, no key, no real account. Used by test_live_copy_answers."""
import json
import os
import threading
import time as time_
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from api import cloud_signal as cs, live_copy as lc, order_speed as osp, qqq_exec as qe, trade_id as T, webull_orders as WO

NY = ZoneInfo("America/New_York")
DAY = datetime(2026, 11, 18, tzinfo=NY)
NEVER = 10 ** 9
Q = lambda *a, **k: None  # noqa: E731


class Http(Exception):
    def __init__(self, code, word=""):
        self.http_status = code
        super().__init__(f"ServerException: HTTP Status: {code}, Code: {word or 'TEST'}, Msg: test")


class _Resp:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class SameThread:
    """threading.Thread that runs at once."""

    def __init__(self, target=None, **_kw):
        self.start = target

    def join(self, *_a):
        pass

    def is_alive(self):
        return False


class World:
    def __init__(self, tmp_path, mp, side="long", cfg=None):
        self.tmp, self.mp, self.side = tmp_path, mp, side
        self.wall = DAY.replace(hour=10, minute=0).timestamp()
        self.price, self.pos_log = 600.0, [(0.0, 0)]
        self.orders, self.sent, self.notes, self.lines, self.events = {}, [], [], [], []
        self.list_bad, self.unknown_till = None, 0.0      # (until, "raise" | "empty"); the record says "not found"
        self.sent_at, self.cancels, self.cancel_bad = [], [], None      # cancel_bad: "lost" (landed), "deaf" (not)
        self.plan, self.look_from, self.lag, self.odd = [], 0.0, 0.0, None      # see `answer`
        self.pos_bad = None                  # (until, "raise" | "empty" | "short")
        self.down = None                     # (until, exception): every call fails
        self.gates, self.reads, self.later, self.slow = [], [], [], 0      # slow: seconds one position answer takes
        mp.setenv("EDGELOG_QQQ_ROLE", "live_copy")
        mp.setattr(os, "fsync", Q)
        mp.setattr("api.first_bar.why_not", lambda *a: None)
        mp.setattr("api.real_test._spawn", Q)                 # its measuring thread: tests/test_real_test.py
        mp.setattr(qe.time, "time", lambda: self.wall)
        mp.setattr(WO, "_sleep", lambda s: self.pass_time(s))
        mp.setattr(qe, "_now_et", lambda: self.now)
        mp.setattr(WO, "_now_ny", lambda: self.now)
        mp.setattr(lc, "threading", SimpleNamespace(
            Thread=SameThread, Event=threading.Event, Lock=threading.Lock))
        out = tmp_path / "out"
        out.mkdir()
        mp.setattr(qe, "OUT_DIR", str(out))
        for attr, name in (("CONFIG_PATH", "config.json"), ("STATE_PATH", "state.json"), ("ORDERS_CSV", "orders.csv"),
                           ("TRADES_CSV", "trades.csv"), ("BROKER_ORDERS_CSV", "broker_orders.csv"),
                           ("SERVING_LOCK", "SERVING.lock")):
            mp.setattr(qe, attr, str(out / name))
        mp.setattr(cs, "DEFAULT_PATHS", cs._paths(home=str(tmp_path / "cs_home")))
        for name in ("_maybe_run_reprice", "_maybe_send_eod_summary", "_maybe_emit_keel_closes",
                     "_maybe_read_account_equity"):
            mp.setattr(qe, name, Q)
        mp.setattr(qe, "_build_doc", lambda cfg, state, fs, unrl, log=print: {})
        mp.setattr(qe, "_check_feed_engine", lambda state, log=print: False)
        mp.setattr(qe, "_consume_engine_signals",
                   lambda state, cfg, now, log=print: self.events.pop(0) if self.events else [])
        mp.setattr(qe, "_exit_price_for_leg", lambda leg, log=print: (self.price, "live_stream"))
        mp.setattr(qe, "_engine_mark_price", lambda leg, log=print: (self.price, "test"))
        mp.setattr(qe, "_notify", lambda m, t, log=print, priority=None:
                   self.notes.append((self.hhmmss(), priority, m)) or True)
        self.stream = SimpleNamespace(fresh=True, slow=None, is_fresh=lambda: self.stream.fresh,
                                      last_trade=lambda: {"price": self.price},
                                      trade_age=lambda: 0.0 if self.stream.fresh else self.wall - self.stream.gone)
        mp.setattr(qe, "_qqq_stream_instance", lambda: self.stream)
        mp.setattr(qe, "_STOP_WATCH", osp.StopWatch(clock=lambda: self.wall))
        mp.setattr(WO.OrderAdapter, "_equity_today", {"day": "2026-11-18", "equity": 5000.0}, raising=False)
        w = WO.load_config("__no_such_file__")
        w["mode"] = "LIVE"
        w["account"] = dict(w.get("account") or {}, stock_last4="1234")
        w["rails"].update(max_shares_per_leg=1, max_total_position_shares=1, live_legs=["ORB"], session_start="09:30",
                          session_end="16:00", daily_loss_limit_usd=25)
        for key, name in (("state_path", "wo.json"), ("paper_keys_path", "p.json"), ("live_keys_path", "l.json"),
                          ("arm_live_file", "ARM_LIVE"), ("kill_file", "WO_KILL")):
            w[key] = str(tmp_path / name)
        for key in ("paper_keys_path", "live_keys_path"):
            with open(w[key], "w", encoding="utf-8") as f:
                json.dump({"app_key": "AK", "app_secret": "AS"}, f)
        open(w["arm_live_file"], "w").close()
        self.wo_cfg, self.kill = w, str(tmp_path / "KILL")
        c = json.loads(json.dumps(qe.DEFAULT_CONFIG))
        c.update(signal_source="engine", kill_file=self.kill, slippage_per_share=0.0, daily_loss_limit_usd=25,
                 weekly_loss_limit_usd=40, max_loss_since_arm_usd=60, broker_open_resend_window_min=1,
                 legs_off=["DIP", "NOISE", "NOISE555", "NOISE545", "ENGUQ"], shares={"ORB": 1},
                 live={"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "stop_watch": True, "sell_blind_s": lc.BLIND_S,
                       "daily_loss_pct": 0, "weekly_loss_pct": 0},
                 session={"open": "09:31", "last_entry": "15:55", "flat_by": "15:59"})
        c.update(cfg or {})
        self.cfg = c
        self.client = SimpleNamespace(
            account_v2=SimpleNamespace(get_account_list=lambda *a, **k: _Resp({"data": [
                {"account_id": "ACCT1", "account_number": "LIVE001234", "account_class": "INDIVIDUAL_MARGIN"}]}),
                get_account_position=self._position),
            order_v3=SimpleNamespace(place_order=self._place, get_order_detail=self._detail,
                                     get_order_open=self._open, cancel_order=self._cancel))
        self.state = {"legs": {}, "events": []}
        self.boot()

    # -- the clock -------------------------------------------------------------------------------------
    @property
    def now(self):
        return datetime.fromtimestamp(self.wall, NY)

    def hhmmss(self):
        return self.now.strftime("%H:%M:%S")

    def pass_time(self, s):
        self.wall += s
        for g in [g for g in self.gates if g[0] <= self.wall]:
            self.gates.remove(g)
            g[1].set()
            g[2].wait(5)

    def boot(self, lose=()):
        """The program starts (again); `lose` = its files that are gone."""
        if "state" in lose:
            self.state = {"legs": {}, "events": []}
        elif self.state.get("legs") or self.orders:
            self.state = json.loads(json.dumps(self.state, default=str))
        if "orders" in lose and os.path.exists(self.adapter._state_path()):
            os.remove(self.adapter._state_path())
        lc._MEM.update(since=None, book_ok=False, book_at=0.0, unwatched=None, login=None, login_at=0, blind=None,
                       close_only=None, result=None, late_exit=None, acct=None, acct_at=0.0, sale=False,
                       sale_tries=[], sighted=None, orphan=None, answers={})
        qe._inflight_send.update(future=None)
        qe._SEND_BATCH.update(items=None, state=None)        # as the program starts; a list = "a batch is open"
        qe._STOP_WATCH.arm([])
        self.adapter = WO.OrderAdapter(config=json.loads(json.dumps(self.wo_cfg)), log=self.log)
        self.mp.setattr(self.adapter, "_build_client", self._sign_in)
        self.mp.setattr(qe, "_get_broker_adapter", lambda log=print: self.adapter)

    def log(self, *a, **_k):
        self.lines.append(self.hhmmss() + " " + " ".join(str(v) for v in a))

    # -- Webull ----------------------------------------------------------------------------------------
    def _sign_in(self, _mode):
        self._up()
        return self.client

    def _up(self):
        if self.down and self.wall < self.down[0]:
            raise self.down[1]

    @property
    def pos(self):
        self._fill()
        return self.pos_log[-1][1]

    def _fill(self):
        for x in [x for x in self.later if x[0] <= self.wall]:
            self.later.remove(x)
            self.orders[x[1]] = {"side": x[2], "qty": x[3], "status": "SUBMITTED", "filled": 0, "end": "FILLED",
                                 "due": x[0]}
        for coid, o in self.orders.items():
            if o["end"] and o["due"] <= self.wall:
                o["status"], o["end"] = o["end"], None
                if o["status"] == "FILLED":
                    o["filled"] = o["qty"]
                    n = o["qty"] if o["side"] == "BUY" else -o["qty"]
                    self.pos_log.append((max(o["due"], self.pos_log[-1][0]), self.pos_log[-1][1] + n))

    def _position(self, *_a, **_k):
        self._up()
        self._fill()
        self.reads.append(self.wall)
        self.wall += self.slow
        if self.pos_bad and self.wall < self.pos_bad[0]:
            if self.pos_bad[1] == "raise":
                raise TimeoutError("read timed out")
            if self.pos_bad[1] == "login":
                raise Http(401, "UNAUTHORIZED")
            return _Resp([])
        q = [p for t, p in self.pos_log if t <= self.wall - self.lag or t == 0.0][-1]
        return _Resp([{"symbol": "QQQ", "quantity": str(abs(q)), "side": "SHORT" if q < 0 else "LONG"}] if q else [])

    def answer(self, *kinds):
        """How Webull answers the next orders, one after the other (then: filled at once). A kind is
        ("ok", fill_after_s) ("dies", after_s) ("refuse", exception) ("lost", lookups_fail_s)
        ("never", lookups_fail_s) ("late", unknown_for_s) ("hang", seconds, landed)."""
        self.plan.extend(kinds)

    def _place(self, _acct, orders):
        o = orders[0]
        coid, side, qty = o["client_order_id"], o["side"], int(o["quantity"])
        self._up()
        kind = self.plan.pop(0) if self.plan else ("ok", 0)
        self.sent.append((self.hhmmss(), side, coid))
        self.sent_at.append((self.wall, time_.perf_counter(), len(self.reads)))
        if kind[0] == "hang":
            gate, done = threading.Event(), threading.Event()
            self.gates.append((self.wall + kind[1], gate, done))
            gate.wait(20)
            if kind[2]:
                self._book(coid, side, qty, "FILLED", 0)
            threading.Timer(0.05, done.set).start()
            raise TimeoutError("read timed out")
        if kind[0] == "refuse":
            raise kind[1]
        if kind[0] == "late":                                # nobody knows it for a while, then it fills after all
            self.later.append((self.wall + kind[1], coid, side, qty))
            raise TimeoutError("read timed out")
        if kind[0] in ("lost", "never"):
            self.look_from = self.wall + kind[1]
            if kind[0] == "lost":
                self._book(coid, side, qty, "FILLED", kind[2] if len(kind) > 2 else 0)
            raise TimeoutError("read timed out")
        self._book(coid, side, qty, "FILLED" if kind[0] == "ok" else "REJECTED", kind[1])
        return _Resp({"client_order_id": coid, "orders": [self._line(coid)]})

    def _cancel(self, _acct, coid):
        self._up()
        self._fill()
        self.cancels.append((self.hhmmss(), coid))
        o = self.orders.get(coid)
        if not o or o["status"] != "SUBMITTED":
            raise Http(417, "ORDER_CANNOT_BE_CANCELLED")
        bad = self.cancel_bad
        if bad == "fills":                                   # it fills while the cancel is on its way
            o["due"] = self.wall
            self._fill()
            raise Http(417, "ORDER_CANNOT_BE_CANCELLED")
        if bad in ("refused", "notfound"):
            raise Http(404, "ORDER_NOT_FOUND") if bad == "notfound" else Http(417, "ORDER_CANNOT_BE_CANCELLED")
        if bad == "slow":                                    # accepted, but the order ends 25 s later
            o["end"], o["due"] = "CANCELLED", self.wall + 25
        elif bad != "deaf":
            o["status"], o["end"] = "CANCELLED", None
        if bad in ("lost", "deaf"):
            raise TimeoutError("read timed out")
        return _Resp({"client_order_id": coid})

    def _book(self, coid, side, qty, end, after):
        self.orders[coid] = {"side": side, "qty": qty, "status": "SUBMITTED", "filled": 0, "end": end,
                             "due": self.wall + after}
        self._fill()

    def _line(self, coid):
        o = self.orders[coid]
        line = {"client_order_id": coid, "status": o["status"], "side": o["side"], "quantity": str(o["qty"]),
                "filled_quantity": str(o["filled"])}
        if o["filled"]:
            line["filled_price"] = f"{self.price:.2f}"
        return line

    def _detail(self, _acct, coid, *_a):
        self._up()
        self._fill()
        if self.wall < self.look_from:
            raise TimeoutError("read timed out")
        if coid not in self.orders or self.wall < self.unknown_till:
            raise Http(404, "ORDER_NOT_FOUND")
        line = self._line(coid)
        if self.odd and self.wall < self.odd[0]:
            self.odd[1](line)
        return _Resp({"orders": [line]})

    def _open(self, *_a, **_k):
        self._up()
        self._fill()
        if self.wall < self.look_from:
            raise TimeoutError("read timed out")
        if self.list_bad and self.wall < self.list_bad[0]:
            if self.list_bad[1] == "raise":
                raise TimeoutError("read timed out")
            return _Resp([])
        return _Resp([{"client_order_id": c, "orders": [self._line(c)]} for c, o in self.orders.items()
                      if o["status"] == "SUBMITTED"])

    # -- the program ----------------------------------------------------------------------------------
    def tick(self, events=None):
        self.mp.setattr(WO.OrderAdapter, "_equity_today", {"day": self.now.strftime("%Y-%m-%d"), "equity": 5000.0})
        self.events[:] = [events or []]
        self.state["equity"] = {"day": self.now.strftime("%Y-%m-%d"), "net_liq": 5000.0, "buying_power": 9000.0,
                                "account_type": "MARGIN", "mode": "LIVE", "_epoch": self.wall, "ok": True}
        qe._BREAKER_ADJ_CACHE["key"] = None
        if self.stream.fresh:
            qe._STOP_WATCH.on_print(self.price, self.wall)
            qe._STOP_WATCH.on_print(self.price, self.wall)       # a touch counts with the second print
        _c, self.state, _d = qe.tick(cfg=json.loads(json.dumps(self.cfg)), state=self.state, now=self.now,
                                     _now_wall=self.wall, quiet=None, log=self.log)

    def run(self, seconds, until=None):
        start, end = self.wall, self.wall + seconds
        while self.wall < end:
            self.pass_time(min(5 if self.wall - start < 150 else 20, end - self.wall))
            self.tick()
            if until and until():
                return True
        return False

    def at(self, hh, mm, ss=2):
        """Ticks on to this time of the day (five-second ticks; a longer way in steps of 30 s)."""
        goal = DAY.replace(hour=hh, minute=mm, second=ss).timestamp()
        while self.wall < goal:
            self.pass_time(min(5 if goal - self.wall < 120 else 30, goal - self.wall))
            self.tick()

    def row(self, event):
        ref = (self.now - timedelta(minutes=5)).replace(second=0, microsecond=0, tzinfo=None)
        ref = ref.replace(minute=ref.minute - ref.minute % 5).isoformat() + "-05:00"
        up = 1 if self.side == "long" else -1
        if event == "ENTRY":
            self.tid = T.make("ORB_R6", ref, self.side)
        return {"leg": "ORB_R6", "event": event, "side": self.side, "ref_time": ref, "ref_price": self.price,
                "bar_source": "webull", "trade_id": self.tid, "size": "", "keel_size": "", "reason": "",
                "stop_px": self.price - 2 * up, "target_px": self.price + 10 * up}

    def enter(self):
        self.tick([self.row("ENTRY")])

    def leave(self):
        self.tick([self.row("EXIT")])

    def touch(self):
        """The price goes through the stop."""
        lot = self.state["legs"].get("ORB") or {}
        self.price = 600.0 - (2.5 if self.side == "long" else -2.5)
        self.last_stop = lot.get("trade_id")
        self.tick()

    def make_kill(self):
        open(self.kill, "w").close()

    def drop_kill(self):
        os.remove(self.kill)

    # -- what is left -----------------------------------------------------------------------------------
    def books(self):
        return self.adapter._held_legs(self.adapter._state)

    def unanswered(self):
        return self.adapter._unanswered_orders(self.adapter._state)

    def sides(self):
        return [s for _t, s, _c in self.sent]

    def trades(self):
        return lc.real_trades(lc._rows(), ("LIVE",))

    def told(self, word):
        return [n for n in self.notes if word.lower() in n[2].lower()]
