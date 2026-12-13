/* RC159: in-place planar gait and secondary motion on a shared review clock. Not a native rig, mesh binding, locomotion or full-body collision certificate. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-coordinated-attention-review.js'));else root.ZoeWholeBodyReview=factory(root.ZoeCoordinatedAttentionReview);})(globalThis,function factory(attention){
 'use strict';
 const tau=2*Math.PI,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),approach=(a,b,d)=>a+clamp(b-a,-d,d);
 const finite=Number.isFinite,dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const hips={L:[319,445],R:[371,445]},upper=87,lower=87,ground=610;
 // A planar, in-place gait. Each leg's two links keep their lengths.
 function leg(side,phase,weight){
  const h=hips[side].slice(),p=(phase+(side==='R'?.5:0))%1,swing=p>=.5,u=swing?(p-.5)*2:p*2;
  const x=h[0]+weight*(swing?-32*Math.cos(Math.PI*u):32*Math.cos(Math.PI*u));
  const y=ground-(swing?weight*21*Math.sin(Math.PI*u)**2:0),foot=[x,y],d=dist(h,foot);
  if(d>upper+lower||d<Math.abs(upper-lower)||d===0)throw Error('unreachable_leg');
  const dx=(x-h[0])/d,dy=(y-h[1])/d,a=(upper*upper-lower*lower+d*d)/(2*d),b=Math.sqrt(Math.max(0,upper*upper-a*a));
  const k=[h[0]+dx*a-dy*b,h[1]+dy*a+dx*b];
  return {hip:h,knee:k,ankle:foot,stance:!swing||weight===0};
 }
 // Shared proxy vertices. Shoulder and hip boundaries remain fixed for RC158 clearance.
 function torsoMesh(breath){
  if(!finite(breath)||Math.abs(breath)>1)throw Error('invalid_breath');
  const v=[[265,260],[425,260],[300,350],[345,350],[390,350],[319,445],[371,445]];
  v[2][0]-=breath*3;v[4][0]+=breath*3;
  return {vertices:v,triangles:[[0,1,3],[0,3,2],[1,4,3],[2,3,5],[3,6,5],[3,4,6]]};
 }
 function hairGeometry(roll,angles){
  const r=roll*Math.PI/180,p=[345+50*Math.sin(r),245-50*Math.cos(r)],out=[p];
  let a=r;
  for(const angle of angles){a+=angle*Math.PI/180;const last=out.at(-1);out.push([last[0]+28*Math.sin(a),last[1]+28*Math.cos(a)]);}
  return out;
 }
 function create(side,torso){
  const base=attention.create(side,torso);
  let time=null,lastAccepted=null,phase=0,weight=0,elapsed=0,angles=[0,0,0],velocities=[0,0,0],previousRoll=0,paused=false;
  const snapshot=()=>{const s=base.snapshot(),breath=Math.sin(elapsed*tau/4);return {attention:s,phase,walkWeight:weight,elapsed,breath,torso:torsoMesh(breath),legs:{L:leg('L',phase,weight),R:leg('R',phase,weight)},hair:{angles:angles.slice(),points:hairGeometry(s.headRoll,angles)},owners:{arm:'attention',jaw:'speech',legs:'gait',hair:'secondary_motion',torso:'breathing_proxy'},paused,activationAllowed:false};};
  function pause(){paused=true;return snapshot();}
  function resume(){paused=false;time=null;return snapshot();}
  function tick(now,obs,intent){
   const fail=reason=>({accepted:false,reason,state:snapshot()});
   if(paused)return fail('paused');
   if(!finite(now)||now<0||(lastAccepted!==null&&now<=lastAccepted))return fail('invalid_clock');
   if(!intent||typeof intent.walking!=='boolean')return fail('invalid_intent');
   if(time!==null&&now-time>100){paused=true;return fail('clock_gap');}
   const dt=time===null?(lastAccepted===null?.016:Math.min(.016,(now-lastAccepted)/1000)):Math.min(.05,(now-time)/1000);
   const result=base.tick(now,obs,{mode:intent.mode,id:intent.id},dt);
   if(!result.accepted)return fail(result.reason);
   time=now;lastAccepted=now;elapsed+=dt;
   weight=approach(weight,intent.walking?1:0,dt*2);
   if(weight>0)phase=(phase+dt*1.2)%1;
   else phase=0;
   const roll=result.state.headRoll,drive=clamp((previousRoll-roll)/dt*.08,-20,20);previousRoll=roll;
   // Bounded semi-implicit substeps; angle and velocity are reset at a hard limit.
   const steps=Math.max(1,Math.ceil(dt/.008)),h=dt/steps;
   for(let j=0;j<steps;j++)for(let i=0;i<3;i++){
     const target=(i===0?drive:angles[i-1]*.65)+weight*3*Math.sin(phase*tau-i*.6);
     velocities[i]=clamp(velocities[i]+(90*(target-angles[i])-16*velocities[i])*h,-120,120);
     const next=angles[i]+velocities[i]*h;angles[i]=clamp(next,-25,25);if(next!==angles[i])velocities[i]=0;
   }
   return {accepted:true,armMoved:result.armMoved,armBlocked:result.armBlocked,reason:result.reason,state:snapshot()};
  }
  return Object.freeze({snapshot,tick,pause,resume,ingestSpeech:base.ingestSpeech});
 }
 return Object.freeze({create,leg,torsoMesh,hairGeometry,upper,lower,ground});
});
