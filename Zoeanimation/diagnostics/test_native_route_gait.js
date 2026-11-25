'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {createMotion}=require('../../zoeos_ui/web/room-motion');
const a={x:.18,depth:.2},b={x:.82,depth:.2};
const panel={id:'panel',x1:.4,x2:.55,depth1:.1,depth2:.45};
function start(context){
 const motion=createMotion({position:a});
 assert.equal(motion.moveTo({id:1,destination:{...b,movementContext:context}}),true);
 return motion;
}
test('direct certified urgent route runs then replans as walk when panel changes',()=>{
 const m=start({urgency:1,certifiedModes:['walk','run']});
 assert.equal(m.snapshot().gait,'run');
 assert.equal(m.setObstacles([panel]),true);
 assert.equal(m.snapshot().gait,'walk');
 assert.ok(m.snapshot().route.length>2);
});
test('uncertified direct urgent route defaults to walking',()=>{
 assert.equal(start({urgency:1}).snapshot().gait,'walk');
});
test('layout change blocks route with no approved grounded gait',()=>{
 const m=start({urgency:1,certifiedModes:['run']});
 assert.equal(m.setObstacles([panel]),false);
 assert.equal(m.snapshot().status,'blocked');
 assert.equal(m.snapshot().speed,0);
});
test('existing explicitly requested native gait is retained',()=>{
 const m=createMotion({position:a});
 assert.equal(m.moveTo({id:1,destination:{...b,gait:'brisk'}}),true);
 assert.equal(m.snapshot().gait,'brisk');
});
