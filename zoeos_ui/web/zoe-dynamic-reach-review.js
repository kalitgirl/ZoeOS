/* RC156: review-only dynamic arm transport. Requires authoritative bounded obstacle forecasts. Immediate fail-closed holds override motion smoothing. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-arm-reach-review.js'),require('./zoe-arm-clearance-review.js'));else root.ZoeDynamicReachReview=factory(root.ZoeArmReachReview,root.ZoeArmClearanceReview);})(globalThis,function factory(arm,clearance){
 'use strict';
 const keys=['shoulder','elbow','wrist'], finite=Number.isFinite;
 const copyPose=p=>Object.fromEntries(keys.map(k=>[k,p[k]]));
 const norm=(a,b)=>Math.hypot(...keys.map(k=>a[k]-b[k]));
 const box=r=>r&&[r.x,r.y,r.w,r.h].every(x=>finite(x)&&Math.abs(x)<=10000)&&r.w>0&&r.h>0;
 const union=(a,b,pad)=>({x:Math.min(a.x,b.x)-pad,y:Math.min(a.y,b.y)-pad,w:Math.max(a.x+a.w,b.x+b.w)-Math.min(a.x,b.x)+2*pad,h:Math.max(a.y+a.h,b.y+b.h)-Math.min(a.y,b.y)+2*pad});
 const STEP_MS=50,MAX_AGE_MS=100,MAX_SPEED=60,ACCEL=180;
 // Bounds must enclose the entire obstacle motion over [observedAt, validUntil].
 // A straight translation between endpoints is enclosed; other motion requires extra padding.
 function forecast(sample,now){
  if(!sample||!Number.isSafeInteger(sample.sequence)||sample.sequence<0||!finite(sample.observedAt)||!finite(sample.validUntil)||sample.observedAt>now||now-sample.observedAt>MAX_AGE_MS||sample.validUntil<now+STEP_MS||!box(sample.torso)||!Array.isArray(sample.obstacles)||sample.obstacles.length>32)throw Error('invalid_or_stale_forecast');
  const ids=new Set();
  const obstacles=sample.obstacles.map(o=>{
   if(!o||typeof o.id!=='string'||!o.id||ids.has(o.id)||!box(o.from)||!box(o.to)||!finite(o.padding)||o.padding<0||o.padding>500)throw Error('invalid_obstacle_forecast');
   ids.add(o.id);return union(o.from,o.to,o.padding);
  });
  return {torso:{...sample.torso},obstacles};
 }
 function create(controller,sk,side,start){
  if(!arm.valid(start)||!['L','R'].includes(side)||!controller||typeof controller.snapshot!=='function'||typeof controller.carry!=='function'||!sk||typeof sk.forward!=='function')throw Error('invalid_session');
  let pose=copyPose(start),goal=null,paused=false,status='idle',speed=0,lastSequence=-1,lastNow=null,lastObserved=-Infinity,lastWaypoint=null;
  const snapshot=()=>({pose:copyPose(pose),goal:goal&&copyPose(goal),paused,status,speed,lastSequence,activationAllowed:false});
  const hold=(reason)=>{speed=0;lastWaypoint=null;status=reason;return {accepted:false,reason,state:snapshot()};};
  function setTarget(p){if(!arm.valid(p))throw Error('invalid_target');goal=copyPose(p);speed=0;lastWaypoint=null;status=paused?'paused':'ready';return snapshot();}
  function pause(){paused=true;return hold('paused').state;}
  function resume(){paused=false;speed=0;lastWaypoint=null;lastNow=null;status=goal?'ready':'idle';return snapshot();}
  function tick(now,sample){
   if(paused)return hold('paused');
   if(!finite(now)||now<0||(lastNow!==null&&now<=lastNow))return hold('invalid_clock');
   const gap=lastNow===null?16:now-lastNow;lastNow=now;
   if(gap>MAX_AGE_MS)return hold('clock_gap');
   if(!goal)return hold('no_target');
   let bounds;
   try{bounds=forecast(sample,now);}catch(e){return hold(e.message);}
   if(sample.sequence<=lastSequence||sample.observedAt<lastObserved)return hold('replayed_forecast');
   lastSequence=sample.sequence;lastObserved=sample.observedAt;
   const state=controller.snapshot(),expected=arm.frame(side,pose),actual=state.frame;
   if(state.side!==side||state.phase!=='attached'||!state.localObject||!actual||!Array.isArray(actual.position)||actual.position.length!==3||actual.position.some((v,i)=>!finite(v)||Math.abs(v-expected.position[i])>1e-7)||actual.yaw!==0||Math.abs((actual.roll??0)-expected.roll)>1e-7||!finite(actual.roll??0))return hold('attachment_or_frame_mismatch');
   let scene,route;
   try{
    scene={...bounds,handRadius:12,handSegments:Object.values(sk.forward(state.pose,side)).flatMap(chain=>[[[0,0],chain[0].slice(0,2)],...chain.slice(1).map((q,i)=>[chain[i].slice(0,2),q.slice(0,2)])]),object:state.localObject};
    const still=clearance.certify(side,pose,pose,scene);
    if(!still.accepted)return hold('current_clearance_unverified:'+still.reason);
    if(norm(pose,goal)<1e-8){speed=0;status='arrived';return {accepted:true,moved:false,state:snapshot()};}
    route=clearance.plan(side,pose,goal,scene);
    if(!route.accepted)return hold('route_blocked:'+route.reason);
   }catch(e){return hold('invalid_geometry');}
   const waypoint=route.waypoints.find(q=>norm(pose,q)>1e-8);
   if(!waypoint)return hold('empty_route');
   const d=norm(pose,waypoint),dt=Math.min(gap,STEP_MS)/1000;
   if(!lastWaypoint||norm(lastWaypoint,waypoint)>1e-7)speed=0;
   lastWaypoint=copyPose(waypoint);
   const nextSpeed=Math.min(MAX_SPEED,speed+ACCEL*dt,Math.sqrt(2*ACCEL*d));
   const step=Math.min(d,nextSpeed*dt),q=arm.mix(pose,waypoint,step/d);
   if(!clearance.certify(side,pose,q,scene).accepted)return hold('step_blocked');
   const result=arm.move(controller,side,q);
   if(!result.accepted)return hold('carry_rejected:'+result.reason);
   pose=copyPose(q);speed=step===d?0:nextSpeed;status=norm(pose,goal)<1e-8?'arrived':'moving';
   return {accepted:true,moved:true,routeWaypoints:route.waypoints.length,state:snapshot()};
  }
  return Object.freeze({snapshot,setTarget,pause,resume,tick});
 }
 return Object.freeze({forecast,create,STEP_MS,MAX_AGE_MS,MAX_SPEED,ACCEL});
});
