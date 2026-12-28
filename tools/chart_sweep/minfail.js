(function(){
// the minute read of a ledger trade fails on a chart of 5 minutes and up: no figure and a line that says so, never the rows' figure; read again later it is right.
// _runCmd is the page's one door to the bars, so a refusal there is a real failed read
T.minFail=async function(){const E=T.E,o={bad:[],n:0},chk=(n,ok,x)=>{o.n++;if(!ok)o.bad.push(n+(x!==undefined?': '+JSON.stringify(x).slice(0,160):''));},MC=E('MC');await T.tradesReal();const x=E('mcTrAll')().find(q=>/MES/.test(q._label)&&q._et.slice(0,10)===q._xt2.slice(0,10))||E('mcTrAll')()[0];const rc=window._runCmd;let on='',n=0;
  const V=()=>{const L=E('mcVis')();return L[L.length-1];};
  window._runCmd=(c,b,...r)=>{if(on&&c==='get_bars'&&b&&b.timeframe==='1m'){n++;if(on==='err')return Promise.reject(new Error('the PC did not answer'));if(on==='none')return Promise.reject(new Error('no bars in the padded window'));}return rc(c,b,...r);};
  const open=async m=>{E('mcClose')();await T.wait(200);E('brMemo').clear();E('brMiss').clear();on='';window._lwOpenReal(x,null,null);await T.wait(400);await T.ready(60000);E('mcAct')(V().i);E('MC').cfg.sync.tf=false;on=m;n=0;E('brMemo').clear();E('brMiss').clear();E('MC.T').min={};E('mcSetTf')('1h');await T.wait(150);await T.ready(60000);E('mcSetTf')('15m');await T.wait(150);await T.ready(60000);const P=V();if(!P.tq&&P.bars.length)E('mcTView')(P);return P;};
  const words=P=>{const out=[],g=P.oc.getContext('2d'),f=g.fillText;g.fillText=function(t){out.push(String(t));return f.apply(this,arguments);};try{E('mcPaint')(P);}finally{delete g.fillText;}return out.join(' | ');};
  try{for(const m of ['err','none']){const P=await open(m);let w='',early=0;for(let k=0;k<100;k++){w=words(P);if(P.tq&&P.tq.exNo)break;if(P.tq&&P.tq.ex)early++;await T.wait(150);}chk(m+': no figure while reading',!early,early);
      chk(m+': no figure',!!P.tq&&!P.tq.ex,P.tq&&P.tq.ex);chk(m+': the chart says so',/not known/.test(w)&&!/MFE/.test(w),w);if(m==='err')chk('asked three times',n>=3,n);
      on='';E('brMemo').clear();E('brMiss').clear();const z=Object.values(E('MC.T').min)[0];z.fail=Date.now()-31000;E('mcTPrep')(P);for(let k=0;k<100&&!(P.tq&&P.tq.ex);k++)await T.wait(100);w=words(P);chk(m+': read again later: the figure is there',!!(P.tq&&P.tq.ex)&&/MFE/.test(w)&&!/not known/.test(w)&&!/bars\)/.test(w),w);}
  }catch(e){o.bad.push('stopped: '+String(e&&e.stack||e).slice(0,300));}finally{on='';window._runCmd=rc;E('mcClose')();await T.open({});await T.ready();}return o;};
})();
