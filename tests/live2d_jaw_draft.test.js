'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {prepareJawDraft,renderJawDraft}=require('../zoeos_ui/web/live2d-jaw-draft.js');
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

const texture=()=>Uint8ClampedArray.from({length:136*147*4},(_,i)=>i%4===3?255:(i*17)%251);
test('jaw texture raster covers every interior pixel and is exact at neutral',()=>{
 const src=texture(),q=renderJawDraft(neutral,src);
 assert.deepEqual(q.pixels,src);assert.equal(q.metrics.covered,720);assert.equal(q.metrics.changed,0);
 for(const jaw of [.2,.4,.6,.8,1]){
  const a=renderJawDraft({...neutral,jaw},src);
  assert.equal(a.metrics.covered,720);assert.ok(a.metrics.changed>0);assert.equal(a.productionReady,false);
  for(let y=0;y<147;y++)for(let x=0;x<136;x++){
   const o=(y*136+x)*4;assert.equal(a.pixels[o+3],src[o+3]);
   if(y<124||y>=139||x<44||x>=92)for(let k=0;k<4;k++)assert.equal(a.pixels[o+k],src[o+k]);
  }
 }
});
test('one articulation pass and one local warp with no accumulation or double head transform',()=>{
 const src=texture(),copy=src.slice();let calls=0;
 const paint=(original,out)=>{calls++;out[120*136*4+68*4]=99;};
 const pose={...neutral,jaw:1},a=renderJawDraft(pose,src,paint),b=renderJawDraft({...pose,tilt:7,yaw:8,pitch:-6},src,paint);
 assert.equal(calls,2);assert.equal(a.metrics.articulationPasses,1);assert.equal(a.metrics.warpPasses,1);
 assert.deepEqual(a.pixels,b.pixels);assert.deepEqual(src,copy);
 assert.equal(a.pixels[120*136*4+68*4],99);
});
test('invalid texture and mutating articulation callback fail closed',()=>{
 assert.throws(()=>renderJawDraft(neutral,new Uint8Array(1)),/invalid_jaw_draft_texture/);
 assert.throws(()=>renderJawDraft(neutral,texture(),true),/invalid_jaw_draft_texture/);
 assert.throws(()=>renderJawDraft(neutral,texture(),src=>src[0]=99),/jaw_draft_source_mutated/);
});

test('opt-in alpha warp moves a synthetic chin boundary without altering attachment strip',()=>{
 const src=new Uint8ClampedArray(136*147*4);
 for(let y=0;y<147;y++)for(let x=0;x<136;x++){const i=(y*136+x)*4;src[i]=200;src[i+1]=100;src[i+2]=80;src[i+3]=(y<130||x>=64&&x<=72)?255:0;}
 const pose={...neutral,jaw:1},a=renderJawDraft(pose,src,undefined,{silhouette:true}),b=renderJawDraft(pose,src);
 assert.ok(a.metrics.alphaChanged>0);assert.equal(b.metrics.alphaChanged,0);assert.equal(a.metrics.covered,720);
 for(let y=139;y<147;y++)for(let x=0;x<136;x++)for(let c=0;c<4;c++){const i=(y*136+x)*4+c;assert.equal(a.pixels[i],src[i]);}
 assert.deepEqual(renderJawDraft(neutral,src,undefined,{silhouette:true}).pixels,src);
 return a.metrics;
});
