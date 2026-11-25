/* Plan index-tip contact in screen space without moving the live rig. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./ui-reach.js'),require('./hand-poses.js'));
  else root.ZoeFingertipTarget=factory(root.ZoeUIReach,root.ZoeHandPoses);
})(typeof globalThis!=='undefined'?globalThis:this,function(reach,hands){
  'use strict';
  const point=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  const wrap=a=>Math.atan2(Math.sin(a),Math.cos(a));
  // Closed inflated rectangles conservatively include limb thickness.
  function collisionBoxes(obstacles,padding){
    if(!Array.isArray(obstacles)||obstacles.length>32||!Number.isFinite(padding)||padding<0||padding>4096)throw new Error('invalid_collision_policy');
    return obstacles.map(r=>{
      if(!r||![r.left,r.top,r.width,r.height].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000)||r.width<=0||r.height<=0)throw new Error('invalid_collision_rect');
      return [[r.left-padding,r.left+r.width+padding],[r.top-padding,r.top+r.height+padding]];
    });
  }
  function segmentHits(a,b,box){
    let lo=0,hi=1;
    for(const [i,k] of ['x','y'].entries()){
      const d=b[k]-a[k], [min,max]=box[i];
      if(d===0){if(a[k]<min||a[k]>max)return false;continue;}
      const t0=(min-a[k])/d,t1=(max-a[k])/d;
      lo=Math.max(lo,Math.min(t0,t1));hi=Math.min(hi,Math.max(t0,t1));
      if(lo>hi)return false;
    }
    return true;
  }
  function collides(arm,hand,boxes){
    const segments=[[arm.shoulder,arm.elbow],[arm.elbow,arm.wrist]];
    for(const digit of Object.values(hand.digits)){
      segments.push([arm.wrist,digit.joints[0]]);
      for(let i=1;i<digit.joints.length;i++)segments.push([digit.joints[i-1],digit.joints[i]]);
    }
    return boxes.some(box=>segments.some(([a,b])=>segmentHits(a,b,box)));
  }
  function plan({shoulder,target,upper,forearm,landmarks,side,reducedMotion=false,obstacles=[],padding=0}={}){
    if(!point(shoulder)||!point(target)||![upper,forearm].every(v=>Number.isFinite(v)&&v>0&&v<=4096)||typeof reducedMotion!=='boolean')throw new Error('invalid_tip_target');
    if(reducedMotion)return {status:'neutral',reason:'reduced_motion'};
    if(!reach?.plan||!hands?.pose)return {status:'blocked',reason:'planner_unavailable'};
    const boxes=collisionBoxes(obstacles,padding);
    let rejectedCollisions=0;
    const offset=hands.pose({to:'point',landmarks,side,wristOrigin:{x:0,y:0}}).indexTip;
    if(!point(offset)||Math.hypot(offset.x,offset.y)<=0)throw new Error('invalid_tip_offset');
    const axis=Math.atan2(target.y-shoulder.y,target.x-shoulder.x);
    let best=null;
    // Sample headings in five-degree increments. Use a conservative symmetric
    // 20-degree wrist deviation budget; not a complete anatomical IK solver.
    for(let step=-36;step<36;step++){
      const heading=axis+step*Math.PI/36,c=Math.cos(heading),s=Math.sin(heading);
      const wrist={x:target.x-offset.x*c+offset.y*s,y:target.y-offset.x*s-offset.y*c};
      for(const bend of [1,-1]){
        const arm=reach.plan({shoulder,target:wrist,upper,forearm,bend});
        if(arm.status!=='ready')continue;
        const deviation=wrap(heading-arm.forearmAngle)*180/Math.PI;
        if(Math.abs(deviation)>20+1e-9)continue;
        const hand=hands.pose({to:'point',landmarks,side,wristOrigin:wrist,heading});
        const error=Math.hypot(hand.indexTip.x-target.x,hand.indexTip.y-target.y);
        if(error>1e-6)continue;
        if(collides(arm,hand,boxes)){rejectedCollisions++;continue;}
        if(!best||Math.abs(deviation)<Math.abs(best.wristDeviation))best={status:'ready',arm,hand,heading,wristDeviation:deviation,tipError:error,exactContactVerified:false,executionAuthorized:false};
      }
    }
    if(best)return {...best,collisionChecks:{obstacleCount:boxes.length,rejectedCollisions,renderedVerified:false}};
    return {status:'reposition_required',reason:rejectedCollisions?'collision_blocked':'no_sampled_safe_pose',executionAuthorized:false};
  }
  return Object.freeze({plan});
});
