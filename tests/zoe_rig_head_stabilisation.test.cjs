const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const prefixes=['function attentionClamp(','function faceBounds(','function neutralFaceState(','const mouthKeys=','const visemeRows=','function visemeState(','function scene960UpperRoll(','function scene960Stabilise(','function scene960StableFace('];
 const lines=prefixes.map(p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]});
 return new Function(lines.join('\n')+'\nreturn {neutralFaceState,visemeState,scene960UpperRoll,scene960Stabilise,scene960StableFace};')();
}
const f=extract(source);
const matrix=degrees=>({upper:{a:Math.cos(degrees*Math.PI/180),b:Math.sin(degrees*Math.PI/180)}});
test('upper body roll is measured from actual transform, including negative roll',()=>{
 for(const deg of [-12,-4,0,4,12])assert.ok(Math.abs(f.scene960UpperRoll(matrix(deg))-deg)<1e-10);
 assert.equal(f.scene960UpperRoll(null),0);assert.equal(f.scene960UpperRoll({upper:{a:0,b:0}}),0);
});
test('bounded counter-tilt reduces inherited world head roll',()=>{
 for(const roll of [-3,-2,2,3]){let c=0;for(let i=0;i<60;i++)c=f.scene960Stabilise(c,roll,true,1/60);
 assert.ok(Math.abs(roll+c)<Math.abs(roll)*.26);assert.ok(Math.abs(c)<=2.5);}
});
test('gait counter-tilt recovers smoothly after stopping and is frame-rate consistent',()=>{
 const run=hz=>{let c=0;for(let i=0;i<hz;i++)c=f.scene960Stabilise(c,3,true,1/hz);const start=c;for(let i=0;i<hz;i++){const next=f.scene960Stabilise(c,0,false,1/hz);assert.ok(Math.abs(next)<=Math.abs(c));c=next;}assert.ok(Math.abs(c)<.005);return [start,c];};
 const a=run(120);for(const hz of [24,30,60]){const b=run(hz);assert.ok(Math.abs(a[0]-b[0])<1e-10);assert.ok(Math.abs(a[1]-b[1])<1e-10);}
});
test('all speech visemes and independent eye channels survive head counter-tilt',()=>{
 for(const shape of ['REST','MBP','FV','TH','TD','KG','CH','SZ','N','R','L','A','E','I','O','U']){
 const b={...f.neutralFaceState(),...f.visemeState(shape),tilt:6.8,yaw:5,pitch:-2,lx:1,rx:-1,lb:1,rb:.2};
 for(const c of [-2.5,0,2.5]){const r=f.scene960StableFace(b,c);for(const k of Object.keys(b))if(k!=='tilt')assert.equal(r[k],b[k],k);assert.ok(Math.abs(r.tilt)<=7);assert.equal(b.tilt,6.8);}
 }
});
test('zero delta and interrupted clock are safe and bounded',()=>{
 assert.equal(f.scene960Stabilise(.5,3,true,0),.5);assert.equal(f.scene960Stabilise(.5,3,true,.5),0);assert.equal(f.scene960Stabilise(.5,NaN,true,.01),0);
 let c=0;for(let i=0;i<120;i++){c=f.scene960Stabilise(c,i%2?100:-100,true,1/120);assert.ok(Number.isFinite(c)&&Math.abs(c)<=2.5);}
});
