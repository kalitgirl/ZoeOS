const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const a=source.indexOf('const secondary1090Clamp='),b=source.indexOf('const secondary1090={',a);assert.ok(a>=0&&b>a);
 const x=source.indexOf('function drawBehaviourRearHair('),y=source.indexOf('function behaviourFrame(',x);assert.ok(x>=0&&y>x);
 return new Function('ctx','piece','attentionState','applyAttentionHeadTransform','behaviourRender',source.slice(a,b)+'\n'+source.slice(x,y)+'\nreturn {secondary1090HeadState,secondary1090HeadPoseAdvance,secondary1090ComposeHead,secondary1090HairWarp,drawBehaviourRearHair};');
}
const f=extract(source)();
const pose=(tilt=0,yaw=0,pitch=0)=>({tilt,yaw,pitch});
test('yaw and pitch drive independent opposing lag without changing roll',()=>{
 let h=f.secondary1090HeadState();
 for(let i=0;i<30;i++)h=f.secondary1090HeadPoseAdvance(h,pose(0,i*.2,0),1/60);
 assert.ok(h.yawLag.angle<-.1);assert.equal(h.pitchLag.angle,0);assert.equal(h.angle,0);
 h=f.secondary1090HeadState();
 for(let i=0;i<30;i++)h=f.secondary1090HeadPoseAdvance(h,pose(0,0,-i*.2),1/60);
 assert.ok(h.pitchLag.angle>.1);assert.equal(h.yawLag.angle,0);assert.equal(h.angle,0);
});
test('all axes settle and reset safely after interruption',()=>{
 let h=f.secondary1090HeadState();
 for(let i=0;i<30;i++)h=f.secondary1090HeadPoseAdvance(h,pose(i*.2,i*.2,-i*.2),1/60);
 for(let i=0;i<240;i++)h=f.secondary1090HeadPoseAdvance(h,pose(5.8,5.8,-5.8),1/60);
 for(const a of [h,h.yawLag,h.pitchLag])assert.ok(Math.abs(a.angle)<1e-6);
 const reset=f.secondary1090HeadPoseAdvance(h,pose(0,0,0),.4);
 for(const a of [reset,reset.yawLag,reset.pitchLag])assert.equal(a.angle,0);
 assert.equal(f.secondary1090HeadPoseAdvance(h,pose(0,NaN,0),.1).tilt,null);
});
test('bounded affine response fixes shared hair pivot and preserves orientation',()=>{
 for(const yaw of [-100,-2.5,0,2.5,100,NaN])for(const pitch of [-100,0,100,NaN]){
 const [a,b,c,d,e,g]=f.secondary1090HairWarp(yaw,pitch,1);
 assert.ok([a,b,c,d,e,g].every(Number.isFinite));assert.ok(a*d-b*c>=.98-1e-12);assert.ok(a*d-b*c<=1.02+1e-12);
 assert.ok(Math.abs(a*350+c*100+e-350)<1e-10);assert.ok(Math.abs(b*350+d*100+g-100)<1e-10);
 }
 assert.equal(f.secondary1090HairWarp(0,0).join(','),'1,0,0,1,0,0');
});
test('rear-hair draw uses both weighted matrices and restores canvas state',()=>{
 const events=[];let depth=0;
 const ctx={save(){depth++},restore(){depth--},transform(...m){events.push(m)}};
 const render={hairOn:true,hair:2,hairYaw:2,hairPitch:-1};
 const api=extract(source)(ctx,(...args)=>events.push(args),()=>({}),()=>{},render);
 api.drawBehaviourRearHair({});assert.equal(depth,0);assert.equal(events.length,4);
 assert.equal(events[0].join(','),f.secondary1090HairWarp(2,-1,.55).join(','));
 assert.equal(events[2].join(','),f.secondary1090HairWarp(2,-1,1).join(','));
 assert.equal(events[1][0],16);assert.equal(events[3][0],15);
});
test('three-axis response stays bounded across common frame rates and retains breath',()=>{
 const run=hz=>{let h=f.secondary1090HeadState(),peak=0;
 for(let i=0;i<=hz*3;i++){const t=i/hz;h=f.secondary1090HeadPoseAdvance(h,pose(4*Math.sin(t*6),6*Math.sin(t*5),4*Math.cos(t*4)),1/hz);
 const o=f.secondary1090ComposeHead({chest:.4,hair:3,hairOn:true},h);assert.equal(o.chest,.4);assert.ok(Math.abs(o.hair)<=5&&Math.abs(o.hairYaw)<=2.5&&Math.abs(o.hairPitch)<=2.5);peak=Math.max(peak,Math.abs(o.hairYaw));}return peak;};
 const p=run(120);for(const hz of [24,30,60])assert.ok(Math.abs(run(hz)-p)<.35);
});
