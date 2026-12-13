'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),cp=require('node:child_process');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig'),original=fs.readFileSync(path.join(root,'Zoe_Rig_v12.93.html'),'utf8');
const runner=`
<script src="/Candidates/zoe-rig-regional-raster-review.js"></script>
<script>
(async()=>{
 const report=document.createElement('pre');report.id='rc168';document.body.prepend(report);
 try{
 await Promise.all(imgs.map(im=>im.decode()));
 const res=await fetch('/Candidates/RC163_Walk_Review.json');if(!res.ok)throw Error('clip_missing');
 const clip=await res.json(),pool=ZoeRigRegionalRasterReview.create(()=>document.createElement('canvas'));
 const legacy=drawSharedConnectors;
 let enabled=false,bypassed=0,regions=0,supportPixels=0;
 const policy=new URLSearchParams(location.search).get('policy')||'cropped';
 function raster(p,b,canvas){
  const g=canvas.getContext('2d'),im=imgs[p.idx],l=layers[p.idx];
  if(!im?.complete||!im.naturalWidth)return false;
  g.save();try{g.translate(-b.x,-b.y);g.translate(p.world.x,p.world.y);g.rotate(p.angle);
   if(!drawTexturedLimb(p.idx,l.x-p.origin.x,l.y-p.origin.y,g))g.drawImage(im,l.x-p.origin.x,l.y-p.origin.y);
  }finally{g.restore();}return true;
 }
 drawSharedConnectors=function(items){
  if(!enabled||!motion910.rendering||anatomy111On()||uiEl('attach113On').checked||uiEl('connectorDebug').checked||!uiEl('sharedConnectors').checked||uiEl('gpu920On').checked||mesh112Enabled()||forearm127Ready()){if(enabled)bypassed++;return legacy(items);}
  const radius=Number(uiEl('connectorRadius').value||28),opacity=Number(uiEl('connectorOpacity').value||80)/100;
  activeConnectors=items.map(c=>({name:c.name,center:{...c.center},parentLayer:c.parent.idx,childLayer:c.child.idx}));
  uiEl('connectorRadiusOut').textContent=radius+' px';uiEl('connectorOpacityOut').textContent=Math.round(opacity*100)+'%';
  for(const item of items){
   const {x,y}=item.center,r=adaptiveRadius(item.name.startsWith('wrist')?Math.min(radius,18):radius,item.name),op=adaptiveOpacity(opacity,item.name);
   const b=ZoeRigRegionalRasterReview.bounds(x,y,r);if(!b)continue;
   regions++;supportPixels+=b.w*b.h;
   if(policy==='full-coordinate'){
    const a=connectorTexture(item.parent.idx,item.parent.origin,item.parent.world,item.parent.angle,connectorA),child=connectorTexture(item.child.idx,item.child.origin,item.child.world,item.child.angle,connectorB);
    const m=seamMask.getContext('2d');m.clearRect(0,0,700,1000);
    const g=m.createRadialGradient(x,y,r*.15,x,y,r);g.addColorStop(0,'rgba(0,0,0,1)');g.addColorStop(1,'rgba(0,0,0,0)');m.fillStyle=g;m.fillRect(x-r,y-r,2*r,2*r);
    ctx.save();try{
     for(const [ok,canvas,alpha] of [[child,connectorB,.55],[a,connectorA,.65]])if(ok){
      const cc=canvas.getContext('2d');
      // Clear outside the guarded support; only apply destination-in inside it.
      cc.clearRect(0,0,700,b.y);cc.clearRect(0,b.y+b.h,700,1000-b.y-b.h);
      cc.clearRect(0,b.y,b.x,b.h);cc.clearRect(b.x+b.w,b.y,700-b.x-b.w,b.h);
      cc.save();try{cc.beginPath();cc.rect(b.x,b.y,b.w,b.h);cc.clip();cc.globalCompositeOperation='destination-in';cc.drawImage(seamMask,0,0);}finally{cc.restore();}
      ctx.globalAlpha=op*alpha;ctx.drawImage(canvas,0,0);
     }
    }finally{ctx.restore();}
    continue;
   }
   const [aCanvas,bCanvas,maskCanvas]=pool.prepare(b),mask=maskCanvas.getContext('2d');
   const a=raster(item.parent,b,aCanvas),child=raster(item.child,b,bCanvas);
   if(!a&&!child)continue;
   const g=mask.createRadialGradient(x-b.x,y-b.y,r*.15,x-b.x,y-b.y,r);g.addColorStop(0,'rgba(0,0,0,1)');g.addColorStop(1,'rgba(0,0,0,0)');mask.fillStyle=g;mask.fillRect(x-b.x-r,y-b.y-r,r*2,r*2);
   ctx.save();try{
    for(const [ok,canvas,alpha] of [[child,bCanvas,.55],[a,aCanvas,.65]])if(ok){const c=canvas.getContext('2d');c.globalCompositeOperation='destination-in';c.drawImage(maskCanvas,0,0);c.globalCompositeOperation='source-over';ctx.globalAlpha=op*alpha;ctx.drawImage(canvas,b.x,b.y);}
   }finally{ctx.restore();}
  }
 };
 const clone=x=>JSON.parse(JSON.stringify(x)),states=[];
 for(let i=0;i<18;i++){const f=clone(clip.keyframes[1+i*8]);f.t=states.length*.016;Object.assign(f.face,{jaw:(i%7+1)/8,lb:i%4===0?1:0,rb:i%4===0?1:0});states.push(f);}
 for(let i=0;i<6;i++){const f=clone(clip.keyframes[80+i]);f.t=states.length*.016;f.pose.sl=i*3;f.pose.el=-i*2;states.push(f);}
 const work={...clip,keyframes:states},preview=uiEl('motionPreview'),pix=c=>c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const initial=pix(c),base=[],fast=[];let exact=0,restored=0,maxDelta=0,different=0;
 const stat=a=>{const b=a.slice().sort((a,b)=>a-b);return {medianMs:b[Math.floor(b.length/2)],p95Ms:b[Math.ceil(b.length*.95)-1],samples:b.length};};
 motionLoad(work);
 for(let i=0;i<states.length;i++){
  let expected,actual;
  for(const mode of i%2?[true,false]:[false,true]){
   enabled=mode;const at=performance.now();motionRender(states[i].t);const p=pix(preview);(mode?fast:base).push(performance.now()-at);if(mode)actual=p;else expected=p;
  }
  if(equal(expected,actual))exact++;else for(let j=0;j<actual.length;j++)if(actual[j]!==expected[j]){different++;maxDelta=Math.max(maxDelta,Math.abs(actual[j]-expected[j]));}
  if(equal(initial,pix(c)))restored++;
 }
 const s=pool.status();
 if(restored!==24||regions<1||(policy==='full-coordinate'&&exact!==24))throw Error('validation_failed_'+JSON.stringify(s));
 report.textContent='RC168 PASS '+JSON.stringify({policy,exact,compared:24,restored,differentChannels:different,maxChannelDelta:maxDelta,regional:s,regions,supportPixels,legacyScratchPixels:regions*3*700*1000,bypassed,baseline:stat(base),optimized:stat(fast),baselineWalking:stat(base.slice(0,18)),optimizedWalking:stat(fast.slice(0,18)),activationAllowed:false});
 }catch(e){report.textContent='RC168 FAIL '+e.message;}
})()
</script>`;
const page=original.replace('</body>',runner+'</body>');
if(page===original)throw Error('injection_failed');
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://localhost');if(u.pathname==='/review'){res.setHeader('Content-Type','text/html');return res.end(page);}const p=path.resolve(root,'.'+u.pathname);if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}res.setHeader('Content-Type','text/javascript');res.end(b);});});
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc168-'));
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
 await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/review?policy='+encodeURIComponent(process.env.RC168_POLICY||'cropped')});
 for(let i=0;i<180;i++){
  await sleep(1000);
  const r=await send('Runtime.evaluate',{expression:"document.getElementById('rc168')?.textContent",returnByValue:true});
  const msg=r.result?.value;
  if(msg?.startsWith('RC168 FAIL'))throw Error(msg);
  if(msg?.startsWith('RC168 PASS')){console.log(msg);if(process.env.RC168_RESULT)fs.writeFileSync(process.env.RC168_RESULT,msg.slice(11)+'\n');return;}
 }
 throw Error('benchmark_timeout');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{ws?.close();child?.kill();server.close();});
