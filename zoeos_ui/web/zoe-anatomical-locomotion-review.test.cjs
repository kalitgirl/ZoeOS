const assert=require('node:assert/strict'),api=require('./zoe-anatomical-locomotion-review.js'),base=require('./zoe-locomotion-review.js');
let checks=0,frames=0,locked=0,articulated=0,holds=0;
const eq=(a,b)=>{assert.equal(a,b);checks++},ok=v=>eq(Boolean(v),true),dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
for(const side of ['L','R']){
 const c=api.create(side,{x:300,y:300,w:90,h:180});let t=0,seq=0;
 const tick=(target,elements=[],gap=16)=>{t+=gap;return c.tick(t,{sequence:++seq,observedAt:t,elements},{rootTarget:target,mode:'listening'})};
 for(const target of [96,-96,0]){
  let settled=false;
  for(let i=0;i<400;i++){
   const before=c.snapshot();const r=tick(target);eq(r.accepted,true);frames++;
   const s=r.state,a=s.anatomy;
   ok(a.load.L>=0&&a.load.L<=1);ok(a.load.R>=0&&a.load.R<=1);ok(Math.abs(a.load.L+a.load.R-1)<1e-10);
   eq(a.load.physical,false);eq(a.pelvis.rotationApplied,false);eq(a.activationAllowed,false);
   ok(Math.abs(a.pelvis.x-s.root.x)<=5+1e-9);
   for(const k of ['L','R']){
    const l=a.legs[k],f=a.feet[k],p=before.anatomy.feet[k];
    ok(Math.abs(dist(l.hip,l.knee)-base.upper)<1e-8);ok(Math.abs(dist(l.knee,l.ankle)-base.lower)<1e-8);
    eq(JSON.stringify(l.ankle),JSON.stringify(s.legs[k].ankle));
    ok(Math.abs(dist(f.heel,l.ankle)-8)<1e-8);ok(Math.abs(dist(f.ball,l.ankle)-12)<1e-8);ok(Math.abs(dist(f.ball,f.toe)-6)<1e-8);
    ok([f.heel,f.ball,f.toe].every(p=>p[1]<=base.ground+1e-8));
    if(f.stance){eq(f.pitch,0);eq(f.toeCurl,0);if(p.stance){eq(JSON.stringify(f),JSON.stringify(p));locked++;}}
    else if(Math.abs(f.pitch)>1e-6&&f.toeCurl>0)articulated++;
   }
   for(const tri of a.mesh.triangles){const [p,q,v]=tri.map(k=>a.mesh.vertices[k]);ok((q[0]-p[0])*(v[1]-p[1])-(q[1]-p[1])*(v[0]-p[0])>0);}
   ok(dist(a.mesh.vertices[5],a.legs.L.hip)<1e-9);ok(dist(a.mesh.vertices[6],a.legs.R.hip)<1e-9);
   if(s.settled){eq(s.root.x,target);eq(a.load.L,.5);eq(a.load.R,.5);settled=true;break;}
  }
  ok(settled);
 }
 const before=c.snapshot();
 let r=tick(48,[{id:'obstacle',target:false,rect:{x:340,y:350,w:4,h:4}}]);
 eq(r.reason,'world_clearance_hold');eq(r.state.paused,true);eq(JSON.stringify(r.state.root),JSON.stringify(before.root));eq(JSON.stringify(r.state.anatomy.feet),JSON.stringify(before.anatomy.feet));holds++;
 r=tick(48);eq(r.reason,'paused');c.resume();r=tick(48);eq(r.accepted,true);
}
ok(articulated>0);console.log(JSON.stringify({checks,frames,locked,articulated,holds}));
