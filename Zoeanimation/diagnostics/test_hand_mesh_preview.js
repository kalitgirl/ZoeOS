'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const P=require('../../zoeos_ui/web/hand-mesh-preview');
const tri=[[0,0],[2,0],[0,2]];
const mesh=(positions,triangles)=>({vertices:positions.map(position=>({position})),triangles});
const opaque=(w,h)=>new Uint8Array(w*h*4).fill(255);
test('neutral affine identity',()=>assert.deepEqual(P.affine(tri,tri),[1,0,0,1,0,0]));
test('affine maps every triangle vertex',()=>{
 const dst=[[3,4],[3,8],[-1,4]],m=P.affine(tri,dst);
 for(let i=0;i<3;i++){const [x,y]=tri[i];assert.deepEqual([m[0]*x+m[2]*y+m[4],m[1]*x+m[3]*y+m[5]],dst[i]);}
});
test('degenerate source or destination rejected',()=>{assert.throws(()=>P.affine(tri,[[0,0],[0,0],[1,1]]));assert.throws(()=>P.affine([[0,0],[1,1],[2,2]],tri));});
test('shared triangle edge covers all pixels without interior overlap',()=>{
 const r=mesh([[0,0],[2,0],[2,2],[0,2]],[[0,1,2],[0,2,3]]);
 assert.deepEqual(P.coverage(r,2,2,opaque(2,2)),{opaque:4,missing:0,overlap:0,coveredFraction:1});
});
test('missing opaque pixels and duplicate interior coverage reported',()=>{
 const r=mesh([[0,0],[3,0],[0,3]],[[0,1,2],[0,1,2]]);
 const c=P.coverage(r,4,4,opaque(4,4));assert.ok(c.missing>0);assert.ok(c.overlap>0);
});
test('transparent pixels excluded from coverage',()=>{
 const r=mesh(tri,[[0,1,2]]),a=opaque(2,2);a[15]=0;
 assert.deepEqual(P.coverage(r,2,2,a),{opaque:3,missing:0,overlap:0,coveredFraction:1});
});
test('invalid pose refuses drawing',()=>assert.equal(P.draw(null,null,{vertices:[],triangles:[]},{valid:false,vertices:[]}),false));
test('canvas draw uses one balanced clip and transform per triangle',()=>{
 const calls=[],ctx=Object.fromEntries(['save','beginPath','moveTo','lineTo','closePath','clip','transform','drawImage','restore'].map(k=>[k,(...v)=>calls.push(k)]));
 assert.equal(P.draw(ctx,{},mesh(tri,[[0,1,2]]),{valid:true,vertices:tri}),true);
 assert.equal(calls.join(','),'save,beginPath,moveTo,lineTo,lineTo,closePath,clip,transform,drawImage,restore');
});
