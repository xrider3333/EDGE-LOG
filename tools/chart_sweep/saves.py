"""Does the page really save? (order of 29 December 2026, evening.) tabs.py --part saves_pages / saves_charts calls this. A made-up store of its own: made-up trades and two made-up runs, no real
record in it. Write on the page, load the page again in a browser WITHOUT its own memory (another device), read back; what is meant for this browser only is read back in the same one.
Firestore is played by this program: the same rules (merge, dotted fields, markers, an undefined value is refused), kept in the made-up store. Every real address is refused.
--plant lost: a write is answered with yes and dropped. --plant forget: the browser's own memory drops the settings."""
import http.server,json,os,re,socket,subprocess,sys,tempfile,threading,time,urllib.request,datetime
H=os.path.dirname(os.path.abspath(__file__))
def run(a):
    T0=time.time();O=dict(part=a.part,seed=a.seed,ok=False,flags=[],info={},errs=[],state='COULD NOT RUN',look=dict(theme='dark'));D=tempfile.mkdtemp(prefix='saves_');sv=None;done=[]
    def flag(x):
        if x not in O['flags']:O['flags'].append(x)
    try:
        q=socket.socket();q.bind(('127.0.0.1',0));port=q.getsockname()[1];q.close();STORE='http://127.0.0.1:%d'%port;assert port!=8791
        env=dict(os.environ,EDGELOG_HOME=D+'/home',EDGELOG_FS_MIRROR_DB=D+'/made_up.db',EDGELOG_CHART_READY='0');os.environ.update(EDGELOG_FS_MIRROR_DB=env['EDGELOG_FS_MIRROR_DB'],EDGELOG_HOME=env['EDGELOG_HOME'])
        sys.path.insert(0,a.repo+'/tools');import fs_mirror
        con=fs_mirror.connect(D+'/made_up.db');day=str(datetime.date.today());ops=[('trades/mt%d'%i,'set',dict(symbol='MNQ',type='LONG',date='2026-12-%02d'%(14+i),entryTime='10:0%d'%i,exitTime='10:3%d'%i,entry=100+i,exit=101+i,pnl=2.0,size=1,setup='TEST',notes='',createdAt=day)) for i in range(3)]
        ops+=[('runs/%d'%i,'set',dict(strategy='sweep_test',timestamp='2026-12-2%dT10:00:00'%i,instrument='NQ',timeframe='5m',starred=0,archived=0,note='',metrics={},status='done')) for i in(1,2)]
        ops+=[('meta/sweep','set',dict(x=1)),('lessons/l0','set',dict(title='first',body='made up',date='2026-12-01',createdAt=day)),('missed_trades/m0','set',dict(symbol='NQ',type='LONG',date='2026-12-01',entryTime='10:00',note='made up',setup='TEST',createdAt=day)),('board/b0','set',dict(x=1)),('backtests/b0','set',dict(x=1,status='done'))]
        fs_mirror.record_many(con,ops)
        C=('trades','runs','meta','lessons','missed_trades','board','control','backtests','commands','paper_trades')
        def alive():
            c=fs_mirror.connect(D+'/made_up.db')
            while sv is None or sv.poll() is None:
                with c:c.executemany('insert or replace into live(coll,at) values(?,?)',[(x,time.time()) for x in C])
                time.sleep(40)
        with con:con.executemany('insert or replace into pulls(coll,at,n) values(?,?,1)',[(x,time.time()) for x in C])
        sv=subprocess.Popen([sys.executable,a.repo+'/tools/fs_mirror_server.py','--port',str(port)],env=env,cwd=a.repo,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));threading.Thread(target=alive,daemon=True).start()
        for _ in range(60):
            try:UID=json.load(urllib.request.urlopen(STORE+'/v1/whoami',timeout=5))['uid'];break
            except OSError:time.sleep(.5)
        def doc(p):
            try:return json.load(urllib.request.urlopen(STORE+'/v1/doc/'+p,timeout=20))['data']
            except urllib.error.HTTPError:return None
        def coll(c):return {x['id']:x['data'] for x in json.load(urllib.request.urlopen(STORE+'/v1/coll/'+c,timeout=20))['docs']}
        def cloud(path,op,data):   # what Firestore does with a write
            if a.plant=='lost':return
            now=datetime.datetime.now(datetime.timezone.utc).isoformat();old=None if op=='set' else doc(path)
            if op=='delete':return fs_mirror.record_many(con,[(path,'delete',None)])
            if op=='update' and old is None:raise KeyError('not-found')
            new=old or {}
            def one(d,k,v,deep):
                if isinstance(v,dict) and '__fv' in v:
                    f,x=v['__fv'],v.get('x');cur=d.get(k)
                    if f=='ts':d[k]=now
                    elif f=='inc':d[k]=(cur if isinstance(cur,(int,float)) else 0)+x
                    elif f=='union':d[k]=(cur if isinstance(cur,list) else [])+[y for y in x if y not in (cur or [])]
                    elif f=='remove':d[k]=[y for y in (cur or []) if y not in x]
                    else:d.pop(k,None)
                elif isinstance(v,dict):
                    t=d[k] if deep and isinstance(d.get(k),dict) else {}
                    for m in v:one(t,m,v[m],True)
                    d[k]=t
                else:d[k]=v
            for k,v in data.items():
                t=new;ks=k.split('.') if op=='update' else [k]
                for m in ks[:-1]:t=t.setdefault(m,{})
                one(t,ks[-1],v,op!='update')
            fs_mirror.record_many(con,[(path,'set',new)])
        page=open(a.repo+'/index.html',encoding='utf-8',newline='').read();O['version']=re.search(r"^const VERSION='([^']*)'",page,re.M)[1]
        for x,y in(("function _fsuInstall(){if(_fsu.on)return;try{const F=firebase.firestore;","function _fsuInstall(){if(_fsu.on)return;try{const F=firebase.firestore;window._cloud(F);"),("window._mcPickT=k=>mcPick(k);","window._mcPickT=k=>mcPick(k);window._mcEval=s=>eval(s);")):
            if page.count(x)!=1:raise ValueError('the page has this text %d times: %s'%(page.count(x),x[:60]))
            page=page.replace(x,y)
        page=page.replace('http://127.0.0.1:8791',STORE)
        SHIM="""window._sent=[];window._cloud=F=>{const DR=F.DocumentReference.prototype,CR=F.CollectionReference.prototype,V=F.FieldValue,T=(k,g)=>{const o=V[k];V[k]=function(...x){const r=o.apply(V,x);r._pl=g(x);return r;};};
T('serverTimestamp',()=>({__fv:'ts'}));T('increment',x=>({__fv:'inc',x:x[0]}));T('arrayUnion',x=>({__fv:'union',x:x}));T('arrayRemove',x=>({__fv:'remove',x:x}));T('delete',()=>({__fv:'del'}));
const enc=(v,p)=>{if(v===undefined)throw new Error('Unsupported field value: undefined (field '+p+')');if(!v||typeof v!=='object')return v;if(v._pl)return v._pl.x?{__fv:v._pl.__fv,x:enc(v._pl.x,p)}:v._pl;if(v instanceof Date)return v.toISOString();if(typeof v.toDate==='function')return v.toDate().toISOString();if(Array.isArray(v))return v.map((x,i)=>enc(x,p+'.'+i));const o={};for(const k in v)o[k]=enc(v[k],(p?p+'.':'')+k);return o;};
const send=async(ref,op,d)=>{const b=JSON.stringify(op==='delete'?null:enc(d,''));window._sent.push(op+' '+ref.path.split('/').slice(2).join('/'));const r=await fetch('/__cloud?op='+op+'&path='+encodeURIComponent(ref.path.split('/').slice(2).join('/')),{method:'POST',body:b});if(!r.ok){const e=new Error(await r.text());e.code='not-found';throw e;}};
DR.set=async function(d,o){return send(this,o&&o.merge?'merge':'set',d);};DR.update=async function(d){return send(this,'update',d);};DR.delete=async function(){return send(this,'delete');};CR.add=async function(d){const r=this.doc();await r.set(d);return r;};};"""
        BARS="""()=>{window._runCmd=async(a,p)=>{if(a!=='get_bars')throw new Error('not in this test: '+a);const n={'10s':1/6,'1s':1/60,'1m':1,'5m':5,'15m':15,'30m':30}[p.timeframe]||5,d0=Date.parse(String(p.entry_time).slice(0,10)+'T00:00:00Z'),pad=Math.min(+p.pad_sessions||0,8),B=[];
for(let q=-pad-3;q<=pad+1;q++){const d=new Date(d0+q*864e5),w=d.getUTCDay();if(!w||w===6||d>Date.now())continue;for(let m=570;m<(n<1?600:960);m+=n){const s=Math.round(m*60),x=20000+20*Math.sin(m/17+q),t=new Date(d.getTime()+s*1000).toISOString();B.push({t:t.slice(0,10)+' '+t.slice(11,n<1?19:16),o:x,h:x+5,l:x-5,c:x+2,v:100});}}
return {ok:true,bars:B,overlays:{vwap:[]},entry_idx:null,exit_idx:null,meta:{}};};}"""
        class W(http.server.SimpleHTTPRequestHandler):
            def __init__(s,*x,**k):super().__init__(*x,directory=a.repo,**k)
            def out(s,c,b,t='text/html; charset=utf-8'):s.send_response(c);s.send_header('Content-Type',t);s.send_header('Content-Length',str(len(b)));s.end_headers();s.wfile.write(b)
            def do_GET(s):
                if s.path.split('?')[0]!='/index.html':return super().do_GET()
                s.out(200,page.encode('utf-8'))
            def do_POST(s):
                import urllib.parse as U;z=dict(U.parse_qsl(U.urlparse(s.path).query));b=json.loads(s.rfile.read(int(s.headers.get('Content-Length') or 0)) or b'null')
                try:cloud(z['path'],z['op'],b);s.out(200,b'{}')
                except Exception as e:s.out(404,str(e).encode())
            def log_message(s,*x):pass
        srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),W);threading.Thread(target=srv.serve_forever,daemon=True).start();URL='http://127.0.0.1:%d/index.html?local=1'%srv.server_address[1]
        from tabs_common import HOSTS,SIGN
        def route(q):
            u=q.request.url
            if any(h in u for h in HOSTS):return q.abort()
            if a.plant=='lost' and u.startswith(STORE) and q.request.method not in('GET','OPTIONS') and '/v1/cmd/' not in u:return q.fulfill(status=200,body='{}',headers={'Access-Control-Allow-Origin':'*'})
            return q.continue_()
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            k=dict(headless=True,args=['--disable-gpu','--renderer-process-limit=1']);k.update(dict(executable_path=a.chrome) if a.chrome else dict(channel='chrome'));b=p.chromium.launch(**k);say={'t':''};asked=[]
            def dev():
                c=b.new_context(viewport=dict(width=1920,height=1080));c.route('**/*',route);c.add_init_script(SHIM+("const _si=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(/^(el_prefs|augurPrefs|el_mc)$/.test(k)&&this.length>3)return;return _si.call(this,k,v);};" if a.plant=='forget' else ''));g=c.new_page();g.set_default_timeout(30000)
                g.on('dialog',lambda d:(asked.append(d.message[:80]),d.accept(say['t']) if d.type=='prompt' else d.accept()));g.on('pageerror',lambda e:None if re.search('firebase is not defined|sweep: no token|Failed to fetch',str(e)) else O['errs'].append(str(e)[:200]));load(g);return g
            def load(g):
                ready="typeof subscribeAll==='function'&&typeof renderApp==='function'&&typeof db!=='undefined'&&!!db";g.goto(URL,wait_until='domcontentloaded');g.wait_for_function(ready);g.evaluate(SIGN,UID)
                g.wait_for_function("()=>window._elLocal===true&&(trades||[]).length>0&&(runHistory||[]).length>0");g.wait_for_timeout(800);g.evaluate(BARS)
            def tab(g,t,sub=''):g.evaluate("([t,s])=>{(0,eval)(\"activeTab='\"+t+\"';\"+(s?\"augurSub='\"+s+\"';\":'')+'renderApp()')}",[t,sub]);g.wait_for_timeout(1200)
            def other(g):   # another device: nothing in its memory
                g.context.close();return dev()
            def chk(w,ok,x=''):
                done.append(w)
                if not ok:flag('%s: not saved%s'%(w,(' ('+str(x)[:160]+')') if x!='' else ''))
            def part(w,f):
                if (w in('note on a chart','chart layout','settings'))!=(a.part=='saves_charts'):return
                try:return f()
                except Exception as e:flag('%s: could not be tried: %s'%(w,repr(e)[:260]))
            g=dev()
            # RESULTS: star, note of a run, archive
            def results():
                nonlocal g
                tab(g,'augur','runs');s=g.locator('[data-star]:visible').first;rid=s.get_attribute('data-star');s.click();g.wait_for_timeout(1200);g=other(g)
                star="i=>{const r=(runHistory||[]).find(x=>String(x.id)===i);return r?!!r.starred:null;}";chk('star of a run',g.evaluate(star,rid) is True,'after loading again: %s'%g.evaluate(star,rid));tab(g,'augur','runs')
                chk('star of a run, drawn','\u2605' in (g.locator('[data-star="%s"]:visible'%rid).first.inner_text()));g.locator('[data-star="%s"]:visible'%rid).first.click();g.wait_for_timeout(1200);g=other(g);chk('star taken off',not g.evaluate(star,rid) and bool('star of a run' in done and 'update runs/'+rid))
            part('star of a run',results)
            def runnote():   # the note button of a run asks for the text in a question box
                nonlocal g
                def press(t):
                    nonlocal g
                    g.evaluate("()=>{activeTab='augur';augurSub='runs';augurRunSel='1';renderApp();}");g.wait_for_selector('#det-note');g.wait_for_timeout(700);say['t']=t;g.click('#det-note');g.wait_for_timeout(1200);say['t']='';g=other(g)
                    return g.evaluate("()=>((runHistory||[]).find(x=>String(x.id)==='1')||{}).note||''")
                x=press('note of run one');chk('note of a run',x=='note of run one',x);x=press('');chk('note of a run cleared','note of a run' in done and x=='',x)
            part('note of a run',runnote)
            def missed():
                nonlocal g
                tab(g,'home');g.evaluate("()=>{window._hmMissedEdit={type:'LONG',date:'2026-12-15',source:'form'};_hmFoldSet('missed',true);renderApp();}");g.wait_for_timeout(900)
                for i,v in(('setup','CBU'),('symbol','MNQ'),('time','10:15'),('entry','25010.25'),('note','first words \u201cquoted\u201d')):g.fill('#hmmf-'+i,v)
                g.click('#hmmf-save');g.wait_for_timeout(1200);g=other(g);F="()=>(missedTrades||[]).filter(m=>m.setup==='CBU').map(m=>[m.id,m.symbol,m.date,m.entryTime,m.entry,m.note])";m=g.evaluate(F)
                chk('SHOULD HAVE TRADED entry',len(m)==1 and m[0][1:]==['MNQ','2026-12-15','10:15',25010.25,'first words \u201cquoted\u201d'],m)
                if not m:return
                tab(g,'home');g.evaluate("i=>window.hmEditMissed(i)",m[0][0]);g.wait_for_timeout(900);g.fill('#hmmf-note','second words');g.click('#hmmf-save');g.wait_for_timeout(1200);g=other(g);n=g.evaluate(F);chk('SHOULD HAVE TRADED note changed',len(n)==1 and n[0][5]=='second words' and n[0][:5]==m[0][:5],n)
                tab(g,'home');g.evaluate("i=>window.hmDeleteMissed(i)",m[0][0]);g.wait_for_timeout(1200);g=other(g);chk('SHOULD HAVE TRADED entry deleted',not g.evaluate(F) and g.evaluate("()=>missedTrades.length")==1)
            part('SHOULD HAVE TRADED',missed)
            def ledger():   # the owner's way: click the trade, type into the note box, click somewhere else
                nonlocal g
                tab(g,'home');g.locator('[data-hmid="mt1"]:not(select):visible').first.click();g.wait_for_selector('#hm-sheet-notes');g.click('#hm-sheet-notes');g.keyboard.type('my note');g.evaluate("()=>document.activeElement.blur()");g.wait_for_timeout(1300);r=(doc('meta/trades_index') or {}).get('recent') or [];g=other(g)
                x=g.evaluate("()=>(trades.find(t=>t.id==='mt1')||{}).notes");chk('note of a LEDGER trade',x=='my note',x);chk('note of a LEDGER trade, in the list of changes',any(((x.get('trade') or {}).get('notes'))=='my note' for x in r),len(r))
            part('note of a LEDGER trade',ledger)
            def journal():
                nonlocal g
                tab(g,'home')
                if not g.locator('#hlb:visible').count():g.click('#hm-journal-hd')
                g.wait_for_selector('#hlb');[(g.click(k),g.keyboard.type(v)) for k,v in(('#hlt','t1'),('#hltags','a, b'),('#hlb','typed into the box'))];g.click('#hladd');g.wait_for_timeout(1200);g=other(g)
                x=g.evaluate("()=>(lessons||[]).filter(l=>l.title==='t1').map(l=>[l.body,l.tags])");chk('JOURNAL entry',x==[['typed into the box',['a','b']]],x)
            part('JOURNAL entry',journal)
            E="s=>window._mcEval(s)"
            def opench(h):   # CHARTS with made-up candles
                h.evaluate("()=>{window._lwMulti({});}")
                h.wait_for_function("()=>{const s=window._mcState&&window._mcState();return s&&s.lib&&s.panes.length&&s.panes.every(p=>p.chart&&!p.busy&&p.bars>0);}",timeout=30000);h.wait_for_timeout(900)
            def chart():
                nonlocal g
                opench(g);NEW="JSON.stringify(Object.values(cnAll().n).map(x=>[x.id,x.text,x.sym,x.barNy,x.stop,x.num]))";box='[data-mccn] '
                want=json.loads(g.evaluate(E,"(()=>{const P=MC.P[MC.act],i=P.bars.length-20;cnOpen(P,i,null,200,200);return JSON.stringify([P.sym,new Date((P.bars[i].time+cnOff(P))*1000).toISOString().slice(0,19).replace('T',' ')]);})()"))
                g.fill(box+'[data-cnpx="stop"]','19990.25');g.click(box+'[data-cntx]');g.keyboard.type('chart words');g.click(box+'[data-cnok]');g.wait_for_timeout(1200);g=other(g);opench(g);g.evaluate(E,"cnPull(true)");g.wait_for_timeout(1500);n=json.loads(g.evaluate(E,NEW))
                chk('note on a chart',len(n)==1 and n[0][1:]==['chart words',want[0],want[1],19990.25,1],n)
                if not n:return
                g.evaluate(E,"cnOpen(MC.P[MC.act],-1,'%s',200,200)"%n[0][0]);g.fill(box+'[data-cntx]','other words');g.click(box+'[data-cnok]');g.wait_for_timeout(1200);g=other(g);opench(g);g.evaluate(E,"cnPull(true)");g.wait_for_timeout(1500);m=json.loads(g.evaluate(E,NEW));chk('note on a chart changed',len(m)==1 and m[0][1]=='other words' and m[0][2:]==n[0][2:],m)
                g.evaluate(E,"cnOpen(MC.P[MC.act],-1,'%s',200,200)"%n[0][0]);g.click(box+'[data-cndel]');g.wait_for_timeout(1200);g=other(g);opench(g);g.evaluate(E,"cnPull(true)");g.wait_for_timeout(1500);chk('note on a chart deleted',json.loads(g.evaluate(E,NEW))==[])
            part('note on a chart',chart)
            def layout():   # the same browser, loaded again: layout, market, bar size, indicators, one study's own setting
                opench(g);LOOK="JSON.stringify([MC.cfg.lay,MC.P.map(P=>P.sym+' '+P.tf),Object.keys(MC.cfg.ind).filter(k=>MC.cfg.ind[k]).sort()])";o=json.loads(g.evaluate(E,LOOK));press="k=>{const b=window._mcEval('MC.ov').querySelector(k);if(!b)throw new Error('no button '+k);b.click();}"
                lay='4' if o[0]!='4' else '2';g.evaluate(press,'[data-mclay="%s"]'%lay);g.wait_for_timeout(1500)
                for k in('bb','rsi','ma'):g.evaluate(press,'[data-mcmenu="ind"] [data-mcind="%s"]'%k);g.wait_for_timeout(500)
                g.evaluate(E,"mcAct(1);mcSetSym('ES');mcSetTf('15m')");g.wait_for_timeout(2500);a=json.loads(g.evaluate(E,LOOK));g.evaluate("()=>localStorage.setItem('el_keep','1')");g.reload(wait_until='domcontentloaded');load(g);opench(g);b1=json.loads(g.evaluate(E,LOOK))
                chk('chart layout',a[0]==lay and b1[0]==lay,[o[0],a[0],b1[0]]);chk('market and bar size of a chart',a[1]!=o[1] and 'ES 15m' in a[1] and b1[1]==a[1],[a[1],b1[1]]);chk('indicators of a chart',a[2]!=o[2] and b1[2]==a[2],[o[2],a[2],b1[2]])
            part('chart layout',layout)
            # settings are kept in this browser: the same one, loaded again
            def settings():
                g.evaluate("()=>{savePref('theme','paper');applyTheme();localStorage.setItem('el_keep','1');}");tab(g,'augur','cmp2');g.evaluate("()=>{if(window._reP)window._reP[1]('c2Screen','lead');renderApp();}");g.wait_for_timeout(700)
                b0=g.evaluate("()=>JSON.parse(localStorage.getItem('augurPrefs')||'{}').c2Screen");g.reload(wait_until='domcontentloaded');load(g)
                chk('theme',g.evaluate("()=>document.documentElement.getAttribute('data-theme')")=='paper');chk('screen of RESULTS',b0=='lead' and g.evaluate("()=>JSON.parse(localStorage.getItem('augurPrefs')||'{}').c2Screen")=='lead',b0)
            part('settings',settings);b.close()
        O['info']=dict(tried=len(done),checks=done,questions=sorted(set(asked)))
        need=8 if a.part=='saves_charts' else 11
        if len(done)<need and not O['flags']:flag('only %d of %d things were tried'%(len(done),need))
        for x in sorted(set(O['errs'])):flag('page error: '+x)
        O['errs']=[];O['state']='DONE';O['ok']=not O['flags']
    except Exception as e:O['why']=repr(e)[:700]
    finally:
        if sv:sv.kill()
    O['s']=int(time.time()-T0);json.dump(O,open(a.out,'w',encoding='utf-8'),ensure_ascii=False,indent=1);print(json.dumps(O,ensure_ascii=False,indent=1)[:9000]);sys.stdout.flush()
    try:
        sv and sv.wait(5);import shutil;shutil.rmtree(D,ignore_errors=True)
    except Exception:pass
    os._exit(0 if O['ok'] else 1 if O['state']=='DONE' else 2)
