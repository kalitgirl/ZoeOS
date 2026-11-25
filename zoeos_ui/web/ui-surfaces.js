/* Pure screen-space support planner. No DOM writes or renderer execution. */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.ZoeUISurfaces=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const finite=Number.isFinite;
  function rect(r){
    if(!r||![r.left,r.top,r.width,r.height].every(v=>finite(v)&&Math.abs(v)<=100000)||r.width<=0||r.height<=0) throw new Error('invalid_surface_rect');
    return {left:r.left,top:r.top,right:r.left+r.width,bottom:r.top+r.height};
  }
  const overlaps=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
  function plan({viewport,surface,obstacles=[],bodyWidth,bodyHeight,preferredX,reducedMotion=false}={}){
    const view=rect(viewport), s=rect(surface);
    if(![bodyWidth,bodyHeight].every(v=>finite(v)&&v>0&&v<=4096)||!finite(preferredX)||typeof reducedMotion!=='boolean'||!Array.isArray(obstacles)||obstacles.length>128) throw new Error('invalid_surface_options');
    const blockers=obstacles.map(rect);
    const blocked=reason=>({status:'blocked',reason,executionAuthorized:false});
    if(reducedMotion) return blocked('reduced_motion');
    if(surface.support!==true) return blocked('unapproved_support');
    const half=bodyWidth/2, y=s.top;
    const lo=Math.max(s.left,view.left)+half, hi=Math.min(s.right,view.right)-half;
    if(lo>hi||y-bodyHeight<view.top||y>view.bottom) return blocked('insufficient_space');
    const clamp=x=>Math.max(lo,Math.min(hi,x));
    const candidates=[clamp(preferredX),lo,hi];
    for(const b of blockers) candidates.push(clamp(b.left-half),clamp(b.right+half));
    candidates.sort((a,b)=>Math.abs(a-preferredX)-Math.abs(b-preferredX)||a-b);
    for(const x of candidates){
      const bounds={left:x-half,right:x+half,top:y-bodyHeight,bottom:y};
      if(!blockers.some(b=>overlaps(bounds,b))) return {status:'ready',feet:{x,y},bounds,executionAuthorized:false};
    }
    return blocked('protected_content');
  }
  return Object.freeze({plan});
});
