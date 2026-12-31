"""names_part.py settings.json PASS CHUNK : one piece of one names pass (board 386), at most CHUNK_SIZE places, so no process runs over 290 seconds.
loop.py puts the pieces of a pass together. The folder of settings key 'pack' holds shared.json and known.txt.  Made from night_names.py of 27 December; what is looked at is unchanged.
Needs: this folder (night_names.py, settings.json, shared.json, known.txt), a git checkout, Python with playwright, Chrome, and either the record
server of that PC (store_copy empty) or a copy of mirror.db (store_copy = its path; an own server is started on store_port, it sends nothing out).
Reads only. Writes ONE file, 'result': the count of clean passes in a row and nothing but the faults. Exit 0 = all passes clean, 1 = faults, 2 = could not run."""
import collections,http.server,json,os,random,re,subprocess,sys,threading,time,urllib.request
H=os.path.dirname(os.path.abspath(__file__));A=sys.argv[1:];PASS=int(A[1]);CHUNK=int(A[2])
S=json.load(open(A[0] if A else os.path.join(H,'settings.json'),encoding='utf-8'));H=S.get('pack') or H;SH=json.load(open(os.path.join(H,'shared.json'),encoding='utf-8'))
SLOW=[];PL=dict(dict(slow=[],never=[]),**(S.get('plant') or {}));RES=os.path.join(H,S['result']);REPO=S['repo'];PORT=int(S['store_port']);T0=time.time();LOG=[];FAULTS=collections.OrderedDict();SRV=None
assert SH['COLLECT'].count('t.slice(0,900)')==1;SH['COLLECT']=SH['COLLECT'].replace('t.slice(0,900)','t.slice(0,20000)')   # whole texts: cut at 900 letters, '#362 AV1' became '#362 AV', and nothing behind it was ever read (30 December)
BAD=[re.compile(SH['BAD_A']),re.compile(SH['BAD_B'])]
KNOWN=[re.compile(l.rstrip('\n')) for l in open(os.path.join(H,'known.txt'),encoding='utf-8') if l.strip() and l[0]!='#']
# Judged on 28 December, one by one: these are right as they stand. Only the words themselves are taken out, the rest of the same text is still read.
RIGHT=[(re.compile(r'#\d+ \u2013 #\d+'),'a range of run numbers (NEWEST 568 RUNS, #1 to #617): a number there stands for the pair, not for one side'),
       (re.compile(r'\bis undefined for\b'),'the English word in a sentence, not an empty value'),
       (re.compile(r'\bapi/\w+\.py\b'),'the name of a program of ours in an explanation, not a strategy file shown as a name'),
       (re.compile(r'download \.py'),'the button says which kind of file it saves')]
PLACES=['c2:lead','c2:ovl','c2:board','c2:runs','c2:feat','c2:books','c2:explore','sub:runs','sub:paper2','sub:qqqpaper','sub:board','sub:launch','sub:exec2','sub:rank']
def write(state,places=0,done=0,todo=0):
    with open(RES,'w',encoding='utf-8') as f:
        json.dump({'state':state,'pass':PASS,'chunk':CHUNK,'places':places,'done':done,'todo':todo,'version':VER,'runs':RUNS,'log':LOG,'slow':SLOW,'faults':[{'kind':k,'n':c,'first':x,'places':w} for (k,_),(c,x,w) in FAULTS.items()]},f,indent=1,ensure_ascii=False)
RUNS=0
VER='?'
def fault(kind,where,text,extra='',at=0):   # at = where in the text it stands
    t=re.sub(r'\s+',' ',str(text))
    if any(k.search(t) for k in KNOWN): return
    k=(kind,re.sub(r'\d+','9',t)[:80]);c,f,w=FAULTS.get(k,(0,None,[]));i=len(re.sub(r'\s+',' ',str(text)[:at]));FAULTS[k]=(c+1,f or '%s | %s | %s'%(where,t[:240] if i<200 else t[:80]+' ... '+t[max(0,i-110):i+110],extra),w+[str(where)]*(str(where) not in w));CUR[0]+=1   # the same words with other figures are one line, but every place is named
CUR=[0]
def git(*a): return subprocess.run(['git','-C',REPO]+list(a),capture_output=True,check=True).stdout
def get(u): return json.load(urllib.request.urlopen('http://127.0.0.1:%d/v1/%s'%(PORT,u),timeout=60))
def main():
    global VER,SRV,RUNS
    from playwright.sync_api import sync_playwright
    if S['page'].startswith('origin/'): git('fetch','-q','origin')
    page=(open(S['page'][5:],'rb').read() if S['page'].startswith('file:') else git('show',S['page']+':index.html')).replace(b'\r\n',b'\n');VER=re.search(rb"^const VERSION='([^']*)'",page,re.M)[1].decode()
    if S['store_copy']:
        assert os.path.isfile(S['store_copy']),'no copy of the records at '+S['store_copy'];assert PORT!=8791,'an own server needs another port than 8791'
        env=dict(os.environ,EDGELOG_FS_MIRROR_DB=S['store_copy'],EDGELOG_CHART_READY='0')
        SRV=subprocess.Popen([sys.executable,os.path.join(REPO,'tools','fs_mirror_server.py'),'--port',str(PORT)],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(60):
            try: get('whoami');break
            except Exception: time.sleep(1)
    uid=get('whoami')['uid']
    if PORT!=8791: assert b'8791' in page;page=page.replace(b'127.0.0.1:8791',b'127.0.0.1:%d'%PORT)
    k=b"    const stratTag=(str,sz,wt)=>{";assert page.count(k)==1;page=page.replace(k,b"    window.__nc={stratInfo};\n"+k)
    class W(http.server.SimpleHTTPRequestHandler):
        def __init__(s,*a,**kw): super().__init__(*a,directory=REPO,**kw)
        def do_GET(s):
            if s.path.split('?')[0]!='/index.html': return super().do_GET()
            s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.send_header('Content-Length',str(len(page)));s.end_headers();s.wfile.write(page)
        def log_message(s,*a): pass
    web=http.server.ThreadingHTTPServer(('127.0.0.1',0),W);threading.Thread(target=web.serve_forever,daemon=True).start();base='http://127.0.0.1:%d/index.html?local=1'%web.server_address[1]
    REC={}
    for i in range(9):
        try:
            for r in get('doc/meta/runs_index_%d'%i)['data']['runs']: REC[str(r['id'])]=r
        except Exception: break
    assert len(REC)>400,'only %d runs in the records'%len(REC)
    def want(i):
        r=REC[i];return str(r.get('label_id') or i),str(r.get('av') or '')
    HOSTS=('firestore.googleapis','identitytoolkit','securetoken','firebaseinstallations','google-analytics','googletagmanager')
    def route(r):
        q=r.request
        if '127.0.0.1:%d'%PORT in q.url and q.method not in('GET','OPTIONS') and '/v1/cmd/get_' not in q.url: return r.abort()
        if S['store_copy'] and q.url.endswith('/v1/whoami'):   # a copy has no publisher, so it does not call its collections current: here they are
            a=r.fetch();j=a.json();j['local']=sorted(j.get('pulled') or {});return r.fulfill(response=a,json=j)
        return r.abort() if any(h in q.url for h in HOSTS) else r.continue_()
    def boot(p,phone):
        b=p.chromium.launch(headless=True,executable_path=S['chrome']);c=b.new_context(viewport={'width':390,'height':844} if phone else {'width':1568,'height':900});c.route('**/*',route);pg=c.new_page()
        pg.on('pageerror',lambda e:LOG.append('library not loaded: '+str(e)[:80]) if 'firebase is not defined' in str(e) else fault('page error','page',str(e)[:200]));pg.on('dialog',lambda d:d.dismiss());pg.set_default_timeout(60000);pg.goto(base,wait_until='domcontentloaded')
        pg.wait_for_function("typeof subscribeAll==='function'&&typeof renderApp==='function'&&typeof db!=='undefined'&&!!db",timeout=90000);pg.wait_for_timeout(800);pg.evaluate(SH['SIGNIN'],uid)
        pg.wait_for_function("()=>window._elLocal===true",timeout=30000);pg.wait_for_function("()=>Array.isArray(trades)&&trades.length>0",timeout=90000)
        pg.evaluate("()=>{activeTab='augur';augurSub='runs';renderApp();}");pg.wait_for_function("()=>(runHistory||[]).length>100",timeout=90000);pg.wait_for_timeout(2500);return b,pg
    def judge(where,texts):
        for q in texts:
            t=q['t']
            for rx,_ in RIGHT:t=rx.sub(' ',t)
            m=BAD[0].search(t) or BAD[1].search(t)
            if m: fault('word '+m[0][:16],where,t,m[0],m.start())
            for m in re.finditer(r'(?:#|\b[Rr]un |\bREPORT )(\d{1,3})(?![\d%])((?:\.\d+)?)( AV[12])?',t):
                if m[1] not in REC: continue
                n,av=want(m[1])
                if n!=m[1]: fault('old number',where,t,'%s is #%s'%(m[0],n),m.start())
                elif m[0][0]=='#' and av and not m[3] and not re.match(r'\W{0,4}\(?AV[12]',t[m.end():]) and 'AV' not in (q['c'] or ''): fault('side missing',where,t,m[0]+' '+av,m.start())
    def head(pg,x,sec):   # the report of this very run; None = not there after so many seconds
        t=time.time()
        while time.time()-t<sec:
            h=pg.evaluate("()=>((document.querySelector('#res-head')||{}).innerText||'')");m=re.search(r'REPORT (\d+)',h)
            if m and x not in PL['never'] and not(x in PL['slow'] and time.time()-T1[0]<6):
                if m[1]==want(x)[0] or time.time()-t>sec-1:return h,m
            pg.wait_for_timeout(250)
    T1=[0]
    def go(pg,x):
        if x[:3]=='c2:':
            v=x[3:];pg.evaluate("([s,v])=>{const a=JSON.parse(localStorage.getItem('augurPrefs')||'{}');a.c2Screen=s;if(s==='cmp')a.c2View=v;localStorage.setItem('augurPrefs',JSON.stringify(a));activeTab='augur';augurSub='cmp2';renderApp();}",[v if v in('explore','lead') else 'cmp',v]);pg.wait_for_timeout(5500)
            ok=pg.evaluate(SH['OPENED'])=={'explore':'xplore'}.get(v,v)
        elif x[:4]=='sub:':
            pg.evaluate("s=>{activeTab='augur';augurSub=s;augurRunSel=null;renderApp();}",x[4:]);pg.wait_for_timeout(4500);ok=pg.evaluate("()=>augurSub")==x[4:]
        else:
            OPN="r=>{activeTab='augur';augurSub='runs';augurRunSel=r;renderApp();scrollTo(0,0);}";T1[0]=time.time();pg.evaluate(OPN,x);pg.wait_for_timeout(2500);q=head(pg,x,1.5)
            if not q:   # looked at once more after a longer wait: on a loaded PC a run opens late (29 December)
                pg.evaluate(OPN,x);q=head(pg,x,20)
                if q:SLOW.append([x,round(time.time()-T1[0],1)])
            ok=bool(q)
            if q and q[1][1]!=want(x)[0]: fault('heading number',x,q[0][:120],'#'+want(x)[0])
        if not ok: fault('did not open',x,x);return
        judge(x,pg.evaluate(SH['COLLECT'],None))
        if x in('sub:paper2','sub:qqqpaper'):   # every row opened, one after the other
            for k in pg.evaluate("()=>[...new Set([...document.querySelectorAll('[data-lgrowmore]')].map(e=>e.getAttribute('data-lgrowmore')))]"):
                if pg.evaluate("k=>{const e=[...document.querySelectorAll('[data-lgrowmore]')].find(e=>e.getAttribute('data-lgrowmore')===k);if(!e)return 0;if(e.getAttribute('aria-expanded')!=='true')e.click();return 1}",k): pg.wait_for_timeout(120);judge(x+' row '+k,pg.evaluate(SH['COLLECT'],None))
    ids=[i for i in REC if not REC[i].get('archived')];random.Random(386).shuffle(ids);RUNS=len(ids);np=int(S['passes']);phone=PASS==3
    part=ids[PASS-1::np];full=PLACES+part;todo=full[CHUNK*S['chunk_size']:(CHUNK+1)*S['chunk_size']];done=0
    if S.get('only'):full=todo=S['only']
    with sync_playwright() as p:
        b,pg=boot(p,phone)
        for x in todo:
            try: go(pg,x);done+=1
            except Exception as e: fault('could not read',x,str(e).split('\n')[0][:160])
        b.close()
    web.shutdown();write('DONE',len(full),done,len(todo));return 1 if FAULTS or done<len(todo) else 0
try: rc=main()
except Exception as e: LOG.append('COULD NOT RUN: '+repr(e)[:400]);write('COULD NOT RUN');rc=2
finally:
    if SRV: SRV.kill()
print(open(RES,encoding='utf-8').read()[:6000]);sys.exit(rc)
