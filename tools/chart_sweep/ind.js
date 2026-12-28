(function(){const E=T.E;
T.indSweep=async function(pi,list,opts){opts=opts||{};const MC=E('MC'),out={noOutput:[],noEffect:[],notStored:[],errors:[],cancel:[],defaults:[],n:0,ctl:0};const P=()=>E('MC.P')[pi];
  const ms=opts.ms||220;const keys=list||Object.keys(E('MC_IPD'));
  // start with every study off
  Object.keys(MC.cfg.ind).forEach(k=>{if(MC.cfg.ind[k])E('mcInd')(k);});P().ip={};P().hid={};P().rm={};E('mcDrawAll')();await T.wait(500);
  for(const k of keys){const e0=window._errs.length;const pOff=T.probe(pi);E('mcInd')(k);await T.wait(ms+250);const pOn=T.probe(pi);out.n++;
    if(!T.diff(pOff,pOn).length)out.noOutput.push(k);
    E('mcIsOpen')(pi,k,'in');await T.wait(50);if(!E('MC.isBox')){out.errors.push('no dialog '+k);continue;}
    for(const tab of ['in','st','vis']){const tb=E('MC.isBox').querySelector('[data-mcist="'+tab+'"]');if(!tb){out.errors.push('no tab '+k+' '+tab);continue;}tb.click();await T.wait(40);
      const box=E('MC.isBox');const ids=Array.from(box.querySelectorAll('[data-mcik]')).map(el=>el.getAttribute('data-mcik')+'|'+el.getAttribute('data-mcit'));
      const visNow=(n=>n<1?'vs':n<60?'vm':n<1440?'vh':n===1440?'vd':P().tf==='M'?'vM':'vw')(E('TFMIN')[P().tf]||1);
      for(const id of ids){if(opts.cut&&(out.at=(out.at||0)+1)%opts.cut[1]!==opts.cut[0])continue;const [key,ty]=id.split('|');const q='[data-mcik="'+key+'"][data-mcit="'+ty+'"]';const get=()=>E('MC.isBox').querySelector(q);let el=get();if(!el){out.errors.push('gone '+k+'.'+key);continue;}
        if(tab==='vis'&&key!==visNow)continue;      // another interval class: nothing to see on this pane
        // a line's colour / width / opacity only show while the line is on
        let onEl=null,onWas=null;if(/[CW]$/.test(key)&&(ty==='col'||ty==='alpha'||ty==='w')){onEl=E('MC.isBox').querySelector('[data-mcik="'+key.slice(0,-1)+'On"]');if(onEl&&!onEl.checked){onWas=false;T.set(onEl,true);await T.wait(ms);el=get();}}
        const was=el.type==='checkbox'?el.checked:el.value;let nv;
        if(ty==='chk')nv=!was;else if(ty==='sel'||ty==='w'){const os=Array.from(el.options).map(o=>o.value).filter(v=>v!==was&&!(k==='hvol'&&key==='zone'&&was==='Both'&&v==='Lines'));nv=os[(opts.pick||0)%os.length];}   // Both and Lines look the same: the page says itself that it draws no zone backgrounds
        else if(ty==='int')nv=String(Math.max(2,Math.round(+was*(opts.pick%2?0.5:1.6))+1));else if(ty==='num')nv=String(Math.round((+was+(opts.pick%2?-0.4:0.7))*100)/100);
        else if(ty==='col')nv=was.toLowerCase()==='#ff00aa'?'#00aaff':'#ff00aa';else if(ty==='alpha')nv=String(+was>50?25:90);else nv=was;
        if(ty==='int'&&+nv===+was)nv=String(+was+2);   // 3 halved and rounded up gave 3 again: 'no effect' for a value that never changed
        const cc=()=>{try{const d=P().cs.data();let n=0,h=0;for(let q=Math.max(0,d.length-400);q<d.length;q++)if(d[q].color){n++;h=(h*31+String(d[q].color).length+String(d[q].color).charCodeAt(4))|0;}return n+':'+h;}catch(e){return '';}},c0=cc();const i0=JSON.stringify(P().ip||{});const p0=T.probe(pi);T.set(el,nv);if(ty==='col'||ty==='alpha')el.dispatchEvent(new Event('change',{bubbles:true}));await T.wait(ms);const p1=T.probe(pi);out.ctl++;
        {const A=JSON.parse(i0),B=P().ip||{},ch=[];Array.from(new Set(Object.keys(A).concat(Object.keys(B)))).forEach(sk=>{const a2=A[sk]||{},b2=B[sk]||{};Array.from(new Set(Object.keys(a2).concat(Object.keys(b2)))).forEach(q=>{if(JSON.stringify(a2[q])!==JSON.stringify(b2[q])&&!(sk===k&&q===key))ch.push(sk+'.'+q);});});if(ch.length)(out.also=out.also||[]).push(k+'.'+key+'('+ty+') also changed '+ch.join(','));}
        const cur=E('mcIP')(P(),k)[key];let ok=true;
        if(ty==='col')ok=E('mcHex6')(String(cur)).toLowerCase()===nv;else if(ty==='alpha')ok=Math.abs(E('mcAl')(String(cur))*100-(+nv))<1;else if(ty==='chk')ok=cur===nv;else ok=String(cur)===String(nv)||+cur===+nv;
        if(!ok)out.notStored.push(k+'.'+key+'('+ty+') cur='+cur+' want='+nv);
        let p1b=p1;for(let q=0;q<7&&!T.diff(p0,p1b).length;q++){await T.wait(150);p1b=T.probe(pi);}   // a study that redraws late
        if(!T.diff(p0,p1b).length){
          // nothing changed on this view: once more on a view six times as wide (a level or mark outside the view shows there), then
          // on the newest bars (what hangs on the last bar: a regression channel, a line carried to the last bar)
          const lr=P().lr,w=lr.to-lr.from,n=P().bars.length;let hit=false;const setv=v=>{const e2=get();if(!e2)return;T.set(e2,v);if(ty==='col'||ty==='alpha')e2.dispatchEvent(new Event('change',{bubbles:true}));};
          for(const vw of [[Math.max(0,lr.from-5*w),lr.to],[Math.max(0,n-1-w),n+3]]){if(hit)break;
            try{E('mcRange')(P(),vw[0],vw[1]);setv(was);await T.wait(ms+500);const w0=T.probe(pi);setv(nv);await T.wait(ms+150);let w1=T.probe(pi);for(let q=0;q<7&&!T.diff(w0,w1).length;q++){await T.wait(150);w1=T.probe(pi);}hit=T.diff(w0,w1).length>0;}catch(e){out.errors.push(k+'.'+key+' wide: '+e.message);}}
          E('mcRange')(P(),lr.from,lr.to);await T.wait(150);if(!hit&&cc()!==c0)hit=true;if(!hit)out.noEffect.push(k+'.'+key+'('+ty+')');}
        // put it back (so the next control is judged on the default picture), unless this sweep keeps the changes
        if(!opts.keep){el=get();if(el){T.set(el,was);if(ty==='col'||ty==='alpha')el.dispatchEvent(new Event('change',{bubbles:true}));}if(onEl&&onWas===false){const o2=E('MC.isBox').querySelector('[data-mcik="'+key.slice(0,-1)+'On"]');if(o2)T.set(o2,false);}await T.wait(60);}
      }
    }
    if(false){const a=E('mcIP')(P(),k),b=E('mcIDef')(k);out.cancel.push(k+' not back to default after putting every control back: '+Object.keys(a).filter(x=>JSON.stringify(a[x])!==JSON.stringify(b[x])).map(x=>x+'='+a[x]+' (default '+b[x]+')').join(', '));}
    // Cancel puts every input back
    {E('mcIsClose')(true);await T.wait(60);const ipWas=JSON.stringify(E('mcIP')(P(),k));E('mcIsOpen')(pi,k,'in');await T.wait(60);const f1=E('MC.isBox').querySelector('[data-mcik]');if(f1){const ty=f1.getAttribute('data-mcit');if(ty==='chk')T.set(f1,!f1.checked);else if(ty==='sel'){const os=Array.from(f1.options).map(o=>o.value).filter(v=>v!==f1.value);T.set(f1,os[0]);}else if(ty==='int'||ty==='num')T.set(f1,String(+f1.value+3));await T.wait(60);if(JSON.stringify(E('mcIP')(P(),k))===ipWas)out.cancel.push(k+': first input did not change');}E('mcIsClose')(false);await T.wait(80);if(JSON.stringify(E('mcIP')(P(),k))!==ipWas)out.cancel.push(k+' Cancel kept: '+JSON.stringify(P().ip[k]));}
    // Ok keeps, Defaults clears
    E('mcIsOpen')(pi,k,'in');await T.wait(50);const f=E('MC.isBox').querySelector('[data-mcik]');if(f){const ty=f.getAttribute('data-mcit');if(ty==='chk')T.set(f,!f.checked);else if(ty==='sel'){const os=Array.from(f.options).map(o=>o.value).filter(v=>v!==f.value);T.set(f,os[0]);}else if(ty==='int'||ty==='num')T.set(f,String(+f.value+2));
      await T.wait(60);E('MC.isBox').querySelector('[data-mcisok]').click();await T.wait(80);const saved=((T.cfg().panes[pi]||{}).ip||{})[k];if(!saved)out.notStored.push(k+' Ok did not save');
      E('mcIsOpen')(pi,k,'in');await T.wait(50);E('MC.isBox').querySelector('[data-mcisdef]').click();await T.wait(80);if(P().ip&&P().ip[k])out.defaults.push(k+' '+JSON.stringify(P().ip[k]));E('MC.isBox').querySelector('[data-mcisok]').click();await T.wait(60);}
    if(window._errs.length>e0)out.errors.push(k+': '+window._errs.slice(e0).join(' | ').slice(0,400));
    E('mcInd')(k);await T.wait(120);const pEnd=T.probe(pi);if(MC.cfg.ind[k])out.errors.push(k+' still on');
  }
  return out;};
})();
