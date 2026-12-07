const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const a=source.indexOf('function live950Scheduler('),b=source.indexOf('let live950Run=',a);assert.ok(a>=0&&b>a);
 const code=['function faceBounds(','function neutralFaceState(','const mouthKeys=','const visemeRows=','function visemeState(','function blendHandState(','function clip930Copy(','const layer940Upper=','const live950Profiles=','const live950Gesture='].map(line).join('\n')+'\n'+source.slice(a,b);
 // Fixture adapters for clip validation/sampling and finger preset data.
 return new Function('clip930Normal','motionSample','gestureTarget',code+'\nreturn {live950Scheduler,neutralFaceState,visemeState};')(x=>x,x=>x.keyframes[0],()=>({bases:[0,0,0,0,0],fingers:[[0],[0],[0],[0],[0]]}));
}
const f=extract(source);
function base(i=0){const hand=()=>({wrist:i,bases:[0,0,0,0,0],fingers:[[0],[0],[0],[0],[0]]});return {t:0,pose:{sl:Math.sin(i)*20,sr:-Math.sin(i)*20,el:i,er:-i,hl:i,hr:-i,kl:-i,kr:i},hands:{L:hand(),R:hand()},face:{...f.neutralFaceState(),lb:.7,rb:.2,lx:1,rx:-1,tilt:2},motion:{root:{x:i,y:0},secondary:{chest:.2,hair:Math.sin(i),hairOn:true},scene:null}}}
const create=()=>f.live950Scheduler({keyframes:[base()]},{profile:'expressive'});
test('unilateral gesture never rewinds unrelated walking arm, hand, lower body or hair',()=>{
 const s=create();s.enqueue({lane:'gesture',kind:'wave',side:'R',duration:1});
 let changed=false;
 for(let i=1;i<=25;i++){const b=base(i*.03),r=s.advance(.01,b);
 for(const k of ['sl','el','hl','hr','kl','kr'])assert.equal(r.pose[k],b.pose[k],k);
 assert.equal(r.hands.L.wrist,b.hands.L.wrist);assert.equal(r.motion.secondary.hair,b.motion.secondary.hair);assert.equal(r.face.lb,b.face.lb);changed||=r.pose.sr!==b.pose.sr;}
 assert.ok(changed);
});
test('cancelled gesture releases only the previously owned arm',()=>{
 const s=create(),id=s.enqueue({lane:'gesture',kind:'wave',side:'R',duration:2});
 const a=s.advance(.3,base(.3));s.cancel(id);
 const b=base(.4),r=s.advance(0,b);assert.equal(r.pose.sr,a.pose.sr);assert.equal(r.pose.sl,b.pose.sl);
 const end=s.advance(.2,b);assert.equal(end.pose.sr,b.pose.sr);assert.equal(end.hands.R.wrist,b.hands.R.wrist);
});
test('priority interruption releases old side and respects contact locks',()=>{
 const s=create();s.enqueue({lane:'gesture',kind:'wave',side:'R',duration:2,priority:1});const a=s.advance(.3,base(.3));
 s.enqueue({lane:'gesture',kind:'point',side:'L',duration:1,priority:10});const b=base(.4),r=s.advance(0,b);assert.equal(r.pose.sr,a.pose.sr);
 s.configure({lockR:true});const q=s.advance(.05,b);assert.equal(q.pose.sr,b.pose.sr);assert.equal(q.hands.R.wrist,b.hands.R.wrist);assert.equal(s.status().owner.R,'contact');
});
test('external voice takeover discards stale queued speech without disturbing active gesture or motion',()=>{
 const s=create();s.enqueue({lane:'gesture',kind:'wave',side:'R',duration:2});s.enqueue({lane:'speech',kind:'A',duration:1});s.enqueue({lane:'speech',kind:'E',duration:1});
 s.advance(.2,base(.2));s.configure({externalSpeech:true});
 const b=base(.3);Object.assign(b.face,f.visemeState('U'));const r=s.advance(.1,b);
 for(const k of Object.keys(b.face))assert.equal(r.face[k],b.face[k],k);
 assert.ok(s.status().lanes.gesture.active!==null);assert.equal(s.status().lanes.speech.active,null);assert.equal(s.status().lanes.speech.queued.length,0);
 assert.throws(()=>s.enqueue({lane:'speech',kind:'A'}));s.configure({externalSpeech:false});const end=s.advance(.2,base(.5));assert.equal(end.face.jaw,0);assert.equal(s.status().lanes.speech.active,null);
});
test('scene scheduler speech can start again explicitly after external voice ends',()=>{
 const s=create();s.configure({externalSpeech:true});s.configure({externalSpeech:false});s.enqueue({lane:'speech',kind:'A',duration:1});const r=s.advance(.3,base(.3));assert.ok(r.face.jaw>.8);assert.equal(r.face.lb,.7);assert.equal(r.face.tilt,2);
});
