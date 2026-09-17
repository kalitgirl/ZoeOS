const test = require('node:test');
const assert = require('node:assert/strict');
const navigation = require('../zoeos_ui/web/room-navigation.js');
global.ZoeRoomNavigation = navigation;
const roomMotion = require('../zoeos_ui/web/room-motion.js');
const gaitPose = require('../zoeos_ui/web/gait-pose.js');
const renderer = require('../zoeos_ui/web/character-renderer.js');

function journey(hz, gait = 'walk') {
  const motion = roomMotion.createMotion({position: {x: .22, depth: .12}});
  const gaitEngine = gaitPose.createGait();
  assert.equal(motion.moveTo({id: 1, destination: {x: .78, depth: .68, gait, pace: 1}}), true);
  let state = motion.snapshot();
  let pose = gaitEngine.reset(state.position);
  let frames = 0;
  while (state.status !== 'idle' && frames < hz * 20) {
    state = motion.update(1 / hz, {});
    pose = gaitEngine.update(1 / hz, state, {energy: .75, stress: .15});
    frames += 1;
  }
  return {state, pose, frames};
}

test('all integrated locomotion styles arrive', () => {
  for (const gait of ['stroll', 'walk', 'brisk', 'tiptoe', 'run', 'skip']) {
    const result = journey(60, gait);
    assert.equal(result.state.status, 'idle', gait);
    assert.ok(Math.abs(result.state.position.x - .78) < 1e-8, gait);
    assert.ok(Math.abs(result.state.position.depth - .68) < 1e-8, gait);
  }
});

test('arrival is stable at 30, 60 and 120 Hz', () => {
  const samples = [30, 60, 120].map(hz => journey(hz));
  for (const sample of samples) assert.equal(sample.state.status, 'idle');
  assert.ok(Math.max(...samples.map(sample => sample.frames / [30, 60, 120][samples.indexOf(sample)])) < 10);
});

test('viewer attention turns in place without moving the root', () => {
  const motion = roomMotion.createMotion({position: {x: .5, depth: .3}});
  motion.moveTo({id: 8, destination: {x: .7, depth: .3, gait: 'walk'}});
  for (let i = 0; i < 240; i += 1) motion.update(1 / 60, {});
  assert.equal(motion.snapshot().status, 'idle');
  assert.ok(Math.abs(motion.snapshot().yaw) > 1, 'must start facing away from viewer');
  const before = motion.snapshot().position;
  for (let i = 0; i < 180; i += 1) motion.update(1 / 60, {faceViewer: true});
  const after = motion.snapshot();
  assert.deepEqual(after.position, before);
  assert.ok(Math.abs(after.yaw) < 1e-8);
});

test('renderer exposes directional full-body capability', () => {
  assert.equal(renderer.viewForYaw(0), 'front');
  assert.equal(renderer.viewForYaw(Math.PI / 2), 'right');
  assert.equal(renderer.viewForYaw(-Math.PI / 2), 'left');
  assert.equal(renderer.viewForYaw(Math.PI), 'back');
});
