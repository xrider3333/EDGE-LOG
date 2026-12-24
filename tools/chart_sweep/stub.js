// the Browser pane is hidden now and then (the app shows another pane): to the page it always counts as on show, or it stops refreshing by design
try{Object.defineProperty(document,'hidden',{configurable:true,get:()=>window._hid===true});Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>window._hid===true?'hidden':'visible'});}catch(_e){}
(function(){
  window._stubN=0;window._stubLog=[];
  window._runCmd=function(a,p){window._stubN++;window._stubLog.push([a,p.instrument,p.timeframe,p.session,p.entry_time,p.pad_sessions,p.agg||'']);
    return fetch('/cmd/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p||{})}).then(r=>r.json()).then(r=>{if(!r||!r.ok)throw new Error((r&&r.error)||'failed');return r;});};
  const F=window.fetch;window._blocked=[];
  window.fetch=function(u,o){const s=String(u&&u.url||u);if(/:8791\//.test(s)&&o&&o.method&&o.method!=='GET'){window._blocked.push(s);return Promise.reject(new TypeError('blocked by test stub'));}return F.apply(this,arguments);};
  window._errs=[];window.addEventListener('error',e=>{window._errs.push(String(e.message)+' @'+e.lineno);});
  window.addEventListener('unhandledrejection',e=>{window._errs.push('rej: '+String(e.reason&&e.reason.message||e.reason));});
  const ce=console.error;console.error=function(){try{window._errs.push('ce: '+Array.from(arguments).map(String).join(' ').slice(0,300));}catch(_){}return ce.apply(console,arguments);};
})();
window.T={
  wait:ms=>new Promise(r=>setTimeout(r,ms)),
  E:s=>window._mcEval(s),
  async ready(to){const t0=Date.now();to=to||40000;await T.wait(300);for(;;){const s=window._mcState&&window._mcState();if(s&&s.lib&&s.panes.length&&s.panes.every(p=>p.chart&&!p.busy&&(p.bars>0||p.err)))break;if(Date.now()-t0>to)return 'TIMEOUT';await T.wait(200);}await T.wait(400);return Date.now()-t0;},
  async open(o){window._lwMulti(o||{});return await T.ready();},
  st(){const s=window._mcState();if(!s)return null;return {lay:s.lay,act:s.act,sync:s.sync,eth:s.eth,tz:s.tz,tool:s.tool,draw:s.draw,ind:Object.keys(s.ind).filter(k=>s.ind[k]).join(','),types:s.types.join(','),
    panes:s.panes.map(p=>p.sym+' '+p.tf+(p.eth?' E':' R')+' n='+p.bars+' lr='+(p.lr?p.lr.map(Math.round).join('-'):'-')+' last='+p.lastDay+(p.err?' ERR='+p.err:'')+(p.ps?' ps='+p.ps:'')+(p.sub?' sub='+p.sub:'')+' '+p.w+'x'+p.h),errs:window._errs.slice(-8)};},
  cfg(){try{return JSON.parse(localStorage.getItem('el_mc')||'null');}catch(e){return null;}},
  click(sel,root){const el=(root||document).querySelector(sel);if(!el)return false;el.click();return true;},
  set(el,v){if(el.type==='checkbox'){el.checked=!!v;el.dispatchEvent(new Event('change',{bubbles:true}));}else{el.value=v;el.dispatchEvent(new Event((el.type==='color'||el.hasAttribute('data-mccol'))||el.type==='range'?'input':'change',{bubbles:true}));if(el.type==='number'||el.type==='text')el.dispatchEvent(new Event('input',{bubbles:true}));}},
};
T.load=n=>new Promise((res,rej)=>{const s=document.createElement('script');s.src='/tools/chart_sweep/'+n+'.js?'+Date.now();s.onload=res;s.onerror=rej;document.head.appendChild(s);});
T.boot=async(o)=>{await T.wait(1500);const r=await T.open(o);return r;};
// the test tab is often a background tab of the pane: frames come ~1 a second there. Timers stand in for them.
(function(){let id=0;const m=new Map();window.requestAnimationFrame=cb=>{const k=++id;m.set(k,setTimeout(()=>{m.delete(k);try{cb(performance.now());}catch(e){window._errs.push('raf: '+(e&&e.message)+' '+String(e&&e.stack||'').split('\n')[1]);}},16));return k;};window.cancelAnimationFrame=k=>{clearTimeout(m.get(k));m.delete(k);};})();
window._R={};T.bg=(name,fn)=>{window._R[name]={done:false,t0:Date.now()};Promise.resolve().then(fn).then(v=>{window._R[name]={done:true,v:v,ms:Date.now()-window._R[name].t0};},e=>{window._R[name]={done:true,err:String(e&&e.stack||e)};});return 'started '+name;};
T.res=async(name,to)=>{const t0=Date.now();while(!(window._R[name]&&window._R[name].done)&&Date.now()-t0<(to||38000))await T.wait(250);const r=window._R[name];return r&&r.done?JSON.stringify(r):'RUNNING '+Math.round((Date.now()-r.t0)/1000)+'s';};
// a hidden pane slows timers ~5x: waits and frames ride a message pump instead (it only spins while something is waiting)
(function(){const ch=new MessageChannel();let q=[],on=false,id=0;const m=new Map();
  ch.port1.onmessage=()=>{const now=performance.now();const due=q.filter(x=>x.at<=now);q=q.filter(x=>x.at>now);due.forEach(x=>{try{x.fn(now);}catch(e){window._errs.push('pump: '+(e&&e.message)+' '+String(e&&e.stack||'').split('\n')[1]);}});if(q.length)ch.port2.postMessage(0);else on=false;};
  const add=(fn,ms)=>{const x={fn:fn,at:performance.now()+ms,id:++id};q.push(x);if(!on){on=true;ch.port2.postMessage(0);}return x.id;};
  T.wait=ms=>new Promise(r=>add(r,ms));
  window.requestAnimationFrame=cb=>add(cb,16);window.cancelAnimationFrame=k=>{q=q.filter(x=>x.id!==k);};
  T.timerTest=async()=>{const t0=performance.now();for(let i=0;i<20;i++)await T.wait(50);const a=Math.round(performance.now()-t0);const t1=performance.now();for(let i=0;i<10;i++)await new Promise(r=>setTimeout(r,50));return {pump:a,timers:Math.round(performance.now()-t1)};};
})();
// a hidden pane delivers no ResizeObserver callbacks (they ride the frames): the charts then never size a pane made while hidden
// (an oscillator pane stays 0 px wide). A polled stand-in: same callbacks, from a timer.
(function(){const all=new Set();const dpr=()=>window.devicePixelRatio||1;
  const size=el=>{const w=el.clientWidth,h=el.clientHeight;if(el.tagName==='CANVAS'||(!w&&!h)){const r=el.getBoundingClientRect();return [r.width,r.height];}const cs=getComputedStyle(el);return [w-parseFloat(cs.paddingLeft||0)-parseFloat(cs.paddingRight||0),h-parseFloat(cs.paddingTop||0)-parseFloat(cs.paddingBottom||0)];};
  const entry=(el,s)=>{const r=el.getBoundingClientRect();const box=[{inlineSize:s[0],blockSize:s[1]}];return {target:el,contentRect:{x:0,y:0,left:0,top:0,width:s[0],height:s[1],right:s[0],bottom:s[1]},contentBoxSize:box,borderBoxSize:[{inlineSize:r.width,blockSize:r.height}],devicePixelContentBoxSize:[{inlineSize:Math.round(s[0]*dpr()),blockSize:Math.round(s[1]*dpr())}]};};
  class RO{constructor(cb){this.cb=cb;this.m=new Map();all.add(this);}observe(el){if(!el||this.m.has(el))return;this.m.set(el,null);}unobserve(el){this.m.delete(el);}disconnect(){this.m.clear();all.delete(this);}
    _tick(){const out=[];this.m.forEach((was,el)=>{if(!el.isConnected)return;const s=size(el);if(!was||was[0]!==s[0]||was[1]!==s[1]){this.m.set(el,s);out.push(entry(el,s));}});if(out.length){try{this.cb(out,this);}catch(e){window._errs.push('ro: '+(e&&e.message));}}}}
  window._NativeRO=window.ResizeObserver;window.ResizeObserver=RO;window._roTick=()=>{all.forEach(o=>o._tick());};})();
// a hidden pane throttles the page's own timers (after some minutes down to one wake-up a minute): the charts then repaint a minute
// late and a control looks dead. Every timer and frame made from here on rides a worker's tick instead (workers are not throttled).
(function(){const q=new Map();let id=1e6;const now=()=>performance.now();
  const nat={st:window.setTimeout.bind(window),ct:window.clearTimeout.bind(window),si:window.setInterval.bind(window),ci:window.clearInterval.bind(window)};
  let last=now();window._tickGap=0;
  const run=()=>{const t=now();if(t-last>window._tickGap)window._tickGap=Math.round(t-last);last=t;const due=[];q.forEach((x,k)=>{if(x.at<=t)due.push([k,x]);});if(!due.length)return;due.sort((a,b)=>a[1].at-b[1].at||a[0]-b[0]);
    for(const d of due){const k=d[0],x=d[1];if(!q.has(k))continue;if(x.every!=null)x.at=t+Math.max(4,x.every);else q.delete(k);try{x.fn.apply(window,x.args);}catch(e){window._errs.push('timer: '+(e&&e.message)+' '+String(e&&e.stack||'').split('\n').slice(1,30).map(x=>x.trim().replace(/https?:.*\//,'')).join(' < '));}}};
  window.setTimeout=function(fn,ms){if(typeof fn!=='function')return nat.st(fn,ms);const k=++id;q.set(k,{fn:fn,args:Array.prototype.slice.call(arguments,2),at:now()+(+ms||0)});return k;};
  window.clearTimeout=k=>{if(q.has(k))q.delete(k);else nat.ct(k);};
  window.setInterval=function(fn,ms){if(typeof fn!=='function')return nat.si(fn,ms);const k=++id;q.set(k,{fn:fn,args:Array.prototype.slice.call(arguments,2),at:now()+(+ms||0),every:+ms||0});return k;};
  window.clearInterval=k=>{if(q.has(k))q.delete(k);else nat.ci(k);};
  const w=new Worker(URL.createObjectURL(new Blob(['setInterval(function(){postMessage(0)},8)'],{type:'text/javascript'})));w.onmessage=run;window._tw=w;window._tq=q;
  window.requestAnimationFrame=cb=>window.setTimeout(()=>cb(performance.now()),16);window.cancelAnimationFrame=k=>window.clearTimeout(k);
  T.wait=ms=>new Promise(r=>window.setTimeout(r,ms));
  T.timerTest=async()=>{const t0=performance.now();for(let i=0;i<20;i++)await T.wait(50);return {twenty50:Math.round(performance.now()-t0),maxTickGap:window._tickGap,pending:q.size};};
  window.setInterval(()=>window._roTick(),80);
})();
