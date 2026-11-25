'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),M=require('../../zoeos_ui/web/hand-mesh'),P=require('../../zoeos_ui/web/pinch-ik');
function fixture(sign=1){
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 // Synthetic coincident tips, different bases and nonzero segment lengths.
 d=C.setJoint(d,'thumb.tip',[13,50]);
 const mesh={signs:Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,sign])),vertices:[[8,20],[10,20],[8,30]].map(position=>({position,weights:[{bone:'thumb.CMC',weight:1}]})),triangles:[[0,1,2]]};
 return M.build(d,mesh);
}
const neutral=()=>Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]]));
test('thumb forward agrees with existing mesh for both signed bends',()=>{
 for(const sign of [-1,1]){
  const r=fixture(sign),a=neutral();a.thumb=[25,40];
  const chain=M.deform(r,a,{thumbSweep:-20}).chains.thumb,q=P.forward(P.geometry(r),[-20,25,40]);
  q.forEach((v,i)=>assert.ok(Math.hypot(v[0]-chain[i][0],v[1]-chain[i][1])<1e-8));
 }
});
test('reachable thumb targets converge for both bend signs',()=>{
 for(const sign of [-1,1]){
  const r=fixture(sign),g=P.geometry(r);
  for(const a of [[0,0,0],[-20,25,40],[15,40,60]]){
   const p=P.thumb(r,P.forward(g,a)[3]);assert.equal(p.status,'within_tolerance');assert.ok(p.error<=.5);assert.ok(p.evaluations<1000);
  }
 }
});
test('coordinated neutral pinch meets the same target',()=>{
 const r=fixture(),p=P.solve(r,[13,50]);
 assert.equal(p.status,'within_tolerance');assert.ok(p.separation<=.5);assert.equal(p.physicalContactVerified,false);assert.equal(p.renderReady,false);
});
test('both fingers must reach; outside target does not stretch thumb',()=>{
 const r=fixture(),p=P.solve(r,[100,100]);assert.equal(p.status,'outside_length_bound');
 const g=P.geometry(r);for(let i=1;i<4;i++)assert.ok(Math.abs(Math.hypot(p.thumb.chain[i][0]-p.thumb.chain[i-1][0],p.thumb.chain[i][1]-p.thumb.chain[i-1][1])-Math.hypot(g.rest[i][0]-g.rest[i-1][0],g.rest[i][1]-g.rest[i-1][1]))<1e-8);
});
test('deterministic result stays inside bounds without mutation',()=>{
 const r=fixture(),before=JSON.stringify(r),p=P.solve(r,[5,42]);
 assert.deepEqual(p,P.solve(r,[5,42]));assert.equal(JSON.stringify(r),before);
 assert.ok(Math.abs(p.thumbSweep)<=30);assert.ok(p.thumbFlex[0]>=0&&p.thumbFlex[0]<=55);assert.ok(p.thumbFlex[1]>=0&&p.thumbFlex[1]<=80);
});
test('invalid thumb values, target, and missing geometry rejected',()=>{
 const r=fixture();assert.throws(()=>P.thumb(r,[1,2],{initial:[31,0,0]}));assert.throws(()=>P.solve(r,[NaN,0]));assert.throws(()=>P.thumb({},[1,2]));assert.throws(()=>P.solve(r,[1,2],{tolerance:0}));
});
