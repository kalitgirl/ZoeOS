const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-object-carry-review.js'),sk=require('../zoeos_ui/web/zoe-five-digit-review.js'),author=require('../zoeos_ui/web/zoe-digit-authoring-review.js'),occ=require('../zoeos_ui/web/zoe-digit-occlusion-review.js'),contact=require('../zoeos_ui/web/zoe-digit-contact-review.js'),sweep=require('../zoeos_ui/web/zoe-digit-sweep-review.js'),grasp=require('../zoeos_ui/web/zoe-object-grasp-review.js');
function checks(api,sk,author,occ,contact,sweep,grasp){
 let assertions=0,carryFrames=0,releaseFrames=0,maxLocalError=0,maxGapError=0,maxReleaseDrift=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++},dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i])),results=[];
 for(const side of ['L','R'])for(const name of ['small','medium','large']){
   const c=api.create(sk,author,occ,contact,sweep,grasp,side),o=grasp.fixture(name,side),origin={position:[0,0,0],yaw:0};
   check(!c.carry(origin).accepted&&!c.beginRelease().accepted,'idle rejects');
   const a=c.attach(o);check(a.accepted&&a.certificates.every(x=>x.hand.certified&&x.object.certified),'verified approach');
   const attached=c.snapshot(),frozen=JSON.stringify(attached.pose),initial=grasp.evaluate(sk,author,occ,contact,attached.pose,o,side);
   check(!c.attach(o).accepted,'duplicate attach');
   a.state.pose.thumb.spread=999;a.state.worldObject.center[0]=999;
   check(JSON.stringify(c.snapshot().pose)===frozen&&c.snapshot().worldObject.center[0]!==999,'copy isolation');
   for(let i=0;i<=120;i++){
     const t=i/120,f={position:[.9*t,.5*Math.sin(Math.PI*t),.25*t],yaw:75*t},r=c.carry(f);check(r.accepted,'carry');
     const s=r.state,local=api.inverse(s.worldObject.center,f),err=dist(local,o.center);maxLocalError=Math.max(maxLocalError,err);
     check(err<1e-12,'rigid attachment');check(JSON.stringify(s.pose)===frozen,'exact frozen pose');
     const seg=occ.segments(sk,author,s.pose,side),world=seg.map(x=>({...x,a:api.transform(x.a,f),b:api.transform(x.b,f)})),sphere={id:'object',digit:'object',index:0,a:s.worldObject.center,b:s.worldObject.center,radius:o.radius};
     for(let j=0;j<world.length;j++){const gap=contact.closest(world[j],sphere).gap,err=Math.abs(gap-initial.gaps[j].gap);check(err<1e-12&&gap>0,'world clearance invariant');maxGapError=Math.max(maxGapError,err);}
     check(!s.activationAllowed,'review only');carryFrames++;
   }
   const before=c.snapshot();check(!c.carry({position:[NaN,0,0],yaw:0}).accepted&&JSON.stringify(c.snapshot())===JSON.stringify(before),'invalid frame atomic');
   const limited=c.beginRelease({maxDepth:0});check(!limited.accepted&&c.snapshot().phase==='attached','uncertified release rejected');
   const r=c.beginRelease();check(r.accepted&&r.certificates.hand.certified&&r.certificates.object.certified,'release certificates');
   check(!c.carry(origin).accepted&&!c.advanceRelease(NaN).accepted,'release guards');
   const fixed=r.state.worldObject.center;
   for(let i=0;i<=120;i++){const q=c.advanceRelease(i/120);check(q.accepted,'release step');const e=dist(q.state.worldObject.center,fixed);maxReleaseDrift=Math.max(maxReleaseDrift,e);check(e===0,'stationary released object');releaseFrames++;if(i===60)check(!c.advanceRelease(.1).accepted,'no rewind');}
   const end=c.snapshot();check(end.phase==='released'&&end.localObject===null&&JSON.stringify(end.pose)===JSON.stringify(sk.neutral()),'released neutral');
   check(!c.carry(origin).accepted&&!c.advanceRelease(1).accepted,'released guards');check(c.reset().phase==='idle','reset');
   results.push({side,name,carryFrames:121,releaseFrames:121,releaseMinimumGap:r.certificates.object.minimumProvenGap});
 }
 const c=api.create(sk,author,occ,contact,sweep,grasp);check(!c.attach({center:[4,4,4],radius:.1}).accepted&&c.snapshot().phase==='idle','unreachable object');
 return {assertions,carryFrames,releaseFrames,maxLocalError,maxGapError,maxReleaseDrift,results};
}
test('RC153 rigid attachment and certified stationary release',()=>assert.equal(checks(api,sk,author,occ,contact,sweep,grasp).assertions,15319));
