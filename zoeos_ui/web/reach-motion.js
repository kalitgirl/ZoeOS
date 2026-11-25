/* Review-only arm reach motion with sampled pose guards and explicit cancellation. */
(function(root,factory){
 const api=factory(typeof module==='object'&&module.exports?require('./arm-finger-ik'):root.ZoeArmFingerIK);
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeReachMotion=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(F){
 'use strict';
 const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 const smooth=t=>t*t*t*(10+t*(-15+6*t));
 const finitePoint=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<=10000);
 function create(rig,{rest=[0,0,0,0,0,0],hold=.45,tolerance=.5,maxRate=180,guard=()=>true}={}){
  const g=F.geometry(rig);
  F.forward(g,rest);
  if(!Number.isFinite(hold)||hold<0||hold>5||!Number.isFinite(tolerance)||tolerance<=0||tolerance>5||
     !Number.isFinite(maxRate)||maxRate<10||maxRate>360||typeof guard!=='function')throw Error('Invalid reach configuration');
  const restPose=[...rest];
  let angles=[...rest],phase='idle',reason=null,target=null,segment=null,holdTime=0;
  function snapshot(){
   const chain=F.forward(g,angles),error=target?distance(chain[6],target):null;
   return {phase,reason,angles:[...angles],chain,target:target?[...target]:null,error,
    targetHeld:phase==='holding'&&error!==null&&error<=tolerance,
    physicalContactVerified:false,renderReady:false};
  }
  function accepted(a){
   try{return guard([...a],F.forward(g,a))===true;}catch(_){return false;}
  }
  function segmentTo(a,next){
   const change=Math.max(...a.map((v,i)=>Math.abs(v-angles[i])));
   segment={from:[...angles],to:[...a],time:0,duration:Math.max(.25,1.875*change/maxRate)};
   phase=next;holdTime=0;
  }
  function block(why){phase='blocked';reason=why;segment=null;holdTime=0;}
  function start(p){
   if(!finitePoint(p))throw Error('Invalid reach target');
   const solved=F.solve(rig,p,{initial:angles,tolerance});
   if(solved.status!=='within_tolerance'){target=[...p];block(solved.status);return false;}
   if(!accepted(angles)||!accepted(solved.angles)){target=[...p];block('pose_guard');return false;}
   target=[...p];reason=null;segmentTo(solved.angles,'reaching');return true;
  }
  function release(){
   target=null;reason=null;
   if(!accepted(angles)||!accepted(restPose)){block('pose_guard');return false;}
   if(angles.every((v,i)=>v===restPose[i])){phase='idle';segment=null;return true;}
   segmentTo(restPose,'returning');return true;
  }
  function update(dt){
   if(!Number.isFinite(dt)||dt<0||dt>.1)throw Error('Invalid motion timestep');
   // Sample intermediate poses at no more than 1/120 s. Not swept-volume certification.
   let remaining=dt;
   while(remaining>1e-9&&['reaching','holding','returning'].includes(phase)){
    if(phase==='holding'){
     if(!accepted(angles)){block('pose_guard');break;}
     const step=Math.min(remaining,Math.max(0,hold-holdTime),1/120);
     holdTime+=step;remaining-=step;
     if(holdTime>=hold-1e-9){release();continue;}
     continue;
    }
    const step=Math.min(remaining,segment.duration-segment.time,1/120);
    const time=segment.time+step,t=Math.min(1,time/segment.duration),e=smooth(t);
    const complete=t>=1-1e-10;
    const next=complete?[...segment.to]:segment.from.map((v,i)=>Math.max(g.lo[i],Math.min(g.hi[i],v+(segment.to[i]-v)*e)));
    if(!accepted(next)){block('pose_guard');break;}
    angles=next;segment.time=time;remaining-=step;
    if(complete){
     const nextPhase=phase;segment=null;
     if(nextPhase==='returning'){phase='idle';target=null;reason=null;}
     else if(distance(F.forward(g,angles)[6],target)<=tolerance){phase='holding';holdTime=0;}
     else block('target_error');
    }
   }
   return snapshot();
  }
  if(!accepted(angles))block('pose_guard');
  return Object.freeze({start,retarget:start,release,update,snapshot});
 }
 return Object.freeze({create});
});
