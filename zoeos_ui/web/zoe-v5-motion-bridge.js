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
  function limitedFoot(foot) {
    if (!foot || typeof foot !== 'object' ||
        !Number.isFinite(foot.forward) || !Number.isFinite(foot.knee) ||
        !Number.isFinite(foot.lift) || typeof foot.contact !== 'boolean') return null;
    return {
      forward: clamp(foot.forward, -1.25, 1.25),
      knee: clamp(foot.knee, 0, 1.35),
      lift: clamp(foot.lift, 0, .30),
      contact: foot.contact,
    };
  }
  function sanitizeGaze(input) {
    const ranges = {headYaw:.36, headPitch:.18, eyeX:.72, eyeY:.62};
    const out = {};
    for (const [key, limit] of Object.entries(ranges))
      out[key] = clamp(finite(input && input[key]), -limit, limit);
    return out;
  }
  function selectState(snapshot) {
    if (!snapshot || snapshot.ready !== true) return null;
    const motion = snapshot.motion || {}, pose = snapshot.pose || {};
    const left = limitedFoot(pose.left), right = limitedFoot(pose.right);
    return {
      clock: clamp(finite(snapshot.clock), 0, 1000000000),
      // V5 review follows the source gait's travel and contact, not an extra clock.
      moving: !snapshot.paused && !snapshot.suspended
        && ['traveling', 'stopping'].includes(motion.status),
      speed: clamp(finite(motion.speed), 0, 5),
      phase: clamp(finite(pose.phase), 0, 1),
      feet: left && right ? {left, right} : null,
      gesture: ['wave', 'point', 'thinking', 'celebrate', 'nod', 'idle',
        'hair_play', 'hat_straighten', 'pendant_touch', 'weight_shift', 'boot_tap'].includes(snapshot.gesture)
        ? snapshot.gesture : 'idle',
      armSwing: clamp(finite(pose.armSwing), -1, 1),
      // Semantic gaze is carried separately; the v5.10 artwork currently
      // exposes only eight limb joints. Never remap gaze to neck/limbs.
      gaze: sanitizeGaze(snapshot.gaze),
    };
  }
  function poseFromState(state) {
    const out = Object.fromEntries(KEYS.map(k => [k, 0]));
    if (!state || typeof state !== 'object') return out;
    const moving = state.moving === true;
    if (moving) {
      // Use the *already computed* distance-driven gait phase. Clock-derived
      // sine cycles invented steps at stops and never respected foot contact.
      const phase = clamp(finite(state.phase), 0, 1);
      const stride = Math.sin(phase * Math.PI * 2);
      out.sl = -stride * 21;
      out.sr = stride * 21;
      out.el = Math.max(0, -stride) * 7;
      out.er = Math.max(0, stride) * 7;
      const feet = state.feet;
      if (feet && feet.left && feet.right) {
        for (const [side, foot] of [['l', feet.left], ['r', feet.right]]) {
          if (!foot || typeof foot.contact !== 'boolean') continue;
          const forward = clamp(finite(foot.forward), -1.25, 1.25);
          const lift = clamp(finite(foot.lift), 0, .30);
          const knee = clamp(finite(foot.knee), 0, 1.35);
          // Approximate retargeting from grounded gait offsets to v5 pivots.
          // A planted foot gets very little knee flex; swing-foot knee bend
          // follows the source lift instead of an independent fake stride.
          out['h' + side] = clamp(-forward * 78, -39, 39);
          out['k' + side] = foot.contact
            ? clamp((knee - .07) * 12, 0, 7)
            : clamp(4 + knee * 17 + lift * 165, 0, 51);
        }
      }
    }
    const gesture = typeof state.gesture === 'string' ? state.gesture : 'idle';
    if (gesture === 'wave') { out.sr = -38; out.er = -42; }
    else if (gesture === 'point') { out.sr = -26; out.er = 6; }
    else if (gesture === 'celebrate') { out.sl = 35; out.sr = -35; }
    else if (gesture === 'thinking') { out.sr = -10; out.er = -35; }
    // Subtle character-specific gestures retarget to the existing eight
    // anatomical joints. No neck stretching or synthetic head/eye channels.
    else if (!moving && gesture === 'hair_play') { out.sr = -28; out.er = -48; }
    else if (!moving && gesture === 'hat_straighten') {
      out.sr = -43; out.er = -52; out.sl = 12;
    }
    else if (!moving && gesture === 'pendant_touch') {
      out.sr = -18; out.er = -38;
    }
    else if (!moving && gesture === 'weight_shift') {
      out.hl = -5; out.hr = 5; out.kl = 4;
    }
    else if (!moving && gesture === 'boot_tap') {
      out.hr = -7; out.kr = 13;
    }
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
  return Object.freeze({CHANNEL, KEYS, sanitizeGaze, selectState, poseFromState, startPublisher});
});
