"""What a reader would see at the end of a part: the visible text, the table rows, a picture. For the local AI of the desktop (order of 29 December 2026).
The files stay on the PC that ran the part, in <round>/see. Account numbers and names become ACCT (accts.py); a part that shows accounts (PRIVATE) keeps no picture
and no balance, equity or buying power (money()); the real account (LEDGER) keeps nothing at all. Profit and loss of single paper trades stays.
The text file is written last and in one step: when it is there, the picture is whole."""
import base64,json,os,re,time
import accts
PRIVATE=re.compile(r'^(ledger|nt|webull)_|^names')
JS="""(()=>{const vis=e=>{if(!e.getClientRects().length)return false;const r=e.getBoundingClientRect();return r.width>1&&r.height>1;},one=e=>String(e.innerText||e.textContent||'').replace(/\\s+/g,' ').trim();
const E=document.querySelector('[data-rexp]'),B=E||document.body;/* EXPLORE: its own part only */let own=0;try{const ok=s=>/^RT:(t\\d{1,2}|nt_[a-z]|x20\\d\\d-.*)$/.test(s)||!/^RT:/.test(s);[...document.querySelectorAll('[data-mctrgo]')].forEach(e=>{if(!ok(e.getAttribute('data-mctrgo')))own++;});(window._mcTrRows?window._mcTrRows():[]).forEach(r=>{if(!ok(String(r.no)))own++;});}catch(e){}
const T=[...B.querySelectorAll('table')].filter(vis).slice(0,12).map(t=>{const R=[...t.rows].filter(vis);return {heads:t.tHead&&t.tHead.rows[0]?[...t.tHead.rows[0].cells].filter(vis).map(c=>c.getAttribute('data-recol')||one(c)):[],rows_in_all:R.length,rows:R.slice(0,150).map(r=>[...r.cells].filter(vis).map(c=>one(c).slice(0,160)))};});
return JSON.stringify({own,text:String(B.innerText||'').replace(/[ \\t]+/g,' ').replace(/\\n{3,}/g,'\\n\\n').slice(0,120000),tables:T,window:[innerWidth,innerHeight]});})()"""
REAL=re.compile(r'\bALL ACCOUNTS\b',re.I)   # stands on the page of the real account only
WORTH=re.compile(r'equity|balance|buying power|account value|net liq|\bcash\b|margin|deposit|withdraw',re.I);NUM=re.compile(r'\d[\d,.]*')
def money(d):
    L=d['text'].split('\n');near=0;acc=0
    for i,l in enumerate(L):
        t=l.strip()
        if t.lower()=='account':acc=60   # the ACCOUNT box, open or closed, up to the next box
        elif t.lower().startswith('feed & signals'):acc=0
        if WORTH.search(t):near=3
        if near or acc or re.fullmatch(r'\$[\d,.]+[kM]?',t):L[i]=NUM.sub('#',l)
        near=max(0,near-1);acc=max(0,acc-1)
    d['text']='\n'.join(L)
    for t in d['tables']:
        W=[bool(WORTH.search(h)) for h in t['heads']]
        t['rows']=[[NUM.sub('#',c) if WORTH.search(' '.join(r)) or (j<len(W) and W[j]) else c for j,c in enumerate(r)] for r in t['rows']]
    return d
def save(folder,name,part,version,text,jpg):
    d=json.loads(accts.mask(text));hide=bool(PRIVATE.match(part))
    if part.startswith('ledger') or (hide and REAL.search(d['text'])) or d.pop('own',0):return   # own: a chart that lists trades other than the sweep's made-up ones (t1 to t99, nt_a to nt_z)
    if hide:money(d)
    os.makedirs(folder,exist_ok=True);d.update(part=part,version=version,at=time.strftime('%Y-%m-%d %H:%M:%S'),picture=None if hide else name+'.jpg')
    if not hide:
        with open(os.path.join(folder,name+'.jpg'),'wb') as h:h.write(jpg)
    f=os.path.join(folder,name+'.json')
    with open(f+'.part','w',encoding='utf-8') as h:json.dump(d,h,ensure_ascii=False)
    os.replace(f+'.part',f)
def tab(t,folder,name,version):   # a part of the chart rounds (parts.py)
    save(folder,name,name,version,t.js(JS),base64.b64decode(t.cmd('Page.captureScreenshot',format='jpeg',quality=60)['data']))
