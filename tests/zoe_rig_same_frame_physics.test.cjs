const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function harness(source,{blocked=false,enabled=true,zero=false,fail=false}={}){
 const a=source.indexOf('let spinePhysicalHook=null;'),b=source.indexOf('function spineRefresh()',a);assert.ok(a>=0&&b>a);
 const frames=[],events=[],vals={sl:3};const spine={pelvis:zero?0:2,bend:zero?0:3,shoulder:zero?0:1,upper:{a:Math.cos(Math.PI/30),b:Math.sin(Math.PI/30)}};
 const core=()=>{events.push('draw');if(fail)throw Error('paint failed');return 17;};
 const get=new Function('core','uiEl','spineBlocked','spineRequested','spineChoose','vals','sceneStride','balance','spinePoint','anchors', 'let drawCore=core,spineFrame=null,spineReport=null;'+source.slice(a,b)+'\nreturn {draw:()=>drawCore(),hook:fn=>spinePhysicalHook=fn,frame:()=>spineFrame};');
 const api=get(core,id=>({checked:id==='spineOn'?enabled:false,textContent:''}),()=>blocked,()=>({p:2}),()=>({f:spine,pose:{sl:8},feet:{},error:0}),vals,{render:null},{mode:'idle'},()=>({}),{});
 api.hook(frame=>{events.push('physical');frames.push(frame);assert.equal(api.frame(),frame);});
 return {api,frames,events,vals,spine};
}
test('physical update receives exact chosen transform before paint',()=>{
 const h=harness(source);assert.equal(h.api.draw(),17);assert.equal(h.frames[0],h.spine);assert.equal(h.events.join(','),'physical,draw');assert.equal(h.api.frame(),null);assert.equal(h.vals.sl,3);
});
test('disabled, blocked and zero spine paths still sample once with no inherited transform',()=>{
 for(const opts of [{enabled:false},{blocked:true},{zero:true}]){const h=harness(source,opts);h.api.draw();assert.equal(h.frames.length,1);assert.equal(h.frames[0],null);assert.equal(h.events.join(','),'physical,draw');}
});
test('paint exception restores the spine and pose',()=>{
 const h=harness(source,{fail:true});assert.throws(()=>h.api.draw());assert.equal(h.api.frame(),null);assert.equal(h.vals.sl,3);
});
test('scene installs its scoped hook and restores it in finally',()=>{
 const a=source.indexOf('const scene960OldCore=drawCore;'),b=source.indexOf('const scene960OldEnable=',a);const block=source.slice(a,b);
 assert.ok(block.includes('priorHook=spinePhysicalHook'));assert.ok(block.includes('scene960UpperRoll(frame)'));assert.ok(block.includes('if(physicalApplied)return;'));assert.ok(block.includes('finally{'));assert.ok(block.includes('spinePhysicalHook=priorHook;'));
 new Function(block); 
});
