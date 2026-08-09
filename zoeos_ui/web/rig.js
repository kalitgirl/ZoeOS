(() => {
  'use strict';

  const avatar = document.getElementById('zoeAvatar');
  const canvas = document.getElementById('zoeCanvas');
  if (!avatar || !canvas) return;

  const gl = canvas.getContext('webgl', {
    alpha: true,
    antialias: true,
    premultipliedAlpha: false,
    preserveDrawingBuffer: false,
  });

  if (!gl) {
    avatar.dataset.rig = 'static-fallback';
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
    avatar.dataset.rig = 'static-fallback';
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
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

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
      headAngle: 0,
      headY: 0,
      leftArm: 0,
      rightArm: 0,
      leftLeg: 0,
      rightLeg: 0,
      hair: Math.sin(time * 1.55) * 0.0025,
    };

    if (reducedMotion.matches) return state;

    state.bodyY -= Math.sin(time * 1.6) * 0.0018;

    if (classOn('walking')) {
      const phase = time * 8.2;
      const stride = Math.sin(phase);
      state.leftLeg = stride * 0.065;
      state.rightLeg = -stride * 0.065;
      state.leftArm = -stride * 0.035;
      state.rightArm = stride * 0.035;
      state.bodyY -= Math.abs(stride) * 0.0055;
      state.bodyX += stride * 0.0028;
      state.hair += -stride * 0.004;
    }

    if (classOn('speaking')) {
      state.bodyY -= Math.sin(time * 5.4) * 0.0014;
      state.headAngle += Math.sin(time * 3.1) * 0.006;
    }

    if (classOn('g-wave')) {
      state.rightArm += -0.22 + Math.sin(time * 10.5) * 0.13;
      state.headAngle -= 0.022;
      state.bodyX -= 0.003;
    }
    if (classOn('g-point')) {
      state.rightArm -= 0.17;
      state.bodyX -= 0.004;
    }
    if (classOn('g-nod')) {
      state.headY += Math.sin(time * 10.0) * 0.008;
    }
    if (classOn('g-thinking')) {
      state.headAngle += 0.045;
      state.rightArm -= 0.035;
    }
    if (classOn('g-celebrate')) {
      const bounce = Math.abs(Math.sin(time * 8.8));
      state.leftArm += 0.13;
      state.rightArm -= 0.13;
      state.bodyY -= bounce * 0.009;
      state.headAngle += Math.sin(time * 6.0) * 0.014;
    }
    if (classOn('g-flirty')) {
      state.headAngle -= 0.052;
      state.hair += Math.sin(time * 2.7) * 0.005;
    }
    if (classOn('g-laugh')) {
      state.headY -= Math.abs(Math.sin(time * 9.0)) * 0.007;
      state.bodyY -= Math.abs(Math.sin(time * 9.0)) * 0.003;
    }
    if (classOn('g-comfort')) {
      state.leftArm += 0.045;
      state.rightArm -= 0.045;
      state.headAngle += 0.018;
    }
    if (classOn('g-listen')) {
      state.headAngle -= 0.018;
      state.headY += 0.002;
    }
    if (classOn('g-shy')) {
      state.headAngle += 0.04;
      state.bodyX += 0.003;
    }
    if (classOn('g-typing')) {
      state.leftArm -= 0.028;
      state.rightArm += 0.028;
    }
    if (classOn('g-stretch')) {
      state.leftArm += 0.08;
      state.rightArm -= 0.08;
      state.bodyY -= 0.004;
    }
    if (classOn('g-look_around')) {
      state.headAngle += Math.sin(time * 2.8) * 0.055;
    }
    if (classOn('g-boot_tap')) {
      state.rightLeg += Math.sin(time * 12.0) * 0.035;
    }
    if (classOn('g-hair_play')) {
      state.rightArm -= 0.06;
      state.hair += Math.sin(time * 4.0) * 0.006;
    }

    return state;
  }

  function deformPoint(x, y, state) {
    let dx = x + state.bodyX;
    let dy = y + state.bodyY;

    const headWeight = interval(y, 0.03, 0.34, 0.055) * interval(x, 0.20, 0.82, 0.10);
    const leftArmWeight = interval(y, 0.29, 0.69, 0.07) * interval(x, 0.03, 0.46, 0.075);
    const rightArmWeight = interval(y, 0.29, 0.70, 0.07) * interval(x, 0.56, 0.98, 0.075);
    const leftLegWeight = interval(y, 0.57, 1.02, 0.06) * interval(x, 0.19, 0.55, 0.08);
    const rightLegWeight = interval(y, 0.57, 1.02, 0.06) * interval(x, 0.47, 0.83, 0.08);
    const hairWeight = interval(y, 0.05, 0.57, 0.08) * Math.max(
      interval(x, 0.04, 0.37, 0.08),
      interval(x, 0.62, 0.96, 0.08),
    );

    if (headWeight > 0) {
      const target = rotate(dx, dy, 0.52, 0.31, state.headAngle);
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

  const image = new Image();
  image.decoding = 'async';
  image.src = '/assets/zoe_body.svg';

  image.onload = () => {
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    avatar.classList.add('rig-ready');
    avatar.dataset.rig = 'mesh';
    requestAnimationFrame(render);
  };

  image.onerror = () => {
    avatar.dataset.rig = 'static-fallback';
  };

  function render(milliseconds) {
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
    requestAnimationFrame(render);
  }

  window.ZoeMeshRig = {
    supported: true,
    mesh: { columns, rows },
    texture: '/assets/zoe_body.svg',
  };
})();
