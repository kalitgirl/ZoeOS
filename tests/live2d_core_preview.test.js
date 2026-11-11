'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const Preview = require('../zoeos_ui/web/live2d-core-preview.js');

function fixture(change = () => {}) {
  const calls = [], resources = {shader: [], program: [], buffer: [], texture: []};
  let next = 0, error = 0, lost = false;
  const gl = {};
  const constants = ['NO_ERROR', 'VERTEX_SHADER', 'FRAGMENT_SHADER', 'COMPILE_STATUS', 'LINK_STATUS',
    'MAX_TEXTURE_SIZE', 'TEXTURE_2D', 'UNPACK_FLIP_Y_WEBGL', 'UNPACK_PREMULTIPLY_ALPHA_WEBGL',
    'RGBA', 'UNSIGNED_BYTE', 'TEXTURE_MIN_FILTER', 'TEXTURE_MAG_FILTER', 'NEAREST', 'TEXTURE_WRAP_S',
    'TEXTURE_WRAP_T', 'CLAMP_TO_EDGE', 'DEPTH_TEST', 'CULL_FACE', 'SCISSOR_TEST', 'BLEND', 'FUNC_ADD',
    'ONE', 'ONE_MINUS_SRC_ALPHA', 'COLOR_BUFFER_BIT', 'TEXTURE0', 'ARRAY_BUFFER', 'ELEMENT_ARRAY_BUFFER',
    'STREAM_DRAW', 'STATIC_DRAW', 'FLOAT', 'TRIANGLES', 'UNSIGNED_SHORT'];
  constants.forEach((name, i) => { gl[name] = i; });
  for (const kind of Object.keys(resources)) {
    const suffix = kind[0].toUpperCase() + kind.slice(1);
    gl[`create${suffix}`] = () => { const handle = {kind, id: ++next}; resources[kind].push(handle); return handle; };
    gl[`delete${suffix}`] = handle => calls.push([`delete${suffix}`, handle]);
  }
  for (const name of ['shaderSource', 'compileShader', 'attachShader', 'linkProgram', 'useProgram',
    'bindTexture', 'pixelStorei', 'texImage2D', 'texParameteri', 'viewport', 'disable', 'enable',
    'blendEquation', 'blendFuncSeparate', 'colorMask', 'clearColor', 'clear', 'uniform4f', 'uniform1f',
    'uniform1i', 'activeTexture', 'enableVertexAttribArray', 'bindBuffer', 'bufferData',
    'vertexAttribPointer', 'drawElements']) gl[name] = (...args) => calls.push([name, ...args]);
  gl.getShaderParameter = () => true;
  gl.getProgramParameter = () => true;
  gl.getAttribLocation = (_, name) => name === 'a_position' ? 0 : 1;
  gl.getUniformLocation = (_, name) => name;
  gl.getParameter = () => 8192;
  gl.getError = () => { const value = error; error = 0; return value; };
  gl.isContextLost = () => lost;
  gl.getExtension = name => name === 'WEBGL_lose_context' ? {loseContext() { lost = true; calls.push(['loseContext']); }} : null;
  const canvas = {width: 0, height: 0, getContext(name, settings) { calls.push(['getContext', name, settings]); return gl; }};
  const moc = {_release() { calls.push(['mocRelease']); }};
  const model = {
    parameters: {count: 3, ids: ['ParamAngleX', 'ParamBreath', 'ParamMouthOpenY'],
      values: new Float32Array([0, 0, 0]), minimumValues: new Float32Array([-12, 0, 0]),
      maximumValues: new Float32Array([12, 1, 1]), defaultValues: new Float32Array([0, 0, 0])},
    parts: {count: 2, ids: ['Body', 'Hair'], opacities: new Float32Array([1, 1])},
    drawables: {count: 2, ids: ['BodyMesh', 'HairMesh'], textureIndices: new Int32Array([0, 1]),
      constantFlags: new Uint8Array([0, 4]), maskCounts: new Int32Array([0, 0]),
      dynamicFlags: new Uint8Array([1, 1]), opacities: new Float32Array([1, 1]),
      drawOrders: new Int32Array([1, 0]), renderOrders: new Int32Array([1, 0]),
      vertexPositions: [new Float32Array([0, 0, 1, 0, 0, 1]), new Float32Array([1, 0, 2, 0, 1, 1])],
      vertexUvs: [new Float32Array([0, 0, 1, 0, 0, 1]), new Float32Array([0, 0, 1, 0, 0, 1])],
      indices: [new Uint16Array([0, 1, 2]), new Uint16Array([0, 1, 2])],
      multiplyColors: new Float32Array([1, 1, 1, 1, 1, 1, 1, 1]), screenColors: new Float32Array(8)},
    canvasinfo: {CanvasWidth: 450, CanvasHeight: 1024, CanvasOriginX: 225, CanvasOriginY: 512, PixelsPerUnit: 450},
    offscreens: {count: 0},
    update() {
      calls.push(['modelUpdate']);
      this.drawables.vertexPositions[0][0] = this.parameters.values[0];
      this.drawables.opacities.set(this.parts.opacities);
    },
    release() { calls.push(['modelRelease']); },
  };
  let checked = null;
  const core = {Moc: {hasMocConsistency(bytes) { checked = bytes; calls.push(['consistency']); return 1; },
    fromArrayBuffer(bytes) { assert.equal(bytes, checked); calls.push(['mocCreate']); return moc; }},
  Model: {fromMoc(value) { assert.equal(value, moc); calls.push(['modelCreate']); return model; }}};
  const options = {core, canvas, modelBytes: new Uint8Array([77, 79, 67, 51]),
    textureImages: [{width: 10, height: 20}, {naturalWidth: 30, naturalHeight: 40, complete: true}],
    allowedParameterIds: ['ParamAngleX', 'ParamBreath']};
  const result = {calls, resources, gl, core, model, options, canvas,
    setError(value) { error = value; }, getCheckedBytes() { return Array.from(new Uint8Array(checked)); }};
  change(result); return result;
}
function released(f) {
  assert.equal(f.calls.filter(call => call[0] === 'modelRelease').length, 1);
  assert.equal(f.calls.filter(call => call[0] === 'mocRelease').length, 1);
  for (const [kind, acquired] of Object.entries(f.resources)) {
    const suffix = kind[0].toUpperCase() + kind.slice(1);
    assert.deepEqual(f.calls.filter(call => call[0] === `delete${suffix}`).map(call => call[1]), acquired);
  }
}

test('actual model tables define parameters, parts and drawables, with source readiness kept pending', () => {
  const f = fixture(), preview = Preview.createPreview(f.options), actual = preview.enumerate();
  assert.equal(actual.consistencyChecked, true);
  assert.equal(actual.parameters[0].max, 12);
  assert.equal(actual.parameters[2].active, false);
  assert.deepEqual(actual.parts.map(part => part.id), ['Body', 'Hair']);
  assert.deepEqual(actual.drawables.map(mesh => mesh.id), ['BodyMesh', 'HairMesh']);
  assert.equal(actual.artworkReady, false); assert.equal(actual.activationReady, false);
  assert.ok(Object.isFrozen(actual.parameters));
  preview.dispose(); released(f);
});

test('consistency failure never instantiates a model or allocates graphics', () => {
  const f = fixture(f => { f.core.Moc.hasMocConsistency = () => 0; });
  assert.throws(() => Preview.createPreview(f.options), /moc_consistency/);
  assert.equal(f.calls.filter(call => ['mocCreate', 'modelCreate', 'getContext'].includes(call[0])).length, 0);
});

test('a byte subview supplies only its exact contents to Core', () => {
  const f = fixture(f => { f.options.modelBytes = new Uint8Array([90, 77, 79, 67, 51, 91]).subarray(1, 5); });
  const preview = Preview.createPreview(f.options);
  assert.deepEqual(f.getCheckedBytes(), [77, 79, 67, 51]); preview.dispose();
});

test('active finite parameter changes clamp to actual ranges and drive Core geometry', () => {
  const f = fixture(), preview = Preview.createPreview(f.options);
  assert.equal(preview.setParameter('ParamAngleX', 200), true);
  assert.equal(preview.snapshot().parameters.ParamAngleX, 12);
  preview.update(0.016); assert.equal(f.model.drawables.vertexPositions[0][0], 12);
  assert.equal(preview.setParameter('ParamAngleX', -200), true);
  preview.update(); assert.equal(f.model.drawables.vertexPositions[0][0], -12);
  const before = preview.snapshot();
  for (const [id, value] of [['ParamAngleX', NaN], ['ParamAngleX', Infinity], ['ParamAngleX', '2'],
    ['Unknown', 1], ['ParamMouthOpenY', 1]]) assert.equal(preview.setParameter(id, value), false);
  assert.deepEqual(preview.snapshot(), before);
  assert.throws(() => preview.update(-1), /delta_seconds/);
  assert.throws(() => preview.update(NaN), /delta_seconds/); preview.dispose();
});

test('each reserved facial parameter is rejected as an active binding', () => {
  for (const id of Preview.inactiveParameterIds) {
    const f = fixture(f => { f.options.allowedParameterIds.push(id); });
    assert.throws(() => Preview.createPreview(f.options), /inactive_facial_parameter/);
    assert.equal(f.calls.length, 0);
  }
});

test('unavailable, duplicate or invalid active IDs cannot silently create controls', () => {
  for (const allowed of [['Unknown'], ['ParamAngleX', 'ParamAngleX'], ['bad id'], null]) {
    const f = fixture(f => { f.options.allowedParameterIds = allowed; });
    assert.throws(() => Preview.createPreview(f.options), /allowed_parameter/);
    if (allowed?.[0] === 'Unknown') released(f);
  }
});

test('part opacity is applied through Core, clamped, and reset with actual defaults', () => {
  const f = fixture(), preview = Preview.createPreview(f.options);
  assert.equal(preview.setPartOpacity('Hair', -1), true); preview.update();
  assert.equal(f.model.drawables.opacities[1], 0);
  assert.equal(preview.render().renderedDrawables, 1);
  assert.equal(preview.setPartOpacity('Unknown', 0), false);
  assert.equal(preview.setPartOpacity('Body', NaN), false);
  preview.setParameter('ParamAngleX', 4); preview.reset();
  assert.equal(preview.snapshot().parameters.ParamAngleX, 0);
  assert.deepEqual(preview.snapshot().partOpacities, {Body: 1, Hair: 1}); preview.dispose();
});

test('rendering uses actual render order, current vertex buffers and premultiplied blending', () => {
  const f = fixture(), preview = Preview.createPreview(f.options);
  f.calls.length = 0; preview.render();
  const pos = f.calls.filter(call => call[0] === 'bufferData' && call[1] === f.gl.ARRAY_BUFFER && call[3] === f.gl.STREAM_DRAW);
  assert.equal(pos[0][2], f.model.drawables.vertexPositions[1]);
  assert.equal(pos[1][2], f.model.drawables.vertexPositions[0]);
  assert.deepEqual(f.calls.find(call => call[0] === 'blendFuncSeparate').slice(1),
    [f.gl.ONE, f.gl.ONE_MINUS_SRC_ALPHA, f.gl.ONE, f.gl.ONE_MINUS_SRC_ALPHA]);
  assert.deepEqual(f.calls.find(call => call[0] === 'uniform4f' && call[1] === 'u_canvas').slice(2), [450, 1024, 225, 512]);
  assert.equal(f.calls.filter(call => call[0] === 'drawElements').length, 2);
  preview.dispose();
});

test('nonuniform canvas resize letterboxes instead of stretching model proportions', () => {
  const f = fixture(), preview = Preview.createPreview(f.options); f.calls.length = 0;
  assert.deepEqual(preview.resize(900, 1024), {width: 900, height: 1024}); preview.render();
  assert.deepEqual(f.calls.filter(call => call[0] === 'viewport').at(-1).slice(1), [225, 0, 450, 1024]);
  assert.throws(() => preview.resize(0, 1), /canvas_size/);
  assert.throws(() => preview.resize(100.5, 200), /canvas_size/); preview.dispose();
});

test('computed Core opacity accepts one-ULP interpolation roundoff while rejecting invalid values', () => {
  const f = fixture(), preview = Preview.createPreview(f.options);
  f.model.drawables.opacities[0] = 1.0000001192092896;
  f.calls.length = 0;
  assert.equal(preview.render().renderedDrawables, 2);
  assert.equal(f.calls.filter(call => call[0] === 'uniform1f' && call[1] === 'u_opacity').at(-1)[2], 1);
  f.model.drawables.opacities[0] = -0.0000005;
  assert.equal(preview.render().renderedDrawables, 1);
  for (const value of [1.000002, -0.000002, NaN, Infinity]) {
    f.model.drawables.opacities[0] = value;
    assert.throws(() => preview.render(), /drawable_state/);
  }
  preview.dispose();
});

test('unsupported masks, blend modes and offscreens release all acquired resources', () => {
  const cases = [f => { f.model.drawables.maskCounts[0] = 1; },
    f => { f.model.drawables.constantFlags[0] = 1; }, f => { f.model.drawables.constantFlags[0] = 2; },
    f => { f.model.drawables.constantFlags[0] = 8; }, f => { f.model.offscreens.count = 1; }];
  for (const change of cases) {
    const f = fixture(change); assert.throws(() => Preview.createPreview(f.options), /unsupported_/); released(f);
  }
});

test('bad Core tables, geometry and texture dependencies fail rather than drawing partial results', () => {
  const cases = [f => { f.model.parameters.maximumValues[0] = NaN; },
    f => { f.model.parameters.minimumValues[0] = 13; },
    f => { f.model.parameters.ids[1] = f.model.parameters.ids[0]; },
    f => { f.model.drawables.textureIndices[0] = 2; },
    f => { f.model.drawables.indices[0][1] = 99; },
    f => { f.model.drawables.vertexPositions[0][1] = Infinity; },
    f => { f.model.drawables.vertexUvs[0] = new Float32Array(2); },
    f => { f.options.textureImages[1].naturalWidth = 0; },
    f => { f.options.textureImages[1].complete = false; }];
  for (const change of cases) {
    const f = fixture(change); assert.throws(() => Preview.createPreview(f.options), /invalid_cubism_preview:/); released(f);
  }
});

test('allocation and shader failures clean up even partway through initialization', () => {
  const cases = [f => { f.gl.getShaderParameter = () => false; },
    f => { f.gl.getProgramParameter = () => false; }, f => { f.gl.createBuffer = () => null; },
    f => { f.gl.texImage2D = () => { throw new Error('texture upload rejected'); }; },
    f => { f.canvas.getContext = () => null; }];
  for (const change of cases) {
    const f = fixture(change); assert.throws(() => Preview.createPreview(f.options)); released(f);
  }
});

test('render catches unsupported runtime state or context errors and dispose stays idempotent', () => {
  const f = fixture(), preview = Preview.createPreview(f.options);
  f.model.drawables.maskCounts[0] = 1;
  assert.throws(() => preview.render(), /unsupported_masks/);
  f.model.drawables.maskCounts[0] = 0; f.setError(99);
  assert.throws(() => preview.render(), /webgl_error/);
  preview.dispose(); preview.dispose(); released(f);
  for (const method of [() => preview.enumerate(), () => preview.setParameter('ParamAngleX', 1),
    () => preview.setPartOpacity('Body', 1), () => preview.update(), () => preview.render(),
    () => preview.resize(10, 10), () => preview.snapshot(), () => preview.reset()]) assert.throws(method, /disposed/);
});

test('all resource releases are attempted if a Core release raises', () => {
  const f = fixture(f => { f.model.release = () => { f.calls.push(['modelRelease']); throw Error('release failure'); }; });
  const preview = Preview.createPreview(f.options);
  assert.throws(() => preview.dispose(), /release failure/); released(f);
  assert.equal(f.calls.filter(call => call[0] === 'loseContext').length, 0);
  preview.dispose();
});

test('normal disposal preserves the host context for another preview on the same canvas', () => {
  const f = fixture();
  const first = Preview.createPreview(f.options); first.dispose();
  assert.equal(f.gl.isContextLost(), false);
  const second = Preview.createPreview(f.options);
  assert.equal(second.render().renderedDrawables, 2);
  second.dispose();
  assert.equal(f.calls.filter(call => call[0] === 'modelRelease').length, 2);
  assert.equal(f.calls.filter(call => call[0] === 'mocRelease').length, 2);
  assert.equal(f.calls.filter(call => call[0] === 'loseContext').length, 0);
});
