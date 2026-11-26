'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const taper=require('../zoeos_ui/web/zoe-v510-contour-taper.js');
const all=[9,10,11,12];

function rectangle(width=64,height=200){
 const a=new Uint8ClampedArray(width*height*4);
 for(let y=0;y<height;y++)for(let x=15;x<49;x++){
  const i=4*(y*width+x);
  a[i]=226;a[i+1]=150;a[i+2]=128;a[i+3]=255;
 }
 return a;
}
function rowWidth(data,w,y){
 let n=0;
 for(let x=0;x<w;x++)if(data[(y*w+x)*4+3]>=90)n++;
 return n;
}
test('only four existing thigh/calf source layers have a contour profile',()=>{
 assert.deepEqual(Object.keys(taper.LAYERS).map(Number),all);
 assert.deepEqual(all.map(x=>taper.LAYERS[x].kind),['thigh','thigh','calf','calf']);
 assert.ok(taper.LAYERS[11].angle==='kr'&&taper.LAYERS[12].angle==='kl');
 for(const kind of ['thigh','calf'])for(let t=0;t<=1;t+=.01){
  const s=taper.rowScale(kind,t,1);
  assert.ok(Number.isFinite(s)&&s>=.955&&s<=1.055);
 }
});
test('the straight standing pose is bit-identical to each owner-source pixel',()=>{
 const raw=rectangle();
 const changed=taper.warpRGBA(raw,64,200,'calf',0);
 assert.deepEqual(changed,raw);
 assert.notStrictEqual(changed,raw);
 assert.equal(taper.bendStrength(0),0);
 assert.equal(taper.bendStrength(4.9),0);
 assert.ok(taper.bendStrength(40)>.95);
});
test('calf muscle expands mildly when bent, without changing original texture colours',()=>{
 const raw=rectangle(),changed=taper.warpRGBA(raw,64,200,'calf',1);
 const row=Math.round((200-1)*.23);
 assert.ok(rowWidth(changed,64,row)>rowWidth(raw,64,row));
 assert.ok(rowWidth(changed,64,row)<=rowWidth(raw,64,row)+3);
 let alphaPixels=0,changedPixels=0;
 for(let i=0;i<raw.length;i+=4){
  if(raw[i+3]!==changed[i+3])changedPixels++;
  if(changed[i+3]>=240){alphaPixels++;assert.equal(changed[i],226);assert.equal(changed[i+1],150);}
 }
 assert.ok(alphaPixels>500);
 assert.ok(changedPixels>20);
});
test('the thigh contour stays within its original image and does not expand the whole body',()=>{
 const raw=rectangle(),changed=taper.warpRGBA(raw,64,200,'thigh',1);
 assert.equal(changed.length,raw.length);
 assert.ok(taper.rowScale('thigh',.88,1)<1);
 assert.ok(taper.rowScale('thigh',0,1)===1);
 assert.ok(taper.rowScale('thigh',1,1)===1);
});
test('malformed dimensions, transparent source, and undefined anatomy fail closed',()=>{
 const src=rectangle();
 assert.equal(taper.warpRGBA(src,64,201,'calf',1),null);
 assert.equal(taper.warpRGBA(src,64,200,'face',1),null);
 assert.equal(taper.warpRGBA(src,64,200,'calf',NaN),null);
 assert.equal(taper.rowCenters(new Uint8ClampedArray(64*200*4),64,200),null);
 assert.equal(taper.bendStrength(Infinity),0);
});
test('new optional art runs after source-integrity and previous independent layer addons',()=>{
 const parent=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 assert.doesNotThrow(()=>new Function(parent));
 assert.ok(parent.includes('repairAndVerifyDistalHierarchy(win,verifiedHTML)'));
 assert.ok(parent.includes('repairAndVerifyIKConnectors(win,fixedHierarchy)'));
 assert.ok(parent.includes('zoe-v510-leg-texture-extensions.js'));
 assert.ok(parent.includes('zoe-v510-contour-taper.js'));
 assert.ok(parent.indexOf('zoe-v510-leg-texture-extensions.js')<
           parent.indexOf('zoe-v510-contour-taper.js'));
});
