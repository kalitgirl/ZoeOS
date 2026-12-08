/* RC134: review-only calibrated ankle anchoring. Not sole contact,
 * physical balance, or world-space locomotion. No extra animation loop. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeReviewGroundContact=api;})(globalThis,function(){
 'use strict';
 const keys=['sl','el','sr','er','hl','kl','hr','kr'];
 function validPose(p){return !!p&&keys.every(k=>Number.isFinite(p[k])&&Math.abs(p[k])<=65);}
 function support(p){return p.hl>p.hr?'R':'L';}
 function solve(p,fk){
   if(!validPose(p)||typeof fk!=='function')throw Error('invalid_contact_pose');
   const side=support(p),zero=Object.fromEntries(keys.map(k=>[k,0])),rest=fk(side,zero),point=fk(side,p);
   const x=rest.x-point.x,y=rest.y-point.y;
   if(!Number.isFinite(x)||!Number.isFinite(y)||Math.abs(x)>130||Math.abs(y)>25)return null;
   return {side,x,y};
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>12000||/<\/script/i.test(source))throw Error('invalid_contact_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc134_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc134_anchor '+a);body=body.replace(a,b);}
   one('let currentWalkFootState=null;','let currentWalkFootState=null,reviewGround=null;');
   one('const appliedShift=(walkInitial&&walkSmoothedRoot)?walkSmoothedRoot:appliedRootOffset();','const appliedShift=reviewGround??((walkInitial&&walkSmoothedRoot)?walkSmoothedRoot:appliedRootOffset());');
   one('const footAngle=(side,legAngle)=>{','const footAngle=(side,legAngle)=>{\n   if(reviewGround&&reviewGround.side===side)return 0;');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];','    reviewGround=null;\n    if(msg.groundContact===true)reviewGround=globalThis.ZoeReviewGroundContact.solve(msg.pose,footForwardKinematics);\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({solve,attach});
});
