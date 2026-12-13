const assert=require('node:assert/strict'),api=require('./zoe-coordinated-attention-review.js');
let checks=0,frames=0,simultaneous=0;
const eq=(a,b)=>{assert.equal(a,b);checks++},ok=v=>eq(Boolean(v),true);
const torso={x:300,y:300,w:90,h:180},neutral={shoulder:0,elbow:0,wrist:0};
for(const side of ['L','R']){
 const c=api.create(side,torso),rect=side==='L'?{x:100,y:570,w:30,h:20}:{x:520,y:600,w:30,h:20};
 let t=0,seq=0;
 const obs=(elements=[{id:'button',rect,target:true}])=>({observedAt:t,sequence:++seq,elements});
 const tick=(mode,elements)=>{t+=16;const r=c.tick(t,obs(elements),{mode,id:'button'});eq(r.accepted,true);frames++;return r};
 eq(c.snapshot().mode,'listening');
 let r=tick('looking');eq(r.state.mode,'looking');eq(JSON.stringify(r.state.arm),JSON.stringify(neutral));ok(Math.abs(r.state.headRoll)>0);
 const looking=r.state;
 eq(c.ingestSpeech({sequence:1,observedAt:t,openness:.8}),true);
 eq(c.ingestSpeech({sequence:1,observedAt:t,openness:.1}),false);
 for(let i=0;i<45;i++){
  const prev=c.snapshot();eq(c.ingestSpeech({sequence:i+2,observedAt:t,openness:i%2?.2:.8}),true);
  r=tick('pointing');const s=r.state;
  eq(s.headRoll,s.neckRoll);eq(s.torsoApplied,false);eq(s.activationAllowed,false);
  for(const eye of s.eyes)ok(Math.hypot(eye[0]/5,eye[1]/3)<=1+1e-10);
  ok(Math.abs(Math.hypot(s.geometry.head[0]-s.geometry.pivot[0],s.geometry.head[1]-s.geometry.pivot[1])-65)<1e-8);
  ok(Math.abs(Math.hypot(s.geometry.neck[0]-s.geometry.pivot[0],s.geometry.neck[1]-s.geometry.pivot[1])-21)<1e-8);
  ok(Math.hypot(...Object.keys(neutral).map(k=>s.arm[k]-prev.arm[k]))<=.96+1e-8);
  ok(s.jaw>=0&&s.jaw<=1);
  if(r.armMoved&&s.jaw>0)simultaneous++;
 }
 ok(JSON.stringify(r.state.arm)!==JSON.stringify(neutral));
 const oldArm=JSON.stringify(r.state.arm);
 r=tick('pointing',[{id:'button',rect,target:true},{id:'cover',rect:{x:0,y:0,w:700,h:650},target:false}]);eq(r.armBlocked,true);eq(JSON.stringify(r.state.arm),oldArm);
 const before=JSON.stringify(c.snapshot());
 t+=16;r=c.tick(t,{sequence:seq,observedAt:t,elements:[]},{mode:'listening'});eq(r.reason,'replayed_observation');eq(JSON.stringify(c.snapshot()),before);
 for(let i=0;i<65;i++)r=tick('listening',[]);
 eq(r.state.mode,'listening');eq(r.state.jaw,0);eq(r.state.speechActive,false);
 eq(r.state.headRoll,0);eq(r.state.torsoYawHint,0);eq(JSON.stringify(r.state.arm),JSON.stringify(neutral));eq(JSON.stringify(r.state.eyes),JSON.stringify([[0,0],[0,0]]));
}
ok(simultaneous>0);console.log(JSON.stringify({checks,frames,simultaneous}));
