/* Shared, sample-clock endpoint detection for local and cloud recognition. */
(function(root) {
  'use strict';
  class EndpointDetector {
    constructor(rate, {adaptive = false} = {}) {
      if (!Number.isFinite(rate) || rate < 8000 || rate > 192000) throw new Error('invalid_sample_rate');
      this.rate = rate;
      this.adaptive = adaptive === true;
      this.frame = Math.round(rate / 100);
      this.used = 0;
      this.energy = 0;
      this.voiced = 0;
      this.silent = 0;
      this.seenVoice = false;
      this.pauseCount = 0;
      this.pauseThreshold = Math.round(rate * 1.2);
      this.resumeVoice = 0;
      this.resumePause = 0;
      this.ended = false;
    }
    push(samples) {
      if (this.ended) return true;
      for (const x of samples) {
        this.energy += Number.isFinite(x) ? Math.min(1, x*x) : 0;
        if (++this.used < this.frame) continue;
        const voice = this.energy / this.frame >= 0.000064;
        this.used = this.energy = 0;
        if (voice) {
          // A brief click must not count as a resumed speaking turn.
          if (this.seenVoice && this.silent >= this.rate * .45)
            this.resumePause = this.silent;
          this.resumeVoice += this.frame;
          if (this.adaptive && this.resumePause && this.resumeVoice >= this.rate * .1) {
            this.pauseCount = Math.min(3, this.pauseCount + 1);
            this.pauseThreshold = Math.round(this.rate * (1.2 + .4 * this.pauseCount));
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
  const api={EndpointDetector};
  if (typeof module !== 'undefined' && module.exports) module.exports=api;
  else root.ZoeSpeechEndpoint=api;
})(typeof window !== 'undefined' ? window : globalThis);
