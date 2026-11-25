'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),M=require('../../zoeos_ui/web/hand-mesh'),D=require('../../zoeos_ui/web/hand-contact');
function fixture(){
 let d=C.createDraft('left');
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 const mesh={signs:Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,1])),vertices:[[8,20],[10,20],[8,30]].map(position=>({position,weights:[{bone:'thumb.CMC',weight:1}]})),triangles:[[0,1,2]]};
 return {d,rig:M.build(d,mesh)};
}
const neutral=()=>Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]]));
test('neutral fingertip chains match calibration',()=>{const {d,rig}=fixture(),p=M.deform(rig,neutral());for(const [digit,chain] of Object.entries(C.CHAINS))assert.deepEqual(p.chains[digit],chain.map(j=>d.joints[digit+'.'+j]));});
test('thumb sweep rotates only thumb and retains segment lengths',()=>{const {rig}=fixture(),a=M.deform(rig,neutral()),b=M.deform(rig,neutral(),{thumbSweep:30});assert.notDeepEqual(a.chains.thumb,b.chains.thumb);assert.deepEqual(a.chains.index,b.chains.index);for(let i=1;i<4;i++){const len=p=>Math.hypot(p[i][0]-p[i-1][0],p[i][1]-p[i-1][1]);assert.ok(Math.abs(len(a.chains.thumb)-len(b.chains.thumb))<1e-8);}});
test('sweep outside provisional limits rejected',()=>{const {rig}=fixture();assert.throws(()=>M.deform(rig,neutral(),{thumbSweep:31}));assert.throws(()=>M.deform(rig,neutral(),{thumbSweep:NaN}));});
test('segment crossings and separated parallel segments',()=>{assert.equal(D.segmentDistance([0,0],[4,4],[0,4],[4,0]),0);assert.equal(D.segmentDistance([0,0],[4,0],[0,2],[4,2]),2);assert.equal(D.segmentDistance([0,0],[4,0],[2,0],[5,0]),0);});
test('reports target and pinch distance without claiming contact',()=>{const {rig}=fixture(),p=M.deform(rig,neutral()),r=D.audit(p.chains,{target:p.chains.index[3]});assert.equal(r.targetDistance,0);assert.equal(r.targetNear,true);assert.equal(r.pinchDistance,5);assert.equal(r.pinchNear,false);assert.equal(r.physicalContactVerified,false);});
test('distal crossings flagged as projected proximity',()=>{const {rig}=fixture(),p=M.deform(rig,neutral());p.chains.thumb=[[0,0],[0,1],[4,5],[5,6]];p.chains.index=[[4,0],[4,1],[0,5],[-1,6]];const r=D.audit(p.chains,{clearance:0});assert.ok(r.nearPairs.some(v=>v.digits.join(',')==='thumb,index'&&v.distance===0));});
test('invalid chain and tolerance rejected',()=>{const {rig}=fixture(),p=M.deform(rig,neutral());assert.throws(()=>D.audit({},{}));assert.throws(()=>D.audit(p.chains,{tipTolerance:-1}));});
