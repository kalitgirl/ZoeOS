const {test, expect} = require('playwright/test');

const snapshot = page => page.evaluate(() => window.ZoeMotionRig.snapshot());
const position = page => page.evaluate(() => window.ZoeMotionRig.snapshot().motion.position);

async function expectNoManualPresenceControls(page) {
  await expect(page.locator('#pauseMotionBtn, #zoeCompactPauseBtn, #zoeSideBtn, #zoePresenceControls')).toHaveCount(0);
  await expect(page.getByRole('button', {name: /^(pause(?: motion)?|resume(?: motion)?|move aside|move Zoe to the other side)$/i})).toHaveCount(0);
}

async function expectPaintedPresence(page) {
  await expectNoManualPresenceControls(page);
  await expect(page.locator('#zoeAvatar')).toHaveAttribute('data-rig', 'painted-room-v0.4.2');
  await expect(page.locator('#zoePresence')).toBeVisible();
  await expect(page.locator('#zoePresence > #zoeWorldCanvas')).toHaveCount(1);
  await expect.poll(() => page.evaluate(() => {
    const canvas = document.getElementById('zoeWorldCanvas');
    const box = document.getElementById('zoeAvatar').getBoundingClientRect();
    const view = window.visualViewport;
    const left = view ? view.offsetLeft : 0, top = view ? view.offsetTop : 0;
    const right = left + (view ? view.width : innerWidth);
    const bottom = top + (view ? view.height : innerHeight);
    const withinViewport = box.width > 0 && box.height > 0 && box.left >= left - 1
      && box.top >= top - 1 && box.right <= right + 1 && box.bottom <= bottom + 1;
    // Inspect real canvas pixels, not just an empty DOM rectangle. Require
    // chromatic pixels so the floor shadow alone cannot pass this check.
    const rgba = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
    let colouredPixels = 0;
    for (let i = 0; i < rgba.length; i += 4) {
      if (rgba[i + 3] > 100 && Math.max(rgba[i], rgba[i + 1], rgba[i + 2]) > 60) colouredPixels++;
    }
    return withinViewport && colouredPixels > 100;
  })).toBe(true);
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
  await expectPaintedPresence(page);
});

test('full-body artwork stays visible through workspace changes', async ({page}, testInfo) => {
  const canvas = await page.locator('#zoeWorldCanvas').elementHandle();
  for (const view of ['projects', 'memory', 'tools', 'settings']) {
    await page.locator(`.nav-item[data-view="${view}"]`).click();
    await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
    await expectPaintedPresence(page);
    expect(await canvas.evaluate(node => node === document.getElementById('zoeWorldCanvas'))).toBe(true);
  }
  await capture(page, testInfo, 'workspace-presence');
  await page.locator('.nav-item[data-view="home"]').click();
  await enterRoom(page);
  await expectPaintedPresence(page);
  await canvas.dispose();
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
  await expectPaintedPresence(page);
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
  await expectPaintedPresence(page);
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
  await expectPaintedPresence(page);
  await capture(page, testInfo, 'typing-attention');
});

test('avatar keeps animating without manual pause or side-switch buttons', async ({page}, testInfo) => {
  await enterRoom(page);
  await page.getByRole('button', {name: 'Walk right', exact: true}).click();
  await expect.poll(async () => (await snapshot(page)).motion.speed).toBeGreaterThan(.01);
  const before = await snapshot(page);
  await expect.poll(async () => (await snapshot(page)).clock).toBeGreaterThan(before.clock);
  expect((await snapshot(page)).paused).toBe(false);
  await expectPaintedPresence(page);
  await capture(page, testInfo, 'no-manual-presence-controls');
});

test('scrolling docks Zoe above chat without a floating control bar', async ({page}, testInfo) => {
  test.skip(!testInfo.project.name.startsWith('phone-'), 'Phone scrolling and compact placement');
  await enterRoom(page);
  // The full-width room is now the first card. Scrolling back to the heading
  // can leave the entire character visible, so scroll genuinely past the room.
  await page.locator('.runtime-panels').scrollIntoViewIfNeeded();
  const room = await page.locator('#zoeStage').boundingBox();
  expect(room.y + room.height).toBeLessThan(0);
  await expect(page.locator('#zoePresence')).toHaveAttribute('data-mode', 'compact');
  await expectPaintedPresence(page);
  const avatar = await page.locator('#zoeAvatar').boundingBox();
  const chat = await page.locator('#chatForm').boundingBox();
  expect(avatar.y + avatar.height).toBeLessThan(chat.y);
  expect((await snapshot(page)).paused).toBe(false);
  await capture(page, testInfo, 'phone-compact');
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
  await expectPaintedPresence(page);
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
    await expectPaintedPresence(page);
    await capture(page, testInfo, `viewport-${viewport.width}x${viewport.height}`);
  }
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
    await expectPaintedPresence(page);
    await capture(page, testInfo, `gait-${gait}`);
    await expect.poll(async () => (await snapshot(page)).pendingDestination, {timeout: 20_000}).toBeNull();
    const arrived = await position(page);
    expect(arrived.x).toBeCloseTo(goal.x, 3);
    expect(arrived.depth).toBeCloseTo(goal.depth, 3);
  }
});
