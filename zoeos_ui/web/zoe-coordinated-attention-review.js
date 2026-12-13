/* RC158: shared review pose controller; head/neck and bounded eye/jaw channels alongside RC157 arm clearance. No production artwork or audio-clock binding. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-arm-reach-review.js'),require('./zoe-interface-reach-review.js'),require('./zoe-arm-clearance-review.js'));else root.ZoeCoordinatedAttentionReview=factory(root.ZoeArmReachReview,root.ZoeInterfaceReachReview,root.ZoeArmClearanceReview);})(globalThis,function factory(arm,pointing,clearance){
 'use strict';
 const finite=Number.isFinite,rad=Math.PI/180,keys=['shoulder','elbow','wrist'];
 const neutral={shoulder:0,elbow:0,wrist:0};
 const box=r=>r&&[r.x,r.y,r.w,r.h].every(finite)&&r.w>0&&r.h>0&&finite(r.x+r.w)&&finite(r.y+r.h);
 const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),copy=p=>Object.fromEntries(keys.map(k=>[k,p[k]]));
 const norm=(a,b)=>Math.hypot(...keys.map(k=>a[k]-b[k]));
 const approach=(a,b,max)=>a+clamp(b-a,-max,max);
 const pivot=[345,245],eyeBases=[[325,174],[365,174]],jawBase=[345,204];
 const rotate=(p,angle)=>{const a=angle*rad,x=p[0]-pivot[0],y=p[1]-pivot[1];return [pivot[0]+x*Math.cos(a)-y*Math.sin(a),pivot[1]+x*Math.sin(a)+y*Math.cos(a)];};
 // The head and neck share the same pivot and rotation; jaw displacement is head-local.
 function geometry(roll,eyes,jaw){
   return {neck:rotate([345,224],roll),head:rotate([345,180],roll),pivot:pivot.slice(),eyes:eyeBases.map((p,i)=>({center:rotate(p,roll),pupil:rotate([p[0]+eyes[i][0],p[1]+eyes[i][1]],roll)})),jaw:rotate([jawBase[0],jawBase[1]+jaw*8],roll)};
 }
 function eyeOffset(base,target,roll){
   const a=-roll*rad,center=rotate(base,roll),dx=target[0]-center[0],dy=target[1]-center[1];
   const x=(dx*Math.cos(a)-dy*Math.sin(a))/55,y=(dx*Math.sin(a)+dy*Math.cos(a))/55;
   const scale=Math.max(1,Math.hypot(x/5,y/3));
   return [x/scale,y/scale];
 }
 function validate(obs,now){
   if(!obs||!Number.isSafeInteger(obs.sequence)||obs.sequence<0||!finite(obs.observedAt)||obs.observedAt>now||now-obs.observedAt>100||!Array.isArray(obs.elements)||obs.elements.length>32)throw Error('invalid_observation');
   const ids=new Set();
   for(const e of obs.elements){if(!e||typeof e.id!=='string'||!e.id||ids.has(e.id)||!box(e.rect)||typeof e.target!=='boolean')throw Error('invalid_element');ids.add(e.id);}
 }
 function create(side,torso){
   if(!['L','R'].includes(side)||!box(torso))throw Error('invalid_session');
   torso={...torso};
   let pose=copy(neutral),headRoll=0,torsoYawHint=0,eyes=[[0,0],[0,0]],jaw=0,mode='listening',lastNow=null,lastSeq=-1,lastObserved=-Infinity,lastAudio=-1,lastAudioTime=-Infinity,speech=null;
   const snapshot=()=>({mode,arm:copy(pose),headRoll,neckRoll:headRoll,torsoYawHint,torsoApplied:false,eyes:eyes.map(p=>p.slice()),jaw,geometry:geometry(headRoll,eyes,jaw),speechActive:!!speech,activationAllowed:false});
   function ingestSpeech(frame){
     if(!frame||!Number.isSafeInteger(frame.sequence)||frame.sequence<=lastAudio||!finite(frame.observedAt)||frame.observedAt<0||frame.observedAt<lastAudioTime||!finite(frame.openness)||frame.openness<0||frame.openness>1)return false;
     lastAudio=frame.sequence;lastAudioTime=frame.observedAt;speech={...frame};return true;
   }
   function tick(now,observation,intent,stepSeconds){
     const fail=reason=>({accepted:false,reason,state:snapshot()});
     if(!finite(now)||now<0||(lastNow!==null&&now<=lastNow))return fail('invalid_clock');
     if(!intent||!['listening','looking','pointing'].includes(intent.mode)||(intent.mode!=='listening'&&(typeof intent.id!=='string'||!intent.id)))return fail('invalid_intent');
     try{validate(observation,now);}catch(e){return fail(e.message);}
     if(observation.sequence<=lastSeq||observation.observedAt<lastObserved)return fail('replayed_observation');
     const dt=stepSeconds===undefined?(lastNow===null?.016:Math.min(.05,(now-lastNow)/1000)):stepSeconds;
     if(!finite(dt)||dt<=0||dt>.05||(lastNow!==null&&dt>(now-lastNow)/1000+1e-9))return fail('invalid_step');
     lastNow=now;lastSeq=observation.sequence;lastObserved=observation.observedAt;
     if(speech&&now-speech.observedAt>120)speech=null;
     const mouth=speech&&speech.observedAt<=now?speech.openness:0;
     jaw=approach(jaw,mouth,dt*12);
     const item=intent.mode==='listening'?null:observation.elements.find(e=>e.id===intent.id&&e.target);
     const target=item?[item.rect.x+item.rect.w/2,item.rect.y+item.rect.h/2]:null;
     mode=target?intent.mode:'listening';
     // Screen-plane roll is only a schematic proxy for a 3D head turn.
     headRoll=approach(headRoll,target?clamp((target[0]-345)/14,-18,18):0,dt*70);
     torsoYawHint=approach(torsoYawHint,target?clamp((target[0]-345)/12,-20,20):0,dt*40);
     eyes=eyes.map((p,i)=>{const q=target?eyeOffset(eyeBases[i],target,headRoll):[0,0],d=Math.hypot(q[0]-p[0],q[1]-p[1]),t=d?Math.min(1,dt*90/d):1;return [p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t];});
     const scene={torso,obstacles:observation.elements.map(e=>e.rect),handRadius:12,handSegments:pointing.hand(side).segments,object:null};
     let route=null,reason=null;
     if(mode==='pointing'){
       const r=pointing.plan(side,pose,intent.id,observation,torso,now);if(r.accepted)route=r;else reason=r.reason;
     }else{
       const r=clearance.plan(side,pose,neutral,scene);if(r.accepted)route=r;else reason=r.reason;
     }
     let armMoved=false;
     if(route){const next=route.waypoints.find(p=>norm(p,pose)>1e-8);if(next){const q=arm.mix(pose,next,Math.min(1,dt*60/norm(pose,next)));if(clearance.certify(side,pose,q,scene).accepted){pose=copy(q);armMoved=true;}else reason='step_blocked';}}
     return {accepted:true,armMoved,armBlocked:!!reason,reason,attentionAvailable:!!target,state:snapshot()};
   }
   return Object.freeze({tick,ingestSpeech,snapshot});
 }
 return Object.freeze({create,geometry,eyeOffset});
});
