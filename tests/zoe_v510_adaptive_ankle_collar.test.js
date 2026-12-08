const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-ankle-collar-review.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js'),ground=require('../zoeos_ui/web/zoe-review-ground-contact.js');
function checks(api,controller,primary,ground,fk,layers,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const art=[["L",12,14,300],["R",11,13,400]].map(([side,ci,fi,x])=>({side,calf:layers[ci],foot:layers[fi],ankle:{x,y:890},cp:decode(layers[ci].data).pixels,fp:decode(layers[fi].data).pixels}));
 function alpha(l,p,x,y){x=Math.floor(x-l.x);y=Math.floor(y-l.y);return x>=0&&y>=0&&x<l.w&&y<l.h?p[(y*l.w+x)*4+3]:0;}
 // Exact piecewise affine interpolation of the mesh that is sent to Canvas.
 function mapped(m,l,x,y){const col=Math.min(7,Math.floor(x/l.w*8)),row=Math.min(m.vertices.length/9-2,Math.floor((y-m.cut)/4)),k=row*9+col,A=m.vertices[k],B=m.vertices[k+1],C=m.vertices[k+9],D=m.vertices[k+10],u=(x-A.src.x)/(B.src.x-A.src.x),v=(y-A.src.y)/(C.src.y-A.src.y);
   const mix=(a,b,c,p,q)=>({x:a.x+(b.x-a.x)*p+(c.x-a.x)*q,y:a.y+(b.y-a.y)*p+(c.y-a.y)*q});
   return u>=v?mix(A.dst,B.dst,D.dst,u-v,v):mix(A.dst,D.dst,C.dst,u,v-u);
 }
 const results=[];
 for(const hz of [30,60,120]){
   const ctl=controller.create(primary,()=>0),o={heel:-22,toe:30,sole:22},r={hz,poses:0,rigid:0,legacy:0,adaptive:0,legacyWorse:0,adaptiveWorse:0,betterThanLegacy:0,worseThanLegacy:0,minLegacyDet:Infinity,minAdaptiveDet:Infinity,maxLegacyDet:0,maxAdaptiveDet:0};
   for(let i=0;i<=hz*6;i++){
     const f=ctl.step(i*1000/hz,{walking:true,balanced:true,rollover:true});if(!f.rollover)continue;
     const g=ground.solveRollover(f.pose,fk,f.rollover,o);check(!!g,"valid contact");
     for(const t of art){
       const d=g.angles[t.side]-(t.side==="L"?f.pose.hl+f.pose.kl:f.pose.hr+f.pose.kr)*Math.PI/180,ad=api.adaptiveDelta(t.calf,t.ankle,d),old=api.mesh(t.calf,t.ankle,d),next=api.mesh(t.calf,t.ankle,ad);
       check(!!old&&!!next,"valid meshes");check(Math.abs(ad)<=Math.abs(d)+1e-12,"bounded influence");check(next.vertices.slice(0,9).every(v=>v.dst.x===v.src.x+t.calf.x-t.ankle.x&&v.dst.y===-64),"fixed proximal edge");
       r.minLegacyDet=Math.min(r.minLegacyDet,old.minDet);r.minAdaptiveDet=Math.min(r.minAdaptiveDet,next.minDet);r.maxLegacyDet=Math.max(r.maxLegacyDet,old.maxDet);r.maxAdaptiveDet=Math.max(r.maxAdaptiveDet,next.maxDet);
       let rigid=0,legacy=0,adaptive=0;
       for(let y=-4;y<=7;y++)for(let x=-16;x<=16;x++){
         const px=t.ankle.x+x+.5,py=t.ankle.y+y+.5;if(alpha(t.calf,t.cp,px,py)<128)continue;
         const oldP=mapped(old,t.calf,px-t.calf.x,py-t.calf.y),newP=mapped(next,t.calf,px-t.calf.x,py-t.calf.y);
         for(const [k,p] of [["rigid",{x:x+.5,y:y+.5}],["legacy",oldP],["adaptive",newP]]){
           const v=ground.rotatePoint(p.x,p.y,-d);if(alpha(t.foot,t.fp,t.ankle.x+v.x,t.ankle.y+v.y)>=128){if(k==="rigid")rigid++;else if(k==="legacy")legacy++;else adaptive++;}
         }
       }
       check(adaptive>0,"nonzero overlap");r.poses++;r.rigid+=rigid;r.legacy+=legacy;r.adaptive+=adaptive;if(legacy<rigid)r.legacyWorse++;if(adaptive<rigid)r.adaptiveWorse++;if(adaptive>legacy)r.betterThanLegacy++;if(adaptive<legacy)r.worseThanLegacy++;
     }
   }
   check(r.adaptive>r.legacy&&r.adaptiveWorse<r.legacyWorse,"aggregate improvement");check(r.minAdaptiveDet>=r.minLegacyDet&&r.maxAdaptiveDet<=r.maxLegacyDet,"strain reduction");results.push(r);
 }
 for(const t of art){let last=null;for(let i=0;i<=1000;i++){const d=-.85+i*1.02/1000,v=api.adaptiveDelta(t.calf,t.ankle,d);if(last!==null)check(Math.abs(v-last)<.003,"continuous angle");last=v;}check(api.adaptiveDelta({...t.calf,x:0},t.ankle,-.5)===-.5,"unknown geometry fallback");}
 return {assertions,results};
}
test('RC138 adaptive collar actual source masks and mesh interpolation',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),fixed=primary.repairIKConnectors(primary.repairDistalHierarchy(h));const i=fixed.indexOf('function footForwardKinematics('),j=fixed.indexOf('function footPlantSolve(',i),a=fixed.indexOf('const anchorDefaults='),b=fixed.indexOf('const anchors=',a),fk=new Function(fixed.slice(a,b)+'const anchors=anchorDefaults;\n'+fixed.slice(i,j)+'\nreturn footForwardKinematics;')();const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,controller,primary,ground,fk,layers,decode).assertions,13348);});
