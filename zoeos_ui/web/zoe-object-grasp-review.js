/* RC152: fixed virtual sphere, two-tip opposition and bounded approach.
 * Hand-local proxy only: no palm collision, friction, force or object transport.
 * Spheres are stationary throughout every certified path. Review only. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeObjectGraspReview=api;})(globalThis,function(){
 'use strict';
 const margin=1e-6,sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),norm=a=>Math.hypot(...a);
 const copy=v=>JSON.parse(JSON.stringify(v));
 function valid(o){return !!o&&Array.isArray(o.center)&&o.center.length===3&&o.center.every(x=>Number.isFinite(x)&&Math.abs(x)<=5)&&Number.isFinite(o.radius)&&o.radius>=.02&&o.radius<=.5;}
 function fixture(name,side='L'){
   const all={large:{center:[-.441,1.185,.609],radius:.135},medium:{center:[-.408,1.102,.659],radius:.085},small:{center:[-.395,1.058,.678],radius:.06}};
   if(!Object.hasOwn(all,name)||!['L','R'].includes(side))throw Error('invalid_fixture');
   const o=copy(all[name]);if(side==='R')o.center[0]*=-1;return o;
 }
 function evaluate(sk,author,occ,contact,pose,o,side='L'){
   if(!valid(o))throw Error('invalid_object');
   const s=occ.segments(sk,author,pose,side),hand=contact.audit(s),sphere={id:'object',digit:'object',index:0,a:o.center,b:o.center,radius:o.radius};
   const gaps=s.map(a=>({id:a.id,gap:contact.closest(a,sphere).gap})),a=s.find(x=>x.id==='thumb:2'),b=s.find(x=>x.id==='index:2');
   const u=sub(a.b,o.center),v=sub(b.b,o.center),nu=norm(u),nv=norm(v),tipGaps=[nu-a.radius-o.radius,nv-b.radius-o.radius],opposition=nu*nv>0?dot(u,v)/(nu*nv):1;
   const minimum=Math.min(...gaps.map(x=>x.gap));
   return {handSafe:hand.safe,objectSafe:minimum>margin,minimumObjectGap:minimum,gaps,tipGaps,opposition,accepted:hand.safe&&minimum>margin&&tipGaps.every(x=>x>margin&&x<=.015)&&opposition<=-.9,activationAllowed:false};
 }
 function certifyObject(sk,author,occ,contact,sweep,from,to,o,side='L',options={}){
   if(!valid(o)||!['L','R'].includes(side))throw Error('invalid_object');
   const maxDepth=options.maxDepth??18,maxNodes=options.maxNodes??8191;
   if(!Number.isInteger(maxDepth)||maxDepth<0||maxDepth>22||!Number.isInteger(maxNodes)||maxNodes<1||maxNodes>32767)throw Error('invalid_budget');
   const speed=sweep.speeds(sk,from,to),stack=[[0,1,0]];let nodes=0,pairChecks=0,minimum=Infinity;
   function sample(t){const p=contact.mix(sk,from,to,t),r=evaluate(sk,author,occ,contact,p,o,side);pairChecks+=15;return r.gaps;}
   function result(status,detail=null){return {status,certified:status==='clear',nodes,pairChecks,minimumProvenGap:status==='clear'?minimum:null,detail};}
   for(const t of [0,1]){const hit=sample(t).find(x=>x.gap< -margin);if(hit)return result('collision',{t,...hit});}
   while(stack.length){
     const [a,b,depth]=stack.pop();if(nodes>=maxNodes)return result('unresolved',{reason:'node_budget'});nodes++;
     const t=(a+b)/2,gaps=sample(t),hit=gaps.find(x=>x.gap< -margin);
     if(hit)return result('collision',{t,...hit});
     const lower=Math.min(...gaps.map(x=>x.gap-speed[x.id]*(b-a)/2-margin));
     if(lower>0){minimum=Math.min(minimum,lower);continue;}
     if(depth>=maxDepth)return result('unresolved',{reason:'depth_budget',interval:[a,b]});
     stack.push([t,b,depth+1],[a,t,depth+1]);
   }
   return result('clear');
 }
 function plan(sk,author,occ,contact,sweep,from,o,side='L',options={}){
   if(!valid(o)||!sk.valid(from))throw Error('invalid_input');
   const rest=sk.neutral(),pinch=contact.solvePinch(sk,author,occ);
   if(!pinch.accepted)return {accepted:false,reason:'pinch_seed_failed',activationAllowed:false};
   // Deterministic restricted search on the known open-to-pinch family.
   // Failure is not a proof that the object is unreachable in general.
   let best=null,evaluations=0;
   for(let i=0;i<=200;i++){
     const t=i/200,p=contact.mix(sk,rest,pinch.pose,t),r=evaluate(sk,author,occ,contact,p,o,side);evaluations++;
     if(!r.accepted)continue;
     const score=r.tipGaps.reduce((s,x)=>s+(x-.006)**2,0)+(1+r.opposition)**2;
     if(!best||score<best.score)best={pose:p,report:r,t,score};
   }
   if(!best)return {accepted:false,reason:'no_contact_candidate',evaluations,activationAllowed:false};
   const certify=(a,b)=>({hand:sweep.certify(sk,author,occ,contact,a,b,side,options),object:certifyObject(sk,author,occ,contact,sweep,a,b,o,side,options)});
   const safe=x=>x.hand.certified&&x.object.certified;
   const direct=certify(from,best.pose);let legs=[direct],waypoints=[from,best.pose];
   if(!safe(direct)){const a=certify(from,rest),b=certify(rest,best.pose);legs=[a,b];waypoints=[from,rest,best.pose];}
   const accepted=legs.every(safe);
   return {accepted,reason:accepted?'bound_checked_grip':'approach_not_certified',evaluations,grip:best,legs,waypoints:accepted?copy(waypoints):[],object:copy(o),activationAllowed:false};
 }
 return Object.freeze({valid,fixture,evaluate,certifyObject,plan});
});
