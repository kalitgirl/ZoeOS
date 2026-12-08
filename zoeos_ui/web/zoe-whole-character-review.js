/* RC133: shared review clock, bounded in-place gait from original alternating walk.
 * No world translation or foot-lock claim. Speech remains on media currentTime. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeWholeCharacterReview=api;})(globalThis,function(){
 'use strict';
 const keys=['sl','el','sr','er','hl','kl','hr','kr'];
 // RC135: narrow stance arc while retaining the swing-side clearance.
 // In the frontal sprite proxy, lateral hip rotation is not sagittal stride.
 function balancedPose(phase,gain){
   const l=Math.sin(phase),r=-l;
   const leg=q=>({hip:(q>=0?12:3)*gain*q,knee:24*gain*Math.max(0,q)**2});
   const L=leg(l),R=leg(r);
   // Small opposing shoulder bias follows the transfer between support sides.
   return {hl:L.hip,hr:R.hip,kl:L.knee,kr:R.knee,sl:-8*gain*l,sr:-8*gain*r,el:5*gain*Math.max(0,-l),er:5*gain*Math.max(0,-r)};
 }
 function create(primary,random=Math.random){
   let time=0,last=null,phase=0,gain=0;
   const hair=primary.createRearHairMotion(()=>time),blink=primary.createAutoBlink(()=>time,random);
   function reset(){last=null;phase=0;gain=0;hair.clear();blink.clear();}
   function step(now,{walking=false,reduced=false,face=[0,0,0,0,0],autoBlink=false,balanced=false,rollover=false}={}){
     const neutral=()=>({pose:Object.fromEntries(keys.map(k=>[k,0])),hair:0,face:face.slice(),active:false});
     if(!Number.isFinite(now)||reduced){reset();return neutral();}
     time=now;
     if(last!==null&&(now<last||now-last>250))reset();
     const dt=last===null?0:(now-last)/1000;last=now;
     gain+=(Number(walking===true)-gain)*(-Math.expm1(-dt/.15));
     if(!walking&&gain<.001){gain=0;phase=0;}
     if(gain>0)phase=(phase+dt*80/60*Math.PI)%(2*Math.PI);
     const l=Math.sin(phase),r=-l,s=18*gain;
     const pose=balanced===true?balancedPose(phase,gain):{hl:s*l,hr:s*r,kl:Math.max(0,l)*s*1.45,kr:Math.max(0,r)*s*1.45,sl:-s*.7*l,sr:-s*.7*r,el:Math.max(0,-l)*s*.5,er:Math.max(0,-r)*s*.5};
     // Bounded lateral motion proxy for the existing rear-hair spring.
     const angle=hair.step({ready:true,motion:{position:{x:balanced===true?-400*Math.sin(3*gain*l*Math.PI/180)/600:.018*gain*l}}},gain>0);
     return {pose,hair:angle,face:blink.compose(face,autoBlink===true),active:gain>0,...(balanced&&rollover&&gain>0?{rollover:{phase,gain}}:{})};
   }
   return Object.freeze({step,reset});
 }
 return Object.freeze({create,balancedPose});
});
