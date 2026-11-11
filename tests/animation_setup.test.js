const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/animation-setup.js'), 'utf8');
const flush = async () => { for (let n = 0; n < 16; n++) await Promise.resolve(); };
const missing = (extra = {}) => ({ok: true, installed: false, running: false, phase: 'not_installed', ...extra});
const runningTask = (action = 'install', extra = {}) => ({id: 'setup_1', action, phase: 'running', status: 'running', message: 'Downloading the LightX2V LoRAs.', progress: 25, ...extra});

class Hub {
  constructor() { this.listeners = new Map(); }
  addEventListener(type, callback) { const list = this.listeners.get(type) || []; list.push(callback); this.listeners.set(type, list); }
  emit(type) { for (const callback of this.listeners.get(type) || []) callback({type, preventDefault() {}}); }
}
class Element extends Hub {
  constructor(id = '') { super(); this.id = id; this.dataset = {}; this.hidden = false; this.disabled = false; this.children = []; this.attributes = new Map(); this._text = ''; }
  set innerHTML(_) { throw new Error('Setup details must be rendered as text.'); }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((node) => node.textContent).join(' '); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this._text = ''; this.children = [...nodes]; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  removeAttribute(name) { this.attributes.delete(name); if (name === 'value') this.value = undefined; }
  click() { if (!this.disabled) this.emit('click'); }
}

function harness(view = 'home') {
  const ids = ['animationSetupPanel', 'animationSetupStatus', 'animationSetupBadge', 'animationSetupAction', 'animationSetupRepair', 'animationSetupRefresh',
    'animationSetupProgress', 'animationSetupModels', 'animationSetupHardware', 'animationSetupBlockers'];
  const elements = Object.fromEntries(ids.map((id) => [id, new Element(id)]));
  const body = new Element('body'); body.dataset.zoeView = view;
  const window = new Hub();
  const requests = [], observers = [], timers = new Map(); let serial = 0;
  const document = {body, getElementById: (id) => elements[id], createElement: () => new Element()};
  Object.assign(window, {
    document,
    MutationObserver: class {constructor(callback) { this.callback = callback; } observe() { observers.push(this); }},
    setTimeout: (callback) => { const id = ++serial; timers.set(id, callback); return id; },
    clearTimeout: (id) => timers.delete(id),
    fetch: (url, options) => new Promise((resolve, reject) => requests.push({url, options, reject,
      resolve(data, status = 200) { resolve({ok: status >= 200 && status < 300, status, json: async () => data}); },
    })),
  });
  window.window = window;
  vm.runInNewContext(source, window);
  return {
    elements, window, requests, timers, api: window.ZoeAnimationSetup,
    show(next) { body.dataset.zoeView = next; observers.forEach((observer) => observer.callback()); },
    poll() { const callbacks = [...timers.values()]; timers.clear(); callbacks.forEach((callback) => callback()); },
  };
}

async function open(h, state = missing()) {
  h.show('settings');
  h.requests.at(-1).resolve(state);
  await flush();
}

test('setup is lazy, available in Settings and Creations, and stops idle polling on other views', async () => {
  const h = harness();
  assert.equal(h.elements.animationSetupPanel.hidden, true);
  assert.equal(h.requests.length, 0);
  await open(h);
  assert.equal(h.elements.animationSetupPanel.hidden, false);
  assert.equal(h.elements.animationSetupAction.textContent, 'Install video backend');
  assert.equal(h.timers.size, 1);
  h.show('home');
  assert.equal(h.timers.size, 0);
  h.show('creations');
  assert.equal(h.requests.length, 2);
  assert.equal(h.elements.animationSetupPanel.hidden, false);
});

test('install is one asynchronous owner-authenticated request and an active task keeps polling offscreen', async () => {
  const h = harness();
  await open(h);
  h.elements.animationSetupAction.click();
  h.elements.animationSetupAction.emit('click');
  assert.equal(h.requests.length, 2);
  assert.equal(h.requests[1].url, '/api/animation/setup/install');
  assert.equal(h.requests[1].options.method, 'POST');
  assert.equal(h.requests[1].options.credentials, 'same-origin');
  assert.equal(h.requests[1].options.body, '{}');
  assert.equal(h.elements.animationSetupAction.disabled, true);
  assert.equal(h.elements.animationSetupProgress.hidden, false);
  h.requests[1].resolve(missing({task: runningTask()}), 202);
  await flush();
  assert.equal(h.requests[2].url, '/api/animation/setup');
  h.requests[2].resolve(missing({task: runningTask()}));
  await flush();
  assert.equal(h.elements.animationSetupProgress.value, 25);
  h.show('home');
  assert.equal(h.timers.size, 1);
  h.poll();
  h.requests[3].resolve(missing({installed: true, task: runningTask('install', {status: 'completed', phase: 'completed', progress: 100})}));
  await flush();
  assert.equal(h.timers.size, 0);
  assert.equal(h.elements.animationSetupProgress.hidden, true);
});

test('an installed offline backend starts through the managed start endpoint', async () => {
  const h = harness();
  await open(h, missing({installed: true}));
  assert.equal(h.elements.animationSetupAction.textContent, 'Start video backend');
  assert.ok(h.elements.animationSetupModels.textContent.includes('Check after starting'));
  h.elements.animationSetupAction.click();
  assert.equal(h.requests[1].url, '/api/animation/setup/start');
  assert.equal(h.elements.animationSetupAction.textContent, 'Starting…');
});

test('installing only the LoRA pair does not grant video readiness or imply the base models exist', async () => {
  const h = harness();
  await open(h, missing({installed: true, running: true, health: {
    generation_ready: false, models: {high_lora: 'high.safetensors', low_lora: 'low.safetensors'}, devices: [{type: 'cpu', name: 'CPU'}],
  }}));
  assert.equal(h.elements.animationSetupBadge.textContent, 'Needs setup');
  const rows = h.elements.animationSetupModels.children;
  assert.equal(rows.filter((node) => node.dataset.ready === 'true').length, 2);
  assert.equal(rows.filter((node) => node.textContent.includes('Missing')).length, 4);
  assert.ok(h.elements.animationSetupHardware.textContent.includes('No compatible GPU reported'));
  assert.equal(h.elements.animationSetupAction.hidden, true);
});

test('configured readiness trusts the backend inventory flag while keeping CPU limits visible', async () => {
  const h = harness();
  await open(h, missing({installed: true, running: true, health: {
    generation_ready: true, models: Object.fromEntries(['high_model', 'low_model', 'text_encoder', 'vae', 'high_lora', 'low_lora'].map((key) => [key, `${key}.safetensors`])),
    devices: [{type: 'cpu', name: 'Local CPU'}],
  }}));
  assert.equal(h.elements.animationSetupBadge.textContent, 'Ready to submit');
  assert.ok(h.elements.animationSetupHardware.textContent.includes('CPU generation may be slow'));
  assert.equal(h.elements.animationSetupModels.children.filter((node) => node.dataset.ready === 'true').length, 6);
});

test('owner-session failures stop background requests and the recovery action checks again', async () => {
  const h = harness();
  h.show('settings');
  h.requests[0].resolve({ok: false, error: 'owner_session_required'}, 401);
  await flush();
  assert.ok(h.elements.animationSetupStatus.textContent.includes('ZoeOS owner'));
  assert.ok(h.elements.animationSetupStatus.textContent.includes('Open ZoeOS locally'));
  assert.equal(h.elements.animationSetupAction.disabled, true);
  assert.equal(h.timers.size, 0);
  assert.equal(h.elements.animationSetupRefresh.disabled, false);
  h.elements.animationSetupRefresh.click();
  h.requests[1].resolve(missing());
  await flush();
  assert.equal(h.elements.animationSetupAction.disabled, false);
});

test('a busy install response follows the existing job rather than submitting another install', async () => {
  const h = harness();
  await open(h);
  h.elements.animationSetupAction.click();
  h.requests[1].resolve({ok: false, error: 'setup_busy', task: runningTask()}, 409);
  await flush();
  assert.equal(h.requests[2].url, '/api/animation/setup');
  h.requests[2].resolve(missing({task: runningTask()}));
  await flush();
  h.elements.animationSetupAction.emit('click');
  assert.equal(h.requests.filter((request) => request.options.method === 'POST').length, 1);
  assert.equal(h.elements.animationSetupAction.disabled, true);
  assert.ok(h.elements.animationSetupStatus.textContent.includes('Downloading'));
});

test('failed setup exposes a retry and does not leak local paths in the user-facing status', async () => {
  const h = harness();
  await open(h, missing({phase: 'failed', task: runningTask('install', {status: 'failed', phase: 'failed', message: 'pip failed in /private/local/path'})}));
  assert.equal(h.elements.animationSetupAction.disabled, false);
  assert.equal(h.elements.animationSetupProgress.hidden, true);
  assert.ok(h.elements.animationSetupStatus.textContent.includes('Check network access and disk space'));
  assert.equal(h.elements.animationSetupStatus.textContent.includes('/private'), false);
});

test('a failed partial install retries the installer even when its checkout and environment already exist', async () => {
  const h = harness();
  await open(h, missing({installed: true, phase: 'failed', task: runningTask('install', {status: 'failed', phase: 'failed'})}));
  assert.equal(h.elements.animationSetupAction.textContent, 'Retry installation');
  assert.equal(h.elements.animationSetupRepair.hidden, true);
  h.elements.animationSetupAction.click();
  assert.equal(h.requests[1].url, '/api/animation/setup/install');
  assert.equal(h.elements.animationSetupAction.disabled, true);
});

test('an installed running backend can repair dependencies and LoRAs without duplicate repair requests', async () => {
  const h = harness();
  await open(h, missing({installed: true, running: true, health: {generation_ready: false, models: {}}}));
  assert.equal(h.elements.animationSetupAction.hidden, true);
  assert.equal(h.elements.animationSetupRepair.hidden, false);
  assert.equal(h.elements.animationSetupRepair.disabled, false);
  h.elements.animationSetupRepair.click();
  h.elements.animationSetupRepair.emit('click');
  assert.equal(h.requests[1].url, '/api/animation/setup/install');
  assert.equal(h.requests.length, 2);
  assert.equal(h.elements.animationSetupRepair.disabled, true);
  assert.equal(h.elements.animationSetupAction.disabled, true);
});

test('suspended pages cancel polling and restore it without duplicate requests', async () => {
  const h = harness();
  await open(h);
  assert.equal(h.timers.size, 1);
  h.window.emit('pagehide');
  assert.equal(h.timers.size, 0);
  h.window.emit('pageshow');
  h.api.refresh();
  assert.equal(h.requests.length, 2);
  h.requests[1].resolve(missing());
  await flush();
  assert.equal(h.timers.size, 1);
});

test('a backend exit reports its current failure instead of the last completed start message', async () => {
  const h = harness();
  await open(h, missing({installed: true, phase: 'failed', message: 'The video backend exited. Start it again to reconnect.',
    task: runningTask('start', {status: 'completed', phase: 'completed', message: 'The video backend is connected.'}),
  }));
  assert.equal(h.elements.animationSetupStatus.textContent, 'The video backend exited. Start it again to reconnect.');
  assert.equal(h.elements.animationSetupBadge.textContent, 'Needs attention');
  assert.equal(h.elements.animationSetupAction.textContent, 'Start video backend');
});
