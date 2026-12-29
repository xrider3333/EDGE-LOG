"""tools/nt_stranded_guard.py -- a demo position no running strategy owns: phone within a minute, then protect it.

Owner GO 11-10 after the 11-04 loss: NinjaTrader lost its Simulation connection at 12:31 MST, disabled both
strategies, and their open trades sat with no strategy and no stop - ENGU-Q 1 NQ (-6,915) and NOISE 11 MNQ
(-38,978) took the demo from 51,038 to 790. nt_recover.ps1 correctly refused to enable a strategy over a
position it does not own ('HELD BACK for a person'), but nobody was told and nothing protected the trade.

Each pass (tools/nt_conn_poll.ps1 runs it every 20 s):
  stranded   a DEMO7240108 position whose leg's strategy is not Realtime, or is Realtime but says Flat
             (MNQ -> EdgeLogNOISE, NQ -> EdgeLogENGUQ1m)
  push       once it has been stranded STRANDED_SEC (40 s): one high-priority phone note + PAPER-NT8 inbox post
  protect    price from the NT 10s capture (NQ_10s.csv, <= 3 min old) is PROTECT_PTS against the entry
             -> flatten the demo account
  close      the last 5 min before the cash close on a trading day (New York time, half days too; 13:55-14:00 MST in
             winter, 12:55-13:00 MST in summer) -> flatten the demo account
  NOISE      its own trade, NOISE not running, in the last minute before the cash close -> sold also with its stop
             still working (board 347 b). Only NOISE, only when it is the one open trade; see noise_refusal()
  no stop    a strategy runs its trade without a working stop for NOSTOP_SEC (6 min) -> one phone note, nothing else
  refused    after two refused closes: one note, then again only when prices are back (pause, limit per hour);
             a close refused in the close window stays due until five minutes before the futures market shuts
The bridge can only flatten a whole account (POST /flatten), so protect/close fire only when EVERY open demo
position is stranded - a leg its strategy still manages is never closed under it; then the push says so.

Never any account but DEMO7240108 (1810769 is refused at the bridge too). Never restarts NinjaTrader, never
enables or disables a strategy. --whatif prints what it would do.

  python tools/nt_stranded_guard.py --once [--whatif]
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

BRIDGE = os.environ.get("EDGELOG_BRIDGE_URL", "http://127.0.0.1:8391")
from api import nt_account                  # noqa: E402
DEMO = nt_account.paper_account()             # the paper account (api/nt_account.py)
LEG_OF_ROOT = {"MNQ": "EdgeLogNOISE", "NQ": "EdgeLogENGUQ1m"}
STRANDED_SEC = 40
PROTECT_PTS = 100.0               # disaster stop in NQ points (ENGU-Q's own stop ladder starts ~92 pts away)
PRICE_MAX_AGE_SEC = 180
CLOSE_WINDOW_SEC = 300            # this long before the cash close; New York time, Arizona has no summer time
PHX = ZoneInfo("America/Phoenix")
NY = ZoneInfo("America/New_York")
NOISE = "EdgeLogNOISE"
LOCAL_SIM = nt_account.stops_need_nt(DEMO)    # NinjaTrader's own simulator: the only place where noise_close() may sell
NOISE_STATE = os.environ.get("EDGELOG_NOISE_STATE", r"C:\EdgeLog\noise_state.json")   # written by the strategy at each fill
STATE = os.environ.get("EDGELOG_STRANDED_STATE", r"C:\EdgeLog\nt_stranded_state.json")
PRICE_CSV = os.environ.get("EDGELOG_NQ_10S", r"C:\EdgeLog\ohlc\NQ_10s.csv")


def _get(path):
    with urllib.request.urlopen(BRIDGE + path, timeout=6) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(path):
    """POST to the bridge; a 409 (flatten not complete) comes back as its JSON body, ok False."""
    req = urllib.request.Request(BRIDGE + path, data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "error": f"HTTP {e.code}"}


def root_of(instrument):
    return (str(instrument or "").split() or [""])[0]


def find_stranded(positions, strategies):
    """-> (stranded, managed): demo positions no Realtime strategy owns, and the ones a strategy does."""
    live = {s.get("name"): s for s in strategies or [] if s.get("account") == DEMO and s.get("state") == "Realtime"}
    stranded, managed = [], []
    for p in positions or []:
        if p.get("account") != DEMO or not p.get("qty"):
            continue
        leg = LEG_OF_ROOT.get(root_of(p.get("instrument")))
        s = live.get(leg)
        owned = s is not None and not str(s.get("position") or "").lower().startswith("flat")
        (managed if owned else stranded).append(dict(p, leg=leg))
    return stranded, managed


def key_of(p):
    return f"{p.get('instrument')}|{p.get('side')}|{p.get('qty')}|{p.get('avg_price')}"


def adverse_pts(p, price):
    """Points the position is against its entry (positive = losing)."""
    entry = float(p.get("avg_price") or 0)
    return (entry - price) if str(p.get("side")).lower() == "long" else (price - entry)


def last_price(path=PRICE_CSV, now=None):
    """(close, age_sec) of the newest NQ 10s bar, or (None, None)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4096))
            row = f.read().decode("utf-8", "ignore").strip().splitlines()[-1].split(",")
        ts, close = float(row[0]), float(row[4])
        return close, (now or time.time()) - ts
    except Exception:
        return None, None


MAX_FLATTEN_TRIES = 2          # same position still open after this many flattens = rejected; alert once, then only:
RETRY_PRICE_AGE_SEC = 60       # when NinjaTrader's prices are really back (a close is refused without them),
RETRY_PAUSE_SEC = 120          # with this pause (the close window is five minutes long),
RETRY_PER_HOUR = 6             # and never more than this in an hour, the first tries included. The 13:55 window has
                               # MAX_FLATTEN_TRIES of its own on top: closes refused at 13:20 must not use them up.
RETRY_UNTIL_NY = (16, 55)      # a close refused in the window stays due until here (14:55 MST in winter, 13:55 in summer).
                               # 2026-11-19: prices came back at 14:08.
NOISE_LAST_SEC = 60            # board 347 b: NOISE's own trade is sold only in the last minute before the cash close,
NOISE_LEAST_SEC = 2            # no sale goes out later than this before the close,
NOISE_TRIES = 2                # sales sent for one trade, never more. After the close one note says why it is still open
NOSTOP_SEC = 360               # a running strategy's trade without a stop this long = one note (NOISE's own takes up to 300 s)
NOSTOP_AGAIN_SEC = 3600        # the same trade is told once an hour at most, also when its strategy flickers
UNSEEN_SEC = 120               # not looked at for this long (NinjaTrader off overnight) = the six minutes start again
PRICE_NOTE_SEC = 120           # a note says so when the guard's price is older than this


def price_line(age, watched=True):
    """One sentence for a note when the guard's own price is old: it reads one export file, which can stand still
    while NinjaTrader trades on (five sessions in December 2026)."""
    if not watched:                             # a strategy runs this trade: the guard never closes it, whatever the price
        return "" if age is not None and age <= PRICE_NOTE_SEC else (
            " The guard has no NQ price right now." if age is None else f" The guard's last NQ price is {age / 60:.0f} min old.")
    if age is None:
        return " The guard has no NQ price right now, so it cannot watch the loss."
    if age <= PRICE_NOTE_SEC:
        return ""
    return f" The guard's NQ price is {age / 60:.0f} min old; over {PRICE_MAX_AGE_SEC // 60} min it cannot watch the loss."


def _ny(now_mst):
    return now_mst.replace(tzinfo=PHX).astimezone(NY)


def cash_close(now_mst):
    """Today's cash close as a New York time: 16:00, on a half day 13:00; None on a weekend or a holiday."""
    ny, hm = _ny(now_mst), "16:00"
    try:
        from api import market_calendar
        if not market_calendar.is_session(ny.date()):
            return None
        hm = market_calendar.session_close_et(ny.date())
    except Exception:                           # the calendar may never cost a close: a plain weekday then
        if ny.weekday() >= 5:
            return None
    return ny.replace(hour=int(hm[:2]), minute=int(hm[3:]), second=0, microsecond=0)


def _to_close(now_mst):
    """Seconds until today's cash close (negative after it), or None."""
    c = cash_close(now_mst) if now_mst is not None else None
    return None if c is None else (c - _ny(now_mst)).total_seconds()


def window_label(now_mst):
    """'13:55 MST' = when today's close window opens, for the notes."""
    c = cash_close(now_mst) if now_mst is not None else None
    if c is None:
        return "five minutes before the next cash close"
    return f"{(c - dt.timedelta(seconds=CLOSE_WINDOW_SEC)).astimezone(PHX):%H:%M} MST"


def in_close_window(now_mst):
    left = _to_close(now_mst)
    return left is not None and 0 < left <= CLOSE_WINDOW_SEC


def window_start(now, now_mst):
    """The second at which today's close window opened; None before it and on a day without a session."""
    left = _to_close(now_mst)
    return None if left is None or left > CLOSE_WINDOW_SEC else now - (CLOSE_WINDOW_SEC - left)


def retry_end(now_mst):
    """(hour, minute) MST until which a close refused in the window stays due: five minutes before the futures market
    shuts, 16:55 New York, on a half day 13:10."""
    c = cash_close(now_mst)
    h, m = RETRY_UNTIL_NY if c is None or c.hour == 16 else (13, 10)
    end = _ny(now_mst).replace(hour=h, minute=m).astimezone(PHX)
    return end.hour, end.minute


def close_still_due(stranded, state, now, now_mst):
    """After the window: a close was refused since 13:55 today, and every trade without a strategy has had no stop for the
    last two minutes. One poll that misses a stop (being changed, 14:20) or a strategy must not close a trade."""
    w0 = window_start(now, now_mst)
    if w0 is None or (now_mst.hour, now_mst.minute) >= retry_end(now_mst):
        return False
    if any(now - (state.get("bare|" + key_of(p)) or {}).get("since", now) < UNSEEN_SEC for p in stranded):
        return False
    return any(t >= w0 for p in stranded for t in (state.get("tries|" + key_of(p)) or {}).get("times") or [])


def part_of(p, k):
    """True when `k` is the key this trade had before a part of it was closed: same but for a larger quantity."""
    a, b = key_of(p).split("|"), k.split("|")
    i = [n for n, (x, y) in enumerate(zip(a, b)) if x != y]
    return len(a) == len(b) and len(i) == 1 and a[i[0]] == str(p.get("qty")) and b[i[0]].isdigit() and int(b[i[0]]) > int(a[i[0]])


def read_orders(body):
    """/orders body -> list, or None when the list cannot be trusted (255 VERIFIER): no 'orders' key, not a
    list, or the bridge says it skipped rows ('partial': true). None = decide() alerts and never flattens."""
    if not isinstance(body, dict) or not isinstance(body.get("orders"), list):
        return None
    if body.get("partial") is True or int(body.get("errors") or 0) > 0:
        return None
    return body["orders"]


def has_working_stop(p, orders, price=None):
    """True when a working stop order on the same account + instrument would close this position:
    opposite side, a stop type, quantity >= the position. (12-03: the 11:40 protective flatten closed
    NQ 1 + MNQ 11 that still had their own EQx / NZstop resting at the broker sim.)"""
    side = str(p.get("side", "")).lower()
    want = "sell" if side == "long" else "buy" if side == "short" else None
    if want is None:
        return False
    for o in orders or []:
        if (o.get("account") == p.get("account") and o.get("instrument") == p.get("instrument")
                # 255 VERIFIER: NT names a short's exit BuyToCover (and a long's may be Sell / SellShort)
                and str(o.get("action", "")).lower().startswith(want)
                and "stop" in str(o.get("type", "")).lower()
                and str(o.get("state", "")).lower() in ("accepted", "working", "changesubmitted", "submitted",
                                                        "triggerpending")
                and int(o.get("qty") or 0) - int(o.get("filled") or 0) >= int(p.get("qty") or 0)):
            # a stop price has ALREADY crossed but not filled (11-19: no market data drives the sim)
            # protects nothing - treat the position as naked
            try:
                sp = float(o.get("stop") or 0)
            except (TypeError, ValueError):
                sp = 0.0
            if price is not None and sp > 0 and ((want == "sell" and price <= sp) or (want == "buy" and price >= sp)):
                continue
            return True
    return False


def decide(stranded, managed, state, now, price=None, price_age=None, now_mst=None, orders=()):
    """Pure: -> (actions, new_state). actions = list of ("push", title, text) / ("flatten", reason).
    A stranded position that still has its own working stop is ALERTED, never protect-flattened:
    the stop is the protection. The 13:55 close-window flatten still applies to it."""
    acts, seen = [], {}
    # alert-once keys for a stop-held position live as long as the position stays stranded
    live = {key_of(p) for p in stranded}
    for k, v in state.items():
        if k.startswith("stopheld|") and k[len("stopheld|"):] in live:
            seen[k] = v
        elif k.startswith("tries|") and (k[len("tries|"):] in live or (
                not v.get("ok") and now - max(v.get("times") or [0]) < 3600)):
            seen[k] = v                         # outlives a poll that misses the position: the limit is per hour.
            #                                     Answered with "closed" and gone = over: the next trade starts anew.
        elif k.startswith("bare|") and now - v.get("last", 0) <= UNSEEN_SEC:
            seen[k] = v
        elif k.startswith("nostop|") and now - v.get("last", 0) <= UNSEEN_SEC:
            seen[k] = v                         # its strategy flickers for a poll: the six minutes go on
        elif k.startswith("nostoptold|") and now - v.get("at", 0) < NOSTOP_AGAIN_SEC:
            seen[k] = v
        elif k.startswith("blocked|") and now - v.get("first", 0) < 3600:
            seen[k] = v                         # one note an hour per trade, also when the loss goes to and fro over 100 points
    for p in stranded:
        k = key_of(p)
        if "tries|" + k not in seen:            # the rest of a trade whose close was filled in part: same count, same clock
            for old in [o[len("tries|"):] for o in list(seen) if o.startswith("tries|")]:
                if part_of(p, old):
                    seen["tries|" + k] = dict(seen["tries|" + old])
                    if "bare|" + old in seen:
                        seen["bare|" + k] = dict(seen["bare|" + old])
        if orders is not None and has_working_stop(p, orders, price):
            seen.pop("bare|" + k, None)
        elif orders is not None or "bare|" + k in seen:             # unreadable: the clock neither starts nor ends
            seen["bare|" + k] = {"since": (seen.get("bare|" + k) or {}).get("since", now), "last": now}
    for p in managed or []:                     # its strategy runs: the clock ends, also the one from before a part fill
        for old in [o for o in seen if o.startswith("bare|") and (o[5:] == key_of(p) or part_of(p, o[5:]))]:
            seen.pop(old)
    for p in stranded:
        k = key_of(p)
        rec = dict(state.get(k) or {"first": now, "pushed": False})
        seen[k] = rec
        age = now - rec["first"]
        what = f"{str(p.get('side')).lower()} {p.get('qty')} {root_of(p.get('instrument'))} @ {p.get('avg_price')}"
        if age >= STRANDED_SEC and not rec["pushed"]:
            rec["pushed"] = True
            acts.append(("push", f"NT paper {DEMO}: STRANDED {what}",
                         f"No running strategy manages this trade ({p.get('leg') or 'no leg'} is not running it) "
                         f"for {int(age)} s. The guard closes it if it moves {PROTECT_PTS:g} pts against the entry "
                         f"or at {window_label(now_mst)}." + price_line(price_age)))
    # A strategy that runs but has no stop at the broker counted as looked after (09-22, 11-04: NOISE, prices stopped
    # before its first bar closed). A note only: while its strategy runs, the guard never closes a trade.
    for p in managed or []:
        k = "nostop|" + key_of(p)
        if orders is None:                      # unreadable is not the same as none: keep the clock, say nothing
            if k in state:
                seen[k] = dict(state[k], last=now)
            continue
        if has_working_stop(p, orders):
            seen.pop(k, None)
            continue
        rec = dict(state.get(k) or {"first": now, "pushed": False})
        if now - rec.get("last", now) > UNSEEN_SEC:
            rec["first"] = now                  # nobody looked in between: that time says nothing about the stop
        rec["last"] = now
        seen[k] = rec
        told = "nostoptold|" + key_of(p)
        if now - rec["first"] >= NOSTOP_SEC and not rec["pushed"] and told not in seen:
            rec["pushed"] = True
            seen[told] = {"at": now}
            what = f"{str(p.get('side')).lower()} {p.get('qty')} {root_of(p.get('instrument'))} @ {p.get('avg_price')}"
            acts.append(("push", f"NT paper {DEMO}: NO STOP on {what}",
                         f"{p.get('leg')} is running and holds this trade, but the guard has seen no working stop for the "
                         f"whole of it for {int(now - rec['first']) // 60} min. Usually prices stopped before the first bar closed. The guard does not close a "
                         f"trade whose strategy runs: check prices in NinjaTrader, or close it by hand."
                         + price_line(price_age, watched=False)))
    reason, who = None, []                      # who = the trades the reason is about
    if stranded and price is not None and price_age is not None and price_age <= PRICE_MAX_AGE_SEC:
        naked = [p for p in stranded if not has_working_stop(p, orders, price)]
        for p in stranded:
            if p in naked or adverse_pts(p, price) < PROTECT_PTS:
                continue
            k = "stopheld|" + key_of(p)
            if not (state.get(k) or {}).get("pushed"):
                acts.append(("push", f"NT paper {DEMO}: stranded but STOP HELD {key_of(p)}",
                             f"{adverse_pts(p, price):.0f} pts against with no strategy managing it, but its own "
                             f"working stop is resting, so the guard does NOT flatten it. Switch its strategy on "
                             f"again, or close it by hand if that strategy is off on purpose."))
            seen[k] = {"first": now, "pushed": True}
        if naked:
            worst = max(naked, key=lambda p: adverse_pts(p, price))
            if adverse_pts(worst, price) >= PROTECT_PTS:
                reason, who = f"protective stop: {adverse_pts(worst, price):.0f} pts against {key_of(worst)} (NQ {price:g})", [worst]
    # owner 12-03 12:20: a stop-held position is NEVER flattened - not at 100 pts and not at the
    # close either (ENGU-Q holds overnight by design). Only positions with no working stop close.
    # The one exception is noise_close() below: NOISE's own trade in the last minute (board 347 b).
    naked_close = [p for p in stranded if not has_working_stop(p, orders, price)]
    if naked_close and reason is None and now_mst is not None and in_close_window(now_mst):
        reason = f"flat at the close ({window_label(now_mst)}) - stranded position with no working stop"
    elif naked_close and reason is None and close_still_due(stranded, seen, now, now_mst):
        reason = f"flat at the close ({window_label(now_mst)}) - a close was refused since then, still open with no working stop"
    who = who or naked_close
    if reason and orders is None:
        # 255 (MANAGER 12-04, closes VERIFIER #225 should-fix): no order list = the guard cannot tell a
        # stop-held position from a naked one, and a stop-held position is never flattened (owner 12-03).
        # Alert once, never flatten; the next poll that reads /orders decides again.
        k = "noorders|" + reason[:20]
        if not (state.get(k) or {}).get("pushed"):
            acts.append(("push", f"NT paper {DEMO}: open orders unreadable - NOT flattening",
                         f"{reason}, but the bridge's order list could not be read, so the guard cannot see "
                         f"whether a stop protects it. Nothing was closed. Check the position in NinjaTrader."))
        seen[k] = {"first": now, "pushed": True}
        reason = None
    if reason:
        # owner 12-03: a trade that has its stop is never closed by us, and the bridge closes the whole account
        own = any(has_working_stop(p, orders, price) for p in stranded)
        if managed or own:
            new = [k for k in ("blocked|" + reason[:15] + "|" + key_of(p) for p in who) if k not in seen]     # not per point
            if new:
                seen.update({k: {"first": now, "pushed": True} for k in new})
                acts.append(("push", f"NT paper {DEMO}: STRANDED - cannot close",
                             f"{reason}, but " + ("another leg's strategy holds a position" if managed else
                                                  "another trade without a strategy has its own working stop")
                             + " and the bridge can only flatten the whole account. Close the stranded trade by hand."))
        else:
            # A flatten NinjaTrader rejects (11-19: "no market data available to drive the simulation
            # engine") still answers ok from the bridge, and the position stays. Retrying every poll
            # popped an Error dialog every 20 s for an hour. After MAX_FLATTEN_TRIES on the SAME
            # position: alert once, then try again only when prices are back. Until 2026-12-24 the guard
            # gave up on such a position for good, also when prices came back a minute later.
            sent = {key_of(p): dict(seen.get("tries|" + key_of(p)) or {"n": 0, "times": []}) for p in stranded}
            tries = max(r["n"] for r in sent.values())
            past = [t for r in sent.values() for t in r["times"]]
            hour = max(sum(now - t < 3600 for t in r["times"]) for r in sent.values())
            first = go = tries < MAX_FLATTEN_TRIES
            if not first:
                rec = seen[key_of(stranded[0])]
                if not rec.get("gave_up_pushed"):
                    rec["gave_up_pushed"] = True
                    end = retry_end(now_mst) if now_mst is not None else (14, 55)
                    acts.append(("push", "NT demo: flatten NOT filling - needs a person",
                                 f"{reason}: {tries} flatten(s) sent and the position is still open (NinjaTrader "
                                 f"rejects the close - usually no market data on the Live connection). "
                                 f"Do not wait for the guard: reconnect Live in NinjaTrader, or close it by hand. It tries "
                                 f"again when prices are back and the trade is {PROTECT_PTS:g} pts against. At {window_label(now_mst)} on a "
                                 f"trading day it tries twice in any case, then until {end[0]}:{end[1]:02d} MST when prices are back. "
                                 f"At most {RETRY_PER_HOUR} times an hour besides those two, and not while another strategy "
                                 f"holds a trade or another trade without a strategy has its own stop."))
                w0 = window_start(now, now_mst)
                in_window = now_mst is not None and in_close_window(now_mst)
                wtries = max(sum(t >= w0 for t in r["times"]) for r in sent.values()) if in_window else 0
                go = (in_window and wtries < MAX_FLATTEN_TRIES) or (
                    price is not None and price_age is not None and price_age <= RETRY_PRICE_AGE_SEC
                    and now - max(past or [0]) >= RETRY_PAUSE_SEC and hour < RETRY_PER_HOUR)
            if go:
                for k, r in sent.items():
                    seen["tries|" + k] = {**r, "ok": False, "n": r["n"] + 1, "times": [t for t in r["times"] if now - t < 3600] + [now]}
                acts.append(("flatten", reason) if first else ("flatten", reason, "again"))
    return acts, seen


def read_noise_state(path=None):
    """NOISE's own saved trade, or None when there is none that can be read."""
    try:
        with open(path or NOISE_STATE, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def noise_rows(strategies):
    """NOISE on the paper account in any state but ended. Loading counts as running: it may be taking its trade back."""
    return [s for s in strategies or [] if s.get("name") == NOISE and s.get("account") == DEMO
            and s.get("state") not in ("Terminated", "Finalized")]


def noise_refusal(positions, strategies, orders, saved, price, price_age):
    """None when the open trade is NOISE's own, NOISE is off, and a sale can hit nothing else; else the plain reason."""
    if not LOCAL_SIM:
        return "this account is not NinjaTrader's own simulator"
    mine = [p for p in positions or [] if p.get("account") == DEMO and p.get("qty")]
    if len(mine) != 1:
        return "it is not the only open trade, and the bridge can only close the whole account"
    p = mine[0]
    if LEG_OF_ROOT.get(root_of(p.get("instrument"))) != NOISE:
        return "the open trade is not NOISE's contract"
    if strategies is None:
        return "the list of running strategies cannot be read"
    if noise_rows(strategies):
        return "NOISE is running or starting again"
    # the watchdog's own test before it hands a trade back (nt_recover.ps1, NoiseAdoptRefusal)
    if not saved:
        return "NOISE's saved trade cannot be read"
    if saved.get("inPos") is not True:
        return "NOISE's saved trade says flat, so this trade is not surely its own"
    try:
        side = {1: "long", -1: "short"}.get(int(saved.get("dir") or 0))
        same = (saved.get("instrument") == p.get("instrument") and side == str(p.get("side")).lower()
                and int(saved.get("qty") or 0) == int(p.get("qty")) and float(saved.get("stop") or 0) > 0
                and abs(float(saved.get("avg") or 0) - float(p.get("avg_price") or 0)) <= 0.125)
    except (TypeError, ValueError):
        same = False
    if not same:
        return "it does not match NOISE's saved trade"
    if orders is None:
        return "the open orders cannot be read"
    own = [o for o in orders if o.get("account") == DEMO]
    if len(own) > 1 or any("stop" not in str(o.get("type", "")).lower() or o.get("instrument") != p.get("instrument") for o in own):
        return "another order than its stop is waiting in the account"      # also a sale of ours that is still on its way
    if not has_working_stop(p, orders, price):
        return "it has no working stop, that is the other rule's case"
    if price is None or price_age is None or price_age > RETRY_PRICE_AGE_SEC:
        return "NinjaTrader has no fresh price, a sale would be refused"
    return None


def noise_close(positions, strategies, orders, saved, price, price_age, now_mst, state, now):
    """Board 347 b, pure: -> (actions, state entries). NOISE was down at the close on five days in autumn 2026 and its trade
    stayed open. In the last minute before the cash close its own trade is sold, also with its stop still working: the one
    exception to the owner's word of 12-03. actions = ("noise_close", trade) or ("push", title, text). A trade WITHOUT a
    stop belongs to decide(). After the close nothing is sold here any more, one note says why the trade is still open.
    strategies None = the list could not be read: that is not the same as NOISE being off."""
    keep = noise_keep(state, now)
    p = next((p for p in positions or [] if p.get("account") == DEMO and p.get("qty")
              and LEG_OF_ROOT.get(root_of(p.get("instrument"))) == NOISE), None)
    if p is None:
        return [], keep
    key, left = key_of(p), _to_close(now_mst)
    after = left is not None and -CLOSE_WINDOW_SEC < left <= 0
    rows = noise_rows(strategies)
    if rows:                                     # its strategy is there: the clock ends. It sells by itself before the close
        why = "NOISE runs, but did not sell it" if after and left <= -20 else None
    else:
        off = dict(state.get("noiseoff|" + key) or {"since": now, "last": now, "looks": 0})
        if now - off["last"] > UNSEEN_SEC:
            off = {"since": now, "last": now, "looks": 0}
        if strategies is not None:
            off["last"], off["looks"] = now, off["looks"] + 1
        keep["noiseoff|" + key] = off
        if left is not None and 0 < left <= NOISE_LAST_SEC:
            why = noise_refusal(positions, strategies, orders, saved, price, price_age)
            if why is None and (now - off["since"] < STRANDED_SEC or off["looks"] < 2):
                why = "NOISE was still running a moment ago"
            if why is None and (state.get("noisesold|" + key) or {}).get("n", 0) >= NOISE_TRIES:
                why = "a sale was sent and NinjaTrader did not fill it"
            if why is None:
                return [("noise_close", p)], keep
            off["why"] = why
        why = (off.get("why") or "the sale did not go through in the last minute") if after and (
            orders is None or has_working_stop(p, orders, price)) else None
    if why and after and "noisekept|" + key not in keep:
        keep["noisekept|" + key] = {"at": now}
        return [("push", f"NT paper {DEMO}: NOISE's trade stays open over the close",
                 f"{str(p.get('side')).lower()} {p.get('qty')} {root_of(p.get('instrument'))} @ {p.get('avg_price')} "
                 f"was not sold: {why}. A stop works only while NinjaTrader runs. "
                 f"Close it by hand if you do not want to hold it.")], keep
    return [], keep


def noise_keep(state, now):
    """The count of sales and the note already sent, for twelve hours."""
    return {k: v for k, v in state.items() if k.startswith(("noisesold|", "noisekept|", "noiseerr|"))
            and now - (v.get("at") or now) < 43200}


def _phone_env():
    """The poller is started without a phone topic in its environment (found 2026-12-29: until then no note of this guard
    reached the phone, only the inbox). The topic lies in secrets\\ntfy.env; nt_readiness reads it and never prints it."""
    try:
        from tools.nt_readiness import _load_ntfy_env
        _load_ntfy_env()
    except Exception as e:
        print(f"push failed: no phone settings ({type(e).__name__})")


def _phone(title, text):
    """One phone note. A note that did not go out is a line in the poller's log, never silence."""
    _phone_env()
    try:
        from api import ntfy_push
        if ntfy_push.push(text, title=title, priority="high") is False:
            print(f"push failed: {title}")
    except Exception as e:
        print(f"push failed: {e}")


def _tell(title, text):
    """Phone and inbox."""
    print(f"PUSH {title} - {text}")
    _phone(title, text)
    line = f"{title}: {text}".translate({ord(c): "'" if c == '"' else " " for c in '"%&|<>^\r\n'})
    os.system(f'"{sys.executable}" "{os.path.join(ROOT, "tools", "chat_inbox.py")}" post --from NT-CONNPOLL PAPER-NT8 "{line}"')


def _strategies():
    """The bridge's list of running strategies, or None when the answer holds no list."""
    rows = _get("/strategies").get("strategies")
    return rows if isinstance(rows, list) else None


def noise_row_runs():
    """A second witness: the row in the Strategies tab. True only when it can be read and says NOISE is not off; the list above
    can miss a strategy when the bridge stumbles over it. The row itself is often unreadable, that says nothing."""
    try:
        d = _get(f"/strategy/params?name={NOISE}")
    except Exception:
        return False
    return d.get("account") == DEMO and str(d.get("state")) in ("Realtime", "Transition", "Historical", "DataLoaded", "Active")


def send_noise_close(p, new, now):
    """Counts, looks at everything once more, sells, looks again. The bridge sells first and takes the stop away only after
    the fill, then closes a trade that turned round in between (EdgeLogBridge.cs, Flatten)."""
    k, was = "noisesold|" + key_of(p), dict(new.get("noisesold|" + key_of(p)) or {})
    off = new.get("noiseoff|" + key_of(p)) or {}
    # the disk says "no other sale" while this one is out: a pass that dies here is not followed by a second one.
    # Only a refusal that is over (below) gives the second try back.
    new[k] = {"n": NOISE_TRIES, "at": now}
    if not _save(new):                          # not on disk = no limit
        print("  -> not sent: the count of tries could not be saved")
        new[k] = was or {"n": 0, "at": now}
        off["why"] = "the count of tries could not be saved"
        return
    try:
        orders, saved, (price, age) = read_orders(_get("/orders")), read_noise_state(), last_price()
        positions = _get("/positions").get("positions") or []
        runs = noise_row_runs()
        why = noise_refusal(positions, _strategies(), orders, saved, price, age)       # the strategies last: they can come back
        if why is None and runs:
            why = "NOISE is running or starting again"
        if why is None and key_of(p) not in [key_of(q) for q in positions if q.get("account") == DEMO]:
            why = "the trade changed in this second"
        left = _to_close(dt.datetime.now(PHX))
        if why is None and (left is None or not NOISE_LEAST_SEC <= left <= NOISE_LAST_SEC):
            why = "the last minute is over"
    except Exception as e:
        why = f"the second look failed ({type(e).__name__})"
    if why:
        print(f"  -> not sent: {why}")
        if was:
            new[k] = was
        else:
            new.pop(k)
        off["why"] = why
        return
    off["why"] = "a sale was sent and NinjaTrader did not fill it"
    what = f"{str(p.get('side')).lower()} {p.get('qty')} {root_of(p.get('instrument'))} @ {p.get('avg_price')}"
    try:
        res = _post(f"/flatten?account={DEMO}")
    except Exception as e:                      # it may still fill: a second sale could turn the trade round
        _tell(f"NT paper {DEMO}: sale of NOISE's trade UNCLEAR", f"{what}: the bridge gave no answer ({type(e).__name__}). "
              f"This rule sends no other sale. Look in NinjaTrader.")
        return
    print(f"  -> {res}")
    try:
        left = [q for q in _get("/positions").get("positions") or [] if q.get("account") == DEMO and q.get("qty")]
        orders, listed = read_orders(_get("/orders")), _strategies()
        back = None if listed is None else noise_rows(listed)
        rest = None if orders is None else [o for o in orders if o.get("account") == DEMO and o.get("instrument") == p.get("instrument")]
    except Exception:
        left = rest = back = None
    seen = left is not None and rest is not None and back is not None
    if seen and res.get("ok") and not left and not rest and not back:
        _tell(f"NT paper {DEMO}: NOISE's trade SOLD at the close", f"{what}. NOISE was not running, so the guard sold it in "
              f"the last minute. The account is flat.")
        return
    if seen and ended_refusal(res) and [key_of(q) for q in left] == [key_of(p)] and len(rest) == 1 and has_working_stop(p, rest) and not back:
        new[k]["n"] = was.get("n", 0) + 1        # refused for good, trade and stop as before: one more try, then the note
        return
    # half sold, turned round, still on its way, or not to be seen: a person
    _tell(f"NT paper {DEMO}: sale of NOISE's trade - LOOK", f"{what}: " + ("NOISE came back during the sale. " if back else "") +
          f"the account is not surely flat. Bridge said: {res}. This rule sends no other sale.")


# NO-TICK ALERT (11-19): every NT price stopped at 12:58:20 MST after a Simulation reconnect storm
# while each connection still said "Connected"; a short sat 70 min with no fills possible. The capture
# files are NT's own ticks, so their age IS "is data flowing" - no status line needed.
TICK_FILES = {"NQ": PRICE_CSV, "MNQ": PRICE_CSV,
              "ES": os.environ.get("EDGELOG_ES_10S", r"C:\EdgeLog\ohlc\ES_10s.csv")}
TICK_FILES["MES"] = TICK_FILES["ES"]
NO_TICK_SEC = 300


def in_futures_hours(now_mst):
    """Only for the no-price note. New York hours with the holidays: on 2026-11-27 it paged "NO PRICE DATA" at the
    early close. Five minutes after the evening open still count as shut, the last price is an hour old then."""
    from api import market_calendar
    if now_mst.tzinfo is None:
        now_mst = now_mst.replace(tzinfo=PHX)
    return market_calendar.futures_open(now_mst.astimezone(ZoneInfo("America/New_York")), reopen_minute=5)


def no_tick_alert(positions, ages, state, now, now_mst):
    """Pure: -> (push or None, state entries). ages = {root: age_sec or None}. One push per stale
    instrument per outage; only with a position open, only inside trading hours."""
    if not positions or not in_futures_hours(now_mst):
        return None, {}
    keep, stale = {}, []
    for p in positions:
        root = root_of(p.get("instrument"))
        age = ages.get(root)
        if age is None or age < NO_TICK_SEC:
            continue
        k = f"notick|{root}|{int((now - age) // 60)}"          # keyed to when the ticks stopped
        if (state.get(k) or {}).get("pushed"):
            keep[k] = state[k]
            continue
        keep[k] = {"first": now, "pushed": True}
        stale.append(f"{p.get('instrument')} ({str(p.get('side')).lower()} {p.get('qty')}, no price for {int(age // 60)} min)")
    if not stale:
        return None, keep
    return (f"NT paper {DEMO}: NO PRICE DATA, position open",
            "NinjaTrader has sent no price for " + "; ".join(stale) + ". Sim fills need prices: the stop and "
            "any close will be rejected. Check a chart; reconnect Simulation / Live until it ticks."), keep


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d):
    """-> True when the state is on disk. Through a temporary file: a pass that dies half way must not empty the count."""
    try:
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, STATE)
        return True
    except Exception as e:
        print(f"state save failed: {e}")
        return False


SNAPSHOT = os.environ.get("EDGELOG_NT_POS_SNAPSHOT", r"C:\EdgeLog\nt_last_positions.json")


def save_snapshot(mine, now, path=None):
    """255: the last demo positions the bridge showed, for tools/nt_off_position_alert.py - Sim101 is NT's
    local simulator, so its stops cannot fire while NT is off (11-23 evening to 11-25: stop 25824 filled
    at 25450.5 on relaunch)."""
    path = path or SNAPSHOT
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"saved": now, "positions": mine}, f)
        os.replace(tmp, path)
    except Exception as e:
        print(f"snapshot save failed: {e}")


def plain_refusal(res):
    """NinjaTrader refused the close and nothing else happened: nothing filled, no trade turned round, no bridge error."""
    text = str(res.get("rejected") or "") + str(res.get("not_flat_after") or "")
    return bool(res.get("rejected")) and not res.get("filled") and not res.get("error") and "PARTIAL" not in text and "flipped" not in text


def ended_refusal(res):
    """Refused, and the order is over: "Rejected" or "Cancelled". An order that is still Working or CancelPending can fill later."""
    said = res.get("rejected") or []
    return plain_refusal(res) and all(re.search(r": close (Rejected|Cancelled)\b", str(x)) for x in said)


def run_once(whatif=False):
    try:
        positions = _get("/positions").get("positions") or []
        listed = _strategies()
        strategies = listed or []
    except Exception as e:
        print(f"bridge not answering ({type(e).__name__}) - nothing to do")
        return 0
    try:
        orders = read_orders(_get("/orders"))
        if orders is None:
            print("WARN /orders came back without a full order list - alert only, no flatten this poll")
    except Exception as e:
        # no order list = cannot see stops: decide() alerts only and never flattens (255)
        print(f"WARN /orders unreadable ({type(e).__name__}) - alert only, no flatten this poll")
        orders = None
    stranded, managed = find_stranded(positions, strategies)
    price, age = last_price()
    now = time.time()
    state, now_mst = _load(), dt.datetime.now(PHX)
    acts, new = decide(stranded, managed, state, now, price, age, now_mst, orders)
    mine = [p for p in positions if p.get("account") == DEMO]
    save_snapshot(mine, now)
    try:
        ages = {r: last_price(f, now)[1] for r, f in TICK_FILES.items()}
        push, keep = no_tick_alert(mine, ages, state, now, now_mst)
    except Exception as e:                      # a note may never cost the flatten below
        print(f"no-price check failed: {type(e).__name__}: {e}")
        push, keep = None, {k: v for k, v in state.items() if k.startswith("notick|")}
    new.update(keep)
    if push:
        acts.append(("push",) + push)
    try:
        more, keep = noise_close(positions, listed, orders, read_noise_state(), price, age, now_mst, state, now)
    except Exception as e:                      # this rule may never cost the one above, nor lose its count
        print(f"  -> NOISE close check failed: {type(e).__name__}: {e}")
        more, keep = [], noise_keep(state, now)
        if "noiseerr|" not in keep:
            keep["noiseerr|"] = {"at": now}
            more = [("push", f"NT paper {DEMO}: the check of NOISE at the close is broken",
                     f"{type(e).__name__}. NOISE's trade is not sold by the guard if NOISE is down at the close. Tell MANAGER.")]
    new.update(keep)
    if any(a[0] == "noise_close" for a in more):    # one close a pass; the minute is short: before the notes
        acts = acts if any(a[0] == "flatten" for a in acts) else more + acts
    else:
        acts = sorted(acts, key=lambda a: a[0] == "push") + more    # a close before the notes: each note can take 8 seconds
    for a in acts:
        if a[0] == "push":
            print(f"PUSH {a[1]} - {a[2]}")
            if not whatif:
                _phone(a[1], a[2])
                os.system(f'"{sys.executable}" "{os.path.join(ROOT, "tools", "chat_inbox.py")}" post '
                          f'--from NT-CONNPOLL PAPER-NT8 "{a[1]}: {a[2]}"')
        elif a[0] == "noise_close":
            print(f"FLATTEN {DEMO} - NOISE is down at the close, its own trade {key_of(a[1])}")
            if not whatif:
                send_noise_close(a[1], new, now)
        else:
            again = len(a) > 2
            print(f"FLATTEN {DEMO} - {a[1]}" + (" (trying again)" if again else ""))
            if not whatif:
                # the count first: a pass that dies here must not start it again. Not on disk = no limit: no retry then.
                if not _save(new) and again:
                    print("  -> not sent: the count of tries could not be saved")
                    continue
                try:
                    res = _post(f"/flatten?account={DEMO}")
                except Exception as e:
                    res = {"error": str(e)}
                print(f"  -> {res}")
                if (not res.get("ok")) or res.get("rejected") or res.get("not_flat_after"):
                    # rejected close / partial / flip: say so NOW, by name - never a "flatten sent" note
                    if again and plain_refusal(res):
                        continue                 # told already ("NOT filling"); one refused close more is a log line
                    if again:
                        told = [v for k, v in new.items() if k.startswith("tries|") and now in (v.get("times") or [])]
                        if any(v.get("odd") for v in told):
                            continue             # an answer of another kind is told once per trade
                        for v in told:
                            v["odd"] = True
                    _phone(f"NT paper {DEMO}: flatten FAILED - needs a person",
                           f"{a[1]}. NOT flat. rejected={res.get('rejected')} "
                           f"not_flat_after={res.get('not_flat_after')} error={res.get('error')}")
                    continue
                for k, v in new.items():
                    if k.startswith("tries|") and now in (v.get("times") or []):
                        v["ok"] = True
                _phone("NT demo: stranded trade - flatten SENT", f"{a[1]}. Bridge said: {res}")
    if not whatif:
        _save(new)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--whatif", action="store_true")
    a = ap.parse_args(argv)
    return run_once(a.whatif)


if __name__ == "__main__":
    sys.exit(main())
