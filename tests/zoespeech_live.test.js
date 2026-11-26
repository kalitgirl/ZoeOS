const test = require('node:test');
const assert = require('node:assert/strict');
const {Windows, wav} = require('../zoeos_ui/web/zoespeech-live.js');

test('mono PCM WAV has correct little endian metadata and clipping', () => {
  const bytes = wav(Float32Array.of(-2, 0, 2), 24000);
  const view = new DataView(bytes);
  assert.equal(Buffer.from(bytes).subarray(0,4).toString(), 'RIFF');
  assert.equal(view.getUint32(24,true), 24000);
  assert.equal(view.getUint16(22,true), 1);
  assert.equal(view.getUint32(40,true), 6);
  assert.equal(view.getInt16(44,true), -32768);
  assert.equal(view.getInt16(48,true), 32767);
});
test('continuous speech emits bounded consecutive windows before stop', () => {
  const out = [];
  const window = new Windows(8000, bytes => out.push(bytes));
  window.push(new Float32Array(8000 * 9).fill(.2));
  assert.equal(out.length, 2);
  assert.equal(out[0].byteLength, 44 + 64000);
  window.flush();
  assert.equal(out.length, 3);
  assert.equal(out[2].byteLength, 44 + 16000);
});
test('silence is discarded and a speech pause commits a window', () => {
  const out = [];
  const window = new Windows(8000, bytes => out.push(bytes));
  window.push(new Float32Array(32000));
  assert.equal(out.length, 0);
  window.push(new Float32Array(8000).fill(.1));
  window.push(new Float32Array(5000));
  assert.equal(out.length, 1);
  window.flush();
  assert.equal(out.length, 1);
});

test('cloud encoder produces ordered 24 kHz mono PCM packets from 48 kHz', () => {
  const {pcmEncoder} = require('../zoeos_ui/web/zoespeech-cloud-live.js');
  const packets = [];
  const encoder = pcmEncoder(48000, data => packets.push(Buffer.from(data,'base64')));
  encoder.push(new Float32Array(48000).fill(0.25));
  assert.equal(packets.length, 2);
  assert.equal(packets[0].length, 24000);
  assert.equal(packets[0].readInt16LE(0), 8191);
  encoder.flush();
  assert.equal(packets.length, 2);
});

test('cloud endpoint detector ignores initial silence and short clicks', () => {
  const {EndpointDetector} = require('../zoeos_ui/web/zoespeech-cloud-live.js');
  const vad = new EndpointDetector(24000);
  assert.equal(vad.push(new Float32Array(48000)), false);
  assert.equal(vad.push(new Float32Array(1200).fill(.2)), false);
  assert.equal(vad.push(new Float32Array(48000)), false);
});
test('cloud endpoint detector commits only after speech followed by sustained pause', () => {
  const {EndpointDetector} = require('../zoeos_ui/web/zoespeech-cloud-live.js');
  const vad = new EndpointDetector(24000);
  assert.equal(vad.push(new Float32Array(6000).fill(.2)), false);
  assert.equal(vad.push(new Float32Array(24000)), false);
  assert.equal(vad.push(new Float32Array(4800).fill(.2)), false);
  assert.equal(vad.push(new Float32Array(24000)), false);
  assert.equal(vad.push(new Float32Array(4800)), true);
});


test('cloud area resampling preserves fractional phase across blocks and clamps invalid samples', () => {
  const {pcmEncoder} = require('../zoeos_ui/web/zoespeech-cloud-live.js');
  const input = new Float32Array(44100).fill(0.25);
  input[123] = NaN;
  function encode(block) {
    const out = [], encoder = pcmEncoder(44100, data => out.push(Buffer.from(data, 'base64')));
    for (let i=0; i<input.length; i+=block) encoder.push(input.subarray(i, i+block));
    encoder.flush();
    return Buffer.concat(out);
  }
  const one = encode(44100), many = encode(127);
  assert.equal(one.length, 48000);
  assert.deepEqual(one, many);
  assert.equal(one.readInt16LE(0), 8191);
});
