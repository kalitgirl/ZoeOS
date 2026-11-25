/* Isolated source-pixel mask editor. Imports and exports remain local. */
(async function(){
 'use strict';
 const C=window.ZoeHandCalibration,S=window.ZoeHandSurfaces,by=id=>document.getElementById(id);
 const canvas=by('sprite'),ctx=canvas.getContext('2d'),side=by('side'),part=by('part'),z=8;
 const colours=['#7cc4ff','#ffb5d8','#7de2ad','#cfb5ff','#f7df8e','#80e2e5'];
 const drafts={},images={},pixels={};let ready=false,generation=0;
 for(const [i,p] of S.PARTS.entries()){const o=document.createElement('option');o.value=p;o.textContent=p+' ('+colours[i]+')';part.append(o);}
 const erase=document.createElement('option');erase.value='';erase.textContent='Erase / unresolved';part.append(erase);
 function refresh(message=''){
  if(!ready)return;const k=side.value,d=drafts[k],r=S.audit(d,pixels[k]);
  canvas.width=d.width*z;canvas.height=d.height*z;ctx.imageSmoothingEnabled=false;ctx.drawImage(images[k],0,0,canvas.width,canvas.height);
  if(by('overlay').checked){ctx.globalAlpha=.55;for(let i=0;i<d.labels.length;i++){
   if(!pixels[k][i*4+3])continue;
   const v=d.labels[i];ctx.fillStyle=!v?'#f6a52d':v&(v-1)?'#ff4040':colours[Math.log2(v)];ctx.fillRect(i%d.width*z,Math.floor(i/d.width)*z,z,z);
  }ctx.globalAlpha=1;}
  by('export').disabled=!r.complete;
  by('status').textContent='Visible pixels: '+r.visible+'\nUnassigned: '+r.unassigned+' | Overlaps: '+r.overlap+' | Outside alpha: '+r.outside+
   '\n'+Object.entries(r.counts).map(([p,n])=>p+': '+n).join('\n')+'\nVisible ownership: '+(r.complete?'complete':'incomplete')+'\nProduction ready: No'+(message?'\n'+message:'');
 }
 function paint(e){if(!ready)return;const k=side.value,d=drafts[k],b=canvas.getBoundingClientRect();if(!b.width||!b.height)return;
  const x=(e.clientX-b.left)*d.width/b.width,y=(e.clientY-b.top)*d.height/b.height;
  if(x<0||y<0||x>=d.width||y>=d.height)return;
  drafts[k]=S.paint(d,pixels[k],x,y,Number(by('radius').value),part.value||null);refresh();
 }
 canvas.addEventListener('pointerdown',e=>{if(e.button!==0)return;canvas.setPointerCapture(e.pointerId);paint(e);});
 canvas.addEventListener('pointermove',e=>{if(canvas.hasPointerCapture(e.pointerId))paint(e);});
 side.addEventListener('change',()=>refresh());by('overlay').addEventListener('change',()=>refresh());
 function save(data,name){const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 by('save').addEventListener('click',()=>save({schema:'zoe-hand-surface-draft-v1',sourceSha256:C.SOURCE_SHA256,hands:drafts,renderReady:false},'zoe-hand-surfaces-draft.json'));
 by('export').addEventListener('click',()=>{try{
  const k=side.value,d=drafts[k],layers=S.separate(d,pixels[k]),pngs={};
  for(const [p,rgba] of Object.entries(layers)){const c=document.createElement('canvas');c.width=d.width;c.height=d.height;c.getContext('2d').putImageData(new ImageData(rgba,d.width,d.height),0,0);pngs[p]=c.toDataURL('image/png');}
  save({schema:'zoe-hand-visible-surfaces-v1',sourceSha256:C.SOURCE_SHA256,side:k,ownership:d,layers:pngs,renderReady:false},'zoe-'+k+'-visible-surfaces.json');
 }catch(e){refresh(e.message);}});
 by('file').addEventListener('change',async()=>{const n=++generation,f=by('file').files[0];if(!f)return;try{
  if(f.size>1024*1024)throw Error('Draft too large');const data=JSON.parse(await f.text());if(n!==generation)return;
  if(data.schema!=='zoe-hand-surface-draft-v1'||data.sourceSha256!==C.SOURCE_SHA256)throw Error('Source or schema mismatch');
  for(const k of ['left','right']){const d=data.hands?.[k],s=C.SPRITES[k];if(d?.width!==s.width||d?.height!==s.height)throw Error('Side dimensions mismatch');S.audit(d,pixels[k]);}
  for(const k of ['left','right'])drafts[k]=data.hands[k];refresh('Draft imported.');
 }catch(e){if(n===generation)refresh(e.message);}});
 try{
  const response=await fetch('/assets/zoe-v510-primary.html',{cache:'no-store',credentials:'same-origin'});if(!response.ok)throw Error('Source unavailable');
  const bytes=await response.arrayBuffer();if(bytes.byteLength<800000||bytes.byteLength>1000000)throw Error('Source size mismatch');
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');if(sha!==C.SOURCE_SHA256)throw Error('Source hash mismatch');
  for(const [k,uri] of Object.entries(C.extractSprites(new TextDecoder('utf-8',{fatal:true}).decode(bytes)))){
   const im=new Image();im.src=uri;await im.decode();const s=C.SPRITES[k];if(im.naturalWidth!==s.width||im.naturalHeight!==s.height)throw Error('Dimensions mismatch');
   const c=document.createElement('canvas');c.width=s.width;c.height=s.height;const cx=c.getContext('2d',{willReadFrequently:true});cx.drawImage(im,0,0);
   images[k]=im;pixels[k]=cx.getImageData(0,0,s.width,s.height).data;drafts[k]=S.seed(s.width,s.height,pixels[k]);
  }
  ready=true;by('controls').disabled=false;by('loading').textContent='Verified source loaded; no anatomical masks inferred.';refresh();
 }catch(e){by('loading').textContent='Review unavailable: '+e.message;}
})();
