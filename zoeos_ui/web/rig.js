(() => {
  'use strict';

  // A skipped initial call must not consume the once-only startup guard.
  let started = false;
  window.ZoeStartLegacyRig = function startLegacyRig() {
  if (window.ZoeIntegratedRigActive || started) return;
  started = true;

  const avatar = document.getElementById('zoeAvatar');
  const canvas = document.getElementById('zoeCanvas');
  if (!avatar || !canvas) return;
  // One renderer owns this canvas, even if a host injects the script twice.
  if (canvas.dataset.rigInitialized === 'true') return;
  canvas.dataset.rigInitialized = 'true';
  let frame = null;
  let failed = false;
  let disposed = false;
  let image = null;
  let loaded = false, clock = 0, lastFrame = null;
  const ownerState = window.ZoeMotionRig?.snapshot();
  let paused = ownerState?.paused === true, suspended = ownerState?.suspended === true;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  function cancelFrame() {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    lastFrame = null;
  }
  function visible() { return !failed && !disposed && !document.hidden && !suspended; }
  function moving() { return visible() && !paused && !reducedMotion.matches; }
  function syncLoop() {
    cancelFrame();
    if (loaded && visible()) frame = requestAnimationFrame(render);
  }
  function detachLifecycle() {
    document.removeEventListener?.('visibilitychange', syncLoop);
    if (reducedMotion.removeEventListener) reducedMotion.removeEventListener('change', syncLoop);
    else if (reducedMotion.removeListener) reducedMotion.removeListener(syncLoop);
    window.removeEventListener?.('pagehide', onPageHide);
    window.removeEventListener?.('pageshow', onPageShow);
  }
  function onPageHide(event) {
    if (event.persisted) { suspended = true; syncLoop(); }
    else destroy();
  }
  function onPageShow() { suspended = false; syncLoop(); }

  function useStaticFallback() {
    failed = true;
    cancelFrame();
    detachLifecycle();
    avatar.classList.remove('rig-ready');
    avatar.dataset.rig = 'static-fallback';
    if (window.ZoeMeshRig) window.ZoeMeshRig.supported = false;
  }

  function destroy() {
    if (disposed) return;
    disposed = true;
    useStaticFallback();
    canvas.removeEventListener('webglcontextlost', useStaticFallback);
    // A late image callback or an already-dequeued frame must not reclaim the
    // avatar after its presence owner has disposed this renderer.
    if (image) { image.onload = null; image.onerror = null; }
  }

  // Publish teardown even when context creation or shader startup fails.
  window.ZoeMeshRig = {
    supported: false, destroy,
    setPaused(value) { if (!failed && !disposed && paused !== (value === true)) { paused = value === true; syncLoop(); } },
    setSuspended(value) { if (!failed && !disposed && suspended !== (value === true)) { suspended = value === true; syncLoop(); } },
  };

  canvas.addEventListener('webglcontextlost', useStaticFallback);

  let gl;
  try {
    gl = canvas.getContext('webgl', {
      alpha: true,
      antialias: true,
      premultipliedAlpha: false,
      preserveDrawingBuffer: false,
    });
  } catch (error) {
    useStaticFallback();
    return;
  }

  if (!gl) {
    useStaticFallback();
    return;
  }

  const vertexSource = `
    attribute vec2 a_position;
    attribute vec2 a_texcoord;
    varying vec2 v_texcoord;
    void main() {
      gl_Position = vec4(a_position, 0.0, 1.0);
      v_texcoord = a_texcoord;
    }
  `;

  const fragmentSource = `
    precision mediump float;
    uniform sampler2D u_texture;
    varying vec2 v_texcoord;
    void main() {
      gl_FragColor = texture2D(u_texture, v_texcoord);
    }
  `;

  function compile(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(shader) || 'shader_compile_failed');
    }
    return shader;
  }

  let program;
  try {
    program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, vertexSource));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, fragmentSource));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program) || 'program_link_failed');
    }
  } catch (error) {
    console.warn('Zoe mesh rig unavailable:', error);
    useStaticFallback();
    return;
  }

  const positionLocation = gl.getAttribLocation(program, 'a_position');
  const texcoordLocation = gl.getAttribLocation(program, 'a_texcoord');
  const textureLocation = gl.getUniformLocation(program, 'u_texture');
  const positionBuffer = gl.createBuffer();
  const texcoordBuffer = gl.createBuffer();
  const texture = gl.createTexture();

  const columns = 20;
  const rows = 36;
  const base = [];
  const texcoords = [];

  function addVertex(x, y) {
    base.push(x, y);
    texcoords.push(x, y);
  }

  for (let row = 0; row < rows; row += 1) {
    const y0 = row / rows;
    const y1 = (row + 1) / rows;
    for (let column = 0; column < columns; column += 1) {
      const x0 = column / columns;
      const x1 = (column + 1) / columns;
      addVertex(x0, y0); addVertex(x1, y0); addVertex(x0, y1);
      addVertex(x0, y1); addVertex(x1, y0); addVertex(x1, y1);
    }
  }

  const baseVertices = new Float32Array(base);
  const textureVertices = new Float32Array(texcoords);
  const deformed = new Float32Array(baseVertices.length);
  const aspect = 125 / 230;

  function smoothstep(edge0, edge1, value) {
    const x = Math.max(0, Math.min(1, (value - edge0) / (edge1 - edge0 || 1)));
    return x * x * (3 - 2 * x);
  }

  function interval(value, min, max, feather = 0.05) {
    return smoothstep(min - feather, min + feather, value) *
      (1 - smoothstep(max - feather, max + feather, value));
  }

  function rotate(x, y, pivotX, pivotY, angle) {
    const px = (x - pivotX) * aspect;
    const py = y - pivotY;
    const cosine = Math.cos(angle);
    const sine = Math.sin(angle);
    const rx = px * cosine - py * sine;
    const ry = px * sine + py * cosine;
    return [rx / aspect + pivotX, ry + pivotY];
  }

  function blendPoint(x, y, target, weight) {
    return [
      x + (target[0] - x) * weight,
      y + (target[1] - y) * weight,
    ];
  }

  function classOn(name) {
    return avatar.classList.contains(name);
  }

  function motionState(time) {
    const state = {
      bodyX: 0,
      bodyY: 0,
      bodyTilt: 0,
      chestScale: 0,
      headAngle: 0,
      headX: 0,
      headY: 0,
      leftArm: 0,
      rightArm: 0,
      leftLeg: 0,
      rightLeg: 0,
      hair: 0,
    };

    if (reducedMotion.matches) return state;

    state.hair = Math.sin(time * 1.55) * 0.0025;
    state.bodyY -= Math.sin(time * 1.6) * 0.0018;
    state.chestScale = Math.sin(time * 1.6) * 0.0022;
    state.bodyTilt = Math.sin(time * 0.72) * 0.0028;

    if (classOn('walking')) {
      const phase = time * 8.2;
      const stride = Math.sin(phase);
      state.leftLeg = stride * 0.065;
      state.rightLeg = -stride * 0.065;
      state.leftArm = -stride * 0.035;
      state.rightArm = stride * 0.035;
      state.bodyY -= Math.abs(stride) * 0.0055;
      state.bodyX += stride * 0.0028;
      state.bodyTilt += stride * 0.005;
      state.hair += -stride * 0.004;
    }

    if (classOn('speaking')) {
      state.bodyY -= Math.sin(time * 5.4) * 0.0014;
      state.headAngle += Math.sin(time * 3.1) * 0.006;
      state.chestScale += Math.sin(time * 3.8) * 0.0015;
    }

    if (classOn('g-wave')) {
      state.rightArm += -0.22 + Math.sin(time * 10.5) * 0.13;
      state.headAngle -= 0.022;
      state.bodyX -= 0.003;
    }
    if (classOn('g-point')) {
      state.rightArm -= 0.17;
      state.bodyX -= 0.004;
      state.headAngle -= 0.014;
    }
    if (classOn('g-nod')) {
      state.headY += Math.sin(time * 10.0) * 0.008;
    }
    if (classOn('g-thinking')) {
      state.headAngle += 0.045;
      state.rightArm -= 0.035;
      state.headX += 0.002;
    }
    if (classOn('g-celebrate')) {
      const bounce = Math.abs(Math.sin(time * 8.8));
      state.leftArm += 0.13;
      state.rightArm -= 0.13;
      state.bodyY -= bounce * 0.009;
      state.headAngle += Math.sin(time * 6.0) * 0.014;
      state.hair += Math.sin(time * 7.2) * 0.005;
    }
    if (classOn('g-flirty')) {
      state.headAngle -= 0.052;
      state.bodyTilt -= 0.008;
      state.hair += Math.sin(time * 2.7) * 0.005;
    }
    if (classOn('g-laugh')) {
      state.headY -= Math.abs(Math.sin(time * 9.0)) * 0.007;
      state.bodyY -= Math.abs(Math.sin(time * 9.0)) * 0.003;
      state.chestScale += Math.sin(time * 9.0) * 0.002;
    }
    if (classOn('g-comfort')) {
      state.leftArm += 0.045;
      state.rightArm -= 0.045;
      state.headAngle += 0.018;
      state.bodyTilt += 0.005;
    }
    if (classOn('g-listen')) {
      state.headAngle -= 0.018;
      state.headY += 0.002;
      state.headX -= 0.002;
    }
    if (classOn('g-shy')) {
      state.headAngle += 0.04;
      state.bodyX += 0.003;
      state.rightArm -= 0.025;
    }
    if (classOn('g-typing')) {
      state.leftArm -= 0.028 + Math.sin(time * 12.0) * 0.009;
      state.rightArm += 0.028 + Math.sin(time * 12.0 + 1.4) * 0.009;
    }
    if (classOn('g-stretch')) {
      state.leftArm += 0.08;
      state.rightArm -= 0.08;
      state.bodyY -= 0.004;
      state.chestScale += 0.003;
    }
    if (classOn('g-look_around')) {
      state.headAngle += Math.sin(time * 2.8) * 0.055;
      state.headX += Math.sin(time * 2.1) * 0.003;
    }
    if (classOn('g-boot_tap')) {
      state.rightLeg += Math.sin(time * 12.0) * 0.035;
    }
    if (classOn('g-hair_play')) {
      state.rightArm -= 0.06;
      state.headAngle -= 0.012;
      state.hair += Math.sin(time * 4.0) * 0.006;
    }
    if (classOn('g-sleeve_adjust')) {
      state.leftArm += 0.025 + Math.sin(time * 7.0) * 0.018;
      state.rightArm -= 0.035;
    }
    if (classOn('g-hat_straighten')) {
      state.rightArm -= 0.11;
      state.headAngle += Math.sin(time * 4.4) * 0.012;
    }
    if (classOn('g-pendant_touch')) {
      state.rightArm -= 0.075;
      state.headAngle += 0.012;
    }
    if (classOn('g-nail_check')) {
      state.leftArm += 0.065;
      state.headAngle -= 0.038;
      state.headX -= 0.002;
    }
    if (classOn('g-weight_shift')) {
      state.bodyX += Math.sin(time * 2.2) * 0.007;
      state.bodyTilt += Math.sin(time * 2.2) * 0.016;
      state.leftLeg += 0.018;
      state.rightLeg -= 0.012;
    }
    if (classOn('g-arms_fold_unfold')) {
      state.leftArm += 0.09 + Math.sin(time * 3.4) * 0.025;
      state.rightArm -= 0.09 + Math.sin(time * 3.4 + 1.0) * 0.025;
    }
    if (classOn('g-small_sigh')) {
      const sigh = Math.max(0, Math.sin(time * 2.0));
      state.bodyY += sigh * 0.003;
      state.chestScale -= sigh * 0.002;
      state.headAngle += sigh * 0.012;
    }
    if (classOn('g-private_smile')) {
      state.headAngle -= 0.018;
      state.headY -= 0.002;
      state.bodyTilt -= 0.003;
    }

    return state;
  }

  function deformPoint(x, y, state) {
    let dx = x + state.bodyX;
    let dy = y + state.bodyY;

    const headWeight = interval(y, 0.03, 0.34, 0.055) * interval(x, 0.20, 0.82, 0.10);
    const torsoWeight = interval(y, 0.28, 0.61, 0.08) * interval(x, 0.22, 0.80, 0.10);
    const leftArmWeight = interval(y, 0.29, 0.69, 0.07) * interval(x, 0.03, 0.46, 0.075);
    const rightArmWeight = interval(y, 0.29, 0.70, 0.07) * interval(x, 0.56, 0.98, 0.075);
    const leftLegWeight = interval(y, 0.57, 1.02, 0.06) * interval(x, 0.19, 0.55, 0.08);
    const rightLegWeight = interval(y, 0.57, 1.02, 0.06) * interval(x, 0.47, 0.83, 0.08);
    const hairWeight = interval(y, 0.05, 0.57, 0.08) * Math.max(
      interval(x, 0.04, 0.37, 0.08),
      interval(x, 0.62, 0.96, 0.08),
    );

    if (torsoWeight > 0) {
      const target = rotate(dx, dy, 0.52, 0.53, state.bodyTilt);
      target[0] += (dx - 0.52) * state.chestScale;
      [dx, dy] = blendPoint(dx, dy, target, torsoWeight);
    }

    if (headWeight > 0) {
      const target = rotate(dx, dy, 0.52, 0.31, state.headAngle);
      target[0] += state.headX;
      target[1] += state.headY;
      [dx, dy] = blendPoint(dx, dy, target, headWeight);
    }

    if (leftArmWeight > 0 && state.leftArm) {
      const target = rotate(dx, dy, 0.36, 0.35, state.leftArm);
      [dx, dy] = blendPoint(dx, dy, target, leftArmWeight);
    }

    if (rightArmWeight > 0 && state.rightArm) {
      const target = rotate(dx, dy, 0.69, 0.35, state.rightArm);
      [dx, dy] = blendPoint(dx, dy, target, rightArmWeight);
    }

    if (leftLegWeight > 0 && state.leftLeg) {
      const target = rotate(dx, dy, 0.43, 0.60, state.leftLeg);
      [dx, dy] = blendPoint(dx, dy, target, leftLegWeight);
    }

    if (rightLegWeight > 0 && state.rightLeg) {
      const target = rotate(dx, dy, 0.59, 0.60, state.rightLeg);
      [dx, dy] = blendPoint(dx, dy, target, rightLegWeight);
    }

    dx += state.hair * hairWeight * ((y - 0.05) / 0.52);
    return [dx, dy];
  }

  gl.useProgram(program);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  gl.bindBuffer(gl.ARRAY_BUFFER, texcoordBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, textureVertices, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(texcoordLocation);
  gl.vertexAttribPointer(texcoordLocation, 2, gl.FLOAT, false, 0, 0);

  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, texture);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.uniform1i(textureLocation, 0);

  image = new Image();
  image.decoding = 'async';

  image.onload = () => {
    if (failed) return;
    try {
      if (!image.naturalWidth || !image.naturalHeight) {
        throw new Error('avatar_image_empty');
      }
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      if (gl.getError() !== gl.NO_ERROR) throw new Error('avatar_texture_upload_failed');
      loaded = true;
      syncLoop();
    } catch (error) {
      console.warn('Zoe mesh texture unavailable:', error);
      useStaticFallback();
    }
  };

  image.onerror = useStaticFallback;

  function render(milliseconds) {
    frame = null;
    if (!visible()) return;
    try {
      // The clock only advances while active; background time never becomes a
      // jump in the next pose. Reduced motion paints one neutral frame.
      if (moving() && lastFrame !== null) clock += Math.min(.05, Math.max(0, (milliseconds - lastFrame) / 1000));
      lastFrame = moving() ? milliseconds : null;
      draw(clock * 1000);
      if (gl.getError() !== gl.NO_ERROR) throw new Error('avatar_draw_failed');
      // Keep the static image visible until the first frame really draws.
      avatar.classList.add('rig-ready');
      avatar.dataset.rig = 'mesh';
      if (moving()) frame = requestAnimationFrame(render);
    } catch (error) {
      console.warn('Zoe mesh drawing unavailable:', error);
      useStaticFallback();
    }
  }

  function draw(milliseconds) {
    const time = milliseconds / 1000;
    const state = motionState(time);

    for (let index = 0; index < baseVertices.length; index += 2) {
      const x = baseVertices[index];
      const y = baseVertices[index + 1];
      const [dx, dy] = deformPoint(x, y, state);
      deformed[index] = dx * 2 - 1;
      deformed[index + 1] = 1 - dy * 2;
    }

    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);

    gl.bindBuffer(gl.ARRAY_BUFFER, positionBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, deformed, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(positionLocation);
    gl.vertexAttribPointer(positionLocation, 2, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, texcoordBuffer);
    gl.enableVertexAttribArray(texcoordLocation);
    gl.vertexAttribPointer(texcoordLocation, 2, gl.FLOAT, false, 0, 0);

    gl.drawArrays(gl.TRIANGLES, 0, deformed.length / 2);
  }

  Object.assign(window.ZoeMeshRig, {
    supported: true,
    mesh: { columns, rows },
    texture: '/assets/zoe_body.svg',
    regions: ['head', 'torso', 'left_arm', 'right_arm', 'left_leg', 'right_leg', 'hair'],
  });
  document.addEventListener?.('visibilitychange', syncLoop);
  if (reducedMotion.addEventListener) reducedMotion.addEventListener('change', syncLoop);
  else if (reducedMotion.addListener) reducedMotion.addListener(syncLoop);
  window.addEventListener?.('pagehide', onPageHide);
  window.addEventListener?.('pageshow', onPageShow);
  // Handlers and public status must be ready before a cached image can load.
  image.src = '/assets/zoe_body.svg';
  };
  window.ZoeStartLegacyRig();
})();
