const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/zoespeech-live.js'), 'utf8');
function deferred() {
  let resolve;
  const promise = new Promise(r => { resolve = r; });
  return {promise, resolve};
}
const tick = () => new Promise(resolve => setImmediate(resolve));
function fixture({failDisconnect = false, delayedStream = false} = {}) {
  const timers = new Map(), requests = [], texts = [], ends = [];
  let id = 0, worklet, closeCount = 0, trackStops = 0, disconnected = 0;
  const mic = deferred();
  const track = {stop() { trackStops++; }, addEventListener() {}};
  const stream = {getTracks: () => [track]};
  const connection = () => ({connect() {}, disconnect() { disconnected++; if (failDisconnect) throw Error('disconnect'); }});
  class Audio {
    constructor() { this.sampleRate = 8000; this.state = 'running'; this.audioWorklet = {addModule: async () => {}}; }
    async resume() {}
    createMediaStreamSource() { return connection(); }
    createGain() { return {...connection(), gain: {value: 1}}; }
    async close() { closeCount++; this.state = 'closed'; }
  }
  class Worklet {
    constructor() { worklet = this; this.port = {postMessage() {}}; Object.assign(this, connection()); }
  }
  const sandbox = {module: {exports: {}}, AudioContext: Audio, AudioWorkletNode: Worklet,
    navigator: {mediaDevices: {getUserMedia: () => delayedStream ? mic.promise : Promise.resolve(stream)}},
    AbortController, setTimeout(fn, ms) { timers.set(++id, {fn, ms}); return id; },
    clearTimeout(key) { timers.delete(key); }, fetch(url, opts) { const d = deferred(); requests.push({...d, opts}); return d.promise; }};
  vm.runInNewContext(source, sandbox);
  const ctrl = new AbortController();
  const start = () => sandbox.module.exports.start({signal: ctrl.signal, onText: t => texts.push(t),
    onStatus() {}, onEnd: (msg, meta) => ends.push({msg, complete: meta.complete})});
  return {start, ctrl, requests, texts, ends, mic, stream, stats: () => ({closeCount, trackStops, disconnected}),
    emit(data) { worklet.port.onmessage({data}); },
    fire(ms) { const entry = [...timers].find(([, t]) => t.ms === ms); assert.ok(entry); timers.delete(entry[0]); entry[1].fn(); }};
}
const speech = () => new Float32Array(32000).fill(.2);
const result = text => ({ok: true, provider: 'zoespeech_local', text});
test('timeout is terminal even if fetch ignores abort', async () => {
  const f = fixture(); await f.start(); f.emit({samples: speech()}); f.emit({samples: speech()});
  f.fire(90000); assert.equal(f.ends.length, 1); assert.equal(f.ends[0].complete, false);
  assert.equal(f.requests[0].opts.signal.aborted, true);
  f.requests[0].resolve({ok: true, json: async () => result('late')}); await tick();
  assert.deepEqual(f.texts, []); assert.equal(f.requests.length, 1); assert.equal(f.ends.length, 1);
});
test('timeout during JSON decoding suppresses late text', async () => {
  const f = fixture(); await f.start(); f.emit({samples: speech()}); const body = deferred();
  f.requests[0].resolve({ok: true, json: () => body.promise}); await tick(); f.fire(90000);
  body.resolve(result('late body')); await tick(); assert.deepEqual(f.texts, []); assert.equal(f.ends.length, 1);
});
test('normal capture drain releases each resource once', async () => {
  const f = fixture(); await f.start(); f.emit({samples: speech(), done: true});
  f.requests[0].resolve({ok: true, json: async () => result('hello')}); await tick();
  assert.deepEqual(f.texts, ['hello']); assert.equal(f.ends[0].complete, true);
  assert.deepEqual(f.stats(), {closeCount: 1, trackStops: 1, disconnected: 3});
});
test('cleanup failures do not suppress terminal notification', async () => {
  const f = fixture({failDisconnect: true}); const session = await f.start(); session.cancel(); session.cancel();
  assert.equal(f.ends.length, 1); assert.deepEqual(f.stats(), {closeCount: 1, trackStops: 1, disconnected: 3});
});
test('microphone granted after cancellation is released', async () => {
  const f = fixture({delayedStream: true}); const startup = f.start(); await tick(); f.ctrl.abort();
  f.mic.resolve(f.stream); await assert.rejects(startup, /cancelled/);
  assert.equal(f.ends.length, 1); assert.equal(f.stats().closeCount, 1); assert.equal(f.stats().trackStops, 1);
});
test('explicit cancellation suppresses late body even without timeout', async () => {
  const f = fixture(); const session = await f.start(); f.emit({samples: speech()}); const body = deferred();
  f.requests[0].resolve({ok: true, json: () => body.promise}); await tick(); session.cancel();
  body.resolve(result('late')); await tick(); assert.deepEqual(f.texts, []); assert.equal(f.ends.length, 1);
});
