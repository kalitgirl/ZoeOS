/* Project-authored, limited Cubism Core preview. Core is supplied by the host;
 * no SDK implementation or source artwork is included or changed here.
 * This renderer supports unmasked, normal-blend drawables. It does not author
 * facial keyforms, physics, poses, motion clips, or matching character artwork.
 */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ZoeLive2DCorePreview = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const INACTIVE = Object.freeze(['ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX',
    'ParamEyeBallY', 'ParamMouthOpenY', 'ParamMouthForm']);
  const MAX_BYTES = 64 * 1024 * 1024;
  const MAX_ENTRIES = 100000;
  // Core 6.0.1 can produce 1.0000001192092896 while interpolating two
  // opacity-one keyform dimensions. Accept only bounded float roundoff in
  // computed drawable opacity; apply a 0..1 opacity to the shader.
  const OPACITY_ROUNDOFF = 1e-6;
  const ID = /^[A-Za-z][A-Za-z0-9_.:-]*$/;
  const finite = Number.isFinite;
  function fail(code) { throw new Error(`invalid_cubism_preview:${code}`); }
  function count(value, code) {
    if (!Number.isInteger(value) || value < 0 || value > MAX_ENTRIES) fail(code);
    return value;
  }
  function ids(table, code) {
    const n = count(table?.count, `${code}_count`);
    if (!table.ids || table.ids.length !== n) fail(`${code}_ids`);
    const values = Array.from(table.ids);
    if (values.some(id => typeof id !== 'string' || !ID.test(id))
      || new Set(values).size !== n) fail(`${code}_ids`);
    return values;
  }
  function numbers(values, n, code) {
    if (!values || values.length !== n || Array.from(values).some(value => !finite(value))) fail(code);
  }
  function byteBuffer(value) {
    const view = value instanceof ArrayBuffer ? new Uint8Array(value)
      : value instanceof Uint8Array ? value : null;
    if (!view || !view.byteLength || view.byteLength > MAX_BYTES) fail('model_bytes');
    // Core owns a complete ArrayBuffer, never unrelated bytes from a view.
    return view.slice().buffer;
  }
  function frozenCopy(value) {
    const copy = JSON.parse(JSON.stringify(value));
    function freeze(item) {
      if (item && typeof item === 'object') {
        Object.values(item).forEach(freeze); Object.freeze(item);
      }
      return item;
    }
    return freeze(copy);
  }
  function createPreview(options) {
    const core = options?.core;
    if (!core?.Moc || typeof core.Moc.fromArrayBuffer !== 'function'
      || typeof core.Model?.fromMoc !== 'function' || !options?.canvas?.getContext) fail('adapters');
    if (!Array.isArray(options.allowedParameterIds)
      || options.allowedParameterIds.some(id => typeof id !== 'string' || !ID.test(id))
      || new Set(options.allowedParameterIds).size !== options.allowedParameterIds.length) fail('allowed_parameters');
    const allowed = new Set(options.allowedParameterIds);
    if (INACTIVE.some(id => allowed.has(id))) fail('inactive_facial_parameter');
    if (!Array.isArray(options.textureImages) || !options.textureImages.length
      || options.textureImages.length > 512) fail('textures');
    const bytes = byteBuffer(options.modelBytes);
    let moc = null, model = null, gl = null, disposed = false;
    const shaders = [], programs = [], buffers = [], textures = [];
    let enumeration = null, parameterIndex = null, partIndex = null;
    let p = null, parts = null, d = null, canvasInfo = null;
    let program = null, posBuffer = null, uvBuffer = null, indexBuffer = null;
    let positionLocation, uvLocation, canvasLocation, ppuLocation, opacityLocation,
      multiplyLocation, screenLocation;
    function alive() { if (disposed) fail('disposed'); }
    function dispose() {
      if (disposed) return;
      disposed = true;
      // Every acquired resource is released even if another release throws.
      let error = null;
      const attempt = action => { try { action(); } catch (value) { error ||= value; } };
      if (gl) {
        textures.forEach(value => attempt(() => gl.deleteTexture(value)));
        buffers.forEach(value => attempt(() => gl.deleteBuffer(value)));
        programs.forEach(value => attempt(() => gl.deleteProgram(value)));
        shaders.forEach(value => attempt(() => gl.deleteShader(value)));
      }
      if (model) attempt(() => model.release());
      if (moc) attempt(() => moc._release());
      // The host owns the canvas/context. Delete this preview's resources but
      // leave the context usable when the host retries on the same canvas.
      if (error) throw error;
    }
    function graphicsError() {
      if (gl.isContextLost?.()) fail('context_lost');
      if (gl.getError() !== gl.NO_ERROR) fail('webgl_error');
    }
    function supportedDrawables() {
      if (model.offscreens?.count) fail('unsupported_offscreens');
      const n = d.count;
      for (const name of ['textureIndices', 'constantFlags', 'maskCounts', 'opacities',
        'drawOrders', 'vertexPositions', 'vertexUvs', 'indices']) {
        if (!d[name] || d[name].length !== n) fail(`drawable_${name}`);
      }
      if (d.renderOrders && d.renderOrders.length !== n) fail('drawable_renderOrders');
      if (d.dynamicFlags && d.dynamicFlags.length !== n) fail('drawable_dynamicFlags');
      for (let i = 0; i < n; i++) {
        if (!Number.isInteger(d.maskCounts[i]) || d.maskCounts[i] < 0) fail('drawable_masks');
        if (d.maskCounts[i]) fail('unsupported_masks');
        if (!Number.isInteger(d.constantFlags[i]) || d.constantFlags[i] < 0
          || d.constantFlags[i] & ~15) fail('drawable_flags');
        if (d.constantFlags[i] & 3) fail('unsupported_blend');
        if (d.constantFlags[i] & 8) fail('unsupported_inverted_mask');
        if (!Number.isInteger(d.textureIndices[i]) || d.textureIndices[i] < 0
          || d.textureIndices[i] >= textures.length) fail('unbound_texture');
        const positions = d.vertexPositions[i], uvs = d.vertexUvs[i], indices = d.indices[i];
        if (!(positions instanceof Float32Array) || !positions.length || positions.length % 2
          || positions.length / 2 > 65536) fail('drawable_positions');
        numbers(positions, positions.length, 'drawable_positions');
        if (!(uvs instanceof Float32Array)) fail('drawable_uvs');
        numbers(uvs, positions.length, 'drawable_uvs');
        if (!(indices instanceof Uint16Array) || !indices.length || indices.length % 3
          || Array.from(indices).some(index => index >= positions.length / 2)) fail('drawable_indices');
        if (!finite(d.opacities[i]) || d.opacities[i] < -OPACITY_ROUNDOFF || d.opacities[i] > 1 + OPACITY_ROUNDOFF
          || !finite(d.drawOrders[i]) || (d.renderOrders && !finite(d.renderOrders[i]))) fail('drawable_state');
      }
      for (const name of ['multiplyColors', 'screenColors']) {
        if (d[name]) numbers(d[name], n * 4, `drawable_${name}`);
      }
    }
    function shader(type, source) {
      const handle = gl.createShader(type); if (!handle) fail('shader_allocation');
      shaders.push(handle); gl.shaderSource(handle, source); gl.compileShader(handle);
      if (!gl.getShaderParameter(handle, gl.COMPILE_STATUS)) fail('shader_compile');
      return handle;
    }
    function resize(width, height) {
      alive();
      if (![width, height].every(value => Number.isInteger(value) && value > 0 && value <= 8192)) fail('canvas_size');
      options.canvas.width = width; options.canvas.height = height;
      viewport(); graphicsError();
      return {width, height};
    }
    function viewport() {
      // Fit the model's canvas without stretching the owner's proportions.
      const width = options.canvas.width, height = options.canvas.height;
      const scale = Math.min(width / canvasInfo.CanvasWidth, height / canvasInfo.CanvasHeight);
      const fitWidth = Math.max(1, Math.round(canvasInfo.CanvasWidth * scale));
      const fitHeight = Math.max(1, Math.round(canvasInfo.CanvasHeight * scale));
      gl.viewport(Math.floor((width - fitWidth) / 2), Math.floor((height - fitHeight) / 2), fitWidth, fitHeight);
    }
    function setParameter(id, value) {
      alive();
      const index = parameterIndex.get(id);
      if (index === undefined || !allowed.has(id) || !finite(value)) return false;
      p.values[index] = Math.min(p.maximumValues[index], Math.max(p.minimumValues[index], value));
      return true;
    }
    function setPartOpacity(id, value) {
      alive();
      const index = partIndex.get(id);
      if (index === undefined || !finite(value)) return false;
      parts.opacities[index] = Math.min(1, Math.max(0, value)); return true;
    }
    function update(deltaSeconds = 0) {
      alive();
      if (!finite(deltaSeconds) || deltaSeconds < 0) fail('delta_seconds');
      // Core evaluates authored geometry. Time-based clips/physics belong to
      // their own controllers and must set actual parameters before update.
      model.update(); supportedDrawables(); return true;
    }
    function reset() {
      alive(); p.values.set(p.defaultValues); parts.opacities.fill(1); update();
    }
    function render() {
      alive(); supportedDrawables(); graphicsError();
      gl.useProgram(program); viewport();
      gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST);
      gl.enable(gl.BLEND); gl.blendEquation(gl.FUNC_ADD);
      // Output premultiplied RGB and alpha once; opacity affects both equally.
      gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.colorMask(true, true, true, true); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform4f(canvasLocation, canvasInfo.CanvasWidth, canvasInfo.CanvasHeight,
        canvasInfo.CanvasOriginX, canvasInfo.CanvasOriginY);
      gl.uniform1f(ppuLocation, canvasInfo.PixelsPerUnit);
      gl.uniform1i(gl.getUniformLocation(program, 'u_texture'), 0);
      gl.activeTexture(gl.TEXTURE0);
      gl.enableVertexAttribArray(positionLocation); gl.enableVertexAttribArray(uvLocation);
      const order = Array.from({length: d.count}, (_, i) => i)
        .sort((a, b) => (d.renderOrders || d.drawOrders)[a] - (d.renderOrders || d.drawOrders)[b] || a - b);
      let rendered = 0;
      for (const i of order) {
        const opacity = Math.min(1, Math.max(0, d.opacities[i]));
        if (!opacity || (d.dynamicFlags && !(d.dynamicFlags[i] & 1))) continue;
        gl.bindTexture(gl.TEXTURE_2D, textures[d.textureIndices[i]]);
        gl.uniform1f(opacityLocation, opacity);
        const mul = d.multiplyColors ? Array.from(d.multiplyColors.slice(i * 4, i * 4 + 4)) : [1, 1, 1, 1];
        const screen = d.screenColors ? Array.from(d.screenColors.slice(i * 4, i * 4 + 4)) : [0, 0, 0, 0];
        gl.uniform4f(multiplyLocation, ...mul); gl.uniform4f(screenLocation, ...screen);
        gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer); gl.bufferData(gl.ARRAY_BUFFER, d.vertexPositions[i], gl.STREAM_DRAW);
        gl.vertexAttribPointer(positionLocation, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, uvBuffer); gl.bufferData(gl.ARRAY_BUFFER, d.vertexUvs[i], gl.STATIC_DRAW);
        gl.vertexAttribPointer(uvLocation, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, d.indices[i], gl.STATIC_DRAW);
        gl.drawElements(gl.TRIANGLES, d.indices[i].length, gl.UNSIGNED_SHORT, 0); rendered++;
      }
      graphicsError(); return {renderedDrawables: rendered};
    }
    function snapshot() {
      alive();
      return frozenCopy({parameters: Object.fromEntries(enumeration.parameters.map((item, i) => [item.id, p.values[i]])),
        partOpacities: Object.fromEntries(enumeration.parts.map((item, i) => [item.id, parts.opacities[i]])),
        canvas: {width: options.canvas.width, height: options.canvas.height},
        artworkReady: false, activationReady: false});
    }
    try {
      const check = typeof core.Moc.hasMocConsistency === 'function' ? core.Moc.hasMocConsistency
        : core.Moc.prototype?.hasMocConsistency;
      if (typeof check !== 'function' || check.call(core.Moc, bytes) !== 1) fail('moc_consistency');
      moc = core.Moc.fromArrayBuffer(bytes); if (!moc || typeof moc._release !== 'function') fail('moc_creation');
      model = core.Model.fromMoc(moc);
      if (!model || typeof model.update !== 'function' || typeof model.release !== 'function') fail('model_creation');
      p = model.parameters; parts = model.parts; d = model.drawables; canvasInfo = model.canvasinfo;
      const parameterIds = ids(p, 'parameter'), partIds = ids(parts, 'part'), drawableIds = ids(d, 'drawable');
      for (const name of ['values', 'minimumValues', 'maximumValues', 'defaultValues']) numbers(p[name], p.count, `parameter_${name}`);
      if (!(p.values instanceof Float32Array)) fail('parameter_values');
      numbers(parts.opacities, parts.count, 'part_opacities');
      if (!(parts.opacities instanceof Float32Array)
        || Array.from(parts.opacities).some(value => value < 0 || value > 1)) fail('part_opacities');
      if (parameterIds.some((id, i) => p.minimumValues[i] > p.maximumValues[i]
        || p.defaultValues[i] < p.minimumValues[i] || p.defaultValues[i] > p.maximumValues[i]
        || p.values[i] < p.minimumValues[i] || p.values[i] > p.maximumValues[i])) fail('parameter_ranges');
      if (options.allowedParameterIds.some(id => !parameterIds.includes(id))) fail('unknown_allowed_parameter');
      for (const name of ['CanvasWidth', 'CanvasHeight', 'CanvasOriginX', 'CanvasOriginY', 'PixelsPerUnit']) {
        if (!finite(canvasInfo?.[name])) fail('model_canvas');
      }
      if (canvasInfo.CanvasWidth <= 0 || canvasInfo.CanvasHeight <= 0 || canvasInfo.PixelsPerUnit <= 0) fail('model_canvas');
      parameterIndex = new Map(parameterIds.map((id, i) => [id, i])); partIndex = new Map(partIds.map((id, i) => [id, i]));
      enumeration = frozenCopy({parameters: parameterIds.map((id, i) => ({id, min: p.minimumValues[i],
        max: p.maximumValues[i], default: p.defaultValues[i], active: allowed.has(id)})),
      parts: partIds.map(id => ({id})), drawables: drawableIds.map(id => ({id})),
      canvas: Object.fromEntries(['CanvasWidth', 'CanvasHeight', 'CanvasOriginX', 'CanvasOriginY', 'PixelsPerUnit'].map(name => [name, canvasInfo[name]])),
      consistencyChecked: true, supportedRendering: 'unmasked_normal_blend', artworkReady: false, activationReady: false});
      gl = options.canvas.getContext('webgl', {alpha: true, antialias: false, premultipliedAlpha: true, preserveDrawingBuffer: true});
      if (!gl) fail('webgl_unavailable');
      const vertex = shader(gl.VERTEX_SHADER, 'attribute vec2 a_position;attribute vec2 a_uv;varying vec2 v_uv;uniform vec4 u_canvas;uniform float u_ppu;void main(){vec2 p=(a_position*u_ppu+u_canvas.zw)/u_canvas.xy;gl_Position=vec4(p*2.0-1.0,0.0,1.0);v_uv=a_uv;}');
      const fragment = shader(gl.FRAGMENT_SHADER, 'precision mediump float;varying vec2 v_uv;uniform sampler2D u_texture;uniform float u_opacity;uniform vec4 u_multiply;uniform vec4 u_screen;void main(){vec4 c=texture2D(u_texture,v_uv);vec3 rgb=c.rgb*u_multiply.rgb;rgb=rgb+u_screen.rgb-rgb*u_screen.rgb;float a=c.a*u_opacity;gl_FragColor=vec4(rgb*a,a);}');
      program = gl.createProgram(); if (!program) fail('program_allocation'); programs.push(program);
      gl.attachShader(program, vertex); gl.attachShader(program, fragment); gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) fail('program_link');
      positionLocation = gl.getAttribLocation(program, 'a_position'); uvLocation = gl.getAttribLocation(program, 'a_uv');
      if (positionLocation < 0 || uvLocation < 0) fail('shader_attributes');
      canvasLocation = gl.getUniformLocation(program, 'u_canvas'); ppuLocation = gl.getUniformLocation(program, 'u_ppu');
      opacityLocation = gl.getUniformLocation(program, 'u_opacity'); multiplyLocation = gl.getUniformLocation(program, 'u_multiply');
      screenLocation = gl.getUniformLocation(program, 'u_screen');
      for (let i = 0; i < 3; i++) { const handle = gl.createBuffer(); if (!handle) fail('buffer_allocation'); buffers.push(handle); }
      [posBuffer, uvBuffer, indexBuffer] = buffers;
      const maximumTextureSize = gl.getParameter(gl.MAX_TEXTURE_SIZE);
      for (const image of options.textureImages) {
        const width = image?.naturalWidth ?? image?.width, height = image?.naturalHeight ?? image?.height;
        if (!Number.isInteger(width) || !Number.isInteger(height) || width <= 0 || height <= 0
          || width > maximumTextureSize || height > maximumTextureSize || image.complete === false) fail('texture_dimensions');
        const handle = gl.createTexture(); if (!handle) fail('texture_allocation'); textures.push(handle);
        gl.bindTexture(gl.TEXTURE_2D, handle);
        gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      }
      update(); resize(Math.round(canvasInfo.CanvasWidth), Math.round(canvasInfo.CanvasHeight)); render();
      return Object.freeze({enumerate() { alive(); return enumeration; }, setParameter, setPartOpacity,
        update, render, resize, reset, snapshot, dispose});
    } catch (error) {
      try { dispose(); } catch (_) { /* Preserve the primary initialization error. */ }
      throw error;
    }
  }
  return Object.freeze({createPreview, inactiveParameterIds: INACTIVE});
});
