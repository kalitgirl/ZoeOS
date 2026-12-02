const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/voice-output.js'),'utf8');

function fixture() {
  const timers=new Map(), audios=[], events=[], native=[];
  let next=0, requests=0, requestSignal, audioFailure=false, defer=false, resolveRequest;
  const synth={speak(u){native.push(u)},cancel(){}};
  class Audio {
    constructor(){audios.push(this);}
    play(){
      if(this.src?.startsWith('/api/voice/audio')&&audioFailure) {
        this.onerror?.();return Promise.reject(Error('play failed'));
      }
      return Promise.resolve();
    }
    pause(){}
    load(){}
    removeAttribute(){this.src='';}
  }
  const window={speechSynthesis:synth,dispatchEvent(e){events.push(e.type)}};
  const document={addEventListener(){},removeEventListener(){}};
  const response=(payload)=>({ok:true,json:async()=>payload});
  const payload={ok:true,audio_url:'/api/voice/audio?artifact_id=abc',artifact_id:'abc'};
  vm.runInNewContext(source,{
    window,document,Audio,AbortController,Date,
    CustomEvent:class{constructor(type,{detail}){this.type=type;this.detail=detail}},
    setTimeout(fn,ms){timers.set(++next,{fn,ms});return next;},
    clearTimeout(id){timers.delete(id);},
    fetch:async(url,options)=>{
      if(url==='/api/voice/health')return response({ok:true});
      requests++;requestSignal=options.signal;
      if(defer)return new Promise(resolve=>{resolveRequest=()=>resolve(response(payload));});
      return response(payload);
    }
  });
  const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve();};
  function utterance(){const calls={start:0,end:0,error:0};return {calls,u:{text:'Hello Zoe',volume:1,
    onstart(){calls.start++},onend(){calls.end++},onerror(){calls.error++}}};}
  return {window,synth,audios,events,native,timers,flush,utterance,
    failAudio(){audioFailure=true;},defer(){defer=true;},resolve(){resolveRequest();},
    signal:()=>requestSignal,requests:()=>requests,
    fire(ms){for(const [id,t] of [...timers])if(t.ms===ms){timers.delete(id);t.fn();}}};
}
test('server playback starts and completes exactly once',async()=>{
  const f=fixture();await f.flush();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();const audio=f.audios.at(-1), start=audio.onplaying,end=audio.onended;
  start();start();end();end();
  assert.deepEqual(calls,{start:1,end:1,error:0});assert.equal(f.native.length,0);
  assert.equal(f.timers.size,0);
});
test('audio error and rejected play promise cannot cause duplicate fallback',async()=>{
  const f=fixture();await f.flush();f.failAudio();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();assert.equal(f.native.length,1);
  u.onstart();u.onend();u.onend();
  assert.deepEqual(calls,{start:1,end:1,error:0});
});
test('cancel aborts TTS request and suppresses late audio',async()=>{
  const f=fixture();await f.flush();f.defer();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();assert.equal(f.requests(),1);
  f.synth.cancel();assert.equal(f.signal().aborted,true);f.resolve();await f.flush();
  assert.equal(f.audios.length,1);assert.equal(f.native.length,0);
  assert.deepEqual(calls,{start:0,end:0,error:0});
});
test('server request watchdog falls back once and native timeout completes with error',async()=>{
  const f=fixture();await f.flush();f.defer();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();f.fire(45000);
  assert.equal(f.signal().aborted,true);assert.equal(f.native.length,1);
  f.resolve();await f.flush();assert.equal(f.native.length,1);
  f.fire(15000);assert.deepEqual(calls,{start:0,end:0,error:1});assert.equal(f.timers.size,0);
});
test('late native callbacks cannot complete cancelled reply',async()=>{
  const f=fixture();await f.flush();f.failAudio();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();const end=u.onend;
  f.synth.cancel();end();u.onend();assert.deepEqual(calls,{start:0,end:0,error:0});
});
test('server error after playback started must not repeat the reply',async()=>{
  const f=fixture();await f.flush();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();const audio=f.audios.at(-1);
  audio.onplaying();audio.onerror();
  assert.equal(f.native.length,0);assert.deepEqual(calls,{start:1,end:0,error:1});
});
test('priming uses a separate element from real playback',async()=>{
  const f=fixture();await f.flush();await f.window.ZoeVoiceOutput.primeAudio();
  const {u}=f.utterance();f.synth.speak(u);await f.flush();
  assert.equal(f.audios.length,2);assert.notEqual(f.audios[0],f.audios[1]);
  f.synth.cancel();
});
test('server-only playback completes after a real start event',async()=>{
  const f=fixture();await f.flush();const {u,calls}=f.utterance();
  f.window.ZoeVoiceOutput.speakServerOnly(u);await f.flush();
  const audio=f.audios.at(-1);audio.onplaying();audio.onended();
  assert.deepEqual(calls,{start:1,end:1,error:0});assert.equal(f.native.length,0);
});
test('server-only failure never substitutes browser speech',async()=>{
  const f=fixture();await f.flush();f.failAudio();const {u,calls}=f.utterance();
  f.window.ZoeVoiceOutput.speakServerOnly(u);await f.flush();
  assert.deepEqual(calls,{start:0,end:0,error:1});assert.equal(f.native.length,0);
  assert.equal(f.timers.size,0);
});
test('server-only timeout rejects a delayed successful response',async()=>{
  const f=fixture();await f.flush();f.defer();const {u,calls}=f.utterance();
  f.window.ZoeVoiceOutput.speakServerOnly(u);await f.flush();f.fire(45000);
  assert.equal(f.signal().aborted,true);f.resolve();await f.flush();
  assert.deepEqual(calls,{start:0,end:0,error:1});assert.equal(f.native.length,0);
  assert.equal(f.audios.length,1);assert.equal(f.timers.size,0);
});
test('server-only invalid text does not invoke either speech engine',async()=>{
  const f=fixture();await f.flush();assert.throws(()=>f.window.ZoeVoiceOutput.speakServerOnly({text:' '}),/server_voice_text_required/);
  assert.equal(f.requests(),0);assert.equal(f.native.length,0);
});
test('native end before start reports failure not completion',async()=>{
  const f=fixture();await f.flush();f.failAudio();const {u,calls}=f.utterance();
  f.synth.speak(u);await f.flush();u.onend();u.onend();
  assert.deepEqual(calls,{start:0,end:0,error:1});assert.equal(f.timers.size,0);
});
