/* Planar leg IK with an explicitly calibrated, persistent knee bend sign. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeKneeConstraint=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const point=p=>p&&[p.x,p.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000);
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  function solve({hip,target,upper,lower,bendSign,maxFlexion=120}={}){
    if(!point(hip)||!point(target)||![upper,lower].every(v=>Number.isFinite(v)&&v>0&&v<=4096)||![1,-1].includes(bendSign)||!Number.isFinite(maxFlexion)||maxFlexion<=0||maxFlexion>=180)throw new Error('invalid_leg_calibration');
    const dx=target.x-hip.x,dy=target.y-hip.y,raw=Math.hypot(dx,dy);
    if(raw<1e-8)return {status:'blocked',reason:'undefined_target_direction'};
    const min=Math.hypot(upper+lower*Math.cos(maxFlexion*Math.PI/180),lower*Math.sin(maxFlexion*Math.PI/180));
    const d=clamp(raw,min,upper+lower),ux=dx/raw,uy=dy/raw;
    const ankle={x:hip.x+ux*d,y:hip.y+uy*d};
    const along=(upper*upper-lower*lower+d*d)/(2*d);
    const height=Math.sqrt(Math.max(0,upper*upper-along*along));
    const knee={x:hip.x+ux*along-bendSign*uy*height,y:hip.y+uy*along+bendSign*ux*height};
    const flexion=Math.acos(clamp((d*d-upper*upper-lower*lower)/(2*upper*lower),-1,1))*180/Math.PI;
    return {status:'ready',hip:{...hip},knee,ankle,bendSign,flexion,clamped:Math.abs(raw-d)>1e-7,targetError:Math.abs(raw-d),rendererVerified:false,executionAuthorized:false};
  }
  return Object.freeze({solve});
});
