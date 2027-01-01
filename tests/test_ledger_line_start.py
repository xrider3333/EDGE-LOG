"""A strategy line of a paper ledger begins at its FIRST trade (board 482, owner 12-31: 'noise family trades frequently so it being flatlines
here doesnt make sence'). NOISE #545 started on 3 December and its line lay at $0 from 3 September.

The page's own functions run in node on made-up series whose answers are worked out by hand."""
import json
import os
import re
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _html():
    return open(os.path.join(ROOT, "index.html"), encoding="utf-8").read().replace("\r\n", "\n")


def _fn(html, name):
    """a top-level function of the page, up to the next line that begins at the left edge"""
    m = re.search(r"\n(function %s\(.*?)\n(?=\S)" % re.escape(name), html, re.S)
    assert m, name + " is not in index.html"
    return m.group(1)


def _run(js):
    from test_index_guard import _node
    node = _node()
    if not node:
        pytest.skip("no node binary on this machine")
    r = subprocess.run([node, "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


DAYS = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"]
PTS = [{"v": 0, "date": None}] + [{"v": 0, "date": d} for d in DAYS]


def _start(**line):
    return _run(_fn(_html(), "ledgerLinesStart") + "\nconst C=" + json.dumps({"pts": PTS, "lines": [line]})
                + ";ledgerLinesStart(C);console.log(JSON.stringify(C.lines[0]));")


def test_nothing_is_drawn_before_the_first_trade():
    # first trade closed 3 December: the line starts at $0 on the day before and the earlier days are empty
    assert _start(vals=[0, 0, 0, 50, 50, 20], first="2026-12-03")["vals"] == [None, None, 0, 50, 50, 20]
    # no first day given: where the line first leaves $0
    assert _start(vals=[0, 0, 0, 50, 50, 20])["vals"] == [None, None, 0, 50, 50, 20]


def test_a_flat_piece_after_the_first_trade_stays():
    # traded before the range began, no trade on its first three days: the flat piece at the left edge is real
    assert _start(vals=[0, 0, 0, 0, 50, 20], first="2026-11-20")["vals"] == [0, 0, 0, 0, 50, 20]
    assert _start(vals=[0, 30, 30, 30, 30, 20], first="2026-12-01")["vals"] == [0, 30, 30, 30, 30, 20]
    # its first trade made exactly $0: the line still starts there
    assert _start(vals=[0, 0, 0, 0, 0, 20], first="2026-12-03")["vals"] == [None, None, 0, 0, 0, 20]


def _before(order1, frm):
    leg = {"qqq": {"d": ["2026-08-25", "2026-12-01", "2026-12-02", "2026-12-03"], "p": [7, -10, 4, 99], "n": [1, 1, 2, 5]}}
    js = "const BKA_WB_REAL={NOISE304:'NOISE',NOISE382_keel:'NOISE',NOISE545_keel:'NOISE545'},bkaWb=id=>({id:'WB_'+id,leg:%s});\n" % json.dumps(leg)
    return _run(js + _fn(_html(), "bkaDaysOf") + "\n" + _fn(_html(), "bkaBefore") + "\nconsole.log(JSON.stringify([bkaBefore('NOISE545',%s,%s),bkaBefore('NOISE',%s,null)]));"
                % (json.dumps(order1), json.dumps(frm), json.dumps(order1)))


def test_a_strategy_is_calculated_up_to_its_first_order_and_never_twice():
    # first order 3 December: the calculated 3 December (+99) is left out, its real trades stand there; August lies before the chart
    one, two = _before("2026-12-03", "2026-12-01")
    assert one["days"] == {"2026-12-01": {"p": -10, "n": 1}, "2026-12-02": {"p": 4, "n": 2}} and one["id"] == "NOISE545_keel"
    # a strategy that changed its run has no single calculated line
    assert two is None
    # a range that begins after the first order holds real trades only
    assert _before("2026-12-03", "2026-12-10")[0] is None


def test_the_what_if_total_is_left_alone():
    assert _start(vals=[0, 0, 0, 50, 50, 20], whatif=True)["vals"] == [0, 0, 0, 50, 50, 20]


def test_both_boards_start_their_lines_after_the_figures_are_built():
    html = _html()
    for chart in ("_qbLgChart", "_p2Chart"):
        assert html.count("ledgerLinesStart(window.%s)" % chart) == 1, chart
        # the day bars and the table read C.comps: copied from the lines before they lose their empty days
        assert html.index("window.%s;C.phoneH" % chart) < html.index("ledgerLinesStart(window.%s)" % chart)


def _span(o, first, last):
    return _run(_fn(_html(), "ledgerRangeSpan") + "\nconst ledgerCutoff=r=>r==='YTD'?'2026-01-01':null,ledgerTodayNY=()=>'2026-12-31';"
                "console.log(JSON.stringify(ledgerRangeSpan(%s,%s,%s)));" % (json.dumps(o), json.dumps(first), json.dumps(last)))


def test_the_year_to_date_does_not_count_days_before_the_ledger_began():
    # WEBULL PAPER began on 3 September: Sharpe, Sortino and ROC a year were divided by the whole year
    assert _span({"range": "YTD", "since": "2026-09-03"}, "2026-09-03", "2026-12-31") == {"from": "2026-09-03", "to": "2026-12-31"}
    # a ledger older than the range keeps the range's own first day, and so does a ledger that gives no first day
    assert _span({"range": "YTD", "since": "2025-06-01"}, "2026-02-10", "2026-12-31")["from"] == "2026-01-01"
    assert _span({"range": "YTD"}, "2026-02-10", "2026-12-31")["from"] == "2026-01-01"
    html = _html()
    for call in ("range:qbRange||'ALL',since:_lgvFirstQb}", "range:PSCOPE,since:_allDates[0]||null}"):
        assert html.count(call) == 2, call
