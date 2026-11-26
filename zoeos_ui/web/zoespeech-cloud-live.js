/* Genuine cloud live transcription via owner-authorized WebSocket relay. */
(function (root) {
  'use strict';
  function pcmEncoder(rate, emit) {
    if (!Number.isFinite(rate) || rate < 24000 || rate > 192000) throw new Error('unsupported_sample_rate');
    const ratio = rate / 24000;
    let left = ratio, sum = 0, used = 0;
    const packet = new Int16Array(12000);
    function flush() {
      if (!used) return;
      const bytes = new Uint8Array(used * 2);
      const view = new DataView(bytes.buffer);
      for (let i = 0; i < used; i++) view.setInt16(i * 2, packet[i], true);
      let binary = '';
      for (const byte of bytes) binary += String.fromCharCode(byte);
      emit(btoa(binary)); used = 0;
    }
    return {
      push(samples) {
        for (const raw of samples) {
          const x = Number.isFinite(raw) ? Math.max(-1, Math.min(1, raw)) : 0;
          let remaining = 1;
          while (remaining > 1e-9) {
            const take = Math.min(remaining, left);
            sum += x * take; left -= take; remaining -= take;
            if (left < 1e-9) {
              const v = Math.max(-1, Math.min(1, sum / ratio));
              packet[used++] = v < 0 ? v * 32768 : v * 32767;
              left = ratio; sum = 0;
              if (used === packet.length) flush();
            }
          }
        }
      }, flush
    };
  }

  const {EndpointDetector} = typeof module !== 'undefined' && module.exports
    ? require('./zoespeech-endpoint.js') : root.ZoeSpeechEndpoint;

  async function start({onText, onStatus, onEnd, signal, profile = null}) {
    const Audio = root.AudioContext || root.webkitAudioContext;
    if (!Audio || !root.AudioWorkletNode || !navigator.mediaDevices?.getUserMedia) {
      throw new Error('Cloud live microphone capture is unavailable.');
    }
    let ctx, stream, node, source, mute, sid, timer, drainTimer, interval;
    let ended = false, stopping = false, captureDone = false, committed = false;
    let busy = false, seq = 0, queue = [], encoder, latestPartial = '';
    let finalDeadline = 0, endpoint;
    const requests = new Set();
    async function request(action, data = {}, keepalive = false) {
      const controller = new AbortController();
      if (action !== 'cancel') requests.add(controller);
      const timeout = setTimeout(() => controller.abort(), 15000);
      try {
        const response = await fetch('/api/voice/live/cloud/' + action, {
          method: 'POST', credentials: 'same-origin', keepalive,
          headers: {'Content-Type': 'application/json'}, signal: controller.signal,
          body: JSON.stringify({...data, ...(sid ? {session_id: sid} : {})})
        });
        const value = await response.json();
        if (!response.ok || !value.ok) throw new Error(value.error || 'cloud_live_failed');
        return value;
      } finally { clearTimeout(timeout); requests.delete(controller); }
    }
    function release() {
      clearTimeout(timer); clearTimeout(drainTimer);
      if (stream) stream.getTracks().forEach(track => track.stop());
      if (source) source.disconnect();
      if (node) { node.port.onmessage = null; node.disconnect(); }
      if (mute) mute.disconnect();
      if (ctx && ctx.state !== 'closed') ctx.close().catch(() => {});
    }
    function finish(message, shouldCancel = true) {
      if (ended) return;
      ended = true; queue = []; clearInterval(interval);
      signal?.removeEventListener('abort', cancel);
      for (const request of requests) request.abort();
      release();
      if (shouldCancel && sid) request('cancel', {}, true).catch(() => {});
      onEnd(message, {complete: !shouldCancel});
    }
    function cancel() { finish('Cloud live transcription cancelled.'); }
    function report(snapshot) {
      if (ended) return;
      if (snapshot.error) throw new Error(snapshot.error);
      if (snapshot.final !== null && snapshot.final !== undefined) {
        if (!captureDone || !committed || queue.length || typeof snapshot.final !== 'string')
          throw new Error('unexpected_cloud_final');
        onText(snapshot.final.trim(), {sequence:0, final:true});
        finish('Cloud live transcription finished. Review the ChatBox before sending.', false);
      } else if (snapshot.closed) {
        throw new Error('cloud_live_disconnected');
      } else if (snapshot.partial && snapshot.partial !== latestPartial) {
        latestPartial = snapshot.partial;
        onStatus('Live transcript: ' + latestPartial);
      }
    }
    async function pump() {
      if (busy || ended) return;
      busy = true;
      try {
        if (queue.length) {
          report(await request('append', {audio: queue.shift(), sequence: seq++}));
        } else if (captureDone && !committed) {
          committed = true; finalDeadline = Date.now() + 20000;
          report(await request('commit'));
        } else {
          if (committed && Date.now() > finalDeadline) throw new Error('cloud_final_timeout');
          report(await request('poll'));
        }
      } catch (error) {
        finish('Cloud live stopped: ' + error.message + '. No unconfirmed text was submitted.');
      } finally {
        busy = false;
        if (!ended && (queue.length || (captureDone && !committed))) pump();
      }
    }
    function enqueue(audio) {
      if (ended) return;
      if (queue.length >= 8) {
        finish('Cloud connection cannot keep up. Capture stopped.');
        return;
      }
      queue.push(audio); pump();
    }
    function stop() {
      if (ended || stopping) return;
      stopping = true; clearTimeout(timer);
      onStatus('Finishing cloud live transcription…');
      if (stream) stream.getTracks().forEach(track => track.stop());
      node.port.postMessage('stop');
      drainTimer = setTimeout(() => {
        if (!captureDone) finish('Microphone final audio could not be confirmed.');
      }, 1000);
    }
    try {
      if (signal?.aborted) throw new Error('cancelled');
      signal?.addEventListener('abort', cancel, {once: true});
      ctx = new Audio();
      await ctx.resume();
      if (ended) throw new Error('cancelled');
      stream = await navigator.mediaDevices.getUserMedia({audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true
      }});
      if (ended) { release(); throw new Error('cancelled'); }
      await ctx.audioWorklet.addModule('/web/zoespeech-capture.js');
      if (ended) throw new Error('cancelled');
      const first = await request('start');
      sid = first.session_id;
      if (ended) { request('cancel', {}, true).catch(() => {}); throw new Error('cancelled'); }
      let state = first;
      const until = Date.now() + 15000;
      while (!state.ready && !state.error && !state.closed && Date.now() < until) {
        await new Promise(resolve => setTimeout(resolve, 250));
        state = await request('poll');
      }
      if (!state.ready || state.error || state.closed) throw new Error(state.error || 'cloud_live_session_not_ready');
      if (ended) throw new Error('cancelled');
      encoder = pcmEncoder(ctx.sampleRate, enqueue);
      endpoint = new EndpointDetector(ctx.sampleRate, {adaptive:true, profile});
      source = ctx.createMediaStreamSource(stream);
      node = new AudioWorkletNode(ctx, 'zoespeech-capture');
      mute = ctx.createGain(); mute.gain.value = 0;
      node.port.onmessage = event => {
        if (ended || captureDone) return;
        if (event.data.samples) {
          encoder.push(event.data.samples);
          if (!ended && !stopping && endpoint.push(event.data.samples)) stop();
        }
        if (event.data.done) {
          captureDone = true; encoder.flush(); release(); pump();
        }
      };
      node.onprocessorerror = () => finish('Cloud live microphone processor failed.');
      stream.getTracks().forEach(track => track.addEventListener('ended', () => {
        if (!stopping) finish('Microphone disconnected.');
      }));
      source.connect(node); node.connect(mute); mute.connect(ctx.destination);
      timer = setTimeout(stop, 58000);
      interval = setInterval(pump, 500);
      onStatus('GPT-Live-Transcribe is listening. Audio is sent to OpenAI. Pause speaking or tap to finish.');
      return {stop, cancel};
    } catch (error) {
      release();
      finish('Cloud live could not start: ' + error.message);
      throw error;
    }
  }
  const api = {start, pcmEncoder, EndpointDetector};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechCloudLive = api;
})(typeof window !== 'undefined' ? window : globalThis);
