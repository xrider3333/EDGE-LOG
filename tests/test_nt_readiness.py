"""Tests for tools/nt_readiness.py - the premarket NinjaTrader readiness check.

Every test builds a small fake world in tmp_path (bridge answers, ENGU-Q state file, two 10s CSVs,
state/result files) and points the module at it with monkeypatch. Nothing here touches the real
bridge, the real gate, C:\\EdgeLog, or ntfy.

2026-10-07 ("make the notifications simpler to understand"): the push is the plain format of
api/ntfy_push.py, order-flow coverage failures are NEVER pushed from here (api/delta_alarm.py owns them),
and the repeat rule is once-a-day / new-or-worse-at-once / one low "back to normal" after a high push.
"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import pytest

from api import ntfy_push as N

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import nt_readiness as R                                    # noqa: E402

ET = ZoneInfo("America/New_York")


def et_ts(y, m, d, hh, mm):
    return int(dt.datetime(y, m, d, hh, mm, tzinfo=ET).timestamp())


WED_0915 = et_ts(2026, 10, 7, 9, 15)        # a normal trading Wednesday, inside the window
SAT_0915 = et_ts(2026, 10, 10, 9, 15)

@pytest.fixture(autouse=True)
def _the_december_contract_is_the_front_month(monkeypatch):
    monkeypatch.setattr(R, "_et_today", lambda: dt.date(2026, 11, 2))


GOOD_STRATS = [
    {"account": "DEMO7240108", "name": "EdgeLogNOISE", "state": "Realtime", "instrument": "MNQ 12-26", "position": "Flat 0"},
    {"account": "DEMO7240108", "name": "EdgeLogENGUQ1m", "state": "Realtime", "instrument": "NQ 12-26", "position": "Flat 0"},
]
ACCOUNTS = {"accounts": [{"name": "DEMO7240108", "cash": 49000, "connection": "Connected", "connected": True},
                         {"name": "1810769", "cash": 1600, "connection": "Connected", "connected": True}]}


def write_capture(path, now_ts, overnight_pct=100, recent_pct=100, last_age=0):
    """10s rows from the 18:00 ET overnight start to now - last_age. Rows older than 30 minutes use
    overnight_pct classified, the last 30 minutes use recent_pct."""
    start = R.overnight_start_ts(R.to_et(now_ts))
    end = now_ts - last_age
    lines = ["time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt"]
    for i, t in enumerate(range(start + 10, end + 1, 10)):
        pct = recent_pct if t > now_ts - 1800 else overnight_pct
        cls = (i % 100) < pct
        lines.append("%d,100,101,99,100,5,1,%d,%d,5,%d" % (t, 3 if cls else 0, 2 if cls else 0, 1 if cls else 3))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = {
        "now": WED_0915,
        "bridge": {"/health": {"ok": True}, "/accounts": ACCOUNTS,
                   "/strategies": {"strategies": list(GOOD_STRATS)},
                   "/positions": {"positions": []}, "/orders": {"orders": []}},
        "gate": {"ok": True},
        "pushes": [],
        "state": {"inPos": False, "qty": 1, "instrument": "NQ 12-26"},
    }

    def fake_get(url, timeout=4):
        if url == R.GATE_URL:
            return w["gate"]
        for path, body in w["bridge"].items():
            if url.endswith(path):
                return body
        return None

    def fake_push(message, title=None, priority=None, timeout=8, log=None):
        w["pushes"].append({"message": message, "title": title, "priority": priority})
        return True

    monkeypatch.setattr(R, "_http_get_json", fake_get)
    monkeypatch.setattr(R, "_roster", lambda: (["EdgeLogNOISE", "EdgeLogENGUQ1m"], "test"))
    monkeypatch.setattr(R, "RESULT_PATH", str(tmp_path / "nt_readiness.json"))
    monkeypatch.setattr(R, "STATE_PATH", str(tmp_path / "nt_readiness_state.json"))
    monkeypatch.setattr(R, "ENGUQ_STATE_PATH", str(tmp_path / "enguq_state.json"))
    monkeypatch.setattr(R, "NTFY_ENV_PATH", str(tmp_path / "no_ntfy.env"))
    # hermetic: never read the live Task Scheduler state or the live recover log (11-19 a stranded
    # Sim101 short made the live log say HELD BACK and turned every run red)
    monkeypatch.setattr(R, "_task_state", lambda name: "Ready")
    monkeypatch.setattr(R, "RECOVER_LOG", str(tmp_path / "nt_recover.log"))
    monkeypatch.setattr(R, "CAPTURE_PATHS", {"NQ": str(tmp_path / "NQ_10s.csv"), "ES": str(tmp_path / "ES_10s.csv")})
    from api import ntfy_push
    monkeypatch.setattr(ntfy_push, "push", fake_push)
    w["tmp"] = tmp_path

    def write_all(**kw):
        for inst in ("NQ", "ES"):
            write_capture(tmp_path / ("%s_10s.csv" % inst), w["now"], **kw)
        (tmp_path / "enguq_state.json").write_text(json.dumps(w["state"]), encoding="utf-8")
    w["write_all"] = write_all
    write_all()

    def run(*argv, now=None):
        (tmp_path / "enguq_state.json").write_text(json.dumps(w["state"]), encoding="utf-8")
        return R.main(list(argv), now_ts=now or w["now"])
    w["run"] = run
    w["result"] = lambda: json.loads((tmp_path / "nt_readiness.json").read_text(encoding="utf-8"))
    return w


def status(w, item_id):
    return next(i for i in w["result"]()["items"] if i["id"] == item_id)["status"]


def held_nq(w, qty=1, stops=1, state_in_pos=True, strat_pos="Long 1"):
    """ENGU-Q holds NQ 12-26 long, with `stops` working sell stops and a matching state file."""
    w["bridge"]["/positions"] = {"positions": [{"account": "DEMO7240108", "instrument": "NQ 12-26", "side": "Long",
                                                "qty": qty, "avg_price": 31000}]}
    strats = [dict(s) for s in GOOD_STRATS]
    strats[1]["position"] = strat_pos
    w["bridge"]["/strategies"] = {"strategies": strats}
    w["bridge"]["/orders"] = {"orders": [{"account": "DEMO7240108", "order_id": "s%d" % i, "instrument": "NQ 12-26",
                                          "action": "Sell", "type": "StopMarket", "state": "Working", "qty": qty,
                                          "stop": 30900} for i in range(stops)]}
    w["state"] = {"inPos": state_in_pos, "qty": qty, "instrument": "NQ 12-26", "sl": 30900, "ep": 31000}


# ------------------------------------------------------------------------------------------

def test_all_pass(world):
    assert world["run"]() == 0
    res = world["result"]()
    assert res["ok"] and res["failed"] == []
    assert world["pushes"] == []
    ids = {i["id"] for i in res["items"]}
    assert {"bridge", "roster", "positions", "capture_fresh_NQ", "capture_overnight_ES", "gate"} <= ids


def test_strategy_missing_pushes_once(world):
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    assert world["run"]() == 1
    assert status(world, "roster") == "fail"
    assert len(world["pushes"]) == 1
    msg = world["pushes"][0]["message"]
    assert world["pushes"][0]["title"] == "NinjaTrader: CHECK NOW"
    assert msg.split("\n") == ["Trading: AFFECTED - a strategy is not running.",
                               "ENGU-Q is missing from NinjaTrader.",
                               "Do: tell MANAGER before you open the Strategies tab in NinjaTrader."]
    assert world["pushes"][0]["priority"] == "high"


def test_strategy_not_realtime_fails(world):
    strats = [dict(s) for s in GOOD_STRATS]
    strats[0]["state"] = "Terminated"
    world["bridge"]["/strategies"] = {"strategies": strats}
    assert world["run"]() == 1
    assert "NOISE is not running live" in world["pushes"][0]["message"]


def test_unmanaged_position_fails(world):
    world["bridge"]["/positions"] = {"positions": [{"account": "DEMO7240108", "instrument": "MNQ 12-26",
                                                    "side": "Long", "qty": 3, "avg_price": 31000}]}
    assert world["run"]() == 1
    assert status(world, "positions") == "fail"
    assert "no strategy owns" in world["pushes"][0]["message"]


def test_managed_position_passes(world):
    held_nq(world)
    assert world["run"]() == 0
    assert status(world, "positions") == "pass"


def test_two_stops_fails(world):
    held_nq(world, stops=2)
    assert world["run"]() == 1
    assert "2 stop orders instead of one" in world["pushes"][0]["message"]
    assert world["pushes"][0]["priority"] == "high" and "paper position may be unprotected" in world["pushes"][0]["message"]


def test_no_stop_fails(world):
    held_nq(world, stops=0)
    assert world["run"]() == 1
    assert "0 stop orders" in world["pushes"][0]["message"]


def test_state_file_not_in_position_fails(world):
    held_nq(world, state_in_pos=False)
    assert world["run"]() == 1
    assert "saved trade does not match" in world["pushes"][0]["message"]


def test_strategy_position_mismatch_fails(world):
    held_nq(world, strat_pos="Flat 0")
    assert world["run"]() == 1
    assert status(world, "positions") == "fail"


def test_state_says_held_but_account_flat_fails(world):
    world["state"] = {"inPos": True, "qty": 1, "instrument": "NQ 12-26"}
    assert world["run"]() == 1
    assert "does not have" in world["pushes"][0]["message"]


def test_stale_capture_fails_and_skips_coverage(world):
    world["write_all"](last_age=600)
    assert world["run"]() == 1
    assert status(world, "capture_fresh_NQ") == "fail"
    assert status(world, "capture_30m_NQ") == "skip"
    assert "stopped" in world["pushes"][0]["message"]


def test_low_overnight_coverage_reports_percent(world):
    world["write_all"](overnight_pct=50)
    assert world["run"]() == 1
    items = {i["id"]: i for i in world["result"]()["items"]}
    assert items["capture_overnight_NQ"]["status"] == "fail"
    assert "50.0%" in items["capture_overnight_NQ"]["detail"] or "5" in items["capture_overnight_NQ"]["detail"]
    assert items["capture_30m_NQ"]["status"] == "pass"           # the last 30 minutes are fine
    assert world["pushes"] == []                                  # order flow is delta_alarm's to push, not this check's


def test_low_recent_coverage_fails(world):
    world["write_all"](recent_pct=40)
    assert world["run"]() == 1
    assert status(world, "capture_30m_ES") == "fail"


def test_gate_down_is_warning_but_still_pushes(world):
    world["gate"] = None
    assert world["run"]() == 1
    item = next(i for i in world["result"]()["items"] if i["id"] == "gate")
    assert item["status"] == "fail" and item["level"] == "warn"
    assert len(world["pushes"]) == 1
    assert world["pushes"][0]["priority"] == "low"                # data only: trading is not affected -> no buzz
    assert world["pushes"][0]["title"] == "NinjaTrader: heads up"


def test_gate_unhealthy_fails(world):
    world["gate"] = {"ok": False}
    assert world["run"]() == 1
    assert status(world, "gate") == "fail"


def test_bridge_down_skips_dependents(world):
    world["bridge"] = {}
    assert world["run"]() == 1
    assert status(world, "bridge") == "fail"
    assert status(world, "roster") == "skip" and status(world, "positions") == "skip"
    assert len(world["pushes"]) == 1


def _later(w, minutes, *argv):
    """Advance the clock and rewrite the captures so they are fresh again at the new time."""
    w["now"] += minutes * 60
    w["write_all"]()
    return w["run"](*argv, now=w["now"])


def test_same_problem_pushes_once_then_once_a_day_and_new_problem_at_once(world):
    world["now"] = et_ts(2026, 10, 7, 9, 12)                      # leave room for the minutes below inside the window
    world["write_all"]()
    world["gate"] = None
    world["run"]()
    _later(world, 5)
    assert len(world["pushes"]) == 1                              # same set, 5 minutes on
    _later(world, 16)
    assert len(world["pushes"]) == 1                              # 21 minutes on: still the same problem, still quiet
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    _later(world, 1)
    assert len(world["pushes"]) == 2                              # a NEW problem pushes at once
    assert "ENGU-Q is missing" in world["pushes"][1]["message"]
    _later(world, 1)
    assert len(world["pushes"]) == 2                              # ... and the grown set is quiet again
    # the next morning (Thursday 09:15, same set): one reminder, not before
    world["now"] = et_ts(2026, 10, 8, 9, 15)
    world["write_all"]()
    world["run"](now=world["now"])
    assert len(world["pushes"]) == 3


def test_worse_problem_pushes_at_once(world):
    world["gate"] = None                                          # low: data only
    world["run"]()
    assert [p["priority"] for p in world["pushes"]] == ["low"]
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}    # a strategy goes missing: high
    _later(world, 1)
    assert [p["priority"] for p in world["pushes"]] == ["low", "high"]


def test_back_to_normal_only_after_a_high_priority_push(world):
    # a high push, then a clean pass -> ONE low "back to normal"
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    world["run"]()
    assert world["pushes"][0]["priority"] == "high"
    world["bridge"]["/strategies"] = {"strategies": list(GOOD_STRATS)}
    _later(world, 1)
    assert len(world["pushes"]) == 2
    back = world["pushes"][1]
    assert back["title"] == "NinjaTrader: OK" and back["priority"] == "low"
    assert back["message"].split("\n")[0] == "Trading: not affected."
    assert "ENGU-Q is missing from NinjaTrader" in back["message"]
    _later(world, 1)
    assert len(world["pushes"]) == 2                              # and only one
    # a low-only episode (gate down) that clears says nothing
    world["gate"] = None
    _later(world, 1)
    world["gate"] = {"ok": True}
    _later(world, 1)
    assert len(world["pushes"]) == 3                              # the gate heads-up, no "back" for it


def test_early_run_never_sends_back_to_normal(world):
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    world["run"]()                                                # high push at 09:15
    world["bridge"] = {}                                          # NinjaTrader restarting: start-up class, held back
    world["now"] = et_ts(2026, 10, 7, 9, 18)
    world["write_all"]()
    world["run"]("--early", now=world["now"])
    assert len(world["pushes"]) == 1


def test_order_flow_only_failure_sends_no_push_at_all(world):
    world["write_all"](overnight_pct=46, recent_pct=46)           # the 10-07 morning: buy/sell split missing everywhere
    assert world["run"]() == 1                                    # still a failed check, still exit 1 ...
    res = world["result"]()
    assert not res["ok"] and {"capture_overnight_NQ", "capture_overnight_ES", "capture_30m_NQ", "capture_30m_ES"} <= set(res["failed"])
    assert world["pushes"] == []                                  # ... but nothing goes to the phone
    assert not (world["tmp"] / "nt_readiness_state.json").exists()


def test_order_flow_failure_is_left_out_of_a_push_about_something_else(world):
    world["write_all"](overnight_pct=46)
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    assert world["run"]() == 1
    assert len(world["pushes"]) == 1
    text = world["pushes"][0]["title"] + world["pushes"][0]["message"]
    assert "buy/sell" not in text and "order-flow" not in text.lower() and "overnight" not in text


def test_is_orderflow_only_matches_the_coverage_failures():
    it = R.item
    assert R.is_orderflow(it("capture_30m_NQ", "x", "fail", "40% of 120 traded bars have buy/sell (needs 80%)"))
    assert R.is_orderflow(it("capture_overnight_ES", "x", "fail", "46.0% of 900 traded bars since Tue 18:00 ET have buy/sell (needs 80%)"))
    assert not R.is_orderflow(it("capture_30m_NQ", "x", "fail", "only 3 bars with volume in the last 30 min"))     # a dead feed
    assert not R.is_orderflow(it("capture_overnight_NQ", "x", "fail", "no traded bars since Tue 18:00 ET"))
    assert not R.is_orderflow(it("capture_fresh_NQ", "x", "fail", "last bar is 9 min old"))
    assert not R.is_orderflow(it("roster", "x", "fail", "buy/sell"))


def test_every_push_is_the_plain_format(world):
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    world["run"]()                                                # strategy missing
    world["bridge"] = {}
    _later(world, 1)                                              # NinjaTrader not responding
    world["bridge"] = {"/health": {"ok": True}, "/accounts": ACCOUNTS, "/strategies": {"strategies": list(GOOD_STRATS)},
                       "/positions": {"positions": [{"account": "DEMO7240108", "instrument": "NQ 12-26", "side": "Long", "qty": 1}]},
                       "/orders": {"orders": []}}
    world["state"] = {"inPos": True, "qty": 1, "instrument": "NQ 12-26"}
    _later(world, 1)                                              # a paper position with no stop
    world["bridge"]["/positions"] = {"positions": []}
    world["state"] = {"inPos": False, "qty": 1, "instrument": "NQ 12-26"}
    world["gate"] = None
    _later(world, 1)                                              # only the gate down (and the earlier set clearing)
    assert len(world["pushes"]) >= 4
    for c in world["pushes"]:
        assert not N.lint(c), (c, N.lint(c))
        assert len(c["title"]) < 40 and len(c["message"].split("\n")) == 3


def test_dry_run_prints_the_note_it_would_send(world, capsys):
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}
    assert world["run"]("--dry-run") == 1
    out = capsys.readouterr().out
    assert "title: NinjaTrader: CHECK NOW" in out and "priority: high" in out and "Trading: AFFECTED - a strategy is not running." in out
    assert world["pushes"] == []


def test_clean_pass_rearms_alert(world):
    world["gate"] = None
    world["run"]()
    world["gate"] = {"ok": True}
    _later(world, 1)
    world["gate"] = None
    _later(world, 1)
    assert len(world["pushes"]) == 2


def test_weekend_skip(world, capsys):
    assert world["run"](now=SAT_0915) == 0
    assert "SKIPPED" in capsys.readouterr().out
    assert world["pushes"] == []
    assert not (world["tmp"] / "nt_readiness.json").exists()


def test_outside_window_skips_and_force_overrides(world, capsys):
    late = et_ts(2026, 10, 7, 13, 0)
    assert world["run"](now=late) == 0
    assert "SKIPPED" in capsys.readouterr().out
    assert world["run"]("--force", "--dry-run", now=late) in (0, 1)
    assert "NinjaTrader bridge" in capsys.readouterr().out


def test_holiday_skips(world, capsys):
    # Thanksgiving 2026-11-26 is a market holiday
    assert world["run"](now=et_ts(2026, 11, 26, 9, 15)) == 0
    assert "SKIPPED" in capsys.readouterr().out


def test_dry_run_writes_and_pushes_nothing(world):
    world["gate"] = None
    assert world["run"]("--dry-run") == 1
    assert world["pushes"] == []
    assert not (world["tmp"] / "nt_readiness.json").exists()
    assert not (world["tmp"] / "nt_readiness_state.json").exists()


def test_early_run_holds_back_startup_failures_but_pushes_safety(world):
    world["bridge"]["/strategies"] = {"strategies": [GOOD_STRATS[0]]}          # roster: start-up class
    assert world["run"]("--early") == 1
    assert world["pushes"] == []
    world["bridge"]["/positions"] = {"positions": [{"account": "DEMO7240108", "instrument": "MNQ 12-26",
                                                    "side": "Long", "qty": 3, "avg_price": 1}]}
    world["bridge"]["/strategies"] = {"strategies": list(GOOD_STRATS)}          # roster healthy again
    world["run"]("--early")
    assert len(world["pushes"]) == 1 and "no strategy owns" in world["pushes"][0]["message"]


def test_live_account_exposure_is_a_safety_failure(world):
    world["bridge"]["/strategies"] = {"strategies": GOOD_STRATS + [
        {"account": "1810769", "name": "EdgeLogNOISE", "state": "Realtime", "instrument": "MNQ 12-26", "position": "Flat 0"}]}
    assert world["run"]("--early") == 1
    assert len(world["pushes"]) == 1 and "your real account" in world["pushes"][0]["message"]
    assert world["pushes"][0]["priority"] == "high" and "LIVE" not in world["pushes"][0]["message"]


def test_json_output_is_valid(world, capsys):
    assert world["run"]("--json") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["items"]


def test_ntfy_env_loaded_without_override_or_echo(world, monkeypatch, capsys):
    env = world["tmp"] / "ntfy.env"
    env.write_text("# c\nNTFY_TOPIC=secret-topic-xyz\n", encoding="utf-8")
    monkeypatch.setattr(R, "NTFY_ENV_PATH", str(env))
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    R._load_ntfy_env()
    assert os.environ["NTFY_TOPIC"] == "secret-topic-xyz"
    monkeypatch.delenv("NTFY_TOPIC", raising=False)               # restore a clean env for later tests
    assert "secret-topic-xyz" not in capsys.readouterr().out


def test_cme_open_calendar():
    assert not R.cme_open(R.to_et(et_ts(2026, 10, 10, 12, 0)))    # Saturday
    assert not R.cme_open(R.to_et(et_ts(2026, 10, 9, 17, 30)))    # Friday after 17:00
    assert not R.cme_open(R.to_et(et_ts(2026, 10, 11, 17, 59)))   # Sunday before 18:00
    assert R.cme_open(R.to_et(et_ts(2026, 10, 11, 18, 0)))
    assert not R.cme_open(R.to_et(et_ts(2026, 10, 7, 17, 30)))    # daily break
    assert R.cme_open(R.to_et(et_ts(2026, 10, 7, 9, 15)))


def test_overnight_start_is_prior_evening():
    assert R.overnight_start_ts(R.to_et(WED_0915)) == et_ts(2026, 10, 6, 18, 0)
    mon = et_ts(2026, 10, 12, 9, 15)                                # Monday: Sunday 18:00
    assert R.overnight_start_ts(R.to_et(mon)) == et_ts(2026, 10, 11, 18, 0)


def test_runs_before_0910_hold_back_startup_failures(world):
    world["now"] = et_ts(2026, 10, 7, 8, 30)
    world["write_all"]()
    world["bridge"] = {}                                           # NinjaTrader still starting
    assert world["run"]() == 1
    assert world["pushes"] == []
    _later(world, 50)                                              # 09:20 ET: now it is a real problem
    assert len(world["pushes"]) == 1


# -- NIGHT MODE (2026-10-07, api/nt_night_mode.py) -------------------------------------------------------
def _night_window(since_ts, until_ts):
    from api import nt_night_mode as nm
    nm.write_state(nm.enter({}, since_ts, until_ts, "end of day", "eod", how="clean", flat=True))


def test_inside_a_night_window_ninjatrader_items_skip_and_nothing_pushes(world):
    _night_window(et_ts(2026, 10, 6, 16, 20), et_ts(2026, 10, 7, 11, 0))   # the owner kept it off this morning
    world["bridge"] = {}                                                    # NinjaTrader closed
    assert world["run"]() == 0
    res = world["result"]()
    assert res["night_mode"] is True and res["failed"] == []
    for iid in ("bridge", "roster", "positions", "capture_fresh_NQ", "capture_30m_ES", "capture_overnight_NQ"):
        it = next(i for i in res["items"] if i["id"] == iid)
        assert it["status"] == "skip" and "night mode until" in it["detail"]
    assert status(world, "gate") == "pass"                                 # the gate is still checked
    assert world["pushes"] == []


def test_a_failed_morning_start_after_the_window_still_pushes(world):
    _night_window(et_ts(2026, 10, 6, 16, 20), et_ts(2026, 10, 7, 8, 45))    # ended 05:45 Arizona
    world["bridge"] = {}                                                    # ... and NinjaTrader never came up
    assert world["run"]() == 1
    assert world["result"]()["night_mode"] is False
    assert status(world, "bridge") == "fail"
    assert world["pushes"] and world["pushes"][0]["title"] == "NinjaTrader: CHECK NOW"
    assert world["pushes"][0]["priority"] == "high"


def test_overnight_coverage_is_judged_from_the_window_end(world):
    # every bar before the last 30 minutes carries NO buy/sell (the closed night as a restart writes it)
    world["write_all"](overnight_pct=0, recent_pct=100)
    assert world["run"]() == 1
    assert status(world, "capture_overnight_NQ") == "fail"                  # without night mode: a real gap
    _night_window(et_ts(2026, 10, 6, 16, 20), et_ts(2026, 10, 7, 8, 40))
    assert world["run"]() == 0
    it = next(i for i in world["result"]()["items"] if i["id"] == "capture_overnight_NQ")
    assert it["status"] == "pass" and "since Wed 08:50" in it["detail"]


def test_watchdog_disabled_is_a_red_line():

    it = R.check_watchdog(state="Disabled", log_tail=[])
    assert it["status"] == "fail" and "DISABLED" in it["detail"]


def test_watchdog_held_back_last_pass_fails_and_an_older_one_does_not():

    held = ["2026-11-05 06:20:02  === recover start (WhatIf=False) ===",
            "2026-11-05 06:20:23  HELD BACK for a person: EdgeLogNOISE - the account holds an open position"]
    assert R.check_watchdog(state="Ready", log_tail=held)["status"] == "fail"
    ok = held + ["2026-11-05 06:23:02  === recover start (WhatIf=False) ===", "2026-11-05 06:23:20  healthy: ..."]
    assert R.check_watchdog(state="Ready", log_tail=ok)["status"] == "pass"


# ── 12-24: judged by the strategy that trades the contract, and by the watchdog's own list ─────
def _pos(inst="MNQ 12-26", side="Long", qty=3, stop=True):
    o = [{"account": R.DEMO_ACCOUNT, "instrument": inst, "type": "StopMarket", "qty": qty,
          "action": "Sell" if side == "Long" else "BuyToCover"}] if stop else []
    return {"positions": {"positions": [{"account": R.DEMO_ACCOUNT, "instrument": inst, "side": side, "qty": qty}]},
            "orders": {"orders": o}}


def _rows(noise="Long 3", enguq=None):
    r = [{"account": R.DEMO_ACCOUNT, "name": "EdgeLogNOISE", "state": "Realtime", "instrument": "MNQ 12-26", "position": noise}]
    if enguq:
        r.append({"account": R.DEMO_ACCOUNT, "name": "EdgeLogENGUQ1m", "state": enguq, "instrument": "NQ 12-26", "position": "Flat 0"})
    return {"strategies": {"strategies": r}}


@pytest.mark.parametrize("listed", [["EdgeLogNOISE"], ["EdgeLogNOISE", "EdgeLogENGUQ1m"]])
def test_a_noise_position_is_judged_by_noise(monkeypatch, listed):
    monkeypatch.setattr(R, "_roster", lambda: (listed, "test"))
    flat = {"inPos": False}
    assert R.check_positions(dict(_pos(), **_rows()), flat)["status"] == "pass"
    bad = R.check_positions(dict(_pos(), **_rows("Flat 0")), flat)
    assert bad["status"] == "fail" and "no strategy owns" in str(bad) and "ENGU-Q" not in str(bad)
    other = R.check_positions(dict(_pos(), **_rows("Short 3")), flat)
    assert other["status"] == "fail" and "NOISE's position does not match" in str(other)
    assert R.check_positions(dict(_pos(stop=False), **_rows()), flat)["status"] == "fail"


def test_enguq_off_on_purpose_is_never_called_missing(monkeypatch):
    monkeypatch.setattr(R, "_roster", lambda: (["EdgeLogNOISE"], "test"))
    old = {"inPos": True, "instrument": "NQ 12-26", "qty": 1}
    assert R.check_positions(dict({"positions": {}, "orders": {}}, **_rows("Flat 0")), old)["status"] == "pass"
    assert R.check_roster(_rows("Flat 0"))["status"] == "pass"
    nq = R.check_positions(dict(_pos("NQ 12-26", qty=1), **_rows("Flat 0")), old)
    assert nq["status"] == "fail" and "no strategy manages" in str(nq) and "not running live" not in str(nq)


def test_a_strategy_running_against_the_list_is_named(monkeypatch):
    monkeypatch.setattr(R, "_roster", lambda: (["EdgeLogNOISE"], "test"))
    assert R.check_roster(_rows("Flat 0", enguq="Disabled"))["status"] == "pass"
    r = R.check_roster(_rows("Flat 0", enguq="Realtime"))
    assert r["status"] == "fail" and "ENGU-Q is running although it should be off" in str(r)
    d = R._describe(r)                                   # its own words, not "a strategy is not running, enable it"
    assert d["affects"] == "a strategy runs that should be off" and "cancels its stop" in d["action"]
    assert N.lint(R.build_note([r])) == []
    both = R.check_roster({"strategies": {"strategies": [x for x in _rows("Flat 0", enguq="Realtime")["strategies"]["strategies"]
                                                         if x["name"] != "EdgeLogNOISE"]}})
    assert R._describe(both)["affects"] == "a strategy is not running"      # NOISE missing AND ENGU-Q running: the first counts


def test_a_strategy_left_on_the_old_contract_is_named(monkeypatch):
    monkeypatch.setattr(R, "_roster", lambda: (["EdgeLogNOISE"], "test"))
    for day in (9, 10):                      # 12-10 is the roll date: the roll runs after that day's close
        monkeypatch.setattr(R, "_et_today", lambda day=day: dt.date(2026, 12, day))
        assert R.check_roster(_rows("Flat 0"))["status"] == "pass"
    monkeypatch.setattr(R, "_et_today", lambda: dt.date(2026, 12, 11))
    r = R.check_roster(_rows("Flat 0"))
    assert r["status"] == "fail" and "NOISE still trades the old contract MNQ 12-26" in str(r)
    assert R._describe(r)["affects"] == "a strategy trades the old contract"
    assert N.lint(R.build_note([r])) == []


def test_an_unreadable_list_means_both_strategies(monkeypatch):
    def boom():
        raise ImportError
    monkeypatch.setattr(R, "_roster", boom)
    assert R.check_roster(_rows("Flat 0", enguq="Realtime"))["status"] == "pass"
    assert "ENGU-Q" in str(R.check_roster(_rows("Flat 0", enguq="Disabled")))
