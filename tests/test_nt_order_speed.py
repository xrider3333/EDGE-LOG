"""Order-path order in the two NT paper strategies (owner 2026-12-18: nothing over 1 s).
Source pins: the C# only runs inside NinjaTrader, the headless build proves it compiles."""
import os
import re

NT = os.path.join(os.path.dirname(__file__), "..", "tools", "nt")


def _src(name):
    return open(os.path.join(NT, name), encoding="utf-8-sig").read()


def _between(src, a, b):
    i = src.index(a)
    return src[i:src.index(b, i)]


def test_enguq_first_stop_goes_out_at_the_fill_live_only():
    # board 304, owner GO 12-19. The engine still starts at fill_j + 1, so historical fills must not arm it.
    src = _src("EdgeLogENGUQ1m.cs").replace("\r\n", "\n")
    arm = _between(src, "private void ArmFillStop(", "override void OnExecutionUpdate")
    assert "State != State.Realtime" in arm
    assert 'ExitLongStopMarket(0, true, qty, stop, "EQx", "")' in arm       # same name + "" = one order, never two
    for state in ("inPos =", " ep =", " risk =", " sl =", "SaveState"):      # places orders only
        assert state not in arm, state
    assert "ArmFillStop(" in _between(src, "override void OnExecutionUpdate", "override void OnPositionUpdate")
    assert "ArmFillStop(" in _between(src, "override void OnPositionUpdate", "private static bool OrderLive")
    bar = src[src.index("override void OnBarUpdate"):]
    for order in ('EnterLongMIT(', 'EnterLong(Qty, "EQ")'):
        assert "fillStopDue" in bar[bar.rindex("limitPending  = true" if "MIT" in order else "ep = Close[0]", 0, bar.index(order)):bar.index(order)]
    eng = open(os.path.join(NT, "..", "..", "augur_engine", "fastloop.py"), encoding="utf-8").read()
    assert "p_sl = fill_price - stop_mult * risk\n        p_act = False\n        i = fill_j + 1" in eng


def test_noise_writes_no_file_between_the_flat_check_and_the_entry_order():
    src = _src("EdgeLogNOISE.cs")
    flat = _between(src, "stopPlaced = false; stopLevel = double.NaN;\n            adopted = false", "#region Properties")
    order = flat.index("EnterShort(q, \"NZ\")")
    assert flat.index("if (savedInPos) SaveState(false);") > order
    assert flat.index("LedgerSessionOnce(") > order
    assert flat.index("Ledger(ans, barTime, q);") > order


def test_noise_warm_up_cannot_order_decide_or_write():
    src = _src("EdgeLogNOISE.cs")
    warm = _between(src, "private void StartWarmUp()", "/// <summary>Clamp an answer")
    warm = "\n".join(re.sub(r"(^|\s)//.*", "", ln) for ln in warm.splitlines())   # code only, not comments
    for bad in ("Enter", "Exit", "SaveState", "Ledger", "AskGate", "/gate/check", "File.", "Account", "Position"):
        assert bad not in warm, bad
    assert '"/gate/health"' in warm
    state = _between(src, "override void OnStateChange", "private void DumpBlotter")
    assert state.index("StartWarmUp();") < state.index("StopWarmUp();") < state.index("DumpBlotter();")


def test_noise_close_exit_default_leaves_room_for_nts_late_start():
    assert "ExitOnSessionCloseSeconds = 32;" in _src("EdgeLogNOISE.cs")
