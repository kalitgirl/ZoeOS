const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-hand-digit-review.js');
function checks(api,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const r={poses:0,minDet:Infinity,maxDet:0,thumbPixels:0,fingerPixels:0,maxThumbDisplacement:0,maxFingerDisplacement:0,triangles:0};
 for(const [idx,x] of [[8,240],[7,465]]){
   const l=layers[idx],w={x,y:500},reg=api.registration(l,w),pix=decode(l.data).pixels;check(!!reg,"registered artwork");
   let th=0,fi=0;
   for(let y=44;y<l.h;y++)for(let x=0;x<l.w;x++){
     if(pix[(y*l.w+x)*4+3]<128)continue;
     const xx=x+.5,yy=y+.5,weight=api.weights(reg,xx,yy).thumb;
     if(weight===1){th++;const a=api.deform(reg,xx,yy,0,4),b=api.deform(reg,xx,yy,3,0);check(a.x===xx&&a.y===yy,"finger-to-thumb isolation");r.maxThumbDisplacement=Math.max(r.maxThumbDisplacement,Math.hypot(b.x-xx,b.y-yy));}
     if(weight===0){fi++;const a=api.deform(reg,xx,yy,3,0),b=api.deform(reg,xx,yy,0,4);check(a.x===xx&&a.y===yy,"thumb-to-fingers isolation");r.maxFingerDisplacement=Math.max(r.maxFingerDisplacement,Math.hypot(b.x-xx,b.y-yy));}
   }
   check(th>5&&fi>100,"opaque branch support "+th+" "+fi);r.thumbPixels+=th;r.fingerPixels+=fi;
   for(let t=-3;t<=3;t+=.5)for(let f=-4;f<=4;f+=.5){
     const m=api.mesh(l,w,t,f);check(!!m,"valid mesh "+idx+" "+t+" "+f);
     check(m.vertices.slice(0,m.xs.length).every(v=>v.dst.x===v.src.x&&v.dst.y===v.src.y),"fixed upper edge");
     check(m.vertices.every(v=>Number.isFinite(v.dst.x)&&Number.isFinite(v.dst.y)),"finite geometry");
     if(t===0&&f===0)check(m.vertices.every(v=>v.dst.x===v.src.x&&v.dst.y===v.src.y),"exact neutral");
     r.minDet=Math.min(r.minDet,m.minDet);r.maxDet=Math.max(r.maxDet,m.maxDet);r.triangles+=m.triangles.length;r.poses++;
   }
   check(api.mesh(l,w,4,0)===null&&api.mesh(l,w,0,5)===null,"bounds");
   check(api.mesh({...l,x:0},w,0,0)===null,"unknown art");
   const calls=[],ctx={drawImage(...a){calls.push(a);}},im={complete:true,naturalWidth:l.w,naturalHeight:l.h};check(api.draw(ctx,im,l,w,0,0)&&calls.length===1&&calls[0].length===3,"neutral original draw");
 }
 check(api.valid([-3,4,3,-4])&&!api.valid([0,0,NaN,0])&&!api.valid([0,5,0,0])&&!api.valid(null),"message validation");
 return {assertions,...r};
}
test('RC144 original thumb and grouped finger geometry, isolation and neutral draw',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,layers,decode).assertions,2331);});
