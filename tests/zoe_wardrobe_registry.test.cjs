const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const root=path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/');
const read=p=>fs.readFileSync(p,'utf8');
const contract=JSON.parse(read(path.join(root,'character-systems.json')));
const manifest=JSON.parse(read(path.join(root,'manifest.json')));
const reg=contract.components.ZoeStyles.ZoeClothes.assetRegistration;
const approved=JSON.parse(read(path.join(__dirname,'../zoeos_ui/assets/approved/registry.json')));
const source=read(path.join(root,reg.previewSources[0].path));
test('wardrobe registry does not promote unbound reference or generated preview artwork',()=>{
 assert.equal(reg.status,'authoring-only');assert.equal(reg.productionReady,false);assert.deepEqual(reg.productionGarments,[]);
 assert.ok(reg.referenceSources.every(a=>a.independentArtwork===false));assert.ok(reg.previewSources.every(a=>!a.bindingReviewed&&!a.productionReady));
});
test('registered composite sheet agrees with the approved source registry',()=>{
 for(const r of reg.referenceSources){const a=approved.assets.find(a=>a.id===r.assetId);assert.ok(a);assert.equal(r.sha256,a.sha256);assert.equal(a.binding.runtime_ready,false);assert.ok(a.reference_sections.includes('clothing_layers'));}
});
test('preview is bound to exact package bytes and preset declarations',()=>{
 const p=reg.previewSources[0],m=manifest.assets.find(a=>a.path===p.path);
 assert.equal(p.sha256,m.sha256);assert.equal(crypto.createHash('sha256').update(source,'utf8').digest('hex'),p.sha256);
 for(const preset of p.presets)assert.ok(source.includes(preset+':'));
});
test('each registered layer matches actual embedded preview geometry',()=>{
 const p=reg.previewSources[0],start=source.indexOf('const layers=')+13,end=source.indexOf('];',start)+1,layers=JSON.parse(source.slice(start,end));
 const ids=JSON.parse(source.match(/const garmentIds=(\[[^\]]+\]);/)[1]);assert.deepEqual(p.layers.map(l=>l.index),ids);
 for(const l of p.layers){const {name,src,x,y,w,h}=layers[l.index];assert.equal(l.name,name);assert.equal(l.src,src);assert.deepEqual(l.bounds,{x,y,w,h});assert.ok(l.proposedBones.length);}
});
