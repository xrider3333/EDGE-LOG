"""A stand-in Webull behind the REAL OrderAdapter, for PICK6 #511 days on a fake clock."""
import datetime as dt
import json
import os
import threading
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from api import eodrev_exec as ex
from api import webull_orders as wo

ET = ZoneInfo("America/New_York")
DAY = dt.date(2026, 11, 16)
NAMES = {"L1": "AAPL", "L2": "MSFT", "L3": "NVDA", "S1": "JPM", "S2": "XOM", "S3": "LLY"}


class Died(BaseException):
    """The process is gone (nothing in the program may catch it)."""


class Refused(Exception):
    http_status = 417


class Webull:
    """send[x]: ok | refused | lost (taken, the answer never comes) | gone (never arrived), for x
    like 'L1-O'. fill[x]: shares it fills (default all); the rest keeps working. dark(hhmmss):
    lookups give nothing at that moment. no_price: fills carry no price.
    no_count: Webull's record says no number of shares.
    send 'dies taken' / 'dies gone': the program dies inside that send, once.
    late_fill[x]: hhmmss at which an order with an ACCEPTED cancel fills whole after all."""
    def __init__(self, clock, send=None, fill=None, dark=None, cancel_ok=True, no_price=False,
                 no_count=False, late_fill=None):
        self.clock, self.send, self.fill = clock, send or {}, fill or {}
        self.dark, self.cancel_ok, self.no_price = dark or (lambda t: False), cancel_ok, no_price
        self.no_count, self.late_fill = no_count, late_fill or {}
        self.orders, self.taken, self.lock = {}, [], threading.Lock()
        self.order_v3 = self.account_v2 = self

    def _t(self):
        return self.clock["t"].strftime("%H:%M:%S")

    def get_account_list(self):
        return {"data": [{"account_id": "A", "account_class": "INDIVIDUAL_MARGIN"}]}

    def place_order(self, acct, orders):
        o = orders[0]
        x = "-".join(o["client_order_id"].split("-")[-2:])
        how = self.send.get(x, "ok")
        if how == "dies gone":
            self.send = dict(self.send, **{x: "ok"})
            raise Died()
        if how == "refused":
            raise Refused("HTTP Status: 417 refused")
        if how == "gone":
            raise TimeoutError("connect timed out")
        q = int(o["quantity"])
        with self.lock:
            f = min(q, self.fill.get(x, q))
            self.taken.append((self._t(), x, o["side"], q))
            self.orders[o["client_order_id"]] = {"sym": o["symbol"], "side": o["side"], "qty": q, "filled": f,
                                                 "status": "FILLED" if f == q else "PARTIAL_FILLED" if f else "SUBMITTED"}
        if how == "dies taken":
            raise Died()
        if how == "lost":
            raise TimeoutError("read timed out")
        return {"client_order_id": o["client_order_id"]}

    def get_order_detail(self, acct, coid):
        if self.dark(self._t()):
            raise TimeoutError("read timed out")
        o = self.orders.get(coid)
        if o and self._t() >= o.get("late", "99"):
            o.update(status="FILLED", filled=o["qty"])
        if o is None:
            raise Exception("HTTP Status: 404 ORDER_NOT_FOUND")
        return {"orders": [{"client_order_id": coid, "status": o["status"], "filled_quantity": None if self.no_count else str(o["filled"]),
                            "filled_price": None if self.no_price else "100.0"}]}

    def cancel_order(self, acct, coid):
        if self.dark(self._t()) or not self.cancel_ok:
            raise TimeoutError("read timed out")
        o = self.orders.get(coid)
        x = "-".join(coid.split("-")[-2:])
        if o and x in self.late_fill:
            o.setdefault("late", self.late_fill[x])
        elif o and o["status"] in ("SUBMITTED", "PARTIAL_FILLED"):
            o["status"] = "CANCELLED"
        return {}

    def get_account_position(self, acct):
        if self.dark(self._t()):
            raise TimeoutError("read timed out")
        return [{"symbol": s, "quantity": q} for s, q in self.held().items()]

    def held(self):
        h = {}
        for o in self.orders.values():
            h[o["sym"]] = h.get(o["sym"], 0) + o["filled"] * (1 if o["side"] == "BUY" else -1)
        return {s: q for s, q in h.items() if q}


def adapter(tmp, monkeypatch, client):
    cfg = wo.load_config("__no_such_file__")
    cfg["mode"] = "PAPER"
    cfg["rails"].update(session_start="00:00", session_end="23:59", max_shares_per_leg=2000,
                        max_total_position_shares=100000, one_open_position_per_leg=True, daily_loss_limit_usd=0)
    for k in ("state_path", "paper_keys_path", "live_keys_path", "arm_live_file", "kill_file"):
        cfg[k] = os.path.join(str(tmp), k)
    with open(cfg["paper_keys_path"], "w") as f:
        json.dump({"app_key": "AK", "app_secret": "AS"}, f)
    ad = wo.OrderAdapter(config=cfg, log=lambda *a, **k: None)
    monkeypatch.setattr(ad, "_build_client", lambda mode: client)
    return ad


def signal_file(tmp, day=DAY):
    s = {"date": day.isoformat(), "asof_et": "15:20:00", "status": "OK", "k": 3, "panel_date": "2026-11-13",
         "long": [{"sym": n, "px": p, "exch": "X"} for n, p in (("AAPL", 230.0), ("MSFT", 410.0), ("NVDA", 140.0))],
         "short": [{"sym": n, "px": p, "exch": "X"} for n, p in (("JPM", 250.0), ("XOM", 115.0), ("LLY", 800.0))]}
    with open(os.path.join(str(tmp), f"signal_{day}.json"), "w") as f:
        json.dump(s, f)
    with open(os.path.join(str(tmp), "config.json"), "w") as f:
        json.dump({"require_probe_ok": False}, f)


def quiet(monkeypatch):
    """No real waiting; the adapter's own look after a lost answer runs out (25 s read time-out > its 15 s)."""
    monkeypatch.setattr(wo, "SEND_LOOKUP_BUDGET_SEC", 0.0)
    monkeypatch.setattr(ex, "LOOKUP_PAUSE_S", 0)
    monkeypatch.setattr(ex, "CONFIRM_PAUSE_S", 0)
    monkeypatch.setattr(ex, "_last_price", lambda sym, log=print: 100.0)


def day(tmp, monkeypatch, wb, clock, start=None, resume=False, die=False):
    """One start of the program. die=True: it dies with all six orders out, nothing written after."""
    if start:
        clock["t"] = start
    notes = []
    monkeypatch.setattr(ex, "_sleep_until", lambda t, now_fn, log: clock.update(t=max(clock["t"], t)))
    with monkeypatch.context() as m:
        if die:
            orig = ex._open_all

            def out_and_dead(*a):
                orig(*a)
                raise Died()
            m.setattr(ex, "_open_all", out_and_dead)
        rec = None
        try:
            rec = (ex.resume_only if resume else ex.run_day)(
                ex.paths(str(tmp)), now_fn=lambda: clock["t"], adapter=adapter(tmp, monkeypatch, wb),
                log=lambda *a: None, notify=lambda t, **k: notes.append(t))
        except Died:
            pass
    return rec, notes


def at(hhmmss, d=DAY):
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return dt.datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)
