"""12-30 (board 440): the size of a KEEL trade is saved once, when the page first shows it, and never worked out again.
(board 445): the trades a repair adds to #524 after the fact are marked. Synthetic only: no master, no Firestore."""
import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import book_asif_series as b            # noqa: E402

PER = 10        # shares of one size


def row(et, size, one=100.0, open_=False, day=None):
    sh = b.box_sized_shares(PER, size, 60)[0]
    r = {"et": et, "xt": et[:10] + "T15:55", "d": day or et[:10], "side": "long", "ep": 100.0, "xp": 105.0, "size": size,
         "pnl": round(one * size, 2), "risk_usd": 50.0, "q": {"sh": sh, "usd": round(0.5 * sh, 2), "risk_usd": 0.25}}
    if open_:
        r["open"] = True
    return r


def leg(rows):
    def sums(val):
        o = {}
        for r in rows:
            if not r.get("open"):
                o[r["d"]] = o.get(r["d"], 0.0) + val(r)
        return o
    p, q = sums(lambda r: r["pnl"]), sums(lambda r: r["q"]["usd"])
    lb = [r for r in rows if r.get("open")]
    sh = sorted({r["q"]["sh"] for r in rows if not r.get("open")})
    qqq = {"d": sorted(q), "p": [round(q[d], 2) for d in sorted(q)], "net": round(sum(q.values()), 2), "shares": PER,
           "last_bar_usd": round(sum(r["q"]["usd"] for r in lb), 2)}
    if len(sh) > 1:
        qqq["shares_range"] = [sh[0], sh[-1]]
    return {"d": sorted(p), "p": [round(p[d], 2) for d in sorted(p)], "n": [1] * len(p), "net": round(sum(p.values()), 2),
            "last_bar_usd": round(sum(r["pnl"] for r in lb), 2), "tr": rows, "qqq": qqq}


def plain(rec):
    """without the marks: what the money looks like"""
    return dict(rec, tr=[{k: v for k, v in r.items() if k != "late"} for r in rec["tr"]])


A = [row("2026-07-01T10:00", 1.0), row("2026-07-02T10:00", 1.5), row("2026-07-02T11:00", 2.0)]


def test_the_first_time_everything_stays_and_is_marked():
    raw = leg(copy.deepcopy(A))
    out, new = b.keep_keel_sizes(raw, None, raw, "2026-12-30", 60)
    assert plain(out) == raw
    assert [r["late"] for r in out["tr"]] == [1, 1, 1] and len(new) == 3
    assert "late" not in raw["tr"][0]                       # the replayed record itself is untouched


def test_a_size_worked_out_again_changes_nothing_on_the_page():
    old = leg(copy.deepcopy(A))
    shown, saved = b.keep_keel_sizes(old, None, old, "2026-12-30", 60)
    again = leg([row("2026-07-01T10:00", 3.0), row("2026-07-02T10:00", 0.5), row("2026-07-02T11:00", 2.0),
                 row("2026-12-31T10:00", 0.7)])
    out, new = b.keep_keel_sizes(again, saved, shown, "2026-12-31", 60)
    want = leg(copy.deepcopy(A) + [row("2026-12-31T10:00", 0.7)])
    assert plain(out) == want
    assert list(new) == ["2026-12-31T10:00|long"] and new["2026-12-31T10:00|long"]["late"] == 0
    assert "late" not in out["tr"][-1]


def test_a_trade_first_seen_on_a_later_day_is_marked():
    raw = leg([row("2026-12-31T10:00", 1.2)])
    out, new = b.keep_keel_sizes(raw, {}, {}, "2027-01-04", 60)
    assert out["tr"][0]["late"] == 1 and new["2026-12-31T10:00|long"]["s"] == 1.2


def test_an_open_trade_keeps_its_size_when_it_closes():
    day1 = leg([row("2026-12-31T10:00", 1.5, open_=True)])
    shown, saved = b.keep_keel_sizes(day1, {}, {}, "2026-12-31", 60)
    again = leg([row("2026-12-31T10:00", 2.5, open_=True)])
    assert plain(b.keep_keel_sizes(again, saved, shown, "2026-12-31", 60)[0]) == day1
    closed = leg([row("2026-12-31T10:00", 2.5, one=80.0)])
    out, new = b.keep_keel_sizes(closed, saved, shown, "2027-01-04", 60)
    assert plain(out) == leg([row("2026-12-31T10:00", 1.5, one=80.0)]) and not new


def test_published_but_not_saved_takes_the_size_of_the_page():
    """the PC stopped between the page and the file"""
    shown = leg([row("2026-12-31T10:00", 1.5)])
    out, new = b.keep_keel_sizes(leg([row("2026-12-31T10:00", 2.0)]), {}, shown, "2027-01-04", 60)
    assert out["tr"][0]["size"] == 1.5 and new["2026-12-31T10:00|long"]["late"] == 0


def test_the_money_comes_back_to_the_cent():
    """the row shows 3 decimals of the size; the unrounded one is read back from the money, the shares are saved as they were"""
    def real(x, sh):
        net = round(((28337.25 - 28000.0) - 0.533) * 20.0 * x, 2)
        r = dict(row("2026-07-01T10:00", 1.0), ep=28000.0, xp=28337.25, size=round(x, 3), pnl=net, q={"sh": sh, "usd": 1.1 * sh})
        return dict(leg([r]), cost_pts=0.533, mult=20.0, weight=1.0)
    page = real(1.2504321, 13)
    shown, saved = b.keep_keel_sizes(page, None, page, "2026-12-30", 60)
    out, _ = b.keep_keel_sizes(real(3.1, 31), saved, shown, "2026-12-31", 60)
    assert out["tr"][0]["pnl"] == page["tr"][0]["pnl"] and out["net"] == page["net"]
    assert out["tr"][0]["q"]["sh"] == 13


def test_the_file_never_changes_an_entry(tmp_path):
    f = str(tmp_path / "k.json")
    b.save_keel_sizes({"X": {"a|long": {"s": 1.5, "late": 0, "on": "d1"}}}, f)
    b.save_keel_sizes({"X": {"a|long": {"s": 9.0, "late": 1, "on": "d2"}, "b|long": {"s": 2.0, "late": 0, "on": "d2"}}}, f)
    have = b.load_keel_sizes(f)["legs"]["X"]
    assert have["a|long"]["s"] == 1.5 and have["b|long"]["s"] == 2.0
    with open(f, "w") as g:
        g.write("{half")
    with pytest.raises(ValueError):
        b.save_keel_sizes({"X": {"c|long": {"s": 1.0}}}, f)
    assert open(f).read() == "{half"


class _Doc:
    def __init__(self, store, name):
        self.s, self.n = store, name

    def collection(self, n):
        return self

    def document(self, n):
        return _Doc(self.s, n)

    def set(self, v):
        if self.s.get("fail"):
            raise RuntimeError("store down")
        self.s[self.n] = copy.deepcopy(v)


def _main(monkeypatch, tmp_path, store, recs):
    legs = {"NOISE545_keel": {"id": "NOISE545_keel"}, "OTHER": {"id": "OTHER"}}
    table = tmp_path / "t.json"
    table.write_text(json.dumps({"books": {"B": {"legs": list(legs.values())}}}))
    monkeypatch.setattr(b, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(b, "KEEL_SIZES", str(tmp_path / "keel_sizes.json"))
    monkeypatch.setattr(b, "_db", lambda: _Doc(store, ""))
    monkeypatch.setattr(b, "requested_legs", lambda db: [])
    monkeypatch.setattr(b, "stale_alarm", lambda *a: None)
    monkeypatch.setattr(b, "build_leg", lambda k, l, force=False: (copy.deepcopy(recs[k]), True))
    return b.main(["--src", str(table), "--no-panel-refresh"])


def test_main_saves_only_what_the_page_has(monkeypatch, tmp_path):
    store, one, two = {}, leg(copy.deepcopy(A)), leg([row(r["et"], r["size"] * 2) for r in A])
    f = tmp_path / "keel_sizes.json"
    store["fail"] = True
    with pytest.raises(RuntimeError):
        _main(monkeypatch, tmp_path, store, {"NOISE545_keel": one, "OTHER": one})
    assert not f.exists()
    store.pop("fail")
    assert _main(monkeypatch, tmp_path, store, {"NOISE545_keel": one, "OTHER": one}) == 0
    assert _main(monkeypatch, tmp_path, store, {"NOISE545_keel": two, "OTHER": two}) == 0
    assert [r["size"] for r in store["book_asif_trades_NOISE545_keel"]["rows"]] == [1.0, 1.5, 2.0]
    assert store["book_asif"]["legs"]["NOISE545_keel"]["net"] == one["net"]
    assert [r["size"] for r in store["book_asif_trades_OTHER"]["rows"]] == [2.0, 3.0, 4.0]      # only KEEL lines are held
    f.write_text("{half")
    three = leg([row(r["et"], 0.5) for r in A])
    assert _main(monkeypatch, tmp_path, store, {"NOISE545_keel": three, "OTHER": three}) == 0
    assert [r["size"] for r in store["book_asif_trades_NOISE545_keel"]["rows"]] == [1.0, 1.5, 2.0]
    assert store["book_asif"]["legs"]["OTHER"]["net"] == three["net"] and f.read_text() == "{half"


def test_late_mark_of_524():
    s = b.LEG_SPECS["OPUS55a"]
    assert s["warm_from"] <= "2024-11-01"                   # 370 full sessions before 2026-06-01, with room
    rows = [{"et": "2026-07-01T12:00"}, {"et": "2026-07-01T15:00"}, {"et": "2026-12-31T12:00"}]
    assert [r.get("late") for r in b.mark_late(rows, s["late"])] == [1, None, None]
    assert b.mark_late([{"et": "2026-07-01T12:00"}], None) == [{"et": "2026-07-01T12:00"}]
