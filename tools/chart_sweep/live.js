// chart settings the settings pass cannot see on finished bars (sweep step live): the countdown to the bar close (needs a bar still
// forming: the page clock is held inside the last bar) and the alert sound / volume / auto-hide (need an alert that fires: the last
// bar is pushed through a horizontal alert line and the page's own alert check runs; the sound node is recorded, nothing is played).
T.liveSet=async function(){const E=T.E;const o={bad:[],ok:[],skip:[],n:0};const bad=x=>o.bad.push(x);const e0=window._errs.length;const ck=(c,w,k)=>{o.n++;if(!c)bad(w);else if(k&&o.ok.indexOf(k)<0)o.ok.push(k);};
  const P=()=>E('MC.P')[E('MC.act')],S=k=>E('mcS')(P())[k];const cd0=S('cd'),keep={};['alSound','alVol','alHide'].forEach(k=>keep[k]=S(k));
  if(E('mcRlCur')()){E('mcRlSet')('');await T.wait(300);}
  // countdown
  {const N=E('mcNowNy'),n=E('TFMIN')[P().tf]||1,lb=P().bars[P().bars.length-1];const end=E('mcBarEnd')(P(),lb.time);const left=Math.round(n*42);let at=end-left;const hold=window.setInterval(()=>{N.s=Math.floor(Date.now()/1000);N.v=at;},5);
    const proto=CanvasRenderingContext2D.prototype,ft=proto.fillText;let seen=[];proto.fillText=function(t){if(this.canvas===P().oc)seen.push(String(t));return ft.apply(this,arguments);};
    try{E('mcRange')(P(),P().bars.length-60,P().bars.length+5);await T.wait(600);
      const want=r=>{const s=Math.floor(r+1e-6),p=x=>String(x).padStart(2,'0');return (s>=3600?Math.floor(s/3600)+':':'')+p(Math.floor(s/60)%60)+':'+p(s%60);};
      const look=async()=>{seen=[];N.s=Math.floor(Date.now()/1000);N.v=at;P().dirty=true;await T.wait(300);return seen.slice();};
      if(!cd0)await T.setOne('cd',true);let s=await look();ck(s.indexOf(want(left))>=0,'cd on: no "'+want(left)+'" beside the last price ('+P().tf+'); drawn: '+s.slice(0,12).join(','),'cd');
      at=end-7;s=await look();ck(s.indexOf('00:07')>=0,'cd: 7 s before the close it does not read 00:07');
      at=end-left;const p1=T.probe(E('MC.act'));await T.setOne('cd',false);s=await look();ck(s.indexOf(want(left))<0,'cd off: still drawn','cd off');ck(T.diff(p1,T.probe(E('MC.act'))).length>0,'cd: picture the same on and off');
      await T.setOne('cd',true);at=end+30;s=await look();ck(!P().cdLive&&!s.some(q=>/^(\d+:)?\d\d:\d\d$/.test(q)&&q==='00:00'),'cd: still counting after the bar closed');
    }finally{proto.fillText=ft;window.clearInterval(hold);N.s=0;}await T.setOne('cd',cd0);}
  // where a bar ends, against a table made by hand from the exchange hours (12-24 and 27 Nov are half days, 25 Dec and 26 Nov holidays)
  {const T0=q=>Date.parse(q.replace(' ','T')+'Z')/1000,iso=t=>new Date(t*1000).toISOString().slice(0,16).replace('T',' ');
    [['MES','D',1,'2026-12-23 00:00','2026-12-23 17:00'],['MES','D',0,'2026-12-23 00:00','2026-12-23 16:00'],['QQQ','D',1,'2026-12-23 00:00','2026-12-23 16:00'],['MES','D',1,'2026-12-24 00:00','2026-12-24 13:15'],['QQQ','D',1,'2026-12-24 00:00','2026-12-24 13:00'],['MES','D',1,'2026-11-26 00:00','2026-11-26 13:00'],
      ['MES','W',1,'2026-12-14 00:00','2026-12-18 17:00'],['MES','W',1,'2026-12-21 00:00','2026-12-24 13:15'],['QQQ','W',1,'2026-12-14 00:00','2026-12-18 16:00'],['MES','M',1,'2026-12-01 00:00','2026-12-31 17:00'],['MES','M',1,'2026-10-01 00:00','2026-10-30 17:00'],['QQQ','M',1,'2026-02-02 00:00','2026-02-27 16:00'],
      ['MES','4h',1,'2026-12-22 13:30','2026-12-22 17:00'],['MES','4h',1,'2026-12-22 17:30','2026-12-22 21:30'],['MES','4h',1,'2026-12-22 21:30','2026-12-23 01:30'],['MES','4h',0,'2026-12-22 13:30','2026-12-22 16:00'],['MES','2h',1,'2026-12-22 15:30','2026-12-22 17:00'],['MES','1h',1,'2026-12-22 16:30','2026-12-22 17:00'],['MES','1h',0,'2026-12-22 15:30','2026-12-22 16:00'],['QQQ','1h',1,'2026-12-22 15:30','2026-12-22 16:00'],
      ['MES','1h',0,'2026-11-27 12:30','2026-11-27 13:15'],['MES','1h',0,'2026-11-26 12:30','2026-11-26 13:00'],['MES','1h',1,'2026-12-22 10:30','2026-12-22 11:30'],['MES','5m',1,'2026-12-22 16:55','2026-12-22 17:00'],['MES','5m',1,'2026-12-22 18:00','2026-12-22 18:05'],['NQ','10s',1,'2026-12-22 10:00','2026-12-22 10:00']]
    .forEach(r=>{const g=iso(E('mcBarEnd')({sym:r[0],tf:r[1],eth:!!r[2]},T0(r[3])));ck(g===r[4],'bar end '+r[0]+' '+r[1]+(r[2]?' ETH ':' RTH ')+r[3]+': '+g+', must be '+r[4],'bar end');});}
  // an alert that fires
  {const p=P(),m=E('mcMk')(p),MC=E('MC');const real=MC.ac;const plays=[];
    MC.ac={currentTime:0,destination:{},createOscillator:()=>({frequency:{},connect(){},start(){plays.push(MC.ac._g.gain.value);},stop(){}}),createGain:()=>(MC.ac._g={gain:{value:0,setValueAtTime(){},linearRampToValueAtTime(){},exponentialRampToValueAtTime(){}},connect(){}})};
    let B,b,b0;const grab=()=>{B=p.bars;b=B[B.length-1];b0={h:b.high,l:b.low,c:b.close};};const putB=()=>{b.high=b0.h;b.low=b0.l;b.close=b0.c;};const log0=localStorage.getItem('el_mc_alog');const lg=E('mcRlLog')().slice();
    const st=window.setTimeout;let nine=[];window.setTimeout=function(f,ms){if(ms===9000){nine.push(f);return st(()=>{},1);}return st.apply(window,arguments);};
    const box=()=>E('MC.ov').querySelector('[data-mctoast]');
    const fire=async()=>{box().innerHTML='';nine=[];plays.length=0;const pc=p.bars[p.bars.length-2].close,v=+(pc+2).toFixed(2);const d={t:'hline',alert:1,p:[{t:p.bars[p.bars.length-1].time,v:v}]};E('mcAddD')(p,d);E('mcDSel')(null);await T.wait(100);grab();b.high=pc;b.low=pc-0.5;b.close=pc;p.alSig=null;E("mcAlerts")(p);box().innerHTML='';nine=[];plays.length=0;b.high=Math.max(b0.h,v+1);b.close=v+0.5;E('mcAlerts')(p);putB();const r={t:box().children.length,n:nine.length,s:plays.slice(),fire:nine.slice()};
      const a=E('mcDGet')(m),i=a.findIndex(q=>q.id===d.id);if(i>=0)a.splice(i,1);E('mcDSave')(m);return r;};
    try{await T.setOne('alSound',true);await T.setOne('alVol',90);await T.setOne('alHide',true);let r=await fire();
      ck(r.t===1,'alert: '+r.t+' notes on screen for one crossing','alert note');ck(r.s.length===1,'alSound on: '+r.s.length+' sounds','alSound');const g90=r.s[0];ck(r.n===1,'alHide on: no 9 s timer on the note','alHide');if(r.n){r.fire[0]();ck(box().children.length===0,'alHide on: the note stays after its time');}
      await T.setOne('alVol',10);r=await fire();ck(r.s.length===1&&g90>r.s[0]*8.9&&g90<r.s[0]*9.1,'alVol 90 vs 10: loudness '+g90+' vs '+r.s[0],'alVol');
      await T.setOne('alSound',false);r=await fire();ck(r.s.length===0&&r.t===1,'alSound off: '+r.s.length+' sounds, '+r.t+' notes');
      await T.setOne('alHide',false);r=await fire();ck(r.t===1&&r.n===0,'alHide off: the note still goes by itself');box().children[0]&&box().children[0].click();ck(box().children.length===0,'the note does not close on a click');
    }catch(e){bad('live alert stopped: '+e.message);}
    window.setTimeout=st;if(b)putB();MC.ac=real;const L=E('mcRlLog')();L.length=0;lg.forEach(x=>L.push(x));E('mcRlLogSv')();
    for(const k of Object.keys(keep))await T.setOne(k,keep[k]);E('mcAlerts')(p);box().innerHTML='';E('mcDrawAll')();}
  const c=['alSound','alVol','alHide','cd'];c.forEach(k=>{const w=k==='cd'?cd0:keep[k];if(String(S(k))!==String(w))bad(k+' not put back');});
  window._errs.slice(e0).forEach(x=>bad('page error: '+x));return o;};
