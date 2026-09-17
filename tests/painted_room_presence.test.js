const test = require('node:test');
const assert = require('node:assert/strict');
const {createHarness} = require('./helpers/painted-room-harness.cjs');
const {compute} = require('../zoeos_ui/web/presence-layout.js');
const {project} = require('../zoeos_ui/web/character-renderer.js');
const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };

function checkBounds(presence, position) {
  const {layout: l, safe} = presence, p = project(position);
  const x = l.ox + p.x * l.fit, feet = l.oy + p.y * l.fit, body = l.bodyHeight * l.fit;
  assert.ok(Number.isFinite(body) && body > 0);
  assert.ok(x - body * .35 >= safe.left - .001);
  assert.ok(x + body * .35 <= safe.right + .001);
  assert.ok(feet - body * 1.12 >= safe.top - .001);
  assert.ok(feet + 10 <= safe.bottom + .001);
}

test('compact full-body envelope fits phones, landscape, keyboard and zoomed viewports', () => {
  for (const [width, height] of [[320,568], [390,844], [760,390], [1440,900], [320,220]]) {
    for (const depth of [.07, .5, .84]) for (const side of ['left', 'right']) {
      const viewport = {left: 25, top: 30, width, height};
      const position = {x:.5, depth};
      const presence = compute({viewport, stage: {left:0,top:-800,width:190,height:360}, position, side,
        obstacles:[{left:25,top:height-35,width,height:65}]});
      assert.equal(presence.mode, 'compact');
      checkBounds(presence, position);
      assert.ok(presence.frame.bottom <= presence.safe.bottom - (presence.controls ? 48 : 0) + .001);
    }
  }
});

test('placement clears vertical sidebar and mobile bottom navigation', () => {
  const desktop = compute({viewport:{width:1400,height:900}, stage:{width:200,height:500}, position:{x:.5,depth:.1}, side:'left',
    obstacles:[{left:0,top:0,width:190,height:900},{left:220,top:810,width:700,height:58}]});
  assert.equal(desktop.safe.left, 200); assert.equal(desktop.safe.bottom, 800);
  const mobile = compute({viewport:{width:390,height:844}, stage:{width:200,height:500}, position:{x:.5,depth:.1},
    obstacles:[{left:8,top:778,width:374,height:58},{left:11,top:714,width:368,height:54}]});
  assert.equal(mobile.safe.bottom, 704); checkBounds(mobile, {x:.5,depth:.1});
});

test('scroll docks the same character, settles feet, and resumes the saved journey', async () => {
  const h = createHarness();
  const trip = h.rig.moveTo('right'); h.advance(1);
  const before = h.snapshot().motion.position;
  const canvas = h.element('zoeWorldCanvas');
  h.element('zoeStage').rect.top = -900; h.document.emit('scroll');
  assert.equal(h.snapshot().presence.mode, 'compact');
  h.advance(6);
  assert.deepEqual(h.snapshot().motion.position, before);
  assert.ok(h.snapshot().pose.blend < .001);
  assert.equal(h.snapshot().pose.left.contact, true); assert.equal(h.snapshot().pose.right.contact, true);
  assert.ok(Math.abs(h.getDraw().motion.yaw) < .001);
  assert.equal(canvas.parentNode, h.element('zoePresence'));
  assert.equal(h.stats.created, 1); assert.equal(h.frames.size, 1);
  h.element('zoeStage').rect.top = 0; h.document.emit('scroll'); h.advance(15);
  assert.equal(h.snapshot().presence.mode, 'room'); assert.equal(await trip, true);
  assert.equal(h.stats.created, 1); h.rig.destroy();
});

test('workspace changes retain the latest destination without duplicate loops', async () => {
  const h = createHarness(); h.element('homeView').classList.add('secondary-mode'); h.flushMutations();
  const first = h.rig.moveTo('left'), latest = h.rig.moveTo('right');
  assert.equal(await first, false); h.advance(2);
  assert.deepEqual(h.snapshot().motion.position, {x:.5,depth:.1});
  assert.equal(h.snapshot().presence.reason, 'workspace');
  h.element('homeView').classList.remove('secondary-mode'); h.flushMutations(); h.advance(15);
  assert.equal(await latest, true); assert.equal(h.frames.size, 1); h.rig.destroy();
});

test('visual viewport changes reframe immediately while paused or reduced', () => {
  for (const reduced of [false,true]) {
    const h = createHarness({reduced}); h.rig.setPaused(true);
    Object.assign(h.window.visualViewport, {width:390,height:320,offsetTop:50,offsetLeft:20});
    h.element('chatForm').rect = {left:25,top:300,width:375,height:54};
    h.window.visualViewport.emit('resize');
    assert.equal(h.frames.size, 0); assert.equal(h.snapshot().presence.mode, 'compact');
    assert.equal(h.element('zoePresence').hidden, false);
    checkBounds(h.snapshot().presence, h.snapshot().motion.position);
    const props = h.element('zoePresence').properties;
    assert.ok(parseFloat(props['--zoe-bubble-x']) >= 30);
    assert.ok(parseFloat(props['--zoe-bubble-y']) >= 60);
    assert.ok(parseFloat(props['--zoe-bubble-y']) + parseFloat(props['--zoe-bubble-height']) <= 290);
    h.rig.destroy();
  }
});

test('pointer mapping uses the actual offset room and refuses compact travel', () => {
  const h = createHarness({stageRect:{left:180,top:100,width:800,height:600}});
  const m = h.snapshot().presence.layout, p = project({x:.6,depth:.4});
  const destination = h.rig.screenToRoom(m.ox+p.x*m.fit, m.oy+p.y*m.fit);
  assert.ok(Math.abs(destination.x-.6) < 1e-9); assert.ok(Math.abs(destination.depth-.4) < 1e-9);
  h.element('homeView').classList.add('secondary-mode'); h.flushMutations();
  assert.equal(h.rig.screenToRoom(500,400), null);
  assert.equal(h.rig.dragDestination({x:.5,depth:.1}, 100,0), null); h.rig.destroy();
});

test('scroll during an app drag cannot create a mistaken destination', async () => {
  const h = createHarness({app:true}); await flush(); h.advance(.5);
  const avatar = h.element('zoeAvatar');
  avatar.emit('pointerdown', {pointerId:1,clientX:500,clientY:340});
  avatar.emit('pointermove', {pointerId:1,clientX:620,clientY:340});
  h.element('zoeStage').rect.top = -900; h.document.emit('scroll');
  avatar.emit('pointerup', {pointerId:1,clientX:620,clientY:340}); await flush();
  assert.equal(h.snapshot().pendingDestination, null);
  assert.equal(h.snapshot().attentionSources.includes('drag'), false); h.rig.destroy();
});

test('compact controls switch sides and share the room Pause/Resume state', async () => {
  const h = createHarness({app:true,secondary:true}); await flush();
  const x = h.snapshot().presence.frame.left;
  h.element('zoeSideBtn').click(); assert.ok(h.snapshot().presence.frame.left < x);
  h.element('zoeCompactPauseBtn').click();
  assert.equal(h.snapshot().paused, true); assert.equal(h.frames.size, 0);
  assert.equal(h.element('pauseMotionBtn').properties['aria-pressed'], 'true');
  h.element('pauseMotionBtn').click(); assert.equal(h.snapshot().paused, false);
  assert.equal(h.element('zoeCompactPauseBtn').textContent, 'Pause'); h.rig.destroy();
});

test('disposing restores original DOM and removes viewport listeners for fallback', () => {
  const h = createHarness();
  h.rig.destroy();
  assert.equal(h.element('zoeWorldCanvas').parentNode, h.element('zoeStage'));
  assert.equal(h.element('zoeAvatar').parentNode, h.element('zoeStage'));
  assert.equal(h.element('speechBubble').parentNode, h.element('zoeAvatar'));
  assert.equal(h.element('zoePresence').hidden, true);
  assert.equal(h.window.visualViewport.listeners.get('resize').size, 0);
  assert.equal(h.window.visualViewport.listeners.get('scroll').size, 0);
  assert.equal(h.document.listeners.get('scroll').size, 0);
  const draws = h.stats.drawn; h.window.visualViewport.emit('resize'); h.document.emit('scroll');
  assert.equal(h.stats.drawn, draws);
});
