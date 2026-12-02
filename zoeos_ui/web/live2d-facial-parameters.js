/* Facial parameter mapping only. Never alters artwork, opacity or the Core allowlist. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports) module.exports=api;
  else root.ZoeLive2DFacialParameters=api;
})(typeof globalThis!=="undefined"?globalThis:this,function(){
  "use strict";
  const mouths=Object.freeze({closed:0,A:0.85,I:0.35,E:0.55,O:0.75,U:0.3});
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  function plan(cues,authoring){
    if(!cues||!Number.isFinite(cues.eye_openness)||!Number.isFinite(cues.smile)
      ||!Object.hasOwn(mouths,cues.viseme)||cues.preserve_eyelashes!==true
      ||cues.preserve_eye_art!==true) throw new Error("invalid_facial_cues");
    const targets={
      ParamEyeLOpen:clamp(cues.eye_openness,0,1),
      ParamEyeROpen:clamp(cues.eye_openness,0,1),
      ParamMouthOpenY:mouths[cues.viseme],
      ParamMouthForm:clamp(cues.smile,0,1)
    };
    return mapTargets(targets,authoring);
  }
  // Only mouth openness; never change eye, lash, brow or smile parameters.
  function planMouth(opening,authoring){
    if(!Number.isFinite(opening)||opening<0||opening>1) throw new Error("invalid_mouth_opening");
    return mapTargets({ParamMouthOpenY:opening},authoring);
  }
  function mapTargets(targets,authoring){
    const rows=Array.isArray(authoring?.parameters)?authoring.parameters:[];
    const parameters=[],blocked=[];
    for(const [id,value] of Object.entries(targets)){
      const matches=rows.filter(row=>row?.id===id);
      const row=matches[0];
      if(matches.length!==1||row.preview_support==="requires_paint"
        ||!Array.isArray(row.keyforms)||row.keyforms.filter(k=>Array.isArray(k.effects)&&k.effects.length).length<2
        ||!Number.isFinite(row.min)||!Number.isFinite(row.max)||row.min>=row.max){
        blocked.push(id);continue;
      }
      parameters.push({id,value:clamp(value,row.min,row.max)});
    }
    return {parameters,blocked,renderer_verified:false,
      preserve_eyelashes:true,preserve_eye_art:true};
  }
  return {plan,planMouth};
});
