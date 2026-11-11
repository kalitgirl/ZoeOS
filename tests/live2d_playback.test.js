const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {webcrypto} = require('node:crypto');
const playback = require('../zoeos_ui/web/live2d-playback.js');
const motionAPI = require('../zoeos_ui/web/live2d-motion.js');
const root = path.resolve(__dirname, '../zoeos_ui');
const source = JSON.parse(fs.readFileSync(path.join(root, 'assets/live2d/zoe/authoring.json')));
const catalog = JSON.parse(fs.readFileSync(path.join(root, 'assets/live2d/zoe/draft-playback/motions.json')));
const clone = value => JSON.parse(JSON.stringify(value));
const authored = playback.activeParameters(source);

class Target {
  constructor() { this.listeners = new Map(); this.disabled = false; this.textContent = ''; this.value = 'idle-breathe'; }
  addEventListener(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, new Set()); this.listeners.get(type).add(fn); }
  removeEventListener(type, fn) { this.listeners.get(type)?.delete(fn); }
  emit(type, event) { [...this.listeners.get(type) || []].forEach(fn => fn(event)); }
}
function fixture(settings = {}) {
  const ui = Object.fromEntries(['panel', 'canvas', 'status', 'description', 'start', 'select', 'play', 'pause', 'reset'].map(id => [id, new Target()]));
  ui.canvas.clientWidth = 225;
  let visible = true, nextFrame = 0, clock = 0, previews = 0, disposed = 0, closed = 0;
  const frames = new Map(), requests = [], applied = [], media = new Target(); media.matches = false;
  const document = new Target(); document.hidden = false;
  const host = Object.assign(new Target(), {document, location: {href: 'http://localhost:8880/'}, crypto: webcrypto,
    devicePixelRatio: 1, matchMedia: () => media,
    requestAnimationFrame(fn) { const id = ++nextFrame; frames.set(id, fn); return id; },
    cancelAnimationFrame(id) { frames.delete(id); },
    async fetch(url, options) {
      requests.push({url, options});
      if (settings.fetch) { const special = await settings.fetch(url, options); if (special) return special; }
      let value = url === '/api/live2d/core/status' ? Buffer.from(JSON.stringify({available: settings.available !== false,
        core_version: '6.0.1', url: '/runtime/live2d/live2dcubismcore.min.js', sha256: 'a'.repeat(64)}))
        : fs.readFileSync(path.join(root, url));
      if (settings.transform) value = settings.transform(url, value);
      return {ok: true, headers: {get: () => String(value.byteLength)}, arrayBuffer: async () => value.buffer.slice(value.byteOffset, value.byteOffset + value.byteLength)};
    }});
  const previewAPI = {createPreview(options) {
    previews++;
    assert.ok(options.modelBytes instanceof ArrayBuffer);
    assert.equal(options.textureImages.length, source.layers.length);
    assert.deepEqual(options.allowedParameterIds, authored.map(item => item.id));
    const values = new Map(authored.map(item => [item.id, item.default]));
    return {enumerate() { return {consistencyChecked: true,
      parameters: authored.map(item => ({id: item.id, min: item.min, max: item.max, default: item.default, active: settings.badTable !== item.id}))}; },
      setParameter(id, value) { values.set(id, value); applied.push({id, value}); return true; },
      reset() { authored.forEach(item => values.set(item.id, item.default)); },
      update(dt) { if (settings.failUpdate?.(dt)) throw new Error('GPU failure'); },
      render() {}, resize(width, height) { ui.canvas.width = width; ui.canvas.height = height; },
      snapshot() { return {parameters: Object.fromEntries(values), artworkReady: false, activationReady: false}; },
      dispose() { disposed++; }};
  }};
  const controller = playback.createController({host, ui, motionAPI, previewAPI,
    visible: () => visible && !document.hidden,
    loadCore: async () => ({}),
    decodeImage: settings.decodeImage || (async () => ({close() { closed++; }}))});
  return {controller, host, ui, document, media, requests, applied, frames,
    hidden(value) { visible = !value; },
    tick(ms = 100) { clock += ms; const scheduled = [...frames.values()]; frames.clear(); scheduled.forEach(fn => fn(clock)); },
    counts: () => ({previews, disposed, closed})};
}

test('asset URLs enforce same origin, exact subtree, clean paths and no query/fragment', () => {
  assert.equal(playback.assetURL('textures/Face_Base.png', 'http://localhost', 'http://localhost/assets/live2d/zoe/export-draft/model.json'), '/assets/live2d/zoe/export-draft/textures/Face_Base.png');
  for (const value of ['https://elsewhere.example/assets/live2d/zoe/model.moc3', '/web/test.js', '/assets/live2d/zoe/../bad', '/assets/live2d/zoe/%2e%2e/bad', '/assets/live2d/zoe/file?x=1', '/assets/live2d/zoe/file#x', 'textures\\file.png']) {
    assert.throws(() => playback.assetURL(value, 'http://localhost'), /asset_url/);
  }
});

test('only actually authored controls are allowed and six reserved facial controls stay inactive', () => {
  assert.equal(authored.length, 24);
  for (const id of ['ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX', 'ParamEyeBallY', 'ParamMouthOpenY', 'ParamMouthForm']) assert.ok(!authored.some(item => item.id === id));
  const mutated = clone(source); mutated.parameters.push(clone(mutated.parameters[0]));
  assert.throws(() => playback.activeParameters(mutated), /authoring_parameters/);
  const bad = clone(catalog); bad.motions[0].parameter_ids = ['ParamMouthOpenY'];
  assert.throws(() => playback.validateCatalog(bad, 'http://localhost'), /catalog_motion/);
  const activation = clone(catalog); activation.production_ready = true;
  assert.throws(() => playback.validateCatalog(activation, 'http://localhost'), /catalog/);
});

test('defaults-based blending is finite, bounded, normalizes overlaps and never accumulates drift', () => {
  const parameters = [{id: 'ParamBreath', min: 0, max: 1, default: .25}];
  const tracks = [{parameters: [{id: 'ParamBreath', value: 2, weight: .5}]}];
  for (let i = 0; i < 50; i++) assert.equal(playback.blendParameters(parameters, tracks)[0].value, .625);
  assert.equal(playback.blendParameters(parameters, [tracks[0], tracks[0], tracks[0]])[0].value, 1);
  assert.deepEqual(playback.blendParameters(parameters, []), [{id: 'ParamBreath', value: .25}]);
  for (const sample of [{id: 'ParamBreath', value: NaN, weight: 1}, {id: 'ParamBreath', value: 1, weight: Infinity}, {id: 'ParamMouthOpenY', value: 1, weight: 1}]) {
    assert.throws(() => playback.blendParameters(parameters, [{parameters: [sample]}]), /motion_sample/);
  }
});

test('missing installed Core is graceful and never fetches model or simulates rendering', async () => {
  const f = fixture({available: false});
  assert.equal(await f.controller.start(), false);
  assert.equal(f.controller.snapshot().state, 'unavailable');
  assert.equal(f.counts().previews, 0); assert.equal(f.requests.length, 1);
  assert.match(f.ui.status.textContent, /not installed/); assert.equal(f.ui.start.disabled, false);
  f.controller.dispose();
});

test('Start validates actual source/model/texture/motion bytes once and renders neutral with no autoplay', async () => {
  const f = fixture();
  const first = f.controller.start(); assert.equal(f.controller.start(), first);
  assert.equal(await first, true);
  const snapshot = f.controller.snapshot();
  assert.equal(snapshot.state, 'ready'); assert.equal(snapshot.scheduled, false);
  assert.equal(snapshot.artworkReady, false); assert.equal(snapshot.activationReady, false);
  assert.equal(f.counts().previews, 1); assert.equal(f.counts().closed, 24);
  assert.equal(f.ui.canvas.width, 225); assert.equal(f.ui.canvas.height, 512);
  assert.equal(f.ui.play.disabled, false); assert.equal(f.ui.pause.disabled, true);
  assert.equal(await f.controller.start(), false); assert.equal(f.counts().previews, 1);
  assert.ok(f.requests.every(item => item.options.redirect === 'error'));
  f.controller.dispose(); assert.equal(f.counts().disposed, 1);
});

test('motion clock pauses, resumes with no elapsed jump and reset cancels to authored neutral', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play();
  f.tick(); for (let i = 0; i < 10; i++) f.tick();
  const playing = f.controller.snapshot();
  assert.ok(playing.motion.tracks[0].elapsed > .9);
  assert.ok(playing.model.parameters.ParamBreath > 0);
  f.controller.pause(); const paused = f.controller.snapshot();
  assert.equal(paused.state, 'paused'); assert.equal(f.frames.size, 0);
  assert.equal(f.ui.pause.textContent, 'Resume draft motion');
  f.tick(30000); assert.deepEqual(f.controller.snapshot().motion, paused.motion);
  f.controller.resume(); f.tick(30000);
  assert.equal(f.controller.snapshot().motion.tracks[0].elapsed, paused.motion.tracks[0].elapsed);
  f.controller.reset();
  assert.equal(f.frames.size, 0); assert.equal(f.controller.snapshot().motion.tracks.length, 0);
  for (const item of authored) assert.equal(f.controller.snapshot().model.parameters[item.id], item.default);
  f.controller.dispose();
});

test('hidden document and panel pause clocks without automatic resume', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play(); f.tick(); f.tick();
  f.document.hidden = true; f.document.emit('visibilitychange');
  assert.equal(f.controller.snapshot().state, 'paused'); assert.equal(f.frames.size, 0);
  f.document.hidden = false; f.document.emit('visibilitychange'); assert.equal(f.frames.size, 0);
  f.controller.resume(); f.hidden(true); f.tick();
  assert.equal(f.controller.snapshot().state, 'paused'); assert.equal(f.frames.size, 0);
  f.hidden(false); f.controller.resume(); assert.equal(f.frames.size, 1);
  f.controller.dispose();
});

test('reduced motion cancels to neutral and disables animation while preserving the compiled preview', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play(); f.tick(); f.tick();
  f.media.matches = true; f.media.emit('change');
  assert.equal(f.controller.snapshot().loaded, true); assert.equal(f.frames.size, 0);
  assert.equal(f.ui.play.disabled, true); assert.equal(f.ui.pause.disabled, true);
  assert.equal(f.controller.snapshot().motion.tracks.length, 0);
  f.controller.play(); assert.equal(f.frames.size, 0);
  f.media.matches = false; f.media.emit('change'); assert.equal(f.ui.play.disabled, false);
  f.controller.dispose();
});

test('one-shot authored head dip ends at neutral and motion replacement stays one RAF', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play(); f.tick(); f.tick();
  f.ui.select.value = 'small-nod'; f.ui.select.emit('change'); f.controller.play();
  assert.equal(f.frames.size, 1); assert.match(f.ui.description.textContent, /affine head dip/);
  for (let i = 0; i < 23; i++) f.tick();
  assert.equal(f.controller.snapshot().state, 'ready'); assert.equal(f.frames.size, 0);
  assert.equal(f.controller.snapshot().model.parameters.ParamAngleY, 0);
  f.controller.dispose();
});

test('corrupt actual motion bytes fail integrity before allocating the preview and permit a clean retry', async () => {
  let corrupt = true;
  const f = fixture({transform(url, value) { return corrupt && url.endsWith('idle-breathe.motion3.json') ? Buffer.concat([value, Buffer.from(' ')]) : value; }});
  assert.equal(await f.controller.start(), false); assert.equal(f.counts().previews, 0);
  assert.equal(f.controller.snapshot().state, 'error'); assert.equal(f.ui.start.disabled, false);
  corrupt = false; assert.equal(await f.controller.start(), true);
  assert.equal(f.counts().previews, 1); f.controller.dispose();
});

test('Core parameter table mismatches dispose the allocated preview and keep activation false', async () => {
  const f = fixture({badTable: 'ParamBreath'});
  assert.equal(await f.controller.start(), false);
  assert.equal(f.counts().previews, 1); assert.equal(f.counts().disposed, 1);
  assert.equal(f.controller.snapshot().loaded, false); assert.equal(f.controller.snapshot().activationReady, false);
  f.controller.dispose(); assert.equal(f.counts().disposed, 1);
});

test('render failure cancels RAF, disposes native/GPU model and can retry on the same canvas', async () => {
  let broken = false;
  const f = fixture({failUpdate: () => broken}); await f.controller.start();
  f.controller.play(); broken = true; f.tick();
  assert.equal(f.controller.snapshot().state, 'error'); assert.equal(f.frames.size, 0);
  assert.equal(f.counts().disposed, 1); broken = false;
  assert.equal(await f.controller.start(), true); assert.equal(f.counts().previews, 2);
  f.controller.dispose(); assert.equal(f.counts().disposed, 2);
});

test('pagehide disposal is idempotent and removes listeners while settling active motion', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play(); f.host.emit('pagehide');
  assert.equal(f.controller.snapshot().disposed, true); assert.equal(f.frames.size, 0);
  assert.equal(f.counts().disposed, 1); f.controller.dispose(); assert.equal(f.counts().disposed, 1);
  assert.equal(await f.controller.start(), false);
  for (const target of [f.host, f.document, f.media, ...Object.values(f.ui)]) for (const listeners of target.listeners.values()) assert.equal(listeners.size, 0);
});

test('context loss opts into recovery, waits for restoration and retries after releasing its model', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play();
  let prevented = false;
  f.ui.canvas.emit('webglcontextlost', {preventDefault() { prevented = true; }});
  assert.equal(prevented, true); assert.equal(f.controller.snapshot().state, 'context_lost');
  assert.equal(f.ui.start.disabled, true); assert.equal(await f.controller.start(), false);
  assert.equal(f.frames.size, 0); assert.equal(f.counts().disposed, 1);
  f.ui.canvas.emit('webglcontextrestored'); assert.equal(f.ui.start.disabled, false);
  assert.equal(await f.controller.start(), true); assert.equal(f.counts().previews, 2);
  f.controller.dispose();
});

test('back/forward-cache pagehide pauses the owned model and allows explicit resume on return', async () => {
  const f = fixture(); await f.controller.start(); f.controller.play();
  f.host.emit('pagehide', {persisted: true});
  assert.equal(f.controller.snapshot().state, 'paused'); assert.equal(f.controller.snapshot().disposed, false);
  assert.equal(f.counts().disposed, 0); assert.equal(f.frames.size, 0);
  f.controller.resume(); assert.equal(f.frames.size, 1); f.controller.dispose();
});

test('Core readiness waits for initialized WASM, times out and can be aborted', async () => {
  const signal = new AbortController(); let attempts = 0;
  const host = {setTimeout, clearTimeout, Live2DCubismCore: {Version: {csmGetVersion() {
    if (++attempts < 2) throw new Error('WASM not ready'); return 0x06000100;
  }}}};
  assert.equal(await playback.waitForCore(host, signal.signal), host.Live2DCubismCore);
  await assert.rejects(playback.waitForCore({setTimeout, clearTimeout}, signal.signal, 0), /initialization_timeout/);
  const cancelled = new AbortController(); const pending = playback.waitForCore({setTimeout, clearTimeout}, cancelled.signal);
  cancelled.abort(); await assert.rejects(pending, /cancelled/);
});

test('a delayed old decoder is closed after failed startup even when a new attempt already succeeded', async () => {
  let resolveOld, delayed = false, failOnce = true, staleClosed = 0;
  const f = fixture({decodeImage: async () => {
    if (!delayed) { delayed = true; return new Promise(resolve => { resolveOld = resolve; }); }
    if (failOnce) { failOnce = false; throw new Error('decode_failed'); }
    return {close() {}};
  }});
  assert.equal(await f.controller.start(), false); assert.ok(resolveOld);
  assert.equal(await f.controller.start(), true); assert.equal(f.counts().previews, 1);
  resolveOld({close() { staleClosed++; }});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(staleClosed, 1); assert.equal(f.controller.snapshot().state, 'ready');
  f.controller.dispose();
});
