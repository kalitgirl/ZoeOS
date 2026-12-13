/* RC155: review-only static planar clearance; conservative swept bounds, no activation. All geometry in source pixels except object centre/radius (hand-local units). */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-arm-reach-review.js'));else root.ZoeArmClearanceReview=factory(root.ZoeArmReachReview);})(globalThis,function factory(arm){
  'use strict';
  const keys=['shoulder','elbow','wrist'], rad=Math.PI/180, dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const finite=(v)=>typeof v==='number'&&Number.isFinite(v);
  const point=p=>Array.isArray(p)&&p.length===2&&p.every(finite);
  const rect=r=>r&&[r.x,r.y,r.w,r.h].every(finite)&&r.w>0&&r.h>0&&finite(r.x+r.w)&&finite(r.y+r.h);
  function hits(a,b,r,pad){
    let lo=0,hi=1;
    for(let i=0;i<2;i++){
      const min=(i?r.y:r.x)-pad,max=(i?r.y+r.h:r.x+r.w)+pad,d=b[i]-a[i];
      if(d===0){if(a[i]<min||a[i]>max)return false;continue;}
      const t=(min-a[i])/d,u=(max-a[i])/d;
      lo=Math.max(lo,Math.min(t,u));hi=Math.min(hi,Math.max(t,u));if(lo>hi)return false;
    }
    return true;
  }
  function scene(input){
    if(!input||!rect(input.torso)||!Array.isArray(input.obstacles)||input.obstacles.length>32||!input.obstacles.every(rect)||!finite(input.handRadius)||input.handRadius<=0||input.handRadius>256)throw Error('invalid_scene');
    const hand=input.handSegments??[];
    if(!Array.isArray(hand)||hand.length>64||!hand.every(pair=>Array.isArray(pair)&&pair.length===2&&pair.every(p=>point(p)&&p.every(v=>Math.abs(v)<=5))))throw Error('invalid_hand_segments');
    const o=input.object;
    if(o!==null&&(!o||!Array.isArray(o.center)||o.center.length!==3||!o.center.every(finite)||o.center.some(x=>Math.abs(x)>5)||!finite(o.radius)||o.radius<=0||o.radius>5))throw Error('invalid_object');
    return {boxes:[{...input.torso,kind:'torso'},...input.obstacles.map(r=>({...r,kind:'obstacle'}))],handRadius:input.handRadius,hand:hand.map(pair=>pair.map(p=>p.slice())),object:o&&{center:o.center.slice(),radius:o.radius}};
  }
  function check(side,p,s,margin=0){
    const f=arm.forward(side,p),frame=arm.frame(side,p);
    if(frame.position.some(x=>!finite(x)||Math.abs(x)>5))return 'invalid_frame';
    const pieces=[[f.shoulder,f.elbow,12,'upper_arm'],[f.elbow,f.wrist,10,'forearm'],[f.wrist,f.wrist,s.handRadius,'hand']];
    const a=f.angle*rad, project=p=>[f.wrist[0]+arm.SCALE*(p[0]*Math.cos(a)-p[1]*Math.sin(a)),f.wrist[1]+arm.SCALE*(p[0]*Math.sin(a)+p[1]*Math.cos(a))];
    for(const [u,v] of s.hand)pieces.push([project(u),project(v),4,'finger']);
    if(s.object){
      const [x,y]=s.object.center.map(v=>v*arm.SCALE),a=f.angle*rad;
      const c=[f.wrist[0]+x*Math.cos(a)-y*Math.sin(a),f.wrist[1]+x*Math.sin(a)+y*Math.cos(a)];
      pieces.push([c,c,s.object.radius*arm.SCALE,'object']);
    }
    for(const r of s.boxes)for(const [a,b,radius,name] of pieces)if(hits(a,b,r,radius+margin))return r.kind+'_'+name;
    return null;
  }
  function edge(side,a,b,s){
    const [shoulder,elbow,wrist]=arm.geometry(side),A=dist(shoulder,elbow),B=dist(elbow,wrist);
    const delta=keys.map(k=>Math.abs(b[k]-a[k])*rad),offset=Math.max(s.object?Math.hypot(s.object.center[0],s.object.center[1])*arm.SCALE:0,...s.hand.flat().map(p=>Math.hypot(...p)*arm.SCALE));
    // Maximum point speed per unit interpolation time, using triangle inequality.
    const speed=A*delta[0]+B*(delta[0]+delta[1])+offset*(delta[0]+delta[1]+delta[2]);
    const n=Math.max(1,Math.ceil(Math.max(...delta)/ (2*rad)));
    for(let i=0;i<n;i++){
      const p=arm.mix(a,b,(i+.5)/n),reason=check(side,p,s,speed/(2*n)+1e-7);
      if(reason)return {accepted:false,reason};
    }
    return {accepted:true,intervals:n};
  }
  const length=(a,b)=>Math.hypot(...keys.map(k=>a[k]-b[k]));
  function plan(side,start,target,input){
    const s=scene(input);
    if(!arm.valid(start)||!arm.valid(target))throw Error('invalid_pose');
    const fail=reason=>({accepted:false,reason,activationAllowed:false});
    const first=check(side,start,s),last=check(side,target,s);
    if(first)return fail('start_'+first);if(last)return fail('target_'+last);
    const direct=edge(side,start,target,s);
    const ok=(waypoints,intervals)=>({accepted:true,waypoints:waypoints.map(p=>Object.fromEntries(keys.map(k=>[k,p[k]]))),intervals,activationAllowed:false});
    if(direct.accepted)return ok([start,target],direct.intervals);
    const candidates=[];
    for(const shoulder of [-30,-15,0,15,30])for(const elbow of [-30,-15,0,15,30])for(const wrist of [-30,-15,0,15,30]){
      const p={shoulder,elbow,wrist};candidates.push({p,cost:length(start,p)+length(p,target)});
    }
    candidates.sort((a,b)=>a.cost-b.cost);
    for(const {p} of candidates){
      if(check(side,p,s))continue;
      const a=edge(side,start,p,s);if(!a.accepted)continue;
      const b=edge(side,p,target,s);if(b.accepted)return ok([start,p,target],a.intervals+b.intervals);
    }
    return fail('no_certified_route');
  }
  function certify(side,start,target,input){const s=scene(input);if(!arm.valid(start)||!arm.valid(target))throw Error('invalid_pose');return {...edge(side,start,target,s),activationAllowed:false};}
  return Object.freeze({plan,certify});
});
