const test = require('node:test');
const assert = require('node:assert/strict');
const {create,movementTarget,createSurfaceController,protectedRegions,createGeometryMirror,fitRegions,overlayFrame,createFrameReader} = require('../macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-host-link.js');
function harness() {
  let state={active:false,session:0,lastSequence:-1}, sent=[], contexts=[], stops=0;
  const engine={status:()=>({...state}),start(){state={active:true,session:state.session+1,lastSequence:-1};return this.status();},
    stop(){stops++;state.active=false;state.voice=false;},dispatch(e){assert.equal(e.session,state.session);assert.equal(e.sequence,state.lastSequence+1);state.lastSequence=e.sequence;if(e.type==='voiceStart')state.voice=true;if(e.type==='voiceStop')state.voice=false;sent.push(e);}};
  const focus=[];
  return {engine,state:()=>state,sent,contexts,focus,stops:()=>stops,link:create(engine,{setContext:c=>contexts.push(c),focus:p=>focus.push(p)})};
}
const packet={ready:true,context:'listening',mood:'curious',gesture:'wave'};
test('mirrors bounded activity and deduplicates repeated samples',()=>{
  const h=harness();h.link.begin();assert.equal(h.link.apply(packet),true);h.link.apply(packet);
  assert.deepEqual(h.contexts,['listening']);assert.deepEqual(h.sent.map(e=>e.type),['emotion','gesture']);
  h.link.apply({...packet,context:'speaking',mood:'excited',gesture:'point'});
  assert.deepEqual(h.contexts,['listening','speaking']);assert.equal(h.sent.at(-1).kind,'point');
});
test('never takes over manually started engine',()=>{
  const h=harness();h.engine.start();assert.equal(h.link.apply(packet),false);h.link.stop();assert.equal(h.stops(),0);
});
test('manual stop blocks reacquisition until explicit relink',()=>{
  const h=harness();h.link.apply(packet);h.engine.stop();assert.equal(h.link.apply(packet),false);assert.equal(h.link.apply(packet),false);
  h.link.begin();assert.equal(h.link.apply(packet),true);
});
test('pause and reduced motion stop only owned session',()=>{
  const h=harness();h.link.apply(packet);h.link.apply({...packet,reducedMotion:true});assert.equal(h.stops(),1);
  h.link.apply({...packet,paused:true});assert.equal(h.stops(),1);
});
test('unknown values are not passed as engine commands',()=>{
  const h=harness();assert.equal(h.link.apply({...packet,context:'unknown'}),false);
  h.link.apply({...packet,mood:'unknown',gesture:'unknown'});assert.equal(h.sent.length,1);assert.equal(h.sent[0].name,'neutral');
});

test('viewer attention refreshes bounded scene gaze and releases on exit',()=>{
  const h=harness();h.link.apply({...packet,faceViewer:true});h.link.apply({...packet,faceViewer:true});
  assert.equal(h.sent.filter(e=>e.type==='focus').length,2);
  assert.deepEqual(h.sent.at(-1),{version:1,session:1,sequence:3,type:'focus',x:350,y:180,duration:.9});
  h.link.apply(packet);assert.deepEqual(h.focus,[null]);
});
test('speech without genuine timing does not invent mouth frames',()=>{
  const h=harness();h.link.apply({...packet,context:'speaking',viseme:'A'});
  assert.equal(h.sent.some(e=>e.type.startsWith('voice')),false);
});
test('timed visemes start, update and stop an owned stream',()=>{
  const h=harness();const speech={...packet,context:'speaking',visemeSource:'timed-cues',viseme:'A'};
  h.link.apply(speech);h.link.apply({...speech,viseme:'MBP'});h.link.apply(packet);
  assert.deepEqual(h.sent.filter(e=>e.type.startsWith('voice')).map(e=>e.type),['voiceStart','voiceFrame','voiceFrame','voiceStop']);
});
test('invalid shape does not start a stream',()=>{
  const h=harness();h.link.apply({...packet,context:'speaking',visemeSource:'timed-cues',viseme:'invalid'});
  assert.equal(h.sent.some(e=>e.type==='voiceStart'),false);
});

test('room targets map into bounded rig coordinates and reject invalid inputs',()=>{
  assert.deepEqual(movementTarget({status:'traveling',id:2,gait:'run',target:{x:0,depth:1}}),{id:2,gait:'run',x:85,y:330});
  assert.equal(movementTarget({status:'traveling',id:2,gait:'jump',target:{x:.5,depth:.5}}),null);
  assert.equal(movementTarget({status:'traveling',id:2,gait:'walk',target:{x:2,depth:.5}}),null);
});
function travelHarness() {
  let state={active:false,session:0,lastSequence:-1,scene:{moving:false}},sent=[],restored=[],safe=true,accept=true;
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status();},stop(){state.active=false;state.scene={moving:false};},
    dispatch(e){state.lastSequence=e.sequence;sent.push(e);
      if(e.type==='move'){if(accept)state.scene={moving:true,path:[{x:e.x,y:e.y}]};return {result:accept};}
      if(e.type==='stopMovement')state.scene={moving:false};return {result:true};}};
  const link=create(engine,{setContext(){},focus(){}},{safe:()=>safe,prepare:()=> 'walk',restore:c=>restored.push(c)});
  return {link,sent,restored,state,setSafe:v=>safe=v,setAccept:v=>accept=v};
}
const journey={...packet,context:'idle',gesture:'idle',motion:{status:'traveling',id:1,gait:'skip',target:{x:.5,depth:.5}}};
test('one source journey triggers one target route, then stops on arrival',()=>{
  const h=travelHarness();h.link.apply(journey);h.link.apply(journey);
  assert.equal(h.sent.filter(e=>e.type==='move').length,1);
  h.link.apply({...journey,motion:null});
  assert.equal(h.sent.filter(e=>e.type==='stopMovement').length,1);
  assert.deepEqual(h.restored,[{before:'walk',applied:'skip'}]);
});
test('invalid knee or contact gate prevents movement and cancels an owned route',()=>{
  const h=travelHarness();h.setSafe(false);h.link.apply(journey);
  assert.equal(h.sent.some(e=>e.type==='move'),false);
  h.setSafe(true);h.link.apply(journey);h.setSafe(false);h.link.apply(journey);
  assert.equal(h.sent.filter(e=>e.type==='stopMovement').length,1);
});
test('rejected routes are not retried on every poll',()=>{
  const h=travelHarness();h.setAccept(false);h.link.apply(journey);h.link.apply(journey);
  assert.equal(h.sent.filter(e=>e.type==='move').length,1);
  assert.equal(h.restored.length,1);
});
test('manual route replacement is not stopped by host arrival',()=>{
  const h=travelHarness();h.link.apply(journey);h.state.scene={moving:true,path:[{x:150,y:500}]};
  h.link.apply({...journey,motion:null});assert.equal(h.sent.some(e=>e.type==='stopMovement'),false);
});

function surfaceHarness(){
  const calls=[],s={surface:null,seat:0},e={enabled:true,moving:false,paused:false},w={walking:false},d={busy:false},k={L:{valid:true},R:{valid:true}};
  let active=false,ik=true,contact=false;
  const command=createSurfaceController({engine:{status:()=>({active})},surface:{status:()=>s,mount:(p,a)=>(calls.push([a,p]),true),posture:a=>(calls.push([a]),true),dismount:()=>(calls.push(['dismount']),true)},
    environment:{status:()=>e},walking:{status:()=>w},dynamics:{status:()=>d,settleStop:()=>(calls.push(['settle']),true)},whole:{status:()=>({action:contact})},knees:{status:()=>k},footIK:()=>ik});
  return {command,calls,s,e,w,d,k,setActive:v=>active=v,setIK:v=>ik=v,setContact:v=>contact=v};
}
test('manual surface actions require an explicit valid panel and settled scene',()=>{
  const h=surfaceHarness();assert.equal(h.command('climb','invalid').accepted,false);h.e.moving=true;
  assert.equal(h.command('climb','text').accepted,false);h.e.moving=false;
  assert.equal(h.command('climb','text').accepted,true);assert.deepEqual(h.calls,[['climb','text']]);
});
test('seat and stand require a perch; transfers require standing',()=>{
  const h=surfaceHarness();assert.equal(h.command('sit').accepted,false);h.s.surface='text';assert.equal(h.command('sit').accepted,true);
  h.s.seat=1;assert.equal(h.command('jump','button').accepted,false);assert.equal(h.command('dismount').accepted,false);
  assert.equal(h.command('stand').accepted,true);h.s.seat=0;assert.equal(h.command('jump','button').accepted,true);
  assert.equal(h.command('dismount').accepted,true);
});
test('no surface action with active unified engine, bad knees, disabled IK or contact',()=>{
  const h=surfaceHarness();h.setActive(true);assert.equal(h.command('climb','text').accepted,false);h.setActive(false);
  h.k.L.valid=false;assert.equal(h.command('jump','button').accepted,false);h.k.L.valid=true;
  h.setIK(false);assert.equal(h.command('climb','text').accepted,false);h.setIK(true);h.setContact(true);
  assert.equal(h.command('climb','text').accepted,false);assert.deepEqual(h.calls,[]);
});
test('settled stop is delegated only during elevated walking',()=>{
  const h=surfaceHarness();assert.equal(h.command('settle').accepted,false);h.w.walking=true;h.d.busy=true;
  assert.equal(h.command('settle').accepted,true);assert.deepEqual(h.calls,[['settle']]);
});

test('protected geometry is clamped outward to scene pixels and sorted',()=>{
  const r=protectedRegions([{id:'z',x:.1,y:.1,w:.2,h:.2},{id:'a',x:0,y:0,w:1,h:1}]);
  assert.equal(r[0].id,'a');assert.deepEqual(r[0].bounds,{x:0,y:0,w:700,h:600});
  assert.equal(r[1].policy,'protect');assert.equal(r[1].bounds.x,70);
});
test('invalid or duplicate rectangles fail closed',()=>{
  const r={id:'x',x:0,y:0,w:.5,h:.5};
  assert.equal(protectedRegions([r,r]),null);
  assert.equal(protectedRegions([{...r,w:2}]),null);
  assert.equal(protectedRegions([{...r,id:'invalid id'}]),null);
  assert.equal(protectedRegions(null),null);
});
function geometryHarness(){
  const s={session:1,revision:-1,mode:'off'},n={enabled:false},packets=[];
  const overlay={status:()=>({...s}),apply:p=>{packets.push(p);s.revision=p.revision;return {...s}},setMode:m=>{s.mode=m}};
  const navigation={status:()=>({...n}),setEnabled:v=>{n.enabled=v}};
  return {s,n,packets,geometry:createGeometryMirror(overlay,navigation)};
}
test('geometry packets revise only on changes and enable preview planner once',()=>{
  const h=geometryHarness(), r=[{id:'chat',x:0,y:.8,w:1,h:.2}];
  assert.equal(h.geometry.apply(1,r),true);assert.equal(h.s.mode,'preview');assert.equal(h.n.enabled,true);
  assert.equal(h.geometry.apply(1,r),true);assert.equal(h.packets.length,1);
  assert.equal(h.geometry.apply(1,[{...r[0],y:.7}]),true);assert.equal(h.packets[1].revision,1);
});
test('manual overlay edits or existing navigator ownership are not overridden',()=>{
  const h=geometryHarness();h.n.enabled=true;assert.equal(h.geometry.apply(1,[]),false);
  h.n.enabled=false;assert.equal(h.geometry.apply(1,[]),true);
  h.s.revision++;assert.equal(h.geometry.apply(1,[]),false);
});
test('geometry mode does not issue source walking commands and rejects mode changes',()=>{
  let state={active:false,session:0,lastSequence:-1,scene:{moving:false}},moves=0;
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status()},stop(){state.active=false},dispatch(e){state.lastSequence=e.sequence;if(e.type==='move')moves++;return {result:true}}};
  const link=create(engine,{setContext(){},focus(){}},{safe:()=>true,prepare:()=> 'walk',restore(){}},{apply:()=>true,reset(){}});
  assert.equal(link.apply({...journey,geometryMode:true,regions:[]}),true);assert.equal(moves,0);
  assert.equal(link.apply(journey),false);assert.equal(state.active,false);
});

test('aspect-fit mapping respects wide and tall letterbox margins',()=>{
  assert.deepEqual(fitRegions([{id:'outside',x:0,y:0,w:.1,h:1}],{width:1400,height:600}),[]);
  assert.deepEqual(fitRegions([{id:'canvas',x:.25,y:0,w:.5,h:1}],{width:1400,height:600}),[{id:'canvas',x:0,y:0,w:1,h:1}]);
  assert.deepEqual(fitRegions([{id:'outside',x:0,y:0,w:1,h:.1}],{width:700,height:1200}),[]);
  assert.equal(fitRegions([],{width:0,height:600}),null);
});
test('overlay composite preserves layer order and returns no blank frame',()=>{
  const calls=[],a={width:700,height:600},b={width:700,height:600};
  let alpha=0;const c={getContext:()=>({clearRect(){},drawImage:x=>calls.push(x),getImageData:()=>({data:[0,0,0,alpha]})}),toDataURL:()=> 'data:image/png;base64,YQ=='};
  assert.equal(overlayFrame(a,b,c),null);alpha=255;
  assert.equal(overlayFrame(a,b,c),'YQ==');assert.deepEqual(calls,[a,b,a,b]);
  assert.equal(overlayFrame({...a,width:699},b,c),null);
});
test('overlay mode applies fit mapping before geometry update',()=>{
  let state={active:false,session:0,lastSequence:-1},received=null;
  const engine={status:()=>({...state}),start(){state.active=true;state.session++;return this.status()},stop(){state.active=false},dispatch(e){state.lastSequence=e.sequence;return {result:true}}};
  const link=create(engine,{setContext(){},focus(){}},null,{apply:(id,regions)=>(received=regions,true),reset(){}});
  assert.equal(link.apply({...packet,overlayMode:true,geometryMode:true,viewport:{width:1400,height:600},regions:[{id:'edge',x:0,y:0,w:.1,h:1}]}),true);
  assert.deepEqual(received,[]);
});

test('canonical ZoeRig package retains original artwork and host adapter', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const crypto = require('node:crypto');
  const root = path.resolve(__dirname, '../macOS/ZoeOS/ZoeOS/ZoeRig');
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'manifest.json'), 'utf8'));
  assert.equal(manifest.schemaVersion, 1);
  assert.equal(manifest.releaseStatus, 'development');
  assert.deepEqual(manifest.assets.map(a => a.path).sort(), ['Candidates/ZoeStyles_Review.html', 'Candidates/Zoe_Rig_Combined_Surface_Candidate.html', 'Candidates/Zoe_Rig_v13.42_Consolidated.html', 'Candidates/Zoe_Rig_v13.4_UpperBody.html', 'Zoe_Rig_v12.93.html', 'zoe-rig-character-state.js', 'zoe-rig-host-link.js']);
  for (const asset of manifest.assets) {
    const bytes = fs.readFileSync(path.join(root, asset.path));
    assert.ok(bytes.length > 0);
    if (asset.sha256) assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), asset.sha256);
  }
  assert.equal(manifest.voice.timedCueProducer, 'unverified');
});

test('frame reader skips duplicate or regressing engine clocks without PNG encoding',()=>{
  let state={active:true,session:1,animation:{time:0}},encodes=0;
  const read=createFrameReader(()=>state,()=>{encodes++;return 'png'});
  assert.deepEqual(read(),{status:'frame',png:'png',session:1,clock:0});
  assert.deepEqual(read(),{status:'unchanged'});
  state.animation.time=.1;assert.equal(read().status,'frame');
  state.animation.time=.05;assert.equal(read().status,'unchanged');assert.equal(encodes,2);
});
test('new engine session resets the frame clock; unavailable or blank frames are not healthy',()=>{
  let state={active:true,session:1,animation:{time:4}},png='png';
  const read=createFrameReader(()=>state,()=>png);
  assert.equal(read().status,'frame');state.session=2;state.animation.time=0;
  assert.equal(read().status,'frame');state.active=false;assert.equal(read().status,'unavailable');
  state.active=true;state.animation.time=.2;png=null;assert.equal(read().status,'blank');
  state.animation.time=NaN;assert.equal(read().status,'unavailable');
});
test('overlay canvas dimensions are reused rather than reallocating on each frame',()=>{
  let writes=0;const c={get width(){return 700},set width(v){writes++},get height(){return 600},set height(v){writes++},
    getContext:()=>({clearRect(){},drawImage(){},getImageData:()=>({data:[0,0,0,255]})}),toDataURL:()=> 'data:image/png;base64,YQ=='};
  const layer={width:700,height:600};
  assert.equal(overlayFrame(layer,layer,c),'YQ==');assert.equal(overlayFrame(layer,layer,c),'YQ==');assert.equal(writes,0);
});

const {snapshot:characterSnapshot,reviewGate}=require('../macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-character-state.js');
function characterFixture(){
  return {ZoeCharacterEngine:{status:()=>({version:'13.47.00',session:2,active:true,animation:{time:2},memory:{private:'never export'}})},
    ZoeKneeAnatomy:{status:()=>({L:{valid:true,turn:-10},R:{valid:true,turn:-20}})},
    ZoeLegGeometry:{status:()=>({legs:{L:{rigidAttachmentError:.01,clamped:false},R:{rigidAttachmentError:.02,clamped:false}}})},
    ZoeHandOrientation:{status:()=>({})},ZoeLiveAlignment:{status:()=>({active:true,ready:true})},
    ZoeSecondaryMotion:{status:()=>({enabled:true})},ZoeStyles:{status:()=>({hair:'original',makeup:'original',haircut:'lilac_layered_waves'})},
    ZoeUpperPerformance:{status:()=>({playing:false})},ZoeCharacterDynamics:{status:()=>({owner:'ground-rest'})},
    document:{getElementById:()=>({checked:true})}};
}
test('unified review snapshot is bounded and never includes memory records',()=>{
  const s=characterSnapshot(characterFixture());
  assert.equal(s.rigVersion,'13.47.00');assert.equal(s.clock,2);
  assert.equal(s.style.haircut,'lilac_layered_waves');assert.equal(JSON.stringify(s).includes('never export'),false);
  assert.equal(reviewGate(s).status,'diagnostics-present');assert.equal(reviewGate(s).promotionReady,false);
});
test('missing interfaces and invalid knee diagnostics block review readiness',()=>{
  const a=characterFixture();delete a.ZoeStyles;a.ZoeKneeAnatomy.status=()=>({L:{valid:false,turn:10}});
  const s=characterSnapshot(a);assert.equal(s.knees.R.valid,null);assert.equal(s.capabilities.styles,false);
  assert.equal(reviewGate(s).status,'blocked');
});
test('upper-body preview cannot compete with the unified engine',()=>{
  const a=characterFixture();a.ZoeUpperPerformance.status=()=>({playing:true});
  assert.equal(characterSnapshot(a).conflict,true);assert.equal(reviewGate(characterSnapshot(a)).status,'blocked');
});
test('failed provider is reported without copying exception or private payload',()=>{
  const a=characterFixture();a.ZoeStyles.status=()=>{throw Error('private secret')};
  const s=characterSnapshot(a);assert.deepEqual(s.errors,['styles']);assert.equal(JSON.stringify(s).includes('private secret'),false);
});
test('missing IK and inactive alignment block diagnostics readiness',()=>{
  const a=characterFixture();a.document.getElementById=()=>({checked:false});a.ZoeLiveAlignment.status=()=>({ready:true,active:false});
  assert.equal(reviewGate(characterSnapshot(a)).status,'blocked');
});

test('frame reader retries blank and failed encodes at the same clock without publishing stale pixels',()=>{
  let state={active:true,session:1,animation:{time:0}},mode='blank',encodes=0;
  const read=createFrameReader(()=>state,()=>{encodes++;if(mode==='error')throw Error('private encoder failure');return mode==='blank'?null:'png';});
  assert.equal(read().status,'blank');mode='error';assert.deepEqual(read(),{status:'unavailable'});
  mode='ready';assert.deepEqual(read(),{status:'frame',png:'png',session:1,clock:0});
  assert.equal(read().status,'unchanged');assert.equal(encodes,3);
});
test('frame reader refuses pixels when ownership or clock changes during encoding',()=>{
  let state={active:true,session:1,animation:{time:0}},change=null;
  const read=createFrameReader(()=>state,()=>{if(change){const fn=change;change=null;fn();}return 'png';});
  change=()=>{state.session=2;state.animation.time=0;};
  assert.deepEqual(read(),{status:'unavailable'});
  assert.deepEqual(read(),{status:'frame',png:'png',session:2,clock:0});
  state.animation.time=.1;change=()=>{state.animation.time=.2;};
  assert.deepEqual(read(),{status:'unavailable'});
  state.animation.time=.15;assert.equal(read().status,'unchanged');
  state.animation.time=.2;assert.deepEqual(read(),{status:'frame',png:'png',session:2,clock:.2});
});
test('frame reader rejects regressing sessions and clocks after blank observations',()=>{
  let state={active:true,session:4,animation:{time:3}},png=null,encodes=0;
  const read=createFrameReader(()=>state,()=>{encodes++;return png;});
  assert.equal(read().status,'blank');png='png';state.animation.time=2;
  assert.equal(read().status,'unchanged');state.session=3;assert.equal(read().status,'unchanged');
  assert.equal(encodes,1);state.session=4;state.animation.time=3;
  assert.equal(read().status,'frame');state.session=5;state.animation.time=0;
  assert.deepEqual(read(),{status:'frame',png:'png',session:5,clock:0});
});
test('frame reader rejects stopped owners, invalid sessions and failed status providers',()=>{
  let state={active:true,session:1,animation:{time:1}},fail=false,stop=false;
  const read=createFrameReader(()=>{if(fail)throw Error('private state');return state;},()=>{if(stop)state.active=false;return 'png';});
  fail=true;assert.deepEqual(read(),{status:'unavailable'});fail=false;
  state.session=-1;assert.equal(read().status,'unavailable');state.session=1;stop=true;
  assert.deepEqual(read(),{status:'unavailable'});state.active=true;stop=false;
  assert.equal(read().status,'frame');
});
