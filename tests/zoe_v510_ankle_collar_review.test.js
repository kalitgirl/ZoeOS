const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-ankle-collar-review.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js'),ground=require('../zoeos_ui/web/zoe-review-ground-contact.js');
function checks(api,controller,primary,ground,fk,layers,decode){
 let assertions=0,frames=0,minDet=Infinity,maxDet=0,maxDelta=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const ctl=controller.create(primary,()=>0),offsets={heel:-22,toe:30,sole:22};
 const art=[["L",12,14,300],["R",11,13,400]].map(([side,ci,fi,x])=>({side,calf:layers[ci],foot:layers[fi],ankle:{x,y:890},cp:decode(layers[ci].data).pixels,fp:decode(layers[fi].data).pixels}));
 function alpha(layer,pixels,x,y){x=Math.floor(x-layer.x);y=Math.floor(y-layer.y);return x>=0&&y>=0&&x<layer.w&&y<layer.h?pixels[(y*layer.w+x)*4+3]:0;}
 // Compare source alpha overlap in foot-local coordinates around the ankle.
 let baseOverlap=0,newOverlap=0,improved=0,worse=0;
 for(let i=0;i<=360;i++){
   const f=ctl.step(i*1000/60,{walking:true,balanced:true,rollover:true});if(!f.rollover)continue;
   const r=ground.solveRollover(f.pose,fk,f.rollover,offsets);check(!!r,"contact");
   for(const t of art){
     const lower=(t.side==="L"?f.pose.hl+f.pose.kl:f.pose.hr+f.pose.kr)*Math.PI/180,delta=r.angles[t.side]-lower,m=api.mesh(t.calf,t.ankle,delta);
     check(!!m,"valid mesh "+delta);maxDelta=Math.max(maxDelta,Math.abs(delta));minDet=Math.min(minDet,m.minDet);maxDet=Math.max(maxDet,m.maxDet);
     check(m.vertices.slice(0,9).every(v=>v.dst.x===v.src.x+t.calf.x-t.ankle.x&&v.dst.y===-64),"fixed proximal edge");
     const pivot=api.deform(0,0,delta);check(pivot.x===0&&pivot.y===0,"ankle pivot");
     let before=0,after=0;
     // Sample actual calf opaque pixels at distal rows; compare their
     // overlap with the original foot mask after local articulation.
     for(let y=-4;y<=7;y++)for(let x=-16;x<=16;x++){
       if(alpha(t.calf,t.cp,t.ankle.x+x+.5,t.ankle.y+y+.5)<128)continue;
       const p=api.deform(x+.5,y+.5,delta),a=ground.rotatePoint(x+.5,y+.5,-delta),b=ground.rotatePoint(p.x,p.y,-delta);
       if(alpha(t.foot,t.fp,t.ankle.x+a.x,t.ankle.y+a.y)>=128)before++;
       if(alpha(t.foot,t.fp,t.ankle.x+b.x,t.ankle.y+b.y)>=128)after++;
     }
     baseOverlap+=before;newOverlap+=after;if(after>before)improved++;if(after<before)worse++;
     check(after>0,"opaque ankle overlap");
     frames++;
   }
 }
 check(newOverlap>=baseOverlap,"aggregate overlap");
 check(api.mesh(art[0].calf,art[0].ankle,NaN)===null,"invalid delta");
 return {assertions,frames,minDet,maxDet,maxDeltaDegrees:maxDelta*180/Math.PI,baseOverlap,newOverlap,improved,worse};
}
test('RC137 original calf and foot alpha overlap and mesh geometry',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),fixed=primary.repairIKConnectors(primary.repairDistalHierarchy(h));const i=fixed.indexOf('function footForwardKinematics('),j=fixed.indexOf('function footPlantSolve(',i),a=fixed.indexOf('const anchorDefaults='),b=fixed.indexOf('const anchors=',a),fk=new Function(fixed.slice(a,b)+'const anchors=anchorDefaults;\n'+fixed.slice(i,j)+'\nreturn footForwardKinematics;')();const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,controller,primary,ground,fk,layers,decode).assertions,3242);});
