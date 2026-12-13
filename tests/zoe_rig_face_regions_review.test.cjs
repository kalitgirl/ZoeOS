'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-face-regions-review.js');
const E=['lx','ly','lb','lBrow','rx','ry','rb','rBrow'];
function fixture(){
 const width=136,height=147,source=new Uint8ClampedArray(width*height*4).fill(50);
 let eyes=0,mouth=0;
 const eyeKernel=(q,s,d,w)=>{eyes++;d[(75*w+30)*4]=50+q.lb*32;};
 const mouthKernel=(q,s,d,w)=>{mouth++;d[(125*w+68)*4]=50+q.jaw*32;};
 const c=api.create({source,width,height,mouthKeys:['jaw'],eyeKernel,mouthKernel});
 const face=Object.fromEntries([...E,'jaw'].map(k=>[k,0]));
 return {c,source,width,face,counts:()=>[eyes,mouth]};
}
test('mouth-only changes reuse the eye region and restore the neutral source',()=>{
 const {c,source,width,face,counts}=fixture(),eye=(75*width+30)*4,mouth=(125*width+68)*4;
 let p=c.update({...face,lb:1,jaw:.5});assert.equal(p[eye],82);assert.equal(p[mouth],66);
 p=c.update({...face,lb:1,jaw:1});assert.equal(p[eye],82);assert.equal(p[mouth],82);assert.deepEqual(counts(),[1,2]);
 p=c.update({...face,lb:1,jaw:0});assert.equal(p[eye],82);assert.equal(p[mouth],50);
 p=c.update(face);assert.deepEqual(p,source);assert.deepEqual(counts(),[2,4]);
 assert.equal(c.status().activationAllowed,false);
});
test('quantised identical frames reuse both regions; malformed input does not mutate',()=>{
 const {c,face,counts}=fixture();c.update({...face,jaw:.5});c.update({...face,jaw:.501});
 assert.deepEqual(counts(),[1,1]);assert.equal(c.status().hits,1);
 assert.throws(()=>c.update({...face,jaw:NaN}),/invalid_face/);assert.deepEqual(counts(),[1,1]);
 assert.throws(()=>api.create({source:new Uint8ClampedArray(4),width:1,height:1}),/invalid_texture/);
});
