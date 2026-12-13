'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-facial-compositor-review.js');
const frame={pose:{hl:0},hands:{},spine:{},feet:{},motion:{root:{x:0,y:0},secondary:{hair:0}},face:{tilt:0,yaw:0,pitch:0,jaw:0,lb:0}};
const clone=x=>JSON.parse(JSON.stringify(x));
test('facial deformation shares prefix but head, hair, root, joint and configuration changes invalidate it',()=>{
 const k=api.key(frame,'a'),f=clone(frame);f.face.jaw=.8;f.face.lb=1;assert.equal(api.key(f,'a'),k);
 for(const change of [x=>x.face.tilt=1,x=>x.face.yaw=1,x=>x.face.pitch=1,x=>x.motion.secondary.hair=1,x=>x.motion.root.x=1,x=>x.pose.hl=1,x=>x.hands.L={},x=>x.spine.enabled=true,x=>x.feet.L={}]){const x=clone(frame);change(x);assert.notEqual(api.key(x,'a'),k);}
 assert.notEqual(api.key(frame,'b'),k);
});
test('cache misses, reuse, explicit invalidation and failed replay',()=>{
 const c=api.create();let n=0;
 const full=()=>++n, replay=x=>assert.equal(x,n);
 assert.equal(c.resolve('a',full,replay),'full');assert.equal(c.resolve('a',full,replay),'reuse');
 assert.equal(c.resolve('b',full,replay),'full');c.clear();assert.equal(c.resolve('b',full,replay),'full');
 assert.throws(()=>c.resolve('b',full,()=>{throw Error('failure');}),/failure/);
 assert.equal(c.resolve('b',full,replay),'full');assert.equal(c.status().activationAllowed,false);
 assert.deepEqual(c.status(),{hits:1,misses:4,activationAllowed:false});
});
