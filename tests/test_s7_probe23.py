import pytest
from test_s7_probe20 import start, show, T, World, lc, Q
from test_s7_probe22 import up, K
def full(w,n):
    print(f"\nF {n} [{w.side}] {w.hhmmss()} account {w.pos} books {w.books()} sent {[(t,s) for t,s,_ in w.sent]}")
    for a in w.notes: print("   N",a[0],a[1],a[2][:210])
    for l in [l for l in w.lines if "counts as" in l or "not from its" in l or "account" in l][:14]: print("   L",l[:190])
@pytest.mark.parametrize("gap",[90,300])
def test_zero(tmp_path,monkeypatch,gap):
    w=start(tmp_path,monkeypatch,"long"); T.opened(w); w.run(60); w.answer(("never",0)); w.touch(); w.pos_bad=(w.wall+gap,"empty")
    w.run(900); full(w,f"sale never arrived, account empty {gap}s"); w.at(15,59,40); w.at(16,0,30); full(w,"after the day end")
def test_own(tmp_path,monkeypatch):
    w=start(tmp_path,monkeypatch,"long"); T.opened(w); w.run(60); T.by_hand(w,1); w.run(150); w.answer(("never",0)); w.touch(); w.run(25); T.by_hand(w,-1); w.run(900)
    full(w,"owner sells his 25s after our exit, which never arrived"); w.at(15,59,40); w.at(16,0,30); full(w,"after the day end")
