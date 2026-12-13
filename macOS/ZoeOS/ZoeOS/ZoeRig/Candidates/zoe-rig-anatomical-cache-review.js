/* RC167: bounded exact-key cache for isolated anatomical connector rasters.
 * Cached images are unmasked; the canonical connector compositor retains
 * mask, opacity, layer order and destination transforms. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigAnatomicalCacheReview=factory();})(globalThis,function(){
 'use strict';
 function create(maxBytes=32*1024*1024){
  if(!Number.isSafeInteger(maxBytes)||maxBytes<1)throw Error('invalid_budget');
  const entries=new Map();let bytes=0,hits=0,misses=0,evictions=0;
  return Object.freeze({
   get(key){if(!entries.has(key)){misses++;return null;}const e=entries.get(key);entries.delete(key);entries.set(key,e);hits++;return e.value;},
   put(key,value,size){if(typeof key!=='string'||!Number.isSafeInteger(size)||size<=0||!value)throw Error('invalid_entry');
    if(size>maxBytes)return false;
    if(entries.has(key)){bytes-=entries.get(key).size;entries.delete(key);}
    while(bytes+size>maxBytes){const k=entries.keys().next().value;bytes-=entries.get(k).size;entries.delete(k);evictions++;}
    entries.set(key,{value,size});bytes+=size;return true;},
   clear(){entries.clear();bytes=0;},
   status(){return {hits,misses,evictions,entries:entries.size,bytes,maxBytes,activationAllowed:false};}
  });
 }
 function key({idx,origin,world,angle,anchors,pose,configuration,nonzero}){
  return JSON.stringify([idx,origin,world,angle,anchors,pose,configuration,nonzero]);
 }
 return Object.freeze({create,key});
});
