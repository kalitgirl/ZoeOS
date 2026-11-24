/* Screen-space reach planning only. Never clicks or changes UI elements. */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.ZoeUIReach=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const finite=Number.isFinite;
  const point=p=>p&&finite(p.x)&&finite(p.y)&&Math.abs(p.x)<=100000&&Math.abs(p.y)<=100000;
  function plan({shoulder,target,upper,forearm,bend=1,reducedMotion=false}={}){
    if(!point(shoulder)||!point(target)||![upper,forearm].every(v=>finite(v)&&v>0&&v<=4096)||![1,-1].includes(bend)||typeof reducedMotion!=='boolean') throw new Error('invalid_reach_geometry');
    if(reducedMotion) return {status:'neutral',reason:'reduced_motion'};
    const dx=target.x-shoulder.x,dy=target.y-shoulder.y,d=Math.hypot(dx,dy);
    const min=Math.sqrt(upper*upper+forearm*forearm+2*upper*forearm*Math.cos(150*Math.PI/180));
    const max=upper+forearm;
    if(d<min||d>max||d===0) return {status:'reposition_required',reason:'outside_arm_workspace'};
    const axis=Math.atan2(dy,dx);
    const angle=Math.acos(Math.max(-1,Math.min(1,(upper*upper+d*d-forearm*forearm)/(2*upper*d))));
    const a=axis+bend*angle;
    const elbow={x:shoulder.x+upper*Math.cos(a),y:shoulder.y+upper*Math.sin(a)};
    return {status:'ready',shoulder:{...shoulder},elbow,wrist:{...target},
      shoulderAngle:a,forearmAngle:Math.atan2(target.y-elbow.y,target.x-elbow.x),
      visualOnly:true,executionAuthorized:false};
  }
  return Object.freeze({plan});
});
