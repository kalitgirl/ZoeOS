(() => {
  'use strict';

  const synth = window.speechSynthesis;
  if (!synth || typeof synth.speak !== 'function') {
    window.ZoeVoiceOutput = {available:false, mode:'silent-no-browser-speech-api', serverReady:false};
    return;
  }

  const originalSpeak = synth.speak.bind(synth);
  const originalCancel = synth.cancel.bind(synth);
  const silentWav = 'data:audio/wav;base64,UklGRsQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YaAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
  const primer = new Audio();
  primer.playsInline = true;
  let active = null, audioPrimed = false, primeInFlight = false;
  let health = {checkedAt:0, ready:false, payload:null};
  let healthRevision = 0;

  function dispatch(name, detail = {}) {
    window.dispatchEvent(new CustomEvent(name, {detail}));
  }
  function setMode(mode, detail = {}) {
    window.ZoeVoiceOutput.mode = mode;
    window.ZoeVoiceOutput.serverReady = mode === 'zoevoicegen';
    dispatch('zoevoice:mode', {mode, ...detail});
  }
  function detachPrimeListeners() {
    for (const event of ['pointerdown','keydown','touchend'])
      document.removeEventListener(event,primeAudio,true);
  }
  async function primeAudio() {
    if (audioPrimed || primeInFlight || active) return;
    primeInFlight = true;
    try {
      primer.src = silentWav; primer.volume = 0;
      await primer.play();
      audioPrimed = true;
      detachPrimeListeners();
      dispatch('zoevoice:audio-primed');
    } catch (_) { audioPrimed = false; }
    finally {
      primer.pause();
      try { primer.currentTime = 0; } catch (_) {}
      primeInFlight = false;
    }
  }
  for (const event of ['pointerdown','keydown','touchend'])
    document.addEventListener(event,primeAudio,true);

  async function refreshHealth(force = false) {
    const now = Date.now();
    if (!force && now - health.checkedAt < 30000) return health;
    const revision = ++healthRevision;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    let result;
    try {
      const response = await fetch('/api/voice/health',{cache:'no-store',signal:controller.signal});
      const payload = await response.json();
      result = {checkedAt:now,ready:response.ok && payload.ok === true,payload};
    } catch (_) { result = {checkedAt:now,ready:false,payload:null}; }
    finally { clearTimeout(timeout); }
    if (revision === healthRevision) {
      health = result;
      if (!active) setMode(health.ready?'zoevoicegen':'browser_tts',
        {backend:health.payload?.backend||null,engine:health.payload?.engine||null});
    }
    return result;
  }

  const current = job => active === job && !job.done;
  function mouthEnvelope(value) {
    if (!value || value.version !== 1 || value.kind !== 'rms_mouth_open' || value.frame_ms !== 40 ||
        !Number.isFinite(value.duration_ms) || value.duration_ms <= 0 || value.duration_ms > 60000 ||
        !Array.isArray(value.levels) || value.levels.length !== Math.ceil(value.duration_ms / 40) ||
        !value.levels.every(x => Number.isFinite(x) && x >= 0 && x <= 1)) return null;
    return {duration: value.duration_ms, levels: value.levels.slice()};
  }
  function stopMouth(job) {
    clearTimeout(job.mouthTimer); job.mouthTimer = null;
    job.mouthRevision += 1;
    if (!job.mouthActive) return;
    job.mouthActive = false;
    dispatch('zoevoice:mouth', {artifact_id:job.payload.artifact_id, opening:0, active:false});
  }
  function startMouth(job) {
    if (!current(job) || !job.started || !job.mouth || !job.audio || job.mouthActive) return;
    const audio = job.audio, envelope = job.mouth;
    if (!Number.isFinite(audio.duration) || Math.abs(audio.duration * 1000 - envelope.duration) > 40) return;
    const revision = ++job.mouthRevision;
    const tick = () => {
      if (!current(job) || revision !== job.mouthRevision || job.audio !== audio) return;
      if (audio.paused || audio.seeking || audio.ended || audio.readyState < 3 ||
          !Number.isFinite(audio.currentTime) || audio.currentTime < 0 || audio.currentTime * 1000 >= envelope.duration) {
        stopMouth(job); return;
      }
      const ms = audio.currentTime * 1000;
      const position = Math.max(0, Math.min(envelope.levels.length - 1, ms / 40 - .5));
      const left = Math.floor(position), right = Math.min(left + 1, envelope.levels.length - 1);
      const fraction = position - left;
      const opening = (envelope.levels[left] * (1 - fraction) + envelope.levels[right] * fraction) *
        Math.min(1, (envelope.duration - ms) / 20);
      job.mouthActive = true;
      dispatch('zoevoice:mouth', {artifact_id:job.payload.artifact_id, opening, active:true});
      if (current(job) && revision === job.mouthRevision) job.mouthTimer = setTimeout(tick, 33);
    };
    tick();
  }
  function detachAudio(job) {
    stopMouth(job);
    if (!job.audio) return;
    const audio = job.audio; job.audio = null;
    audio.onplaying = audio.onended = audio.onerror = null;
    audio.onpause = audio.onwaiting = audio.onseeking = null;
    audio.pause();
    audio.removeAttribute('src');
    try { audio.load(); } catch (_) {}
  }
  function cleanup(job) {
    clearTimeout(job.timer);
    job.controller.abort();
    detachAudio(job);
    // Keep the guarded native callbacks installed: cancellation may emit a
    // delayed end/error event, which must never reach the superseded job.
  }
  function retire() {
    const job = active;
    active = null;
    if (job) { job.done = true; cleanup(job); }
    originalCancel();
  }
  function finish(job, kind, event, stopNative = false) {
    if (!current(job)) return;
    job.done = true; active = null; cleanup(job);
    if (stopNative) originalCancel();
    if (kind === 'end' && job.phase === 'server')
      dispatch('zoevoice:end',{artifact_id:job.payload.artifact_id});
    if (kind === 'error')
      dispatch('zoevoice:error',{reason:'playback_failed'});
    const callback = job.handlers[kind];
    if (typeof callback === 'function') callback.call(job.utterance,event);
  }
  function watchdog(job, ms, callback) {
    clearTimeout(job.timer);
    job.timer = setTimeout(() => { if (current(job)) callback(); },ms);
  }
  function playbackBudget(job) {
    return Math.max(15000,Math.min(300000,job.utterance.text.length*130+15000));
  }
  function markStarted(job, event) {
    if (!current(job) || job.started) return;
    job.started = true;
    watchdog(job,playbackBudget(job),() => finish(job,'error',undefined,job.phase==='browser'));
    if (job.phase === 'server') {
      const p = job.payload;
      setMode('zoevoicegen',{backend:p.backend,engine:p.engine,model:p.model});
      dispatch('zoevoice:start',{artifact_id:p.artifact_id,backend:p.backend,engine:p.engine,
        model:p.model,provenance_url:p.provenance_url});
    }
    if (current(job) && typeof job.handlers.start === 'function') job.handlers.start.call(job.utterance,event);
  }
  function browserFallback(job, reason) {
    if (!current(job) || job.phase === 'browser' || job.started) return;
    if (job.serverOnly) { finish(job,'error'); return; }
    clearTimeout(job.timer); job.controller.abort(); detachAudio(job);
    job.phase = 'browser';
    setMode('browser_tts',{reason});
    if (!current(job)) return;
    const utterance = job.utterance;
    utterance.onstart = event => markStarted(job,event);
    utterance.onend = event => finish(job,job.started?'end':'error',event);
    utterance.onerror = event => finish(job,'error',event);
    watchdog(job,15000,() => finish(job,'error',undefined,true));
    try { originalSpeak(utterance); } catch (_) { finish(job,'error',undefined,true); }
  }
  async function serverSpeak(job) {
    watchdog(job,45000,() => browserFallback(job,'server_timeout'));
    const status = await refreshHealth(false);
    if (!current(job) || job.phase !== 'pending') return;
    if (!status.ready) { browserFallback(job,'zoevoicegen_not_ready'); return; }
    const response = await fetch('/api/voice/tts',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text:job.utterance.text,mode:'native_tts', ...(job.requestMouth ? {mouth_envelope:true} : {})}),
      signal:job.controller.signal
    });
    const payload = await response.json();
    if (!current(job) || job.phase !== 'pending') return;
    if (!response.ok || !payload.ok || typeof payload.audio_url !== 'string' ||
        !/^\/api\/voice\/audio\?artifact_id=[a-zA-Z0-9_-]+$/.test(payload.audio_url)) {
      health.checkedAt = 0;
      browserFallback(job,'invalid_server_audio'); return;
    }
    job.phase = 'server'; job.payload = payload;
    job.mouth = job.requestMouth && payload.audio_url === '/api/voice/audio?artifact_id=' + payload.artifact_id
      ? mouthEnvelope(payload.mouth_envelope) : null;
    // Separate from the primer so a late autoplay promise cannot pause this reply.
    const audio = new Audio(); job.audio = audio;
    audio.playsInline = true; audio.preload = 'auto';
    audio.volume = Number.isFinite(job.utterance.volume)?job.utterance.volume:1;
    audio.onplaying = () => {
      if (!current(job) || job.phase !== 'server') return;
      markStarted(job); startMouth(job);
    };
    audio.onpause = audio.onwaiting = audio.onseeking = () => { if (current(job)) stopMouth(job); };
    audio.onended = () => {
      if (!current(job) || job.phase!=='server') return;
      if (job.started) finish(job,'end');
      else browserFallback(job,'empty_server_audio');
    };
    const failure = () => {
      if (!current(job) || job.phase!=='server') return;
      if (job.started) finish(job,'error');
      else browserFallback(job,'audio_start_failed');
    };
    audio.onerror = failure;
    watchdog(job,15000,failure);
    audio.src = payload.audio_url;
    try { await audio.play(); } catch (_) { failure(); }
  }

  synth.cancel = () => { retire(); dispatch('zoevoice:cancel'); };
  function speak(utterance, serverOnly = false, requestMouth = false) {
    if (!utterance || typeof utterance.text !== 'string' || !utterance.text.trim()) {
      if (serverOnly) throw new TypeError('server_voice_text_required');
      originalSpeak(utterance); return;
    }
    retire();
    const job = {utterance,controller:new AbortController(),phase:'pending',done:false,
      started:false,timer:null,audio:null,payload:null,serverOnly,requestMouth,
      mouth:null,mouthTimer:null,mouthRevision:0,mouthActive:false,
      handlers:{start:utterance.onstart,end:utterance.onend,error:utterance.onerror}};
    active = job;
    serverSpeak(job).catch(() => browserFallback(job,'server_request_failed'));
  }
  // RC113: ordinary conversation requests envelopes only for the opted-in,
  // available registered face. Native browser fallback remains unchanged.
  synth.speak = utterance => {
    let requestMouth=false;
    try {
      const status=window.ZoeV510RegisteredFace?.status();
      requestMouth=status?.available===true&&status?.enabled===true;
    } catch (_) {}
    return speak(utterance,false,requestMouth);
  };

  window.ZoeVoiceOutput = {available:true,mode:'checking',serverReady:false,
    audioPrimed:()=>audioPrimed,primeAudio,refreshHealth,cancel:()=>synth.cancel(),
    speakServerOnly:(utterance,options)=>speak(utterance,true,options?.mouthEnvelope===true)};
  refreshHealth(true).catch(() => {});
})();
