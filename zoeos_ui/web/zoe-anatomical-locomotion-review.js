/* RC161: bounded anatomical proxy, support-weight hints and fail-closed static environment envelope. Not force simulation or production mesh binding. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-locomotion-review.js'));else root.ZoeAnatomicalLocomotionReview=factory(root.ZoeLocomotionReview);})(globalThis,function factory(locomotion){
 'use strict';
 const finite=Number.isFinite,rad=Math.PI/180;
 const sides=['L','R'],clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
 const box=r=>r&&[r.x,r.y,r.w,r.h].every(finite)&&r.w>0&&r.h>0&&finite(r.x+r.w)&&finite(r.y+r.h);
 const intersects=(a,b)=>a.x<=b.x+b.w&&a.x+a.w>=b.x&&a.y<=b.y+b.h&&a.y+a.h>=b.y;
 // Intentionally broad rectangle, for the review skeleton only. No moving obstacle prediction.
 function envelope(from,to){
  if(!from||!to||![from.x,from.y,to.x,to.y].every(finite))throw Error('invalid_root');
  return {x:50+Math.min(from.x,to.x),y:75+Math.min(from.y,to.y),w:600+Math.abs(to.x-from.x),h:555+Math.abs(to.y-from.y)};
 }
 function clearance(candidate){
  const obs=candidate.observation;
  if(!obs||!Array.isArray(obs.elements)||obs.elements.length>32||!obs.elements.every(e=>e&&box(e.rect)))return false;
  const sweep=envelope(candidate.from,candidate.to);
  return !obs.elements.some(e=>intersects(sweep,e.rect));
 }
 function anatomy(state){
  const step=state.step,u=step?clamp(step.progress,0,1):0,blend=step?Math.sin(Math.PI*u)**2:0;
  const support=step?(step.side==='L'?'R':'L'):null;
  const shift=support?(support==='L'?-5:5)*blend:0;
  const root={x:state.root.x+shift,y:state.root.y-2*blend};
  const legs={},feet={};
  for(const side of sides){
   const old=state.legs[side],l=locomotion.solveLeg(side,root,old.ankle,old.stance);
   legs[side]=l;
   // Keep stance sole fixed. Swing articulation goes to zero at both contacts.
   const pitch=old.stance?0:12*blend*Math.cos(Math.PI*u),toeCurl=old.stance?0:8*blend;
   const dir=[Math.cos(pitch*rad),Math.sin(pitch*rad)],a=l.ankle;
   const heel=[a[0]-8*dir[0],a[1]-8*dir[1]],ball=[a[0]+12*dir[0],a[1]+12*dir[1]];
   const toe=[ball[0]+6*Math.cos((pitch-toeCurl)*rad),ball[1]+6*Math.sin((pitch-toeCurl)*rad)];
   feet[side]={heel,ball,toe,pitch,toeCurl,stance:old.stance};
  }
  const loadL=.5+(support==='L'?.5:support==='R'?-.5:0)*blend;
  const torso=state.body.torso;
  const mesh={vertices:torso.vertices.map(([x,y],i)=>[x+state.root.x+(i>=5?shift:i>=2?shift*.45:0),y+state.root.y-(i>=5?2*blend:i>=2?blend:0)]),triangles:torso.triangles.map(t=>t.slice())};
  return {legs,feet,pelvis:{x:root.x,y:root.y,rotationHint:shift*.7,rotationApplied:false},mesh,load:{L:loadL,R:1-loadL,physical:false},activationAllowed:false};
 }
 function create(side,torso){
  const base=locomotion.create(side,torso,clearance);
  const decorate=s=>({...s,anatomy:anatomy(s),collisionScope:'static_review_envelope'});
  return Object.freeze({snapshot:()=>decorate(base.snapshot()),tick:(now,obs,intent)=>{const r=base.tick(now,obs,intent);return {...r,state:decorate(r.state)};},pause:()=>decorate(base.pause()),resume:()=>decorate(base.resume()),ingestSpeech:base.ingestSpeech});
 }
 return Object.freeze({create,anatomy,envelope,clearance});
});
