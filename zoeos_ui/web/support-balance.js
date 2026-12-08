/* Ground-plane support estimate; not a physical centre-of-mass simulation. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeSupportBalance=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
  const point=p=>p&&[p.x,p.depth].every(v=>Number.isFinite(v)&&Math.abs(v)<=10);
  function estimate({position,left,right,radius=.015,maxShift=.025}={}){
    if(!point(position)||![left,right].every(f=>f&&typeof f.contact==='boolean'&&point(f.world))||![radius,maxShift].every(v=>Number.isFinite(v)&&v>=0&&v<=.1))throw new Error('invalid_support_geometry');
    if(!left.contact&&!right.contact)return {support:'airborne',weights:null,insideSupport:null,correction:{x:0,depth:0},advisoryOnly:true};
    let t=left.contact?0:1;
    const a=left.world,b=right.world,dx=b.x-a.x,dz=b.depth-a.depth,len2=dx*dx+dz*dz;
    if(left.contact&&right.contact)t=len2>1e-12?clamp(((position.x-a.x)*dx+(position.depth-a.depth)*dz)/len2,0,1):.5;
    const centre={x:a.x+dx*t,depth:a.depth+dz*t};
    const ex=centre.x-position.x,ez=centre.depth-position.depth,d=Math.hypot(ex,ez);
    const shift=Math.min(maxShift,Math.max(0,d-radius));
    const factor=d>0?shift/d:0;
    return {support:left.contact&&right.contact?'double':left.contact?'left':'right',weights:{left:1-t,right:t},insideSupport:d<=radius+1e-12,distance:d,correction:{x:ex*factor,depth:ez*factor},advisoryOnly:true};
  }
  return Object.freeze({estimate});
});
