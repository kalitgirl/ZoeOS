/* Coordinates existing planners; no DOM writes or rig execution. */
(function(root,factory){
  if(typeof module==='object'&&module.exports) module.exports=factory(require('./ui-reach.js'),require('./ui-surfaces.js'),require('./ui-occlusion.js'));
  else root.ZoeUIInteraction=factory(root.ZoeUIReach,root.ZoeUISurfaces,root.ZoeUIOcclusion);
})(typeof globalThis!=='undefined'?globalThis:this,function(reach,surfaces,occlusion){
  'use strict';
  function plan({action,avatar,viewport,panels=[],surface,arm,target,depth='behind',reducedMotion=false}={}){
    const result=(status,details={})=>({status,...details,executionAuthorized:false});
    if(!['observe','reach','stand'].includes(action)||typeof reducedMotion!=='boolean') throw new Error('invalid_interaction');
    if(reducedMotion)return result('neutral',{reason:'reduced_motion'});
    if(!reach?.plan||!surfaces?.plan||!occlusion?.plan)return result('blocked',{reason:'planner_unavailable'});
    const visibility=occlusion.plan({avatar,viewport,panels,depth});
    if(action==='stand'){
      const destination=surfaces.plan({viewport,surface,obstacles:panels.filter(p=>p.protected),bodyWidth:avatar.width,bodyHeight:avatar.height,preferredX:avatar.left+avatar.width/2});
      if(destination.status!=='ready')return result('blocked',{reason:destination.reason});
      const next={left:destination.bounds.left,top:destination.bounds.top,width:avatar.width,height:avatar.height};
      const nextVisibility=occlusion.plan({avatar:next,viewport,panels,depth});
      if(nextVisibility.status!=='ready')return result('blocked',{reason:nextVisibility.reason});
      const arrived=Math.abs(next.left-avatar.left)<.5&&Math.abs(next.top-avatar.top)<.5;
      return result(arrived?'ready':'reposition_required',{destination:destination.feet,visibility:nextVisibility,gesture:arrived?'stand':'idle'});
    }
    if(visibility.status!=='ready')return result('reposition_required',{reason:visibility.reason});
    if(action==='observe')return result('ready',{visibility,gesture:'idle'});
    if(!target||!Number.isFinite(target.x)||!Number.isFinite(target.y))throw new Error('invalid_target');
    if(target.x<viewport.left||target.x>viewport.left+viewport.width||target.y<viewport.top||target.y>viewport.top+viewport.height)return result('blocked',{reason:'target_outside_viewport'});
    const pose=reach.plan({...arm,target});
    if(pose.status!=='ready')return result(pose.status,{reason:pose.reason,attention:target});
    return result('ready',{visibility,attention:target,pose,gesture:'point'});
  }
  return Object.freeze({plan});
});
