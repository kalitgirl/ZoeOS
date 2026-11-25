/* Read-only preview of an explicitly authored hand mesh package. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,M=window.ZoeHandMesh,P=window.ZoeHandMeshPreview,R=window.ZoeHandSurfaceRig;
 const by=id=>document.getElementById(id),file=by('file'),pose=by('pose'),from=by('from'),progress=by('progress'),status=by('status'),loading=by('loading');
 const rest=by('rest'),preview=by('preview'),images={};
 let rig=null,report=null,generation=0,layerImages=null;
 const clear=canvas=>canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
 function enable(value){for(const e of [pose,from,progress])e.disabled=!value;}
 function refresh(){
  clear(preview);if(!rig)return;
  const im=images[rig.side],s=C.SPRITES[rig.side],z=8;
  const rc=rest.getContext('2d');rest.width=s.width*z;rest.height=s.height*z;rc.imageSmoothingEnabled=false;rc.drawImage(im,0,0,rest.width,rest.height);
  const angles=R.blend(R.pose(from.value),R.pose(pose.value),Number(progress.value)/100);
  const result=layerImages?R.sample(rig,angles):M.deform(rig,angles);
  const entries=layerImages?Object.entries(rig.parts).map(([part,data])=>({rig:data.rig,pose:result.parts[part],image:layerImages[part]})):[{rig,pose:result,image:im}];
  const counts=entries.reduce((a,e)=>[a[0]+e.rig.vertices.length,a[1]+e.rig.triangles.length],[0,0]);
  status.textContent='Screen side: '+rig.side+' | Vertices: '+counts[0]+' | Triangles: '+counts[1]+
   '\nSource pixels covered: '+report.coveredFraction.toFixed(3)+' | Missing: '+report.missing+' | Interior overlap: '+report.overlap+
   '\nTransition: '+from.value+' → '+pose.value+' ('+progress.value+'%) | Rejected '+(layerImages?'surfaces: ':'triangles: ')+result.rejected.length+' | Production ready: No';
  if(!result.valid){status.textContent+='\nPose rejected — collapsed or inverted triangles.';return;}
  const points=entries.flatMap(e=>e.pose.vertices);
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
  const left=Math.min(0,...xs)-3,top=Math.min(0,...ys)-3,right=Math.max(s.width,...xs)+3,bottom=Math.max(s.height,...ys)+3;
  const pc=preview.getContext('2d');preview.width=Math.ceil((right-left)*z);preview.height=Math.ceil((bottom-top)*z);
  pc.imageSmoothingEnabled=false;pc.setTransform(z,0,0,z,-left*z,-top*z);
  for(const e of entries)P.draw(pc,e.image,e.rig,e.pose);
  pc.setTransform(1,0,0,1,0,0);
 }
 function safeRefresh(){try{refresh();}catch(e){clear(preview);status.textContent='Preview unavailable: '+e.message;}}
 pose.addEventListener('change',safeRefresh);from.addEventListener('change',safeRefresh);progress.addEventListener('input',safeRefresh);
 file.addEventListener('change',async()=>{
  const n=++generation,chosen=file.files[0];rig=null;report=null;layerImages=null;enable(false);clear(rest);clear(preview);
  if(!chosen){status.textContent='No mesh imported.';return;}
  try{
   if(chosen.size>2*1024*1024)throw Error('Package exceeds 2 MiB');
   const pkg=JSON.parse(await chosen.text());if(n!==generation)return;
   if(!['zoe-hand-mesh-package-v1','zoe-hand-layered-package-v1'].includes(pkg?.schema))throw Error('Unsupported package schema');
   C.validate(pkg.draft);const side=pkg.draft.side,im=images[side],s=C.SPRITES[side],c=document.createElement('canvas');c.width=s.width;c.height=s.height;
   const ctx=c.getContext('2d',{willReadFrequently:true});ctx.drawImage(im,0,0);
   const rgba=ctx.getImageData(0,0,s.width,s.height).data;
   if(pkg.schema==='zoe-hand-layered-package-v1'){
    const built=R.build(pkg.draft,pkg.ownership,rgba,pkg.meshes),decoded={};
    for(const [part,data] of Object.entries(built.parts)){
     const layer=document.createElement('canvas');layer.width=s.width;layer.height=s.height;
     layer.getContext('2d').putImageData(new ImageData(data.rgba,s.width,s.height),0,0);decoded[part]=layer;
    }
    report={coveredFraction:1,missing:0,overlap:0};layerImages=decoded;rig=built;
   }else{
    const built=M.build(pkg.draft,pkg.mesh);
    if(built.triangles.length>2000)throw Error('Preview triangle limit exceeded');
    report=P.coverage(built,s.width,s.height,rgba);rig=built;
   }
   from.value='neutral';pose.value='neutral';progress.value='100';enable(true);safeRefresh();
  }catch(e){if(n===generation){rig=null;report=null;layerImages=null;enable(false);status.textContent='Import rejected: '+e.message;}}
 });
 try{
  const response=await fetch('/assets/zoe-v510-primary.html',{cache:'no-store',credentials:'same-origin'});
  if(!response.ok)throw Error('Source unavailable');
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength<800000||bytes.byteLength>1000000)throw Error('Source size mismatch');
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
  if(sha!==C.SOURCE_SHA256)throw Error('Source hash mismatch');
  for(const [side,uri] of Object.entries(C.extractSprites(new TextDecoder('utf-8',{fatal:true}).decode(bytes)))){
   const im=new Image();im.src=uri;await im.decode();
   if(im.naturalWidth!==C.SPRITES[side].width||im.naturalHeight!==C.SPRITES[side].height)throw Error('Image dimensions mismatch');
   images[side]=im;
  }
  file.disabled=false;loading.textContent='Canonical source verified. Ready for a draft mesh package.';
 }catch(e){loading.textContent='Review unavailable: '+e.message;}
})();
