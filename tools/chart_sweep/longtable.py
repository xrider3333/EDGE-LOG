"""longtable.py settings.json [--old] : board 403 on EXPLORE. Settings and browser as labels.py (this file runs its opening part). Reads only.
1. The count beside ALL (STRATEGY): two openings end on the same number, and a smaller number on the way there says 'so far'.
2. WINDOWED ROWS off, ORDER by result, every row (6,000 and more): rows are on screen within 2 s of the table, after Ctrl+F all rows come in, each once and in order,
   also after a sort click and while scrolling. --old draws all rows in one go, as before: it only prints how long the table stood empty.
Exit 0 = nothing found, 1 = faults, 2 = could not run (also when the chat tests did not load: then the table is too short to say anything)."""
import os,sys
P=os.path.join(os.path.dirname(os.path.abspath(__file__)),'labels.py');T=open(P,encoding='utf-8').read().replace('\r\n','\n')
def cut(a,b):
    global T
    assert T.count(a)==1,'labels.py has changed: '+a[:60];T=T.replace(a,b)
cut("pg.evaluate(SH['SIGNIN'],uid)\n","pg.evaluate(SH['SIGNIN'],uid);pg.evaluate(HOOK,'--old' in sys.argv)\n")
i=T.index("        BASE=[");j=T.index("        b.close()\n");k=T.index("    print('RESULT'");e=T.index("try:rc=main()")
HOOK=r"""old=>{window._monTok=()=>Promise.resolve('sweep');if(old)window._reAllRows=1;const L=window.__L={cnt:[],tab:0,row:0,gap:0,was:0,rec:0};
 const seen=()=>{const s=document.querySelector('[data-rexp] [data-rescroll]');if(!s||getComputedStyle(s).visibility==='hidden')return 0;const b=s.getBoundingClientRect(),h=s.querySelector('thead');const y=b.top+(h?h.getBoundingClientRect().height:0)+12;
  const e=document.elementFromPoint(b.left+Math.min(200,b.width/2),y);return e&&e.closest('tr[data-rerow]')?1:0};window.__seen=seen;
 const f=()=>{const t=performance.now(),e=document.querySelector('[data-rexp] [data-refam=""]'),n=(Object.values(window._reVTbl||{})[0]||{}).n||0;
  if(e){const x=e.textContent.trim();if((L.cnt[L.cnt.length-1]||[])[1]!==x)L.cnt.push([Math.round(t),x])}
  if(document.querySelector('[data-rexp] [data-rescroll]')&&n>0){if(!L.tab)L.tab=t;if(seen())L.was=t;else L.gap=Math.max(L.gap,t-(L.was||L.tab))}
  requestAnimationFrame(f)};requestAnimationFrame(f)}"""
BODY=r'''
        LOADED="()=>{const r=(window._recMon||{}).all;return window._oldRunsState==='idle'&&!!r&&(r.state==='err'||(r.state==='ok'&&r.older!=='busy'))}"
        TAB="()=>{const T=window._reVTbl.__merged__;if(!T)return null;const k=[...document.querySelectorAll('[data-rescroll=__merged__] tr[data-rerow]')].map(r=>r.dataset.rerow);return {n:T.n,in:k.length,twice:k.length-new Set(k).size,order:k.length===T.n&&k.every((x,i)=>x===T.keys[i]),full:!!T.full}}"
        def base(**o):
            pg.evaluate("o=>{const p=JSON.parse(localStorage.getItem('augurPrefs')||'{}');Object.keys(p).filter(k=>/^(res|reSort)/.test(k)).forEach(k=>delete p[k]);p.resFilt='{}';p.c2Screen='explore';p.c2Month='all';p.resSrc='all';Object.assign(p,o);localStorage.setItem('augurPrefs',JSON.stringify(p))}",o)
            pg.reload(wait_until='domcontentloaded');show();pg.wait_for_function(LOADED,timeout=120000);pg.wait_for_timeout(4000)
        ends=[]
        for n in (1,2):
            base();L=pg.evaluate("()=>window.__L.cnt");num=lambda x:int((re.findall(r'\d+',x.replace(',',''))or[-1])[0]);end=L[-1][1] if L else '';ends.append(num(end));print('opening',n,L,flush=True)
            if 'so far' in end.lower():fault('the count still says so far after everything is read',L)
            if any(num(x)!=num(end) and 'so far' not in x.lower() for _,x in L):fault('an unfinished count without so far',L)
            V=[num(x) for _,x in L if num(x)>=0]
            if any(b<a for a,b in zip(V,V[1:])):fault('the count went down',L)
        if ends[0]!=ends[1]:fault('two openings, two counts beside ALL',ends)
        def filled(w,sec=240):
            pg.keyboard.press('Control+f')   # since board 407 a page search brings all rows in, not every redraw
            t=time.time();z=None
            while time.time()-t<sec:
                z=pg.evaluate(TAB)
                if z and z['full']:break
                pg.wait_for_timeout(500)
            print(w,z,'after %d s'%(time.time()-t),flush=True)
            if not(z and z['full'] and z['order'] and not z['twice']):fault(w+': not every row once and in order',z)
        base(resVirt=False,resOrd='res',resView='one');z=pg.evaluate(TAB);L=pg.evaluate("()=>({first:Math.round(window.__L.was-window.__L.tab),empty:Math.round(window.__L.gap)})");print('long table',z,'longest time without a row on screen',L['empty'],'ms',flush=True)
        if not z or z['n']<5000:raise RuntimeError('only %s rows: the chat tests did not load, this check says nothing'%(z and z['n']))
        if '--old' in sys.argv:b.close();return 0
        if L['empty']>2000:fault('the table stood empty for more than 2 s',L)
        filled('all rows after opening')
        for key in ('roc30','mar'):
            pg.evaluate("k=>{window.__L.gap=0;window.__L.was=performance.now();document.querySelector('[data-rexp] th[data-resort=\"'+k+'\"]').click()}",key);pg.wait_for_timeout(2500);g=pg.evaluate("()=>[Math.round(window.__L.gap),window.__seen()]");print('sort',key,g,flush=True)
            if g[0]>2000 or not g[1]:fault('sort '+key+': table empty',g)
            for y in (3000,40000,90000,500):
                pg.evaluate("y=>{document.querySelector('[data-rescroll=__merged__]').scrollTop=y}",y);pg.wait_for_timeout(700)
                if not pg.evaluate("()=>window.__seen()"):fault('sort %s, scrolled to %d: no row on screen'%(key,y),pg.evaluate(TAB))
            filled('all rows after sort '+key)
        r=pg.evaluate("()=>{const t=document.querySelector('[data-rescroll=__merged__] tr[data-rerecopen]');if(!t)return null;t.click();const n=t.nextElementSibling;return !!(n&&n.hasAttribute('data-rerecdet'))}")
        if r is not True:fault('the details of a chat test do not open',r)
'''
T=T[:i]+BODY.lstrip('\n')+T[j:k]+"    print('RESULT',len(F),'faults |',int(time.time()-T0),'s');return 1 if F else 0\n"+T[e:]
exec(compile(T,P,'exec'))
