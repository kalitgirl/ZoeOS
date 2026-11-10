'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const repo = path.resolve(__dirname,'..');
const v5 = require('../zoeos_ui/web/zoe-v510-main-renderer.js');
const bounds=JSON.parse(fs.readFileSync(path.join(repo,'zoeos_ui/assets/zoe-v510/source/render_bounds.json'),'utf8'));
const layerNames=v5.NAMES;
const character = {
  project(point) {return {x:500+(point.x-.5)*2*(395-point.depth*157),y:570-point.depth*335};},
  layoutFor() {return {bodyHeight:320,fit:1,ox:0,oy:0};},
};
function sampleManifest() {
  const paths=Object.values(bounds.layers);
  const ids=Object.keys(bounds.layers);
  return {canvas:[700,1000],layers:ids.map((id,index)=>({id,alignedFile:bounds.layers[id].file,
    drawOrderBottomToTop:index,
    rigPart:id==='upper_leg_screen_left'?{restA:[300,479],restB:[302,695]}:
            id==='upper_leg_screen_right'?{restA:[400,479],restB:[398,695]}:
            id==='lower_leg_screen_left'?{restA:[302,695],restB:[300,898]}:
            id==='lower_leg_screen_right'?{restA:[398,695],restB:[400,898]}:
            id==='foot_screen_left'?{restA:[300,898],restB:[300,946]}:
            id==='foot_screen_right'?{restA:[400,898],restB:[400,946]}:
            id==='upper_arm_screen_left'?{restA:[270,255],restB:[248,385]}:
            id==='upper_arm_screen_right'?{restA:[430,255],restB:[452,385]}:
            id==='forearm_screen_left'?{restA:[248,385],restB:[236,505]}:
            id==='forearm_screen_right'?{restA:[452,385],restB:[464,505]}:
            id==='hand_screen_left'?{restA:[236,505],restB:[239,578]}:
            id==='hand_screen_right'?{restA:[464,505],restB:[461,578]}:undefined,
  }))};
}
function mockCanvas() {
  const calls=[];
  const gradient={addColorStop(){}};
  const ctx=new Proxy({createLinearGradient(){return gradient;}},
    {get(target,prop){if(prop in target)return target[prop];return (...args)=>{calls.push([prop,...args]);};},
    set(target,key,val){target[key]=val;return true;}});
  return {width:1,height:1,calls,getContext(which){assert.equal(which,'2d');return ctx;}};
}
const art=()=>{
  const layers=v5.baseLayers(sampleManifest(),bounds);
  const images=Object.fromEntries(layers.map(x=>[x.id,{width:700,height:1000}]));
  return {layers,images,version:'5.10.00'};
};

test('source art manifest requires exactly 17 aligned images',()=>{
  assert.equal(v5.VERSION,'5.10.00');
  assert.equal(layerNames.length,17);
  assert.equal(v5.baseLayers(sampleManifest(),bounds).length,17);
  const bad=sampleManifest();bad.layers[0].alignedFile='../other.png';
  assert.throws(()=>v5.baseLayers(bad,bounds),/Invalid source layer inventory/);
  const another=sampleManifest();another.layers.pop();
  assert.throws(()=>v5.baseLayers(another,bounds),/Invalid v5.10 source layer manifest/);
});

test('neutral and stepping poses render without touching the legacy renderer',()=>{
  const canvas=mockCanvas(),renderer=v5.createRenderer({canvas,art:art(),character});
  renderer.resize(700,1000,1);
  const place={x:.5,depth:.1};
  const p={left:{contact:true,world:{x:.47,depth:.1},lift:0},right:{contact:true,world:{x:.53,depth:.1},lift:0}};
  renderer.draw({position:place,yaw:0},p,{layout:{bodyHeight:320,fit:1,ox:0,oy:0},time:0});
  renderer.draw({position:place,yaw:0},{...p,right:{contact:false,world:{x:.55,depth:.1},lift:.06},armSwing:.45},
    {layout:{bodyHeight:320,fit:1,ox:0,oy:0},time:1});
  assert.equal(renderer.snapshot().draws,2);
  assert.equal(renderer.snapshot().sourceRig,'5.10.00');
  assert.ok(canvas.calls.some(x=>x[0]==='drawImage'));
  renderer.destroy();
});

test('world-locked toe anchor remains invariant as the root body moves',()=>{
  const c=mockCanvas(),renderer=v5.createRenderer({canvas:c,art:art(),character});
  const foot={x:.48,depth:.12};
  const pose={left:{contact:true,world:foot,lift:0},right:{contact:true,world:{x:.52,depth:.12},lift:0}};
  const source=[];
  for(const p of [{x:.5,depth:.12},{x:.53,depth:.14},{x:.56,depth:.17}]){
    const scale=320/946;
    const relative=renderer.targetFeet({position:p},pose,scale).left.toe;
    const origin=character.project(p);
    source.push({x:origin.x+(relative[0]-350)*scale,y:origin.y+(relative[1]-946)*scale});
  }
  const trueWorld=character.project(foot);
  for(const pt of source){assert.ok(Math.abs(pt.x-trueWorld.x)<1e-8);assert.ok(Math.abs(pt.y-trueWorld.y)<1e-8);}
});

test('source art can be loaded from exact versioned asset paths',async()=>{
  const manifest=sampleManifest();
  const requested=[];
  const fakeFetch=async url=>{
    requested.push(url);
    return {ok:true,json:async()=>url.endsWith('layer_manifest.json')?manifest:bounds};
  };
  const imageFactory=()=>({naturalWidth:700,naturalHeight:1000,async decode(){}});
  const loaded=await v5.load({prefix:'/assets/zoe-v510/source/',fetchImpl:fakeFetch,imageFactory});
  assert.equal(loaded.layers.length,17);
  assert.equal(Object.keys(loaded.images).length,17);
  assert.equal(requested.length,2);
});