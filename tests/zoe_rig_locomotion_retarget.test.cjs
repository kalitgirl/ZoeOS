'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const api=require('../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/zoe-rig-locomotion-retarget-review.js');
const fixtures=require('./fixtures/zoe_rc162_locomotion_frames.json');
const html=fs.readFileSync(require('node:path').join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
const anchors=JSON.parse(html.match(/const anchorDefaults=(\{[^\n]+\});/)[1].replace(/([a-zA-Z][a-zA-Z0-9]*):/g,'"$1":'));
const fk=html.match(/function footForwardKinematics\(side,angles\)\{[\s\S]*?\n\}/)[0],knee=html.match(/function knee115Angle\(v\)\{[^\n]+\}/)[0];
const actualFK=new Function('anchors',knee+'\n'+fk+'\nreturn footForwardKinematics;')(anchors);
let checks=0;const eq=(a,b)=>{assert.equal(a,b);checks++},ok=x=>eq(Boolean(x),true),clone=x=>JSON.parse(JSON.stringify(x));
eq(fixtures.reviewCommit,api.baseline().reviewCommit);
for(const side of ['L','R'])for(const [name,p] of Object.entries(api.calibration()[side]))eq(JSON.stringify(p),JSON.stringify([anchors[name+side].x,anchors[name+side].y]));
for(const {side,frame} of fixtures.frames){
 const r=api.retarget(frame,side);
 eq(r.activationAllowed,false);
 for(const s of ['L','R']){
  const actual=actualFK(s,r.jointAngles),l=r.legs[s];
  ok(Math.hypot(actual.x-l.ankle[0],actual.y-l.ankle[1])<1e-7);
  ok(l.kneeAngle<=0&&l.kneeAngle>=-120);
  ok(Math.abs(Math.hypot(l.knee[0]-l.hip[0],l.knee[1]-l.hip[1])-200)<1e-7);
 }
}
const live={ZoeCharacterEngine:{status:()=>({version:'12.93.00',protocol:1,active:false})},ZoeArmAnatomy:{geometry:s=>{const a=anchors['shoulder'+s],b=anchors['elbow'+s],c=anchors['wrist'+s];return {root:a,upper:{x:b.x-a.x,y:b.y-a.y},lower:{x:c.x-b.x,y:c.y-b.y}}}},ZoeLegGeometry:{status:()=>({legs:{L:{hip:anchors.hipL},R:{hip:anchors.hipR}}})},ZoeKneeAnatomy:{status:()=>({})},ZoeSecondaryMotion:{status:()=>({})}};
eq(api.inspect(live).readCompatible,true);eq(api.inspect(live).activationAllowed,false);eq(api.inspect(live).legRestAnchorsLiveVerified,false);
eq(api.inspect({}).readCompatible,false);
live.ZoeCharacterEngine.status=()=>({version:'13.42.00',protocol:1});eq(api.inspect(live).readCompatible,false);
const bad=clone(fixtures.frames[0].frame);bad.anatomy.legs.L.knee[0]+=1;
assert.throws(()=>api.retarget(bad,'L'),/invalid_proxy_leg/);checks++;
console.log('RC162 fixture assertions:',checks);
