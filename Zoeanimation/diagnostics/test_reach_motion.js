'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),M=require('../../zoeos_ui/web/hand-mesh'),F=require('../../zoeos_ui/web/arm-finger-ik'),R=require('../../zoeos_ui/web/reach-motion');
function fixture(){
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 return M.build(d,{signs:Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,1])),vertices:[[13,20],[15,20],[13,30]].map(position=>({position,weights:[{bone:'index.MCP',weight:1}]})),triangles:[[0,1,2]]});
}
const target=r=>F.forward(F.geometry(r),[30,20,10,25,45,20])[6];
function until(m,phase,max=1000){for(let i=0;i<max;i++){const s=m.update(1/120);if(s.phase===phase)return s;}throw Error('Phase not reached: '+phase);}
test('reach, numerical hold, and automatic return to rest',()=>{
 const r=fixture(),m=R.create(r);assert.equal(m.start(target(r)),true);
 assert.equal(m.snapshot().phase,'reaching');assert.equal(m.snapshot().targetHeld,false);
 const h=until(m,'holding');assert.ok(h.error<=.5);assert.equal(h.targetHeld,true);assert.equal(h.physicalContactVerified,false);
 const end=until(m,'idle');assert.deepEqual(end.angles,[0,0,0,0,0,0]);assert.equal(end.targetHeld,false);
});
test('joint rates bounded and lengths preserved during approach',()=>{
 const r=fixture(),g=F.geometry(r),m=R.create(r,{maxRate:90});m.start(target(r));let prev=m.snapshot();
 for(let i=0;i<500&&prev.phase==='reaching';i++){const s=m.update(1/120);s.angles.forEach((v,j)=>assert.ok(Math.abs(v-prev.angles[j])<=90/120+1e-6));for(let j=1;j<7;j++){const len=c=>Math.hypot(c[j][0]-c[j-1][0],c[j][1]-c[j-1][1]);assert.ok(Math.abs(len(s.chain)-len(g.rest))<1e-8);}prev=s;}
 assert.equal(prev.phase,'holding');
});
test('retarget begins at current pose without a position jump',()=>{
 const r=fixture(),m=R.create(r);m.start(target(r));m.update(.1);const a=m.snapshot();
 const t=F.forward(F.geometry(r),[15,10,5,20,20,10])[6];assert.equal(m.retarget(t),true);assert.deepEqual(m.snapshot().angles,a.angles);assert.equal(m.snapshot().targetHeld,false);assert.ok(until(m,'holding').error<=.5);
});
test('release during reach returns without snapping',()=>{
 const r=fixture(),m=R.create(r);m.start(target(r));m.update(.1);const a=m.snapshot();
 assert.equal(m.release(),true);assert.deepEqual(m.snapshot().angles,a.angles);assert.equal(m.snapshot().phase,'returning');assert.deepEqual(until(m,'idle').angles,[0,0,0,0,0,0]);
});
test('unreachable target is blocked and does not move or claim hold',()=>{
 const r=fixture(),m=R.create(r);assert.equal(m.start([1000,1000]),false);const s=m.update(.1);assert.equal(s.phase,'blocked');assert.equal(s.reason,'outside_length_bound');assert.deepEqual(s.angles,[0,0,0,0,0,0]);assert.equal(s.targetHeld,false);
});
test('guard rejection during motion freezes last accepted pose',()=>{
 const r=fixture();let allow=true;const m=R.create(r,{guard:()=>allow});m.start(target(r));m.update(.1);const before=m.snapshot();allow=false;
 const s=m.update(.1);assert.equal(s.phase,'blocked');assert.equal(s.reason,'pose_guard');assert.deepEqual(s.angles,before.angles);assert.equal(s.targetHeld,false);
});
test('hold guard rechecked; bad clock rejected',()=>{
 const r=fixture();let allow=true;const m=R.create(r,{guard:()=>allow});m.start(target(r));until(m,'holding');allow=false;assert.equal(m.update(.01).phase,'blocked');assert.throws(()=>m.update(NaN));assert.throws(()=>m.update(.2));
});
test('initial guard or target pose failure prevents starting',()=>{
 const r=fixture(),m=R.create(r,{guard:a=>a.every(v=>v===0)});assert.equal(m.start(target(r)),false);assert.equal(m.snapshot().reason,'pose_guard');
});
