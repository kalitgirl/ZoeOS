const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const api=require('../character/zoe-v510-facial-registration/head-neck-audit.cjs');
const get=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
function checks(api,report){
 let n=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 check(report.baseline.overlap>0&&report.baseline.rows===14,"source overlap rows");
 check(report.pivots.length===2&&report.pivots.every(p=>p.count===125),"full matrix");
 for(const p of report.pivots)for(const s of p.samples){
  const [a,b,c,d,e,f]=api.matrix(s.roll,s.yaw,s.pitch,p.pivotY);
  check(Math.abs(a*350+c*p.pivotY+e-350)<1e-9&&Math.abs(b*350+d*p.pivotY+f-p.pivotY)<1e-9,"fixed pivot");
  check(s.det>.96&&s.det<=1.00000001,"orientation retained");
  check(s.overlap>0&&s.rows>0,"opaque overlap retained");
 }
 check(report.productionReady===false,"no automatic approval");
 for(const args of [[3,0,0],[0,13,0],[0,0,9],[0,0,NaN],[0,0,0,200]]){let rejected=false;try{api.matrix(...args)}catch(_){rejected=true}check(rejected,"invalid geometry rejected")}
 return n;
}
test('actual source chin and torso alpha overlap under bounded head candidates',()=>{const h=get('zoeos_ui/assets/zoe-v510-primary.html'),s=get('character/zoe-v510-facial-registration/register-mouth.cjs');const line=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(line.slice(13,line.lastIndexOf(']')+1));const codec=s.slice(s.indexOf(' const chars='),s.indexOf(' function png('));const decode=new Function(codec+'\\nreturn decode'.replace('\\n','\n'))();const report=api.audit(decode(layers[1].data),decode(layers[2].data),layers[1],layers[2]);assert.equal(checks(api,report),758);});
