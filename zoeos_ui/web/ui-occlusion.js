/* Pure viewport occlusion planning. No DOM mutations or renderer activation. */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.ZoeUIOcclusion=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  function rect(r){
    if(!r||![r.left,r.top,r.width,r.height].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000)||r.width<=0||r.height<=0) throw new Error('invalid_occlusion_rect');
    return {left:r.left,top:r.top,right:r.left+r.width,bottom:r.top+r.height};
  }
  const area=r=>(r.right-r.left)*(r.bottom-r.top);
  function intersect(a,b){
    const r={left:Math.max(a.left,b.left),top:Math.max(a.top,b.top),right:Math.min(a.right,b.right),bottom:Math.min(a.bottom,b.bottom)};
    return r.right>r.left&&r.bottom>r.top?r:null;
  }
  function subtract(a,b){
    const i=intersect(a,b); if(!i)return [a];
    return [{...a,bottom:i.top},{...a,top:i.bottom},
      {left:a.left,right:i.left,top:i.top,bottom:i.bottom},
      {left:i.right,right:a.right,top:i.top,bottom:i.bottom}].filter(r=>r.right>r.left&&r.bottom>r.top);
  }
  function plan({avatar,viewport,panels=[],depth='behind',minVisible=.35}={}){
    const body=rect(avatar),view=rect(viewport);
    if(!Array.isArray(panels)||panels.length>32||!['behind','front'].includes(depth)||!Number.isFinite(minVisible)||minVisible<=0||minVisible>1)throw new Error('invalid_occlusion_options');
    const masks=panels.map(p=>{if(typeof p?.protected!=='boolean')throw new Error('invalid_panel_policy');return {bounds:rect(p),protected:p.protected};});
    const clipped=intersect(body,view); let pieces=clipped?[clipped]:[];
    for(const mask of masks){
      if(depth==='front'&&!mask.protected)continue;
      pieces=pieces.flatMap(p=>subtract(p,mask.bounds));
      if(pieces.length>256)return {status:'reposition_required',reason:'complex_mask',visibleRects:[],executionAuthorized:false};
    }
    const fraction=pieces.reduce((n,p)=>n+area(p),0)/area(body);
    if(fraction<minVisible)return {status:'reposition_required',reason:'insufficient_visibility',visibleFraction:fraction,visibleRects:[],executionAuthorized:false};
    return {status:'ready',depth,visibleFraction:fraction,visibleRects:pieces.map(p=>({left:p.left-body.left,top:p.top-body.top,width:p.right-p.left,height:p.bottom-p.top})),executionAuthorized:false};
  }
  return Object.freeze({plan});
});
