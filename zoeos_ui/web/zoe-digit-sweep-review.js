/* RC151: conservative interval clearance for linear joint-space motion.
 * Capsule proxy only; excludes adjacent same-digit segments as RC150 does.
 * Bounds are analytic in real arithmetic, with a numerical safety margin.
 * This is not a skin/palm/object collision model or production approval. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeDigitSweepReview=api;})(globalThis,function(){
 'use strict';
 const RAD=Math.PI/180,MARGIN=1e-6;
 function speeds(skeleton,from,to){
   if(!skeleton.valid(from)||!skeleton.valid(to))throw Error('invalid_pose');
   const defs=skeleton.specification(),out={};
   for(const n of skeleton.names){
     const a=from[n],b=to[n],spread=Math.abs(b.spread-a.spread)*RAD;
     let flex=0,speed=0;
     for(let j=0;j<3;j++){
       flex+=(b.flex[j]-a.flex[j])*RAD;
       // |d direction / d spread| <= 1 and |d direction / d flex| = 1.
       // Every point on a segment moves no faster than its endpoint bound.
       speed+=defs[n].lengths[j]*(spread+Math.abs(flex));
       out[n+':'+j]=speed;
     }
   }
   return out;
 }
 function certify(skeleton,author,occlusion,contact,from,to,side='L',options={}){
   const maxDepth=options.maxDepth??18,maxNodes=options.maxNodes??8191;
   if(!['L','R'].includes(side)||!Number.isInteger(maxDepth)||maxDepth<0||maxDepth>22||!Number.isInteger(maxNodes)||maxNodes<1||maxNodes>32767)throw Error('invalid_budget');
   const bounds=speeds(skeleton,from,to),cache=new Map();
   let nodes=0,leaves=0,pairChecks=0,lower=Infinity,maxUsedDepth=0;
   function sample(t){
     if(!cache.has(t)){
       const p=contact.mix(skeleton,from,to,t),s=occlusion.segments(skeleton,author,p,side),pairs=[];
       for(let i=0;i<s.length;i++)for(let j=i+1;j<s.length;j++){
         const a=s[i],b=s[j];if(a.digit===b.digit&&Math.abs(a.index-b.index)===1)continue;
         pairs.push({a:a.id,b:b.id,gap:contact.closest(a,b).gap,speed:bounds[a.id]+bounds[b.id]});pairChecks++;
       }
       cache.set(t,pairs);
     }
     return cache.get(t);
   }
   function report(status,detail=null){return {status,certified:status==='clear',detail,nodes,leaves,samples:cache.size,pairChecks,maxUsedDepth,minimumProvenGap:status==='clear'?lower:null,activationAllowed:false};}
   for(const t of [0,1]){
     const hit=sample(t).find(p=>p.gap< -MARGIN);
     if(hit)return report('collision',{t,...hit});
   }
   const stack=[[0,1,0]];
   while(stack.length){
     const [a,b,depth]=stack.pop();
     if(nodes>=maxNodes)return report('unresolved',{reason:'node_budget',interval:[a,b]});
     nodes++;maxUsedDepth=Math.max(maxUsedDepth,depth);
     const t=(a+b)/2,pairs=sample(t),hit=pairs.find(p=>p.gap< -MARGIN);
     if(hit)return report('collision',{t,...hit});
     const gap=Math.min(...pairs.map(p=>p.gap-p.speed*(b-a)/2-MARGIN));
     if(gap>0){leaves++;lower=Math.min(lower,gap);continue;}
     if(depth>=maxDepth)return report('unresolved',{reason:'depth_budget',interval:[a,b],lowerBound:gap});
     stack.push([t,b,depth+1],[a,t,depth+1]);
   }
   return report('clear');
 }
 function plan(skeleton,author,occlusion,contact,from,to,side='L',options={}){
   const direct=certify(skeleton,author,occlusion,contact,from,to,side,options);
   if(direct.certified)return {accepted:true,waypoints:[from,to].map(p=>JSON.parse(JSON.stringify(p))),legs:[direct],direct};
   const rest=skeleton.neutral(),first=certify(skeleton,author,occlusion,contact,from,rest,side,options);
   if(!first.certified)return {accepted:false,waypoints:[],legs:[first],direct};
   const second=certify(skeleton,author,occlusion,contact,rest,to,side,options);
   return {accepted:second.certified,waypoints:second.certified?[from,rest,to].map(p=>JSON.parse(JSON.stringify(p))):[],legs:[first,second],direct};
 }
 return Object.freeze({speeds,certify,plan});
});
