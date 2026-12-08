/* RC154: planar calibrated arm reach and hand-relative object transport.
 * Source-pixel arm geometry; hand-local units use the existing 64 px authoring scale.
 * No arm/body/object obstacle checks, real artwork rendering, or activation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeArmReachReview=api;})(globalThis,function(){
 'use strict';
 const RAD=Math.PI/180,LIMIT=30,SCALE=64,wrap=a=>((a+180)%360+360)%360-180,clamp=x=>Math.max(-1,Math.min(1,x));
 const sub=(a,b)=>a.map((v,i)=>v-b[i]),add=(a,b)=>a.map((v,i)=>v+b[i]),rot=(v,a)=>[v[0]*Math.cos(a)-v[1]*Math.sin(a),v[0]*Math.sin(a)+v[1]*Math.cos(a)];
 const anchors={L:[[265,260],[250,390],[240,500]],R:[[425,260],[457,390],[465,500]]};
 function geometry(side){if(!Object.hasOwn(anchors,side))throw Error('invalid_side');return anchors[side].map(p=>p.slice());}
 function valid(p){return !!p&&['shoulder','elbow','wrist'].every(k=>Number.isFinite(p[k])&&Math.abs(p[k])<=LIMIT);}
 function forward(side,p){
   if(!valid(p))throw Error('invalid_pose');
   const [s,e,w]=geometry(side),elbow=add(s,rot(sub(e,s),p.shoulder*RAD)),wrist=add(elbow,rot(sub(w,e),(p.shoulder+p.elbow)*RAD));
   return {shoulder:s,elbow,wrist,angle:p.shoulder+p.elbow+p.wrist};
 }
 function solve(side,target,seed={shoulder:0,elbow:0,wrist:0}){
   const [s,e,w]=geometry(side);
   if(!valid(seed)||!target||!Array.isArray(target.point)||target.point.length!==2||!target.point.every(Number.isFinite)||!Number.isFinite(target.angle)||Math.abs(target.angle)>90)throw Error('invalid_target');
   const a=sub(e,s),b=sub(w,e),d=sub(target.point,s),A=Math.hypot(...a),B=Math.hypot(...b),r=Math.hypot(...d),c=(r*r-A*A-B*B)/(2*A*B),candidates=[];
   if(c>1+1e-10||c< -1-1e-10)return {accepted:false,reason:'outside_radial_reach',activationAllowed:false};
   const baseA=Math.atan2(a[1],a[0]),baseB=Math.atan2(b[1],b[0]);
   for(const sign of [-1,1]){
     const q=sign*Math.acos(clamp(c)),shoulder=wrap((Math.atan2(d[1],d[0])-Math.atan2(B*Math.sin(q),A+B*Math.cos(q))-baseA)/RAD),elbow=wrap((q-baseB+baseA)/RAD),wrist=target.angle-shoulder-elbow;
     const snap=x=>Math.abs(Math.abs(x)-LIMIT)<1e-7?Math.sign(x)*LIMIT:x;
     const p={shoulder:snap(shoulder),elbow:snap(elbow),wrist:snap(wrist)};
     if(!valid(p))continue;
     const f=forward(side,p),error=Math.hypot(...sub(f.wrist,target.point));
     if(error<=1e-7&&Math.abs(f.angle-target.angle)<=1e-7)candidates.push({pose:p,error,score:Object.keys(p).reduce((s,k)=>s+(p[k]-seed[k])**2,0)});
   }
   candidates.sort((a,b)=>a.score-b.score);
   return candidates.length?{accepted:true,...candidates[0],branches:candidates.length,activationAllowed:false}:{accepted:false,reason:'joint_limits',activationAllowed:false};
 }
 function mix(from,to,t){
   if(!valid(from)||!valid(to)||!Number.isFinite(t)||t<0||t>1)throw Error('invalid_motion');
   return Object.fromEntries(Object.keys(from).filter(k=>['shoulder','elbow','wrist'].includes(k)).map(k=>[k,from[k]+(to[k]-from[k])*t]));
 }
 function frame(side,p){
   const f=forward(side,p),rest=geometry(side)[2];
   return {position:[(f.wrist[0]-rest[0])/SCALE,(f.wrist[1]-rest[1])/SCALE,0],yaw:0,roll:f.angle};
 }
 function move(controller,side,p){
   const state=controller.snapshot();if(state.side!==side)return {accepted:false,reason:'side_mismatch'};
   if(!valid(p))return {accepted:false,reason:'joint_limits'};
   return controller.carry(frame(side,p));
 }
 return Object.freeze({geometry,valid,forward,solve,mix,frame,move,SCALE});
});
