(function(){
// the last place the chart is sent to wins: two clicks in a row (reads slowed) must end where the second click alone ends
T.LASTP=[['1Y','5D'],['1Y','newest'],['All','1D'],['1M','1Y'],['near','newest'],['near','far'],['1Y','near'],['1Y','far'],['15m','far'],['far','5D'],['1Y','15m'],['trade','5D'],['1M','trade']];
T.lastWins=async function(pairs){const E=T.E,o={bad:[],n:0,rows:[]};await T.laySweep(['1']);E('mcAct')(0);const P=T.P(),iso=x=>new Date(x*1000).toISOString().slice(0,16);
  const calm=async()=>{for(let k=0,c=0;k<300&&c<9;k++){await T.wait(100);c=(P.busy||P.pend||P.jumpD||!P.loaded)?0:c+1;}};
  const day=n=>{let d=E('addDay')(E('etToday')(),-n);while([0,6].indexOf(new Date(d+'T12:00:00Z').getUTCDay())>=0)d=E('addDay')(d,-1);return d;};const near=day(9),far=day(70);
  const act={'1Y':()=>E('mcRng')('1Y'),'5D':()=>E('mcRng')('5D'),'1M':()=>E('mcRng')('1M'),'1D':()=>E('mcRng')('1D'),'All':()=>E('mcRng')('All'),newest:()=>E('mcNav')(P,'x'),near:()=>E('mcGoto')(near),far:()=>E('mcGoto')(far),'15m':()=>E('mcSetTf')('15m'),trade:()=>E('cnGo')(null,{sym:'NQ',tf:'5m',barNy:far+'T11:05:00'})};
  const base=async()=>{if(E('MC.R').on)E('mcRStop')(true);if(P.sym!=='NQ'){E('mcSetSym')('NQ');await T.wait(200);await calm();}if(P.tf!=='5m'){E('mcSetTf')('5m');await T.wait(200);await calm();}P.src.setTf('5m');E('mcSetSym')('ES');await T.wait(150);await calm();E('mcSetSym')('NQ');await T.wait(150);await calm();E('mcNav')(P,'x');await T.wait(300);await calm();};
  const st=()=>{const B=P.bars,l=P.lr;return {tf:P.tf,a:B[Math.max(0,Math.min(B.length-1,Math.round(l.from)))].time,b:B[Math.max(0,Math.min(B.length-1,Math.round(l.to)))].time,j:!!P.jumped};};
  const slow=ms=>{const s=P.src,k=['load','loadAt','more'],f={},own={};k.forEach(q=>{own[q]=Object.prototype.hasOwnProperty.call(s,q);f[q]=s[q];if(typeof f[q]==='function')s[q]=async function(){await new Promise(r=>setTimeout(r,ms));return f[q].apply(this,arguments);};});return ()=>k.forEach(q=>{if(own[q])s[q]=f[q];else delete s[q];});};
  for(const [x,y] of (pairs||T.LASTP)){
    await base();act[x]();await T.wait(500);await calm();await T.wait(900);await calm();act[y]();await T.wait(500);await calm();await T.wait(900);await calm();const w=st();await base();
    const un=slow(600);try{act[x]();await T.wait(350);act[y]();await T.wait(1500);await calm();await T.wait(1500);await calm();}finally{un();}const g=st();o.n++;const tol=Math.max(3*(E('TFMIN')[w.tf]||1)*60,(w.b-w.a)*0.06),at=v=>Date.parse(v+'T11:05:00Z')/1000,day0=y==='near'?at(near):(y==='far'||y==='trade')?at(far):null,
      // a range button: the same view. A place (newest, a day, a trade): there, and never wider than after slow clicks (the ended click may not have set its zoom)
      same=Math.abs(g.a-w.a)<=tol&&Math.abs(g.b-w.b)<=tol,place=y==='newest'?Math.abs(g.b-w.b)<=tol:day0!=null&&g.a<=day0&&g.b>=day0-86400&&w.a<=day0,ok=y==='15m'?g.tf==='15m':g.tf===w.tf&&(same||(place&&(g.b-g.a)<=(w.b-w.a)*1.05));
    const x1=x+' then '+y+': '+g.tf+' '+iso(g.a)+' to '+iso(g.b)+(ok?'':', clicked slowly '+w.tf+' '+iso(w.a)+' to '+iso(w.b));o.rows.push(x1);if(!ok)o.bad.push(x1);}
  await base();return o;};
})();
