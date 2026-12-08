const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-wrist-collar-review.js'),elbow=require('../zoeos_ui/web/zoe-elbow-collar-review.js');
function checks(api,elbow,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const art=[["L",6,8,240,250],["R",5,7,465,450]].map(([side,i,j,x,ex])=>({side,l:layers[i],p:decode(layers[i].data).pixels,hand:layers[j],hp:decode(layers[j].data).pixels,wrist:{x,y:500},elbow:{x:ex,y:390}}));
 function alpha(l,p,x,y){x=Math.floor(x-l.x);y=Math.floor(y-l.y);return x>=0&&y>=0&&x<l.w&&y<l.h?p[(y*l.w+x)*4+3]:0;}
 function mapped(m,l,x,y){const col=Math.min(7,Math.floor(x/l.w*8)),row=Math.min(m.vertices.length/9-2,Math.floor((y-m.cut)/3)),k=row*9+col,A=m.vertices[k],B=m.vertices[k+1],C=m.vertices[k+9],D=m.vertices[k+10],u=(x-A.src.x)/(B.src.x-A.src.x),v=(y-A.src.y)/(C.src.y-A.src.y);const mix=(a,b,c,p,q)=>({x:a.x+(b.x-a.x)*p+(c.x-a.x)*q,y:a.y+(b.y-a.y)*p+(c.y-a.y)*q});return u>=v?mix(A.dst,B.dst,D.dst,u-v,v):mix(A.dst,D.dst,C.dst,u,v-u);}
 const report={poses:0,rigid:0,adaptive:0,improved:0,worse:0,minDet:Infinity,maxDet:0,minMiddle:Infinity,combined:0};
 for(const t of art){
   for(let deg=-30;deg<=30;deg+=.25){
     const angle=deg*Math.PI/180,m=api.mesh(t.l,t.wrist,angle);check(!!m,"valid mesh");check(m.vertices.slice(0,9).every(v=>v.dst.x===v.src.x+t.l.x-t.wrist.x&&v.dst.y===-36),"fixed upper border");
     report.minDet=Math.min(report.minDet,m.minDet);report.maxDet=Math.max(report.maxDet,m.maxDet);
     for(const e of [-30,-15,0,15,30]){const em=elbow.mesh(t.l,t.elbow,e*Math.PI/180);check(!!em&&em.cut<m.cut,"disjoint elbow and wrist");report.minMiddle=Math.min(report.minMiddle,m.cut-em.cut);report.combined++;}
     const co=Math.cos(-angle),sn=Math.sin(-angle);let before=0,after=0;
     for(let y=-8;y<=6;y++)for(let x=-24;x<=24;x++){
       const px=t.wrist.x+x+.5,py=t.wrist.y+y+.5;if(alpha(t.l,t.p,px,py)<128)continue;
       const q=mapped(m,t.l,px-t.l.x,py-t.l.y);
       if(alpha(t.hand,t.hp,t.wrist.x+(x+.5)*co-(y+.5)*sn,t.wrist.y+(x+.5)*sn+(y+.5)*co)>=128)before++;
       if(alpha(t.hand,t.hp,t.wrist.x+q.x*co-q.y*sn,t.wrist.y+q.x*sn+q.y*co)>=128)after++;
     }
     check(after>0,"overlap");report.poses++;report.rigid+=before;report.adaptive+=after;if(after>before)report.improved++;if(after<before)report.worse++;
   }
   check(api.mesh(t.l,t.wrist,31*Math.PI/180)===null,"outside bounds");
   check(api.mesh({...t.l,x:0},t.wrist,0)===null,"unknown art");
 }
 check(api.valid([-30,30])&&!api.valid([31,0])&&!api.valid([0,NaN])&&!api.valid(null),"message validation");
 check(report.adaptive>report.rigid,"aggregate improvement");
 return {assertions,...report};
}
test('RC143 independent wrist and elbow source mask and mesh audit',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,elbow,layers,decode).assertions,3862);});
