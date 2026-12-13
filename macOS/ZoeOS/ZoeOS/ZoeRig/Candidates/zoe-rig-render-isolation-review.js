/* RC172: isolated preview realm lifetime and immutable backend selection.
 * Production activation is explicitly unavailable. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigRenderIsolationReview=factory();})(globalThis,function(){
 'use strict';
 function create(backend,adapter){
  if(!['cpu','gpu'].includes(backend)||!adapter||typeof adapter.render!=='function'||typeof adapter.dispose!=='function')throw Error('invalid_realm');
  let active=true,busy=false,frames=0;
  return Object.freeze({
   render(t){if(!active||busy||!Number.isFinite(t)||t<0)throw Error('invalid_render');busy=true;
    try{const p=adapter.render(t,backend);if(!p||!p.pixels||p.backend!==backend)throw Error('backend_mismatch');frames++;return p;}
    catch(e){active=false;adapter.dispose();throw e;}finally{busy=false;}},
   dispose(){if(active){active=false;adapter.dispose();}},
   status:()=>({backend,active,busy,frames,activationAllowed:false})
  });
 }
 return Object.freeze({create});
});
