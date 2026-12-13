/* RC171: explicit shader and multisample review configurations.
 * No live renderer installation; unsupported modes fail closed in the harness. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigGPURasterReview=factory();})(globalThis,function(){
 'use strict';
 const modes=Object.freeze(['baseline','highp','msaa','highp-msaa']);
 function config(mode){
  if(!modes.includes(mode))throw Error('invalid_mode');
  return {precision:mode.includes('highp')?'highp':'mediump',antialias:mode.includes('msaa'),activationAllowed:false};
 }
 function summarize(diff){
  if(!Array.isArray(diff)||!diff.length||diff.some(x=>!x||!Number.isSafeInteger(x.pixels)||x.pixels<=0||!Number.isSafeInteger(x.changed)||x.changed<0||x.changed>x.pixels||!Number.isSafeInteger(x.maxDelta)||x.maxDelta<0||x.maxDelta>255))throw Error('invalid_comparisons');
  const pixels=diff.reduce((a,b)=>a+b.pixels,0),changed=diff.reduce((a,b)=>a+b.changed,0);
  return {frames:diff.length,exact:diff.filter(x=>x.changed===0).length,pixels,changed,changedFraction:changed/pixels,maxDelta:Math.max(...diff.map(x=>x.maxDelta)),activationAllowed:false};
 }
 return Object.freeze({modes,config,summarize});
});
