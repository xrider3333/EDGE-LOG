import pytest
from test_s7_probe20 import start, show, T, World, lc, Q
import live_copy_world as W
K={"stop":lambda w:w.touch(),"exit":lambda w:w.leave(),"kill":lambda w:T.kill_now(w)}
def up(w): return 1 if w.side=="long" else -1
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("early",[20,170,1800])
@pytest.mark.parametrize("ans",["ok","never","lost","notfound","refused"])
@pytest.mark.parametrize("how",["stop","exit"])
def test_owner_buys_before_entry(tmp_path,monkeypatch,side,early,ans,how):
    """the owner trades QQQ by hand while the copy is flat; then an entry"""
    w=start(tmp_path,monkeypatch,side); w.at(10,{20:14,90:13,170:12,1800:6}[early],{20:42}.get(early,32)); T.by_hand(w,up(w)); w.at(10,15)
    if ans=="never": w.answer(("never",0))
    if ans=="lost": w.answer(("lost",40))
    if ans=="refused": w.answer(("refuse",W.Http(417,"NO")))
    if ans=="notfound": w.unknown_till=w.wall+900; w.answer(("lost",0))
    w.enter(); sent=len(w.sent); w.run(300)
    if "ORB" in w.state["legs"] or w.books(): K[how](w)
    w.run(600); show(w,f"owner trades {early}s before, entry {ans}, {how}: entry sent {sent}")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("ans",["ok","never","notfound","dies"])
@pytest.mark.parametrize("when",[-10,5,25])
@pytest.mark.parametrize("how",["stop","exit"])
def test_owner_sells_his_around_exit(tmp_path,monkeypatch,side,ans,when,how):
    """the owner holds one beside ours, known; sells his own around our exit"""
    w=start(tmp_path,monkeypatch,side); T.opened(w); w.run(60); T.by_hand(w,up(w)); w.run(150)
    if when<0: T.by_hand(w,-up(w)); w.run(-when)
    if ans=="never": w.answer(("never",0))
    if ans=="notfound": w.unknown_till=w.wall+900; w.answer(("lost",0))
    if ans=="dies": w.answer(("dies",3))
    K[how](w)
    if when>0: w.run(when); T.by_hand(w,-up(w))
    w.run(900); show(w,f"owner's own sold {when}s from exit, sale {ans}, {how}")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("late",[100,350,600])
@pytest.mark.parametrize("how",["stop","exit"])
def test_late_fill_after_not_ours(tmp_path,monkeypatch,side,late,how):
    """entry fills late, the owner buys in between"""
    w=start(tmp_path,monkeypatch,side); w.answer(("late",late)); w.enter(); w.run(40); T.by_hand(w,up(w)); w.run(late+120)
    K[how](w) if "ORB" in w.state["legs"] else None
    w.run(900); show(w,f"entry fills after {late}s, owner bought at 40s, {how}")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("how",["stop","exit"])
def test_wrong_zero(tmp_path,monkeypatch,side,how):
    """the sale never arrived, and the account reads empty for 90 s"""
    w=start(tmp_path,monkeypatch,side); T.opened(w); w.run(60); w.answer(("never",0)); K[how](w); w.pos_bad=(w.wall+90,"empty")
    w.run(900); show(w,f"sale never arrived, account empty 90s, {how}")
