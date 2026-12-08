'use strict';
// Authoring-only lower-face mesh for the canonical 136x147 head crop.
// Never activates or replaces the existing rig.
(function(root,factory){
 const api=factory();
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else root.ZoeJawDraft=api;
})(typeof window!=='undefined'?window:globalThis,function(){
 const X=Object.freeze([0,44,48,52,56,60,64,68,72,76,80,84,88,92,136]);
 const Y=Object.freeze([0,114,120,124,126,128,130,132,134,136,139,147]);
 const origin=Object.freeze({x:282,y:72}),pivot=Object.freeze({x:350,y:214});
 const ease=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
 const area=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 const valid=(x,min,max)=>Number.isFinite(x)&&x>=min&&x<=max;
 function prepareJawDraft(pose){
  if(!pose||!valid(pose.jaw,0,1)||!valid(pose.tilt,-7,7)||!valid(pose.yaw,-8,8)||!valid(pose.pitch,-6,6))throw TypeError('invalid_jaw_draft_pose');
  const rad=Math.PI/180,r=pose.tilt*rad,yaw=pose.yaw*rad,pitch=pose.pitch*rad;
  const cr=Math.cos(r),sr=Math.sin(r),cy=Math.cos(yaw),cp=Math.cos(pitch),sh=.25*Math.sin(yaw);
  const [a,b,c,d]=[cr*cy,sr*cy,cr*sh-sr*cp,sr*sh+cr*cp];
  const project=(x,y)=>{const dx=x+origin.x-pivot.x,dy=y+origin.y-pivot.y;return {x:pivot.x+a*dx+c*dy,y:pivot.y+b*dx+d*dy};};
  const vertices=[],triangles=[];
  let maxDisplacement=0,minAreaRatio=Infinity,maxEdgeStrain=0,pinned=0;
  for(const y of Y)for(const x of X){
   // Lip seam and lower attachment strip stay fixed. Lateral movement
   // is inherited exclusively from the shared head transform.
   const wx=ease((x-44)/16)*ease((92-x)/16),wy=y<=130?ease((y-124)/6):ease((139-y)/9);
   const weight=wx*wy,dy=1.6*pose.jaw*weight,point=project(x,y+dy);
   if(weight===0)pinned++;
   maxDisplacement=Math.max(maxDisplacement,dy);
   vertices.push({restX:x,restY:y,localX:x,localY:y+dy,u:x/136,v:y/147,pinned:weight===0,...point});
  }
  for(let j=0;j<Y.length-1;j++)for(let i=0;i<X.length-1;i++){
   const k=j*X.length+i,n=k+X.length;triangles.push([k,k+1,n+1],[k,n+1,n]);
  }
  for(const tri of triangles){
   const q=tri.map(i=>vertices[i]),rest=q.map(v=>({x:v.restX,y:v.restY})),local=q.map(v=>({x:v.localX,y:v.localY}));
   const ratio=area(...local)/area(...rest);minAreaRatio=Math.min(minAreaRatio,ratio);
   for(let i=0;i<3;i++){
    const j=(i+1)%3,len=(v,w)=>Math.hypot(v.x-w.x,v.y-w.y);
    maxEdgeStrain=Math.max(maxEdgeStrain,Math.abs(len(local[i],local[j])/len(rest[i],rest[j])-1));
   }
  }
  if(minAreaRatio<.6||maxEdgeStrain>.4||a*d-b*c<=0)throw Error('jaw_draft_geometry_limit');
  return {schema:'zoe-jaw-draft-v1',status:'authoring-only',productionReady:false,space:'rig-canvas-before-scene-composite',texture:{width:136,height:147,origin:{...origin}},vertices,triangles,metrics:{maxDisplacement,minAreaRatio,maxEdgeStrain,pinned}};
 }
 return Object.freeze({prepareJawDraft});
});
