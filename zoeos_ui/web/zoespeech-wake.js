/* Local-only bounded wake phrase detection over the existing Whisper live engine. */
(function(root) {
  'use strict';
  function isWakePhrase(text) {
    if (typeof text !== 'string') return false;
    // Accept the common phonetic spelling, but never a phrase embedded in a command.
    return /^(hey|hi)\s+zo[eë]y?$/iu.test(text.normalize('NFKC').trim()
      .replace(/[,.!?;:]+/g, ' ').replace(/\s+/g, ' ').trim());
  }

  class Wake {
    constructor({start, onWake, onState}) {
      Object.assign(this,{start,onWake,onState});
      this.active = false; this.generation = 0; this.abort = null; this.session = null;
    }
    stop(message = 'Wake listening off.') {
      if (!this.active) return;
      this.active = false; ++this.generation;
      const abort = this.abort, session = this.session;
      this.abort = null; this.session = null;
      abort?.abort(); session?.cancel();
      this.onState(false,message);
    }
    async arm() {
      if (this.active) return;
      this.active = true;
      const generation = ++this.generation;
      const abort = new AbortController(); this.abort = abort;
      this.onState(true,'Preparing local Hey Zoe listening…');
      try {
        const session = await this.start({
          signal:abort.signal, autoEndpoint:false,
          onText: text => {
            if (!this.active || generation !== this.generation || !isWakePhrase(text)) return;
            this.stop('Hey Zoe recognised. Opening conversation…');
            this.onWake();
          },
          onStatus: () => {},
          onEnd: (_message, outcome) => {
            if (this.active && generation === this.generation)
              this.stop(outcome?.complete ? 'Wake listening expired. Enable it again to listen.' : 'Wake listening stopped. Check the local speech engine.');
          }
        });
        if (!this.active || generation !== this.generation) {session.cancel(); return;}
        this.session = session;
        this.onState(true,'Listening locally for “Hey Zoe”. Wake listening is time-limited.');
      } catch (_) {
        if (this.active && generation === this.generation) this.stop('Wake listening unavailable. Check the selected local wake engine and microphone permissions.');
      }
    }
  }
  const api = {Wake,isWakePhrase};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechWake = api;
})(typeof window !== 'undefined' ? window : globalThis);
