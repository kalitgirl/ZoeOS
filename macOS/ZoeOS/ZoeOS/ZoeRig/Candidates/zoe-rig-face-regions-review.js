/* RC165: separate eye/lash and mouth texture evaluation for isolated v12.93 review.
 * Exact original eye and mouth kernels; no full-body rendering bypass. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigFaceRegionsReview=factory();})(globalThis,function(){
 'use strict';
 const EYE=['lx','ly','lb','lBrow','rx','ry','rb','rBrow'];
 function create({source,width,height,mouthKeys,eyeKernel,mouthKernel}){
  if(!(source instanceof Uint8ClampedArray)||source.length!==width*height*4||width<118||height<140||typeof eyeKernel!=='function'||typeof mouthKernel!=='function'||!Array.isArray(mouthKeys))throw Error('invalid_texture');
  const base=new Uint8ClampedArray(source),eye=new Uint8ClampedArray(base),out=new Uint8ClampedArray(base);
  let eKey=null,mKey=null,eyeRuns=0,mouthRuns=0,hits=0;
  function update(face){
   const keys=[...EYE,...mouthKeys];if(!keys.every(k=>Number.isFinite(face?.[k])))throw Error('invalid_face');
   const q=Object.fromEntries(keys.map(k=>[k,Math.round(face[k]*32)/32]));
   const ek=EYE.map(k=>q[k]).join(','),mk=mouthKeys.map(k=>q[k]).join(',');
   if(ek===eKey&&mk===mKey){hits++;return out;}
   if(ek!==eKey){
    eye.set(base);eyeKernel(q,base,eye,width,height);eyeRuns++;
    // Only the eye rows can change; initialise output from eye texture.
    out.set(eye);eKey=ek;mKey=null;
   }
   // Mouth and cheek kernel writes rows 103..139, disjoint from eye rows 53..100.
   const a=103*width*4,b=140*width*4;
   out.set(eye.subarray(a,b),a);
   mouthKernel(q,base,out,width,height);mouthRuns++;mKey=mk;
   return out;
  }
  return Object.freeze({update,status:()=>({eyeRuns,mouthRuns,hits,bytes:base.byteLength+eye.byteLength+out.byteLength,activationAllowed:false})});
 }
 return Object.freeze({create});
});
