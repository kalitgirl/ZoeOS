'use strict';

// Test the delivered authoring evaluator independently of the room avatar.
// Numeric expectations describe visible geometry rather than mirroring its math.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const {validatePackage, createState, matrixFor, interpolateEffects, mount} = require('../zoeos_ui/web/live2d-authoring.js');

const PACKAGE = path.resolve(__dirname, '../zoeos_ui/assets/live2d/zoe/authoring.json');
const DEGREES = 180 / Math.PI;
const defaults = {rotation: 0, translate_x: 0, translate_y: 0, scale_x: 1, scale_y: 1, opacity: 1};
const clone = value => JSON.parse(JSON.stringify(value));

function fixture() {
  const layer = (id, deformer, drawOrder) => ({
    id, name: id === 'head' ? 'Head' : 'Arm', url: `/assets/live2d/zoe/layers/${id}.png`,
    part: id, draw_order: drawOrder, deformer_id: deformer, bounds: [0, 0, 50, 50],
    source_asset_ids: [], mesh: {vertices: [[0, 0], [50, 0], [0, 50]], triangles: [[0, 1, 2]]},
    content_status: 'source_cutout', limitations: [],
  });
  const angle = (id, name, source, deformer) => ({
    id, name, min: -90, max: 90, default: 0, step: 1,
    source: {path: source, scale: DEGREES, offset: 0},
    keyforms: [-90, 90].map(value => ({value, effects: [{deformer_id: deformer, rotation: value}]})),
  });
  return {
    schema_version: 1, model_id: 'zoe-authoring-test', name: 'Authoring test model',
    status: 'authoring_draft', compiled_model: null, canvas: {width: 450, height: 1024},
    layers: [layer('head', 'head-turn', 1), layer('arm', 'arm-turn', 2)],
    deformers: [
      {id: 'body', name: 'Body', parent: null, type: 'warp', pivot: [0, 0]},
      {id: 'head-turn', name: 'Head turn', parent: 'body', type: 'rotation', pivot: [10, 0]},
      {id: 'arm-turn', name: 'Arm turn', parent: 'head-turn', type: 'rotation', pivot: [20, 0]},
    ],
    parameters: [
      {id: 'ParamBodyX', name: 'Body position', min: -1, max: 1, default: 0, step: .01,
        source: {path: 'motion.yaw', scale: 1, offset: 0}, keyforms: [
          {value: -1, effects: [{deformer_id: 'body', translate_x: -10, opacity: .4}]},
          {value: 0, effects: [{deformer_id: 'body'}]},
          {value: 1, effects: [{deformer_id: 'body', translate_x: 10, opacity: .6}]},
        ]},
      angle('ParamAngleZ', 'Head rotation', 'pose.headTilt', 'head-turn'),
      angle('ParamArmZ', 'Arm rotation', 'pose.armSwing', 'arm-turn'),
      {id: 'ParamBreath', name: 'Breathing', min: 0, max: 1, default: 0, step: .01,
        source: {path: 'pose.breath', scale: 300, offset: .1}, keyforms: [
          {value: 0, effects: [{deformer_id: 'body'}]},
          {value: 1, effects: [{deformer_id: 'body', scale_x: 1.2, scale_y: 1.1}]},
        ]},
      {id: 'ParamHeadOpacity', name: 'Head opacity', min: 0, max: 1, default: 1, step: .01,
        source: {path: 'pose.headOpacity', scale: 1, offset: 0}, keyforms: [
          {value: 0, effects: [{deformer_id: 'head-turn', opacity: 0}]},
          {value: 1, effects: [{deformer_id: 'head-turn', opacity: 1}]},
        ]},
    ],
  };
}

function close(actual, expected, label = 'value', tolerance = 1e-9) {
  assert.ok(Number.isFinite(actual), `${label} must be finite`);
  assert.ok(Math.abs(actual - expected) < tolerance, `${label}: expected ${expected}, got ${actual}`);
}
function closeMatrix(actual, expected) {
  assert.equal(actual.length, 6);
  actual.forEach((value, index) => close(value, expected[index], `matrix[${index}]`));
}
function point(matrix, x, y) {
  return [matrix[0] * x + matrix[2] * y + matrix[4], matrix[1] * x + matrix[3] * y + matrix[5]];
}

// Mount the delivered frontend against the real manifest and registry. Image
// doubles record source URLs/dimensions; real PNG pixels are checked above and
// by the browser/Python checks. No new artwork is synthesized by this harness.
function authoringHarness(manifest = JSON.parse(fs.readFileSync(PACKAGE, 'utf8'))) {
  const registry = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../zoeos_ui/assets/approved/registry.json'), 'utf8'));
  class Target {
    constructor() { this.listeners = new Map(); }
    addEventListener(type, callback) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(callback); }
    emit(type, detail) { for (const callback of this.listeners.get(type) || []) callback({type, detail}); }
  }
  class Element extends Target {
    constructor(id = '', tag = 'div') { super(); this.id = id; this.tagName = tag; this.children = []; this.hidden = false; this.disabled = false; this.checked = false; this.value = ''; this._text = ''; }
    append(...children) { this.children.push(...children); }
    appendChild(child) { this.children.push(child); return child; }
    replaceChildren(...children) { this.children = [...children]; this._text = ''; }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  }
  const elements = new Map();
  for (const id of ['live2DAuthoringPanel', 'live2DAuthoringCanvas', 'live2DLayerSelect', 'live2DLayerVisible',
    'live2DLayerIsolate', 'live2DShowMesh', 'live2DFollowPose', 'live2DParameters', 'live2DAuthoringStatus',
    'live2DAuthoringRetry', 'live2DDeformerTree', 'live2DLayerDetails', 'live2DLayerDownload', 'live2DModelName',
    'live2DDownloads', 'live2DPSDDownload', 'live2DResetPose', 'live2DUsePose']) elements.set(id, new Element(id));
  let draws = [], transform = [1, 0, 0, 1, 0, 0]; const stack = [];
  const context = {
    globalAlpha: 1, setTransform(...matrix) { transform = matrix; }, clearRect() { draws = []; },
    save() { stack.push({transform: [...transform], alpha: this.globalAlpha}); },
    restore() { const previous = stack.pop(); transform = previous.transform; this.globalAlpha = previous.alpha; },
    drawImage(image, ...bounds) { draws.push({url: image.src, bounds, matrix: [...transform], opacity: this.globalAlpha}); },
    beginPath() {}, moveTo() {}, lineTo() {}, closePath() {}, stroke() {},
  };
  elements.get('live2DAuthoringCanvas').getContext = () => context;
  const find = id => {
    if (elements.has(id)) return elements.get(id);
    const visit = node => node.id === id ? node : node.children.map(visit).find(Boolean);
    for (const node of elements.values()) { const found = visit(node); if (found) return found; }
    return null;
  };
  const document = new Target();
  Object.assign(document, {body: {dataset: {zoeView: 'settings'}}, hidden: false,
    getElementById: find, createElement: tag => new Element('', tag)});
  const imageRequests = [], fetches = [], rigState = {motion: {yaw: .25}, pose: {headTilt: .02}};
  const root = new Target();
  Object.assign(root, {document, ZoeMotionRig: {snapshot: () => rigState},
    ZoeModelAssets: {get: id => registry.assets.find(asset => asset.id === id) || null},
    fetch: async url => { fetches.push(url); return {ok: true, json: async () => clone(manifest)}; },
    Image: class {
      set src(url) {
        this._src = url; imageRequests.push(url);
        const layer = manifest.layers.find(item => item.url === url);
        if (!layer) throw new Error(`Unexpected authoring image ${url}`);
        this.naturalWidth = layer.bounds[2]; this.naturalHeight = layer.bounds[3];
        queueMicrotask(() => this.onload());
      }
      get src() { return this._src; }
    },
    MutationObserver: class { observe() {} }, requestAnimationFrame() { throw new Error('This inspection must not start animation'); }, cancelAnimationFrame() {},
  });
  mount(root);
  return {root, manifest, registry, imageRequests, fetches, rigState, element: find,
    api: root.ZoeLive2DAuthoring, drawing: () => clone(draws),
    selectSource(detail) { root.emit('zoe:model-asset-selected', detail); }};
}

test('the actual package validates and references existing PNG layers with an alpha channel', () => {
  assert.ok(fs.existsSync(PACKAGE), 'the authoring package is a required deliverable');
  const manifest = JSON.parse(fs.readFileSync(PACKAGE, 'utf8'));
  assert.equal(validatePackage(manifest), manifest);
  assert.equal(manifest.status, 'authoring_draft');
  assert.equal(manifest.compiled_model, null);
  assert.ok(manifest.layers.length > 0);
  assert.ok(manifest.parameters.length > 0);
  for (const layer of manifest.layers) {
    const file = path.resolve(__dirname, '../zoeos_ui', layer.url.replace(/^\//, ''));
    const png = fs.readFileSync(file);
    assert.deepEqual([...png.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10], layer.id);
    assert.equal(png.toString('ascii', 12, 16), 'IHDR');
    assert.ok([4, 6].includes(png[25]), `${layer.id} must use grayscale-alpha or RGBA PNG pixels`);
    assert.ok(layer.mesh.vertices.length >= 3);
    assert.ok(layer.mesh.triangles.length > 0);
  }
});

test('valid authoring geometry and safe source mappings are accepted', () => {
  const manifest = fixture();
  assert.equal(validatePackage(manifest), manifest);
});

for (const [name, corrupt] of [
  ['a layer URL outside the package', m => { m.layers[0].url = 'https://example.invalid/head.png'; }],
  ['a traversing layer URL', m => { m.layers[0].url = '/assets/live2d/zoe/layers/../head.png'; }],
  ['duplicate layer IDs', m => { m.layers[1].id = m.layers[0].id; }],
  ['an unknown layer deformer', m => { m.layers[0].deformer_id = 'missing'; }],
  ['an unknown parent deformer', m => { m.deformers[1].parent = 'missing'; }],
  ['a deformer parent cycle', m => { m.deformers[0].parent = 'arm-turn'; }],
  ['an out-of-range triangle index', m => { m.layers[0].mesh.triangles[0][2] = 3; }],
  ['bounds outside the authoring canvas', m => { m.layers[0].bounds = [440, 0, 50, 50]; }],
  ['a nonfinite parameter limit', m => { m.parameters[0].max = Infinity; }],
  ['empty keyforms for an enabled parameter', m => { m.parameters[0].keyforms = []; }],
  ['a source outside motion and pose', m => { m.parameters[0].source.path = 'window.location'; }],
  ['a compiled runtime claim', m => { m.compiled_model = '/assets/model.moc3'; }],
]) {
  test(`package validation rejects ${name}`, () => {
    const manifest = fixture(); corrupt(manifest);
    assert.throws(() => validatePackage(manifest));
  });
}

test('keyforms interpolate midpoints, preserve defaults and clamp at the authored endpoints', () => {
  const parameter = fixture().parameters[0];
  assert.deepEqual(interpolateEffects(parameter, 0).body, defaults);
  const positive = interpolateEffects(parameter, .5).body;
  close(positive.translate_x, 5);
  close(positive.opacity, .8);
  const negative = interpolateEffects(parameter, -.5).body;
  close(negative.translate_x, -5);
  close(negative.opacity, .7);
  assert.deepEqual(interpolateEffects(parameter, -10).body, {...defaults, translate_x: -10, opacity: .4});
  assert.deepEqual(interpolateEffects(parameter, 10).body, {...defaults, translate_x: 10, opacity: .6});
});

test('missing endpoint effects blend toward the identity transform', () => {
  const parameter = {id: 'ParamAngleZ', min: 0, max: 1, default: 0, keyforms: [
    {value: 0, effects: []},
    {value: 1, effects: [{deformer_id: 'head-turn', rotation: 60, translate_y: 8, scale_x: 1.2, opacity: .4}]},
  ]};
  const halfway = interpolateEffects(parameter, .5)['head-turn'];
  close(halfway.rotation, 30); close(halfway.translate_y, 4);
  close(halfway.scale_x, 1.1); close(halfway.scale_y, 1); close(halfway.opacity, .7);
});

test('facial controls awaiting painted layers stay reserved and preserve their defaults', () => {
  const manifest = fixture();
  const reserved = {
    id: 'ParamEyeLOpen', name: 'Left eye open', min: 0, max: 1, default: 1, step: .01,
    source: {path: 'pose.eyeLeftOpen', scale: 1, offset: 0},
    preview_support: 'requires_paint', keyforms: [],
  };
  manifest.parameters.push(reserved);
  assert.equal(validatePackage(manifest), manifest, 'reserved controls may have no authored keyforms');
  assert.deepEqual(interpolateEffects(reserved, 0), {});
  const state = createState(manifest), before = state.snapshot();
  assert.equal(state.setParameter('ParamEyeLOpen', 0), false);
  assert.deepEqual(state.snapshot(), before);
  assert.equal(state.capturePose({pose: {eyeLeftOpen: 0}}), false);
  assert.deepEqual(state.snapshot(), before);
  assert.equal(state.capturePose({motion: {yaw: .5}, pose: {eyeLeftOpen: 0}}), true);
  assert.equal(state.snapshot().parameters.ParamEyeLOpen, 1, 'normal pose capture cannot enable an unpainted eye layer');
  close(state.snapshot().parameters.ParamBodyX, .5);
  state.reset();
  assert.equal(state.snapshot().parameters.ParamEyeLOpen, 1);
});

test('reserved facial parameters cannot apply effects to existing body artwork', () => {
  const manifest = fixture();
  const reserved = {
    id: 'ParamEyeLOpen', name: 'Left eye open', min: 0, max: 1, default: 1, step: .01,
    source: {path: 'pose.eyeLeftOpen', scale: 1, offset: 0}, preview_support: 'requires_paint',
    keyforms: [
      {value: 0, effects: [{deformer_id: 'head-turn', rotation: -60, scale_y: .5}]},
      {value: 1, effects: [{deformer_id: 'head-turn', rotation: 60, scale_y: 1.5}]},
    ],
  };
  manifest.parameters.push(reserved);
  validatePackage(manifest);
  for (const value of [0, .5, 1]) assert.deepEqual(interpolateEffects(reserved, value), {});
  const state = createState(manifest);
  closeMatrix(matrixFor(manifest, state.snapshot(), 'head').matrix, [1, 0, 0, 1, 0, 0]);
  closeMatrix(matrixFor(manifest, state.snapshot(), 'arm').matrix, [1, 0, 0, 1, 0, 0]);
});

test('neutral parameters produce identity transforms for every layer', () => {
  const manifest = fixture(), state = createState(manifest);
  for (const layer of manifest.layers) {
    const transformed = matrixFor(manifest, state.snapshot(), layer.id);
    closeMatrix(transformed.matrix, [1, 0, 0, 1, 0, 0]);
    close(transformed.opacity, 1);
  }
  assert.equal(matrixFor(manifest, state.snapshot(), 'missing-layer'), null);
});

test('parent translation and rotations reach descendants while retaining their authored pivots', () => {
  const manifest = fixture(), state = createState(manifest);
  state.setParameter('ParamBodyX', .5);
  state.setParameter('ParamAngleZ', 90);
  const head = matrixFor(manifest, state.snapshot(), 'head');
  closeMatrix(head.matrix, [0, 1, -1, 0, 15, -10]);
  const pivot = point(head.matrix, 10, 0);
  close(pivot[0], 15); close(pivot[1], 0);
  const originalArm = matrixFor(manifest, state.snapshot(), 'arm');
  closeMatrix(originalArm.matrix, head.matrix);
  state.setParameter('ParamArmZ', 90);
  const arm = matrixFor(manifest, state.snapshot(), 'arm');
  closeMatrix(arm.matrix, [-1, 0, 0, -1, 35, 10]);
  const armPivot = point(arm.matrix, 20, 0);
  close(armPivot[0], 15); close(armPivot[1], 10);
  closeMatrix(matrixFor(manifest, state.snapshot(), 'head').matrix, head.matrix);
});

test('scale interpolation affects descendants and inherited opacity multiplies', () => {
  const manifest = fixture(), state = createState(manifest);
  state.setParameter('ParamBreath', .5);
  closeMatrix(matrixFor(manifest, state.snapshot(), 'arm').matrix, [1.1, 0, 0, 1.05, 0, 0]);
  state.setParameter('ParamBodyX', .5);
  state.setParameter('ParamHeadOpacity', .5);
  close(matrixFor(manifest, state.snapshot(), 'head').opacity, .4);
  close(matrixFor(manifest, state.snapshot(), 'arm').opacity, .4);
});

test('parameter controls clamp finite values and reject invalid edits without losing the current pose', () => {
  const state = createState(fixture());
  assert.equal(state.setParameter('ParamAngleZ', 900), true);
  assert.equal(state.snapshot().parameters.ParamAngleZ, 90);
  assert.equal(state.setParameter('ParamAngleZ', -900), true);
  assert.equal(state.snapshot().parameters.ParamAngleZ, -90);
  const before = state.snapshot();
  for (const value of [NaN, Infinity, -Infinity, undefined, null, '15']) {
    assert.equal(state.setParameter('ParamAngleZ', value), false);
    assert.deepEqual(state.snapshot(), before);
  }
  assert.equal(state.setParameter('missing-parameter', 30), false);
  assert.deepEqual(state.snapshot(), before);
  state.reset();
  assert.deepEqual(state.snapshot().parameters, {
    ParamBodyX: 0, ParamAngleZ: 0, ParamArmZ: 0, ParamBreath: 0, ParamHeadOpacity: 1,
  });
});

test('layer controls and detached snapshots keep caller edits out of the authoring state', () => {
  const manifest = fixture(), original = clone(manifest), state = createState(manifest);
  assert.equal(state.setLayerVisible('arm', false), true);
  assert.equal(state.snapshot().visibleLayers.arm, false);
  assert.equal(state.snapshot().visibleLayers.head, true);
  assert.equal(state.setLayerVisible('missing-layer', false), false);
  const snapshot = state.snapshot();
  snapshot.parameters.ParamAngleZ = 80;
  snapshot.visibleLayers.head = false;
  assert.equal(state.snapshot().parameters.ParamAngleZ, 0);
  assert.equal(state.snapshot().visibleLayers.head, true);
  state.setParameter('ParamAngleZ', 45);
  state.reset();
  assert.equal(state.snapshot().parameters.ParamAngleZ, 0);
  assert.equal(state.snapshot().visibleLayers.arm, false, 'resetting a pose preserves intentional layer visibility');
  assert.deepEqual(manifest, original, 'editing a preview must leave its package immutable');
});

test('current-pose capture converts radians, applies source scale and offset, and preserves absent fields', () => {
  const state = createState(fixture());
  const pose = {motion: {yaw: .5}, pose: {headTilt: Math.PI / 4, armSwing: -Math.PI / 6, breath: .002}};
  const original = clone(pose);
  assert.equal(state.capturePose(pose), true);
  const values = state.snapshot().parameters;
  close(values.ParamBodyX, .5); close(values.ParamAngleZ, 45); close(values.ParamArmZ, -30);
  close(values.ParamBreath, .7); close(values.ParamHeadOpacity, 1);
  assert.deepEqual(pose, original, 'sampling the room rig never edits its snapshot');
  assert.equal(state.capturePose({pose: {headTilt: Math.PI}}), true);
  assert.equal(state.snapshot().parameters.ParamAngleZ, 90);
  close(state.snapshot().parameters.ParamBodyX, .5);
  close(state.snapshot().parameters.ParamArmZ, -30);
  const before = state.snapshot();
  for (const snapshot of [null, {}, {motion: {yaw: NaN}, pose: {headTilt: Infinity}}]) {
    assert.equal(state.capturePose(snapshot), false);
    assert.deepEqual(state.snapshot(), before);
  }
});

test('registered facial source selections inspect existing regions without replacing art or enabling animation', async () => {
  const h = authoringHarness(); await h.api.load();
  const sources = h.registry.assets.filter(asset => asset.asset_family === 'facial_part');
  assert.equal(sources.length, 29);
  assert.deepEqual([...new Set(sources.map(asset => asset.region))].sort(), ['eye', 'eyebrows', 'eyelid', 'face', 'iris', 'mouth']);
  const originalDrawing = h.drawing(), originalPose = clone(h.api.snapshot());
  const originalLayers = clone(h.api.layers()), originalParameters = clone(h.api.parameters());
  const originalRig = clone(h.rigState), originalImages = [...h.imageRequests];
  for (const asset of sources) {
    // The misleading payload must not override the registered source region.
    h.selectSource({assetId: asset.id, semanticPart: 'invented.right.eye'});
    const expected = asset.region === 'mouth' ? 'Mouth_Base' : 'Face_Base';
    assert.equal(h.api.snapshot().selectedLayer, expected);
    assert.equal(h.element('live2DLayerSelect').value, expected);
    assert.equal(h.element('live2DLayerDownload').href, h.manifest.layers.find(layer => layer.id === expected).url);
    assert.deepEqual(h.api.snapshot().parameters, originalPose.parameters);
    assert.deepEqual(h.api.snapshot().visibleLayers, originalPose.visibleLayers);
    assert.deepEqual(h.drawing(), originalDrawing, 'selection retains the original composed artwork');
    assert.deepEqual(h.api.layers(), originalLayers);
    assert.deepEqual(h.api.parameters(), originalParameters);
    assert.deepEqual(h.imageRequests, originalImages, 'source JPEGs are not inserted into the model canvas');
    assert.deepEqual(h.rigState, originalRig, 'the persistent avatar is not modified');
    assert.equal(h.element('live2DAuthoringCanvas').width, 450);
    assert.equal(h.element('live2DAuthoringCanvas').height, 1024);
    for (const id of ['ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX', 'ParamEyeBallY', 'ParamMouthOpenY', 'ParamMouthForm']) {
      assert.equal(h.element(`live2DParameter-${id}`).disabled, true);
      assert.equal(h.api.setParameter(id, 0.5), false);
    }
  }
  assert.equal(h.fetches.length, 1, 'region inspection does not reload the authoring package');
});

test('unknown or forged facial events and unrelated likeness sources leave the current inspector unchanged', async () => {
  const h = authoringHarness(); await h.api.load(); h.api.selectLayer('Arm_Right_Upper');
  const before = clone(h.api.snapshot()), drawing = h.drawing();
  for (const detail of [
    {assetId: 'unregistered-facial-part', asset_family: 'facial_part', region: 'mouth', semanticPart: 'mouth'},
    {assetId: 'zoeos-reference-stylized-face-front-closeup', asset_family: 'facial_part', region: 'mouth'},
    {asset_family: 'facial_part', region: 'iris'}, undefined,
  ]) {
    h.selectSource(detail);
    assert.deepEqual(h.api.snapshot(), before);
    assert.deepEqual(h.drawing(), drawing);
  }
  delete h.root.ZoeModelAssets;
  h.selectSource({assetId: 'zoeos-facial-mouth-closed-variant-a'});
  assert.deepEqual(h.api.snapshot(), before, 'unconfirmed source classifications do not select a region');
});

test('authored source links retain priority over facial-region inference', async () => {
  const manifest = JSON.parse(fs.readFileSync(PACKAGE, 'utf8'));
  // Only this test copy gains a deliberate existing source link. Its actual
  // original layer art is unchanged, and no production source link is added.
  const sourceId = 'zoeos-facial-mouth-closed-variant-a';
  manifest.layers.find(layer => layer.id === 'Body_Torso').source_asset_ids.push(sourceId);
  const h = authoringHarness(manifest); await h.api.load();
  h.selectSource({assetId: sourceId});
  assert.equal(h.api.snapshot().selectedLayer, 'Body_Torso', 'the explicit source link precedes the generic mouth region');
  h.selectSource({assetId: 'zoeos-character-full-body-front-black-background'});
  assert.equal(h.api.snapshot().selectedLayer, 'Body_Torso', 'the original base-skin source still selects its original layer');
});
