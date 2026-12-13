'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const marker='for(let y=53;y<=100;y++)for(let x=18;x<=117;x++)';
const begin=original.indexOf(marker),end=original.indexOf('deformMouth(q,src,dst,w,h);',begin);
if(begin<0||end<0)throw Error('canonical_eye_kernel_missing');
const eye=original.slice(begin,end);
const runner=`
<script src="/Candidates/zoe-rig-face-regions-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc165';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 document.getElementById('face920Cache').checked=false;
 const texture=imgs[1],c2=document.createElement('canvas');c2.width=texture.naturalWidth;c2.height=texture.naturalHeight;
 const cx=c2.getContext('2d',{willReadFrequently:true});cx.drawImage(texture,0,0);
 const w=c2.width,h=c2.height,src=cx.getImageData(0,0,w,h).data;
 const opt=ZoeRigFaceRegionsReview.create({source:src,width:w,height:h,mouthKeys,eyeKernel:function(q,src,dst,w,h){${eye}},mouthKernel:deformMouth});
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const states=[];
 for(const blink of [0,.25,.65,1])for(let i=0;i<24;i++){
 const f=neutralFaceState();Object.assign(f,{lb:blink,rb:blink,lx:1.25,rx:-.75,ly:.5,ry:-.25,jaw:(i%12+1)/13,round:(i%7)/7,spread:(i%5)/5,cheek:(i%3)/3,lCorner:(i%5-2)/3,teeth:(i%4)/4,tongue:(i%6)/6});
 states.push(f);
 }
 // Exact canonical pixel output, including fully closed eyelashes.
 let checks=0,closed=0;
 for(const f of states){const im=attentionHeadImage(f);if(im!==attentionCanvas)throw Error('unexpected_source');const a=new Uint8ClampedArray(attentionOutput.data),b=opt.update(f);if(!equal(a,b))throw Error('texture_mismatch_'+checks);checks++;if(f.lb===1)closed++;}
 const result=opt.status();
 let transitionChecks=0;
 for(const f of [neutralFaceState(),{...neutralFaceState(),lb:1,rb:.25,jaw:.75},{...neutralFaceState(),lx:-1,rb:1,cheek:1},neutralFaceState()]){
 const im=attentionHeadImage(f),expected=im===attentionCanvas?new Uint8ClampedArray(attentionOutput.data):src;
 if(!equal(expected,opt.update(f)))throw Error('transition_mismatch');transitionChecks++;
 }
 if(result.eyeRuns!==4||checks!==96)throw Error('unexpected_eye_runs');
 // Real-clock kernel timing; canonical baseline includes its original canvas upload.
 const measure=fn=>{const values=[];for(let repeat=0;repeat<3;repeat++)for(const f of states){const a=performance.now();fn(f);values.push(performance.now()-a);}values.sort((a,b)=>a-b);return {medianMs:values[Math.floor(values.length/2)],p95Ms:values[Math.ceil(values.length*.95)-1],samples:values.length};};
 const baseline=measure(f=>attentionHeadImage(f));
 const target=cx.createImageData(w,h);
 const optimized=measure(f=>{target.data.set(opt.update(f));cx.putImageData(target,0,0);});
 report.textContent='RC165 PASS '+JSON.stringify({checks,closed,transitionChecks,firstPass:result,baseline,optimized,dimensions:[w,h],activationAllowed:false});
 }catch(e){report.textContent='RC165 FAIL '+e.message;}
})()
</script>`;
const page=original.replace('</body>',runner+'</body>');
if(page===original)throw Error('injection_failed');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc165-'));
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
 for(let i=0;i<60;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc165')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC165 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC165 PASS')){console.log(msg);if(process.env.RC165_RESULT)fs.writeFileSync(process.env.RC165_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
