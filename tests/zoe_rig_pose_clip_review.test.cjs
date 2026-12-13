'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-pose-clip-review.js');
const clip=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/RC163_Walk_Review.json');
const fixtures=require('./fixtures/zoe_rc162_locomotion_frames.json');
const samples=fixtures.frames.filter(f=>f.side==='L').slice(0,3).map((f,i)=>({t:i*.016,frame:f.frame}));
test('canonical motion clip channels, bounds and neutral voice',()=>{
 const compiled=api.compile(samples,'L');
 assert.equal(compiled.keyframes.length,samples.length);
 for(const c of [compiled,clip]){
  assert.equal(c.schema,'zoe-motion-clip-v1');
  for(const f of c.keyframes){
   assert.equal(f.face.jaw,0);assert.equal(f.face.lb,0);assert.equal(f.face.rb,0);
   assert.equal(Object.keys(f.pose).length,8);
   assert.ok(Object.values(f.pose).every(v=>Number.isFinite(v)&&Math.abs(v)<=80));
   assert.ok(f.pose.kl<=0&&f.pose.kr<=0);
   assert.equal(f.spine.enabled,false);
   assert.ok(Number.isFinite(f.motion.root.x)&&Number.isFinite(f.motion.root.y));
  }
 }
 assert.equal(clip.keyframes.length,163);assert.equal(clip.keyframes.at(-1).t,2.592);
});
test('reject invalid sample times and malformed sequences',()=>{
 assert.throws(()=>api.compile([],'L'),/invalid_sequence/);
 assert.throws(()=>api.compile(samples,'X'),/invalid_sequence/);
 assert.throws(()=>api.compile([{...samples[0],t:.1},samples[1]],'L'),/invalid_time/);
 assert.throws(()=>api.compile([samples[0],{...samples[1],t:0}],'L'),/invalid_time/);
});
function mock(){
 const state={engine:{version:'12.93.00',protocol:1,active:false,voice:false},motion:{playing:false},dynamics:{owner:'editor',busy:false},calls:[]};
 const root={ZoeCharacterEngine:{status:()=>state.engine},ZoeMotion:{status:()=>state.motion,load:c=>{state.calls.push('load');return true;},render:t=>{state.calls.push('render');return true;}},ZoeCharacterDynamics:{status:()=>state.dynamics}};
 return {state,root};
}
test('preview ownership and fail-closed handling',()=>{
 const {state,root}=mock(),c=api.create(root);
 assert.equal(c.status().activationAllowed,false);
 assert.equal(c.load(clip),true);assert.equal(c.render(0),true);
 assert.deepEqual(state.calls,['load','render']);
 assert.throws(()=>c.load(clip),/reload_preview_required/);
 state.engine.voice=true;assert.throws(()=>c.render(.1),/preview_ownership_conflict/);
 assert.equal(c.status().failed,true);assert.equal(c.status().loaded,false);
 assert.deepEqual(state.calls,['load','render']);
 assert.throws(()=>c.load(clip),/preview_failed_reload_required/);
});
test('missing owner, wrong version and renderer failure do not take production ownership',()=>{
 assert.throws(()=>api.create({}),/missing_preview_api/);
 for(const mutate of [s=>s.engine.active=true,s=>s.engine.version='13.42.00',s=>s.motion.playing=true,s=>s.dynamics.owner='runtime',s=>s.dynamics.busy=true]){
  const {state,root}=mock();mutate(state);const c=api.create(root);
  assert.throws(()=>c.load(clip),/preview_ownership_conflict/);assert.deepEqual(state.calls,[]);
 }
 const {root}=mock();root.ZoeMotion.render=()=>false;const c=api.create(root);c.load(clip);
 assert.throws(()=>c.render(0),/preview_render_failed/);assert.equal(c.status().failed,true);
});
