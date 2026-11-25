/* Review-only six-joint planar arm-to-fingertip IK in canonical canvas coordinates. */
(function(root,factory){
 const node=typeof module==='object'&&module.exports;
 const api=factory(node?require('./pointing-ik'):root.ZoePointingIK,node?require('./finger-ik'):root.ZoeFingerIK,node?require('./hand-calibration'):root.ZoeHandCalibration);
 if(node)module.exports=api;else root.ZoeArmFingerIK=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(P,I,C){
 'use strict';
 const RAD=Math.PI/180;
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=10000);
 const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 function geometry(rig,digit='index'){
  const side=rig?.side;
  if(!Object.hasOwn(P.REST,side))throw Error('Unknown arm side');
  const sprite=C.SPRITES[side],finger=I.geometry(rig,digit),arm=P.REST[side];
  const root=rig.bones.find(b=>b.id==='palm');
  if(!root||!point(root.pivot)||root.pivot.some((v,i)=>v!==sprite.wrist[i])||
     sprite.x+root.pivot[0]!==arm[2][0]||sprite.y+root.pivot[1]!==arm[2][1])throw Error('Wrist coordinate mismatch');
  const rest=[...arm.map(p=>[...p]),...finger.rest.map(p=>[p[0]+sprite.x,p[1]+sprite.y])];
  if(rest.slice(1).some((p,i)=>dist(p,rest[i])<.5))throw Error('Degenerate arm chain');
  return {side,digit,rest,signs:[1,1,1,...finger.signs],lo:[side==='left'?0:-65,-65,-20,0,0,0],hi:[side==='left'?65:0,65,20,90,110,90]};
 }
 function valid(g,a){return Array.isArray(a)&&a.length===6&&a.every((v,i)=>Number.isFinite(v)&&v>=g.lo[i]&&v<=g.hi[i]);}
 function forward(g,a){
  if(!valid(g,a))throw Error('Invalid arm angles');
  const chain=[[...g.rest[0]]];let angle=0;
  for(let i=0;i<6;i++){
   angle+=a[i]*g.signs[i]*RAD;
   const dx=g.rest[i+1][0]-g.rest[i][0],dy=g.rest[i+1][1]-g.rest[i][1],p=chain[i];
   chain.push([p[0]+dx*Math.cos(angle)-dy*Math.sin(angle),p[1]+dx*Math.sin(angle)+dy*Math.cos(angle)]);
  }
  return chain;
 }
 function solve(rig,target,{digit='index',initial=[0,0,0,0,0,0],tolerance=.5}={}){
  const g=geometry(rig,digit);
  if(!point(target)||!valid(g,initial)||!Number.isFinite(tolerance)||tolerance<=0||tolerance>5)throw Error('Invalid target or options');
  const reach=g.rest.slice(1).reduce((sum,p,i)=>sum+dist(p,g.rest[i]),0);
  let best=null,evaluations=0;
  function evaluate(a){
   const chain=forward(g,a),error=dist(chain[6],target);evaluations++;
   if(!best||error<best.error-1e-10)best={angles:[...a],chain,error};
   return {chain,error};
  }
  const side=g.side==='left'?1:-1;
  for(const seed of [initial,[0,0,0,0,0,0],[side*30,side*25,0,30,45,20],[side*60,-side*45,0,20,20,10],[side*30,0,side*15,70,80,50]]){
   let a=[...seed],state=evaluate(a);
   for(let sweep=0;sweep<36;sweep++){
    const before=state.error;
    for(let i=5;i>=0;i--){
     const p=state.chain[i],t=state.chain[6],x=t[0]-p[0],y=t[1]-p[1],u=target[0]-p[0],v=target[1]-p[1];
     const delta=Math.atan2(x*v-y*u,x*u+y*v)/RAD*g.signs[i];
     const trial=[...a];trial[i]=Math.max(g.lo[i],Math.min(g.hi[i],a[i]+delta));
     const next=evaluate(trial);if(next.error<state.error-1e-10){a=trial;state=next;}
    }
    if(before-state.error<1e-7)break;
   }
  }
  for(const step of [3,1,.25,.05])for(let sweep=0;sweep<6;sweep++){
   const before=best.error;
   for(let i=0;i<6;i++)for(const sign of [-1,1]){
    const a=[...best.angles];a[i]=Math.max(g.lo[i],Math.min(g.hi[i],a[i]+step*sign));evaluate(a);
   }
   if(before-best.error<1e-9)break;
  }
  const [shoulder,elbow,wrist,...finger]=best.angles;
  return {...best,side:g.side,digit,target:[...target],shoulder,elbow,wrist,finger,
   handTransform:{origin:[...best.chain[2]],rotation:(shoulder+elbow+wrist)*RAD,restOrigin:[...C.SPRITES[g.side].wrist]},
   evaluations,status:best.error<=tolerance?'within_tolerance':dist(target,g.rest[0])>reach+1e-8?'outside_length_bound':'not_converged',
   physicalContactVerified:false,renderReady:false};
 }
 return Object.freeze({geometry,forward,solve});
});
