'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const lock=require('../zoeos_ui/web/zoe-v510-foot-lock.js');
const targets=require('../zoeos_ui/web/zoe-v510-foot-targets.js');
const zero={sl:0,el:0,sr:0,er:0,hl:0,kl:0,hr:0,kr:0};
const near=(a,b,epsilon=.02)=>assert.ok(Math.abs(a-b)<epsilon,`expected ${a} near ${b}`);

test('pixel-verified foot sole proxies sit beneath anatomical ankle pivots',()=>{
 const left=lock.soleProxy('L',zero,{x:300,y:890});
 const right=lock.soleProxy('R',zero,{x:400,y:890});
 near(left.x,300.33);near(left.y,944.6);
 near(right.x,394.81);near(right.y,946.76);
 assert.equal(lock.soleProxy('z',zero,{x:300,y:890}),null);
 assert.equal(lock.soleProxy('L',{...zero,hl:NaN},{x:300,y:890}),null);
});
test('foot angles rotate ankle-to-sole offset instead of targeting the ankle directly',()=>{
 const posed={...zero,hl:45,kl:15};
 const proxy=lock.soleProxy('L',posed,{x:290,y:900});
 near(proxy.x,290+.33*.5-54.6*Math.sqrt(3)/2);
 near(proxy.y,900+.33*Math.sqrt(3)/2+54.6*.5);
});
test('world-projected sole correction converges gradually and clamps unreachable targets',()=>{
 const raw={x:300,y:890}, proxy=lock.soleProxy('L',zero,raw);
 const target={x:proxy.x+25,y:proxy.y};
 let prior={x:0,y:0},results=[];
 for(let i=0;i<5;i++){
   const r=lock.rootForProjectedSole(raw,proxy,target,prior);
   results.push(r);
   assert.ok(Math.hypot(r.offset.x-prior.x,r.offset.y-prior.y)<=7.001);
   assert.ok(Math.hypot(r.offset.x,r.offset.y)<=36.001);
   prior=r.offset;
 }
 near(results.at(-1).offset.x,25);
 near(results.at(-1).residualPx,0);
 assert.equal(results.at(-1).saturated,false);
 const far=lock.rootForProjectedSole(raw,proxy,{x:proxy.x+500,y:proxy.y},{x:36,y:0});
 assert.equal(far.saturated,true);
 assert.ok(far.residualPx>450);
 assert.equal(lock.rootForProjectedSole(raw,proxy,{x:Infinity,y:0}),null);
});
test('target message validates BOTH contacts and finite coordinates and stays private',()=>{
 const t={left:{contact:true,point:{x:300,y:944}},
          right:{contact:false,point:{x:400,y:950}}};
 assert.equal(lock.validProjectedTargets(t,{left:true,right:false}),true);
 assert.equal(targets.validTargets(t),true);
 assert.equal(lock.validProjectedTargets(t,{left:false,right:false}),false);
 assert.equal(lock.validProjectedTargets({...t,right:{contact:false,point:{x:Infinity,y:900}}},{left:true,right:false}),false);
 assert.equal(lock.validProjectedTargets({...t,right:{contact:false,point:{x:2000,y:900}}},{left:true,right:false}),false);
});
test('new parent-to-frame path sends projectable sole targets and retains fallback',()=>{
 const primary=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 const html=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/index.html'),'utf8');
 assert.ok(html.indexOf('/web/zoe-v510-foot-targets.js')>=0);
 assert.ok(html.indexOf('/web/zoe-v510-foot-targets.js')<html.indexOf('/web/zoe-v510-primary.js'));
 assert.ok(primary.includes('ZoeV510FootTargets.targets(snap,frameRect,win.ZoeCharacter.project)'));
 assert.ok(primary.includes('token,pose,contacts,targets'));
 const adapter=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-foot-lock.js'),'utf8');
 assert.ok(adapter.includes("mode:'contact_only'"));
 assert.ok(adapter.includes("mode:'projected_sole_proxy'"));
});
