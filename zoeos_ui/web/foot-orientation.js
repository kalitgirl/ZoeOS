/* Screen-plane ankle articulation. Explicit artwork landmarks, no automatic mirroring. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeFootOrientation=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const point=p=>p&&[p.x,p.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000);
  const rad=Math.PI/180,wrap=a=>Math.atan2(Math.sin(a),Math.cos(a));
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  function solve({ankle,heel,toe,sole,lowerRotation,desiredHeading,flexionSign,groundTarget=null}={}){
    if(![ankle,heel,toe,sole].every(point)||![lowerRotation,desiredHeading].every(Number.isFinite)||![-1,1].includes(flexionSign)||(groundTarget!==null&&!point(groundTarget)))throw new Error('invalid_foot_calibration');
    const dx=toe.x-heel.x,dy=toe.y-heel.y;
    if(Math.hypot(dx,dy)<1e-6)throw new Error('undefined_toe_direction');
    const requested=wrap(desiredHeading-Math.atan2(dy,dx));
    const relative=wrap(requested-lowerRotation)/rad*flexionSign;
    const flexion=clamp(relative,-50,20);
    const rotation=wrap(lowerRotation+flexion*flexionSign*rad);
    const c=Math.cos(rotation),s=Math.sin(rotation);
    const rotate=p=>({x:p.x*c-p.y*s,y:p.x*s+p.y*c});
    const offset=rotate(sole);
    const origin=groundTarget?{x:groundTarget.x-offset.x,y:groundTarget.y-offset.y}:{...ankle};
    const world=p=>{const q=rotate(p);return {x:origin.x+q.x,y:origin.y+q.y};};
    const actualHeading=wrap(Math.atan2(dy,dx)+rotation);
    return {status:Math.abs(wrap(actualHeading-desiredHeading))<1e-8?'ready':'orientation_limited',rotation,flexion,ankle:origin,heel:world(heel),toe:world(toe),sole:world(sole),ankleCorrection:{x:origin.x-ankle.x,y:origin.y-ankle.y},rendererVerified:false,executionAuthorized:false};
  }
  return Object.freeze({solve});
});
