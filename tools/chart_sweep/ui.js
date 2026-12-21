(function(){const E=T.E;const Q=s=>E('MC.ov').querySelector(s);
const act=()=>E('MC.P')[E('MC.act')];
const sig=P=>{const B=P.bars||[];return B.length?[B.length,B[0].time,B[0].close,B[B.length-1].time,B[B.length-1].close].join('|'):'0';};
const until=async(f,to)=>{const t0=Date.now();for(;;){let v=false;try{v=f();}catch(e){}if(v)return true;if(Date.now()-t0>(to||20000))return false;await T.wait(150);}};
// bottom bar: ETH/RTH (+ this / all), ADJ, %, log, auto, time zone. Each must act, be stored, and go back.
T.barSweep=async function(){const out={bad:[],ok:[]};const e0=window._errs.length;const bad=s=>out.bad.push(s),ok=s=>out.ok.push(s);
  let P=act();const tf=P.tf,sym=P.sym;
  // ETH / RTH
  {const s0=sig(P),eth0=!!P.eth;Q('[data-mceth]').click();await until(()=>!act().busy&&sig(act())!==s0,25000);await T.ready();P=act();
    if(!!P.eth===eth0)bad('ETH button did not switch the pane');else{const B=P.bars,inR=b=>{const d=new Date(b.time*1000);const m=d.getUTCHours()*60+d.getUTCMinutes();return m>=570&&m<960;};
      const intr=(E('TFMIN')[P.tf]||1)<1440;if(intr){const allR=B.every(inR);if(eth0&&!allR)bad('RTH pane holds bars outside 09:30-16:00: '+B.filter(b=>!inR(b)).length);if(!eth0&&allR)bad('ETH pane holds only 09:30-16:00 bars');}
      const c=T.cfg();if(!c||!!c.panes[E('MC.act')].eth===eth0)bad('ETH switch not stored ('+JSON.stringify(c&&c.panes[E('MC.act')].eth)+')');else ok('eth');
      if(Q('[data-mceth]').textContent.trim()!==(P.eth?'ETH':'RTH'))bad('ETH button label '+Q('[data-mceth]').textContent+' vs pane eth='+P.eth);}
    const s1=sig(P);Q('[data-mceth]').click();await until(()=>!act().busy&&sig(act())!==s1,25000);await T.ready();P=act();if(!!P.eth!==eth0)bad('ETH did not switch back');if(sig(P)!==s0)bad('ETH there and back changed the bars: '+s0+' -> '+sig(P));}
  // applies to: this chart / all charts
  {const et=Q('[data-mcethto]');const was=et.value;et.value=was==='all'?'one':'all';et.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(300);await T.ready();const c=T.cfg();
    if(!!c.ethAll!==(et.value==='all'))bad('session applies-to not stored');else ok('ethto');
    if(et.value==='all'){const es=E('mcVis')().map(p=>!!p.eth);if(es.some(x=>x!==es[0]))bad('All charts: panes differ in ETH/RTH '+es.join(','));}
    et.value=was;et.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(300);await T.ready();}
  // ADJ
  {P=act();const on0=E('baOn')(),s0=sig(P),fit0=P.bars.filter(b=>b.ba).length,snap0=P.bars.map(b=>[b.time,b.close,b.ba||0]);Q('[data-mcadj]').click();await T.wait(500);await T.ready();P=act();
    if(E('baOn')()===on0)bad('ADJ button did not switch');else{const c=T.cfg();if((c.adj!==false)===on0)bad('ADJ not stored');else ok('adj');
      if(on0){if(fit0&&sig(P)===s0&&snap0[0][2])bad('ADJ off: bars with a switch behind them did not change');if(P.bars.some(b=>b.ba))bad('ADJ off: bars still carry a shift');
        if(P.bars.length===snap0.length){let w=0;P.bars.forEach((b,k)=>{if(Math.abs(b.close-(snap0[k][1]-snap0[k][2]))>0.011&&!b.fx)w++;});out.adjOffMism=w;if(w>2)bad('ADJ off: '+w+' closes are not the adjusted close less its shift');}}
      else{out.adjOnShift=P.bars.filter(b=>b.ba).length;}}
    Q('[data-mcadj]').click();await T.wait(500);await T.ready();P=act();if(E('baOn')()!==on0)bad('ADJ did not switch back');if(sig(P)!==s0)bad('ADJ there and back changed the bars');if(P.bars.filter(b=>b.ba).length!==fit0)bad('ADJ there and back: shifted bars '+fit0+' -> '+P.bars.filter(b=>b.ba).length);out.adjShifted=fit0+'/'+P.bars.length;}
  // % / log / auto
  for(const k of ['pct','log']){P=act();const m0=P.chart.priceScale('right').options().mode;Q('[data-mcps="'+k+'"]').click();await T.wait(250);P=act();const m1=P.chart.priceScale('right').options().mode;
    if(P.ps!==k)bad(k+' scale: pane ps='+P.ps);if(m1===m0)bad(k+' scale: the price scale mode did not change ('+m1+')');const c=T.cfg();if(c.panes[E('MC.act')].ps!==k)bad(k+' scale not stored');else ok(k);
    Q('[data-mcps="'+k+'"]').click();await T.wait(250);P=act();if(P.ps)bad(k+' scale did not switch off');if(P.chart.priceScale('right').options().mode!==m0)bad(k+' scale off: mode not back');}
  {P=act();P.chart.priceScale('right').applyOptions({autoScale:false});Q('[data-mcps="auto"]').click();await T.wait(200);if(!P.chart.priceScale('right').options().autoScale)bad('auto did not turn auto-scale on');else ok('auto');}
  // time zone
  {const z=Q('[data-mctz]');const was=z.value;P=act();const t=P.bars[P.bars.length-1].time;const fmt=()=>{try{return String(P.chart.options().localization.timeFormatter(t));}catch(e){return 'ERR '+e.message;}};const seen={};
    for(const o of Array.from(z.options).map(o=>o.value)){z.value=o;z.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(200);const f=fmt();seen[o]=f;if(E('MC.cfg.tz')!==o)bad('tz '+o+' not applied');if(T.cfg().tz!==o)bad('tz '+o+' not stored');}
    const intr=(E('TFMIN')[P.tf]||1)<1440;if(intr){const u=Object.keys(seen).filter((k,i,a)=>a.findIndex(q=>seen[q]===seen[k])===i);if(u.length<5)bad('time zones give the same clock: '+JSON.stringify(seen));else ok('tz');}else ok('tz(daily)');
    z.value=was;z.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(200);out.tz=seen;}
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
// layouts: every one builds its panes and loads them; sync switches flip, are stored, and act
T.laySweep=async function(keys,opts){opts=opts||{};const out={bad:[],n:0,ms:{}};const e0=window._errs.length;const N=E('MC_N');
  for(const k of keys){const t0=Date.now();const b=Q('[data-mclay="'+k+'"]');if(!b){out.bad.push('no layout button '+k);continue;}b.click();const r=await T.ready(opts.to||90000);out.ms[k]=Date.now()-t0;out.n++;
    const V=E('mcVis')();if(V.length!==N[k])out.bad.push('layout '+k+': '+V.length+' panes, want '+N[k]);if(r==='TIMEOUT')out.bad.push('layout '+k+' did not finish loading: '+JSON.stringify(T.st().panes));
    const ph=E('mcPh')();if(ph){const tabs=Array.from(E('MC.ov').querySelectorAll('[data-mctab]'));if(N[k]>1&&tabs.length!==N[k])out.bad.push('layout '+k+' phone: '+tabs.length+' tabs, want '+N[k]);
      for(const tb of (N[k]>1?tabs.map(x=>x.getAttribute('data-mctab')):[])){const b2=E('MC.ov').querySelector('[data-mctab="'+tb+'"]');b2.click();await T.wait(350);await T.ready(60000);const Pq=E('MC.P')[+tb],rr=Pq.el.getBoundingClientRect();if(E('MC.act')!==+tb)out.bad.push('layout '+k+' phone: tab '+tb+' did not come up');if(rr.width<40||rr.height<40)out.bad.push('layout '+k+' phone: tab '+tb+' pane is '+Math.round(rr.width)+'x'+Math.round(rr.height));if(!(Pq.bars||[]).length&&!Pq.err)out.bad.push('layout '+k+' phone: tab '+tb+' empty');const shown=E('MC.P').filter(z=>z.el.style.display!=='none').length;if(shown!==1)out.bad.push('layout '+k+' phone: '+shown+' panes on show');}
      if(N[k]>1){E('MC.ov').querySelector('[data-mctab="0"]').click();await T.wait(300);}}
    V.forEach(P=>{if(ph&&P.i!==E('MC.act'))return;const r=P.el.getBoundingClientRect();if(r.width<40||r.height<40)out.bad.push('layout '+k+' pane '+P.i+' is '+Math.round(r.width)+'x'+Math.round(r.height));if(!P.chart)out.bad.push('layout '+k+' pane '+P.i+' has no chart');else if(!(P.bars||[]).length&&!P.err)out.bad.push('layout '+k+' pane '+P.i+' empty');});
    // no two panes overlap
    for(let i=0;i<V.length&&!ph;i++)for(let j=i+1;j<V.length;j++){const a=V[i].el.getBoundingClientRect(),c=V[j].el.getBoundingClientRect();if(Math.min(a.right,c.right)-Math.max(a.left,c.left)>3&&Math.min(a.bottom,c.bottom)-Math.max(a.top,c.top)>3)out.bad.push('layout '+k+': panes '+i+' and '+j+' overlap');}
    if(T.cfg().lay!==k)out.bad.push('layout '+k+' not stored');}
  if(window._errs.length>e0)out.bad.push('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
T.syncSweep=async function(){const out={bad:[],ok:[]};const e0=window._errs.length;const bad=s=>out.bad.push(s);const S=()=>E('MC.cfg.sync');const s0=JSON.parse(JSON.stringify(S()));
  const setS=async(k,v)=>{if(!!S()[k]!==v){Q('[data-mcsync="'+k+'"]').click();await T.wait(250);}if(!!S()[k]!==v)bad('sync '+k+' did not flip');if(!!T.cfg().sync[k]!==v)bad('sync '+k+' not stored');};
  const V=()=>E('mcVis')();if(V().length<2){bad('needs 2+ panes');return out;}
  for(const k of ['sym','tf','xh','time','range']){await setS(k,false);}
  // off: a change on one pane stays on that pane
  E('mcAct')(0);await T.wait(100);const sy0=V().map(p=>p.sym),tf0=V().map(p=>p.tf);
  const other=['ES','NQ','RTY','YM'].find(s=>s!==V()[0].sym);E('mcSetSym')(other);await T.ready(60000);if(V().slice(1).some((p,i)=>p.sym!==sy0[i+1]))bad('symbol sync off: other panes changed symbol');
  const otf=['5m','15m','1h'].find(t=>t!==V()[0].tf);E('mcSetTf')(otf);await T.ready(60000);if(V().slice(1).some((p,i)=>p.tf!==tf0[i+1]))bad('interval sync off: other panes changed interval');
  // on
  await setS('sym',true);const o2=['ES','NQ','RTY','YM'].find(s=>s!==V()[0].sym);E('mcSetSym')(o2);await T.ready(90000);if(V().some(p=>p.sym!==o2))bad('symbol sync on: panes '+V().map(p=>p.sym).join(','));else out.ok.push('sym');
  await setS('tf',true);const t2=['5m','15m','1h'].find(t=>t!==V()[0].tf);E('mcSetTf')(t2);await T.ready(90000);if(V().some(p=>p.tf!==t2))bad('interval sync on: panes '+V().map(p=>p.tf).join(','));else out.ok.push('tf');
  // time: scroll pane 0 back, the others follow to the same time
  await setS('time',true);{const P=V()[0];const B=P.bars,lr=P.lr,w=Math.round(lr.to-lr.from),to=Math.max(w+5,Math.round(lr.from-w*0.5));E('mcRange')(P,to-w,to);P.userAt=Date.now();await T.wait(200);E('mcTimeSync')(P);await T.wait(1500);await T.ready(60000);
    const tEnd=B[Math.min(B.length-1,Math.floor(P.lr.to))].time;const vis=V().slice(1).filter(Qp=>Qp.lr&&Qp.el.style.display!=='none').map(Qp=>{const b0=Qp.bars[Math.max(0,Math.floor(Qp.lr.from))],b1=Qp.bars[Math.max(0,Math.min(Qp.bars.length-1,Math.ceil(Qp.lr.to)))];return tEnd>=b0.time-1&&tEnd<=b1.time+(E('TFMIN')[Qp.tf]||1)*60;});out.timeVis=vis;
    if(vis.some(x=>!x))bad('time sync: the time at the right edge of pane 1 is not on show in panes '+vis.map((x,i)=>x?'':i+2).filter(Boolean).join(','));else out.ok.push('time');}
  // crosshair
  await setS('xh',true);{const P=V()[0];const r=P.el.getBoundingClientRect();const x=r.left+r.width*0.4,y=r.top+r.height*0.5;const tgt=P.el.querySelector('canvas')||P.el;
    ['pointermove','mousemove'].forEach(t=>{const ev=new MouseEvent(t,{bubbles:true,clientX:x,clientY:y});document.elementFromPoint(x,y)&&document.elementFromPoint(x,y).dispatchEvent(ev);});await T.wait(400);
    out.xh=V().map(p=>p.xhT||p.xh||null).length;out.ok.push('xh(flip+stored only)');}
  await setS('range',true);{const b=Q('[data-mcrng="5D"]')||Q('[data-mcrng]');if(b){b.click();await T.ready(90000);const tfs=V().map(p=>p.tf);out.rangeTf=tfs.join(',');const sp=V().filter(p=>p.lr&&p.el.style.display!=='none').map(p=>{const B=p.bars,lr=p.lr;return Math.round((B[Math.min(B.length-1,Math.floor(lr.to))].time-B[Math.max(0,Math.ceil(lr.from))].time)/86400);});out.rangeDays=sp;if(sp.some(d=>Math.abs(d-sp[0])>2))bad('date range sync: spans (days) '+sp.join(','));else out.ok.push('range');}}
  for(const k of Object.keys(s0))await setS(k,!!s0[k]);
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
// right rail: each panel opens, closes, is stored; Notes / Trades show their marks only while open
T.railSweep=async function(){const out={bad:[],ok:[]};const e0=window._errs.length;const bad=s=>out.bad.push(s);const cur=()=>E('mcRlCur')();const rl=()=>JSON.parse(localStorage.getItem('el_mc_rail')||'{}');
  if(cur()){Q('[data-mcrlb="'+cur()+'"]').click();await T.wait(400);}
  for(const k of ['wl','al','ot','nt','tr']){const b=Q('[data-mcrlb="'+k+'"]');if(!b){bad('no rail button '+k);continue;}b.click();await T.wait(500);if(cur()!==k){bad('rail '+k+' did not open (cur='+cur()+')');continue;}if(rl().p!==k)bad('rail '+k+' not stored');
    const pn=k==='wl'?Q('[data-mcwlp]'):Q('[data-mcrlp]');const r=pn.getBoundingClientRect();if(pn.style.display==='none'||r.width<100)bad('rail '+k+' panel not on show');if(!pn.textContent.trim())bad('rail '+k+' panel empty');
    if(b.getAttribute('aria-pressed')!=='true')bad('rail '+k+' button not marked on');
    // every pane still has room
    E('mcVis')().filter(P=>P.el.style.display!=='none').forEach(P=>{const q=P.el.getBoundingClientRect();if(q.width<60)bad('rail '+k+': pane '+P.i+' squeezed to '+Math.round(q.width));});
    out[k]=pn.textContent.replace(/\s+/g,' ').slice(0,90);
    b.click();await T.wait(400);if(cur()!=='')bad('rail '+k+' did not close');if(rl().p!=='')bad('rail '+k+' close not stored');out.ok.push(k);}
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
})();
