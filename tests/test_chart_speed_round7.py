"""Chart speed 12-21, round 7: no throw-away draws on the way into a note or trade. Going into an item on the other
market drew every chart on the owner's market first, then again on the item's market, each with a full paint, and the
waits looked every 25 ms. Now the waits wake when a chart has loaded, and a chart the jump is about to read again does
not draw in between. What ends up on screen is the same (checked in a browser against main, step by step)."""
import os

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _fn(name):
    i = HTML.index("  const %s=" % name)
    return HTML[i:HTML.index("\n  const ", i + 10)]


def test_waits_wake_when_a_chart_has_loaded():
    wait = _fn("mcIdleWait")
    assert "setTimeout(" in wait and "mcIdleW.push(f)" in wait             # a load ending, or the old tick, whichever is first
    assert "mcIdleW.indexOf(f)" in wait and "mcIdleW.splice(i,1)" in wait  # a wait that timed out leaves the list
    assert "mcIdleW.splice(0)" in _fn("mcIdlePing")
    lp = _fn("mcLoadPane")
    assert lp.startswith("  const mcLoadPane=P=>{const pr=mcLoadPane0(P);pr.then(mcIdlePing,mcIdlePing);return pr;};")   # every way out of a load
    go, cn = _fn("mcWsGo"), _fn("cnGo")
    for f in (go, cn):
        assert "await mcIdleWait(25)" in f and "setTimeout(r,25)" not in f
        assert "Date.now()-t0<30000" in f                                  # still gives up after 30 s
    assert "mcVis().some(Q=>!Q.chart||Q.busy||!Q.loaded)" in go
    assert "(P.busy||!(P.bars||[]).length)&&!P.err" in cn


def test_a_chart_is_held_only_when_the_jump_reads_every_chart_again():
    held = _fn("mcHeld")
    # the item's market is on no chart (so the jump changes the market) and Symbol sync is on (so it changes it on all of them)
    assert "MC.cfg.sync.sym" in held and "mcVis().every(Q=>Q.chart&&mcMk(Q)!==mcHoldQ.mk)" in held
    assert "mcHoldQ&&mcHoldQ.mk" in held and "!MC.T" in held and "!MC.R.on" in held
    lp = _fn("mcLoadPane0")
    i = lp.index("const fin=()=>{mcDraw(P,'latest');")
    assert lp.index("P.busy=false;P.loaded=true;") < i                    # loaded is said before the draw, held or not
    tail = lp[i:]
    assert "mcTop(P,seq).then(()=>mcHvFill(P,seq))" in tail                # the whole last step is one piece
    assert "mcHoldQ.push(()=>{if(mcAlive()&&P.seq===seq&&P.chart){mcHeld.ran=(mcHeld.ran|0)+1;fin();mcIdlePing();}});}else fin();" in tail and "if(mcHeld()){" in tail   # read again = dropped


def test_held_steps_always_run_or_drop():
    go = _fn("mcWsGo")
    a, b, c = go.index("mcHoldGo();const hq=mcHoldQ=[];hq.mk=mcWsMk(kind,id);"), go.index("try{if(mcWsSwap(w,kind))"), go.index("}finally{if(mcHoldQ===hq)mcHoldGo();}")
    assert a < b < go.index("pr=jump();") < c                              # an older hold is let go first; this one on every way out
    assert "if(MC.ws&&MC.ws.k===key)return jump();" in go[:a]              # the item already open: no hold at all
    assert "if(live()){ok=true;w.jmp=1;try{pr=jump();}catch(_e){}w.jmp=0;}" in go and "if(!ok)return;" in go
    rel = _fn("mcHoldGo")
    assert "const q=mcHoldQ;mcHoldQ=null;" in rel and "q.forEach(" in rel
    assert HTML.count("mcHoldQ=[]") == 1                                   # only an item jump holds


def test_item_market_is_the_one_the_jump_picks():
    mk, tr, cn = _fn("mcWsMk"), _fn("mcTrGo"), _fn("cnGo")
    pick = "String((r._psT&&r._psT.symbol)||r._pb.instrument).toUpperCase().split(/\\s+/)[0]"
    assert pick in mk and pick in tr
    assert "sym=BR_SYMS[sy]?sy:r._pb.instrument" in mk and "sym=BR_SYMS[sy]?sy:r._pb.instrument" in tr
    assert "const x=cnAll().n[id]" in mk and "return BR_SYMS[sym]?mcMk({sym:sym}):'';" in mk   # no bars here = nothing held
    assert "const mk=mcMk(x)" in cn and "if(mcMk(P)!==mk){if(!BR_SYMS[x.sym]){" in cn and "mcSetSym(x.sym);}" in cn


def test_click_starts_the_items_reads_like_a_rest_on_its_row():
    go = _fn("mcWsGo")
    assert "try{mcPreItem(kind,id);}catch(_e){}" in go
    assert "return mcPreItem(a!=null?'n':'t',a!=null?a:b);" in _fn("mcPreHov")
    item = _fn("mcPreItem")
    assert "if(mcPre.seen.has(k))return;mcPre.seen.add(k);" in item and "mcPreChain(sym,P.tf,e,day,()=>true)" in item
    assert "setData" not in item and "mcDraw" not in item


def test_in_place_entry_reads_a_moved_chart_again():
    """round 3 put this code behind a comment on the same line: src was never made, the step threw, and every item-to-item
    jump built the window again"""
    sw = _fn("mcWsSwap")
    line = [x for x in sw.replace("\r", "").split("\n") if "const src=browseSrc(p.sym,p.tf);" in x]
    assert len(line) == 1 and "//" not in line[0].split("const src=browseSrc(p.sym,p.tf);")[0]
    assert "P.src=src;P.sym=src.symbol;P.tf=tf;P.tfWas=null;mcSrcEth(P);mcLoadPane(P);return;}" in sw
    for ln in sw.replace("\r", "").split("\n"):                            # no code after a line comment anywhere in the step
        if "   // " in ln: assert not __import__("re").search(r"\)(const|let) [a-z]+=", ln.split("   // ", 1)[1]), ln[:120]
    assert "window._mcHeld=()=>({held:mcHeld.n|0,ran:mcHeld.ran|0});" in HTML
