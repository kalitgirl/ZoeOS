const test = require('node:test');
const assert = require('node:assert/strict');
const {EndpointDetector} = require('../zoeos_ui/web/zoespeech-endpoint.js');
const audio = (rate, seconds, value=0) => new Float32Array(Math.round(rate*seconds)).fill(value);
const rate=16000;

test('initial silence and isolated short clicks do not end a turn', () => {
  const d=new EndpointDetector(rate,{adaptive:true});
  assert.equal(d.push(audio(rate,3)),false);
  for(let i=0;i<5;i++) {
    assert.equal(d.push(audio(rate,.05,.2)),false);
    assert.equal(d.push(audio(rate,.5)),false);
  }
  assert.equal(d.snapshot().seenVoice,false);
});

test('ordinary speech ends at 1.2 seconds of sustained silence', () => {
  const d=new EndpointDetector(rate,{adaptive:true});
  assert.equal(d.push(audio(rate,.4,.1)),false);
  assert.equal(d.push(audio(rate,1.19)),false);
  assert.equal(d.push(audio(rate,.01)),true);
  assert.equal(d.snapshot().endpointSeconds,1.2);
});

test('resumed speech extends the allowance to 1.6 seconds', () => {
  const d=new EndpointDetector(rate,{adaptive:true});
  d.push(audio(rate,.4,.1)); d.push(audio(rate,.7));
  d.push(audio(rate,.15,.1));
  assert.equal(d.snapshot().pauseCount,1);
  assert.equal(d.snapshot().endpointSeconds,1.6);
  assert.equal(d.push(audio(rate,1.2)),false);
  assert.equal(d.push(audio(rate,.4)),true);
});

test('multiple pauses extend the allowance only to 2.4 seconds', () => {
  const d=new EndpointDetector(rate,{adaptive:true}); d.push(audio(rate,.4,.1));
  for(let i=0;i<8;i++) {
    assert.equal(d.push(audio(rate,.6)),false);
    assert.equal(d.push(audio(rate,.2,.1)),false);
  }
  assert.equal(d.snapshot().pauseCount,3);
  assert.equal(d.snapshot().endpointSeconds,2.4);
  assert.equal(d.push(audio(rate,2.39)),false);
  assert.equal(d.push(audio(rate,.01)),true);
});

test('brief resumed clicks do not increase adaptive pause allowance', () => {
  const d=new EndpointDetector(rate,{adaptive:true});
  d.push(audio(rate,.4,.1)); d.push(audio(rate,.6)); d.push(audio(rate,.05,.1));
  assert.equal(d.snapshot().pauseCount,0);
  assert.equal(d.push(audio(rate,1.2)),true);
});

test('fixed mode remains compatible with the 1.2 second policy', () => {
  const d=new EndpointDetector(rate); d.push(audio(rate,.4,.1));
  d.push(audio(rate,.9)); d.push(audio(rate,.2,.1));
  assert.equal(d.snapshot().pauseCount,0);
  assert.equal(d.push(audio(rate,1.2)),true);
});

test('audio packet size does not change endpoint detection', () => {
  const data=new Float32Array(rate*4);
  data.fill(.1,0,rate*.4); data.fill(.1,rate*1.1,rate*1.3);
  const whole=new EndpointDetector(rate,{adaptive:true}); whole.push(data);
  for(const size of [1,127,2048,8192]) {
    const d=new EndpointDetector(rate,{adaptive:true});
    for(let i=0;i<data.length;i+=size) d.push(data.subarray(i,i+size));
    assert.deepEqual(d.snapshot(),whole.snapshot());
  }
});

test('supported sample rates use the same timing', () => {
  for(const sr of [8000,16000,24000,44100,48000,96000]) {
    const d=new EndpointDetector(sr,{adaptive:true});
    d.push(audio(sr,.4,.1)); d.push(audio(sr,.6)); d.push(audio(sr,.2,.1));
    assert.equal(d.snapshot().endpointSeconds,1.6);
    assert.equal(d.push(audio(sr,1.59)),false);
    assert.equal(d.push(audio(sr,.01)),true);
  }
});

test('non-finite samples cannot trigger speech and endpoint latches', () => {
  const d=new EndpointDetector(rate,{adaptive:true});
  assert.equal(d.push(audio(rate,1,NaN)),false);
  d.push(audio(rate,.4,.1)); assert.equal(d.push(audio(rate,1.2)),true);
  assert.equal(d.push(audio(rate,.5,.1)),true);
  assert.equal(d.snapshot().ended,true);
  for(const bad of [0,NaN,Infinity,1000]) assert.throws(()=>new EndpointDetector(bad));
});
