'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-render-isolation-review.js');
test('preview backend remains fixed and disposal prevents further rendering',()=>{
 let disposed=0;
 const c=api.create('cpu',{render:(t,backend)=>({backend,pixels:new Uint8ClampedArray([t,0,0,255])}),dispose:()=>disposed++});
 assert.equal(c.render(1).backend,'cpu');assert.equal(c.status().frames,1);
 assert.throws(()=>c.render(-1),/invalid_render/);assert.throws(()=>c.render(NaN),/invalid_render/);
 c.dispose();c.dispose();assert.equal(disposed,1);assert.throws(()=>c.render(0),/invalid_render/);
 assert.equal(c.status().activationAllowed,false);
});
test('backend mismatch and renderer exception invalidate the isolated realm',()=>{
 for(const render of [()=>({backend:'gpu',pixels:[]}),()=>{throw Error('render_failed');}]){
  let disposed=0;const c=api.create('cpu',{render,dispose:()=>disposed++});
  assert.throws(()=>c.render(0));assert.equal(c.status().active,false);assert.equal(disposed,1);
  assert.throws(()=>c.render(0),/invalid_render/);
 }
 assert.throws(()=>api.create('auto',{}),/invalid_realm/);
});
