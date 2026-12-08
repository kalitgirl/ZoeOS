/* Calibration for the original front-facing v5.10 foot sprites. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeFootArtCalibration=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const sprites=Object.freeze({
    L:Object.freeze({path:'character/source_art/zoe-v510/aligned/02_foot_screen_left.png',blob:'fa7f451076a2e628bf1f51f0c533b97f78478a6a',ankle:Object.freeze({x:300,y:890}),soleProxy:Object.freeze({x:.33,y:54.60})}),
    R:Object.freeze({path:'character/source_art/zoe-v510/aligned/03_foot_screen_right.png',blob:'8c706acee5cd312938039ac8aebba1761e38bfbe',ankle:Object.freeze({x:400,y:890}),soleProxy:Object.freeze({x:-5.19,y:56.76})})
  });
  function assess({side,blob,roll,contact}={}){
    if(!Object.hasOwn(sprites,side)||!Number.isFinite(roll)||Math.abs(roll)>.6||typeof contact!=='boolean')throw new Error('invalid_foot_art_request');
    if(blob!==sprites[side].blob)return {status:'blocked',reason:'unverified_sprite',rotation:null,rendererVerified:false};
    // The toes are seen from the front; the heel-to-toe axis is foreshortened.
    // Neither a sagittal pitch nor a left/right facing flip is recoverable
    // from a single frontal image by rotating it in the canvas plane.
    return {status:'calibration_required',reason:'front_view_no_sagittal_landmarks',view:'front',side,contact,requestedRoll:roll,rotation:null,allowMirror:false,rendererVerified:false};
  }
  return Object.freeze({sprites,assess});
});
