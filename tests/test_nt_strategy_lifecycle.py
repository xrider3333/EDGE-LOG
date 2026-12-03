import os
import re

from tools import nt_strategy as S

SRC = open(os.path.join(os.path.dirname(__file__), "..", "tools", "nt", "EdgeLogBridge.cs"),
           encoding="utf-8").read()


def _lifecycle_body():
    i = SRC.index("private void StrategyLifecycle(")
    return SRC[i:SRC.index("// ── strategy PARAMETERS", i)]


def test_client_defaults_to_dry_run():
    u = S.build_url("enable", "EdgeLogNOISE", "t" * 20, go=False)
    assert "dry_run=1" in u and "token=" in u
    assert "dry_run" not in S.build_url("disable", "X", "t" * 20, go=True)


def test_token_checked_before_anything():
    b = _lifecycle_body()
    assert b.index("CheckLifecycleToken(rq)") < b.index("Account.All")


def test_guards_run_before_dispatch_and_dry_run_stops_before_it():
    b = _lifecycle_body()
    d = b.index("MainThreadDispatcher.Invoke")
    for g in ("DenyMutation(acctName)", "PositionGuard(sb)", "if (dryRun)"):
        assert b.index(g) < d, g


def test_live_account_still_hard_locked():
    assert re.search(r'LIVE_LOCKED[^;]*"1810769"', SRC)


def test_position_guard_fails_closed():
    i = SRC.index("private string PositionGuard(")
    g = SRC[i:SRC.index("// ── strategy PARAMETERS", i)]
    assert "AdoptAccountPosition" in g and "enguq_state" in SRC
    assert '- refusing"; }' in g  # exceptions refuse


def test_add_uses_spec_file_and_defaults_to_dry_run():
    u = S.build_url("add", "EdgeLogNOISE", "t" * 20, go=False)
    assert "spec=EdgeLogNOISE" in u and "dry_run=1" in u


def test_add_gates_before_build_and_never_enables():
    i = SRC.index("private void StrategyAddFromSpec(")
    b = SRC[i:SRC.index("private static void SetProp(", i)]
    assert b.index("CheckLifecycleToken(rq)") < b.index("DenyMutation(acctName)") < b.index("tmpl.Clone()")
    assert b.index("if (dryRun)") < b.index('GetMethod("StrategyAdd"')
    assert "StrategyEnable" not in b
    assert "IndexOfAny" in b  # spec name can't walk out of nt_specs


def test_noise_guard_requires_dir():
    assert "noise_state.json has no dir - refusing" in SRC


def test_remove_refuses_running_and_is_gated():
    i = SRC.index("private void StrategyRemoveByName(")
    b = SRC[i:SRC.index("private static void SetProp(", i)]
    assert b.index("CheckLifecycleToken(rq)") < b.index("DenyMutation(acctName)") < b.index("State.Realtime")
    assert b.index("if (dryRun)") < b.index('GetMethod("StrategyRemove"')
    assert "disable it first" in b
