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


def test_enguq_stop_stays_off_on_the_fill_bar_like_the_tested_rule():
    # fastloop._walk_jit resumes at fill_j + 1, so the port must not place a stop from a fill event.
    src = _src("EdgeLogENGUQ1m.cs")
    assert "OnExecutionUpdate" not in src
    assert "ExitLongStopMarket" not in _between(src, "override void OnOrderUpdate", "override void OnStateChange")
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
