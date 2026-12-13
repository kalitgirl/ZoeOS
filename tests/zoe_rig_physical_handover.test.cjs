const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const a=source.indexOf('const secondary1090Clamp='),b=source.indexOf('const secondary1090={',a);assert.ok(a>=0&&b>a);
 return new Function(['function attentionClamp(','function scene960Stabilise(','function scene960HeadOwnership(','function scene960ResetPhysical('].map(line).join('\n')+'\n'+source.slice(a,b)+'\nreturn {scene960HeadOwnership,scene960ResetPhysical,secondary1090HeadState,secondary1090HeadAdvance,secondary1090HeadPoseAdvance};')();
}
const f=extract(source);
test('manual face ownership releases automatic counter tilt',()=>{
 assert.equal(f.scene960HeadOwnership(2,3,true,true,.016),0);
 assert.equal(f.scene960HeadOwnership(-2,-3,false,true,0),0);
 assert.ok(f.scene960HeadOwnership(2,0,false,false,.016)>0);
});
test('handover resets all angular springs and seeds a fresh baseline',()=>{
 const scene={headCorrection:2,gaze:{lx:1}},secondary={head:f.secondary1090HeadPoseAdvance(f.secondary1090HeadState(),{tilt:5,yaw:4,pitch:3},.016),state:{angle:.8}};
 f.scene960ResetPhysical(scene,secondary);
 assert.equal(scene.headCorrection,0);assert.equal(scene.gaze.lx,1);assert.equal(secondary.state.angle,.8);
 assert.equal(secondary.head.tilt,null);assert.equal(secondary.head.yawLag,undefined);
 const resumed=f.secondary1090HeadPoseAdvance(secondary.head,{tilt:-5,yaw:-3,pitch:2},.016);
 for(const axis of [resumed,resumed.yawLag,resumed.pitchLag]){assert.equal(axis.angle,0);assert.equal(axis.rate,0);}
});
test('angular wraparound matches equivalent unwrapped motion on all axes',()=>{
 for(const sign of [-1,1]){
 const pose=n=>({tilt:n,yaw:n,pitch:n});
 const h=f.secondary1090HeadPoseAdvance(f.secondary1090HeadState(),pose(179*sign),.016);
 const a=f.secondary1090HeadPoseAdvance(h,pose(-179*sign),.05),b=f.secondary1090HeadPoseAdvance(h,pose(181*sign),.05);
 for(const [x,y] of [[a,b],[a.yawLag,b.yawLag],[a.pitchLag,b.pitchLag]]){for(const k of ['rate','angle','velocity'])assert.ok(Math.abs(x[k]-y[k])<1e-12,k);assert.ok(x.angle*sign<0);}
 }
});
test('stationary angles separated by full turns produce no phantom movement',()=>{
 const h=f.secondary1090HeadAdvance(f.secondary1090HeadState(),7,.016);
 const a=f.secondary1090HeadAdvance(h,367,.016);assert.equal(a.angle,0);assert.equal(a.rate,0);
});
test('actual scene wrapper resets before delegating to explicit renderer',()=>{
 const line=source.split('\n').find(l=>l.startsWith('const scene960OldCore=drawCore;drawCore=function()'));assert.ok(line);
 const scene={run:{},headCorrection:2,last:0},secondary={head:{tilt:4,rate:1,angle:1,velocity:2}};
 const execute=new Function('scene960','secondary1090','scene960ResetPhysical','environment','motion910','envBusy','calibrate','uiEl','performance','let drawCore=()=>({head:secondary1090.head,correction:scene960.headCorrection});\n'+line+'\nreturn drawCore();');
 for(const mode of ['disabled','clip','busy','calibration']){
 scene.headCorrection=2;secondary.head={tilt:4,rate:1,angle:1,velocity:2};
 const result=execute(scene,secondary,f.scene960ResetPhysical,{enabled:mode!=='disabled'},{rendering:mode==='clip'},()=>mode==='busy',{checked:mode==='calibration'},()=>({}),{now:()=>100});
 assert.equal(result.head.tilt,null);assert.equal(result.correction,0);assert.equal(scene.last,100);
 }
});
