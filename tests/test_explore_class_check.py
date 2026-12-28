"""EXPLORE: what a row shows must fit what it states (board 408). A new row with one of these faults turns red:
 - with all three stages ticked the figure is the total the row states, never a sum of its stretches;
 - a write-up whose stretches miss that total by more than 3 % (a stretch counted twice, or one lacking) is looked at once and then listed here;
 - a stored record's years fit its own first and last day within 3 % (only where this PC has the data store)."""
import datetime
import json
import os
import pathlib
import sqlite3
import subprocess

import pytest

S = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
STORE = "C:/EdgeLog/fs_mirror/mirror.db"

# looked at on 28 December 2026: study -> the row numbers whose stretches were run one by one, share days, or leave one out on purpose.
# A new row belongs here only after its total was held against the run it came from.
LOOKED_AT = {
    "dipr2_0927": [1784, 1785],
    "diproll0926": [1778, 1779, 1780, 1781, 1782, 1783],
    "eqddresize": [466],
    "noise": [1, 2, 4, 6, 8, 9, 10, 12, 13, 14, 15, 17, 21, 22, 23, 24, 27],
    "noisesweep": [161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 176, 177],
    "orbhunt": [234, 235],
    "orbmoney": [1739, 1740, 1741, 1742, 1743, 1744, 1767],
    "orbntparity": [1088, 1089],
    "setups1": [1765],
    "ttmsqz12": [1611, 1612],
    "ttmsqz15": [1692, 1707],
    "ttmsqz6": [1287, 1314, 1337],
    "ttmsqz8": [1454],
    "ttmsqz9": [1469],
    "xfam": [60, 61, 62, 63, 64, 65],
}


def _rows(tmp_path):
    from test_index_guard import _node
    node = _node()
    if not node:
        pytest.skip("no node binary on this machine")
    i = S.index("\n      const RESEARCH_STUDIES=[") + 1
    js = S[i:S.index("\n      ];", i) + 9] + """
const o=[];RESEARCH_STUDIES.forEach(st=>(st.rows||[]).forEach(r=>{const f=x=>typeof x==='number'&&isFinite(x)?x:null;
  o.push({k:st.key,n:r.n,wh:!!r.wh,p:[r.is,r.wf,r.lb].map(f),tot:f(r.tot)});}));process.stdout.write(JSON.stringify(o));"""
    f = tmp_path / "rows.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def off_total(rows):
    out = {}
    for r in rows:
        p = [x for x in r["p"] if x is not None]
        if r["tot"] and not r["wh"] and len(p) > 1 and abs(sum(p) - r["tot"]) > max(2, 0.03 * abs(r["tot"])):
            out.setdefault(r["k"], []).append(r["n"])
    return out


def off_years(recs):
    bad = []
    for i, r in recs:
        f = (r.get("filled") or {}).get("figures") or {}
        a, b, y = (r.get(k) or f.get(k) for k in ("win_start", "win_end", "years"))
        if not (a and b and y):
            continue
        d = datetime.date.fromisoformat
        w = ((d(str(b)[:10]) - d(str(a)[:10])).days + 1) / 365.25
        if abs(y - w) > max(0.02, 0.03 * w):
            bad.append((i, y, round(w, 3)))
    return bad


def test_all_three_ticked_is_the_stated_total():
    a = S.index("const _reSegVal=(rw,segOv)=>{")
    body = S[a:S.index("const _reSegMiss=", a)]
    assert body.index("if(segs.length===3&&q.length)return T;") < body.index("let t=0,got=0;")


def test_no_new_row_misses_its_total(tmp_path):
    rows = _rows(tmp_path)
    assert len(rows) > 1500
    new = {k: sorted(set(v) - set(LOOKED_AT.get(k, []))) for k, v in off_total(rows).items()}
    new = {k: v for k, v in new.items() if v}
    assert not new, "stretches and total do not fit, hold the total against the run: %s" % new


def test_the_checks_do_fire():
    r = dict(k="x", n=1, wh=False, p=[100, 200, 50], tot=350)
    assert not off_total([r])
    assert off_total([dict(r, p=[100, 300, 50])]) == {"x": [1]}      # its first stage counted twice
    assert off_total([dict(r, p=[None, 200, 50])]) == {"x": [1]}     # its first stage lacking
    q = dict(win_start="2020-01-01", win_end="2020-12-31", years=1.0)
    assert not off_years([("a", q)])
    assert off_years([("a", dict(q, years=16.1))])


@pytest.mark.skipif(not os.path.exists(STORE), reason="no data store on this machine")
def test_years_of_the_stored_records_fit_their_days():
    c = sqlite3.connect("file:%s?mode=ro" % STORE, uri=True)
    try:
        L = []
        for i, t in c.execute("select id,data from docs where coll='research_runs'"):
            r = json.loads(t)
            L.append((i, r["data"] if set(r) == {"data"} else r))
    finally:
        c.close()
    bad = off_years(L)
    assert not bad, bad[:20]
