/* Zoe v5.10 root compensation: keep one planted ankle still in sprite
 * coordinates while the opposite leg swings. Does NOT compensate world travel.
 * Scripts runs only inside a SHA-verified, sandboxed v5.10 source document.
 */
(function(root, factory) {
  const api=factory();
  if (typeof module==='object' && module.exports) module.exports=api;
  else { root.ZoeV510FootLock=api; api.attach(root); }
})(typeof globalThis!=='undefined'?globalThis:this, function() {
  'use strict';
  const CHANNEL='zoeos-primary-v510';
  const MAX_ROOT_SHIFT_PX=36;
  const MAX_ROOT_STEP_PX=7;
  // Calibrated from SHA-pinned 700x1000 source PNGs: lower alpha band
  // centroids minus the authoring ankle pivots at (300,890) and (400,890).
  // These are visible-sole proxies, not verified anatomical ground contacts.
  const SOLE_FROM_ANKLE=Object.freeze({
    L:Object.freeze({x:.33,y:54.60}),
    R:Object.freeze({x:-5.19,y:56.76})
  });
  const KEYS=['sl','el','sr','er','hl','kl','hr','kr'];
  const finitePoint=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  const finitePose=p=>p&&typeof p==='object'&&!Array.isArray(p)
    && Object.keys(p).length===KEYS.length
    && KEYS.every(k=>Object.prototype.hasOwnProperty.call(p,k)
      && Number.isFinite(p[k])&&Math.abs(p[k])<=65);
  function chooseSupport(contacts, current=null) {
    if (!contacts || typeof contacts.left!=='boolean'
        || typeof contacts.right!=='boolean') return null;
    if (current==='L'&&contacts.left) return 'L';
    if (current==='R'&&contacts.right) return 'R';
    return contacts.left?'L':contacts.right?'R':null;
  }
  function boundedShift(anchor, raw, limit=MAX_ROOT_SHIFT_PX) {
    if (!finitePoint(anchor)||!finitePoint(raw))return {x:0,y:0};
    const x=anchor.x-raw.x,y=anchor.y-raw.y;
    const dist=Math.hypot(x,y);
    const factor=dist>limit?limit/dist:1;
    return {x:x*factor,y:y*factor};
  }
  function soleProxy(side, angles, ankle) {
    if(!SOLE_FROM_ANKLE[side]||!finitePose(angles)||!finitePoint(ankle)) return null;
    const angle=(angles[side==='L'?'hl':'hr'] + angles[side==='L'?'kl':'kr'])*Math.PI/180;
    const offset=SOLE_FROM_ANKLE[side], co=Math.cos(angle), si=Math.sin(angle);
    return {x:ankle.x+offset.x*co-offset.y*si,
            y:ankle.y+offset.x*si+offset.y*co};
  }
  function validProjectedTargets(targets, contacts) {
    return !!targets && !!contacts
      && ['left','right'].every(side=>{
        const entry=targets[side], point=entry?.point;
        return entry && typeof entry.contact==='boolean'
          && entry.contact===contacts[side] && finitePoint(point)
          && point.x>=-700 && point.x<=1400 && point.y>=-1000 && point.y<=2000;
      });
  }
  function rootForProjectedSole(raw, proxy, target, previous={x:0,y:0}) {
    if(!finitePoint(raw)||!finitePoint(proxy)||!finitePoint(target)) return null;
    const old=finitePoint(previous) ? previous : {x:0,y:0};
    const desired=boundedShift(target,proxy);
    const step=boundedShift(desired,old,MAX_ROOT_STEP_PX);
    const next=boundedShift({x:old.x+step.x,y:old.y+step.y},{x:0,y:0});
    const residual=Math.hypot(target.x-proxy.x-next.x,target.y-proxy.y-next.y);
    return {offset:next,desiredErrorPx:Math.round(Math.hypot(target.x-proxy.x,target.y-proxy.y)*100)/100,
            residualPx:Math.round(residual*100)/100,
            saturated:Math.hypot(target.x-proxy.x,target.y-proxy.y)>MAX_ROOT_SHIFT_PX};
  }
  function attach(win) {
    if (!win || typeof win.addEventListener!=='function') return;
    let token=null,lastSide=null;
    win.addEventListener('message',event=>{
      if(event.source!==win.parent)return;
      const msg=event.data;
      if (!msg||msg.channel!==CHANNEL||msg.version!==1)return;
      if(msg.type==='init') {
        if(typeof msg.token==='string'&&/^[a-zA-Z0-9_-]{20,96}$/.test(msg.token))
          token=msg.token;
        return;
      }
      if(msg.type!=='pose'||!token||msg.token!==token||!finitePose(msg.pose))return;
      // The upstream v5.10 receiver runs before this handler. If its frame
      // throttle rejected the pose, do not update contact from a future pose.
      if(KEYS.some(k=>Math.abs(vals[k]-msg.pose[k])>0.001))return;
      const checkbox=document.getElementById('applyFootLock');
      if(!checkbox||typeof footForwardKinematics!=='function'
          ||typeof draw!=='function')return;
      const side=chooseSupport(msg.contacts,lastSide);
      if(!side) {
        if(checkbox.checked){
          checkbox.checked=false;
          footLockAnchor=null;
          lastSide=null;
          draw();
        }
        return;
      }
      const raw=footForwardKinematics(side,vals);
      if(!finitePoint(raw))return;
      // The parent converts planted world endpoints to native frame pixels.
      // Never mistake a *sole* target for this renderer's *ankle* pivot.
      const world=validProjectedTargets(msg.targets,msg.contacts);
      const selected=world ? msg.targets[side==='L'?'left':'right'].point : null;
      const proxy=selected ? soleProxy(side,vals,raw) : null;
      const previous=checkbox.checked&&footLockAnchor
        ? appliedRootOffset():{x:0,y:0};
      const correction=proxy&&selected
        ? rootForProjectedSole(raw,proxy,selected,previous) : null;
      if(correction){
        footLockAnchor={side,x:raw.x+correction.offset.x,y:raw.y+correction.offset.y};
        // This measures a kinematic proxy, not actual rendered sole motion.
        win.ZoeV510FootLockMetrics=Object.freeze({mode:'projected_sole_proxy',
          support:side,residualPx:correction.residualPx,
          desiredErrorPx:correction.desiredErrorPx,saturated:correction.saturated});
      } else {
        if(lastSide!==side||!footLockAnchor||!checkbox.checked){
          const carry=boundedShift({x:raw.x+previous.x,y:raw.y+previous.y},raw);
          footLockAnchor={side,x:raw.x+carry.x,y:raw.y+carry.y};
        }
        const delta=boundedShift(footLockAnchor,raw);
        footLockAnchor={side,x:raw.x+delta.x,y:raw.y+delta.y};
        win.ZoeV510FootLockMetrics=Object.freeze({mode:'contact_only',
          support:side,residualPx:null,desiredErrorPx:null,saturated:false});
      }
      lastSide=side;
      checkbox.checked=true;
      draw();
    });
  }
  return Object.freeze({chooseSupport,boundedShift,soleProxy,validProjectedTargets,rootForProjectedSole,attach,MAX_ROOT_SHIFT_PX,MAX_ROOT_STEP_PX,SOLE_FROM_ANKLE});
});
