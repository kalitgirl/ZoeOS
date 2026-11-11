/* Managed video-backend setup; model and hardware checks remain independent. */
(() => {
  'use strict';
  const find = (id) => document.getElementById(id);
  const panel = find('animationSetupPanel');
  if (!panel) return;
  const status = find('animationSetupStatus');
  const badge = find('animationSetupBadge');
  const actionButton = find('animationSetupAction');
  const repairButton = find('animationSetupRepair');
  const refreshButton = find('animationSetupRefresh');
  const progress = find('animationSetupProgress');
  const models = find('animationSetupModels');
  const hardware = find('animationSetupHardware');
  const blockers = find('animationSetupBlockers');
  const modelRoles = [
    ['high_model', 'Wan2.2 high-noise checkpoint'], ['low_model', 'Wan2.2 low-noise checkpoint'],
    ['text_encoder', 'UMT5 text encoder'], ['vae', 'Wan VAE'],
    ['high_lora', 'LightX2V high-noise LoRA'], ['low_lora', 'LightX2V low-noise LoRA'],
  ];
  const POLL_MS = 2000;
  let state = null, request = null, actionPending = '', timer = null;
  let errorMessage = '', ownerRequired = false, suspended = false;
  const taskActive = () => Boolean(state?.task && (['queued', 'running', 'pending'].includes(state.task.status)
    || (!['completed', 'failed', 'cancelled'].includes(state.task.status)
      && /^(queued|running|installing|starting|downloading|cloning|dependencies|launching)$/.test(state.task.phase || ''))));
  const active = () => Boolean(actionPending) || taskActive();
  const ready = () => state?.running === true && state?.health?.generation_ready === true;
  const failedInstall = () => state?.task?.status === 'failed'
    && (state.task.action || state.task.kind) === 'install';
  const nextAction = () => failedInstall() ? 'install' : state?.installed ? 'start' : 'install';
  const safeMessage = (value, fallback) => typeof value === 'string' && value.trim()
    && !/(?:\/|[A-Za-z]:\\|~\/)[^\s]+|\b[a-z]+_[a-z_]+\b|\bZOE[A-Z0-9_]+\b/.test(value) ? value : fallback;

  function row(label, value, isReady = false) {
    const item = document.createElement('li');
    const name = document.createElement('span');
    name.textContent = label;
    const detail = document.createElement('small');
    detail.textContent = value;
    item.dataset.ready = String(isReady);
    item.append(name, detail);
    return item;
  }
  function stopPolling() { if (timer !== null) clearTimeout(timer); timer = null; }
  function schedule() {
    stopPolling();
    if (suspended || ownerRequired || (panel.hidden && !active())) return;
    timer = setTimeout(() => { timer = null; refresh().catch(() => {}); }, POLL_MS);
  }
  function statusText() {
    if (errorMessage) return errorMessage;
    if (active()) {
      const starting = actionPending === 'start' || state?.task?.action === 'start' || state?.task?.kind === 'start';
      return safeMessage(state?.task?.message || state?.message, starting
        ? 'Starting the video backend. You can keep using ZoeOS.'
        : 'Installing ComfyUI and the LightX2V LoRAs. You can keep using ZoeOS.');
    }
    if (state?.task?.status === 'failed' || state?.phase === 'failed') {
      const failureMessage = state.task?.status === 'failed' ? state.task.message || state.message : state.message;
      return safeMessage(failureMessage,
        'Video setup did not finish. Check network access and disk space, then retry.');
    }
    if (ready()) return 'Wan2.2 LightX2V is configured and ready to submit video requests.';
    if (state?.running) return 'The video backend is running. Complete the model and hardware checks below.';
    if (state?.installed) return 'The video backend is installed and stopped. Start it to check the models and hardware.';
    return state ? 'Install the video backend to set up Wan2.2 LightX2V in ZoeOS.' : 'Checking video backend…';
  }
  function render() {
    const working = active();
    const failed = Boolean(errorMessage) || state?.task?.status === 'failed' || state?.phase === 'failed';
    panel.dataset.phase = failed ? 'failed' : working ? 'working' : ready() ? 'ready' : 'needs_setup';
    panel.setAttribute('aria-busy', String(working));
    status.textContent = statusText();
    badge.textContent = failed ? 'Needs attention' : working ? 'Setup in progress' : ready() ? 'Ready to submit'
      : state?.running ? 'Needs setup' : state?.installed ? 'Stopped' : state ? 'Not installed' : 'Checking';
    const operation = actionPending || (taskActive() ? state.task.action || state.task.kind : '')
      || nextAction();
    actionButton.textContent = working ? (operation === 'start' ? 'Starting…' : 'Installing…')
      : failedInstall() ? 'Retry installation' : state?.installed ? 'Start video backend' : 'Install video backend';
    actionButton.hidden = !working && Boolean(state?.running) && !failedInstall();
    actionButton.disabled = working || Boolean(request) || !state || ownerRequired;
    repairButton.hidden = !state?.installed || failedInstall();
    repairButton.disabled = working || Boolean(request) || !state || ownerRequired;
    refreshButton.disabled = Boolean(request) || Boolean(actionPending);
    progress.hidden = !working;
    const amount = state?.task?.progress;
    if (working && Number.isFinite(amount)) progress.value = Math.max(0, Math.min(100, amount));
    else progress.removeAttribute('value');

    models.replaceChildren();
    for (const [key, label] of modelRoles) {
      const present = Boolean(state?.health?.models?.[key]);
      models.append(row(label, present ? 'Available' : state?.running ? 'Missing' : 'Check after starting', present));
    }
    hardware.replaceChildren();
    const devices = Array.isArray(state?.health?.devices) ? state.health.devices : [];
    for (const device of devices) {
      const type = String(device.type || '').toLowerCase();
      const gpu = /cuda|gpu|mps|metal|hip|xpu|directml/.test(type);
      const vram = Number(device.vram_total);
      hardware.append(row(safeMessage(device.name, gpu ? 'Graphics device' : 'CPU'),
        `${gpu ? 'GPU' : 'CPU'}${Number.isFinite(vram) && vram > 0 ? ` · ${(vram / 1024 ** 3).toFixed(1)} GB memory` : ''}`, gpu));
    }
    if (!devices.some((device) => /cuda|gpu|mps|metal|hip|xpu|directml/i.test(String(device.type || '')))) {
      hardware.append(row(state?.running ? 'No compatible GPU reported' : 'GPU not checked yet',
        state?.running ? 'CPU generation may be slow or unsupported by the selected models.' : 'Start the backend to check its hardware.'));
    }
    blockers.replaceChildren();
    const remaining = Array.isArray(state?.health?.blockers) ? state.health.blockers : [];
    for (const value of remaining) {
      const readable = safeMessage(value, 'Additional video backend components still need setup.');
      // Model roles and hardware already have their own lists; retain other useful requirements.
      const item = document.createElement('li');
      item.textContent = readable;
      if (![...blockers.children].some((entry) => entry.textContent === readable)) blockers.append(item);
    }
    blockers.hidden = !blockers.children.length;
  }
  async function parse(response) {
    let data;
    try { data = await response.json(); } catch (_) { throw new Error('Video setup could not be checked. Select Check again to retry.'); }
    if (response.status === 401 || response.status === 403) {
      ownerRequired = true;
      throw new Error('Video setup needs the ZoeOS owner. Open ZoeOS locally, then select Check again.');
    }
    if (!response.ok && response.status !== 409) {
      throw new Error(safeMessage(data.message || data.error, 'Video setup could not finish. Check network access and disk space, then retry.'));
    }
    return data;
  }
  function refresh() {
    if (request) return request;
    request = (async () => {
      try {
        const response = await fetch('/api/animation/setup', {credentials: 'same-origin', cache: 'no-store'});
        const data = await parse(response);
        if (data.ok !== true || typeof data.installed !== 'boolean' || typeof data.running !== 'boolean') {
          throw new Error('Video setup returned an incomplete status. Select Check again to retry.');
        }
        state = data;
        errorMessage = '';
        ownerRequired = false;
        return data;
      } catch (error) {
        errorMessage = safeMessage(error.message, 'Video setup could not be checked. Select Check again to retry.');
        throw error;
      } finally {
        request = null;
        render();
        schedule();
      }
    })();
    render();
    return request;
  }
  async function runAction(override) {
    const operation = override === 'install' ? 'install' : nextAction();
    if (active() || request || !state || ownerRequired || (state.running && operation !== 'install')) return;
    actionPending = operation;
    errorMessage = '';
    stopPolling();
    render();
    try {
      const response = await fetch(`/api/animation/setup/${operation}`, {
        method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: '{}',
      });
      const data = await parse(response);
      if (response.status !== 202 && response.status !== 409 && data.ok !== true) {
        throw new Error('Video setup did not start. Select Check again to retry.');
      }
      state = {...state, ...data, task: data.task || {action: operation, status: 'queued', phase: 'queued'}};
      actionPending = '';
      render();
      await refresh();
    } catch (error) {
      errorMessage = safeMessage(error.message, 'Video setup did not start. Select Check again to retry.');
    } finally {
      actionPending = '';
      render();
      schedule();
    }
  }
  function syncView() {
    panel.hidden = !['settings', 'creations'].includes(document.body.dataset.zoeView);
    if (!panel.hidden) refresh().catch(() => {});
    else schedule();
  }
  actionButton.addEventListener('click', () => runAction());
  repairButton.addEventListener('click', () => runAction('install'));
  refreshButton.addEventListener('click', () => { ownerRequired = false; refresh().catch(() => {}); });
  const observer = new MutationObserver(syncView);
  observer.observe(document.body, {attributes: true, attributeFilter: ['data-zoe-view']});
  window.addEventListener('pagehide', () => { suspended = true; stopPolling(); });
  window.addEventListener('pageshow', () => { suspended = false; syncView(); });
  window.ZoeAnimationSetup = Object.freeze({refresh, snapshot: () => state ? JSON.parse(JSON.stringify(state)) : null});
  render();
  syncView();
})();
