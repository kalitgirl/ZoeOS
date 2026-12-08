/* RC144: experimental thumb and grouped-finger texture deformation.
 * Fused fingers are not independently articulated. Preserve wrist and artwork. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeHandDigitReview=api;})(globalThis,function(){
 'use strict';
 const smooth=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
 const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 function valid(v){return Array.isArray(v)&&v.length===4&&v.every((a,i)=>Number.isFinite(a)&&Math.abs(a)<=(i%2?4:3));}
 function registration(l,w){
   if(l?.x===218&&l.y===497&&l.w===44&&l.h===88&&w?.x===240&&w.y===500)return {thumb:{x:32,y:34},fingers:{x:17,y:36},split:28,sign:1,end:59};
   if(l?.x===444&&l.y===497&&l.w===39&&l.h===86&&w?.x===465&&w.y===500)return {thumb:{x:9,y:36},fingers:{x:25,y:38},split:13,sign:-1,end:63};
   return null;
 }
 function weights(r,x,y){return {thumb:smooth((r.sign*(x-r.split)+7)/14)*(1-smooth((y-r.end)/9)),active:smooth((y-22)/22)};}
 function deform(r,x,y,thumb,fingers){
   const {thumb:t,active:a}=weights(r,x,y);
   function move(p,deg){const dx=x-p.x,dy=y-p.y,q=deg*Math.PI/180,c=Math.cos(q),s=Math.sin(q);return {x:p.x+dx*c-dy*s-x,y:p.y+dx*s+dy*c-y};}
   const u=move(r.thumb,thumb),v=move(r.fingers,fingers);
   return {x:x+a*(t*u.x+(1-t)*v.x),y:y+a*(t*u.y+(1-t)*v.y)};
 }
 function mesh(l,w,t,f){
   const r=registration(l,w);if(!r||!valid([t,f,0,0]))return null;
   const cut=22,xs=Array.from({length:Math.ceil(l.w/3)+1},(_,i)=>Math.min(i*3,l.w)),ys=[cut];
   for(let y=cut+3;y<l.h;y+=3)ys.push(y);ys.push(l.h);
   const n=xs.length,vertices=ys.flatMap(y=>xs.map(x=>({src:{x,y},dst:deform(r,x,y,t,f)}))),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<n-1;i++){const a=j*n+i,b=a+1,c=a+n,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.25||det>2.1)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,xs,ys,vertices,triangles,minDet,maxDet};
 }
 function draw(ctx,im,l,w,t,f){
   if(!im?.complete||im.naturalWidth!==l.w||im.naturalHeight!==l.h)return false;
   const m=mesh(l,w,t,f);if(!m)return false;
   const ox=l.x-w.x,oy=l.y-w.y;
   if(t===0&&f===0){ctx.drawImage(im,ox,oy);return true;}
   ctx.drawImage(im,0,0,l.w,m.cut,ox,oy,l.w,m.cut);
   for(const ids of m.triangles){
     const [a,b,c]=ids.map(i=>m.vertices[i]),A=a.dst,B=b.dst,C=c.dst,P=a.src,Q=b.src,R=c.src,det=cross(P,Q,R);
     const xx=((B.x-A.x)*(R.y-P.y)-(C.x-A.x)*(Q.y-P.y))/det,xy=((C.x-A.x)*(Q.x-P.x)-(B.x-A.x)*(R.x-P.x))/det;
     const yx=((B.y-A.y)*(R.y-P.y)-(C.y-A.y)*(Q.y-P.y))/det,yy=((C.y-A.y)*(Q.x-P.x)-(B.y-A.y)*(R.x-P.x))/det;
     ctx.save();try{ctx.translate(ox,oy);ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);ctx.lineTo(C.x,C.y);ctx.closePath();ctx.clip();ctx.transform(xx,yx,xy,yy,A.x-xx*P.x-xy*P.y,A.y-yx*P.x-yy*P.y);ctx.drawImage(im,0,0);}finally{ctx.restore();}
   }
   return true;
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>14000||/<\/script/i.test(source))throw Error('invalid_digit_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc144_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc144_anchor '+a);body=body.replace(a,b);}
   one('reviewWristAngles=null;','reviewWristAngles=null,reviewDigitAngles=null;');
   one('   const elbowSide=idx===6?"L":idx===5?"R":null;','   const handSide=idx===8?"L":idx===7?"R":null;\n   if(handSide&&reviewDigitAngles&&reviewWristAngles&&reviewShoulderCollar&&reviewElbowCollar){const k=handSide==="L"?0:2;if(globalThis.ZoeHandDigitReview.draw(ctx,imgs[idx],layer,original,reviewDigitAngles[k],reviewDigitAngles[k+1])){ctx.restore();return;}}\n   const elbowSide=idx===6?"L":idx===5?"R":null;');
   one('    reviewWristAngles=globalThis.ZoeWristCollarReview.valid(msg.wristAngles)?msg.wristAngles.slice():null;','    reviewWristAngles=globalThis.ZoeWristCollarReview.valid(msg.wristAngles)?msg.wristAngles.slice():null;\n    reviewDigitAngles=globalThis.ZoeHandDigitReview.valid(msg.digitAngles)?msg.digitAngles.slice():null;');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({valid,registration,weights,deform,mesh,draw,attach});
});
