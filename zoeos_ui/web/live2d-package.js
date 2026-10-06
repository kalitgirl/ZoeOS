/* Cubism export import contract. This module never activates a renderer.
 * createModel must use Cubism Core's consistency check and return an owned
 * model/dispose pair. File headers and provenance claims alone cannot prove a
 * valid rig, matching artwork, or a successful render.
 */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ZoeLive2DPackage = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const HASH = /^[a-f0-9]{64}$/;
  const ID = /^[A-Za-z][A-Za-z0-9_.:-]*$/;
  const MAX_FILES = 512;
  const MAX_FILE_BYTES = 64 * 1024 * 1024;
  const MAX_PACKAGE_BYTES = 256 * 1024 * 1024;
  const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
  const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  function fail(code) { throw new Error(`invalid_live2d_export:${code}`); }
  function frozen(value) {
    if (value && typeof value === 'object') {
      Object.values(value).forEach(frozen);
      Object.freeze(value);
    }
    return value;
  }
  function copy(value) { return JSON.parse(JSON.stringify(value)); }
  function identifier(value, label) {
    if (typeof value !== 'string' || !ID.test(value)) fail(label);
    return value;
  }
  function list(value, label, {empty = false} = {}) {
    if (!Array.isArray(value) || (!empty && !value.length)) fail(label);
    return value;
  }
  function distinct(values, label) {
    if (new Set(values).size !== values.length) fail(label);
  }
  function originFor(value) {
    let url;
    try { url = new URL(value); } catch (_) { fail('origin'); }
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password
      || url.pathname !== '/' || url.search || url.hash) fail('origin');
    return url.origin;
  }
  function safeUrl(value, base, origin, prefix) {
    if (typeof value !== 'string' || !value || value.includes('\\') || /[\s%?#]/.test(value)) fail('file_path');
    // Check the literal path before URL normalizes traversal segments away.
    const path = value.replace(/^https?:\/\/[^/]+/, '');
    if (path.startsWith('//') || path.split('/').some(segment => segment === '.' || segment === '..')
      || !/^(?:\/?[A-Za-z0-9_.-]+)+$/.test(path)) fail('file_path');
    let url;
    try { url = new URL(value, base); } catch (_) { fail('file_path'); }
    if (url.origin !== origin || url.username || url.password || url.search || url.hash
      || !url.pathname.startsWith(prefix)) fail('file_origin_or_directory');
    return url.href;
  }
  function location(modelUrl, origin) {
    const host = originFor(origin);
    const url = safeUrl(modelUrl, `${host}/`, host, '/assets/live2d/zoe/');
    if (!url.endsWith('.model3.json')) fail('model_filename');
    return {origin: host, modelUrl: url, directory: url.slice(0, url.lastIndexOf('/') + 1),
      prefix: new URL(url).pathname.slice(0, new URL(url).pathname.lastIndexOf('/') + 1)};
  }
  function validateModel3(document, options) {
    if (!object(document) || document.Version !== 3 || !object(document.FileReferences)
      || ['layers', 'deformers', 'compiled_model', 'canvas', 'schema_version'].some(key => own(document, key))) fail('model3_format');
    const place = location(options?.modelUrl, options?.origin);
    const files = [{kind: 'model3', url: place.modelUrl, file: new URL(place.modelUrl).pathname.split('/').pop()}];
    const add = (file, kind, extension, metadata = {}) => {
      const url = safeUrl(file, place.directory, place.origin, place.prefix);
      if (!url.endsWith(extension)) fail('file_type');
      const previous = files.find(item => item.url === url);
      if (previous) {
        if (previous.kind !== kind) fail('conflicting_file_type');
        previous.uses.push(metadata);
        return;
      }
      files.push({kind, file, url, ...metadata, uses: [metadata]});
      if (files.length > MAX_FILES) fail('too_many_files');
    };
    const refs = document.FileReferences;
    add(refs.Moc, 'moc3', '.moc3');
    list(refs.Textures, 'textures').forEach((file, index) => add(file, 'texture', '.png', {index}));
    for (const [field, kind, extension] of [
      ['Physics', 'physics3', '.physics3.json'], ['Pose', 'pose3', '.pose3.json'],
      ['UserData', 'userdata3', '.userdata3.json'], ['DisplayInfo', 'cdi3', '.cdi3.json'],
    ]) if (own(refs, field)) add(refs[field], kind, extension);
    if (own(refs, 'Expressions')) {
      const names = [];
      for (const item of list(refs.Expressions, 'expressions', {empty: true})) {
        if (!object(item)) fail('expression');
        names.push(identifier(item.Name, 'expression_name'));
        add(item.File, 'exp3', '.exp3.json', {name: item.Name});
      }
      distinct(names, 'duplicate_expression_name');
    }
    if (own(refs, 'Motions')) {
      if (!object(refs.Motions)) fail('motions');
      for (const [group, entries] of Object.entries(refs.Motions)) {
        identifier(group, 'motion_group');
        list(entries, 'motion_group_entries', {empty: true}).forEach((item, index) => {
          if (!object(item)) fail('motion');
          for (const key of ['FadeInTime', 'FadeOutTime']) {
            if (own(item, key) && (!Number.isFinite(item[key]) || item[key] < -1)) fail('motion_fade');
          }
          add(item.File, 'motion3', '.motion3.json', {group, index});
          // Sounds are loaded as dependencies, never played or used as Zoe's voice.
          if (own(item, 'Sound')) add(item.Sound, 'sound', '.wav', {group, index});
        });
      }
    }
    const known = new Set(['Moc', 'Textures', 'Physics', 'Pose', 'UserData', 'DisplayInfo', 'Expressions', 'Motions']);
    if (Object.keys(refs).some(key => !known.has(key))) fail('unsupported_file_reference');
    if (own(document, 'Groups')) {
      for (const group of list(document.Groups, 'groups', {empty: true})) {
        if (!object(group) || group.Target !== 'Parameter' || !['EyeBlink', 'LipSync'].includes(group.Name)) fail('parameter_group');
        list(group.Ids, 'parameter_group_ids', {empty: true}).forEach(id => identifier(id, 'parameter_group_id'));
        distinct(group.Ids, 'duplicate_parameter_group_id');
      }
      distinct(document.Groups.map(group => group.Name), 'duplicate_parameter_group');
    }
    if (own(document, 'HitAreas')) {
      for (const area of list(document.HitAreas, 'hit_areas', {empty: true})) {
        if (!object(area)) fail('hit_area');
        identifier(area.Id, 'hit_area_id'); identifier(area.Name, 'hit_area_name');
      }
      distinct(document.HitAreas.map(area => area.Name), 'duplicate_hit_area_name');
    }
    if (own(document, 'Layout') && (!object(document.Layout)
      || Object.values(document.Layout).some(value => !Number.isFinite(value)))) fail('layout');
    return frozen({...place, document: copy(document), files});
  }
  function validateProvenance(manifest, {canonical, registry} = {}) {
    if (!object(manifest) || manifest.schema_version !== 1 || manifest.format !== 'cubism-runtime'
      || manifest.status !== 'exported' || manifest.base_skin !== 'nude' || !object(manifest.model)
      || typeof manifest.model.url !== 'string' || !object(manifest.bindings)) fail('export_manifest');
    identifier(manifest.model_id, 'model_id');
    const target = canonical?.live2d_authoring?.requested_likeness;
    if (!object(canonical) || canonical.project !== 'ZoeOS' || canonical.character_name !== 'Zoe'
      || canonical.canonical_rules?.adult_character !== true || target?.nude_base_required !== true
      || !object(registry) || registry.status !== 'approved_source_artwork'
      || registry.approved_by !== 'owner_request' || registry.character !== 'Zoe'
      || !Array.isArray(registry.assets)) fail('trusted_identity_authority');
    const identity = manifest.identity;
    if (!object(identity) || identity.project !== canonical.project || identity.character_name !== canonical.character_name
      || identity.document_id !== canonical.document_id || identity.reference_set !== target.reference_set) fail('identity_mismatch');
    const required = list(target.reference_asset_ids, 'required_likeness_sources');
    distinct(required, 'duplicate_required_source');
    const approved = new Map();
    for (const source of registry.assets) {
      if (!object(source) || typeof source.id !== 'string' || approved.has(source.id) || !HASH.test(source.sha256)) fail('approved_source_registry');
      approved.set(source.id, source);
    }
    const ids = [];
    for (const source of list(manifest.sources, 'export_sources')) {
      const asset = approved.get(source?.asset_id);
      if (!asset || source.sha256 !== asset.sha256 || !HASH.test(source.sha256)) fail('source_hash_or_id');
      if (required.includes(source.asset_id) && asset.reference_set !== target.reference_set) fail('source_reference_set');
      ids.push(source.asset_id);
    }
    distinct(ids, 'duplicate_export_source');
    if (required.some(id => !ids.includes(id))) fail('missing_latest_likeness_source');
    const authoring = manifest.authoring;
    const blockers = ['first_render_not_verified', 'visual_identity_not_verified'];
    const artifacts = [];
    if (authoring !== undefined) {
      if (!object(authoring) || authoring.status !== 'rigged' || !object(authoring.readiness)) fail('authoring_status');
      for (const artifact of list(authoring.artifacts, 'authoring_artifacts')) {
        if (!object(artifact) || !['neutral', 'layered_artwork', 'rig_project'].includes(artifact.role)
          || typeof artifact.url !== 'string' || !HASH.test(artifact.sha256)) fail('authoring_artifact');
        artifacts.push(copy(artifact));
      }
      distinct(artifacts.map(item => item.role), 'duplicate_authoring_artifact_role');
      for (const role of ['neutral', 'layered_artwork', 'rig_project']) {
        if (!artifacts.some(item => item.role === role)) blockers.push(`missing_${role}`);
      }
      for (const prerequisite of ['facial_parts', 'joint_coverage', 'base_independent', 'parameters_authored']) {
        if (authoring.readiness[prerequisite] !== true) blockers.push(`unreviewed_${prerequisite}`);
      }
      if (authoring.review?.status !== 'passed' || !Array.isArray(authoring.review.artifact_hashes)
        || artifacts.some(item => !authoring.review.artifact_hashes.includes(item.sha256))) blockers.push('authoring_review_pending');
    } else blockers.push('authoring_evidence_missing');
    // This verifies provenance claims, not similarity of unreviewed pixels.
    return frozen({model_id: manifest.model_id, ...copy(identity), base_skin: 'nude', sources: copy(manifest.sources),
      authoring_artifacts: artifacts, readiness_blockers: blockers, visual_identity_verified: false});
  }
  function coreId(handle) {
    if (typeof handle === 'string') return identifier(handle, 'core_id');
    const value = handle?.getString?.();
    return identifier(typeof value === 'string' ? value : value?.s, 'core_id');
  }
  function enumerateModel(model) {
    if (!model || ['getParameterCount', 'getParameterId', 'getParameterMinimumValue', 'getParameterMaximumValue',
      'getParameterDefaultValue', 'getPartCount', 'getPartId'].some(key => typeof model[key] !== 'function')) fail('core_model');
    const count = method => {
      const value = model[method]();
      if (!Number.isInteger(value) || value < 0 || value > 100000) fail('core_table_size');
      return value;
    };
    const parameters = [];
    for (let index = 0, length = count('getParameterCount'); index < length; index++) {
      const id = coreId(model.getParameterId(index));
      const min = model.getParameterMinimumValue(index), max = model.getParameterMaximumValue(index), value = model.getParameterDefaultValue(index);
      if (![min, max, value].every(Number.isFinite) || min > max || value < min || value > max) fail('core_parameter_range');
      parameters.push({id, index, min, max, default: value});
    }
    const parts = [];
    for (let index = 0, length = count('getPartCount'); index < length; index++) parts.push({id: coreId(model.getPartId(index)), index});
    const drawables = [];
    if (typeof model.getDrawableCount === 'function' || typeof model.getDrawableId === 'function') {
      if (typeof model.getDrawableCount !== 'function' || typeof model.getDrawableId !== 'function') fail('core_drawable_table');
      for (let index = 0, length = count('getDrawableCount'); index < length; index++) drawables.push({id: coreId(model.getDrawableId(index)), index});
    }
    for (const table of [parameters, parts, drawables]) distinct(table.map(item => item.id), 'duplicate_core_id');
    return frozen({parameters, parts, drawables, parameterIds: parameters.map(item => item.id),
      partIds: parts.map(item => item.id), drawableIds: drawables.map(item => item.id)});
  }
  function validateBindings(bindings, enumeration) {
    if (!object(bindings) || !object(enumeration)) fail('bindings');
    const params = new Map(list(enumeration.parameters, 'enumerated_parameters').map(item => [item.id, item]));
    const parts = new Map(list(enumeration.parts, 'enumerated_parts').map(item => [item.id, item]));
    const parameters = list(bindings.parameters, 'parameter_bindings').map(item => {
      const actual = params.get(item?.id);
      if (!actual) fail('unknown_parameter_binding');
      if (own(item, 'source') && (typeof item.source !== 'string' || !/^(?:motion|pose|voice|attention)(?:\.[A-Za-z][A-Za-z0-9_]*)+$/.test(item.source)
        || item.source.split('.').some(segment => ['constructor', 'prototype', '__proto__'].includes(segment)))) fail('binding_source');
      for (const key of ['scale', 'offset']) if (own(item, key) && !Number.isFinite(item[key])) fail('binding_number');
      for (const [key, value] of [['min', actual.min], ['max', actual.max], ['default', actual.default]]) {
        if (own(item, key) && item[key] !== value) fail('binding_range_mismatch');
      }
      return {...copy(item), ...actual};
    });
    const boundParts = list(bindings.parts, 'part_bindings').map(item => {
      const actual = parts.get(item?.id);
      if (!actual || !['base', 'overlay', 'equipment'].includes(item.kind)) fail('unknown_part_binding');
      if ((own(item, 'opacity') && (!Number.isFinite(item.opacity) || item.opacity < 0 || item.opacity > 1))
        || (own(item, 'visible') && typeof item.visible !== 'boolean')) fail('part_binding_state');
      if (item.kind === 'base' && ((own(item, 'opacity') && item.opacity !== 1)
        || (own(item, 'visible') && item.visible !== true))) fail('hidden_base_part');
      return {...copy(item), ...actual};
    });
    distinct(parameters.map(item => item.id), 'duplicate_parameter_binding');
    distinct(boundParts.map(item => item.id), 'duplicate_part_binding');
    if (!boundParts.some(item => item.kind === 'base')) fail('missing_base_parts');
    if (parts.size !== boundParts.length) fail('unclassified_model_part');
    return frozen({parameters, parts: boundParts});
  }
  function bytes(value) {
    if (value instanceof ArrayBuffer) return new Uint8Array(value).slice();
    if (ArrayBuffer.isView(value)) return new Uint8Array(value.buffer, value.byteOffset, value.byteLength).slice();
    fail('dependency_bytes');
  }
  async function sha256(value) {
    if (!globalThis.crypto?.subtle) fail('sha256_unavailable');
    return Array.from(new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256', value)))
      .map(byte => byte.toString(16).padStart(2, '0')).join('');
  }
  function json(value) {
    try { return JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(value)); }
    catch (_) { fail('dependency_json'); }
  }
  function checkBytes(file, data) {
    if (file.kind === 'moc3') {
      if (data.length < 64 || String.fromCharCode(...data.subarray(0, 4)) !== 'MOC3' || data[4] === 0) fail('moc3_header');
      return null; // Only Cubism Core can establish MOC consistency.
    }
    if (file.kind === 'texture') {
      if (data.length < 33 || [137, 80, 78, 71, 13, 10, 26, 10].some((byte, index) => data[index] !== byte)
        || String.fromCharCode(...data.subarray(12, 16)) !== 'IHDR') fail('texture_png');
      const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
      const width = view.getUint32(16), height = view.getUint32(20);
      if (!width || !height || width > 16384 || height > 16384 || data[24] !== 8 || ![4, 6].includes(data[25])) fail('texture_dimensions_or_alpha');
      return null;
    }
    if (file.kind === 'sound') {
      if (data.length < 44 || String.fromCharCode(...data.subarray(0, 4)) !== 'RIFF'
        || String.fromCharCode(...data.subarray(8, 12)) !== 'WAVE') fail('sound_wav');
      return null;
    }
    return json(data);
  }
  function validateModelReferences(graph, enumeration, documents, validateMotion) {
    const parameterIds = new Set(enumeration.parameterIds), partIds = new Set(enumeration.partIds), drawableIds = new Set(enumeration.drawableIds);
    const parameter = id => { if (!parameterIds.has(id)) fail('unknown_referenced_parameter'); };
    const part = id => { if (!partIds.has(id)) fail('unknown_referenced_part'); };
    for (const group of graph.document.Groups || []) group.Ids.forEach(parameter);
    for (const area of graph.document.HitAreas || []) if (!drawableIds.has(area.Id)) fail('unknown_hit_area_drawable');
    for (const file of graph.files) {
      const document = documents.get(file.url);
      if (file.kind === 'motion3') {
        if (typeof validateMotion !== 'function') fail('motion_validator_required');
        validateMotion(document, {parameterIds: enumeration.parameterIds});
      } else if (file.kind === 'exp3') {
        if (!object(document) || document.Type !== 'Live2D Expression') fail('expression_format');
        for (const key of ['FadeInTime', 'FadeOutTime']) {
          if (own(document, key) && (!Number.isFinite(document[key]) || document[key] < -1)) fail('expression_fade');
        }
        const ids = [];
        for (const item of list(document.Parameters, 'expression_parameters', {empty: true})) {
          if (!object(item) || !Number.isFinite(item.Value) || !['Add', 'Multiply', 'Overwrite'].includes(item.Blend)) fail('expression_parameter');
          parameter(item.Id); ids.push(item.Id);
        }
        distinct(ids, 'duplicate_expression_parameter');
      } else if (file.kind === 'physics3') {
        if (!object(document) || document.Version !== 3) fail('physics_format');
        for (const setting of list(document.PhysicsSettings, 'physics_settings', {empty: true})) {
          if (!object(setting)) fail('physics_setting');
          for (const input of list(setting.Input, 'physics_inputs', {empty: true})) {
            if (input?.Source?.Target !== 'Parameter') fail('physics_input_target');
            parameter(input.Source.Id);
          }
          for (const output of list(setting.Output, 'physics_outputs', {empty: true})) {
            if (output?.Destination?.Target !== 'Parameter') fail('physics_output_target');
            parameter(output.Destination.Id);
          }
        }
      } else if (file.kind === 'pose3') {
        if (!object(document) || (own(document, 'Version') && document.Version !== 3)) fail('pose_format');
        for (const group of list(document.Groups, 'pose_groups', {empty: true})) {
          for (const item of list(group, 'pose_group', {empty: true})) {
            if (!object(item)) fail('pose_part');
            part(item.Id);
            if (own(item, 'Link')) list(item.Link, 'pose_links', {empty: true}).forEach(part);
          }
        }
      } else if (file.kind === 'userdata3') {
        if (!object(document) || document.Version !== 3) fail('userdata_format');
        for (const item of list(document.UserData, 'userdata_entries', {empty: true})) {
          if (item?.Target !== 'ArtMesh' || !drawableIds.has(item.Id) || typeof item.Value !== 'string') fail('userdata_drawable');
        }
      } else if (file.kind === 'cdi3' && (!object(document) || document.Version !== 3)) fail('display_info_format');
    }
  }
  async function importPackage(options) {
    if (!object(options) || !object(options.manifest) || typeof options.fetchBytes !== 'function' || typeof options.createModel !== 'function') fail('import_adapters');
    const manifest = copy(options.manifest);
    const identity = validateProvenance(manifest, options);
    const place = location(manifest.model.url, options.origin);
    if (own(manifest.model, 'sha256') && !HASH.test(manifest.model.sha256)) fail('model_hash');
    const inventory = new Map();
    if (own(manifest, 'files')) {
      for (const file of list(manifest.files, 'hash_inventory', {empty: true})) {
        if (!object(file) || !HASH.test(file.sha256)) fail('inventory_hash');
        const url = safeUrl(file.url, place.directory, place.origin, place.prefix);
        if (inventory.has(url)) fail('duplicate_inventory_file');
        inventory.set(url, file.sha256);
      }
    }
    let total = 0;
    const loaded = new Map(), documents = new Map(), hashes = new Map();
    const read = async file => {
      if (options.signal?.aborted) fail('import_aborted');
      const data = bytes(await options.fetchBytes(file.url, {signal: options.signal}));
      if (!data.length || data.length > MAX_FILE_BYTES || (total += data.length) > MAX_PACKAGE_BYTES) fail('dependency_size');
      const digest = await sha256(data);
      if (file.kind === 'model3' && own(manifest.model, 'sha256') && digest !== manifest.model.sha256) fail('model_hash_mismatch');
      if (inventory.has(file.url) && digest !== inventory.get(file.url)) fail('dependency_hash_mismatch');
      hashes.set(file.url, digest); loaded.set(file.url, data);
      const document = checkBytes(file, data);
      if (document !== null) documents.set(file.url, document);
      return document;
    };
    const rawModel = await read({kind: 'model3', url: place.modelUrl});
    const graph = validateModel3(rawModel, {modelUrl: place.modelUrl, origin: place.origin});
    const authoringArtifacts = identity.authoring_artifacts.map(artifact => ({...artifact,
      url: safeUrl(artifact.url, place.directory, place.origin, '/assets/live2d/zoe/')}));
    if ([...inventory.keys()].some(url => !graph.files.some(file => file.url === url)
      && !authoringArtifacts.some(file => file.url === url))) fail('unused_inventory_file');
    // Sequential bounded reads simplify ownership/abort and keep memory limited.
    for (const file of graph.files.slice(1)) await read(file);
    for (const artifact of authoringArtifacts) {
      const file = {kind: 'authoring_artifact', ...artifact};
      if (!loaded.has(file.url)) {
        // Authored PSD/project formats are opaque here; their hashes bind the
        // review record to exact bytes. Their geometry still needs real QA.
        if (options.signal?.aborted) fail('import_aborted');
        const data = bytes(await options.fetchBytes(file.url, {signal: options.signal}));
        if (!data.length || data.length > MAX_FILE_BYTES || (total += data.length) > MAX_PACKAGE_BYTES) fail('dependency_size');
        loaded.set(file.url, data); hashes.set(file.url, await sha256(data));
      }
      if (hashes.get(file.url) !== artifact.sha256 || (inventory.has(file.url)
        && hashes.get(file.url) !== inventory.get(file.url))) fail('authoring_artifact_hash_mismatch');
    }
    if (options.signal?.aborted) fail('import_aborted');
    let owned = null, disposed = false;
    const dispose = () => {
      if (disposed) return;
      disposed = true;
      try {
        if (owned && typeof owned.dispose === 'function') owned.dispose();
        else if (typeof owned?.model?.release === 'function') owned.model.release();
      } finally { loaded.clear(); documents.clear(); }
    };
    try {
      const moc = graph.files.find(file => file.kind === 'moc3');
      owned = await options.createModel(loaded.get(moc.url).slice().buffer, {checkConsistency: true, signal: options.signal});
      if (!owned || owned.consistencyChecked !== true || typeof owned.dispose !== 'function') fail('core_consistency_required');
      if (options.signal?.aborted) fail('import_aborted');
      const enumeration = enumerateModel(owned.model);
      const bindings = validateBindings(manifest.bindings, enumeration);
      validateModelReferences(graph, enumeration, documents, options.validateMotion);
      return Object.freeze({status: 'validated_import', activation_ready: false,
        model: owned.model, model_id: manifest.model_id, identity, graph, enumeration, bindings,
        authoring_artifacts: frozen(authoringArtifacts.map(file => ({...file, byte_length: loaded.get(file.url).length}))),
        files: frozen(graph.files.map(file => ({...file, sha256: hashes.get(file.url), byte_length: loaded.get(file.url).length}))),
        getFile(url) {
          if (disposed) fail('import_disposed');
          const resolved = safeUrl(url, graph.directory, graph.origin, '/assets/live2d/zoe/');
          if (!loaded.has(resolved)) fail('unknown_import_file');
          return loaded.get(resolved).slice();
        },
        dispose,
      });
    } catch (error) {
      // Failed imports do not publish a partially loaded model or replace any
      // currently active renderer. The caller owns activation after real QA.
      try { dispose(); } catch (_) { /* Preserve the primary import failure. */ }
      throw error;
    }
  }
  return {validateModel3, validateProvenance, enumerateModel, validateBindings, importPackage};
});
