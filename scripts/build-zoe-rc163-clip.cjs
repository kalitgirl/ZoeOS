'use strict';
// Generate the isolated canonical walking clip from the pinned RC161 source.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),cp=require('node:child_process');
const root=path.resolve(__dirname,'..'),base=path.join(root,'macOS/ZoeOS/ZoeOS/ZoeRig/Candidates');
const adapter=require(path.join(base,'zoe-rig-pose-clip-review.js'));
const commit='c177e06ba98b9c72ceb6c1bc0abdd7efe33c28d3';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'zoe-rc163-source-'));
try{
 const archive=cp.execFileSync('git',['archive',commit,'zoeos_ui/web'],{cwd:root,maxBuffer:128*1024*1024});
 cp.execFileSync('tar',['-x','-C',tmp],{input:archive});
 const gen=require(path.join(tmp,'zoeos_ui/web/zoe-anatomical-locomotion-review.js'));
 const session=gen.create('L',{x:300,y:300,w:90,h:180});
 let time=0,seq=0;
 const samples=[{t:0,frame:session.snapshot()}];
 for(const target of [48,0]){
  let settled=false;
  for(let i=0;i<400;i++){
   time+=16;
   const r=session.tick(time,{sequence:++seq,observedAt:time,elements:[]},{rootTarget:target,mode:'listening'});
   if(!r.accepted)throw Error(r.reason);
   samples.push({t:time/1000,frame:r.state});
   if(r.state.settled){settled=true;break;}
  }
  if(!settled)throw Error('not_settled');
 }
 const clip=adapter.compile(samples,'L'),dest=path.join(base,'RC163_Walk_Review.json'),bytes=JSON.stringify(clip)+'\n';
 if(process.argv.includes('--check')){if(fs.readFileSync(dest,'utf8')!==bytes)throw Error('clip_not_reproducible');}
 else fs.writeFileSync(dest,bytes);
 console.log(JSON.stringify({source:commit,frames:clip.keyframes.length,duration:clip.keyframes.at(-1).t}));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
