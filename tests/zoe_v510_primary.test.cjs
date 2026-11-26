'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const runtime=require('../zoeos_ui/web/zoe-v510-primary.js');

test('stopping during a source repair checksum cannot resurrect the avatar',async()=>{
 const source=fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'));
 const repairs=runtime.repairAndVerifyIKConnectors ? [2,3] : [2];
 for(const delayedDigest of repairs){
  let signalDigest,releaseDigest;
  const digestStarted=new Promise(resolve=>{signalDigest=resolve;});
  const digestReleased=new Promise(resolve=>{releaseDigest=resolve;});
  let digests=0,frames=0,timers=0;
  const host={querySelector:()=>null,appendChild:()=>{frames++;}};
  const avatar={dataset:{rig:'painted-room-v0.4.2-recovery'}};
  const doc={documentElement:{dataset:{}},
   getElementById:id=>id==='zoePresence'?host:avatar,
   createElement:()=>({style:{},setAttribute(){},addEventListener(){},remove(){}})};
  const win={
   crypto:{getRandomValues:bytes=>crypto.randomFillSync(bytes),subtle:{
    digest:async(_algorithm,bytes)=>{
     if(++digests===delayedDigest){signalDigest();await digestReleased;}
     return crypto.createHash('sha256').update(new Uint8Array(bytes)).digest();
    }}},
   fetch:async()=>({ok:true,arrayBuffer:async()=>source}),
   ZoeV5MotionBridge:{},ZoeMotionRig:{},performance:{now:()=>0},
   addEventListener(){},removeEventListener(){},
   setInterval(){timers++;return 1;},setTimeout(){timers++;return 2;},
   clearInterval(){},clearTimeout(){}
  };
  const controller=runtime.start(win,doc);
  await digestStarted;
  controller.stop('pagehide');
  releaseDigest();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(frames,0,'stopped checksum stage '+delayedDigest+' must not append an iframe');
  assert.equal(timers,0,'stopped startup must not leave timers behind');
  assert.equal(controller.snapshot().frame,false);
  assert.equal(win.ZoeV510PrimaryStatus.recovery,true);
 }
});

test('full body keeps 700x1000 proportions at the original Zoe hit target',()=>{
 const fit=runtime.fitRect({left:100,top:150,width:140,height:200},1200,900);
 assert.deepEqual(fit,{left:100,top:150,width:140,height:200,scale:.2});
 assert.equal(runtime.fitRect(null,1200,900),null);
 assert.equal(runtime.fitRect({left:1,top:1,width:0,height:3},1200,900),null);
 const constrained=runtime.fitRect({left:100,top:20,width:300,height:300},95,500);
 assert.ok(Math.abs(constrained.width-95)<1e-9);
 assert.ok(constrained.scale>0);
 assert.ok(Math.abs(constrained.height - 95 * 1000 / 700) < 1e-9);
 assert.ok(Math.abs(constrained.top + constrained.height - 320) < 1e-9,
   'visible foot sole must remain at the original avatar bottom');
 assert.equal(constrained.left + constrained.width/2,250);
 const tallNarrow=runtime.fitRect({left:20,top:40,width:56,height:420},375,812);
 assert.equal(tallNarrow.width,56);
 assert.equal(tallNarrow.height,80);
 assert.equal(tallNarrow.top,380);
 assert.equal(tallNarrow.left,20);
 const heightLimited=runtime.fitRect({left:20,top:30,width:700,height:1000},1200,125);
 assert.equal(heightLimited.height,125);
 assert.equal(heightLimited.width,87.5);
 assert.equal(heightLimited.top,905);
 assert.equal(runtime.fitRect({left:1,top:1,width:100,height:100},0,400),null);
 assert.equal(runtime.fitRect({left:1,top:1,width:100,height:100},200,NaN),null);
});

test('actual main avatar HTML is exactly pinned original-source artwork',()=>{
 const location=path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html');
 const bytes=fs.readFileSync(location);
 assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),runtime.SOURCE_SHA256);
 const text=bytes.toString();
 assert.ok(text.includes('zoeos-primary-receiver'));
 assert.ok(text.includes('rgba(0, 0, 0, 0)')||text.includes('background:transparent!important'));
 assert.ok(text.includes('window.parent'));
 assert.ok(text.includes('evt.source !== window.parent'));
 assert.ok(text.includes('imgs.every(im=>im.complete && im.naturalWidth>0)'));
 assert.ok(!text.includes('allow-same-origin'));
});

test('production bootstrap retains legacy recovery and uses native-size iframe scaling',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/index.html'),'utf8');
 const css=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.css'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 const painted=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/integrated-rig.js'),'utf8');
 assert.ok(html.includes('<script src="/web/zoe-v510-primary.js"></script>'));
 assert.ok(html.includes('<link rel="stylesheet" href="/web/zoe-v510-primary.css">'));
 assert.ok(css.includes('html[data-zoe-avatar="v510"] #zoeWorldCanvas'));
 assert.ok(js.includes("frame.style.width=WIDTH+'px'"));
 assert.ok(js.includes("frame.style.transform='scale('"));
 assert.ok(js.includes("frame.setAttribute('sandbox','allow-scripts')"));
 assert.ok(js.includes("verifySource(win)"));
 assert.ok(js.includes('stop(\'primary_avatar_startup_timeout\')'));
 assert.ok(painted.includes('if (!window.ZoeV510PrimaryReady)'));
});
