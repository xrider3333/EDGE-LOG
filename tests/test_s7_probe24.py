import pytest
from test_s7_probe20 import start, show, T, World, lc, Q
from test_s7_probe22 import up, K
from test_s7_probe23 import full
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("own",[1,-1])
@pytest.mark.parametrize("ans",["ok","never","notfound"])
@pytest.mark.parametrize("how",["stop","exit"])
def test_between_look_and_entry(tmp_path,monkeypatch,side,own,ans,how):
    """last comparison 10:12:30, the owner trades 10:13, entry 10:15:02"""
    w=start(tmp_path,monkeypatch,side); w.at(10,12,30); w.state['_reconcile_due']=True; w.at(10,13,5); T.by_hand(w,own*up(w)); w.at(10,15)
    if ans=="never": w.answer(("never",0))
    if ans=="notfound": w.unknown_till=w.wall+900; w.answer(("lost",0))
    w.enter(); e=len(w.sent); w.run(300)
    if "ORB" in w.state["legs"] or w.books(): K[how](w)
    w.run(600); show(w,f"owner {'same' if own>0 else 'other'} side 2 min before, entry {ans}, sent {e}, {how}")
def test_silent(tmp_path,monkeypatch):
    w=start(tmp_path,monkeypatch,"long"); T.opened(w); w.run(60); w.answer(("never",0)); w.touch(); w.pos_bad=(w.wall+90,"empty")
    w.run(300); tell=lc._tell; monkeypatch.setattr(lc,"_tell",lambda s,k,t,p,log=print: (w.log("TELL",k,p,t[:60]),tell(s,k,t,p,log))[1])
    n=len(w.lines); w.at(16,0,30)
    print("\nS books ok",lc._MEM["book_ok"],"watch",w.state.get("_acct_watch")); [print("  ",ascii(l[:200])) for l in w.lines[n:] if "TELL" in l or "econcil" in l or "disagree" in l][:12]
    from collections import Counter; print(Counter(l[9:120] for l in w.lines[n:]).most_common(8))
