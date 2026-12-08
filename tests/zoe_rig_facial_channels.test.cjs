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
