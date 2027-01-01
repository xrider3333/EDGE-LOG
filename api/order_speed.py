"""Orders inside 1 second (board 203, OWNER 2026-12-18: "anything over 1 second on orders is
unacceptable"). The pure half of three api/qqq_exec.py pieces; no network, no broker, no files.

1. QUIET MOMENTS (near_order_moment). The executor's slow reads (reconcile, fill capture,
   account equity, the re-price) share its one thread with the order path. They stand aside from
   QUIET_BEFORE_S before to QUIET_AFTER_S after each moment an order can be due: every 5-minute
   bar close and the day's flat_by.

2. FLAT_BY WAKE (flat_by_wall). The end-of-day flatten used to wait for whichever 5 s tick came
   next after 15:59:00 (12-01..12-18: 1.8 to 5.4 s late). The wait between ticks now ends at
   flat_by itself.

3. STOP WATCH (StopWatch). ORB's and NOISE's protective stops (and ORB's breakeven and 5R target)
   are intrabar in the backtest: a touch fills AT the level. Live, the engine saw the touch only
   when the 5-minute bar closed -- up to 5 minutes late. The live QQQ prints are now checked
   against each open lot's level as they arrive; a touch wakes the executor, which sends that
   leg's close at once. The book's lot still waits for the engine's own EXIT row, which then
   sends nothing (lot["broker_closed"], the rule the resting ORB stop already uses).

   THE BACKTEST'S RULES: a level is live from the bar AFTER the entry bar (entry_ref_time + one
   5m bar), a long's stop is touched by a print at or below it, its target by one at or above it
   (a short's mirrored), the stop is judged first.

   ONE ODD PRINT IS NOT A TOUCH: the print must be a regular-session one, stamped within
   PRINT_MAX_AGE_S of now, and confirmed -- by a fresh, sane quote (the best bid for a long, ask
   for a short, within CONFIRM_TOL of the level), or, when that quote does not clearly say
   otherwise (over DISAGREE_TOL away), by a second touching print within CONFIRM_WINDOW_S. An
   unconfirmed touch is left to the engine at the bar's close, as before.

   A TOUCH IS HANDED OVER ONCE: after take() the trade is not watched again for COOLDOWN_S, so a
   touch nothing could be sent for (a queued re-send) cannot wake the executor print after
   print."""
import threading
import time
from datetime import datetime, timedelta

BAR_S = 300
QUIET_BEFORE_S = 8.0
QUIET_AFTER_S = 2.5
PRINT_MAX_AGE_S = 3.0
CONFIRM_TOL = 0.05
CONFIRM_WINDOW_S = 2.0
DISAGREE_TOL = 0.25
QUOTE_MAX_AGE_S = 3.0
QUOTE_MAX_SPREAD = 0.50
COOLDOWN_S = 5.0


def near_order_moment(wall, flat_wall=None, before=QUIET_BEFORE_S, after=QUIET_AFTER_S):
    """True from `before` s ahead of a 5m close (or of flat_by) to `after` s past it."""
    pos = float(wall) % BAR_S
    if pos < after or pos >= BAR_S - before:
        return True
    return flat_wall is not None and -before <= float(wall) - float(flat_wall) < after


def flat_by_wall(now_et, flat_by):
    """Epoch seconds of today's flat_by ("15:59") on now_et's own clock, else None."""
    try:
        h, m = str(flat_by).split(":")
        return now_et.replace(hour=int(h), minute=int(m), second=0, microsecond=0).timestamp()
    except Exception:
        return None


def _num(x):
    try:
        x = float(x)
        return x if x == x and x > 0 else None
    except (TypeError, ValueError):
        return None


def watch_item(leg, lot):
    """{leg, trade_id, long, stop, target, from_epoch} for one open lot, or None when there is
    nothing to watch (no level, no entry bar, already closed at the broker)."""
    try:
        if not lot or lot.get("broker_closed") or not lot.get("trade_id"):
            return None
        lv = lot.get("levels") or {}
        stop = _num(lv.get("stop_px"))
        stop = stop if stop is not None else _num(lot.get("entry_stop_px"))
        if stop is None or not lot.get("entry_ref_time"):
            return None
        ref = datetime.fromisoformat(str(lot["entry_ref_time"]))
        if ref.tzinfo is None:
            return None
        return {"leg": leg, "trade_id": lot["trade_id"], "long": lot.get("side") == "long",
                "stop": stop, "target": _num(lv.get("target_px")),
                "from_epoch": (ref + timedelta(seconds=BAR_S)).timestamp()}
    except Exception:
        return None


def touched(item, price):
    """"stop" / "target" / None for one print."""
    if item["long"]:
        if price <= item["stop"]:
            return "stop"
        return "target" if item["target"] is not None and price >= item["target"] else None
    if price >= item["stop"]:
        return "stop"
    return "target" if item["target"] is not None and price <= item["target"] else None


def _quote_short_of(item, kind, bid, ask, quote_epoch, now):
    """Dollars the quote still is from the level on the side this close trades on (a long sells at
    the bid); <= 0 = at or through it. None when the quote is missing, crossed, wide or old."""
    bid, ask = _num(bid), _num(ask)
    if bid is None or ask is None or not 0 <= ask - bid <= QUOTE_MAX_SPREAD \
            or quote_epoch is None or abs(now - quote_epoch) > QUOTE_MAX_AGE_S:
        return None
    if item["long"]:
        return bid - item["stop"] if kind == "stop" else item["target"] - bid
    return item["stop"] - ask if kind == "stop" else ask - item["target"]


class StopWatch:
    """The executor thread sets the open lots' levels (arm); the stream's thread feeds prints
    (on_print); the executor thread collects the touches (take)."""

    def __init__(self, on_hit=None, clock=time.time):
        self._lock = threading.Lock()
        self._items, self._hits, self._first, self._cool = {}, {}, {}, {}
        self.on_hit, self._clock = on_hit, clock

    def arm(self, items):
        items = {i["leg"]: i for i in items if i}
        with self._lock:
            self._items = items
            self._first = {k: v for k, v in self._first.items() if k in items}
            self._hits = {k: v for k, v in self._hits.items()
                          if k in items and items[k]["trade_id"] == v["trade_id"]}

    def on_print(self, price, epoch, bid=None, ask=None, quote_epoch=None):
        """One regular-session QQQ print. Returns the legs newly touched."""
        new = []
        now = self._clock()
        if price is None or epoch is None or abs(now - epoch) > PRINT_MAX_AGE_S:
            return new
        with self._lock:
            for leg, it in self._items.items():
                if leg in self._hits or epoch < it["from_epoch"] \
                        or now < self._cool.get((leg, it["trade_id"]), 0.0):
                    continue
                kind = touched(it, price)
                if kind is None:
                    continue
                key = (it["trade_id"], kind)
                seen = self._first.get(leg)
                again = seen is not None and seen[0] == key and now - seen[1] <= CONFIRM_WINDOW_S
                off = _quote_short_of(it, kind, bid, ask, quote_epoch, now)
                if not (off is not None and off <= CONFIRM_TOL + 1e-9) \
                        and not (again and (off is None or off <= DISAGREE_TOL)):
                    self._first[leg] = (key, now)
                    continue
                self._hits[leg] = {"leg": leg, "trade_id": it["trade_id"], "kind": kind,
                                   "level": it["stop"] if kind == "stop" else it["target"],
                                   "px": float(price), "print_epoch": float(epoch), "at": now}
                new.append(leg)
        if new and self.on_hit is not None:
            self.on_hit(new)
        return new

    def force(self, leg, kind, level):
        """A close without a touch (the real-money copy, no prices): goes the way of every other touch."""
        now = self._clock()
        with self._lock:
            it = self._items.get(leg)
            if it is None or leg in self._hits or now < self._cool.get((leg, it["trade_id"]), 0.0):
                return False
            self._hits[leg] = {"leg": leg, "trade_id": it["trade_id"], "kind": kind, "level": float(level),
                               "px": float(level), "print_epoch": now, "at": now}
        return True

    def take(self):
        """The touches since the last call (each once)."""
        with self._lock:
            hits, self._hits = list(self._hits.values()), {}
            now = self._clock()
            self._cool = {k: v for k, v in self._cool.items() if v > now}
            for h in hits:
                self._items.pop(h["leg"], None)      # re-armed by the next arm()
                self._cool[(h["leg"], h["trade_id"])] = now + COOLDOWN_S
        return hits

    def armed(self):
        with self._lock:
            return dict(self._items)
