/* Shared planar pelvis height feasibility for both fixed-contact leg targets. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./directional-stance-review.js'));
  else root.ZoeDirectionalPelvisReview=factory(root.ZoeDirectionalStanceReview);
})(typeof globalThis!=='undefined'?globalThis:this,function(stance){
  'use strict';
  const point=p=>p&&[p.x,p.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000);
  function plan({pelvis,legs,maxShift=30}={}){
    if(!point(pelvis)||!Array.isArray(legs)||legs.length!==2||!Number.isFinite(maxShift)||maxShift<0||maxShift>100)throw new Error('invalid_pelvis_input');
    let lo=pelvis.y-maxShift,hi=pelvis.y+maxShift;
    for(const l of legs){
      if(!l||!point(l.offset)||!point(l.anchor)||!point(l.foot?.ankle)||!point(l.foot?.contact)||!Number.isFinite(l.foot.scale)||l.foot.scale<=0||l.foot.scale>4||!Number.isFinite(l.pitch)||Math.abs(l.pitch)>20||![1,-1].includes(l.bendSign)||![l.upper,l.lower].every(v=>Number.isFinite(v)&&v>0&&v<=4096))throw new Error('invalid_leg_input');
      const a=l.pitch*Math.PI/180,c=Math.cos(a),s=Math.sin(a),x=(l.foot.contact.x-l.foot.ankle.x)*l.foot.scale,y=(l.foot.contact.y-l.foot.ankle.y)*l.foot.scale;
      const tx=l.anchor.x-(x*c-y*s),ty=l.anchor.y-(x*s+y*c);
      const dx=tx-pelvis.x-l.offset.x,top=l.upper+l.lower-.001;
      const bottom=Math.sqrt(l.upper*l.upper+l.lower*l.lower-l.upper*l.lower)+.001;
      if(Math.abs(dx)>=top||bottom>=top)return {status:'blocked',reason:'no_shared_height',executionAuthorized:false};
      const centre=ty-l.offset.y;
      lo=Math.max(lo,centre-Math.sqrt(top*top-dx*dx));
      hi=Math.min(hi,centre-Math.max(.001,Math.sqrt(Math.max(0,bottom*bottom-dx*dx))));
    }
    if(lo>hi)return {status:'blocked',reason:'no_shared_height',executionAuthorized:false};
    const y=Math.max(lo,Math.min(hi,pelvis.y)),p={x:pelvis.x,y};
    const poses=legs.map(l=>stance.plan({...l,hip:{x:p.x+l.offset.x,y:p.y+l.offset.y}}));
    if(poses.some(r=>r.status!=='ready'))return {status:'blocked',reason:'contact_unreachable',executionAuthorized:false};
    return {status:'ready',pelvis:p,heightCorrection:y-pelvis.y,legs:poses,feasibleHeight:[lo,hi],executionAuthorized:false,rendererVerified:false};
  }
  return Object.freeze({plan});
});
