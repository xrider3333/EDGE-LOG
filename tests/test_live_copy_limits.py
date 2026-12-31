"""The real-money copy's loss limits (board 460): 25 a day, 40 a week, 60 in total. No network."""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from test_qqq_exec_live_stops import _FakeAdapter  # noqa: F401  (sets sys.path)

from api import live_copy as lc
from api import qqq_exec as qe

NY = ZoneInfo("America/New_York")
WED = datetime(2026, 11, 18, 11, 0, tzinfo=NY)
CFG = {"shares": {"ORB": 1}, "broker_open_resend_window_min": 1, **lc.LIMITS,
       "live": {"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "daily_loss_pct": 0, "weekly_loss_pct": 0}}
NOOP = lambda *a, **k: None  # noqa: E731


def test_only_the_owners_three_figures_start(monkeypatch):
    assert lc.size_refusals(CFG) == []
    for k in lc.LIMITS:
        for bad in (None, 0, 400, True):
            assert lc.size_refusals(dict(CFG, **{k: bad})), (k, bad)
    for k in ("daily_loss_pct", "weekly_loss_pct"):
        for bad in (None, 2.0, False):
            assert lc.size_refusals(dict(CFG, live=dict(CFG["live"], **{k: bad}))), (k, bad)


def test_the_file_as_written_in_the_guide_starts_and_keeps_the_dollars(tmp_path, monkeypatch):
    text = open(os.path.join(os.path.dirname(lc.__file__), "..", "docs", "REAL_MONEY_COPY.md"), encoding="utf-8").read()
    raw = json.loads(text.split("```json")[1].split("```")[0])
    p = tmp_path / "config.json"
    p.write_text(json.dumps(raw))
    monkeypatch.setattr(qe, "CONFIG_PATH", str(p))
    cfg = qe.load_config(log=NOOP)
    assert lc.size_refusals(cfg) == []
    state = {"equity": {"first_net_liq_today": 5000.0, "net_liq": 5000.0, "day": WED.strftime("%Y-%m-%d")}}
    monkeypatch.setattr(qe, "_broker_is_live", lambda log=print: True)
    assert qe._daily_loss_limit(cfg, state, log=NOOP) == 25


def _rows(path, *trades):
    """(day, entry, exit) long round trips of 1 share."""
    with open(path, "w", encoding="utf-8") as f:
        f.write("ts_et,leg,intent,side,shares,mode,ok,shadow_px,broker_fill_px\n")
        for day, a, b in trades:
            f.write(f"{day} 10:00:00,ORB,OPEN,BUY,1,LIVE,True,{a},{a}\n{day} 10:30:00,ORB,CLOSE,SELL,1,LIVE,True,{b},{b}\n")


@pytest.mark.parametrize("trades,stop", [
    ([("2026-11-16", 600, 580), ("2026-11-17", 600, 581)], None),                                # -39 this week
    ([("2026-11-16", 600, 580), ("2026-11-17", 600, 580)], "weekly"),                            # -40
    ([("2026-11-04", 600, 570), ("2026-11-11", 600, 580), ("2026-11-17", 600, 591)], None),      # -59 in all
    ([("2026-11-04", 600, 570), ("2026-11-11", 600, 580), ("2026-11-17", 600, 590)], "since_arm")])
def test_week_and_total_and_a_new_arm_file_resets_nothing(tmp_path, monkeypatch, trades, stop):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")
    arm = tmp_path / "ARM_LIVE"
    arm.write_text("")                                           # made just now, after every trade
    _rows(tmp_path / "broker_orders.csv", *trades)
    monkeypatch.setattr(qe, "BROKER_ORDERS_CSV", str(tmp_path / "broker_orders.csv"))
    monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "_get_broker_adapter", lambda log=print: _FakeAdapter(arm=str(arm)))
    monkeypatch.setattr(qe, "_say", lambda *a, **k: True)
    closed = []
    monkeypatch.setattr(qe, "_close_all", lambda st, cfg, why, *a, **k: closed.append(k["legs"]))
    state = {"legs": {"ORB": {"leg": "ORB", "shares_remaining": 1}}, "events": []}
    assert qe._check_loss_stops(state, CFG, WED, None, None, log=NOOP) == stop
    assert closed == ([["ORB"]] if stop else []) and qe._loss_stop_halted(CFG) == bool(stop)
