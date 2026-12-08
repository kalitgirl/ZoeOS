const test = require('node:test');
const assert = require('node:assert/strict');
const {Detector} = require('../zoeos_ui/web/zoespeech-barge-in.js');

const rate = 24000;
function block(level, count = 2400) {
  return Float32Array.from({length:count}, (_,i) => (i % 2 ? level : -level));
}
function calibrate(d, level = .008) {
  for (let i=0; i<7; i++) assert.equal(d.push(block(level)), false);
}
test('quiet background and initial playback are not interrupts', () => {
  const d = new Detector(rate);
  calibrate(d, .015);
  for (let i=0; i<30; i++) assert.equal(d.push(block(.012)), false);
});
test('short transient does not fire; sustained higher energy fires once', () => {
  const d = new Detector(rate);
  calibrate(d);
  assert.equal(d.push(block(.2)), false);
  assert.equal(d.push(block(.005)), false);
  for (let i=0; i<3; i++) assert.equal(d.push(block(.15)), false);
  assert.equal(d.push(block(.15)), true);
  assert.equal(d.push(block(.15)), false);
});
test('steady stronger playback residue raises the trigger threshold', () => {
  const d = new Detector(rate);
  calibrate(d,.08);
  for (let i=0; i<20; i++) assert.equal(d.push(block(.12)), false);
});
test('DC offset does not count as acoustic energy', () => {
  const d = new Detector(rate);
  calibrate(d);
  for (let i=0; i<10; i++) assert.equal(d.push(new Float32Array(2400).fill(.3)), false);
});
test('unsupported sample rates rejected', () => {
  assert.throws(() => new Detector(0));
  assert.throws(() => new Detector(Infinity));
});
