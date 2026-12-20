"""Chart viewer (owner 12-20): the Notes list that jumps to a candle note, and level-line prices on the price axis."""
import os

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _line(start):
    i = HTML.index(start) + 1
    return HTML[i:HTML.index("\n", i)]


def test_notes_button_menu_and_jump_are_wired():
    assert HTML.count('data-mcnlb aria-haspopup') == 1
    assert 'data-mcmenu="nl"' in HTML
    assert "nl:'[data-mcnlb]'" in HTML
    assert "else if(a.mcnlgo){menuShow(null);mcWsGo('n',a.mcnlgo);}" in HTML   # a click puts the chart in that note, then jumps
    assert "if(w==='nl'){cnList();cnPull(true);}" in HTML


def test_note_text_is_escaped_in_the_list():
    i = HTML.index("const cnList=()=>")
    body = HTML[i:HTML.index("const cnGo=async", i)]
    assert "esc(String(x.text)" in body
    assert 'esc(x.id)' in body and "esc(x.sym+' '+x.tf)" in body


def test_level_lines_put_the_price_on_the_axis():
    for kind in ("hline", "hray", "cross"):
        ln = _line("\n    if(d.t==='%s'){const " % kind)
        assert "axt(p[0].v,y)" in ln, kind
        assert "pw-70" not in ln, kind
    assert "P.axT=[];mcPaintAllD(P,g,pw,ph);" in HTML
    assert "g.restore();mcAxTags(P,g,W,pw);" in HTML


def test_note_box_has_a_timeframe_selector_that_is_saved():
    assert HTML.count("<select data-cntf ") == 1
    assert "Object.assign(base,{tf:q('[data-cntf]').value||tf0,type:st.type," in HTML


def test_indicator_menu_has_a_search_box():
    assert HTML.count("<input data-mcindq ") == 1
    assert "q.addEventListener('input',mcIndQ)" in HTML
