/* Coordinate-space adapter for eventual world-planted Zoe v5.10 feet.
 * Inputs are detached ZoeGaitPose world endpoints, room layout metrics, and
 * the scaled 700x1000 frame. Never mutates the running avatar.
 */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports) module.exports=api;
  else root.ZoeV510FootTargets=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const W=700,H=1000;
  const point=p=>p&&typeof p==='object'&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  function toCanvas(world,layout,frame,project){
    if(!world||!Number.isFinite(world.x)||!Number.isFinite(world.depth)
       ||!layout||![layout.ox,layout.oy,layout.fit].every(Number.isFinite)
       ||layout.fit<=0||!frame||![frame.left,frame.top,frame.scale].every(Number.isFinite)
       ||frame.scale<=0||typeof project!=='function')return null;
    let projected;
    try{projected=project({x:world.x,depth:world.depth});}
    catch(_){return null;}
    if(!point(projected))return null;
    const screen={x:layout.ox+projected.x*layout.fit,
                  y:layout.oy+projected.y*layout.fit};
    const local={x:(screen.x-frame.left)/frame.scale,
                 y:(screen.y-frame.top)/frame.scale};
    if(!point(local)||local.x< -W||local.x>W*2||local.y< -H||local.y>H*2)return null;
    return {x:Math.round(local.x*100)/100,y:Math.round(local.y*100)/100};
  }
  function targets(snapshot,frame,project){
    const l=snapshot?.pose?.left,r=snapshot?.pose?.right;
    const layout=snapshot?.presence?.layout;
    if(!l||!r||typeof l.contact!=='boolean'||typeof r.contact!=='boolean')return null;
    const left=toCanvas(l.world,layout,frame,project);
    const right=toCanvas(r.world,layout,frame,project);
    if(!left||!right)return null;
    return {left:{contact:l.contact,point:left},
            right:{contact:r.contact,point:right}};
  }
  // Parent-side guard. Never emit stale or unbounded target positions.
  function validTargets(t){
    return !!t&&['left','right'].every(side=>{
      const item=t[side],p=item?.point;
      return item&&typeof item.contact==='boolean'
        &&point(p)&&p.x>=-W&&p.x<=W*2&&p.y>=-H&&p.y<=H*2;
    });
  }
  return Object.freeze({toCanvas,targets,validTargets,WIDTH:W,HEIGHT:H});
});
