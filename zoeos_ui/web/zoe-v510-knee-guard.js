/* Select the existing IK candidate from the requested knee flexion. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeV510KneeGuard=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
function stableKneeBranch({preference,side,hip,restKnee,restAnkle,flex,prior,legacy}) {
  if(preference!=='nearest')return legacy;
  if(![hip,restKnee,restAnkle].every(p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y))||!Number.isFinite(flex))return legacy;
  const u={x:restKnee.x-hip.x,y:restKnee.y-hip.y};
  const v={x:restAnkle.x-restKnee.x,y:restAnkle.y-restKnee.y};
  if(Math.hypot(u.x,u.y)<1e-6||Math.hypot(v.x,v.y)<1e-6)return legacy;
  const rest=Math.atan2(v.y,v.x)-Math.atan2(u.y,u.x);
  const bend=Math.sin(rest+flex*Math.PI/180);
  // A straight requested pose is ambiguous; retain the last known branch.
  if(Math.abs(bend)<Math.sin(Math.PI/180))return prior===0||prior===1?prior:legacy;
  // Candidate 0 has positive hip-ankle / hip-knee cross product.
  return bend>0?1:0;
}
return Object.freeze({stableKneeBranch});
});
