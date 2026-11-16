(() => {
  'use strict';

  const synth = window.speechSynthesis;
  if (!synth || typeof synth.speak !== 'function') {
    window.ZoeVoiceOutput = {
      available: false,
      mode: 'silent-no-browser-speech-api',
      serverReady: false,
    };
    return;
  }

  const originalSpeak = synth.speak.bind(synth);
  const originalCancel = synth.cancel.bind(synth);
  const silentWav = 'data:audio/wav;base64,UklGRsQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YaAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
  const zoeAudio = new Audio();
  zoeAudio.preload = 'auto';
  zoeAudio.playsInline = true;

  let activeAudio = null;
  let audioPrimed = false;
  let primeInFlight = false;
  let generation = 0;
  let selectedVoiceRequired = false;
  let selectionKnown = false;
  let healthRevision = 0;
  let frameRequest = null;
  function stopClock() {
    if (frameRequest !== null) window.cancelAnimationFrame(frameRequest);
    frameRequest = null;
  }
  function startClock(token, payload) {
    stopClock();
    const tick = () => {
      frameRequest = null;
      if (token !== generation || activeAudio !== zoeAudio || zoeAudio.paused || zoeAudio.ended) return;
      const time = zoeAudio.currentTime;
      if (Number.isFinite(time)) dispatch('zoevoice:frame', {
        artifact_id: payload.artifact_id, time_seconds: time,
        duration_seconds: Number.isFinite(zoeAudio.duration) ? zoeAudio.duration : null,
        timing_source: 'final_audio_playback', phoneme_alignment: false,
      });
      frameRequest = window.requestAnimationFrame(tick);
    };
    frameRequest = window.requestAnimationFrame(tick);
  }
  let health = { checkedAt: 0, ready: false, payload: null };

  function dispatch(name, detail = {}) {
    window.dispatchEvent(new CustomEvent(name, { detail }));
  }

  function setMode(mode, detail = {}) {
    window.ZoeVoiceOutput.mode = mode;
    window.ZoeVoiceOutput.serverReady = mode === 'zoevoicegen';
    dispatch('zoevoice:mode', { mode, ...detail });
  }

  function detachPrimeListeners() {
    document.removeEventListener('pointerdown', primeAudio, true);
    document.removeEventListener('keydown', primeAudio, true);
    document.removeEventListener('touchend', primeAudio, true);
  }

  function primeAudio() {
    if (audioPrimed || primeInFlight || activeAudio) return;
    const primeToken = generation;
    primeInFlight = true;
    zoeAudio.onplay = null;
    zoeAudio.onplaying = null;
    zoeAudio.onended = null;
    zoeAudio.onerror = null;
    zoeAudio.src = silentWav;
    zoeAudio.volume = 0;
    const attempt = zoeAudio.play();
    if (!attempt || typeof attempt.then !== 'function') {
      audioPrimed = true;
      primeInFlight = false;
      zoeAudio.pause();
      zoeAudio.currentTime = 0;
      zoeAudio.volume = 1;
      detachPrimeListeners();
      return;
    }
    attempt.then(() => {
      if (primeToken !== generation || activeAudio) { primeInFlight = false; return; }
      audioPrimed = true;
      primeInFlight = false;
      zoeAudio.pause();
      zoeAudio.currentTime = 0;
      zoeAudio.volume = 1;
      detachPrimeListeners();
      dispatch('zoevoice:audio-primed');
    }).catch(() => {
      primeInFlight = false;
      audioPrimed = false;
    });
  }

  document.addEventListener('pointerdown', primeAudio, true);
  document.addEventListener('touchend', primeAudio, true);
  document.addEventListener('keydown', primeAudio, true);

  async function refreshHealth(force = false) {
    const now = Date.now();
    if (!force && now - health.checkedAt < 30000) return health;
    const revision = ++healthRevision;
    try {
      const response = await fetch('/api/voice/health', { cache: 'no-store' });
      let payload = {};
      try { payload = await response.json(); } catch (_error) {}
      if (revision !== healthRevision) return health;
      if (typeof payload.ok === 'boolean') {
        selectionKnown = true;
        const selection = payload.operations?.voice_conversion?.selection_state;
        selectedVoiceRequired = selection === 'selected' || selection === 'blocked' || Boolean(payload.active_conversion_profile);
      }
      health = {
        checkedAt: now,
        ready: response.ok && payload.ok === true,
        payload,
      };
    } catch (_error) {
      if (revision !== healthRevision) return health;
      health = { checkedAt: now, ready: false, payload: null };
    }
    setMode(health.ready ? 'zoevoicegen' : (selectedVoiceRequired || !selectionKnown) ? 'selected_voice_blocked' : 'browser_tts', {
      backend: health.payload?.backend || null,
      engine: health.payload?.engine || null,
    });
    return health;
  }

  function browserFallback(utterance, token) {
    if (token !== generation) return;
    if (selectedVoiceRequired || !selectionKnown) {
      const reason = selectedVoiceRequired ? 'selected_voice_unavailable' : 'voice_selection_unknown';
      setMode('selected_voice_blocked', { reason });
      if (typeof utterance.onerror === 'function') utterance.onerror({error: reason});
      dispatch('zoevoice:error', { error: reason });
      return;
    }
    setMode('browser_tts', { reason: 'zoevoicegen_not_ready' });
    originalSpeak(utterance);
  }

  async function serverSpeak(utterance, token) {
    const status = await refreshHealth(true);
    if (!status.ready || token !== generation) {
      browserFallback(utterance, token);
      return;
    }

    let response;
    let payload = {};
    try {
      response = await fetch('/api/voice/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: utterance.text, mode: 'native_tts' }),
      });
      try { payload = await response.json(); } catch (_error) {}
    } catch (_error) {
      health.checkedAt = 0;
      health.ready = false;
      browserFallback(utterance, token);
      return;
    }

    if (token !== generation) return;
    if (payload.fallback === false || payload.voice_profile_selected === true) { selectedVoiceRequired = true; selectionKnown = true; }
    if (!response.ok || !payload.ok || !payload.audio_url) {
      health.checkedAt = 0;
      health.ready = false;
      browserFallback(utterance, token);
      return;
    }

    stopClock();
    zoeAudio.pause();
    zoeAudio.onplay = null;
    zoeAudio.onplaying = null;
    zoeAudio.onended = null;
    zoeAudio.onerror = null;
    zoeAudio.src = payload.audio_url;
    zoeAudio.preload = 'auto';
    zoeAudio.volume = Number.isFinite(utterance.volume) ? utterance.volume : 1;
    try { zoeAudio.load(); } catch (_error) {}
    activeAudio = zoeAudio;

    let started = false;
    let finished = false;
    const finish = (kind) => {
      if (token !== generation || finished) return;
      finished = true;
      stopClock();
      if (activeAudio === zoeAudio) activeAudio = null;
      if (kind === 'end') {
        if (typeof utterance.onend === 'function') utterance.onend();
        dispatch('zoevoice:end', { artifact_id: payload.artifact_id });
      } else {
        if (typeof utterance.onerror === 'function') utterance.onerror();
        dispatch('zoevoice:error', { artifact_id: payload.artifact_id, error: 'audio_playback_failed' });
      }
    };

    zoeAudio.onplaying = () => {
      if (token !== generation || finished) return;
      startClock(token, payload);
      if (started) return;
      started = true;
      audioPrimed = true;
      setMode('zoevoicegen', {
        backend: payload.backend,
        engine: payload.engine,
        model: payload.model,
      });
      if (typeof utterance.onstart === 'function') utterance.onstart();
      dispatch('zoevoice:start', {
        artifact_id: payload.artifact_id,
        backend: payload.backend,
        engine: payload.engine,
        model: payload.model,
        provenance_url: payload.provenance_url,
        profile_id: payload.profile_id || null,
        timing_source: 'final_audio_playback',
        phoneme_alignment: false,
      });
    };
    zoeAudio.onpause = stopClock;
    zoeAudio.onended = () => finish('end');
    zoeAudio.onerror = () => {
      if (token !== generation || finished) return;
      if (!started) {
        finished = true;
        stopClock();
        activeAudio = null;
        health.checkedAt = 0;
        health.ready = false;
        browserFallback(utterance, token);
      } else {
        finish('error');
      }
    };

    try {
      await zoeAudio.play();
    } catch (_error) {
      if (token !== generation || finished) return;
      if (!started) {
        finished = true;
        stopClock();
        activeAudio = null;
        browserFallback(utterance, token);
      }
    }
  }

  synth.cancel = () => {
    generation += 1;
    stopClock();
    if (activeAudio) {
      activeAudio.pause();
      try { activeAudio.currentTime = 0; } catch (_error) {}
      activeAudio = null;
    }
    originalCancel();
    dispatch('zoevoice:cancel');
  };

  synth.speak = (utterance) => {
    if (!utterance || typeof utterance.text !== 'string' || !utterance.text.trim()) {
      originalSpeak(utterance);
      return;
    }
    const token = ++generation;
    stopClock();
    if (activeAudio) { activeAudio.pause(); activeAudio = null; }
    serverSpeak(utterance, token).catch(() => browserFallback(utterance, token));
  };

  window.ZoeVoiceOutput = {
    available: true,
    mode: 'checking',
    serverReady: false,
    audioPrimed: () => audioPrimed,
    primeAudio,
    refreshHealth,
    cancel: () => synth.cancel(),
  };

  refreshHealth(true).catch(() => setMode('browser_tts'));
})();
