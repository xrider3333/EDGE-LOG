"""Board 171 - DD % from peak on every COMPARE row the engine can value.

Pinned here:
  S1  page_size_factor == index.html szRow's _szR, case by case (one / redeploy / equaldd; the lockbox
      and the whole run take the walk-forward factor, else the pre-lockbox one; a missing input is 1).
  S2  a sized holder is valued exactly like the same trades at size x f, read by hand (one direct
      book._mtm_increments call), and its cent check runs on the sized total.
  S3  gate_validate(mtm): every hybrid block whose page factor is not 1 carries dd_sz[mode] with that
      factor; the $ drawdown is the one-lot figure x f; the % moves the way size moves it.
  S4  strip_keys drops dd_sz; sized_store never overwrites and skips a holder that failed its checks.
  S5  KEEL: with keel on, the KEEL row's stretches carry the three keys and nothing old moves.
"""
import json

import numpy as np
import pytest

from augur_engine import stretch_dd as S
from augur_engine import book as B
from augur_engine.drawdowns import four_numbers

from test_stretch_dd import _gate_fixture, _GKW, golden_diff


# ── S1: the page factor ─────────────────────────────────────────────────────────────────────────────
def _blk(n, dd):
    return {"num_trades": n, "max_drawdown": dd, "total_pnl": 1.0}


def test_page_size_factor_mirrors_the_page():
    row = {"wf_rng": _blk(10, -50.0), "pre": _blk(20, -80.0), "lockbox": _blk(5, -10.0),
           "full": _blk(25, -90.0), "is_rng": _blk(10, -40.0), "wf_lb": _blk(15, -60.0)}
    gv = {"ungated_wf": _blk(30, -100.0), "ungated_pre": _blk(50, -120.0),
          "ungated_lockbox": _blk(8, -30.0), "ungated_full": _blk(58, -150.0),
          "ungated_is": _blk(20, -60.0), "ungated_wf_lb": _blk(38, -130.0)}
    f = S.page_size_factor
    assert f(row, gv, "wf", "one") == 1.0
    assert f(row, gv, "wf", "redeploy") == 3.0                       # 30 / 10
    assert f(row, gv, "wf", "equaldd") == 2.0                        # 100 / 50
    assert f(row, gv, "is", "redeploy") == 2.0
    assert f(row, gv, "pre", "equaldd") == 1.5
    assert f(row, gv, "wf_lb", "redeploy") == 38 / 15
    # the lockbox and the whole run never use lockbox hindsight: the WF factor
    assert f(row, gv, "lb", "redeploy") == 3.0 and f(row, gv, "full", "equaldd") == 2.0
    # no WF pair -> the pre-lockbox factor; neither -> the block's own
    r2 = {k: v for k, v in row.items() if k != "wf_rng"}
    assert f(r2, gv, "lb", "redeploy") == 2.5 and f(r2, gv, "full", "equaldd") == 1.5
    r3 = {k: v for k, v in r2.items() if k != "pre"}
    assert f(r3, gv, "lb", "redeploy") == 8 / 5 and f(r3, gv, "lb", "equaldd") == 3.0
    # missing / zero / junk inputs -> 1, as on the page (+v || 0)
    assert f({}, gv, "wf", "redeploy") == 1.0 and f(row, {}, "wf", "equaldd") == 1.0
    assert f({"wf_rng": _blk(0, 0.0)}, gv, "wf", "redeploy") == 1.0
    assert f({"wf_rng": _blk("x", None)}, gv, "wf", "equaldd") == 1.0
    assert f({"wf_rng": _blk(10, float("nan"))}, gv, "wf", "equaldd") == 1.0


# ── S2: a sized holder == the same trades at size f, by hand ──────────────────────────────────────
def test_sized_holder_matches_a_hand_reading_at_size_f():
    from augur_engine.ml_gate import gate_validate
    arrays, trades = _gate_fixture()
    money, _ = S.money_ctx(None, "NQ")
    gv = gate_validate(arrays, trades, **_GKW)
    n = len(trades)
    f = 2.5
    for fac, ok in ((f, True), (f * 1.01, False)):           # a holder whose total is off is refused
        u = gv["ungated_full"]
        h = {"total_pnl": u["total_pnl"] * f, "num_trades": u["num_trades"]}
        ctx = S.gate_ctx(money)
        S.gate_pass(ctx, arrays, trades, n, [(h, None, np.ones(n) * fac, None, None)])
        if not ok:
            assert not any(k in h for k in S.DD_KEYS), h
            assert ctx["report"]["refused"], ctx["report"]
            continue
        days = S.day_stamps(arrays["index"], arrays["meta"])
        inc, mk, _um = B._mtm_increments(days, arrays["close"], [(t, f) for t in trades], 20.0, 1.0)
        grid = np.unique(days)
        ser = np.zeros(len(grid))
        for d, v in inc:
            ser[np.searchsorted(grid, d)] += v
        ref = four_numbers(list(ser), dates=[str(d) for d in grid])
        assert h["dd_usd"] == ref["max_dd"] and h["dd_pct_peak"] == ref["dd_pct_peak"]
        assert h["dd_marked"] == mk > 0


# ── S3: gate_validate stores the sized readings on the hybrids ─────────────────────────────────────
@pytest.fixture(scope="module")
def gate_mtm():
    from augur_engine.ml_gate import gate_validate
    arrays, trades = _gate_fixture()
    money, _ = S.money_ctx(None, "NQ")
    ctx = S.gate_ctx(money)
    out = gate_validate(arrays, trades, mtm=ctx, **_GKW)
    return out, ctx


def test_hybrids_carry_dd_sz_at_the_page_factor(gate_mtm):
    out, ctx = gate_mtm
    hyb = out.get("hybrids") or []
    assert hyb, "fixture builds no hybrid"
    rep = ctx["report"]
    assert "sized_error" not in ctx and rep.get("sized"), (rep, ctx.get("sized_error"))
    assert rep["sized"]["stored"] == rep["sized"]["asked"] > 0, rep["sized"]
    seen = 0
    for row in hyb:
        for key, bname, _u in S.PAGE_KEYS:
            b = row.get(bname)
            if not isinstance(b, dict):
                continue
            for md in ("redeploy", "equaldd"):
                f = S.page_size_factor(row, out, key, md)
                sz = (b.get(S.SIZED_KEY) or {}).get(md)
                if abs(f - 1.0) < 1e-12 or not all(k in b for k in S.DD_KEYS):
                    assert sz is None or abs(sz["f"] - f) < 1e-8
                    continue
                assert sz is not None, (bname, md, f)
                assert sz["f"] == round(f, 9)
                # $ drawdown is linear in size; the % is not, but moves with it (start never scales)
                assert abs(sz["dd_usd"] - b["dd_usd"] * f) <= 0.02 * max(f, 1.0) + 0.01, (sz, b["dd_usd"], f)
                if f > 1:
                    assert sz["dd_pct_peak"] >= b["dd_pct_peak"] - 1e-9
                else:
                    assert sz["dd_pct_peak"] <= b["dd_pct_peak"] + 1e-9
                assert sz["dd_marked"] == b["dd_marked"]
                seen += 1
    assert seen > 0


def test_tilts_and_ungated_get_no_dd_sz(gate_mtm):
    out, _ = gate_mtm
    for t in out.get("tilts") or []:
        assert S.SIZED_KEY not in json.dumps(t, default=str)
    for k in ("ungated_pre", "ungated_lockbox", "ungated_full", "ungated_is", "ungated_wf", "ungated_wf_lb"):
        assert S.SIZED_KEY not in (out.get(k) or {})


# ── S4: strip / store ───────────────────────────────────────────────────────────────────────────────
def test_strip_keys_drops_dd_sz():
    obj = {"a": {"dd_pct_peak": 1, S.SIZED_KEY: {"redeploy": {"f": 2}}, "x": [{"dd_usd": 3, "y": 4}]}}
    assert S.strip_keys(obj) == {"a": {"x": [{"y": 4}]}}


def test_sized_store_never_overwrites_and_skips_failed_holders():
    b = {S.SIZED_KEY: {"redeploy": {"f": 9.0, "dd_pct_peak": 1.0, "dd_usd": 1.0, "dd_marked": False}}}
    good = {"dd_pct_peak": 2.0, "dd_usd": 3.0, "dd_marked": True}
    keep = [(b, "redeploy", 2.0, dict(good)),                    # already there: kept as it was
            (b, "equaldd", 1.25, {"total_pnl": 1.0}),            # failed its checks: nothing
            ]
    assert S.sized_store(keep) == 0
    assert b[S.SIZED_KEY] == {"redeploy": {"f": 9.0, "dd_pct_peak": 1.0, "dd_usd": 1.0, "dd_marked": False}}
    assert S.sized_store([(b, "equaldd", 1.0 / 3, dict(good))]) == 1
    assert b[S.SIZED_KEY]["equaldd"] == {"f": round(1.0 / 3, 9), **good}


def test_sized_regs_skip_factor_one_and_missing_bounds():
    row = {"wf_rng": _blk(10, -50.0), "pre": _blk(10, -50.0)}
    gv = {"ungated_wf": _blk(10, -50.0), "ungated_pre": _blk(20, -50.0)}
    regs, keep = S.sized_regs(row, gv, None, None, 4, {"wf_rng": (None, None)})
    assert regs == [] and keep == []                             # wf factor 1 both ways; pre has no bounds
    regs, keep = S.sized_regs(row, gv, None, None, 4, {"wf_rng": (None, None), "pre": (None, "2020-01-01")})
    assert [(k[1], k[2]) for k in keep] == [("redeploy", 2.0)]
    h, m, w, t0, t1 = regs[0]
    assert h["total_pnl"] == 2.0 and list(w) == [2.0] * 4 and t1 == "2020-01-01"


# ── S5: KEEL is valued ──────────────────────────────────────────────────────────────────────────────
def test_keel_row_is_valued_and_nothing_old_moves():
    from augur_engine.ml_gate import gate_validate
    arrays, trades = _gate_fixture()
    kw = dict(_GKW, keel=True)
    old = gate_validate(arrays, trades, **kw)
    money, _ = S.money_ctx(None, "NQ")
    ctx = S.gate_ctx(money)
    new = gate_validate(arrays, trades, mtm=ctx, **kw)
    k_old, k_new = old.get("keel"), new.get("keel")
    if not isinstance(k_old, dict) or "error" in k_old:
        pytest.skip("keel walk does not run on the synthetic fixture: %r" % (k_old,))
    bad = golden_diff(old, new, lambda p: p[-1] in S.DD_KEYS or p[-1] == S.SIZED_KEY)
    assert bad == [], bad[:10]
    valued = [k for k in ("pre", "lockbox", "full", "is_rng", "wf_rng", "wf_lb")
              if isinstance(k_new.get(k), dict) and set(S.DD_KEYS) <= set(k_new[k])]
    assert "full" in valued and "pre" in valued, (valued, ctx["report"])
    assert S.SIZED_KEY not in json.dumps(k_new, default=str)
