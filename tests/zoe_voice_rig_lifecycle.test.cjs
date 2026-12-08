// Integration contract tests; simulated audio and engine, not a visual renderer test.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const voiceSource=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/voice-output.js'),'utf8');
const {create}=require('../macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-host-link.js');
const flush = async () => { for (let i=0;i<40;i++) await Promise.resolve(); };
async function harness(localScheduling=false,articulation=false) {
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
  const state={active:false,session:0,lastSequence:-1,voice:false,voiceArticulation:articulation?1:undefined};
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status();},
    stop(){state.active=false;state.voice=false;},
    dispatch(e){state.lastSequence=e.sequence;commands.push(e);if(e.type==='voiceStart')state.voice=true;if(e.type==='voiceStop')state.voice=false;}};
  let serial=0;const jobs=new Map();
  const timers={set(fn,delay){const id=++serial;jobs.set(id,{fn,at:clock+delay});return id;},clear(id){jobs.delete(id);}};
  function advanceTimers(ms,late=false){
    const end=clock+ms;if(late)clock=end;
    for(let n=0;n<1000;n++){
      const next=[...jobs].sort((a,b)=>a[1].at-b[1].at)[0];
      if(!next||next[1].at>end){clock=end;return;}
      jobs.delete(next[0]);if(!late)clock=next[1].at;next[1].fn();
    }
    throw Error('timer budget exceeded');
  }
  const link=create(engine,{setContext:c=>contexts.push(c),focus(){}},null,null,()=>clock,()=>clock,localScheduling?timers:null);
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
  return {audio,output,window,commands,contexts,state,spoken,sample,request,deliver,link,advanceClock:ms=>clock+=ms,advanceTimers,jobs};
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

test('local speech scheduling advances short cues without new native samples',async()=>{
 const h=await harness(true);await h.request('speech');await h.deliver(0,[{start:0,end:.04,viseme:'A'},{start:.04,end:.08,viseme:'MBP'},{start:.08,end:.12,viseme:'E'}]);h.sample();
 h.advanceTimers(130);assert.equal(h.commands.filter(x=>x.type==='voiceFrame').map(x=>x.viseme).join(','),'A,MBP,E,REST');
 h.advanceTimers(21);assert.equal(h.state.voice,false);assert.equal(h.jobs.size,0);
});
test('late local callback skips expired intermediate cues',async()=>{
 const h=await harness(true);await h.request('speech');await h.deliver(0,[{start:0,end:.04,viseme:'A'},{start:.04,end:.08,viseme:'MBP'},{start:.08,end:.2,viseme:'E'}]);h.sample();
 h.advanceTimers(90,true);assert.equal(h.commands.filter(x=>x.type==='voiceFrame').map(x=>x.viseme).join(','),'A,E');
 h.advanceTimers(100,true);assert.equal(h.state.voice,false);assert.equal(h.jobs.size,0);
});
test('replacement and cancellation invalidate previous scheduled callback',async()=>{
 const h=await harness(true);await h.request('first');await h.deliver();h.sample();
 const old=[...h.jobs.values()][0].fn;
 await h.request('next');await h.deliver(0,[{start:0,end:1,viseme:'U'}]);h.sample();
 const n=h.commands.length;old();assert.equal(h.commands.length,n);assert.equal(h.jobs.size,1);
 h.output.cancel();h.sample('idle');assert.equal(h.jobs.size,0);assert.equal(h.state.voice,false);
 h.advanceTimers(200);assert.equal(h.state.voice,false);
});
test('local scheduler cannot reacquire manually stopped engine or dispatch to new owner',async()=>{
 const h=await harness(true);await h.request('first');await h.deliver();h.sample();
 h.state.session++;h.state.voice=false;const n=h.commands.length;h.advanceTimers(200);
 assert.equal(h.commands.length,n);assert.equal(h.jobs.size,0);
});
test('fresh packets keep a single timer and duplicate packets cannot displace it',async()=>{
 const h=await harness(true);await h.request('first');await h.deliver();const p=timedPacket(h.output.animationPacket());h.link.apply(p);
 assert.equal(h.jobs.size,1);const n=h.commands.length;
 assert.equal(h.link.apply(p),false);assert.equal(h.jobs.size,1);assert.equal(h.commands.length,n);
 h.advanceTimers(20);h.audio.currentTime=.02;h.sample();assert.equal(h.jobs.size,1);
 h.link.stop();assert.equal(h.jobs.size,0);
});

test('capable renderer receives genuine cue duration and adjacent viseme only',async()=>{
 const h=await harness(true,true);await h.request('speech');await h.deliver(0,[{start:0,end:.04,viseme:'A'},{start:.04,end:.06,viseme:'MBP'},{start:.06,end:.12,viseme:'E'}]);h.sample();
 let q=h.commands.filter(x=>x.type==='voiceFrame').at(-1);assert.equal(q.remainingMs,40);assert.equal(q.nextViseme,'MBP');
 h.advanceTimers(40);q=h.commands.filter(x=>x.type==='voiceFrame').at(-1);assert.equal(q.viseme,'MBP');assert.ok(Math.abs(q.remainingMs-20)<1e-8);assert.equal(q.nextViseme,'E');
});
test('legacy renderer receives no unsupported articulation fields',async()=>{
 const h=await harness(true);await h.request('speech');await h.deliver();h.sample();
 const q=h.commands.filter(x=>x.type==='voiceFrame').at(-1);assert.equal(q.remainingMs,undefined);assert.equal(q.nextViseme,undefined);
});

test('canonical live articulation reaches short consonant closure and anticipates adjacent open shapes',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 const prefixes=['const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function mouthMix(','function uiEase(','function liveArticulationValid(','function liveArticulationSample(','function pushLiveSpeech('];
 const code=prefixes.map(p=>{const l=source.split('\n').filter(v=>v.startsWith(p));assert.equal(l.length,1);return l[0];}).join('\n');
 let now=0;const api=new Function('performance','uiEl',code+'\nlet liveVoiceRun={seq:-1,from:mouthNeutral(),to:mouthNeutral(),at:0,last:0};return {push:pushLiveSpeech,sample:now=>liveArticulationSample(liveVoiceRun,now),valid:liveArticulationValid};')({now:()=>now},()=>({}));
 api.push({sequence:0,viseme:'A',remainingMs:40,nextViseme:'MBP'});now=16;assert.ok(Math.abs(api.sample(now).jaw-.9)<1e-8);
 now=40;api.push({sequence:1,viseme:'MBP',remainingMs:20,nextViseme:'E'});assert.equal(api.sample(44).jaw,0);assert.equal(api.sample(59).jaw,0);
 now=60;api.push({sequence:2,viseme:'E',remainingMs:100,nextViseme:'U'});assert.ok(api.sample(159).round>api.sample(120).round);
 assert.equal(api.valid({remainingMs:0}),false);assert.equal(api.valid({remainingMs:30,nextViseme:'fake'}),false);
});

function articulationHarness(){
 const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 const prefixes=['const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function mouthMix(','function uiEase(','function liveArticulationValid(','function liveArticulationSample(','function pushLiveSpeech('];
 const code=prefixes.map(p=>{const l=source.split('\n').filter(v=>v.startsWith(p));assert.equal(l.length,1);return l[0];}).join('\n');
 let now=0,seq=0;const api=new Function('performance','uiEl',code+'\nlet liveVoiceRun={seq:-1,from:mouthNeutral(),to:mouthNeutral(),at:0,last:0};return {push:pushLiveSpeech,sample:now=>liveArticulationSample(liveVoiceRun,now),state:()=>liveVoiceRun};')({now:()=>now},()=>({}));
 return {...api,pushAt:(time,viseme,remainingMs,nextViseme)=>{now=time;api.push({sequence:seq++,viseme,remainingMs,nextViseme});}};
}
test('anticipation is continuous at the cue boundary and handover',()=>{
 const a=articulationHarness();a.pushAt(0,'E',100,'U');
 const before=a.sample(99.999),boundary=a.sample(100);
 assert.ok(Math.abs(before.round-boundary.round)<1e-7);
 a.pushAt(100,'U',80);for(const k of Object.keys(boundary))assert.equal(a.sample(100)[k],boundary[k]);
 assert.ok(Math.abs(a.sample(132).round-.95)<1e-8);
});
test('missing successor releases anticipatory shaping smoothly and within twenty milliseconds',()=>{
 const a=articulationHarness();a.pushAt(0,'E',100,'U');
 assert.ok(a.sample(100).round>a.sample(110).round);
 assert.ok(a.sample(110).round>a.sample(120).round);
 assert.equal(a.sample(120).round,0);assert.equal(a.sample(121).round,0);
});
test('revised same-shape cue deadline preserves pose without restarting identical heartbeats',()=>{
 const a=articulationHarness();a.pushAt(0,'E',100,'U');a.pushAt(50,'E',50,'U');
 assert.equal(a.state().at,0);
 const before=a.sample(90);a.pushAt(90,'E',60,'O');
 for(const k of Object.keys(before))assert.equal(a.sample(90)[k],before[k]);
 assert.ok(a.sample(149).round>0);
});
test('shortened same-shape consonant cue reaches closure within revised deadline',()=>{
 const a=articulationHarness();a.pushAt(0,'A',100);a.pushAt(55,'MBP',100);
 const before=a.sample(57);a.pushAt(57,'MBP',5);
 assert.equal(a.sample(57).jaw,before.jaw);assert.equal(a.sample(58).jaw,0);assert.equal(a.sample(62).jaw,0);
});

test('same-shape revised cue deadline is forwarded without waiting for heartbeat',async()=>{
 const h=await harness(true,true);await h.request('speech');await h.deliver(0,[{start:0,end:.1,viseme:'MBP'}]);h.sample();
 h.advanceTimers(20);h.audio.currentTime=.02;h.sample();
 assert.equal(h.commands.filter(x=>x.type==='voiceFrame').length,1);
 const p=timedPacket(h.output.animationPacket());p.voiceTiming.delivery.cues[0].end=.03;
 h.link.apply(p);const frames=h.commands.filter(x=>x.type==='voiceFrame');assert.equal(frames.length,2);
 assert.ok(Math.abs(frames.at(-1).remainingMs-10)<1e-8);
});
test('repeated identical consonant shapes retain distinct deadlines',async()=>{
 const h=await harness(true,true);await h.request('speech');await h.deliver(0,[{start:0,end:.02,viseme:'MBP'},{start:.02,end:.04,viseme:'MBP'},{start:.04,end:.06,viseme:'MBP'}]);h.sample();
 h.advanceTimers(40);const frames=h.commands.filter(x=>x.type==='voiceFrame');assert.equal(frames.length,3);
 assert.ok(frames.every(x=>x.viseme==='MBP'&&Math.abs(x.remainingMs-20)<1e-8));
});
test('playback speed revision updates current articulation deadline',async()=>{
 const h=await harness(true,true);await h.request('speech');await h.deliver(0,[{start:0,end:.1,viseme:'A'}]);h.sample();
 h.advanceTimers(20);h.audio.currentTime=.02;h.audio.playbackRate=2;h.sample();
 const frames=h.commands.filter(x=>x.type==='voiceFrame');assert.equal(frames.length,2);assert.ok(Math.abs(frames.at(-1).remainingMs-40)<1e-8);
});
test('live articulation and cognitive expression preserve mouth closure, eye tracking and blink across 16 shapes',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 const prefixes=['function faceBounds(','function neutralFaceState(','function attentionClamp(','const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function mouthMix(','function uiEase(','function liveArticulationValid(','function liveArticulationSample(','function pushLiveSpeech(','const cog970Expressions=','function blendCognitiveFace('];
 const code=prefixes.map(p=>{const l=source.split('\n').filter(v=>v.startsWith(p));assert.equal(l.length,1);return l[0];}).join('\n');
 const api=new Function(code+'\nreturn {neutralFaceState,faceBounds,visemeRows,blendCognitiveFace,cog970Expressions};')();
 let checked=0;
 for(const shape of Object.keys(api.visemeRows)){
  const a=articulationHarness();a.pushAt(0,'A',40);a.pushAt(40,shape,40,'U');
  for(const time of [40,44,56,79,80])for(const emotion of Object.values(api.cog970Expressions)){
   const mouth=a.sample(time),base={...api.neutralFaceState(),...mouth,lx:1,rx:-1,lb:1,rb:.3};
   const f=api.blendCognitiveFace({...base},emotion,true);
   for(const k of ['jaw','upperLip','lowerLip','spread','round','tongue','teeth','lx','rx','lb','rb'])assert.equal(f[k],base[k]);
   for(const [k,[lo,hi]] of Object.entries(api.faceBounds()))assert.ok(Number.isFinite(f[k])&&f[k]>=lo&&f[k]<=hi);
   if(shape==='MBP'&&time>=56)assert.equal(f.jaw,0);
   checked++;
  }
 }
 assert.ok(checked>=80);
});
