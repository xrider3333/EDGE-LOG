"""labels.py settings.json [--planted] [--only STRATEGY] [--minutes 90] : does every menu, switch and pick on EXPLORE say what it does? (owner 12-27)
Every choice is clicked on and off (ALL included). After each click: the text on the button = the choices lit; 'All' never over 0 rows, 'None' never over
more than 0; an empty page names the control that emptied it; the second click brings the old state back; after a reload the same text and rows.
Settings as for night_names.py (names/shared.json beside it gives the sign-in): repo, page ('file:...' or 'origin/main'), store_copy, store_port, chrome.
--planted puts the old line back ('All' when nothing is lit): the check MUST go red. Reads only: every write to the record server is refused.
Exit 0 = nothing found, 1 = faults, 2 = could not run. NOT covered yet: Results lists, ledgers, Books, Forward test, custom from / to fields."""
import http.server,json,os,re,subprocess,sys,threading,time,urllib.request
def arg(n,d=''):return sys.argv[sys.argv.index(n)+1] if n in sys.argv else d
S=json.load(open(sys.argv[1],encoding='utf-8'));SH=json.load(open(S['shared'],encoding='utf-8'));PLANT='--planted' in sys.argv;ONLY=arg('--only').upper();T0=time.time();LIM=float(arg('--minutes','90'))*60
REPO=S['repo'];PORT=int(S['store_port']);SRV=None;F=[];N=[0,0]
def fault(w,x):F.append(w);print('FAULT',w,'|',json.dumps(x,ensure_ascii=False)[:700],flush=True)
def get(u):return json.load(urllib.request.urlopen('http://127.0.0.1:%d/v1/%s'%(PORT,u),timeout=60))
def chrome():   # one PC has it in Program Files, the other in Program Files (x86)
    L=[S.get('chrome') or '']+[os.path.join(os.environ.get(e,''),'Google/Chrome/Application/chrome.exe') for e in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')]
    for x in L:
        if x and os.path.isabs(x) and os.path.exists(x):return x
    raise RuntimeError('no Chrome found, looked at: '+'; '.join(L))
HOSTS=('firestore.googleapis','identitytoolkit','securetoken','firebaseinstallations','google-analytics','googletagmanager')
STATE=r"""()=>{const b=document.querySelector('[data-rexp="1"]');if(!b)return null;const t=b.innerText,no=/NO ROWS ON THIS BOARD/i.test(t),G={};
 const isOn=o=>o.classList.contains('on');
 b.querySelectorAll('[data-regrp]').forEach(g=>{const k=g.getAttribute('data-regrp');if(G[k])return;const d=g.querySelector('.rx-dd'),s=g.querySelector('.rx-seg'),w=g.querySelector('.rx-sw');
  if(d)G[k]={kind:'menu',face:(d.querySelector('.rx-face')||d).textContent.trim()};else if(s)G[k]={kind:'strip',face:[...s.children].filter(isOn).map(x=>x.textContent.trim()).join(', '),opts:[...s.children].map(x=>x.textContent.trim())};
  else if(w)G[k]={kind:'switch',face:w.getAttribute('aria-checked')==='true'?'ON':'OFF',lit:w.classList.contains('on')}});
 // VIEW By study: every study is folded, so no table row is drawn; the list of studies is not an empty page (false alarm of 12-28)
 const tr=[...b.querySelectorAll('table tr')].filter(r=>r.querySelector('td')).length;
 return {G,rows:no?0:(tr||b.querySelectorAll('[data-rechev]').length),no,msg:no?(t.match(/NO ROWS ON THIS BOARD[\s\S]{0,260}/i)||[''])[0]:''}}"""
OPEN=r"""k=>{const g=[...document.querySelectorAll('[data-rexp="1"] [data-regrp]')].find(x=>x.getAttribute('data-regrp')===k);const d=g&&g.querySelector('.rx-dd');if(!d)return null;
 let p=document.querySelector('body>.rx-pop');if(!p||!d.classList.contains('open')){d.click();p=document.querySelector('body>.rx-pop')}
 return p&&[...p.querySelectorAll('.rx-opt')].map(o=>({t:o.querySelector('.rx-ot').textContent.trim(),on:o.classList.contains('on'),multi:!!o.querySelector('.rx-ck')}))}"""
PICK="i=>{const o=document.querySelectorAll('body>.rx-pop .rx-opt')[i];if(!o)return 0;o.click();return 1}"
CLOSE="()=>document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))"
def main():
    global SRV
    from playwright.sync_api import sync_playwright
    page=(open(S['page'][5:],'rb').read() if S['page'].startswith('file:') else subprocess.run(['git','-C',REPO,'show',S['page']+':index.html'],capture_output=True,check=True).stdout).replace(b'\r\n',b'\n')
    if PLANT:
        a=b"""'[data-refam=""],[data-recfgfamall]')))face='None';""";assert page.count(a)==1,'the line for the planted fault is not in the page';page=page.replace(a,a.replace(b"'None'",b"'All'"))
    if S.get('store_copy'):
        assert PORT!=8791;SRV=subprocess.Popen([sys.executable,os.path.join(REPO,'tools','fs_mirror_server.py'),'--port',str(PORT)],env=dict(os.environ,EDGELOG_FS_MIRROR_DB=S['store_copy'],EDGELOG_CHART_READY='0'),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:get('whoami');break
            except Exception:time.sleep(1)
    uid=get('whoami')['uid'];page=page.replace(b'127.0.0.1:8791',b'127.0.0.1:%d'%PORT)
    print('page',re.search(rb"^const VERSION='([^']*)'",page,re.M)[1].decode(),'PLANTED FAULT' if PLANT else '',flush=True)
    class W(http.server.SimpleHTTPRequestHandler):
        def __init__(s,*a,**k):super().__init__(*a,directory=REPO,**k)
        def do_GET(s):
            if s.path.split('?')[0]!='/index.html':return super().do_GET()
            s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.send_header('Content-Length',str(len(page)));s.end_headers();s.wfile.write(page)
        def log_message(s,*a):pass
    web=http.server.ThreadingHTTPServer(('127.0.0.1',0),W);threading.Thread(target=web.serve_forever,daemon=True).start()
    def route(r):
        q=r.request
        if '127.0.0.1:%d/'%PORT in q.url and q.method not in('GET','OPTIONS') and '/v1/cmd/get_' not in q.url:return r.abort()
        if S.get('store_copy') and q.url.endswith('/v1/whoami'):
            a=r.fetch();j=a.json();j['local']=sorted(j.get('pulled') or {});return r.fulfill(response=a,json=j)
        return r.abort() if any(h in q.url for h in HOSTS) else r.continue_()
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True,executable_path=chrome());c=b.new_context(viewport={'width':2000,'height':1100});c.route('**/*',route);pg=c.new_page();pg.on('pageerror',lambda e:fault('page error',str(e)[:300]));pg.on('dialog',lambda d:d.dismiss())
        def settle():
            pg.wait_for_timeout(350);a=None;n=0
            for _ in range(50):
                z=pg.evaluate(STATE);n=n+1 if z and z==a else 0;a=z
                if n>=2:return z
                pg.wait_for_timeout(250)
            return a
        def calm(sec=4):   # older runs and chat tests come in after the page opens: the start counts once nothing has changed for some seconds
            a=settle();t=time.time();end=t+60
            while time.time()<end and time.time()-t<sec:
                pg.wait_for_timeout(500);z=pg.evaluate(STATE)
                if z!=a:a=z;t=time.time()
            return a
        def show():
            pg.wait_for_function("typeof subscribeAll==='function'&&typeof renderApp==='function'&&typeof db!=='undefined'&&!!db",timeout=90000);pg.wait_for_timeout(800);pg.evaluate(SH['SIGNIN'],uid)
            pg.wait_for_function("()=>window._elLocal===true&&Array.isArray(trades)&&trades.length>0",timeout=90000);pg.evaluate("()=>{activeTab='augur';augurSub='runs';renderApp();}");pg.wait_for_function("()=>(runHistory||[]).length>100",timeout=90000)
            pg.evaluate("()=>{activeTab='augur';augurSub='cmp2';renderApp();}");pg.wait_for_timeout(1500);pg.evaluate("()=>{const b=document.querySelector('[data-c2view=xplore]');if(b)b.click();}");pg.wait_for_timeout(3000);return calm()
        def start():
            # ALL settings of the screen go back, not two of them (27 December: SOURCE and the axes stayed changed, 17 false faults)
            pg.evaluate("p=>localStorage.setItem('augurPrefs',p)",BASE[0]);pg.reload(wait_until='domcontentloaded');return show()
        pg.goto('http://127.0.0.1:%d/index.html?local=1'%web.server_address[1],wait_until='domcontentloaded');show()
        BASE=[pg.evaluate("()=>{const p=JSON.parse(localStorage.getItem('augurPrefs')||'{}');Object.keys(p).filter(k=>/^res/.test(k)).forEach(k=>delete p[k]);p.resFilt='{}';p.resSegs=['lb'];p.c2Screen='explore';return JSON.stringify(p)}")];z0=start();assert z0 and z0['G'],'Explore did not open';print('start:',z0['rows'],'rows,',{k:v['face'] for k,v in z0['G'].items()},flush=True)
        def judge(w,k,z,opts):
            N[0]+=1;g=z['G'].get(k)
            if not g:return
            f=g['face'];x={'face':f,'rows':z['rows'],'message':z['msg'][:260]}
            if opts is not None:
                on=[o['t'] for o in opts if o['on']];x['lit']=on;lo=f.lower();al=[t for t in on if re.match(r'all\b',t,re.I)]
                if not on:ok=lo in('none','—','custom') or (lo.startswith('all') and z['rows']>0)
                elif al:ok=lo==al[0].lower() or lo.startswith('all')
                elif len(on)==1:ok=lo==on[0].lower()
                else:ok=on[0].lower() in lo
                if not ok:fault(w+': the button does not say what is lit',x)
            if re.match(r'all\b',f,re.I) and z['rows']==0 and k in w and not z0['rows']==0:fault(w+': reads All, but the page is empty',x)
            if f.lower()=='none' and z['rows']>0:fault(w+': reads None, but there are rows',x)
            if z['rows']==0:
                name=re.sub(r'·.*','',k).strip().upper()
                if name not in z['msg'].upper():fault(w+': empty page does not name '+name,x)
        def again(w,k,z):
            N[1]+=1;pg.reload(wait_until='domcontentloaded');y=show();a=z['G'].get(k,{}).get('face');d=((y or {}).get('G') or {}).get(k,{}).get('face')
            if a!=d or z['rows']!=(y or {}).get('rows'):fault(w+': different after a reload',{'before':[a,z['rows']],'after':[d,(y or {}).get('rows')]})
        for k,g in z0['G'].items():
            if ONLY and ONLY not in k.upper():continue
            if time.time()-T0>LIM:fault('time limit before '+k,'');break
            if g['kind']=='menu':
                o0=pg.evaluate(OPEN,k)
                if not o0:fault(k+': menu does not open',g);continue
                judge(k+' at the start',k,z0,o0);empty=False
                for i,o in enumerate(o0[:40]):
                    base=settle();pg.evaluate(OPEN,k);pg.evaluate(PICK,i);z=settle();op=pg.evaluate(OPEN,k) if o['multi'] else (pg.evaluate(OPEN,k));pg.evaluate(CLOSE);w='%s > %s'%(k,o['t']);judge(w,k,z,op)
                    if (z['rows']==0 and not empty) or i==1:empty=empty or z['rows']==0;again(w,k,z)
                    if o['multi']:
                        pg.evaluate(OPEN,k);pg.evaluate(PICK,i);y=settle();op=pg.evaluate(OPEN,k);pg.evaluate(CLOSE);judge(w+' (second click)',k,y,op)
                z=start()
            else:
                for i in ([0,0] if g['kind']=='switch' else range(len(g['opts']))):
                    pg.evaluate("([k,i])=>{const g=[...document.querySelectorAll('[data-rexp=\"1\"] [data-regrp]')].find(x=>x.getAttribute('data-regrp')===k),s=g&&(g.querySelector('.rx-sw')||g.querySelector('.rx-seg').children[i]);if(s)s.click()}",[k,i]);z=settle();h=z['G'].get(k)
                    w='%s > %s'%(k,g['opts'][i] if 'opts' in g else 'click');judge(w,k,z,None)
                    if h and 'opts' in g and not h['face']:fault(w+': nothing lit',h)
                again(w,k,z);z=start()
            if z!=z0:
                D={q:[(z0['G'].get(q) or {}).get('face'),((z or {}).get('G',{}).get(q) or {}).get('face')] for q in set(z0['G'])|set((z or {}).get('G',{})) if z0['G'].get(q)!=(z or {}).get('G',{}).get(q)}
                fault(k+': not back at the start state',{'rows':[z0['rows'],z and z['rows']],'different [start, now]':D});z0=z or z0
            print(k,'done,',len(F),'faults,',int(time.time()-T0),'s',flush=True)
        b.close()
    print('RESULT',len(F),'faults |',N[0],'states looked at,',N[1],'reloads |',int(time.time()-T0),'s');return 1 if F else 0
try:rc=main()
except Exception as e:print('COULD NOT RUN',repr(e)[:600]);rc=2
finally:
    if SRV:SRV.kill()
sys.exit(rc)
