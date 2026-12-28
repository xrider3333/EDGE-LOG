(function(){
// what was saved comes back, and only what a step changed goes back: indicator templates, a note's own settings, undo of a removed study, starred tools, 'Remove all' answered with Cancel, a hidden study added again
T.keepStep=async function(){const E=T.E,o={bad:[],n:0,rows:[]},e0=window._errs.length,MC=E('MC');const chk=(nm,ok,x)=>{o.n++;if(!ok)o.bad.push(nm+(x!==undefined?': '+JSON.stringify(x).slice(0,200):''));};
  const J=x=>JSON.parse(JSON.stringify(x==null?null:x)),A=()=>E('MC.P')[E('MC.act')],ip=(P,k)=>J((P.ip||{})[k]),rest=async()=>{await T.wait(350);await T.ready(60000);};
  const all=['ma','vwap','rsi','atr'];const ind=(k,on)=>{if(!!MC.cfg.ind[k]!==on)E('mcInd')(k);};
  const clean=async()=>{Object.keys(MC.cfg.ind).forEach(k=>ind(k,false));MC.P.forEach(P=>{P.ip={};P.hid={};P.rm={};P.vpane=false;P.oo=[];});all.forEach(k=>ind(k,true));await rest();};
  const conf0=window.confirm,fav0=J(MC.cfg.fav||[]),tp0=localStorage.getItem('el_mc_indtpl');
  try{
    // 1. a template: studies on their standard settings, one with its own, one hidden
    await clean();let P=A();E('mcIsVal')(P,'rsi','len',9);P.hid={vwap:true};E('mcDraw')(P,'stay');await rest();E('MC.menuShow')('ind');const nm=MC.ov.querySelector('[data-mctplname]');nm.value='sweep keep';E('mcItSave')();E('MC.menuShow')(null);
    const was={ma:ip(P,'ma'),rsi:ip(P,'rsi')};const L=E('mcIP')(P,'ma').long;E('mcIsVal')(P,'ma','long',L+31);E('mcIsVal')(P,'rsi','len',21);P.hid={ma:true};ind('atr',false);await rest();
    E('mcItLoad')('sweep keep');await rest();
    chk('template: a study saved on its standard settings',JSON.stringify(ip(P,'ma'))===JSON.stringify(was.ma),{now:ip(P,'ma'),saved:was.ma});chk('template: a study saved with its own settings',JSON.stringify(ip(P,'rsi'))===JSON.stringify(was.rsi),ip(P,'rsi'));
    chk('template: a study that was on show is on show',!(P.hid||{}).ma,P.hid);chk('template: a hidden study is hidden',!!(P.hid||{}).vwap,P.hid);chk('template: the studies themselves',all.every(k=>MC.cfg.ind[k]));
    chk('template: the line on the chart is the saved one',E('mcIP')(P,'ma').long===L,E('mcIP')(P,'ma').long);
    // settings of one chart are its own after a load
    {const Q=E('mcVis')().find(x=>x!==P);if(Q){E('mcIsVal')(P,'rsi','len',33);chk('template: the charts keep separate settings',E('mcIP')(Q,'rsi').len===9,E('mcIP')(Q,'rsi').len);}}
    // 2. a note's picture of the chart: studies on standard settings stay so when the owner changed them later
    await clean();P=A();E('mcIsVal')(P,'rsi','len',9);await rest();const sn=J(E('cnSnapOf')(P));E('mcIsVal')(P,'ma','long',L+31);E('mcIsVal')(P,'rsi','len',21);await rest();E('mcSave')();
    {const cfg=E('mcCfg')();E('cnSnapCfg')(cfg,sn);const p=cfg.panes[P.i];chk('note: a study saved on its standard settings',!(p.ip||{}).ma,(p.ip||{}).ma);chk('note: a study with its own settings',((p.ip||{}).rsi||{}).len===9,(p.ip||{}).rsi);
      chk('note: the owner setup is not touched',E('mcIP')(P,'ma').long===L+31);}
    // 3. undo of a removed study brings that study back and leaves later changes alone
    await clean();P=A();E('mcIndStep')(()=>E('mcIRm')(P.i,'atr'));await rest();E('mcIsVal')(P,'ma','long',L+31);ind('vol',true);P.hid=Object.assign({},P.hid,{vwap:true});await rest();
    const on=k=>!!MC.cfg.ind[k]&&!(P.rm||{})[k];chk('undo: removed',!on('atr'));E('mcUndo')();await rest();
    chk('undo: the study is back',on('atr'));chk('undo: a setting changed after the removal stays',E('mcIP')(P,'ma').long===L+31,E('mcIP')(P,'ma').long);chk('undo: a study added after the removal stays',on('vol'));chk('undo: a study hidden after the removal stays hidden',!!(P.hid||{}).vwap);
    E('mcRedo')();await rest();chk('redo: removed again',!on('atr'));chk('redo: the setting stays',E('mcIP')(P,'ma').long===L+31,E('mcIP')(P,'ma').long);chk('redo: the added study stays',on('vol'));E('mcUndo')();await rest();chk('undo again: back',on('atr'));
    // undo of a loaded template: settings, hidden and the order of the panes below as before
    await clean();P=A();E('mcIsVal')(P,'ma','long',L+7);P.oo=['atr','rsi'];P.hid={vwap:true};await rest();E('mcItLoad')('sweep keep');await rest();E('mcUndo')();await rest();
    chk('undo of a template: setting',E('mcIP')(P,'ma').long===L+7,E('mcIP')(P,'ma').long);chk('undo of a template: rsi standard again',!(P.ip||{}).rsi,(P.ip||{}).rsi);chk('undo of a template: order of the panes below',JSON.stringify(P.oo)==='["atr","rsi"]',P.oo);chk('undo of a template: hidden',!!(P.hid||{}).vwap&&!(P.hid||{}).ma,P.hid);
    // 4. starred tools: every star is still there after a reload
    {const ks=Object.keys(E('MC_DN')).filter(k=>k!=='measure'&&k!=='zoombox'&&k.indexOf('cur:')!==0&&k.charAt(0)!=='-');MC.cfg.fav=ks.slice(0,26);const c=E('mcCfg')(J(E('mcSnap')()));chk('stars after a reload',JSON.stringify(c.fav)===JSON.stringify(ks.slice(0,26)),c.fav.length);
      MC.cfg.fav=ks;chk('all stars after a reload',E('mcCfg')(J(E('mcSnap')())).fav.length===ks.length,ks.length);
      const F0=J(MC.cfg.fbar||null);for(const nk of [5,20,45,ks.length]){MC.cfg.fav=ks.slice(0,nk);MC.cfg.fbar={x:0.9,y:0.07,h:false};E('mcFav')();await T.wait(60);const bar=MC.ov.querySelector('[data-mcfbar]'),r=bar.getBoundingClientRect(),z=bar.parentNode.getBoundingClientRect(),bb=[...bar.querySelectorAll('button')].map(x=>x.getBoundingClientRect());
        chk('starred bar with '+nk+' tools stays in the chart area',bb.length===nk+1&&bb.every(x=>x.left>=z.left&&x.right<=z.right+1&&x.left>=r.left&&x.right<=r.right+1&&x.bottom<=r.bottom+1),[Math.round(r.width),Math.round(r.height),Math.round(z.width)]);if(nk<=20)chk('starred bar with '+nk+' tools: one row',r.height<40,r.height);}
      MC.cfg.fbar=F0||undefined;if(!F0)delete MC.cfg.fbar;MC.cfg.fav=fav0;E('mcFav')();}
    // 5. 'Remove drawings and indicators' answered with Cancel removes nothing; with OK both
    await clean();P=A();{const m=E('mcMk')(P),B=P.bars;window._mcWsT.draw(m,{id:'kp1',t:'hline',p:[{t:B[B.length-5].time,v:B[B.length-5].close}]});await T.wait(150);const has=()=>E('mcDGet')(m).some(d=>d.id==='kp1');
      const press=()=>{const b=MC.ov.querySelector('[data-mcdgb="del"]');if(b)b.click();const c=MC.ov.querySelector('[data-mcdelk="all"]');if(!c){o.bad.push('no Remove all button');return;}c.click();};
      window.confirm=()=>false;press();await rest();chk('Cancel: the drawing stays',has());chk('Cancel: the studies stay',all.every(on),all.filter(k=>!on(k)));
      window.confirm=()=>true;press();await rest();chk('OK: the drawings are gone',!has());chk('OK: the studies are gone',!Object.keys(MC.cfg.ind).some(k=>MC.cfg.ind[k]));}
    // 6. a study hidden with the eye, removed, and added again: it must be seen
    await clean();P=A();P.hid={ma:true};E('mcDraw')(P,'stay');await rest();ind('ma',false);await rest();ind('ma',true);await rest();chk('added again: on show',!!E('mcI')(P).ma&&!!P.ma1,P.hid);
    P.hid={ma:true};E('mcIndStep')(()=>E('mcIRm')(P.i,'ma'));await rest();E('mcInd')('ma',true);await rest();chk('removed from this chart and added again: on show',!!E('mcI')(P).ma,P.hid);
    // 7. a study put on or taken off with the Indicators menu is a step of Ctrl+Z
    await clean();P=A();{const mb=async k=>{E('MC.menuShow')('ind');await T.wait(60);const b=MC.ov.querySelector('[data-mcmenu="ind"] [data-mcind="'+k+'"]');if(!b){o.bad.push('no menu row '+k);return;}b.click();E('MC.menuShow')(null);await rest();};
      await mb('rsi');chk('menu: taken off',!on('rsi'));E('mcUndo')();await rest();chk('menu: undo puts it back',on('rsi'));chk('menu: undo leaves the others',all.every(on));await mb('cci');chk('menu: put on',on('cci'));E('mcUndo')();await rest();chk('menu: undo takes it off',!on('cci'));}
    await clean();P=A();E('mcOscAct')(P,'atr','del');await rest();chk('pane below deleted',!on('atr'));E('mcUndo')();await rest();chk('pane below: undo puts it back',on('atr'));
    P.vpane=true;ind('vol',true);await rest();E('mcOscAct')(P,'vol','del');await rest();chk('volume pane deleted',!P.vpane);E('mcUndo')();await rest();chk('volume pane: undo puts it back',P.vpane);P.vpane=false;
    // 8. Compare: the scale of before is remembered over a reload and in a note
    await clean();P=A();{const ps0=P.ps||'',c0=P.cmp||'';E('mcCmpSet')('');P.ps='log';E('mcPsApply')(P);const oth=Object.keys(E('BR_SYMS')).find(s=>E('mcMk')({sym:s})!==E('mcMk')(P));const plain=J(E('cnSnapOf')(P));E('mcCmpSet')(oth);await rest();
      const c=E('mcCfg')(J(E('mcSnap')())).panes[P.i];chk('compare: after a reload the scale of before is known',c.cmp===oth&&c.ps==='pct'&&c.psc==='log',[c.cmp,c.ps,c.psc]);
      {const g=E('mcCfg')();E('cnSnapCfg')(g,J(E('cnSnapOf')(P)));const z=g.panes[P.i];chk('compare: a note brings it back',z.cmp===oth&&z.ps==='pct'&&z.psc==='log',[z.cmp,z.ps,z.psc]);}
      {const g=E('mcCfg')();g.panes[P.i].cmp=oth;E('cnSnapCfg')(g,plain);const z=g.panes[P.i];chk('compare: a note without one has none',!z.cmp&&z.ps==='log',[z.cmp,z.ps]);}
      E('mcCmpSet')('');await rest();chk('compare: taken off, the scale is back',P.ps==='log',P.ps);P.ps=ps0;E('mcPsApply')(P);if(c0)E('mcCmpSet')(c0);await rest();}
    // 9. watchlist details follow every change of the newest bar; the data window has the numbers of every study with lines
    {const r0=E('mcRlCur')(),S=E('mcRlS')(),t0=S.otTab;window._mcWsT.rail('wl');await rest();P=A();E('mcRlDet')();const d=()=>(MC.ov.querySelector('[data-mcrldet]')||{}).textContent||'',lb=P.bars[P.bars.length-1],h0=lb.high,v0=lb.volume;
      lb.high=h0+987;E('mcRlDet')();chk('details: a new high at the same close',d().indexOf((h0+987).toFixed(2))>=0);lb.high=h0;lb.volume=v0+1;const w=MC.ov.querySelector('[data-mcrldet]')._sig;E('mcRlDet')();chk('details: new volume at the same close',MC.ov.querySelector('[data-mcrldet]')._sig!==w);lb.volume=v0;E('mcRlDet')();chk('details: back',d().indexOf((h0+987).toFixed(2))<0);
      ['atr','kc','dmi'].forEach(k=>ind(k,true));S.otTab='data';window._mcWsT.rail('ot');await rest();E('mcRlDraw')(2);await T.wait(200);const e=MC.ov.querySelector('[data-mcrlp]'),tx=e?e.textContent:'',t=lb.time,f=v=>(+v).toFixed(2);
      const av=P.oscAt[t].atr[0],kv=P.gsAt.kc[t],dv=P.oscAt[t].dmi;chk('data window: ATR',tx.indexOf(f(av))>=0,f(av));chk('data window: Keltner, three lines',kv.length===3&&kv.every(v=>tx.indexOf(f(v))>=0),kv);chk('data window: DMI',dv.every(v=>v==null||tx.indexOf(f(v))>=0),dv);chk('data window: no study without numbers',tx.indexOf('drawn on the chart')<0);
      {P.hid=Object.assign({},P.hid,{atr:true});E('mcDraw')(P,'stay');S.otTab='tree';E('mcRlDraw')(2);await T.wait(100);const row=k=>MC.ov.querySelector('[data-mcrlp] [data-mceye="'+k+'"][data-mcpi="'+P.i+'"]');chk('object tree: every study that is on has its row',Object.keys(MC.cfg.ind).filter(k=>MC.cfg.ind[k]&&!(P.rm||{})[k]).every(row),Object.keys(MC.cfg.ind).filter(k=>MC.cfg.ind[k]&&!row(k)));
        const b=row('atr');if(b)b.click();await rest();chk('object tree: a hidden ATR comes back',!(P.hid||{}).atr&&(P.sub||[]).some(x=>x.k==='atr'),P.hid);E('mcIsOpen')(P.i,'atr');await T.wait(60);const ti=MC.ov.querySelector('[data-mcisn]');chk('settings title of ATR',!!ti&&ti.textContent.indexOf('ATR')===0,ti&&ti.textContent);E('mcIsClose')(false);}
      ['kc','dmi'].forEach(k=>ind(k,false));S.otTab=t0;window._mcWsT.rail(r0||'');}
    // 10. a 10s chart that shows 1m bars for an old day is a 10s chart again on the next market
    await clean();P=A();{const s0=P.sym,t0=P.tf;E('mcSetSym')('MES');await rest();E('mcSetTf')('10s');await rest();P=A();E('mcJumpLoad')(P,Date.UTC(2025,5,10,15)/1000,()=>{});for(let k=0;k<200&&(P.jumpD||!P.tfWas);k++)await T.wait(100);chk('old day on a 10s chart: 1m bars',P.tf==='1m'&&P.tfWas==='10s',[P.tf,P.tfWas]);
      E('mcSetSym')('MNQ');await rest();chk('next market: 10s again',P.sym==='MNQ'&&P.tf==='10s'&&!P.tfWas,[P.sym,P.tf,P.tfWas]);E('mcSetSym')(s0);await rest();E('mcSetTf')(t0);await rest();}
  }catch(e){o.bad.push('stopped: '+String(e&&e.stack||e).slice(0,300));}
  window.confirm=conf0;MC.cfg.fav=fav0;if(tp0==null)localStorage.removeItem('el_mc_indtpl');else localStorage.setItem('el_mc_indtpl',tp0);await clean();Object.keys(MC.cfg.ind).forEach(k=>ind(k,false));await rest();
  if(window._errs.length>e0)o.bad.push('page errors: '+window._errs.slice(e0).join(' | ').slice(0,300));return o;};
})();
