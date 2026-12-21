(function(){const E=T.E;const Q=s=>E('MC.ov').querySelector(s);const box=()=>{const b=Q('[data-cnok]');return b?b.closest('div[style*="position"]')||b.parentElement.parentElement:null;};
const r2=v=>Math.round(v*100)/100;
// a should-have-traded note: made on a candle, prices typed as the chart shows them, saved as traded; edited; deleted
T.noteSweep=async function(opts){opts=opts||{};const out={bad:[],ok:[]};const bad=s=>out.bad.push(s);const e0=window._errs.length;const pi=E('MC.act'),P=E('MC.P')[pi];
  const B=P.bars,lr=P.lr,i=Math.max(0,Math.min(B.length-1,Math.round(opts.at!=null?opts.at:(lr.from+lr.to)/2))),b=B[i];const sh=b.ba||0;out.bar=new Date(b.time*1000).toISOString().slice(0,19)+' shift '+sh+' adj '+E('baOn')();
  const ids0=Object.keys(E('cnAll')().n),hw=Math.max(0,...ids0.map(k=>+E('cnAll')().n[k].num||0),+E('cnAll')().seq||0);
  E('cnOpen')(P,i,null,200,200);await T.wait(250);
  let w=Q('[data-cnok]');if(!w){bad('no note box');return out;}const root=()=>Q('[data-cnok]').closest('[data-cnbox]')||Q('[data-cntx]').parentElement.parentElement;
  const seg=async v=>{const s=Q('[data-cnseg="'+v+'"]');if(s){s.click();await T.wait(120);}else bad('no choice '+v);};
  await seg('type:trade');await seg('side:'+(opts.side||'long'));
  const px=k=>Q('[data-cnpx="'+k+'"]');if(!px('entry')){bad('no price boxes');return out;}
  const shown=+String(px('entry').value).replace(/[,\s]/g,'');out.shown=shown;if(!(Math.abs(shown-b.close)<=Math.abs(b.high-b.low)+1e-6||(shown>=b.low-1e-6&&shown<=b.high+1e-6)))bad('entry shown '+shown+' is not on the candle '+b.low+'..'+b.high);
  const ce=shown,cs=r2(shown-(opts.side==='short'?-5:5)),ct=r2(shown+(opts.side==='short'?-10:10));const setv=(el,v)=>{el.value=String(v);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));};
  setv(px('stop'),cs);setv(px('target'),ct);const ta=Q('[data-cntx]');setv(ta,'sweep note '+(opts.tag||''));
  Q('[data-cnok]').click();await T.wait(500);const S=E('cnAll')();const nid=Object.keys(S.n).find(k=>ids0.indexOf(k)<0);if(!nid){bad('note not saved');return out;}const x=S.n[nid];out.id=nid;out.num=x.num;
  if(Math.abs(x.entry-r2(ce-sh))>0.005)bad('saved entry '+x.entry+' is not the real price '+r2(ce-sh));if(Math.abs(x.stop-r2(cs-sh))>0.005)bad('saved stop '+x.stop+' vs '+r2(cs-sh));if(Math.abs(x.target-r2(ct-sh))>0.005)bad('saved target '+x.target+' vs '+r2(ct-sh));
  const real=[b.open-sh,b.high-sh,b.low-sh,b.close-sh];if([x.o,x.h,x.l,x.c].some((v,k)=>Math.abs(v-r2(real[k]))>0.005))bad('saved candle '+[x.o,x.h,x.l,x.c]+' is not the real candle '+real);
  if(x.num!==hw+1)bad('note number '+x.num+', want '+(hw+1));if(x.sym!==P.sym||x.tf!==P.tf)bad('note market / bar size '+x.sym+' '+x.tf);if(!x.snap)bad('no snapshot kept');
  try{const ls=JSON.parse(localStorage.getItem('el_candle_notes')||'{}');if(!(ls.n&&ls.n[nid]))bad('note not in the browser store');}catch(e){bad('note store unreadable');}
  if(!E('mcPh')()&&E('mcRlCur')()!=='nt')bad('Notes panel did not open after saving');
  if(E('mcPh')()&&E('mcRlCur')()!=='nt'){Q('[data-mcrlb="nt"]').click();await T.wait(400);}const row=Q('[data-mcnlgo="'+nid+'"]');if(!row)bad('note not in the Notes list');else if(row.textContent.indexOf('#'+x.num)<0)bad('Notes row has no #'+x.num+': '+row.textContent.slice(0,60));
  if(E('mcPh')()&&E('mcRlCur')()==='nt'){Q('[data-mcrlb="nt"]').click();await T.wait(300);}
  // edit: same number, new text, prices shown again as chart prices
  E('cnOpen')(P,-1,nid,200,200);await T.wait(250);if(!Q('[data-cnok]'))bad('edit box did not open');else{const again=+String(px('entry').value).replace(/[,\s]/g,'');if(Math.abs(again-ce)>0.005)bad('edit shows entry '+again+', was typed '+ce);
    setv(Q('[data-cntx]'),'edited');Q('[data-cnok]').click();await T.wait(400);const y=E('cnAll')().n[nid];if(!y||y.text!=='edited')bad('edit not saved');else{if(y.num!==x.num)bad('edit changed the number');if(Math.abs(y.entry-x.entry)>0.005)bad('edit moved the entry '+x.entry+' -> '+y.entry);if(!y.snap)bad('edit lost the snapshot');}}
  // the mark sits on its candle
  try{const h=E('cnIdx')(P,E('cnT')(E('cnAll')().n[nid]));if(h!==i)bad('note sits on bar '+h+', made on '+i);}catch(e){bad('cnIdx: '+e.message);}
  if(!opts.keep){E('cnOpen')(P,-1,nid,200,200);await T.wait(250);const d=Q('[data-cndel]');if(!d)bad('no delete button');else{d.click();await T.wait(400);if(E('cnAll')().n[nid])bad('note not deleted');{const r0=Q('[data-mcnlgo="'+nid+'"]');if(r0&&r0.offsetParent)bad('deleted note still listed');}
      const ids1=Object.keys(E('cnAll')().n);if(ids1.length!==ids0.length)bad('other notes changed: '+ids0.length+' -> '+ids1.length);}}
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
// Trades panel: numbers as the LEDGER, dollars, the jump to the entry on the trade's own bar size, the entry-to-exit line
T.tradeSweep=async function(opts){opts=opts||{};const out={bad:[],ok:[],rows:[]};const bad=s=>out.bad.push(s);const e0=window._errs.length;
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}
  if(E('mcRlCur')()!=='tr'){Q('[data-mcrlb="tr"]').click();await T.wait(500);}
  if(!E('MC.trAll')){const a=Q('[data-mctrall]');if(a){a.click();await T.wait(400);}}
  const btns=Array.from(E('MC.ov').querySelectorAll('[data-mctrgo]'));const L=window._fakeTrades||[];if(btns.length!==L.length)bad('Trades list shows '+btns.length+' of '+L.length);
  const rows=E('mcTrAll')();const nums=rows.map(r=>r._trN);if(new Set(nums).size!==nums.length)bad('trade numbers repeat: '+nums.join(','));
  btns.forEach(b=>{const id=b.getAttribute('data-mctrgo'),r=rows.find(q=>String(q._no)===id),t=L.find(q=>'RT:'+q.id===id);const tx=b.textContent.replace(/\s+/g,' ');out.rows.push(tx.slice(0,70));if(!r||!t){bad('row '+id+' has no trade');return;}
    if(tx.indexOf('#'+r._trN)<0)bad('row '+id+' has no #'+r._trN);const d=(t.pnl<0?'-':'+')+'$'+Math.abs(t.pnl).toFixed(2);if(tx.replace(/,/g,'').indexOf(d)<0&&tx.replace(/,/g,'').indexOf((t.pnl<0?'-$':'$')+Math.abs(t.pnl).toFixed(2))<0)bad('row '+id+' lacks dollars '+d+': '+tx.slice(0,80));});
  const pick=(opts.ids||btns.map(b=>b.getAttribute('data-mctrgo'))).slice(0,opts.max||3);
  for(const id of pick){const t=L.find(q=>'RT:'+q.id===id);let b=E('MC.ov').querySelector('[data-mctrgo="'+id+'"]');if((!b||E('mcRlCur')()!=='tr')&&E('mcPh')()){Q('[data-mcrlb="tr"]').click();await T.wait(500);await T.ready(60000);if(!E('MC.trAll')){const a2=Q('[data-mctrall]');if(a2){a2.click();await T.wait(300);}}b=E('MC.ov').querySelector('[data-mctrgo="'+id+'"]');}if(!b){bad('no row '+id);continue;}b.click();
    for(let k=0;k<300;k++){const w=window._mcWs();if(w.in&&w.in.ready)break;await T.wait(200);}await T.ready(60000);await T.wait(600);{const et0=Date.parse(t.date+'T'+t.entryTime.slice(0,5)+':00Z')/1000;for(let k=0;k<50;k++){const Pq=E('MC.P')[E('MC.act')],B=Pq.bars||[],lr=Pq.lr;if(Pq.tf===t.timeframe&&!Pq.busy&&B.length&&lr&&B[Math.max(0,Math.floor(lr.from))].time<=et0&&et0<=B[Math.min(B.length-1,Math.ceil(lr.to))].time)break;await T.wait(200);}}const P=E('MC.P')[E('MC.act')];const w=window._mcWs().in;
    if(!w||w.kind!=='t')bad(id+': not in the trade');if(P.tf!==t.timeframe)bad(id+': pane is '+P.tf+', the trade is '+t.timeframe);if(E('mcMk')(P)!==E('mcMk')({sym:t.symbol}))bad(id+': pane market '+P.sym+' vs '+t.symbol);
    const day=t.date,has=(P.bars||[]).some(q=>new Date(q.time*1000).toISOString().slice(0,10)===day);if(!has)bad(id+': the trade day '+day+' is not loaded');
    else{const lr=P.lr,B=P.bars,f=new Date(B[Math.max(0,Math.floor(lr.from))].time*1000).toISOString().slice(0,16),g=new Date(B[Math.min(B.length-1,Math.ceil(lr.to))].time*1000).toISOString().slice(0,16),et=day+'T'+t.entryTime.slice(0,5);if(!(f<=et&&et<=g))bad(id+': entry '+et+' not on show ('+f+' .. '+g+')');}
    try{const c=window._mcCn&&window._mcCn();out['cn_'+id]=c?JSON.stringify(c).slice(0,160):null;}catch(e){}}
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
})();
