const test = require('node:test');
const assert = require('node:assert/strict');
const policy = require('../zoeos_ui/web/character-motion-policy.js');
const hints = {
 identity_id: 'zoe-canonical-adult-v1', preferred_gait: 'skip',
 pace_bias: 1.08, reduced_motion: false,
 signature_fidget_weights: {
   hair_tuck: .8, hat_straighten: .2, pendant_touch: .4,
   weight_shift: .7, boot_tap: .6,
 }
};
test('validates character identity and rejects malformed hint values', () => {
 assert.equal(policy.normalize({...hints, identity_id: 'other'}), null);
 assert.equal(policy.normalize({...hints, pace_bias: Infinity}).pace, null);
 assert.equal(policy.normalize({...hints, preferred_gait: 'teleport'}).gait, null);
 assert.equal(policy.normalize({...hints, signature_fidget_weights: {boot_tap: -1}}).weights.boot_tap, undefined);
});
test('gait preferences preserve explicit user intent and accessibility', () => {
 assert.equal(policy.selectGait(hints, 'walk', {energy:.9}), 'skip');
 assert.equal(policy.selectGait(hints, 'run', {energy:.9, explicit:true}), 'run');
 assert.equal(policy.selectGait(hints, 'walk', {energy:.9, reducedMotion:true}), 'walk');
 assert.equal(policy.selectGait(hints, 'walk', {energy:.4}), 'walk');
 assert.equal(policy.selectGait({...hints, reduced_motion:true}, 'walk', {energy:.9}), 'walk');
 assert.equal(policy.selectGait(hints, 'walk', {energy:.9, attending:true}), 'walk');
});
test('fidgets are deterministic and only run when the host permits them', () => {
 assert.equal(policy.selectFidget(hints, 0), 'hair_play');
 assert.equal(policy.selectFidget(hints, 0), policy.selectFidget(hints, 0));
 assert.equal(policy.selectFidget(hints, .5, {paused:true}), null);
 assert.equal(policy.selectFidget(hints, .5, {compact:true}), null);
 assert.equal(policy.selectFidget(hints, .5, {reducedMotion:true}), null);
 assert.equal(policy.selectFidget(hints, NaN), null);
 assert.equal(policy.selectFidget(null, .5), null);
});
test('pace is bounded and falls back safely', () => {
 assert.equal(policy.selectPace(hints, .9), 1.08);
 assert.equal(policy.selectPace({...hints, pace_bias: 9}, .9), .9);
});
