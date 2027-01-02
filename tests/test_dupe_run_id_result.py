"""A finished test carries the number of its run (the runner writes run_id onto the job). That number is a result, so it
must not hide the repeat; where run_id is an input (sizing of a run) it must count (board 498). The page and the runner
are asked the same questions."""
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

from api import dupe_guard as DG

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = {"type": "validate", "strategy": "NOISE_1_1_SBS.py", "date_from": "2010-06-06", "date_to": "", "instrument": "NQ",
     "timeframe": "5m", "source": "db_noadj_rth", "session": "rth", "mult": 20, "n_trials": 900, "lockbox_months": 12,
     "wf_cut": "session"}
SZ = {"type": "backtest", "kind": "sizing", "strategy": "NOISE_1_1_SBS.py", "instrument": "NQ", "run_id": "505"}
DONE = {"status": "done", "finishedAt": 1787064394.0}
CASES = [   # name, the new job, the finished one, is it a repeat?
    ("finished validate with a run number", V, dict(V, run_id=505, **DONE), True),
    ("AV1 against AV2", dict(V, lockbox_months=48, variant="validate2"), dict(V, run_id=505, **DONE), False),
    ("sizing of two runs", SZ, dict(SZ, run_id="506", **DONE), False),
    ("sizing of the same run", SZ, dict(SZ, **DONE), True),
    ("another warm-up (#409 / #410)", dict(V, warm_days=300), dict(V, warm_days=0, run_id=409, **DONE), False),
]


@pytest.mark.parametrize("name,new,old,want", CASES, ids=[c[0] for c in CASES])
def test_runner(name, new, old, want):
    m = DG.scan_for_duplicate(new, [("old", old)])
    assert bool(m) is want
    if m and old.get("run_id"):
        assert m["run_id"] == old["run_id"] and "Same settings as run #" in DG.describe(m)


def test_page_agrees_with_the_runner():
    node = shutil.which("node")
    if not node:                                   # Playwright brings its own
        try:
            import playwright
            node = next((str(p) for p in pathlib.Path(playwright.__file__).parent.glob("driver/node*") if p.is_file()), None)
        except ImportError:
            pass
    if not node:
        pytest.skip("no node")
    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    src = html[html.index("const DUPE_FIELDS=["):html.index("const gc=n=>")]
    web = re.findall(r"'([^']+)'", re.search(r"const DUPE_RUN_ID_IS_RESULT=\[(.*?)\];", src).group(1))
    assert tuple(web) == DG.RUN_ID_IS_RESULT
    js = ("const runShown=x=>String(x),_localStamp=d=>'a date';" + src
          + "const C=%s;console.log(JSON.stringify(C.map(c=>{const d=dupeFind(c[1],[c[2]]);return [!!d,d?dupeAsk(d):''];})));" % json.dumps(CASES))
    out = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True).stdout)
    assert [o[0] for o in out] == [c[3] for c in CASES]
    assert out[0][1].startswith("Same settings as run #505, of a date.")
