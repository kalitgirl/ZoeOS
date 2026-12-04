const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function functions(source){
  const prefixes=['function faceBounds(','function neutralFaceState(','function attentionClamp(','const mouthKeys=','const visemeRows=','function visemeState(','const cog970Expressions=','function blendCognitiveFace('];
  const lines=prefixes.map(p=>{const found=source.split('\n').filter(l=>l.startsWith(p));assert.equal(found.length,1,p);return found[0]});
  return new Function(lines.join('\n')+'\nreturn {faceBounds,neutralFaceState,visemeRows,visemeState,cog970Expressions,blendCognitiveFace};')();
}
const f=functions(source);
test('all speech shapes preserve aperture, lip spread, rounding, gaze and blink under cognitive affect',()=>{
  for(const shape of Object.keys(f.visemeRows))for(const values of Object.values(f.cog970Expressions))for(const intensity of [0,.25,.5,.75,1]){
    const base={...f.neutralFaceState(),...f.visemeState(shape),lx:1,rx:-1,lb:1,rb:.3};
    const face=f.blendCognitiveFace({...base},Object.fromEntries(Object.entries(values).map(([k,v])=>[k,v*intensity])),true);
    for(const k of ['jaw','upperLip','lowerLip','round','spread','tongue','teeth','lx','rx','lb','rb'])assert.equal(face[k],base[k],shape+' '+k);
    for(const [k,[lo,hi]] of Object.entries(f.faceBounds()))assert.ok(Number.isFinite(face[k])&&face[k]>=lo&&face[k]<=hi,k);
  }
});
test('happy speech retains smile and cheeks without opening closed consonants',()=>{
  const base={...f.neutralFaceState(),...f.visemeState('MBP')};
  const face=f.blendCognitiveFace({...base},f.cog970Expressions.happy,true);
  assert.ok(face.smile>0&&face.cheek>0);
  assert.equal(face.jaw,0);assert.equal(face.upperLip,0);assert.equal(face.lowerLip,0);
});
test('rounded vowel has less competing smile than open vowel',()=>{
  const apply=v=>f.blendCognitiveFace({...f.neutralFaceState(),...f.visemeState(v)},f.cog970Expressions.happy,true);
  assert.ok(apply('U').smile<apply('A').smile);
  assert.equal(apply('U').round,.95);
});
test('idle affect preserves existing gain and unknown or competing speech inputs are rejected',()=>{
  const b=f.neutralFaceState();
  const idle=f.blendCognitiveFace({...b},f.cog970Expressions.happy,false);
  assert.equal(idle.smile,.55);assert.equal(idle.cheek,.35);
  const speech=f.blendCognitiveFace({...b},{jaw:1,lb:1,unknown:2,smile:NaN},true);
  assert.equal(speech.jaw,0);assert.equal(speech.lb,0);assert.equal(speech.smile,0);assert.equal(speech.unknown,undefined);
});
test('expression intensity sweep is monotonic and bounded',()=>{
  for(const v of ['MBP','A','O','U']){
    const base={...f.neutralFaceState(),...f.visemeState(v)};
    let previous=base.smile;
    for(let i=0;i<=100;i++){const face=f.blendCognitiveFace({...base},{smile:i/100,cheek:i/100},true);assert.ok(face.smile>=previous);assert.ok(face.smile<=1&&face.cheek<=1);previous=face.smile;}
  }
});
