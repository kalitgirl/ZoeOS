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

function embeddedHeadPixels(source){
 const line=source.split('\n').find(l=>l.startsWith('const layers='));
 assert.ok(line);const layers=JSON.parse(line.slice('const layers='.length).replace(/;$/,''));
 const head=layers[1];assert.equal(head.src,'data/layer_15.png');assert.equal(head.w,136);assert.equal(head.h,147);
 const bytes=decodeBase64(head.data.split(',')[1]),u32=i=>bytes[i]*16777216+bytes[i+1]*65536+bytes[i+2]*256+bytes[i+3];
 assert.equal(u32(16),head.w);assert.equal(u32(20),head.h);assert.equal(bytes[24],8);assert.equal(bytes[25],6);assert.equal(bytes[28],0);
 const idat=[];for(let i=8;i+12<=bytes.length;){const n=u32(i),tag=String.fromCharCode(...bytes.slice(i+4,i+8));assert.ok(i+12+n<=bytes.length);if(tag==='IDAT')idat.push(bytes.slice(i+8,i+8+n));i+=n+12;}
 const compressed=Uint8Array.from(idat.flatMap(a=>Array.from(a))),raw=inflateBytes(compressed),stride=head.w*4,out=new Uint8ClampedArray(stride*head.h);
 assert.equal(raw.length,(stride+1)*head.h);
 const paeth=(a,b,c)=>{const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c;};
 for(let y=0;y<head.h;y++){const filter=raw[y*(stride+1)];assert.ok(filter<=4);for(let x=0;x<stride;x++){
 const i=y*stride+x,a=x>=4?out[i-4]:0,b=y?out[i-stride]:0,c=y&&x>=4?out[i-stride-4]:0;
 out[i]=(raw[y*(stride+1)+1+x]+[0,a,b,(a+b)>>1,paeth(a,b,c)][filter])&255;
 }}return out;
}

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
