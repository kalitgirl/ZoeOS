/* Transparent-layer authoring preview. Cubism export remains an editor step. */
(function(root, factory) {
  const core = factory();
  if (typeof module === 'object' && module.exports) module.exports = core;
  else { root.ZoeLive2DAuthoringCore = core; core.mount(root); }
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const DEFAULT_EFFECT = {rotation: 0, translate_x: 0, translate_y: 0, scale_x: 1, scale_y: 1, opacity: 1};
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const finite = Number.isFinite;
  const fail = () => { throw new Error('invalid_live2d_authoring_package'); };
  function validatePackage(value) {
    if (!value || value.schema_version !== 1 || !value.model_id || value.compiled_model !== null
      || !value.canvas || !Number.isInteger(value.canvas.width) || value.canvas.width <= 0
      || !Number.isInteger(value.canvas.height) || value.canvas.height <= 0
      || !Array.isArray(value.layers) || !value.layers.length
      || !Array.isArray(value.deformers) || !value.deformers.length
      || !Array.isArray(value.parameters) || !value.parameters.length) fail();
    const deformers = new Map();
    for (const item of value.deformers) {
      if (!item || typeof item.id !== 'string' || !item.id || deformers.has(item.id)
        || !['rotation', 'warp'].includes(item.type)
        || !Array.isArray(item.pivot) || item.pivot.length !== 2 || !item.pivot.every(finite)) fail();
      deformers.set(item.id, item);
    }
    for (const item of value.deformers) {
      const seen = new Set([item.id]);
      let parent = item.parent;
      while (parent !== null) {
        if (!deformers.has(parent) || seen.has(parent)) fail();
        seen.add(parent); parent = deformers.get(parent).parent;
      }
    }
    const ids = new Set();
    for (const layer of value.layers) {
      if (!layer || typeof layer.id !== 'string' || !layer.id || ids.has(layer.id)
        || !deformers.has(layer.deformer_id)
        || !/^\/assets\/live2d\/zoe\/(?:layers\/)?[A-Za-z0-9_-]+\.png$/.test(layer.url)
        || !finite(layer.draw_order) || !Array.isArray(layer.bounds) || layer.bounds.length !== 4
        || !layer.bounds.every(finite) || layer.bounds[0] < 0 || layer.bounds[1] < 0
        || layer.bounds[2] <= 0 || layer.bounds[3] <= 0
        || layer.bounds[0] + layer.bounds[2] > value.canvas.width
        || layer.bounds[1] + layer.bounds[3] > value.canvas.height
        || !layer.mesh || !Array.isArray(layer.mesh.vertices) || !layer.mesh.vertices.length
        || !layer.mesh.vertices.every(p => Array.isArray(p) && p.length === 2 && p.every(finite))
        || !Array.isArray(layer.mesh.triangles) || !layer.mesh.triangles.length
        || !layer.mesh.triangles.every(t => Array.isArray(t) && t.length === 3
          && t.every(i => Number.isInteger(i) && i >= 0 && i < layer.mesh.vertices.length))) fail();
      ids.add(layer.id);
    }
    ids.clear();
    for (const parameter of value.parameters) {
      if (!parameter || typeof parameter.id !== 'string' || !parameter.id || ids.has(parameter.id)
        || ![parameter.min, parameter.max, parameter.default].every(finite)
        || parameter.min >= parameter.max || parameter.default < parameter.min || parameter.default > parameter.max
        || !Array.isArray(parameter.keyforms)
        || (!parameter.keyforms.length && parameter.preview_support !== 'requires_paint')) fail();
      if (parameter.source && (!/^(motion|pose)(\.[A-Za-z][A-Za-z0-9_]*)+$/.test(parameter.source.path)
        || !finite(parameter.source.scale) || !finite(parameter.source.offset))) fail();
      const values = new Set();
      for (const key of parameter.keyforms) {
        if (!finite(key.value) || key.value < parameter.min || key.value > parameter.max
          || values.has(key.value) || !Array.isArray(key.effects)) fail();
        values.add(key.value);
        const targets = new Set();
        for (const effect of key.effects) {
          if (!effect || !deformers.has(effect.deformer_id) || targets.has(effect.deformer_id)
            || Object.keys(DEFAULT_EFFECT).some(field => effect[field] !== undefined && !finite(effect[field]))
            || (effect.scale_x !== undefined && effect.scale_x <= 0)
            || (effect.scale_y !== undefined && effect.scale_y <= 0)) fail();
          targets.add(effect.deformer_id);
        }
      }
      ids.add(parameter.id);
    }
    return value;
  }
  function interpolateEffects(parameter, value) {
    if (parameter.preview_support === 'requires_paint') return {};
    const keys = [...parameter.keyforms].sort((a, b) => a.value - b.value);
    const number = clamp(value, parameter.min, parameter.max);
    let left = keys[0], right = keys[keys.length - 1];
    if (number <= left.value) right = left;
    else if (number >= right.value) left = right;
    else for (let i = 1; i < keys.length; i++) {
      if (number <= keys[i].value) { left = keys[i - 1]; right = keys[i]; break; }
    }
    const amount = left.value === right.value ? 0 : (number - left.value) / (right.value - left.value);
    const a = new Map(left.effects.map(effect => [effect.deformer_id, effect]));
    const b = new Map(right.effects.map(effect => [effect.deformer_id, effect]));
    const result = {};
    for (const id of new Set([...a.keys(), ...b.keys()])) {
      result[id] = {};
      for (const [field, fallback] of Object.entries(DEFAULT_EFFECT)) {
        const start = a.get(id)?.[field] ?? fallback, end = b.get(id)?.[field] ?? fallback;
        result[id][field] = start + (end - start) * amount;
      }
    }
    return result;
  }
  function createState(manifest) {
    validatePackage(manifest);
    const parameters = {}, visibleLayers = {};
    manifest.layers.forEach(layer => { visibleLayers[layer.id] = true; });
    function reset() { manifest.parameters.forEach(parameter => { parameters[parameter.id] = parameter.default; }); }
    reset();
    function setParameter(id, value) {
      const parameter = manifest.parameters.find(item => item.id === id);
      if (!parameter || parameter.preview_support === 'requires_paint' || !finite(value)) return false;
      parameters[id] = clamp(value, parameter.min, parameter.max); return true;
    }
    function capturePose(snapshot) {
      if (!snapshot || typeof snapshot !== 'object') return false;
      let changed = false;
      for (const parameter of manifest.parameters) {
        if (!parameter.source) continue;
        const value = parameter.source.path.split('.').reduce((current, field) => current?.[field], snapshot);
        if (finite(value)) changed = setParameter(parameter.id, value * parameter.source.scale + parameter.source.offset) || changed;
      }
      return changed;
    }
    return {setParameter, reset, capturePose,
      setLayerVisible(id, visible) {
        if (!Object.hasOwn(visibleLayers, id) || typeof visible !== 'boolean') return false;
        visibleLayers[id] = visible; return true;
      },
      snapshot: () => ({parameters: {...parameters}, visibleLayers: {...visibleLayers}}),
    };
  }
  function multiply(a, b) {
    return [a[0]*b[0]+a[2]*b[1], a[1]*b[0]+a[3]*b[1], a[0]*b[2]+a[2]*b[3], a[1]*b[2]+a[3]*b[3],
      a[0]*b[4]+a[2]*b[5]+a[4], a[1]*b[4]+a[3]*b[5]+a[5]];
  }
  function matrixFor(manifest, snapshot, layerId) {
    const layer = manifest.layers.find(item => item.id === layerId);
    if (!layer) return null;
    const effects = {};
    for (const parameter of manifest.parameters) {
      const value = snapshot.parameters[parameter.id] ?? parameter.default;
      for (const [id, effect] of Object.entries(interpolateEffects(parameter, value))) {
        if (!effects[id]) effects[id] = {...DEFAULT_EFFECT};
        const total = effects[id];
        total.rotation += effect.rotation; total.translate_x += effect.translate_x; total.translate_y += effect.translate_y;
        total.scale_x *= effect.scale_x; total.scale_y *= effect.scale_y; total.opacity *= effect.opacity;
      }
    }
    const hierarchy = [];
    let deformer = manifest.deformers.find(item => item.id === layer.deformer_id);
    while (deformer) { hierarchy.unshift(deformer); deformer = manifest.deformers.find(item => item.id === deformer.parent); }
    let matrix = [1, 0, 0, 1, 0, 0], opacity = snapshot.visibleLayers[layerId] === false ? 0 : 1;
    for (const item of hierarchy) {
      const effect = effects[item.id] || DEFAULT_EFFECT;
      const angle = effect.rotation * Math.PI / 180, cos = Math.cos(angle), sin = Math.sin(angle);
      const [x, y] = item.pivot;
      const a = cos * effect.scale_x, b = sin * effect.scale_x, c = -sin * effect.scale_y, d = cos * effect.scale_y;
      matrix = multiply(matrix, [a, b, c, d, x + effect.translate_x - a*x - c*y, y + effect.translate_y - b*x - d*y]);
      opacity *= clamp(effect.opacity, 0, 1);
    }
    return {matrix, opacity};
  }
  function mount(root) {
    const document = root.document;
    const panel = document?.getElementById('live2DAuthoringPanel');
    if (!panel) return;
    const find = id => document.getElementById(id);
    const canvas = find('live2DAuthoringCanvas'), context = canvas.getContext('2d');
    const selector = find('live2DLayerSelect'), visible = find('live2DLayerVisible'), isolate = find('live2DLayerIsolate');
    const mesh = find('live2DShowMesh'), follow = find('live2DFollowPose'), controls = find('live2DParameters');
    const status = find('live2DAuthoringStatus'), retry = find('live2DAuthoringRetry');
    const tree = find('live2DDeformerTree'), details = find('live2DLayerDetails');
    let manifest = null, state = null, request = null, selectedLayer = null, phase = 'idle', frame = null, lastPoseTime = 0;
    const images = new Map(), sliders = new Map();
    const updateStatus = text => { status.textContent = text; };
    const readyStatus = () => updateStatus(`${manifest.layers.length} layers · Production authoring pending`);
    function selected() { return manifest?.layers.find(layer => layer.id === selectedLayer) || null; }
    function draw() {
      if (!manifest || phase !== 'ready') return;
      context.setTransform(1, 0, 0, 1, 0, 0); context.clearRect(0, 0, canvas.width, canvas.height);
      const snapshot = state.snapshot();
      for (const layer of [...manifest.layers].sort((a, b) => a.draw_order - b.draw_order)) {
        if (isolate.checked && selectedLayer && layer.id !== selectedLayer) continue;
        const transform = matrixFor(manifest, snapshot, layer.id);
        if (!transform.opacity) continue;
        context.save(); context.setTransform(...transform.matrix); context.globalAlpha = transform.opacity;
        context.drawImage(images.get(layer.id), ...layer.bounds);
        if (mesh.checked && (!selectedLayer || layer.id === selectedLayer)) {
          context.strokeStyle = '#ff83e1'; context.lineWidth = 1.5;
          for (const triangle of layer.mesh.triangles) {
            context.beginPath(); triangle.forEach((index, i) => {
              const point = layer.mesh.vertices[index];
              if (i) context.lineTo(...point); else context.moveTo(...point);
            }); context.closePath(); context.stroke();
          }
        }
        context.restore();
      }
    }
    function refreshSliders() {
      if (!state) return;
      const values = state.snapshot().parameters;
      for (const [id, nodes] of sliders) { nodes.input.value = values[id]; nodes.output.value = Number(values[id].toFixed(3)); }
    }
    function stopFollowing() { if (frame !== null) root.cancelAnimationFrame(frame); frame = null; }
    function syncFollowing() {
      stopFollowing();
      if (!follow.checked || panel.hidden || document.hidden || phase !== 'ready') return;
      function tick(time) {
        frame = null;
        if (!follow.checked || panel.hidden || document.hidden || phase !== 'ready') return;
        if (time - lastPoseTime >= 33) { capturePose(); lastPoseTime = time; }
        frame = root.requestAnimationFrame(tick);
      }
      frame = root.requestAnimationFrame(tick);
    }
    function capturePose() {
      if (!state || !root.ZoeMotionRig?.snapshot) return false;
      const result = state.capturePose(root.ZoeMotionRig.snapshot());
      if (result) { refreshSliders(); draw(); }
      return result;
    }
    function selectLayer(id) {
      if (!manifest || (id && !manifest.layers.some(layer => layer.id === id))) return false;
      selectedLayer = id || null; selector.value = id || '';
      const layer = selected(); visible.disabled = !layer; isolate.disabled = !layer;
      visible.checked = !layer || state.snapshot().visibleLayers[layer.id];
      const notes = !layer?.limitations ? [] : Array.isArray(layer.limitations) ? layer.limitations : [layer.limitations];
      details.textContent = layer ? [layer.name, ...notes].join(' · ')
        : 'Layered rig draft · Production authoring pending';
      const download = find('live2DLayerDownload');
      download.hidden = !layer;
      if (layer) { download.href = layer.url; download.download = `${layer.id}.png`; }
      draw(); return true;
    }
    function renderTree(parent, host) {
      for (const item of manifest.deformers.filter(deformer => deformer.parent === parent)) {
        const entry = document.createElement('li'); entry.textContent = item.name || item.id;
        const children = document.createElement('ul'); renderTree(item.id, children);
        if (children.children.length) entry.appendChild(children);
        host.appendChild(entry);
      }
    }
    function renderControls() {
      selector.replaceChildren();
      const all = document.createElement('option'); all.value = ''; all.textContent = 'All layers'; selector.appendChild(all);
      for (const layer of [...manifest.layers].sort((a, b) => b.draw_order - a.draw_order)) {
        const option = document.createElement('option'); option.value = layer.id; option.textContent = layer.name; selector.appendChild(option);
      }
      selector.disabled = false; controls.replaceChildren(); sliders.clear();
      for (const parameter of manifest.parameters) {
        const label = document.createElement('label'); label.className = 'live2d-parameter';
        const name = document.createElement('span');
        const needsPaint = parameter.preview_support === 'requires_paint';
        name.textContent = `${parameter.name || parameter.id} (${parameter.id})${needsPaint ? ' · Paint needed' : ''}`;
        const input = document.createElement('input'); input.type = 'range'; input.min = parameter.min; input.max = parameter.max;
        input.step = parameter.step || (parameter.max - parameter.min) / 100; input.id = `live2DParameter-${parameter.id}`;
        input.disabled = needsPaint;
        const output = document.createElement('output'); output.htmlFor = input.id;
        label.append(name, input, output); controls.appendChild(label); sliders.set(parameter.id, {input, output});
        input.addEventListener('input', () => {
          follow.checked = false; stopFollowing(); state.setParameter(parameter.id, Number(input.value)); refreshSliders(); draw();
        });
      }
      tree.replaceChildren(); renderTree(null, tree);
      canvas.width = manifest.canvas.width; canvas.height = manifest.canvas.height;
      find('live2DModelName').textContent = manifest.name || 'Layered rig draft · Production authoring pending';
      find('live2DDownloads').hidden = false;
      const psd = manifest.artifacts?.psd?.url;
      const psdLink = find('live2DPSDDownload');
      psdLink.hidden = !psd || !/^\/assets\/live2d\/zoe\/[A-Za-z0-9_-]+\.psd$/.test(psd);
      if (!psdLink.hidden) { psdLink.href = psd; psdLink.download = psd.split('/').pop(); }
      refreshSliders(); selectLayer(''); find('live2DResetPose').disabled = false; find('live2DUsePose').disabled = false;
      follow.disabled = false; mesh.disabled = false;
    }
    function loadImage(layer) {
      return new Promise((resolve, reject) => {
        const image = new root.Image();
        image.onload = () => {
          if (image.naturalWidth !== layer.bounds[2] || image.naturalHeight !== layer.bounds[3]) {
            reject(new Error('authoring_layer_dimensions_mismatch')); return;
          }
          images.set(layer.id, image); resolve();
        };
        image.onerror = () => reject(new Error('authoring_layer_unavailable'));
        image.src = layer.url;
      });
    }
    function load() {
      if (phase === 'ready') return Promise.resolve(manifest);
      if (request) return request;
      phase = 'loading'; retry.hidden = true; updateStatus('Loading authored layers…');
      request = root.fetch('/assets/live2d/zoe/authoring.json', {cache: 'no-cache'})
        .then(response => { if (!response.ok) throw new Error('authoring_package_unavailable'); return response.json(); })
        .then(value => { manifest = validatePackage(value); state = createState(manifest); images.clear(); return Promise.all(manifest.layers.map(loadImage)); })
        .then(() => { phase = 'ready'; renderControls(); readyStatus(); draw(); syncFollowing(); return manifest; })
        .catch(error => { phase = 'error'; stopFollowing(); retry.hidden = false; updateStatus('Authoring preview could not be loaded.'); throw error; })
        .finally(() => { request = null; });
      return request;
    }
    root.ZoeLive2DAuthoring = Object.freeze({load, selectLayer, capturePose,
      layers: () => manifest ? JSON.parse(JSON.stringify(manifest.layers)) : [],
      parameters: () => manifest ? JSON.parse(JSON.stringify(manifest.parameters)) : [],
      setParameter(id, value) { if (!state || !state.setParameter(id, value)) return false; refreshSliders(); draw(); return true; },
      reset() { if (!state) return; follow.checked = false; stopFollowing(); state.reset(); refreshSliders(); draw(); },
      setLayerVisible(id, value) { if (!state || !state.setLayerVisible(id, value)) return false; if (selectedLayer === id) visible.checked = value; draw(); return true; },
      snapshot: () => ({status: phase, selectedLayer, following: follow.checked, ...(state ? state.snapshot() : {})}),
    });
    selector.addEventListener('change', () => selectLayer(selector.value));
    visible.addEventListener('change', () => root.ZoeLive2DAuthoring.setLayerVisible(selectedLayer, visible.checked));
    isolate.addEventListener('change', draw); mesh.addEventListener('change', draw); follow.addEventListener('change', syncFollowing);
    find('live2DResetPose').addEventListener('click', root.ZoeLive2DAuthoring.reset);
    find('live2DUsePose').addEventListener('click', capturePose);
    retry.addEventListener('click', () => load().catch(() => {}));
    root.addEventListener('zoe:model-asset-selected', event => {
      if (phase !== 'ready') return;
      const matches = manifest.layers.filter(item => [...(item.source_asset_ids || []), ...(item.reference_asset_ids || [])].includes(event.detail?.assetId));
      const layer = matches.find(item => item.id === 'Body_Torso') || matches.find(item => item.id === 'Face_Base') || matches[0];
      if (layer) { selectLayer(layer.id); return; }
      // Supplied facial JPEGs are still unaligned source states. Inspect their
      // corresponding draft region without replacing art or enabling controls.
      // Read classification from the registered asset, not event payload claims.
      const source = root.ZoeModelAssets?.get?.(event.detail?.assetId);
      if (source?.asset_family !== 'facial_part') return;
      const region = source.region === 'mouth' ? 'Mouth_Base'
        : ['eyelid', 'iris', 'eye', 'eyebrow', 'eyebrows', 'face'].includes(source.region) ? 'Face_Base' : null;
      if (region && manifest.layers.some(item => item.id === region)) selectLayer(region);
    });
    function syncView() {
      panel.hidden = !['settings', 'creations'].includes(document.body.dataset.zoeView);
      if (!panel.hidden) load().catch(() => {});
      syncFollowing();
    }
    new root.MutationObserver(syncView).observe(document.body, {attributes: true, attributeFilter: ['data-zoe-view']});
    document.addEventListener('visibilitychange', syncFollowing); root.addEventListener('pagehide', stopFollowing);
    root.addEventListener('pageshow', syncFollowing); syncView();
  }
  return {validatePackage, interpolateEffects, createState, matrixFor, mount};
});
