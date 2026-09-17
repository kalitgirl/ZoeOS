// Directional blend checks exercise the delivered renderer math. The recording
// canvas below verifies renderer wiring, not pixels, likeness or browser output.
const test = require('node:test');
const assert = require('node:assert/strict');
const {createFacingBlend, createRenderer, viewForYaw} = require('../zoeos_ui/web/character-renderer.js');

function normalized(state) {
  const weights = Object.values(state.weights);
  assert.ok(weights.every(value => Number.isFinite(value) && value >= 0 && value <= 1));
  assert.ok(Math.abs(weights.reduce((sum, value) => sum + value, 0) - 1) < 1e-12);
}

test('an interrupted turn retains the visible mixture before easing into the new direction', () => {
  const facing = createFacingBlend();
  facing.update(0, 0);
  const halfway = facing.update(Math.PI / 2, .04);
  assert.ok(halfway.weights.front > .2 && halfway.weights.right > .2);
  const retargeted = facing.update(Math.PI, .04);
  assert.deepEqual(retargeted.weights, halfway.weights, 'retargeting must not replace the currently visible artwork');
  assert.equal(retargeted.target, 'back');
  const next = facing.update(Math.PI, .05);
  assert.ok(next.weights.back > 0 && next.weights.front > 0 && next.weights.right > 0);
  normalized(next);
  // Snapshots cannot be used to mutate an in-progress transition.
  next.weights.back = -100;
  normalized(facing.snapshot());
});

test('small heading corrections cannot chatter across front/side and back/side boundaries', () => {
  for (const sign of [-1, 1]) {
    const side = sign < 0 ? 'left' : 'right';
    let view = 'front';
    for (const angle of [.67, .70, .66, .72, .68]) {
      view = viewForYaw(angle * sign, view);
      assert.equal(view, 'front');
    }
    view = viewForYaw(.80 * sign, view);
    assert.equal(view, side);
    for (const angle of [.69, .64, .70, .61]) assert.equal(viewForYaw(angle * sign, view), side);
    assert.equal(viewForYaw(.58 * sign, view), 'front');
    view = viewForYaw(2.6 * sign, side);
    assert.equal(view, 'back');
    for (const angle of [2.45, 2.48, 2.40]) assert.equal(viewForYaw(angle * sign, view), 'back');
    assert.equal(viewForYaw(2.35 * sign, view), side);
  }
});

test('crossing the wrapped rear heading retains the back view', () => {
  const facing = createFacingBlend();
  for (let i = 0; i < 30; i++) {
    const yaw = i % 2 ? -Math.PI + .015 : Math.PI - .015;
    const state = facing.update(yaw, i / 60);
    assert.equal(state.target, 'back');
    assert.equal(state.weights.back, 1);
    normalized(state);
  }
});

test('turn blend is equivalent at 30, 60 and 120 Hz', () => {
  const results = [30, 60, 120].map(hz => {
    const facing = createFacingBlend();
    facing.update(0, 0);
    for (let frame = 1; frame <= hz / 5; frame++) facing.update(Math.PI / 2, frame / hz);
    return facing.snapshot();
  });
  for (const result of results) {
    normalized(result);
    assert.ok(result.weights.right > .97);
    assert.ok(Math.abs(result.weights.right - results[0].weights.right) < 1e-12);
  }
});

test('unchanged simulation time freezes a turn and a long gap cannot skip directly to its end', () => {
  const facing = createFacingBlend();
  facing.update(0, 0);
  const held = facing.update(Math.PI / 2, .025);
  for (let frame = 0; frame < 20; frame++) assert.deepEqual(facing.update(Math.PI / 2, .025), held);
  const resumed = facing.update(Math.PI / 2, 300);
  assert.ok(resumed.weights.front > .01, 'cap elapsed catch-up after a suspended clock');
  normalized(resumed);
});

test('reduced motion snaps to a single direction and cannot replay an old turn', () => {
  const facing = createFacingBlend();
  facing.update(0, 0);
  facing.update(Math.PI / 2, .04);
  const parked = facing.update(Math.PI, .04, {immediate: true});
  assert.deepEqual(parked.weights, {back: 1, left: 0, right: 0, front: 0});
  assert.deepEqual(facing.update(Math.PI, .1).weights, parked.weights);
});

function recordingCanvas(width = 1, height = 1) {
  const canvas = {width, height};
  const stack = [];
  const context = {
    globalAlpha: 1,
    save() { stack.push(this.globalAlpha); },
    restore() { this.globalAlpha = stack.pop(); },
    getImageData(_x, _y, w, h) { return {data: new Uint8ClampedArray(w * h * 4)}; },
  };
  for (const name of ['drawImage', 'putImageData', 'clearRect', 'beginPath', 'moveTo',
    'lineTo', 'closePath', 'clip', 'transform', 'setTransform', 'translate', 'scale',
    'ellipse', 'fill', 'rotate', 'fillRect']) context[name] = () => {};
  canvas.getContext = () => context;
  return canvas;
}

test('renderer preserves an interrupted blend through a resize and obeys reduced motion', () => {
  const renderer = createRenderer({canvas: recordingCanvas(),
    atlas: {naturalWidth: 1536, naturalHeight: 1024}, makeCanvas: recordingCanvas});
  const motion = {position: {x: .5, depth: .3}, yaw: 0};
  renderer.draw(motion, {}, {time: 0});
  motion.yaw = Math.PI / 2;
  renderer.draw(motion, {}, {time: .04});
  const before = renderer.snapshot();
  assert.ok(before.facing.front > 0 && before.facing.right > 0);
  renderer.resize(390, 844, 2);
  motion.yaw = Math.PI;
  renderer.draw(motion, {}, {time: .04});
  assert.deepEqual(renderer.snapshot().facing, before.facing);
  assert.equal(renderer.snapshot().view, 'back');
  renderer.draw(motion, {}, {time: .04, reducedMotion: true});
  assert.deepEqual(renderer.snapshot().facing, {back: 1, left: 0, right: 0, front: 0});
  renderer.destroy();
});
