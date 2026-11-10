/* Experimental v5 review adapter. Never changes ZoeMotionRig or the production renderer. */
(function(root, factory) {
  const value = factory();
  if (typeof module === 'object' && module.exports) module.exports = value;
  else root.ZoeV5MotionBridge = value;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const CHANNEL = 'zoeos-v5-review-motion-v1';
  const KEYS = Object.freeze(['sl', 'el', 'sr', 'er', 'hl', 'kl', 'hr', 'kr']);
  const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
  const finite = (x, fallback = 0) => Number.isFinite(x) ? x : fallback;
  function selectState(snapshot) {
    if (!snapshot || snapshot.ready !== true) return null;
    const motion = snapshot.motion || {};
    return {
      clock: clamp(finite(snapshot.clock), 0, 1000000000),
      moving: !snapshot.paused && !snapshot.suspended
        && ['traveling', 'stopping'].includes(motion.status),
      speed: clamp(finite(motion.speed), 0, 5),
      gesture: ['wave', 'point', 'thinking', 'celebrate', 'nod', 'idle'].includes(snapshot.gesture)
        ? snapshot.gesture : 'idle',
      armSwing: clamp(finite(snapshot.pose && snapshot.pose.armSwing), -1, 1),
    };
  }
  function poseFromState(state) {
    const out = Object.fromEntries(KEYS.map(k => [k, 0]));
    if (!state || typeof state !== 'object') return out;
    const moving = state.moving === true;
    if (moving) {
      const time = clamp(finite(state.clock), 0, 1e9);
      const speed = clamp(finite(state.speed), 0, 5);
      const amplitude = clamp(9 + speed * 12, 9, 28);
      const phase = time * clamp(6.4 + speed * 1.1, 6.4, 10.5);
      const stride = Math.sin(phase), opposite = -stride;
      out.hl = amplitude * stride;
      out.hr = amplitude * opposite;
      out.kl = Math.max(0, stride) * amplitude * 1.1;
      out.kr = Math.max(0, opposite) * amplitude * 1.1;
      out.sl = -stride * amplitude * 0.7;
      out.sr = stride * amplitude * 0.7;
      out.el = Math.max(0, -stride) * amplitude * 0.35;
      out.er = Math.max(0, stride) * amplitude * 0.35;
    }
    const gesture = typeof state.gesture === 'string' ? state.gesture : 'idle';
    if (gesture === 'wave') { out.sr = -38; out.er = -42; }
    else if (gesture === 'point') { out.sr = -26; out.er = 6; }
    else if (gesture === 'celebrate') { out.sl = 35; out.sr = -35; }
    else if (gesture === 'thinking') { out.sr = -10; out.er = -35; }
    const swing = clamp(finite(state.armSwing), -1, 1);
    if (!moving && gesture === 'idle') { out.sl = swing * 14; out.sr = -swing * 14; }
    for (const key of KEYS) out[key] = Math.round(clamp(finite(out[key]), -65, 65) * 100) / 100;
    return out;
  }
  function startPublisher({channelFactory, getSnapshot} = {}) {
    const Factory = channelFactory || (typeof BroadcastChannel === 'function' ? BroadcastChannel : null);
    if (!Factory || typeof getSnapshot !== 'function') return {supported: false, close() {}};
    const channel = new Factory(CHANNEL);
    channel.onmessage = event => {
      const data = event && event.data;
      if (!data || data.type !== 'request' || data.version !== 1
          || typeof data.requestId !== 'string' || data.requestId.length > 100) return;
      let selected = null;
      try { selected = selectState(getSnapshot()); } catch (_) { /* unavailable during startup */ }
      channel.postMessage({type: 'state', version: 1, requestId: data.requestId, state: selected});
    };
    return {supported: true, close() {channel.close();}};
  }
  return Object.freeze({CHANNEL, KEYS, selectState, poseFromState, startPublisher});
});
