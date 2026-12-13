/* RC164: bounded lossless preview cache. No live animation or audio ownership. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigFrameCacheReview=factory();})(globalThis,function(){
 'use strict';
 function create({maxBytes=64*1024*1024,maxFrames=1000}={}){
  if(!Number.isSafeInteger(maxBytes)||maxBytes<=0||!Number.isSafeInteger(maxFrames)||maxFrames<=0)throw Error('invalid_budget');
  let bytes=0,entries=new Map(),revision=0;
  return Object.freeze({
   reset(){entries=new Map();bytes=0;return ++revision;},
   put(token,i,blob){
    if(token!==revision)return false;
    if(!Number.isSafeInteger(i)||i<0||i>=maxFrames||!blob||blob.type!=='image/png'||!Number.isSafeInteger(blob.size)||blob.size<=0)throw Error('invalid_frame');
    const next=bytes-(entries.get(i)?.size??0)+blob.size;
    if(next>maxBytes)throw Error('cache_budget_exceeded');
    entries.set(i,blob);bytes=next;return true;
   },
   get(token,i){return token===revision?entries.get(i)??null:null;},
   status(){return {revision,frames:entries.size,bytes,maxBytes,activationAllowed:false};}
  });
 }
 function indexAt(times,t){
  if(!Array.isArray(times)||times.length===0||!Number.isFinite(t))throw Error('invalid_clock');
  let lo=0,hi=times.length-1;while(lo<hi){const mid=Math.ceil((lo+hi)/2);if(times[mid]<=t)lo=mid;else hi=mid-1;}return lo;
 }
 return Object.freeze({create,indexAt});
});
