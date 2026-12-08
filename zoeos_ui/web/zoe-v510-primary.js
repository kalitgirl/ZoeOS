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
    return verifiedHTML.replace('</body></html>',
      '<script src="/web/zoe-v510-foot-lock.js"></'+'script>'+
      '<script src="/web/zoe-v510-rendered-sole-probe.js"></'+'script>'+
      '<script src="/web/zoe-v510-anatomical-joints.js"></'+'script>'+ 
      '<script src="/web/zoe-v510-leg-texture-extensions.js"></'+'script></body></html>');
  }

  const FACE_SOURCE='/assets/zoe-registered-face.js';
  const FACE_SHA256='37172a70c2c8b19895eea37c5553875a5cec43c92c7cd3ad91af297cca596145';
  // RC108: copy only the five qualified canvas channels, never full metadata.
  function validFace(v){
    return Array.isArray(v)&&v.length===5&&
      [0,1,2,3,4].every(i=>typeof v[i]==='number'&&Number.isFinite(v[i])&&v[i]>=(i<2?-1:0)&&v[i]<=1);
  }
  function faceFromBehaviour(b){
    if(!b||b.schema_version!==1||b.preserve_eyelashes!==true||b.preserve_eye_art!==true||
       b.identity_changed!==false||b.neck_scale!==1)return null;
    const v=[b.attention?.gaze_x,b.attention?.gaze_y,b.eyes?.left_closure,b.eyes?.right_closure,b.speech?.opening];
    return validFace(v)?v:null;
  }
  // RC109: bounded, session-local facial sample lifetime. Never replay
  // samples across a hidden-tab interval, re-enable or clock discontinuity.
  function createFaceLease(now){
    let enabled=false,value=null,at=-Infinity,disposed=false;
    function clear(){value=null;at=-Infinity;}
    return Object.freeze({
      enable(next){
        if(disposed||typeof next!=='boolean')return false;
        if(next!==enabled){enabled=next;clear();}
        return true;
      },
      publish(behaviour){
        if(disposed||!enabled)return false;
        const t=now(),v=faceFromBehaviour(behaviour);
        if(!v||!Number.isFinite(t)){clear();return false;}
        value=v;at=t;return true;
      },
      current(){
        if(disposed||!enabled||!value)return null;
        const age=now()-at;
        if(!Number.isFinite(age)||age<0||age>1000){clear();return null;}
        return value.slice();
      },
      clear,
      dispose(){disposed=true;enabled=false;clear();},
      enabled:()=>enabled
    });
  }
  // RC110: playback owns only mouth opening; never renew the eye/gaze lease.
  function createSpeechFace(now){
    let artifact=null,opening=0,at=-Infinity,active=false,owned=false;
    const validId=id=>typeof id==='string'&&/^[a-zA-Z0-9_-]{1,256}$/.test(id);
    function neutral(){opening=0;at=-Infinity;active=false;}
    function clear(){artifact=null;owned=false;neutral();}
    function event(type,d){
      if(type==='cancel'||type==='error'){artifact=null;owned=true;neutral();return true;}
      if(type==='start'){
        if(!validId(d?.artifact_id))return false;
        artifact=d.artifact_id;owned=true;neutral();return true;
      }
      if(!artifact||d?.artifact_id!==artifact)return false;
      if(type==='end'){artifact=null;neutral();return true;}
      if(type!=='mouth')return false;
      if(typeof d.active!=='boolean'||typeof d.opening!=='number'||!Number.isFinite(d.opening)||d.opening<0||d.opening>1){
        neutral();return false;
      }
      if(!d.active){neutral();return true;}
      const t=now();
      if(!Number.isFinite(t)){neutral();return false;}
      opening=d.opening;at=t;active=true;return true;
    }
    function compose(base){
      if(!owned)return base;
      if(active){const age=now()-at;if(!Number.isFinite(age)||age<0||age>250)neutral();}
      // With no fresh behavioural pose, active speech uses neutral eyes.
      // A stopped sample must never restore an earlier metadata mouth pose.
      if(!base&&!active)return null;
      const frame=base?base.slice():[0,0,0,0,0];
      frame[4]=active?opening:0;
      return frame;
    }
    return Object.freeze({event,compose,clear});
  }
  // RC111: reuse the RC100 review's exact closure curve. The existing
  // primary pose tick is the only scheduler; no separate audio or RAF loop.
  function blinkAt(elapsed){
 if(typeof elapsed!=="number"||!Number.isFinite(elapsed))throw Error("invalid_blink_time");
 const ease=x=>x*x*(3-2*x);
 if(elapsed<=0||elapsed>=275)return 0;
 if(elapsed<100)return ease(elapsed/100);
 if(elapsed<=135)return 1;
 return 1-ease((elapsed-135)/140);
}
  function createAutoBlink(now,random=Math.random){
    let due=null,started=null,last=null;
    function clear(){due=started=last=null;}
    function delay(){const n=random();return Math.round(2500+3000*(Number.isFinite(n)?Math.max(0,Math.min(1,n)):.5));}
    function compose(base,allowed){
      if(!allowed){clear();return base;}
      const t=now();
      if(!Number.isFinite(t)){clear();return base;}
      if(last!==null&&(t<last||t-last>500))clear();
      last=t;
      // An externally supplied wink/closure owns the eyes, not this clock.
      if(base&&(base[2]!==0||base[3]!==0)){due=started=null;return base;}
      if(due===null&&started===null)due=t+delay();
      if(started===null&&t>=due){started=t;due=null;}
      if(started===null)return base;
      const elapsed=t-started;
      if(elapsed>=275){started=null;due=t+delay();return base;}
      const amount=blinkAt(elapsed);
      if(amount===0)return base;
      const frame=base?base.slice():[0,0,0,0,0];
      frame[2]=amount;frame[3]=amount;
      return frame;
    }
    return Object.freeze({compose,clear});
  }
  // RC112: browser adapter of visual_attention.py and gaze_tracking.py.
  // Screen-space targets stay in this session; no camera or network.
  const ATTENTION_PRIORITY=Object.freeze({pointer:10,conversation_text:20,task:30,interaction:40,owner_focus:50});
  function createVisualAttention(now){
    const targets=new Map();let last=null,gaze=[0,0],engaged=false;
    const point=p=>Array.isArray(p)&&p.length===2&&[0,1].every(i=>typeof p[i]==='number'&&Number.isFinite(p[i])&&Math.abs(p[i])<=100000);
    function clear(){targets.clear();last=null;gaze=[0,0];engaged=false;}
    function report(kind,p,ttl=2000){
      const t=now();
      if(!Object.hasOwn(ATTENTION_PRIORITY,kind)||!point(p)||!Number.isFinite(ttl)||ttl<=0||ttl>15000||!Number.isFinite(t))return false;
      targets.set(kind,{point:p.slice(),expiry:t+ttl});return true;
    }
    function release(kind){targets.delete(kind);}
    function compose(base,origin,travel,activity='idle',reduced=false){
      const t=now();
      if(!Number.isFinite(t)||!point(origin)||!point(travel)||Math.min(...travel)<=0){clear();return base;}
      if(last!==null&&(t<last||t-last>500))clear();
      const dt=last===null?0:Math.min(1,(t-last)/1000);last=t;
      for(const [k,v] of targets)if(v.expiry<=t)targets.delete(k);
      if(reduced||!['idle','listening','thinking','speaking','working'].includes(activity)){
        clear();if(!base)return null;const f=base.slice();f[0]=f[1]=0;return f;
      }
      const kind=[...targets.keys()].filter(k=>activity==='idle'||k!=='pointer').sort((a,b)=>ATTENTION_PRIORITY[b]-ATTENTION_PRIORITY[a])[0];
      if(!kind&&!engaged)return base;
      if(!engaged){gaze=base?base.slice(0,2):[0,0];engaged=true;}
      let goal=base?base.slice(0,2):[0,0];
      if(kind){
        const p=targets.get(kind).point;
        const x=(p[0]-origin[0])/travel[0],y=(p[1]-origin[1])/travel[1],norm=Math.max(1,Math.hypot(x,y));
        if(!Number.isFinite(norm)){clear();return base;}
        goal=[x/norm,y/norm];
      }
      const alpha=1-Math.exp(-dt/.12);
      gaze=gaze.map((v,i)=>v+alpha*(goal[i]-v));
      if(!kind&&Math.hypot(gaze[0]-goal[0],gaze[1]-goal[1])<.01){engaged=false;return base;}
      const f=base?base.slice():[0,0,0,0,0];f[0]=gaze[0];f[1]=gaze[1];return f;
    }
    return Object.freeze({report,release,compose,clear});
  }
  // RC115: exact walking spring from PR428 Zoe_Rig_v12.93.html at
  // cfe7a001a3cbd2ae59493c176df3f2a154ddc178. Head lag is not bound because
  // v5.10 does not yet render qualified head rotation.
const secondary1090Clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function secondary1090State(){return {angle:0,angularVelocity:0,velocity:0,acceleration:0,phase:0,effort:0};}
function secondary1090Advance(s,dx,dt){
 if(!Number.isFinite(dx)||!Number.isFinite(dt)||dt<=0)return {...s};
 if(dt>.25||Math.abs(dx)>45)return secondary1090State();
 const speed=secondary1090Clamp(dx/dt,-240,240),v=s.velocity+(speed-s.velocity)*(1-Math.exp(-dt/.09)),acc=secondary1090Clamp((v-s.velocity)/dt,-1000,1000);
 const a=s.acceleration+(acc-s.acceleration)*(1-Math.exp(-dt/.07)),target=secondary1090Clamp(.013*v+.0035*a,-4,4);
 let angle=s.angle,w=s.angularVelocity;const n=Math.ceil(dt*120),h=dt/n;
 for(let i=0;i<n;i++){w+=(100*(target-angle)-15*w)*h;angle+=w*h;if(Math.abs(angle)>4.5){angle=secondary1090Clamp(angle,-4.5,4.5);w=0;}}
 const effort=s.effort+(Math.min(1,Math.abs(v)/120)-s.effort)*(1-Math.exp(-dt/.6));
 return {angle,angularVelocity:w,velocity:v,acceleration:a,effort,phase:(s.phase+dt*(2*Math.PI/4.2)*(1+.65*effort))%(2*Math.PI)};
}

  function createRearHairMotion(now){
    let previous=null,last=null,state=secondary1090State();
    function clear(){previous=last=null;state=secondary1090State();}
    function step(snapshot,enabled){
      const x=snapshot?.motion?.position?.x,t=now();
      if(!enabled||snapshot?.ready!==true||snapshot.paused||snapshot.suspended||
         !Number.isFinite(x)||Math.abs(x)>2||!Number.isFinite(t)){clear();return 0;}
      if(last===null){last=t;previous=x;return 0;}
      const dt=(t-last)/1000,dx=(x-previous)*600;
      last=t;previous=x;
      if(dt<0||dt>.25||Math.abs(dx)>45){state=secondary1090State();return 0;}
      state=secondary1090Advance(state,dx,dt);
      // Conservative renderer limit, not a claim of full strand simulation.
      return secondary1090Clamp(state.angle,-3,3);
    }
    return Object.freeze({step,clear});
  }
  function validHair(angle){return typeof angle==='number'&&Number.isFinite(angle)&&Math.abs(angle)<=3;}
  function drawRearHairLayer(ctx,im,layer,angle){
    if(!validHair(angle)||angle===0||!im||!im.complete||
       im.naturalWidth!==layer.w||im.naturalHeight!==layer.h)return false;
    // Keep all pixels at or above the root line fixed. A continuous affine
    // shear below it moves original rear hair pixels without changing y.
    const pivot=160,split=pivot-layer.y;
    if(split<=0||split>=layer.h)return false;
    const shear=-Math.tan(angle*Math.PI/180);
    ctx.drawImage(im,0,0,layer.w,split,layer.x,layer.y,layer.w,split);
    ctx.save();
    try{
      ctx.transform(1,0,shear,1,-shear*pivot,0);
      ctx.drawImage(im,0,split,layer.w,layer.h-split,layer.x,pivot,layer.w,layer.h-split);
    }finally{ctx.restore();}
    return true;
  }
  function attachRearHair(verifiedHTML){
    let h=verifiedHTML;
    function replaceOnce(before,after){
      if(h.split(before).length!==2)throw Error('hair_binding_anchor_mismatch');
      h=h.replace(before,after);
    }
    replaceOnce('function draw(){',validHair.toString()+'\n'+drawRearHairLayer.toString()+
      '\nlet registeredHairAngle=0;\nfunction drawRearHair(idx){if(!drawRearHairLayer(ctx,imgs[idx],layers[idx],registeredHairAngle))piece(idx,0,0,0,0,0);}\nfunction draw(){');
    replaceOnce(' piece(16,0,0,0,0,0); piece(15,0,0,0,0,0);',' drawRearHair(16); drawRearHair(15);');
    replaceOnce('    for (const k of jointKeys) vals[k]=msg.pose[k];',
      '    registeredHairAngle=validHair(msg.hair)?msg.hair:0;\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
    return h;
  }
  // RC116: explicit in-plane roll candidate, not perspective yaw/pitch.
  // The neck is part of the original torso texture and is never scaled.
function secondary1090HeadState(){return {tilt:null,rate:0,angle:0,velocity:0};}
function secondary1090HeadAdvance(s,tilt,dt){
 if(!Number.isFinite(tilt)||!Number.isFinite(dt)||dt<0)return secondary1090HeadState();
 if(s.tilt===null||dt>.25)return {...secondary1090HeadState(),tilt};
 if(dt===0)return {...s};
 const raw=secondary1090Clamp((tilt-s.tilt)/dt,-100,100),rate=s.rate+(raw-s.rate)*(-Math.expm1(-dt/.075));
 const target=secondary1090Clamp(-.035*rate,-2.5,2.5);let angle=s.angle,velocity=s.velocity;
 const n=Math.ceil(dt*120),h=dt/n;
 for(let i=0;i<n;i++){velocity+=(100*(target-angle)-16*velocity)*h;angle+=velocity*h;if(Math.abs(angle)>2.5){angle=secondary1090Clamp(angle,-2.5,2.5);velocity=0;}}
 return {tilt,rate,angle,velocity};
}

  function validHeadRoll(value){return typeof value==='number'&&Number.isFinite(value)&&Math.abs(value)<=2;}
  function createHeadRoll(now){
    let target=0,until=-Infinity,last=null,roll=0,lag=secondary1090HeadState();
    function clear(){target=0;until=-Infinity;last=null;roll=0;lag=secondary1090HeadState();}
    function report(value,ttl=1000){
      const t=now();
      if(!validHeadRoll(value)||!Number.isFinite(ttl)||ttl<=0||ttl>2000||!Number.isFinite(t))return false;
      target=value;until=t+ttl;return true;
    }
    function step(enabled){
      const t=now();
      if(!enabled||!Number.isFinite(t)){clear();return {roll:0,hairLag:0};}
      if(last!==null&&(t<last||t-last>250)){clear();last=t;return {roll:0,hairLag:0};}
      const dt=last===null?0:(t-last)/1000;last=t;
      if(t>=until)target=0;
      roll+=(target-roll)*(-Math.expm1(-dt/.12));
      if(Math.abs(roll)<.001&&target===0)roll=0;
      lag=secondary1090HeadAdvance(lag,roll,dt);
      return {roll,hairLag:lag.angle};
    }
    return Object.freeze({report,step,clear});
  }
  function withHeadRoll(ctx,roll,draw){
    if(!validHeadRoll(roll)||roll===0)return draw();
    ctx.save();
    try{
      // Pivot uses the existing skeleton's neck anchor (350,230).
      ctx.translate(350,230);ctx.rotate(roll*Math.PI/180);ctx.translate(-350,-230);
      return draw();
    }finally{ctx.restore();}
  }
  function attachHeadRoll(h){
    function replaceOnce(before,after){
      if(h.split(before).length!==2)throw Error('head_roll_binding_anchor_mismatch');
      h=h.replace(before,after);
    }
    replaceOnce('let registeredHairAngle=0;',validHeadRoll.toString()+'\n'+withHeadRoll.toString()+'\nlet registeredHeadRoll=0;\nlet registeredHairAngle=0;');
    replaceOnce(' drawRearHair(16); drawRearHair(15);',' withHeadRoll(ctx,registeredHeadRoll,()=>{drawRearHair(16);drawRearHair(15);});');
    replaceOnce(' const registeredHeadDrawn=drawRegisteredHead();if(!registeredHeadDrawn)piece(1,0,0,0,0,0); piece(0,0,0,0,0,0);\n if(!registeredHeadDrawn){drawExpressionOverlay(); drawEyelidGuides();}',
      ' withHeadRoll(ctx,registeredHeadRoll,()=>{const registeredHeadDrawn=drawRegisteredHead();if(!registeredHeadDrawn)piece(1,0,0,0,0,0); piece(0,0,0,0,0,0); if(!registeredHeadDrawn){drawExpressionOverlay();drawEyelidGuides();}});');
    replaceOnce('    for (const k of jointKeys) vals[k]=msg.pose[k];','    registeredHeadRoll=validHeadRoll(msg.headRoll)?msg.headRoll:0;\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
    return h;
  }
  function attachRegisteredFace(html,source){
    if(typeof source!=='string'||source.length>600000||/<\/script/i.test(source))throw Error('face_source_invalid');
    function replaceOnce(before,after){
      if(html.split(before).length!==2)throw Error('face_binding_anchor_mismatch');
      html=html.replace(before,after);
    }
    const marker='<script>\nconst layers=';
    replaceOnce(marker,'<script>'+source+'</'+'script>\n'+marker);
    const imgs="const imgs=layers.map(l=>{let i=new Image();i.src=l.data;return i});";
    replaceOnce(imgs,imgs+'\n'+validFace.toString()+`
let registeredFace=null, registeredFaceState=null;
function drawRegisteredHead(){
 if(!validFace(registeredFaceState))return false;
 try{
  if(!registeredFace)registeredFace=globalThis.ZoeRegisteredFace.create(layers[1]);
  const image=registeredFace.render(imgs[1],...registeredFaceState);
  ctx.drawImage(image,layers[1].x,layers[1].y);
  return true;
 }catch(_){return false;}
}
`);
    replaceOnce(" piece(1,0,0,0,0,0); piece(0,0,0,0,0,0);\n drawExpressionOverlay(); drawEyelidGuides();",
      " const registeredHeadDrawn=drawRegisteredHead();if(!registeredHeadDrawn)piece(1,0,0,0,0,0); piece(0,0,0,0,0,0);\n if(!registeredHeadDrawn){drawExpressionOverlay(); drawEyelidGuides();}");
    replaceOnce('    for (const k of jointKeys) vals[k]=msg.pose[k];',
      '    registeredFaceState=validFace(msg.face)?msg.face.slice():null;\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
    return html;
  }
  async function verifyFaceSource(win){
    const controller=new win.AbortController();
    const timer=win.setTimeout(()=>controller.abort(),3000);
    try{
      const res=await win.fetch(FACE_SOURCE,{cache:'no-store',credentials:'same-origin',signal:controller.signal});
      if(!res.ok)throw Error('face_source_missing');
      const bytes=await res.arrayBuffer();
      if(bytes.byteLength>600000)throw Error('face_source_size');
      const digest=await win.crypto.subtle.digest('SHA-256',bytes);
      const hex=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
      if(hex!==FACE_SHA256)throw Error('face_source_checksum');
      return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
    }finally{win.clearTimeout(timer);}
  }
  function start(win,doc) {
    const host=doc.getElementById('zoePresence');
    const avatar=doc.getElementById('zoeAvatar');
    if (!host || !avatar || !win.ZoeV5MotionBridge || !win.ZoeMotionRig) return null;
    if (host.querySelector('.zoe-v510-primary-frame')) return null;
    const token=makeToken(win);
    let ready=false,alive=true,interval=null,frame=null,watchdog=null,lastSeen=0,posted=0;
    const now=()=>win.performance.now();
    let faceAvailable=false,emotionAvailable=false,emotionEnabled=false;
    const conversationMood=win.ZoeExpressionCandidate?.createConversationMood?.(now);
    const faceLease=createFaceLease(now);
    const speechFace=createSpeechFace(now);
    const autoBlink=createAutoBlink(now);
    const rearHair=createRearHairMotion(now);
    const headRoll=createHeadRoll(now);
    const attention=createVisualAttention(now);
    const activitySources=new Set();
    const attentionSources=['speech','speech-replacement','chat-request','input','drag','microphone'];
    const activity=()=>activitySources.has('speech')||activitySources.has('speech-replacement')?'speaking':activitySources.has('chat-request')?'thinking':activitySources.has('microphone')||activitySources.has('input')?'listening':activitySources.has('drag')?'working':'idle';
    const onPointer=evt=>{if(alive&&!doc.hidden&&faceLease.enabled()&&evt.isTrusted===true&&evt.pointerType==='mouse')attention.report('pointer',[evt.clientX,evt.clientY]);};
    const onPointerOut=evt=>{if(evt.relatedTarget==null)attention.release('pointer');};
    let autoBlinkEnabled=true;
    const reducedMotion=()=>win.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches===true;
    const voiceEvents=['start','mouth','end','cancel','error'];
    const onVoice=evt=>{if(alive&&!doc.hidden&&faceLease.enabled())speechFace.event(evt.type.slice('zoevoice:'.length),evt.detail);};
    const faceControl=Object.freeze({
      enable(enabled){
        const wasEnabled=faceLease.enabled();
        const accepted=faceLease.enable(enabled);
        if(accepted&&wasEnabled!==enabled){speechFace.clear();autoBlink.clear();attention.clear();rearHair.clear();headRoll.clear();conversationMood?.clear();emotionEnabled=false;}
        syncToggle();return accepted;
      },
      publish(behaviour){
        if(!alive||doc.hidden){faceLease.clear();return false;}
        return faceLease.publish(behaviour);
      },
      setAttentionActivity(source,on){
        if(!alive||!attentionSources.includes(source)||typeof on!=='boolean')return false;
        if(on)activitySources.add(source);else activitySources.delete(source);
        return true;
      },
      reportAttention(kind,point,ttl){return alive&&!doc.hidden&&faceLease.enabled()&&attention.report(kind,point,ttl);},
      releaseAttention(kind){attention.release(kind);},
      reportHeadRoll(degrees,ttl){return alive&&ready&&faceAvailable&&faceLease.enabled()&&!doc.hidden&&!reducedMotion()&&headRoll.report(degrees,ttl);},
      reportAffect(value){return alive&&ready&&faceLease.enabled()&&emotionEnabled&&!doc.hidden&&conversationMood?.report(value)===true;},
      setAutoBlink(enabled){
        if(!alive||typeof enabled!=='boolean')return false;
        if(autoBlinkEnabled!==enabled){autoBlinkEnabled=enabled;autoBlink.clear();}
        return true;
      },
      status:()=>({available:faceAvailable,enabled:faceLease.enabled(),autoBlink:autoBlinkEnabled,emotionAvailable,emotionEnabled})
    });
    const toggle=doc.getElementById('registeredFaceToggle'), emotionToggle=doc.getElementById('registeredEmotionToggle');
    function syncToggle(){
      if(toggle){toggle.disabled=!alive||!ready||!faceAvailable;toggle.checked=faceLease.enabled();}
      if(emotionToggle){emotionToggle.disabled=!alive||!ready||!emotionAvailable||!faceLease.enabled();emotionToggle.checked=emotionEnabled;}
    }
    const onToggle=()=>{if(alive&&ready&&faceAvailable)faceControl.enable(toggle.checked===true);syncToggle();};
    const onEmotion=()=>{emotionEnabled=!!(alive&&ready&&emotionAvailable&&faceLease.enabled()&&emotionToggle.checked);conversationMood?.clear();syncToggle();};
    toggle?.addEventListener('change',onToggle);
    emotionToggle?.addEventListener('change',onEmotion);
    syncToggle();
    win.ZoeV510RegisteredFace=faceControl;
    const stop = reason => {
      if (!alive) return;
      alive=false;
      faceLease.dispose();speechFace.clear();autoBlink.clear();attention.clear();rearHair.clear();headRoll.clear();activitySources.clear();conversationMood?.clear();emotionAvailable=emotionEnabled=false;faceAvailable=false;
      ready=false;
      syncToggle();toggle?.removeEventListener('change',onToggle);emotionToggle?.removeEventListener('change',onEmotion);
      win.ZoeV510PrimaryReady=false;
      delete doc.documentElement.dataset.zoeAvatar;
      if (avatar.dataset.rig === 'zoe-v510-primary') avatar.dataset.rig='painted-room-v0.4.2-recovery';
      win.removeEventListener('message',onMessage);
      win.removeEventListener('pagehide',onPageHide);
      doc.removeEventListener('visibilitychange',onVisibility);
      doc.removeEventListener('pointermove',onPointer);
      doc.removeEventListener('pointerout',onPointerOut);
      for(const type of voiceEvents)win.removeEventListener('zoevoice:'+type,onVoice);
      if (interval!=null) win.clearInterval(interval);
      if (watchdog!=null) win.clearTimeout(watchdog);
      if (frame) frame.remove();
      win.ZoeV510PrimaryStatus={ready:false,recovery:true,reason:String(reason)};
    };
    const onPageHide=()=>stop('pagehide');
    const onVisibility=()=>{if(doc.hidden){faceLease.clear();speechFace.clear();autoBlink.clear();attention.clear();rearHair.clear();headRoll.clear();conversationMood?.clear();}};
    const onMessage = evt => {
      if (!alive || !frame || evt.source!==frame.contentWindow) return;
      const msg=evt.data;
      if (!msg || msg.channel!==CHANNEL || msg.version!==1 || msg.token!==token) return;
      if (msg.type==='failed') {stop('preview_draw_failed');return;}
      if (msg.type!=='ready') return;
      const snap=win.ZoeMotionRig?.snapshot?.();
      if (!snap || !snap.ready) return;
      ready=true;
      emotionAvailable=faceAvailable&&!!conversationMood&&msg.expressionReady===true;
      if(!emotionAvailable)emotionEnabled=false;
      syncToggle();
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
      const pose=win.ZoeV5MotionBridge.poseFromState(state);
      // The main ZoeOS gait generator owns foot contact and timing. Send only
      // the two grounded contact booleans, never private world positions.
      const contacts=state.feet ? {
        left:state.feet.left.contact===true,
        right:state.feet.right.contact===true,
      } : {left:false,right:false};
      const frameRect=fitRect(avatar.getBoundingClientRect(),
        Math.max(1,win.innerWidth),Math.max(1,win.innerHeight));
      const worldTargets=snap.presence?.mode==='room' && frameRect
        && win.ZoeV510FootTargets && win.ZoeCharacter?.project
        ? win.ZoeV510FootTargets.targets(snap,frameRect,win.ZoeCharacter.project)
        : null;
      const targets=worldTargets && win.ZoeV510FootTargets.validTargets(worldTargets)
        ? worldTargets : null;
      // The receiver treats targets as *sole* points, not ankle joints. If the
      // room projection is unavailable, use the existing contact-only fallback.
      // Forward bounded gait roll for future calibrated ankle retargeting.
      // The current sandbox receiver ignores this optional metadata.
      const footRoll=win.ZoeGaitFootRoll?.fromSnapshot(snap)??null;
      let face=null;
      if(faceAvailable&&faceLease.enabled()){
        const act=activity(), reduced=reducedMotion();
        let base=speechFace.compose(faceLease.current());
        if(frameRect){
          // Original source eye centre is (350,166) on the 700x1000 canvas.
          const target=act==='speaking'?doc.getElementById('speechBubble'):(act==='listening'||act==='thinking')?doc.getElementById('chatInput'):null;
          const rect=target?.getBoundingClientRect();
          if(rect&&rect.width>0&&rect.height>0&&!reduced)attention.report('conversation_text',[rect.left+rect.width/2,rect.top+rect.height/2],200);
          else attention.release('conversation_text');
          base=attention.compose(base,[frameRect.left+350*frameRect.scale,frameRect.top+166*frameRect.scale],[Math.max(80,win.innerWidth*.35),Math.max(80,win.innerHeight*.35)],act,reduced);
        }
        face=autoBlink.compose(base,autoBlinkEnabled&&!reduced);
      }
      const secondaryAllowed=faceAvailable&&faceLease.enabled()&&!reducedMotion()&&!snap.paused&&!snap.suspended;
      const emotional=conversationMood?.step(activity(),secondaryAllowed&&emotionEnabled&&emotionAvailable);
      if(!face&&emotional&&[...emotional.expression,...emotional.brows].some(v=>v!==0))face=[0,0,0,0,0];
      const head=headRoll.step(secondaryAllowed);
      // The native lag is an angular deflection; the existing rear-hair shear
      // uses the opposite sign. Keep both contributions within its safe bound.
      const hair=secondary1090Clamp(rearHair.step(snap,secondaryAllowed)-head.hairLag,-3,3);
      frame.contentWindow?.postMessage({channel:CHANNEL,version:1,type:'pose',
        token,pose,contacts,targets,footRoll,
        face,hair,headRoll:head.roll,expression:emotional?.expression??null,brows:emotional?.brows??null},'*');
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
    doc.addEventListener('visibilitychange',onVisibility);
    doc.addEventListener('pointermove',onPointer,{passive:true});
    doc.addEventListener('pointerout',onPointerOut,{passive:true});
    for(const type of voiceEvents)win.addEventListener('zoevoice:'+type,onVoice);
    const initialize=async()=>{
      try {
        const verifiedHTML=await verifySource(win);
        if (!alive) return;
        const fixedHierarchy=await repairAndVerifyDistalHierarchy(win,verifiedHTML);
        if (!alive) return;
        const ikAlignedHTML=await repairAndVerifyIKConnectors(win,fixedHierarchy);
        if (!alive) return;
        let verifiedFaceHTML=ikAlignedHTML;
        try{
          const faceSource=await verifyFaceSource(win);
          if(!alive)return;
          verifiedFaceHTML=attachHeadRoll(attachRearHair(attachRegisteredFace(ikAlignedHTML,faceSource)));
          faceAvailable=true;
          if(conversationMood){try{verifiedFaceHTML=win.ZoeExpressionCandidate.attachLive(verifiedFaceHTML);}catch(_){/* base face remains usable */}}
        }catch(_){faceAvailable=false;}
        if(!alive)return;
        const stagedHTML=attachFootLockSource(verifiedFaceHTML);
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
  return Object.freeze({start,createHeadRoll,withHeadRoll,validHeadRoll,attachHeadRoll,createRearHairMotion,drawRearHairLayer,validHair,attachRearHair,createVisualAttention,createAutoBlink,blinkAt,createSpeechFace,createFaceLease,faceFromBehaviour,validFace,attachRegisteredFace,verifyFaceSource,FACE_SHA256,verifySource,repairDistalHierarchy,repairAndVerifyDistalHierarchy,repairIKConnectors,repairAndVerifyIKConnectors,attachFootLockSource,fitRect,SOURCE,SOURCE_SHA256,REPAIRED_HIERARCHY_SHA256,IK_CONNECTOR_SHA256,CHANNEL});
});
