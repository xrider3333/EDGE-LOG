"""OWN-BAR FAST PATH (owner order 2026-11-21, PAPER only).

The QQQ 5m legs (ORB_R6, NOISE_382) decide from OUR OWN 5m bar, folded from the live
Webull trade stream's five 1m bars at the 5m boundary, instead of waiting ~7 s for the REST
bar to read final (api/close_fetch.py ProvisionalBarGuard). Target: bar end -> order sent
< 300 ms.

WHERE THINGS RUN (two services stay separate -- the engine owns state.json/signals.csv
under its one-engine-per-host lock, the executor owns the stream and the order adapter):
  * edgelog-qqq-exec (api/webull_stream.py WebullBarStreamer._ownbar_loop): wakes at each
    5m boundary + GRACE_S, folds the 1m bars (fold_own_bar), writes
    ohlc_stream/QQQ_5m_ownbar.json and sends one UDP datagram to the engine (ENGINE_PORT).
  * edgelog-cloud-signal (cloud_signal_thread): sleeps on that UDP socket instead of
    time.sleep, so it wakes within ~1 ms; api/cloud_signal_stream.py runs the SAME engine
    path step() uses on the own bar, commits every leg's rows to signals.csv in one write, and
    sends ONE UDP datagram to the executor (EXEC_PORT): legs of one side leave as one order.
  * edgelog-qqq-exec's _wait_next_tick sleeps on its own UDP socket in the post-close
    window, so it reads signals.csv and sends at once.
  UDP on 127.0.0.1 is fire-and-forget: a lost datagram only costs the old 0.25 s polls.

HARD GATES (VERIFIER 11-21, binding): the own bar is used ONLY when the stream is
connected, its last update is <= STALE_S (2.0 s) old at the fold, the stream connected
before the bar opened, and all five 1m bars exist with real prints and are closed (the
clock is past the boundary + GRACE_S). Anything else -> that bar is decided by the REST
+ guard path exactly as today, logged, and phone-alerted once per episode.

Switch: EDGELOG_OWNBAR_DECIDE=1 in BOTH services' environment (default OFF). Refused
(never enabled) while the Webull order config requests LIVE -- PAPER only.
"""
import json
import math
import os
import socket
import threading
import time

BAR_SECONDS = 300
MINUTE = 60


def _env_float(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


def enabled():
    """The config flag. Default OFF."""
    return str(os.environ.get("EDGELOG_OWNBAR_DECIDE", "0")).strip().lower() in ("1", "true", "on", "yes")


def stale_s():
    return _env_float("EDGELOG_OWNBAR_STALE_S", 2.0)


def grace_s():
    return _env_float("EDGELOG_OWNBAR_GRACE_S", 0.3)


# VERIFIER 11-21: no proof the 5th minute is complete by boundary + CONFIRM_BY_S -> REST
CONFIRM_BY_S = 1.0
NOT_CONFIRMED = "last 1m bar not confirmed closed"


# CLOCK BAR LIVE (board 203, owner GO 2026-12-18). 14 shadow sessions: the own bar was not usable
# at its first pass on 318 of 1,092 bars (a quiet tape: no print just after the boundary), and the
# clock bar of the same moment closed within 1 cent of the official bar on 268 of the 272 it built.
# So a bar the trade tape cannot confirm is decided from the clock bar, not from REST 6-40 s later.
# The quote guard is strict at the first pass and widens to CLOCK_WIDE_TOL from +CLOCK_WIDE_S.
# REVIEW 12-18: a quote feed that lives while the trade feed is dead must not pass for a quiet tape.
# So a LIVE clock bar also needs a print in every one of its five minutes, the last one at most
# CLOCK_PRINT_AGE_S old (the 272 shadow bars: 7.7 s at worst), and a two-sided quote at most
# CLOCK_QUOTE_AGE_S old to hold the last price against.
CLOCK_WIDE_S = 0.45
CLOCK_WIDE_TOL = 0.10
CLOCK_PRINT_AGE_S = 8.0
CLOCK_QUOTE_AGE_S = 3.0


def clock_enabled():
    """EDGELOG_CLOCKBAR_DECIDE=0 switches the clock bar back to shadow. Default ON."""
    return str(os.environ.get("EDGELOG_CLOCKBAR_DECIDE", "1")).strip().lower() in (
        "1", "true", "on", "yes")


def clock_live_refusal(minutes, bar_start, now, last_print_epoch, bid, ask, quote_epoch):
    """None when the clock bar may be traded on, else why not (the shadow row is logged either
    way). Pure."""
    for k in range(5):
        m = minutes.get(bar_start + MINUTE * k)
        if m is None or not _minute_ok(m):
            return f"minute {k + 1}/5 has no real prints"
    if last_print_epoch is None or now - last_print_epoch > CLOCK_PRINT_AGE_S:
        return f"no trade print for over {CLOCK_PRINT_AGE_S:g}s"
    if not bid or not ask or not 0 < bid <= ask:
        return "no two-sided quote"
    if quote_epoch is None or abs(now - quote_epoch) > CLOCK_QUOTE_AGE_S:
        return f"quote over {CLOCK_QUOTE_AGE_S:g}s old"
    return None


def clock_may_replace(reason):
    """The own-bar refusals a live, quiet stream produces. Every other one (not connected,
    reconnected inside the bar, a minute missing) stays a refusal."""
    r = str(reason or "")
    return r.startswith(NOT_CONFIRMED) or r.startswith("stream stale: last QQQ print")


def engine_port():
    return int(_env_float("EDGELOG_OWNBAR_ENGINE_PORT", 47615))


def exec_port():
    return int(_env_float("EDGELOG_OWNBAR_EXEC_PORT", 47616))


def warm_lead_s():
    return _env_float("EDGELOG_OWNBAR_WARM_S", 5.0)


def live_refusal(load_config=None):
    """None when the Webull order config requests PAPER; else the reason the fast path
    refuses to switch on (LIVE, OFF, unreadable). Never raises."""
    try:
        if load_config is None:
            from api import webull_orders
            load_config = webull_orders.load_config
        mode = str((load_config() or {}).get("mode") or "").upper()
    except Exception as e:
        return f"broker config unreadable ({type(e).__name__})"
    if mode == "LIVE":
        return "broker mode is LIVE -- own-bar decisions are PAPER only"
    if mode != "PAPER":
        return f"broker mode is {mode or 'unset'}, not PAPER"
    return None


def active(load_config=None):
    """(on, reason). on only when the flag is set AND the broker is PAPER."""
    if not enabled():
        return False, "EDGELOG_OWNBAR_DECIDE not set"
    why = live_refusal(load_config)
    if why:
        return False, why
    return True, "ok"


# -- the fold ---------------------------------------------------------------------------
def _minute_ok(m):
    try:
        if float(m.get("volume")) <= 0:
            return False
        return all(math.isfinite(float(m.get(k))) for k in ("open", "high", "low", "close"))
    except (TypeError, ValueError, AttributeError):
        return False


def fold_own_bar(minutes, bar_start, now, last_update_epoch, connected, connect_epoch,
                 stale_after=None, grace=None, fifth_closed=True):
    """(bar, reason). `minutes` = {1m bar start epoch: {open,high,low,close,volume}}.
    bar is the folded 5m dict (time = bar_start) or None with the reason it may not be
    used (then the REST path decides). Pure."""
    stale_after = stale_s() if stale_after is None else stale_after
    grace = grace_s() if grace is None else grace
    close = bar_start + BAR_SECONDS
    if not connected:
        return None, "stream not connected"
    if last_update_epoch is None:
        return None, "no QQQ trade print seen"
    age = now - last_update_epoch
    if age > stale_after:
        return None, f"stream stale: last QQQ print {age:.2f}s old (limit {stale_after:g}s)"
    if connect_epoch is None or connect_epoch > bar_start:
        return None, "stream (re)connected inside this bar -- partial"
    if now < close + grace:
        return None, "last 1m bar not closed yet"
    if not fifth_closed:
        return None, f"{NOT_CONFIRMED} (no print at/after the boundary, builder not rolled)"
    rows = []
    for k in range(5):
        m = minutes.get(bar_start + MINUTE * k)
        if m is None:
            return None, f"missing minute {k + 1}/5"
        if not _minute_ok(m):
            return None, f"minute {k + 1}/5 has no real prints"
        rows.append(m)
    bar = {"time": int(bar_start), "open": float(rows[0]["open"]),
           "high": max(float(r["high"]) for r in rows),
           "low": min(float(r["low"]) for r in rows),
           "close": float(rows[-1]["close"]),
           "volume": float(sum(float(r["volume"]) for r in rows))}
    return bar, "ok"


# -- CLOCK BAR (board 203: shadow from 11-30, LIVE from 12-18 -- see CLOCK BAR LIVE above) ----
# Liveness = ANY push on the socket (quote / snapshot / tick), not only trade prints, so a quiet
# tape is told apart from a dead stream. Still logged once per bar beside the own bar.
ALIVE_S = 2.0
GAP_EDGES = (0.5, 1.0, 2.0, 3.0, 5.0, 10.0)


def gap_bucket(gap):
    for e in GAP_EDGES:
        if gap < e:
            return f"<{e:g}"
    return f">={GAP_EDGES[-1]:g}"


def fold_clock_bar(minutes, bar_start, now, last_any_epoch, connected, connect_epoch,
                   last_price=None, quote_mid=None, quote_spread=None, alive_s=ALIVE_S,
                   extra_tol=0.01):
    """(bar, reason) for the CLOCK close: alive (any push within alive_s) -> fold the five
    minutes, a minute with no print carried flat at the prior close with volume 0 (a quiet
    minute IS flat); nothing for alive_s -> None 'stream dead'. Stall guard: if the QQQ quote
    mid sits more than one spread + `extra_tol` (1 cent) away from the last trade price, prints are
    probably being missed -> None. Pure."""
    if not connected:
        return None, "stream not connected"
    if last_any_epoch is None or now - last_any_epoch > alive_s:
        age = None if last_any_epoch is None else now - last_any_epoch
        return None, ("stream dead: no push of any kind" if age is None
                      else f"stream dead: no push of any kind for {age:.2f}s (limit {alive_s:g}s)")
    if connect_epoch is None or connect_epoch > bar_start:
        return None, "stream (re)connected inside this bar -- partial"
    if last_price is not None and quote_mid is not None:
        tol = (quote_spread or 0.0) + float(extra_tol)
        if abs(float(quote_mid) - float(last_price)) > tol + 1e-9:
            return None, (f"trade topic stalled? quote mid {quote_mid:.3f} vs last print "
                          f"{last_price:.3f} (tol {tol:.3f})")
    rows, prev_close = [], None
    for k in range(5):
        m = minutes.get(bar_start + MINUTE * k)
        if m is not None and _minute_ok(m):
            rows.append({x: float(m[x]) for x in ("open", "high", "low", "close", "volume")})
            prev_close = rows[-1]["close"]
        elif prev_close is not None:
            rows.append({"open": prev_close, "high": prev_close, "low": prev_close,
                         "close": prev_close, "volume": 0.0})
        else:
            return None, f"no print yet in minute {k + 1}/5 (nothing to carry)"
    bar = {"time": int(bar_start), "open": rows[0]["open"],
           "high": max(r["high"] for r in rows), "low": min(r["low"] for r in rows),
           "close": rows[-1]["close"], "volume": sum(r["volume"] for r in rows)}
    return bar, "ok"


def clock_shadow_path(home):
    return os.path.join(home, "logs", "ownbar_clock_shadow.jsonl")


def append_clock_shadow(home, rec):
    path = clock_shadow_path(home)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def next_boundary(now):
    return (math.floor(now / BAR_SECONDS) + 1) * BAR_SECONDS


# -- hand-off file ------------------------------------------------------------------------
def handoff_path(home):
    return os.path.join(home, "ohlc_stream", "QQQ_5m_ownbar.json")


def write_handoff(home, payload):
    path = handoff_path(home)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    os.replace(tmp, path)


def read_handoff(home):
    try:
        with open(handoff_path(home), encoding="utf-8") as f:
            p = json.load(f)
        return p if isinstance(p, dict) else None
    except Exception:
        return None


# -- UDP wake -----------------------------------------------------------------------------
def wake(port, msg=b"bar"):
    """Fire-and-forget datagram to 127.0.0.1:port. Never raises."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(msg, ("127.0.0.1", int(port)))
        finally:
            s.close()
    except Exception:
        pass


class WakeSocket:
    """Bound UDP listener. wait(timeout) -> datagram bytes or None. A bind failure leaves
    it inert (wait() just sleeps), so a port clash costs latency, never a crash."""

    def __init__(self, port):
        self.sock = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind(("127.0.0.1", int(port)))
            self.sock = s
        except Exception:
            self.sock = None

    def wait(self, timeout):
        timeout = max(0.0, float(timeout))
        if self.sock is None:
            time.sleep(timeout)
            return None
        try:
            self.sock.settimeout(timeout if timeout > 0 else 0.0001)
            data, _ = self.sock.recvfrom(256)
            return data
        except (socket.timeout, BlockingIOError):
            return None
        except Exception:
            time.sleep(timeout)
            return None

    def close(self):
        try:
            if self.sock is not None:
                self.sock.close()
        except Exception:
            pass
        self.sock = None


_SOCKS = {}
_SOCKS_LOCK = threading.Lock()


def shared_socket(port):
    with _SOCKS_LOCK:
        s = _SOCKS.get(port)
        if s is None:
            s = _SOCKS[port] = WakeSocket(port)
        return s


# -- alert once per episode ---------------------------------------------------------------
class EpisodeAlert:
    """fail() pushes only on the first failure of an episode; ok() ends the episode."""

    def __init__(self):
        self.in_episode = {}

    def fail(self, key, msg, push):
        if self.in_episode.get(key):
            return False
        self.in_episode[key] = True
        try:
            push(msg)
        except Exception:
            pass
        return True

    def ok(self, key):
        self.in_episode[key] = False


# -- audit jsonl --------------------------------------------------------------------------
def audit_path(home):
    return os.path.join(home, "logs", "ownbar_audit.jsonl")


def append_audit(home, rec):
    try:
        path = audit_path(home)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
    except Exception:
        pass


# -- latency summary ----------------------------------------------------------------------
def pct(values, q):
    v = sorted(x for x in values if x is not None and math.isfinite(x))
    if not v:
        return None
    i = min(len(v) - 1, max(0, int(math.ceil(q / 100.0 * len(v))) - 1))
    return v[i]


def _ms(a, b):
    try:
        if a in (None, "") or b in (None, ""):
            return None
        return (float(b) - float(a)) * 1000.0
    except (TypeError, ValueError):
        return None


def latency_line(rows):
    """One phone line from broker_orders rows carrying bar_end_ts/send_ts/ack_ts/fill_ts
    (epoch seconds). '' when no row has them."""
    pairs = (("bar->send", "bar_end_ts", "send_ts"), ("send->ack", "send_ts", "ack_ts"),
             ("send->fill", "send_ts", "fill_ts"))
    parts = []
    for name, a, b in pairs:
        vals = [_ms(r.get(a), r.get(b)) for r in rows]
        vals = [x for x in vals if x is not None]
        if vals:
            parts.append(f"{name} p50 {pct(vals, 50):.0f} / p90 {pct(vals, 90):.0f} ms")
    if not parts:
        return ""
    return "latency " + "; ".join(parts)


# -- EXEC LEGS OFF (owner/MANAGER GO 2026-11-25) ---------------------------------------------
# A 5m engine leg whose EXEC leg is off at the executor (qqq_exec config.json "legs_off", plus
# the BOOKS TOGGLE's applied set -- exactly the two lists api/qqq_exec.load_config reads) sends
# no order, so the own-bar pass does not decide it: its CPU goes to the legs that do trade
# (one vCPU on the box). step() then decides it on the REST bar exactly as it decides any leg
# the own bar did not commit -- same rows in its ledger, a few seconds later. Mirrors
# qqq_exec.ENGINE_LEG_MAP (tests/test_ownbar_exec_legs_off.py pins the two together; importing
# qqq_exec here would cost the engine ~4 s). Any doubt -> None -> every leg decided as today.
ENGINE_TO_EXEC = {"ORB_R6": "ORB", "ENGUQ_335": "ENGUQ", "NOISE_382": "NOISE",
                  "NOISE_304": "NOISE", "NOISE_555": "NOISE555", "NOISE_545": "NOISE545"}


def exec_config_dir(home):
    return os.environ.get("EDGELOG_QQQ_EXEC_DIR") or os.path.join(home, "qqq_exec")


def exec_legs_off(home):
    """Set of exec leg names off at the executor, or None when that cannot be read for sure
    (no config.json, unreadable JSON, legs_off not a list) -- the caller then decides every
    leg as today. Never raises."""
    try:
        d = exec_config_dir(home)
        with open(os.path.join(d, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        off = (cfg or {}).get("legs_off") or []
        if not isinstance(off, list):
            return None
        names = {x for x in off if isinstance(x, str)}
        from api import books_toggle
        names |= set(books_toggle.applied_legs_off(d))
        return names
    except Exception:
        return None


def engine_legs_off(home, engine_keys):
    """The engine keys (of `engine_keys`) whose exec leg is off -- set() on any doubt."""
    off = exec_legs_off(home)
    if not off:
        return set()
    return {k for k in engine_keys if ENGINE_TO_EXEC.get(k) in off}
