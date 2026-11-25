/* Full-body static pose validator. Rectangles are calibrated body exclusion zones. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeBodyCollision=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const finite=Number.isFinite;
  const validPoint=p=>p&&finite(p.x)&&finite(p.y);
  function rect(r){
    if(!r||![r.left,r.top,r.width,r.height].every(finite)||r.width<=0||r.height<=0)throw new Error('invalid_body_region');
    return {left:r.left,top:r.top,right:r.left+r.width,bottom:r.top+r.height};
  }
  function segmentRect(a,b,r,padding=0){
    const x0=r.left-padding,x1=r.right+padding,y0=r.top-padding,y1=r.bottom+padding;
    let lo=0,hi=1;
    for(const [k,min,max] of [['x',x0,x1],['y',y0,y1]]){
      const d=b[k]-a[k];
      if(d===0){if(a[k]<min||a[k]>max)return false;continue;}
      const t0=(min-a[k])/d,t1=(max-a[k])/d;
      lo=Math.max(lo,Math.min(t0,t1));hi=Math.min(hi,Math.max(t0,t1));
      if(lo>hi)return false;
    }
    return true;
  }
  function distance(a,b,c,d){
    const ux=b.x-a.x,uy=b.y-a.y,vx=d.x-c.x,vy=d.y-c.y,wx=a.x-c.x,wy=a.y-c.y;
    const A=ux*ux+uy*uy,B=ux*vx+uy*vy,C=vx*vx+vy*vy,D=ux*wx+uy*wy,E=vx*wx+vy*wy,den=A*C-B*B;
    let s=den?Math.max(0,Math.min(1,(B*E-C*D)/den)):0;
    let t=C?Math.max(0,Math.min(1,(A*E-B*D)/den)):0;
    s=A?Math.max(0,Math.min(1,(B*t-D)/A)):0;
    t=C?Math.max(0,Math.min(1,(B*s+E)/C)):0;
    return Math.hypot(wx+s*ux-t*vx,wy+s*uy-t*vy);
  }
  function validate({head,torso,arms,externalObstacles=[],padding=0,armClearance=0}={}){
    if(!Array.isArray(arms)||arms.length!==2||!Array.isArray(externalObstacles)||externalObstacles.length>32||!finite(padding)||padding<0||padding>256||!finite(armClearance)||armClearance<0||armClearance>256)throw new Error('invalid_body_pose');
    const regions=[{name:'head',box:rect(head)},{name:'torso',box:rect(torso)}];
    const external=externalObstacles.map(rect);
    const limbs=arms.map((arm,i)=>{
      if(!arm||!validPoint(arm.shoulder)||!validPoint(arm.elbow)||!validPoint(arm.wrist))throw new Error('invalid_arm_geometry');
      return {name:i===0?'left_arm':'right_arm',segments:[[arm.shoulder,arm.elbow],[arm.elbow,arm.wrist]]};
    });
    const collisions=[];
    for(const limb of limbs)for(const [segmentIndex,[a,b]] of limb.segments.entries()){
      for(const region of regions)if(segmentRect(a,b,region.box,padding))collisions.push({limb:limb.name,segment:segmentIndex,region:region.name});
      for(let i=0;i<external.length;i++)if(segmentRect(a,b,external[i],padding))collisions.push({limb:limb.name,segment:segmentIndex,region:'external_'+i});
    }
    for(const [i,a] of limbs[0].segments.entries())for(const [j,b] of limbs[1].segments.entries())if(distance(a[0],a[1],b[0],b[1])<armClearance)collisions.push({limb:'both_arms',segments:[i,j],region:'self_collision'});
    return {status:collisions.length?'blocked':'clear',collisions,scope:'static_head_torso_two_arms',rendererVerified:false,executionAuthorized:false};
  }
  return Object.freeze({validate});
});
