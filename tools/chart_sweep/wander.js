(function(){const E=T.E;
// repeatable chance: the same seed gives the same walk
T.rng=seed=>{let a=(seed>>>0)||1;return ()=>{a=(a+0x6D2B79F5)|0;let t=Math.imul(a^(a>>>15),1|a);t=(t+Math.imul(t^(t>>>7),61|t))^t;return ((t^(t>>>14))>>>0)/4294967296;};};
T.shuffle=(L,seed)=>{const r=T.rng(seed),A=L.slice();for(let i=A.length-1;i>0;i--){const j=Math.floor(r()*(i+1)),x=A[i];A[i]=A[j];A[j]=x;}return A;};
// a random walk through the chart: clicks in an order nobody thought of, some of them faster than the chart loads. After every few clicks the
// chart settles and what is on screen must belong together; at the end the chart is closed and opened and must come back the same
T.wander=async function(seed,secs){const o={bad:[],n:0,checks:0,seed:seed};const R=T.rng(seed),MC=()=>E('MC'),pick=L=>L[Math.floor(R()*L.length)],log=[],e0=window._errs.length,T0=Date.now();let want=null;
  const A=()=>MC().P[MC().act],FUT=['NQ','ES','MNQ','MES'],SY=FUT.concat(['NQ','ES','RTY','YM','QQQ','SPY','GLD']),TFS=['1m','5m','15m','30m','1h','2h','4h','D','W','M'],LAY=['1','2','3','4','2r','3c','3T','5','6','8','9'],keys=Object.keys(E('MC_IPD'));
  const bad=x=>{if(o.bad.length<12)o.bad.push('['+log.slice(-10).join(' > ')+'] '+x);};
  const act={sym:()=>{const s=pick(SY);E('mcSetSym')(s);want={i:MC().act,sym:s,tf:want&&want.i===MC().act?want.tf:null};return s;},
    tf:()=>{const t=FUT.indexOf(A().sym)>=0&&R()<0.2?'10s':pick(TFS),no=E('TFMIN')[t]<(E('TFMIN')[A().src.base]||1);E('mcSetTf')(t);if(no)return t+' (not held)';want={i:MC().act,sym:want&&want.i===MC().act?want.sym:null,tf:t};return t;},
    lay:()=>{const k=pick(LAY);E('mcLay')(k);want=null;return k;},pane:()=>{const n=E('mcVis')().length,i=Math.floor(R()*n);E('mcAct')(i);want=null;return i;},
    ind:()=>{const k=pick(keys);E('mcInd')(k);return k+(E('MC.cfg.ind')[k]?' on':' off');},range:()=>{const k=pick(['1D','5D','1M','3M','1Y']);E('mcRng')(k);want=null;return k;},
    newest:()=>{E('mcNav')(A(),'x');return '';},goto:()=>{const d=pick(['2026-12-09','2026-12-16','2026-11-27','2026-10-14','2026-06-10','2025-09-17']);E('mcGoto')(d);return d;},
    eth:()=>{E('mcEth')(null,null);return '';},adj:()=>{E('mcAdj')();return '';},scale:()=>{const k=pick(['log','pct','log','pct']);E('mcPs')(k);return k;},type:()=>{const k=pick(['candles','hollow','bars','line','area','ha']);E('mcType')(k);return k;},
    rail:()=>{const k=pick(['wl','al','ot','nt','tr','']);E('mcRlSet')(k);return k;},
    zoom:()=>{const P=A(),l=P.lr;if(!l||!(P.bars||[]).length)return '-';const w=(l.to-l.from)*(R()<0.5?0.5:1.7),c=(l.from+l.to)/2;E('mcRange')(P,c-w/2,c+w/2);return Math.round(w);},
    replay:()=>{const P=A(),n=(P.bars||[]).length;if(E('MC.R').on){if(R()<0.4){E('mcRStop')(true);return 'stop';}E('mcRStep')(R()<0.7?1:-1);return 'step';}if(n<60||P.busy)return '-';E('mcRStart')(P,n-5-Math.floor(R()*40));return 'start';},
    draw:()=>{const P=A(),B=P.bars||[];if(P.busy||B.length<20)return '-';const m=E('mcMk')(P),js=()=>JSON.stringify(E('mcDGet')(m)),a=js(),b=B[B.length-10];E('mcDHist')(m);E('mcAddD')(P,{t:'hline',p:[{t:b.time,v:b.close}]});const c=js();if(a===c)bad('a line drawn is not stored');E('mcUndo')();if(js()!==a&&JSON.parse(js()).length!==JSON.parse(a).length)bad('undo after a line: '+JSON.parse(js()).length+' drawings, before '+JSON.parse(a).length);return m;}};
  const W=['sym','sym','tf','tf','tf','lay','pane','pane','ind','ind','range','range','newest','goto','goto','eth','adj','scale','type','rail','zoom','zoom','replay','replay','replay','draw'];
  const settle=async()=>{if(await T.ready(60000)==='TIMEOUT'){bad('did not settle in 60 s: '+T.st().panes.join(' ; '));return false;}for(let k=0,c=0;k<300&&c<6;k++){await T.wait(100);c=E('mcVis')().some(P=>P.busy||P.pend||P.jumpD)?0:c+1;}return true;};
  const look=()=>{o.checks++;const V=E('mcVis')(),TF=E('TFMIN');if(want){const P=MC().P[want.i];if(P){if(want.sym&&P.sym!==want.sym)bad('chosen market '+want.sym+', shown '+P.sym);if(want.tf&&(P.tfAsk||P.tfWas||P.tf)!==want.tf&&!P.err)bad('chosen bar size '+want.tf+', shown '+P.tf);}}
    V.forEach(P=>{const B=P.bars||[],nm='pane '+(P.i+1)+' '+P.sym+' '+P.tf;if(P.err){if(!(TF[P.tf]<1&&E('BR_SYMS')[P.sym][1]))bad(nm+': '+String(P.err).slice(0,120));return;}if(!B.length){bad(nm+': no bars, no message');return;}
      let up=true,hl=true,mn=1e9;for(let i=0;i<B.length;i++){const b=B[i];if(i){const d=b.time-B[i-1].time;if(d<=0)up=false;mn=Math.min(mn,d);}if(b.high<Math.max(b.open,b.close)-1e-6||b.low>Math.min(b.open,b.close)+1e-6)hl=false;}
      if(!up)bad(nm+': bars out of order or twice');if(!hl)bad(nm+': a bar with its close outside high and low');const s=Math.round((TF[P.tf]||1)*60);if(TF[P.tf]<1440&&mn<s)bad(nm+': bars '+mn+' s apart');
      const l=P.chart&&P.chart.timeScale().getVisibleLogicalRange();if(l&&(l.to<0||l.from>B.length))bad(nm+': the view shows no bars, '+Math.round(l.from)+' to '+Math.round(l.to)+' of '+B.length);
      if((P.sub||[]).some(x=>!E('MC.cfg.ind')[x.k]))bad(nm+': a lower pane of a study that is off');});
    const Rr=E('MC.R');if(Rr.on){const P=MC().P[Rr.lead],B=P&&P.bars||[];if(B.length&&TF[P.tf]<1440&&B[B.length-1].time>Rr.T)bad('replay stands before the newest bar shown');}
    if(window._errs.length>e0+(o.err||0)){bad('page error: '+window._errs.slice(e0+(o.err||0)).join(' | ').slice(0,300));o.err=window._errs.length-e0;}};
  E('MC.cfg').sync.sym=false;E('MC.cfg').sync.tf=false;
  while(Date.now()-T0<secs*1000&&o.bad.length<12){const burst=1+Math.floor(R()*5);for(let k=0;k<burst;k++){const w=pick(W);let r='';try{r=act[w]();}catch(e){bad(w+': '+(e&&e.message));}log.push(w+(r===''||r==null?'':' '+r));o.n++;await T.wait(R()<0.5?20+R()*150:300+R()*700);}
    if(await settle())look();}
  // closed and opened again: the same chart
  if(E('MC.R').on)E('mcRStop')(true);if(E('mcRlCur')())E('mcRlSet')('');await settle();E('mcSave')();const a=JSON.parse(JSON.stringify(E('mcSnap')()));E('mcClose')();await T.wait(300);await T.open({});await settle();const df=T.deepDiff(a,JSON.parse(JSON.stringify(E('mcSnap')())));if(df.length)bad('closed and opened: '+df.slice(0,6).join(' ; '));o.checks++;o.log=log.slice(-30).join(' > ');return o;};
})();
