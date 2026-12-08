const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const api=require('../zoeos_ui/web/zoe-expression-candidate.js'),main=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api){
 let t=0,n=0;const check=(v,m)=>{if(!v)throw Error(m);n++},m=api.createConversationMood(()=>t);
 const step=(ms,activity,enabled=true)=>{t=ms;return m.step(activity,enabled)};
 check(step(0,'listening').brows.every(x=>x===0),"first neutral");
 let f=step(80,'listening');check(f.brows[0]>f.brows[1]&&f.brows[1]>0,"listening curiosity");
 check(m.report('concerned'),"affect accepted");
 f=step(160,'speaking');check(f.brows.every(x=>x>0)&&f.expression[2]<0,"speech concern");
 check(!m.report('unknown'),"unknown clears");
 for(let i=3;i<20;i++)f=step(i*80,'thinking');
 check(f.brows.every(x=>x<0),"focused thinking");
 check(m.report('playful'),"playful accepted");
 for(let i=20;i<45;i++)f=step(i*80,'speaking');
 check(f.expression[2]>0&&f.expression[2]<.55*.35+.0001,"speech attenuation");
 check(step(3600,'speaking',false).expression.every(x=>x===0),"disabled neutral");
 check(step(3680,'idle').brows.every(x=>x===0),"no stale affect");
 check(m.report('excited'),"excited accepted");
 for(let i=47;i<=108;i++)f=step(i*80,'idle');
 const before=f.expression[2];check(before>.29,"affect before expiry");
 f=step(8720,'idle');check(f.expression[2]>0&&f.expression[2]<before,"expiry fades");
 for(let i=110;i<=126;i++)f=step(i*80,'idle');
 check(f.expression[2]<.001,"affect settles");
 check(step(11000,'working').brows.every(x=>x===0),"gap reset");
 check(step(11080,'working').brows.every(x=>x<0),"resume focus");
 m.clear();check(step(11160,'idle').expression.every(x=>x===0),"clear");
 check(m.report('playful'),"new affect");step(11240,'idle');check(step(100,'idle').expression.every(x=>x===0),"clock rollback");
 return n;
}
function receiverChecks(api,main,staged){
 const marker='<script id="zoeos-primary-receiver">',src=staged.slice(staged.indexOf(marker)+marker.length,staged.indexOf('</script>',staged.indexOf(marker)));
 let handle,time=100,queue=[],messages=[],n=0;const check=(v,m)=>{if(!v)throw Error(m);n++};const parent={postMessage(x){messages.push(x)}},win={parent,addEventListener(k,f){handle=f}};
 const run=new Function("window","performance","setTimeout","validFace","validHair","validHeadRoll","globalThis",`let registeredFaceState=null,registeredHairAngle=0,registeredHeadRoll=0,liveExpressionState=[0,0,0,0],liveBrows=[0,0];const imgs=Array.from({length:17},()=>({complete:true,naturalWidth:136})),vals={},draws=[];function draw(){draws.push({face:registeredFaceState?.slice()??null,expression:liveExpressionState.slice(),brows:liveBrows.slice()});}${src}\nreturn draws;`);
 const draws=run(win,{now:()=>time},f=>queue.push(f),main.validFace,main.validHair,main.validHeadRoll,{ZoeExpressionCandidate:api});queue.shift()();
 const token='a'.repeat(24),pose=Object.fromEntries(['sl','el','sr','er','hl','kl','hr','kr'].map(k=>[k,0]));const send=(x,source=parent)=>{time+=80;handle({source,data:{channel:main.CHANNEL,version:1,token,...x}})};
 send({type:'init'});check(messages.at(-1).expressionReady===true,"readiness");
 send({type:'pose',pose,face:[0,0,1,0,.8],expression:[.1,.2,.3,.4],brows:[.5,-.5]});
 check(draws.at(-1).face[4]===.8&&draws.at(-1).face[2]===1&&draws.at(-1).expression[3]===.4&&draws.at(-1).brows[0]===.5,"composition");
 const before=draws.length;send({type:'pose',pose,face:[0,0,0,0,0],expression:[1,1,1,1]},{});check(draws.length===before,"unauthorized");
 send({type:'pose',pose,face:[0,0,0,0,.9],expression:[1,2,0,0],brows:[NaN,0]});check(!draws.at(-1).expression.some(Boolean)&&!draws.at(-1).brows.some(Boolean)&&draws.at(-1).face[4]===.9,"invalid fallback");
 send({type:'pose',pose,face:null,expression:[1,1,1,1],brows:[1,1]});check(!draws.at(-1).expression.some(Boolean)&&!draws.at(-1).brows.some(Boolean),"neutral");
 return n;
}
test('conversation affect lease, activity mapping and interruption',()=>assert.equal(checks(api),19));
test('sandbox receiver preserves independent facial channels',()=>{const get=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const html=get('zoeos_ui/assets/zoe-v510-primary.html'),face=get('zoeos_ui/assets/zoe-registered-face.js');const staged=api.attachLive(main.attachHeadRoll(main.attachRearHair(main.attachRegisteredFace(main.repairIKConnectors(main.repairDistalHierarchy(html)),face))));assert.equal(receiverChecks(api,main,staged),5);});
