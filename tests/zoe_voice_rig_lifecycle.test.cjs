// Integration contract tests; simulated audio and engine, not a visual renderer test.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const voiceSource=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/voice-output.js'),'utf8');
const {create}=require('../macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-host-link.js');
const flush = async () => { for (let i=0;i<40;i++) await Promise.resolve(); };
async function harness() {
  let audio, pending=[], spoken=[], events=[], commands=[], contexts=[], clock=100000;
  const window={speechSynthesis:{speak(u){spoken.push(u.text)},cancel(){}},dispatchEvent(){}};
  class Audio {
    constructor(){audio=this;this.paused=true;this.currentTime=0;this.playbackRate=1;}
    pause(){this.paused=true;}
    load(){}
    play(){this.paused=false;return Promise.resolve();}
  }
  const fetch=async url=>url.endsWith('/health')
    ? {ok:true,json:async()=>({ok:true})}
    : new Promise(resolve=>pending.push(resolve));
  new Function('window','document','Audio','fetch','CustomEvent','Date',voiceSource)(window,{addEventListener(){},removeEventListener(){}},Audio,fetch,class {},{now:()=>clock});
  await flush();
  const state={active:false,session:0,lastSequence:-1,voice:false};
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status();},
    stop(){state.active=false;state.voice=false;},
    dispatch(e){state.lastSequence=e.sequence;commands.push(e);if(e.type==='voiceStart')state.voice=true;if(e.type==='voiceStop')state.voice=false;}};
  const link=create(engine,{setContext:c=>contexts.push(c),focus(){}},null,null,()=>clock,()=>clock);
  const output=window.ZoeVoiceOutput;
  const sample=(context='speaking',mood='calm')=>{
    const snap=output.animationPacket();
    link.apply({ready:true,context,mood,viseme:snap?.viseme,visemeSource:snap?.source,voiceTiming:snap?.timing});
  };
  async function request(text){window.speechSynthesis.speak({text});await flush();}
  async function deliver(index=0,cues=[{start:0,end:.5,viseme:'A'},{start:.5,end:1,viseme:'MBP'}]){
    pending.splice(index,1)[0]({ok:true,json:async()=>({ok:true,audio_url:'mock',viseme_cues:cues})});
    await flush(); audio.onplay?.();
  }
  return {audio,output,window,commands,contexts,state,spoken,sample,request,deliver,link,advanceClock:ms=>clock+=ms};
}
test('audio-clock cues and emotions share the existing host session',async()=>{
  const h=await harness();await h.request('hello');await h.deliver();
  h.sample('speaking','playful');h.audio.currentTime=.75;h.sample('speaking','concerned');
  assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,1);
  assert.equal(h.commands.filter(x=>x.type==='voiceFrame').map(x=>x.viseme).join(','),'A,MBP');
  assert.equal(h.commands.filter(x=>x.type==='emotion').map(x=>x.name).join(','),'happy,concerned');
});
test('completion releases voice while preserving listening context',async()=>{
  const h=await harness();await h.request('hello');await h.deliver();h.sample();
  h.audio.onended();h.sample('listening','curious');
  assert.equal(h.state.voice,false);assert.equal(h.contexts.at(-1),'listening');
  assert.equal(h.commands.filter(x=>x.type==='voiceStop').length,1);
  assert.equal(h.commands.filter(x=>x.type==='emotion').at(-1).name,'curious');
});
test('interruption clears old rig voice before replacement response',async()=>{
  const h=await harness();await h.request('old');await h.deliver();h.sample();
  await h.request('new');h.sample('thinking');assert.equal(h.state.voice,false);
  await h.deliver();h.sample();assert.equal(h.state.voice,true);
  assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,2);
});
test('cancelled pending response cannot start a rig voice',async()=>{
  const h=await harness();await h.request('old');h.output.cancel();await h.deliver();h.sample('idle');
  assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,0);assert.equal(h.output.animationSnapshot(),null);
});
test('invalid timing cannot start a rig voice',async()=>{
  const h=await harness();await h.request('bad');await h.deliver(0,[{start:0,end:1,viseme:'unknown'}]);h.sample();
  assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,0);assert.equal(h.output.animationSnapshot(),null);
});

test('replacement without intermediate idle sample restarts voice ownership',async()=>{
 const h=await harness();await h.request('first');await h.deliver();h.sample();
 await h.request('replacement');await h.deliver();h.sample();
 assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,2);
 assert.equal(h.commands.filter(x=>x.type==='voiceStop').length,1);
});
test('old versioned cues cannot restart cancelled speech or interrupt replacement',async()=>{
 const h=await harness();await h.request('first');await h.deliver();const old=h.output.animationPacket();h.sample();
 const packet={ready:true,context:'speaking',viseme:old.viseme,visemeSource:old.source,voiceTiming:old.timing};
 h.output.cancel();h.sample('idle');
 assert.equal(h.link.apply(packet),false);assert.equal(h.state.voice,false);
 await h.request('next');await h.deliver();h.sample();assert.equal(h.state.voice,true);
 const n=h.commands.length;assert.equal(h.link.apply(packet),false);assert.equal(h.commands.length,n);assert.equal(h.state.voice,true);
});
test('seek suspends cue delivery and resumes at the real media clock',async()=>{
 const h=await harness();await h.request('hello');await h.deliver();h.audio.currentTime=.75;h.sample();
 h.audio.seeking=true;h.sample();assert.equal(h.state.voice,false);
 h.audio.currentTime=.1;h.audio.seeking=false;h.sample();assert.equal(h.state.voice,true);
 assert.equal(h.commands.filter(x=>x.type==='voiceFrame').map(x=>x.viseme).join(','),'MBP,A');
 h.audio.currentTime=.75;h.sample();h.audio.currentTime=.1;h.sample();
 assert.equal(h.commands.filter(x=>x.type==='voiceStart').length,3);
});
test('cue lookup preserves exact boundaries and silence gaps',async()=>{
 const h=await harness();await h.request('hello');await h.deliver(0,[{start:0,end:.25,viseme:'A'},{start:.5,end:1,viseme:'MBP'}]);
 for(const [time,shape] of [[0,'A'],[.25,'REST'],[.499,'REST'],[.5,'MBP'],[1,'REST']]){
  h.audio.currentTime=time;assert.equal(h.output.animationPacket().viseme,shape);
 }
 h.audio.currentTime=-1;assert.equal(h.output.animationPacket().timing.audioTime,null);
});

const timedPacket=s=>({ready:true,context:'speaking',viseme:s.viseme,visemeSource:s.source,voiceTiming:s.timing});
test('bounded transport estimate selects actual short-duration cue after delivery delay',async()=>{
 const h=await harness();await h.request('speech');await h.deliver(0,[{start:0,end:.04,viseme:'A'},{start:.04,end:.08,viseme:'MBP'},{start:.08,end:.2,viseme:'E'}]);
 const s=h.output.animationPacket();h.advanceClock(60);h.link.apply(timedPacket(s));
 assert.equal(h.commands.filter(x=>x.type==='voiceFrame').at(-1).viseme,'MBP');
 assert.equal(h.link.voiceDeliveryStatus().ageMs,60);
 assert.equal(h.link.voiceDeliveryStatus().estimatedAudioTime,.06);
});
test('delayed packets release owned voice but fresh media samples recover',async()=>{
 const h=await harness();await h.request('speech');await h.deliver();h.sample();
 const s=h.output.animationPacket();h.advanceClock(151);h.link.apply(timedPacket(s));
 assert.equal(h.state.voice,false);assert.equal(h.link.voiceDeliveryStatus().status,'stale');
 h.audio.currentTime=.2;h.sample();assert.equal(h.state.voice,true);
});
test('compensation respects playback rate and genuine silent intervals',async()=>{
 const h=await harness();await h.request('speech');await h.deliver(0,[{start:0,end:.04,viseme:'A'},{start:.12,end:.2,viseme:'E'}]);
 h.audio.playbackRate=2;const s=h.output.animationPacket();h.advanceClock(40);h.link.apply(timedPacket(s));
 assert.equal(h.commands.filter(x=>x.type==='voiceFrame').at(-1).viseme,'REST');
 const q=h.output.animationPacket();h.advanceClock(70);h.link.apply(timedPacket(q));
 assert.equal(h.commands.filter(x=>x.type==='voiceFrame').at(-1).viseme,'E');
});
test('truncated cue window never fabricates a resting mouth beyond known coverage',async()=>{
 const h=await harness();await h.request('speech');await h.deliver(0,Array.from({length:25},(_,i)=>({start:i*.005,end:(i+1)*.005,viseme:'A'})));
 const s=h.output.animationPacket();assert.equal(s.timing.delivery.cues.length,16);h.advanceClock(90);h.link.apply(timedPacket(s));
 assert.equal(h.state.voice,false);assert.equal(h.link.voiceDeliveryStatus().status,'expired-window');
});
test('invalid or future timestamp metadata cannot start a voice stream',async()=>{
 const h=await harness();await h.request('speech');await h.deliver();
 const s=h.output.animationPacket();s.timing.delivery.sampledAtMs+=1;h.link.apply(timedPacket(s));
 assert.equal(h.state.voice,false);assert.equal(h.link.voiceDeliveryStatus().status,'stale');
 const q=h.output.animationPacket();q.timing.delivery.cues[0].viseme='fake';h.link.apply(timedPacket(q));
 assert.equal(h.state.voice,false);assert.equal(h.link.voiceDeliveryStatus().status,'invalid');
});
