"""Webull → EDGELOG trade sync (runs on THIS PC inside the runner).

Pulls FILLED stock/ETF orders from the OFFICIAL Webull OpenAPI (app key/secret the
owner generated on webull.com — never the login password), FIFO-pairs the fills into
round-trip trades exactly like nt_sync does for NinjaTrader, and upserts them to
users/{uid}/trades so Webull trades appear in the journal next to the NT ones
(broker:'Webull' → the ACCOUNT pill shows up automatically in the web app).

QUOTA RULE (owner, 2026-07-04): the pull runs ONCE PER CALENDAR DAY (New York date)
— the owner is on the free Firestore plan. The runner may call sync_trades() every
loop; this module gates itself via the local state file and returns instantly on
all but the first call of the day. Firestore writes use the same content-hash skip
as nt_sync, so steady-state days write ~0 docs.

SECRETS: credentials live OUTSIDE the repo in C:\\EdgeLog\\webull_keys.json (this
repo auto-pushes to GitHub — nothing secret may live in it). The SDK's 2FA token is
kept in C:\\EdgeLog\\webull_token\\. Neither path is ever written to Firestore.

Stock math (NOT the futures tick math): gross = (exit-entry)*dir*shares.
Webull US stock commission is $0; the regulatory sell-side fees (SEC/TAF, pennies) come with
each order as a list (_fee_total).

THE KEPT LIST (2026-12-30). Trades and the holdings check are built from every fill seen so far,
kept in the local state file, not from the last pull: a share held longer than the 7-day pull
lost its trade, or became a false short. Rules:
  * a pull reaches back to the last COMPLETE one, so the list has no holes; an incomplete pull
    writes nothing and is made again;
  * the list starts with one 180-day read after the close (`base_from`). Before that, and after a
    day too full to read, a trade is saved only when list and holdings agree on the name;
  * a plain SELL never opens a short (Webull's own side for that is SHORT): more sold than the
    list has bought = the buy is not known, no trade is saved;
  * a trade already in the journal is never written over by one with fewer shares; those saved
    before this version (`frozen`) are never written again.
"""
import os
import json
import time
import hashlib
from datetime import datetime, timedelta, timezone

from .nt_sync import _split_crossings   # shared position-flip splitter (close + new open)
from .nt_sync import owner_safe         # never re-send blank owner fields for an existing trade

# EXCHANGE CLOCK - REFUSE AT IMPORT, NEVER FALL BACK (board 278 finding 4A, owner GO 2026-12-11).
# This used to be a try/except that set the zone to None when zoneinfo was unavailable, and every
# use site below then had a branch returning a UTC time instead. A missing tz database therefore
# did not fail: it silently returned UTC, 4 or 5 hours off, by a margin that changes with the
# season. In the live path that dated a 20:00 ET after-hours fill (01:00 UTC) on the WRONG day.
# Source: the clock defect of alphaXiv 2610.21846 (defect 4) crossed with its defect 5 (a missing
# input falling back to a neutral-looking value). zoneinfo ships with 3.9+ and this repo runs
# 3.13, so this import cannot fail in a working install - and if it ever does, stopping is the
# only safe answer.
#
# The `_NY is None` / `is not None` guards further down are NOT removed here, deliberately: the
# zone can no longer be None, so each is a dead branch, and sweeping ~20 of them through the live
# order path would be a far larger diff than the fix needs. They are a tidy-up, not a defect.
from zoneinfo import ZoneInfo

_NY = ZoneInfo("America/New_York")   # never None: see the banner above

import logging
# Keep secrets out of runner.log: on any API error the SDK's client logger dumps the full
# signed request — including x-app-key and x-access-token — at ERROR level. Silence only
# that logger; our own log() lines and the SDK's already-masked token INFO stay visible.
logging.getLogger("webull.core.client").setLevel(logging.CRITICAL)

DEFAULT_KEYS = os.environ.get("EDGELOG_WEBULL_KEYS", r"C:\EdgeLog\webull_keys.json")
TOKEN_DIR = os.environ.get("EDGELOG_WEBULL_TOKEN_DIR", r"C:\EdgeLog\webull_token")
_PLACEHOLDERS = ("", "PASTE_APP_KEY_HERE", "PASTE_APP_SECRET_HERE")


def _state_path(keys_path):
    return os.path.join(os.path.dirname(keys_path) or ".", ".webull_sync_state.json")


def _ny_now():
    """Current wall time in New York (the journal's session timezone)."""
    return datetime.now(_NY) if _NY else datetime.utcnow()


def _ny_today():
    """Today's date string in New York (the journal's session timezone)."""
    return _ny_now().strftime("%Y-%m-%d")


# The day's pull only counts as FINAL once it happened after the close — a sync that
# fires at 00:00 NY sees an empty pre-market window, and gating on the calendar day
# alone would then lock out everything traded later that session (the "my trade isn't
# showing" bug). Before the close we re-pull on a slow timer instead.
FINAL_AFTER = (16, 15)      # NY hh,mm — regular session + settle margin
INTRADAY_MIN = 30           # minutes between pre-close re-pulls


def _bar_end_now(now_ny=None):
    """True from 15 s before to 90 s after the end of a 5-minute bar in the session. The server asks Webull for
    prices then, with the same key, and Webull allows 10 sign-ins in 10 s for it: a pull waits (board 479)."""
    n = now_ny or _ny_now()
    s = (n.minute % 5) * 60 + n.second
    return n.weekday() < 5 and (9, 30) <= (n.hour, n.minute) < (16, 2) and (s < 90 or s >= 285)


def _is_final_time(now_ny=None):
    n = now_ny or _ny_now()
    return (n.hour, n.minute) >= FINAL_AFTER


def load_keys(keys_path=DEFAULT_KEYS):
    """Return {app_key, app_secret, region, backfill_days} or None if not configured."""
    if not os.path.exists(keys_path):
        return None
    try:
        cfg = json.load(open(keys_path, encoding="utf-8"))
    except Exception:
        return None
    ak = (cfg.get("app_key") or "").strip()
    sk = (cfg.get("app_secret") or "").strip()
    if ak in _PLACEHOLDERS or sk in _PLACEHOLDERS:
        return None   # template not filled in yet — silently disabled
    return {"app_key": ak, "app_secret": sk,
            "region": (cfg.get("region") or "us").strip().lower(),
            # ~180d is the API's max query window (wider → OAUTH_OPENAPI_PARAM_ERR);
            # it also comfortably covers this account's full history (starts 2026-01-12).
            "backfill_days": int(cfg.get("backfill_days") or 180)}


# ── Webull API pull ────────────────────────────────────────────────

def _client(keys):
    """Build TradeClient from the official SDK. Import inside so the runner still
    starts when the SDK isn't installed (sync just logs a hint and skips)."""
    from webull.core.client import ApiClient
    from webull.trade.trade_client import TradeClient
    # Bound the re-auth wait: if the saved token lapses (PC off >2 wks) the SDK would
    # otherwise poll for 2FA approval for 5 MINUTES, stalling the shared runner loop
    # (and the NinjaTrader sync with it). Cap it at ~15s so Webull fails fast instead;
    # plus per-call HTTP timeouts. Normal daily runs load a valid token and never wait.
    api = ApiClient(keys["app_key"], keys["app_secret"], keys["region"],
                    token_check_duration_seconds=15, token_check_interval_seconds=5,
                    connect_timeout=10, timeout=25)
    # Persist the SDK's 2FA/access token OUTSIDE the repo so unattended daily runs
    # keep working after the one-time verification.
    try:
        os.makedirs(TOKEN_DIR, exist_ok=True)
        api.set_token_dir(TOKEN_DIR)
    except Exception:
        pass
    # The SDK attaches a TimedRotatingFileHandler on ./webull_trade_sdk.log unless a logger is
    # already marked as set. Five runner processes (primary + 4 workers) share this CWD, so the
    # hourly rotation's os.rename hit WinError 32 (file held by the other four) and dumped a
    # traceback into runner.log every hour (seen 2026-09-08). Mark it set and log to nothing.
    api._file_logger_set = True
    import logging as _lg; _lg.getLogger('webull.core').addHandler(_lg.NullHandler())
    return TradeClient(api)


def _field(o, *names, default=None):
    """First non-empty value among candidate key names (Webull payloads vary by
    region/version — same defensive style as the web app's importCSV gc2())."""
    for n in names:
        v = o.get(n)
        if v not in (None, ""):
            return v
    return default


def _parse_when(v):
    """Webull time → naive NY-local datetime. Accepts epoch s/ms, ISO, or US format."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()):
            ts = float(v)
            if ts > 1e12:
                ts /= 1000.0
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.astimezone(_NY).replace(tzinfo=None) if _NY else dt.replace(tzinfo=None)
    except Exception:
        pass
    s = str(v).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.astimezone(_NY).replace(tzinfo=None) if _NY else dt.replace(tzinfo=None)
        except ValueError:
            continue
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def _extract_orders(payload):
    """Order-history page payload → flat list of order dicts. Handles the shapes
    seen across Webull docs: a bare list, {'orders':[...]}, {'data':[...]},
    {'items':[...]} — and unwraps combo groups that nest 'orders'/'items'/'legs'."""
    if payload is None:
        return []
    if isinstance(payload, dict):
        for k in ("orders", "data", "items", "order_list", "orderList"):
            if isinstance(payload.get(k), list):
                payload = payload[k]
                break
        else:
            payload = [payload]
    flat = []
    for o in payload:
        if not isinstance(o, dict):
            continue
        nested = None
        for k in ("orders", "items", "legs"):
            if isinstance(o.get(k), list) and o[k] and isinstance(o[k][0], dict):
                nested = o[k]
                break
        # unwrap only when children look like real orders (have their own qty/price)
        if nested and any(_field(c, "filled_quantity", "filled_qty", "filledQuantity") for c in nested):
            flat.extend(nested)
        else:
            flat.append(o)
    return flat


def _fee_total(v):
    """Dollars in Webull's `fees` / `commission`: a number, a list of {type, actual_value,
    receivable_value}, or {actual_commission, receivable_commission} ({} / [] = none). The list
    was read as 0.00 until 2026-12-30."""
    if isinstance(v, (list, tuple)):
        return sum(_fee_total(x) for x in v)
    if isinstance(v, dict):
        v = _field(v, "actual_value", "actual_commission", "receivable_value",
                   "receivable_commission", default=0)
    try:
        return abs(float(v or 0))
    except (TypeError, ValueError):
        return 0.0


def _order_to_fill(o):
    """One FILLED Webull order → a fill dict for FIFO pairing. None if not a fill."""
    status = str(_field(o, "order_status", "status", "orderStatus", default="")).upper()
    if status and ("FILL" not in status):     # FILLED / PARTIAL_FILLED pass; WORKING etc. drop
        return None
    qty = _field(o, "filled_quantity", "filled_qty", "filledQuantity", "filled")
    px = _field(o, "avg_filled_price", "avg_fill_price", "avgFilledPrice", "filled_price",
                "filledPrice", "avg_price", "avgPrice")
    side = str(_field(o, "side", "action", "order_side", default="")).upper()
    sym = str(_field(o, "symbol", "ticker", "disSymbol", default="")).upper().strip()
    when = _parse_when(_field(o, "filled_time", "filledTime", "filled_at", "update_time",
                              "updateTime", "place_time", "placeTime", "create_time"))
    itype = str(_field(o, "instrument_type", "instrumentType", "security_type", default="EQUITY")).upper()
    try:
        qty = float(qty); px = float(px)
    except (TypeError, ValueError):
        return None
    if qty <= 0 or px <= 0 or not sym or side not in ("BUY", "SELL", "SHORT") or when is None:
        return None
    if itype not in ("EQUITY", "ETF", "STOCK", ""):
        return None                            # options/crypto out of scope (stocks/ETFs only)
    # Real per-fill cost: Webull US stock commission is $0, but sells carry small
    # regulatory fees (SEC/TAF). Both fields ship in the payload — sum them so the
    # journal's fee column is honest (commission is ~always 0, so no double-count).
    fee = sum(_fee_total(_field(o, fk, default=0)) for fk in ("fees", "commission"))
    return {
        "exec_id": str(_field(o, "order_id", "orderId", "client_order_id", "clientOrderId",
                              default="")) or None,
        "dt": when, "symbol": sym, "action": "BUY" if side == "BUY" else "SELL",
        "short": side == "SHORT",
        "qty": qty, "price": px, "fee": round(fee, 4),
        "account": str(_field(o, "account_id", "accountId", default="")),
    }


FULL_ANSWER = 90        # Webull hands back about 100 orders however long the window is


READ_LIMIT_SEC = 120    # a pull stops asking after this long (it runs in the PC's main loop)


def fetch_fills(keys, start_date, end_date, log=print, page_size=100, gaps=None, full=None):
    """Pull FILLED stock/ETF fills from every Webull account on the key.

    An answer holds only about 100 orders, cancelled ones included, with orders missing in
    between (seen 2026-12-30: 180 days asked, 108 orders back, 9 of 47 fills lost their other
    half). Its cursor pagination is fragile (replaying the tail cursor returns ORDER_NOT_FOUND),
    so a window that comes back full (FULL_ANSWER) is asked again in halves, down to one day.
    The API's max window is ~180 days (wider: OAUTH_OPENAPI_PARAM_ERR).
    Per-account failures (PARAM_ERR on unsupported account types, TOO_MANY_REQUESTS) are
    caught and skipped so one bad account never sinks the whole pull. `gaps` (a list) gets one
    line per piece that could not be read whole: then the fills are NOT complete. `full` (a
    list) takes the single days that are too full to read, as [account, day], instead."""
    from webull.core.exception.exceptions import ServerException
    gaps = [] if gaps is None else gaps
    tc = _client(keys)
    try:
        accts = _extract_orders(tc.account_v2.get_account_list().json())
    except Exception as e:
        raise RuntimeError(f"get_account_list failed: {type(e).__name__}: {e}")

    t0 = time.monotonic()

    def ask(acct_id, d0, d1):
        """The orders of [d0, d1), or None when it was not read."""
        for attempt in range(3):
            if time.monotonic() - t0 > READ_LIMIT_SEC:
                gaps.append(f"{d0}..{d1} not read: time limit")
                return None
            time.sleep(1.5)                      # stay inside the ~2 req / 2 s trade limit
            try:
                res = tc.order_v2.get_order_history(acct_id, page_size=page_size,
                                                    start_date=d0, end_date=d1)
                return _extract_orders(res.json())
            except ServerException as e:
                code = ""
                try:
                    code = e.get_error_code() or ""
                except Exception:
                    pass
                if "TOO_MANY_REQUESTS" in code and attempt < 2:
                    time.sleep(3.0); continue    # transient rate limit — back off and retry
                log(f"  [webull] acct ...{str(acct_id)[-4:]} skipped: {code or e}")
                if "PARAM_ERR" not in code:      # PARAM_ERR = an account type without orders
                    gaps.append(f"{d0}..{d1} not read")
                return None
            except Exception as e:
                log(f"  [webull] acct ...{str(acct_id)[-4:]} error: {type(e).__name__}: {e}")
                gaps.append(f"{d0}..{d1} not read")
                return None

    def whole(acct_id, d0, d1, label):
        orders = ask(acct_id, d0, d1)
        if orders is None or len(orders) < FULL_ANSWER:
            return orders or []
        a, b = datetime.strptime(d0, "%Y-%m-%d"), datetime.strptime(d1, "%Y-%m-%d")
        days = (b - a).days
        if days <= 1:
            if full is None:
                gaps.append(f"{d0} full ({len(orders)} orders)")
            else:
                full.append([label, d0])
            return orders
        mid = (a + timedelta(days=days // 2)).strftime("%Y-%m-%d")
        return whole(acct_id, d0, mid, label) + whole(acct_id, mid, d1, label)

    fills, first_sample_logged = [], False
    for a in accts:
        acct_id = _field(a, "account_id", "accountId", "id")
        if not acct_id:
            continue
        acct_num = str(_field(a, "account_number", "accountNumber", default=""))
        label = "Webull-" + acct_num[-4:] if len(acct_num) >= 4 else "Webull"
        orders = whole(acct_id, start_date, end_date, label)
        if not orders:
            continue
        if not first_sample_logged:
            log(f"  [webull] payload fields: {sorted(orders[0].keys())}")
            first_sample_logged = True
        for o in orders:
            f = _order_to_fill(o)
            if f and not any(x["exec_id"] == f["exec_id"] and x["dt"] == f["dt"] for x in fills):
                f["account"] = label
                fills.append(f)
    return fills


def fetch_balance(keys, log=print):
    """Sum current net-liquidation + cash across the stock/ETF (non-futures) accounts —
    the live value behind the 'Webull' pill. The API has NO deposit history, so the web
    derives Webull's starting equity from this snapshot (start = net_liq − realized P&L).
    Returns {net_liq, cash} or None if unavailable. Futures accounts are excluded (owner
    keeps Webull stocks-only)."""
    from webull.core.exception.exceptions import ServerException
    tc = _client(keys)
    try:
        accts = _extract_orders(tc.account_v2.get_account_list().json())
    except Exception:
        return None
    net = cash = 0.0
    found = False
    for a in accts:
        atype = str(_field(a, "account_type", "accountType", default="")).upper()
        if "FUTURE" in atype:
            continue
        aid = _field(a, "account_id", "accountId", "id")
        if not aid:
            continue
        time.sleep(1.2)
        try:
            b = tc.account_v2.get_account_balance(aid).json()
        except (ServerException, Exception) as e:  # noqa: B014 — never let balance sink the sync
            log(f"  [webull] balance ...{str(aid)[-4:]} skipped: {type(e).__name__}")
            continue
        try:
            net += float(_field(b, "total_net_liquidation_value", "net_liquidation",
                                "netLiquidation", default=0) or 0)
            cash += float(_field(b, "total_cash_balance", "cash_balance",
                                 "cashBalance", default=0) or 0)
            found = True
        except (TypeError, ValueError):
            pass
    return {"net_liq": round(net, 2), "cash": round(cash, 2)} if found else None


def _open_positions(fills):
    """Net share position per symbol implied by the fills (non-zero = still open)."""
    pos = {}
    for f in fills:
        d = f["qty"] if f["action"] == "BUY" else -f["qty"]
        pos[f["symbol"]] = pos.get(f["symbol"], 0.0) + d
    return {s: round(q, 4) for s, q in pos.items() if abs(q) > 1e-6}


def fetch_positions(keys, log=print):
    """Live open positions {symbol: net_qty} across the non-futures accounts — the
    broker's own view, used to reconcile against the fills-implied position. {} = flat."""
    tc = _client(keys)

    def ask(call):
        """One repeat after a few seconds: a single busy answer must not cost the comparison."""
        try:
            return _extract_orders(call().json())
        except Exception as e:
            log(f"  [webull] holdings read failed once, asked again: {type(e).__name__}")
            time.sleep(4.0)
            return _extract_orders(call().json())

    try:
        accts = ask(tc.account_v2.get_account_list)
    except Exception:
        return None
    out, sample = {}, False
    for a in accts:
        atype = str(_field(a, "account_type", "accountType", default="")).upper()
        if "FUTURE" in atype:
            continue
        aid = _field(a, "account_id", "accountId", "id")
        if not aid:
            continue
        time.sleep(1.2)
        try:
            items = ask(lambda: tc.account_v2.get_account_position(aid))
        except Exception as e:
            log(f"  [webull] positions ...{str(aid)[-4:]} not read: {type(e).__name__}")
            return None              # part of the holdings is not "flat"
        for it in items:
            if not sample:  # one-time field-shape log (positions are empty when flat)
                log(f"  [webull] position fields: {sorted(it.keys())}")
                sample = True
            sym = str(_field(it, "symbol", "ticker", "disSymbol", default="")).upper().strip()
            try:
                q = float(_field(it, "quantity", "qty", "position", "shares", default=0) or 0)
            except (TypeError, ValueError):
                continue
            if not sym or q == 0:
                continue
            if "SHORT" in str(_field(it, "side", "position_side", "positionSide", default="")).upper():
                q = -abs(q)
            out[sym] = out.get(sym, 0.0) + q
    return {s: round(q, 4) for s, q in out.items() if abs(q) > 1e-6}


def keep(kept, fills, new):
    """The kept list {order id: fill} with `fills` added; the newest read of an order wins (a
    part fill grows). new = seen by a daily pull: only such a sale may still make a trade; the
    fills of the long read are there to explain it."""
    out = dict(kept or {})
    for f in fills:
        dt = f["dt"].isoformat()
        k = f.get("exec_id") or f"{dt}|{f['symbol']}|{f['action']}|{f['qty']}"
        out[k] = {**{x: f.get(x) for x in ("symbol", "action", "qty", "price", "fee", "account",
                                           "exec_id", "short")},
                  "dt": dt, "new": bool(new or (out.get(k) or {}).get("new"))}
    return out


def known_trips(kept, full_days=()):
    """(fills of the round trips that are known from first to last fill, unmatched sales).
    Per account and name, from flat to flat. A plain SELL of more than the list has bought means
    that a buy is not known: that round trip is left out whole. A day too full to read ends
    whatever was open: nothing across it is known."""
    lost_days, groups, out, unmatched = {tuple(x) for x in full_days}, {}, [], []
    for v in kept.values():
        groups.setdefault((v["account"], v["symbol"]), []).append(
            dict(v, dt=datetime.fromisoformat(v["dt"])))
    for (account, _sym), grp in groups.items():
        # same moment: the buy first, unless the sale opens a short
        grp.sort(key=lambda f: (f["dt"], f["action"] == "SELL" and not f["short"]))
        trip, pos = [], 0.0
        for f in grp:
            if (account, f["dt"].strftime("%Y-%m-%d")) in lost_days:
                trip, pos = [], 0.0
                continue
            if f["action"] == "SELL" and not f["short"] and f["qty"] > pos + 1e-6:
                unmatched.append(f)
                trip, pos = [], 0.0
                continue
            trip.append(f)
            pos += f["qty"] if f["action"] == "BUY" else -f["qty"]
            if abs(pos) < 1e-6:
                out += trip
                trip, pos = [], 0.0
    return out, unmatched


_ASK = object()


def _mismatches(fills, brk):
    jrnl = _open_positions(fills)
    return [{"symbol": s, "broker": brk.get(s, 0.0), "log": jrnl.get(s, 0.0)}
            for s in sorted(set(brk) | set(jrnl))
            if abs(brk.get(s, 0.0) - jrnl.get(s, 0.0)) > 1e-4]


def reconcile(fills, keys, log=print, brk=_ASK, sure=True):
    """Compare the broker's live positions to the fills-implied positions — an INDEPENDENT
    integrity check: a mismatch means a fill probably failed to sync. Returns a dict for
    meta/webull_sync, or None if positions couldn't be read. `fills` = the kept list. sure=False:
    the list is not known whole, so a mismatch is no finding and None is returned."""
    if brk is _ASK:
        brk = fetch_positions(keys, log=log)
    if brk is None:
        return None
    seen = {f["symbol"] for f in fills if f.get("new")}
    # shares left over only in the long read, of a name not held: no trade of ours, no finding
    mism = [m for m in _mismatches(fills, brk) if m["broker"] or m["symbol"] in seen]
    if mism and not sure:
        log("  [webull] fills not complete, no comparison with the holdings")
        return None
    return {"ok": not mism, "flat": not brk, "mismatches": mism,
            "positions": brk, "checked_at": time.time()}


def drift_text(recon):
    """The one plain ASCII line for a reconcile drift: 'QQQ Webull 6 vs journal 0; ...'.
    ASCII on purpose (MANAGER #128, 2026-10-11): the PC runner's console is cp1252, and a
    warning-sign glyph in this line raised UnicodeEncodeError on every cycle -- the reconcile
    itself had run, but the runner logged 'reconcile failed' and the drift was never shown."""
    parts = []
    for m in (recon or {}).get("mismatches") or []:
        parts.append(f"{m.get('symbol')} Webull {m.get('broker', 0.0):g} vs journal "
                     f"{m.get('log', 0.0):g}")
    return "; ".join(parts) or "no detail"


def reconcile_and_log(fills, keys, log=print, **kw):
    """reconcile() plus its log line; the result (or None) for meta/webull_sync. A failure to
    READ positions logs 'reconcile failed'; a drift logs 'WARNING reconcile drift: ...' -- and
    a log callable that cannot print a character can never turn a finished reconcile into a
    'failed' one (the result is kept). Never raises."""
    try:
        recon = reconcile(fills, keys, log=log, **kw)
    except Exception as e:
        try:
            log(f"  [webull] reconcile failed: {type(e).__name__}: {e}")
        except Exception:
            pass
        return None
    if recon and not recon["ok"]:
        try:
            log(f"  [webull] WARNING reconcile drift: {drift_text(recon)}")
        except Exception:
            pass
    return recon


# ── FIFO pairing (stock math) ──────────────────────────────────────

def build_trades(fills):
    """FIFO position tracking → round-trip trades per (account, symbol).
    Same open→flat pairing as nt_sync.build_trades, but with STOCK P&L:
    gross = (exit-entry)*dir*shares, full symbol kept (no futures getBase)."""
    groups = {}
    for i, f in enumerate(fills):
        f["_i"] = i
        groups.setdefault((f["account"], f["symbol"]), []).append(f)

    trades = []
    for (account, symbol), grp in groups.items():
        grp.sort(key=lambda f: (f["dt"], f["_i"]))
        grp = _split_crossings(grp)          # split position flips into close + new open
        pos = 0.0
        entry_qty = entry_notional = exit_qty = exit_notional = 0.0
        entry_dt = exit_dt = None
        entry_side = None
        entry_oid = close_exec_id = ""
        fee_acc = 0.0                          # regulatory fees across the open round-trip

        for f in grp:
            delta = f["qty"] if f["action"] == "BUY" else -f["qty"]
            new_pos = pos + delta
            adding = pos == 0 or (delta > 0) == (pos > 0)
            if adding:
                if pos == 0:
                    entry_side = "LONG" if f["action"] == "BUY" else "SHORT"
                    entry_oid = f["exec_id"] or ""
                    entry_dt = f["dt"]
                    entry_qty = abs(delta)
                    entry_notional = f["price"] * abs(delta)
                    exit_qty = exit_notional = 0.0
                    exit_dt = None
                    fee_acc = f.get("fee", 0.0)
                else:
                    entry_qty += abs(delta)
                    entry_notional += f["price"] * abs(delta)
                    fee_acc += f.get("fee", 0.0)
            else:
                closing = min(abs(delta), abs(pos))
                exit_qty += closing
                exit_notional += f["price"] * closing
                exit_dt = f["dt"]
                close_exec_id = f["exec_id"] or ""
                fee_acc += f.get("fee", 0.0)

            if pos != 0 and new_pos == 0:
                avg_entry = entry_notional / entry_qty if entry_qty else 0.0
                avg_exit = exit_notional / exit_qty if exit_qty else 0.0
                d = 1 if entry_side == "LONG" else -1
                gross = round((avg_exit - avg_entry) * d * entry_qty, 2)
                fees = round(fee_acc, 2)        # SEC/TAF; Webull US commission is $0
                dur_sec = max(0, int((exit_dt - entry_dt).total_seconds())) if entry_dt and exit_dt else None
                trades.append({
                    "doc_id": "wb_" + _safe_id(close_exec_id or f"{account}{symbol}{entry_dt}{avg_exit}"),
                    "date": entry_dt.strftime("%Y-%m-%d"),
                    "symbol": symbol,
                    "type": entry_side,
                    "entry": round(avg_entry, 4),
                    "exit": round(avg_exit, 4),
                    "size": int(entry_qty) if entry_qty == int(entry_qty) else entry_qty,
                    "fees": fees,
                    "grossPnl": gross,
                    "pnl": round(gross - fees, 2),
                    "setup": "—", "grade": "—", "timeframe": "—",
                    "notes": "", "chartUrl": "",
                    "durationMins": (dur_sec // 60) if dur_sec is not None else None,
                    "durationSecs": dur_sec,
                    "entryTime": entry_dt.strftime("%H:%M"),
                    "exitTime": exit_dt.strftime("%H:%M") if exit_dt else None,
                    "orderId": entry_oid,
                    # Map open/close order ids onto the journal's buy/sell columns by
                    # direction, so Webull rows populate BUY ORD / SELL ORD like NT does.
                    "buyOrderId": entry_oid if entry_side == "LONG" else close_exec_id,
                    "sellOrderId": close_exec_id if entry_side == "LONG" else entry_oid,
                    "source": "Webull API",
                    "assetType": "stock",
                    "account": account,
                    "broker": "Webull",
                    "wbOrderId": close_exec_id,
                })
                pos = 0.0
                entry_qty = entry_notional = exit_qty = exit_notional = 0.0
                entry_dt = exit_dt = None
                entry_side = None
                entry_oid = close_exec_id = ""
                fee_acc = 0.0
                continue
            pos = new_pos
    return trades


def _safe_id(s):
    s = str(s)
    cleaned = "".join(c if (c.isalnum() or c in "-_") else "-" for c in s)
    return cleaned[:200] or hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def _trade_hash(t):
    key = json.dumps({k: t.get(k) for k in
                      ("date", "symbol", "type", "entry", "exit", "size", "fees", "pnl")},
                     sort_keys=True, default=str)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _save_state(sp, state):
    """Whole or not at all: a broken state file would start the 180-day import again."""
    try:
        with open(sp + ".tmp", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(sp + ".tmp", sp)
    except Exception:
        pass


def _pull_start(state, now, backfill_days):
    """(first day of this pull, True when it joins the last complete one). At least 7 days of
    overlap (idempotent doc ids make it free), further back after a pause."""
    back = timedelta(days=backfill_days)
    last = state.get("whole_to") or state.get("last_run_day")
    if not last:
        return (now - back).strftime("%Y-%m-%d"), False
    last = datetime.strptime(last, "%Y-%m-%d") - timedelta(days=1)
    start = min(now - timedelta(days=7), last)
    return max(start, now - back).strftime("%Y-%m-%d"), last >= now - back


# ── daily-gated sync entrypoint (called from the runner loop) ──────

def sync_trades(db, uid, keys_path=DEFAULT_KEYS, log=print, force=False):
    """Once-per-NY-day Webull pull → upsert round-trips to users/{uid}/trades.
    Safe to call every runner loop: returns {'skipped': reason} instantly when
    already ran today, keys missing, or SDK not installed."""
    keys = load_keys(keys_path)
    if not keys:
        return {"skipped": "no-keys"}          # template unfilled / file missing

    sp = _state_path(keys_path)
    try:
        state = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    except Exception:
        state = {}
    today = _ny_today()
    final_now = _is_final_time()
    # Done for the day only if today's pull already ran AFTER the close.
    if not force and state.get("last_run_day") == today and state.get("last_run_final"):
        return {"skipped": "already-ran-today"}
    # Pre-close: re-pull on a slow timer so same-day trades land without a manual
    # "Sync now". Costs ZERO Firestore reads (the written-set cursor is local); the
    # only writes are changed trades + one status doc.
    if not force and time.time() - float(state.get("last_sync") or 0) < INTRADAY_MIN * 60:
        return {"skipped": "throttled"}
    # After a failed pull (e.g. token lapsed → needs 2FA re-approval) back off ~30 min
    # instead of retrying — and blocking the runner ~15s — on every 20s loop pass.
    if not force and time.time() < float(state.get("fail_until", 0) or 0):
        return {"skipped": "backoff"}
    if not force and _bar_end_now():
        return {"skipped": "bar-end"}

    try:
        import webull  # noqa: F401 — presence check only
    except ImportError:
        log("  [webull] SDK missing - pip install --upgrade webull-openapi-python-sdk")
        return {"skipped": "sdk-missing"}

    from firebase_admin import firestore

    first = not state.get("last_run_day")
    start, joined = _pull_start(state, datetime.now(), keys["backfill_days"])
    # get_order_history end_date is EXCLUSIVE (verified: end=today returns 0 of today's
    # orders; end=tomorrow returns them) — so query through TOMORROW to include today's trades.
    end = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    try:
        gaps, full = [], []
        fills = fetch_fills(keys, start, end, log=log, gaps=gaps, full=full)
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        u = msg.upper()
        reauth = ("TOKEN" in u) or ("NORMAL" in u) or ("VERIF" in u) or ("INIT_TOKEN" in u)
        log(f"  [webull] pull failed{' - token needs re-approval in the Webull app' if reauth else ''}: {msg}")
        # back off ~30 min so we don't re-block the runner every loop; surface for the UI
        state["fail_until"] = time.time() + 1800
        _save_state(sp, state)
        try:
            db.collection("users").document(uid).collection("meta").document("webull_sync").set(
                {"last_error": msg, "reauth_needed": bool(reauth), "last_error_at": time.time()},
                merge=True)
        except Exception:
            pass
        return {"error": msg, "reauth_needed": bool(reauth)}

    meta_ref = db.collection("users").document(uid).collection("meta").document("webull_sync")
    if gaps:             # not complete: no trade, no comparison, the day stays open
        log(f"  [webull] pull not complete, nothing saved: {'; '.join(gaps)[:200]}")
        state.update(last_sync=time.time(), last_run_final=False)
        _save_state(sp, state)
        try:
            meta_ref.set({"last_sync": time.time(), "compare": "not complete",
                          "recon": firestore.DELETE_FIELD}, merge=True)
        except Exception as e:
            log(f"  [webull] status write failed: {e}")
        return {"added": 0, "updated": 0, "total": 0, "fills": len(fills), "incomplete": True}

    written = state.get("written") or {}
    # saved before this version: never written again (they carry no fees; the owner knows them)
    frozen = set(sorted(written) if state.get("frozen") is None else state["frozen"])
    sizes = dict(state.get("sizes") or {})
    kept = keep(state.get("kept") if joined else {}, fills, True)
    full_days = [list(x) for x in sorted({tuple(x) for x in (state.get("full_days") or []) + full})]
    base_from = start if first else (state.get("base_from") if joined else None)
    base_try = state.get("base_try")
    try:
        brk = fetch_positions(keys, log=log)
    except Exception as e:
        brk = None
        log(f"  [webull] reconcile failed: {type(e).__name__}: {e}")
    # THE LONG READ: the kept list needs one, after the close, tried once a day until it is whole
    if not base_from and final_now and base_try != today:
        base_try, miss, old_full = today, [], []
        b0 = (datetime.now() - timedelta(days=keys["backfill_days"])).strftime("%Y-%m-%d")
        try:
            old = fetch_fills(keys, b0, end, log=log, gaps=miss, full=old_full)
        except Exception as e:
            miss.append(f"not read: {type(e).__name__}")
        if miss:
            log(f"  [webull] older fills not complete: {'; '.join(miss)[:200]}")
        else:
            kept, base_from = keep(kept, old, False), b0
            full_days = [list(x) for x in sorted({tuple(x) for x in full_days + old_full})]

    # LEFTOVERS: the list still counts shares of a name Webull does not hold (a reverse split, a
    # sale Webull left out). It stands on the page for a week; kept for ever it would warn for ever
    # and block the name's next trades. A week, so that one wrong empty answer drops nothing.
    left = dict(state.get("left") or {})
    if base_from and final_now and brk is not None:
        fresh = {f["symbol"] for f in fills}
        left = {m["symbol"]: left.get(m["symbol"], today) for m in _mismatches(kept.values(), brk)
                if not m["broker"]}
        week = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        stale = {n for n, since in left.items() if since <= week and n not in fresh}
        if stale:
            log(f"  [webull] old fills that do not add up are dropped: {', '.join(sorted(stale))}")
            kept = {k: v for k, v in kept.items() if v["symbol"] not in stale}
            left = {n: d for n, d in left.items() if n not in stale}

    sure = bool(base_from) and not full_days
    known, unmatched = known_trips(kept, full_days)
    # a name is good when list and holdings agree; with a whole list it is enough that Webull does
    # not hold shares the list cannot explain
    off = None if brk is None else {m["symbol"] for m in _mismatches(kept.values(), brk)
                                    if m["broker"] or not sure}
    trades, held_back = [], set()
    for t in build_trades(known):
        if not (kept.get(t["wbOrderId"]) or {}).get("new"):
            continue                     # closed before the first pull: not this import's trade
        if t["symbol"] not in off if off is not None else sure:
            trades.append(t)
        elif t["doc_id"] not in written:
            held_back.add(t["symbol"])
    alone = {f["symbol"] for f in unmatched if f["new"]}
    if held_back or alone:
        log(f"  [webull] no trade saved, fills not known whole: {', '.join(sorted(held_back | alone))}")
    col = db.collection("users").document(uid).collection("trades")
    added = updated = pending = 0
    batch = db.batch()
    todo = []
    for t in trades:
        h = _trade_hash(t)
        prev = written.get(t["doc_id"])
        if prev == h or t["doc_id"] in frozen or t["size"] < sizes.get(t["doc_id"], 0):
            continue
        doc = {k: v for k, v in t.items() if k != "doc_id"}
        doc["createdAt"] = firestore.SERVER_TIMESTAMP
        doc["wbSync"] = True
        todo.append((t["doc_id"], doc, h, prev))
    safe = dict(owner_safe(db, col, [(i, d) for i, d, _h, _p in todo]))
    for doc_id, _doc, h, prev in todo:
        written[doc_id] = h
        if prev is None and "createdAt" not in safe[doc_id]:
            frozen.add(doc_id)           # in the journal, but not by this list: leave it alone
            continue
        batch.set(col.document(doc_id), safe[doc_id], merge=True)
        sizes[doc_id] = safe[doc_id]["size"]
        added += 1 if prev is None else 0
        updated += 0 if prev is None else 1
        pending += 1
        if pending >= 400:
            batch.commit(); batch = db.batch(); pending = 0
    if pending:
        batch.commit()
    # THE WEBSITE'S TRADES INDEX (2026-11-19). The page no longer listens to all 108 trade
    #   documents - it reads meta/trades_index, 3 reads instead of 108 every time a tab opens or a
    #   listener re-attaches. The index only knows what it is told, so every path that writes a
    #   trade says so here, AFTER the real write, once for the whole batch. It never raises: the
    #   trade is already saved, and the page falls back to the collection if the index is stale.
    if todo:
        try:
            from api import trades_index as _tix
            _tix.note(db, uid, [i for i, _d, _h, _p in todo])
        except Exception as _e:
            print('[wb-sync] trades index not updated: %s: %s' % (type(_e).__name__, _e))

    state = {"written": written, "frozen": sorted(frozen), "sizes": sizes, "kept": kept,
             "full_days": full_days, "left": left, "base_from": base_from, "base_try": base_try,
             "whole_to": datetime.now().strftime("%Y-%m-%d"),
             "last_run_day": today, "last_sync": time.time(), "last_run_final": final_now,
             "total_trades": len(written), "fills": len(fills), "fail_until": 0}
    _save_state(sp, state)

    # current account value → lets the web show a real per-account balance + derive the
    # Webull starting equity (no deposit-history endpoint exists). Best-effort.
    bal = None
    try:
        bal = fetch_balance(keys, log=log)
    except Exception as e:
        log(f"  [webull] balance fetch failed: {type(e).__name__}: {e}")

    # reconcile: broker live positions vs the kept fills (independent check)
    recon = reconcile_and_log(list(kept.values()), keys, log=log, brk=brk, sure=sure)

    # status doc for the web UI (mirrors meta/nt_sync) — one write per day, cheap.
    # total_trades = cumulative Webull round-trips in the journal (from the persisted
    # written-set — free, no read), not just this run's window.
    try:
        meta = {"last_sync": time.time(), "total_trades": len(written),
                "window_trades": len(trades), "fills": len(fills),
                "last_added": added, "last_updated": updated, "window_start": start,
                "reauth_needed": False, "last_error": None}
        if bal:
            meta.update(bal)
        if recon:
            meta["recon"] = recon
        elif brk is not None:
            meta["compare"] = "not complete"
        meta_ref.set(meta)
    except Exception as e:
        log(f"  [webull] status write failed: {e}")

    log(f"  [webull] {added} new, {updated} updated -> users/{uid}/trades "
        f"({len(trades)} round-trips from {len(fills)} fills since {start})")
    return {"added": added, "updated": updated, "total": len(trades), "fills": len(fills)}
