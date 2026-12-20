"""Chart speed sweep 12-20, round 2: the master lookup kept between chart requests, the 10-second contract choice made
for all bars at once (same answers as the bar-by-bar loop it replaced), and the page redrawing only the marks when a
panel / ADJ toggle changes nothing else."""
import os

import numpy as np
import pytest

from api import bars as B
from augur_engine import data

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _old_loop(bars, t, inst, off, shift, ref):
    """The loop _sub_minute_contract ran before this sweep, word for word."""
    near = [k for k in range(len(inst)) if (np.abs(t - inst[k]) <= 7 * 86400).any()]
    if not near:
        return
    for i, b in enumerate(bars):
        k = int(np.argmin(np.abs(inst - t[i])))
        if k not in near or abs(int(t[i]) - int(inst[k])) > 7 * 86400:
            continue
        alt = shift[i] - off[k] if t[i] < inst[k] else shift[i] + off[k]
        r = ref.get(int(t[i]) // 60)
        if r is not None:
            if abs(b["c"] + alt - r) < abs(b["c"] + shift[i] - r):
                shift[i] = alt
        elif b.get("nc"):
            shift[i] = alt


@pytest.mark.parametrize("seed", range(12))
def test_10s_contract_choice_equals_the_old_loop(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    base = 1_780_000_000
    inst = np.sort(base + rng.choice(np.arange(-40, 40) * 86400, size=int(rng.integers(1, 5)), replace=False)).astype("int64")
    if seed % 4 == 0:
        inst = np.array([base - 86400, base + 86400], dtype="int64")           # a bar exactly between two switches: the first wins
    off = np.round(rng.normal(60, 20, len(inst)) * 4) / 4
    n = 400
    t = np.sort(base + rng.integers(-9 * 86400, 9 * 86400, n) // 10 * 10).astype("int64")
    if seed % 4 == 0:
        t[:3] = [base - 86400, base, base + 86400]
        t.sort()
    if seed == 5:
        t = t + 60 * 86400                                                      # nothing within 7 days of a switch
    px = np.round((6000 + rng.normal(0, 30, n)) * 4) / 4
    bars = [{"t": "x", "c": float(px[i]), **({"nc": 1} if rng.random() < 0.3 else {})} for i in range(n)]
    shift0 = np.round(rng.normal(0, 40, n) * 4) / 4
    ref = {}
    for i in range(n):                                                          # a 1-minute close for about half the minutes,
        if rng.random() < 0.5:                                                  # near one candidate or the other, sometimes a dead heat
            k = int(np.argmin(np.abs(inst - t[i])))
            alt = shift0[i] - off[k] if t[i] < inst[k] else shift0[i] + off[k]
            pick = rng.integers(0, 3)
            ref[int(t[i]) // 60] = float(px[i] + (shift0[i] if pick == 0 else alt if pick == 1 else (shift0[i] + alt) / 2))
    want = shift0.copy()
    _old_loop(bars, t, inst, off, want, ref)

    class _A(dict):
        pass
    mins = sorted(ref)
    import pandas as pd
    arr = {"index": pd.to_datetime(np.array(mins, dtype="int64") * 60, unit="s", utc=True).tz_convert("US/Eastern"),
           "close": np.array([ref[m] for m in mins], dtype="float64")}
    monkeypatch.setattr(B, "find_master", lambda *a, **k: {"filename": "x.csv", "name": "x"})
    monkeypatch.setattr(B, "_window_arrays", lambda m, a, z, log=print: arr)
    from augur_engine import rolls as R
    monkeypatch.setattr(R, "roll_map", lambda t1, root, tf: {"shift_close": np.zeros(len(t1))})
    for b, tt in zip(bars, t):
        b["t"] = str(pd.Timestamp(int(tt), unit="s"))[:19]
    got = shift0.copy()
    B._sub_minute_contract("ES", "ES", bars, t, inst, off, got, lambda *a: None)
    assert np.array_equal(got, want)
    if seed == 5:
        assert np.array_equal(got, shift0)


def test_master_lookup_is_kept_until_the_registry_file_changes(monkeypatch, tmp_path):
    db = tmp_path / "reg.db"
    db.write_bytes(b"1")
    monkeypatch.setattr(data, "DB_PATH", str(db))
    calls = []
    monkeypatch.setattr(B, "find_master", lambda i, tf, se=None, so=None: (calls.append((i, tf, se, so)), {"filename": "%s%s.csv" % (i, tf), "n": len(calls)})[1])
    a = B._chart_master("ES", "5m", "eth")
    assert B._chart_master("ES", "5m", "eth") is a and len(calls) == 1          # the second ask reads nothing
    B._chart_master("ES", "5m", "rth")
    assert len(calls) == 2                                                       # another session is another question
    db.write_bytes(b"22")                                                        # the registry changed: asked again
    assert B._chart_master("ES", "5m", "eth")["n"] == 3
    monkeypatch.setattr(B, "find_master", lambda *a, **k: None)                  # a replaced lookup never gets the old rows
    assert B._chart_master("ES", "5m", "eth") is None


def test_master_lookup_with_no_registry_file_asks_every_time(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "DB_PATH", str(tmp_path / "missing.db"))
    calls = []
    monkeypatch.setattr(B, "find_master", lambda *a, **k: (calls.append(1), {"filename": "a.csv"})[1])
    B._chart_master("ES", "5m", "eth")
    B._chart_master("ES", "5m", "eth")
    assert len(calls) == 2


def test_a_miss_is_kept_too_and_falls_through_the_same_way(monkeypatch, tmp_path):
    db = tmp_path / "reg.db"
    db.write_bytes(b"1")
    monkeypatch.setattr(data, "DB_PATH", str(db))
    calls = []

    def fm(i, tf, se=None, so=None):
        calls.append((se, so))
        return {"filename": "q.csv"} if so == "alpaca_split_rth" else None
    monkeypatch.setattr(B, "find_master", fm)
    assert B._chart_master("SPY", "5m", "rth")["filename"] == "q.csv"
    n = len(calls)
    assert B._chart_master("SPY", "5m", "rth")["filename"] == "q.csv" and len(calls) == n


def test_page_redraws_only_the_marks_when_nothing_else_changes():
    assert "const mcMkDraw=P=>{if(!P.chart||!P.cs)return;" in HTML
    assert HTML.count("    mcMkDraw(P);") == 1                                   # the full redraw still sets them, through the same code
    assert "if(ch)mcDraw(P,'stay');else mcMkDraw(P);P.dirty=true;" in HTML       # ADJ: a pane with no adjusted bar keeps its candles
    assert "const baHas=days=>" in HTML and "const ch=baHas(P.days);baSet(P.days,on);" in HTML
    assert "(Z.bars||[]).length){mcMkDraw(Z);Z.dirty=true;}" in HTML             # picking a trade
    assert "if(d!==bkD){bkV=ts(d,0);bkD=d;}return bkV+s-" in HTML                # the day's midnight once per day
    assert "setTimeout(r,150)" not in HTML[HTML.index("const mcWsGo="):HTML.index("const mcWsLeave=")]


def test_page_lets_go_of_the_reads_used_longest_ago():
    assert "const brW=new Map(),BR_KEEP=150000;" in HTML
    assert "if(tot<=BR_KEEP||brMemo.size<=12)break;if(!brW.has(k))continue;" in HTML      # never one still on its way
    assert "pr.then(brTrim,()=>{brMemo.delete(k);brW.delete(k);});" in HTML               # a failed read is still forgotten at once
    assert "else{const v=brMemo.get(k);brMemo.delete(k);brMemo.set(k,v);}" in HTML        # a read used again becomes the newest


def test_rows_are_built_in_one_list_and_times_read_without_slicing():
    a = HTML.index("  const mcRows=P=>")
    body = HTML[a:HTML.index("const mcIc={", a)]
    assert "concat" not in body and "M.push(E[i])" in body and "minOf(E[i].t)<ANCHOR" in body and "minOf(E[i].t)>=960" in body
    for name in ("minOf", "secOf"):                                              # digits read from the text, anything else the old way
        a = HTML.index("  const %s=t=>{" % name)
        fn = HTML[a:HTML.index("};", a)]
        assert "charCodeAt(11)-48" in fn and "+t.slice(11,13)" in fn


def test_store_puts_itself_back_at_normal_priority(monkeypatch):
    """A scheduled task runs below normal, with low disk and memory priority: the store and its chart worker undo that."""
    import subprocess
    import sys
    from tools import fs_mirror_server as F
    got = F._normal_priority()
    if os.name != "nt":
        assert got is None
        return
    assert isinstance(got, dict)
    assert F._normal_priority() == {}                                            # already there: nothing to do, twice is safe
    code = ("import ctypes,sys,json;k=ctypes.WinDLL('kernel32');k.GetCurrentProcess.restype=ctypes.c_void_p;"
            "k.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint];k.GetPriorityClass.argtypes=[ctypes.c_void_p];"
            "h=k.GetCurrentProcess();k.SetPriorityClass(h,0x4000);sys.path.insert(0,sys.argv[1]);"
            "from tools import fs_mirror_server as F;a=k.GetPriorityClass(h);d=F._normal_priority();"
            "k.SetPriorityClass(h,0x80);e=F._normal_priority();print(json.dumps([a,d,k.GetPriorityClass(h)==0x80,e]))")
    out = subprocess.run([sys.executable, "-c", code, os.path.join(os.path.dirname(__file__), "..")], capture_output=True, text=True, timeout=120)
    import json
    was, did, high_kept, again = json.loads(out.stdout.strip().splitlines()[-1])
    assert was == 0x4000 and did.get("cpu") is True                              # below normal -> normal
    assert high_kept and "cpu" not in again                                      # a process above normal is left alone
    calls = []
    monkeypatch.setattr(F, "_normal_priority", lambda: calls.append(1) or {})
    F._cmd_worker_init()                                                         # the chart worker does it as it starts
    assert calls == [1]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
