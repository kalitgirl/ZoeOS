/* Explicit, limited playback of the earlier Zoe Cubism draft. The host supplies
 * an installed Core runtime; source artwork and the persistent avatar are not
 * changed. No model rendering is simulated when Core is unavailable. */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else { root.ZoeLive2DPlayback = api; api.mount(root); }
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const PREFIX = '/assets/live2d/zoe/';
  const CATALOG = `${PREFIX}draft-playback/motions.json`;
  const EXPORT = `${PREFIX}export-draft/`;
  const CORE_URL = '/runtime/live2d/live2dcubismcore.min.js';
  const FACIAL = new Set(['ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX',
    'ParamEyeBallY', 'ParamMouthOpenY', 'ParamMouthForm']);
  const MOTIONS = ['idle-breathe', 'small-nod', 'hair-sway'];
  const SHA = /^[a-f0-9]{64}$/;
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const fail = reason => { throw new Error(`invalid_draft_playback:${reason}`); };

  function assetURL(value, origin, base = origin + '/') {
    if (typeof value !== 'string' || !value || /[%\\?#]/.test(value)
      || value.split('/').some(part => part === '.' || part === '..')) fail('asset_url');
    const url = new URL(value, base);
    if (url.origin !== new URL(origin).origin || !url.pathname.startsWith(PREFIX)
      || !/^\/assets\/live2d\/zoe\/[A-Za-z0-9_./-]+$/.test(url.pathname)) fail('asset_url');
    return url.pathname;
  }
  function activeParameters(source) {
    if (!source || source.schema_version !== 1 || !Array.isArray(source.parameters)) fail('authoring');
    const seen = new Set(), active = [];
    for (const item of source.parameters) {
      if (!item || typeof item.id !== 'string' || !item.id || seen.has(item.id)
        || ![item.min, item.max, item.default].every(Number.isFinite)
        || item.min >= item.max || item.default < item.min || item.default > item.max
        || !Array.isArray(item.keyforms)) fail('authoring_parameters');
      seen.add(item.id);
      if (!FACIAL.has(item.id) && item.preview_support !== 'requires_paint'
        && item.keyforms.some(key => Array.isArray(key.effects) && key.effects.length)) active.push(item);
    }
    if (!active.length) fail('no_authored_parameters');
    return active;
  }
  function validateCatalog(catalog, origin) {
    if (!catalog || catalog.schema_version !== 1 || catalog.status !== 'earlier_draft_motion_demos'
      || catalog.artwork_ready !== false || catalog.production_ready !== false
      || !SHA.test(catalog.source_authoring?.sha256) || !Array.isArray(catalog.motions)
      || catalog.motions.length !== MOTIONS.length) fail('catalog');
    assetURL(catalog.source_authoring.url, origin);
    if (!assetURL(catalog.model_url, origin).startsWith(EXPORT)) fail('model_scope');
    const seen = new Set();
    for (const motion of catalog.motions) {
      if (!motion || !MOTIONS.includes(motion.id) || seen.has(motion.id)
        || typeof motion.name !== 'string' || typeof motion.description !== 'string'
        || !SHA.test(motion.sha256) || !Number.isFinite(motion.duration_seconds)
        || motion.duration_seconds <= 0 || typeof motion.loop !== 'boolean'
        || ![motion.fade_in_seconds, motion.fade_out_seconds].every(value => Number.isFinite(value) && value >= 0)
        || !Array.isArray(motion.parameter_ids) || !motion.parameter_ids.length
        || new Set(motion.parameter_ids).size !== motion.parameter_ids.length
        || motion.parameter_ids.some(id => typeof id !== 'string' || FACIAL.has(id))) fail('catalog_motion');
      if (!assetURL(motion.url, origin).startsWith(`${PREFIX}draft-playback/motions/`)) fail('motion_scope');
      seen.add(motion.id);
    }
    return catalog;
  }
  function blendParameters(parameters, tracks) {
    const values = new Map(parameters.map(item => [item.id, {item, sum: 0, weight: 0}]));
    for (const track of tracks) for (const sample of track.parameters || []) {
      const target = values.get(sample.id);
      if (!target || FACIAL.has(sample.id) || !Number.isFinite(sample.value)
        || !Number.isFinite(sample.weight) || sample.weight < 0 || sample.weight > 1) fail('motion_sample');
      target.sum += clamp(sample.value, target.item.min, target.item.max) * sample.weight;
      target.weight += sample.weight;
    }
    return [...values.values()].map(({item, sum, weight}) => ({id: item.id,
      value: clamp(weight > 1 ? sum / weight : item.default * (1 - weight) + sum, item.min, item.max)}));
  }
  async function waitForCore(host, signal, timeout = 10000) {
    const deadline = Date.now() + timeout;
    while (true) {
      if (signal.aborted) throw new Error('draft_playback_cancelled');
      try {
        if (host.Live2DCubismCore?.Version?.csmGetVersion() > 0) return host.Live2DCubismCore;
      } catch (_) { /* The embedded WASM runtime is still initializing. */ }
      if (Date.now() >= deadline) throw new Error('draft_core_initialization_timeout');
      await new Promise((resolve, reject) => {
        let timer;
        const cancelled = () => { host.clearTimeout(timer); reject(new Error('draft_playback_cancelled')); };
        timer = host.setTimeout(() => { signal.removeEventListener('abort', cancelled); resolve(); }, 25);
        signal.addEventListener('abort', cancelled, {once: true});
      });
    }
  }

  function createController(options) {
    const host = options.host, document = host.document, ui = options.ui;
    const origin = new URL(host.location.href).origin;
    const motionAPI = options.motionAPI || host.ZoeLive2DMotion;
    const previewAPI = options.previewAPI || host.ZoeLive2DCorePreview;
    const visible = options.visible || (() => !document.hidden && ui.panel.getClientRects().length > 0);
    const media = host.matchMedia?.('(prefers-reduced-motion: reduce)');
    let disposed = false, loading = null, abort = null, preview = null, player = null;
    let catalog = null, parameters = [], clips = new Map(), state = 'idle', raf = null, lastTime = null;
    const cleanups = [], images = new Set();
    let coreScript = null, verifiedCore = null, contextLost = false;
    const currentMotion = () => catalog?.motions.find(item => item.id === ui.select.value) || catalog?.motions[0];
    function status(text) { ui.status.textContent = text; }
    function reduced() { return Boolean(media?.matches); }
    function check() { if (disposed || abort?.signal.aborted) throw new Error('draft_playback_cancelled'); }
    function checkSignal(signal) { if (disposed || signal.aborted) throw new Error('draft_playback_cancelled'); }
    function controls() {
      ui.start.disabled = Boolean(loading) || Boolean(preview) || disposed || contextLost;
      ui.select.disabled = !preview || disposed;
      ui.play.disabled = !preview || reduced() || disposed;
      ui.pause.disabled = !preview || !player?.snapshot().tracks.length || reduced() || disposed;
      ui.pause.textContent = state === 'playing' ? 'Pause draft motion' : 'Resume draft motion';
      ui.reset.disabled = !preview || disposed;
    }
    function cancelFrame() { if (raf !== null) host.cancelAnimationFrame(raf); raf = null; lastTime = null; }
    function releaseImages() { images.forEach(image => { try { image.close?.(); } catch (_) {} }); images.clear(); }
    function releaseModel() {
      cancelFrame(); player?.destroy(); player = null;
      if (preview) { try { preview.dispose(); } catch (_) {} preview = null; }
      releaseImages(); parameters = []; clips.clear();
    }
    function neutral() { preview.reset(); preview.render(); }
    function runtimeFailure() { releaseModel(); state = 'error'; status('Draft playback could not continue. Start again to retry.'); controls(); }
    function pause(reason = 'Paused. Resume to continue the draft motion.') {
      if (state !== 'playing') return;
      cancelFrame(); state = 'paused'; status(reason); controls();
    }
    function reset() {
      if (!preview || disposed) return;
      cancelFrame(); player.cancel({immediate: true});
      try { neutral(); state = 'ready'; status(reduced() ? 'Neutral draft preview · Reduced motion enabled.' : 'Neutral earlier draft · Ready.'); }
      catch (_) { runtimeFailure(); }
      controls();
    }
    function frame(time) {
      raf = null;
      if (disposed || state !== 'playing') return;
      if (!visible()) { pause('Paused while the draft preview is hidden.'); return; }
      if (reduced()) { reset(); return; }
      try {
        const dt = lastTime === null ? 0 : clamp((time - lastTime) / 1000, 0, .1); lastTime = time;
        const sampled = player.update(dt);
        // Every frame starts from the authored defaults; repeated fades cannot
        // accumulate deformation or introduce unpainted facial motion.
        for (const item of blendParameters(parameters, sampled.tracks)) {
          if (preview.setParameter(item.id, item.value) !== true) fail('parameter_application');
        }
        preview.update(dt); preview.render();
        if (!player.snapshot().tracks.length) {
          state = 'ready'; neutral(); status('Draft motion finished · Returned to neutral.'); controls(); return;
        }
        raf = host.requestAnimationFrame(frame);
      } catch (_) { runtimeFailure(); }
    }
    function resume() {
      if (!preview || disposed || reduced() || !visible() || !player.snapshot().tracks.length) return;
      state = 'playing'; lastTime = null; status(`Playing ${currentMotion().name.toLowerCase()}.`);
      if (raf === null) raf = host.requestAnimationFrame(frame); controls();
    }
    function play() {
      if (!preview || disposed || reduced() || !visible()) return;
      const motion = currentMotion();
      try { player.play(clips.get(motion.id), {id: motion.id, loop: motion.loop}); resume(); }
      catch (_) { runtimeFailure(); }
    }
    function resize() {
      if (!preview || disposed) return;
      try {
        const width = Math.max(1, Math.round((ui.canvas.clientWidth || 240) * Math.min(host.devicePixelRatio || 1, 2)));
        preview.resize(width, Math.round(width * 1024 / 450)); preview.render();
      } catch (_) { runtimeFailure(); }
    }
    async function bytes(url, expected, limit = 64 * 1024 * 1024) {
      const signal = abort.signal; checkSignal(signal);
      const response = await host.fetch(url, {signal, credentials: 'same-origin', redirect: 'error', cache: 'no-cache'});
      if (!response.ok) fail('fetch');
      const length = Number(response.headers?.get('content-length'));
      if (Number.isFinite(length) && length > limit) fail('file_size');
      const value = await response.arrayBuffer(); checkSignal(signal);
      if (!value.byteLength || value.byteLength > limit) fail('file_size');
      if (expected) {
        if (!SHA.test(expected) || !host.crypto?.subtle) fail('integrity_support');
        const digest = new Uint8Array(await host.crypto.subtle.digest('SHA-256', value)); checkSignal(signal);
        if ([...digest].map(item => item.toString(16).padStart(2, '0')).join('') !== expected) fail('file_integrity');
      }
      return value;
    }
    async function json(url, hash) { return JSON.parse(new TextDecoder().decode(await bytes(url, hash, 2 * 1024 * 1024))); }
    async function loadCore(info) {
      const signal = abort.signal;
      if (verifiedCore?.sha256 === info.sha256) return verifiedCore.core;
      if (options.loadCore) return options.loadCore(info, signal);
      if (info.url !== CORE_URL || info.core_version !== '6.0.1' || !SHA.test(info.sha256)) fail('core_status');
      const hash = host.btoa(String.fromCharCode(...info.sha256.match(/../g).map(item => parseInt(item, 16))));
      await new Promise((resolve, reject) => {
        const script = document.createElement('script'); coreScript = script;
        script.src = CORE_URL; script.integrity = `sha256-${hash}`; script.crossOrigin = 'anonymous';
        const cancelled = () => { script.remove(); finish(new Error('draft_playback_cancelled')); };
        function finish(error) {
          script.onload = null; script.onerror = null; signal.removeEventListener('abort', cancelled);
          if (error) { script.remove(); coreScript = null; reject(error); } else resolve();
        }
        script.onload = () => finish(); script.onerror = () => finish(new Error('draft_core_load_failed'));
        signal.addEventListener('abort', cancelled, {once: true}); document.head.appendChild(script);
      });
      const core = await waitForCore(host, signal); checkSignal(signal);
      verifiedCore = {sha256: info.sha256, core}; return core;
    }
    async function imageFromBytes(value) {
      const signal = abort.signal;
      function owned(image) {
        if (disposed || signal.aborted) { try { image.close?.(); } catch (_) {} checkSignal(signal); }
        images.add(image); return image;
      }
      if (options.decodeImage) {
        return owned(await options.decodeImage(value));
      }
      const blob = new host.Blob([value], {type: 'image/png'});
      // HTMLImage preserves the renderer's UNPACK_FLIP_Y_WEBGL contract.
      // ImageBitmap ignores that WebGL flag and requires a different decoder.
      const url = host.URL.createObjectURL(blob);
      try {
        const image = new host.Image(); image.src = url; await image.decode(); return owned(image);
      } finally { host.URL.revokeObjectURL(url); }
    }
    function start() {
      if (disposed || preview || contextLost) return Promise.resolve(false);
      if (loading) return loading;
      abort = new AbortController(); state = 'loading'; status('Loading the earlier compiled Cubism draft…');
      loading = (async () => {
        const info = await json('/api/live2d/core/status');
        if (info.available !== true) { state = 'unavailable'; status('Cubism Core is not installed. Install the supported local runtime to start this draft preview.'); return false; }
        if (info.url !== CORE_URL || info.core_version !== '6.0.1' || !SHA.test(info.sha256)) fail('core_status');
        const [core, sourceCatalog, inventory] = await Promise.all([
          loadCore(info), json(CATALOG), json(`${EXPORT}inventory.json`)
        ]); check();
        catalog = validateCatalog(sourceCatalog, origin);
        const files = new Map();
        if (!Array.isArray(inventory.files)) fail('inventory');
        for (const file of inventory.files) {
          const url = assetURL(file.path, origin, origin + EXPORT);
          if (!url.startsWith(EXPORT) || files.has(url) || !SHA.test(file.sha256)) fail('inventory_file');
          files.set(url, file.sha256);
        }
        const hashFor = url => { const hash = files.get(url); if (!hash) fail('inventory_missing'); return hash; };
        const modelURL = assetURL(catalog.model_url, origin);
        const [source, model] = await Promise.all([
          json(assetURL(catalog.source_authoring.url, origin), catalog.source_authoring.sha256), json(modelURL, hashFor(modelURL))
        ]); check();
        if (source.model_id !== catalog.model_id) fail('model_identity');
        const authored = activeParameters(source), allowed = authored.map(item => item.id);
        if (model.Version !== 3 || !model.FileReferences || !Array.isArray(model.FileReferences.Textures)
          || !model.FileReferences.Textures.length || model.FileReferences.Textures.length > 512) fail('model3');
        const mocURL = assetURL(model.FileReferences.Moc, origin, origin + modelURL);
        const textureURLs = model.FileReferences.Textures.map(value => assetURL(value, origin, origin + modelURL));
        if (!mocURL.startsWith(EXPORT) || textureURLs.some(url => !url.startsWith(EXPORT))) fail('model_files');
        const [modelBytes, textureImages, documents] = await Promise.all([
          bytes(mocURL, hashFor(mocURL)),
          Promise.all(textureURLs.map(async url => imageFromBytes(await bytes(url, hashFor(url), 8 * 1024 * 1024)))),
          Promise.all(catalog.motions.map(async motion => {
            const doc = await json(assetURL(motion.url, origin), motion.sha256);
            const clip = motionAPI.validateMotion(doc, {parameterIds: allowed});
            if (clip.duration !== motion.duration_seconds || clip.loop !== motion.loop
              || clip.fadeIn !== motion.fade_in_seconds || clip.fadeOut !== motion.fade_out_seconds
              || clip.curves.length !== motion.parameter_ids.length
              || clip.curves.some(curve => !motion.parameter_ids.includes(curve.id))) fail('motion_metadata');
            return [motion.id, doc];
          }))
        ]); check();
        preview = previewAPI.createPreview({core, canvas: ui.canvas, modelBytes, textureImages, allowedParameterIds: allowed});
        releaseImages();
        const enumeration = preview.enumerate();
        if (enumeration.consistencyChecked !== true || !Array.isArray(enumeration.parameters)) fail('core_enumeration');
        parameters = authored.map(item => {
          const actual = enumeration.parameters.find(value => value.id === item.id);
          if (!actual?.active || ![actual.min, actual.max, actual.default].every(Number.isFinite)
            || ['min', 'max', 'default'].some(key => Math.abs(actual[key] - item[key]) > 1e-4)) fail('parameter_table');
          return actual;
        });
        if (enumeration.parameters.some(item => FACIAL.has(item.id) && item.active)) fail('facial_active');
        clips = new Map(documents); player = motionAPI.createPlayer({parameterIds: parameters.map(item => item.id)});
        state = 'ready'; resize(); if (!preview) return false;
        neutral(); ui.select.value = MOTIONS.includes(ui.select.value) ? ui.select.value : MOTIONS[0];
        ui.description.textContent = currentMotion().description;
        status(reduced() ? 'Neutral draft preview · Reduced motion enabled.' : 'Earlier Cubism draft loaded · Select a small motion demo.');
        return true;
      })().catch(error => {
        if (!disposed) {
          releaseModel(); abort.abort();
          if (!contextLost) { state = 'error'; status('Draft preview could not load. Check the local Cubism runtime and retry.'); }
        }
        return false;
      }).finally(() => { loading = null; releaseImages(); controls(); });
      controls(); return loading;
    }
    function listen(target, type, callback) {
      target.addEventListener(type, callback); cleanups.push(() => target.removeEventListener(type, callback));
    }
    function dispose() {
      if (disposed) return;
      disposed = true; abort?.abort(); releaseModel(); cleanups.splice(0).forEach(action => action());
      coreScript?.remove(); coreScript = null; state = 'disposed'; controls();
      verifiedCore = null;
    }
    listen(ui.start, 'click', start); listen(ui.play, 'click', play); listen(ui.reset, 'click', reset);
    listen(ui.pause, 'click', () => state === 'playing' ? pause() : resume());
    listen(ui.select, 'change', () => { if (catalog) ui.description.textContent = currentMotion().description; });
    listen(document, 'visibilitychange', () => { if (document.hidden) pause('Paused while this page is hidden.'); });
    listen(host, 'pagehide', event => event?.persisted ? pause('Paused while this page is away.') : dispose());
    listen(host, 'resize', resize);
    listen(ui.canvas, 'webglcontextlost', event => {
      event?.preventDefault?.();
      if (disposed) return;
      contextLost = true; releaseModel(); abort?.abort(); state = 'context_lost';
      status('Draft graphics context lost. Waiting for recovery; reload this page if recovery does not finish.'); controls();
    });
    listen(ui.canvas, 'webglcontextrestored', () => {
      if (disposed || !contextLost) return;
      contextLost = false; state = 'error'; status('Draft graphics context restored. Start the preview again.'); controls();
    });
    if (media?.addEventListener) listen(media, 'change', () => { if (reduced()) reset(); else controls(); });
    if (host.MutationObserver) {
      const observer = new host.MutationObserver(() => { if (!visible()) pause('Paused while the draft preview is hidden.'); });
      for (let node = ui.panel; node; node = node.parentElement) observer.observe(node, {attributes: true, attributeFilter: ['hidden', 'class', 'style']});
      cleanups.push(() => observer.disconnect());
    }
    controls();
    return Object.freeze({start, play, pause, resume, reset, resize, dispose,
      snapshot() { return {state, disposed, loaded: Boolean(preview), scheduled: raf !== null,
        model: preview?.snapshot() || null, motion: player?.snapshot() || null, artworkReady: false, activationReady: false}; }});
  }
  const api = {assetURL, activeParameters, validateCatalog, blendParameters, waitForCore, createController, controller: null,
    mount(host) {
      const document = host.document;
      if (!document || api.controller) return api.controller;
      const byId = id => document.getElementById(id);
      const ui = {panel: byId('live2DAuthoringPanel'), canvas: byId('live2DPlaybackCanvas'),
        status: byId('live2DPlaybackStatus'), description: byId('live2DPlaybackDescription'),
        start: byId('live2DPlaybackStart'), select: byId('live2DPlaybackMotion'), play: byId('live2DPlaybackPlay'),
        pause: byId('live2DPlaybackPause'), reset: byId('live2DPlaybackReset')};
      if (Object.values(ui).some(value => !value)) return null;
      api.controller = createController({host, ui}); return api.controller;
    }};
  return api;
});
