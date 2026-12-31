"""tools/defrot_ext_panel.py + the as-if hook of MISC_DEFROT_1_0 (board 472). No network, no file outside tmp_path."""
import datetime as dt
import hashlib
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from augur_engine import load_strategy  # noqa: E402
from tools import defrot_ext_panel as X  # noqa: E402

FILE = "MISC_DEFROT_1_0.py"


def _sessions(start, n):
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def _ts(d, m):
    return int(dt.datetime(d.year, d.month, d.day, m // 60, m % 60, tzinfo=X.NY).timestamp())


def _spy(days, bars=78):
    r = np.random.default_rng(3)
    return {d: {570 + 5 * i: tuple(np.round(600 + r.normal(0, 3, 2), 2)) for i in range(bars)} for d in days}


def _server(days, drop=(), log=None, bars=78):
    """A stand-in for Alpaca: two pages, night bars among them, `drop` = {(session, fund, minute)} without a bar."""
    r = np.random.default_rng(4)
    all_ = {s: [] for s in X.FUNDS}
    for d in days:
        for s in X.FUNDS:
            for m in [480] + [570 + 5 * i for i in range(bars)] + [1000]:
                if (d, s, m) not in drop:
                    o, c = np.round(100 + r.normal(0, 1, 2), 2)
                    t = dt.datetime.fromtimestamp(_ts(d, m), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    all_[s].append(dict(t=t, o=float(o), h=float(max(o, c)), l=float(min(o, c)), c=float(c), v=10))

    def get(p):
        if log is not None:
            log.append(p)
        got = {s: [b for b in v if p["start"] <= b["t"] <= p["end"]] for s, v in all_.items()}
        if not p.get("page_token"):
            return {"bars": {s: v[: len(v) // 2] for s, v in got.items()}, "next_page_token": "x"}
        return {"bars": {s: v[len(v) // 2:] for s, v in got.items()}, "next_page_token": None}
    return get


def _build(tmp_path, spy, get):
    return X.build(out=str(tmp_path / "p_asif.npz"), store=str(tmp_path) + "/days/", spy=spy, get=get, say=lambda *a: None)


def test_only_the_nine_funds_are_asked_and_a_session_once(tmp_path):
    days, log = _sessions("2026-07-01", 6), []
    get = _server(days, log=log)
    spy = _spy(days)
    assert _build(tmp_path, {d: spy[d] for d in days[:5]}, get) == 0
    assert all(p["symbols"].split(",") == X.FUNDS and p["feed"] == "sip" for p in log)
    n = len(log)
    assert _build(tmp_path, {d: spy[d] for d in days[:5]}, get) == 0 and len(log) == n      # nothing new = no request
    assert _build(tmp_path, spy, get) == 0 and len(log) == n + 2
    assert log[-1]["start"][:10] == str(days[5])                                              # only the new session
    z = np.load(tmp_path / "p_asif.npz")
    assert z["dates"].tolist() == [int(d.strftime("%Y%m%d")) for d in days] and z["cl"].shape == (6, 78, 10)
    assert z["o930"][2, 0] == np.float32(spy[days[2]][570][0]) and z["cl"][2, 29, 0] == np.float32(spy[days[2]][715][1])
    assert (z["last"] == 955).all()


def test_a_session_that_is_not_whole_is_not_written_and_leaves_no_hole(tmp_path):
    days = _sessions("2026-07-01", 4)
    drop = {(days[1], "XLP", 715)}
    assert _build(tmp_path, _spy(days), _server(days, drop)) == 1
    assert [f[:8] for f in sorted(os.listdir(tmp_path / "days"))] == [d.strftime("%Y%m%d") for d in days if d != days[1]]
    assert np.load(tmp_path / "p_asif.npz")["dates"].tolist() == [int(days[0].strftime("%Y%m%d"))]
    assert _build(tmp_path, _spy(days), _server(days)) == 0                                   # there later: goes on
    assert len(np.load(tmp_path / "p_asif.npz")["dates"]) == 4


def test_single_bar_without_a_trade_and_half_session(tmp_path):
    d = _sessions("2026-07-01", 1)
    assert _build(tmp_path, _spy(d, 42), _server(d, {(d[0], "XLB", 760)}, bars=42)) == 0
    z = np.load(tmp_path / "p_asif.npz")
    assert np.isnan(z["cl"][0, 38, 9]) and np.isnan(z["cl"][0, 42:]).all() and (z["last"] == 775).all()


def test_a_session_in_the_panel_never_changes(tmp_path):
    days = _sessions("2026-07-01", 3)
    spy = _spy(days)
    assert _build(tmp_path, spy, _server(days)) == 0
    before = (tmp_path / "p_asif.npz").read_bytes()
    spy[days[1]][600] = (1.0, 1.0)
    with pytest.raises(RuntimeError, match="older session differs"):
        _build(tmp_path, spy, _server(days))
    assert (tmp_path / "p_asif.npz").read_bytes() == before


def test_no_answer_keeps_what_is_there(tmp_path):
    days = _sessions("2026-07-01", 3)
    spy = _spy(days)
    _build(tmp_path, {d: spy[d] for d in days[:2]}, _server(days))

    def dead(p):
        raise RuntimeError("HTTP 500")
    assert _build(tmp_path, spy, dead) == 1
    assert len(np.load(tmp_path / "p_asif.npz")["dates"]) == 2


def test_spy_days_reads_the_end_of_the_master(tmp_path):
    f = tmp_path / "spy.csv"
    d0, d1 = dt.date(2026, 6, 30), dt.date(2026, 7, 1)
    rows = ["%d,1,2,0,%s,9" % (_ts(d, m), m) for d in (d0, d1) for m in (540, 570, 575, 960)]
    f.write_text("time,open,high,low,close,volume\n" + "\n".join(rows) + "\n")
    assert X.spy_days(str(f)) == {d1: {570: (1.0, 570.0), 575: (1.0, 575.0)}}
    with pytest.raises(RuntimeError, match="starts after"):
        X.spy_days(str(f), tail=60)


def _panel(path, days, seed, names):
    r = np.random.default_rng(seed)
    n, k = len(days), len(names)
    o = (100 + r.normal(0, 1, (n, k))).astype("float32")
    np.savez(path, dates=np.array([int(d.strftime("%Y%m%d")) for d in days], dtype="int64"), names=np.array(names), o930=o,
             cl=(o[:, None, :] * (1 + r.normal(0, .004, (n, 78, k)))).astype("float32"), last=np.full((n, k), 955, dtype="int16"))


def test_the_hook_adds_only_sessions_after_the_pinned_end(tmp_path, monkeypatch):
    mod = load_strategy(FILE)
    days = _sessions("2025-01-02", 200)
    pin, ext = str(tmp_path / "pin.npz"), str(tmp_path / "ext.npz")
    _panel(pin, days[:150], 1, X.NAMES)
    _panel(ext, days[140:], 2, X.NAMES[::-1])                    # overlaps, and its funds stand in another order
    monkeypatch.setattr(mod, "PANEL_PATH", pin)
    monkeypatch.setattr(mod, "PANEL_SHA256", hashlib.sha256(open(pin, "rb").read()).hexdigest())
    monkeypatch.setattr(mod, "_CACHE", {})
    idx = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(minutes=570 + 5 * i) for d in days for i in range(78)])
    c = 20000 + np.cumsum(np.random.default_rng(5).normal(0, 5, len(idx)))

    def run():
        t = mod.run_backtest(c - 1, c + 2, c - 2, c, index=idx, win=40, basket=2, z_thr=0.5, return_trades=True)["trades"]
        return {idx[x[0]].date(): x for x in t}
    monkeypatch.delenv(mod.PANEL_EXT_ENV, raising=False)
    old = run()
    monkeypatch.setenv(mod.PANEL_EXT_ENV, ext)
    new = run()
    assert max(old) <= days[149] and {d: x for d, x in new.items() if d <= days[149]} == old
    late = {d: x for d, x in new.items() if d > days[149]}
    assert len(late) > 10
    p, e = np.load(pin), np.load(ext)                             # the signal of the newer sessions, worked out another way
    j = [list(e["names"]).index(n) for n in X.NAMES]
    r = np.concatenate([np.log(p["cl"][:, 29].astype(float) / p["o930"].astype(float)),
                        np.log(e["cl"][10:, 29][:, j].astype(float) / e["o930"][10:][:, j].astype(float))])
    y, x = r[:, [1, 2]].mean(1) - r[:, [4, 5]].mean(1), r[:, 0]
    for i in range(150, 200):
        b, a = np.polyfit(x[i - 40:i], y[i - 40:i], 1)
        z = (y[i] - a - b * x[i]) / np.sqrt(((y[i - 40:i] - a - b * x[i - 40:i]) ** 2).sum() / 38)
        assert (late[days[i]][3] if days[i] in late else 0) == (-1 if z >= .5 else 1 if z <= -.5 else 0), days[i]
    monkeypatch.delenv(mod.PANEL_EXT_ENV)
    assert run() == old
    monkeypatch.setenv(mod.PANEL_EXT_ENV, str(tmp_path / "nope.npz"))
    with pytest.raises(RuntimeError, match="does not exist"):
        run()
