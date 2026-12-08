const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const api=require('../zoeos_ui/web/zoe-review-ground-contact.js'),whole=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api,whole,primary,fk){
 let assertions=0,frames=0,switches=0,maxResidual=0,maxRootX=0,maxRootY=0,maxStep=0,minClearance=Infinity;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const controller=whole.create(primary,()=>0),zero={sl:0,el:0,sr:0,er:0,hl:0,kl:0,hr:0,kr:0};
 let prev=null;
 for(let i=0;i<721;i++){
   const f=controller.step(i*1000/60,{walking:true,autoBlink:true,face:[.2,-.3,0,0,.7]}),p=f.pose,g=api.solve(p,fk);
   check(!!g,"bounded correction");
   const rest=fk(g.side,zero),ankle=fk(g.side,p),other=g.side==='L'?'R':'L',swing=fk(other,p),restOther=fk(other,zero);
   const residual=Math.hypot(ankle.x+g.x-rest.x,ankle.y+g.y-rest.y),clearance=restOther.y-(swing.y+g.y);
   check(residual<1e-9,"support ankle locked");
   check(clearance>=-1e-8,"swing ankle not below rest");
   check(f.face[4]===.7&&Math.abs(f.hair)<=3,"speech hair preserved");
   maxResidual=Math.max(maxResidual,residual);maxRootX=Math.max(maxRootX,Math.abs(g.x));maxRootY=Math.max(maxRootY,Math.abs(g.y));minClearance=Math.min(minClearance,clearance);
   if(prev){maxStep=Math.max(maxStep,Math.hypot(g.x-prev.x,g.y-prev.y));if(g.side!==prev.side)switches++;}
   prev=g;frames++;
 }
 check(switches>=15,"bilateral support");
 const neutral=api.solve(zero,fk);check(neutral.x===0&&neutral.y===0,"neutral");
 check(api.solve({...zero,hl:60,hr:-60},fk)===null,"excessive correction rejected");
 let rejected=false;try{api.solve({...zero,kl:NaN},fk)}catch(_){rejected=true}check(rejected,"invalid pose");
 return {assertions,frames,switches,maxResidual,maxRootX,maxRootY,maxStep,minClearance};
}
test('RC134 calibrated ankle anchor and bounded gait',()=>{const h=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8'),fixed=primary.repairIKConnectors(primary.repairDistalHierarchy(h));const i=fixed.indexOf('function footForwardKinematics('),j=fixed.indexOf('function footPlantSolve(',i),a=fixed.indexOf('const anchorDefaults='),b=fixed.indexOf('const anchors=',a);const fk=new Function(fixed.slice(a,b)+'const anchors=anchorDefaults;\n'+fixed.slice(i,j)+'\nreturn footForwardKinematics;')();assert.equal(checks(api,whole,primary,fk).assertions,2888);});
