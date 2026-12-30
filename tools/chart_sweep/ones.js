// 1-second bars (board 336, v98.13): the size reads one day, shows at most an hour, a market / day with no 1s bars is a plain
// empty state (no red line, no retries, no stuck "loading"), and every other size works after it. Also the two jump faults found
// with it on 12-23: a jump to a note / trade on another bar size must end on the item (not where the chart was parked), and a size
// picked by hand must end the 1m stand-in of a day the capture does not hold.
// The test server switches the stand-in capture file on / off (POST /cmd/sweep_1s); its day is cfg.day1s (default: the day the server's stand-in file holds).
T.oneS=async function(cfg){const E=T.E;cfg=cfg||{};const o={bad:[],skip:[],n:0};const bad=x=>o.bad.push(x);const e0=window._errs.length;
  let day=cfg.day1s||'';const old1=cfg.old1||'2026-03-10',old2=cfg.old2||'2026-03-11',noDay=cfg.noDay1s||'2026-12-16';
  const P=()=>E('MC.P')[E('MC.act')];
  const msg=()=>((P().el.querySelector('[data-mcmsg]')||{}).innerText||'').replace(/\s+/g,' ').trim();
  const red=()=>!!P().el.querySelector('[data-mcmsg] span[style*="--red"]');
  const idle=async ms=>{const t0=Date.now();await T.wait(500);while(Date.now()-t0<(ms||30000)){const p=P();if(!p.busy&&!p.rtT&&!p.jumpD)return Date.now()-t0;await T.wait(150);}return 'STUCK';};
  const mid=()=>{try{const B=P().bars,lr=P().lr;const b=B[Math.max(0,Math.min(B.length-1,Math.round((lr.from+lr.to)/2)))];return new Date(b.time*1000).toISOString().slice(0,16).replace('T',' ');}catch(e){return 'none';}};
  const near=(a,b,min)=>Math.abs(Date.parse(a.replace(' ','T')+'Z')-Date.parse(b.replace(' ','T')+'Z'))<=min*60000;
  // the stand-in's day must be one the page looks at when it searches backwards from today (0, 1, 2, 3, 5, 8 weekdays) and one the 10s file holds whole
  // (its fixed 23 December fell between two steps on the 29th): the newest such day; the server moves its file to it
  let want=null;for(const off of [0,1,2,3,5,8]){const d=E('brBack')(E('etToday')(),off);let ok=true;for(const i of ['NQ','ES']){let r=null;try{r=await window._runCmd('get_bars',{instrument:i,timeframe:'10s',session:'eth',entry_time:d+' 12:00',exit_time:null,pad_sessions:0},60000);}catch(e){}const B=(r&&r.bars)||[];if(B.length<4000||!B.some(b=>String(b.t).slice(11,16)==='10:15')||!B.some(b=>String(b.t).slice(11,16)==='11:00'))ok=false;}if(ok){want=d;break;}}
  if(!want&&!cfg.day1s){o.bad.push('no whole 10s day among the days the page looks at: nothing tested');return o;}
  const sw=async on=>{try{return await fetch('/cmd/sweep_1s',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({on:on,day:want})}).then(r=>r.json());}catch(e){return {ok:false};}};
  const ck=(ok,what)=>{o.n++;if(!ok)bad(what+' ['+P().sym+' '+P().tf+(P().tfWas?' (for '+P().tfWas+')':'')+' n='+(P().bars||[]).length+' mid='+mid()+' msg="'+msg().slice(0,90)+'"]');};
  const tf=async(t,ms)=>{E('mcSetTf')(t);return await idle(ms);};
  const go=async(sym,t,bar,ms)=>{const pr=E('cnGo')(null,{sym:sym,tf:t,barNy:bar});await T.wait(600);const r=await idle(ms||30000);try{await Promise.race([pr,T.wait(8000)]);}catch(e){}await T.wait(900);const r2=await idle(20000);return r==='STUCK'||r2==='STUCK'?'STUCK':r;};
  if(!day){day=(await sw(true)).day||'';if(!day){o.skip.push('the test server has no stand-in 1s file');return o;}}
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}
  await T.laySweep(['1']);E('mcAct')(0);await T.wait(200);
  if(E('MC_TFS').indexOf('1s')<0){o.skip.push('no 1s size on this version');return o;}
  if(!document.querySelector('[data-mctf="1s"]')&&!E('mcPh')())bad('no 1s button in the bar-size row');

  // A. no 1s capture file at all (the state until the capture line is in)
  const s0=await sw(false);if(!s0.ok||(s0.has||[]).length){o.skip.push('the test server could not take the 1s file away');return o;}
  for(const sym of ['NQ','MES']){
    let r=await go(sym,'10s',day+' 10:15');ck(r!=='STUCK'&&P().tf==='10s'&&P().bars.length>1000,sym+' 10s before 1s');
    const t0=Date.now();const b=document.querySelector('[data-mctf="1s"]');if(b)b.click();else E('mcSetTf')('1s');r=await idle(30000);const took=Date.now()-t0;
    ck(r!=='STUCK','1s with no file: still loading after 30 s');ck(P().tf==='1s','1s with no file: pane is not on 1s');ck(!(P().bars||[]).length,'1s with no file: bars on a chart that has no file');
    ck(!P().err&&!red(),'1s with no file: shown as an error (red line / "is the runner awake")');ck(/no \w+ 1s bars yet/.test(msg()),'1s with no file: no plain empty line');ck(took<9000,'1s with no file: took '+took+' ms to say so (retries)');
    ck(!!P().el.querySelector('[data-mcretry]'),'1s with no file: no retry button');
    // every other size after the empty 1s
    for(const t of ['10s','1m','5m','D','1s','10s']){r=await tf(t,60000);ck(r!=='STUCK',sym+' '+t+' after the empty 1s: stuck');if(t!=='1s')ck(P().tf===t&&P().bars.length>50&&!P().err,sym+' '+t+' after the empty 1s: no bars');}
  }
  // a market with no 1s size at all keeps its smallest size; coming back to NQ asks 1s again and is empty again, not an error
  {await go('NQ','10s',day+' 10:15');await tf('1s',30000);E('mcSetSym')('RTY');let r=await idle(60000);ck(r!=='STUCK'&&P().sym==='RTY'&&P().tf==='1m'&&P().bars.length>50,'RTY from an empty NQ 1s: not on 1m bars');
    E('mcSetSym')('NQ');r=await idle(60000);ck(r!=='STUCK'&&P().sym==='NQ'&&!P().err&&!red(),'NQ back from RTY: error');await tf('10s',60000);ck(P().tf==='10s'&&P().bars.length>1000,'NQ 10s after that: no bars');}

  // B. with a 1s file that holds one day
  const s1=await sw(true);if(!s1.ok||!(s1.has||[]).length){o.skip.push('the test server has no stand-in 1s file');return o;}
  for(const sym of ['NQ','MES']){
    let r=await go(sym,'10s',day+' 10:15');ck(r!=='STUCK'&&P().tf==='10s','B '+sym+' 10s');
    r=await tf('1s',60000);const B=P().bars||[];ck(r!=='STUCK'&&P().tf==='1s'&&B.length>10000&&!P().err,'1s with a file: no bars');
    // every bar on the chart is the file's own (the live capture has the same test in speed.js; the desktop holds only the stand-in file)
    {const g={},iso=x=>new Date(x*1000).toISOString().slice(0,19).replace('T',' ');((await window._runCmd('get_bars',{instrument:sym,timeframe:'1s',session:'eth',entry_time:day+' 12:00',exit_time:null,pad_sessions:0},60000)).bars||[]).forEach(b=>{g[b.t]=b;});
      const e=(b,x,y)=>Math.abs(x-(b.ba||0)-y)<1e-6,off=B.filter(b=>{const f=g[iso(b.time)];return !(f&&e(b,b.open,f.o)&&e(b,b.high,f.h)&&e(b,b.low,f.l)&&e(b,b.close,f.c)&&+f.v===+b.volume);}).length;ck(!off,'1s with a file: '+off+' of '+B.length+' bars differ from the file');}
    if(B.length>100){const d0=new Date(B[0].time*1000).toISOString().slice(0,10),d1=new Date(B[B.length-1].time*1000).toISOString().slice(0,10);ck(d0===day&&d1===day,'1s: more than the one day loaded ('+d0+'..'+d1+')');
      let mn=1e9;for(let k=1;k<Math.min(B.length,3000);k++)mn=Math.min(mn,B[k].time-B[k-1].time);ck(mn===1,'1s: bars '+mn+' s apart');
      ck(near(mid(),day+' 10:15',25),'1s: the view left 10:15 of the 10s chart');
      // at most an hour on screen: asked for the whole day, and zoomed out with the wheel
      E('mcRange')(P(),0,B.length);await T.wait(900);let w=P().lr?P().lr.to-P().lr.from:0;ck(w>0&&w<=3601,'1s: '+Math.round(w)+' bars on screen after "show all" (max 3600)');
      const c=P().el.querySelector('canvas'),rc=c.getBoundingClientRect();for(let k=0;k<20;k++){c.dispatchEvent(new WheelEvent('wheel',{bubbles:true,cancelable:true,clientX:rc.left+rc.width/2,clientY:rc.top+rc.height/2,deltaY:400}));await T.wait(40);}await T.wait(900);
      w=P().lr?P().lr.to-P().lr.from:0;ck(w>0&&w<=3601,'1s: '+Math.round(w)+' bars on screen after zooming out (max 3600)');ck(P().tf==='1s'&&P().bars.length===B.length,'1s: zooming out changed the chart');
      // a drawing on a 1s chart paints, and is still there after 10s and back
      E('mcRange')(P(),B.length-400,B.length-100);await T.wait(700);const m=E('mcMk')(P()),n0=E('mcDGet')(m).length,p0=T.probe(E('MC.act'));E('mcAddD')(P(),T.mkD(P(),'trend',3));E('mcDrawAll')();await T.wait(500);
      ck(T.diff(p0,T.probe(E('MC.act'))).length>0,'1s: a trend line did not paint');const d=E('mcDGet')(m)[E('mcDGet')(m).length-1];
      await tf('10s',60000);await tf('1s',60000);ck(E('mcDGet')(m).some(x=>x.id===d.id)&&isFinite(E('mcT2X')(P(),d.p[0].t)),'1s: the trend line is gone after 10s and back');
      E('mcDGet')(m).splice(E('mcDGet')(m).findIndex(x=>x.id===d.id),1);E('mcDSave')(m);E('mcDrawAll')();ck(E('mcDGet')(m).length===n0,'1s: the test line was not removed');
      // the far left of the day: the day before has no 1s bars; no error, not stuck
      E('mcRange')(P(),-40,260);await T.wait(1500);r=await idle(30000);ck(r!=='STUCK'&&!P().err&&!red()&&P().tf==='1s'&&P().bars.length>=B.length,'1s: the left end of the day (no older 1s day) gave an error');
      // session and back-adjust switches on a 1s chart
      const eb=E('MC.ov').querySelector('[data-mceth]');if(eb){eb.click();r=await idle(60000);ck(r!=='STUCK'&&!P().err&&!red()&&P().tf==='1s','1s: session switch gave an error');eb.click();r=await idle(60000);ck(r!=='STUCK'&&!P().err&&P().bars.length>10000,'1s: session switch back lost the bars');}
      E('mcAdj')();await T.wait(600);ck(!P().err&&P().bars.length>10000,'1s: ADJ switch lost the bars');E('mcAdj')();await T.wait(600);}
    // a jump on 1s to a day the file does not hold: 1m bars stand in, plainly said; a jump back to the held day is 1s again
    r=await go(sym,'1s',noDay+' 10:00');ck(r!=='STUCK'&&P().tf==='1m'&&P().tfWas==='1s'&&near(mid(),noDay+' 10:00',20)&&!red(),'1s jump to a day with no 1s bars: not 1m bars of that day');
    r=await go(sym,'1s',day+' 11:00');ck(r!=='STUCK'&&P().tf==='1s'&&!P().tfWas&&near(mid(),day+' 11:00',20)&&!red(),'1s jump back to the day with 1s bars');
    r=await tf('10s',60000);ck(P().tf==='10s'&&P().bars.length>1000&&!P().err,sym+' 10s after 1s');
  }
  // C. the two jump faults (12-23), on the sizes that always have bars
  {let r=await go('NQ','1m','2026-12-10 10:00');ck(near(mid(),'2026-12-10 10:00',30),'C park 1m 12-10');
    r=await go('NQ','10s',day+' 10:15');ck(r!=='STUCK'&&P().tf==='10s'&&near(mid(),day+' 10:15',20),'jump to an item on 10s from a parked 1m chart: ended on '+mid());
    await go('NQ','1m','2026-12-10 10:00');r=await go('NQ','10s','2026-12-16 10:15');ck(r!=='STUCK'&&P().tf==='10s'&&near(mid(),'2026-12-16 10:15',20),'jump to an older item on 10s from a parked 1m chart: ended on '+mid());
    await go('NQ','1m','2026-12-10 10:00');r=await tf('10s',60000);await T.wait(1500);await idle(30000);ck(P().tf==='10s'&&near(mid(),'2026-12-10 10:00',30),'bar size picked on a parked chart: the view left 12-10 ('+mid()+')');
    r=await go('NQ','10s',old1+' 10:00',40000);ck(r!=='STUCK'&&P().tf==='1m'&&P().tfWas==='10s'&&near(mid(),old1+' 10:00',30)&&!red(),'10s jump to a day before the capture: not 1m bars of that day');
    r=await tf('10s',60000);await T.wait(1500);r=await idle(40000);ck(r!=='STUCK'&&!red()&&!/did not load/.test(msg()),'10s picked on the 1m stand-in: error');
    r=await go('NQ','10s',old2+' 10:00',40000);ck(r!=='STUCK'&&!red()&&!/did not load/.test(msg())&&P().tf==='1m'&&near(mid(),old2+' 10:00',30),'next old day after picking 10s by hand: no 1m stand-in ('+msg().slice(0,80)+')');
    r=await tf('1m',30000);ck(P().tf==='1m'&&!P().tfWas,'1m picked on the stand-in: still marked as a stand-in for '+P().tfWas);
    r=await go('NQ','10s',day+' 10:15');ck(P().tf==='10s'&&!P().tfWas&&near(mid(),day+' 10:15',20),'back on 10s of '+day);}
  window._errs.slice(e0).forEach(x=>bad('page error: '+x));return o;};
