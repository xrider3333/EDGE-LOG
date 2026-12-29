"""Board 408: the schema 2 fields of a chat record, its daily line and the book figures."""
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tools.run_record as RR  # noqa: E402
import tools.run_records_sync as RS  # noqa: E402
import tools.contracts as CT  # noqa: E402
from augur_engine import analytics as AN  # noqa: E402
from augur_engine import book as BK  # noqa: E402
from augur_engine.drawdowns import four_numbers  # noqa: E402
from augur_engine.trade_stats import FIELDS, trade_stats  # noqa: E402
from test_run_records_sync import go  # noqa: E402

rng = np.random.default_rng(408)
DAYS = pd.bdate_range("2024-01-01", periods=300)
NET = [round(float(x), 2) for x in rng.normal(40, 400, 120)] + [0.0]
AT = sorted(rng.choice(300, 121, replace=False))
DAILY = pd.Series(0.0, index=DAYS)
DAILY.iloc[AT] = NET
KW = dict(strategy="x", family="NOISE", instrument="NQ", timeframe="5m", trades=121, sha="9f1c2ab", ts="2026-12-28 12:00", host="h")


def build(**over):
    kw = dict(KW, daily=DAILY, trade_pnl=NET)
    kw.update(over)
    return RR.build_record("L", "lane", "WF", **kw)


def test_figures_come_from_the_trades_and_match_the_page_formulas():
    r, y = build(), (DAYS[-1] - DAYS[0]).days / 365.25
    w, l = [x for x in NET if x > 0], [-x for x in NET if x < 0]
    assert (r["wins"], r["losses"], r["trades"]) == (len(w), len(l), 121) and len(w) + len(l) == 120
    assert r["pf"] == pytest.approx(sum(w) / sum(l), abs=1e-6) and r["win_rate"] == pytest.approx(100 * len(w) / 121, abs=1e-6)
    al = sum(l) / len(l)
    assert r["avg_loss_usd"] == pytest.approx(al, abs=1e-5) and r["avg_win_usd"] == pytest.approx(sum(w) / len(w), abs=1e-5)
    assert r["ev_r"] == pytest.approx(sum(NET) / 121 / al, abs=1e-6)
    assert r["r_per_year"] == pytest.approx(r["ev_r"] * 121 / y, abs=1e-3)
    assert r["sharpe"] == pytest.approx(AN.sharpe_from_pnls(NET, y), abs=1e-6)
    assert r["sortino_trade"] == pytest.approx(AN.sortino_from_pnls(NET, y), abs=1e-6) and r["sortino"] != r["sortino_trade"]
    assert r["no_figure"] == {} and r["schema_v"] == 2
    CT.validate_run_record(r)


def test_a_new_record_without_a_figure_is_refused_unless_it_says_why():
    with pytest.raises(RR.RunRecordError, match="no wins, losses, pf, .*sharpe, sortino_trade and no reason"):
        build(trade_pnl=None)
    r = build(trade_pnl=None, no_figure={k: "the test kept no trade list" for k in RR.TRADE_FIELDS})
    assert r["pf"] is None and r["no_figure"]["pf"] == "the test kept no trade list" and "daily_id" not in r["no_figure"]
    nums = dict(roc30k=10.0, dd5=9000.0, ddpct=11.0, sortino=1.4, one_episode=False, net_usd=sum(NET), years=1.0,
                win_start="2024-01-01", win_end="2024-12-31")
    with pytest.raises(RR.RunRecordError, match="no max_dd_usd, daily_id and no reason"):
        build(daily=None, numbers=nums)
    with pytest.raises(RR.RunRecordError, match="takes a reason for"):
        build(no_figure={"roc": "x"})


def test_a_new_record_without_its_first_and_last_day_is_refused():
    nums = dict(roc30k=round(30 * sum(NET) / 9000.0, 3), dd5=9000.0, ddpct=8.0, sortino=1.4, one_episode=False, net_usd=sum(NET), years=1.0, max_dd_usd=9000.0)
    why = {"daily_id": "test"}
    with pytest.raises(RR.RunRecordError, match="no win_start and win_end"):
        build(daily=None, numbers=nums, no_figure=why)
    r = build(daily=None, numbers=dict(nums, win_start="2024-01-01", win_end="2024-12-31"), no_figure=why)
    assert (r["win_start"], r["win_end"]) == ("2024-01-01", "2024-12-31")


def test_help_prints():
    assert "DD %" in RR.build_parser().format_help()


def test_a_list_that_is_not_this_tests_list_is_refused():
    with pytest.raises(RR.RunRecordError, match="120 trades, skipped= is 0 and trades is 121"):
        build(trade_pnl=NET[:-1])
    with pytest.raises(RR.RunRecordError, match="different runs"):
        build(trade_pnl=[x + 25 for x in NET])
    with pytest.raises(RR.RunRecordError, match="one number a trade"):
        build(trade_pnl=[float("nan")] * 121)


def test_skipped_trades_count_in_trades_only_and_the_list_keeps_its_columns(tmp_path):
    r = build(trades=125, skipped=4, dd_basis="exit day", trade_info={"r": [100.0] * 120 + [float("nan")], "s": [1] * 121})
    assert (r["trades"], r["trades_taken"], r["win_rate"]) == (125, 121, build()["win_rate"]) and r["rows"] == 300
    RR.append_record(r, str(tmp_path))
    t = json.load(open(tmp_path / "trades" / (r["trades_id"] + ".json"), encoding="utf-8"))
    assert t["p"] == NET and t["r"][-1] is None and t["s"] == [1] * 121
    assert RS.validate(dict(r))["trades_taken"] == 121
    for bad in (dict(trade_info={"r": [1.0]}), dict(trade_info={"q": [1.0] * 121}), dict(dd_basis="closing")):
        with pytest.raises(RR.RunRecordError):
            build(**bad)


def test_the_figures_are_the_backfill_librarys_figures():
    """fill_lib.py (board 408, version 2) fills the old tests; its formulas, restated from its FIGURES block."""
    f, _ = trade_stats(NET, 1.5)
    q, win, los = NET, [x for x in NET if x > 0], [-x for x in NET if x < 0]
    al = math.fsum(los) / len(los)
    assert f == {"wins": len(win), "losses": len(los), "pf": math.fsum(win) / math.fsum(los), "win_rate": 100.0 * len(win) / len(q),
                 "avg_win_usd": math.fsum(win) / len(win), "avg_loss_usd": al, "ev_r": math.fsum(q) / len(q) / al,
                 "r_per_year": math.fsum(q) / len(q) / al * len(q) / 1.5, "sharpe": AN.sharpe_from_pnls(q, 1.5),
                 "sortino_trade": AN.sortino_from_pnls(q, 1.5)}


def test_no_loser_and_no_trades_give_a_reason_not_a_number():
    f, why = trade_stats([5.0, 7.0, 9.0], 1.0)
    assert f["pf"] is None and f["ev_r"] is None and f["win_rate"] == 100 and f["sharpe"] > 0
    assert why == {k: "no losing trade" for k in ("pf", "avg_loss_usd", "ev_r", "r_per_year", "sortino_trade")}
    assert trade_stats([], 1.0) == (dict.fromkeys(FIELDS), dict.fromkeys(FIELDS, "no trades"))


def test_a_stopped_record_needs_neither():
    r = RR.build_record("L", "lane", "WF", **dict(KW, stopped="the data ran out"))
    assert "pf" not in r and RS.validate(dict(r))["stopped"] == "the data ran out"


def test_record_and_daily_line_go_to_disk_and_the_record_to_the_store(tmp_path):
    path = RR.append_record(build(), str(tmp_path))
    rec = json.loads(open(path, encoding="utf-8").read())
    line = json.load(open(tmp_path / "daily" / (rec["daily_id"] + ".json"), encoding="utf-8"))
    assert line["n_days"] == 300 and line["d"] == [str(DAYS[i])[:10] for i, x in zip(AT, NET) if x] and line["p"] == [x for x in NET if x]
    p = go(tmp_path, "--write")
    assert p.code == 0, p.text
    (_, doc, merge), = p.db.sets                                         # one document; the line stays on disk
    assert doc["pf"] == rec["pf"] and doc["daily_id"] == rec["daily_id"] and merge is True
    # the figures can be worked out again from the line: only the zero days were left out
    full = pd.Series(line["p"], index=pd.DatetimeIndex(line["d"])).reindex(DAYS, fill_value=0.0)
    assert four_numbers(full)["sortino"] == pytest.approx(rec["sortino"], rel=1e-6)
    assert go(tmp_path, "--write", db=p.db).opened == []                # once


def test_a_changed_or_missing_daily_file_refuses_the_record(tmp_path):
    r = build()
    with pytest.raises(RR.RunRecordError, match="its file is not there"):
        RR.append_record(dict(r), str(tmp_path))
    RR.append_record(r, str(tmp_path))
    f = tmp_path / "daily" / (r["daily_id"] + ".json")
    f.write_text(f.read_text().replace('"n_days":300', '"n_days":301'))
    assert "was changed after" in go(tmp_path, "--write").text
    f.unlink()
    p = go(tmp_path, "--write")
    assert p.code == 2 and "cannot be read" in p.text and not p.db.sets


def old_line(**over):
    r = {k: v for k, v in build().items() if k not in RR.FIELDS_2}
    r.update(schema_v=1, ts="2026-12-20 10:00")
    r.update(over)
    return r


def test_old_lines_stay_valid_and_new_ones_need_schema_2():
    out = RS.validate(old_line())
    assert set(out) == set(RS.SCHEMA) and out["schema_v"] == 1
    with pytest.raises(RS.Refusal, match="needs schema 2"):
        RS.validate(old_line(ts="2026-12-30 00:00"))
    with pytest.raises(RS.Refusal, match="schema 2 fields"):
        RS.validate(old_line(pf=1.5))
    with pytest.raises(RS.Refusal, match="does not have: filled"):
        RS.validate(old_line(filled={}))
    r = dict(build())
    for bad, why in (({"pf": None}, "no pf and no reason"), ({"win_rate": 99.0}, "win_rate"), ({"no_figure": {"pf": "x"}}, "has a figure"),
                     ({"wins": 121}, "wins and"), ({"trades_taken": 122}, "more than trades"), ({"daily_id": "../x"}, "daily_id")):
        with pytest.raises(RS.Refusal, match=why):
            RS.validate(dict(r, **bad))


def test_a_filled_part_and_a_saved_figure_survive_a_new_sync(tmp_path, monkeypatch):
    """MANAGER 28 December: `filled` letter for letter the same after the record is sent again, marker or not."""
    import tools.fs_mirror as M
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "s" / "mirror.db"))
    con = M.connect()
    db = RS.StoreDb(M, con)
    with open(tmp_path / "OLD_202611.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps(old_line(max_dd_usd=None, win_start=None, win_end=None)) + "\n")
    first = go(tmp_path, "--write", db=db)
    assert first.code == 0
    path = "research_runs/" + first.ids[0]
    assert M.get(con, path)["max_dd_usd"] is None
    filled = {"figures": {"pf": 1.31, "ev_r": -0.17, "win_start": "2020-01-02"}, "stage": "OOS", "source": "T", "lib": 2}
    M.put(con, path, {"filled": filled, "win_start": "2020-01-02"}, "test")
    before = json.dumps(M.get(con, path)["filled"])
    for again in (("--recheck",), ()):
        os.remove(tmp_path / RS.MARKER_NAME)
        assert go(tmp_path, "--write", *again, db=db).ids == first.ids
        doc = M.get(con, path)
        assert json.dumps(doc["filled"]) == before and doc["win_start"] == "2020-01-02" and doc["max_dd_usd"] is None
    assert con.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 4       # each change is queued for Firestore
    con.close()


def test_a_refused_test_is_kept_and_listed_in_one_place(tmp_path, capsys):
    kw = dict(KW, trade_pnl=None, daily=pd.Series([1.0, 2.0], index=pd.date_range("2024-01-02", periods=2)))
    assert RR.write_record("T LANE", "lane", "WF", records_dir=str(tmp_path), **kw) is None
    assert "refused" in capsys.readouterr().err
    line, = open(tmp_path / "refused.log", encoding="utf-8").read().splitlines()
    kept = json.load(open(tmp_path / line.split("kept in ")[1], encoding="utf-8"))
    assert kept["given"]["lane"] == "T LANE" and kept["given"]["daily"]["values"] == [1.0, 2.0] and kept["why"]
    with open(tmp_path / "X_202612.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps(old_line(ts="2026-12-30 00:00")) + "\n")
    for _ in (1, 2):
        p = go(tmp_path, "--write")
        assert p.code == 2 and "2 refused test(s) in" in p.text and "X_202612.jsonl line 1 | " in p.text
    lines = open(tmp_path / "refused.log", encoding="utf-8").read().splitlines()
    assert len(lines) == 2
    (tmp_path / "refused.log").write_text("".join("DONE %s\n" % x for x in lines), encoding="utf-8")
    assert "on no page" not in go(tmp_path, "--write").text and RS.open_refused("DONE a\n\nb") == ["b"]
    assert len(open(tmp_path / "refused.log", encoding="utf-8").read().splitlines()) == 2      # settled, not listed twice


def test_manager_is_told_once_a_day_while_a_line_is_open(tmp_path, monkeypatch):
    import tools.chat_inbox as inbox
    sent = []
    monkeypatch.setattr(inbox, "post", lambda chat, text, frm, **k: sent.append((chat, text, frm)))
    assert RS.tell_manager(str(tmp_path), "2026-12-28") == 0
    (tmp_path / "refused.log").write_text("a | b\nc | d\n", encoding="utf-8")
    assert [RS.tell_manager(str(tmp_path), d) for d in ("2026-12-28", "2026-12-28", "2026-12-29")] == [2, 0, 2]
    assert len(sent) == 2 and sent[0][0] == "MANAGER" and sent[0][1].startswith("2 refused test(s)")
    (tmp_path / "refused.log").write_text("", encoding="utf-8")
    assert RS.tell_manager(str(tmp_path), "2026-12-30") == 0 and len(sent) == 2


def test_book_parts_get_both_readings_under_their_own_basis():
    D = np.datetime64
    closed = [(D("2024-01-02"), 100.0), (D("2024-01-10"), -60.0), (D("2024-01-10"), 30.0), (D("2024-01-30"), 80.0)]
    valued = [(D("2024-01-02"), 100.0), (D("2024-01-05"), -90.0), (D("2024-01-10"), 60.0), (D("2024-01-30"), 80.0)]
    one, two = BK._axis_figures(closed, valued, D("2024-01-02"), D("2024-01-31"))
    s = pd.Series(0.0, index=pd.date_range("2024-01-02", "2024-01-31"))
    c = s.copy(); c["2024-01-02"], c["2024-01-10"], c["2024-01-30"] = 100, -30, 80
    f, t = four_numbers(c), trade_stats([p for _, p in closed], 29 / 365.25)[0]
    assert set(one) == set(BK.AXIS_FIGURES) and set(two) < set(BK.AXIS_FIGURES)
    assert one["basis"] == "closed" and two["basis"] == "valued_daily"
    assert (one["dd5_usd"], one["dd_pct_peak"], one["sortino"]) == (f["dd5_usd"], f["dd_pct_peak"], f["sortino"]) and one["dd5_usd"] == 30
    assert one["ev_r"] == t["ev_r"] and one["avg_loss"] == 60 and two["dd5_usd"] == 90 and "sharpe" not in one
    assert one["sharpe_daily"] == pytest.approx(c.mean() / c.std(ddof=0) * (30 / (29 / 365.25)) ** 0.5, abs=1e-6) != two["sharpe_daily"]
    assert BK._axis_figures([], [], D("2024-01-02"), D("2024-01-31"))[0]["sharpe_daily"] is None


def test_a_corrected_line_goes_to_the_old_document_and_not_beside_it(tmp_path):
    """Board 414: a test run again with honest fills keeps its row, also when a file is sent again from scratch."""
    old, new = old_line(ts="2026-10-08 09:00"), old_line(ts="2026-10-08 09:00", roc30k=14.1, note="run again")
    ids = [RS.doc_id_for(RS.content_hash(RS.validate(dict(x)))) for x in (old, new)]
    assert ids[0] != ids[1]
    f, pairs = tmp_path / "a_202610.jsonl", tmp_path / RS.REPLACED_NAME
    f.write_text(json.dumps(new) + "\n", encoding="utf-8")
    assert [x.doc_id for x in RS.plan_file(str(f), {}, {}).items] == [ids[1]]
    pairs.write_text(json.dumps({ids[1]: ids[0]}), encoding="utf-8")
    it = RS.plan_file(str(f), {}, {}).items[0]
    assert it.doc_id == ids[0] and it.doc["roc30k"] == 14.1
    assert RS.plan_file(str(f), {ids[0]: it.digest}, {}).already == 1
    for bad in ("{", "[]", json.dumps({ids[1]: "x"})):
        pairs.write_text(bad, encoding="utf-8")
        with pytest.raises(RS.ToolError):
            RS.plan_file(str(f), {}, {})
