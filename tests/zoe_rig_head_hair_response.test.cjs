const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const a=source.indexOf('const secondary1090Clamp='),b=source.indexOf('const secondary1090={',a);assert.ok(a>=0&&b>a);
 return new Function(source.slice(a,b)+'\nreturn {secondary1090State,secondary1090Advance,secondary1090HeadState,secondary1090HeadAdvance,secondary1090ComposeHead};')();
}
const f=extract(source);
test('rotation produces opposite hair lag and returns to rest with no persistent head offset',()=>{
 for(const sign of [-1,1]){
  let h=f.secondary1090HeadAdvance(f.secondary1090HeadState(),0,1/60);
  for(let i=1;i<=12;i++)h=f.secondary1090HeadAdvance(h,sign*i/2,1/60);
  assert.ok(h.angle*sign<-.1);assert.ok(Math.abs(h.angle)<=2.5);
  for(let i=0;i<180;i++)h=f.secondary1090HeadAdvance(h,sign*6,1/60);
  assert.ok(Math.abs(h.angle)<1e-5);assert.equal(h.tilt,sign*6);
 }
});
test('walking momentum and rotational lag compose without altering breathing or the base object',()=>{
 let s=f.secondary1090State(),h=f.secondary1090HeadState();
 for(let i=0;i<30;i++){s=f.secondary1090Advance(s,1.2,1/60);h=f.secondary1090HeadAdvance(h,-Math.min(6,i*.25),1/60);}
 const base={chest:.4,hair:s.angle,hairOn:true},out=f.secondary1090ComposeHead(base,h);
 assert.ok(s.angle>0&&h.angle>0);assert.equal(out.hair,Math.min(5,s.angle+h.angle));assert.equal(out.chest,.4);assert.equal(out.hairOn,true);assert.equal(base.hair,s.angle);
});
test('zero delta, long pause and invalid samples avoid spurious impulse',()=>{
 let h=f.secondary1090HeadAdvance(f.secondary1090HeadState(),0,.01);h=f.secondary1090HeadAdvance(h,4,.04);
 const same=f.secondary1090HeadAdvance(h,6,0);assert.equal(same.angle,h.angle);assert.equal(same.tilt,h.tilt);
 const reset=f.secondary1090HeadAdvance(h,-5,.4);assert.equal(reset.angle,0);assert.equal(reset.rate,0);assert.equal(reset.tilt,-5);
 assert.equal(f.secondary1090HeadAdvance(h,NaN,.01).tilt,null);
});
test('combined response stays bounded across 24, 30, 60, and 120 fps',()=>{
 const run=hz=>{let h=f.secondary1090HeadState(),s=f.secondary1090State(),max=0;for(let i=0;i<=hz*3;i++){const t=i/hz,tilt=6*Math.sin(2*Math.PI*t);h=f.secondary1090HeadAdvance(h,tilt,1/hz);s=f.secondary1090Advance(s,1.2*60/hz,1/hz);const o=f.secondary1090ComposeHead({chest:.2,hair:s.angle,hairOn:true},h);assert.ok(Number.isFinite(o.hair)&&Math.abs(o.hair)<=5);assert.ok(Math.abs(h.angle)<=2.5);max=Math.max(max,Math.abs(h.angle));}return max;};
 const baseline=run(120);for(const hz of [24,30,60])assert.ok(Math.abs(run(hz)-baseline)<.3);
});
test('extreme opposing contributions clamp while retaining non-hair channels',()=>{
 const b={chest:.8,hair:4.9,hairOn:true};assert.equal(f.secondary1090ComposeHead(b,{angle:2.5}).hair,5);assert.equal(f.secondary1090ComposeHead({...b,hair:-4.9},{angle:-2.5}).hair,-5);assert.equal(b.hair,4.9);
});
