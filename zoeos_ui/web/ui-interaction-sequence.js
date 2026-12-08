/* Explicit host-driven sequence. No automatic startup or DOM actions. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeUIInteractionSequence=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  function create({rig,readPlan,approach}={}){
    if(!rig||!['snapshot','moveToPoint','stopWalking','setGesture'].every(k=>typeof rig[k]==='function')||typeof readPlan!=='function'||typeof approach!=='function')throw new Error('invalid_sequence_host');
    let active=null;
    function available(){const s=rig.snapshot();return s?.ready===true&&!s.paused&&!s.suspended&&!s.faceViewer&&s.presence?.mode==='room';}
    async function run({ownerAuthorized=false,signal}={}){
      if(ownerAuthorized!==true)return {status:'blocked',reason:'authorization_required'};
      if(active||!available()||signal?.aborted)return {status:'blocked',reason:'unavailable'};
      const token={moving:false,cancelled:false};active=token;
      const cancel=()=>{token.cancelled=true;if(token.moving)rig.stopWalking();};
      signal?.addEventListener('abort',cancel,{once:true});
      try{
        let plan=readPlan();
        if(plan?.status==='reposition_required'){
          const goal=approach(plan);
          if(!goal||!Number.isFinite(goal.x)||!Number.isFinite(goal.depth)||goal.x<.13||goal.x>.87||goal.depth<.07||goal.depth>.84)return {status:'blocked',reason:'no_safe_approach'};
          token.moving=true;
          const arrived=await rig.moveToPoint(goal,{gait:'walk'});
          token.moving=false;
          if(token.cancelled||arrived!==true||!available())return {status:'cancelled',reason:'arrival_not_confirmed'};
          plan=readPlan();
        }
        if(token.cancelled||!available())return {status:'cancelled'};
        if(plan?.status!=='ready'||plan.gesture!=='point')return {status:'blocked',reason:'unsupported_or_unready_pose'};
        // Existing rig supports a timed generic point, not exact IK retargeting.
        rig.setGesture('point',1200);
        return {status:'gesture_requested',exactContactVerified:false};
      }finally{signal?.removeEventListener('abort',cancel);active=null;}
    }
    return {run};
  }
  return {create};
});
