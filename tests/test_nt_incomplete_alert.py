"""tools/nt_incomplete_alert.py: one phone note per outage of a NinjaTrader paper strategy."""
import datetime as dt
import json

import pytest

from api import ntfy_push
from tools import nt_incomplete_alert as A

BAD = "INCOMPLETE: still not Realtime -> EdgeLogNOISE, EdgeLogENGUQ1m"
GONE = '  [enable] status=404 {"error": "no reachable strategy named EdgeLogNOISE"}'
GOOD = "healthy: bridge up, all expected strategies Realtime (EdgeLogNOISE, EdgeLogENGUQ1m)"
NIGHT = "night mode until Mon 05:45 - not touching NinjaTrader"


def every3(day, h0, m0, n, text=BAD):
    t = dt.datetime.strptime("%s %02d:%02d:00" % (day, h0, m0), "%Y-%m-%d %H:%M:%S")
    return ["%s  %s" % ((t + dt.timedelta(minutes=3 * i)).strftime("%Y-%m-%d %H:%M:%S"), text) for i in range(n)]


def notes(tmp_path, lines):
    p = tmp_path / "log.txt"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return A.replay(str(p))


def home(tmp_path, lines, first=True):
    """A fake C:\\EdgeLog whose first pass has already happened on an empty log."""
    (tmp_path / "nt_recover.log").write_text("", encoding="utf-8")
    if first:
        A.pass_once(home=str(tmp_path), send=lambda n, h: pytest.fail("first pass must not send"))
    add(tmp_path, lines)
    return str(tmp_path)


def add(tmp_path, lines):
    with open(tmp_path / "nt_recover.log", "a", encoding="utf-8") as f:
        f.write("".join(x + "\n" for x in lines))


def at(day, hm):
    return dt.datetime.strptime(day + " " + hm, "%Y-%m-%d %H:%M")


def state(tmp_path):
    return json.load(open(tmp_path / "nt_incomplete_alert.json", encoding="utf-8"))


def test_the_real_outage_rings_once_over_nights_and_the_holiday(tmp_path):
    lines = (every3("2026-12-22", 7, 50, 1, GOOD) + every3("2026-12-22", 7, 53, 127)
             + every3("2026-12-22", 14, 17, 40, NIGHT) + every3("2026-12-23", 7, 31, 135)
             + every3("2026-12-23", 14, 17, 40, NIGHT) + every3("2026-12-24", 8, 10, 60)
             + every3("2026-12-28", 7, 31, 60))
    ev, st = notes(tmp_path, lines)
    assert [t.strftime("%m-%d %H:%M") for t, _ in ev] == ["12-22 08:08"]
    assert st["start"].startswith("2026-12-22T07:53")


def test_a_new_outage_after_they_ran_again_rings_again(tmp_path):
    ev, _ = notes(tmp_path, every3("2026-12-22", 7, 53, 8) + every3("2026-12-22", 8, 20, 1, GOOD)
                  + every3("2026-12-22", 10, 0, 8))
    assert len(ev) == 2


def test_quiet_on_a_short_blip(tmp_path):
    assert notes(tmp_path, every3("2026-12-22", 7, 53, 5) + every3("2026-12-22", 8, 8, 1, GOOD))[0] == []


@pytest.mark.parametrize("day,h,m", [("2026-12-22", 5, 0), ("2026-12-25", 8, 0), ("2026-12-24", 11, 1), ("2026-12-26", 8, 0)])
def test_quiet_while_the_market_is_closed(tmp_path, day, h, m):
    assert notes(tmp_path, every3(day, h, m, 20))[0] == []


def test_new_york_clock_in_summer(tmp_path):
    assert len(notes(tmp_path, every3("2027-06-15", 6, 15, 10))[0]) == 1      # 09:30 New York = 06:30 here


@pytest.mark.parametrize("planned", [NIGHT, "breaker is TRIPPED and the loss still stands (-900)"])
def test_a_planned_stop_is_silent_and_restarts_the_count(tmp_path, planned):
    ev, st = notes(tmp_path, every3("2026-12-22", 8, 0, 4) + every3("2026-12-22", 8, 12, 5, planned)
                   + every3("2026-12-22", 8, 27, 4))
    assert ev == [] and st["start"].endswith("08:27:00")


def test_silence_starts_a_fresh_count(tmp_path):
    ev, st = notes(tmp_path, every3("2026-12-17", 16, 23, 3) + every3("2026-12-18", 7, 38, 4))
    assert ev == [] and st["start"].startswith("2026-12-18T07:38")


def test_ninjatrader_closed_while_the_pc_is_on_rings(tmp_path):
    ev, _ = notes(tmp_path, every3("2026-12-22", 9, 0, 7, "bridge unreachable - NinjaTrader is down or sitting at login"))
    assert len(ev) == 1 and "closed or not answering" in ev[0][1]["message"]


def test_the_note_says_not_found_and_to_ask_before_opening_the_tab(tmp_path):
    lines = [x for pair in zip(every3("2026-12-22", 7, 53, 7, GONE), every3("2026-12-22", 7, 53, 7)) for x in pair]
    n = notes(tmp_path, lines)[0][0][1]
    assert "NOISE and ENGU-Q cannot be found in NinjaTrader since Tue 07:53" in n["message"]
    assert "Do: tell MANAGER before you open the Strategies tab in NinjaTrader" in n["message"] and n["priority"] == "high"


def test_the_note_says_when_a_position_is_open(tmp_path):
    held = "HELD BACK for a person: EdgeLogENGUQ1m - the account holds NQ"
    lines = [x for pair in zip(every3("2026-12-22", 7, 53, 7, held),
                               every3("2026-12-22", 7, 53, 7, "bridge up but not Realtime: EdgeLogENGUQ1m")) for x in pair]
    n = notes(tmp_path, lines)[0][0][1]
    assert "ENGU-Q stopped Tue 07:53 and waits for you: a paper position is open" in n["message"]


def test_every_text_keeps_the_phone_format():
    base = {"start": "2026-12-22T07:53:00", "last": "2026-12-22T08:10:00"}
    for names in ("EdgeLogNOISE", "EdgeLogNOISE, EdgeLogENGUQ1m", "EdgeLogNOISE, EdgeLogENGUQ1m, EdgeLogORB230", ""):
        for extra in ({}, {"nt": True}, {"gone_at": base["last"]}, {"held_at": base["last"]}):
            assert ntfy_push.lint(A.note(dict(base, names=names, **extra))) == []
    assert ntfy_push.lint(A.note({}, test=True)) == []


def test_first_pass_counts_a_running_outage_as_told(tmp_path):
    lines = every3("2026-12-22", 7, 53, 20) + every3("2026-12-22", 14, 17, 5, NIGHT) + every3("2026-12-23", 8, 0, 20)
    (tmp_path / "nt_recover.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    boom = lambda n, h: pytest.fail("must not send")
    assert A.pass_once(home=str(tmp_path), now=at("2026-12-23", "08:58"), send=boom) == "down since 2026-12-22T07:53:00, told"
    add(tmp_path, every3("2026-12-28", 7, 31, 20))
    assert "told" in A.pass_once(home=str(tmp_path), now=at("2026-12-28", "08:29"), send=boom)
    add(tmp_path, every3("2026-12-28", 8, 31, 1, GOOD) + every3("2026-12-28", 9, 0, 7))
    got = []
    assert A.pass_once(home=str(tmp_path), now=at("2026-12-28", "09:19"), send=lambda n, h: got.append(n) or True) == "sent"
    assert len(got) == 1


def test_one_note_over_many_passes_and_a_refused_note_is_tried_again(tmp_path):
    lines = every3("2026-12-22", 7, 53, 40)
    h, sent, ok = home(tmp_path, []), [], [False, True]
    for i in range(0, 40, 2):
        add(tmp_path, lines[i:i + 2])
        A.pass_once(home=h, now=A.parse_line(lines[i + 1])[0], send=lambda n, x: sent.append(n) or ok[min(len(sent), 2) - 1])
    assert len(sent) == 2 and state(tmp_path)["pushed"] is True


def test_nothing_is_sent_when_the_state_cannot_be_saved(tmp_path, monkeypatch):
    h = home(tmp_path, every3("2026-12-22", 7, 53, 10))
    monkeypatch.setattr(A, "_save", lambda p, st: False)
    assert A.pass_once(home=h, now=at("2026-12-22", "08:21"), send=lambda n, x: pytest.fail("sent")) == "not saved"


def test_the_real_sender_loads_the_phone_channel_first(tmp_path, monkeypatch):
    # the heartbeat task has no NTFY_TOPIC in its environment; without this the alert would never ring
    from tools import nt_readiness
    env = tmp_path / "ntfy.env"
    env.write_text("NTFY_TOPIC=unit-test\n", encoding="utf-8")
    monkeypatch.setenv("NTFY_TOPIC", "")
    monkeypatch.delenv("NTFY_TOPIC")
    monkeypatch.setattr(nt_readiness, "NTFY_ENV_PATH", str(env))
    seen = []
    monkeypatch.setattr(ntfy_push, "push_result",
                        lambda m, title=None, priority=None: seen.append(A.os.environ.get("NTFY_TOPIC")) or (True, "HTTP 200"))
    assert A._send(A.note({}, test=True), str(tmp_path)) is True and seen == ["unit-test"]
    monkeypatch.setattr(ntfy_push, "push_result", lambda *a, **k: (None, "NTFY_TOPIC unset"))
    assert A._send(A.note({}, test=True), str(tmp_path)) is False


def test_an_old_down_line_does_not_ring_late(tmp_path):
    h = home(tmp_path, every3("2026-12-22", 7, 53, 10))
    assert "not told" in A.pass_once(home=h, now=at("2026-12-22", "11:00"), send=lambda n, x: pytest.fail("sent"))


def test_dry_run_saves_and_sends_nothing(tmp_path):
    h = home(tmp_path, every3("2026-12-22", 7, 53, 10))
    before = state(tmp_path)
    assert "would send" in A.pass_once(home=h, now=at("2026-12-22", "08:21"), dry_run=True, send=lambda n, x: pytest.fail("sent"))
    assert state(tmp_path) == before


def test_a_half_written_line_waits_and_a_missing_log_is_no_crash(tmp_path):
    h = home(tmp_path, every3("2026-12-22", 7, 53, 5))
    with open(tmp_path / "nt_recover.log", "a", encoding="utf-8") as f:
        f.write("2026-12-22 08:08:00  INCOMPLETE: still not Real")
    A.pass_once(home=h, now=at("2026-12-22", "08:08"), send=lambda n, x: pytest.fail("sent"))
    with open(tmp_path / "nt_recover.log", "a", encoding="utf-8") as f:
        f.write("time -> EdgeLogNOISE\n")
    assert A.pass_once(home=h, now=at("2026-12-22", "08:08"), send=lambda n, x: True) == "sent"
    assert A.pass_once(home=str(tmp_path / "nowhere")).startswith("error")


@pytest.mark.parametrize("runs", ["RECOVERED: EdgeLogNOISE, EdgeLogENGUQ1m are Realtime",
                                  "OUT OF SYNC - running, but not trading what you think:"])
def test_strategies_that_run_again_end_the_outage_even_without_a_healthy_line(tmp_path, runs):
    # S5, 12-24: 2026-09-30 ran 78 passes out of sync with no healthy line; a new stop after that must ring
    lines = every3("2026-12-21", 7, 53, 8) + every3("2026-12-21", 8, 20, 5, runs) + every3("2026-12-21", 9, 0, 8)
    ev, _ = notes(tmp_path, lines)
    assert [t.strftime("%H:%M") for t, _ in ev] == ["08:08", "09:15"]


@pytest.mark.parametrize("listed,says", [("'EdgeLogNOISE'", "NOISE is not trading on paper"),
                                         ("'EdgeLogNOISE', 'EdgeLogENGUQ1m'", "NOISE and ENGU-Q are not trading on paper")])
def test_a_closed_ninjatrader_names_only_expected_strategies(tmp_path, monkeypatch, listed, says):
    ps1 = tmp_path / "w.ps1"
    ps1.write_text("$expected = @(%s)   # comment 'x'\n" % listed)
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", str(ps1))
    n = A.note({"start": "2026-12-22T07:53:00", "last": "2026-12-22T08:08:00", "nt": True})
    assert says in n["message"] and "both" not in n["message"]


def test_a_wrong_time_zone_is_named_and_nobody_is_sent_to_open_ninjatrader():
    """21 December: opened by hand on Pacific time, NinjaTrader would have kept the wrong zone."""
    t0 = dt.datetime(2026, 12, 21, 7, 40)
    for why, act, words, never in (
            ("the PC is on 'Pacific Standard Time', not on 'US Mountain Standard Time'", "not starting NinjaTrader", "set the PC to Arizona time", "open NinjaTrader and"),
            ("NinjaTrader was started in the zone 'Pacific Standard Time' and keeps it", "not switching any strategy on", "close NinjaTrader once", "open NinjaTrader")):
        st, due = {}, False
        for i in range(0, 24, 3):
            t = t0 + dt.timedelta(minutes=i)
            due = A.step(st, t, "bridge unreachable" if "starting" in act else "bridge up but not Realtime: EdgeLogNOISE") or due
            A.step(st, t, "TIME ZONE: %s - %s" % (why, act))
        n = json.dumps(A.note(st))
        assert due and words in n and "wrong time zone" in n and never not in n
    st = {}                                                                  # "noted only" (the check is off) changes no words
    A.step(st, t0, "bridge unreachable")
    A.step(st, t0, "TIME ZONE (noted only, the check is off): the PC is on 'Pacific Standard Time' - would have held back: not starting NinjaTrader")
    assert "wrong time zone" not in json.dumps(A.note(st))


def test_the_newest_reason_wins_over_the_zone():
    zone = "TIME ZONE: the PC is on 'Pacific Standard Time', not on 'US Mountain Standard Time' - not switching any strategy on"
    t0 = dt.datetime(2026, 12, 21, 8, 0)

    def words(*lines):
        st = {}
        A._forget(st)
        A.step(st, t0 - dt.timedelta(minutes=20), "bridge up but not Realtime: EdgeLogNOISE")
        for i, ln in enumerate(lines):
            A.step(st, t0 + dt.timedelta(minutes=3 * i), ln)
        return str(A.note(st))
    down = "bridge up but not Realtime: EdgeLogNOISE"
    assert "set the PC to Arizona time" in words(down, zone)
    held = "STOP: the account is holding a position"
    w = words(down, zone, held, down)
    assert "Arizona" not in w and "a paper position is open" in w and "close NinjaTrader" not in w
    assert "Arizona" not in words(down, zone, "INCOMPLETE: still not Realtime -> EdgeLogNOISE")
    w = words(down, held, zone, down)
    assert "Arizona" in w and "a paper position is open" in w
    w = words(down, "TIME ZONE: the time zone check failed (x) - not switching any strategy on")
    assert "may have been started" in w and "close NinjaTrader once" in w
    wrong = "TIME ZONE: NinjaTrader was started in the zone 'Pacific Standard Time' and keeps it - not switching any strategy on"
    w = words(down, wrong)
    assert "was started while" in w and "may" not in w and "close NinjaTrader once" in w
    assert "close NinjaTrader once" not in words(down, wrong, "bridge unreachable - NinjaTrader is down")
    assert "Arizona" not in words(down, zone, "no reachable strategy named EdgeLogNOISE", down)
    assert "no stop until then" in words(down, held, wrong, down)
