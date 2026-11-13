/* Semantic attention arbitration; independent of artwork and limb motion. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeAttentionPolicy=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const valid=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
const point=p=>({x:clamp(p.x,-1,1),y:clamp(p.y,-1,1)});
function select({destination,pointer,interfaceTarget,attending=false,moving=false,hints,seed=0,reducedMotion=false}={}){
 if(reducedMotion)return {x:0,y:0,reason:'reduced-motion'};
 let p,reason;
 if(attending&&valid(interfaceTarget)){p=interfaceTarget;reason='interface';}
 else if(moving&&valid(destination)){p=destination;reason='destination';}
 else if(valid(pointer)){p=pointer;reason='pointer';}
 else {const curiosity=Number.isFinite(hints?.gaze_curiosity)?clamp(hints.gaze_curiosity,0,1):.5;const n=Number.isFinite(seed)?clamp(seed,0,1):0;p={x:Math.sin(n*Math.PI*2)*curiosity*.45,y:0};reason='idle';}
 return {...point(p),reason};
}
return Object.freeze({select});
});
