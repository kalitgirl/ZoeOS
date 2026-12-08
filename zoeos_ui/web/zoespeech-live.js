/* ZoeSpeech Live v0.2: bounded, sequential local audio windows. */
(function (root) {
  'use strict';
  function wav(samples, rate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const word = (offset, text) => {
      for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
    };
    word(0, 'RIFF'); view.setUint32(4, buffer.byteLength - 8, true);
    word(8, 'WAVE'); word(12, 'fmt '); view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
    view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    word(36, 'data'); view.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) {
      const v = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(44 + i * 2, v < 0 ? v * 32768 : v * 32767, true);
    }
    return buffer;
  }

  class Windows {
    constructor(rate, emit) {
      this.rate = rate; this.emit = emit;
      this.buffer = new Float32Array(rate * 4);
      this.used = 0; this.energy = 0; this.silent = 0; this.voiced = 0;
    }
    push(samples) {
      for (let offset = 0; offset < samples.length;) {
        const count = Math.min(this.buffer.length - this.used, samples.length - offset);
        const slice = samples.subarray(offset, offset + count);
        let energy = 0;
        for (const x of slice) energy += x * x;
        this.energy += energy;
        if (energy / count >= 0.000064) { this.voiced += count; this.silent = 0; }
        else this.silent += count;
        this.buffer.set(slice, this.used);
        this.used += count; offset += count;
        if (this.used === this.buffer.length ||
            (this.used >= this.rate && this.silent >= this.rate * 0.6 && this.voiced >= this.rate * 0.15)) this.flush();
      }
    }
    flush() {
      if (this.used && this.voiced >= this.rate * 0.15 && this.energy / this.used >= 0.000004) {
        this.emit(wav(this.buffer.subarray(0, this.used), this.rate));
      }
      this.used = this.energy = this.silent = this.voiced = 0;
    }
  }

  async function start({onText, onStatus, onEnd, signal, autoEndpoint = false, profile = null, vocabularyContext = false}) {
    const Audio = root.AudioContext || root.webkitAudioContext;
    if (!Audio || !root.AudioWorkletNode || !navigator.mediaDevices?.getUserMedia) {
      throw new Error('Live microphone capture is unavailable in this browser.');
    }
    let ctx, stream, node, source, mute, timer, drainTimer;
    let stopping = false, ended = false, captureDone = false, busy = false;
    let controller = null, queue = [], endpoint = null;
    let sequence = 0;
    function attempt(cleanup) {
      try { cleanup(); } catch (_) { /* Continue releasing independent resources. */ }
    }
    function release() {
      clearTimeout(timer); clearTimeout(drainTimer);
      const oldStream = stream, oldSource = source, oldNode = node, oldMute = mute, oldCtx = ctx;
      stream = source = node = mute = ctx = null;
      if (oldStream) attempt(() => oldStream.getTracks().forEach(track => attempt(() => track.stop())));
      if (oldSource) attempt(() => oldSource.disconnect());
      if (oldNode) {
        oldNode.port.onmessage = null; oldNode.onprocessorerror = null;
        attempt(() => oldNode.disconnect());
      }
      if (oldMute) attempt(() => oldMute.disconnect());
      if (oldCtx && oldCtx.state !== 'closed') attempt(() => oldCtx.close().catch(() => {}));
    }
    function finish(message, complete = false) {
      if (ended) return;
      ended = true; queue = [];
      signal?.removeEventListener('abort', cancel);
      if (controller) controller.abort();
      release(); onEnd(message, {complete});
    }
    function cancel() { finish('Live transcription cancelled.'); }
    async function pump() {
      if (busy || ended) return;
      if (!queue.length) {
        if (captureDone) finish('Live transcription finished. Review your text before sending.', true);
        return;
      }
      busy = true; controller = new AbortController();
      const timeout = setTimeout(() => {
        finish('Local recognition timed out. Review text already received.');
      }, 90000);
      try {
        const response = await fetch('/api/voice/live/local', {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'audio/wav', ...(vocabularyContext === true ? {'X-ZoeSpeech-Context':'vocabulary'} : {})}, body: queue.shift(), signal: controller.signal
        });
        if (ended) return;
        const result = await response.json();
        if (ended) return;
        if (!response.ok || !result.ok || result.provider !== 'zoespeech_local') {
          throw new Error(result.error || 'local_transcription_failed');
        }
        if (typeof result.text !== 'string') throw new Error('invalid_local_transcript');
        if (!ended) {
          const metadata = {sequence: sequence++, final: false, prosody: result.prosody || null, vocabularyContext: result.vocabulary_context_used === true};
          onText(result.text, metadata); // Include empty recognised windows for integrity review.
        }
      } catch (error) {
        if (!ended) finish('Live transcription stopped: ' + error.message + '. Review text already received.');
      } finally {
        clearTimeout(timeout); busy = false; controller = null;
        if (!ended) pump();
      }
    }
    function enqueue(buffer) {
      if (ended) return;
      if (queue.length >= 3) {
        finish('Local recognition cannot keep up. Capture stopped; unprocessed audio discarded. Review text received.');
        return;
      }
      queue.push(buffer); pump();
    }
    let windows;
    function endCapture() {
      if (ended || captureDone) return;
      captureDone = true;
      windows.flush(); release(); pump();
    }
    function stop() {
      if (ended || stopping) return;
      stopping = true;
      clearTimeout(timer);
      onStatus('Finishing live transcription…');
      if (stream) stream.getTracks().forEach(track => track.stop());
      node.port.postMessage('stop');
      drainTimer = setTimeout(() => {
        if (!captureDone) finish('Microphone final audio could not be confirmed. Review text already received.');
      }, 1000);
    }
    try {
      if (signal?.aborted) throw new Error('cancelled');
      signal?.addEventListener('abort', cancel, {once: true});
      ctx = new Audio();
      await ctx.resume();
      if (ended) throw new Error('cancelled');
      stream = await navigator.mediaDevices.getUserMedia({audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true
      }});
      if (ended) { release(); throw new Error('cancelled'); }
      await ctx.audioWorklet.addModule('/web/zoespeech-capture.js');
      if (ended) throw new Error('cancelled');
      if (autoEndpoint && root.ZoeSpeechEndpoint?.EndpointDetector) endpoint = new root.ZoeSpeechEndpoint.EndpointDetector(ctx.sampleRate, {adaptive:true, profile});
      windows = new Windows(ctx.sampleRate, enqueue);
      source = ctx.createMediaStreamSource(stream);
      node = new AudioWorkletNode(ctx, 'zoespeech-capture');
      mute = ctx.createGain(); mute.gain.value = 0;
      node.port.onmessage = event => {
        if (ended || captureDone) return;
        if (event.data.samples) {
          windows.push(event.data.samples);
          if (!ended && !stopping && endpoint?.push(event.data.samples)) stop();
        }
        if (event.data.done) endCapture();
      };
      node.onprocessorerror = () => finish('Live microphone processor failed.');
      stream.getTracks().forEach(track => track.addEventListener('ended', () => {
        if (!stopping && !captureDone) finish('Microphone disconnected. Review text already received.');
      }));
      source.connect(node); node.connect(mute); mute.connect(ctx.destination);
      timer = setTimeout(stop, 60000);
      onStatus('ZoeSpeech Live is listening locally. Tap the microphone to stop.');
      return {stop, cancel};
    } catch (error) {
      release(); signal?.removeEventListener('abort', cancel); throw error;
    }
  }

  const api = {start, Windows, wav};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechLive = api;
})(typeof window !== 'undefined' ? window : globalThis);
