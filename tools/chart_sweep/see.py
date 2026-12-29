"""What a reader would see at the end of a part: the visible text, the table rows, a picture. For the local AI of the desktop (order of 29 December 2026).
The files stay on the PC that ran the part, in <round>/see."""
import base64,json,os,time
JS="""(()=>{const vis=e=>{if(!e.getClientRects().length)return false;const r=e.getBoundingClientRect();return r.width>1&&r.height>1;},one=e=>String(e.innerText||e.textContent||'').replace(/\\s+/g,' ').trim();
const T=[...document.querySelectorAll('table')].filter(vis).slice(0,12).map(t=>{const R=[...t.rows].filter(vis);return {heads:t.tHead&&t.tHead.rows[0]?[...t.tHead.rows[0].cells].filter(vis).map(c=>c.getAttribute('data-recol')||one(c)):[],rows_in_all:R.length,rows:R.slice(0,150).map(r=>[...r.cells].filter(vis).map(c=>one(c).slice(0,160)))};});
return JSON.stringify({text:String(document.body.innerText||'').replace(/[ \\t]+/g,' ').replace(/\\n{3,}/g,'\\n\\n').slice(0,120000),tables:T,window:[innerWidth,innerHeight]});})()"""
def save(folder,name,part,version,text,jpg):
    os.makedirs(folder,exist_ok=True);d=json.loads(text);d.update(part=part,version=version,at=time.strftime('%Y-%m-%d %H:%M:%S'),picture=name+'.jpg')
    with open(os.path.join(folder,name+'.jpg'),'wb') as h:h.write(jpg)
    with open(os.path.join(folder,name+'.json'),'w',encoding='utf-8') as h:json.dump(d,h,ensure_ascii=False)
def tab(t,folder,name,version):   # a part of the chart rounds (parts.py)
    save(folder,name,name,version,t.js(JS),base64.b64decode(t.cmd('Page.captureScreenshot',format='jpeg',quality=60)['data']))
