/* RC146: strictly representable subset of five-digit poses.
 * The existing hand texture has two movable regions, not five separate digits.
 * No approximation of flexion, pinch, grasp or unequal finger spread. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeHandBindingReview=api;})(globalThis,function(){
 'use strict';
 const reject=reason=>({supported:false,reason,angles:null});
 function project(skeleton,pose,side){
   if(!['L','R'].includes(side)||!skeleton.valid(pose))return reject('invalid_pose');
   const rest=skeleton.neutral(),names=skeleton.names;
   if(names.some(n=>pose[n].flex.some(a=>a!==0)))return reject('depth_flexion_not_bound');
   const offset=n=>pose[n].spread-rest[n].spread;
   const group=offset('index');
   if(names.slice(1).some(n=>Math.abs(offset(n)-group)>1e-9))return reject('independent_finger_artwork_missing');
   // Source screen-left hand is mirrored relative to the canonical skeletal
   // left thumb. Spread about +y becomes an in-plane image rotation.
   const sign=side==='L'?1:-1,thumb=sign*offset('thumb'),fingers=sign*group;
   if(Math.abs(thumb)>3||Math.abs(fingers)>4)return reject('outside_texture_limits');
   return {supported:true,reason:'two_region_in_plane_only',angles:[thumb||0,fingers||0]};
 }
 function smallPose(skeleton,side,thumb,fingers){
   if(!['L','R'].includes(side)||![thumb,fingers].every(Number.isFinite)||Math.abs(thumb)>3||Math.abs(fingers)>4)throw Error('invalid_texture_pose');
   const p=skeleton.neutral(),sign=side==='L'?1:-1;
   p.thumb.spread+=sign*thumb;
   for(const n of skeleton.names.slice(1))p[n].spread+=sign*fingers;
   return p;
 }
 function sourceHand(verifiedSource,side){
   if(typeof verifiedSource!=='string'||!['L','R'].includes(side))throw Error('invalid_source');
   const line=verifiedSource.split('\n').find(x=>x.startsWith('const layers='));
   if(!line)throw Error('missing_layers');
   const layers=JSON.parse(line.slice(13,line.lastIndexOf(']')+1)),l=layers[side==='L'?8:7],w=side==='L'?{x:240,y:500}:{x:465,y:500};
   const expected=side==='L'?[218,497,44,88]:[444,497,39,86];
   if(!l||![l.x,l.y,l.w,l.h].every((v,i)=>v===expected[i])||typeof l.data!=='string'||!/^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(l.data))throw Error('unregistered_hand');
   return {layer:l,wrist:w};
 }
 return Object.freeze({project,smallPose,sourceHand});
});
