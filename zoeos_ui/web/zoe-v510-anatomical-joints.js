/* ZoeOS v5.10: non-destructive, source-reference joint-continuity pass.
 * Smooths abrupt circular hinge shading on the rendered canvas, without
 * changing the canonical 17 source sprites or skull/body geometry.
 */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else {root.ZoeV510AnatomicalJoints=api;api.attach(root);}
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const W=700,H=1000;
 const CONFIG=Object.freeze({
  knee:{cross:33,long:41,blur:8,strength:.92},
  elbow:{cross:18,long:27,blur:5,strength:.64},
  wrist:{cross:13,long:20,blur:4,strength:.76},
  ankle:{cross:16,long:21,blur:4,strength:.67},
  hip:{cross:22,long:24,blur:4,strength:.42},
  shoulder:{cross:19,long:21,blur:4,strength:.48},
  neck:{cross:12,long:16,blur:3,strength:.42}
 });
 const point=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
 const valid=p=>p&&['sl','sr','el','er','hl','hr','kl','kr'].every(k=>Number.isFinite(p[k])&&Math.abs(p[k])<=65);
 const skin=(r,g,b)=>r>=g+12&&g>=b+7&&r>125&&g>72&&b>52;
 function rotate(p,o,deg){
  const a=deg*Math.PI/180,c=Math.cos(a),s=Math.sin(a),dx=p.x-o.x,dy=p.y-o.y;
  return {x:o.x+dx*c-dy*s,y:o.y+dx*s+dy*c};
 }
 function direction(a,b){
  const x=b.x-a.x,y=b.y-a.y,len=Math.hypot(x,y)||1;
  return {x:x/len,y:y/len};
 }
 function composeCenters(anchor,pose,shift={x:0,y:0},legPose=null){
  if(!valid(pose)||!anchor||!point(shift))return null;
  const joints=[];
  for(const side of ['L','R']){
   const hip=anchor['hip'+side],knee=anchor['knee'+side],ankle=anchor['ankle'+side];
   const shoulder=anchor['shoulder'+side],elbow=anchor['elbow'+side],wrist=anchor['wrist'+side];
   if(![hip,knee,ankle,shoulder,elbow,wrist].every(point))return null;
   const suffix=side.toLowerCase(),ha=pose['h'+suffix],ka=pose['k'+suffix];
   const sa=pose['s'+suffix],ea=pose['e'+suffix];
   // IK can move the actual knee independently of the raw hip/knee angles.
   // Blend at the bone positions that were *rendered*, not the old FK ghosts.
   const solved=legPose?.[side];
   const useSolved=point(solved?.knee)&&point(solved?.ankle)
     &&Number.isFinite(solved?.upperAngle)&&Number.isFinite(solved?.lowerAngle);
   const kw=useSolved?solved.knee:rotate(knee,hip,ha);
   const aw=useSolved?solved.ankle:
     rotate({x:kw.x+ankle.x-knee.x,y:kw.y+ankle.y-knee.y},kw,ha+ka);
   const ew=rotate(elbow,shoulder,sa);
   const ww=rotate({x:ew.x+wrist.x-elbow.x,y:ew.y+wrist.y-elbow.y},ew,sa+ea);
   for(const [kind,center,axis] of [
     ['hip',hip,direction(hip,kw)],['knee',kw,direction(hip,aw)],
     ['ankle',aw,direction(kw,aw)],['shoulder',shoulder,direction(shoulder,ew)],
     ['elbow',ew,direction(shoulder,ww)],['wrist',ww,direction(ew,ww)]
   ]) joints.push({name:kind+side,kind,center:{x:center.x+shift.x,y:center.y+shift.y},axis});
  }
  joints.push({name:'neck',kind:'neck',center:{x:350+shift.x,y:230+shift.y},axis:{x:0,y:1}});
  return joints;
 }
 const buffers=new Map();
 function canvases(width,height){
  const k=width+'x'+height;
  if(buffers.has(k))return buffers.get(k);
  if(typeof document==='undefined')return null;
  const a=document.createElement('canvas'),b=document.createElement('canvas');
  a.width=b.width=width;a.height=b.height=height;
  const pair={source:a.getContext('2d',{willReadFrequently:true}),
              blurred:b.getContext('2d',{willReadFrequently:true})};
  buffers.set(k,pair);return pair;
 }
 function radial(x,y,j,cfg){
  const dx=x-j.center.x,dy=y-j.center.y,axis=j.axis;
  const along=(dx*axis.x+dy*axis.y)/cfg.long;
  const cross=(dx*axis.y-dy*axis.x)/cfg.cross;
  return along*along+cross*cross;
 }
 function smoothJoint(ctx,joint){
  const cfg=CONFIG[joint.kind],p=joint.center;
  if(!cfg||!point(p))return 0;
  const half=Math.ceil(Math.max(cfg.cross,cfg.long)+cfg.blur*3);
  const x0=Math.max(0,Math.floor(p.x-half)),y0=Math.max(0,Math.floor(p.y-half));
  const x1=Math.min(W,Math.ceil(p.x+half)),y1=Math.min(H,Math.ceil(p.y+half));
  const width=x1-x0,height=y1-y0;
  if(width<2||height<2)return 0;
  const original=ctx.getImageData(x0,y0,width,height);
  const pair=canvases(width,height);
  if(!pair||typeof pair.blurred.filter!=='string')return 0;
  pair.source.clearRect(0,0,width,height);
  pair.source.putImageData(original,0,0);
  pair.blurred.save();
  pair.blurred.setTransform(1,0,0,1,0,0);
  pair.blurred.clearRect(0,0,width,height);
  pair.blurred.filter='blur('+cfg.blur+'px)';
  pair.blurred.drawImage(pair.source.canvas,0,0);
  pair.blurred.restore();
  const source=original.data,soft=pair.blurred.getImageData(0,0,width,height).data;
  let count=0;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
   const idx=(y*width+x)*4;
   if(source[idx+3]<235||soft[idx+3]<220||!skin(source[idx],source[idx+1],source[idx+2]))continue;
   const r=radial(x0+x,y0+y,joint,cfg);
   if(r>=1)continue;
   const blend=cfg.strength*Math.pow(1-r,1.3);
   for(let c=0;c<3;c++)source[idx+c]=Math.round(source[idx+c]*(1-blend)+soft[idx+c]*blend);
   count++;
  }
  if(count)ctx.putImageData(original,x0,y0);
  return count;
 }
 function refine(ctx,anchors,pose,shift={x:0,y:0},legPose=null){
  if(!ctx?.canvas||ctx.canvas.width!==W||ctx.canvas.height!==H)
   return {changed:0,reason:'unexpected_canvas'};
  const joints=composeCenters(anchors,pose,shift,legPose);
  if(!joints)return {changed:0,reason:'invalid_pose'};
  let changed=0;
  for(const joint of joints)changed+=smoothJoint(ctx,joint);
  return {changed,reason:'ok',jointCount:joints.length};
 }
 function attach(win){
  if(!win||typeof win.draw!=='function'||win.__zoeAnatomicalJointAttached)return false;
  let enabled=true;
  const original=win.draw;
  win.draw=function(...args){
   const result=original.apply(this,args);
   if(!enabled)return result;
   try{
    const shift=typeof appliedRootOffset==='function'?appliedRootOffset():{x:0,y:0};
    const m=refine(ctx,anchors,vals,shift,win.ZoeV510LegRenderPose);
    win.ZoeV510AnatomicalJointMetrics=Object.freeze({
      frameChangedPixels:m.changed,jointCount:m.jointCount||0,mode:m.reason
    });
   }catch(_){
    enabled=false;win.ZoeV510AnatomicalJointMetrics=Object.freeze({mode:'disabled_due_to_error'});
   }
   return result;
  };
  win.__zoeAnatomicalJointAttached=true;
  win.ZoeV510AnatomicalJointsSetEnabled=value=>(enabled=value===true);
  return true;
 }
 return Object.freeze({composeCenters,refine,attach,valid,CONFIG});
});