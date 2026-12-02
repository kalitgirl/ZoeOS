const test=require("node:test");
const assert=require("node:assert/strict");
const {plan}=require("../zoeos_ui/web/live2d-facial-parameters.js");
const cues={eye_openness:0,smile:0.5,viseme:"A",preserve_eyelashes:true,preserve_eye_art:true};
test("unpainted facial targets remain blocked",()=>{
  const result=plan(cues,{parameters:[{id:"ParamEyeLOpen",min:0,max:1,preview_support:"requires_paint",keyforms:[]}]});
  assert.equal(result.parameters.length,0);
  assert.equal(result.blocked.length,4);
});
test("authored target maps without opacity edits",()=>{
  const result=plan(cues,{parameters:[{id:"ParamEyeLOpen",min:0,max:1,keyforms:[{effects:[{}]},{effects:[{}]}]}]});
  assert.deepEqual(result.parameters,[{id:"ParamEyeLOpen",value:0}]);
  assert.equal(result.preserve_eyelashes,true);
  assert.equal(result.renderer_verified,false);
});
test("reject cues without explicit lash preservation",()=>{
  assert.throws(()=>plan({...cues,preserve_eyelashes:false},{}));
});
const {planMouth}=require("../zoeos_ui/web/live2d-facial-parameters.js");
test("audio opening changes only authored mouth parameter",()=>{
  const parameters=["ParamEyeLOpen","ParamEyeROpen","ParamMouthOpenY","ParamMouthForm"].map(id=>({id,min:0,max:1,keyforms:[{effects:[{}]},{effects:[{}]}]}));
  const result=planMouth(.4,{parameters});
  assert.deepEqual(result.parameters,[{id:"ParamMouthOpenY",value:.4}]);
  assert.equal(result.preserve_eyelashes,true);
  assert.equal(result.renderer_verified,false);
});
test("reserved or missing mouth target remains blocked",()=>{
  const result=planMouth(.6,{parameters:[{id:"ParamMouthOpenY",min:0,max:1,preview_support:"requires_paint",keyforms:[]}]});
  assert.deepEqual(result.parameters,[]);
  assert.deepEqual(result.blocked,["ParamMouthOpenY"]);
});
test("malformed audio opening rejected",()=>{
  for(const x of [NaN,Infinity,-.1,1.1,".4",true]) assert.throws(()=>planMouth(x,{}));
});
