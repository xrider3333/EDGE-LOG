"""Unit tests for tools/nt8_freshness_sweep.py - the NT8 paper pipeline silent-failure sweep (2026-10-05)."""
import datetime as dt
import json
import os

from tools import nt8_freshness_sweep as S

NOW = dt.datetime(2026, 10, 5, 10, 0)


def test_failed_task_and_stale_task_are_failures():
    tasks = [
        {"name": "EdgeLog push NQ master to box", "enabled": True, "last": NOW, "result": 1},
        {"name": "EdgeLog NT recover watchdog", "enabled": True, "last": NOW - dt.timedelta(hours=2), "result": 0},
        {"name": "EdgeLog NT 10s import", "enabled": True, "last": NOW, "result": 267009},
        {"name": "EdgeLog nightly backup", "enabled": False, "last": None, "result": 5},
    ]
    out = {i["id"]: i["status"] for i in S.check_tasks(NOW, tasks)}
    assert out == {"task:EdgeLog push NQ master to box": "fail", "task:EdgeLog NT recover watchdog": "fail"}


def test_a_run_refused_by_sleep_is_not_a_failure_but_staleness_still_is():
    # 2026-11-21: PC resumed 11:20, import + watchdog runs ended 0x800710E0; data complete - no page (owner 11-21)
    tasks = [
        {"name": "EdgeLog NT 10s import", "enabled": True, "last": NOW, "result": 2147946720},
        {"name": "EdgeLog NT recover watchdog", "enabled": True, "last": NOW, "result": -2147020576},
    ]
    assert [i["status"] for i in S.check_tasks(NOW, tasks)] == ["pass"]
    tasks[0]["last"] = NOW - dt.timedelta(hours=3)
    out = {i["id"]: i["status"] for i in S.check_tasks(NOW, tasks)}
    assert out == {"task:EdgeLog NT 10s import": "fail"}


def test_box_push_failed_line_is_a_failure(tmp_path):
    p = tmp_path / "push.log"
    p.write_text("2026-10-02T21:00:01 OK pushed\n2026-10-03T21:00:01 FAIL ssh timeout\n")
    assert S.check_box_push(NOW, str(p))[0]["status"] == "fail"
    p.write_text("2026-10-05T07:23:00 OK pushed\n")
    assert S.check_box_push(NOW, str(p))[0]["status"] == "pass"


def _snap(root, day, ids):
    (root / day).mkdir()
    (root / day / "edgelog_strategy_rows.json").write_text(json.dumps([{"Id": i} for i in ids]))


def test_backup_missing_a_roster_row_names_the_last_complete_snapshot(tmp_path):
    _snap(tmp_path, "2026-10-01", [386606468, 386606474])
    _snap(tmp_path, "2026-10-03", [386606474])
    items = S.check_nt_backup(NOW, str(tmp_path))
    assert [i["id"] for i in items] == ["nt_backup_rows"]
    assert "EdgeLogNOISE" in items[0]["detail"] and "2026-10-01" in items[0]["detail"]


def test_backup_too_old_fails_and_fresh_complete_passes(tmp_path):
    _snap(tmp_path, "2026-09-30", [386606468, 386606474])
    assert S.check_nt_backup(NOW, str(tmp_path))[0]["id"] == "nt_backup_age"
    _snap(tmp_path, "2026-10-05", [386606468, 386606474])
    assert S.check_nt_backup(NOW, str(tmp_path))[0]["status"] == "pass"


def test_daytime_backup_runs_once_after_the_halt_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "EL", str(tmp_path))
    calls = []
    run = lambda: calls.append(1) or "done"
    assert S.maybe_backup(dt.datetime(2026, 10, 5, 14, 0), run) is None
    assert S.maybe_backup(dt.datetime(2026, 10, 5, 14, 5), run) == "done"
    (tmp_path / "_ntbackup" / "2026-10-05").mkdir(parents=True)
    assert S.maybe_backup(dt.datetime(2026, 10, 5, 16, 0), run) is None
    assert calls == [1]


def test_alert_posts_on_change_and_repeats_only_after_six_hours():
    bad = [S._item("box_push", "fail", "x", "y"), S._item("tasks", "pass", "x", "y")]
    alert, st = S.decide_alert(bad, {}, 1000)
    assert alert and st == {"set": ["box_push"], "at": 1000}
    assert S.decide_alert(bad, st, 1000 + 3600)[0] is False
    assert S.decide_alert(bad, st, 1000 + S.REPEAT_SEC)[0] is True
    alert, st2 = S.decide_alert([S._item("tasks", "pass", "x", "y")], st, 2000)
    assert not alert and st2 == {"set": [], "at": 0}


def test_cme_hours():
    E = S.ET
    assert S.cme_open(dt.datetime(2026, 10, 5, 10, 0, tzinfo=E))
    assert not S.cme_open(dt.datetime(2026, 10, 5, 17, 30, tzinfo=E))
    assert not S.cme_open(dt.datetime(2026, 10, 3, 12, 0, tzinfo=E))
    assert S.cme_open(dt.datetime(2026, 10, 4, 18, 30, tzinfo=E))


def test_december_roll_watch_warns_until_checked(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "EL", str(tmp_path))
    assert S.check_roll_watch(dt.datetime(2026, 12, 6, 9, 0)) == []
    assert S.check_roll_watch(dt.datetime(2026, 12, 10, 9, 0))[0]["status"] == "warn"
    (tmp_path / "enguq_dec_roll_checked").write_text("ok")
    assert S.check_roll_watch(dt.datetime(2026, 12, 10, 9, 0)) == []


# ── 2026-10-07: plain phone text, no echoes, once-a-day repeats ("make the notifications simpler") ──────────
import time as _time

from api import ntfy_push as N


def _tasks(result, name="EdgeLog NT readiness", last=None):
    return [{"name": name, "enabled": True, "last": last or NOW, "result": result}]


def test_readiness_exit_code_1_is_ran_and_reported_not_a_failure():
    # tools/nt_readiness.py exits 1 when it FOUND problems (and pushed them itself): not a task failure
    out = S.check_tasks(NOW, _tasks(1))
    assert [i["status"] for i in out] == ["pass"]


def test_readiness_other_codes_and_staleness_are_still_failures():
    assert S.check_tasks(NOW, _tasks(2))[0]["status"] == "fail"                         # a crash
    assert S.check_tasks(NOW, _tasks(-1073741510))[0]["status"] == "fail"               # killed
    stale = S.check_tasks(NOW, _tasks(1, last=NOW - dt.timedelta(hours=90)))            # did not run when due
    assert stale[0]["status"] == "fail" and "more than 80 h ago" in stale[0]["detail"]
    # and the exemption is only for the readiness task
    other = S.check_tasks(NOW, _tasks(1, name="EdgeLog nightly backup"))
    assert other[0]["status"] == "fail"


def _capture_csv(path, now_ts, n=360, classified=0.46, rt_blind=False, last_age=0):
    """n traded 10s bars ending last_age seconds before now; `classified` share carries buy/sell."""
    lines = ["time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt"]
    for k in range(n):
        t = now_ts - last_age - (n - 1 - k) * 10
        ok = (k % 100) < classified * 100
        lines.append("%d,1,1,1,1,5,1,%d,%d,5,%s" % (t, 3 if ok else 0, 2 if ok else 0, 1 if ok else (3 if rt_blind else 1)))
    path.write_text("\n".join(lines) + "\n")


WED_10 = int(dt.datetime(2026, 10, 7, 10, 0, tzinfo=S.ET).timestamp())


def test_orderflow_classifier_matches_the_real_capture_and_repair_items(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "EL", str(tmp_path))
    ohlc = tmp_path / "ohlc"
    ohlc.mkdir()
    _capture_csv(ohlc / "NQ_10s.csv", WED_10, classified=0.46)
    _capture_csv(ohlc / "ES_10s.csv", WED_10, classified=1.0, last_age=20 * 60)             # a stale feed: NOT order flow
    cap = {i["id"]: i for i in S.check_capture(WED_10, str(ohlc))}
    assert cap["capture_NQ"]["status"] == "fail" and "buy/sell" in cap["capture_NQ"]["detail"]
    assert S.is_orderflow(cap["capture_NQ"]) is True
    assert cap["capture_ES"]["status"] == "fail" and "min old" in cap["capture_ES"]["detail"]
    assert S.is_orderflow(cap["capture_ES"]) is False
    # the no-tick repair warning is order flow too
    _capture_csv(ohlc / "NQ_10s.csv", WED_10, n=500, classified=0.0, rt_blind=True)
    rep = S.check_repair(WED_10, str(ohlc))
    assert rep and rep[0]["id"] == "repair_NQ" and S.is_orderflow(rep[0])
    assert S.push_items(cap.values()) == [cap["capture_ES"]]                                # only the stale feed would be pushed


def _it(cid, status="fail", detail="x"):
    return S._item(cid, status, cid, detail)


def test_orderflow_only_failure_builds_no_note_and_nothing_is_pushed():
    items = [_it("capture_NQ", detail="only 46% of the last hour's traded bars carry buy/sell"),
             _it("repair_NQ", "warn", "8982 no-tick bars since 10-04 18:03 ET are not yet rebuilt"),
             _it("task:EdgeLog NT readiness", "pass")]
    action, st, note = S.decide_push(items, {}, 1000, NOW)
    assert action is None and note is None and st["set"] == {}


def test_note_text_is_plain_and_leaves_out_order_flow():
    items = [_it("capture_NQ", detail="only 46% of the last hour's traded bars carry buy/sell"),
             _it("box_push", detail="newest run FAILED (ssh timeout) - the box's KEEL refresh reads stale NQ data"),
             _it("bundle", detail="last rebuilt 10-04 09:00 ET"),
             _it("repair_NQ", "warn", "8982 no-tick bars since 10-04 18:03 ET")]
    note = S.build_note(items, NOW)
    assert note["title"] == "Paper NT8: needs a fix" and note["priority"] == "default"
    assert note["message"].split("\n") == ["Trading: not affected.", "The paper board's trade list was not rebuilt.",
                                           "Do: ask Claude (PAPER-NT8 chat)."]
    assert not N.lint(note)


def test_a_strategy_down_never_rings_from_here_and_never_reads_as_back_to_normal():
    # tools/nt_incomplete_alert.py owns that note since 12-24 (one per outage, with the true start)
    roster = [_it("roster", detail="since 10-05 09:12")]
    assert S.push_items(roster) == [] and S.decide_push(roster, {}, 1000, NOW)[0] is None
    old = {"set": {"roster": 2}, "at": 900, "high": True, "what": "A strategy has been down since 09:12."}
    assert S.decide_push(roster, old, 1000, NOW)[0] is None                  # still down after the change: no false OK
    assert S.decide_push([], old, 1000, NOW)[0] is None
    both = {"set": {"roster": 2, "bundle": 1}, "at": 900, "high": True, "what": "A strategy has been down since 09:12."}
    a, st, _ = S.decide_push(roster + [_it("bundle")], both, 1000, NOW)
    assert a is None and st["set"] == {"bundle": 1} and not st["high"]


def test_a_strategy_down_is_the_one_high_priority_item(monkeypatch):
    monkeypatch.setattr(S, "OFF_PHONE_IDS", S.NQ_UPLOAD_IDS)
    items = [_it("roster", detail="the watchdog has not reported healthy since 10-05 09:12 (STOP / INCOMPLETE) - a strategy is down"),
             _it("nt_backup_age", detail="newest snapshot is 2026-09-30")]
    note = S.build_note(items, NOW)
    assert note["title"] == "Paper NT8: CHECK NOW" and note["priority"] == "high"
    lines = note["message"].split("\n")
    assert lines[0] == "Trading: AFFECTED - a strategy is down."
    assert lines[1] == "A strategy has been down since 09:12. The NinjaTrader backup is out of date."
    assert lines[2] == "Do: open NinjaTrader and check the strategies."
    assert not N.lint(note)


def test_every_item_kind_reads_plainly():
    ids = [("task:EdgeLog NT 10s import", "last run ended with code 1 (not 0)"),
           ("task:EdgeLog premarket wake", "last ran 10-01 06:00, more than 80 h ago"),
           ("nt_backup_rows", "x"), ("capture_NQ", "newest bar is 9 min old"),
           ("readiness", "no readiness result for today"), ("report", "no report for 2026-10-06 (the 16:10 ET runner pass)"),
           ("bundle", "last rebuilt 10-04 09:00 ET"), ("something_new", "?")]
    for cid, detail in ids:
        note = S.build_note([_it(cid, detail=detail)], NOW)
        assert not N.lint(note), (cid, note, N.lint(note))


def test_push_repeat_rule_once_then_daily_new_at_once_back_only_after_high(monkeypatch):
    monkeypatch.setattr(S, "OFF_PHONE_IDS", S.NQ_UPLOAD_IDS)
    box = [_it("bundle")]
    a, st, n = S.decide_push(box, {}, 1000, NOW)
    assert a == "push" and n["priority"] == "default"
    assert S.decide_push(box, st, 1000 + 1800, NOW)[0] is None                              # the next 30-minute run
    assert S.decide_push(box, st, 1000 + 6 * 3600, NOW)[0] is None                          # the old 6 h repeat is gone
    assert S.decide_push(box, st, 1000 + 23 * 3600, NOW)[0] is None
    assert S.decide_push(box, st, 1000 + 24 * 3600, NOW)[0] == "push"                       # once a day
    two = box + [_it("readiness")]
    a2, st2, n2 = S.decide_push(two, st, 2000, NOW)
    assert a2 == "push"                                                                     # a NEW problem: at once
    # everything clears after a default-priority-only episode: no "back to normal"
    assert S.decide_push([], st2, 3000, NOW)[0] is None
    # a high push in the episode -> ONE low back-to-normal, then silence
    roster = [_it("roster", detail="since 10-05 09:12")]
    a3, st3, n3 = S.decide_push(roster, {}, 5000, NOW)
    assert a3 == "push" and n3["priority"] == "high"
    a4, st4, n4 = S.decide_push([], st3, 6000, NOW)
    assert a4 == "clear" and n4["title"] == "Paper NT8: OK" and n4["priority"] == "low"
    assert "A strategy has been down" in n4["message"] and not N.lint(n4)
    assert S.decide_push([], st4, 7000, NOW)[0] is None


def test_a_worse_problem_pushes_at_once_even_inside_the_day(monkeypatch):
    monkeypatch.setattr(S, "OFF_PHONE_IDS", S.NQ_UPLOAD_IDS)
    a, st, _ = S.decide_push([_it("capture_ES", detail="newest bar is 9 min old")], {}, 1000, NOW)      # low
    assert a == "push"
    a2, st2, n2 = S.decide_push([_it("capture_ES", detail="newest bar is 9 min old"), _it("roster", detail="since 10-05 09:12")], st, 1500, NOW)
    assert a2 == "push" and n2["priority"] == "high"


def _stub_main(monkeypatch, tmp_path, items, tasks=None):
    monkeypatch.setattr(S, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(S, "RESULT_PATH", str(tmp_path / "result.json"))
    monkeypatch.setattr(S, "maybe_backup", lambda *a, **k: None)
    monkeypatch.setattr(S, "run_backfill", lambda: None)
    monkeypatch.setattr(S, "read_tasks", lambda: tasks or [])
    for fn in ("check_box_push", "check_nt_backup", "check_roster", "check_capture", "check_capture_lag", "check_capture_qa", "check_repair", "check_readiness",
               "check_roll_watch", "check_premarket_run"):
        monkeypatch.setattr(S, fn, lambda *a, **k: [])
    if items is not None:
        monkeypatch.setattr(S, "check_tasks", lambda now_local, tasks=None: list(items))
    posted, pushed = [], []
    monkeypatch.setattr(S, "_post_inbox", posted.append)
    monkeypatch.setattr(S, "_push_note", lambda note: pushed.append(note) or True)
    return posted, pushed


def test_main_order_flow_only_failure_posts_to_the_inbox_but_never_the_phone(monkeypatch, tmp_path):
    items = [_it("capture_NQ", detail="only 46% of the last hour's traded bars carry buy/sell")]
    posted, pushed = _stub_main(monkeypatch, tmp_path, items)
    assert S.main(["--no-firestore"]) == 1                                                  # the check still fails
    assert len(posted) == 1 and "buy/sell" in posted[0] and posted[0].startswith("NT8 PIPELINE SWEEP: FAIL")   # inbox post unchanged
    assert pushed == []
    saved = json.load(open(tmp_path / "result.json"))
    assert saved["items"][0]["id"] == "capture_NQ"                                          # JSON unchanged in shape


def test_main_pushes_once_per_day_while_unchanged(monkeypatch, tmp_path):
    items = [_it("bundle", detail="last rebuilt 10-04 09:00 ET")]
    posted, pushed = _stub_main(monkeypatch, tmp_path, items)
    S.main(["--no-firestore"])
    S.main(["--no-firestore"])
    S.main(["--no-firestore"])
    assert len(pushed) == 1 and pushed[0]["title"] == "Paper NT8: needs a fix"
    state = json.load(open(tmp_path / "state.json"))
    assert state["set"] == ["bundle"] and state["push"]["set"] == {"bundle": 1}         # the inbox state keeps its shape


def test_main_failed_delivery_is_retried_next_run(monkeypatch, tmp_path):
    items = [_it("bundle", detail="last rebuilt 10-04 09:00 ET")]
    posted, pushed = _stub_main(monkeypatch, tmp_path, items)
    ok = {"v": False}
    monkeypatch.setattr(S, "_push_note", lambda note: pushed.append(note) or ok["v"])
    S.main(["--no-firestore"])
    ok["v"] = True
    S.main(["--no-firestore"])
    S.main(["--no-firestore"])
    assert len(pushed) == 2                                                                  # tried, retried, then quiet


def test_main_dry_run_prints_the_note_and_sends_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(S, "OFF_PHONE_IDS", S.NQ_UPLOAD_IDS)
    items = [_it("roster", detail="the watchdog has not reported healthy since 10-05 09:12")]
    posted, pushed = _stub_main(monkeypatch, tmp_path, items)
    assert S.main(["--dry-run", "--no-firestore"]) == 1
    out = capsys.readouterr().out
    assert "title: Paper NT8: CHECK NOW" in out and "priority: high" in out and "Trading: AFFECTED - a strategy is down." in out
    assert posted == [] and pushed == [] and not (tmp_path / "state.json").exists()


def test_main_readiness_exit_1_alone_does_not_alert(monkeypatch, tmp_path):
    # the real check_tasks, fed what Task Scheduler reports after a readiness run that found problems
    posted, pushed = _stub_main(monkeypatch, tmp_path, None, tasks=_tasks(1, last=dt.datetime.now()))
    assert S.main(["--no-firestore"]) == 0
    assert posted == [] and pushed == []
    # ... but a readiness run that crashed (any other code) still alerts, once
    posted, pushed = _stub_main(monkeypatch, tmp_path, None, tasks=_tasks(2, last=dt.datetime.now()))
    assert S.main(["--no-firestore"]) == 1
    assert len(posted) == 1 and len(pushed) == 1 and pushed[0]["message"].split("\n")[1] == "The morning check failed on its last run."


def test_sweep_script_can_import_the_api_package():
    import sys
    assert S.ROOT in sys.path          # run as a script, only tools/ is on the path; the phone text imports api.ntfy_push


# -- NIGHT MODE (2026-10-07, api/nt_night_mode.py) ---------------------------------------------------------
def _night(since_ts, until_ts):
    from api import nt_night_mode as nm
    nm.write_state(nm.enter({}, since_ts, until_ts, "end of day", "eod", how="clean", flat=True))


WED_1620 = int(dt.datetime(2026, 10, 7, 16, 20, tzinfo=S.ET).timestamp())
WED_1900 = int(dt.datetime(2026, 10, 7, 19, 0, tzinfo=S.ET).timestamp())     # CME open, NinjaTrader closed
THU_0845 = int(dt.datetime(2026, 10, 8, 8, 45, tzinfo=S.ET).timestamp())


def test_capture_and_roster_pass_inside_the_window_and_judge_again_after_the_grace(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "EL", str(tmp_path))
    ohlc = tmp_path / "ohlc"
    ohlc.mkdir()
    for sym in ("NQ", "ES"):
        _capture_csv(ohlc / ("%s_10s.csv" % sym), WED_1620, classified=1.0)  # last bar at the close
    assert S.check_capture(WED_1900, str(ohlc))[0]["status"] == "fail"     # no night mode: a dead feed
    _night(WED_1620, THU_0845)
    cap = S.check_capture(WED_1900, str(ohlc))
    assert [c["status"] for c in cap] == ["pass"] and "night mode until 05:45" in cap[0]["detail"]
    log = tmp_path / "nt_recover.log"
    log.write_text("2026-10-07 13:00:00  STOP: the account is holding a position while strategies are down:\n")
    now_local = dt.datetime.fromtimestamp(WED_1900)
    assert S.check_roster(now_local, str(log))[0]["status"] == "pass"
    # inside the morning grace (45 min) the feed is still not judged; after it, it is
    assert S.check_capture(THU_0845 + 30 * 60, str(ohlc))[0]["status"] == "pass"
    assert S.check_capture(THU_0845 + 50 * 60, str(ohlc))[0]["status"] == "fail"
    assert S.check_roster(dt.datetime.fromtimestamp(THU_0845 + 60), str(log))[0]["status"] == "fail"


def test_repair_does_not_count_no_tick_bars_inside_a_window(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "EL", str(tmp_path))
    ohlc = tmp_path / "ohlc"
    ohlc.mkdir()
    _capture_csv(ohlc / "NQ_10s.csv", THU_0845, n=500, classified=0.0, rt_blind=True)
    assert S.check_repair(THU_0845, str(ohlc))[0]["id"] == "repair_NQ"
    _night(WED_1620, THU_0845)
    assert S.check_repair(THU_0845, str(ohlc))[0]["status"] == "pass"


def test_the_night_mode_task_is_watched_and_reads_plainly():
    assert S.TASK_MAX_AGE_H["EdgeLog NT night mode"] == 80
    d = S._describe(_it("task:EdgeLog NT night mode", detail="last run ended with code 2 (not 0)"))
    assert d["problem"] == "The NinjaTrader end-of-day close failed on its last run."


def test_nq_upload_to_the_box_stays_in_the_inbox_and_json_but_never_the_phone(monkeypatch, tmp_path):
    # PAPER-WB #124: the box monitor's 18:00 ET nq_master check is the one phone owner of 'NQ did not reach the box'
    items = [_it("box_push", detail="newest run FAILED"), _it("task:EdgeLog push NQ master to box", detail="failed")]
    assert S.push_items(items) == []
    posted, pushed = _stub_main(monkeypatch, tmp_path, items)
    assert S.main(["--no-firestore"]) == 1
    assert pushed == [] and len(posted) == 1 and "FAIL" in posted[0]
    saved = json.load(open(tmp_path / "result.json"))
    assert [i["id"] for i in saved["items"]] == ["box_push", "task:EdgeLog push NQ master to box"]


def test_roster_names_a_strategy_held_back_by_the_per_contract_gate(tmp_path):
    log = tmp_path / "nt_recover.log"
    log.write_text("2026-10-09 09:00:00  === recover start (WhatIf=False) ===\n"
                   "2026-10-09 09:00:20  HELD BACK for a person: EdgeLogNOISE - the account holds an open position on its contract:\n"
                   "2026-10-09 09:00:40  PARTIAL: EdgeLogENGUQ1m Realtime; HELD BACK for a person: EdgeLogNOISE (open position on its contract)\n")
    now = dt.datetime(2026, 10, 9, 9, 30)
    it = S.check_roster(now, str(log))[0]
    assert it["status"] == "fail" and it["detail"].startswith("EdgeLogNOISE HELD BACK since 10-09 09:00")
    log.write_text(log.read_text() + "2026-10-09 09:20:00  RECOVERED: EdgeLogNOISE, EdgeLogENGUQ1m are Realtime\n")
    assert S.check_roster(now, str(log))[0]["status"] == "pass"


def test_tonights_report_is_not_due_before_17_45_et():
    # the nightly pass lands ~17:00-17:15 ET (10-12 17:15, 10-13 17:11); 16:42 / 17:02 ET sweeps must still read yesterday's
    assert S.REPORT_DUE_ET == dt.time(17, 45)
def test_coverage_ignores_the_nights_backfilled_bars_after_the_morning_start(tmp_path, monkeypatch):
    # #173/#176: the 06:30 MST sweep read 44-50% because its hour reached back over night mode's rt=3 back-fill
    monkeypatch.setattr(S, "EL", str(tmp_path))
    ohlc = tmp_path / "ohlc"
    ohlc.mkdir()
    now = THU_0845 + 50 * 60
    start = THU_0845 + 15 * 60                                   # NinjaTrader up and classifying from here
    lines = ["time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt"]
    for t in range(THU_0845 - 1800, now + 1, 10):
        ok = t >= start
        lines.append("%d,1,1,1,1,5,1,%d,%d,%d,%s" % (t, 3 if ok else 0, 2 if ok else 0, 5 if ok else 0, 1 if ok else 3))
    for sym in ("NQ", "ES"):
        (ohlc / ("%s_10s.csv" % sym)).write_text("\n".join(lines) + "\n")
    _night(WED_1620, THU_0845)
    cap = S.check_capture(now, str(ohlc))
    assert [c["status"] for c in cap] == ["pass", "pass"], cap


def test_a_non_ninjatrader_job_says_so_on_the_phone():
    it = {"id": "task:EdgeLog pull box ledgers", "status": "fail", "label": "EdgeLog pull box ledgers",
          "detail": "last run ended with code 1 (not 0)"}
    d = S._describe(it)
    assert d["problem"] == "The copy of the Webull trade records to the PC failed on its last run. NinjaTrader is fine."
    nt = S._describe({"id": "task:EdgeLog NT 10s import", "status": "fail", "detail": "last run ended with code 1 (not 0)"})
    assert "NinjaTrader is fine" not in nt["problem"]
    from api import ntfy_push
    note = S.build_note([it])
    assert ntfy_push.lint(note) == [] and note["title"].startswith("PC data jobs")
    assert S.build_note([it, {"id": "readiness", "status": "fail", "detail": ""}])["title"].startswith("Paper NT8")


def test_a_premarket_run_killed_midway_fails_by_itself(tmp_path):
    import datetime as _dt
    nl = chr(10)
    p = tmp_path / "premarket.log"
    p.write_text("2026-10-29 06:00:01  === pre-market check ===" + nl + "2026-10-29 06:00:02  runner processes: 0" + nl,
                 encoding="utf-8")
    now = _dt.datetime(2026, 10, 29, 6, 30)
    out = S.check_premarket_run(now, log_path=str(p))
    assert out[0]["status"] == "fail" and "never finished" in out[0]["detail"]
    assert S.check_premarket_run(_dt.datetime(2026, 10, 29, 6, 5), log_path=str(p)) == []    # still running
    p.write_text(p.read_text() + "2026-10-29 06:01:00  === done ===" + nl, encoding="utf-8")
    assert S.check_premarket_run(now, log_path=str(p))[0]["status"] == "pass"


def test_a_slow_task_query_reads_the_last_good_reading(monkeypatch, tmp_path):
    cache = tmp_path / "c.json"
    monkeypatch.setattr(S, "TASKS_CACHE", str(cache))
    monkeypatch.setattr(S, "_query_tasks", lambda: [{"name": "EdgeLog X", "enabled": True,
                                                     "last": "2026-10-28T08:00:00", "result": 0}])
    assert S.read_tasks()[0]["result"] == 0

    def slow():
        raise S.subprocess.TimeoutExpired(cmd="powershell", timeout=180)
    monkeypatch.setattr(S, "_query_tasks", slow)
    rows = S.read_tasks()
    assert rows[0]["name"] == "EdgeLog X" and rows[0]["last"].hour == 8
    cache.unlink()
    import pytest
    with pytest.raises(S.subprocess.TimeoutExpired):
        S.read_tasks()



def test_capture_lag_fails_when_one_symbol_stops(tmp_path, monkeypatch):
    # 251 (12-04): NQ add-on stream died at a relaunch while ES kept writing
    monkeypatch.setattr(S, "EL", str(tmp_path))
    d = tmp_path / "ohlc_addon"
    d.mkdir()
    _capture_csv(d / "NQ_10s.csv", WED_10, classified=1.0, last_age=10 * 60)
    _capture_csv(d / "ES_10s.csv", WED_10, classified=1.0)
    r = S.check_capture_lag(WED_10, str(d))[0]
    assert r["status"] == "fail" and r["detail"].startswith("NQ")
    _capture_csv(d / "NQ_10s.csv", WED_10, classified=1.0, last_age=60)
    assert S.check_capture_lag(WED_10, str(d))[0]["status"] == "pass"
    (d / "ES_10s.csv").unlink()
    assert S.check_capture_lag(WED_10, str(d))[0]["status"] == "fail"


def _both_expected(tmp_path, monkeypatch, listed="'EdgeLogNOISE', 'EdgeLogENGUQ1m'"):
    p = tmp_path / "w.ps1"
    p.write_text("$expected = @(%s)\n" % listed)
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", str(p))


def test_backup_roster_matches_by_name_after_a_bridge_readd(tmp_path, monkeypatch):
    _both_expected(tmp_path, monkeypatch)
    # 12-11: ENGU-Q re-added via /strategy/add got Id 386606473, not 386606474
    (tmp_path / "2026-10-05").mkdir()
    (tmp_path / "2026-10-05" / "edgelog_strategy_rows.json").write_text(json.dumps(
        [{"Id": 386606468, "Name": "EdgeLogNOISE"}, {"Id": 386606473, "Name": "EdgeLogENGUQ1m"}]))
    assert S.check_nt_backup(NOW, str(tmp_path))[0]["status"] == "pass"


def test_capture_lag_not_checked_before_rth(tmp_path):
    d = tmp_path / "ohlc_addon"
    d.mkdir()
    pre = WED_10 - 2 * 3600     # 08:00 ET: Globex open, NQ add-on (RTH template) silent
    _capture_csv(d / "NQ_10s.csv", pre, classified=1.0, last_age=600 * 60)
    _capture_csv(d / "ES_10s.csv", pre, classified=1.0)
    r = S.check_capture_lag(pre, str(d))[0]
    assert r["status"] == "pass" and "RTH" in r["detail"]


def test_another_strategy_with_noises_old_id_is_not_noise(tmp_path, monkeypatch):
    # 12-24: Id 386606468 now belongs to EdgeLogNOISE422; an Id match called this backup complete
    _both_expected(tmp_path, monkeypatch)
    (tmp_path / "2026-10-05").mkdir()
    (tmp_path / "2026-10-05" / "edgelog_strategy_rows.json").write_text(json.dumps(
        [{"Id": 386606468, "Name": "EdgeLogNOISE422"}, {"Id": 386606474, "Name": "EdgeLogENGUQ1m"}]))
    r = S.check_nt_backup(NOW, str(tmp_path))[0]
    assert r["status"] == "fail" and "EdgeLogNOISE " in r["detail"] + " "


def test_backup_only_misses_what_the_watchdog_expects(tmp_path, monkeypatch):
    # 12-24: ENGU-Q switched off on purpose is not "missing"; NOISE still is
    ps1 = tmp_path / "w.ps1"
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", str(ps1))
    d = tmp_path / "2026-10-05"
    d.mkdir()
    put = lambda *rows: (d / "edgelog_strategy_rows.json").write_text(json.dumps([{"Id": i, "Name": n} for i, n in rows]))
    noise, enguq = (386606475, "EdgeLogNOISE"), (386606474, "EdgeLogENGUQ1m")
    status = lambda: S.check_nt_backup(NOW, str(tmp_path))[0]["status"]
    ps1.write_text("$expected = @('EdgeLogNOISE')   # EdgeLogENGUQ1m OFF\n")
    put(noise)
    assert status() == "pass"
    put(enguq)
    assert status() == "fail"
    ps1.write_text("$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n")
    put(noise)
    assert status() == "fail"


# -- days the stock market is closed or closes early (12-24): no false "did not run" / "stopped" ---------------------
def _E(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=S.ET)


def test_cme_hours_on_holidays_and_half_days():
    for shut in (_E(2026, 11, 26, 13, 0), _E(2026, 11, 26, 16, 0), _E(2027, 1, 18, 14, 0),              # stocks closed: futures to 13:00
                 _E(2026, 11, 27, 13, 15), _E(2026, 12, 24, 15, 11), _E(2026, 12, 24, 19, 0),           # half day to 13:15; no evening on 12-24
                 _E(2026, 12, 25, 10, 0), _E(2027, 1, 1, 10, 0), _E(2026, 12, 31, 19, 0)):
        assert not S.cme_open(shut), shut
    for opened in (_E(2026, 11, 25, 19, 0), _E(2026, 11, 26, 12, 59), _E(2026, 11, 26, 18, 30), _E(2027, 1, 18, 10, 0),
                   _E(2026, 12, 24, 13, 10), _E(2026, 12, 27, 18, 30), _E(2026, 12, 28, 10, 0), _E(2026, 12, 23, 19, 0)):
        assert S.cme_open(opened), opened


def test_readiness_is_not_due_on_a_stock_holiday(tmp_path):
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"checked_at_et": "2026-11-25T09:15:00", "ok": True}))
    assert S.check_readiness(_E(2026, 11, 26, 12, 3).timestamp(), str(p))[0]["status"] == "pass"
    assert S.check_readiness(_E(2026, 12, 25, 12, 3).timestamp(), str(p))[0]["status"] == "pass"
    assert S.check_readiness(_E(2026, 11, 27, 12, 3).timestamp(), str(p))[0]["status"] == "fail"           # a half day is a session


def test_the_day_before_a_holiday_is_the_report_wanted_after_it():
    assert S._prev_trading_day(dt.date(2026, 11, 27)) == dt.date(2026, 11, 25)
    assert S._prev_trading_day(dt.date(2026, 12, 28)) == dt.date(2026, 12, 24)


def test_weekday_tasks_get_one_more_day_per_holiday_and_only_then():
    def one(last, now):
        t = [{"name": "EdgeLog premarket wake", "enabled": True, "last": last, "result": 0}]
        return S.check_tasks(now, t)[0]["status"]
    assert one(dt.datetime(2026, 12, 24, 8, 11), dt.datetime(2026, 12, 28, 5, 50)) == "pass"               # Christmas on the Friday
    assert one(dt.datetime(2026, 12, 10, 6, 5), dt.datetime(2026, 12, 14, 5, 50)) == "fail"                # no holiday: missed Friday
    assert one(dt.datetime(2026, 12, 24, 8, 11), dt.datetime(2026, 12, 29, 9, 0)) == "fail"
    assert S._holiday_hours(dt.date(2026, 12, 24), dt.date(2026, 12, 28), 0.5) == 0                         # the watchdog's half hour stays


class _Snap:
    exists = True

    def __init__(self, d):
        self.d = d

    def to_dict(self):
        return self.d


class _Db:
    def __init__(self, gen):
        self.gen = gen

    def __getattr__(self, _):
        return lambda *a, **k: self

    def get(self):
        return _Snap({"gen": self.gen})


def test_the_board_bundle_waits_for_the_next_session(monkeypatch):
    def bundle(gen, now):
        return {i["id"]: i["status"] for i in S.check_report_and_bundle(now.timestamp(), db=_Db(int(gen.timestamp())), uid="u")}["bundle"]
    assert bundle(_E(2026, 12, 24, 17, 5), _E(2026, 12, 28, 8, 0)) == "pass"         # Thu, Christmas, weekend, Monday morning
    assert bundle(_E(2026, 12, 18, 17, 5), _E(2026, 12, 21, 8, 0)) == "pass"         # an ordinary weekend
    assert bundle(_E(2026, 12, 17, 17, 5), _E(2026, 12, 21, 8, 0)) == "fail"         # Friday's build missing
    assert bundle(_E(2026, 12, 21, 17, 5), _E(2026, 12, 23, 8, 0)) == "fail"
    assert bundle(_E(2026, 12, 13, 2, 23), _E(2026, 12, 14, 8, 30)) == "pass"        # Friday's pass caught up on Sunday
    assert bundle(_E(2026, 12, 22, 17, 5), _E(2026, 12, 23, 17, 50)) == "pass"       # tonight's rebuild is still to come
    assert bundle(_E(2026, 12, 24, 17, 5), _E(2026, 12, 29, 8, 0)) == "fail"         # Monday's missing
    assert bundle(_E(2026, 12, 18, 17, 5), _E(2026, 12, 21, 18, 0)) == "pass"        # Monday evening, still to come
    for h, m in ((17, 44), (17, 46), (22, 59), (23, 1)):                             # an old list stays red all evening
        assert bundle(_E(2026, 12, 21, 17, 5), _E(2026, 12, 23, h, m)) == "fail", (h, m)
        assert bundle(_E(2026, 12, 1, 17, 5), _E(2026, 12, 28, h, m)) == "fail", (h, m)
    assert bundle(_E(2026, 12, 18, 17, 5), _E(2026, 12, 21, 23, 10)) == "fail"


def test_backup_age_allows_the_holiday(tmp_path):
    def ids(day, now):
        os.makedirs(tmp_path / day, exist_ok=True)
        return [i["id"] for i in S.check_nt_backup(now, str(tmp_path))]
    assert "nt_backup_age" not in ids("2026-12-24", dt.datetime(2026, 12, 28, 6, 0))
    assert "nt_backup_age" in ids("2026-12-24", dt.datetime(2026, 12, 29, 6, 0))
