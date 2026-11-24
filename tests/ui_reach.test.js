const test=require('node:test');
const assert=require('node:assert/strict');
const {plan}=require('../zoeos_ui/web/ui-reach.js');
const base={shoulder:{x:0,y:0},target:{x:60,y:20},upper:40,forearm:35};
const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
test('reach preserves both bone lengths and target',()=>{
  const p=plan(base);assert.equal(p.status,'ready');
  assert.ok(Math.abs(distance(p.shoulder,p.elbow)-40)<1e-9);
  assert.ok(Math.abs(distance(p.elbow,p.wrist)-35)<1e-9);
  assert.deepEqual(p.wrist,base.target);assert.equal(p.executionAuthorized,false);
});
test('unreachable and too-close targets require repositioning',()=>{
  for(const x of [100,1]) assert.equal(plan({...base,target:{x,y:0}}).status,'reposition_required');
});
test('both elbow bend directions preserve lengths',()=>{
  const a=plan(base),b=plan({...base,bend:-1});assert.notDeepEqual(a.elbow,b.elbow);
  assert.ok(Math.abs(distance(b.elbow,b.wrist)-35)<1e-9);
});
test('reduced motion suppresses reaching',()=>assert.equal(plan({...base,reducedMotion:true}).status,'neutral'));
test('invalid inputs are rejected',()=>{
  for(const upper of [0,-1,NaN,Infinity]) assert.throws(()=>plan({...base,upper}));
});
