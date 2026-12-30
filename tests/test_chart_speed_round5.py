"""Chart speed 12-20, round 5 (owner: "snappy and instantly reactive"): the page asks for reads EARLY and keeps them in its
bar memory, so a chart finds them already read: at open (before the library and the chart shells), when idle (the next
older stretch of each intraday chart, the partner market on the layout's bar sizes) and on resting over a Notes /
Trades row. The charts themselves ask for exactly the reads they always asked for."""
import os
import re

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _fn(name):
    i = HTML.index("  const %s=" % name)
    return HTML[i:HTML.index("\n  const ", i + 10)]


def test_early_reads_use_the_same_reader_and_memory_as_the_charts():
    chain = _fn("mcPreChain")
    # the chart's own source object: load / loadAt / more go through brGet, the one page memory
    assert "browseSrc(sym,tf)" in chain and "src.load({},()=>{})" in chain and "src.loadAt(day)" in chain and "src.more({},ds[0])" in chain
    assert "_runCmd" not in chain and "fetch(" not in chain          # no second way to the store
    assert "setData" not in chain and "mcDraw" not in chain          # nothing is drawn from an early read
    # history is asked for by the same rule as mcTop / mcHvFill (bar count after the pane's own aggregation)
    assert "agg(mcRows(G),n).length<need" in chain
    assert "n>=43200?18:(n>=10080?40:(n>=1440?60:(n>=240?40:(n>=30?80:0))))" in chain
    assert "n>=43200?18:(n>=10080?40:(n>=1440?60:(n>=240?40:(n>=30?80:0))))" in _fn("mcTop")


def test_open_starts_each_charts_first_read_before_the_library():
    op = _fn("mcOpen")
    early, lib, make = op.index("P.pre={k:"), op.index("await lwLoad()"), op.index("mcMake(P);mcLoadPane(P);")
    assert early < lib < make
    assert "if(mcPre.on()&&!MC.T)" in op                              # not for a trade view (its own bars)
    assert "p.catch(()=>{})" in op                                    # a failed early read is the chart's to report, not an unhandled error
    lp = _fn("mcLoadPane0")
    # the chart takes the early read only when it is for this very market, bar size and session; else it reads as before
    assert "const pre=P.pre;P.pre=null;" in lp
    assert "pre.k===P.sym+'|'+P.tf+'|'+mcEthP(P)" in lp
    assert "else got=MC.T?await mcTLoad(P,say):await P.src.load({},say);" in lp
    assert "loading '+P.sym+' from your PC&hellip; " in lp            # the same waiting line as a normal read


def test_idle_reads_are_bounded_and_stop_for_the_owner():
    idle = _fn("mcPreIdle")
    assert "document.hidden" in idle and "MC.ptr" in idle and "Date.now()-mcPre.act<1200" in idle
    assert "mcPreKept()<BR_KEEP*0.6" in idle                          # never fills the bar memory
    assert "for(const j of jobs){if(!live())break;" in idle and "await j[1]()" in idle   # one read chain at a time
    assert "pair={NQ:'ES',ES:'NQ',QQQ:'SPY',SPY:'QQQ'}" in idle and "Object.keys(BR_SYMS)" not in idle   # the partner market only
    assert "},1500);" in idle
    assert "if(jobs.length&&mcAlive()&&mcPre.tok===tok)mcPreIdle();" in idle             # nothing left = no timer (idle CPU)
    assert "mcPre.act=Date.now()" in _fn("mcOpen")                    # any click / key / wheel pushes the idle reads back


def test_hover_reads_a_note_or_trade_day_once():
    hov = _fn("mcPreHov") + _fn("mcPreItem")
    assert "data-mcnlgo" in hov and "data-mctrgo" in hov
    assert "if(mcPre.seen.has(k))return;mcPre.seen.add(k);" in hov
    assert re.search(r"/\^\\d\{4\}-\\d\\d-\\d\\d\$/\.test\(day\)", hov)
    over = _fn("mcPreOver")
    assert "closest('[data-mcnlgo],[data-mctrgo]')" in over and "},70);" in over       # a rest on the row, not a pass over it
    assert "addEventListener('pointerover',mcPreOver,{passive:true})" in _fn("mcOpen")


def test_off_switch_and_store_only():
    pre = _fn("mcPre")
    assert "window._elLocal" in pre and "localStorage.getItem('el_mc_pre')!=='0'" in pre


def test_changelog_names_round_5():
    i = HTML.index("const CHANGELOG=[")
    assert "CHARTS speed (round 5)" in HTML[i:HTML.index("\n];", i)]      # the whole list: newer entries push it down


def test_library_is_fetched_early_only_when_the_charts_were_used():
    i = HTML.index("  // round 5: the chart library is fetched a few seconds after the page loads")
    blk = HTML[i:HTML.index("  window._mcTrade=", i)]
    assert "localStorage.getItem('el_mc')" in blk and "lwLoad().catch(()=>{})" in blk and "},3500);" in blk


def test_store_front_process_goes_back_to_normal_priority_before_its_workers_start(monkeypatch):
    """The process that owns the socket was left below normal (the call was lost in round 3): with every core busy
    four chart reads took 7.4 s at the door. It is raised before the first worker starts, and says so in the log."""
    from tools import fs_mirror_server as F
    seen, logs = [], []
    monkeypatch.setattr(F, "_normal_priority", lambda: seen.append("prio") or {"cpu": True, "disk": False})

    class Pool:
        def submit(self, *a, **k):
            seen.append("worker")

    monkeypatch.setattr(F, "_cmd_pool", lambda: Pool())
    monkeypatch.setattr(F, "_cmd_warm_chain", lambda *a, **k: None)
    monkeypatch.setattr(F, "_cmd_workers", lambda: 1)
    was = dict(F.CMD_WORKER)
    try:
        assert F.start_cmd_worker(logs.append) is True
    finally:
        F.CMD_WORKER.clear()
        F.CMD_WORKER.update(was)
    assert seen[:2] == ["prio", "worker"]
    assert any("store back at normal priority (cpu)" in m for m in logs)
