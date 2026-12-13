'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const runner=`
<script src="/Candidates/zoe-rig-gpu-review-gate.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc170';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 const response=await fetch('/Candidates/RC163_Walk_Review.json');if(!response.ok)throw Error('clip_missing');
 const clip=await response.json(),gate=ZoeRigGPUReviewGate;
 const clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 for(let i=0;i<12;i++){const f=clone(clip.keyframes[1+i*12]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});f.motion.secondary.chest=(i%5-2)*.4;states.push(f);}
 for(let i=0;i<4;i++){const f=clone(clip.keyframes[80+i]);f.t=states.length*.016;f.pose.sl=i*3;f.pose.el=-i*2;states.push(f);}
 const work={...clip,keyframes:states},preview=uiEl('motionPreview'),pix=c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 uiEl('gpu920On').checked=false;uiEl('mesh112On').checked=false;
 const initial=pix(c),base=[],fast=[];let exact=0,restored=0,changed=0,total=0,maxDelta=0,channels=0,sum=0;
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 const engine=gpu920Init(),gl=engine?.gl,ext=gl?.getExtension('WEBGL_debug_renderer_info');
 const renderer=ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'',vendor=ext?gl.getParameter(ext.UNMASKED_VENDOR_WEBGL):'';
 motionLoad(work);
 const cpuControl={previewExact:0,canvasExact:0,canvasMaxDelta:0,previewMaxDelta:0};
 for(let i=0;i<4;i++){
  uiEl('gpu920On').checked=false;
  const prior=pix(c);motionRender(states[i].t);const p=pix(preview),after=pix(c);
  const a=gate.compare(prior,after);if(a.exact)cpuControl.canvasExact++;cpuControl.canvasMaxDelta=Math.max(cpuControl.canvasMaxDelta,a.maxDelta);
  motionRender(states[i].t);const b=gate.compare(p,pix(preview));if(b.exact)cpuControl.previewExact++;cpuControl.previewMaxDelta=Math.max(cpuControl.previewMaxDelta,b.maxDelta);
 }
 let cpuRestore=0,gpuRestore=0,cpuRestoreMax=0,gpuRestoreMax=0;
 for(let i=0;i<states.length;i++){
  let expected,actual;
  for(const mode of i%2?[true,false]:[false,true]){
   uiEl('gpu920On').checked=mode;const prior=pix(c);const at=performance.now();motionRender(states[i].t);const p=pix(preview);(mode?fast:base).push(performance.now()-at);if(mode)actual=p;else expected=p;
   const q=gate.compare(prior,pix(c));if(mode){if(q.exact)gpuRestore++;gpuRestoreMax=Math.max(gpuRestoreMax,q.maxDelta);}else{if(q.exact)cpuRestore++;cpuRestoreMax=Math.max(cpuRestoreMax,q.maxDelta);}
  }
  const q=gate.compare(expected,actual);if(q.exact)exact++;changed+=q.changed;total+=q.pixels;maxDelta=Math.max(maxDelta,q.maxDelta);channels+=q.channels;sum+=q.sum;
  if(gate.compare(initial,pix(c)).exact)restored++;
 }
 const status=ZoeGPU.status();
 // Real context-loss extension if available; otherwise report unavailable.
 uiEl('gpu920On').checked=false;motionRender(states[4].t);const expected=pix(preview);
 const lose=gl?.getExtension('WEBGL_lose_context');let contextLost=false;
 if(lose){lose.loseContext();await new Promise(r=>setTimeout(r,100));contextLost=gl.isContextLost();}
 uiEl('gpu920On').checked=true;motionRender(states[4].t);const fallbackDiff=gate.compare(expected,pix(preview)),fallbackExact=fallbackDiff.exact;
 const beforeCPU=pix(preview);uiEl('gpu920On').checked=false;motionRender(states[4].t);const fallbackAgainstPostLossCPU=gate.compare(beforeCPU,pix(preview));
 const verdict=gate.assess({renderer,frames:states.length,exact,restored,batches:status.batches,fallbackExact,contextLost});
 report.textContent='RC170 PASS '+JSON.stringify({renderer,vendor,frames:states.length,exact,restored,changed,total,maxDelta,channels,sum,status,afterLoss:ZoeGPU.status(),contextLost,fallbackExact,fallbackDiff,fallbackAgainstPostLossCPU,cpuControl,cpuRestore,gpuRestore,cpuRestoreMax,gpuRestoreMax,baseline:stat(base),gpu:stat(fast),verdict});
 }catch(e){report.textContent='RC170 FAIL '+e.message;}
})()
</script>`;
const page=original.replace('</body>',runner+'</body>');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc170-'));
let child,ws;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 child=cp.spawn(chrome,['--headless','--no-first-run','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
 let port;
 for(let i=0;i<100;i++){try{port=fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0];break;}catch{}await sleep(100);}
 if(!port)throw Error('debug_port_missing');
 const pages=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
 await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
 let id=0;const pending=new Map();
 ws.onmessage=e=>{const msg=JSON.parse(e.data);if(msg.id&&pending.has(msg.id)){const {r,j}=pending.get(msg.id);pending.delete(msg.id);if(msg.error)j(Error(JSON.stringify(msg.error)));else r(msg.result);}};
 const send=(method,params={})=>new Promise((r,j)=>{const n=++id;pending.set(n,{r,j});ws.send(JSON.stringify({id:n,method,params}));});
 await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/review'});
 for(let i=0;i<180;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc170')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC170 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC170 PASS')){console.log(msg);if(process.env.RC170_RESULT)fs.writeFileSync(process.env.RC170_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
