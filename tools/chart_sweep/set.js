// chart settings sweep: every data-mcsk control of every tab
(function(){
const E=T.E;
const hash=s=>{let h=0;for(let i=0;i<s.length;i++){h=(h*31+s.charCodeAt(i))|0;}return h;};
T.probe=function(pi){const P=E('MC.P')[pi];const o={};
  try{const c=P.chart.options();o.chart=JSON.stringify([c.layout,c.grid,c.crosshair,c.rightPriceScale,c.timeScale&&[c.timeScale.rightOffset,c.timeScale.borderVisible,c.timeScale.borderColor],c.watermark,c.localization&&String(c.localization.timeFormatter)]);}catch(e){o.chart='ERR '+e.message;}
  try{o.series=JSON.stringify(P.cs.options());}catch(e){o.series='ERR';}
  try{o.dom=hash(P.el.outerHTML.replace(/<canvas[^>]*>/g,''));}catch(e){}
  try{o.cv=Array.from(P.el.querySelectorAll('canvas')).map(c=>{try{return hash(c.toDataURL());}catch(e){return 0;}}).join(',');}catch(e){}
  try{o.lv=Object.keys(P.lvL||{}).join(',')+'|'+(P.tpl||[]).length;}catch(e){}
  try{o.ov=hash(document.querySelector('[data-mcgrid]').getAttribute('style')||'')+'|'+hash((document.querySelector('[data-mcpsg]')||{outerHTML:''}).outerHTML);}catch(e){}
  try{const ts=P.chart.timeScale();o.axis=hash(JSON.stringify(P.chart.options().localization||{}))+'|'+E('MC.cfg.tz');}catch(e){}
  return o;};
T.diff=(a,b)=>Object.keys(a).filter(k=>a[k]!==b[k]);
T.setSweep=async function(pi,opts){opts=opts||{};const out={noEffect:[],notStored:[],errors:[],n:0,tabs:{}};const MC=E('MC');
  if(MC.act!==pi)E('mcAct')(pi);await T.wait(200);
  const tabs=E('MC_SETT').map(t=>t[0]);
  for(const tab of tabs){E('mcSetOpen')(tab);await T.wait(120);let box=E('MC.setBox');if(!box){out.errors.push('no box '+tab);continue;}
    const keys=Array.from(new Set(Array.from(box.querySelectorAll('[data-mcsk]')).map(e=>e.getAttribute('data-mcsk'))));out.tabs[tab]=keys.length;
    for(const k of keys){box=E('MC.setBox');if(!box){E('mcSetOpen')(tab);await T.wait(80);box=E('MC.setBox');}
      const els=()=>Array.from(E('MC.setBox').querySelectorAll('[data-mcsk="'+k+'"]'));let el=els()[0];if(!el){out.errors.push('gone '+k);continue;}
      const P=E('MC.P')[pi];const was=el.type==='checkbox'?el.checked:el.value;let nv;
      if(el.type==='checkbox')nv=!was;else if(el.tagName==='SELECT'){const os=Array.from(el.options).map(o=>o.value).filter(v=>v!==was);nv=os[(opts.pick||0)%os.length];}
      else if((el.type==='color'||el.hasAttribute('data-mccol')))nv=was.toLowerCase()==='#ff00aa'?'#00aaff':'#ff00aa';else if(el.type==='range')nv=String((+was>50)?10:90);else if(el.type==='number')nv=String(+was===25?35:25);else nv=was+'x';
      // the candle colours only show with their part on; a colour next to an off checkbox is still tested (its part is switched on first)
      const p0=T.probe(pi);await T.wait(30);
      const e0=window._errs.length,s0=JSON.stringify(P.set||{});T.set(el,nv);await T.wait(opts.ms||260);let p1=T.probe(pi);for(let q=0;q<7&&!T.diff(p0,p1).length;q++){await T.wait(180);p1=T.probe(pi);}out.n++;
      {const A=JSON.parse(s0),B=E('MC.P')[pi].set||{},ch=Array.from(new Set(Object.keys(A).concat(Object.keys(B)))).filter(q=>JSON.stringify(A[q])!==JSON.stringify(B[q])&&q!==k&&!((k==='vg'||k==='hg')&&q==='grid'));if(ch.length)(out.also=out.also||[]).push(tab+'.'+k+' also changed '+ch.join(','));}
      const d=T.diff(p0,p1);if(!d.length)out.noEffect.push(tab+'.'+k+'='+nv);
      if(window._errs.length>e0)out.errors.push(k+': '+window._errs.slice(e0).join(' | '));
      // stored?
      const cur=(k==='tz')?E('MC.cfg.tz'):(k==='sess')?(E('mcEthP')(P)?'eth':'rth'):(k==='sessTo')?(E('MC.cfg.ethAll')?'all':'one'):E('mcS')(P)[k];
      const el2=els()[0];const shown=el2?(el2.type==='checkbox'?el2.checked:el2.value):null;
      if((el.type==='color'||el.hasAttribute('data-mccol'))){if(E('mcHexOf')(String(cur)).toLowerCase()!==nv)out.notStored.push(k+' cur='+cur+' want='+nv);}
      else if(String(cur)!==String(nv))out.notStored.push(k+' cur='+cur+' want='+nv);
      if(el2&&String(shown).toLowerCase()!==String(nv).toLowerCase())out.notStored.push('control '+k+' shows '+shown+' want '+nv);
      if(opts.keep)continue;
      // put it back
      const el3=els()[0];if(el3){if((el.type==='color'||el.hasAttribute('data-mccol'))){const b=E('MC.setBox').querySelector('[data-mcsreset="'+k+'"]');if(b)b.click();else{const Pq=E('MC.P')[pi];if(Pq.set){delete Pq.set[k];E('mcSetApplyP')(Pq);}}}else T.set(el3,was);await T.wait(60);}
    }
    E('mcSetClose')(opts.keep?true:false);await T.wait(150);}
  return out;};
})();
