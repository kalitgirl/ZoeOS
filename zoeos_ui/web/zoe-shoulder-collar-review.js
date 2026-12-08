/* RC141: independent source-textured shoulder collars. Review only.
 * No shoulder anchor translation, torso changes or distal arm deformation. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeShoulderCollarReview=api;})(globalThis,function(){
 'use strict';
 const smooth=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
 const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 function correction(layer,shoulder,angle){
   if(!Number.isFinite(angle)||Math.abs(angle)>30*Math.PI/180)return null;
   const L=layer?.x===229&&layer.y===233&&layer.w===68&&layer.h===163&&shoulder?.x===265&&shoulder.y===260;
   const R=layer?.x===404&&layer.y===234&&layer.w===71&&layer.h===162&&shoulder?.x===425&&shoulder.y===260;
   if(!L&&!R)return null;
   return (L&&angle>0||R&&angle<0)?-.8*angle*smooth(Math.abs(angle)/(3*Math.PI/180)):0;
 }
 function mesh(layer,shoulder,angle){
   const delta=correction(layer,shoulder,angle);if(delta===null)return null;
   const cut=shoulder.y+60-layer.y;
   const xs=Array.from({length:9},(_,i)=>layer.w*i/8),ys=[0];
   for(let y=4;y<cut;y+=4)ys.push(y);ys.push(cut);
   const vertices=ys.flatMap(y=>xs.map(x=>{const dx=layer.x+x-shoulder.x,dy=layer.y+y-shoulder.y,a=delta*smooth((60-dy)/52);return {src:{x,y},dst:{x:dx*Math.cos(a)-dy*Math.sin(a),y:dx*Math.sin(a)+dy*Math.cos(a)}};})),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<8;i++){const a=j*9+i,b=a+1,c=a+9,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.3||det>1.8)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,delta,vertices,triangles,minDet,maxDet};
 }
 function draw(ctx,im,layer,shoulder,angle){
   if(!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   const m=mesh(layer,shoulder,angle);if(!m)return false;
   const top=m.delta===0?0:m.cut;
   ctx.drawImage(im,0,top,layer.w,layer.h-top,layer.x-shoulder.x,layer.y-shoulder.y+top,layer.w,layer.h-top);
   if(m.delta===0)return true;
   for(const ids of m.triangles){
     const [a,b,c]=ids.map(i=>m.vertices[i]),A=a.dst,B=b.dst,C=c.dst,P=a.src,Q=b.src,R=c.src,det=cross(P,Q,R);
     const xx=((B.x-A.x)*(R.y-P.y)-(C.x-A.x)*(Q.y-P.y))/det,xy=((C.x-A.x)*(Q.x-P.x)-(B.x-A.x)*(R.x-P.x))/det;
     const yx=((B.y-A.y)*(R.y-P.y)-(C.y-A.y)*(Q.y-P.y))/det,yy=((C.y-A.y)*(Q.x-P.x)-(B.y-A.y)*(R.x-P.x))/det;
     ctx.save();try{ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);ctx.lineTo(C.x,C.y);ctx.closePath();ctx.clip();ctx.transform(xx,yx,xy,yy,A.x-xx*P.x-xy*P.y,A.y-yx*P.x-yy*P.y);ctx.drawImage(im,0,0);}finally{ctx.restore();}
   }
   return true;
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>12000||/<\/script/i.test(source))throw Error('invalid_shoulder_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc141_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc141_anchor '+a);body=body.replace(a,b);}
   one('reviewHipCollar=false;','reviewHipCollar=false,reviewShoulderCollar=false;');
   one('function piece(idx,x,y,px,py,angle){ctx.save();ctx.translate(px,py);ctx.rotate(angle);let l=layers[idx];','function piece(idx,x,y,px,py,angle){ctx.save();ctx.translate(px,py);ctx.rotate(angle);let l=layers[idx];const shoulderSide=idx===4?"L":idx===3?"R":null;if(shoulderSide&&reviewShoulderCollar&&globalThis.ZoeShoulderCollarReview.draw(ctx,imgs[idx],l,anchors["shoulder"+shoulderSide],angle)){ctx.restore();return;}');
   one('    reviewHipCollar=msg.hipCollar===true;','    reviewHipCollar=msg.hipCollar===true;\n    reviewShoulderCollar=msg.shoulderCollar===true;');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({correction,mesh,draw,attach});
});
