const test=require('node:test');const assert=require('node:assert/strict');const req=n=>require('../zoeos_ui/web/zoe-'+n+'-review.js');
function checks(api,arm,carry,sk,author,occ,contact,sweep,grasp){
 let assertions=0,frames=0,pairChecks=0,certified=0,reroutes=0,motionChecks=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++},rest={shoulder:0,elbow:0,wrist:0},results=[];
 for(const side of ['L','R'])for(const name of ['small','medium','large']){
   const c=carry.create(sk,author,occ,contact,sweep,grasp,side);check(c.attach(grasp.fixture(name,side)).accepted,'attach');
   const m=api.model(arm,carry,sk,author,occ,c.snapshot()),sign=side==='L'?1:-1,to={shoulder:25*sign,elbow:20*sign,wrist:-10*sign},obs=[api.torso()];
   const direct=api.certify(arm,m,rest,to,obs);check(direct.certified,'torso clear outward '+side+name);certified++;pairChecks+=direct.checks;
   const speeds=m.speeds(rest,to);let prev=m.shapes(rest);
   for(let i=0;i<=120;i++){
     const shapes=m.shapes(arm.mix(rest,to,i/120));check(shapes.length===19,'all shapes');check(shapes.every(x=>obs.every(o=>api.gap(x,o)>0)),'sample clearance');
     if(i)for(let j=0;j<shapes.length;j++)for(const k of ['a','b']){check(Math.hypot(...shapes[j][k].map((v,l)=>v-prev[j][k][l]))<=speeds[shapes[j].id]/120+1e-9,'motion bound');motionChecks++;}
     prev=shapes;frames++;
   }
   const blocker={id:'blocked-end',center:m.shapes(to).at(-1).a,radius:8};check(api.certify(arm,m,rest,to,[blocker]).status==='collision','endpoint obstruction');
   const inward={shoulder:-30*sign,elbow:-30*sign,wrist:0};check(api.certify(arm,m,rest,inward,obs).status==='collision','torso inward collision');
   const upper=m.shapes(rest)[0],tangent={id:'tangent',center:[upper.a[0],upper.a[1],upper.radius+5],radius:5};
   check(api.certify(arm,m,rest,rest,[tangent],{maxDepth:0}).status==='unresolved','marginal budget refusal');
   results.push({side,name,directGap:direct.minimumProvenGap,directNodes:direct.nodes});
   if(name==='medium'){
     let witness=null;
     for(const t of [.3,.5,.7])for(const radius of [2,5,8]){
       if(witness)continue;
       const o={id:'interior-obstacle',center:m.shapes(arm.mix(rest,to,t)).at(-1).a,radius},os=[...obs,o];
       if([rest,to].some(p=>m.shapes(p).some(x=>os.some(z=>api.gap(x,z)<=0))))continue;
       const r=api.plan(arm,m,rest,to,os);if(!r.accepted||r.direct.status!=='collision'||r.waypoints.length!==3)continue;
       check(r.legs.every(x=>x.certified),'reroute certificate');reroutes++;certified++;pairChecks+=r.direct.checks+r.legs.reduce((n,x)=>n+x.checks,0);
       for(let j=1;j<r.waypoints.length;j++)for(let k=0;k<=120;k++){check(m.shapes(arm.mix(r.waypoints[j-1],r.waypoints[j],k/120)).every(x=>os.every(z=>api.gap(x,z)>0)),'reroute dense clearance');frames++;}
       witness={t,radius,center:o.center,waypoints:r.waypoints,minimumGap:Math.min(...r.legs.map(x=>x.minimumProvenGap))};
     }
     results.at(-1).reroute=witness;
   }
 }
 check(reroutes>0,'at least one actual detour');
 check(!api.validObstacles([{id:'x',center:[0,NaN,0],radius:1}]),'invalid obstacle');
 check(!api.validObstacles([{id:'x',center:[0,0,0],radius:1},{id:'x',center:[1,0,0],radius:1}]),'duplicate');
 return {assertions,frames,pairChecks,certified,reroutes,motionChecks,results};
}
test('RC155 environment clearance and deterministic detours',()=>assert.equal(checks(req('arm-environment'),req('arm-reach'),req('object-carry'),req('five-digit'),req('digit-authoring'),req('digit-occlusion'),req('digit-contact'),req('digit-sweep'),req('object-grasp')).assertions,29331));
