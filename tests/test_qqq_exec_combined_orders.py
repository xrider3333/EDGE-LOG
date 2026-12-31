r"""COMBINED ORDERS (2026-12-15, OWNER GO via MANAGER) -- the api/qqq_exec.py half, driven the way
the box drives it.

THE CASE (2026-12-09 10:30 ET): NOISE #382 / NOISE555 / NOISE545 acted on one signal and went to
Webull one order at a time on the single send worker -- filled :01 / :02 / :03, the first 8c from
the backtest, the next two 34c. Now tick() routes a pass of engine events inside
_combined_send_batch: neighbouring same-direction sends by different legs go as ONE order
(webull_orders.place_stock_orders_combined); each leg still gets its own record, its own
broker_orders.csv row (own signal_id / client_order_id, combined_id = the one order), its own
fill price (the combined average), books, re-send queue and pushes. Opposite directions stay
separate orders; config "combined_orders": false is today's one-order-a-leg path.

Harness: tests/test_qqq_exec_dup_wait.py's (copied, not imported -- no test module here imports
another, the same rule that file follows): tick() with the engine consumer stubbed, a real PAPER
OrderAdapter and FakeAccount (one QQQ position with Webull's rules). No SDK, network or
credentials.
"""
import csv
import inspect
import json
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from api import cloud_signal as cs
from api import qqq_exec as qe
from api import trade_id as T
from api import webull_orders as WO

NOOP = lambda *a, **k: None  # noqa: E731

DAY = (2026, 10, 13)      # Tuesday
DAY2 = (2026, 10, 14)     # Wednesday
HALF = (2026, 11, 27)     # the day after Thanksgiving: the session closes at 13:00
SLOTS = ("RSI", "DBL", "PB", "CAP", "IBS", "STREAK", "GAPDN")
DIP = tuple(f"DIP_{s}" for s in SLOTS)
DUP = "OPENAPI_ORDER_RISK_RULE_DUPLICATE_ORDER_CHECK"
W0 = 1_000_000.0          # the wall clock at DAY 00:00 ET
_REAL_CAPTURE = qe._maybe_capture_broker_fills


def at(day, h, m, s=0):
    return datetime(day[0], day[1], day[2], h, m, s)


def ds(day):
    return "%04d-%02d-%02d" % day


def _ref(day, hh=9, mm=30):
    return f"{ds(day)}T{hh:02d}:{mm:02d}:00-04:00"


def dip_entry(slot, day, px, hh=9, mm=30):
    ref = _ref(day, hh, mm)
    return {"leg": "DIP_424", "event": "ENTRY", "side": "long", "ref_time": ref, "ref_price": px,
            "bar_source": "webull", "trade_id": T.make("DIP_424", ref, "long", slot=slot),
            "size": "1.0", "keel_size": "", "reason": f"slot={slot}"}


def dip_exit(entry, day, px):
    return dict(entry, event="EXIT", ref_time=_ref(day), ref_price=px, reason="strategy_exit")


def orb_entry(day, hh, mm, side, px):
    ref = _ref(day, hh, mm)
    return {"leg": "ORB_R6", "event": "ENTRY", "side": side, "ref_time": ref, "ref_price": px,
            "bar_source": "webull", "trade_id": T.make("ORB_R6", ref, side), "size": "",
            "keel_size": "", "reason": ""}


def noise_entry(day, hh, mm, side, px, size=1.0):
    ref = _ref(day, hh, mm)
    return {"leg": "NOISE_382", "event": "ENTRY", "side": side, "ref_time": ref, "ref_price": px,
            "bar_source": "webull", "trade_id": T.make("NOISE_382", ref, side), "size": str(size),
            "keel_size": "", "reason": ""}


def an_exit(entry, day, hh, mm, px):
    return dict(entry, event="EXIT", ref_time=_ref(day, hh, mm), ref_price=px,
                reason="strategy_exit")


class _Resp:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class FakeAccount:
    """tests/test_qqq_exec_dip_live.py's FakeAccount (copied): one Webull margin account, QQQ only
    -- a SHORT on a long account, a SELL past the long, a BUY crossing a short and an opposite
    opening order next to a working one are refused; while `async_fills` keeps orders working, an
    order identical to a working one (side, quantity, order type, session) is refused with
    DUPLICATE_ORDER_CHECK. A working order fills on its `fill_after_lookups`-th get_order_detail,
    or once `fill_after_sec` have passed on the wall clock since it was placed (None: never --
    only fill_pending() fills it); an id in `die` dies REJECTED with 0 filled instead.
    `refuse_next` [(qty or None, code)] scripts refusals. Fills at `fill_px`."""

    def __init__(self, wall):
        self.wall = wall
        self.pos = 0
        self.pending = []
        self.status = {}
        self.qty = {}
        self.placed_at = {}
        self.async_fills = False
        self.fill_px = 700.0
        self.fill_after_lookups = None
        self.fill_after_sec = None
        self.die = set()
        self.lookups = {}
        self.refuse_next = []
        self.sent = []
        self.refused = []
        self.account_v2 = MagicMock()
        self.account_v2.get_account_list.return_value.json.return_value = {
            "data": [{"account_id": "ACCT1", "account_class": "INDIVIDUAL_MARGIN"}]}
        self.account_v2.get_account_position.side_effect = lambda acct: _Resp(
            {"data": ([{"symbol": "QQQ", "quantity": str(abs(self.pos)),
                        "side": "SHORT" if self.pos < 0 else "LONG"}] if self.pos else [])})
        self.order_v3 = MagicMock()
        self.order_v3.place_order.side_effect = self._place
        self.order_v3.get_order_detail.side_effect = self._detail

    def _refuse(self, side, qty, code):
        self.refused.append((side, qty, code))
        raise RuntimeError(f"ServerException: HTTP Status: 417, Code: {code}, Msg: refused")

    def _place(self, account_id, orders):
        o = orders[0]
        side, qty, coid = o["side"], int(o["quantity"]), o["client_order_id"]
        kind = (o.get("order_type"), o.get("support_trading_session"))
        if self.refuse_next and self.refuse_next[0][0] in (None, qty):
            self._refuse(side, qty, self.refuse_next.pop(0)[1])
        if any(p["side"] == side and p["qty"] == qty and p["kind"] == kind for p in self.pending):
            self._refuse(side, qty, DUP)
        pend_buy_open = any(p["side"] == "BUY" and p["opening"] for p in self.pending)
        pend_sell_open = any(p["side"] in ("SELL", "SHORT") and p["opening"] for p in self.pending)
        reserved_sell = sum(p["qty"] for p in self.pending if p["side"] == "SELL" and not p["opening"])
        reserved_buy = sum(p["qty"] for p in self.pending if p["side"] == "BUY" and not p["opening"])
        if side == "BUY":
            if self.pos >= 0:
                opening = True
                if pend_sell_open:
                    self._refuse(side, qty, "OPENAPI_OPEN_ORDER_HAS_BOX_ORDER")
            else:
                opening = False
                if qty > -self.pos - reserved_buy:
                    self._refuse(side, qty, "OPENAPI_ORDER_CROSSES_POSITION")
        elif side == "SELL":
            if qty > self.pos - reserved_sell:
                if pend_buy_open:
                    self._refuse(side, qty, "OPENAPI_OPEN_ORDER_HAS_BOX_ORDER")
                self._refuse(side, qty, "OPENAPI_ORDER_EXCEED_POSITION")
            opening = False
        elif side == "SHORT":
            if self.pos > 0:
                self._refuse(side, qty, "OPENAPI_ORDER_SIDE_NOT_MATCH_WITH_POSITION")
            if pend_buy_open:
                self._refuse(side, qty, "OPENAPI_OPEN_ORDER_HAS_BOX_ORDER")
            opening = True
        else:
            raise AssertionError(side)
        self.sent.append((side, qty, coid))
        self.qty[coid] = qty
        self.placed_at[coid] = self.wall[0]
        if self.async_fills:
            self.pending.append({"coid": coid, "side": side, "qty": qty, "opening": opening,
                                 "kind": kind})
            self.status[coid] = "SUBMITTED"
        else:
            self.pos += qty if side == "BUY" else -qty
            self.status[coid] = "FILLED"
        return _Resp({"client_order_id": coid, "orders": [
            {"client_order_id": coid, "status": self.status[coid],
             "filled_price": f"{self.fill_px:.2f}",
             "filled_quantity": "0" if self.async_fills else str(qty)}]})

    def fill_pending(self):
        for p in self.pending:
            self.pos += p["qty"] if p["side"] == "BUY" else -p["qty"]
            self.status[p["coid"]] = "FILLED"
        self.pending = []

    def _detail(self, account_id, coid):
        self.lookups[coid] = self.lookups.get(coid, 0) + 1
        p = next((p for p in self.pending if p["coid"] == coid), None)
        due = p is not None and (
            (self.fill_after_lookups is not None and self.lookups[coid] >= self.fill_after_lookups)
            or (self.fill_after_sec is not None
                and self.wall[0] - self.placed_at[coid] >= self.fill_after_sec))
        if due:
            self.pending.remove(p)
            if coid in self.die:
                self.status[coid] = "REJECTED"
            else:
                self.pos += p["qty"] if p["side"] == "BUY" else -p["qty"]
                self.status[coid] = "FILLED"
        st = self.status.get(coid) or "REJECTED"
        item = {"client_order_id": coid, "status": st, "filled_quantity": "0"}
        if st == "FILLED":
            item.update(filled_quantity=str(self.qty.get(coid, 0)),
                        filled_price=f"{self.fill_px:.2f}")
        return _Resp({"client_order_id": coid, "orders": [item]})


def _wo_cfg(tmp_path):
    cfg = WO.load_config("__no_such_file__")
    cfg["mode"] = "PAPER"
    cfg["rails"]["session_start"] = "00:00"
    cfg["rails"]["session_end"] = "23:59"
    cfg["rails"]["max_shares_per_leg"] = 60
    cfg["rails"]["daily_loss_limit_usd"] = 400
    cfg["state_path"] = str(tmp_path / "wo_state.json")
    cfg["paper_keys_path"] = str(tmp_path / "paper_keys.json")
    cfg["live_keys_path"] = str(tmp_path / "live_keys.json")
    cfg["arm_live_file"] = str(tmp_path / "ARM_LIVE")
    cfg["kill_file"] = str(tmp_path / "WO_KILL")
    return cfg


def _qe_cfg(tmp_path, **kw):
    cfg = json.loads(json.dumps(qe.DEFAULT_CONFIG))
    cfg.update(signal_source="engine", max_shares_per_leg=60, slippage_per_share=0.0,
               daily_loss_limit_usd=400, kill_file=str(tmp_path / "KILL"),
               orb_resting={"mode": "off"})
    cfg["shares"].update({"ORB": 10, "ENGUQ": 10, "NOISE": 10})
    cfg["session"] = {"open": "09:31", "last_entry": "15:55", "flat_by": "15:59"}
    cfg.update(kw)
    return cfg


def _rows(path):
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


class Env:
    """tests/test_qqq_exec_dip_live.py's Env (copied) plus a wall clock: time.time() reads
    `wall`, which follows the New York clock tick by tick (W0 at DAY 00:00) and is advanced by
    every wait of the order path inside a tick."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.mp = tmp_path, monkeypatch
        out = tmp_path / "qqq_out"
        out.mkdir()
        self.out = out
        monkeypatch.setattr(qe, "OUT_DIR", str(out))
        for attr, fname in (("CONFIG_PATH", "config.json"), ("STATE_PATH", "state.json"),
                            ("ORDERS_CSV", "orders.csv"), ("TRADES_CSV", "trades.csv"),
                            ("BROKER_ORDERS_CSV", "broker_orders.csv"),
                            ("SERVING_LOCK", "SERVING.lock")):
            monkeypatch.setattr(qe, attr, str(out / fname))
        monkeypatch.setattr(cs, "DEFAULT_PATHS", cs._paths(home=str(tmp_path / "cs_home")))
        self.clock = [at(DAY, 9, 0)]
        monkeypatch.setattr(qe, "_now_et", lambda: self.clock[0])
        self.wall = [W0]
        monkeypatch.setattr(qe.time, "time", lambda: self.wall[0])
        monkeypatch.setattr(WO, "_sleep", lambda sec: self.wall.__setitem__(0, self.wall[0] + sec))
        self.price = 700.0
        self.px = {}
        self.marks = {"prior_close": None, "today_open": None, "today_last": None}
        monkeypatch.setattr(qe, "_exit_price_for_leg",
                            lambda leg, log=print: (self.px.get(leg, self.price), "live_stream"))
        monkeypatch.setattr(qe, "_engine_mark_price",
                            lambda leg, log=print: (self.px.get(leg, self.price), "engine_test"))
        monkeypatch.setattr(qe, "_held_session_marks",
                            lambda leg, nowdt, log=print: dict(self.marks, src="engine_1m_bar"))
        self.pushes = []
        monkeypatch.setattr(qe, "_notify", lambda msg, title, log=print, priority=None:
                            self.pushes.append({"title": title, "message": msg,
                                                "priority": priority}) or True)
        monkeypatch.setattr(qe, "_check_feed_engine", lambda state, log=print: False)
        self.events = []
        monkeypatch.setattr(qe, "_consume_engine_signals",
                            lambda state, cfg, now, log=print: self.events.pop(0) if self.events else [])
        for name in ("_maybe_run_reprice", "_maybe_read_account_equity", "_maybe_capture_broker_fills",
                     "_maybe_send_eod_summary"):
            monkeypatch.setattr(qe, name, NOOP)
        monkeypatch.setattr(qe, "_maybe_note_eod_gave_up", lambda *a, **k: False)
        monkeypatch.setattr(qe, "_build_doc", lambda cfg, state, fs, unrl, log=print: {})
        self.wo_cfg = _wo_cfg(tmp_path)
        with open(self.wo_cfg["paper_keys_path"], "w", encoding="utf-8") as f:
            json.dump({"app_key": "AK", "app_secret": "AS"}, f)
        self.fake = FakeAccount(self.wall)
        self._new_adapter()
        self.cfg = _qe_cfg(tmp_path)
        self.state = {"legs": {}, "events": [], "_px_source": "test"}
        self.lines = []
        qe._BREAKER_ADJ_CACHE["key"] = None

    def log(self, *a, **k):
        self.lines.append(" ".join(str(x) for x in a))

    def _new_adapter(self):
        self.adapter = WO.OrderAdapter(config=json.loads(json.dumps(self.wo_cfg)), log=NOOP)
        self.mp.setattr(self.adapter, "_build_client", lambda mode: self.fake)
        self.mp.setattr(qe, "_get_broker_adapter", lambda log=print: self.adapter)

    def at_wall(self, now):
        """The wall clock follows the New York clock, never backwards."""
        self.clock[0] = now
        self.wall[0] = max(self.wall[0], W0 + (now - at(DAY, 0, 0)).total_seconds())

    def tick(self, now, events=None, cfg=None):
        self.at_wall(now)
        if events:
            self.events.append(events)
        qe._BREAKER_ADJ_CACHE["key"] = None
        _cfg, self.state, _doc = qe.tick(cfg=cfg or self.cfg, state=self.state, now=now, log=self.log)
        return self.state

    def enter_dip(self, slots, day, px, when=None, cfg=None):
        self.price = self.fake.fill_px = px
        rows = [dip_entry(s, day, px) for s in slots]
        self.tick(when or at(day, 9, 35, 10), events=rows, cfg=cfg)
        return rows

    def hold_dip(self, slots, day=DAY, px=700.0):
        rows = self.enter_dip(slots, day, px)
        self.tick(at(day, 15, 59, 5))
        for s in slots:
            assert self.state["legs"][f"DIP_{s}"]["hold"]["flat_by_day"] == ds(day)
        return rows

    def lot(self, leg):
        return self.state["legs"][leg]

    def books(self):
        return {leg: p["qty"] for leg, p in (self.adapter._state.get("broker_sent_positions") or {}).items()}

    def broker_rows(self):
        return _rows(qe.BROKER_ORDERS_CSV)

    def sent(self, start=0):
        return [(s, q) for s, q, _c in self.fake.sent[start:]]

    def ids(self, start=0):
        return [c for _s, _q, c in self.fake.sent[start:]]

    def alarms(self, start=0):
        """Every push (from the `start`-th on) that is not a plain fill note."""
        return [p for p in self.pushes[start:] if not p["title"].startswith("QQQ fill")]

    def texts(self):
        return [ev["text"] for ev in self.state.get("events") or []]

    def next_day_open(self, px=698.0):
        self.marks.update(prior_close=700.0, today_open=px, today_last=px)
        self.price = self.fake.fill_px = px


@pytest.fixture(autouse=True)
def _fresh_tick_budget():
    qe._DUP_WAIT_TICK.update(key=None, wall0=None, timed_out=False)
    yield
    qe._DUP_WAIT_TICK.update(key=None, wall0=None, timed_out=False)


@pytest.fixture
def env(tmp_path, monkeypatch):
    return Env(tmp_path, monkeypatch)


def _close_id(leg, row):
    return qe._broker_signal_id(leg, None, "CLOSE", trade_id=row["trade_id"])


def entry(engine_leg, day, hh, mm, side, px, size=1.0):
    ref = _ref(day, hh, mm)
    return {"leg": engine_leg, "event": "ENTRY", "side": side, "ref_time": ref, "ref_price": px,
            "bar_source": "webull", "trade_id": T.make(engine_leg, ref, side), "size": str(size),
            "keel_size": "", "reason": ""}


NOISES = (("NOISE_382", "NOISE"), ("NOISE_555", "NOISE555"), ("NOISE_545", "NOISE545"))


def three_noise(e, side="long", px=700.0, sizes=(1.0, 0.4, 1.4)):
    e.price = e.fake.fill_px = px
    rows = [entry(eng, DAY, 10, 45, side, px, size=s) for (eng, _leg), s in zip(NOISES, sizes)]
    e.tick(at(DAY, 10, 50, 1), events=rows)
    return rows


def _combined_ids(rows):
    return {r["combined_id"] for r in rows}


# -- the 12-09 case: three NOISE legs, one signal -------------------------------------------------

def test_three_noise_legs_enter_and_exit_as_one_order_each_way(env):
    e = env
    rows = three_noise(e)
    shares = {leg: e.lot(leg)["shares_total"] for _eng, leg in NOISES}
    total = sum(shares.values())
    assert e.sent() == [("BUY", total)], "ONE order for the three legs"
    combo = e.ids()[0]
    assert combo.startswith(WO.COMBINED_ID_PREFIX) and len(combo) == 32
    opens = [r for r in e.broker_rows() if r["intent"] == "OPEN"]
    assert [r["leg"] for r in opens] == [leg for _eng, leg in NOISES]
    for r, (eng, leg), row in zip(opens, NOISES, rows):
        assert r["signal_id"] == qe._broker_signal_id(leg, None, "OPEN", trade_id=row["trade_id"])
        assert r["client_order_id"] == r["signal_id"], "each leg keeps its own id"
        assert (r["outcome"], r["ok"], r["combined_id"]) == ("OK", "True", combo)
        assert int(r["shares"]) == shares[leg]
    assert e.books() == shares
    assert e.fake.pos == total and e.adapter.reconcile()["ok"] is True
    # fill capture (the real one, one Webull call a tick) prices each row at the one fill
    for i in range(3):
        e.wall[0] += qe.BROKER_FILL_CAPTURE_FIRST_DELAY_SEC + 1
        _REAL_CAPTURE(e.state, e.cfg, at(DAY, 10, 50, 5 + 5 * i), True, log=NOOP)
    assert [float(r["broker_fill_px"]) for r in e.broker_rows() if r["intent"] == "OPEN"] == [700.0] * 3
    # the exit, one signal again: ONE sell
    e.price = e.fake.fill_px = 701.0
    start = len(e.fake.sent)
    e.tick(at(DAY, 11, 30, 1), events=[an_exit(row, DAY, 11, 30, 701.0) for row in rows])
    assert e.sent(start) == [("SELL", total)]
    closes = [r for r in e.broker_rows() if r["intent"] == "CLOSE"]
    assert [(r["leg"], r["outcome"]) for r in closes] == [(leg, "OK") for _eng, leg in NOISES]
    assert len(_combined_ids(closes)) == 1 and _combined_ids(closes) != {""}
    assert e.books() == {leg: 0 for _eng, leg in NOISES} and e.fake.pos == 0
    assert e.state["legs"] == {} and e.state.get("_broker_resend", {}) == {}
    assert e.adapter.reconcile()["ok"] is True
    assert e.alarms() == []


def test_the_switch_off_is_one_order_a_leg(env):
    e = env
    e.cfg["combined_orders"] = False
    three_noise(e)
    assert len(e.fake.sent) == 3 and not any(c.startswith("qc") for c in e.ids())
    assert _combined_ids(e.broker_rows()) == {""}


def test_opposite_directions_in_one_tick_are_never_netted(env):
    e = env
    e.price = e.fake.fill_px = 700.0
    rows = [entry("NOISE_382", DAY, 10, 45, "long", 700.0),
            entry("NOISE_555", DAY, 10, 45, "short", 700.0)]
    e.tick(at(DAY, 10, 50, 1), events=rows)
    assert e.fake.refused == [] and len(e.fake.sent) == 2, "two orders, one per direction"
    assert [s for s, _q in e.sent()] == ["BUY", "SELL"] and not any(c.startswith("qc") for c in e.ids())
    assert _combined_ids(e.broker_rows()) == {""}


def test_seven_dip_buys_in_one_tick_are_one_order_of_42(env):
    e = env
    e.enter_dip(SLOTS, DAY, 700.0)
    assert e.sent() == [("BUY", 42)] and e.fake.refused == []
    assert set(e.state["legs"]) == set(DIP)
    assert e.books() == {leg: 6 for leg in DIP}
    rows = e.broker_rows()
    assert len(rows) == 7 and len(_combined_ids(rows)) == 1 and all(r["outcome"] == "OK" for r in rows)
    assert len({r["signal_id"] for r in rows}) == 7


def test_a_refused_combined_close_leaves_every_leg_in_close_retry(env):
    e = env
    rows = three_noise(e)
    total = e.fake.pos
    held = e.books()
    e.fake.refuse_next = [(total, "OPENAPI_TEST_REFUSAL")]
    start = len(e.fake.sent)
    e.tick(at(DAY, 11, 30, 1), events=[an_exit(row, DAY, 11, 30, 700.0) for row in rows])
    closes = [r for r in e.broker_rows() if r["intent"] == "CLOSE"]
    assert [(r["leg"], r["outcome"]) for r in closes] == [(leg, "REFUSED") for _eng, leg in NOISES]
    q = e.state.get("_broker_resend") or {}
    keys = sorted(k for k in q if k.endswith(":CLOSE") or ":CLOSE:" in k)
    assert len(keys) == 3 and all(q[k]["why"] == "close_retry" for k in keys)
    assert e.fake.pos == total and e.books() == held, "nothing sold, every leg still held"
    # the queue re-sends each leg alone (its own R1 id) until Webull is flat
    for i in range(12):
        e.tick(at(DAY, 11, 30, 10 + 5 * i))
        if e.fake.pos == 0:
            break
    assert e.fake.pos == 0 and all(b == 0 for b in e.books().values())
    assert all(c.endswith("R1") for c in e.ids(start + 1))


def test_an_unknown_combined_send_is_unknown_for_every_leg(env, monkeypatch):
    e = env
    e.fake.refuse_next = []
    real_place = e.fake._place

    def timeout_place(account_id, orders):
        real_place(account_id, orders)            # Webull took it ...
        raise RuntimeError("Read timed out")       # ... but the answer never came back
    e.fake.order_v3.place_order.side_effect = timeout_place
    e.fake.async_fills = True                      # and its own record stays unreadable a while
    monkeypatch.setattr(e.fake, "_detail", lambda acct, coid: (_ for _ in ()).throw(
        RuntimeError("ORDER_NOT_FOUND")))
    e.fake.order_v3.get_order_detail.side_effect = e.fake._detail
    three_noise(e)
    opens = [r for r in e.broker_rows() if r["intent"] == "OPEN"]
    assert [r["outcome"] for r in opens] == ["UNKNOWN"] * 3
    assert len(_combined_ids(opens)) == 1 and _combined_ids(opens) != {""}
    parts = e.adapter._state["order_parts"]
    assert all(parts[r["client_order_id"]]["pending"] for r in opens)
    assert len(e.fake.sent) == 1, "never re-sent while the outcome is unknown"


def test_a_total_through_zero_goes_one_order_at_a_time(env):
    e = env
    e.price = e.fake.fill_px = 700.0
    rows = [entry("NOISE_382", DAY, 10, 45, "long", 700.0),
            entry("NOISE_555", DAY, 10, 45, "long", 700.0, size=0.4)]
    e.tick(at(DAY, 10, 50, 1), events=rows)
    held = e.fake.pos
    start = len(e.fake.sent)
    # both sell out and NOISE545 opens a short in the same pass: SELL-direction through zero
    e.tick(at(DAY, 11, 30, 1), events=[an_exit(rows[0], DAY, 11, 30, 700.0),
                                       an_exit(rows[1], DAY, 11, 30, 700.0),
                                       entry("NOISE_545", DAY, 11, 30, "short", 700.0)])
    assert [s for s, _q in e.sent(start)] == ["SELL", "SELL", "SHORT"]
    assert not any(c.startswith("qc") for c in e.ids(start)) and e.fake.refused == []
    assert e.fake.pos == -e.lot("NOISE545")["shares_total"] and held > 0


def test_held_sends_still_go_when_the_routing_pass_raises(env, monkeypatch):
    e = env
    real = qe._route_engine_events

    def boom(state, cfg, events, *a, **k):
        real(state, cfg, events, *a, **k)
        raise RuntimeError("late routing failure")
    monkeypatch.setattr(qe, "_route_engine_events", boom)
    with pytest.raises(RuntimeError):
        three_noise(e)
    assert len(e.fake.sent) == 1 and e.ids()[0].startswith("qc")
    assert len([r for r in e.broker_rows() if r["outcome"] == "OK"]) == 3


def test_send_runs_cut_on_direction_and_repeat_leg():
    it = lambda leg, side, intent: {"leg": leg, "side": side, "intent": intent}  # noqa: E731
    runs = qe._send_runs([it("A", "long", "OPEN"), it("B", "long", "OPEN"),
                          it("C", "short", "OPEN"), it("D", "long", "CLOSE"),
                          it("A", "long", "CLOSE"), it("E", "short", "CLOSE"),
                          it("A", "long", "OPEN")])
    assert [(r["dir"], [x["leg"] for x in r["items"]]) for r in runs] == [
        ("BUY", ["A", "B"]), ("SELL", ["C", "D", "A"]), ("BUY", ["E", "A"])]


def test_a_send_that_cannot_wait_flushes_the_held_ones_first(env):
    e = env
    e.price = e.fake.fill_px = 700.0
    with qe._combined_send_batch(e.state, log=e.log):
        qe._mirror_to_broker(e.state, leg="NOISE", side="long", shares=10, shadow_px=700.0,
                             intent="OPEN", trade_id="NOISE_382-20261013T144500Z-L",
                             nowdt=at(DAY, 10, 50, 1), log=e.log)
        qe._mirror_to_broker(e.state, leg="NOISE555", side="long", shares=4, shadow_px=700.0,
                             intent="OPEN", trade_id="NOISE_555-20261013T144500Z-L",
                             nowdt=at(DAY, 10, 50, 1), log=e.log)
        assert e.fake.sent == []                                  # held
        qe._mirror_to_broker(e.state, leg="NOISE545", side="long", shares=6, shadow_px=700.0,
                             intent="OPEN", trade_id="NOISE_545-20261013T144500Z-L",
                             nowdt=at(DAY, 10, 50, 1), log=e.log, requeue=False)
        assert e.sent() == [("BUY", 14), ("BUY", 6)]               # the held two first, as one
    assert e.sent() == [("BUY", 14), ("BUY", 6)]


def test_the_total_cap_room_counts_held_opens(env):
    e = env
    with qe._combined_send_batch(e.state, log=e.log):
        before = qe._broker_total_room()
        qe._mirror_to_broker(e.state, leg="NOISE", side="long", shares=10, shadow_px=700.0,
                             intent="OPEN", trade_id="NOISE_382-20261013T144500Z-L",
                             nowdt=at(DAY, 10, 50, 1), log=e.log)
        after = qe._broker_total_room()
    assert after[0] == before[0] - 10 and after[1] == before[1] + 10


# -- board 203 (2026-12-18, OWNER: orders inside 1 second): the flatten and the stop watch --------

def test_the_end_of_day_flatten_is_one_order(env):
    e = env
    three_noise(e)
    total, start = e.fake.pos, len(e.fake.sent)
    e.tick(at(DAY, 15, 59, 0))
    assert e.sent(start) == [("SELL", total)]
    closes = [r for r in e.broker_rows() if r["intent"] == "CLOSE"]
    assert [r["leg"] for r in closes] == [leg for _eng, leg in NOISES]
    assert len(_combined_ids(closes)) == 1 and e.fake.pos == 0 and e.state["legs"] == {}


def _stopped(e, side="long", stop=690.0):
    """three_noise with the engine's stop on each ENTRY row, then one live print on it."""
    import zoneinfo
    from api import order_speed
    e.price = e.fake.fill_px = 700.0
    rows = [dict(entry(eng, DAY, 10, 45, side, 700.0), stop_px=stop) for eng, _leg in NOISES]
    e.tick(at(DAY, 10, 50, 1), events=rows)
    armed = qe._STOP_WATCH.armed()
    bar_after = datetime(*DAY, 10, 50, tzinfo=zoneinfo.ZoneInfo("America/New_York")).timestamp()
    assert set(armed) == {leg for _e, leg in NOISES}
    assert {i["from_epoch"] for i in armed.values()} == {bar_after}
    e.mp.setattr(qe._STOP_WATCH, "_clock", lambda: bar_after + 60)
    e.mp.setattr(qe._STOP_WATCH, "on_hit", None)
    assert order_speed.BAR_S == 300
    return rows, bar_after + 60


def test_a_touched_stop_is_one_order_now_and_the_engine_exit_sends_nothing(env):
    e = env
    rows, t = _stopped(e)
    total, start = e.fake.pos, len(e.fake.sent)
    e.tick(at(DAY, 10, 51, 0))
    assert len(e.fake.sent) == start
    assert len(qe._STOP_WATCH.on_print(689.98, t, 689.97, 689.99, t)) == 3
    e.price = e.fake.fill_px = 689.95
    e.tick(at(DAY, 10, 51, 1))
    assert e.sent(start) == [("SELL", total)] and e.fake.pos == 0
    assert all(e.lot(leg)["broker_closed"]["ok"] is True for _e, leg in NOISES), "the book waits"
    closes = [r for r in e.broker_rows() if r["intent"] == "CLOSE"]
    assert [r["signal_id"] for r in closes] == [_close_id(leg, row) for (_e, leg), row in zip(NOISES, rows)]
    # nothing more while the bar runs, nor when the engine's own exits arrive
    qe._STOP_WATCH.on_print(680.0, t, 680.0, 680.1, t)
    e.tick(at(DAY, 10, 51, 6))
    e.tick(at(DAY, 10, 55, 1), events=[an_exit(r, DAY, 10, 50, 690.0) for r in rows])
    assert len(e.fake.sent) == start + 1 and e.state["legs"] == {} and e.fake.pos == 0
    assert e.adapter.reconcile()["ok"] is True and e.alarms() == []


def test_a_stop_close_webull_refuses_stays_with_the_old_path(env):
    e = env
    rows, t = _stopped(e)
    total = e.fake.pos
    e.fake.refuse_next = [(total, "OPENAPI_TEST_REFUSAL")]
    qe._STOP_WATCH.on_print(689.98, t, 689.97, 689.99, t)
    e.tick(at(DAY, 10, 51, 1))
    assert all(e.lot(leg)["broker_closed"]["ok"] is False for _e, leg in NOISES)
    for s in range(6, 59, 5):
        e.tick(at(DAY, 10, 51, s))
    e.tick(at(DAY, 10, 55, 1), events=[an_exit(r, DAY, 10, 50, 690.0) for r in rows])
    for s in range(6, 59, 5):
        e.tick(at(DAY, 10, 55, s))
    assert e.fake.pos == 0 and e.state["legs"] == {}, "sold once, never twice"
    sells = sum(int(q) for side, q in e.sent(0) if side == "SELL")
    assert sells == total, "the engine's exits added no second sell"
    refused = [r for r in e.broker_rows() if r["intent"] == "CLOSE" and "REFUS" in str(r).upper()]
    assert len(refused) <= 3, "the stored refusal is not written again at the exit"
    assert e.books() == {leg: 0 for _e, leg in NOISES}


def test_a_stop_close_that_cannot_be_sent_does_not_spin(env):
    e = env
    _rows_, t = _stopped(e)
    e.state["_broker_resend"] = {"x:" + leg: {"leg": leg, "intent": "HOLD", "first_at": 0}
                                 for _e, leg in NOISES}
    woken = []
    e.mp.setattr(qe._STOP_WATCH, "on_hit", woken.append)
    start = len(e.fake.sent)
    for _ in range(10):
        qe._STOP_WATCH.on_print(689.0, t, 689.0, 689.1, t)
        qe._stop_watch_step(e.state, e.cfg, at(DAY, 10, 51, 1), log=e.log)
        qe._stop_watch_arm(e.state, e.cfg, at(DAY, 10, 51, 1), True)
    assert len(woken) == 1 and len(e.fake.sent) == start


def test_the_stop_watch_never_acts_on_live_money_or_when_switched_off(env, monkeypatch):
    e = env
    _rows_, t = _stopped(e)
    start = len(e.fake.sent)
    monkeypatch.setattr(e.adapter, "effective_mode", lambda: ("LIVE", "test"))
    qe._STOP_WATCH.on_print(689.0, t, 689.0, 689.1, t)
    qe._stop_watch_step(e.state, e.cfg, at(DAY, 10, 51, 1), log=e.log)
    assert len(e.fake.sent) == start
    qe._stop_watch_arm(e.state, dict(e.cfg, stop_watch=False), at(DAY, 10, 51, 1), True)
    assert qe._STOP_WATCH.armed() == {}


def test_slow_reads_stand_aside_while_an_order_may_be_due(env, monkeypatch):
    e, ran = env, []
    for name in ("_run_broker_housekeeping", "_maybe_capture_broker_fills",
                 "_maybe_read_account_equity", "_maybe_run_reprice"):
        monkeypatch.setattr(qe, name, lambda *a, _n=name, **k: ran.append(_n))
    now = at(DAY, 10, 50, 1)
    qe.tick(cfg=e.cfg, state=e.state, now=now, quiet=lambda: True, log=e.log)
    assert ran == []
    qe.tick(cfg=e.cfg, state=e.state, now=now, quiet=lambda: False, log=e.log)
    assert len(ran) == 4


# -- board 460 (2026-12-31): the late-order note, proven on a whole made-up tick -------------------

@pytest.mark.parametrize("hh,mm,ss,late", [(9, 50, 12, True), (9, 45, 1, False)])
def test_an_orb_entry_sent_a_bar_late_reaches_the_phone(env, monkeypatch, hh, mm, ss, late):
    """November's fault: ORB's 09:40 bar (closed 09:45:00) sent at 09:50:12, 312 s late."""
    e = env
    monkeypatch.setattr(qe, "_late_alerted", set())
    # this file's clock carries no time zone, the live one does: without one the age of the bar cannot
    # be computed ("latency calc failed") and no note goes out, so the order row gets the live kind
    import zoneinfo
    real, ny = qe._record_order, zoneinfo.ZoneInfo("America/New_York")

    def record(*a, **k):
        with monkeypatch.context() as m:
            m.setattr(qe, "_now_et", lambda: e.clock[0].replace(tzinfo=ny))
            return real(*a, **k)

    monkeypatch.setattr(qe, "_record_order", record)
    e.price = e.fake.fill_px = 700.0
    e.tick(at(DAY, hh, mm, ss), events=[orb_entry(DAY, 9, 40, "long", 700.0)])
    assert e.sent() == [("BUY", 10)], "late or not, the order goes out"
    notes = [p for p in e.pushes if p["title"].startswith("Late order: ORB")]
    assert len(notes) == (1 if late else 0)
    if late:
        assert "312 s after its bar closed" in notes[0]["message"]
