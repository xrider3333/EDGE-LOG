(function(){
// a click whose redraw is still on its way, then the window closed, opened again or taken over by another trade: nothing left over may run into the new chart
T.lateFrames=async function(a,b){const E=T.E,o={bad:[],n:0,rows:[]},e0=window._errs.length;const MC=E('MC');
  const act={'study on / off':()=>E('mcInd')('atr'),'volume study on / off':()=>{E('mcInd')('hvol');E('mcInd')('hvol');E('mcInd')('hvol');},'undo':()=>{E('mcInd')('atr');E('mcHistGo')(-1);},
    'Go to':()=>document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyG',key:'g',altKey:true,bubbles:true}))};
  const next={'close and open':async()=>{E('mcClose')();E('mcOpen')({});},'close':async()=>{E('mcClose')();await T.wait(120);E('mcOpen')({});}};
  for(const x in act)for(const y in next)for(const ms of [0,12]){const c0=window._errs.length;act[x]();if(ms)await T.wait(ms);await next[y]();await T.wait(200);await T.ready(60000);await T.wait(150);o.n++;
    const q=window._errs.slice(c0);if(q.length)o.bad.push(x+', then '+y+' after '+ms+' ms: '+q[0].slice(0,160));if(E('MC.cfg.ind').hvol){E('mcInd')('hvol');await T.wait(200);}if(E('MC.cfg.ind').atr){E('mcInd')('atr');await T.wait(300);}}
  // the emptied queue must not stay behind: it keeps the next trade from being entered in place
  E('mcInd')('atr');await T.wait(600);E('mcInd')('atr');await T.wait(900);o.n++;if(MC.drQ||MC.drT)o.bad.push('the redraw queue is still there after the last chart was drawn');
  return o;};
})();
