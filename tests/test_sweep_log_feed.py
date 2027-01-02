"""Board 503: the log of the sweeps (tools/sweep_log_feed.py). Made-up lines, a temp folder, no Drive, no live store."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import sweep_log_feed as F


def line(id_="c1", **k):
    d = {"id": id_, "t": "2027-01-02T10:00:00-07:00", "end": None, "sweep": "Charts", "round": 3, "page": "v102.9",
         "done": 4, "parts": 40, "status": "running", "streak": 0, "note": "", "finds": []}
    d.update(k)
    return json.dumps(d)


def go(tmp_path, lines, st, now):
    p = tmp_path / "rounds.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(p, (1.7e9, 1.7e9 + len(lines)))
    out = []
    return F.step(st, str(p), out.append, now), out


def test_newest_line_of_an_id_wins_and_newest_round_is_first():
    raw = "\n".join([line("a", done=1), line("b", t="2027-01-02T12:00:00-07:00"), line("a", status="clean", done=40)])
    rows, sk = F.rows_of(raw.encode())
    assert [(r["id"], r["status"], r["done"]) for r in rows] == [("b", "running", 4), ("a", "clean", 40)]
    assert sk == {"bad": 0, "private": 0}


def test_lines_are_checked():
    bad = ["{half", "[]", line(""), line("x", status="odd")]
    priv = [line("p", note="net $1,250 off"), line("p", page="ACCT"), line("p", secret="DEMO12345"),
            line("p", finds=[{"where": "Ledger", "what": "account 12345678 shown"}]), line("p", note="450 dollars")]
    ok = line("ok", extra="x", note="n" * 999, sweep="Nope", round="7",
              finds=[{"where": "w" * 999, "what": "box cut at 1480 px", "verdict": "?", "fixed": "v102.98", "z": 1}])
    rows, sk = F.rows_of("\n".join(bad + priv + [ok]).encode())
    assert sk == {"bad": 4, "private": 5} and [r["id"] for r in rows] == ["ok"]
    r = rows[0]
    assert "extra" not in r and len(r["note"]) == 400 and r["sweep"] == "" and r["round"] is None
    assert r["finds"] == [{"where": "w" * 120, "what": "box cut at 1480 px", "verdict": "open", "fixed": "v102.98"}]


def test_ordinary_sweep_text_is_not_taken_for_an_account():
    for s in ("charts_20270102_101500", "20270102", "run #617.35 at 2,023 x 994", "TTMSQZ_3_0_ES30SS20",
              "v102.99 7a1fe572"):
        assert not F.private({"note": s}), s


def test_writes_only_when_needed(tmp_path):
    st, T = {}, 1.8e9
    assert F.step(st, str(tmp_path / "none.jsonl"), None, T) == "no file" and st == {}
    _, out = go(tmp_path, [line()], st, T)
    assert len(out) == 1 and out[0]["rows"][0]["done"] == 4
    assert go(tmp_path, [line()], st, T) == ("same file", [])
    assert go(tmp_path, [line(), line()], st, T + 60) == ("same rows", [])
    L = [line(), line(), line(done=5)]
    assert go(tmp_path, L, st, T + 120) == ("only counting", [])
    _, out = go(tmp_path, L, st, T + 301)              # the same file again: the count that waited goes out
    assert out and out[0]["rows"][0]["done"] == 5
    _, out = go(tmp_path, L + [line(done=6, status="finds")], st, T + 310)
    assert out, "a new status must not wait"
    assert go(tmp_path, ["{"], st, T + 900) == ("no good line", [])


def test_a_failed_write_is_tried_again(tmp_path):
    p = tmp_path / "r.jsonl"
    p.write_text(line(), encoding="utf-8")

    def no(_):
        raise RuntimeError("store busy")
    st, out = {}, []
    with pytest.raises(RuntimeError):
        F.step(st, str(p), no, 1.8e9)
    F.step(st, str(p), out.append, 1.8e9 + 1)
    assert len(out) == 1


def test_400_rows_and_the_size_limit():
    big = [{"where": "w" * 120, "what": "x" * 300} for _ in range(60)]
    rows, _ = F.rows_of("\n".join(line("r%d" % i, t=1.79e9 + i) for i in range(450)).encode())
    assert len(rows) == 400 and rows[0]["id"] == "r449"
    rows, _ = F.rows_of("\n".join(line("r%d" % i, t=1.79e9 + i, finds=big) for i in range(100)).encode())
    assert rows[0]["id"] == "r99" and len(json.dumps(rows)) <= F.MAX_DOC + 2


def test_it_lands_in_a_store_and_waits_for_the_push(tmp_path, monkeypatch):
    import fs_mirror
    db, real = str(tmp_path / "m.db"), fs_mirror.connect
    monkeypatch.setattr(fs_mirror, "connect", lambda *a: real(db))
    F.store_put({"updated": "x", "rows": [{"id": "a"}], "skipped": {"bad": 0, "private": 0}})
    con = real(db)
    try:
        assert fs_mirror.get(con, F.DOC)["rows"] == [{"id": "a"}]
        assert [p[0] for p in fs_mirror.pending(con)] == [F.DOC]
    finally:
        con.close()
