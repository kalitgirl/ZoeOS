'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const C=require('../../zoeos_ui/web/hand-calibration'),M=require('../../zoeos_ui/web/hand-mesh'),A=require('../../zoeos_ui/web/arm-finger-ik');
function fixture(side,sign){
 let d=C.createDraft(side);
 for(const [i,key] of C.JOINTS.entries())d=C.setJoint(d,key,[8+Math.floor(i/4)*5,20+i%4*10]);
 return M.build(d,{signs:Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,sign])),vertices:[[13,20],[15,20],[13,30]].map(position=>({position,weights:[{bone:'index.MCP',weight:1}]})),triangles:[[0,1,2]]});
}
const neutral=()=>Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]]));
test('neutral arm and sprite landmarks share canonical coordinates on both sides',()=>{
 for(const side of ['left','right']){const r=fixture(side,1),g=A.geometry(r),p=A.forward(g,[0,0,0,0,0,0]);assert.deepEqual(p,g.rest);assert.deepEqual(p[2],[C.SPRITES[side].x+C.SPRITES[side].wrist[0],C.SPRITES[side].y+C.SPRITES[side].wrist[1]]);}
});
test('reachable full-chain targets converge on both sides',()=>{
 for(const side of ['left','right']){const sign=side==='left'?1:-1,r=fixture(side,sign),g=A.geometry(r);
 for(const a of [[0,0,0,0,0,0],[sign*30,sign*20,10,25,45,20],[sign*50,-sign*20,-10,60,70,40]]){
 const target=A.forward(g,a)[6],p=A.solve(r,target);assert.equal(p.status,'within_tolerance');assert.ok(p.error<=.5);assert.ok(p.evaluations<=1500);}
 }
});
test('hand transform agrees with deformed local fingertip',()=>{
 const r=fixture('right',-1),g=A.geometry(r),target=A.forward(g,[-35,25,12,40,20,10])[6],p=A.solve(r,target),a=neutral();a.index=p.finger;
 const tip=M.deform(r,a).chains.index[3],t=p.handTransform,x=tip[0]-t.restOrigin[0],y=tip[1]-t.restOrigin[1];
 assert.ok(Math.hypot(t.origin[0]+x*Math.cos(t.rotation)-y*Math.sin(t.rotation)-p.chain[6][0],t.origin[1]+x*Math.sin(t.rotation)+y*Math.cos(t.rotation)-p.chain[6][1])<1e-8);
});
test('unreachable targets preserve all six segment lengths',()=>{
 const r=fixture('left',1),g=A.geometry(r),p=A.solve(r,[1000,1000]);assert.equal(p.status,'outside_length_bound');
 for(let i=1;i<7;i++){const len=c=>Math.hypot(c[i][0]-c[i-1][0],c[i][1]-c[i-1][1]);assert.ok(Math.abs(len(p.chain)-len(g.rest))<1e-8);}
 assert.equal(p.renderReady,false);assert.equal(p.physicalContactVerified,false);
});
test('bounded deterministic solve and no source mutation',()=>{
 const r=fixture('left',1),before=JSON.stringify(r),p=A.solve(r,[100,450]),g=A.geometry(r);assert.deepEqual(p,A.solve(r,[100,450]));assert.equal(JSON.stringify(r),before);
 p.angles.forEach((v,i)=>assert.ok(v>=g.lo[i]&&v<=g.hi[i]));
});
test('invalid target, wrong shoulder sign and misaligned wrist rejected',()=>{
 const r=fixture('left',1);assert.throws(()=>A.solve(r,[NaN,0]));assert.throws(()=>A.solve(r,[0,0],{initial:[-1,0,0,0,0,0]}));r.bones[0].pivot[0]++;assert.throws(()=>A.geometry(r));
});
