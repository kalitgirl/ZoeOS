/* RC160: planar root translation with locked stance feet and fixed-length leg IK. Review only; no physical balance or world collision certification. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-whole-body-review.js'));else root.ZoeLocomotionReview=factory(root.ZoeWholeBodyReview);})(globalThis,function factory(whole){
 'use strict';
 const finite=Number.isFinite,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),mix=(a,b,t)=>a+(b-a)*t;
 const hips={L:319,R:371},ground=610,upper=whole.upper,lower=whole.lower,STEP=24,DURATION=.42;
 const smooth=t=>t*t*(3-2*t),other=s=>s==='L'?'R':'L';
 function solveLeg(side,root,foot,stance){
  const hip=[hips[side]+root.x,445+root.y],dx=foot[0]-hip[0],dy=foot[1]-hip[1],d=Math.hypot(dx,dy);
  if(!finite(d)||d<=0||d>upper+lower||d<Math.abs(upper-lower))throw Error('unreachable_leg');
  const a=(upper**2-lower**2+d*d)/(2*d),b=Math.sqrt(Math.max(0,upper**2-a*a));
  const knee=[hip[0]+(dx*a-dy*b)/d,hip[1]+(dy*a+dx*b)/d];
  return {hip,knee,ankle:foot.slice(),stance};
 }
 function create(side,torso,guard=null){
  if(guard!==null&&typeof guard!=='function')throw Error('invalid_guard');
  const body=whole.create(side,torso);
  let root={x:0,y:0},feet={L:[hips.L,ground],R:[hips.R,ground]},swing='L',step=null,last=null,paused=false,goal=0;
  const snapshot=()=>{
   const legs=Object.fromEntries(['L','R'].map(s=>[s,solveLeg(s,root,feet[s],!step||step.side!==s)]));
   const support=Object.values(legs).filter(l=>l.stance).map(l=>l.ankle[0]),com=345+root.x;
   const interval=[Math.min(...support)-12,Math.max(...support)+12];
   return {root:{...root},goal,legs,step:step&&{side:step.side,progress:step.t/DURATION},body:body.snapshot(),balance:{centerOfMassXHint:com,supportInterval:interval,inside:com>=interval[0]&&com<=interval[1],physicsVerified:false},settled:!step&&Math.abs(root.x-goal)<1e-8&&['L','R'].every(s=>Math.abs(feet[s][0]-hips[s]-root.x)<1e-8),paused,activationAllowed:false};
  };
  function pause(){paused=true;body.pause();return snapshot();}
  function resume(){paused=false;last=null;body.resume();return snapshot();}
  function tick(now,obs,intent){
   const fail=reason=>({accepted:false,reason,state:snapshot()});
   if(paused)return fail('paused');
   if(!finite(now)||now<0||(last!==null&&now<=last))return fail('invalid_clock');
   if(!intent||!finite(intent.rootTarget)||Math.abs(intent.rootTarget)>100||!['listening','looking','pointing'].includes(intent.mode))return fail('invalid_intent');
   if(last!==null&&now-last>100){pause();return fail('clock_gap');}
   const dt=last===null?.016:Math.min(.05,(now-last)/1000);
   const target=intent.rootTarget;
   let next=step&&{...step},nextSwing=swing;
   if(!next){
    const delta=clamp(target-root.x,-STEP,STEP);
    if(Math.abs(delta)>1e-8){
     next={side:nextSwing,from:feet[nextSwing][0],to:hips[nextSwing]+root.x+delta,rootFrom:root.x,rootTo:root.x+delta,t:0};
    }else{
     const trailing=['L','R'].find(s=>Math.abs(feet[s][0]-hips[s]-root.x)>1e-8);
     if(trailing)next={side:trailing,from:feet[trailing][0],to:hips[trailing]+root.x,rootFrom:root.x,rootTo:root.x,t:0};
    }
   }
   const nr={...root},nf={L:feet.L.slice(),R:feet.R.slice()},walking=!!next;
   if(next){
    next.t=Math.min(DURATION,next.t+dt);const u=next.t/DURATION,p=smooth(u),lift=Math.sin(Math.PI*u)**2;
    nr.x=mix(next.rootFrom,next.rootTo,p);nr.y=-2*lift;
    nf[next.side]=[mix(next.from,next.to,p),ground-16*lift];
    if(next.t===DURATION){nr.x=next.rootTo;nr.y=0;nf[next.side]=[next.to,ground];nextSwing=other(next.side);next=null;}
   }
   try{for(const s of ['L','R'])solveLeg(s,nr,nf[s],!next||next.side!==s);}catch(e){return fail(e.message);}
   // Coordinate conversion to moving local skeleton. Never claim swept world-body clearance.
   if(!obs||!Array.isArray(obs.elements))return fail('invalid_observation');
   const local={...obs,elements:obs.elements.map(e=>e&&e.rect?{...e,rect:{...e.rect,x:e.rect.x-nr.x,y:e.rect.y-nr.y}}:e)};
   if(guard){let verdict;try{verdict=guard({from:{...root},to:{...nr},feet:{L:nf.L.slice(),R:nf.R.slice()},step:next&&{side:next.side,progress:next.t/DURATION},observation:obs});}catch(e){verdict=false;}if(verdict!==true){pause();return fail('world_clearance_hold');}}
   const mode=walking&&intent.mode==='pointing'?'looking':intent.mode;
   const result=body.tick(now,local,{mode,id:intent.id,walking});
   if(!result.accepted)return fail(result.reason);
   root=nr;feet=nf;step=next;swing=nextSwing;goal=target;last=now;
   return {accepted:true,pointingDeferred:mode!==intent.mode,reason:result.reason,state:snapshot()};
  }
  return Object.freeze({tick,pause,resume,snapshot,ingestSpeech:body.ingestSpeech});
 }
 return Object.freeze({create,solveLeg,STEP,DURATION,ground,upper,lower});
});
