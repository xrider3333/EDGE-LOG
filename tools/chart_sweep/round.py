"""One round of the chart sweep in parts, --workers beside each other. Every part goes through one_chrome.py (WORK_RULES rule 11: 240 s, closes
what is left) and starts and ends its own page server. A part that runs out of time runs again as two halves. Safe to start again: finished parts stay.
  python -X utf8 round.py --cfg pass1.json --out r1 [--workers 3]"""
import sys,os,json,time,subprocess,argparse,threading,psutil
HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE);import parts as PT,room
a=argparse.ArgumentParser();a.add_argument('--cfg');a.add_argument('--out');a.add_argument('--workers',type=int,default=3);a.add_argument('--shared',default='C:/Users/xride/OneDrive/Desktop/EDGE-LOG');a.add_argument('--runner',default='C:/EdgeLog/manager/night/one_chrome.py');a.add_argument('--until',type=float,default=0);a.add_argument('--stop',default='');a.add_argument('--faults',default='');a.add_argument('--seed',type=int,default=0);a.add_argument('--only',default='');a.add_argument('--skip',default='');a=a.parse_args()
WT=os.path.dirname(HERE);out=os.path.join(HERE,a.out);tmp=os.path.join(out,'_run');os.makedirs(tmp,exist_ok=True);pf=os.path.join(out,'plan.json')
FINE=12 if json.load(open(os.path.join(HERE,a.cfg))).get('tf')=='10s' else 4   # 10 second bars: the studies in 12 pieces from the start (29 December: 9 of 13 pieces ran into the time limit and began again, 31 minutes)
Q=json.load(open(pf)) if os.path.exists(pf) else [[n,o] for n,o in PT.parts(seed=a.seed,skip=a.skip.split(','),inds=FINE) if not a.only or n in a.only.split(',')]
json.dump(Q,open(pf,'w'));LK=threading.Lock();busy=set();tries={};gone=set()
def load(f):return json.load(open(f,encoding='utf-8')) if os.path.exists(f) else None
def say(s):
    s=time.strftime('%H:%M:%S ')+s;print(s,flush=True);open(os.path.join(out,'round.txt'),'a',encoding='utf-8').write(s+'\n')
def stop():return any(os.path.exists(f) for f in (a.stop or os.path.join(HERE,'STOP')).split(',')) or bool(a.until and time.time()>a.until)   # several files with a comma between, looked at all the time
def fault(n,x):
    if a.faults:
        with open(a.faults,'a',encoding='utf-8') as h:h.write(json.dumps({'round':os.path.basename(out),'part':n,'at':time.strftime('%m-%d %H:%M'),'what':x})+'\n')
def halves(n,o,d):
    # a part that ran out of time runs again as two: its steps, then the studies / tools it holds BY NAME, then every 2nd (4th, 8th) setting of one
    # study. Never into an empty half and never more than 5 times (27 December: one slow study was split 50 times, 3 hours)
    if n.count('~')>=5:return None
    t=lambda i,**k:[n+'~'+'ab'[i],dict({x:y for x,y in o.items() if x[-1:]!='S' or x=='indCS'},**k)]
    if len(o['only'])>1:h=(len(o['only'])+1)//2;return [[n+'~a',dict(o,only=o['only'][:h])],[n+'~b',dict(o,only=o['only'][h:])]]
    p=d.get('pick') or {};L=p.get('L') or []
    if p.get('k')!=o['only'][0]:return None
    if len(L)>1:h=(len(L)+1)//2;return [t(0,**{p['k']:L[:h]}),t(1,**{p['k']:L[h:]})]
    if p['k']=='ind' and L:
        x,m=o.get('indCS') or [0,1]
        if m<=12:return [t(0,ind=L,indCS=[x,2*m]),t(1,ind=L,indCS=[x+m,2*m])]
    return None
def work(i=0):
    while not stop():
        # a part mostly waits for the page to settle, so several run beside each other; the 2nd and 3rd only begin a part while the PC has room
        while i and not stop() and (psutil.cpu_percent(3)>65 or psutil.virtual_memory().available<(3+i)*2**30 or not room.ok()):
            with LK:
                if not any(n not in busy and n not in gone and not os.path.exists(os.path.join(out,n+'.json')) for n,_ in Q) and not busy:return
            time.sleep(7)
        while psutil.virtual_memory().available<3*2**30 and not stop():time.sleep(5)
        if stop():break
        with LK:
            t=next(((n,o) for n,o in Q if n not in busy and n not in gone and not os.path.exists(os.path.join(out,n+'.json'))),None)
            if t:busy.add(t[0])
        if not t:
            if not busy:return
            time.sleep(4);continue
        n,o=t;g=os.path.join(tmp,n+'.json')
        if os.path.exists(g):os.remove(g)
        with open(os.path.join(tmp,n+'.txt'),'w') as lf:
            rc=subprocess.run([sys.executable,'-X','utf8',a.runner,'--',sys.executable,'-X','utf8','-u',os.path.join(HERE,'parts.py'),'--wt',WT,'--shared',a.shared,'--cfg',os.path.join(HERE,a.cfg),'--out',tmp,'--only','-','--extra',json.dumps([[n,o]])],stdout=lf,stderr=subprocess.STDOUT).returncode
        d=load(g)
        with LK:
            busy.discard(n)
            if d and d['step']=='done':
                json.dump(d,open(os.path.join(out,n+'.json'),'w',encoding='utf-8'),indent=1);say('%-8s %s %d s %s %s'%(n,'CLEAN' if d['ok'] else 'FLAG',d['t'],json.dumps(d['flags'])[:500] if d['flags'] else '',d['errs'][:3] or ''))
                if not d['ok']:fault(n,{'flags':d['flags'],'errors':d['errs'][:5],'walk':((d.get('sum') or {}).get('wander') or {}).get('log')})
                continue
            tries[n]=tries.get(n,0)+1;H=halves(n,o,d) if d and not d['errs'] and d['step'] not in('start','boot','lay0','go') else None
            say('%-8s not finished (rc %s, %s at %s %s, start %s)'%(n,rc,'%d s'%d['t'] if d else 'no result',d['step'] if d else '?',(d or {}).get('errs') or '',(d or {}).get('boot')))
            if H:
                k=next(k for k,q in enumerate(Q) if q[0]==n);Q[k:k+1]=H;say(n+' runs again as two: '+json.dumps([h[1] for h in H])[:400]);json.dump(Q,open(pf,'w'))
            elif tries[n]>=3:gone.add(n);say(n+' GIVEN UP after 3 tries');fault(n,{'not finished':'3 tries','last':(d or {}).get('step'),'holds':(d or {}).get('pick')})
W=[threading.Thread(target=work,args=(i,)) for i in range(a.workers)]
for w in W:w.start();time.sleep(5)
for w in W:w.join()
R={n:load(os.path.join(out,n+'.json')) for n,_ in Q}
say(('STOPPED' if stop() else 'ROUND END')+': %d parts, clean %d, flagged %s, no result %s, versions %s'%(len(Q),sum(1 for d in R.values() if d and d['ok']),[n for n,d in R.items() if d and not d['ok']],[n for n,d in R.items() if not d],sorted({d['version'] for d in R.values() if d})))
