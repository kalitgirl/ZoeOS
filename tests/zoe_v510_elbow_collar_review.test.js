const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-elbow-collar-review.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api,controller,primary,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const art=[["L",6,4,250],["R",5,3,450]].map(([side,i,j,x])=>({side,l:layers[i],p:decode(layers[i].data).pixels,upper:layers[j],up:decode(layers[j].data).pixels,elbow:{x,y:390}}));
 function alpha(l,p,x,y){x=Math.floor(x-l.x);y=Math.floor(y-l.y);return x>=0&&y>=0&&x<l.w&&y<l.h?p[(y*l.w+x)*4+3]:0;}
 function mapped(m,l,x,y){const col=Math.min(7,Math.floor(x/l.w*8)),row=Math.min(m.vertices.length/9-2,Math.floor(y/4)),k=row*9+col,A=m.vertices[k],B=m.vertices[k+1],C=m.vertices[k+9],D=m.vertices[k+10],u=(x-A.src.x)/(B.src.x-A.src.x),v=(y-A.src.y)/(C.src.y-A.src.y);const mix=(a,b,c,p,q)=>({x:a.x+(b.x-a.x)*p+(c.x-a.x)*q,y:a.y+(b.y-a.y)*p+(c.y-a.y)*q});return u>=v?mix(A.dst,B.dst,D.dst,u-v,v):mix(A.dst,D.dst,C.dst,u,v-u);}
 function stat(){return {poses:0,rigid:0,adaptive:0,improved:0,worse:0,minDet:Infinity,maxDet:0,minDistal:Infinity,maxAngle:0}}
 function measure(t,angle,r){
   const m=api.mesh(t.l,t.elbow,angle);check(!!m,"valid mesh "+angle);check(m.vertices.slice(-9).every(v=>v.dst.x===v.src.x+t.l.x-t.elbow.x&&v.dst.y===48),"fixed distal boundary");check(Math.abs(m.delta)<=Math.abs(angle),"bounded correction");
   r.minDet=Math.min(r.minDet,m.minDet);r.maxDet=Math.max(r.maxDet,m.maxDet);r.minDistal=Math.min(r.minDistal,t.l.h-m.cut);r.maxAngle=Math.max(r.maxAngle,Math.abs(angle)*180/Math.PI);
   const co=Math.cos(angle),sn=Math.sin(angle);let before=0,after=0;
   for(let y=-26;y<=8;y++)for(let x=-30;x<=35;x++){
     const px=t.elbow.x+x+.5,py=t.elbow.y+y+.5;if(alpha(t.l,t.p,px,py)<128)continue;
     const q=mapped(m,t.l,px-t.l.x,py-t.l.y);
     if(alpha(t.upper,t.up,t.elbow.x+(x+.5)*co-(y+.5)*sn,t.elbow.y+(x+.5)*sn+(y+.5)*co)>=128)before++;
     if(alpha(t.upper,t.up,t.elbow.x+q.x*co-q.y*sn,t.elbow.y+q.x*sn+q.y*co)>=128)after++;
   }
   check(after>0,"overlap");r.poses++;r.rigid+=before;r.adaptive+=after;if(after>before)r.improved++;if(after<before)r.worse++;
 }
 const results=[];
 for(const hz of [30,60,120]){
   const ctl=controller.create(primary,()=>0),r=stat();
   for(let i=0;i<=3*hz;i++){const f=ctl.step(i*1000/hz,{walking:true,balanced:true,rollover:true});if(!f.rollover)continue;for(const t of art)measure(t,f.pose[t.side==="L"?"el":"er"]*Math.PI/180,r);}
   check(r.adaptive>r.rigid,"gait improvement");results.push({hz,...r});
 }
 const gesture=stat();for(const t of art){for(let deg=-30;deg<=30;deg+=.5)measure(t,deg*Math.PI/180,gesture);check(api.correction({...t.l,x:0},t.elbow,.1)===null,"unknown artwork");check(api.mesh(t.l,t.elbow,31*Math.PI/180)===null,"unsupported pose");}
 check(gesture.adaptive>gesture.rigid,"gesture improvement");
 return {assertions,results,gesture};
}
test('RC142 elbow source mask and local mesh audit',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,controller,primary,layers,decode).assertions,6016);});
