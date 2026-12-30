"""loop.py KIND settings.json : ONE round of one kind of page check, called again and again by start.py (order of 29 December 2026: day and night until 10 clean in a row).
KIND = charts (board 435) | explore (436) | tabs (437: LEDGER, both PAPER pages, RESULTS, LEADERBOARD, and once a day the names pass). Exit 0 = the round ended, 10 = the goal is reached, 3 = stopped, 4 = could not run.
Every flag goes to settings 'copy_to' within half a minute. Charts: up to 3 browsers, the 2nd and 3rd only while the PC has room; EXPLORE one. No backtest, no order; of the repo only price files and the list of runs are read."""
import glob,json,os,random,re,shutil,subprocess,sys,time,urllib.request
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import accts,room
KIND=sys.argv[1];S=json.load(open(sys.argv[2],encoding='utf-8'));C=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).replace('\\','/');W=S['work'];K=W+'/'+KIND;OUT=S['copy_to']+'/'+KIND;REPO=S['repo'];PACK=S['pack'];GOAL=S.get('goal',10)
COMMIT=open(C+'/COMMIT.txt').read().strip();VER=re.search(r"^const VERSION='([^']*)'",open(C+'/index.html',encoding='utf-8').read(),re.M)[1];stop=lambda:os.path.exists(W+'/STOP') or os.path.exists(W+'/STOP_'+KIND)
LOW=subprocess.BELOW_NORMAL_PRIORITY_CLASS|subprocess.CREATE_NO_WINDOW;PY=[sys.executable,'-X','utf8','-u']
for d in('/tmp','/home/fs_mirror'):os.makedirs(K+d,exist_ok=True)
env=dict(os.environ,TEMP=K+'/tmp',TMP=K+'/tmp',EDGELOG_HOME=K+'/home',PYTHONPYCACHEPREFIX=W+'/pyc',CHART_SWEEP_DB=K+'/registry.db',PYTHONUTF8='1')
def say(s):
    s=time.strftime('%m-%d %H:%M:%S ')+KIND+': '+s;print(s,flush=True)
    with open(K+'/log.txt','a',encoding='utf-8') as h:h.write(s+'\n')
def copy(f,sub=''):
    try:os.makedirs(OUT+sub,exist_ok=True);shutil.copy2(f,OUT+sub)
    except OSError as e:print('copy not possible',e,flush=True)
load=lambda f:json.load(open(f,encoding='utf-8'))
def rounds():return sorted(glob.glob(K+'/r[0-9][0-9][0-9]'))
def state(d):return load(d+'/round.json') if os.path.exists(d+'/round.json') else {}
def put(d,**k):json.dump(dict(state(d),**k),open(d+'/round.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
def row():
    n=0
    for d in rounds():
        s=state(d).get('end');n=n+1 if s=='CLEAN' else 0 if s in('FLAGS','NOT WHOLE') else n
    return n
def summary(d,now=''):
    z=state(d);P=[(os.path.basename(f)[:-5],load(f)) for f in sorted(glob.glob(d+'/*.json')) if os.path.basename(f) not in('round.json','cfg.json','plan.json')];Q=load(d+'/plan.json') if os.path.exists(d+'/plan.json') else []
    L=['%s: %d clean rounds in a row, goal %d'%(KIND.upper(),row(),GOAL),'written %s'%time.strftime('%m-%d %H:%M'),'','%s, page v%s (%s): %d of %d parts done, %s'%(os.path.basename(d),z.get('version'),z.get('commit','')[:8],len(P),len(Q),z.get('end') or now or 'running')]
    for n,x in P:
        if not x['ok']:L.append('  FLAG %s: %s %s'%(n,json.dumps(x['flags'],ensure_ascii=False)[:1500],x.get('errs') or x.get('why') or ''))
    for n,x in P:
        if (x.get('info') or {}).get('not reached'):L.append('  not reached in time, %s: %s'%(n,json.dumps(x['info']['not reached'],ensure_ascii=False)[:300]))
    for n,x in P:
        if (x.get('info') or {}).get('nothing to sort'):L.append('  nothing to sort, %s: %s (no sorting was tested there)'%(n,x['info']['nothing to sort']))
    if z.get('blind'):L.append('  THE ROUND DOES NOT COUNT, planted faults not seen or not run: '+', '.join(z['blind']))
    L+=['','earlier rounds:']+['  %s v%s %s, %s min %s'%(os.path.basename(q),state(q).get('version'),state(q).get('end'),state(q).get('minutes'),' '.join(state(q).get('flagged') or [])) for q in rounds()[-31:-1][::-1]]
    open(K+'/summary.txt','w',encoding='utf-8').write('\n'.join(L)+'\n');copy(K+'/summary.txt');copy(K+'/log.txt')
def flags(d,seen):   # a new flag travels at once, with its picture and text
    for f in glob.glob(d+'/*.json'):
        n=os.path.basename(f)[:-5]
        if n in('round','cfg','plan') or n in seen:continue
        try:x=load(f)
        except ValueError:continue
        seen.add(n)
        if not x['ok']:
            copy(f,'/'+os.path.basename(d));say('%s FLAG %s: %s'%(os.path.basename(d),n,json.dumps(x['flags'],ensure_ascii=False)[:600]))
            for g in glob.glob(d+'/_run/see/'+glob.escape(n)+'.*')+glob.glob(d+'/see/'+glob.escape(n)+'*.*'):copy(g,'/'+os.path.basename(d))
    summary(d)
def cfg(k):   # charts: another chart, hours, theme, layout, window, trades and random walk every round; repeatable by its number
    r=random.Random(S['seed']*1000+k);sym=r.choice(['NQ','ES','MNQ','MES','NQ','ES','RTY','YM','QQQ']);tf=r.choice(['1m','5m','15m','30m','1h']+(['10s','10s'] if sym in('NQ','ES','MNQ','MES') else []))
    day=r.choice(['2026-12-14','2026-12-15','2026-12-16','2026-12-17','2026-12-08','2026-12-09']);j=r.sample(['t1','t2','t3','t6'],2);tr=r.choice([t for t in ['t1','t2','t3','t5','t6'] if t not in j])
    return dict(n=k,sym=sym,tf=tf,bar='%s %02d:%02d'%(day,r.choice([10,11,12,13,14]),r.choice([0,15,30,45])),lay=r.choice(['1','2','3','4','5','6','7','8','9','2r','3T','3c','4L','5T','6v']),eth=(r.random()<.5 if sym!='QQQ' else True),keys=r.sample(['2','3','4','5','6','7','8','9','10','12','14','16','3r','4T','5q','6L','7b','8s','9s'],2)+['1'],trade='RT:'+tr,tm=r.sample(['t1','t2','t3','t4','t6','t7'],2),jtr=j,jsym=r.choice(['MNQ','MES']),pv=r.randrange(5),seed=S['seed']*1000+k,pick=k%2,theme=['paper','dark'][k%2],size=r.choice([[1500,900],[1500,900],[1280,760],[1920,1080]]))
def watch(cmd,d,seen,cwd,limit=0):
    t=time.time()
    with open(d+'/log.txt','a',encoding='utf-8') as lf:
        p=subprocess.Popen(cmd,env=env,cwd=cwd,stdin=subprocess.DEVNULL,stdout=lf,stderr=subprocess.STDOUT,creationflags=LOW);last=0
        while p.poll() is None:
            time.sleep(2)
            if time.time()-last>25:flags(d,seen);last=time.time()
            if (limit and time.time()-t>limit) or (limit and stop()):subprocess.run(['taskkill','/F','/T','/PID',str(p.pid)],capture_output=True);p.wait();return 'time limit'
    return p.returncode
def charts(d,k):
    T=C+'/_t'
    if not os.path.exists(T):shutil.copytree(C+'/tools/chart_sweep',T);os.makedirs(T+'/raw1s_none',exist_ok=True);import zipfile;zipfile.ZipFile(PACK+'/raw1s.zip').extractall(T)
    shutil.copy2(REPO+'/optimizer_history.db',K+'/registry.db');json.dump(cfg(k),open(d+'/cfg.json','w'));say('%s v%s starts: %s'%(os.path.basename(d),VER,json.dumps(cfg(k))));seen=set()
    watch(PY+[T+'/round.py','--cfg',d+'/cfg.json','--out',d,'--workers',str(S.get('workers',3)),'--shared',REPO,'--runner',PACK+'/run_limited.py','--stop',W+'/STOP,'+W+'/STOP_charts','--faults',d+'/faults.jsonl','--seed',str(S['seed']*1000+k)]+(['--skip',','.join(S['skip'])] if S.get('skip') else []),d,seen,W);flags(d,seen);prove(d,T)
def prove(d,T):
    # the same question for CHARTS (order of 29 December, evening): every known fault of plants.py goes into a test copy of the page, the check of its kind must name it. Once per state of the checks
    import hashlib;sys.path.insert(0,T);import plants
    hs=hashlib.sha256(b''.join(open(f,'rb').read() for f in sorted(glob.glob(T+'/*.js'))+[T+'/parts.py',T+'/plants.py',T+'/srv.py'])).hexdigest()[:12];F=K+'/proof_%s.json'%hs;R=load(F) if os.path.exists(F) else {};lame=[]
    for n in plants.PLANTS:
        if n in R:continue
        g=d+'/_proof/'+n.replace(' ','_')+'.proof';z={}
        for go in(1,2):
            if stop() or not room.wait(stop,say):break
            watch(PY+[T+'/plants.py','--wt',C,'--shared',REPO,'--out',d+'/_proof','--only',n],d,set(PLACE(d)),W,290);z=load(g) if os.path.exists(g) else {}
            if z.get('seen') is not None:break
        if z.get('seen') is None:lame.append(n);say('planted fault "%s": could not run %s'%(n,z.get('why') or z.get('step') or ''));continue
        R[n]=dict(seen=z['seen'],says=z['says']);json.dump(R,open(F,'w',encoding='utf-8'),ensure_ascii=False,indent=1);say('planted fault "%s": %s'%(n,'SEEN' if z['seen'] else 'NOT SEEN, the check is blind'));copy(F);copy(K+'/log.txt')
    if lame or any(not x['seen'] for x in R.values()):put(d,blind=[n for n,x in R.items() if not x['seen']]+lame)
PRG={'explore':'expl','tabs':'tabs'}.get(KIND);PORT=S['port']+(2 if KIND=='tabs' else 0)
def explore(d,k):
    Q=json.loads(subprocess.run(PY+[C+'/tools/chart_sweep/'+PRG+'.py','--list','1'],capture_output=True,text=True,env=env,creationflags=LOW).stdout);Q=[q for q in Q if q not in(S.get(KIND+'_skip') or [])];NM=KIND=='tabs' and time.time()-(os.path.getmtime(K+'/names_done') if os.path.exists(K+'/names_done') else 0)>20*3600;json.dump([[q,{}] for q in Q+['names']*NM],open(d+'/plan.json','w'));seen=set();say('%s v%s starts: %d parts'%(os.path.basename(d),VER,len(Q)))
    RD=W+'/records.db'
    if not os.path.exists(RD):
        import zipfile;zipfile.ZipFile(PACK+'/records.zip').extractall(W+'/unz');os.replace(W+'/unz/records.db',RD)
        os.path.exists(W+'/records_clean3') and os.remove(W+'/records_clean3')
    MK=W+'/records_clean3'   # one copy for EXPLORE and the other tabs, cleaned once
    if not os.path.exists(MK):
        a,b=accts.clean(RD);say('account numbers in the copy of the records replaced in %d records, left in %d'%(a,b))
        if b:raise RuntimeError('account numbers are still in the copy of the records')
        open(MK,'w').write('x')
    U='http://127.0.0.1:%d'%PORT;v=subprocess.Popen([sys.executable,C+'/tools/fs_mirror_server.py','--port',str(PORT)],env=dict(env,EDGELOG_FS_MIRROR_DB=RD,EDGELOG_CHART_READY='0'),cwd=C,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=LOW)
    try:
        for _ in range(90):
            try:urllib.request.urlopen(U+'/v1/whoami',timeout=5).read();break
            except OSError:time.sleep(1)
        else:raise RuntimeError('the server of the records did not start')
        for q in Q:
            for go in(1,2):
                if stop() or not room.wait(stop,say):return
                rc=watch(PY+[C+'/tools/chart_sweep/'+PRG+'.py','--part',q,'--seed',str(S['seed']*1000+k),'--repo',C,'--store',U,'--out',d+'/_'+q+'.tmp','--see',d+'/see'],d,seen,W,290)
                if rc in(0,1):break
                say('%s %s: no result (%s), try %d'%(os.path.basename(d),q,rc,go))
            if os.path.exists(d+'/_'+q+'.tmp') and rc!='time limit':os.replace(d+'/_'+q+'.tmp',d+'/'+q+'.json')
            flags(d,seen)
        proof(d,k,Q,U)
        if NM and not stop():names(d,seen)
    finally:v.kill()
def names(d,seen):
    # the names pass (board 386) in pieces of 25 places, once a day; its goal is reached, this only watches that it stays so
    c=0;F=[];n=0;whole=False;NP=W+'/names_pack';os.makedirs(NP,exist_ok=True)   # the program of the pack, with a longer wait: on a loaded PC a run opened later than after 2.5 s (29 December, #413)
    for f in('shared.json','known.txt'):shutil.copyfile(PACK+'/'+f,NP+'/'+f)
    q=open(PACK+'/names_part.py',encoding='utf-8').read();a='pg.wait_for_timeout(2500)\n            h=pg.evaluate(';assert q.count(a)==1,'names_part.py has changed'
    open(NP+'/names_part.py','w',encoding='utf-8').write(q.replace(a,'pg.wait_for_timeout(2500)\n            for _ in range(60):\n                if pg.evaluate("()=>/REPORT \\\\d+/.test((document.querySelector(\'#res-head\')||{}).innerText||\'\')"):break\n                pg.wait_for_timeout(250)\n            h=pg.evaluate('))
    while not stop():
        sf=d+'/_names_set.tmp';rf=d+'/_names_%d.tmp'%c;json.dump({'repo':C,'page':'file:'+C+'/index.html','store_copy':W+'/records.db','store_port':PORT+1,'chrome':CH,'passes':1,'chunk_size':25,'result':rf,'only':None},open(sf,'w'));watch(PY+[NP+'/names_part.py',sf,'1',str(c)],d,seen,W,290)
        x=load(rf) if os.path.exists(rf) else {};
        if x.get('state')!='DONE':break
        F+=x['faults'];n+=x['done'];c+=1
        if c*25>=x['places']:whole=n==x['places'];break
    if stop():return
    json.dump(dict(part='names',ok=whole and not F,flags=['%s, %d times: %s'%(f['kind'],f['n'],f['first']) for f in F],info=dict(places=n),why='' if whole else 'piece %d did not finish'%c),open(d+'/names.json','w',encoding='utf-8'),ensure_ascii=False);flags(d,seen)
    if whole:open(K+'/names_done','w').write('x')
CH=next((p for p in (os.path.join(os.environ.get(e,''),'Google/Chrome/Application/chrome.exe') for e in('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')) if os.path.exists(p)),'')
def proof(d,k,Q,U):
    # do the checks see anything? A known fault is put into the page (in this browser only); the part must then say something it did not say in this round without it. Once per state of the checks
    import hashlib
    hs=hashlib.sha256(b''.join(open(C+'/tools/chart_sweep/'+f,'rb').read() for f in[PRG+'.py',PRG+'.js']+['saves.py']*(KIND=='tabs'))).hexdigest()[:12];F=K+'/proof_%s.json'%hs;R=load(F) if os.path.exists(F) else {};lame=[]
    for plant,q in (dict(dead='ctl0',failed='ctl1',sort='sort0',under='sort0',strip='lay1920',wide='lay1920',figure='fig',dot='dots',slow='fps') if KIND=='explore' else dict(dead='ledger_click0',order='nt_heads',figure='ledger_look',lost='saves_all',forget='saves_all')).items():
        if q not in Q or plant in R:continue
        if stop() or not os.path.exists(d+'/'+q+'.json'):lame.append(plant);continue
        o=d+'/_plant_'+plant+'.tmp';rc=watch(PY+[C+'/tools/chart_sweep/'+PRG+'.py','--part',q,'--seed',str(S['seed']*1000+k),'--repo',C,'--store',U,'--out',o,'--plant',plant],d,set(PLACE(d)),W,290)
        if rc not in(0,1) or not os.path.exists(o):say('planted fault %s in %s: could not run (%s)'%(plant,q,rc));lame.append(plant);continue
        old=set(load(d+'/'+q+'.json')['flags']);new=[x for x in load(o)['flags'] if x not in old];R[plant]=dict(part=q,seen=bool(new),says=new[:3]);json.dump(R,open(F,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
        say('planted fault %s in %s: %s'%(plant,q,'SEEN' if new else 'NOT SEEN, the check is blind'));copy(F)
    if lame or any(not x['seen'] for x in R.values()):put(d,blind=[p for p,x in R.items() if not x['seen']]+lame)   # a proof that could not run proves nothing
PLACE=lambda d:[os.path.basename(f)[:-5] for f in glob.glob(d+'/*.json')]
def main():
    if stop():return 3
    if row()>=GOAL:say('the goal is reached: %d clean rounds in a row'%row());return 10
    import psutil
    free=shutil.disk_usage(W).free/2**30
    if free<S.get('disk_gb',2):say('only %.1f GB free on the disk'%free);return 4
    if not room.ok():say('no round begins: '+room.say());time.sleep(120);return 0
    if psutil.virtual_memory().available<3*2**30:say('waits for memory');time.sleep(120);return 0
    for q in rounds():
        if not state(q).get('end'):put(q,end='CUT OFF')   # stopped in the middle: counts neither way
    for q in rounds()[:-2]:shutil.rmtree(q+'/_run',ignore_errors=True);shutil.rmtree(q+'/see',ignore_errors=True)
    k=int(os.path.basename(rounds()[-1])[1:])+1 if rounds() else 1;d=K+'/r%03d'%k;os.makedirs(d);put(d,version=VER,commit=COMMIT,start=time.strftime('%m-%d %H:%M'));t=time.time()
    dict(charts=charts,explore=explore,tabs=explore)[KIND](d,k)
    P=[q[0] for q in load(d+'/plan.json')] if os.path.exists(d+'/plan.json') else [];X={n:load(d+'/'+n+'.json') for n in P if os.path.exists(d+'/'+n+'.json')};bad=[n for n,x in X.items() if not x['ok']];miss=[n for n in P if n not in X]
    end='CUT OFF' if stop() and miss else 'FLAGS' if any(X[n]['flags'] for n in bad) else 'NOT WHOLE' if bad or miss or not P else 'NOT WHOLE' if state(d).get('blind') else 'CLEAN'
    put(d,end=end,flagged=bad,missing=miss,minutes=int((time.time()-t)/60));summary(d);say('%s ends: %s, %d parts, flagged %s, no result %s, %d minutes. Clean in a row: %d of %d'%(os.path.basename(d),end,len(P),bad,miss,(time.time()-t)/60,row(),GOAL));copy(K+'/log.txt');shutil.rmtree(K+'/tmp',ignore_errors=True)
    if end=='NOT WHOLE' and time.time()-t<300:return 4
    return 10 if row()>=GOAL else 0
if __name__=='__main__':
    try:rc=main()
    except Exception as e:say('COULD NOT RUN: '+repr(e)[:600]);copy(K+'/log.txt');rc=4
    sys.exit(rc)
