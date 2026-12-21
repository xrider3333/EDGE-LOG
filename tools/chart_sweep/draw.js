(function(){const E=T.E;
T.drawTypes=()=>{const L=[];E('MC_DG').forEach(g=>{if(g[0]==='cur')return;g[2].forEach(t=>{if(t[0]!=='#'&&t[0][0]!=='-')L.push(t[0]);});});return L;};
T.mkD=function(P,t,seed,opts){const B=P.bars,lr=P.lr||{from:B.length-90,to:B.length-1},a=Math.max(0,Math.floor(lr.from)+5),z=Math.min(B.length-1,Math.ceil(lr.to)-5);let hi=-1e9,lo=1e9;for(let i=a;i<=z;i++){hi=Math.max(hi,B[i].high);lo=Math.min(lo,B[i].low);}
  const n=E('mcOne')(t)?1:(E('MC_THREE')[t]||t==='long'||t==='short')?3:(E('MC_NPT')[t]?(E('MC_NPT')[t]<0?4:E('MC_NPT')[t]):((t==='brush'||t==='hl')?6:2));const p=[];
  for(let i=0;i<n;i++){const bi=Math.round(a+(z-a)*(0.15+0.7*(n===1?0.5:i/(n-1))));const f=n>=3?[0.1,0.9,0.35,0.75,0.2,0.85,0.5][i%7]:((i*37+(seed||0)*13)%7)/7;p.push({t:B[bi].time+E('mcDOff')(P),v:Math.round((lo+(hi-lo)*(0.25+0.5*f))*100)/100});}
  if(t==='long'||t==='short'){p[1]={t:p[1].t,v:p[0].v+(t==='long'?1:-1)*(hi-lo)*0.2};p[2]={t:p[1].t,v:p[0].v-(t==='long'?1:-1)*(hi-lo)*0.1};}const d={t:t,p:p};if(opts&&opts.text&&E('MC_DTXT')[t])d.text='abc';if(E('MC_DTXT')[t]&&!E('MC_DLN')[t]&&t!=='hline'&&t!=='hray'&&t!=='vline')d.text='note '+t;return d;};
T.drawSweep=async function(pi,list,opts){opts=opts||{};const out={errors:[],noPaint:[],noEffect:[],notStored:[],n:0,ctl:0,undo:[]};const P=()=>E('MC.P')[pi];const m=E('mcMk')(P());const ms=opts.ms||160;
  const types=list||T.drawTypes();
  for(const t of types){const e0=window._errs.length;const D=E('mcDGet')(m);const n0=D.length;const p0=T.probe(pi);
    let d;try{d=T.mkD(P(),t,out.n,opts);E('mcAddD')(P(),d);}catch(e){out.errors.push(t+' add: '+e.message);continue;}
    await T.wait(ms);const p1=T.probe(pi);out.n++;if(!T.diff(p0,p1).length)out.noPaint.push(t);
    if(E('mcDGet')(m).length!==n0+1){out.errors.push(t+' not added');continue;}
    // stored for the reload
    try{const st=JSON.parse(localStorage.getItem('el_mc_draw_'+m)||'[]');if(!st.some(x=>x.id===d.id))out.notStored.push(t+' not in the drawing store');}catch(e){out.notStored.push(t+' store unreadable');}
    // its settings box: every control of every tab
    E('mcDSel')({m:m,id:d.id});await T.wait(40);E('mcDDlg')();await T.wait(60);let w=document.querySelector('[data-mcddlg]');
    if(!w){out.errors.push(t+': no settings box');}else{
      const tabs=Array.from(w.querySelectorAll('[data-mcddt]')).map(b=>b.getAttribute('data-mcddt'));
      let visHit=0;
      for(const tab of tabs){w=document.querySelector('[data-mcddlg]');const tb=w&&w.querySelector('[data-mcddt="'+tab+'"]');if(!tb){out.errors.push(t+' tab gone '+tab);break;}tb.click();await T.wait(40);
        w=document.querySelector('[data-mcddlg]');const ctl=Array.from(w.querySelectorAll('input,select,textarea,button[data-mcdtb],button[data-mcdti]')).filter(el=>!el.disabled);
        const sig=el=>['data-mcdk','data-mcdstk','data-mcdfl','data-mcdflv','data-mcdcp','data-mcdcb','data-mcdvi','data-mcdvr','data-mcdtb','data-mcdti'].map(a=>el.hasAttribute(a)?a+'="'+el.getAttribute(a)+'"':'').filter(Boolean)[0];
        // order: text first, then the switches that are off (so what hangs on them shows), then the rest, then the switches that are on
        const cls=el=>(el.tagName==='TEXTAREA'||(el.tagName==='INPUT'&&el.type==='text'))?0:(el.type==='checkbox'?(el.checked?3:1):2);
        const sigs=ctl.map((el,ix)=>({s:sig(el),c:cls(el),ix:ix})).filter(q=>q.s).sort((x,y)=>x.c-y.c||x.ix-y.ix).map(q=>q.s);
        for(const sg of sigs){w=document.querySelector('[data-mcddlg]');if(!w){out.errors.push(t+' box closed at '+sg);break;}const el=w.querySelector('['+sg+']');if(!el||el.disabled)continue;
          const before=JSON.stringify(E('mcDGet')(m).find(x=>x.id===d.id));const q0=T.probe(pi);
          if(el.tagName==='BUTTON')el.click();else if(el.type==='checkbox'){el.checked=!el.checked;el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
          else if(el.tagName==='SELECT'){const os=Array.from(el.options).map(o=>o.value).filter(v=>v!==el.value);el.value=/"w"/.test(sg)?os[os.length-1]:os[(opts.pick||0)%os.length];el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
          else if(el.type==='range'){el.value=String(+el.value>50?20:80);el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
          else if(el.type==='number'){const v=+el.value;el.value=String(sg.indexOf('mcdcb')>=0?v-3:(sg.indexOf('mcdvr')>=0?(sg.slice(-2,-1)==='0'?2:Math.max(3,v-1)):(sg.indexOf('mcdflv')>=0?v+0.05:v*1.0003+0.25)));el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
          else{el.value=(el.value||'')+' x';el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));}
          await T.wait(ms);out.ctl++;const after=JSON.stringify(E('mcDGet')(m).find(x=>x.id===d.id));let q1=T.probe(pi);for(let k=0;k<8&&tab!=='vis'&&before!==after&&!T.diff(q0,q1).length;k++){await T.wait(150);q1=T.probe(pi);}
          for(let k=0;k<5&&tab==='vis'&&!visHit&&sg.indexOf('mcdvi')>=0&&before!==after&&!T.diff(q0,q1).length;k++){await T.wait(150);q1=T.probe(pi);}   // a busy PC paints the hide late
          if(before===after)out.notStored.push(t+'.'+tab+' '+sg);else if(!T.diff(q0,q1).length&&tab!=='vis')out.noEffect.push(t+'.'+tab+' '+sg);if(tab==='vis'&&T.diff(q0,q1).length)visHit++;
        }
      }
      if(tabs.indexOf('vis')>=0&&!visHit)out.noEffect.push(t+'.vis: no visibility box hides it on this bar size');
      w=document.querySelector('[data-mcddlg]');const ok=w&&w.querySelector('[data-mcddo]');if(ok)ok.click();await T.wait(60);
      if(document.querySelector('[data-mcddlg]'))out.errors.push(t+': box still open after Ok');
    }
    // undo takes the last change back, redo puts it on again; delete removes it
    const sA=JSON.stringify(E('mcDGet')(m));E('mcUndo')();await T.wait(50);const sB=JSON.stringify(E('mcDGet')(m));E('mcRedo')();await T.wait(50);const sC=JSON.stringify(E('mcDGet')(m));
    if(sA===sB)out.undo.push(t+' undo did nothing');if(sA!==sC)out.undo.push(t+' redo not the same');
    if(!opts.keep){E('mcDSel')({m:m,id:d.id});await T.wait(30);E('mcDDel')();await T.wait(60);if(E('mcDGet')(m).some(x=>x.id===d.id))out.errors.push(t+' not deleted');}
    if(window._errs.length>e0)out.errors.push(t+': '+window._errs.slice(e0).join(' | ').slice(0,300));
  }
  return out;};
})();
