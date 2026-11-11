'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const primary=require('../zoeos_ui/web/zoe-v510-primary.js');
const joints=require('../zoeos_ui/web/zoe-v510-anatomical-joints.js');
const digest=s=>crypto.createHash('sha256').update(s).digest('hex');

test('canonical source, distal correction and IK connector transforms are each SHA-pinned',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8');
 assert.equal(digest(source),primary.SOURCE_SHA256);
 const fixedDistal=primary.repairDistalHierarchy(source);
 assert.equal(digest(fixedDistal),primary.REPAIRED_HIERARCHY_SHA256);
 const fixedIK=primary.repairIKConnectors(fixedDistal);
 assert.equal(digest(fixedIK),primary.IK_CONNECTOR_SHA256);
 assert.equal(primary.IK_CONNECTOR_SHA256,
   'b1c52ffd62ece0ee20815ba528895a8c3752ff42cad8b6c8e2996e834476bb0d');
 assert.ok(fixedIK.includes('window.ZoeV510LegRenderPose=legRenderPose'));
 assert.ok(fixedIK.includes('let latestLegRenderPose=null'));
 assert.ok(fixedIK.includes('center:legRenderPose.L.knee'));
 assert.ok(fixedIK.includes('center:legRenderPose.R.knee'));
 assert.ok(!source.includes('latestLegRenderPose'));
 assert.throws(()=>primary.repairIKConnectors(fixedIK),/mismatch/);
 assert.throws(()=>primary.repairIKConnectors(fixedDistal.replace(
   " const ikMarkers=[];"," const ikMarkers_BAD=[];")) ,/mismatch/);
 assert.throws(()=>primary.repairIKConnectors('unverified data'),/unexpected/);
});
test('smoothed joint centres use actual solver knee and ankle rather than ghost FK',()=>{
 const anchors={
   hipL:{x:300,y:490},kneeL:{x:300,y:690},ankleL:{x:300,y:890},
   hipR:{x:400,y:490},kneeR:{x:400,y:690},ankleR:{x:400,y:890},
   shoulderL:{x:265,y:260},elbowL:{x:250,y:390},wristL:{x:240,y:500},
   shoulderR:{x:425,y:260},elbowR:{x:457,y:390},wristR:{x:465,y:500}
 };
 const input={sl:16,sr:-14,el:32,er:-27,hl:30,hr:-25,kl:40,kr:-36};
 const old=joints.composeCenters(anchors,input);
 const report={L:{knee:{x:222.03,y:674.17},ankle:{x:29.57,y:728.57},
                    upperAngle:.4,lowerAngle:1.3},
               R:{knee:{x:493.89,y:666.59},ankle:{x:676.60,y:747.94},
                    upperAngle:-.48,lowerAngle:-1.15}};
 const fixed=joints.composeCenters(anchors,input,{x:7,y:-4},report);
 assert.equal(fixed.length,13);
 const get=(list,name)=>list.find(x=>x.name===name).center;
 assert.deepEqual(get(fixed,'kneeL'),{x:229.03,y:670.17});
 assert.deepEqual(get(fixed,'ankleR'),{x:683.60,y:743.94});
 assert.ok(Math.hypot(get(old,'kneeL').x-222.03,get(old,'kneeL').y-674.17)>5);
 assert.deepEqual(get(fixed,'neck'),{x:357,y:226});
 const invalid={...report,L:{knee:{x:Infinity,y:0},ankle:{x:0,y:0}}};
 const fallback=joints.composeCenters(anchors,input,{x:0,y:0},invalid);
 assert.deepEqual(get(fallback,'kneeL'),get(old,'kneeL'));
});
