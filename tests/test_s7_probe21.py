import pytest
from test_s7_probe20 import start, show, T, World, lc, Q
from live_copy_world import _Resp
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("step",["S3 stop","S4 bar exit","S9 KILL"])
@pytest.mark.parametrize("lst",["unreadable","empty","right"])
@pytest.mark.parametrize("s",[60,200])
def test_sale_rejected_late(tmp_path,monkeypatch,side,step,lst,s):
    w=start(tmp_path,monkeypatch,side); T.opened(w)
    def op(*a,**k):
        if lst=="unreadable": raise TimeoutError("x")
        return _Resp([])
    if lst!="right": w.client.order_v3.get_order_open=op
    w.cancel_bad="refused"; w.answer(("dies",s)); w.touch() if "S3" in step else w.leave() if "S4" in step else T.kill_now(w)
    w.run(600); show(w,f"sale REJECTED after {s}s, open list {lst}, {step}")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("lst",["unreadable","right"])
def test_halt(tmp_path,monkeypatch,side,lst):
    """a five-minute halt: nothing fills, every order works until trading resumes"""
    w=start(tmp_path,monkeypatch,side); T.opened(w)
    if lst!="right":
        def op(*a,**k): raise TimeoutError("x")
        w.client.order_v3.get_order_open=op
    end=w.wall+300; real=w._place
    def place(a,o):
        if w.wall<end: w.plan[:0]=[("ok",end-w.wall)]
        return real(a,o)
    w.client.order_v3.place_order=place; w.touch(); w.run(700); show(w,f"halt 300s, cancel works, list {lst}, cancels {len(w.cancels)}")
