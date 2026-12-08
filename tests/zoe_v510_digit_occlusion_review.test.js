const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-digit-occlusion-review.js'),skeleton=require('../zoeos_ui/web/zoe-five-digit-review.js'),author=require('../zoeos_ui/web/zoe-digit-authoring-review.js');
function checks(api,skeleton,author){
 let assertions=0,poses=0,pairs=0,ordered=0,unresolved=0,edgeOn=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const seg=(id,digit,index,a,b,radius=.05)=>({id,digit,index,a,b,radius});
 const A=seg('a','index',0,[-1,0,0],[1,0,0]),B=seg('b','middle',0,[0,-1,.5],[0,1,.5]),C=seg('c','ring',0,[0,-1,.02],[0,1,.02]);
 check(api.pair(A,B).kind==='ordered'&&api.pair(A,B).front==='b',"separated depth");check(api.pair(B,A).back==='a',"reverse order");
 check(api.pair(A,C).kind==='unresolved'&&api.pair(A,C).crossing,"crossing ambiguous");
 check(api.pair(A,seg('d','little',0,[-1,2,0],[1,2,0])).kind==='disjoint',"disjoint");
 check(api.pair(A,seg('d','index',1,[1,0,0],[1,1,0])).kind==='adjacent_joint',"joint excluded");
 check(api.pair(A,seg('e','ring',1,[-.5,.08,0],[.5,.08,0])).kind==='unresolved',"parallel capsule overlap");
 check(api.pair(A,seg('f','ring',2,[0,0,.5],[0,0,.6])).kind==='ordered',"edge-on capsule");
 for(const name of ['open','point','grasp','pinch'])for(let j=0;j<=12;j++){
   const rest=skeleton.neutral(),target=skeleton.preset(name),p=Object.fromEntries(skeleton.names.map(n=>[n,{spread:rest[n].spread+(target[n].spread-rest[n].spread)*j/12,flex:target[n].flex.map(x=>x*j/12)}]));
   const left=api.analyse(api.segments(skeleton,author,p,'L')),right=api.analyse(api.segments(skeleton,author,p,'R'));
   for(const r of [left,right]){
     check(Object.values(r.counts).reduce((a,b)=>a+b,0)===105,"all pairs accounted");check(r.counts.adjacent_joint===10,"joint pairs");check(!r.cycle&&r.order.length===15&&new Set(r.order).size===15,"complete DAG order");
     check(r.edges.every(([a,b])=>r.order.indexOf(a)<r.order.indexOf(b)),"edge ordering");check(!r.activationAllowed,"review only");check(r.unresolved.length===r.counts.unresolved,"unresolved accounting");
     check(!r.fullyOrdered||(!r.unresolved.length&&!r.edgeOn.length),"no false complete result");
     poses++;pairs+=105;ordered+=r.counts.ordered;unresolved+=r.counts.unresolved;edgeOn+=r.edgeOn.length;
   }
   check(JSON.stringify(left.counts)===JSON.stringify(right.counts),"mirror counts");
   check(JSON.stringify(left.order)===JSON.stringify(right.order),"mirror order");
 }
 check(unresolved>0&&ordered>0,"real pose ambiguity and order");
 let failed=false;try{api.analyse([])}catch(e){failed=true}check(failed,"invalid set");
 return {assertions,poses,pairs,ordered,unresolved,edgeOn};
}
test('RC149 conservative segment occlusion and mirrored pose regression',()=>assert.equal(checks(api,skeleton,author).assertions,841));
