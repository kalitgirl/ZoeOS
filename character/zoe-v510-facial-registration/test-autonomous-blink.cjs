const api=require('./facial-playback-review.js');
function runAuto(api){
 let count=0;function check(ok,label){if(!ok)throw Error(label);count++}
 let time=0,seq=0,random=.5;const timers=new Map(),raf=new Map(),listeners=new Map(),draws=[];
 const audio={duration:.12,currentTime:.06,paused:false,seeking:false,ended:false,readyState:4,addEventListener(e,f){listeners.set(e,f)},removeEventListener(e,f){if(listeners.get(e)===f)listeners.delete(e)}};
 const ctrl=api.create(audio,s=>draws.push(s),{now:()=>time,random:()=>random,requestFrame:f=>{raf.set(++seq,f);return seq},cancelFrame:i=>raf.delete(i),schedule:(fn,ms)=>{timers.set(++seq,{fn,ms});return seq},clear:i=>timers.delete(i)});
 const auto=()=>[...timers.entries()].find(([,v])=>v.ms>=2500);
 const at=t=>{time=t;for(const [id,f] of [...raf])if(raf.delete(id))f(t)};
 const fire=()=>{const [id,v]=auto();timers.delete(id);time+=v.ms;v.fn();return time};
 const same=(...s)=>ctrl.state().join(',')===s.join(',');
 check(!ctrl.autoEnabled()&&!auto(),"off by default");
 ctrl.setAuto(true);check(auto()[1].ms===4000,"midpoint delay");ctrl.setAuto(true);check(timers.size===1,"enable idempotent");
 let start=fire();check(raf.size===2,"both eyes scheduled");at(start+100);check(same(20,20,0),"closed");at(start+275);check(same(0,0,0),"reopened");
 const env={version:1,kind:"rms_mouth_open",frame_ms:40,duration_ms:120,levels:[0,1,.5]};ctrl.setEnvelope(env);listeners.get("playing")();check(same(0,0,20),"speech open");
 start=fire();at(start+100);check(same(20,20,20),"spontaneous blink during speech");
 listeners.get("waiting")();check(same(20,20,0)&&ctrl.autoEnabled(),"buffer neutralises only mouth");
 const staleFrames=[...raf.values()];ctrl.setEye(0,.4);check(same(8,0,0)&&!ctrl.autoEnabled()&&!auto(),"manual overrides autonomous motion");
 staleFrames.forEach(f=>f(start+150));check(same(8,0,0),"stale automatic callbacks rejected");
 ctrl.setAuto(true);start=fire();check(raf.size===0&&same(8,0,0),"held pose not overridden");
 ctrl.setEye(0,0);ctrl.setAuto(true);const staleAuto=auto()[1].fn;ctrl.setAuto(false);staleAuto();check(!auto()&&raf.size===0,"disabled timer rejected");
 random=0;ctrl.setAuto(true);check(auto()[1].ms===2500,"minimum delay");
 ctrl.setAuto(false);random=1;ctrl.setAuto(true);check(auto()[1].ms===5500,"maximum delay");
 ctrl.setAuto(false);random=NaN;ctrl.setAuto(true);check(auto()[1].ms===4000,"invalid RNG fallback");
 start=fire();at(start+100);ctrl.blink([0]);check(!ctrl.autoEnabled()&&raf.size===1&&ctrl.state()[1]===0,"manual wink supersedes automatic blink");
 at(start+200);check(same(20,0,0),"manual wink completes closure");at(start+375);
 ctrl.setAuto(true);start=fire();at(start+100);ctrl.reset();check(same(0,0,0)&&!auto()&&raf.size===0,"reset cancels autonomy");
 ctrl.setAuto(true);const stale=auto()[1].fn;ctrl.dispose();stale();ctrl.setAuto(true);check(!auto()&&raf.size===0&&listeners.size===0&&!ctrl.autoEnabled(),"dispose terminal");
 let invalid=false;try{ctrl.setAuto(1)}catch(_){invalid=true}check(invalid,"strict boolean");
 return {assertions:count};
}
console.log(JSON.stringify(runAuto(api)));
