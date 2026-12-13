'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const marker='for(let y=53;y<=100;y++)for(let x=18;x<=117;x++)';
const begin=original.indexOf(marker),end=original.indexOf('deformMouth(q,src,dst,w,h);',begin);
if(begin<0||end<0)throw Error('canonical_eye_kernel_missing');
const eye=original.slice(begin,end);
const runner=`
<script src="/Candidates/zoe-rig-anatomical-cache-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc167';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 const response=await fetch('/Candidates/RC163_Walk_Review.json');if(!response.ok)throw Error('clip_missing');
 const clip=await response.json(),cache=ZoeRigAnatomicalCacheReview.create(),originalConnector=connectorTexture;
 let enabled=false,configuration='',bypasses=0,stableArms=new Set();
 const policy=new URLSearchParams(location.search).get('policy')||'stable-arms';
 function eligible(idx){
  return enabled&&(policy==='all-limbs'||stableArms.has(idx))&&motion910.rendering&&meshRefineOn()&&uiEl('limbWarp').checked&&
   uiEl('quality930').value!=='auto'&&!uiEl('gpu920On').checked&&!mesh112Enabled()&&
   !forearm127Ready()&&!footArtRender&&!!meshRefineSpecs[idx]&&imgs[idx]?.complete&&imgs[idx].naturalWidth;
 }
 connectorTexture=function(idx,origin,world,angle,canvas){
  if(!eligible(idx)){if(enabled)bypasses++;return originalConnector(idx,origin,world,angle,canvas);}
  const spec=meshRefineSpecs[idx],k=ZoeRigAnatomicalCacheReview.key({idx,origin,world,angle,anchors:[anchors[spec[0]],anchors[spec[1]],layers[idx].x,layers[idx].y,layers[idx].w,layers[idx].h],pose:[vals[spec[2]]||0,vals[spec[3]]||0],configuration,nonzero:Object.values(vals).some(v=>Math.abs(v)>1e-8)});
  const hit=cache.get(k),g=canvas.getContext('2d');
  if(hit){g.clearRect(0,0,700,1000);g.drawImage(hit,0,0);return true;}
  const ok=originalConnector(idx,origin,world,angle,canvas);
  if(ok){const snapshot=document.createElement('canvas');snapshot.width=700;snapshot.height=1000;snapshot.getContext('2d').drawImage(canvas,0,0);cache.put(k,snapshot,700*1000*4);}
  return ok;
 };
 const clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 // Moving legs with stationary arms; then arm and configuration changes.
 for(let i=0;i<18;i++){const f=clone(clip.keyframes[1+i*8]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});states.push(f);}
 for(let i=0;i<6;i++){const f=clone(clip.keyframes[80+i]);f.t=states.length*.016;f.pose.sl=i*3;f.pose.el=-i*2;states.push(f);}
 const work={...clip,keyframes:states};
 const preview=uiEl('motionPreview'),pix=canvas=>canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const initial=pix(c),expected=[],base=[],fast=[];
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 motionLoad(work);
 for(const f of states){const at=performance.now();motionRender(f.t);expected.push(pix(preview));base.push(performance.now()-at);}
 enabled=true;let exact=0,restored=0;
 for(let i=0;i<states.length;i++){
  // All mutable renderer controls that affect refined limb output, plus mode.
  configuration=JSON.stringify(['meshRefine','meshRefineStrength','limbWarp','limbSubdiv','quality930','motionCache','gpu920On','mesh112On'].map(id=>[id,uiEl(id).value,uiEl(id).checked]));
  const prev=states[i-1]?.pose,cur=states[i].pose;stableArms=new Set();
  if(prev){for(const [idx,keys] of [[3,['sr','er']],[4,['sl','el']],[5,['sr','er']],[6,['sl','el']]])if(keys.every(k=>prev[k]===cur[k]))stableArms.add(idx);}
  const at=performance.now();motionRender(states[i].t);const p=pix(preview);fast.push(performance.now()-at);
  if(!equal(expected[i],p))throw Error('connector_raster_mismatch_'+i);exact++;if(equal(initial,pix(c)))restored++;
 }
 const first=cache.status();if(exact!==24||restored!==24||first.hits<1)throw Error('validation_failed_'+JSON.stringify(first));
 // Change actual mesh strength, compare again against baseline with cache retained.
 uiEl('meshRefineStrength').value='35';configuration=JSON.stringify(['meshRefine','meshRefineStrength','limbWarp','limbSubdiv','quality930','motionCache','gpu920On','mesh112On'].map(id=>[id,uiEl(id).value,uiEl(id).checked]));
 enabled=false;motionRender(states[4].t);const changed=pix(preview);enabled=true;motionRender(states[4].t);
 if(!equal(changed,pix(preview)))throw Error('configuration_mismatch');
 report.textContent='RC167 PASS '+JSON.stringify({policy,exact,restored,configComparisons:1,cache:first,finalCache:cache.status(),bypasses,baselineWalking:stat(base.slice(0,18)),optimizedWalking:stat(fast.slice(0,18)),baselineArmChanges:stat(base.slice(18)),optimizedArmChanges:stat(fast.slice(18)),activationAllowed:false});
 }catch(e){report.textContent='RC167 FAIL '+e.message;}
})()
</script>`;
const page=original.replace('</body>',runner+'</body>');
if(page===original)throw Error('injection_failed');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc167-'));
let child,ws;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 child=cp.spawn(chrome,['--headless','--disable-gpu','--no-first-run','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
 let port;
 for(let i=0;i<100;i++){try{port=fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0];break;}catch{}await sleep(100);}
 if(!port)throw Error('debug_port_missing');
 const pages=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
 await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
 let id=0;const pending=new Map();
 ws.onmessage=e=>{const msg=JSON.parse(e.data);if(msg.id&&pending.has(msg.id)){const {r,j}=pending.get(msg.id);pending.delete(msg.id);if(msg.error)j(Error(JSON.stringify(msg.error)));else r(msg.result);}};
 const send=(method,params={})=>new Promise((r,j)=>{const n=++id;pending.set(n,{r,j});ws.send(JSON.stringify({id:n,method,params}));});
 await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/review?policy='+encodeURIComponent(process.env.RC167_POLICY||'stable-arms')});
 for(let i=0;i<180;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc167')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC167 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC167 PASS')){console.log(msg);if(process.env.RC167_RESULT)fs.writeFileSync(process.env.RC167_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
