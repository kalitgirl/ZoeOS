const test=require('node:test');
const assert=require('node:assert/strict');
const {measure}=require('../zoeos_ui/web/ui-arm-calibration.js');
const base={side:'L',frame:{left:10,top:20,scale:.5},shoulderAngle:0,elbowAngle:0,rootOffset:{x:0,y:0}};
const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
test('default pivots project into screen space',()=>{const p=measure(base);assert.deepEqual(p.shoulder,{x:142.5,y:150});assert.deepEqual(p.wrist,{x:130,y:270});assert.equal(p.liveVerified,false);});
test('both arms preserve bone lengths during rotation',()=>{for(const side of ['L','R']){const p=measure({...base,side,shoulderAngle:40,elbowAngle:-30});assert.ok(Math.abs(distance(p.shoulder,p.elbow)-p.upper)<1e-9);assert.ok(Math.abs(distance(p.elbow,p.wrist)-p.forearm)<1e-9);}});
test('root translation applies equally to all joints',()=>{const a=measure(base),b=measure({...base,rootOffset:{x:12,y:-8}});for(const k of ['shoulder','elbow','wrist']){assert.equal(b[k].x-a[k].x,6);assert.equal(b[k].y-a[k].y,-4);}});
test('invalid and missing frame state rejected',()=>{for(const override of [{side:'X'},{rootOffset:null},{shoulderAngle:66},{frame:{...base.frame,scale:0}}])assert.throws(()=>measure({...base,...override}));});
