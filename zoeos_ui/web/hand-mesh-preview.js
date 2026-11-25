/* Isolated hand mesh review utilities. No production rendering changes. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandMeshPreview=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
 const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
 function affine(src,dst){
  if(!Array.isArray(src)||!Array.isArray(dst)||src.length!==3||dst.length!==3||![...src,...dst].every(point))throw Error('Invalid triangle coordinates');
  const [p,q,r]=src,[u,v,w]=dst;
  const x=q[0]-p[0],y=q[1]-p[1],z=r[0]-p[0],t=r[1]-p[1],det=x*t-y*z;
  if(Math.abs(det)<1e-6||Math.abs(cross(...dst))<1e-6)throw Error('Degenerate triangle');
  const a=((v[0]-u[0])*t-(w[0]-u[0])*y)/det;
  const c=((w[0]-u[0])*x-(v[0]-u[0])*z)/det;
  const b=((v[1]-u[1])*t-(w[1]-u[1])*y)/det;
  const d=((w[1]-u[1])*x-(v[1]-u[1])*z)/det;
  return [a,b,c,d,u[0]-a*p[0]-c*p[1],u[1]-b*p[0]-d*p[1]];
 }
 // Pixel-centre coverage in rest space. Counts strictly interior overlap only,
 // so adjacent triangles sharing an edge do not create false overlap warnings.
 function coverage(rig,width,height,rgba){
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>128||height>128||
     !rgba||rgba.length!==width*height*4||rig.triangles.length>2000)throw Error('Preview coverage limits exceeded');
  const hit=new Uint16Array(width*height),interior=new Uint16Array(width*height);
  for(const tri of rig.triangles){
   const [a,b,c]=tri.map(i=>rig.vertices[i].position),sign=Math.sign(cross(a,b,c));
   const minX=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))),maxX=Math.min(width-1,Math.floor(Math.max(a[0],b[0],c[0])));
   const minY=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))),maxY=Math.min(height-1,Math.floor(Math.max(a[1],b[1],c[1])));
   for(let y=minY;y<=maxY;y++)for(let x=minX;x<=maxX;x++){
    const p=[x+.5,y+.5],d=[cross(a,b,p)*sign,cross(b,c,p)*sign,cross(c,a,p)*sign];
    if(d.every(v=>v>=-1e-8)){hit[y*width+x]++;if(d.every(v=>v>1e-8))interior[y*width+x]++;}
   }
  }
  let opaque=0,missing=0,overlap=0;
  for(let i=0;i<hit.length;i++)if(rgba[i*4+3]>0){opaque++;if(!hit[i])missing++;if(interior[i]>1)overlap++;}
  return {opaque,missing,overlap,coveredFraction:opaque?(opaque-missing)/opaque:0};
 }
 function draw(ctx,image,rig,pose){
  if(!pose?.valid||pose.vertices.length!==rig.vertices.length||rig.triangles.length>2000)return false;
  for(const tri of rig.triangles){
   const src=tri.map(i=>rig.vertices[i].position),dst=tri.map(i=>pose.vertices[i]);
   const matrix=affine(src,dst);
   ctx.save();try{
    ctx.beginPath();ctx.moveTo(...dst[0]);ctx.lineTo(...dst[1]);ctx.lineTo(...dst[2]);ctx.closePath();ctx.clip();
    ctx.transform(...matrix);ctx.drawImage(image,0,0);
   }finally{ctx.restore();}
  }
  return true;
 }
 return Object.freeze({affine,coverage,draw});
});
