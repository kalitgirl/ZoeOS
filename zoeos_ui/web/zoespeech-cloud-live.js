/* Live cloud capture: bounded PCM queue, provisional captions, final-only draft. */
(function(root) {
  'use strict';
  const RATE = 24000, BATCH = 6000, MAX = RATE * 60;
  // Stateful area resampling preserves sample count across AudioWorklet blocks.
  class Resampler {
    constructor(rate) {
      if (!Number.isFinite(rate) || rate < RATE || rate > 192000) throw Error('unsupported_sample_rate');
      this.ratio = rate / RATE; this.left = this.ratio; this.sum = 0;
    }
    push(samples) {
      const out = [];
      for (const raw of samples) {
        const value = Number.isFinite(raw) ? Math.max(-1, Math.min(1, raw)) : 0;
        let remaining = 1;
        while (remaining > 1e-9) {
          const take = Math.min(remaining, this.left);
          this.sum += value * take; this.left -= take; remaining -= take;
          if (this.left < 1e-9) {
            const x = this.sum / this.ratio;
            out.push(Math.round(x * (x < 0 ? 32768 : 32767)));
            this.left = this.ratio; this.sum = 0;
          }
        }
      }
      return out;
    }
  }
  function pcm(samples) {
    const buffer = new ArrayBuffer(samples.length * 2), view = new DataView(buffer);
    samples.forEach((value, i) => view.setInt16(i * 2, value, true));
    return buffer;
  }
  async function start({onPartial, onFinal, onStatus, onEnd, signal}) {
    const Audio = root.AudioContext || root.webkitAudioContext;
    if (!Audio || !root.AudioWorkletNode || !navigator.mediaDevices?.getUserMedia) throw Error('live_capture_unavailable');
    let ctx, stream, node, source, mute, timer, drain, id, ended = false;
    let stopping = false, captureDone = false, busy = false, seq = 0, total = 0;
    let pending = [], queue = [], seenVoice = false, silence = 0, resampler;
    const controller = new AbortController();
    function release() {
      clearTimeout(timer); clearTimeout(drain);
      if (stream) stream.getTracks().forEach(t => t.stop());
      if (node) { node.port.onmessage = null; node.disconnect(); }
      if (source) source.disconnect();
      if (mute) mute.disconnect();
      if (ctx && ctx.state !== 'closed') ctx.close().catch(() => {});
    }
    async function call(action, body, sequence) {
      const headers = {};
      if (id) headers['X-ZoeSpeech-Session'] = id;
      if (body) { headers['Content-Type'] = 'application/octet-stream'; headers['X-ZoeSpeech-Sequence'] = String(sequence); }
      const timeout = new AbortController();
      const abort = () => timeout.abort();
      controller.signal.addEventListener('abort', abort, {once:true});
      if (controller.signal.aborted) abort();
      const deadline = setTimeout(abort, 15000);
      try {
        const response = await fetch('/api/voice/live/cloud/' + action, {
          method:'POST', credentials:'same-origin', headers, body, signal:timeout.signal
        });
        const result = await response.json();
        if (!response.ok || !result.ok) throw Error(result.error || 'live_request_failed');
        return result;
      } finally {
        clearTimeout(deadline); controller.signal.removeEventListener('abort', abort);
      }
    }
    function cancelRemote() {
      if (id) fetch('/api/voice/live/cloud/cancel', {method:'POST', credentials:'same-origin',
        headers:{'X-ZoeSpeech-Session':id}, keepalive:true}).catch(() => {});
    }
    function finish(message) {
      if (ended) return;
      ended = true; controller.abort(); queue = []; pending = [];
      signal?.removeEventListener('abort', cancelled);
      release(); cancelRemote(); onEnd(message);
    }
    function cancelled() { finish('Live transcription cancelled.'); }
    async function pump() {
      if (busy || ended) return;
      busy = true;
      try {
        while (queue.length && !ended) {
          const result = await call('append', queue.shift(), seq);
          if (result.next_sequence !== ++seq) throw Error('live_sequence_mismatch');
          if (!ended && result.text) onPartial(result.text);
        }
        if (!captureDone || ended) return;
        if (!seenVoice || total < RATE / 10) { finish('No speech detected.'); return; }
        let result = await call('commit');
        const deadline = Date.now() + 25000;
        while (!result.final && !ended && Date.now() < deadline) {
          if (result.text) onPartial(result.text);
          await new Promise(resolve => setTimeout(resolve, 200));
          if (!ended) result = await call('status');
        }
        if (ended) return;
        if (!result.final) throw Error('live_final_timeout');
        if (result.text) onFinal(result.text);
        finish(result.text ? 'Live transcription ready. Review and send.' : 'No speech recognised.');
      } catch (error) {
        if (!ended) finish('Live cloud stopped: ' + error.message + '. Unconfirmed text was not sent.');
      } finally {
        busy = false;
        if (!ended && queue.length) pump();
      }
    }
    function enqueue(samples) {
      if (queue.length >= 8) { finish('Live connection cannot keep up. Recording stopped.'); return; }
      queue.push(pcm(samples)); pump();
    }
    function consume(raw) {
      const samples = resampler.push(raw).slice(0, MAX - total);
      if (!samples.length) return;
      total += samples.length;
      let energy = 0;
      for (const x of samples) { pending.push(x); energy += (x / 32768) ** 2; }
      if (energy / samples.length >= 0.000064) { seenVoice = true; silence = 0; }
      else silence += samples.length;
      while (!ended && pending.length >= BATCH) enqueue(pending.splice(0, BATCH));
      if (!stopping && (total >= MAX || (seenVoice && silence >= RATE * 1.2))) stop();
    }
    function stop() {
      if (ended || stopping) return;
      stopping = true; clearTimeout(timer);
      onStatus('Finalising live transcription…');
      if (stream) stream.getTracks().forEach(t => t.stop());
      node.port.postMessage('stop');
      drain = setTimeout(() => finish('Microphone final audio could not be confirmed.'), 1500);
    }
    try {
      if (signal?.aborted) throw Error('cancelled');
      signal?.addEventListener('abort', cancelled, {once:true});
      ctx = new Audio(); await ctx.resume();
      if (ended) throw Error('cancelled');
      stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1, echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
      if (ended) throw Error('cancelled');
      await ctx.audioWorklet.addModule('/web/zoespeech-capture.js');
      resampler = new Resampler(ctx.sampleRate);
      const response = await call('start'); id = response.session_id;
      if (ended) { cancelRemote(); throw Error('cancelled'); }
      if (response.rate !== RATE || typeof id !== 'string') throw Error('live_session_contract');
      source = ctx.createMediaStreamSource(stream);
      node = new AudioWorkletNode(ctx, 'zoespeech-capture');
      mute = ctx.createGain(); mute.gain.value = 0;
      node.port.onmessage = event => {
        if (ended || captureDone) return;
        if (event.data.samples) consume(event.data.samples);
        if (event.data.done && !ended) {
          if (pending.length) enqueue(pending.splice(0));
          captureDone = true; release(); pump();
        }
      };
      node.onprocessorerror = () => finish('Live microphone processor failed.');
      stream.getTracks().forEach(t => t.addEventListener('ended', () => {
        if (!stopping && !ended) finish('Microphone disconnected.');
      }));
      source.connect(node); node.connect(mute); mute.connect(ctx.destination);
      timer = setTimeout(stop, 60000);
      onStatus('ZoeSpeech Live Cloud is listening. Pause speaking or tap to finish.');
      return {stop, cancel:cancelled};
    } catch (error) {
      release(); cancelRemote(); signal?.removeEventListener('abort', cancelled);
      throw error;
    }
  }
  const api = {start, Resampler, pcm};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechCloudLive = api;
})(typeof window !== 'undefined' ? window : globalThis);
