const fs=require('node:fs');const path=require('node:path');const api=require('./facial-playback-review.js');
function runTests(api,assets){
 let assertions=0;function check(ok,label){if(!ok)throw Error(label);assertions++}
 const same=(a,b)=>a.join(",")===b.join(",");
 const env={version:1,kind:"rms_mouth_open",frame_ms:40,duration_ms:120,levels:[0,1,.5]};
 let seq=0,time=0;const listeners=new Map(),raf=new Map(),timers=new Map(),draws=[];
 const audio={duration:.12,currentTime:.06,paused:false,seeking:false,ended:false,readyState:4,
 addEventListener(e,f){listeners.set(e,f)},removeEventListener(e,f){if(listeners.get(e)===f)listeners.delete(e)}};
 const ctrl=api.create(audio,s=>draws.push(s),{now:()=>time,requestFrame:f=>{raf.set(++seq,f);return seq},cancelFrame:i=>raf.delete(i),schedule:f=>{timers.set(++seq,f);return seq},clear:i=>timers.delete(i)});
 function at(t){time=t;const work=[...raf.entries()];for(const [id,fn] of work){if(raf.delete(id))fn(t)}}
 function emit(e){listeners.get(e)?.()}
 function tick(){const [id,fn]=timers.entries().next().value;timers.delete(id);fn()}
 check(same(ctrl.state(),[0,0,0]),"initial neutral");
 ctrl.setEnvelope(env);emit("playing");check(same(ctrl.state(),[0,0,20]),"audio open");
 ctrl.blink([0,1]);at(100);check(same(ctrl.state(),[20,20,20]),"both blink during speech");
 emit("waiting");check(same(ctrl.state(),[20,20,0]),"buffer resets mouth only");
 at(135);check(same(ctrl.state(),[20,20,0]),"hold during buffer");
 audio.currentTime=.08;emit("playing");check(same(ctrl.state(),[20,20,15]),"resume preserves eyes");
 at(275);check(same(ctrl.state(),[0,0,15]),"blink ends independently");
 ctrl.setEye(1,.4);ctrl.blink([0]);at(375);check(same(ctrl.state(),[20,8,15]),"wink independent");
 const staleEye=[...raf.values()][0];ctrl.setEye(0,.25);staleEye(400);check(same(ctrl.state(),[5,8,15]),"manual supersedes wink");
 ctrl.blink([0]);at(400);check(ctrl.state()[0]>=5,"blink starts from manual pose");
 ctrl.blink([1]);at(500);check(ctrl.state()[0]>0&&ctrl.state()[1]===20,"independent overlapping blinks");
 const staleAudio=[...timers.values()][0];ctrl.setEnvelope(null);staleAudio();check(ctrl.state()[2]===0&&timers.size===0,"old audio cannot reopen mouth");
 ctrl.setEnvelope(env);audio.currentTime=.06;emit("playing");check(ctrl.state()[2]===20,"new audio");
 audio.currentTime=.12;tick();check(ctrl.state()[2]===0,"media endpoint neutral");
 const staleFrames=[...raf.values()];ctrl.reset();staleFrames.forEach(f=>f(600));check(same(ctrl.state(),[0,0,0])&&raf.size===0,"reset rejects stale frames");
 ctrl.setEye(0,.5);ctrl.setEye(1,.5);ctrl.setEnvelope(env);audio.currentTime=.06;emit("playing");
 emit("pause");check(same(ctrl.state(),[10,10,0]),"pause only mouth");
 emit("playing");emit("seeking");check(same(ctrl.state(),[10,10,0]),"seek only mouth");
 emit("playing");emit("error");check(same(ctrl.state(),[10,10,0]),"error only mouth");
 ctrl.blink([0,1]);ctrl.dispose();check(same(ctrl.state(),[0,0,0])&&raf.size===0&&timers.size===0&&listeners.size===0,"dispose cleanup");
 ctrl.setEye(1,1);ctrl.blink([0]);ctrl.setEnvelope(env);check(same(ctrl.state(),[0,0,0])&&raf.size===0,"disposed remains neutral");
 for(const arg of [[2,1],[0,NaN],[1,-1]]){let rejected=false;try{ctrl.setEye(...arg)}catch(_){rejected=true}check(rejected,"invalid eye input")}
 for(const arg of [[],[0,0],[2]]){let rejected=false;try{ctrl.blink(arg)}catch(_){rejected=true}check(rejected,"invalid blink input")}
 const {rects,patches}=assets;
 check(rects.length===3&&patches.length===3,"three patch groups");
 for(let i=0;i<3;i++){
  check(patches[i].length===21,"21 source patches per channel");
  const r=rects[i];check(r.x>=0&&r.y>=0&&r.x+r.w<=136&&r.y+r.h<=147,"patch in bounds");
  for(const s of patches[i]){const pad=s.endsWith("==")?2:s.endsWith("=")?1:0;check(s.length*3/4-pad===r.w*r.h*4,"exact RGBA patch length")}
  for(let j=0;j<i;j++){const q=rects[j];check(r.x+r.w<=q.x||q.x+q.w<=r.x||r.y+r.h<=q.y||q.y+q.h<=r.y,"disjoint rectangles")}
 }
 check(api.blinkAt(0)===0&&api.blinkAt(100)===1&&api.blinkAt(135)===1&&api.blinkAt(275)===0,"timing unchanged");
 return {assertions,draws:draws.length,patchCount:63};
}
const s=fs.readFileSync(path.join(__dirname,'review-rc98.html'),'utf8');const a=s.indexOf('const rects='),b=s.indexOf(',ctx=document',a);const assets=new Function(s.slice(a,b)+';return {rects,patches};')();console.log(JSON.stringify(runTests(api,assets)));
