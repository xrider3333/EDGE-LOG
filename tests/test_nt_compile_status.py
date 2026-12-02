import os
import time

from tools import nt_compile_status as C


def _mk(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").close()
    os.utime(p, (t, t))


def test_pending_when_source_newer(tmp_path):
    c = tmp_path / "bin" / "Custom"
    now = time.time()
    _mk(str(c / "NinjaTrader.Custom.dll"), now - 100)
    _mk(str(c / "Strategies" / "EdgeLogA.cs"), now - 200)
    _mk(str(c / "Strategies" / "EdgeLogB.cs"), now)
    s = C.status(str(tmp_path))
    assert s["pending_compile"] == [os.path.join("Strategies", "EdgeLogB.cs")]
    assert not s["compiled_current"]


def test_current_and_missing_dll(tmp_path):
    c = tmp_path / "bin" / "Custom"
    now = time.time()
    _mk(str(c / "AddOns" / "EdgeLogBridge.cs"), now - 200)
    assert not C.status(str(tmp_path))["compiled_current"]
    _mk(str(c / "NinjaTrader.Custom.dll"), now)
    assert C.status(str(tmp_path))["compiled_current"]
