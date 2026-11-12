/* Head and eye aim policy; semantic targets only, no unsupported v5 joint writes. */
(function(root,factory){
  if(typeof module==='object'&&module.exports) module.exports=factory();
  else root.ZoeGazePolicy=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
  const finite=x=>typeof x==='number'&&Number.isFinite(x);
  function pointerTarget(clientX,clientY,rect){
    if(!finite(clientX)||!finite(clientY)||!rect||
       ![rect.left,rect.top,rect.width,rect.height].every(finite)||
       rect.width<=0||rect.height<=0) return null;
    if(clientX<rect.left||clientX>rect.left+rect.width||
       clientY<rect.top||clientY>rect.top+rect.height) return null;
    return Object.freeze({
      x:clamp((clientX-rect.left)/rect.width*2-1,-1,1),
      y:clamp((clientY-rect.top)/rect.height*2-1,-1,1)
    });
  }
  function target(x,y,{attending=false,reducedMotion=false}={}){
    if(reducedMotion)return Object.freeze({headYaw:0,headPitch:0,eyeX:0,eyeY:0});
    const nx=finite(x)?clamp(x,-1,1):0,ny=finite(y)?clamp(y,-1,1):0;
    return Object.freeze({
      headYaw:clamp(nx*(attending?.20:.36),-.36,.36),
      headPitch:clamp(ny*.18,-.18,.18),
      eyeX:clamp(nx*(attending?.72:.58),-.72,.72),
      eyeY:clamp(ny*.62,-.62,.62)
    });
  }
  function smooth(previous,next,dt){
    const alpha=finite(dt)?1-Math.exp(-clamp(dt,0,.1)/.14):0;
    const out={};
    for(const key of ['headYaw','headPitch','eyeX','eyeY']){
      const from=finite(previous?.[key])?previous[key]:0;
      const to=finite(next?.[key])?next[key]:0;
      out[key]=from+(to-from)*alpha;
    }
    return Object.freeze(out);
  }
  return Object.freeze({target,smooth,pointerTarget});
});
