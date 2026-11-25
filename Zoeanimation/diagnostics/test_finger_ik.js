'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),M=require('../../zoeos_ui/web/hand-mesh'),I=require('../../zoeos_ui/web/finger-ik');
function fixture(sign=1){
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 const mesh={signs:Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,sign])),vertices:[[13,20],[15,20],[13,30]].map(position=>({position,weights:[{bone:'index.MCP',weight:1}]})),triangles:[[0,1,2]]};
 return M.build(d,mesh);
}
const neutral=()=>Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]]));
test('forward chain matches mesh deformation for both bend signs',()=>{
 for(const sign of [-1,1]){const r=fixture(sign),a=neutral();a.index=[30,50,20];const p=M.deform(r,a),q=I.forward(I.geometry(r,'index'),a.index);q.forEach((v,i)=>assert.ok(Math.hypot(v[0]-p.chains.index[i][0],v[1]-p.chains.index[i][1])<1e-8));}
});
test('reachable targets solved for both bend signs',()=>{
 for(const sign of [-1,1]){const r=fixture(sign),g=I.geometry(r,'index');for(const a of [[0,0,0],[25,45,20],[60,70,40]]){const target=I.forward(g,a)[3],p=I.solve(r,'index',target);assert.equal(p.status,'within_tolerance');assert.ok(p.error<=.5);assert.ok(p.evaluations<=1000);}}
});
test('outside length bound reports failure without stretching',()=>{
 const r=fixture(),p=I.solve(r,'index',[100,100]);assert.equal(p.status,'outside_length_bound');assert.ok(p.error>0);for(let i=1;i<4;i++)assert.ok(Math.abs(Math.hypot(p.chain[i][0]-p.chain[i-1][0],p.chain[i][1]-p.chain[i-1][1])-10)<1e-8);assert.equal(p.physicalContactVerified,false);
});
test('joint angles bounded, deterministic, and inputs unchanged',()=>{
 const r=fixture(),before=JSON.stringify(r),initial=[10,20,30],p=I.solve(r,'index',[25,30],{initial});assert.deepEqual(p,I.solve(r,'index',[25,30],{initial}));assert.deepEqual(initial,[10,20,30]);assert.equal(JSON.stringify(r),before);p.angles.forEach((v,i)=>assert.ok(v>=0&&v<=[90,110,90][i]));assert.equal(p.renderReady,false);
});
test('invalid inputs and unsupported thumb solver rejected',()=>{
 const r=fixture();assert.throws(()=>I.solve(r,'thumb',[1,2]));assert.throws(()=>I.solve(r,'index',[NaN,2]));assert.throws(()=>I.solve(r,'index',[1,2],{initial:[91,0,0]}));assert.throws(()=>I.solve(r,'index',[1,2],{tolerance:0}));
});
test('target inside length bound but opposite flexion is not falsely reached',()=>{
 const r=fixture(),p=I.solve(r,'index',[23,45],{tolerance:.1});assert.equal(p.status,'not_converged');assert.ok(p.error>.1);
});
