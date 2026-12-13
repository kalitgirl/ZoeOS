const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');
const metrics={};

function extract(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const a=source.indexOf('function footForwardKinematics('),b=source.indexOf('function footPlantSolve(',a);
 const code=['const anchorDefaults=','const anchors=','const defaultJointLimits=','const jointLimits=','function knee115Angle(','function knee115Key(','function limitAngle(','const balanceClamp=','function balanceFeet(','function balanceLandingProfile(','function balanceLandingCompression(','function balanceClearLanding(','function strideSolve(','function wholeWorld(','function balanceStaticLegs('].map(line).join('\n')+'\n'+source.slice(a,b);
 return new Function('document','vals','balance','environment','surfaceVisual',code+'\nreturn {balanceFeet,balanceLandingProfile,balanceLandingCompression,balanceClearLanding,footForwardKinematics,balanceStaticLegs,wholeWorld};')({getElementById:()=>({checked:true})},pose,state,{},()=>visual);
}
const pose={hl:0,kl:0,hr:0,kr:0,sl:7,sr:-8,el:11,er:-12},state={mode:'landing',targets:null},visual={x:400,y:500,scale:.4,anchor:949};
const f=extract(source);
test('jump, climb and different speeds yield bounded distinct landing profiles',()=>{
 const jump=f.balanceLandingProfile({kind:'jump',duration:.85}),climb=f.balanceLandingProfile({kind:'climb',duration:1.25}),fast=f.balanceLandingProfile({kind:'jump',duration:.3});
 assert.ok(jump.depth>climb.depth&&jump.duration>climb.duration);assert.ok(fast.depth>=jump.depth&&fast.depth<=30&&fast.duration<=.42);assert.equal(f.balanceLandingProfile({duration:0}),null);
});
test('compression peaks early and returns smoothly with exact endpoints',()=>{
 const p=f.balanceLandingProfile({kind:'jump',duration:.85});assert.equal(f.balanceLandingCompression(p,p.duration),0);assert.equal(f.balanceLandingCompression(p,0),0);
 assert.ok(Math.abs(f.balanceLandingCompression(p,p.duration*.68)-p.depth)<1e-9,'peak');
 assert.ok(f.balanceLandingCompression(p,p.duration*.1)<p.depth*.1,'tail');
 for(let i=0;i<=100;i++){const x=f.balanceLandingCompression(p,p.duration*i/100);assert.ok(x>=0&&x<=p.depth,'bound '+i);}
});
test('both calibrated ankles retain fixed world targets across landing and recovery',()=>{
 let count=0,worst=0;
 for(const scale of [.24,.33,.43])for(const kind of ['jump','climb'])for(const hz of [24,30,60,120]){
 const p=f.balanceLandingProfile({kind,duration:kind==='jump'?.85:1.25});
 Object.assign(visual,{x:400,y:500,scale,anchor:949});state.targets=f.balanceFeet(visual);
 for(let i=0;i<=Math.ceil(p.duration*hz);i++){
 visual.anchor=949-f.balanceLandingCompression(p,Math.max(0,p.duration-i/hz));f.balanceStaticLegs();
 for(const side of ['L','R']){const actual=f.wholeWorld(f.footForwardKinematics(side,pose),visual),target=state.targets[side],error=Math.hypot(actual.x-target.x,actual.y-target.y);worst=Math.max(worst,error);assert.ok(error<.001,side+' '+error);count++;}
 assert.ok(pose.kl<=0&&pose.kr<=0);assert.equal(pose.sl,7);assert.equal(pose.sr,-8);
 }
 }
 assert.ok(count>500);metrics.samples=count;metrics.maxAnkleError=worst;
});
test('clearing landing removes stale impact state without changing other channels',()=>{
 const b={landing:.2,landingProfile:{depth:20},shift:3,mode:'gait'};f.balanceClearLanding(b);assert.equal(b.landing,0);assert.equal(b.landingProfile,null);assert.equal(b.shift,3);assert.equal(b.mode,'gait');
});
test('actual surface completion wrapper starts recovery once, not every frame',()=>{
 const line=source.split('\n').find(l=>l.startsWith('const balanceOldSurfaceStep=surfaceStep;'));
 const surface={flight:{kind:'jump',duration:.85}},b={landing:0,landingProfile:null};let calls=0;
 const run=new Function('surface','balance','balanceLandingProfile','old','let surfaceStep=old;\n'+line+'\nreturn surfaceStep;')(surface,b,f.balanceLandingProfile,()=>{calls++;surface.flight=null;return true;});
 run(.02);assert.ok(b.landing>0);b.landing=.1;run(.02);assert.equal(b.landing,.1);assert.equal(calls,2);
});
