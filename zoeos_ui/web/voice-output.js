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
  let fallbackToken = -1;
  let primeEpoch = 0;
  let mouthTrack = null;
  let animationSequence = 0;
  const mouthShapes = new Set(['REST','MBP','FV','TH','TD','KG','CH','SZ','N','R','L','A','E','I','O','U']);
  function validatedTrack(raw, token) {
    if (!Array.isArray(raw) || !raw.length || raw.length > 12000) return null;
    let previous = -1;
    const cues = [];
    for (const c of raw) {
      if (!c || !Number.isFinite(c.start) || !Number.isFinite(c.end) || c.start < 0 || c.start < previous || c.end <= c.start || c.end > 600 || !mouthShapes.has(c.viseme)) return null;
      cues.push({start:c.start,end:c.end,viseme:c.viseme}); previous = c.end;
    }
    return {token,cues};
  }
  function animationSnapshot(time = zoeAudio.currentTime) {
    if (!mouthTrack || mouthTrack.token !== generation || activeAudio !== zoeAudio || zoeAudio.paused || zoeAudio.ended || zoeAudio.seeking) return null;
    if (!Number.isFinite(time) || time < 0) return null;
    const cues=mouthTrack.cues;let lo=0,hi=cues.length;
    while(lo<hi){const mid=(lo+hi)>>1;if(cues[mid].end<=time)lo=mid+1;else hi=mid;}
    const cue=cues[lo]?.start<=time?cues[lo]:null;
    return {viseme:cue ? cue.viseme : 'REST',source:'timed-cues'};
  }
  function animationPacket() {
    const sampledAtMs=Date.now(),time=zoeAudio.currentTime,snapshot=animationSnapshot(time),rate=zoeAudio.playbackRate;
    const usable=snapshot&&Number.isFinite(rate)&&rate>=.25&&rate<=4;
    let delivery=null;
    if(usable){
      const end=time+.2*rate,cues=mouthTrack.cues;
      let lo=0,hi=cues.length;
      while(lo<hi){const mid=(lo+hi)>>1;if(cues[mid].end<=time)lo=mid+1;else hi=mid;}
      const window=[];let through=end;
      for(let i=lo;i<cues.length&&cues[i].start<end;i++){
        if(window.length===16){through=cues[i].start;break;}
        window.push({...cues[i]});
      }
      delivery={sampledAtMs,rate,through,cues:window};
    }
    return {viseme:usable?snapshot.viseme:null,source:usable?snapshot.source:null,
      timing:{generation,sequence:++animationSequence,audioTime:usable?time:null,delivery}};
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
    const epoch = ++primeEpoch;
    primeInFlight = true;
    zoeAudio.onplay = null;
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
      if (epoch !== primeEpoch) return;
      audioPrimed = true;
      primeInFlight = false;
      zoeAudio.pause();
      zoeAudio.currentTime = 0;
      zoeAudio.volume = 1;
      detachPrimeListeners();
      dispatch('zoevoice:audio-primed');
    }).catch(() => {
      if (epoch !== primeEpoch) return;
      primeInFlight = false;
      audioPrimed = false;
    });
  }

  document.addEventListener('pointerdown', primeAudio, true);
  document.addEventListener('touchend', primeAudio, true);
  document.addEventListener('keydown', primeAudio, true);

  let healthSequence = 0;
  async function refreshHealth(force = false) {
    const now = Date.now();
    if (!force && now - health.checkedAt < 30000) return health;
    const sequence = ++healthSequence;
    const token = generation;
    let candidate;
    try {
      const response = await fetch('/api/voice/health', { cache: 'no-store' });
      let payload = {};
      try { payload = await response.json(); } catch (_error) {}
      candidate = { checkedAt: now, ready: response.ok && payload?.ok === true, payload };
    } catch (_error) {
      candidate = { checkedAt: now, ready: false, payload: null };
    }
    if (sequence !== healthSequence || token !== generation) return health;
    health = candidate;
    if (!activeAudio && fallbackToken !== token) {
      setMode(health.ready ? 'zoevoicegen' : 'browser_tts', {
        backend: health.payload?.backend || null,
        engine: health.payload?.engine || null,
      });
    }
    return health;
  }

  function clearPlayback() {
    primeEpoch++;
    primeInFlight = false;
    mouthTrack = null;
    activeAudio = null;
    zoeAudio.onplay = zoeAudio.onended = zoeAudio.onerror = null;
    zoeAudio.pause();
    try { zoeAudio.currentTime = 0; } catch (_) {}
  }
  function browserFallback(utterance, token) {
    if (token !== generation || fallbackToken === token) return;
    fallbackToken = token;
    clearPlayback();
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
      if (token !== generation) return;
      healthSequence++;
      health.checkedAt = 0;
      health.ready = false;
      browserFallback(utterance, token);
      return;
    }

    if (token !== generation) return;
    if (!response.ok || !payload.ok || !payload.audio_url) {
      healthSequence++;
      health.checkedAt = 0;
      health.ready = false;
      browserFallback(utterance, token);
      return;
    }

    clearPlayback();
    zoeAudio.onplay = null;
    zoeAudio.onended = null;
    zoeAudio.onerror = null;
    zoeAudio.src = payload.audio_url;
    zoeAudio.preload = 'auto';
    zoeAudio.volume = Number.isFinite(utterance.volume) ? utterance.volume : 1;
    try { zoeAudio.load(); } catch (_error) {}
    activeAudio = zoeAudio;
    mouthTrack = validatedTrack(payload.viseme_cues, token);

    let started = false;
    const finish = (kind) => {
      if (token !== generation) return;
      generation += 1;
      clearPlayback();
      if (kind === 'end') {
        if (typeof utterance.onend === 'function') utterance.onend();
        dispatch('zoevoice:end', { artifact_id: payload.artifact_id });
      } else if (typeof utterance.onerror === 'function') {
        utterance.onerror();
      }
    };

    zoeAudio.onplay = () => {
      if (token !== generation || started) return;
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
      });
    };
    zoeAudio.onended = () => finish('end');
    zoeAudio.onerror = () => {
      if (token !== generation || fallbackToken === token) return;
      if (!started) {
        activeAudio = null;
        healthSequence++;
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
      if (token !== generation || fallbackToken === token) return;
      if (!started) {
        activeAudio = null;
        browserFallback(utterance, token);
      }
    }
  }

  synth.cancel = () => {
    generation += 1;
    clearPlayback();
    originalCancel();
    dispatch('zoevoice:cancel');
  };

  synth.speak = (utterance) => {
    if (!utterance || typeof utterance.text !== 'string' || !utterance.text.trim()) {
      originalSpeak(utterance);
      return;
    }
    const token = ++generation;
    clearPlayback();
    originalCancel();
    serverSpeak(utterance, token).catch(() => browserFallback(utterance, token));
  };

  window.ZoeVoiceOutput = {
    available: true,
    mode: 'checking',
    serverReady: false,
    audioPrimed: () => audioPrimed,
    primeAudio,
    refreshHealth,
    animationSnapshot,
    animationPacket,
    cancel: () => synth.cancel(),
  };

  refreshHealth(true).catch(() => setMode('browser_tts'));
})();
