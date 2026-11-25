'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {auditFrame,attach}=require('../../zoeos_ui/web/zoe-v510-knee-audit');
function fixture(){
 const anchors={},rendered={},pose={kl:30,kr:30};
 for(const [s,x] of [['L',300],['R',400]]){
  const hip={x,y:490},knee={x,y:690},ankle={x,y:890};
  Object.assign(anchors,{['hip'+s]:hip,['knee'+s]:knee,['ankle'+s]:ankle});
  rendered[s]={hip,knee,ankle:{x:x-100,y:690+100*Math.sqrt(3)}};
 }
 return {anchors,rendered,pose};
}
test('canonical flex matches both knees',()=>{
 const s=fixture(),m=auditFrame(s.anchors,s.pose,s.rendered);
 for(const leg of Object.values(m)){assert.equal(leg.direction,'match');assert.equal(leg.lengthsPreserved,true);}
});
test('reversed left knee detected',()=>{
 const s=fixture();s.rendered.L.ankle.x=400;
 const m=auditFrame(s.anchors,s.pose,s.rendered);
 assert.equal(m.L.direction,'reversed');assert.equal(m.R.direction,'match');
});
test('neutral request is indeterminate',()=>{
 const s=fixture();s.pose.kl=0;
 assert.equal(auditFrame(s.anchors,s.pose,s.rendered).L.direction,'indeterminate');
});
test('distorted bone and absent data',()=>{
 const s=fixture();s.rendered.R.ankle.y+=30;
 assert.equal(auditFrame(s.anchors,s.pose,s.rendered).R.lengthsPreserved,false);
 assert.equal(auditFrame(s.anchors,s.pose,null),null);
});
test('draw wrapper is read-only and installs once',()=>{
 const s=fixture(),before=JSON.stringify(s),w={draw(){return 42;}};
 assert.equal(attach(w,()=>s),true);assert.equal(attach(w,()=>s),false);
 assert.equal(w.draw(),42);assert.equal(w.ZoeV510KneeAuditMetrics.status,'ok');
 assert.equal(JSON.stringify(s),before);
});
test('audit failure never prevents draw return',()=>{
 const w={draw(){return 12;}};attach(w,()=>{throw Error('missing state');});
 assert.equal(w.draw(),12);assert.equal(w.ZoeV510KneeAuditMetrics.status,'unavailable');
});
