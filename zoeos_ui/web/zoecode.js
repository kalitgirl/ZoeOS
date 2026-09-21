(() => {
  const panel = document.querySelector('#zoecodePanel');
  const content = document.querySelector('#zoecodeContent');
  const status = document.querySelector('#zoecodeStatus');
  const applyButton = document.querySelector('#zoecodeApply');
  const closeButton = document.querySelector('#zoecodeClose');
  let activeRequestId = null;

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  async function api(path, body) {
    const response = await fetch(path, {
      method: body ? 'POST' : 'GET',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
      credentials: 'same-origin',
    });
    let result;
    try {
      result = await response.json();
    } catch (_error) {
      result = { ok: false, error: 'invalid_server_response' };
    }
    if (!response.ok) {
      const error = new Error(result.error || `request_failed_${response.status}`);
      error.status = response.status;
      throw error;
    }
    return result;
  }

  function setStatus(message, kind = '') {
    status.textContent = message;
    status.dataset.kind = kind;
  }

  function renderPreview(preview) {
    content.replaceChildren();
    const summary = node('section', 'zoecode-summary');
    summary.append(
      node('strong', '', preview.implementation_summary || 'Proposed code change'),
      node('small', '', `${preview.diffs.length} file(s) · preview only · nothing has been written`),
    );
    content.append(summary);

    for (const diff of preview.diffs || []) {
      const article = node('article', 'zoecode-diff');
      const header = node('header');
      header.append(node('b', '', diff.path), node('span', '', diff.operation));
      article.append(header, node('pre', '', diff.unified_diff));
      content.append(article);
    }

    const tests = node('section', 'zoecode-tests');
    tests.append(node('b', '', 'Staged checks'));
    for (const item of preview.test_preview || []) {
      tests.append(node('span', '', `${item.test_id}: ${item.description}`));
    }
    content.append(tests);
    activeRequestId = preview.request_id;
    applyButton.disabled = !preview.apply_supported;
    setStatus('Review every diff. Apply will stage and test before touching the workspace.', 'ready');
  }

  async function previewPrompt(prompt, declaredPaths = null) {
    panel.hidden = false;
    applyButton.disabled = true;
    activeRequestId = null;
    content.replaceChildren(node('p', 'zoecode-loading', 'Zoe is reading the repository and preparing a bounded proposal…'));
    setStatus('Local model only · no API key · no cloud fallback', 'working');
    try {
      const result = await api('/api/coding/preview', {
        prompt,
        declared_paths: declaredPaths,
      });
      renderPreview(result);
    } catch (error) {
      content.replaceChildren(node('p', 'zoecode-error', error.status === 401
        ? 'Owner session required. Open the private ZoeCode URL printed by the ZoeOS server.'
        : `Preview failed: ${error.message}`));
      setStatus('No files were changed.', 'failed');
    }
  }

  async function applyActive() {
    if (!activeRequestId) return;
    if (!window.confirm('Apply this exact proposal after staged validation?')) return;
    applyButton.disabled = true;
    setStatus('Validating in a disposable staging copy…', 'working');
    try {
      const result = await api('/api/coding/apply', {
        request_id: activeRequestId,
        confirmed: true,
      });
      const paths = (result.committed_paths || []).join(', ') || 'no files';
      activeRequestId = null;
      if (result.receipt?.state === 'retention_failed' || result.evolution_registration?.state === 'retention_failed') {
        setStatus(`Files applied: ${paths}. The execution record could not be saved. Do not apply again; check the host's storage.`, 'warning');
      } else {
        setStatus(`Applied and verified: ${paths}`, 'success');
      }
    } catch (error) {
      setStatus(`Apply stopped safely: ${error.message}`, 'failed');
    }
  }

  applyButton.addEventListener('click', applyActive);
  closeButton.addEventListener('click', () => { panel.hidden = true; });
  window.ZoeCodeUI = { previewPrompt };
})();
