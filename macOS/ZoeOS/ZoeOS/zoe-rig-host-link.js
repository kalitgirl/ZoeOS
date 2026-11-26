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
  function create(engine, cognitive, controls = null) {
    let owned = null, previous = null, blocked = false, voiceOwned = false;
    let travel = null, seen = null;
    function releaseTravel() { if (travel) controls?.restore(travel.gait); travel = null; }
    function stop() {
      if (owned !== null && engine.status().active && engine.status().session === owned) engine.stop();
      releaseTravel(); seen = null;
      owned = null; previous = null; voiceOwned = false;
    }
    function begin() { stop(); blocked = false; }
    function apply(packet) {
      if (!packet || packet.ready !== true || packet.paused || packet.reducedMotion) {
        stop(); return false;
      }
      if (blocked || !contexts.includes(packet.context)) return false;
      if (owned !== null && (!engine.status().active || engine.status().session !== owned)) {
        releaseTravel(); owned = null; previous = null; voiceOwned = false; blocked = true; return false;
      }
      if (owned === null) {
        if (engine.status().active) { blocked = true; return false; }
        const status = engine.start();
        if (!status.active) return false;
        owned = status.session;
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
      const shape = packet.context === 'speaking' && packet.visemeSource === 'timed-cues'
        && visemes.has(packet.viseme) ? packet.viseme : null;
      if (shape !== null) {
        if (voiceOwned && !engine.status().voice) voiceOwned = false;
        if (!voiceOwned && !engine.status().voice) {
          dispatch('voiceStart',{}); voiceOwned = true;
        }
        if (voiceOwned) dispatch('voiceFrame',{viseme:shape});
      } else if (voiceOwned) {
        if (engine.status().voice) dispatch('voiceStop',{});
        voiceOwned = false;
        cognitive.setContext(packet.context);
      }
      if (controls) {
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
      previous = {context:packet.context, emotion, gesture, focus};
      return true;
    }
    return Object.freeze({begin,apply,stop});
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {create,movementTarget,createSurfaceController};
  else if (root.ZoeCharacterEngine && root.ZoeCognitiveBehaviour) {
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
    });
  }
})(typeof window !== 'undefined' ? window : globalThis);
