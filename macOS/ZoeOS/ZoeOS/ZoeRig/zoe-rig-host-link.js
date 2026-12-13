/* Opt-in one-way host activity adapter. No raw conversation, audio or credentials. */
(function (root) {
  'use strict';
  const moods = Object.freeze({calm:'neutral', curious:'curious', playful:'happy',
    excited:'happy', concerned:'concerned', tired:'neutral'});
  const gestures = Object.freeze({wave:'wave', point:'point', explain:'explain'});
  const contexts = ['idle','listening','thinking','speaking'];
  const visemes = new Set(['REST','MBP','FV','TH','TD','KG','CH','SZ','N','R','L','A','E','I','O','U']);
  const gaits = Object.freeze({walk:'walk',stroll:'walk',brisk:'walk',run:'run',tiptoe:'tiptoe',skip:'skip'});
  function movementTarget(m) {
    if (!m || m.status !== 'traveling' || !Number.isSafeInteger(m.id) || m.id < 0 ||
        !Object.hasOwn(gaits,m.gait) || !m.target) return null;
    const {x,depth} = m.target;
    if (![x,depth].every(v=>Number.isFinite(v)&&v>=0&&v<=1)) return null;
    return {id:m.id,gait:gaits[m.gait],x:85+530*x,y:550-220*depth};
  }
  // Native controls are explicit owner actions, not inferred from compact presence.
  function createSurfaceController(api) {
    const deny = reason=>({accepted:false,reason});
    const accepted = reason=>({accepted:true,reason});
    return function command(action,panel=null) {
      if (!['climb','jump','sit','stand','dismount','settle'].includes(action)) return deny('Unknown action');
      if (api.engine.status().active) return deny('Disable live mirror and stop unified engine first');
      const s=api.surface.status(), e=api.environment.status(), w=api.walking.status(), d=api.dynamics.status();
      if (!s || !e || !w || !d) return deny('Surface controller unavailable');
      if (action==='settle') {
        if (w.walking) return api.dynamics.settleStop() ? accepted('Finishing current step pair') : deny('No settled stop accepted');
        return deny('No elevated walk to settle');
      }
      if (!e.enabled || e.paused || e.moving || s.pending || s.transition || w.walking || d.busy)
        return deny('Wait for a settled pose and enable scene');
      if (api.whole.status().action) return deny('Interface contact owns the pose');
      const knees=api.knees.status();
      if (knees?.L?.valid!==true || knees?.R?.valid!==true || !api.footIK())
        return deny('Bilateral knee and foot IK checks required');
      if (action==='climb'||action==='jump') {
        if (!['text','button'].includes(panel)) return deny('Unknown panel');
        if (s.surface===panel) return deny('Already on this panel');
        if (s.seat>.001) return deny('Stand before transferring');
        if (s.surface && action==='climb') return deny('Climb requires ground position');
        return api.surface.mount(panel,action)===true ? accepted('Surface transfer requested') : deny('No safe surface route');
      }
      if (!s.surface) return deny('No elevated surface');
      if (action==='dismount') {
        if (s.seat>.001) return deny('Stand before dismounting');
        return api.surface.dismount()===true ? accepted('Dismount requested') : deny('Dismount rejected');
      }
      return api.surface.posture(action)===true ? accepted('Posture transition requested') : deny('Posture rejected');
    };
  }
  // Map viewport-relative protected rectangles into the independent review scene.
  function protectedRegions(raw) {
    if (!Array.isArray(raw) || raw.length>32) return null;
    const seen=new Set(), out=[];
    for (const r of raw) {
      if (!r || typeof r.id!=='string' || !/^[a-zA-Z0-9_-]{1,48}$/.test(r.id) || seen.has(r.id)) return null;
      const {x,y,w,h}=r;
      if (![x,y,w,h].every(Number.isFinite)||x<0||y<0||w<=0||h<=0||x+w>1+1e-9||y+h>1+1e-9) return null;
      seen.add(r.id);
      // Quantise outward, retaining protection across subpixel layout changes.
      const x0=Math.max(0,Math.floor(x*350)*2),y0=Math.max(0,Math.floor(y*300)*2);
      const x1=Math.min(700,Math.ceil((x+w)*350)*2),y1=Math.min(600,Math.ceil((y+h)*300)*2);
      out.push({id:r.id,bounds:{x:x0,y:y0,w:x1-x0,h:y1-y0},policy:'protect',depthY:0});
    }
    return out.sort((a,b)=>a.id.localeCompare(b.id));
  }
  // Translate full-window rectangles into the centred aspect-fit 7:6 canvas.
  function fitRegions(raw,viewport) {
    if (protectedRegions(raw)===null || !viewport || ![viewport.width,viewport.height].every(v=>Number.isFinite(v)&&v>0&&v<=32768)) return null;
    const {width,height}=viewport, scale=Math.min(width/700,height/600);
    const cw=700*scale,ch=600*scale,left=(width-cw)/2,top=(height-ch)/2,out=[];
    for(const r of raw){
      const x0=Math.max(0,Math.min(1,(r.x*width-left)/cw)), x1=Math.max(0,Math.min(1,((r.x+r.w)*width-left)/cw));
      const y0=Math.max(0,Math.min(1,(r.y*height-top)/ch)), y1=Math.max(0,Math.min(1,((r.y+r.h)*height-top)/ch));
      if(x1>x0&&y1>y0)out.push({id:r.id,x:x0,y:y0,w:x1-x0,h:y1-y0});
    }
    return out;
  }
  function overlayFrame(back,front,canvas) {
    if (!back||!front||!canvas||back.width!==700||back.height!==600||front.width!==700||front.height!==600) return null;
    if(canvas.width!==700)canvas.width=700;
    if(canvas.height!==600)canvas.height=600;
    const g=canvas.getContext('2d');
    if(!g)return null;
    g.clearRect(0,0,700,600);g.drawImage(back,0,0);g.drawImage(front,0,0);
    // Transparent pixels remain transparent. A blank frame is not a ready avatar.
    const data=g.getImageData(0,0,700,600).data;
    let visible=false;
    for(let i=3;i<data.length;i+=4){if(data[i]>8){visible=true;break;}}
    if(!visible)return null;
    const png=canvas.toDataURL('image/png');
    return png.startsWith('data:image/png;base64,')&&png.length<=2000000?png.slice(22):null;
  }
  // The engine clock advances only when scene evaluation actually runs.
  // Distinguish a repeated clock from an empty or unavailable frame.
  function createFrameReader(readStatus, readPNG) {
    let session=null, clock=-1, observedClock=-1;
    function sample(){
      const s=readStatus();
      return s?.active===true&&Number.isSafeInteger(s.session)&&s.session>=0&&Number.isFinite(s.animation?.time)&&s.animation.time>=0
        ? {session:s.session,clock:s.animation.time}:null;
    }
    return function read() {
      let before,after,png;
      try{before=sample();}catch(e){return {status:'unavailable'};}
      if(!before)return {status:'unavailable'};
      if(session!==null&&before.session<session)return {status:'unchanged'};
      if(session!==before.session){session=before.session;clock=-1;observedClock=-1;}
      if(before.clock<observedClock||before.clock<=clock)return {status:'unchanged'};
      observedClock=before.clock;
      // Do not consume a clock on a blank/failed encode. Recheck the owner
      // and clock before publishing; a changed engine cannot label old pixels.
      try{png=readPNG();after=sample();}catch(e){return {status:'unavailable'};}
      if(!after||after.session!==before.session||after.clock!==before.clock){
        if(after&&after.session>session){session=after.session;clock=-1;observedClock=after.clock;}
        else if(after&&after.session===session)observedClock=Math.max(observedClock,after.clock);
        return {status:'unavailable'};
      }
      if(!png)return {status:'blank'};
      clock=before.clock;
      return {status:'frame',png,session,clock};
    };
  }
  function createGeometryMirror(overlay, navigation) {
    let session=null, fingerprint=null, revision=-1;
    function reset(){session=null;fingerprint=null;revision=-1;}
    function apply(id,raw) {
      const regions=protectedRegions(raw);
      if (regions===null) return false;
      const status=overlay.status();
      if (status.session!==id) return false;
      if (session!==id) {
        // Never take over an existing user-selected overlay or navigator.
        if (status.mode!=='off'||navigation.status().enabled) return false;
        session=id;fingerprint=null;revision=status.revision;
      } else if (status.mode!=='preview'||status.revision!==revision||!navigation.status().enabled) return false;
      const key=JSON.stringify(regions);
      if (key!==fingerprint) {
        const next=revision+1;
        const result=overlay.apply({version:1,session:id,revision:next,regions});
        if (result.session!==id||result.revision!==next) return false;
        revision=next;fingerprint=key;
      }
      if (overlay.status().mode==='off') {
        overlay.setMode('preview');
        navigation.setEnabled(true);
      }
      return true;
    }
    return {apply,reset};
  }

  // The two local WebViews share the system wall clock, not their performance
  // time origins. Estimated media progression is bounded, never a new cue.
  function resolveVoiceDelivery(timing,wallTime){
    const d=timing.delivery;
    if(!d||!Number.isFinite(wallTime)||!Number.isFinite(d.sampledAtMs)||!Number.isFinite(d.rate)||
      d.rate<.25||d.rate>4||!Number.isFinite(d.through)||!Number.isFinite(timing.audioTime)||
      d.through<=timing.audioTime||d.through>timing.audioTime+.2*d.rate+1e-8||
      !Array.isArray(d.cues)||d.cues.length>16)return {status:'invalid',shape:null};
    const age=wallTime-d.sampledAtMs;
    if(age<0||age>150)return {status:'stale',shape:null,ageMs:age};
    let last=-Infinity;
    for(const c of d.cues){
      if(!c||![c.start,c.end].every(Number.isFinite)||c.start<0||c.start<last||c.end<=c.start||c.end>600||
        c.end<=timing.audioTime||c.start>=d.through||!visemes.has(c.viseme))return {status:'invalid',shape:null};
      last=c.end;
    }
    const estimated=timing.audioTime+age*d.rate/1000;
    if(estimated>=d.through)return {status:'expired-window',shape:null,ageMs:age};
    const cue=d.cues.find(c=>c.start<=estimated&&estimated<c.end);
    const remaining=cue?(cue.end-estimated)*1000/d.rate:0;
    const next=cue?d.cues.find(c=>Math.abs(c.start-cue.end)<1e-8&&c!==cue):null;
    const articulation=cue&&remaining>0?{remainingMs:Math.min(200,remaining),...(next&&cue.end<d.through&&remaining<=200?{nextViseme:next.viseme}:{})}:null;
    return {status:'estimated',shape:cue?.viseme??'REST',ageMs:age,estimatedAudioTime:estimated,articulation,articulationDeadlineMs:cue?d.sampledAtMs+(cue.end-timing.audioTime)*1000/d.rate:null};
  }
  function create(engine, cognitive, controls = null, geometry = null, now = () => performance.now(), wallNow = () => Date.now(), timers = null) {
    let owned = null, previous = null, blocked = false, voiceOwned = false;
    let travel = null, seen = null;
    let lastVoiceShape = null, lastVoiceAt = -Infinity, voiceTiming = null, voiceDelivery = null;
    let cueTimer=null,cueTicket=0,lastArticulation=null;
    function voiceFields(shape,result){return {viseme:shape,...(engine.status().voiceArticulation===1&&result?.shape===shape&&result.articulation?result.articulation:{})};}
    // Compare absolute deadlines, not shrinking remaining durations. A cue
    // revision or repeated same-shape boundary must reach the renderer, but
    // ordinary samples of the same media timeline must not restart attacks.
    function articulationKey(fields,result){
      return fields.remainingMs===undefined?null:{next:fields.nextViseme??null,deadline:result.articulationDeadlineMs};
    }
    function articulationChanged(a,b){
      return a===null||b===null?a!==b:a.next!==b.next||Math.abs(a.deadline-b.deadline)>2;
    }
    function cancelCue(){
      cueTicket++;
      if(cueTimer!==null){timers?.clear(cueTimer);cueTimer=null;}
    }
    function scheduleCue(timing,dispatch){
      if(!timers||!voiceOwned||!timing?.delivery)return;
      const result=resolveVoiceDelivery(timing,wallNow());
      if(result.shape===null)return;
      const d=timing.delivery,t=result.estimatedAudioTime;
      const boundary=Math.min(d.through,...d.cues.flatMap(c=>[c.start,c.end]).filter(v=>v>t));
      // Expire at the earlier of the validated window and packet age limit.
      // A late callback resolves from the current clock, never replays history.
      const delay=Math.max(1,Math.ceil(Math.min((boundary-t)*1000/d.rate,151-result.ageMs,100-(now()-lastVoiceAt))));
      const ticket=cueTicket,session=owned;
      cueTimer=timers.set(()=>{
        if(ticket!==cueTicket)return;
        cueTimer=null;
        if(owned!==session||!engine.status().active||engine.status().session!==session||!engine.status().voice){
          voiceOwned=false;cancelCue();return;
        }
        const next=resolveVoiceDelivery(timing,wallNow());voiceDelivery=next;
        try{
          if(next.shape===null){
            dispatch('voiceStop',{});voiceOwned=false;cancelCue();return;
          }
          const at=now();
          const fields=voiceFields(next.shape,next),key=articulationKey(fields,next);
          if(next.shape!==lastVoiceShape||articulationChanged(key,lastArticulation)||at-lastVoiceAt>=100){
            dispatch('voiceFrame',fields);lastVoiceShape=next.shape;lastVoiceAt=at;lastArticulation=key;
          }
          scheduleCue(timing,dispatch);
        }catch(e){voiceOwned=false;cancelCue();voiceDelivery={status:'dispatch-failed'};}
      },delay);
    }
    function releaseTravel() { if (travel) controls?.restore(travel.gait); travel = null; }
    function stop() {
      cancelCue();
      if (owned !== null && engine.status().active && engine.status().session === owned) engine.stop();
      releaseTravel(); seen = null; geometry?.reset();
      owned = null; previous = null; voiceOwned = false;
    }
    function begin() { stop(); blocked = false; voiceTiming = null; voiceDelivery = null; }
    function apply(packet) {
      const timing=packet?.voiceTiming;
      if(timing!==undefined&&timing!==null){
        const valid=Number.isSafeInteger(timing.generation)&&timing.generation>=0&&Number.isSafeInteger(timing.sequence)&&timing.sequence>0&&
          (timing.audioTime===null||(Number.isFinite(timing.audioTime)&&timing.audioTime>=0));
        if(!valid||voiceTiming&&(timing.sequence<=voiceTiming.sequence||timing.generation<voiceTiming.generation))return false;
      }
      if (!packet || packet.ready !== true || packet.paused || packet.reducedMotion) {
        if(timing)voiceTiming={generation:timing.generation,sequence:timing.sequence,audioTime:timing.audioTime};
        stop(); return false;
      }
      if (blocked || !contexts.includes(packet.context)) return false;
      if (owned !== null && (!engine.status().active || engine.status().session !== owned)) {
        cancelCue();releaseTravel(); geometry?.reset(); owned = null; previous = null; voiceOwned = false; blocked = true; return false;
      }
      if (owned === null) {
        if (engine.status().active) { blocked = true; return false; }
        const status = engine.start();
        if (!status.active) return false;
        owned = status.session;
      }
      // Geometry mode exclusively owns navigation for this engine session.
      const geometryMode=packet.geometryMode===true;
      if (previous && previous.geometryMode!==geometryMode) { stop(); blocked=true; return false; }
      const regions=packet.overlayMode===true?fitRegions(packet.regions,packet.viewport):packet.regions;
      if (geometryMode && (!geometry || !geometry.apply(owned,regions))) {
        stop(); blocked=true; return false;
      }
      const emotion = Object.hasOwn(moods, packet.mood) ? moods[packet.mood] : 'neutral';
      const gesture = Object.hasOwn(gestures, packet.gesture) ? gestures[packet.gesture] : null;
      function dispatch(type, fields) {
        const s = engine.status();
        if (!s.active || s.session !== owned) throw Error('Rig ownership changed');
        return engine.dispatch({version:1, session:owned, sequence:s.lastSequence+1, type, ...fields});
      }
      if (!previous || previous.context !== packet.context) cognitive.setContext(packet.context);
      if (!previous || previous.emotion !== emotion) dispatch('emotion',{name:emotion,intensity:emotion==='neutral'?0:.6});
      if (gesture && (!previous || previous.gesture !== gesture))
        dispatch('gesture',{kind:gesture,side:'auto',duration:1.6,priority:10});
      const focus = packet.faceViewer === true;
      if (focus) dispatch('focus',{x:350,y:180,duration:.9});
      else if (previous?.focus) cognitive.focus(null);
      cancelCue();
      let shape = packet.context === 'speaking' && packet.visemeSource === 'timed-cues'
        && visemes.has(packet.viseme) ? packet.viseme : null;
      if(timing!==undefined&&timing!==null){
        const discontinuity=voiceTiming&&(timing.generation!==voiceTiming.generation||
          (timing.audioTime!==null&&voiceTiming.audioTime!==null&&timing.audioTime<voiceTiming.audioTime));
        if(discontinuity&&voiceOwned){
          if(engine.status().voice)dispatch('voiceStop',{});
          voiceOwned=false;
        }
        voiceTiming={generation:timing.generation,sequence:timing.sequence,audioTime:timing.audioTime};
        if(timing.audioTime===null){shape=null;voiceDelivery={status:'inactive'};}
        else if(Object.hasOwn(timing,'delivery')){
          const result=resolveVoiceDelivery(timing,wallNow());voiceDelivery=result;
          if(shape!==null)shape=result.shape;
        }else voiceDelivery={status:'uncompensated'};
      }else if(voiceTiming){shape=null;} // no downgrade to unversioned cues
      if (shape !== null) {
        if (voiceOwned && !engine.status().voice) voiceOwned = false;
        if (!voiceOwned && !engine.status().voice) {
          dispatch('voiceStart',{}); voiceOwned = true;
          lastVoiceShape = null; lastVoiceAt = -Infinity;lastArticulation=null;
        }
        // Send changes immediately; identical shapes only need a heartbeat.
        // The existing renderer settles in 55 ms and rests after 250 ms.
        // This is a delivery throttle, not a replacement audio clock.
        const at = now();
        const fields=voiceFields(shape,voiceDelivery),key=articulationKey(fields,voiceDelivery);
        if (voiceOwned && (shape !== lastVoiceShape || articulationChanged(key,lastArticulation) || at - lastVoiceAt >= 100)) {
          dispatch('voiceFrame',fields);
          lastVoiceShape = shape; lastVoiceAt = at;lastArticulation=key;
        }
      } else if (voiceOwned) {
        if (engine.status().voice) dispatch('voiceStop',{});
        voiceOwned = false;
        cognitive.setContext(packet.context);
      }
      if(shape!==null&&voiceOwned&&timing?.delivery)scheduleCue(timing,dispatch);
      if (controls && !geometryMode) {
        const target = movementTarget(packet.motion);
        const scene = engine.status().scene;
        // Only stop a route if its endpoint still matches our accepted request.
        const end = scene?.path?.at(-1);
        const ours = travel && scene?.moving && end &&
          Math.hypot(end.x-travel.x,end.y-travel.y)<.01;
        if (travel && !ours) releaseTravel();
        const safe = controls.safe() && packet.context==='idle' && !focus;
        if (travel && (!safe || !target || target.id!==travel.id)) {
          if (ours) dispatch('stopMovement',{});
          releaseTravel();
        }
        if (safe && target && target.id!==seen && !engine.status().scene?.moving && !travel) {
          seen = target.id; // one attempt per source journey, including rejected routes
          const previousGait = controls.prepare(target.gait);
          if (previousGait !== null) {
            const r = dispatch('move',{x:target.x,y:target.y});
            if (r?.result === true) travel = {...target,gait:{before:previousGait,applied:target.gait}};
            else controls.restore({before:previousGait,applied:target.gait});
          }
        }
      }
      previous = {context:packet.context, emotion, gesture, focus, geometryMode};
      return true;
    }
    return Object.freeze({begin,apply,stop,voiceDeliveryStatus:()=>voiceDelivery?{...voiceDelivery}:null});
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {create,movementTarget,createSurfaceController,protectedRegions,createGeometryMirror,fitRegions,overlayFrame,createFrameReader};
  else if (root.ZoeCharacterEngine && root.ZoeCognitiveBehaviour) {
    const frameCanvas=document.createElement('canvas');
    root.ZoeRigOverlayFrame = createFrameReader(
      () => root.ZoeHostOverlay?.status()?.mode==='preview' ? root.ZoeCharacterEngine.status() : null,
      () => overlayFrame(document.getElementById('overlay1020back'),document.getElementById('overlay1020front'),frameCanvas));
    root.ZoeRigSurfaceCommand = createSurfaceController({engine:root.ZoeCharacterEngine,surface:root.ZoeSurface,
      environment:root.ZoeEnvironment,walking:root.ZoeSurfaceWalking,dynamics:root.ZoeCharacterDynamics,
      whole:root.ZoeWholeBody,knees:root.ZoeKneeAnatomy,footIK:()=>!!document.getElementById('sceneFootIK')?.checked});
    root.ZoeRigHostLink = create(root.ZoeCharacterEngine, root.ZoeCognitiveBehaviour, {
      safe() {
        const k = root.ZoeKneeAnatomy?.status(), s = root.ZoeSurface?.status();
        return !!document.getElementById('sceneFootIK')?.checked &&
          !!k && k.L?.valid === true && k.R?.valid === true &&
          !!s && !s.surface && !s.pending && !s.transition &&
          !root.ZoeEnvironment?.status()?.paused && !root.ZoeWholeBody?.status()?.action;
      },
      prepare(gait) {
        const control = document.getElementById('surfaceGait');
        if (!control || ![...control.options].some(o=>o.value===gait)) return null;
        const before=control.value; control.value=gait; return before;
      },
      restore(change) {
        const control=document.getElementById('surfaceGait');
        if (control && change && control.value===change.applied) control.value=change.before;
      }
    }, root.ZoeHostOverlay && root.ZoeInterfaceNavigation
      ? createGeometryMirror(root.ZoeHostOverlay,root.ZoeInterfaceNavigation) : null,
      ()=>root.performance.now(),()=>Date.now(),{set:(fn,delay)=>root.setTimeout(fn,delay),clear:id=>root.clearTimeout(id)});
  }
})(typeof window !== 'undefined' ? window : globalThis);
