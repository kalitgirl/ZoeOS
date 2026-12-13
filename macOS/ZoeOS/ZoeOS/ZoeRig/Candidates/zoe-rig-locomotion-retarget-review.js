/* RC162: source-calibrated retargeting diagnostics for the canonical v12.93 package. Review-only: no live pose or art writes. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeRigLocomotionRetargetReview=factory();})(globalThis,function factory(){
 'use strict';
 const sides=['L','R'],finite=Number.isFinite,rad=Math.PI/180;
 const point=p=>Array.isArray(p)&&p.length===2&&p.every(finite);
 const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]),sub=(a,b)=>[a[0]-b[0],a[1]-b[1]],add=(a,b)=>[a[0]+b[0],a[1]+b[1]];
 const scale=200/87, rotate=(v,a)=>[v[0]*Math.cos(a)-v[1]*Math.sin(a),v[0]*Math.sin(a)+v[1]*Math.cos(a)];
 const source={L:{hip:[300,490],knee:[300,690],ankle:[300,890],shoulder:[265,260],elbow:[250,390],wrist:[240,500]},R:{hip:[400,490],knee:[400,690],ankle:[400,890],shoulder:[425,260],elbow:[457,390],wrist:[465,500]}};
 const proxyHip={L:[319,445],R:[371,445]};
 const baseline=Object.freeze({version:'12.93.00',protocol:1,blob:'2bcb229277dc96d82e0f1dff5595330a165abc40',sourceSize:[700,1000],sceneSize:[700,600],reviewCommit:'c177e06ba98b9c72ceb6c1bc0abdd7efe33c28d3'});
 function leg(side,local){
  if(!sides.includes(side)||!point(local))throw Error('invalid_target');
  const hip=source[side].hip,d=dist(hip,local);
  if(d<=.001||d>=400-.001)throw Error('outside_source_reach');
  const v=sub(local,hip),bend=-Math.acos(Math.max(-1,Math.min(1,(d*d-80000)/80000))),angle=Math.atan2(v[1],v[0])-Math.atan2(200*Math.sin(bend),200+200*Math.cos(bend))-Math.PI/2;
  const h=Math.atan2(Math.sin(angle),Math.cos(angle))/rad,k=bend/rad;
  if(h< -90||h>90||k< -120||k>0)throw Error('source_joint_limits');
  const knee=add(hip,rotate([0,200],h*rad)),ankle=add(knee,rotate([0,200],(h+k)*rad));
  if(dist(ankle,local)>1e-7)throw Error('source_reconstruction_error');
  return {hip:hip.slice(),knee,ankle,hipAngle:h,kneeAngle:k,error:dist(ankle,local)};
 }
 function retarget(frame,side){
  if(!frame||!sides.includes(side)||!frame.root||![frame.root.x,frame.root.y].every(finite)||Math.abs(frame.root.x)>100||Math.abs(frame.root.y)>5||!frame.anatomy||!frame.body?.attention)throw Error('invalid_review_frame');
  const a=frame.anatomy,att=frame.body.attention,p=a.pelvis;
  if(!p||![p.x,p.y].every(finite)||Math.abs(p.x-frame.root.x)>5+1e-8||Math.abs(p.y-frame.root.y)>2+1e-8)throw Error('invalid_pelvis');
  const translation=[p.x*scale,p.y*scale],legs={},jointAngles={};
  for(const s of sides){
   const q=a.legs?.[s],f=a.feet?.[s];
   if(!q||![q.hip,q.knee,q.ankle].every(point)||typeof q.stance!=='boolean'||!f||typeof f.stance!=='boolean'||q.stance!==f.stance||![f.pitch,f.toeCurl].every(finite)||Math.abs(f.pitch)>12||f.toeCurl<0||f.toeCurl>8||q.stance&&(Math.abs(f.pitch)>1e-8||Math.abs(f.toeCurl)>1e-8||Math.abs(q.ankle[1]-610)>1e-8)||dist(q.hip,add(proxyHip[s],[p.x,p.y]))>1e-7||Math.abs(dist(q.hip,q.knee)-87)>1e-7||Math.abs(dist(q.knee,q.ankle)-87)>1e-7)throw Error('invalid_proxy_leg');
   const delta=sub(q.ankle,q.hip),local=add(source[s].hip,delta.map(x=>x*scale)),r=leg(s,local);
   const world=add(r.ankle,translation);
   legs[s]={...r,worldAnkle:world,stance:q.stance,footPitchHint:f.pitch,toeCurlHint:f.toeCurl};
   jointAngles[s==='L'?'hl':'hr']=r.hipAngle;jointAngles[s==='L'?'kl':'kr']=r.kneeAngle;
  }
  const arm=att.arm;
  if(!arm||!['shoulder','elbow','wrist'].every(k=>finite(arm[k])&&Math.abs(arm[k])<=30))throw Error('invalid_proxy_arm');
  const g=source[side],elbow=add(g.shoulder,rotate(sub(g.elbow,g.shoulder),arm.shoulder*rad)),wrist=add(elbow,rotate(sub(g.wrist,g.elbow),(arm.shoulder+arm.elbow)*rad));
  const key=side==='L'?'l':'r';jointAngles['s'+key]=arm.shoulder;jointAngles['e'+key]=arm.elbow;
  return {schema:1,baseline:baseline.version,sourceTranslation:translation,legs,jointAngles,arm:{side,elbow,wrist,rollHint:arm.wrist},unbound:['rootSceneMapping','pelvisMesh','wardrobe','face','hair','ankleToe','wrist','timedVisemes'],activationAllowed:false};
 }
 // Inspect existing rig APIs only; do not acquire engine ownership, set sliders or dispatch commands.
 function inspect(api){
  const missing=[],issues=[];
  for(const name of ['ZoeCharacterEngine','ZoeArmAnatomy','ZoeLegGeometry','ZoeKneeAnatomy','ZoeSecondaryMotion'])if(typeof api?.[name]?.status!=='function'&&name!=='ZoeArmAnatomy'||name==='ZoeArmAnatomy'&&typeof api?.[name]?.geometry!=='function')missing.push(name);
  let status=null;
  try{
   status=api?.ZoeCharacterEngine?.status?.();
   if(status?.version!==baseline.version||status?.protocol!==1)issues.push('version_or_protocol');
   for(const s of sides){
    const g=api?.ZoeArmAnatomy?.geometry?.(s),expected=source[s],arr=v=>v&&[v.x,v.y];
    if(!g||!point(arr(g.root))||!point(arr(g.upper))||!point(arr(g.lower))||dist(arr(g.root),expected.shoulder)>1e-7||dist(arr(g.upper),sub(expected.elbow,expected.shoulder))>1e-7||dist(arr(g.lower),sub(expected.wrist,expected.elbow))>1e-7)issues.push('arm_calibration_'+s);
   }
   const l=api?.ZoeLegGeometry?.status?.();
   for(const s of sides){const q=l?.legs?.[s],hip=q?.hip&&[q.hip.x,q.hip.y];if(!point(hip)||dist(hip,source[s].hip)>1e-7)issues.push('hip_calibration_'+s);}
  }catch(e){issues.push('read_failed');}
  return {baseline:baseline.version,missing,issues,readCompatible:missing.length===0&&issues.length===0,active:status?.active===true,legRestAnchorsLiveVerified:false,activationAllowed:false};
 }
 return Object.freeze({baseline:()=>JSON.parse(JSON.stringify(baseline)),calibration:()=>JSON.parse(JSON.stringify(source)),retarget,inspect,leg});
});
