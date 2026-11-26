const test = require('node:test');
const assert = require('node:assert/strict');
const {Detector} = require('../zoeos_ui/web/zoespeech-barge-in.js');
const rate = 24000;
const block = (level, n=2400) => Float32Array.from({length:n},(_,i)=>i%2 ? level : -level);
function ready(level=.008) {
  const d = new Detector(rate);
  for(let i=0;i<7;i++) assert.equal(d.push(block(level)),false);
  return d;
}
function three(d) {for(let i=0;i<3;i++) assert.equal(d.push(block(.15)),false);}
function restart(d, bad) {
  three(d); assert.equal(d.push(bad),false);
  three(d); assert.equal(d.push(block(.15)),true);
}
test('clipped overload cannot interrupt even when sustained',()=>{
  const d=ready();for(let i=0;i<20;i++) assert.equal(d.push(block(1)),false);
  three(d); assert.equal(d.push(block(.15)),true);
});
test('clipped block breaks continuity',()=>restart(ready(),block(.99)));
test('nonfinite sample breaks continuity',()=>{const b=block(.15);b[1]=NaN;restart(ready(),b);});
test('out of range sample breaks continuity',()=>{const b=block(.15);b[1]=1.1;restart(ready(),b);});
test('empty or missing block breaks continuity',()=>{restart(ready(),new Float32Array());restart(ready(),null);});
test('oversized packet cannot trigger or contribute',()=>restart(ready(),block(.2,7201)));
test('bad calibration packets do not advance calibration or raise noise',()=>{
  const d=new Detector(rate);for(let i=0;i<10;i++)assert.equal(d.push(block(1)),false);
  assert.equal(d.calibration,0);assert.equal(d.noise,0);
  for(let i=0;i<7;i++)assert.equal(d.push(block(.008)),false);
  three(d);assert.equal(d.push(block(.15)),true);
});
test('five percent clipped boundary is rejected',()=>{
  const b=block(.15);for(let i=0;i<120;i++)b[i]=1;restart(ready(),b);
});
test('isolated clipped sample is tolerated',()=>{
  const d=ready(),b=block(.15);b[0]=1;
  for(let i=0;i<3;i++)assert.equal(d.push(b),false);assert.equal(d.push(b),true);
});
test('2048 sample worklet packets accepted at 8 kHz',()=>{
  const d=new Detector(8000);for(let i=0;i<3;i++)assert.equal(d.push(block(.008,2048)),false);
  assert.equal(d.push(block(.15,2048)),false);assert.equal(d.push(block(.15,2048)),true);
  assert.equal(d.push(block(.15,2048)),false);
});
