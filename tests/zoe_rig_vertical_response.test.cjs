const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const a=source.indexOf('const secondary1090Clamp='),b=source.indexOf('const secondary1090={',a);assert.ok(a>=0&&b>a);
 return new Function(source.slice(a,b)+'\nreturn {secondary1090VerticalY,secondary1090VerticalState,secondary1090VerticalAdvance,secondary1090ComposeHead,secondary1090HairWarp};')();
}
const f=extract(source),initial=f.secondary1090VerticalState;
test('displayed body anchor includes gait compression and surface elevation',()=>{
 assert.equal(f.secondary1090VerticalY({y:500,scale:.5,anchor:949}),200.5);
 assert.equal(f.secondary1090VerticalY({y:500,scale:.5,anchor:929}),210.5);
 assert.equal(f.secondary1090VerticalY({y:450,scale:.5,anchor:949}),150.5);
 assert.ok(Number.isNaN(f.secondary1090VerticalY({y:NaN,scale:.5,anchor:949})));
});
test('upward and downward motion produce opposite bounded hair pitch',()=>{
 for(const sign of [-1,1]){let s=initial();for(let i=0;i<18;i++)s=f.secondary1090VerticalAdvance(s,sign*1.5,1/60);
 assert.ok(s.angle*sign<-.1);assert.ok(Math.abs(s.angle)<=2);
 for(let i=0;i<180;i++)s=f.secondary1090VerticalAdvance(s,0,1/60);
 assert.ok(Math.abs(s.angle)<1e-6);}
});
test('jump and landing stop recover at four frame rates without invalid output',()=>{
 const run=hz=>{let s=initial(),last=0,peak=0;for(let i=1;i<=3*hz;i++){const t=i/hz,y=t<1?-55*4*t*(1-t):0;s=f.secondary1090VerticalAdvance(s,y-last,1/hz);last=y;assert.ok(Number.isFinite(s.angle)&&Math.abs(s.angle)<=2);peak=Math.max(peak,Math.abs(s.angle));}assert.ok(Math.abs(s.angle)<.001);return peak;};
 const ref=run(120);for(const hz of [24,30,60])assert.ok(Math.abs(run(hz)-ref)<.4);
});
test('zero dt, teleport and long pause do not inject motion',()=>{
 const s=f.secondary1090VerticalAdvance(initial(),2,.02);assert.equal(f.secondary1090VerticalAdvance(s,0,0).angle,s.angle);
 for(const [dy,dt] of [[100,.02],[0,.5],[NaN,.02],[1,-1]])assert.equal(f.secondary1090VerticalAdvance(s,dy,dt).angle,0);
});
test('vertical pitch composes with head pitch without changing breath, roll or fixed hair pivot',()=>{
 const base={chest:.8,hair:1.5,hairOn:true,hairPitch:1.8};
 const out=f.secondary1090ComposeHead(base,{angle:.5,yawLag:{angle:-1},pitchLag:{angle:1.4}});
 assert.equal(out.hairPitch,2.5);assert.equal(out.hair,2);assert.equal(out.chest,.8);assert.equal(base.hairPitch,1.8);
 const [a,b,c,d,e,g]=f.secondary1090HairWarp(out.hairYaw,out.hairPitch,1);
 assert.ok(a*d-b*c>0);assert.ok(Math.abs(c*100+e)<1e-9);assert.ok(Math.abs(d*100+g-100)<1e-9);
});
test('actual sampler advances once per scene timestamp and resets on backward time',()=>{
 const a=source.indexOf('const secondary1090Clamp='),b=source.indexOf('const secondary1090OldCore=',a);
 const env={last:0,visual:{x:0,y:500,anchor:949,scale:.5}};
 const sample=new Function('environment','surfaceVisual',source.slice(a,b)+'\nreturn {sample:secondary1090Sample,state:secondary1090};')(env,e=>e.visual);
 sample.sample();env.last=16;env.visual.y-=2;sample.sample();const v=sample.state.vertical.angle;
 env.visual.y-=2;sample.sample();assert.equal(sample.state.vertical.angle,v);
 env.last=8;sample.sample();assert.equal(sample.state.vertical.angle,0);assert.equal(sample.state.last.t,8);
});
