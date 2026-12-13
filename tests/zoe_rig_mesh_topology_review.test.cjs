'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-mesh-topology-review.js');
test('source topology and affine input order are identical to the canonical nested loop',()=>{
 const c=api.create(),dst=p=>({x:p.x+Math.sin(p.y)*.3,y:p.y+p.x*.17});
 for(const [w,h,n] of [[136,147,6],[219,271,8],[103,201,12],[136,147,6]]){
  const expected=[],actual=[],src=(i,j)=>({x:i*w/n,y:j*h/n});
  const tri=(a,b,c)=>expected.push([a,b,c,dst(a),dst(b),dst(c)]);
  for(let j=0;j<n;j++)for(let i=0;i<n;i++){const a=src(i,j),b=src(i+1,j),c=src(i,j+1),d=src(i+1,j+1);tri(a,b,d);tri(a,d,c);}
  c.evaluate(w,h,n,dst,(...x)=>actual.push(x));assert.deepEqual(actual,expected);
 }
 assert.equal(c.status().hits,1);assert.equal(c.status().misses,3);
 assert.ok(c.status().vertices<c.status().legacyVertices);
 assert.equal(c.status().activationAllowed,false);
});
test('cache remains bounded and invalid inputs fail before evaluation',()=>{
 const c=api.create(2),noop=()=>{};
 for(const n of [1,2,3,1])c.evaluate(10,12,n,p=>p,noop);
 assert.equal(c.status().entries,2);assert.equal(c.status().misses,4);
 assert.throws(()=>c.evaluate(10,12,0,p=>p,noop),/invalid_grid/);
 assert.throws(()=>c.evaluate(NaN,12,2,p=>p,noop),/invalid_grid/);
 assert.throws(()=>c.evaluate(10,12,2,null,noop),/invalid_evaluator/);
});
