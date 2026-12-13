'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const runner=`
<script>
window.rc172Ready=Promise.all(imgs.map(im=>im.decode())).then(()=>{
 const mode=new URLSearchParams(location.search).get('backend');
 if(!['cpu','gpu'].includes(mode))throw Error('invalid_backend');
 uiEl('mesh112On').checked=false;uiEl('gpu920On').checked=mode==='gpu';
 const e=mode==='gpu'?gpu920Init():null;
 if(mode==='gpu'&&!e)throw Error('gpu_unavailable');
 const ext=e?.gl.getExtension('WEBGL_debug_renderer_info');
 const renderer=ext?e.gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'';
 const pix=c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 return Object.freeze({load(clip){if(!motionLoad(clip))throw Error('load_failed');},
 render(t){if(uiEl('gpu920On').checked!==(mode==='gpu'))throw Error('backend_changed');
 const before=pix(c),pose=JSON.stringify(vals),hands=JSON.stringify(captureHandState());
 const at=performance.now();if(!motionRender(t))throw Error('render_failed');
 const pixels=pix(uiEl('motionPreview')),elapsed=performance.now()-at,after=pix(c);
 return {backend:mode,pixels,elapsed,restored:before.every((v,i)=>v===after[i]),poseRestored:pose===JSON.stringify(vals)&&hands===JSON.stringify(captureHandState())};},
 status:()=>({renderer,gpu:ZoeGPU.status()})});
});
</script>`;
const policy=process.env.RC172_POLICY||'default';
if(!['default','readback'].includes(policy))throw Error('invalid_policy');
const hint="<script>if(new URLSearchParams(location.search).get('backend')==='cpu'){const old=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,opts){return old.call(this,type,type==='2d'?{...opts,willReadFrequently:true}:opts);};}</script>";
const source=policy==='readback'?original.replace('<head>','<head>'+hint):original;
if(policy==='readback'&&source===original)throw Error('hint_not_inserted');
const page=source.replace('</body>',runner+'</body>');
const harness=`<!doctype html><meta charset="utf-8"><pre id="rc172">Loading</pre>
<script src="/Candidates/zoe-rig-gpu-review-gate.js"></script>
<script src="/Candidates/zoe-rig-gpu-raster-review.js"></script>
<script src="/Candidates/zoe-rig-render-isolation-review.js"></script>
<script>
(async()=>{
 const report=document.getElementById('rc172'),gate=ZoeRigGPUReviewGate,summary=ZoeRigGPURasterReview.summarize;
 const realms=[];
 try{
 const clip=await(await fetch('/Candidates/RC163_Walk_Review.json')).json(),clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 for(let i=0;i<8;i++){const f=clone(clip.keyframes[1+i*18]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});f.motion.secondary.chest=(i%5-2)*.4;states.push(f);}
 const work={...clip,keyframes:states};
 async function open(backend,label){
  const frame=document.createElement('iframe');frame.style='position:absolute;left:-12000px;width:1100px;height:900px';
  const loaded=new Promise((r,j)=>{frame.onload=r;frame.onerror=j;});
  frame.src='/rig?backend='+backend+'&label='+label;document.body.append(frame);await loaded;
  const api=await frame.contentWindow.rc172Ready;api.load(work);
  const controller=ZoeRigRenderIsolationReview.create(backend,{render:t=>api.render(t),dispose:()=>frame.remove()});
  realms.push(controller);return {controller,api};
 }
 const A=await open('cpu','A'),B=await open('cpu','B'),G=await open('gpu','G');
 const reference=[],cpuDiff=[],repeat=[],gpuDiff=[],gpuRepeat=[];
 let restored=0,poseRestored=0,renders=0;
 function draw(realm,t){const r=realm.controller.render(t);renders++;if(r.restored)restored++;if(r.poseRestored)poseRestored++;return r.pixels;}
 for(const f of states)reference.push(draw(A,f.t));
 // CPU B traverses reverse order; GPU never shares CPU surfaces or editor state.
 for(let i=states.length-1;i>=0;i--)cpuDiff.push(gate.compare(reference[i],draw(B,states[i].t)));
 const gpuFrames=states.map((f,i)=>{const p=draw(G,f.t);gpuDiff.push(gate.compare(reference[i],p));return p;});
 for(let i=states.length-1;i>=0;i--)gpuRepeat.push(gate.compare(gpuFrames[i],draw(G,states[i].t)));
 for(let i=states.length-1;i>=0;i--)repeat.push(gate.compare(reference[i],draw(A,states[i].t)));
 const status=G.api.status();
 report.textContent='RC172 PASS '+JSON.stringify({frames:states.length,renders,restored,poseRestored,cpuIndependent:summary(cpuDiff),cpuRepeat:summary(repeat),gpuAgainstCPU:summary(gpuDiff),gpuRepeat:summary(gpuRepeat),status,activationAllowed:false});
 }catch(e){report.textContent='RC172 FAIL '+e.message;}finally{for(const r of realms)r.dispose();}
})()
</script>`;
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/rig'){res.setHeader('Content-Type','text/html');return res.end(page);}if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(harness);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc172-'));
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
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc172')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC172 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC172 PASS')){console.log(msg);if(process.env.RC172_RESULT)fs.writeFileSync(process.env.RC172_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
