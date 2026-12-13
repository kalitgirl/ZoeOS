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


const sk=require('./zoe-five-digit-review.js'), author=require('./zoe-digit-authoring-review.js'),occ=require('./zoe-digit-occlusion-review.js'),contact=require('./zoe-digit-contact-review.js'),sweep=require('./zoe-digit-sweep-review.js'),grasp=require('./zoe-object-grasp-review.js'),carry=require('./zoe-object-carry-review.js');
for(const side of ['L','R']){
 const c=carry.create(sk,author,occ,contact,sweep,grasp,side);
 assert.equal(c.attach(grasp.fixture('small',side)).accepted,true);count++;
 const s=c.snapshot(), sign=side==='L'?1:-1;
 const fullScene={...scene,handRadius:12,handSegments:Object.values(sk.forward(s.pose,s.side)).flatMap(chain=>[[[0,0],chain[0].slice(0,2)],...chain.slice(1).map((q,i)=>[chain[i].slice(0,2),q.slice(0,2)])]),object:s.localObject};
 const p=api.plan(side,pose(),pose(10*sign,10*sign,0),fullScene);
 assert.equal(p.accepted,true);count++;
 for(let i=1;i<p.waypoints.length;i++)for(let j=1;j<=20;j++){
   assert.equal(arm.move(c,side,arm.mix(p.waypoints[i-1],p.waypoints[i],j/20)).accepted,true);count++;
 }
 assert.equal(c.snapshot().phase,'attached');count++;
}
const fingerScene={...scene,handRadius:12,handSegments:[[[0,0],[0,1]]],obstacles:[{x:239,y:559,w:2,h:2}]};
assert.equal(api.plan('L',pose(),pose(),fingerScene).reason,'start_obstacle_finger');count++;

console.log('RC155 assertions:',count);
