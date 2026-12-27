"""Board 77 and 97 (12-27): plain family names, one unit for win rates, an open run list that stays current."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _html():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        return f.read()


def test_family_patterns_hold_no_backspace_character():
    # '\b' once landed in the file as the backspace character, so the pattern for PCB never matched a run
    for line in _html().split("\n"):
        if "const _FAMRE=" in line or "const _fbFam=" in line:
            assert "\x08" not in line


def test_every_misc_file_has_a_name():
    html = _html()
    table = html[html.index("window.MISC_NAMES={"):html.index("window.miscName=")]
    named = set(re.findall(r"^\s+([A-Z0-9]+):\{fam:", table, re.M))
    files = {re.match(r"MISC_([A-Z0-9]+)_", f).group(1)
             for f in os.listdir(os.path.join(ROOT, "augur_strategies")) if re.match(r"MISC_[A-Z0-9]+_.*\.py$", f)}
    assert files - named <= {"EODREV"}, "a MISC_ file without a name reads its file word on screen"   # EODREV = PICK6


def test_family_numbers_are_unique():
    html = _html()
    table = html[html.index("window.MISC_NAMES={"):html.index("window.miscName=")]
    by_num = {}
    for fam, num in re.findall(r"\{fam:'([^']+)',n:(\d+)", table) + re.findall(r"\{abbr:'([^']+)',n:(\d+),hue", html):
        by_num.setdefault(num, set()).add(fam)
    assert {n: f for n, f in by_num.items() if len(f) > 1} == {}


def test_win_rate_unit_is_never_guessed():
    html = _html()
    for guess in ("((v>1)?+v:(+v*100))", "((v>1)?v:(v*100))", "((v<=1)?v*100:v)", "(+wrIn>1)", "(w0>1)", "_wr1<=1", "(S.wr>1)"):
        assert guess not in html, guess


def test_run_list_recheck_costs_one_read_when_nothing_changed():
    html = _html()
    body = html[html.index("function _runsIndexFetch(uid,known){"):]
    head, shards = body.index("if(known&&String(head.built_at||'')===String(known))return null;"), body.index("get('runs_index_'+i,tok)")
    assert head < shards
    assert "if(_rfQ&&!sorted.length)_runsRecheck(20000);" in html
