// Integration contract tests; simulated audio and engine, not a visual renderer test.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const voiceSource=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/voice-output.js'),'utf8');
const {create}=require('../macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-host-link.js');
const flush = async () => { for (let i=0;i<40;i++) await Promise.resolve(); };
async function harness() {
  let audio, pending=[], spoken=[], events=[], commands=[], contexts=[];
  const window={speechSynthesis:{speak(u){spoken.push(u.text)},cancel(){}},dispatchEvent(){}};
  class Audio {
    constructor(){audio=this;this.paused=true;this.currentTime=0;}
    pause(){this.paused=true;}
    load(){}
    play(){this.paused=false;return Promise.resolve();}
  }
  const fetch=async url=>url.endsWith('/health')
    ? {ok:true,json:async()=>({ok:true})}
    : new Promise(resolve=>pending.push(resolve));
  new Function('window','document','Audio','fetch','CustomEvent',voiceSource)(window,{addEventListener(){},removeEventListener(){}},Audio,fetch,class {});
  await flush();
  const state={active:false,session:0,lastSequence:-1,voice:false};
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status();},
    stop(){state.active=false;state.voice=false;},
    dispatch(e){state.lastSequence=e.sequence;commands.push(e);if(e.type==='voiceStart')state.voice=true;if(e.type==='voiceStop')state.voice=false;}};
  const link=create(engine,{setContext:c=>contexts.push(c),focus(){}});
  const output=window.ZoeVoiceOutput;
  const sample=(context='speaking',mood='calm')=>{
    const snap=output.animationSnapshot();
    link.apply({ready:true,context,mood,viseme:snap?.viseme,visemeSource:snap?.source});
  };
  async function request(text){window.speechSynthesis.speak({text});await flush();}
  async function deliver(index=0,cues=[{start:0,end:.5,viseme:'A'},{start:.5,end:1,viseme:'MBP'}]){
    pending.splice(index,1)[0]({ok:true,json:async()=>({ok:true,audio_url:'mock',viseme_cues:cues})});
    await flush(); audio.onplay?.();
  }
  return {audio,output,window,commands,contexts,state,spoken,sample,request,deliver};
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
