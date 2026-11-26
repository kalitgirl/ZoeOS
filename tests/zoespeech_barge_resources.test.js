const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoespeech-barge-in.js'),'utf8');
function deferred() { let resolve, reject; const promise = new Promise((a,b)=>{resolve=a;reject=b;}); return {promise,resolve,reject}; }
function fixture({permission,worklet,resume,echo=true,brokenDisconnect=false}={}) {
  let timerId=0, failures=0, interrupts=0, closes=0, stops=0, removals=0, node, requests=0;
  const timers=new Map(), listeners=new Map();
  const track={stop(){stops++;},getSettings:()=>({echoCancellation:echo}),addEventListener:(k,v)=>listeners.set(k,v),removeEventListener(k){removals++;listeners.delete(k);}};
  const stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
  class AudioContext {
    constructor(){this.state='running';this.sampleRate=24000;this.destination={};this.audioWorklet={addModule:()=>worklet?.promise??Promise.resolve()};}
    resume(){return resume?.promise??Promise.resolve();}
    close(){closes++;this.state='closed';return Promise.resolve();}
    createMediaStreamSource(){return {connect(){},disconnect(){if(brokenDisconnect)throw Error('source');}};}
    createGain(){return {gain:{},connect(){},disconnect(){if(brokenDisconnect)throw Error('gain');}};}
  }
  class AudioWorkletNode {constructor(){node=this;this.port={};} connect(){} disconnect(){if(brokenDisconnect)throw Error('node');}}
  const box={AudioContext,AudioWorkletNode,navigator:{mediaDevices:{getUserMedia(){requests++;return permission?.promise??Promise.resolve(stream);}}},setTimeout(fn,ms){timers.set(++timerId,{fn,ms});return timerId;},clearTimeout(id){timers.delete(id);},module:{exports:{}}};
  vm.runInNewContext(source,box);
  const controller=new AbortController();
  const start=()=>box.module.exports.start({signal:controller.signal,onInterrupt(){interrupts++;},onFailure(){failures++;}});
  const expire=ms=>{const entry=[...timers].find(([,v])=>v.ms===ms);assert.ok(entry);timers.delete(entry[0]);entry[1].fn();};
  return {controller,start,stream,expire,timers,listeners,counts:()=>({failures,interrupts,closes,stops,removals,requests}),node:()=>node};
}
const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve();};
function block(level){return Float32Array.from({length:2400},(_,i)=>i%2?level:-level);}
test('startup deadline stops late permission stream without duplicate notification',async()=>{
  const permission=deferred(),f=fixture({permission});const pending=f.start();await flush();
  f.expire(15000);assert.equal(f.counts().failures,1);assert.equal(f.counts().closes,1);
  permission.resolve(f.stream);await assert.rejects(pending,/cancelled/);
  assert.equal(f.counts().stops,1);assert.equal(f.counts().failures,1);assert.equal(f.timers.size,0);
});
test('aborting permission startup disposes late stream without failure event',async()=>{
  const permission=deferred(),f=fixture({permission});const pending=f.start();await flush();f.controller.abort();
  permission.resolve(f.stream);await assert.rejects(pending,/cancelled/);
  assert.equal(f.counts().stops,1);assert.equal(f.counts().closes,1);assert.equal(f.counts().failures,0);
});
test('deadline during context resume prevents microphone request',async()=>{
  const resume=deferred(),f=fixture({resume});const pending=f.start();f.expire(15000);resume.resolve();
  await assert.rejects(pending,/cancelled/);assert.equal(f.counts().requests,0);assert.equal(f.counts().closes,1);
});
test('deadline during worklet load stops microphone before late worklet completion',async()=>{
  const worklet=deferred(),f=fixture({worklet});const pending=f.start();await flush();f.expire(15000);
  assert.equal(f.counts().stops,1);worklet.resolve();await assert.rejects(pending,/cancelled/);assert.equal(f.node(),undefined);
});
test('successful monitor replaces startup timer and stop is idempotent',async()=>{
  const f=fixture(),handle=await f.start();assert.deepEqual([...f.timers.values()].map(v=>v.ms),[60000]);
  handle.stop();handle.stop();f.controller.abort();assert.equal(f.counts().stops,1);assert.equal(f.counts().closes,1);assert.equal(f.timers.size,0);assert.equal(f.listeners.size,0);
});
test('cleanup survives disconnect exceptions and suppresses stale callbacks',async()=>{
  const f=fixture({brokenDisconnect:true}),handle=await f.start();const old=f.node().port.onmessage;
  handle.stop();old({data:{samples:block(.3)}});assert.equal(f.counts().stops,1);assert.equal(f.counts().closes,1);assert.equal(f.counts().interrupts,0);
});
test('echo cancellation unavailable rejects and releases capture',async()=>{
  const f=fixture({echo:false});await assert.rejects(f.start(),/echo_cancellation_not_confirmed/);assert.equal(f.counts().stops,1);assert.equal(f.counts().closes,1);assert.equal(f.timers.size,0);
});
test('track end reports one failure and releases resources',async()=>{
  const f=fixture();await f.start();const ended=f.listeners.get('ended'),failed=f.node().onprocessorerror;ended();failed();assert.equal(f.counts().failures,1);assert.equal(f.counts().stops,1);assert.equal(f.counts().closes,1);
});
test('sustained acoustic energy stops before reporting interrupt, exactly once',async()=>{
  const f=fixture();await f.start();const receive=f.node().port.onmessage;
  for(let i=0;i<7;i++)receive({data:{samples:block(.008)}});
  for(let i=0;i<5;i++)receive({data:{samples:block(.15)}});
  assert.equal(f.counts().interrupts,1);assert.equal(f.counts().stops,1);assert.equal(f.counts().failures,0);assert.equal(f.timers.size,0);
});
test('monitor lifetime expiry cleans up without interrupt',async()=>{
  const f=fixture();await f.start();f.expire(60000);assert.equal(f.counts().stops,1);assert.equal(f.counts().interrupts,0);assert.equal(f.counts().failures,0);
});
