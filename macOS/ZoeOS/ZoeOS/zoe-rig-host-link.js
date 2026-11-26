/* Opt-in one-way host activity adapter. No raw conversation, audio or credentials. */
(function (root) {
  'use strict';
  const moods = Object.freeze({calm:'neutral', curious:'curious', playful:'happy',
    excited:'happy', concerned:'concerned', tired:'neutral'});
  const gestures = Object.freeze({wave:'wave', point:'point', explain:'explain'});
  const contexts = ['idle','listening','thinking','speaking'];
  function create(engine, cognitive) {
    let owned = null, previous = null, blocked = false;
    function stop() {
      if (owned !== null && engine.status().active && engine.status().session === owned) engine.stop();
      owned = null; previous = null;
    }
    function begin() { stop(); blocked = false; }
    function apply(packet) {
      if (!packet || packet.ready !== true || packet.paused || packet.reducedMotion) {
        stop(); return false;
      }
      if (blocked || !contexts.includes(packet.context)) return false;
      if (owned !== null && (!engine.status().active || engine.status().session !== owned)) {
        owned = null; previous = null; blocked = true; return false;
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
      previous = {context:packet.context, emotion, gesture};
      return true;
    }
    return Object.freeze({begin,apply,stop});
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {create};
  else if (root.ZoeCharacterEngine && root.ZoeCognitiveBehaviour)
    root.ZoeRigHostLink = create(root.ZoeCharacterEngine, root.ZoeCognitiveBehaviour);
})(typeof window !== 'undefined' ? window : globalThis);
