const {test, expect} = require('playwright/test');

const missing = {
  ok: true, installed: false, running: false, phase: 'missing',
  message: 'The video backend is not installed.',
};
const offline = {
  ok: true, installed: true, running: false, phase: 'installed',
  message: 'The video backend is installed but stopped.',
};
const ready = {
  ok: true, installed: true, running: true, phase: 'running',
  message: 'ComfyUI is running.',
  health: {
    generation_ready: true, blockers: [],
    models: {
      high_model: 'wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors',
      low_model: 'wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors',
      text_encoder: 'umt5_xxl_fp8_e4m3fn_scaled.safetensors',
      vae: 'wan_2.1_vae.safetensors',
      high_lora: 'Wan2.2_I2V_HIGH_lightx2v_4step_lora.safetensors',
      low_lora: 'Wan2.2_I2V_LOW_lightx2v_4step_lora.safetensors',
    },
    devices: [{type: 'cuda', name: 'NVIDIA RTX 4090', vram_total: 24 * 1024 ** 3}],
  },
};

function activeJob(action, progress = 37) {
  return {
    ...(action === 'install' ? missing : offline),
    phase: action === 'install' ? 'installing' : 'starting',
    message: action === 'install' ? 'Installing ComfyUI dependencies.' : 'Starting ComfyUI.',
    task: {
      id: `${action}-fixture`, action,
      status: 'running', phase: action === 'install' ? 'dependencies' : 'starting',
      message: action === 'install' ? 'Installing ComfyUI dependencies.' : 'Starting ComfyUI.',
      progress,
    },
  };
}

async function setup(page, initial = missing) {
  const requests = {checks: 0, install: [], start: [], chat: []};
  const errors = [];
  const state = {
    status: initial,
    installResponse: {status: 202, body: activeJob('install')},
    startResponse: {status: 202, body: activeJob('start')},
  };
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== 'http://127.0.0.1:8876') return route.abort();
    if (url.pathname === '/api/animation/setup' && request.method() === 'GET') {
      requests.checks++;
      return route.fulfill({json: state.status});
    }
    for (const action of ['install', 'start']) {
      if (url.pathname === `/api/animation/setup/${action}` && request.method() === 'POST') {
        requests[action].push(request.postDataJSON());
        const response = state[`${action}Response`];
        if (response.status === 202 || response.status === 409) state.status = response.body;
        return route.fulfill({status: response.status, json: response.body});
      }
    }
    if (url.pathname === '/api/chat' && request.method() === 'POST') {
      requests.chat.push(request.postDataJSON());
      return route.fulfill({json: {ok: true, message: 'Your chat remains available during video setup.'}});
    }
    return route.continue();
  });
  await page.goto('/');
  await expect(page.locator('#animationSetupPanel')).toHaveCount(1);
  return {state, requests, errors};
}

async function showPanel(page, view = 'settings') {
  await page.locator(`button[data-view="${view}"]`).click();
  await expect(page.locator('body')).toHaveAttribute('data-zoe-view', view);
  await expect(page.locator('#animationSetupPanel')).toBeVisible();
  await expect(page.locator('#animationSetupStatus')).toHaveAttribute('role', 'status');
}

async function freezePolling(page) {
  await page.clock.install({time: new Date('2026-10-06T00:00:00Z')});
  await page.clock.pauseAt(new Date('2026-10-06T00:00:01Z'));
}

async function advancePolling(page) {
  await page.clock.runFor(2200);
  // Wait for a browser round trip so mocked fetch responses and mutation
  // observers settle before checking whether the next poll was scheduled.
  await page.evaluate(() => Promise.resolve());
}

test('video setup discloses downloads and separate model/GPU requirements before install', async ({page}, testInfo) => {
  const h = await setup(page);
  await expect(page.locator('#animationSetupPanel')).toBeHidden();
  await showPanel(page);
  const panel = page.locator('#animationSetupPanel');
  await expect(panel).toContainText(/ComfyUI/i);
  await expect(panel).toContainText(/dependencies/i);
  await expect(panel).toContainText(/LightX2V/i);
  await expect(panel).toContainText(/LoRA/i);
  await expect(panel).toContainText(/2\.5\s*GB/i);
  await expect(panel).toContainText(/Wan/i);
  await expect(panel).toContainText(/text encoder/i);
  await expect(panel).toContainText(/VAE/i);
  await expect(panel).toContainText(/GPU/i);
  await expect(page.locator('#animationSetupModels')).toContainText(/check after starting/i);
  await expect(page.locator('#animationSetupHardware')).toContainText(/not checked yet/i);
  await expect(page.locator('#animationSetupAction')).toHaveText('Install video backend');
  await expect(page.locator('#animationSetupAction')).toBeEnabled();
  await expect(page.locator('#animationSetupRepair')).toBeHidden();
  await expect(page.locator('#animationSetupRefresh')).toHaveText('Check again');
  await expect(page.locator('#animationSetupProgress')).toHaveJSProperty('tagName', 'PROGRESS');
  await expect(page.locator('#animationSetupProgress')).toBeHidden();
  const fits = await panel.evaluate(node => {
    const box = node.getBoundingClientRect();
    return box.width > 0 && box.left >= -1 && box.right <= innerWidth + 1;
  });
  expect(fits).toBe(true);
  await page.locator('#animationSetupAction').scrollIntoViewIfNeeded();
  const screenshot = testInfo.outputPath('video-setup-disclosure.png');
  await page.screenshot({path: screenshot});
  await testInfo.attach('video setup disclosure', {path: screenshot, contentType: 'image/png'});
  // The normal viewport screenshot above records the actual phone flow. A
  // taller viewport at the same width also makes the entire panel reviewable,
  // including content otherwise clipped by the workspace's overflow scroller.
  const viewport = page.viewportSize();
  const panelHeight = await panel.evaluate(node => node.getBoundingClientRect().height);
  const fullPanel = testInfo.outputPath('video-setup-full-panel.png');
  try {
    await page.setViewportSize({width: viewport.width, height: Math.max(viewport.height, Math.ceil(panelHeight) + 800)});
    await page.locator('#animationSetupHeading').scrollIntoViewIfNeeded();
    await panel.screenshot({path: fullPanel});
    await testInfo.attach('full video setup panel (expanded height, original width)', {path: fullPanel, contentType: 'image/png'});
  } finally {
    await page.setViewportSize(viewport);
  }
  await showPanel(page, 'creations');
  await expect(page.locator('#animationSetupAction')).toHaveText('Install video backend');
  expect(h.requests.install).toEqual([]);
  expect(h.requests.start).toEqual([]);
  expect(h.errors).toEqual([]);
});

test('an accepted install displays progress and keeps the ChatBox usable', async ({page}) => {
  const h = await setup(page);
  await showPanel(page);
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await expect(page.locator('#animationSetupStatus')).toContainText(/installing/i);
  await expect(page.locator('#animationSetupProgress')).toBeVisible();
  await expect(page.locator('#animationSetupProgress')).toHaveJSProperty('value', 37);
  expect(h.requests.install).toEqual([{}]);
  await page.locator('#chatInput').fill('Keep working while video setup runs.');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect.poll(() => h.requests.chat).toEqual([{message: 'Keep working while video setup runs.', attachment_ids: []}]);
  await expect(page.locator('#chatInput')).toBeEnabled();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  expect(h.requests.install).toHaveLength(1);
  expect(h.errors).toEqual([]);
});

test('an installed but stopped backend offers Start and does not reinstall', async ({page}) => {
  const h = await setup(page, offline);
  await showPanel(page);
  await expect(page.locator('#animationSetupAction')).toHaveText('Start video backend');
  await expect(page.locator('#animationSetupRepair')).toBeEnabled();
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await expect(page.locator('#animationSetupRepair')).toBeDisabled();
  await expect(page.locator('#animationSetupStatus')).toContainText(/starting/i);
  expect(h.requests.start).toEqual([{}]);
  expect(h.requests.install).toEqual([]);
  expect(h.errors).toEqual([]);
});

test('a running process reports hardware and only offers readiness confirmed by generation health', async ({page}) => {
  const notReady = {
    ...ready,
    health: {
      generation_ready: false,
      blockers: ['Wan high-noise checkpoint is missing.', 'A compatible GPU is required.'],
      models: {}, devices: [{type: 'cpu', name: 'CPU', vram_total: 0}],
    },
  };
  const h = await setup(page, notReady);
  await showPanel(page);
  await expect(page.locator('#animationSetupStatus')).not.toContainText(/ready to (?:generate|render)|video (?:generation )?ready/i);
  await expect(page.locator('#animationSetupPanel')).toContainText('Wan high-noise checkpoint is missing.');
  await expect(page.locator('#animationSetupModels')).toContainText(/missing/i);
  await expect(page.locator('#animationSetupHardware')).toContainText(/no compatible GPU/i);
  h.state.status = ready;
  await page.locator('#animationSetupRefresh').click();
  await expect(page.locator('#animationSetupStatus')).toContainText(/ready to submit|backend configured/i);
  await expect(page.locator('#animationSetupAction')).toBeHidden();
  await expect(page.locator('#animationSetupHardware')).toContainText('NVIDIA RTX 4090');
  await expect(page.locator('#animationSetupModels')).not.toContainText(/missing/i);
  expect(h.requests.install).toEqual([]);
  expect(h.requests.start).toEqual([]);
  expect(h.errors).toEqual([]);
});

test('an owner-session error gives a local authentication action and permits checking again', async ({page}) => {
  const h = await setup(page);
  h.state.installResponse = {
    status: 401,
    body: {ok: false, error: 'owner_session_required', message: 'Open ZoeOS locally in the owner session, then check again.'},
  };
  await showPanel(page);
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupStatus')).toContainText(/owner/i);
  await expect(page.locator('#animationSetupStatus')).toContainText(/local/i);
  await expect(page.locator('#animationSetupRefresh')).toBeEnabled();
  const before = h.requests.checks;
  await page.locator('#animationSetupRefresh').click();
  await expect.poll(() => h.requests.checks).toBeGreaterThan(before);
  await expect(page.locator('#animationSetupAction')).toBeEnabled();
  expect(h.requests.install).toHaveLength(1);
  expect(h.errors).toEqual([]);
});

test('a busy response follows the existing job without creating another install', async ({page}) => {
  const h = await setup(page);
  await freezePolling(page);
  h.state.installResponse = {status: 409, body: {...activeJob('install', 48), error: 'setup_busy'}};
  await showPanel(page);
  const before = h.requests.checks;
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await expect(page.locator('#animationSetupProgress')).toHaveJSProperty('value', 48);
  await advancePolling(page);
  await expect.poll(() => h.requests.checks).toBeGreaterThan(before);
  h.state.status = offline;
  await advancePolling(page);
  await expect(page.locator('#animationSetupAction')).toHaveText('Start video backend');
  await expect(page.locator('#animationSetupAction')).toBeEnabled();
  expect(h.requests.install).toEqual([{}]);
  expect(h.errors).toEqual([]);
});

test('polling pauses outside Settings/Creations but continues for an active setup job', async ({page}) => {
  const h = await setup(page);
  await freezePolling(page);
  await showPanel(page);
  const visibleChecks = h.requests.checks;
  await advancePolling(page);
  await expect.poll(() => h.requests.checks).toBeGreaterThan(visibleChecks);
  await page.locator('button[data-view="home"]').click();
  await expect(page.locator('#animationSetupPanel')).toBeHidden();
  const hiddenChecks = h.requests.checks;
  await advancePolling(page);
  await advancePolling(page);
  expect(h.requests.checks).toBe(hiddenChecks);
  await showPanel(page);
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await page.locator('button[data-view="home"]').click();
  const runningChecks = h.requests.checks;
  await advancePolling(page);
  await expect.poll(() => h.requests.checks).toBeGreaterThan(runningChecks);
  h.state.status = offline;
  await advancePolling(page);
  const completedChecks = h.requests.checks;
  await advancePolling(page);
  expect(h.requests.checks).toBe(completedChecks);
  expect(h.requests.install).toEqual([{}]);
  expect(h.errors).toEqual([]);
});

test('a failed install shows its error and offers a retry without losing chat text', async ({page}) => {
  const failed = {
    ...missing, phase: 'failed', message: 'Video setup failed: dependency download unavailable.',
    task: {
      id: 'failed-install', action: 'install', status: 'failed', phase: 'failed',
      message: 'Video setup failed: dependency download unavailable.',
    },
  };
  const h = await setup(page, failed);
  await showPanel(page);
  await page.locator('#chatInput').fill('My draft survives a setup retry.');
  await expect(page.locator('#animationSetupStatus')).toContainText('dependency download unavailable');
  await expect(page.locator('#animationSetupAction')).toHaveText('Retry installation');
  await expect(page.locator('#animationSetupAction')).toBeEnabled();
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await expect(page.locator('#chatInput')).toHaveValue('My draft survives a setup retry.');
  expect(h.requests.install).toEqual([{}]);
  expect(h.errors).toEqual([]);
});

test('an installed backend with a failed install retries installation rather than starting', async ({page}) => {
  const failed = {
    ...offline, phase: 'failed', message: 'ComfyUI dependencies could not be installed.',
    task: {
      id: 'incomplete-installed-backend', action: 'install', status: 'failed', phase: 'failed',
      message: 'ComfyUI dependencies could not be installed.',
    },
  };
  const h = await setup(page, failed);
  h.state.installResponse.body = {...activeJob('install'), installed: true};
  await showPanel(page);
  await expect(page.locator('#animationSetupStatus')).toContainText('dependencies could not be installed');
  await expect(page.locator('#animationSetupAction')).toHaveText('Retry installation');
  await expect(page.locator('#animationSetupAction')).toBeEnabled();
  await page.locator('#animationSetupAction').click();
  await expect(page.locator('#animationSetupAction')).toBeDisabled();
  await expect(page.locator('#animationSetupRepair')).toBeDisabled();
  expect(h.requests.install).toEqual([{}]);
  expect(h.requests.start).toEqual([]);
  expect(h.errors).toEqual([]);
});

test('a running backend can repair its installation without sending a start request', async ({page}) => {
  const h = await setup(page, ready);
  h.state.installResponse.body = {...activeJob('install'), installed: true, running: true, health: ready.health};
  await showPanel(page);
  await expect(page.locator('#animationSetupAction')).toBeHidden();
  await expect(page.locator('#animationSetupRepair')).toHaveText('Repair installation');
  await expect(page.locator('#animationSetupRepair')).toBeEnabled();
  await page.locator('#chatInput').fill('Keep this draft during video backend repair.');
  await page.locator('#animationSetupRepair').click();
  await expect(page.locator('#animationSetupRepair')).toBeDisabled();
  await expect(page.locator('#animationSetupStatus')).toContainText(/installing/i);
  await expect(page.locator('#animationSetupProgress')).toBeVisible();
  await expect(page.locator('#chatInput')).toHaveValue('Keep this draft during video backend repair.');
  expect(h.requests.install).toEqual([{}]);
  expect(h.requests.start).toEqual([]);
  expect(h.errors).toEqual([]);
});
