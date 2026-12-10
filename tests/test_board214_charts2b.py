"""Board 214 step 2b: the tearsheet Charts tab holds Performance, Risk, Trades, Config search and ML;
Deep dive keeps the matrix, top configs and checks (ASSESSMENT.md, proposed CHARTS tab)."""
import os
import re

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _tear_block():
    i = HTML.index("const tabsDef=[['overview','Summary']")
    j = HTML.index("window._tearDraw=function(root)", i)
    return HTML[i:j]


def _sections(tab):
    """section ids written inside every `if(tab==='<tab>'){` block of the tearsheet builder"""
    B = _tear_block()
    out = []
    for m in re.finditer(r"if\(tab==='%s'\)\{" % tab, B):
        nxt = re.search(r"\n      if\(tab==='", B[m.end():])
        body = B[m.end(): m.end() + (nxt.start() if nxt else len(B))]
        out += re.findall(r'id="tear-s-([a-z]+)"', body)
    return out


def test_charts_tab_holds_five_sections_in_order():
    assert _sections("charts") == ["perf", "risk", "trades", "configs", "ml"]


def test_deep_dive_keeps_matrix_top_configs_and_checks():
    assert _sections("deep") == ["search", "robust"]
    B = _tear_block()
    k = B.index('id="tear-s-search"')
    assert "lgRaw(X.P.matrix)+lg(X.P.top)" in B[k:k + 400]
    c = B.index('id="tear-s-configs"')
    assert "X.P.matrix" not in B[c:c + 300] and "X.P.top" not in B[c:c + 300]


def test_jump_chips_and_jump_target_tab():
    B = _tear_block()
    assert "[['perf','Performance'],['risk','Risk'],['trades','Trades'],['configs','Config search'],['ml','ML']]" in B
    assert "savePref('tearTab',(k==='search'||k==='robust')?'deep':'charts')" in HTML
    assert "savePref('tearTab','deep');renderApp();};});" not in HTML


def test_ml_version_bars_drawn_with_ratio_axis():
    assert 'data-tearc="mlv"' in _tear_block()
    assert "const bars=(el,items,H,fmt)=>{const fy=fmt||fk;" in HTML
    assert "else if(k==='mlv'&&TD.mlv)bars(el,TD.mlv,176,v=>(+v).toFixed(1));" in HTML


def test_file_stays_crlf():
    raw = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), "rb").read()
    assert raw.count(b"\n") == raw.count(b"\r\n")
