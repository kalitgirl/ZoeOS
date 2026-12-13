'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-frame-cache-review.js');
test('bounded lossless frame storage and replacement accounting',()=>{
 const c=api.create({maxBytes:10,maxFrames:3}),t=c.reset(),b=size=>({size,type:'image/png'});
 assert.equal(c.put(t,0,b(4)),true);assert.equal(c.put(t,1,b(6)),true);
 assert.throws(()=>c.put(t,2,b(1)),/cache_budget_exceeded/);
 assert.equal(c.status().bytes,10);assert.equal(c.put(t,0,b(2)),true);assert.equal(c.status().bytes,8);
 assert.throws(()=>c.put(t,3,b(1)),/invalid_frame/);
 assert.throws(()=>c.put(t,2,{size:1,type:'image/jpeg'}),/invalid_frame/);
 const n=c.reset();assert.equal(c.get(t,0),null);assert.equal(c.put(t,0,b(1)),false);assert.equal(c.get(n,0),null);
 assert.equal(c.status().activationAllowed,false);
});
test('clock lookup does not request future keyframes',()=>{
 const t=[0,.016,.032,.048];
 for(const [x,i] of [[0,0],[.015,0],[.016,1],[.031,1],[.032,2],[2,3]])assert.equal(api.indexAt(t,x),i);
});
