const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../zoeos_ui/web/voice-output.js'), 'utf8');

function harness({health, speech, rejectPlay=false}) {
  const events=[], frames=new Map(), native=[], calls=[];
  let audio, seq=0;
  class Audio {
    constructor(){ audio=this; this.paused=true; this.ended=false; this.currentTime=0; this.duration=2.4; }
    load(){}
    pause(){this.paused=true;this.onpause?.();}
    async play(){if(rejectPlay)throw Error('blocked');this.paused=false;this.onplaying?.();}
  }
  const synth={speak:u=>native.push(u),cancel(){}};
  const window={speechSynthesis:synth,dispatchEvent:e=>events.push(e),
    requestAnimationFrame:fn=>{frames.set(++seq,fn);return seq;},
    cancelAnimationFrame:id=>frames.delete(id)};
  const document={addEventListener(){},removeEventListener(){}};
  class CustomEvent {constructor(type,{detail}){this.type=type;this.detail=detail;}}
  const fetch=async(url)=>{calls.push(url);const payload=url.endsWith('/health')?health:speech;
    if(payload instanceof Error)throw payload;
    return {ok:payload.ok,json:async()=>payload};};
  vm.runInNewContext(source,{window,document,Audio,CustomEvent,fetch,Date});
  return {window,synth,events,frames,native,calls,get audio(){return audio;},
    tick(time){audio.currentTime=time;const next=[...frames.values()];frames.clear();next.forEach(fn=>fn());}};
}
async function settle(){for(let i=0;i<30;i++)await Promise.resolve();}
const selected={ok:true,active_conversion_profile:'voice1',operations:{voice_conversion:{selection_state:'selected',ready:true}}};
const result={ok:true,artifact_id:'final',audio_url:'/api/voice/audio?artifact_id=final',profile_id:'voice1',voice_profile_selected:true,fallback:false};

test('selected voice plays final artifact and clock follows media position',async()=>{
  const h=harness({health:selected,speech:result});await settle();
  let started=0,ended=0;
  h.synth.speak({text:'Hello Zoe',onstart:()=>started++,onend:()=>ended++});await settle();
  assert.equal(h.audio.src,result.audio_url);assert.equal(started,1);
  h.tick(.4);h.tick(1.1);
  const frames=h.events.filter(e=>e.type==='zoevoice:frame');
  assert.equal(frames.length,2);assert.equal(frames[1].detail.time_seconds,1.1);
  assert.equal(frames[1].detail.artifact_id,'final');assert.equal(frames[1].detail.phoneme_alignment,false);
  h.audio.pause();assert.equal(h.frames.size,0);
  await h.audio.play();assert.equal(started,1);h.tick(1.3);
  h.audio.ended=true;h.audio.onended();assert.equal(ended,1);assert.equal(h.frames.size,0);
  assert.equal(h.native.length,0);
});
test('selected conversion error never falls back to browser voice',async()=>{
  const h=harness({health:selected,speech:{ok:false,fallback:false}});await settle();
  let errors=0;h.synth.speak({text:'Hello',onerror:()=>errors++});await settle();
  assert.equal(errors,1);assert.equal(h.native.length,0);
  assert.equal(h.window.ZoeVoiceOutput.mode,'selected_voice_blocked');
});
test('blocked persisted selection does not fall back',async()=>{
  const h=harness({health:{ok:false,operations:{voice_conversion:{selection_state:'blocked'}}},speech:result});await settle();
  let errors=0;h.synth.speak({text:'Hello',onerror:()=>errors++});await settle();
  assert.equal(errors,1);assert.equal(h.native.length,0);
  assert.equal(h.calls.filter(x=>x.endsWith('/tts')).length,0);
});
test('explicit default keeps browser fallback',async()=>{
  const h=harness({health:{ok:false},speech:result});await settle();
  h.synth.speak({text:'Hello'});await settle();assert.equal(h.native.length,1);
});
test('cancel stops final playback and clock',async()=>{
  const h=harness({health:selected,speech:result});await settle();
  h.synth.speak({text:'Hello'});await settle();h.tick(.2);
  h.synth.cancel();assert.equal(h.audio.paused,true);assert.equal(h.frames.size,0);
  assert.equal(h.events.at(-1).type,'zoevoice:cancel');
});
test('selected voice playback rejection reports error, never substitutes voice',async()=>{
  const h=harness({health:selected,speech:result,rejectPlay:true});await settle();
  let errors=0;h.synth.speak({text:'Hello',onerror:()=>errors++});await settle();
  assert.equal(errors,1);assert.equal(h.native.length,0);
});

test('unknown selection after failed health check does not substitute browser voice',async()=>{
  const h=harness({health:new Error('offline'),speech:result});await settle();
  let reason;h.synth.speak({text:'Hello',onerror:e=>reason=e.error});await settle();
  assert.equal(reason,'voice_selection_unknown');assert.equal(h.native.length,0);
});

const jaw={schema:'zoeos.jaw-envelope.v1',source:'final_pcm_rms',phoneme_alignment:false,
  step_seconds:.02,duration_seconds:2.4,values:Array.from({length:120},(_,i)=>i<20||i>=60?0:.5)};
test('final audio jaw follows media time, silence, pause, resume and cancellation',async()=>{
  const h=harness({health:selected,speech:{...result,jaw_envelope:jaw}});await settle();
  h.synth.speak({text:'Hello'});await settle();
  h.tick(.1);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,0);
  h.tick(.5);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,.5);
  h.audio.pause();assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().active,false);
  assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,0);
  await h.audio.play();h.tick(.7);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,.5);
  h.tick(1.4);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,0);
  h.synth.cancel();assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().active,false);
});
test('malformed or mismatched jaw envelope cannot animate the mouth',async()=>{
  for(const bad of [{...jaw,values:[2]}, {...jaw,duration_seconds:1}, {...jaw,phoneme_alignment:true}]){
    const h=harness({health:selected,speech:{...result,jaw_envelope:bad}});await settle();
    h.synth.speak({text:'Hello'});await settle();h.tick(.5);
    assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().active,false);
    assert.equal(h.events.filter(e=>e.type==='zoevoice:jaw').length,0);
  }
});
test('seeking and buffering reset jaw until playback resumes',async()=>{
  const h=harness({health:selected,speech:{...result,jaw_envelope:jaw}});await settle();
  h.synth.speak({text:'Hello'});await settle();h.tick(.5);
  h.audio.onwaiting();assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,0);
  await h.audio.play();h.tick(.6);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,.5);
  h.audio.onseeking();assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().active,false);
  h.audio.onseeked();h.tick(1.5);assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().jaw_open,0);
  h.audio.ended=true;h.audio.onended();assert.equal(h.window.ZoeVoiceOutput.jawSnapshot().active,false);
});
