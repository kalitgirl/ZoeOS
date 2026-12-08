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
let conversation = null;
let wakeListener = null;
let voiceConfirmEnabled = false;
let acousticInterruptEnabled = false;
let acousticMonitor = null;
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

let characterMotionHints = null;
function receiveCharacterHints(state) {
  const hints = state && state.metadata && state.metadata.character_continuity;
  if (hints && window.ZoeCharacterMotionPolicy &&
      window.ZoeCharacterMotionPolicy.normalize(hints)) {
    characterMotionHints = hints;
  }
}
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
let moveRevision = 0;
let statusRevision = 0;
let eventRevision = 0;
let speechRevision = 0;
let speechActive = false;
let speechStarted = false;
let speechEventTail = Promise.resolve();
let pendingProsody = null;
let liveDraftRevision = 0;
let pendingChats = 0;
let activeChatRequest = null;
const listeningKey = 'zoespeech.listening.v1';
let listeningSettings = {timing:'balanced',sensitivity:'normal'};
try {
  listeningSettings = window.ZoeSpeechEndpoint.listeningProfile(JSON.parse(localStorage.getItem(listeningKey)));
} catch (_) {}

function listeningCommand(clean) {
  const parts = clean.toLowerCase().split(/\s+/);
  let next = {...listeningSettings};
  if (parts.length === 1 || (parts.length === 2 && parts[1] === 'show')) {
    return 'Listening: ' + next.timing + ' timing, ' + next.sensitivity + ' sensitivity. Use /listen timing quick|balanced|patient or /listen sensitivity sensitive|normal|noisy|adaptive.';
  }
  if (parts.length === 2 && parts[1] === 'reset') next = {timing:'balanced',sensitivity:'normal'};
  else if (parts.length === 3 && parts[1] === 'timing' && ['quick','balanced','patient'].includes(parts[2])) next.timing = parts[2];
  else if (parts.length === 3 && parts[1] === 'sensitivity' && ['sensitive','normal','noisy','adaptive'].includes(parts[2])) next.sensitivity = parts[2];
  else return 'Use /listen show, /listen timing quick|balanced|patient, /listen sensitivity sensitive|normal|noisy|adaptive, or /listen reset.';
  listeningSettings = next;
  let saved = true;
  try { localStorage.setItem(listeningKey,JSON.stringify(next)); } catch (_) { saved = false; }
  return 'Listening: ' + next.timing + ' timing, ' + next.sensitivity + ' sensitivity. Applies to the next automatic endpoint capture.' + (saved ? ' Saved in this browser.' : ' Browser storage unavailable; session only.');
}

function holdAttention(source, value) {
  if (window.ZoeMotionRig) window.ZoeMotionRig.setFaceViewer(value, source);
  window.ZoeV510RegisteredFace?.setAttentionActivity(source, value);
}

function hasPaintedRig() {
  if (!window.ZoeMotionRig) return false;
  const phase = window.ZoeMotionRig.snapshot().phase;
  return phase === 'loading' || phase === 'ready';
}

function hasFallbackPresence() {
  return window.ZoeMotionRig && window.ZoeMotionRig.snapshot().phase === 'failed';
}

function setStatus({ state, gesture, emotion, anchor, speaking, prop, metadata } = {}) {
  if (metadata) {
    receiveCharacterHints({metadata});
    window.ZoeV510RegisteredFace?.publish(metadata.character_behaviour);
  }
  statusRevision += 1;
  if (state) stateLabel.textContent = state;
  if (anchor) anchorLabel.textContent = anchor;
  if (emotion) {moodText.textContent = `${emotion} · present`;window.ZoeV510RegisteredFace?.reportAffect?.(emotion);}
  if (activity) {
    const value = speaking ? '100%' : (gesture && gesture !== 'idle' ? '94%' : '87%');
    activity.childNodes[0].nodeValue = value;
  }
  // A local movement/gesture update is not a report that research has ended.
  if (prop !== undefined || gesture === 'phone') {
    avatar.classList.toggle('g-phone', prop === 'smartphone' || gesture === 'phone');
  }
  if (window.ZoeMotionRig) {
    if (emotion) window.ZoeMotionRig.setAffect({ emotion });
    window.ZoeMotionRig.setActivity(avatar.classList.contains('g-phone') ? 'phone' : 'none');
  }
}

function clearGestureClasses() {
  [...avatar.classList].forEach((className) => {
    if (className.startsWith('g-') && className !== 'g-phone') avatar.classList.remove(className);
  });
}

async function postEvent(event_type, extra = {}, acceptResponse = () => true) {
  const revision = ++eventRevision;
  const localRevision = statusRevision;
  const response = await fetch('/api/avatar/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ event_type, ...extra }),
  });
  const data = await response.json();
  if (data.avatar && revision === eventRevision && localRevision === statusRevision && acceptResponse()) setStatus(data.avatar);
  return data;
}

function postSpeechEvent(eventType, revision) {
  // Serialize semantic speech events; never delay local animation or capture cleanup.
  speechEventTail = speechEventTail.then(() => postEvent(eventType, {}, () => revision === speechRevision)).catch(() => {});
  return speechEventTail;
}

function gesture(name = 'idle', duration = 1800, notify = true) {
  clearTimeout(gestureTimer);
  clearGestureClasses();
  currentGesture = name;
  if (name !== 'idle') avatar.classList.add(`g-${name}`);
  if (window.ZoeMotionRig) window.ZoeMotionRig.setGesture(name, duration);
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

function beginJourney(label, start, notify = false) {
  const revision = ++moveRevision;
  currentAnchor = label;
  if (!hasPaintedRig()) avatar.classList.add('walking');
  setStatus({ state: 'moving', anchor: currentAnchor });
  if (notify) postEvent('move', { anchor: currentAnchor }).catch(() => {});
  const settle = (arrived = true) => {
    if (revision !== moveRevision) return;
    const snapshot = window.ZoeMotionRig && window.ZoeMotionRig.snapshot();
    // Painted braking, pause and docking state belong to its controller.
    // Legacy CSS trips still bracket movement with the walking class.
    if (!hasPaintedRig()) avatar.classList.remove('walking');
    // false includes interruption/supersession, not just a blocked path.
    const state = snapshot && snapshot.faceViewer ? 'attending' : (!arrived && snapshot && snapshot.motion && snapshot.motion.status === 'blocked' ? 'blocked' : 'idle');
    setStatus({ state, anchor: label });
    if (notify) postEvent('idle').catch(() => {});
  };
  Promise.resolve().then(start).then(settle).catch(() => settle(false));
}

function walkTo(name = 'center', notify = true) {
  if (hasFallbackPresence()) { window.ZoeMotionRig.refreshLayout(); return; }
  const chosen = anchorMap[name] ? name : 'center';
  const anchor = anchorMap[chosen];
  if (hasPaintedRig()) {
    beginJourney(chosen, () => window.ZoeMotionRig.moveTo(chosen), notify);
  } else {
    beginJourney(chosen, () => new Promise(resolve => {
      avatar.style.setProperty('--x', `${anchor.x}%`);
      avatar.style.setProperty('--y', `${anchor.y}%`);
      setTimeout(() => resolve(true), 1250);
    }), notify);
  }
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
  wakeListener?.stop('Wake listening paused for Zoe’s reply.');
  conversation?.speechPending();
  showBubble(text, Math.max(3300, text.length * 58));
  if (!('speechSynthesis' in window) || !window.SpeechSynthesisUtterance) {
    conversation?.speechFinished();
    return;
  }

  holdAttention('speech-replacement', true);
  cancelSpeechAttention();
  speechSynthesis.cancel();
  // The cancellation event releases the previous playback gate. Acquire
  // a fresh gate for this reply before starting its audio preparation.
  conversation?.speechPending();
  const revision = ++speechRevision;
  speechActive = true;
  holdAttention('speech', true); // Includes time spent preparing native audio.
  holdAttention('speech-replacement', false);
  let utterance;
  try { utterance = new SpeechSynthesisUtterance(text); } catch (_) {
    cancelSpeechAttention(); conversation?.speechFinished(); return;
  }
  const voice = chooseVoice();
  if (voice) utterance.voice = voice;
  utterance.rate = .98;
  utterance.pitch = 1.07;
  utterance.volume = .95;

  utterance.onstart = () => {
    if (revision !== speechRevision || !speechActive || speechStarted) return;
    speechStarted = true;
    avatar.classList.add('speaking');
    startAcousticMonitor(revision);
    postSpeechEvent('speak_started', revision);
  };
  const finish = () => {
    if (revision !== speechRevision || !speechActive) return;
    cancelSpeechAttention();
    conversation?.speechFinished();
  };
  utterance.onend = finish;
  utterance.onerror = finish;
  try { speechSynthesis.speak(utterance); } catch (_error) { finish(); }
}

function stopAcousticMonitor() {
  if (acousticMonitor) acousticMonitor.abort();
  acousticMonitor = null;
}
function interruptZoeSpeech() {
  if (!speechActive) return;
  cancelSpeechAttention(); speechSynthesis.cancel();
  conversation?.speechFinished();
}
async function startAcousticMonitor(revision) {
  if (!acousticInterruptEnabled || !conversation?.active || document.hidden || !window.ZoeSpeechBargeIn) return;
  stopAcousticMonitor();
  const controller = new AbortController();
  acousticMonitor = controller;
  try {
    await window.ZoeSpeechBargeIn.start({
      signal: controller.signal,
      onInterrupt() {
        if (controller.signal.aborted || revision !== speechRevision || !speechActive || !conversation?.active || document.hidden) return;
        interruptZoeSpeech();
        showBubble('Zoe paused. Continue speaking when listening resumes.');
      },
      onFailure(message) {
        if (controller.signal.aborted || revision !== speechRevision) return;
        setAcousticInterrupt(false); showBubble(message);
      }
    });
  } catch (error) {
    if (!controller.signal.aborted && revision === speechRevision) {
      setAcousticInterrupt(false);
      showBubble('Acoustic interruption unavailable; use the microphone button.');
    }
  }
}
function cancelSpeechAttention() {
  stopAcousticMonitor();
  if (!speechActive && !speechStarted) return;
  const wasStarted = speechStarted;
  speechRevision += 1;
  speechActive = false;
  speechStarted = false;
  avatar.classList.remove('speaking');
  holdAttention('speech', false);
  if (wasStarted) postSpeechEvent('speak_finished', speechRevision);
}
window.addEventListener('zoevoice:cancel', () => {
  cancelSpeechAttention();
  conversation?.speechFinished();
});

async function cancelPendingReply() {
  const request = activeChatRequest;
  if (!request || !request.id) {
    showBubble('This request is not cancellable yet. Check its result before retrying.');
    return;
  }
  if (request.stopping) return;
  request.stopping = true;
  try {
    const response = await fetch('/api/chat/cancel', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({request_id: request.id})
    });
    const data = await response.json();
    if (activeChatRequest !== request) return;
    if (response.ok && data.cancellation_requested === true) {
      request.accepted = true;
      showBubble('Reply cancellation requested. Waiting for the current operation to settle.', 12000);
    } else {
      request.stopping = false;
      showBubble(data.message || 'Reply cancellation was not accepted.', 6000);
    }
  } catch (_) {
    if (activeChatRequest === request) {
      request.stopping = false;
      showBubble('Cancellation status unavailable. Check the current result before retrying.', 6000);
    }
  }
}

async function sendMessage(text) {
  const clean = text.trim();
  const attachments = window.ZoeChatAttachments;
  if ((!clean && !attachments?.count()) || pendingChats) return;
  if (/^\/listen(?:\s|$)/i.test(clean)) {
    if (attachments?.count()) { showBubble('Remove attachments before changing listening settings.'); return; }
    pendingProsody = null;
    input.value = '';
    showBubble(listeningCommand(clean), 12000);
    return;
  }
  const prosody = pendingProsody && pendingProsody.text === clean && Date.now()-pendingProsody.at <= 60000 && !attachments?.count() ? pendingProsody.value : null;
  pendingProsody = null;
  wakeListener?.stop('Wake listening stopped for chat.');
  conversation?.pauseForReply();
  if (speechActive) interruptZoeSpeech();
  if (/^\/code(?:\s|$)/i.test(clean)) {
    if (conversation?.active) conversation.disable('Conversation paused for coding.');
    if (attachments?.count()) {
      attachments.fail('Send attachments as a chat message before opening a coding proposal.');
      return;
    }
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
  pendingChats += 1;
  const request = {id:null,stopping:false,accepted:false};
  activeChatRequest = request;
  const previousMicTitle = micBtn.title;
  micBtn.title = 'Stop pending reply';
  holdAttention('chat-request', true);
  gesture('thinking', 1100);
  const send = form.querySelector('.send');
  if (send) send.disabled = true;
  attachments?.setBusy(true);

  try {
    const uploaded = attachments ? await attachments.prepare() : [];
    if (!/^\/(?:memory|style|personality|goal|vocab|preflight)(?:\s|$)/i.test(clean) && window.crypto?.getRandomValues) {
      request.id = Array.from(window.crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2,'0')).join('');
    }
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: clean, attachment_ids: uploaded.map(item => item.attachment_id), ...(request.id ? {request_id:request.id} : {}), ...(prosody && !uploaded.length ? {speech_prosody:prosody} : {}) }),
    });
    const data = await response.json();
    const message = data.message || data.error || 'I’m here.';
    if (data.discarded_reply === true) {
      // The server may have completed an external action before invalidation.
      // Never restore the prompt for an accidental duplicate submission.
      attachments?.consume(uploaded);
      quote.textContent = message;
      showBubble(message, 12000);
      return;
    }
    const animationPending = data.skill_id === 'animation' && data.execution_receipt?.status === 'pending'
      && typeof data.execution_receipt?.result_summary?.prompt_id === 'string';
    if (response.ok && (data.ok !== false || animationPending)) {
      // A submitted render remains active after the host's wait expires. Do
      // not restore a send-ready prompt and attachments for a duplicate job.
      attachments?.consume(uploaded);
    } else {
      if (!input.value) input.value = clean;
      attachments?.fail(message);
    }
    if (data.skill_id === 'surfacecorrect') renderSurfaceCorrect(data);
    if (data.skill_id === 'animation') renderAnimation(data);
    if (data.avatar) {
      setStatus(data.avatar);
      if (data.avatar.gesture && data.avatar.gesture !== 'idle') {
        gesture(data.avatar.gesture, 1800, false);
      }
    }
    quote.textContent = `“${message}”`;
    if (data.memory_command) showBubble(message, 12000);
    else speak(message);
    if (/\bleft\b/i.test(clean)) walkTo('left');
    if (/\bright\b/i.test(clean)) walkTo('right');
  } catch (error) {
    const message = error.message || 'The local chat bridge did not answer. Your attachments are still here to retry.';
    if (!request.accepted && !request.stopping && !input.value) input.value = clean;
    attachments?.fail(message);
    quote.textContent = `“${message}”`;
    showBubble(message);
    gesture('concerned');
  } finally {
    if (activeChatRequest === request) activeChatRequest = null;
    micBtn.title = previousMicTitle;
    pendingChats -= 1;
    holdAttention('chat-request', pendingChats > 0);
    if (!pendingChats) input.placeholder = 'Give Zoe a task or ask a question…';
    attachments?.setBusy(false);
    if (send) send.disabled = false;
    conversation?.replyFinished();
  }
}

function renderAnimation(data) {
  const result = data.execution_receipt?.result_summary;
  const pending = data.execution_receipt?.status === 'pending' && typeof result?.prompt_id === 'string';
  if (!pending && (!data.ok || !/^[0-9a-f]{32}$/.test(result?.artifact_id || ''))) return;
  let tray = $('#animationArtifactTray');
  if (!tray) {
    tray = document.createElement('div');
    tray.id = 'animationArtifactTray';
    tray.className = 'voice-artifact-tray animation-artifact-tray';
    ($('#chatAttachmentStack') || form).append(tray);
  }
  tray.replaceChildren();
  tray.setAttribute('aria-label', pending ? 'Animation job status' : 'Generated video');
  const title = document.createElement('div');
  title.className = 'voice-artifact-title';
  title.textContent = pending ? 'Video is still queued or rendering' : 'Wan2.2 video';
  if (pending) {
    const details = document.createElement('p');
    details.textContent = `Prompt ID: ${result.prompt_id}`;
    const nextStep = document.createElement('p');
    nextStep.textContent = 'Check this job in ComfyUI before submitting another render. The existing job was not cancelled.';
    tray.append(title, details, nextStep);
    tray.hidden = false;
    return;
  }
  const video = document.createElement('video');
  video.controls = true;
  video.playsInline = true;
  video.preload = 'metadata';
  video.src = `/api/animation/artifact?artifact_id=${encodeURIComponent(result.artifact_id)}`;
  video.style.cssText = 'width:100%;max-height:240px;border-radius:10px';
  const download = document.createElement('a');
  download.href = video.src;
  download.download = 'Zoe-animation.mp4';
  download.textContent = 'Download video';
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = 'Close';
  close.addEventListener('click', () => { video.pause(); tray.hidden = true; });
  tray.append(title, video, download, close);
  tray.hidden = false;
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

input.addEventListener('input', event => { pendingProsody = null; if (event.isTrusted) ++liveDraftRevision; });
input.addEventListener('focus', () => {
  holdAttention('input', true);
});
input.addEventListener('blur', () => {
  holdAttention('input', false);
});
holdAttention('input', input === document.activeElement);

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
  projects: ['AI agent workspace', 'Work with Zoe', 'Give Zoe a goal or a task through the shared input below. She works through connected skills; unavailable actions are reported as blockers, not completed work.'],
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

  // The painted controller owns the saved room journey across view changes.
  if (hasPaintedRig() || hasFallbackPresence()) window.ZoeMotionRig.refreshLayout();
  else walkTo(chosen.anchor, false);
  if (react && chosen.gesture) gesture(chosen.gesture, 1250, false);
}

function keepZoeClearOf(element, padding = 14) {
  if (!element) return;
  if (hasPaintedRig() || hasFallbackPresence()) return window.ZoeMotionRig.avoidRect(element.getBoundingClientRect(), padding);
  if (!stage.classList.contains('presence-overlay')) return;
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
  if (hasFallbackPresence()) return;
  if (drag || event.isPrimary === false || (event.button !== undefined && event.button !== 0) || event.target.closest('.speech-bubble')) return;
  const snapshot = hasPaintedRig() && window.ZoeMotionRig.snapshot();
  drag = { id: event.pointerId, startX: event.clientX, startY: event.clientY,
    position: snapshot && snapshot.motion ? snapshot.motion.position : null,
    presence: snapshot && snapshot.presence ? JSON.stringify(snapshot.presence.frame) : null, moved: false };
  avatar.setPointerCapture(event.pointerId);
});

avatar.addEventListener('pointermove', (event) => {
  if (hasFallbackPresence()) { clearDrag(); return; }
  if (!drag || event.pointerId !== drag.id) return;
  if (!drag.moved && Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) >= 6) {
    drag.moved = true;
    holdAttention('drag', true);
  }
  if (!drag.moved) return;
  const rect = stage.getBoundingClientRect();
  const x = Math.max(10, Math.min(90, ((event.clientX - rect.left) / rect.width) * 100));
  const y = Math.max(70, Math.min(108, ((event.clientY - rect.top) / rect.height) * 100));
  if (!hasPaintedRig()) {
    avatar.style.setProperty('--x', `${x}%`);
    avatar.style.setProperty('--y', `${y}%`);
  }
});

avatar.addEventListener('pointerup', (event) => {
  if (hasFallbackPresence()) { clearDrag(); return; }
  if (!drag || event.pointerId !== drag.id) return;
  const released = drag;
  clearDrag();
  if (!released.moved) return;
  const rect = stage.getBoundingClientRect();
  if (hasPaintedRig()) {
    const current = window.ZoeMotionRig.snapshot().presence;
    if (released.presence !== (current ? JSON.stringify(current.frame) : null)) return;
    if (released.position) {
      const destination = window.ZoeMotionRig.dragDestination(released.position, event.clientX - released.startX, event.clientY - released.startY);
      if (destination) beginJourney('chosen spot', () => window.ZoeMotionRig.moveToPoint(destination));
    } else walkToScreenPoint(event, rect);
    return;
  }
  const avatarRect = avatar.getBoundingClientRect();
  const centerX = ((avatarRect.left + avatarRect.width / 2 - rect.left) / rect.width) * 100;
  walkTo(centerX < 38 ? 'left' : centerX > 63 ? 'right' : 'center');
});

stage.addEventListener('dblclick', (event) => {
  if (!hasPaintedRig() || event.target.closest('button, .avatar, .gesture-dock')) return;
  walkToScreenPoint(event, stage.getBoundingClientRect());
});

function walkToScreenPoint(event, rect) {
  const destination = window.ZoeMotionRig.screenToRoom(event.clientX, event.clientY);
  if (destination) beginJourney('chosen spot', () => window.ZoeMotionRig.moveToPoint(destination));
}
function clearDrag(event) {
  if (event && drag && event.pointerId !== undefined && event.pointerId !== drag.id) return;
  drag = null;
  holdAttention('drag', false);
}
avatar.addEventListener('pointercancel', clearDrag);
avatar.addEventListener('lostpointercapture', clearDrag);

function updateClock() {
  const now = new Date();
  $('#clock').textContent = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  $('#date').textContent = now.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });
}
updateClock();
setInterval(updateClock, 20000);

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
const startListening = () => {
  holdAttention('microphone', true);
  micBtn.classList.add('listening');
  gesture('listen', 4000);
};
const finishListening = () => {
  micBtn.classList.remove('listening');
  holdAttention('microphone', false);
  if (currentGesture === 'listen') gesture('idle', 0, false);
};
if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.lang = 'en-GB';
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.onstart = startListening;
  recognition.onend = finishListening;
  recognition.onerror = finishListening;
  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    input.value = transcript;
    sendMessage(transcript);
  };
}

let liveSession = null;
let liveGeneration = 0;
let liveStartup = null;
let cloudRecorder = null;
let micBusy = false;
let recordingTimer = null;
let recordingStream = null;
let recordingCancelled = false;
let transcriptionRequest = null;
function releaseRecordingStream() {
  if (recordingTimer !== null) clearTimeout(recordingTimer);
  recordingTimer = null;
  if (recordingStream) recordingStream.getTracks().forEach(track => track.stop());
  recordingStream = null;
}
async function beginCloudRecording(config) {
  const local = config.provider === 'zoespeech_local';
  const engine = local ? 'ZoeSpeech Local' : 'OpenAI';
  if (!window.MediaRecorder || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showBubble('Transcription requires microphone recording support in this browser.');
    return;
  }
  recordingCancelled = false;
  const stream = await navigator.mediaDevices.getUserMedia({audio: true});
  if (recordingCancelled) {
    stream.getTracks().forEach(track => track.stop());
    return;
  }
  recordingStream = stream;
  const chunks = [];
  let bytes = 0;
  const formats = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'];
  const mimeType = formats.find(type => MediaRecorder.isTypeSupported(type));
  const recorder = mimeType ? new MediaRecorder(stream, {mimeType}) : new MediaRecorder(stream);
  cloudRecorder = recorder;
  recorder.ondataavailable = event => {
    if (!event.data.size || recordingCancelled) return;
    bytes += event.data.size;
    if (bytes > config.max_bytes) {
      recordingCancelled = true;
      if (recorder.state !== 'inactive') recorder.stop();
      showBubble('Recording exceeded the transcription size limit.');
      return;
    }
    chunks.push(event.data);
  };
  recorder.onerror = () => {
    recordingCancelled = true;
    if (recorder.state !== 'inactive') recorder.stop();
    releaseRecordingStream();
    showBubble('Microphone recording failed. Please try again.');
  };
  recorder.onstop = async () => {
    micBusy = true;
    cloudRecorder = null;
    releaseRecordingStream();
    finishListening();
    micBtn.title = 'Transcribe speech';
    try {
      if (recordingCancelled) return;
      const audio = new Blob(chunks, {type: recorder.mimeType || chunks[0]?.type || ''});
      if (!audio.size) {
        showBubble('No audio recorded. Please try again.');
        return;
      }
      showBubble('Transcribing recording with ' + engine + '…');
      transcriptionRequest = new AbortController();
      const response = await fetch('/api/voice/transcribe', {
        method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': audio.type}, body: audio,
        signal: transcriptionRequest.signal
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        showBubble(result.error === 'owner_session_required'
          ? 'Open the owner-session launch link to use transcription.'
          : 'Transcription failed: ' + (result.error || 'request_failed'));
        return;
      }
      if (!result.text) {
        showBubble('No speech was recognised.');
        return;
      }
      // Never execute a transcribed instruction until the owner reviews and sends it.
      input.value = input.value ? input.value + ' ' + result.text : result.text;
      input.dispatchEvent(new Event('input', {bubbles: true}));
      showBubble('Transcription ready. Review it in the ChatBox, then send.');
    } catch (error) {
      if (!recordingCancelled) showBubble('Transcription could not complete. Please try again.');
    } finally {
      transcriptionRequest = null;
      micBusy = false;
    }
  };
  recorder.start(1000);
  startListening();
  micBtn.title = 'Stop and transcribe recording';
  showBubble('Recording for ' + engine + ' transcription. Tap the microphone again to stop.');
  recordingTimer = setTimeout(() => {
    if (recorder.state !== 'inactive') recorder.stop();
  }, 60000);
}
async function startMicrophone() {
  wakeListener?.stop('Wake listening stopped for manual microphone.');
  if (liveSession) { liveSession.stop(); return; }
  if (liveStartup) {
    // Explicit user cancellation must not automatically re-arm the microphone.
    if (conversation?.active) conversation.disable('Conversation paused by microphone control.');
    else cancelLiveCapture();
    return;
  }
  if (cloudRecorder) {
    if (cloudRecorder.state !== 'inactive') cloudRecorder.stop();
    return;
  }
  if (micBusy) return;
  micBusy = true;
  pendingProsody = null;
  const requestGeneration = liveGeneration;
  let ownedGeneration = requestGeneration;
  const ownedStartup = new AbortController();
  liveStartup = ownedStartup;
  let clearDeadline = () => {};
  const startupTimedOut = message => {
    if (liveStartup !== ownedStartup) return;
    // Invalidate before abort: engine cancellation can synchronously emit onEnd.
    if (conversation?.active) conversation.disable(message);
    else { cancelLiveCapture(); showBubble(message); }
  };
  try {
    clearDeadline = window.ZoeSpeechConversation.startupDeadline(ownedStartup,
      () => startupTimedOut('Microphone setup timed out checking the speech engine. Try again when ready.'), 8000);
    const response = await fetch('/api/voice/transcription/health', {cache: 'no-store', signal: ownedStartup.signal});
    if (!response.ok) throw new Error('transcription_health_failed');
    const config = await response.json();
    clearDeadline();
    if (ownedStartup.signal.aborted || requestGeneration !== liveGeneration || document.hidden || speechActive || pendingChats) return;
    if (conversation?.active && (!config.configured || !(config.cloud_live || (config.provider === 'zoespeech_local' && config.live)))) {
      conversation.disable('Conversation mode requires a configured live speech engine.');
      return;
    }
    if (!config.enabled) {
      if (recognition) recognition.start();
      else showBubble('Your browser does not expose speech recognition here.');
    } else if (!config.configured) {
      showBubble('The selected transcription engine is not configured. Check the server settings.');
    } else if (config.cloud_live_requested && !config.cloud_live) {
      const message = 'Cloud live is selected but its API key or WebSocket dependency is missing.';
      if (conversation?.active) conversation.disable(message);
      else showBubble(message);
    } else if ((config.provider === 'zoespeech_local' && config.live) || config.cloud_live) {
      const liveEngine = config.cloud_live ? window.ZoeSpeechCloudLive : window.ZoeSpeechLive;
      if (!liveEngine) throw new Error('live_engine_missing');
      const generation = ++liveGeneration;
      ownedGeneration = generation;
      const startup = ownedStartup;
      clearDeadline = window.ZoeSpeechConversation.startupDeadline(startup,
        () => startupTimedOut('Live microphone setup timed out. Finish any pending permission prompt before trying again.'),
        config.cloud_live ? 30000 : 15000);
      const transcript = new window.ZoeSpeechTranscript.Transcript(input.value);
      const initialDraftRevision = liveDraftRevision;
      let vocabularyReview = !config.cloud_live && config.vocabulary_context_available === true;
      let finalProsody = null;
      const session = await liveEngine.start({
        signal: startup.signal,
        autoEndpoint: !!conversation?.active,
        profile: {...listeningSettings},
        vocabularyContext: vocabularyReview,
        onText(text, metadata) {
          if (generation !== liveGeneration) return;
          if (metadata?.vocabularyContext === true) vocabularyReview = true;
          const before = transcript.next;
          const view = transcript.append(text, metadata, input.value);
          if (transcript.next !== before) finalProsody = !config.cloud_live && text.trim() && !view.review ? metadata?.prosody || null : null;
          if (input.value !== view.draft) {
            input.value = view.draft;
            input.dispatchEvent(new Event('input', {bubbles: true}));
          }
        },
        onStatus(message) { if (generation === liveGeneration) showBubble(message); },
        onEnd(message, outcome) {
          if (generation !== liveGeneration) return;
          ++liveGeneration; liveSession = null; finishListening();
          micBtn.title = 'Start live transcription';
          const assembled = transcript.finish(outcome, input.value);
          const unedited = initialDraftRevision === liveDraftRevision;
          const confirmed = window.ZoeSpeechConversation?.confirmedTurn({
            text: assembled.text, draft: input.value, complete: assembled.voiceConfirm && !vocabularyReview,
            enabled: voiceConfirmEnabled && !!conversation?.active && !pendingChats && !speechActive && !document.hidden,
            cleanStart: unedited && assembled.untouched, hasAttachments: !!window.ZoeChatAttachments?.count()
          });
          if (assembled.trusted && !vocabularyReview && unedited && finalProsody && !window.ZoeChatAttachments?.count()) {
            pendingProsody = {text:(confirmed || assembled.text).trim(),value:finalProsody,at:Date.now()};
          }
          if (confirmed) { input.value = confirmed; sendMessage(confirmed); }
          else if (conversation?.active && outcome?.complete !== true) conversation.disable(message || 'Conversation paused: live recognition failed.');
          else showBubble(vocabularyReview ? 'Vocabulary hints enabled. Check the recognised draft and send manually.' : assembled.review ? 'Some recognition windows need review. Check the draft before sending.' : message);
        }
      });
      clearDeadline();
      if (startup.signal.aborted || generation !== liveGeneration) { session.cancel(); return; }
      liveSession = session; startListening(); micBtn.title = 'Stop live transcription';
    } else {
      // Legacy recording has its own lifecycle; do not apply the live deadline.
      if (liveStartup === ownedStartup) liveStartup = null;
      await beginCloudRecording(config);
    }
  } catch (error) {
    if (ownedGeneration !== liveGeneration || ownedStartup?.signal.aborted) return;
    releaseRecordingStream();
    cloudRecorder = null;
    finishListening();
    if (conversation?.active) conversation.disable('Conversation paused: microphone could not start.');
    else showBubble('Speech recognition could not start. Check microphone access and ZoeOS configuration.');
  } finally {
    clearDeadline();
    if (liveStartup === ownedStartup) liveStartup = null;
    micBusy = false;
    // A reply may have finished while a cancelled microphone startup unwound.
    // The controller will only resume if both its gates and the UI are clear.
    if (ownedGeneration !== liveGeneration) conversation?.resume();
  }
}
function cancelLiveCapture() {
  pendingProsody = null;
  ++liveGeneration;
  if (liveStartup) liveStartup.abort();
  if (liveSession) liveSession.cancel();
  liveSession = null;
  finishListening();
}
const conversationButton = $('#conversationBtn');
const voiceConfirmButton = $('#voiceConfirmBtn');
const acousticButton = $('#acousticInterruptBtn');
const wakeButton = $('#wakeBtn');
function setAcousticInterrupt(enabled) {
  acousticInterruptEnabled = !!enabled && !!conversation?.active;
  if (!acousticInterruptEnabled) stopAcousticMonitor();
  if (acousticButton) {
    acousticButton.disabled = !conversation?.active;
    acousticButton.setAttribute('aria-pressed', String(acousticInterruptEnabled));
  }
}
if (conversationButton && window.ZoeSpeechConversation) {
  conversation = new window.ZoeSpeechConversation.Conversation({
    canListen: () => !document.hidden && !speechActive && !pendingChats && !micBusy && !liveSession && !liveStartup && !cloudRecorder && !input.value.trim() && !window.ZoeChatAttachments?.count(),
    listen: startMicrophone,
    stop: cancelLiveCapture,
    status(message) {
      conversationButton.setAttribute('aria-pressed', String(conversation.active));
      if (!conversation.active) { voiceConfirmEnabled = false; setAcousticInterrupt(false); }
      if (acousticButton) acousticButton.disabled = !conversation.active;
      if (voiceConfirmButton) {
        voiceConfirmButton.disabled = !conversation.active;
        voiceConfirmButton.setAttribute('aria-pressed', String(voiceConfirmEnabled));
      }
      showBubble(message);
    }
  });
  conversationButton.addEventListener('click', () => {
    if (conversation.active) conversation.disable();
    else if (micBusy || liveSession || cloudRecorder || speechActive || pendingChats || input.value.trim() || window.ZoeChatAttachments?.count()) showBubble('Finish the current turn or clear the draft before enabling conversation mode.');
    else { wakeListener?.stop(); conversation.enable(); }
  });
  acousticButton?.addEventListener('click', () => {
    if (!conversation.active) return;
    if (!acousticInterruptEnabled && speechActive) { showBubble('Enable acoustic interruption before Zoe starts her next reply.'); return; }
    setAcousticInterrupt(!acousticInterruptEnabled);
    showBubble(acousticInterruptEnabled ? 'Experimental acoustic interruption enabled for headphone use. Microphone monitors locally during replies.' : 'Acoustic interruption off.');
  });
  voiceConfirmButton?.addEventListener('click', () => {
    if (!conversation.active) return;
    voiceConfirmEnabled = !voiceConfirmEnabled;
    voiceConfirmButton.setAttribute('aria-pressed', String(voiceConfirmEnabled));
    showBubble(voiceConfirmEnabled ? 'Voice send enabled. End a complete request with “Zoe send”.' : 'Voice send off. Review and send manually.');
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      wakeListener?.stop('Wake listening stopped when ZoeOS was hidden.');
      if (conversation.active) conversation.disable('Conversation stopped when ZoeOS was hidden.');
    }
  });
}
if (wakeButton && conversation && window.ZoeSpeechWake && window.ZoeSpeechLive) {
  wakeListener = new window.ZoeSpeechWake.Wake({
    async start(options) {
      const response = await fetch('/api/voice/transcription/health', {cache:'no-store',signal:options.signal});
      if (!response.ok) throw Error('wake_health_failed');
      const config = await response.json();
      if (options.signal.aborted || document.hidden || config.provider !== 'zoespeech_local' || !config.configured || !config.live || config.cloud_live) throw Error('wake_requires_local_live');
      const wakeHealth = await fetch('/api/voice/wake/health', {cache:'no-store',signal:options.signal});
      if (!wakeHealth.ok) throw Error('wake_health_failed');
      const wakeConfig = await wakeHealth.json();
      if (options.signal.aborted) throw Error('cancelled');
      if (wakeConfig.requested) {
        if (!wakeConfig.configured || !window.ZoeSpeechKeyword) throw Error('keyword_model_not_configured');
        return window.ZoeSpeechKeyword.start(options);
      }
      return window.ZoeSpeechLive.start(options);
    },
    onWake() {
      if (document.hidden || speechActive || pendingChats || micBusy || liveSession || liveStartup || cloudRecorder || input.value.trim() || window.ZoeChatAttachments?.count()) return;
      conversation.enable();
      showBubble('Hey Zoe recognised. Wait for the listening indicator, then speak your request.');
    },
    onState(active,message) {
      wakeButton.setAttribute('aria-pressed',String(active));
      wakeButton.title = active ? 'Stop local wake listening' : 'Enable local Hey Zoe wake listening';
      showBubble(message);
    }
  });
  wakeButton.addEventListener('click', () => {
    if (wakeListener.active) { wakeListener.stop(); return; }
    if (document.hidden || conversation.active || speechActive || pendingChats || micBusy || liveSession || liveStartup || cloudRecorder || input.value.trim() || window.ZoeChatAttachments?.count()) {
      showBubble('Finish the current conversation or clear the draft before enabling wake listening.'); return;
    }
    wakeListener.arm();
  });
}
micBtn.addEventListener('click', () => {
  if (pendingChats) {
    if (speechActive) interruptZoeSpeech();
    cancelPendingReply();
    return;
  }
  if (speechActive) {
    // Button-based interruption remains available regardless of acoustic mode.
    interruptZoeSpeech();
    if (conversation?.active) return;
  }
  startMicrophone();
});
window.addEventListener('pagehide', () => {
  wakeListener?.stop();
  if (speechActive) interruptZoeSpeech();
  stopAcousticMonitor();
  if (conversation?.active) conversation.disable();
  ++liveGeneration;
  if (liveStartup) liveStartup.abort();
  if (liveSession) liveSession.cancel();
  liveSession = null; finishListening();
  recordingCancelled = true;
  if (cloudRecorder && cloudRecorder.state !== 'inactive') cloudRecorder.stop();
  if (transcriptionRequest) transcriptionRequest.abort();
  releaseRecordingStream();
});

const presenceObserver = new MutationObserver(() => {
  const activeOverlay = document.querySelector('[role=dialog]:not([hidden]), dialog[open], .modal:not([hidden]), .sheet:not([hidden])');
  if (activeOverlay) keepZoeClearOf(activeOverlay, 18);
});
presenceObserver.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['hidden', 'open', 'class'] });
window.addEventListener('resize', () => {
  // Painted placement already listens for resize; do not retarget its motion.
  if (!hasPaintedRig() && !hasFallbackPresence()) applyPersistentPresence(document.body.dataset.zoeView || 'home', { react: false });
});

applyPersistentPresence('home', { react: false });

function scheduleIdle() {
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    const rigState = window.ZoeMotionRig && window.ZoeMotionRig.snapshot();
    if (!document.hidden && !(rigState && (rigState.faceViewer || rigState.paused || (rigState.motion && rigState.motion.status !== 'idle'))) && !avatar.classList.contains('speaking') && currentGesture === 'idle' && !drag) {
      const policy = window.ZoeCharacterMotionPolicy;
      const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const signature = policy && policy.selectFidget(characterMotionHints, Math.random(), {
        paused: !!(rigState && (rigState.paused || rigState.suspended)),
        attending: !!(rigState && rigState.faceViewer),
        compact: !!(rigState && rigState.presence && rigState.presence.mode === 'compact'),
        reducedMotion: reduce,
      });
      if (!reduce) gesture(signature || autonomousFidgets[Math.floor(Math.random() * autonomousFidgets.length)],
        1500 + Math.random() * 800, false);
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

const initialStateRevision = statusRevision;
fetch('/api/state')
  .then((response) => response.json())
  .then((state) => {
    if (!state.avatar) return;
    if (statusRevision === initialStateRevision) setStatus(state.avatar);
    else if (statusRevision === initialStateRevision + 1 && currentAnchor === 'center') {
      // Initial centering has started. Hydrate mood/prop without rewinding its UI.
      setStatus({emotion: state.avatar.emotion, prop: state.avatar.prop});
    }
  })
  .catch(() => {});

fetch('/api/avatar/capabilities')
  .then((response) => response.json())
  .then((capabilities) => { window.ZoeAvatarCapabilities = capabilities; })
  .catch(() => {});

pollZoeForge();
walkTo('center', false);
scheduleIdle();
