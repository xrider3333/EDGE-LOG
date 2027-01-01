import pytest
from live_copy_world import Http, Q, World, lc, qe
import test_live_copy_answers as T
up=T.up
def start(tmp_path, mp, side="long"):
    w=World(tmp_path,mp,side); w.tick(); w.at(10,5); return w
def show(w,n):
    print(f"\nH {n} [{w.side}]: {w.hhmmss()} account {w.pos} path {T.path(w)} books {w.books()} open {len(w.unanswered())} lot {bool(w.state['legs'])} sent {[(t,s) for t,s,_ in w.sent]} block {lc.block_entries(w.state,w.cfg,w.now,log=Q)} URG {[(t,m.split(chr(10))[-2][:95] if chr(10) in m else m[:95]) for t,p,m in w.notes if p in ('urgent','high')]}")
def blind(w, s, lst=True):
    """Webull's order record says 'not found' for everything for s seconds (and the open list is empty / unreadable)."""
    d,o=w._detail,w._open; end=w.wall+s
    def det(*a):
        if w.wall<end: w._fill(); raise Http(404,"ORDER_NOT_FOUND")
        return d(*a)
    def op(*a,**k):
        if w.wall<end:
            if lst: 
                from live_copy_world import _Resp; return _Resp([])
            raise TimeoutError("x")
        return o(*a,**k)
    w.client.order_v3.get_order_detail=det; w.client.order_v3.get_order_open=op
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("s",[60,400,3600])
def test_buy_landed_record_says_not_found(tmp_path,monkeypatch,side,s):
    w=start(tmp_path,monkeypatch,side); w.answer(("lost",0)); blind(w,s); w.enter(); w.run(700); show(w,f"entry FILLED, record 'not found' {s}s, +700s")
    w.touch(); w.run(300); show(w,"  then stop touched +300s")
    if w.state["legs"]: w.leave(); w.run(300); show(w,"  then bar exit +300s")
    w.make_kill(); w.run(200); show(w,"  then KILL +200s")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("step",["S3 stop","S4 bar exit","S9 KILL"])
@pytest.mark.parametrize("fill",[50,100])
@pytest.mark.parametrize("what",["detail ok","detail dead"])
def test_working_list_unreadable_cancel_refused(tmp_path,monkeypatch,side,step,fill,what):
    w=start(tmp_path,monkeypatch,side); T.opened(w)
    def op(*a,**k): raise TimeoutError("x")
    w.client.order_v3.get_order_open=op; w.cancel_bad="deaf"
    if what=="detail dead":
        d=w._detail; end=w.wall+200
        def det(*a):
            if w.wall<end: raise TimeoutError("x")
            return d(*a)
        w.client.order_v3.get_order_detail=det
    w.answer(("ok",fill)); w.touch() if "S3" in step else w.leave() if "S4" in step else T.kill_now(w)
    w.run(500); show(w,f"sale works {fill}s, open list unreadable, cancel deaf, {what}, {step}")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("fill",[50,100])
def test_kill_own_order_works(tmp_path,monkeypatch,side,fill):
    w=start(tmp_path,monkeypatch,side); T.opened(w); w.state["legs"].clear()
    def op(*a,**k): raise TimeoutError("x")
    w.client.order_v3.get_order_open=op; w.cancel_bad="deaf"
    w.answer(("ok",fill)); T.kill_now(w); w.run(500); show(w,f"KILL's OWN order works {fill}s, list unreadable, cancel deaf")
@pytest.mark.parametrize("lag",[0,5,20,60])
def test_normal_trade_notes(tmp_path,monkeypatch,lag):
    w=start(tmp_path,monkeypatch); w.lag=lag; w.enter(); w.run(300); w.leave(); w.run(300); show(w,f"normal trade, position lags {lag}s")
@pytest.mark.parametrize("fill",[1,2,4])
def test_stop_right_after_entry(tmp_path,monkeypatch,fill):
    w=start(tmp_path,monkeypatch); w.answer(("ok",fill)); w.enter(); w.pass_time(3); w.touch(); w.run(100); show(w,f"entry fills after {fill}s, stop touched 3s after it")
@pytest.mark.parametrize("n",[1,2])
def test_bought_by_hand_then_unclear_exit(tmp_path,monkeypatch,n):
    w=start(tmp_path,monkeypatch); T.opened(w); T.by_hand(w,n); w.answer(("never",0)); w.leave(); w.run(400); show(w,f"owner bought {n} by hand, exit never landed")
def test_weekend(tmp_path,monkeypatch):
    w=start(tmp_path,monkeypatch); T.opened(w); w.leave(); w.run(200); w.wall+=3*86400; w.notes.clear(); w.boot(); w.run(200); show(w,"next start 3 days later")
