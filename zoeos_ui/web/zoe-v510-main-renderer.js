/* Zoe v5.10 — source-art full-body primary renderer.
 * The 17 aligned sprite PNGs are the canonical images from the owner's source
 * archive. This module never rewrites their pixels, the identity profile or voice.
 * Uses ZoeGaitPose world endpoints to lock each grounded foot in world-space.
 * The older painted renderer remains a fall-through if loading/painting fails.
 */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeV510MainRenderer=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const W=700,H=1000,BASE='/assets/zoe-v510/source/';
  const NAMES=Object.freeze([
    'hair_back','hair_swept_behind','foot_screen_left','foot_screen_right',
    'lower_leg_screen_left','lower_leg_screen_right',
    'upper_leg_screen_left','upper_leg_screen_right',
    'hand_screen_left','hand_screen_right','forearm_screen_left','forearm_screen_right',
    'upper_arm_screen_left','upper_arm_screen_right','torso','head_original','hair_front_fringe',
  ]);
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const n=(v,f=0)=>Number.isFinite(v)?v:f;
  const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];
  const add=(a,b)=>[a[0]+b[0],a[1]+b[1]];
  const length=v=>Math.hypot(v[0],v[1]);
  const rot=(v,a)=>[v[0]*Math.cos(a)-v[1]*Math.sin(a),v[0]*Math.sin(a)+v[1]*Math.cos(a)];
  const mul=(v,s)=>[v[0]*s,v[1]*s];
  function solveKnee(hip,ankle,upper,lower,direction){
    const dx=ankle[0]-hip[0],dy=ankle[1]-hip[1];
    const dist=Math.hypot(dx,dy)||1e-6;
    const reach=clamp(dist,Math.abs(upper-lower)+1e-4,upper+lower-1e-4);
    const along=(upper*upper-lower*lower+reach*reach)/(2*reach);
    const bend=Math.sqrt(Math.max(0,upper*upper-along*along));
    return [hip[0]+dx/dist*along+dy/dist*bend*direction,
            hip[1]+dy/dist*along-dx/dist*bend*direction];
  }
  function baseLayers(manifest,bounds){
    if(!manifest||!bounds||JSON.stringify(manifest.canvas)!=='[700,1000]'||
      JSON.stringify(bounds.canvas)!=='[700,1000]'||manifest.layers?.length!==17)throw Error('Invalid v5.10 source layer manifest');
    const ids=new Set();
    const items=manifest.layers.map(layer=>{
      if(!NAMES.includes(layer.id)||ids.has(layer.id)||
        !layer.alignedFile?.startsWith('Aligned_PNG/')||
        !bounds.layers?.[layer.id]||bounds.layers[layer.id].file!==layer.alignedFile)throw Error('Invalid source layer inventory');
      ids.add(layer.id);
      const rect=bounds.layers[layer.id].rect;
      if(!Array.isArray(rect)||rect.length!==4||rect.some(x=>!Number.isInteger(x))||
        rect[2]<=0||rect[3]<=0||rect[0]<0||rect[1]<0||rect[0]+rect[2]>W||rect[1]+rect[3]>H)throw Error('Invalid crop geometry');
      return {id:layer.id,index:layer.drawOrderBottomToTop,path:layer.alignedFile,rect,
              part:layer.rigPart||null};
    });
    if(ids.size!==NAMES.length||items.some(x=>!Number.isInteger(x.index)))throw Error('Incomplete source layers');
    items.sort((a,b)=>a.index-b.index);
    return items;
  }
  async function load({prefix=BASE,fetchImpl,imageFactory}={}){
    const fetcher=fetchImpl||(typeof fetch==='function'?fetch:null);
    if(!fetcher)throw Error('Missing fetch API');
    const json=async path=>{
      const resp=await fetcher(prefix+path,{cache:'no-store'});
      if(!resp.ok)throw Error('Missing v5.10 source asset '+path);
      return resp.json();
    };
    const [manifest,bounds]=await Promise.all([json('layer_manifest.json'),json('render_bounds.json')]);
    const layers=baseLayers(manifest,bounds);
    const images={};
    const factory=imageFactory||(()=>new Image());
    await Promise.all(layers.map(async layer=>{
      const img=factory();img.decoding='async';img.src=prefix+layer.path;
      if(typeof img.decode==='function')await img.decode();
      else await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(new Error('Could not load '+layer.path));});
      if((img.naturalWidth||img.width)!==W||(img.naturalHeight||img.height)!==H)throw Error('Unexpected layer canvas '+layer.path);
      images[layer.id]=img;
    }));
    return Object.freeze({layers,images,version:'5.10.00',canvas:[W,H]});
  }
  function createRenderer({canvas,art,character,makeCanvas}={}){
    if(!canvas||!art||art.version!=='5.10.00'||!character||typeof character.project!=='function')throw Error('v5.10 source renderer requires verified art and room geometry');
    const ctx=canvas.getContext('2d');
    if(!ctx)throw Error('v5.10 canvas unavailable');
    const layers=art.layers;
    const byId=Object.fromEntries(layers.map(x=>[x.id,x]));
    const parts={};
    for(const layer of layers)if(layer.part){
      if(!Array.isArray(layer.part.restA)||!Array.isArray(layer.part.restB)||
        layer.part.restA.length!==2||layer.part.restB.length!==2)throw Error('Missing rig anchors '+layer.id);
      parts[layer.id]=layer.part;
    }
    let width=1000,height=640,dpr=1,disposed=false,draws=0,lastDrawTime=0;
    function resize(w,h,pixelRatio=1){
      width=Math.max(1,n(w,1000));height=Math.max(1,n(h,640));dpr=clamp(n(pixelRatio,1),1,2);
      canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
    }
    function drawRigid(id,pivot,angle=0,shift=[0,0]){
      const layer=byId[id],img=art.images[id];
      if(!layer||!img)throw Error('Missing image '+id);
      const [x,y,w,h]=layer.rect;
      ctx.save();ctx.translate(pivot[0]+shift[0],pivot[1]+shift[1]);ctx.rotate(angle);
      ctx.translate(-pivot[0],-pivot[1]);ctx.drawImage(img,x,y,w,h,x,y,w,h);ctx.restore();
    }
    function drawSegment(id,dA,dB){
      const layer=byId[id],img=art.images[id],part=parts[id];
      if(!img||!part)throw Error('Unbound v5.10 limb '+id);
      const from=sub(part.restB,part.restA),to=sub(dB,dA);
      const size=length(from)||1,scale=clamp(length(to)/size,.69,1.36);
      const angle=Math.atan2(to[1],to[0])-Math.atan2(from[1],from[0]);
      const [x,y,w,h]=layer.rect;
      ctx.save();ctx.translate(dA[0],dA[1]);ctx.rotate(angle);ctx.scale(scale,scale);
      ctx.translate(-part.restA[0],-part.restA[1]);ctx.drawImage(img,x,y,w,h,x,y,w,h);ctx.restore();
    }
    // Temporary, separately drawn wardrobe over the original skin-only model.
    // It does not alter source artwork or her canonical body proportions.
    function drawWardrobe(sway,bob){
      ctx.save();ctx.translate(sway,-bob);
      const sweater=ctx.createLinearGradient(240,250,465,510);
      sweater.addColorStop(0,'#55328f');sweater.addColorStop(.55,'#36205c');sweater.addColorStop(1,'#24123c');
      ctx.fillStyle=sweater;
      ctx.beginPath();ctx.moveTo(280,242);
      ctx.quadraticCurveTo(305,226,326,246);
      ctx.quadraticCurveTo(350,275,374,246);
      ctx.quadraticCurveTo(397,222,424,245);
      ctx.quadraticCurveTo(446,247,458,290);
      ctx.lineTo(476,385);ctx.quadraticCurveTo(465,402,449,391);
      ctx.lineTo(446,476);ctx.quadraticCurveTo(440,521,350,522);
      ctx.quadraticCurveTo(261,521,255,476);
      ctx.lineTo(251,391);ctx.quadraticCurveTo(229,398,226,380);
      ctx.lineTo(242,282);ctx.quadraticCurveTo(251,241,280,242);ctx.closePath();ctx.fill();
      ctx.strokeStyle='rgba(191,153,231,.25)';ctx.lineWidth=3;
      ctx.beginPath();ctx.moveTo(257,468);ctx.quadraticCurveTo(351,491,446,469);ctx.stroke();
      ctx.strokeStyle='rgba(208,169,255,.15)';ctx.lineWidth=2;
      ctx.beginPath();ctx.moveTo(281,276);ctx.quadraticCurveTo(349,301,421,273);ctx.stroke();
      // Opaque comfortable shorts cover the pelvic region; drawn independently.
      const shorts=ctx.createLinearGradient(285,490,424,560);
      shorts.addColorStop(0,'#241c36');shorts.addColorStop(1,'#0d0d1c');
      ctx.fillStyle=shorts;
      ctx.beginPath();ctx.moveTo(275,490);ctx.lineTo(428,490);
      ctx.quadraticCurveTo(433,520,429,556);
      ctx.lineTo(364,560);ctx.lineTo(350,548);ctx.lineTo(338,560);
      ctx.lineTo(272,556);ctx.quadraticCurveTo(267,526,275,490);ctx.closePath();ctx.fill();
      ctx.strokeStyle='#684495';ctx.lineWidth=4;
      ctx.beginPath();ctx.moveTo(283,496);ctx.lineTo(417,496);ctx.stroke();
      ctx.restore();
    }
    function drawAccessories(sway,bob){
      ctx.save();ctx.translate(sway,-bob);
      // Purple heart choker, worn over the source skin and below the hair.
      ctx.fillStyle='#21192f';ctx.beginPath();ctx.ellipse(350,219,27,7,0,0,Math.PI*2);ctx.fill();
      ctx.fillStyle='#9867d5';ctx.beginPath();
      ctx.moveTo(350,218);ctx.bezierCurveTo(340,211,338,222,350,231);
      ctx.bezierCurveTo(362,222,360,211,350,218);ctx.fill();
      ctx.restore();
    }
    function drawHat(headPivot,tilt){
      ctx.save();ctx.translate(headPivot[0],headPivot[1]);ctx.rotate(tilt);
      ctx.translate(-headPivot[0],-headPivot[1]);
      // Removable captain's hat overlay: keeps the original hair intact.
      const cap=ctx.createLinearGradient(290,20,400,83);
      cap.addColorStop(0,'#342452');cap.addColorStop(1,'#16132d');
      ctx.fillStyle=cap;ctx.beginPath();ctx.moveTo(297,66);
      ctx.quadraticCurveTo(302,28,347,31);ctx.quadraticCurveTo(404,24,407,66);
      ctx.lineTo(401,79);ctx.quadraticCurveTo(348,89,294,78);ctx.closePath();ctx.fill();
      ctx.fillStyle='#302345';ctx.beginPath();ctx.ellipse(350,78,70,12,0,Math.PI,0);ctx.fill();
      ctx.strokeStyle='#bb9759';ctx.lineWidth=3;ctx.beginPath();ctx.moveTo(302,68);
      ctx.quadraticCurveTo(350,80,400,68);ctx.stroke();
      ctx.fillStyle='#d1b36a';ctx.beginPath();ctx.arc(350,59,5,0,Math.PI*2);ctx.fill();
      ctx.restore();
    }
    function targets(motion,pose,scale){
      const base=character.project(motion.position);
      const bob=clamp(n(pose.bob),-.05,.1)*940;
      const sway=clamp(n(pose.sway),-.06,.06)*940;
      const legs={};
      for(const [name,side,bend] of [['left','screen_left',1],['right','screen_right',-1]]){
        const f=pose[name]||{},x=name==='left'?300:400;
        const upper=parts['upper_leg_'+side], lower=parts['lower_leg_'+side], foot=parts['foot_'+side];
        const hip=add(upper.restA,[sway,-bob]);
        const toe=(f.world && Number.isFinite(f.world.x) && Number.isFinite(f.world.depth))
          ? (()=>{const p=character.project(f.world);return [350+(p.x-base.x)/scale,946+(p.y-base.y)/scale-clamp(n(f.lift),0,.23)*940];})()
          : [x,946];
        const footRoll=clamp(n(f.roll),-.5,.5);
        const ankle=add(toe,rot(sub(foot.restA,foot.restB),footRoll));
        const knee=solveKnee(hip,ankle,length(sub(upper.restB,upper.restA)),
                             length(sub(lower.restB,lower.restA)),bend);
        legs[name]={hip,knee,ankle,toe,contact:f.contact===true,world:f.world||null};
      }
      const arms={};
      for(const [side,sign] of [['screen_left',1],['screen_right',-1]]){
        const up=parts['upper_arm_'+side],fore=parts['forearm_'+side],hand=parts['hand_'+side];
        const shoulder=add(up.restA,[sway,-bob]);
        const angle=clamp(n(pose.armSwing),-1,1)*.55*sign;
        const elbow=add(shoulder,rot(sub(up.restB,up.restA),angle));
        const wrist=add(elbow,rot(sub(fore.restB,fore.restA),angle*.86));
        const fingertip=add(wrist,rot(sub(hand.restB,hand.restA),angle*.72));
        arms[side]={shoulder,elbow,wrist,fingertip};
      }
      return {legs,arms,sway,bob};
    }
    function draw(motion,pose={},options={}){
      if(disposed)return;
      if(!motion||!motion.position)throw Error('v5.10 motion unavailable');
      const ratio=options.layout||character.layoutFor(width,height,motion.position,options.compact);
      const world=character.project(motion.position),scale=ratio.bodyHeight/946;
      if(!(scale>0))throw Error('v5.10 invalid scale');
      const {legs,arms,sway,bob}=targets(motion,pose,scale);
      ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,canvas.width,canvas.height);
      ctx.setTransform(dpr*ratio.fit,0,0,dpr*ratio.fit,dpr*ratio.ox,dpr*ratio.oy);
      ctx.save();ctx.translate(world.x,world.y);ctx.scale(scale,scale);ctx.translate(-350,-946);
      const headPivot=[350+sway,235-bob];
      for(const layer of layers){
        const id=layer.id;
        if(id==='hair_back'||id==='hair_swept_behind'){
          drawRigid(id,headPivot,clamp(n(pose.headTilt),-.17,.17)+clamp(n(pose.hairLag),-.02,.02)*5);
        }else if(id.startsWith('upper_leg_')||id.startsWith('lower_leg_')||id.startsWith('foot_')){
          const side=id.endsWith('_left')?'left':'right';
          const leg=legs[side];
          if(id.startsWith('upper_leg'))drawSegment(id,leg.hip,leg.knee);
          else if(id.startsWith('lower_leg'))drawSegment(id,leg.knee,leg.ankle);
          else drawSegment(id,leg.ankle,leg.toe);
        }else if(id.includes('arm_')||id.startsWith('hand_')){
          const side=id.endsWith('_left')?'screen_left':'screen_right',arm=arms[side];
          if(id.startsWith('upper_arm'))drawSegment(id,arm.shoulder,arm.elbow);
          else if(id.startsWith('forearm'))drawSegment(id,arm.elbow,arm.wrist);
          else drawSegment(id,arm.wrist,arm.fingertip);
        }else if(id==='torso'){
          drawRigid(id,[350,480],clamp(n(pose.lean),-.12,.12)*.12,[sway,-bob]);
          drawWardrobe(sway,bob);drawAccessories(sway,bob);
        }else if(id==='head_original'||id==='hair_front_fringe'){
          drawRigid(id,headPivot,clamp(n(pose.headTilt),-.17,.17),[sway,-bob]);
          if(id==='hair_front_fringe')drawHat(headPivot,clamp(n(pose.headTilt),-.17,.17));
        }
      }
      ctx.restore();draws++;lastDrawTime=n(options.time);
    }
    return {
      resize,draw,
      destroy(){disposed=true;ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,canvas.width,canvas.height);},
      capabilities:{fullBody:true,layeredArt:true,sourceRig:'5.10.00',worldPlantedSoles:true,views:1,voice:false,experimental:true},
      snapshot(){return {sourceRig:'5.10.00',width,height,draws,time:lastDrawTime,views:1};},
      targetFeet(motion,pose,scale){return targets(motion,pose,scale).legs;},
    };
  }
  return Object.freeze({VERSION:'5.10.00',NAMES,baseLayers,load,createRenderer,solveKnee});
});