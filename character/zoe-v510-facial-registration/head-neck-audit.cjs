/* RC117: offline head/neck attachment audit. Not a live renderer.
 * The affine candidate follows PR428 applyAttentionHeadTransform.
 * It is an approximation, not perspective reconstruction. */
'use strict';
function matrix(roll,yaw,pitch,pivotY=214){
  if(![roll,yaw,pitch,pivotY].every(Number.isFinite)||Math.abs(roll)>2||Math.abs(yaw)>12||Math.abs(pitch)>8||![214,230].includes(pivotY))throw Error('invalid_head_candidate');
  const r=roll*Math.PI/180,y=yaw*Math.PI/180,p=pitch*Math.PI/180;
  const c=Math.cos(r),s=Math.sin(r),a=c*Math.cos(y),b=s*Math.cos(y),
    u=c*Math.sin(y)*.25-s*Math.cos(p),d=s*Math.sin(y)*.25+c*Math.cos(p);
  return [a,b,u,d,350-a*350-u*pivotY,pivotY-b*350-d*pivotY];
}
function alpha(image,layer,x,y){
  x=Math.round(x-layer.x);y=Math.round(y-layer.y);
  return x>=0&&x<image.w&&y>=0&&y<image.h?image.pixels[(y*image.w+x)*4+3]:0;
}
function measure(head,torso,lhead,ltorso,m){
  const [a,b,c,d,e,f]=m,det=a*d-b*c;
  if(!Number.isFinite(det)||det<=0)throw Error('invalid_head_matrix');
  let overlap=0,rows=0,first=null,last=null;
  for(let y=195;y<=240;y++){
    let count=0;
    for(let x=280;x<=420;x++){
      if(alpha(torso,ltorso,x,y)<128)continue;
      const u=x-e,v=y-f;
      if(alpha(head,lhead,(d*u-c*v)/det,(-b*u+a*v)/det)>=128)count++;
    }
    if(count){rows++;first??=y;last=y;overlap+=count;}
  }
  return {overlap,rows,first,last,det};
}
function audit(head,torso,lhead,ltorso){
  const baseline=measure(head,torso,lhead,ltorso,matrix(0,0,0));
  if(!baseline.overlap)throw Error('missing_source_attachment');
  const pivots=[214,230].map(pivotY=>{
    const samples=[];
    for(const roll of [-2,-1,0,1,2])for(const yaw of [-12,-6,0,6,12])for(const pitch of [-8,-4,0,4,8]){
      const m=matrix(roll,yaw,pitch,pivotY),v=measure(head,torso,lhead,ltorso,m);
      samples.push({roll,yaw,pitch,...v,retention:v.overlap/baseline.overlap});
    }
    return {pivotY,count:samples.length,minimumRows:Math.min(...samples.map(s=>s.rows)),
      worst:samples.reduce((a,b)=>a.retention<=b.retention?a:b),samples};
  });
  return {baseline,pivots,productionReady:false};
}
module.exports={matrix,measure,audit};
