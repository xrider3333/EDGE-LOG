"""tools/run_is_series.py - the LB / forward replays cut the tape at the run's OWN end (12-11, #575).

#575: date_to 2026-12-10, but the master it validated on ended 2026-12-04 (data_fp.last_ts); sessions filled in later
(and 12-11 bars) gave the LB replay 242 trades vs the run's 239 and it refused. Pins, with no Firestore and no market
data (engine, master and plan faked): run_end() picks the earliest of the run's ends and the data_fp last bar, the LB
replay of a tape that runs PAST date_to reproduces the run's count, and the forward starts the day after run_end."""
import os
import sys
import types

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import run_is_series as S  # noqa: E402

ET = "US/Eastern"
# one 10:00 ET bar per weekday, 2025-07-01 .. 2026-12-11 (past every date_to below)
TAPE = pd.date_range("2025-07-01", "2026-12-11", freq="B", tz=ET) + pd.Timedelta(hours=10)


def _ts(day):
    return int(pd.Timestamp(day + " 15:59", tz=ET).timestamp())


def _doc(date_to="2026-12-10", fp_last=None, n=None):
    lb0 = "2025-08-10"
    end = min(date_to, fp_last or date_to)
    if n is None:     # the run's lockbox = one +1 trade per weekday entered lb0..end (what the run saw)
        n = int(((TAPE >= pd.Timestamp(lb0, tz=ET)) & (TAPE < pd.Timestamp(end, tz=ET) + pd.Timedelta(days=1))).sum())
    d = {"id": 575, "date_to": date_to, "multiplier": 20.0, "best_params": {"x": 1},
         "validate": {"windows": {"optimize": ["2025-07-01", "2025-08-09"], "lockbox": [lb0, date_to],
                                  "cut_rule": "calendar"},
                      "gate_bakeoff": {"lockbox_from": lb0,
                                       "ungated_lockbox": {"num_trades": n, "total_pnl": float(n)}}}}
    if fp_last:
        d["data_fp"] = {"last_ts": _ts(fp_last), "date_to": date_to}
    return d


def _fake_engine(monkeypatch):
    import augur_engine.data as D
    import augur_engine.engine as E
    import augur_engine.strategies as ST
    from tools import backfill_wf_oos as B

    def cut(date_from, date_to):
        ix = TAPE
        if date_from:
            ix = ix[ix >= pd.Timestamp(date_from, tz=ET)]
        if date_to:
            ix = ix[ix < pd.Timestamp(date_to, tz=ET) + pd.Timedelta(days=1)]
        return ix

    def lma(master, date_from=None, date_to=None):
        ix = cut(date_from, date_to)
        return {"index": ix, "close": [1.0] * len(ix)}

    def rb(strategy, date_from=None, date_to=None, return_trades=False, **k):
        ix = cut(date_from, date_to)      # one trade per bar, exits the next bar (the last one exits on itself)
        return {"trades": [(i, min(i + 1, len(ix) - 1), 1.0) for i in range(len(ix))]}

    monkeypatch.setattr(D, "find_master", lambda *a: {"filename": "NOADJ_NQ_1m_RTH.csv"})
    monkeypatch.setattr(D, "load_master_arrays", lma)
    monkeypatch.setattr(E, "run_backtest", rb)
    monkeypatch.setattr(ST, "load_strategy", lambda name: types.SimpleNamespace())
    monkeypatch.setattr(B, "rebuild_plan", lambda doc: ({"strategy": "X.py", "instrument": "NQ", "timeframe": "1m",
                                                         "session": "rth", "source": "db_noadj_rth", "cost_pts": 0.0,
                                                         "date_from": "2025-07-01", "date_to": "2025-08-09"}, None))
    monkeypatch.setattr(S.T, "candidate_tapes", lambda master, explicit=None: [("today", "NOADJ_NQ_1m_RTH.csv")])


def test_run_end_earliest_of_ends_and_data_fp():
    assert S.run_end({"date_to": "2026-12-10"}) == "2026-12-10"
    assert S.run_end({"date_to": "2026-12-10", "date_to_pinned": "2026-12-09"}) == "2026-12-09"
    assert S.run_end({"validate": {"windows": {"lockbox": ["2025-08-10", "2026-12-08"]}}}) == "2026-12-08"
    # #575: the tape the run loaded ended 2026-12-04 15:59 ET
    assert S.run_end({"date_to": "2026-12-10", "data_fp": {"last_ts": 1796417940}}) == "2026-12-04"
    # a data_fp past date_to never widens it
    assert S.run_end({"date_to": "2026-12-03", "data_fp": {"last_ts": 1796417940}}) == "2026-12-03"
    # ETH: a bar at/after 18:00 ET belongs to the next session
    assert S.run_end({"data_fp": {"last_ts": int(pd.Timestamp("2026-12-03 18:30", tz=ET).timestamp())}},
                     eth=True) == "2026-12-04"
    assert S.run_end({}) is None


def test_lb_tape_past_date_to_reproduces(monkeypatch):
    _fake_engine(monkeypatch)
    doc = _doc("2026-12-10")
    s = S.build_lb(doc, lambda *a: None)
    assert s["verify"]["trades"] == doc["validate"]["gate_bakeoff"]["ungated_lockbox"]["num_trades"]
    assert s["run_end"] == "2026-12-10" and max(s["trades"]["d"]) <= "2026-12-10"


def test_lb_cut_at_data_fp_when_the_run_saw_less(monkeypatch):
    _fake_engine(monkeypatch)
    doc = _doc("2026-12-10", fp_last="2026-12-04")       # 239-vs-242 shape: tape filled in after the validate
    s = S.build_lb(doc, lambda *a: None)
    assert s["run_end"] == "2026-12-04" and max(s["trades"]["d"]) <= "2026-12-04"
    # without the data_fp cut the same tape does not reproduce, and the refusal logic still stands
    bad = _doc("2026-12-10", n=doc["validate"]["gate_bakeoff"]["ungated_lockbox"]["num_trades"])
    try:
        S.build_lb(bad, lambda *a: None)
        raise AssertionError("expected a refusal")
    except S.T.Refused as e:
        assert "no tape reproduces the LB figure" in str(e)


def test_fwd_starts_the_day_after_run_end(monkeypatch):
    _fake_engine(monkeypatch)
    doc = _doc("2026-12-10", fp_last="2026-12-04")
    s = S.build_fwd(doc, lambda *a: None)
    assert s["stretch"] == "fwd" and s["run_end"] == "2026-12-04"
    # forward = trades entered from 12-07 (not 12-11 = date_to + 1); the 12-10 and 12-11 trades exit on the tape's
    #   last bar, so they count as still open
    ent = sorted(pd.Timestamp(e, unit="s", tz="UTC").tz_convert(ET).strftime("%Y-%m-%d") for e in s["trades"]["e"])
    assert ent == ["2026-12-07", "2026-12-08", "2026-12-09"]
    assert s["open_left_out"] == 2 and s["window"]["first_day"] == "2026-12-05"


def test_the_list_is_named_after_the_day_filter(monkeypatch):
    """Rule (g) takes out trades entered on the first lockbox day (12-24 review): the id is the one of the trades left,
    the same tools/sizing_sweep.py works out from the saved list, or the run page calls a right size table out of date."""
    from augur_engine.risk_sizing import trades_id
    _fake_engine(monkeypatch)
    d = _doc()
    lb = S.build_lb(d, log=lambda *a: None)
    assert lb["trades_id"] == trades_id(lb["trades"])
    n = lb["n_trades"]
    d["validate"]["windows"]["lockbox"][0] = d["validate"]["gate_bakeoff"]["lockbox_from"] = "2025-08-11"      # a Monday
    lb = S.build_lb(d, log=lambda *a: None)
    assert lb["window"]["entered_before_dropped"] == 1 and lb["n_trades"] == n - 1
    assert lb["trades_id"] == trades_id(lb["trades"])
    fwd = S.build_fwd(_doc("2026-12-04"), log=lambda *a: None)
    assert fwd["n_trades"] and fwd["trades_id"] == trades_id(fwd["trades"])


@pytest.mark.parametrize("name", ["trade_sizes", "sizes"])
@pytest.mark.parametrize("where", ["always", "only with return_levels"])
def test_a_files_own_size_reaches_the_list_under_either_name(monkeypatch, name, where):
    """#556's file (ENGUQ_1M_ETH_VS_1_0) calls its size `sizes`; the lists showed 1 contract on every trade (12-27)."""
    import augur_engine.engine as E
    _fake_engine(monkeypatch)
    plain = E.run_backtest

    def sized(*a, **k):
        r = plain(*a, **k)
        r[name] = [0.25 + 0.5 * (i % 3) for i in range(len(r["trades"]))]
        return r
    if where == "always":
        monkeypatch.setattr(E, "run_backtest", sized)
    else:
        monkeypatch.setattr(S.T, "_wants_levels", lambda mod: True)
        monkeypatch.setattr(S.T, "planned", lambda mod, fa, bp: {})
        monkeypatch.setattr(S.T, "_evaluator", lambda *a: (lambda i, n, params, keep_trades=True: {      # the same trades
            "trades": [(k, min(k + 1, n - 1), 1.0) for k in range(n)], name: [0.25 + 0.5 * (k % 3) for k in range(n)]}))
        monkeypatch.setattr(S.T, "stop_basis", lambda *a, **k: None)
    want = [0.25 + 0.5 * (i % 3) for i in range(len(TAPE))]
    at = {int(t.timestamp()): z for t, z in zip(TAPE, want)}
    for s in (S.build_lb(_doc(), lambda *a: None), S.build_fwd(_doc("2026-12-04"), lambda *a: None)):
        assert s["trades"]["z"] and s["trades"]["z"] == [at[e] for e in s["trades"]["e"]]


@pytest.mark.parametrize("name", ["trade_sizes", "sizes"])
def test_a_files_own_size_reaches_the_walk_forward_list(name):
    raw = [({"te_s": 0, "te_e": 5, "fold": 1}, {"trades": [(0, 1, 1.0, 1), (2, 3, -1.0, 1)], name: [0.25, 4.0]})]
    trades, _ = S.T._trades_from(raw, TAPE, False, False)
    assert [t["z"] for t in trades] == [0.25, 4.0]


def test_file_sizes_keeps_the_usual_name_first():
    assert S.T.file_sizes({"trade_sizes": [2.0], "sizes": [3.0]}) == [2.0]
    assert S.T.file_sizes({"trade_sizes": [], "sizes": [3.0]}) == []
    assert S.T.file_sizes({}) is None and S.T.file_sizes(None) is None
