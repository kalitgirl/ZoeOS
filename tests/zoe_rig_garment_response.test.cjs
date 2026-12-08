const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Candidates/ZoeStyles_Review.html'),'utf8');

function extract(source){
 const a=source.indexOf('const clothClamp='),b=source.indexOf('let clothMotion=',a);assert.ok(a>=0&&b>a);
 return new Function(source.slice(a,b)+'\nreturn {clothState,clothAdvance,clothTexture};')();
}
const f=extract(source);
test('fabric follows acceleration independently and returns to rest at four frame rates',()=>{
 for(const hz of [24,30,60,120]){let s=f.clothAdvance(f.clothState(),0,0,0);
 for(let i=1;i<=Math.ceil(hz*.25);i++)s=f.clothAdvance(s,i/hz*90,0,i/hz*1000);
 assert.ok(s.loadX<0);assert.equal(s.loadY,0);
 const start=s.t,x=s.x;for(let i=1;i<=hz*3;i++)s=f.clothAdvance(s,x,0,start+i/hz*1000);
 assert.ok(Math.abs(s.loadX)<1e-6);assert.equal(s.loadY,0);}
});
test('vertical landing deceleration drives cloth without horizontal motion',()=>{
 let s=f.clothAdvance(f.clothState(),0,0,0);for(let i=1;i<=12;i++)s=f.clothAdvance(s,0,i*2,i*16);
 assert.ok(s.loadY<0);assert.equal(s.loadX,0);
 const before=s.t,y=s.y;for(let i=1;i<=8;i++)s=f.clothAdvance(s,0,y,before+i*16);
 assert.ok(s.loadY>0);
});
test('duplicate timestamps and interrupted clocks cannot inject cloth impulses',()=>{
 let s=f.clothAdvance(f.clothState(),0,0,0);s=f.clothAdvance(s,1,1,16);
 assert.equal(f.clothAdvance(s,20,20,16).loadX,s.loadX);
 for(const [x,y,t] of [[100,0,32],[0,0,1000],[0,0,8],[NaN,0,20]]){const r=f.clothAdvance(s,x,y,t);assert.equal(r.loadX,0);assert.equal(r.loadY,0);}
});
test('fabric motion preserves all alpha, non-material pixels, ribs and seam boundaries',()=>{
 const w=44,h=44,src=new Uint8ClampedArray(w*h*4),region=(x,y)=>x>=5&&x<39&&y>=5&&y<39?{kind:x<22?'knit':'shorts',rib:y===12}:null;
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){let i=(y*w+x)*4;src[i]=x*5;src[i+1]=y*5;src[i+2]=120;src[i+3]=x<3?0:x===3?128:255;}
 const original=src.slice();let changed=0;
 for(const [lx,ly] of [[1,1],[-1,1],[1,-1],[-1,-1]]){
 const out=f.clothTexture(src,w,h,region,lx,ly);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=(y*w+x)*4;assert.equal(out[i+3],src[i+3]);const r=region(x,y);
 const protectedPixel=!r||r.rib||x<8||x>=36||y<8||y>=36||Math.abs(y-12)<=3||x>=19&&x<=24;
 if(protectedPixel)for(let j=0;j<3;j++)assert.equal(out[i+j],src[i+j]);else if(out[i]!==src[i])changed++;}
 }
 assert.ok(changed>0);assert.ok(src.every((v,i)=>v===original[i]));assert.ok(f.clothTexture(src,w,h,region,0,0).every((v,i)=>v===src[i]));
});
test('render wrapper restores original image references even when renderer throws',()=>{
 const a=source.indexOf('const clothOldCore=drawCore;'),b=source.indexOf("el('zsClothMotion').onchange",a);assert.ok(a>=0&&b>a);
 const imgs={2:{name:'original'},3:{name:'other'}},saved=imgs[2],env={enabled:true,last:16},state={outfit:'purple_knit'};
 const render=new Function('imgs','environment','state','clothState','clothAdvance','clothImage','el','envBusy','calibrate','motion910','surfaceVisual','garmentIds','clothBuffers','let clothMotion=clothState();let drawCore=()=>{throw Error("render failure")};\n'+source.slice(a,b)+'\nreturn drawCore;')(imgs,env,state,f.clothState,f.clothAdvance,()=>({name:'temporary'}),()=>({checked:true}),()=>false,{checked:false},{rendering:false},()=>({x:1,y:1,scale:.4,anchor:949}),[2,3],new Map());
 let error=false;try{render();}catch(e){error=e.message==='render failure';}assert.ok(error);assert.equal(imgs[2],saved);assert.equal(imgs[3].name,'other');
});
