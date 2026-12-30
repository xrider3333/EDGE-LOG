"""tools/order_times_publish.py: real order times per trade from a box backup; unknown = null."""
import csv
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import qqq_exec as qe  # noqa: E402
from tools import fs_mirror as M  # noqa: E402
from tools import order_times_publish as otp  # noqa: E402
from tools import pull_box_ledgers as pb  # noqa: E402

A = "NOISE_382-20261224T145500Z-L"
SENT, FILL = 1798124100.826, 1798124101.79          # 24 December 09:55:00.826 / 01.790 New York


def _csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(dict.fromkeys(k for r in rows for k in r)) or ["trade_id"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, restval="")
        w.writeheader()
        w.writerows(rows)


def _order(tid, intent, send=SENT, fill=FILL, **kw):
    sid = qe._broker_signal_id(None, None, intent, trade_id=tid)
    return dict({"signal_id": sid, "client_order_id": "c" + sid, "sent": "True", "ok": "True",
                 "send_ts": send, "fill_ts": fill}, **kw)


def _trade(tid=A, leg="NOISE", why="signal exit", exit_ts="2026-12-24 11:40:00"):
    return {"leg": leg, "trade_id": tid, "exit_reason": why, "exit_ts": exit_ts}


def _sig(tid=A, event="ENTRY", ref="2026-12-24T09:55:00-05:00", reason="decide_at_close: x", **kw):
    return dict({"trade_id": tid, "event": event, "ref_time": ref, "reason": reason}, **kw)


def _run(tmp, name, trades, orders, sigs=(), sends=None):
    d = tmp / name
    _csv(d / "qqq_exec" / "trades.csv", list(trades))
    _csv(d / "qqq_exec" / "broker_orders.csv", list(orders))
    _csv(d / "cloud_signal" / "signals.csv", list(sigs))
    (d / "webull_orders").mkdir()
    (d / "webull_orders" / "state.json").write_text(json.dumps(
        {"orders": {k: {"client_order_id": k, "ts": v} for k, v in (sends or {}).items()}}), encoding="utf-8")
    return str(d)


@pytest.fixture
def con():
    return M.connect(":memory:")


def test_the_three_times_of_one_entry(tmp_path, con):
    doc = otp.publish(_run(tmp_path, "2026-12-29_1445", [_trade()], [_order(A, "OPEN")], [_sig()]), con=con)
    assert doc["n"] == 1 and doc["trades"][A]["ex"] is None
    en = doc["trades"][A]["en"]
    assert (en["bar"], en["sent"], en["filled"], en["kind"]) == (
        "2026-12-24T09:55:00.000-05:00", "2026-12-24T09:55:00.826-05:00", "2026-12-24T09:55:01.790-05:00", "signal")
    assert M.get(con, otp.DOC_PATH) == doc
    assert not M.is_live(M.doc_path(otp.DOC_PATH))


@pytest.mark.parametrize("leg,sig,bar", [
    ("ORB", dict(reason="", ref="2026-12-24T09:50:00-05:00"), "2026-12-24T09:55:00.000-05:00"),
    ("ENGUQ", dict(reason="", ref="2026-12-24T09:50:00-05:00"), "2026-12-24T09:51:00.000-05:00"),
    ("NOISE", dict(dec_bar_end="2026-12-24T09:55:00-05:00", ref="2026-12-24T09:00:00-05:00"),
     "2026-12-24T09:55:00.000-05:00"),
    ("DIP_CAP", dict(reason="slot=CAP"), None)])
def test_the_signal_bars_close(tmp_path, leg, sig, bar):
    doc = otp.build(_run(tmp_path, "2026-12-29_1445", [_trade(leg=leg)], [_order(A, "OPEN")], [_sig(**sig)]))
    assert doc["trades"][A]["en"]["bar"] == bar


@pytest.mark.parametrize("why,at,dec,kind,bar", [
    ("EOD (px: live_stream)", "2026-12-23 15:59:04", "", "eod", "2026-12-23T15:59:00.000-05:00"),
    ("EOD", "2026-12-23 16:00:04", "", "eod", None),
    ("EOD", "2026-11-27 12:57:01", "", "eod", "2026-11-27T12:57:00.000-05:00"),
    ("OWNER CLOSE (px: live_stream)", "2026-11-09 09:30:00", "", "owner", None),
    ("signal exit", "2026-12-23 11:00:01", "low<=stop", "stop", None)])
def test_exits_that_are_no_plain_signal(tmp_path, why, at, dec, kind, bar):
    doc = otp.build(_run(tmp_path, "2026-12-29_1445", [_trade(why=why, exit_ts=at)], [_order(A, "CLOSE")],
                         [_sig(event="EXIT", dec_rule=dec)]))
    assert (doc["trades"][A]["ex"]["kind"], doc["trades"][A]["ex"]["bar"]) == (kind, bar)


def test_an_older_order_takes_its_send_time_from_webull_orders_and_has_no_fill_time(tmp_path):
    o = _order(A, "OPEN", "", "")
    en = otp.build(_run(tmp_path, "2026-12-29_1445", [_trade()], [o], [_sig()],
                        {o["client_order_id"]: SENT}))["trades"][A]["en"]
    assert en["sent"] == "2026-12-24T09:55:00.826-05:00" and en["filled"] is None


def test_a_refused_order_has_no_send_time_and_the_resend_that_went_counts(tmp_path):
    no, yes = _order(A, "OPEN", SENT, "", ok="False"), _order(A, "OPEN", SENT + 5)
    yes["signal_id"] += "R1"
    run = _run(tmp_path, "2026-12-28_1445", [_trade()], [no], [_sig()])
    assert otp.build(run)["trades"][A]["en"]["sent"] is None
    run = _run(tmp_path, "2026-12-29_1445", [_trade()], [no, yes], [_sig()])
    assert otp.build(run)["trades"][A]["en"]["sent"] == "2026-12-24T09:55:05.826-05:00"


def test_a_missed_night_is_caught_up_and_nothing_known_is_lost(tmp_path, con):
    b, c = "ORB_R6-20261228T145500Z-L", "ORB_R6-20261230T145500Z-L"
    first = otp.publish(_run(tmp_path, "2026-12-28_1445", [_trade()], [_order(A, "OPEN")], [_sig()]), con=con)
    doc = otp.publish(_run(tmp_path, "2026-12-30_1445", [_trade(b, "ORB"), _trade(c, "ORB")],
                           [_order(b, "OPEN"), _order(c, "OPEN")]), con=con)
    assert set(doc["trades"]) == {A, b, c} and doc["trades"][A] == first["trades"][A]
    again = otp.publish(_run(tmp_path, "2026-12-31_1445", [_trade()], [_order(A, "OPEN", SENT, "")], [_sig()]), con=con)
    assert again["trades"][A]["en"]["filled"], "a fill time known before stays"
    with pytest.raises(otp.Refused, match="newer"):
        otp.publish(str(tmp_path / "2026-12-28_1445"), con=con)
    assert M.get(con, otp.DOC_PATH) == again


def test_nothing_written_without_a_file_or_a_trade_or_when_too_big(tmp_path, con, monkeypatch):
    with pytest.raises(otp.Refused, match="no trade"):
        otp.publish(_run(tmp_path, "2026-12-28_1445", [], []), con=con)
    run = _run(tmp_path, "2026-12-29_1445", [_trade()], [_order(A, "OPEN")], [_sig()])
    monkeypatch.setattr(qe, "FS_DOC_BUDGET_BYTES", 50)
    with pytest.raises(otp.Refused, match="too big"):
        otp.publish(run, con=con)
    os.remove(os.path.join(run, *otp.SENDS))
    with pytest.raises(otp.Refused, match="missing"):
        otp.publish(run, con=con)
    assert M.get(con, otp.DOC_PATH) is None
    assert os.path.basename(otp.newest_run(str(tmp_path))) == "2026-12-28_1445"


def test_the_nightly_backup_reports_it_and_a_failure_never_fails_the_backup(monkeypatch):
    from tools import chat_inbox
    lines, posts = [], []
    monkeypatch.setattr(chat_inbox, "post", lambda chat, text, frm: posts.append((chat, text)))
    monkeypatch.setattr(pb, "_log", lines.append)
    monkeypatch.setattr(otp, "publish", lambda run: {"n": 7})
    pb._publish_order_times("x")
    assert posts == []

    def boom(run):
        raise otp.Refused("gone")
    monkeypatch.setattr(otp, "publish", boom)
    pb._publish_order_times("x")
    assert lines == ["ORDER TIMES written: 7 trades", "ORDER TIMES not written: Refused: gone"]
    assert [c for c, _t in posts] == ["MANAGER", "PAPER-WB"]


def test_the_backup_holds_every_file_it_needs():
    assert set(pb.ORDER_TIME_FILES) == {"/".join(f) for f in otp.FILES} <= set(pb.FILES)
