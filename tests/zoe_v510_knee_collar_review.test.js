const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-ankle-collar-review.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js'),ground=require('../zoeos_ui/web/zoe-review-ground-contact.js');
function checks(api,controller,primary,ground,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const art=[["L",10,12,300],["R",9,11,400]].map(([side,ti,ci,x])=>({side,thigh:layers[ti],calf:layers[ci],knee:{x,y:690},tp:decode(layers[ti].data).pixels,cp:decode(layers[ci].data).pixels}));
 function alpha(l,p,x,y){x=Math.floor(x-l.x);y=Math.floor(y-l.y);return x>=0&&y>=0&&x<l.w&&y<l.h?p[(y*l.w+x)*4+3]:0;}
 function mapped(m,l,x,y){const col=Math.min(7,Math.floor(x/l.w*8)),row=Math.min(m.vertices.length/9-2,Math.floor((y-m.cut)/4)),k=row*9+col,A=m.vertices[k],B=m.vertices[k+1],C=m.vertices[k+9],D=m.vertices[k+10],u=(x-A.src.x)/(B.src.x-A.src.x),v=(y-A.src.y)/(C.src.y-A.src.y);const mix=(a,b,c,p,q)=>({x:a.x+(b.x-a.x)*p+(c.x-a.x)*q,y:a.y+(b.y-a.y)*p+(c.y-a.y)*q});return u>=v?mix(A.dst,B.dst,D.dst,u-v,v):mix(A.dst,D.dst,C.dst,u,v-u);}
 const results=[];
 for(const hz of [30,60,120]){
   const ctl=controller.create(primary,()=>0),r={hz,poses:0,rigid:0,mirrored:0,adaptive:0,improved:0,worse:0,mirroredWorse:0,minDet:Infinity,maxDet:0,maxAngle:0,L:{rigid:0,adaptive:0},R:{rigid:0,adaptive:0}};
   for(let i=0;i<=hz*3;i++){
     const f=ctl.step(i*1000/hz,{walking:true,balanced:true,rollover:true});if(!f.rollover)continue;
     for(const t of art){
       const delta=(t.side==="L"?f.pose.kl:f.pose.kr)*Math.PI/180,ad=api.kneeDelta(t.thigh,t.knee,delta),m=api.mesh(t.thigh,t.knee,ad),full=api.mesh(t.thigh,t.knee,delta);
       check(ad!==null&&!!m&&!!full,"safe mesh");check(ad>=0&&ad<=delta,"bounded angle");check(m.vertices.slice(0,9).every(v=>v.dst.x===v.src.x+t.thigh.x-t.knee.x&&v.dst.y===-64),"fixed proximal edge");check(t.side!=="R"||ad===0,"right rigid");
       r.minDet=Math.min(r.minDet,m.minDet);r.maxDet=Math.max(r.maxDet,m.maxDet);r.maxAngle=Math.max(r.maxAngle,delta*180/Math.PI);
       let rigid=0,mirrored=0,adaptive=0;
       for(let y=-26;y<=4;y++)for(let x=-30;x<=30;x++){
         const px=t.knee.x+x+.5,py=t.knee.y+y+.5;if(alpha(t.thigh,t.tp,px,py)<128)continue;
         const mp=mapped(full,t.thigh,px-t.thigh.x,py-t.thigh.y),ap=mapped(m,t.thigh,px-t.thigh.x,py-t.thigh.y);
         for(const [k,p] of [["rigid",{x:x+.5,y:y+.5}],["mirrored",mp],["adaptive",ap]]){
           const v=ground.rotatePoint(p.x,p.y,-delta);if(alpha(t.calf,t.cp,t.knee.x+v.x,t.knee.y+v.y)>=128){if(k==="rigid")rigid++;else if(k==="mirrored")mirrored++;else adaptive++;}
         }
       }
       check(adaptive>0,"nonzero overlap");r.poses++;r.rigid+=rigid;r.mirrored+=mirrored;r.adaptive+=adaptive;r[t.side].rigid+=rigid;r[t.side].adaptive+=adaptive;if(adaptive>rigid)r.improved++;if(adaptive<rigid)r.worse++;if(mirrored<rigid)r.mirroredWorse++;
     }
   }
   check(r.adaptive>r.rigid&&r.adaptive>r.mirrored,"aggregate improvement");check(r.worse<r.mirroredWorse,"asymmetric advantage");results.push(r);
 }
 for(const t of art){let last=0;for(let i=0;i<=260;i++){const a=i/10*Math.PI/180,v=api.kneeDelta(t.thigh,t.knee,a);check(v!==null&&Math.abs(v-last)<.004,"continuous curve");last=v;}check(api.kneeDelta({...t.thigh,x:0},t.knee,.2)===null,"unknown layer");check(api.kneeDelta(t.thigh,t.knee,-.2)===null,"unsupported bend");}
 return {assertions,results};
}
test('RC139 asymmetric distal thigh collar source mask and mesh audit',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,controller,primary,ground,layers,decode).assertions,6832);});
