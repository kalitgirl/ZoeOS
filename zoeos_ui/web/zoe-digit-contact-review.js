/* RC150: finite-radius 3D finger contact proxy. Review only.
 * Capsule tests exclude adjacent segments of the same digit (shared joint).
 * No palm, object, skin contact, swept collision or production activation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeDigitContactReview=api;})(globalThis,function(){
 'use strict';
 const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),clamp=x=>Math.min(1,Math.max(0,x)),tol=1e-7;
 const clone=p=>JSON.parse(JSON.stringify(p));
 function validSegment(s){return !!s&&typeof s.id==='string'&&typeof s.digit==='string'&&Number.isInteger(s.index)&&s.index>=0&&s.index<=2&&[s.a,s.b].every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite))&&Number.isFinite(s.radius)&&s.radius>0&&s.radius<=1;}
 function closest(a,b){
   if(!validSegment(a)||!validSegment(b))throw Error('invalid_segment');
   const u=sub(a.b,a.a),v=sub(b.b,b.a),w=sub(a.a,b.a),A=dot(u,u),B=dot(u,v),C=dot(v,v),D=dot(u,w),E=dot(v,w),det=A*C-B*B;
   const cs=[[0,C?clamp(E/C):0],[1,C?clamp((E+B)/C):0],[A?clamp(-D/A):0,0],[A?clamp((B-D)/A):0,1]];
   if(det>1e-15){const t=(B*E-C*D)/det,q=(A*E-B*D)/det;if(t>=0&&t<=1&&q>=0&&q<=1)cs.push([t,q]);}
   let best={distance:Infinity,t:0,u:0};
   for(const [t,q] of cs){const distance=Math.hypot(...w.map((x,i)=>x+t*u[i]-q*v[i]));if(distance<best.distance)best={distance,t,u:q};}
   return {...best,gap:best.distance-a.radius-b.radius};
 }
 function audit(segments){
   if(!Array.isArray(segments)||segments.length!==15||segments.some(s=>!validSegment(s))||new Set(segments.map(s=>s.id)).size!==15)throw Error('invalid_segments');
   let tested=0,excluded=0,minGap=Infinity,penalty=0,maxPenetration=0;const collisions=[];
   for(let i=0;i<15;i++)for(let j=i+1;j<15;j++){
     const a=segments[i],b=segments[j];if(a.digit===b.digit&&Math.abs(a.index-b.index)===1){excluded++;continue;}
     const c=closest(a,b);tested++;minGap=Math.min(minGap,c.gap);if(c.gap<0)penalty+=c.gap*c.gap;
     if(c.gap< -tol){maxPenetration=Math.max(maxPenetration,-c.gap);collisions.push({a:a.id,b:b.id,gap:c.gap});}
   }
   return {tested,excluded,minGap,penalty,maxPenetration,collisions,safe:collisions.length===0,activationAllowed:false};
 }
 function evaluate(skeleton,author,occlusion,pose,side='L'){
   const s=occlusion.segments(skeleton,author,pose,side),report=audit(s),a=s.find(x=>x.id==='thumb:2'),b=s.find(x=>x.id==='index:2');
   const tipGap=Math.hypot(...sub(a.b,b.b))-a.radius-b.radius;
   return {...report,tipGap,pinchContact:report.safe&&tipGap>=-tol&&tipGap<=.015};
 }
 function solvePinch(skeleton,author,occlusion,seed=skeleton.preset('pinch')){
   if(!skeleton.valid(seed))throw Error('invalid_seed');
   const p=clone(seed),defs=skeleton.specification(),vars=['thumb','index'].flatMap(n=>[-1,0,1,2].map(i=>[n,i]));
   const evalPose=()=>evaluate(skeleton,author,occlusion,p);
   const loss=r=>(r.tipGap-.004)**2+250*r.penalty;
   let best=loss(evalPose()),evaluations=1;
   for(const step of [15,7,3,1,.4,.15,.05])for(let pass=0;pass<15;pass++){
     let changed=false;
     for(const [n,i] of vars){
       const d=p[n],q=defs[n],old=i<0?d.spread:d.flex[i],lo=i<0?q.spread[0]:0,hi=i<0?q.spread[1]:q.flex[i];let chosen=old;
       for(const sign of [-1,1]){
         const x=Math.max(lo,Math.min(hi,old+sign*step));if(x===old)continue;
         if(i<0)d.spread=x;else d.flex[i]=x;
         const score=loss(evalPose());evaluations++;if(score<best-1e-12){best=score;chosen=x;}
       }
       if(i<0)d.spread=chosen;else d.flex[i]=chosen;if(chosen!==old)changed=true;
     }
     if(!changed)break;
   }
   const result=evalPose();return {pose:p,report:result,accepted:result.pinchContact,evaluations};
 }
 function mix(skeleton,a,b,t){
   if(!skeleton.valid(a)||!skeleton.valid(b)||!Number.isFinite(t)||t<0||t>1)throw Error('invalid_interpolation');
   return Object.fromEntries(skeleton.names.map(n=>[n,{spread:a[n].spread+(b[n].spread-a[n].spread)*t,flex:a[n].flex.map((x,i)=>x+(b[n].flex[i]-x)*t)}]));
 }
 function safePreset(skeleton,author,occlusion,name){
   if(!['open','point','grasp'].includes(name))throw Error('unsupported_preset');
   const p=skeleton.preset(name),rest=skeleton.neutral();let evaluations=0;
   for(let i=0;i<=40;i++){
     const candidate=clone(p);candidate.thumb=mix(skeleton,p,rest,i/40).thumb;
     const report=evaluate(skeleton,author,occlusion,candidate);evaluations++;
     if(report.safe)return {pose:candidate,report,accepted:true,evaluations,thumbRetreat:i/40};
   }
   return {pose:rest,report:evaluate(skeleton,author,occlusion,rest),accepted:false,evaluations,thumbRetreat:1};
 }
 function sampledTransition(skeleton,author,occlusion,from,to,steps=60){
   if(!Number.isInteger(steps)||steps<1||steps>240)throw Error('invalid_steps');
   const frames=[],failures=[];
   for(let i=0;i<=steps;i++){const p=mix(skeleton,from,to,i/steps),r=evaluate(skeleton,author,occlusion,p);frames.push(r.safe);if(!r.safe)failures.push(i);}
   return {samples:steps+1,failures,allSamplesSafe:failures.length===0,continuousCertified:false};
 }
 return Object.freeze({closest,audit,evaluate,solvePinch,safePreset,sampledTransition,mix});
});
