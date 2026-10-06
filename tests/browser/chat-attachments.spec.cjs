const {test, expect} = require('playwright/test');

const picture = {
  name: 'picture.png', mimeType: 'image/png',
  buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jfRkAAAAASUVORK5CYII=', 'base64'),
};
const document = {name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('The notes attached to this message.')};
const video = {name: 'clip.mp4', mimeType: 'video/mp4', buffer: Buffer.from('browser attachment preview fixture')};

async function setup(page, {uploadFailure = false, chatFailure = false, animationPending = false} = {}) {
  const uploads = [], messages = [], errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', async (route) => {
    const request = route.request(), url = new URL(request.url());
    if (url.origin !== 'http://127.0.0.1:8876') return route.abort();
    if (url.pathname === '/api/chat/attachments' && request.method() === 'POST') {
      uploads.push({name: url.searchParams.get('filename'), content_type: request.headers()['content-type'], size: request.postDataBuffer().length});
      if (uploadFailure && uploads.length === 1) return route.fulfill({status: 503, json: {ok: false, error: 'Storage is unavailable. Retry the upload.'}});
      const attachment_id = `chat_att_${uploads.length}`;
      return route.fulfill({status: 201, json: {ok: true, attachment: {
        attachment_id, name: uploads.at(-1).name, content_type: uploads.at(-1).content_type,
        size_bytes: uploads.at(-1).size, kind: uploads.at(-1).content_type.split('/')[0],
        url: `/api/chat/attachments?attachment_id=${attachment_id}`,
      }}});
    }
    if (url.pathname === '/api/chat' && request.method() === 'POST') {
      messages.push(request.postDataJSON());
      if (chatFailure && messages.length === 1) return route.fulfill({status: 503, json: {ok: false, message: 'Chat is unavailable. Please retry.'}});
      if (animationPending) return route.fulfill({json: {
        ok: false, skill_id: 'animation', message: 'The video is still rendering. Prompt ID: comfy-pending-123. Check ComfyUI before submitting again.',
        execution_receipt: {status: 'pending', started: true, succeeded: false, result_summary: {
          ok: false, status: 'pending', error: 'job_timeout', prompt_id: 'comfy-pending-123', can_resubmit: false,
        }},
      }});
      return route.fulfill({json: {ok: true, message: 'I received your attachments.'}});
    }
    return route.continue();
  });
  await page.goto('/');
  await expect.poll(() => page.evaluate(() => Boolean(window.ZoeChatAttachments))).toBe(true);
  return {uploads, messages, errors};
}

test('one ChatBox previews files, images and videos, removes files, and submits attachment IDs', async ({page}) => {
  const h = await setup(page);
  await expect(page.locator('form#chatForm')).toHaveCount(1);
  await expect(page.getByRole('button', {name: 'Attach files, images or videos', exact: true})).toBeVisible();
  await page.locator('#chatFileInput').setInputFiles([document, picture, video]);
  await expect(page.locator('#chatFileTray .chat-file-chip')).toHaveCount(3);
  await expect(page.locator('#chatFileTray img')).toBeVisible();
  await expect(page.locator('#chatFileTray video')).toBeVisible();
  await page.getByRole('button', {name: 'Remove notes.txt', exact: true}).click();
  await expect(page.locator('#chatFileTray .chat-file-chip')).toHaveCount(2);
  const inside = await page.locator('#chatFileTray').evaluate((node) => {
    const rect = node.getBoundingClientRect();
    return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0;
  });
  expect(inside).toBe(true);
  await page.locator('#chatInput').fill('Describe these attachments.');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  expect(h.uploads.map((upload) => upload.name)).toEqual(['picture.png', 'clip.mp4']);
  expect(h.messages).toEqual([{message: 'Describe these attachments.', attachment_ids: ['chat_att_1', 'chat_att_2']}]);
  expect(h.errors).toEqual([]);
});

test('an upload failure keeps the message and image available for a retry', async ({page}) => {
  const h = await setup(page, {uploadFailure: true});
  await page.locator('#chatFileInput').setInputFiles(picture);
  await page.locator('#chatInput').fill('Describe the image.');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.getByRole('button', {name: 'Retry upload of picture.png', exact: true})).toBeVisible();
  await expect(page.locator('#chatInput')).toHaveValue('Describe the image.');
  expect(h.messages).toHaveLength(0);
  await page.getByRole('button', {name: 'Retry upload of picture.png', exact: true}).click();
  await expect(page.locator('#chatFileTray .chat-file-status')).toHaveText('Uploaded · ready to send');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  expect(h.uploads).toHaveLength(2);
  expect(h.messages).toEqual([{message: 'Describe the image.', attachment_ids: ['chat_att_2']}]);
  expect(h.errors).toEqual([]);
});

test('retrying a failed chat uses the uploaded file receipt again', async ({page}) => {
  const h = await setup(page, {chatFailure: true});
  await page.locator('#chatFileInput').setInputFiles(document);
  await page.locator('#chatInput').fill('Read the notes.');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeVisible();
  await expect(page.locator('#chatInput')).toHaveValue('Read the notes.');
  await expect(page.locator('#chatFileAttachBtn')).toBeEnabled();
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  expect(h.uploads).toHaveLength(1);
  expect(h.messages).toHaveLength(2);
  expect(h.messages[1]).toEqual(h.messages[0]);
  expect(h.errors).toEqual([]);
});

test('a pending animation retains its prompt ID without restoring a duplicate send-ready job', async ({page}) => {
  const h = await setup(page, {animationPending: true});
  await page.locator('#chatFileInput').setInputFiles(picture);
  await page.locator('#chatInput').fill('/skill animation make the water ripple');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  await expect(page.locator('#chatInput')).toHaveValue('');
  await expect(page.getByLabel('Animation job status')).toContainText('comfy-pending-123');
  await expect(page.getByLabel('Animation job status')).toContainText('before submitting another render');
  await expect(page.locator('#animationArtifactTray video')).toHaveCount(0);
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  expect(h.messages).toHaveLength(1);
  expect(h.uploads).toHaveLength(1);
  expect(h.errors).toEqual([]);
});

test('dropping files and pasting an image add them to the same pending tray', async ({page}) => {
  const h = await setup(page);
  await page.locator('#chatForm').evaluate((form) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(['Video fixture'], 'dropped.mp4', {type: 'video/mp4'}));
    form.dispatchEvent(new DragEvent('dragenter', {dataTransfer: transfer, bubbles: true, cancelable: true}));
    form.dispatchEvent(new DragEvent('drop', {dataTransfer: transfer, bubbles: true, cancelable: true}));
  });
  await page.locator('#chatInput').evaluate((input) => {
    const clipboard = new DataTransfer();
    clipboard.items.add(new File(['Image fixture'], 'pasted.png', {type: 'image/png'}));
    input.dispatchEvent(new ClipboardEvent('paste', {clipboardData: clipboard, bubbles: true, cancelable: true}));
  });
  await expect(page.locator('#chatFileTray .chat-file-chip')).toHaveCount(2);
  await expect(page.locator('#chatFileTray .chat-file-name')).toHaveText(['dropped.mp4', 'pasted.png']);
  expect(h.uploads).toHaveLength(0);
  expect(h.errors).toEqual([]);
});

test('mixed ZoeVoiceGen audio and general files stay pending until the owner chooses one workflow', async ({page}) => {
  const h = await setup(page);
  await page.locator('#chatFileInput').setInputFiles(picture);
  await page.locator('#chatAttachmentInput').setInputFiles({name: 'source.wav', mimeType: 'audio/wav', buffer: Buffer.from('Audio fixture')});
  await page.locator('#chatInput').fill('Describe the image.');
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray .chat-file-summary')).toContainText('Send the ZoeVoiceGen audio separately');
  await expect(page.locator('#chatInput')).toHaveValue('Describe the image.');
  await expect(page.locator('#chatAttachmentTray')).toBeVisible();
  expect(h.uploads).toHaveLength(0);
  expect(h.messages).toHaveLength(0);
  const separated = await page.evaluate(() => {
    const audio = document.getElementById('chatAttachmentTray').getBoundingClientRect();
    const files = document.getElementById('chatFileTray').getBoundingClientRect();
    return audio.bottom <= files.top;
  });
  expect(separated).toBe(true);
  await page.getByRole('button', {name: 'Remove source.wav', exact: true}).click();
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  expect(h.messages).toHaveLength(1);
  expect(h.errors).toEqual([]);
});

test('a file can be sent without requiring extra message text', async ({page}) => {
  const h = await setup(page);
  await page.locator('#chatFileInput').setInputFiles(document);
  await page.getByRole('button', {name: 'Send', exact: true}).click();
  await expect(page.locator('#chatFileTray')).toBeHidden();
  expect(h.messages).toEqual([{message: '', attachment_ids: ['chat_att_1']}]);
  expect(h.errors).toEqual([]);
});
