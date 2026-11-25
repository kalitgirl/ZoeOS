'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {branch,reference,audit}=require('./knee_audit');
const rest=x=>({hip:{x,y:490},knee:{x,y:690},ankle:{x,y:890}});
test('straight canonical anchors have no bend sign',()=>{
  for(const x of [300,400]) {const a=rest(x);assert.equal(branch(a.hip,a.knee,a.ankle),null);}
});
test('positive bridge flexion yields the same reference sign for both legs',()=>{
  for(const x of [300,400]) for(const h of [-39,0,39]) for(const k of [4,20,51]) assert.equal(reference(rest(x),h,k).sign,-1);
});
test('opposite branch is flagged, despite preserved lengths',()=>{
  const a=rest(300), p=reference(a,0,-20), r=audit(a,p,-1);
  assert.equal(r.direction,'reversed');assert.equal(r.lengthsPreserved,true);
});
test('reference agrees with audit',()=>{
  const a=rest(400),p=reference(a,15,30);const r=audit(a,p,-1);
  assert.equal(r.direction,'match');assert.equal(r.lengthsPreserved,true);
});
test('stretched shin is flagged',()=>{
  const a=rest(300),p=reference(a,0,20);p.ankle={x:p.ankle.x,y:p.ankle.y+20};
  assert.equal(audit(a,p,-1).lengthsPreserved,false);
});
test('straight pose is indeterminate rather than reversed',()=>{
  const a=rest(300);assert.equal(audit(a,a,-1).direction,'indeterminate');
});
test('invalid geometry is rejected',()=>{
  assert.throws(()=>reference(rest(300),NaN,20));assert.throws(()=>audit(rest(300),rest(300),0));
});
