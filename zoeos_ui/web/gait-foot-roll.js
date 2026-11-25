/* Preserve the gait engine's roll signal without guessing sprite orientation. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeGaitFootRoll=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const MAX_ROLL=.6;
  function fromSnapshot(snapshot){
    if(snapshot?.ready!==true||snapshot.paused||snapshot.suspended)return null;
    const feet=snapshot.pose;
    if(!['left','right'].every(side=>{
      const f=feet?.[side];
      return f&&typeof f.contact==='boolean'&&Number.isFinite(f.roll);
    }))return null;
    const result={};
    for(const side of ['left','right']){
      const f=feet[side];
      result[side]={contact:f.contact,roll:Math.max(-MAX_ROLL,Math.min(MAX_ROLL,f.roll))};
    }
    return result;
  }
  return Object.freeze({fromSnapshot,MAX_ROLL});
});
