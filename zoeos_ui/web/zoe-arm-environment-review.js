/* RC155: fixed sphere environment, frozen-grip transport only.
 * Calibrated pixel coordinates, approximate torso and limb volumes.
 * No full-body, pickup, release or artwork collision certification. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeArmEnvironmentReview=api;})(globalThis,function(){
 'use strict';
 const RAD=Math.PI/180,MARGIN=1e-4,copy=x=>JSON.parse(JSON.stringify(x)),dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
 function validObstacles(o){return Array.isArray(o)&&o.length<=12&&o.every(x=>x&&typeof x.id==='string'&&x.id.length>0&&Array.isArray(x.center)&&x.center.length===3&&x.center.every(v=>Number.isFinite(v)&&Math.abs(v)<=2000)&&Number.isFinite(x.radius)&&x.radius>0&&x.radius<=300)&&new Set(o.map(x=>x.id)).size===o.length;}
 function torso(){return {id:'torso-proxy',center:[345,350,0],radius:42};}
 function model(arm,carry,sk,author,occ,state){
   if(!state||state.phase!=='attached'||!sk.valid(state.pose)||!state.localObject||!['L','R'].includes(state.side)||!Array.isArray(state.localObject.center)||state.localObject.center.length!==3||!state.localObject.center.every(Number.isFinite)||!Number.isFinite(state.localObject.radius)||state.localObject.radius<=0)throw Error('invalid_grip');
   state=copy(state);
   const side=state.side,rest=arm.geometry(side)[2],scale=arm.SCALE,segments=occ.segments(sk,author,state.pose,side);
   const point=(p,f)=>{const q=carry.transform(p,f);return [rest[0]+scale*q[0],rest[1]+scale*q[1],scale*q[2]];};
   function shapes(p){
     const a=arm.forward(side,p),f=arm.frame(side,p),v=q=>[...q,0];
     return [{id:'upper-arm',a:v(a.shoulder),b:v(a.elbow),radius:18,reach:0},{id:'forearm',a:v(a.elbow),b:v(a.wrist),radius:12,reach:0},
       {id:'palm-proxy',a:point([0,0,0],f),b:point([0,.8,0],f),radius:16,reach:.8*scale},
       ...segments.map(s=>({id:s.id,a:point(s.a,f),b:point(s.b,f),radius:s.radius*scale,reach:Math.max(Math.hypot(...s.a),Math.hypot(...s.b))*scale})),
       {id:'carried-object',a:point(state.localObject.center,f),b:point(state.localObject.center,f),radius:state.localObject.radius*scale,reach:Math.hypot(...state.localObject.center)*scale}];
   }
   function speeds(from,to){
     if(!arm.valid(from)||!arm.valid(to))throw Error('invalid_pose');
     const [s,e,w]=arm.geometry(side),a=(to.shoulder-from.shoulder)*RAD,b=(to.elbow-from.elbow)*RAD,c=(to.wrist-from.wrist)*RAD;
     const upper=dist(s,e)*Math.abs(a),fore=upper+dist(e,w)*Math.abs(a+b),roll=Math.abs(a+b+c);
     return Object.fromEntries(shapes(from).map(x=>[x.id,x.id==='upper-arm'?upper:x.id==='forearm'?fore:fore+x.reach*roll]));
   }
   return {shapes,speeds};
 }
 function gap(s,o){
   const d=s.b.map((v,i)=>v-s.a[i]),v=o.center.map((x,i)=>x-s.a[i]),den=d.reduce((a,x)=>a+x*x,0),t=den?Math.max(0,Math.min(1,d.reduce((a,x,i)=>a+x*v[i],0)/den)):0;
   return Math.hypot(...v.map((x,i)=>x-t*d[i]))-s.radius-o.radius;
 }
 function certify(arm,m,from,to,obstacles,options={}){
   if(!validObstacles(obstacles)||!arm.valid(from)||!arm.valid(to))throw Error('invalid_input');
   const maxDepth=options.maxDepth??16,maxNodes=options.maxNodes??4095;
   if(!Number.isInteger(maxDepth)||maxDepth<0||maxDepth>20||!Number.isInteger(maxNodes)||maxNodes<1||maxNodes>16383)throw Error('invalid_budget');
   const speed=m.speeds(from,to),stack=[[0,1,0]];let nodes=0,checks=0,min=Infinity;
   function sample(t){return m.shapes(arm.mix(from,to,t)).flatMap(s=>obstacles.map(o=>{checks++;return {shape:s.id,obstacle:o.id,gap:gap(s,o),speed:speed[s.id]};}));}
   function result(status,detail=null){return {status,certified:status==='clear',detail,nodes,checks,minimumProvenGap:status==='clear'&&Number.isFinite(min)?min:null,activationAllowed:false};}
   for(const t of [0,1]){const hit=sample(t).find(x=>x.gap< -MARGIN);if(hit)return result('collision',{t,...hit});}
   while(stack.length){
     const [a,b,depth]=stack.pop();if(nodes>=maxNodes)return result('unresolved',{reason:'node_budget'});nodes++;
     const t=(a+b)/2,p=sample(t),hit=p.find(x=>x.gap< -MARGIN);
     if(hit)return result('collision',{t,...hit});
     const lower=Math.min(...p.map(x=>x.gap-x.speed*(b-a)/2-MARGIN));
     if(lower>0){min=Math.min(min,lower);continue;}
     if(depth>=maxDepth)return result('unresolved',{reason:'depth_budget',interval:[a,b]});
     stack.push([t,b,depth+1],[a,t,depth+1]);
   }
   return result('clear');
 }
 function plan(arm,m,from,to,obstacles,options={}){
   const direct=certify(arm,m,from,to,obstacles,options);if(direct.certified)return {accepted:true,waypoints:copy([from,to]),legs:[direct],direct,attempts:1};
   let attempts=1;
   const candidates=[{shoulder:0,elbow:0,wrist:0}];
   for(const shoulder of [-30,-15,0,15,30])for(const elbow of [-30,0,30])for(const wrist of [-30,0,30])candidates.push({shoulder,elbow,wrist});
   for(const mid of candidates){
     const a=certify(arm,m,from,mid,obstacles,options);attempts++;if(!a.certified)continue;
     const b=certify(arm,m,mid,to,obstacles,options);attempts++;if(b.certified)return {accepted:true,waypoints:copy([from,mid,to]),legs:[a,b],direct,attempts};
   }
   return {accepted:false,waypoints:[],legs:[],direct,attempts,reason:'no_certified_route'};
 }
 return Object.freeze({validObstacles,torso,model,gap,certify,plan});
});
