"""Unit tests for api.nt_preflight -- watchdog-roster parsing (fix for the ORB V2 drift)
and the bridge-comparison check() itself.

Background (2026-09-23): EdgeLogORBV2 was switched off 2026-08-17 and removed from the
NinjaTrader watchdog's roster (tools/nt_recover.ps1's $expected line) 2026-09-09/10, but
this module kept its own hardcoded copy of the old roster and reported
"STRATEGY MISSING: EdgeLogORBV2" every morning even though nothing was wrong. The fix
reads the expected roster from the watchdog script itself (_expected_roster /
_parse_expected_names) so the two lists cannot drift apart again. These tests pin the
parser against the shapes the real script actually uses (a trailing comment on the
assignment line, a stale commented-out assignment left in place, single- and
double-quoted names) and pin check()'s bridge-comparison behavior with a stubbed bridge.

Never touches the live nt_recover.ps1 or the live bridge: every test either passes an
explicit tmp_path script to _expected_roster()/check(), or monkeypatches _get.
"""
from api import nt_preflight as P


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


# ── _parse_expected_names ───────────────────────────────────────────────────────────

def test_plain_line_single_quoted():
    text = "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n"
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_trailing_comment_with_quotes_and_parens_is_not_scanned():
    # shaped like the real 2026-09-10 line: an inline comment mentions a removed
    # strategy BY NAME in quotes and later lines use parens -- neither may leak into
    # the parsed roster, because the assignment regex stops at the assignment's own
    # closing ')', before the comment text even starts.
    text = (
        "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')   "
        "# 2026-09-10: ORBPAR REMOVED - naming a PAR row (see notes) 'EdgeLogORBPAR' -\n"
        "#   it shares Sim101 + NQ 09-26 with EdgeLogORBPAR (see the memory note).\n"
    )
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_commented_out_assignment_is_ignored():
    text = (
        "# $expected = @('EdgeLogOldRoster')\n"
        "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n"
    )
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_indented_comment_is_still_recognised_as_a_comment():
    text = "   # $expected = @('EdgeLogOldRoster')\n$expected = @('EdgeLogNOISE')\n"
    assert P._parse_expected_names(text) == ["EdgeLogNOISE"]


def test_last_assignment_wins():
    text = (
        "$expected = @('EdgeLogFirst')\n"
        "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n"
    )
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_double_quoted_names():
    text = '$expected = @("EdgeLogNOISE", "EdgeLogENGUQ1m")\n'
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_mixed_quote_styles():
    text = "$expected = @(\"EdgeLogNOISE\", 'EdgeLogENGUQ1m')\n"
    assert P._parse_expected_names(text) == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_empty_parens_yields_no_names():
    assert P._parse_expected_names("$expected = @()\n") == []


def test_no_assignment_at_all_yields_no_names():
    assert P._parse_expected_names("# just a comment\nWrite-Host 'hi'\n") == []


# ── _expected_roster: file resolution + fallback ─────────────────────────────────────

def test_expected_roster_reads_watchdog_file(tmp_path):
    p = _write(tmp_path, "recover.ps1", "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n")
    names, source = P._expected_roster(p)
    assert names == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]
    assert source == "watchdog"


def test_missing_file_falls_back_to_builtin(tmp_path):
    names, source = P._expected_roster(str(tmp_path / "nope.ps1"))
    assert names == P.BUILTIN_ROSTER
    assert source == "built-in"


def test_empty_at_expansion_falls_back_to_builtin(tmp_path):
    p = _write(tmp_path, "recover.ps1", "$expected = @()\n")
    names, source = P._expected_roster(p)
    assert names == P.BUILTIN_ROSTER
    assert source == "built-in"


def test_undecodable_file_falls_back_to_builtin(tmp_path):
    p = tmp_path / "recover.ps1"
    p.write_bytes(b"$expected = @('Edge\xffLog')\n")  # 0xFF is never valid UTF-8
    names, source = P._expected_roster(str(p))
    assert names == P.BUILTIN_ROSTER
    assert source == "built-in"


def test_env_var_override(tmp_path, monkeypatch):
    p = _write(tmp_path, "recover.ps1", "$expected = @('EdgeLogFromEnv')\n")
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", p)
    names, source = P._expected_roster()
    assert names == ["EdgeLogFromEnv"]
    assert source == "watchdog"


def test_function_argument_beats_env_var(tmp_path, monkeypatch):
    env_p = _write(tmp_path, "env.ps1", "$expected = @('EdgeLogFromEnv')\n")
    arg_p = _write(tmp_path, "arg.ps1", "$expected = @('EdgeLogFromArg')\n")
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", env_p)
    names, source = P._expected_roster(arg_p)
    assert names == ["EdgeLogFromArg"]


# ── check(): bridge comparison, with a stubbed bridge ────────────────────────────────

def _stub_bridge(monkeypatch, *, strategies, demo_cash=100000.0, health_ok=True):
    responses = {
        "/health": ({"ok": True} if health_ok else None),
        "/strategies": {"strategies": strategies},
        "/accounts": {"accounts": [{"name": P.DEMO_ACCOUNT, "cash": demo_cash}]},
    }
    monkeypatch.setattr(P, "_get", lambda path: responses.get(path))


def _todays_roster_ps1(tmp_path):
    return _write(tmp_path, "recover.ps1", "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n")


def test_check_ok_with_todays_roster(tmp_path, monkeypatch):
    strategies = [
        {"name": "EdgeLogNOISE", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "MNQ 12-26"},
        {"name": "EdgeLogENGUQ1m", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "NQ 12-26"},
    ]
    _stub_bridge(monkeypatch, strategies=strategies)
    ps1 = _todays_roster_ps1(tmp_path)

    rep = P.check(nt_recover_path=ps1)

    assert rep["ok"] is True
    assert rep["problems"] == []
    assert rep["roster_source"] == "watchdog"
    assert rep["expected"] == ["EdgeLogNOISE", "EdgeLogENGUQ1m"]


def test_check_flags_missing_strategy(tmp_path, monkeypatch):
    strategies = [
        {"name": "EdgeLogNOISE", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "MNQ 12-26"},
    ]
    _stub_bridge(monkeypatch, strategies=strategies)
    ps1 = _todays_roster_ps1(tmp_path)

    rep = P.check(nt_recover_path=ps1)

    assert rep["ok"] is False
    assert "STRATEGY MISSING: EdgeLogENGUQ1m" in rep["problems"]


def test_check_flags_live_account_exposure_first(tmp_path, monkeypatch):
    strategies = [
        {"name": "EdgeLogNOISE", "account": P.LIVE_ACCOUNT, "state": "Realtime",
         "instrument": "MNQ 12-26"},
        {"name": "EdgeLogENGUQ1m", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "NQ 12-26"},
    ]
    _stub_bridge(monkeypatch, strategies=strategies)
    ps1 = _todays_roster_ps1(tmp_path)

    rep = P.check(nt_recover_path=ps1)

    assert rep["ok"] is False
    assert rep["problems"][0] == f"LIVE ACCOUNT EXPOSURE: EdgeLogNOISE on {P.LIVE_ACCOUNT}"


def test_check_builtin_fallback_still_reports_source(tmp_path, monkeypatch):
    """The watchdog file being unreadable must not itself become a preflight failure --
    the built-in roster is used and roster_source says so."""
    strategies = [
        {"name": "EdgeLogNOISE", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "MNQ 12-26"},
        {"name": "EdgeLogENGUQ1m", "account": P.DEMO_ACCOUNT, "state": "Realtime",
         "instrument": "NQ 12-26"},
    ]
    _stub_bridge(monkeypatch, strategies=strategies)

    rep = P.check(nt_recover_path=str(tmp_path / "nope.ps1"))

    assert rep["roster_source"] == "built-in"
    assert rep["expected"] == P.BUILTIN_ROSTER
    assert rep["ok"] is True


# ── nt_roster.txt: the watchdog's list of what is to run (board 347, 2026-12-27) ─────

BOTH = ["EdgeLogNOISE", "EdgeLogENGUQ1m"]
OLD_PS1 = "$expected = @('EdgeLogNOISE', 'EdgeLogENGUQ1m')\n"
NEW_PS1 = "$rosterPath = 'C:\\EdgeLog\\nt_roster.txt'\n" + OLD_PS1


def test_the_list_beside_the_watchdog_decides_who_is_expected(tmp_path):
    p = _write(tmp_path, "nt_recover.ps1", NEW_PS1)
    for text, want in (("# all off on purpose\n", []), ("", BOTH), ("\n  \n", BOTH), ("EdgeLogNOISE, EdgeLogENGUQ1m\n", BOTH), ("EdgeLogNOISE\n", BOTH[:1]), ("# off: EdgeLogENGUQ1m\n  edgelognoise  # owner Go\n", BOTH[:1]),
                       ("\ufeffEdgeLogNOISE\nEdgeLogENGUQ1m\n", BOTH), ("EdgeLogNOI", BOTH), ("EdgeLogNOISE\nEdgeLogORBV2\n", BOTH)):
        _write(tmp_path, "nt_roster.txt", text)
        assert P._expected_roster(p) == (want, "watchdog"), text
        assert P._expected_roster(p, whole=True) == (BOTH, "watchdog")


def test_a_lost_list_or_an_old_watchdog_keeps_every_name_expected(tmp_path):
    assert P._expected_roster(_write(tmp_path, "new.ps1", NEW_PS1)) == (BOTH, "watchdog")
    (tmp_path / "nt_roster.txt").write_bytes("EdgeLogNOISE".encode("utf-16"))      # not readable as text here: loud, not quiet
    assert P._expected_roster(str(tmp_path / "new.ps1")) == (BOTH, "watchdog")
    _write(tmp_path, "nt_roster.txt", "")
    assert P._expected_roster(_write(tmp_path, "old.ps1", OLD_PS1)) == (BOTH, "watchdog")


def test_the_morning_check_is_quiet_about_a_name_that_is_off_and_loud_when_it_runs(tmp_path, monkeypatch):
    from tools import nt_readiness as R
    monkeypatch.setenv("EDGELOG_NT_RECOVER_PS1", _write(tmp_path, "nt_recover.ps1", NEW_PS1))
    row = lambda n, st: {"name": n, "account": R.DEMO_ACCOUNT, "state": st, "instrument": "X"}
    monkeypatch.setattr(R, "_old_contract", lambda r: None)
    look = lambda *st: R.check_roster({"strategies": {"strategies": [row(n, s) for n, s in zip(BOTH, st)]}})
    _write(tmp_path, "nt_roster.txt", "")
    assert look("Terminated", "Terminated")["status"] == "fail"           # a blank file is a mistake, not a decision
    _write(tmp_path, "nt_roster.txt", "# all off on purpose until SAFE\n")
    off = look("Terminated", "Terminated")
    assert off["status"] == "pass" and "nothing is to run" in off["detail"]
    assert look("Realtime", "Terminated")["status"] == "fail"
    _write(tmp_path, "nt_roster.txt", "EdgeLogNOISE\n")
    assert look("Realtime", "Terminated")["status"] == "pass"
    assert look("Terminated", "Terminated")["status"] == "fail"
    assert look("Realtime", "Realtime")["status"] == "fail"
