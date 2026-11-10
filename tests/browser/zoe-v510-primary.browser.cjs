'use strict';
/* Browser acceptance for the actual new Zoe v5.10 main-avatar visual path. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');

(async () => {
 const browser=await chromium.launch({headless:true,args:['--disable-dev-shm-usage']});
 try {
   const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'no-preference'});
   const errs=[];
   page.on('pageerror',error=>errs.push(String(error)));
   const response=await page.goto('http://127.0.0.1:8876/',{waitUntil:'domcontentloaded',timeout:45000});
   assert.ok(response?.ok(), 'ZoeOS web UI must load');
   await page.waitForFunction(() => document.documentElement.dataset.zoeAvatar === 'v510'
     && window.ZoeV510PrimaryStatus?.ready === true,undefined,{timeout:70000});
   const report=await page.evaluate(()=>{
      const frame=document.querySelector('.zoe-v510-primary-frame');
      const rect=frame?.getBoundingClientRect();
      const old= document.getElementById('zoeWorldCanvas');
      const snap=window.ZoeMotionRig?.snapshot?.();
      return {
        frameLoaded:!!frame && frame.src.endsWith('/assets/zoe-v510-primary.html'),
        contactLockScript:!!frame && frame.srcdoc.includes('<script src="/web/zoe-v510-foot-lock.js"></script>'),
        sandbox:frame?.getAttribute('sandbox'),
        rect:rect ? {width:rect.width,height:rect.height} : null,
        oldHidden:old && getComputedStyle(old).visibility === 'hidden',
        newRig:document.getElementById('zoeAvatar')?.dataset.rig,
        ready:snap?.ready === true,
        primary:window.ZoeV510PrimaryStatus,
      };
   });
   assert.equal(report.frameLoaded,true);
   assert.equal(report.contactLockScript,true,'source-verified iframe must include the isolated foot-lock adapter');
   assert.equal(report.sandbox,'allow-scripts');
   assert.ok(report.rect.width>30 && report.rect.height>40);
   assert.ok(Math.abs(report.rect.width/report.rect.height-.7)<.025,'full-body ratio is 700:1000');
   assert.equal(report.oldHidden,true,'retired painted avatar must be hidden');
   assert.equal(report.newRig,'zoe-v510-primary');
   assert.equal(report.ready,true);
   assert.equal(report.primary.ready,true);
   console.log('Primary Zoe v5.10 browser acceptance:',JSON.stringify(report));
   // Verify the actual source-art receiver, not just parent-side unit math.
   // Opaque srcdoc frames cannot be inspected from page context; Playwright
   // evaluates inside the frame without weakening its allow-scripts sandbox.
   await page.waitForTimeout(1000);
   const contact=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(() => window.ZoeV510FootLockMetrics || null);
   assert.ok(contact,'v5.10 source renderer must consume stance data');
   assert.ok(['contact_only','projected_sole_proxy'].includes(contact.mode));
   if(contact.mode==='projected_sole_proxy'){
     assert.ok(Number.isFinite(contact.desiredErrorPx));
     assert.ok(Number.isFinite(contact.residualPx));
     assert.ok(contact.residualPx>=0);
   }
   console.log('Projected sole calibration:',JSON.stringify(contact));

   // Verify the previous avatar returns if the new primary source is absent.
   const blocked=await browser.newPage({viewport:{width:1280,height:820}});
   await blocked.route('**/assets/zoe-v510-primary.html',r=>r.abort());
   await blocked.goto('http://127.0.0.1:8876/',{waitUntil:'domcontentloaded',timeout:45000});
   await blocked.waitForFunction(() => window.ZoeV510PrimaryStatus?.recovery === true,undefined,{timeout:70000});
   const recovery=await blocked.evaluate(()=>({
      status:window.ZoeV510PrimaryStatus,
      primary:document.documentElement.dataset.zoeAvatar,
      renderer:document.getElementById('zoeAvatar')?.dataset.rig,
   }));
   assert.equal(recovery.primary,undefined);
   assert.equal(recovery.status.ready,false);
   console.log('Missing artwork recovery:',JSON.stringify(recovery));
   if(errs.length) console.log('Browser page errors:',errs.slice(0,3));
   await blocked.close();
   await page.close();
 } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
