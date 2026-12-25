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
  close      13:55-14:00 MST on a weekday (5 min before the close) -> flatten the demo account
  no stop    a strategy runs its trade without a working stop for NOSTOP_SEC (6 min) -> one phone note, nothing else
  refused    after two refused closes: one note, then again only when prices are back (pause, limit per hour);
             a close refused at 13:55 stays due until five minutes before the futures market shuts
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
CLOSE_WINDOW_MST = ((13, 55), (14, 0))
PHX = ZoneInfo("America/Phoenix")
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
RETRY_UNTIL_NY = (16, 55)      # a close refused at 13:55 stays due until here (14:55 MST in winter; in summer the window
                               # itself ends at the market's close). 2026-11-19: prices came back at 14:08.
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


def in_close_window(now_mst):
    if now_mst.weekday() >= 5:
        return False
    (h0, m0), (h1, m1) = CLOSE_WINDOW_MST
    return (h0, m0) <= (now_mst.hour, now_mst.minute) < (h1, m1)


def window_start(now, now_mst):
    """The second at which today's 13:55 window opened; None before it and at the weekend."""
    if now_mst is None or now_mst.weekday() >= 5:
        return None
    h, m = CLOSE_WINDOW_MST[0]
    late = (now_mst - now_mst.replace(hour=h, minute=m, second=0, microsecond=0)).total_seconds()
    return now - late if late >= 0 else None


def retry_end(now_mst):
    """(hour, minute) MST until which a close refused since 13:55 stays due: 16:55 New York, never before the window's end."""
    ny = now_mst.replace(tzinfo=PHX).astimezone(ZoneInfo("America/New_York")).replace(hour=RETRY_UNTIL_NY[0], minute=RETRY_UNTIL_NY[1])
    end = ny.astimezone(PHX)
    return max((end.hour, end.minute), CLOSE_WINDOW_MST[1])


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
                         f"or at 13:55 MST." + price_line(price_age)))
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
    naked_close = [p for p in stranded if not has_working_stop(p, orders, price)]
    if naked_close and reason is None and now_mst is not None and in_close_window(now_mst):
        reason = "flat at the close (13:55 MST) - stranded position with no working stop"
    elif naked_close and reason is None and close_still_due(stranded, seen, now, now_mst):
        reason = "flat at the close (13:55 MST) - a close was refused since then, still open with no working stop"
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
                    end = retry_end(now_mst) if now_mst is not None else CLOSE_WINDOW_MST[1]
                    acts.append(("push", "NT demo: flatten NOT filling - needs a person",
                                 f"{reason}: {tries} flatten(s) sent and the position is still open (NinjaTrader "
                                 f"rejects the close - usually no market data on the Live connection). "
                                 f"Do not wait for the guard: reconnect Live in NinjaTrader, or close it by hand. It tries "
                                 f"again when prices are back and the trade is {PROTECT_PTS:g} pts against. At 13:55 MST on a "
                                 f"weekday it tries twice in any case, then until {end[0]}:{end[1]:02d} MST when prices are back. "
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


def run_once(whatif=False):
    try:
        positions = _get("/positions").get("positions") or []
        strategies = _get("/strategies").get("strategies") or []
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
    for a in acts:
        if a[0] == "push":
            print(f"PUSH {a[1]} - {a[2]}")
            if not whatif:
                try:
                    from api import ntfy_push
                    ntfy_push.push(a[2], title=a[1], priority="high")
                except Exception as e:
                    print(f"push failed: {e}")
                os.system(f'"{sys.executable}" "{os.path.join(ROOT, "tools", "chat_inbox.py")}" post '
                          f'--from NT-CONNPOLL PAPER-NT8 "{a[1]}: {a[2]}"')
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
                    try:
                        from api import ntfy_push
                        ntfy_push.push(f"{a[1]}. NOT flat. rejected={res.get('rejected')} "
                                       f"not_flat_after={res.get('not_flat_after')} error={res.get('error')}",
                                       title=f"NT paper {DEMO}: flatten FAILED - needs a person", priority="high")
                    except Exception:
                        pass
                    continue
                for k, v in new.items():
                    if k.startswith("tries|") and now in (v.get("times") or []):
                        v["ok"] = True
                try:
                    from api import ntfy_push
                    ntfy_push.push(f"{a[1]}. Bridge said: {res}", title="NT demo: stranded trade - flatten SENT",
                                   priority="high")
                except Exception:
                    pass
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
