const $ = (q, r = document) => r.querySelector(q);
const $$ = (q, r = document) => [...r.querySelectorAll(q)];

const avatar = $('#zoeAvatar');
const stage = $('#zoeStage');
const homeView = $('#homeView');
const secondaryView = $('#secondaryView');
const form = $('#chatForm');
const input = $('#chatInput');
const bubble = $('#speechBubble');
const stateLabel = $('#avatarState');
const anchorLabel = $('#anchorState');
const moodText = $('#moodText');
const quote = $('#zoeQuote');
const activity = $('#zoeActivity');
const micBtn = $('#micBtn');
const zoeforgeGenerateBtn = $('#zoeforgeGenerateBtn');
const zoeforgeStatus = $('#zoeforgeStatus');
const zoeforgeDownloads = $('#zoeforgeDownloads');
const zoeforgeUsdzLink = $('#zoeforgeUsdzLink');

const anchorMap = {
  center: { x: 50, y: 100 },
  left: { x: 28, y: 100 },
  right: { x: 73, y: 100 },
  bottom: { x: 50, y: 108 },
  edge_perch: { x: 72, y: 94 },
  sidebar_lean: { x: 19, y: 100 },
  safe_corner: { x: 82, y: 100 },
};

const autonomousFidgets = [
  'hair_play',
  'look_around',
  'boot_tap',
  'weight_shift',
  'private_smile',
  'sleeve_adjust',
  'pendant_touch',
  'nail_check',
  'small_sigh',
  'thinking',
];

let currentAnchor = 'center';
let currentGesture = 'idle';
let speechTimer;
let gestureTimer;
let idleTimer;
let drag = null;
let zoeforgePollTimer;

function setStatus({ state, gesture, emotion, anchor, speaking, prop } = {}) {
  if (state) stateLabel.textContent = state;
  if (anchor) anchorLabel.textContent = anchor;
  if (emotion) moodText.textContent = `${emotion} · present`;
  if (activity) {
    const value = speaking ? '100%' : (gesture && gesture !== 'idle' ? '94%' : '87%');
    activity.childNodes[0].nodeValue = value;
  }
  avatar.classList.toggle('g-phone', prop === 'smartphone' || gesture === 'phone');
}

function clearGestureClasses() {
  [...avatar.classList].forEach((className) => {
    if (className.startsWith('g-')) avatar.classList.remove(className);
  });
}

async function postEvent(event_type, extra = {}) {
  const response = await fetch('/api/avatar/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ event_type, ...extra }),
  });
  const data = await response.json();
  if (data.avatar) setStatus(data.avatar);
  return data;
}

function gesture(name = 'idle', duration = 1800, notify = true) {
  clearTimeout(gestureTimer);
  clearGestureClasses();
  currentGesture = name;
  if (name !== 'idle') avatar.classList.add(`g-${name}`);
  setStatus({ state: name === 'idle' ? 'idle' : 'gesture', gesture: name });

  if (notify) {
    const semanticEvent = name === 'celebrate' ? 'success' : (name === 'heart' ? 'private_smile' : name);
    postEvent(semanticEvent).catch(() => {});
  }

  if (name !== 'idle') {
    gestureTimer = setTimeout(() => {
      clearGestureClasses();
      currentGesture = 'idle';
      setStatus({ state: 'idle', gesture: 'idle' });
      if (notify) postEvent('idle').catch(() => {});
    }, duration);
  }
}

function walkTo(name = 'center', notify = true) {
  const chosen = anchorMap[name] ? name : 'center';
  const anchor = anchorMap[chosen];
  currentAnchor = chosen;
  avatar.style.setProperty('--x', `${anchor.x}%`);
  avatar.style.setProperty('--y', `${anchor.y}%`);
  avatar.classList.add('walking');
  setStatus({ state: 'moving', anchor: currentAnchor });
  if (notify) postEvent('move', { anchor: currentAnchor }).catch(() => {});
  setTimeout(() => {
    avatar.classList.remove('walking');
    setStatus({ state: 'idle', anchor: currentAnchor });
    if (notify) postEvent('idle').catch(() => {});
  }, 1250);
}

function showBubble(text, ms = 4200) {
  bubble.textContent = text;
  bubble.hidden = false;
  clearTimeout(speechTimer);
  speechTimer = setTimeout(() => { bubble.hidden = true; }, ms);
}

function chooseVoice() {
  if (!('speechSynthesis' in window)) return null;
  const voices = speechSynthesis.getVoices();
  const preferences = [/samantha/i, /ava/i, /zoe/i, /victoria/i, /female/i, /en-GB/i, /en-US/i];
  for (const preference of preferences) {
    const voice = voices.find((candidate) => preference.test(`${candidate.name} ${candidate.lang}`));
    if (voice) return voice;
  }
  return voices[0] || null;
}

function speak(text) {
  showBubble(text, Math.max(3300, text.length * 58));
  if (!('speechSynthesis' in window)) return;

  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  const voice = chooseVoice();
  if (voice) utterance.voice = voice;
  utterance.rate = .98;
  utterance.pitch = 1.07;
  utterance.volume = .95;

  utterance.onstart = () => {
    avatar.classList.add('speaking');
    postEvent('speak_started', { detail: text.slice(0, 120) }).catch(() => {});
  };
  const finish = () => {
    avatar.classList.remove('speaking');
    postEvent('speak_finished').catch(() => {});
  };
  utterance.onend = finish;
  utterance.onerror = finish;
  speechSynthesis.speak(utterance);
}

async function sendMessage(text) {
  const clean = text.trim();
  if (!clean) return;
  if (/^\/code(?:\s|$)/i.test(clean)) {
    input.value = '';
    const codingPrompt = clean.replace(/^\/code\s*/i, '');
    if (!codingPrompt) {
      showBubble('Tell me what to build after /code.');
      return;
    }
    if (window.ZoeCodeUI) {
      gesture('thinking', 1800);
      window.ZoeCodeUI.previewPrompt(codingPrompt);
    }
    return;
  }
  input.value = '';
  input.placeholder = 'Zoe is thinking…';
  gesture('thinking', 1100);

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: clean }),
    });
    const data = await response.json();
    const message = data.message || 'I’m here.';
    if (data.skill_id === 'surfacecorrect') renderSurfaceCorrect(data);
    if (data.avatar) {
      setStatus(data.avatar);
      if (data.avatar.gesture && data.avatar.gesture !== 'idle') {
        gesture(data.avatar.gesture, 1800, false);
      }
    }
    quote.textContent = `“${message}”`;
    speak(message);
    if (/\bleft\b/i.test(clean)) walkTo('left');
    if (/\bright\b/i.test(clean)) walkTo('right');
  } catch (_error) {
    const message = 'The visual shell is running, but the local chat bridge did not answer.';
    quote.textContent = `“${message}”`;
    showBubble(message);
    gesture('concerned');
  } finally {
    input.placeholder = 'Ask Zoe anything…';
  }
}

function renderSurfaceCorrect(data) {
  let panel = $('#surfaceCorrectResult');
  if (!panel) {
    panel = document.createElement('section');
    panel.id = 'surfaceCorrectResult';
    panel.className = 'surfacecorrect-result glass';
    panel.setAttribute('aria-label', 'ZoeSurfaceCorrect result');
    panel.setAttribute('aria-live', 'polite');
    $('.app-shell').append(panel);
  }
  panel.replaceChildren();
  const header = document.createElement('header');
  const heading = document.createElement('h3');
  heading.textContent = 'ZoeSurfaceCorrect';
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = '×';
  close.setAttribute('aria-label', 'Close correction result');
  close.addEventListener('click', () => { panel.hidden = true; });
  header.append(heading, close);
  const message = document.createElement('p');
  message.textContent = data.message;
  panel.append(header, message);
  const result = data.execution_receipt?.result_summary;
  if (data.ok && /^surface_[0-9a-f]{32}$/.test(result?.artifact_id || '')) {
    const base = `/api/surfacecorrect/artifact?artifact_id=${result.artifact_id}`;
    const report = document.createElement('a');
    report.href = `${base}&kind=report`;
    report.download = 'ZoeSurfaceCorrect-report.json';
    report.textContent = 'Download verification report';
    panel.append(report);
    if (result.image_url && result.verified === true) {
      const image = document.createElement('img');
      image.src = `${base}&kind=image`;
      image.alt = 'Tattoo correction result';
      const download = document.createElement('a');
      download.href = image.src;
      download.download = 'ZoeSurfaceCorrect.png';
      download.textContent = 'Download corrected image';
      panel.append(image, download);
    }
  }
  panel.hidden = false;
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

$$('[data-gesture]').forEach((button) => button.addEventListener('click', () => gesture(button.dataset.gesture)));
$$('[data-anchor]').forEach((button) => button.addEventListener('click', () => walkTo(button.dataset.anchor)));
$$('[data-fill]').forEach((button) => button.addEventListener('click', () => {
  input.value = button.dataset.fill;
  input.focus();
}));
$('#heartBtn').addEventListener('click', () => gesture('heart', 1900));
$('#randomGestureBtn').addEventListener('click', () => {
  const pool = ['wave', 'nod', 'point', 'thinking', 'celebrate', 'flirty', 'laugh', 'stretch', 'hair_play', 'hat_straighten'];
  gesture(pool[Math.floor(Math.random() * pool.length)]);
});

const views = {
  projects: ['Workspace', 'Projects', 'Projects live inside the same ZoeOS shell. The ChatBox and Zoe remain available while project content changes.'],
  creations: ['Creative workspace', 'Creations', 'Animation, image, audio and future creation skills are invoked through Zoe rather than launched as separate apps.'],
  memory: ['Continuity', 'Memory', 'Zoe can surface continuity and memory context here without disappearing from the active interface.'],
  tools: ['Capability view', 'Tools', 'This is a diagnostic view of available ZoeOS skills. Normal use still happens through the main ChatBox.'],
  settings: ['Preferences', 'Settings', 'Adjust interface and runtime preferences while Zoe stays visibly present.'],
};

const presenceByView = {
  home: { anchor: 'center', scale: 'full', gesture: 'private_smile' },
  projects: { anchor: 'safe_corner', scale: 'compact', gesture: 'point' },
  creations: { anchor: 'edge_perch', scale: 'compact', gesture: 'celebrate' },
  memory: { anchor: 'safe_corner', scale: 'compact', gesture: 'private_smile' },
  tools: { anchor: 'edge_perch', scale: 'compact', gesture: 'thinking' },
  settings: { anchor: 'safe_corner', scale: 'compact', gesture: 'nod' },
};

function applyPersistentPresence(view = 'home', { react = true } = {}) {
  const chosen = presenceByView[view] || presenceByView.home;
  document.body.dataset.zoeView = view;
  avatar.dataset.presence = chosen.scale;
  stage.dataset.presence = chosen.scale;
  avatar.setAttribute('aria-label', `Zoe, persistent ZoeOS avatar on ${view}`);

  if (view === 'home') {
    stage.classList.remove('presence-overlay');
    avatar.classList.remove('presence-compact');
  } else {
    stage.classList.add('presence-overlay');
    avatar.classList.add('presence-compact');
  }

  walkTo(chosen.anchor, false);
  if (react && chosen.gesture) gesture(chosen.gesture, 1250, false);
}

function keepZoeClearOf(element, padding = 14) {
  if (!element || !stage.classList.contains('presence-overlay')) return;
  const box = element.getBoundingClientRect();
  const avatarBox = avatar.getBoundingClientRect();
  const overlaps = !(avatarBox.right + padding < box.left || avatarBox.left - padding > box.right || avatarBox.bottom + padding < box.top || avatarBox.top - padding > box.bottom);
  if (!overlaps) return;
  const moveLeft = box.left > window.innerWidth / 2;
  stage.classList.toggle('presence-left', moveLeft);
  stage.classList.toggle('presence-right', !moveLeft);
}

window.ZoePresence = Object.freeze({
  apply: (view) => applyPersistentPresence(view),
  avoid: keepZoeClearOf,
  isVisible: () => {
    const box = avatar.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && box.bottom > 0 && box.right > 0 && box.top < innerHeight && box.left < innerWidth;
  },
});

$$('.nav-item').forEach((button) => button.addEventListener('click', () => {
  $$('.nav-item').forEach((item) => item.classList.toggle('active', item === button));
  const view = button.dataset.view;
  if (view === 'home') {
    homeView.classList.remove('secondary-mode');
    secondaryView.hidden = true;
    applyPersistentPresence('home');
    return;
  }

  const [eyebrow, title, body] = views[view];
  $('#secondaryEyebrow').textContent = eyebrow;
  $('#secondaryTitle').textContent = title;
  $('#secondaryBody').textContent = body;
  secondaryView.hidden = false;
  homeView.classList.add('secondary-mode');
  applyPersistentPresence(view);
}));

avatar.addEventListener('pointerdown', (event) => {
  if (event.target.closest('.speech-bubble')) return;
  drag = { id: event.pointerId };
  avatar.setPointerCapture(event.pointerId);
});

avatar.addEventListener('pointermove', (event) => {
  if (!drag || event.pointerId !== drag.id) return;
  const rect = stage.getBoundingClientRect();
  const x = Math.max(10, Math.min(90, ((event.clientX - rect.left) / rect.width) * 100));
  const y = Math.max(70, Math.min(108, ((event.clientY - rect.top) / rect.height) * 100));
  avatar.style.setProperty('--x', `${x}%`);
  avatar.style.setProperty('--y', `${y}%`);
});

avatar.addEventListener('pointerup', (event) => {
  if (!drag || event.pointerId !== drag.id) return;
  drag = null;
  const rect = stage.getBoundingClientRect();
  const avatarRect = avatar.getBoundingClientRect();
  const centerX = ((avatarRect.left + avatarRect.width / 2 - rect.left) / rect.width) * 100;
  walkTo(centerX < 38 ? 'left' : centerX > 63 ? 'right' : 'center');
});

function updateClock() {
  const now = new Date();
  $('#clock').textContent = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  $('#date').textContent = now.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });
}
updateClock();
setInterval(updateClock, 20000);

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  const recognition = new SpeechRecognition();
  recognition.lang = 'en-GB';
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.onstart = () => {
    micBtn.classList.add('listening');
    gesture('listen', 4000);
  };
  recognition.onend = () => micBtn.classList.remove('listening');
  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    input.value = transcript;
    sendMessage(transcript);
  };
  micBtn.addEventListener('click', () => recognition.start());
} else {
  micBtn.title = 'Speech recognition is not available in this browser';
  micBtn.addEventListener('click', () => showBubble('Your browser does not expose speech recognition here.'));
}

const presenceObserver = new MutationObserver(() => {
  const activeOverlay = document.querySelector('[role=dialog]:not([hidden]), dialog[open], .modal:not([hidden]), .sheet:not([hidden])');
  if (activeOverlay) keepZoeClearOf(activeOverlay, 18);
});
presenceObserver.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['hidden', 'open', 'class'] });
window.addEventListener('resize', () => applyPersistentPresence(document.body.dataset.zoeView || 'home', { react: false }));

applyPersistentPresence('home', { react: false });

function scheduleIdle() {
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    if (!avatar.classList.contains('speaking') && currentGesture === 'idle' && !drag) {
      gesture(autonomousFidgets[Math.floor(Math.random() * autonomousFidgets.length)], 1500 + Math.random() * 800);
    }
    scheduleIdle();
  }, 9000 + Math.random() * 9000);
}

const zoeforgeJobId = 'zoe-nautical-v1';

function setZoeForgeMessage(message, kind = '') {
  if (!zoeforgeStatus) return;
  zoeforgeStatus.textContent = message;
  zoeforgeStatus.classList.toggle('ready', kind === 'ready');
  zoeforgeStatus.classList.toggle('failed', kind === 'failed');
}

function showZoeForgeArtifacts(status) {
  if (!zoeforgeDownloads) return;
  const artifacts = status.artifacts || {};
  zoeforgeDownloads.hidden = !artifacts.glb;
  if (zoeforgeUsdzLink) zoeforgeUsdzLink.hidden = !artifacts.usdz;
}

async function pollZoeForge() {
  clearTimeout(zoeforgePollTimer);
  try {
    const response = await fetch(`/api/zoeforge/status?job_id=${encodeURIComponent(zoeforgeJobId)}`);
    const status = await response.json();
    showZoeForgeArtifacts(status);
    if (status.state === 'queued' || status.state === 'running') {
      if (zoeforgeGenerateBtn) zoeforgeGenerateBtn.disabled = true;
      setZoeForgeMessage(`ZoeForge ${status.phase || status.state}…`);
      zoeforgePollTimer = setTimeout(pollZoeForge, 2000);
      return;
    }
    if (status.state === 'completed') {
      if (zoeforgeGenerateBtn) zoeforgeGenerateBtn.disabled = false;
      setZoeForgeMessage(status.artifacts && status.artifacts.usdz ? 'Zoe 3D is ready in GLB and USDZ.' : 'Zoe GLB is ready; USDZ needs Apple’s converter.', 'ready');
      postEvent('tool_completed', { source_kind: 'files' }).catch(() => {});
      gesture('celebrate', 1800);
      return;
    }
    if (status.state === 'failed') {
      if (zoeforgeGenerateBtn) zoeforgeGenerateBtn.disabled = false;
      setZoeForgeMessage(status.error || 'ZoeForge generation failed. Check the runtime report.', 'failed');
      postEvent('tool_failed', { source_kind: 'files' }).catch(() => {});
      return;
    }
    await checkZoeForge();
  } catch (_error) {
    if (zoeforgeGenerateBtn) zoeforgeGenerateBtn.disabled = true;
    setZoeForgeMessage('ZoeForge status is unavailable.', 'failed');
  }
}

async function checkZoeForge() {
  if (!zoeforgeGenerateBtn) return;
  try {
    const response = await fetch(`/api/zoeforge/health?job_id=${encodeURIComponent(zoeforgeJobId)}`);
    const health = await response.json();
    zoeforgeGenerateBtn.disabled = !health.ok;
    setZoeForgeMessage(health.ok ? 'ZoeForge is ready.' : (health.message || 'Connect a ZoeForge CUDA worker.'), health.ok ? 'ready' : 'failed');
  } catch (_error) {
    zoeforgeGenerateBtn.disabled = true;
    setZoeForgeMessage('ZoeForge health check is unavailable.', 'failed');
  }
}

async function generateZoe3D() {
  if (!zoeforgeGenerateBtn) return;
  zoeforgeGenerateBtn.disabled = true;
  zoeforgeDownloads.hidden = true;
  setZoeForgeMessage('Submitting Zoe’s canonical four-view job…');
  gesture('thinking', 2400);
  postEvent('tool_started', { source_kind: 'files', active: true }).catch(() => {});
  try {
    const response = await fetch('/api/zoeforge/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_id: zoeforgeJobId }),
    });
    const result = await response.json();
    if (!result.ok) {
      const message = result.preflight && result.preflight.message ? result.preflight.message : (result.error || 'ZoeForge could not start.');
      setZoeForgeMessage(message, 'failed');
      showBubble(message);
      zoeforgeGenerateBtn.disabled = false;
      return;
    }
    setZoeForgeMessage('ZoeForge generation queued…');
    pollZoeForge();
  } catch (_error) {
    setZoeForgeMessage('ZoeForge could not reach the local server.', 'failed');
    zoeforgeGenerateBtn.disabled = false;
  }
}

if (zoeforgeGenerateBtn) zoeforgeGenerateBtn.addEventListener('click', generateZoe3D);

fetch('/api/state')
  .then((response) => response.json())
  .then((state) => { if (state.avatar) setStatus(state.avatar); })
  .catch(() => {});

fetch('/api/avatar/capabilities')
  .then((response) => response.json())
  .then((capabilities) => { window.ZoeAvatarCapabilities = capabilities; })
  .catch(() => {});

pollZoeForge();
walkTo('center', false);
scheduleIdle();
