const test=require('node:test');
const assert=require('node:assert/strict');
const {create}=require('../zoeos_ui/web/ui-interaction-sequence.js');
function setup(plans,arrival=true){
  const calls=[];
  const rig={snapshot:()=>({ready:true,presence:{mode:'room'}}),moveToPoint:async()=>{calls.push('walk');return arrival;},stopWalking:()=>calls.push('stop'),setGesture:g=>calls.push(g)};
  return {calls,rig,controller:create({rig,readPlan:()=>plans.shift(),approach:()=>({x:.5,depth:.4})})};
}
const ready={status:'ready',gesture:'point'},move={status:'reposition_required'};
test('walk then replan then point',async()=>{const s=setup([move,ready]);assert.equal((await s.controller.run({ownerAuthorized:true})).status,'gesture_requested');assert.deepEqual(s.calls,['walk','point']);});
test('failed arrival never gestures',async()=>{const s=setup([move,ready],false);assert.equal((await s.controller.run({ownerAuthorized:true})).status,'cancelled');assert.deepEqual(s.calls,['walk']);});
test('changed target blocks point',async()=>{const s=setup([move,{status:'blocked'}]);assert.equal((await s.controller.run({ownerAuthorized:true})).status,'blocked');assert.deepEqual(s.calls,['walk']);});
test('authorization and unsupported stand',async()=>{const s=setup([{status:'ready',gesture:'stand'}]);assert.equal((await s.controller.run()).reason,'authorization_required');assert.equal((await s.controller.run({ownerAuthorized:true})).status,'blocked');assert.deepEqual(s.calls,[]);});
test('abort cancels walking and prevents gesture',async()=>{const calls=[];let resolve;const signal=new AbortController();const rig={snapshot:()=>({ready:true,presence:{mode:'room'}}),moveToPoint:()=>new Promise(r=>{resolve=r;}),stopWalking:()=>{calls.push('stop');resolve(false);},setGesture:g=>calls.push(g)};const c=create({rig,readPlan:()=>move,approach:()=>({x:.5,depth:.4})});const pending=c.run({ownerAuthorized:true,signal:signal.signal});signal.abort();assert.equal((await pending).status,'cancelled');assert.deepEqual(calls,['stop']);});
