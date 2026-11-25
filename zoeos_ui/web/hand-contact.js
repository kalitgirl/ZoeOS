/* Planar hand contact diagnostics; no physical collision or grasp certification. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandContact=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const DIGITS=['thumb','index','middle','ring','little'];
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<10000);
 const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
 function pointSegment(p,a,b){
  const x=b[0]-a[0],y=b[1]-a[1],l=x*x+y*y;
  const t=l?Math.max(0,Math.min(1,((p[0]-a[0])*x+(p[1]-a[1])*y)/l)):0;
  return distance(p,[a[0]+t*x,a[1]+t*y]);
 }
 function segmentDistance(a,b,c,d){
  const x=cross(a,b,c),y=cross(a,b,d),u=cross(c,d,a),v=cross(c,d,b);
  if(x*y<0&&u*v<0)return 0;
  return Math.min(pointSegment(a,c,d),pointSegment(b,c,d),pointSegment(c,a,b),pointSegment(d,a,b));
 }
 function audit(chains,{tipTolerance=2,clearance=1,target=null}={}){
  if(!chains||!DIGITS.every(k=>Array.isArray(chains[k])&&chains[k].length===4&&chains[k].every(point)))throw Error('Missing calibrated chains');
  if(![tipTolerance,clearance].every(v=>Number.isFinite(v)&&v>=0&&v<=10)||(target!==null&&!point(target)))throw Error('Invalid contact diagnostic');
  const tips=Object.fromEntries(DIGITS.map(k=>[k,[...chains[k][3]]]));
  const pinchDistance=distance(tips.thumb,tips.index),nearPairs=[];
  for(let i=0;i<DIGITS.length;i++)for(let j=i+1;j<DIGITS.length;j++){
   const a=DIGITS[i],b=DIGITS[j];let min=Infinity;
   // Compare distal two segments; proximal attachments are intentionally close.
   for(let x=1;x<3;x++)for(let y=1;y<3;y++)min=Math.min(min,segmentDistance(chains[a][x],chains[a][x+1],chains[b][y],chains[b][y+1]));
   if(min<=clearance)nearPairs.push({digits:[a,b],distance:min});
  }
  const targetDistance=target===null?null:distance(tips.index,target);
  return {tips,pinchDistance,pinchNear:pinchDistance<=tipTolerance,targetDistance,targetNear:targetDistance!==null&&targetDistance<=tipTolerance,nearPairs,physicalContactVerified:false};
 }
 return Object.freeze({audit,segmentDistance});
});
