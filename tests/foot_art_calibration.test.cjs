const test=require('node:test');
const assert=require('node:assert/strict');
const {sprites,assess}=require('../zoeos_ui/web/foot-art-calibration.js');
const base={side:'L',blob:sprites.L.blob,roll:.12,contact:true};
test('front-view source does not authorise sagittal pitch',()=>{const p=assess(base);assert.equal(p.status,'calibration_required');assert.equal(p.rotation,null);assert.equal(p.allowMirror,false);});
test('both source feet retain their own calibrated identity',()=>{assert.notEqual(sprites.L.blob,sprites.R.blob);assert.equal(assess({...base,side:'R',blob:sprites.R.blob}).side,'R');assert.equal(assess({...base,side:'R'}).reason,'unverified_sprite');});
test('heel strike and toe-off retained as advisory requests',()=>{for(const roll of [-.08,0,.12])assert.equal(assess({...base,roll}).requestedRoll,roll);});
test('original ankle and sole offsets are immutable',()=>{assert.deepEqual(sprites.L.ankle,{x:300,y:890});assert.deepEqual(sprites.R.soleProxy,{x:-5.19,y:56.76});assert.ok(Object.isFrozen(sprites.L.ankle));});
test('invalid calibration and pose data are rejected',()=>{for(const extra of [{side:'X'},{roll:NaN},{roll:1},{contact:1}])assert.throws(()=>assess({...base,...extra}));});
