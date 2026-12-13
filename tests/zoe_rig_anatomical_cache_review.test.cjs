'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-anatomical-cache-review.js');
test('byte-limited LRU cache preserves exact key identity and evicts oldest',()=>{
 const c=api.create(10);assert.equal(c.get('a'),null);
 assert.equal(c.put('a',{id:1},4),true);c.put('b',{id:2},4);assert.equal(c.get('a').id,1);
 c.put('c',{id:3},4);assert.equal(c.get('b'),null);assert.equal(c.get('a').id,1);
 assert.equal(c.status().bytes,8);assert.equal(c.status().evictions,1);
 assert.equal(c.put('a',{id:4},11),false);assert.equal(c.get('a').id,1);
 c.put('a',{id:5},2);assert.equal(c.status().bytes,6);assert.equal(c.get('a').id,5);
 c.clear();assert.equal(c.status().bytes,0);assert.equal(c.status().entries,0);
 assert.equal(c.status().activationAllowed,false);
});
test('dependency key changes when any raster input changes',()=>{
 const base={idx:3,origin:{x:425,y:260},world:{x:425,y:260},angle:0,anchors:[1,2],pose:[0,0],configuration:'a',nonzero:true};
 const k=api.key(base);
 for(const [field,value] of Object.entries({idx:4,origin:{x:426,y:260},world:{x:426,y:260},angle:.01,anchors:[1,3],pose:[0,1],configuration:'b',nonzero:false}))assert.notEqual(api.key({...base,[field]:value}),k);
 assert.equal(api.key({...base}),k);
});
