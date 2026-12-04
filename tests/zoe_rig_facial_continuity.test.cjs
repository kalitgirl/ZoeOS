const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source) {
  const line = prefix => {
    const found=source.split('\n').filter(l=>l.startsWith(prefix));
    assert.equal(found.length,1,prefix);return found[0];
  };
  const code=['function uiEase(', 'function attentionClamp(', 'function faceBounds(', 'function neutralFaceState(', 'const mouthKeys=', 'const mouthNeutral=', 'const visemeRows=', 'function visemeState(', 'function mouthMix(', 'function faceFromAttention(', 'function idleBlinkAt(', 'function solveAttention(', 'function sampleSpeech(', 'function startLiveSpeech(', 'function pushLiveSpeech(', 'function stopLiveSpeech('].map(line);
  const a=source.indexOf('function conversationFace('), b=source.indexOf('function setConversationMode(',a);
  assert.ok(a>=0&&b>a);
  const runner=new Function('performance','requestAnimationFrame','cancelAnimationFrame','uiEl','stopSpeech','stopTimeline','setConversationMode','draw', 'let uiRun=false,liveVoiceMouth=null,liveVoiceRun=null,liveVoiceRAF=null,liveDemoTimers=[];\n'+code.join('\n')+'\n'+source.slice(a,b)+'\nreturn {faceBounds,neutralFaceState,visemeState,sampleSpeech,conversationFace,solveAttention,startLiveSpeech,pushLiveSpeech,stopLiveSpeech,mouth:()=>liveVoiceMouth};');
  let now=0, serial=0;const frames=new Map();
  const api=runner({now:()=>now},fn=>{frames.set(++serial,fn);return serial},id=>frames.delete(id),id=>({value:id==='speechMood'?'happy':1}),()=>{},()=>{},()=>{},()=>{});
  return {...api,step(ms){now+=ms;const next=[...frames.values()];frames.clear();for(const fn of next)fn(now);}};
}
test('continuous clip preserves bounded facial channels across speech, blink and gaze',()=>{
  const f=extract(source);
  const shapes=['A','MBP','O','TH','E','REST'];
  const clip={cues:Array.from({length:60},(_,i)=>({start:i*.2,end:(i+1)*.2,viseme:shapes[i%shapes.length]}))};
  let blinkFrames=0, previous=null;
  for(let i=0;i<=1440;i++){
    const t=i/120, mouth=f.sampleSpeech(clip,t);
    const gaze=f.solveAttention({x:350+100*Math.sin(t),y:158+40*Math.cos(t)},{x:0,y:0});
    const face=f.conversationFace({...f.neutralFaceState(),...mouth,lx:gaze.eyeX,rx:gaze.eyeX,ly:gaze.eyeY,ry:gaze.eyeY,tilt:gaze.tilt},t,'speaking',1,true);
    for(const [k,[lo,hi]] of Object.entries(f.faceBounds()))assert.ok(Number.isFinite(face[k])&&face[k]>=lo&&face[k]<=hi,k);
    for(const k of Object.keys(mouth))assert.equal(face[k],mouth[k],k);
    if(face.lb>.5)blinkFrames++;
    if(previous)assert.ok(Math.abs(face.jaw-previous.jaw)<.25,'jaw discontinuity');
    previous=face;
  }
  assert.ok(blinkFrames>0);assert.equal(previous.jaw,0);
});
test('live speech reaches target and clears on explicit stop',()=>{
  const f=extract(source);f.startLiveSpeech();f.pushLiveSpeech({sequence:0,viseme:'A'});
  for(let i=0;i<6;i++)f.step(10);
  assert.equal(f.mouth().jaw,f.visemeState('A').jaw);
  f.stopLiveSpeech();assert.equal(f.mouth(),null);
});
test('live speech times out safely without further viseme packets',()=>{
  const f=extract(source);f.startLiveSpeech();f.pushLiveSpeech({sequence:0,viseme:'A'});
  for(let i=0;i<32;i++)f.step(10);
  assert.equal(f.mouth().jaw,0);
  for(let i=0;i<120;i++)f.step(10);
  assert.equal(f.mouth(),null);
});
