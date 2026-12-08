const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-ankle-collar-review.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api,controller,primary,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const torso=layers[2],tp=decode(torso.data).pixels,art=[["L",10,300],["R",9,400]].map(([side,i,x])=>({side,l:layers[i],p:decode(layers[i].data).pixels,hip:{x,y:490},knee:{x,y:690}}));
 function alpha(l,p,x,y){x=Math.floor(x-l.x);y=Math.floor(y-l.y);return x>=0&&y>=0&&x<l.w&&y<l.h?p[(y*l.w+x)*4+3]:0}
 function mapped(m,l,x,y){const col=Math.min(7,Math.floor(x/l.w*8)),row=Math.min(m.vertices.length/9-2,Math.floor(y/4)),k=row*9+col,A=m.vertices[k],B=m.vertices[k+1],C=m.vertices[k+9],D=m.vertices[k+10],u=(x-A.src.x)/(B.src.x-A.src.x),v=(y-A.src.y)/(C.src.y-A.src.y);const mix=(a,b,c,p,q)=>({x:a.x+(b.x-a.x)*p+(c.x-a.x)*q,y:a.y+(b.y-a.y)*p+(c.y-a.y)*q});return u>=v?mix(A.dst,B.dst,D.dst,u-v,v):mix(A.dst,D.dst,C.dst,u,v-u);}
 const results=[];
 for(const hz of [30,60,120]){
  const ctl=controller.create(primary,()=>0),r={hz,poses:0,rigid:0,adaptive:0,improved:0,worse:0,minDet:Infinity,maxDet:0,minMiddle:Infinity,L:{rigid:0,adaptive:0},R:{rigid:0,adaptive:0}};
  for(let i=0;i<=3*hz;i++){
   const f=ctl.step(i*1000/hz,{walking:true,balanced:true,rollover:true});if(!f.rollover)continue;
   for(const t of art){
    const angle=f.pose[t.side==="L"?"hl":"hr"]*Math.PI/180,knee=f.pose[t.side==="L"?"kl":"kr"]*Math.PI/180,m=api.hipMesh(t.l,t.hip,angle),km=api.mesh(t.l,t.knee,api.kneeDelta(t.l,t.knee,knee));
    check(!!m&&!!km,"valid meshes");check(m.cut<km.cut,"separate collars");check(m.vertices.slice(-9).every(v=>v.dst.x===v.src.x+t.l.x-t.hip.x&&v.dst.y===64),"fixed transition");check(Math.abs(m.delta)<=Math.abs(angle),"bounded correction");
    r.minMiddle=Math.min(r.minMiddle,km.cut-m.cut);r.minDet=Math.min(r.minDet,m.minDet);r.maxDet=Math.max(r.maxDet,m.maxDet);
    const co=Math.cos(angle),sn=Math.sin(angle);let before=0,after=0;
    for(let y=-16;y<=18;y++)for(let x=-46;x<=46;x++){
     const px=t.hip.x+x+.5,py=t.hip.y+y+.5;if(alpha(t.l,t.p,px,py)<128)continue;
     const q=mapped(m,t.l,px-t.l.x,py-t.l.y);
     if(alpha(torso,tp,t.hip.x+(x+.5)*co-(y+.5)*sn,t.hip.y+(x+.5)*sn+(y+.5)*co)>=128)before++;
     if(alpha(torso,tp,t.hip.x+q.x*co-q.y*sn,t.hip.y+q.x*sn+q.y*co)>=128)after++;
    }
    check(after>0,"hip overlap");r.poses++;r.rigid+=before;r.adaptive+=after;r[t.side].rigid+=before;r[t.side].adaptive+=after;if(after>before)r.improved++;if(after<before)r.worse++;
   }
  }
  check(r.adaptive>r.rigid,"aggregate improvement");results.push(r);
 }
 for(const t of art){check(api.hipDelta({...t.l,x:0},t.hip,.1)===null,"unknown geometry");check(api.hipMesh(t.l,t.hip,NaN)===null,"invalid angle");}
 return {assertions,results};
}
test('RC140 independent hip and knee collar source mask audit',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,controller,primary,layers,decode).assertions,6307);});
