(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ZoeCharacter=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  // Painted 2D mesh, not a recovered 3D model or skeletal asset. Original PNG stays intact.
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
  const smooth=(a,b,x)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t);};
  const lerp=(a,b,t)=>a+(b-a)*t;
  const TAU=Math.PI*2;
  function project(p){return {x:500+(p.x-.5)*2*(395-p.depth*157),y:570-p.depth*335};}
  function layoutFor(width,height,position,compact=false){
    // A portrait column used to shrink Zoe to a tiny icon. Bound her visual
    // height on narrow rooms while keeping the same world-space foot targets.
    const roomBoost=compact?1:clamp(650/width,1,1.65);
    const p=project(position),bodyHeight=320*roomBoost/(1+position.depth*1.15);
    const fit=compact?Math.max(0,Math.min(width/(bodyHeight*.7),(height-12)/(bodyHeight*1.12))):Math.max(0,Math.min(width/1000,height/640));
    return {bodyHeight,fit,ox:compact?width/2-p.x*fit:(width-1000*fit)/2,
      oy:compact?height-12-p.y*fit:(height-640*fit)/2};
  }
  function unproject(x,y){const depth=clamp((570-y)/335,.04,.88);return {x:clamp(.5+(x-500)/(2*(395-depth*157)),.13,.87),depth};}
  function wrap(x){return ((x+Math.PI)%TAU+TAU)%TAU-Math.PI;}
  function viewForYaw(yaw,previous){
    yaw=wrap(Number.isFinite(yaw)?yaw:0);
    // Keep the current view through small heading corrections at a boundary.
    // Clear turns still select side/back artwork rather than facing the screen.
    if(previous==='front'&&Math.abs(yaw)<.76)return 'front';
    if(previous==='back'&&Math.abs(yaw)>2.38)return 'back';
    if(previous==='right'&&yaw>.60&&yaw<2.54)return 'right';
    if(previous==='left'&&yaw<-.60&&yaw>-2.54)return 'left';
    return Math.abs(yaw)<.68?'front':Math.abs(yaw)>2.46?'back':yaw>0?'right':'left';
  }
  const FACING_VIEWS=Object.freeze(['back','left','right','front']);
  function createFacingBlend(){
    let target='front',lastTime=null;
    let weights={back:0,left:0,right:0,front:1};
    function snapshot(){return {target,weights:{...weights}};}
    function update(yaw,time,{immediate=false}={}){
      const now=Number.isFinite(time)?time:(lastTime===null?0:lastTime);
      target=viewForYaw(yaw,lastTime===null?undefined:target);
      if(immediate||lastTime===null){
        for(const view of FACING_VIEWS)weights[view]=view===target?1:0;
      }else{
        const dt=clamp(now-lastTime,0,.1);
        // Continue from every currently visible view when a turn is interrupted.
        // Exponential damping is independent of frame rate and has no restart.
        const alpha=-Math.expm1(-dt/.055);
        for(const view of FACING_VIEWS)weights[view]+=((view===target?1:0)-weights[view])*alpha;
        if(1-weights[target]<1e-6){
          for(const view of FACING_VIEWS)weights[view]=view===target?1:0;
        }
      }
      lastTime=now;
      return snapshot();
    }
    return {update,snapshot};
  }
  function solveKnee(hip,ankle,a,b,bend){
    const dx=ankle.x-hip.x,dy=ankle.y-hip.y,d=Math.hypot(dx,dy)||.001;
    const reach=clamp(d,Math.abs(a-b)+.001,a+b-.001);
    const along=(a*a-b*b+reach*reach)/(2*reach);
    const h=Math.sqrt(Math.max(0,a*a-along*along));
    return {x:hip.x+dx/d*along+dy/d*h*bend,y:hip.y+dy/d*along-dx/d*h*bend};
  }
  const views={
    front:{rect:[75,0,480,1024],center:250,sole:1008,hips:[[199,512],[303,512]],knees:[[181,687],[297,687]],ankles:[[180,835],[316,835]],feet:[[188,1008],[316,1008]],arms:[[151,299,86,551],[361,299,427,551]]},
    left:{rect:[640,0,340,1024],center:160,sole:1008,hips:[[143,514],[178,514]],knees:[[126,683],[194,683]],ankles:[[129,831],[219,831]],feet:[[102,1008],[217,1008]],arms:[[107,297,64,550],[156,297,193,550]]},
    back:{rect:[1040,0,430,1024],center:215,sole:1008,hips:[[159,521],[277,521]],knees:[[164,686],[274,686]],ankles:[[143,831],[307,831]],feet:[[144,1008],[307,1008]],arms:[[107,300,40,550],[331,300,386,550]]}
  };
  function makeSurface(w,h,makeCanvas){const c=makeCanvas?makeCanvas(w,h):document.createElement('canvas');c.width=w;c.height=h;return c;}
  function keyedView(atlas,spec,makeCanvas){
    const c=makeSurface(spec.rect[2],spec.rect[3],makeCanvas),ctx=c.getContext('2d',{willReadFrequently:true});
    ctx.drawImage(atlas,...spec.rect,0,0,c.width,c.height);
    const im=ctx.getImageData(0,0,c.width,c.height),d=im.data;
    for(let i=0;i<d.length;i+=4){const excess=d[i+1]-Math.max(d[i],d[i+2]);const keep=1-smooth(25,110,excess);d[i+3]=Math.round(d[i+3]*keep);if(keep<1)d[i+1]=Math.min(d[i+1],Math.max(d[i],d[i+2]));}
    ctx.putImageData(im,0,0);return c;
  }
  function splitParts(image,spec,makeCanvas){
    const isSide=spec===views.left;
    const seam=isSide?[[160,500],[154,620],[165,760],[176,870],[180,1024]]:spec===views.front?[[250,500],[248,650],[250,820],[255,1024]]:[[215,500],[215,650],[220,820],[220,1024]];
    const outer=isSide?[86,320]:spec===views.front?[140,365]:[110,341];
    // Resolve each mask once into a raster surface and release temporary clipping canvases.
    function rasterize(c){const pixels=c.getContext('2d').getImageData(0,0,c.width,c.height),flat=makeSurface(c.width,c.height,makeCanvas);flat.getContext('2d').putImageData(pixels,0,0);c.width=1;c.height=1;return flat;}
    function part(path,bounds){const c=makeSurface(image.width,image.height,makeCanvas),cx=c.getContext('2d');cx.save();cx.beginPath();path.forEach((p,i)=>i?cx.lineTo(...p):cx.moveTo(...p));cx.closePath();cx.clip();cx.drawImage(image,0,0);cx.restore();return {image:rasterize(c),bounds};}
    const left=part([[outer[0],500],...seam,[outer[0],1024]], [outer[0]-10,500,Math.max(...seam.map(p=>p[0]))+4,1024]);
    const right=part([...seam,[outer[1],1024],[outer[1],500]], [Math.min(...seam.map(p=>p[0]))-4,500,outer[1]+10,1024]);
    const c=makeSurface(image.width,image.height,makeCanvas),cx=c.getContext('2d');cx.drawImage(image,0,0);
    cx.clearRect(0,580,c.width,c.height-580);cx.clearRect(outer[0],522,outer[1]-outer[0],58);
    // Torso and hands remain in front; legs are independent meshes underneath.
    const torsoBounds=[0,0,c.width,580];
    return {torso:{image:rasterize(c),bounds:torsoBounds},left,right};
  }
  function bonePoint(x,y,a,b,c,d){
    const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy),u=((x-a[0])*dx+(y-a[1])*dy)/(len*len),v=((x-a[0])*(-dy)+(y-a[1])*dx)/len;
    const tx=d.x-c.x,ty=d.y-c.y,tl=Math.hypot(tx,ty)||1;
    return {x:c.x+u*tx-v*ty/tl,y:c.y+u*ty+v*tx/tl};
  }
  function deform(x,y,spec,pose,motion,scale,mirrored,part){
    const H=994,center=spec.center,sole=spec.sole,base=project(motion.position);
    const mirror=mirrored?-1:1;
    const yaw=Number(motion.yaw)||0;
    const bob=Number(pose.bob)||0,sway=Number(pose.sway)||0,lean=Number(pose.lean)||0;
    // Lean from the pelvis, keeping the leg roots stable. World-facing lean
    // must survive mirroring of the left-side source artwork for right travel.
    const pelvisY=(spec.hips[0][1]+spec.hips[1][1])/2;
    let out={x:x-center+sway*H+mirror*(pelvisY-y)*Math.sin(lean)*Math.sin(yaw),y:y-sole-bob*H};
    // Layer slow, bounded secondary motion over the planted-foot pose. These
    // offsets fade before the hips so they cannot create foot sliding.
    const upper=1-smooth(430,545,y),chest=smooth(220,310,y)*(1-smooth(430,530,y));
    out.x+=(Number(pose.torsoTwist)||0)*H*upper;
    out.x+=(x-center)*(Number(pose.breath)||0)*chest;
    out.y+=(x-center)*(Number(pose.shoulderRoll)||0)*chest*.42;
    if(y<345){
      const angle=(Number(pose.headTilt)||0)*(1-smooth(295,345,y));
      const dx=x-center,dy=y-245;
      out.x+=dx*Math.cos(angle)-dy*Math.sin(angle)-dx;
      out.y+=dx*Math.sin(angle)+dy*Math.cos(angle)-dy;
    }
    // Limbs are warped as continuous textured surfaces. No duplicate joint caps.
    if(y>495&&part!=='torso'){
      const li=Number.isInteger(part)?part:x<(spec.hips[0][0]+spec.hips[1][0])/2?0:1;
      const foot=li===0?(pose.left||{}):(pose.right||{}),h=spec.hips[li],k=spec.knees[li],a=spec.ankles[li],f=spec.feet[li];
      const outerLeft=Math.min(spec.hips[0][0],spec.hips[1][0])-65;
      const outerRight=Math.max(spec.hips[0][0],spec.hips[1][0])+65;
      const legMask=smooth(outerLeft-10,outerLeft+18,x)*(1-smooth(outerRight-18,outerRight+10,x));
      const influence=smooth(495,570,y)*lerp(legMask,1,smooth(575,610,y));
      const wp=foot.world?project(foot.world):{x:base.x+mirror*(f[0]-center)*scale,y:base.y};
      const footTarget={x:mirror*(wp.x-base.x)/scale,y:(wp.y-base.y)/scale-(Number(foot.lift)||0)*H};
      const roll=clamp(Number(foot.roll)||0,-.4,.4)*Math.abs(Math.sin(yaw));
      const ankle={x:footTarget.x+(a[0]-f[0])*Math.cos(roll)-(a[1]-f[1])*Math.sin(roll),y:footTarget.y+(a[0]-f[0])*Math.sin(roll)+(a[1]-f[1])*Math.cos(roll)};
      const hip={x:h[0]-center+sway*H,y:h[1]-sole-bob*H};
      const l1=Math.hypot(k[0]-h[0],k[1]-h[1]),l2=Math.hypot(a[0]-k[0],a[1]-k[1]);
      const side=spec===views.left?-1:(li===0?-1:1);
      const knee=solveKnee(hip,ankle,l1,l2,side);
      const upper=bonePoint(x,y,h,k,hip,knee),lower=bonePoint(x,y,k,a,knee,ankle);
      const joint=smooth(k[1]-28,k[1]+28,y);
      let leg={x:lerp(upper.x,lower.x,joint),y:lerp(upper.y,lower.y,joint)};
      if(y>a[1]-15){const boot={x:footTarget.x+(x-f[0])*Math.cos(roll)-(y-f[1])*Math.sin(roll),y:footTarget.y+(x-f[0])*Math.sin(roll)+(y-f[1])*Math.cos(roll)};const t=smooth(a[1]-15,a[1]+14,y);leg={x:lerp(leg.x,boot.x,t),y:lerp(leg.y,boot.y,t)};}
      out={x:lerp(out.x,leg.x,influence),y:lerp(out.y,leg.y,influence)};
    }
    // Arm weights avoid face/torso. Small overlap blends prevent tearing the knit.
    if(y>280&&y<590&&!Number.isInteger(part)){
      spec.arms.forEach((arm,i)=>{
        const at=clamp((y-arm[1])/(arm[3]-arm[1]),0,1),ax=lerp(arm[0],arm[2],at);
        const weight=(1-smooth(26,68,Math.abs(x-ax)))*smooth(280,355,y)*(1-smooth(560,595,y));
        const angle=(Number(pose.armSwing)||0)*(i?1:-1)*.62;
        const dx=x-arm[0],dy=y-arm[1];
        out.x+=((dx*Math.cos(angle)-dy*Math.sin(angle))-dx)*weight;
        out.y+=((dx*Math.sin(angle)+dy*Math.cos(angle))-dy)*weight;
      });
    }
    // Hair follows through independently of gait with low-amplitude delayed sway.
    const hair=(1-smooth(490,530,y))*smooth(110,380,y)*smooth(68,135,Math.abs(x-center));
    out.x+=(Number(pose.hairLag)||0)*H*hair;
    return {x:mirror*out.x,y:out.y};
  }
  function triangle(ctx,img,src,dst){
    const [s0,s1,s2]=src,[d0,d1,d2]=dst;
    const den=(s1.x-s0.x)*(s2.y-s0.y)-(s2.x-s0.x)*(s1.y-s0.y);
    if(Math.abs(den)<.0001)return;
    const a=((d1.x-d0.x)*(s2.y-s0.y)-(d2.x-d0.x)*(s1.y-s0.y))/den;
    const c=((d2.x-d0.x)*(s1.x-s0.x)-(d1.x-d0.x)*(s2.x-s0.x))/den;
    const b=((d1.y-d0.y)*(s2.y-s0.y)-(d2.y-d0.y)*(s1.y-s0.y))/den;
    const d=((d2.y-d0.y)*(s1.x-s0.x)-(d1.y-d0.y)*(s2.x-s0.x))/den;
    // Sub-pixel overlap removes antialiased cracks between independently clipped triangles.
    const mid={x:(d0.x+d1.x+d2.x)/3,y:(d0.y+d1.y+d2.y)/3};
    const clip=[d0,d1,d2].map(p=>{const l=Math.hypot(p.x-mid.x,p.y-mid.y)||1;return {x:p.x+(p.x-mid.x)/l*2,y:p.y+(p.y-mid.y)/l*2};});
    ctx.save();ctx.beginPath();ctx.moveTo(clip[0].x,clip[0].y);ctx.lineTo(clip[1].x,clip[1].y);ctx.lineTo(clip[2].x,clip[2].y);ctx.closePath();ctx.clip();
    const sx=Math.max(0,Math.floor(Math.min(s0.x,s1.x,s2.x))-3),sy=Math.max(0,Math.floor(Math.min(s0.y,s1.y,s2.y))-3);
    const sw=Math.min(img.width,Math.ceil(Math.max(s0.x,s1.x,s2.x))+3)-sx,sh=Math.min(img.height,Math.ceil(Math.max(s0.y,s1.y,s2.y))+3)-sy;
    ctx.transform(a,b,c,d,d0.x-a*s0.x-c*s0.y,d0.y-b*s0.x-d*s0.y);ctx.drawImage(img,sx,sy,sw,sh,sx,sy,sw,sh);ctx.restore();
  }
  function createRenderer({canvas,atlas,makeCanvas,makeTexture}){
    if(!canvas||!atlas)throw new Error('A canvas and loaded Zoe atlas are required.');
    if((atlas.naturalWidth||atlas.width)!==1536||(atlas.naturalHeight||atlas.height)!==1024)throw new Error('Expected the bundled 1536 × 1024 Zoe turnaround atlas.');
    const ctx=canvas.getContext('2d');const textures={};Object.keys(views).forEach(k=>{
      textures[k]=splitParts(keyedView(atlas,views[k],makeCanvas),views[k],makeCanvas);
      // Offline Canvas backends can supply immutable image snapshots here to
      // avoid cloning a mutable canvas backing-store for every drawImage call.
      // Browser callers may keep the already-rasterized Canvas textures.
      if(makeTexture)Object.values(textures[k]).forEach(part=>{const old=part.image;part.image=makeTexture(old);if(part.image!==old){old.width=1;old.height=1;}});
    });
    let width=1000,height=640,dpr=1,lastTime=0,disposed=false;
    const facing=createFacingBlend();
    function resize(w,h,pixelRatio=1){width=Math.max(1,w);height=Math.max(1,h);dpr=clamp(pixelRatio,1,2);canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);}
    function paint(view,pose,motion,scale,opacity){
      if(opacity<=0)return;
      const key=view==='right'?'left':view,spec=views[key],parts=textures[key];
      ctx.save();ctx.globalAlpha=opacity;
      [['left',0],['right',1],['torso','torso']].forEach(([name,part])=>{
        const img=parts[name].image,bounds=parts[name].bounds;
        const cols=part==='torso'?14:8,rows=18,grid=[];
        for(let j=0;j<=rows;j++){grid[j]=[];for(let i=0;i<=cols;i++){const s={x:lerp(bounds[0],bounds[2],i/cols),y:lerp(bounds[1],bounds[3],j/rows)};grid[j][i]={s,d:deform(s.x,s.y,spec,pose,motion,scale,view==='right',part)};}}
        for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){const a=grid[j][i],b=grid[j][i+1],c=grid[j+1][i],d=grid[j+1][i+1];triangle(ctx,img,[a.s,b.s,c.s],[a.d,b.d,c.d]);triangle(ctx,img,[b.s,d.s,c.s],[b.d,d.d,c.d]);}
      });
      ctx.restore();
    }
    function draw(motion,pose={},options={}){
      if(disposed)return;
      const time=Number.isFinite(options.time)?options.time:(pose.clock||0);lastTime=time;
      const direction=facing.update(motion.yaw||0,time,{immediate:!!options.reducedMotion});
      ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,canvas.width,canvas.height);
      const p=project(motion.position);
      const {fit,ox,oy,bodyHeight}=options.layout||layoutFor(width,height,motion.position,options.compact);
      const scale=bodyHeight/994;
      ctx.setTransform(dpr*fit,0,0,dpr*fit,ox*dpr,oy*dpr);
      ctx.save();ctx.translate(p.x,p.y+2);ctx.scale(bodyHeight/270,bodyHeight/270);ctx.fillStyle='rgba(7,4,19,.35)';ctx.beginPath();ctx.ellipse(0,0,49,9,0,0,TAU);ctx.fill();ctx.restore();
      [pose.left,pose.right].forEach(foot=>{if(!foot||!foot.world)return;const fp=project(foot.world);ctx.fillStyle='rgba(7,4,19,'+(.28*(1-clamp((foot.lift||0)*6,0,.9)))+')';ctx.beginPath();ctx.ellipse(fp.x,fp.y+1,bodyHeight*.04,bodyHeight*.008,0,0,TAU);ctx.fill();});
      ctx.save();ctx.translate(p.x,p.y);ctx.scale(scale,scale);
      // Fixed draw order prevents another compositing jump when weights cross.
      for(const view of FACING_VIEWS)paint(view,pose,motion,scale,direction.weights[view]);
      ctx.restore();
      if(options.activity==='phone'){ctx.save();ctx.translate(p.x+bodyHeight*.19,p.y-bodyHeight*.47);ctx.rotate(-.12);ctx.fillStyle='#171222';ctx.fillRect(-5,-10,11,21);ctx.fillStyle='#dba2e9';ctx.fillRect(-3,-8,7,15);ctx.restore();}
    }
    return {resize,draw,destroy(){disposed=true;ctx.clearRect(0,0,canvas.width,canvas.height);Object.keys(textures).forEach(k=>Object.values(textures[k]).forEach(p=>{if(p.image&&typeof p.image.getContext==='function'){p.image.width=1;p.image.height=1;}p.image=null;}));},capabilities:{painted2D:true,fullBody:true,views:4,mirroredSide:true,meshDeformation:true,voice:false},snapshot(){const direction=facing.snapshot();return {view:direction.target,facing:direction.weights,time:lastTime,width,height,dpr};}};
  }
  return {createRenderer,createFacingBlend,project,unproject,layoutFor,viewForYaw,solveKnee,deform,views};
});
