import pytest
from test_s7_probe20 import start, show, T, World, lc, Q
from test_s7_probe22 import up, K
def line(w,n):
    print(f"\nP {n} [{w.side}] {w.hhmmss()} account {w.pos} path {T.path(w)} books {w.books()} sent {[(t,s) for t,s,_ in w.sent]}")
    print("   ",ascii([(a[0],a[1],a[2].split(chr(10))[1][:75]) for a in w.notes][-7:]))
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("till",[(15,30),(15,59,30),(16,10)])
def test_empty_until(tmp_path,monkeypatch,side,till):
    """sale never arrived, account empty until ..."""
    w=start(tmp_path,monkeypatch,side); T.opened(w); w.run(60); w.answer(("never",0)); w.touch()
    import live_copy_world as W
    w.pos_bad=(W.DAY.replace(hour=till[0],minute=till[1],second=(till+(0,))[2]).timestamp(),"empty")
    w.at(16,30); line(w,f"empty until {till}"); T.next_morning(w); w.run(300); line(w,"  next morning")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("after",[45,120,500,800])
def test_owner_buys_after_unknown_sale(tmp_path,monkeypatch,side,after):
    """our sale filled, Webull never knows it; the owner buys one later"""
    w=start(tmp_path,monkeypatch,side); T.opened(w); w.run(60); w.unknown_till=w.wall+5000; w.answer(("lost",0)); w.touch(); w.run(after); T.by_hand(w,up(w)); w.run(900)
    line(w,f"sale filled but unknown, owner buys {after}s later")
@pytest.mark.parametrize("side",["long","short"])
@pytest.mark.parametrize("gap",[20,45,75,200])
def test_account_unread_before_entry(tmp_path,monkeypatch,side,gap):
    """the account cannot be read for `gap` s up to the entry"""
    w=start(tmp_path,monkeypatch,side); w.at(10,14,62-gap if gap<62 else 0) if gap<62 else w.at(10,15-(gap//60)-1,60-(gap%60)+1); w.pos_bad=(w.wall+gap,"raise"); w.at(10,15); w.enter(); w.run(60); line(w,f"unread {gap}s before the entry")
@pytest.mark.parametrize("off",range(0,30,3))
def test_normal_entry_any_phase(tmp_path,monkeypatch,off):
    w=start(tmp_path,monkeypatch,"long"); w.at(10,7,off); lc._MEM["acct_at"]=w.wall; w.at(10,15); w.enter(); line(w,f"normal, phase {off}"); assert w.sides()==["BUY"]
def test_two_trades(tmp_path,monkeypatch):
    w=start(tmp_path,monkeypatch,"long"); w.enter(); w.at(10,10); w.leave(); w.at(10,15); w.enter(); w.run(60); line(w,"exit at 10:10, next entry 10:15")
