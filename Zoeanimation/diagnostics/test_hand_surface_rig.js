'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),S=require('../../zoeos_ui/web/hand-surfaces'),R=require('../../zoeos_ui/web/hand-surface-rig');
function fixture(){
 let draft=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())draft=C.setJoint(draft,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 const {width,height}=C.SPRITES.left,rgba=new Uint8ClampedArray(width*height*4),ownership=S.seed(width,height,rgba),meshes={};
 for(const [i,part] of S.PARTS.entries()){
  const x=2+i*5,y=20;const idx=y*width+x;
  rgba.set([120,80,60,255],idx*4);ownership.labels[idx]=1<<i;
  meshes[part]={signs:Object.fromEntries(Object.keys(C.CHAINS).map(d=>[d,1])),
   vertices:[[x,y],[x+2,y],[x+2,y+2],[x,y+2]].map(position=>({position,weights:[{bone:part==='palm'?'palm':part+(part==='thumb'?'.MCP':'.MCP'),weight:1}]})),triangles:[[0,1,2],[0,2,3]]};
 }
 return {draft,ownership,rgba,meshes};
}
const build=f=>R.build(f.draft,f.ownership,f.rgba,f.meshes);
test('binds all six visible surfaces, preserving source pixels and neutral vertices',()=>{
 const f=fixture(),r=build(f),p=R.sample(r,R.pose('neutral'));
 assert.equal(r.renderReady,false);assert.equal(p.valid,true);
 for(const part of S.PARTS){assert.equal(r.parts[part].coverage.coveredFraction,1);assert.deepEqual(p.parts[part].vertices,f.meshes[part].vertices.map(v=>v.position));}
});
test('unresolved ownership or missing mesh blocks binding',()=>{let f=fixture();f.ownership.labels.fill(0);assert.throws(()=>build(f));f=fixture();delete f.meshes.thumb;assert.throws(()=>build(f));});
test('cross-digit weights rejected',()=>{const f=fixture();f.meshes.index.vertices[0].weights=[{bone:'middle.MCP',weight:1}];assert.throws(()=>build(f));});
test('inconsistent signs rejected',()=>{const f=fixture();f.meshes.thumb.signs.index=-1;assert.throws(()=>build(f));});
test('missing visible mesh coverage rejected',()=>{const f=fixture();for(const v of f.meshes.index.vertices)v.position[1]+=5;assert.throws(()=>build(f));});
test('grip and release transition endpoints and midpoint',()=>{
 assert.deepEqual(R.transition('neutral','grip',0),R.pose('neutral'));
 assert.deepEqual(R.transition('neutral','grip',.35),R.pose('grip'));
 assert.deepEqual(R.transition('grip','neutral',.35),R.pose('neutral'));
 assert.equal(R.transition('neutral','grip',.175).index[0],32.5);
});
test('point, pinch and grip stay within existing flexion bounds',()=>{
 const f=fixture(),r=build(f);for(const name of ['neutral','relaxed','point','wave','grip','pinch'])assert.equal(R.sample(r,R.pose(name)).valid,true);
});
test('invalid clocks and pose targets fail closed',()=>{assert.throws(()=>R.transition('grip','neutral',NaN));assert.throws(()=>R.transition('grip','neutral',0,0));assert.throws(()=>R.pose('fake'));const p=R.pose('neutral');p.thumb[0]=56;assert.throws(()=>R.blend(p,R.pose('grip'),.5));});
