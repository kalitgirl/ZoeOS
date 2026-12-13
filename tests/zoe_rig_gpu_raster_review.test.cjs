'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-gpu-raster-review.js');
test('GPU review configurations explicitly control precision and multisampling',()=>{
 assert.deepEqual(api.config('baseline'),{precision:'mediump',antialias:false,activationAllowed:false});
 assert.deepEqual(api.config('highp'),{precision:'highp',antialias:false,activationAllowed:false});
 assert.deepEqual(api.config('msaa'),{precision:'mediump',antialias:true,activationAllowed:false});
 assert.deepEqual(api.config('highp-msaa'),{precision:'highp',antialias:true,activationAllowed:false});
 assert.throws(()=>api.config('unknown'),/invalid_mode/);
});
test('raster summaries preserve changed counts, maximum errors and exact frame count',()=>{
 assert.deepEqual(api.summarize([{pixels:10,changed:2,maxDelta:9},{pixels:30,changed:0,maxDelta:0}]),{frames:2,exact:1,pixels:40,changed:2,changedFraction:.05,maxDelta:9,activationAllowed:false});
 for(const invalid of [[],[{pixels:0,changed:0,maxDelta:0}],[{pixels:1,changed:2,maxDelta:1}],[{pixels:1,changed:0,maxDelta:256}]])assert.throws(()=>api.summarize(invalid),/invalid_comparisons/);
});
