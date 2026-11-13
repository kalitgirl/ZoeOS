'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const policy=require('../zoeos_ui/web/facial-rig-policy.js');
const manifest=require('../zoeos_ui/assets/zoe-v510-facial-capabilities.json');
test('current canonical artwork cannot receive unsupported facial movement',()=>{
 assert.deepEqual(policy.resolve({headYaw:1,eyeX:1},manifest.capabilities,{blink:1}),
 {headYaw:0,headPitch:0,eyeX:0,eyeY:0,blink:0});
});
test('future independent facial channels are bounded and opt-in',()=>{
 assert.deepEqual(policy.resolve({headYaw:99,headPitch:-99,eyeX:99,eyeY:NaN},
 {headYaw:true,headPitch:true,eyeX:true,eyeY:true,blink:true},{blink:9}),
 {headYaw:.36,headPitch:-.18,eyeX:.72,eyeY:0,blink:1});
});
test('reduced motion and unknown fields never leak into face output',()=>{
 const result=policy.resolve({eyeX:1,secret:'private'},{eyeX:true,blink:true},{blink:1,reducedMotion:true});
 assert.deepEqual(result,{headYaw:0,headPitch:0,eyeX:0,eyeY:0,blink:0});
});
