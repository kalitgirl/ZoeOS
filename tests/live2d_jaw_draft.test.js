'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {prepareJawDraft}=require('../zoeos_ui/web/live2d-jaw-draft.js');
const neutral={jaw:0,tilt:0,yaw:0,pitch:0};
test('jaw draft has fixed UVs and preserves upper face and neck strip across all sampled poses',()=>{
 const base=prepareJawDraft(neutral);let min=Infinity,max=0,poses=0;
 for(const jaw of [0,.2,.4,.6,.8,1])for(const tilt of [-7,0,7])for(const yaw of [-8,0,8])for(const pitch of [-6,0,6]){
  const q=prepareJawDraft({jaw,tilt,yaw,pitch}),rest=prepareJawDraft({jaw:0,tilt,yaw,pitch});
  assert.equal(q.productionReady,false);assert.equal(q.vertices.length,180);assert.equal(q.triangles.length,308);
  q.vertices.forEach((v,i)=>{
   assert.equal(v.u,base.vertices[i].u);assert.equal(v.v,base.vertices[i].v);assert.equal(v.localX,v.restX);
   if(v.pinned||v.restY>=139||v.restY<=124){assert.equal(v.x,rest.vertices[i].x);assert.equal(v.y,rest.vertices[i].y);}
  });
  min=Math.min(min,q.metrics.minAreaRatio);max=Math.max(max,q.metrics.maxEdgeStrain);poses++;
 }
 assert.equal(poses,162);assert.ok(min>=.6&&max<=.4);return {poses,min,max};
});
test('vertical opening is bounded and inherited lateral movement matches shared head affine transform',()=>{
 const base=prepareJawDraft({...neutral,jaw:1}),q=prepareJawDraft({jaw:1,tilt:7,yaw:8,pitch:6});
 const v=base.vertices.find(v=>v.restX===68&&v.restY===130),r=q.vertices.find(v=>v.restX===68&&v.restY===130);
 assert.equal(v.localY,131.6);assert.equal(v.localX,68);
 const k=Math.PI/180,dx=v.localX+282-350,dy=v.localY+72-214,xx=Math.cos(8*k)*dx+.25*Math.sin(8*k)*dy,yy=Math.cos(6*k)*dy;
 assert.ok(Math.abs(r.x-(350+Math.cos(7*k)*xx-Math.sin(7*k)*yy))<1e-9);
 assert.ok(Math.abs(r.y-(214+Math.sin(7*k)*xx+Math.cos(7*k)*yy))<1e-9);
 assert.equal(base.metrics.maxDisplacement,1.6);
});
test('jaw draft rejects nonfinite or unsupported poses and returns independent snapshots',()=>{
 for(const patch of [{jaw:NaN},{jaw:1.1},{tilt:90},{yaw:-9},{pitch:Infinity}])assert.throws(()=>prepareJawDraft({...neutral,...patch}),/invalid_jaw_draft_pose/);
 const a=prepareJawDraft(neutral);a.vertices[0].x=999;assert.equal(prepareJawDraft(neutral).vertices[0].x,282);
});
