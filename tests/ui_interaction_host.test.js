const test=require('node:test');const assert=require('node:assert/strict');
const create=require('../zoeos_ui/web/ui-interaction-host.js');
function setup(){
  const el={id:'content',isConnected:true,getBoundingClientRect:()=>({left:100,top:40,width:40,height:20}),contains:()=>false};
  const avatar={getBoundingClientRect:()=>({left:0,top:0,width:50,height:100})};
  const doc={defaultView:{innerWidth:400,innerHeight:400,getComputedStyle:()=>({visibility:'visible',display:'block',opacity:'1'})},getElementById:id=>id==='content'?el:id==='zoeAvatar'?avatar:null,elementFromPoint:()=>el};
  const seen=[];const planner={plan:p=>{seen.push(p);return {status:'ready',gesture:'point'};}};
  const sequence={create:({readPlan})=>({run:async()=>readPlan()})};
  const host=create({doc,rig:{snapshot(){}},planner,sequence,readArm:()=>({upper:40}),readPanels:()=>[]});
  return {host,el,doc,seen};
}
test('registration and action require explicit authorization',async()=>{const {host}=setup();assert.equal(host.register('content'),false);assert.equal(host.register('content',{ownerAuthorized:true}),true);assert.equal((await host.pointAt('content')).reason,'authorization_required');});
test('measures current target and passes it to planner',async()=>{const {host,el,seen}=setup();host.register('content',{ownerAuthorized:true});el.getBoundingClientRect=()=>({left:120,top:80,width:40,height:20});assert.equal((await host.pointAt('content',{ownerAuthorized:true})).status,'ready');assert.deepEqual(seen[0].target,{x:140,y:90});});
test('disconnected or occluded targets are rejected',async()=>{const {host,el,doc}=setup();host.register('content',{ownerAuthorized:true});el.isConnected=false;assert.equal(host.measure('content'),null);el.isConnected=true;doc.elementFromPoint=()=>({});assert.equal((await host.pointAt('content',{ownerAuthorized:true})).reason,'target_unavailable');});
test('offscreen and hidden targets are rejected',()=>{const {host,el,doc}=setup();host.register('content',{ownerAuthorized:true});el.getBoundingClientRect=()=>({left:500,top:0,width:40,height:20});assert.equal(host.measure('content'),null);el.getBoundingClientRect=()=>({left:100,top:40,width:40,height:20});doc.hidden=true;assert.equal(host.measure('content'),null);});
test('unregister releases target',()=>{const {host}=setup();host.register('content',{ownerAuthorized:true});assert.equal(host.unregister('content'),true);assert.equal(host.measure('content'),null);});
