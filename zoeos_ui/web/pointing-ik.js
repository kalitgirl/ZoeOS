/* Planar wrist targeting for the canonical v5.10 rest anchors, not finger IK. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoePointingIK=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const REST=Object.freeze({left:Object.freeze([[265,260],[250,390],[240,500]].map(Object.freeze)),right:Object.freeze([[425,260],[457,390],[465,500]].map(Object.freeze))});
 const rad=Math.PI/180, wrap=a=>Math.atan2(Math.sin(a),Math.cos(a));
 const valid=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
 function solve(side,target,limit=65){
  if(!Object.hasOwn(REST,side)||!valid(target)||!Number.isFinite(limit)||limit<=0||limit>65)return null;
  const [h,k,w]=REST[side],u=[k[0]-h[0],k[1]-h[1]],v=[w[0]-k[0],w[1]-k[1]];
  const a=Math.hypot(...u),b=Math.hypot(...v),dx=target.x-h[0],dy=target.y-h[1],d=Math.hypot(dx,dy);
  if(d<Math.abs(a-b)+1e-6||d>a+b||d<1e-6)return null;
  const restUpper=Math.atan2(u[1],u[0]),restLower=Math.atan2(v[1],v[0]);
  const bend=Math.acos(Math.max(-1,Math.min(1,(d*d-a*a-b*b)/(2*a*b))));
  const candidates=[];
  for(const sign of [-1,1]){
   const relative=sign*bend;
   const upper=Math.atan2(dy,dx)-Math.atan2(b*Math.sin(relative),a+b*Math.cos(relative));
   const shoulder=wrap(upper-restUpper)/rad,elbow=wrap(upper+relative-restLower-shoulder*rad)/rad;
   if(Math.abs(shoulder)>limit||Math.abs(elbow)>limit)continue;
   // Preserve the existing outward pointing convention on each screen side.
   if(side==='left'&&shoulder<0||side==='right'&&shoulder>0)continue;
   candidates.push({shoulder,elbow});
  }
  return candidates.sort((a,b)=>Math.abs(a.elbow)-Math.abs(b.elbow))[0]||null;
 }
 function targetFromScreen(box,frame,side){
  if(!box||!frame||!Object.hasOwn(REST,side)||![box.left,box.top,box.width,box.height,frame.left,frame.top,frame.scale].every(Number.isFinite)||box.width<=0||box.height<=0||frame.scale<=0)return null;
  const x=side==='right'?box.left:box.left+box.width;
  return {x:(x-frame.left)/frame.scale,y:(box.top+box.height/2-frame.top)/frame.scale};
 }
 function apply(pose,side,target){
  const solved=solve(side,target);
  if(!solved)return null;
  const suffix=side==='left'?'l':'r';
  return {...pose,['s'+suffix]:Math.round(solved.shoulder*100)/100,['e'+suffix]:Math.round(solved.elbow*100)/100};
 }
 return Object.freeze({REST,solve,targetFromScreen,apply});
});
