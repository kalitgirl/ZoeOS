const test=require('node:test');
const assert=require('node:assert/strict');
const {Encoder}=require('../zoeos_ui/web/zoespeech-keyword.js');
test('16 kHz output, aligned 320ms packets and little endian PCM',()=>{
  const packets=[];const encoder=new Encoder(48000,p=>packets.push(p));
  encoder.push(new Float32Array(48000).fill(.25));
  assert.equal(packets.length,3);
  for(const p of packets){assert.equal(p.byteLength,10240);assert.equal(new DataView(p).getInt16(0,true),8192);}
});
test('fractional rate and irregular capture block sizes preserve frame count',()=>{
  const packets=[];const encoder=new Encoder(44100,p=>packets.push(p));
  for(let i=0;i<44100;i+=137)encoder.push(new Float32Array(Math.min(137,44100-i)).fill(-1));
  assert.equal(packets.length,3);assert.equal(new DataView(packets[0]).getInt16(0,true),-32768);
});
test('invalid rates are rejected',()=>{assert.throws(()=>new Encoder(8000,()=>{}));});
