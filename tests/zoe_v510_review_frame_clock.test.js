const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const api=require('../zoeos_ui/web/zoe-review-frame-clock.js'),viseme=require('../zoeos_ui/web/zoe-viseme-candidate.js');
function checks(api,viseme){
 let n=0;const check=(v,m)=>{if(!v)throw Error(m);n++},g=api.createGate();
 const a=g.next(0,true);check(a===1,"first");check(g.next(100,true)===null,"one in flight");
 check(!g.acknowledge(2)&&g.acknowledge(a),"match ack");
 check(g.next(14,true)===null,"rate cap");const b=g.next(16,true);check(b===2,"fast interval");g.acknowledge(b);
 check(g.next(95,false)===null,"idle pacing");const c=g.next(96,false);check(c===3,"idle frame");
 check(!g.timedOut(2096)&&g.timedOut(2097),"timeout boundary");
 check(g.timedOut(95),"clock rollback pending");
 g.reset();const d=g.next(0,true);check(d===4&&!g.acknowledge(c),"reset rejects old ack");check(g.acknowledge(d),"new ack");
 check(g.next(NaN,true)===null&&g.next(0,1)===null,"invalid timing");
 const clip=viseme.validateClip({schema:'zoe-speech-visemes-v1',cues:[{start:0,end:.1,viseme:'A'},{start:.1,end:.125,viseme:'MBP'},{start:.125,end:.3,viseme:'O'}]});
 function sweep(period){
   let hits=0;
   // Sweep start phases over a full sampling interval, using actual cue sampler.
   for(let i=0;i<80;i++){const phase=i/80*period;let found=false;for(let t=phase;t<.3;t+=period){if(t>=.1&&t<.125&&viseme.sampleClip(clip,t).closed)found=true;}if(found)hits++;}
   return hits;
 }
 const old=sweep(.08),fast=sweep(1/60);check(fast===80&&old<fast,"short closure sampling");
 return {n,old,fast};
}
function receiverChecks(staged,main,viseme){
 const marker='<script id="zoeos-primary-receiver">',src=staged.slice(staged.indexOf(marker)+marker.length,staged.indexOf('</script>',staged.indexOf(marker)));
 let handle,t=100,queue=[],messages=[],n=0;const check=(v,m)=>{if(!v)throw Error(m);n++},parent={postMessage(x){messages.push(x)}},win={parent,addEventListener(k,f){handle=f}};
 const run=new Function("window","performance","setTimeout","validFace","validHair","validHeadRoll","validAxes","validLag","globalThis",`let registeredFaceState=null,registeredHairAngle=0,registeredHeadRoll=0,registeredAxes=[],registeredLag=[],registeredDepthEnabled=false,registeredExpressionState=[],registeredBrows=[],registeredViseme=null,registeredTimedSample=null;const imgs=Array.from({length:17},()=>({complete:true,naturalWidth:136})),vals={},draws=[];function draw(){draws.push({face:registeredFaceState?.slice()??null,timed:registeredTimedSample});}${src}\nreturn draws;`);
 const draws=run(win,{now:()=>t},fn=>queue.push(fn),main.validFace,main.validHair,main.validHeadRoll,()=>true,()=>true,{ZoeExpressionCandidate:{valid:()=>false,validBrows:()=>false},ZoeVisemeCandidate:viseme});queue.shift()();
 const token='a'.repeat(24),pose=Object.fromEntries(['sl','el','sr','er','hl','kl','hr','kr'].map(k=>[k,0])),send=(x,source=parent)=>handle({source,data:{channel:main.CHANNEL,version:1,token,...x}});
 send({type:'init'});check(messages.at(-1).type==='ready',"ready");
 const closed=viseme.sampleClip(viseme.validateClip({schema:'zoe-speech-visemes-v1',cues:[{start:0,end:1,viseme:'MBP'}]}),.5);
 const data={type:'pose',pose,face:[0,0,1,0,.8],timedSample:closed,headAxes:[0,0,0],hairLag:[0,0,0]};
 send({...data,sequence:1});check(messages.at(-1).rendered===true&&draws.at(-1).face[4]===0&&draws.at(-1).face[2]===1,"closed and blink independent");
 t=108;send({...data,sequence:2});check(messages.at(-1).rendered===false,"rate limited ack");
 const before=draws.length;t=116;send({...data,sequence:3},{});check(draws.length===before,"untrusted sender");
 send({...data,sequence:3});check(messages.at(-1).sequence===3&&messages.at(-1).rendered===true,"next frame");
 t=132;send({...data,sequence:2});check(draws.length===before+1,"replay rejected");
 return n;
}
test('frame pacing and short closure coverage',()=>assert.deepEqual(checks(api,viseme),{"n":13,"old":25,"fast":80}));
test('review receiver acknowledges only authenticated new frames',()=>{const get=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8'),mod=s=>new Function('const module={exports:{}};\n'+s+'\nreturn module.exports;')();const [p,a,c,e,d,f,h,v]=["zoeos_ui/web/zoe-v510-primary.js","zoeos_ui/web/zoe-head-axes-candidate.js","zoeos_ui/web/zoe-face-depth-composition.js","zoeos_ui/web/zoe-expression-candidate.js","zoeos_ui/web/zoe-head-depth-candidate.js","zoeos_ui/assets/zoe-registered-face.js","zoeos_ui/assets/zoe-v510-primary.html","zoeos_ui/web/zoe-viseme-candidate.js"].map(get),m=mod(p);const staged=api.attach(mod(v).attach(mod(e).attach(mod(c).attach(mod(a).attach(m.attachHeadRoll(m.attachRearHair(m.attachRegisteredFace(m.repairIKConnectors(m.repairDistalHierarchy(h)),f)))),d,c),e),v));assert.equal(receiverChecks(staged,m,viseme),6);});
