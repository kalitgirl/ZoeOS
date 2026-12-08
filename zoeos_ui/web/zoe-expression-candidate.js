/* RC121: local asymmetric cheek and lip-corner candidate.
 * Adapted from native deformMouth region rules, without re-synthesising speech.
 * Registered eyelid/lash regions and source neck rows remain untouched. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeExpressionCandidate=api;})(globalThis,function(){
 'use strict';
 const W=136,H=147;
 function valid(v){return Array.isArray(v)&&v.length===4&&[0,1,2,3].every(i=>typeof v[i]==='number'&&Number.isFinite(v[i])&&Math.abs(v[i])<=1);}
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
 const ease=x=>{x=clamp(x,0,1);return x*x*(3-2*x);};
 function warp(src,v,mouth=0){
   if(!(src instanceof Uint8Array||src instanceof Uint8ClampedArray)||src.length!==W*H*4||!valid(v)||!Number.isFinite(mouth)||mouth<0||mouth>1)throw Error('invalid_expression');
   const out=new Uint8ClampedArray(src);
   function region(cx,rx,top,bottom,amount){
     if(!amount)return;
     for(let y=top+1;y<bottom;y++)for(let x=Math.ceil(cx-rx)+1;x<cx+rx;x++){
       const weight=(1-ease(Math.abs(x-cx)/rx))*Math.sin(Math.PI*(y-top)/(bottom-top));
       const sy=clamp(y+amount*weight,top,bottom),iy=Math.floor(sy),f=sy-iy,o=(y*W+x)*4,a=(iy*W+x)*4,b=(Math.min(bottom,iy+1)*W+x)*4;
       if(!src[o+3]||!src[a+3]||!src[b+3])continue;
       for(let k=0;k<3;k++)out[o+k]=src[a+k]*(1-f)+src[b+k]*f;
     }
   }
   // Source-image left/right, not anatomical labels.
   region(36,13,103,113,1.8*v[0]);region(99,13,103,113,1.8*v[1]);
   // Protect central mouth aperture and attenuate corners during speech.
   const gain=1-.75*mouth;
   region(53,8,114,131,2.3*v[2]*gain);region(83,8,114,131,2.3*v[3]*gain);
   return out;
 }
 function create(doc=document){
   const canvas=doc.createElement('canvas');canvas.width=W;canvas.height=H;
   const ctx=canvas.getContext('2d');if(!ctx)throw Error('expression_canvas_unavailable');
   return {render(source,v,mouth){if(!valid(v)||v.every(x=>x===0))return source;
     if(source.width!==W||source.height!==H)throw Error('invalid_face_canvas');
     ctx.putImageData(new ImageData(warp(source.getContext('2d').getImageData(0,0,W,H).data,v,mouth),W,H),0,0);return canvas;}};
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>20000||/<\/script/i.test(source))throw Error('invalid_expression_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);
   if(idx<0)throw Error('rc121_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc121_anchor_mismatch '+a);body=body.replace(a,b);}
   one('registeredDepthEnabled=false;','registeredDepthEnabled=false,registeredExpression=null,registeredExpressionState=[0,0,0,0];');
   one('let image=registeredFace.render(imgs[1],...registeredFaceState);','let image=registeredFace.render(imgs[1],...registeredFaceState);\n  if(registeredExpressionState.some(x=>x!==0)){if(!registeredExpression)registeredExpression=globalThis.ZoeExpressionCandidate.create();image=registeredExpression.render(image,registeredExpressionState,registeredFaceState[4]);}');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];','    registeredExpressionState=validFace(msg.face)&&globalThis.ZoeExpressionCandidate.valid(msg.expression)?msg.expression.slice():[0,0,0,0];\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({valid,warp,create,attach});
});
