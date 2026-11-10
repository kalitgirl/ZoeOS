'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const probe=require('../zoeos_ui/web/zoe-v510-rendered-sole-probe.js');
function canvas(foot=true,clipped=false){
 const width=700,height=1000;
 return {canvas:{width,height},getImageData(left,top,w,h){
   const data=new Uint8ClampedArray(w*h*4);
   for(let j=0;j<h;j++)for(let i=0;i<w;i++){
     const x=left+i,y=top+j;
     const opaque=foot && x>=281&&x<=319&&y>=929&&y<=(clipped?975:948);
     if(opaque){data[(j*w+i)*4]=214;data[(j*w+i)*4+3]=255;}
   }
   return {data,width:w,height:h};
 }};
}
test('neutral rendered sole reads opaque pixels, not only predicted kinematic coordinates',()=>{
 const m=probe.sample(canvas(),{x:300,y:944.6});
 assert.equal(m.valid,true);
 assert.equal(m.reason,'ok');
 assert.ok(m.lowerPixelCount>=100);
 assert.ok(m.center.y>=944&&m.center.y<=949);
 assert.ok(m.proxyGapPx<6);
});
test('missing artwork and untrackable frames cannot silently become zero-drift',()=>{
 const lost=probe.sample(canvas(false),{x:300,y:945});
 assert.equal(lost.valid,false);
 assert.equal(lost.reason,'no_opaque_foot_pixels');
 const far=probe.sample(canvas(),{x:300,y:881});
 assert.equal(far.valid,false);
 assert.equal(probe.sample(null,{x:300,y:900}).valid,false);
 assert.equal(probe.sample(canvas(),{x:NaN,y:900}).valid,false);
});
test('summarise preserves screen drift and counts lost contact samples',()=>{
 const sample=(index,side,x,valid=true,phase=index/10)=>({
   index,phase,moving:true,support:side,contact:true,
   pixel:{valid},screenCenter:valid?{x,y:400}:null
 });
 const items=[
   sample(0,'L',100,true,.86),sample(1,'L',103,true,.96),
   sample(2,'L',107,true,.05),sample(3,'L',108,false,.18),
   sample(4,'R',110,true,.82),sample(5,'R',111,true,.91),
   sample(6,'R',115,true,.07),sample(7,'R',115,false,.2),
 ];
 const result=probe.summarise(items);
 assert.equal(result.phaseWraps,2);
 assert.equal(result.trackedFootFrames,6);
 assert.equal(result.lostTrackFrames,2);
 assert.equal(result.qualifiedStanceRuns,2);
 assert.equal(result.maxObservedSoleDriftCssPx,7);
 assert.equal(result.measurementReady,true);
 const failed=probe.summarise([sample(0,'L',100,false,.1)]);
 assert.equal(failed.measurementReady,false);
 assert.equal(failed.maxObservedSoleDriftCssPx,null);
});

test('arriving and then standing still never extends a walking support segment',()=>{
 const item=(index,x,moving)=>({
   index,phase:index/10,moving,support:'R',contact:true,
   pixel:{valid:true},screenCenter:{x,y:420}
 });
 const r=probe.summarise([
   item(0,200,true),item(1,201,true),
   item(2,300,false),item(3,300,false),
   item(4,300,false),item(5,400,true),
 ]);
 assert.equal(r.idleOrTransitionFrames,3);
 assert.equal(r.trackedFootFrames,3);
 assert.equal(r.qualifiedStanceRuns,0);
 assert.equal(r.maxObservedSoleDriftCssPx,null);
 assert.equal(r.measurementReady,false);
});
test('opt-in frame pixel capture is disabled by default and reversible',()=>{
 assert.equal(probe.enableCapture(true),true);
 assert.equal(probe.enableCapture(false),false);
});

test('changing the ground world-contact anchor splits consecutive support-run drift',()=>{
 const sample=(index,screen,world)=>({
   index,phase:.1+index*.05,moving:true,support:'L',contact:true,
   worldFoot:{x:world,y:.23},pixel:{valid:true},screenCenter:{x:screen,y:350}
 });
 const result=probe.summarise([
   sample(0,100,.22),sample(1,101,.22),sample(2,102,.22),
   sample(3,215,.38),sample(4,216,.38),sample(5,217,.38)
 ]);
 assert.equal(result.contactAnchorChanges,1);
 assert.equal(result.qualifiedStanceRuns,2);
 assert.equal(result.maxObservedSoleDriftCssPx,2);
});
