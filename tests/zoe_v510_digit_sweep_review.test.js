const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-digit-sweep-review.js'),skeleton=require('../zoeos_ui/web/zoe-five-digit-review.js'),author=require('../zoeos_ui/web/zoe-digit-authoring-review.js'),occ=require('../zoeos_ui/web/zoe-digit-occlusion-review.js'),contact=require('../zoeos_ui/web/zoe-digit-contact-review.js');
function checks(api,skeleton,author,occ,contact){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const names=['open','point','grasp','pinch'],poses=Object.fromEntries(names.map(n=>[n,n==='pinch'?contact.solvePinch(skeleton,author,occ).pose:contact.safePreset(skeleton,author,occ,n).pose]));
 const results=[];let certified=0,direct=0,viaNeutral=0,totalPairs=0,totalNodes=0,minProvenGap=Infinity;
 for(const from of names)for(const to of names){
   const r=api.plan(skeleton,author,occ,contact,poses[from],poses[to],'L'),m=api.plan(skeleton,author,occ,contact,poses[from],poses[to],'R');
   check(r.accepted&&m.accepted,"safe route "+from+" "+to+" "+JSON.stringify(r));
   check(r.waypoints.length===m.waypoints.length,"mirror route");
   check(r.legs.every(l=>l.certified&&l.minimumProvenGap>0&&!l.activationAllowed),"positive bound");
   check(m.legs.every((l,i)=>Math.abs(l.minimumProvenGap-r.legs[i].minimumProvenGap)<1e-12),"mirror bounds");
   const n=r.waypoints.length;certified+=2;if(n===2)direct+=2;else viaNeutral+=2;
   totalPairs+=r.legs.reduce((a,l)=>a+l.pairChecks,0)+m.legs.reduce((a,l)=>a+l.pairChecks,0);totalNodes+=r.legs.reduce((a,l)=>a+l.nodes,0)+m.legs.reduce((a,l)=>a+l.nodes,0);
   minProvenGap=Math.min(minProvenGap,...r.legs.map(l=>l.minimumProvenGap));
   results.push({from,to,legs:n-1,direct:r.direct.status,nodes:r.legs.reduce((a,l)=>a+l.nodes,0),minimumProvenGap:Math.min(...r.legs.map(l=>l.minimumProvenGap))});
 }
 const unsafe=api.certify(skeleton,author,occ,contact,poses.open,skeleton.preset('pinch'));
 check(unsafe.status==='collision'&&!unsafe.certified,"unsafe endpoint");
 const limited=api.certify(skeleton,author,occ,contact,poses.open,poses.pinch,'L',{maxDepth:0});
 check(limited.status==='unresolved'&&!limited.certified,"fail closed budget");
 // Independent endpoint motion check, sampled only to catch bound implementation errors.
 let motionChecks=0;
 for(const to of names){const b=api.speeds(skeleton,poses.open,poses[to]);let prev=occ.segments(skeleton,author,poses.open,'L');
 for(let i=1;i<=100;i++){const next=occ.segments(skeleton,author,contact.mix(skeleton,poses.open,poses[to],i/100),'L');for(let j=0;j<15;j++)for(const k of ['a','b']){check(Math.hypot(...next[j][k].map((x,i)=>x-prev[j][k][i]))<=b[next[j].id]/100+1e-12,"motion bound");motionChecks++;}prev=next;}}
 // Construct clear endpoints with a colliding midpoint by swapping index/middle spread.
 // Search a bounded set of poses for an actual counterexample instead of assuming one.
 let witness=null;
 const rest=poses.open;
 for(const a of [-25,-15,5,15,25])for(const b of [-18,-9,9,18]){
   const p=JSON.parse(JSON.stringify(rest));p.index.spread=a;p.middle.spread=b;
   if(!contact.evaluate(skeleton,author,occ,p).safe)continue;
   for(const c of [-25,-15,5,15,25])for(const d of [-18,-9,9,18]){
     if(witness)break;const q=JSON.parse(JSON.stringify(rest));q.index.spread=c;q.middle.spread=d;
     if(!contact.evaluate(skeleton,author,occ,q).safe)continue;
     if(contact.evaluate(skeleton,author,occ,contact.mix(skeleton,p,q,.5)).safe)continue;
     const r=api.certify(skeleton,author,occ,contact,p,q);check(r.status==='collision'&&!r.certified,"interior collision");witness={a,b,c,d,t:r.detail.t};
   }
 }
 return {assertions,certified,direct,viaNeutral,totalPairs,totalNodes,minProvenGap,motionChecks,witness,results};
}
test('RC151 conservative continuous finger clearance and fail-closed routes',()=>assert.equal(checks(api,skeleton,author,occ,contact).assertions,12066));
