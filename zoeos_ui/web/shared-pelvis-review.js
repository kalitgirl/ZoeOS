/* Offline shared pelvis and two-leg stance review; no live execution. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./directional-stance-review.js'));
  else root.ZoeSharedPelvisReview=factory(root.ZoeDirectionalStanceReview);
})(typeof globalThis!=='undefined'?globalThis:this,function(stance){
  'use strict';
  const feet=Object.freeze({
    L:Object.freeze({ankle:Object.freeze({x:105,y:26}),contact:Object.freeze({x:46,y:108}),scale:.5}),
    R:Object.freeze({ankle:Object.freeze({x:90,y:25}),contact:Object.freeze({x:51,y:99}),scale:.48})
  });
  const smooth=u=>u*u*(3-2*u);
  function frame(time,{origin=650,stride=120,ground=935}={}){
    if(!Number.isFinite(time)||time<0||time>10||!Number.isFinite(origin)||!Number.isFinite(stride)||stride<=0||stride>160||!Number.isFinite(ground))throw Error('invalid_pelvis_review');
    const pelvis={x:origin-stride*time,y:535+2*Math.cos(4*Math.PI*time),tilt:3*Math.sin(2*Math.PI*time)};
    const legs={};
    for(const side of ['L','R']){
      const sign=side==='L'?-1:1,shift=side==='R'?.5:0,t=time+shift,step=Math.floor(t),phase=t-step,duty=.625;
      const hip={x:pelvis.x+sign*18,y:pelvis.y+sign*pelvis.tilt};
      const plantedX=origin+sign*18-stride*(step-shift+duty/2);
      const contact=phase<duty,u=contact?phase/duty:(phase-duty)/(1-duty);
      const lift=contact?0:35*Math.sin(Math.PI*u)**2;
      const anchor={x:contact?plantedX:plantedX-stride*smooth(u),y:ground-lift};
      const pitch=contact?0:12*Math.sin(2*Math.PI*u)*Math.sin(Math.PI*u)**2;
      const pose=stance.plan({hip,anchor,foot:feet[side],pitch,bendSign:1});
      legs[side]={step,phase,contact,anchor,hip,pose};
    }
    return {pelvis,legs,ground,liveVerified:false,executionAuthorized:false};
  }
  return Object.freeze({frame,feet});
});
