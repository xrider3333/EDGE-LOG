"""No account number or account name in anything a sweep keeps (owner's rule for the local AI, 29 December 2026).
python -X utf8 accts.py records.db : replaces them by ACCT inside a COPY of the records, never in the live store,
and every trade of the real account by a made-up one, balances by made-up figures (unreal()): what is not in the copy can stand on no page, in no text and in no picture. No number stands in this file: they are read from the copy."""
import json,random,re,sqlite3,sys
KEEP=re.compile(r'^(demo|sim\d*|paper|live|)$',re.I)   # words, not somebody's account
ANY=re.compile(r'\bDEMO\d{4,}\b|\bWebull-(?=\w*\d)\w{3,}\b')
def find(db):
    A=set()
    def w(o):
        if isinstance(o,dict):
            for k,v in o.items():
                if k.lower() in('account','account_id','acct') and isinstance(v,(str,int)) and not isinstance(v,bool) and not KEEP.match(str(v).strip()) and 4<=len(str(v))<=40 and re.search(r'\d',str(v)):A.add(str(v))
                w(v)
        elif isinstance(o,list):[w(v) for v in o]
    for d, in db.execute("select data from docs where data like '%acc%'"):w(json.loads(d))
    return A
FIG=re.compile(r'^(cash|net_?liq(uidation)?|buying_?power|balance|equity|realized|unrealized|change_today|broker_net)(_usd)?$',re.I)
IDS=('buyFillId','sellFillId','positionId','pairId','orderId','ntExecId','wbOrderId','buyOrderId','sellOrderId','execId','exitExecId')
OWN=re.compile(r'\b((?:your|the owner.?s) (?:own |real |manual )*trades: )(?=[^.]*\d)(?:[^.]|\.(?=\d))*',re.I)   # a result of the real trades told in words, up to the end of the sentence
def unreal(db):
    z=random.Random(20261229);G={};N={}
    def like(v):return ''.join(z.choice('123456789') if c.isdigit() else z.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') if c.isupper() else z.choice('abcdefghjkmnpqrstuvwxyz') if c.islower() else c for c in v)
    def new(i,t):   # a trade nobody made: other market, day, prices, size and result; the same fields
        t=dict(t);st=str(t.get('assetType'))=='stock';e=round(z.uniform(20,400),2) if st else round(z.uniform(5000,24000)*4)/4;x=round(e*(1+z.uniform(-.01,.01)),2) if st else round(e+z.uniform(-60,60)*1,0);n=z.randint(1,300) if st else z.randint(1,3);fee=round(z.uniform(.5,6),2);g=round((x-e)*n*(1 if st else 5),2);h=z.randint(9,14);m=z.randint(0,59);d=z.randint(0,34)
        import datetime as D;day=D.date(2026,12,18)-D.timedelta(days=d);day-=D.timedelta(days=max(0,day.weekday()-4))
        w=dict(entry=e,exit=x,size=n,fees=fee,grossPnl=g,pnl=round(g-fee,2),date=str(day),exitDate=str(day),entryTime='%02d:%02d'%(h,m),exitTime='%02d:%02d'%(h+1,m),durationMins=60,durationSecs=3600,symbol=z.choice(['AAPL','MSFT','AMD','KO']) if st else z.choice(['MES','MNQ']),notes='',chartUrl='',setup='\u2014',signal='',exit_signal='')
        for k in t:
            if k in w and t[k] is not None:t[k]=w[k]
            elif isinstance(t[k],float):t[k]=round(z.uniform(1,9),2)   # any other figure of the trade
            elif k in('createdAt','updatedAt') and isinstance(t[k],dict):t[k]=dict(t[k],v=str(day)+'T23:00:00+00:00') if 'v' in t[k] else t[k]
            elif isinstance(t[k],str) and re.match(r'20\d\d-\d\d-\d\d',t[k]):t[k]=str(day)+t[k][10:]
            elif isinstance(t[k],(list,dict)):t[k]=type(t[k])()
        return t
    L=[(p,i,json.loads(d)) for p,i,d in db.execute("select path,id,data from docs where coll='trades'")]
    for p,i,t in L:
        for v in [i]+[str(t[k]) for k in IDS if t.get(k)]:
            v=re.sub(r'^(wb|nt)_','',v)
            if len(v)>=8 and v not in N:N[v]=like(v)
    R=re.compile('|'.join(re.escape(v) for v in sorted(N,key=len,reverse=True))) if N else None;nid=lambda s:R.sub(lambda m:N[m[0]],s) if R else s
    for p,i,t in L:G[i]=new(i,t)
    T={'n':0}
    def w(o):   # the same trade again in an index: by its id
        if isinstance(o,dict):
            q=o.get('_id') or o.get('id')
            if isinstance(q,str) and q in G and 'entry' in o:return dict({k:G[q].get(k,o[k]) for k in o},**({'_id':q} if '_id' in o else {'id':q}))
            if isinstance(q,str) and 'entry' in o and 'pnl' in o and 'broker' in o:T['n']+=1;return new(q,o)   # in the index only
            return {k:(z.choice([-1,1])*round(z.uniform(10,900),2) if FIG.match(k) and isinstance(v,(int,float)) and not isinstance(v,bool) else w(v)) for k,v in o.items()}
        return [w(v) for v in o] if isinstance(o,list) else o
    db.execute("delete from docs where coll='trade_bars' and id not like 'missed%'")   # charts of real trades, with their prices and times
    for p,i,d in db.execute("select path,id,data from docs where coll='meta'").fetchall():
        o=json.loads(d);q=w(o)
        if p.endswith('meta/webull_sync'):q['recon']=dict(q.get('recon') or {},mismatches=[],positions={})
        y=json.dumps(q,ensure_ascii=False)
        if y!=json.dumps(o,ensure_ascii=False):db.execute('update docs set data=? where path=?',(y,p))
    said=lambda o:OWN.sub(r'\1left out',o) if isinstance(o,str) else {k:said(v) for k,v in o.items()} if isinstance(o,dict) else [said(v) for v in o] if isinstance(o,list) else o
    for p,d in db.execute("select path,data from docs where coll in('board','meta','paper_reports','control')").fetchall():
        if OWN.search(d):db.execute('update docs set data=? where path=?',(json.dumps(said(json.loads(d)),ensure_ascii=False),p))
    for p,i,t in L:db.execute('update docs set data=? where path=?',(json.dumps(G[i],ensure_ascii=False),p))
    if R:
        for p,i,d in db.execute("select path,id,data from docs where coll in('trades','meta','missed_trades')").fetchall():
            a=(nid(p),nid(i),nid(d))
            if a!=(p,i,d):db.execute('update docs set path=?,id=?,data=? where path=?',a+(p,))
    db.commit();return len(L)
def clean(path):
    assert 'fs_mirror/mirror' not in path.replace('\\','/'),'this is the live store'
    db=sqlite3.connect(path);db.execute('pragma secure_delete=on');unreal(db);A=find(db)|{'DEMO00000'};W={a for a in A}|{re.sub(r'\D','',a) for a in A if len(re.sub(r'\D','',a))>=6};R=re.compile('|'.join(re.escape(a) for a in sorted(W,key=len,reverse=True)));n=0
    def w(o):
        if isinstance(o,dict):return {(R.sub('ACCT',k)):('ACCT' if isinstance(v,int) and not isinstance(v,bool) and str(v) in W else w(v)) for k,v in o.items()}
        if isinstance(o,list):return [w(v) for v in o]
        return ANY.sub('ACCT',R.sub('ACCT',o)) if isinstance(o,str) else o
    L=[(p,d) for p,d in db.execute('select path,data from docs') if R.search(d) or ANY.search(d)]
    for p,d in L:
        x=json.dumps(w(json.loads(d)),ensure_ascii=False)
        if x!=d:db.execute('update docs set data=? where path=?',(x,p));n+=1
    db.commit()
    left=[p for p,d in db.execute('select path,data from docs') if any(a in json.dumps(json.loads(d)) for a in W if len(a)>5 and not a.isdigit()) or ANY.search(d)]if n else []
    db.execute('vacuum');db.close();return n,len(left)
def mask(s):return ANY.sub('ACCT',s)
if __name__=='__main__':print('records changed %d, still holding one %d'%clean(sys.argv[1]))
