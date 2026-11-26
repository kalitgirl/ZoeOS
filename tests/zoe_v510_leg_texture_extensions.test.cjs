'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const art=require('../zoeos_ui/web/zoe-v510-leg-texture-extensions.js');
const primary=require('../zoeos_ui/web/zoe-v510-primary.js');
const hips={hipL:{x:300,y:490},hipR:{x:400,y:490},
 kneeL:{x:300,y:690},kneeR:{x:400,y:690}};
const solved={L:{hip:{x:300,y:490},knee:{x:265,y:655},upperAngle:.38,lowerAngle:1.08},
 R:{hip:{x:400,y:490},knee:{x:449,y:652},upperAngle:-.31,lowerAngle:-.96}};
test('all six independently generated source layers stay inside original leg join regions',()=>{
 assert.equal(art.PLANS.length,6);
 assert.equal(new Set(art.PLANS.map(p=>p.name)).size,6);
 assert.ok(art.PLANS.every(p=>Number.isInteger(p.index)&&[9,10,11,12].includes(p.index)));
 assert.ok(art.PLANS.every(p=>p.x0>=200&&p.x1<=500&&p.y0>=640||p.kind==='hip'));
 assert.ok(art.PLANS.every(p=>p.y1<=730&&p.y0>=440));
 for(const side of ['L','R']){
  assert.ok(art.PLANS.some(p=>p.side===side&&p.kind==='hip'));
  assert.ok(art.PLANS.some(p=>p.side===side&&p.kind==='thighKnee'));
  assert.ok(art.PLANS.some(p=>p.side===side&&p.kind==='calfKnee'));
 }
});
test('connector transforms use solved hip, knee, and lower-leg angles',()=>{
 const hip=art.PLANS.find(p=>p.name==='hipL');
 const top=art.PLANS.find(p=>p.name==='thighKneeR');
 const calf=art.PLANS.find(p=>p.name==='calfKneeL');
 assert.deepEqual(art.geometry(hip,hips,solved),{
  rest:hips.hipL,current:solved.L.hip,angle:.38
 });
 assert.deepEqual(art.geometry(top,hips,solved),{
  rest:hips.hipR,current:solved.R.hip,angle:-.31
 });
 assert.deepEqual(art.geometry(calf,hips,solved),{
  rest:hips.kneeL,current:solved.L.knee,angle:1.08
 });
 assert.equal(art.geometry(calf,hips,{...solved,L:{knee:{x:NaN,y:0},lowerAngle:1}}),null);
 assert.equal(art.geometry(calf,hips,null),null);
});
test('bend thresholds keep neutral silhouette unmodified and reject invalid canvas',()=>{
 assert.equal(art.smooth(-4),0);
 assert.equal(art.smooth(0),0);
 assert.equal(art.smooth(1),1);
 assert.equal(art.smooth(.5),.5);
 assert.deepEqual(art.renderUnderlays({canvas:{width:700,height:999}},new Map(),hips,solved),
  {reason:'invalid_canvas',drawn:0});
 assert.deepEqual(art.renderUnderlays({canvas:{width:700,height:1000}},null,hips,solved),
  {reason:'waiting_for_layers_or_ik',drawn:0});
});
test('verification chain and recovery unchanged; leg artwork loaded as optional last addon',()=>{
 const js=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 assert.ok(js.includes('repairAndVerifyDistalHierarchy(win,verifiedHTML)'));
 assert.ok(js.includes('repairAndVerifyIKConnectors(win,fixedHierarchy)'));
 assert.ok(js.includes('attachFootLockSource(ikAlignedHTML)'));
 assert.ok(js.includes('zoe-v510-leg-texture-extensions.js'));
 assert.ok(js.indexOf('zoe-v510-anatomical-joints.js')<
   js.indexOf('zoe-v510-leg-texture-extensions.js'));
 assert.equal(primary.SOURCE_SHA256,
  '8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86');
});
