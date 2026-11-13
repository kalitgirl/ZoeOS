/* Experimental texture mapping for the head mesh; no production renderer changes. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeFacialMeshRenderer=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
function affine(s,t){
 const [p,q,r]=s,[u,v,w]=t;
 const dx=q.x-p.x,dy=q.y-p.y,ex=r.x-p.x,ey=r.y-p.y,d=dx*ey-dy*ex;
 if(!Number.isFinite(d)||Math.abs(d)<1e-8)return null;
 const a=((v.x-u.x)*ey-(w.x-u.x)*dy)/d,c=((w.x-u.x)*dx-(v.x-u.x)*ex)/d;
 const b=((v.y-u.y)*ey-(w.y-u.y)*dy)/d,e=((w.y-u.y)*dx-(v.y-u.y)*ex)/d;
 const result=[a,b,c,e,u.x-a*p.x-c*p.y,u.y-b*p.x-e*p.y];
 return result.every(Number.isFinite)?result:null;
}
function draw(ctx,image,mesh){
 if(!ctx||!image||!mesh)return 0;
 let count=0;
 for(const indices of mesh.triangles){
  const vertices=indices.map(i=>mesh.points[i]),s=vertices.map(p=>p.source),t=vertices.map(p=>p.target),m=affine(s,t);
  if(!m)continue;
  ctx.save();ctx.beginPath();ctx.moveTo(t[0].x,t[0].y);ctx.lineTo(t[1].x,t[1].y);ctx.lineTo(t[2].x,t[2].y);ctx.closePath();ctx.clip();ctx.transform(...m);ctx.drawImage(image,0,0,136,147);ctx.restore();count++;
 }
 return count;
}
return Object.freeze({affine,draw});
});
