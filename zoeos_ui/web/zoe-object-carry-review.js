/* RC153: review-only rigid hand-relative sphere attachment lifecycle.
 * Kinematic attachment, not force closure. No obstacles, palm, gravity or UI actions. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeObjectCarryReview=api;})(globalThis,function(){
 'use strict';
 const copy=x=>JSON.parse(JSON.stringify(x)),rad=Math.PI/180;
 function validFrame(f){return !!f&&Array.isArray(f.position)&&f.position.length===3&&f.position.every(x=>Number.isFinite(x)&&Math.abs(x)<=5)&&Number.isFinite(f.yaw)&&Math.abs(f.yaw)<=180&&(f.roll===undefined||Number.isFinite(f.roll)&&Math.abs(f.roll)<=180);}
 function transform(p,f){
   if(!validFrame(f)||!Array.isArray(p)||p.length!==3||!p.every(Number.isFinite))throw Error('invalid_transform');
   const a=f.yaw*rad,c=Math.cos(a),s=Math.sin(a);
   const x=p[0]*c+p[2]*s,y=p[1],z=-p[0]*s+p[2]*c,b=(f.roll??0)*rad,C=Math.cos(b),S=Math.sin(b);return [f.position[0]+x*C-y*S,f.position[1]+x*S+y*C,f.position[2]+z];
 }
 function inverse(p,f){
   if(!validFrame(f)||!Array.isArray(p)||p.length!==3||!p.every(Number.isFinite))throw Error('invalid_transform');
   const a=f.yaw*rad,c=Math.cos(a),s=Math.sin(a),b=(f.roll??0)*rad,C=Math.cos(b),S=Math.sin(b),dx=p[0]-f.position[0],dy=p[1]-f.position[1],x=dx*C+dy*S,y=-dx*S+dy*C,z=p[2]-f.position[2];
   return [x*c-z*s,y,x*s+z*c];
 }
 function create(sk,author,occ,contact,sweep,grasp,side='L'){
   if(!['L','R'].includes(side))throw Error('invalid_side');
   const origin={position:[0,0,0],yaw:0};
   let state={phase:'idle',pose:sk.neutral(),frame:copy(origin),localObject:null,worldObject:null,progress:0},release=null;
   const snapshot=()=>({...copy(state),side,activationAllowed:false});
   const reject=reason=>({accepted:false,reason,state:snapshot()});
   const accept=()=>({accepted:true,state:snapshot()});
   function attach(o,options={}){
     if(state.phase!=='idle')return reject('not_idle');
     if(!grasp.valid(o))return reject('invalid_object');
     // Recompute approach; do not trust caller-provided certificates.
     const r=grasp.plan(sk,author,occ,contact,sweep,state.pose,o,side,options);
     if(!r.accepted||!grasp.evaluate(sk,author,occ,contact,r.grip.pose,o,side).accepted)return reject('grasp_not_certified');
     state={...state,phase:'attached',pose:copy(r.grip.pose),localObject:copy(o),worldObject:{center:transform(o.center,state.frame),radius:o.radius}};
     return {...accept(),approach:copy(r.waypoints),certificates:copy(r.legs)};
   }
   function carry(frame){
     if(state.phase!=='attached')return reject('not_attached');
     if(!validFrame(frame))return reject('invalid_frame');
     // Common rigid transform preserves relative capsule clearance.
     // No joint changes are permitted while attached.
     if(!grasp.evaluate(sk,author,occ,contact,state.pose,state.localObject,side).accepted)return reject('grip_invalid');
     state={...state,frame:copy(frame),worldObject:{center:transform(state.localObject.center,frame),radius:state.localObject.radius}};
     return accept();
   }
   function beginRelease(options={}){
     if(state.phase!=='attached')return reject('not_attached');
     const target=sk.neutral(),a=sweep.certify(sk,author,occ,contact,state.pose,target,side,options),b=grasp.certifyObject(sk,author,occ,contact,sweep,state.pose,target,state.localObject,side,options);
     if(!a.certified||!b.certified)return reject('release_not_certified');
     release={from:copy(state.pose),to:target};
     state={...state,phase:'releasing',progress:0};
     return {...accept(),certificates:{hand:a,object:b}};
   }
   function advanceRelease(t){
     if(state.phase!=='releasing'||!release)return reject('not_releasing');
     if(!Number.isFinite(t)||t<state.progress||t>1)return reject('invalid_progress');
     const p=contact.mix(sk,release.from,release.to,t),r=grasp.evaluate(sk,author,occ,contact,p,state.localObject,side);
     if(!r.handSafe||!r.objectSafe)return reject('release_sample_invalid');
     state={...state,pose:p,progress:t,phase:t===1?'released':'releasing'};
     if(t===1){release=null;state.localObject=null;}
     return accept();
   }
   function reset(){release=null;state={phase:'idle',pose:sk.neutral(),frame:copy(origin),localObject:null,worldObject:null,progress:0};return snapshot();}
   return Object.freeze({snapshot,attach,carry,beginRelease,advanceRelease,reset});
 }
 return Object.freeze({validFrame,transform,inverse,create});
});
