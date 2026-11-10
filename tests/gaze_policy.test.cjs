'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const gaze=require('../zoeos_ui/web/gaze-policy.js');
test('head and eyes are independently bounded, no neck stretch',()=>{
 const t=gaze.target(100,-100);
 assert.ok(Math.abs(t.headYaw)<=.36&&Math.abs(t.headPitch)<=.18);
 assert.ok(Math.abs(t.eyeX)<=.72&&Math.abs(t.eyeY)<=.62);
 assert.ok(Math.abs(t.eyeX)>Math.abs(t.headYaw));
});
test('reduced motion is neutral and invalid coordinates are safe',()=>{
 assert.deepEqual(gaze.target(Infinity,NaN),gaze.target(0,0));
 assert.deepEqual(gaze.target(1,1,{reducedMotion:true}),gaze.target(0,0));
});
test('interrupted gaze transitions remain continuous',()=>{
 const a=gaze.smooth(gaze.target(0,0),gaze.target(1,1),.016);
 const b=gaze.smooth(a,gaze.target(-1,-1),.016);
 assert.ok(b.eyeX<a.eyeX&&b.eyeX>-.72);
 assert.ok(Object.values(b).every(Number.isFinite));
});
