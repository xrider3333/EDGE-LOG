"""12-30: a closed trade of an ES line keeps the ES to QQQ factor it was first published with. Synthetic only: no master, no Firestore."""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import book_asif_series as b            # noqa: E402

SLIP = 0.01


def leg(beta, trades):
    """trades = [(entry, gross QQQ $ a share at beta 1, shares, open)]"""
    rows, day, lb = [], {}, 0.0
    for et, g, sh, op in trades:
        usd = round(g * beta * sh - 2 * SLIP * sh, 2)
        r = {"et": et, "xt": et[:10] + "T15:30", "d": et[:10], "side": "long", "ep": 1.0, "xp": 2.0, "size": 1.0, "pnl": g * 50,
             "q": {"sh": sh, "usd": usd, "risk_usd": round(0.2 * beta, 4)}}
        if op:
            r["open"] = True
            lb += usd
        else:
            day[et[:10]] = day.get(et[:10], 0.0) + usd
        rows.append(r)
    ds = sorted(day)
    return {"d": ds, "p": [1.0] * len(ds), "net": float(len(ds)), "tr": rows,
            "qqq": {"d": ds, "p": [round(day[x], 2) for x in ds], "net": round(sum(day.values()), 2), "beta": beta, "rule": "R.",
                    "last_bar_usd": round(lb, 2)}}


T = [("2026-06-22T12:30", 0.4159, 30, 0), ("2026-08-27T10:30", -0.0932, 30, 0), ("2026-10-14T10:00", 3.3759, 60, 0),
     ("2026-10-14T12:00", 1.1111, 45, 0)]
MONEY = lambda rec: [r["q"] for r in rec["tr"]]          # noqa: E731


def test_a_factor_that_moves_the_next_day_changes_no_closed_trade():
    page = leg(1.424, T)
    saved = None
    for beta in (1.422, 1.431, 1.2, 1.424):
        out, new = b.keep_es_factor(leg(beta, T), saved, page, "2026-12-30", SLIP)
        assert MONEY(out) == MONEY(page) and out["qqq"]["p"] == page["qqq"]["p"] and out["qqq"]["net"] == page["qqq"]["net"]
        assert out["p"] == page["p"] and out["net"] == page["net"]
        assert (len(new) == 4 and all(e["b"] == 1.424 for e in new.values())) if saved is None else new == {}
        saved = saved or new
        page = out


def test_a_new_trade_gets_the_factor_of_its_day_and_an_open_one_todays():
    page, saved = b.keep_es_factor(leg(1.424, T), None, None, "2026-12-30", SLIP)
    op = T + [("2026-12-31T10:00", 2.0, 30, 1)]
    out, new = b.keep_es_factor(leg(1.40, op), saved, page, "2026-12-31", SLIP)
    assert MONEY(out)[:4] == MONEY(page) and MONEY(out)[4] == MONEY(leg(1.40, op))[4] and new == {}
    assert out["qqq"]["last_bar_usd"] == leg(1.40, op)["qqq"]["last_bar_usd"]
    done = T + [("2026-12-31T10:00", 2.5, 30, 0)]
    out2, new2 = b.keep_es_factor(leg(1.41, done), saved, out, "2027-01-04", SLIP)
    assert list(new2) == ["2026-12-31T10:00|long"] and new2["2026-12-31T10:00|long"]["b"] == 1.41
    assert MONEY(out2)[:4] == MONEY(page) and MONEY(out2)[4] == MONEY(leg(1.41, done))[4]
    assert out2["qqq"]["net"] == round(sum(q["usd"] for q in MONEY(out2)), 2)


def test_other_points_of_an_old_trade_are_not_hidden():
    page, saved = b.keep_es_factor(leg(1.424, T), None, None, "2026-12-30", SLIP)
    moved = [("2026-06-22T12:30", 0.5, 30, 0)] + T[1:]
    out, _ = b.keep_es_factor(leg(1.40, moved), saved, page, "2026-12-31", SLIP)
    assert abs(MONEY(out)[0]["usd"] - MONEY(leg(1.424, moved))[0]["usd"]) < 0.011 and MONEY(out)[1:] == MONEY(page)[1:]


class _Doc:
    def __init__(self, store, name):
        self.s, self.n = store, name

    def collection(self, n):
        return self

    def document(self, n):
        return _Doc(self.s, n)

    def set(self, v):
        self.s[self.n] = copy.deepcopy(v)


def test_main_keeps_only_the_named_line(monkeypatch, tmp_path):
    legs, store = {"TTMx3": {"id": "TTMx3"}, "OTHER": {"id": "OTHER"}}, {}
    table = tmp_path / "t.json"
    table.write_text(json.dumps({"books": {"B": {"legs": list(legs.values())}}}))
    for k, v in {"OUT_DIR": str(tmp_path), "KEEL_SIZES": str(tmp_path / "k.json"), "ES_FACTORS": str(tmp_path / "f.json"),
                 "_db": lambda: _Doc(store, ""), "requested_legs": lambda db: [], "stale_alarm": lambda *a: None}.items():
        monkeypatch.setattr(b, k, v)

    def go(rec):
        monkeypatch.setattr(b, "build_leg", lambda k, l, force=False: (copy.deepcopy(rec), True))
        assert b.main(["--src", str(table), "--no-panel-refresh"]) == 0
        return [[r["q"] for r in store["book_asif_trades_" + k]["rows"]] for k in ("TTMx3", "OTHER")]

    one, two, three = leg(1.424, T), leg(1.422, T), leg(1.3, T)
    assert go(one) == [MONEY(one), MONEY(one)]
    assert go(two) == [MONEY(one), MONEY(two)]
    assert store["book_asif"]["legs"]["TTMx3"]["qqq"]["net"] == one["qqq"]["net"]
    assert {e["b"] for e in json.loads((tmp_path / "f.json").read_text())["legs"]["TTMx3"].values()} == {1.424}
    (tmp_path / "f.json").write_text("{half")               # a damaged file: the line stays as published
    assert go(three) == [MONEY(one), MONEY(three)] and (tmp_path / "f.json").read_text() == "{half"
