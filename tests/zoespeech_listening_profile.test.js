const test = require('node:test');
const assert = require('node:assert/strict');
const {EndpointDetector,listeningProfile} = require('../zoeos_ui/web/zoespeech-endpoint.js');
const rate=16000;
const audio=(seconds,value=0)=>new Float32Array(Math.round(seconds*rate)).fill(value);
const detector=(timing,sensitivity='normal')=>new EndpointDetector(rate,{adaptive:true,profile:{timing,sensitivity}});

test('unknown profiles and inherited names fall back to defaults',()=>{
  for(const value of [null,{}, {timing:'constructor',sensitivity:'__proto__'}, {timing:42,sensitivity:[]}])
    assert.deepEqual(listeningProfile(value),{timing:'balanced',sensitivity:'normal'});
});
test('quick and patient profiles set explicit initial silence allowances',()=>{
  for(const [mode,seconds] of [['quick',.9],['balanced',1.2],['patient',2]]) {
    const d=detector(mode); d.push(audio(.4,.1));
    assert.equal(d.push(audio(seconds-.01)),false);
    assert.equal(d.push(audio(.01)),true);
  }
});
test('patient mode accommodates a long first pause and bounds adaptation',()=>{
  const d=detector('patient'); d.push(audio(.4,.1));
  for(let i=0;i<6;i++) { assert.equal(d.push(audio(1.5)),false); d.push(audio(.2,.1)); }
  assert.equal(d.snapshot().endpointSeconds,3.2);
  assert.equal(d.push(audio(3.19)),false); assert.equal(d.push(audio(.01)),true);
});
test('sensitive endpoint detects quieter synthetic activity than normal',()=>{
  const a=detector('balanced','sensitive'), b=detector('balanced');
  for(const d of [a,b]) d.push(audio(.4,.006));
  assert.equal(a.snapshot().seenVoice,true); assert.equal(b.snapshot().seenVoice,false);
});
test('noisy profile ignores low amplitude activity but detects stronger activity',()=>{
  const d=detector('balanced','noisy'); d.push(audio(1,.01));
  assert.equal(d.snapshot().seenVoice,false); d.push(audio(.4,.03));
  assert.equal(d.snapshot().seenVoice,true); assert.equal(d.push(audio(1.2)),true);
});
test('adaptive floor observes bounded initial quiet frames and rejects mild later noise',()=>{
  const d=detector('balanced','adaptive'); d.push(audio(.5,.007));
  assert.equal(d.noiseFrozen,true); assert.equal(d.noiseFrames.length,0);
  assert.ok(d.threshold>.000064 && d.threshold<=.000256);
  d.push(audio(.5,.01)); assert.equal(d.snapshot().seenVoice,false);
  d.push(audio(.4,.03)); assert.equal(d.snapshot().seenVoice,true);
  assert.equal(d.push(audio(1.2,.01)),true);
});
test('initial speech freezes adaptive floor without calibration delay',()=>{
  const d=detector('balanced','adaptive'); d.push(audio(.2,.02));
  assert.equal(d.snapshot().seenVoice,true); assert.equal(d.threshold,.000064);
  assert.equal(d.noiseFrozen,true); assert.equal(d.noiseFrames.length,0);
});
test('adaptive floor never leaks across captures or drops below default',()=>{
  const a=detector('balanced','adaptive'); a.push(audio(.5,.007));
  const b=detector('balanced','adaptive'); b.push(audio(.5));
  assert.equal(b.threshold,.000064); assert.notEqual(a.threshold,b.threshold);
});
test('profile is copied and packet sizes do not affect adaptive timing',()=>{
  const settings={timing:'patient',sensitivity:'adaptive'};
  const data=new Float32Array(rate*4); data.fill(.007,0,rate*.5); data.fill(.03,rate*.5,rate);
  const a=new EndpointDetector(rate,{adaptive:true,profile:settings}); a.push(data);
  const b=new EndpointDetector(rate,{adaptive:true,profile:settings}); settings.timing='quick';
  for(let i=0;i<data.length;i+=127) b.push(data.subarray(i,i+127));
  assert.deepEqual(b.snapshot(),a.snapshot()); assert.equal(b.threshold,a.threshold);
});
