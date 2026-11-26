/* Shared, sample-clock endpoint detection for local and cloud recognition. */
(function(root) {
  'use strict';
  const TIMING = Object.freeze({quick: .9, balanced: 1.2, patient: 2.0});
  const SENSITIVITY = Object.freeze({sensitive: .000016, normal: .000064, noisy: .000256, adaptive: .000064});
  function listeningProfile(value) {
    const timing = value?.timing, sensitivity = value?.sensitivity;
    return {timing: typeof timing === 'string' && Object.hasOwn(TIMING,timing) ? timing : 'balanced',
      sensitivity: typeof sensitivity === 'string' && Object.hasOwn(SENSITIVITY,sensitivity) ? sensitivity : 'normal'};
  }
  class EndpointDetector {
    constructor(rate, {adaptive = false, profile = null} = {}) {
      if (!Number.isFinite(rate) || rate < 8000 || rate > 192000) throw new Error('invalid_sample_rate');
      this.rate = rate;
      this.adaptive = adaptive === true;
      this.profile = listeningProfile(profile);
      this.baseSeconds = TIMING[this.profile.timing];
      this.threshold = SENSITIVITY[this.profile.sensitivity];
      this.noiseFrames = [];
      this.noiseFrozen = this.profile.sensitivity !== 'adaptive';
      this.frame = Math.round(rate / 100);
      this.used = 0;
      this.energy = 0;
      this.voiced = 0;
      this.silent = 0;
      this.seenVoice = false;
      this.pauseCount = 0;
      this.pauseThreshold = Math.round(rate * this.baseSeconds);
      this.resumeVoice = 0;
      this.resumePause = 0;
      this.ended = false;
    }
    push(samples) {
      if (this.ended) return true;
      for (const x of samples) {
        this.energy += Number.isFinite(x) ? Math.min(1, x*x) : 0;
        if (++this.used < this.frame) continue;
        const energy = this.energy / this.frame;
        // Observe only initial sub-threshold frames; never learn from active speech.
        // No calibration delay, retained audio, or cross-turn noise history.
        if (!this.noiseFrozen) {
          if (energy >= SENSITIVITY.normal) this.noiseFrozen = true;
          else {
            this.noiseFrames.push(energy);
            if (this.noiseFrames.length === 50) {
              const sorted = this.noiseFrames.slice().sort((a,b)=>a-b);
              this.threshold = Math.min(SENSITIVITY.noisy, Math.max(SENSITIVITY.normal, 4*sorted[24]));
              this.noiseFrozen = true;
            }
          }
          if (this.noiseFrozen) this.noiseFrames = [];
        }
        const voice = energy >= this.threshold;
        this.used = this.energy = 0;
        if (voice) {
          // A brief click must not count as a resumed speaking turn.
          if (this.seenVoice && this.silent >= this.rate * .45)
            this.resumePause = this.silent;
          this.resumeVoice += this.frame;
          if (this.adaptive && this.resumePause && this.resumeVoice >= this.rate * .1) {
            this.pauseCount = Math.min(3, this.pauseCount + 1);
            this.pauseThreshold = Math.round(this.rate * Math.min(3.2, this.baseSeconds + .4 * this.pauseCount));
            this.resumePause = 0;
          }
          this.voiced += this.frame;
          this.silent = 0;
          if (this.voiced >= this.rate * .2) this.seenVoice = true;
        } else {
          this.silent += this.frame;
          this.resumeVoice = 0;
          this.resumePause = 0;
          if (!this.seenVoice && this.silent >= this.rate * .25) this.voiced = 0;
          if (this.seenVoice && this.silent >= this.pauseThreshold) {
            this.ended = true;
            return true;
          }
        }
      }
      return false;
    }
    snapshot() {
      return {seenVoice:this.seenVoice, ended:this.ended,
        pauseCount:this.pauseCount, silenceSeconds:this.silent/this.rate,
        endpointSeconds:this.pauseThreshold/this.rate};
    }
  }
  const api={EndpointDetector, listeningProfile};
  if (typeof module !== 'undefined' && module.exports) module.exports=api;
  else root.ZoeSpeechEndpoint=api;
})(typeof window !== 'undefined' ? window : globalThis);
