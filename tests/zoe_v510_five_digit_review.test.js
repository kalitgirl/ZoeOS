const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-five-digit-review.js');
function checks(api){
 let assertions=0,poses=0,segments=0,targets=0,maxLengthError=0,maxTargetError=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++},dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i])),defs=api.specification(),names=api.names;
 const neutral=api.neutral(),base=api.forward(neutral);
 for(const n of names)for(let i=0;i<=20;i++){
   const p=api.neutral(),d=defs[n];p[n].spread=d.spread[0]+(d.spread[1]-d.spread[0])*i/20;p[n].flex=d.flex.map((x,j)=>x*((i+j*3)%21)/20);
   check(api.valid(p),"valid pose");const L=api.forward(p,'L'),R=api.forward(p,'R');poses++;
   for(const k of names){
     check(L[k][0].every((x,j)=>x===base[k][0][j]),"fixed base");
     if(k!==n)check(JSON.stringify(L[k])===JSON.stringify(base[k]),"digit isolation");
     for(let j=0;j<4;j++){
       check(L[k][j][0]===-R[k][j][0]&&L[k][j][1]===R[k][j][1]&&L[k][j][2]===R[k][j][2],"mirror");
       if(j){const e=Math.abs(dist(L[k][j],L[k][j-1])-defs[k].lengths[j-1]);check(e<1e-12,"bone length");maxLengthError=Math.max(maxLengthError,e);segments++;}
     }
   }
 }
 for(const n of names)for(const side of ['L','R'])for(const f of [.2,.45,.65]){
   const p=api.neutral();p[n].flex=defs[n].flex.map(v=>v*f);p[n].spread=defs[n].rest;
   const target=api.forward(p,side)[n][3],r=api.solveTip(n,target,neutral,side);
   check(api.valid(r.pose),"IK bounds");check(r.reached,"reachable target "+n+" "+r.error);maxTargetError=Math.max(maxTargetError,r.error);targets++;
   for(const k of names)if(k!==n)check(JSON.stringify(r.pose[k])===JSON.stringify(neutral[k]),"IK isolation");
 }
 const pinch=api.solvePinch(api.preset('grasp'));check(pinch.reached,"pinch "+pinch.error);check(api.valid(pinch.pose),"pinch bounds");
 const unreachable=api.solveTip('index',[5,5,5]);check(!unreachable.reached&&unreachable.error>1,"unreachable target");
 for(const n of ['open','point','grasp','pinch'])check(api.valid(api.preset(n)),"preset");
 const bad=api.neutral();bad.index.flex[0]=999;check(!api.valid(bad),"limit rejection");
 return {assertions,poses,segments,targets,maxLengthError,maxTargetError,pinchError:pinch.error,pinchEvaluations:pinch.evaluations,unreachableError:unreachable.error};
}
test('RC145 independent five digit FK, bounded fingertip IK and pinch proxy',()=>assert.equal(checks(api).assertions,4913));
