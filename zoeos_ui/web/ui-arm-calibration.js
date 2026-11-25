/* Source v5.10 default pivots; calibration only, not a live joint measurement. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeUIArmCalibration=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const anchors=Object.freeze({L:Object.freeze([[265,260],[250,390],[240,500]].map(Object.freeze)),R:Object.freeze([[425,260],[457,390],[465,500]].map(Object.freeze))});
  const rotate=(x,y,a)=>[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)];
  function measure({side,frame,shoulderAngle,elbowAngle,rootOffset}={}){
    if(!Object.hasOwn(anchors,side)||!frame||!rootOffset||![frame.left,frame.top,frame.scale,shoulderAngle,elbowAngle,rootOffset.x,rootOffset.y].every(Number.isFinite)||frame.scale<=0||frame.scale>10||Math.abs(shoulderAngle)>65||Math.abs(elbowAngle)>65)throw new Error('invalid_arm_calibration');
    const [s,e,w]=anchors[side],a=shoulderAngle*Math.PI/180,b=elbowAngle*Math.PI/180;
    const u=rotate(e[0]-s[0],e[1]-s[1],a),f=rotate(w[0]-e[0],w[1]-e[1],a+b);
    const screen=(x,y)=>({x:frame.left+(x+rootOffset.x)*frame.scale,y:frame.top+(y+rootOffset.y)*frame.scale});
    return {shoulder:screen(...s),elbow:screen(s[0]+u[0],s[1]+u[1]),wrist:screen(s[0]+u[0]+f[0],s[1]+u[1]+f[1]),upper:Math.hypot(...u)*frame.scale,forearm:Math.hypot(...f)*frame.scale,side,liveVerified:false};
  }
  return Object.freeze({measure,anchors});
});
