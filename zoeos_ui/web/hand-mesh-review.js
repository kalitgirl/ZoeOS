/* Read-only preview of an explicitly authored hand mesh package. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,M=window.ZoeHandMesh,P=window.ZoeHandMeshPreview,R=window.ZoeHandSurfaceRig,D=window.ZoeHandContact,I=window.ZoeFingerIK,K=window.ZoePinchIK,F=window.ZoeArmFingerIK,Q=window.ZoeReachMotion;
 const by=id=>document.getElementById(id),file=by('file'),pose=by('pose'),from=by('from'),progress=by('progress'),status=by('status'),loading=by('loading');
 const rest=by('rest'),preview=by('preview'),images={};
 let rig=null,report=null,generation=0,layerImages=null,aim=null,projection=null,armAim=null;
 const armCanvas=by('armReach'),armStatus=by('armStatus');
 let motion=null,armRAF=0,lastFrame=null;
 const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
 const clear=canvas=>canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
 function enable(value){for(const e of [pose,from,progress,by('thumbSweep'),by('aimDigit'),by('clearAim'),by('clearArmAim')])e.disabled=!value;}
 function stopArmLoop(){if(armRAF)cancelAnimationFrame(armRAF);armRAF=0;lastFrame=null;}
 function meshGuard(a){
  const angles=R.pose('neutral');angles.index=a.slice(3);
  return (layerImages?R.sample(rig,angles):M.deform(rig,angles)).valid;
 }
 function armTick(now){
  armRAF=0;if(!motion||!rig)return;
  try{
   if(lastFrame!==null)motion.update(Math.min(.05,Math.max(0,(now-lastFrame)/1000)));
   lastFrame=now;refreshArm();
   if(['reaching','holding','returning'].includes(motion.snapshot().phase)&&!document.hidden&&!reduced.matches)armRAF=requestAnimationFrame(armTick);
   else lastFrame=null;
  }catch(e){stopArmLoop();armStatus.textContent='Motion review unavailable: '+e.message;}
 }
 function playArm(){stopArmLoop();safeArm();if(motion&&!document.hidden&&!reduced.matches&&['reaching','holding','returning'].includes(motion.snapshot().phase))armRAF=requestAnimationFrame(armTick);}
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stopArmLoop();else playArm();});
 reduced.addEventListener('change',()=>{stopArmLoop();motion=null;safeArm();});
 function refreshArm(){
  clear(armCanvas);
  if(!rig){armStatus.textContent='Import a calibrated mesh package first.';return;}
  const skeleton=layerImages?rig.parts.palm.rig:rig,g=F.geometry(skeleton),target=armAim||g.rest[6];
  if(!motion&&!reduced.matches)motion=Q.create(skeleton,{guard:meshGuard});
  const state=motion?.snapshot();
  const solved=state?{...state,shoulder:state.angles[0],elbow:state.angles[1],wrist:state.angles[2],finger:state.angles.slice(3),
   handTransform:{origin:state.chain[2],rotation:(state.angles[0]+state.angles[1]+state.angles[2])*Math.PI/180,restOrigin:C.SPRITES[rig.side].wrist},
   status:state.phase+(state.reason?' — '+state.reason:''),error:Math.hypot(state.chain[6][0]-target[0],state.chain[6][1]-target[1])}:F.solve(skeleton,target);
  const angles=R.pose('neutral');angles.index=solved.finger;
  const result=layerImages?R.sample(rig,angles):M.deform(rig,angles);
  const entries=layerImages?Object.entries(rig.parts).map(([part,data])=>({rig:data.rig,pose:result.parts[part],image:layerImages[part]})):[{rig,pose:result,image:images[rig.side]}];
  const ctx=armCanvas.getContext('2d'),chain=solved.chain,t=solved.handTransform;
  ctx.strokeStyle='#83758f';ctx.lineWidth=2;ctx.setLineDash([5,5]);ctx.beginPath();g.rest.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.stroke();ctx.setLineDash([]);
  ctx.strokeStyle='#c6a5f4';ctx.lineWidth=8;ctx.lineCap='round';ctx.beginPath();chain.slice(0,3).forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.stroke();
  if(result.valid){ctx.save();try{ctx.translate(...t.origin);ctx.rotate(t.rotation);ctx.translate(-t.restOrigin[0],-t.restOrigin[1]);for(const e of entries)P.draw(ctx,e.image,e.rig,e.pose);}finally{ctx.restore();}}
  ctx.strokeStyle='#50d9ee';ctx.lineWidth=2;ctx.beginPath();chain.slice(2).forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.stroke();
  for(const p of chain){ctx.fillStyle='#50d9ee';ctx.beginPath();ctx.arc(p[0],p[1],3,0,Math.PI*2);ctx.fill();}
  ctx.strokeStyle='#ffca72';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(...chain[6]);ctx.lineTo(...target);ctx.stroke();ctx.beginPath();ctx.arc(target[0],target[1],5,0,Math.PI*2);ctx.stroke();
  armStatus.textContent=(reduced.matches?'Static reduced-motion preview | ':'')+solved.status+' | Tip error: '+solved.error.toFixed(2)+' canvas px | Mesh validation: '+(result.valid?'passed':'failed (texture withheld)')+
   '\nShoulder: '+solved.shoulder.toFixed(1)+'° | Elbow: '+solved.elbow.toFixed(1)+'° | Wrist: '+solved.wrist.toFixed(1)+'° | Index: '+solved.finger.map(v=>v.toFixed(1)+'°').join(', ')+' | Physical contact: unverified';
 }
 function safeArm(){try{refreshArm();}catch(e){clear(armCanvas);armStatus.textContent='Arm review unavailable: '+e.message;}}
 armCanvas.addEventListener('click',e=>{
  if(!rig)return;const b=armCanvas.getBoundingClientRect();if(!b.width||!b.height)return;
  const p=[(e.clientX-b.left)*armCanvas.width/b.width,(e.clientY-b.top)*armCanvas.height/b.height];
  if(p.every(Number.isFinite)&&p[0]>=0&&p[0]<=700&&p[1]>=0&&p[1]<=650){armAim=p;if(!reduced.matches){if(!motion)motion=Q.create(layerImages?rig.parts.palm.rig:rig,{guard:meshGuard});motion.retarget(p);playArm();}else safeArm();}
 });
 by('clearArmAim').addEventListener('click',()=>{armAim=null;if(motion){motion.release();playArm();}else safeArm();});
 function refresh(){
  projection=null;clear(preview);if(!rig)return;
  const im=images[rig.side],s=C.SPRITES[rig.side],z=8;
  const rc=rest.getContext('2d');rest.width=s.width*z;rest.height=s.height*z;rc.imageSmoothingEnabled=false;rc.drawImage(im,0,0,rest.width,rest.height);
  const angles=R.blend(R.pose(from.value),R.pose(pose.value),Number(progress.value)/100);
  const options={thumbSweep:Number(by('thumbSweep').value)};
  const digit=by('aimDigit').value;
  const skeleton=layerImages?rig.parts.palm.rig:rig;
  const pinch=aim&&digit==='pinch'?K.solve(skeleton,aim,{indexInitial:angles.index,thumbInitial:[options.thumbSweep,...angles.thumb]}):null;
  const solution=aim&&!pinch?I.solve(skeleton,digit,aim,{initial:angles[digit]}):null;
  if(pinch){angles.index=pinch.index.angles;angles.thumb=pinch.thumbFlex;options.thumbSweep=pinch.thumbSweep;}
  else if(solution)angles[digit]=solution.angles;
  const result=layerImages?R.sample(rig,angles,options):M.deform(rig,angles,options);
  const chains=layerImages?result.parts.palm.chains:result.chains;
  const diagnostic=D.audit(chains);
  const entries=layerImages?Object.entries(rig.parts).map(([part,data])=>({rig:data.rig,pose:result.parts[part],image:layerImages[part]})):[{rig,pose:result,image:im}];
  const counts=entries.reduce((a,e)=>[a[0]+e.rig.vertices.length,a[1]+e.rig.triangles.length],[0,0]);
  status.textContent='Screen side: '+rig.side+' | Vertices: '+counts[0]+' | Triangles: '+counts[1]+
   '\nSource pixels covered: '+report.coveredFraction.toFixed(3)+' | Missing: '+report.missing+' | Interior overlap: '+report.overlap+
   '\nTransition: '+from.value+' → '+pose.value+' ('+progress.value+'%) | Rejected '+(layerImages?'surfaces: ':'triangles: ')+result.rejected.length+' | Production ready: No';
  status.textContent+='\nPinch tip separation: '+diagnostic.pinchDistance.toFixed(2)+' source px | Distal proximity pairs: '+diagnostic.nearPairs.length+' | Physical contact: unverified';
  if(pinch)status.textContent+='\nCoordinated pinch: '+pinch.status+' | Index error: '+pinch.index.error.toFixed(2)+' | Thumb error: '+pinch.thumb.error.toFixed(2)+' | Tip separation: '+pinch.separation.toFixed(2)+' source px | Mesh validation: '+(result.valid?'passed':'failed');
  if(solution)status.textContent+='\nTarget '+digit+': '+solution.status+' | Error: '+solution.error.toFixed(2)+' source px | Mesh validation: '+(result.valid?'passed':'failed');
  if(!result.valid){status.textContent+='\nPose rejected — collapsed or inverted triangles.';return;}
  const points=[...entries.flatMap(e=>e.pose.vertices),...Object.values(diagnostic.tips),...(aim?[aim]:[])];
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
  const left=Math.min(0,...xs)-3,top=Math.min(0,...ys)-3,right=Math.max(s.width,...xs)+3,bottom=Math.max(s.height,...ys)+3;
  const pc=preview.getContext('2d');preview.width=Math.ceil((right-left)*z);preview.height=Math.ceil((bottom-top)*z);
  pc.imageSmoothingEnabled=false;pc.setTransform(z,0,0,z,-left*z,-top*z);
  for(const e of entries)P.draw(pc,e.image,e.rig,e.pose);
  if(by('showTips').checked){
   pc.strokeStyle='#50d9ee';pc.lineWidth=.25;pc.beginPath();pc.moveTo(...diagnostic.tips.thumb);pc.lineTo(...diagnostic.tips.index);pc.stroke();
   for(const p of Object.values(diagnostic.tips)){pc.fillStyle='#50d9ee';pc.beginPath();pc.arc(p[0],p[1],.65,0,Math.PI*2);pc.fill();}
  }
  if(solution||pinch){pc.strokeStyle='#ffca72';pc.lineWidth=.3;for(const d of pinch?['thumb','index']:[digit]){pc.beginPath();pc.moveTo(...diagnostic.tips[d]);pc.lineTo(...aim);pc.stroke();}pc.beginPath();pc.arc(aim[0],aim[1],.8,0,Math.PI*2);pc.stroke();}
  pc.setTransform(1,0,0,1,0,0);projection={left,top,z};
 }
 function safeRefresh(){try{refresh();}catch(e){projection=null;clear(preview);status.textContent='Preview unavailable: '+e.message;}}
 pose.addEventListener('change',safeRefresh);from.addEventListener('change',safeRefresh);progress.addEventListener('input',safeRefresh);by('thumbSweep').addEventListener('input',safeRefresh);by('showTips').addEventListener('change',safeRefresh);
 by('aimDigit').addEventListener('change',safeRefresh);
 by('clearAim').addEventListener('click',()=>{aim=null;safeRefresh();});
 preview.addEventListener('click',e=>{
  if(!rig||!projection)return;const b=preview.getBoundingClientRect();if(!b.width||!b.height)return;
  const p=[projection.left+(e.clientX-b.left)*preview.width/b.width/projection.z,projection.top+(e.clientY-b.top)*preview.height/b.height/projection.z];
  if(p.every(v=>Number.isFinite(v)&&Math.abs(v)<200)){aim=p;safeRefresh();}
 });
 file.addEventListener('change',async()=>{
  const n=++generation,chosen=file.files[0];rig=null;report=null;layerImages=null;aim=null;projection=null;armAim=null;stopArmLoop();motion=null;enable(false);clear(rest);clear(preview);safeArm();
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
   from.value='neutral';pose.value='neutral';progress.value='100';by('thumbSweep').value='0';enable(true);safeRefresh();safeArm();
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
