const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

// Extract the actual canonical renderer functions; fail if source layout changes.
function facialFunctions(source) {
  const line = marker => {
    const matches=source.split('\n').filter(x=>x.startsWith(marker));
    assert.equal(matches.length,1,'unique source line: '+marker);
    return matches[0];
  };
  const block=(start,end)=>{
    const a=source.indexOf(start), b=source.indexOf(end,a+start.length);
    assert.ok(a>=0 && b>a,'source block: '+start);
    return source.slice(a,b);
  };
  const code=[
    ...['function uiEase(', 'function attentionClamp(', 'function faceBounds(', 'function neutralFaceState(', 'const mouthKeys=', 'const mouthNeutral=', 'const moodMouth=', 'function mixMood(', 'const visemeRows=', 'function visemeState(', 'function faceFromAttention(', 'function idleBlinkAt(', 'const attentionEyes=', 'const lashRootTrace=', 'function lashRootY(', 'function lashClosedY(', 'function attentionForwardY(', 'function originalLashSample(', 'function transportedLashPixel(', 'function bilinearMouth('].map(line),
    block('function conversationFace(','function setConversationMode('),
    block('function deformMouth(','function validateSpeechClip(')
  ].join('\n');
  return new Function('uiEl',code+'\nreturn {faceBounds,neutralFaceState,visemeRows,visemeState,mixMood,conversationFace,transportedLashPixel,deformMouth};')(
    id=>({value:id==='speechMood'?'happy':1}));
}
const f=facialFunctions(source);
test('all 16 mouth shapes survive a simultaneous full blink',()=>{
  assert.equal(Object.keys(f.visemeRows).length,16);
  for(const v of Object.keys(f.visemeRows)){
    const mouth=f.visemeState(v), base={...f.neutralFaceState(),...mouth};
    const face=f.conversationFace(base,3.4,'speaking',1,true);
    assert.equal(face.lb,1);assert.equal(face.rb,1);
    for(const [key,value] of Object.entries(mouth))assert.equal(face[key],value,key);
  }
});
test('asymmetric gaze and wink remain independent from speech',()=>{
  const base={...f.neutralFaceState(),...f.visemeState('O'),lx:1.2,rx:-.8,ly:.4,ry:-.2,lb:1,rb:0};
  const face=f.conversationFace(base,0,'speaking',1,false);
  for(const k of ['lx','rx','ly','ry','lb','rb','jaw','round'])assert.equal(face[k],base[k],k);
  assert.ok(face.lBrow>0 && face.rBrow>0);
});
test('both lash transport regions retain dark fringe on synthetic texture',()=>{
  const w=136,h=147,src=new Uint8ClampedArray(w*h*4);
  for(let i=0;i<src.length;i+=4){src[i]=30;src[i+1]=20;src[i+2]=25;src[i+3]=255;}
  for(const closure of [.25,.5,.75,1])for(const [side,x] of [[0,38],[1,97]]){
    let peak=0;for(let y=60;y<=100;y++)peak=Math.max(peak,f.transportedLashPixel(x,y,side,closure,src,w)?.alpha??0);
    assert.ok(peak>.5,'lash opacity '+side+' '+closure);
  }
});
test('speech and cheek pixel deformation leave eye rows and entire alpha unchanged',()=>{
  const w=136,h=147,src=new Uint8ClampedArray(w*h*4);
  for(let i=0;i<src.length;i+=4){src[i]=(i/4)%251;src[i+1]=120;src[i+2]=140;src[i+3]=255;}
  for(const v of Object.keys(f.visemeRows)){
    const dst=src.slice();f.deformMouth({...f.visemeState(v),cheek:1},src,dst,w,h);
    for(let i=0;i<103*w*4;i++)assert.equal(dst[i],src[i],'eye region');
    for(let i=3;i<src.length;i+=4)assert.equal(dst[i],src[i],'alpha');
  }
});

test('renderer speech mood never overwrites protected viseme channels',()=>{
 for(const v of Object.keys(f.visemeRows))for(const mood of ['neutral','happy','sad','surprised'])for(const weight of [0,.25,.5,.75,1]){
  const mouth=f.visemeState(v),out=f.mixMood(mouth,mood,weight,true);
  for(const k of ['jaw','upperLip','lowerLip','spread','round','tongue','teeth'])assert.equal(out[k],mouth[k],v+' '+mood+' '+k);
  for(const [k,value] of Object.entries(out)){const [lo,hi]=f.faceBounds()[k];assert.ok(Number.isFinite(value)&&value>=lo&&value<=hi);}
 }
 assert.ok(f.mixMood(f.visemeState('A'),'happy',1,true).smile>0);
 assert.ok(f.mixMood(f.visemeState('REST'),'surprised',1,false).jaw>0);
 assert.ok(f.mixMood(f.visemeState('E'),'happy',1,true).smile>f.mixMood(f.visemeState('U'),'happy',1,true).smile);
});
test('combined speech mood and blinking preserve eye rows and silhouette on synthetic face pixels',()=>{
 const w=136,h=147,src=new Uint8ClampedArray(w*h*4);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=(y*w+x)*4;src[i]=(x*7+y*3)%251;src[i+1]=120;src[i+2]=140;src[i+3]=(x>8&&x<128)?255:0;}
 for(const v of Object.keys(f.visemeRows))for(const mood of ['neutral','happy','sad','surprised']){
  const mouth=f.mixMood(f.visemeState(v),mood,1,true),base={...f.neutralFaceState(),...mouth,lb:1,rb:.4,lx:1,rx:-1};
  const face=f.conversationFace(base,0,'speaking',1,false),dst=src.slice();f.deformMouth(face,src,dst,w,h);
  for(const k of ['lb','rb','lx','rx','jaw','upperLip','lowerLip','spread','round','tongue','teeth'])assert.equal(face[k],base[k]);
  for(let i=0;i<103*w*4;i++)assert.equal(dst[i],src[i]);
  for(let i=3;i<src.length;i+=4)assert.equal(dst[i],src[i]);
 }
});

function headPixelHarness(source,originalPixels=null){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0];};
 const block=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i+a.length);assert.ok(i>=0&&j>i);return source.slice(i,j);};
 const prefixes=['function uiEase(','function attentionClamp(','function faceBounds(','function neutralFaceState(','const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function faceFromAttention(','const attentionEyes=','const attentionPivot=','function attentionInverseY(','function attentionUV(','const lashRootTrace=','function lashRootY(','function lashClosedY(','function attentionForwardY(','function originalLashSample(','function transportedLashPixel(','function closedLidPixel(','function bilinearMouth(','function applyAttentionHeadTransform('];
 const code=prefixes.map(line).join('\n')+'\n'+block('function attentionHeadImage(','function drawAttentionHead(')+'\n'+block('function deformMouth(','function validateSpeechClip(');
 const w=136,h=147,src=new Uint8ClampedArray(w*h*4),img={complete:true,naturalWidth:w,naturalHeight:h};
 // Painted-looking synthetic fringe against skin. No original image bytes.
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const o=(y*w+x)*4;
   src[o]=210+(x+y)%20;src[o+1]=155+(x%12);src[o+2]=145+(y%12);src[o+3]=255;
   if((x>=19&&x<=56||x>=79&&x<=116)&&y>=73&&y<=79){src[o]=25;src[o+1]=18;src[o+2]=24;}
 }
 if(originalPixels){assert.equal(originalPixels.length,src.length);src.set(originalPixels);}
 let painted=null,writes=0,events=[];
 const ac={drawImage(){},getImageData(){return {data:src.slice()}},createImageData(){return {data:new Uint8ClampedArray(src.length)}},putImageData(out){painted=out.data.slice();writes++;}};
 const canvas={getContext:()=>ac},ctx={translate:(...a)=>events.push(['translate',...a]),rotate:(...a)=>events.push(['rotate',...a]),transform:(...a)=>events.push(['transform',...a])};
 const api=new Function('imgs','document','ctx','var attentionCanvas=null,attentionSource=null,attentionOutput=null,attentionCachedKey=null;\n'+code+'\nreturn {attentionHeadImage,neutralFaceState,visemeState,applyAttentionHeadTransform};')([null,img],{createElement:()=>canvas},ctx);
 return {...api,w,h,src,render(face){const out=api.attentionHeadImage(face);return out===img?src.slice():painted.slice();},writes:()=>writes,events};
}
test('combined head raster keeps each unilateral blink and mouth region independent',()=>{
 const f=headPixelHarness(source),neutral=f.neutralFaceState();
 for(const shape of ['A','MBP','O','TH','E','U'])for(const side of ['lb','rb'])for(const closure of [.25,.5,.75,1]){
  const face={...neutral,...f.visemeState(shape)},mouthOnly=f.render(face),blink=f.render({...neutral,[side]:closure}),both=f.render({...face,[side]:closure});
  let changed=0;
  for(let y=0;y<f.h;y++)for(let x=0;x<f.w;x++){
   const o=(y*f.w+x)*4;
   if(y>=53&&y<=100){
    for(let c=0;c<4;c++)assert.equal(both[o+c],blink[o+c]);
    if(side==='lb'?x>=68:x<68)for(let c=0;c<4;c++)assert.equal(both[o+c],f.src[o+c]);
    else if(both[o]!==f.src[o])changed++;
   }else for(let c=0;c<4;c++)assert.equal(both[o+c],mouthOnly[o+c]);
   assert.equal(both[o+3],255);
  }
  assert.ok(changed>0);
 }
});
test('head cache separates changing mouth and eyelid channels, reuses identical pixel states through head rotation',()=>{
 const f=headPixelHarness(source),a={...f.neutralFaceState(),...f.visemeState('A'),lb:1};
 const first=f.render(a);assert.equal(f.writes(),1);
 const rotated={...a,tilt:7,yaw:6,pitch:-4};const second=f.render(rotated);assert.equal(f.writes(),1);
 assert.deepEqual(second,first);
 f.applyAttentionHeadTransform(rotated);
 assert.equal(f.events.length,4);assert.deepEqual(f.events[0],['translate',350,214]);assert.deepEqual(f.events[3],['translate',-350,-214]);
 assert.ok(f.events[2][1]*f.events[2][4]>.98);
 const closed=f.render({...a,...f.visemeState('MBP')});assert.equal(f.writes(),2);assert.notDeepEqual(closed,first);
 const wink=f.render({...a,lb:0,rb:1});assert.equal(f.writes(),3);assert.notDeepEqual(wink,first);
 assert.deepEqual(f.render(a),first);assert.equal(f.writes(),4);
});

const decodeBase64=s=>Uint8Array.from(Buffer.from(s,'base64'));
const inflateBytes=b=>require('node:zlib').inflateSync(b);

function embeddedLayerPixels(source,index=1){
 const line=source.split('\n').find(l=>l.startsWith('const layers='));
 assert.ok(line);const layers=JSON.parse(line.slice('const layers='.length).replace(/;$/,''));
 const head=layers[index];assert.ok(head&&head.w>0&&head.h>0&&head.w*head.h<=700000);
 const bytes=decodeBase64(head.data.split(',')[1]),u32=i=>bytes[i]*16777216+bytes[i+1]*65536+bytes[i+2]*256+bytes[i+3];
 assert.equal(u32(16),head.w);assert.equal(u32(20),head.h);assert.equal(bytes[24],8);assert.equal(bytes[25],6);assert.equal(bytes[28],0);
 const idat=[];for(let i=8;i+12<=bytes.length;){const n=u32(i),tag=String.fromCharCode(...bytes.slice(i+4,i+8));assert.ok(i+12+n<=bytes.length);if(tag==='IDAT')idat.push(bytes.slice(i+8,i+8+n));i+=n+12;}
 const compressed=Uint8Array.from(idat.flatMap(a=>Array.from(a))),raw=inflateBytes(compressed),stride=head.w*4,out=new Uint8ClampedArray(stride*head.h);
 assert.equal(raw.length,(stride+1)*head.h);
 const paeth=(a,b,c)=>{const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c;};
 for(let y=0;y<head.h;y++){const filter=raw[y*(stride+1)];assert.ok(filter<=4);for(let x=0;x<stride;x++){
 const i=y*stride+x,a=x>=4?out[i-4]:0,b=y?out[i-stride]:0,c=y&&x>=4?out[i-stride-4]:0;
 out[i]=(raw[y*(stride+1)+1+x]+[0,a,b,(a+b)>>1,paeth(a,b,c)][filter])&255;
 }}return {layer:head,pixels:out};
}
function embeddedHeadPixels(source){const {layer,pixels}=embeddedLayerPixels(source,1);assert.equal(layer.src,'data/layer_15.png');assert.equal(layer.w,136);assert.equal(layer.h,147);return pixels;}

test('original embedded head preserves separate eye regions and mouth silhouette across all visemes',()=>{
 const pixels=embeddedHeadPixels(source),f=headPixelHarness(source,pixels),neutral=f.neutralFaceState();
 let changed=0,alphaChanges=0,eyeChanges=0,poses=0;
 for(const shape of ['REST','MBP','FV','TH','TD','KG','CH','SZ','N','R','L','A','E','I','O','U'])for(const side of ['lb','rb'])for(const closure of [.25,.5,.75,1]){
  const face={...neutral,...f.visemeState(shape)},mouth=f.render(face),blink=f.render({...neutral,[side]:closure}),both=f.render({...face,[side]:closure});
  for(let y=0;y<f.h;y++)for(let x=0;x<f.w;x++){const o=(y*f.w+x)*4;
   if(y>=53&&y<=100){for(let c=0;c<4;c++)assert.equal(both[o+c],blink[o+c]);if(side==='lb'?x>=68:x<68){for(let c=0;c<4;c++)assert.equal(both[o+c],pixels[o+c]);}else if(both[o]!==pixels[o])eyeChanges++;}
   else {for(let c=0;c<4;c++)assert.equal(both[o+c],mouth[o+c]);assert.equal(both[o+3],pixels[o+3]);if(both[o]!==pixels[o])changed++;}
   if(both[o+3]!==pixels[o+3])alphaChanges++;
  }poses++;
 }
 assert.equal(poses,128);assert.ok(changed>0&&eyeChanges>0);
 // Eye warp is allowed to change alpha; report it instead of treating it as mouth damage.
 return {poses,pixels:poses*f.w*f.h,changed,alphaChanges,eyeChanges};
});
test('actual painted lash sampling remains visible through partial and complete closures',()=>{
 const pixels=embeddedHeadPixels(source),w=136;
 const prefixes=['function uiEase(','const attentionEyes=','const lashRootTrace=','function lashRootY(','function lashClosedY(','function attentionForwardY(','function originalLashSample(','function transportedLashPixel('];
 const code=prefixes.map(p=>source.split('\n').find(l=>l.startsWith(p))).join('\n');
 const sample=new Function(code+'\nreturn transportedLashPixel;')();
 const scores=[];
 for(const closure of [.25,.5,.75,1])for(const side of [0,1]){
  let visible=0,peak=0;
  for(let x=side?79:19;x<=(side?116:56);x++)for(let y=60;y<=100;y++){const a=sample(x,y,side,closure,pixels,w)?.alpha??0;if(a>.2)visible++;peak=Math.max(peak,a);}
  assert.ok(visible>0&&peak>.2,'painted lash '+side+' '+closure);scores.push({side,closure,visible,peak});
 }return scores;
});


function mouthAnatomyHarness(source){
 const prefixes=['function uiEase(','function attentionClamp(','const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function mouthMix(','function bilinearMouth('];
 const code=prefixes.map(p=>{const l=source.split('\n').filter(v=>v.startsWith(p));assert.equal(l.length,1,p);return l[0];}).join('\n');
 const a=source.indexOf('function deformMouth('),b=source.indexOf('function validateSpeechClip(',a);
 assert.ok(a>=0&&b>a);
 return new Function(code+'\n'+source.slice(a,b)+'\nreturn {deformMouth,visemeRows,visemeState,mouthMix};')();
}
// Independent geometric aperture oracle, using the documented rig-space
// lip seam and the current shape parameters. This is not a new renderer.
function mouthAperture(f,x,y){
 const ease=v=>{v=Math.max(0,Math.min(1,v));return v*v*(3-2*v);};
 const dx=x-67.8,edge=(1-ease((Math.abs(dx)-16)/8))*ease((y-114)/4)*ease((139-y)/4);
 const nx=dx/(1+(.24*f.spread-.23*f.round)*edge)/15.5;
 const lip=Math.sqrt(Math.max(0,1-nx*nx))*edge;
 const corner=Math.max(-1,Math.min(1,f.smile+(dx<0?f.lCorner:f.rCorner)));
 const seam=124.1-2.3*corner*Math.min(1,nx*nx)*edge*(1-ease((Math.abs(dx)-15)/7));
 const upper=seam-(2.6*f.jaw+2.7*f.upperLip+.75*f.round)*lip;
 const lower=seam+(4.1*f.jaw+3.1*f.lowerLip+.7*f.round)*lip;
 const gap=lower-upper;
 return {gap,nx,z:gap>0?(y-upper)/gap:0,inside:edge>0&&gap>.05&&y>upper&&y<lower&&Math.abs(nx)<1};
}
test('original mouth artwork retains attachment borders and alpha through all ordered speech transitions',()=>{
 const f=mouthAnatomyHarness(source),src=embeddedHeadPixels(source),w=136,h=147;
 let poses=0,changed=0,closed=0;
 for(const from of Object.keys(f.visemeRows))for(const to of Object.keys(f.visemeRows))for(const u of [0,.25,.5,.75,1]){
  const face=f.mouthMix(f.visemeState(from),f.visemeState(to),u),dst=src.slice();
  f.deformMouth(face,src,dst,w,h);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const o=(y*w+x)*4;assert.equal(dst[o+3],src[o+3]);
   // The outer boundary of the mouth warp has zero deformation weight.
   if(y<=114||y>=139||x<44||x>92)for(let c=0;c<3;c++)assert.equal(dst[o+c],src[o+c]);
   if(dst[o]!==src[o])changed++;
  }
  if(face.jaw===0&&face.upperLip===0&&face.lowerLip===0&&face.round===0){
   for(let y=114;y<=139;y++)for(let x=44;x<=92;x++)assert.equal(mouthAperture(face,x,y).inside,false);
   closed++;
  }
  poses++;
 }
 assert.equal(poses,1280);assert.ok(changed>0&&closed>0);
 return {poses,pixels:poses*w*h,closed,changed};
});
test('teeth and tongue overlays stay within their respective original-artwork aperture regions',()=>{
 const f=mouthAnatomyHarness(source),src=embeddedHeadPixels(source),w=136,h=147;
 let toothPixels=0,tonguePixels=0,closed=0,poses=0;
 for(const shape of Object.keys(f.visemeRows))for(const u of [.25,.5,.75,1])for(const corner of [-1,0,1]){
  const base=f.mouthMix(f.visemeState('REST'),f.visemeState(shape),u);
  Object.assign(base,{smile:corner,lCorner:-corner*.5,rCorner:corner*.5,tongue:0,teeth:0});
  // Suppress implicit spread-driven teeth so the isolated tooth difference
  // measures the explicit upper dental overlay.
  base.spread=Math.min(.4,base.spread);
  const a=src.slice(),b=src.slice(),c=src.slice();
  f.deformMouth(base,src,a,w,h);
  f.deformMouth({...base,teeth:1},src,b,w,h);
  f.deformMouth({...base,tongue:1},src,c,w,h);
  let inside=0;
  for(let y=114;y<=139;y++)for(let x=44;x<=92;x++){
   const o=(y*w+x)*4,g=mouthAperture(base,x,y);if(g.inside)inside++;
   const tooth=[0,1,2].some(i=>a[o+i]!==b[o+i]),tongue=[0,1,2].some(i=>a[o+i]!==c[o+i]);
   if(tooth){assert.ok(g.inside&&g.gap>1.1&&g.z<.32&&Math.abs(g.nx)<.8);toothPixels++;}
   if(tongue){assert.ok(g.inside&&g.gap>1&&g.z>.38&&Math.abs(g.nx)<.65);tonguePixels++;}
   assert.equal(a[o+3],b[o+3]);assert.equal(a[o+3],c[o+3]);
  }
  if(!inside)closed++;poses++;
 }
 assert.equal(poses,192);assert.ok(toothPixels>0&&tonguePixels>0&&closed>0);
 return {poses,toothPixels,tonguePixels,closed};
});


function neckGeometry(source){
 const lines=source.split('\n'),line=p=>{const found=lines.filter(l=>l.startsWith(p));assert.equal(found.length,1,p);return found[0];};
 const f=new Function('ctx',line('const attentionPivot=')+'\n'+line('function applyAttentionHeadTransform(')+'\nreturn {attentionPivot,applyAttentionHeadTransform};');
 function matrix(pose){
  let m=[1,0,0,1,0,0];
  const mul=(a,b)=>[a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5]];
  const ctx={translate:(x,y)=>m=mul(m,[1,0,0,1,x,y]),rotate:a=>m=mul(m,[Math.cos(a),Math.sin(a),-Math.sin(a),Math.cos(a),0,0]),transform:(...v)=>m=mul(m,v)};
  const api=f(ctx);api.applyAttentionHeadTransform(pose);return {m,pivot:api.attentionPivot};
 }
 const head=embeddedLayerPixels(source,1),torso=embeddedLayerPixels(source,2);
 assert.equal(head.layer.src,'data/layer_15.png');assert.equal(torso.layer.src,'data/layer_14.png');
 function alpha(asset,x,y){const l=asset.layer,u=Math.floor(x-l.x),v=Math.floor(y-l.y);return u<0||v<0||u>=l.w||v>=l.h?0:asset.pixels[(v*l.w+u)*4+3];}
 function overlap(m){const [a,b,c,d,e,f]=m,det=a*d-b*c;let opaque=0,connected=0;
  for(let y=190;y<230;y++)for(let x=300;x<400;x++){
   if(alpha(torso,x+.5,y+.5)<128)continue;
   const u=x+.5-e,v=y+.5-f,px=(d*u-c*v)/det,py=(-b*u+a*v)/det;
   if(alpha(head,px,py)>=128){opaque++;if(x>=340&&x<360)connected++;}
  }return {opaque,connected};
 }
 return {matrix,overlap};
}
test('original head and torso retain overlapping central neck support across bounded head axes',()=>{
 const g=neckGeometry(source),neutral=g.overlap(g.matrix({tilt:0,yaw:0,pitch:0}).m);
 assert.ok(neutral.opaque>0&&neutral.connected>0,'neutral neck has no overlap');
 let minimum=Infinity,central=Infinity,poses=0,maxPivotError=0;
 for(const tilt of [-7,0,7])for(const yaw of [-8,0,8])for(const pitch of [-6,0,6]){
  const {m,pivot}=g.matrix({tilt,yaw,pitch}),[a,b,c,d,e,f]=m;
  const error=Math.hypot(a*pivot.x+c*pivot.y+e-pivot.x,b*pivot.x+d*pivot.y+f-pivot.y);maxPivotError=Math.max(maxPivotError,error);
  assert.ok(error<1e-9);assert.ok(a*d-b*c>.98);
  const q=g.overlap(m);minimum=Math.min(minimum,q.opaque);central=Math.min(central,q.connected);
  assert.ok(q.opaque>0&&q.connected>0,'neck overlap lost');poses++;
 }
 assert.equal(poses,27);return {poses,neutral,minimum,central,maxPivotError};
});
test('jaw articulation leaves the original lower head attachment strip pixel-identical',()=>{
 const f=headPixelHarness(source,embeddedHeadPixels(source)),neutral=f.neutralFaceState(),base=f.render(neutral);let comparisons=0;
 // Global rows 211–218 are below the mouth warp, above the head crop end.
 for(const shape of Object.keys(mouthAnatomyHarness(source).visemeRows)){
  const out=f.render({...neutral,...f.visemeState(shape)});
  for(let y=139;y<f.h;y++)for(let x=0;x<f.w;x++){const o=(y*f.w+x)*4;for(let c=0;c<4;c++){assert.equal(out[o+c],base[o+c]);comparisons++;}}
 }
 return {shapes:16,comparisons};
});

const {renderJawDraft}=require('../zoeos_ui/web/live2d-jaw-draft.js');

test('original artwork articulation combines with exactly one bounded jaw texture warp',()=>{
 const f=mouthAnatomyHarness(source),src=embeddedHeadPixels(source),original=src.slice(),w=136,h=147;
 let poses=0,covered=0,changed=0,zeroJaw=0,calls=0;
 for(const shape of Object.keys(f.visemeRows))for(const u of [0,.25,.5,.75,1]){
  const face=f.mouthMix(f.visemeState('REST'),f.visemeState(shape),u);
  const base=src.slice();f.deformMouth(face,src,base,w,h);
  const q=renderJawDraft({jaw:face.jaw,tilt:7,yaw:-8,pitch:6},src,(input,out)=>{calls++;f.deformMouth(face,input,out,w,h);});
  assert.equal(q.metrics.articulationPasses,1);assert.equal(q.metrics.warpPasses,1);
  assert.equal(q.metrics.covered,720);assert.equal(q.productionReady,false);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const i=(y*w+x)*4;assert.equal(q.pixels[i+3],original[i+3]);
   if(face.jaw===0||y<124||y>=139||x<44||x>=92)for(let c=0;c<4;c++)assert.equal(q.pixels[i+c],base[i+c]);
  }
  if(face.jaw===0)zeroJaw++;
  covered+=q.metrics.covered;changed+=q.metrics.changed;poses++;
 }
 assert.equal(poses,80);assert.equal(calls,80);assert.deepEqual(src,original);assert.ok(changed>0);
 return {poses,covered,changed,zeroJaw,pixels:poses*w*h,calls};
});
