/* Approved Zoe artwork and authoring bindings for the GUI model workspace. */
(() => {
  'use strict';
  const registryUrl = '/assets/approved/registry.json';
  const panel = document.getElementById('modelAssetsPanel');
  const statusLabel = document.getElementById('modelAssetsStatus');
  const selector = document.getElementById('modelAssetSelect');
  const preview = document.getElementById('modelAssetPreview');
  const nameLabel = document.getElementById('modelAssetName');
  const regionLabel = document.getElementById('modelAssetRegion');
  const readinessLabel = document.getElementById('modelAssetReadiness');
  const lateralityLabel = document.getElementById('modelAssetLaterality');
  const retryButton = document.getElementById('modelAssetsRetry');
  let registry = null, request = null, state = 'idle', selectedId = null, previewFailed = false;

  function freeze(value) {
    if (value && typeof value === 'object') {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  }
  function validate(value) {
    if (!value || value.schema_version !== 1 || !Array.isArray(value.assets) || !value.assets.length)
      throw new Error('invalid_model_asset_registry');
    const ids = new Set();
    for (const asset of value.assets) {
      if (!asset || typeof asset.id !== 'string' || !asset.id || ids.has(asset.id)
        || typeof asset.filename !== 'string' || !/^[a-z0-9-]+\.jpg$/.test(asset.filename)
        || asset.url !== `/assets/approved/${asset.filename}`
        || typeof asset.name !== 'string' || !asset.name
        || !Number.isInteger(asset.width) || asset.width <= 0
        || !Number.isInteger(asset.height) || asset.height <= 0
        || !asset.binding || typeof asset.binding.semantic_part !== 'string' || !asset.binding.semantic_part
        || typeof asset.binding.layer_name !== 'string' || !asset.binding.layer_name
        || !Array.isArray(asset.binding.parameters)) throw new Error('invalid_model_asset_registry');
      ids.add(asset.id);
    }
    return freeze(value);
  }
  const assets = () => registry ? [...registry.assets] : [];
  const get = id => registry ? registry.assets.find(asset => asset.id === id) || null : null;
  const forPart = part => assets().filter(asset => asset.binding.semantic_part === part);
  const text = (node, value) => { if (node) node.textContent = value; };
  const partName = asset => String(asset.region || asset.binding.semantic_part).replace(/[._-]/g, ' ');
  const isLikenessReference = asset => typeof asset.reference_set === 'string' && asset.reference_set.trim().length > 0;
  const isFacialPart = asset => asset.asset_family === 'facial_part';

  function select(id) {
    const asset = get(id);
    if (!asset) return null;
    selectedId = asset.id;
    previewFailed = false;
    if (retryButton) retryButton.hidden = true;
    if (selector) selector.value = asset.id;
    if (preview) {
      preview.src = asset.url;
      preview.alt = asset.name;
      preview.hidden = false;
    }
    text(nameLabel, asset.name);
    text(regionLabel, partName(asset));
    text(readinessLabel, isLikenessReference(asset) ? 'Likeness reference · Matching layered nude base artwork pending'
      : isFacialPart(asset) ? 'Facial source part · Alignment and keyforms pending'
      : asset.binding.runtime_ready ? 'Ready for the model' : 'Approved source artwork · Rigging required');
    const inferred = /inferred/i.test(asset.laterality_basis || '');
    text(lateralityLabel, inferred ? `Left/right label: ${asset.laterality_basis.toLowerCase()}.` : '');
    if (lateralityLabel) lateralityLabel.hidden = !inferred;
    if (typeof CustomEvent === 'function') window.dispatchEvent(new CustomEvent('zoe:model-asset-selected', {
      detail: {assetId: asset.id, semanticPart: asset.binding.semantic_part, layerName: asset.binding.layer_name},
    }));
    return asset;
  }
  function renderRegistry() {
    if (selector) {
      selector.replaceChildren();
      const groups = [
        ['Character views', item => item.kind === 'character' && !isLikenessReference(item)],
        ['Body parts', item => item.kind === 'anatomy' && !isLikenessReference(item) && !isFacialPart(item)],
        ['Facial parts', item => isFacialPart(item) && !isLikenessReference(item)],
        ['Reference sheets', item => item.kind === 'reference' && !isLikenessReference(item)],
        ['Likeness references', isLikenessReference],
      ];
      for (const [label, includes] of groups) {
        const group = document.createElement('optgroup');
        group.label = label;
        for (const asset of assets().filter(includes)) {
          const option = document.createElement('option');
          option.value = asset.id;
          option.textContent = asset.name;
          group.appendChild(option);
        }
        if (group.children.length) selector.appendChild(group);
      }
      selector.disabled = false;
    }
    text(statusLabel, `${registry.assets.length} approved assets`);
    if (retryButton) retryButton.hidden = true;
    const initial = get(selectedId) || assets().find(asset => asset.kind === 'character' && asset.view === 'front')
      || assets().find(asset => asset.kind === 'character') || registry.assets[0];
    select(initial.id);
  }
  function load() {
    if (registry) return Promise.resolve(registry);
    if (request) return request;
    state = 'loading';
    text(statusLabel, 'Loading approved assets…');
    if (retryButton) retryButton.hidden = true;
    request = fetch(registryUrl, {cache: 'no-cache'})
      .then(response => {
        if (!response.ok) throw new Error('model_asset_registry_unavailable');
        return response.json();
      })
      .then(value => {
        registry = validate(value);
        state = 'ready';
        renderRegistry();
        return registry;
      })
      .catch(error => {
        state = 'error';
        text(statusLabel, 'Approved assets could not be loaded.');
        if (retryButton) retryButton.hidden = false;
        throw error;
      })
      .finally(() => { request = null; });
    return request;
  }
  window.ZoeModelAssets = Object.freeze({
    load, assets, get, forPart, select,
    snapshot: () => ({status: state, selectedId, count: registry ? registry.assets.length : 0}),
  });

  if (!panel) return;
  selector?.addEventListener('change', () => select(selector.value));
  retryButton?.addEventListener('click', () => {
    if (previewFailed && selectedId) select(selectedId);
    else load().catch(() => {});
  });
  preview?.addEventListener('error', () => {
    previewFailed = true;
    preview.hidden = true;
    text(statusLabel, 'This asset preview could not be loaded.');
    if (retryButton) retryButton.hidden = false;
  });
  preview?.addEventListener('load', () => {
    previewFailed = false;
    preview.hidden = false;
    if (retryButton) retryButton.hidden = true;
    if (registry) text(statusLabel, `${registry.assets.length} approved assets`);
  });
  function syncView() {
    panel.hidden = !['creations', 'settings'].includes(document.body.dataset.zoeView);
    if (!panel.hidden) load().catch(() => {});
  }
  new MutationObserver(syncView).observe(document.body, {attributes: true, attributeFilter: ['data-zoe-view']});
  syncView();
})();
