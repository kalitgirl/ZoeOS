/* Capability-gated facial controls; never modifies canonical artwork or limb joints. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeFacialRigPolicy=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const limits=Object.freeze({headYaw:.36,headPitch:.18,eyeX:.72,eyeY:.62,blink:1});
 function resolve(gaze,capabilities,{blink=0,reducedMotion=false}={}){
  const result={};
  for(const [key,limit] of Object.entries(limits)){
   const value=key==='blink'?blink:gaze?.[key];
   result[key]=!reducedMotion&&capabilities?.[key]===true&&Number.isFinite(value)
    ? Math.max(key==='blink'?0:-limit,Math.min(limit,value)):0;
  }
  return Object.freeze(result);
 }
 return Object.freeze({resolve,limits});
});
