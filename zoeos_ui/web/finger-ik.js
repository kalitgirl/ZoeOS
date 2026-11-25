/* Bounded planar fingertip IK; numerical targets only, not physical contact. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeFingerIK=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const LIMITS=[90,110,90],rad=Math.PI/180;
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=10000);
 const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
 const validAngles=a=>Array.isArray(a)&&a.length===3&&a.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=LIMITS[i]);
 function geometry(rig,digit){
  if(!['index','middle','ring','little'].includes(digit)||!Array.isArray(rig?.bones)||!rig.restTips)throw Error('Calibrated finger required');
  const bones=['MCP','PIP','DIP'].map(j=>rig.bones.find(b=>b.id===digit+'.'+j));
  if(!bones.every(b=>b&&point(b.pivot)&&(b.sign===1||b.sign===-1))||!point(rig.restTips[digit]))throw Error('Missing finger geometry');
  const rest=[...bones.map(b=>b.pivot),rig.restTips[digit]].map(p=>[...p]);
  if(rest.slice(1).some((p,i)=>dist(p,rest[i])<.5))throw Error('Degenerate finger');
  return {rest,signs:bones.map(b=>b.sign)};
 }
 function forward(g,angles){
  if(!validAngles(angles))throw Error('Invalid finger angles');
  const out=[[...g.rest[0]]];let theta=0;
  for(let i=0;i<3;i++){
   theta+=angles[i]*g.signs[i]*rad;
   const dx=g.rest[i+1][0]-g.rest[i][0],dy=g.rest[i+1][1]-g.rest[i][1],p=out[i];
   out.push([p[0]+dx*Math.cos(theta)-dy*Math.sin(theta),p[1]+dx*Math.sin(theta)+dy*Math.cos(theta)]);
  }
  return out;
 }
 function solve(rig,digit,target,{initial=[0,0,0],tolerance=.5}={}){
  if(!point(target)||!validAngles(initial)||!Number.isFinite(tolerance)||tolerance<=0||tolerance>5)throw Error('Invalid target or options');
  const g=geometry(rig,digit);
  const reach=g.rest.slice(1).reduce((sum,p,i)=>sum+dist(p,g.rest[i]),0);
  const outside=dist(target,g.rest[0])>reach+1e-8;
  let best=null,evaluations=0;
  function evaluate(a){
   const chain=forward(g,a),error=dist(chain[3],target);evaluations++;
   if(!best||error<best.error-1e-10)best={angles:[...a],chain,error};
   return {chain,error};
  }
  // Multiple deterministic starts reduce local-minimum failures. No claim of global optimality.
  const seeds=[initial,[0,0,0],[45,55,45],[90,110,90],[0,55,90],[90,0,0]];
  for(const seed of seeds){
   let a=[...seed],state=evaluate(a);
   for(let sweep=0;sweep<24;sweep++){
    const before=state.error;
    for(let i=2;i>=0;i--){
     const pivot=state.chain[i],tip=state.chain[3];
     const tx=target[0]-pivot[0],ty=target[1]-pivot[1],vx=tip[0]-pivot[0],vy=tip[1]-pivot[1];
     const turn=Math.atan2(vx*ty-vy*tx,vx*tx+vy*ty)/rad*g.signs[i];
     const trial=[...a];trial[i]=clamp(a[i]+turn,0,LIMITS[i]);
     const candidate=evaluate(trial);
     if(candidate.error<state.error-1e-10){a=trial;state=candidate;}
    }
    if(before-state.error<1e-7)break;
   }
  }
  // Bounded local refinement of the best solution, including joint limits.
  for(const step of [5,2,1,.25,.05])for(let sweep=0;sweep<8;sweep++){
   const before=best.error;
   for(let i=0;i<3;i++)for(const sign of [-1,1]){
    const a=[...best.angles];a[i]=clamp(a[i]+sign*step,0,LIMITS[i]);evaluate(a);
   }
   if(before-best.error<1e-9)break;
  }
  return {...best,digit,target:[...target],evaluations,
   status:best.error<=tolerance?'within_tolerance':outside?'outside_length_bound':'not_converged',
   physicalContactVerified:false,renderReady:false};
 }
 return Object.freeze({geometry,forward,solve});
});
