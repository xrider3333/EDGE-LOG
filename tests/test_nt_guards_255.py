"""255 (MANAGER 12-04): unreadable /orders never flattens; NT-off position alert; NT_OFF_GAP ledger tag."""
import json

from tools import nt_stranded_guard as G
from tools import nt_off_position_alert as A
from tools import nt_off_gap_tags as T

NOW = 1_800_000_000.0
POS = {"account": "Sim101", "instrument": "NQ 12-26", "side": "Long", "qty": 1, "avg_price": 27685.0}


def test_unreadable_orders_alerts_and_never_flattens():
    state = {G.key_of(POS): {"first": NOW - 3600, "pushed": True}}
    acts, new = G.decide([POS], [], state, NOW, price=27685.0 - 150, price_age=5, orders=None)
    assert not [a for a in acts if a[0] == "flatten"]
    pushes = [a for a in acts if a[0] == "push" and "unreadable" in a[1]]
    assert len(pushes) == 1
    # alerted once: the next poll with the same state says nothing more
    acts2, _ = G.decide([POS], [], new, NOW + 20, price=27685.0 - 150, price_age=5, orders=None)
    assert not [a for a in acts2 if a[0] == "flatten"] and not [a for a in acts2 if "unreadable" in a[1]]


def test_readable_empty_orders_still_flattens_a_naked_position():
    state = {G.key_of(POS): {"first": NOW - 3600, "pushed": True}}
    acts, _ = G.decide([POS], [], state, NOW, price=27685.0 - 150, price_age=5, orders=[])
    assert [a for a in acts if a[0] == "flatten"]


def test_snapshot_roundtrip(tmp_path):
    p = str(tmp_path / "snap.json")
    G.save_snapshot([POS], NOW, p)
    d = A.load(p)
    assert d["positions"] == [POS] and d["saved"] == NOW


def test_nt_off_message():
    t = A.message({"saved": NOW, "positions": [POS]})
    assert t and "has no stop while NT is off" in t[1] and "NQ 12-26" in t[1]
    assert A.message({"saved": NOW, "positions": []}) is None
    assert A.message({}) is None


LOG = """2026-11-25 07:09:56:197|2|4|Session Break (Version 8.1.7.2)
2026-11-25 07:10:44:068|1|32|Order='a0645d7f/Sim101' Name='EQx' New state='Working' Instrument='NQ 12-26' Action='Sell' Limit price=0 Stop price=25824 Quantity=1 Type='Stop Market' Time in force=GTC Oco='' Filled=0 Fill price=0 Error='No error' Native error=''
2026-11-25 07:10:44:159|1|32|Order='a0645d7f/Sim101' Name='EQx' New state='Filled' Instrument='NQ 12-26' Action='Sell' Limit price=0 Stop price=25824 Quantity=1 Type='Stop Market' Time in force=GTC Oco='' Filled=1 Fill price=25450.5 Error='No error' Native error=''
2026-11-25 07:10:44:190|1|8|Execution='0cccb7ae' Instrument='NQ 12-26' Account='Sim101' Exchange=Default Price=25450.5 Quantity=1 Market position=Short Operation=Operation_Add Order='a0645d7f' Time='11/25/2026 07:10:44'
2026-12-03 19:14:13:995|1|32|Order='c771fa4d/Sim101' Name='EQx' New state='Working' Instrument='NQ 12-26' Action='Sell' Limit price=0 Stop price=27542.5 Quantity=1 Type='Stop Market' Time in force=GTC Oco='' Filled=0 Fill price=0 Error='No error' Native error=''
2026-12-03 19:14:14:045|1|32|Order='c771fa4d/Sim101' Name='EQx' New state='Filled' Instrument='NQ 12-26' Action='Sell' Limit price=0 Stop price=27542.5 Quantity=1 Type='Stop Market' Time in force=GTC Oco='' Filled=1 Fill price=27542.25 Error='No error' Native error=''
2026-12-03 19:14:14:062|1|8|Execution='c172027b' Instrument='NQ 12-26' Account='Sim101' Exchange=Default Price=27542.25 Quantity=1 Market position=Short Operation=Operation_Add Order='c771fa4d' Time='12/03/2026 19:14:14'
""".splitlines()


def test_gap_scan_tags_only_the_relaunch_fill():
    found = T.scan(LOG)
    # 12-03 19:14 filled 1 tick through, but mid-session (no Session Break before it) - a normal stop
    assert [r["exec_id"] for r in found] == ["0cccb7ae"]
    r = found[0]
    assert r["stop_price"] == 25824 and r["fill_price"] == 25450.5


def test_merge_never_overwrites():
    found = T.scan(LOG)
    old = {"0cccb7ae": {"tag": "WATCHDOG_ERROR"}}
    new, added = T.merge(old, found)
    assert added == [] and new["0cccb7ae"]["tag"] == "WATCHDOG_ERROR"
    new, added = T.merge({}, found)
    assert added == ["0cccb7ae"] and new["0cccb7ae"]["tag"] == "NT_OFF_GAP"
    json.dumps(new)


SHORT = {"account": "Sim101", "instrument": "MNQ 12-26", "side": "Short", "qty": 3, "avg_price": 27000.0}


def _stop(action, state="Accepted", qty=3, stop=27200.0):
    return {"account": "Sim101", "instrument": "MNQ 12-26", "action": action, "type": "StopMarket",
            "state": state, "qty": qty, "filled": 0, "stop": stop}


def test_read_orders_untrusted_bodies_are_none():
    assert G.read_orders({}) is None                                   # no orders key
    assert G.read_orders({"orders": None}) is None
    assert G.read_orders({"orders": [], "partial": True}) is None      # bridge skipped rows
    assert G.read_orders({"orders": [], "errors": 2}) is None
    assert G.read_orders({"orders": [1], "partial": False, "errors": 0}) == [1]
    assert G.read_orders({"orders": []}) == []                         # old bridge, no flag: readable


def test_short_held_by_buytocover_stop_is_protected():
    assert G.has_working_stop(SHORT, [_stop("BuyToCover")], price=27100.0)
    assert G.has_working_stop(SHORT, [_stop("BuyToCover", state="TriggerPending")], price=27100.0)
    assert not G.has_working_stop(SHORT, [_stop("Sell")], price=27100.0)


def test_stop_held_short_is_never_flattened():
    state = {G.key_of(SHORT): {"first": NOW - 3600, "pushed": True}}
    acts, _ = G.decide([SHORT], [], state, NOW, price=27150.0, price_age=5, orders=[_stop("BuyToCover")])
    assert not [a for a in acts if a[0] == "flatten"]
