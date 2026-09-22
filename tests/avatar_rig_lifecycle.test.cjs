'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../zoeos_ui/web/rig.js'), 'utf8');
const sameVertices = (a, b) => Array.isArray(a) && Array.isArray(b)
  && a.length === b.length && a.every((value, index) => value === b[index]);

// Exercise the delivered legacy renderer, including the vertices sent to WebGL.
// The GPU itself is a double; these checks do not claim browser visual coverage.
function createRuntime(options = {}) {
  function hub() {
    const listeners = new Map();
    return {
      addEventListener(type, callback) {
        if (!listeners.has(type)) listeners.set(type, new Set());
        listeners.get(type).add(callback);
      },
      removeEventListener(type, callback) { listeners.get(type)?.delete(callback); },
      emit(type, extra = {}) { for (const callback of [...(listeners.get(type) || [])]) callback({type, ...extra}); },
      count(type) { return (listeners.get(type) || new Set()).size; },
    };
  }
  const frames = new Map(), images = [], classes = new Set();
  let serial = 0, now = 0, draws = 0, vertices = null, error = 0;
  const media = Object.assign(hub(), {matches: !!options.reduced});
  const document = Object.assign(hub(), {hidden: !!options.hidden});
  const avatar = {
    dataset: {},
    classList: {
      contains: name => classes.has(name),
      add: name => classes.add(name),
      remove: name => classes.delete(name),
    },
  };
  const gl = {
    NO_ERROR: 0, COMPILE_STATUS: 1, LINK_STATUS: 2,
    ARRAY_BUFFER: 3, STATIC_DRAW: 4, DYNAMIC_DRAW: 5,
    getShaderParameter: () => true,
    getProgramParameter: () => true,
    getAttribLocation: () => 0,
    getUniformLocation: () => ({}),
    getError() { const value = error; error = 0; return value; },
    bufferData(target, data, usage) {
      if (usage === gl.DYNAMIC_DRAW) vertices = Array.from(data);
    },
    drawArrays() { draws++; if (options.failDraw) error = 0x0502; },
  };
  for (const name of ['createShader', 'createProgram', 'createBuffer', 'createTexture']) gl[name] = () => ({});
  for (const name of [
    'shaderSource', 'compileShader', 'attachShader', 'linkProgram', 'useProgram',
    'enable', 'blendFunc', 'bindBuffer', 'enableVertexAttribArray', 'vertexAttribPointer',
    'activeTexture', 'bindTexture', 'texParameteri', 'uniform1i', 'pixelStorei',
    'texImage2D', 'viewport', 'clearColor', 'clear',
  ]) gl[name] = () => {};
  const canvas = Object.assign(hub(), {
    width: 375, height: 690, dataset: {}, getContext: () => gl,
  });
  document.getElementById = id => ({zoeAvatar: avatar, zoeCanvas: canvas})[id];
  class Image {
    constructor() { this.naturalWidth = 125; this.naturalHeight = 230; images.push(this); }
    set src(value) { this.url = value; if (options.cached) this.onload?.(); }
  }
  const requestAnimationFrame = callback => { const id = ++serial; frames.set(id, callback); return id; };
  const cancelAnimationFrame = id => frames.delete(id);
  const window = Object.assign(hub(), {
    matchMedia: () => media,
    requestAnimationFrame, cancelAnimationFrame,
    ZoeMotionRig: options.handoff ? {snapshot: () => ({phase: 'failed', ...options.handoff})} : undefined,
  });
  const context = vm.createContext({
    window, document, Image, requestAnimationFrame, cancelAnimationFrame,
    performance: {now: () => now}, console: {warn() {}, error() {}},
  });
  vm.runInContext(source, context, {filename: 'rig.js'});
  return {
    window, document, media, canvas, avatar, frames, images,
    rig: window.ZoeMeshRig,
    load() { images[0].onload?.(); },
    tick(milliseconds) {
      now = milliseconds;
      const pending = [...frames.values()]; frames.clear();
      for (const callback of pending) callback(milliseconds);
    },
    visibility(value) { document.hidden = value; document.emit('visibilitychange'); },
    reduced(value) { media.matches = value; media.emit('change'); },
    get draws() { return draws; },
    get vertices() { return vertices; },
  };
}

test('reduced motion loads and paints one stationary frame without an animation loop', () => {
  const h = createRuntime({reduced: true});
  h.load(); h.tick(0);
  assert.equal(h.draws, 1, 'the loaded avatar must appear with one stationary paint');
  assert.equal(h.avatar.dataset.rig, 'mesh');
  assert.equal(h.frames.size, 0);
  const vertices = h.vertices;
  h.tick(40000);
  assert.ok(sameVertices(h.vertices, vertices));
  h.rig.destroy();
});

test('changing to reduced motion removes hair movement as well as body and gesture movement', () => {
  const baseline = createRuntime({reduced: true}); baseline.load(); baseline.tick(0);
  const h = createRuntime(); h.load(); h.tick(0); h.tick(100); h.tick(200);
  h.avatar.classList.add('g-wave');
  h.reduced(true); h.tick(216);
  assert.equal(h.frames.size, 0);
  assert.ok(sameVertices(h.vertices, baseline.vertices), 'every uploaded vertex must match the stationary pose');
  h.reduced(false);
  assert.equal(h.frames.size, 1);
  h.rig.destroy(); baseline.rig.destroy();
});

test('hidden document cancels the loop and rejects an already-dequeued frame', () => {
  const h = createRuntime(); h.load(); h.tick(0); h.tick(100);
  const lateFrame = [...h.frames.values()][0], before = h.draws;
  h.visibility(true);
  assert.equal(h.frames.size, 0);
  lateFrame(45000);
  assert.equal(h.draws, before, 'hidden content must not paint or restart animation');
  assert.equal(h.frames.size, 0);
  h.rig.destroy();
});

test('artwork arriving while hidden waits for visibility before starting a loop', () => {
  const h = createRuntime({hidden: true}); h.load();
  assert.equal(h.frames.size, 0);
  h.visibility(false);
  assert.equal(h.frames.size, 1);
  h.tick(40000);
  assert.equal(h.avatar.dataset.rig, 'mesh');
  h.rig.destroy();
});

test('resuming after a long hidden interval does not jump to a new animation phase', () => {
  const h = createRuntime(); h.load(); h.tick(0); h.tick(50); h.tick(100);
  const before = h.vertices;
  h.visibility(true); h.tick(60000); h.visibility(false); h.tick(60016);
  assert.ok(sameVertices(h.vertices, before), 'the first resumed frame preserves the last visible pose');
  h.tick(60032);
  assert.ok(!sameVertices(h.vertices, before), 'ordinary motion continues after the resumed frame');
  h.rig.destroy();
});

test('pause and page suspension are independent holds and survive the failed-renderer handoff', () => {
  const h = createRuntime({handoff: {paused: true, suspended: true}}); h.load();
  assert.equal(h.frames.size, 0);
  assert.equal(typeof h.rig.setPaused, 'function');
  assert.equal(typeof h.rig.setSuspended, 'function');
  h.rig.setPaused(false);
  assert.equal(h.frames.size, 0, 'resuming user motion must not release page suspension');
  h.rig.setSuspended(false);
  assert.equal(h.frames.size, 1);
  h.tick(0); h.tick(50);
  h.rig.setPaused(true);
  h.tick(66);
  assert.equal(h.frames.size, 0);
  h.rig.setSuspended(true); h.rig.setPaused(false);
  assert.equal(h.frames.size, 0);
  h.rig.setSuspended(false);
  assert.equal(h.frames.size, 1);
  h.rig.destroy();
});

test('back-forward cache suspends without destroying the avatar and normal navigation tears it down', () => {
  const h = createRuntime(); h.load(); h.tick(0); h.tick(50);
  const before = h.vertices;
  h.window.emit('pagehide', {persisted: true});
  assert.equal(h.frames.size, 0);
  assert.equal(h.avatar.dataset.rig, 'mesh');
  h.window.emit('pageshow', {persisted: true}); h.tick(90000);
  assert.ok(sameVertices(h.vertices, before));
  assert.equal(h.frames.size, 1);
  h.window.emit('pagehide', {persisted: false});
  assert.equal(h.frames.size, 0);
  assert.equal(h.avatar.dataset.rig, 'static-fallback');
  assert.equal(h.window.count('pagehide'), 0);
  assert.equal(h.window.count('pageshow'), 0);
  h.window.emit('pageshow'); h.tick(180000);
  assert.equal(h.frames.size, 0);
});

test('destroy removes lifecycle listeners and later notifications cannot revive rendering', () => {
  const h = createRuntime(); h.load(); h.tick(0);
  assert.equal(h.document.count('visibilitychange'), 1);
  assert.equal(h.media.count('change'), 1);
  const lateFrame = [...h.frames.values()][0], lateImage = h.images[0].onload, draws = h.draws;
  h.rig.destroy(); h.rig.destroy();
  assert.equal(h.document.count('visibilitychange'), 0);
  assert.equal(h.media.count('change'), 0);
  assert.equal(h.canvas.count('webglcontextlost'), 0);
  h.visibility(false); h.reduced(false);
  h.rig.setPaused(false); h.rig.setSuspended(false);
  lateFrame(70000); lateImage();
  assert.equal(h.frames.size, 0);
  assert.equal(h.draws, draws);
});

test('a rendering failure remains terminal across lifecycle and preference changes', () => {
  const h = createRuntime({failDraw: true}); h.load(); h.tick(0);
  assert.equal(h.avatar.dataset.rig, 'static-fallback');
  const draws = h.draws;
  h.visibility(true); h.visibility(false); h.reduced(true); h.reduced(false);
  h.rig.setPaused(true); h.rig.setPaused(false); h.rig.setSuspended(false);
  h.tick(50000);
  assert.equal(h.frames.size, 0);
  assert.equal(h.draws, draws);
  h.rig.destroy();
});
