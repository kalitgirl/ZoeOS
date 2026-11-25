/* Read-only audit of the v5.10 draw output. No pose or artwork writes. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeV510KneeAudit=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const point=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
 const sub=(a,b)=>({x:a.x-b.x,y:a.y-b.y});
 const len=p=>Math.hypot(p.x,p.y);
 function sign(h,k,a){
  const u=sub(a,h),v=sub(k,h),scale=len(u)*len(v);
  if(!Number.isFinite(scale)||scale===0)return null;
  const cross=(u.x*v.y-u.y*v.x)/scale;
  return Math.abs(cross)<=1e-6?null:Math.sign(cross);
 }
 function auditFrame(anchors,pose,rendered){
  const out={};
  for(const side of ['L','R']){
   const h=anchors?.['hip'+side],k=anchors?.['knee'+side],a=anchors?.['ankle'+side];
   const r=rendered?.[side],flex=pose?.['k'+side.toLowerCase()];
   if(![h,k,a,r?.hip,r?.knee,r?.ankle].every(point)||!Number.isFinite(flex))return null;
   const thigh=len(sub(k,h)),shin=len(sub(a,k));
   if(thigh===0||shin===0)return null;
   const restBend=Math.atan2(a.y-k.y,a.x-k.x)-Math.atan2(k.y-h.y,k.x-h.x);
   // Positive bridge flexion is the reference convention, not visual certification.
   const expected=Math.abs(flex)>1?-Math.sign(Math.sin(restBend+flex*Math.PI/180)):null;
   const actual=sign(r.hip,r.knee,r.ankle);
   const thighError=Math.abs(len(sub(r.knee,r.hip))-thigh);
   const shinError=Math.abs(len(sub(r.ankle,r.knee))-shin);
   out[side]=Object.freeze({expected,actual,direction:!expected||actual===null?'indeterminate':expected===actual?'match':'reversed',thighError,shinError,lengthsPreserved:thighError<=.5&&shinError<=.5});
  }
  return Object.freeze(out);
 }
 function attach(win,getState){
  if(!win||typeof win.draw!=='function'||typeof getState!=='function'||win.__zoeKneeAuditAttached)return false;
  const original=win.draw;
  win.draw=function(...args){
   const result=original.apply(this,args);
   try{
    const state=getState();
    const metrics=auditFrame(state?.anchors,state?.pose,state?.rendered);
    win.ZoeV510KneeAuditMetrics=Object.freeze({status:metrics?'ok':'unavailable',legs:metrics});
   }catch(_){win.ZoeV510KneeAuditMetrics=Object.freeze({status:'unavailable',legs:null});}
   return result;
  };
  win.__zoeKneeAuditAttached=true;
  return true;
 }
 return Object.freeze({auditFrame,attach});
});
