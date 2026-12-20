"""Chart item workspaces (owner 12-20): every should-have-traded note and every real ledger trade has its own
indicators / drawings / layout; changes made inside save to that item; leaving restores the owner's own setup."""
import os
import re

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _fn(name):
    i = HTML.index("const " + name + "=")
    return HTML[i:HTML.index("\n", i)]


def test_inside_an_item_nothing_writes_the_owners_setup():
    # the layout: mcSave goes to the item, and el_mc has no other writer but the named-layout load and the tool-choice pass-through
    assert _fn("mcSave").startswith("const mcSave=()=>{if(MC.ws){mcWsTouch();return;}try{localStorage.setItem('el_mc',")
    assert len(re.findall(r"localStorage\.setItem\('el_mc',", HTML)) == 3
    # the drawings: read from the item, never written to el_mc_draw_<market> while in one
    i = HTML.index("const mcDGet=m=>")
    body = HTML[i:HTML.index("const mcDHist=", i)]
    assert "const wd=MC.ws&&MC.wsW&&MC.wsW.d&&MC.wsW.d[m];" in body
    assert "if(ch&&!MC.ws){try{localStorage.setItem(mcDKey(m)" in body
    assert "if(MC.ws){(MC.wsDm=MC.wsDm||{})[m]=1;mcWsTouch();}else localStorage.setItem(mcDKey(m),js);" in _fn("mcDSave") + HTML[HTML.index("const mcDSave="):HTML.index("const mcDSave=") + 900]
    assert len(re.findall(r"localStorage\.setItem\(mcDKey\(", HTML)) == 2


def test_a_click_enters_the_item_and_leaving_reopens_the_owners_setup():
    assert "else if(a.mcnlgo){menuShow(null);mcWsGo('n',a.mcnlgo);}" in HTML
    assert "else if(a.mctrgo){mcWsGo('t',a.mctrgo);}" in HTML
    assert "else if(b.hasAttribute('data-mcwsx'))mcWsLeave();" in HTML
    # closing the panel or going to another one leaves (a phone closing its sheet stays in: the sheet covers the chart)
    assert "if(MC.ws&&!(mcPh()&&!p)){R.p=p;MC.rlPh=p;mcRlSv();mcWsLeave();return;}" in _fn("mcRlSet") + HTML[HTML.index("const mcRlSet="):HTML.index("const mcRlSet=") + 600]
    assert "if(MC.ws)mcRlSet('wl');else{MC.cfg.wl=!MC.cfg.wl;" in HTML          # the top-bar watchlist button too
    # closing the chart keeps the item's last changes first
    assert _fn("mcClose").startswith("const mcClose=()=>{if(!MC.ov)return;if(MC.ws){try{mcWsStore();}catch(_e){}}")
    # item to item: the first is kept, the second opens; the owner's setup is only read
    go = _fn("mcWsGo") + HTML[HTML.index("const mcWsGo="):HTML.index("const mcWsLeave=")]
    assert "if(MC.ws)mcWsStore();" in go and "await mcOpen(o);" in go
    assert "MC.cfg=cfg;MC.ws=ws;MC.wsW=wsW;MC.D={};MC.H={};" in HTML
    assert "data-mcwschip" in HTML and "mcWsChip();MC.raf=" in HTML


def test_one_concept_the_old_as_saved_view_is_gone():
    for old in ("MC.snapV", "cnSnapOpen", "cnSnapBack", "cnSnapBar", "data-mcnlsnap", "data-mcsnapback", "data-cnsnap"):
        assert old not in HTML
    assert "if(!x0){try{x.snap=cnSnapOf(P);}catch(_e){}}" in HTML                 # a note still starts from its snapshot
    assert "const cnNumsOf=N=>" in HTML                                           # note numbers kept


def test_storage_is_its_own_capped_doc_not_the_trade_or_the_notes():
    assert "const WS_LS='el_mc_ws',WS_MAXN=200,WS_MAXB=600000,WS_MAX1=200000," in HTML
    assert "collection('meta').doc('chart_ws')" in HTML and "'/v1/doc/meta/chart_ws?from=page'" in HTML
    send = HTML[HTML.index("const wsSend="):HTML.index("const wsSendSoon=")]
    assert "ws:{[k]:x}},{merge:true}" in send and "q['ws.'+k]=firebase.firestore.FieldValue.delete()" in send
    assert "_elLocalOk().then(ok=>ok?pc().catch(fsw):fsw())" in send              # the PC store first, like the candle notes
    assert "candle_notes" not in send and "trades" not in send
    store = HTML[HTML.index("const mcWsStore="):HTML.index("const mcWsTouch=")]
    assert "S.w[w.k]={at:W.at,j:JSON.stringify(W)};S.p[w.k]=Date.now();wsTrim(w.k);wsKeep();wsSendSoon(w.k);" in store
    assert "(!S.w[w.k]&&!w.early&&sig===w.sig0)" in store                         # an item only looked at stores nothing
    trim = _fn("wsTrim") + HTML[HTML.index("const wsTrim="):HTML.index("const wsRef=")]
    assert "if(n<=WS_MAXN&&tot<=WS_MAXB)break;if(k===keep)continue;" in trim
    assert "wsDrop('n_'+x0.id)" in HTML                                           # a deleted note takes its workspace with it


def test_changelog_strings_have_no_raw_apostrophes():
    i = HTML.index("every real ledger trade has its own chart setup")       # its entry, wherever later ships have pushed it
    line = HTML[HTML.rindex("\n", 0, i) + 1:HTML.index("\n", i)]
    assert "{v:'97.77'," in line
    for note in re.findall(r"notes:\[(.*)\]\}", line):
        for s in note.split("','"):
            assert "'" not in s.strip("'")
