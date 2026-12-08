const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function extract(source){
 const line=p=>{const a=source.split('\n').filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const code=['const balanceClamp=','function balanceLandingProfile(','function balanceLandingCompression(','function balanceLandingBrace(','function spineRequested(','function attentionClamp(','function scene960Stabilise(','function scene960HeadOwnership(','function scene960StableFace(','function faceBounds(','function neutralFaceState(','const anchorDefaults=','const anchors=','function spineMatrix(','function spineHierarchy('].map(line).join('\n');
 return new Function('uiEl','environment','balance','sceneStride','adaptivePhase','DOMMatrix',code+'\nreturn {balanceLandingProfile,balanceLandingCompression,balanceLandingBrace,spineRequested,scene960HeadOwnership,scene960StableFace,neutralFaceState,spineHierarchy,anchors};')(id=>controls[id]??{checked:false,value:0},env,balance,{render:null},()=>0,Matrix);
}
// Minimal affine matrix fixture implementing the operations used by the actual hierarchy.
class Matrix{
 constructor(a=1,b=0,c=0,d=1,e=0,f=0){Object.assign(this,{a,b,c,d,e,f});}
 multiply(m){const n=this;return new Matrix(n.a*m.a+n.c*m.b,n.b*m.a+n.d*m.b,n.a*m.c+n.c*m.d,n.b*m.c+n.d*m.d,n.a*m.e+n.c*m.f+n.e,n.b*m.e+n.d*m.f+n.f);}
 translate(x,y){return this.multiply(new Matrix(1,0,0,1,x,y));}
 rotate(deg){const r=deg*Math.PI/180,c=Math.cos(r),s=Math.sin(r);return this.multiply(new Matrix(c,s,-s,c));}
 point(p){return {x:this.a*p.x+this.c*p.y+this.e,y:this.b*p.x+this.d*p.y+this.f};}
}
const controls={spineAuto:{checked:true},spinePelvis:{value:0},spineBend:{value:0},spineShoulder:{value:0}},env={enabled:true,path:null},balance={mode:'landing',correction:0,landingProfile:null},f=extract(source);
const profile=dx=>f.balanceLandingProfile({kind:'jump',duration:.85,start:{x:100},end:{x:100+dx}});
test('opposite travel mirrors the brace, pure vertical landing does not lean',()=>{
 const a=f.balanceLandingBrace({mode:'landing',correction:30,landingProfile:profile(100)}),b=f.balanceLandingBrace({mode:'landing',correction:30,landingProfile:profile(-100)}),z=f.balanceLandingBrace({mode:'landing',correction:30,landingProfile:profile(0)});
 assert.equal(a.bend,-4);assert.equal(a.shoulder,2);assert.equal(b.bend,4);assert.equal(b.shoulder,-2);assert.ok(z.bend===0&&z.shoulder===0);
});
test('upper-body brace tracks the existing landing envelope and leaves pelvis unchanged',()=>{
 balance.landingProfile=profile(100);let peak=0;
 for(let i=0;i<=100;i++){balance.correction=f.balanceLandingCompression(balance.landingProfile,balance.landingProfile.duration*(1-i/100));const req=f.spineRequested();assert.equal(req.p,0);assert.ok(Math.abs(req.b)<=4&&Math.abs(req.s)<=2);peak=Math.max(peak,Math.abs(req.b));if(i===0||i===100)assert.ok(req.b===0&&req.s===0);}
 assert.ok(peak>2);
});
test('actual spine hierarchy leaves both lower-body anchors fixed during bracing',()=>{
 balance.landingProfile=profile(-100);balance.correction=25;const req=f.spineRequested(),h=f.spineHierarchy(req.p,req.b,req.s);
 for(const k of ['hipL','hipR','kneeL','kneeR','ankleL','ankleR']){const p=f.anchors[k],q=h.lower.point(p);assert.equal(q.x,p.x);assert.equal(q.y,p.y);}
 const q=h.upper.point(f.anchors.shoulderL);assert.ok(Math.hypot(q.x-f.anchors.shoulderL.x,q.y-f.anchors.shoulderL.y)>1);
});
test('automatic brace is disabled by manual spine mode or another motion owner',()=>{
 balance.landingProfile=profile(100);balance.correction=30;controls.spineAuto.checked=false;assert.equal(f.spineRequested().b,0);controls.spineAuto.checked=true;balance.mode='gait';assert.equal(f.spineRequested().b,0);balance.mode='landing';env.enabled=false;assert.equal(f.spineRequested().b,0);env.enabled=true;
});
test('landing head correction preserves all other facial channels and releases manual ownership',()=>{
 const b={...f.neutralFaceState(),jaw:.7,round:.6,lb:1,rb:.2,lx:1,rx:-1};let c=0;for(let i=0;i<30;i++)c=f.scene960HeadOwnership(c,2,true,false,1/60);
 const q=f.scene960StableFace(b,c);assert.ok(Math.abs(2+q.tilt)<2);for(const k of Object.keys(b))if(k!=='tilt')assert.equal(q[k],b[k],k);
 assert.equal(f.scene960HeadOwnership(c,2,true,true,1/60),0);
});
test('landing wiring forces planted-foot protection and enables existing head stabilisation',()=>{
 assert.ok(source.includes("pin=uiEl('spinePin').checked||!!sceneStride.render||balance.mode==='landing'"));
 assert.ok(source.includes("stabilise=(!!environment.path||balance.mode==='landing')"));
});
