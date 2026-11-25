/* Experimental layered hand binding and timed gesture targets; never production-ready. */
(function(root,factory){
 const node=typeof module==='object'&&module.exports;
 const api=factory(node?require('./hand-calibration'):root.ZoeHandCalibration,
  node?require('./hand-surfaces'):root.ZoeHandSurfaces,
  node?require('./hand-mesh'):root.ZoeHandMesh,
  node?require('./hand-mesh-preview'):root.ZoeHandMeshPreview,
  node?require('./hand-mesh-author'):root.ZoeHandMeshAuthor,
  node?require('./hand-articulation'):root.ZoeHandArticulation);
 if(node)module.exports=api;else root.ZoeHandSurfaceRig=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(C,S,M,P,T,A){
 'use strict';
 function build(draft,ownership,rgba,meshes){
  if(!C.validate(draft).landmarksComplete)throw Error('Incomplete landmarks');
  const size=C.SPRITES[draft.side];
  if(ownership?.width!==size.width||ownership?.height!==size.height)throw Error('Surface dimensions mismatch');
  if(!meshes||Object.keys(meshes).length!==S.PARTS.length||!S.PARTS.every(p=>Object.hasOwn(meshes,p)))throw Error('All six meshes required');
  const layers=S.separate(ownership,rgba),parts={};
  let total=0,signs=null;
  for(const part of S.PARTS){
   const mesh=meshes[part],rig=M.build(draft,mesh);
   if(!T.topology(mesh).manifold)throw Error('Invalid topology: '+part);
   total+=rig.triangles.length;
   if(rig.triangles.length>2000||total>6000)throw Error('Surface triangle budget exceeded');
   if(!signs)signs=Object.fromEntries(Object.keys(C.CHAINS).map(d=>[d,mesh.signs[d]]));
   else if(Object.keys(signs).some(d=>signs[d]!==mesh.signs[d]))throw Error('Inconsistent bend directions');
   for(const v of rig.vertices)for(const w of v.weights){
    if(w.bone!=='palm'&&(part==='palm'||!w.bone.startsWith(part+'.')))throw Error('Cross-digit skin influence: '+part);
   }
   const coverage=P.coverage(rig,size.width,size.height,layers[part]);
   if(coverage.missing||coverage.overlap||!coverage.opaque)throw Error('Incomplete or overlapping surface mesh: '+part);
   parts[part]={rig,rgba:layers[part],coverage};
  }
  return {schema:'zoe-layered-hand-draft-v1',side:draft.side,parts,renderReady:false};
 }
 function sample(rig,angles,options={}){
  const parts={},rejected=[];
  for(const part of S.PARTS){
   const result=M.deform(rig.parts[part].rig,angles,options);
   parts[part]=result;
   if(!result.valid)rejected.push(part);
  }
  return {parts,rejected,valid:rejected.length===0,renderReady:false};
 }
 const DIGITS=Object.freeze(Object.keys(C.CHAINS));
 function pose(name){
  if(!['neutral','relaxed','point','wave','grip','pinch'].includes(name))throw Error('Unknown hand pose');
  if(name==='neutral')return Object.fromEntries(DIGITS.map(d=>[d,d==='thumb'?[0,0]:[0,0,0]]));
  if(name==='grip')return {thumb:[32,45],index:[65,85,50],middle:[70,90,55],ring:[75,95,60],little:[78,95,65]};
  if(name==='pinch')return {thumb:[28,34],index:[32,48,24],middle:[22,35,18],ring:[25,40,20],little:[30,45,25]};
  const h=A.targets({gesture:name,pointSide:'right'}).right;
  return Object.fromEntries(DIGITS.map(d=>[d,[...h[d]]]));
 }
 function blend(a,b,u){
  if(!Number.isFinite(u)||u<0||u>1)throw Error('Invalid progress');
  for(const p of [a,b])if(!p||!DIGITS.every(d=>{
   const limits=A.LIMITS[d==='thumb'?'thumb':'finger'];
   return Array.isArray(p[d])&&p[d].length===limits.length&&p[d].every((v,i)=>Number.isFinite(v)&&v>=0&&v<=limits[i]);
  }))throw Error('Invalid pose');
  const t=u*u*(3-2*u);
  return Object.fromEntries(DIGITS.map(d=>[d,a[d].map((v,i)=>v+(b[d][i]-v)*t)]));
 }
 function transition(from,to,elapsed,duration=.35){
  if(!Number.isFinite(elapsed)||elapsed<0||!Number.isFinite(duration)||duration<.05||duration>5)throw Error('Invalid timing');
  return blend(pose(from),pose(to),Math.min(1,elapsed/duration));
 }
 return Object.freeze({build,sample,pose,blend,transition});
});
