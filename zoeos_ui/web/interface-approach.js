/* Conservative interface approach in the native room projection. No DOM clicks. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeInterfaceApproach=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const valid=r=>r&&[r.left,r.top,r.width,r.height].every(Number.isFinite)&&r.width>0&&r.height>0;
 const right=r=>r.left+r.width,bottom=r=>r.top+r.height;
 const overlap=(a,b,gap=0)=>a.left<right(b)+gap&&right(a)>b.left-gap&&a.top<bottom(b)+gap&&bottom(a)>b.top-gap;
 const inside=(a,b)=>a.left>=b.left&&a.top>=b.top&&right(a)<=right(b)&&bottom(a)<=bottom(b);
 const point=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.depth);
 function envelope(a,b,mid){
  // Native x projection is quadratic along a room segment. Bound it using
  // its quadratic Bezier control point; feet y is linear. Body height is
  // monotonic in depth. Width/height come from the host's conservative model.
  const xs=[a.x,b.x,2*mid.x-(a.x+b.x)/2];
  const hw=Math.max(a.width,b.width,mid.width)/2;
  const h=Math.max(a.height,b.height,mid.height);
  const left=Math.min(...xs)-hw,top=Math.min(a.y,b.y)-h;
  return {left,top,width:Math.max(...xs)+hw-left,height:Math.max(a.y,b.y)+10-top};
 }
 const good=b=>b&&[b.x,b.y,b.width,b.height].every(Number.isFinite)&&b.width>0&&b.height>0;
 function travelClear({target,safe,start,destination,project,obstacles=[],gap=12}){
  if(!valid(target)||!valid(safe)||!point(start)||!point(destination)||typeof project!=='function'||!Array.isArray(obstacles)||obstacles.length>32||!obstacles.every(valid)||!Number.isFinite(gap)||gap<0||!inside(target,safe))return false;
  const a=project(start),b=project(destination),mid=project({x:(start.x+destination.x)/2,depth:(start.depth+destination.depth)/2});
  if(![a,b,mid].every(good))return false;
  const swept=envelope(a,b,mid);
  return inside(swept,safe)&&![target,...obstacles].some(r=>overlap(swept,r,gap));
 }
 function plan({target,safe,start,project,unproject,obstacles=[],gap=12}){
  if(!valid(target)||!valid(safe)||!point(start)||typeof project!=='function'||typeof unproject!=='function'||!Array.isArray(obstacles)||obstacles.length>32||!obstacles.every(valid)||!Number.isFinite(gap)||gap<0||!inside(target,safe))return null;
  const body=project(start);
  if(!good(body))return null;
  const cx=target.left+target.width/2,cy=target.top+target.height/2;
  const opts=[];
  for(const side of ['left','right']){
   const x=side==='left'?target.left-body.width/2-gap-2:right(target)+body.width/2+gap+2;
   // Approximate shoulder height at 70% of full body height.
   const dest=unproject(x,cy+body.height*.7);
   if(!point(dest)||dest.x<.13||dest.x>.87||dest.depth<.07||dest.depth>.84)continue;
   const end=project(dest),mid=project({x:(start.x+dest.x)/2,depth:(start.depth+dest.depth)/2});
   if(!good(end)||!good(mid))continue;
   const swept=envelope(body,end,mid);
   if(!inside(swept,safe)||[target,...obstacles].some(r=>overlap(swept,r,gap)))continue;
   // Reject clamped inverse projections that put the gesture far from target.
   const shoulderY=end.y-end.height*.7;
   if(Math.abs(shoulderY-cy)>end.height*.35||Math.abs(end.x-cx)>end.width+target.width/2+gap+15)continue;
   opts.push({destination:dest,side:side==='left'?'right':'left',distance:Math.hypot(dest.x-start.x,dest.depth-start.depth)});
  }
  return opts.sort((a,b)=>a.distance-b.distance)[0]||null;
 }
 return Object.freeze({plan,envelope,travelClear});
});
