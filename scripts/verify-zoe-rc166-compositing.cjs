'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const marker='for(let y=53;y<=100;y++)for(let x=18;x<=117;x++)';
const begin=original.indexOf(marker),end=original.indexOf('deformMouth(q,src,dst,w,h);',begin);
if(begin<0||end<0)throw Error('canonical_eye_kernel_missing');
const eye=original.slice(begin,end);
const runner=`
<script src="/Candidates/zoe-rig-face-regions-review.js"></script>
<script src="/Candidates/zoe-rig-facial-compositor-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc166';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 uiEl('face920Cache').checked=false;
 const response=await fetch('/Candidates/RC163_Walk_Review.json');if(!response.ok)throw Error('clip_missing');
 const clip=await response.json();
 const faceCanvas=document.createElement('canvas'),im=imgs[1];faceCanvas.width=im.naturalWidth;faceCanvas.height=im.naturalHeight;
 const fc=faceCanvas.getContext('2d',{willReadFrequently:true});fc.drawImage(im,0,0);
 const w=faceCanvas.width,h=faceCanvas.height,src=fc.getImageData(0,0,w,h).data,out=fc.createImageData(w,h);
 const opt=ZoeRigFaceRegionsReview.create({source:src,width:w,height:h,mouthKeys,eyeKernel:function(q,src,dst,w,h){${eye}},mouthKernel:deformMouth});
 const baseHead=attentionHeadImage,originalDrawHead=drawAttentionHead;
 const comp=ZoeRigFacialCompositorReview.create();
 let enabled=false,capturing=false,prefix=null;
 const body=document.createElement('canvas');body.width=c.width;body.height=c.height;const bc=body.getContext('2d');
 attentionHeadImage=function(a){
  if(!enabled)return baseHead(a);
  const f=faceFromAttention(a),keys=['lx','ly','lb','lBrow','rx','ry','rb','rBrow',...mouthKeys];
  if(keys.every(k=>!f[k]))return im;
  out.data.set(opt.update(f));fc.putImageData(out,0,0);return faceCanvas;
 };
 drawAttentionHead=function(shift){
  if(capturing){
   bc.clearRect(0,0,body.width,body.height);bc.drawImage(c,0,0);
   const m=ctx.getTransform();prefix={matrix:[m.a,m.b,m.c,m.d,m.e,m.f],shift:{...shift}};
  }
  return originalDrawHead(shift);
 };
 // Only invoked inside the original motionRender transaction in the isolated copy.
 window.rc166Core=function(){
  if(!enabled)return spineOldCore();
  if(!motion910.rendering||ZoeCharacterEngine.status().active||ZoeCharacterEngine.status().voice||environment.enabled||calibrate.checked)throw Error('preview_owner_conflict');
  const config=JSON.stringify([anchors,...Array.from(document.querySelectorAll('input,select')).filter(x=>x.id!=='motionTime').map(x=>[x.id,x.value,x.checked])]);
  const k=ZoeRigFacialCompositorReview.key(motion910.frame,config);
  return comp.resolve(k,()=>{
   prefix=null;capturing=true;try{spineOldCore();return prefix;}finally{capturing=false;}
  },p=>{
   ctx.save();try{ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,c.width,c.height);ctx.drawImage(body,0,0);
    ctx.setTransform(...p.matrix);originalDrawHead(p.shift);motionPaint();
   }finally{ctx.restore();}
  });
 };
 const clone=x=>JSON.parse(JSON.stringify(x));
 const states=[];
 // Repeated stationary pose, with dynamic eyes/mouth and one head/hair change.
 for(let i=0;i<24;i++){
  const f=clone(clip.keyframes[0]);f.t=states.length*.016;
  Object.assign(f.face,{jaw:(i%11+1)/12,round:(i%5)/5,lb:i<12?0:1,rb:i<12?0:1,lx:.75,rx:-.5,tilt:i<18?0:3});
  if(i>=18)f.motion.secondary.hair=1;
  states.push(f);
 }
 for(let i=0;i<12;i++){
  const f=clone(clip.keyframes[1+i*12]);f.t=states.length*.016;
  Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%3===0?1:0,rb:i%3===0?1:0});
  states.push(f);
 }
 const work={...clip,keyframes:states};
 const pix=canvas=>canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const preview=uiEl('motionPreview'),initial=pix(c),expected=[],base=[],fast=[];
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 motionLoad(work);
 for(const f of states){const at=performance.now();motionRender(f.t);const p=pix(preview);base.push(performance.now()-at);expected.push(p);}
 enabled=true;comp.clear();let exact=0,restored=0;
 for(let i=0;i<states.length;i++){const at=performance.now();motionRender(states[i].t);const p=pix(preview);fast.push(performance.now()-at);
  if(!equal(expected[i],p))throw Error('composite_mismatch_'+i);exact++;
  if(equal(initial,pix(c)))restored++;
 }
 const cache=comp.status();
 if(exact!==36||restored!==36||cache.hits<1)throw Error('validation_failed_'+JSON.stringify(cache));
 report.textContent='RC166 PASS '+JSON.stringify({exact,restored,stationaryFrames:24,movingFrames:12,cache,face:opt.status(),baselineStationary:stat(base.slice(0,24)),optimizedStationary:stat(fast.slice(0,24)),baselineMoving:stat(base.slice(24)),optimizedMoving:stat(fast.slice(24)),activationAllowed:false});
 }catch(e){report.textContent='RC166 FAIL '+e.message;}
})()
</script>`;
const oldCall="uiEl('fullLegIKEnabled').checked=false;spineOldCore();}finally{motion910.rendering=false;";
const newCall="uiEl('fullLegIKEnabled').checked=false;(window.rc166Core||spineOldCore)();}finally{motion910.rendering=false;";
if(original.split(oldCall).length!==2)throw Error('canonical_transaction_changed');
const page=original.replace(oldCall,newCall).replace('</body>',runner+'</body>');
if(page===original)throw Error('injection_failed');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc166-'));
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
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc166')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC166 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC166 PASS')){console.log(msg);if(process.env.RC166_RESULT)fs.writeFileSync(process.env.RC166_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
