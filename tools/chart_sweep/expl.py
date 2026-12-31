"""expl.py --list SEED | --part NAME --seed N --repo CODE --store http://127.0.0.1:PORT --out FILE.json [--plant NAME] [--see DIR]
EXPLORE rounds (order of 29 December 2026): one part of one round, under 240 seconds, one hidden Chrome. Reads only: the page runs on a COPY of the records
(never port 8791), every write to the store and every live address is refused, settings live in a throw-away browser profile.
Exit 0 = clean, 1 = flags, 2 = could not run. --plant puts a known fault into the page: the part must then turn red."""
import argparse,http.server,json,os,random,re,sys,threading,time,urllib.request
H=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,H);import see
LAST=[];A=argparse.ArgumentParser();[A.add_argument('--'+a) for a in ('list','part','repo','store','out','plant','see','chrome')];A.add_argument('--seed',type=int,default=1);A.add_argument('--budget',type=int,default=215);a=A.parse_args()
NC=6;SIZES=[(1366,768),(1920,1080),(2560,1300),(3840,1900)]
PARTS=['ctl%d'%i for i in range(NC)]+['src','sort0','sort1','sort2','sort3','head']+['lay%d'%w for w,_ in SIZES]+['fig','dots','fps']
if a.list:print(json.dumps(PARTS));sys.exit(0)
T0=time.time();OUT=dict(part=a.part,seed=a.seed,ok=False,flags=[],info={},errs=[],state='COULD NOT RUN');left=lambda:a.budget-(time.time()-T0)
def flag(s):
    if s not in OUT['flags'] and len(OUT['flags'])<60:OUT['flags'].append(s)
def flags(w,r):
    for b in r.get('bad',[]):flag('%s | %s'%(w,b))
def save():json.dump(OUT,open(a.out,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
r=random.Random(a.seed)   # another look each round, the same for all parts of it
THEME=r.choice(['dusk','paper','dark']);FAMS=r.sample(['NOISE','ORB','ENGU-Q','TTM','DIP'],2)
BASE=dict(c2Screen='explore',c2Month='all',resScope='all',resSrc='all',resSrcT=None,resVirt=r.random()<.5,resView='one',resFilt='{}',theme=THEME,resCols='key',resOrd='res',reSortK='',reSortRev=False,resMinTrd=0,resFail='0',resColF={},rxColOrd=None,rxColHide=None,rxFrz=None,resColW={},resSplitRun=False)
from playwright.sync_api import sync_playwright
STORE=a.store.rstrip('/');assert ':8791' not in STORE,'8791 is the live store'
get=lambda u:json.load(urllib.request.urlopen(STORE+'/v1/'+u,timeout=60))
page=open(a.repo+'/index.html',encoding='utf-8',newline='').read().replace('http://127.0.0.1:8791',STORE)
VER=re.search(r"^const VERSION='([^']*)'",page,re.M)[1];OUT['version']=VER
def door(x,y,must=1):
    global page
    if page.count(x)!=1:
        if must:raise SystemExit('the page has changed, place not found: '+x[:70])
        return
    page=page.replace(x,y)
door('window._reFunCtx={def:_reColDef,','window._reFunCtx={rows:_reFunRows,def:_reColDef,')
door('window._reFunCtx={rows:_reFunRows,','window._reFunCtx={failHid:_reFailHid,rows:_reFunRows,')
door('window._reVwGeom={k:_vwK,L:L','window._rePtsX=pts.map(p=>({k:p.st.key+":"+p.r.n,x:p.x,y:p.y,pin:!!(p._pinX||p._pinY)}));window._reVwGeom={k:_vwK,L:L')
PLANT={'sort':"setTimeout(()=>{const o=X.order;X.order=(n,k)=>{X.tables().forEach(t=>{const R=X.rows(t);if(R.length>9)R[2].parentNode.insertBefore(R[R.length-1],R[2]);});return o(n,k);};},0)",
 'strip':"document.head.insertAdjacentHTML('beforeend','<style>[data-rexp] [data-rescroll]{padding-right:0!important}[data-rexp] table[data-retbl]{zoom:.8!important}</style>')",
 'wide':"document.head.insertAdjacentHTML('beforeend','<style>[data-rexp] th[data-recol=\"PF\"],[data-rexp] th[data-recol=\"TRADES\"]{min-width:190px!important;width:190px!important}</style>')",
 'failed':"(()=>{const s=X.story;X.story=async()=>{const M=X.raw();X.raw=()=>M;const c=await X.count();const e=c.dots.map(k=>M.get(k)).find(x=>x&&x.r);if(!e)return s();const t=e.r.tone;e.r.tone='fail';X._plant=1;const o=await s();e.r.tone=t;return o;};})()",
 'figure':"(()=>{const g=window.X.val;X.val=(k,e)=>k==='roc'&&e.r&&!X._p?(X._p=1,446):(k==='trd'&&X._p===1?(X._p=2,12):g(k,e));})()",
 'dot':"(()=>{const f=()=>{document.querySelectorAll('[data-rexp] [data-redots]').forEach(g=>g.setAttribute('transform','translate(25 0)'));requestAnimationFrame(f)};f()})()",
 'under':"(()=>{const u=X.under;X.under=()=>{X.tables().forEach(t=>X.rows(t).slice(0,5).forEach(r=>r.appendChild(r.cells[4])));return u();};})()",
 'slow':"document.addEventListener('mousemove',()=>{const t=performance.now();while(performance.now()-t<180);},true);document.addEventListener('wheel',()=>{const t=performance.now();while(performance.now()-t<180);},true)",
 'dead':"document.addEventListener('click',e=>{if(e.target.closest&&e.target.closest('[data-remintrd],[data-resaxis],[data-rescols],[data-resfail]')){e.stopImmediatePropagation();}},true)"}
class W(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*x,**k):super().__init__(*x,directory=a.repo,**k)
    def do_GET(s):
        if s.path.split('?')[0]!='/index.html':return super().do_GET()
        d=page.encode('utf-8');s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.send_header('Content-Length',str(len(d)));s.end_headers();s.wfile.write(d)
    def log_message(s,*x):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),W);threading.Thread(target=srv.serve_forever,daemon=True).start()
HOSTS=('firestore.googleapis','identitytoolkit','securetoken','firebaseinstallations','google-analytics','googletagmanager',':8791')
SIGN="""u=>{currentUser={uid:u,email:'sweep@local',displayName:'sweep',getIdToken:()=>Promise.reject(new Error('sweep: no token')),isAnonymous:false};try{Object.defineProperty(auth,'currentUser',{get:()=>currentUser,configurable:true});}catch(e){}window._elLocalP=null;subscribeAll(u);}"""
def route(q):
    u=q.request.url
    if any(h in u for h in HOSTS):return q.abort()
    if u.startswith(STORE):
        if q.request.method not in('GET','OPTIONS') and '/v1/cmd/get_' not in u:return q.abort()
        if u.endswith('/v1/whoami'):
            z=q.fetch();j=z.json();j['local']=sorted(j.get('pulled') or {});return q.fulfill(response=z,json=j)
    return q.continue_()
class S:
    def __init__(s,p,w=1920,h=1080,pr=None):
        k=dict(headless=True,args=['--disable-gpu','--disable-gpu-compositing','--renderer-process-limit=1','--js-flags=--max-old-space-size=1100']);k.update(dict(executable_path=a.chrome) if a.chrome else dict(channel='chrome'));s.b=p.chromium.launch(**k)   # memory (29 December: 2.6 to 3.8 GB a part)
        s.c=s.b.new_context(viewport=dict(width=w,height=h));s.c.route('**/*',route);pg=s.pg=s.c.new_page();pg.set_default_timeout(60000)
        pg.on('pageerror',lambda e:None if 'firebase is not defined' in str(e) else OUT['errs'].append(str(e)[:240]));pg.on('dialog',lambda d:d.dismiss())
        s.base=dict(BASE,**(pr or {}));LAST[:]=[s];s.boot(True)
    def boot(s,fresh=False):
        pg=s.pg;u='http://127.0.0.1:%d/index.html?local=1'%srv.server_address[1];ready="typeof subscribeAll==='function'&&typeof renderApp==='function'&&typeof db!=='undefined'&&!!db"
        pg.goto(u,wait_until='domcontentloaded');pg.wait_for_function(ready)
        if fresh:
            pg.evaluate("o=>{const p=JSON.parse(localStorage.getItem('augurPrefs')||'{}');Object.assign(p,o);localStorage.setItem('augurPrefs',JSON.stringify(p));}",s.base);pg.goto(u,wait_until='domcontentloaded');pg.wait_for_function(ready)
        pg.evaluate("()=>{activeTab='augur';augurSub='cmp2'}");pg.evaluate(SIGN,UID);
        for w in(25,60):   # now and then the page asks for the store before it answers: once more, like a reader who reloads
            try:pg.wait_for_function("()=>window._elLocal===true&&(runHistory||[]).length>100",timeout=w*1000);break
            except Exception:
                if w==60:raise
                pg.evaluate(SIGN,UID)
        pg.evaluate("()=>renderApp()")
        pg.wait_for_function("()=>document.querySelectorAll('[data-rexp] tr[data-rerow]').length>5||document.querySelectorAll('[data-rexp] table').length>2");pg.add_script_tag(path=H+'/expl.js')
        n=None;same=0;t=time.time()   # until the same rows and dots stand there for 5 seconds: the saved runs come in light first and lose their failed ones when the rest arrives
        while time.time()-t<110:
            pg.evaluate("()=>X.still(8000)");m=pg.evaluate("()=>X.count().then(c=>[X.raw().size,c.rowKeys.length,c.dots.length,!window._runsSlim&&window._oldRunsState!=='loading'&&(window._oldRuns||[]).length>0])");same=same+1 if m==n else 0;n=m
            if same>=4 and m[3]:break
            pg.wait_for_timeout(1000)
        if not n[3]:raise RuntimeError('the older runs have not arrived after 110 seconds: nothing tested')   # a busy PC: tried again, not a fault of the page
        OUT['info']['ready after s']=round(time.time()-t);n=n[0];s.tidy()
        pg.evaluate("()=>X.snap()")
        OUT['info']['tests']=n
        if n<(100 if 'fam' in str(s.base.get('resFilt')) else 500):flag('only %s tests on the board'%n)
        if a.plant:
            if a.plant not in PLANT:raise SystemExit('no such plant')
            pg.evaluate('()=>{'+PLANT[a.plant]+'}');pg.wait_for_timeout(300)
    def e(s,js,*x):return s.pg.evaluate(js,*x)
    def tidy(s,every=1):   # let go of what earlier steps left behind, or a long part grows by 700 MB
        s.k=getattr(s,'k',0)+1
        if s.k%every:return
        try:
            if getattr(s,'cdpg',None) is not s.pg:s.cdp=s.c.new_cdp_session(s.pg);s.cdpg=s.pg
            s.cdp.send('HeapProfiler.collectGarbage')
        except Exception:s.cdpg=None
    def set(s,**o):
        s.tidy(4)
        if not s.e("o=>X.set(o)",o):flag('the page does not come to rest after '+json.dumps(o)[:120])
    def reset(s):   # every setting as it was at the start, also those only a click sets
        s.tidy(4)
        if not s.e("()=>X.back()"):flag('the page does not come to rest after going back to the start')
    def click(s,xy,button='left',n=1):s.pg.mouse.move(*xy);s.pg.mouse.click(xy[0],xy[1],button=button,click_count=n)
    def shot(s,n):   # what a reader would see: text, rows, picture
        if a.see:see.save(a.see,'%s_%s'%(a.part,n),a.part,VER,s.e(see.JS),s.pg.screenshot(type='jpeg',quality=60,scale='css'))
SAME=re.compile(r'^(CHART|COMPARE FOR|VERTICAL AXIS|HORIZONTAL AXIS|MIN TRADES|COLUMNS|ORDER|SPLIT BY RUN|COMPARE ON|MARKS|COLOUR|DATE)$')
def ctl(p,k):
    """every option of every selector, one at a time from the same start; what may change, what must not"""
    s=S(p,1920,1080);st=s.e("()=>X.story()");flags('start',st);L=[(g['cap'],o) for g in s.e("()=>X.list()") for o in g['opts']];mine=[x for i,x in enumerate(L) if i%NC==k];r2=random.Random(a.seed*100+k);r2.shuffle(mine)
    c0=s.e("()=>X.count()");R0=set(c0['rowKeys']);D0=set(c0['dots']);done=0;OUT['info'].update(options=len(L),mine=len(mine),start=[len(R0),len(D0),len(c0['lines'])])
    for cap,o in mine:
        if left()<25:break
        w='%s = %s'%(cap,o['t']);pr0=s.e("()=>X.prefs()");h=s.e("([c,i])=>X.hit(c,i)",[cap,o['id']])
        if h is None:flag(w+' | the option is gone');continue
        if not h['still']:flag(w+' | the page does not come to rest')
        done+=1;flags(w,s.e("()=>X.faces()"));q=s.e("()=>X.story()");flags(w,q);c=s.e("()=>X.count()");R=set(c['rowKeys']);D=set(c['dots'])
        pr=s.e("()=>X.prefs()")
        if not o['on'] and pr==pr0 and R==R0 and D==D0:flag(w+' | the click changes nothing')
        if not o['on'] and h['on'] is False and not re.match(r'^(STRATEGY|STUDY|SOURCE|COMPARE FOR)',cap):flag(w+' | is not lit after the click')
        if SAME.match(cap) and R!=R0 and o['t'].strip().upper()!='LEVERAGE LINE':   # that one has a table of its own
            flag(w+' | changes the rows of the table: %d before, %d after'%(len(R0),len(R)))
        if cap=='MIN TRADES' and not D<=D0:flag(w+' | brings dots that were not there: %d'%len(D-D0))
        if cap=='SHOW FAILED' and not R>=R0:flag(w+' | takes rows away: %d'%len(R0-R))
        if cap=='SHOW FAILED' and not D>=D0:flag(w+' | takes dots away: %d'%len(D0-D))
        if cap in('WHEN','MONTH','RANGE') and not R<=R0:flag(w+' | shows rows that ALL TIME does not have: %d, first %s'%(len(R-R0),sorted(R-R0)[:3]))
        if cap in('ORDER','SPLIT BY RUN','COLUMNS','COMPARE ON','DATE') and D!=D0:flag(w+' | moves dots: %d before, %d after'%(len(D0),len(D)))
        if cap=='WHEN' and o['id'].startswith('data-rewhen=m:') and R:
            x=s.e("""m=>{const M=X.raw(),B=[];X.tables().forEach(t=>X.keys(t).forEach(k=>{const e=M.get(k),d=e&&String(X.val('date',e)||'');if(d&&d.slice(0,7)!==m)B.push(k+' '+d);}));return B;}""",o['id'].split('m:')[1])
            if x:flag(w+' | %d rows of another month, first %s'%(len(x),x[:3]))
        s.reset();b=s.e("()=>X.count()");R1=set(b['rowKeys']);D1=set(b['dots'])
        if R1!=R0 or D1!=D0:   # name the click that did it, then go on from the new start
            lost=sorted(R0-R1);new=sorted(R1-R0);flag('back to the start after %s: rows %d, before %d (gone %s, new %s), dots %d, before %d (gone %s, new %s)'%(w,len(R1),len(R0),lost[:4],new[:4],len(D1),len(D0),sorted(D0-D1)[:4],sorted(D1-D0)[:4]));R0=R1;D0=D1
    b=s.e("()=>X.count()")
    if done and (set(b['rowKeys'])!=R0 or set(b['dots'])!=D0):flag('after all clicks and back to the start the board is another: rows %d / %d, dots %d / %d'%(len(R0),b['rows'],len(D0),len(b['dots'])))
    OUT['info']['tried']=done
    if done<len(mine):OUT['info']['not reached']=['%s = %s'%(c,o['t']) for c,o in mine[done:]]
def src(p):
    """the sources add up to ALL, a strategy shows only its own rows, two strategies = the sum"""
    s=S(p);A0=set(s.e("()=>X.count()")['rowKeys']);T={}
    for v in('chat','el','valid','mix'):
        s.set(resSrcT=[v],resSrc=v if v!='mix' else 'all');q=s.e("()=>X.story()");flags('SOURCE '+v,q);T[v]=set(s.e("()=>X.count()")['rowKeys'])
    s.reset();U=set().union(*T.values());OUT['info']['sources']={k:len(v) for k,v in T.items()};OUT['info']['all']=len(A0)
    s.set(resSrcT=['chat','el','valid','mix']);B=set(s.e("()=>X.count()")['rowKeys'])
    if B!=A0:flag('SOURCE all four ticks is not ALL: %d against %d'%(len(B),len(A0)))
    n=sum(len(v) for v in T.values())
    if n!=len(U):flag('SOURCE: %d rows stand under two sources'%(n-len(U)))
    X0=A0-U;OUT['info']['need two ticks']=len(X0)   # a write-up that names a run needs CHAT TESTS and the source of that run (T14, 29 December)
    for v in('el','valid','mix'):
        if X0:s.set(resSrcT=['chat',v],resSrc='all');X0=X0-set(s.e("()=>X.count()")['rowKeys'])
    s.reset()
    if X0:flag('SOURCE: %d rows of ALL under no tick and no pair with CHAT TESTS, first %s'%(len(X0),sorted(X0)[:3]))
    F={}
    for f in FAMS:
        s.set(**dict(s.base,resFilt=json.dumps(dict(fam=[f]))));F[f]=set(s.e("()=>X.count()")['rowKeys']);flags('STRATEGY '+f,s.e("()=>X.story()"))
        if not F[f]:flag('STRATEGY %s shows no row'%f)
        if not F[f]<=A0:flag('STRATEGY %s shows %d rows that ALL does not have, first %s'%(f,len(F[f]-A0),sorted(F[f]-A0)[:3]))
    s.set(**dict(s.base,resFilt=json.dumps(dict(fam=FAMS))));B=set(s.e("()=>X.count()")['rowKeys'])
    if B!=F[FAMS[0]]|F[FAMS[1]]:flag('STRATEGY %s together: %d rows, one by one %d'%(' + '.join(FAMS),len(B),len(F[FAMS[0]]|F[FAMS[1]])))
    OUT['info']['strategies']={k:len(v) for k,v in F.items()}
def sort(p,k):
    """both ways on every head, by a real click, in this table view; the studies' table is the slow one: sort1 and sort3 take half of its heads each"""
    half=k in(1,3);h=int(k==3);k=1 if half else k
    V=[dict(resView='one',resCols='all'),dict(resView='study',resCols='all',resFilt=json.dumps(dict(fam=[FAMS[0]]))),dict(resView='one',resCols='key',resSrcT=['chat'],resSrc='chat')][k];s=S(p,2560,1300,V)
    if k==1:s.set(resOpen=s.e("()=>[...document.querySelectorAll('[data-rexp] [data-rebody]')].map(e=>e.getAttribute('data-rebody'))"))   # the studies start closed: open them, or there is nothing to sort
    ks=s.e("()=>X.sortKeys()");N=list(ks);random.Random(a.seed+k).shuffle(N);OUT['info']['heads']=len(N);done=0;few=len(N)<8;N=N[h::2] if half else N
    if few:flag('only %d heads can be sorted'%len(ks))
    flags('before sorting',s.e("()=>X.under()"))
    for n in N:
        if left()<20:break
        if s.e("n=>!X.shown().includes(n)",n):continue
        F=[];s.tidy()
        for way in(1,2):
            s.tidy(2)
            b=s.e("n=>X.headBox(n)",n)
            if not b:flag(n+' | the head cannot be found');break
            s.click((b[0]+min(b[2]*.4,14),b[1]+b[3]/2));s.e("()=>X.still(15000)");s.e("()=>X.all()");p1=s.e("()=>[String(X.pref('reSortK')||''),!!X.pref('reSortRev')]")
            if p1!=[ks[n],way==2]:flag('%s | click %d does not sort by it (now %s)'%(n,way,p1));break
            od=s.e("([n,k])=>X.order(n,k)",[n,ks[n]]);flags('click %d'%way,od);F.append(s.e("n=>X.first(n)",n))
        if len(F)==2 and F[0]==F[1] and od['many']>1:flag(n+' | both directions show the same order')
        b=s.e("n=>X.headBox(n)",n)
        if b:
            s.click((b[0]+min(b[2]*.4,14),b[1]+b[3]/2));s.e("()=>X.still(15000)")
            if s.e("()=>String(X.pref('reSortK')||'')"):flag(n+' | the third click does not release it')
        done+=1
    s.e("()=>X.all()");flags('after sorting',s.e("()=>X.under()"));OUT['info']['tried']=done;OUT['info']['not reached']=len(N)-done
    if not done:flag('no head was tried')
def head(p):
    """move, width, fit, hide, freeze, filter and all of it after a reload"""
    s=S(p,1920,1080,dict(resCols='all'));r3=random.Random(a.seed);H0=s.e("()=>X.shown()");C=[h for h in H0 if h in('PF','WIN %','EV R','MAR','SHARPE','SORTINO','TRADES','TOTAL','DRAWDOWN')];r3.shuffle(C)
    if len(C)<4:flag('too few columns: %s'%H0);return
    x,y,z,f=C[:4];M=s.pg.mouse
    def menu(n,act):
        b=s.e("n=>X.headBox(n)",n);s.click((b[0]+min(b[2]*.4,14),b[1]+b[3]/2),'right');s.pg.wait_for_timeout(120);q=s.e("a=>{const e=document.querySelector('#rx-hmenu [data-hm=\"'+a+'\"]');if(!e)return null;const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}",act)
        if not q:flag('%s | the menu has no "%s"'%(n,act));s.pg.keyboard.press('Escape');return False
        s.click(q);s.e("()=>X.still(12000)");return True
    # move x to the place of a column to its left or right
    b=s.e("n=>X.headBox(n)",x);H=s.e("()=>X.shown()");i=H.index(x);t=next((h for h in (H[i+2:i+3]+H[max(i-2,3):max(i-2,3)+1]) if h!=x),None)
    if t:
        q=s.e("n=>{const c=[...X.tables()[0].tHead.rows[0].cells].find(c=>c.getAttribute('data-recol')===n),r=c.getBoundingClientRect();return [r.left,r.top,r.width,r.height]}",t);right=H.index(t)>i;X1=q[0]+(q[2]-3 if right else 3)
        M.move(b[0]+b[2]*.4,b[1]+b[3]/2);M.down();[M.move(b[0]+b[2]*.4+(X1-b[0]-b[2]*.4)*j/8,b[1]+b[3]/2) or s.pg.wait_for_timeout(16) for j in range(1,9)];s.pg.wait_for_timeout(120);M.up();s.e("()=>X.still(9000)");H2=s.e("()=>X.shown()")
        want=[h for h in H if h!=x];want.insert(want.index(t)+(1 if right else 0),x)
        if H2!=want:flag('move %s to %s: the order is %s, wanted %s'%(x,t,H2,want))
        s.e("()=>X.all()");flags('after the move',s.e("()=>X.under()"))
        if s.e("()=>String(X.pref('reSortK')||'')"):flag('moving a column also sorts it')
    # width by the edge, then fit by a double click
    b=s.e("n=>X.headBox(n)",y);w0=s.e("()=>X.widths()");ex,ey=b[0]+b[2]-2,b[1]+b[3]/2;M.move(ex,ey);M.down();[M.move(ex+5*j,ey) or s.pg.wait_for_timeout(12) for j in range(1,11)];M.up();s.e("()=>X.still(9000)");w1=s.e("()=>X.widths()")
    if abs(w1.get(y,0)-w0[y]-50)>5:flag('width of %s: %s px, pulled by 50, now %s'%(y,w0[y],w1.get(y)))
    # freeze up to z's left neighbour is one of the menu's words; hide z
    menu(z,'hide');H3=s.e("()=>X.shown()")
    if z in H3:flag('hide %s: it still stands there'%z)
    menu(H3[2],'freeze');fr=s.e("()=>X.pref('rxFrz')");s.e("()=>{const b=document.querySelector('[data-rexp] [data-rescroll]');b.scrollLeft=260}");s.pg.wait_for_timeout(300)
    k=s.e("n=>{const t=X.tables()[0],b=t.closest('[data-rescroll]').getBoundingClientRect(),i=[...t.tHead.rows[0].cells].findIndex(c=>c.getAttribute('data-recol')===n),h=t.tHead.rows[0].cells[i].getBoundingClientRect(),r=X.rows(t)[3].cells[i].getBoundingClientRect(),S=t.closest('[data-rescroll]').scrollLeft;return [h.right-b.left,Math.abs(h.left-r.left),S]}",H3[2])
    if fr!=3:flag('freeze up to %s: %s columns frozen, wanted 3'%(H3[2],fr))
    if k[2]>50 and k[0]<20:flag('frozen %s scrolls out of the table'%H3[2])
    if k[1]>2:flag('frozen %s: head and cells stand %d px apart'%(H3[2],k[1]))
    # filter: number column, a middle value as MIN
    v=s.e("n=>{const k=X.sortKeys()[n],a=[];X.raw().forEach(e=>{const v=X.val(k,e);if(v!=null&&isFinite(+v))a.push(+v)});a.sort((x,y)=>x-y);return a.length>20?a[Math.floor(a.length/2)]:null}",f)
    if v is not None and menu(f,'filter'):
        s.pg.wait_for_timeout(150);s.pg.fill('#refunpop [data-fmin]',repr(round(v,3)));s.pg.click('#refunpop [data-fapply]');s.e("()=>X.still(15000)");g=s.e("n=>[X.sortKeys()[n],Object.keys(X.pref('resColF')||{})]",f)
        if g[1]!=[g[0]]:flag('filter %s: it was set on %s'%(f,g[1]))
        flags('filter on '+f,s.e("()=>X.story()"))
        q=s.e("([n,m])=>{const k=X.sortKeys()[n],M=X.raw(),B=[];let N=0;X.tables().forEach(t=>X.keys(t).forEach(q=>{N++;const e=M.get(q),v=e&&X.val(k,e);if(e&&(v==null||+v<m))B.push(q+' '+v)}));return [N,B]}",[f,round(v,3)])
        if not q[0]:flag('filter %s from %s: no row left'%(f,v))
        if q[1]:flag('filter %s from %s: %d of %d rows are under it, first %s'%(f,round(v,3),len(q[1]),q[0],q[1][:3]))
    a1=s.e("()=>[X.shown(),X.pref('rxFrz'),X.widths()]");k1=set(s.e("()=>X.count()")['rowKeys']);n1=len(k1);s.boot();s.e("()=>X.all()");a2=s.e("()=>[X.shown(),X.pref('rxFrz'),X.widths()]");k2=set(s.e("()=>X.count()")['rowKeys']);n2=len(k2)
    if a1[0]!=a2[0]:flag('after a reload other columns: %s, before %s'%(a2[0],a1[0]))
    if a1[1]!=a2[1]:flag('after a reload %s columns frozen, before %s'%(a2[1],a1[1]))
    if abs(a1[2].get(y,0)-a2[2].get(y,0))>3:flag('after a reload %s is %s px wide, before %s'%(y,a2[2].get(y),a1[2].get(y)))
    if n1!=n2:flag('after a reload %d rows, before %d (gone %s, new %s)'%(n2,n1,sorted(k1-k2)[:9],sorted(k2-k1)[:9]))
    if menu(y,'reset'):
        H4=s.e("()=>X.shown()")
        if H4!=H0:flag('put all columns back: %s, at the start %s'%(H4,H0))
    OUT['info'].update(moved=[x,t],width=y,hidden=z,filtered=[f,v],rows=[n1,n2])
def lay(p,w):
    h=dict(SIZES)[w];s=S(p,w,h);n=0
    for i,(nm,o) in enumerate([('one table, KEY',{}),('one table, ALL',dict(resCols='all')),('by study',dict(resView='study',resFilt=json.dumps(dict(fam=[FAMS[0]])))),('few rows',dict(resFilt=json.dumps(dict(fam=[FAMS[1]])),resSrcT=['valid'],resSrc='valid')),('sorted by DD5',dict(reSortK='dd5')),('per year, all columns',dict(resBasis='year',resCols='all')),('chat tests',dict(resSrcT=['chat'],resSrc='chat'))]):
        if left()<20:break
        s.set(**dict(s.base,**o));s.pg.wait_for_timeout(500);s.e("()=>{scrollTo(0,0);const b=document.querySelector('[data-rexp] [data-rescroll]');if(b)b.scrollTop=0}");s.pg.wait_for_timeout(1300);s.e("()=>X.still(6000)");q=s.e("()=>X.layout()");n+=1;OUT['info'][nm]=[q['n'],q['table']]
        flags('%d px, %s'%(w,nm),q)
        s.shot(str(i))
        # the same after the rows below have come in by scrolling
        if i in(0,1):
            s.e("()=>{const b=document.querySelector('[data-rexp] [data-rescroll]');b.scrollTop=2500}");s.pg.wait_for_timeout(900);flags('%d px, %s, scrolled'%(w,nm),s.e("()=>X.layout()"))
    # a window made narrower while the page is open
    s.reset();s.pg.set_viewport_size(dict(width=int(w*.8),height=h));s.pg.wait_for_timeout(1200);s.e("()=>X.still(9000)");flags('%d px made to %d'%(w,int(w*.8)),s.e("()=>X.layout()"));OUT['info']['views']=n
    if n<7:flag('only %d of 7 views were measured'%n)
def fig(p):
    s=S(p,2560,1300,dict(resCols='all'));q=s.e("()=>X.figures()");flags('all stages',q);OUT['info']['tests read']=q['n'];flags('cells',s.e("()=>X.under()"))
    st=s.e("()=>X.list()");g=next((g for g in st if g['cap']=='STAGE'),None)
    for o in (g['opts'] if g else []):
        if left()<30:break
        if s.e("([c,i])=>X.hit(c,i)",['STAGE',o['id']]) is None:continue
        flags('without '+o['t'],s.e("()=>X.figures()"));flags('without '+o['t'],s.e("()=>X.under()"));s.reset()
AX=dict(raw='tot',ratio='mar',ppt='ppt',pf='pf',wr='wr',evr='evr',sh='sh',so='so',rpy='rpy',roc='roc',roc30='roc30',ddp='ddp',dd='dd',dd5='dd5')
def dots(p):
    """a dot stands where its row says: the place on the axes read back into a figure, against the table, and the hover opens"""
    r4=random.Random(a.seed);K=list(AX);s=S(p);N=0
    for t in range(5):
        if left()<30:break
        x,y=r4.sample(K,2);s.set(**dict(s.base,resXAxis=x,resAxis=y,resLev=False));flags('axes %s / %s'%(x,y),s.e("()=>X.story()"))
        q=s.e("""([kx,ky])=>{const G=window._reVwGeom,M=X.raw(),bad=[];if(!G)return {bad:['no chart'],n:0};const svg=document.querySelector('[data-rexp] svg[data-rezoomsvg]'),m=svg.getScreenCTM(),I=new Map((window._rePtsX||[]).map(p=>[p.k,p]));let n=0;const P={};
          document.querySelectorAll('[data-rexp] [data-rechartbox] [data-repoint]').forEach(g=>{const k=g.getAttribute('data-repoint'),p=I.get(k),e=M.get(k);if(!p||!e||p.pin)return;const vx=X.val(kx,e),vy=X.val(ky,e);const c=[...g.querySelectorAll('circle')].find(c=>c.getAttribute('fill')==='transparent');if(!c)return;n++;
           const F=(v,w,nm)=>{if(v==null||!isFinite(+v)){bad.push(nm+' '+k+': a dot, but the table has no figure');return;}const a=Math.abs(+v),b=Math.abs(w);if(Math.abs(a-b)>1e-4*Math.max(1,a))bad.push(nm+' '+k+': the dot stands for '+w+', the table for '+v);};F(vx,p.x,'across');F(vy,p.y,'up');
           const z=c.getScreenCTM(),sx=(c.cx.baseVal.value*z.a+z.e-m.e)/m.a,sy=(c.cy.baseVal.value*z.d+z.f-m.f)/m.d,wx=G.L+(p.x-G.x0)/(G.x1-G.x0)*(G.R-G.L),wy=G.B-(p.y-G.y0)/(G.y1-G.y0)*(G.B-G.T);const near=Math.round(wx)+','+Math.round(wy);if(P[near])return;P[near]=1;if(p.x<G.x0||p.x>G.x1||p.y<G.y0||p.y>G.y1)return;if(Math.hypot(sx-wx,sy-wy)>4)bad.push('dot '+k+' stands '+Math.round(Math.hypot(sx-wx,sy-wy))+' px from its place');});
          const b=bad.slice(0,6);if(bad.length>6)b.push('and '+(bad.length-6)+' more');return {bad:b,n};}""",[AX[x],AX[y]]);flags('axes %s / %s'%(x,y),q);N+=q['n']
        # the hover of a few dots names a figure of the row
        for k in r4.sample(s.e("()=>X.dots()") or [],0) or (s.e("()=>X.dots()") or [])[t::max(1,len(s.e("()=>X.dots()") or [1])//4)][:4]:
            s.e("k=>{const e=document.querySelector('[data-rexp] [data-repoint=\"'+CSS.escape(k)+'\"]');e.scrollIntoView({block:'center'})}",k);c=s.e("k=>X.dot(k)",k);s.pg.mouse.move(c[0]-60,c[1]-40);s.pg.mouse.move(c[0],c[1]);s.pg.wait_for_timeout(260)
            z=s.e("""k=>{const at=document.elementFromPoint(...X.dot(k)),g=at&&at.closest('[data-repoint]');const kk=g?g.getAttribute('data-repoint'):null;const e=kk&&document.querySelector('[data-rexp] [data-repoint="'+CSS.escape(kk)+'"]');const t=e&&e.querySelector('title'),f=window._reTips&&window._reTips.get(kk);return {k:kk,t:String((t&&t.textContent)||(typeof f==='function'?f():'')||'')}}""",k)
            if z['k'] is None:continue
            if len(z['t'])<20:flag('axes %s / %s | dot %s has no hover'%(x,y,z['k']))
            if re.search(r'NaN|undefined|Infinity|\[object',z['t']):flag('axes %s / %s | hover of %s: %s'%(x,y,z['k'],z['t'][:160]))
    OUT['info']['dots measured']=N
    if N<200:flag('only %d dots were measured'%N)
def fps(p):
    """without a graphics card the frame count itself says little: the longest stop does. Limits are for a stop a person feels"""
    s=S(p,2400,1250);s.e("()=>{window.__f=null;const g=t=>{if(window.__f)window.__f.push(performance.now());requestAnimationFrame(g)};requestAnimationFrame(g)}");M=s.pg.mouse
    def bx(q):s.e("q=>document.querySelector(q).scrollIntoView({block:'center'})",q);s.pg.wait_for_timeout(600);return s.e("q=>{const r=document.querySelector(q).getBoundingClientRect(),t=Math.max(r.top,70),b=Math.min(r.bottom,innerHeight-10);return [r.left,t,r.width,b-t]}",q)
    def go(nm,q,f,lim):
        x,y,w,h=bx(q);M.move(x+w*.5,y+h*.5);best=None
        for _ in range(3):
            s.e("()=>{window.__f=[]}");f(x,y,w,h);v=s.e("()=>{const f=window.__f;window.__f=null;return f}");g=sorted(b-c for c,b in zip(v,v[1:]))
            if not g:continue
            z=dict(fps=round(len(g)/(v[-1]-v[0])*1000,1),longest=round(g[-1]),over100=sum(k>100 for k in g));best=z if best is None or z['longest']<best['longest'] else best;s.pg.wait_for_timeout(300)
        OUT['info'][nm]=best
        if not best:flag(nm+': no frames at all')
        elif best['longest']>lim:flag('%s: the page stood still for %d ms (limit %d), %s frames a second'%(nm,best['longest'],lim,best['fps']))
    T='[data-rexp] [data-rescroll]'
    def wheel(x,y,w,h):[(M.wheel(0,d),s.pg.wait_for_timeout(12)) for d in [90]*45+[-90]*45]
    def over(q):return lambda x,y,w,h:[(M.move(x+w*(.1+.8*(i%30)/30),y+h*(.1+.8*i/90)),s.pg.wait_for_timeout(8)) for i in range(90)]
    go('scroll the table',T,wheel,400);go('over the rows',T,over(0),250);go('over the dots','[data-rexp] svg[data-rezoomsvg]',over(0),250)
    if s.e("()=>!!document.querySelector('svg[data-recurvesvg]')"):go('over the lines','svg[data-recurvesvg]',over(0),250)
try:
    UID=get('whoami')['uid']
    with sync_playwright() as p:
        n=a.part;f=(lambda:ctl(p,int(n[3:]))) if n[:3]=='ctl' else (lambda:sort(p,int(n[4:]))) if n[:4]=='sort' else (lambda:lay(p,int(n[3:]))) if n[:3]=='lay' else (lambda:dict(src=src,head=head,fig=fig,dots=dots,fps=fps)[n](p));f()
        try:LAST[0].shot('end')
        except Exception as e:OUT['see']=str(e)[:120]
    m,n=OUT['info'].get('not reached') or 0,OUT['info'].get('tried') or 0;m=m if isinstance(m,int) else len(m)
    if m>(m+n)/4 and not OUT['flags']:raise RuntimeError('too slow: %d of %d not reached'%(m,m+n))   # a page hardly looked at is not a clean page
    OUT['state']='DONE';OUT['errs']=sorted(set(OUT['errs']))[:8]
    if OUT['errs']:flag('page errors: '+' ; '.join(OUT['errs'][:3]))
    OUT['ok']=not OUT['flags']
except Exception as e:OUT['why']=repr(e)[:700]
OUT['s']=int(time.time()-T0);OUT['look']=dict(theme=THEME,families=FAMS,rows_in_sight_only=BASE['resVirt']);save();print(json.dumps(OUT,ensure_ascii=False,indent=1)[:9000]);sys.stdout.flush();os._exit(0 if OUT['ok'] else 1 if OUT['state']=='DONE' else 2)
