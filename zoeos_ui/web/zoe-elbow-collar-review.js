/* RC142: source-calibrated proximal forearm collars. Review only.
 * Keep the elbow pivot, distal forearm and wrist geometry unchanged. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeElbowCollarReview=api;})(globalThis,function(){
 'use strict';
 const smooth=t=>{t=Math.max(0,Math.min(1,t));return t*t*(3-2*t);};
 const cross=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
 function correction(layer,elbow,angle){
   if(!Number.isFinite(angle)||Math.abs(angle)>30*Math.PI/180)return null;
   const L=layer?.x===223&&layer.y===364&&layer.w===44&&layer.h===149&&elbow?.x===250&&elbow.y===390;
   const R=layer?.x===433&&layer.y===362&&layer.w===46&&layer.h===152&&elbow?.x===450&&elbow.y===390;
   if(!L&&!R)return null;
   return (L&&angle<0||R&&angle>0)?-.8*angle*smooth(Math.abs(angle)/(3*Math.PI/180)):0;
 }
 function mesh(layer,elbow,angle){
   const delta=correction(layer,elbow,angle);if(delta===null)return null;
   const cut=elbow.y+48-layer.y;
   const xs=Array.from({length:9},(_,i)=>layer.w*i/8),ys=[0];
   for(let y=4;y<cut;y+=4)ys.push(y);ys.push(cut);
   const vertices=ys.flatMap(y=>xs.map(x=>{const dx=layer.x+x-elbow.x,dy=layer.y+y-elbow.y,a=delta*smooth((48-dy)/40);return {src:{x,y},dst:{x:dx*Math.cos(a)-dy*Math.sin(a),y:dx*Math.sin(a)+dy*Math.cos(a)}};})),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<8;i++){const a=j*9+i,b=a+1,c=a+9,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   let minDet=Infinity,maxDet=0;
   for(const ids of triangles){const [a,b,c]=ids.map(i=>vertices[i]),det=cross(a.dst,b.dst,c.dst)/cross(a.src,b.src,c.src);if(det<=.3||det>1.8)return null;minDet=Math.min(minDet,det);maxDet=Math.max(maxDet,det);}
   return {cut,delta,vertices,triangles,minDet,maxDet};
 }
 function draw(ctx,im,layer,elbow,angle){
   if(!im?.complete||im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
   const m=mesh(layer,elbow,angle);if(!m)return false;
   const top=m.delta===0?0:m.cut;
   ctx.drawImage(im,0,top,layer.w,layer.h-top,layer.x-elbow.x,layer.y-elbow.y+top,layer.w,layer.h-top);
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
   if(typeof source!=='string'||source.length>12000||/<\/script/i.test(source))throw Error('invalid_elbow_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc142_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc142_anchor '+a);body=body.replace(a,b);}
   one('reviewShoulderCollar=false;','reviewShoulderCollar=false,reviewElbowCollar=false;');
   one('   const side=idx===12?"L":idx===11?"R":null;','   const elbowSide=idx===6?"L":idx===5?"R":null;\n   if(elbowSide&&reviewElbowCollar&&reviewShoulderCollar&&globalThis.ZoeShoulderCollarReview.mesh(layers[elbowSide==="L"?4:3],anchors["shoulder"+elbowSide],rad(elbowSide==="L"?"sl":"sr"))&&globalThis.ZoeElbowCollarReview.draw(ctx,imgs[idx],layer,original,rad(elbowSide==="L"?"el":"er"))){ctx.restore();return;}\n   const side=idx===12?"L":idx===11?"R":null;');
   one('    reviewShoulderCollar=msg.shoulderCollar===true;','    reviewShoulderCollar=msg.shoulderCollar===true;\n    reviewElbowCollar=msg.elbowCollar===true;');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({correction,mesh,draw,attach});
});
