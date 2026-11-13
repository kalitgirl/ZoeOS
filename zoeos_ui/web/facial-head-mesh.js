/* Experimental 2.5D head projection. Fixed jaw attachment; no torso deformation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeFacialHeadMesh=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const finite=v=>Number.isFinite(v)?v:0;
function project(point,yaw=0,pitch=0){
 const x=finite(point?.x),y=finite(point?.y),z=finite(point?.z);
 yaw=clamp(finite(yaw),-.36,.36);pitch=clamp(finite(pitch),-.18,.18);
 const cx=68,cy=139,dx=x-cx,dy=y-cy;
 const rx=dx*Math.cos(yaw)+z*Math.sin(yaw);
 const rz=-dx*Math.sin(yaw)+z*Math.cos(yaw);
 return {x:cx+rx,y:cy+dy*Math.cos(pitch)-rz*Math.sin(pitch)};
}
function grid(yaw=0,pitch=0){
 const points=[];
 for(let j=0;j<=8;j++)for(let i=0;i<=8;i++){
  const x=i*17,y=j*147/8;
  const depth=18*Math.max(0,1-((x-68)/68)**2)*Math.max(0,1-((y-75)/75)**2);
  points.push({source:{x,y},target:project({x,y,z:depth},yaw,pitch)});
 }
 const triangles=[];
 for(let j=0;j<8;j++)for(let i=0;i<8;i++){const a=j*9+i;triangles.push([a,a+1,a+9],[a+1,a+10,a+9]);}
 return {points,triangles};
}
return Object.freeze({project,grid});
});
