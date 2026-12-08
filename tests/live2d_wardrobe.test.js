'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const {SLOTS, validateCatalog, createController, createGarmentMesh, createBoundGarmentMesh, createGarmentFrameController, createSkeletalGarmentController, createCalibratedGarmentController, canonicalGarmentBinding, loadCalibratedGarmentController, prepareGarmentMeshDraft, prepareGarmentAttachmentDraft, prepareGarmentCollisionDraft, prepareGarmentDepthDraft, auditGarmentCoverage, replayGarmentAuthoringPipeline, replayMultiGarmentAuthoringPipeline} = require('../zoeos_ui/web/live2d-wardrobe.js');

// Numeric metadata fixtures exercise transactions only. They are not shipped
// clothing, image files, Cubism exports or claims of production availability.
function fixture() {
  const model_id = 'TestModel1', identity_id = 'TestIdentity1';
  const part = (n, kind, order, extra = {}) => ({id: `TestPart${n}`, kind, model_id, identity_id,
    draw_order: order, independent: true, contains_base_skin: kind === 'base', ...extra});
  const parts = [part(1, 'base', 0), part(2, 'base', 5),
    part(3, 'overlay', 20, {covers_base_part_ids: ['TestPart1']}),
    part(4, 'overlay', 30, {covers_base_part_ids: ['TestPart1']}),
    part(5, 'overlay', 40, {covers_base_part_ids: ['TestPart1']}),
    part(6, 'equipment', 50, {attachment_id: 'TestAttachment1'}),
    part(7, 'equipment', 60, {attachment_id: 'TestAttachment1'})];
  const item = (n, kind, slot, partNumber, motionNumber) => ({id: `TestItem${n}`, kind, slot, model_id, identity_id,
    part_ids: [`TestPart${partNumber}`], motions: kind === 'wearable'
      ? {put_on: `TestMotion${motionNumber}`, take_off: `TestMotion${motionNumber + 1}`}
      : {show: `TestMotion${motionNumber}`, stow: `TestMotion${motionNumber + 1}`}});
  const items = [item(1, 'wearable', 'upper_inner', 3, 1), item(2, 'wearable', 'upper_mid', 4, 3),
    item(3, 'wearable', 'upper_outer', 5, 5), item(4, 'equipment', 'equipment', 6, 7),
    item(5, 'equipment', 'equipment', 7, 9)];
  const motions = items.flatMap(value => Object.values(value.motions).map(motionId => ({id: motionId,
    model_id, identity_id, duration: 2, base_parts_unchanged: true,
    part_opacity_ids: [...value.part_ids], part_visibility_ids: [], parameter_ids: ['TestParameter2']})));
  return {
    catalog: {schema_version: 1, model_id, identity_id, bindings: {parts},
      base_opacity_parameter_ids: ['TestParameter1'],
      attachments: [{id: 'TestAttachment1', part_id: 'TestPart2'}], items},
    resources: {model_id, identity_id, actualPartIds: parts.map(value => value.id),
      loadedArtworkPartIds: parts.map(value => value.id), actualParameterIds: ['TestParameter1', 'TestParameter2'], motions},
  };
}
function controller(input = fixture()) { return createController(input.catalog, input.resources); }
function finish(subject, action, item_id) {
  const started = subject.begin({action, item_id}); assert.equal(started.ok, true);
  subject.advance(started.transition.duration);
  const result = subject.complete(started.transition.token, started.transition.motion_id);
  assert.equal(result.ok, true); return result;
}
function basePlan(subject) { return subject.composition().parts.filter(part => part.kind === 'base'); }

test('all requested independent wearable slots exist and an empty real catalog offers no invented items', () => {
  assert.deepEqual([...SLOTS], ['upper_outer', 'upper_mid', 'upper_inner', 'lower_outer', 'lower_inner',
    'headwear', 'eyewear', 'footwear_outer', 'footwear_inner', 'handwear', 'neckwear']);
  const input = fixture(); input.catalog.items = [];
  input.resources.motions = [];
  const subject = controller(input);
  assert.deepEqual(subject.capabilities(), []);
  assert.equal(subject.begin({action: 'put_on', item_id: 'TestItem1'}).error, 'unknown_item');
  assert.equal(subject.composition().parts.length, 2);
});

test('loaded numeric metadata binds to enumerated model IDs', () => {
  const input = fixture(); assert.equal(validateCatalog(input.catalog, input.resources), input.catalog);
  assert.ok(controller(input).capabilities().every(item => Object.values(item.actions).every(action => action.available)));
});

for (const [name, mutate] of [
  ['a different model', input => { input.resources.model_id = 'DifferentModel'; }],
  ['a different identity', input => { input.resources.identity_id = 'DifferentIdentity'; }],
  ['an absent Core part', input => { input.resources.actualPartIds.pop(); input.resources.loadedArtworkPartIds.pop(); }],
  ['an unclassified actual Core part', input => { input.catalog.bindings.parts.shift(); }],
  ['fused wearable skin', input => { input.catalog.bindings.parts[2].contains_base_skin = true; }],
  ['unreviewed overlay independence', input => { delete input.catalog.bindings.parts[2].independent; }],
  ['an unloaded base part', input => { input.resources.loadedArtworkPartIds.shift(); }],
  ['a wrong-model overlay', input => { input.catalog.bindings.parts[2].model_id = 'DifferentModel'; }],
  ['a wrong-identity item', input => { input.catalog.items[0].identity_id = 'DifferentIdentity'; }],
  ['a wrong-model motion', input => { input.resources.motions[0].model_id = 'DifferentModel'; }],
  ['a clothing item that hides a base part', input => { input.catalog.items[0].part_ids = ['TestPart1']; }],
  ['a nonexistent attachment', input => { input.catalog.bindings.parts[5].attachment_id = 'MissingAttachment'; }],
  ['an attachment on removable clothing', input => { input.catalog.attachments[0].part_id = 'TestPart3'; }],
  ['equipment without an attachment', input => { delete input.catalog.bindings.parts[5].attachment_id; }],
  ['an overlay below its underlying skin', input => { input.catalog.bindings.parts[2].draw_order = -1; }],
  ['an outer garment below an inner garment', input => { input.catalog.bindings.parts[4].draw_order = 15; }],
  ['an overlay covering missing skin', input => { input.catalog.bindings.parts[2].covers_base_part_ids = ['MissingPart']; }],
  ['a motion targeting an absent parameter', input => { input.resources.motions[0].parameter_ids = ['MissingParameter']; }],
  ['a nonfinite motion duration', input => { input.resources.motions[0].duration = Infinity; }],
  ['a motion targeting an absent part', input => { input.resources.motions[0].part_opacity_ids = ['MissingPart']; }],
  ['duplicate actual IDs', input => { input.resources.actualPartIds.push('TestPart1'); }],
  ['shared parts in simultaneously wearable slots', input => { input.catalog.items[1].part_ids = ['TestPart3']; }],
]) {
  test(`catalog rejects ${name}`, () => {
    const input = fixture(); mutate(input); assert.throws(() => controller(input), /invalid_live2d_wardrobe/);
  });
}

test('unloaded wearable artwork is unavailable without changing committed state or manufacturing art', () => {
  const input = fixture(); input.resources.loadedArtworkPartIds = input.resources.loadedArtworkPartIds.filter(part => part !== 'TestPart3');
  const subject = controller(input), before = subject.snapshot();
  const result = subject.begin({action: 'put_on', item_id: 'TestItem1'});
  assert.deepEqual(result.blockers, ['artwork_not_loaded:TestPart3']);
  assert.deepEqual(subject.snapshot(), before);
  assert.equal(subject.capabilities()[0].actions.put_on.available, false);
});

test('every operation needs its own loaded authored motion', () => {
  const input = fixture(); delete input.catalog.items[0].motions.put_on;
  const subject = controller(input);
  assert.deepEqual(subject.begin({action: 'put_on', item_id: 'TestItem1'}).blockers,
    ['authored_motion_not_loaded:put_on']);
  assert.equal(subject.capabilities()[0].actions.put_on.available, false);
  assert.equal(subject.capabilities()[0].actions.take_off.available, true);
});

for (const [name, mutate, reason] of [
  ['direct base opacity', motion => { motion.part_opacity_ids = ['TestPart1']; }, 'motion_changes_base'],
  ['direct base visibility', motion => { motion.part_visibility_ids = ['TestPart2']; }, 'motion_changes_base'],
  ['an authored base-opacity parameter', motion => { motion.parameter_ids = ['TestParameter1']; }, 'motion_changes_base'],
  ['a different item', motion => { motion.part_opacity_ids = ['TestPart4']; }, 'motion_changes_other_item'],
  ['unreviewed underlying skin preservation', motion => { delete motion.base_parts_unchanged; }, 'base_preservation_unreviewed'],
]) {
  test(`motion gate refuses ${name}`, () => {
    const input = fixture(); mutate(input.resources.motions[0]);
    const subject = controller(input), before = subject.snapshot();
    const result = subject.begin({action: 'put_on', item_id: 'TestItem1'});
    assert.equal(result.ok, false); assert.ok(result.blockers.some(value => value.startsWith(reason)));
    assert.deepEqual(subject.snapshot(), before);
  });
}

test('wardrobe transitions commit only after elapsed duration and a matching completion receipt', () => {
  const subject = controller();
  const started = subject.begin({action: 'put_on', item_id: 'TestItem1'});
  assert.equal(subject.snapshot().slots.upper_inner, null);
  assert.equal(subject.complete(started.transition.token, started.transition.motion_id).error, 'motion_not_finished');
  subject.advance(1.5);
  assert.equal(subject.snapshot().slots.upper_inner, null);
  subject.advance(.5);
  assert.equal(subject.snapshot().transition.status, 'awaiting_completion');
  assert.equal(subject.snapshot().slots.upper_inner, null);
  assert.equal(subject.complete(started.transition.token, 'DifferentMotion').error, 'stale_motion_completion');
  assert.equal(subject.complete(started.transition.token, started.transition.motion_id).ok, true);
  assert.equal(subject.snapshot().slots.upper_inner, 'TestItem1');
  assert.equal(subject.snapshot().revision, 1);
});

test('wearing and removing all three upper layers preserves every underlying base part and their opacity', () => {
  const subject = controller(), skin = basePlan(subject);
  for (const item of ['TestItem1', 'TestItem2', 'TestItem3']) finish(subject, 'put_on', item);
  assert.deepEqual(subject.composition().parts.map(part => part.id), ['TestPart1', 'TestPart2', 'TestPart3', 'TestPart4', 'TestPart5']);
  assert.deepEqual(basePlan(subject), skin);
  finish(subject, 'take_off', 'TestItem2');
  assert.deepEqual(subject.composition().parts.map(part => part.id), ['TestPart1', 'TestPart2', 'TestPart3', 'TestPart5']);
  assert.deepEqual(basePlan(subject), skin);
  finish(subject, 'take_off', 'TestItem3'); finish(subject, 'take_off', 'TestItem1');
  assert.deepEqual(subject.composition().parts, skin);
  assert.ok(skin.every(part => part.visible && part.opacity === 1));
});

test('occupied slots cannot silently replace an item or start a second simultaneous transition', () => {
  const subject = controller(); finish(subject, 'put_on', 'TestItem1');
  const before = subject.snapshot();
  assert.equal(subject.begin({action: 'put_on', item_id: 'TestItem1'}).error, 'slot_occupied');
  assert.deepEqual(subject.snapshot(), before);
  subject.begin({action: 'put_on', item_id: 'TestItem2'});
  const pending = subject.snapshot();
  assert.equal(subject.begin({action: 'take_off', item_id: 'TestItem1'}).error, 'transition_active');
  assert.deepEqual(subject.snapshot(), pending);
});

test('cancelling removal restores the worn item, and stale completion cannot remove it', () => {
  const subject = controller(); finish(subject, 'put_on', 'TestItem1');
  const skin = basePlan(subject), committed = subject.snapshot();
  const started = subject.begin({action: 'take_off', item_id: 'TestItem1'});
  subject.advance(1); assert.equal(subject.snapshot().slots.upper_inner, 'TestItem1');
  assert.equal(subject.cancel(started.transition.token).ok, true);
  assert.deepEqual(subject.snapshot(), committed);
  assert.equal(subject.complete(started.transition.token, started.transition.motion_id).error, 'stale_motion_completion');
  assert.deepEqual(basePlan(subject), skin);
});

test('interruption discards the pending item while preserving previously committed clothes', () => {
  const subject = controller(); finish(subject, 'put_on', 'TestItem1');
  const original = subject.begin({action: 'put_on', item_id: 'TestItem2'}); subject.advance(1);
  const replacement = subject.interrupt({action: 'put_on', item_id: 'TestItem3'});
  assert.equal(replacement.interrupted, original.transition.token);
  assert.equal(subject.snapshot().slots.upper_inner, 'TestItem1');
  assert.equal(subject.snapshot().slots.upper_mid, null);
  assert.equal(subject.complete(original.transition.token, original.transition.motion_id).ok, false);
  subject.advance(2); subject.complete(replacement.transition.token, replacement.transition.motion_id);
  assert.equal(subject.snapshot().slots.upper_outer, 'TestItem3');
});

test('an unavailable interruption leaves a valid in-flight transaction intact', () => {
  const subject = controller(); subject.begin({action: 'put_on', item_id: 'TestItem1'}); subject.advance(.5);
  const before = subject.snapshot();
  assert.equal(subject.interrupt({action: 'show', item_id: 'MissingItem'}).ok, false);
  assert.deepEqual(subject.snapshot(), before);
});

test('equipment uses authored show/stow motions and cannot share an occupied hand attachment', () => {
  const subject = controller(), skin = basePlan(subject);
  finish(subject, 'show', 'TestItem4');
  assert.deepEqual(subject.snapshot().equipment, ['TestItem4']);
  const equipment = subject.composition().parts.find(part => part.kind === 'equipment');
  assert.equal(equipment.attachment_id, 'TestAttachment1');
  const before = subject.snapshot();
  assert.equal(subject.begin({action: 'show', item_id: 'TestItem5'}).error, 'attachment_occupied');
  assert.deepEqual(subject.snapshot(), before);
  finish(subject, 'stow', 'TestItem4'); finish(subject, 'show', 'TestItem5');
  assert.deepEqual(subject.snapshot().equipment, ['TestItem5']);
  assert.deepEqual(basePlan(subject), skin);
});

test('invalid requests, deltas and cancellation tokens cannot mutate the transaction', () => {
  const subject = controller(); subject.begin({action: 'put_on', item_id: 'TestItem1'});
  const before = subject.snapshot();
  for (const delta of [-1, Infinity, NaN, '1']) assert.equal(subject.advance(delta).ok, false);
  assert.equal(subject.cancel(-1).ok, false);
  assert.deepEqual(subject.snapshot(), before);
  subject.cancel(before.transition.token);
  for (const command of [null, [], {action: 'show', item_id: 'TestItem1'},
    {action: 'put_on', item_id: 'TestItem1', baseVisible: false}]) assert.equal(subject.begin(command).ok, false);
});

test('callers cannot modify input metadata, snapshots or composition plans to change identity or hide skin', () => {
  const input = fixture(), subject = controller(input);
  input.catalog.bindings.parts[0].draw_order = -100;
  input.catalog.items[0].slot = 'upper_outer'; input.resources.motions[0].duration = 100;
  const started = subject.begin({action: 'put_on', item_id: 'TestItem1'});
  assert.equal(started.transition.duration, 2); started.transition.token = -1;
  const snapshot = subject.snapshot(); snapshot.transition.elapsed = 2; snapshot.slots.upper_inner = 'Changed';
  const plan = subject.composition(); plan.parts[0].visible = false; plan.parts[0].opacity = 0;
  assert.equal(subject.snapshot().transition.elapsed, 0);
  assert.equal(subject.snapshot().slots.upper_inner, null);
  assert.equal(subject.composition().parts[0].draw_order, 0);
  assert.ok(basePlan(subject).every(part => part.visible && part.opacity === 1));
  subject.advance(2); subject.complete(subject.snapshot().transition.token, subject.snapshot().transition.motion_id);
  assert.equal(subject.snapshot().slots.upper_inner, 'TestItem1');
});

function clothFixture() {
  const input = fixture(), part = input.catalog.bindings.parts[2];
  part.attachment_id = 'TestAttachment1';
  input.resources.actualParameterIds.push('ClothX','ClothY');
  input.resources.garmentPhysicsParameters = ['ClothX','ClothY'].map(id => ({
    id, part_id:part.id, model_id:input.catalog.model_id, identity_id:input.catalog.identity_id,
    min:-2, neutral:1, max:5, garment_only_reviewed:true, attachment_preserved_reviewed:true
  }));
  input.catalog.items[0].secondary_motion = [{parameter_id:'ClothX',axis:'x',gain:.5},{parameter_id:'ClothY',axis:'y',gain:-1}];
  return input;
}
test('garment motion uses only loaded authored parameter bindings, never base parts', () => {
  const s=controller(clothFixture()), before=basePlan(s);
  assert.deepEqual(s.secondaryMotionPlan({x:1,y:1}).parameters.map(p=>p.value),[1,1]);
  finish(s,'put_on','TestItem1');
  const plan=s.secondaryMotionPlan({x:1,y:1});
  assert.deepEqual(plan.parameters.map(p=>p.value),[3,-2]);
  assert.ok(plan.parameters.every(p=>p.active&&p.part_id==='TestPart3'));
  assert.deepEqual(basePlan(s),before);
  assert.equal(s.secondaryMotionPlan({x:NaN,y:0}).ok,false);
  assert.equal(s.secondaryMotionPlan({x:2,y:0}).ok,false);
  finish(s,'take_off','TestItem1');
  assert.deepEqual(s.secondaryMotionPlan({x:1,y:1}).parameters.map(p=>p.value),[1,1]);
});
test('dressing transitions suspend secondary motion and cancelled transitions recover committed clothing', () => {
  const s=controller(clothFixture());finish(s,'put_on','TestItem1');
  const a=s.begin({action:'take_off',item_id:'TestItem1'});
  assert.deepEqual(s.secondaryMotionPlan({x:1,y:1}),{ok:true,revision:1,suspended:true,parameters:[]});
  s.cancel(a.transition.token);assert.ok(s.secondaryMotionPlan({x:1,y:1}).parameters.every(p=>p.active));
});
test('missing bindings do not manufacture garment motion or claim artwork availability', () => {
  assert.deepEqual(controller().secondaryMotionPlan({x:1,y:1}).parameters,[]);
  const input=clothFixture();input.resources.loadedArtworkPartIds=input.resources.loadedArtworkPartIds.filter(x=>x!=='TestPart3');
  const s=controller(input);assert.deepEqual(s.secondaryMotionPlan({x:1,y:1}).parameters,[]);
  assert.equal(s.begin({action:'put_on',item_id:'TestItem1'}).ok,false);
});
for(const [name,mutate] of [
  ['unreviewed garment isolation',i=>{i.resources.garmentPhysicsParameters[0].garment_only_reviewed=false;}],
  ['unreviewed attachment preservation',i=>{i.resources.garmentPhysicsParameters[0].attachment_preserved_reviewed=false;}],
  ['base opacity parameter',i=>{i.resources.garmentPhysicsParameters[0].id='TestParameter1';i.catalog.items[0].secondary_motion[0].parameter_id='TestParameter1';}],
  ['base mesh ownership',i=>{i.resources.garmentPhysicsParameters[0].part_id='TestPart1';}],
  ['unattached garment',i=>{delete i.catalog.bindings.parts[2].attachment_id;}],
  ['wrong engine identity',i=>{i.resources.garmentPhysicsParameters[0].identity_id='Other';}],
  ['nonexistent renderer parameter',i=>{i.resources.actualParameterIds.pop();}],
  ['other garment ownership',i=>{i.catalog.items[1].secondary_motion=[{parameter_id:'ClothX',axis:'x',gain:1}];}],
  ['out-of-range gain',i=>{i.catalog.items[0].secondary_motion[0].gain=2;}],
  ['duplicate parameter binding',i=>{i.catalog.items[0].secondary_motion.push({...i.catalog.items[0].secondary_motion[0]});}],
  ['conflicting authored motion',i=>{i.resources.motions[0].parameter_ids.push('ClothX');}]
]){
 test('cloth binding rejects '+name,()=>{const i=clothFixture();mutate(i);assert.throws(()=>controller(i),/invalid_live2d_wardrobe/);});
}
test('returned plans and caller metadata cannot modify committed motion bindings',()=>{
 const input=clothFixture(),s=controller(input);finish(s,'put_on','TestItem1');
 const a=s.secondaryMotionPlan({x:1,y:1});a.parameters[0].value=99;input.catalog.items[0].secondary_motion[0].gain=0;
 assert.equal(s.secondaryMotionPlan({x:1,y:1}).parameters[0].value,3);
});

const meshFixture=()=>({vertices:[{x:0,y:0,pinned:true},{x:20,y:0,pinned:true},{x:0,y:20,pinned:false},{x:20,y:20,pinned:false}],triangles:[[0,1,2],[1,3,2]]});
const fabric=(overrides={})=>({elasticity:25,damping:8,maxStretch:.12,maxDisplacement:6,...overrides});
test('garment solver maintains exact pins and bounded edge strain across 24–120 Hz',()=>{
 for(const hz of [24,30,60,120]){
  const solver=createGarmentMesh(meshFixture(),fabric());let peak=0;
  for(let i=0;i<hz*2;i++){
   const q=solver.step({dt:1/hz,x:Math.sin(i/hz*4),y:Math.cos(i/hz*4)});
   assert.ok(q.ok);assert.deepEqual(q.vertices.slice(0,2),[{x:0,y:0},{x:20,y:0}]);assert.ok(q.maxEdgeStrain<=.12001);
   peak=Math.max(peak,Math.hypot(q.vertices[2].x,q.vertices[2].y-20));
  }
  assert.ok(peak>.1&&peak<=6.00001);
  for(let i=0;i<hz*4;i++){const q=solver.step({dt:1/hz,x:0,y:0});assert.ok(q.ok);if(i===hz*4-1)assert.ok(Math.hypot(q.vertices[2].x,q.vertices[2].y-20)<.01);}
 }
});
test('material elasticity controls free fabric displacement without moving pins',()=>{
 const soft=createGarmentMesh(meshFixture(),fabric({elasticity:20})),stiff=createGarmentMesh(meshFixture(),fabric({elasticity:120}));let a,b;
 for(let i=0;i<180;i++){a=soft.step({dt:1/60,x:1,y:0});b=stiff.step({dt:1/60,x:1,y:0});assert.ok(a.ok&&b.ok);}
 assert.ok(a.vertices[2].x>b.vertices[2].x+.1);assert.deepEqual(a.vertices.slice(0,2),b.vertices.slice(0,2));
});
test('body-local circular boundary excludes movable vertices',()=>{
 const solver=createGarmentMesh(meshFixture(),fabric()),c={x:0,y:21,radius:2};
 for(let i=0;i<30;i++){const q=solver.step({dt:1/60,x:0,y:1,colliders:[c]});assert.ok(q.ok);assert.ok(q.vertices.every(v=>Math.hypot(v.x-c.x,v.y-c.y)>=c.radius-1e-5));}
});
test('impossible pinned collision rejects frame and resets instead of moving attachment',()=>{
 const solver=createGarmentMesh(meshFixture(),fabric());
 const q=solver.step({dt:1/60,x:0,y:0,colliders:[{x:0,y:0,radius:3}]});
 assert.deepEqual(q,{ok:false,error:'mesh_constraints_unsatisfied'});
 const r=solver.step({dt:0,x:0,y:0});assert.ok(r.ok);assert.deepEqual(r.vertices,[{x:0,y:0},{x:20,y:0},{x:0,y:20},{x:20,y:20}]);
});
test('garment mesh input and returned vertex copies do not mutate authored geometry',()=>{
 const m=meshFixture(),solver=createGarmentMesh(m,fabric());m.vertices[0].x=999;
 const q=solver.step({dt:0,x:0,y:0});q.vertices[0].x=100;
 assert.equal(solver.step({dt:0,x:0,y:0}).vertices[0].x,0);
 for(const input of [{dt:NaN,x:0,y:0},{dt:.2,x:0,y:0},{dt:.01,x:2,y:0},{dt:.01,x:0,y:0,colliders:[{x:0,y:0,radius:0}]}])assert.equal(solver.step(input).ok,false);
});
for(const [name,mutate] of [
 ['missing pins',m=>m.vertices.forEach(v=>v.pinned=false)],
 ['invalid index',m=>m.triangles[0][2]=99],
 ['duplicate triangle',m=>m.triangles.push([2,0,1])],
 ['degenerate triangle',m=>{m.vertices[2].x=10;m.vertices[2].y=0;}],
 ['isolated vertex',m=>m.vertices.push({x:9,y:9,pinned:false})]
])test('mesh rejects '+name,()=>{const m=meshFixture();mutate(m);assert.throws(()=>createGarmentMesh(m,fabric()),/invalid_live2d_wardrobe/);});
test('invalid fabric constants are rejected',()=>{for(const m of [fabric({maxStretch:1}),fabric({damping:0}),fabric({elasticity:Infinity})])assert.throws(()=>createGarmentMesh(meshFixture(),m),/invalid_live2d_wardrobe/);});

const rigid=(deg=0,e=0,f=0)=>{const a=Math.cos(deg*Math.PI/180),b=Math.sin(deg*Math.PI/180);return {a,b,c:-b,d:a,e,f};};
const boundFixture=()=>{const m=meshFixture();m.vertices.forEach((v,i)=>v.weights=i===0?[{bone:'ShoulderL',weight:1}]:i===1?[{bone:'ShoulderR',weight:1}]:[{bone:'ShoulderL',weight:.5},{bone:'ShoulderR',weight:.5}]);return m;};
const boneTransforms=(l=rigid(),r=rigid())=>({ShoulderL:l,ShoulderR:r});
test('bound garment follows common body translation exactly while free fabric retains dynamics',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);let q;
 for(let i=0;i<120;i++){q=s.step({dt:1/60,x:.5,y:0,transforms:boneTransforms(rigid(0,i,2),rigid(0,i,2))});assert.ok(q.ok);assert.deepEqual(q.vertices.slice(0,2),[{x:i,y:2},{x:20+i,y:2}]);if(i)assert.equal(q.rebased,false);}
 assert.ok(q.vertices[2].x-119>.1);assert.ok(q.maxEdgeStrain<=.12001);
});
test('rotation uses actual bind-to-pose matrix and preserves exact attachment targets',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(const deg of [-60,-25,0,25,60]){const m=rigid(deg,7,-2),q=s.step({dt:0,x:0,y:0,transforms:boneTransforms(m,m)});
 assert.ok(q.ok);assert.deepEqual(q.vertices[0],{x:7,y:-2});assert.deepEqual(q.vertices[1],{x:20*m.a+7,y:20*m.b-2});}
});
test('independent shoulders and weighted midpoints follow authored binding',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 const q=s.step({dt:0,x:0,y:0,transforms:boneTransforms(rigid(0,-.5,0),rigid(0,.5,0))});
 assert.ok(q.ok);assert.deepEqual(q.vertices,[{x:-.5,y:0},{x:20.5,y:0},{x:0,y:20},{x:20,y:20}]);
});
test('impossible skeletal stretch and inverted pose reject rather than displace pins',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(const t of [boneTransforms(rigid(0,-10),rigid(0,10)),boneTransforms(rigid(0,20),rigid(0,-20))])assert.equal(s.step({dt:0,x:0,y:0,transforms:t}).ok,false);
 assert.ok(s.step({dt:0,x:0,y:0,transforms:boneTransforms()}).ok);
});
test('colliders share the translated skeletal coordinate space',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),t=boneTransforms(rigid(0,100,200),rigid(0,100,200));
 assert.equal(s.step({dt:1/60,x:0,y:0,transforms:t,colliders:[{x:100,y:200,radius:3}]}).ok,false);
 const q=s.step({dt:1/60,x:0,y:1,transforms:t,colliders:[{x:100,y:221,radius:2}]});
 assert.ok(q.ok);assert.ok(q.vertices.every(v=>Math.hypot(v.x-100,v.y-221)>=2-1e-5));
});
test('rejects unknown bones, invalid weights and malformed rigid transforms',()=>{
 for(const weights of [[{bone:'Missing',weight:1}],[{bone:'ShoulderL',weight:.5}],[{bone:'ShoulderL',weight:.5},{bone:'ShoulderL',weight:.5}]]){
 const m=boundFixture();m.vertices[0].weights=weights;assert.throws(()=>createBoundGarmentMesh(m,fabric(),['ShoulderL','ShoulderR']),/invalid_live2d_wardrobe/);}
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(const t of [{ShoulderL:rigid()},boneTransforms({...rigid(),a:2}),boneTransforms({...rigid(),d:-1})])assert.equal(s.step({dt:0,x:0,y:0,transforms:t}).ok,false);
});
test('bound mesh copies authored geometry and bone names',()=>{
 const m=boundFixture(),names=['ShoulderL','ShoulderR'],s=createBoundGarmentMesh(m,fabric(),names);names[0]='Changed';m.vertices[0].weights[0].bone='Changed';
 assert.ok(s.step({dt:0,x:0,y:0,transforms:boneTransforms()}).ok);
});

test('continuous rotation transports established free fabric displacement rather than resetting it',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);let a;
 for(let i=0;i<40;i++){a=s.step({dt:1/60,x:.5,y:0,transforms:boneTransforms()});assert.ok(a.ok);}
 const m=rigid(30,7,-2),b=s.step({dt:0,x:0,y:0,transforms:boneTransforms(m,m)});
 assert.ok(b.ok&&b.transported);assert.ok(a.vertices[2].x>.1);
 for(let i=0;i<4;i++){assert.ok(Math.abs(b.vertices[i].x-(m.a*a.vertices[i].x+m.c*a.vertices[i].y+7))<1e-8);
 assert.ok(Math.abs(b.vertices[i].y-(m.b*a.vertices[i].x+m.d*a.vertices[i].y-2))<1e-8);}
});
test('rotated fabric velocity follows equivalent static-frame motion',()=>{
 const make=()=>createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),a=make(),b=make();
 for(let i=0;i<12;i++){const input={dt:1/120,x:.4,y:.2,transforms:boneTransforms()};assert.ok(a.step(input).ok&&b.step(input).ok);}
 const m=rigid(45),q=a.step({dt:1/120,x:.4,y:.2,transforms:boneTransforms()}),r=b.step({dt:1/120,x:m.a*.4+m.c*.2,y:m.b*.4+m.d*.2,transforms:boneTransforms(m,m)});
 assert.ok(q.ok&&r.ok&&r.transported);
 for(let i=0;i<4;i++){assert.ok(Math.abs(r.vertices[i].x-(m.a*q.vertices[i].x+m.c*q.vertices[i].y))<1e-8);assert.ok(Math.abs(r.vertices[i].y-(m.b*q.vertices[i].x+m.d*q.vertices[i].y))<1e-8);}
});
test('continuous independent shoulder animation retains cloth offsets and exact pins at four frame rates',()=>{
 for(const hz of [24,30,60,120]){
  const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);let peak=0;
  for(let i=0;i<hz*3;i++){
   const t=i/hz,deg=8*Math.sin(t*2),d=.3*Math.sin(t*3),l=rigid(deg,-d),r=rigid(deg+d,d),q=s.step({dt:1/hz,x:.3,y:.1,transforms:boneTransforms(l,r)});
   assert.ok(q.ok);// Geometric equality treats +0 and -0 as the same coordinate.
   assert.ok(q.vertices[0].x===-d&&q.vertices[0].y===0);assert.ok(q.vertices[1].x===20*r.a+d&&q.vertices[1].y===20*r.b);
   assert.ok(q.maxEdgeStrain<=.12001);if(i)assert.ok(q.transported);
   const targetX=20*(l.c+r.c)/2;peak=Math.max(peak,Math.abs(q.vertices[2].x-targetX));
  }assert.ok(peak>.3);
 }
});
test('pose change retains original authored edge budget instead of compounding stretch',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(let i=0;i<=20;i++){const d=i*.05,q=s.step({dt:1/60,x:.15,y:0,transforms:boneTransforms(rigid(0,-d),rigid(0,d))});assert.ok(q.ok);assert.ok(q.maxEdgeStrain<=.12001);}
 const q=s.step({dt:0,x:0,y:0,transforms:boneTransforms(rigid(0,-2),rigid(0,2))});assert.equal(q.ok,false);
 assert.ok(s.step({dt:0,x:0,y:0,transforms:boneTransforms()}).ok);
});
test('private pose transport is not exposed to callers and malformed collider data is rejected',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());assert.equal(s.retarget,undefined);
 const b=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 assert.equal(b.step({dt:0,x:0,y:0,transforms:boneTransforms(),colliders:[{x:'1',y:2,radius:1}]}).ok,false);
 const bad=boundFixture();bad.vertices[0].x=Infinity;
 assert.throws(()=>createBoundGarmentMesh(bad,fabric(),['ShoulderL','ShoulderR']),/invalid_live2d_wardrobe/);
});

const capsule=(ax,ay,bx,by,radius)=>({kind:'capsule',ax,ay,bx,by,radius});
test('capsule projects a loose corner outside the limb while preserving fixed pins',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());
 const q=s.step({dt:0,x:0,y:0,colliders:[capsule(-2,22,-2,30,3)]});
 assert.ok(q.ok);assert.deepEqual(q.vertices.slice(0,2),[{x:0,y:0},{x:20,y:0}]);
 assert.ok(q.vertices[2].x>.1&&q.vertices[2].y<19.9);assert.ok(q.maxEdgeStrain<=.12001);
});
test('capsule crossing a garment edge cannot pass merely because endpoints are clear',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());
 for(const c of [capsule(10,-5,10,5,1),capsule(10,0,10,0,1),capsule(-5,0,25,0,1),capsule(-2,20,-2,30,2.5)]){
 const q=s.step({dt:0,x:0,y:0,colliders:[c]});assert.equal(q.ok,false);assert.equal(q.error,'mesh_constraints_unsatisfied');}
 assert.ok(s.step({dt:0,x:0,y:0}).ok);
});
test('capsule fully contained within garment triangle is rejected even if all edges are clear',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());
 for(const c of [capsule(4,4,6,4,.5),capsule(4,4,4,4,.5)]){
 const q=s.step({dt:0,x:0,y:0,colliders:[c]});assert.equal(q.ok,false);}
});
test('tangent and disjoint capsules are accepted without altering rest geometry',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());
 for(const c of [capsule(5,-2,15,-2,2),capsule(30,5,30,15,1),capsule(-2,0,-2,20,2)]){
 const q=s.step({dt:0,x:0,y:0,colliders:[c]});assert.ok(q.ok);assert.deepEqual(q.vertices,meshFixture().vertices.map(({x,y})=>({x,y}))); }
});
test('moving capsule stays in the same coordinate space as translated skeletal garment',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(let i=0;i<120;i++){const x=100+i,y=200,t=boneTransforms(rigid(0,x,y),rigid(0,x,y));
 const q=s.step({dt:1/60,x:.1,y:0,transforms:t,colliders:[capsule(x-5,y,x-5,y+20,2)]});
 assert.ok(q.ok);assert.deepEqual(q.vertices[0],{x,y});assert.ok(q.maxEdgeStrain<=.12001);}
 const q=s.step({dt:0,x:0,y:0,transforms:boneTransforms(rigid(0,100,200),rigid(0,100,200)),colliders:[capsule(110,195,110,205,1)]});assert.equal(q.ok,false);
});
test('rotated capsule and garment reject the same interior intersection',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),m=rigid(40,15,25);
 const a={x:m.a*4+m.c*4+m.e,y:m.b*4+m.d*4+m.f},b={x:m.a*6+m.c*4+m.e,y:m.b*6+m.d*4+m.f};
 assert.equal(s.step({dt:0,x:0,y:0,transforms:boneTransforms(m,m),colliders:[capsule(a.x,a.y,b.x,b.y,.5)]}).ok,false);
});
test('malformed capsules are rejected without coercion in both solvers',()=>{
 const a=createGarmentMesh(meshFixture(),fabric()),b=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(const c of [capsule('1',0,2,2,1),capsule(0,0,2,NaN,1),capsule(0,0,2,2,0),{kind:'unknown',x:0,y:0,radius:1}]){
 const input={dt:0,x:0,y:0,colliders:[c]};assert.equal(a.step(input).error,'invalid_mesh_collider');assert.equal(b.step({...input,transforms:boneTransforms()}).error,'invalid_mesh_collider');}
});

test('swept capsule crossing is rejected even with clear endpoint meshes',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:1/60,x:0,y:0,continuousCollision:true};
 assert.ok(s.step({...input,colliders:[capsule(-5,5,-5,15,1)]}).sweepVerified);
 const q=s.step({...input,colliders:[capsule(25,5,25,15,1)]});
 assert.equal(q.error,'mesh_sweep_unverified');
 assert.equal(s.step({...input,colliders:[capsule(25,5,25,15,1)]}).ok,false);
 assert.ok(s.step({...input,colliders:[capsule(-6,5,-6,15,1)]}).sweepVerified);
});
test('swept bound garment rejects crossing a stationary limb between poses',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 const input={dt:1/60,x:0,y:0,continuousCollision:true,colliders:[capsule(25,5,25,15,1)]};
 assert.ok(s.step({...input,transforms:boneTransforms()}).sweepVerified);
 assert.equal(s.step({...input,transforms:boneTransforms(rigid(0,30),rigid(0,30))}).error,'mesh_sweep_unverified');
});
test('shared translation and disjoint moving capsules remain valid',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(let i=0;i<20;i++){const x=i*30,m=rigid(0,x);const q=s.step({dt:1/60,x:0,y:0,continuousCollision:true,transforms:boneTransforms(m,m),colliders:[capsule(x-5,5,x-5,15,1)]});assert.ok(q.ok&&q.sweepVerified);}
});
test('sweep policy is optional, validates topology changes and supports explicit reset',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true};
 assert.equal(s.step({...input,continuousCollision:'yes'}).error,'invalid_mesh_sweep_policy');
 assert.ok(s.step({...input,colliders:[capsule(-5,5,-5,15,1)]}).ok);
 assert.equal(s.step({...input,colliders:[]}).error,'mesh_sweep_unverified');
 s.reset();assert.ok(s.step({...input,colliders:[]}).sweepVerified);
 assert.ok(s.step({...input,continuousCollision:false}).ok);
 assert.ok(s.step({...input,colliders:[capsule(25,5,25,15,1)]}).sweepVerified);
});
test('opt-in swept circles reject interior penetration without changing legacy circle semantics',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,colliders:[{x:4,y:4,radius:.5}]};
 assert.ok(s.step(input).ok);assert.equal(s.step({...input,continuousCollision:true}).error,'mesh_sweep_unverified');
});
test('tangent stationary capsule passes conservative sweep check',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true,colliders:[capsule(5,-2,15,-2,2)]};
 assert.ok(s.step(input).sweepVerified);assert.ok(s.step(input).sweepVerified);
});

test('opt-in capsule edge recovery clears shallow contact without moving fixed attachments',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),c={...capsule(8,21,12,21,2),resolveEdges:true};
 const q=s.step({dt:0,x:0,y:0,colliders:[c]});assert.ok(q.ok);
 assert.deepEqual(q.vertices.slice(0,2),[{x:0,y:0},{x:20,y:0}]);
 assert.ok(q.vertices[2].y<20&&q.vertices[3].y<20);assert.ok(q.maxEdgeStrain<=.12001);
 const a=q.vertices[2],b=q.vertices[3];
 for(let k=0;k<=100;k++){const t=k/100,x=a.x+(b.x-a.x)*t,y=a.y+(b.y-a.y)*t;
  assert.ok(Math.hypot(x-Math.max(8,Math.min(12,x)),y-21)>=2-1e-5);}
});
test('strict surface circle opt-in recovers movable edge while legacy circle stays vertex-only',()=>{
 const c={x:10,y:21,radius:2};
 const legacy=createGarmentMesh(meshFixture(),fabric()).step({dt:0,x:0,y:0,colliders:[c]});
 assert.ok(legacy.ok);assert.deepEqual(legacy.vertices,meshFixture().vertices.map(({x,y})=>({x,y})));
 assert.equal(createGarmentMesh(meshFixture(),fabric()).step({dt:0,x:0,y:0,colliders:[{...c,surface:true}]}).ok,false);
 const q=createGarmentMesh(meshFixture(),fabric()).step({dt:0,x:0,y:0,colliders:[{...c,surface:true,resolveEdges:true}]});
 assert.ok(q.ok);assert.ok(q.vertices[2].y<20&&q.vertices[3].y<20);
});
test('surface recovery refuses fixed edge conflicts and centerline crossings',()=>{
 const s=createGarmentMesh(meshFixture(),fabric());
 for(const c of [capsule(8,-1,12,-1,2),capsule(10,-5,10,5,1),capsule(4,4,6,4,.5)]){
  const q=s.step({dt:0,x:0,y:0,colliders:[{...c,resolveEdges:true}]});assert.equal(q.ok,false);}
 assert.ok(s.step({dt:0,x:0,y:0}).ok);
});
test('bound recovery keeps collision flags and exact world pins under translation',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 const q=s.step({dt:0,x:0,y:0,transforms:boneTransforms(rigid(0,100,200),rigid(0,100,200)),
 colliders:[{x:110,y:221,radius:2,surface:true,resolveEdges:true}]});
 assert.ok(q.ok);assert.deepEqual(q.vertices.slice(0,2),[{x:100,y:200},{x:120,y:200}]);
 assert.ok(q.vertices[2].y<220&&q.vertices[3].y<220);
});
test('invalid recovery flags and coordinate overflow cannot advance skeletal state',()=>{
 const a=createGarmentMesh(meshFixture(),fabric()),b=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
 for(const c of [{...capsule(1,2,3,4,1),resolveEdges:'true'},{x:1,y:2,radius:1,resolveEdges:true},{x:1,y:2,radius:1,surface:1}]){
 const input={dt:0,x:0,y:0,colliders:[c]};assert.equal(a.step(input).error,'invalid_mesh_collider');assert.equal(b.step({...input,transforms:boneTransforms()}).error,'invalid_mesh_collider');}
 const t=boneTransforms(rigid(0,9000,0),rigid(0,9000,0));
 assert.equal(b.step({dt:0,x:0,y:0,transforms:t,colliders:[{x:-9000,y:0,radius:1}]}).error,'invalid_mesh_collider');
 assert.ok(b.step({dt:0,x:0,y:0,transforms:boneTransforms()}).ok);
});

test('rejected sweep restores accumulated free cloth displacement and velocity',()=>{
 const make=()=>createGarmentMesh(meshFixture(),fabric()),a=make(),b=make();
 const input={dt:1/60,x:.5,y:.1,continuousCollision:true,colliders:[capsule(-6,5,-6,15,1)]};
 let before;for(let i=0;i<30;i++){before=a.step(input);assert.deepEqual(before,b.step(input));assert.ok(before.ok);}
 assert.ok(before.vertices[2].x>.1);
 for(let i=0;i<3;i++)assert.equal(a.step({...input,x:-1,colliders:[capsule(26,5,26,15,1)]}).error,'mesh_sweep_unverified');
 for(let i=0;i<15;i++){const q=a.step(input);assert.ok(q.ok);assert.deepEqual(q,b.step(input));}
});
test('failed endpoint projection also rolls back established cloth motion',()=>{
 const make=()=>createGarmentMesh(meshFixture(),fabric()),a=make(),b=make();
 const input={dt:1/60,x:.4,y:0,continuousCollision:true,colliders:[capsule(-5,5,-5,15,1)]};
 for(let i=0;i<20;i++){assert.ok(a.step(input).ok);assert.ok(b.step(input).ok);}
 assert.equal(a.step({...input,colliders:[capsule(10,-5,10,5,1)]}).error,'mesh_constraints_unsatisfied');
 assert.deepEqual(a.step(input),b.step(input));
});
test('bound rejection restores previous rigid transforms, rest targets and velocities',()=>{
 const make=()=>createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),a=make(),b=make();
 const input={dt:1/60,x:.4,y:.2,continuousCollision:true,colliders:[capsule(25,5,25,15,1)]};
 for(let i=0;i<30;i++){const m=rigid(i*.1);const v={...input,transforms:boneTransforms(m,m)};const q=a.step(v);assert.ok(q.ok);assert.deepEqual(q,b.step(v));}
 const m=rigid(3,30);assert.equal(a.step({...input,transforms:boneTransforms(m,m)}).error,'mesh_sweep_unverified');
 const invalid=boneTransforms(rigid(0,-20),rigid(0,20));assert.equal(a.step({...input,transforms:invalid}).error,'invalid_garment_pose');
 for(let i=30;i<60;i++){const m=rigid(i*.1);const v={...input,transforms:boneTransforms(m,m)};const q=a.step(v);assert.ok(q.ok);assert.deepEqual(q,b.step(v));}
});
test('recovery preserves collision history and reset explicitly starts a fresh trajectory',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:1/60,x:0,y:0,continuousCollision:true,colliders:[capsule(25,5,25,15,1)]};
 assert.ok(s.step({...input,transforms:boneTransforms()}).ok);
 const m=rigid(0,30),target={...input,transforms:boneTransforms(m,m)};
 for(let i=0;i<3;i++)assert.equal(s.step(target).error,'mesh_sweep_unverified');
 s.reset();assert.ok(s.step(target).sweepVerified);
 assert.equal(s.checkpoint,undefined);assert.equal(s.restore,undefined);
});
test('legacy policy transition clears stale swept history even if endpoint solver rejects',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true};
 assert.ok(s.step({...input,colliders:[capsule(-5,5,-5,15,1)]}).ok);
 assert.equal(s.step({...input,continuousCollision:false,colliders:[capsule(10,-5,10,5,1)]}).ok,false);
 assert.ok(s.step({...input,colliders:[capsule(25,5,25,15,1)]}).sweepVerified);
 assert.equal(s.checkpoint,undefined);assert.equal(s.restore,undefined);
});

test('swept collider identity cannot silently change or reorder',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true};
 const a={...capsule(-5,5,-5,15,1),id:'left'},b={...capsule(-8,5,-8,15,1),id:'right'};
 assert.ok(s.step({...input,colliders:[a,b]}).ok);
 assert.equal(s.step({...input,colliders:[b,a]}).error,'mesh_sweep_unverified');
 assert.equal(s.step({...input,colliders:[a,{...b,id:'left'}]}).error,'invalid_mesh_collider_identity');
 assert.ok(s.step({...input,colliders:[a,b]}).ok);
});
test('solid circle cannot masquerade as a capsule between frames',()=>{
 const s=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true};
 assert.ok(s.step({...input,colliders:[{x:-5,y:5,radius:1,surface:true,id:'limb'}]}).ok);
 assert.equal(s.step({...input,colliders:[{...capsule(-5,5,-5,5,1),id:'limb'}]}).error,'mesh_sweep_unverified');
});
test('malformed collider identities reject without advancing the accepted trajectory',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:0,x:0,y:0,continuousCollision:true,transforms:boneTransforms()};
 const c={...capsule(-5,5,-5,15,1),id:'limb'};
 assert.ok(s.step({...input,colliders:[c]}).ok);
 for(const id of ['', ' ', 4, 'x'.repeat(129)])assert.equal(s.step({...input,colliders:[{...c,id}]}).error,'invalid_mesh_collider');
 assert.ok(s.step({...input,colliders:[c]}).ok);
});

test('adaptive bound movement subdivides rigid rotation and preserves exact final pins',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:0,x:0,y:0,continuousCollision:true,adaptiveMovement:true};
 assert.ok(s.step({...input,transforms:boneTransforms()}).ok);
 const m=rigid(12,8,0),q=s.step({...input,dt:.025,transforms:boneTransforms(m,m)});
 assert.ok(q.ok);assert.equal(q.substeps,3);assert.ok(q.transported);assert.equal(q.vertices[0].x,8);assert.equal(q.vertices[1].x,20*m.a+8);assert.equal(q.vertices[1].y,20*m.b);
});
test('adaptive collider movement subdivides and matches manual physics steps',()=>{
 const a=createGarmentMesh(meshFixture(),fabric()),b=createGarmentMesh(meshFixture(),fabric()),input={dt:0,x:0,y:0,continuousCollision:true,colliders:[capsule(-6,5,-6,15,1)]};
 assert.ok(a.step(input).ok&&b.step(input).ok);
 const q=a.step({...input,dt:.025,x:.4,adaptiveMovement:true,colliders:[capsule(-18,5,-18,15,1)]});assert.ok(q.ok);assert.equal(q.substeps,3);
 let r;for(let i=1;i<=3;i++)r=b.step({...input,dt:.025/3,x:.4,colliders:[capsule(-6-4*i,5,-6-4*i,15,1)]});
 assert.ok(r.ok);assert.deepEqual(q.vertices,r.vertices);
});
test('failed adaptive outer frame rolls back earlier accepted substeps',()=>{
 const make=()=>createGarmentMesh(meshFixture(),fabric()),a=make(),b=make(),input={dt:1/60,x:.4,y:0,continuousCollision:true,adaptiveMovement:true,colliders:[capsule(-9,5,-9,15,1)]};
 for(let i=0;i<12;i++)assert.deepEqual(a.step(input),b.step(input));
 const q=a.step({...input,colliders:[capsule(29,5,29,15,1)]});assert.equal(q.ok,false);
 for(let i=0;i<8;i++)assert.deepEqual(a.step(input),b.step(input));
});
test('adaptive budget rejects large jumps without altering established trajectory',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:0,x:0,y:0,continuousCollision:true,adaptiveMovement:true,transforms:boneTransforms()};
 assert.ok(s.step(input).ok);const m=rigid(0,200);assert.equal(s.step({...input,transforms:boneTransforms(m,m)}).error,'mesh_adaptive_budget_exceeded');
 const q=s.step(input);assert.ok(q.ok);assert.equal(q.substeps,1);
 assert.equal(s.step({...input,dt:.2}).error,'invalid_mesh_adaptive_input');
 assert.equal(s.step({...input,continuousCollision:false}).error,'invalid_mesh_adaptive_policy');
});
test('adaptive rotation chooses shortest arc across angular wrap',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:0,x:0,y:0,continuousCollision:true,adaptiveMovement:true};
 const a=rigid(179),b=rigid(-179);assert.ok(s.step({...input,transforms:boneTransforms(a,a)}).ok);
 const q=s.step({...input,transforms:boneTransforms(b,b)});assert.ok(q.ok);assert.equal(q.substeps,1);
});
test('adaptive collision flags and invalid transforms cannot change trajectory',()=>{
 const s=createBoundGarmentMesh(boundFixture(),fabric(),['ShoulderL','ShoulderR']),input={dt:0,x:0,y:0,continuousCollision:true,adaptiveMovement:true,transforms:boneTransforms(),colliders:[capsule(-6,5,-6,15,1)]};
 assert.ok(s.step(input).ok);
 assert.equal(s.step({...input,colliders:[{...input.colliders[0],resolveEdges:true}]}).error,'mesh_sweep_unverified');
 assert.equal(s.step({...input,transforms:boneTransforms({...rigid(),a:2})}).error,'invalid_garment_pose');
 assert.ok(s.step(input).ok);
});

const makeFrameController=()=>createGarmentFrameController(boundFixture(),fabric(),['ShoulderL','ShoulderR']);
const garmentFrame=(sequence,time,extra={})=>({session:1,sequence,time,x:.3,y:.1,transforms:boneTransforms(),colliders:[{...capsule(-6,5,-6,15,1),id:'armL'},{...capsule(-10,5,-10,15,1),id:'armR'}],...extra});
test('host garment frame adapter uses one clock and stable named colliders during continuous movement',()=>{
 for(const hz of [24,30,60,120]){
  const c=makeFrameController();assert.ok(c.begin(1));
  for(let i=0;i<=hz*2;i++){
   const time=i/hz,dx=time*3,theta=2*Math.sin(time*3),m=rigid(theta,dx);
   const colliders=garmentFrame(i,time).colliders.map(a=>({...a,ax:a.ax+dx,bx:a.bx+dx}));
   if(i%2)colliders.reverse();
   const q=c.update(garmentFrame(i,time,{transforms:boneTransforms(m,m),colliders}));assert.ok(q.ok&&q.sweepVerified);
   assert.equal(q.time,time);assert.equal(q.sequence,i);assert.ok(q.vertices[0].x===dx&&q.vertices[0].y===0);
   assert.ok(q.maxEdgeStrain<=.12001);
  }
  assert.equal(c.status().lastTime,2);
 }
});
test('frame adapter rejects duplicates, stale sessions, reversed time and clock gaps without advancing state',()=>{
 const c=makeFrameController();assert.ok(c.begin(1));assert.ok(c.update(garmentFrame(0,0)).ok);
 for(const [f,error] of [[garmentFrame(0,.01),'stale_garment_frame'],[garmentFrame(1,0),'stale_garment_frame'],[garmentFrame(1,.2),'garment_frame_gap'],[garmentFrame(1,.01,{session:2}),'garment_frame_session']]){
  const q=c.update(f);assert.equal(q.error,error);assert.equal(q.vertices,undefined);
 }
 assert.deepEqual(c.status(),{session:1,lastSequence:0,lastTime:0});
 assert.ok(c.update(garmentFrame(1,.02)).ok);
});
test('collision rejection returns no stale mesh and preserves the prior accepted clock and physics',()=>{
 const a=makeFrameController(),b=makeFrameController();a.begin(1);b.begin(1);
 for(let i=0;i<12;i++)assert.deepEqual(a.update(garmentFrame(i,i/60)),b.update(garmentFrame(i,i/60)));
 const f=garmentFrame(12,12/60),colliders=f.colliders.map(c=>c.id==='armL'?{...c,ax:25,bx:25}:c);
 const q=a.update({...f,colliders});assert.equal(q.ok,false);assert.equal(q.vertices,undefined);assert.equal(a.status().lastSequence,11);
 assert.deepEqual(a.update(f),b.update(f));
});
test('new explicit session resets garment clock and rejects old session reuse',()=>{
 const c=makeFrameController();assert.ok(c.begin(1));assert.ok(c.update(garmentFrame(0,5)).ok);
 c.stop();assert.equal(c.update(garmentFrame(1,5.01)).error,'garment_frame_session');assert.equal(c.begin(1),false);assert.ok(c.begin(2));
 assert.ok(c.update(garmentFrame(0,0,{session:2})).ok);assert.equal(c.update(garmentFrame(1,.01)).error,'garment_frame_session');
});
test('live frame bridge requires unique anatomical identities and authored bindings',()=>{
 const c=makeFrameController();c.begin(1);
 for(const colliders of [[capsule(-5,0,-5,10,1)],[{...capsule(-5,0,-5,10,1),id:'x'},{...capsule(-9,0,-9,10,1),id:'x'}]])assert.equal(c.update(garmentFrame(0,0,{colliders})).error,'invalid_mesh_collider_identity');
 assert.equal(c.status().lastSequence,null);assert.ok(c.update(garmentFrame(0,0)).ok);
 const mesh=boundFixture();mesh.vertices[0].weights=[];assert.throws(()=>createGarmentFrameController(mesh,fabric(),['ShoulderL','ShoulderR']),/invalid_live2d_wardrobe/);
});

const skeletalRegion=()=>({id:'leftArm',a:{bone:'ShoulderL',x:-6,y:5},b:{bone:'ElbowL',x:-6,y:15},radius:1});
const skeletalSnapshot=(sequence,transforms={},extra={})=>({space:'rig-canvas-before-scene-composite',sequence,unsupported:[],transforms:{...boneTransforms(),ElbowL:rigid(),...transforms},...extra});
const skeletalClock=(time=0)=>({session:1,time,x:0,y:0});
const skeletalController=(regions=[skeletalRegion()])=>createSkeletalGarmentController(boundFixture(),fabric(),['ShoulderL','ShoulderR'],regions);
test('authored capsule endpoints track different evaluated bones and preserve final garment pins',()=>{
 const c=skeletalController();assert.ok(c.begin(1));
 const m=rigid(0,3,2),e=rigid(0,1,4),q=c.update(skeletalSnapshot(1,{ShoulderL:m,ShoulderR:m,ElbowL:e}),skeletalClock());
 assert.ok(q.ok&&q.sweepVerified);assert.deepEqual(q.vertices[0],{x:3,y:2});
 assert.deepEqual(q.colliders,[{kind:'capsule',id:'leftArm',ax:-3,ay:7,bx:-5,by:19,radius:1,resolveEdges:false}]);
});
test('skeletal adapter refuses unsupported or missing required joints and wrong coordinate space',()=>{
 const c=skeletalController();c.begin(1);
 assert.equal(c.update(skeletalSnapshot(1,{}, {unsupported:['ElbowL']}),skeletalClock()).error,'unsupported_garment_bone');
 assert.equal(c.update(skeletalSnapshot(1,{ElbowL:null}),skeletalClock()).error,'unsupported_garment_bone');
 assert.equal(c.update(skeletalSnapshot(1,{}, {space:'scene-composite'}),skeletalClock()).error,'invalid_skeletal_garment_frame');
 assert.equal(c.status().lastSequence,null);assert.ok(c.update(skeletalSnapshot(1),skeletalClock()).ok);
});
test('skeletal adapter rejects duplicate samples and a crossing anatomical collider transactionally',()=>{
 const c=skeletalController(),d=skeletalController();c.begin(1);d.begin(1);
 const a=skeletalSnapshot(1);assert.deepEqual(c.update(a,skeletalClock()),d.update(a,skeletalClock()));
 assert.equal(c.update(a,skeletalClock(.01)).error,'stale_garment_frame');
 const b=skeletalSnapshot(2,{ElbowL:rigid(0,35)});assert.equal(c.update(b,skeletalClock(.02)).ok,false);
 assert.equal(c.status().lastSequence,1);const next=skeletalSnapshot(2);assert.deepEqual(c.update(next,skeletalClock(.02)),d.update(next,skeletalClock(.02)));
});
test('authored region is copied and malformed or unknown geometry is rejected',()=>{
 const r=skeletalRegion(),c=skeletalController([r]);r.a.x=100;c.begin(1);
 const q=c.update(skeletalSnapshot(1),skeletalClock());assert.ok(q.ok);assert.equal(q.colliders[0].ax,-6);
 for(const regions of [[],[skeletalRegion(),skeletalRegion()],[{...skeletalRegion(),radius:0}],[{...skeletalRegion(),a:{bone:'Unknown',x:0,y:0}}]])assert.throws(()=>skeletalController(regions),/invalid_live2d_wardrobe/);
});
test('actual painted renderer skeletal export feeds garment adapter at four frame rates',()=>{
 const fs=require('node:fs'),path=require('node:path'),source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 const i=source.indexOf('function garment89Pose('),j=source.indexOf('function garment89Read(',i);assert.ok(i>=0&&j>i);
 const pose=new Function(source.slice(i,j)+'\nreturn garment89Pose;')();
 const anchors={},arms={},legs={};
 for(const [k,side] of ['L','R'].entries()){
 const x=20*k;Object.assign(anchors,{['shoulder'+side]:{x,y:0},['elbow'+side]:{x,y:10},['wrist'+side]:{x,y:20},['hip'+side]:{x,y:30},['knee'+side]:{x,y:40},['ankle'+side]:{x,y:50}});
 arms[side]={elbow:{x,y:10},wrist:{x,y:20},upper:0,lower:0,hand:0};legs[side]={knee:{x,y:40},foot:{x,y:50},upperAngle:0,lowerAngle:0,footAngle:0};
 }
 for(const hz of [24,30,60,120]){
 const c=skeletalController();c.begin(1);
 for(let i=0;i<=hz;i++){const time=i/hz,x=time*3,p=pose(anchors,{x,y:0},null,arms,legs,true);
 const q=c.update({...p,sequence:i},skeletalClock(time));assert.ok(q.ok&&q.sweepVerified);assert.equal(q.vertices[0].x,x);assert.equal(q.colliders[0].ax,x-6);}
 }
});

const bindingAnchors=()=>Object.fromEntries(['L','R'].flatMap((side,i)=>['shoulder','elbow','wrist','hip','knee','ankle'].map((key,j)=>[key+side,{x:i*20,y:j*10}])));
const bindingFixture=()=>({schema:'zoe-garment-binding-v1',space:'rig-canvas-before-scene-composite',garmentId:'TestGarment',artworkSha256:'a'.repeat(64),rigSha256:'b'.repeat(64),bindingSha256:'c'.repeat(64),bindAnchors:bindingAnchors(),mesh:boundFixture(),material:fabric(),boneIds:['ShoulderL','ShoulderR'],regions:[skeletalRegion()]});
const bindingReceipt=b=>({garmentId:b.garmentId,artworkSha256:b.artworkSha256,rigSha256:b.rigSha256,bindingSha256:b.bindingSha256,artworkBytesVerified:true,rigBytesVerified:true,bindingBytesVerified:true,independentArtworkReviewed:true,bindGeometryReviewed:true});
test('calibrated garment contract accepts matching reviewed bind coordinates',()=>{
 const b=bindingFixture(),c=createCalibratedGarmentController(b,bindingReceipt(b));assert.ok(c.begin(1));
 assert.ok(c.update(skeletalSnapshot(1,{}, {bindAnchors:bindingAnchors()}),skeletalClock()).sweepVerified);
});
test('mismatched artwork rig or binding receipts cannot create calibrated controller',()=>{
 const b=bindingFixture(),r=bindingReceipt(b);
 for(const k of ['artworkSha256','rigSha256','bindingSha256','garmentId'])assert.throws(()=>createCalibratedGarmentController(b,{...r,[k]:'different'}),/calibrated_garment_receipt/);
 for(const k of ['artworkBytesVerified','rigBytesVerified','bindingBytesVerified','independentArtworkReviewed','bindGeometryReviewed'])assert.throws(()=>createCalibratedGarmentController(b,{...r,[k]:false}),/calibrated_garment_receipt/);
});
test('anchor changes and missing calibration reject without advancing garment clock',()=>{
 const b=bindingFixture(),c=createCalibratedGarmentController(b,bindingReceipt(b));c.begin(1);
 const a=bindingAnchors();a.kneeR.x+=1;
 assert.equal(c.update(skeletalSnapshot(1,{}, {bindAnchors:a}),skeletalClock()).error,'garment_calibration_mismatch');
 assert.equal(c.update(skeletalSnapshot(1),skeletalClock()).error,'garment_calibration_mismatch');
 assert.equal(c.status().lastSequence,null);assert.ok(c.update(skeletalSnapshot(1,{}, {bindAnchors:bindingAnchors()}),skeletalClock()).ok);
 b.bindAnchors.kneeR.x+=2;assert.ok(c.update(skeletalSnapshot(2,{}, {bindAnchors:bindingAnchors()}),skeletalClock(.01)).ok);
});
test('invalid calibration coordinates and malformed hashes reject before controller creation',()=>{
 const b=bindingFixture();b.bindAnchors.kneeL.x=NaN;assert.throws(()=>createCalibratedGarmentController(b,bindingReceipt(b)),/calibrated_garment_binding/);
 const q=bindingFixture();q.artworkSha256='not-a-hash';assert.throws(()=>createCalibratedGarmentController(q,bindingReceipt(q)),/calibrated_garment_binding/);
});
test('actual renderer exports independent bind anchors for calibrated garment admission',()=>{
 const fs=require('node:fs'),path=require('node:path'),source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 const i=source.indexOf('function garment89Pose('),j=source.indexOf('function garment89Read(',i);assert.ok(i>=0&&j>i);
 const pose=new Function(source.slice(i,j)+'\nreturn garment89Pose;')(),anchors=bindingAnchors(),arms={},legs={};
 for(const side of ['L','R']){
 arms[side]={elbow:anchors['elbow'+side],wrist:anchors['wrist'+side],upper:0,lower:0,hand:0};
 legs[side]={knee:anchors['knee'+side],foot:anchors['ankle'+side],upperAngle:0,lowerAngle:0,footAngle:0};
 }
 const b=bindingFixture(),c=createCalibratedGarmentController(b,bindingReceipt(b));c.begin(1);
 const frame=pose(anchors,{x:0,y:0},null,arms,legs,true);assert.deepEqual(frame.bindAnchors,anchors);assert.ok(c.update({...frame,sequence:1},skeletalClock()).ok);
 anchors.kneeR.x+=2;assert.equal(frame.bindAnchors.kneeR.x,20);
 const changed=pose(anchors,{x:0,y:0},null,arms,legs,true);assert.equal(c.update({...changed,sequence:2},skeletalClock(.02)).error,'garment_calibration_mismatch');
});

const verificationPlatform={subtle:require('node:crypto').webcrypto.subtle,Encoder:require('node:util').TextEncoder,Decoder:require('node:util').TextDecoder};
const byteText=s=>new verificationPlatform.Encoder().encode(s);
const digestText=async bytes=>Array.from(new Uint8Array(await verificationPlatform.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
async function reviewedBytes(){
 const artworkBytes=byteText('fixture artwork'),rigBytes=byteText('fixture rig'),b=bindingFixture();
 b.artworkSha256=await digestText(artworkBytes);b.rigSha256=await digestText(rigBytes);
 b.bindingSha256=await digestText(byteText(canonicalGarmentBinding(b)));
 const bindingBytes=byteText(JSON.stringify(b)),review={...bindingReceipt(b),bindingFileSha256:await digestText(bindingBytes)};
 return {bytes:{artworkBytes,rigBytes,bindingBytes},review,b};
}
test('verified asset loader checks real digests and admits calibrated fixture',async()=>{
 const {bytes,review}=await reviewedBytes();
 const c=await loadCalibratedGarmentController(bytes,review,verificationPlatform);assert.ok(c.begin(1));
 assert.ok(c.update(skeletalSnapshot(1,{}, {bindAnchors:bindingAnchors()}),skeletalClock()).sweepVerified);
});
test('each tampered file is rejected even when review flags remain true',async()=>{
 const {bytes,review}=await reviewedBytes();
 for(const k of Object.keys(bytes)){const changed=new Uint8Array(bytes[k]);changed[0]^=1;
 await assert.rejects(loadCalibratedGarmentController({...bytes,[k]:changed},review,verificationPlatform),/garment_asset_digest_mismatch/);}
});
test('semantic geometry tampering rejects even if detached raw file digest matches',async()=>{
 const {bytes,review,b}=await reviewedBytes();b.mesh.vertices[2].x+=.1;
 const bindingBytes=byteText(JSON.stringify(b));
 await assert.rejects(loadCalibratedGarmentController({...bytes,bindingBytes},{...review,bindingFileSha256:await digestText(bindingBytes)},verificationPlatform),/garment_binding_digest_mismatch/);
});
test('canonical binding digest ignores key order and only the top-level digest field',()=>{
 const b=bindingFixture(),reordered=Object.fromEntries(Object.entries(b).reverse());
 assert.equal(canonicalGarmentBinding(b),canonicalGarmentBinding(reordered));
 assert.equal(canonicalGarmentBinding(b),canonicalGarmentBinding({...b,bindingSha256:'changed'}));
 assert.ok(canonicalGarmentBinding(b)!==canonicalGarmentBinding({...b,mesh:{...b.mesh,bindingSha256:'changed'}}));
});
test('missing trust approval and unavailable crypto fail closed',async()=>{
 const {bytes,review}=await reviewedBytes();
 await assert.rejects(loadCalibratedGarmentController(bytes,{...review,bindGeometryReviewed:false},verificationPlatform),/garment_review_record/);
 await assert.rejects(loadCalibratedGarmentController(bytes,review,{}),/garment_verification_unavailable/);
 await assert.rejects(loadCalibratedGarmentController({...bytes,artworkBytes:new Uint8Array(0)},review,verificationPlatform),/garment_asset_bytes/);
});
test('verification owns byte copies before asynchronous digest and ignores later caller mutation',async()=>{
 const {bytes,review}=await reviewedBytes();
 const pending=loadCalibratedGarmentController(bytes,review,verificationPlatform);
 bytes.bindingBytes.fill(0);review.bindGeometryReviewed=false;
 const c=await pending;assert.ok(c.begin(1));
});

function alphaFixture(w,h,visible){const rgba=new Uint8ClampedArray(w*h*4);for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=(y*w+x)*4;rgba[i]=77;rgba[i+3]=visible(x,y)?128:0;}return rgba;}
test('mesh draft crops to visible alpha and retains exact source UV and canvas coordinates',()=>{
 const rgba=alphaFixture(20,24,(x,y)=>x>=3&&x<15&&y>=5&&y<21),original=rgba.slice(),q=prepareGarmentMeshDraft({rgba,width:20,height:24,x:100,y:200,cellSize:4});
 assert.deepEqual(q.alphaBounds,{x:3,y:5,w:12,h:16});assert.equal(q.visiblePixels,192);assert.equal(q.triangles.length,24);assert.equal(q.vertices.length,20);assert.equal(q.boundaryEdges.length,14);
 for(const v of q.vertices){assert.ok(Math.abs(v.x-(100+v.u*20))<1e-9);assert.ok(Math.abs(v.y-(200+v.v*24))<1e-9);assert.equal(v.pinned,null);assert.deepEqual(v.weights,[]);}
 assert.ok(rgba.every((v,i)=>v===original[i]));assert.equal(q.productionReady,false);
});
test('mesh draft skips transparent cells and retains interior hole boundaries',()=>{
 const rgba=alphaFixture(12,12,(x,y)=>!(x>=4&&x<8&&y>=4&&y<8)),q=prepareGarmentMeshDraft({rgba,width:12,height:12,cellSize:4});
 assert.equal(q.triangles.length,16);assert.equal(q.boundaryEdges.length,16);
 for(const tri of q.triangles){const points=tri.map(i=>q.vertices[i]);const cx=points.reduce((a,p)=>a+p.x,0)/3,cy=points.reduce((a,p)=>a+p.y,0)/3;assert.ok(!(cx>4&&cx<8&&cy>4&&cy<8));}
});
test('partial edge cells and one-pixel alpha produce nondegenerate triangles',()=>{
 const q=prepareGarmentMeshDraft({rgba:alphaFixture(9,11,(x,y)=>x===8&&y===10),width:9,height:11,cellSize:4});
 assert.equal(q.vertices.length,4);assert.equal(q.triangles.length,2);assert.deepEqual(q.alphaBounds,{x:8,y:10,w:1,h:1});
 for(const tri of q.triangles){const [a,b,c]=tri.map(i=>q.vertices[i]);assert.ok((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)>0);}
});
test('mesh draft refuses empty overlays, malformed data and excessive topology',()=>{
 assert.throws(()=>prepareGarmentMeshDraft({rgba:new Uint8Array(64),width:4,height:4}),/garment_draft_empty/);
 assert.throws(()=>prepareGarmentMeshDraft({rgba:new Uint8Array(3),width:4,height:4}),/garment_draft_input/);
 assert.throws(()=>prepareGarmentMeshDraft({rgba:alphaFixture(128,128,()=>true),width:128,height:128,cellSize:4}),/garment_draft_mesh_budget/);
});
test('unreviewed mesh draft cannot directly activate bound garment physics',()=>{
 const q=prepareGarmentMeshDraft({rgba:alphaFixture(12,12,()=>true),width:12,height:12,cellSize:4});
 assert.throws(()=>createBoundGarmentMesh(q,fabric(),['ShoulderL']),/invalid_live2d_wardrobe/);
});

test('attachment draft preserves UV, shared seam topology and source immutability',()=>{
 const d=prepareGarmentMeshDraft({rgba:alphaFixture(12,12,()=>true),width:12,height:12,cellSize:4}),before=JSON.stringify(d);
 const q=prepareGarmentAttachmentDraft(d,[{vertex:0,bone:'ShoulderL',pinned:true},{vertex:2,bone:'ElbowL',pinned:false}]);
 assert.equal(JSON.stringify(d),before);assert.deepEqual(q.mesh.triangles,d.triangles);
 assert.deepEqual(q.mesh.vertices.map(v=>[v.u,v.v]),d.vertices.map(v=>[v.u,v.v]));
 assert.equal(q.mesh.vertices[0].pinned,true);assert.deepEqual(q.mesh.vertices[0].weights,[{bone:'ShoulderL',weight:1}]);
 assert.ok(q.mesh.vertices.every(v=>Math.abs(v.weights.reduce((s,w)=>s+w.weight,0)-1)<1e-10&&v.weights.length<=4));
 assert.equal(q.productionReady,false);
 assert.doesNotThrow(()=>createBoundGarmentMesh(q.mesh,fabric(),q.boneIds));
 assert.throws(()=>createCalibratedGarmentController(q,{}),/calibrated_garment_binding/);
});
test('attachment weights cannot cross disconnected garment sections',()=>{
 const d=prepareGarmentMeshDraft({rgba:alphaFixture(16,4,(x)=>x<4||x>=12),width:16,height:4,cellSize:4});
 const anchors=[{vertex:0,bone:'ShoulderL',pinned:true},{vertex:4,bone:'HipR',pinned:true}];
 const q=prepareGarmentAttachmentDraft(d,anchors);assert.equal(q.components.length,2);
 for(const v of q.mesh.vertices)assert.deepEqual(v.weights,[{bone:v.x<8?'ShoulderL':'HipR',weight:1}]);
 assert.throws(()=>prepareGarmentAttachmentDraft(d,anchors.slice(0,1)),/garment_attachment_component/);
});
test('attachment drafts reject duplicate anchors, unknown bones and invalid topology',()=>{
 const d=prepareGarmentMeshDraft({rgba:alphaFixture(8,8,()=>true),width:8,height:8,cellSize:4}),a={vertex:0,bone:'Chest',pinned:true};
 assert.throws(()=>prepareGarmentAttachmentDraft(d,[a,a]),/garment_attachment_anchor/);
 assert.throws(()=>prepareGarmentAttachmentDraft(d,[{...a,bone:'Unknown'}]),/garment_attachment_anchor/);
 assert.throws(()=>prepareGarmentAttachmentDraft({...d,triangles:[[0,0,1]]},[a]),/garment_attachment_triangle/);
});
test('attachment drafts retain at most four deterministic influences',()=>{
 const d=prepareGarmentMeshDraft({rgba:alphaFixture(16,16,()=>true),width:16,height:16,cellSize:4});
 const a=['Chest','Spine','Pelvis','ShoulderL','ShoulderR'].map((bone,vertex)=>({bone,vertex,pinned:vertex===0}));
 const q=prepareGarmentAttachmentDraft(d,a),r=prepareGarmentAttachmentDraft(d,a);
 assert.deepEqual(q,r);assert.ok(q.mesh.vertices.slice(5).every(v=>v.weights.length===4));
});

const seamFixture=()=>({vertices:[{x:0,y:0,pinned:true},{x:10,y:0,pinned:false},{x:10,y:10,pinned:false},{x:10,y:0,pinned:true},{x:20,y:0,pinned:false},{x:10,y:10,pinned:false}],triangles:[[0,1,2],[3,4,5]],seams:[[1,3],[2,5]]});
test('split garment seams remain coincident under 120 changing force frames',()=>{
 const m=seamFixture(),s=createGarmentMesh(m,fabric());
 for(let i=0;i<120;i++){const q=s.step({dt:1/60,x:Math.sin(i/15)*.5,y:Math.cos(i/15)*.5});assert.ok(q.ok);
 for(const [a,b] of m.seams)assert.deepEqual(q.vertices[a],q.vertices[b]);assert.ok(q.maxEdgeStrain<=.12001);}
});
test('bound seams remain coincident during adaptive rotation and translation',()=>{
 const m=seamFixture();m.vertices.forEach((v,i)=>v.weights=[{bone:i===4?'ElbowR':'Chest',weight:1}]);
 const s=createBoundGarmentMesh(m,fabric(),['Chest','ElbowR']);
 for(let i=0;i<120;i++){const base=rigid(10*Math.sin(i/20),i/10,2);
 const q=s.step({dt:1/60,x:.3,y:.1,transforms:{Chest:base,ElbowR:base},colliders:[],continuousCollision:true,adaptiveMovement:true});
 assert.ok(q.ok);for(const [a,b] of m.seams)assert.deepEqual(q.vertices[a],q.vertices[b]);assert.ok(q.maxEdgeStrain<=.12001);}
});
test('seam pairing rejects gaps, repeated indices and malformed inputs',()=>{
 for(const seams of [[[0,1]],[[1,3],[1,5]],[[1,1]],[[1,99]],null])assert.throws(()=>createGarmentMesh({...seamFixture(),seams},fabric()),/mesh_seam/);
});
test('conflicting skeletal seam targets fail closed rather than tearing',()=>{
 const m=seamFixture();m.vertices.forEach((v,i)=>v.weights=[{bone:i===3?'ElbowR':'Chest',weight:1}]);
 const s=createBoundGarmentMesh(m,fabric(),['Chest','ElbowR']);
 const q=s.step({dt:0,x:0,y:0,transforms:{Chest:rigid(),ElbowR:rigid(0,1,0)}});
 assert.equal(q.ok,false);assert.equal(q.error,'invalid_garment_pose');assert.equal(q.vertices,undefined);
});
test('seam constraints do not bypass body collision rejection',()=>{
 const s=createGarmentMesh(seamFixture(),fabric());
 const q=s.step({dt:0,x:0,y:0,colliders:[{x:10,y:0,radius:2}]});
 assert.equal(q.ok,false);assert.equal(q.vertices,undefined);
});

const collisionDraftFixture=()=>{
 const landmarks={chestL:{x:100,y:100},chestR:{x:140,y:100},underarmL:{x:105,y:120},underarmR:{x:135,y:120},shoulderL:{x:85,y:100},shoulderR:{x:155,y:100},elbowL:{x:75,y:145},elbowR:{x:165,y:145},wristL:{x:70,y:190},wristR:{x:170,y:190},abdomenTop:{x:120,y:130},abdomenBottom:{x:120,y:170},hipL:{x:100,y:180},hipR:{x:140,y:180},kneeL:{x:95,y:240},kneeR:{x:145,y:240}};
 const selected=['shoulderL','shoulderR','underarmL','underarmR','upperArmL','upperArmR','forearmL','forearmR','chest','abdomen','hips','thighL','thighR'];
 return {space:'rig-canvas-before-scene-composite',landmarks,selected,radii:Object.fromEntries(selected.map(k=>[k,4])),clearance:2};
};
test('anatomical collision draft uses explicit radii and bilateral bone landmarks without approving artwork',()=>{
 const input=collisionDraftFixture(),before=JSON.stringify(input),q=prepareGarmentCollisionDraft(input);
 assert.equal(q.regions.length,13);assert.equal(q.productionReady,false);assert.equal(q.collisionModel,'planar-exclusion-only');
 assert.ok(q.regions.every(r=>r.radius===6&&r.resolveEdges));assert.equal(JSON.stringify(input),before);
 const arm=q.regions.find(r=>r.id==='upperArmL');assert.deepEqual(arm.a,{bone:'ShoulderL',x:85,y:100});assert.deepEqual(arm.b,{bone:'ElbowL',x:75,y:145});
 assert.throws(()=>createCalibratedGarmentController(q,{}),/calibrated_garment_binding/);
});
test('collision region drafts allow explicit garment-specific subsets and reject invalid measurements',()=>{
 const i=collisionDraftFixture(),single={...i,selected:['hips'],radii:{hips:5}};
 assert.equal(prepareGarmentCollisionDraft(single).regions.length,1);
 for(const bad of [{...i,selected:['unknown']},{...i,clearance:-1},{...i,radii:{}},{...i,landmarks:{}},{...i,selected:[...i.selected,'hips']},{...single,radii:{hips:350}},{...single,landmarks:{hipL:{x:1,y:1},hipR:{x:1,y:1}}}])assert.throws(()=>prepareGarmentCollisionDraft(bad),/garment_collision_/);
});
test('all thirteen authored regions project through the existing adaptive controller for 120 frames',()=>{
 const i=collisionDraftFixture(),q=prepareGarmentCollisionDraft(i);
 const mesh={vertices:[{x:300,y:300,pinned:true,weights:[{bone:'Root',weight:1}]},{x:320,y:300,pinned:false,weights:[{bone:'Root',weight:1}]},{x:300,y:320,pinned:false,weights:[{bone:'Root',weight:1}]}],triangles:[[0,1,2]]};
 const c=createSkeletalGarmentController(mesh,fabric(),['Root'],q.regions);assert.ok(c.begin(1));
 const bones=[...new Set(['Root',...q.regions.flatMap(r=>[r.a.bone,r.b.bone])])];
 for(let n=0;n<120;n++){const t=n/60,transforms=Object.fromEntries(bones.map((b,j)=>[b,rigid(b==='Root'?0:2*Math.sin(t*4+j),t*2,Math.sin(t*3+j)*.4)]));
 const frame=c.update({space:i.space,sequence:n,transforms,unsupported:[]},{session:1,time:t,x:.2,y:.1});assert.ok(frame.ok);
 for(const r of q.regions){const k=frame.colliders.find(v=>v.id===r.id),a=transforms[r.a.bone],b=transforms[r.b.bone];assert.equal(k.ax,a.a*r.a.x+a.c*r.a.y+a.e);assert.equal(k.by,b.b*r.b.x+b.d*r.b.y+b.f);}
 }
});

const depthDraftFixture=()=>{
 const parts=[{id:'HairBack',kind:'hair',order:0},{id:'Rear',kind:'garment',garmentId:'Top',section:'rear',order:1},{id:'Body',kind:'body',order:2},{id:'Front',kind:'garment',garmentId:'Top',section:'front',order:3},{id:'Sleeve',kind:'garment',garmentId:'Top',section:'sleeve',order:4},{id:'HairFront',kind:'hair',order:5}];
 const overlaps=[['HairBack','Body'],['Rear','Body'],['Body','Front'],['Front','Sleeve'],['Sleeve','HairFront'],['Front','HairFront'],['Body','Sleeve']];
 const relations=overlaps.map(([behind,inFront])=>({behind,inFront}));
 return {space:'rig-canvas-before-scene-composite',parts,overlaps,poses:[{id:'Neutral',relations},{id:'Raised',relations:relations.map(r=>r.behind==='Front'&&r.inFront==='Sleeve'?{behind:'Sleeve',inFront:'Front'}:r)}]};
};
test('depth drafts preserve body and hair layers while allowing explicit sleeve order changes',()=>{
 const i=depthDraftFixture(),before=JSON.stringify(i),q=prepareGarmentDepthDraft(i);
 assert.deepEqual(q.poses[0].drawOrder,['HairBack','Rear','Body','Front','Sleeve','HairFront']);
 assert.deepEqual(q.poses[1].drawOrder,['HairBack','Rear','Body','Sleeve','Front','HairFront']);
 assert.equal(q.productionReady,false);assert.equal(JSON.stringify(i),before);
 assert.throws(()=>createCalibratedGarmentController(q,{}),/calibrated_garment_binding/);
});
test('depth draft rejects incomplete, repeated and contradictory overlap declarations',()=>{
 const i=depthDraftFixture(),p=i.poses[0],relations=p.relations;
 for(const bad of [{...i,poses:[{...p,relations:relations.slice(1)}]},{...i,parts:[...i.parts,i.parts[0]]},{...i,overlaps:[...i.overlaps,i.overlaps[0]]},{...i,poses:[{...p,relations:relations.map((r,n)=>n===0?{behind:'Body',inFront:'Ghost'}:r)}]}])assert.throws(()=>prepareGarmentDepthDraft(bad),/garment_depth_/);
 assert.throws(()=>prepareGarmentDepthDraft({...i,poses:[{...p,relations:relations.map(r=>r.behind==='Body'&&r.inFront==='Sleeve'?{behind:'Sleeve',inFront:'Body'}:r)}]}),/garment_depth_cycle/);
});
test('120 alternating pose plans satisfy all 840 declared overlap relations',()=>{
 const i=depthDraftFixture();
 for(let n=0;n<120;n++){const q=prepareGarmentDepthDraft({...i,poses:[i.poses[n%2]]}).poses[0];
 for(const r of q.relations)assert.ok(q.drawOrder.indexOf(r.behind)<q.drawOrder.indexOf(r.inFront));
 assert.equal(new Set(q.drawOrder).size,i.parts.length);}
});
test('depth draft tie-breaking is deterministic when independent input parts are reordered',()=>{
 const i=depthDraftFixture();i.parts.forEach(p=>p.order=0);
 const a=prepareGarmentDepthDraft(i),b=prepareGarmentDepthDraft({...i,parts:[...i.parts].reverse()});
 assert.deepEqual(a.poses,b.poses);
});

const coverageFixture=()=>{
 const parts=[{id:'Rear',kind:'garment',garmentId:'Top',section:'rear',order:0},{id:'Body',kind:'body',order:1},{id:'Front',kind:'garment',garmentId:'Top',section:'front',order:2},{id:'Hair',kind:'hair',order:3}];
 const overlaps=[['Rear','Body'],['Body','Front'],['Front','Hair'],['Body','Hair']];
 const depth={space:'rig-canvas-before-scene-composite',parts,overlaps,poses:[{id:'Neutral',relations:overlaps.map(([behind,inFront])=>({behind,inFront}))}]};
 const alpha=(...a)=>new Uint8Array(a);
 return {width:3,height:2,depth,poseId:'Neutral',layers:[{id:'Rear',alpha:alpha(255,255,255,255,255,255)},{id:'Body',alpha:alpha(255,255,255,0,255,255)},{id:'Front',alpha:alpha(255,255,0,255,128,255),mask:alpha(255,0,255,255,255,255)},{id:'Hair',alpha:alpha(0,255,0,0,0,0)}],targets:[{id:'Body',required:alpha(255,255,255,255,255,0),garmentIds:['Rear','Front']}]};
};
test('coverage audit distinguishes garment gaps, hair occlusion and missing body artwork',()=>{
 const i=coverageFixture(),q=auditGarmentCoverage(i),t=q.targets[0];
 assert.equal(q.passed,false);assert.equal(q.productionReady,false);assert.equal(t.requiredPixels,5);assert.equal(t.coveredPixels,1);assert.equal(t.gapPixels,3);assert.equal(t.missingBodyPixels,1);
 assert.equal(t.hairOccludedGapPixels,1);assert.equal(t.visibleBodyGapPixels,2);assert.deepEqual([...t.gapMask],[0,255,255,255,255,0]);
});
test('garment alpha masking preserves original source bytes and produces independent outputs',()=>{
 const i=coverageFixture(),before=i.layers.map(l=>[...l.alpha]),q=auditGarmentCoverage(i);
 const front=q.maskedGarments.find(l=>l.id==='Front');assert.equal(front.clippedPixels,1);assert.deepEqual([...front.alpha],[255,0,0,255,128,255]);
 front.alpha.fill(0);assert.deepEqual(i.layers.map(l=>[...l.alpha]),before);
 assert.throws(()=>auditGarmentCoverage({...i,layers:i.layers.map(l=>l.id==='Body'?{...l,mask:l.alpha}:l)}),/garment_coverage_layer/);
});
test('coverage accepts fully covered required pixels and cannot count rear cloth as front coverage',()=>{
 const i=coverageFixture();i.targets[0].required=new Uint8Array([255,0,0,0,0,255]);assert.equal(auditGarmentCoverage(i).passed,true);
 i.targets[0].garmentIds=['Rear'];const q=auditGarmentCoverage(i);assert.equal(q.passed,false);assert.equal(q.targets[0].gapPixels,2);
});
test('coverage rejects malformed planes, unknown pose and empty target masks',()=>{
 const i=coverageFixture();
 for(const bad of [{...i,poseId:'Unknown'},{...i,targets:[{...i.targets[0],required:new Uint8Array(6)}]},{...i,layers:i.layers.slice(1)},{...i,minCoverage:0},{...i,layers:i.layers.map(l=>l.id==='Front'?{...l,alpha:new Uint8Array(1)}:l)}])assert.throws(()=>auditGarmentCoverage(bad),/garment_coverage_/);
});
test('coverage alpha multiplication respects partial masks and configurable thresholds',()=>{
 const i=coverageFixture();i.targets[0].required=new Uint8Array([255,0,0,0,0,0]);
 i.layers[2].mask[0]=128;assert.equal(auditGarmentCoverage({...i,minCoverage:128}).passed,true);assert.equal(auditGarmentCoverage({...i,minCoverage:129}).passed,false);
});

const pipelineFixture=(count=60)=>{
 const width=32,height=24,n=width*height,rgba=new Uint8Array(8*8*4);for(let i=3;i<rgba.length;i+=4)rgba[i]=255;
 const space='rig-canvas-before-scene-composite',parts=[{id:'Body',kind:'body',order:0},{id:'Top',kind:'garment',garmentId:'Shirt',section:'front',order:1},{id:'Hair',kind:'hair',order:2}],overlaps=[['Body','Top'],['Top','Hair']];
 const depth={space,parts,overlaps,poses:[{id:'Neutral',relations:overlaps.map(([behind,inFront])=>({behind,inFront}))}]};
 return {partId:'Top',width,height,texture:{rgba,width:8,height:8,x:4,y:4,cellSize:4},anchors:[{vertex:0,bone:'Root',pinned:true}],material:fabric(),collision:{space,landmarks:{hipL:{x:100,y:100},hipR:{x:120,y:100}},selected:['hips'],radii:{hips:2}},depth,frames:Array.from({length:count},(_,i)=>{
 const dx=Math.floor(i/10),body=new Uint8Array(n),required=new Uint8Array(n);
 for(let y=4;y<12;y++)for(let x=4+dx;x<12+dx;x++){body[y*width+x]=255;required[y*width+x]=255;}
 return {snapshot:{space,sequence:i,transforms:{Root:rigid(0,dx),HipL:rigid(),HipR:rigid()},unsupported:[]},clock:{time:i/60,x:0,y:0},poseId:'Neutral',layers:[{id:'Body',alpha:body},{id:'Hair',alpha:new Uint8Array(n)}],targets:[{id:'Body',required,garmentIds:['Top']}]};
 })};
};
test('unified authoring replay rasterizes actual mesh UVs across sixty accepted moving frames',()=>{
 const i=pipelineFixture(),before=[...i.texture.rgba],q=replayGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);
 assert.equal(q.frames.reduce((s,f)=>s+f.targets[0].coveredPixels,0),3840);assert.deepEqual([...i.texture.rgba],before);
 assert.throws(()=>createCalibratedGarmentController(q,{}),/calibrated_garment_binding/);
});
test('unified replay stops at first masking coverage failure',()=>{
 const i=pipelineFixture(3);i.frames[1].mask=new Uint8Array(i.width*i.height);
 const q=replayGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.index,1);assert.equal(q.failure.stage,'coverage');assert.equal(q.frames.length,2);
 assert.equal(q.frames[1].targets[0].gapPixels,64);
});
test('unified replay stops before rasterizing a rejected skeletal frame',()=>{
 const i=pipelineFixture(3);i.frames[1].snapshot.unsupported=['Root'];
 const q=replayGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'physics');assert.equal(q.failure.index,1);assert.equal(q.frames.length,1);
});
test('unified replay does not fill transparent source texture holes',()=>{
 const i=pipelineFixture(1);i.texture.rgba[(3*8+3)*4+3]=0;
 const q=replayGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames[0].targets[0].gapPixels,1);
});
test('unified replay refuses externally supplied garment alpha and unsupported frame budgets',()=>{
 const i=pipelineFixture(1);i.frames[0].layers[0]={id:'Top',alpha:new Uint8Array(i.width*i.height)};
 assert.throws(()=>replayGarmentAuthoringPipeline(i),/garment_pipeline_frame/);
 assert.throws(()=>replayGarmentAuthoringPipeline(pipelineFixture(121)),/garment_pipeline_input/);
});

const multiPipelineFixture=(count=60)=>{
 const base=pipelineFixture(count),space=base.depth.space;
 const parts=[{id:'Body',kind:'body',order:0},{id:'Left',kind:'garment',garmentId:'Shirt',section:'panel',order:1},{id:'Right',kind:'garment',garmentId:'Shirt',section:'panel',order:2},{id:'Hair',kind:'hair',order:3}],overlaps=[['Body','Left'],['Body','Right'],['Left','Right'],['Right','Hair']];
 const section=(partId,x,bone)=>{const rgba=new Uint8Array(4*8*4);for(let i=3;i<rgba.length;i+=4)rgba[i]=255;
 return {partId,texture:{rgba,width:4,height:8,x,y:4,cellSize:4},anchors:[{vertex:0,bone,pinned:true}],material:base.material,collision:base.collision};};
 return {width:base.width,height:base.height,depth:{space,parts,overlaps,poses:[{id:'Neutral',relations:overlaps.map(([behind,inFront])=>({behind,inFront}))}]},
 sections:[section('Left',4,'Chest'),section('Right',8,'Spine')],
 seams:[[{partId:'Left',vertex:1},{partId:'Right',vertex:0}],[{partId:'Left',vertex:2},{partId:'Right',vertex:3}],[{partId:'Left',vertex:4},{partId:'Right',vertex:5}]],
 frames:base.frames.map(f=>({...f,snapshot:{...f.snapshot,transforms:{Chest:f.snapshot.transforms.Root,Spine:{...f.snapshot.transforms.Root},HipL:rigid(),HipR:rigid()}},targets:f.targets.map(t=>({...t,garmentIds:['Left','Right']}))}))};
};
test('multi-garment replay shares clock and validates 180 seam pairs and combined coverage',()=>{
 const i=multiPipelineFixture(),q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);assert.equal(q.seamCount,3);
 assert.equal(q.frames.reduce((s,f)=>s+f.targets[0].coveredPixels,0),3840);
 assert.ok(q.frames.every(f=>f.sections.length===2&&f.maxSeamGap===0));
});
test('multi-garment replay rejects split seam before accepting frame',()=>{
 const i=multiPipelineFixture(3);i.frames[1].snapshot.transforms.Spine.e=1;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.stage,'seam');assert.equal(q.failure.gap,1);
});
test('multi-garment replay rejects any section physics failure atomically in report',()=>{
 const i=multiPipelineFixture(3);i.frames[1].snapshot.unsupported=['Spine'];
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.partId,'Right');assert.equal(q.failure.stage,'physics');
});
test('multi-garment replay rejects combined coverage failure without accepting partial frame',()=>{
 const i=multiPipelineFixture(3);i.frames[1].masks={Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.stage,'coverage');assert.equal(q.failure.targets[0].gapPixels,32);
});
test('multi-garment replay rejects external garment alpha and invalid seam pairing',()=>{
 const i=multiPipelineFixture(1);i.frames[0].layers[0]={id:'Left',alpha:new Uint8Array(i.width*i.height)};
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/multi_garment_frame/);
 const j=multiPipelineFixture(1);j.seams[0][1].vertex=1;assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/multi_garment_seam_rest_gap/);
 const k=multiPipelineFixture(1);k.depth.parts.find(p=>p.id==='Right').garmentId='Other';assert.throws(()=>replayMultiGarmentAuthoringPipeline(k),/multi_garment_seam/);
});

test('coupled sections solve shared seams during differential skeletal movement and changing force',()=>{
 const i=multiPipelineFixture(60);i.coupled=true;
 for(let n=0;n<i.frames.length;n++){i.frames[n].snapshot.transforms.Spine.e+=.12*Math.sin(n/8);i.frames[n].clock.x=.1*Math.sin(n/7);}
 const q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.deepEqual(q.solverGroups,[['Left','Right']]);
 assert.equal(q.frames.length,60);assert.ok(q.frames.every(f=>f.maxSeamGap===0));
 assert.equal(q.frames.reduce((n,f)=>n+f.targets[0].coveredPixels,0),3840);
});
test('coupled solver rejects conflicting pinned seam targets',()=>{
 const i=multiPipelineFixture(3);i.coupled=true;i.sections[0].anchors=[{vertex:1,bone:'Chest',pinned:true}];i.frames[1].snapshot.transforms.Spine.e=.2;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.stage,'physics');assert.equal(q.failure.error,'invalid_garment_pose');
});
test('coupled seam groups reject incompatible materials and collision regions',()=>{
 const i=multiPipelineFixture(1);i.coupled=true;i.sections[1].material={...i.sections[1].material,damping:9};
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/multi_garment_coupled_material_or_regions/);
 const j=multiPipelineFixture(1);j.coupled=true;j.sections[1].collision={...j.sections[1].collision,radii:{hips:3}};
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/multi_garment_coupled_material_or_regions/);
});
test('uncoupled clothing remains independently solved with different materials',()=>{
 const i=multiPipelineFixture(3);i.coupled=true;i.seams=[];i.sections[1].material={...i.sections[1].material,damping:9};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.deepEqual(q.solverGroups,[['Left'],['Right']]);
});
test('coupling retains rejection of failed coverage and invalid policy',()=>{
 const i=multiPipelineFixture(3);i.coupled=true;i.frames[1].masks={Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.stage,'coverage');
 assert.throws(()=>replayMultiGarmentAuthoringPipeline({...i,coupled:'yes'}),/multi_garment_coupling_policy/);
});

const layeredInteractionFixture=(count=60,depth=3,overlap=true)=>{
 const i=multiPipelineFixture(count);i.seams=[];i.depth.parts.find(p=>p.id==='Right').garmentId='Jacket';
 if(overlap){i.sections[1].texture.x=6;
 for(const f of i.frames){const required=f.targets[0].required,dx=Math.floor(f.snapshot.sequence/10);
 for(let y=4;y<12;y++)for(let x=10+dx;x<12+dx;x++)required[y*i.width+x]=0;}}
 i.interactions={thickness:{Left:2,Right:2},pairs:[{inner:'Left',outer:'Right',clearance:.25,maxCompression:.5}],poseDepths:{Neutral:{Left:0,Right:depth}}};return i;
};
test('layered interaction allows projected overlap with verified depth clearance through sixty frames',()=>{
 const q=replayMultiGarmentAuthoringPipeline(layeredInteractionFixture());
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);assert.equal(q.interactionPairCount,1);
 assert.ok(q.frames.every(f=>f.interactions[0].overlap&&f.interactions[0].separation===1));
 assert.equal(q.frames.reduce((s,f)=>s+f.targets[0].coveredPixels,0),2880);
});
test('layered interaction bounds compression and rejects excessive penetration',()=>{
 const a=replayMultiGarmentAuthoringPipeline(layeredInteractionFixture(3,1.8));assert.equal(a.passed,true);assert.ok(Math.abs(a.frames[0].interactions[0].compression-.2)<1e-8);
 const b=replayMultiGarmentAuthoringPipeline(layeredInteractionFixture(3,1.5));assert.equal(b.passed,false);assert.equal(b.frames.length,0);assert.equal(b.failure.error,'garment_interaction_clearance');
});
test('layered interaction rejects reversed depth ordering for overlapping layers',()=>{
 const q=replayMultiGarmentAuthoringPipeline(layeredInteractionFixture(3,-3));assert.equal(q.passed,false);assert.equal(q.failure.stage,'interaction');assert.equal(q.failure.error,'garment_interaction_depth_order');
});
test('touching fabric boundaries are not positive-area overlap',()=>{
 const q=replayMultiGarmentAuthoringPipeline(layeredInteractionFixture(3,0,false));assert.equal(q.passed,true);assert.ok(q.frames.every(f=>!f.interactions[0].overlap));
});
test('interaction authoring rejects missing depth, excessive compression and same garment pairs',()=>{
 const i=layeredInteractionFixture(1);delete i.interactions.poseDepths.Neutral.Right;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_depth/);
 const j=layeredInteractionFixture(1);j.interactions.pairs[0].maxCompression=2;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/garment_interaction_pair/);
 const k=layeredInteractionFixture(1);k.depth.parts.find(p=>p.id==='Right').garmentId='Shirt';
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(k),/garment_interaction_pair/);
});

test('vertex depth validates 60 changing local fabric profiles at overlap polygon vertices',()=>{
 const i=layeredInteractionFixture(60);
 for(let n=0;n<i.frames.length;n++)i.frames[n].vertexDepthOffsets={Left:[0,0,0,0,0,0],Right:[-.2,.2,.2,-.2,.2,-.2].map(v=>v+.1*Math.sin(n/8))};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.equal(q.frames.length,60);
 assert.equal(q.frames.reduce((n,f)=>n+f.interactions[0].overlapSamples,0),1200);
 assert.ok(q.frames.every(f=>f.interactions[0].depthModel==='vertex-affine'&&f.interactions[0].separation>=.7-1e-8));
});
test('local penetration is rejected even when nominal section depth is valid',()=>{
 const i=layeredInteractionFixture(3);i.frames[1].vertexDepthOffsets={Left:[0,0,0,0,0,0],Right:[-2,0,0,0,0,0]};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.error,'garment_interaction_clearance');assert.equal(q.failure.pair.separation,-1);
});
test('affine depth evaluates actual overlap rather than distant low-depth vertices',()=>{
 const i=layeredInteractionFixture(1);i.frames[0].vertexDepthOffsets={Left:[0,0,0,0,0,0],Right:[0,-2,-2,0,-2,0]};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.ok(Math.abs(q.frames[0].interactions[0].separation)<1e-8);
});
test('vertex depth rejects missing sections, malformed counts, sparse and nonfinite values',()=>{
 for(const offsets of [{Left:[0,0,0,0,0,0]}, {Left:[0],Right:[0,0,0,0,0,0]}, {Left:Array(6),Right:[0,0,0,0,0,0]}, {Left:[0,0,0,0,0,0],Right:[0,0,0,0,0,Infinity]}]){
 const i=layeredInteractionFixture(1);i.frames[0].vertexDepthOffsets=offsets;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_vertex_depth/);}
 const i=layeredInteractionFixture(1);delete i.interactions;i.frames[0].vertexDepthOffsets={};
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_vertex_depth/);
});
test('zero vertex offsets preserve constant-depth overlap classification',()=>{
 const i=layeredInteractionFixture(1),a=replayMultiGarmentAuthoringPipeline(i);
 i.frames[0].vertexDepthOffsets={Left:Array(6).fill(0),Right:Array(6).fill(0)};
 const b=replayMultiGarmentAuthoringPipeline(i);assert.equal(b.passed,true);assert.equal(b.frames[0].interactions[0].separation,a.frames[0].interactions[0].separation);
});

const depthCorrectionFixture=(count=60,max=2,rate=.25)=>{
 const i=layeredInteractionFixture(count);i.depthCorrection={maxCorrection:max,maxFrameChange:rate,iterations:32};
 for(let n=0;n<count;n++)i.frames[n].vertexDepthOffsets={Left:Array(6).fill(0),Right:Array(6).fill(-1.5+.05*Math.sin(n/8))};return i;
};
test('bounded depth correction resolves changing compression without moving pinned attachments',()=>{
 const i=depthCorrectionFixture(),before=JSON.stringify(i.frames.map(f=>f.vertexDepthOffsets)),q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.frames.length,60);assert.equal(q.productionReady,false);
 assert.ok(q.frames.every(f=>f.depthCorrection.maxPinnedCorrection===0&&f.depthCorrection.maxCorrection<=2&&f.depthCorrection.maxFrameChange<=.25&&f.interactions[0].separation>=-.25000001));
 assert.equal(q.frames.reduce((n,f)=>n+f.depthCorrection.constraints,0),1200);assert.equal(q.frames.reduce((n,f)=>n+f.targets[0].coveredPixels,0),2880);
 assert.equal(JSON.stringify(i.frames.map(f=>f.vertexDepthOffsets)),before);
});
test('depth correction fails closed when displacement budget or pinned contact makes resolution impossible',()=>{
 const a=replayMultiGarmentAuthoringPipeline(depthCorrectionFixture(1,.05));assert.equal(a.passed,false);assert.equal(a.failure.error,'garment_depth_correction_unsatisfied');
 const i=depthCorrectionFixture(1);i.sections[0].anchors=[0,1,2,4,5].map(vertex=>({vertex,bone:'Chest',pinned:true}));i.sections[1].anchors=[0,1,2,3,5].map(vertex=>({vertex,bone:'Spine',pinned:true}));
 const b=replayMultiGarmentAuthoringPipeline(i);assert.equal(b.passed,false);assert.equal(b.failure.error,'garment_depth_correction_unsatisfied');
});
test('depth correction enforces rate bounds on consecutive accepted frames',()=>{
 const i=depthCorrectionFixture(2,2,.001);i.frames[1].vertexDepthOffsets.Right.fill(-2);
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.stage,'depth-correction');
});
test('depth correction retains coverage rejection and rejects missing offsets and invalid policy',()=>{
 const i=depthCorrectionFixture(2);i.frames[1].masks={Left:new Uint8Array(i.width*i.height),Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'coverage');
 const j=depthCorrectionFixture(1);delete j.frames[0].vertexDepthOffsets;assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/garment_depth_correction_offsets/);
 assert.throws(()=>replayMultiGarmentAuthoringPipeline({...j,depthCorrection:{maxCorrection:11,maxFrameChange:1,iterations:32}}),/garment_depth_correction_policy/);
});
test('depth correction refuses discontinuous authored depth across a sewn seam',()=>{
 const i=multiPipelineFixture(1);i.depth.parts.push({id:'Outer',kind:'garment',garmentId:'Coat',section:'front',order:4});
 i.depth.overlaps.push(['Right','Outer']);i.depth.poses[0].relations.push({behind:'Right',inFront:'Outer'});
 const s=i.sections[1];i.sections.push({...s,partId:'Outer',texture:{...s.texture,x:8},anchors:[{vertex:0,bone:'Spine',pinned:true}]});
 i.interactions={thickness:{Left:1,Right:1,Outer:1},pairs:[{inner:'Right',outer:'Outer',clearance:0,maxCompression:0}],poseDepths:{Neutral:{Left:0,Right:0,Outer:3}}};
 i.depthCorrection={maxCorrection:2,maxFrameChange:1,iterations:32};
 i.frames[0].vertexDepthOffsets={Left:Array(6).fill(0),Right:Array(6).fill(1),Outer:Array(6).fill(0)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.error,'garment_depth_correction_seam');
});

const frictionFixture=(count=60,depth=1.8)=>{
 const i=layeredInteractionFixture(count,depth);
 i.friction={materials:{Left:{static:.8,dynamic:.4},Right:{static:.6,dynamic:.3}},normalGain:1,slipGain:.03,staticSpeed:1,maxLoad:.15};
 for(let n=0;n<count;n++)i.frames[n].snapshot.transforms.Spine.e+=.08*Math.sin(n/8);return i;
};
test('persistent friction feeds bounded opposing solver loads through sixty frames',()=>{
 const i=frictionFixture(),q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);
 assert.equal(q.frames[0].friction.pairs[0].mode,'new-contact');
 assert.equal(q.frames.filter(f=>f.friction.pairs[0].mode==='stick').length,59);
 assert.ok(q.frames.some(f=>f.friction.applied.some(a=>Math.abs(a.x)>0)));
 for(const f of q.frames){const a=f.friction.applied;assert.ok(a.every(v=>Math.hypot(v.x,v.y)<=.15+1e-8));assert.ok(Math.abs(a[0].x+a[1].x)<1e-8);}
 assert.equal(q.frames.reduce((s,f)=>s+f.targets[0].coveredPixels,0),2880);
});
test('sliding uses bounded dynamic friction and separated fabric has no feedback',()=>{
 const i=frictionFixture(12);i.friction.staticSpeed=.01;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.equal(q.frames.filter(f=>f.friction.pairs[0].mode==='slide').length,11);
 assert.ok(q.frames.every(f=>f.friction.pairs[0].load<=.06+1e-8));
 const a=replayMultiGarmentAuthoringPipeline(frictionFixture(12,3));assert.equal(a.passed,true);
 assert.ok(a.frames.every(f=>!f.friction.pairs[0].active&&f.friction.applied.every(v=>v.x===0&&v.y===0)));
});
test('friction validates coefficient ordering, missing materials and load limits',()=>{
 const i=frictionFixture(1);i.friction.materials.Left.dynamic=1;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_friction_material/);
 const j=frictionFixture(1);delete j.friction.materials.Right;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/garment_friction_policy/);
 const k=frictionFixture(1);k.friction.maxLoad=.6;
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(k),/garment_friction_policy/);
});
test('friction does not bypass host input or coverage rejection',()=>{
 const i=frictionFixture(3);i.frames[1].clock.x=2;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'physics');assert.equal(q.frames.length,1);
 const j=frictionFixture(3);j.frames[1].masks={Left:new Uint8Array(j.width*j.height),Right:new Uint8Array(j.width*j.height)};
 const r=replayMultiGarmentAuthoringPipeline(j);assert.equal(r.passed,false);assert.equal(r.failure.stage,'coverage');assert.equal(r.frames.length,1);
});
test('zero friction coefficients produce zero feedback without changing coverage',()=>{
 const i=frictionFixture(12);i.friction.materials={Left:{static:0,dynamic:0},Right:{static:0,dynamic:0}};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);
 assert.ok(q.frames.every(f=>f.friction.pairs[0].load===0&&f.friction.applied.every(a=>a.x===0&&a.y===0)));
});

test('local friction distributes triangle contact loads across sixty accepted frames',()=>{
 const i=frictionFixture();i.friction.mode='local';const q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);
 assert.equal(q.frames.reduce((n,f)=>n+f.friction.pairs[0].contacts,0),360);
 assert.equal(q.frames.reduce((n,f)=>n+f.friction.pairs[0].stick,0),354);
 assert.ok(q.frames.some(f=>f.friction.localApplied.some(l=>l.loadedVertices>0)));
 assert.ok(q.frames.every(f=>f.friction.localApplied.every(l=>l.maxLoad<=.15+1e-8&&l.loadedVertices<=5)));
 assert.equal(q.frames.reduce((n,f)=>n+f.targets[0].coveredPixels,0),2880);
});
test('local dynamic friction detects sliding while separated layers receive no loads',()=>{
 const i=frictionFixture(12);i.friction.mode='local';i.friction.staticSpeed=.01;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.equal(q.frames.reduce((n,f)=>n+f.friction.pairs[0].slide,0),66);
 const j=frictionFixture(12,3);j.friction.mode='local';const r=replayMultiGarmentAuthoringPipeline(j);
 assert.equal(r.passed,true);assert.ok(r.frames.every(f=>f.friction.pairs[0].contacts===0&&f.friction.localApplied.every(l=>l.loadedVertices===0)));
});
test('local friction preserves no-load behaviour for frictionless materials',()=>{
 const i=frictionFixture(12);i.friction.mode='local';i.friction.materials={Left:{static:0,dynamic:0},Right:{static:0,dynamic:0}};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.ok(q.frames.every(f=>f.friction.localApplied.every(l=>l.loadedVertices===0)));
});
test('local vertex loads cannot move pinned vertices and malformed load arrays fail closed',()=>{
 const mesh={vertices:[{x:0,y:0,pinned:true},{x:8,y:0,pinned:false},{x:0,y:8,pinned:false}],triangles:[[0,1,2]]};
 const solver=createGarmentMesh(mesh,fabric());
 const r=solver.step({dt:.016,x:0,y:0,vertexLoads:[{x:.5,y:0},{x:.1,y:0},{x:0,y:0}]});
 assert.equal(r.ok,true);assert.deepEqual(r.vertices[0],{x:0,y:0});assert.ok(r.vertices[1].x>8);
 for(const vertexLoads of [[],Array(3),[{x:1,y:0},{x:0,y:0},{x:0,y:0}]])assert.equal(solver.step({dt:.016,x:0,y:0,vertexLoads}).error,'invalid_mesh_vertex_loads');
});
test('local friction retains coverage gates and refuses unknown mode',()=>{
 const i=frictionFixture(3);i.friction.mode='local';i.frames[1].masks={Left:new Uint8Array(i.width*i.height),Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'coverage');
 const j=frictionFixture(1);j.friction.mode='unknown';assert.throws(()=>replayMultiGarmentAuthoringPipeline(j),/garment_friction_policy/);
});

const stableFrictionFixture=(count=60)=>{
 const i=frictionFixture(count);i.friction.mode='local';i.friction.stability={enterCompression:.05,exitCompression:.02,speedHysteresis:.2,pressureTime:.08,maxRisePerSecond:.12};return i;
};
test('stable local contact bounds force increases and preserves coverage across sixty frames',()=>{
 const i=stableFrictionFixture(),q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.frames.length,60);assert.equal(q.productionReady,false);
 assert.equal(q.frames.reduce((n,f)=>n+f.friction.pairs[0].contacts,0),360);
 assert.ok(q.frames.every(f=>f.friction.pairs[0].maxRise<=.12/60+1e-8));
 assert.equal(q.frames.reduce((n,f)=>n+f.targets[0].coveredPixels,0),2880);
});
test('compression hysteresis retains established contacts and releases below exit threshold',()=>{
 const i=stableFrictionFixture(12);
 for(let n=0;n<12;n++)i.frames[n].vertexDepthOffsets={Left:Array(6).fill(0),Right:Array(6).fill(n===0?0:n<5?.17:n<8?.19:0)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);
 assert.deepEqual(q.frames.map(f=>f.friction.pairs[0].contacts),[6,6,6,6,6,0,0,0,6,6,6,6]);
 assert.equal(q.frames[5].friction.pairs[0].released,6);
 assert.ok(q.frames[6].friction.localApplied.every(l=>l.loadedVertices===0));
});
test('small friction rise budgets remain enforced throughout accepted motion',()=>{
 const i=stableFrictionFixture(12);i.friction.stability.maxRisePerSecond=.001;
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);
 assert.ok(q.frames.every(f=>f.friction.pairs[0].maxRise<=.001/60+1e-8));
});
test('stability rejects invalid pressure and hysteresis settings or nonlocal modes',()=>{
 for(const patch of [{enterCompression:.01},{speedHysteresis:.6},{pressureTime:0},{maxRisePerSecond:0}]){
 const i=stableFrictionFixture(1);Object.assign(i.friction.stability,patch);
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_friction_stability/);}
 const i=stableFrictionFixture(1);i.friction.mode='centroid';assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_friction_stability/);
});
test('stable contact feedback keeps frictionless materials and coverage failure safeguards',()=>{
 const i=stableFrictionFixture(12);i.friction.materials={Left:{static:0,dynamic:0},Right:{static:0,dynamic:0}};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,true);assert.ok(q.frames.every(f=>f.friction.localApplied.every(l=>l.loadedVertices===0)));
 const j=stableFrictionFixture(3);j.frames[1].masks={Left:new Uint8Array(j.width*j.height),Right:new Uint8Array(j.width*j.height)};
 const r=replayMultiGarmentAuthoringPipeline(j);assert.equal(r.passed,false);assert.equal(r.failure.stage,'coverage');
});

test('continuous interaction sweep certifies 59 linear intervals in accepted motion',()=>{
 const i=layeredInteractionFixture(60);i.interactionSweep={maxDepth:8};const q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);
 assert.equal(q.frames.reduce((n,f)=>n+(f.interactionSweep?.intervals??0),0),944);
 assert.ok(q.frames.slice(1).every(f=>f.interactionSweep.model==='linear-endpoint-conservative'));
});
test('continuous sweep rejects tunnelling missed by endpoint checks',()=>{
 const i=layeredInteractionFixture(2,0,false);i.frames[1].snapshot.transforms.Spine.e=-8;
 for(const f of i.frames){const r=f.targets[0].required;r.fill(0);for(let y=4;y<12;y++)for(let x=4;x<8;x++)r[y*i.width+x]=255;}
 assert.equal(replayMultiGarmentAuthoringPipeline(i).passed,true);
 i.interactionSweep={maxDepth:8};const q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,false);assert.equal(q.frames.length,1);assert.equal(q.failure.error,'garment_interaction_sweep_collision');
});
test('continuous sweep rejects unresolved depth proof rather than assuming clearance',()=>{
 const i=layeredInteractionFixture(2,3);i.interactionSweep={maxDepth:0};
 for(const f of i.frames)f.vertexDepthOffsets={Left:Array(6).fill(0),Right:[0,-2,-2,0,-2,0]};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.error,'garment_interaction_sweep_unverified');
});
test('continuous sweep validates policy and requires interaction geometry',()=>{
 for(const maxDepth of [-1,13,1.5]){const i=layeredInteractionFixture(1);i.interactionSweep={maxDepth};assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_sweep_policy/);}
 const i=layeredInteractionFixture(1);delete i.interactions;i.interactionSweep={maxDepth:8};
 assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_sweep_policy/);
});
test('continuous sweep keeps endpoint and coverage gates intact',()=>{
 const i=layeredInteractionFixture(2,3);i.interactionSweep={maxDepth:8};i.frames[1].masks={Left:new Uint8Array(i.width*i.height),Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'coverage');
 const j=layeredInteractionFixture(2,0);j.interactionSweep={maxDepth:8};
 const r=replayMultiGarmentAuthoringPipeline(j);assert.equal(r.passed,false);assert.equal(r.failure.stage,'interaction');
});

test('captured sweep certifies synchronized actual adaptive states over sixty frames',()=>{
 const i=layeredInteractionFixture(60);i.interactionSweep={maxDepth:8,substeps:4};const q=replayMultiGarmentAuthoringPipeline(i);
 assert.equal(q.passed,true);assert.equal(q.productionReady,false);assert.equal(q.frames.length,60);
 assert.equal(q.frames.reduce((n,f)=>n+(f.interactionSweep?.capturedSubsteps??0),0),236);
 assert.equal(q.frames.reduce((n,f)=>n+(f.interactionSweep?.intervals??0),0),3776);
 assert.ok(q.frames.slice(1).every(f=>f.interactionSweep.model==='captured-substeps-piecewise-linear'&&f.sections.every(s=>s.substeps===4)));
});
test('captured sweep detects contact in actual intermediate solver state',()=>{
 const i=layeredInteractionFixture(2,0,false);i.interactionSweep={maxDepth:8,substeps:4};i.frames[1].snapshot.transforms.Spine.e=-8;
 for(const f of i.frames){const r=f.targets[0].required;r.fill(0);for(let y=4;y<12;y++)for(let x=4;x<8;x++)r[y*i.width+x]=255;}
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.frames.length,1);
 assert.equal(q.failure.error,'garment_captured_contact_collision');assert.equal(q.failure.substep,1);
});
test('synchronized count refuses insufficient subdivisions and malformed policy',()=>{
 const i=layeredInteractionFixture(2);i.interactionSweep={maxDepth:8,substeps:1};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.error,'mesh_synchronized_budget_exceeded');
 for(const substeps of [0,33,2.5]){i.interactionSweep.substeps=substeps;assert.throws(()=>replayMultiGarmentAuthoringPipeline(i),/garment_interaction_sweep_policy/);}
});
test('actual rotation trace differs from endpoint chord and contains independent snapshots',()=>{
 const mesh={vertices:[{x:4,y:4,pinned:true,weights:[{bone:'Root',weight:1}]},{x:8,y:4,pinned:false,weights:[{bone:'Root',weight:1}]},{x:4,y:8,pinned:false,weights:[{bone:'Root',weight:1}]}],triangles:[[0,1,2]]};
 const controller=createSkeletalGarmentController(mesh,fabric(),['Root'],[{id:'Far',a:{bone:'Chest',x:100,y:100},b:{bone:'Chest',x:120,y:100},radius:2}]);controller.begin(1);
 const snap=(sequence,deg)=>({space:'rig-canvas-before-scene-composite',sequence,transforms:{Root:rigid(deg),Chest:rigid()},unsupported:[]});
 const a=controller.update(snap(0,0),{session:1,time:0,x:0,y:0,synchronizedSubsteps:12});
 const b=controller.update(snap(1,45),{session:1,time:.05,x:0,y:0,synchronizedSubsteps:12});
 assert.equal(a.ok,true);assert.equal(b.ok,true);assert.equal(b.substepTrace.length,12);
 const p=b.substepTrace[5][0],chord={x:(a.vertices[0].x+b.vertices[0].x)/2,y:(a.vertices[0].y+b.vertices[0].y)/2};
 assert.ok(Math.abs(Math.hypot(p.x-chord.x,p.y-chord.y)-.43060238998687433)<1e-8);
 b.substepTrace[11][0].x=999;assert.ok(b.vertices[0].x!==999);
});
test('captured sweep keeps coverage and seam validation',()=>{
 const i=layeredInteractionFixture(2);i.interactionSweep={maxDepth:8,substeps:4};i.frames[1].masks={Left:new Uint8Array(i.width*i.height),Right:new Uint8Array(i.width*i.height)};
 const q=replayMultiGarmentAuthoringPipeline(i);assert.equal(q.passed,false);assert.equal(q.failure.stage,'coverage');
});

const locomotionModes=['walk','run','skip','tiptoe','turn','bend'];
// Synthetic articulated fixture only. No Zoe artwork or actual gait clips.
const locomotionFixture=(mode,count=24)=>{
 const space='rig-canvas-before-scene-composite',width=64,height=64,n=width*height;
 const defs=[
  {id:'Sleeve',garmentId:'Shirt',section:'sleeve',bone:'Chest',x:16,y:12,w:4,h:8,cx:23,cy:16,z:0},
  {id:'Shirt',garmentId:'Shirt',section:'front',bone:'Chest',x:20,y:12,w:4,h:8,cx:23,cy:16,z:0},
  {id:'Coat',garmentId:'Coat',section:'front',bone:'Spine',x:22,y:12,w:4,h:8,cx:23,cy:16,z:1.8},
  {id:'LegL',garmentId:'TrouserL',section:'front',bone:'HipL',x:16,y:28,w:8,h:12,cx:20,cy:29,z:5},
  {id:'LegR',garmentId:'TrouserR',section:'front',bone:'HipR',x:28,y:28,w:8,h:12,cx:32,cy:29,z:8}
 ];
 const parts=[{id:'Body',kind:'body',order:0},...defs.map((d,i)=>({id:d.id,kind:'garment',garmentId:d.garmentId,section:d.section,order:i+1})),{id:'Hair',kind:'hair',order:6}];
 const overlaps=parts.flatMap((a,i)=>parts.slice(i+1).map(b=>[a.id,b.id]));
 const depth={space,parts,overlaps,poses:[{id:'Neutral',relations:overlaps.map(([behind,inFront])=>({behind,inFront}))}]};
 const collision={space,landmarks:{chestL:{x:100,y:100},chestR:{x:120,y:100}},selected:['chest'],radii:{chest:2}};
 // The collider is authored far from this synthetic fabric, not anatomy-calibrated.
 const sections=defs.map(d=>{const rgba=new Uint8Array(d.w*d.h*4);for(let i=3;i<rgba.length;i+=4)rgba[i]=255;
 return {partId:d.id,texture:{rgba,width:d.w,height:d.h,x:d.x,y:d.y,cellSize:4},anchors:[{vertex:0,bone:d.bone,pinned:true}],material:fabric(),collision};});
 const pairs=defs.flatMap((a,i)=>defs.slice(i+1).filter(b=>a.garmentId!==b.garmentId).map(b=>({inner:a.id,outer:b.id,clearance:.25,maxCompression:.5})));
 const pivot=(deg,cx,cy,dx,dy)=>{const m=rigid(deg);return {...m,e:cx-m.a*cx-m.c*cy+dx,f:cy-m.b*cx-m.d*cy+dy};};
 const spec={walk:[1,5,14,1],run:[2,9,24,2],skip:[1.5,7,20,3],tiptoe:[1,3,6,1],turn:[.5,18,10,1],bend:[.5,22,12,2]}[mode];
 if(!spec)throw Error('unknown locomotion fixture');
 const frames=Array.from({length:count},(_,i)=>{
  const [freq,upper,lower,bob]=spec,t=2*Math.PI*i/24*freq,w=Math.sin(t),v=Math.cos(t);
  const dx=2*w,dy=bob*v,angle=upper*w,transforms={
   Chest:pivot(angle,23,16,dx,dy),Spine:pivot(angle+.8*v,23,16,dx,dy),
   HipL:pivot(lower*w,20,29,dx,dy),HipR:pivot(-lower*w,32,29,dx,dy)};
  // Required coverage is generated independently from the inverse rigid
  // pose of each authored rectangle, inset by 1.25 units for the fixture.
  const body=new Uint8Array(n),required=new Uint8Array(n);
  for(const d of defs){const m=transforms[d.bone];
   for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const px=x+.5-m.e,py=y+.5-m.f,u=m.a*px+m.b*py,v=m.c*px+m.d*py;
    if(u>=d.x+1.25&&u<d.x+d.w-1.25&&v>=d.y+1.25&&v<d.y+d.h-1.25)body[y*width+x]=required[y*width+x]=255;
   }}
  return {snapshot:{space,sequence:i,transforms,unsupported:[]},clock:{time:i/60,x:.08*w,y:.08*v},poseId:'Neutral',layers:[{id:'Body',alpha:body},{id:'Hair',alpha:new Uint8Array(n)}],targets:[{id:'Body',required,garmentIds:defs.map(d=>d.id)}]};
 });
 return {width,height,depth,sections,coupled:true,seams:[[{partId:'Sleeve',vertex:1},{partId:'Shirt',vertex:0}],[{partId:'Sleeve',vertex:2},{partId:'Shirt',vertex:3}],[{partId:'Sleeve',vertex:4},{partId:'Shirt',vertex:5}]],frames,
  interactions:{thickness:Object.fromEntries(defs.map(d=>[d.id,2])),pairs,poseDepths:{Neutral:Object.fromEntries(defs.map(d=>[d.id,d.z]))}},
  interactionSweep:{maxDepth:8,substeps:16},
  friction:{mode:'local',materials:Object.fromEntries(defs.map(d=>[d.id,{static:.6,dynamic:.3}])),normalGain:1,slipGain:.03,staticSpeed:1,maxLoad:.15,stability:{enterCompression:.05,exitCompression:.02,speedHysteresis:.2,pressureTime:.08,maxRisePerSecond:.12}}};
};
test('articulated synthetic locomotion modes preserve seams, depth and required coverage',()=>{
 for(const mode of locomotionModes){
  const i=locomotionFixture(mode),q=replayMultiGarmentAuthoringPipeline(i);
  assert.ok(q.passed,mode+': '+JSON.stringify(q.failure));assert.equal(q.frames.length,24);assert.equal(q.productionReady,false);
  assert.ok(q.frames.every(f=>f.coveragePassed&&f.maxSeamGap<=1e-5));
  assert.ok(q.frames.slice(1).every(f=>f.interactionSweep.capturedSubsteps===16&&f.interactionSweep.maxSeamGap<=1e-5));
 }
});
test('locomotion rejects unsupported lower-body articulation and missing coverage',()=>{
 const i=locomotionFixture('walk',3);i.frames[1].snapshot.unsupported=['HipR'];
 const a=replayMultiGarmentAuthoringPipeline(i);assert.equal(a.passed,false);assert.equal(a.failure.stage,'physics');assert.equal(a.failure.partId,'LegR');
 const j=locomotionFixture('run',3);j.frames[1].masks=Object.fromEntries(j.sections.map(s=>[s.partId,new Uint8Array(j.width*j.height)]));
 const b=replayMultiGarmentAuthoringPipeline(j);assert.equal(b.passed,false);assert.equal(b.failure.stage,'coverage');
});

function extractCanonicalCharacterChannels(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0];};
 const a=source.indexOf('function live950Scheduler('),b=source.indexOf('let live950Run=',a);
 const c=source.indexOf('const secondary1090Clamp='),d=source.indexOf('const secondary1090={',c);
 assert.ok(a>=0&&b>a&&c>=0&&d>c);
 const code=['function faceBounds(','function neutralFaceState(','function attentionClamp(','const mouthKeys=','const visemeRows=','function visemeState(','function blendHandState(','function clip930Copy(','const layer940Upper=','const live950Profiles=','const live950Gesture=','const cog970Expressions=','function blendCognitiveFace('].map(line).join('\n')+'\n'+source.slice(a,b)+'\n'+source.slice(c,d);
 return new Function('clip930Normal','motionSample','gestureTarget',code+'\nreturn {live950Scheduler,neutralFaceState,faceBounds,visemeState,mouthKeys,cog970Expressions,blendCognitiveFace,secondary1090State,secondary1090Advance,secondary1090HeadState,secondary1090HeadPoseAdvance,secondary1090ComposeHead};')(x=>x,x=>x.keyframes[0],()=>({bases:[0,0,0,0,0],fingers:[[0],[0],[0],[0],[0]]}));
}
// This is an explicit synthetic bridge from scheduler channels to test
// garment bones, not the native renderer's actual skeletal binding.
function characterCoordinationFixture(source,mode,exerciseHandover=false){
 const api=extractCanonicalCharacterChannels(source),i=locomotionFixture(mode),dt=1/60;
 const hand=()=>({wrist:0,bases:[0,0,0,0,0],fingers:[[0],[0],[0],[0],[0]]});
 const angle=m=>Math.atan2(m.b,m.a)*180/Math.PI;
 const shape=['A','MBP','U','E','O','REST'];
 let hair=api.secondary1090State(),head=api.secondary1090HeadState(),previousRoot=0,scheduler=null,changedGesture=0,peakHair=0,blinks=0,spoken=0;
 const channels=[];let lockedFrames=0,localSpeechFrames=0,takeoverFrames=0,localMouthChanges=0;
 for(const frame of i.frames){
  const n=frame.snapshot.sequence,t=n/60,w=Math.sin(n*.3),rootX=2*w;
  const mats=frame.snapshot.transforms;
  hair=api.secondary1090Advance(hair,rootX-previousRoot,dt);previousRoot=rootX;
  const cue=shape[Math.floor(n/4)%shape.length],blink=n%8===4?1:0;
  const face={...api.neutralFaceState(),...api.visemeState(cue),lx:w,rx:-w,lb:blink,rb:blink,tilt:3*w,yaw:4*w,pitch:2*Math.cos(n*.3)};
  head=api.secondary1090HeadPoseAdvance(head,face,dt);
  const secondary=api.secondary1090ComposeHead({chest:angle(mats.Spine),hair:hair.angle,hairOn:true},head);
  const base={t,pose:{sl:angle(mats.Chest),sr:-8*w,el:5*w,er:-5*w,hl:angle(mats.HipL),hr:angle(mats.HipR),kl:-10*w,kr:10*w},hands:{L:hand(),R:hand()},face,motion:{root:{x:rootX,y:0},secondary,scene:null}};
  if(!scheduler){
   scheduler=api.live950Scheduler({keyframes:[base]},{profile:'expressive',context:'speaking',externalSpeech:true});
   scheduler.enqueue({lane:'gesture',kind:'wave',side:'R',duration:1.6});
  }
  if(exerciseHandover){
   if(n===4)scheduler.configure({lockR:true});
   if(n===8){scheduler.configure({lockR:false,externalSpeech:false});scheduler.enqueue({lane:'speech',kind:'A',duration:1});scheduler.enqueue({lane:'speech',kind:'E',duration:1});}
   if(n===12)scheduler.configure({externalSpeech:true});
   if(n===16)scheduler.configure({externalSpeech:false});
   if(n===20)scheduler.configure({externalSpeech:true});
  }
  const out=scheduler.advance(dt,base),expressive=api.blendCognitiveFace({...out.face},api.cog970Expressions.happy,true);
  const state=scheduler.status(),local=exerciseHandover&&n>=8&&n<12;
  if(exerciseHandover&&n>=4&&n<8){
   assert.equal(state.owner.R,'contact');assert.equal(out.pose.sr,base.pose.sr);assert.equal(out.pose.er,base.pose.er);lockedFrames++;
  }
  if(local){assert.equal(state.externalSpeech,false);assert.ok(state.lanes.speech.active!==null);localSpeechFrames++;
   localMouthChanges+=Number(['jaw','upperLip','lowerLip','round','spread','tongue','teeth'].some(k=>out.face[k]!==face[k]));
  }else{
   assert.equal(state.lanes.speech.active,null);assert.equal(state.lanes.speech.queued.length,0);
   if(exerciseHandover&&n>=12)takeoverFrames++;
  }
  for(const k of ['sl','el','hl','hr','kl','kr'])assert.equal(out.pose[k],base.pose[k],mode+' '+k);
  for(const k of ['lx','rx','lb','rb','tilt','yaw','pitch'])assert.equal(expressive[k],face[k],mode+' '+k);
  for(const k of ['jaw','upperLip','lowerLip','round','spread','tongue','teeth'])assert.equal(expressive[k],local?out.face[k]:face[k],mode+' '+k);
  assert.equal(out.motion.secondary.hair,secondary.hair);assert.equal(out.motion.secondary.hairYaw,secondary.hairYaw);assert.equal(out.motion.secondary.hairPitch,secondary.hairPitch);
  assert.equal(out.motion.root.x,rootX);
  for(const [k,[lo,hi]] of Object.entries(api.faceBounds()))assert.ok(Number.isFinite(expressive[k])&&expressive[k]>=lo&&expressive[k]<=hi);
  assert.ok(Math.abs(secondary.hair)<=5&&Math.abs(secondary.hairYaw)<=2.5&&Math.abs(secondary.hairPitch)<=2.5);
  // Use evaluated channels as the garment rotation source, retaining the
  // authored fixture translation. The right gesture is intentionally not
  // mapped to an arm garment, which would require reviewed shoulder bindings.
  for(const [k,deg] of Object.entries({Chest:out.pose.sl,Spine:out.motion.secondary.chest,HipL:out.pose.hl,HipR:out.pose.hr})){
   const m=mats[k],r=rigid(deg,m.e,m.f);
   assert.ok(Math.abs(r.a-m.a)<1e-10&&Math.abs(r.b-m.b)<1e-10);mats[k]=r;
  }
  changedGesture+=Number(out.pose.sr!==base.pose.sr);peakHair=Math.max(peakHair,Math.abs(secondary.hair));blinks+=blink;spoken+=Number(cue!=='REST');
  channels.push({sequence:n,time:t,viseme:cue,blink,hair:secondary.hair});
 }
 const result=replayMultiGarmentAuthoringPipeline(i);
 assert.ok(result.passed,mode+': '+JSON.stringify(result.failure));
 assert.equal(result.frames.length,channels.length);
 for(let n=0;n<channels.length;n++){assert.equal(result.frames[n].sequence,channels[n].sequence);assert.equal(result.frames[n].time,channels[n].time);}
 assert.ok(changedGesture>0&&peakHair>0&&blinks>0&&spoken>0);
 if(exerciseHandover){assert.equal(lockedFrames,4);assert.equal(localSpeechFrames,4);assert.equal(takeoverFrames,12);assert.ok(localMouthChanges>0);}
 return {result,changedGesture,peakHair,blinks,spoken,lockedFrames,localSpeechFrames,takeoverFrames,localMouthChanges};
}
test('canonical scheduler, secondary hair and expressive speech coexist with garment replay',()=>{
 const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 for(const mode of locomotionModes)characterCoordinationFixture(source,mode);
});

test('speech ownership takeover and gesture contact locks preserve full-character locomotion channels',()=>{
 const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
 for(const mode of locomotionModes)characterCoordinationFixture(source,mode,true);
});
