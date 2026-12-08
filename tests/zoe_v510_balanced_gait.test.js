const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const api=require('../zoeos_ui/web/zoe-whole-character-review.js'),primary=require('../zoeos_ui/web/zoe-v510-primary.js'),ground=require('../zoeos_ui/web/zoe-review-ground-contact.js');
const base=(()=>{
 const keys=['sl','el','sr','er','hl','kl','hr','kr'];
 function create(primary,random=Math.random){
   let time=0,last=null,phase=0,gain=0;
   const hair=primary.createRearHairMotion(()=>time),blink=primary.createAutoBlink(()=>time,random);
   function reset(){last=null;phase=0;gain=0;hair.clear();blink.clear();}
   function step(now,{walking=false,reduced=false,face=[0,0,0,0,0],autoBlink=false}={}){
     const neutral=()=>({pose:Object.fromEntries(keys.map(k=>[k,0])),hair:0,face:face.slice(),active:false});
     if(!Number.isFinite(now)||reduced){reset();return neutral();}
     time=now;
     if(last!==null&&(now<last||now-last>250))reset();
     const dt=last===null?0:(now-last)/1000;last=now;
     gain+=(Number(walking===true)-gain)*(-Math.expm1(-dt/.15));
     if(!walking&&gain<.001){gain=0;phase=0;}
     if(gain>0)phase=(phase+dt*80/60*Math.PI)%(2*Math.PI);
     const l=Math.sin(phase),r=-l,s=18*gain;
     const pose={hl:s*l,hr:s*r,kl:Math.max(0,l)*s*1.45,kr:Math.max(0,r)*s*1.45,sl:-s*.7*l,sr:-s*.7*r,el:Math.max(0,-l)*s*.5,er:Math.max(0,-r)*s*.5};
     // Bounded lateral motion proxy for the existing rear-hair spring.
     const angle=hair.step({ready:true,motion:{position:{x:.018*gain*Math.sin(phase)}}},gain>0);
     return {pose,hair:angle,face:blink.compose(face,autoBlink===true),active:gain>0};
   }
   return Object.freeze({step,reset});
 }
 return Object.freeze({create});

})();
function checks(api,base,primary,ground,fk){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const zero={sl:0,el:0,sr:0,er:0,hl:0,kl:0,hr:0,kr:0},results=[];
 for(const hz of [30,60,120]){
   const old=base.create(primary,()=>0),next=api.create(primary,()=>0),compat=api.create(primary,()=>0);
   const stat=()=>({frames:0,maxX:0,maxY:0,maxStep:0,maxResidual:0,minClearance:Infinity,maxClearance:0,switches:0,hairFrames:0});
   const before=stat(),after=stat();let prevOld=null,prevNew=null;
   function measure(out,frame,prev){
     const g=ground.solve(frame.pose,fk);check(!!g,"bounded root");const rest=fk(g.side,zero),point=fk(g.side,frame.pose),other=g.side==="L"?"R":"L",swing=fk(other,frame.pose),clear=fk(other,zero).y-swing.y-g.y;
     const residual=Math.hypot(point.x+g.x-rest.x,point.y+g.y-rest.y);
     check(residual<1e-9,"locked ankle");check(clear>=-1e-8,"ankle clearance");check(frame.face[4]===.7&&Math.abs(frame.hair)<=3,"independent speech/hair");
     out.frames++;out.maxX=Math.max(out.maxX,Math.abs(g.x));out.maxY=Math.max(out.maxY,Math.abs(g.y));out.maxResidual=Math.max(out.maxResidual,residual);out.minClearance=Math.min(out.minClearance,clear);out.maxClearance=Math.max(out.maxClearance,clear);if(Math.abs(frame.hair)>1e-6)out.hairFrames++;
     if(prev){out.maxStep=Math.max(out.maxStep,Math.hypot(g.x-prev.x,g.y-prev.y));if(g.side!==prev.side)out.switches++;}
     return g;
   }
   for(let n=0;n<=12*hz;n++){
     const t=n*1000/hz,opt={walking:true,autoBlink:true,face:[.2,-.3,0,0,.7]},f=old.step(t,opt),g=next.step(t,{...opt,balanced:true}),c=compat.step(t,opt);
     check(JSON.stringify(f)===JSON.stringify(c),"legacy exact");
     prevOld=measure(before,f,prevOld);prevNew=measure(after,g,prevNew);
   }
   check(after.maxX<before.maxX*.2&&after.maxY<before.maxY*.1,"root reduction");
   check(after.maxClearance>30&&after.switches>=15&&after.hairFrames>0,"gait preserved");
   let stopped;
   for(let n=1;n<=2*hz;n++)stopped=next.step(12000+n*1000/hz,{walking:false,balanced:true});
   check(!stopped.active&&Object.values(stopped.pose).every(x=>x===0)&&stopped.hair===0,"settled stop");
   const resumed=next.step(15000,{walking:true,balanced:true});check(Object.values(resumed.pose).every(x=>x===0),"gap reset");
   results.push({hz,before,after});
 }
 return {assertions,results};
}
test('RC135 balanced gait reduces root sway with exact calibrated support',()=>{const h=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8'),fixed=primary.repairIKConnectors(primary.repairDistalHierarchy(h));const i=fixed.indexOf('function footForwardKinematics('),j=fixed.indexOf('function footPlantSolve(',i),a=fixed.indexOf('const anchorDefaults='),b=fixed.indexOf('const anchors=',a);const fk=new Function(fixed.slice(a,b)+'const anchors=anchorDefaults;\n'+fixed.slice(i,j)+'\nreturn footForwardKinematics;')();assert.equal(checks(api,base,primary,ground,fk).assertions,22719);});
