'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const api=require('../character/multiview/reference-contract.cjs');
const original=require('../character/source_art/zoe-v510/layer_manifest.json');
const c=api.contract;
const clone=o=>JSON.parse(JSON.stringify(o));
test('multiview data is a reference and does not unlock unsupported rig angles',()=>{
 assert.deepEqual(api.validate(c,original),[]);
 assert.equal(c.state,'authoring_handoff_only');
 assert.equal(c.reference.external_library_reference_only,true);
 assert.equal(c.runtime.renderer_switch_enabled,false);
 assert.equal(c.runtime.experimental_view_activation_allowed,false);
 assert.equal(c.views.length,7);
 assert.equal(c.views.filter(v=>v.reference_status==='flat_reference').length,6);
 assert.equal(c.views.filter(v=>v.reference_status==='missing_original_reference').length,1);
 assert.equal(c.views.find(v=>v.id==='right_profile').reference_crop_xyxy,null);
});
test('existing full-body 17-layer front remains unchanged at its canonical SHA',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'));
 assert.equal(crypto.createHash('sha256').update(html).digest('hex'),
   c.canonical_front.source_sha256);
 assert.equal(c.canonical_front.source_sha256,
   '8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86');
 assert.deepEqual(c.canonical_front.canvas,[700,1000]);
 assert.deepEqual(c.view_parts,original.layers.map(x=>x.id));
 const a=c.canonical_front.front_rest_anchors;
 assert.ok(a.shoulder_screen_left[0]<a.shoulder_screen_right[0]);
 assert.ok(a.hip_screen_left[0]<a.hip_screen_right[0]);
 const upper=Math.hypot(a.knee_screen_left[0]-a.hip_screen_left[0],
                        a.knee_screen_left[1]-a.hip_screen_left[1]);
 const lower=Math.hypot(a.ankle_screen_left[0]-a.knee_screen_left[0],
                        a.ankle_screen_left[1]-a.knee_screen_left[1]);
 assert.ok(upper>200&&lower>190);
 assert.ok(upper/lower>.9&&upper/lower<1.2,'bone lengths consistent with rest art');
});
test('yaw planner represents EVERY reference but always blocks nonfront art',()=>{
 const expected={
  '0':'front_neutral','-45':'three_quarter_left',
  '-90':'left_profile','45':'three_quarter_right',
  '90':'right_profile','180':'back','-180':'back'
 };
 for(const [yaw,ref] of Object.entries(expected)){
  const got=api.previewPlan(Number(yaw));
  assert.equal(got.referenceView,ref,'yaw '+yaw);
  assert.equal(got.displayView,'front_neutral');
  assert.equal(got.renderable,ref==='front_neutral');
 }
 assert.equal(api.previewPlan(270).referenceView,'left_profile');
 assert.equal(api.previewPlan(Infinity).reason,'invalid_yaw');
 assert.equal(api.previewPlan(NaN).renderable,false);
 assert.equal(api.previewPlan(90).reason,'independent_view_art_missing');
 assert.equal(api.previewPlan(135).renderable,false);
});
test('all nonfront views require actual transparent cutouts, mesh and occlusion art',()=>{
 for(const view of c.views){
  const needs=api.authoringNeeds(view.id);
  assert.equal(needs.sourcePartIds.length,17);
  assert.equal(needs.canActivateRuntime,false);
  assert.equal(needs.transparentCutoutsReady,false);
  assert.equal(needs.needsOcclusionPainting,true);
  assert.equal(needs.needsIdentityReview,true);
 }
 assert.equal(api.authoringNeeds('right_profile').missingReference,true);
 assert.equal(api.authoringNeeds('not_a_view'),null);
});
test('contract rejects fabricated rig readiness and accidental mirrored right side',()=>{
 const enabled=clone(c);enabled.runtime.renderer_switch_enabled=true;
 assert.ok(api.validate(enabled).includes('unsafe_runtime_view_activation'));
 const mirrored=clone(c);mirrored.views.find(v=>v.id==='right_profile').allow_mirror=true;
 assert.ok(api.validate(mirrored).some(x=>x.includes('unverified_art_used_as_rig')));
 const madeUp=clone(c);madeUp.views.find(v=>v.id==='right_profile').reference_crop_xyxy=[0,0,250,700];
 assert.ok(api.validate(madeUp).includes('right_profile_must_remain_missing'));
 const changed=clone(c);changed.view_parts[2]='other';
 assert.ok(api.validate(changed,original).includes('different_source_layer_order'));
 const fake=clone(c);fake.views.find(v=>v.id==='left_profile').runtime_status='available';
 assert.ok(api.validate(fake).includes('left_profile:unsafe_runtime_registration'));
});
