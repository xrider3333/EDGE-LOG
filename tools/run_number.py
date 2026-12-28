"""RUN NUMBERS -- the one tool that decides which number a re-run is shown under (board 367, owner 12-27:
"one number. if reran to get new missing data (ie av2 missing) it stays as origonal number referenced").

  RULE A  fill NEW ORIG       NEW was made only to fill in missing data -> it is shown under ORIG's number.
            - NEW is the missing side (AV2 of an AV1, or AV1 of an AV2) of the same strategy file / market / bars: one
              pair under one number, the number of the run that was first. Both stay.
            - NEW is an exact repeat (same settings, dates, trades, net, verdict): ORIG stays in the list, NEW is hidden.
  RULE B  replace NEW OLD..   NEW is a new search with another result -> NEW keeps its own number, every OLD is hidden
                              behind it (opening or searching OLD brings NEW).
  A pair that fits neither rule is REFUSED: ask, never guess. So is hiding a starred run or one a paper leg trades.

Only label_id, superseded_by and archived are written (the page reads them in runShown / Past Runs); a record's id and its
results are never touched. Without --write nothing is written. --write saves the old values first and prints the undo line.

  python tools/run_number.py fill 612 198
  python tools/run_number.py replace 610 567 597 --write
  python tools/run_number.py batch plan.json --write      # [["fill",612,198],["replace",610,567,597]]
  python tools/run_number.py undo C:/EdgeLog/manager/backups/run_number_....json --write
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUPS = "C:/EdgeLog/manager/backups"
FIELDS = ("label_id", "superseded_by", "archived")
SAME = ("strategy", "instrument", "timeframe")
REPEAT = SAME + ("date_from", "best_params", "best_trades", "best_pnl_usd")   # not date_to: a day more of data with the same trades is the same run (575 / 583)


class Refused(Exception):
    pass


def av_kind(d):
    """AV1 / AV2 as the page reads it (index.html _avKind), None for a run of another scope."""
    v = d.get("validate") or {}
    scope = str(d.get("scope") or "")
    if "Auto-Validate" not in scope:
        return None
    lb = (v.get("windows") or {}).get("lockbox_months") or 0
    return "AV2" if ("Auto-Validate 2" in scope or float(lb) >= 36) else "AV1"


def verdict(d):
    return (d.get("validate") or {}).get("verdict")


def base(d):
    """The strategy file without its evolved-copy ending: ORB_3_6_E1.py is a tuned copy of ORB_3_6.py."""
    return re.sub(r"_E\d+(?=\.py$)", "", str(d.get("strategy") or ""))


def stem(d):
    """The strategy without its version: DISC_OPENLONGS_1_1.py -> DISC_OPENLONGS."""
    return re.sub(r"_\d+_\d+.*$", "", str(d.get("strategy") or "").replace(".py", ""))


def is_repeat(a, b):
    sa, sb = a.get("source_name"), b.get("source_name")
    if sa and sb and sa != sb:                       # the same trades on other data are another run (572 / 573)
        return False
    return all(a.get(k) == b.get(k) for k in REPEAT) and verdict(a) == verdict(b) and av_kind(a) == av_kind(b)


def leg_runs():
    """Run numbers a paper leg or a book leg trades: the paper legs' table, the page's book legs, the book series tool."""
    out = set()
    for f, pats in (("api/paper_leg_params.py", (r"_c\((\d+)",)),
                    ("tools/book_asif_series.py", (r'"(?:params_)?run": (\d+)',)),
                    ("index.html", (r"const BKA_PARAMS_RUN=\{([^}]*)\}", r"const BKA_NOPICK=\{([^}]*)\}"))):
        src = open(os.path.join(HERE, "..", f), encoding="utf-8").read()
        for p in pats:
            for m in re.findall(p, src):
                out |= {int(m)} if m.isdigit() else {int(n) for n in re.findall(r":(\d+)", m)}
    return out


class Plan(object):
    def __init__(self, get, legs=(), labelled=lambda n: ()):
        self.get, self.legs, self.docs, self.new = get, set(legs), {}, {}
        self.labelled = labelled                  # number -> ids of the runs whose label_id is that number

    def doc(self, n):
        n = int(n)
        if n not in self.docs:
            d = self.get(n)
            if not d:
                raise Refused("no run %d" % n)
            self.docs[n] = d
        return dict(self.docs[n], **self.new.get(n, {}))

    def put(self, n, **kw):
        self.new.setdefault(int(n), {}).update(kw)

    def hide(self, n, by):
        d = self.doc(n)
        if not d.get("archived"):
            if d.get("starred"):
                raise Refused("run %d is starred: not hidden" % n)
            if int(n) in self.legs:
                raise Refused("run %d is traded by a paper leg: not hidden" % n)
        self.put(n, archived=True, superseded_by=int(by))

    def fill(self, new, orig):
        new, orig = int(new), int(orig)
        a, b = self.doc(new), self.doc(orig)
        if new == orig:
            raise Refused("same run")
        bad = [k for k in SAME if (base(a) != base(b) if k == "strategy" else a.get(k) != b.get(k))]
        if bad:
            raise Refused("%d is not a re-run of %d: %s differ" % (new, orig, ", ".join(bad)))
        if {av_kind(a), av_kind(b)} == {"AV1", "AV2"}:
            if new < orig:
                raise Refused("%d was run before %d: the number of the first one stays, so fill %d %d" % (new, orig, orig, new))
            if b.get("label_id"):
                raise Refused("%d itself is shown under %s" % (orig, b["label_id"]))
            other = [n for n in self.shown_under(orig) if n != new and av_kind(self.doc(n)) == av_kind(a)]
            if other:
                raise Refused("run %d already has an %s under its number: %s" % (orig, av_kind(a), other))
            self.put(new, label_id=orig, superseded_by=None, archived=False)
        elif is_repeat(a, b):
            self.hide(new, orig)
            self.put(new, label_id=b.get("label_id") or orig)
        else:
            raise Refused("%d against %d is neither the missing AV1 / AV2 side nor an exact repeat: a new search is 'replace', "
                          "anything else needs a decision" % (new, orig))
        self.put(orig, superseded_by=None, archived=False)

    def shown_under(self, orig):
        """Live runs whose label is ORIG's number, with the steps of this plan counted in."""
        ids = set(self.new) | {int(n) for n in self.labelled(orig)}
        return [n for n in sorted(ids) if str(self.doc(n).get("label_id") or "") == str(orig) and not self.doc(n).get("archived")]

    def replace(self, new, *old):
        new = int(new)
        a = self.doc(new)
        if not old:
            raise Refused("replace needs the old run")
        for o in map(int, old):
            b = self.doc(o)
            if o == new:
                raise Refused("same run")
            bad = [k for k in ("instrument", "timeframe") if a.get(k) != b.get(k)]
            if bad:
                raise Refused("%d does not replace %d: %s differ" % (new, o, ", ".join(bad)))
            if stem(a) != stem(b):
                raise Refused("%d (%s) does not replace %d (%s): another strategy" % (new, stem(a), o, stem(b)))
            if av_kind(a) != av_kind(b):
                raise Refused("%d is %s and %d is %s" % (new, av_kind(a), o, av_kind(b)))
            if o > new:
                raise Refused("%d is newer than %d" % (o, new))
            if is_repeat(a, b):
                raise Refused("%d is an exact repeat of %d: use fill, the original number stays" % (new, o))
            self.hide(o, new)
            self.put(o, label_id=None)
        self.put(new, label_id=None, superseded_by=None, archived=False)

    def step(self, s):
        op = {"fill": self.fill, "replace": self.replace}.get(s[0])
        if not op:
            raise Refused("unknown step %r" % (s[0],))
        op(*s[1:])

    def changes(self):
        """{run: {field: new value}} for the fields that really move (None and missing are the same)."""
        out = {}
        for n, kw in sorted(self.new.items()):
            d = {k: v for k, v in kw.items() if (self.docs[n].get(k) or None) != (v or None)}
            if d:
                out[n] = d
        return out


def auto_label(new, runs):
    """(number, None) when the finished AV2 `new` has exactly one AV1 to stand beside, (None, why) when that is not certain,
    (None, None) when there is nothing to pair. `runs` = the other runs of the same strategy file. Same check as fill."""
    if av_kind(new) != "AV2":
        return None, None
    near = [r for r in runs if av_kind(r) == "AV1" and not r.get("archived") and int(r["id"]) != int(new["id"])
            and all(r.get(k) == new.get(k) for k in SAME)]
    if not near:
        return None, None
    ids = ", ".join("#%s" % r["id"] for r in near)
    if len(near) > 1:
        return None, "%d AV1 runs fit: %s" % (len(near), ids)
    a = near[0]
    if a.get("source_name") != new.get("source_name"):
        return None, "%s used other prices: %s / %s" % (ids, a.get("source_name"), new.get("source_name"))
    docs = {int(r["id"]): r for r in runs}
    docs[int(new["id"])] = new
    p = Plan(docs.get, (), lambda n: [i for i, r in docs.items() if str(r.get("label_id") or "") == str(n)])
    try:
        p.fill(new["id"], a["id"])
    except Refused as e:
        return None, str(e)
    return int(a["id"]), None


def save_undo(n, orig):
    """The undo file of an automatic number, in the form `undo` reads."""
    os.makedirs(BACKUPS, exist_ok=True)
    f = "%s/run_number_auto_%s_%s.json" % (BACKUPS, n, datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    with open(f, "w", encoding="utf-8") as h:
        json.dump({n: {"label_id": [None, orig]}}, h, indent=1)
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("op", choices=("fill", "replace", "batch", "undo"))
    ap.add_argument("args", nargs="+")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, HERE)
    import fs_mirror as F
    con = F.connect()
    get = lambda n: F.get(con, "runs/%d" % n)
    if a.op == "undo":
        saved = {int(k): v for k, v in json.load(open(a.args[0], encoding="utf-8")).items()}
        docs = {n: get(n) for n in saved}
        moved = [(n, k) for n, v in saved.items() for k, (old, new) in v.items() if (docs[n].get(k) or None) not in (old or None, new or None)]
        if moved:
            print("REFUSED: changed by someone since: %s (nothing written)" % moved)
            return 2
        ch = {n: {k: x[0] for k, x in v.items()} for n, v in saved.items()}
    else:
        p = Plan(get, leg_runs(), lambda n: [r["id"] for r in con.execute(
            "SELECT id FROM docs WHERE coll='runs' AND CAST(json_extract(data,'$.label_id') AS TEXT)=?", (str(n),))])
        steps = json.load(open(a.args[0], encoding="utf-8")) if a.op == "batch" else [[a.op] + a.args]
        try:
            for s in steps:
                p.step(s)
        except Refused as e:
            print("REFUSED: %s (nothing written)" % e)
            return 2
        ch, docs = p.changes(), p.docs
    for n, kw in ch.items():
        print("run %d: %s" % (n, ", ".join("%s %s -> %s" % (k, docs[n].get(k), v) for k, v in kw.items())))
    if not ch:
        print("nothing to change")
        return 0
    if not a.write:
        print("DRY RUN: %d runs would change, --write does it" % len(ch))
        return 0
    os.makedirs(BACKUPS, exist_ok=True)
    f = "%s/run_number_%s.json" % (BACKUPS, datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    json.dump({n: {k: [docs[n].get(k), v] for k, v in kw.items()} for n, kw in ch.items()}, open(f, "w", encoding="utf-8"), indent=1)
    for n, kw in ch.items():
        F.put(con, "runs/%d" % n, kw, "run_number")
    for wait in (0, 30, 45, 60):                     # the builder can read the runs before the new values are there: check, build again
        time.sleep(wait)
        r = subprocess.call([sys.executable, os.path.join(HERE, "runs_index_build.py"), "--write"],
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = {}
        for i in range(int((F.get(con, "meta/runs_index") or {}).get("shards") or 0)):
            rows.update({int(x["id"]): x for x in (F.get(con, "meta/runs_index_%d" % i) or {}).get("runs", [])})
        old = [n for n, kw in ch.items() if n in rows and any((rows[n].get(k) or None) != (v or None) for k, v in kw.items())]
        if not old:
            break
        print("the run list still holds old values for %d runs" % len(old))
    r = r or (3 if old else 0)
    print("%d runs written, run list rebuilt (exit %d)\nundo: python tools/run_number.py undo %s --write" % (len(ch), r, f))
    return r


if __name__ == "__main__":
    sys.exit(main())
