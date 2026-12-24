"""phantom_safe: the BACKTEST default stays False, the LIVE path forces True.

MANAGER ruling (A'), 2026-11-18, after the VERIFIER's read. Flipping the kwarg default was
refused: augur_engine/auto.py's make_slice_evaluator calls `fn(O[a:b], H[a:b], L[a:b], C[a:b],
...)`, so every IS trial window, every walk-forward fold and the lockbox is handed its own
TRUNCATED array -- each slice end is an array end, the guard fires there, and a stored run could
move at every fold boundary and flip a near-tied IS champion. A frozen crown must keep its
answer. The exposure the flip was meant to close -- a NEW leg, shadow arm or replay driver
silently inheriting the pre-fix fill scan -- is closed at the live path's own door instead
(api/live_safety.py), where the leg's params no longer decide it.

Coverage:
  1. The backtest default is still False in every file that takes the kwarg and in the
     compiled walk, and the kwarg is still not a tunable knob.
  2. Every CROWN_LEGS / SHADOW_LEGS / PAPER_LEGS entry on a file that takes the flag ends up
     running with True -- including a leg that declares nothing, which is the "new leg
     registered unsafe" case.
  3. The live choke points really pass it: api/cloud_signal.py's run_leg_trades hands the
     engine phantom_safe=True for an ENGU-Q leg whose params omit it, and leaves a
     non-ENGU-Q leg's params untouched.
  4. The log line is written once per leg, not per tick, and says that the leg runs.
  5. POSITIVE CONTROL (the VERIFIER's rule): a truncated tape MUST behave differently with
     the flag on and off. If it does not, these cases prove nothing and the suite must say so
     rather than passing quietly -- the same rule the parity harness now carries, after a
     harness that could not set the flag reported "0 differ" out of seven TypeErrors.
"""
import inspect
import io
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import live_safety as ls                             # noqa: E402
from augur_engine import fastloop                             # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_enguq_phantom_fill import (                         # noqa: E402
    FULL_ARRAYS, BAR_B_FILL, _trades_on)

KNOB_FILES = ["ENGUQ_1M_ETH_HC_1_0.py", "ENGUQ_1M_ETH_R2_1_0.py", "ENGUQ_1M_ETH_R62_1_0.py",
              "ENGUQ_1M_ETH_R65_1_0.py", "ENGUQ_1M_ETH_R66_1_0.py", "ENGUQ_RTH_1_0.py",
              "ENGUQ_1M_ETH_ER_1_0.py", "ENGUQ_1M_ETH_LIM_1_0.py",
              "ENGUQ_1M_ETH_ER25_1_0.py", "ENGUQ_1M_ETH_LIM50_1_0.py"]


def _load(f):
    import importlib.util
    s = importlib.util.spec_from_file_location(
        "mod_" + f[:-3], os.path.join(ROOT, "augur_strategies", f))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def _quiet_memo():
    ls._reset_said_for_tests()
    yield
    ls._reset_said_for_tests()


# ── 1. the backtest default is unchanged -------------------------------------------------
@pytest.mark.parametrize("f", KNOB_FILES)
def test_backtest_default_stays_off(f):
    """If this ever reads True, every stored WF/LB run's fold ends can move -- see the
    module docstring. The live path does not need it: it forces the flag itself."""
    sig = inspect.signature(_load(f).run_backtest)
    assert "phantom_safe" in sig.parameters, f + " must still accept the kwarg"
    assert sig.parameters["phantom_safe"].default is False, (
        f + ": the BACKTEST default must stay False so a sliced run (every IS window, WF "
        "fold and the lockbox) keeps its stored answer")


def test_compiled_walk_default_stays_off():
    assert inspect.signature(fastloop.engu_walk).parameters["phantom_safe"].default is False


def test_the_kwarg_is_still_not_a_tunable_knob():
    for f in KNOB_FILES:
        assert "phantom_safe" not in (getattr(_load(f), "DEFAULT_PARAMS", {}) or {}), f


# ── 2. every registered live leg ends up safe --------------------------------------------
def _registered_legs():
    from api import cloud_signal as cs
    from api import paper as pp
    out = []
    for name, reg in (("CROWN_LEGS", getattr(cs, "CROWN_LEGS", {})),
                      ("SHADOW_LEGS", getattr(cs, "SHADOW_LEGS", {})),
                      ("PAPER_LEGS", getattr(pp, "PAPER_LEGS", {}))):
        # CROWN_LEGS / SHADOW_LEGS are keyed dicts; PAPER_LEGS is a LIST of leg dicts.
        items = (reg or {}).items() if isinstance(reg, dict) else [
            ((c or {}).get("key"), c) for c in (reg or [])]
        for key, cfg in items:
            if isinstance(cfg, dict) and cfg.get("strategy"):
                out.append((name, key, cfg))
    return out


def test_every_registered_leg_on_a_phantom_safe_file_runs_safe():
    """The guarantee MANAGER asked for: not "the leg declares it" but "the leg runs it"."""
    checked = 0
    for reg, key, cfg in _registered_legs():
        if not ls.accepts_phantom_safe(cfg["strategy"]):
            continue
        checked += 1
        forced = ls.force_phantom_safe(cfg["strategy"], dict(cfg.get("params") or {}),
                                       caller="test", leg_key=key, log=lambda *_: None)
        assert forced.get("phantom_safe") is True, "%s[%s] would run unsafe" % (reg, key)
    assert checked, ("no registered leg runs a phantom_safe-aware file -- this test has gone "
                     "blind; check the registries and the reflection helper")


def test_no_registered_enguq_leg_is_left_out():
    """2026-12-24: the test above skips a file that does not take the switch, so ENGUQ_309 (7 legs) and
    ENGUQ_L50 ran without it and only a log line said so (ENGUQ_ER_H too, harmless: no resting limit)."""
    left = sorted({"%s: %s" % (key, cfg["strategy"]) for _reg, key, cfg in _registered_legs()
                   if ls.looks_engu_family(cfg["strategy"]) and not ls.accepts_phantom_safe(cfg["strategy"])})
    assert left == [], left


@pytest.mark.parametrize("f", ["ENGUQ_1M_ETH_ER_1_0.py", "ENGUQ_1M_ETH_LIM_1_0.py"])
def test_the_switch_works_in_the_two_base_files(f):
    """Two made-up tapes (a setup that fills late, a setup that never fills): same answers as the R2 file at
    every length, switch on and off - and the switch must matter on each, or this test proves nothing."""
    from test_enguq_phantom_fill import DEAD_A_ARRAYS, PARAMS
    p = {k: v for k, v in PARAMS.items() if k != "phantom_safe"}
    r2, mine = _load("ENGUQ_1M_ETH_R2_1_0.py").run_backtest, _load(f).run_backtest
    for tape in (FULL_ARRAYS, DEAD_A_ARRAYS):
        a = [tape[k] for k in ("open", "high", "low", "close")]
        got = lambda fn, n, on: [t[:3] for t in (fn(*[x[:n] for x in a], return_trades=True, phantom_safe=on, **p)
                                                 or {}).get("trades", [])]
        differs = 0
        for n in range(20, len(a[0]) + 1):
            for on in (False, True):
                assert got(mine, n, on) == got(r2, n, on), (n, on)
            differs += got(mine, n, False) != got(mine, n, True)
        assert differs
        assert got(mine, len(a[0]), False) == got(mine, len(a[0]), True), "a full tape must not change"


def test_a_new_leg_registered_without_the_flag_still_runs_safe():
    """The case the default flip was meant to cover, and the reason the params cannot be
    what decides it."""
    cfg = {"strategy": "ENGUQ_1M_ETH_R2_1_0.py", "params": {"limit_atr": 0.55}}
    forced = ls.force_phantom_safe(cfg["strategy"], cfg["params"], caller="test",
                                   leg_key="ENGUQ_NEW", log=lambda *_: None)
    assert forced["phantom_safe"] is True
    assert "phantom_safe" not in cfg["params"], "the caller's own dict must not be mutated"


def test_a_leg_that_declared_false_is_overridden():
    forced = ls.force_phantom_safe("ENGUQ_1M_ETH_R2_1_0.py", {"phantom_safe": False},
                                   caller="test", leg_key="X", log=lambda *_: None)
    assert forced["phantom_safe"] is True, "a declaration cannot opt a LIVE leg back into the bug"


def test_a_strategy_without_the_kwarg_is_left_alone():
    """No non-ENGU-Q leg's call may change: same object back, so nothing is even copied."""
    params = {"tilt_mult": 2.0}
    assert ls.force_phantom_safe("NOISE_1_8_CT304.py", params, caller="test") is params


def test_a_kwargs_catch_all_does_not_count_as_accepting():
    class Stub:
        __name__ = "stub"

        @staticmethod
        def run_backtest(o, h, l, c, **kwargs):
            return {}

    assert ls.accepts_phantom_safe(Stub) is False, (
        "a file that swallows the kwarg would be forced 'safe' while running exactly as "
        "before -- a forcing that cannot be verified is worse than none")


def test_an_unresolvable_strategy_never_raises():
    assert ls.accepts_phantom_safe("NO_SUCH_FILE_12345.py") is False
    p = {"a": 1}
    assert ls.force_phantom_safe("NO_SUCH_FILE_12345.py", p, caller="test") is p


# ── 3. the live choke point actually passes it -------------------------------------------
def test_cloud_signal_hands_the_engine_phantom_safe_true(monkeypatch):
    from api import cloud_signal as cs
    seen = {}

    def fake_engine(strategy, arrays=None, params=None, **kw):
        seen["strategy"] = strategy
        seen["params"] = dict(params or {})
        return {"trades": []}

    monkeypatch.setattr(cs, "engine_run_backtest", fake_engine)
    arrays = {k: v for k, v in FULL_ARRAYS.items()}
    arrays["index"] = list(range(len(FULL_ARRAYS["close"])))
    cfg = {"strategy": "ENGUQ_1M_ETH_R2_1_0.py", "params": {"limit_atr": 0.55},
           "timeframe": "1m"}
    cs.run_leg_trades(cfg, arrays, leg_key="ENGUQ_NEW", log=lambda *_: None)
    assert seen["params"].get("phantom_safe") is True, (
        "the live signal engine must receive the flag, not merely have a helper available")


def test_cloud_signal_leaves_a_non_enguq_leg_untouched(monkeypatch):
    from api import cloud_signal as cs
    seen = {}

    def fake_engine(strategy, arrays=None, params=None, **kw):
        seen["params"] = dict(params or {})
        return {"trades": []}

    monkeypatch.setattr(cs, "engine_run_backtest", fake_engine)
    arrays = {k: v for k, v in FULL_ARRAYS.items()}
    arrays["index"] = list(range(len(FULL_ARRAYS["close"])))
    cfg = {"strategy": "NOISE_1_8_CT304.py", "params": {"tilt_mult": 2.0}, "timeframe": "5m"}
    cs.run_leg_trades(cfg, arrays, leg_key="NOISE_382", log=lambda *_: None)
    assert "phantom_safe" not in seen["params"]


# ── 4. the log line is said once ---------------------------------------------------------
def test_the_line_is_written_once_per_leg_and_says_it_runs():
    lines = []
    for _ in range(5):
        ls.force_phantom_safe("ENGUQ_1M_ETH_R2_1_0.py", {}, caller="test", leg_key="ENGUQ_NEW",
                              log=lines.append)
    assert len(lines) == 1, "once per leg, not once per tick"
    assert "ENGUQ_NEW runs ENGUQ_1M_ETH_R2_1_0.py with phantom_safe=True" in lines[0], lines[0]
    assert "REFUSED" not in lines[0], "the leg does run, with the switch on"


def test_a_leg_that_declares_true_says_nothing():
    lines = []
    ls.force_phantom_safe("ENGUQ_1M_ETH_R2_1_0.py", {"phantom_safe": True}, caller="test",
                          leg_key="ENGUQ_335", log=lines.append)
    assert lines == [], "a leg that declares its own safety is not a problem to announce"


# ── 5. POSITIVE CONTROL ------------------------------------------------------------------
@pytest.mark.parametrize("fastloop_off", [False, True], ids=["compiled", "interpreted"])
def test_positive_control_the_flag_changes_a_truncated_read(fastloop_off):
    """Without this, every case above could pass while the flag reached nothing. A harness
    or a suite that cannot demonstrate a difference has proved nothing about safety."""
    trunc = BAR_B_FILL + 1
    off = [t[0] for t in _trades_on(FULL_ARRAYS, trunc, phantom_safe=False,
                                    fastloop_off=fastloop_off)]
    on = [t[0] for t in _trades_on(FULL_ARRAYS, trunc, phantom_safe=True,
                                   fastloop_off=fastloop_off)]
    assert off != on, "the flag must change a truncated read, or nothing here means anything"
    assert BAR_B_FILL in off and BAR_B_FILL not in on


@pytest.mark.parametrize("fastloop_off", [False, True], ids=["compiled", "interpreted"])
def test_a_complete_tape_is_identical_both_ways(fastloop_off):
    """The other half of the control: with every bar present the guard cannot fire, which is
    why leaving the backtest default alone costs the live path nothing."""
    n = len(FULL_ARRAYS["close"])
    assert (_trades_on(FULL_ARRAYS, n, phantom_safe=False, fastloop_off=fastloop_off)
            == _trades_on(FULL_ARRAYS, n, phantom_safe=True, fastloop_off=fastloop_off))


def test_the_prereg_carries_the_dated_amendment_for_the_forced_arms():
    """MANAGER 2026-11-18: S1/S2 stay forced WITH the control, recorded as a dated amendment.

    The three arms sharing one setting is what keeps the windows comparable, so the prereg must
    say so in its own file -- not only in a code comment, which is what 'not a silent comment
    edit' means. This pins the amendment's presence and the three arm names in it.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    txt = io.open(os.path.join(root, "ENGUQ_R62_FORWARD_PREREG.md"),
                  encoding="utf-8").read()
    head = [l for l in txt.splitlines() if l.startswith("## AMENDMENT 1")]
    assert head, "no AMENDMENT 1 section in ENGUQ_R62_FORWARD_PREREG.md"
    assert "2026-11-18" in head[0], head[0]
    body = txt.split("## AMENDMENT 1", 1)[1]
    for arm in ("ENGUQ_335_S1", "ENGUQ_335_S2", "phantom_safe"):
        assert arm in body, arm
    assert "defaults stay False" in body, "amendment must say backtest defaults are unchanged"
    # and the code comment points AT the amendment rather than re-stating the ruling
    paper = io.open(os.path.join(root, "api", "paper.py"), encoding="utf-8").read()
    assert "AMENDMENT 1 (2026-11-18)" in paper


# ── VERIFIER should-fixes, 2026-11-18 (TTM's read of fc11d8cf) ──────────────────────────────


def _wrapper_without_wraps(inner):
    """A wrapper that exposes only *args/**kw -- the VERIFIER's silent-fail-open case."""
    def run_backtest(*a, **kw):
        return inner(*a, **kw)
    return run_backtest


def test_a_wrapper_that_hides_the_signature_is_reported_not_passed_over():
    """accepts_phantom_safe still fails OPEN, but no longer SILENTLY for the family.

    A wrapper written without functools.wraps hides the kwarg, so the live path cannot force
    it. That is the one case where saying nothing is wrong: the run really is an ENGU-Q
    fill-window read with the pre-fix scan. One loud CANNOT FORCE line, params untouched.
    """
    import types
    mod = types.ModuleType("ENGUQ_1M_ETH_FAKE_1_0")
    mod._N_SCAN = 10
    mod.run_backtest = _wrapper_without_wraps(lambda *a, **kw: {})
    assert ls.accepts_phantom_safe(mod) is False        # fails open, by design
    assert ls.looks_engu_family(mod) is True            # but is recognised
    ls._reset_said_for_tests()
    said = []
    p_in = {"a": 1}
    out = ls.force_phantom_safe(mod, p_in, caller="t", leg_key="FAKE", log=said.append)
    assert out is p_in                                  # untouched: no false claim of safety
    assert len(said) == 1 and "CANNOT FORCE" in said[0]
    assert "functools.wraps" in said[0] and "FAKE" in said[0]
    # once per leg, not once per bar
    ls.force_phantom_safe(mod, p_in, caller="t", leg_key="FAKE", log=said.append)
    assert len(said) == 1


def test_a_plain_non_family_file_is_still_silent():
    """The counterpart: a NOISE/ORB-shaped file that does not take the flag says nothing."""
    import types
    mod = types.ModuleType("NOISE_1_0")
    mod.run_backtest = lambda *a, **kw: {}
    assert ls.looks_engu_family(mod) is False
    ls._reset_said_for_tests()
    said = []
    p_in = {"a": 1}
    assert ls.force_phantom_safe(mod, p_in, caller="t", leg_key="NOISE_304",
                                 log=said.append) is p_in
    assert said == []


def test_a_functools_wraps_decorator_is_still_forced():
    """The VERIFIER checked this reads through __wrapped__; pin it so it stays true."""
    import functools
    import types

    def inner(O, H, L, C, phantom_safe=False, **kw):
        return {}

    @functools.wraps(inner)
    def wrapped(*a, **kw):
        return inner(*a, **kw)

    mod = types.ModuleType("ENGUQ_1M_ETH_WRAPPED_1_0")
    mod.run_backtest = wrapped
    assert ls.accepts_phantom_safe(mod) is True
    out = ls.force_phantom_safe(mod, {}, caller="t", leg_key="W", log=lambda *_: None)
    assert out["phantom_safe"] is True


def test_the_nightly_gate_fit_goes_through_the_same_choke_point():
    """api/gate_live.py _build_artifact runs the ENGU-Q gate leg on master + TODAY'S tail --
    a growing window -- and its docstring promises it mirrors the paper leg, which forces
    True. VERIFIER finding: it called the engine directly. Pin the forcing call and the
    engine seeing the flag."""
    from api import gate_live
    src = io.open(os.path.join(ROOT, "api", "gate_live.py"), encoding="utf-8").read()
    body = src.split("def _build_artifact", 1)[1].split(chr(10) + "def ", 1)[0]
    assert "force_phantom_safe" in body, "_build_artifact must go through live_safety"
    assert "params=params" in body, "it must pass the FORCED params, not leg['params']"
    assert "params=leg[\"params\"]" not in body
    assert ls is not None and gate_live._ls is ls
