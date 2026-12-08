/* RC143: independent in-plane wrist articulation with a distal forearm collar.
 * Hand artwork stays rigid; fingers are not individually articulated. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeWristCollarReview=api;})(globalThis,function(){
 'use strict';
 const limit=30*Math.PI/180,smooth=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
 const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 function valid(v){return Array.isArray(v)&&v.length===2&&v.every(a=>Number.isFinite(a)&&Math.abs(a)<=30);}
 function correction(layer,wrist,angle){
   if(!Number.isFinite(angle)||Math.abs(angle)>limit)return null;
   const L=layer?.x===223&&layer.y===364&&layer.w===44&&layer.h===149&&wrist?.x===240&&wrist.y===500;
   const R=layer?.x===433&&layer.y===362&&layer.w===46&&layer.h===152&&wrist?.x===465&&wrist.y===500;
   if(!L&&!R)return null;
   return L&&angle<0?angle*smooth(Math.abs(angle)/(3*Math.PI/180)):0;
 }
 function mesh(layer,wrist,angle){
   const delta=correction(layer,wrist,angle);if(delta===null)return null;
   const cut=wrist.y-36-layer.y;
   const xs=Array.from({length:9},(_,i)=>layer.w*i/8),ys=[cut];
   for(let y=cut+3;y<layer.h;y+=3)ys.push(y);ys.push(layer.h);
   const vertices=ys.flatMap(y=>xs.map(x=>{const dx=layer.x+x-wrist.x,dy=layer.y+y-wrist.y,a=delta*smooth((dy+36)/30);return {src:{x,y},dst:{x:dx*Math.cos(a)-dy*Math.sin(a),y:dx*Math.sin(a)+dy*Math.cos(a)}};})),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<8;i++){const a=j*9+i,b=a+1,c=a+9,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.3||det>1.8)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,delta,vertices,triangles,minDet,maxDet};
 }
 function paint(ctx,im,m,ox,oy){
   for(const ids of m.triangles){
     const [a,b,c]=ids.map(i=>m.vertices[i]),A=a.dst,B=b.dst,C=c.dst,P=a.src,Q=b.src,R=c.src,det=cross(P,Q,R);
     const xx=((B.x-A.x)*(R.y-P.y)-(C.x-A.x)*(Q.y-P.y))/det,xy=((C.x-A.x)*(Q.x-P.x)-(B.x-A.x)*(R.x-P.x))/det;
     const yx=((B.y-A.y)*(R.y-P.y)-(C.y-A.y)*(Q.y-P.y))/det,yy=((C.y-A.y)*(Q.x-P.x)-(B.y-A.y)*(R.x-P.x))/det;
     ctx.save();try{ctx.translate(ox,oy);ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);ctx.lineTo(C.x,C.y);ctx.closePath();ctx.clip();ctx.transform(xx,yx,xy,yy,A.x-xx*P.x-xy*P.y,A.y-yx*P.x-yy*P.y);ctx.drawImage(im,0,0);}finally{ctx.restore();}
   }
 }
 function draw(ctx,im,layer,elbow,wrist,elbowAngle,wristAngle,elbowApi){
   if(!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   const em=elbowApi.mesh(layer,elbow,elbowAngle),wm=mesh(layer,wrist,wristAngle);
   if(!em||!wm||em.cut>=wm.cut)return false;
   const top=em.delta===0?0:em.cut,bottom=wm.delta===0?layer.h:wm.cut;
   ctx.drawImage(im,0,top,layer.w,bottom-top,layer.x-elbow.x,layer.y-elbow.y+top,layer.w,bottom-top);
   if(em.delta!==0)paint(ctx,im,em,0,0);
   if(wm.delta!==0)paint(ctx,im,wm,wrist.x-elbow.x,wrist.y-elbow.y);
   return true;
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>14000||/<\/script/i.test(source))throw Error('invalid_wrist_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc143_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc143_anchor '+a);body=body.replace(a,b);}
   one('reviewElbowCollar=false;','reviewElbowCollar=false,reviewWristAngles=null;');
   one('   const elbowSide=idx===6?"L":idx===5?"R":null;','   const elbowSide=idx===6?"L":idx===5?"R":null;\n   if(elbowSide&&reviewWristAngles&&reviewElbowCollar&&reviewShoulderCollar&&globalThis.ZoeShoulderCollarReview.mesh(layers[elbowSide==="L"?4:3],anchors["shoulder"+elbowSide],rad(elbowSide==="L"?"sl":"sr"))&&globalThis.ZoeWristCollarReview.draw(ctx,imgs[idx],layer,original,anchors["wrist"+elbowSide],rad(elbowSide==="L"?"el":"er"),reviewWristAngles[elbowSide==="L"?0:1]*Math.PI/180,globalThis.ZoeElbowCollarReview)){ctx.restore();return;}');
   one("jointPiece(8,anchors.wristL,wristLW,shoulderLA+rad('el')); jointPiece(7,anchors.wristR,wristRW,shoulderRA+rad('er'));","const wristExtra=side=>{if(!reviewWristAngles||!reviewShoulderCollar||!reviewElbowCollar)return 0;const L=side==='L';if(!globalThis.ZoeShoulderCollarReview.mesh(layers[L?4:3],anchors['shoulder'+side],rad(L?'sl':'sr'))||!globalThis.ZoeElbowCollarReview.mesh(layers[L?6:5],anchors['elbow'+side],rad(L?'el':'er'))||!globalThis.ZoeWristCollarReview.mesh(layers[L?6:5],anchors['wrist'+side],reviewWristAngles[L?0:1]*Math.PI/180))return 0;return reviewWristAngles[L?0:1]*Math.PI/180;}; jointPiece(8,anchors.wristL,wristLW,shoulderLA+rad('el')+wristExtra('L')); jointPiece(7,anchors.wristR,wristRW,shoulderRA+rad('er')+wristExtra('R'));");
   one('    reviewElbowCollar=msg.elbowCollar===true;','    reviewElbowCollar=msg.elbowCollar===true;\n    reviewWristAngles=globalThis.ZoeWristCollarReview.valid(msg.wristAngles)?msg.wristAngles.slice():null;');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({valid,correction,mesh,draw,attach});
});
