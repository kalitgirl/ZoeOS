const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const a=source.indexOf('function cog970Create('),b=source.indexOf('let cog970=null',a);assert.ok(a>=0&&b>a);
 return new Function(['function faceBounds(','function neutralFaceState(','function attentionClamp(','const cog970Expressions=','const cog970Micro=','const cog970Context=','const cog970Scale=','function blendCognitiveFace('].map(line).join('\n')+'\n'+source.slice(a,b)+'\nreturn {cog970Create,neutralFaceState,blendCognitiveFace};')();
}
const f=extract(source),opts={profile:'expressive',context:'listening',gestureAllowed:false,exploreAllowed:false};
const advance=(c,n,dt)=>{let r;for(let i=0;i<n;i++)r=c.tick(dt,opts);return r.values};
test('emotion retargeting preserves continuous brow and corner values',()=>{
 const c=f.cog970Create();c.setEmotion('curious');const a=advance(c,20,.01);c.setEmotion('concerned');const b=c.tick(0,opts).values;
 for(const k of Object.keys(a))assert.equal(a[k],b[k],k);
 const d=c.tick(.01,opts).values;for(const k of Object.keys(b))assert.ok(Math.abs(d[k]-b[k])<.06,k);
});
test('curious microexpression is asymmetric, bounded and recovers without repeating on same cue',()=>{
 const c=f.cog970Create();c.setEmotion('curious');advance(c,24,.01);const p=c.status().micro;
 assert.ok(p.lBrow>p.rBrow&&p.lCorner>0&&p.lCheek>0);
 for(let i=0;i<150;i++){c.setEmotion('curious');c.tick(.01,opts);}
 for(const v of Object.values(c.status().micro))assert.ok(Math.abs(v)<1e-6);
 const a=c.status().values;assert.ok(a.lBrow>a.rBrow&&a.lCorner>a.rCorner);
});
test('speech entry and recovery use a continuous time-based envelope',()=>{
 for(const hz of [24,30,60,120]){
  const c=f.cog970Create(),dt=1/hz;
  let p=c.speechBlend(true,dt);assert.ok(p>0&&p<.5);
  for(let i=1;i<hz;i++){const x=c.speechBlend(true,dt);assert.ok(x>=p);p=x;}
  assert.ok(p>.999);
  const start=c.speechBlend(false,0);assert.equal(start,p);
  for(let i=0;i<hz;i++){const x=c.speechBlend(false,dt);assert.ok(x<=p);p=x;}
  assert.ok(p<.005);
 }
});
test('emotion and speech envelopes remain consistent across frame rates',()=>{
 const run=hz=>{const c=f.cog970Create();c.setEmotion('curious');const r=advance(c,hz/2,1/hz);for(let i=0;i<hz/2;i++)c.speechBlend(true,1/hz);return {r,w:c.status().speechWeight}};
 const a=run(24),b=run(120);for(const k of Object.keys(a.r))assert.ok(Math.abs(a.r[k]-b.r[k])<.012,k);assert.ok(Math.abs(a.w-b.w)<1e-12);
});
test('speech protection is immediate even while affect envelope is transitioning',()=>{
 const base={...f.neutralFaceState(),round:.95,jaw:.28,upperLip:.1,lowerLip:.16,lb:1,rb:.2};
 for(let i=0;i<=100;i++){const r=f.blendCognitiveFace({...base},{smile:.7,lCorner:.1,rCorner:-.1,cheek:.2,jaw:.5,round:-.5,lb:-.5},true,i/100);
 for(const k of ['jaw','round','upperLip','lowerLip','lb','rb'])assert.equal(r[k],base[k],k);
 assert.ok(r.smile>0&&r.lCorner>0&&r.rCorner<0);}
});
