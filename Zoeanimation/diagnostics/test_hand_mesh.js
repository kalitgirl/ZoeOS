'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),A=require('../../zoeos_ui/web/hand-articulation');
const M=require('../../zoeos_ui/web/hand-mesh');
function fixture(){
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 const signs=Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,1]));
 const mesh={signs,vertices:[[13,20],[15,20],[13,30]].map(position=>({position,weights:[{bone:'index.MCP',weight:1}]})),triangles:[[0,1,2]]};
 return {d,mesh};
}
const neutral=()=>Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]]));
test('unresolved landmarks cannot create a mesh',()=>{const {mesh}=fixture();assert.throws(()=>M.build(C.createDraft('left'),mesh));});
test('complete draft still requires explicit signed bone directions',()=>{const {d,mesh}=fixture();delete mesh.signs.index;assert.throws(()=>M.build(d,mesh));});
test('neutral deformation preserves authored geometry and UVs',()=>{const {d,mesh}=fixture(),r=M.build(d,mesh),p=M.deform(r,neutral());assert.deepEqual(p.vertices,mesh.vertices.map(v=>v.position));assert.equal(p.valid,true);assert.equal(r.renderReady,false);assert.equal(r.bones.length,16);assert.deepEqual(r.vertices[0].uv,[13/44,20/88]);});
test('rigid digit rotation preserves triangle and fixed bone distance',()=>{const {d,mesh}=fixture(),r=M.build(d,mesh),a=neutral();a.index=[90,0,0];const p=M.deform(r,a);assert.equal(p.valid,true);assert.ok(Math.abs(p.vertices[2][0]-3)<1e-8);assert.ok(Math.abs(p.vertices[2][1]-20)<1e-8);assert.ok(Math.abs(Math.hypot(p.vertices[2][0]-13,p.vertices[2][1]-20)-10)<1e-8);});
test('bad weight sums, unknown bones and degenerate triangles rejected',()=>{const {d,mesh}=fixture();mesh.vertices[0].weights[0].weight=.5;assert.throws(()=>M.build(d,mesh));mesh.vertices[0].weights=[{bone:'fake',weight:1}];assert.throws(()=>M.build(d,mesh));mesh.vertices[0].weights=[{bone:'palm',weight:1}];mesh.triangles=[[0,0,2]];assert.throws(()=>M.build(d,mesh));});
test('invalid flexion targets are rejected',()=>{const {d,mesh}=fixture(),r=M.build(d,mesh),a=neutral();a.index=[91,0,0];assert.throws(()=>M.deform(r,a));});
test('folded weighted triangle is flagged, not promoted to renderer',()=>{const {d,mesh}=fixture();mesh.vertices[0].weights=[{bone:'palm',weight:1}];mesh.vertices[1].weights=[{bone:'palm',weight:1}];const r=M.build(d,mesh),a=neutral();a.index=[90,0,0];const p=M.deform(r,a);assert.equal(p.valid,false);assert.deepEqual(p.rejected,[0]);assert.equal(p.renderReady,false);});
test('semantic pointing targets can drive the synthetic rig without altering source',()=>{const {d,mesh}=fixture(),r=M.build(d,mesh),before=JSON.stringify(r);M.deform(r,A.targets({gesture:'point',pointSide:'left'}).left);assert.equal(JSON.stringify(r),before);});
