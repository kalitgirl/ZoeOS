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
 // RC122: source brows occupy rows 59–67; registered eye patches start at 70.
 // Keep all brow sampling within rows 54–69, even when raised or lowered.
 function validBrows(v){return Array.isArray(v)&&v.length===2&&[0,1].every(i=>typeof v[i]==='number'&&Number.isFinite(v[i])&&Math.abs(v[i])<=1);}
 function warpBrows(src,v){
   if(!(src instanceof Uint8Array||src instanceof Uint8ClampedArray)||src.length!==W*H*4||!validBrows(v))throw Error('invalid_brows');
   const out=new Uint8ClampedArray(src);
   for(const [side,cx] of [[0,39],[1,99]]){
     if(!v[side])continue;
     for(let y=55;y<69;y++)for(let x=cx-23;x<=cx+23;x++){
       const weight=(1-ease(Math.max(0,Math.abs(x-cx)-12)/12))*Math.sin(Math.PI*(y-54)/15);
       const sy=clamp(y+1.6*v[side]*weight,54,69),iy=Math.floor(sy),f=sy-iy,o=(y*W+x)*4,a=(iy*W+x)*4,b=(Math.min(69,iy+1)*W+x)*4;
       if(!src[o+3]||!src[a+3]||!src[b+3])continue;
       for(let k=0;k<3;k++)out[o+k]=src[a+k]*(1-f)+src[b+k]*f;
     }
   }
   return out;
 }
 const cog970Expressions={neutral:{smile:0,cheek:0,lBrow:0,rBrow:0,lCorner:0,rCorner:0,lCheek:0,rCheek:0},happy:{smile:.55,cheek:.35,lBrow:.35,rBrow:.35,lCorner:0,rCorner:0,lCheek:0,rCheek:0},curious:{smile:.12,cheek:.08,lBrow:.85,rBrow:.25,lCorner:.12,rCorner:0,lCheek:.06,rCheek:0},concerned:{smile:-.30,cheek:0,lBrow:.65,rBrow:.65,lCorner:0,rCorner:0,lCheek:0,rCheek:0},focused:{smile:0,cheek:0,lBrow:-.30,rBrow:-.30,lCorner:0,rCorner:0,lCheek:0,rCheek:0}};
 function emotionalPreset(name,strength=1){
   if(!Object.hasOwn(cog970Expressions,name)||typeof strength!=='number'||!Number.isFinite(strength)||strength<0||strength>1)throw Error('invalid_emotion');
   const p=cog970Expressions[name],n=x=>clamp(x*strength,-1,1);
   return {expression:[n(p.cheek+p.lCheek),n(p.cheek+p.rCheek),n(p.smile+p.lCorner),n(p.smile+p.rCorner)],brows:[n(p.lBrow),n(p.rBrow)]};
 }
 function createMood(now){
   let current=[0,0,0,0,0,0],last=null;
   function reset(){current=[0,0,0,0,0,0];last=null;}
   function step(name,strength,enabled=true){
     const t=now();if(!enabled||!Number.isFinite(t)){reset();return {expression:current.slice(0,4),brows:current.slice(4)};}
     let goal;try{const p=emotionalPreset(name,strength);goal=[...p.expression,...p.brows];}catch(_){reset();return {expression:current.slice(0,4),brows:current.slice(4)};}
     if(last!==null&&(t<last||t-last>500))reset();
     const dt=last===null?0:(t-last)/1000;last=t;
     const k=-Math.expm1(-dt/.18);current=current.map((x,i)=>x+(goal[i]-x)*k);
     return {expression:current.slice(0,4),brows:current.slice(4)};
   }
   return {step,reset};
 }
 function create(doc=document){
   const canvas=doc.createElement('canvas');canvas.width=W;canvas.height=H;
   const ctx=canvas.getContext('2d');if(!ctx)throw Error('expression_canvas_unavailable');
   return {render(source,v,mouth,brows=[0,0]){if(!valid(v)||!validBrows(brows))throw Error('invalid_expression_state');if(v.every(x=>x===0)&&brows.every(x=>x===0))return source;
     if(source.width!==W||source.height!==H)throw Error('invalid_face_canvas');
     ctx.putImageData(new ImageData(warpBrows(warp(source.getContext('2d').getImageData(0,0,W,H).data,v,mouth),brows),W,H),0,0);return canvas;}};
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>20000||/<\/script/i.test(source))throw Error('invalid_expression_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);
   if(idx<0)throw Error('rc121_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc121_anchor_mismatch '+a);body=body.replace(a,b);}
   one('registeredDepthEnabled=false;','registeredDepthEnabled=false,registeredExpression=null,registeredExpressionState=[0,0,0,0],registeredBrows=[0,0];');
   one('let image=registeredFace.render(imgs[1],...registeredFaceState);','let image=registeredFace.render(imgs[1],...registeredFaceState);\n  if(registeredExpressionState.some(x=>x!==0)||registeredBrows.some(x=>x!==0)){if(!registeredExpression)registeredExpression=globalThis.ZoeExpressionCandidate.create();image=registeredExpression.render(image,registeredExpressionState,registeredFaceState[4],registeredBrows);}');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];','    registeredExpressionState=validFace(msg.face)&&globalThis.ZoeExpressionCandidate.valid(msg.expression)?msg.expression.slice():[0,0,0,0];\n    registeredBrows=validFace(msg.face)&&globalThis.ZoeExpressionCandidate.validBrows(msg.brows)?msg.brows.slice():[0,0];\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 // RC123: animation-only mapping of existing app activity and affect signals.
 function createConversationMood(now){
   const mood=createMood(now);
   const mapping=Object.freeze({calm:'neutral',curious:'curious',playful:'happy',excited:'happy',concerned:'concerned',tired:'neutral'});
   let affect=null,expires=-Infinity,last=null;
   function clear(){affect=null;expires=-Infinity;last=null;mood.reset();}
   function report(value){const t=now();if(!Object.hasOwn(mapping,value)||!Number.isFinite(t)){affect=null;expires=-Infinity;return false;}affect=mapping[value];expires=t+5000;return true;}
   function step(activity,enabled){
     const t=now();
     if(!enabled||!Number.isFinite(t)){clear();return {expression:[0,0,0,0],brows:[0,0]};}
     if(last!==null&&(t<last||t-last>500))clear();
     last=t;
     if(t>=expires){affect=null;expires=-Infinity;}
     const base={idle:'neutral',listening:'curious',thinking:'focused',working:'focused',speaking:'neutral'};
     const name=affect??(Object.hasOwn(base,activity)?base[activity]:'neutral');
     return mood.step(name,activity==='speaking'?.35:.55,true);
   }
   return Object.freeze({report,step,clear});
 }
 function attachLive(h){
   const marker='<script>\nconst layers=',idx=h.indexOf(marker);
   if(idx<0||h.split(marker).length!==2)throw Error('rc123_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc123_anchor '+a);body=body.replace(a,b);}
   one('let registeredFace=null, registeredFaceState=null;',
       'let registeredFace=null, registeredFaceState=null, liveExpression=null, liveExpressionState=[0,0,0,0],liveBrows=[0,0];');
   one('const image=registeredFace.render(imgs[1],...registeredFaceState);',
       'let image=registeredFace.render(imgs[1],...registeredFaceState);\n  if(globalThis.ZoeExpressionCandidate&&(liveExpressionState.some(x=>x!==0)||liveBrows.some(x=>x!==0))){try{if(!liveExpression)liveExpression=globalThis.ZoeExpressionCandidate.create();image=liveExpression.render(image,liveExpressionState,registeredFaceState[4],liveBrows);}catch(_){liveExpression=null;}}');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];',
       '    const ex=globalThis.ZoeExpressionCandidate;\n    liveExpressionState=validFace(msg.face)&&ex?.valid(msg.expression)?msg.expression.slice():[0,0,0,0];\n    liveBrows=validFace(msg.face)&&ex?.validBrows(msg.brows)?msg.brows.slice():[0,0];\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   const ready="type:'ready',token";
   if(body.split(ready).length!==3)throw Error('rc123_ready_anchor');
   body=body.replaceAll(ready,ready+",expressionReady:typeof globalThis.ZoeExpressionCandidate?.create==='function'");
   return h.slice(0,idx)+'<script src="/web/zoe-expression-candidate.js"></'+'script>\n'+body;
 }
 return Object.freeze({valid,warp,validBrows,warpBrows,emotionalPreset,createMood,createConversationMood,create,attach,attachLive});
});
