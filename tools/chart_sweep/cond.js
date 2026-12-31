(function(){const E=T.E;const Q=s=>E('MC.ov').querySelector(s);
const setP=async(k,v)=>{const r=await T.setOne(k,v);if(r!=='ok')throw new Error(r);};
// chart settings that only show under a condition: each is put in that condition, flipped, and must change the picture
T.condSweep=async function(){const out={bad:[],ok:[],skip:[]};const e0=window._errs.length;const bad=s=>out.bad.push(s);const pi=E('MC.act');const P=()=>E('MC.P')[pi];
  const S=k=>E('mcS')(P())[k];const keep={};const want=async(k,v)=>{if(!(k in keep))keep[k]=S(k);if(S(k)!==v)await setP(k,v);};
  const flip=async(k,v,name)=>{let r=await T.cond(k,v);if(/NO EFFECT/.test(r)){const lr=P().lr,w=lr.to-lr.from;E('mcRange')(P(),Math.max(0,lr.from-5*w),lr.to);await T.wait(500);r=await T.cond(k,v);E('mcRange')(P(),lr.from,lr.to);await T.wait(400);}   // a level outside the price range of the view: once more on a wider view
    if(/NO EFFECT/.test(r))bad((name||k)+': '+r);else out.ok.push(k);};
  const type0=P().type;
  try{
    if(P().type!=='candles'){E('mcType')('candles');await T.wait(300);}
    await flip('border',!S('border'));
    E('mcType')('line');await T.wait(400);await flip('src',S('src')==='open'?'close':'open','src (line chart)');E('mcType')('candles');await T.wait(300);
    // legend
    if(!E('MC.cfg.ind').ma)E('mcInd')('ma');const legC0=P().legC;P().legC=false;E('mcRo')(P(),null);await T.wait(500);await flip('indI',!S('indI'));await flip('indV',!S('indV'));
    await want('lbg',true);await flip('lbgA',S('lbgA')>50?10:95);P().legC=legC0;
    await want('hl','both');await flip('hlC','#ff00aa');
    await want('dayChg',true);{const has=()=>/ D [+-]?\d[\d,.]* \(/.test((P().el.innerText||'').replace(/\s+/g,' '));let k=0;for(;k<80&&!has();k++){E('mcRo')(P(),null);await T.wait(100);}if(!has())bad('dayChg: no day change in the legend on this chart');else out.ok.push('dayChg');}
    await want('pdc','both');
    // the previous close must show on any chart (a 10s chart opens on one day: the page fetches the day before), and its colour is
    // judged on bars where that close lies inside the candles
    {const t0=Date.now();while(!(P().lvL&&P().lvL.pdc)&&Date.now()-t0<25000)await T.wait(300);if(!(P().lvL&&P().lvL.pdc))bad('pdc: no previous close line on this chart');
      const B=P().bars,pc=E('mcDayPc')(B,P()),lr0={from:P().lr.from,to:P().lr.to},w=Math.max(30,Math.round(lr0.to-lr0.from));let hit=null;
      for(let z=B.length-1;z>=w&&hit==null;z-=Math.max(5,w>>2)){const v=pc[z];if(v==null)continue;let lo=1e18,hi=-1e18;for(let q=z-w;q<=z;q++){lo=Math.min(lo,B[q].low);hi=Math.max(hi,B[q].high);}if(v>lo+(hi-lo)*0.08&&v<hi-(hi-lo)*0.08)hit=z;}
      // a day that opened away from the close before it never holds that close (12-16 and 12-17 on regular hours): then a day that does
      if(hit==null){const at0=P().bars[Math.max(0,Math.min(B.length-1,Math.round((lr0.from+lr0.to)/2)))].time;for(const d of ['2026-12-11','2026-12-15','2026-12-18','2026-12-23']){await T.go(P().sym,P().tf,d+' 11:00');for(let k=0;k<60&&!(P().lvL&&P().lvL.pdc);k++)await T.wait(100);const B2=P().bars,p2=E('mcDayPc')(B2,P());let z=-1;for(let q=0;q<B2.length;q++)if(p2[q]!=null&&B2[q].low<=p2[q]&&B2[q].high>=p2[q]){z=q;break;}
          if(z>=0){E('mcRange')(P(),z-w/2,z+w/2);await T.wait(700);await flip('pdcC','#ff00aa');hit=-1;break;}}await T.go(P().sym,P().tf,new Date(at0*1000).toISOString().slice(0,16).replace('T',' '));}
      if(hit===-1){}else if(hit==null)bad('pdcC: no stretch of loaded bars holds the previous close');else{E('mcRange')(P(),hit-w,hit);await T.wait(700);await flip('pdcC','#ff00aa');E('mcRange')(P(),lr0.from,lr0.to);await T.wait(400);}}
    
    await want('bgT','solid');await flip('bgc','#203040');await want('bgT','grad');await flip('bgc2','#402030');
    // date labels: the crosshair / axis formatter
    {const t=P().bars[P().bars.length-5].time;const f=()=>{const o=E('mcFmtOpts')(P());return String(o.localization.timeFormatter(t))+'|'+String(o.timeScale&&o.timeScale.tickMarkFormatter?o.timeScale.tickMarkFormatter(t,2,'en'):'');};
      const a=f();await setP('dow',!S('dow'));const b=f();await setP('dow',!S('dow'));if(a===b)bad('dow: label unchanged '+a);else out.ok.push('dow');
      const c0=S('dfmt');const seen={};for(const v of ['dmy3','dmy','ymd','mdy','dmyn']){await setP('dfmt',v);seen[v]=f().split('|')[0];}await setP('dfmt',c0);if(new Set(Object.values(seen)).size<4)bad('dfmt: formats repeat '+JSON.stringify(seen));else out.ok.push('dfmt');out.dfmt=seen;
      const tf0=S('tfmt');const g=()=>String(E('mcFmtOpts')(P()).localization.timeFormatter(t));const x=g();await setP('tfmt',tf0==='24'?'12':'24');const y=g();await setP('tfmt',tf0);if((E('TFMIN')[P().tf]||1)>=1440)out.skip.push('tfmt (a daily label has no clock)');else if(x===y)bad('tfmt: clock unchanged '+x);else out.ok.push('tfmt');}
    // session breaks need 2+ sessions on show; contract switch needs a switch on show
    {const B=P().bars,lr=P().lr;const days=new Set();for(let i=Math.max(0,Math.floor(lr.from));i<=Math.min(B.length-1,Math.ceil(lr.to));i++)days.add(new Date(B[i].time*1000).toISOString().slice(0,10));
      if((E('TFMIN')[P().tf]||1)<1440){const lr0={from:lr.from,to:lr.to};if(days.size<2){let a2=Math.floor(lr.from);while(a2>1&&new Date(B[a2].time*1000).toISOString().slice(0,10)===new Date(B[Math.floor(lr.to>B.length-1?B.length-1:lr.to)].time*1000).toISOString().slice(0,10))a2--;}{const Bq=P().bars;let bi=-1;for(let k=Bq.length-1;k>0;k--){const h0=(Bq[k-1].time%86400)/3600,h1=(Bq[k].time%86400)/3600;if(Bq[k].time-Bq[k-1].time>7200||(h0<18&&h1>=18)||Bq[k].time-Bq[k-1].time>3600*5){bi=k;break;}}if(bi<0)out.skip.push('brk: no session break in the bars held');E('mcRange')(P(),Math.max(0,bi-70),bi+50);await T.wait(500);}
        await flip('brk',!S('brk'));await want('brk',true);await flip('brkC','#ff00aa');E('mcRange')(P(),lr0.from,lr0.to);await T.wait(400);}else out.skip.push('brk (daily bars)');}
    // left edge kept on an interval change
    {const tf00=P().tf;if(!((E('TFMIN')[tf00]||1)>=1&&(E('TFMIN')[tf00]||1)<60)){E('mcSetTf')('5m');await T.ready(60000);await T.wait(500);}const edge=()=>{const B=P().bars,lr=P().lr;return [B[Math.max(0,Math.ceil(lr.from))].time,B[Math.min(B.length-1,Math.floor(lr.to))].time];};const tfA=P().tf,tfB=tfA==='5m'?'15m':'5m';
      if((E('TFMIN')[tfA]||1)>=1&&(E('TFMIN')[tfA]||1)<60){const B=P().bars,w=Math.round(P().lr.to-P().lr.from),to=Math.round(B.length*0.7);E('mcRange')(P(),to-w,to);P().userAt=Date.now();await T.wait(500);
        const r=[];for(const v of [true,false]){await setP('sle',v);const B2=P().bars;E('mcRange')(P(),to-w,to);P().userAt=Date.now();await T.wait(500);const e1=edge();E('mcSetTf')(tfB);await T.ready(60000);await T.wait(400);const e2=edge();r.push({sle:v,dl:Math.round((e2[0]-e1[0])/60),dr:Math.round((e2[1]-e1[1])/60)});E('mcSetTf')(tfA);await T.ready(60000);await T.wait(400);}
        out.sle=r;if(Math.abs(r[0].dl)>(E('TFMIN')[tfB]||1)*2)bad('sle on: left edge moved '+r[0].dl+' min on an interval change');else if(r[0].dl===r[1].dl&&r[0].dr===r[1].dr)bad('sle: on and off behave the same '+JSON.stringify(r));else out.ok.push('sle');await setP('sle',keep.sle!=null?keep.sle:false);}else out.skip.push('sle');if(P().tf!==tf00){E('mcSetTf')(tf00);await T.ready(60000);await T.wait(500);}}
  }catch(e){bad('condSweep stopped: '+e.message);}
  for(const k of Object.keys(keep)){try{await setP(k,keep[k]);}catch(e){}}
  {const Pq=P();['hlC','pdcC','bgc','bgc2','brkC','alC'].forEach(k=>{if(Pq.set&&/^#/.test(String(Pq.set[k]||''))&&!/^#/.test(String(E('MC_SETDEF')[k]||'x')))delete Pq.set[k];else if(Pq.set&&Pq.set[k]!=null&&String(Pq.set[k]).toLowerCase()!==String(E('MC_SETDEF')[k]).toLowerCase())delete Pq.set[k];});E('mcSetApplyP')(Pq);E('mcSave')();}
  if(E('MC.cfg.ind').ma)E('mcInd')('ma');if(P().type!==type0)E('mcType')(type0);await T.wait(300);
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
// contract switch marks (need a switch on show), alert settings (need an alert), trade display (need the trade the chart is in)
T.condSweep2=async function(){const out={bad:[],ok:[],skip:[]};const e0=window._errs.length;const bad=s=>out.bad.push(s);
  const flip=async(k,v,name)=>{const r=await T.cond(k,v);if(/NO EFFECT/.test(r))bad((name||k)+': '+r);else out.ok.push(k);};
  const S=k=>E('mcS')(T.P())[k];
  try{
    await T.go('ES','5m','2026-12-14 05:30');{const P=T.P();const sw=()=>E('mcCcsAt')(P).filter(q=>new Date(P.bars[q].time*1000).toISOString().slice(0,10)==='2026-12-14')[0];let i=sw();if(i==null){await T.go('ES','5m','2026-12-10 11:00');await T.wait(500);i=sw();}   /* the loaded days may begin after the switch (31 December): go back a few more */ if(i==null)bad('no contract switch found on 12-14: '+JSON.stringify(E('mcCcsAt')(P).map(q=>new Date(P.bars[q].time*1000).toISOString().slice(0,16))));else{E('mcRange')(P,i-60,i+60);await T.wait(500);await flip('ccs',!S('ccs'),'ccs (switch on show)');await flip('ccsB',!S('ccsB'),'ccsB (switch on show)');}}
    // an alert line
    {const P=T.P(),m=E('mcMk')(P),B=P.bars,b=B[Math.round((P.lr.from+P.lr.to)/2)];const d={t:'hline',alert:1,p:[{t:b.time,v:b.close+3}]};E('mcAddD')(P,d);await T.wait(300);E('mcDSel')(null);await T.wait(200);
      await flip('alTag',!S('alTag'),'alTag (an alert on show)');const was=S('alTag');if(!was)await T.setOne('alTag',true);await flip('alC','#ff00aa','alC');
      const D=E('mcDGet')(m).find(x=>x.id===d.id);D.paused=1;E('mcDirtyM')(m);await T.wait(300);await flip('alAct',!S('alAct'),'alAct (a paused alert on show)');
      E('mcDSel')({m:m,id:d.id});E('mcDDel')();await T.wait(200);
      for(const k of ['alSound','alHide']){const w=S(k);await T.setOne(k,!w);if(S(k)===w)bad(k+' not stored');else out.ok.push(k+'(stored)');await T.setOne(k,w);}}
    // ledger arrows (Trades panel open): labels and profit text; then the chart opened on a trade the way the LEDGER opens it
    if(window._fakeTrades){const t=window._fakeTrades.find(q=>q.id==='t5');await T.laySweep(['1']);E('mcAct')(0);await T.go(t.symbol,'5m',t.date+' '+t.entryTime.slice(0,5));if(E('mcRlCur')()!=='tr'){E('mcRlSet')('tr');await T.wait(600);}
      await flip('execLbl',!S('execLbl'),'execLbl (ledger arrows on show)');await flip('pnl',S('pnl')==='pts'?'money':'pts','pnl (ledger arrows on show)');E('mcRlSet')('');await T.wait(300);
      await T.openTrade('t5');if(!T.P().tq)bad('chart opened on a trade has no trade on its pane');else{await flip('pos',!S('pos'),'pos (chart on a trade)');const ex=S('exec');await flip('exec',!ex,'exec (chart on a trade)');if(!ex)await T.setOne('exec',true);await flip('extl',!S('extl'),'extl (chart on a trade)');if(!ex)await T.setOne('exec',false);
        const off=T.tradeOnCandles().filter(q=>/OFF/.test(q));if(off.length)bad('trade not on its candles: '+off.join(' ; '));}
      E('mcClose')();await T.open();if(E('MC.T'))bad('still on the trade after reopening');}
  }catch(e){bad('condSweep2 stopped: '+e.message);}
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
})();
