(function(){const E=T.E;const Q=s=>E('MC.ov').querySelector(s);
// one counted sweep, part A (before the reload). cfg: {n,sym,tf,bar,lay,eth,keys,noteAt,trade,ind,pv}
// alerts are told on a chart with the newest bars only; one that sits on a past day is silent by design (v98.37)
T.toNewest=async function(){const P=E('MC.P')[E('MC.act')];E('mcNav')(P,'x');await T.wait(400);await T.ready(60000);for(let k=0;k<100&&(P.busy||P.pend);k++)await T.wait(100);if(P.jumped)throw new Error('the chart did not go back to the newest bars');};
const TFM=tf=>{const n=E('TFMIN')[tf]||0;return n>=1&&n<1440;};
// cut: every n-th item from i on, so that a long step can run in parts beside each other
const cut=(L,z,sd)=>z?(sd?T.shuffle(L,sd):L).filter((_,k)=>k%z[1]===z[0]):null;   // sd: another order every round
T.sweepA=function(cfg){window._S={step:'start',r:{},eth:cfg.eth,tf:cfg.tf};const R=window._S.r;const items=(k,L)=>{window._S.pick=L?{k:k,L:L}:null;return L;};const step=async(name,fn)=>{if(window._S.dead)return;if(cfg.only&&cfg.only.indexOf(name)<0&&!/^(lay0|go)$/.test(name))return;window._S.step=name;const t0=Date.now();{let up=false;for(let k=0;k<6&&!up;k++){try{up=(await fetch('/_t/stub.js?'+t0+k)).ok;}catch(e){}if(!up)await T.wait(5000);}if(!up){window._S.dead=name;R[name]={bad:['THE TEST SERVER IS DOWN: pass void from here']};return;}}try{R[name]=await fn();}catch(e){R[name]={bad:['STOPPED '+String(e&&e.stack||e).slice(0,300)]};}R[name+'_ms']=Date.now()-t0;};
  return T.bg('sw',async()=>{const e0=window._errs.length;
    await T.tradesReal();
    await step('lay0',async()=>{const o=await T.laySweep([cfg.lay||'1']);return o;});
    await step('go',async()=>{E('mcAct')(0);await T.wait(200);const r=await T.go(cfg.sym,cfg.tf,cfg.bar);if(cfg.eth===false&&E('MC.cfg.eth')!==false){Q('[data-mceth]').click();await T.wait(300);await T.ready(60000);}return {pane:r,st:T.st().panes.slice(0,E('MC_N')[cfg.lay||'1'])};});
    const pi=E('MC.act');
    await step('set',()=>T.setSweep(pi));
    await step('cond',()=>T.condSweep());
    // a control that showed no effect is tried once more with its study alone (a busy PC paints late): only a second miss counts
    const left=(k,v)=>{const b0=(T.BASE[k]||[]).concat(T.VIEW[k]||[]);return (v.noEffect||[]).filter(q=>!b0.some(r=>r.test(q)));};
    const back=async()=>{if(cfg.only&&cfg.only.every(q=>!/^(ind|hv|draw|mx)$/.test(q)))return;try{E('mcAct')(pi);if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(200);}await T.go(cfg.sym,cfg.tf,cfg.bar);}catch(e){}};
    await back();
    await step('ind',async()=>{const o=await T.indSweep(pi,items('ind',cfg.ind||cut(Object.keys(E('MC_IPD')).filter(k=>k!=='hvol'),cfg.indS,cfg.seed)),{cut:cfg.indCS||null,pick:cfg.pick||0});const L=left('ind',o);if(L.length){const ks=Array.from(new Set(L.map(q=>q.split('.')[0])));const o2=await T.indSweep(pi,ks,{cut:cfg.indCS||null,pick:cfg.pick||0});const s2=new Set(o2.noEffect);o.retried=L.length;o.noEffect=o.noEffect.filter(q=>L.indexOf(q)<0||s2.has(q));o.errors=(o.errors||[]).concat(o2.errors||[]);}
      // a control that changed nothing in the sweep view and is of a kind that needs the right bars on screen (a pivot level, a volume
      // class, a structure mark): each one is checked on its own, on bars where it must show. Only one that then changes the picture is let go.
      {if(!T.flagInd)await T.load('flag');const V=(o.noEffect||[]).filter(q=>(T.VIEW.ind||[]).concat(T.BASE.ind||[]).some(r=>r.test(q)));if(V.length){o.checked=[];const done=new Set();const P=()=>E('MC.P')[pi];const first={from:P().lr.from,to:P().lr.to};
        const run=async(list,tag,f1)=>{for(const q of list){const m=/^(\w+)\.(\w+)\((\w+)\)$/.exec(q);if(!m)continue;const on0=!!E('MC.cfg.ind')[m[1]],ip0=JSON.stringify(P().ip||{});let r;try{r=await T.flagInd(pi,m[1],m[2],m[3],{first:f1,scan:true,pre:T.flagPre(q)});}catch(e){r={error:String(e.message||e)};}
            if(E('MC.isBox'))try{E('mcIsClose')(false);}catch(e){}P().ip=JSON.parse(ip0);if(!on0&&E('MC.cfg.ind')[m[1]])E('mcInd')(m[1]);else E('mcDrawAll')();await T.wait(250);
            if(r.view&&r.view.pictureChanged){done.add(q);o.checked.push(q+': '+(r.pre?'with '+r.pre+'; ':'')+(f1&&r.first?r.first+'; ':'')+'picture changed at '+r.view.where+tag);}}};
        await run(V,'',first);for(const tf of ['15m','1h']){const rest=V.filter(q=>!done.has(q));if(!rest.length||tf===cfg.tf)continue;await T.go(cfg.sym,tf,cfg.bar);await run(rest,' on a '+tf+' chart (no such bars loaded on '+cfg.tf+')',null);}
        await back();o.noEffect=o.noEffect.map(q=>done.has(q)?null:(V.indexOf(q)>=0?'NOT SHOWN ANYWHERE '+q:q)).filter(Boolean);}}
      return o;});
    await step('live',async()=>{if(!T.liveSet)await T.load('live');await T.toNewest();const o=await T.liveSet();await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('hv',()=>T.hvStep());
    await back();
    await step('draw',async()=>{const o=await T.drawSweep(pi,items('draw',cfg.draw||cut(T.drawTypes(),cfg.drawS,cfg.seed)),{});const L=left('draw',o);if(L.length&&L.length<60){const ks=Array.from(new Set(L.map(q=>q.split('.')[0])));const o2=await T.drawSweep(pi,ks,{});const s2=new Set(o2.noEffect);o.retried=L.length;o.noEffect=o.noEffect.filter(q=>L.indexOf(q)<0||s2.has(q));o.errors=(o.errors||[]).concat(o2.errors||[]);}
      // a dialog row that changed nothing: checked on its own in the state where it must show (flag.js); one that shows nowhere fails
      {if(!T.flagDraw)await T.load('flag');const V=(o.noEffect||[]).filter(q=>(T.VIEW.draw||[]).concat(T.BASE.draw||[]).some(r=>r.test(q)));if(V.length){o.checked=[];const done=new Set();
        for(const q of V){let r;try{r=await T.flagDraw(pi,q);}catch(e){r={error:String(e.message||e)};}if(r.changed){done.add(q);o.checked.push(q.replace(/ data-mcd/,' ').replace(/"/g,'')+': picture changed with '+r.where);}else if(r.error)(o.errors=o.errors||[]).push('flag check '+q+': '+r.error);}
        o.noEffect=o.noEffect.map(q=>done.has(q)?null:(V.indexOf(q)>=0?'NOT SHOWN ANYWHERE '+q:q)).filter(Boolean);}}
      return o;});
    await back();
    await step('mx',async()=>{if(!T.matrix)await T.load('matrix');const P0=E('MC.P')[pi],small=P0.oc.clientWidth<480||P0.chEl.clientHeight<300,mx0=E('MC').max;if(small){E('MC').max=pi;E('mcLayApply')();await T.wait(900);}   // a chart of 229 x 109 px (or 356 x 240, 29 December) has no free spot between the handles of a shape
      let o;try{o=await T.matrix(pi,{list:items('mx',cfg.mx||cut(T.drawTypes(),cfg.mxS,cfg.seed))});}finally{if(small){E('MC').max=mx0;E('mcLayApply')();await T.wait(600);}}return {small:small,cells:o.cells,tools:o.tools,fails:o.fails,skip:o.skipped,tvN:o.tv.length};});
    await step('bar',async()=>{const o=await T.barSweep();delete o.tz;return o;});
    await step('lay',()=>T.laySweep(cfg.keys||['2','4','1']));
    await step('ovl',async()=>{const o={bad:[]};if(!T.ovl)await T.load('matrix');for(const k of ['1','4','16']){await T.laySweep([k]);await T.ready(90000);await T.wait(600);T.ovl().forEach(q=>o.bad.push('layout '+k+': '+q));}await T.laySweep([cfg.lay||'1']);return o;});
    await step('sync',async()=>{await T.laySweep(['4']);const o=await T.syncSweep();await T.laySweep([cfg.lay||'1']);return o;});
    await step('rail',async()=>{const o=await T.railSweep();['wl','al','ot','nt','tr'].forEach(k=>delete o[k]);return o;});
    await step('go2',async()=>{E('mcAct')(0);if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}return await T.go(cfg.sym,cfg.tf,cfg.bar);});
    await step('note',()=>T.noteSweep({tag:'s'+cfg.n}));
    await step('trade',async()=>{const o=await T.tradeSweep({max:cfg.trMax||7});const rows=o.rows.length;delete o.rows;Object.keys(o).filter(k=>/^cn_/.test(k)).forEach(k=>delete o[k]);o.nrows=rows;return o;});
    await step('newest',()=>T.newestStep());
    await step('go3',async()=>{E('mcAct')(0);return await T.go(cfg.sym,cfg.tf,cfg.bar);});
    await step('wsT',async()=>{const o=await T.wsSweep('t',cfg.trade||'RT:t4',{ind:cfg.wsInd||'rsi'});delete o.stored;return o;});
    await step('wsN',async()=>{let ids=Object.keys(E('cnAll')().n);if(!ids.length){const k=await T.noteSweep({keep:true,tag:'ws'});if(k.bad.length)return k;if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}ids=[k.id];}const o=await T.wsSweep('n',ids[0],{ind:cfg.wsInd2||'macd'});delete o.stored;return o;});
    await step('wsHop',async()=>{const ids=Object.keys(E('cnAll')().n);const o=await T.wsHop(cfg.hopA||'RT:t4',cfg.hopB||'RT:t5',ids[0]||null,{});if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}return o;});
    await step('go4',async()=>{E('mcAct')(0);return await T.go(cfg.sym,cfg.tf,cfg.bar);});
    await step('cond2',()=>T.condSweep2());
    await step('tmode',async()=>{const o={bad:[]};for(const id of (cfg.tm||['t1','t2'])){await T.openTrade(id);const adj0=E('baOn')();const a=T.tradeOnCandles();const ca=T.connCheck();E('mcAdj')();await T.wait(500);await T.ready(60000);await T.wait(500);const b=T.tradeOnCandles();const cb=T.connCheck();E('mcAdj')();await T.wait(500);await T.ready(60000);
        if(!a.length)o.bad.push(id+': no pane shows the trade');const on=adj0?[a,ca]:[b,cb],off=adj0?[b,cb]:[a,ca];
        on[0].filter(q=>/OFF/.test(q)).forEach(q=>o.bad.push(id+' ADJ on: '+q));on[1].off.forEach(q=>o.bad.push(id+' ADJ on, line: '+q));
        // ADJ off: only t2 (filled on the next contract while the price files still hold the old one) may sit a switch away
        off[0].filter(q=>/OFF/.test(q)&&id!=='t2').forEach(q=>o.bad.push(id+' ADJ off: '+q));off[1].off.filter(q=>!/RT:t2 /.test(q)).forEach(q=>o.bad.push(id+' ADJ off, line: '+q));}
      E('mcClose')();await T.open();await T.laySweep([cfg.lay||'1']);return o;});
    await step('jsync',()=>T.jumpSync(cfg));
    await step('fwd',async()=>{if(!T.fwdHold)await T.load('slow');const o=await T.fwdHold();o.n=o.rows.length;delete o.rows;return o;});
    await step('loadc',async()=>{const o=await T.loadClean();await T.laySweep([cfg.lay||'1']);return o;});
    await step('lib',()=>T.libGuard());
    await step('xh',async()=>{const o=await T.xhView();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('xho',async()=>{const o=await T.xhOther();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('rpd',async()=>{const o=await T.replayDays(cfg.rp);await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('alb',async()=>{await T.toNewest();const o=await T.alertBatch();await T.go(cfg.sym,cfg.tf,cfg.bar);if(o.n<16)o.bad.push('only '+o.n+' alert cases ran');return o;});
    await step('rtt',async()=>{const o=await T.rtTrades();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('rps',async()=>{const ks=items('rps',cfg.rps||cut(Object.keys(E('MC_IPD')),cfg.rpsS,cfg.seed));const o=await T.replayStudies({keys:ks,on:[[cfg.sym,TFM(cfg.tf)?cfg.tf:'5m'],['NQ','15m']]});if(o.n<(ks?ks.length*2:80))o.bad.push('only '+o.n+' studies');const z=await T.replayStudies({keys:['ma'],on:[['NQ','5m']],late:3600});if(!z.bad.length)o.bad.push('the check itself sees nothing');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('room',async()=>{const o=await T.roomRight();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('ndr',async()=>{await T.laySweep(['1']);E('mcAct')(0);const o=await T.newestDuringRead();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('last',async()=>{const lp=items('last',cfg.last||cut(T.LASTP,cfg.lastS));const o=await T.lastWins(lp);if(o.n<(lp?lp.length:11))o.bad.push('only '+o.n+' pairs');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('keep',async()=>{if(!T.keepStep)await T.load('keep');const o=await T.keepStep();if(o.n<62)o.bad.push('only '+o.n+' checks');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('exc',async()=>{if(!T.excStep)await T.load('exc');const o=await T.excStep();if(o.n<60)o.bad.push('only '+o.n+' checks');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('wander',async()=>{if(!T.wander)await T.load('wander');return T.wander(cfg.walk||cfg.seed||1,cfg.walkSec||110);});
    await step('minf',async()=>{if(!T.minFail)await T.load('minfail');const o=await T.minFail();if(o.n<7)o.bad.push('only '+o.n+' checks');return o;});
    await step('late',async()=>{if(!T.lateFrames)await T.load('late');await T.laySweep(['4']);const o=await T.lateFrames();if(o.n<17)o.bad.push('only '+o.n+' checks');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('hid',async()=>{const o=await T.hiddenBack();if(o.n<12)o.bad.push('only '+o.n+' checks');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('cmp',async()=>{const o=await T.cmpStep(cfg.cmpPart);if(!cfg.cmpPart&&o.n<3000)o.bad.push('only '+o.n+' checks');await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('wl',async()=>{const o=await T.wlStep();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('fresh',async()=>{const o=await T.freshStep();await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('days10',async()=>{const o=await T.daysAll(cfg);await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('slow',async()=>{const o=await T.slowJumps({rounds:1});await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);return o;});
    await step('oneS',async()=>{if(!T.oneS)await T.load('ones');const o=await T.oneS(cfg);try{E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);}catch(e){}return o;});
    await step('real1',async()=>{if(!T.real1s)await T.load('speed');const o=await T.real1s();try{await T.laySweep([cfg.lay||'1']);E('mcAct')(0);await T.go(cfg.sym,cfg.tf,cfg.bar);}catch(e){}return o;});
    await step('fast',async()=>{await T.laySweep(['1']);E('mcAct')(0);await T.go(cfg.sym,'5m',cfg.bar);return await T.fastStep(cfg);});
    await step('persist',async()=>{if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}return await T.persistSet(cfg.pv||0);});
    // a slow PC runs this part as two halves: the steps that prove these settings are then in the other half and flag them there themselves. No extended hours on the chart
    // (RTH, or a stock: its bars come without them) = nothing for their background to colour, and on a stock nothing for the hours switch to take away
    const split=!(R.cond&&R.cond2&&R.live&&R.bar);const stk=!!(E('BR_SYMS')[cfg.sym]||[])[1];if(R.set&&Array.isArray(R.set.noEffect)&&(cfg.eth===false||stk))R.set.noEffect=R.set.noEffect.filter(q=>!(stk?/\.(ethBg|sess)=/:/\.ethBg=/).test(String(q)));
    {const okd=new Set([].concat((R.cond||{}).ok||[],(R.cond2||{}).ok||[],(R.live||{}).ok||[]).map(q=>String(q).replace(/\(.*$/,'')));((R.bar||{}).ok||[]).forEach(q=>okd.add(q==='ethto'?'sessTo':q));const L=((R.set||{}).noEffect||[]).filter(q=>{const k=String(q).split('.')[1].split('=')[0];return !okd.has(k)&&!(k==='bgT'&&E('prefs').theme==='paper')&&!(split&&SETC.indexOf(k)>=0);});if(R.set&&L.length)R.set.bad=(R.set.bad||[]).concat(L.map(q=>'no step showed it: '+q));}
    R.errs=window._errs.slice(e0);window._S.step='done';return T.sweepSum();});};
// fast clicking: bar sizes, layouts, markets and switches flipped with no pause; the last one wins and the bars are that market's
T.fastStep=async function(cfg){const o={bad:[]};const bad=x=>o.bad.push(x);const e0=window._errs.length;const P=()=>E('MC.P')[E('MC.act')];
  const own=async(tag)=>{const p=P(),B=p.bars||[],n=E('TFMIN')[p.tf]||1;if(!B.length){bad(tag+': no bars');return;}if(n>=1&&n<1440){let mn=1e9;for(let k=Math.max(1,B.length-200);k<B.length;k++)mn=Math.min(mn,B[k].time-B[k-1].time);if(mn!==n*60)bad(tag+': '+p.tf+' pane holds bars '+mn+' s apart');}
    if(n<1||n>=1440)return;const b=B[B.length-3],t=new Date(b.time*1000).toISOString();const r=await window._runCmd('get_bars',{instrument:E('mcMk')(p),timeframe:p.tf,session:'eth',entry_time:t.slice(0,10)+' 12:00',exit_time:null,pad_sessions:2}).catch(()=>null);
    if(r&&r.meta&&String(r.meta.master||'').indexOf(p.tf)<0)return;   // served from another bar size: not comparable here
    const q=r&&r.bars.find(x=>x.t.slice(0,16)===t.slice(0,16).replace('T',' '));if(!q)return;const real=Math.round((b.close-(b.ba||0))*100)/100;if(Math.abs(real-q.c)>0.011)bad(tag+': '+p.sym+' '+p.tf+' bar '+t.slice(0,16)+' closes '+real+', the price file says '+q.c);};
  if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(200);}
  for(const tf of ['1m','5m','15m','1h','D','5m','10s','1s','W','30m','M','1s','2h','5m']){E('mcSetTf')(tf);await T.wait(12);}if(await T.ready(120000)==='TIMEOUT')bad('bar sizes: did not settle '+JSON.stringify(T.st().panes[E('MC.act')]));if(P().tf!=='5m')bad('bar sizes: ended on '+P().tf);await own('after bar sizes');
  for(const k of ['4','1','6','2','9','3','1']){const b=Q('[data-mclay="'+k+'"]');if(b)b.click();await T.wait(15);}if(await T.ready(120000)==='TIMEOUT')bad('layouts: did not settle');if(E('MC.cfg.lay')!=='1'||E('mcVis')().length!==1)bad('layouts: ended on '+E('MC.cfg.lay')+' with '+E('mcVis')().length+' panes');await own('after layouts');
  for(const sy of ['NQ','ES','MNQ','RTY','QQQ','YM','MES',cfg.sym]){E('mcSetSym')(sy);await T.wait(15);}if(await T.ready(120000)==='TIMEOUT')bad('markets: did not settle');if(P().sym!==cfg.sym)bad('markets: ended on '+P().sym);await own('after markets');
  // a market behind the others (RTY / YM) must still open after the flurry: its newest-day mark was taken from another market's answer (12-23)
  {const tf0=P().tf;for(const sy of ['RTY','YM']){E('mcSetSym')(sy);E('mcSetTf')('1m');if(await T.ready(120000)==='TIMEOUT')bad(sy+' 1m after the market flurry: did not settle');if(P().err||!(P().bars||[]).length)bad(sy+' 1m after the market flurry: '+(P().err||'no bars'));E('mcSetTf')('5m');await T.ready(120000);if(P().err||!(P().bars||[]).length)bad(sy+' 5m after the market flurry: '+(P().err||'no bars'));}E('mcSetSym')(cfg.sym);E('mcSetTf')(tf0);await T.ready(120000);}
  const eth0=E('MC.cfg.eth'),adj0=E('baOn')();for(let k=0;k<4;k++){Q('[data-mceth]').click();await T.wait(10);}for(let k=0;k<4;k++){E('mcAdj')();await T.wait(10);}for(const m of ['log','pct','log','pct']){E('mcPs')(m);await T.wait(10);}
  if(await T.ready(120000)==='TIMEOUT')bad('switches: did not settle');if(E('MC.cfg.eth')!==eth0)bad('ETH ended flipped');if(E('baOn')()!==adj0)bad('ADJ ended flipped');await own('after switches');
  const ind0=Object.keys(E('MC.cfg.ind')).filter(k=>E('MC.cfg.ind')[k]).sort().join(',');for(let r=0;r<2;r++)for(const k of ['rsi','macd','bb','atr','vwap','piv','cci','smc']){E('mcInd')(k);await T.wait(8);}await T.wait(900);
  const ind1=Object.keys(E('MC.cfg.ind')).filter(k=>E('MC.cfg.ind')[k]).sort().join(',');if(ind0!==ind1)bad('studies: '+ind0+' -> '+ind1);if((P().sub||[]).some(x=>!E('MC.cfg.ind')[x.k]))bad('studies: a lower pane stayed: '+P().sub.map(x=>x.k));
  for(let r=0;r<3;r++){E('mcSetOpen')('sym');E('mcSetOpen')('sc');E('mcSetClose')(r%2===0);await T.wait(10);}await T.wait(300);if(E('MC.setBox'))bad('settings box stayed open');if(document.querySelectorAll('[data-mcsetbody]').length)bad('a settings box is left on the page');
  for(const k of ['wl','tr','nt','al','ot','tr','nt']){const b=Q('[data-mcrlb="'+k+'"]');if(b)b.click();await T.wait(10);}await T.wait(600);if(E('mcRlCur')()!=='nt')bad('rail ended on '+E('mcRlCur')());E('mcRlSet')('');await T.wait(300);
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,500));return o;};
// heatmap volume in Heatmap colour mode: its heatmap colours, and a see-through colour made solid
T.hvStep=async function(){const o={bad:[]};const pi=E('MC.act'),P=()=>E('MC.P')[pi];const e0=window._errs.length;if(!E('MC.cfg.ind').hvol)E('mcInd')('hvol');await T.wait(700);
  const flip=async(key,ty,nv)=>{E('mcIsOpen')(pi,'hvol','in');await T.wait(80);let el=null;for(const tab of ['in','st']){E('MC.isBox').querySelector('[data-mcist="'+tab+'"]').click();await T.wait(40);el=E('MC.isBox').querySelector('[data-mcik="'+key+'"][data-mcit="'+ty+'"]');if(el)break;}if(!el){o.bad.push('no control '+key);E('mcIsClose')(false);return;}
    const p0=T.probe(pi);T.set(el,nv);if(ty==='col'||ty==='alpha')el.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(400);let p1=T.probe(pi);for(let q=0;q<7&&!T.diff(p0,p1).length;q++){await T.wait(150);p1=T.probe(pi);}if(!T.diff(p0,p1).length)o.bad.push('hvol '+key+'('+ty+')='+nv+': NO EFFECT');E('mcIsClose')(true);await T.wait(150);};
  await flip('mode','sel','Heatmap');await flip('hc3','col','#ff00aa');await flip('hc3','alpha','30');await flip('mode','sel','Up/Down');
  await flip('uc3','alpha','90');await flip('uc3','col','#ff00aa');await flip('L1C','alpha','90');await flip('L1W','w','4');await flip('L1On','chk',false);
  delete P().ip.hvol;E('mcRo')(P(),null);E('mcDrawAll')();E('mcSave')();await T.wait(400);if(window._errs.length>e0)o.bad.push('errors: '+window._errs.slice(e0).join(' | ').slice(0,300));return o;};
const WL=[];T.sweepWL=WL;
// chart settings that need a condition to show: each is checked in its condition by condSweep / condSweep2 / barSweep
const SETC=['sessTo','src','lbgA','cd','pdcC','hlC','dow','dfmt','sle','pos','pnl','execLbl','extl','exec','alTag','alC','alAct','alSound','alVol','alHide','brk','brkC','ccs','ccsB','indI','indV','bgc','bgc2','border','tfmt'];
// controls that are known to change nothing, each read in the code (listed for the owner: shown on tools they do not apply to, or
// they need something that is not on this view)
T.BASE={draw:[/^(trend|ray|xline|arrow)\.style data-mcdk="sa"/,/^fib\.style data-mcdflv?="(7|8|9|10)"/,/^fibext\.style data-mcdflv?="(8|9|10|11|12)"/],
  // heatmap volume: the Heatmap colours need Color Mode = Heatmap; some Up / Down colours and the High line are fully see-through by default
  ind:[/^hvol\.hc\d\((col|alpha)\)$/,/^hvol\.(uc3|uc4|dc3)\(col\)$/,/^hvol\.L1(On\(chk\)|C\(col\)|W\(w\))$/]};
// rows that need the right bars or state on screen. NONE of these lists lets a row go any more: every row on them is checked on its
// own by flag.js (T.flagInd / T.flagDraw) in the state where it must show, and is listed under 'checked' with its reason.
T.VIEW={ind:[/^piv\.(R\d|S\d|P)(On|C|W)\(/,/^piv\.lbl\(/,/^smc\./,/^hvol\.(uc|dc)\d\(/,/^zz\.ext\(/,/^lrc\./,/^msb\./,/^lsr\./,/^vwapb\.B3/,/^piv\.(tf|back)\(/,/^svp\.va\(/,/^zz\.(dev|depth)\(/,/^ma\.short\(/,/^orb\./],draw:[/^(trend|ray|xline|arrow)\.style data-mcdstk=/,/^fib\.style data-mcdflv?=/,/^fibext\.style data-mcdflv?=/],set:[]};
T.sweepSum=function(){const R=(window._S||{}).r||{};const o={step:window._S.step,ms:{}};Object.keys(R).forEach(k=>{if(/_ms$/.test(k)){o.ms[k.slice(0,-3)]=Math.round(R[k]/1000);return;}let v=R[k];if(!v||typeof v!=='object'){o[k]=v;return;}const c={};if(k==='set'&&Array.isArray(v.noEffect)){v=Object.assign({},v,{noEffect:v.noEffect.filter(q=>SETC.indexOf(String(q).split('.')[1].split('=')[0])<0)});}if(T.BASE[k]&&Array.isArray(v.noEffect)){const b0=T.BASE[k],kn=q=>b0.some(r=>r.test(q));v=Object.assign({},v,{noEffect:v.noEffect.filter(q=>!kn(q)),known:v.noEffect.filter(kn).length});}if(T.VIEW[k]&&Array.isArray(v.noEffect)){const b1=T.VIEW[k],vd=q=>b1.some(r=>r.test(q));v=Object.assign({},v,{viewdep:v.noEffect.filter(vd).map(q=>q.replace(/ data-mcd/,' ').replace(/"/g,'')).join(' '),noEffect:v.noEffect.filter(q=>!vd(q))});}if(k==='set'&&T.E('prefs').theme==='paper'&&Array.isArray(v.noEffect))v=Object.assign({},v,{noEffect:v.noEffect.filter(q=>!/\.bgT=solid/.test(q))});if(k==='set'&&window._S.eth===false&&Array.isArray(v.noEffect))v=Object.assign({},v,{noEffect:v.noEffect.filter(q=>!/\.ethBg=/.test(q))});
    ['bad','errors','notStored','noOutput','noPaint','cancel','defaults','undo','skip','noEffect','also','fails'].forEach(f=>{if(Array.isArray(v[f])&&v[f].length)c[f]=v[f].length>40?v[f].slice(0,40).concat(['... '+v[f].length]):v[f];});
    ['n','ctl','pane','nrows','name','bar','num','known','viewdep','retried','checked'].forEach(f=>{if(v[f]!=null)c[f]=v[f];});o[k]=c;});o.skipped=Object.keys(o).reduce((n,k)=>n+((o[k]&&Array.isArray(o[k].skip))?o[k].skip.length:0),0);return o;};
})();

// MANAGER 12-20: 4 charts 10s / 1m / 5m / D, Time sync on: a click on a note or a trade must bring every chart under a day to the item's time
T.jumpSync=async function(cfg){const E=T.E;const o={bad:[]};const bad=x=>o.bad.push(x);const e0=window._errs.length;const Q=s=>E('MC.ov').querySelector(s);
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}if(E('mcPh')()){o.skip='phone: one chart on show';return o;}
  await T.laySweep(['4']);const tfs=cfg.jtf||['10s','1m','5m','D'];const sym=cfg.jsym||'MNQ';for(let i=0;i<4;i++){E('mcAct')(i);await T.wait(100);E('mcSetSym')(sym);await T.ready(60000);E('mcSetTf')(tfs[i]);await T.ready(60000);}E('mcAct')(0);
  const s0=JSON.parse(JSON.stringify(E('MC.cfg.sync')));const setS=async(k,v)=>{if(!!E('MC.cfg.sync')[k]!==v){Q('[data-mcsync="'+k+'"]').click();await T.wait(200);}};
  for(const k of ['sym','tf','range'])await setS(k,false);await setS('time',true);
  const ls=JSON.parse(localStorage.getItem('el_candle_notes')||'{"n":{}}');ls.n=ls.n||{};const nb=cfg.jbar||'2026-12-16 13:45:00';
  const chk=async(tag,tISO,span)=>{await T.wait(3500);await T.ready(60000);for(let k=0;k<300&&E('mcVis')().some(P=>P.jumpD);k++)await T.wait(200);const tt=Date.parse(tISO.replace(' ','T')+'Z')/1000;E('mcVis')().forEach(P=>{const n=E('TFMIN')[P.tf]||1;if(n>=1440)return;const B=P.bars||[],lr=P.lr;if(!B.length||!lr){bad(tag+': pane '+P.i+' '+P.tf+' has no view');return;}
      const a=B[Math.max(0,Math.floor(lr.from))].time,z=B[Math.min(B.length-1,Math.ceil(lr.to))].time+n*60;const iso=t=>new Date(t*1000).toISOString().slice(5,16);if(!(span?(z>=tt&&a<tt+span):(a<=tt&&tt<=z)))bad(tag+': pane '+P.i+' '+P.sym+' '+P.tf+' shows '+iso(a)+'..'+iso(z)+', the item is at '+tISO.slice(5,16));});};
  const go=async(kind,id)=>{window._mcWsGo(kind,id);for(let k=0;k<150;k++){const w=window._mcWs();if(w.in&&w.in.ready)break;await T.wait(200);}};
  // a note made through the page's own save, on the 5m pane
  E('mcAct')(2);await T.go('MES','5m',nb.slice(0,16));const k=await T.noteSweep({keep:true,tag:'js'});if(k.bad.length){k.bad.forEach(x=>bad('note: '+x));}
  if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}E('mcSetSym')(sym);await T.ready(60000);
  // move every pane away first
  E('mcVis')().forEach(P=>{if((E('TFMIN')[P.tf]||1)<1440&&(P.bars||[]).length)E('mcRange')(P,P.bars.length-60,P.bars.length+3);});await T.wait(600);
  if(k.id){const x=E('cnAll')().n[k.id];await go('n',k.id);await chk('note '+x.tf,x.barNy);await window._mcWsLeave();await T.wait(800);await T.ready(60000);}
  const L=window._fakeTrades||[];for(const id of (cfg.jtr||['t5','t3'])){const t=L.find(q=>q.id===id);if(!t)continue;E('mcVis')().forEach(P=>{if((E('TFMIN')[P.tf]||1)<1440&&(P.bars||[]).length)E('mcRange')(P,P.bars.length-60,P.bars.length+3);});await T.wait(600);
    await go('t','RT:'+id);await chk('trade '+id+' '+t.timeframe,t.date+' '+t.entryTime);await window._mcWsLeave();await T.wait(800);await T.ready(60000);}
  // owner 12-20: a click on a daily bar takes the other charts to 09:30 of that day (not 18:00 the evening before); weekly: its Monday
  {const D=E('MC.P')[3];const clk=async(day,tag)=>{const i=D.bars.findIndex(q=>new Date(q.time*1000).toISOString().slice(0,10)>=day);if(i<0){bad(tag+': no bar '+day);return;}const bd=new Date(D.bars[i].time*1000).toISOString().slice(0,10);E('mcAct')(3);D.dragMv=false;E('mcClickSync')(D,{logical:i});await chk(tag+' '+bd,bd+' 09:30:00',/weekly/.test(tag)?5*86400:6.5*3600);};
    for(const day of (cfg.jdays||['2026-12-10','2026-12-14']))await clk(day,'daily click');
    for(let i=0;i<4;i++){E('mcAct')(i);await T.wait(80);if(E('mcEthP')(E('MC.P')[i])){E('MC.ov').querySelector('[data-mceth]').click();await T.wait(300);await T.ready(60000);}}await clk((cfg.jdays||['2026-12-11'])[0]==='2026-12-10'?'2026-12-15':'2026-12-11','daily click RTH');
    for(let i=0;i<4;i++){E('mcAct')(i);await T.wait(80);if(!E('mcEthP')(E('MC.P')[i])){E('MC.ov').querySelector('[data-mceth]').click();await T.wait(300);await T.ready(60000);}}
    E('mcAct')(3);E('mcSetTf')('W');await T.ready(60000);await T.wait(300);await clk('2026-12-07','weekly click');E('mcSetTf')('D');await T.ready(60000);}
  // owner 12-20: a click on a candle: every other chart shows that time and holds its synced crosshair on the bar with that time
  for(const pi of [2,1,0]){const P=E('MC.P')[pi];E('mcAct')(pi);await T.wait(150);const B=P.bars,lr=P.lr,i=Math.max(0,Math.min(B.length-1,Math.round(lr.from+(lr.to-lr.from)*(pi===2?0.15:0.8)))),t=B[i].time,TF=E('TFMIN');P.dragMv=false;
    E('mcXhMove')(P,{time:t,point:{x:P.chart.timeScale().logicalToCoordinate(i),y:P.cs.priceToCoordinate(B[i].close)}});E('mcClickSync')(P,{logical:i});await T.wait(2200);await T.ready(60000);await T.wait(400);const iso=q=>new Date(q*1000).toISOString().slice(5,19);
    E('mcVis')().forEach(Qp=>{if(Qp===P)return;const nQ=TF[Qp.tf]||1,nP=TF[P.tf]||1;if(nQ>=1440)return;const QB=Qp.bars,q=Qp.lr,a=QB[Math.max(0,Math.floor(q.from))].time,z=QB[Math.min(QB.length-1,Math.ceil(q.to))].time+nQ*60;
      if(!(a<=t&&t<z))bad('click '+P.tf+'@'+iso(t)+': '+Qp.tf+' shows '+iso(a)+'..'+iso(z));const s=Qp.xhS;if(!s)bad('click '+P.tf+'@'+iso(t)+': '+Qp.tf+' has no synced crosshair');else if(!(s.t<=t&&t<s.t+nQ*60)&&!(nQ<nP&&s.t>=t&&s.t<t+nP*60))bad('click '+P.tf+'@'+iso(t)+': '+Qp.tf+' crosshair on '+iso(s.t));});}
  // owner 12-20: the crosshair follows the mouse while a drawing is dragged (readout of the chart and of the synced chart move with it)
  {E('mcAct')(2);await T.wait(200);const P=E('MC.P')[2],m=E('mcMk')(P),B=P.bars,lr=P.lr,i0=Math.round((lr.from+lr.to)/2),id='xd'+Date.now();window._mcWsT.draw(m,{id:id,t:'hline',p:[{t:B[i0].time,v:B[i0].close}]});await T.wait(400);
    const r=P.oc.getBoundingClientRect(),x0=r.left+Math.min(200,r.width*0.5),y0=r.top+P.cs.priceToCoordinate(B[i0].close);const ro=Qp=>Qp.el.querySelector('[data-mcro]').textContent.slice(0,26);
    const pe=(t,x,y,el)=>(el||window).dispatchEvent(new PointerEvent(t,{bubbles:true,cancelable:true,clientX:x,clientY:y,button:0,buttons:1,pointerId:1,pointerType:'mouse'}));
    pe('pointerdown',x0,y0,document.elementFromPoint(x0,y0)||P.el);if(!E('MC.dragging'))bad('drag: the line was not picked up');const seen=[];for(let k=1;k<=3;k++){pe('pointermove',x0-30*k,y0-10*k);await T.wait(160);seen.push(ro(P));}
    const want=new Date(B[E('snap')(B,E('mcX2T')(P,x0-90-r.left))].time*1000).toISOString().slice(11,16);pe('pointerup',x0-90,y0-30);await T.wait(200);
    if(new Set(seen).size<3)bad('drag: the crosshair did not follow the mouse: '+seen.join(' | '));if(seen[2].indexOf(want)<0)bad('drag: crosshair at '+seen[2]+', the mouse is at '+want);
    const d=E('mcDGet')(m).find(q=>q.id===id);if(!d||Math.abs(d.p[0].v-B[i0].close)<0.01)bad('drag: the line did not move');const a=E('mcDGet')(m);a.splice(a.findIndex(q=>q.id===id),1);E('mcDSave')(m);E('mcDSel')(null);}
  for(const kk of Object.keys(s0))await setS(kk,!!s0[kk]);await T.laySweep([cfg.lay||'1']);
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,300));return o;};
