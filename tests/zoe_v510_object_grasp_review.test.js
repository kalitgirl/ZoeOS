const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-object-grasp-review.js'),sk=require('../zoeos_ui/web/zoe-five-digit-review.js'),author=require('../zoeos_ui/web/zoe-digit-authoring-review.js'),occ=require('../zoeos_ui/web/zoe-digit-occlusion-review.js'),contact=require('../zoeos_ui/web/zoe-digit-contact-review.js'),sweep=require('../zoeos_ui/web/zoe-digit-sweep-review.js');
function checks(api,sk,author,occ,contact,sweep){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};const results=[],rest=sk.neutral();
 for(const name of ['large','medium','small']){
   const left=api.fixture(name,'L'),right=api.fixture(name,'R'),a=api.plan(sk,author,occ,contact,sweep,rest,left,'L'),b=api.plan(sk,author,occ,contact,sweep,rest,right,'R');
   check(a.accepted&&b.accepted,'fixture '+name+' '+JSON.stringify(a));
   check(a.grip.report.accepted&&b.grip.report.accepted,'static contact');
   check(a.legs.every(l=>l.hand.certified&&l.object.certified&&l.object.minimumProvenGap>0),'continuous clearance');
   check(Math.abs(a.grip.report.opposition-b.grip.report.opposition)<1e-12&&a.grip.t===b.grip.t,'mirrored');
   check(a.grip.report.tipGaps.every(x=>x>0&&x<=.015),'tip gaps');
   check(!a.activationAllowed&&a.waypoints.length>=2,'review only');
   // Independent dense samples across the accepted routes; analytic bounds are separate.
   let samples=0,minGap=Infinity;
   for(const [route,side,obj] of [[a,'L',left],[b,'R',right]])for(let j=1;j<route.waypoints.length;j++)for(let i=0;i<=120;i++){
     const p=contact.mix(sk,route.waypoints[j-1],route.waypoints[j],i/120),r=api.evaluate(sk,author,occ,contact,p,obj,side);
     check(r.handSafe&&r.objectSafe,'sample safe');minGap=Math.min(minGap,r.minimumObjectGap);samples++;
   }
   results.push({name,radius:left.radius,tipGaps:a.grip.report.tipGaps,opposition:a.grip.report.opposition,minimumSampledGap:minGap,minimumProvenGap:Math.min(...a.legs.map(l=>l.object.minimumProvenGap)),nodes:a.legs.reduce((n,l)=>n+l.object.nodes,0),samples});
 }
 const far=api.plan(sk,author,occ,contact,sweep,rest,{center:[4,4,4],radius:.1});check(!far.accepted&&far.reason==='no_contact_candidate','out of family');
 const a=api.fixture('medium'),r=api.plan(sk,author,occ,contact,sweep,rest,a,'L',{maxDepth:0});
 check(!r.accepted&&r.waypoints.length===0,'budget fail closed');
 const seg=occ.segments(sk,author,rest,'L')[0],blocking={center:seg.b,radius:.1},hit=api.certifyObject(sk,author,occ,contact,sweep,rest,rest,blocking);
 check(hit.status==='collision'&&!hit.certified,'object collision');
 check(!api.valid({center:[0,0,NaN],radius:.1})&&!api.valid({center:[0,0,0],radius:0}),'validation');
 return {assertions,results,rejections:3};
}
test('RC152 fixed sphere opposed contact and bound checked approach',()=>assert.equal(checks(api,sk,author,occ,contact,sweep).assertions,748));
