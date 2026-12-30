"""PICK6 #511: entries whose answer never came (S7's reading of d721119a, 2026-12-30). Sent
together, one short outage can lose all six answers; what Webull took must still be closed,
on the real adapter's books, and what nobody knows must be said."""
import pytest

import _webull_stand_in as W
from _webull_stand_in import at
from api import eodrev_exec as ex

LEGS = list(W.NAMES)
ALL_LOST = {f"{g}-O": "lost" for g in LEGS}


def _go(tmp_path, monkeypatch, **kw):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, **kw)
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock)
    return wb, rec, notes, clock


def _closes(wb, what="X"):
    return sorted(x for _, x, _, _ in wb.taken if x.endswith("-" + what))


def test_six_lost_answers_all_filled_six_exits(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send=ALL_LOST)
    assert _closes(wb) == sorted(f"{g}-X" for g in LEGS)
    assert {t for t, x, _, _ in wb.taken if x.endswith("-X")} == {"15:59:50"}
    assert wb.held() == {} and notes == [] and rec["one_sided"] is None
    assert all(e["filled_qty"] == e["exit_filled"] == e["qty"] for e in rec["entries"])


@pytest.mark.parametrize("leg", ["L2", "S3"])
def test_one_lost_answer(tmp_path, monkeypatch, leg):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={f"{leg}-O": "lost"})
    assert len(_closes(wb)) == 6 and wb.held() == {} and notes == []


def test_one_order_never_arrived_its_partner_is_taken_back(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={"S1-O": "gone"})
    uw = [(t, x) for t, x, _, _ in wb.taken if x.endswith("-UW")]
    assert uw == [("15:31:00", "L1-UW")]            # not at 15:30:02: "no such order" is too early there
    assert len(_closes(wb)) == 4 and wb.held() == {} and len(notes) == 1 and "JPM" in notes[0]


def test_nobody_knows_is_said_and_never_called_flattened(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send=ALL_LOST, dark=lambda t: True)
    assert len(wb.held()) == 6 and len(wb.taken) == 6             # nothing sent on a guess
    assert not any("flattened" in n or "refused" in n for n in notes)
    for sym in W.NAMES.values():
        assert sum("MAY BE HELD" in n and sym in n for n in notes) == 2          # 15:31 and at the exit


def test_answer_readable_again_only_at_prep(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send=ALL_LOST, dark=lambda t: t < "15:59:00")
    assert len(_closes(wb)) == 6 and wb.held() == {}


def test_lost_answer_still_working_at_the_close(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={"L1-O": "lost"}, fill={"L1-O": 5})
    assert ("15:59:50", "L1-X", "SELL", 5) in wb.taken and wb.held() == {}
    assert next(o for c, o in wb.orders.items() if c.endswith("L1-O"))["status"] == "CANCELLED"


def test_lost_answer_nothing_filled_is_cancelled(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={"L1-O": "lost"}, fill={"L1-O": 0})
    assert "L1-X" not in _closes(wb) and wb.held() == {}
    assert next(o for c, o in wb.orders.items() if c.endswith("L1-O"))["status"] == "CANCELLED"


def test_partner_with_a_lost_answer_is_taken_back(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={"L1-O": "lost", "S1-O": "refused"})
    assert _closes(wb, "UW") == ["L1-UW"] and len(_closes(wb)) == 4 and wb.held() == {}


def test_partner_found_open_after_the_pair_rule_goes_too(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send={"L1-O": "lost", "S1-O": "refused"},
                            dark=lambda t: t < "15:31:00")
    assert [(t, x) for t, x, _, _ in wb.taken if x.endswith("-UW")] == [("15:31:00", "L1-UW")]
    assert wb.held() == {} and any("open after all" in n for n in notes)


def test_flattened_basket_names_the_ones_without_an_answer(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, dark=lambda t: t < "15:31:00",
                            send={"L1-O": "refused", "L2-O": "refused", "S3-O": "lost"})
    n = next(n for n in notes if "entries refused" in n)
    assert "no answer yet, may be held: LLY" in n and wb.held() == {}


@pytest.mark.parametrize("fills", [{}, {"L1-O": 5, "S2-O": 0}])
@pytest.mark.parametrize("how,when", [("run", "15:30:20"), ("run", "15:55:00"), ("resume", "15:45:00")])
def test_crash_with_the_six_out_then_a_restart(tmp_path, monkeypatch, how, when, fills):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, fill=fills)
    W.day(tmp_path, monkeypatch, wb, clock, die=True)
    assert len(wb.taken) == 6 and wb.held()
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock, start=at(when), resume=how == "resume")
    assert sum(x.endswith("-O") for _, x, _, _ in wb.taken) == 6           # no entry goes twice
    assert wb.held() == {} and rec["result"] == "traded" and "RESTART" in notes[0]


def test_crash_then_a_start_after_1600_says_so(tmp_path, monkeypatch):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock)
    W.day(tmp_path, monkeypatch, wb, clock, die=True)
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock, start=at("16:20:00"), resume=True)
    assert len(wb.taken) == 6 and "6 basket legs still open" in notes[0]


def test_lost_answers_filled_without_a_price_are_counted(tmp_path, monkeypatch):
    wb, rec, notes, _ = _go(tmp_path, monkeypatch, send=ALL_LOST, no_price=True)
    assert len(_closes(wb)) == 6 and wb.held() == {}


def test_empty_plan_runs_through(tmp_path, monkeypatch):
    W.quiet(monkeypatch)
    monkeypatch.setattr(ex, "plan_entries", lambda *a: [])
    wb, rec, notes, _ = _go(tmp_path, monkeypatch)
    assert rec["result"] == "traded" and rec["entries"] == [] and wb.taken == []


def test_late_start_leaves_webull_time_to_refuse(tmp_path, monkeypatch):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock, seen = {"t": at("15:45:00")}, []
    wb = W.Webull(clock)
    orig = wb.get_order_detail
    wb.get_order_detail = lambda a, c: (seen.append(clock["t"].strftime("%H:%M:%S")), orig(a, c))[1]
    W.day(tmp_path, monkeypatch, wb, clock)
    assert min(seen) == "15:45:30" and wb.held() == {}
