const assert=require('node:assert/strict'),api=require('./zoe-locomotion-review.js');
let checks=0,frames=0,stanceFrames=0,overlap=0;
const eq=(a,b)=>{assert.equal(a,b);checks++},ok=v=>eq(Boolean(v),true),dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
for(const side of ['L','R']){
 const c=api.create(side,{x:300,y:300,w:90,h:180});
 let t=0,seq=0;
 const tick=(target,gap=16,mode='pointing')=>{t+=gap;return c.tick(t,{sequence:++seq,observedAt:t,elements:[{id:'target',rect:{x:100,y:570,w:30,h:20},target:true}]},{rootTarget:target,mode,id:'target'})};
 for(const target of [96,-96,0]){
  let settled=false;
  for(let i=0;i<400;i++){
   const prev=c.snapshot();eq(c.ingestSpeech({sequence:seq+1,observedAt:t,openness:.65}),true);
   const r=tick(target);eq(r.accepted,true);frames++;const s=r.state;
   ok(Math.abs(s.root.x-prev.root.x)<=api.STEP*1.5/api.DURATION*.016+1e-8);
   ok(s.legs.L.stance||s.legs.R.stance);
   for(const k of ['L','R']){
    const l=s.legs[k],p=prev.legs[k];ok(Math.abs(dist(l.hip,l.knee)-api.upper)<1e-8);ok(Math.abs(dist(l.knee,l.ankle)-api.lower)<1e-8);
    if(l.stance){eq(l.ankle[1],api.ground);if(p.stance){eq(JSON.stringify(l.ankle),JSON.stringify(p.ankle));stanceFrames++;}}
   }
   eq(s.balance.physicsVerified,false);eq(s.activationAllowed,false);
   if(r.pointingDeferred)eq(s.body.attention.mode,'looking');
   if(s.step&&s.body.attention.jaw>0&&s.body.hair.angles.some(a=>Math.abs(a)>1e-5))overlap++;
   if(s.settled){eq(s.root.x,target);eq(s.legs.L.ankle[0],319+target);eq(s.legs.R.ankle[0],371+target);settled=true;break;}
  }
  ok(settled);
 }
 let r=tick(24);eq(r.accepted,true);const p=c.snapshot();r=tick(24,200);eq(r.reason,'clock_gap');eq(JSON.stringify(r.state.root),JSON.stringify(p.root));eq(JSON.stringify(r.state.legs),JSON.stringify(p.legs));
 r=tick(24);eq(r.reason,'paused');c.resume();r=tick(24);eq(r.accepted,true);eq(r.state.paused,false);
 const before=c.snapshot();r=tick(101);eq(r.reason,'invalid_intent');eq(JSON.stringify(r.state.root),JSON.stringify(before.root));
}
ok(overlap>0);console.log(JSON.stringify({checks,frames,stanceFrames,overlap}));
