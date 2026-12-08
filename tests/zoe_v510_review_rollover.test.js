const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const api=require('../zoeos_ui/web/zoe-review-ground-contact.js'),controller=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api,controller,primary,fk,offsets){
 let assertions=0,frames=0,maxContactError=0,maxPenetration=0,maxRootX=0,maxRootY=0,maxAngleStep=0,maxRootStep=0,heelFrames=0,toeFrames=0,flatFrames=0;const check=(ok,m)=>{if(!ok)throw Error(m);assertions++};
 const zero={sl:0,el:0,sr:0,er:0,hl:0,kl:0,hr:0,kr:0};
 for(const hz of [30,60,120]){
   const ctl=controller.create(primary,()=>0);let last=null;
   for(let i=0;i<=hz*12;i++){
     const f=ctl.step(i*1000/hz,{walking:true,balanced:true,rollover:true,autoBlink:true,face:[.3,-.2,0,0,.7]});
     if(!f.rollover)continue;
     const g=api.solveRollover(f.pose,fk,f.rollover,offsets);check(!!g,"valid root");
     const stance=g.angles[g.side];if(stance< -1e-10)heelFrames++;else if(stance>1e-10)toeFrames++;else flatFrames++;
     const support=fk(g.side,f.pose),rest=fk(g.side,zero),x=stance<0?offsets.heel:offsets.toe,point=api.rotatePoint(x,offsets.sole,stance);
     const residual=Math.hypot(support.x+g.x+point.x-rest.x-x,support.y+g.y+point.y-rest.y-offsets.sole);
     check(residual<1e-9,"contact residual");maxContactError=Math.max(maxContactError,residual);
     for(const side of ["L","R"]){
       const ankle=fk(side,f.pose),floor=fk(side,zero).y+offsets.sole;
       for(const x of [offsets.heel,offsets.toe]){
         const t=api.rotatePoint(x,offsets.sole,g.angles[side]),penetration=ankle.y+g.y+t.y-floor;maxPenetration=Math.max(maxPenetration,penetration);check(penetration<1e-8,"sole proxy penetration "+penetration);
       }
       check(Math.abs(g.angles[side])<=8*Math.PI/180,"foot angle bound");
       if(last)maxAngleStep=Math.max(maxAngleStep,Math.abs(g.angles[side]-last.angles[side])*180/Math.PI);
     }
     if(last)maxRootStep=Math.max(maxRootStep,Math.hypot(g.x-last.x,g.y-last.y));
     check(f.face[4]===.7&&Math.abs(f.hair)<=3,"other channels");
     maxRootX=Math.max(maxRootX,Math.abs(g.x));maxRootY=Math.max(maxRootY,Math.abs(g.y));frames++;last=g;
   }
   ctl.reset();check(!ctl.step(0,{walking:true,balanced:true,rollover:true}).rollover,"reset neutral");
   check(!ctl.step(16,{walking:true,balanced:true,rollover:true,reduced:true}).rollover,"reduced");
 }
 check(heelFrames>0&&toeFrames>0&&flatFrames>0,"all contact phases");
 check(api.solveRollover(zero,fk,{phase:NaN,gain:1},offsets)===null,"invalid clock");
 check(api.solveRollover(zero,fk,{phase:0,gain:1},{heel:2,toe:30,sole:22})===null,"invalid offsets");
 return {assertions,frames,maxContactError,maxPenetration,maxRootX,maxRootY,maxAngleStep,maxRootStep,heelFrames,toeFrames,flatFrames};
}
test('RC136 heel and toe contact proxy across shared gait clock',()=>{const h=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8'),fixed=primary.repairIKConnectors(primary.repairDistalHierarchy(h));const i=fixed.indexOf('function footForwardKinematics('),j=fixed.indexOf('function footPlantSolve(',i),a=fixed.indexOf('const anchorDefaults='),b=fixed.indexOf('const anchors=',a);const fk=new Function(fixed.slice(a,b)+'const anchors=anchorDefaults;\n'+fixed.slice(i,j)+'\nreturn footForwardKinematics;')();assert.equal(checks(api,controller,primary,fk,{"heel":-22,"toe":30,"sole":22}).assertions,22689);});
