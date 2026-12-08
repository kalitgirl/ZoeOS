/* RC120: review-only registered facial composition followed by one depth warp. */
(function(root,factory){
 const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeFaceDepthComposition=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 function create(depth,doc=document){
   if(typeof depth?.warp!=='function'||depth.W!==136||depth.H!==147)throw Error('depth_candidate_unavailable');
   const canvas=doc.createElement('canvas');canvas.width=136;canvas.height=147;
   const ctx=canvas.getContext('2d');if(!ctx)throw Error('depth_canvas_unavailable');
   return {render(source,yaw,pitch){
     if(!depth.valid(yaw,pitch))throw Error('invalid_depth_axes');
     if(!source||source.width!==136||source.height!==147)throw Error('invalid_face_canvas');
     if(yaw===0&&pitch===0)return source;
     const src=source.getContext('2d').getImageData(0,0,136,147);
     ctx.putImageData(new ImageData(depth.warp(src.data,yaw,pitch),136,147),0,0);
     return canvas;
   }};
 }
 function attach(h,depthSource,compositionSource){
   for(const s of [depthSource,compositionSource])if(typeof s!=='string'||s.length>30000||/<\/script/i.test(s))throw Error('invalid_candidate_source');
   function one(a,b){if(h.split(a).length!==2)throw Error('rc120_anchor_mismatch: '+a);h=h.replace(a,b);}
   one('let registeredFace=null, registeredFaceState=null;',
       'let registeredFace=null, registeredFaceState=null,registeredDepth=null,registeredDepthEnabled=false;');
   one('const image=registeredFace.render(imgs[1],...registeredFaceState);',
       'let image=registeredFace.render(imgs[1],...registeredFaceState);\n  if(registeredDepthEnabled&&validAxes(registeredAxes)){if(!registeredDepth)registeredDepth=globalThis.ZoeFaceDepthComposition.create(globalThis.ZoeHeadDepthCandidate);image=registeredDepth.render(image,registeredAxes[1],registeredAxes[2]);}');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];',
       '    registeredDepthEnabled=msg.depthEnabled===true&&validAxes(msg.headAxes)&&validFace(msg.face);\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   // Inject last: the module itself contains the replacement anchor strings.
   const marker='<script>\nconst layers=';
   one(marker,'<script>'+depthSource+'</'+'script><script>'+compositionSource+'</'+'script>\n'+marker);
   return h;
 }
 return Object.freeze({create,attach});
});
