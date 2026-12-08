const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-digit-contact-review.js'),skeleton=require('../zoeos_ui/web/zoe-five-digit-review.js'),author=require('../zoeos_ui/web/zoe-digit-authoring-review.js'),occlusion=require('../zoeos_ui/web/zoe-digit-occlusion-review.js');
function checks(api,skeleton,author,occlusion){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const seg=(id,a,b,radius=.1)=>({id,digit:id,index:0,a,b,radius});
 const a=seg('a',[-1,0,0],[1,0,0]),b=seg('b',[0,-1,1],[0,1,1]),c=seg('c',[0,-1,0],[0,1,0]),d=seg('d',[-1,0,.2],[1,0,.2]),e=seg('e',[2,0,0],[2,0,0]);
 check(Math.abs(api.closest(a,b).distance-1)<1e-12,"skew crossing");check(Math.abs(api.closest(a,c).gap+.2)<1e-12,"penetration");check(Math.abs(api.closest(a,d).gap)<1e-12,"parallel tangent");check(Math.abs(api.closest(a,e).distance-1)<1e-12,"degenerate point");check(Math.abs(api.closest(e,a).distance-1)<1e-12,"symmetry");
 const results=[],rest=skeleton.neutral();
 for(const name of ['open','point','grasp','pinch']){
   const original=skeleton.preset(name),old=api.evaluate(skeleton,author,occlusion,original),next=name==='pinch'?api.solvePinch(skeleton,author,occlusion,original):api.safePreset(skeleton,author,occlusion,name);
   check(skeleton.valid(next.pose),"joint limits");check(old.tested===95&&old.excluded===10,"pair count");check(next.accepted&&next.report.safe,"safe candidate "+name+" "+JSON.stringify(next.report));
   if(name==='pinch')check(next.report.pinchContact,"surface contact");
   if(name==='point'||name==='grasp')for(const n of skeleton.names.slice(1))check(JSON.stringify(next.pose[n])===JSON.stringify(original[n]),"finger pose retained");
   const mirror=api.evaluate(skeleton,author,occlusion,next.pose,'R');check(Math.abs(mirror.minGap-next.report.minGap)<1e-12&&Math.abs(mirror.tipGap-next.report.tipGap)<1e-12,"mirror");
   const transition=api.sampledTransition(skeleton,author,occlusion,rest,next.pose,120);
   check(transition.samples===121&&!transition.continuousCertified,"sample only");
   results.push({name,before:{collisions:old.collisions.length,maxPenetration:old.maxPenetration,tipGap:old.tipGap},after:{collisions:next.report.collisions.length,minGap:next.report.minGap,tipGap:next.report.tipGap},evaluations:next.evaluations,transition});
 }
 let rejected=false;try{api.closest(a,{...b,radius:NaN})}catch(e){rejected=true}check(rejected,"invalid radius");
 return {assertions,results};
}
test('RC150 finite radius finger contacts and constrained presets',()=>assert.equal(checks(api,skeleton,author,occlusion).assertions,35));
