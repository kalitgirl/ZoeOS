const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function harness(source,render,fail){
 const lines=source.split('\n');const line=p=>{const a=lines.filter(l=>l.startsWith(p));assert.equal(a.length,1,p);return a[0]};
 const block=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
 const code=[line('function piece('),line('function applyAttentionHeadTransform('),line('function drawAttentionHead('),line('const secondary1090Clamp='),block('function secondary1090HairWarp(','// Vertical response'),block('function drawBehaviourRearHair(','function behaviourFrame(')].join('\n');
 const pose={tilt:6,yaw:5,pitch:-3,eyeX:0,eyeY:0,blink:0},events=[],stack=[];let transform=[];
 const ctx={save(){stack.push(transform.slice())},restore(){assert.ok(stack.length>0);transform=stack.pop()},translate(x,y){if(x||y)transform.push(['translate',x,y])},rotate(a){if(a)transform.push(['rotate',a])},transform(...a){transform.push(['matrix',...a])},drawImage(id){if(id===fail)throw Error('paint failed');events.push({id,transform:JSON.stringify(transform)})}};
 const f=new Function('ctx','attentionState','attentionPivot','behaviourRender','layers','imgs','drawTexturedLimb','attentionHeadImage','uiEl',code+'\nreturn {drawBehaviourRearHair,drawAttentionHead};')(ctx,()=>pose,{x:350,y:100},render,Array.from({length:17},()=>({x:0,y:0})),Array.from({length:17},(_,i)=>i),()=>false,()=>1,()=>null);
 return {f,events,depth:()=>stack.length};
}
test('rear hair inherits exactly the same head transform as the face with physics disabled',()=>{
 for(const render of [null,{hairOn:false},{hairOn:false,hair:5,hairYaw:2,hairPitch:2}]){
 const h=harness(source,render);h.f.drawBehaviourRearHair({});h.f.drawAttentionHead({});assert.equal(h.depth(),0);assert.equal(h.events.map(x=>x.id).join(','),'16,15,1,0');
 for(const e of h.events)assert.equal(e.transform,h.events[0].transform);assert.ok(JSON.parse(h.events[0].transform).some(x=>x[0]==='rotate'));
 }
});
test('physics adds local movement on top of the shared head transform',()=>{
 const h=harness(source,{hairOn:true,hair:2,hairYaw:1,hairPitch:-1});h.f.drawBehaviourRearHair({});h.f.drawAttentionHead({});assert.equal(h.depth(),0);
 const base=JSON.parse(h.events[2].transform);for(const e of h.events.slice(0,2)){const a=JSON.parse(e.transform);assert.equal(JSON.stringify(a.slice(0,base.length)),JSON.stringify(base));assert.ok(a.length>base.length);}
 assert.ok(h.events[0].transform!==h.events[1].transform);
});
test('rear hair and head painting exceptions restore every nested canvas save',()=>{
 for(const render of [null,{hairOn:true,hair:2,hairYaw:1,hairPitch:-1}])for(const id of [15,16,0,1]){
 const h=harness(source,render,id);assert.throws(()=>id>=15?h.f.drawBehaviourRearHair({}):h.f.drawAttentionHead({}));assert.equal(h.depth(),0);
 }
});
