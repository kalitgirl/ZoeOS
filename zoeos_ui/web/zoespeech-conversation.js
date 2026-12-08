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

  function startupDeadline(controller, onTimeout, ms, schedule = setTimeout, unschedule = clearTimeout) {
    if (!Number.isInteger(ms) || ms < 1 || ms > 60000) throw Error('invalid_startup_deadline');
    const signal = controller.signal;
    let active = !signal.aborted, timer = null;
    function clear() {
      if (!active) return false;
      active = false;
      if (timer !== null) unschedule(timer);
      timer = null;
      signal.removeEventListener('abort', clear);
      return true;
    }
    if (active) {
      signal.addEventListener('abort', clear, {once:true});
      timer = schedule(() => {
        if (!clear()) return;
        try { onTimeout(); } finally { controller.abort(); }
      }, ms);
    }
    return clear;
  }

  class Conversation {
    constructor({canListen, listen, stop, status, delay = 350, schedule = setTimeout, unschedule = clearTimeout}) {
      Object.assign(this, {canListen, listen, stop, status, delay, schedule, unschedule});
      this.active = false; this.waiting = false; this.speaking = false; this.timer = null; this.generation = 0; this.resumeRevision = 0;
    }
    clear() {
      ++this.resumeRevision;
      if (this.timer !== null) this.unschedule(this.timer);
      this.timer = null;
    }
    enable() {
      if (this.active) return;
      this.active = true; this.waiting = false; this.speaking = false; ++this.generation;
      this.status('Conversation mode on. Review recognised speech before sending.');
      this.resume();
    }
    disable(message = 'Conversation mode off.') {
      this.active = false; this.waiting = false; this.speaking = false; ++this.generation;
      this.clear(); this.stop(); this.status(message);
    }
    pauseForReply() {
      if (!this.active) return;
      this.waiting = true; this.clear(); this.stop();
    }
    speechPending() {
      if (!this.active) return;
      this.speaking = true; this.clear(); this.stop();
    }
    speechFinished() {
      if (!this.active) return;
      this.speaking = false; this.resume();
    }
    replyFinished() {
      if (!this.active) return;
      this.waiting = false; this.resume();
    }
    resume() {
      if (!this.active || this.waiting || this.speaking || this.timer !== null || !this.canListen()) return;
      const generation = this.generation, revision = ++this.resumeRevision;
      const current = () => generation === this.generation && revision === this.resumeRevision && this.active;
      this.timer = this.schedule(() => {
        if (!current()) return;
        this.timer = null;
        if (this.waiting || this.speaking || !this.canListen()) return;
        Promise.resolve().then(() => {
          if (current() && !this.waiting && !this.speaking && this.canListen()) return this.listen();
        }).catch(() => {
          if (current()) this.disable('Conversation paused: microphone could not start.');
        });
      }, this.delay);
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {Conversation, confirmedTurn, startupDeadline};
  else root.ZoeSpeechConversation = {Conversation, confirmedTurn, startupDeadline};
})(typeof window !== 'undefined' ? window : globalThis);
