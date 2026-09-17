const test = require('node:test');
const assert = require('node:assert/strict');
const {createHarness} = require('./helpers/painted-room-harness.cjs');
const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };

test('controller starts once; exposes a detached snapshot', () => {
  const h = createHarness();
  h.loadAtlas(); h.window.emit('pageshow'); h.window.emit('pageshow');
  assert.equal(h.stats.created, 1); assert.equal(h.frames.size, 1);
  const s = h.rig.snapshot(); s.motion.position.x = 999; s.pose.left.world.x = 999;
  assert.equal(h.snapshot().motion.position.x, .5);
  assert.notEqual(h.snapshot().pose.left.world.x, 999);
  h.rig.destroy();
});

test('replaced active journeys resolve false; newest arrives', async () => {
  const h = createHarness();
  const first = h.rig.moveTo('left'); h.advance(.6);
  const second = h.rig.moveTo('right');
  assert.equal(await first, false);
  h.advance(9);
  assert.equal(await second, true);
  assert.equal(h.snapshot().motion.position.x, .76);
  h.rig.destroy();
});

test('latest destination waits for loading; every superseded promise settles', async () => {
  const h = createHarness({loaded: false});
  const first = h.rig.moveTo('left'), second = h.rig.moveTo('right');
  assert.equal(await first, false); assert.equal(h.frames.size, 0);
  h.loadAtlas(); h.advance(9);
  assert.equal(await second, true); assert.equal(h.stats.created, 1);
  h.rig.destroy();
});

test('invalid coordinates do not cancel valid travel', async () => {
  const h = createHarness();
  const trip = h.rig.moveTo('right');
  for (const invalid of [null, {}, {x: NaN, depth: .2}, {x: .3, depth: Infinity}]) assert.equal(await h.rig.moveToPoint(invalid), false);
  h.advance(9); assert.equal(await trip, true); h.rig.destroy();
});

test('speech interrupts with a controlled stop then turns to viewer', async () => {
  const h = createHarness();
  const trip = h.rig.moveTo('safe_corner', {gait: 'run'}); h.advance(1);
  assert.ok(h.snapshot().motion.speed > .05);
  h.rig.setFaceViewer(true, 'speech');
  assert.equal(await trip, false);
  assert.equal(h.snapshot().motion.status, 'stopping');
  h.advance(4);
  const settled = h.snapshot();
  assert.equal(settled.motion.status, 'idle'); assert.ok(Math.abs(settled.motion.yaw) < .001);
  h.advance(20); assert.deepEqual(h.snapshot().motion.position, settled.motion.position);
  h.rig.destroy();
});

test('attention sources release independently and latest explicit destination waits', async () => {
  const h = createHarness();
  h.rig.setFaceViewer(true, 'input'); h.rig.setFaceViewer(true, 'speech');
  const first = h.rig.moveTo('left'), latest = h.rig.moveTo('right');
  assert.equal(await first, false);
  h.rig.setFaceViewer(false, 'input'); h.advance(3);
  assert.equal(h.snapshot().motion.position.x, .5);
  assert.equal(h.snapshot().faceViewer, true);
  h.rig.setFaceViewer(false, 'speech'); h.advance(9);
  assert.equal(await latest, true); h.rig.destroy();
});

test('preexisting DOM speaking state and later class changes hold attention', () => {
  const h = createHarness({classes: ['speaking', 'g-phone']});
  assert.equal(h.snapshot().faceViewer, true); assert.equal(h.snapshot().activity, 'phone');
  h.rig.setFaceViewer(true, 'input');
  h.element('zoeAvatar').classList.remove('speaking'); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, true);
  h.rig.setFaceViewer(false, 'input'); assert.equal(h.snapshot().faceViewer, false);
  h.rig.destroy();
});

test('hidden tab freezes clock and root; resume has no catch-up step', async () => {
  const h = createHarness(); const trip = h.rig.moveTo('right'); h.advance(.8);
  h.rig.setGesture('wave', 4000); h.advance(.2);
  const before = h.snapshot(); h.visibility(true); h.step(300);
  assert.equal(h.frames.size, 0); assert.deepEqual(h.snapshot(), before);
  h.visibility(false); assert.equal(h.frames.size, 1); h.step();
  assert.deepEqual(h.snapshot().motion.position, before.motion.position);
  assert.equal(h.snapshot().clock, before.clock);
  h.advance(9); assert.equal(await trip, true); h.rig.destroy();
});

test('manual pause and bfcache restore resume exactly one loop', async () => {
  const h = createHarness(); const trip = h.rig.moveTo('right'); h.advance(.5);
  h.rig.setPaused(true); const before = h.snapshot().motion.position; h.step(40);
  assert.equal(h.frames.size, 0); assert.deepEqual(h.snapshot().motion.position, before);
  h.window.emit('pagehide', {persisted: true}); h.window.emit('pageshow');
  assert.equal(h.frames.size, 0); h.rig.setPaused(false); assert.equal(h.frames.size, 1);
  h.window.emit('pagehide', {persisted: true}); h.step(90); h.window.emit('pageshow'); h.window.emit('pageshow');
  assert.equal(h.frames.size, 1); h.step(); assert.deepEqual(h.snapshot().motion.position, before);
  h.advance(9); assert.equal(await trip, true); h.rig.destroy();
});

test('reduced motion cancels journey, parks gesture and feet, no silent restart', async () => {
  const h = createHarness(); const trip = h.rig.moveTo('right'); h.rig.setGesture('wave', 4000); h.advance(.6);
  h.reduced(true); assert.equal(await trip, false); assert.equal(h.frames.size, 0);
  assert.deepEqual(h.snapshot().gestureOffset, {armSwing: 0, headTilt: 0, bob: 0});
  assert.equal(h.getDraw().pose.left.lift, 0); assert.equal(h.getDraw().pose.right.lift, 0);
  assert.equal(await h.rig.moveTo('left'), false);
  const before = h.snapshot().motion.position; h.reduced(false); h.advance(2);
  assert.deepEqual(h.snapshot().motion.position, before);
  assert.equal(h.snapshot().gesture, 'idle');
  assert.equal(h.snapshot().gestureOffset.armSwing, 0); h.rig.destroy();
});

test('initial reduced motion has no animation loop or gesture displacement', () => {
  const h = createHarness({reduced: true, classes: ['g-wave']});
  h.rig.setFaceViewer(true); assert.equal(h.frames.size, 0);
  assert.equal(h.getDraw().pose.armSwing, 0); h.rig.destroy();
});

test('gesture transitions blend and unrelated class changes do not renew duration', () => {
  const h = createHarness(); h.step();
  h.element('zoeAvatar').classList.add('g-wave'); h.rig.setGesture('wave', 400);
  h.step(); const first = Math.abs(h.snapshot().gestureOffset.armSwing);
  assert.ok(first > 0 && first < .15);
  h.advance(.25); h.element('zoeAvatar').classList.add('unrelated'); h.flushMutations();
  h.advance(.25); assert.equal(h.snapshot().gesture, 'idle');
  h.advance(1); assert.ok(Math.abs(h.snapshot().gestureOffset.armSwing) < .001); h.rig.destroy();
});

test('late atlas error starts legacy fallback once and settles queued journey', async () => {
  const h = createHarness({loaded: false}); const trip = h.rig.moveTo('right');
  assert.equal(h.stats.legacy, 0);
  h.atlas.emit('error'); h.atlas.emit('error'); h.loadAtlas(); h.window.ZoeStartLegacyRig();
  assert.equal(await trip, false); assert.equal(h.stats.legacy, 1); assert.equal(h.stats.created, 0);
  assert.equal(h.snapshot().phase, 'failed'); assert.equal(h.window.ZoeIntegratedRigActive, false);
  assert.equal(h.frames.size, 0); assert.equal(h.element('zoeAvatar').dataset.rig, 'static-fallback');
});

test('already broken atlas and timeout cannot leave a claimed dead renderer', () => {
  for (const options of [{broken: true}, {loaded: false}]) {
    const h = createHarness(options); h.step(11); h.loadAtlas();
    assert.equal(h.snapshot().ready, false); assert.equal(h.stats.legacy, 1); assert.equal(h.frames.size, 0);
  }
});

test('initialization and runtime draw failures clean up then start fallback', async () => {
  for (const options of [{failCreate: true}, {failResize: true}, {failDrawAt: 1}, {failDrawAt: 3}]) {
    const h = createHarness(options); const trip = h.rig.moveTo('right'); h.advance(.2);
    assert.equal(await trip, false); assert.equal(h.snapshot().ready, false);
    assert.equal(h.stats.legacy, 1); assert.equal(h.frames.size, 0); assert.equal(h.observers.size, 0);
    assert.equal(h.element('zoeAvatar').classList.contains('integrated-rig-ready'), false);
  }
});

test('final page exit disposes once, resolves journeys and rejects later commands', async () => {
  const h = createHarness(); const trip = h.rig.moveTo('right'); h.advance(.2);
  h.window.emit('pagehide', {persisted: false}); h.rig.destroy(); h.window.emit('pageshow');
  assert.equal(await trip, false); assert.equal(await h.rig.moveTo('left'), false);
  assert.equal(h.snapshot().phase, 'disposed'); assert.equal(h.stats.destroyed, 1);
  assert.equal(h.frames.size, 0); assert.equal(h.observers.size, 0); assert.equal(h.window.ZoeIntegratedRigActive, false);
});

test('hit target follows the renderer projection in room and compact layouts', () => {
  for (const [width, height] of [[1000, 640], [390, 500], [190, 360]]) {
    const h = createHarness({width, height});
    const layout = h.getDraw().settings.layout;
    const expected = layout.bodyHeight * layout.fit;
    assert.ok(Math.abs(parseFloat(h.element('zoeAvatar').properties['--zoe-hit-height']) - expected) < .001);
    assert.equal(h.snapshot().presence.mode, width < 280 ? 'compact' : 'room');
    h.rig.destroy();
  }
});

test('actual app uses loading queue rather than a competing CSS trip', async () => {
  const h = createHarness({app: true, loaded: false}); await flush();
  assert.ok(h.snapshot().pendingDestination);
  assert.equal(h.element('zoeAvatar').properties['--x'], undefined);
  h.loadAtlas(); h.advance(.5); await flush(); assert.equal(h.snapshot().ready, true); h.rig.destroy();
});

test('actual app ignores stale journey completion and old event responses', async () => {
  const h = createHarness({app: true}); await flush();
  h.evaluate("walkTo('left')"); await flush(); h.advance(.3);
  const oldRequest = h.requests.filter(r => r.url === '/api/avatar/event').at(-1);
  h.evaluate("walkTo('right')"); await flush();
  oldRequest.resolve({avatar: {state: 'idle', anchor: 'left'}}); await flush();
  assert.equal(h.element('anchorState').textContent, 'right');
  assert.equal(h.element('avatarState').textContent, 'moving');
  h.advance(9); await flush(); assert.equal(h.element('avatarState').textContent, 'idle'); h.rig.destroy();
});

test('actual app preserves research phone across partial local state and gestures', async () => {
  const h = createHarness({app: true}); await flush();
  h.evaluate("setStatus({prop:'smartphone'}); gesture('thinking', 400, false)"); h.flushMutations();
  h.advance(1); await flush();
  assert.equal(h.snapshot().activity, 'phone'); assert.equal(h.element('zoeAvatar').classList.contains('g-phone'), true);
  h.evaluate("setStatus({prop:'none', gesture:'idle'})"); h.flushMutations();
  assert.equal(h.snapshot().activity, 'none'); h.rig.destroy();
});

test('actual app speech replacement ignores stale end; input blur does not release speech', async () => {
  const h = createHarness({app: true}); await flush();
  h.element('chatInput').focus(); h.evaluate("speak('first')");
  const first = h.utterances[0]; first.onstart(); h.flushMutations();
  h.evaluate("walkTo('right')"); await flush();
  h.evaluate("speak('second')"); const second = h.utterances[1];
  first.onend(); h.element('chatInput').blur(); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, true); assert.ok(h.snapshot().pendingDestination);
  second.onstart(); h.flushMutations(); second.onend(); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, false); h.advance(9); await flush();
  assert.equal(h.snapshot().motion.position.x, .76); h.rig.destroy();
});

test('native audio cancellation releases only speech attention', async () => {
  const h = createHarness({app: true}); await flush();
  h.element('chatInput').focus(); h.evaluate("speak('hello')"); h.utterances[0].onstart(); h.flushMutations();
  h.window.emit('zoevoice:cancel'); h.flushMutations();
  assert.equal(h.element('zoeAvatar').classList.contains('speaking'), false);
  assert.equal(h.snapshot().faceViewer, true); h.element('chatInput').blur(); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, false); h.rig.destroy();
});

test('pending chat holds attention through blur and hands it to queued speech', async () => {
  const h = createHarness({app: true}); await flush();
  h.element('chatInput').focus(); h.evaluate("sendMessage('hello')"); h.element('chatInput').blur();
  h.advance(2); assert.equal(h.snapshot().faceViewer, true);
  h.requests.find(r => r.url === '/api/chat').resolve({message: 'Hello there'}); await flush(); h.flushMutations();
  assert.deepEqual(h.snapshot().attentionSources, ['speech']);
  h.utterances[0].onend(); h.flushMutations(); assert.equal(h.snapshot().faceViewer, false); h.rig.destroy();
});

test('microphone holds attention beyond gesture timer, until actual recognition ends', async () => {
  const h = createHarness({app: true}); await flush();
  h.window.recognition.onstart(); h.advance(6); await flush();
  assert.equal(h.snapshot().faceViewer, true);
  h.window.recognition.onend(); h.flushMutations(); assert.equal(h.snapshot().faceViewer, false); h.rig.destroy();
});

test('pointer cancellation cannot accidentally initiate a journey on release', async () => {
  const h = createHarness({app: true}); await flush(); h.advance(.5); await flush();
  const avatar = h.element('zoeAvatar');
  avatar.emit('pointerdown', {pointerId: 1}); avatar.emit('pointercancel');
  avatar.emit('pointerup', {pointerId: 1, clientX: 800, clientY: 450}); await flush();
  assert.equal(h.snapshot().pendingDestination, null); h.rig.destroy();
});

test('pause button freezes the controller and exposes its pressed state', async () => {
  const h = createHarness({app: true}); await flush();
  h.evaluate("walkTo('right')"); await flush(); h.advance(.6);
  const before = h.snapshot().motion.position, button = h.element('pauseMotionBtn');
  button.emit('click'); h.advance(4);
  assert.equal(h.snapshot().paused, true); assert.equal(button.properties['aria-pressed'], 'true');
  assert.deepEqual(h.snapshot().motion.position, before); assert.equal(h.frames.size, 0);
  button.emit('click'); h.advance(9); await flush();
  assert.equal(h.snapshot().paused, false); assert.equal(button.properties['aria-pressed'], 'false');
  assert.equal(h.snapshot().motion.position.x, .76); h.rig.destroy();
});

test('late initial state response cannot rewind a new user destination', async () => {
  const h = createHarness({app: true}); await flush();
  h.evaluate("walkTo('right')"); await flush();
  h.requests.find(r => r.url === '/api/state').resolve({avatar: {anchor: 'center', state: 'idle'}});
  await flush();
  assert.equal(h.element('anchorState').textContent, 'right');
  assert.equal(h.element('avatarState').textContent, 'moving'); h.rig.destroy();
});

test('a tap or small pointer jitter does not initiate travel', async () => {
  const h = createHarness({app: true}); await flush(); h.advance(.5); await flush();
  const avatar = h.element('zoeAvatar');
  avatar.emit('pointerdown', {pointerId: 1, clientX: 500, clientY: 340});
  avatar.emit('pointermove', {pointerId: 1, clientX: 502, clientY: 341});
  avatar.emit('pointerup', {pointerId: 1, clientX: 502, clientY: 341}); await flush();
  assert.equal(h.snapshot().pendingDestination, null); assert.equal(h.snapshot().motion.position.depth, .1);
  h.rig.destroy();
});

test('drag preserves grab offset; horizontal release does not change room depth', async () => {
  const h = createHarness({app: true}); await flush(); h.advance(.5); await flush();
  const avatar = h.element('zoeAvatar');
  avatar.emit('pointerdown', {pointerId: 1, clientX: 500, clientY: 340});
  avatar.emit('pointermove', {pointerId: 1, clientX: 650, clientY: 340}); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, true);
  avatar.emit('pointerup', {pointerId: 1, clientX: 650, clientY: 340}); await flush(); h.flushMutations();
  assert.equal(h.snapshot().faceViewer, false);
  assert.ok(Math.abs(h.snapshot().pendingDestination.depth - .1) < 1e-8);
  assert.ok(h.snapshot().pendingDestination.x > .5);
  h.advance(9); await flush(); assert.ok(Math.abs(h.snapshot().motion.position.depth - .1) < 1e-8);
  h.rig.destroy();
});
