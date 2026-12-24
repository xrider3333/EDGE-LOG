"""Strategy 23 live signal (api/eodrev_live.py): picks must equal the plugin's on the pinned panel,
using only what is known at 15:20, and the hand-off file must hold the agreed fields."""
import importlib.util
import json
import os

import numpy as np
import pandas as pd
import pytest

from api import eodrev_live as L

PINNED = r"C:/EdgeLog/alpaca_cache/eodrev_panel/eodrev_u100_panel_v1.npz"
HAVE = os.path.exists(PINNED)
P511 = L.PARAMS


def _plugin():
    path = os.path.join(L.ROOT, "augur_strategies", "MISC_EODREV_1_2.py")
    spec = importlib.util.spec_from_file_location("eodrev12", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _plugin_picks(m, p, prm):
    """The plugin's own L / W selection (its _daily_pnl lines), every day."""
    names = p["names"]; s0 = p["s0"]; spy = s0["SPY"]; rp = p["rp"]
    ok = p["member"] & (rp >= float(prm["min_price"]))
    rev = -(s0[names] - m._beta(p, int(prm["beta_len"])).mul(spy, axis=0))
    score = (rev.where(ok).rank(axis=1, pct=True)
             + float(prm["period_wt"]) * m._habit(p, int(prm["period_len"]), prm["min_price"]).where(ok).rank(axis=1, pct=True)).where(ok)
    r = score.rank(axis=1, ascending=False); n = score.notna().sum(axis=1); k = int(prm["k"])
    return score, (r <= k), (r > n.values[:, None] - k), n


@pytest.mark.skipif(not HAVE, reason="pinned panel not on this machine")
def test_picks_match_plugin_on_pinned_panel():
    m = _plugin(); p = m._panel()
    z = dict(np.load(PINNED, allow_pickle=False))
    score, Lm, Wm, n = _plugin_picks(m, p, P511)
    days = [d for d in p["days"] if n.loc[d] >= 4 * P511["k"]]
    rng = np.random.default_rng(23)
    sample = sorted(rng.choice(days[200:], size=60, replace=False).tolist()) + [days[-1]]
    for d in sample:
        row, nn = L.score_day(z, int(d))
        assert nn == int(n.loc[d]), d
        lo, sh = L.picks(row, P511["k"])
        assert set(lo.index) == set(Lm.columns[Lm.loc[d].values]), d
        assert set(sh.index) == set(Wm.columns[Wm.loc[d].values]), d


@pytest.mark.skipif(not HAVE, reason="pinned panel not on this machine")
def test_after_1520_fields_cannot_move_the_picks():
    z = dict(np.load(PINNED, allow_pickle=False))
    d = int(z["dates"][-30])
    i = int(np.flatnonzero(z["dates"] == d)[0])
    z2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in z.items()}
    for key in ("pe", "c10", "dc", "raw"):
        z2[key][i] = z2[key][i] * 1.37           # scramble everything known only after 15:20
    a, _ = L.score_day(z, d); b, _ = L.score_day(z2, d)
    pd.testing.assert_series_equal(a, b)


@pytest.mark.skipif(not HAVE, reason="pinned panel not on this machine")
def test_live_row_equals_replay_row():
    z = dict(np.load(PINNED, allow_pickle=False))
    d = int(z["dates"][-5]); i = int(np.flatnonzero(z["dates"] == d)[0])
    names = [str(x) for x in z["names"]]
    ps_today = {s: float(v) for s, v in zip(names, z["ps"][i]) if np.isfinite(v)}
    cut = {k: (v[:i] if k not in ("names",) else v) for k, v in z.items()}
    mem = [s for s, v in zip(names, z["member"][i]) if v]
    a, _ = L.score_day(z, d)
    b, _ = L.score_day(cut, d, ps_today=ps_today, member_today=mem)
    pd.testing.assert_series_equal(a, b)


@pytest.mark.skipif(not HAVE, reason="pinned panel not on this machine")
def test_signal_file_fields(tmp_path):
    z = dict(np.load(PINNED, allow_pickle=False))
    d = int(z["dates"][-5])
    sig = L.build_signal(z, d, panel_sha="x", written_et="replay")
    for key in ("date", "asof_et", "written_et", "strategy", "run", "status", "reason", "k", "long", "short",
                "universe_n", "scored_n", "panel_date", "panel_sha", "params"):
        assert key in sig
    assert sig["status"] == "OK" and len(sig["long"]) == 3 and len(sig["short"]) == 3
    assert not set(x["sym"] for x in sig["long"]) & set(x["sym"] for x in sig["short"])
    for x in sig["long"] + sig["short"]:
        assert set(x) == {"sym", "px", "score", "exch"} and x["px"] > 0
    assert sig["panel_date"] < sig["date"]
    f = tmp_path / "s.json"; L._write_atomic(str(f), sig)
    assert json.load(open(f))["run"] == 511


def test_skip_reason_is_a_skip():
    z = {"dates": np.array([20260102, 20260105]), "names": np.array(["AAA", "SPY"]),
         "ps": np.ones((2, 2)), "pe": np.ones((2, 2)), "c10": np.ones((2, 2)), "dc": np.ones((2, 2)),
         "raw": np.ones((2, 2)), "member": np.ones((2, 2), bool)}
    sig = L.build_signal(z, 20260106, status_reason="no SPY 15:10-15:19 bars", written_et="t")
    assert sig["status"] == "SKIP" and sig["long"] == [] and sig["panel_date"] == "2026-01-05"


def test_missed_split_is_rescaled():
    days = pd.Index([20260610, 20260611, 20260612, 20260615])
    cols = ["KLAC", "SPY"]
    pre = pd.DataFrame({"KLAC": [2135.0, 2411.0, 254.5, 256.4], "SPY": [600, 601, 602, 603.0]}, index=days)
    ps, pe, c10, dc = (pre.copy() for _ in range(4))
    ps2, pe2, c102, dc2 = L.fix_missed_splits(ps, pe, c10, dc, ["KLAC"], log=lambda *_: None)
    assert dc2.loc[20260611, "KLAC"] == pytest.approx(241.1)
    assert dc2.loc[20260612, "KLAC"] == 254.5 and dc2["SPY"].equals(pre["SPY"])


def test_real_crash_is_not_a_split():
    days = pd.Index([1, 2])
    df = pd.DataFrame({"X": [100.0, 70.0]}, index=days)
    out = L.fix_missed_splits(df, df, df, df, ["X"], log=lambda *_: None)[3]
    assert out.loc[1, "X"] == 100.0          # a -30 pct day is below the 40 pct trigger: untouched


# ── 2026-12-24: a new year without its own name list ─────────────────────────────────────────
def _fake_alpaca(monkeypatch, first="2026-08-03"):
    """Synthetic daily and 15:10 / 15:30 / 15:50 bars for every weekday since `first`."""
    def series(sym, days):
        rng = np.random.default_rng(sum(map(ord, sym)))
        return 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days))))

    def daily(symbols, timeframe, start, end, feed="sip", adjustment="split", keys=None, chunk=25):
        days = pd.bdate_range(first, pd.Timestamp(end).tz_convert(L.NY).date() - pd.Timedelta(days=1))
        t = [d.tz_localize(L.NY).tz_convert("UTC").isoformat() for d in days]
        return {s: pd.DataFrame({"t": t, "c": series(s, days)}) for s in symbols}

    def window(symbols, days, keys=None, log=print, threads=3):
        out = {}
        for s in symbols:
            c = series(s, days); rows = []
            for d, px in zip(days, c):
                for m, f in ((910, .999), (930, 1.0), (950, 1.001)):
                    t = pd.Timestamp(str(d)).tz_localize(L.NY) + pd.Timedelta(minutes=m)
                    rows.append((t.tz_convert("UTC").isoformat(), px * f, px * f))
            out[s] = pd.DataFrame(rows, columns=["t", "o", "c"])
        return out
    monkeypatch.setattr(L, "fetch_bars", daily)
    monkeypatch.setattr(L, "window_bars", window)


def _lists_on_disk(monkeypatch, tmp_path, live=None):
    pinned = {"2025": ["N%02d" % i for i in range(20)], "2026": ["N%02d" % i for i in range(5, 25)]}
    (tmp_path / "p.json").write_text(json.dumps(pinned))
    if live is not None:
        (tmp_path / "l.json").write_text(live if isinstance(live, str) else json.dumps(live))
    monkeypatch.setattr(L, "UNIVERSE_JSON", str(tmp_path / "p.json"))
    monkeypatch.setattr(L, "UNIVERSE_LIVE_JSON", str(tmp_path / "l.json"))
    return pinned


def _refresh(monkeypatch, tmp_path, today):
    import datetime as dt
    _fake_alpaca(monkeypatch)
    said = []
    L.refresh_panel(str(tmp_path / "panel.npz"), 420, today=dt.date.fromisoformat(today), keys=("k", "s"), log=said.append)
    z = dict(np.load(tmp_path / "panel.npz", allow_pickle=False))
    mem = pd.DataFrame(z["member"], index=z["dates"], columns=[str(x) for x in z["names"]])
    return z, mem, said


def test_a_year_without_a_list_keeps_its_members(monkeypatch, tmp_path):
    pinned = _lists_on_disk(monkeypatch, tmp_path)
    z, mem, said = _refresh(monkeypatch, tmp_path, "2027-02-10")
    new, old = mem[mem.index >= 20270101], mem[mem.index < 20270101]
    assert len(new) > 20 and len(old) > 80
    for rows in (new, old):
        assert all(sorted(rows.columns[r.values]) == sorted(pinned["2026"]) for _, r in rows.iterrows())
    assert any("NO NAME LIST FOR 2027" in s for s in said)
    _, n = L.score_day(z, 20270210, ps_today={s: 100.0 for s in mem.columns}, params=dict(P511, min_price=1))
    assert n == 20                                       # before the fix: 0 from the 16th session of the year on


def test_the_years_own_live_list_is_used_and_2026_stays(monkeypatch, tmp_path):
    names27 = ["N%02d" % i for i in range(10, 25)] + ["Q%02d" % i for i in range(85)]
    pinned = _lists_on_disk(monkeypatch, tmp_path, {"2027": names27, "2026": ["ZZ"] * 100, "_made": {"2027": {"final": True}}})
    z, mem, said = _refresh(monkeypatch, tmp_path, "2027-02-10")
    assert sorted(mem.columns[mem.loc[20270208].values]) == sorted(names27)
    assert sorted(mem.columns[mem.loc[20261230].values]) == sorted(pinned["2026"])
    assert L.universe_for(2027) == names27 and L.universe_for(2028) == names27
    assert not any("NO NAME LIST" in s for s in said)


@pytest.mark.parametrize("bad", ["", "{", "[]", '{"2027": ["A"]}', '{"2027": null}'])
def test_a_bad_live_file_never_stops_the_signal(monkeypatch, tmp_path, bad):
    pinned = _lists_on_disk(monkeypatch, tmp_path, bad)
    assert L.universe_for(2027) == pinned["2026"] and L.list_info(2027) == (2026, True)


@pytest.mark.parametrize("made", ["x", True, None, {}, {"2027": "x"}, {"2027": True}, {"2027": {}}])
def test_a_bad_mark_never_stops_the_signal(monkeypatch, tmp_path, made):
    """A sound list with a broken 'made' mark: the list is used and counts as not final."""
    names = ["Q%02d" % i for i in range(100)]
    _lists_on_disk(monkeypatch, tmp_path, {"2027": names, "_made": made})
    assert L.universe_for(2027) == names and L.list_info(2027) == (2027, False)


def test_before_the_new_year_nothing_changes(monkeypatch, tmp_path):
    """Same panel in December 2026 whether a 2027 list is there or not."""
    _lists_on_disk(monkeypatch, tmp_path)
    a, _, _ = _refresh(monkeypatch, tmp_path, "2026-12-23")
    _lists_on_disk(monkeypatch, tmp_path, {"2027": ["Q%02d" % i for i in range(100)]})
    b, _, _ = _refresh(monkeypatch, tmp_path, "2026-12-23")
    assert sorted(a) == sorted(b) and all(np.array_equal(a[k], b[k], equal_nan=a[k].dtype.kind == "f") for k in a)


def test_the_real_live_list_is_sound():
    if not os.path.exists(L.UNIVERSE_LIVE_JSON):
        pytest.skip("no live list yet")
    pinned = json.load(open(L.UNIVERSE_JSON, encoding="utf-8")); live = json.load(open(L.UNIVERSE_LIVE_JSON, encoding="utf-8"))
    ex = json.load(open(L.EXCHANGES_JSON, encoding="utf-8"))
    for y, names in live.items():
        if y.isdigit():
            assert y not in pinned and len(names) == len(set(names)) == 100
            assert not [s for s in names if s not in ex] and "SPY" not in names


def test_the_list_rule():
    from tools import eodrev_universe_year as E
    d = pd.bdate_range("2026-01-02", periods=210)
    f = lambda s, c, v, n=210: pd.DataFrame({"symbol": s, "date": d[:n], "c": c, "v": v})
    x = pd.concat([f("BIG", 50.0, 1000), f("MID", 20.0, 1000), f("CHEAP", 9.0, 9_000_000), f("NEW", 90.0, 9_000_000, 199),
                   f("SPIKE", 10.0, [9_000_000] * 100 + [1] * 110)])
    assert list(E.rank_year(x, 2026).index) == ["BIG", "MID", "SPIKE"]
    assert list(E.rank_year(x, 2026, n=1).index) == ["BIG"] and not len(E.rank_year(x, 2025))


def test_the_last_panel_of_december_already_holds_januarys_names(monkeypatch, tmp_path):
    """Review 12-24: a panel built 12-31 lacked 17 of 100 names on 01-04, with status OK. The extra columns must not
    move one 2026 score."""
    _lists_on_disk(monkeypatch, tmp_path)
    a, _, _ = _refresh(monkeypatch, tmp_path, "2026-12-31")
    names27 = ["Q%02d" % i for i in range(100)]
    _lists_on_disk(monkeypatch, tmp_path, {"2027": names27})
    b, mem, _ = _refresh(monkeypatch, tmp_path, "2026-12-31")
    assert set(names27) <= {str(x) for x in b["names"]} and not mem[names27].any().any()
    px = {str(s): 100.0 + i % 7 for i, s in enumerate(a["names"])}
    p = dict(P511, min_price=1)
    ra, na = L.score_day(a, 20261231, ps_today=px, params=p)
    rb, nb = L.score_day(b, 20261231, ps_today=dict(px, **{s: 101.0 for s in names27}), params=p)
    assert na == nb == 20 and ra.dropna().equals(rb.dropna()[ra.dropna().index])


def _signal(monkeypatch, tmp_path, names27, day="2027-01-04", panel_day="2026-12-31"):
    """cmd_signal on the PC, with a panel built before the list for the new year arrived."""
    from types import SimpleNamespace
    _lists_on_disk(monkeypatch, tmp_path)
    _refresh(monkeypatch, tmp_path, panel_day)
    _lists_on_disk(monkeypatch, tmp_path, {"2027": names27, "_made": {"2027": {"final": False}}})
    monkeypatch.setattr(L, "live_prices_1520", lambda syms, d: {s: 100.0 for s in syms})
    monkeypatch.setattr(L, "PARAMS", dict(L.PARAMS, min_price=1))
    out = tmp_path / "out"
    L.cmd_signal(SimpleNamespace(wait_until=None, replay=False, day=day, out_dir=str(out), panel=str(tmp_path / "panel.npz"),
                                 force=True, skip_stale_check=True, on_box=False))
    return sorted(os.listdir(out)), json.load(open(out / sorted(os.listdir(out))[0]))


def test_a_list_newer_than_the_panel_holds_the_pc_file_back(monkeypatch, tmp_path):
    files, sig = _signal(monkeypatch, tmp_path, ["N%02d" % i for i in range(5, 25)] + ["Q%02d" % i for i in range(80)])
    assert files == ["signal_2027-01-04.own_data_skip.json"]
    assert sig["status"] == "SKIP" and sig["reason"].startswith("stale panel: 80 of the year's names")


def test_the_signal_says_which_list_it_used(monkeypatch, tmp_path):
    _lists_on_disk(monkeypatch, tmp_path, {"2027": ["Q%02d" % i for i in range(100)], "_made": {"2027": {"final": False}}})
    assert L.list_info(2026) == (2026, True) and L.list_info(2027) == (2027, False) and L.list_info(2028) == (2027, False)
    (tmp_path / "l.json").unlink()
    assert L.list_info(2027) == (2026, True)


def test_names_with_missing_sessions_are_found():
    from tools import eodrev_universe_year as E
    T = pd.Timestamp
    row = lambda s, days: pd.DataFrame({"symbol": s, "date": [T(d) for d in days], "c": 1.0, "v": 1})
    x = pd.concat([row("FULL", ["2026-12-22", "2026-12-23", "2026-12-24"]), row("GAP", ["2026-12-22", "2026-12-24"]),
                   row("GONE", ["2026-12-22"])])
    assert E.lacking(x, ["FULL", "GAP", "GONE"], T("2026-12-22"), T("2026-12-26")) == {"GAP": 1, "GONE": 2}
