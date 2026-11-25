/* Alpha-aware topology and explicit vertex-weight authoring. No inferred finger anatomy. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandMeshAuthor=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const digits=['thumb','index','middle','ring','little'];
 const BONES=Object.freeze(['palm',...digits.flatMap(d=>(d==='thumb'?['CMC','MCP','IP']:['MCP','PIP','DIP']).map(j=>d+'.'+j))]);
 function seed(width,height,rgba){
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>44||height>88||!rgba||rgba.length!==width*height*4)throw Error('Invalid canonical sprite dimensions');
  const vertices=[],triangles=[],indices=new Map();
  function vertex(x,y){const key=x+','+y;if(!indices.has(key)){indices.set(key,vertices.length);vertices.push({position:[x,y],weights:[]});}return indices.get(key);}
  for(let y=0;y<height;y+=2)for(let x=0;x<width;x+=2){
   const r=Math.min(width,x+2),b=Math.min(height,y+2);let painted=false;
   for(let yy=y;yy<b;yy++)for(let xx=x;xx<r;xx++)if(rgba[(yy*width+xx)*4+3]>0)painted=true;
   if(!painted)continue;
   const a=vertex(x,y),c=vertex(r,y),d=vertex(r,b),e=vertex(x,b);
   triangles.push([a,c,d],[a,d,e]);
  }
  if(!triangles.length)throw Error('Empty sprite');
  return {signs:Object.fromEntries(digits.map(d=>[d,null])),vertices,triangles};
 }
 function weights(primary,secondary=null,mix=0){
  if(!BONES.includes(primary)||!Number.isFinite(mix)||mix<0||mix>1||(secondary!==null&&(!BONES.includes(secondary)||secondary===primary))||(!secondary&&mix!==0))throw Error('Invalid influences');
  if(!secondary||mix===0)return [{bone:primary,weight:1}];
  if(mix===1)return [{bone:secondary,weight:1}];
  return [{bone:primary,weight:1-mix},{bone:secondary,weight:mix}];
 }
 function paint(mesh,x,y,radius,influences){
  if(![x,y,radius].every(Number.isFinite)||radius<=0||radius>128||!Array.isArray(influences)||influences.length>2)throw Error('Invalid brush');
  if(influences.length){const w=influences;const expected=weights(w[0].bone,w[1]?.bone??null,w[1]?.weight??0);if(w.length!==expected.length||w.some((v,i)=>v.bone!==expected[i].bone||Math.abs(v.weight-expected[i].weight)>1e-6||!Number.isFinite(v.weight)))throw Error('Invalid brush weights');}
  let changed=0;
  const vertices=mesh.vertices.map(v=>{if(Math.hypot(v.position[0]-x,v.position[1]-y)>radius)return v;changed++;return {...v,weights:influences.map(w=>({...w}))};});
  return {mesh:{...mesh,vertices},changed};
 }
 function topology(mesh){
  if(!mesh||!Array.isArray(mesh.vertices)||!Array.isArray(mesh.triangles)||mesh.vertices.length>10000||mesh.triangles.length>20000)throw Error('Invalid topology');
  const edges=new Map(),parents=mesh.vertices.map((_,i)=>i),used=new Set(),seen=new Set();
  const find=x=>{while(parents[x]!==x){parents[x]=parents[parents[x]];x=parents[x];}return x;};
  const join=(a,b)=>{a=find(a);b=find(b);if(a!==b)parents[b]=a;};
  let degenerate=0,duplicates=0;
  for(const t of mesh.triangles){
   if(!Array.isArray(t)||t.length!==3||!t.every(i=>Number.isInteger(i)&&i>=0&&i<mesh.vertices.length)||new Set(t).size!==3)throw Error('Invalid triangle indices');
   const key=[...t].sort((a,b)=>a-b).join(',');
   if(seen.has(key)){duplicates++;continue;}seen.add(key);
   const p=t.map(i=>mesh.vertices[i].position);
   if(!p.every(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite))||Math.abs((p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0]))<1e-6){degenerate++;continue;}
   t.forEach(i=>used.add(i));join(t[0],t[1]);join(t[1],t[2]);
   for(let i=0;i<3;i++){
    const a=t[i],b=t[(i+1)%3],key=a<b?a+','+b:b+','+a,dir=a<b?1:-1;
    if(!edges.has(key))edges.set(key,[]);
    edges.get(key).push(dir);
   }
  }
  let nonManifoldEdges=0,orientationConflicts=0,boundaryEdges=0;
  for(const dirs of edges.values()){
   if(dirs.length===1)boundaryEdges++;
   if(dirs.length>2)nonManifoldEdges++;
   if(dirs.length===2&&dirs[0]===dirs[1])orientationConflicts++;
  }
  const roots=new Set([...used].map(find));
  return {components:roots.size,boundaryEdges,nonManifoldEdges,orientationConflicts,degenerate,duplicates,unreferencedVertices:mesh.vertices.length-used.size,
   manifold:nonManifoldEdges===0&&orientationConflicts===0&&degenerate===0&&duplicates===0&&used.size===mesh.vertices.length};
 }
 function report(mesh){return {vertices:mesh.vertices.length,triangles:mesh.triangles.length,unassigned:mesh.vertices.filter(v=>!v.weights.length).length,missingSigns:digits.filter(d=>mesh.signs[d]!==1&&mesh.signs[d]!==-1)};}
 return Object.freeze({BONES,seed,weights,paint,report,topology});
});
