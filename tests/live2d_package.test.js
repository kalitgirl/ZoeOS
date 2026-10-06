'use strict';

// These are importer boundary tests using in-memory byte/header fixtures and
// an explicit SDK double. They do not generate a Zoe export or exercise Core,
// texture decoding, visual likeness, or rendering.
const assert = require('node:assert/strict');
const test = require('node:test');
const crypto = require('node:crypto');
const canonical = require('../character/ZoeOS_Character_Manifest_v1.0.json');
const registry = require('../zoeos_ui/assets/approved/registry.json');
const {validateModel3, validateProvenance, enumerateModel, validateBindings, importPackage}
  = require('../zoeos_ui/web/live2d-package.js');

const ORIGIN = 'https://zoe.test';
const DIRECTORY = '/assets/live2d/zoe/runtime/';
const MODEL_URL = `${DIRECTORY}zoe.model3.json`;
const clone = value => JSON.parse(JSON.stringify(value));
const encode = value => Buffer.from(JSON.stringify(value));
const digest = data => crypto.createHash('sha256').update(data).digest('hex');
const assetById = new Map(registry.assets.map(asset => [asset.id, asset]));
function manifest() {
  return {schema_version: 1, format: 'cubism-runtime', status: 'exported', model_id: 'zoe-import-test',
    base_skin: 'nude', model: {url: MODEL_URL},
    identity: {project: canonical.project, character_name: canonical.character_name,
      document_id: canonical.document_id, reference_set: canonical.live2d_authoring.requested_likeness.reference_set},
    sources: canonical.live2d_authoring.requested_likeness.reference_asset_ids.map(asset_id => ({asset_id, sha256: assetById.get(asset_id).sha256})),
    bindings: {parameters: [{id: 'ParamAngleX', source: 'motion.yaw', scale: 180 / Math.PI, offset: 0},
      {id: 'ParamMouthOpenY', source: 'voice.envelope'}], parts: [{id: 'PartBody', kind: 'base'}, {id: 'PartHair', kind: 'base'}]},
  };
}
function model3() {
  return {Version: 3, FileReferences: {Moc: 'zoe.moc3', Textures: ['textures/texture_00.png']},
    Groups: [{Target: 'Parameter', Name: 'LipSync', Ids: ['ParamMouthOpenY']}],
    HitAreas: [{Id: 'ArtMeshFace', Name: 'Head'}]};
}
function sdkDouble() {
  const ids = ['ParamAngleX', 'ParamMouthOpenY'];
  return {getParameterCount: () => ids.length,
    getParameterId: index => ({getString: () => ({s: ids[index]})}),
    getParameterMinimumValue: index => index ? 0 : -30,
    getParameterMaximumValue: index => index ? 1 : 30,
    getParameterDefaultValue: () => 0,
    getPartCount: () => 2, getPartId: index => ['PartBody', 'PartHair'][index],
    getDrawableCount: () => 1, getDrawableId: () => 'ArtMeshFace',
    getParameterIndex() { throw new Error('Never infer a real parameter from this SDK method.'); },
  };
}
function fixture() {
  const moc = Buffer.alloc(64); moc.write('MOC3'); moc[4] = 1;
  const png = Buffer.alloc(33);
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]).copy(png);
  png.write('IHDR', 12); png.writeUInt32BE(2, 16); png.writeUInt32BE(2, 20); png[24] = 8; png[25] = 6;
  const doc = model3(), exported = manifest();
  const files = new Map([[`${ORIGIN}${MODEL_URL}`, encode(doc)],
    [`${ORIGIN}${DIRECTORY}zoe.moc3`, moc], [`${ORIGIN}${DIRECTORY}textures/texture_00.png`, png]]);
  const calls = {fetch: [], core: 0, dispose: 0};
  const model = sdkDouble();
  const options = {manifest: exported, canonical, registry, origin: ORIGIN,
    async fetchBytes(url) { calls.fetch.push(url); if (!files.has(url)) throw new Error('404'); return files.get(url); },
    async createModel(_bytes, config) {
      assert.equal(config.checkConsistency, true);
      calls.core++;
      return {model, consistencyChecked: true, dispose() { calls.dispose++; }};
    },
  };
  return {doc, manifest: exported, files, model, calls, options,
    updateModel() { files.set(`${ORIGIN}${MODEL_URL}`, encode(doc)); }};
}
const validates = doc => validateModel3(doc, {modelUrl: MODEL_URL, origin: ORIGIN});

test('an actual authoring draft and approved source registry cannot masquerade as model3 exports', () => {
  assert.throws(() => validates(require('../zoeos_ui/assets/live2d/zoe/authoring.json')), /model3_format/);
  assert.throws(() => validates(registry), /model3_format/);
  assert.throws(() => validateProvenance(require('../zoeos_ui/assets/live2d/zoe/authoring.json'), {canonical, registry}), /export_manifest/);
});

test('model3 graph has immutable normalized same-origin dependency URLs', () => {
  const doc = model3();
  doc.FileReferences.Motions = {Idle: [{File: 'motions/idle.motion3.json'}]};
  const graph = validates(doc);
  assert.deepEqual(graph.files.map(item => item.kind), ['model3', 'moc3', 'texture', 'motion3']);
  assert.equal(graph.files[3].url, `${ORIGIN}${DIRECTORY}motions/idle.motion3.json`);
  doc.FileReferences.Moc = 'changed.moc3';
  assert.equal(graph.document.FileReferences.Moc, 'zoe.moc3');
  assert.throws(() => graph.files.push({}), TypeError);
});

for (const path of ['../zoe.moc3', './zoe.moc3', 'sub/../../zoe.moc3', '%2e%2e/zoe.moc3',
  'sub%2fzoe.moc3', 'sub\\zoe.moc3', '//evil.test/zoe.moc3', 'https://evil.test/zoe.moc3',
  `${ORIGIN}/assets/approved/zoe.moc3`, 'zoe.moc3?cache=1', 'zoe.moc3#fragment', 'data:application/octet-stream,MOC3']) {
  test(`dependency graph rejects unsafe or escaping path ${path}`, () => {
    const doc = model3(); doc.FileReferences.Moc = path;
    assert.throws(() => validates(doc), /invalid_live2d_export/);
  });
}

test('root-relative and absolute same-origin resources inside the package are valid', () => {
  const doc = model3(); doc.FileReferences.Moc = `${ORIGIN}${DIRECTORY}zoe.moc3`;
  doc.FileReferences.Textures = [`${DIRECTORY}textures/texture_00.png`];
  assert.equal(validates(doc).files.length, 3);
});

test('shared motion resources are fetched once while retaining distinct group references', () => {
  const doc = model3(); doc.FileReferences.Motions = {Idle: [{File: 'motions/idle.motion3.json'}], Calm: [{File: 'motions/idle.motion3.json'}]};
  const graph = validates(doc);
  assert.deepEqual(graph.files[3].uses, [{group: 'Idle', index: 0}, {group: 'Calm', index: 0}]);
});

for (const [name, corrupt] of [
  ['empty textures', doc => {doc.FileReferences.Textures = [];}],
  ['wrong MOC extension', doc => {doc.FileReferences.Moc = 'source.jpg';}],
  ['custom draft keys grafted onto model3', doc => {doc.layers = [];}],
  ['unknown file reference fields', doc => {doc.FileReferences.External = 'remote.js';}],
  ['duplicate expression names', doc => {doc.FileReferences.Expressions = [{Name: 'Smile', File: 'smile.exp3.json'}, {Name: 'Smile', File: 'other.exp3.json'}];}],
  ['nonfinite layout', doc => {doc.Layout = {Height: NaN};}],
  ['wrong parameter group target', doc => {doc.Groups[0].Target = 'Part';}],
  ['invalid motion fade sentinel', doc => {doc.FileReferences.Motions = {Idle: [{File: 'idle.motion3.json', FadeInTime: -2}]};}],
]) test(`model3 validation rejects ${name}`, () => {const doc = model3(); corrupt(doc); assert.throws(() => validates(doc));});

test('latest registered likeness source IDs and hashes are required, independently of reference-only registry status', () => {
  const value = manifest();
  const identity = validateProvenance(value, {canonical, registry});
  assert.equal(identity.reference_set, 'zoeos-stylized-likeness-v1');
  assert.equal(identity.sources.length, 7);
  assert.equal(identity.visual_identity_verified, false);
  assert.ok(identity.readiness_blockers.includes('authoring_evidence_missing'));
  assert.equal(registry.assets.every(asset => asset.binding.runtime_ready === false), true);
});

for (const [name, corrupt] of [
  ['reference-only status', value => {value.status = 'reference_only_awaiting_artwork';}],
  ['authoring draft status', value => {value.status = 'authoring_draft';}],
  ['different character', value => {value.identity.character_name = 'Other';}],
  ['earlier likeness', value => {value.identity.reference_set = 'earlier-base';}],
  ['missing newest source', value => {value.sources.pop();}],
  ['source hash drift', value => {value.sources[0].sha256 = '0'.repeat(64);}],
  ['duplicate source', value => {value.sources.push(value.sources[0]);}],
  ['covered base substituted', value => {value.base_skin = 'covered';}],
]) test(`provenance validation rejects ${name}`, () => {
  const value = manifest(); corrupt(value); assert.throws(() => validateProvenance(value, {canonical, registry}));
});

test('the Core table is enumerated without invoking synthetic getParameterIndex lookups', () => {
  const table = enumerateModel(sdkDouble());
  assert.deepEqual(table.parameterIds, ['ParamAngleX', 'ParamMouthOpenY']);
  assert.deepEqual(table.parameters[0], {id: 'ParamAngleX', index: 0, min: -30, max: 30, default: 0});
  assert.deepEqual(table.partIds, ['PartBody', 'PartHair']);
  assert.equal(Object.isFrozen(table.parameters[0]), true);
});

test('unknown bindings, duplicate bindings, range disagreement and unclassified parts reject before use', () => {
  const table = enumerateModel(sdkDouble());
  for (const corrupt of [
    b => {b.parameters[0].id = 'FakeEye';}, b => {b.parts[0].id = 'FakeBody';},
    b => {b.parameters.push(b.parameters[0]);}, b => {b.parameters[0].min = -90;},
    b => {b.parts.pop();}, b => {b.parts[0].opacity = 0;}, b => {b.parameters[0].source = 'window.location';},
    b => {b.parameters[0].source = 'motion.constructor.prototype';},
  ]) { const bindings = manifest().bindings; corrupt(bindings); assert.throws(() => validateBindings(bindings, table)); }
});

test('invalid real-table ranges, duplicate IDs and noninteger counts reject', () => {
  const badRange = sdkDouble(); badRange.getParameterMaximumValue = () => NaN;
  const duplicate = sdkDouble(); duplicate.getParameterId = () => 'Same';
  const badCount = sdkDouble(); badCount.getPartCount = () => 2.5;
  for (const model of [badRange, duplicate, badCount]) assert.throws(() => enumerateModel(model));
});

test('fixed-value Core parameters retain their exact range and default in explicit bindings', () => {
  const model = sdkDouble();
  model.getParameterMinimumValue = index => index ? 0 : 3;
  model.getParameterMaximumValue = index => index ? 1 : 3;
  model.getParameterDefaultValue = index => index ? 0 : 3;
  const table = enumerateModel(model);
  assert.deepEqual(table.parameters[0], {id: 'ParamAngleX', index: 0, min: 3, max: 3, default: 3});
  const bindings = manifest().bindings;
  Object.assign(bindings.parameters[0], {min: 3, max: 3, default: 3});
  const checked = validateBindings(bindings, table);
  assert.equal(Object.isFrozen(checked.parameters[0]), true);
  assert.equal(checked.parameters[0].default, 3);
  bindings.parameters[0].max = 4;
  assert.throws(() => validateBindings(bindings, table), /binding_range_mismatch/);
  model.getParameterMinimumValue = () => 4;
  assert.throws(() => enumerateModel(model), /core_parameter_range/);
});

test('optional overlay/equipment states validate before import success and failures dispose the Core candidate', async () => {
  for (const kind of ['overlay', 'equipment']) {
    for (const [field, value] of [['opacity', -1], ['opacity', 2], ['opacity', NaN],
      ['opacity', Infinity], ['visible', 'false'], ['visible', 0], ['visible', null]]) {
      const f = fixture();
      Object.assign(f.manifest.bindings.parts[1], {kind, [field]: value});
      await assert.rejects(importPackage(f.options), /part_binding_state/);
      assert.equal(f.calls.core, 1); assert.equal(f.calls.dispose, 1);
    }
    const f = fixture();
    Object.assign(f.manifest.bindings.parts[1], {kind, opacity: 0, visible: false});
    const candidate = await importPackage(f.options);
    assert.equal(candidate.bindings.parts[1].opacity, 0);
    assert.equal(candidate.bindings.parts[1].visible, false);
    assert.equal(candidate.activation_ready, false);
    candidate.dispose();
  }
});

test('verified import returns a candidate, immutable metadata and copy-isolated bytes; never a ready avatar', async () => {
  const f = fixture(); f.manifest.files = [...f.files].map(([url, data]) => ({url, sha256: digest(data)}));
  const candidate = await importPackage(f.options);
  assert.equal(candidate.status, 'validated_import');
  assert.equal(candidate.activation_ready, false);
  assert.equal(candidate.identity.visual_identity_verified, false);
  assert.equal(f.calls.core, 1);
  assert.deepEqual(candidate.files.map(item => item.sha256), [...f.files.values()].map(digest));
  const data = candidate.getFile('zoe.moc3'); data[0] = 0;
  assert.equal(candidate.getFile('zoe.moc3')[0], 77);
  f.manifest.identity.character_name = 'changed';
  assert.equal(candidate.identity.character_name, 'Zoe');
  candidate.dispose(); candidate.dispose();
  assert.equal(f.calls.dispose, 1);
  assert.throws(() => candidate.getFile('zoe.moc3'), /import_disposed/);
});

test('a hash mismatch rejects before any Core model exists', async () => {
  const f = fixture(); f.manifest.files = [{url: 'zoe.moc3', sha256: '0'.repeat(64)}];
  await assert.rejects(importPackage(f.options), /dependency_hash_mismatch/);
  assert.equal(f.calls.core, 0);
});

test('a model3 hash supplied on the model record is verified rather than silently ignored', async () => {
  const f = fixture(); f.manifest.model.sha256 = '0'.repeat(64);
  await assert.rejects(importPackage(f.options), /model_hash_mismatch/); assert.equal(f.calls.core, 0);
  f.manifest.model.sha256 = digest(f.files.get(`${ORIGIN}${MODEL_URL}`));
  const candidate = await importPackage(f.options); candidate.dispose();
});

test('a forged MOC header cannot replace the required real Core consistency check', async () => {
  const f = fixture(); f.options.createModel = async () => ({model: f.model, dispose() {f.calls.dispose++;}});
  await assert.rejects(importPackage(f.options), /core_consistency_required/);
  assert.equal(f.calls.dispose, 1);
});

test('JPEG bytes renamed as a texture and authoring JSON renamed as model3 reject', async () => {
  const texture = fixture(); texture.files.set(`${ORIGIN}${DIRECTORY}textures/texture_00.png`, Buffer.from('not a PNG'));
  await assert.rejects(importPackage(texture.options), /texture_png/);
  assert.equal(texture.calls.core, 0);
  const draft = fixture(); draft.files.set(`${ORIGIN}${MODEL_URL}`, encode(require('../zoeos_ui/assets/live2d/zoe/authoring.json')));
  await assert.rejects(importPackage(draft.options), /model3_format/);
  assert.equal(draft.calls.core, 0);
});

test('a dependency fetch failure leaves Core untouched', async () => {
  const f = fixture(); f.files.delete(`${ORIGIN}${DIRECTORY}textures/texture_00.png`);
  await assert.rejects(importPackage(f.options), /404/);
  assert.equal(f.calls.core, 0); assert.equal(f.calls.dispose, 0);
});

test('late binding or model3 ID errors release the partially imported model exactly once', async () => {
  for (const corrupt of [
    f => {f.manifest.bindings.parameters[0].id = 'MadeUp';},
    f => {f.doc.Groups[0].Ids = ['NotAnEye']; f.updateModel();},
    f => {f.doc.HitAreas[0].Id = 'NotAnArtMesh'; f.updateModel();},
  ]) {
    const f = fixture(); corrupt(f);
    await assert.rejects(importPackage(f.options), /invalid_live2d_export/);
    assert.equal(f.calls.core, 1); assert.equal(f.calls.dispose, 1);
  }
});

test('abort during dependency loading never creates a model; abort after Core creation disposes it', async () => {
  const before = fixture(), controller = new AbortController();
  before.options.signal = controller.signal;
  before.options.fetchBytes = async url => {controller.abort(); return before.files.get(url);};
  await assert.rejects(importPackage(before.options), /import_aborted/); assert.equal(before.calls.core, 0);
  const after = fixture(), late = new AbortController();
  after.options.signal = late.signal;
  after.options.createModel = async () => {late.abort(); return {model: after.model, consistencyChecked: true, dispose() {after.calls.dispose++;}};};
  await assert.rejects(importPackage(after.options), /import_aborted/); assert.equal(after.calls.dispose, 1);
});

test('unused and duplicate hash inventory paths reject rather than implying a different verified graph', async () => {
  const extra = fixture(); extra.manifest.files = [{url: 'unused.png', sha256: '0'.repeat(64)}];
  await assert.rejects(importPackage(extra.options), /unused_inventory_file/);
  const duplicate = fixture(); duplicate.manifest.files = [{url: 'zoe.moc3', sha256: '0'.repeat(64)}, {url: 'zoe.moc3', sha256: '0'.repeat(64)}];
  await assert.rejects(importPackage(duplicate.options), /duplicate_inventory_file/);
});

test('authoring review records bind exact artifact bytes while remaining separate from visual/render verification', async () => {
  const f = fixture();
  const roles = ['neutral', 'layered_artwork', 'rig_project'];
  f.manifest.authoring = {status: 'rigged', readiness: {facial_parts: true, joint_coverage: true, base_independent: true, parameters_authored: true},
    artifacts: roles.map(role => {const url = `${DIRECTORY}authoring/${role}.bin`, data = Buffer.from(`test ${role}`);
      f.files.set(`${ORIGIN}${url}`, data); return {role, url, sha256: digest(data)};}), review: {status: 'passed', artifact_hashes: []}};
  f.manifest.authoring.review.artifact_hashes = f.manifest.authoring.artifacts.map(item => item.sha256);
  const candidate = await importPackage(f.options);
  assert.equal(candidate.authoring_artifacts.length, 3);
  assert.deepEqual(candidate.identity.readiness_blockers, ['first_render_not_verified', 'visual_identity_not_verified']);
  assert.equal(candidate.activation_ready, false); candidate.dispose();
  f.manifest.authoring.artifacts[0].sha256 = '0'.repeat(64);
  await assert.rejects(importPackage(f.options), /authoring_artifact_hash_mismatch/);
});

test('physics, expressions and pose references must name actual model controls', async () => {
  for (const [field, file, value] of [
    ['Physics', 'physics.physics3.json', {Version: 3, PhysicsSettings: [{Input: [{Source: {Target: 'Parameter', Id: 'MadeUp'}}], Output: []}]}],
    ['Pose', 'pose.pose3.json', {Groups: [[{Id: 'MadeUp'}]]}],
  ]) {
    const f = fixture(); f.doc.FileReferences[field] = file; f.updateModel(); f.files.set(`${ORIGIN}${DIRECTORY}${file}`, encode(value));
    await assert.rejects(importPackage(f.options), /unknown_referenced/); assert.equal(f.calls.dispose, 1);
  }
  const f = fixture(); f.doc.FileReferences.Expressions = [{Name: 'Smile', File: 'smile.exp3.json'}]; f.updateModel();
  f.files.set(`${ORIGIN}${DIRECTORY}smile.exp3.json`, encode({Type: 'Live2D Expression', Parameters: [{Id: 'MadeUp', Value: 1, Blend: 'Add'}]}));
  await assert.rejects(importPackage(f.options), /unknown_referenced_parameter/); assert.equal(f.calls.dispose, 1);
});

test('motion dependency validation uses the actual table and releases failed candidates', async () => {
  const f = fixture(); f.doc.FileReferences.Motions = {Idle: [{File: 'idle.motion3.json'}]}; f.updateModel();
  f.files.set(`${ORIGIN}${DIRECTORY}idle.motion3.json`, encode({Version: 3, Curves: [{Target: 'Parameter', Id: 'MadeUp'}]}));
  f.options.validateMotion = (_document, options) => {assert.deepEqual(options.parameterIds, ['ParamAngleX', 'ParamMouthOpenY']); throw new Error('unknown_motion_parameter');};
  await assert.rejects(importPackage(f.options), /unknown_motion_parameter/); assert.equal(f.calls.dispose, 1);
  delete f.options.validateMotion;
  await assert.rejects(importPackage(f.options), /motion_validator_required/); assert.equal(f.calls.dispose, 2);
});

test('the supplied motion sampler validates parameter curves against the import table, with narrower targets explicit', async () => {
  const {validateMotion} = require('../zoeos_ui/web/live2d-motion.js');
  const f = fixture(); f.doc.FileReferences.Motions = {Idle: [{File: 'idle.motion3.json', FadeInTime: -1}]}; f.updateModel();
  const motion = {Version: 3, Meta: {Duration: 1, Fps: 30, Loop: false, AreBeziersRestricted: true,
    CurveCount: 1, TotalSegmentCount: 1, TotalPointCount: 2},
    Curves: [{Target: 'Parameter', Id: 'ParamAngleX', Segments: [0, 0, 0, 1, 15]}]};
  f.files.set(`${ORIGIN}${DIRECTORY}idle.motion3.json`, encode(motion)); f.options.validateMotion = validateMotion;
  const candidate = await importPackage(f.options); assert.equal(candidate.activation_ready, false); candidate.dispose();
  motion.Curves[0].Id = 'MadeUp'; f.files.set(`${ORIGIN}${DIRECTORY}idle.motion3.json`, encode(motion));
  await assert.rejects(importPackage(f.options), /missing real model parameter/);
  motion.Curves[0].Target = 'Model'; motion.Curves[0].Id = 'EyeBlink';
  f.files.set(`${ORIGIN}${DIRECTORY}idle.motion3.json`, encode(motion));
  await assert.rejects(importPackage(f.options), /Unsupported motion target.*Parameter curves only/);
  assert.equal(f.calls.dispose, 3);
});

test('authoring artifacts outside runtime subdirectory stay same-origin, hash-bound and accessible by exact stored URL', async () => {
  const f = fixture(), url = '/assets/live2d/zoe/authored/neutral.png', data = Buffer.from('opaque authored proof bytes');
  f.files.set(`${ORIGIN}${url}`, data);
  f.manifest.authoring = {status: 'rigged', readiness: {}, artifacts: [{role: 'neutral', url, sha256: digest(data)}]};
  const candidate = await importPackage(f.options);
  assert.deepEqual(Buffer.from(candidate.getFile(url)), data);
  assert.throws(() => candidate.getFile('/assets/live2d/zoe/not-loaded.png'), /unknown_import_file/);
  candidate.dispose();
});

test('failed adapter contracts fall back to release and disposal errors do not mask validation failures', async () => {
  const missing = fixture(); missing.model.release = () => {missing.calls.dispose++;};
  missing.options.createModel = async () => ({model: missing.model, consistencyChecked: true});
  await assert.rejects(importPackage(missing.options), /core_consistency_required/); assert.equal(missing.calls.dispose, 1);
  const throws = fixture(); throws.manifest.bindings.parts[0].id = 'Fake';
  throws.options.createModel = async () => ({model: throws.model, consistencyChecked: true, dispose() {throws.calls.dispose++; throw new Error('release_failed');}});
  await assert.rejects(importPackage(throws.options), /unknown_part_binding/); assert.equal(throws.calls.dispose, 1);
});
