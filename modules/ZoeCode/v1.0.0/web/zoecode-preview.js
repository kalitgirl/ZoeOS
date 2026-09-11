(function attachZoeCodePreview(root, factory) {
  const api = factory();
  root.ZoeCodePreviewUI = api;
  if (typeof module === 'object' && module.exports) module.exports = api;
}(typeof globalThis === 'object' ? globalThis : window, () => {
  const asText = (value, fallback = '') => (
    typeof value === 'string' || typeof value === 'number' ? String(value) : fallback
  );

  function format(data) {
    const preview = data?.execution_receipt?.result_summary || data?.preview;
    if (!preview || preview.mode !== 'preview_only') return null;

    const diffs = Array.isArray(preview.diffs) ? preview.diffs : [];
    const tests = Array.isArray(preview.test_preview) ? preview.test_preview : [];
    const files = diffs.map((item) => asText(item?.path)).filter(Boolean);
    const testIds = tests.map((item) => asText(item?.test_id)).filter(Boolean);
    const hostApply = preview?.host_apply;
    const requestId = asText(hostApply?.request_id || preview.request_id);
    const canApply = Boolean(hostApply?.available === true && hostApply?.confirmation_required === true && requestId);
    return Object.freeze({
      status: `${asText(preview.request_id, 'ZoeCode preview')} · ${canApply ? 'ready for your review' : 'no files changed'}`,
      summary: asText(preview.implementation_summary, 'A read-only code proposal is ready for review.'),
      files: files.length ? files.join(', ') : 'No file proposals',
      tests: testIds.length ? `${testIds.join(', ')} (not executed)` : 'None',
      diff: diffs.map((item) => asText(item?.unified_diff)).filter(Boolean).join('\n'),
      requestId,
      canApply,
    });
  }

  function render(data, nodes) {
    const view = format(data);
    if (!view || !nodes) return false;
    nodes.status.textContent = view.status;
    nodes.summary.textContent = view.summary;
    nodes.files.textContent = view.files;
    nodes.tests.textContent = view.tests;
    nodes.diff.textContent = view.diff;
    if (nodes.apply) {
      nodes.apply.hidden = !view.canApply;
      nodes.apply.disabled = !view.canApply;
      nodes.apply.dataset.requestId = view.requestId;
    }
    nodes.panel.hidden = false;
    return true;
  }

  function close(panel) {
    if (panel) panel.hidden = true;
  }

  function shouldSubmit(event) {
    return Boolean(
      event
      && event.key === 'Enter'
      && !event.shiftKey
      && !event.isComposing
    );
  }

  return Object.freeze({ close, format, render, shouldSubmit });
}));
