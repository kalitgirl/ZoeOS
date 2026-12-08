/* Detached torso posture proposal from the existing gait snapshot. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoePosture=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const finite=(v,d=0)=>Number.isFinite(v)?v:d;
  function calculate({gait,balance,gesture='idle',reducedMotion=false}={}){
    if(!gait||![gait.lean,gait.sway,gait.torsoTwist,gait.shoulderRoll,gait.headTilt,gait.bob].every(Number.isFinite)||typeof reducedMotion!=='boolean'||!['idle','point','wave','thinking','celebrate','nod'].includes(gesture))throw new Error('invalid_posture_input');
    if(balance&&(!balance.correction||![balance.correction.x,balance.correction.depth].every(Number.isFinite)||!['double','left','right','airborne'].includes(balance.support)))throw new Error('invalid_balance_input');
    const active=reducedMotion?0:1;
    const correction=balance?.support==='airborne'?{x:0,depth:0}:balance?.correction||{x:0,depth:0};
    const pelvisTilt=clamp(finite(gait.lean)*.32+correction.x*.25,-.12,.12)*active;
    const pelvisYaw=clamp(finite(gait.sway)*.45,-.08,.08)*active;
    const spineLean=clamp(finite(gait.lean)*.68+correction.depth*.2,-.16,.16)*active;
    const spineTwist=clamp(-finite(gait.torsoTwist)*.72,-.18,.18)*active;
    const shoulderCounter=clamp(-finite(gait.torsoTwist)*.28+finite(gait.shoulderRoll),-.16,.16)*active;
    const headStabilise=clamp(-finite(gait.headTilt)*.65,-.12,.12)*active;
    const gestureBias=gesture==='thinking'?.035:gesture==='celebrate'?-.025:0;
    return Object.freeze({pelvisTilt,pelvisYaw,spineLean,spineTwist,shoulderCounter,headStabilise:clamp(headStabilise+gestureBias,-.12,.12),verticalBob:finite(gait.bob)*active,source:'gait_snapshot',advisoryOnly:true,rendererVerified:false});
  }
  return Object.freeze({calculate});
});
