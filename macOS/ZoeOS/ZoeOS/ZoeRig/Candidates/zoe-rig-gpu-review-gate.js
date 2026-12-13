/* RC170: diagnostic acceptance gate, never activates production rendering. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigGPUReviewGate=factory();})(globalThis,function(){
 'use strict';
 function compare(a,b){
  if(!a||!b||a.length!==b.length||a.length%4)throw Error('invalid_raster');
  let changed=0,channels=0,maxDelta=0,sum=0;
  for(let i=0;i<a.length;i+=4){let pixel=false;for(let j=0;j<4;j++){const d=Math.abs(a[i+j]-b[i+j]);if(d){pixel=true;channels++;sum+=d;maxDelta=Math.max(maxDelta,d);}}if(pixel)changed++;}
  return {pixels:a.length/4,changed,channels,maxDelta,sum,exact:changed===0};
 }
 function assess({renderer='',frames=0,exact=0,restored=0,batches=0,fallbackExact=false,contextLost=false}={}){
  const software=/swiftshader|llvmpipe|software|softpipe/i.test(renderer);
  const reasons=[];
  if(!renderer||software)reasons.push('hardware_not_verified');
  if(!Number.isSafeInteger(frames)||frames<1||exact!==frames||restored!==frames)reasons.push('raster_or_restore_mismatch');
  if(!Number.isSafeInteger(batches)||batches<1)reasons.push('no_gpu_batches');
  if(!fallbackExact||!contextLost)reasons.push('fallback_not_verified');
  return {software,reviewEligible:reasons.length===0,reasons,activationAllowed:false};
 }
 return Object.freeze({compare,assess});
});
