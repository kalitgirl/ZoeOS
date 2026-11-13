/* Deterministic blink timeline; no timers or artwork mutation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeFacialBlinkPolicy=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function sample(elapsed,{double=false,reducedMotion=false}={}){
 if(reducedMotion||!Number.isFinite(elapsed)||elapsed<0)return 0;
 const pulse=t=>t<0||t>=.22?0:t<.085?t/.085:1-(t-.085)/.135;
 return clamp(Math.max(pulse(elapsed),double?pulse(elapsed-.32):0),0,1);
}
function interval(seed,{attending=false}={}){
 const n=Number.isFinite(seed)?clamp(seed,0,1):.5;
 return (attending?4:2.5)+n*3;
}
return Object.freeze({sample,interval});
});
