'use strict';
/* Real ZoeOS movement → sandboxed v5.10 sprite canvas → rendered RGBA pixels.
 * Diagnostic only: no foot-quality pass threshold or production certification.
 */
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const probe=require('../../zoeos_ui/web/zoe-v510-rendered-sole-probe.js');

async function enablePerPoseCapture(page){
  await page.evaluate(()=>{
    window.__zoeSoleStream=[];
    window.addEventListener('message',event=>{
      const frame=document.querySelector('.zoe-v510-primary-frame');
      const data=event.data;
      if(!frame||event.source!==frame.contentWindow||!data
        ||data.channel!=='zoeos-primary-v510'||data.version!==1
        ||data.type!=='sole_pixel_sample')return;
      const snap=window.ZoeMotionRig?.snapshot?.();
      if(!snap?.ready)return;
      const side=data.support,raw=data.rendered;
      if(!['L','R'].includes(side)||!raw||typeof raw.valid!=='boolean')return;
      const rect=frame.getBoundingClientRect();
      const p=raw.center;
      const screenCenter=raw.valid&&p&&Number.isFinite(p.x)&&Number.isFinite(p.y)
        ?{x:Math.round((rect.left+p.x*rect.width/700)*100)/100,
          y:Math.round((rect.top+p.y*rect.height/1000)*100)/100}:null;
      const arr=window.__zoeSoleStream;
      if(arr.length>=1600)return;
      const foot=side==='L'?snap.pose?.left:snap.pose?.right;
      arr.push({index:arr.length,phase:snap.pose?.phase,
        moving:snap.motion?.status==='traveling'||snap.motion?.status==='stopping',
        position:snap.motion?.position,support:side,
        contact:foot?.contact===true,
        // Verify the authoritative planted world point does not change
        // within a supposedly continuous stance interval.
        worldFoot:foot?.world&&Number.isFinite(foot.world.x)
          &&Number.isFinite(foot.world.depth)
          ?{x:foot.world.x,y:foot.world.depth}:null,
        pixel:raw,screenCenter,correctionMode:data.correctionMode||null});
    });
  });
  const enabled=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(()=>window.ZoeV510SoleProbe?.enableCapture(true)===true);
  assert.equal(enabled,true,'source iframe opt-in pixel stream must be available');
}
async function main(){
 const output=path.resolve(process.env.ZOE_SOLE_REPORT_DIR||'artifacts/zoe-v510-sole-pixels');
 fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,args:['--disable-dev-shm-usage'],
   ...(process.env.ZOEOS_BROWSER_EXECUTABLE
     ? {executablePath:process.env.ZOEOS_BROWSER_EXECUTABLE} : {})});
 const samples=[],errors=[];
 try{
   const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
   page.on('pageerror',e=>errors.push(String(e).slice(0,220)));
   const load=await page.goto('http://127.0.0.1:8876/',{waitUntil:'domcontentloaded',timeout:45000});
   assert.ok(load?.ok(),'local ZoeOS UI must be available');
   await page.locator('#zoeStage').scrollIntoViewIfNeeded();
   await page.waitForFunction(()=>window.ZoeV510PrimaryStatus?.ready===true&&
      window.ZoeMotionRig?.snapshot?.().ready===true,undefined,{timeout:70000});
   await enablePerPoseCapture(page);
   for(const goal of [{x:.74,depth:.23},{x:.22,depth:.23},{x:.76,depth:.23},
                      {x:.23,depth:.23}]){
     await page.evaluate(g=>{void window.ZoeMotionRig.moveToPoint(g,{gait:'walk',pace:1});},goal);
     await page.waitForFunction(goal=>{
       const s=window.ZoeMotionRig?.snapshot?.();
       return s?.ready&&!s.pendingDestination && s.motion?.position &&
         Math.hypot(s.motion.position.x-goal.x,s.motion.position.depth-goal.depth)<.016;
     },goal,{timeout:35000});
     await page.waitForTimeout(220);
   }
   samples.push(...await page.evaluate(()=>window.__zoeSoleStream.slice()));
   await page.screenshot({path:path.join(output,'movement-evidence.png'),fullPage:false});
   await page.close();
 }finally{await browser.close();}
 const metrics=probe.summarise(samples);
 const modeCounts={};
 for(const s of samples)modeCounts[s.correctionMode||s.pixel?.reason||'unknown']=
   (modeCounts[s.correctionMode||s.pixel?.reason||'unknown']||0)+1;
 const report={schema:'zoeos.visible-sole-pixels.v1',test:'real ZoeOS navigation with v5.10 primary artwork',
   runType:'diagnostic_only',productionFootQualityApproved:false,
   sampling:'opt_in_source_frame_pose_messages_not_serial_browser_poll',
   measurementKind:'lower opaque-band centroid of composited rendered foot ROI',
   gaitGoals:4,sampledFrames:samples.length,modeCounts,browserErrors:errors,
   metrics,
   limitations:[
     'This ROI can overlap the other leg; confidence and lost-track frames are reported',
     'The lower coloured-pixel band is not a manually verified anatomical sole landmark',
     'A comparison against the same motion path with correction disabled is still required',
     'Reported CSS screen-space drift is meaningful only within uninterrupted support runs'
   ],samples};
 fs.writeFileSync(path.join(output,'visible-sole-drift.json'),JSON.stringify(report,null,2)+'\n');
 console.log('Zoe v5.10 rendered foot pixel audit',JSON.stringify({
    frames:report.sampledFrames,metrics:report.metrics,modeCounts,browserErrors:errors.slice(0,3)
 },null,2));
 assert.ok(samples.length>=16,'must have recorded real avatar pose frames');
 assert.ok(!errors.length,'browser page JS should not throw');
 assert.ok(samples.some(s=>s.pixel?.valid),'at least one real foot pixel sample required');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
