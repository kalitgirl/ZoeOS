/* RC127: review-only, acknowledged frame pacing. Audio currentTime
 * remains the source of speech timing; animation frames never advance it. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeReviewFrameClock=api;})(globalThis,function(){
 'use strict';
 function createGate(){
   let seq=0,pending=null,last=-Infinity;
   function reset(){pending=null;last=-Infinity;}
   function next(now,fast){
     if(!Number.isFinite(now)||typeof fast!=='boolean')return null;
     if(pending!==null)return null;
     if(now<last)last=-Infinity;
     if(now-last<(fast?15:80))return null;
     last=now;pending={seq:++seq,at:now};return seq;
   }
   function acknowledge(id){
     if(!pending||id!==pending.seq)return false;
     pending=null;return true;
   }
   function timedOut(now){return pending!==null&&Number.isFinite(now)&&(now<pending.at||now-pending.at>2000);}
   return Object.freeze({next,acknowledge,timedOut,reset});
 }
 function attach(h){
   const marker='<script id="zoeos-primary-receiver">',idx=h.indexOf(marker);
   if(idx<0||h.split(marker).length!==2)throw Error('rc127_receiver_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc127_anchor '+a);body=body.replace(a,b);}
   one('  let last=0;','  let last=-Infinity, lastSequence=0;');
   one('    const now=performance.now();\n    if(now-last<30)return;\n    last=now;',
       '    if(!Number.isSafeInteger(msg.sequence)||msg.sequence<=lastSequence)return;\n    lastSequence=msg.sequence;\n    const now=performance.now();\n    const ack=rendered=>window.parent.postMessage({channel:"zoeos-primary-v510",version:1,type:"frameAck",token,sequence:msg.sequence,rendered},"*");\n    if(now-last<15){ack(false);return;}\n    last=now;');
   one("    try {render();}catch(err){window.parent.postMessage({channel:'zoeos-primary-v510',version:1,type:'failed',token},'*');}",
       "    try {render();ack(true);}catch(err){window.parent.postMessage({channel:'zoeos-primary-v510',version:1,type:'failed',token},'*');}");
   return h.slice(0,idx)+body;
 }
 return Object.freeze({createGate,attach});
});
