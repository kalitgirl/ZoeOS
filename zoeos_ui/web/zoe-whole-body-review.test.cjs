const assert=require('node:assert/strict'),api=require('./zoe-whole-body-review.js');
let checks=0,frames=0,overlap=0;
const eq=(a,b)=>{assert.equal(a,b);checks++},ok=v=>eq(Boolean(v),true),dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
for(let i=0;i<=100;i++)for(const side of ['L','R'])for(const w of [0,.5,1]){
 const l=api.leg(side,i/100,w);ok(Math.abs(dist(l.hip,l.knee)-api.upper)<1e-8);ok(Math.abs(dist(l.knee,l.ankle)-api.lower)<1e-8);
 if(l.stance)eq(l.ankle[1],api.ground);else ok(l.ankle[1]<=api.ground);
}
for(const side of ['L','R']){
 const c=api.create(side,{x:300,y:300,w:90,h:180}),rect=side==='L'?{x:100,y:570,w:30,h:20}:{x:520,y:600,w:30,h:20};
 let t=0,seq=0;
 const tick=(walking=true,mode='pointing',gap=16)=>{t+=gap;return c.tick(t,{sequence:++seq,observedAt:t,elements:[{id:'target',rect,target:true}]},{walking,mode,id:'target'})};
 for(let i=0;i<120;i++){
   const before=c.snapshot();eq(c.ingestSpeech({sequence:i+1,observedAt:t,openness:.4+.3*Math.sin(i)}),true);
   const r=tick();eq(r.accepted,true);frames++;const s=r.state;
   ok(s.walkWeight>=0&&s.walkWeight<=1);ok(s.phase>=0&&s.phase<1);ok(s.legs.L.stance||s.legs.R.stance);
   ok(Math.abs(s.elapsed-before.elapsed-.016)<1e-8);
   eq(s.attention.headRoll,s.attention.neckRoll);eq(s.attention.torsoApplied,false);eq(s.activationAllowed,false);
   for(const a of s.hair.angles)ok(Math.abs(a)<=25);
   for(let j=1;j<s.hair.points.length;j++)ok(Math.abs(dist(s.hair.points[j],s.hair.points[j-1])-28)<1e-8);
   for(const tri of s.torso.triangles){const [a,b,d]=tri.map(k=>s.torso.vertices[k]);ok((b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0])>0);}
   eq(JSON.stringify(s.torso.vertices[0]),'[265,260]');eq(JSON.stringify(s.torso.vertices[1]),'[425,260]');
   if(r.armMoved&&s.walkWeight>0&&s.attention.jaw>0&&s.hair.angles.some(a=>Math.abs(a)>1e-5))overlap++;
 }
 let before=c.snapshot();let r=tick(true,'pointing',200);eq(r.reason,'clock_gap');eq(r.state.paused,true);eq(r.state.elapsed,before.elapsed);eq(JSON.stringify(r.state.legs),JSON.stringify(before.legs));
 r=tick();eq(r.reason,'paused');c.resume();r=tick();eq(r.accepted,true);frames++;ok(Math.abs(r.state.elapsed-before.elapsed-.016)<1e-8);
 for(let i=0;i<65;i++){r=tick(false,'listening');eq(r.accepted,true);frames++;}
 eq(r.state.walkWeight,0);eq(r.state.phase,0);eq(r.state.attention.jaw,0);eq(r.state.attention.headRoll,0);
 eq(JSON.stringify(r.state.attention.arm),JSON.stringify({shoulder:0,elbow:0,wrist:0}));
}
ok(overlap>0);console.log(JSON.stringify({checks,frames,overlap}));
