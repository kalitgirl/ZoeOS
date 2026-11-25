/* ZoeOS v5.10 — primary avatar visual owner.
 * Motion and hit testing remain owned by ZoeMotionRig. Retired painted
 * renderer stays available only for missing assets / canvas failure.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else { root.ZoeV510Primary = api; if (root.document) api.start(root, root.document); }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const CHANNEL = 'zoeos-primary-v510';
  const SOURCE = '/assets/zoe-v510-primary.html';
  const SOURCE_SHA256 = '8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86';
  const WIDTH = 700, HEIGHT = 1000;
  const safeRect = rect => rect && [rect.left, rect.top, rect.width, rect.height].every(Number.isFinite)
    && rect.width > 0 && rect.height > 0;
  function fitRect(rect, maxWidth, maxHeight) {
    if (!safeRect(rect) || !Number.isFinite(maxWidth) || !Number.isFinite(maxHeight)
      || maxWidth <= 0 || maxHeight <= 0) return null;
    // Fit both dimensions, including narrow portrait/compact hit targets.
    // The returned box must describe the same pixels as scale(…) on the
    // native 700x1000 frame, or Zoe's visible soles float above her anchor.
    const scale = Math.min(rect.width / WIDTH, rect.height / HEIGHT,
      maxWidth / WIDTH, maxHeight / HEIGHT);
    const w = WIDTH * scale, h = HEIGHT * scale;
    return {left:rect.left + rect.width/2-w/2,top:rect.top+rect.height-h,
      width:w,height:h,scale};
  }
  function makeToken(win) {
    if (!win.crypto || typeof win.crypto.getRandomValues !== 'function')
      throw new Error('secure_random_unavailable');
    const bytes=new Uint8Array(24);
    win.crypto.getRandomValues(bytes);
    return Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('');
  }
  async function verifySource(win) {
    if (!win.crypto || !win.crypto.subtle) throw new Error('sha256_unavailable');
    const response=await win.fetch(SOURCE,{cache:'no-store',credentials:'same-origin'});
    if (!response.ok) throw new Error('primary_art_missing');
    const bytes=await response.arrayBuffer();
    if (bytes.byteLength < 800000 || bytes.byteLength > 1000000)
      throw new Error('primary_art_size_mismatch');
    const digest=await win.crypto.subtle.digest('SHA-256',bytes);
    const hex=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
    if (hex !== SOURCE_SHA256) throw new Error('primary_art_checksum_mismatch');
    return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  }
  // The signed source HTML used parent-current coordinates to subtract
  // child-REST coordinates for ankle/wrist rotations; this creates dangling
  // hands/feet as soon as the knee or elbow moves. Repair *only* the four
  // verified lines after checking the original archive SHA-256.
  const REPAIRED_HIERARCHY_SHA256='517748e32feaa4d2caf064f0136a067dcb6f74bfb088a5b93257906faab3bc5f';
  const HIERARCHY_HELPER=` const distalWorld=(parentCurrent,parentRest,childRest,angle)=>{
   const dx=childRest.x-parentRest.x,dy=childRest.y-parentRest.y;
   return {x:parentCurrent.x+dx*Math.cos(angle)-dy*Math.sin(angle),
           y:parentCurrent.y+dx*Math.sin(angle)+dy*Math.cos(angle)};
 };
`;
  const REST_FIXES=Object.freeze([
    ["const ankleLW=jointWorld(kneeLW,anchors.ankleL,hipLA+rad('kl'));",
     "const ankleLW=distalWorld(kneeLW,anchors.kneeL,anchors.ankleL,hipLA+rad('kl'));"],
    ["const ankleRW=jointWorld(kneeRW,anchors.ankleR,hipRA+rad('kr'));",
     "const ankleRW=distalWorld(kneeRW,anchors.kneeR,anchors.ankleR,hipRA+rad('kr'));"],
    ["const wristLW=jointWorld(elbowLW,anchors.wristL,shoulderLA+rad('el'));",
     "const wristLW=distalWorld(elbowLW,anchors.elbowL,anchors.wristL,shoulderLA+rad('el'));"],
    ["const wristRW=jointWorld(elbowRW,anchors.wristR,shoulderRA+rad('er'));",
     "const wristRW=distalWorld(elbowRW,anchors.elbowR,anchors.wristR,shoulderRA+rad('er'));"]
  ]);
  function repairDistalHierarchy(verifiedHTML) {
    if(typeof verifiedHTML!=='string'||!verifiedHTML.endsWith('</body></html>')
       ||verifiedHTML.includes('const distalWorld='))throw new Error('distal_source_unexpected');
    const anchor=' const jointPiece=(idx,original,world,angle,distalOffset=null)=>{';
    if(verifiedHTML.split(anchor).length!==2)throw new Error('distal_helper_anchor_mismatch');
    let html=verifiedHTML.replace(anchor,HIERARCHY_HELPER+anchor);
    for(const [oldLine,newLine] of REST_FIXES) {
      if(html.split(oldLine).length!==2||html.includes(newLine))
        throw new Error('distal_pose_line_mismatch');
      html=html.replace(oldLine,newLine);
    }
    return html;
  }
  async function repairAndVerifyDistalHierarchy(win,verifiedHTML){
    const repaired=repairDistalHierarchy(verifiedHTML);
    const bytes=new TextEncoder().encode(repaired);
    const hash=await win.crypto.subtle.digest('SHA-256',bytes);
    const hex=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
    if(hex!==REPAIRED_HIERARCHY_SHA256)throw new Error('distal_repair_checksum_mismatch');
    return repaired;
  }
  // The v5 source's leg IK may move the actual knee independently of its
  // original angle-only trajectory. Re-use the solved knee and upper/lower
  // angles for hip and knee source textures, rather than painting a displaced
  // joint cap. This is a strictly pinned in-memory patch of SHA-approved art.
  const IK_CONNECTOR_SHA256='b1c52ffd62ece0ee20815ba528895a8c3752ff42cad8b6c8e2996e834476bb0d';
  const IK_CONNECTOR_EDITS=Object.freeze([
    ["function drawProximalConnectors(){","let latestLegRenderPose=null;\nfunction drawProximalConnectors(){"],
    ["{name:'hipL',idx:10,angle:rad('hl')},{name:'hipR',idx:9,angle:rad('hr')}",
      "{name:'hipL',idx:10,angle:latestLegRenderPose?.L?.upperAngle??rad('hl')},{name:'hipR',idx:9,angle:latestLegRenderPose?.R?.upperAngle??rad('hr')}"],
    [" const ikMarkers=[];",
      " const ikMarkers=[];\n // Preserve the actual upper/lower geometry drawn by the IK solver rather\n // than using obsolete angle-only pivots for the later joint textures.\n const legRenderPose={\n  L:{hip:anchors.hipL,knee:kneeLW,ankle:ankleLW,upperAngle:hipLA,lowerAngle:hipLA+rad('kl')},\n  R:{hip:anchors.hipR,knee:kneeRW,ankle:ankleRW,upperAngle:hipRA,lowerAngle:hipRA+rad('kr')}\n };"],
    ["     const solved=solveContactLeg(side,hip,restKnee,restAnkle,animatedKnee,target);",
      "     const solved=solveContactLeg(side,hip,restKnee,restAnkle,animatedKnee,target);\n     legRenderPose[side]={hip,knee:solved.knee,ankle:solved.ankle,\n       upperAngle:solved.upperAngle,lowerAngle:solved.lowerAngle};"],
    [" for(const foot of pendingFeet)jointPiece(foot.idx,foot.original,foot.corrected,foot.adjustedAngle);",
      " for(const foot of pendingFeet)jointPiece(foot.idx,foot.original,foot.corrected,foot.adjustedAngle);\n latestLegRenderPose=legRenderPose;\n window.ZoeV510LegRenderPose=legRenderPose;"],
    ["{idx:10,origin:anchors.hipL,world:anchors.hipL,angle:hipLA,center:kneeLW},",
      "{idx:10,origin:anchors.hipL,world:anchors.hipL,angle:legRenderPose.L.upperAngle,center:legRenderPose.L.knee},"],
    ["{idx:9,origin:anchors.hipR,world:anchors.hipR,angle:hipRA,center:kneeRW}",
      "{idx:9,origin:anchors.hipR,world:anchors.hipR,angle:legRenderPose.R.upperAngle,center:legRenderPose.R.knee}"],
    ["{name:'kneeL',center:kneeLW,parent:{idx:10,origin:anchors.hipL,world:anchors.hipL,angle:hipLA},child:{idx:12,origin:anchors.kneeL,world:kneeLW,angle:hipLA+rad('kl')}}",
      "{name:'kneeL',center:legRenderPose.L.knee,parent:{idx:10,origin:anchors.hipL,world:anchors.hipL,angle:legRenderPose.L.upperAngle},child:{idx:12,origin:anchors.kneeL,world:legRenderPose.L.knee,angle:legRenderPose.L.lowerAngle}}"],
    ["{name:'kneeR',center:kneeRW,parent:{idx:9,origin:anchors.hipR,world:anchors.hipR,angle:hipRA},child:{idx:11,origin:anchors.kneeR,world:kneeRW,angle:hipRA+rad('kr')}}",
      "{name:'kneeR',center:legRenderPose.R.knee,parent:{idx:9,origin:anchors.hipR,world:anchors.hipR,angle:legRenderPose.R.upperAngle},child:{idx:11,origin:anchors.kneeR,world:legRenderPose.R.knee,angle:legRenderPose.R.lowerAngle}}"]
  ]);
  function repairIKConnectors(distalVerifiedHTML) {
    if(typeof distalVerifiedHTML!=='string'||!distalVerifiedHTML.endsWith('</body></html>')
       ||!distalVerifiedHTML.includes('const distalWorld='))
      throw new Error('ik_connector_source_unexpected');
    let html=distalVerifiedHTML;
    for(const [before,after] of IK_CONNECTOR_EDITS){
      if(html.split(before).length!==2||html.includes(after))
        throw new Error('ik_connector_source_line_mismatch');
      html=html.replace(before,after);
    }
    return html;
  }
  async function repairAndVerifyIKConnectors(win,distalVerifiedHTML){
    const patched=repairIKConnectors(distalVerifiedHTML);
    const bytes=new TextEncoder().encode(patched);
    const digest=await win.crypto.subtle.digest('SHA-256',bytes);
    const hex=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
    if(hex!==IK_CONNECTOR_SHA256)throw new Error('ik_connector_source_checksum_mismatch');
    return patched;
  }
  function attachFootLockSource(verifiedHTML) {
    if(typeof verifiedHTML!=='string'||!verifiedHTML.endsWith('</body></html>'))
      throw new Error('verified_primary_html_structure_unknown');
    // Exact source HTML has already passed the canonical SHA-256 check.
    // Load the optional foot-contact adapter inside the same sandboxed frame;
    // never modify the committed canonical source bytes or the legacy fallback.
    // Guard only the already verified nearest-branch solver. If this optional
    // script is unavailable or the anchor changes, preserve original behaviour.
    const guardAnchor="   if(stabilise)kneeContinuity[side]=branch;else kneeContinuity[side]=null;";
    const guardLine="   if(stabilise && window.ZoeV510KneeGuard)branch=window.ZoeV510KneeGuard.stableKneeBranch({preference:ikPreference,side,hip,restKnee,restAnkle,flex:vals[side==='L'?'kl':'kr'],prior:kneeContinuity[side],legacy:branch});\n"+guardAnchor;
    const guardedHTML=verifiedHTML.split(guardAnchor).length===2
      ?verifiedHTML.replace(guardAnchor,guardLine):verifiedHTML;
    // Optional hand rotation is inserted only after the existing source checks.
    const wristEdits=[[" jointPiece(8,anchors.wristL,wristLW,shoulderLA+rad('el')); jointPiece(7,anchors.wristR,wristRW,shoulderRA+rad('er'));"," jointPiece(8,anchors.wristL,wristLW,shoulderLA+rad('el')+(window.ZoeV510WristPose?.left||0)*Math.PI/180); jointPiece(7,anchors.wristR,wristRW,shoulderRA+rad('er')+(window.ZoeV510WristPose?.right||0)*Math.PI/180);"],["    for (const k of jointKeys) vals[k]=msg.pose[k];","    for (const k of jointKeys) vals[k]=msg.pose[k];\n    window.ZoeV510WristPose=window.ZoeHandArticulation?.normalizeWrist(msg.wrist)||{left:0,right:0};"]];
    let handHTML=guardedHTML;
    if(wristEdits.every(([before])=>guardedHTML.split(before).length===2)){
      for(const [before,after] of wristEdits)handHTML=handHTML.replace(before,after);
    }
    return handHTML.replace('</body></html>',
      '<script src="/web/zoe-v510-foot-lock.js"></'+'script>'+
      '<script src="/web/zoe-v510-rendered-sole-probe.js"></'+'script>'+
      '<script src="/web/zoe-v510-anatomical-joints.js"></'+'script>'+ 
      '<script src="/web/zoe-v510-leg-texture-extensions.js"></'+'script>'+
      '<script src="/web/zoe-v510-knee-guard.js"></'+'script>'+ 
      '<script src="/web/hand-articulation.js"></'+'script>'+
      '<script src="/web/zoe-v510-knee-audit.js"></'+'script>'+
      '<script>window.ZoeV510KneeAudit?.attach(window,()=>({anchors,pose:vals,rendered:window.ZoeV510LegRenderPose}));</'+'script></body></html>');
  }
  function start(win,doc) {
    const host=doc.getElementById('zoePresence');
    const avatar=doc.getElementById('zoeAvatar');
    if (!host || !avatar || !win.ZoeV5MotionBridge || !win.ZoeMotionRig) return null;
    if (host.querySelector('.zoe-v510-primary-frame')) return null;
    const token=makeToken(win);
    let ready=false,alive=true,interval=null,frame=null,watchdog=null,lastSeen=0,posted=0;
    const now=()=>win.performance.now();
    const stop = reason => {
      if (!alive) return;
      alive=false;
      ready=false;
      win.ZoeV510PrimaryReady=false;
      delete doc.documentElement.dataset.zoeAvatar;
      if (avatar.dataset.rig === 'zoe-v510-primary') avatar.dataset.rig='painted-room-v0.4.2-recovery';
      win.removeEventListener('message',onMessage);
      win.removeEventListener('pagehide',onPageHide);
      if (interval!=null) win.clearInterval(interval);
      if (watchdog!=null) win.clearTimeout(watchdog);
      if (frame) frame.remove();
      win.ZoeV510PrimaryStatus={ready:false,recovery:true,reason:String(reason)};
    };
    const onPageHide=()=>stop('pagehide');
    const onMessage = evt => {
      if (!alive || !frame || evt.source!==frame.contentWindow) return;
      const msg=evt.data;
      if (!msg || msg.channel!==CHANNEL || msg.version!==1 || msg.token!==token) return;
      if (msg.type==='failed') {stop('preview_draw_failed');return;}
      if (msg.type!=='ready') return;
      const snap=win.ZoeMotionRig?.snapshot?.();
      if (!snap || !snap.ready) return;
      ready=true;
      lastSeen=now();
      win.ZoeV510PrimaryReady=true;
      doc.documentElement.dataset.zoeAvatar='v510';
      avatar.dataset.rig='zoe-v510-primary';
      win.ZoeV510PrimaryStatus={ready:true,recovery:false,version:'5.10.00'};
      layout();
      renderPose();
    };
    const layout=()=>{
      if (!frame || !alive) return;
      const rect=avatar.getBoundingClientRect();
      const dest=fitRect(rect,Math.max(1,win.innerWidth),Math.max(1,win.innerHeight));
      if (!dest) return;
      // An iframe has its own layout viewport. Keep the source canvas at
      // 700x1000 internally and scale the entire surface externally; changing
      // iframe width/height to the displayed size would crop most of Zoe.
      frame.style.left=dest.left+'px';
      frame.style.top=dest.top+'px';
      frame.style.width=WIDTH+'px';
      frame.style.height=HEIGHT+'px';
      frame.style.transformOrigin='0 0';
      frame.style.transform='scale('+dest.scale+')';
    };
    const renderPose=()=>{
      if (!ready || !frame || !alive || doc.hidden) return;
      const snap=win.ZoeMotionRig?.snapshot?.();
      if (!snap || !snap.ready) {stop('motion_controller_not_ready');return;}
      const state=win.ZoeV5MotionBridge.selectState(snap);
      if (!state) return;
      let pose=win.ZoeV5MotionBridge.poseFromState(state);
      // The main ZoeOS gait generator owns foot contact and timing. Send only
      // the two grounded contact booleans, never private world positions.
      const contacts=state.feet ? {
        left:state.feet.left.contact===true,
        right:state.feet.right.contact===true,
      } : {left:false,right:false};
      const frameRect=fitRect(avatar.getBoundingClientRect(),
        Math.max(1,win.innerWidth),Math.max(1,win.innerHeight));
      // Optional bounded wrist retargeting; generic point remains the fallback.
      if(state.gesture==='point' && !state.moving && !snap.paused && !snap.suspended && snap.presence?.mode==='room' && frameRect && win.ZoePointingIK && snap.pointTarget) {
        const target=win.ZoePointingIK.targetFromScreen(snap.pointTarget,frameRect,state.pointSide);
        const adjusted=win.ZoePointingIK.apply(pose,state.pointSide,target);
        if(adjusted)pose=adjusted;
      }
      const worldTargets=snap.presence?.mode==='room' && frameRect
        && win.ZoeV510FootTargets && win.ZoeCharacter?.project
        ? win.ZoeV510FootTargets.targets(snap,frameRect,win.ZoeCharacter.project)
        : null;
      const targets=worldTargets && win.ZoeV510FootTargets.validTargets(worldTargets)
        ? worldTargets : null;
      // The receiver treats targets as *sole* points, not ankle joints. If the
      // room projection is unavailable, use the existing contact-only fallback.
      const wrist=win.ZoeHandArticulation?.targets({...state,paused:snap.paused,suspended:snap.suspended||snap.presence?.mode!=='room'}).wrist||{left:0,right:0};
      frame.contentWindow?.postMessage({channel:CHANNEL,version:1,type:'pose',
        token,pose,contacts,targets,wrist},'*');
      posted++;
    };
    const tick=()=>{
      if (!alive) return;
      // Keep the avatar attached to ZoeOS's original hit target and UI avoidance.
      layout();
      if (!ready) {
        if(frame?.contentWindow) frame.contentWindow.postMessage({channel:CHANNEL,version:1,type:'init',token},'*');
      } else renderPose();
    };
    win.addEventListener('message',onMessage);
    win.addEventListener('pagehide',onPageHide);
    const initialize=async()=>{
      try {
        const verifiedHTML=await verifySource(win);
        if (!alive) return;
        const fixedHierarchy=await repairAndVerifyDistalHierarchy(win,verifiedHTML);
        if (!alive) return;
        const ikAlignedHTML=await repairAndVerifyIKConnectors(win,fixedHierarchy);
        if (!alive) return;
        const stagedHTML=attachFootLockSource(ikAlignedHTML);
        frame=doc.createElement('iframe');
        frame.className='zoe-v510-primary-frame';
        frame.title='Zoe v5.10 primary animated character';
        frame.setAttribute('sandbox','allow-scripts');
        frame.setAttribute('aria-hidden','true');
        frame.setAttribute('tabindex','-1');
        frame.src=SOURCE;
        frame.srcdoc=stagedHTML;
        frame.addEventListener('error',()=>stop('primary_iframe_load_failed'),{once:true});
        host.appendChild(frame);
        frame.addEventListener('load',()=>{if(alive)tick();});
        interval=win.setInterval(tick,80);
        watchdog=win.setTimeout(()=>{if(alive && !ready)stop('primary_avatar_startup_timeout');},20000);
      } catch (error) {
        stop(error?.message || 'primary_art_not_verified');
      }
    };
    void initialize();
    win.ZoeV510PrimaryStatus={ready:false,recovery:false,version:'5.10.00'};
    return {stop,snapshot:()=>({ready,alive,posted,tokenBound:!!token,frame:!!frame})};
  }
  return Object.freeze({start,verifySource,repairDistalHierarchy,repairAndVerifyDistalHierarchy,repairIKConnectors,repairAndVerifyIKConnectors,attachFootLockSource,fitRect,SOURCE,SOURCE_SHA256,REPAIRED_HIERARCHY_SHA256,IK_CONNECTOR_SHA256,CHANNEL});
});
