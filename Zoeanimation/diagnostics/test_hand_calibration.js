'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration');
test('canonical wrist and 20 digit landmarks per side',()=>{
 for(const side of ['left','right']){
  const d=C.createDraft(side);assert.deepEqual(d.wrist,C.SPRITES[side].wrist);
  assert.equal(C.validate(d).unresolved.length,20);assert.equal(C.validate(d).renderReady,false);
 }
});
test('assign and hide a landmark without mutating input',()=>{
 const a=C.createDraft('left'),b=C.setJoint(a,'index.MCP',[20,40]);
 assert.equal(a.joints['index.MCP'],null);assert.deepEqual(b.joints['index.MCP'],[20,40]);
 const c=C.setJoint(b,'index.PIP','hidden');assert.deepEqual(C.validate(c).hidden,['index.PIP']);
});
test('out of bounds and unknown keys rejected',()=>{
 const d=C.createDraft('right');assert.throws(()=>C.setJoint(d,'index.tip',[39,0]));
 assert.throws(()=>C.setJoint(d,'bogus',[2,3]));assert.throws(()=>C.setJoint(d,'index.tip',[NaN,0]));
});
test('degenerate segment explicitly flagged',()=>{
 let d=C.createDraft('left');d=C.setJoint(d,'index.MCP',[20,40]);d=C.setJoint(d,'index.PIP',[20,40]);
 assert.deepEqual(C.validate(d).degenerate,['index.PIP']);
});
test('even complete landmarks do not imply rig readiness',()=>{
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[10+Math.floor(i/4)*3,30+(i%4)*5]);
 assert.equal(C.validate(d).landmarksComplete,true);assert.equal(C.validate(d).renderReady,false);
});
test('canonical wrist, schema and source hash cannot be swapped',()=>{
 const d=C.createDraft('left');assert.throws(()=>C.validate({...d,wrist:[0,0]}));
 assert.throws(()=>C.validate({...d,sourceSha256:'bad'}));
 assert.throws(()=>C.validate({...d,side:'unknown'}));
});
