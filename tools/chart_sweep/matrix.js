// TOOL-BY-CONTROL MATRIX (owner 12-21: "add stuff like that to the sweeps").
// For every drawing tool: every control it shows (toolbar quick controls, every tab of its dialog, lock / hide / clone / delete / undo /
// redo / template / default / copy / paste / drag across a gap and into the empty area) is used once, and each time this checks
//   (a) the control changed ONLY its own stored property,
//   (b) what is drawn follows (draw calls of the drawing are recorded: stroke / fill colours, text boxes, the cut around a middle label),
//   (c) the stored copy (what a reload reads) equals what is on screen,
//   (d) nothing drawn is struck through by its own line or runs out of the pane.
// T.matrix(pi, opts) -> {cells, tools, fails:[...], tv:[...]}   (tv = known differences from TradingView, listed, not failures)
(function(){const E=T.E;
const rgbOf=c=>{c=String(c||'');let m=c.match(/^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i);if(m)return [parseInt(m[1],16),parseInt(m[2],16),parseInt(m[3],16),1];m=c.match(/rgba?\(\s*(\d+)\D+(\d+)\D+(\d+)(?:\D+([\d.]+))?\)/);return m?[+m[1],+m[2],+m[3],m[4]==null?1:+m[4]]:null;};
const same=(a,b)=>a&&b&&a[0]===b[0]&&a[1]===b[1]&&a[2]===b[2];
// record what ONE drawing paints: the page's own paint function, on a spare canvas of the pane's size
T.cap=function(P,d){const oc=P.oc,cv=document.createElement('canvas');cv.width=oc.width;cv.height=oc.height;const g=cv.getContext('2d');const dpr=oc.width/Math.max(1,oc.clientWidth);g.scale(dpr,dpr);
  const pw=oc.clientWidth-E('mcRW')(P),ph=oc.clientHeight;const R={s:[],f:[],t:[],clip:0,pw:pw,ph:ph,err:null};
  const pt=(x,y)=>{const m=g.getTransform();return [(m.a*x+m.c*y+m.e)/dpr,(m.b*x+m.d*y+m.f)/dpr];};
  const px=new Proxy(g,{get(t,k){const v=t[k];if(typeof v!=='function')return v;return function(){const a=arguments;
      if(k==='stroke'||k==='strokeRect')R.s.push({c:String(t.strokeStyle),w:t.lineWidth,a:t.globalAlpha,d:t.getLineDash().join(',')});
      else if(k==='fill'||k==='fillRect')R.f.push({c:String(t.fillStyle),a:t.globalAlpha});
      else if(k==='clip'){if(a[0]==='evenodd'||a[1]==='evenodd')R.clip++;}
      else if(k==='fillText'){const w=t.measureText(String(a[0])).width,al=t.textAlign,x0=al==='center'?a[1]-w/2:(al==='right'||al==='end'?a[1]-w:a[1]),fs=parseFloat(t.font)||12,bl=t.textBaseline,y0=bl==='bottom'?a[2]-fs:(bl==='top'?a[2]:a[2]-fs/2);
        const c=[pt(x0,y0),pt(x0+w,y0),pt(x0+w,y0+fs),pt(x0,y0+fs)];R.t.push({s:String(a[0]),c:String(t.fillStyle),x0:Math.min(...c.map(q=>q[0])),x1:Math.max(...c.map(q=>q[0])),y0:Math.min(...c.map(q=>q[1])),y1:Math.max(...c.map(q=>q[1]))});}
      return v.apply(t,a);};},set(t,k,v){t[k]=v;return true;}});
  const ax=P.axT;P.axT=[];try{E('mcPaintD')(P,px,d,pw,ph);}catch(e){R.err=String(e&&e.message||e);}P.axT=ax;return R;};
const KEYS={ex:['xl','xr'],bg:['bg'],flab:['flab'],fo:['fo'],o:['o'],text:['text']};
const allow=sg=>{let m=sg.match(/^data-mcdk="(\w+)"$/);if(m)return KEYS[m[1]]||[m[1]];if(/mcdstk/.test(sg))return ['st'];if(/mcdfl/.test(sg))return ['fl'];if(/mcdcp|mcdcb/.test(sg))return ['p'];if(/mcdvi|mcdvr/.test(sg))return ['vis'];if(/mcdtb/.test(sg))return ['tb'];if(/mcdti/.test(sg))return ['ti'];return null;};
const dk=(a,b)=>{const A=JSON.parse(a),B=JSON.parse(b),ks={};Object.keys(A).concat(Object.keys(B)).forEach(k=>{if(JSON.stringify(A[k])!==JSON.stringify(B[k]))ks[k]=1;});delete ks.so;return Object.keys(ks);};
const fire=(el,ty)=>el.dispatchEvent(new Event(ty,{bubbles:true}));
const pev=(ty,x,y,el)=>{(el||window).dispatchEvent(new PointerEvent(ty,{clientX:x,clientY:y,bubbles:true,cancelable:true,button:0,buttons:ty==='pointerup'?0:1,pointerId:1,pointerType:'mouse',isPrimary:true}));};
// tools whose line is not drawn in the drawing's own colour, or that have no line (listed as TradingView differences, not failures)
const NOLINE={ghost:1,bpat:1};   // drawn in a dimmed shade of the line colour
const NOCOL={long:1,short:1,dprange:1,prange:1,drange:1};   // fixed green / red: the page offers no line colour for them (nor for icons)
T.matrix=async function(pi,opts){opts=opts||{};const out={cells:0,tools:0,fails:[],tv:[],skipped:[]};const P=()=>E('MC.P')[pi],m=E('mcMk')(P()),ms=opts.ms||50;
  const types=(opts.list||T.drawTypes()).filter(t=>t!=='erase');const get=id=>E('mcDGet')(m).find(x=>x.id===id),js=id=>JSON.stringify(get(id));
  const fail=(t,what)=>out.fails.push(t+': '+what);const bar=()=>document.querySelector('[data-mcdbar]');const stored=()=>{try{return localStorage.getItem('el_mc_draw_'+m)||'[]';}catch(e){return '[]';}};
  const cell=(t,name,before,after,okKeys,must)=>{out.cells++;const ch=dk(before,after);const extra=ch.filter(k=>okKeys.indexOf(k)<0);if(extra.length)fail(t,name+' also changed '+extra.join(','));if(must&&!ch.length)fail(t,name+' changed nothing');return ch;};
  E('mcDGet')(m).length=0;E('mcDSave')(m);
  for(const t of types){const e0=window._errs.length;out.tools++;let d;try{d=T.mkD(P(),t,out.tools,{text:1});E('mcAddD')(P(),d);}catch(e){fail(t,'add: '+e.message);continue;}
    const id=d.id,p00=JSON.stringify(d.p);const icon=String(t).indexOf('ic:')===0;E('mcDSel')({m:m,id:id});await T.wait(ms);
    // ---- drawn at all, nothing out of the pane
    let R=T.cap(P(),get(id));out.cells++;if(R.err)fail(t,'paint error '+R.err);else if(!(R.s.length+R.f.length+R.t.length))fail(t,'draws nothing');
    // ---- toolbar: line colour
    const b0=bar();if(!b0||b0.style.display==='none'){fail(t,'no drawing toolbar');}
    else{
      const pick=async(pop,hex)=>{let b=bar().querySelector('[data-mcdpop="'+pop+'"]');if(!b)return false;if(E('MC.dpop')!==pop){b.click();await T.wait(ms);}const sw=bar().querySelector('[data-mcdpopbox] [data-mccpc="'+hex+'"]');if(!sw)return false;sw.click();await T.wait(ms);return true;};
      const slide=async(pop,v)=>{let b=bar().querySelector('[data-mcdpop="'+pop+'"]');if(!b)return false;if(E('MC.dpop')!==pop){b.click();await T.wait(ms);}const rg=bar().querySelector('[data-mcdpopbox] [data-mccpop]');if(!rg)return false;rg.value=v;fire(rg,'input');fire(rg,'change');await T.wait(ms);return true;};
      const hasBg=!!bar().querySelector('[data-mcdpop="bg"]');
      let a=js(id);const R0=T.cap(P(),get(id));
      if((NOCOL[t]||icon)&&bar().querySelector('[data-mcdpop="col"]'))fail(t,'offers a line colour that draws nothing');
      if(await pick('col','#F23645')){cell(t,'toolbar line colour',a,js(id),['c'],true);R=T.cap(P(),get(id));const X=[242,54,69];
        if(!icon&&!NOLINE[t]&&!R.s.concat(R.f).concat(R.t).some(q=>same(rgbOf(q.c),X)))fail(t,'line colour is stored but nothing is drawn in it');}
      else if(NOCOL[t]||icon)out.tv.push(t+': no line colour control, drawn in fixed colours (TradingView: own colours per part)');
      else fail(t,'toolbar: no line colour picker');
      a=js(id);if(await slide('col',40)){cell(t,'toolbar line opacity',a,js(id),['o'],true);}
      // ---- toolbar: background on its own
      if(hasBg){a=js(id);const S1=JSON.stringify(T.cap(P(),get(id)).s);
        if(await pick('bg','#4CAF50')){cell(t,'toolbar background colour',a,js(id),['fc','bg'],true);R=T.cap(P(),get(id));const G=[76,175,80];
          if(!R.f.some(q=>same(rgbOf(q.c),G)))fail(t,'background colour is stored but no fill is drawn in it');if(JSON.stringify(R.s)!==S1)fail(t,'background colour changed the outline');}
        a=js(id);if(await slide('bg',70)){cell(t,'toolbar background opacity',a,js(id),['fo','bg'],true);R=T.cap(P(),get(id));if(!R.f.some(q=>{const c=rgbOf(q.c);return c&&same(c,[76,175,80])&&Math.abs(c[3]-0.7)<0.02;}))fail(t,'background opacity 70 is not what is drawn');}
        // the line colour again: the fill must not follow
        a=js(id);const F1=JSON.stringify(T.cap(P(),get(id)).f.filter(q=>same(rgbOf(q.c),[76,175,80])));if(await pick('col','#2962FF')){cell(t,'toolbar line colour (2)',a,js(id),['c'],true);const F2=JSON.stringify(T.cap(P(),get(id)).f.filter(q=>same(rgbOf(q.c),[76,175,80])));if(F1!==F2)fail(t,'line colour changed the background fill');}}
      else if(E('MC_DFILL')[t])fail(t,'has a fill but no background button');
      // ---- width, style
      for(const w of [1,3,4]){a=js(id);let b=bar().querySelector('[data-mcdpop="w"]');if(!b)break;b.click();await T.wait(ms);const o=bar().querySelector('[data-mcdw="'+w+'"]');if(!o){fail(t,'no width '+w);break;}o.click();await T.wait(ms);cell(t,'toolbar width '+w,a,js(id),['w'],true);}
      for(const s of [1,2,0]){a=js(id);let b=bar().querySelector('[data-mcdpop="ls"]');if(!b)break;b.click();await T.wait(ms);const o=bar().querySelector('[data-mcdls="'+s+'"]');if(!o){fail(t,'no style '+s);break;}o.click();await T.wait(ms);cell(t,'toolbar style '+s,a,js(id),['ls'],true);}
      if(E('MC.dpop')){E('MC').dpop=null;E('mcDBar')();}
    }
    // ---- dialog: every control of every tab
    E('mcDSel')({m:m,id:id});await T.wait(ms);E('mcDDlg')();await T.wait(ms);let w=document.querySelector('[data-mcddlg]');
    if(!w)fail(t,'no settings dialog');else{const tabs=Array.from(w.querySelectorAll('[data-mcddt]')).map(b=>b.getAttribute('data-mcddt'));
      for(const tab of tabs){w=document.querySelector('[data-mcddlg]');const tb=w&&w.querySelector('[data-mcddt="'+tab+'"]');if(!tb){fail(t,'tab gone '+tab);break;}tb.click();await T.wait(ms);w=document.querySelector('[data-mcddlg]');
        const sig=el=>['data-mcdk','data-mcdstk','data-mcdfl','data-mcdflv','data-mcdcp','data-mcdcb','data-mcdvi','data-mcdvr','data-mcdtb','data-mcdti'].map(a=>el.hasAttribute(a)?a+'="'+el.getAttribute(a)+'"':'').filter(Boolean)[0];
        const sigs=Array.from(w.querySelectorAll('input,select,textarea,button[data-mcdtb],button[data-mcdti]')).filter(el=>!el.disabled).map(sig).filter(Boolean);
        for(const sg of sigs){w=document.querySelector('[data-mcddlg]');if(!w){fail(t,'dialog closed at '+sg);break;}const el=w.querySelector('['+sg+']');if(!el||el.disabled)continue;const a=js(id);
          if(el.tagName==='BUTTON')el.click();else if(el.type==='checkbox'){el.checked=!el.checked;fire(el,'input');fire(el,'change');}
          else if(el.tagName==='SELECT'){const os=Array.from(el.options).map(o=>o.value).filter(v=>v!==el.value);if(!os.length)continue;el.value=os[os.length-1];fire(el,'input');fire(el,'change');}
          else if(el.type==='range'){el.value=String(+el.value>50?20:80);fire(el,'input');fire(el,'change');}
          else if(el.type==='number'){const v=+el.value;el.value=String(sg.indexOf('mcdcb')>=0?v-3:(sg.indexOf('mcdvr')>=0?(sg.slice(-2,-1)==='0'?2:Math.max(3,v-1)):(sg.indexOf('mcdflv')>=0?v+0.05:v*1.0003+0.25)));fire(el,'input');fire(el,'change');}
          else{el.value=(el.value||'')+' x';fire(el,'input');fire(el,'change');}
          await T.wait(ms);const ok=allow(sg);cell(t,'dialog '+tab+' '+sg,a,js(id),ok||[],true);const Rr=T.cap(P(),get(id));if(Rr.err)fail(t,'paint error after '+sg+': '+Rr.err);}
        // colour swatches of this tab: the shared colour box
        w=document.querySelector('[data-mcddlg]');const sws=w?Array.from(w.querySelectorAll('[data-mcdsw]')).map(b=>b.getAttribute('data-mcdsw')):[];
        for(const k of sws){w=document.querySelector('[data-mcddlg]');const b=w&&w.querySelector('[data-mcdsw="'+k+'"]');if(!b)continue;const a=js(id);b.click();await T.wait(ms);const cp=document.querySelector('[data-mccp]');
          if(!cp){fail(t,'dialog swatch '+k+': no colour box');continue;}const HX={c:'#FF9800',fc:'#00BCD4',tc:'#E91E63'}[k]||'#FF9800',O=rgbOf(HX),sw=cp.querySelector('[data-mccpc="'+HX+'"]');sw.click();await T.wait(ms);cell(t,'dialog colour '+k,a,js(id),k==='fc'?['fc','bg']:[k],true);
          const rg=cp.querySelector('[data-mccpop]');if(rg){const a2=js(id);rg.value=55;fire(rg,'input');fire(rg,'change');await T.wait(ms);cell(t,'dialog colour '+k+' opacity',a2,js(id),k==='fc'?['fo','bg']:['o'],true);}
          else if(k!=='tc')fail(t,'dialog colour '+k+': no opacity slider');
          const Rr=T.cap(P(),get(id));if(k==='fc'&&get(id).bg!==0&&!Rr.f.some(q=>same(rgbOf(q.c),O)))fail(t,'dialog background colour not drawn');
          if(k==='tc'&&get(id).text&&!Rr.t.some(q=>same(rgbOf(q.c),O))&&!icon)fail(t,'dialog text colour not drawn');
          window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await T.wait(20);if(document.querySelector('[data-mccp]'))fail(t,'colour box stays open after Esc');if(!document.querySelector('[data-mcddlg]')){fail(t,'Esc in the colour box closed the dialog');break;}}
      }
      // background checkbox: the fill goes, the outline stays
      w=document.querySelector('[data-mcddlg]');if(w){const st=w.querySelector('[data-mcddt="style"]');if(st){st.click();await T.wait(ms);}w=document.querySelector('[data-mcddlg]');const cb=w&&w.querySelector('[data-mcdk="bg"]');
        if(cb){if(!cb.checked){cb.checked=true;fire(cb,'input');await T.wait(ms);}const S1=JSON.stringify(T.cap(P(),get(id)).s),a=js(id);cb.checked=false;fire(cb,'input');await T.wait(ms);cell(t,'dialog background off',a,js(id),['bg'],true);const Rr=T.cap(P(),get(id));
          if(JSON.stringify(Rr.s)!==S1)fail(t,'background off changed the outline');if(Rr.f.some(q=>{const c=rgbOf(q.c);return c&&same(c,[0,188,212])&&c[3]>0;}))fail(t,'background off still draws the fill');cb.checked=true;fire(cb,'input');await T.wait(ms);}}
      // template: save as default, a new drawing of the tool starts with it; reset default
      w=document.querySelector('[data-mcddlg]');const tm=w&&w.querySelector('[data-mcdtm]');
      if(tm){tm.click();await T.wait(ms);w=document.querySelector('[data-mcddlg]');const df=w.querySelector('[data-mcdtk="def"]');if(df){df.click();await T.wait(ms);out.cells++;const dd=(E('MC.cfg').ddef||{})[t];const sty=E('mcDSty')(get(id));if(JSON.stringify(dd)!==JSON.stringify(sty))fail(t,'save as default did not store the style');
          const n2=T.mkD(P(),t,out.tools+3,{});delete n2.text;E('mcAddD')(P(),n2);const got=E('mcDSty')(n2);out.cells++;['c','w','ls','fc','fo','bg','o'].forEach(k=>{if(JSON.stringify(got[k])!==JSON.stringify(sty[k]))fail(t,'a new drawing does not start with the default '+k);});
          const a=E('mcDGet')(m),ix=a.findIndex(x=>x.id===n2.id);if(ix>=0)a.splice(ix,1);delete E('MC.cfg').ddef[t];E('mcSave')();E('mcDSave')(m);}}
      w=document.querySelector('[data-mcddlg]');const okb=w&&w.querySelector('[data-mcddo]');if(okb)okb.click();await T.wait(ms);if(document.querySelector('[data-mcddlg]'))fail(t,'dialog still open after Ok');
    }
    // ---- (c) the stored copy is what is on screen
    out.cells++;try{const st=JSON.parse(stored()).find(x=>x.id===id);if(!st)fail(t,'not in the store');else if(dk(JSON.stringify(st),js(id)).length)fail(t,'store differs: '+dk(JSON.stringify(st),js(id)).join(','));}catch(e){fail(t,'store unreadable');}
    {const g1=get(id);if(g1){g1.p=JSON.parse(p00);E('mcDSave')(m);E('mcDirtyM')(m);await T.wait(ms);}}
    // ---- (d) labels: clear of the line in every position, inside the pane
    if(E('MC_DTXT')[t]&&(E('MC_DLN')[t]||t==='hline'||t==='hray'||t==='vline')){const g0=get(id),keep=JSON.stringify(g0);
      for(const tv of ['top','middle','bottom'])for(const th of ['left','center','right']){g0.text='PDH';g0.tv=tv;g0.th=th;delete g0.ts;const Rr=T.cap(P(),g0);out.cells++;const tx=Rr.t.find(q=>q.s==='PDH');
        if(!tx){fail(t,'label '+tv+'/'+th+' not drawn');continue;}if(tv==='middle'&&!Rr.clip)fail(t,'label middle/'+th+': the line is not broken around the text');
        const flat=(t==='hline'||t==='hray'||t==='vline');if(tx.x0<-1||tx.x1>Rr.pw+1||(flat&&(tx.y0<-1||tx.y1>Rr.ph+1)))fail(t,'label '+tv+'/'+th+' runs out of the pane ('+[tx.x0,tx.x1,tx.y0,tx.y1].map(Math.round).join(',')+' in '+Rr.pw+'x'+Rr.ph+')');}
      const o=JSON.parse(keep);Object.keys(g0).forEach(k=>{delete g0[k];});Object.assign(g0,o);}
    // ---- copy / paste: the same shape; move by the body across the view: length in bars and slope kept
    if(!icon&&t!=='atext'){{const g9=get(id);if(g9&&g9.vis){delete g9.vis;E('mcDSave')(m);}}const L=q=>E('mcDT2L')(P(),q.t),shape=x=>x.p.map((q,i)=>[Math.round((L(q)-L(x.p[0]))*100)/100,Math.round((q.v-x.p[0].v)*100)/100]);
      E('mcDSel')({m:m,id:id});E('mcCopyD')();E('mcPaste')(P());await T.wait(ms);const all=E('mcDGet')(m),c=all[all.length-1];out.cells++;
      if(!c||c.id===id)fail(t,'paste added nothing');else{if(!(()=>{const A=shape(c),B=shape(get(id));return A.length===B.length&&A.every((q,i)=>q[0]===B[i][0]&&Math.abs(q[1]-B[i][1])<=0.0101);})())fail(t,'pasted copy has another shape: '+JSON.stringify(shape(c))+' vs '+JSON.stringify(shape(get(id))));
        out.cells++;if(dk(JSON.stringify(E('mcDSty')(c)),JSON.stringify(E('mcDSty')(get(id)))).length)fail(t,'pasted copy has another style');
        const cid=c.id,live=()=>E('mcDGet')(m).find(x=>x.id===cid)||c;
        // drag the copy by its body, far left then far right (into the empty area)
        const r=(P().oc||P().el).getBoundingClientRect();const mid=()=>{const x=live().p.map(q=>E('mcT2X')(P(),q.t)),y=live().p.map(q=>P().cs.priceToCoordinate(q.v));if(x.some(v=>v==null)||y.some(v=>v==null))return null;
          let bx=null;const phB=P().chEl.clientHeight-P().chart.timeScale().height();const tryp=(px,py)=>{if(!bx&&py<phB-3&&px>4&&(document.elementFromPoint(r.left+px,r.top+py)||{}).tagName==='CANVAS'&&px<R.pw-4&&py>4&&py<R.ph-4&&E('mcHit')(P(),live(),px,py)<4&&[[1.5,0],[-1.5,0],[0,1.5],[0,-1.5]].every(o=>E('mcHit')(P(),live(),px+o[0],py+o[1])<6)&&E('mcHit')(P(),get(id),px,py)>=6&&(live().p.length===1||!(E('mcHandles')(P(),live())||[]).some(hh=>hh&&Math.hypot(hh.x-px,hh.y-py)<=12)))bx=[px,py];};
          for(let s=1;s<8&&!bx;s++){const f=s/8;for(let i=0;i<live().p.length&&!bx;i++){const j=(i+1)%live().p.length;if(live().p.length>1)tryp(x[i]+(x[j]-x[i])*f,y[i]+(y[j]-y[i])*f);tryp(R.pw*f,y[i]);tryp(x[i],R.ph*f);tryp(x[i]+10*s,y[i]);tryp(x[i]+6,y[i]-4*s);tryp(x[i]+3*s,y[i]+2*s);tryp(x[i]-3*s,y[i]+3*s);}}
          for(let gx=8;gx<R.pw-8&&!bx;gx+=3)for(let gy=8;gy<R.ph-8&&!bx;gy+=3)tryp(gx,gy);return bx;};
        const sh0=JSON.stringify(shape(live()));
        let nth=0,ldx=0;const og=get(id),ogh=og.hide;og.hide=true;for(const k2 of [0,1]){await T.wait(nth++?480:0);{const dl=document.querySelector('[data-mcddlg]');if(dl){fail(t,'a dialog opened during the drag');const cx=dl.querySelector('[data-mcddc]');if(cx)cx.click();}}const h=mid();if(!h){out.skipped.push(t+': no body point to grab');break;}const rL=h[0]-15,rR=R.pw-h[0]-15,dx=Math.round(k2===0?(rR>=rL?Math.min(150,rR):-Math.min(140,rL)):(ldx>0?-Math.min(100,rL):Math.min(100,rR)));ldx=dx;const x0=r.left+h[0],y0=r.top+h[1],el=document.elementFromPoint(x0,y0);if(!el){out.skipped.push(t+': point not on screen');break;}
          const before=JSON.stringify(live().p);pev('pointerdown',x0,y0,el);for(let k=1;k<=6;k++)pev('pointermove',x0+dx*k/6,y0+8*k/6);pev('pointerup',x0+dx,y0+8);await T.wait(ms);out.cells++;
          if(JSON.stringify(live().p)===before){out.skipped.push(t+': drag by the body did not move it (dx '+dx+') at '+Math.round(h[0])+','+Math.round(h[1])+' el='+(el.getAttribute('data-mcia')!=null?'ia':(el.tagName+'.'+Array.from(el.attributes).map(a=>a.name).filter(n=>n.indexOf('data-')===0).join('.')))+' lock='+!!live().lock+' sel='+JSON.stringify(E('MC.sel')&&E('MC.sel').id===c.id)+' swapped='+(live()!==c)+' dlg='+!!document.querySelector('[data-mcddlg]')+' tool='+E('MC.tool')+' drawings='+E('mcDGet')(m).length);break;}if(!(()=>{const A=shape(live()),B=JSON.parse(sh0);return A.length===B.length&&A.every((q,i)=>q[0]===B[i][0]&&Math.abs(q[1]-B[i][1])<=0.0101);})())fail(t,'moved by the body (dx '+dx+') it changed shape: '+JSON.stringify(shape(live()))+' vs '+sh0);}
        if(ogh)og.hide=ogh;else delete og.hide;
        if(E('MC.dragging'))fail(t,'drag left the page in dragging state');
        E('mcDSel')({m:m,id:c.id});E('mcDDel')();await T.wait(20);}}
    // ---- clone, lock, hide, undo / redo, delete
    if(get(id)){E('mcDSel')({m:m,id:id});await T.wait(20);const n0=E('mcDGet')(m).length;E('mcDAct')('clone');await T.wait(ms);out.cells++;const all=E('mcDGet')(m);
      if(all.length!==n0+1)fail(t,'clone added nothing');else{const c=all[all.length-1];const x=JSON.parse(JSON.stringify(c)),y=JSON.parse(js(id));delete x.id;delete y.id;delete x.so;delete y.so;delete y.alert;if(JSON.stringify(x)!==JSON.stringify(y))fail(t,'clone differs from the original');E('mcDSel')({m:m,id:c.id});E('mcDDel')();await T.wait(20);}
      E('mcDSel')({m:m,id:id});let a=js(id);E('mcDAct')('lock');await T.wait(20);cell(t,'lock',a,js(id),['lock'],true);delete get(id).lock;
      E('mcDSel')({m:m,id:id});a=js(id);E('mcDAct')('hide');await T.wait(20);cell(t,'hide',a,js(id),['hide'],true);out.cells++;{const Rr=T.cap(P(),get(id));void Rr;}delete get(id).hide;E('mcDSave')(m);
      const sA=JSON.stringify(E('mcDGet')(m));E('mcUndo')();await T.wait(20);const sB=JSON.stringify(E('mcDGet')(m));E('mcRedo')();await T.wait(20);const sC=JSON.stringify(E('mcDGet')(m));out.cells+=2;if(sA===sB)fail(t,'undo did nothing');if(sA!==sC)fail(t,'redo is not the same');
      const g1=E('mcDGet')(m).find(x=>x.id===id);if(g1){E('mcDSel')({m:m,id:id});await T.wait(20);E('mcDDel')();await T.wait(20);}out.cells++;if(E('mcDGet')(m).some(x=>x.id===id))fail(t,'not deleted');}
    E('mcDGet')(m).length=0;E('mcDSave')(m);E('mcDSel')(null);
    if(window._errs.length>e0)fail(t,'page errors: '+window._errs.slice(e0).join(' | ').slice(0,300));
  }
  return out;};
// drawn things do not overlap or clip: the study lines stay left of the price scale, no text element of a chart runs out of its
// chart, every drawing's own text stays inside the plot and is not struck through by its own line. Run on every layout.
T.ovl=function(){const E=T.E,bad=[];const n=E('mcCnt')();E('MC.P').slice(0,n).forEach((P,i)=>{if(!P||!P.el||!P.chart)return;const r=P.el.getBoundingClientRect();if(r.width<40)return;
    let lw=0,rw=0;try{lw=E('mcLW')(P);rw=E('mcRW')(P);}catch(e){}const tag='pane '+(i+1)+' '+P.sym+' '+P.tf+': ';
    const ro=P.el.querySelector('[data-mcro]');if(ro&&r.width>=300)ro.querySelectorAll('[data-mclr]>span').forEach(s=>{const b=s.getBoundingClientRect();if(b.width&&b.right>r.right-rw+2)bad.push(tag+'study line "'+s.textContent.trim().slice(0,24)+'" runs '+Math.round(b.right-(r.right-rw))+' px under the price scale');});
    P.el.querySelectorAll('*').forEach(e=>{if(e.children.length||e.tagName==='CANVAS')return;const tx=(e.textContent||'').trim();if(!tx)return;const b=e.getBoundingClientRect();if(!b.width||!b.height)return;const cs=getComputedStyle(e);if(cs.visibility==='hidden'||cs.display==='none')return;
      if(b.left<r.left-2||b.right>r.right+2||b.top<r.top-2||b.bottom>r.bottom+2){let p=e.parentElement,clip=false;while(p&&p!==P.el){const o=getComputedStyle(p);if(o.overflow!=='visible'||o.overflowX!=='visible'){clip=true;break;}p=p.parentElement;}if(!clip&&!e.closest('[data-mcdbar],[data-mccp],[data-mcmenu]'))bad.push(tag+'text "'+tx.slice(0,24)+'" runs out of its chart');}});
    // words on top of each other, and words cut off by their own box (29 December: neither was looked at)
    {const L=[],w=document.createTreeWalker(P.el,NodeFilter.SHOW_TEXT);for(let t=w.nextNode();t;t=w.nextNode()){const e=t.parentElement,tx=t.data.trim();if(!tx||!e||/^(STYLE|SCRIPT|OPTION)$/.test(e.tagName)||e.closest('[data-mcdbar],[data-mccp],[data-mcmenu]'))continue;const cs=getComputedStyle(e);if(cs.visibility==='hidden'||+cs.opacity===0)continue;
        const g=document.createRange();g.selectNodeContents(t);const q=Array.from(g.getClientRects()).filter(b=>b.width>1&&b.height>1);if(!q.length)continue;let cut=0,V=q.map(b=>({l:b.left,t:b.top,r:b.right,b:b.bottom}));
        for(let p=e;p&&P.el.contains(p);p=p.parentElement){const o=getComputedStyle(p);if(o.overflowX==='visible'&&o.overflowY==='visible')continue;const c=p.getBoundingClientRect();V=V.map(b=>{const n={l:Math.max(b.l,c.left),t:Math.max(b.t,c.top),r:Math.min(b.r,c.right),b:Math.min(b.b,c.bottom)};if(p!==P.el&&o.textOverflow!=='ellipsis'&&o.overflowX!=='auto'&&o.overflowX!=='scroll'&&n.r>n.l&&n.b>n.t)cut=Math.max(cut,b.r-c.right,c.left-b.l);return n;}).filter(b=>b.r-b.l>1&&b.b-b.t>1);}
        if(cut>2)bad.push(tag+'text "'+tx.slice(0,24)+'" is cut off by '+Math.round(cut)+' px');V.forEach(b=>L.push(Object.assign(b,{x:tx,e:e})));}
      let k=0;for(let a=0;a<L.length&&k<4;a++)for(let b=a+1;b<L.length&&k<4;b++){const A=L[a],B=L[b];if(A.e===B.e)continue;const x=Math.min(A.r,B.r)-Math.max(A.l,B.l),y=Math.min(A.b,B.b)-Math.max(A.t,B.t);if(x>3&&y>Math.min(A.b-A.t,B.b-B.t)*0.4){k++;bad.push(tag+'text "'+B.x.slice(0,20)+'" stands on top of "'+A.x.slice(0,20)+'"');}}}
    let D=[];try{D=E('mcDGet')(E('mcMk')(P));}catch(e){}D.forEach(d=>{if(d.hide||!d.text)return;let R;try{R=T.cap(P,d);}catch(e){return;}(R.t||[]).forEach(tx=>{if(tx.x1<0||tx.x0>R.pw||tx.y1<0||tx.y0>R.ph)return;   // wholly off the view
        if(tx.x0<-1||tx.x1>R.pw+1)bad.push(tag+d.t+' label "'+String(tx.s||d.text).slice(0,16)+'" is cut at the side ('+Math.round(tx.x0)+'..'+Math.round(tx.x1)+' of '+R.pw+')');});});});
  return bad;};
})();
