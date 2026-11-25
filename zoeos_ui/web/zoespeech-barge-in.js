/* Experimental local acoustic barge-in. No recording, upload or speech decoding. */
(function(root) {
  'use strict';
  class Detector {
    constructor(rate) {
      if (!Number.isFinite(rate) || rate < 8000 || rate > 192000) throw Error('invalid_sample_rate');
      this.rate = rate; this.calibration = 0; this.noise = 0; this.run = 0; this.fired = false;
    }
    push(samples) {
      if (this.fired || !samples.length) return false;
      let sum = 0, squares = 0;
      for (const raw of samples) {
        const x = Number.isFinite(raw) ? raw : 0;
        sum += x; squares += x*x;
      }
      const mean = sum / samples.length;
      const rms = Math.sqrt(Math.max(0, squares / samples.length - mean*mean));
      // Ignore initial playback transients; calibrate against residual echo/noise.
      if (this.calibration < this.rate * .65) {
        this.noise = Math.max(this.noise, rms);
        this.calibration += samples.length;
        return false;
      }
      const threshold = Math.max(.035, this.noise * 3);
      if (rms >= threshold) this.run += samples.length;
      else {
        this.run = 0;
        this.noise = .995 * this.noise + .005 * rms;
      }
      if (this.run < this.rate * .35) return false;
      this.fired = true;
      return true;
    }
  }

  async function start({signal, onInterrupt, onFailure}) {
    const Audio = root.AudioContext || root.webkitAudioContext;
    if (!Audio || !root.AudioWorkletNode || !navigator.mediaDevices?.getUserMedia) throw Error('barge_in_unavailable');
    let stream, ctx, node, source, mute, timer, track, stopped = false;
    // Independent best-effort cleanup: one failing browser operation must not
    // prevent the remaining microphone tracks from being stopped.
    function attempt(fn) { try { fn(); } catch (_) {} }
    function release() {
      clearTimeout(timer); timer = null;
      const oldTrack = track; track = null;
      if (oldTrack) attempt(() => oldTrack.removeEventListener('ended', failed));
      const oldStream = stream; stream = null;
      if (oldStream) attempt(() => oldStream.getTracks().forEach(t => attempt(() => t.stop())));
      const oldNode = node; node = null;
      if (oldNode) {
        attempt(() => { oldNode.port.onmessage = null; oldNode.onprocessorerror = null; });
        attempt(() => oldNode.disconnect());
      }
      const oldSource = source; source = null;
      if (oldSource) attempt(() => oldSource.disconnect());
      const oldMute = mute; mute = null;
      if (oldMute) attempt(() => oldMute.disconnect());
      const oldCtx = ctx; ctx = null;
      if (oldCtx && oldCtx.state !== 'closed') attempt(() => Promise.resolve(oldCtx.close()).catch(() => {}));
    }
    function stop() {
      const wasActive = !stopped;
      stopped = true;
      signal?.removeEventListener('abort', stop);
      release();
      return wasActive;
    }
    function failed() {
      if (stop()) onFailure('Acoustic interruption unavailable. Use the microphone button.');
    }
    function check() {
      if (stopped || signal?.aborted) throw Error('cancelled');
    }
    try {
      check();
      signal?.addEventListener('abort', stop, {once:true});
      // A permission prompt cannot be forcibly dismissed. Stop immediately on
      // expiry, then dispose any stream returned after the cancelled startup.
      timer = setTimeout(failed, 15000);
      ctx = new Audio(); await ctx.resume(); check();
      stream = await navigator.mediaDevices.getUserMedia({audio:{
        channelCount:1, echoCancellation:{exact:true}, noiseSuppression:true, autoGainControl:false
      }});
      check();
      const tracks = stream.getAudioTracks();
      if (tracks.length !== 1 || tracks[0].getSettings().echoCancellation !== true) throw Error('echo_cancellation_not_confirmed');
      track = tracks[0];
      await ctx.audioWorklet.addModule('/web/zoespeech-capture.js'); check();
      const detector = new Detector(ctx.sampleRate);
      source = ctx.createMediaStreamSource(stream);
      node = new AudioWorkletNode(ctx, 'zoespeech-capture');
      mute = ctx.createGain(); mute.gain.value = 0;
      node.port.onmessage = event => {
        if (stopped || !event.data.samples) return;
        if (detector.push(event.data.samples) && stop()) onInterrupt();
      };
      node.onprocessorerror = failed;
      track.addEventListener('ended', failed);
      source.connect(node); node.connect(mute); mute.connect(ctx.destination);
      clearTimeout(timer);
      // Long replies remain interruptible by button after monitor expiry.
      timer = setTimeout(stop, 60000);
      return {stop};
    } catch (error) {
      stop();
      throw error;
    }
  }
  const api = {Detector, start};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechBargeIn = api;
})(typeof window !== 'undefined' ? window : globalThis);
