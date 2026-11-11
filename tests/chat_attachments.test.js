const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/chat-attachments.js'), 'utf8');
const tick = async () => { for (let index = 0; index < 12; index++) await Promise.resolve(); };

class Element {
  constructor(tag = 'div') {
    this.tagName = tag;
    this.children = [];
    this.dataset = {};
    this.attributes = {};
    this.listeners = {};
    this.hidden = false;
    this.disabled = false;
    this.files = [];
    this.value = '';
    this.textContent = '';
  }
  set innerHTML(_) { throw new Error('Attachment labels must use text nodes, not HTML.'); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, callback) { (this.listeners[name] ||= []).push(callback); }
  emit(name, values = {}) {
    const event = {
      defaultPrevented: false,
      preventDefault() { this.defaultPrevented = true; },
      stopImmediatePropagation() { this.stopped = true; },
      ...values,
    };
    for (const callback of this.listeners[name] || []) callback(event);
    return event;
  }
  click() { if (!this.disabled) this.emit('click'); }
  find(predicate) {
    for (const child of this.children) {
      if (predicate(child)) return child;
      const nested = child.find(predicate);
      if (nested) return nested;
    }
    return null;
  }
  text() { return this.textContent + this.children.map((child) => child.text()).join(' '); }
}

function harness(handler) {
  const elements = Object.fromEntries(['chatForm', 'chatInput', 'chatFileAttachBtn', 'chatFileInput', 'chatFileTray']
    .map((id) => [id, new Element()]));
  const requests = [], created = [], revoked = [];
  const window = {};
  const context = {
    document: {
      querySelector: (selector) => elements[selector.slice(1)],
      createElement: (tag) => new Element(tag),
    },
    window,
    URL: {
      createObjectURL(file) { const url = `blob:test/${created.length}`; created.push({file, url}); return url; },
      revokeObjectURL: (url) => revoked.push(url),
    },
    fetch: async (url, options) => {
      const request = {url, ...options};
      requests.push(request);
      return handler ? handler(request, requests.length) : {
        ok: true, status: 201,
        json: async () => ({ok: true, attachment: {
          attachment_id: `chat_att_${requests.length}`, name: options.body.name,
          kind: options.body.type.split('/')[0], content_type: options.body.type,
          size_bytes: options.body.size, url: `/api/chat/attachments?attachment_id=chat_att_${requests.length}`,
        }}),
      };
    },
  };
  vm.runInNewContext(source, context);
  const api = window.ZoeChatAttachments;
  return {
    elements, requests, created, revoked, api, window,
    choose(files) { elements.chatFileInput.files = files; elements.chatFileInput.emit('change'); },
    tray: elements.chatFileTray,
  };
}

const file = (name, type = 'text/plain', size = 12, lastModified = 1) => ({name, type, size, lastModified});
const failedResponse = (error, status = 503) => ({ok: false, status, json: async () => ({ok: false, error})});

test('the picker adds documents, images and videos and only uses text for filenames', () => {
  const h = harness();
  const maliciousName = '<img src=x onerror=alert(1)>.png';
  h.choose([file('notes.md'), file(maliciousName, 'image/png'), file('clip.mp4', 'video/mp4')]);
  assert.equal(h.api.count(), 3);
  assert.equal(h.tray.hidden, false);
  assert.ok(h.tray.text().includes(maliciousName));
  assert.equal(h.tray.find((node) => node.tagName === 'img').alt, `Preview of ${maliciousName}`);
  assert.equal(h.tray.find((node) => node.tagName === 'video').muted, true);
  assert.equal(h.created.length, 2);
  assert.equal(h.elements.chatFileInput.value, '');
  assert.equal(h.requests.length, 0);
});

test('binary uploads preserve file content, safely encode filenames and reuse receipts after a failed chat', async () => {
  const h = harness();
  const attached = file('notes & #?.md');
  h.choose([attached, file('image.png', 'image/png')]);
  const prepared = await h.api.prepare();
  assert.equal(prepared.length, 2);
  assert.equal(h.requests[0].url, '/api/chat/attachments?filename=notes%20%26%20%23%3F.md');
  assert.equal(h.requests[0].body, attached);
  assert.equal(h.requests[0].headers['Content-Type'], 'text/plain');
  assert.equal(h.requests[0].credentials, 'same-origin');
  h.api.fail();
  assert.equal(h.api.count(), 2);
  assert.ok(h.tray.text().includes('kept here'));
  const retried = await h.api.prepare();
  assert.equal(h.requests.length, 2);
  assert.equal(retried[0].attachment_id, prepared[0].attachment_id);
  h.api.consume(retried);
  assert.equal(h.api.count(), 0);
  assert.equal(h.tray.hidden, true);
  assert.equal(h.revoked.length, 1);
});

test('partial upload failure keeps every file and retries only the unsuccessful upload', async () => {
  const h = harness((request, count) => count === 2 ? failedResponse('Storage temporarily unavailable.') : {
    ok: true, status: 201, json: async () => ({ok: true, attachment: {attachment_id: `chat_att_${count}`, name: request.body.name}}),
  });
  h.choose([file('first.txt'), file('second.txt')]);
  await assert.rejects(h.api.prepare(), /Storage temporarily unavailable/);
  assert.equal(h.api.count(), 2);
  assert.ok(h.tray.text().includes('Storage temporarily unavailable.'));
  assert.equal(h.requests.length, 2);
  const retry = h.tray.find((node) => node.className === 'chat-file-retry');
  assert.equal(retry.disabled, false);
  retry.click();
  await tick();
  assert.equal(h.requests.length, 3);
  const prepared = await h.api.prepare();
  assert.equal(h.requests.length, 3);
  assert.equal(prepared[1].attachment_id, 'chat_att_3');
  h.api.consume(prepared);
  assert.equal(h.api.count(), 0);
});

test('a locked owner session produces a retryable upload message', async () => {
  const h = harness(() => failedResponse('owner_session_required', 401));
  h.choose([file('private.txt')]);
  await assert.rejects(h.api.prepare(), /Unlock ZoeOS/);
  assert.equal(h.api.count(), 1);
  assert.ok(h.tray.text().includes('Unlock ZoeOS before uploading attachments.'));
  assert.ok(h.tray.find((node) => node.className === 'chat-file-retry'));
});

test('successful HTTP responses without an attachment receipt cannot be submitted as files', async () => {
  const h = harness(() => ({ok: true, status: 200, json: async () => ({ok: true})}));
  h.choose([file('readme.txt')]);
  await assert.rejects(h.api.prepare(), /missing its attachment ID/);
  assert.equal(h.api.count(), 1);
});

test('duplicate selections and size limits do not add invalid files', () => {
  const h = harness();
  const first = file('first.txt');
  h.choose([first]);
  h.choose([first, file('empty.txt', 'text/plain', 0), file('huge.mp4', 'video/mp4', 64 * 1024 * 1024 + 1)]);
  assert.equal(h.api.count(), 1);
  assert.ok(h.tray.text().includes('is empty'));
  assert.ok(h.tray.text().includes('64 MB'));
  h.choose(Array.from({length: 9}, (_, index) => file(`item-${index}.txt`)));
  assert.equal(h.api.count(), 8);
  assert.ok(h.tray.text().includes('up to 8 files'));
});

test('the total attachment size limit applies before uploading', () => {
  const h = harness();
  h.choose([file('a.mp4', 'video/mp4', 64 * 1024 * 1024), file('b.mp4', 'video/mp4', 64 * 1024 * 1024), file('c.txt')]);
  assert.equal(h.api.count(), 2);
  assert.ok(h.tray.text().includes('128 MB'));
  assert.equal(h.requests.length, 0);
});

test('clipboard images attach without intercepting ordinary text paste', () => {
  const h = harness();
  const textPaste = h.elements.chatInput.emit('paste', {clipboardData: {items: [{kind: 'string', type: 'text/plain'}]}});
  assert.equal(textPaste.defaultPrevented, false);
  const imagePaste = h.elements.chatInput.emit('paste', {clipboardData: {items: [
    {kind: 'file', type: 'image/png', getAsFile: () => file('clipboard.png', 'image/png')},
  ]}});
  assert.equal(imagePaste.defaultPrevented, true);
  assert.equal(h.api.count(), 1);
});

test('file drops prevent navigation and clear the drop hint', () => {
  const h = harness();
  const dataTransfer = {types: ['Files'], files: [file('movie.mov', 'video/quicktime')]};
  h.elements.chatForm.emit('dragenter', {dataTransfer});
  assert.equal(h.tray.hidden, false);
  assert.ok(h.tray.text().includes('Drop files'));
  h.elements.chatForm.emit('dragover', {dataTransfer});
  assert.equal(dataTransfer.dropEffect, 'copy');
  const drop = h.elements.chatForm.emit('drop', {dataTransfer});
  assert.equal(drop.defaultPrevented, true);
  assert.equal(h.api.count(), 1);
  assert.equal(h.elements.chatForm.dataset.fileDrag, undefined);
  assert.equal(h.tray.text().includes('Drop files'), false);
});

test('sending locks attachment changes and consuming a receipt only clears that file', async () => {
  const h = harness();
  h.choose([file('photo.png', 'image/png'), file('movie.mp4', 'video/mp4')]);
  h.api.setBusy(true);
  assert.equal(h.elements.chatFileAttachBtn.disabled, true);
  h.tray.find((node) => node.className === 'chat-file-remove').click();
  h.choose([file('third.txt')]);
  h.api.clear();
  assert.equal(h.api.count(), 2);
  const prepared = await h.api.prepare();
  h.api.consume([prepared[0]]);
  assert.equal(h.api.count(), 1);
  assert.equal(h.revoked.length, 1);
  h.api.setBusy(false);
  h.api.reset();
  assert.equal(h.api.count(), 0);
  assert.equal(h.revoked.length, 2);
});

test('concurrent preparation shares in-flight uploads and removal cannot discard an uploading file', async () => {
  let complete;
  const h = harness(() => new Promise((resolve) => { complete = resolve; }));
  h.choose([file('image.png', 'image/png')]);
  const one = h.api.prepare(), two = h.api.prepare();
  assert.equal(h.requests.length, 1);
  assert.equal(h.tray.find((node) => node.className === 'chat-file-remove').disabled, true);
  h.choose([file('another.png', 'image/png')]);
  assert.equal(h.api.count(), 1);
  complete({ok: true, status: 201, json: async () => ({ok: true, attachment: {attachment_id: 'chat_att_shared'}})});
  const results = await Promise.all([one, two]);
  assert.equal(results[0][0].attachment_id, 'chat_att_shared');
  assert.equal(results[1][0].attachment_id, 'chat_att_shared');
  assert.equal(h.requests.length, 1);
});

test('mixed ZoeVoiceGen and general attachments keep both pending instead of silently dropping files', () => {
  const h = harness();
  h.window.ZoeVoiceAttachments = {count: () => 1};
  h.choose([file('picture.png', 'image/png')]);
  const submit = h.elements.chatForm.emit('submit');
  assert.equal(submit.defaultPrevented, true);
  assert.equal(submit.stopped, true);
  assert.equal(h.api.count(), 1);
  assert.ok(h.tray.text().includes('ZoeVoiceGen audio separately'));
  assert.equal(h.requests.length, 0);
});
