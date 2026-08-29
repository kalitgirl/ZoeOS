(() => {
  const form = document.querySelector('#chatForm');
  const input = document.querySelector('#chatInput');
  const attachBtn = document.querySelector('#attachBtn');
  const fileInput = document.querySelector('#chatAttachmentInput');
  const tray = document.querySelector('#chatAttachmentTray');
  const artifactTray = document.querySelector('#voiceArtifactTray');
  const quote = document.querySelector('#zoeQuote');
  if (!form || !input || !attachBtn || !fileInput || !tray) return;

  const MAX_FILES = 2;
  const MAX_BYTES = 64 * 1024 * 1024;
  const CHUNK_BYTES = 384 * 1024;
  let files = [];
  let busy = false;

  const formatBytes = (value) => {
    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
    return `${(value / 1024 / 1024).toFixed(1)} MB`;
  };

  const setStatus = (text, kind = '') => {
    tray.dataset.state = kind;
    const status = tray.querySelector('.attachment-status');
    if (status) status.textContent = text;
  };

  const showZoeMessage = (message) => {
    if (quote) quote.textContent = `“${message}”`;
    if (typeof window.speak === 'function') window.speak(message);
  };

  function renderFiles() {
    const chips = files.map((file, index) => {
      const role = index === 0 ? 'Source' : 'Reference';
      return `<span class="attachment-chip"><b>${role}</b><span>${escapeHtml(file.name)}</span><small>${formatBytes(file.size)}</small><button type="button" data-remove-attachment="${index}" aria-label="Remove ${escapeHtml(file.name)}">×</button></span>`;
    }).join('');
    tray.innerHTML = `<div class="attachment-chips">${chips}</div><div class="attachment-status">${files.length ? 'Ready to send to ZoeVoiceGen.' : 'Attach source audio, plus an optional reference voice.'}</div>`;
    tray.hidden = files.length === 0;
    tray.querySelectorAll('[data-remove-attachment]').forEach((button) => {
      button.addEventListener('click', () => {
        files.splice(Number(button.dataset.removeAttachment), 1);
        renderFiles();
      });
    });
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[char]));
  }

  function intentFor(text) {
    const value = String(text || '').toLowerCase();
    if (/\b(voice conversion|convert(?: this| the)? voice|voice-convert|make (?:this|the) .*sound like|clone .*voice)\b/.test(value)) return 'voice_conversion';
    if (/\b(isolate|separate|extract)\b.{0,28}\b(voice|vocal|vocals|singer|speaker)\b/.test(value)) return 'voice_isolation';
    if (/\b(remove|strip)\b.{0,24}\b(music|instrumental|background|chatter|backing vocals?)\b/.test(value)) return 'voice_isolation';
    if (/\b(keep|only)\b.{0,24}\b(lead vocal|singer|speaker|voice)\b/.test(value)) return 'voice_isolation';
    return null;
  }

  function newAttachmentId() {
    if (crypto.randomUUID) return `att_${crypto.randomUUID().replaceAll('-', '')}`;
    return `att_${Date.now()}_${Math.random().toString(36).slice(2, 14)}`;
  }

  function arrayBufferToBase64(buffer) {
    const bytes = new Uint8Array(buffer);
    let binary = '';
    const step = 0x8000;
    for (let offset = 0; offset < bytes.length; offset += step) {
      binary += String.fromCharCode(...bytes.subarray(offset, Math.min(offset + step, bytes.length)));
    }
    return btoa(binary);
  }

  async function avatarEvent(event_type, extra = {}) {
    const response = await fetch('/api/avatar/event', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ event_type, ...extra }),
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || `attachment_${event_type}_failed`);
    return data;
  }

  async function stageFile(file, slot, ordinal) {
    const attachmentId = newAttachmentId();
    await avatarEvent('attachment_begin', {
      attachment_id: attachmentId,
      filename: file.name,
      media_type: file.type || 'application/octet-stream',
      size_bytes: file.size,
      slot,
    });
    try {
      let index = 0;
      for (let offset = 0; offset < file.size; offset += CHUNK_BYTES) {
        const chunk = file.slice(offset, Math.min(offset + CHUNK_BYTES, file.size));
        const encoded = arrayBufferToBase64(await chunk.arrayBuffer());
        const result = await avatarEvent('attachment_chunk', {
          attachment_id: attachmentId,
          chunk_index: index,
          data_base64: encoded,
        });
        index += 1;
        const pct = Math.max(1, Math.round(Number(result.progress || 0) * 100));
        setStatus(`Uploading ${ordinal}: ${file.name} · ${pct}%`, 'uploading');
      }
      const committed = await avatarEvent('attachment_commit', { attachment_id: attachmentId });
      return {
        id: attachmentId,
        path: committed.attachment.path,
        sha256: committed.attachment.sha256,
        context: committed.attachment.context,
      };
    } catch (error) {
      await avatarEvent('attachment_cancel', { attachment_id: attachmentId }).catch(() => {});
      throw error;
    }
  }

  async function cleanupStaged(items) {
    await Promise.all(items.map((item) => avatarEvent('attachment_cancel', { attachment_id: item.id }).catch(() => {})));
  }

  async function runVoiceCommand(text, operation) {
    if (!files.length) return;
    if (files.some((file) => file.size <= 0 || file.size > MAX_BYTES)) {
      showZoeMessage('That audio file is too large for the local ChatBox handoff. The current limit is 64 MB per file.');
      return;
    }

    busy = true;
    attachBtn.disabled = true;
    input.disabled = true;
    const staged = [];
    try {
      setStatus('Preparing audio for ZoeVoiceGen…', 'uploading');
      staged.push(await stageFile(files[0], 'source', 'source'));
      if (files[1]) staged.push(await stageFile(files[1], 'target_reference', 'reference'));

      const endpoint = operation === 'voice_isolation' ? '/api/voice/isolate' : '/api/voice/convert';
      const payload = {
        source_audio: staged[0].path,
        target_reference: staged[1] ? staged[1].path : null,
      };
      if (operation === 'voice_isolation') payload.mode = 'auto';
      setStatus(operation === 'voice_isolation' ? 'Zoe is isolating the vocal…' : 'Zoe is converting the voice…', 'processing');
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || 'voice_operation_failed');

      const action = operation === 'voice_isolation' ? 'isolated' : 'converted';
      const message = `Done. I ${action} the audio with ZoeVoiceGen. The WAV is ready below.`;
      showZoeMessage(message);
      setStatus(`Complete · ${result.duration_seconds || '?'}s · ${result.sample_rate || '?'} Hz`, 'ready');
      if (artifactTray) {
        artifactTray.hidden = false;
        artifactTray.innerHTML = `
          <div class="voice-artifact-title">ZoeVoiceGen ${operation === 'voice_isolation' ? 'isolated vocal' : 'voice conversion'}</div>
          <audio controls preload="metadata" src="${result.audio_url}"></audio>
          <div class="voice-artifact-links">
            <a href="${result.audio_url}" download="ZoeVoiceGen-${result.artifact_id}.wav">Save WAV</a>
            <a href="${result.provenance_url}" target="_blank" rel="noopener">Provenance</a>
          </div>`;
      }
      files = [];
      fileInput.value = '';
      renderFiles();
      if (window.postEvent) window.postEvent('tool_completed', { source_kind: 'audio' }).catch(() => {});
    } catch (error) {
      const raw = String(error && error.message ? error.message : error);
      const friendly = raw.includes('voicegen_operation_not_ready:voice_conversion')
        ? 'The audio handoff worked, but Voice Conversion still needs its production checkpoint configured.'
        : raw.includes('voicegen_operation_not_ready:voice_isolation')
          ? 'The audio handoff worked, but the isolation backend is not ready on this machine.'
          : `ZoeVoiceGen could not finish this audio: ${raw}`;
      setStatus(friendly, 'failed');
      showZoeMessage(friendly);
      if (window.postEvent) window.postEvent('tool_failed', { source_kind: 'audio' }).catch(() => {});
    } finally {
      await cleanupStaged(staged);
      busy = false;
      attachBtn.disabled = false;
      input.disabled = false;
      input.focus();
    }
  }

  attachBtn.addEventListener('click', () => {
    if (!busy) fileInput.click();
  });

  fileInput.addEventListener('change', () => {
    const chosen = [...fileInput.files].filter((file) => file.type.startsWith('audio/') || /\.(wav|mp3|m4a|aac|flac)$/i.test(file.name));
    files = chosen.slice(0, MAX_FILES);
    renderFiles();
    if (chosen.length > MAX_FILES) showZoeMessage('Use at most two audio files here: the source first, then an optional target/reference voice.');
  });

  form.addEventListener('submit', (event) => {
    if (!files.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (busy) return;
    const text = input.value.trim();
    if (!text) {
      showZoeMessage('Tell me what to do with the attached audio, for example “isolate this voice”.');
      return;
    }
    const operation = intentFor(text);
    if (!operation) {
      showZoeMessage('I’ve got the audio. Tell me “isolate this voice” or “convert this voice” so I know which ZoeVoiceGen workflow you want.');
      return;
    }
    input.value = '';
    runVoiceCommand(text, operation);
  }, true);

  renderFiles();
  window.ZoeVoiceAttachments = Object.freeze({
    count: () => files.length,
    clear: () => { files = []; fileInput.value = ''; renderFiles(); },
  });
})();
