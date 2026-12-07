const test=require('node:test');const assert=require('node:assert/strict');
const api=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api){
 let t=0,n=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const a=api.createVisualAttention(()=>t),b=[0,0,0,.5,.8],o=[0,0],travel=[100,100],open=[0,0,0,0,0];
 const at=(time,act='idle',reduced=false,base=b)=>{t=time;return a.compose(base,o,travel,act,reduced)};
 check(at(0)===b,"no target preserves runtime");
 check(!a.report('bad',[0,0]),"unknown kind");check(!a.report('pointer',[NaN,0]),"invalid point");check(!a.report('pointer',[1,1],15001),"ttl cap");
 const p=[100,0];check(a.report('pointer',p),"pointer accepted");p[0]=-100;
 let f=at(120);check(Math.abs(f[0]-(1-Math.exp(-1)))<1e-12&&f[1]===0,"RC102 smoothing and copied target");
 check(f.slice(2).join(',')===b.slice(2).join(','),"blink and mouth independent");
 check(at(240,'speaking')[0]<f[0],"pointer suppressed in speech");
 a.report('conversation_text',[-100,0]);f=at(360,'speaking');check(f[0]<0,"conversation attention");
 a.report('task',[0,100]);f=at(480,'thinking');check(f[1]>0,"task priority");
 a.report('interaction',[100,0]);f=at(600);check(f[0]>0,"interaction priority");
 a.report('owner_focus',[-100,0]);f=at(720);check(f[0]<0,"owner priority");
 a.release('owner_focus');f=at(840);check(f[0]>0,"release restores next priority");
 a.clear();t=0;a.report('pointer',[100,100]);at(0);f=at(120);check(Math.abs(f[0]-(1-Math.exp(-1))/Math.sqrt(2))<1e-12,"unit vector bound");
 a.clear();t=0;a.report('pointer',[100,0],200);at(0);f=at(120);check(at(240)[0]<f[0],"expired target decays");
 for(let i=360;i<=1200;i+=120)f=at(i);check(f===b,"returns runtime gaze");
 a.clear();t=0;a.report('pointer',[100,0]);at(0);at(120);f=at(130,'idle',true);check(f[0]===0&&f[1]===0&&f[4]===.8,"reduced motion preserves speech");
 check(at(140)===b,"reduced clears targets");
 a.report('pointer',[100,0]);at(150);at(270);check(at(200)===b,"backward clock clears");
 a.report('pointer',[100,0]);at(210);check(at(900)===b,"suspension no replay");
 check(at(NaN)===b,"invalid clock");
 a.clear();t=0;a.report('pointer',[100,0]);at(0,'idle',false,null);f=at(120,'idle',false,null);check(f[0]>0&&f[4]===0,"idle gaze without metadata");
 const speech=api.createSpeechFace(()=>t),blink=api.createAutoBlink(()=>t,()=>0);
 a.clear();t=0;blink.compose(open,true);
 for(let i=400;i<2500;i+=400){t=i;blink.compose(open,true);}
 t=2500;blink.compose(open,true);a.report('owner_focus',[100,0]);a.compose(null,o,travel);
 speech.event('start',{artifact_id:'a'});speech.event('mouth',{artifact_id:'a',opening:.9,active:true});
 t=2600;f=blink.compose(a.compose(speech.compose(open),o,travel,'speaking'),true);
 check(f[0]>0&&f[2]===1&&f[3]===1&&f[4]===.9,"combined gaze blink speech");
 check(b.join(',')==='0,0,0,0.5,0.8',"base unchanged");
 return n;
}
test('attention priorities, expiry and concurrent gaze blink speech',()=>assert.equal(checks(api),24));
