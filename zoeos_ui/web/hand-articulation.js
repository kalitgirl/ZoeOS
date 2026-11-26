/* Local hand kinematics, in a flexion plane; no artwork or renderer changes. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeHandArticulation=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const limits=Object.freeze({finger:Object.freeze([90,110,90]),thumb:Object.freeze([55,80])});
  const finite=Number.isFinite;
  function digit({base,lengths,flexion,heading=0,thumb=false}={}){
    const caps=thumb===true?limits.thumb:limits.finger;
    if(typeof thumb!=='boolean'||!base||![base.x,base.y,heading].every(finite)||!Array.isArray(lengths)||!Array.isArray(flexion)||lengths.length!==caps.length||flexion.length!==caps.length||lengths.some(v=>!finite(v)||v<=0||v>4096)||flexion.some((v,i)=>!finite(v)||v<0||v>caps[i]))throw new Error('invalid_digit_geometry');
    let x=base.x,y=base.y,angle=heading;
    const joints=[{x,y}];
    for(let i=0;i<caps.length;i++){
      angle+=flexion[i]*Math.PI/180;
      x+=lengths[i]*Math.cos(angle);y+=lengths[i]*Math.sin(angle);
      joints.push({x,y});
    }
    return {joints,tip:joints[joints.length-1],liveVerified:false};
  }
  function wrist({flexion=0,deviation=0}={}){
    if(!finite(flexion)||flexion< -70||flexion>80||!finite(deviation)||deviation< -20||deviation>35)throw new Error('invalid_wrist_angles');
    return {flexion,deviation,forearmTwist:0,liveVerified:false};
  }
  return Object.freeze({digit,wrist,limits});
});
