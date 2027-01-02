"""tabs.py --list SEED | --part VIEW_KIND --seed N --repo CODE --store http://127.0.0.1:PORT --out FILE.json [--see DIR] [--plant NAME]
LEDGER, NT8 PAPER, WEBULL PAPER, RESULTS and LEADERBOARD (board 437): every clickable thing once, every column head both ways, layout in four widths, figures.
Same rules as expl.py: a COPY of the records, all writes and live addresses refused, a throw-away profile, under 240 seconds. Exit 0 clean, 1 flags, 2 could not run."""
import argparse,http.server,json,os,random,re,sys,threading,time,urllib.request
H=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,H);import see
A=argparse.ArgumentParser();[A.add_argument('--'+a) for a in ('list','part','repo','store','out','plant','see','chrome')];A.add_argument('--seed',type=int,default=1);A.add_argument('--budget',type=int,default=215);a=A.parse_args()
VIEWS=['ledger','nt','webull','results','lead'];CUT=3;SIZES=[(1366,768),(1920,1080),(2560,1300),(3840,1900)]
PARTS=['%s_click%d'%(v,i) for v in VIEWS for i in range(CUT)]+[v+'_heads' for v in VIEWS]+[v+'_look' for v in VIEWS]+['saves_pages','saves_charts']
if a.list:print(json.dumps(PARTS));sys.exit(0)
if a.part[:6]=='saves_':
    import saves;saves.run(a)
T0=time.time();OUT=dict(part=a.part,seed=a.seed,ok=False,flags=[],info={},errs=[],state='COULD NOT RUN');left=lambda:a.budget-(time.time()-T0);VIEW,KIND=a.part.split('_')
def flag(s):
    if s not in OUT['flags'] and len(OUT['flags'])<60:OUT['flags'].append(s)
r=random.Random(a.seed*100+PARTS.index(a.part));THEME=random.Random(a.seed).choice(['dusk','paper','dark'])
STORE=a.store.rstrip('/');assert ':8791' not in STORE,'8791 is the live store'
page=open(a.repo+'/index.html',encoding='utf-8',newline='').read().replace('http://127.0.0.1:8791',STORE);VER=re.search(r"^const VERSION='([^']*)'",page,re.M)[1];OUT['version']=VER
UID=json.load(urllib.request.urlopen(STORE+'/v1/whoami',timeout=60))['uid']
# known faults for the self test: a control that does nothing, a list out of order, two buttons on top of each other, a broken figure
PLANT=dict(dead="const K=V.click;V.click=async n=>{const f=e=>{e.stopImmediatePropagation();e.preventDefault();};['click','change','input','pointerdown','mousedown'].forEach(k=>window.addEventListener(k,f,true));const x=await K(n);['click','change','input','pointerdown','mousedown'].forEach(k=>window.removeEventListener(k,f,true));return x;}",
 order="const S=V.sort;V.sort=async(i,j,n)=>{const t=V.tables()[i];const x=await S(i,j,n);if(x&&x.up!=null)return Object.assign(x,{up:x.up+1,dn:x.dn+1});return x;}",
 figure="const G=V.go;V.go=async v=>{const x=await G(v);document.querySelector('.content').insertAdjacentHTML('beforeend','<div>NaN</div>');return x;}")
class W(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*x,**k):super().__init__(*x,directory=a.repo,**k)
    def do_GET(s):
        if s.path.split('?')[0]!='/index.html':return super().do_GET()
        d=page.encode('utf-8');s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.send_header('Content-Length',str(len(d)));s.end_headers();s.wfile.write(d)
    def log_message(s,*x):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),W);threading.Thread(target=srv.serve_forever,daemon=True).start()
from tabs_common import HOSTS,SIGN
AT=['start',T0]   # the step it is in
ASK=[]   # what the page asked the store for
def route(q):
    u=q.request.url
    if any(h in u for h in HOSTS):return q.abort()
    if u.startswith(STORE):
        ASK.append(u)
        if q.request.method not in('GET','OPTIONS') and '/v1/cmd/get_' not in u:return q.abort()
        if u.endswith('/v1/whoami'):
            z=q.fetch();j=z.json();j['local']=sorted(j.get('pulled') or {});return q.fulfill(response=z,json=j)
    return q.continue_()
class S:
    def __init__(s,p,w=1920,h=1080):
        k=dict(headless=True,args=['--disable-gpu','--disable-gpu-compositing','--renderer-process-limit=1','--js-flags=--max-old-space-size=1100']);k.update(dict(executable_path=a.chrome) if a.chrome else dict(channel='chrome'));s.b=p.chromium.launch(**k)
        s.c=s.b.new_context(viewport=dict(width=w,height=h));s.c.route('**/*',route);pg=s.pg=s.c.new_page();pg.set_default_timeout(60000);s.new=[]
        pg.on('pageerror',lambda e:None if re.search('firebase is not defined|sweep: no token|Failed to fetch',str(e)) else s.new.append(str(e)[:240]));pg.on('dialog',lambda d:d.dismiss());pg.on('popup',lambda q:q.close());s.boot(True)
    def e(s,js,*x):
        AT[:]=[' '.join([js[:44]]+[str(z)[:120] for z in x if len(str(z))<400]),time.time()];z=s.pg.evaluate(js,*x);AT[:]=['between two steps after '+AT[0],time.time()];return z
    def boot(s,fresh=False):
        AT[:]=['opening the page',time.time()];t0=time.time()
        pg=s.pg;u='http://127.0.0.1:%d/index.html?local=1'%srv.server_address[1];ready="typeof subscribeAll==='function'&&typeof renderApp==='function'&&typeof db!=='undefined'&&!!db"
        pg.goto(u,wait_until='domcontentloaded');pg.wait_for_function(ready)
        pg.evaluate("([o,f])=>{localStorage.clear();localStorage.setItem('augurPrefs',JSON.stringify(o));}",[dict(theme=THEME),fresh]);pg.goto(u,wait_until='domcontentloaded');pg.wait_for_function(ready)
        pg.evaluate(SIGN,UID);
        for w in(25,60):   # now and then the page asks for the store before it answers: once more, like a reader who reloads
            try:pg.wait_for_function("()=>window._elLocal===true&&(runHistory||[]).length>100",timeout=w*1000);break
            except Exception:
                if w==60:raise
                pg.evaluate(SIGN,UID)
        pg.add_script_tag(path=H+'/tabs.js')
        if a.plant:pg.evaluate("()=>{"+PLANT[a.plant]+"}")
        s.go();n=-1;t=time.time()
        if VIEW in('nt','webull'):   # the paper trades must be there: without them the page has no list (30 December: heads read while they were still loading)
            pg.wait_for_function("v=>v==='nt'?window._paperLoaded&&!window._paperLoading:window._qqqExecLoaded&&!window._qqqExecLoading",arg=VIEW,timeout=75000);t=time.time()
        while time.time()-t<20:   # until no more rows arrive
            pg.wait_for_timeout(900);m=pg.evaluate("()=>(document.body.innerText||'').length")
            if m==n:break
            n=m
        s.tb=time.time()-t0   # what opening it costs on this PC now
        s.keep=pg.evaluate("()=>JSON.stringify(Object.assign({},localStorage))")
    def go(s):s.still=s.e("v=>V.go(v)",VIEW)
    def back(s):   # as at the start: settings, open boxes, the page itself
        s.pg.keyboard.press('Escape');s.e("k=>{localStorage.clear();const o=JSON.parse(k);for(const x in o)localStorage.setItem(x,o[x]);}",s.keep);s.go()
    def shot(s,n):
        if a.see:see.save(a.see,'%s_%s'%(a.part,n),a.part,VER,s.e(see.JS),s.pg.screenshot(type='jpeg',quality=60,scale='css'))
    def errs(s,w):
        for x in sorted(set(s.new)):flag('%s | page error: %s'%(w,x))
        s.new=[]
def click(s,k):
    L=s.e("n=>V.list(n)",8);N=L['names'];OUT['info'].update(kinds=L['kinds'],different=L['all'],chosen=len(N))
    if len(N)<8:flag('only %d things to click on this page'%len(N))
    r0=random.Random(a.seed);r0.shuffle(N);mine=[x for i,x in enumerate(N) if i%CUT==k];done=0;gone=[];dead=0;loud=0
    s.errs('at the start')
    for i,nm in enumerate(mine):
        if left()<25+s.tb*(i>0 and i%12==0):OUT['info']['not reached']=mine[i:];break
        if i and i%12==0:s.boot()
        q0=len(ASK);x=s.e("n=>V.click(n)",nm)
        if x is None:
            if left()<25+s.tb:OUT['info']['not reached']=mine[i:];break
            s.boot();x=s.e("n=>V.click(n)",nm)
            if x is None:gone.append(nm);continue
        done+=1;w='click '+nm
        if x.get('skip'):continue
        s.errs(w)
        if x['empty']:flag(w+' | the page is empty after it')
        for b in x['broken']:flag(w+' | '+b)
        if not x['still'] and x['quiet']:flag(w+' | the page does not come to rest')
        if x['stop']>1500:flag(w+' | the page stood still for %d ms'%x['stop'])
        loud+=not x['quiet']
        if any(k in nm and any(d in u for u in ASK[q0:]) for k,d in(('data-qqqrefresh','qqq_exec'),('data-paperrefresh','paper_bundle'))):continue   # a refresh that finds nothing new shows nothing: that it asked is its work
        if not x['changed'] and not x['lit']:   # once more on a new page: a click before it can leave a list without rows (29 December: tick all with nothing to tick)
            if left()<25+s.tb:OUT['info']['not reached']=mine[i:];break
            s.boot();y=s.e("n=>V.click(n)",nm)
            if y is None or not(y.get('skip') or y['changed'] or y['lit']):flag(w+' | nothing changes')
        s.back()
    OUT['info'].update(tried=done,not_found_again=gone[:20],changing_by_itself=loud)
def heads(s,k):
    L=s.e("()=>V.heads()");r.shuffle(L);n=0;OUT['info']['heads']=len(L)
    if not L:
        if VIEW in('ledger','webull'):OUT['info']['nothing to sort']='this page has no column head to click'   # not clean, not a fault: said in the report
        else:flag('no column head to click: nothing was sorted')
    for i,(t,j,nm) in enumerate(L):
        if left()<25:OUT['info']['not reached']=[x[2] for x in L[i:]];break
        w='table %d, head %s'%(t,nm);x=s.e("([i,j,n])=>V.sort(i,j,n)",[t,j,nm]);y=s.e("([i,j,n])=>V.sort(i,j,n)",[t,j,nm]);s.errs(w)
        if x and y and x.get('n') and y.get('n'):
            n+=1
            for c,z in(('first click',x),('second click',y)):
                if z.get('words'):continue
                if z['up'] and z['dn']:flag('%s, %s | not one straight list: %d steps up, %d down, begins %s'%(w,c,z['up'],z['dn'],z['first']))
                if z['mid']:flag('%s, %s | empty cells between the figures'%(w,c))
            if VIEW not in('lead','results') and x['key']==y['key'] and ((x.get('words') and not x.get('same')) or x.get('up') or x.get('dn')):flag(w+' | the second click changes nothing')
        s.back()
    OUT['info']['sorted']=n
    if L and not n:flag('no column could be read after sorting')
def lead(s):   # LEADERBOARD: as many strategies before and after a visit to EXPLORE, and no dash that denies saved figures (both were wrong on 29 December)
    t=time.time()
    while time.time()-t<40 and s.e("()=>!!window._runsSlim||window._oldRunsState==='loading'||!(window._oldRuns||[]).length"):s.pg.wait_for_timeout(800)
    s.e("()=>V.still()");L=s.e("()=>V.lead()")['rows'];OUT['info']['strategies']=len(L)
    if len(L)<30:flag('only %d strategies on LEADERBOARD'%len(L))
    for x in L:
        if 'saved no walk-forward' in x['why'] and x['run']:
            d=json.load(urllib.request.urlopen(STORE+'/v1/doc/runs/'+x['run'],timeout=60)).get('data') or {}
            if any(isinstance(f,dict) and f.get('fold') is not None for f in d.get('top10_results') or []):flag('#%s: the dash says no walk-forward figures are saved, the record has them'%x['run'])
        if 'being read' in x['why'] or 'only the name' in x['why'].lower():flag('#%s: its figures are not there after 40 seconds'%x['run'])
    s.e("()=>{window._reP[1]('c2Screen','explore');const p=JSON.parse(localStorage.getItem('augurPrefs')||'{}');p.c2Screen='explore';localStorage.setItem('augurPrefs',JSON.stringify(p));renderApp();}");s.pg.wait_for_timeout(5000);s.go();n=len(s.e("()=>V.lead()")['rows'])
    if n!=len(L):flag('%d strategies, %d after a visit to EXPLORE'%(len(L),n))
def look(s,k):
    n=0
    if VIEW=='lead':lead(s)
    for w,h in SIZES:
        s.pg.set_viewport_size(dict(width=w,height=h));s.pg.wait_for_timeout(700);s.back();s.pg.wait_for_timeout(500)
        for y in(0,1):
            if y:s.e("()=>scrollTo(0,document.body.scrollHeight/2)");s.pg.wait_for_timeout(400)
            q=s.e("()=>V.layout()");n+=q['n']
            for b in q['bad']:flag('%d px | %s'%(w,b))
        if w==1920:
            q=s.e("()=>V.figures()");OUT['info']['rows read']=q['n']
            for b in q['bad']:flag(b)
        s.errs('%d px'%w);s.shot(str(w))
    OUT['info']['measured']=n
    if n<20:flag('only %d things were measured'%n)
def bare(o):return re.sub(r'\d[\d.,:/-]*','#',o) if isinstance(o,str) else [bare(x) for x in o] if isinstance(o,(list,tuple)) else {k:bare(v) for k,v in o.items()} if isinstance(o,dict) else o
def watchdog():   # a page that never answers holds the whole part: say where, before the loop kills it without a word (30 December: webull_click2, twice)
    while time.time()-T0<a.budget+53:time.sleep(1)
    n,t=AT;OUT.update(state='COULD NOT RUN',ok=False,s=int(time.time()-T0),look=dict(theme=THEME),why='still in: %s, since %d s (that step began %d s after the start)'%(n,time.time()-t,t-T0))
    if VIEW=='ledger':OUT.update({k:bare(OUT[k]) for k in('flags','errs','info','why') if k in OUT})
    json.dump(OUT,open(a.out,'w',encoding='utf-8'),ensure_ascii=False,indent=1);os._exit(2)
threading.Thread(target=watchdog,daemon=True).start()
from playwright.sync_api import sync_playwright
try:
    with sync_playwright() as p:
        s=S(p)
        if len(s.e("()=>document.body.innerText"))<300:flag('the page is empty')
        k=int(KIND[5:]) if KIND[:5]=='click' else 0;dict(click=click,heads=heads,look=look)[KIND.rstrip('0123456789')](s,k)
        try:s.shot('end')
        except Exception as e:OUT['see']=str(e)[:120]
    m,n=len(OUT['info'].get('not reached') or []),OUT['info'].get('tried',OUT['info'].get('sorted')) or 0
    if m>(m+n)/4 and not OUT['flags']:raise RuntimeError('too slow: %d of %d not reached'%(m,m+n))   # a page hardly looked at is not a clean page; a few left over come in another round, the order is drawn anew
    OUT['state']='DONE';OUT['ok']=not OUT['flags']
except Exception as e:OUT['why']=repr(e)[:700]
if VIEW=='ledger':OUT.update({k:bare(OUT[k]) for k in('flags','errs','info','why') if k in OUT})   # the real account: a flag names the fault and the column, never a figure
OUT['s']=int(time.time()-T0);OUT['look']=dict(theme=THEME);json.dump(OUT,open(a.out,'w',encoding='utf-8'),ensure_ascii=False,indent=1);print(json.dumps(OUT,ensure_ascii=False,indent=1)[:9000]);sys.stdout.flush();os._exit(0 if OUT['ok'] else 1 if OUT['state']=='DONE' else 2)
