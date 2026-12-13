'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-regional-raster-review.js');
test('integer-aligned bounds conservatively enclose radial support with guard pixels',()=>{
 for(const x of [-20,0,10.2,350.5,699,720])for(const y of [-20,0,500.3,999,1020])for(const r of [1,18,28,45]){
  const b=api.bounds(x,y,r);
  if(!b){assert.ok(x+r+2<=0||x-r-2>=700||y+r+2<=0||y-r-2>=1000);continue;}
  assert.ok(b.x>=0&&b.y>=0&&b.x+b.w<=700&&b.y+b.h<=1000);
  assert.ok([b.x,b.y,b.w,b.h].every(Number.isSafeInteger));
  assert.ok(b.x<=Math.max(0,x-r)&&b.y<=Math.max(0,y-r));
  assert.ok(b.x+b.w>=Math.min(700,x+r)&&b.y+b.h>=Math.min(1000,y+r));
 }
 assert.throws(()=>api.bounds(NaN,0,2),/invalid_bounds/);
 assert.throws(()=>api.bounds(0,0,0),/invalid_bounds/);
});
test('scratch canvases are reused and reset, with nominal memory accounted for',()=>{
 let made=0,clears=0;const c=api.create(()=>{made++;return {width:0,height:0,getContext(){return {setTransform(){},clearRect(){clears++;}};}};});
 const a=c.prepare({x:0,y:0,w:20,h:30}),b=c.prepare({x:3,y:4,w:10,h:10});
 assert.equal(made,3);assert.equal(a,b);assert.equal(clears,6);
 assert.deepEqual(c.status(),{regions:2,scratchPixels:2100,peakNominalBytes:7200,activationAllowed:false});
});
