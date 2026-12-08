const test=require('node:test');
const assert=require('node:assert/strict');
const {fromSnapshot}=require('../zoeos_ui/web/gait-foot-roll.js');
const base={ready:true,pose:{left:{contact:true,roll:-.08,world:{x:.3,depth:.2}},right:{contact:false,roll:.12,world:{x:.4,depth:.2}}}};
test('preserve signed roll and contact without exposing coordinates',()=>assert.deepEqual(fromSnapshot(base),{left:{contact:true,roll:-.08},right:{contact:false,roll:.12}}));
test('heel strike and toe-off remain distinct',()=>{const p={...base,pose:{...base.pose,left:{contact:true,roll:.12}}};assert.equal(fromSnapshot(p).left.roll,.12);assert.equal(fromSnapshot(base).left.roll,-.08);});
test('pause suspend and unready omit the packet',()=>{for(const flags of [{paused:true},{suspended:true},{ready:false}])assert.equal(fromSnapshot({...base,...flags}),null);});
test('malformed contact or roll rejects the entire packet',()=>{for(const left of [{contact:true,roll:NaN},{contact:1,roll:0},null])assert.equal(fromSnapshot({...base,pose:{...base.pose,left}}),null);});
test('extreme roll is bounded and inputs are unchanged',()=>{const p={...base,pose:{left:{contact:true,roll:-5},right:{contact:false,roll:5}}};assert.deepEqual(fromSnapshot(p),{left:{contact:true,roll:-.6},right:{contact:false,roll:.6}});assert.equal(p.pose.left.roll,-5);});
