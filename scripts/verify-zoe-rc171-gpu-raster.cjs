'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const runner=`
<script src="/Candidates/zoe-rig-gpu-review-gate.js"></script>
<script src="/Candidates/zoe-rig-gpu-raster-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc171';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 const response=await fetch('/Candidates/RC163_Walk_Review.json');if(!response.ok)throw Error('clip_missing');
 const clip=await response.json(),gate=ZoeRigGPUReviewGate,review=ZoeRigGPURasterReview;
 const clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 for(let i=0;i<8;i++){const f=clone(clip.keyframes[1+i*18]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});f.motion.secondary.chest=(i%5-2)*.4;states.push(f);}
 const work={...clip,keyframes:states},preview=uiEl('motionPreview'),pix=c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 uiEl('gpu920On').checked=false;uiEl('mesh112On').checked=false;motionLoad(work);
 const mode=new URLSearchParams(location.search).get('mode')||'baseline',cfg=review.config(mode);
 window.rc171Config=cfg;
 const e=gpu920Init(),gl=e?.gl;if(!gl)throw Error('webgl_unavailable');
 const ext=gl.getExtension('WEBGL_debug_renderer_info'),renderer=ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'';
 const samples=gl.getParameter(gl.SAMPLES),actualAA=gl.getContextAttributes().antialias,highp=gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER,gl.HIGH_FLOAT).precision;
 const diffs=[],cpuControls=[],timings={cpu:[],gpu:[]};let restored=0;
 for(let i=0;i<states.length;i++){
  const f=states[i];let expected,actual;
  // bracket the GPU render with CPU output to expose unrelated state changes.
  uiEl('gpu920On').checked=false;let at=performance.now();motionRender(f.t);expected=pix(preview);timings.cpu.push(performance.now()-at);
  const prior=pix(c);uiEl('gpu920On').checked=true;at=performance.now();motionRender(f.t);actual=pix(preview);timings.gpu.push(performance.now()-at);
  if(gate.compare(prior,pix(c)).exact)restored++;
  uiEl('gpu920On').checked=false;motionRender(f.t);cpuControls.push(gate.compare(expected,pix(preview)));
  diffs.push(gate.compare(expected,actual));
 }
 const stats=ZoeGPU.status(),summary=review.summarize(diffs),controls=review.summarize(cpuControls);
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 // Isolated fallback check: compare immediate CPU before and after real loss.
 const f=states[0];uiEl('gpu920On').checked=false;motionRender(f.t);const before=pix(preview);
 const lose=gl.getExtension('WEBGL_lose_context');let contextLost=false;
 if(lose){lose.loseContext();await new Promise(r=>setTimeout(r,100));contextLost=gl.isContextLost();}
 uiEl('gpu920On').checked=true;motionRender(f.t);const fallback=pix(preview);
 uiEl('gpu920On').checked=false;motionRender(f.t);const after=pix(preview);
 report.textContent='RC171 PASS '+JSON.stringify({mode,cfg,renderer,actualAA,samples,highp,summary,controls,restored,stats,afterLoss:ZoeGPU.status(),contextLost,fallbackBefore:gate.compare(before,fallback),fallbackAfter:gate.compare(after,fallback),cpu:stat(timings.cpu),gpu:stat(timings.gpu),activationAllowed:false});
 }catch(e){report.textContent='RC171 FAIL '+e.message;}
})()
</script>`;
const aa='antialias:false,preserveDrawingBuffer:true';
const precision="precision mediump float; varying vec2 vUV;";
if(original.split(aa).length!==2||original.split(precision).length!==2)throw Error('canonical_gpu_source_changed');
const page=original.replace(aa,"antialias:window.rc171Config?.antialias??false,preserveDrawingBuffer:true").replace(precision,"precision '+(window.rc171Config?.precision||'mediump')+' float; varying vec2 vUV;").replace('</body>',runner+'</body>');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc171-'));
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
 await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/review?mode='+encodeURIComponent(process.env.RC171_MODE||'baseline')});
 for(let i=0;i<180;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc171')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC171 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC171 PASS')){console.log(msg);if(process.env.RC171_RESULT)fs.writeFileSync(process.env.RC171_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
