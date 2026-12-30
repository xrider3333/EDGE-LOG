"""Known faults for the CHARTS checks: do they see anything? Each one is written into the test copy of the page (srv.py, CHART_PLANT), one short
part then runs, and it must say something that fits the fault. Nothing touches the live page.
  python -X utf8 plants.py --wt <checkout> --shared <price files> --out DIR [--only a,b] [--clean]     (--clean: the same parts without the fault)
name: (steps and settings of the part, what the flag must say, [(text in the page, text put in its place)]). The text must stand in the page exactly
once: a page that changed there makes the proof 'could not run', and the round does not count until the plant is repaired."""
H=lambda f,arg,body:("const %s=%s=>{"%(f,arg),"const %s=%s=>{%s"%(f,arg,body))
def W(f,arg,call,body,a=''):return ("const %s=%s%s=>{"%(f,a,arg),"const %s=%s%s=>{%s};const %s0=%s%s=>{"%(f,a,arg,body.replace('@',f+'0('+call+')'),f,a,arg))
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
 'first click wins':(dict(only=['last'],last=[['1Y','5D']]),r'clicked slowly',[W('mcRng','k','k',"if(k==='1Y'&&!window._pl){window._pl=1;setTimeout(()=>{mcRng0(k);window._pl=0;},1600);}return @",'async ')]),
 'owner setup not back':(dict(only=['wsT']),r'after leaving|leaving changed',[("return mcOpen(o);};   // mcClose keeps","return Promise.resolve(mcOpen(o)).then(r=>{mcInd('cci');return r;});};   // mcClose keeps")]),
 'view thrown away':(dict(only=['fwd']),r'bars: ',[W('mcFwd','P','P',"const n=(P.bars||[]).length,r=await @;await new Promise(q=>setTimeout(q,400));if((P.bars||[]).length>n&&P.lr)mcRange(P,P.lr.from+150,P.lr.to+150);return r",'async ')]),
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
