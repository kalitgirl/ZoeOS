const {test, expect} = require('playwright/test');

const snapshot = page => page.evaluate(() => window.ZoeMotionRig.snapshot());
const position = page => page.evaluate(() => window.ZoeMotionRig.snapshot().motion.position);

async function expectNoManualPresenceControls(page) {
  await expect(page.locator('#pauseMotionBtn, #zoeCompactPauseBtn, #zoeSideBtn, #zoePresenceControls')).toHaveCount(0);
  await expect(page.getByRole('button', {name: /^(pause(?: motion)?|resume(?: motion)?|move aside|move Zoe to the other side)$/i})).toHaveCount(0);
}

async function expectPrimaryPresence(page) {
  await expectNoManualPresenceControls(page);
  await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-rig', 'zoe-v510-primary');
  await expect(page.locator('#zoePresence')).toBeVisible();
  // The older painted canvas remains mounted for recovery but is not the
  // visual owner while the verified v5.10 frame is active.
  await expect(page.locator('#zoePresence > #zoeWorldCanvas')).toHaveCount(1);
  await expect(page.locator('.zoe-v510-primary-frame')).toBeVisible();
  await expect.poll(() => page.evaluate(() => {
    const avatar = document.getElementById('zoeAvatar');
    const frame = document.querySelector('.zoe-v510-primary-frame');
    const box = avatar.getBoundingClientRect();
    const rect = frame?.getBoundingClientRect();
    const view = window.visualViewport;
    const left = view ? view.offsetLeft : 0, top = view ? view.offsetTop : 0;
    const right = left + (view ? view.width : innerWidth);
    const bottom = top + (view ? view.height : innerHeight);
    return window.ZoeV510PrimaryStatus?.ready === true &&
      box.width > 0 && box.height > 0 &&
      box.left >= left - 1 && box.top >= top - 1 &&
      box.right <= right + 1 && box.bottom <= bottom + 1 &&
      rect?.width > 20 && rect?.height > 30 &&
      Math.abs(rect.width/rect.height - .7) < .025 &&
      getComputedStyle(document.getElementById('zoeWorldCanvas')).visibility === 'hidden';
  })).toBe(true);
  // Read REAL coloured pixels from the v5.10 iframe, not a retired canvas.
  // Playwright's frame locator does not weaken the opaque-origin sandbox.
  await expect.poll(() => page.frameLocator('.zoe-v510-primary-frame').locator('#c')
    .evaluate(canvas => {
      const ctx=canvas.getContext('2d'),pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
      let coloured=0;
      for(let i=0;i<pixels.length;i+=4){
        if(pixels[i+3]>100 && Math.max(pixels[i],pixels[i+1],pixels[i+2])>60) coloured++;
      }
      return coloured;
    }),{timeout:20000}).toBeGreaterThan(100);
}

async function expectRecoveryPaintedPresence(page) {
  await expectNoManualPresenceControls(page);
  await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-rig', /painted-room-v0\.4\.2/);
  await expect.poll(() => page.evaluate(() => {
    const c=document.getElementById('zoeWorldCanvas');
    const pixels=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
    let coloured=0;
    for(let i=0;i<pixels.length;i+=4)
      if(pixels[i+3]>100 && Math.max(pixels[i],pixels[i+1],pixels[i+2])>60) coloured++;
    return coloured;
  })).toBeGreaterThan(100);
}

async function useStaticLegacyFallback(page) {
  // Keep the shipped legacy fallback path, but make WebGL unavailable so these
  // regressions can inspect the actual decoded image rather than a GPU surface.
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function(type, ...args) {
      if (this.id === 'zoeCanvas' && /^(webgl|experimental-webgl|webgl2)$/.test(type)) return null;
      return getContext.call(this, type, ...args);
    };
  });
}

async function expectFallbackPresence(page) {
  await expect.poll(async () => (await snapshot(page)).phase).toBe('failed');
  await expect(page.locator('#zoePresence')).toBeVisible();
  await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
  await expect(page.locator('#zoePresence > #zoeAvatar')).toHaveClass(/fallback-presence/);
  await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-rig', 'static-fallback');
  await expect(page.locator('#zoePresence > #zoeWorldCanvas')).toHaveCount(0);
  await expect(page.locator('#zoeWorldCanvas')).toBeHidden();
  await expect.poll(() => page.evaluate(async () => {
    const host = document.getElementById('zoePresence');
    const avatar = document.getElementById('zoeAvatar');
    const image = avatar.querySelector('.zoe-body');
    try { await image.decode(); } catch (_) { return false; }
    const imageStyle = getComputedStyle(image), hostStyle = getComputedStyle(host);
    const box = image.getBoundingClientRect(), avatarBox = avatar.getBoundingClientRect();
    const chat = document.getElementById('chatForm').getBoundingClientRect();
    const view = window.visualViewport;
    const left = view ? view.offsetLeft : 0, top = view ? view.offsetTop : 0;
    const right = left + (view ? view.width : innerWidth);
    const bottom = top + (view ? view.height : innerHeight);
    const inside = rect => rect.width > 0 && rect.height > 0 && rect.left >= left - 1
      && rect.top >= top - 1 && rect.right <= right + 1 && rect.bottom <= bottom + 1;
    return hostStyle.position === 'fixed' && image.complete && image.naturalWidth > 0
      && image.naturalHeight > 0 && imageStyle.display !== 'none'
      && imageStyle.visibility === 'visible' && Number(imageStyle.opacity) > .99
      && inside(box) && inside(avatarBox) && box.bottom < chat.top && avatarBox.bottom < chat.top;
  })).toBe(true);
  await expectNoManualPresenceControls(page);
}

async function enterRoom(page) {
  await page.locator('#zoeStage').scrollIntoViewIfNeeded();
  await expect.poll(async () => (await snapshot(page)).presence.mode).toBe('room');
}

async function capture(page, testInfo, name) {
  const file = testInfo.outputPath(`${name}.png`);
  await page.screenshot({path: file});
  await testInfo.attach(name, {path: file, contentType: 'image/png'});
}

test.beforeEach(async ({page}) => {
  // Exercise real same-origin routes. No browser requests go to an external
  // model, asset host, or production site during these checks.
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    return url.origin === 'http://127.0.0.1:8876' ? route.continue() : route.abort();
  });
  await page.goto('/');
  await expect.poll(() => page.evaluate(() => window.ZoeMotionRig?.snapshot().phase)).toBe('ready');
  await expectPrimaryPresence(page);
});

test('full-body artwork stays visible through workspace changes', async ({page}, testInfo) => {
  const canvas = await page.locator('#zoeWorldCanvas').elementHandle();
  for (const view of ['projects', 'memory', 'tools', 'settings']) {
    await page.locator(`.nav-item[data-view="${view}"]`).click();
    await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
    await expectPrimaryPresence(page);
    expect(await canvas.evaluate(node => node === document.getElementById('zoeWorldCanvas'))).toBe(true);
  }
  await capture(page, testInfo, 'workspace-presence');
  await page.locator('.nav-item[data-view="home"]').click();
  await enterRoom(page);
  await expectPrimaryPresence(page);
  await canvas.dispose();
});

test('missing local Cubism Core leaves draft playback unavailable and Zoe present', async ({page}) => {
  const runtimeRequests = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/runtime/live2d/')) runtimeRequests.push(request.url());
  });
  await page.route('**/api/live2d/core/status', route => route.fulfill({
    contentType: 'application/json', body: JSON.stringify({
      available: false, core_version: '6.0.1',
      url: '/runtime/live2d/live2dcubismcore.min.js',
      sha256: '8741f739779b5d5210872bd3d7d99f0f1e56e6c87409e7d26d6bb4b80aa1ef47',
      error: 'cubism_core_not_installed', bundled: false,
    }),
  }));
  const worldCanvas = await page.locator('#zoeWorldCanvas').elementHandle();
  await page.locator('.nav-item[data-view="settings"]').click();
  await expect(page.locator('#live2DAuthoringPanel')).toBeVisible();
  await expect(page.locator('#live2DPlaybackTitle')).toHaveText('Earlier Cubism draft playback');
  await expect(page.locator('#live2DPlaybackPlay')).toBeDisabled();
  expect(runtimeRequests).toEqual([]);
  await page.locator('#live2DPlaybackStart').click();
  await expect(page.locator('#live2DPlaybackStatus')).toContainText(/Core.*(install|unavailable)|install.*Core/i);
  await expect(page.locator('#live2DPlaybackPlay')).toBeDisabled();
  expect(runtimeRequests).toEqual([]);
  expect(await worldCanvas.evaluate(node => node === document.getElementById('zoeWorldCanvas'))).toBe(true);
  await expectPrimaryPresence(page);
  await worldCanvas.dispose();
});

test('agent task entry focuses the shared input without executing a request', async ({page}) => {
  const submitted = [];
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/chat') submitted.push(request.url());
  });
  await expect(page.getByRole('button', {name: '◌ Work with Zoe', exact: true})).toBeVisible();
  await expect(page.getByRole('article', {name: 'Work with Zoe', exact: true})).toBeVisible();
  await page.getByRole('button', {name: 'Describe a task', exact: true}).click();
  const input = page.getByRole('textbox', {name: 'Give Zoe a task or ask a question', exact: true});
  await expect(input).toHaveValue('Help me plan a task and identify which connected tools can carry it out.');
  await expect(input).toBeFocused();
  expect(submitted).toEqual([]);
  await expectPrimaryPresence(page);
});

test('movement controls fit the stage and pointer clicks start travel', async ({page}, testInfo) => {
  await enterRoom(page);
  const bounds = await page.locator('#zoeStage').boundingBox();
  for (const button of await page.locator('.gesture-dock button').all()) {
    const box = await button.boundingBox();
    expect(box).not.toBeNull();
    expect(box.x).toBeGreaterThanOrEqual(bounds.x);
    expect(box.x + box.width).toBeLessThanOrEqual(bounds.x + bounds.width);
    expect(box.y + box.height).toBeLessThanOrEqual(bounds.y + bounds.height);
  }
  const before = await position(page);
  await page.getByRole('button', {name: 'Walk right', exact: true}).click();
  await expect.poll(async () => Math.abs((await position(page)).x - before.x)).toBeGreaterThan(.01);
  await expectPrimaryPresence(page);
  await capture(page, testInfo, 'walking-with-controls');
});

test('typing interrupts travel and turns attention towards the user', async ({page}, testInfo) => {
  await enterRoom(page);
  await page.getByRole('button', {name: 'Walk right', exact: true}).click();
  await expect.poll(async () => (await snapshot(page)).motion.speed).toBeGreaterThan(.01);
  await page.getByRole('textbox', {name: 'Give Zoe a task or ask a question', exact: true}).fill('Movement check — do not send');
  await expect.poll(async () => (await snapshot(page)).faceViewer).toBe(true);
  await expect.poll(async () => (await snapshot(page)).motion.speed).toBe(0);
  // Room heading is the actual direction; compact framing independently faces
  // the viewer and is covered by the mobile presence checks.
  if ((await snapshot(page)).presence.mode === 'room') {
    await expect.poll(async () => Math.abs((await snapshot(page)).motion.yaw)).toBeLessThan(.06);
  }
  expect((await snapshot(page)).pendingDestination).toBeNull();
  await expectPrimaryPresence(page);
  await capture(page, testInfo, 'typing-attention');
});

test('avatar keeps animating without manual pause or side-switch buttons', async ({page}, testInfo) => {
  await enterRoom(page);
  await page.getByRole('button', {name: 'Walk right', exact: true}).click();
  await expect.poll(async () => (await snapshot(page)).motion.speed).toBeGreaterThan(.01);
  const before = await snapshot(page);
  await expect.poll(async () => (await snapshot(page)).clock).toBeGreaterThan(before.clock);
  expect((await snapshot(page)).paused).toBe(false);
  await expectPrimaryPresence(page);
  await capture(page, testInfo, 'no-manual-presence-controls');
});

test('scrolling and tab changes keep the same Zoe above chat', async ({page}, testInfo) => {
  await enterRoom(page);
  const canvas = await page.locator('#zoeWorldCanvas').elementHandle();
  // Scroll the actual dashboard container until the room is off screen.
  await page.locator('.runtime-panels').scrollIntoViewIfNeeded();
  const room = await page.locator('#zoeStage').boundingBox();
  expect(room.y + room.height).toBeLessThan(0);
  await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
  await expectPrimaryPresence(page);
  const avatar = await page.locator('#zoeAvatar').boundingBox();
  const chat = await page.locator('#chatForm').boundingBox();
  expect(avatar.y + avatar.height).toBeLessThan(chat.y);
  expect((await snapshot(page)).paused).toBe(false);
  await capture(page, testInfo, 'scrolled-compact');
  for (const view of ['projects', 'settings', 'home']) {
    await page.locator(`.nav-item[data-view="${view}"]`).click();
    await expectPrimaryPresence(page);
    expect(await canvas.evaluate(node => node === document.getElementById('zoeWorldCanvas'))).toBe(true);
    await expect(page.locator('#zoeAvatar')).toHaveCount(1);
  }
  await page.locator('#zoeStage').scrollIntoViewIfNeeded();
  await expect.poll(async () => (await snapshot(page)).presence.mode).toBe('room');
  await expectPrimaryPresence(page);
  await canvas.dispose();
});

test('reduced motion cancels a journey without replaying it', async ({page}, testInfo) => {
  await enterRoom(page);
  await page.getByRole('button', {name: 'Walk right', exact: true}).click();
  await expect.poll(async () => (await snapshot(page)).motion.speed).toBeGreaterThan(.01);
  await page.emulateMedia({reducedMotion: 'reduce'});
  await expect.poll(async () => (await snapshot(page)).pendingDestination).toBeNull();
  const held = await position(page);
  await page.waitForTimeout(300);
  expect(await position(page)).toEqual(held);
  await expectPrimaryPresence(page);
  await capture(page, testInfo, 'reduced-motion');
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await page.waitForTimeout(300);
  expect(await position(page)).toEqual(held);
});

test('portrait and landscape keep Zoe in the viewport without compact controls', async ({page}, testInfo) => {
  test.skip(!testInfo.project.name.startsWith('phone-'), 'Phone viewport layout check');
  await page.locator('.nav-item[data-view="projects"]').click();
  for (const viewport of [{width: 844, height: 390}, {width: 390, height: 844}, {width: 320, height: 568}]) {
    await page.setViewportSize(viewport);
    await expectPrimaryPresence(page);
    await capture(page, testInfo, `viewport-${viewport.width}x${viewport.height}`);
  }
});

test('missing turnaround atlas retains decoded fallback through workspace changes', async ({page}, testInfo) => {
  await useStaticLegacyFallback(page);
  let failedAtlasRequests = 0;
  await page.route('**/assets/zoe-turnaround.png', route => {
    failedAtlasRequests++;
    return route.abort('failed');
  });
  await page.reload();
  await expectFallbackPresence(page);
  expect(failedAtlasRequests).toBeGreaterThan(0);
  for (const view of ['projects', 'settings', 'home']) {
    await page.locator(`.nav-item[data-view="${view}"]`).click();
    await expectFallbackPresence(page);
  }
  const fallback = page.locator('#zoeAvatar');
  await page.getByRole('button', {name: 'Wave', exact: true}).click();
  await expect(fallback).toHaveCSS('animation-name', 'waveBody');
  const firstTransform = await fallback.evaluate(node => getComputedStyle(node).transform);
  await expect.poll(() => fallback.evaluate(node => getComputedStyle(node).transform)).not.toBe(firstTransform);
  await expectFallbackPresence(page);
  // Exercise the speech class cue without requesting native audio, and the
  // shipped gesture entry point for a fidget without a dedicated UI button.
  await page.evaluate(() => {
    window.gesture('idle', 0, false);
    document.getElementById('zoeAvatar').classList.add('speaking');
  });
  await expect(fallback).toHaveCSS('animation-name', 'talkBob');
  await page.evaluate(() => {
    document.getElementById('zoeAvatar').classList.remove('speaking');
    window.gesture('hair_play', 1800, false);
  });
  await expect(fallback).toHaveCSS('animation-name', 'fallbackTilt');
  await page.emulateMedia({reducedMotion: 'reduce'});
  await expect(fallback).toHaveCSS('animation-name', 'none');
  await expectFallbackPresence(page);
  await page.evaluate(() => window.ZoeMotionRig.setPaused(true));
  await expect.poll(async () => (await snapshot(page)).paused).toBe(true);
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await page.evaluate(() => {
    window.gesture('idle', 0, false);
    document.getElementById('zoeAvatar').classList.add('speaking');
  });
  // Pausing through the public API must also hold the CSS-only fallback,
  // including when reduced motion is subsequently turned off.
  const heldTransform = await fallback.evaluate(node => getComputedStyle(node).transform);
  await page.waitForTimeout(250);
  expect(await fallback.evaluate(node => getComputedStyle(node).transform)).toBe(heldTransform);
  await expectFallbackPresence(page);
  await page.evaluate(() => window.ZoeMotionRig.setPaused(false));
  await expect.poll(async () => (await snapshot(page)).paused).toBe(false);
  await expect(fallback).toHaveCSS('animation-name', 'talkBob');
  await expect.poll(() => fallback.evaluate(node => getComputedStyle(node).transform)).not.toBe(heldTransform);
  await capture(page, testInfo, 'atlas-failure-visible-fallback');
});

test('WebGL fallback holds visible artwork for reduced motion and explicit pause', async ({page}, testInfo) => {
  const webglAvailable = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    try {
      const gl = canvas.getContext('webgl');
      if (!gl) return false;
      gl.getExtension('WEBGL_lose_context')?.loseContext();
      return true;
    } catch (_) { return false; }
  });
  test.skip(!webglAvailable, 'This browser has no WebGL context; the separate static fallback test remains active.');
  await page.addInitScript(() => {
    window.__zoeMeshProbe = {draws: 0, colouredPixels: 0, fingerprint: null, sampleNext: true};
    const drawArrays = WebGLRenderingContext.prototype.drawArrays;
    WebGLRenderingContext.prototype.drawArrays = function(...args) {
      const result = drawArrays.apply(this, args);
      if (this.canvas.id !== 'zoeCanvas') return result;
      const probe = window.__zoeMeshProbe;
      probe.draws++;
      if (!probe.sampleNext) return result;
      probe.sampleNext = false;
      // Read the actual framebuffer immediately after the native draw. Reading
      // in a later task can see a cleared buffer with preserveDrawingBuffer=false.
      const rgba = new Uint8Array(this.drawingBufferWidth * this.drawingBufferHeight * 4);
      this.readPixels(0, 0, this.drawingBufferWidth, this.drawingBufferHeight,
        this.RGBA, this.UNSIGNED_BYTE, rgba);
      let colouredPixels = 0, fingerprint = 2166136261;
      for (let i = 0; i < rgba.length; i += 4) {
        if (rgba[i + 3] > 100 && Math.max(rgba[i], rgba[i + 1], rgba[i + 2]) > 60) colouredPixels++;
        fingerprint = Math.imul(fingerprint ^ (rgba[i] | rgba[i + 1] << 8 | rgba[i + 2] << 16 | rgba[i + 3] << 24), 16777619);
      }
      probe.colouredPixels = colouredPixels;
      probe.fingerprint = fingerprint >>> 0;
      return result;
    };
  });
  await page.route('**/assets/zoe-turnaround.png', route => route.abort('failed'));
  await page.emulateMedia({reducedMotion: 'reduce'});
  await page.reload();
  await expect.poll(async () => (await snapshot(page)).phase).toBe('failed');
  await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-rig', 'mesh');
  const canvas = page.locator('#zoeCanvas');
  await expect(canvas).toBeVisible();
  await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
  await expect.poll(() => page.evaluate(() => window.__zoeMeshProbe.colouredPixels)).toBeGreaterThan(100);
  const draws = () => page.evaluate(() => window.__zoeMeshProbe.draws);
  async function expectHeldFrame() {
    // Let one final preference/resize repaint finish, then require both an idle
    // render loop and unchanged browser-composited pixels over real time.
    await page.waitForTimeout(150);
    const count = await draws();
    const image = await canvas.screenshot();
    await page.waitForTimeout(300);
    expect(await draws()).toBe(count);
    expect((await canvas.screenshot()).equals(image)).toBe(true);
    await expect(canvas).toBeVisible();
  }
  await expectHeldFrame();
  const reducedDraws = await draws();
  const reducedFingerprint = await page.evaluate(() => window.__zoeMeshProbe.fingerprint);
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await expect.poll(draws).toBeGreaterThan(reducedDraws + 1);
  // The first resumed frame deliberately resets its timing baseline and can
  // still be neutral. Sample only after subsequent frames advance the pose.
  await page.evaluate(() => { window.__zoeMeshProbe.sampleNext = true; });
  await expect.poll(() => page.evaluate(() => window.__zoeMeshProbe.fingerprint)).not.toBe(reducedFingerprint);
  await page.evaluate(() => window.ZoeMotionRig.setPaused(true));
  await expect.poll(async () => (await snapshot(page)).paused).toBe(true);
  await expectHeldFrame();
  // Neither preference transition should accidentally release the explicit pause.
  await page.emulateMedia({reducedMotion: 'reduce'});
  await page.emulateMedia({reducedMotion: 'no-preference'});
  await expectHeldFrame();
  const pausedDraws = await draws();
  await page.evaluate(() => window.ZoeMotionRig.setPaused(false));
  await expect.poll(async () => (await snapshot(page)).paused).toBe(false);
  await expect.poll(draws).toBeGreaterThan(pausedDraws + 1);
  await expect(canvas).toBeVisible();
  await capture(page, testInfo, 'mesh-fallback-resumed');
});

test('a draw failure after scrolling retains fallback through viewport changes', async ({page}, testInfo) => {
  await useStaticLegacyFallback(page);
  // This test intentionally exercises the *retired recovery renderer* by
  // making the v5.10 main asset unavailable before injecting a draw fault.
  await page.route('**/assets/zoe-v510-primary.html',r=>r.abort('failed'));
  await page.reload();
  await expect.poll(() => page.evaluate(() => window.ZoeV510PrimaryStatus?.recovery)).toBe(true);
  await expect.poll(async () => (await snapshot(page)).phase).toBe('ready');
  // The desktop shell intentionally locks body scrolling. Exercise the
  // scrollable narrow layout in every engine before triggering the draw error.
  await page.setViewportSize({width: 390, height: 844});
  await page.locator('.runtime-panels').scrollIntoViewIfNeeded();
  const room = await page.locator('#zoeStage').boundingBox();
  expect(room.y + room.height).toBeLessThan(0);
  await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
  await expectRecoveryPaintedPresence(page);
  await page.evaluate(() => {
    const clearRect = CanvasRenderingContext2D.prototype.clearRect;
    // Throw once from the actual renderer draw path. Restore the native method
    // before throwing so cleanup and the fallback are not themselves sabotaged.
    CanvasRenderingContext2D.prototype.clearRect = function(...args) {
      if (this.canvas.id === 'zoeWorldCanvas') {
        CanvasRenderingContext2D.prototype.clearRect = clearRect;
        window.__zoeInjectedDrawFailure = true;
        throw new Error('Browser regression: painted draw failure');
      }
      return clearRect.apply(this, args);
    };
  });
  await expectFallbackPresence(page);
  expect(await page.evaluate(() => window.__zoeInjectedDrawFailure)).toBe(true);
  // Real viewport changes also dispatch visualViewport resize notifications.
  // This verifies browser layout, but does not claim a physical iOS keyboard run.
  for (const viewport of [{width: 844, height: 390}, {width: 390, height: 844}, {width: 320, height: 568}]) {
    await page.setViewportSize(viewport);
    await expectFallbackPresence(page);
  }
  await page.locator('.nav-item[data-view="memory"]').click();
  await expectFallbackPresence(page);
  await capture(page, testInfo, 'draw-failure-resized-fallback');
});

test('six gait modes draw during real movement and settle at their destinations', async ({page}, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop-chromium', 'Record the full gait sequence once');
  test.setTimeout(120_000);
  await enterRoom(page);
  for (const [index, gait] of ['stroll', 'walk', 'brisk', 'tiptoe', 'run', 'skip'].entries()) {
    const goal = {x: index % 2 ? .45 : .55, depth: .18};
    // Gait is a shipped controller option; this does not substitute a renderer
    // or drive frames manually. CSS, canvas, and requestAnimationFrame are real.
    await page.evaluate(({goal, gait}) => {
      void window.ZoeMotionRig.moveToPoint(goal, {gait, pace: 1});
    }, {goal, gait});
    await expect.poll(async () => (await snapshot(page)).motion.speed).toBeGreaterThan(.01);
    await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-gait', gait);
    await expectPrimaryPresence(page);
    await capture(page, testInfo, `gait-${gait}`);
    await expect.poll(async () => (await snapshot(page)).pendingDestination, {timeout: 20_000}).toBeNull();
    const arrived = await position(page);
    expect(arrived.x).toBeCloseTo(goal.x, 3);
    expect(arrived.depth).toBeCloseTo(goal.depth, 3);
  }
});


/* RC114: actual browser media clock and registered sprite draw path, with
 * synthetic local WAV. Not a ZoeVoiceGen inference or hair-physics test. */
function rc114Wav(seconds=8){
  const rate=16000,n=seconds*rate,b=Buffer.alloc(44+n*2);
  b.write('RIFF',0);b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);
  b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);
  b.writeUInt32LE(rate,24);b.writeUInt32LE(rate*2,28);b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);
  b.write('data',36);b.writeUInt32LE(n*2,40);
  for(let i=0;i<n;i++)b.writeInt16LE(Math.round(900*Math.sin(2*Math.PI*220*i/rate)),44+2*i);
  return b;
}
test('registered face uses a real local media clock while the primary rig walks',async({page},testInfo)=>{
  const wav=rc114Wav(),requests=[];
  await page.route('**/api/voice/health',route=>route.fulfill({json:{ok:true,backend:'synthetic_acceptance'}}));
  await page.route('**/api/voice/tts',route=>{
    requests.push(route.request().postDataJSON());
    return route.fulfill({json:{ok:true,artifact_id:'rc114_local',audio_url:'/api/voice/audio?artifact_id=rc114_local',
      backend:'synthetic_acceptance',engine:'pcm_fixture',model:'none',
      mouth_envelope:{version:1,kind:'rms_mouth_open',frame_ms:40,duration_ms:8000,levels:Array(200).fill(.9)}}});
  });
  await page.route('**/api/voice/audio?artifact_id=rc114_local',route=>route.fulfill({status:200,contentType:'audio/wav',body:wav}));
  const toggle=page.locator('#registeredFaceToggle');
  await expect(toggle).toBeEnabled();
  await expect(toggle).not.toBeChecked();
  await page.evaluate(async()=>{await window.ZoeVoiceOutput.refreshHealth(true);});
  const canvas=page.frameLocator('.zoe-v510-primary-frame').locator('#c');
  // Instrument the actual drawImage call, not a separate diagnostic renderer.
  // Keep only small hashes and joint parameters, never raw pixels or audio.
  await canvas.evaluate(c=>{
    const ctx=c.getContext('2d'),draw=ctx.drawImage.bind(ctx),samples=[];
    window.__rc114Samples=samples;
    ctx.drawImage=function(image,...args){
      const result=draw(image,...args);
      if(image instanceof HTMLCanvasElement&&image.width===136&&image.height===147
          &&args[0]===282&&args[1]===72&&Array.isArray(registeredFaceState)&&samples.length<500){
        const rgba=image.getContext('2d').getImageData(45,113,47,27).data;
        let hash=2166136261;for(const x of rgba)hash=Math.imul(hash^x,16777619)>>>0;
        samples.push({face:registeredFaceState.slice(),mouthHash:hash,
          pose:['sl','el','sr','er','hl','kl','hr','kr'].map(k=>vals[k])});
      }
      return result;
    };
  });
  await toggle.check();
  // A user gesture initiates ordinary speechSynthesis playback through the
  // actual voice-output.js wrapper; no simulated playing event.
  await page.evaluate(()=>{
    const b=document.createElement('button');b.id='rc114Play';b.textContent='Play local fixture';
    b.onclick=()=>{window.ZoeVoiceOutput.primeAudio();speechSynthesis.speak(new SpeechSynthesisUtterance('Local test fixture'));};
    document.getElementById('registeredFaceToggle').parentElement.after(b);
  });
  await page.locator('#rc114Play').click();
  const frames=()=>canvas.evaluate(()=>window.__rc114Samples.slice());
  await expect.poll(async()=> (await frames()).some(s=>s.face[4]>.75),{timeout:15000}).toBe(true);
  expect(requests).toHaveLength(1);expect(requests[0].mouth_envelope).toBe(true);
  await enterRoom(page);
  // Observe actual pose changes while an audio-driven registered mouth
  // is drawn. This explicitly exercises motion ownership, not chat auto-pause.
  await page.evaluate(()=>{
    const s=window.ZoeMotionRig.snapshot();
    const x=s.motion.position.x<.5?.76:.24;
    void window.ZoeMotionRig.moveToPoint({x,depth:.23},{gait:'walk',pace:1});
    window.ZoeV510RegisteredFace.reportAttention('owner_focus',[innerWidth*.9,innerHeight*.1],6000);
  });
  await expect.poll(async()=>{
    const moving=(await frames()).filter(s=>s.face[4]>.75);
    return new Set(moving.map(s=>s.pose.join(','))).size;
  },{timeout:6000}).toBeGreaterThan(2);
  await expect.poll(async()=> (await frames()).some(s=>s.face[4]>.75&&s.face[2]>.5&&s.face[3]>.5),{timeout:6500}).toBe(true);
  await page.evaluate(()=>speechSynthesis.cancel());
  await expect.poll(async()=> (await frames()).at(-1)?.face[4]).toBe(0);
  const samples=await frames(),open=samples.find(s=>s.face[4]>.75),closed=samples.at(-1);
  expect(open.mouthHash).not.toBe(closed.mouthHash);
  await capture(page,testInfo,'rc114-registered-conversation');
  await testInfo.attach('rc114-sample-evidence',{body:JSON.stringify({fixture:'synthetic PCM',samples},null,2),contentType:'application/json'});
  await toggle.uncheck();
  await expect.poll(()=>canvas.evaluate(()=>registeredFaceState===null)).toBe(true);
});
