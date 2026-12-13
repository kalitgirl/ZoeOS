/* RC168: conservative integer-aligned scratch bounds for radial connector masks.
 * No changes to geometry, texture sources, masking order or active renderer. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigRegionalRasterReview=factory();})(globalThis,function(){
 'use strict';
 function bounds(x,y,r,width=700,height=1000){
  if(![x,y,r].every(Number.isFinite)||r<=0||!Number.isSafeInteger(width)||!Number.isSafeInteger(height)||width<1||height<1)throw Error('invalid_bounds');
  const l=Math.max(0,Math.floor(x-r)-2),t=Math.max(0,Math.floor(y-r)-2),right=Math.min(width,Math.ceil(x+r)+2),bottom=Math.min(height,Math.ceil(y+r)+2);
  if(right<=l||bottom<=t)return null;
  return {x:l,y:t,w:right-l,h:bottom-t};
 }
 function create(makeCanvas){
  if(typeof makeCanvas!=='function')throw Error('invalid_factory');
  const canvases=[makeCanvas(),makeCanvas(),makeCanvas()];
  let regions=0,pixels=0,peak=0;
  return Object.freeze({
   prepare(b){
    if(!b||![b.x,b.y,b.w,b.h].every(Number.isSafeInteger)||b.w<1||b.h<1)throw Error('invalid_region');
    for(const c of canvases){if(c.width!==b.w)c.width=b.w;if(c.height!==b.h)c.height=b.h;const g=c.getContext('2d');g.setTransform(1,0,0,1,0,0);g.globalAlpha=1;g.globalCompositeOperation='source-over';g.clearRect(0,0,b.w,b.h);}
    regions++;pixels+=3*b.w*b.h;peak=Math.max(peak,3*b.w*b.h*4);return canvases;
   },
   status:()=>({regions,scratchPixels:pixels,peakNominalBytes:peak,activationAllowed:false})
  });
 }
 return Object.freeze({bounds,create});
});
