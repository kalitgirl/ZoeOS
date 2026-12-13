/* RC157 review-only DOM targeting and pointing; no activation, pickup, or native bindings. DOM snapshots do not predict motion between observations. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory(require('./zoe-arm-reach-review.js'),require('./zoe-arm-clearance-review.js'),require('./zoe-five-digit-review.js'));else root.ZoeInterfaceReachReview=factory(root.ZoeArmReachReview,root.ZoeArmClearanceReview,root.ZoeFiveDigitReview);})(globalThis,function factory(arm,clearance,sk){
 'use strict';
 const finite=Number.isFinite,keys=['shoulder','elbow','wrist'],rad=Math.PI/180;
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(finite);
 const box=r=>r&&[r.x,r.y,r.w,r.h].every(finite)&&r.w>0&&r.h>0&&finite(r.x+r.w)&&finite(r.y+r.h);
 const copy=p=>Object.fromEntries(keys.map(k=>[k,p[k]]));
 const norm=(a,b)=>Math.hypot(...keys.map(k=>a[k]-b[k]));
 const center=r=>[r.x+r.w/2,r.y+r.h/2];
 function mapRect(view,r){
  if(!box(view)||!box(r)||!finite(view.sourceWidth)||!finite(view.sourceHeight)||view.sourceWidth<=0||view.sourceHeight<=0)throw Error('invalid_coordinates');
  const sx=view.sourceWidth/view.w,sy=view.sourceHeight/view.h;
  return {x:(r.x-view.x)*sx,y:(r.y-view.y)*sy,w:r.w*sx,h:r.h*sy};
 }
 // Only explicitly registered review elements; no page-wide scanning or event dispatch.
 function capture(doc,canvas,now,sequence){
  if(!finite(now)||!Number.isSafeInteger(sequence)||sequence<0)throw Error('invalid_observation');
  const rect=e=>{const r=e.getBoundingClientRect();return {x:r.left,y:r.top,w:r.width,h:r.height};};
  const view={...rect(canvas),sourceWidth:canvas.width,sourceHeight:canvas.height};
  if(!box(view)||!finite(view.sourceWidth)||!finite(view.sourceHeight)||view.sourceWidth<=0||view.sourceHeight<=0)throw Error('invalid_view');
  const nodes=Array.from(doc.querySelectorAll('[data-zoe-review-target],[data-zoe-review-obstacle]'));
  if(nodes.length>32)throw Error('too_many_elements');
  const elements=[],ids=new Set();
  for(const e of nodes){
   const id=e.getAttribute('data-zoe-review-target')||e.getAttribute('data-zoe-review-obstacle');
   if(!id||ids.has(id))throw Error('invalid_element_id');ids.add(id);
   const r=rect(e),style=doc.defaultView.getComputedStyle(e);
   if(!box(r)||style.display==='none'||style.visibility!=='visible'||Number(style.opacity)===0||e.hidden)continue;
   const m=mapRect(view,r);
   if(m.x+m.w<=0||m.y+m.h<=0||m.x>=view.sourceWidth||m.y>=view.sourceHeight)continue;
   const [x,y]=center(r),hit=doc.elementFromPoint(x,y);
   const target=e.hasAttribute('data-zoe-review-target')&&!!hit&&(hit===e||e.contains(hit))&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&m.x>=0&&m.y>=0&&m.x+m.w<=view.sourceWidth&&m.y+m.h<=view.sourceHeight;
   elements.push({id,rect:m,target});
  }
  return {observedAt:now,sequence,elements};
 }
 function attention(origin,target){
  if(!point(origin)||!point(target))throw Error('invalid_attention');
  const dx=target[0]-origin[0],dy=target[1]-origin[1],d=Math.hypot(dx,dy);
  return {direction:d?[dx/d,dy/d]:[0,0],target:target.slice(),headYawHint:Math.max(-30,Math.min(30,dx/5)),headPitchHint:Math.max(-20,Math.min(20,dy/8)),applied:false};
 }
 function hand(side){
  const pose=sk.preset('point'),chains=sk.forward(pose,side);
  return {tip:chains.index.at(-1).slice(0,2),segments:Object.values(chains).flatMap(c=>[[[0,0],c[0].slice(0,2)],...c.slice(1).map((q,i)=>[c[i].slice(0,2),q.slice(0,2)])])};
 }
 function plan(side,start,id,observation,torso,now){
  if(!arm.valid(start)||!['L','R'].includes(side)||!box(torso)||!finite(now)||!observation||!finite(observation.observedAt)||observation.observedAt>now||now-observation.observedAt>100||!Number.isSafeInteger(observation.sequence)||observation.sequence<0||!Array.isArray(observation.elements)||observation.elements.length>32)throw Error('invalid_observation');
  const ids=new Set();
  for(const e of observation.elements){if(!e||typeof e.id!=='string'||!e.id||ids.has(e.id)||!box(e.rect)||typeof e.target!=='boolean')throw Error('invalid_element');ids.add(e.id);}
  const target=observation.elements.find(e=>e.id===id&&e.target);
  const fail=reason=>({accepted:false,reason,activationAllowed:false});
  if(!target)return fail('target_unavailable');
  const h=hand(side),r=target.rect,[x,y]=center(r),scene={torso,obstacles:observation.elements.map(e=>e.rect),handRadius:12,handSegments:h.segments,object:null};
  const gaze=attention([345,180],[x,y]), candidates=[];
  // Aim outside a target edge, never through the interactive element.
  for(const aim of [[x,r.y-12],[x,r.y+r.h+12],[r.x-12,y],[r.x+r.w+12,y]]){
   for(const angle of [-90,-75,-60,-45,-30,-15,0,15,30,45,60,75,90]){
    const a=angle*rad,dx=arm.SCALE*(h.tip[0]*Math.cos(a)-h.tip[1]*Math.sin(a)),dy=arm.SCALE*(h.tip[0]*Math.sin(a)+h.tip[1]*Math.cos(a));
    const toward=[x-aim[0],y-aim[1]];
    if(dx*toward[0]+dy*toward[1]<=0)continue;
    const ik=arm.solve(side,{point:[aim[0]-dx,aim[1]-dy],angle},start);
    if(ik.accepted)candidates.push({pose:ik.pose,aim,score:norm(start,ik.pose)});
   }
  }
  candidates.sort((a,b)=>a.score-b.score);
  for(const c of candidates){
   const route=clearance.plan(side,start,c.pose,scene);
   if(route.accepted)return {accepted:true,pose:c.pose,aim:c.aim,waypoints:route.waypoints,gaze,sequence:observation.sequence,activationAllowed:false};
  }
  return {...fail('no_clear_pointing_route'),gaze};
 }
 function create(side,start,torso){
  if(!arm.valid(start)||!['L','R'].includes(side)||!box(torso))throw Error('invalid_session');
  torso={...torso};let pose=copy(start),lastSequence=-1,lastNow=null,lastObserved=-Infinity;
  function tick(id,observation,now){
   const fail=reason=>({accepted:false,reason,pose:copy(pose),activationAllowed:false});
   if(!finite(now)||(lastNow!==null&&now<=lastNow))return fail('invalid_clock');
   const dt=lastNow===null?.016:Math.min((now-lastNow)/1000,.05);lastNow=now;
   if(!observation||!Number.isSafeInteger(observation.sequence)||observation.sequence<=lastSequence||observation.observedAt<lastObserved)return fail('replayed_observation');
   let result;try{result=plan(side,pose,id,observation,torso,now);}catch(e){return fail(e.message);}
   lastSequence=observation.sequence;lastObserved=observation.observedAt;
   if(!result.accepted)return {...result,pose:copy(pose)};
   const next=result.waypoints.find(p=>norm(p,pose)>1e-8);
   if(!next)return {...result,pose:copy(pose),arrived:true};
   const q=arm.mix(pose,next,Math.min(1,60*dt/norm(pose,next)));
   pose=copy(q);return {...result,pose:copy(pose),arrived:norm(pose,result.pose)<1e-8};
  }
  return Object.freeze({tick,snapshot:()=>copy(pose)});
 }
 return Object.freeze({mapRect,capture,attention,hand,plan,create});
});
