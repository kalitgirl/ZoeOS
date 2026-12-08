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
 // RC136: contact-plane proxy using the original heel/toe/sole offsets.
 // Smooth pulses begin/end at zero so the two support sides can exchange.
 function validRollover(r){return !!r&&Number.isFinite(r.phase)&&r.phase>=0&&r.phase<2*Math.PI&&Number.isFinite(r.gain)&&r.gain>=0&&r.gain<=1;}
 function rotatePoint(x,y,a){return {x:x*Math.cos(a)-y*Math.sin(a),y:x*Math.sin(a)+y*Math.cos(a)};}
 function solveRollover(p,fk,r,offsets){
   const base=solve(p,fk);if(!base||!validRollover(r))return null;
   const {heel,toe,sole}=offsets??{};
   if(![heel,toe,sole].every(Number.isFinite)||heel>=0||toe<=0||sole<0||heel< -65||toe>65||sole>65)return null;
   const s=(r.phase%Math.PI)/Math.PI,pulse=x=>x<=0||x>=1?0:Math.sin(Math.PI*x)**2;
   const rad=Math.PI/180,stance=r.gain*(-6*pulse(s/.28)+8*pulse((s-.72)/.28))*rad;
   const swing=-8*r.gain*Math.sin(Math.PI*s)**2*rad;
   const side=base.side,other=side==='L'?'R':'L';
   const pointX=stance<0?heel:toe,tip=rotatePoint(pointX,sole,stance);
   const root={side,x:base.x+pointX-tip.x,y:base.y+sole-tip.y,angles:{[side]:stance,[other]:swing}};
   if(Math.abs(root.x)>40||Math.abs(root.y)>15)return null;
   return root;
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>12000||/<\/script/i.test(source))throw Error('invalid_contact_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc134_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc134_anchor '+a);body=body.replace(a,b);}
   one('let currentWalkFootState=null;','let currentWalkFootState=null,reviewGround=null;');
   one('const appliedShift=(walkInitial&&walkSmoothedRoot)?walkSmoothedRoot:appliedRootOffset();','const appliedShift=reviewGround??((walkInitial&&walkSmoothedRoot)?walkSmoothedRoot:appliedRootOffset());');
   one('const footAngle=(side,legAngle)=>{','const footAngle=(side,legAngle)=>{\n   if(reviewGround?.angles)return reviewGround.angles[side];\n   if(reviewGround&&reviewGround.side===side)return 0;');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];','    reviewGround=null;\n    if(msg.groundContact===true){const gc=globalThis.ZoeReviewGroundContact;reviewGround=gc.solve(msg.pose,footForwardKinematics);if(gc.validRollover(msg.rollover)){reviewGround=gc.solveRollover(msg.pose,footForwardKinematics,msg.rollover,{heel:Number(document.getElementById("heelOffset").value),toe:Number(document.getElementById("toeOffset").value),sole:Number(document.getElementById("soleOffset").value)})??reviewGround;}}\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   // Pure FK is sufficient for this root-only correction. Avoid an unnecessary
   // IK branch solve and its extra rotation of the independently posed feet.
   one("if(!document.getElementById('fullLegIKEnabled')?.checked){piece(10","if(reviewGround?.angles||!document.getElementById('fullLegIKEnabled')?.checked){piece(10");
   one("const ikEnabled=Boolean(document.getElementById('fullLegIKEnabled')?.checked);","const ikEnabled=!reviewGround?.angles&&Boolean(document.getElementById('fullLegIKEnabled')?.checked);");
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({solve,validRollover,solveRollover,rotatePoint,attach});
});
