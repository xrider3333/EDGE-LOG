// a slow PC: every bar read waits a random time and the page itself stalls now and then. T.slow(true/false)
(function(){let on=false,F=window._runCmd,iv=null;T.slow=function(v,o){o=o||{};const rd=o.read||[300,2500],jk=o.jank||[20,350];
  if(v&&!on){on=true;window._runCmd=function(a,p){const w=rd[0]+Math.random()*(rd[1]-rd[0]);return T.wait(w).then(()=>F(a,p));};
    iv=window.setInterval(()=>{const t=performance.now(),d=jk[0]+Math.random()*(jk[1]-jk[0]);while(performance.now()-t<d);},o.every||260);}
  else if(!v&&on){on=false;window._runCmd=F;window.clearInterval(iv);}return on;};
// jumps to items while the PC is slow: trades and a note on another day, on 10s / 1m / 5m, alone and with three synced charts
T.slowJumps=async function(cfg){cfg=cfg||{};const E=T.E,o={bad:[],n:0};const P=()=>E('MC.P')[E('MC.act')];const Q=s=>E('MC.ov').querySelector(s);
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}const s0=Object.assign({},E('MC.cfg.sync'));
  await T.laySweep(['4']);for(const k of ['sym','tf','range'])if(E('MC.cfg.sync')[k]){Q('[data-mcsync="'+k+'"]').click();await T.wait(150);}if(!E('MC.cfg.sync.time')){Q('[data-mcsync="time"]').click();await T.wait(150);}
  const tfs=['10s','1m','5m','D'];for(let i=0;i<4;i++){E('mcAct')(i);await T.wait(80);E('mcSetSym')('MNQ');E('mcSetTf')(tfs[i]);await T.ready(60000);}
  const L=[['10s','2026-12-14 09:34:00'],['1m','2026-12-11 09:45:00'],['5m','2026-12-16 13:45:00'],['10s','2026-12-16 09:30:00'],['5m','2026-12-11 09:45:00'],['1m','2026-12-15 13:15:00']];
  T.slow(true,cfg.slow);try{for(let r=0;r<(cfg.rounds||2);r++)for(const it of L){if(cfg.until&&Date.now()>cfg.until)break;
      E('mcVis')().forEach(p=>{if((E('TFMIN')[p.tf]||1)<1440&&p.bars.length)E('mcRange')(p,p.bars.length-60,p.bars.length+3);});await T.wait(500);window._mv=[];
      await E('cnGo')(null,{sym:cfg.sym||'MNQ',tf:it[0],barNy:it[1]});await T.wait(2500);await T.ready(90000);await T.wait(cfg.settle||4000);await T.ready(90000);await T.wait(500);
      const t=Date.parse(it[1].replace(' ','T')+'Z')/1000;E('mcVis')().forEach(p=>{const n=E('TFMIN')[p.tf]||1;if(n>=1440)return;o.n++;const B=p.bars,l=p.chart.timeScale().getVisibleLogicalRange();if(!l||!B.length){o.bad.push('no view '+p.tf);return;}
        const a=B[Math.max(0,Math.min(B.length-1,Math.floor(l.from)))].time,z=B[Math.min(B.length-1,Math.max(0,Math.ceil(l.to)))].time+n*60;const iso=x=>new Date(x*1000).toISOString().slice(5,16);
        if(!(a<=t&&t<=z))o.bad.push((p.i===E('MC.act')?'clicked ':'synced ')+p.tf+' for '+it[0]+' '+it[1].slice(5,16)+': shows '+iso(a)+'..'+iso(z)+' moves: '+(window._mv||[]).filter(m=>m[0]===p.i).slice(-7).map(m=>m.slice(1).join(' ')).join(' | '));});}
  }finally{T.slow(false);}for(const k of Object.keys(s0))if(E('MC.cfg.sync')[k]!==s0[k]){Q('[data-mcsync="'+k+'"]').click();await T.wait(100);}return o;};
// a jumped chart that reads the next newer days must stay on the bars it shows (12-23: the library threw the view days ahead). Slow PC or not.
T.fwdHold=async function(cfg){cfg=cfg||{};const E=T.E,o={bad:[],rows:[]},iso=x=>new Date(x*1000).toISOString().slice(5,16);if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}await T.laySweep(['1']);
  const span=p=>{const l=p.chart.timeScale().getVisibleLogicalRange();const B=p.bars;return [B[Math.max(0,Math.min(B.length-1,Math.round(l.from)))].time,B[Math.max(0,Math.min(B.length-1,Math.round(l.to)))].time,l];};
  for(const c of (cfg.cases||[['MNQ','10s','2026-12-11'],['MNQ','1m','2026-12-11'],['MES','10s','2026-12-10'],['MNQ','5m','2026-11-10']]))for(const where of ['mid','end']){
    const pi=E('MC.act'),P=E('MC.P')[pi];if(P.sym!==c[0])E('mcSetSym')(c[0]);if(P.tf!==c[1])E('mcSetTf')(c[1]);E('mcNav')(P,'x');await T.wait(300);await T.ready(60000);
    E('mcCentre')(P,Date.parse(c[2]+'T09:45:00Z')/1000);await T.wait(300);await T.ready(90000);await T.wait(700);const idle=async()=>{for(let k=0;k<200&&(P.busy||P.pend||P.jumpD);k++)await T.wait(100);await T.wait(150);};await idle();
    if(!P.jumped){o.bad.push(c.join(' ')+': no jump');continue;}if(where==='end')E('mcRange')(P,P.bars.length-60,P.bars.length-2);await T.wait(500);await idle();
    const n0=P.bars.length,a=span(P);for(let k=0;k<3&&P.bars.length<=n0&&!P.hiEnd;k++){await window._mcFwd(pi);await T.wait(900);await idle();}const b=span(P),n1=P.bars.length;const row=c.join(' ')+' '+where+' '+n0+' to '+n1+' bars: '+iso(a[0])+'..'+iso(a[1])+' then '+iso(b[0])+'..'+iso(b[1]);o.rows.push(row);
    if(n1<=n0){o.bad.push('nothing newer came: '+row);continue;}if(Math.abs(a[0]-b[0])>2*60*(E('TFMIN')[P.tf])||Math.abs((a[2].to-a[2].from)-(b[2].to-b[2].from))>1)o.bad.push(row);
    (P.sub||[]).forEach((q,i)=>{const l=q.C&&q.C.timeScale().getVisibleLogicalRange();if(l&&Math.abs(l.from-b[2].from)>1)o.bad.push('study pane '+i+' at '+Math.round(l.from)+', chart at '+Math.round(b[2].from)+' '+row);});}
  return o;};
// a chart that loads shows no line of the market before it, and shows every line again after (12-24). Two loads in a row, Compare on.
T.loadClean=async function(){const E=T.E,o={bad:[],n:0};if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}await T.laySweep(['1']);const P=E('MC.P')[E('MC.act')],s0=P.sym,t0=P.tf,c0=P.cmp;
  const all=()=>{const L=[P.ma1,P.ma2,P.stl,P.bbu,P.bbm,P.bbl,P.cm,P.lsrR,P.lsrS,P.cmpS].concat(P.mad||[],P.vwb||[],Object.values(P.gsS||{}));(P.sub||[]).forEach(q=>Object.values(q.S||{}).forEach(v=>L.push(...(Array.isArray(v)?v:[v]))));return L.filter(x=>x&&x.data);};
  const shown=()=>all().filter(x=>x.options().visible!==false&&x.data().length).length;P.cmp='ES';E('mcDrawAll')();await T.wait(2500);
  for(const s of ['RTY','YM','NQ']){const was=shown();E('brMemo').clear();T.slow(true,{read:[900,900],jank:[1,2]});E('mcSetSym')(s);let d=null;for(let k=0;k<12&&d==null;k++){await T.wait(60);if(P.busy&&!P.bars.length)d=shown();}T.slow(false);await T.wait(1200);await T.ready(60000);await T.wait(1200);
    if(d!=null){o.n++;if(d)o.bad.push(s+': '+d+' old lines on the loading chart');}const now=shown();if(now<was)o.bad.push(s+': '+was+' lines before, '+now+' after the load');}
  if(o.n<3)o.bad.push('caught only '+o.n+' of 3 loading charts');
  P.cmp=c0||'';E('mcSetSym')(s0);await T.wait(300);await T.ready(60000);E('mcDrawAll')();return o;};
// a seconds chart reads every day on file, Sunday evening too, in both directions (12-24: Monday went straight to Friday; a missing day hid the next one)
T.daysAll=async function(cfg){const E=T.E;cfg=cfg||{};const o={bad:[],back:[],fwd:[]};if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}await T.laySweep(['1']);const P=E('MC.P')[E('MC.act')];const wd=d=>d+' '+['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][new Date(d+'T12:00:00Z').getUTCDay()];
  const has=async d=>{try{const r=await window._runCmd('get_bars',{instrument:'NQ',timeframe:'10s',session:'eth',entry_time:d+' 12:00',exit_time:null,pad_sessions:0});return r.bars.length>0;}catch(e){return false;}};
  const add=(d,k)=>new Date(Date.parse(d+'T12:00:00Z')+k*864e5).toISOString().slice(0,10);
  const chk=async(L,what)=>{for(let d=L[0];d<L[L.length-1];d=add(d,1))if(L.indexOf(d)<0&&await has(d))o.bad.push(what+': '+wd(d)+' is on file and not on the chart');};
  for(const st of (cfg.days||['2026-12-22','2026-12-02'])){await T.go('NQ','10s',st+' 11:00');await T.wait(400);P.endLo=false;for(let k=0;k<4;k++){await E('mcMore')(P,true);await T.wait(50);}const L=Object.keys(P.days).sort();o.back.push(L.map(wd));await chk(L,'back from '+st);}
  for(const st of (cfg.fwd||['2026-11-20','2026-12-15'])){await T.go('NQ','10s',st+' 11:00');await T.wait(400);for(let k=0;k<4;k++){P.hiEnd=false;P.jumped=true;await window._mcFwd(E('MC.act'));await T.wait(50);}const L=Object.keys(P.days).sort();o.fwd.push(L.map(wd));await chk(L,'forward from '+st);}
  return o;};
// today's bars are read again on coming back (12-24). The first read is cut 40 bars short on purpose, then made old; the refresh must bring the
// bars, hold the view, keep the bars on screen while it reads, keep them when it fails, and ask nothing on zoom / pan
T.freshStep=async function(){const E=T.E,o={bad:[],rows:[],skip:[]},F=window._runCmd;if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}if(E('mcRlCur')())E('mcRlSet')('');await T.laySweep(['1']);const P=E('MC.P')[E('MC.act')];const t=E('etToday')();
  let cut=0,slow=0,fail=false,reads=0,mid=null;const rl=[];const lt=()=>P.bars.length?P.bars[P.bars.length-1].time:null;const cl=()=>P.cmpS?(P.cmpS.data().filter(x=>x.value!=null).pop()||{}).time:null;
  const old=()=>{E('brAt').forEach((v,k)=>E('brAt').set(k,1));};const calm=async()=>{await T.wait(300);await T.ready(60000);for(let k=0;k<40&&P.pend;k++)await T.wait(50);await T.wait(700);};
  try{window._runCmd=async(a,p,x)=>{if(a!=='get_bars')return F(a,p,x);reads++;rl.push(p.instrument+' '+p.timeframe+' '+p.session+' '+String(p.entry_time).slice(5,10)+' pad'+p.pad_sessions);const c=cut,f=fail;if(slow){await T.wait(slow);}if(f)throw new Error('made to fail');let r=await F(a,p,x);
    // a stock file that ends the day before: today is made from a copy of that day, so the step never skips
    if(p.instrument==='QQQ'&&r.bars&&r.bars.length){const ld=String(r.bars[r.bars.length-1].t).slice(0,10);if(ld<t&&Date.parse(t)-Date.parse(ld)<=4*864e5&&String(p.entry_time).slice(0,10)>=ld)r=Object.assign({},r,{bars:r.bars.concat(r.bars.filter(b=>String(b.t).slice(0,10)===ld).map(b=>Object.assign({},b,{t:t+String(b.t).slice(10)})))});}if(c&&r.bars&&r.bars.length>c+5){const last=String(r.bars[r.bars.length-1].t).slice(0,10);if(last>=t)return Object.assign({},r,{bars:r.bars.slice(0,-c)});}return r;};
    for(const [s,tf,c] of [['NQ','5m',4],['ES','1m',40],['NQ','D',0],['QQQ','5m',4],['NQ','10s',40]]){cut=c;E('brMemo').clear();E('mcSetSym')(s);await T.wait(300);await T.ready(60000);E('mcSetTf')(tf==='5m'?'15m':'5m');await calm();P.cmp=(s==='ES')?'NQ':'';E('mcSetTf')(tf);await calm();E('mcDrawAll')();await calm();
      if(!P.days[t]){o.skip.push(s+' '+tf+': no bars of today on file');continue;}const l0=lt(),n0=P.bars.length,c0=cl();
      const A=P.chart.timeScale(),w=A.getVisibleLogicalRange();E('mcRange')(P,w.from-60,w.to-60);await T.wait(600);const v0=A.getVisibleLogicalRange(),b0=P.bars[Math.round(v0.from)];
      // zoom and pan: no read of today
      old();let r0=reads;rl.length=0;for(let k=0;k<6;k++){const l=A.getVisibleLogicalRange();A.setVisibleLogicalRange({from:l.from-5,to:l.to+(k%2?5:-5)});await T.wait(60);}await T.wait(500);if(E('mcFreshen').n!==undefined&&reads-r0>2)o.bad.push(s+' '+tf+': '+(reads-r0)+' reads on zoom / pan: '+rl.join(', '));E('mcRange')(P,v0.from,v0.to);await T.wait(500);
      // a failed refresh keeps everything
      cut=0;fail=true;old();await window._mcFresh();await T.wait(300);if(lt()!==l0||P.bars.length<n0)o.bad.push(s+' '+tf+': a failed refresh changed the bars');fail=false;
      // the refresh: bars stay while it reads, then the new ones are there and the view has not moved
      slow=700;old();const pr=window._mcFresh();await T.wait(350);mid=P.cs.data().length;const pr2=window._mcFresh();if(mid<n0-1||P.busy)o.bad.push(s+' '+tf+': bars gone while reading ('+mid+' of '+n0+', busy '+P.busy+')');await pr;await pr2;slow=0;await calm();
      const v1=A.getVisibleLogicalRange(),b1=P.bars[Math.round(v1.from)];if(c&&!(lt()>l0))o.bad.push(s+' '+tf+': no newer bar after the refresh');if(Math.abs((b1||{}).time-(b0||{}).time)>0||Math.abs((v1.to-v1.from)-(v0.to-v0.from))>0.6)o.bad.push(s+' '+tf+': the view moved from '+JSON.stringify(v0)+' to '+JSON.stringify(v1));
      if(P.cmp&&!(cl()>c0))o.bad.push(s+' '+tf+': the compare line did not follow');
      r0=reads;await window._mcFresh();await T.wait(200);if(reads!==r0)o.bad.push(s+' '+tf+': read again at once');o.rows.push([s,tf,n0+' -> '+P.bars.length]);P.cmp='';E('mcDrawAll')();}
    // by hand, as the owner does it: 5m, away to 15m, back to 5m
    // first parked back (the size change keeps the place), then at the newest bar
    for(const park of [true,false]){cut=4;E('brMemo').clear();E('mcSetSym')('ES');await calm();E('mcSetSym')('NQ');await calm();E('mcSetTf')('5m');await calm();if(park){const l=P.chart.timeScale().getVisibleLogicalRange();P.userAt=Date.now();E('mcRange')(P,l.from-60,l.to-60);await T.wait(600);}const a0=lt();E('mcSetTf')('15m');await calm();cut=0;old();E('mcSetTf')('5m');await calm();cut=0;if(P.days[t]&&!(lt()>a0))o.bad.push('5m, 15m, 5m'+(park?' parked back':'')+': still ends at the first read');if(!park){const v=P.chart.timeScale().getVisibleLogicalRange();if(!(v.to>=P.bars.length-2))o.bad.push('5m, 15m, 5m: the newest bar is off screen '+JSON.stringify(v)+' of '+P.bars.length);}}
    for(const tf of ['10s','1m']){E('mcSetTf')(tf);await calm();const d=new Date(lt()*1000).toISOString().slice(0,10);o.rows.push(['opens on',tf,d]);let has=false;try{has=(await F('get_bars',{instrument:'NQ',timeframe:tf,session:'eth',entry_time:t+' 12:00',exit_time:null,pad_sessions:0})).bars.length>0;}catch(e){}if(has&&d!==t)o.bad.push(tf+' opens on '+d+', today is on file');}
  }finally{window._runCmd=F;P.cmp='';}o.n=o.rows.length;return o;};// the chart library's lone-series fault (12-24): must break without the guard (else the guard can go) and hold with it
T.libGuard=async function(){const run=async g=>{const d=document.createElement('div');d.style.cssText='position:fixed;left:0;top:0;width:500px;height:300px;z-index:99999';document.body.appendChild(d);const e0=window._errs.length;let c=LightweightCharts.createChart(d,{width:500,height:300});if(g)c=T.E('lwGuard')(c);const cs=c.addCandlestickSeries(),ln=c.addLineSeries();
  const mk=(n,col)=>Array.from({length:n},(_,i)=>Object.assign({time:1700000000+(400-n+i)*86400,open:10,high:12+i%3,low:9,close:11},col?{color:col}:{}));const V=()=>{const v=c.timeScale().getVisibleLogicalRange();return Math.round(v.from)+'-'+Math.round(v.to);};
  cs.setData(mk(60));c.timeScale().setVisibleLogicalRange({from:20,to:50});await T.wait(150);const v0=V();cs.setData(mk(60,'#f0f'));await T.wait(100);const v1=V();ln.setData(mk(60).map(b=>({time:b.time,value:b.close})));cs.setData(mk(400));await T.wait(250);const k=Object.keys(cs).find(k=>cs[k]&&typeof cs[k].zn==='function'),R=cs[k].zn().ne();const o={bars:R.length,last:R[R.length-1].ee,v0:v0,v1:v1,err:window._errs.length-e0};c.remove();d.remove();return o;};
  const a=await run(false),b=await run(true),o={bad:[],n:2,a:a,b:b};if(a.last===399)o.note='the library no longer breaks without the guard';window._errs.splice(window._errs.length-a.err-b.err,a.err);
  if(b.last!==399||b.err)o.bad.push('guard: last bar at place '+b.last+' of 399, errors '+b.err);if(b.v0!==b.v1)o.bad.push('guard: view '+b.v0+' -> '+b.v1);return o;};})();
// every script of the page file must parse (12-24: a doubled name stopped the whole page and no Python test saw it)
T.parse=async function(){const h=await fetch('/index.html').then(r=>r.text()),o={bad:[],n:0};for(const m of h.matchAll(/<script(?![^>]*src)([^>]*)>([\s\S]*?)<\/script>/g)){if(/type="(?!text\/javascript)/.test(m[1]))continue;o.n++;try{new Function(m[2]);}catch(e){o.bad.push('script at line '+h.slice(0,m.index).split('\n').length+': '+e.message);}}return o;};

// the watchlist's last price is the newest bar on file, its change is against the regular close of the trading day before; and it moves on
T.wlStep=async function(){const L0=window._elLocal;window._elLocal=true;try{T.E('brMemo').clear();T.E('MC').wlq={};T.E('MC').wlBusy=false;if(T.E('mcRlCur')()==='wl')T.E('mcWl')();return await T.wlStep0();}finally{window._elLocal=L0;}};   // the owner's page has the PC store: only then the list reads 10s bars
T.wlStep0=async function(){const E=T.E,bad=[],rows=[],F=window._runCmd;await T.laySweep(['1']);const P=()=>E('MC.P')[E('MC.act')];if(E('mcRlCur')()!=='wl'){E('mcRlSet')('wl');}
  const all=()=>Object.keys(E('BR_SYMS')),wait=async(f,ms)=>{const t=Date.now();while(Date.now()-t<ms&&!f())await T.wait(200);return f();};
  await wait(()=>all().every(k=>(E('MC').wlq||{})[k]),40000);await T.wait(600);
  const ask=async(i,tf,s,pad,d)=>{const r=await F('get_bars',{instrument:i,timeframe:tf,session:s,entry_time:d+' 12:00',exit_time:null,pad_sessions:pad},60000).catch(e=>null);return (r&&r.bars)||[];};
  const chk=async k=>{const M=E('BR_SYMS')[k],q=E('MC').wlq[k];if(!q||q.last==null){bad.push(k+': no price');return;}
    const day=q.t.slice(0,10),B=await ask(M[0],'5m',M[1]?'rth':'eth',5,day);let n=B[B.length-1];if(!n){bad.push(k+': no bars of '+day);return;}
    if(M[2]){const S=await ask(M[0],'10s','eth',0,E('etToday')()),e=S[S.length-1];if(e&&e.t>n.t)n=e;}
    const ev=!M[1]&&+q.t.slice(11,13)>=18,td=ev?E('addDay')(day,1):day,R=B.filter(b=>{const h=b.t.slice(11,16);return h>='09:30'&&h<'16:00'&&b.t.slice(0,10)<td;}),pv=R[R.length-1];
    if(!q.t.startsWith(String(n.t).slice(0,16))||Math.abs(q.last-n.c)>0.011)bad.push(k+': shows '+q.last+' of '+q.t+', file '+n.c+' of '+n.t);
    if(!pv||Math.abs(q.prev-pv.c)>0.011)bad.push(k+': close before '+q.prev+', file '+(pv?pv.c+' of '+pv.t:'none'));
    const b=E('MC').ov.querySelector('[data-mcwlsym="'+k+'"]').textContent;if(b.indexOf(q.last.toFixed(2))<0)bad.push(k+': row '+b);rows.push(k+' '+b.replace(k,'')+' '+q.t.slice(5,16)+' before '+q.prev);};
  for(const k of all())await chk(k);
  E('mcSetSym')('ES');await T.wait(300);await T.ready(60000);await T.wait(800);const q=E('MC').wlq.ES,det=E('MC').ov.querySelector('[data-mcrldet]').textContent;
  if(det.indexOf('Last bar'+E('mcWlT')(q.t))<0||det.indexOf(q.last.toFixed(2))<0)bad.push('box: '+det.slice(0,160));
  // newer bars: first cut by two hours, then all of them on coming back to the tab
  try{let cut=true;const D=E('etToday')(),h=q.t.slice(0,10)===D?q.t.slice(11,13):null;if(h&&+h>2){const lim=D+' '+String(+h-2).padStart(2,'0');window._runCmd=async(a,p,x)=>{const r=await F(a,p,x);return cut&&a==='get_bars'&&r&&r.bars?Object.assign({},r,{bars:r.bars.filter(b=>b.t<lim)}):r;};
    E('brMemo').clear();E('MC').wlq={};E('MC').wlBusy=false;E('mcSetSym')('NQ');await T.wait(300);await T.ready(60000);E('mcWl')();await wait(()=>all().every(k=>E('MC').wlq[k]),40000);const a=E('MC').wlq.ES;if(!(a.t<lim))bad.push('cut list shows '+a.t);
    cut=false;E('brAt').clear();await window._mcFresh();await wait(()=>E('MC').wlq.ES.t===q.t,8000);const b=E('MC').wlq.ES;if(b.t!==q.t)bad.push('back on the tab: list still at '+b.t);rows.push('ES '+a.t.slice(5,16)+' -> '+b.t.slice(5,16));
    let n=0,at=Date.now(),L=[];window._runCmd=(a,p,x)=>{n++;at=Date.now();L.push(p.instrument+' '+p.timeframe);return F(a,p,x);};await wait(()=>Date.now()-at>2000,20000);rows.push('list went on with '+L.join(', '));n=0;L=[];E('mcRange')(P(),P().bars.length-40,P().bars.length+3);await T.wait(700);E('mcRange')(P(),P().bars.length-60,P().bars.length+3);await T.wait(900);if(n)bad.push(n+' reads on a zoom: '+L.join(', '));}else rows.push('no bars of today: refresh not tried');}finally{window._runCmd=F;E('brMemo').clear();}
  return {bad:bad,rows:rows,n:rows.length};};

// a synced crosshair never stands on another time than the mouse's: out of view = none, scrolled into view = there on its bar
T.xhView=async function(){const E=T.E,a=await T.xhView0();await T.laySweep(['3']);E('mcAct')(0);const on=!!E('MC.cfg').ind.rsi;if(!on){E('mcInd')('rsi');await T.wait(800);}
  const b=await T.xhView0(true);if(!on&&E('MC.cfg').ind.rsi){E('mcInd')('rsi');await T.wait(300);}return {bad:a.bad.concat(b.bad.map(x=>'with RSI: '+x)),n:a.n+b.n,subs:b.subs};};
T.xhView0=async function(rsi){const E=T.E,o={bad:[],n:0};if(E('mcRlCur')())E('mcRlSet')('');await T.laySweep(['3']);const V=()=>E('mcVis')(),sy=E('MC.cfg.sync.xh');E('MC.cfg').sync.xh=true;const tf=['30m','3m','1m'];
  for(let i=0;i<3;i++){E('mcAct')(i);await T.wait(150);E('mcSetSym')('ES');await T.ready(60000);E('mcSetTf')(tf[i]);await T.wait(300);await T.ready(60000);}E('mcAct')(0);await T.wait(400);
  const P=V()[0],seen=new Map(),off=[];V().slice(1).forEach(Q=>{const C=Q.chart,s=C.setCrosshairPosition,c=C.clearCrosshairPosition;C.setCrosshairPosition=function(v,t,S){seen.set(Q,t);return s.apply(C,arguments);};C.clearCrosshairPosition=function(){seen.set(Q,null);return c.apply(C,arguments);};off.push(()=>{C.setCrosshairPosition=s;C.clearCrosshairPosition=c;});});   // the library sends no event for a placed crosshair: the calls are watched
  const iso=t=>t==null?'none':new Date(t*1000).toISOString().slice(5,16);
  try{const B=P.bars,V0=Q=>{const r=Q.chart.timeScale().getVisibleLogicalRange(),b=Q.bars;return [b[Math.max(0,Math.ceil(r.from))].time,b[Math.min(b.length-1,Math.floor(r.to))].time];};
    for(const back of [120,60,30,10,2]){const i=B.length-1-back,t=B[i].time;seen.clear();E('mcXhMove')(P,{time:t,point:{x:50,y:200}});await T.wait(250);
      V().slice(1).forEach(Q=>{o.n++;const [a,z]=V0(Q),s=seen.get(Q),q=Q.xhS&&Q.xhS.t,inn=q!=null&&q>=a&&q<=z;if(inn&&s!==q)o.bad.push(Q.tf+' mouse at '+iso(t)+': line at '+iso(s)+', should be '+iso(q));if(!inn&&s!=null)o.bad.push(Q.tf+' mouse at '+iso(t)+' is out of view ('+iso(a)+' to '+iso(z)+'), line drawn at '+iso(s));});}
    if(rsi){const i=B.length-3,t=B[i].time;E('mcXhMove')(P,{time:t,point:{x:50,y:200}});await T.wait(300);o.subs=0;V().slice(1).forEach(Q=>{if(!Q.sub||!Q.sub.length){o.bad.push(Q.tf+': no RSI pane');return;}const q=Q.xhS&&Q.xhS.t,v=((Q.oscAt||{})[q]||{}).rsi,tx=Q.sub[0].ro.textContent;o.subs++;if(!v||tx.indexOf((+v[0]).toFixed(2))<0)o.bad.push(Q.tf+' RSI readout "'+tx+'", bar has '+(v&&v[0]));});}
    // out of view, then scrolled there
    const Q=V()[1],lo=Q.chart.timeScale().getVisibleLogicalRange(),w=lo.to-lo.from,k=Math.max(0,Math.round(lo.from-w*0.6)),t=Q.bars[k].time;let i=B.length-1;while(i>0&&B[i].time>t)i--;E('mcXhMove')(P,{time:B[i].time,point:{x:50,y:200}});await T.wait(250);const q=Q.xhS&&Q.xhS.t,s0=seen.get(Q);
    const j=Q.bars.findIndex(b=>b.time===q);Q.chart.timeScale().setVisibleLogicalRange({from:j-w/2,to:j+w/2});await T.wait(400);o.n++;if(s0!=null||seen.get(Q)!==q)o.bad.push('scrolled into view: before '+iso(s0)+', after '+iso(seen.get(Q))+', want '+iso(q));
    E('mcXhMove')(P,null);await T.wait(200);if(V().slice(1).some(Q=>seen.get(Q)!=null))o.bad.push('the mouse left, a line stayed');
  }finally{off.forEach(f=>f());E('MC.cfg').sync.xh=sy;}if(o.n<11)o.bad.push('only '+o.n+' checks');return o;};

// replay: the picked bar is the last one on show, a step adds exactly one; a day chart beside an intraday replay holds every day that has ended
T.replayDays=async function(syms){syms=syms||['MES','MNQ','QQQ'];const E=T.E,o={bad:[],rows:[],n:0},iso=t=>t==null?null:new Date(t*1000).toISOString().slice(0,16);if(E('mcRlCur')())E('mcRlSet')('');await T.laySweep(['2']);const V=()=>E('mcVis')();
  const load=async(i,s,tf)=>{E('mcAct')(i);await T.wait(100);E('mcSetSym')(s);await T.ready(60000);E('mcSetTf')(tf);await T.wait(400);await T.ready(60000);await T.wait(300);};const last=P=>P.bars[P.bars.length-1].time;
  try{for(const [s,tf] of [['NQ','D'],['RTY','D'],['QQQ','D'],['NQ','4h'],['ES','5m'],['NQ','W'],['ES','M']]){await load(0,s,tf);const P=V()[0],k=P.bars.length-10,t=P.bars[k].time,t2=P.bars[k+1].time;E('mcRStart')(P,k);await T.wait(400);const a=last(P);E('mcRStep')(1);await T.wait(250);const b=last(P);E('mcRStep')(-1);await T.wait(250);const c=last(P);o.n++;
      if(a!==t||b!==t2||c!==t)o.bad.push(s+' '+tf+': picked '+iso(t)+', shows '+iso(a)+', step on '+iso(b)+' (want '+iso(t2)+'), step back '+iso(c));o.rows.push(s+' '+tf+' '+iso(a));E('mcRStop')(true);await T.wait(400);await T.ready(60000);}
    // picked by date on day and week charts: a normal day, a Friday, a half day (MANAGER 12-24)
    for(const s of syms)for(const tf of ['D','W']){await load(0,s,tf);const P=V()[0];for(const d of ['2026-12-16','2026-12-18','2026-11-27','2026-12-24']){let k=-1;P.bars.forEach((b,i)=>{if(iso(b.time).slice(0,10)<=d)k=i;});const t=P.bars[k].time;if(tf==='D'&&iso(t).slice(0,10)!==d){o.rows.push(s+' D '+d+': no such bar on file');continue;}
        const full=[P.bars[k].close,P.bars[k].volume].join();E('mcRStart')(P,k);await T.wait(300);const x=P.bars[P.bars.length-1];o.n++;if(x.time!==t||[x.close,x.volume].join()!==full)o.bad.push(s+' '+tf+' '+d+': shows '+iso(x.time)+' '+x.close+', the bar is '+iso(t)+' '+full);E('mcRStop')(true);await T.wait(300);await T.ready(60000);}}
    // months of 28, 30 and 31 days hold exactly their own days
    for(const s of ['MES','QQQ']){await load(0,s,'M');const P=V()[0];for(const m of ['2026-02','2026-04','2026-10']){const k=P.bars.findIndex(b=>iso(b.time).slice(0,7)===m);if(k<0){o.bad.push(s+' M: no '+m);continue;}const f=[P.bars[k].time,P.bars[k].close,P.bars[k].volume].join();E('mcRStart')(P,k);await T.wait(300);const x=P.bars[P.bars.length-1];o.n++;
        if([x.time,x.close,x.volume].join()!==f)o.bad.push(s+' M '+m+': shows '+iso(x.time)+' '+x.close+', the month is '+f);const nx=P.all[k+1];E('mcRStep')(1);await T.wait(250);const y=P.bars[P.bars.length-1];o.n++;if(nx&&(y.time!==nx.time||y.close!==nx.close))o.bad.push(s+' M '+m+' step: '+iso(y.time)+' '+y.close+', want '+iso(nx.time)+' '+nx.close);E('mcRStop')(true);await T.wait(300);await T.ready(60000);}}
    // 5m lead at a set time, day and week chart beside it: a day is there from the minute it has ended, never before
    for(const s of syms)for(const tf of ['D','W']){await load(1,s,'D');await load(0,s,'5m');const st=s==='QQQ';await load(1,s,tf);E('mcAct')(0);
      for(const [d,pd,h0,h1] of st?[['2026-12-16','2026-12-15','15:55','16:00'],['2026-12-18','2026-12-17','15:55','16:00']]:[['2026-12-16','2026-12-15','16:55','17:00'],['2026-12-18','2026-12-17','16:55','17:00'],['2026-12-24','2026-12-23','13:10','13:15']]){const P=V()[0],D=V()[1];if(iso(last(P)).slice(0,10)<d){o.rows.push(s+' '+tf+' '+d+': no 5m bars on file');continue;}
        // what the day chart's rows say
        const byD={};D.M.forEach(b=>{const q=String(b.t).slice(0,10);byD[q]=+b.c;});
        for(const [h,w] of [[h0,pd],[h1,d]]){const t=Date.parse(d+'T'+h+':00Z')/1000,k=P.bars.length-5;E('mcRStart')(P,k);E('MC.R').T=t;E('mcRApply')('first');await T.wait(350);await T.ready(60000);const L=D.bars[D.bars.length-1],dayRows=D.rowSec>=86400;o.n++;
          if(!L){o.bad.push(s+' '+tf+' '+d+' '+h+': empty');}else if(dayRows){if(Math.abs(L.close-byD[w])>0.011)o.bad.push(s+' '+tf+' beside 5m at '+d+' '+h+': close '+L.close+', want '+byD[w]+' ('+w+')');}
          else{const rs=D.rowSec,z=D.M.filter(b=>Date.parse(String(b.t).slice(0,16).replace(' ','T')+':00Z')/1000+rs<=t).pop();if(Math.abs(L.close-(+z.c))>0.011)o.bad.push(s+' '+tf+' beside 5m at '+d+' '+h+': close '+L.close+', last closed row '+z.t+' '+z.c);}
          o.rows.push(s+' '+tf+' '+d.slice(5)+' '+h+' '+(L&&L.close));E('mcRStop')(true);await T.wait(300);await T.ready(60000);}}}
  }finally{if(E('MC.R').on)E('mcRStop')(true);await T.ready(60000);}return o;};

// alerts: a crossing in any bar of a batch is told once, with its own time; another bar size, a step back or no crossing tells nothing (12-24)
T.alertBatch=async function(){const E=T.E,o={bad:[],n:0},MC=E('MC'),P=T.P(),m=E('mcMk')(P),real=P.bars,sig=P.alSig,seen=MC.alSeen,ial=MC.cfg.ial,tf=P.tf;const box=()=>E('MC.ov').querySelector('[data-mctoast]');
  const lg=E('mcRlLog')().slice();const N=20,t0=real[real.length-1].time-86400*3,c0=Math.round(real[real.length-1].close);
  // flat bars at c0, range +-1; over(i) moves bar i
  const mk=mv=>Array.from({length:N},(_,i)=>{const b={time:t0+i*60,open:c0,high:c0+1,low:c0-1,close:c0};return Object.assign(b,mv[i]||{});});
  const go=async(name,mv,cut,v,want,opt)=>{opt=opt||{};const d={t:'hline',alert:1,p:[{t:t0,v:v}]};E('mcAddD')(P,d);E('mcDSel')(null);await T.wait(60);MC.alSeen={};P.alSig=null;const B=mk(mv);box().innerHTML='';const L0=E('mcRlLog')().length;
    P.bars=opt.first||B.slice(0,cut);E('mcAlerts')(P);if(opt.tf)P.tf=opt.tf;P.bars=opt.then||B;E('mcAlerts')(P);E('mcAlerts')(P);P.tf=tf;const L=E('mcRlLog')(),n=L.length-L0,t=box().children.length;o.n++;
    if(n!==want.n||t!==want.n)o.bad.push(name+': '+n+' in the log, '+t+' on screen, want '+want.n);else if(want.n&&(L[0].bt!==E('mcDt')(P,t0+want.i*60)||!!L[0].up!==want.up))o.bad.push(name+': told '+L[0].bt+(L[0].up?' up':' down')+', want bar '+want.i);
    P.bars=real;const a=E('mcDGet')(m),i=a.findIndex(q=>q.id===d.id);if(i>=0)a.splice(i,1);E('mcDSave')(m);};
  const up=(a,b)=>{const r={};for(let i=a;i<b;i++)r[i]={open:c0+10,high:c0+11,low:c0+9,close:c0+10};return r;};
  try{MC.cfg.ial=[];
    await go('crossed in the first of five new bars and stayed',up(15,20),15,c0+5,{n:1,i:15,up:true});
    await go('up and back inside the batch',up(16,18),14,c0+5,{n:1,i:16,up:true});
    await go('a wick in the middle',{17:{high:c0+6}},14,c0+5,{n:1,i:17,up:true});
    await go('downward in the middle',{16:{low:c0-9,close:c0-8,open:c0},17:{open:c0-8,high:c0-7,low:c0-9,close:c0-8},18:{open:c0-8,high:c0-7,low:c0-9,close:c0-8},19:{open:c0-8,high:c0-7,low:c0-9,close:c0-8}},15,c0-5,{n:1,i:16,up:false});
    await go('one new bar',up(19,20),19,c0+5,{n:1,i:19,up:true});
    await go('the forming bar grows through it',up(19,20),0,c0+5,{n:1,i:19,up:true},{first:mk({})});
    await go('no crossing',{},14,c0+5,{n:0});
    await go('crossed before the last look',up(10,20),14,c0+5,{n:0});
    await go('another bar size',up(19,20),19,c0+5,{n:0},{tf:tf==='5m'?'15m':'5m'});
    await go('a step back',up(15,20),20,c0+5,{n:0},{then:mk(up(15,20)).slice(0,16)});
    // a study alert in the middle of a batch
    box().innerHTML='';MC.alSeen={};P.alSig=null;MC.cfg.ial=[{id:'t1',sym:P.sym,tf:P.tf,src:'close',k:'close',op:'gt',tgt:'val',v:c0+5,on:true}];const B=mk(up(16,18));P.bars=B.slice(0,14);E('mcAlerts')(P);P.bars=B;E('mcAlerts')(P);o.n++;if(MC.cfg.ial[0].n!==1)o.bad.push('study alert in the middle of a batch: fired '+(MC.cfg.ial[0].n||0));
    // review 12-24: many crossings in one batch = one note, the newest; a past day read on tells nothing; the same crossing on another bar size once
    {box().innerHTML='';MC.alSeen={};P.alSig=null;MC.cfg.ial=[{id:'t2',sym:P.sym,tf:P.tf,src:'close',k:'close',op:'cross',tgt:'val',v:c0+5,on:true}];const C=mk(Object.assign({},up(8,10),up(12,14),up(16,18)));P.bars=C.slice(0,6);E('mcAlerts')(P);P.bars=C;E('mcAlerts')(P);o.n++;const x=box();if(x.children.length!==1||x.innerText.indexOf(E('mcDt')(P,t0+18*60))<0)o.bad.push('six study crossings at once: '+x.children.length+' notes, '+x.innerText.slice(0,80));MC.cfg.ial=[];}
    {const j=P.jumped,h=P.hiEnd;P.jumped=true;P.hiEnd=false;try{await go('a past day read on',up(15,20),14,c0+5,{n:0});}finally{P.jumped=j;P.hiEnd=h;}}
    const M0=P.M,rs0=P.rowSec;
    {const v=c0+5.25,d={t:'hline',alert:1,p:[{t:t0,v:v}]};E('mcAddD')(P,d);E('mcDSel')(null);await T.wait(60);const L0=E('mcRlLog')().length,n0=Date.now,B2=mk(up(12,20)),five=[0,5,10,15].map(i=>({time:t0+i*60,open:B2[i].open,high:Math.max(...B2.slice(i,i+5).map(b=>b.high)),low:Math.min(...B2.slice(i,i+5).map(b=>b.low)),close:B2[i+4].close}));
      try{MC.alSeen={};P.alSig=null;P.tf='5m';P.bars=five.slice(0,2);E('mcAlerts')(P);P.bars=five;P.M=[{t:new Date((t0+N*60-60)*1000).toISOString().slice(0,19).replace('T',' ')}];P.rowSec=60;E('mcAlerts')(P);const a=E('mcRlLog')().length-L0;Date.now=()=>n0()+1800000;P.alSig=null;P.tf='1m';P.bars=B2.slice(0,8);E('mcAlerts')(P);P.bars=B2;E('mcAlerts')(P);const b=E('mcRlLog')().length-L0;o.n++;if(a!==1||b!==1)o.bad.push('5m told '+a+', the 1m chart half an hour later '+(b-a)+' more (want 1, 0)');}
      finally{Date.now=n0;P.M=M0;P.rowSec=rs0;P.tf=tf;P.bars=real;const a=E('mcDGet')(m),i=a.findIndex(q=>q.id===d.id);if(i>=0)a.splice(i,1);E('mcDSave')(m);}}
    {const two=async(name,f,want)=>{const v=c0+5.5+o.n/100,d={t:'hline',alert:1,p:[{t:t0,v:v}]};E('mcAddD')(P,d);E('mcDSel')(null);await T.wait(60);MC.alSeen={};P.alSig=null;const n0=Date.now;let add=0;Date.now=()=>n0()+add;const L0=E('mcRlLog')().length,look=(tf,B,end,min)=>{add=min*60000;P.tf=tf;P.M=[{t:new Date((end-60)*1000).toISOString().slice(0,19).replace('T',' ')}];P.rowSec=60;P.bars=B;E('mcAlerts')(P);return E('mcRlLog')().length-L0;};
        try{o.n++;const g=f(look,v);if(g.join()!==want.join())o.bad.push(name+': notes '+g.join()+', want '+want.join());}finally{Date.now=n0;P.M=M0;P.rowSec=rs0;P.tf=tf;P.bars=real;const a=E('mcDGet')(m),i=a.findIndex(q=>q.id===d.id);if(i>=0)a.splice(i,1);E('mcDSave')(m);}};
      const D0=Math.floor(t0/604800)*604800+4*86400,bar=(t,h,c)=>({time:t,open:c0,high:h,low:c0-1,close:c}),hi=c0+9;   // D0: a Monday
      await two('a week told on Monday, a 5m crossing on Tuesday',(look,v)=>{const w0=bar(D0-604800,c0+1,c0),tu=D0+86400+36000;look('W',[w0,bar(D0,c0+1,c0)],D0+34000,0);const a=look('W',[w0,bar(D0,hi,hi-1)],D0+36000,1);P.alSig=null;look('5m',[bar(tu-600,c0+1,c0),bar(tu-300,c0+1,c0)],tu,1440);const b=look('5m',[bar(tu-600,c0+1,c0),bar(tu-300,c0+1,c0),bar(tu,hi,hi-1)],tu+300,1445);return [a,b];},[1,2]);
      await two('5m told it, the day chart catches up later',(look,v)=>{const dd=[bar(D0-86400,c0+1,c0),bar(D0,c0+1,c0)],k1=D0+34800;look('D',dd,k1,0);const s=P.alSig;P.alSig=null;look('5m',[bar(k1,c0+1,c0),bar(k1+300,c0+1,c0)],k1+600,20);const a=look('5m',[bar(k1,c0+1,c0),bar(k1+300,c0+1,c0),bar(k1+600,hi,hi-1)],k1+900,25);P.alSig=s;const b=look('D',[dd[0],bar(D0,hi,hi-1)],k1+4000,80);return [a,b];},[1,1]);}
  }finally{P.bars=real;P.tf=tf;P.alSig=sig;MC.alSeen=seen;MC.cfg.ial=ial;box().innerHTML='';const L=E('mcRlLog')();L.length=0;lg.forEach(x=>L.push(x));E('mcRlLogSv')();E('mcSave')();E('mcDrawAll')();}return o;};

// synced crosshair between markets that do not trade the same days / hours (RTY ends 12/18, QQQ has no night): every mouse bar of seven NQ sizes
// against eight charts, judged by a plain search of its own: never a bar of an older day, always one when the chart has a bar inside the mouse bar
T.xhOther=async function(){const E=T.E,o={bad:[],n:0,none:0,hit:0},iso=t=>new Date(t*1000).toISOString().slice(0,16);if(E('mcRlCur')())E('mcRlSet')('');await T.laySweep(['16']);const sy=E('MC.cfg').sync.sym,V=()=>E('mcVis')(),TF=E('TFMIN');E('MC.cfg').sync.sym=false;
  const want=[['NQ','1m'],['NQ','5m'],['NQ','15m'],['NQ','1h'],['NQ','D'],['NQ','W'],['NQ','M'],['RTY','1m'],['RTY','5m'],['RTY','1h'],['RTY','D'],['QQQ','5m'],['QQQ','1h'],['QQQ','D'],['RTY','W'],['QQQ','W']];
  try{for(let i=0;i<16;i++){E('mcAct')(i);if(V()[i].sym!==want[i][0]){E('mcSetSym')(want[i][0]);await T.ready(60000);}if(V()[i].tf!==want[i][1]){E('mcSetTf')(want[i][1]);await T.wait(60);await T.ready(60000);}}await T.wait(500);
    const day=t=>Math.floor(t/86400),end=(P,i)=>{const n=TF[P.tf],t=P.bars[i].time;if(n>=43200){const x=new Date(t*1000);return Date.UTC(x.getUTCFullYear(),x.getUTCMonth()+1,1)/1000;}return t+n*60;};const seenBad={};
    for(let a=0;a<7;a++){const P=V()[a],B=P.bars,N=B.length,step=Math.max(1,Math.floor(N/160));for(let i=N-1;i>0;i-=(i>N-60?1:step)){const t0=B[i].time,t1=end(P,i),nP=TF[P.tf];
        E('mcXhMove')(P,{time:t0,point:{x:40,y:60}});
        for(let b=7;b<16;b++){const Q=V()[b],nQ=TF[Q.tf],q=Q.xhS&&Q.xhS.t,C=Q.bars;o.n++;if(!C.length||t1<=C[0].time)continue;
          // futures: 18:00 and later belongs to the next day's bar
          const td=nQ>=1440&&nP<1440&&Q.src.td&&Q.src.td()&&t0%86400>=64800?t0+86400:t0;let why='';
          if(q!=null){o.hit++;const j=C.findIndex(x=>x.time===q),e=end(Q,j);const over=q<=td&&td<e||q>=t0&&q<t1;const near=nP<1440&&nQ<=nP&&q<=t0&&t0-e<=900+60&&day(q)>=day(t0)-1;if(!over&&!near)why='line on '+iso(q);}
          else{o.none++;let inside=null;for(let j=C.length-1;j>=0&&C[j].time>=t0-86400*32;j--){const x=C[j].time;if(nQ<=nP?(x>=t0&&x<t1):(x<=td&&td<end(Q,j))){inside=x;break;}}if(inside!=null)why='no line, but it has '+iso(inside);}
          if(why){const k=P.tf+' > '+Q.sym+' '+Q.tf;seenBad[k]=(seenBad[k]||0)+1;if(seenBad[k]<=2)o.bad.push('mouse NQ '+P.tf+' '+iso(t0)+', '+Q.sym+' '+Q.tf+': '+why);}}}
      await T.wait(0);}
    E('mcXhMove')(V()[0],null);o.count=seenBad;
  }finally{E('MC.cfg').sync.sym=sy;}if(o.n<5000)o.bad.push('only '+o.n+' checks');return o;};
// the Compare line: in bar replay it holds only what had closed by then, and it covers every day the chart shows. The yardstick is a chart of the
// compared market itself, same size, same replay
T.cmpStep=async function(part){part=part||'rda';const E=T.E,o={bad:[],rows:[],n:0},iso=x=>new Date(x*1000).toISOString().slice(5,16),F=window._runCmd;let reads=0;if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}if(E('mcRlCur')())E('mcRlSet')('');
  await T.laySweep(['3']);const Y=E('MC.cfg').sync,s0=Object.assign({},Y);['sym','tf','time','range'].forEach(k=>{Y[k]=false;});const V=()=>E('mcVis')(),idle=async()=>{await T.ready(60000);for(let k=0;k<150&&V().some(P=>P.busy||P.pend||P.jumpD||(P.cmp&&(!P.cmpB||P.cmpZ&&P.cmpZ.busy)));k++)await T.wait(100);await T.wait(400);};
  const put=async(i,s,tf,c)=>{E('mcAct')(i);await T.wait(60);const P=V()[i];if(P.jumped){E('mcNav')(P,'x');await T.wait(200);await idle();}if(P.cmp&&P.cmp!==c)E('mcCmpSet')('');if(P.sym!==s){E('mcSetSym')(s);await T.wait(100);await T.ready(60000);}if(P.tf!==tf){E('mcSetTf')(tf);await T.wait(100);await T.ready(60000);}if(c&&P.cmp!==c)E('mcCmpSet')(c);};
  const line=P=>(P.cmpS?P.cmpS.data():[]).filter(x=>x.value!=null);
  try{window._runCmd=(a,p,x)=>{if(a==='get_bars')reads++;return F(a,p,x);};
    if(part.indexOf('r')>=0)for(const [s,c,lead,tf] of [['ES','NQ','1m','5m'],['ES','NQ','1m','1h'],['ES','NQ','5m','D'],['ES','NQ','5m','W'],['NQ','QQQ','5m','1h']]){await put(0,s,lead,'');await put(1,s,tf,c);await put(2,c,tf,'');await idle();E('mcAct')(0);await T.wait(60);
      const P0=V()[0],P=V()[1],Q=V()[2];let j=P0.bars.length-1;while(j>60&&P0.bars[j].time%86400!==11*3600)j--;Y.time=true;E('mcRStart')(P0,j);await T.wait(400);if(Q.rT==null||P.rT==null)o.bad.push('the chart beside it is not in replay');   // another market follows only with Time sync on
     let w=0;const e=[];
      for(let k=0;k<14;k++){E('mcRStep')(1);await T.wait(60);const L=line(P),M=new Map(Q.bars.map(b=>[b.time,b.close])),lq=Q.bars[Q.bars.length-1];o.n++;const bad=L.filter(x=>M.has(x.time)?Math.abs(M.get(x.time)-x.value)>0.005:x.time>lq.time&&Math.abs(lq.close-x.value)>0.005);if(bad.length||!L.length){w++;if(e.length<2){const b=bad[bad.length-1];e.push(b?iso(b.time)+' line '+b.value+', '+c+' stood at '+(M.get(b.time)||lq.close)+' (clock '+iso(E('MC.R').T)+')':'no line');}}}
      E('mcRStop')(true);Y.time=false;await T.wait(300);await idle();o.rows.push('replay '+s+' '+tf+' with '+c+': '+w+' of 14 steps wrong');if(w)o.bad.push('replay '+s+' '+tf+' with '+c+': '+w+' of 14 steps wrong; '+e.join('; '));}
    // an old day, and scrolled back: the line is there on every day both markets have
    if(part.indexOf('d')>=0)for(const [s,c,tf,d,back] of [['ES','NQ','5m','2026-08-12',0],['MNQ','ES','1m','2026-11-10',0],['ES','NQ','1h',null,6],['ES','RTY','5m',null,3],['NQ','QQQ','15m',null,8]]){await put(0,s,tf,c);await idle();const P=V()[0];if(d){E('mcCentre')(P,Date.parse(d+'T11:00:00Z')/1000);await T.wait(300);await idle();}for(let k=0;k<back;k++){await E('mcMore')(P);await T.wait(150);await idle();}await T.wait(1200);await idle();
      const stk=c==='QQQ',end=c==='RTY'?'2026-12-18':'2099',use=P.bars.filter(b=>{const m=(b.time%86400)/60;return m>=600&&m<770&&E('dayOf')(b.time)<=end;}),L=new Set(line(P).map(x=>x.time)),no=use.filter(b=>!L.has(b.time)),dd=Array.from(new Set(no.map(b=>E('dayOf')(b.time))));o.n+=use.length;const r=s+' '+tf+' with '+c+(d?' on '+d:' scrolled back to '+iso(P.bars[0].time).slice(0,5))+': '+no.length+' of '+use.length+' bars without a line';o.rows.push(r);
      if(!use.length||no.length>use.length*0.02+(stk?0:0)&&dd.some(x=>x!=='2026-11-26'))o.bad.push(r+' ('+dd.slice(0,3).join()+' .. '+dd.slice(-1)+')');
      const r0=reads;await T.wait(1500);if(reads-r0>1)o.bad.push(r+'; still reading: '+(reads-r0)+' in 1.5 s');}
    // the ADJ button: the line stands on the same prices as a chart of that market, before and after, older days too
    if(part.indexOf('a')>=0){await put(0,'ES','1h','NQ');await put(1,'NQ','1h','');await idle();const A0=E('MC.cfg').adj;const same=async tag=>{for(let k=0;k<5;k++){await E('mcMore')(V()[0]);await T.wait(120);await idle();}for(let k=0;k<9&&V()[1].bars[0].time>V()[0].bars[0].time;k++){await E('mcMore')(V()[1]);await T.wait(120);await idle();}await T.wait(800);await idle();const M=new Map(V()[1].bars.map(b=>[b.time,b.close])),L=line(V()[0]).filter(x=>M.has(x.time)),w=L.filter(x=>Math.abs(M.get(x.time)-x.value)>0.005);o.n+=L.length;o.rows.push('ADJ '+tag+': '+w.length+' of '+L.length+' bars off, from '+(L[0]&&iso(L[0].time)));if(w.length||L.length<200)o.bad.push('ADJ '+tag+': '+w.length+' of '+L.length+' bars off; '+(w[0]?iso(w[0].time)+' line '+w[0].value+', chart '+M.get(w[0].time):''));return L[0]&&L[0].value;};
      const a=await same('as it was');E('mcAdj')();await T.wait(500);const b=await same('switched');E('mcAdj')();await T.wait(500);await same('back');o.rows.push('oldest value '+a+' / '+b);if(E('MC.cfg').adj!==A0)E('MC.cfg').adj=A0;}
  }finally{window._runCmd=F;Object.assign(Y,s0);if(E('MC.R').on)E('mcRStop')(true);for(const P of V())if(P.cmp){E('mcAct')(P.i);E('mcCmpSet')('');}E('mcAct')(0);if(V()[0].jumped)E('mcNav')(V()[0],'x');await T.wait(300);await T.ready(60000);}
  return o;};
