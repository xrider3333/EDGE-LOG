(function(){const E=T.E;
T.trades=function(){const mk=(id,sym,type,date,et,xt,ep,xp,pnl,size,tf)=>({id:id,symbol:sym,type:type,date:date,entryTime:et,exitTime:xt,entry:ep,exit:xp,pnl:pnl,size:size,timeframe:tf||'1m'});
  const L=[mk('t1','MES','LONG','2026-12-10','10:05:00','10:42:00',7230.25,7241.50,56.25,1,'1m'),
    mk('t2','MES','SHORT','2026-12-11','09:45:00','10:10:00',7215.00,7221.75,-33.75,1,'5m'),
    mk('t3','MNQ','LONG','2026-12-11','11:02:00','11:20:00',26320.5,26355.25,69.5,1,'1m'),
    mk('t4','MES','LONG','2026-12-14','09:34:10','09:52:00',7165.50,7178.25,63.75,1,'10s'),
    mk('t5','MES','SHORT','2026-12-15','13:15:00','13:40:00',7010.0,7002.5,37.5,1,'5m'),
    mk('t6','MNQ','SHORT','2026-12-16','10:00:00','10:30:00',26050,26080,-60,1,'1m'),
    mk('t7','MES','LONG','2026-12-18','10:15:00','11:05:00',7355.25,7371.0,78.75,1,'1m')];
  window._fakeTrades=L;(0,eval)('trades=window._fakeTrades');window._hmCandleRows=null;return L.length;};
T.go=async function(sym,tf,barNy){await E('cnGo')(null,{sym:sym,tf:tf,barNy:barNy});await T.ready();await T.wait(500);return T.st().panes[E('MC.act')];};
T.P=i=>E('MC.P')[i==null?E('MC.act'):i];
T.setOne=async function(k,v){const tab=E('MC_SETT').find(t=>t[2].some(it=>it[1]===k||(it[3]||[]).indexOf&&Array.isArray(it[3])&&it[3].indexOf(k)>=0||(it[4]||[]).indexOf(k)>=0));E('mcSetOpen')(tab?tab[0]:'sym');await T.wait(80);
  const el=E('MC.setBox').querySelector('[data-mcsk="'+k+'"]');if(!el){E('mcSetClose')(false);return 'no control '+k;}T.set(el,v);await T.wait(60);E('mcSetClose')(true);await T.wait(260);return 'ok';};
T.cond=async function(k,v){const pi=E('MC.act');const p0=T.probe(pi);const P=T.P();const was=E('mcS')(P)[k];const r=await T.setOne(k,v);const p1=T.probe(pi);const d=T.diff(p0,p1);const back=await T.setOne(k,was);const p2=T.probe(pi);return k+'='+v+': '+(d.length?d.join(','):'NO EFFECT')+(T.diff(p0,p2).length?' (not same after putting back: '+T.diff(p0,p2).join(',')+')':'')+(r!=='ok'?' '+r:'');};
})();
T.go=async function(sym,tf,barNy){const E=T.E;if(T.P().sym!==sym){E('mcSetSym')(sym);await T.wait(400);}const pr=E('cnGo')(null,{sym:sym,tf:tf,barNy:barNy});const day=barNy.slice(0,10);const t0=Date.now();
  for(;;){await T.wait(250);const P=T.P();const has=(P.bars||[]).some(b=>new Date(b.time*1000).toISOString().slice(0,10)===day);if(has&&!P.busy&&P.tf===tf&&P.sym===sym)break;if(Date.now()-t0>25000)return 'GO TIMEOUT '+JSON.stringify(T.st().panes);}
  try{await pr;}catch(e){}await T.wait(500);return T.st().panes[E('MC.act')];};
T.bars=(a,b,pi)=>window._mcBars(pi||0,a,b).bars.map(b=>[b.t.slice(11),b.o,b.h,b.l,b.c,b.ba].join(' ')).join(' | ');
// the same seven trades with prices that really traded: the 1-minute master's own (real, unadjusted) price at the entry / exit minute;
// t2 (12-11 09:45, after the 10-second capture went to the next contract) at the 10-second bar's price = the next contract
T.tradesReal=async function(){const E=T.E;const get=async(inst,tf,day)=>{const r=await window._runCmd('get_bars',{instrument:inst,timeframe:tf,session:'eth',entry_time:day+' 12:00',exit_time:null,pad_sessions:tf==='10s'?0:1});const m={};r.bars.forEach(b=>{m[b.t.slice(0,tf==='10s'?19:16)]=b;});return m;};
  const spec=[['t1','MES','LONG','2026-12-10','10:05:00','10:42:00','1m'],['t2','MES','SHORT','2026-12-11','09:45:00','10:10:00','5m','10s'],['t3','MNQ','LONG','2026-12-10','11:02:00','11:20:00','1m'],
    ['t4','MES','LONG','2026-12-14','09:34:10','09:52:00','10s','10s'],['t5','MES','SHORT','2026-12-15','13:15:00','13:40:00','5m'],['t6','MNQ','SHORT','2026-12-16','10:00:00','10:30:00','1m'],['t7','MES','LONG','2026-12-18','10:15:00','11:05:00','1m']];
  const L=[];for(const s of spec){const inst=s[1]==='MNQ'?'NQ':'ES',src=s[7]||'1m';const M=await get(inst,src,s[3]);const k=t=>s[3]+' '+(src==='10s'?t.slice(0,7)+'0':t.slice(0,5));const a=M[k(s[4])],b=M[k(s[5])];if(!a||!b)throw new Error('no bar for '+s[0]+' '+k(s[4])+' / '+k(s[5]));
    const ep=src==='10s'?a.c:a.o,xp=src==='10s'?b.c:b.o,mult=s[1]==='MNQ'?2:5,pts=(s[2]==='LONG'?1:-1)*(xp-ep);L.push({id:s[0],symbol:s[1],type:s[2],date:s[3],entryTime:s[4],exitTime:s[5],entry:ep,exit:xp,pnl:Math.round(pts*mult*100)/100,size:1,timeframe:s[6]});}
  window._fakeTrades=L;(0,eval)('trades=window._fakeTrades');window._hmCandleRows=null;return L.map(t=>t.id+' '+t.entry+'>'+t.exit+' '+t.pnl).join(' | ');};
// a ledger trade opened the way the LEDGER row opens it (the trade on the focused pane, its levels, PREV / NEXT)
T.openTrade=async function(id){const E=T.E;if(E('mcAlive')()){E('MC').trAll=true;}else{await T.open();E('MC').trAll=true;}const x=E('mcTrList')().find(r=>r._no==='RT:'+id);if(!x)throw new Error('no ledger row '+id);window._lwOpenReal(x,null,null);await T.wait(1200);await T.ready(90000);await T.wait(700);return x;};
// every pane that shows the trade: the entry and exit prices drawn sit on their own candles
T.tradeOnCandles=function(){const E=T.E;const out=[];E('mcVis')().forEach(P=>{if(!P.tq)return;const q=P.tq,B=P.bars,e=B[q.eI],x=q.xI!=null?B[q.xI]:null;const tol=Math.max(0.5,(e.high-e.low)*0.25);const ep=+q.xs._ep,xp=+q.xs._xp;
    const sub=(E('TFMIN')[P.tf]||1)<1;const on=(b,v)=>{if(!b)return false;let lo=b.low,hi=b.high;if(sub){const i=B.indexOf(b);for(let k=Math.max(0,i-6);k<=Math.min(B.length-1,i+6);k++){lo=Math.min(lo,B[k].low);hi=Math.max(hi,B[k].high);}}return v>=lo-tol&&v<=hi+tol;};out.push(P.i+' '+P.sym+' '+P.tf+' entry '+ep+(on(e,ep)?' on ':' OFF ')+e.low+'..'+e.high+(x?' exit '+xp+(on(x,xp)?' on ':' OFF ')+x.low+'..'+x.high:'')+' se='+q.se+' sx='+q.sx);});return out;};
// Trades panel: on every pane, every ledger trade whose entry is loaded has its connector ends on its own candles
T.connCheck=function(){const E=T.E;const out={n:0,off:[]};E('mcVis')().forEach(P=>{const n=E('TFMIN')[P.tf]||1;if(n>=1440||!P.bars||!P.bars.length)return;let L=[];try{L=P.src.trades()||[];}catch(e){}
    L.forEach(x=>{if(!x||!x._et||x._ep==null)return;const sub=n<1;[[x._et,x._ep,'entry'],[x._xt2,x._xp,'exit']].forEach(q=>{if(!q[0]||q[1]==null)return;const b=E('mcBarAt')(P,q[0],n);if(!b)return;const dt=Math.abs(b.time-Date.parse(String(q[0]).replace(' ','T').slice(0,16)+':00Z')/1000);if(dt>n*60*2)return;
        const B=P.bars,i=B.indexOf(b);let lo=b.low,hi=b.high;if(sub)for(let k=Math.max(0,i-6);k<=Math.min(B.length-1,i+6);k++){lo=Math.min(lo,B[k].low);hi=Math.max(hi,B[k].high);}
        const v=+q[1]+E('baFit')(P,b,q[0],q[1]),tol=Math.max(0.5,(hi-lo)*0.25);out.n++;if(!(v>=lo-tol&&v<=hi+tol))out.off.push(P.i+' '+P.sym+' '+P.tf+' '+x._no+' '+q[2]+' '+v+' vs '+lo+'..'+hi+' adj '+E('baOn')());});});});return out;};
