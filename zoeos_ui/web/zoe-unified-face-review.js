/* RC132: review-only facial composition reuse. Preserve the existing canvas
 * read/write boundaries (including browser alpha conversion). Cache one exact
 * facial state, never body pose; the body and hair can still redraw independently. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeUnifiedFaceReview=api;})(globalThis,function(){
 'use strict';
 function create({registered,viseme,expression,depthComposition,depth,doc=document}){
   let timedRenderer,visemeRenderer,expressionRenderer,depthRenderer,previous=null;
   let hits=0,misses=0;
   function clear(){previous=null;}
   function render(im,face,manual,timed,expr,brows,axes,depthEnabled){
     if(!im||!im.complete||im.naturalWidth!==136||im.naturalHeight!==147){clear();throw Error('invalid_head_image');}
     if(!Array.isArray(face)||face.length!==5||![0,1,2,3,4].every(i=>Number.isFinite(face[i])&&face[i]>=(i<2?-1:0)&&face[i]<=1)||
       !expression.valid(expr)||!expression.validBrows(brows)||!depth.valid(axes?.[1],axes?.[2])||
       (manual!==null&&!viseme.names.includes(manual))||(timed!==null&&!viseme.validSample(timed))||typeof depthEnabled!=='boolean'){
       clear();throw Error('invalid_unified_face_state');
     }
     // Roll and body pose affect placement, not this local head texture.
     const key=JSON.stringify([face,manual,timed===null?null:[timed.opening,timed.spread,timed.round,timed.upperLip,timed.lowerLip,timed.closed],expr,brows,depthEnabled?axes.slice(1):null]);
     if(previous&&previous.im===im&&previous.src===im.src&&previous.key===key){hits++;return previous.image;}
     clear();misses++;
     let image;
     if(timed!==null){
       if(!timedRenderer)timedRenderer=viseme.createTimedRenderer(doc);
       image=timedRenderer.render(registered,im,face,timed);
     }else{
       image=registered.render(im,...face);
       if(manual!==null){if(!visemeRenderer)visemeRenderer=viseme.create(doc);image=visemeRenderer.render(image,manual);}
     }
     if(expr.some(x=>x!==0)||brows.some(x=>x!==0)){if(!expressionRenderer)expressionRenderer=expression.create(doc);image=expressionRenderer.render(image,expr,face[4],brows);}
     if(depthEnabled){if(!depthRenderer)depthRenderer=depthComposition.create(depth,doc);image=depthRenderer.render(image,axes[1],axes[2]);}
     previous={im,src:im.src,key,image};
     return image;
   }
   return Object.freeze({render,clear,stats:()=>({hits,misses,entries:previous?1:0})});
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>20000||/<\/script/i.test(source))throw Error('invalid_unified_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);
   if(idx<0)throw Error('rc132_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc132_anchor '+a);body=body.replace(a,b);}
   one('registeredTimedRenderer=null;','registeredTimedRenderer=null,unifiedFaceReview=null;');
   const start=body.indexOf('  let image=registeredFace.render(imgs[1],...registeredFaceState);'),end=body.indexOf('  ctx.drawImage(image,layers[1].x,layers[1].y);',start);
   if(start<0||end<start||body.slice(start,end).split('registeredDepth.render').length!==2)throw Error('rc132_draw_anchor');
   body=body.slice(0,start)+
     '  if(!unifiedFaceReview)unifiedFaceReview=globalThis.ZoeUnifiedFaceReview.create({registered:registeredFace,viseme:globalThis.ZoeVisemeCandidate,expression:globalThis.ZoeExpressionCandidate,depthComposition:globalThis.ZoeFaceDepthComposition,depth:globalThis.ZoeHeadDepthCandidate});\n  const image=unifiedFaceReview.render(imgs[1],registeredFaceState,registeredViseme,registeredTimedSample,registeredExpressionState,registeredBrows,registeredAxes,registeredDepthEnabled);\n'+body.slice(end);
   // Clear on invalid face or any failure; do not reuse stale texture on recovery.
   one(' if(!validFace(registeredFaceState))return false;',' if(!validFace(registeredFaceState)){unifiedFaceReview?.clear();return false;}');
   one(' }catch(_){return false;}\n}\n\nconst vals=',' }catch(_){unifiedFaceReview?.clear();return false;}\n}\n\nconst vals=');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({create,attach});
});
