"""No account number or account name in anything a sweep keeps (owner's rule for the local AI, 29 December 2026).
python -X utf8 accts.py records.db : replaces them by ACCT inside a COPY of the records, never in the live store. No number stands in this file: they are read from the copy."""
import json,re,sqlite3,sys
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
def clean(path):
    assert 'fs_mirror/mirror' not in path.replace('\\','/'),'this is the live store'
    db=sqlite3.connect(path);db.execute('pragma secure_delete=on');A=find(db)|{'DEMO00000'};W={a for a in A}|{re.sub(r'\D','',a) for a in A if len(re.sub(r'\D','',a))>=6};R=re.compile('|'.join(re.escape(a) for a in sorted(W,key=len,reverse=True)));n=0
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
