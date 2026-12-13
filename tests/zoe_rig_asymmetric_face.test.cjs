const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
  const lines=['function uiEase(','function attentionClamp(','function faceBounds(','function neutralFaceState(','function validateFaceState(','const mouthKeys=','const mouthNeutral=','const visemeRows=','function visemeState(','function bilinearMouth(','function blendCognitiveFace(','const cog970Expressions='].map(p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]});
  const a=source.indexOf('function deformMouth('),b=source.indexOf('function validateSpeechClip(',a);assert.ok(a>=0&&b>a);
  return new Function(lines.join('\n')+'\n'+source.slice(a,b)+'\nreturn {neutralFaceState,validateFaceState,visemeState,deformMouth,blendCognitiveFace,cog970Expressions};')();
}
const f=extract(source);
test('older facial states default only missing asymmetric channels',()=>{
  const old=f.neutralFaceState();for(const k of ['lCorner','rCorner','lCheek','rCheek'])delete old[k];
  assert.equal(f.validateFaceState(old).lCorner,0);
  assert.throws(()=>f.validateFaceState({...old,lCorner:2}));assert.throws(()=>f.validateFaceState({...old,rCheek:null}));
  delete old.jaw;assert.throws(()=>f.validateFaceState(old));
});
test('left and right corner and cheek edits stay on their own half',()=>{
  const w=136,h=147,src=new Uint8ClampedArray(w*h*4);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){let i=(y*w+x)*4;src[i]=y;src[i+1]=y;src[i+2]=y;src[i+3]=255;}
  for(const k of ['lCorner','rCorner','lCheek','rCheek']){
    const dst=src.slice(),base=f.neutralFaceState();base[k]=1;f.deformMouth(base,src,dst,w,h);
    let left=0,right=0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=(y*w+x)*4;assert.equal(dst[i+3],src[i+3]);if(dst[i]!==src[i]){assert.ok(y>=103);if(x<68)left++;else right++;}}
    assert.ok(k.startsWith('l')?left>0&&right===0:right>0&&left===0,k);
  }
});
test('asymmetrical cognitive speech preserves closed consonant aperture',()=>{
  const base={...f.neutralFaceState(),...f.visemeState('MBP'),lb:1,rb:.2};
  const x=f.blendCognitiveFace(base,f.cog970Expressions.curious,true);
  assert.ok(x.lCorner>x.rCorner&&x.lCheek>x.rCheek);for(const k of ['jaw','upperLip','lowerLip','round'])assert.equal(x[k],0);
  assert.equal(x.lb,1);assert.equal(x.rb,.2);
});
