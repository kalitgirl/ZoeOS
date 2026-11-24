/* Opt-in voice-confirmed conversation controller. */
(function(root) {
  'use strict';
  // Only a successfully completed turn with an explicit terminal cue may submit.
  // Never submit provisional/failed recognition, edits, attachments, or slash commands.
  function confirmedTurn({text, draft, complete, enabled, cleanStart, hasAttachments}) {
    if (!enabled || !complete || !cleanStart || hasAttachments ||
        typeof text !== 'string' || typeof draft !== 'string' || text !== draft) return null;
    const match = text.trim().match(/^([\s\S]+?)\s+zoe[,\s]+send[.!?]?$/i);
    if (!match) return null;
    const message = match[1].trim().replace(/[,;:]$/, '').trim();
    if (!message || message.length > 4000 || message.startsWith('/')) return null;
    return message;
  }

  class Conversation {
    constructor({canListen, listen, stop, status, delay = 350, schedule = setTimeout, unschedule = clearTimeout}) {
      Object.assign(this, {canListen, listen, stop, status, delay, schedule, unschedule});
      this.active = false; this.waiting = false; this.timer = null; this.generation = 0;
    }
    clear() {
      if (this.timer !== null) this.unschedule(this.timer);
      this.timer = null;
    }
    enable() {
      if (this.active) return;
      this.active = true; this.waiting = false; ++this.generation;
      this.status('Conversation mode on. Review recognised speech before sending.');
      this.resume();
    }
    disable(message = 'Conversation mode off.') {
      this.active = false; this.waiting = false; ++this.generation;
      this.clear(); this.stop(); this.status(message);
    }
    pauseForReply() {
      if (!this.active) return;
      this.waiting = true; this.clear(); this.stop();
    }
    speechPending() {
      if (!this.active) return;
      this.clear(); this.stop();
    }
    replyFinished() {
      if (!this.active) return;
      this.waiting = false; this.resume();
    }
    resume() {
      if (!this.active || this.waiting || this.timer !== null || !this.canListen()) return;
      const generation = this.generation;
      this.timer = this.schedule(() => {
        this.timer = null;
        if (generation !== this.generation || !this.active || this.waiting || !this.canListen()) return;
        Promise.resolve().then(() => {
          if (generation === this.generation && this.active && !this.waiting && this.canListen()) return this.listen();
        }).catch(() => {
          if (generation === this.generation && this.active) this.disable('Conversation paused: microphone could not start.');
        });
      }, this.delay);
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {Conversation, confirmedTurn};
  else root.ZoeSpeechConversation = {Conversation, confirmedTurn};
})(typeof window !== 'undefined' ? window : globalThis);
