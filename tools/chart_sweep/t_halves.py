# the splitting on its own: no browser. Every setting of every study is covered once, nothing empty, an end after at most 5 splits
import re,json
s=open('_t/round.py',encoding='utf-8').read();a=s.index('def halves');b=s.index('def work()');exec(s[a:b])
import sys;sys.path.insert(0,'_t')
import parts as PT
P=PT.parts(seed=1001,skip=['real1']);print(len(P),'parts, ones =',dict(P)['ones'])
LIST={'ind':['st%d'%i for i in range(39)],'draw':['d%d'%i for i in range(70)],'mx':['d%d'%i for i in range(70)],'rps':['r%d'%i for i in range(40)],'last':[['a','b',i] for i in range(12)]}
for n,o in P:
    ends=[];Q=[(n,o)];runs=0
    while Q:
        m,q=Q.pop();runs+=1;k=q['only'][0];z=q.get(k+'S');L=q.get(k) or ([x for i,x in enumerate(LIST[k]) if i%z[1]==z[0]] if k in LIST and z else None)
        H=halves(m,q,{'pick':{'k':k,'L':L} if L else None})
        if H:Q+=[tuple(h) for h in H]
        else:ends.append((m,q,L))
    assert runs<=63 and all(L is None or L for _,_,L in ends),n
    if len(P[0]) and n in('ind0','hvol1','draw0','ones','keep'):print(n,'worst case',runs,'runs, ends',[(m,q.get('ind') or q.get('draw') or q['only'],q.get('indCS')) for m,q,_ in ends][:4])
def settings(n=60):
    for start in ([0,1],[1,3]):
        E=[start];o={'only':['ind'],'ind':['piv'],'indCS':start}
        Q=[('x',o)];end=[]
        while Q:
            m,q=Q.pop();H=halves(m,q,{'pick':{'k':'ind','L':['piv']}});Q+=[tuple(h) for h in H] if H else [];end+=[] if H else [q['indCS']]
        got=sorted(i for x,m in end for i in range(1,n+1) if i%m==x);assert got==[i for i in range(1,n+1) if i%start[1]==start[0]],(start,end)
settings();print('every setting covered once')
