# -*- coding: utf-8 -*-
"""RUNBOARD WATCH LIST - how MANAGER and the strategy chats (Claude sessions on this PC) edit the
COMPARE > RUNBOARD watch list without a code ship (owner go via MANAGER 2026-09-26).

The web app reads ONE Firestore doc, users/{uid}/meta/runboard_watch, on COMPARE > RUNBOARD under
the WATCH chip (LANE VERDICT row):

    { "version": 1, "updated_at": "<UTC ISO>", "updated_by": "<chat name>",
      "runs": [ {"id": 382, "family": "NOISE", "lane": "NOISE", "verdict": "LIVE - Webull NOISE leg",
                 "note": "", "added_by": "MANAGER", "added_at": "2026-09-26", "verdict_by": "NOISE",
                 "verdict_at": "2026-09-26"}, ... ] }

Credentials: firebase_admin, serviceAccount.json at the repo root, falling back to
C:\\Users\\xride\\OneDrive\\Desktop\\EDGE-LOG\\serviceAccount.json (same lookup as
tools/family_rename.py / tools/r59_noise_capital_board.py). uid IO0K35JpLIcH9YK4C0pMNYUzZOM2.
Never print, copy or commit the credentials.

    python tools/runboard_watch.py list
    python tools/runboard_watch.py add 382 [383 ...] [--family NOISE] [--lane NOISE]
                                    [--verdict "LIVE - Webull NOISE leg"] [--note "..."] --from MANAGER
    python tools/runboard_watch.py verdict 382 "LIVE - Webull NOISE leg" --from NOISE [--lane NOISE]
    python tools/runboard_watch.py note 382 "keep an eye on the tail" --from NOISE
    python tools/runboard_watch.py caveat 234 replay --from ELwA-FEATURES   (cold | replay | none)
    python tools/runboard_watch.py remove 382 [383 ...] --from MANAGER
    python tools/runboard_watch.py import seed.json --from MANAGER
    python tools/runboard_watch.py research R2.55 --name DAILYFADE --family MISC --lane TV
                                    --verdict "DEAD at Stage A, 0 of 8 cells" --wf-roc30 6.1 --wf-dd 31200
                                    [--wf-dd-pct-peak P] [--wf-dd5 Z]
                                    [--lb-roc30 X --lb-dd Y [--lb-dd-pct-peak Q] [--lb-dd5 W]]
                                    [--note "..."] --from TV
    --dry on every write command prints the resulting doc and writes nothing.

RESEARCH ROWS (owner standing order 2026-10-04 via MANAGER #38: "every run AND every research verdict goes on the
RUNBOARD with ROC %/yr at $30k and DD%"). A script-only round has no engine run doc, so its row carries its own
numbers (a round that died before any ROC was computed - a failed Step 0 / Step 1 - has a verdict and no numbers,
and is listed but not plotted): id = a research id that is NOT a plain number (a ledger row "R2.55" or a slug "DAILYFADE-R1"), kind =
"research", name, family (house vocabulary - MISC for a hunt outside the named families), lane, verdict, and
wf / lb = {roc30, dd_usd, roc_pct[, dd_pct_peak][, dd5_usd]}: ROC %/yr at a $30k worst drawdown (30 x MAR), the worst
drawdown in dollars, the plain ROC %/yr that implies (roc30 x dd_usd / 30,000), and - both optional -
dd_pct_peak and DD5.

dd_pct_peak (owner 2026-10-08, MANAGER #35 / ELWA #37) is BROKER-STYLE "DD % from peak (start $100k)": the largest
drop from the most recent equity high, as a % of that high, equity = $100,000 + cumulative P&L. The lane works it
out with augur_engine.drawdowns.dd_pct_peak (or the yardstick's stretch reading) and passes it in with
--wf-dd-pct-peak / --lb-dd-pct-peak; THIS TOOL ONLY STORES IT (a percent of the peak, 0-100) and never computes a
percent from dollars - the worst % drop need not be the worst $ drop once the account has grown, and
dd_usd / $100,000 is NOT a drawdown % (run #424's $116,916 worst drop read ~117% though its P&L never went below
zero). A stretch without dd_pct_peak is stored without one and the web shows the dollar DD only. An OLD row's dd_pct
is the retired share-of-start figure (100 x dd_usd / $100,000): no reader may use it as a drawdown %, and this tool
never writes it any more. ACCOUNT below is now only the $100k base of the ROC %, not a drawdown denominator.

DD5 (optional, owner 2026-10-07) is the average depth in dollars of the stretch's 5 worst non-overlapping drawdown
episodes on the same daily curve (--wf-dd5 / --lb-dd5; compute it with augur_engine.drawdowns.dd5, which also says
whether the worst drawdown is more than 1.3x DD5 = driven by one episode). A stretch without dd5_usd shows a dash
for DD5 on the web; it is never invented. The web app draws these hollow, tagged "no engine run". verdict / note /
remove take a research id the same way they take a run number; a research row never checks users/{uid}/runs.

`add` is idempotent: only the fields you pass change on a run already on the list; a new run
appends at the end. Each run must already exist in users/{uid}/runs (add refuses an unknown run
unless --force) and, when --family is omitted, its family is read off the run's own famKey. `import`
merges a JSON list of entries with the same shape as `runs` above - meant for seeding; it validates
family/verdict but does not re-check that each run exists (it is expected to carry known-good rows);
an imported verdict without verdict_at is stamped with its lane (else --from) and today's date.

RULES: every write is a read-modify-write inside a Firestore transaction, so two chats appending at
the same moment never stomp each other (falls back to a plain read-then-write against the in-memory
fake client tests/test_runboard_watch.py injects, which has no contention to retry - see _apply).
Every write stamps updated_at (UTC ISO) and updated_by. verdict is at most 80 characters. family
must be in the house vocabulary - CLAUDE.md "Strategy FAMILY names" / tests/test_family_vocabulary.py:
ORB NOISE ENGU-Q ENGU CBU-Q TTM DIP GAPGO TTIBS VWAP REVERT SUPERTREND RSIDIV OVERNIGHT EMAPB REPLAY
RFML BOOK MISC. --from is required on every write (the chat's inbox name, e.g. NOISE, MANAGER) and is
stamped as updated_by / the default added_by / verdict_by. Output is plain text throughout.
"""
import argparse, datetime, json, os, sys

UID = "IO0K35JpLIcH9YK4C0pMNYUzZOM2"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ONE FAMILY VOCABULARY (owner 2026-09-24) - must match CLAUDE.md "Strategy FAMILY names" and
# tests/test_family_vocabulary.py's VOCAB; tests/test_runboard_watch.py cross-checks the two.
FAMILIES = {"ORB", "NOISE", "ENGU-Q", "ENGU", "CBU-Q", "TTM", "DIP", "GAPGO", "TTIBS", "VWAP",
            "REVERT", "SUPERTREND", "RSIDIV", "OVERNIGHT", "EMAPB", "REPLAY", "RFML", "BOOK", "MISC", "PICK6"}
MAX_VERDICT = 80
PEAK_HELP = ("{} DD %% from peak (start $100k): the largest drop from the most recent equity high, from "
             "augur_engine.drawdowns.dd_pct_peak / the yardstick's stretch reading - never dd / $100k. A percent of "
             "the peak, 0-100; needs this stretch's ROC and $ DD")
ACCOUNT = 100000.0          # the fixed $100k house account the ROC % is measured on (owner yardstick). NOT a
                            #   drawdown denominator any more: DD % comes from dd_pct_peak, never from dd / ACCOUNT


class ToolError(Exception):
    """A refusal the CLI should report plainly and exit non-zero for, not a traceback."""


# ── Firestore plumbing (real client or an injected fake - see tests/test_runboard_watch.py) ──────
def real_client():
    import firebase_admin
    from firebase_admin import credentials, firestore
    cred = os.path.join(ROOT, "serviceAccount.json")
    if not os.path.exists(cred):
        cred = os.path.join(r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG", "serviceAccount.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(cred))
    return firestore.client()


def _user(db):
    return db.collection("users").document(UID)


def watch_ref(db):
    return _user(db).collection("meta").document("runboard_watch")


def run_ref(db, run_id):
    return _user(db).collection("runs").document(str(run_id))


def _read(ref, transaction=None):
    snap = ref.get(transaction=transaction) if transaction is not None else ref.get()
    return snap.to_dict() if getattr(snap, "exists", False) else None


def _get_run_doc(db, run_id):
    return _read(run_ref(db, run_id))


def _apply(db, ref, mutate):
    """Read-modify-write `ref` as one atomic step: mutate(existing_dict_or_None) -> new_dict.

    Against a real firebase_admin client this runs inside a genuine Firestore transaction
    (`db.transaction()` + `firestore.transactional`, the same pattern api/runner.py uses for run
    ids and family counters), which the SDK retries on contention - so two chats appending to the
    watch list at the same moment do a true read-modify-write, never a last-write-wins stomp. The
    in-memory fake client the tests inject (tests/test_runboard_watch.py FakeClient) deliberately
    has no `.transaction()` and therefore no contention to retry, so this falls back to a plain
    get-then-set against it; the merge logic under test - every rule below - runs identically
    either way.
    """
    if hasattr(db, "transaction"):
        from firebase_admin import firestore

        txn = db.transaction()

        @firestore.transactional
        def _txn(t):
            new = mutate(_read(ref, t))
            t.set(ref, new)
            return new

        new = _txn(txn)
        _mirror_record(ref, new)
        return new
    new = mutate(_read(ref))
    ref.set(new)
    return new


def _mirror_record(ref, new):
    """Tell the local Firestore mirror (tools/fs_mirror.py) about a write, so `list` sees it."""
    try:
        import fs_mirror
        fs_mirror.record(ref.path, new)
    except Exception:
        pass


def _list_client(live):
    """`list` reads the local mirror (0 Firestore reads) unless --live or the mirror is missing / old."""
    if not live:
        try:
            import fs_mirror
            db = fs_mirror.reader("meta")
            if db is not None:
                return db
        except Exception:
            pass
    return real_client()


def _dry_or_apply(db, ref, mutate, dry):
    return mutate(_read(ref)) if dry else _apply(db, ref, mutate)


def _finish(new, dry, msg, extra=()):
    if dry:
        print(json.dumps(new, indent=2, ensure_ascii=False, sort_keys=False))
        for line in extra:
            print(line)
        print("--dry: wrote nothing")
    else:
        print(msg)
        for line in extra:
            print(line)
    return new


# ── small helpers ─────────────────────────────────────────────────────────────────────────────
def _utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _et_today():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def _check_family(fam):
    if fam not in FAMILIES:
        raise ToolError(f"family {fam!r} is not in the house vocabulary ({', '.join(sorted(FAMILIES))})")


# ── CAVEAT MARKERS (MANAGER #72 item 2, 2026-10-05) ──────────────────────────────────────
# Rows whose numbers do not mean what a reader assumes. A FIXED vocabulary, because a marker
# only works if it reads the same every time - free text becomes a dozen phrasings of one
# warning and stops being seen. The explanation travels WITH the key so the web app renders
# the house wording rather than inventing its own.
CAVEATS = {
    "cold": ("cold-restart reload - the saved strip is re-entered from flat, so roughly a "
             "quarter of the year's trades are missing and this figure is not comparable "
             "with a continuous read"),
    "replay": ("pinned-card in-sample replay - the card was fixed using the whole stretch, so "
               "the walk-forward column here is NOT out-of-sample"),
}


def _check_caveat(key):
    """`none` clears it; anything else must be a known marker."""
    if key == "none":
        return
    if key not in CAVEATS:
        raise ToolError("unknown caveat %r - use one of %s, or 'none' to clear"
                        % (key, ", ".join(sorted(CAVEATS)) ))


def _check_verdict(text):
    if len(text) > MAX_VERDICT:
        raise ToolError(f"verdict is {len(text)} chars (max {MAX_VERDICT}): {text!r}")


def _finalize(runs, frm):
    return {"version": 1, "updated_at": _utc_now_iso(), "updated_by": frm, "runs": runs}


def _find(runs, run_id):
    return next((r for r in runs if r.get("id") == run_id), None)


def parse_id(text):
    """A run number (all digits) -> int; anything else is a research id and stays a string."""
    t = str(text).strip()
    if t.isdigit():
        return int(t)
    _check_research_id(t)
    return t


def _check_research_id(rid):
    import re
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{1,39}", str(rid)):
        raise ToolError(f"research id {rid!r}: use a ledger row like R2.55 or a slug like DAILYFADE-R1 "
                        "(letter first, then letters / digits / . _ -, at most 40 characters)")


def stretch_numbers(roc30, dd_usd, dd_pct_peak=None, dd5_usd=None):
    """{roc30, dd_usd, roc_pct[, dd_pct_peak][, dd5_usd]} for one stretch, or None when nothing was given.

    dd_pct_peak (optional, owner 2026-10-08): "DD % from peak (start $100k)" = the largest drop from the
    most recent equity high as a % of that high, as worked out by the lane with
    augur_engine.drawdowns.dd_pct_peak. It is a figure handed in and only STORED (rounded to 2 dp, 0 < x <= 100);
    it is never computed here and NEVER derived from dollars - the worst % drop need not be the worst $ drop.
    Absent when not given. The old `dd_pct` (= 100 x dd_usd / $100,000) is retired and is never written.

    dd5_usd (optional, owner 2026-10-07): the average of the stretch's 5 worst drawdown episodes in
    dollars, on the same daily curve as dd_usd (augur_engine.drawdowns.dd5). It is stored only when
    given - an old row without it keeps loading and the web shows a dash."""
    if roc30 is None and dd_usd is None:
        if dd5_usd is not None:
            raise ToolError("DD5 belongs to a stretch: give it with that stretch's ROC @ $30k and worst drawdown")
        if dd_pct_peak is not None:
            raise ToolError("DD % from peak belongs to a stretch: give it with that stretch's ROC @ $30k and "
                            "worst drawdown in dollars")
        return None
    if roc30 is None or dd_usd is None:
        raise ToolError("a stretch needs BOTH its ROC @ $30k and its worst drawdown in dollars")
    if dd_usd <= 0:
        raise ToolError(f"worst drawdown must be a positive dollar figure, got {dd_usd}")
    out = {"roc30": round(float(roc30), 2), "dd_usd": round(float(dd_usd), 2),
           "roc_pct": round(float(roc30) * float(dd_usd) / 30000.0, 2)}
    if dd_pct_peak is not None:
        pk = float(dd_pct_peak)
        if not (0.0 < pk <= 100.0) or round(pk, 2) <= 0.0:       # also rejects NaN
            raise ToolError(f"DD % from peak is a percent of the peak, 0-100 (above 0, at most 100), got "
                            f"{dd_pct_peak} - take it from augur_engine.drawdowns.dd_pct_peak, never dd / $100k")
        out["dd_pct_peak"] = round(pk, 2)
    if dd5_usd is not None:
        d5 = float(dd5_usd)
        if not d5 > 0:
            raise ToolError(f"DD5 must be a positive dollar figure, got {dd5_usd}")
        # DD5 averages the deepest episodes, and the deepest one IS the worst drawdown, so it can never exceed it
        if d5 > float(dd_usd) + 0.01:
            raise ToolError(f"DD5 ${d5:,.2f} is larger than the worst drawdown ${float(dd_usd):,.2f} - "
                            "an average of the 5 worst drawdowns cannot be deeper than the worst one")
        out["dd5_usd"] = round(d5, 2)
    return out


def stretch_text(tag, s):
    """One stretch as plain text: 'WF 93.8 @30k DD $44,849[ / DD 12.3% from peak][ DD5 $33,612]'.
    The dollar DD always shows; a DD % shows only when the row carries dd_pct_peak, and it says "from peak".
    An old row's retired dd_pct is never shown - it was a share of the $100k start, not a drawdown %."""
    txt = "%s %.1f @30k DD $%s" % (tag, s.get("roc30", 0), f"{float(s.get('dd_usd', 0)):,.0f}")
    if s.get("dd_pct_peak") is not None:
        txt += " / DD %.1f%% from peak" % float(s["dd_pct_peak"])
    if s.get("dd5_usd") is not None:
        txt += " DD5 $%s" % f"{float(s['dd5_usd']):,.0f}"
    return txt


# ── commands ──────────────────────────────────────────────────────────────────────────────────
def cmd_list(db):
    """Print the watch list, one line per run: id, family, verdict, lane, verdict date. 1 read."""
    doc = _read(watch_ref(db))
    if not doc:
        print(f"[RUNBOARD WATCH] users/{UID}/meta/runboard_watch does not exist yet")
        return
    runs = doc.get("runs") or []
    print(f"[RUNBOARD WATCH] {len(runs)} run(s) - updated {doc.get('updated_at', '?')} "
          f"by {doc.get('updated_by', '?')}")
    for r in runs:
        tag = "R " if r.get("kind") == "research" else "#"
        wf = r.get("wf") or {}
        nums = (" " + stretch_text("WF", wf)) if wf else ""
        print("  %s%-10s %-10s %-44s lane=%-10s verdict_at=%s%s" % (
            tag, r.get("id"), r.get("family") or "-", (r.get("verdict") or "(no verdict yet)")[:44],
            r.get("lane") or "-", r.get("verdict_at") or "-", nums))


def cmd_add(db, ids, family, lane, verdict, note, frm, force, dry):
    if family is not None:
        _check_family(family)
    if verdict is not None:
        _check_verdict(verdict)

    already = {r.get("id") for r in (_read(watch_ref(db)) or {}).get("runs", [])}
    resolved = {}
    for rid in ids:
        if rid in already:
            continue   # already tracked: existence/family were vetted when it was first added
        run_doc = _get_run_doc(db, rid)
        if run_doc is None and not force:
            raise ToolError(f"run #{rid}: not found in users/{UID}/runs - pass --force to add it "
                             "anyway (then set --family explicitly)")
        fam = family or (run_doc or {}).get("famKey")
        if not fam:
            raise ToolError(f"run #{rid}: no --family given and the run has no famKey - pass "
                             "--family explicitly")
        _check_family(fam)
        resolved[rid] = fam

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        by_id = {r["id"]: r for r in runs}
        today = _et_today()
        for rid in ids:
            entry = by_id.get(rid)
            if entry is None:
                fam = family if family is not None else resolved.get(rid)
                if fam is None:
                    # a concurrent add resolved this id between our pre-check and this attempt
                    raise ToolError(f"run #{rid}: could not resolve a family inside the "
                                     "transaction - re-run add")
                entry = {"id": rid, "family": fam, "lane": lane or "", "verdict": "",
                         "note": note or "", "added_by": frm, "added_at": today}
                if verdict is not None:
                    entry["verdict"] = verdict
                    entry["verdict_by"] = lane or frm
                    entry["verdict_at"] = today
                runs.append(entry)
                by_id[rid] = entry
            else:
                if family is not None:
                    entry["family"] = family
                if lane is not None:
                    entry["lane"] = lane
                if note is not None:
                    entry["note"] = note
                if verdict is not None:
                    entry["verdict"] = verdict
                    entry["verdict_by"] = lane or frm
                    entry["verdict_at"] = today
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    return _finish(new, dry, f"add: {len(ids)} id(s) processed by {frm}: {ids}")


def cmd_research(db, rid, name, family, lane, verdict, wf, lb, note, frm, dry):
    """Add or update a research row (no engine run). Only the fields given change on an existing row."""
    _check_research_id(rid)
    if family is not None:
        _check_family(family)
    if verdict is not None:
        _check_verdict(verdict)
    today = _et_today()

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        entry = _find(runs, rid)
        if entry is None:
            if family is None or verdict is None:
                raise ToolError(f"research {rid}: a new research row needs --family and --verdict (and the "
                                "walk-forward numbers --wf-roc30 / --wf-dd whenever the round computed them)")
            entry = {"id": rid, "kind": "research", "name": name or rid, "family": family, "lane": lane or "",
                     "verdict": verdict, "verdict_by": lane or frm, "verdict_at": today, "note": note or "",
                     "added_by": frm, "added_at": today}
            if wf is not None:
                entry["wf"] = wf
            if lb is not None:
                entry["lb"] = lb
            runs.append(entry)
        else:
            if entry.get("kind") != "research":
                raise ToolError(f"{rid} is on the list but is not a research row")
            for k, v in (("name", name), ("family", family), ("lane", lane), ("note", note), ("wf", wf), ("lb", lb)):
                if v is not None:
                    entry[k] = v
            if verdict is not None:
                entry.update(verdict=verdict, verdict_by=lane or frm, verdict_at=today)
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    row = _find(new["runs"], rid) or {}
    nums = ["  " + stretch_text(tag, row[key]) for tag, key in (("WF", "wf"), ("LB", "lb")) if row.get(key)]
    return _finish(new, dry, f"research: {rid} written by {frm}", nums)


def cmd_verdict(db, run_id, text, frm, lane, dry):
    _check_verdict(text)
    today = _et_today()

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        entry = _find(runs, run_id)
        if entry is None:
            raise ToolError(f"run #{run_id} is not on the watch list yet - add it first")
        entry["verdict"] = text
        entry["verdict_by"] = lane or frm
        entry["verdict_at"] = today
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    return _finish(new, dry, f"verdict: #{run_id} set by {lane or frm}: {text!r}")


def cmd_caveat(db, run_id, key, frm, dry):
    """Mark (or clear) why a row's numbers are not what they look like."""
    _check_caveat(key)
    today = _et_today()

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        entry = _find(runs, run_id)
        if entry is None:
            raise ToolError(f"{run_id} is not on the watch list yet - add it first")
        if key == "none":
            for k in ("caveat", "caveat_why", "caveat_by", "caveat_at"):
                entry.pop(k, None)
        else:
            entry["caveat"] = key
            entry["caveat_why"] = CAVEATS[key]
            entry["caveat_by"] = frm
            entry["caveat_at"] = today
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    what = "cleared" if key == "none" else key
    return _finish(new, dry, f"caveat: {run_id} {what} by {frm}")


def cmd_note(db, run_id, text, frm, dry):
    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        entry = _find(runs, run_id)
        if entry is None:
            raise ToolError(f"run #{run_id} is not on the watch list yet - add it first")
        entry["note"] = text
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    return _finish(new, dry, f"note: #{run_id} set by {frm}: {text!r}")


def cmd_remove(db, ids, frm, dry):
    idset = set(ids)

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        missing = idset - {r.get("id") for r in runs}
        if missing:
            print("note: not on the watch list, nothing to remove: %s" %
                  ", ".join(str(m) for m in sorted(missing)))
        kept = [r for r in runs if r.get("id") not in idset]
        return _finalize(kept, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    return _finish(new, dry, f"remove: {len(ids)} id(s) processed by {frm}: {ids}")


def cmd_import(db, path, frm, dry):
    with open(path, encoding="utf-8") as f:
        entries = json.load(f)
    if not isinstance(entries, list):
        raise ToolError("import file must contain a JSON list of entries")
    norm = []
    for e in entries:
        if "id" not in e:
            raise ToolError(f"import entry missing id: {e!r}")
        e = dict(e)
        e["id"] = parse_id(e["id"])
        if e.get("family"):
            _check_family(e["family"])
        if e.get("verdict"):
            _check_verdict(e["verdict"])
        norm.append(e)

    def mutate(cur):
        runs = list((cur or {}).get("runs") or [])
        by_id = {r["id"]: r for r in runs}
        today = _et_today()
        for e in norm:
            rid = e["id"]
            # a verdict is never saved without who set it and when (same rule as add / verdict):
            #   an imported verdict that carries neither is stamped with its lane (else --from) and today
            if e.get("verdict") and not e.get("verdict_at"):
                e = dict(e, verdict_by=e.get("verdict_by") or e.get("lane") or frm, verdict_at=today)
            if rid in by_id:
                by_id[rid].update(e)
            else:
                if not e.get("family"):
                    raise ToolError(f"import entry #{rid}: missing family (new entries need one)")
                entry = {"id": rid, "family": e.get("family"), "lane": e.get("lane") or "",
                         "verdict": e.get("verdict") or "", "note": e.get("note") or "",
                         "added_by": e.get("added_by") or frm, "added_at": e.get("added_at") or today}
                entry.update(e)
                runs.append(entry)
                by_id[rid] = entry
        return _finalize(runs, frm)

    new = _dry_or_apply(db, watch_ref(db), mutate, dry)
    return _finish(new, dry, f"import: {len(norm)} entrie(s) from {path} merged by {frm}")


# ── CLI ───────────────────────────────────────────────────────────────────────────────────────
def research_numbers(args):
    """(wf, lb) stretch dicts from the parsed `research` flags. The retired --dd-pct is refused by name."""
    if args.dd_pct is not None:
        raise ToolError("--dd-pct is retired: it was dd / $100,000, which is not a drawdown %. Pass the figure "
                        "from augur_engine.drawdowns.dd_pct_peak (DD % from peak, start $100k) as "
                        "--wf-dd-pct-peak and/or --lb-dd-pct-peak, or leave it off")
    return (stretch_numbers(args.wf_roc30, args.wf_dd, args.wf_dd_pct_peak, args.wf_dd5),
            stretch_numbers(args.lb_roc30, args.lb_dd, args.lb_dd_pct_peak, args.lb_dd5))


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    ls_ = sub.add_parser("list")
    ls_.add_argument("--live", action="store_true", help="read Firestore, not the local mirror")

    a = sub.add_parser("add")
    a.add_argument("ids", nargs="+", type=int)
    a.add_argument("--family")
    a.add_argument("--lane")
    a.add_argument("--verdict")
    a.add_argument("--note")
    a.add_argument("--from", dest="frm", required=True)
    a.add_argument("--force", action="store_true")
    a.add_argument("--dry", action="store_true")

    rs = sub.add_parser("research")
    rs.add_argument("id")
    rs.add_argument("--name")
    rs.add_argument("--family")
    rs.add_argument("--lane")
    rs.add_argument("--verdict")
    rs.add_argument("--wf-roc30", type=float)
    rs.add_argument("--wf-dd", type=float, help="walk-forward worst drawdown, dollars")
    rs.add_argument("--wf-dd-pct-peak", type=float, help=PEAK_HELP.format("walk-forward"))
    rs.add_argument("--wf-dd5", type=float, help="walk-forward DD5: average of the 5 worst drawdowns, dollars "
                    "(augur_engine.drawdowns.dd5 on the same daily curve)")
    rs.add_argument("--lb-roc30", type=float)
    rs.add_argument("--lb-dd", type=float, help="lockbox worst drawdown, dollars")
    rs.add_argument("--lb-dd-pct-peak", type=float, help=PEAK_HELP.format("lockbox"))
    rs.add_argument("--lb-dd5", type=float, help="lockbox DD5: average of the 5 worst drawdowns, dollars")
    rs.add_argument("--dd-pct", help="RETIRED - refused with an error; use --wf-dd-pct-peak / --lb-dd-pct-peak")
    rs.add_argument("--note")
    rs.add_argument("--from", dest="frm", required=True)
    rs.add_argument("--dry", action="store_true")

    v = sub.add_parser("verdict")
    v.add_argument("id", type=parse_id)
    v.add_argument("text")
    v.add_argument("--from", dest="frm", required=True)
    v.add_argument("--lane")
    v.add_argument("--dry", action="store_true")

    c = sub.add_parser("caveat")
    c.add_argument("id", type=parse_id)
    c.add_argument("key", help="cold | replay | none")
    c.add_argument("--from", dest="frm", required=True)
    c.add_argument("--dry", action="store_true")

    n = sub.add_parser("note")
    n.add_argument("id", type=parse_id)
    n.add_argument("text")
    n.add_argument("--from", dest="frm", required=True)
    n.add_argument("--dry", action="store_true")

    r = sub.add_parser("remove")
    r.add_argument("ids", nargs="+", type=parse_id)
    r.add_argument("--from", dest="frm", required=True)
    r.add_argument("--dry", action="store_true")

    i = sub.add_parser("import")
    i.add_argument("file")
    i.add_argument("--from", dest="frm", required=True)
    i.add_argument("--dry", action="store_true")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    # a Windows console is cp1252: a verdict with an arrow or any character outside it would
    #   crash print() (the runner's own check-mark crash) - print a ? for it instead
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(errors="replace")
        except Exception:
            pass
    try:
        wf = lb = None
        if args.cmd == "research":
            wf, lb = research_numbers(args)     # a retired / bad number flag is refused before any client is built
        if args.cmd == "list":
            cmd_list(_list_client(args.live))
            db = None
        else:
            db = real_client()
        if args.cmd == "list":
            pass
        elif args.cmd == "add":
            cmd_add(db, args.ids, args.family, args.lane, args.verdict, args.note, args.frm,
                    args.force, args.dry)
        elif args.cmd == "research":
            cmd_research(db, args.id, args.name, args.family, args.lane, args.verdict, wf, lb,
                         args.note, args.frm, args.dry)
        elif args.cmd == "verdict":
            cmd_verdict(db, args.id, args.text, args.frm, args.lane, args.dry)
        elif args.cmd == "caveat":
            cmd_caveat(db, args.id, args.key, args.frm, args.dry)
        elif args.cmd == "note":
            cmd_note(db, args.id, args.text, args.frm, args.dry)
        elif args.cmd == "remove":
            cmd_remove(db, args.ids, args.frm, args.dry)
        elif args.cmd == "import":
            cmd_import(db, args.file, args.frm, args.dry)
        code = 0
    except ToolError as e:
        print(f"error: {e}", file=sys.stderr)
        code = 1
    # every write above is already committed (the SDK returns only after the commit), so leave
    #   now: on Windows the gRPC channel's own shutdown wait otherwise holds the process open for
    #   a minute or more after the work is done, which timed out a chained add + list.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
