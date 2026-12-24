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
// owner 12-21 ("the most recent MNQ trade is not showing up"): the newest trade of a market must be listed on top with its LEDGER
// number, a click on its row must jump to it, and its entry and exit arrows must sit on its bar at 10s / 1m / 5m with ADJ on and
// off. The rows are shaped like the real NinjaTrader records: dash in the timeframe field, entry and exit in the same minute,
// the first trade on a new contract, an older one before the contract switch.
T.newestStep=async function(){const E=T.E,o={bad:[]},bad=x=>o.bad.push(x),e0=window._errs.length;const keep=window._fakeTrades;
  const D='\u2014',L=[{id:'nt_a',symbol:'MNQ',type:'LONG',date:'2026-12-08',entryTime:'10:00',exitTime:'10:05',entry:26000,exit:26010,pnl:18,size:1,timeframe:D,setup:D,grade:D},
    {id:'nt_b',symbol:'MNQ',type:'LONG',date:'2026-12-14',entryTime:'10:03',exitTime:'10:06',entry:26688.25,exit:26634,pnl:-110.38,size:1,timeframe:D,setup:D,grade:D,durationSecs:209},
    {id:'nt_c',symbol:'MNQ',type:'LONG',date:'2026-12-16',entryTime:'09:30',exitTime:'09:30',entry:26390,exit:26395,pnl:8.12,size:1,timeframe:D,setup:D,grade:D,durationSecs:17,durationMins:0},
    {id:'nt_d',symbol:'MES',type:'SHORT',date:'2026-12-15',entryTime:'13:15',exitTime:'13:15',entry:7000,exit:6999,pnl:5,size:1,timeframe:D}];
  const put=a=>{window._fakeTrades=a;(0,eval)('trades=window._fakeTrades');window._hmCandleRows=null;};
  const P=()=>E('MC.P')[E('MC.act')];const leave=async()=>{const x=document.querySelector('[data-mcwsx]');if(x){x.click();await T.wait(600);await T.ready(60000);}E('MC').trPick=null;};
  try{put(L);if(E('mcRlCur')()!=='tr'){E('mcRlSet')('tr');await T.wait(300);}
    for(const c of [['MNQ','nt_c',4,'2026-12-16','09:30'],['MES','nt_d',3,'2026-12-15','13:15']]){E('mcAct')(0);await T.wait(100);if(P().sym!==c[0]){E('mcSetSym')(c[0]);await T.ready(60000);}E('MC').trAll=false;E('mcRlDraw')(2);await T.wait(400);
      const rows=window._mcTrRows();if(!rows.length||rows[0].no!=='RT:'+c[1])bad(c[0]+': the newest trade is not on top of the Trades panel ('+JSON.stringify(rows.map(r=>r.no))+')');
      const want=E('mcTrAll')().find(r=>r._no==='RT:'+c[1]);if(!want){bad(c[0]+': the newest trade is not listed');continue;}
      const btn=document.querySelector('[data-mctrgo="RT:'+c[1]+'"]');if(!btn){bad(c[0]+': no row to click');continue;}
      const T0=Date.UTC(+c[3].slice(0,4),+c[3].slice(5,7)-1,+c[3].slice(8,10),+c[4].slice(0,2),+c[4].slice(3,5),0)/1000;
      for(const tf of ['10s','1m','5m'])for(const adj of [true,false]){await leave();E('mcAct')(0);await T.wait(100);if(P().sym!==c[0]){E('mcSetSym')(c[0]);await T.ready(60000);}if(P().tf!==tf){E('mcSetTf')(tf);await T.ready(60000);}E('mcRlDraw')(2);await T.wait(200);if(E('baOn')()!==adj){E('mcAdj')();await T.wait(400);await T.ready(60000);}
        if(E('mcRlCur')()!=='tr'){E('mcRlSet')('tr');await T.wait(300);}const b2=document.querySelector('[data-mctrgo="RT:'+c[1]+'"]');if(!b2){bad(c[0]+' '+tf+': row gone');continue;}b2.click();await T.wait(1200);await T.ready(90000);await T.wait(800);
        const p=P(),n=(E('TFMIN')[p.tf]||1)*60,tag=c[0]+' '+p.tf+(adj?' ADJ on':' ADJ off')+': ';let B=p.bars||[];
        if(p.sym!==c[0])bad(tag+'the click left the chart on '+p.sym);if(p.tf!==tf)bad(c[0]+' '+tf+': the click changed the bar size to '+p.tf+' (the record has none of its own)');
        let i=-1;for(let k=0;k<150;k++){B=p.bars||[];i=B.findIndex(b=>b.time<=T0&&T0<b.time+n);if(i>=0){await T.wait(300);break;}await T.wait(200);}if(i<0){bad(tag+'no candle at the entry time after 30 s');continue;}B=p.bars;i=B.findIndex(b=>b.time<=T0&&T0<b.time+n);
        const lr=p.chart.timeScale().getVisibleLogicalRange();if(!lr||i<lr.from-1||i>lr.to+1)bad(tag+'the entry candle is not on screen after the click (bar '+i+', view '+Math.round(lr.from)+'..'+Math.round(lr.to)+')');
        let M=[];try{M=p.cs.markers();}catch(e){}const here=M.filter(m=>m.time>=B[i].time&&m.time<B[i].time+Math.max(n,60)&&m.shape!=='square');
        if(!here.some(m=>m.shape==='arrowUp'||/Buy|Sell/.test(m.text||'')))bad(tag+'no entry arrow on the entry candle ('+JSON.stringify(M.slice(-4).map(m=>new Date(m.time*1000).toISOString().slice(5,19)+' '+m.text))+')');
        if(here.length<2)bad(tag+'entry and exit arrows: '+here.length+' drawn, 2 wanted');
        if(!String((here[0]||{}).text||'').includes('#'+c[2])&&!String((here[1]||{}).text||'').includes('#'+c[2])&&(p.el.clientHeight||0)>=320)bad(tag+'the arrow does not carry the trade number #'+c[2]);}
      if(!E('baOn')()){E('mcAdj')();await T.wait(400);await T.ready(60000);}}
  }catch(e){bad('STOPPED '+String(e&&e.stack||e).slice(0,300));}
  await leave();put(keep||[]);if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,300));return o;};
})();
