const test = require('node:test');
const assert = require('node:assert/strict');
const {createHarness} = require('./helpers/painted-room-harness.cjs');

const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };

function assertVisibleFallback(h) {
  const avatar = h.element('zoeAvatar');
  assert.equal(h.snapshot().phase, 'failed');
  assert.equal(h.snapshot().ready, false);
  assert.ok(avatar.parentNode === h.element('zoePresence'), 'fallback remains in the viewport host');
  assert.equal(h.element('zoePresence').hidden, false);
  assert.equal(avatar.classList.contains('integrated-rig-ready'), false);
  assert.equal(avatar.dataset.rig, 'static-fallback');
  assert.equal(h.frames.size, 0, 'a static fallback does not run the painted animation loop');
}

function fallbackBounds(h) {
  const properties = h.element('zoeAvatar').properties;
  const value = name => {
    const raw = properties[`--zoe-fallback-${name}`];
    assert.match(raw || '', /^-?[\d.]+px$/, `${name} is pinned in viewport pixels`);
    return parseFloat(raw);
  };
  const x = value('x'), y = value('y'), width = value('width'), height = value('height');
  assert.ok(width > 0 && height > 0);
  return {left: x - width / 2, right: x + width / 2, top: y - height, bottom: y, width, height};
}

function assertSafeBounds(h) {
  const box = fallbackBounds(h), {safe, frame} = h.snapshot().presence;
  assert.equal(h.snapshot().presence.mode, 'compact');
  assert.ok(box.left >= safe.left - .001, 'left edge clears viewport/sidebar');
  assert.ok(box.right <= safe.right + .001, 'right edge clears viewport/sidebar');
  assert.ok(box.top >= safe.top - .001, 'head clears visible viewport top');
  assert.ok(box.bottom <= safe.bottom + .001, 'feet clear chat/navigation');
  assert.ok(box.left >= frame.left - .001 && box.right <= frame.right + .001);
  assert.ok(box.top >= frame.top - .001 && box.bottom <= frame.bottom + .001);
  return box;
}

test('draw failure after scroll docking keeps the same Zoe in the visible host', async () => {
  const options = {};
  const h = createHarness(options), avatar = h.element('zoeAvatar');
  const trip = h.rig.moveTo('right'); h.advance(.3);
  h.element('zoeStage').rect.top = -900; h.document.emit('scroll');
  assert.equal(h.snapshot().presence.mode, 'compact');
  options.failDrawAt = h.stats.drawn + 1;
  h.step();
  assert.equal(await trip, false);
  assertVisibleFallback(h);
  assert.equal(h.element('zoeAvatar'), avatar);
  assert.equal(h.stats.destroyed, 1);
  assert.equal(h.stats.legacy, 1);
  h.rig.destroy();
});

test('atlas errors and timeout preserve presence when the original stage is offscreen', () => {
  for (const failure of ['error', 'timeout']) {
    const h = createHarness({loaded: false, stageRect: {left: 0, top: -900, width: 1000, height: 640}});
    if (failure === 'error') h.atlas.emit('error'); else h.step(11);
    assertVisibleFallback(h);
    const parent = h.element('zoeAvatar').parentNode;
    h.atlas.emit('error'); h.loadAtlas(); h.advance(1);
    assert.equal(h.element('zoeAvatar').parentNode, parent);
    assert.equal(h.stats.created, 0, 'late atlas success cannot reclaim fallback ownership');
    assert.equal(h.stats.legacy, 1);
    h.rig.destroy();
  }
});

test('fallback preserves speech, phone and gesture state without claiming painted motion', async () => {
  const options = {app: true};
  const h = createHarness(options); await flush();
  h.evaluate("setStatus({prop: 'smartphone'}); gesture('wave', 5000, false); speak('Still here')");
  h.utterances[0].onstart(); h.flushMutations();
  const avatar = h.element('zoeAvatar'), bubble = h.element('speechBubble');
  options.failDrawAt = h.stats.drawn + 1; h.step();
  assertVisibleFallback(h);
  for (const name of ['speaking', 'g-phone', 'g-wave']) assert.equal(avatar.classList.contains(name), true);
  assert.equal(avatar.classList.contains('walking'), false);
  assert.equal(bubble.textContent, 'Still here'); assert.equal(bubble.hidden, false);
  assert.equal(await h.rig.moveTo('right'), false);
  h.utterances[0].onend(); h.flushMutations();
  assert.equal(avatar.classList.contains('speaking'), false);
  assert.equal(avatar.classList.contains('g-phone'), true);
  h.rig.destroy();
});

test('failed renderer remains fully visible above chat as the keyboard viewport shrinks and pans', () => {
  const h = createHarness({broken: true, viewportWidth: 390, viewportHeight: 844,
    stageRect: {left: 0, top: -900, width: 390, height: 520},
    chatRect: {left: 11, top: 714, width: 368, height: 54}});
  assertVisibleFallback(h);
  const before = assertSafeBounds(h);
  Object.assign(h.window.visualViewport, {offsetLeft: 20, offsetTop: 50, width: 320, height: 300});
  h.element('chatForm').rect = {left: 25, top: 294, width: 310, height: 54};
  h.window.visualViewport.emit('resize');
  const after = assertSafeBounds(h);
  assert.ok(after.left >= 20 && after.top >= 50);
  assert.ok(after.right <= 340 && after.bottom < 294);
  assert.ok(after.bottom < before.bottom);
  Object.assign(h.window.visualViewport, {offsetLeft: 30, offsetTop: 80});
  h.window.visualViewport.emit('scroll');
  assertSafeBounds(h);
  assert.equal(h.stats.legacy, 1); assert.equal(h.frames.size, 0);
  h.rig.destroy();
});

test('fallback layout remains authoritative across app navigation and legacy movement requests', async () => {
  const h = createHarness({app: true, broken: true}); await flush();
  assertVisibleFallback(h);
  h.evaluate("applyPersistentPresence('settings'); walkTo('left', false)"); await flush();
  assertVisibleFallback(h); assertSafeBounds(h);
  const before = fallbackBounds(h);
  h.element('chatForm').rect = {left: 200, top: 550, width: 720, height: 200};
  h.window.emit('resize');
  assertSafeBounds(h);
  assert.ok(fallbackBounds(h).bottom < before.bottom);
  h.evaluate("applyPersistentPresence('home'); walkTo('right', false)"); await flush();
  assertVisibleFallback(h); assertSafeBounds(h);
  h.rig.destroy();
});

test('fallback survives cached page suspension without recreating either renderer', () => {
  const h = createHarness({broken: true});
  assertVisibleFallback(h);
  const avatar = h.element('zoeAvatar');
  h.window.emit('pagehide', {persisted: true});
  h.visibility(true); h.step(60); h.visibility(false);
  h.window.emit('pageshow'); h.window.emit('pageshow');
  assertVisibleFallback(h);
  assert.equal(h.element('zoeAvatar'), avatar);
  assert.equal(h.stats.created, 0); assert.equal(h.stats.legacy, 1);
  h.rig.destroy();
});

test('final page exit after fallback releases layout listeners and restores original DOM once', () => {
  const h = createHarness({broken: true});
  assertVisibleFallback(h);
  h.window.emit('pagehide', {persisted: false}); h.rig.destroy();
  assert.equal(h.snapshot().phase, 'disposed');
  assert.equal(h.element('zoeAvatar').parentNode, h.element('zoeStage'));
  assert.equal(h.element('speechBubble').parentNode, h.element('zoeAvatar'));
  assert.equal(h.element('zoePresence').hidden, true);
  for (const [hub, name] of [[h.document, 'scroll'], [h.window, 'resize'],
    [h.window.visualViewport, 'resize'], [h.window.visualViewport, 'scroll']]) {
    assert.equal(hub.listeners.get(name)?.size || 0, 0);
  }
  assert.equal(h.observers.size, 0); assert.equal(h.frames.size, 0);
  const before = JSON.stringify(h.element('zoeAvatar').properties);
  h.window.emit('pageshow'); h.window.visualViewport.emit('resize'); h.document.emit('scroll');
  assert.equal(JSON.stringify(h.element('zoeAvatar').properties), before);
  assert.equal(h.element('zoePresence').hidden, true);
  assert.equal(h.stats.legacy, 1);
});

test('presence owner disposes the active legacy renderer only on final teardown', () => {
  const options = {}, h = createHarness(options);
  let destroyed = 0;
  h.window.ZoeMeshRig = {destroy() { destroyed++; }};
  options.failDrawAt = h.stats.drawn + 1; h.step();
  assert.equal(destroyed, 0, 'switching to fallback must not immediately dispose it');
  // The legacy renderer replaces its public API when it starts.
  h.window.ZoeMeshRig = {destroy() { destroyed++; }};
  h.window.emit('pagehide', {persisted: true}); h.window.emit('pageshow');
  assert.equal(destroyed, 0, 'cached-page suspension keeps the fallback alive');
  h.window.emit('pagehide', {persisted: false}); h.rig.destroy();
  assert.equal(destroyed, 1);
});
