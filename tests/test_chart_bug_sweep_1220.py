"""Chart viewer bug sweep 12-20: undo of the first change, scale mode kept, daily drawing bars, keys behind a box,
extended trend hit, day change from 18:00, one-bar nudge, notes on a regular-hours daily pane, axis labels apart,
newest day found for a master that ends early."""
import os

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def test_undo_list_starts_when_drawings_are_read():
    i = HTML.index("const mcDGet=m=>")
    assert "mcDHist(m);}return MC.D[m];};" in HTML[i:HTML.index("const mcDHist=", i)]


def test_indexed_and_inverted_scale_are_restored():
    assert "p.ps==='idx'))d.panes[i].ps=p.ps;if(p&&p.inv===true)d.panes[i].inv=true;" in HTML


def test_daily_drawing_points_find_their_bar():
    assert "mcDBi=(P,t)=>snap(P.bars||[],t-mcDOff(P))" in HTML
    assert "i1=snap(B,p[0].t)" not in HTML
    assert "const bi=mcDBi(P,q.t)" in HTML
    assert "d.p[i].t=B[Math.max(0,Math.min(B.length-1,v))].time+mcDOff(P)" in HTML


def test_chart_keys_wait_while_a_box_is_open():
    assert "const mcBoxOn=()=>" in HTML
    assert HTML.count("if(mcBoxOn())return;") == 2


def test_futures_day_starts_at_18():
    assert "const mcDayN=(P,t)=>" in HTML and "pd=mcDayPc(B,P)" in HTML


def test_axis_labels_do_not_cover_each_other():
    i = HTML.index("const mcAxTags=")
    assert "at-18" in HTML[i:i + 1500] and "P.lastV" in HTML[i:i + 1500]


def test_master_end_is_searched_between_steps():
    assert "while(hi-lo>1){const mid=(lo+hi)>>1" in HTML


def test_notes_list_dates_a_daily_note_by_its_session_day():
    i = HTML.index("const cnList=()=>")
    assert "(day?mcSessDay(d):d).slice(5,10)" in HTML[i:HTML.index("const cnGo=async", i)]
