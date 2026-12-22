(function(){const E=T.E;const Q=s=>E('MC.ov').querySelector(s);
const own=()=>({mc:localStorage.getItem('el_mc'),dr:Object.keys(localStorage).filter(k=>k.indexOf('el_mc_draw_')===0).sort().map(k=>k+'='+localStorage.getItem(k)).join('\n')});
const wsReady=async()=>{const t0=Date.now();for(;;){const w=window._mcWs();if(w&&w.in&&w.in.ready)break;if(Date.now()-t0>60000)return 'WS TIMEOUT';await T.wait(200);}await T.ready(60000);return 'ok';};
const view=()=>({lay:E('MC.cfg.lay'),ind:Object.keys(E('MC.cfg.ind')).filter(k=>E('MC.cfg.ind')[k]).sort().join(','),panes:E('mcVis')().map(p=>p.sym+' '+p.tf+' '+p.type).join('|'),ip:JSON.stringify(E('mcVis')().map(p=>p.ip||{})),oo:JSON.stringify(E('mcVis')().map(p=>p.oo||[]))});
// kind 'n' (a note id) or 't' (a ledger trade number): go in, change things, leave, come back
T.wsSweep=async function(kind,id,opts){opts=opts||{};const out={bad:[],ok:[]};const bad=s=>out.bad.push(s);const e0=window._errs.length;
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}
  const o0=own(),v0=view();const m0=E('mcMk')(E('MC.P')[E('MC.act')]);const d0=JSON.stringify(window._mcWsT.draws(m0));
  window._mcWsGo(kind,id);if(await wsReady()!=='ok'){bad('did not get into the item');return out;}
  const w=window._mcWs().in;out.name=w.name;if(!Q('[data-mcwschip]'))bad('no tag at the bottom');else if(Q('[data-mcwschip]').textContent.trim()!==w.name)bad('tag text '+Q('[data-mcwschip]').textContent);
  const o1=own();if(o1.mc!==o0.mc||o1.dr!==o0.dr)bad('going in changed the owner setup');
  if(!E('mcPh')()&&E('mcRlCur')()!==(kind==='t'?'tr':'nt'))bad('panel not open on the item list: '+E('mcRlCur')());
  const st0=JSON.stringify(window._mcWs().stored);
  // change: an indicator on, one of its inputs, a drawing, an oscillator order
  const P=E('MC.P')[E('MC.act')],m=E('mcMk')(P);const ik=opts.ind||'cci';const had=!!E('MC.cfg.ind')[ik];if(!had)window._mcWsT.ind(ik);await T.wait(300);
  const B=P.bars,b=B[Math.max(0,B.length-30)];const did='t'+Date.now();window._mcWsT.draw(m,{id:did,t:'hline',p:[{t:b.time,v:b.close}]});await T.wait(200);
  window._mcWsFlush();await T.wait(200);const vIn=view(),dIn=JSON.stringify(window._mcWsT.draws(m));
  const o2=own();if(o2.mc!==o0.mc)bad('a change inside wrote the owner layout');if(o2.dr!==o0.dr)bad('a drawing inside wrote the owner drawings');
  if(JSON.stringify(window._mcWs().stored)===st0)bad('the change inside was not kept for the item');
  // leave by the x: the owner setup is back exactly
  Q('[data-mcwsx]').click();await T.wait(300);await T.ready(60000);if(window._mcWs().in)bad('still in the item after x');
  const v1=view();Object.keys(v0).forEach(k=>{if(v0[k]!==v1[k])bad('after leaving, '+k+' differs: '+v0[k].slice(0,80)+' -> '+v1[k].slice(0,80));});
  if(JSON.stringify(window._mcWsT.draws(m0))!==d0)bad('after leaving, the owner drawings differ');
  const o3=own();if(o3.dr!==o0.dr)bad('leaving changed the stored owner drawings');
  {const a=JSON.parse(o0.mc||'{}'),c=JSON.parse(o3.mc||'{}');const dd=T.deepDiff(a,c).filter(x=>!/^rl|^wl/.test(x));if(dd.length)bad('leaving changed the stored owner layout: '+dd.slice(0,5).join('; '));}
  if(Q('[data-mcwschip]'))bad('tag still shown after leaving');
  // back in: what was changed is there
  window._mcWsGo(kind,id);if(await wsReady()!=='ok'){bad('did not get back into the item');return out;}
  const v2=view();if(!E('MC.cfg.ind')[ik])bad('back in: indicator '+ik+' is gone');if(!window._mcWsT.draws(E('mcMk')(E('MC.P')[E('MC.act')])).some(d=>d.id===did||(d.t==='hline'&&Math.abs(d.p[0].v-b.close)<1e-6)))bad('back in: the drawing is gone');
  ['lay','panes','oo'].forEach(k=>{if(vIn[k]!==v2[k])bad('back in, '+k+' differs: '+vIn[k].slice(0,90)+' -> '+v2[k].slice(0,90));});
  // leave by closing the panel
  if(E('mcPh')()){await window._mcWsLeave();}else Q('[data-mcrlb="'+(kind==='t'?'tr':'nt')+'"]').click();await T.wait(300);await T.ready(60000);if(window._mcWs().in)bad('still in the item after closing the panel');
  const v3=view();Object.keys(v0).forEach(k=>{if(v0[k]!==v3[k])bad('after closing the panel, '+k+' differs');});
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));out.stored=window._mcWs().stored;return out;};
// item to item without leaving (v98.06 speed round 7: in-place entry): each item keeps its own studies, the owner setup is untouched
// through all of it and is back exactly after the last leave; fast hops end on the last item asked for
T.wsHop=async function(a,b,nid,opts){opts=opts||{};const out={bad:[],ok:[]};const bad=s=>out.bad.push(s);const e0=window._errs.length;
  if(window._mcWs().in){await window._mcWsLeave();await T.ready(60000);}
  const o0=own(),v0=view();const on=k=>!!E('MC.cfg.ind')[k];const X=opts.x||'atr',Y=opts.y||'obv';
  const go=async(kind,id,tag)=>{window._mcWsGo(kind,id);if(await wsReady()!=='ok'){bad(tag+': did not get into the item');return false;}await T.wait(300);const w=window._mcWs().in;if(!w||String(w.id)!==String(id)||w.kind!==kind){bad(tag+': the chart is in '+JSON.stringify(w&&[w.kind,w.id])+', wanted '+kind+' '+id);return false;}
    const chip=Q('[data-mcwschip]');if(!chip||chip.textContent.trim()!==w.name)bad(tag+': the tag at the bottom reads '+(chip?chip.textContent.trim():'nothing')+', the item is '+w.name);
    const ps=E('mcVis')().filter(p=>p.chart&&!(p.bars||[]).length);if(ps.length)bad(tag+': '+ps.length+' chart(s) without bars');return true;};
  const setInd=async(k,want)=>{if(on(k)!==want){window._mcWsT.ind(k);await T.wait(350);}window._mcWsFlush();await T.wait(150);};
  // A: X on, Y off
  if(!await go('t',a,'A'))return out;await setInd(X,true);await setInd(Y,false);const pA=view().panes;
  // straight to B: its own setup, Y on, X off
  if(!await go('t',b,'A to B'))return out;await setInd(Y,true);await setInd(X,false);
  {const o=own();if(o.mc!==o0.mc||o.dr!==o0.dr)bad('A to B wrote the owner setup');}
  // straight to the note, then back to A, B
  if(nid){if(!await go('n',nid,'B to note'))return out;}
  if(!await go('t',a,'back to A'))return out;if(!on(X))bad('back in A: its study '+X+' is gone');if(on(Y))bad('back in A: it shows '+Y+', which was switched on in B');if(view().panes!==pA)bad('back in A: charts differ: '+pA.slice(0,80)+' -> '+view().panes.slice(0,80));
  if(!await go('t',b,'A to B again'))return out;if(!on(Y))bad('back in B: its study '+Y+' is gone');if(on(X))bad('back in B: it shows '+X+', which belongs to A');
  // fast hops, no waiting in between: the last one wins
  window._mcWsGo('t',a);await T.wait(30);window._mcWsGo('t',b);await T.wait(30);if(nid){window._mcWsGo('n',nid);await T.wait(30);}window._mcWsGo('t',a);
  if(await wsReady()!=='ok')bad('fast hops: did not settle');await T.wait(800);await T.ready(60000);{const w=window._mcWs().in;if(!w||String(w.id)!==String(a))bad('fast hops ended in '+JSON.stringify(w&&[w.kind,w.id])+', wanted t '+a);else{if(!on(X))bad('fast hops: A lost '+X);if(on(Y))bad('fast hops: A shows '+Y);}}
  // leave: the owner setup is back exactly, in the page and in the store
  Q('[data-mcwsx]').click();await T.wait(400);await T.ready(60000);if(window._mcWs().in)bad('still in an item after x');
  const v1=view();Object.keys(v0).forEach(k=>{if(v0[k]!==v1[k])bad('after leaving, '+k+' differs: '+v0[k].slice(0,80)+' -> '+v1[k].slice(0,80));});
  const o3=own();if(o3.dr!==o0.dr)bad('the hops changed the stored owner drawings');{const p=JSON.parse(o0.mc||'{}'),c=JSON.parse(o3.mc||'{}');const dd=T.deepDiff(p,c).filter(x=>!/^\.?(rl|wl)/.test(x));if(dd.length)bad('the hops changed the stored owner layout: '+dd.slice(0,5).join('; '));}
  if(Q('[data-mcwschip]'))bad('tag still shown after leaving');
  if(window._errs.length>e0)bad('errors: '+window._errs.slice(e0).join(' | ').slice(0,400));return out;};
})();
