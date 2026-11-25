/* Experimental hand mesh skinning. Author-supplied landmarks and weights only. */
(function(root,factory){
 const api=factory(typeof module==='object'&&module.exports?require('./hand-calibration'):root.ZoeHandCalibration,
                   typeof module==='object'&&module.exports?require('./hand-articulation'):root.ZoeHandArticulation);
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandMesh=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(C,A){
 'use strict';
 const area=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
 const rotate=(x,y,a)=>[x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)];
 const copy=p=>[...p];
 function build(draft,mesh){
  if(!C.validate(draft).landmarksComplete)throw Error('Unresolved or degenerate landmarks');
  if(!mesh||!mesh.signs||!Array.isArray(mesh.vertices)||mesh.vertices.length<3||mesh.vertices.length>10000||
     !Array.isArray(mesh.triangles)||!mesh.triangles.length||mesh.triangles.length>20000)throw Error('Invalid mesh');
  const s=C.SPRITES[draft.side],bones=[{id:'palm',parent:null,pivot:copy(draft.wrist),digit:null,index:-1,sign:0}];
  for(const [digit,chain] of Object.entries(C.CHAINS)){
   const sign=mesh.signs[digit];
   if(sign!==1&&sign!==-1)throw Error('Explicit bend direction required: '+digit);
   let parent='palm';
   for(let i=0;i<chain.length-1;i++){
    const id=digit+'.'+chain[i];
    bones.push({id,parent,pivot:copy(draft.joints[id]),digit,index:digit==='thumb'?i-1:i,sign});
    parent=id;
   }
  }
  const ids=new Set(bones.map(b=>b.id));
  const vertices=mesh.vertices.map(v=>{
   if(!v||!Array.isArray(v.position)||v.position.length!==2||!v.position.every(Number.isFinite)||
      v.position[0]<0||v.position[0]>s.width||v.position[1]<0||v.position[1]>s.height||
      !Array.isArray(v.weights)||!v.weights.length||v.weights.length>4)throw Error('Invalid vertex');
   const seen=new Set();let total=0;
   const weights=v.weights.map(w=>{
    if(!w||!ids.has(w.bone)||seen.has(w.bone)||!Number.isFinite(w.weight)||w.weight<=0||w.weight>1)throw Error('Invalid skin weight');
    seen.add(w.bone);total+=w.weight;return {bone:w.bone,weight:w.weight};
   });
   if(Math.abs(total-1)>1e-6)throw Error('Weights must sum to one');
   return {position:copy(v.position),uv:[v.position[0]/s.width,v.position[1]/s.height],weights};
  });
  const used=new Set();
  const triangles=mesh.triangles.map(t=>{
   if(!Array.isArray(t)||t.length!==3||!t.every(i=>Number.isInteger(i)&&i>=0&&i<vertices.length)||new Set(t).size!==3)throw Error('Invalid triangle');
   const key=[...t].sort((a,b)=>a-b).join(',');
   if(used.has(key)||Math.abs(area(...t.map(i=>vertices[i].position)))<1e-6)throw Error('Duplicate or degenerate triangle');
   used.add(key);return copy(t);
  });
  // Detach all author data; do not accept a caller-supplied renderReady flag.
  return {schema:'zoe-hand-mesh-draft-v1',side:draft.side,bones,vertices,triangles,
   restTips:Object.fromEntries(Object.keys(C.CHAINS).map(d=>[d,copy(draft.joints[d+'.tip'])])),renderReady:false};
 }
 function deform(rig,angles,{thumbSweep=0}={}){
  // Explicit signed screen-plane CMC rotation; not anatomical 3D opposition.
  if(!Number.isFinite(thumbSweep)||Math.abs(thumbSweep)>30)throw Error('Invalid thumb sweep');
  if(!angles||!Object.keys(C.CHAINS).every(d=>{
   const a=angles[d],limits=A.LIMITS[d==='thumb'?'thumb':'finger'];
   return Array.isArray(a)&&a.length===limits.length&&a.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=limits[i]);
  }))throw Error('Invalid flexion targets');
  const transforms=new Map();
  function apply(b,p){
   const q=rotate(p[0]-b.rest[0],p[1]-b.rest[1],b.angle);
   return [b.world[0]+q[0],b.world[1]+q[1]];
  }
  for(const b of rig.bones){
   const parent=transforms.get(b.parent);
   const world=parent?apply(parent,b.pivot):copy(b.pivot);
   const delta=(b.id==='thumb.CMC'?thumbSweep:b.index<0?0:b.sign*angles[b.digit][b.index])*Math.PI/180;
   transforms.set(b.id,{rest:b.pivot,world,angle:(parent?.angle||0)+delta});
  }
  const vertices=rig.vertices.map(v=>{
   const p=[0,0];for(const w of v.weights){
    const q=apply(transforms.get(w.bone),v.position);p[0]+=q[0]*w.weight;p[1]+=q[1]*w.weight;
   }return p;
  });
  const rejected=[];
  for(const [i,t] of rig.triangles.entries()){
   const before=area(...t.map(j=>rig.vertices[j].position)),after=area(...t.map(j=>vertices[j]));
   if(!Number.isFinite(after)||after/before<.05)rejected.push(i);
  }
  const chains={};
  if(rig.restTips)for(const [digit,chain] of Object.entries(C.CHAINS)){
   const ids=chain.slice(0,-1).map(k=>digit+'.'+k);
   chains[digit]=ids.map(id=>copy(transforms.get(id).world));
   chains[digit].push(apply(transforms.get(ids[ids.length-1]),rig.restTips[digit]));
  }
  return {vertices,chains,rejected,valid:rejected.length===0,renderReady:false};
 }
 return Object.freeze({build,deform});
});
