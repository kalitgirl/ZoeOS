/* Local-only vertex authoring; generated topology is not anatomical segmentation. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,A=window.ZoeHandMeshAuthor,M=window.ZoeHandMesh;
 const by=id=>document.getElementById(id),canvas=by('mesh'),ctx=canvas.getContext('2d'),side=by('side'),status=by('status');
 const images={},seeds={},drafts={},meshes={},signControls={},z=8;
 let ready=false,generation=0;
 function option(select,value,label=value){const o=document.createElement('option');o.value=value;o.textContent=label;select.append(o);}
 for(const b of A.BONES){option(by('primary'),b);option(by('secondary'),b);}
 for(const digit of Object.keys(C.CHAINS)){
  const l=document.createElement('label'),s=document.createElement('select');l.textContent=digit+' bend direction ';
  for(const [v,t] of [['','Unresolved'],['1','Positive'],['-1','Negative']])option(s,v,t);
  l.append(s);by('signs').append(l);signControls[digit]=s;
  s.addEventListener('change',()=>{meshes[side.value].signs[digit]=s.value?Number(s.value):null;refresh();});
 }
 function refresh(message=''){
  if(!ready)return;
  const k=side.value,s=C.SPRITES[k],m=meshes[k],d=drafts[k],r=A.report(m),cal=C.validate(d),topo=A.topology(m);
  canvas.width=s.width*z;canvas.height=s.height*z;ctx.imageSmoothingEnabled=false;ctx.drawImage(images[k],0,0,canvas.width,canvas.height);
  ctx.strokeStyle='#b6a3d470';ctx.lineWidth=.65;ctx.beginPath();
  for(const t of m.triangles){const [a,b,c]=t.map(i=>m.vertices[i].position);ctx.moveTo(a[0]*z,a[1]*z);ctx.lineTo(b[0]*z,b[1]*z);ctx.lineTo(c[0]*z,c[1]*z);ctx.closePath();}ctx.stroke();
  for(const v of m.vertices){ctx.fillStyle=v.weights.some(w=>w.bone===by('primary').value)?'#f8a8ef':!v.weights.length?'#ffc16d':v.weights.length===1?'#66dfff':'#78ed9b';ctx.fillRect(v.position[0]*z-1.5,v.position[1]*z-1.5,3,3);}
  for(const [digit,control] of Object.entries(signControls))control.value=m.signs[digit]===null?'':String(m.signs[digit]);
  let exportable=false;
  if(cal.landmarksComplete&&!r.unassigned&&!r.missingSigns.length&&topo.manifold){try{M.build(d,m);exportable=true;}catch(e){message=e.message;}}else if(!topo.manifold)message='Topology audit failed; repair edge winding, non-manifold or unused vertices.';
  by('package').disabled=!exportable;
  status.textContent='Vertices: '+r.vertices+' | Triangles: '+r.triangles+'\nUnassigned: '+r.unassigned+' | Missing bend signs: '+r.missingSigns.length+
   '\nUnresolved/hidden landmarks: '+(cal.unresolved.length+cal.hidden.length)+' | Degenerate joints: '+cal.degenerate.length+
   '\nTopology: '+(topo.manifold?'manifold':'REVIEW')+' | Components: '+topo.components+' | Boundary edges: '+topo.boundaryEdges+
   '\nNon-manifold: '+topo.nonManifoldEdges+' | Winding conflicts: '+topo.orientationConflicts+' | Unused vertices: '+topo.unreferencedVertices+
   '\nPreview package: '+(exportable?'exportable (draft only)':'incomplete')+' | Production ready: No'+(message?'\n'+message:'');
 }
 function paint(e){
  if(!ready)return;
  const rect=canvas.getBoundingClientRect(),s=C.SPRITES[side.value],k=side.value;
  if(!rect.width||!rect.height)return;
  const x=(e.clientX-rect.left)*s.width/rect.width,y=(e.clientY-rect.top)*s.height/rect.height;
  if(x<0||x>s.width||y<0||y>s.height)return;
  try{const second=by('secondary').value||null,blend=second?Number(by('mix').value):0;
   const w=by('erase').checked?[]:A.weights(by('primary').value,second,blend);
   meshes[k]=A.paint(meshes[k],x,y,Number(by('radius').value),w).mesh;refresh();
  }catch(err){refresh(err.message);}
 }
 canvas.addEventListener('pointerdown',e=>{if(e.button!==0)return;canvas.setPointerCapture(e.pointerId);paint(e);});
 canvas.addEventListener('pointermove',e=>{if(canvas.hasPointerCapture(e.pointerId))paint(e);});
 side.addEventListener('change',()=>refresh());by('primary').addEventListener('change',()=>refresh());
 by('mix').addEventListener('input',()=>by('mixValue').textContent=by('mix').value);
 function validateSaved(k,m){
  const original=seeds[k];
  if(!m||JSON.stringify(m.triangles)!==JSON.stringify(original.triangles)||!Array.isArray(m.vertices)||m.vertices.length!==original.vertices.length||!m.signs)throw Error('Saved topology does not match verified sprite');
  const signs={};
  for(const d of Object.keys(C.CHAINS)){if(![null,1,-1].includes(m.signs[d]))throw Error('Invalid bend sign');signs[d]=m.signs[d];}
  const vertices=m.vertices.map((v,i)=>{
   if(JSON.stringify(v?.position)!==JSON.stringify(original.vertices[i].position)||!Array.isArray(v.weights)||v.weights.length>2)throw Error('Invalid saved vertex');
   const w=v.weights;if(!w.length)return {position:[...v.position],weights:[]};
   const normal=A.weights(w[0].bone,w[1]?.bone??null,w[1]?.weight??0);
   if(w.length!==normal.length||w.some((x,j)=>x.bone!==normal[j].bone||!Number.isFinite(x.weight)||Math.abs(x.weight-normal[j].weight)>1e-6))throw Error('Invalid saved weights');
   return {position:[...v.position],weights:normal};
  });
  return {signs,vertices,triangles:original.triangles};
 }
 by('import').addEventListener('change',async()=>{
  const n=++generation,f=by('import').files[0],k=side.value;if(!f)return;
  try{
   if(f.size>2*1024*1024)throw Error('File exceeds 2 MiB');
   const data=JSON.parse(await f.text());if(n!==generation)return;
   if(data.schema==='zoe-hand-calibration-pair-v1'){
    for(const s of ['left','right']){C.validate(data.hands[s]);if(data.hands[s].side!==s)throw Error('Side mismatch');}
    for(const s of ['left','right'])drafts[s]=data.hands[s];
   }else if(data.schema==='zoe-hand-landmarks-v1'){
    C.validate(data);drafts[data.side]=data;side.value=data.side;
   }else if(data.schema==='zoe-hand-weight-draft-v1'){
    C.validate(data.draft);const s=data.draft.side,m=validateSaved(s,data.mesh);drafts[s]=data.draft;meshes[s]=m;side.value=s;
   }else throw Error('Unsupported draft schema');
   refresh('Draft imported.');
  }catch(err){if(n===generation)refresh('Import rejected: '+err.message);}
 });
 function save(complete){
  const k=side.value,d=drafts[k],m=meshes[k];
  try{if(complete){if(!A.topology(m).manifold)throw Error('Topology audit failed');M.build(d,m);}
   const data={schema:complete?'zoe-hand-mesh-package-v1':'zoe-hand-weight-draft-v1',draft:d,mesh:m,renderReady:false};
   const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
   const a=document.createElement('a');a.href=url;a.download='zoe-'+k+'-'+(complete?'mesh-package':'weight-draft')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(err){refresh(err.message);}
 }
 by('save').addEventListener('click',()=>save(false));by('package').addEventListener('click',()=>save(true));
 try{
  const r=await fetch('/assets/zoe-v510-primary.html',{cache:'no-store',credentials:'same-origin'});if(!r.ok)throw Error('Source unavailable');
  const bytes=await r.arrayBuffer();if(bytes.byteLength<800000||bytes.byteLength>1000000)throw Error('Source size mismatch');
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
  if(sha!==C.SOURCE_SHA256)throw Error('Source hash mismatch');
  for(const [k,uri] of Object.entries(C.extractSprites(new TextDecoder('utf-8',{fatal:true}).decode(bytes)))){
   const im=new Image();im.src=uri;await im.decode();const s=C.SPRITES[k];
   if(im.naturalWidth!==s.width||im.naturalHeight!==s.height)throw Error('Hand dimensions mismatch');
   const c=document.createElement('canvas');c.width=s.width;c.height=s.height;const cx=c.getContext('2d',{willReadFrequently:true});cx.drawImage(im,0,0);
   images[k]=im;seeds[k]=A.seed(s.width,s.height,cx.getImageData(0,0,s.width,s.height).data);meshes[k]=seeds[k];drafts[k]=C.createDraft(k);
  }
  ready=true;by('controls').disabled=false;by('loading').textContent='Verified source loaded. Mesh topology generated; assign weights manually.';refresh();
 }catch(err){by('loading').textContent='Authoring unavailable: '+err.message;}
})();
