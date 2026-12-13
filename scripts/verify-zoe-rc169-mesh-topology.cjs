'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const runner=`
<script src="/Candidates/zoe-rig-mesh-topology-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc169';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 const response=await fetch('/Candidates/RC163_Walk_Review.json');if(!response.ok)throw Error('clip_missing');
 const clip=await response.json(),topology=ZoeRigMeshTopologyReview.create();
 window.rc169Topology=topology;window.rc169Enabled=false;
 const clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 for(let i=0;i<18;i++){const f=clone(clip.keyframes[1+i*8]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});f.motion.secondary.chest=(i%5-2)*.4;states.push(f);}
 for(let i=0;i<6;i++){const f=clone(clip.keyframes[80+i]);f.t=states.length*.016;f.pose.sl=i*3;f.pose.el=-i*2;states.push(f);}
 const work={...clip,keyframes:states},preview=uiEl('motionPreview'),pix=c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const initial=pix(c),base=[],fast=[];let exact=0,restored=0;
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 motionLoad(work);
 for(let i=0;i<states.length;i++){
  let expected,actual;
  for(const mode of i%2?[true,false]:[false,true]){
   window.rc169Enabled=mode;const at=performance.now();motionRender(states[i].t);const p=pix(preview);(mode?fast:base).push(performance.now()-at);if(mode)actual=p;else expected=p;
  }
  if(!equal(expected,actual))throw Error('mesh_raster_mismatch_'+i);exact++;
  if(equal(initial,pix(c)))restored++;
 }
 const stats=topology.status();if(restored!==24||stats.vertices<1)throw Error('validation_failed');
 report.textContent='RC169 PASS '+JSON.stringify({exact,restored,topology:stats,baseline:stat(base),optimized:stat(fast),baselineWalking:stat(base.slice(0,18)),optimizedWalking:stat(fast.slice(0,18)),activationAllowed:false});
 }catch(e){report.textContent='RC169 FAIL '+e.message;}
})()
</script>`;
const oldTriangle='function triangle(a,b,c){const A=dst(a),B=dst(b),C=dst(c),det=';
const newTriangle='function triangle(a,b,c,A=dst(a),B=dst(b),C=dst(c)){const det=';
const oldLoop='for(let j=0;j<n;j++)for(let i=0;i<n;i++){const a=src(i,j),b=src(i+1,j),c=src(i,j+1),d=src(i+1,j+1);triangle(a,b,d);triangle(a,d,c)}';
const newLoop='if(window.rc169Enabled&&window.rc169Topology){window.rc169Topology.evaluate(w,h,n,dst,triangle);}else '+oldLoop;
if(original.split(oldTriangle).length!==2||original.split(oldLoop).length!==2)throw Error('canonical_torso_changed');
const page=original.replace(oldTriangle,newTriangle).replace(oldLoop,newLoop).replace('</body>',runner+'</body>');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc169-'));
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
 await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/review'});
 for(let i=0;i<180;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc169')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC169 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC169 PASS')){console.log(msg);if(process.env.RC169_RESULT)fs.writeFileSync(process.env.RC169_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
