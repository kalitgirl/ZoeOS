'use strict';
/* Real ZoeOS movement → sandboxed v5.10 sprite canvas → rendered RGBA pixels.
 * Diagnostic only: no foot-quality pass threshold or production certification.
 */
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const probe=require('../../zoeos_ui/web/zoe-v510-rendered-sole-probe.js');

async function collectFrame(page,index){
  const state=await page.evaluate(()=>{
    const snap=window.ZoeMotionRig?.snapshot?.();
    return snap ? {ready:snap.ready,phase:snap.pose?.phase,
      moving:snap.motion?.status==='traveling'||snap.motion?.status==='stopping',
      contacts:{L:snap.pose?.left?.contact===true,R:snap.pose?.right?.contact===true},
      position:snap.motion?.position,pending:!!snap.pendingDestination} : null;
  });
  if(!state?.ready)return {index,contact:false,reason:'controller_not_ready'};
  const host=page.locator('.zoe-v510-primary-frame');
  const rect=await host.boundingBox();
  if(!rect||rect.width<10)return {index,contact:false,reason:'iframe_unavailable'};
  let measured;
  try{
    measured=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
      .evaluate(canvas=>{
        const metric=window.ZoeV510FootLockMetrics;
        const side=metric?.support;
        const bridge=window.ZoeV510FootLock, analyser=window.ZoeV510SoleProbe;
        if(!bridge||!analyser||!['L','R'].includes(side))
          return {reason:'rendered_probe_or_contact_not_ready'};
        const ankle=footForwardKinematics(side,vals);
        const proxy=bridge.soleProxy(side,vals,ankle);
        const shift=appliedRootOffset();
        const predicted={x:proxy.x+shift.x,y:proxy.y+shift.y};
        return {support:side,pixel:analyser.sample(canvas.getContext('2d'),predicted),
                correctionMode:metric.mode,residualProxyPx:metric.residualPx};
      });
  }catch(e){return {index,contact:false,reason:'frame_read_error',error:String(e).slice(0,180)};}
  const support=measured.support;
  const screenCenter=measured.pixel?.valid?{
    x:Math.round((rect.x+measured.pixel.center.x*rect.width/700)*100)/100,
    y:Math.round((rect.y+measured.pixel.center.y*rect.height/1000)*100)/100
  }:null;
  return {index,phase:state.phase,moving:state.moving,
    position:state.position,support,contact:!!state.contacts[support],
    pixel:measured.pixel||{valid:false,reason:measured.reason},
    screenCenter,correctionMode:measured.correctionMode||null,
    residualProxyPx:measured.residualProxyPx??null};
}
async function main(){
 const output=path.resolve(process.env.ZOE_SOLE_REPORT_DIR||'artifacts/zoe-v510-sole-pixels');
 fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,args:['--disable-dev-shm-usage']});
 const samples=[],errors=[];
 try{
   const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
   page.on('pageerror',e=>errors.push(String(e).slice(0,220)));
   const load=await page.goto('http://127.0.0.1:8876/',{waitUntil:'domcontentloaded',timeout:45000});
   assert.ok(load?.ok(),'local ZoeOS UI must be available');
   await page.locator('#zoeStage').scrollIntoViewIfNeeded();
   await page.waitForFunction(()=>window.ZoeV510PrimaryStatus?.ready===true&&
      window.ZoeMotionRig?.snapshot?.().ready===true,undefined,{timeout:70000});
   let index=0;
   for(const goal of [{x:.74,depth:.23},{x:.22,depth:.23},{x:.76,depth:.23},
                      {x:.23,depth:.23}]){
     await page.evaluate(g=>{void window.ZoeMotionRig.moveToPoint(g,{gait:'walk',pace:1});},goal);
     for(let i=0;i<50;i++){
       await page.waitForTimeout(80);
       samples.push(await collectFrame(page,index++));
       const done=await page.evaluate(()=>{
         const s=window.ZoeMotionRig?.snapshot?.();
         return !s?.pendingDestination && !['traveling','stopping'].includes(s?.motion?.status);
       });
       if(done&&i>8)break;
     }
   }
   await page.screenshot({path:path.join(output,'movement-evidence.png'),fullPage:false});
   await page.close();
 }finally{await browser.close();}
 const metrics=probe.summarise(samples);
 const modeCounts={};
 for(const s of samples)modeCounts[s.correctionMode||s.pixel?.reason||'unknown']=
   (modeCounts[s.correctionMode||s.pixel?.reason||'unknown']||0)+1;
 const report={schema:'zoeos.visible-sole-pixels.v1',test:'real ZoeOS navigation with v5.10 primary artwork',
   runType:'diagnostic_only',productionFootQualityApproved:false,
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
 assert.ok(samples.length>=16,'must have recorded real runtime steps');
 assert.ok(!errors.length,'browser page JS should not throw');
 assert.ok(samples.some(s=>s.pixel?.valid),'at least one real foot pixel sample required');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
