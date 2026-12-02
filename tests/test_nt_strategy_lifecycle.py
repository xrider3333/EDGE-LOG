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
