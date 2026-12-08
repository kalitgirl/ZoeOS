const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const crypto=require('node:crypto');
const api=require('../zoeos_ui/web/zoe-v510-primary.js');
const get=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
const html=get('zoeos_ui/assets/zoe-v510-primary.html'),face=get('zoeos_ui/assets/zoe-registered-face.js');
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
function receiverChecks(api,html,face){
  let count=0;const check=(ok,label)=>{if(!ok)throw Error(label);count++};
  const staged=api.attachRegisteredFace(api.repairIKConnectors(api.repairDistalHierarchy(html)),face);
  const marker='<script id="zoeos-primary-receiver">';
  const source=staged.slice(staged.indexOf(marker)+marker.length,staged.indexOf('</script>',staged.indexOf(marker)));
  let handle, time=100, drawn=[], pending=[], messages=[];
  const parent={postMessage(m){messages.push(m)}};
  const win={parent,addEventListener(name,fn){if(name==='message')handle=fn}};
  const setup=new Function("window","performance","setTimeout","validFace",
    "let registeredFaceState=null; const imgs=Array.from({length:17},()=>({complete:true,naturalWidth:136})); const vals={}; let draws=[]; function draw(){draws.push({face:registeredFaceState?.slice()??null,vals:{...vals}})};"+source+"\nreturn {draws};");
  const instance=setup(win,{now:()=>time},fn=>pending.push(fn),api.validFace);
  pending.shift()();
  check(instance.draws.length===1,"initial original");
  const token='a'.repeat(24),base={channel:api.CHANNEL,version:1,token};
  const send=(m,source=parent)=>{time+=80;handle({source,data:{...base,...m}})};
  send({type:'init'});check(messages.at(-1).type==='ready',"ready");
  const pose=Object.fromEntries(['sl','el','sr','er','hl','kl','hr','kr'].map(k=>[k,0]));
  const f=[-.5,1,1,.5,.8];
  send({type:'pose',pose,face:f});check(instance.draws.at(-1).face.join(',')===f.join(','),"face received");
  f[0]=0;check(instance.draws.at(-1).face[0]===-.5,"copied values");
  const n=instance.draws.length;
  send({type:'pose',token:'b'.repeat(24),pose,face:[0,0,0,0,0]});check(instance.draws.length===n,"wrong token");
  send({type:'pose',pose,face:[0,0,0,0,0]},{});check(instance.draws.length===n,"foreign source");
  send({type:'pose',pose:{...pose,sl:999},face:[0,0,0,0,0]});check(instance.draws.length===n,"invalid body pose");
  send({type:'pose',pose,face:[0,0,NaN,0,0]});check(instance.draws.at(-1).face===null,"invalid face fallback");
  send({type:'pose',pose,face:[0,0,0,0,.8]});send({type:'pose',pose,face:null});check(instance.draws.at(-1).face===null,"cleared face");
  send({type:'pose',pose});check(instance.draws.at(-1).face===null,"legacy pose");
  return count;
}
test('signed canonical source and all existing body repair pins are preserved',()=>{
 assert.equal(hash(html),api.SOURCE_SHA256);
 const distal=api.repairDistalHierarchy(html);assert.equal(hash(distal),api.REPAIRED_HIERARCHY_SHA256);
 assert.equal(hash(api.repairIKConnectors(distal)),api.IK_CONNECTOR_SHA256);
 assert.equal(hash(face),api.FACE_SHA256);
});
test('registered facial state is bounded and independent of unsupported channels',()=>{
 const state={schema_version:1,preserve_eyelashes:true,preserve_eye_art:true,identity_changed:false,neck_scale:1,attention:{gaze_x:-.5,gaze_y:1,head_yaw_degrees:12},eyes:{left_closure:1,right_closure:.5},speech:{opening:.8}};
 assert.deepEqual(api.faceFromBehaviour(state),[-.5,1,1,.5,.8]);
 assert.equal(api.faceFromBehaviour({...state,preserve_eyelashes:false}),null);
 for(const v of [null,{},[],[0,0,NaN,0,0],Array(5),[2,0,0,0,0]])assert.equal(api.validFace(v),false);
});
test('sandbox receiver validates facial data without changing existing pose authorization',()=>{
 assert.equal(receiverChecks(api,html,face),10);
});
