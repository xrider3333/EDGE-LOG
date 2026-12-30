(function(){
// a ledger trade on every bar size: the best and worst price are the minute bars' own, ADJ on and off, in replay, and PREV / NEXT
T.excStep=async function(){const E=T.E,o={bad:[],n:0,rows:[]};await T.tradesReal();if(!E('mcAlive')()){await T.open({});await T.ready();}const MC=E('MC'),R=E('mcTrAll')().slice(),adj0=E('baOn')(),V=()=>E('mcVis')();
  // a trade that starts and ends inside 5-minute rows, and a night one, beside the seven
  for(const [a,b] of [['2026-12-15 10:03','2026-12-15 10:06'],['2026-12-16 19:42','2026-12-17 09:47'],['2026-12-17 10:11','2026-12-17 10:13']]){const y=R.find(q=>/MES/.test(q._label));R.push(Object.assign({},y,{_no:'RT:x'+a,_tid:'x'+a,_et:a,_xt2:b}));}
  const day=async(inst,d)=>(await window._runCmd('get_bars',{instrument:inst,timeframe:'1m',session:'eth',entry_time:d+' 12:00',exit_time:null,pad_sessions:0})).bars;
  try{for(const x of R){const d0=x._et.slice(0,10),d1=x._xt2.slice(0,10),n0=x._et.slice(11)>='18:00';let M=await day(x._pb.instrument,d1);if(d0!==d1&&!n0)M=(await day(x._pb.instrument,d0)).concat(M);
      const S=M.filter(b=>b.t.slice(0,16)>=x._et&&b.t.slice(0,16)<=x._xt2);if(S.length<2){o.bad.push(x._no+': only '+S.length+' minute bars, nothing tested');continue;}
      if(x._ep==null||/RT:x/.test(x._no)){x._ep=S[0].o;x._xp=S[S.length-1].o;}const lo=Math.min(...S.map(b=>b.l)),hi=Math.max(...S.map(b=>b.h));
      E('mcClose')();window._lwOpenReal(x,null,null);await T.wait(400);await T.ready(60000);if(E('baOn')())window._mcAdj();await T.wait(300);const i=V().length-1;E('mcAct')(i);E('MC').cfg.sync.tf=false;
      for(const tf of ['1m','5m','15m','1h','30m']){E('mcSetTf')(tf);await T.wait(150);await T.ready(60000);const P=E('MC.P')[i];if(!P.tq&&P.bars.length)E('mcTView')(P);for(let k=0;k<30&&!(P.tq&&P.tq.ex);k++)await T.wait(100);o.n++;const e=P.tq&&P.tq.ex,a=e?[Math.min(e.fav,e.adv),Math.max(e.fav,e.adv)]:null;if(!a||a[0]!==lo||a[1]!==hi)o.bad.push(x._no+' '+tf+': '+(a?a.join(' / '):'none')+', minute bars '+lo+' / '+hi);}
      if(n0&&d0!==d1){const P=E('MC.P')[i],w=E('mcEthP')(P);for(const nv of [!w,w]){E('mcEth')(P,nv);await T.wait(400);await T.ready(60000);for(const tf of ['1m','30m']){E('mcSetTf')(tf);await T.wait(150);await T.ready(60000);const Q=E('MC.P')[i];for(let k=0;k<30&&!(Q.tq&&Q.tq.ex);k++)await T.wait(100);o.n++;const e=Q.tq&&Q.tq.ex;if(!e||Math.min(e.fav,e.adv)!==lo||Math.max(e.fav,e.adv)!==hi)o.bad.push(x._no+' '+tf+(nv?' ETH':' RTH')+': '+(e?Math.min(e.fav,e.adv)+' / '+Math.max(e.fav,e.adv):'none')+', minute bars '+lo+' / '+hi);}}}
      window._mcAdj();await T.wait(400);{const P=E('MC.P')[i],e=P.tq&&P.tq.ex;o.n++;if(!e||Math.abs((Math.max(e.fav,e.adv)-Math.min(e.fav,e.adv))-(hi-lo))>0.01)o.bad.push(x._no+' ADJ on: '+(e?(Math.max(e.fav,e.adv)-Math.min(e.fav,e.adv)):'none')+' between best and worst, minute bars '+(hi-lo));}window._mcAdj();
      o.rows.push(x._no+' '+lo+' / '+hi);}
  }finally{if(E('baOn')()!==adj0)window._mcAdj();E('mcClose')();await T.open({});await T.ready();}return o;};
})();
