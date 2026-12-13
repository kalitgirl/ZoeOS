/* RC166: opt-in single-entry body-prefix cache for an isolated motion preview.
 * No live ownership or persistent rig state. The host supplies a complete
 * body dependency key and must invalidate on configuration changes. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigFacialCompositorReview=factory();})(globalThis,function(){
 'use strict';
 function key(frame,configuration){
  if(!frame||typeof configuration!=='string'||!frame.face||!frame.motion)throw Error('invalid_frame');
  const {pose,hands,spine,feet,motion,face}=frame;
  return JSON.stringify([configuration,pose,hands,spine,feet,motion,face.tilt,face.yaw,face.pitch]);
 }
 function create(){
  let cached=null,hits=0,misses=0;
  return Object.freeze({
   resolve(k,full,replay){
    if(typeof k!=='string'||typeof full!=='function'||typeof replay!=='function')throw Error('invalid_composite');
    if(cached&&cached.key===k){try{replay(cached.prefix);hits++;return 'reuse';}catch(e){cached=null;throw e;}}
    cached=null;misses++;
    const prefix=full();
    if(prefix)cached={key:k,prefix};
    return 'full';
   },
   clear(){cached=null;},
   status:()=>({hits,misses,activationAllowed:false})
  });
 }
 return Object.freeze({key,create});
});
