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
})();
