'use strict';
const fs=require('node:fs'),http=require('node:http'),path=require('node:path'),cp=require('node:child_process'),os=require('node:os');
const root=path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig');
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc163-chrome-'));
const server=http.createServer((req,res)=>{
 const p=path.resolve(root,'.'+new URL(req.url,'http://localhost').pathname);
 if(!p.startsWith(root+path.sep)){res.writeHead(403);return res.end();}
 fs.readFile(p,(e,b)=>{if(e){res.writeHead(404);return res.end();}
 res.setHeader('Content-Type',p.endsWith('.js')?'text/javascript':p.endsWith('.json')?'application/json':'text/html');res.end(b);});
});
server.listen(0,'127.0.0.1',()=>{
 const mode=process.argv.includes('--full')?'full':'1';
 const url='http://127.0.0.1:'+server.address().port+'/Candidates/RC163_Canonical_Walk_Review.html?verify='+mode;
 const child=cp.spawn(chrome,['--headless','--disable-gpu','--no-first-run','--disable-background-networking','--user-data-dir='+profile,'--dump-dom','--virtual-time-budget=12000',url],{stdio:['ignore','pipe','pipe']});
 let out='',err='';
 child.stdout.on('data',b=>out+=b);child.stderr.on('data',b=>err+=b);
 const timer=setTimeout(()=>child.kill(),240000);
 child.on('error',e=>{console.error(e.message);process.exitCode=1;clearTimeout(timer);server.close();});
 child.on('close',code=>{
  clearTimeout(timer);server.close();
  const report=out.match(/<pre id="report"[^>]*>([\s\S]*?)<\/pre>/)?.[1];
  console.log(report??'RC163 FAIL report_not_found');
  if(code!==0||!report?.startsWith('RC163 PASS')){console.error(err.slice(-3000));process.exitCode=1;}
  else{const result=JSON.parse(report.slice(11));if(mode==='full'&&result.sampledFrames!==result.totalClipFrames)process.exitCode=1;}
  try{fs.rmSync(profile,{recursive:true,force:true});}catch(e){console.warn('Temporary profile cleanup:',e.message);}
 });
});
