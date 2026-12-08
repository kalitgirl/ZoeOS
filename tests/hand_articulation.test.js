const test=require('node:test');
const assert=require('node:assert/strict');
const {digit,wrist}=require('../zoeos_ui/web/hand-articulation.js');
const base={base:{x:0,y:0},lengths:[30,20,15],flexion:[0,0,0]};
test('straight finger preserves full length',()=>assert.deepEqual(digit(base).tip,{x:65,y:0}));
test('flexed finger preserves every segment',()=>{const p=digit({...base,flexion:[80,100,70]});for(let i=0;i<3;i++)assert.ok(Math.abs(Math.hypot(p.joints[i+1].x-p.joints[i].x,p.joints[i+1].y-p.joints[i].y)-base.lengths[i])<1e-9);});
test('thumb uses two joints and distinct limits',()=>{assert.equal(digit({...base,thumb:true,lengths:[20,15],flexion:[55,80]}).joints.length,3);assert.throws(()=>digit({...base,thumb:true,lengths:[20,15],flexion:[56,80]}));});
test('invalid and excessive flexion rejected',()=>{for(const flexion of [[91,0,0],[0,111,0],[0,0,91],[NaN,0,0],[-1,0,0]])assert.throws(()=>digit({...base,flexion}));});
test('wrist ranges and forearm separation',()=>{assert.equal(wrist({flexion:80,deviation:35}).forearmTwist,0);assert.doesNotThrow(()=>wrist({flexion:-70,deviation:-20}));assert.throws(()=>wrist({flexion:81}));assert.throws(()=>wrist({deviation:-21}));});
