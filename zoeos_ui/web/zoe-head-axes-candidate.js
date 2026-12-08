/* RC118 review-only affine three-axis head candidate. No live activation.
 * Source: RC117 measured matrix; native PR428 e0644f9 head spring. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHeadAxesCandidate=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const secondary1090Clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
 function secondary1090HeadState(){return {tilt:null,rate:0,angle:0,velocity:0};}
function secondary1090HeadAdvance(s,tilt,dt){
 if(!Number.isFinite(tilt)||!Number.isFinite(dt)||dt<0)return secondary1090HeadState();
 if(s.tilt===null||dt>.25)return {...secondary1090HeadState(),tilt};
 if(dt===0)return {...s};
 const delta=((tilt-s.tilt+180)%360+360)%360-180;
 const raw=secondary1090Clamp(delta/dt,-100,100),rate=s.rate+(raw-s.rate)*(-Math.expm1(-dt/.075));
 const target=secondary1090Clamp(-.035*rate,-2.5,2.5);let angle=s.angle,velocity=s.velocity;
 const n=Math.ceil(dt*120),h=dt/n;
 for(let i=0;i<n;i++){velocity+=(100*(target-angle)-16*velocity)*h;angle+=velocity*h;if(Math.abs(angle)>2.5){angle=secondary1090Clamp(angle,-2.5,2.5);velocity=0;}}
 return {tilt,rate,angle,velocity};
}
// Reuse the bounded roll spring independently for yaw and pitch; no additional clock.
function secondary1090HeadPoseAdvance(state,pose,dt){
 const {tilt,yaw,pitch}=pose;
 if(![tilt,yaw,pitch,dt].every(Number.isFinite)||dt<0)return secondary1090HeadState();
 return {...secondary1090HeadAdvance(state,tilt,dt),yawLag:secondary1090HeadAdvance(state.yawLag??secondary1090HeadState(),yaw,dt),pitchLag:secondary1090HeadAdvance(state.pitchLag??secondary1090HeadState(),pitch,dt)};
}

 function matrix(roll,yaw,pitch,pivotY=214){
  if(![roll,yaw,pitch,pivotY].every(Number.isFinite)||Math.abs(roll)>2||Math.abs(yaw)>12||Math.abs(pitch)>8||![214,230].includes(pivotY))throw Error('invalid_head_candidate');
  const r=roll*Math.PI/180,y=yaw*Math.PI/180,p=pitch*Math.PI/180;
  const c=Math.cos(r),s=Math.sin(r),a=c*Math.cos(y),b=s*Math.cos(y),
    u=c*Math.sin(y)*.25-s*Math.cos(p),d=s*Math.sin(y)*.25+c*Math.cos(p);
  return [a,b,u,d,350-a*350-u*pivotY,pivotY-b*350-d*pivotY];
}

 function validAxes(v){
   return Array.isArray(v)&&v.length===3&&[0,1,2].every(i=>typeof v[i]==='number'&&Number.isFinite(v[i])&&Math.abs(v[i])<=[2,12,8][i]);
 }
 function validLag(v){
   return Array.isArray(v)&&v.length===3&&[0,1,2].every(i=>typeof v[i]==='number'&&Number.isFinite(v[i])&&Math.abs(v[i])<=2.5);
 }
 function create(now){
   let last=null,state=secondary1090HeadState(),pose=[0,0,0];
   function reset(){last=null;state=secondary1090HeadState();pose=[0,0,0];}
   function step(target,enabled=true){
     const t=now();
     if(!enabled||!validAxes(target)||!Number.isFinite(t)){reset();return {axes:[0,0,0],lag:[0,0,0]};}
     if(last!==null&&(t<last||t-last>250)){reset();}
     const dt=last===null?0:(t-last)/1000;last=t;
     const k=-Math.expm1(-dt/.12);
     pose=pose.map((v,i)=>v+(target[i]-v)*k);
     state=secondary1090HeadPoseAdvance(state,{tilt:pose[0],yaw:pose[1],pitch:pose[2]},dt);
     return {axes:pose.slice(),lag:[state.angle,state.yawLag?.angle??0,state.pitchLag?.angle??0]};
   }
   return {step,reset};
 }
 function withAxes(ctx,axes,draw){
   if(!validAxes(axes)||axes.every(x=>x===0))return draw();
   ctx.save();try{ctx.transform(...matrix(...axes));return draw();}finally{ctx.restore();}
 }
 function hairMatrix(lag,weight=1){
   if(!validLag(lag))return [1,0,0,1,0,0];
   const w=Math.max(0,Math.min(1,Number.isFinite(weight)?weight:0));
   const shear=(lag[1]*.012+Math.tan(lag[0]*Math.PI/180))*w,scale=1+lag[2]*.008*w;
   // Same lower-hair attachment line as RC115, not the head pivot.
   return [1,0,shear,scale,-160*shear,160*(1-scale)];
 }
 function attach(h){
   function one(a,b){if(h.split(a).length!==2)throw Error('rc118_anchor_mismatch');h=h.replace(a,b);}
   one('let registeredHeadRoll=0;',matrix.toString()+'\n'+validAxes.toString()+'\n'+validLag.toString()+'\n'+withAxes.toString()+'\n'+hairMatrix.toString()+'\nlet registeredAxes=[0,0,0],registeredLag=[0,0,0];\nlet registeredHeadRoll=0;');
   // Candidate takes the same path for head, fringe and rear-hair roots.
   const old='withHeadRoll(ctx,registeredHeadRoll,';
   if(h.split(old).length!==3)throw Error('rc118_head_groups');
   h=h.replaceAll(old,'withAxes(ctx,registeredAxes,');
   one('if(!validHair(angle)||angle===0||!im||!im.complete||','if(!validHair(angle)||(angle===0&&registeredLag.every(x=>x===0))||!im||!im.complete||');
   one('ctx.transform(1,0,shear,1,-shear*pivot,0);','ctx.transform(1,0,shear,1,-shear*pivot,0);\n      ctx.transform(...hairMatrix(registeredLag,layer.w===228?.55:1));');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];','    registeredAxes=validAxes(msg.headAxes)?msg.headAxes.slice():[0,0,0];\n    registeredLag=validLag(msg.hairLag)?msg.hairLag.slice():[0,0,0];\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   return h;
 }
 return Object.freeze({matrix,validAxes,validLag,create,withAxes,hairMatrix,attach});
});
