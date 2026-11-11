(() => {
  const form = document.querySelector('#chatForm');
  const input = document.querySelector('#chatInput');
  const button = document.querySelector('#chatFileAttachBtn');
  const fileInput = document.querySelector('#chatFileInput');
  const tray = document.querySelector('#chatFileTray');
  if (!form || !input || !button || !fileInput || !tray) return;

  const MAX_FILES = 8;
  const MAX_BYTES = 64 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 128 * 1024 * 1024;
  let entries = [];
  let nextId = 0;
  let busy = false;
  let preparing = null;
  let dragDepth = 0;
  let notice = '';
  let noticeFailed = false;

  const locked = () => busy || Boolean(preparing);
  const formatBytes = (size) => size < 1024 ? `${size} B`
    : size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB`
      : `${(size / 1024 / 1024).toFixed(1)} MB`;

  function kindFor(file) {
    if (file.type.startsWith('image/') || /\.(png|jpe?g|gif|webp|avif|bmp|svg)$/i.test(file.name)) return 'image';
    if (file.type.startsWith('video/') || /\.(mp4|webm|mov|m4v|mkv|avi)$/i.test(file.name)) return 'video';
    if (file.type.startsWith('audio/') || /\.(wav|mp3|m4a|aac|flac|ogg)$/i.test(file.name)) return 'audio';
    return 'file';
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function render() {
    tray.replaceChildren();
    const list = element('div', 'chat-file-list');
    for (const entry of entries) {
      const chip = element('div', 'chat-file-chip');
      chip.dataset.state = entry.status;
      let preview;
      if (entry.preview && entry.kind === 'image') {
        preview = element('img', 'chat-file-preview');
        preview.src = entry.preview;
        preview.alt = `Preview of ${entry.file.name}`;
      } else if (entry.preview && entry.kind === 'video') {
        preview = element('video', 'chat-file-preview');
        preview.src = entry.preview;
        preview.preload = 'metadata';
        preview.muted = true;
        preview.playsInline = true;
        preview.setAttribute('aria-label', `Preview of ${entry.file.name}`);
      } else {
        preview = element('span', 'chat-file-preview chat-file-icon', entry.kind === 'audio' ? 'Audio' : 'File');
        preview.setAttribute('aria-hidden', 'true');
      }
      const info = element('div', 'chat-file-info');
      const name = element('span', 'chat-file-name', entry.file.name);
      name.title = entry.file.name;
      info.append(name, element('span', 'chat-file-meta', `${entry.kind} · ${formatBytes(entry.file.size)}`),
        element('span', 'chat-file-status', entry.status === 'uploading' ? 'Uploading…'
          : entry.status === 'ready' ? 'Uploaded · ready to send'
            : entry.status === 'failed' ? entry.error : 'Ready to upload'));
      chip.append(preview, info);
      if (entry.status === 'failed') {
        const retry = element('button', 'chat-file-retry', 'Retry');
        retry.type = 'button';
        retry.disabled = locked();
        retry.setAttribute('aria-label', `Retry upload of ${entry.file.name}`);
        retry.addEventListener('click', () => {
          if (locked()) return;
          notice = '';
          noticeFailed = false;
          upload(entry).catch((error) => { notice = error.message; noticeFailed = true; render(); });
        });
        chip.append(retry);
      }
      const remove = element('button', 'chat-file-remove', '×');
      remove.type = 'button';
      remove.disabled = locked() || entry.status === 'uploading';
      remove.setAttribute('aria-label', `Remove ${entry.file.name}`);
      remove.addEventListener('click', () => {
        if (locked() || entry.status === 'uploading') return;
        dispose(entry);
        entries = entries.filter((item) => item !== entry);
        notice = '';
        noticeFailed = false;
        render();
      });
      chip.append(remove);
      list.append(chip);
    }
    const summary = element('p', 'chat-file-summary', dragDepth ? 'Drop files, images or videos here.'
      : notice || (entries.length ? `${entries.length} attached · ${formatBytes(entries.reduce((total, entry) => total + entry.file.size, 0))}. Send a message to share with Zoe.` : ''));
    summary.setAttribute('role', 'status');
    summary.setAttribute('aria-live', 'polite');
    tray.append(list, summary);
    tray.hidden = !entries.length && !notice && !dragDepth;
    tray.dataset.state = noticeFailed ? 'failed' : '';
    button.disabled = locked();
    fileInput.disabled = locked();
    button.setAttribute('aria-label', entries.length ? `Attach files, images or videos (${entries.length} attached)` : 'Attach files, images or videos');
  }

  function dispose(entry) {
    if (entry.preview) URL.revokeObjectURL(entry.preview);
  }

  function addFiles(files) {
    if (locked()) return;
    const problems = [];
    for (const file of files) {
      if (!file || typeof file.name !== 'string') continue;
      if (entries.some((entry) => entry.file.name === file.name && entry.file.size === file.size
        && entry.file.lastModified === file.lastModified && entry.file.type === file.type)) continue;
      if (entries.length >= MAX_FILES) { problems.push('Attach up to 8 files at a time.'); break; }
      if (file.size <= 0) { problems.push(`${file.name} is empty.`); continue; }
      if (file.size > MAX_BYTES) { problems.push(`${file.name} exceeds the 64 MB file limit.`); continue; }
      if (entries.reduce((total, entry) => total + entry.file.size, 0) + file.size > MAX_TOTAL_BYTES) {
        problems.push('Attachments can total up to 128 MB per message.');
        continue;
      }
      const kind = kindFor(file);
      let preview = null;
      if ((kind === 'image' || kind === 'video') && URL.createObjectURL) {
        try { preview = URL.createObjectURL(file); } catch (_) { /* A preview is optional. */ }
      }
      entries.push({id: ++nextId, file, kind, preview, status: 'pending', receipt: null, error: '', upload: null});
    }
    notice = [...new Set(problems)].join(' ');
    noticeFailed = Boolean(notice);
    render();
  }

  function upload(entry) {
    if (entry.receipt) return Promise.resolve(entry.receipt);
    if (entry.upload) return entry.upload;
    entry.status = 'uploading';
    entry.error = '';
    render();
    entry.upload = (async () => {
      try {
        const response = await fetch(`/api/chat/attachments?filename=${encodeURIComponent(entry.file.name)}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {'Content-Type': entry.file.type || 'application/octet-stream'},
          body: entry.file,
        });
        let data;
        try { data = await response.json(); } catch (_) { throw new Error('The attachment server did not return a valid response. Retry the upload.'); }
        if (!response.ok || !data.ok) {
          if (response.status === 401 || response.status === 403) throw new Error('Unlock ZoeOS before uploading attachments.');
          throw new Error(data.error || `Could not upload ${entry.file.name}. Retry the upload.`);
        }
        if (!data.attachment || !/^[a-zA-Z0-9_-]{1,128}$/.test(data.attachment.attachment_id || '')) {
          throw new Error('The upload receipt is missing its attachment ID. Retry the upload.');
        }
        entry.receipt = data.attachment;
        entry.status = 'ready';
        return entry.receipt;
      } catch (error) {
        entry.status = 'failed';
        entry.error = error.message || 'Upload failed. Retry the upload.';
        throw error;
      } finally {
        entry.upload = null;
        render();
      }
    })();
    return entry.upload;
  }

  async function prepare() {
    if (preparing) return preparing;
    const selected = entries.slice();
    preparing = (async () => {
      const receipts = [];
      for (const entry of selected) receipts.push(await upload(entry));
      return receipts;
    })();
    render();
    try {
      return await preparing;
    } catch (error) {
      notice = 'An attachment could not upload. Your files are kept here; retry when ready.';
      noticeFailed = true;
      throw error;
    } finally {
      preparing = null;
      render();
    }
  }

  function consume(receipts = []) {
    const ids = new Set(receipts.map((receipt) => receipt.attachment_id));
    entries = entries.filter((entry) => {
      if (!entry.receipt || !ids.has(entry.receipt.attachment_id)) return true;
      dispose(entry);
      return false;
    });
    notice = '';
    noticeFailed = false;
    render();
  }

  function reset() {
    if (locked() || entries.some((entry) => entry.status === 'uploading')) return;
    entries.forEach(dispose);
    entries = [];
    notice = '';
    noticeFailed = false;
    fileInput.value = '';
    render();
  }

  button.addEventListener('click', () => { if (!locked()) fileInput.click(); });
  fileInput.addEventListener('change', () => { addFiles([...fileInput.files]); fileInput.value = ''; });
  input.addEventListener('paste', (event) => {
    const images = [...(event.clipboardData?.items || [])]
      .filter((item) => item.kind === 'file' && item.type.startsWith('image/'))
      .map((item) => item.getAsFile()).filter(Boolean);
    if (images.length && !locked()) { event.preventDefault(); addFiles(images); }
  });
  const hasDraggedFiles = (event) => [...(event.dataTransfer?.types || [])].includes('Files');
  form.addEventListener('dragenter', (event) => {
    if (!hasDraggedFiles(event)) return;
    event.preventDefault();
    if (locked()) return;
    dragDepth += 1;
    form.dataset.fileDrag = 'true';
    render();
  });
  form.addEventListener('dragover', (event) => {
    if (!hasDraggedFiles(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = locked() ? 'none' : 'copy';
  });
  form.addEventListener('dragleave', () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) { delete form.dataset.fileDrag; render(); }
  });
  form.addEventListener('drop', (event) => {
    if (!hasDraggedFiles(event)) return;
    event.preventDefault();
    dragDepth = 0;
    delete form.dataset.fileDrag;
    addFiles([...event.dataTransfer.files]);
  });
  form.addEventListener('submit', (event) => {
    if (!entries.length || !window.ZoeVoiceAttachments?.count()) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    notice = 'Send the ZoeVoiceGen audio separately, or remove it and attach every file with the paperclip.';
    noticeFailed = true;
    render();
  }, true);

  window.ZoeChatAttachments = Object.freeze({
    count: () => entries.length,
    prepare,
    consume,
    reset,
    clear: reset,
    setBusy: (value) => { busy = Boolean(value); render(); },
    fail: (message = 'Your message could not send. Attachments are kept here so you can retry.') => {
      notice = message;
      noticeFailed = true;
      render();
    },
  });
  render();
})();
