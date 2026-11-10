/* Experimental Zoe v5.10 pixel-based sole tracker.
 * Samples REAL composited RGBA pixels near an art-derived sole estimate.
 * Cannot prove that pixels belong to exactly one foot when limbs overlap.
 * No image bytes leave the sandbox. This has no automatic timer or listeners.
 */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.ZoeV510SoleProbe=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const finite=p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
  function sample(context,predicted,opts={}){
    if(!context||typeof context.getImageData!=='function'||!context.canvas||!finite(predicted))
      return {valid:false,reason:'invalid_context_or_prediction'};
    const canvas=context.canvas;
    const radiusX=38,above=33,below=30,threshold=160,band=6;
    const x1=Math.max(0,Math.floor(predicted.x)-radiusX);
    const y1=Math.max(0,Math.floor(predicted.y)-above);
    const x2=Math.min(canvas.width-1,Math.ceil(predicted.x)+radiusX);
    const y2=Math.min(canvas.height-1,Math.ceil(predicted.y)+below);
    if(x2<=x1||y2<=y1)return {valid:false,reason:'out_of_canvas'};
    let pixels;
    try{pixels=context.getImageData(x1,y1,x2-x1+1,y2-y1+1);}
    catch(_){return {valid:false,reason:'pixel_access_denied'};}
    const {data,width,height}=pixels;
    let bottom=-1,opaque=0;
    for(let j=0;j<height;j++)for(let i=0;i<width;i++){
      if(data[(j*width+i)*4+3]>=threshold){bottom=Math.max(bottom,j+y1);opaque++;}
    }
    if(bottom<0)return {valid:false,reason:'no_opaque_foot_pixels',opaque};
    let count=0,sx=0,sy=0;
    for(let j=0;j<height;j++)for(let i=0;i<width;i++){
      const y=j+y1;
      if(y<bottom-band||data[(j*width+i)*4+3]<threshold)continue;
      count++;sx+=i+x1;sy+=y;
    }
    const center=count?{x:Math.round(100*sx/count)/100,y:Math.round(100*sy/count)/100}:null;
    const proxyGap=center?Math.hypot(center.x-predicted.x,center.y-predicted.y):null;
    const clipped=bottom>=y2-1;
    const valid=count>=12&&opaque>=25&&!clipped&&proxyGap<=32;
    const reason=valid?'ok':clipped?'pixel_band_clipped'
      :proxyGap>32?'pixel_band_far_from_proxy':'insufficient_lower_foot_pixels';
    return {valid,reason,center,predicted:{x:Math.round(predicted.x*100)/100,
        y:Math.round(predicted.y*100)/100},
      lowerPixelCount:count,opaqueCount:opaque,proxyGapPx:proxyGap===null?null:Math.round(proxyGap*100)/100};
  }
  function summarise(samples){
    const series=[],runs=[];
    let active=null,previousPhase=null,phaseWraps=0,lost=0,valid=0,idle=0,anchorChanges=0;
    for(const s of samples){
      if(s.moving&&Number.isFinite(s.phase)){
        if(previousPhase!==null&&previousPhase>.78&&s.phase<.22)phaseWraps++;
        previousPhase=s.phase;
      } else {previousPhase=null;idle++;}
      // A planted but IDLE foot is not a walking stance interval. Mixing
      // walking+idle manufactured a 115px "drift" on the first audit run.
      const seen=s.moving===true&&s.contact===true&&['L','R'].includes(s.support);
      const good=seen&&s.pixel?.valid===true&&finite(s.screenCenter);
      if(seen){if(good)valid++;else lost++;}
      if(!seen||!good){
        if(active){runs.push(active);active=null;}
        continue;
      }
      // Only continuous measurements for the same planted support belong in
      // one run. A lost-track frame forces a new segment rather than guessing.
      if(active&&active.support===s.support
        &&finite(active.worldFoot)&&finite(s.worldFoot)
        &&Math.hypot(s.worldFoot.x-active.worldFoot.x,
                      s.worldFoot.y-active.worldFoot.y)>.004){
        runs.push(active);active=null;anchorChanges++;
      }
      if(!active||active.support!==s.support){
        if(active)runs.push(active);
        active={support:s.support,first:s.screenCenter,
          worldFoot:finite(s.worldFoot)?{x:s.worldFoot.x,y:s.worldFoot.y}:null,
          maxDriftCssPx:0,frames:0,firstIndex:s.index,lastIndex:s.index};
      }
      active.frames++;
      active.lastIndex=s.index;
      const drift=Math.hypot(s.screenCenter.x-active.first.x,
                             s.screenCenter.y-active.first.y);
      active.maxDriftCssPx=Math.max(active.maxDriftCssPx,Math.round(drift*100)/100);
      series.push({support:s.support,frame:s.index,driftCssPx:Math.round(drift*100)/100});
    }
    if(active)runs.push(active);
    const qualified=runs.filter(r=>r.frames>=3);
    return {
      phaseWraps,trackedFootFrames:valid,lostTrackFrames:lost,idleOrTransitionFrames:idle,contactAnchorChanges:anchorChanges,
      qualifiedStanceRuns:qualified.length,
      maxObservedSoleDriftCssPx:qualified.length
        ?Math.max(...qualified.map(r=>r.maxDriftCssPx)):null,
      maxDriftPerQualifiedRun:qualified.map(r=>({support:r.support,frames:r.frames,
        firstIndex:r.firstIndex,lastIndex:r.lastIndex,maxDriftCssPx:r.maxDriftCssPx})),
      measurementReady:phaseWraps>=2&&qualified.length>=2,
      warnings:[
        'Opaque lower-foot pixels near the calibrated sole may include a second limb when feet overlap',
        'A lost-track frame is a measurement failure, never a zero-drift observation',
        'The derived lower-band centroid is not a hand-labeled anatomical sole landmark'
      ],
    };
  }
  // Browser-only, explicit developer opt-in: collect actual frame pixels at
  // each accepted pose rather than slowly polling the iframe from Playwright.
  // No ongoing production sampling unless capture is enabled by a direct
  // same-frame testing action. No image data ever leaves this sandbox.
  let capture=false;
  function enableCapture(value){capture=value===true;return capture;}
  function attach(win){
    if(!win||typeof win.addEventListener!=='function')return;
    let token=null;
    const keys=['sl','el','sr','er','hl','kl','hr','kr'];
    win.addEventListener('message',event=>{
      if(event.source!==win.parent)return;
      const msg=event.data;
      if(!msg||msg.channel!=='zoeos-primary-v510'||msg.version!==1)return;
      if(msg.type==='init'&&typeof msg.token==='string'&&/^[a-zA-Z0-9_-]{20,96}$/.test(msg.token)){
        token=msg.token;return;
      }
      if(!capture||msg.type!=='pose'||!token||msg.token!==token||!msg.pose
        ||!keys.every(k=>Number.isFinite(msg.pose[k])&&Math.abs(msg.pose[k])<=65
                         &&Math.abs(vals[k]-msg.pose[k])<.001))return;
      const support=win.ZoeV510FootLockMetrics?.support;
      if(!['L','R'].includes(support)||!win.ZoeV510FootLock)return;
      const raw=footForwardKinematics(support,vals);
      const proxy=win.ZoeV510FootLock.soleProxy(support,vals,raw);
      const correction=appliedRootOffset();
      if(!finite(proxy)||!finite(correction))return;
      const expected={x:proxy.x+correction.x,y:proxy.y+correction.y};
      const rendered=sample(ctx,expected);
      win.parent.postMessage({channel:'zoeos-primary-v510',version:1,
        type:'sole_pixel_sample',token,support,rendered,
        correctionMode:win.ZoeV510FootLockMetrics.mode},'*');
    });
  }
  const api={sample,summarise,enableCapture,attach};
  if(typeof window!=='undefined'&&typeof document!=='undefined')attach(window);
  return Object.freeze(api);
});
