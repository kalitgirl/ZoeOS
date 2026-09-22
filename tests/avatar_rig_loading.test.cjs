'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../zoeos_ui/web/rig.js'), 'utf8');

function createRuntime(options = {}) {
  const events = [];
  const classes = new Set();
  const images = [];
  const frames = new Map();
  const listeners = new Map();
  let nextFrame = 0;
  let error = 0;
  let contextLost = false;
  let uploads = 0;
  let draws = 0;
  const failures = { uploadError: false, drawError: false, ...options };
  const avatar = {
    dataset: {},
    classList: {
      add(name) { classes.add(name); events.push(`class:${name}`); },
      remove(name) { classes.delete(name); },
      contains(name) { return classes.has(name); },
    },
  };
  const gl = {
    NO_ERROR: 0,
    INVALID_OPERATION: 0x0502,
    CONTEXT_LOST_WEBGL: 0x9242,
    COMPILE_STATUS: 0x8b81,
    LINK_STATUS: 0x8b82,
    getShaderParameter: () => true,
    getProgramParameter: () => true,
    getAttribLocation: () => 0,
    getUniformLocation: () => ({}),
    isContextLost: () => contextLost,
    getError() {
      const result = error;
      error = 0;
      events.push(`gl-check:${result}`);
      return result;
    },
    texImage2D() {
      uploads += 1;
      events.push('upload');
      if (failures.uploadThrows) throw new Error('texture upload failed');
      if (failures.uploadError) error = gl.INVALID_OPERATION;
    },
    drawArrays() {
      draws += 1;
      events.push('draw');
      if (failures.drawError) error = gl.INVALID_OPERATION;
    },
  };
  for (const name of ['createShader', 'createProgram', 'createBuffer', 'createTexture']) {
    gl[name] = () => ({});
  }
  for (const name of [
    'shaderSource', 'compileShader', 'attachShader', 'linkProgram', 'useProgram',
    'enable', 'blendFunc', 'bindBuffer', 'bufferData', 'enableVertexAttribArray',
    'vertexAttribPointer', 'activeTexture', 'bindTexture', 'texParameteri',
    'uniform1i', 'pixelStorei', 'viewport', 'clearColor', 'clear',
  ]) gl[name] = () => {};
  for (const [index, name] of [
    'VERTEX_SHADER', 'FRAGMENT_SHADER', 'BLEND', 'SRC_ALPHA', 'ONE_MINUS_SRC_ALPHA',
    'ARRAY_BUFFER', 'STATIC_DRAW', 'FLOAT', 'TEXTURE0', 'TEXTURE_2D',
    'TEXTURE_WRAP_S', 'TEXTURE_WRAP_T', 'CLAMP_TO_EDGE', 'TEXTURE_MIN_FILTER',
    'TEXTURE_MAG_FILTER', 'LINEAR', 'UNPACK_FLIP_Y_WEBGL', 'RGBA', 'UNSIGNED_BYTE',
    'COLOR_BUFFER_BIT', 'DYNAMIC_DRAW', 'TRIANGLES',
  ].entries()) gl[name] = index + 1;

  const canvas = {
    width: 375,
    height: 690,
    dataset: {},
    getContext: () => options.noWebGL ? null : gl,
    addEventListener(name, callback) {
      const callbacks = listeners.get(name) || [];
      callbacks.push(callback);
      listeners.set(name, callbacks);
    },
    removeEventListener(name, callback) {
      listeners.set(name, (listeners.get(name) || []).filter(item => item !== callback));
    },
  };
  class MockImage {
    constructor() {
      this.width = this.naturalWidth = options.width ?? 125;
      this.height = this.naturalHeight = options.height ?? 230;
      this.complete = false;
      this.onload = null;
      this.onerror = null;
      images.push(this);
    }
    set src(value) {
      this.url = value;
      events.push(`image-src:${value}`);
      this.handlersBeforeSrc = typeof this.onload === 'function' && typeof this.onerror === 'function';
      if (options.cached) this.load();
    }
    get src() { return this.url; }
    load() {
      this.complete = true;
      if (this.onload) this.onload();
    }
  }
  const requestAnimationFrame = callback => {
    const id = ++nextFrame;
    frames.set(id, callback);
    return id;
  };
  const cancelAnimationFrame = id => frames.delete(id);
  const context = vm.createContext({
    document: { getElementById: id => ({ zoeAvatar: avatar, zoeCanvas: canvas })[id] },
    window: { matchMedia: () => ({ matches: false }), requestAnimationFrame, cancelAnimationFrame },
    Image: MockImage,
    requestAnimationFrame,
    cancelAnimationFrame,
    performance: { now: () => 0 },
    console: { warn() {}, error() {} },
  });
  const runtime = {
    avatar, images, frames, events, failures,
    destroy: () => context.window.ZoeMeshRig.destroy(),
    start: () => context.window.ZoeStartLegacyRig(),
    listenerCount: name => (listeners.get(name) || []).length,
    get uploads() { return uploads; },
    get draws() { return draws; },
    ready: () => classes.has('rig-ready'),
    run: () => vm.runInContext(source, context, { filename: 'rig.js' }),
    tick() {
      const pending = [...frames];
      frames.clear();
      for (const [, callback] of pending) callback(16);
    },
    loseContext() {
      contextLost = true;
      for (const callback of listeners.get('webglcontextlost') || []) {
        callback({ preventDefault() {} });
      }
    },
  };
  runtime.run();
  return runtime;
}

function expectFallback(runtime) {
  assert.equal(runtime.ready(), false, 'the static avatar must stay visible');
  assert.equal(runtime.avatar.dataset.rig, 'static-fallback');
  assert.equal(runtime.frames.size, 0, 'fallback must not keep an animation loop alive');
}

test('loads the canonical asset and hides the static avatar only after a successful draw', () => {
  const runtime = createRuntime();
  assert.equal(runtime.images.length, 1);
  assert.equal(runtime.images[0].src, '/assets/zoe_body.svg');
  assert.equal(runtime.ready(), false);
  assert.equal(runtime.draws, 0);
  runtime.images[0].load();
  runtime.tick();
  assert.equal(runtime.uploads, 1);
  assert.ok(runtime.draws >= 1);
  assert.equal(runtime.ready(), true);
  assert.equal(runtime.avatar.dataset.rig, 'mesh');
  assert.equal(runtime.frames.size, 1);
  const draw = runtime.events.indexOf('draw');
  const checked = runtime.events.indexOf('gl-check:0', draw);
  const ready = runtime.events.indexOf('class:rig-ready');
  assert.ok(checked > draw && ready > checked, 'readiness follows a draw checked for WebGL errors');
});

test('registers image handlers before assigning src, including synchronous cached loads', () => {
  const runtime = createRuntime({ cached: true });
  runtime.tick();
  assert.equal(runtime.images[0].handlersBeforeSrc, true);
  assert.equal(runtime.uploads, 1);
  assert.equal(runtime.ready(), true);
  assert.equal(runtime.frames.size, 1);
});

test('loading the rig script twice starts only one image load and animation loop', () => {
  const runtime = createRuntime();
  runtime.run();
  assert.equal(runtime.images.length, 1);
  runtime.images[0].load();
  runtime.tick();
  runtime.run();
  assert.equal(runtime.images.length, 1);
  assert.equal(runtime.uploads, 1);
  assert.equal(runtime.frames.size, 1);
  const previousDraws = runtime.draws;
  runtime.tick();
  assert.equal(runtime.draws, previousDraws + 1);
  assert.equal(runtime.frames.size, 1);
});

test('unavailable WebGL preserves the static avatar', () => {
  expectFallback(createRuntime({ noWebGL: true }));
});

test('an image load failure preserves the static avatar', () => {
  const runtime = createRuntime();
  assert.equal(typeof runtime.images[0].onerror, 'function');
  runtime.images[0].onerror(new Error('image unavailable'));
  expectFallback(runtime);
  assert.equal(runtime.uploads, 0);
});

for (const dimensions of [{ width: 0 }, { height: 0 }]) {
  test(`a zero ${Object.keys(dimensions)[0]} image does not replace the static avatar`, () => {
    const runtime = createRuntime(dimensions);
    runtime.images[0].load();
    runtime.tick();
    expectFallback(runtime);
    assert.equal(runtime.uploads, 0);
  });
}

for (const failure of ['uploadThrows', 'uploadError', 'drawError']) {
  test(`${failure} preserves the static avatar and stops animation`, () => {
    const runtime = createRuntime({ [failure]: true });
    assert.doesNotThrow(() => runtime.images[0].load());
    assert.doesNotThrow(() => runtime.tick());
    expectFallback(runtime);
    assert.equal(runtime.events.includes('class:rig-ready'), false);
  });
}

test('context loss restores the static avatar and cancels the pending frame', () => {
  const runtime = createRuntime();
  runtime.images[0].load();
  runtime.tick();
  assert.equal(runtime.ready(), true);
  const previousDraws = runtime.draws;
  runtime.loseContext();
  expectFallback(runtime);
  runtime.tick();
  assert.equal(runtime.draws, previousDraws);
});

test('an image arriving after context loss cannot restart rendering', () => {
  const runtime = createRuntime();
  runtime.loseContext();
  runtime.images[0].load();
  runtime.tick();
  expectFallback(runtime);
  assert.equal(runtime.draws, 0);
});

test('destroy cancels an active mesh loop and removes its listener exactly once', () => {
  const runtime = createRuntime();
  runtime.images[0].load(); runtime.tick();
  assert.equal(runtime.ready(), true); assert.equal(runtime.frames.size, 1);
  const lateFrame = [...runtime.frames.values()][0], draws = runtime.draws;
  runtime.destroy(); runtime.destroy();
  expectFallback(runtime);
  assert.equal(runtime.listenerCount('webglcontextlost'), 0);
  assert.equal(runtime.images[0].onload, null); assert.equal(runtime.images[0].onerror, null);
  lateFrame(32); runtime.tick(); runtime.start(); runtime.run();
  expectFallback(runtime);
  assert.equal(runtime.draws, draws); assert.equal(runtime.images.length, 1);
});

test('destroy before image completion prevents late callbacks or startup from reviving the mesh', () => {
  const runtime = createRuntime(), image = runtime.images[0];
  const lateLoad = image.onload;
  runtime.destroy();
  assert.equal(image.onload, null); assert.equal(image.onerror, null);
  image.load(); lateLoad(); runtime.start(); runtime.run(); runtime.tick();
  expectFallback(runtime);
  assert.equal(runtime.listenerCount('webglcontextlost'), 0);
  assert.equal(runtime.uploads, 0); assert.equal(runtime.draws, 0);
  assert.equal(runtime.images.length, 1);
});
