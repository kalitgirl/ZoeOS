'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const lock=require('../zoeos_ui/web/zoe-v510-foot-lock.js');
const primary=require('../zoeos_ui/web/zoe-v510-primary.js');

test('planted foot selection keeps the existing support until actual liftoff',()=>{
  assert.equal(lock.chooseSupport({left:true,right:true},'R'),'R');
  assert.equal(lock.chooseSupport({left:true,right:true},'L'),'L');
  assert.equal(lock.chooseSupport({left:true,right:false},'R'),'L');
  assert.equal(lock.chooseSupport({left:false,right:true},'L'),'R');
  assert.equal(lock.chooseSupport({left:false,right:false},'L'),null);
  assert.equal(lock.chooseSupport({left:1,right:0},'L'),null);
});

test('root shift stays bounded and never propagates invalid measurements',()=>{
  assert.deepEqual(lock.boundedShift({x:5,y:9},{x:2,y:5}),{x:3,y:4});
  assert.deepEqual(lock.boundedShift(null,{x:2,y:5}),{x:0,y:0});
  const shift=lock.boundedShift({x:150,y:250},{x:0,y:0});
  assert.ok(Math.hypot(shift.x,shift.y)<=lock.MAX_ROOT_SHIFT_PX+1e-10);
});

test('verified art is untouched while iframe-only adapter is added',()=>{
  assert.equal(primary.SOURCE_SHA256.length,64);
  assert.throws(()=>primary.attachFootLockSource('forged'),/structure/);
  const document='<!doctype html><html><body><canvas></canvas></body></html>';
  const patched=primary.attachFootLockSource(document);
  assert.ok(patched.includes('<script src="/web/zoe-v510-foot-lock.js"></script>'));
  assert.equal((patched.match(/zoe-v510-foot-lock\.js/g)||[]).length,1);
  const js=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
  assert.ok(js.includes('const verifiedHTML=await verifySource(win)'));
  assert.ok(js.includes('frame.srcdoc=stagedHTML'));
  assert.ok(js.includes('right:state.feet.right.contact===true'));
});

test('sandbox receiver ignores forged parent, invalid poses, and spoofed tokens',()=>{
  const scripts=[];
  const sandbox={parent:{},addEventListener(type,fn){if(type==='message')scripts.push(fn);}};
  const elements={applyFootLock:{checked:false}};
  let paints=0,anchor=null,angles={sl:0,el:0,sr:0,er:0,hl:0,kl:0,hr:0,kr:0};
  const js=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-foot-lock.js'),'utf8');
  const context={
    ...sandbox,document:{getElementById:key=>elements[key]},
    vals:angles,footForwardKinematics(side,p){return {x:side==='L'?100+p.hl:200+p.hr,y:850};},
    draw(){paints++;},appliedRootOffset(){return {x:0,y:0}},
  };
  // In browsers globalThis and window are the same global object. A Node vm
  // otherwise attaches its UMD receiver to a different object by accident.
  context.window=context;
  Object.defineProperty(context,'footLockAnchor',{get(){return anchor},set(value){anchor=value}});
  vm.runInNewContext(js,context);
  const event=(type,source,pose,token='a'.repeat(40))=>({
    source,data:{channel:'zoeos-primary-v510',version:1,type,token,pose,contacts:{left:true,right:false}}
  });
  const send=e=>scripts.forEach(fn=>fn(e));
  send(event('init',{},angles));assert.equal(paints,0);
  send(event('init',sandbox.parent,angles));
  send(event('pose',{},angles));assert.equal(paints,0);
  send(event('pose',sandbox.parent,angles,'b'.repeat(40)));assert.equal(paints,0);
  send(event('pose',sandbox.parent,{...angles,kl:Infinity}));assert.equal(paints,0);
  send(event('pose',sandbox.parent,angles));assert.equal(paints,1);
  assert.ok(elements.applyFootLock.checked);
  angles.hl=15;
  send(event('pose',sandbox.parent,{...angles}));
  assert.ok(anchor&&Number.isFinite(anchor.x));
  assert.ok(Math.abs(anchor.x-(115))<=lock.MAX_ROOT_SHIFT_PX);
  send({...event('pose',sandbox.parent,{...angles}),data:{
    ...event('pose',sandbox.parent,{...angles}).data,contacts:{left:false,right:false}
  }});
  assert.equal(elements.applyFootLock.checked,false);
});
