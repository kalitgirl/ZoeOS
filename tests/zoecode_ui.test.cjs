const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function element() {
  return {
    textContent: '', dataset: {}, listeners: {},
    append() {}, replaceChildren() {},
    addEventListener(name, handler) { this.listeners[name] = handler; },
  };
}

for (const failure of ['receipt', 'handoff', null]) {
  test(`approved apply reports ${failure || 'successful retention'} without allowing replay`, async () => {
    const nodes = new Map();
    const preview = {request_id: 'reviewed-request', diffs: [], test_preview: [], apply_supported: true};
    const result = {ok: true, applied: true, committed_paths: ['app.py']};
    if (failure === 'receipt') result.receipt = {state: 'retention_failed'};
    if (failure === 'handoff') result.evolution_registration = {state: 'retention_failed'};
    let calls = 0;
    const context = {
      document: {
        querySelector(selector) {
          if (!nodes.has(selector)) nodes.set(selector, element());
          return nodes.get(selector);
        },
        createElement: element,
      },
      window: {confirm: () => true},
      fetch: async () => ({ok: true, json: async () => (++calls === 1 ? preview : result)}),
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/zoecode.js'), 'utf8'), context);
    await context.window.ZoeCodeUI.previewPrompt('Improve greeting');
    const button = nodes.get('#zoecodeApply');
    await button.listeners.click();
    const status = nodes.get('#zoecodeStatus');
    assert.equal(status.dataset.kind, failure ? 'warning' : 'success');
    assert.match(status.textContent, failure ? /Files applied: app.py.*Do not apply again/ : /Applied and verified: app.py/);
    assert.equal(button.disabled, true);
    await button.listeners.click();
    assert.equal(calls, 2, 'Completed execution must not be submitted twice');
  });
}
