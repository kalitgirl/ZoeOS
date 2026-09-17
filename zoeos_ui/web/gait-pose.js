/*
 * ZoeGaitPose — a small, deterministic, distance-driven 2D pose generator.
 * UMD: ZoeGaitPose.createGait() / require('./gait-pose').createGait().
 *
 * update(dtSeconds, roomMotionSnapshot, {paused, hidden, reducedMotion, energy, stress})
 * returns a detached pose. A roomMotionSnapshot supplies position {x,depth},
 * yaw (0 toward viewer, PI/2 right), gait and, optionally, speed/velocity/pace.
 * Actual position displacement, NOT speed or elapsed time alone, advances the
 * stride. Feed the same motion source every frame, including stationary frames.
 * Short alternating corrective steps restore neutral stance after a stop or
 * turn; they do not advance travel phase or slide a planted foot.
 *
 * Pose offsets forward/lift/bob/sway/hairLag are fractions of standing body
 * height; knee/roll/lean/armSwing are radians. Positive bob and lift mean UP.
 * A foot's world {x,depth} is its ground-plane endpoint: it does not drift
 * during contact. Its side offset is also supplied in body-height units.
 * Standing body height is .28 room units; hip width is .04 room units.
 * Use world endpoints for IK rather than independently cycling foot sprites.
 *
 * pause/hidden freeze all state. Reduced motion parks both feet without an
 * animated transition; no elapsed time or phase accumulates. faceViewer is a
 * heading request for the host's motion controller, not a second turn system.
 * A displaced first sample initializes the engine without a false giant step.
 * Teleports >.12 room units rebase the pose without simulating an unseen path.
 * Stable step variation and bounded secondary movement reduce loop repetition.
 * This is stylized procedural animation, not motion capture or clinical data.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZoeGaitPose = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const TAU = Math.PI * 2;
  const BODY_HEIGHT = .28;
  const HIP_WIDTH = .04;
  const MAX_STEP = 1 / 120;
  const SETTLE_TIME = .2;
  const STANCE_PHASE = .31;
  const PROFILES = Object.freeze({
    stroll:  {stride:.135, duty:.68, lift:.045, arm:.16, bob:.006, lean:.018, toe:.025, sway:.008, hop:0,twist:.010,head:.010},
    walk:    {stride:.160, duty:.62, lift:.062, arm:.24, bob:.009, lean:.035, toe:.020, sway:.010, hop:0,twist:.016,head:.014},
    brisk:   {stride:.185, duty:.57, lift:.078, arm:.33, bob:.011, lean:.065, toe:.020, sway:.011, hop:0,twist:.022,head:.018},
    tiptoe:  {stride:.110, duty:.72, lift:.034, arm:.12, bob:.004, lean:.030, toe:.300, sway:.006, hop:0,twist:.008,head:.012},
    run:     {stride:.240, duty:.38, lift:.145, arm:.62, bob:.030, lean:.150, toe:.050, sway:.008, hop:0,twist:.030,head:.012},
    skip:    {stride:.180, duty:.47, lift:.120, arm:.43, bob:.018, lean:.040, toe:.080, sway:.014, hop:.024,twist:.028,head:.024}
  });
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const finite = (v, fallback) => Number.isFinite(v) ? v : fallback;
  const copyPoint = p => ({x:p.x, depth:p.depth});
  const validPoint = p => p && Number.isFinite(p.x) && Number.isFinite(p.depth);
  const mixPoint = (a,b,t) => ({x:a.x+(b.x-a.x)*t, depth:a.depth+(b.depth-a.depth)*t});
  const ease = t => {t=clamp(t,0,1); return t*t*t*(t*(t*6-15)+10);};
  const angleDelta = (a,b) => Math.atan2(Math.sin(b-a),Math.cos(b-a));
  const heading = yaw => ({x:Math.sin(yaw), depth:-Math.cos(yaw)});
  // Stable hash-based variation: repeatable in tests and recordings, never
  // frame-to-frame noise. Zoe favours a subtly lighter left step.
  const variation = (serial,side) => {
    const wave=n=>Math.sin((serial+1)*12.9898+(side+2)*78.233+n*37.719);
    return {stride:1+wave(1)*.035+(side<0?.012:-.006),lift:1+wave(2)*.065+(side<0?.025:0),side:wave(3)*.0025};
  };
  function beside(p, yaw, side, forward=0) {
    const h=heading(yaw);
    return {x:p.x+Math.cos(yaw)*side*HIP_WIDTH/2+h.x*forward,
      depth:p.depth+Math.sin(yaw)*side*HIP_WIDTH/2+h.depth*forward};
  }
  function foot(side, phase, p, yaw) {
    const world=beside(p,yaw,side);
    return {side, phase, duty:PROFILES.walk.duty, world, contact:true,
      lift:0, roll:0, origin:PROFILES.walk.duty, start:copyPoint(world),
      target:copyPoint(world), settling:null, restPlanted:false, corrective:null,
      variation:{stride:1,lift:1,side:0}};
  }
  function createGait() {
    let initialized=false, position={x:.5,depth:.08}, yaw=0, clock=0;
    let phase=0, blend=0, lean=0, hairLag=0, speed=0, gait='walk';
    let params={...PROFILES.walk};
    let left=foot(-1,STANCE_PHASE,position,yaw), right=foot(1,STANCE_PHASE+.5,position,yaw);
    let reduced=false, idleTime=0,stepSerial=0,energy=.6,stress=.12;

    function park(p, a, keepClock) {
      position=copyPoint(p); yaw=a; phase=0;blend=0;lean=0;hairLag=0;speed=0;
      // A neutral planted foot starts midway through support. Starting it at
      // heel-strike would leave it .10 room units behind before its first lift.
      left=foot(-1,STANCE_PHASE,position,yaw);right=foot(1,STANCE_PHASE+.5,position,yaw);
      idleTime=0;stepSerial=0;
      if(!keepClock) clock=0;
      initialized=true;
    }
    function reset(p={x:.5,depth:.08}) {
      if(!validPoint(p)) throw new TypeError('reset needs finite x and depth');
      gait='walk';params={...PROFILES.walk};reduced=false;
      park(p,0,false);
      return snapshot();
    }
    function beginSwing(f,p,a) {
      f.contact=false; f.restPlanted=false; f.settling=null;
      f.origin=f.phase; f.start=copyPoint(f.world);
      f.variation=variation(stepSerial++,f.side);
      // Freeze a world landing target at lift-off. A moving target would carry
      // the foot forward at touchdown and produce the familiar skating effect.
      const styledStride=params.stride*f.variation.stride;
      const distanceToLand=(1-f.phase)*styledStride;
      const lead=styledStride*f.duty/2;
      f.target=beside(p,a,f.side*1+f.variation.side,distanceToLand+lead);
    }
    function swingAt(f) {
      const progress=clamp((f.phase-f.origin)/Math.max(1e-9,1-f.origin),0,1);
      f.world=mixPoint(f.start,f.target,ease(progress));
      f.lift=params.lift*f.variation.lift*Math.sin(Math.PI*progress);
    }
    function advanceFoot(f,delta,p0,p1,a0,a1) {
      f.settling=null;
      if(f.restPlanted && f.phase<f.duty) f.restPlanted=false;
      // A foot that settled mid-swing can lift off smoothly from the same spot.
      // Near touchdown, keep it planted until the following regular step.
      if(f.contact && f.restPlanted && f.phase>=f.duty && f.phase<.92)
        beginSwing(f,p0,a0);
      let remaining=delta, consumed=0;
      while(remaining>1e-12) {
        const edge=f.contact && f.phase<f.duty ? f.duty : 1;
        const increment=Math.min(remaining,Math.max(0,edge-f.phase));
        f.phase+=increment;remaining-=increment;consumed+=increment;
        if(!f.contact) swingAt(f);
        const t=delta>0?clamp(consumed/delta,0,1):1;
        const p=mixPoint(p0,p1,t), a=a0+angleDelta(a0,a1)*t;
        if(f.phase>=1-1e-12) {
          if(!f.contact) f.world=copyPoint(f.target);
          f.phase=0;f.contact=true;f.lift=0;f.restPlanted=false;
          f.duty=params.duty; // Lock support timing for the entire next cycle.
        } else if(f.contact && f.phase>=f.duty-1e-12 && !f.restPlanted) {
          beginSwing(f,p,a);
        }
        if(increment===0 && f.contact && f.restPlanted && edge===1) break;
      }
    }
    function settleFoot(f,dt) {
      if(f.contact) return;
      if(!f.settling) f.settling={time:0,lift:f.lift};
      f.settling.time+=dt;
      f.lift=f.settling.lift*(1-ease(f.settling.time/SETTLE_TIME));
      // The foot descends at its last ground endpoint: no lateral slide.
      if(f.settling.time>=SETTLE_TIME-1e-12) {
        f.lift=0;f.contact=true;f.restPlanted=true;f.settling=null;
      }
    }
    function beginCorrection(f,p,a) {
      const target=beside(p,a,f.side);
      const error=Math.hypot(target.x-f.world.x,target.depth-f.world.depth);
      f.corrective={start:copyPoint(f.world),target,time:0,
        duration:.24+.16*clamp(error/.12,0,1),height:.025+.025*clamp(error/.08,0,1)};
      f.contact=false;f.settling=null;
    }
    function correctFoot(f,dt) {
      const c=f.corrective;
      if(!c) return;
      c.time+=dt;
      const progress=clamp(c.time/c.duration,0,1), eased=ease(progress);
      f.world=mixPoint(c.start,c.target,eased);
      f.lift=c.height*Math.sin(Math.PI*eased);
      if(progress>=1) {
        f.world=copyPoint(c.target);f.lift=0;f.contact=true;
        f.restPlanted=true;f.corrective=null;
      }
    }
    function correctStance(p,a,dt) {
      idleTime+=dt;
      // Finish an airborne traveling foot before starting a new corrective
      // step. At most one correction is airborne; the other foot supports her.
      if(left.corrective || right.corrective) {
        correctFoot(left,dt);correctFoot(right,dt);return;
      }
      settleFoot(left,dt);settleFoot(right,dt);
      if(idleTime<.12 || !left.contact || !right.contact) return;
      const error=f=>{const target=beside(p,a,f.side);return Math.hypot(target.x-f.world.x,target.depth-f.world.depth);};
      const l=error(left),r=error(right);
      if(Math.max(l,r)>.006) beginCorrection(l>=r?left:right,p,a);
    }
    function earlyPickup(f,other,p,a) {
      if(!f.contact || f.corrective || (!other.contact && gait!=='run' && gait!=='skip')) return;
      const h=heading(a),behind=(f.world.x-p.x)*h.x+(f.world.depth-p.depth)*h.depth;
      if(behind<-.04-1e-10 && f.phase<f.duty) {
        // Shorten an overreaching support phase; retain the exact world point
        // until lift-off and keep the normal (short) swing distance afterward.
        f.phase=f.duty;beginSwing(f,p,a);
      }
    }
    function footPose(f) {
      const h=heading(yaw), dx=f.world.x-position.x, dz=f.world.depth-position.depth;
      const forward=(dx*h.x+dz*h.depth)/BODY_HEIGHT;
      const side=(dx*Math.cos(yaw)+dz*Math.sin(yaw))/BODY_HEIGHT;
      // Foot rolls from a slight heel contact to toe push-off. Tiptoe retains
      // raised heels through support; the ground endpoint remains unchanged.
      const supportProgress=clamp(f.phase/Math.max(.001,f.duty),0,1);
      const toe=params.toe*blend;
      const progress=clamp((f.phase-f.origin)/Math.max(1e-9,1-f.origin),0,1);
      const roll=f.contact ? toe+blend*(-.08+.20*supportProgress)
        : toe+blend*(.12-.20*ease(progress)-.30*Math.sin(Math.PI*progress));
      return {forward,side,lift:f.lift,knee:clamp(.07+f.lift*5.8+blend*.05,.04,1.35),
        roll,contact:f.contact,world:copyPoint(f.world)};
    }
    function snapshot() {
      const wave=Math.sin(TAU*phase), stepWave=1-Math.cos(TAU*2*phase);
      const hop=params.hop*Math.pow(Math.max(0,Math.sin(TAU*2*phase+.3)),2);
      const moving=blend;
      const breath=(.5+.5*Math.sin(clock*(1.35+energy*.35)))*(.0022+.0012*stress)*(1-moving*.72);
      const personality=.82+.28*energy-.12*stress;
      return {clock,phase,blend,
        bob:reduced?0:(params.bob*stepWave+hop)*blend+.0015*Math.sin(clock*1.7)*(1-blend),
        sway:reduced?0:params.sway*wave*blend,
        lean,armSwing:params.arm*wave*blend*personality,hairLag,
        torsoTwist:reduced?0:-params.twist*wave*moving*personality,
        shoulderRoll:reduced?0:params.twist*Math.sin(TAU*phase+.7)*moving,
        headTilt:reduced?0:params.head*Math.sin(TAU*phase-.45)*moving+.006*Math.sin(clock*.73)*(1-moving),
        breath:reduced?0:breath,
        left:footPose(left),right:footPose(right),gait,speed,
        bodyHeight:BODY_HEIGHT,hipWidth:HIP_WIDTH};
    }
    function update(dt,motion={},options={}) {
      if(options.paused||options.hidden) return snapshot();
      if(!Number.isFinite(dt)||dt<=0) return snapshot();
      const duration=Math.min(dt,.1);
      const p=validPoint(motion.position)?copyPoint(motion.position):copyPoint(position);
      const a=finite(motion.yaw,yaw);
      const selected=Object.prototype.hasOwnProperty.call(PROFILES,motion.gait)?motion.gait:'walk';
      if(!initialized) park(p,a,true);
      if(options.reducedMotion) {
        if(!reduced || p.x!==position.x || p.depth!==position.depth || a!==yaw) park(p,a,true);
        reduced=true;return snapshot();
      }
      if(reduced) {park(p,a,true);reduced=false;}
      const distance=Math.hypot(p.x-position.x,p.depth-position.depth);
      if(distance>.12) {park(p,a,true);return snapshot();}
      const start=copyPoint(position), startYaw=yaw;
      const actualSpeed=distance/duration;
      const targetEnergy=clamp(finite(options.energy,finite(motion.energy,.6)),0,1);
      const targetStress=clamp(finite(options.stress,finite(motion.stress,.12)),0,1);
      const steps=Math.max(1,Math.ceil(duration/MAX_STEP-1e-10));
      const step=duration/steps;
      gait=selected;
      const target=PROFILES[gait];
      // Reconstruct the small traveled segment at 120 Hz. The room controller
      // already bounds acceleration/heading; we never create extra root motion.
      for(let i=0;i<steps;i++) {
        const p0=mixPoint(start,p,i/steps), p1=mixPoint(start,p,(i+1)/steps);
        const a0=startYaw+angleDelta(startYaw,a)*i/steps;
        const a1=startYaw+angleDelta(startYaw,a)*(i+1)/steps;
        const alpha=1-Math.exp(-step/.25);
        for(const key of Object.keys(params)) params[key]+=(target[key]-params[key])*alpha;
        energy+=(targetEnergy-energy)*(1-Math.exp(-step/.45));
        stress+=(targetStress-stress)*(1-Math.exp(-step/.65));
        const walking=actualSpeed>1e-7;
        blend+=(clamp(actualSpeed/.028,0,1)-blend)*(1-Math.exp(-step/.14));
        if(walking) {
          idleTime=0;
          const delta=(distance/steps)/params.stride;
          earlyPickup(left,right,p0,a0);earlyPickup(right,left,p0,a0);
          for(const f of [left,right]) {
            if(f.corrective) {
              // A movement command may interrupt settling. Finish the short
              // airborne step continuously while keeping its cycle in sync.
              f.phase=(f.phase+delta)%1;correctFoot(f,step);
            } else advanceFoot(f,delta,p0,p1,a0,a1);
          }
          phase=(phase+delta)%1;
        } else correctStance(p1,a1,step);
        const leanTarget=params.lean*blend*clamp(actualSpeed/.12,.35,1.5);
        lean+=(leanTarget-lean)*(1-Math.exp(-step/.19));
        const turnRate=angleDelta(a0,a1)/step;
        const hairTarget=clamp(-turnRate*.005-lean*.07-Math.sin(TAU*phase-.55)*blend*.008,-.035,.035);
        hairLag+=(hairTarget-hairLag)*(1-Math.exp(-step/.22));
        clock+=step;position=p1;yaw=a1;speed=actualSpeed;
      }
      // Avoid accumulated rounding of the root location across frame rates.
      position=p;yaw=a;
      return snapshot();
    }
    return {update,snapshot,reset};
  }
  return {createGait,BODY_HEIGHT,HIP_WIDTH};
});
