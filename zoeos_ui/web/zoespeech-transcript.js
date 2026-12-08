/* Ordered transcript assembly for non-overlapping local windows and cloud finals. */
(function(root) {
  'use strict';
  const MAX_TEXT = 4000, MAX_WINDOWS = 256;
  class Transcript {
    constructor(initial = '') {
      this.draft = typeof initial === 'string' ? initial : '';
      this.text = '';
      this.next = 0;
      this.windows = new Map();
      this.untouched = this.draft === '';
      this.review = this.draft.length > MAX_TEXT;
      this.last = '';
    }
    append(text, metadata, draft) {
      if (draft !== this.draft) this.untouched = false;
      this.draft = typeof draft === 'string' ? draft : '';
      const seq = metadata?.sequence;
      if (typeof text !== 'string' || !Number.isInteger(seq) || seq < 0 || seq >= MAX_WINDOWS) {
        this.review = true;
        return this.snapshot();
      }
      if (this.windows.has(seq)) {
        if (this.windows.get(seq) !== text) this.review = true;
        return this.snapshot();
      }
      if (seq !== this.next) this.review = true;
      if (seq < this.next) return this.snapshot();
      this.next = seq + 1;
      if (text.length > MAX_TEXT || this.text.length + text.length + 1 > MAX_TEXT ||
          this.draft.length + text.length + 1 > MAX_TEXT) {
        this.review = true;
        return this.snapshot();
      }
      this.windows.set(seq,text);
      const segment = text.trim();
      this.last = segment;
      if (!segment) {
        this.review = true;
        return this.snapshot();
      }
      // Windows contain distinct audio. Repeated words may be intentional.
      this.text += (this.text ? ' ' : '') + segment;
      this.draft += (this.draft ? ' ' : '') + segment;
      return this.snapshot();
    }
    snapshot() {
      return {text:this.text,draft:this.draft,untouched:this.untouched,review:this.review};
    }
    finish(outcome, draft) {
      const clean = this.untouched && draft === this.draft && draft === this.text;
      // Do not manufacture a send cue by joining separate recognition windows.
      const cue = /(?:^|\s)zoe[,\s]+send[.!?]?$/i.test(this.last);
      return {...this.snapshot(), trusted:outcome?.complete === true && clean && !this.review,
        voiceConfirm:outcome?.complete === true && clean && !this.review && cue};
    }
  }
  const api = {Transcript};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ZoeSpeechTranscript = api;
})(typeof window !== 'undefined' ? window : globalThis);
