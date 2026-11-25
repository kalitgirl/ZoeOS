/* Local review workspace; parses image data, never executes source HTML. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,by=id=>document.getElementById(id);
 const status=by('status'),loading=by('loading'),canvas=by('hand'),ctx=canvas.getContext('2d');
 const side=by('side'),joint=by('joint'),zoom=8;
 const drafts={left:C.createDraft('left'),right:C.createDraft('right')},images={};
 const keys=C.JOINTS;
 for(const key of keys){const opt=document.createElement('option');opt.value=opt.textContent=key;joint.append(opt);}
 let ready=false;
 function refresh(){
  const d=drafts[side.value],s=C.SPRITES[d.side],report=C.validate(d);
  canvas.width=s.width*zoom;canvas.height=s.height*zoom;
  ctx.imageSmoothingEnabled=false;
  if(images[d.side])ctx.drawImage(images[d.side],0,0,canvas.width,canvas.height);
  function dot(p,color,r=4){ctx.beginPath();ctx.arc((p[0]+.5)*zoom,(p[1]+.5)*zoom,r,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();}
  ctx.strokeStyle='#63dc9d';ctx.lineWidth=2;
  for(const [digit,chain] of Object.entries(C.CHAINS)){
   for(let i=1;i<chain.length;i++){
    const a=d.joints[digit+'.'+chain[i-1]],b=d.joints[digit+'.'+chain[i]];
    if(!Array.isArray(a)||!Array.isArray(b))continue;
    ctx.beginPath();ctx.moveTo((a[0]+.5)*zoom,(a[1]+.5)*zoom);ctx.lineTo((b[0]+.5)*zoom,(b[1]+.5)*zoom);ctx.stroke();
   }
  }
  dot(d.wrist,'#46d9ee',6);
  for(const k of keys)if(Array.isArray(d.joints[k]))dot(d.joints[k],k===joint.value?'#ffe391':'#63dc9d',k===joint.value?6:4);
  for(const opt of joint.options){const p=d.joints[opt.value];opt.textContent=opt.value+(p==='hidden'?' (hidden)':Array.isArray(p)?' (marked)':' (unresolved)');}
  status.textContent='Marked: '+(keys.length-report.unresolved.length-report.hidden.length)+' / '+keys.length+
    '\nHidden: '+report.hidden.length+' · Unresolved: '+report.unresolved.length+
    '\nDegenerate segments: '+report.degenerate.length+'\nRenderer ready: No — meshes and skin weights required.';
 }
 function set(value){if(!ready)return;drafts[side.value]=C.setJoint(drafts[side.value],joint.value,value);refresh();}
 side.addEventListener('change',refresh);joint.addEventListener('change',refresh);
 canvas.addEventListener('click',event=>{
  if(!ready)return;
  const rect=canvas.getBoundingClientRect(),s=C.SPRITES[side.value];
  if(rect.width<=0||rect.height<=0)return;
  const p=[Math.floor((event.clientX-rect.left)*s.width/rect.width),Math.floor((event.clientY-rect.top)*s.height/rect.height)];
  if(p[0]>=0&&p[0]<s.width&&p[1]>=0&&p[1]<s.height)set(p);
 });
 by('hidden').addEventListener('click',()=>set('hidden'));
 by('clear').addEventListener('click',()=>set(null));
 by('next').addEventListener('click',()=>{joint.selectedIndex=(joint.selectedIndex+1)%keys.length;refresh();});
 by('export').addEventListener('click',()=>{
  if(!ready)return;
  const data={schema:'zoe-hand-calibration-pair-v1',renderReady:false,hands:drafts,reports:{left:C.validate(drafts.left),right:C.validate(drafts.right)}};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='zoe-hand-landmarks-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 try{
  const r=await fetch('/assets/zoe-v510-primary.html',{cache:'no-store',credentials:'same-origin'});
  if(!r.ok)throw Error('Source unavailable');
  const bytes=await r.arrayBuffer();
  if(bytes.byteLength<800000||bytes.byteLength>1000000)throw Error('Source size mismatch');
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
  if(sha!==C.SOURCE_SHA256)throw Error('Source hash mismatch');
  const data=C.extractSprites(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
  for(const [key,uri] of Object.entries(data)){
   const im=new Image();im.src=uri;await im.decode();
   if(im.naturalWidth!==C.SPRITES[key].width||im.naturalHeight!==C.SPRITES[key].height)throw Error('Hand dimensions mismatch');
   images[key]=im;
  }
  ready=true;for(const id of ['hidden','clear','next','export'])by(id).disabled=false;
  loading.textContent='Verified source loaded.';refresh();
 }catch(e){loading.textContent='Review unavailable: '+e.message;}
})();
