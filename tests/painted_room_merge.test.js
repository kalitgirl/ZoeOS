// Integration with the presence/locomotion APIs in source export a89adef.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHarness} = require('./helpers/painted-room-harness.cjs');

test('live shell omits manual pause and move-aside controls and handlers', () => {
  const web = path.join(__dirname, '../zoeos_ui/web');
  for (const file of ['index.html', 'app.js', 'styles.css', 'integrated-rig.js', 'presence-layout.js']) {
    const source = fs.readFileSync(path.join(web, file), 'utf8');
    assert.doesNotMatch(source, /pauseMotionBtn|zoeCompactPauseBtn|zoeSideBtn|zoePresenceControls|zoe-presence-controls|zoe-controls-|moveAside|toggleMotionPause/, file);
  }
});

test('legacy status guard observes painted travel without competing animation callbacks', () => {
  const h = createHarness({app:true, rigStatus:true});
  h.rig.moveTo('right'); h.advance(1);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), true);
  assert.equal(h.element('zoeAvatar').dataset.locomotion, 'moving');
  assert.equal(h.element('zoeAvatar').classList.contains('walking'), true);
  assert.deepEqual([...h.window.ZoeLocomotionState.activeProperties()], []);
  assert.equal(h.frames.size, 1);
  // Unrelated CSS transition notifications must not own the painted gait.
  h.element('zoeAvatar').emit('transitionrun', {propertyName:'left'});
  h.element('zoeAvatar').emit('transitioncancel', {propertyName:'left'});
  h.advance(.25);
  assert.equal(h.frames.size, 1);
  h.rig.setPaused(true); h.flushMutations();
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  assert.equal(h.element('zoeAvatar').dataset.locomotion, 'idle');
  assert.equal(h.frames.size, 0);
  h.rig.setPaused(false); h.advance(.2);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), true);
  h.visibility(true);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  h.rig.destroy();
});

test('presence API and resize preserve the paused destination across workspaces', async () => {
  const h = createHarness({app:true, rigStatus:true});
  const trip = h.rig.moveTo('right', {gait:'skip'}); h.advance(.6);
  h.rig.setPaused(true);
  const before = h.snapshot();
  h.window.ZoePresence.apply('projects'); h.flushMutations();
  assert.equal(h.snapshot().presence.reason, 'workspace');
  assert.equal(h.snapshot().presence.mode, 'compact');
  for (let i = 0; i < 8; i++) h.window.emit('resize');
  assert.deepEqual(h.snapshot().pendingDestination, before.pendingDestination);
  assert.deepEqual(h.snapshot().motion.position, before.motion.position);
  assert.equal(h.snapshot().paused, true);
  assert.equal(h.frames.size, 0);
  h.window.ZoePresence.apply('home'); h.flushMutations();
  assert.equal(h.snapshot().presence.mode, 'room');
  h.rig.setPaused(false); h.advance(14);
  assert.equal(await trip, true);
  assert.equal(h.stats.created, 1);
  h.rig.destroy();
});

test('docking and reduced motion report idle through the existing locomotion API', () => {
  const h = createHarness({app:true, rigStatus:true});
  h.rig.moveTo('left'); h.advance(.4);
  h.window.ZoePresence.apply('tools'); h.flushMutations();
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  assert.equal(h.element('zoeAvatar').dataset.locomotion, 'idle');
  h.window.ZoePresence.apply('home'); h.advance(.3);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), true);
  h.reduced(true);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  assert.equal(h.frames.size, 0); h.rig.destroy();
});

test('app journey completion cannot restart walking during a paused interaction stop', async () => {
  const h = createHarness({app:true, rigStatus:true});
  h.evaluate("walkTo('right', false)");
  for (let i = 0; i < 8; i++) await Promise.resolve();
  h.advance(.4);
  h.rig.setFaceViewer(true, 'test-user');
  h.rig.setPaused(true);
  for (let i = 0; i < 8; i++) await Promise.resolve();
  h.flushMutations();
  assert.equal(h.element('zoeAvatar').classList.contains('walking'), false);
  assert.equal(h.element('zoeAvatar').dataset.locomotion, 'idle');
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  assert.equal(h.frames.size, 0); h.rig.destroy();
});

test('modal observer moves the painted host away once without changing the journey', () => {
  const h = createHarness({app:true, rigStatus:true});
  h.window.ZoePresence.apply('memory'); h.flushMutations();
  const trip = h.rig.moveTo('left');
  const destination = h.snapshot().pendingDestination;
  const initial = h.snapshot().presence.frame;
  const modal = h.element('testModal');
  modal.rect = {left:initial.left-20,top:initial.top-20,width:initial.width+40,height:initial.height+100};
  const query = h.document.querySelector;
  h.document.querySelector = selector => selector.startsWith('[role=dialog]') ? modal : query(selector);
  h.document.body.classList.add('modal-open'); h.flushMutations();
  assert.ok(h.snapshot().presence.frame.left < initial.left);
  const left = h.snapshot().presence.frame.left, draws = h.stats.drawn;
  for (let i = 0; i < 20; i++) h.window.ZoePresence.avoid(modal, 18);
  assert.equal(h.snapshot().presence.frame.left, left);
  assert.equal(h.stats.drawn, draws);
  assert.deepEqual(h.snapshot().pendingDestination, destination);
  assert.equal(h.stats.created, 1); assert.equal(h.frames.size, 1);
  h.rig.destroy(); return trip.then(arrived => assert.equal(arrived, false));
});

test('overlays covering both sides and invalid bounds cannot cause docking oscillation', () => {
  const h = createHarness({app:true, rigStatus:true});
  h.window.ZoePresence.apply('settings'); h.flushMutations();
  const frame = h.snapshot().presence.frame, draws = h.stats.drawn;
  for (const box of [null, {left:NaN,top:0,width:200,height:200}, {left:0,top:0,width:1200,height:900}]) {
    for (let i = 0; i < 10; i++) assert.equal(h.rig.avoidRect(box), false);
  }
  assert.deepEqual(h.snapshot().presence.frame, frame);
  assert.equal(h.stats.drawn, draws); h.rig.destroy();
});

test('legacy transition guard resumes ownership after painted startup fails', () => {
  const h = createHarness({loaded:false, rigStatus:true});
  h.atlas.emit('error'); h.flushMutations();
  assert.equal(h.snapshot().phase, 'failed');
  const avatar = h.element('zoeAvatar');
  avatar.emit('transitionrun', {propertyName:'left'}); h.flushMutations();
  assert.equal(h.window.ZoeLocomotionState.isMoving(), true);
  avatar.classList.remove('walking'); h.flushMutations();
  assert.equal(avatar.classList.contains('walking'), true);
  avatar.emit('transitionend', {propertyName:'left'}); h.advance(.1);
  assert.equal(h.window.ZoeLocomotionState.isMoving(), false);
  assert.equal(avatar.classList.contains('walking'), false);
});

test('merged shell loads ZoeCode and voice attachments with the painted dependencies', () => {
  const html = fs.readFileSync(path.resolve(__dirname, '../zoeos_ui/web/index.html'), 'utf8');
  const scripts = [...html.matchAll(/<script src="([^"]+)"/g)].map(match => match[1]);
  const ordered = ['voice-output', 'zoecode', 'room-navigation', 'room-motion', 'gait-pose',
    'character-renderer', 'presence-layout', 'integrated-rig', 'app', 'voice-attachments', 'rig', 'rig-status', 'cognitive-status'];
  let previous = -1;
  for (const name of ordered) {
    const script = `/web/${name}.js`, index = scripts.indexOf(script);
    assert.equal(scripts.filter(value => value === script).length, 1, script);
    assert.ok(index > previous, script); previous = index;
  }
  for (const id of ['zoecodePanel', 'attachBtn', 'chatAttachmentInput', 'zoePresence']) assert.ok(html.includes(`id="${id}"`));
});
