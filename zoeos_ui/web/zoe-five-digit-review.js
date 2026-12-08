/* RC145: independent five-digit kinematics, NOT a texture binding.
 * Normalised palm-local units; x across palm, y towards fingertips, z curl.
 * The screen-right skeleton mirrors x only. No physical contact claim. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeFiveDigitReview=api;})(globalThis,function(){
 'use strict';
 const names=Object.freeze(['thumb','index','middle','ring','little']);
 const defs=Object.freeze({
 thumb:{base:[-.43,.38,0],lengths:[.36,.29,.23],spread:[-65,75],flex:[65,75,80],rest:-45},
 index:{base:[-.29,.94,0],lengths:[.39,.26,.19],spread:[-25,25],flex:[85,105,80],rest:-5},
 middle:{base:[-.07,1,0],lengths:[.43,.29,.21],spread:[-18,18],flex:[85,105,80],rest:0},
 ring:{base:[.16,.96,0],lengths:[.40,.27,.19],spread:[-20,20],flex:[85,105,80],rest:5},
 little:{base:[.36,.85,0],lengths:[.31,.22,.16],spread:[-25,30],flex:[85,105,80],rest:12}
 });
 const rad=Math.PI/180,clamp=(a,b,c)=>Math.max(b,Math.min(c,a)),distance=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
 function neutral(){return Object.fromEntries(names.map(n=>[n,{spread:defs[n].rest,flex:[0,0,0]}]));}
 function validDigit(n,d){const q=defs[n];return names.includes(n)&&!!d&&Number.isFinite(d.spread)&&d.spread>=q.spread[0]&&d.spread<=q.spread[1]&&Array.isArray(d.flex)&&d.flex.length===3&&d.flex.every((v,i)=>Number.isFinite(v)&&v>=0&&v<=q.flex[i]);}
 function valid(p){return !!p&&names.every(n=>validDigit(n,p[n]));}
 function chain(n,d,side='L'){
   if(!validDigit(n,d)||!['L','R'].includes(side))throw Error('invalid_digit_pose');
   const q=defs[n],sign=side==='L'?1:-1,points=[q.base.slice()],a=d.spread*rad;let f=0;
   for(let i=0;i<3;i++){f+=d.flex[i]*rad;const last=points.at(-1),len=q.lengths[i];points.push([last[0]+len*Math.sin(a)*Math.cos(f),last[1]+len*Math.cos(a)*Math.cos(f),last[2]+len*Math.sin(f)]);}
   return points.map(([x,y,z])=>[sign*x,y,z]);
 }
 function forward(p,side='L'){if(!valid(p))throw Error('invalid_hand_pose');return Object.fromEntries(names.map(n=>[n,chain(n,p[n],side)]));}
 function preset(name){
   const p=neutral();if(name==='open')return p;
   if(name!=='point'&&name!=='grasp'&&name!=='pinch')throw Error('unknown_hand_preset');
   for(const n of names.slice(1)){if(name==='point'&&n==='index'||name==='pinch'&&n==='index')continue;p[n].flex=name==='grasp'?[55,70,45]:[65,85,55];}
   p.thumb={spread:20,flex:[20,30,10]};
   if(name==='pinch')return solvePinch(p).pose;
   return p;
 }
 // Deterministic bounded coordinate descent. Return residual and status,
 // never imply that a target is reachable merely because it was requested.
 function optimise(p,variables,loss){
   if(!valid(p))throw Error('invalid_seed');
   const out=Object.fromEntries(names.map(n=>[n,{spread:p[n].spread,flex:p[n].flex.slice()}]));
   let best=loss(out),evaluations=1;
   for(const step of [20,10,5,2,1,.5,.25,.1]){
     for(let pass=0;pass<12;pass++){
       let moved=false;
       for(const [n,i] of variables){
         const q=defs[n],d=out[n],old=i<0?d.spread:d.flex[i],lo=i<0?q.spread[0]:0,hi=i<0?q.spread[1]:q.flex[i];let chosen=old;
         for(const dir of [-1,1]){const val=clamp(old+dir*step,lo,hi);if(val===old)continue;if(i<0)d.spread=val;else d.flex[i]=val;const score=loss(out);evaluations++;if(score<best-1e-12){best=score;chosen=val;}}
         if(i<0)d.spread=chosen;else d.flex[i]=chosen;if(chosen!==old)moved=true;
       }
       if(!moved)break;
     }
   }
   return {pose:out,error:Math.sqrt(best),evaluations};
 }
 function tip(n,p,side='L'){return chain(n,p[n],side)[3];}
 function solveTip(n,target,seed=neutral(),side='L'){
   if(!names.includes(n)||!Array.isArray(target)||target.length!==3||!target.every(v=>Number.isFinite(v)&&Math.abs(v)<=5)||!['L','R'].includes(side))throw Error('invalid_target');
   const r=optimise(seed,[-1,0,1,2].map(i=>[n,i]),p=>distance(tip(n,p,side),target)**2);
   return {...r,reached:r.error<=.025};
 }
 function solvePinch(seed=neutral()){
   const r=optimise(seed,['thumb','index'].flatMap(n=>[-1,0,1,2].map(i=>[n,i])),p=>distance(tip('thumb',p),tip('index',p))**2);
   return {...r,reached:r.error<=.025};
 }
 function specification(){return JSON.parse(JSON.stringify(defs));}
 return Object.freeze({names,neutral,valid,chain,forward,preset,solveTip,solvePinch,specification});
});
