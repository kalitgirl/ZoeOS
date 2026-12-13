const assert=require('node:assert/strict');
const arm=require('./zoe-arm-reach-review.js');
const api=require('./zoe-arm-clearance-review.js');
const pose=(shoulder=0,elbow=0,wrist=0)=>({shoulder,elbow,wrist});
const scene={torso:{x:300,y:300,w:90,h:180},obstacles:[],handRadius:20,object:null};
let count=0;
for(const side of ['L','R']){
 const sign=side==='L'?1:-1;
 const a=pose(),b=pose(10*sign,10*sign,0);
 const p=api.plan(side,a,b,scene);
 assert.equal(p.accepted,true);assert.equal(p.activationAllowed,false);count+=2;
 const q=arm.forward(side,b).wrist;
 const block={...scene,obstacles:[{x:q[0]-2,y:q[1]-2,w:4,h:4}]};
 assert.equal(api.plan(side,a,b,block).accepted,false);count++;
 const object={center:[0,0.75,0],radius:.25};
 const w=arm.forward(side,a).wrist;
 const cargoBlock={...scene,object,obstacles:[{x:w[0]-1,y:w[1]+47,w:2,h:2}]};
 assert.equal(api.plan(side,a,a,cargoBlock).reason,'start_obstacle_object');count++;
 assert.equal(api.plan(side,a,pose(-30*sign,-30*sign),scene).accepted,false);count++;
 assert.throws(()=>api.plan(side,a,b,{...scene,handRadius:NaN}),/invalid_scene/);count++;
 assert.throws(()=>api.plan(side,a,b,{...scene,object:{center:[0,0,0],radius:-1}}),/invalid_object/);count++;
}

const start=pose(),target=pose(10,-30,-30);
const obstacle={x:263.9800549846685,y:514.2633092187242,w:4,h:4};
const detourScene={...scene,obstacles:[obstacle]};
assert.equal(api.certify('L',start,target,detourScene).accepted,false);count++;
const detour=api.plan('L',start,target,detourScene);
assert.equal(detour.accepted,true);assert.equal(detour.waypoints.length,3);count+=2;
for(let i=1;i<detour.waypoints.length;i++){
 assert.equal(api.certify('L',detour.waypoints[i-1],detour.waypoints[i],detourScene).accepted,true);count++;
}

console.log('RC155 assertions:',count);
