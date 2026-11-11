'use strict';
/* Authoring-only yaw routing. Zoe's 17-layer v5.10 front stays the sole
 * runtime avatar until independent multi-angle transparent parts are verified.
 * This file must NOT be wired to a production avatar switch.
 */
const contract=require('./zoe-v510-reference-contract.json');
const sha=/^[0-9a-f]{64}$/;
const REQUIRED=['front_neutral','front_arms_clear','three_quarter_left',
  'left_profile','three_quarter_right','right_profile','back'];
function normaliseYaw(yaw){
 if(!Number.isFinite(yaw))return null;
 const n=((yaw+180)%360+360)%360-180;
 return n===-180?180:n;
}
function distance(a,b){
 const d=Math.abs(normaliseYaw(a)-normaliseYaw(b));
 return Math.min(d,360-d);
}
function validate(spec=contract,sourceManifest=null){
 const issues=[];
 if(!spec||spec.schema!=='zoe.multiview.reference-contract.v1')
  return ['unrecognised_schema'];
 if(spec.runtime?.renderer_switch_enabled!==false
    ||spec.runtime?.experimental_view_activation_allowed!==false)
  issues.push('unsafe_runtime_view_activation');
 if(spec.runtime?.front_only_fallback!=='front_neutral')
  issues.push('missing_front_fallback');
 if(!sha.test(spec.reference?.owner_sheet_sha256||'')
   ||!sha.test(spec.reference?.turnaround_crop_sha256||'')
   ||!sha.test(spec.canonical_front?.source_sha256||''))
  issues.push('invalid_source_fingerprint');
 const [cw,ch]=spec.canonical_front?.canvas||[];
 const front=spec.canonical_front;
 if(cw!==700||ch!==1000||front?.layer_count!==17)
  issues.push('front_canvas_or_layer_count_changed');
 const ids=spec.view_parts||[];
 if(ids.length!==17||new Set(ids).size!==17)
  issues.push('invalid_front_part_ids');
 if(sourceManifest){
  const original=sourceManifest.layers?.map(x=>x.id)||[];
  if(original.length!==17||original.some((id,i)=>ids[i]!==id))
    issues.push('different_source_layer_order');
  if(sourceManifest.canvas?.[0]!==700||sourceManifest.canvas?.[1]!==1000)
    issues.push('source_canvas_mismatch');
 }
 const views=spec.views||[];
 if(views.length!==7||new Set(views.map(v=>v.id)).size!==7
    ||REQUIRED.some(id=>!views.find(v=>v.id===id)))
  issues.push('view_slots_missing_or_duplicate');
 for(const view of views){
  if(view.separated_layers_present!==false||view.editable_part_count!==0
    ||view.allow_mirror!==false)
    issues.push(view.id+':unverified_art_used_as_rig');
  if((view.required_source_part_ids||[]).join('|')!==ids.join('|'))
    issues.push(view.id+':part_contract_mismatch');
  if(!Number.isFinite(view.nominal_yaw_degrees)
      ||Math.abs(view.nominal_yaw_degrees)>180)
    issues.push(view.id+':bad_nominal_yaw');
  if(view.id==='right_profile'){
    if(view.reference_status!=='missing_original_reference'
       ||view.reference_crop_xyxy!==null||view.reference_crop_sha256!==null)
      issues.push('right_profile_must_remain_missing');
  }else{
    const b=view.reference_crop_xyxy;
    if(view.reference_status!=='flat_reference'||!sha.test(view.reference_crop_sha256||'')
      ||!Array.isArray(b)||b.length!==4||b.some(x=>!Number.isInteger(x))
      ||b[0]<0||b[1]<0||b[2]>1348||b[3]>872||b[2]<=b[0]||b[3]<=b[1])
      issues.push(view.id+':reference_crop_invalid');
  }
  if(view.id!=='front_neutral'&&view.runtime_status!=='blocked_unrigged')
    issues.push(view.id+':unsafe_runtime_registration');
 }
 const anchors=front?.front_rest_anchors||{};
 for(const [key,p] of Object.entries(anchors))
  if(!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)
     ||p[0]<0||p[0]>cw||p[1]<0||p[1]>ch)
    issues.push('bad_front_anchor:'+key);
 if(Object.keys(anchors).length!==16)issues.push('incomplete_front_rest_anchors');
 if(spec.conventions?.mirroring!=='not_permitted_as_substitute_for_new_art')
  issues.push('mirroring_guard_missing');
 return issues;
}
function previewPlan(yaw,spec=contract){
 const normal=normaliseYaw(yaw);
 if(normal===null)return Object.freeze({
  requestedYaw:null,referenceView:null,displayView:'front_neutral',
  renderable:false,reason:'invalid_yaw'
 });
 const choices=spec.views.filter(v=>v.id!=='front_arms_clear');
 const view=choices.reduce((best,curr)=>distance(curr.nominal_yaw_degrees,normal)
  <distance(best.nominal_yaw_degrees,normal)?curr:best);
 return Object.freeze({
  requestedYaw:Math.round(normal*100)/100,
  referenceView:view.id,referenceStatus:view.reference_status,
  displayView:'front_neutral',
  renderable:view.id==='front_neutral',
  reason:view.id==='front_neutral'
    ?'existing_verified_front_only'
    :view.reference_status==='missing_original_reference'
      ?'independent_view_art_missing':'flat_reference_not_rigged'
 });
}
function authoringNeeds(id,spec=contract){
 const view=spec.views.find(v=>v.id===id);
 if(!view)return null;
 return Object.freeze({id:view.id,sourcePartIds:[...spec.view_parts],
  independentArtworkRequired:view.id!=='front_neutral',
  transparentCutoutsReady:false,missingReference:view.reference_status==='missing_original_reference',
  needsOcclusionPainting:true,needsBodyMeshes:true,needsIdentityReview:true,
  canActivateRuntime:false});
}
module.exports=Object.freeze({contract,REQUIRED,normaliseYaw,distance,validate,previewPlan,authoringNeeds});
