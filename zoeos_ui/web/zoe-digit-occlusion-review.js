/* RC149: conservative segment-level projected occlusion review.
 * Geometry only. No real texture depth, collision physics or activation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeDigitOcclusionReview=api;})(globalThis,function(){
 'use strict';
 const epsilon=1e-9,depthMargin=.02;
 const clamp=t=>Math.max(0,Math.min(1,t));
 const cross=(a,b)=>a[0]*b[1]-a[1]*b[0],sub=(a,b)=>[a[0]-b[0],a[1]-b[1]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
 const lerp=(a,b,t)=>a+(b-a)*t;
 function nearest(p,a,b){const d=sub(b,a),l=dot(d,d),t=l>epsilon?clamp(dot(sub(p,a),d)/l):0;return {t,distance:Math.hypot(p[0]-lerp(a[0],b[0],t),p[1]-lerp(a[1],b[1],t))};}
 function closest(a,b){
   const p=a.a,q=b.a,r=sub(a.b,p),s=sub(b.b,q),det=cross(r,s);
   if(Math.abs(det)>epsilon){const t=cross(sub(q,p),s)/det,u=cross(sub(q,p),r)/det;if(t>=0&&t<=1&&u>=0&&u<=1)return {t,u,distance:0,crossing:true};}
   const x=nearest(a.a,b.a,b.b),y=nearest(a.b,b.a,b.b),z=nearest(b.a,a.a,a.b),w=nearest(b.b,a.a,a.b);
   return [{t:0,u:x.t,distance:x.distance},{t:1,u:y.t,distance:y.distance},{t:z.t,u:0,distance:z.distance},{t:w.t,u:1,distance:w.distance}].sort((p,q)=>p.distance-q.distance)[0];
 }
 function validSegment(s){return !!s&&typeof s.id==='string'&&typeof s.digit==='string'&&Number.isInteger(s.index)&&s.index>=0&&s.index<=2&&[s.a,s.b].every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite))&&Number.isFinite(s.radius)&&s.radius>0&&s.radius<=1;}
 function pair(a,b){
   if(!validSegment(a)||!validSegment(b)||a.id===b.id)throw Error('invalid_segment');
   if(a.digit===b.digit&&Math.abs(a.index-b.index)===1)return {kind:'adjacent_joint'};
   const c=closest(a,b);
   if(c.distance>a.radius+b.radius+epsilon)return {kind:'disjoint',distance:c.distance};
   const za=lerp(a.a[2],a.b[2],c.t),zb=lerp(b.a[2],b.b[2],c.u);
   // Treat each bone as a capsule in depth as well as projected x/y.
   // Only a separated full depth interval permits a global draw order.
   const amin=Math.min(a.a[2],a.b[2])-a.radius,amax=Math.max(a.a[2],a.b[2])+a.radius,bmin=Math.min(b.a[2],b.b[2])-b.radius,bmax=Math.max(b.a[2],b.b[2])+b.radius;
   const info={distance:c.distance,crossing:!!c.crossing,localDepthDelta:za-zb};
   if(amax+depthMargin<bmin)return {...info,kind:'ordered',back:a.id,front:b.id};
   if(bmax+depthMargin<amin)return {...info,kind:'ordered',back:b.id,front:a.id};
   return {...info,kind:'unresolved'};
 }
 function segments(skeleton,author,pose,side){
   const chains=skeleton.forward(pose,side),guide=author.template(skeleton,side);
   return skeleton.names.flatMap(n=>{const radius=guide.layers.find(l=>l.name===n).radius/64;return chains[n].slice(1).map((b,i)=>({id:n+':'+i,digit:n,index:i,a:chains[n][i].slice(),b:b.slice(),radius}));});
 }
 function analyse(s){
   if(!Array.isArray(s)||s.length!==15||s.some(x=>!validSegment(x))||new Set(s.map(x=>x.id)).size!==15)throw Error('invalid_segment_set');
   const edges=[],unresolved=[],counts={disjoint:0,adjacent_joint:0,ordered:0,unresolved:0};
   for(let i=0;i<s.length;i++)for(let j=i+1;j<s.length;j++){const r=pair(s[i],s[j]);counts[r.kind]++;if(r.kind==='ordered')edges.push([r.back,r.front]);if(r.kind==='unresolved')unresolved.push({a:s[i].id,b:s[j].id,...r});}
   const pending=new Set(s.map(x=>x.id)),order=[];
   while(pending.size){
     const available=s.filter(x=>pending.has(x.id)&&!edges.some(([a,b])=>b===x.id&&pending.has(a))).sort((a,b)=>(a.a[2]+a.b[2])-(b.a[2]+b.b[2])||(a.id<b.id?-1:1));
     if(!available.length)break;
     order.push(available[0].id);pending.delete(available[0].id);
   }
   const edgeOn=s.filter(x=>Math.hypot(x.b[0]-x.a[0],x.b[1]-x.a[1])<.025).map(x=>x.id);
   return {counts,edges,unresolved,edgeOn,order,cycle:pending.size>0,fullyOrdered:pending.size===0&&!unresolved.length&&!edgeOn.length,activationAllowed:false};
 }
 return Object.freeze({pair,segments,analyse});
});
