'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const A=require('../../zoeos_ui/web/hand-mesh-author');
const opaque=(w,h)=>new Uint8Array(w*h*4).fill(255);
test('fully opaque canonical dimensions remain within preview budget',()=>{const m=A.seed(44,88,opaque(44,88));assert.equal(m.triangles.length,1936);assert.equal(m.vertices.length,1035);assert.equal(A.report(m).unassigned,1035);});
test('transparent cells omitted, partial cells preserved',()=>{const p=new Uint8Array(3*3*4);p[(2*3+2)*4+3]=1;const m=A.seed(3,3,p);assert.equal(m.triangles.length,2);assert.deepEqual(m.vertices.map(v=>v.position),[[2,2],[3,2],[3,3],[2,3]]);});
test('shared edges share vertex indices',()=>{const m=A.seed(4,2,opaque(4,2));assert.equal(m.vertices.length,6);assert.equal(m.triangles.length,4);});
test('every source alpha pixel is in a retained cell',()=>{const w=39,h=86,p=new Uint8Array(w*h*4);for(let i=0;i<w*h;i++)if(i%7===0)p[i*4+3]=127;const m=A.seed(w,h,p);const cells=new Set(m.triangles.filter((_,i)=>i%2===0).map(t=>m.vertices[t[0]].position.join(',')));for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(p[(y*w+x)*4+3])assert.ok(cells.has([x-x%2,y-y%2].join(',')));});
test('explicit blend is normalized, no arbitrary bone accepted',()=>{assert.deepEqual(A.weights('palm','index.MCP',.25),[{bone:'palm',weight:.75},{bone:'index.MCP',weight:.25}]);assert.throws(()=>A.weights('unknown'));assert.throws(()=>A.weights('palm','palm',.5));});
test('brush changes only nearby vertices and supports erasing',()=>{const m=A.seed(4,2,opaque(4,2)),w=A.weights('index.MCP');const r=A.paint(m,0,0,.5,w);assert.equal(r.changed,1);assert.equal(A.report(r.mesh).unassigned,5);assert.equal(A.report(m).unassigned,6);assert.equal(A.report(A.paint(r.mesh,0,0,.5,[]).mesh).unassigned,6);});
test('invalid alpha geometry and brush rejected',()=>{assert.throws(()=>A.seed(2,2,new Uint8Array(16)));assert.throws(()=>A.seed(45,88,opaque(45,88)));const m=A.seed(2,2,opaque(2,2));assert.throws(()=>A.paint(m,0,0,1,[{bone:'palm',weight:0.5}]));assert.throws(()=>A.paint(m,0,0,NaN,[]));});

test('topology audit accepts a two-triangle quad with a shared edge',()=>{
 const m={vertices:[[0,0],[2,0],[2,2],[0,2]].map(position=>({position,weights:[]})),triangles:[[0,1,2],[0,2,3]]};
 const r=A.topology(m);assert.equal(r.manifold,true);assert.equal(r.components,1);assert.equal(r.boundaryEdges,4);assert.equal(r.nonManifoldEdges,0);assert.equal(r.orientationConflicts,0);
});
test('topology audit flags shared edges with equal winding',()=>{
 const m={vertices:[[0,0],[2,0],[2,2],[0,2]].map(position=>({position,weights:[]})),triangles:[[0,1,2],[0,3,2]]};
 const r=A.topology(m);assert.equal(r.orientationConflicts,1);assert.equal(r.manifold,false);
});
test('topology audit flags non-manifold edges and duplicate faces',()=>{
 const vertices=[[0,0],[2,0],[0,2],[0,-2],[1,1]].map(position=>({position,weights:[]}));
 const r=A.topology({vertices,triangles:[[0,1,2],[1,0,3],[0,1,4],[0,1,2]]});
 assert.equal(r.nonManifoldEdges,1);assert.equal(r.duplicates,1);assert.equal(r.manifold,false);
});
test('topology audit reports disconnected islands and unreferenced vertices',()=>{
 const vertices=[[0,0],[1,0],[0,1],[4,0],[5,0],[4,1],[8,8]].map(position=>({position,weights:[]}));
 const r=A.topology({vertices,triangles:[[0,1,2],[3,4,5]]});assert.equal(r.components,2);assert.equal(r.unreferencedVertices,1);assert.equal(r.manifold,false);
});
test('topology audit rejects invalid indices and reports degenerate faces',()=>{
 const vertices=[[0,0],[1,1],[2,2]].map(position=>({position,weights:[]}));
 assert.throws(()=>A.topology({vertices,triangles:[[0,1,3]]}));
 const r=A.topology({vertices,triangles:[[0,1,2]]});assert.equal(r.degenerate,1);assert.equal(r.manifold,false);
});
