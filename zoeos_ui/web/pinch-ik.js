/* Coordinated planar pinch targeting; no claim of physical grasp. */
(function(root,factory){
 const api=factory(typeof module==='object'&&module.exports?require('./finger-ik'):root.ZoeFingerIK);
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoePinchIK=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(I){
 'use strict';
 const RAD=Math.PI/180,LO=[-30,0,0],HI=[30,55,80];
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=10000);
 const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const valid=a=>Array.isArray(a)&&a.length===3&&a.every((v,i)=>Number.isFinite(v)&&v>=LO[i]&&v<=HI[i]);
 function geometry(rig){
  const bones=['CMC','MCP','IP'].map(k=>rig?.bones?.find(b=>b.id==='thumb.'+k));
  if(!bones.every(b=>b&&point(b.pivot)&&(b.sign===1||b.sign===-1))||!point(rig?.restTips?.thumb))throw Error('Missing thumb calibration');
  const rest=[...bones.map(b=>b.pivot),rig.restTips.thumb].map(p=>[...p]);
  if(rest.slice(1).some((p,i)=>dist(p,rest[i])<.5))throw Error('Degenerate thumb');
  return {rest,signs:[1,bones[1].sign,bones[2].sign]};
 }
 function forward(g,a){
  if(!valid(a))throw Error('Invalid thumb angles');
  const chain=[[...g.rest[0]]];let angle=0;
  for(let i=0;i<3;i++){
   angle+=a[i]*g.signs[i]*RAD;
   const dx=g.rest[i+1][0]-g.rest[i][0],dy=g.rest[i+1][1]-g.rest[i][1],p=chain[i];
   chain.push([p[0]+dx*Math.cos(angle)-dy*Math.sin(angle),p[1]+dx*Math.sin(angle)+dy*Math.cos(angle)]);
  }
  return chain;
 }
 function thumb(rig,target,{initial=[0,0,0],tolerance=.5}={}){
  if(!point(target)||!valid(initial)||!Number.isFinite(tolerance)||tolerance<=0||tolerance>5)throw Error('Invalid thumb target');
  const g=geometry(rig),reach=g.rest.slice(1).reduce((sum,p,i)=>sum+dist(p,g.rest[i]),0);
  let best=null,evaluations=0;
  function evaluate(a){
   const chain=forward(g,a),error=dist(chain[3],target);evaluations++;
   if(!best||error<best.error-1e-10)best={angles:[...a],chain,error};
   return {chain,error};
  }
  for(const seed of [initial,[0,0,0],[-30,27,40],[30,27,40],[-30,55,80],[30,55,80]]){
   let a=[...seed],state=evaluate(a);
   for(let sweep=0;sweep<24;sweep++){
    const before=state.error;
    for(let i=2;i>=0;i--){
     const p=state.chain[i],t=state.chain[3],x=t[0]-p[0],y=t[1]-p[1],u=target[0]-p[0],v=target[1]-p[1];
     const delta=Math.atan2(x*v-y*u,x*u+y*v)/RAD*g.signs[i];
     const trial=[...a];trial[i]=Math.max(LO[i],Math.min(HI[i],a[i]+delta));
     const next=evaluate(trial);
     if(next.error<state.error-1e-10){a=trial;state=next;}
    }
    if(before-state.error<1e-7)break;
   }
  }
  for(const step of [5,2,1,.25,.05])for(let sweep=0;sweep<8;sweep++){
   const before=best.error;
   for(let i=0;i<3;i++)for(const sign of [-1,1]){
    const a=[...best.angles];a[i]=Math.max(LO[i],Math.min(HI[i],a[i]+step*sign));evaluate(a);
   }
   if(before-best.error<1e-9)break;
  }
  return {...best,evaluations,status:best.error<=tolerance?'within_tolerance':dist(target,g.rest[0])>reach+1e-8?'outside_length_bound':'not_converged'};
 }
 function solve(rig,target,{indexInitial=[0,0,0],thumbInitial=[0,0,0],tolerance=.5}={}){
  const index=I.solve(rig,'index',target,{initial:indexInitial,tolerance});
  const t=thumb(rig,target,{initial:thumbInitial,tolerance});
  const separation=dist(index.chain[3],t.chain[3]);
  const reached=index.status==='within_tolerance'&&t.status==='within_tolerance'&&separation<=tolerance;
  return {index,thumb:t,thumbSweep:t.angles[0],thumbFlex:t.angles.slice(1),separation,
   status:reached?'within_tolerance':index.status==='outside_length_bound'||t.status==='outside_length_bound'?'outside_length_bound':'not_converged',
   physicalContactVerified:false,renderReady:false};
 }
 return Object.freeze({geometry,forward,thumb,solve});
});
