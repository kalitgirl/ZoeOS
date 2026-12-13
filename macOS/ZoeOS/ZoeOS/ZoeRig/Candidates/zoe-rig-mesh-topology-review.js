/* RC169: retain source grid topology and evaluate each destination vertex once.
 * Keep the canonical affine arithmetic and triangle drawing order unchanged. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigMeshTopologyReview=factory();})(globalThis,function(){
 'use strict';
 function create(limit=16){
  if(!Number.isInteger(limit)||limit<1||limit>128)throw Error('invalid_limit');
  const grids=new Map();let hits=0,misses=0,vertices=0,legacyVertices=0,triangles=0;
  function grid(w,h,n){
   if(!Number.isFinite(w)||!Number.isFinite(h)||w<=0||h<=0||!Number.isInteger(n)||n<1||n>64)throw Error('invalid_grid');
   const key=JSON.stringify([w,h,n]);if(grids.has(key)){hits++;const g=grids.get(key);grids.delete(key);grids.set(key,g);return g;}
   misses++;const points=[],indices=[];
   for(let j=0;j<=n;j++)for(let i=0;i<=n;i++)points.push(Object.freeze({x:i*w/n,y:j*h/n}));
   for(let j=0;j<n;j++)for(let i=0;i<n;i++){const a=j*(n+1)+i,b=a+1,c=a+n+1,d=c+1;indices.push(Object.freeze([a,b,d]),Object.freeze([a,d,c]));}
   const g=Object.freeze({points:Object.freeze(points),indices:Object.freeze(indices)});
   if(grids.size>=limit)grids.delete(grids.keys().next().value);grids.set(key,g);return g;
  }
  function evaluate(w,h,n,dst,draw){
   if(typeof dst!=='function'||typeof draw!=='function')throw Error('invalid_evaluator');
   const g=grid(w,h,n),mapped=g.points.map(dst);
   vertices+=mapped.length;legacyVertices+=6*n*n;triangles+=g.indices.length;
   for(const [a,b,c] of g.indices)draw(g.points[a],g.points[b],g.points[c],mapped[a],mapped[b],mapped[c]);
  }
  return Object.freeze({evaluate,status:()=>({hits,misses,vertices,legacyVertices,triangles,entries:grids.size,activationAllowed:false})});
 }
 return Object.freeze({create});
});
