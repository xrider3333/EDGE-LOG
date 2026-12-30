"""PICK6 #511: the close that takes a partner back loses its answer (old fault, 2026-12-30): it
was called refused and the normal exit sold the same shares a second time."""
import pytest

import _webull_stand_in as W
from _webull_stand_in import at


def _go(tmp_path, monkeypatch, uw, leg="L1", crash=False, **kw):
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    other = ("S" if leg[0] == "L" else "L") + leg[1]
    wb = W.Webull(clock, send={f"{other}-O": "refused", f"{leg}-UW": uw}, **kw)
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock)
    return wb, rec, notes


def _of(wb, leg="L1"):
    return [(t, x.split("-")[1], q) for t, x, _, q in wb.taken if x.startswith(leg) and not x.endswith("-O")]


@pytest.mark.parametrize("leg,sym", [("L1", "AAPL"), ("S2", "XOM")])
def test_done_at_webull_is_not_sold_again(tmp_path, monkeypatch, leg, sym):
    wb, rec, notes = _go(tmp_path, monkeypatch, "lost", leg)
    assert [w for _, w, _ in _of(wb, leg)] == ["UW"] and wb.held() == {}
    assert len(notes) == 1 and f"{sym} close sent, no answer" in notes[0]
    e = next(e for e in rec["entries"] if e["sym"] == sym)
    assert e["unwind"] == "closed" and e["exit_filled"] == e["filled_qty"] == e["qty"]


def test_never_arrived_is_sold_at_the_normal_time(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, "gone")
    assert _of(wb) == [("15:59:50", "X", 14)] and wb.held() == {}


def test_part_filled_sells_only_the_rest(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, "lost", fill={"L1-UW": 5})
    assert [(w, q) for _, w, q in _of(wb)] == [("UW", 14), ("FB", 9)] and wb.held() == {}


def test_accepted_but_nothing_filled_is_cancelled_then_sold(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, "lost", fill={"L1-UW": 0})
    assert _of(wb)[1:] == [("15:59:50", "X", 14)] and wb.held() == {}


def test_unreadable_to_the_end_sends_nothing_and_says_so(tmp_path, monkeypatch):
    wb, rec, notes = _go(tmp_path, monkeypatch, "lost", dark=lambda t: t >= "15:59:00")
    assert [w for _, w, _ in _of(wb)] == ["UW"] and "AAPL" not in wb.held()
    assert any("AAPL" in n and "check the account" in n for n in notes)


@pytest.mark.parametrize("uw,want", [("lost", ["UW"]), ("gone", ["X"])])
def test_restart_after_the_lost_answer(tmp_path, monkeypatch, uw, want):
    """The program dies after 15:31 and starts again at 15:45."""
    from api import eodrev_exec as ex
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, send={"S1-O": "refused", "L1-UW": uw})

    def dies(*a, **k):
        raise W.Died()
    with monkeypatch.context() as m:
        m.setattr(ex, "_close_out", dies)
        W.day(tmp_path, monkeypatch, wb, clock)
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock, start=at("15:45:00"))
    assert [w for _, w, _ in _of(wb)] == want and wb.held() == {} and rec["result"] == "traded"


# -- S7's reading of 30 December, second round -------------------------------------------------

@pytest.mark.parametrize("uw,want", [("dies taken", ["UW"]), ("dies gone", ["X"])])
def test_the_program_dies_inside_the_close(tmp_path, monkeypatch, uw, want):
    """L2 refused, S2 is taken back, the program dies in that send and starts again at 15:31:30."""
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, send={"L2-O": "refused", "S2-UW": uw})
    assert W.day(tmp_path, monkeypatch, wb, clock)[0] is None
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock, start=at("15:31:30"))
    assert [w for _, w, _ in _of(wb, "S2")] == want and wb.held() == {} and rec["result"] == "traded"


@pytest.mark.parametrize("uw,want", [("lost", ["UW"]), ("gone", ["X"])])
def test_it_dies_before_the_1531_look(tmp_path, monkeypatch, uw, want):
    """The answer to the close is lost at 15:30:02, the program dies while it waits for 15:31."""
    from api import eodrev_exec as ex
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    wb = W.Webull(clock, send={"S1-O": "refused", "L1-UW": uw})
    real, seen = ex._save_basket, []

    def dies_after_the_guard(p, state, day, entries):
        real(p, state, day, entries)
        if any(e.get("unwind") == "close unclear" and e["exit_reason"] != "being sent" for e in entries):
            seen.append(1)
            raise W.Died()
    with monkeypatch.context() as m:
        m.setattr(ex, "_save_basket", dies_after_the_guard)
        W.day(tmp_path, monkeypatch, wb, clock)
    assert seen and clock["t"] < at("15:31:00")
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock, start=at("15:31:30"))
    assert [w for _, w, _ in _of(wb)] == want and wb.held() == {} and rec["result"] == "traded"


@pytest.mark.parametrize("n", [0, 5])
def test_an_accepted_cancel_that_fills_after_all_is_sold(tmp_path, monkeypatch, n):
    """Webull accepts the cancel, still says working, and fills the rest later."""
    wb, rec, notes = _go(tmp_path, monkeypatch, "ok", fill={"L1-O": n}, late_fill={"L1-O": "15:30:30"})
    assert _of(wb) == [("15:59:50", "X", 14)] and wb.held() == {}
    assert any("AAPL" in x and "cancel not confirmed" in x for x in notes)


def test_the_late_fill_is_seen_within_the_reads(tmp_path, monkeypatch):
    from api import eodrev_exec as ex
    import datetime as dt
    W.quiet(monkeypatch)
    W.signal_file(tmp_path)
    clock = {"t": at("15:27:00")}
    monkeypatch.setattr(ex, "LOOKUP_PAUSE_S", 1.0)
    monkeypatch.setattr(ex.time, "sleep", lambda s: clock.update(t=clock["t"] + dt.timedelta(seconds=s)))
    wb = W.Webull(clock, send={"S1-O": "refused"}, fill={"L1-O": 0}, late_fill={"L1-O": "15:30:03"})
    rec, notes = W.day(tmp_path, monkeypatch, wb, clock)
    assert [(w, q) for _, w, q in _of(wb)] == [("UW", 14)] and wb.held() == {}
