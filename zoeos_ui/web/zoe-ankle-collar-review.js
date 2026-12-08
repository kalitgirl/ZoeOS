/* RC137: local ankle collar skinning for the opt-in rollover review.
 * Uses the existing calf artwork; the foot and calibrated sole stay untouched. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeAnkleCollarReview=api;})(globalThis,function(){
 'use strict';
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),smooth=t=>{t=clamp(t,0,1);return t*t*(3-2*t);};
 const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 function deform(x,y,delta){
   const angle=clamp(delta,-.85,.85)*smooth((y+64)/56);
   return {x:x*Math.cos(angle)-y*Math.sin(angle),y:x*Math.sin(angle)+y*Math.cos(angle)};
 }
 function mesh(layer,ankle,delta){
   if(!Number.isFinite(delta)||Math.abs(delta)>.85||![layer?.x,layer?.y,layer?.w,layer?.h,ankle?.x,ankle?.y].every(Number.isFinite))return null;
   const cut=ankle.y-64-layer.y;
   if(cut<=0||cut>=layer.h)return null;
   const xs=Array.from({length:9},(_,i)=>layer.w*i/8),ys=[cut];
   for(let y=cut+4;y<layer.h;y+=4)ys.push(y);
   ys.push(layer.h);
   const vertices=ys.flatMap(y=>xs.map(x=>({src:{x,y},dst:deform(layer.x+x-ankle.x,layer.y+y-ankle.y,delta)}))),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<8;i++){
     const a=j*9+i,b=a+1,c=a+9,d=c+1;triangles.push([a,b,d],[a,d,c]);
   }
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.15||det>2.5)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,vertices,triangles,minDet,maxDet};
 }
 // RC138: continuous artwork-specific influence, fitted to RC137 alpha
 // overlap sweep. Keep the legacy mesh API and fall back on unknown geometry.
 const profiles={L:[[0,0],[15,0],[25,.35],[35,.60],[44,.625]],R:[[0,0],[20,0],[30,.25],[40,.40],[44,.50]]};
 function adaptiveDelta(layer,ankle,delta){
   const side=layer?.x===270&&layer.y===664&&layer.w===62&&layer.h===244&&ankle?.x===300&&ankle.y===890?'L':
      layer?.x===369&&layer.y===666&&layer.w===62&&layer.h===242&&ankle?.x===400&&ankle.y===890?'R':null;
   if(!side||!Number.isFinite(delta)||delta>=0||Math.abs(delta)>.85)return delta;
   const deg=-delta*180/Math.PI,knots=profiles[side];
   for(let i=1;i<knots.length;i++){
     const [a,u]=knots[i-1],[b,v]=knots[i];
     if(deg<=b)return delta*(u+(v-u)*smooth((deg-a)/(b-a)));
   }
   return delta*knots[knots.length-1][1];
 }
 function draw(ctx,im,layer,knee,ankle,delta,adaptive=false){
   if(!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   const effective=adaptive===true?adaptiveDelta(layer,ankle,delta):delta;
   const m=mesh(layer,ankle,effective);if(!m)return false;
   // Preserve proximal calf artwork exactly. The distal mesh uses the same
   // ankle pivot as the foot, expressed in the calf's local coordinates.
   ctx.drawImage(im,0,0,layer.w,m.cut,layer.x-knee.x,layer.y-knee.y,layer.w,m.cut);
   const ox=ankle.x-knee.x,oy=ankle.y-knee.y;
   for(const ids of m.triangles){
     const [a,b,c]=ids.map(i=>m.vertices[i]),A=a.dst,B=b.dst,C=c.dst,P=a.src,Q=b.src,R=c.src,det=cross(P,Q,R);
     const xx=((B.x-A.x)*(R.y-P.y)-(C.x-A.x)*(Q.y-P.y))/det,xy=((C.x-A.x)*(Q.x-P.x)-(B.x-A.x)*(R.x-P.x))/det;
     const yx=((B.y-A.y)*(R.y-P.y)-(C.y-A.y)*(Q.y-P.y))/det,yy=((C.y-A.y)*(Q.x-P.x)-(B.y-A.y)*(R.x-P.x))/det;
     ctx.save();try{ctx.translate(ox,oy);ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);ctx.lineTo(C.x,C.y);ctx.closePath();ctx.clip();ctx.transform(xx,yx,xy,yy,A.x-xx*P.x-xy*P.y,A.y-yx*P.x-yy*P.y);ctx.drawImage(im,0,0);}finally{ctx.restore();}
   }
   return true;
 }
 // RC139: distal thigh collar, fitted separately to each painted knee.
 // The ankle collar already keeps the proximal calf rigid. Preserve that
 // reference and never rotate the calibrated knee or translate the leg.
 function kneeDelta(layer,knee,delta){
   if(!Number.isFinite(delta)||delta<0||delta>26*Math.PI/180)return null;
   if(layer?.x===254&&layer.y===469&&layer.w===92&&layer.h===237&&knee?.x===300&&knee.y===690)return delta*smooth(delta/(4*Math.PI/180));
   if(layer?.x===355&&layer.y===469&&layer.w===88&&layer.h===237&&knee?.x===400&&knee.y===690)return 0;
   return null;
 }
 function drawKnee(ctx,im,layer,hip,knee,delta){
   const effective=kneeDelta(layer,knee,delta);
   if(effective===null||!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   if(effective===0){ctx.drawImage(im,layer.x-hip.x,layer.y-hip.y);return true;}
   return draw(ctx,im,layer,hip,knee,effective,false);
 }
 // RC140: source-calibrated proximal thigh deformation, independent of
 // the distal knee collar. The fixed pelvis and both joint pivots are retained.
 function hipDelta(layer,hip,angle){
   if(!Number.isFinite(angle)||Math.abs(angle)>13*Math.PI/180)return null;
   const left=layer?.x===254&&layer.y===469&&layer.w===92&&layer.h===237&&hip?.x===300&&hip.y===490;
   const right=layer?.x===355&&layer.y===469&&layer.w===88&&layer.h===237&&hip?.x===400&&hip.y===490;
   if(!left&&!right)return null;
   return (left&&angle>0||right&&angle<0)?-angle*smooth(Math.abs(angle)/(2*Math.PI/180)):0;
 }
 function hipMesh(layer,hip,angle){
   const delta=hipDelta(layer,hip,angle);if(delta===null)return null;
   const cut=hip.y+64-layer.y;if(cut<=0||cut>=layer.h)return null;
   const xs=Array.from({length:9},(_,i)=>layer.w*i/8),ys=[0];
   for(let y=4;y<cut;y+=4)ys.push(y);ys.push(cut);
   const vertices=ys.flatMap(y=>xs.map(x=>{
     const dx=layer.x+x-hip.x,dy=layer.y+y-hip.y,a=delta*smooth((64-dy)/56);
     return {src:{x,y},dst:{x:dx*Math.cos(a)-dy*Math.sin(a),y:dx*Math.sin(a)+dy*Math.cos(a)}};
   })),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<8;i++){const a=j*9+i,b=a+1,c=a+9,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.3||det>1.8)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,vertices,triangles,minDet,maxDet,delta};
 }
 function drawHipKnee(ctx,im,layer,hip,knee,hipAngle,kneeAngle){
   if(!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   const hm=hipMesh(layer,hip,hipAngle),kd=kneeDelta(layer,knee,kneeAngle);
   if(!hm||kd===null)return false;
   const km=mesh(layer,knee,kd);if(!km||hm.cut>=km.cut)return false;
   // Two disjoint mesh collars, with a single unchanged middle strip.
   function paint(m,ox,oy){
     for(const ids of m.triangles){
       const [a,b,c]=ids.map(i=>m.vertices[i]),A=a.dst,B=b.dst,C=c.dst,P=a.src,Q=b.src,R=c.src,det=cross(P,Q,R);
       const xx=((B.x-A.x)*(R.y-P.y)-(C.x-A.x)*(Q.y-P.y))/det,xy=((C.x-A.x)*(Q.x-P.x)-(B.x-A.x)*(R.x-P.x))/det;
       const yx=((B.y-A.y)*(R.y-P.y)-(C.y-A.y)*(Q.y-P.y))/det,yy=((C.y-A.y)*(Q.x-P.x)-(B.y-A.y)*(R.x-P.x))/det;
       ctx.save();try{ctx.translate(ox,oy);ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);ctx.lineTo(C.x,C.y);ctx.closePath();ctx.clip();ctx.transform(xx,yx,xy,yy,A.x-xx*P.x-xy*P.y,A.y-yx*P.x-yy*P.y);ctx.drawImage(im,0,0);}finally{ctx.restore();}
     }
   }
   const top=hm.delta===0?0:hm.cut,bottom=kd===0?layer.h:km.cut;
   ctx.drawImage(im,0,top,layer.w,bottom-top,layer.x-hip.x,layer.y-hip.y+top,layer.w,bottom-top);
   if(hm.delta!==0)paint(hm,0,0);
   if(kd!==0)paint(km,knee.x-hip.x,knee.y-hip.y);
   return true;
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>20000||/<\/script/i.test(source))throw Error('invalid_ankle_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc137_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc137_anchor '+a);body=body.replace(a,b);}
   one('let currentWalkFootState=null,reviewGround=null;','let currentWalkFootState=null,reviewGround=null,reviewAnkleCollar=false,reviewAnkleAdaptive=false,reviewKneeCollar=false,reviewHipCollar=false;');
   one('   if(!drawTexturedLimb(idx,layer.x-original.x,layer.y-original.y))','   const side=idx===12?"L":idx===11?"R":null;\n   if(side&&reviewAnkleCollar&&reviewGround?.angles&&globalThis.ZoeAnkleCollarReview.draw(ctx,imgs[idx],layer,original,anchors["ankle"+side],reviewGround.angles[side]-angle,reviewAnkleAdaptive)){ctx.restore();return;}\n   if(!drawTexturedLimb(idx,layer.x-original.x,layer.y-original.y))');
   one('if(!drawTexturedLimb(idx,l.x-px,l.y-py))ctx.drawImage(imgs[idx],l.x-px,l.y-py);','const side=idx===10?"L":idx===9?"R":null;if(!(side&&reviewKneeCollar&&reviewAnkleCollar&&reviewGround?.angles&&(reviewHipCollar&&globalThis.ZoeAnkleCollarReview.drawHipKnee(ctx,imgs[idx],l,anchors["hip"+side],anchors["knee"+side],angle,rad(side==="L"?"kl":"kr"))||globalThis.ZoeAnkleCollarReview.drawKnee(ctx,imgs[idx],l,anchors["hip"+side],anchors["knee"+side],rad(side==="L"?"kl":"kr"))))&&!drawTexturedLimb(idx,l.x-px,l.y-py))ctx.drawImage(imgs[idx],l.x-px,l.y-py);');
   one('    reviewGround=null;','    reviewAnkleCollar=msg.ankleCollar===true;\n    reviewAnkleAdaptive=msg.ankleAdaptive===true;\n    reviewKneeCollar=msg.kneeCollar===true;\n    reviewHipCollar=msg.hipCollar===true;\n    reviewGround=null;');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({deform,mesh,draw,attach,cross,adaptiveDelta,kneeDelta,drawKnee,hipDelta,hipMesh,drawHipKnee});
});
