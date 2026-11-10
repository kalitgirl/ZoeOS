'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),vm=require('node:vm');
const primary=require('../zoeos_ui/web/zoe-v510-primary.js');
const SOURCE=path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html');
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');

test('original Zoe v5.10 source is SHA pinned and distal hierarchy patch is deterministic',()=>{
  const original=fs.readFileSync(SOURCE,'utf8');
  assert.equal(sha(original),primary.SOURCE_SHA256);
  assert.equal(primary.SOURCE_SHA256,'8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86');
  const corrected=primary.repairDistalHierarchy(original);
  assert.equal(sha(corrected),primary.REPAIRED_HIERARCHY_SHA256);
  assert.equal(primary.REPAIRED_HIERARCHY_SHA256,
    '517748e32feaa4d2caf064f0136a067dcb6f74bfb088a5b93257906faab3bc5f');
  assert.notEqual(original,corrected);
  assert.ok(corrected.includes('const distalWorld='));
  assert.ok(!original.includes('const distalWorld='));
  for(const kind of ['ankleLW','ankleRW','wristLW','wristRW']){
    assert.match(corrected,new RegExp('const '+kind+'=distalWorld\\('));
    assert.doesNotMatch(corrected,new RegExp('const '+kind+'=jointWorld\\('));
  }
  assert.throws(()=>primary.repairDistalHierarchy(corrected),/unexpected/);
  assert.throws(()=>primary.repairDistalHierarchy(original.slice(0,-80)),/unexpected/);
  assert.throws(()=>primary.repairDistalHierarchy(original.replace('const wristLW=','const wrist_BAD=')),/mismatch/);
});

test('corrected distal formula is rest-preserving and matches two-bone leg FK',()=>{
  const src=primary.repairDistalHierarchy(fs.readFileSync(SOURCE,'utf8'));
  const helper=src.match(/ const distalWorld=\(parentCurrent,parentRest,childRest,angle\)=>\{[\s\S]+?\n \};/);
  assert.ok(helper,'real staged source must contain the new helper');
  const solve=vm.runInNewContext(helper[0]+'\n distalWorld');
  const hip={x:300,y:490},knee={x:300,y:690},ankle={x:300,y:890};
  const shoulder={x:265,y:260},elbow={x:250,y:390},wrist={x:240,y:500};
  const rotate=(p,angle)=>({x:p.x*Math.cos(angle)-p.y*Math.sin(angle),
                             y:p.x*Math.sin(angle)+p.y*Math.cos(angle)});
  const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,\`expected \${a} near \${b}\`);
  const restAnkle=solve(knee,knee,ankle,0),restWrist=solve(elbow,elbow,wrist,0);
  near(restAnkle.x,ankle.x);near(restAnkle.y,ankle.y);
  near(restWrist.x,wrist.x);near(restWrist.y,wrist.y);
  const hipAngle=16*Math.PI/180,kneeAngle=34*Math.PI/180;
  const movedKneeOffset=rotate({x:knee.x-hip.x,y:knee.y-hip.y},hipAngle);
  const movedKnee={x:hip.x+movedKneeOffset.x,y:hip.y+movedKneeOffset.y};
  const correctedAnkle=solve(movedKnee,knee,ankle,hipAngle+kneeAngle);
  const expectedAnkleOffset=rotate({x:ankle.x-knee.x,y:ankle.y-knee.y},
    hipAngle+kneeAngle);
  near(correctedAnkle.x,movedKnee.x+expectedAnkleOffset.x);
  near(correctedAnkle.y,movedKnee.y+expectedAnkleOffset.y);
  const shoulderAngle=20*Math.PI/180,elbowAngle=38*Math.PI/180;
  const movedElbowOffset=rotate({x:elbow.x-shoulder.x,y:elbow.y-shoulder.y},shoulderAngle);
  const movedElbow={x:shoulder.x+movedElbowOffset.x,y:shoulder.y+movedElbowOffset.y};
  const correctedWrist=solve(movedElbow,elbow,wrist,shoulderAngle+elbowAngle);
  const wristOffset=rotate({x:wrist.x-elbow.x,y:wrist.y-elbow.y},shoulderAngle+elbowAngle);
  near(correctedWrist.x,movedElbow.x+wristOffset.x);
  near(correctedWrist.y,movedElbow.y+wristOffset.y);
  // Demonstrate this is more than a soft blur: old world-offset math displaced
  // the hand/foot by >30px on the same bent pose.
  const oldFoot=solve(movedKnee,movedKnee,ankle,hipAngle+kneeAngle);
  const oldHand=solve(movedElbow,movedElbow,wrist,shoulderAngle+elbowAngle);
  assert.ok(Math.hypot(oldFoot.x-correctedAnkle.x,oldFoot.y-correctedAnkle.y)>30);
  assert.ok(Math.hypot(oldHand.x-correctedWrist.x,oldHand.y-correctedWrist.y)>30);
});
