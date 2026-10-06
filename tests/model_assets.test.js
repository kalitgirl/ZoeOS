'use strict';

// Exercise the delivered catalog script with real registry data. These DOM
// doubles cover interactions; browser layout and image rendering are separate.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const WEB = path.resolve(__dirname, '../zoeos_ui/web');
const REGISTRY_URL = '/assets/approved/registry.json';
const plain = value => JSON.parse(JSON.stringify(value));
const registry = () => JSON.parse(fs.readFileSync(path.join(WEB, '../assets/approved/registry.json'), 'utf8'));
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };

function createHarness({view = 'home', panel = true} = {}) {
  const requests = [], mutations = new Set(), observers = new Set(), events = [];
  class EventTarget {
    constructor() { this.listeners = new Map(); }
    addEventListener(type, callback) {
      if (!this.listeners.has(type)) this.listeners.set(type, new Set());
      this.listeners.get(type).add(callback);
    }
    removeEventListener(type, callback) { this.listeners.get(type)?.delete(callback); }
    dispatchEvent(event) {
      if (!event.target) event.target = this;
      for (const callback of [...(this.listeners.get(event.type) || [])]) callback.call(this, event);
      return true;
    }
    emit(type) { this.dispatchEvent({type, target: this, preventDefault() {}}); }
  }
  class Element extends EventTarget {
    constructor(id = '', tagName = 'DIV') {
      super();
      this.id = id; this.tagName = tagName; this.hidden = false; this.disabled = false;
      this.value = ''; this.src = ''; this.alt = ''; this.children = [];
      this.attributes = new Map(); this.style = {};
      this._text = ''; this._html = '';
      this.dataset = new Proxy({}, {set: (target, key, value) => {
        target[key] = value;
        for (const observer of observers) if (observer.target === this) mutations.add(observer);
        return true;
      }});
      const classes = new Set();
      this.classList = {
        add: name => classes.add(name), remove: name => classes.delete(name),
        contains: name => classes.has(name),
        toggle(name, force) {
          const want = force === undefined ? !classes.has(name) : !!force;
          if (want) classes.add(name); else classes.delete(name);
          return want;
        },
      };
    }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
    set innerHTML(value) { this._html = String(value); this.children = []; this._text = ''; }
    get innerHTML() { return this._html; }
    get options() {
      const options = [];
      const visit = node => {
        if (node.tagName === 'OPTION') options.push(node);
        else node.children.forEach(visit);
      };
      this.children.forEach(visit);
      return options;
    }
    appendChild(child) { this.children.push(child); child.parentNode = this; return child; }
    append(...children) { children.forEach(child => this.appendChild(child)); }
    replaceChildren(...children) { this.children = []; this._text = ''; this.append(...children); }
    setAttribute(name, value) {
      this.attributes.set(name, String(value));
      if (name === 'src' || name === 'alt') this[name] = String(value);
      if (name === 'hidden') this.hidden = true;
      if (name.startsWith('data-')) this.dataset[name.slice(5).replace(/-([a-z])/g, (_, char) => char.toUpperCase())] = String(value);
    }
    getAttribute(name) {
      if (name.startsWith('data-')) return this.dataset[name.slice(5).replace(/-([a-z])/g, (_, char) => char.toUpperCase())] ?? null;
      return this.attributes.get(name) ?? null;
    }
    removeAttribute(name) { this.attributes.delete(name); if (name === 'src' || name === 'alt') this[name] = ''; }
    click() { this.emit('click'); }
  }
  const elements = new Map();
  const element = id => elements.get(id);
  for (const id of ['body', 'modelAssetsPanel', 'modelAssetsStatus', 'modelAssetSelect', 'modelAssetPreview',
    'modelAssetName', 'modelAssetRegion', 'modelAssetReadiness', 'modelAssetLaterality', 'modelAssetsRetry']) {
    if (id === 'modelAssetsPanel' && !panel) continue;
    elements.set(id, new Element(id, id === 'modelAssetSelect' ? 'SELECT' : id === 'modelAssetPreview' ? 'IMG' : 'DIV'));
  }
  element('body').dataset.zoeView = view;
  if (panel) element('modelAssetsPanel').hidden = true;
  const document = new EventTarget();
  Object.assign(document, {
    body: element('body'), readyState: 'complete',
    getElementById: id => element(id) || null,
    querySelector: selector => selector.startsWith('#') ? element(selector.slice(1)) || null : null,
    createElement: tag => new Element('', tag.toUpperCase()),
    createDocumentFragment: () => new Element('', '#DOCUMENT-FRAGMENT'),
  });
  const window = new EventTarget();
  Object.assign(window, {
    document, console: {warn() {}, error() {}}, location: {origin: 'http://zoe.local'}, URL,
    CustomEvent: class { constructor(type, init = {}) { this.type = type; this.detail = init.detail; } },
    MutationObserver: class {
      constructor(callback) { this.callback = callback; }
      observe(target) { this.target = target; observers.add(this); }
      disconnect() { observers.delete(this); mutations.delete(this); }
    },
    fetch: (url, init) => new Promise((resolve, reject) => requests.push({url, init, reject,
      resolve: (data = registry(), {ok = true, status = 200} = {}) => resolve({ok, status, json: async () => data}),
    })),
  });
  window.window = window;
  window.addEventListener('zoe:model-asset-selected', event => events.push(plain(event.detail)));
  const context = vm.createContext(window);
  vm.runInContext(fs.readFileSync(path.join(WEB, 'model-assets.js'), 'utf8'), context, {filename: 'model-assets.js'});
  function showView(next) {
    document.body.dataset.zoeView = next;
    const pending = [...mutations]; mutations.clear();
    for (const observer of pending) observer.callback([{type: 'attributes', attributeName: 'data-zoe-view', target: document.body}]);
  }
  return {window, document, requests, events, element, showView, api: window.ZoeModelAssets};
}

async function loadCatalog(h) {
  const pending = h.api.load();
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].url, REGISTRY_URL);
  h.requests[0].resolve();
  const loaded = await pending;
  await flush();
  return loaded;
}

test('catalog loads the real same-origin registry once, including concurrent callers', async () => {
  const h = createHarness();
  assert.ok(h.api, 'the script publishes the catalog API');
  assert.equal(h.requests.length, 0, 'home view does not eagerly load anatomy references');
  const first = h.api.load(), second = h.api.load();
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].url, REGISTRY_URL);
  h.requests[0].resolve();
  const [loaded, concurrent] = await Promise.all([first, second]);
  assert.deepEqual(plain(loaded), registry());
  assert.deepEqual(plain(concurrent), registry());
  assert.deepEqual(plain(h.api.assets()), registry().assets);
  await h.api.load();
  assert.equal(h.requests.length, 1, 'successful loads are reused');
  assert.equal(h.api.snapshot().status, 'ready');
  assert.equal(h.api.snapshot().count, registry().assets.length);
});

test('catalog APIs resolve named assets and semantic Live2D part bindings without a panel', async () => {
  const h = createHarness({panel: false});
  await loadCatalog(h);
  for (const asset of registry().assets) {
    assert.deepEqual(plain(h.api.get(asset.id)), asset);
    const matches = h.api.forPart(asset.binding.semantic_part);
    assert.ok(matches.some(match => match.id === asset.id), `${asset.id} resolves through its semantic part`);
    assert.ok(matches.every(match => match.binding.semantic_part === asset.binding.semantic_part));
  }
  assert.equal(h.api.get('missing-reference'), null);
  assert.deepEqual(plain(h.api.forPart('missing-part')), []);
});

test('selecting a named reference updates the real preview and authoring metadata', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const assets = registry().assets;
  const asset = assets.find(item => /inferred/i.test(item.laterality_basis || '')) || assets.at(-1);
  assert.deepEqual(plain(h.api.select(asset.id)), asset);
  assert.equal(h.element('modelAssetSelect').value, asset.id);
  assert.equal(h.element('modelAssetPreview').src, asset.url);
  assert.equal(h.element('modelAssetPreview').alt, asset.name);
  assert.equal(h.element('modelAssetPreview').hidden, false);
  assert.match(h.element('modelAssetName').textContent, new RegExp(asset.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
  assert.equal(h.element('modelAssetRegion').textContent, String(asset.region || asset.binding.semantic_part).replace(/[._-]/g, ' '));
  assert.match(h.element('modelAssetReadiness').textContent, /reference|authoring|cubism|rigging required/i,
    'source images must be labeled as authoring references rather than a runnable model');
  if (/inferred/i.test(asset.laterality_basis || '')) {
    assert.match(h.element('modelAssetLaterality').textContent, /left\/right|inferred/i);
    assert.equal(h.element('modelAssetLaterality').hidden, false);
  }
  assert.equal(h.api.snapshot().selectedId, asset.id);
  assert.deepEqual(h.events.at(-1), {assetId: asset.id, semanticPart: asset.binding.semantic_part, layerName: asset.binding.layer_name});
  assert.equal(h.api.select('missing-reference'), null);
  assert.equal(h.element('modelAssetPreview').src, asset.url, 'an invalid selection preserves the previous preview');
});

test('the selector includes and previews the composite character sheet as an authoring reference', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const asset = registry().assets.find(item => item.id === 'zoeos-reference-live2d-character-sheet');
  assert.ok(asset, 'the composite character sheet is registered');
  assert.equal(asset.kind, 'reference');
  const group = h.element('modelAssetSelect').children.find(item => item.label === 'Reference sheets');
  assert.ok(group, 'reference sheets have their own picker group');
  assert.ok(group.children.some(option => option.value === asset.id));
  assert.equal(h.element('modelAssetSelect').options.length, registry().assets.length);
  h.element('modelAssetSelect').value = asset.id;
  h.element('modelAssetSelect').emit('change');
  assert.equal(h.element('modelAssetPreview').src, asset.url);
  assert.equal(h.element('modelAssetPreview').alt, asset.name);
  assert.equal(h.element('modelAssetName').textContent, asset.name);
  assert.equal(h.element('modelAssetRegion').textContent, 'character sheet');
  assert.match(h.element('modelAssetReadiness').textContent, /Rigging required/);
  assert.equal(h.element('modelAssetLaterality').hidden, true);
  assert.equal(h.api.snapshot().selectedId, asset.id);
  assert.equal(h.api.forPart('character_sheet')[0].id, asset.id);
  assert.deepEqual(h.events.at(-1), {
    assetId: asset.id, semanticPart: 'character_sheet', layerName: 'Reference_Live2D_CharacterSheet',
  });
});

test('all seven likeness references retain their original previews and pending artwork status in a separate group', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const references = registry().assets.filter(asset => asset.reference_set === 'zoeos-stylized-likeness-v1');
  assert.equal(references.length, 7, 'each supplied likeness reference is registered');
  const selector = h.element('modelAssetSelect');
  const group = selector.children.find(item => item.label === 'Likeness references');
  assert.ok(group, 'likeness references have their own picker group');
  assert.deepEqual(group.children.map(option => option.value), references.map(asset => asset.id));
  for (const existing of selector.children.filter(item => item !== group)) {
    assert.ok(existing.children.every(option => !references.some(asset => asset.id === option.value)),
      `${existing.label} must not duplicate likeness references`);
  }
  assert.equal(selector.options.length, registry().assets.length);
  for (const asset of references) {
    assert.equal(asset.kind, 'character');
    assert.equal(asset.url, `/assets/approved/${asset.filename}`);
    selector.value = asset.id;
    selector.emit('change');
    assert.equal(h.element('modelAssetPreview').src, asset.url);
    assert.equal(h.element('modelAssetPreview').alt, asset.name);
    assert.equal(h.element('modelAssetName').textContent, asset.name);
    assert.equal(h.element('modelAssetReadiness').textContent,
      'Likeness reference · Matching layered nude base artwork pending');
    assert.equal(h.api.snapshot().selectedId, asset.id);
    assert.deepEqual(h.events.at(-1), {
      assetId: asset.id, semanticPart: asset.binding.semantic_part, layerName: asset.binding.layer_name,
    });
  }
});

test('all supplied facial parts occupy their own group once without replacing likeness or body references', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const sources = registry().assets.filter(asset => asset.asset_family === 'facial_part');
  assert.equal(sources.length, 29, 'all unique facial source parts from the four supplied batches are present');
  const selector = h.element('modelAssetSelect');
  const group = selector.children.find(item => item.label === 'Facial parts');
  assert.ok(group, 'facial source parts have their own selection group');
  assert.deepEqual(group.children.map(option => option.value), sources.map(asset => asset.id));
  assert.equal(new Set(selector.options.map(option => option.value)).size, registry().assets.length,
    'each approved source appears exactly once');
  assert.equal(selector.options.length, registry().assets.length);
  for (const existing of selector.children.filter(item => item !== group)) {
    assert.ok(existing.children.every(option => !sources.some(asset => asset.id === option.value)),
      `${existing.label} must not duplicate facial parts`);
  }
  const likeness = selector.children.find(item => item.label === 'Likeness references');
  assert.equal(likeness.children.length, 7, 'the independent latest-likeness reference set remains available');
  const body = selector.children.find(item => item.label === 'Body parts');
  assert.equal(body.children.length, 14, 'the existing body sources retain their separate group');
  assert.ok(body.children.some(option => option.value === 'zoeos-anatomy-torso-front'),
    'facial registration retains the existing anatomy selection');
});

test('each facial selection displays its supplied original and emits an authoring event with pending readiness', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const sources = registry().assets.filter(asset => asset.asset_family === 'facial_part');
  assert.equal(sources.length, 29);
  for (const asset of sources) {
    assert.equal(asset.asset_family, 'facial_part');
    assert.equal(asset.mime_type, 'image/jpeg');
    assert.equal(asset.url, `/assets/approved/${asset.filename}`);
    assert.equal(asset.binding.usage, 'authoring_reference');
    assert.equal(asset.binding.runtime_ready, false);
    assert.equal(asset.binding.parameter_usage, 'candidate_cubism_authoring_ids');
    assert.equal(asset.authoring.transparent, false);
    assert.equal(asset.authoring.aligned, false);
    assert.equal(asset.authoring.keyforms_authored, false);
    const before = h.events.length;
    h.element('modelAssetSelect').value = asset.id;
    h.element('modelAssetSelect').emit('change');
    assert.equal(h.element('modelAssetPreview').src, asset.url);
    assert.equal(h.element('modelAssetPreview').alt, asset.name);
    assert.equal(h.element('modelAssetPreview').hidden, false);
    assert.equal(h.element('modelAssetName').textContent, asset.name);
    assert.equal(h.element('modelAssetRegion').textContent, asset.region);
    assert.equal(h.element('modelAssetReadiness').textContent,
      'Facial source part · Alignment and keyforms pending');
    assert.equal(h.api.snapshot().selectedId, asset.id);
    assert.equal(h.events.length, before + 1, 'one source selection emits one event');
    assert.deepEqual(h.events.at(-1), {
      assetId: asset.id, semanticPart: asset.binding.semantic_part, layerName: asset.binding.layer_name,
    });
    assert.equal(asset.laterality, null, 'supplied variants have no invented anatomical side');
    assert.equal(h.element('modelAssetLaterality').hidden, true);
  }
});

test('all six facial regions resolve their supplied states while continuous eye and mouth controls await authoring', async () => {
  const h = createHarness({panel: false});
  await loadCatalog(h);
  const expected = {
    mouth: ['zoeos-facial-mouth-open-tongue-extended-variant-a', 'zoeos-facial-mouth-open-tongue-extended-variant-b',
      'zoeos-facial-mouth-closed-variant-a', 'zoeos-facial-mouth-parted-teeth', 'zoeos-facial-mouth-closed-variant-b'],
    eyelid: ['zoeos-facial-eyelid-closed-curved-variant-a', 'zoeos-facial-eyelid-closed-curved-variant-b',
      'zoeos-facial-eyelid-closed-flat-variant-a', 'zoeos-facial-eyelid-closed-flat-variant-b'],
    iris: ['zoeos-facial-iris-purple-highlighted'],
  };
  const candidateParameters = new Set();
  const sources = registry().assets.filter(asset => asset.asset_family === 'facial_part');
  const counts = {mouth: 15, eyelid: 6, iris: 2, eye: 4, eyebrows: 1, face: 1};
  for (const [region, count] of Object.entries(counts)) {
    const matches = plain(h.api.forPart(region));
    assert.equal(matches.length, count, `every unique ${region} source resolves by its region`);
    assert.deepEqual(matches.map(asset => asset.id), sources.filter(asset => asset.region === region).map(asset => asset.id));
    assert.ok(matches.every(asset => asset.region === region && asset.asset_family === 'facial_part'));
  }
  for (const [region, expectedIds] of Object.entries(expected)) {
    const matches = plain(h.api.forPart(region)).filter(asset => asset.source_attachments.some(source => source.batch === 5));
    assert.deepEqual(matches.map(asset => asset.id), expectedIds);
    for (const asset of matches) asset.binding.parameters.forEach(id => candidateParameters.add(id));
  }
  assert.deepEqual([...candidateParameters].sort(),
    ['ParamEyeBallX', 'ParamEyeBallY', 'ParamEyeLOpen', 'ParamEyeROpen', 'ParamMouthForm', 'ParamMouthOpenY']);
  const authoring = JSON.parse(fs.readFileSync(path.join(WEB, '../assets/live2d/zoe/authoring.json'), 'utf8'));
  for (const id of candidateParameters) {
    const parameter = authoring.parameters.find(item => item.id === id);
    assert.ok(parameter, `${id} is a reserved authoring target`);
    assert.equal(parameter.preview_support, 'requires_paint', `${id} has no fabricated continuous preview`);
    assert.ok(parameter.keyforms.every(key => key.effects.length === 0));
  }
});

test('duplicate facial submissions preserve every batch source while sharing one original picker asset', async () => {
  const h = createHarness(); await loadCatalog(h);
  const sources = registry().assets.filter(asset => asset.asset_family === 'facial_part');
  const canonical = JSON.parse(fs.readFileSync(path.resolve(WEB, '../../character/ZoeOS_Character_Manifest_v1.0.json'), 'utf8'));
  const declared = canonical.live2d_authoring.facial_source_parts;
  assert.equal(declared.source_part_count, sources.length);
  assert.deepEqual(declared.asset_ids, sources.map(asset => asset.id));
  const submissions = sources.flatMap(asset => asset.source_attachments);
  assert.equal(submissions.length, 38);
  assert.equal(declared.source_submission_count, submissions.length);
  assert.equal(new Set(sources.map(asset => asset.sha256)).size, 29, 'exact duplicate image bytes are not separately registered');
  assert.equal(submissions.length - sources.length, 9, 'nine repeated submissions share existing originals');
  for (const [batch, count] of [[5, 10], [6, 10], [7, 10], [8, 8]]) {
    assert.deepEqual(submissions.filter(source => source.batch === batch).map(source => source.order).sort((a, b) => a - b),
      Array.from({length: count}, (_, index) => index + 1), `batch ${batch} retains every submitted original's position`);
  }
  const selector = h.element('modelAssetSelect');
  for (const asset of sources.filter(source => source.source_attachments.length > 1)) {
    assert.equal(selector.options.filter(option => option.value === asset.id).length, 1);
    for (const _submission of asset.source_attachments) {
      assert.equal(h.api.select(asset.id).url, asset.url);
      assert.equal(h.element('modelAssetPreview').src, asset.url, 'each repeated submission resolves to its exact stored original');
    }
  }
});

test('the authoring panel permanently explains that its base artwork predates the new likeness references', () => {
  const document = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
  const name = document.indexOf('id="live2DModelName"');
  const notice = document.match(/<([a-z][a-z0-9]*)\b[^>]*\bid="live2DReferenceNotice"[^>]*>([\s\S]*?)<\/\1>/i);
  assert.ok(name >= 0, 'the authoring model name is present');
  assert.ok(notice, 'the authoring preview has a persistent artwork notice');
  assert.ok(notice.index > name, 'the notice follows the model name');
  assert.doesNotMatch(notice[0].slice(0, notice[0].indexOf('>')), /\bhidden(?:\s|=|>)/i);
  assert.equal(notice[2].trim(),
    'This preview uses the earlier base-skin artwork; new likeness references are awaiting matching layered artwork.');
});

test('settings and creations expose the catalog and preserve a loaded selection between views', async () => {
  const h = createHarness();
  assert.equal(h.element('modelAssetsPanel').hidden, true);
  h.showView('settings');
  assert.equal(h.element('modelAssetsPanel').hidden, false);
  assert.equal(h.requests.length, 1);
  h.requests[0].resolve(); await flush();
  const asset = registry().assets.at(-1); h.api.select(asset.id);
  h.showView('home');
  assert.equal(h.element('modelAssetsPanel').hidden, true);
  h.showView('creations'); await flush();
  assert.equal(h.element('modelAssetsPanel').hidden, false);
  assert.equal(h.requests.length, 1);
  assert.equal(h.element('modelAssetPreview').src, asset.url);
});

test('a failed catalog request shows an error and the retry control recovers', async () => {
  const h = createHarness();
  h.showView('creations');
  h.requests[0].reject(new Error('network unavailable')); await flush();
  assert.equal(h.api.snapshot().status, 'error');
  assert.match(h.element('modelAssetsStatus').textContent, /unavailable|unable|failed|error|could not/i);
  assert.equal(h.element('modelAssetsRetry').hidden, false);
  assert.equal(h.element('modelAssetPreview').src, '');
  h.element('modelAssetsRetry').click();
  assert.equal(h.requests.length, 2);
  assert.equal(h.requests[1].url, REGISTRY_URL);
  h.requests[1].resolve(); await flush();
  assert.equal(h.api.snapshot().status, 'ready');
  assert.equal(h.api.assets().length, registry().assets.length);
  assert.equal(h.element('modelAssetsRetry').hidden, true);
  assert.ok(h.element('modelAssetPreview').src.startsWith('/assets/approved/'));
});

test('a failed image preview retries the current source without fetching the catalog again', async () => {
  const h = createHarness();
  await loadCatalog(h);
  const asset = registry().assets.at(-1);
  h.api.select(asset.id);
  const preview = h.element('modelAssetPreview');
  preview.emit('error');
  assert.equal(preview.hidden, true);
  assert.match(h.element('modelAssetsStatus').textContent, /preview.*could not|preview.*failed/i);
  assert.equal(h.element('modelAssetsRetry').hidden, false);
  h.element('modelAssetsRetry').click();
  assert.equal(preview.src, asset.url);
  assert.equal(h.api.snapshot().selectedId, asset.id);
  assert.equal(h.requests.length, 1, 'image retry reuses the loaded catalog');
  preview.emit('load');
  assert.equal(preview.hidden, false);
  assert.equal(h.element('modelAssetsRetry').hidden, true);
  assert.match(h.element('modelAssetsStatus').textContent, /approved assets/i);
});

test('an unsuccessful HTTP response rejects load without publishing an empty success', async () => {
  const h = createHarness();
  const pending = h.api.load();
  h.requests[0].resolve({}, {ok: false, status: 404});
  await assert.rejects(pending);
  assert.equal(h.api.snapshot().status, 'error');
  assert.equal(h.api.assets().length, 0);
});

test('registry validation rejects references outside the approved same-origin folder', async () => {
  const h = createHarness();
  const unsafe = registry();
  unsafe.assets[0].url = 'https://example.invalid/model.jpg';
  const pending = h.api.load();
  h.requests[0].resolve(unsafe);
  await assert.rejects(pending);
  assert.equal(h.api.snapshot().status, 'error');
  assert.equal(h.api.get(unsafe.assets[0].id), null);
  assert.equal(h.element('modelAssetPreview').src, '');
});
