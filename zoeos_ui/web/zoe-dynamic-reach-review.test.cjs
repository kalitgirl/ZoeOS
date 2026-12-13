const assert=require('node:assert/strict');
const arm=require('./zoe-arm-reach-review.js'), api=require('./zoe-dynamic-reach-review.js');
const sk=require('./zoe-five-digit-review.js'),author=require('./zoe-digit-authoring-review.js'),occ=require('./zoe-digit-occlusion-review.js'),contact=require('./zoe-digit-contact-review.js'),sweep=require('./zoe-digit-sweep-review.js'),grasp=require('./zoe-object-grasp-review.js'),carry=require('./zoe-object-carry-review.js');
const pose=(shoulder=0,elbow=0,wrist=0)=>({shoulder,elbow,wrist}), torso={x:300,y:300,w:90,h:180};
const sample=(sequence,now,obstacles=[])=>({sequence,observedAt:now,validUntil:now+50,torso,obstacles});
const obstacle=(id,from,to=from,padding=0)=>({id,from,to,padding});
const rect=(x,y)=>({x,y,w:4,h:4});
let checks=0,frames=0;
const eq=(a,b)=>{assert.equal(a,b);checks++};
const ok=v=>eq(Boolean(v),true);
for(const side of ['L','R']){
 const c=carry.create(sk,author,occ,contact,sweep,grasp,side), sign=side==='L'?1:-1;
 eq(c.attach(grasp.fixture('small',side)).accepted,true);
 const initial=pose(),target=pose(10*sign,10*sign,0), session=api.create(c,sk,side,initial);
 session.setTarget(target);
 let now=0,seq=0;
 const tick=(obstacles=[])=>{now+=16;return session.tick(now,sample(++seq,now,obstacles))};
 let r=tick();eq(r.accepted,true);eq(r.moved,true);frames++;
 const before=JSON.stringify(c.snapshot()),beforePose=JSON.stringify(session.snapshot().pose);
 const w=arm.forward(side,session.snapshot().pose).wrist;
 // Endpoint rectangles are clear of the wrist, but their swept envelope crosses it.
 r=tick([obstacle('moving',rect(w[0]-200,w[1]-2),rect(w[0]+200,w[1]-2))]);
 eq(r.accepted,false);ok(r.reason.startsWith('current_clearance_unverified:'));
 eq(JSON.stringify(c.snapshot()),before);eq(JSON.stringify(session.snapshot().pose),beforePose);
 r=tick();eq(r.accepted,true);frames++;
 session.pause();const paused=JSON.stringify(c.snapshot());r=tick();
 eq(r.reason,'paused');eq(JSON.stringify(c.snapshot()),paused);eq(c.snapshot().phase,'attached');
 session.resume();r=tick();eq(r.accepted,true);frames++;
 const stable=JSON.stringify(c.snapshot());
 now+=16;r=session.tick(now,sample(seq,now));eq(r.reason,'replayed_forecast');eq(JSON.stringify(c.snapshot()),stable);
 now+=16;r=session.tick(now,{...sample(++seq,now),validUntil:now+1});eq(r.reason,'invalid_or_stale_forecast');eq(JSON.stringify(c.snapshot()),stable);
 now+=16;r=session.tick(now,{...sample(++seq,now),observedAt:now-101});eq(r.reason,'invalid_or_stale_forecast');
 now+=200;r=session.tick(now,sample(++seq,now));eq(r.reason,'clock_gap');eq(JSON.stringify(c.snapshot()),stable);
 let reached=false;
 for(let i=0;i<300;i++){
   const p=session.snapshot().pose;
   r=tick();eq(r.accepted,true);
   if(r.moved){frames++;const q=r.state.pose;ok(Math.hypot(q.shoulder-p.shoulder,q.elbow-p.elbow,q.wrist-p.wrist)<=api.MAX_SPEED*.016+1e-8);}
   eq(c.snapshot().phase,'attached');
   if(r.state.status==='arrived'){reached=true;break;}
 }
 ok(reached);eq(JSON.stringify(session.snapshot().pose),JSON.stringify(target));
 eq(session.snapshot().activationAllowed,false);
 // External controller mutation invalidates the planned arm pose.
 eq(c.carry(arm.frame(side,initial)).accepted,true);
 r=tick();eq(r.reason,'attachment_or_frame_mismatch');
}
const b=api.forecast(sample(1,0,[obstacle('a',rect(0,0),rect(20,10),2)]),0).obstacles[0];
eq(JSON.stringify(b),JSON.stringify({x:-2,y:-2,w:28,h:18}));
assert.throws(()=>api.forecast(sample(1,0,[obstacle('a',rect(0,0)),obstacle('a',rect(2,2))]),0),/invalid_obstacle_forecast/);checks++;
console.log(JSON.stringify({checks,frames}));
