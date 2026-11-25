/* Contextual gait policy for native room routes, in normalised room units. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeRouteGaitPolicy=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const MODES=new Set(['walk','tiptoe','run','skip']);
 function normalize(value){
  if(!value||typeof value!=='object'||Array.isArray(value))return null;
  const {urgency=0,playful=false,quiet=false,certifiedModes=['walk']}=value;
  if(!Number.isFinite(urgency)||urgency<0||urgency>1||typeof playful!=='boolean'||typeof quiet!=='boolean'||!Array.isArray(certifiedModes)||certifiedModes.length>4||!certifiedModes.every(m=>MODES.has(m)))return null;
  return Object.freeze({urgency,playful,quiet,certifiedModes:Object.freeze([...new Set(certifiedModes)])});
 }
 function select(path,context){
  const c=normalize(context);
  if(!c||!Array.isArray(path)||path.length<2||!path.every(p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.depth)))return null;
  const distance=path.slice(1).reduce((sum,p,i)=>sum+Math.hypot(p.x-path[i].x,p.depth-path[i].depth),0);
  const direct=path.length===2;
  let order;
  if(c.quiet||distance<=.12)order=['tiptoe','walk'];
  else if(direct&&c.urgency>=.8&&distance>=.56)order=['run','walk','tiptoe'];
  else if(direct&&c.playful&&distance>=.30)order=['skip','walk','tiptoe'];
  else order=['walk','tiptoe'];
  return order.find(m=>c.certifiedModes.includes(m))||null;
 }
 // Layout changes invalidate animated-footprint certification. Grounded walk
 // may be retained only when it was part of the original approved set.
 function afterLayout(context){
  const c=normalize(context);
  if(!c)return null;
  return normalize({...c,certifiedModes:c.certifiedModes.filter(m=>m==='walk'||m==='tiptoe')});
 }
 return Object.freeze({normalize,select,afterLayout});
});
