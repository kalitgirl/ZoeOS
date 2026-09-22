const test = require('node:test');
const assert = require('node:assert/strict');
const {createHarness} = require('./helpers/painted-room-harness.cjs');

test('fallback pause and cached-page suspension reach the legacy renderer independently', () => {
  const h = createHarness({broken: true});
  const calls = [];
  h.window.ZoeMeshRig = {
    setPaused: value => calls.push(['paused', value]),
    setSuspended: value => calls.push(['suspended', value]),
    destroy() {},
  };
  const avatar = h.element('zoeAvatar');
  h.rig.setPaused(true);
  assert.equal(h.snapshot().paused, true);
  assert.equal(avatar.classList.contains('motion-paused'), true);
  assert.deepEqual(calls.slice(-2), [['paused', true], ['suspended', false]]);
  h.window.emit('pagehide', {persisted: true});
  assert.equal(h.snapshot().suspended, true);
  assert.deepEqual(calls.slice(-2), [['paused', true], ['suspended', true]]);
  h.window.emit('pageshow');
  assert.deepEqual(calls.slice(-2), [['paused', true], ['suspended', false]]);
  assert.equal(avatar.classList.contains('motion-paused'), true, 'pageshow cannot clear manual pause');
  h.rig.setPaused(false);
  assert.equal(avatar.classList.contains('motion-paused'), false);
  assert.equal(h.element('zoePresence').hidden, false);
  assert.equal(h.frames.size, 0, 'fallback never restarts the painted loop');
  h.rig.destroy();
});

test('hidden fallback freezes CSS and removes its visibility listener at final teardown', () => {
  const h = createHarness({broken: true}), avatar = h.element('zoeAvatar');
  h.visibility(true);
  assert.equal(avatar.classList.contains('motion-paused'), true);
  h.visibility(false);
  assert.equal(avatar.classList.contains('motion-paused'), false);
  h.rig.setPaused(true); h.visibility(true); h.visibility(false);
  assert.equal(avatar.classList.contains('motion-paused'), true);
  h.rig.destroy();
  assert.equal(h.document.listeners.get('visibilitychange')?.size || 0, 0);
  assert.equal(avatar.classList.contains('motion-paused'), false);
  h.visibility(true); h.rig.setPaused(false);
  assert.equal(h.snapshot().phase, 'disposed');
  assert.equal(avatar.classList.contains('motion-paused'), false);
});

test('failure during a paused loading state retains the pause in fallback presence', () => {
  const h = createHarness({loaded: false});
  h.rig.setPaused(true);
  h.atlas.emit('error');
  assert.equal(h.snapshot().phase, 'failed');
  assert.equal(h.snapshot().paused, true);
  assert.equal(h.element('zoeAvatar').classList.contains('motion-paused'), true);
  assert.equal(h.element('zoePresence').hidden, false);
  h.rig.destroy();
});
