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
  const KEYS=['sl','el','sr','er','hl','kl','hr','kr'];
  const finitePoint=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  const finitePose=p=>p&&typeof p==='object'&&!Array.isArray(p)
    && KEYS.every(k=>Number.isFinite(p[k])&&Math.abs(p[k])<=65);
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
      if(lastSide!==side||!footLockAnchor||!checkbox.checked){
        const previous=checkbox.checked&&footLockAnchor
          ? appliedRootOffset():{x:0,y:0};
        const carry=boundedShift({x:raw.x+previous.x,y:raw.y+previous.y},raw);
        footLockAnchor={side,x:raw.x+carry.x,y:raw.y+carry.y};
        lastSide=side;
      }
      // Existing v5.10 root correction gets a bounded anchor, preserving the
      // new support foot without allowing runaway whole-body displacement.
      const delta=boundedShift(footLockAnchor,raw);
      footLockAnchor={side,x:raw.x+delta.x,y:raw.y+delta.y};
      checkbox.checked=true;
      draw();
    });
  }
  return Object.freeze({chooseSupport,boundedShift,attach,MAX_ROOT_SHIFT_PX});
});
