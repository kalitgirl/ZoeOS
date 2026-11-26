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

   const anatomy=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(()=> {
       const api=window.ZoeV510AnatomicalJoints;
       if(!api||!window.__zoeAnatomicalJointAttached)return {loaded:false};
       const knee=()=>ctx.getImageData(267,658,70,83).data;
       const face=()=>ctx.getImageData(307,145,73,45).data;
       window.ZoeV510AnatomicalJointsSetEnabled(false);draw();
       const originalKnee=knee(),originalFace=face();
       window.ZoeV510AnatomicalJointsSetEnabled(true);draw();
       const refinedKnee=knee(),refinedFace=face();
       let changedKnee=0,changedFace=0;
       for(let i=0;i<originalKnee.length;i+=4)
         if(Math.abs(originalKnee[i]-refinedKnee[i])
            +Math.abs(originalKnee[i+1]-refinedKnee[i+1])
            +Math.abs(originalKnee[i+2]-refinedKnee[i+2])>5)changedKnee++;
       for(let i=0;i<originalFace.length;i+=4)
         if(originalFace[i]!==refinedFace[i]
           ||originalFace[i+1]!==refinedFace[i+1]
           ||originalFace[i+2]!==refinedFace[i+2])changedFace++;
       return {loaded:true,changedKnee,changedFace,
         metrics:window.ZoeV510AnatomicalJointMetrics};
     });
   assert.equal(anatomy.loaded,true,'source rig must attach reversible joint correction');
   assert.equal(anatomy.metrics.mode,'ok');
   assert.equal(anatomy.metrics.jointCount,13);
   assert.ok(anatomy.changedKnee>30,'actual knee art must differ between old and softened rendering');
   assert.equal(anatomy.changedFace,0,'head and facial identity pixels must stay untouched');
   console.log('Reference-aligned joint continuity:',JSON.stringify(anatomy));

   const attachment=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(()=>{
       const p={sl:20,sr:-18,el:38,er:-32,hl:16,hr:-12,kl:34,kr:-30};
       const original={...vals};
       const ik=document.getElementById('fullLegIKEnabled');
       const wasIK=ik.checked;
       const lock=document.getElementById('applyFootLock');
       const wasLock=lock?.checked;
       const previousWalk=currentWalkFootState;
       if(lock)lock.checked=false;
       ik.checked=false;
       currentWalkFootState=null;
       Object.assign(vals,p);draw();
       const rotate=(base,offset,deg)=>{
         const a=deg*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
         return {x:base.x+offset.x*c-offset.y*s,
                 y:base.y+offset.x*s+offset.y*c};
       };
       const positions={};
       for(const side of ['L','R']){
         const suffix=side.toLowerCase();
         const hip=anchors['hip'+side],knee=anchors['knee'+side],
               ankle=anchors['ankle'+side];
         const shoulder=anchors['shoulder'+side],elbow=anchors['elbow'+side],
               wrist=anchors['wrist'+side];
         const kneeNow=rotate(hip,{x:knee.x-hip.x,y:knee.y-hip.y},p['h'+suffix]);
         positions['ankle'+side]=rotate(kneeNow,{x:ankle.x-knee.x,y:ankle.y-knee.y},
           p['h'+suffix]+p['k'+suffix]);
         const elbowNow=rotate(shoulder,{x:elbow.x-shoulder.x,y:elbow.y-shoulder.y},
           p['s'+suffix]);
         positions['wrist'+side]=rotate(elbowNow,{x:wrist.x-elbow.x,y:wrist.y-elbow.y},
           p['s'+suffix]+p['e'+suffix]);
       }
       const alphaRatio=point=>{
         let visible=0,total=0;
         for(let dy=-12;dy<=12;dy++)for(let dx=-12;dx<=12;dx++){
           if(dx*dx+dy*dy>144)continue;
           const x=Math.round(point.x+dx),y=Math.round(point.y+dy);
           if(x<0||y<0||x>=700||y>=1000)continue;
           total++;
           if(ctx.getImageData(x,y,1,1).data[3]>120)visible++;
         }
         return total?Math.round(1000*visible/total)/1000:0;
       };
       const ratios=Object.fromEntries(Object.entries(positions)
         .map(([key,point])=>[key,alphaRatio(point)]));
       Object.assign(vals,original);
       ik.checked=wasIK;
       if(lock)lock.checked=wasLock;
       currentWalkFootState=previousWalk;
       draw();
       return ratios;
     });
   for(const side of ['L','R']){
     assert.ok(attachment['ankle'+side]>.95,
       'rendered ankle must stay connected to moved calf: '+side+' '+JSON.stringify(attachment));
     assert.ok(attachment['wrist'+side]>.82,
       'rendered hand must stay connected to moved forearm: '+side+' '+JSON.stringify(attachment));
   }
   console.log('Parent-local wrist/ankle attachment alpha:',JSON.stringify(attachment));

   // The existing source leg IK may move a knee relative to the original
   // angle-only animation. Check source *connectors* and the smoothing
   // addon use exactly the same solved centres as the rendered thigh/calf.
   const solvedSeams=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(()=>{
       const wasPose={...vals};
       const wasWalking=currentWalkFootState;
       const wasContact=contactStanceAnchor;
       const ik=document.getElementById('fullLegIKEnabled');
       const wasIK=ik.checked;
       const max=document.getElementById('contactMaxCorrection');
       const oldMax=max.value;
       const lock=document.getElementById('applyFootLock');
       const wasLock=lock.checked;
       const pose={sl:18,sr:-18,el:32,er:-34,hl:31,hr:-28,kl:44,kr:-38};
       lock.checked=false;
       ik.checked=true;
       max.value='30';
       currentWalkFootState={walking:true,support:'L',phase:.25,stanceProgress:.3};
       Object.assign(vals,{sl:0,sr:0,el:0,er:0,hl:0,hr:0,kl:0,kr:0});
       resetContactStabilizer();draw();
       Object.assign(vals,pose);draw();
       const actual=window.ZoeV510LegRenderPose;
       const connector=activeConnectors.find(c=>c.name==='kneeL');
       const hip=proximalConnectorData.find(c=>c.name==='hipL');
       const rawKnee={x:anchors.hipL.x
          +(anchors.kneeL.x-anchors.hipL.x)*Math.cos(rad('hl'))
          -(anchors.kneeL.y-anchors.hipL.y)*Math.sin(rad('hl')),
         y:anchors.hipL.y
          +(anchors.kneeL.x-anchors.hipL.x)*Math.sin(rad('hl'))
          +(anchors.kneeL.y-anchors.hipL.y)*Math.cos(rad('hl'))};
       const smoothed=window.ZoeV510AnatomicalJoints.composeCenters(
         anchors,vals,{x:0,y:0},actual);
       const smootherKnee=smoothed.find(j=>j.name==='kneeL')?.center;
       const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
       const result={
         actualKnee:actual?.L?.knee,
         rawToActual:distance(rawKnee,actual.L.knee),
         connectorToActual:distance(connector.center,actual.L.knee),
         smootherToActual:distance(smootherKnee,actual.L.knee),
         hipAngleResidual:Math.abs(hip.angleRadians-actual.L.upperAngle),
         ikWasOn:wasIK
       };
       Object.assign(vals,wasPose);
       ik.checked=wasIK;
       max.value=oldMax;
       lock.checked=wasLock;
       currentWalkFootState=wasWalking;
       contactStanceAnchor=wasContact;
       draw();
       return result;
     });
   assert.ok(solvedSeams.rawToActual>15,
     'contact correction must genuinely move the solved knee for this test');
   assert.ok(solvedSeams.connectorToActual<.01,
     'textured knee connector must follow the rendered IK knee');
   assert.ok(solvedSeams.smootherToActual<.01,
     'anatomical shading pass must follow the rendered IK knee');
   assert.ok(solvedSeams.hipAngleResidual<.001,
     'textured hip connector must follow actual solved thigh angle');
   console.log('IK-accurate knee/hip connectors:',JSON.stringify(solvedSeams));

   const textured=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(()=>{
       const art=window.ZoeV510LegTextureExtensions;
       if(!art||!window.__zoeLegExtensionsAttached)return {attached:false};
       const old={...vals},oldIK=document.getElementById('fullLegIKEnabled').checked;
       const lock=document.getElementById('applyFootLock'),oldLock=lock.checked;
       const ik=document.getElementById('fullLegIKEnabled');
       const oldWalk=currentWalkFootState;
       let rest=null,bent=null;
       try{
         ik.checked=false;lock.checked=false;currentWalkFootState=null;
         window.ZoeV510LegExtensionsSetEnabled(false);
         const patches=new Map(art.PLANS.map(plan=>[plan.name,
           art.buildPatch(imgs[plan.index],layers[plan.index],plan,document)]));
         if(patches.size!==6||[...patches.values()].some(p=>!p||p.filled<30))
           return {attached:true,validPatches:false};
         const audit=pose=>{
           Object.assign(vals,{sl:0,sr:0,el:0,er:0,...pose});draw();
           const before=ctx.getImageData(0,0,700,1000).data;
           const result=art.renderUnderlays(ctx,patches,anchors,
             window.ZoeV510LegRenderPose,{x:0,y:0});
           const after=ctx.getImageData(0,0,700,1000).data;
           let changed=0,added=0,face=0,alphaLost=0;
           for(let y=0;y<1000;y++)for(let x=0;x<700;x++){
             const i=(y*700+x)*4;
             const different=before[i]!==after[i]||before[i+1]!==after[i+1]
               ||before[i+2]!==after[i+2]||before[i+3]!==after[i+3];
             if(different){changed++;if(y<390)face++;}
             if(before[i+3]<10&&after[i+3]>10)added++;
             if(after[i+3]<before[i+3])alphaLost++;
           }
           return {result,changed,added,face,alphaLost};
         };
         rest=audit({hl:0,hr:0,kl:0,kr:0});
         bent=audit({hl:30,hr:-22,kl:45,kr:-38});
         return {attached:true,validPatches:true,rest,bent};
       }finally{
         Object.assign(vals,old);ik.checked=oldIK;lock.checked=oldLock;
         currentWalkFootState=oldWalk;
         window.ZoeV510LegExtensionsSetEnabled(true);draw();
       }
     });
   assert.equal(textured.attached,true,'new independent layer overlay must load');
   assert.equal(textured.validPatches,true,'all six original-source texture patches must decode');
   assert.equal(textured.rest.changed,0,'straight pose must preserve original image exactly');
   assert.ok(textured.bent.added>100,'bent joints must gain actual textured pixels in gaps');
   assert.equal(textured.bent.face,0,'face and head must remain bit-identical');
   assert.equal(textured.bent.alphaLost,0,'no existing artwork opacity may be erased');
   console.log('Source-derived six-layer leg underlay A/B:',JSON.stringify(textured));

   // Real v5.10 art, same frame/pose, contour profile explicitly on vs off.
   // Includes old source-mesh warp and the prior six texture underlays in
   // both comparisons; only this new contour layer differs between captures.
   const contours=await page.frameLocator('.zoe-v510-primary-frame').locator('#c')
     .evaluate(async()=>{
       const api=window.ZoeV510ContourTaper;
       if(!api||!window.__zoeContourTaperAttached)return {attached:false};
       const prev={...vals},warp=document.getElementById('limbWarp');
       const wasWarp=warp.checked,ik=document.getElementById('fullLegIKEnabled');
       const wasIK=ik.checked,foot=document.getElementById('applyFootLock');
       const wasFoot=foot.checked,oldWalk=currentWalkFootState;
       const take=()=>new Uint8ClampedArray(ctx.getImageData(0,0,700,1000).data);
       const compare=(pose)=>{
         Object.assign(vals,{sl:0,sr:0,el:0,er:0,...pose});
         window.ZoeV510ContourTaperSetEnabled(false);draw();const before=take();
         window.ZoeV510ContourTaperSetEnabled(true);draw();const after=take();
         let changed=0,changedFace=0,changedLeg=0,removedAlpha=0;
         for(let y=0;y<1000;y++)for(let x=0;x<700;x++){
           const i=4*(y*700+x);
           const difference=before[i]!==after[i]||before[i+1]!==after[i+1]
             ||before[i+2]!==after[i+2]||before[i+3]!==after[i+3];
           if(difference){changed++;if(y<400)changedFace++;if(y>480)changedLeg++;}
           if(before[i+3]>after[i+3])removedAlpha++;
         }
         return {changed,changedFace,changedLeg,removedAlpha};
       };
       try{
         warp.checked=true;ik.checked=false;foot.checked=false;currentWalkFootState=null;
         // PNG variants are decoded asynchronously on their first bend.
         Object.assign(vals,{sl:0,sr:0,el:0,er:0,hl:30,hr:-27,kl:43,kr:-40});
         window.ZoeV510ContourTaperSetEnabled(true);draw();
         for(let attempt=0;attempt<18;attempt++){
           await new Promise(resolve=>setTimeout(resolve,130));draw();
           if(window.ZoeV510ContourTaperMetrics().applied>=4)break;
         }
         const rest=compare({hl:0,hr:0,kl:0,kr:0});
         const bent=compare({hl:30,hr:-27,kl:43,kr:-40});
         return {attached:true,rest,bent,metrics:window.ZoeV510ContourTaperMetrics()};
       }finally{
         Object.assign(vals,prev);warp.checked=wasWarp;ik.checked=wasIK;
         foot.checked=wasFoot;currentWalkFootState=oldWalk;
         window.ZoeV510ContourTaperSetEnabled(true);draw();
       }
     });
   assert.equal(contours.attached,true,'reversible contour addon must load');
   assert.equal(contours.rest.changed,0,'original standing silhouette must be unchanged');
   assert.ok(contours.bent.changedLeg>1000,
     'bend must deform actual source calf/thigh pixels rather than only tracking pose');
   assert.equal(contours.bent.changedFace,0,'Zoe face must remain unchanged');
   assert.equal(contours.metrics.generateErrors,0,'contour caches must decode successfully');
   assert.ok(contours.metrics.cached>=4,'each thigh/calf must have a separate cached source variant');
   console.log('Reference-contour lower limb A/B:',JSON.stringify(contours));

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
