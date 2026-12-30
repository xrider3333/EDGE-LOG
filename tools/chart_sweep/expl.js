// EXPLORE rounds (order of 29 December 2026): what each check reads from the page. Loaded into the page by expl.py; writes only the page's own view settings
// (the browser's storage of a throw-away profile). X.x() returns {bad:[...],n:checks,...}
window.X=(()=>{const X={},Q=(s,r)=>[...(r||document).querySelectorAll(s)],q=(s,r)=>(r||document).querySelector(s),wait=t=>new Promise(r=>setTimeout(r,t));X.wait=wait;
const P=()=>window._reP||[APREF,savePref];X.pref=k=>P()[0][k];
const txt=e=>String(e?e.textContent:'').replace(/\s+/g,' ').trim(),vis=e=>!!(e&&e.getClientRects().length&&e.offsetWidth);
// standing still: the same rows, dots, lines and widths three looks in a row
const sig=()=>{const b=q('[data-rexp] [data-rescroll]'),h=Q('[data-rexp] th[data-recol]').map(t=>t.offsetWidth);return [Q('[data-rexp] tr[data-rerow]').length,Q('[data-rexp] [data-rechartbox] [data-repoint]').length,Q('path[data-recurve]').length,b?b.scrollWidth:0,h.join()].join('|');};
X.still=async(cap)=>{const t0=Date.now();let a='',n=0;while(Date.now()-t0<(cap||20000)){await wait(160);const s=sig()+(document.documentElement.classList.contains('rx-fit0')?'f'+n:'')+(q('[data-relater]')?'l'+n:'');if(s===a){if(++n>=3)return true;}else n=0;a=s;}return false;};
X.set=async o=>{for(const k in o)P()[1](k,o[k]);renderApp();return X.still();};
const num=t=>{t=String(t).replace(/[,\s$%~]/g,'').replace(/[\u2212\u2013]/g,'-').replace(/^\+/,'');const m=/^\(?(-?)\$?(\d*\.?\d+)([kKmMbB]?)/.exec(t);if(!m)return null;return (m[1]||t[0]==='('?-1:1)*(+m[2])*({k:1e3,m:1e6,b:1e9}[(m[3]||'').toLowerCase()]||1);};X.num=num;
// all rows, also those that are only built while scrolling
// the table holds only the rows on screen (78 of 6,000); the whole list, in the order shown, stands in _reVTbl
X.keys=t=>{const b=t.closest('[data-rescroll]'),T=b&&(window._reVTbl||{})[b.getAttribute('data-rescroll')||''],d=X.rows(t).map(r=>r.getAttribute('data-rerow'));if(!T||!T.keys||T.keys.length<d.length)return d;if(d.some(k=>!T.keys.includes(k)))return d;return T.keys.slice();};
X.all=async()=>{await wait(60);};
X.snap=()=>{X._snap=JSON.stringify(P()[0]);return 1;};
X.back=async()=>{const s=JSON.parse(X._snap),p=P()[0],f=P()[1];Object.keys(p).forEach(k=>{if(!(k in s))f(k,undefined);});for(const k in s)if(JSON.stringify(p[k])!==JSON.stringify(s[k]))f(k,s[k]);renderApp();return X.still();};
X.tables=()=>Q('[data-rexp] table[data-retbl]').filter(t=>t.tHead&&t.tHead.rows[0]);
X.heads=t=>[].map.call(t.tHead.rows[0].cells,c=>c.getAttribute('data-recol')||'');
X.rows=t=>[].concat(...[].map.call(t.tBodies,b=>[].filter.call(b.rows,r=>r.hasAttribute('data-rerow'))));
// raw figures of the page itself (expl.py opens this one door in the copy it serves)
X.raw=()=>{const C=window._reFunCtx,m=new Map();if(C&&C.rows)C.rows().forEach(({st,r})=>{const k=st.key+':'+r.n;if(!m.has(k))m.set(k,{st,r});});return m;};
X.val=(k,e)=>{const D=window._reFunCtx.def[k];if(!D)return null;let v;try{v=D.get(e.st,e.r);}catch(x){return null;}return v;};
X.count=async()=>{await X.all();const T=X.tables(),K=[].concat(...T.map(X.keys)),D=Q('[data-rexp] [data-rechartbox] [data-repoint]').map(e=>e.getAttribute('data-repoint')),L=Q('path[data-recurve]').map(e=>e.getAttribute('data-recurve'));
 return {rows:K.length,rowKeys:K,dots:[...new Set(D)],lines:[...new Set(L)],dotEls:D.length};};
// table, dots and lines tell one story: a dot or a line has its row, a row without a dot has its reason, nothing stands twice, no failed dot while failed is off
X.story=async()=>{const bad=[],c=await X.count(),S=new Set(c.rowKeys),W=window._reOffWhy||{},M=X.raw(),scatter=!!q('[data-rexp] svg[data-rezoomsvg]');
 const few=(a,f)=>a.length?bad.push(f+': '+a.length+', first '+a.slice(0,3).join(' ; ')):0;
 few(c.rowKeys.filter((k,i)=>c.rowKeys.indexOf(k)!==i).filter((k,i,a)=>a.indexOf(k)===i),'row stands twice');
 const closed=X.pref('resView')==='study';/* a closed study shows its name only */if(!closed){few(c.dots.filter(k=>!S.has(k)),'dot without a table row');few(c.lines.filter(k=>!S.has(k)),'line without a table row');}
 if(scatter&&!window._reVw){const D=new Set(c.dots);few(c.rowKeys.filter(k=>!D.has(k)&&!W[k]),'row neither on the chart nor with a reason');few(c.dots.filter(k=>W[k]),'dot that the page says is not drawn');}
 if(String(X.pref('resFail'))!=='1'){const h=window._reFunCtx.failHid,f=k=>{const e=M.get(k);return e&&e.r&&e.r.tone==='fail'&&(!h||X._plant||h(e.r));};/* the page's own list of failed tests that stay: on a ledger, in a book, starred */few(c.dots.filter(f),'failed row drawn as a dot while SHOW FAILED is off');few(c.lines.filter(f),'failed row drawn as a line while SHOW FAILED is off');few(c.rowKeys.filter(f),'failed row in the table while SHOW FAILED is off');}
 const mt=+X.pref('resMinTrd')||0;if(mt)few(c.dots.filter(k=>{const e=M.get(k),v=e?X.val('trd',e):null;return v!=null&&v<mt;}),'dot under MIN TRADES '+mt);
 return {bad,rows:c.rows,dots:c.dots.length,lines:c.lines.length,failed:c.rowKeys.filter(k=>{const e=M.get(k);return e&&e.r.tone==='fail';}).length,known:c.rowKeys.filter(k=>M.has(k)).length};};

// ---- 1 controls
X.groups=()=>Q('[data-rexp] [data-regrp]').map(g=>{const b=q('[data-regrpbtns]',g);if(!b)return null;const o=[...b.querySelectorAll('span')].filter(s=>/cursor:\s*pointer/.test(s.getAttribute('style')||'')&&[...s.attributes].some(a=>a.name.startsWith('data-')));return {cap:g.getAttribute('data-regrp'),n:o.length,opts:o};}).filter(g=>g&&g.n>1);
const idOf=o=>[...o.attributes].filter(a=>a.name.startsWith('data-')&&a.name!=='data-stgon').map(a=>a.name+'='+a.value).join('&'),isOn=el=>/(^|;)\s*color:\s*var\(--text\)/.test(el.getAttribute('style')||'');
X.list=()=>X.groups().map(g=>({cap:g.cap,opts:g.opts.map(o=>({id:idOf(o),t:txt(o).slice(0,40),on:isOn(o)}))}));
const find=(cap,id)=>{const g=X.groups().find(g=>g.cap===cap);return g&&g.opts.find(o=>idOf(o)===id);};
X.hit=async(cap,id)=>{const o=find(cap,id);if(!o)return null;o.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));const s=await X.still(30000);return {still:s,on:(o=>o?isOn(o):null)(find(cap,id))};};
// what the visible button says must be what the hidden options hold
X.faces=()=>{const bad=[];Q('[data-rexp] [data-regrp]').forEach(g=>{const b=q('[data-regrpbtns]',g),cap=g.getAttribute('data-regrp'),sw=q('.rx-sw',g),seg=q('.rx-seg',g);if(!b)return;const o=[...b.querySelectorAll('span')].filter(s=>/cursor:\s*pointer/.test(s.getAttribute('style')||''));
 if(sw){const on=o.find(x=>/^on$/i.test(txt(x)));if(on&&isOn(on)!==sw.classList.contains('on'))bad.push(cap+': the switch shows '+(sw.classList.contains('on')?'on':'off')+', the setting is the other');}
 if(seg){const a=[...seg.children].filter(x=>x.className==='on').length,z=o.filter(isOn).length;if(a!==z)bad.push(cap+': '+a+' lit on screen, '+z+' set');}});return {bad};};
X.prefs=()=>localStorage.getItem('augurPrefs')||'{}';

// ---- 2 columns
const SK=()=>{const o={};X.tables().forEach(t=>[].forEach.call(t.tHead.rows[0].cells,c=>{const k=c.getAttribute('data-resort');if(k)o[c.getAttribute('data-recol')]=k;}));return o;};X.sortKeys=SK;
const step=t=>{t=String(t).replace(/[,\s$%~+]/g,'');const m=/\.(\d+)/.exec(t),u=/k/i.test(t)?1e3:/m/i.test(t)?1e6:1;return u*Math.pow(10,-(m?m[1].length:0));};
// one straight list: the shown figures (within what rounding hides) and the raw figures, rows without one last, whatever stands between the rows
// the figure of a cell without the small print beside it ($498 and the day under it, a footnote sign)
const lead=c=>{const w=document.createTreeWalker(c,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.nodeValue.trim();if(t&&!/^[\u25a0-\u25ff\u25cb\u25cf~\u2248*\u00b7]+$/.test(t))return t;}return '';};X.lead=lead;
X.order=(name,key)=>{const bad=[],M=X.raw(),many={size:0};let n=0;X.tables().forEach((t,ti)=>{const i=X.heads(t).indexOf(name);if(i<0)return;const R=X.rows(t);if(R.length<2)return;n++;
 const L=R.map(r=>{const c=r.cells[i],s=lead(c),e=M.get(r.getAttribute('data-rerow'));let v=e?X.val(key,e):null;if(v!=null&&typeof v!=='string'&&!isFinite(+v))v=null;return {k:r.getAttribute('data-rerow'),s,e:!!e,v:(v===''||v==null)?null:v,blank:!s||/^[\u2014\u2013-]$/.test(s)};});
 const word=key==='fam'||key==='date',g=L.filter(x=>!x.blank).map(x=>key==='fam'?String(x.v||'').toUpperCase().slice(0,10):word?x.s:num(x.s));const lastFig=L.map(x=>!x.blank).lastIndexOf(true),firstBlank=L.findIndex(x=>x.blank);
 if(firstBlank>=0&&firstBlank<lastFig)bad.push(name+' table '+ti+': a row without a figure stands at '+(firstBlank+1)+', figures go on to '+(lastFig+1));
 const run=(A,tol)=>{let up=0,dn=0,fu=-1,fd=-1;for(let j=1;j<A.length;j++){const a=A[j-1],b=A[j];if(a==null||b==null)continue;const d=typeof a==='string'?a.localeCompare(b,undefined,{numeric:true,sensitivity:'base'}):a-b,e=tol?tol(j):0;if(d>e){dn++;if(fd<0)fd=j;}else if(d<-e){up++;if(fu<0)fu=j;}}return {up,dn,fu,fd};};
 const F=L.filter(x=>!x.blank),o=run(g,word?null:j=>1.01*Math.max(step(F[j].s),step(F[j-1].s)));
 if(!/^(run|date)$/.test(key)&&o.up&&o.dn){const j=o.up<o.dn?o.fu:o.fd;bad.push(name+' table '+ti+': not one straight list, '+Math.min(o.up,o.dn)+' step(s) the wrong way, first at row '+(j+1)+': '+F[j-1].s+' then '+F[j].s);}
 const W=X.keys(t).map(k=>{const e=M.get(k);let v=e?X.val(key,e):null;if(v===''||v==null||(typeof v!=='string'&&!isFinite(+v)))v=null;return {k,e:!!e,v};}).filter(x=>x.e);n+=W.length;if(!/^(run|fam)$/.test(key)){const nb=W.findIndex(x=>x.v==null),lf=W.map(x=>x.v!=null).lastIndexOf(true);if(nb>=0&&nb<lf)bad.push(name+' table '+ti+': '+W[nb].k+' has no figure and stands at '+(nb+1)+' of '+W.length+', figures go on to '+(lf+1));}
 many.size=Math.max(many.size,new Set(W.filter(x=>x.v!=null).map(x=>x.v)).size);/* within one table: tables of equal values have no order to turn */const V=W.filter(x=>x.v!=null);if(key!=='fam'&&V.length>1){const A=V.map(x=>key==='date'?String(x.v):+x.v),e=x=>1e-6*Math.max(1,Math.abs(x)),r=run(A,key==='date'?null:j=>e(A[j]));if(r.up&&r.dn){const j=r.up<r.dn?r.fu:r.fd;bad.push(name+' table '+ti+': the exact figures are not one straight list, '+Math.min(r.up,r.dn)+' step(s), first '+V[j-1].k+' '+V[j-1].v+' then '+V[j].k+' '+V[j].v);}}});
 return {bad,n,many:many.size};};
X.first=(name)=>{const T=X.tables().filter(t=>X.heads(t).indexOf(name)>=0);return T.length?[].concat(...T.map(t=>X.keys(t).slice(0,400))):null;};
X.headBox=(name)=>{const b=X.tables().map(t=>[].find.call(t.tHead.rows[0].cells,c=>c.getAttribute('data-recol')===name)).find(vis);if(!b)return null;const s=b.closest('[data-rescroll]');const r0=b.getBoundingClientRect(),s0=s.getBoundingClientRect();if(r0.right>s0.right-4||r0.left<s0.left+60)s.scrollLeft+=r0.left-s0.left-s0.width/2;if(r0.top<70||r0.top>innerHeight-120)s.scrollIntoView({block:'start'}),scrollBy(0,-90);
 // a frozen column can lie over the head: slide the table until the spot that gets the click is the head's own (30 December: WIN % under the frozen RUN)
 for(let n=0;n<6;n++){const r=b.getBoundingClientRect(),e=document.elementFromPoint(r.left+Math.min(r.width*.4,14),r.top+r.height/2),c=e&&e.closest('th,td');if(!c||c===b||c.parentElement!==b.parentElement)break;const w=s.scrollLeft;s.scrollLeft-=c.getBoundingClientRect().right-r.left+6;if(s.scrollLeft===w)break;}
 const r=b.getBoundingClientRect();return [r.left,r.top,r.width,r.height];};
X.shown=()=>{const t=X.tables()[0];return t?[].filter.call(t.tHead.rows[0].cells,vis).map(c=>c.getAttribute('data-recol')):[];};
X.widths=()=>{const t=X.tables()[0],o={};if(t)[].forEach.call(t.tHead.rows[0].cells,c=>{if(vis(c))o[c.getAttribute('data-recol')]=Math.round(c.getBoundingClientRect().width);});return o;};
// each figure stands under its own head: the raw value of the row against the cell under that name
X.under=()=>{const bad=[],M=X.raw(),K=SK();let n=0;const seen={};X.tables().slice(0,3).forEach(t=>{const H=X.heads(t);X.rows(t).forEach(r=>{const e=M.get(r.getAttribute('data-rerow'));if(!e)return;if(r.cells.length!==H.length){if(!seen._c){seen._c=1;bad.push('row '+r.getAttribute('data-rerow')+' has '+r.cells.length+' cells, the head '+H.length);}return;}
 ['PF','WIN %','EV R','TRADES','MAR','SHARPE','SORTINO'].forEach(h=>{const i=H.indexOf(h),k=K[h];if(i<0||!k||seen[h]>2)return;const v=X.val(k,e),s=num(txt(r.cells[i]));if(v==null||s==null||!isFinite(+v))return;n++;let a=+v;if(Math.abs(s-a)>1.01*step(txt(r.cells[i]))+Math.abs(a)*.006&&!(h==='WIN %'&&Math.abs(s-a*100)<1)){seen[h]=(seen[h]||0)+1;bad.push(h+' of '+r.getAttribute('data-rerow')+': the cell says '+txt(r.cells[i])+', the figure is '+Math.round(a*1000)/1000);}});});});return {bad,n};};

// ---- 3 layout, measured
// text that runs out of its cell is a fault only when it reaches the text of the cell beside it, or the edge of the table
const off=d=>{const b=d.getBoundingClientRect(),w=document.createTreeWalker(d,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){if(!n.nodeValue.trim())continue;let p=n.parentElement,free=false;while(p&&p!==d){if(getComputedStyle(p).position==='absolute')free=true;p=p.parentElement;}if(free)continue;/* small print placed beside the figure on purpose: hits() looks whether it touches something */const g=document.createRange();g.selectNodeContents(n);const a=g.getBoundingClientRect();if(a.width&&(a.right>b.right+1.5||a.left<b.left-1.5)){const e=document.elementFromPoint(a.right>b.right+1.5?a.right-1.5:a.left+1.5,a.top+a.height/2);if(e&&!d.contains(e))return true;}/* seen on the screen all the same = not cut */}return false;};
const ink=d=>{const w=document.createTreeWalker(d,NodeFilter.SHOW_TEXT);let n,l=1e9,r=-1e9;while(n=w.nextNode()){if(!n.nodeValue.trim())continue;const c=getComputedStyle(n.parentElement);if(c.visibility==='hidden'||+c.opacity===0)continue;const g=document.createRange();g.selectNodeContents(n);const a=g.getBoundingClientRect();if(a.width){l=Math.min(l,a.left);r=Math.max(r,a.right);}}return r>l?{left:l,right:r}:null;};   // where its letters really stand
const hits=d=>{const a=ink(d);if(!a)return false;const l=d.previousElementSibling&&ink(d.previousElementSibling),r=d.nextElementSibling&&ink(d.nextElementSibling),t=d.closest('table').getBoundingClientRect();return !!((l&&l.right>a.left+1)||(r&&r.left<a.right-1)||a.right>t.right+2);};
X.layout=()=>{const bad=[],add=s=>{if(bad.length<40)bad.push(s);},W=document.documentElement.clientWidth,R=e=>e.getBoundingClientRect(),nm=e=>(e.getAttribute('data-regrp')||e.getAttribute('data-recol')||txt(e).slice(0,30)||e.className||e.tagName);let n=0;
 if(document.scrollingElement.scrollWidth>W+1)add('the page is '+(document.scrollingElement.scrollWidth-W)+' px wider than the window');
 X.tables().forEach((t,ti)=>{const b=t.closest('[data-rescroll]');if(!vis(b))return;n++;const br=R(b),tr=R(t),sb=b.offsetWidth-b.clientWidth-2;const gap=b.clientWidth-tr.width;
  if(gap>6&&tr.width>300&&X.rows(t).length)add('table '+ti+': an empty strip of '+Math.round(gap)+' px beside the table (box '+b.clientWidth+', table '+Math.round(tr.width)+')');
  const all=t.getAttribute('data-retbl')==='all';if(!all&&b.scrollWidth>b.clientWidth+2&&W>=1600)add('table '+ti+': KEY scrolls sideways by '+(b.scrollWidth-b.clientWidth)+' px');
  const cs=[].filter.call(t.tHead.rows[0].cells,vis),H=X.heads(t),cv=X.cv||(X.cv=document.createElement('canvas').getContext('2d')),rows=X.rows(t).filter((r,i)=>i<120&&vis(r));
  cs.forEach((c,j)=>{const name=c.getAttribute('data-recol'),i=c.cellIndex,w=c.offsetWidth,sc=getComputedStyle(c);n++;cv.font=sc.fontWeight+' '+sc.fontSize+' '+sc.fontFamily;const ht=txt(c),hw=cv.measureText(ht).width+(parseFloat(sc.letterSpacing)||0)*ht.length;
   if(hw>w+1)add('head '+name+' is cut: '+w+' px wide, its word needs '+Math.round(hw));
   let mw=0,mt='',cut=0,ct='';rows.forEach(r=>{const d=r.cells[i];if(!d)return;const x=getComputedStyle(d);let rg=document.createRange();rg.selectNodeContents(d);const rr=rg.getBoundingClientRect().width+parseFloat(x.paddingLeft)+parseFloat(x.paddingRight);if(rr>mw){mw=rr;mt=txt(d);}if(x.overflow!=='visible'&&off(d)||rr>w+2&&hits(d)){cut++;ct=ct||txt(d);}});
   const free=/^(CONFIG|WHAT IT DOES|FAMILY|RUN|READ|DATA WINDOW)$/.test(name),userW=+c.getAttribute('data-recolw')>0;
   if(!free&&!userW&&cut)add('column '+name+': '+cut+' of '+rows.length+' figures cut or running out, first "'+ct+'" ('+w+' px)');
   const need=Math.max(mw,hw+8);if(rows.length&&!userW&&name!=='CONFIG'&&name!=='WHAT IT DOES'&&w>need*1.6+14&&j<cs.length-1)add('column '+name+' is '+w+' px wide, its longest text needs '+Math.round(need)+' ("'+mt.slice(0,40)+'")');});});
 // selectors: none cut off by its tile, none on top of another
 const C=Q('[data-rexp] .rx-dd,[data-rexp] .rx-sw,[data-rexp] .rx-seg,[data-rexp] .rx-morebtn,[data-rexp] [data-reclear]').filter(e=>vis(e)&&!e.closest('.rx-morebox'));C.forEach((e,i)=>{n++;const a=R(e);if(a.right>W+1||a.left<-1)add('selector '+nm(e.closest('[data-regrp]')||e)+' stands outside the window');const T=e.closest('.rx-tilehd');if(T){const t=R(T);if(a.right>t.right+2)add('selector '+nm(e.closest('[data-regrp]')||e)+' runs '+Math.round(a.right-t.right)+' px out of its tile');}
  for(let j=i+1;j<C.length;j++){if(e.contains(C[j])||C[j].contains(e))continue;const b=R(C[j]);if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>3&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>3)add('selectors on top of each other: '+nm(e.closest('[data-regrp]')||e)+' and '+nm(C[j].closest('[data-regrp]')||C[j]));}});
 const L=q('[data-rexp] [data-resplitl]'),Z=q('[data-rexp] [data-rechartbox]'),B=q('[data-rexp] [data-rescroll]');if(vis(L)&&vis(Z)){n++;const l=R(L),z=R(Z);if(z.left>l.left+50&&l.right>z.left+3&&Math.min(l.bottom,z.bottom)-Math.max(l.top,z.top)>20)add('the table tile covers '+Math.round(l.right-z.left)+' px of the chart');if(z.left>l.left+50&&z.left-l.right>40)add('an empty strip of '+Math.round(z.left-l.right)+' px between table and chart');
  if(vis(B)){const g=l.right-R(B).right;if(g>30)add('an empty strip of '+Math.round(g)+' px inside the table tile, right of the table');}if(z.right<W-60)add('an empty strip of '+Math.round(W-z.right)+' px right of the chart');}
 Q('[data-rexp] svg[data-rezoomsvg],[data-rexp] svg[data-recurvesvg]').filter(vis).forEach(s=>{n++;const r=R(s),box=s.parentElement&&R(s.parentElement);if(box&&(r.right>box.right+3||r.left<box.left-3))add('a chart is wider than its tile');let out=0,o1='';Q('text',s).filter(vis).forEach(t=>{const a=R(t);if(a.right>r.right+3||a.left<r.left-3||a.top<r.top-3||a.bottom>r.bottom+3){out++;o1=o1||txt(t);}});if(out)add(out+' chart text(s) cut at the edge, first "'+o1.slice(0,40)+'"');});
 return {bad,n,w:W,table:B?[B.clientWidth,B.scrollWidth]:null};};

// ---- 4 figures that cannot be right
X.figures=async()=>{await X.all();const bad=[],G={},M=X.raw();let n=0;const put=(k,s)=>{(G[k]=G[k]||[]).push(s);};
 M.forEach((e,k)=>{const v=c=>{const x=X.val(c,e);return x==null||x===''||!isFinite(+x)?null:+x;},nm=k+' '+String(e.r.name||'').slice(0,50);n++;const roc=v('roc'),ddp=v('ddp'),dd=v('dd'),dd5=v('dd5'),trd=v('trd'),wr=v('wr'),pf=v('pf'),tot=v('tot'),evr=v('evr'),lb=v('lb');
  if(roc!=null&&Math.abs(roc)>100&&(trd==null||trd<30))put('ROC over 100 % a year on fewer than 30 trades',nm+': '+Math.round(roc)+' %, trades '+trd);if(roc!=null&&Math.abs(roc)>1000)put('ROC over 1000 % a year',nm+': '+Math.round(roc)+' %, trades '+trd);
  if(ddp===0&&(trd==null||trd>1))put('a drop of exactly 0 %',nm+', trades '+trd);if(dd===0&&(trd==null||trd>1))put('a drawdown of exactly 0',nm+', trades '+trd);if(ddp!=null&&ddp>100)put('a drop over 100 %',nm+': '+ddp);
  if(dd!=null&&dd5!=null&&dd5>dd*1.005+1)put('DD5 deeper than the deepest drawdown',nm+': '+Math.round(dd5)+' against '+Math.round(dd));if(wr!=null&&(wr<0||wr>100))put('win % outside 0 to 100',nm+': '+wr);if(pf!=null&&pf<0)put('profit factor under 0',nm+': '+pf);
  if(pf!=null&&evr!=null&&Math.abs(pf-1)>.03&&Math.abs(evr)>.01&&(pf>1)!==(evr>0))put('profit factor and EV R on different sides of zero',nm+': PF '+pf+', EV R '+evr);if(trd!=null&&(trd<0||trd%1))put('a number of trades that cannot be',nm+': '+trd);});
 // words that only a fault writes
 Q('[data-rexp] tr[data-rerow] td').forEach(d=>{const t=txt(d);if(/NaN|undefined|Infinity|\[object|^null$/.test(t))put('a broken figure on screen',t.slice(0,80));});
 X.tables().forEach(t=>{const H=X.heads(t),a=H.indexOf('ROC % / YR'),b=H.indexOf('DD %'),d=H.indexOf('DRAWDOWN');if(a<0||b<0)return;X.rows(t).forEach(r=>{const f=i=>{const s=txt(r.cells[i]);return !s||/^[\u2014-]$/.test(s)?null:s;};if(f(a)&&!f(b)){const c=r.cells[b],why=String(c.title||(q('[title]',c)||{}).title||'');if(why.length<8)put('ROC without DD % and no reason in the hover',r.getAttribute('data-rerow')+': '+f(a));}});});
 for(const k in G)bad.push(k+': '+G[k].length+', first '+G[k].slice(0,3).join(' ; '));return {bad,n};};
X.dots=()=>{const M=X.raw(),G=window._reVwGeom,out=[];if(!G)return null;return Q('[data-rexp] [data-rechartbox] [data-repoint]').map(e=>e.getAttribute('data-repoint')).filter((k,i,a)=>a.indexOf(k)===i&&M.has(k));};
X.axes=()=>({x:String(X.pref('resXAxis')||''),y:String(X.pref('resAxis')||'')});
// one dot under the pointer: where it stands, what its axes say it is worth, what the table says
X.dot=(k)=>{const e=q('[data-rexp] [data-repoint="'+CSS.escape(k)+'"]');if(!e)return null;const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];};
return X;})();
