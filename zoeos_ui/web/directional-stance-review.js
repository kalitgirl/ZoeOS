/* Offline planar contact review. Does not drive the live gait or renderer. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./knee-constraint.js'));
  else root.ZoeDirectionalStanceReview=factory(root.ZoeKneeConstraint);
})(typeof globalThis!=='undefined'?globalThis:this,function(knee){
  'use strict';
  const point=p=>p&&[p.x,p.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000);
  const smooth=t=>t*t*(3-2*t);
  function plan({hip,anchor,foot,pitch,upper=200,lower=200,bendSign}={}){
    if(!point(hip)||!point(anchor)||!point(foot?.ankle)||!point(foot?.contact)||!Number.isFinite(foot.scale)||foot.scale<=0||foot.scale>4||!Number.isFinite(pitch)||Math.abs(pitch)>20||![1,-1].includes(bendSign))throw new Error('invalid_stance_input');
    if(!knee?.solve)throw new Error('missing_knee_solver');
    const a=pitch*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
    const x=(foot.contact.x-foot.ankle.x)*foot.scale,y=(foot.contact.y-foot.ankle.y)*foot.scale;
    const offset={x:x*c-y*s,y:x*s+y*c};
    const target={x:anchor.x-offset.x,y:anchor.y-offset.y};
    const leg=knee.solve({hip,target,upper,lower,bendSign});
    if(leg.status!=='ready'||leg.clamped)return {status:'blocked',reason:'contact_unreachable',executionAuthorized:false};
    const contact={x:leg.ankle.x+offset.x,y:leg.ankle.y+offset.y};
    return {...leg,contact,pitch,contactError:Math.hypot(contact.x-anchor.x,contact.y-anchor.y),liveVerified:false,executionAuthorized:false};
  }
  function cycle({time,side,foot,origin=300,stride=140,ground=935}={}){
    if(!Number.isFinite(time)||time<0||time>100||!['L','R'].includes(side)||!Number.isFinite(origin)||!Number.isFinite(stride)||stride<=0||stride>180||!Number.isFinite(ground))throw new Error('invalid_review_cycle');
    const shift=side==='R'?.5:0,t=time+shift,step=Math.floor(t),phase=t-step,duty=.625;
    const hip={x:origin-stride*time,y:535+2*Math.cos(4*Math.PI*time)};
    const plantedX=origin-stride*(step-shift+duty/2);
    const contact=phase<duty,u=contact?phase/duty:(phase-duty)/(1-duty);
    const anchor={x:contact?plantedX:plantedX-stride*smooth(u),y:ground-(contact?0:35*Math.sin(Math.PI*u)**2)};
    // Neutral fixed-contact stance avoids pretending to simulate pressure rollover.
    const pitch=contact?0:12*Math.sin(2*Math.PI*u)*Math.sin(Math.PI*u);
    return {phase,step,contact,anchor,hip,pose:plan({hip,anchor,foot,pitch,bendSign:1})};
  }
  return Object.freeze({plan,cycle});
});
