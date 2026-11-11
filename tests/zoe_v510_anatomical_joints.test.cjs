'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const mod=require('../zoeos_ui/web/zoe-v510-anatomical-joints.js');
const anchors={
 hipL:{x:300,y:479},kneeL:{x:302,y:695},ankleL:{x:300,y:898},
 hipR:{x:400,y:479},kneeR:{x:398,y:695},ankleR:{x:400,y:898},
 shoulderL:{x:270,y:255},elbowL:{x:248,y:385},wristL:{x:236,y:505},
 shoulderR:{x:430,y:255},elbowR:{x:452,y:385},wristR:{x:464,y:505}
},rest={sl:0,sr:0,el:0,er:0,hl:0,hr:0,kl:0,kr:0};
test('reference-aligned full-body rest joints remain in 700x1000 source space',()=>{
 const j=mod.composeCenters(anchors,rest);
 assert.equal(j.length,13);
 assert.deepEqual(j.find(x=>x.name==='kneeL').center,{x:302,y:695});
 assert.deepEqual(j.find(x=>x.name==='ankleR').center,{x:400,y:898});
 assert.deepEqual(j.find(x=>x.name==='wristR').center,{x:464,y:505});
 assert.deepEqual(j.find(x=>x.name==='neck').center,{x:350,y:230});
 assert.ok(j.every(x=>Number.isFinite(x.axis.x)&&Number.isFinite(x.axis.y)));
});
test('bent elbow, wrist, knee, ankle pivots follow their parent rotations',()=>{
 const pose={...rest,sl:20,el:35,hr:-16,kr:40};
 const j=mod.composeCenters(anchors,pose,{x:7,y:-4});
 const get=name=>j.find(x=>x.name===name).center;
 assert.equal(get('shoulderL').x,277);
 assert.ok(Math.hypot(get('elbowL').x-255,get('elbowL').y-381)>15);
 assert.ok(Math.hypot(get('wristL').x-243,get('wristL').y-501)>20);
 assert.ok(Math.hypot(get('kneeR').x-405,get('kneeR').y-691)>20);
 assert.ok(Math.hypot(get('ankleR').x-407,get('ankleR').y-894)>20);
});
test('malformed poses and canvases never modify primary artwork',()=>{
 assert.equal(mod.composeCenters(anchors,{...rest,kl:Infinity}),null);
 assert.equal(mod.composeCenters(anchors,{...rest,hr:110}),null);
 assert.equal(mod.composeCenters({...anchors,wristL:null},rest),null);
 assert.deepEqual(mod.refine({canvas:{width:10,height:10}},anchors,rest),{changed:0,reason:'unexpected_canvas'});
 assert.equal(mod.valid({...rest,kl:65}),true);
 assert.ok(mod.CONFIG.knee.strength>mod.CONFIG.wrist.strength);
});
test('byte-pinned original source remains original and joint pass is a small external script',()=>{
 const primary=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 assert.match(primary,/verifySource\(win\)/);
 assert.match(primary,/attachFootLockSource\(verifiedHTML\)/);
 assert.ok(primary.includes('zoe-v510-anatomical-joints.js'));
 assert.ok(primary.includes('zoe-v510-rendered-sole-probe.js'));
 assert.ok(primary.includes('sha256_unavailable'));
});
