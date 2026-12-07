const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/voice-output.js'),'utf8');

function fixture(envelope) {
  const timers=new Map(), audios=[], events=[], native=[], mouths=[], bodies=[];
  let next=0, requests=0, requestSignal, audioFailure=false, defer=false, resolveRequest;
  const synth={speak(u){native.push(u)},cancel(){}};
  class Audio {
    constructor(){audios.push(this);this.duration=.12;this.currentTime=0;this.readyState=4;this.paused=false;}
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
  const window={speechSynthesis:synth,dispatchEvent(e){events.push(e.type);if(e.type==='zoevoice:mouth')mouths.push(e.detail)}};
  const document={addEventListener(){},removeEventListener(){}};
  const response=(payload)=>({ok:true,json:async()=>payload});
  const payload={ok:true,audio_url:'/api/voice/audio?artifact_id=abc',artifact_id:'abc',mouth_envelope:envelope};
  vm.runInNewContext(source,{
    window,document,Audio,AbortController,Date,
    CustomEvent:class{constructor(type,{detail}){this.type=type;this.detail=detail}},
    setTimeout(fn,ms){timers.set(++next,{fn,ms});return next;},
    clearTimeout(id){timers.delete(id);},
    fetch:async(url,options)=>{
      if(url==='/api/voice/health')return response({ok:true});
      requests++;requestSignal=options.signal;bodies.push(JSON.parse(options.body));
      if(defer)return new Promise(resolve=>{resolveRequest=()=>resolve(response(payload));});
      return response(payload);
    }
  });
  const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve();};
  function utterance(){const calls={start:0,end:0,error:0};return {calls,u:{text:'Hello Zoe',volume:1,
    onstart(){calls.start++},onend(){calls.end++},onerror(){calls.error++}}};}
  return {window,synth,audios,events,native,timers,flush,utterance,mouths,bodies,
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

const envelope={version:1,kind:'rms_mouth_open',frame_ms:40,duration_ms:120,levels:[0,1,.5]};
async function mouthFixture(value=envelope) {
  const f=fixture(value);await f.flush();const {u,calls}=f.utterance();
  f.window.ZoeVoiceOutput.speakServerOnly(u,{mouthEnvelope:true});await f.flush();
  return {...f,u,calls,audio:f.audios.at(-1)};
}
test('mouth cues opt in and follow interpolated media time, never elapsed timer time',async()=>{
  const f=await mouthFixture();assert.equal(f.bodies[0].mouth_envelope,true);
  assert.equal(f.mouths.length,0);f.audio.currentTime=.04;f.audio.onplaying();
  assert.equal(f.mouths.at(-1).opening,.5);f.fire(33);assert.equal(f.mouths.at(-1).opening,.5);
  f.audio.currentTime=.08;f.fire(33);assert.equal(f.mouths.at(-1).opening,.75);
  f.audio.currentTime=.11;f.fire(33);assert.ok(Math.abs(f.mouths.at(-1).opening-.25)<1e-9);
  f.audio.onended();assert.equal(f.mouths.at(-1).opening,0);assert.equal(f.mouths.at(-1).active,false);
  assert.equal(f.timers.size,0);
});
test('pause, waiting and seeking close mouth and only playing resumes it',async()=>{
  const f=await mouthFixture();f.audio.currentTime=.06;f.audio.onplaying();
  for(const event of ['onpause','onwaiting','onseeking']){
    f.audio[event]();assert.equal(f.mouths.at(-1).active,false);
    const count=f.mouths.length;f.fire(33);assert.equal(f.mouths.length,count);
    f.audio.onplaying();assert.equal(f.mouths.at(-1).opening,1);
  }
  f.synth.cancel();assert.equal(f.mouths.at(-1).opening,0);assert.equal(f.timers.size,0);
});
test('cancel suppresses queued timer and late playing callback',async()=>{
  const f=await mouthFixture();f.audio.currentTime=.06;f.audio.onplaying();
  const queued=[...f.timers.values()].find(t=>t.ms===33).fn,playing=f.audio.onplaying;
  f.synth.cancel();const count=f.mouths.length;queued();playing();
  assert.equal(f.mouths.length,count);assert.equal(f.mouths.at(-1).active,false);assert.equal(f.timers.size,0);
});
test('malformed envelope or wrong audio duration does not interrupt playback',async()=>{
  for(const value of [{...envelope,levels:[0,2,.5]},{...envelope,levels:[1]},{...envelope,duration_ms:60001},envelope]){
    const f=await mouthFixture(value);if(value===envelope)f.audio.duration=2;
    f.audio.onplaying();assert.equal(f.mouths.length,0);f.audio.onended();assert.equal(f.calls.end,1);
  }
});
test('normal playback and browser fallback never request or emit mouth cues',async()=>{
  const f=fixture(envelope);await f.flush();f.failAudio();const {u}=f.utterance();
  f.synth.speak(u);await f.flush();assert.equal(f.bodies[0].mouth_envelope,undefined);
  u.onstart();u.onend();assert.equal(f.mouths.length,0);
});
test('ended or invalid playback clock immediately resets mouth',async()=>{
  const f=await mouthFixture();f.audio.currentTime=.06;f.audio.onplaying();
  f.audio.currentTime=NaN;f.fire(33);assert.equal(f.mouths.at(-1).active,false);
  f.audio.currentTime=.06;f.audio.onplaying();f.audio.currentTime=.12;f.fire(33);
  assert.equal(f.mouths.at(-1).active,false);f.audio.onended();assert.equal(f.timers.size,0);
});

test('ordinary conversation requests mouth envelopes only when registered face is available and enabled',async()=>{
  for(const status of [{available:true,enabled:true},{available:false,enabled:true},{available:true,enabled:false},{available:1,enabled:true},null]){
    const f=fixture(envelope);await f.flush();
    f.window.ZoeV510RegisteredFace={status:()=>status};
    const {u,calls}=f.utterance();f.synth.speak(u);await f.flush();
    const expected=status?.available===true&&status?.enabled===true;
    assert.equal(f.bodies[0].mouth_envelope,expected?true:undefined);
    const audio=f.audios.at(-1);audio.currentTime=.06;audio.onplaying();
    assert.equal(f.mouths.length,expected?1:0);
    if(expected)assert.equal(f.mouths.at(-1).opening,1);
    audio.onended();assert.deepEqual(calls,{start:1,end:1,error:0});
  }
});
test('opted-in conversational voice retains browser fallback and emits no fake mouth cues',async()=>{
  const f=fixture(envelope);await f.flush();f.failAudio();
  f.window.ZoeV510RegisteredFace={status:()=>({available:true,enabled:true})};
  const {u,calls}=f.utterance();f.synth.speak(u);await f.flush();
  assert.equal(f.bodies[0].mouth_envelope,true);assert.equal(f.native.length,1);
  u.onstart();u.onend();assert.deepEqual(calls,{start:1,end:1,error:0});
  assert.equal(f.mouths.length,0);
});
test('unavailable face status cannot break an ordinary reply',async()=>{
  const f=fixture(envelope);await f.flush();
  f.window.ZoeV510RegisteredFace={status(){throw Error('unavailable')}};
  const {u,calls}=f.utterance();f.synth.speak(u);await f.flush();
  assert.equal(f.bodies[0].mouth_envelope,undefined);
  const audio=f.audios.at(-1);audio.onplaying();audio.onended();
  assert.deepEqual(calls,{start:1,end:1,error:0});
});
