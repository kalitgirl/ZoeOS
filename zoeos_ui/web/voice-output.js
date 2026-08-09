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
  let activeAudio = null;
  let generation = 0;
  let health = { checkedAt: 0, ready: false, payload: null };

  function dispatch(name, detail = {}) {
    window.dispatchEvent(new CustomEvent(name, { detail }));
  }

  function setMode(mode, detail = {}) {
    window.ZoeVoiceOutput.mode = mode;
    window.ZoeVoiceOutput.serverReady = mode === 'zoevoicegen';
    dispatch('zoevoice:mode', { mode, ...detail });
  }

  async function refreshHealth(force = false) {
    const now = Date.now();
    if (!force && now - health.checkedAt < 30000) return health;
    try {
      const response = await fetch('/api/voice/health', { cache: 'no-store' });
      let payload = {};
      try { payload = await response.json(); } catch (_error) {}
      health = {
        checkedAt: now,
        ready: response.ok && payload.ok === true,
        payload,
      };
    } catch (_error) {
      health = { checkedAt: now, ready: false, payload: null };
    }
    setMode(health.ready ? 'zoevoicegen' : 'browser_tts', {
      backend: health.payload?.backend || null,
      engine: health.payload?.engine || null,
    });
    return health;
  }

  function browserFallback(utterance, token) {
    if (token !== generation) return;
    setMode('browser_tts', { reason: 'zoevoicegen_not_ready' });
    originalSpeak(utterance);
  }

  async function serverSpeak(utterance, token) {
    const status = await refreshHealth(false);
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

    if (!response.ok || !payload.ok || !payload.audio_url || token !== generation) {
      health.checkedAt = 0;
      health.ready = false;
      browserFallback(utterance, token);
      return;
    }

    const audio = new Audio(payload.audio_url);
    activeAudio = audio;
    audio.preload = 'auto';
    audio.volume = Number.isFinite(utterance.volume) ? utterance.volume : 1;

    let started = false;
    const finish = (kind) => {
      if (activeAudio === audio) activeAudio = null;
      if (token !== generation) return;
      if (kind === 'end') {
        if (typeof utterance.onend === 'function') utterance.onend();
        dispatch('zoevoice:end', { artifact_id: payload.artifact_id });
      } else if (typeof utterance.onerror === 'function') {
        utterance.onerror();
      }
    };

    audio.onplay = () => {
      if (token !== generation || started) return;
      started = true;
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
      });
    };
    audio.onended = () => finish('end');
    audio.onerror = () => {
      if (!started) {
        activeAudio = null;
        health.checkedAt = 0;
        health.ready = false;
        browserFallback(utterance, token);
      } else {
        finish('error');
      }
    };

    try {
      await audio.play();
    } catch (_error) {
      if (!started) {
        activeAudio = null;
        browserFallback(utterance, token);
      }
    }
  }

  synth.cancel = () => {
    generation += 1;
    if (activeAudio) {
      activeAudio.pause();
      activeAudio.removeAttribute('src');
      try { activeAudio.load(); } catch (_error) {}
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
    serverSpeak(utterance, token).catch(() => browserFallback(utterance, token));
  };

  window.ZoeVoiceOutput = {
    available: true,
    mode: 'checking',
    serverReady: false,
    refreshHealth,
    cancel: () => synth.cancel(),
  };

  refreshHealth(true).catch(() => setMode('browser_tts'));
})();
