/* Read-only preview of an explicitly authored hand mesh package. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,A=window.ZoeHandArticulation,M=window.ZoeHandMesh,P=window.ZoeHandMeshPreview;
 const by=id=>document.getElementById(id),file=by('file'),pose=by('pose'),status=by('status'),loading=by('loading');
 const rest=by('rest'),preview=by('preview'),images={};
 let rig=null,report=null,generation=0;
 const clear=canvas=>canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
 function refresh(){
  clear(preview);
  if(!rig)return;
  const im=images[rig.side],s=C.SPRITES[rig.side],z=8;
  const rc=rest.getContext('2d');rest.width=s.width*z;rest.height=s.height*z;rc.imageSmoothingEnabled=false;rc.drawImage(im,0,0,rest.width,rest.height);
  const angles=pose.value==='neutral'?Object.fromEntries(Object.keys(C.CHAINS).map(k=>[k,k==='thumb'?[0,0]:[0,0,0]])):
   A.targets({gesture:pose.value,pointSide:rig.side})[pose.value==='wave'?'right':rig.side];
  const result=M.deform(rig,angles);
  status.textContent='Screen side: '+rig.side+' | Vertices: '+rig.vertices.length+' | Triangles: '+rig.triangles.length+
    '\nSource pixels covered: '+report.coveredFraction.toFixed(3)+' | Missing: '+report.missing+' | Interior overlap: '+report.overlap+
    '\nRejected triangles: '+result.rejected.length+' | Production ready: No';
  if(!result.valid){status.textContent+='\nPose rejected — collapsed or inverted triangles.';return;}
  const xs=result.vertices.map(p=>p[0]),ys=result.vertices.map(p=>p[1]);
  const left=Math.min(0,...xs)-3,top=Math.min(0,...ys)-3,right=Math.max(s.width,...xs)+3,bottom=Math.max(s.height,...ys)+3;
  const pc=preview.getContext('2d');preview.width=Math.ceil((right-left)*z);preview.height=Math.ceil((bottom-top)*z);
  pc.imageSmoothingEnabled=false;pc.setTransform(z,0,0,z,-left*z,-top*z);
  P.draw(pc,im,rig,result);pc.setTransform(1,0,0,1,0,0);
 }
 function safeRefresh(){try{refresh();}catch(e){clear(preview);status.textContent='Preview unavailable: '+e.message;}}
 pose.addEventListener('change',safeRefresh);
 file.addEventListener('change',async()=>{
  const n=++generation,chosen=file.files[0];rig=null;report=null;pose.disabled=true;clear(rest);clear(preview);
  if(!chosen){status.textContent='No mesh imported.';return;}
  try{
   if(chosen.size>2*1024*1024)throw Error('Package exceeds 2 MiB');
   const pkg=JSON.parse(await chosen.text());if(n!==generation)return;
   if(pkg?.schema!=='zoe-hand-mesh-package-v1')throw Error('Unsupported package schema');
   const built=M.build(pkg.draft,pkg.mesh);
   if(built.triangles.length>2000)throw Error('Preview triangle limit exceeded');
   const im=images[built.side],s=C.SPRITES[built.side],c=document.createElement('canvas');c.width=s.width;c.height=s.height;
   const ctx=c.getContext('2d',{willReadFrequently:true});ctx.drawImage(im,0,0);
   report=P.coverage(built,s.width,s.height,ctx.getImageData(0,0,s.width,s.height).data);
   rig=built;pose.value='neutral';pose.disabled=false;safeRefresh();
  }catch(e){if(n===generation){rig=null;report=null;status.textContent='Import rejected: '+e.message;}}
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
