'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {LIMITS,targets,normalizeWrist}=require('../../zoeos_ui/web/hand-articulation');
test('point extends only selected index and curls other fingers',()=>{
 for(const side of ['left','right']){
  const p=targets({gesture:'point',pointSide:side});
  assert.deepEqual(p[side].index,[0,0,0]);assert.deepEqual(p[side].middle,[60,85,55]);
  assert.deepEqual(p[side==='left'?'right':'left'].index,[12,20,12]);
 }
});
test('all semantic targets remain inside configured flexion limits',()=>{
 for(const gesture of ['idle','point','wave'])for(const side of ['left','right']){
  const p=targets({gesture,pointSide:side});
  for(const h of [p.left,p.right])for(const [digit,angles] of Object.entries(h))angles.forEach((v,i)=>assert.ok(v>=0&&v<=LIMITS[digit==='thumb'?'thumb':'finger'][i]));
 }
});
test('wave rotates only right wrist, continuously and within bounds',()=>{
 for(let i=0;i<100;i++){const p=targets({gesture:'wave',clock:i/100});assert.equal(p.wrist.left,0);assert.ok(Math.abs(p.wrist.right)<=12);}
 assert.notEqual(targets({gesture:'wave',clock:.1}).wrist.right,0);
});
test('paused, moving and suspended gestures return neutral wrist',()=>{
 for(const flag of ['paused','moving','suspended'])assert.deepEqual(targets({gesture:'wave',clock:.1,[flag]:true}).wrist,{left:0,right:0});
});
test('invalid wrist packet resets both channels',()=>{
 for(const p of [null,{}, {left:21,right:0},{left:0,right:NaN},{left:'4',right:0}])assert.deepEqual(normalizeWrist(p),{left:0,right:0});
 assert.deepEqual(normalizeWrist({left:-20,right:20}),{left:-20,right:20});
});
test('unknown gestures and invalid clock stay finite',()=>{assert.deepEqual(targets({gesture:'unknown'}).wrist,{left:0,right:0});assert.equal(targets({gesture:'wave',clock:Infinity}).wrist.right,0);});
