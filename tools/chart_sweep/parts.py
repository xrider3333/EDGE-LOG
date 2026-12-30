"""The chart sweep in parts beside each other: every part has its own headless Chrome, every worker its own test server.
  Below normal priority; starts with --workers and adds one while the processor is under 70 % and 5 GB are free, 6 at most.
  --port N = share a running test server (the part 'ones' always has its own: it switches the server's 1 second file).
  python -X utf8 parts.py --wt <checkout with index.html> --shared <checkout with the price files> --cfg pass.json --out DIR [--workers 6] [--only a,b]
DIR/<part>.json = {part, step, sec, flags, errs, ok}; DIR/ALL.json last. No part runs longer than 290 s. Nothing is written outside DIR."""
import sys,os,json,time,subprocess,tempfile,shutil,threading,queue,argparse,urllib.request,socket
from websockets.sync.client import connect
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE);import see
LIMIT=205   # seconds a part may run: one_chrome.py ends everything at 240
MODS="set ctx persist ind draw ui ws nt cond sweep matrix lab flag ones live slow speed last hidden late exc keep minfail wander".split()
def parts(walks=3,seed=0,skip=(),inds=4):
    P=[('keep',dict(only=['keep','minf'])),('exc',dict(only=['exc'])),('rtt',dict(only=['rtt','late','hid'])),('set',dict(only=['set','cond','cond2','live','bar','hv']))]
    P+=[('wander%d'%i,dict(only=['wander'],walk=1000*(seed or 1)+i)) for i in range(walks)]
    P+=[('hvol%d'%i,dict(only=['ind'],ind=['hvol'],indCS=[i,3])) for i in range(3)]
    P+=[('ind%d'%i,dict(only=['ind'],indS=[i,inds])) for i in range(inds)]
    P+=[('draw%d'%i,dict(only=['draw'],drawS=[i,6])) for i in range(6)]
    P+=[('mx%d'%i,dict(only=['mx'],mxS=[i,4])) for i in range(4)]
    P+=[('lay',dict(only=['lay','ovl','sync','rail'])),('trade',dict(only=['note','trade','newest','tmode'])),('ws',dict(only=['wsT','wsN','wsHop'])),
        ('jump',dict(only=['jsync','lib'])),('load',dict(only=['fwd','loadc'])),('xh',dict(only=['xh','alb','room'])),('ndr',dict(only=['ndr'])),('xho',dict(only=['xho']))]
    P+=[('rpd%d'%i,dict(only=['rpd'],rp=[s])) for i,s in enumerate(['@a','@m','MES','MNQ','QQQ'])]
    P+=[('rps%d'%i,dict(only=['rps'],rpsS=[i,6])) for i in range(6)]
    P+=[('last%d'%i,dict(only=['last'],lastS=[i,7])) for i in range(7)]
    P+=[('days',dict(only=['days10'])),('slow',dict(only=['slow'])),('cmp',dict(only=['cmp'])),('wl',dict(only=['wl','fresh'])),
        ('ones',dict(only=['oneS','real1'])),('fast',dict(only=['fast','persist'],keepCheck=1))]
    return [(n,dict(o,only=[k for k in o['only'] if k not in skip])) for n,o in P if any(k not in skip for k in o['only'])]
PS="""(()=>{const S=window._S||{step:'boot',r:{}},o={},q={},c={};for(const k in S.r){if(/_ms$/.test(k)){o[k.slice(0,-3)]=Math.round(S.r[k]/1000);continue;}const v=S.r[k];
 const b=v&&typeof v==='object'?[].concat(v.bad||[],v.err||[],v.errors||[],v.skip||v.skipped||[],v.fails||[],v.noOutput||[],v.noPaint||[],v.notStored||[],v.also||[],v.cancel||[],v.defaults||[],v.undo||[]):[];if(b.length)q[k]=b.slice(0,40);
 if(v&&typeof v==='object'){const z={};for(const f in v){if(typeof v[f]==='number')z[f]=v[f];else if(Array.isArray(v[f])&&v[f].length)z['#'+f]=v[f].length;}c[k]=z;}}
 return JSON.stringify({pick:S.pick||null,step:S.step,sec:o,flags:q,cnt:c,errs:window._errs,sum:S.step==='done'?T.sweepSum():null});})()"""
class Tab:
    def __init__(s,w,h):
        exe=next(p for p in (os.path.join(os.environ.get(e,''),'Google/Chrome/Application/chrome.exe') for e in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')) if os.path.exists(p))
        s.dir=tempfile.mkdtemp(prefix='chartsweep_');s.p=subprocess.Popen([exe,'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+s.dir,'--window-size=%d,%d'%(w,h),'--disable-background-timer-throttling','--disable-renderer-backgrounding','--js-flags=--max-old-space-size=1500','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        f=os.path.join(s.dir,'DevToolsActivePort')
        for _ in range(300):
            try:
                if os.path.exists(f) and open(f).read().strip():break
            except PermissionError:pass   # Chrome still writes it
            time.sleep(.2)
        port=open(f).read().split()[0];L=json.load(urllib.request.urlopen('http://127.0.0.1:%s/json/list'%port,timeout=20))
        s.ws=connect(next(x for x in L if x['type']=='page')['webSocketDebuggerUrl'],max_size=None,open_timeout=30);s.n=0
        s.cmd('Page.enable');s.cmd('Runtime.enable')
        if w<768:s.cmd('Emulation.setDeviceMetricsOverride',width=w,height=h,deviceScaleFactor=2,mobile=True);s.cmd('Emulation.setTouchEmulationEnabled',enabled=True)
    def cmd(s,m,**k):
        s.n+=1;me=s.n;s.ws.send(json.dumps({'id':me,'method':m,'params':k}));end=time.time()+90
        while time.time()<end:
            r=json.loads(s.ws.recv(timeout=max(1,end-time.time())))
            if r.get('method')=='Page.javascriptDialogOpening':s.n+=1;s.ws.send(json.dumps({'id':s.n,'method':'Page.handleJavaScriptDialog','params':{'accept':True}}))
            if r.get('id')==me:
                if 'error' in r:raise RuntimeError(m+': '+str(r['error']))
                return r['result']
        raise TimeoutError(m)
    def js(s,e):
        r=s.cmd('Runtime.evaluate',expression=e,awaitPromise=True,returnByValue=True)
        if 'exceptionDetails' in r:raise RuntimeError(str(r['exceptionDetails'].get('exception',{}).get('description'))[:400])
        return r['result'].get('value')
    def close(s):
        try:s.cmd('Browser.close')
        except Exception:pass
        try:s.p.wait(8)
        except Exception:subprocess.run(['taskkill','/F','/T','/PID',str(s.p.pid)],capture_output=True)
        shutil.rmtree(s.dir,ignore_errors=True)
def server(wt,shared):
    q=socket.socket();q.bind(('127.0.0.1',0));port=q.getsockname()[1];q.close()
    p=subprocess.Popen([sys.executable,'-u',os.path.join(HERE,'srv.py'),wt,shared,str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(240):
        try:urllib.request.urlopen('http://127.0.0.1:%d/_t/stub.js'%port,timeout=5);break
        except Exception:time.sleep(.5)
    else:raise RuntimeError('test server did not start')
    urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/cmd/sweep_1s'%port,data=b'{"on":true}'),timeout=60).read()
    return p,port
def boot(t,url,theme,B):
    b0=time.time();t.cmd('Page.navigate',url=url);end=time.time()+90
    while time.time()<end:
        time.sleep(1)
        try:
            if t.js("document.readyState==='complete'&&!!window.T&&!!window._mcEval&&!!window._lwMulti"):break
        except Exception:pass
    B['page']=round(time.time()-b0);time.sleep(2)
    if theme!='dark':t.js("(0,eval)(\"prefs.theme='%s';applyTheme()\")"%theme)
    for n in MODS:
        for k in range(4):
            try:t.js("T.load('%s').then(()=>1)"%n);break
            except RuntimeError:
                if k==3:raise
                time.sleep(2)
    B['modules']=round(time.time()-b0);t.js("T.open({})");B['chart']=round(time.time()-b0)
def run(name,over,cfg,port,out):
    T0=time.time();d={'step':'start','flags':{},'errs':[],'sec':{}};t=None;c=dict(cfg,**over);theme=c.pop('theme','dark');w,h=c.pop('size',[1500,900]);url='http://127.0.0.1:%d/index.html'%port
    try:
        t=Tab(w,h);d['boot']={};boot(t,url,theme,d['boot']);d['version']=t.js("T.E('VERSION')");d['syntax']=t.js("JSON.stringify(T.parse())") if name=='set' else None
        t.js("(T.sweepA(%s),1)"%json.dumps(c))
        while time.time()-T0<LIMIT:
            time.sleep(1.5);d.update(json.loads(t.js(PS)))
            if d['step']=='done':break
        if d['step']=='done':
            for k in over['only']:   # a step that never ran, or ran over nothing, is no clean step
                if k not in d['sec']:d['flags'][k]=d['flags'].get(k,[])+['did not run']
                z=d['cnt'].get(k,{});m={'ind':'n','draw':'n','mx':'cells','rps':'n','last':'n','rpd':'n','keep':'n','exc':'n','minf':'n','late':'n','hid':'n','cmp':'n','alb':'n','wander':'checks'}.get(k)
                if m and not z.get(m):d['flags'][k]=d['flags'].get(k,[])+['counted nothing: '+json.dumps(z)]
            for k,v in (d.get('sum') or {}).items():
                if isinstance(v,dict) and v.get('noEffect'):d['flags'][k]=d['flags'].get(k,[])+['no effect: '+str(q) for q in (v['noEffect'] if isinstance(v['noEffect'],list) else [v['noEffect']])]
        if d['step']=='done' and over.get('keepCheck'):
            t.cmd('Page.navigate',url=url);time.sleep(5);[t.js("T.load('%s').then(()=>1)"%n) for n in ('set','ctx','persist')];t.js("T.open({}).then(()=>T.wait(1500))");d['saved']=json.loads(t.js("JSON.stringify(T.persistCheck())"))
            if d['saved']['diff'] or d['saved']['rail']!='same':d['flags']['after reload']=d['saved']['diff'] or [d['saved']['rail']]
    except Exception as e:d['errs']=(d.get('errs') or [])+['RUNNER %s: %s'%(type(e).__name__,str(e)[:300])]
    finally:
        if t:
            try:see.tab(t,os.path.join(out,'see'),name,d.get('version'))
            except Exception as e:d['see']='nothing saved: '+str(e)[:120]
            t.close()
    d['part']=name;d['t']=round(time.time()-T0);d['ok']=d['step']=='done' and not d['errs'] and not d['flags']
    json.dump(d,open(os.path.join(out,name+'.json'),'w',encoding='utf-8'),indent=1);print('%-6s %-5s %4d s %s %s %s'%(name,'CLEAN' if d['ok'] else 'FLAG',d['t'],d['step'],json.dumps(d['flags'])[:500],d['errs'][:3]),flush=True);return d
def main():
    a=argparse.ArgumentParser();[a.add_argument('--'+k) for k in ('wt','shared','cfg','out','only')];a.add_argument('--workers',type=int,default=1);a.add_argument('--port',type=int);a.add_argument('--extra');a=a.parse_args()
    cfg=json.load(open(a.cfg,encoding='utf-8'));os.makedirs(a.out,exist_ok=True);L=[p for p in parts() if not a.only or p[0] in a.only.split(',')]+[tuple(x) for x in json.loads(a.extra or '[]')];Q=queue.Queue();[Q.put(p) for p in L];R=[];T0=time.time();want=[p[0] for p in L];halved=[]
    import psutil;psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS);free=lambda:psutil.virtual_memory().available/2**30
    def one(n,o,port):
        while free()<2.5:time.sleep(3)
        d=run(n,o,cfg,port,a.out)
        R.append(d)
    SV=[] if a.port else [server(a.wt,a.shared) for _ in range(min(2,a.workers))];turn=iter(range(99))
    def work():
        port=a.port or SV[next(turn)%len(SV)][1]
        try:
            while True:
                try:n,o=Q.get_nowait()
                except queue.Empty:return
                if n=='ones':
                    p2,q2=server(a.wt,a.shared)
                    try:one(n,o,q2)
                    finally:p2.terminate()
                else:one(n,o,port)
        finally:pass
    W=[threading.Thread(target=work) for _ in range(min(a.workers,len(L)))]
    for w in W:w.start();time.sleep(3)
    while any(w.is_alive() for w in W):
        c=psutil.cpu_percent(10);k=sum(w.is_alive() for w in W)
        if a.workers>1 and k<6 and c<60 and free()>5 and not Q.empty():w=threading.Thread(target=work);W.append(w);w.start();print('one more beside: %d (processor %d %%)'%(k+1,c),flush=True)
    for q in SV:q[0].terminate()
    bad=[r['part'] for r in R if not r['ok']];miss=[w for w in want if w not in [x['part'] for x in R]];bad+=['%s: no result'%w for w in miss];z=dict(parts=len(R),wanted=len(want),halved=halved,flagged=bad,sec=round(time.time()-T0),versions=sorted({r.get('version') or '?' for r in R}),cfg=cfg);json.dump(z,open(os.path.join(a.out,'ALL.json'),'w'),indent=1);print('ALL',json.dumps(z))
if __name__=='__main__':main()
