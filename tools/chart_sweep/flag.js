(function(){const E=T.E;
// One dismissed flag = one individual check. T.flagInd(pi,k,key,ty) changes ONE control of study k and reports
//  data : how many loaded bars / series points / line options changed in the chart's own data
//  view : the bar window it then moved to (one that holds a changed bar or level), and whether the picture changed there
//  first: whether any of it was inside the view the sweep was looking at (the reason for the flag)
const ctl=async(pi,k,key,ty)=>{if(!E('MC.isBox'))E('mcIsOpen')(pi,k,'in');await T.wait(60);for(const tab of ['in','st','vis']){const tb=E('MC.isBox').querySelector('[data-mcist="'+tab+'"]');if(!tb)continue;tb.click();await T.wait(50);const el=E('MC.isBox').querySelector('[data-mcik="'+key+'"][data-mcit="'+ty+'"]');if(el)return el;}return null;};
const put=async(pi,k,key,ty,v)=>{const el=await ctl(pi,k,key,ty);if(!el)throw new Error('no control '+k+'.'+key+'('+ty+')');T.set(el,v);if(ty==='col'||ty==='alpha')el.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(450);};
const val=async(pi,k,key,ty)=>{const el=await ctl(pi,k,key,ty);return el.type==='checkbox'?el.checked:el.value;};
// everything the study puts in the chart's data: candle colours, volume colours, each of its line series (options + points), canvas lists
const snap=(pi,k)=>{const P=E('MC.P')[pi],o={};try{o.cs=P.cs.data().map(d=>d.color||'');}catch(e){o.cs=[];}o.vd=(P.vdat||[]).map(d=>d.color||'');
  o.ser={};const G=P.gsS||{};Object.keys(G).filter(q=>q.indexOf(k+'.')===0).forEach(q=>{const lk=q.slice(k.length+1),s=G[q];if(!s||!s.options)return;let op={},n=0,pts=[];try{op=s.options();pts=s.data();n=pts.length;}catch(e){}o.ser[lk]={color:op.color,w:op.lineWidth,vis:op.visible,n:n,pts:pts};});
  o.zz=JSON.stringify(P.zz||null).length;o.txt=JSON.stringify(P.gsTxt||[]);o.lsr=JSON.stringify(P.lsrMk||[]).length;return o;};
const cmp=(a,b)=>{const r={bars:[],ser:[]};const n=Math.max(a.cs.length,b.cs.length);for(let i=0;i<n;i++)if(a.cs[i]!==b.cs[i]||a.vd[i]!==b.vd[i])r.bars.push(i);
  Object.keys(Object.assign({},a.ser,b.ser)).forEach(lk=>{const x=a.ser[lk]||{},y=b.ser[lk]||{};if(x.color!==y.color||x.w!==y.w||x.vis!==y.vis||x.n!==y.n)r.ser.push(lk);});
  r.zz=a.zz!==b.zz;r.txt=a.txt!==b.txt;r.lsr=a.lsr!==b.lsr;return r;};
// a window of bars where line lk of study k runs through the candles' own price range
const lvlWin=(pi,pts,w)=>{const P=E('MC.P')[pi],B=P.bars;const at={};pts.forEach(p=>{if(p&&p.value!=null)at[p.time]=p.value;});let best=null;
  for(let i=w;i<B.length-w;i+=Math.max(1,w>>1)){const v=at[B[i].time];if(v==null)continue;let lo=1e18,hi=-1e18;for(let q=i-w;q<=i+w;q++){lo=Math.min(lo,B[q].low);hi=Math.max(hi,B[q].high);}if(v>lo&&v<hi){best=i;break;}}return best;};
// the picture standing still: three equal looks in a row (a chart that is still settling after a move changes by itself: that was read as
// 'the setting works' until 12-23, and it hid a setting that nothing reads)
T.still=async function(pi,ms){let a=T.probe(pi),n=0;for(let q=0;q<40;q++){await T.wait(ms||180);const b=T.probe(pi);if(T.diff(a,b).length)n=0;else if(++n>=2)return b;a=b;}return null;};
// a setting works when: put again unchanged = same picture; changed = another picture on the canvas (a label text alone does not count); put back = the first picture again
T.proof=async function(pi,set,was,nv){for(let t=0;t<3;t++){await set(was);const p0=await T.still(pi);await set(was);const pz=await T.still(pi);if(!p0||!pz||T.diff(p0,pz).length)continue;
  await set(nv);const p1=await T.still(pi);if(!p1)continue;if(T.diff(p0,p1).indexOf('cv')<0)return false;await set(was);const p2=await T.still(pi);if(p2&&!T.diff(p0,p2).length){await set(nv);return true;}}return null;};
T.flagInd=async function(pi,k,key,ty,opt){opt=opt||{};const P=()=>E('MC.P')[pi];const out={flag:k+'.'+key+'('+ty+')',pane:T.st().panes[pi]};const e0=window._errs.length;
  if(!E('MC.cfg.ind')[k]){E('mcInd')(k);await T.wait(700);}
  // the opening range is a box from 09:30 to 16:00 at one price: a 10s chart of the afternoon does not hold it, so look at its start
  if(k==='orb'&&opt.at==null){const L=P().orbs||[];if(L.length)opt=Object.assign({},opt,{at:Math.max(46,L[L.length-1].i0+20)});}
  const first=opt.first||{from:P().lr.from,to:P().lr.to};
  // a line's colour / width show only while the line is on
  let onKey=null,onWas=null;if(/[CW]$/.test(key)&&(ty==='col'||ty==='alpha'||ty==='w')){const oe=await ctl(pi,k,key.slice(0,-1)+'On','chk');if(oe){onKey=key.slice(0,-1)+'On';onWas=oe.checked;if(!onWas)await put(pi,k,onKey,'chk',true);}}
  // what the control hangs on (a colour that is fully see-through by default, a colour set used in another mode): set first, put back after
  const preWas=[];for(const pr of (opt.pre||[])){if(pr[0]===key&&pr[1]===ty)continue;const pe=await ctl(pi,k,pr[0],pr[1]);if(!pe)continue;preWas.push([pr[0],pr[1],pe.type==='checkbox'?pe.checked:pe.value]);await put(pi,k,pr[0],pr[1],pr[2]);}
  if(preWas.length)out.pre=(opt.pre||[]).map(q=>q[0]+'='+q[2]).join(', ');
  const was=await val(pi,k,key,ty);let nv;const el=await ctl(pi,k,key,ty);
  if(ty==='chk')nv=!was;else if(ty==='col')nv=String(was).toLowerCase()==='#ff00aa'?'#00aaff':'#ff00aa';else if(ty==='alpha')nv=String(+was>50?25:90);else if(ty==='sel'||ty==='w'){nv=Array.from(el.options).map(o=>o.value).filter(v=>v!==was)[0];}else nv=String(+was+3);
  if(T.flagNv[k+'.'+key]!=null)nv=T.flagNv[k+'.'+key];
  const s0=snap(pi,k);await put(pi,k,key,ty,nv);const s1=snap(pi,k);const d=cmp(s0,s1);
  out.from=was;out.to=nv;out.stored=String(E('mcIP')(P(),k)[key]);
  out.data={bars:d.bars.length,series:d.ser,marks:d.zz||d.lsr,labels:d.txt};
  // where to look
  let c=null,why='';const lk=key.replace(/(On|C|W)$/,'');
  if(d.bars.length){const inFirst=d.bars.filter(i=>i>=first.from&&i<=first.to).length;out.first=inFirst+' of '+d.bars.length+' changed bars were inside the sweep view '+Math.round(first.from)+'-'+Math.round(first.to);c=d.bars[Math.floor(d.bars.length/2)];why='changed bar '+c;}
  else{const sv=(s1.ser[lk]&&s1.ser[lk].pts.length?s1.ser[lk]:s0.ser[lk]);if(sv&&sv.pts.length){c=lvlWin(pi,sv.pts,40);why=c==null?'':'line '+lk+' inside the candles at bar '+c;
      const B=P().bars,at={};sv.pts.forEach(p=>{at[p.time]=p.value;});let lo=1e18,hi=-1e18,vv=null;for(let q=Math.max(0,Math.floor(first.from));q<=Math.min(B.length-1,Math.ceil(first.to));q++){lo=Math.min(lo,B[q].low);hi=Math.max(hi,B[q].high);if(at[B[q].time]!=null)vv=at[B[q].time];}
      out.first='sweep view prices '+lo+'-'+hi+', line '+lk+' there at '+(vv==null?'no value':Math.round(vv*100)/100)+((vv!=null&&(vv<lo||vv>hi))?' = off the price range':'');}}
  if(c==null&&opt.at!=null){c=opt.at;why='given bar '+c;}
  // a level that never crosses the loaded candles (a far pivot) or a label at the last bar: the chart's price scale is stretched to
  // hold it with a see-through helper line (the same as dragging the price axis), then the control is judged there
  let aux=null;if(c==null){const B=P().bars,n=B.length;let v=null,cc=null;const sv=(s1.ser[lk]&&s1.ser[lk].pts.length?s1.ser[lk]:s0.ser[lk]);
    if(sv&&sv.pts.length){const at={};sv.pts.forEach(p=>{if(p&&p.value!=null)at[p.time]=p.value;});for(let x=Math.max(46,n-60);x>45&&v==null;x-=20){if(at[B[x].time]!=null){v=at[B[x].time];cc=x;}}}
    else if(d.txt){let tx=[];try{tx=JSON.parse(s0.txt).concat(JSON.parse(s1.txt));}catch(e){}const e1=tx.find(q=>q&&q[2]!=null);if(e1){v=e1[2];cc=Math.max(46,Math.min(n-1,e1[1])-40);}}
    if(v!=null){try{aux=P().chart.addLineSeries({color:'rgba(0,0,0,0)',lineWidth:1,lastValueVisible:false,priceLineVisible:false,crosshairMarkerVisible:false});const a0=Math.max(0,cc-45),a1=Math.min(n-1,cc+45);const dd=[];for(let q=a0;q<=a1;q++)dd.push({time:B[q].time,value:v});aux.setData(dd);c=cc;why='level '+(Math.round(v*100)/100)+' ('+lk+') brought onto the price scale at bar '+cc+': it never crosses the loaded candles';}catch(e){aux=null;}}}
  // marks with no bar list (structure breaks, zones, a channel): walk the loaded bars window by window until the picture answers
  if(c==null&&opt.scan&&!(s1.ser[lk]||s0.ser[lk])){   // (a line that never crosses the loaded candles needs another chart, not a walk)
    const n=P().bars.length,lr0={from:P().lr.from,to:P().lr.to},st=Math.max(60,Math.floor(n/24));for(let x=n-46;x>40&&c==null;x-=st){await put(pi,k,key,ty,was);E('mcRange')(P(),x-45,x+45);await T.wait(400);if(await T.proof(pi,v=>put(pi,k,key,ty,v),was,nv)){c=x;why='bar '+x+' (found by walking the chart)';}}
    E('mcRange')(P(),lr0.from,lr0.to);await T.wait(200);await put(pi,k,key,ty,nv);}
  if(c!=null){const lr0={from:P().lr.from,to:P().lr.to};
    await put(pi,k,key,ty,was);E('mcRange')(P(),Math.max(0,c-45),c+45);await T.wait(400);const pr=await T.proof(pi,v=>put(pi,k,key,ty,v),was,nv);
    out.view={where:why,range:[Math.max(0,c-45),c+45],pictureChanged:pr===true,still:pr!==null};E('mcRange')(P(),lr0.from,lr0.to);await T.wait(200);
    if(aux){try{P().chart.removeSeries(aux);}catch(e){}aux=null;}}
  else out.view={where:'no bar or level of this kind in the loaded data',pictureChanged:null};
  // put everything back
  await put(pi,k,key,ty,was);if(onKey&&onWas===false)await put(pi,k,onKey,'chk',false);
  for(const pr of preWas.reverse())await put(pi,k,pr[0],pr[1],pr[2]);
  const sEnd=snap(pi,k),back=cmp(s0,sEnd);out.restored=!back.bars.length&&!back.ser.length;
  if(E('MC.isBox')){const okb=E('MC.isBox').querySelector('[data-mcisok]');if(okb)okb.click();await T.wait(100);}
  if(window._errs.length>e0)out.errs=window._errs.slice(e0).join(' | ').slice(0,300);
  out.ok=!!(out.view.pictureChanged&&(d.bars.length||d.ser.length||d.zz||d.lsr||d.txt||out.view.pictureChanged));return out;};
// the condition each standing study row hangs on
// a step big enough to show: a volume threshold of 23 for 20 moves no mark on most charts, Daily for Auto is the same thing on 15m
T.flagNv={'zz.dev':'0.2',/* 5 to 8 % changes nothing in a quiet fortnight */'lsr.thr':'0','piv.back':'2','piv.tf':'Weekly','svp.va':'30'};
T.flagPre=function(q){if(/^ma\.(short|SC|SW)\(/.test(q))return [['SOn','chk',true]];if(/^zz\.depth\(/.test(q))return [['dev','num','0.2']];if(/^hvol\.hc\d\(/.test(q))return [['mode','sel','Heatmap']];let m=/^hvol\.((?:uc|dc)\d)\(col\)$/.exec(q);if(m)return [[m[1],'alpha','90']];if(/^hvol\.L1(On|W)\(/.test(q))return [['L1C','alpha','90']];if(/^hvol\.L1C\(col\)$/.test(q))return [['L1On','chk',true],['L1C','alpha','90']];return null;};
// One drawing-dialog row that changed nothing in the sweep, checked on its own in the state where it must show:
//  "Always show stats"  : a stat ticked and the drawing NOT selected (selected, the stats show anyway)
//  a stat box           : the drawing in the middle of the view
//  a fib level / value  : the fib squeezed so every level lies inside the view, the level ticked
T.flagDraw=async function(pi,q){const m0=/^(.+?)\.(\w+) (data-mcd\w+)="([^"]*)"$/.exec(q);const out={flag:q};if(!m0){out.error='cannot read the flag';return out;}const t=m0[1],tab=m0[2],attr=m0[3],v=m0[4];
  const P=()=>E('MC.P')[pi],m=E('mcMk')(P()),e0=window._errs.length;const d=T.mkD(P(),t,1,{});
  if(E('MC_FIBD')[t]){const B=P().bars,lr=P().lr;let hi=-1e9,lo=1e9;for(let i=Math.max(0,Math.floor(lr.from));i<=Math.min(B.length-1,Math.ceil(lr.to));i++){hi=Math.max(hi,B[i].high);lo=Math.min(lo,B[i].low);}const mid=(hi+lo)/2,sp=(hi-lo)*0.035;d.p[0].v=mid-sp;d.p[1].v=mid;if(d.p[2])d.p[2].v=mid-sp*0.5;}
  E('mcAddD')(P(),d);await T.wait(250);
  const box=()=>document.querySelector('[data-mcddlg]');
  const open=async()=>{E('mcDSel')({m:m,id:d.id});await T.wait(60);E('mcDDlg')();await T.wait(90);const tb=box()&&box().querySelector('[data-mcddt="'+tab+'"]');if(!tb)throw new Error('no '+tab+' tab');tb.click();await T.wait(70);};
  const ok=async()=>{const b=box()&&box().querySelector('[data-mcddo]');if(b)b.click();await T.wait(90);};const desel=async()=>{E('mcDSel')(null);await T.wait(350);};
  const fire=el=>{el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));};
  const tick=async(sel,on)=>{const el=box()&&box().querySelector(sel);if(!el)throw new Error('no control '+sel);if(el.checked!==on){el.checked=on;fire(el);await T.wait(200);}};
  const late=async(p0)=>{if(!p0)return false;let p1=T.probe(pi);for(let k=0;k<8&&!T.diff(p0,p1).length;k++){await T.wait(200);p1=T.probe(pi);}return T.diff(p0,p1).length>0;};
  try{let p0;
    if(attr==='data-mcdk'&&v==='sa'){await open();await tick('[data-mcdstk="pr"]',true);await tick('[data-mcdk="sa"]',false);await ok();await desel();p0=await T.still(pi);await open();await tick('[data-mcdk="sa"]',true);await ok();await desel();out.changed=await late(p0);out.where='a stat ticked, the drawing not selected (selected, the stats show anyway)';}
    else if(attr==='data-mcdstk'){await open();await tick('[data-mcdstk="'+v+'"]',false);p0=await T.still(pi);await tick('[data-mcdstk="'+v+'"]',true);out.changed=await late(p0);out.where='the drawing in the middle of the view, selected';}
    else if(attr==='data-mcdfl'){await open();await tick('[data-mcdfl="'+v+'"]',false);p0=await T.still(pi);await tick('[data-mcdfl="'+v+'"]',true);out.changed=await late(p0);out.where='the fib squeezed so the level lies inside the view';}
    else if(attr==='data-mcdflv'){await open();await tick('[data-mcdfl="'+v+'"]',true);p0=await T.still(pi);const el=box().querySelector('[data-mcdflv="'+v+'"]');el.value=String(Math.round((+el.value+0.07)*1000)/1000);fire(el);await T.wait(200);out.changed=await late(p0);out.where='the fib squeezed so the level lies inside the view, the level ticked';}
    else out.error='no check written for this kind of control';
  }catch(e){out.error=String(e.message||e);}
  if(box())await ok();E('mcDSel')({m:m,id:d.id});await T.wait(40);E('mcDDel')();await T.wait(80);E('mcDSel')(null);
  if(window._errs.length>e0)out.errs=window._errs.slice(e0).join(' | ').slice(0,300);return out;};
// several flags of one study, the study switched off again at the end
T.flagSet=async function(pi,k,list,opt){const r=[];const was=!!E('MC.cfg.ind')[k];const first={from:E('MC.P')[pi].lr.from,to:E('MC.P')[pi].lr.to};for(const it of list){try{r.push(await T.flagInd(pi,k,it[0],it[1],Object.assign({first:first},opt||{})));}catch(e){r.push({flag:k+'.'+it[0]+'('+it[1]+')',error:String(e.message||e)});}}
  if(!was&&E('MC.cfg.ind')[k]){E('mcInd')(k);await T.wait(200);}return r;};
})();
