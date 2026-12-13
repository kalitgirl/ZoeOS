/* RC163: compile RC162 retargeted frames for the canonical motion preview.
 * Preview only, never install a live animation owner or synthesise speech cues. */
(function(root,factory){
 if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-rig-locomotion-retarget-review.js'));
 else root.ZoeRigPoseClipReview=factory(root.ZoeRigLocomotionRetargetReview);
})(globalThis,function(retarget){
 'use strict';
 const finite=Number.isFinite,keys=['sl','el','sr','er','hl','kl','hr','kr'];
 const faceKeys=['lx','ly','lb','lBrow','rx','ry','rb','rBrow','tilt','yaw','pitch','jaw','upperLip','lowerLip','spread','round','smile','tongue','teeth','cheek','lCorner','rCorner','lCheek','rCheek'];
 const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 function hand(wrist){return {wrist,bases:[0,0,0,0,0],fingers:[[0,0],[0,0,0],[0,0,0],[0,0,0],[0,0,0]]};}
 function compile(samples,side){
  if(!['L','R'].includes(side)||!Array.isArray(samples)||samples.length<2||samples.length>1000)throw Error('invalid_sequence');
  let last=-1;
  const keyframes=samples.map(({t,frame})=>{
   if(!finite(t)||t<0||t<=last||t>120||last<0&&t!==0)throw Error('invalid_time');last=t;
   const r=retarget.retarget(frame,side),a=frame.body.attention,pose=Object.fromEntries(keys.map(k=>[k,r.jointAngles[k]??0]));
   if(!Object.values(pose).every(v=>finite(v)&&Math.abs(v)<=80))throw Error('clip_pose_limit');
   const [x,y]=r.sourceTranslation;
   const face=Object.fromEntries(faceKeys.map(k=>[k,0]));
   // No synthetic jaw/phonemes. Face is neutral in this isolated clip.
   const feet={enabled:true};
   for(const s of ['L','R']){const f=r.legs[s];feet[s]={ankle:0,toe:f.toeCurlHint,pitch:f.footPitchHint};}
   const breath=frame.body.breath??0,hair=frame.body.hair?.angles?.[0]??0;
   if(!finite(breath)||Math.abs(breath)>1||!finite(hair)||Math.abs(hair)>25)throw Error('invalid_secondary');
   return {t,pose,hands:{L:hand(side==='L'?r.arm.rollHint:0),R:hand(side==='R'?r.arm.rollHint:0)},face,
    spine:{enabled:false,p:0,b:0,s:0,pin:false},feet,
    motion:{root:{x,y},scene:null,secondary:{chest:breath,hair:clamp(hair/5,-5,5),hairOn:true}}};
  });
  return {schema:'zoe-motion-clip-v1',version:'9.10.00',sampleCapHz:62.5,keyframes,skipped:0};
 }
 // Only an isolated preview realm may be provided by the review page.
 // No calls to engine.start/dispatch, motion.play or native control.
 function create(api){
  const m=api?.ZoeMotion,e=api?.ZoeCharacterEngine;
  if(!m||!e||!['load','render','status'].every(k=>typeof m[k]==='function')||typeof e.status!=='function')throw Error('missing_preview_api');
  let loaded=false,failed=false;
  function ready(){
   const s=e.status(),v=m.status(),d=api.ZoeCharacterDynamics?.status?.();
   if(s.version!=='12.93.00'||s.protocol!==1||s.active||s.voice||v.playing||!d||d.busy||d.owner!=='editor')throw Error('preview_ownership_conflict');
  }
  function invoke(fn){
   if(failed)throw Error('preview_failed_reload_required');
   try{ready();if(fn()!==true)throw Error('preview_render_failed');ready();return true;}
   catch(e){failed=true;loaded=false;throw e;}
  }
  return Object.freeze({load(clip){if(loaded)throw Error('reload_preview_required');const ok=invoke(()=>m.load(clip));loaded=ok;return ok;},
   render(t){if(!loaded||!finite(t)||t<0)throw Error('invalid_preview_frame');return invoke(()=>m.render(t));},
   status:()=>({loaded,failed,activationAllowed:false})});
 }
 return Object.freeze({compile,create});
});
