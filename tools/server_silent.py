"""tools/server_silent.py -- the server-dead alarm (board 460, gap 3), without a new account.

HOW IT WORKS, in time order
  1. While the real-money copy (api/live_copy.py) is installed, every freshness pass in the session
     (every 2 minutes) leaves ONE phone note at the phone-note service, to be delivered in DELAY_S
     (10 minutes), under a fixed name. A new one under the same name replaces the waiting one.
  2. As long as the server runs and the copy ticks, the note is pushed back and never arrives.
  3. When the server, its internet, the copy or the monitor stops, nobody pushes it back: the
     phone rings DELAY_S after the last pass. No other machine is needed.
  4. After the session the waiting note is taken back, unless a share is still held.
PLANNED STOP in the session: a file <home>/qqq_live/PLANNED_STOP with today's date; the next pass
(2 minutes) takes the note back and sets no new one that day. It is ignored while a share is held.
The service's own description of this: docs.ntfy.sh/publish, "Updating scheduled notifications".

TEST after the close: a file <home>/qqq_live/SILENT_TEST with today's date keeps the alarm on
outside the session (only while the copy runs). Then stop the copy or the server and note the
minutes until the phone rings.

Sends at most one request per pass and only every EVERY_S (4 minutes): about 100 on a session day."""
import os
import urllib.request

DELAY_S = 600
EVERY_S = 230                 # just under two passes of the 2-minute timer
COPY_OLD_S = 120.0
NAME = "edgelog-server-silent"
TITLE = "QQQ real money: CHECK NOW"
TEXT = "Webull server silent for 10 minutes. If you hold QQQ, close it in the Webull app."
REHEARSAL_TEXT = ("Webull server silent for 10 minutes. Only a rehearsal, no real order. Do: ask Claude "
                  "(PAPER-WB chat).")


def _request(method, headers=None, body=None, timeout=8):
    """(ok, detail). Never raises, never names the address."""
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic:
        return False, "no phone address"
    server = ((os.environ.get("NTFY_SERVER") or "").strip() or "https://ntfy.sh").rstrip("/")
    head = dict(headers or {})
    token = (os.environ.get("NTFY_TOKEN") or "").strip()
    if token and "CHANGE-ME" not in token:
        head["Authorization"] = f"Bearer {token}"
    try:
        req = urllib.request.Request(f"{server}/{topic}/{NAME}", data=body, headers=head, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 300, f"HTTP {r.status}"
    except Exception as e:
        return False, type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else "")


def push_back(armed):
    return _request("POST", {"Title": TITLE if armed else "QQQ real money: rehearsal",
                             "Priority": "urgent" if armed else "default", "In": f"{DELAY_S}s"},
                    (TEXT if armed else REHEARSAL_TEXT).encode("utf-8"))


def take_back():
    return _request("DELETE")


def drill_wanted(copy_dir, day, name="SILENT_TEST"):
    try:
        with open(os.path.join(copy_dir, name), encoding="utf-8-sig") as f:
            return f.read(32).strip() == day
    except (OSError, UnicodeDecodeError):
        return False


def step(copy, copy_dir, now_epoch, day, in_session, mem, send=push_back, cancel=take_back, log=print):
    """One pass. `copy` = webull_freshness's snap["live_copy"] (None = not installed), `mem` = a dict
    kept between passes. Returns "sent" / "failed" / "silent" / "waiting" / "taken back" / None."""
    real = bool(copy) and bool(copy.get("real", copy.get("armed")))     # ARM_LIVE, or a real share without it
    held = real and bool(copy.get("held"))
    planned = drill_wanted(copy_dir, day, "PLANNED_STOP")
    on = bool(copy) and (held or drill_wanted(copy_dir, day) or (in_session and not planned))
    if not on:
        if not mem.get("waiting"):
            return None
        ok, detail = cancel()
        if ok:
            mem.clear()
        else:
            log(f"[server-silent] the waiting note could not be taken back: {detail}")
        return "taken back" if ok else "failed"
    epoch = copy.get("epoch")
    if epoch is None or now_epoch - float(epoch) > COPY_OLD_S:
        return "silent"                      # the copy does not tick: let the waiting note ring
    if mem.get("armed") == real and 0 <= now_epoch - float(mem.get("at") or 0) < EVERY_S:
        return "waiting"
    ok, detail = send(real)
    if not ok:
        log(f"[server-silent] the note could not be pushed back: {detail}")
        return "failed"
    mem.update(waiting=True, at=now_epoch, armed=real)
    return "sent"
