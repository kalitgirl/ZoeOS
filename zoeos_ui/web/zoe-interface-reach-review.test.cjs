const assert=require('node:assert/strict'),arm=require('./zoe-arm-reach-review.js'),api=require('./zoe-interface-reach-review.js');
let checks=0,frames=0;
const eq=(a,b)=>{assert.equal(a,b);checks++}, ok=v=>eq(Boolean(v),true);
const start={shoulder:0,elbow:0,wrist:0},torso={x:300,y:300,w:90,h:180};
const view={x:100,y:200,w:350,h:325,sourceWidth:700,sourceHeight:650};
eq(JSON.stringify(api.mapRect(view,{x:150,y:250,w:15,h:10})),JSON.stringify({x:100,y:100,w:30,h:20}));
const fake=(id,x,y,disabled=false)=>({disabled,hidden:false,getBoundingClientRect:()=>({left:x,top:y,width:15,height:10}),getAttribute:k=>k==='data-zoe-review-target'?id:null,hasAttribute:k=>k==='data-zoe-review-target',contains:()=>false});
const a=fake('button',150,250),b=fake('disabled',170,250,true);
const canvas={width:700,height:650,getBoundingClientRect:()=>({left:100,top:200,width:350,height:325})};
const doc={querySelectorAll:()=>[a,b],defaultView:{getComputedStyle:()=>({display:'block',visibility:'visible',opacity:'1'})},elementFromPoint:x=>x<170?a:b};
let obs=api.capture(doc,canvas,10,1);
eq(obs.elements.length,2);eq(obs.elements[0].target,true);eq(obs.elements[1].target,false);
doc.elementFromPoint=()=>null;eq(api.capture(doc,canvas,11,2).elements[0].target,false);
a.hidden=true;eq(api.capture(doc,canvas,12,3).elements.length,1);
for(const side of ['L','R']){
 const rect=side==='L'?{x:100,y:570,w:30,h:20}:{x:520,y:600,w:30,h:20};
 const observe=(seq,now,elements=[{id:'button',rect,target:true}])=>({sequence:seq,observedAt:now,elements});
 const r=api.plan(side,start,'button',observe(1,0),torso,0);
 eq(r.accepted,true);eq(r.activationAllowed,false);eq(r.gaze.applied,false);
 const f=arm.forward(side,r.pose),tip=api.hand(side).tip,angle=f.angle*Math.PI/180;
 const actual=[f.wrist[0]+arm.SCALE*(tip[0]*Math.cos(angle)-tip[1]*Math.sin(angle)),f.wrist[1]+arm.SCALE*(tip[0]*Math.sin(angle)+tip[1]*Math.cos(angle))];
 ok(Math.hypot(actual[0]-r.aim[0],actual[1]-r.aim[1])<1e-6);
 ok(Math.abs(Math.hypot(...r.gaze.direction)-1)<1e-10);
 eq(api.plan(side,start,'button',observe(1,0,[{id:'button',rect,target:false}]),torso,0).reason,'target_unavailable');
 eq(api.plan(side,start,'button',observe(1,0,[{id:'button',rect,target:true},{id:'cover',rect:{x:0,y:0,w:700,h:650},target:false}]),torso,0).accepted,false);
 const session=api.create(side,start,torso);
 let t=16,seq=1,x=session.tick('button',observe(seq,t),t);eq(x.accepted,true);frames++;
 const prev=JSON.stringify(session.snapshot());
 t+=16;x=session.tick('button',observe(++seq,t,[]),t);eq(x.reason,'target_unavailable');eq(JSON.stringify(session.snapshot()),prev);
 t+=16;x=session.tick('button',observe(seq,t),t);eq(x.reason,'replayed_observation');eq(JSON.stringify(session.snapshot()),prev);
 t+=16;x=session.tick('button',observe(++seq,t-101),t);eq(x.accepted,false);eq(JSON.stringify(session.snapshot()),prev);
 let arrived=false;
 for(let i=0;i<120;i++){
  t+=16;const before=session.snapshot();x=session.tick('button',observe(++seq,t),t);
  eq(x.accepted,true);eq(x.activationAllowed,false);frames++;
  ok(Math.hypot(x.pose.shoulder-before.shoulder,x.pose.elbow-before.elbow,x.pose.wrist-before.wrist)<=.96+1e-8);
  if(x.arrived){arrived=true;break;}
 }
 ok(arrived);
}
console.log(JSON.stringify({checks,frames}));
