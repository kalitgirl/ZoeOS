const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

const a=source.indexOf('function garment89Pose('),b=source.indexOf('function garment89Read(',a);assert.ok(a>=0&&b>a);
const pose=new Function(source.slice(a,b)+'\nreturn garment89Pose;')();
const point=(x,y)=>({x,y}),anchors={};
for(const [i,side] of ['L','R'].entries()){
 const x=100+100*i;Object.assign(anchors,{['shoulder'+side]:point(x,100),['elbow'+side]:point(x,150),['wrist'+side]:point(x,200),['hip'+side]:point(x,250),['knee'+side]:point(x,350),['ankle'+side]:point(x,450)});
}
const id={a:1,b:0,c:0,d:1,e:0,f:0},rot=(a,e=0,f=0)=>({a:Math.cos(a),b:Math.sin(a),c:-Math.sin(a),d:Math.cos(a),e,f});
const map=(m,p)=>point(m.a*p.x+m.c*p.y+m.e,m.b*p.x+m.d*p.y+m.f);
const near=(a,b)=>assert.ok(Math.hypot(a.x-b.x,a.y-b.y)<1e-8);
function fixture(){
 const arms={},legs={};
 for(const side of ['L','R']){const sh=anchors['shoulder'+side],hip=anchors['hip'+side];arms[side]={elbow:point(sh.x-30,sh.y+40),wrist:point(sh.x-65,sh.y+75),upper:.6,lower:.8,hand:1.1};legs[side]={knee:point(hip.x-60,hip.y+80),ankle:point(hip.x-60,hip.y+180),foot:point(hip.x-59,hip.y+179),upperAngle:.6435,lowerAngle:0,footAngle:.2,calfCorrection:point(0,0)};}
 return {arms,legs};
}
test('actual pivot transforms map to the corresponding draw-space joints',()=>{
 const {arms,legs}=fixture(),shift=point(12,-7),p=pose(anchors,shift,null,arms,legs,true);
 assert.equal(Object.keys(p.transforms).length,16);
 for(const side of ['L','R'])for(const [name,key] of [['Shoulder','shoulder'],['Elbow','elbow'],['Wrist','wrist'],['Hip','hip'],['Knee','knee'],['Ankle','ankle']])near(map(p.transforms[name+side],anchors[key+side]),p.joints[name+side]);
 near(p.joints.AnkleL,point(legs.L.foot.x+12,legs.L.foot.y-7));
});
test('actual inherited spine transforms compose before root translation',()=>{
 const {arms,legs}=fixture(),upper=rot(.2,5,7),lower=rot(-.1,-4,8),middle=rot(.05),shift=point(10,20),p=pose(anchors,shift,{upper,lower,middle},arms,legs,true);
 for(const [name,v,m] of [['WristL',arms.L.wrist,upper],['KneeR',legs.R.knee,lower]]){const q=map(m,v);near(p.joints[name],point(q.x+10,q.y+20));}
 for(const m of Object.values(p.transforms))assert.ok(Math.abs(m.a*m.d-m.b*m.c-1)<1e-10);
});
test('legacy affine calf correction is explicitly unsupported rather than reported rigid',()=>{
 const {arms,legs}=fixture();legs.R.calfCorrection=point(1,0);const p=pose(anchors,point(0,0),null,arms,legs,false);
 assert.equal(p.transforms.KneeR,undefined);assert.ok(p.joints.KneeR);assert.equal(p.unsupported.join(','),'KneeR');assert.ok(p.transforms.KneeL);
});
test('invalid samples fail closed and snapshots do not alias input geometry',()=>{
 const {arms,legs}=fixture();const p=pose(anchors,point(0,0),null,arms,legs,true);arms.L.wrist.x+=10;assert.ok(p.joints.WristL.x!==arms.L.wrist.x);
 legs.R.footAngle=NaN;assert.equal(pose(anchors,point(0,0),null,arms,legs,true),null);
});
test('renderer publishes only after corrected legs, hand angles and drawing have completed',()=>{
 const i=source.indexOf('function drawCore(){garment89Frame=null'),j=source.indexOf('const garmentPose=garment89Pose(',i);assert.ok(i>=0&&j>i);
 for(const token of ['leg114Capture(leg114,ikEnabled)','const handLA=','updateJointInspection();'])assert.ok(source.indexOf(token,i)<j&&source.indexOf(token,i)>i);
 assert.ok(source.includes('window.ZoeGarmentSkeleton=Object.freeze({frame:garment89Read})'));
});
