(function(){const E=T.E;
T.deepDiff=function(a,b,p,out){out=out||[];p=p||'';if(a===b)return out;const ta=Object.prototype.toString.call(a),tb=Object.prototype.toString.call(b);
  if(ta!==tb||(typeof a!=='object')||a===null||b===null){out.push(p+': '+JSON.stringify(a)+' -> '+JSON.stringify(b));return out;}
  const ks=new Set(Object.keys(a).concat(Object.keys(b)));ks.forEach(k=>{if(out.length<60)T.deepDiff(a[k],b[k],p+'.'+k,out);});return out;};
// put the chart into a state far from the defaults, save it, and keep the snapshot for after the reload
T.persistSet=async function(v){v=v||0;const MC=E('MC');const syms=['NQ','ES','RTY','YM','QQQ','MNQ','MES','SPY','GLD'],tfs=['1m','5m','15m','1h','D','W','30m','2h','4h','M','3m','10m','2m'],tys=['hollow','bars','line','area','ha','candles'];
  MC.cfg.sync.sym=false;MC.cfg.sync.tf=false;MC.cfg.sync.time=!!(v&1);MC.cfg.sync.range=false;MC.cfg.sync.xh=!(v&2);
  E('mcLay')(['4','6','3','8','2','9'][v%6]);await T.wait(300);await T.ready();
  const n=E('mcCnt')();
  for(let i=0;i<n;i++){E('mcAct')(i);await T.wait(50);E('mcSetSym')(syms[(i+v)%syms.length]);E('mcSetTf')(tfs[(i+v*3)%tfs.length]);await T.wait(100);}
  await T.ready(60000);
  for(let i=0;i<n;i++){E('mcAct')(i);await T.wait(40);const P=MC.P[i];E('mcType')(tys[(i+v)%tys.length]);if(i%3===0)E('mcPs')('log');if(i%3===1)E('mcPs')('pct');
    if(i%2)P.inv=true;if(i%4===2)P.sl=true;P.eth=(i+v)%2===0;P.legCs=P.legC=(i%2===0);
    P.set={ohlc:true,vg:true,mT:12+i,bgT:'solid',bgc:'#101820',pdc:'both',symLbl:'both',dfmt:'ymd',tfmt:'12',txtS:12};
    P.ip={ma:{short:7+i,type:'SMA'},rsi:{len:9},atr:{vm:false}};P.hid={vol:true};P.rm={hvol:true};}
  // studies: some overlays and oscillators, an order of the oscillator panes
  ['rsi','atr','cci','bb','vwap','kc','obv'].forEach(k=>{if(!MC.cfg.ind[k])E('mcInd')(k);});await T.wait(600);
  E('mcAct')(0);await T.wait(100);const P0=MC.P[0];try{E('mcOscAct')(P0,'atr','up');await T.wait(200);E('mcOscAct')(P0,'obv','up');await T.wait(200);E('mcOscAct')(P0,'obv','up');}catch(e){window._errs.push('osc '+e.message);}
  MC.cfg.tz=['CT','UTC','PT','MT'][v%4];MC.cfg.ethAll=false;MC.cfg.dmag=true;MC.cfg.dmagM='strong';MC.cfg.dstay=true;MC.cfg.cur='dot';MC.cfg.fav=['trend','hline','rect'];
  if(!(v&4)&&E('baOn')())E('mcAdj')();
  E('mcRlSet')(['al','ot','nt','tr','wl'][v%5]);await T.wait(300);
  E('mcSave')();const s=JSON.stringify(E('mcSnap')());localStorage.setItem('_t_persist',s);localStorage.setItem('_t_rail',localStorage.getItem('el_mc_rail')||'');return {n:n,oo:P0.oo,sub:(P0.sub||[]).map(o=>o.k),len:s.length,errs:window._errs.slice(-5)};};
T.persistCheck=function(){const a=JSON.parse(localStorage.getItem('_t_persist')),b=JSON.parse(JSON.stringify(E('mcSnap')()));const d=T.deepDiff(a,b);const r0=localStorage.getItem('_t_rail'),r1=localStorage.getItem('el_mc_rail');
  return {diff:d,rail:r0===r1?'same':r0+' -> '+r1,sub0:(E('MC.P')[0].sub||[]).map(o=>o.k),cur:E('mcRlCur')(),errs:window._errs.slice(-5)};};
})();
