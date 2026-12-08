const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const app = fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/app.js'), 'utf8');
function section(start, end) {
  const a = app.indexOf(start), b = app.indexOf(end, a + start.length);
  assert.ok(a >= 0 && b > a, `missing section ${start}`);
  return app.slice(a, b);
}
const declarations = app.match(/^let (?:speechRevision|speechActive|speechStarted|speechEventTail) = .*;$/gm);
assert.equal(declarations.length, 4);
const source = declarations.join('\n') + '\n' + section('async function postEvent(', 'function gesture(') +
  section('function speak(text)', 'async function cancelPendingReply(') +
  '\nthis.api = {speak, interruptZoeSpeech, drained: () => speechEventTail};';
const tick = () => new Promise(resolve => setImmediate(resolve));
function fixture() {
  const classes = new Set(), requests = [], utterances = [], states = [], listeners = {};
  const synth = {speak(u) { utterances.push(u); }, cancel() { listeners['zoevoice:cancel']?.(); }};
  class Utterance { constructor(text) { this.text = text; } }
  const ctx = {
    window: {speechSynthesis: synth, SpeechSynthesisUtterance: Utterance, addEventListener(name, cb) { listeners[name] = cb; }},
    speechSynthesis: synth, SpeechSynthesisUtterance: Utterance,
    avatar: {classList: classes}, wakeListener: null, acousticMonitor: null,
    acousticInterruptEnabled: false, conversation: {speechPending() {}, speechFinished() {}},
    holdAttention() {}, showBubble() {}, chooseVoice() { return null; },
    eventRevision: 0, statusRevision: 0, setStatus(state) { states.push(state); },
    fetch(url, options) {
      assert.equal(url, '/api/avatar/event');
      const body = JSON.parse(options.body);
      return new Promise((resolve, reject) => requests.push({body, reject, resolve: () => resolve({json: async () => ({avatar: {speaking: body.event_type === 'speak_started'}})})}));
    }
  };
  classes.remove = classes.delete.bind(classes);
  vm.runInNewContext(source, ctx);
  return {...ctx.api, synth, classes, requests, utterances, states};
}
async function settle(f, count) {
  for (let i = 0; i < count; i++) { await tick(); assert.ok(f.requests[i]); f.requests[i].resolve(); }
  await f.drained();
}
test('duplicate starts and finishes emit one ordered pair, without speech text', async () => {
  const f = fixture(); f.speak('private response'); const u = f.utterances[0];
  u.onstart(); u.onstart(); assert.ok(f.classes.has('speaking'));
  u.onend(); u.onend(); assert.ok(!f.classes.has('speaking'));
  await settle(f, 2);
  assert.deepEqual(f.requests.map(r => r.body), [{event_type:'speak_started'}, {event_type:'speak_finished'}]);
  assert.deepEqual(f.states, [{speaking:false}]);
});
test('replacement clears old animation immediately and orders new start after finish', async () => {
  const f = fixture(); f.speak('first'); const old = f.utterances[0]; old.onstart(); await tick();
  f.speak('second'); assert.ok(!f.classes.has('speaking')); const next = f.utterances[1];
  old.onstart(); old.onend(); next.onstart(); assert.ok(f.classes.has('speaking')); next.onend();
  assert.equal(f.requests.length, 1); await settle(f, 4);
  assert.deepEqual(f.requests.map(r => r.body.event_type), ['speak_started','speak_finished','speak_started','speak_finished']);
  assert.deepEqual(f.states, [{speaking:false}]);
});
test('external cancel stops animation and queues exactly one finish', async () => {
  const f = fixture(); f.speak('reply'); const u = f.utterances[0]; u.onstart();
  f.synth.cancel(); f.synth.cancel(); u.onend(); assert.ok(!f.classes.has('speaking'));
  await settle(f, 2); assert.equal(f.requests.length, 2);
  assert.deepEqual(f.states, [{speaking:false}]);
});
test('error before playback start does not emit false speaking events', async () => {
  const f = fixture(); f.speak('reply'); f.utterances[0].onerror(); await f.drained();
  assert.equal(f.requests.length, 0); assert.ok(!f.classes.has('speaking'));
});
test('failed start notification does not strand finish notification', async () => {
  const f = fixture(); f.speak('reply'); f.utterances[0].onstart(); f.interruptZoeSpeech();
  await tick(); f.requests[0].reject(Error('network failure')); await tick();
  assert.equal(f.requests[1].body.event_type, 'speak_finished'); f.requests[1].resolve(); await f.drained();
  assert.ok(!f.classes.has('speaking'));
});
