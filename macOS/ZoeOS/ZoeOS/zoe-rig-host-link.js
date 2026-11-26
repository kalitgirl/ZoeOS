/* Opt-in one-way host activity adapter. No raw conversation, audio or credentials. */
(function (root) {
  'use strict';
  const moods = Object.freeze({calm:'neutral', curious:'curious', playful:'happy',
    excited:'happy', concerned:'concerned', tired:'neutral'});
  const gestures = Object.freeze({wave:'wave', point:'point', explain:'explain'});
  const contexts = ['idle','listening','thinking','speaking'];
  const visemes = new Set(['REST','MBP','FV','TH','TD','KG','CH','SZ','N','R','L','A','E','I','O','U']);
  function create(engine, cognitive) {
    let owned = null, previous = null, blocked = false, voiceOwned = false;
    function stop() {
      if (owned !== null && engine.status().active && engine.status().session === owned) engine.stop();
      owned = null; previous = null; voiceOwned = false;
    }
    function begin() { stop(); blocked = false; }
    function apply(packet) {
      if (!packet || packet.ready !== true || packet.paused || packet.reducedMotion) {
        stop(); return false;
      }
      if (blocked || !contexts.includes(packet.context)) return false;
      if (owned !== null && (!engine.status().active || engine.status().session !== owned)) {
        owned = null; previous = null; voiceOwned = false; blocked = true; return false;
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
      previous = {context:packet.context, emotion, gesture, focus};
      return true;
    }
    return Object.freeze({begin,apply,stop});
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {create};
  else if (root.ZoeCharacterEngine && root.ZoeCognitiveBehaviour)
    root.ZoeRigHostLink = create(root.ZoeCharacterEngine, root.ZoeCognitiveBehaviour);
})(typeof window !== 'undefined' ? window : globalThis);
