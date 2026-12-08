/* RC147: lossless original hand region extraction and future digit asset gate.
 * Partition only existing pixels. Do not infer missing finger art or activate
 * separated layers for motion. All coordinates are local source pixels. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeHandRegionsReview=api;})(globalThis,function(){
 'use strict';
 const names=Object.freeze(['palm','thumb','index','middle','ring','little']);
 function partition(layer,rgba,side){
   const {w,h}=layer??{},expected=side==='L'?[218,497,44,88]:side==='R'?[444,497,39,86]:null;
   if(!expected||![layer?.x,layer?.y,w,h].every((v,i)=>v===expected[i])||!(rgba instanceof Uint8Array||rgba instanceof Uint8ClampedArray)||rgba.length!==w*h*4)throw Error('invalid_registered_hand');
   const cut=40,seen=new Uint8Array(w*h),components=[];
   for(let y=cut;y<h;y++)for(let x=0;x<w;x++){
     const i=y*w+x;if(seen[i]||rgba[i*4+3]<128)continue;
     const queue=[i];seen[i]=1;
     for(let j=0;j<queue.length;j++){const k=queue[j],xx=k%w,yy=Math.floor(k/w);
       for(const [a,b] of [[xx-1,yy],[xx+1,yy],[xx,yy-1],[xx,yy+1]]){const m=b*w+a;if(a>=0&&a<w&&b>=cut&&b<h&&!seen[m]&&rgba[m*4+3]>=128){seen[m]=1;queue.push(m);}}
     }
     components.push(queue);
   }
   if(components.length!==2||components.some(c=>c.length<50))throw Error('unsupported_distal_topology');
   components.sort((a,b)=>a.reduce((s,i)=>s+i%w,0)/a.length-b.reduce((s,i)=>s+i%w,0)/b.length);
   const thumb=components[side==='L'?1:0],fingers=components[side==='L'?0:1];
   const labels=new Uint8Array(w*h),regions=[new Uint8ClampedArray(rgba.length),new Uint8ClampedArray(rgba.length),new Uint8ClampedArray(rgba.length)];
   for(const i of thumb)labels[i]=1;for(const i of fingers)labels[i]=2;
   function nearest(x,y,component){let best=Infinity;for(const i of component){const d=(x-i%w)**2+(y-Math.floor(i/w))**2;if(d<best)best=d;}return best;}
   for(let i=0;i<labels.length;i++){
     const y=Math.floor(i/w),x=i%w;
     // Assign every pixel (even transparent RGB) exactly once. For unlabelled
     // distal fringe pixels use nearest opaque component, not invented pixels.
     if(y>=cut&&!labels[i])labels[i]=nearest(x,y,thumb)<=nearest(x,y,fingers)?1:2;
     regions[labels[i]].set(rgba.subarray(i*4,i*4+4),i*4);
   }
   return {w,h,cut,labels,palm:regions[0],thumb:regions[1],fingerGroup:regions[2],opaqueThumb:thumb.length,opaqueFingerGroup:fingers.length};
 }
 function reconstruct(r){
   const out=new Uint8ClampedArray(r.w*r.h*4),parts=[r.palm,r.thumb,r.fingerGroup];
   for(let i=0;i<r.labels.length;i++)out.set(parts[r.labels[i]].subarray(i*4,i*4+4),i*4);
   return out;
 }
 // Future format is a review-only declaration. Structural validity alone
 // cannot approve artwork; no production activation is exposed by this API.
 function validateManifest(m){
   const errors=[],finitePoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
   if(!m||m.schema!=='zoe-hand-digits-v1'||!['L','R'].includes(m.side)||m.units!=='source-pixels'||!Number.isInteger(m.width)||!Number.isInteger(m.height)||m.width<1||m.height<1||m.width>2048||m.height>2048) return {valid:false,activationAllowed:false,errors:['invalid_header']};
   if(!Array.isArray(m.layers)||m.layers.length!==6)return {valid:false,activationAllowed:false,errors:['six_independent_layers_required']};
   const seen=new Set(),paths=new Set(),hashes=new Set(),orders=new Set();
   for(const l of m.layers){
     if(!l||!names.includes(l.name)||seen.has(l.name)){errors.push('invalid_or_duplicate_layer');continue;}seen.add(l.name);
     if(typeof l.path!=='string'||!/^hands\/[A-Za-z0-9_-]+\.png$/.test(l.path)||paths.has(l.path))errors.push('invalid_or_duplicate_path');paths.add(l.path);
     if(typeof l.sha256!=='string'||!/^[a-f0-9]{64}$/.test(l.sha256)||hashes.has(l.sha256))errors.push('invalid_or_duplicate_digest');hashes.add(l.sha256);
     if(!Number.isInteger(l.order)||l.order<0||l.order>5||orders.has(l.order))errors.push('invalid_or_duplicate_order');orders.add(l.order);
     if(!Array.isArray(l.joints)||l.joints.length!==(l.name==='palm'?1:4)||!l.joints.every(p=>finitePoint(p)&&p[0]>=0&&p[0]<=m.width&&p[1]>=0&&p[1]<=m.height))errors.push('invalid_joint_registration');
     else if(l.name!=='palm'&&l.joints.slice(1).some((p,i)=>Math.hypot(p[0]-l.joints[i][0],p[1]-l.joints[i][1])<1))errors.push('degenerate_bone');
     if(l.name!=='palm'&&l.parent!=='palm')errors.push('invalid_parent');
   }
   return {valid:errors.length===0,activationAllowed:false,errors};
 }
 return Object.freeze({partition,reconstruct,validateManifest,names});
});
