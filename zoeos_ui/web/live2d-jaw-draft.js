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

 // Reference raster in head-local coordinates. The host applies its shared
 // head transform afterwards; projected world vertices are not used twice.
 // A fresh original is supplied for every frame. Existing mouth rendering
 // runs exactly once before this bounded secondary lower-face warp.
 function renderJawDraft(pose,original,articulate,options={}){
  const silhouette=options.silhouette===true;
  const mesh=prepareJawDraft(pose),w=mesh.texture.width,h=mesh.texture.height;
  if(!(original instanceof Uint8Array||original instanceof Uint8ClampedArray)||original.length!==w*h*4||
    (articulate!==undefined&&typeof articulate!=='function'))throw TypeError('invalid_jaw_draft_texture');
  const src=new Uint8ClampedArray(original),base=src.slice();
  if(articulate)articulate(src,base,w,h);
  if(src.some((v,i)=>v!==original[i]))throw Error('jaw_draft_source_mutated');
  const dst=base.slice(),seen=new Uint8Array(w*h),mappedX=new Float64Array(w*h),mappedY=new Float64Array(w*h);
  const sample=(x,y,o)=>{
   x=Math.max(0,Math.min(w-1,x-.5));y=Math.max(0,Math.min(h-1,y-.5));
   const ix=Math.floor(x),iy=Math.floor(y),fx=x-ix,fy=y-iy,jx=Math.min(w-1,ix+1),jy=Math.min(h-1,iy+1);
   const ids=[(iy*w+ix)*4,(iy*w+jx)*4,(jy*w+ix)*4,(jy*w+jx)*4],weights=[(1-fx)*(1-fy),fx*(1-fy),(1-fx)*fy,fx*fy];
   let alpha=0;const rgb=[0,0,0];
   for(let k=0;k<4;k++){const a=base[ids[k]+3]*weights[k];alpha+=a;for(let c=0;c<3;c++)rgb[c]+=base[ids[k]+c]*a;}
   // Preserve the articulated input alpha mask exactly. This is an
   // interior texture experiment, not a moving chin silhouette.
   if(alpha>1e-8)for(let c=0;c<3;c++)dst[o+c]=rgb[c]/alpha;
   if(silhouette){dst[o+3]=alpha;if(dst[o+3]===0)dst.fill(0,o,o+3);}
  };
  let shared=0,covered=0,changed=0,alphaChanged=0;
  for(const tri of mesh.triangles){
   const v=tri.map(i=>mesh.vertices[i]),q=v.map(p=>({x:p.localX,y:p.localY}));
   // Raster only the interior rectangular deformation domain.
   if(v.some(p=>p.restX<44||p.restX>92||p.restY<124||p.restY>139))continue;
   const d=area(...q);
   for(let y=Math.max(124,Math.floor(Math.min(...q.map(p=>p.y))));y<Math.min(139,Math.ceil(Math.max(...q.map(p=>p.y))));y++)
    for(let x=Math.max(44,Math.floor(Math.min(...q.map(p=>p.x))));x<Math.min(92,Math.ceil(Math.max(...q.map(p=>p.x))));x++){
     const p={x:x+.5,y:y+.5},b=area(q[0],p,q[2])/d,c=area(q[0],q[1],p)/d,a=1-b-c;
     if(Math.min(a,b,c)<-1e-9)continue;
     const u=a*v[0].restX+b*v[1].restX+c*v[2].restX,z=a*v[0].restY+b*v[1].restY+c*v[2].restY,i=y*w+x;
     if(seen[i]){if(Math.hypot(mappedX[i]-u,mappedY[i]-z)>1e-7)throw Error('jaw_draft_raster_seam');shared++;continue;}
     seen[i]=1;mappedX[i]=u;mappedY[i]=z;covered++;
     if(Math.hypot(u-p.x,z-p.y)>1e-8)sample(u,z,i*4);
    }
  }
  if(covered!==48*15)throw Error('jaw_draft_raster_gap');
  for(let i=0;i<dst.length;i+=4){if(dst[i]!==base[i]||dst[i+1]!==base[i+1]||dst[i+2]!==base[i+2])changed++;if(dst[i+3]!==base[i+3])alphaChanged++;}
  return {schema:'zoe-jaw-texture-draft-v1',status:'authoring-only',productionReady:false,pixels:dst,metrics:{covered,shared,changed,alphaChanged,silhouette,warpPasses:1,articulationPasses:articulate?1:0}};
 }
 return Object.freeze({prepareJawDraft,renderJawDraft});
});
