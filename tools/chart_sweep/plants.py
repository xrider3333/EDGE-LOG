"""Known faults for the CHARTS checks: do they see anything? Each one is written into the test copy of the page (srv.py, CHART_PLANT), one short
part then runs, and it must say something that fits the fault. Nothing touches the live page.
  python -X utf8 plants.py --wt <checkout> --shared <price files> --out DIR [--only a,b] [--clean]     (--clean: the same parts without the fault)
name: (steps and settings of the part, what the flag must say, [(text in the page, text put in its place)]). The text must stand in the page exactly
once: a page that changed there makes the proof 'could not run', and the round does not count until the plant is repaired."""
H=lambda f,arg,body:("const %s=%s=>{"%(f,arg),"const %s=%s=>{%s"%(f,arg,body))
def W(f,arg,call,body,a=''):return ("const %s=%s%s=>{"%(f,a,arg),"const %s=%s%s=>{%s};const %s_pl=%s%s=>{"%(f,a,arg,body.replace('@',f+'_pl('+call+')'),f,a,arg))
CSS=lambda c:("window._mcPickT=k=>mcPick(k);","window._mcPickT=k=>mcPick(k);document.head.insertAdjacentHTML('beforeend','<style>%s</style>');"%c)
PLANTS={
 'dead setting':(dict(only=['set']),r'\bmT\b',[H('mcSetVal','(k,v)',"if(k==='mT')return;")]),
 'setting moves another':(dict(only=['set']),r'mT also changed',[W('mcSetVal','(k,v)','k,v',"@;const W=MC.setW,P=W&&MC.P[W.i];if(P&&k==='mT')P.set=Object.assign({},P.set,{mB:3})")]),
 'dead study input':(dict(only=['ind'],ind=['rsi']),r'rsi\.len',[H('mcIsVal','(P,k,key,v)',"if(k==='rsi'&&key==='len')return;")]),
 'study Cancel keeps':(dict(only=['ind'],ind=['rsi']),r'rsi.*[Cc]ancel|[Cc]ancel.*rsi',[("if(ok===false){let o=null;","if(ok===false){return;let o=null;")]),
 'study Defaults keep':(dict(only=['ind'],ind=['rsi']),r'rsi \{',[("Q.ip=Object.assign({},Q.ip||{});delete Q.ip[W.k];mcIsApply(Q);mcIsPaint();","mcIsPaint();")]),
 'undo does nothing':(dict(only=['draw'],draw=['hline']),r'undo did nothing',[("const mcUndo=()=>mcHistGo(-1);","const mcUndo=()=>{};")]),
 'drawing not stored':(dict(only=['draw'],draw=['hline']),r'not in the drawing store',[("else localStorage.setItem(mcDKey(m),js);}","else void 0;}")]),
 'colour moves the width':(dict(only=['mx'],mx=['trend']),r'also changed',[H('mcDSave','(m,noHist)',"mcDGet(m).forEach(d=>{if(d.c==='#F23645')d.w=4;});")]),
 'text under the scale':(dict(only=['ovl']),r'price scale|runs out',[CSS('[data-mcro] [data-mclr]>span{padding-right:1200px!important}')]),
 'text over text':(dict(only=['ovl']),r'on top of',[CSS('[data-mcro] [data-mclr]{height:3px!important;min-height:0!important}')]),
 'text cut off':(dict(only=['ovl']),r'cut off',[CSS('[data-mcro] [data-mclr]>span{max-width:22px!important;text-overflow:clip!important;white-space:nowrap!important;overflow:hidden!important;display:inline-block!important}')]),
 'charts overlap':(dict(only=['lay'],keys=['4']),r'overlap',[CSS('[data-mcgrid]>*{margin-left:-60px!important}')]),
 'wrong day beside':(dict(only=['jsync'],jtr=[],jdays=['2026-12-14']),r'daily click',[("mcVis().forEach(Q=>{if(Q!==P&&!shows(Q))mcTShow(Q,t);});};","mcVis().forEach(Q=>{if(Q!==P&&!shows(Q))mcTShow(Q,t-10800);});};")]),
 'lost on reload':(dict(only=['persist'],keepCheck=1),r'cur',[("localStorage.setItem('el_mc',JSON.stringify(mcSnap()));","localStorage.setItem('el_mc',JSON.stringify(Object.assign(mcSnap(),{cur:'cross'})));")]),
 'wrong best price':(dict(only=['exc']),r'minute bars',[("const h=+b.h,l=+b.l;if(hi==null","const h=+b.h+1,l=+b.l;if(hi==null")]),
 'mark off its candle':(dict(only=['tmode'],tm=['t1']),r'OFF|line',[H('baFit','(P,b,t,px)',"if(num(px)!=null)return 60;")]),
 'note one bar late':(dict(only=['note']),r'sits on bar',[W('cnIdx','(P,t)','P,t',"const i=@;return i<0?i:i+1")]),
 'wrong last price':(dict(only=['wl']),r'row',[("'+q.last.toFixed(2)+'</span><span style=\"color:'+c+';min-width:46px","'+(q.last+1).toFixed(2)+'</span><span style=\"color:'+c+';min-width:46px")]),
 'page error':(dict(only=['wander'],walk=11,walkSec=25),r'planted',[H('mcSetTf','tf',"setTimeout(()=>{throw new Error('planted');},40);")]),
 'another market':(dict(only=['wander'],walk=11,walkSec=80),r'chosen market',[H('mcSetSym','s',"s=s==='NQ'?'ES':'NQ';")]),
 'sync leaves one behind':(dict(only=['sync']),r'symbol sync on',[("const T=MC.cfg.sync.sym?MC.P:[MC.P[MC.act]];","const T=MC.cfg.sync.sym?MC.P.slice(0,2):[MC.P[MC.act]];")]),
 'replay shows the future':(dict(only=['rpd'],rp=['@a']),r'picked',[("MC.R.T=mcREnd(B[k].time,n);","MC.R.T=mcREnd(B[k].time,n)+n*60;")]),
 'silent alert':(dict(only=['alb']),r'in the log',[H('mcAlerts','P',"return;")]),
 'first click wins':(dict(only=['last'],last=[['1Y','5D']]),r'clicked slowly',[W('mcRng','k','k',"if(k==='1Y'&&!window._pl){window._pl=1;setTimeout(()=>{mcRng_pl(k);window._pl=0;},1600);}return @",'async ')]),
 'owner setup not back':(dict(only=['wsT']),r'after leaving|leaving changed',[("return mcOpen(o);};   // mcClose keeps","return Promise.resolve(mcOpen(o)).then(r=>{mcInd('cci');return r;});};   // mcClose keeps")]),
 'view thrown away':(dict(only=['fwd']),r'bars: ',[W('mcFwd','P','P',"const n=(P.bars||[]).length,r=await @;await new Promise(q=>setTimeout(q,400));if((P.bars||[]).length>n&&P.lr)mcRange(P,P.lr.from+150,P.lr.to+150);return r",'async ')]),
 # the steps that had none of their own (29 December, second half)
 'wrong trade opens':(dict(only=['trade'],trMax=2),r'trade: (?!row)',[("const mcTrGo=no=>{const r=mcTrAll().find(q=>String(q._no)===String(no));","const mcTrGo=no=>{const La=mcTrAll(),ia=La.findIndex(q=>String(q._no)===String(no)),r=La[(ia+1)%La.length];")]),
 'wrong trade result':(dict(only=['trade'],trMax=1),r'lacks dollars',[("(+r._usd>=0?'+$':'-$')+Math.abs(+r._usd).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'</b>':'')+(pts!=null","(+r._usd>=0?'+$':'-$')+Math.abs(+r._usd+1).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'</b>':'')+(pts!=null")]),
 'newest trade at the end':(dict(only=['newest']),r'not on top',[("L.filter(r=>r._pb.instrument===m)).slice().reverse();};","L.filter(r=>r._pb.instrument===m)).slice();};")]),
 'trade result too early':(dict(only=['rtt']),r'before it happened|before its entry',[H('mcRtTr','(P,x)','return x;')]),
 'unread minutes not said':(dict(only=['minf']),r'says so',[("P.exNo='best / worst price not known: minute bars did not load';","P.exNo=' ';")]),
 'note changes not kept':(dict(only=['wsN']),r'not kept|back in',[H('mcWsStore','()',"return;")]),
 'setups mixed up':(dict(only=['wsHop']),r'shows obv|A shows',[W('mcWsLoad','w','w',"const r=@;if(r&&Array.isArray(r.ind)&&r.ind.indexOf('obv')<0)r.ind=r.ind.concat(['obv']);return r")]),
 'template lost':(dict(only=['keep']),r'template:',[H('mcItLoad','n',"return;")]),
 'panel not remembered':(dict(only=['rail']),r'not stored',[H('mcRlSv','()',"return;")]),
 'hours button dead':(dict(only=['bar']),r'ETH',[H('mcEth','(Pa,v)',"return;")]),
 'heatmap switch dead':(dict(only=['hv']),r'hvol mode',[H('mcIsVal','(P,k,key,v)',"if(k==='hvol'&&key==='mode')return;")]),
 'day line colour dead':(dict(only=['cond']),r'brkC',[H('mcSetVal','(k,v)',"if(k==='brkC')return;")]),
 'arrow text switch dead':(dict(only=['cond2']),r'execLbl',[H('mcSetVal','(k,v)',"if(k==='execLbl')return;")]),
 'countdown a minute off':(dict(only=['live']),r'bar end',[W('mcBarEnd','(P,t)','P,t',"return @+60")]),
 '1s chart without limit':(dict(only=['oneS']),r'max 3600',[("const MC_1S_MAX=3600;","const MC_1S_MAX=36000;")]),
 '1s bars off the file':(dict(only=['real1']),r'differ from the file',[W('mcDraw','(P,keep)','P,keep',"@;if(P.tf==='1s')(P.bars||[]).slice(-50).forEach(b=>{if(!b._pl){b._pl=1;b.close+=0.25;}})")]),
 'hidden chart moved':(dict(only=['hid']),r'came back as',[("mcRange(P,q.from+k,q.to+k,{n:q.n,from:q.from,to:q.to});","mcRange(P,q.from+k-40,q.to+k-40);")]),
 'redraw after closing':(dict(only=['late']),r'then close',[W('mcInd','(k,menu)','k,menu',"setTimeout(()=>{MC.P[MC.act].chart.timeScale();},40);return @")]),
 'old lines while loading':(dict(only=['loadc']),r'old lines',[("P.cs.__dh=P.vs.__dh=P.vw.__dh=null;mcWipe(P);","P.cs.__dh=P.vs.__dh=P.vw.__dh=null;")]),
 'library guard off':(dict(only=['lib']),r'guard',[H('lwGuard','C',"return C;")]),
 'line out of view':(dict(only=['xh']),r'out of view',[("if(inn)P.chart.setCrosshairPosition(q.px,q.t,P.cs);","if(q)P.chart.setCrosshairPosition(q.px,q.t,P.cs);")]),
 'line one bar off':(dict(only=['xho']),r'mouse NQ',[W('mcXhBar','(Q,t,t0,nP)','Q,t,t0,nP',"const j=@;return j==null?j:Math.max(0,j-1)")]),
 'redraw moves the view':(dict(only=['room']),r'view moved',[("else if(keep==='stay'&&lr){const k=first==null?0:Math.max(0,P.bars.findIndex(b=>b.time>=first));mcRange(P,lr.from+k,lr.to+k,","else if(keep==='stay'&&lr){const k=first==null?0:Math.max(0,P.bars.findIndex(b=>b.time>=first));mcRange(P,lr.from+k-12,lr.to+k-12,")]),
 'newest loses to a read':(dict(only=['ndr']),r'still went to',[("live=()=>mcAlive()&&Q.jumpTok===tok;Q.jumpD=d;","live=()=>mcAlive();Q.jumpD=d;")]),
 'slow click lost':(dict(only=['slow']),r'shows',[("live=()=>mcAlive()&&Q.jumpTok===tok;Q.jumpD=d;","live=()=>mcAlive()&&Q.jumpTok===tok&&Date.now()-t0<400;Q.jumpD=d;")]),
 'a day left out':(dict(only=['days10'],days=['2026-12-22'],fwd=['2026-12-15']),r'on file and not on the chart',[("r=await P.src.more({},ds[0]);break;}","r=await P.src.more({},addDay(ds[0],-1));break;}")]),
 'study sees the future':(dict(only=['rps'],rps=['ma']),r' ma at',[W('mcDraw','(P,keep)','P,keep',"@;if(P.rT!=null&&P.ma2&&P.all){const D=P.ma2.data(),l=D[D.length-1],n=P.all[P.bars.length];if(l&&l.value!=null&&n)P.ma2.update({time:l.time,value:(l.value+n.close)/2});}")]),
 'Compare shows the future':(dict(only=['cmp'],cmpPart='r'),r'steps wrong',[H('mcCmpAt','(P,Z,T)',"return P.cmpB;")]),
 'refresh brings nothing':(dict(only=['fresh']),r'no newer bar|still ends',[("const mcFreshen=async(P,seq,ld)=>{","const mcFreshen=async(P,seq,ld)=>{return 0;")]),
 'fast clicks end wrong':(dict(only=['fast']),r'ended on',[W('mcSetTf','tf','tf',"clearTimeout(window._plT);window._plT=setTimeout(()=>{if(tf==='5m')mcSetTf_pl('15m');},300);return @")]),
}
def put(h,name):
    for a,b in PLANTS[name][2]:
        if h.count(a)!=1:raise ValueError('the page has this text %d times: %s'%(h.count(a),a[:80]))
        h=h.replace(a,b)
    return h
def main():
    import argparse,json,os,re,sys,time;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import parts
    a=argparse.ArgumentParser();[a.add_argument('--'+k) for k in('wt','shared','cfg','out','only')];a.add_argument('--clean',action='store_true');a=a.parse_args();os.makedirs(a.out,exist_ok=True)
    cfg=json.load(open(a.cfg)) if a.cfg else dict(n=1,sym='NQ',tf='5m',bar='2026-12-16 11:00',lay='1',eth=True,keys=['4','1'],trade='RT:t1',tm=['t1'],jtr=['t5','t3'],jsym='MNQ',pv=0,seed=1,pick=0,theme='paper',size=[1500,900])
    page=open(os.path.join(a.wt,'index.html'),encoding='utf-8',newline='').read();rc=0
    for n in PLANTS:
        if a.only and n not in a.only.split(','):continue
        o,want,_=PLANTS[n];f=os.path.join(a.out,n.replace(' ','_')+('.clean' if a.clean else ''));t=time.time();r=dict(plant=n,seen=None,says=[])
        try:
            if not a.clean:put(page,n);os.environ['CHART_PLANT']=n
            else:os.environ.pop('CHART_PLANT',None)
            p,port=parts.server(a.wt,a.shared)
            try:d=parts.run(os.path.basename(f),o,cfg,port,a.out)
            finally:p.terminate();os.environ.pop('CHART_PLANT',None)
            L=['%s: %s'%(k,x) for k,v in d['flags'].items() for x in v]+['error: '+x for x in d['errs']]
            r['says']=[x[:260] for x in L if re.search(want,x)][:3];r['all']=[x[:260] for x in L][:20]
            r['seen']=None if d['step']!='done' or [x for x in d['errs'] if x.startswith('RUNNER')] else bool(r['says']);r['step']=d['step']
        except Exception as e:r['why']='%s: %s'%(type(e).__name__,str(e)[:200])
        r['sec']=round(time.time()-t);json.dump(r,open(f+'.proof','w',encoding='utf-8'),ensure_ascii=False,indent=1);print('%-26s %s %d s %s'%(n,{None:'COULD NOT RUN',True:'SEEN',False:'NOT SEEN'}[r['seen']],r['sec'],(r['says'] or r.get('all') or [r.get('why') or r.get('step')])[:3]),flush=True);rc=rc or r['seen'] is not True
    return int(rc)
if __name__=='__main__':raise SystemExit(main())
