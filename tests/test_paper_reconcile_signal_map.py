"""Tests for api/paper_reconcile.py's signal-name -> leg mapping.

ROLL_AUDIT.md ("Urgent (live/paper)" item 7, (V)) found that the reconcile mapped every
NT8 'EQ' fill to ENGUQ_ER, although EdgeLogENGUQ1m has run the #335 (R2) settings since
2026-09-08 (commit f484c0e). That made every EQ fill from 09-08 on land in ENGUQ_ER's
live_only bucket while ENGUQ_335's matching shadow trades sat in shadow_only -- a real
fill and a real shadow trade, permanently reported as two divergences instead of one
match. These tests pin the fix: EQ resolves by date, NZ and ORB stay fixed.
"""
from datetime import date

from api import paper_reconcile as PR


def test_eq_before_switch_maps_to_enguq_er():
    assert PR.leg_from_signal("EQ", trade_date=date(2026, 9, 7)) == "ENGUQ_ER"
    # String dates (as gate_audit's date_et arrives) work the same way.
    assert PR.leg_from_signal("EQL2", trade_date="2026-08-21") == "ENGUQ_ER"


def test_eq_on_and_after_switch_maps_to_enguq_335():
    assert PR.leg_from_signal("EQ", trade_date=date(2026, 9, 8)) == "ENGUQ_335"
    assert PR.leg_from_signal("EQ", trade_date=date(2026, 9, 16)) == "ENGUQ_335"
    assert PR.leg_from_signal("EQ", trade_date="2026-09-16") == "ENGUQ_335"


def test_eq_with_no_date_defaults_to_current_leg():
    # A caller that cannot supply a date (there should be none left in this file) still
    # gets today's leg rather than the retired one or None.
    assert PR.leg_from_signal("EQ", trade_date=None) == "ENGUQ_335"
    assert PR.leg_from_signal("EQ") == "ENGUQ_335"


def test_nz_and_orb_are_unchanged_and_not_date_dependent():
    assert PR.leg_from_signal("NZ", trade_date=date(2020, 1, 1)) == "NOISE_H_RF"
    assert PR.leg_from_signal("NZL1", trade_date=date(2026, 9, 20)) == "NOISE_H_RF"
    assert PR.leg_from_signal("ORB", trade_date=date(2020, 1, 1)) == "ORB"
    assert PR.leg_from_signal("ORBR6", trade_date=date(2026, 9, 20)) == "ORB"


def test_eq_no_longer_a_static_signal_prefix_entry():
    # EQ is resolved specially in _map_signal; it must not also sit in the static table,
    # or a future edit to SIGNAL_PREFIX could silently override the date-aware branch.
    assert "EQ" not in PR.SIGNAL_PREFIX


def test_unknown_signal_returns_none():
    assert PR.leg_from_signal("", trade_date=date(2026, 9, 16)) is None
    assert PR.leg_from_signal(None, trade_date=date(2026, 9, 16)) is None
    assert PR.leg_from_signal("XYZ", trade_date=date(2026, 9, 16)) is None


def test_match_day_attributes_post_switch_eq_fill_to_enguq_335():
    """End-to-end: match_day must not leave a real EQ fill/shadow pair split across
    ENGUQ_ER (live_only) and ENGUQ_335 (shadow_only) for a post-09-08 date."""
    shadow_by_leg = {
        "ENGUQ_335": [{"entryIso": "2026-09-16T05:44:00-04:00", "side": 1,
                        "pnl_usd": -2982.64}],
        "ENGUQ_ER": [],
    }
    live_trades = [{"date": "2026-09-16", "entryTime": "05:44", "type": "long",
                     "signal": "EQ", "pnl": -2982.64}]
    rec = PR.match_day(shadow_by_leg, live_trades)
    assert len(rec["legs"]["ENGUQ_335"]["matched"]) == 1
    assert rec["legs"]["ENGUQ_335"]["shadow_only"] == []
    assert rec["legs"]["ENGUQ_ER"]["live_only"] == []
    assert rec["unattributed"] == []


def test_match_day_attributes_pre_switch_eq_fill_to_enguq_er():
    shadow_by_leg = {
        "ENGUQ_335": [],
        "ENGUQ_ER": [{"entryIso": "2026-08-20T09:45:00-04:00", "side": 1,
                       "pnl_usd": 500.0}],
    }
    live_trades = [{"date": "2026-08-20", "entryTime": "09:45", "type": "long",
                     "signal": "EQ", "pnl": 500.0}]
    rec = PR.match_day(shadow_by_leg, live_trades)
    assert len(rec["legs"]["ENGUQ_ER"]["matched"]) == 1
    assert rec["legs"]["ENGUQ_335"]["shadow_only"] == []


def test_only_ninjatrader_legs_are_problems_and_the_gap_is_priced():
    import datetime as _dt
    from api import paper_reconcile as R
    day = _dt.date(2026, 10, 29)
    rec = {"legs": {
        "ENGUQ_335": {"matched": [], "live_only": [],
                      "shadow_only": [{"pnl_usd": -3181.32}]},
        "NOISE_SBS_V90": {"matched": [], "live_only": [], "shadow_only": [{"pnl_usd": -2075.66}]},
        "NOISE_H_RF": {"matched": [], "live_only": [], "shadow_only": []}}}
    v = R.verdict(rec, only_legs=R.nt_legs(day))
    assert v["problems"] == ["ENGUQ_335: 1 expected trade(s) the demo never took"]
    assert round(v["missing_usd"], 2) == -3181.32 and v["ok"] is False
    rec["verdict"] = v
    line = R.push_line(day, rec)
    assert line.startswith("NinjaTrader demo 10-29: missing -$3,181 of book trades.")
    assert R.nt_legs(day) == {"NOISE_H_RF", "ENGUQ_335"}


def test_a_clean_day_pushes_nothing():
    import datetime as _dt
    from api import paper_reconcile as R
    rec = {"legs": {"NOISE_SBS_V90": {"matched": [], "live_only": [], "shadow_only": [{"pnl_usd": 5}]}}}
    rec["verdict"] = R.verdict(rec, only_legs=R.nt_legs(_dt.date(2026, 10, 29)))
    assert R.push_line(_dt.date(2026, 10, 29), rec) is None


def test_n5_n6_map_to_the_keel_legs():
    assert PR.leg_from_signal("N5", trade_date=date(2026, 11, 23)) == "NOISE_555_K12"
    assert PR.leg_from_signal("N5exit", trade_date=date(2026, 11, 23)) == "NOISE_555_K12"
    assert PR.leg_from_signal("N6stop", trade_date=date(2026, 11, 23)) == "NOISE_545_K12"
    assert "N5" in PR.NT_LEG_SIGNALS and "N6" in PR.NT_LEG_SIGNALS


def test_n4_n5_n6_not_live_until_compiled():
    # board 225: not compiled in NT yet, so their book trades are never "the demo never took"
    assert PR.N4_START_DATE == PR.N5_START_DATE == PR.N6_START_DATE == PR.NOT_LIVE
    legs = PR.nt_legs(date(2026, 12, 1))
    assert not {"NOISE_555_K12", "NOISE_545_K12", "NOISE_422"} & legs and "ENGUQ_335" in legs


def test_n5_n6_are_nt_legs_only_from_their_start_date(monkeypatch):
    for k in ("N4", "N5", "N6"):
        monkeypatch.setitem(PR._NT_START, k, "2026-11-23")
    before = PR.nt_legs(date(2026, 11, 20))
    assert "NOISE_555_K12" not in before and "NOISE_545_K12" not in before
    on = PR.nt_legs(date(2026, 11, 23))
    assert {"NOISE_555_K12", "NOISE_545_K12", "NOISE_422"} <= on


def test_board227_open_nt_position_shows_on_its_entry_day(tmp_path):
    from datetime import datetime
    fills = [
        {"dt": datetime(2026, 11, 27, 15, 42, 14), "account": "Sim101", "instrument": "NQ 12-26",
         "action": "BUY", "qty": 1, "price": 26526.5, "signal": "EQ", "_i": 0},
        {"dt": datetime(2026, 11, 27, 18, 0), "account": "Sim101", "instrument": "MNQ 12-26",
         "action": "BUY", "qty": 3, "price": 26784.0, "signal": "NZ", "_i": 1},
        {"dt": datetime(2026, 11, 27, 18, 14), "account": "Sim101", "instrument": "MNQ 12-26",
         "action": "SELL", "qty": 3, "price": 26756.5, "signal": "Exit", "_i": 2},
    ]
    op = PR.open_positions(fills)
    assert len(op) == 1 and op[0]["instrument"] == "NQ 12-26" and op[0]["side"] == "LONG"
    assert op[0]["date"] == "2026-11-27" and op[0]["entry_price"] == 26526.5


def test_a_stock_holiday_is_no_gap_unless_the_demo_traded(monkeypatch):
    from datetime import date, datetime, timezone
    from api import nt_sync, paper, paper_reconcile as PR
    leg = sorted(PR.nt_legs(date(2026, 11, 27)))[0]
    report = {"legs": {leg: {"_trades": [{"side": "LONG", "entryIso": "2026-11-26T09:50:00-05:00", "entry": 1.0,
                                          "exit": 2.0, "pnl": 40.0}]}}}
    demo = []
    monkeypatch.setattr(nt_sync, "parse_fills", lambda p: [])
    monkeypatch.setattr(nt_sync, "build_trades", lambda f: list(demo))
    assert PR.run(date(2026, 11, 26), report)["verdict"]["ok"] is True
    monkeypatch.setattr(PR, "open_positions", lambda f: [{"date": "2026-11-25", "signal": "EQ", "side": "LONG", "qty": 1}])
    assert PR.run(date(2026, 11, 26), report)["verdict"]["ok"] is False             # a trade was held: NinjaTrader was on
    monkeypatch.setattr(PR, "open_positions", lambda f: [])
    out = datetime(2026, 11, 26, 15, 0, tzinfo=timezone.utc)                        # yesterday's trade closed on the holiday
    monkeypatch.setattr(nt_sync, "parse_fills", lambda p: [{"account": paper.PAPER_LIVE_ACCOUNT, "dt": out}])
    assert PR.run(date(2026, 11, 26), report)["verdict"]["ok"] is False
    monkeypatch.setattr(nt_sync, "parse_fills", lambda p: [])
    assert PR.run(date(2026, 11, 27), report)["verdict"]["ok"] is False             # half day: a session
    demo.append({"date": "2026-11-26", "side": "LONG", "entryIso": "2026-11-26T11:00:00-05:00", "entry": 1.0,
                 "exit": 2.0, "pnl": 1.0, "signal": "??", "instrument": "NQ 12-26", "size": 1})
    assert PR.run(date(2026, 11, 26), report)["verdict"]["ok"] is False             # NinjaTrader ran: compare it all
