/* ZoeCharacterMotionPolicy: validated, bounded personality hints for existing gait.
 * Does not create a second motion controller, read private history or mutate DNA.
 */
(function(root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZoeCharacterMotionPolicy = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const GAITS = new Set(['stroll','walk','brisk','tiptoe','run','skip']);
  const FIDGETS = Object.freeze({
    hair_tuck: 'hair_play', hat_straighten: 'hat_straighten',
    pendant_touch: 'pendant_touch', weight_shift: 'weight_shift',
    boot_tap: 'boot_tap',
  });
  const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
  function finite(x, lo, hi) {
    return typeof x === 'number' && Number.isFinite(x) && x >= lo && x <= hi;
  }
  function normalize(hints) {
    if (!hints || typeof hints !== 'object' || Array.isArray(hints)
      || hints.identity_id !== 'zoe-canonical-adult-v1') return null;
    const gait = GAITS.has(hints.preferred_gait) ? hints.preferred_gait : null;
    const pace = finite(hints.pace_bias, .65, 1.35) ? hints.pace_bias : null;
    const weights = {};
    const incoming = hints.signature_fidget_weights;
    if (incoming && typeof incoming === 'object' && !Array.isArray(incoming)) {
      for (const key of Object.keys(FIDGETS)) {
        if (finite(incoming[key], 0, 1)) weights[key] = incoming[key];
      }
    }
    return Object.freeze({
      gait, pace, weights: Object.freeze(weights),
      reducedMotion: hints.reduced_motion === true,
    });
  }
  function selectGait(hints, fallback, options = {}) {
    const validFallback = GAITS.has(fallback) ? fallback : 'walk';
    if (options.explicit || options.paused || options.attending ||
        options.compact || options.reducedMotion) return validFallback;
    const h = normalize(hints);
    if (!h || h.reducedMotion || !h.gait) return validFallback;
    if (h.gait === 'skip' && options.energy < .65) return 'walk';
    if (h.gait === 'run' && options.energy < .78) return 'brisk';
    return h.gait;
  }
  function selectPace(hints, fallback) {
    const h = normalize(hints);
    return h && h.pace !== null ? h.pace : fallback;
  }
  // Stable, deterministic weighted selection; no spontaneous movement.
  // The host decides when an idle fidget is appropriate and supplies a seed.
  function selectFidget(hints, seed, options = {}) {
    if (options.paused || options.attending || options.compact ||
        options.reducedMotion || !finite(seed, 0, 1)) return null;
    const h = normalize(hints);
    if (!h || h.reducedMotion) return null;
    const candidates = Object.keys(FIDGETS)
      .filter(key => h.weights[key] > 0);
    const total = candidates.reduce((sum, key) => sum + h.weights[key], 0);
    if (!total) return null;
    let cursor = seed * total;
    for (const key of candidates) {
      cursor -= h.weights[key];
      if (cursor <= 0) return FIDGETS[key];
    }
    return FIDGETS[candidates[candidates.length - 1]];
  }
  return Object.freeze({normalize, selectGait, selectPace, selectFidget});
});
