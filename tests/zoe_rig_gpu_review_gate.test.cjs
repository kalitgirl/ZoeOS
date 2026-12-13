'use strict';
const assert=require('node:assert/strict'),test=require('node:test');
const gate=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-gpu-review-gate.js');
test('pixel difference counts include alpha and exact equality',()=>{
 const a=Uint8ClampedArray.from([10,20,30,255,1,2,3,4]),b=Uint8ClampedArray.from([12,20,30,250,1,2,3,4]);
 assert.deepEqual(gate.compare(a,b),{pixels:2,changed:1,channels:2,maxDelta:5,sum:7,exact:false});
 assert.equal(gate.compare(a,a).exact,true);
 assert.throws(()=>gate.compare(a,b.slice(0,4)),/invalid_raster/);
});
test('review eligibility requires exact artwork, hardware evidence and verified fallback',()=>{
 const pass={renderer:'ANGLE Metal Intel UHD Graphics',frames:16,exact:16,restored:16,batches:20,fallbackExact:true,contextLost:true};
 assert.equal(gate.assess(pass).reviewEligible,true);
 assert.equal(gate.assess(pass).activationAllowed,false);
 for(const bad of [{renderer:'SwiftShader'},{renderer:''},{exact:15},{restored:15},{batches:0},{fallbackExact:false},{contextLost:false}])assert.equal(gate.assess({...pass,...bad}).reviewEligible,false);
});
